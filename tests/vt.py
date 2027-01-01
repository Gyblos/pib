#!/usr/bin/env python3
"""Drives a program in a pseudo-terminal and renders its screen (enough of VT100 for pib)."""
import fcntl, os, pty, re, select, signal, struct, sys, termios, threading, time


CSI = re.compile(r"\x1b\[([0-9;?<>]*)([@-~])")
CSI_START = re.compile(r"\x1b\[[0-9;?<>]*\Z")
OSC_END = re.compile(r"\x07|\x1b\\")


class Screen:
    def __init__(self, rows, cols):
        self.rows, self.cols = rows, cols
        self.lines = [[]]          # all lines ever; the view is the last `rows`
        self.r, self.c = 0, 0      # cursor, relative to the view
        self.view = 0              # first line of the view; it only moves down
        self.buf = ""
        self.kept = None
        self.wraps = True

    def top(self):
        return self.view

    def line(self):
        i = self.top() + self.r
        while i >= len(self.lines):
            self.lines.append([])
        return self.lines[i]

    def put(self, ch):
        if 0x300 <= ord(ch) <= 0x36F and self.c > 0 and self.c <= len(self.line()):
            self.line()[self.c - 1] += ch
            return
        if self.c >= self.cols and self.wraps:
            self.newline(); self.c = 0
        self.c = min(self.c, self.cols - 1)
        line = self.line()
        while len(line) < self.c:
            line.append(" ")
        if self.c < len(line):
            line[self.c] = ch
        else:
            line.append(ch)
        self.c += 1

    def newline(self):
        self.line()
        if self.r < self.rows - 1:
            self.r += 1
        else:
            self.view += 1
        self.line()

    def csi(self, params, final):
        if params == "?1049" and final in "hl":
            # A screen apart, and back to the one that was there.
            if final == "h":
                self.kept = (self.lines, self.view, self.r, self.c)
                self.lines, self.view, self.r, self.c = [[]], 0, 0, 0
            elif self.kept:
                (self.lines, self.view, self.r, self.c), self.kept = self.kept, None
            return
        if params == "?7" and final in "hl":
            self.wraps = final == "h"
        if params[:1] and params[0] in "?<>":
            return
        n = [int(p) if p.isdigit() else 0 for p in params.split(";")] if params else [0]
        k = n[0] or 1
        if final == "A":
            self.r = max(0, self.r - k)
        elif final == "B":
            self.r = min(self.rows - 1, self.r + k)
        elif final == "C":
            self.c = min(self.cols - 1, self.c + k)
        elif final == "D":
            self.c = max(0, self.c - k)
        elif final == "H":
            self.r, self.c = (n[0] or 1) - 1, ((n[1] if len(n) > 1 else 1) or 1) - 1
        elif final == "J":
            if n[0] == 2:
                del self.lines[self.top():]
                self.lines.append([])
            else:
                line = self.line()
                del line[self.c:]
                for below in self.lines[self.top() + self.r + 1:]:
                    below.clear()
        elif final == "K":
            del self.line()[self.c:]

    def feed(self, text):
        self.buf += text
        i = 0
        s = self.buf
        while i < len(s):
            ch = s[i]
            if ch == "\x1b":
                m = CSI.match(s, i)
                if m:
                    self.csi(m.group(1), m.group(2)); i = m.end(); continue
                if s[i:i + 2] == "\x1b]":
                    end = OSC_END.search(s, i + 2)
                    if not end:
                        break
                    i = end.end(); continue
                if s[i:i + 2] == "\x1b_":
                    # An order for images: what it says is in `raw`.
                    end = s.find("\x1b\\", i + 2)
                    if end < 0:
                        break
                    i = end + 2; continue
                if len(s) - i < 2 or CSI_START.match(s, i):
                    break  # incomplete
                i += 2; continue
            if ch == "\r":
                self.c = 0
            elif ch == "\n":
                self.newline()
            elif ch == "\b":
                self.c = max(0, self.c - 1)
            elif ch >= " ":
                self.put(ch)
            i += 1
        self.buf = s[i:]

    def text(self, last=None):
        out = ["".join(l).rstrip() for l in self.lines]
        while out and not out[-1]:
            out.pop()
        return "\n".join(out if last is None else out[-last:])


