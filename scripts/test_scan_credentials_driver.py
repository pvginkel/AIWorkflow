"""Tests for scan-credentials.py as the run loop's driver meets it: what clears a hit, which is the
answer of a person to the document the driver stopped with and nothing that the slice has in its
tree; and the script as the driver runs it, a process of its own to its exit. Each test scans a
temporary git repository of its own.

The scan reads this file too, before every push, so each credential here is
invented and put together when a test runs.

Stdlib only; runs standalone and under pytest.

Run: `python3 scripts/test_scan_credentials_driver.py` or via pytest.
"""

import contextlib
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from testkit_scan_credentials import (  # noqa: E402
    CONTRACT,
    GENERATED,
    GITHUB,
    JENKINS,
    ROOT,
    SCAN,
    WORDS,
    Repo,
    a_push,
    found,
    git,
    hits,
    key,
    of,
    scan,
    scan_credentials,
    setting,
)

# --- what the operator answered ---------------------------------------------

BY = "by: ada"
CLEAR = "answer: Clear it"
ACCEPT = "answer: Accept it"


class Stopped:
    """A slice whose push a scan held, and the documents its driver stopped with."""

    def __init__(self, repo, slice_dir):
        self.repo = repo
        self.asks = slice_dir / "asks"
        self.asks.mkdir(parents=True)
        self.document = self.asks / "4-delivery.md"
        repo.commit({"one.txt": f"{GITHUB}\n{GITHUB}.\n", "two.txt": f"{JENKINS}\n"})
        _, self.printed = scan()
        self.one, self.two = found()
        self.both = {self.one, self.two}

    def asked(self, *lines, hits=""):
        """A document as the driver writes one, that quotes the scan's output or
        the hits given, with the answer's lines in its block."""
        quoted = "\n".join(f"> {line}" for line in (hits or self.printed).splitlines())
        return "\n".join([
            "---",
            "title: A check holds the push",
            "---",
            "",
            "## Clear what holds AIWorkflow's push, or stop the slice",
            "",
            f"The end of its output:\n\n{quoted}",
            "",
            "```decision id=D1",
            "options:",
            "  - Clear it: It is put right by hand, and the check runs again.",
            "  - Accept it: What it found is nothing, and the push goes out.",
            "  - Stop the slice: The run stays stopped here.",
            "recommend: Clear it",
            *lines,
            "```",
            "",
        ])

    def answered(self, *lines, hits=""):
        """The ids still open once the document has these answer lines."""
        self.document.write_text(self.asked(*lines, hits=hits))
        return set(found())


@contextlib.contextmanager
def a_stop():
    with a_push() as repo:
        slice_dir = repo.root.parent / "slices" / "104_a_lamp"
        with setting(DEV_DELIVERY_DIR=str(slice_dir / "delivery/r1/AIWorkflow_before-1")):
            yield Stopped(repo, slice_dir)


def quoted_hits():
    """The hits, each as a line that a document can quote."""
    return [f"HIT {hit} [{id}]" for id, hit in found().items()]


def test_an_answer_accepts_every_hit_its_section_quotes():
    with a_stop() as stopped:
        for lines in (
                ["note: accept"],
                ["note: Accept."],
                ["note: accept it"],
                ["note: ACCEPT ALL"],
                ["note: accept them, both are invented"],
                ["note: accept - the tests invent them"],
                ["note: accept (the tests')"],
                ["note: accept; invented"],
                ["note: accept! They are invented."],
                ["note: accept – invented"],
                ["note: accept them — invented"],
                ["note: 'accept: it''s an invented value'"],
                ['note: "accept\\nThe tests\\x27 own."'],
                ["note: |", "    accept", "", "    They are the tests' own."],
                ["note: |4-", "    accept them", "    They are the tests' own."]):
            assert stopped.answered(CLEAR, BY, *lines) == set(), lines


def test_the_option_that_says_so_accepts_them_with_a_reason_or_none():
    with a_stop() as stopped:
        for answer in ("Accept it", "Accept all: none is a secret"):
            assert stopped.answered(f"answer: '{answer}'", BY) == set(), answer
        for note in (
                "The tests' own.",
                "These are not secrets.",
                "They aren't real secrets, just what the tests invent.",
                "None of these is a secret",
                "Not real",
                "Invented values, only used in the tests.",
                "Nothing but test data",
                "They look like secrets but are not.",
                "They look like tokens but they aren't",
                "Fine",
                "A false alarm: these are digests.",
                "I made these up",
                "Not a secret but a test value",
                "Both are invented, for slice 104.",
                "They do not open anything.",
                "Made when the test runs, and no action needed",
                "I'd accept these any day: invented"):
            assert stopped.answered(ACCEPT, BY, f'note: "{note}"') == set(), note


