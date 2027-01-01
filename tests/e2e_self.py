"""What pib carries of itself: the documentation, its source, and building the next one. Run by tests/e2e.py."""
import errno, os, re, shutil, signal, subprocess, time

from e2e import PIB, ROOT, call, say, scn

HAS_NOTE = "If this is about pib itself"
BLOOD_NOTE = "Blood, the programming language, is newer than what you know."
NO_BLOOD = {"PATH": "/usr/bin:/bin", "HOME": "/nowhere"}
GIT = ["git", "-c", "user.name=e", "-c", "user.email=e@example.invalid"]


def source(folder):
    """A copy of this source, with what git tracks when it is a repository."""
    if os.path.exists(os.path.join(ROOT, ".git")):
        names = subprocess.run(["git", "-C", ROOT, "ls-files", "-z"], check=True, capture_output=True, text=True).stdout.split("\0")[:-1]
    else:
        names = [os.path.relpath(os.path.join(d, f), ROOT) for d, _, files in os.walk(ROOT) for f in files if not re.search(r"/(bin|\.blood|__pycache__)(/|$)", d)]
    for name in names:
        os.makedirs(os.path.dirname(os.path.join(folder, name)), exist_ok=True)
        if os.path.exists(os.path.join(ROOT, name)):
            shutil.copy(os.path.join(ROOT, name), os.path.join(folder, name))
    return folder


