"""What a review of the code pointed at: folders that are not taken for others. Run by tests/e2e.py."""
import os

from e2e import call, project, say, scn, settings
from e2e_leaders import do, end, start


def last(box):
    """The system prompt of the last request."""
    return box.mock.system()


def test_review_approve_is_not_for_the_folder_of_a_session(box):
    """`--approve` is for the folder pib is started in, not for the one a session goes on in."""
    other = os.path.join(box.root, "other")
    os.makedirs(other)
    project(box, other)
    project(box)
    own = os.path.join(box.root, "own.jsonl")
    here, box.work = box.work, other
    box.pib("-p", "--no-approve", "--session", own, scn(say("one")))
    box.work = here
    p = box.pib("-p", "--approve", "--session", own, scn(say("two")))
    assert "Going on in" in p.stderr, p.stderr
    assert "PROJECT-RULE" not in last(box), "a folder was trusted that nobody spoke of"
    assert "not trusted" in p.stderr and "--approve is only for the folder" in p.stderr, p.stderr
    # From that folder it counts, and so it does by another name of it.
    os.symlink(other, os.path.join(box.root, "link"))
    for box.work in (other, os.path.join(box.root, "link")):
        p = box.pib("-p", "--approve", "--session", own, scn(say("three")))
        assert "PROJECT-RULE" in last(box) and "Going on in" not in p.stderr, p.stderr


def prompts(box, folder, whose):
    """Files with the same names in every folder, each with a word of its own."""
    box.write("extra.md", f"Extra of {whose}.", folder)
    box.write("whole.md", f"Whole of {whose}.", folder)
    box.write("skill/SKILL.md", f"---\nname: given\ndescription: Skill of {whose}\n---\nx", folder)


GIVEN = ["--append-system-prompt", "extra.md", "--skill", "skill"]


def test_review_given_files_are_those_of_the_first_folder(box):
    """A relative path on the command line means the same for every session, wherever it works."""
    other = os.path.join(box.root, "home", "api")
    prompts(box, box.work, "the start")
    prompts(box, other, "the other")
    t = start(box, *GIVEN)
    do(t, scn(say("first")) + "\r", r"first\s*\n")
    assert "Extra of the start." in last(box) and "Skill of the start" in last(box), last(box)
    do(t, "/leader ~/api\r", r"2 api +~/api")
    do(t, scn(say("second")) + "\r", r"second\s*\n")
    assert "of the other" not in last(box) and "Extra of the start." in last(box) and "Skill of the start" in last(box), last(box)
    end(t)
    # A thread that is sent elsewhere.
    task = scn(say("away"))
    box.pib("-p", "--threads", "--system-prompt", "whole.md", *GIVEN, scn(call("thread_spawn", task=task, cwd=other), call("thread_wait"), say("DONE")))
    (system,) = [q["system"] for q in box.mock.requests() if q.get("lastUser") == task]
    assert "Whole of the start." in system and "Extra of the start." in system and "of the other" not in system, system
    # A session that goes on in its own folder.
    own = os.path.join(box.root, "own.jsonl")
    here, box.work = box.work, other
    box.pib("-p", "--session", own, scn(say("one")))
    box.work = here
    box.pib("-p", "--session", own, *GIVEN, scn(say("two")))
    assert "Extra of the start." in last(box) and "of the other" not in last(box), last(box)
    # What is no file is still text.
    box.pib("-p", "--no-session", "--append-system-prompt", "Be kind.", scn(say("three")))
    assert "Be kind." in last(box)


def test_review_thread_without_its_worktree(box):
    """One that asked for a folder of its own never works in the one of everybody."""
    task = scn(call("bash", command="echo here >>shared.txt"), say("worked"))
    more = lambda: call("thread_send", to="t1", message=scn(call("bash", command="echo here >>shared.txt"), say("worked")))
    p = box.pib("-p", "--threads", scn(call("thread_spawn", task=task, name="apart", worktree=True), more(), call("thread_wait"), say("END")))
    assert p.stdout == "END\n", p
    said = "\n".join(r["text"] for q in box.mock.requests() for r in q["toolResults"])
    assert "Cannot create a worktree" in said and "has no folder" in said, said
    p = box.pib("-p", "--threads", "-c", scn(more(), call("thread_wait"), say("END")))
    assert p.stdout == "END\n", p
    assert not os.path.exists(os.path.join(box.work, "shared.txt")), "it worked in the shared folder"


def test_review_session_folder_is_the_same_for_every_leader(box):
    """`--session-dir` with a relative path is one folder, not one in each place."""
    other = os.path.join(box.root, "home", "api")
    os.makedirs(other)
    t = start(box, "--session-dir", "kept")
    do(t, scn(say("first")) + "\r", r"first\s*\n")
    do(t, "/leader ~/api\r", r"2 api +~/api")
    do(t, scn(say("second")) + "\r", r"second\s*\n")
    end(t)
    assert not os.path.exists(os.path.join(other, "kept"))
    assert len([f for f in os.listdir(os.path.join(box.work, "kept")) if f.endswith(".jsonl")]) == 2


def test_review_session_that_was_cut(box):
    """A session whose last line was cut, even inside a letter, opens and keeps what is said next."""
    own = os.path.join(box.root, "own.jsonl")
    box.pib("-p", "--session", own, scn(say("one")))
    with open(own, "ab") as f:
        f.write(b'{"type":"message","id":"cut","message":{"role":"user","content":"caf\xc3')
    box.pib("-p", "--session", own, scn(say("two")))
    box.pib("-p", "--session", own, scn(say("three")))
    assert box.mock.requests()[-1]["messages"] == 5, box.mock.requests()[-1]