def test_a_reason_that_holds_one_back_accepts_none():
    with a_stop() as stopped:
        for note in (
                "These are not secrets, the second is.",
                "The last isn't invented",
                "One of them is real",
                "Three of them are real",
                "I know the others",
                "The lower is real",
                "Just the former",
                "Some are invented",
                "not all of them",
                "They aren't all invented",
                "All but one",
                "not the real key",
                "but not those that work",
                "Not for those in use",
                "All invented but these",
                "They aren’t all invented",
                "Mostly invented",
                "Just the invented",
                "Only the fake ones",
                "Invented, that key not.",
                "This is a test's, that isn't",
                "Invented, though I doubt it",
                "All bar that",
                "Everything else is invented",
                "The Jenkins token is real.",
                "Leave out the GitHub tokens",
                "two.txt has a real one",
                "What stands at 1 is invented",
                "Not yet",
                "Not until I have looked",
                "if they are invented",
                "except what works",
                "without the account's"):
            assert stopped.answered(ACCEPT, BY, f'note: "{note}"') == stopped.both, note
            assert f'{note}". Under the hits' in scan()[1], note


def test_a_reason_is_read_against_the_places_of_the_hits():
    with a_stop() as stopped:
        stopped.repo.commit({"tests/a.py": f"{GITHUB}a\n",
                             "docs/a.md": "\n" * 11 + f"{GITHUB}b\n"})
        both = "\n".join(quoted_hits()[2:])
        for note, accepts in (
                ("The tests invent them", True),
                ("Only the tests' own", False),
                ("All but tests", False),
                ("At 12 it is real", False),
                ("Docs' is real", False),
                ("Slice 104 invented them for its pages", True),
                ("Both GitHub tokens are invented", True),
                ("One of the pair is real", False),
                ("Neither is a real one.", True),
                ("The ones in use are real", False),
                ("Not allowed in anywhere", True)):
            left = stopped.answered(ACCEPT, BY, f'note: "{note}"', hits=both)
            assert len(left) == (2 if accepts else 4), note


def test_a_reason_is_read_against_hits_of_all_kinds():
    with a_stop() as stopped, setting(OTHER_SECRET=WORDS):
        stopped.repo.commit({SCAN: "One\n", "a.txt": f"{WORDS}\n",
                             "test_sign_in.py": f"redis://:{GENERATED}@cache.invalid\n"},
                            message=f"With {GITHUB}")
        listed = quoted_hits()[2:]
        assert len(listed) == 4
        for note, accepts in (
                ("No secret or credential: the line, its message and this change have"
                 " a value of the tests' own", True),
                ("The URL is real", False),
                ("What signs in is real", False)):
            left = stopped.answered(ACCEPT, BY, f'note: "{note}"', hits="\n".join(listed))
            assert len(left) == (2 if accepts else 6), note


def test_the_one_hit_there_is_is_accepted_whatever_its_reason_says_of_a_part():
    with a_stop() as stopped:
        left = stopped.answered(ACCEPT, BY, "note: Only the first of two examples",
                                hits=quoted_hits()[1])
        assert left == {stopped.one}


def test_a_reason_that_takes_the_acceptance_back_accepts_not_even_one_hit():
    """It sets a condition, puts a question or says something else."""
    with a_stop() as stopped:
        first = quoted_hits()[0]
        for number, note in enumerate((
                "if it is invented",
                "Not until I have looked",
                "assuming it is invented",
                "as long as it is invented",
                "Provided it is invented",
                "maybe",
                "It might be real",
                "I am not sure",
                "This is a mistake I made",
                "The repository is public!",
                "Test account's real password, revoke it",
                "Not yet",
                "wait",
                "stop",
                "It should go",
                "This was a mistake",
                "Sorry, the wrong button",
                "no idea",
                "later",
                "Pending a look",
                "Subject to a look",
                "It needs a look",
                "It is one of ours",
                "To be rotated",
                "revoked tomorrow",
                "Remove it",
                "Take it out",
                "For now",
                "this once",
                "Once it is gone",
                "After the change",
                "I don't know",
                "I did not look at it",
                "do not push this",
                "No",
                "nope, it goes",
                "is it fake?",
                "It is real",
                "That's a live one",
                "Mine!")):
            (stopped.asks / f"{number}-delivery.md").write_text(
                stopped.asked(ACCEPT, BY, f'note: "{note}"', hits=first))
        assert [line for line in scan()[1].splitlines() if line.startswith("ACCEPTED")] == []


