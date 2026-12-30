#!/usr/bin/env python3
"""Drives a program in a pseudo-terminal and renders its screen (enough of VT100 for pib)."""
import fcntl, os, pty, re, select, signal, struct, sys, termios, time


class Screen:
    def __init__(self, rows, cols):
        self.rows, self.cols = rows, cols
        self.lines = [[]]          # all lines ever; the view is the last `rows`
        self.r, self.c = 0, 0      # cursor, relative to the view
        self.view = 0              # first line of the view; it only moves down
        self.buf = ""

    def top(self):
        return self.view

    def line(self):
        i = self.top() + self.r
        while i >= len(self.lines):
            self.lines.append([])
        return self.lines[i]

    def put(self, ch):
        if self.c >= self.cols:
            self.newline(); self.c = 0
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
        if params.startswith("?"):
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
                m = re.match(r"\x1b\[([0-9;?]*)([@-~])", s[i:])
                if m:
                    self.csi(m.group(1), m.group(2)); i += m.end(); continue
                if len(s) - i < 8:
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


class Term:
    def __init__(self, argv, env=None, cwd=None, rows=30, cols=100, log=None):
        self.screen = Screen(rows, cols)
        self.raw = b""
        self.pending = b""
        pid, fd = pty.fork()
        if pid == 0:
            if cwd:
                os.chdir(cwd)
            os.environ.update(env or {})
            os.execv(argv[0], argv)
        self.pid, self.fd = pid, fd
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        os.kill(pid, signal.SIGWINCH)
        self.status = None

    def pump(self, seconds):
        end = time.time() + seconds
        while True:
            left = end - time.time()
            r, _, _ = select.select([self.fd], [], [], max(0, min(left, 0.05)))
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
            if time.time() >= end:
                return True

    def wait_for(self, pattern, timeout=10, last=None):
        end = time.time() + timeout
        while time.time() < end:
            if re.search(pattern, self.screen.text(last)):
                return True
            if not self.pump(0.05):
                break
        return bool(re.search(pattern, self.screen.text(last)))

    def send(self, data, pause=0.05):
        os.write(self.fd, data.encode() if isinstance(data, str) else data)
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
            self.reap()
        return self.status
