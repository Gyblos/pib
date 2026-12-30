"""Programming exercises from Exercism (Python and Go), as picked by Aider's polyglot benchmark.

They are public and nobody on this project wrote them. They are downloaded once, at a fixed commit, to
~/.cache/pib-bench. The agent gets the instructions and the empty solution; the tests stay hidden.
"""
import json
import os
import subprocess

REPO = "https://github.com/Aider-AI/polyglot-benchmark.git"
COMMIT = "7e0611e77b54e2dea774cdc0aa00cf9f7ed6144f"
FOLDER = os.path.expanduser("~/.cache/pib-bench/polyglot")
LANGUAGES = ("python", "go")
# Their tests pass before writing anything: they ask to tidy up code or to write tests.
LEFT_OUT = {"go/counter", "go/ledger", "go/markdown"}
PROMPT = ("Implement what INSTRUCTIONS.md asks for in {files}. Keep the names and signatures that are already there. "
          "Use only the standard library. Your work will be checked with tests that you can't see.")
CHECK = {
    "python": 'python3 -m unittest "$(basename {test} .py)"',
    "go": "go test ./...",
}


def fetch():
    if not os.path.isdir(FOLDER):
        os.makedirs(FOLDER)
        subprocess.run(["git", "init", "-q", FOLDER], check=True)
    have = subprocess.run(["git", "-C", FOLDER, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    if have != COMMIT:
        subprocess.run(["git", "-C", FOLDER, "fetch", "-q", "--depth", "1", REPO, COMMIT], check=True)
        subprocess.run(["git", "-C", FOLDER, "checkout", "-q", "-f", COMMIT], check=True)


class Exercise:
    """`given`, `tests` and `solution` are name -> bytes; `check` is the command that runs the tests."""

    def __init__(self, language, name):
        folder = os.path.join(FOLDER, language, "exercises", "practice", name)

        def load(path):
            with open(os.path.join(folder, path), "rb") as f:
                return f.read()

        files = json.loads(load(".meta/config.json"))["files"]
        docs = [f".docs/{n}.md" for n in ("introduction", "instructions", "instructions.append")]
        self.given = {"INSTRUCTIONS.md": b"\n".join(load(d) for d in docs if os.path.exists(os.path.join(folder, d)))}
        self.tests, stubs = {}, [f for f in files["solution"] if f != "go.mod"]
        for path in sorted(os.listdir(folder)):
            if path.startswith(".") or not os.path.isfile(os.path.join(folder, path)):
                continue
            hidden = path in files["test"] or path.endswith(("_test.go", "_test.py"))
            (self.tests if hidden else self.given)[path] = load(path)
        if "go.mod" in self.given:  # put back for the check, whatever the agent did with it
            self.tests["go.mod"] = self.given["go.mod"]
        self.solution = {stubs[0]: load(files["example"][0])}
        self.prompts = [PROMPT.format(files=" and ".join(stubs))]
        self.check = CHECK[language].format(test=files["test"][0])


def load_all():
    fetch()
    return {f"{lang}/{name}": Exercise(lang, name) for lang in LANGUAGES
            for name in sorted(os.listdir(os.path.join(FOLDER, lang, "exercises", "practice"))) if f"{lang}/{name}" not in LEFT_OUT}
