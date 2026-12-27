#!/usr/bin/env python3
"""Tests for scan-credentials.py — the scan of a push for credentials: what is a
hit and where it is said to be, what is none, the id each has and the range it
reads. What clears a hit, and the script as the run loop's driver runs it, is
test_scan_credentials_driver.py's. Each test scans a temporary git repository of
its own.

The scan reads this file too, before every push, so each credential here is
invented and put together when a test runs.

Stdlib only; runs standalone and under pytest.

Run: `python3 scripts/test_scan_credentials.py` or via pytest.
"""

import base64
import contextlib
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import quote, quote_plus

sys.path.insert(0, str(Path(__file__).resolve().parent))

from testkit_scan_credentials import (  # noqa: E402
    ALL,
    CONTRACT,
    GENERATED,
    GITHUB,
    JENKINS,
    KEY,
    LITERAL,
    MIXED,
    NO_CREDENTIALS,
    OF_ONE_LENGTH,
    SCAN,
    TOKENS,
    WITH_NO_PREFIX,
    WORDS,
    Repo,
    _of,
    a_file_each,
    a_push,
    found,
    git,
    hits,
    key,
    of,
    places,
    scan,
    scan_credentials,
    setting,
)

# --- what is a hit ----------------------------------------------------------


def test_a_credential_is_named_by_its_commit_line_and_rule_and_never_printed():
    with a_push() as repo:
        commit = repo.commit(a_file_each(line for _, line in ALL))
        status, printed = scan()
    assert status == 1
    assert sorted(re.findall(r"^HIT (.*) \[\w+\]$", printed, re.M)) == of(
        commit, *(f"notes/{number:03}.txt:2: {rule}" for number, (rule, _) in enumerate(ALL)))
    assert [line for _, line in ALL if line in printed] == []
    assert GENERATED[:16] not in printed


def test_every_rule_has_a_credential_here():
    literals = {rule for rule, _ in scan_credentials.LITERALS}
    assert {rule for rule, _ in ALL} == {*scan_credentials.RULES, *literals}


def test_one_behind_an_escape_or_a_colour_code_is_a_hit():
    escapes = ["\\n", "\\t", "\\0", "\\u003c", "\\u003C", "\\x3a", "\\x3A"]
    before = ["KEY_", "KEY-", "\x1b[32m", "\x1b[m", *escapes, "%3A%2F", "%3a%2f"]
    tokens = [("a GitHub token", GITHUB), ("an OpenAI key", "sk-" + MIXED * 14),
              ("a Jenkins token", JENKINS), ("an OpenBao token", f"s.{GENERATED[:24]}")]
    lines = [(rule, f"{text}{token}") for rule, token in tokens for text in before]
    with a_push() as repo:
        repo.commit(a_file_each(line for _, line in lines))
        assert places() == [f"notes/{number:03}.txt:2: {rule}"
                            for number, (rule, _) in enumerate(lines)]


def test_one_with_a_prefix_of_its_own_is_a_hit_behind_other_characters():
    lines = [(rule, f"{before}{token}") for rule, token in TOKENS
             if rule not in WITH_NO_PREFIX for before in "xX9_"]
    with a_push() as repo:
        repo.commit(a_file_each(line for _, line in lines))
        assert sorted(places()) == [f"notes/{number:03}.txt:2: {rule}"
                                    for number, (rule, _) in enumerate(lines)]


def test_one_of_one_length_is_a_hit_before_an_underscore():
    tokens = [token for rule, token in TOKENS if rule in OF_ONE_LENGTH]
    with a_push() as repo:
        repo.commit(a_file_each(f"{token}_" for token in tokens))
        assert len(hits()) == len(tokens)


def test_a_longer_one_is_taken_whole():
    tokens = [token for rule, token in TOKENS if rule not in OF_ONE_LENGTH]
    with a_push() as repo:
        repo.commit({f"{token}zz.txt": "" for token in tokens})
        listed = hits()
    assert len(listed) == len(tokens)
    assert [hit for hit in listed if "***.txt, the path: " not in hit] == []


def test_a_telegram_bots_token_is_a_hit_in_its_url():
    token = "123456789" + ":AA" + MIXED * 11
    with a_push() as repo:
        commit = repo.commit({"page.txt": f"https://bot.invalid/bot{token}/send\n"})
        assert hits() == of(commit, "page.txt:1: a Telegram bot's token")