# The terminals of each thread, which is to say of each test.
MINE = threading.local()


def let_pass(seconds):
    """Lets time pass while the terminals of this test are read. One that nobody reads gets full, soon on macOS:
    then pib stands still until somebody reads it, its sessions too, and a test that waits for them waits for ever."""
    end = time.time() + seconds
    for t in getattr(MINE, "terms", []):
        # Some tests close theirs.
        if t.status is None and os.isatty(t.fd):
            t.pump(0)
    time.sleep(max(0, end - time.time()))


class Term:
    def __init__(self, argv, env=None, cwd=None, rows=30, cols=100, log=None):
        self.screen = Screen(rows, cols)
        self.raw = b""
        self.pending = b""
        pid, fd = pty.fork()
        if pid == 0:
            if cwd:
                os.chdir(cwd)
            # Nor may it hold the terminals of the tests beside this one, which would not close then.
            os.closerange(3, 1024)
            # `env` is the whole environment, so that what a test removed stays removed.
            os.execve(argv[0], argv, os.environ if env is None else env)
        self.pid, self.fd = pid, fd
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        os.kill(pid, signal.SIGWINCH)
        os.set_blocking(fd, False)
        self.status = None
        MINE.terms = [t for t in getattr(MINE, "terms", []) if t.status is None] + [self]

    def pump(self, seconds):
        end = time.time() + seconds
        while True:
            left = end - time.time()
            r, _, _ = select.select([self.fd], [], [], min(left, 0.05) if left > 0 else 0.01 if self.mid_frame() else 0)
            if r:
                try:
                    data = os.read(self.fd, 65536)
                except OSError:
                    data = b""
                if not data:
                    self.reap(); return False
                self.raw += data
                self.pending += data
                try:
                    text = self.pending.decode()
                    self.pending = b""
                except UnicodeDecodeError as e:
                    text = self.pending[:e.start].decode()
                    self.pending = self.pending[e.start:]
                self.screen.feed(text)
            # Not in the middle of a frame, which macOS gives in pieces of 1 KB: a terminal waits for
            # its end too.
            if time.time() >= end + (0.3 if self.mid_frame() else 0):
                return True

    def mid_frame(self):
        start = self.raw.rfind(b"\x1b[?2026h")
        return start >= 0 and self.raw.find(b"\x1b[?2026l", start) < 0

    def wait_for(self, pattern, timeout=10, last=None):
        end = time.time() + timeout
        while time.time() < end:
            if re.search(pattern, self.screen.text(last)):
                return True
            if not self.pump(0.05):
                break
        return bool(re.search(pattern, self.screen.text(last)))

    def send(self, data, pause=0.05):
        # As a terminal does, it keeps reading while it writes: else each could wait for the other.
        left = data.encode() if isinstance(data, str) else data
        while left:
            try:
                left = left[os.write(self.fd, left):]
            except BlockingIOError:
                self.pump(0.005)
            if left and not self.pump(0):
                break
        self.pump(pause)

    def reap(self):
        if self.status is None:
            _, status = os.waitpid(self.pid, 0)
            self.status = os.waitstatus_to_exitcode(status)

    def close(self, timeout=10):
        end = time.time() + timeout
        while self.status is None and time.time() < end:
            if not self.pump(0.1):
                break
        if self.status is None:
            os.kill(self.pid, signal.SIGKILL)
            # A process does not end until someone reads what it left in the terminal.
            while self.status is None and self.pump(0.05):
                pass
            self.reap()
        return self.status