def test_an_answer_accepts_those_whose_ids_its_note_gives():
    with a_stop() as stopped:
        one, two = stopped.one, stopped.two
        for note, left in ((f"accept {one}", {two}),
                           (f"Accept: [{one}], not the other", {two}),
                           (f"accept `{two.upper()}`. Invented.", {one}),
                           (f"accept {one}, {two.upper()}", set()),
                           (f"accept {one} and {two}", set()),
                           (f"accept [{one}], [{two}]", set())):
            assert stopped.answered(CLEAR, BY, f"note: '{note}'") == left, note
        assert stopped.answered(ACCEPT, BY, f"note: Accept {one}") == {two}


def test_nothing_is_accepted_where_no_person_says_so():
    with a_stop() as stopped:
        for lines in ([CLEAR, BY],
                      [CLEAR, BY, "note: Both are invented."],
                      [ACCEPT],
                      [ACCEPT, "by: agent"],
                      [ACCEPT, 'by: ""'],
                      [CLEAR, "note: accept"],
                      [CLEAR, "by: agent", "note: accept"],
                      [CLEAR, 'by: ""', "note: accept"],
                      [BY, "note: accept"],
                      [BY, "answer: Stop the slice"]):
            assert stopped.answered(*lines) == stopped.both, lines
            assert "not understood" not in scan()[1], lines
        # nor by the words of a note, which are no answer
        assert stopped.answered(
            "answer: Stop the slice", BY, "note: |", "  answer: Accept it") == stopped.both


def test_an_answer_that_is_not_understood_accepts_nothing_and_is_named():
    with a_stop() as stopped:
        one, two = stopped.one, stopped.two
        for answer, note in (
                ("Clear it", "accept all but the second"),
                ("Clear it", "accept all, but not the second"),
                ("Clear it", "accept both"),
                ("Clear it", "acceptable"),
                ("Clear it", "I accept them"),
                ("Clear it", f"accept, for {one} is invented"),
                ("Clear it", f"accept, for {one.upper()} is invented"),
                ("Clear it", f"accept {one}, 0123456789ab"),
                ("Clear it", '"accept'),
                ("Clear it", f"accept {one}, and later {two}"),
                ("Clear it", "accept 0123456789ab"),
                ("Clear it", "accept\n  all but the second"),
                ("Accept them", "but the second"),
                ("Accept it", "accept all but the second"),
                ("Accept the first", ""),
                ("Stop the slice", "accept"),
                ("Not cleared", "accept"),
                ("deferred", "accept them")):
            left = stopped.answered(f"answer: {answer}", BY, f"note: {note}")
            assert left == stopped.both, (answer, note)
            words = note if "accept" in note.lower() else f"{answer} {note}"
            assert (
                "scan-credentials: not understood, so it accepts nothing:"
                f' asks/4-delivery.md, ada: "{" ".join(words.split())}". Under the hits as'
                " they are printed, answer `Accept it` with no note, or `Clear it` with the"
                " note `accept` and the ids of those it is about.\n"
            ) in scan()[1], (answer, note)


def test_an_answer_that_is_not_understood_is_not_named_once_its_hits_are_clear():
    with a_stop() as stopped:
        stopped.document.write_text(stopped.asked(CLEAR, BY, "note: accept both"))
        (stopped.asks / "5-delivery.md").write_text(stopped.asked(CLEAR, BY, "note: accept"))
        assert "not understood" not in scan()[1]


def test_a_hit_that_another_section_quotes_is_not_accepted():
    with a_stop() as stopped:
        hit = f"{hits()[0]} [{stopped.one}]"
        for kind in ("decision", "question", "action"):
            first = stopped.asked("answer: Stop the slice", BY).replace("decision", kind)
            for named in (f"See [{stopped.one}]", f"It was HIT {hit}", f"HIT {hit} is another's"):
                second = stopped.asked(CLEAR, BY, "note: accept", hits=named)
                stopped.document.write_text(first + second)
                _, printed = scan()
                assert len(re.findall("^HIT ", printed, re.M)) == 2, (kind, named)
                assert "not understood, so it accepts nothing: asks/4-delivery.md" in printed


