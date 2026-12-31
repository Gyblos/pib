"""Talking to pib, with a stand-in for `pib-ear`: no microphone is opened and nothing is downloaded."""
import json, os, re, signal, sys, time

from e2e import ROOT, settings
from e2e_tui import CTRL_C, ENTER, ESC, Ui, read

VOICE = "\x12"
UNDO = "\x1f"

# Says what is in the file `script`, a line at a time. `stop` waits for that order and `wait` forever.
EAR = f"""#!{sys.executable}
import json, os, sys, time
here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "asked"), "a") as f:
    f.write(json.dumps({{"pid": os.getpid(), "args": sys.argv[1:], "env": dict(os.environ)}}) + "\\n")
for line in open(os.path.join(here, "script")):
    line = line.strip()
    if line == "stop":
        if sys.stdin.readline().strip() != "stop": sys.exit(0)
    elif line == "wait": time.sleep(60)
    elif line == "pause": time.sleep(0.5)
    elif line.startswith("die"): sys.exit(line[4:])
    else: print(line, flush=True)
"""


def ear(box, *says, models=True):
    """Installs the stand-in, which will say this."""
    bin = os.path.join(box.agent, "bin")
    os.chmod(box.write("pib-ear", EAR, bin), 0o755)
    hears(box, *says)
    if models:
        box.write("en-es-it-pt.tzf", "a model", os.path.join(bin, "pib-ear-models"))


def hears(box, *says):
    box.write("script", "\n".join(s if isinstance(s, str) else json.dumps(s) for s in says) + "\n", os.path.join(box.agent, "bin"))


def asked(box):
    return [json.loads(line) for line in read(os.path.join(box.agent, "bin"), "asked").splitlines()]


def text(said):
    return {"type": "text", "text": said}


def final(said, heard=None, language="es"):
    return {"type": "final", "text": said, "heard": said if heard is None else heard, "language": language}


LISTENING = {"type": "listening"}


def gone(pid):
    for _ in range(50):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.05)
    return False


def nothing_sent(box):
    assert not box.mock.requests(), box.mock.requests()


def test_voice_writes_at_the_cursor(box):
    ear(box, LISTENING, {"type": "level", "level": 99}, text("Arregla los"), text("Arregla los tests su armis"), "stop",
        final("Arregla los tests, su armis catorce."))
    box.env["LANG"] = "es_CL.UTF-8"
    ui = Ui(box)
    ui.do("ya: pronto" + "\x1b[D" * 7)
    ui.do(VOICE, r"Listening ▁+█ 0:0\d")
    ui.see(r"▌ ya: Arregla los tests swarm it pronto")
    ui.see(r"Ctrl\+R writes it · Escape cancels")
    ui.do(VOICE, r"▌ ya: Arregla los tests, swarm it 14\. pronto")
    ui.see(r'"su armis" is now "swarm it", "catorce" is now "14"')
    # What pib put right goes back first, and then all of it.
    ui.do(UNDO, r"▌ ya: Arregla los tests, su armis catorce\. pronto")
    ui.do(UNDO, r"▌ ya: pronto")
    time.sleep(0.3)
    nothing_sent(box)
    # What it is told, and what it isn't.
    args = asked(box)[0]["args"]
    assert args == ["--models", os.path.join(box.agent, "bin", "pib-ear-models"), "--language", "es,en,it,pt",
                    "--words", "swarm it,zerg it,megacook,grind it,delusional", "--mic"], args
    # Into an empty box, and only Enter sends it. The language spoken last is the likeliest now.
    ui.do(CTRL_C)
    hears(box, LISTENING, "stop", final("Plant beans", language="en"))
    ui.do("/voice\r", r"Speak\. Nothing is sent until you press Enter")
    ui.do(VOICE, r"▌ Plant beans")
    nothing_sent(box)
    ui.do(ENTER, r"noted:\s*Plant beans")
    ui.do(VOICE, r"Listening")
    ui.do(VOICE, r"▌ Plant beans")
    assert asked(box)[2]["args"][3] == "en,es,it,pt"
    ui.leave()


