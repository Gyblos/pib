"""Tests of the effects of the swarms and of the blood in the branches. Run by tests/e2e.py."""
import fcntl, json, os, re, struct, termios, time

from e2e import call, say, scn, settings

ENTER, TAB, ESC, DOWN = "\r", "\t", "\x1b", "\x1b[B"
WORDS = {"swarm it": ("veins", "swarm", "swarmEffect"), "zerg it": ("plague", "stampede", "zergEffect"), "megacook": ("fire", "charge", "megacookEffect")}
# What the branches have when nothing flows in them.
GRAY = "38;2;110;90;100m"


def start(box, *args, **size):
    t = box.term("--max-cost", "50", *args, **size)
    assert t.wait_for(r"/help", 8), t.screen.text()
    return t


def order(word, seconds, count=3, last="All of them are back."):
    jobs = [{"name": n, "task": scn(*([call("bash", command=f"sleep {seconds}")] if seconds else []), say(f"{n} is over"))} for n in ("north", "south", "west", "east")[:count]]
    return f"{word} {count} " + scn(call("thread_swarm", agents=jobs), say(last))


def block(t):
    """What is under the message."""
    return t.screen.text().rsplit("SCN>>", 1)[-1]


def played(t, word, seconds=3.2):
    """How long the head of the block was there without all the agents, and what was seen in it meanwhile."""
    assert t.wait_for(rf"\n{word}", 8), t.screen.text()
    # By the clock: a slow machine takes longer than it should for each look.
    start = time.monotonic()
    hidden, dots = 0, 0
    while time.monotonic() < start + seconds:
        t.pump(0.05)
        now = block(t)
        if not re.search(r"─\S north [\s\S]*─\S south ", now):
            hidden = time.monotonic() - start
            dots = max(dots, len(re.findall("[\u2801-\u28ff]", now)))
    return hidden, dots


def finish(t):
    t.send("\x03\x04")
    assert t.close() == 0, t.status


def test_effects_play(box):
    """Each word has two effects: they hide the agents for a while and leave them in their place, and any key works meanwhile."""
    box.env["COLORTERM"] = "truecolor"
    for word, (first, second, name) in WORDS.items():
        for effect in (first, second):
            settings(box, **{name: None if effect == first else effect, "theme": "dark"})
            t = start(box)
            t.send(order(word, 6) + ENTER, 0)
            assert t.wait_for(rf"\n{word}", 8), t.screen.text()
            t.send("typed", 0)
            hidden, dots = played(t, word)
            assert 0.4 < hidden < 3 and dots > 30, (word, effect, hidden, dots)
            assert re.search(r"0 of 3 .*\n├─● north .*Run sleep 6 .*\n├─● south .*Run sleep 6 .*\n╰─● west .*Run sleep 6 .*\n\n▌ typed", block(t)), (effect, block(t))
            # Esc stops it, as always.
            t.send("\x03" + ESC)
            assert t.wait_for(r"Operation aborted", 5), t.screen.text()
            finish(t)


def test_effects_off(box):
    """`off` for a word leaves only the blood, and `effects` turns all of it off."""
    box.env["COLORTERM"] = "truecolor"
    for changes, blood in (({"swarmEffect": "off"}, True), ({"effects": "off"}, False), ({"effects": False}, False)):
        settings(box, **{"theme": "dark", "swarmEffect": None, "effects": None, **changes})
        t = start(box)
        t.send(order("swarm it", 4) + ENTER, 0)
        hidden, _ = played(t, "swarm it", 1.5)
        assert hidden < 0.6, (changes, hidden)
        branch = re.findall("\x1b\\[([\\d;]+m)[├╰]", t.raw.decode(errors="replace"))
        assert len(set(branch) - {GRAY, "0m"}) > 2 if blood else set(branch) <= {GRAY, "0m"}, (changes, set(branch))
        finish(t)


def test_effects_settings(box):
    """`/settings` chooses them, and they count from then on."""
    box.env["COLORTERM"] = "truecolor"
    t = start(box)
    t.send("/settings" + ENTER)
    assert t.wait_for(r"❯ Model of the threads", 5), t.screen.text()
    for want, times, saved in (("Effect of swarm it", 1, ("swarmEffect", "swarm")), ("Effect of zerg it", 2, ("zergEffect", "off")), ("Effect of megacook", 1, ("megacookEffect", "charge")), ("Blood in the branches", 1, ("effects", "off"))):
        for _ in range(40):
            if re.search(rf"❯ {want}", t.screen.text()):
                break
            t.send(DOWN, 0.03)
        t.send(ENTER * times, 0.3)
        assert re.search(rf"❯ {want}.* {saved[1]}\b", t.screen.text()), t.screen.text()
        with open(os.path.join(box.agent, "settings.json")) as f:
            assert json.load(f)[saved[0]] == saved[1]
    t.send(ESC, 0.3)
    t.send(order("swarm it", 3) + ENTER, 0)
    assert played(t, "swarm it", 1.5)[0] < 0.6, "it was turned off"
    finish(t)