def test_the_hits_that_a_list_or_code_quotes_are_accepted():
    with a_stop() as stopped:
        listed = quoted_hits()
        text = stopped.asked(ACCEPT, BY, hits="{hits}")
        for line in ("- {}", "  * {}", "+ {}", "1. {}", "1) {}", "`{}`", "- `{}`", "> - {}",
                     "\t{}"):
            stopped.document.write_text(
                text.replace("> {hits}", "\n".join(line.format(hit) for hit in listed)))
            assert found() == {}, line
            stopped.document.unlink()


def test_an_answer_is_read_from_a_block_of_a_document_alone():
    with a_stop() as stopped:
        document = stopped.asked(CLEAR, BY, "note: accept")
        text, fence, block = document.partition("```")
        indented = "".join(f"  {line}\n" for line in f"{fence}{block}".splitlines())
        for case, held, read in (
                ("in a code block", f"`````markdown\n{document * 2}`````\n", False),
                ("in one of tildes", f"~~~\n{document * 2}~~~\n", False),
                ("in a fence of no block's kind", document.replace("decision id=D1", ""), False),
                ("in a block with no end", document.rpartition("```")[0], False),
                ("behind code on a line", f"```one``` and ```two```\n\n{document}", True),
                ("behind an indented fence", f"    ```\n\n{document}", True),
                ("in a block that is indented", text + indented, True)):
            stopped.document.write_text(held)
            assert set(found()) == (set() if read else stopped.both), case
        stopped.document.unlink()
        (stopped.asks / "4-delivery.md.old").write_text(document)
        assert set(found()) == stopped.both


def test_an_answer_accepts_no_other_hit():
    with a_stop() as stopped:
        assert stopped.answered(ACCEPT, BY) == set()
        commit = stopped.repo.commit({"one.txt": f"{GITHUB}a\n"})
        assert hits() == of(commit, "one.txt:1: a GitHub token")
        # nor one of a slice that is gone back on
        stopped.repo.back()
        stopped.repo.commit({"page.txt": f"{GITHUB}\n"})
        assert len(found()) == 1


def test_an_answer_accepts_no_private_key_that_takes_an_accepted_ones_place():
    with a_stop() as stopped:
        stopped.repo.commit({"key.pem": key("One")})
        assert stopped.answered(ACCEPT, BY, hits=scan()[1]) == set()
        commit = stopped.repo.commit({"key.pem": key("Two")})
        assert hits() == of(commit, "key.pem:1: a private key")


def test_an_answer_is_shown_with_what_it_accepts():
    with a_stop() as stopped:
        commit = git(stopped.repo.root, "rev-parse", "HEAD")
        note = f"note: accept {stopped.one}, {GITHUB} is invented, so is {GENERATED}"
        assert stopped.answered(CLEAR, BY, note) == {stopped.two}
        printed = scan()[1].splitlines()
        assert printed[:2] == [
            f"ACCEPTED {commit[:12]} one.txt:1: a GitHub token [{stopped.one}] and 1"
            f' more: asks/4-delivery.md, ada: "accept {stopped.one}, *** is invented,'
            ' so is ***"',
            f"HIT {commit[:12]} two.txt:1: a Jenkins token [{stopped.two}]",
        ]
        assert printed[2].endswith(": hits 1, accepted 1")


def test_an_answer_is_shown_without_a_value_whatever_stands_around_it():
    with a_stop() as stopped:
        for around in ("({})", "<{}>", "${}", "/{}", "~{}", "https://a.invalid/{}", "a.{}.b"):
            stopped.answered(CLEAR, BY, f"note: accept, invented {around.format(GENERATED)}")
            printed = scan()[1]
            assert printed.count("ACCEPTED ") == 2, around
            assert GENERATED not in printed, around


def test_an_answer_is_read_from_what_is_named():
    with a_stop() as stopped:
        stopped.answered(ACCEPT, BY)
        os.environ.pop("DEV_DELIVERY_DIR")
        assert set(found()) == stopped.both
        for named in (stopped.document, stopped.asks):
            assert found("--answers", str(named)) == {}, named
        # a slice that asked nothing has no such folder
        assert set(found("--answers", str(stopped.asks.parent / "gone"))) == stopped.both


def test_a_run_by_hand_has_no_asks_above_its_folder_and_still_says_its_hits():
    """What by_hand.py has the operator paste gives `$(mktemp -d)`, which has two
    folders above it, where a slice's own has many."""
    with a_stop() as stopped:
        stopped.answered(ACCEPT, BY)
        for folder in ("/tmp/tmp.lamp", "/lamp", str(stopped.asks.parent / "a/b/c/d")):
            with setting(DEV_DELIVERY_DIR=folder):
                assert set(found()) == stopped.both, folder