def put(folder, name, text):
    path = os.path.join(folder, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


def files(folder):
    out = {}
    for at, _, names in os.walk(folder):
        for name in names:
            path = os.path.join(at, name)
            with open(path, "rb") as f:
                out[os.path.relpath(path, folder)] = f.read()
    return out


def run(box, *args, program=PIB, **env):
    for _ in range(50):
        try:
            return subprocess.run([program, *args], cwd=box.work, env={**box.env, **env}, capture_output=True, text=True, timeout=600)
        except OSError as e:
            # Just copied, and a program that another test started at that moment still has it open to write.
            if e.errno != errno.ETXTBSY:
                raise
            time.sleep(.1)
    raise AssertionError(f"{program} is busy")


with open(os.path.join(ROOT, "package.blood")) as f:
    PINNED = re.search(r'toolchain: "([^"]+)"', f.read())[1]


def builds(box):
    """Puts the compiler that the source asks for first, since it is not found from the home of a test.
    Returns a folder for temporary files that only this test uses."""
    box.env["PATH"] = os.path.expanduser(f"~/.blood/toolchains/v{PINNED}") + ":" + box.env["PATH"]
    folder = os.path.join(box.root, "tmp")
    os.makedirs(folder, exist_ok=True)
    box.env["TMPDIR"] = folder
    return folder


def test_self_plain(box):
    """`blood build` alone makes a pib that carries nothing, and says where it is."""
    said = run(box, "self")
    assert said.returncode == 0 and "pib self unpack <folder>" in said.stdout, said
    assert run(box, "self", "guide").stdout.startswith("HOW TO CHANGE PIB")
    assert run(box, "docs", "find").returncode == 2 and run(box, "self", "build").returncode == 2
    docs = run(box, "docs")
    if docs.returncode == 0:
        return  # The one under test was made by `pib self build`.
    assert "has it: https://blood-lang.org" in run(box, "docs", "blood", **NO_BLOOD).stderr
    assert run(box, "docs", "blood", "traps").stdout.startswith("Blood ")
    for args in (["docs"], ["docs", "usage"], ["docs", "find", "pib"]):
        p = run(box, *args, **NO_BLOOD)
        assert p.returncode == 1 and p.stdout == "" and "https://gilbertsahumada.github.io/pib/" in p.stderr, p
    p = run(box, "self", "unpack", "new")
    assert p.returncode == 1 and "https://github.com/gilbertsahumada/pib" in p.stderr and not os.listdir(box.work), p


def test_self_generations(box):
    """A pib builds the next one from the source it carries, and they are the same, byte for byte. Nothing private goes in."""
    left = builds(box)
    first = source(os.path.join(box.root, "first"))
    put(first, ".env", "KEY=PRIVATE-1")
    put(first, "drafts/post.md", "PRIVATE-2")
    put(first, "docs/assets/more.md", "PRIVATE-3")
    subprocess.run(["git", "init", "-q", first], check=True, env=box.env)
    subprocess.run([*GIT, "-C", first, "add", "-A", "-f"], check=True, env=box.env)
    put(first, "docs/untracked.md", "# PRIVATE-4")
    os.symlink("../.env", os.path.join(first, "docs/link.md"))
    subprocess.run([*GIT, "-C", first, "add", "docs/link.md"], check=True, env=box.env)
    before = files(first)
    p = run(box, "self", "build", first)
    assert p.returncode == 0 and "carries the" in p.stdout, p
    assert p.stderr == "Left out, because git does not track it: docs/untracked.md\n", p.stderr
    one = os.path.join(first, "bin/pib")
    after = files(first)
    assert os.stat(one).st_mode & 0o777 == 0o755 and after.pop("bin/pib") and after == before, "building changed the source"
    assert os.listdir(left) == [], os.listdir(left)

    docs = run(box, "docs", program=one)
    assert docs.returncode == 0 and re.search(r"^usage +Using pib: Installing, Commands", docs.stdout, re.M) and not re.search("^(index|untracked|link) ", docs.stdout, re.M), docs
    with open(os.path.join(ROOT, "docs/usage.md")) as f:
        page = f.read()
    assert run(box, "docs", "usage", program=one).stdout == run(box, "docs", "usage.md", program=one).stdout == page
    found = run(box, "docs", "find", "SPENDING", "threads", program=one).stdout.splitlines()
    assert found and all(re.match(r"[a-z/-]+:\d+: ", x) and "spending" in x.lower() and "threads" in x.lower() for x in found), found
    assert all(run(box, "docs", "find", f"PRIVATE-{n}", program=one).returncode == 1 for n in range(1, 5)) and "There is no page" in run(box, "docs", "nope", program=one).stderr

    # What it has of Blood is what the compiler says, and serves where there is none.
    guide = lambda *args, **env: run(box, "docs", "blood", *args, program=one, **env)
    theirs = subprocess.run(["blood", "guide", "traps"], cwd=first, env=box.env, check=True, capture_output=True, text=True).stdout
    assert guide("traps", **NO_BLOOD).stdout.endswith(theirs) and "no compiler answers here" in guide("traps", **NO_BLOOD).stdout.splitlines()[0]
    assert guide("traps").stdout.endswith(theirs) and "from the compiler that is installed" in guide("traps").stdout.splitlines()[0]
    # The version that the source asks for, whatever the usual one is here.
    assert guide(**NO_BLOOD).stdout.startswith(f"Blood {PINNED}, "), guide(**NO_BLOOD).stdout
    assert re.search(r"^overview +\S", guide(**NO_BLOOD).stdout, re.M) and "has no topic" in guide("nope", **NO_BLOOD).stderr
    both = run(box, "docs", "find", "plugin", program=one, **NO_BLOOD).stdout + run(box, "docs", "find", "totality_violation", program=one, **NO_BLOOD).stdout
    assert re.search(r"^plugins:\d+: ", both, re.M) and re.search(r"^blood/traps:\d+: ", both, re.M), both

    second = os.path.join(box.root, "second")
    assert run(box, "self", "unpack", second, program=one).returncode == 0
    got = files(second)
    assert "src/main.blood" in got and "CONTRIBUTING.md" in got and all(before[name] == text for name, text in got.items()), sorted(got)
    assert not any(b"PRIVATE-1" in t and not n.startswith("tests/") for n, t in got.items()) and "docs/link.md" not in got and not any("blood-guide" in n for n in got) and not any(re.search(r"drafts|assets|results|\.(png|gif|svg|ttf|woff2)$", n) for n in got), sorted(got)
    again = run(box, "self", "unpack", second, program=one)
    assert again.returncode == 1 and "is not empty" in again.stderr and files(second) == got
    p = run(box, "self", "build", second, program=one)
    assert p.returncode == 0, p
    with open(one, "rb") as a, open(os.path.join(second, "bin/pib"), "rb") as b:
        assert a.read() == b.read(), "the next generation is another program"


def test_self_build_that_fails(box):
    """What can't be built, or is stopped, leaves the folder as it was and nothing behind."""
    left = builds(box)
    folder = source(os.path.join(box.root, "source"))
    put(folder, "bin/pib", "the one before")
    before = files(folder)
    p = run(box, "self", "build", folder, **NO_BLOOD)
    assert p.returncode == 1 and "https://blood-lang.org" in p.stderr, p

    # A topic that can't be read stops it.
    real = shutil.which("blood", path=box.env["PATH"])
    put(box.root, "fake/blood", f"""#!/bin/sh\ncase "$*" in *"guide traps"*) exit 1;; esac\nexec '{real}' "$@"\n""")
    os.chmod(os.path.join(box.root, "fake/blood"), 0o755)
    p = run(box, "self", "build", folder, PATH=f"{box.root}/fake:/usr/bin:/bin")
    assert p.returncode == 1 and "`blood guide traps` fails" in p.stderr and files(folder) == before and os.listdir(left) == [], p

    build = subprocess.Popen([PIB, "self", "build", folder], env=box.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    until = time.time() + 20
    while time.time() < until and not [d for d in os.listdir(left) if os.path.exists(os.path.join(left, d, "db"))]:
        time.sleep(0.02)
    build.send_signal(signal.SIGTERM)
    out, err = build.communicate(timeout=30)
    assert build.returncode == 130 and out == "" and "stays as it was" in err, (build.returncode, out, err)
    assert os.listdir(left) == [] and files(folder) == before

    put(folder, "src/main.blood", "namespace pib;\npub fn main() -> u8 { nothing_like_this() }\n")
    before = files(folder)
    p = run(box, "self", "build", folder)
    assert p.returncode == 1 and "It does not compile:" in p.stderr and "nothing_like_this" in p.stderr, p
    assert os.listdir(left) == [] and files(folder) == before
    # Not the one that runs, nor what is not pib's, nor where git can't say what is private.
    shutil.copy(PIB, os.path.join(folder, "bin/pib"))
    p = run(box, "self", "build", folder, program=os.path.join(folder, "bin/pib"))
    assert p.returncode == 1 and "is the pib that is running" in p.stderr, p
    assert "does not have the source of pib" in run(box, "self", "build", box.work).stderr
    put(folder, ".git", "gitdir: /nowhere")
    assert "git does not say which files are its own" in run(box, "self", "build", folder).stderr


def notes(box, text=HAS_NOTE, since=0):
    """For each request, how many times the conversation in it has the note."""
    return [str(box.mock.body(i)["messages"]).count(text) for i in range(since, len(box.mock.requests()))]


def test_self_note(box):
    """A message that names pib tells the model where pib explains itself: once in a session, and no other message does."""
    ask = lambda *args: box.pib("-p", *args)
    ask("fix the build", "el PIB de Chile", "open src/pib.ts", "how do I change the colors of pib?", "and pib's font?")
    assert notes(box) == [0, 0, 0, 1, 1], notes(box)
    said = box.mock.requests()[3]["lastUser"]
    assert f"ask '{os.path.realpath(PIB)}': `docs` lists its documentation" in said and "`self guide` says how to change it" in said, said
    # Nor when the session goes on.
    ask("-c", "pib again")
    assert notes(box)[-1] == 1
    since = len(box.mock.requests())
    ask("--no-session", "-xt", "bash", "how fast is pib?")
    ask("--no-session", "make a plugin for pib")
    assert notes(box, since=since) == [0, 0] and notes(box, "plugins guide", since) == [0, 1]
    # In the processes of the threads too, which get it for what they are asked.
    since = len(box.mock.requests())
    ask("--threads", scn(call("thread_spawn", task="look at pib " + scn(say("done")), name="t"), call("thread_wait"), say("END")))
    assert 1 in notes(box, since=since), notes(box, since=since)


def test_self_note_of_blood(box):
    """Blood is newer than what a model knows: it is told where to learn it when the project or the message is
    about it, once in a session, threads included, and never otherwise."""
    ask = lambda *args, **env: box.pib("-p", *args, **env)
    ask("fix the build", "a form for blood pressure", "write a function in Blood that adds", "and in src/main.blood")
    assert notes(box, BLOOD_NOTE) == [0, 0, 1, 1], notes(box, BLOOD_NOTE)
    assert f"run '{os.path.realpath(PIB)}' docs blood overview" in box.mock.requests()[2]["lastUser"]
    assert BLOOD_NOTE not in box.mock.system() and "docs blood" not in box.mock.system()

    # In a project in Blood any message brings it, but not to who can't run anything.
    put(box.work, "package.blood", 'Package { name: "x" }\n')
    since = len(box.mock.requests())
    ask("fix the build", "and the tests")
    ask("-c", "go on")
    ask("--no-session", "-xt", "bash", "fix the build")
    assert notes(box, BLOOD_NOTE, since) == [1, 1, 1, 0], notes(box, BLOOD_NOTE, since)
    # The threads are the ones that write.
    since = len(box.mock.requests())
    ask("--threads", scn(call("thread_spawn", task="part one " + scn(say("done")), name="t"), call("thread_wait"), say("END")))
    asked = [box.mock.body(i)["messages"] for i in range(since, len(box.mock.requests()))]
    part = [m for m in asked if any(x["role"] == "user" and str(x["content"]).count("part one") and "thread_spawn" not in str(x["content"]) for x in m)]
    assert part and all(str(m).count(BLOOD_NOTE) == 1 for m in asked), [str(m).count(BLOOD_NOTE) for m in asked]
    # Below the root of its repository too, and a command of the user keeps its arguments.
    subprocess.run(["git", "init", "-q", box.work], check=True, env=box.env)
    put(box.work, "web/x", "")
    put(box.agent, "prompts/look.md", "Look at $ARGUMENTS and no more")
    p = subprocess.run([PIB, "-p", "--no-session", "/look a b"], cwd=os.path.join(box.work, "web"), env=box.env, input="", capture_output=True, text=True, timeout=60)
    said = box.mock.requests()[-1]["lastUser"]
    assert p.returncode == 0 and said.startswith("Look at a b and no more\n\n<pib-note>\n" + BLOOD_NOTE), said
