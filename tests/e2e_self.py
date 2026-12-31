"""What pib carries of itself: the documentation, its source, and building the next one. Run by tests/e2e.py."""
import os, re, shutil, signal, subprocess, time

from e2e import PIB, ROOT, call, say, scn

HAS_NOTE = "If this is about pib itself"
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
    return subprocess.run([program, *args], cwd=box.work, env={**box.env, **env}, capture_output=True, text=True, timeout=600)


def temp(box):
    """A folder for temporary files that only this test uses."""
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
    for args in (["docs"], ["docs", "usage"], ["docs", "find", "pib"]):
        p = run(box, *args)
        assert p.returncode == 1 and p.stdout == "" and "https://gyblos.github.io/pib/" in p.stderr, p
    p = run(box, "self", "unpack", "new")
    assert p.returncode == 1 and "https://github.com/Gyblos/pib" in p.stderr and not os.listdir(box.work), p


def test_self_generations(box):
    """A pib builds the next one from the source it carries, and they are the same, byte for byte. Nothing private goes in."""
    left = temp(box)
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
    assert found and all(re.match(r"[a-z-]+:\d+: ", x) and "spending" in x.lower() and "threads" in x.lower() for x in found), found
    assert run(box, "docs", "find", "PRIVATE-", program=one).returncode == 1 and "There is no page" in run(box, "docs", "nope", program=one).stderr

    second = os.path.join(box.root, "second")
    assert run(box, "self", "unpack", second, program=one).returncode == 0
    got = files(second)
    assert "src/main.blood" in got and "CONTRIBUTING.md" in got and all(before[name] == text for name, text in got.items()), sorted(got)
    assert not any(b"PRIVATE-1" in t and not n.startswith("tests/") for n, t in got.items()) and "docs/link.md" not in got and not any(re.search(r"drafts|assets|results|\.(png|gif|svg|ttf|woff2)$", n) for n in got), sorted(got)
    again = run(box, "self", "unpack", second, program=one)
    assert again.returncode == 1 and "is not empty" in again.stderr and files(second) == got
    p = run(box, "self", "build", second, program=one)
    assert p.returncode == 0, p
    with open(one, "rb") as a, open(os.path.join(second, "bin/pib"), "rb") as b:
        assert a.read() == b.read(), "the next generation is another program"


def test_self_build_that_fails(box):
    """What can't be built, or is stopped, leaves the folder as it was and nothing behind."""
    left = temp(box)
    folder = source(os.path.join(box.root, "source"))
    put(folder, "bin/pib", "the one before")
    before = files(folder)
    p = run(box, "self", "build", folder, PATH="/usr/bin:/bin")
    assert p.returncode == 1 and "https://blood-lang.org" in p.stderr, p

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
    assert f"'{os.path.realpath(PIB)}' docs lists its documentation" in said and f"'{os.path.realpath(PIB)}' self guide says how to change it" in said, said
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