def test_a_literal_over_two_lines_is_a_hit():
    cases = {
        "a variable": f"- name: DB_PASSWORD\n  value: {GENERATED}",
        "a line's own": f"token =\nTHE_KEY_OF_ADA_TOKEN={GENERATED}",
        "in brackets": f'token = (\n    "{GENERATED}"\n)',
        "a block": f"password: |\n  {GENERATED}",
        "a list": f"tokens:\n  - {GENERATED}",
        "a folded one": f"password: >-\n  {GENERATED}",
        "its own": f'token =\nthe_password_of_ada = "{GENERATED}"',
        "before one that is none": f"password: |\n  {GENERATED} # token=an-invented-token",
    }
    with a_push() as repo:
        for case, lines in cases.items():
            repo.back()
            commit = repo.commit({"page.txt": f"{lines}\n"})
            assert hits() == of(commit, f"page.txt:2: {LITERAL}"), case


def test_a_literal_whose_name_stands_above_it_already_is_a_hit():
    with a_push() as repo:
        repo.commit({"page.txt": "- name: DB_PASSWORD\n  value: none\n"})
        commit = repo.commit({"page.txt": f"- name: DB_PASSWORD\n  value: {GENERATED}\n"})
        assert hits() == of(commit, f"page.txt:2: {LITERAL}")


def test_a_known_one_in_a_literal_is_that_one_alone():
    held = base64.b64encode(f"{KEY.format('')}\n{GENERATED}".encode()).decode()
    with a_push() as repo:
        for rule, value in (("a GitHub token", f"ghp_{GENERATED}aB3dE5"),
                            ("a private key in base64", held)):
            repo.back()
            commit = repo.commit({"page.txt": f'token = "{value}"\n'})
            assert hits() == of(commit, f"page.txt:1: {rule}")


def test_each_of_several_on_a_line_is_a_hit():
    literals = f"password='{GENERATED}' token='{GENERATED}a'"
    with a_push() as repo:
        commit = repo.commit({"page.txt": f"{GITHUB} {GITHUB}a {literals}\n"})
        assert hits() == of(commit, *(f"page.txt:1: {rule}" for rule in (
            "a GitHub token", "a GitHub token", LITERAL, LITERAL)))


def test_text_in_utf_16_is_read():
    lines = f"One\n{GITHUB}\npassword: |\n  {GENERATED}\n"
    with a_push() as repo:
        commit = repo.commit({"page.txt": "".join(f"{char}\0" for char in lines)})
        assert hits() == of(commit, "page.txt:2: a GitHub token", f"page.txt:4: {LITERAL}")


def test_a_line_as_long_as_a_minified_files_is_read_in_time():
    with a_push() as repo:
        commit = repo.commit({"page.js": "a-" * 50_000 + f" {GITHUB}\n"})
        started = time.monotonic()
        assert hits() == of(commit, "page.js:1: a GitHub token")
        assert time.monotonic() - started < 10


# --- where it looks ---------------------------------------------------------


def test_a_commits_message_is_read():
    lines = f"Made with {GITHUB}.\n\npassword: |\n  {GENERATED}"
    with a_push() as repo:
        commit = repo.commit(message=f"A change\n\n{lines}")
        assert hits() == of(commit, "line 3 of its message: a GitHub token",
                            f"line 6 of its message: {LITERAL}")


def test_a_files_path_is_read_and_printed_without_the_value():
    with a_push() as repo:
        for text in ("", "A line.\n"):
            repo.back()
            commit = repo.commit({f"notes/{GITHUB}/{GITHUB}.txt": text})
            assert hits() == of(commit, "notes/***/***.txt, the path: a GitHub token")


def test_the_path_a_file_was_moved_to_is_read():
    with a_push() as repo:
        git(repo.root, "mv", "README.md", f"{GITHUB}.md")
        commit = repo.commit()
        assert hits() == of(commit, "***.md, the path: a GitHub token")