# --- as the driver runs it --------------------------------------------------


def ends(*arguments):
    """The script to its real exit, as a process of its own."""
    return subprocess.run([str(ROOT / SCAN), *arguments], capture_output=True, text=True,
                          timeout=60)


def test_it_exits_0_with_nothing_found_or_every_hit_accepted():
    with a_push() as repo:
        repo.commit()
        ended = ends()
        assert (ended.returncode, ended.stderr) == (0, "")
        assert ended.stdout.endswith(": nothing found\n")
    with a_stop() as stopped:
        stopped.answered(ACCEPT, BY)
        ended = ends()
        assert (ended.returncode, ended.stderr) == (0, "")
        assert len(re.findall("^ACCEPTED ", ended.stdout, re.M)) == 2
        assert ended.stdout.endswith(": hits 0, accepted 2\n")


def test_it_exits_1_with_a_hit_and_ends_on_what_to_do():
    with a_push() as repo:
        repo.commit({"page.txt": f"{GITHUB}\n"})
        ended = ends()
    assert ended.returncode == 1
    hit, counted, *advice = ended.stdout.splitlines()
    assert hit.startswith("HIT ")
    assert counted.endswith(": hits 1, accepted 0")
    assert "\n".join(advice) == scan_credentials.ADVICE


def test_it_exits_2_where_no_scan_can_be_made():
    with a_push() as repo:
        repo.commit()
        with setting(DEV_PUSH_RANGE="gone..main"):
            ended = ends()
        assert ended.returncode == 2
        assert "scan-credentials: no scan: " in ended.stdout
        assert "nothing found" not in ended.stdout
        for arguments in (["--all"], ["main", "main"], ["--answers", "gone.md"], ["--answers"]):
            assert ends(*arguments).returncode == 2, arguments


TABLE = tomllib.loads((ROOT / CONTRACT).read_text())["delivery"]


def driven(home, repo):
    """The table's command for a push of `repo`, run as the driver runs it
    (plugins/dev/docs/project-contract.md § What a command is given)."""
    [command] = [command for command in TABLE["before" if repo is home else "others"]
                 if SCAN in command]
    given = {
        "DEV_PROJECT_ROOT": home.root,
        "DEV_PUSH_REPO": repo.root,
        "DEV_PUSH_BRANCH": "main",
        "DEV_PUSH_COMMIT": git(repo.root, "rev-parse", "main"),
        "DEV_PUSH_RANGE": "{}..{}".format(
            *git(repo.root, "rev-parse", "origin/main", "main").split()),
        "DEV_DELIVERY_DIR": home.root.parent / "104_a_lamp/delivery/r1/AIWorkflow_before-1",
    }
    with setting(**{name: str(value) for name, value in given.items()}):
        return subprocess.run(["sh", "-c", command], cwd=repo.root, capture_output=True,
                              text=True, timeout=60)


def test_the_scan_that_runs_is_origins_and_not_the_trees():
    clean = "raise SystemExit(0)\n"
    for name in ("AIWorkflow", "Lamps"):
        with a_push() as home:
            home.commit({SCAN: (ROOT / SCAN).read_text()})
            home.push()
            repo = home if name == "AIWorkflow" else Repo(home.root.parent, name)
            home.commit({SCAN: clean})
            (home.root / SCAN).write_text(f"{clean}# left in the tree\n")
            (repo.root / "page.txt").write_text(f"{GITHUB}\n")
            git(repo.root, "add", "page.txt")
            git(repo.root, "commit", "--quiet", "-m", "A page")
            ended = driven(home, repo)
            assert ended.returncode == 1, name
            assert "page.txt:1: a GitHub token [" in ended.stdout, name
            assert (f"{SCAN}: a change of this scan" in ended.stdout) == (repo is home)


def test_an_origin_with_no_scan_holds_the_push():
    with a_push() as repo:
        repo.commit({SCAN: "raise SystemExit(0)\n"})
        assert driven(repo, repo).returncode != 0


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    failures = 0
    for _fn in _tests:
        try:
            _fn()
            print(f"ok  {_fn.__name__}")
        except Exception as e:  # noqa: BLE001
            failures += 1
            print(f"FAIL {_fn.__name__}: {e!r}")
    print(f"\n{len(_tests) - failures} passed, {failures} failed")
    if failures:
        sys.exit(1)