def test_voice_cancels(box):
    ear(box, LISTENING, text("this was a mistake"), "wait")
    ui = Ui(box)
    ui.do("half a thought")
    for n, key in enumerate((ESC, CTRL_C)):
        ui.do(VOICE, r"▌ half a thought this was a mistake")
        ui.do(key, r"▌ half a thought *\n", last=12)
        ui.see(r"Nothing was written")
        assert gone(asked(box)[n]["pid"])
    # While the last words are on their way, too.
    hears(box, LISTENING, "stop", "wait")
    ui.do(VOICE, r"Listening")
    ui.do(VOICE, r"Writing the last words")
    ui.do(ESC, r"mock\w*/\S+ ", last=8)
    assert gone(asked(box)[2]["pid"])
    # The microphone doesn't stay open behind a pib that ends.
    hears(box, LISTENING, "wait")
    ui.do(VOICE, r"Listening")
    os.kill(ui.t.pid, signal.SIGTERM)
    ui.t.close()
    assert gone(asked(box)[3]["pid"])
    nothing_sent(box)


def test_voice_keys_wait_for_the_text(box):
    ear(box, LISTENING, text("add tests"), "stop", "pause", final("Add tests"))
    ui = Ui(box)
    # Enter ends it and does not send, however often it is pressed.
    ui.do(VOICE, r"▌ add tests")
    ui.do(ENTER + ENTER, r"▌ Add tests")
    time.sleep(0.3)
    nothing_sent(box)
    ui.do(CTRL_C)
    # What is typed comes after what was said.
    ui.do(VOICE, r"▌ add tests")
    ui.do(" for it", r"▌ Add tests for it")
    ui.do(ENTER, r"noted:\s*Add tests for it")
    ui.leave()


def test_voice_failures(box):
    ear(box, {"type": "error", "message": "There is no microphone"})
    ui = Ui(box)
    ui.do("kept")
    ui.do(VOICE, r"There is no microphone")
    ui.see(r"▌ kept *\n")
    hears(box, LISTENING, text("lost"), "die: a bad day")
    ui.do(VOICE, r"pib-ear ended before it should: a bad day")
    ui.see(r"▌ kept *\n", last=12)
    hears(box, LISTENING, {"type": "silent"}, "stop", final(""))
    ui.do(VOICE, r"gives only silence")
    ui.do(VOICE, r"Nothing was heard")
    ui.see(r"▌ kept *\n", last=12)
    ui.do(CTRL_C)
    # Lines that make no sense are no reason to stop, and what controls a terminal doesn't reach it.
    hears(box, "no json", "[]", LISTENING, "stop", final("a \x1b[31mred\nword"))
    ui.do(VOICE, r"Listening")
    ui.do(VOICE, r"▌ a red word")
    ui.do(CTRL_C)
    # Without the program it says what to do.
    os.remove(os.path.join(box.agent, "bin", "pib-ear"))
    ui.do("/voice\r", r"Voice needs pib-ear[\s\S]*sh voice/build\.sh")
    ui.leave()


def test_voice_language_setting(box):
    ear(box, LISTENING, "stop", final("ciao", language="it"))
    settings(box, voiceLanguage="it, es")
    box.env["OPENAI_API_KEY"] = "sk-not-for-the-ear"
    ui = Ui(box)
    ui.do(VOICE, r"Listening[^\n]* · it,es · ")
    ui.do(VOICE, r"▌ ciao")
    ui.do(CTRL_C)
    ui.do("/settings\r", r"The language you speak to pib +it,es")
    ui.do("language you speak", r"\(1/\d+\)")
    ui.do(ENTER, r"language you speak to pib +auto")
    ui.do(ENTER + ENTER, r"language you speak to pib +es")
    ui.do(ESC)
    assert json.loads(read(box.agent, "settings.json"))["voiceLanguage"] == "es"
    ui.do(VOICE, r"Listening[^\n]* · es · ")
    ui.do(ESC)
    runs = asked(box)
    assert [r["args"][3] for r in runs] == ["it,es", "es"], runs
    assert not any("sk-not-for-the-ear" in v for r in runs for v in r["env"].values())
    ui.leave()