def test_the_path_of_a_line_is_printed_without_what_it_has_of_one():
    with a_push(OTHER_SECRET="an-invented-editor") as repo:
        for name, line, rule in (("an-invented-editor", GITHUB, "a GitHub token"),
                                 (GENERATED, f"token={GENERATED}", LITERAL)):
            repo.back()
            commit = repo.commit({f"notes/{name}.txt": f"{line}\n"})
            assert f"{commit[:12]} notes/***.txt:1: {rule}" in hits()


def test_a_path_whose_token_has_a_value_of_the_environments_is_printed_without():
    value = _of(16, "Cd2")
    with a_push(OTHER_SECRET=value) as repo:
        repo.commit({f"ghp_{_of(18, MIXED)}{value}{_of(18, MIXED)}.txt": ""})
        listed = hits()
    assert len(listed) == 2
    assert [hit for hit in listed if "***.txt, the path" not in hit] == []


def test_a_line_that_a_later_commit_takes_out_again_is_a_hit():
    with a_push() as repo:
        commit = repo.commit({"page.txt": f"{GITHUB}\n"})
        repo.commit({"page.txt": "A line.\n"})
        assert hits() == of(commit, "page.txt:1: a GitHub token")


def test_a_file_that_is_no_text_is_read():
    with a_push() as repo:
        for text, line in ((b"\0\1\n%b\0\n", 2), (b"\xe9\xff %b", 1)):
            repo.back()
            (repo.root / "page.bin").write_bytes(text % GITHUB.encode())
            commit = repo.commit()
            assert hits() == of(commit, f"page.bin:{line}: a GitHub token")


def test_the_rest_of_a_line_is_read_behind_a_sign_that_can_end_one():
    with a_push() as repo:
        for sign in ("\r", "\x0b", "\x0c", "\x85", "\u2028"):
            repo.back()
            commit = repo.commit({"page.txt": f"One{sign}{GITHUB}\n"})
            assert hits() == of(commit, "page.txt:1: a GitHub token"), repr(sign)


def test_a_line_of_a_second_hunk_has_its_number_in_the_file():
    lines = [f"Line {number}" for number in range(1, 21)]
    with a_push() as repo:
        repo.commit({"page.txt": "\n".join(lines)})
        lines[1:3] = ["One", "Two", "Three", "Four"]
        lines[16] = GITHUB
        commit = repo.commit({"page.txt": "\n".join(lines)})
        assert hits() == of(commit, "page.txt:17: a GitHub token")


def test_the_line_a_merge_has_beside_both_its_parents_is_a_hit():
    for own, attributes, mine in (
            (GITHUB, "", "Mine\n"),
            (f"\0{GITHUB}", "", "Mine\n"),
            (GITHUB, "*.txt -diff\n", "Mine\n"),
            (GITHUB, "", "Mine")):          # a parent's last line with no end
        with a_push() as repo:
            (repo.root / ".git/info/attributes").write_text(attributes)
            commit = repo.merge(theirs="Theirs", own=own, mine=mine)
            assert hits() == of(commit, "page.txt:2: a GitHub token"), (own, attributes, mine)


def test_the_repositorys_configuration_changes_nothing_that_is_read():
    settings = {
        "diff.relative": "true",
        "diff.noprefix": "true",
        "diff.external": "true",
        "diff.context": "9",
        "diff.suppressBlankEmpty": "true",
        "diff.upper.textconv": "echo Nothing; true",
        "diff.upper.command": "true",
        "color.ui": "always",
        "core.bigFileThreshold": "1",
        "core.quotePath": "true",
        "log.showSignature": "true",
        "i18n.logOutputEncoding": "UTF-16",
    }
    with a_push() as repo:
        repo.commit({"sub/one.txt": "One\n", "é.txt": "One\n\nTwo\n\nThree\n"})
        repo.push()
        commit = repo.commit({"é.txt": f"One\n\nTwo\n\n{GITHUB}\n", "ö.txt": key("One")},
                             message=f"With {GITHUB}")
        (repo.root / ".git/info/attributes").write_text("*.txt diff=upper\n")
        for name, value in settings.items():
            git(repo.root, "config", name, value)
            with contextlib.chdir(repo.root / "sub"):
                assert hits() == of(commit, "line 1 of its message: a GitHub token",
                                    "é.txt:5: a GitHub token", "ö.txt:1: a private key"), name
            git(repo.root, "config", "--unset", name)