def test_effects_few_colors(box):
    """There are none where they could not be seen well."""
    for env in ({"NO_COLOR": "1"}, {"TERM": "linux"}, {"TERM": "xterm"}, {"PIB_ASCII": "1"}):
        saved = dict(box.env)
        box.env.update(env)
        t = start(box)
        t.send(order("swarm it", 3) + ENTER, 0)
        assert t.wait_for(r"\nswarm it", 8), t.screen.text()
        t.pump(0.5)
        assert re.search(r"0 of 3 .*\n\S+ north .*\n\S+ south .*\n\S+ west ", block(t)), (env, block(t))
        finish(t)
        box.env = saved
    box.env["TERM"] = "xterm-256color"
    t = start(box)
    t.send(order("swarm it", 5) + ENTER, 0)
    assert played(t, "swarm it")[0] > 0.7 and b"38;2;" not in t.raw
    finish(t)


def test_effects_once(box):
    """An effect is seen once: not after a new size, nor when it began behind the board; and a second swarm has its own."""
    t = start(box, rows=40, cols=112)
    t.send(order("swarm it", 5) + ENTER, 0)
    assert played(t, "swarm it", 2.8)[0] > 0.7
    fcntl.ioctl(t.fd, termios.TIOCSWINSZ, struct.pack("HHHH", 36, 100, 0, 0))
    t.screen.rows, t.screen.cols = 36, 100
    t.pump(0.4)
    for _ in range(12):
        t.pump(0.05)
        assert re.search(r"─. north .*Run sleep[\s\S]*─. west ", t.screen.text()), t.screen.text()
    assert t.wait_for(r"All of them are back\.\s*\n", 20), t.screen.text()
    # The board is open when the next one starts.
    slow = order("swarm it", 5).replace('"steps": [', '"steps": [' + json.dumps(call("bash", command="sleep 1.2")) + ", ", 1)
    t.send(slow + ENTER, 0.3)
    t.send(TAB)
    assert t.wait_for(r"Threads .*[\s\S]*south .*Run sleep 5", 10), t.screen.text()
    t.send(TAB, 0.1)
    for _ in range(12):
        t.pump(0.05)
        assert re.search(r"─. north .*Run sleep[\s\S]*─. west ", block(t)), t.screen.text()
    assert t.wait_for(r"All of them are back\.\s*\n[\s\S]*All of them are back\.\s*\n", 20), t.screen.text()
    t.pump(0.3)
    t.send(order("swarm it", 5) + ENTER, 0)
    t.pump(0.2)
    assert played(t, "swarm it", 2.5)[0] > 0.7
    # What an agent asks is not behind an effect: it ends at once.
    assert t.wait_for(r"(All of them are back\.\s*\n[\s\S]*){3}", 20), t.screen.text()
    t.pump(0.3)
    asks = [{"name": n, "task": scn(*steps, say("Up or down?"))} for n, steps in (("east", []), ("north", [call("bash", command="sleep 4")]))]
    t.send("swarm it 2 " + scn(call("thread_swarm", agents=asks), say("And now?")) + ENTER, 0)
    assert t.wait_for(r"\n├─\? east .*Up or down\?.*\n╰─● north .*Run sleep 4", 2.2), t.screen.text()
    finish(t)


def test_effects_same_end(box):
    """What is left on the screen is the same with an effect and without any, also when the agents end before it does."""
    def last(word, seconds, **changes):
        settings(box, **{"effects": None, "swarmEffect": None, "zergEffect": None, "megacookEffect": None, **changes})
        t = start(box)
        t.send(order(word, seconds) + ENTER, 0)
        assert t.wait_for(r"All of them are back\. *\n[\s\S]*▌", 30), t.screen.text()
        t.pump(0.4)
        size = len(t.raw)
        t.pump(0.6)
        assert len(t.raw) == size, "something goes on"
        # The folder has another name each time, and the context counts it.
        text = re.sub(r"\d+:\d\d|\d+(\.\d)?k of|\d+(\.\d+)?m?s", "T", block(t))
        finish(t)
        return re.sub(r" +", " ", text)

    for word, (first, second, name) in WORDS.items():
        plain = last(word, 0, effects="off")
        assert re.search(r"✓ " + word + r" 3 of 3 T\n╰─north south west", plain), plain
        for effect in (first, second):
            for seconds in (0, 0.8):
                got = last(word, seconds, **{name: effect})
                assert got == plain, f"{effect}:\n{got}\n---\n{plain}"


# `zerg it` needs a price and a limit.
for test in (test_effects_play, test_effects_off, test_effects_settings, test_effects_few_colors, test_effects_once, test_effects_same_end):
    test.sandbox = {"price": 0.000001}
del test