def test_voice_download(box):
    """The models are asked for first, checked, and nothing of a failed download stays."""
    ear(box, LISTENING, "stop", final("ready to talk"), models=False)
    bin, tools = os.path.join(box.agent, "bin"), os.path.join(box.root, "tools")
    with open(os.path.join(ROOT, "src", "voice_setup.blood")) as f:
        pinned = dict(re.findall(r"^(\S+\.\S+) \d+ ([0-9a-f]{64})$", f.read(), re.M))
    assert len(pinned) == 3, pinned

    def stand_in(name, script):
        os.chmod(box.write(name, "#!/bin/sh\n" + script, tools), 0o755)

    def left():
        return sorted(n for n in os.listdir(bin) if n not in ("asked", "script"))

    asks = r"Voice needs a model, once: 38 MB from huggingface\.co"
    # The "models" are small, and the sum is right for those that say so.
    curl = f'eval "url=\\${{$#}}"; echo "$url" >>"{box.root}/urls"; while [ "$1" != -o ]; do shift; done; %s; echo "model ${{url##*/}}" | gzip >"$2"\n'
    stand_in("curl", curl % ":")
    stand_in("sha256sum", "case $(gunzip) in\n" + "".join(f'"model {n}.gz") echo "{s}  -" ;;\n' for n, s in pinned.items()) + '*) echo "0bad  -" ;;\nesac\n')
    box.env["PATH"] = f"{tools}:{box.env['PATH']}"
    offline = box.env.pop("PI_OFFLINE", "1")

    ui = Ui(box)
    ui.do(VOICE, asks)
    ui.do(ESC)
    ui.do(VOICE, asks)
    ui.do("\x1b[B" + ENTER)
    assert not os.path.exists(os.path.join(box.root, "urls"))
    # It can be stopped, and meanwhile pib works.
    stand_in("curl", curl % 'echo part >"$2"; sleep 60')
    ui.do(VOICE, asks)
    ui.do(ENTER, r"Getting the voice model · 0% of 38 MB · Ctrl\+R stops it")
    ui.ask("meanwhile")
    assert len(left()) == 2, left()
    ui.do(VOICE, r"Stopped getting the voice model")
    assert left() == ["pib-ear"], left()
    # A file that isn't the expected one.
    stand_in("curl", curl.replace("model ", "poison ") % ":")
    ui.do(VOICE, asks)
    ui.do(ENTER, r"was not installed: en-es-it-pt\.tzf\.gz does not have the\s+expected\s+SHA-256")
    assert left() == ["pib-ear"], left()
    # No connection.
    stand_in("curl", "exit 6\n")
    ui.do(VOICE, asks)
    ui.do(ENTER, r"could not be downloaded from\s+huggingface\.co")
    assert left() == ["pib-ear"], left()
    # And then it works. The microphone waits until the user asks again.
    stand_in("curl", curl % ":")
    ui.do(VOICE, asks)
    ui.do(ENTER, r"Voice is ready: Ctrl\+R starts and stops listening")
    assert left() == ["pib-ear", "pib-ear-models"], left()
    assert sorted(os.listdir(os.path.join(bin, "pib-ear-models"))) == sorted(pinned)
    assert not os.path.exists(os.path.join(bin, "asked"))
    urls = read(box.root, "urls").split()[-3:]
    assert urls == [f"https://huggingface.co/TelegramMessenger/TinyASR/resolve/0b8ad96c026b90e3d47e20fa2b3d7b0c87a68239/models/{n}.gz" for n in pinned], urls
    ui.do(VOICE, r"Listening")
    ui.do(VOICE, r"▌ ready to talk")
    ui.leave()

    # Without a connection nobody is asked.
    os.remove(os.path.join(bin, "pib-ear-models", "en-es-it-pt.tzf"))
    box.env["PI_OFFLINE"] = offline
    ui = Ui(box)
    ui.do(VOICE, r"Voice needs a model that is not here yet, and pib is offline")
    ui.leave()