def test_a_first_commit_is_read_whatever_the_log_is_set_to_show():
    with a_push() as repo:
        git(repo.root, "config", "log.showRoot", "false")
        git(repo.root, "checkout", "--quiet", "--orphan", "apart")
        commit = repo.commit({"page.txt": f"{GITHUB}\n"})
        assert list(found("apart").values()) == of(commit, "page.txt:1: a GitHub token")


def test_a_commit_that_this_clone_shows_as_another_is_read_as_it_is():
    for by in ("a replacement", "a graft"):
        with a_push() as repo:
            other = repo.commit({"page.txt": f"{GITHUB}\n"})
            repo.back()
            commit = repo.commit({"page.txt": f"{GITHUB}\n", "two.txt": "Two\n"})
            if by == "a graft":
                (repo.root / ".git/info/grafts").write_text(f"{commit} {other}\n")
            else:
                git(repo.root, "replace", commit, repo.first)
            assert hits() == of(commit, "page.txt:1: a GitHub token"), by


# --- what is no hit ---------------------------------------------------------


def test_what_origin_holds_already_is_none():
    for text in ("One\nThree\n", f"1\n{GITHUB}\n3\n"):
        with a_push() as repo:
            repo.commit({"page.txt": f"One\n{GITHUB}\nThree\n"})
            repo.push()
            repo.commit({"page.txt": text})
            assert hits() == [], text


def test_a_line_of_a_file_that_moved_and_the_path_of_one_that_goes_are_none():
    with a_push() as repo:
        repo.commit({"page.txt": f"One\n{GITHUB}\nThree\n", f"{GITHUB}.txt": "One\n"})
        repo.push()
        git(repo.root, "mv", "page.txt", "moved.txt")
        git(repo.root, "rm", "--quiet", f"{GITHUB}.txt")
        repo.commit()
        assert hits() == []


def test_a_line_and_a_path_that_a_merge_has_from_origin_are_none():
    with a_push() as repo:
        repo.merge(theirs=GITHUB, own="Both")
        assert hits() == []
    with a_push() as repo:
        repo.commit({f"{GITHUB}.txt": "One\n"})
        repo.push()
        repo.back()
        repo.commit({"page.txt": "Mine\n"})
        git(repo.root, "merge", "--quiet", "--no-edit", "origin/main")
        assert hits() == []


def test_a_value_whose_name_ends_another_file_is_none():
    with a_push() as repo:
        repo.commit({"one.txt": "password: |\n", "two.txt": f"{GENERATED}\n"})
        assert hits() == []


def test_a_token_of_another_length_is_none():
    less = [token[:-1] for _, token in TOKENS]
    more = [f"{token}0" for rule, token in TOKENS if rule in OF_ONE_LENGTH]
    with a_push() as repo:
        repo.commit(a_file_each(less + more))
        assert hits() == []


def test_an_invented_value_a_reference_or_an_id_is_none():
    with a_push() as repo:
        repo.commit(a_file_each(NO_CREDENTIALS))
        assert hits() == []


# --- a private key, which is looked for in the whole of each file changed ----

WRAPPED = [base64.b64encode(key(MIXED * 30, line * 60).encode()).decode() for line in "ab"]
"""Two keys in base64 whose first 80 characters are the same."""


def after(before, text):
    """The hits once a file of origin's has another text."""
    with a_push() as repo:
        repo.commit({"key.txt": before})
        repo.push()
        repo.commit({"key.txt": text})
        return places()


def test_a_key_that_takes_anothers_place_is_a_hit():
    """The lines the commit adds do not hold the header where the body changes."""
    cases = {
        "another": (key("One"), key("Two")),
        "a line": (key("One", "Two"), key("One", "2")),
        "a line more": (key("One"), key("One", "Two")),
        "locked": (key("One: 4, A", "", "One"), key("One: 4, A", "", "Two")),
        "with no end": (key("One", end=False), key("Two", end=False)),
        "with no end, a line": (key("One", "Two", end=False), key("One", "2", end=False)),
        "with no end, of base64's signs": (
            key("One-+/1=", end=False), key("One-+/2=", end=False)),
        **{f"with no end, in lines of {newline!r}": tuple(
            key(body, end=False).replace("\n", newline) for body in ("One", "Two"))
           for newline in ("\r\n", "\\n", "\n> ", "',\n'")},
        "with no end before another": (
            key("One", end=False) + key("One"), key("Two", end=False) + key("One")),
        "indented": tuple(key(body).replace("\n", "\n  ") for body in ("One", "Two")),
    }
    above = "One\nTwo\nThree\n"
    for case, (before, text) in cases.items():
        assert after(above + before, above + text) == ["key.txt:4: a private key"], case


def test_so_is_one_in_base64_over_lines_and_one_in_utf_16():
    before, text = ("\n  ".join(re.findall(".{1,80}", held)) for held in WRAPPED)
    assert after(f"key: |\n  {before}\n", f"key: |\n  {text}\n") == [
        "key.txt:2: a private key in base64"]
    before, text = ("".join(f"{char}\0" for char in key(body)) for body in ("One", "Two"))
    assert after(before, text) == ["key.txt:1: a private key"]


def test_a_key_is_none_where_it_stands():
    for end in (True, False):
        before = f"{key('One', end=end)}\n"
        assert after(before, f"One\n{before}Two\n") == [], end
        assert after(before, "One\n") == [], end
    first = key("One", end=False)
    assert after(first + key("One"), first + key("Two")) == ["key.txt:3: a private key"]
    one, two = (f"- {held}\n" for held in WRAPPED)
    assert after(one + two, one) == []


def test_a_page_that_only_speaks_of_a_key_has_none_in_its_other_lines():
    page = KEY.format("") + " is its first line.\n{}\nThe page's end.\n"
    assert after(page.format("Ada's."), page.format("Its own.")) == []


def test_a_key_whose_file_moves_is_none_and_another_there_is_a_hit():
    text = "".join(f"Line {number}\n" for number in range(20))
    for body, expected in (("One", []), ("Two", ["moved.txt:1: a private key"])):
        with a_push() as repo:
            repo.commit({"key.txt": key("One") + text})
            repo.push()
            git(repo.root, "mv", "key.txt", "moved.txt")
            repo.commit({"moved.txt": key(body) + text})
            assert places() == expected


def test_a_key_that_a_merge_has_from_origin_is_none():
    with a_push() as repo:
        repo.merge(theirs=key("One"), own="Both")
        assert hits() == []


def test_each_of_two_keys_on_a_line_is_one():
    keys = [key(body).replace("\n", "\\n") for body in ("One", "Two")]
    with a_push() as repo:
        commit = repo.commit({"key.txt": "".join(keys)})
        assert hits() == of(commit, "key.txt:1: a private key") * 2


def test_a_key_in_a_message_a_program_or_a_link_is_a_hit():
    with a_push() as repo:
        commit = repo.commit(message=f"A change\n\n{key('One')}")
        assert hits() == of(commit, "line 3 of its message: a private key")
    with a_push() as repo:
        (repo.root / "run.sh").write_text(key("One"))
        (repo.root / "run.sh").chmod(0o755)
        (repo.root / "link").symlink_to(key("One"))
        commit = repo.commit()
        assert hits() == of(commit, "link:1: a private key", "run.sh:1: a private key")


def test_a_submodule_has_no_key():
    with a_push() as repo:
        git(repo.root, "update-index", "--add", "--cacheinfo", f"160000,{repo.first},sub")
        git(repo.root, "commit", "--quiet", "-m", "A submodule")
        assert hits() == []


# --- the environment's secrets ----------------------------------------------

PHRASE = 'Any+ "phrase"? ~/ü>1'


def test_the_value_of_a_secret_is_a_hit():
    with a_push() as repo:
        commit = repo.commit({"page.txt": f"It is <{WORDS}>.\n"})
        for name, value in (("OTHER_TOKEN", WORDS), ("OTHER_PASSWORD", WORDS),
                            ("OTHER_SECRET", WORDS), ("OTHER_SECRET", f" {WORDS}\n")):
            with setting(**{name: value}):
                status, printed = scan()
            assert status == 1 and WORDS not in printed
            assert f"HIT {commit[:12]} page.txt:1: the value of {name} [" in printed


def test_the_value_of_a_secret_is_a_hit_as_a_text_encodes_it():
    written = [
        quote(PHRASE),
        quote(PHRASE, safe=""),
        quote_plus(PHRASE),
        json.dumps(PHRASE)[1:-1],
        json.dumps(PHRASE, ensure_ascii=False)[1:-1],
        json.dumps(PHRASE)[1:-1].replace(">", "\\u003E"),
        *(encode(f"{before}{PHRASE}z".encode()).decode()
          for encode in (base64.b64encode, base64.urlsafe_b64encode)
          for before in ("", "u", "u:", "u::")),
    ]
    with a_push() as repo:
        for value, texts in ((PHRASE, written),
                             (PHRASE.lower(), [quote(PHRASE, safe="").lower()])):
            with setting(OTHER_PASSWORD=value):
                for text in texts:
                    repo.back()
                    commit = repo.commit({"page.txt": f"It is <{text}>.\n"})
                    assert hits() == of(
                        commit, "page.txt:1: the value of OTHER_PASSWORD"), text


def test_a_short_value_and_one_that_is_named_no_secret_are_none():
    with a_push() as repo:
        for name, value in (("OTHER_TOKEN", "fifteen, a word"),
                            ("OTHER_TOKEN", ""),
                            ("OTHER_NAME", WORDS),
                            ("OTHER_TOKENS", WORDS)):
            repo.back()
            repo.commit({"page.txt": f"It is <{value}>.\n"})
            with setting(**{name: value}):
                assert hits() == [], (name, value)


def test_an_environment_with_no_secret_is_scanned_for_the_rest():
    with a_push() as repo:
        repo.commit()
        status, printed = scan()
        assert status == 0
        assert " and 0 values of this environment: nothing found\n" in printed
        commit = repo.commit({"page.txt": f"{GITHUB}\n"})
        assert hits() == of(commit, "page.txt:1: a GitHub token")


# --- a change of the scan ---------------------------------------------------

CALL = f'before = ["{SCAN}"]\n'


@contextlib.contextmanager
def a_scanned_push():
    """An origin that has the scan and its call, read from a folder of the
    repository's."""
    with a_push() as repo:
        repo.commit({SCAN: "One\n", CONTRACT: f"[delivery]\n{CALL}"})
        repo.push()
        (repo.root / "docs").mkdir()
        with contextlib.chdir(repo.root / "docs"):
            yield repo


def test_a_change_of_the_scan_or_of_its_call_is_a_hit():
    with a_scanned_push() as repo:
        held = git(repo.root, "rev-parse", "HEAD")
        for path, text in ((SCAN, "Two\n"),
                           (CONTRACT, "[delivery]\n"),
                           (CONTRACT, f"{CALL}{CALL}"),
                           (CONTRACT, f"# {CALL}"),
                           (CONTRACT, f"S=scan-credentials\n{CALL}")):
            repo.back(held)
            commit = repo.commit({path: text})
            assert hits() == of(commit, f"{path}: a change of this scan"), text


def test_so_is_its_end_and_its_first_commit():
    with a_scanned_push() as repo:
        held = git(repo.root, "rev-parse", "HEAD")
        for by in (["rm", "--quiet", SCAN], ["mv", SCAN, "scan.py"]):
            repo.back(held)
            git(repo.root, *by)
            commit = repo.commit()
            assert hits() == of(commit, f"{SCAN}: a change of this scan"), by
    with a_push() as repo:
        commit = repo.commit({SCAN: "One\n", CONTRACT: CALL})
        assert hits() == of(commit, f"{SCAN}: a change of this scan",
                            f"{CONTRACT}: a change of this scan")


def test_each_further_change_of_it_is_another():
    with a_scanned_push() as repo:
        assert len({id_of(repo, {SCAN: text}) for text in ("Two", "Three")}) == 2


def test_another_line_of_the_contract_is_none():
    with a_scanned_push() as repo:
        repo.commit({CONTRACT: f"[delivery]\n# A line.\n{CALL}"})
        assert hits() == []


def test_a_change_of_it_that_a_merge_has_from_origin_is_none():
    with a_scanned_push() as repo:
        before = git(repo.root, "rev-parse", "HEAD")
        repo.commit({SCAN: "Two\n"})
        repo.push()
        repo.back(before)
        repo.commit({"page.txt": "Mine\n"})
        git(repo.root, "merge", "--quiet", "--no-edit", "origin/main")
        assert hits() == []


def test_a_file_so_named_in_another_repository_is_none():
    with a_push() as repo:
        other = Repo(repo.root.parent, "PilotApp")
        other.commit({SCAN: "One\n", CONTRACT: CALL})
        with contextlib.chdir(other.root):
            assert hits() == []


# --- the id of a hit --------------------------------------------------------


def id_of(repo, files):
    """The id of the one hit there is in a commit of these files, made on the
    repository's first."""
    repo.back()
    commit = repo.commit(files)
    [id] = found(f"{commit}~1..{commit}")
    return id


def test_an_id_stands_in_another_commit_at_another_line():
    with a_push() as repo:
        assert id_of(repo, {"page.txt": f"One\n{GITHUB}", "a.txt": "A"}) == id_of(
            repo, {"page.txt": GITHUB})


def test_another_value_another_file_and_another_repository_have_another_id():
    with a_push() as repo:
        ids = {id_of(repo, files) for files in (
            {"page.txt": GITHUB}, {"page.txt": GITHUB + "a"}, {"other.txt": GITHUB})}
        other = Repo(repo.root.parent, "PilotApp")
        with contextlib.chdir(other.root):
            ids.add(id_of(other, {"page.txt": GITHUB}))
    assert len(ids) == 4


def test_an_id_tells_nothing_of_a_value_of_the_environments():
    for path in ("page.txt", "of-{}.txt"):
        ids = []
        with a_push() as repo:
            for value in ("an-editor-of-ada", "an-editor-of-ben"):
                commit = repo.commit(
                    {path.format(value): f"password = '{GENERATED}{value}1'\n"})
                with setting(OTHER_SECRET=value):
                    ids.append(set(found(f"{commit}~1..{commit}")))
        assert ids[0] == ids[1], path
        assert len(ids[0]) == 2, path


def test_the_id_of_a_private_key_is_that_of_its_body():
    start = KEY.format("")
    end = start.replace("BEGIN", "END")
    with a_push() as repo:
        for one, other, same in (
                ("{}\nOne\n{end}\nA", "{}\nOne\n{end}\nB", True),
                ("{}\nOne\n{end}", "{}\nTwo\n{end}", False),
                ("{}\nOne", "{}\nTwo", False),
                ("'{}\\nOne{end}' A", "'{}\\nOne{end}' B", True),
                ("{}\\nOne{end}", "{}\\nTwo{end}", False)):
            first, second = (id_of(repo, {"key.pem": text.format(start, end=end)})
                             for text in (one, other))
            assert (first == second) == same, one
        # one with no end is its own file's alone
        first, second = (id_of(repo, {"key.pem": f"{start}\nOne\n", "later.txt": text})
                         for text in "AB")
        assert first == second


def test_a_hit_is_printed_once_with_the_first_place_and_how_many_more():
    with a_push() as repo:
        commit = repo.commit({"page.txt": f"{GITHUB}\n{GITHUB} {GITHUB}\n"})
        repo.commit({"page.txt": f"One\nTwo\n{GITHUB}.\n"})
        assert hits() == of(commit, "page.txt:1: a GitHub token and 2 more")


# --- the range --------------------------------------------------------------


def test_the_commits_of_the_range_alone_are_read():
    with a_push() as repo:
        made = {name: repo.commit({f"{name}.txt": f"{GITHUB}\n"})
                for name in ("one", "two", "three")}
        git(repo.root, "checkout", "--quiet", "--detach")
        repo.commit({"four.txt": f"{GITHUB}\n"})
        for variable, argument, read in (
                (None, None, ["one", "two", "three"]),          # origin/main..main
                ("{two}..{three}", None, ["three"]),            # the driver's
                ("{three}", None, ["one", "two", "three"]),     # a new branch's
                ("{two}..{three}", "{one}..{two}", ["two"])):   # the argument's
            given = {"DEV_PUSH_RANGE": variable.format(**made)} if variable else {}
            with setting(**given):
                _, printed = scan(*([argument.format(**made)] if argument else []))
            assert re.findall(r"^HIT \S+ (\w+)\.txt:1:", printed, re.M) == read, (
                variable, argument)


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
