#!/usr/bin/env python3
"""Tests for scan-credentials.py — the scan of a push for credentials: what is a
hit and where it is said to be, what is none, the id each has and the range it
reads; what clears a hit, which is the answer of a person to the document the run
loop's driver stopped with and nothing that the slice has in its tree; and the
script as the driver runs it, a process of its own to its exit. Each test scans a
temporary git repository of its own.

The scan reads this file too, before every push, so each credential here is
invented and put together when a test runs.

Stdlib only; runs standalone and under pytest.

Run: `python3 scripts/test_scan_credentials.py` or via pytest.
"""

import base64
import contextlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import tomllib
from pathlib import Path
from unittest import mock
from urllib.parse import quote, quote_plus

ROOT = Path(__file__).resolve().parent.parent
SCAN = "scripts/scan-credentials.py"
CONTRACT = ".aiworkflowrc"

_spec = importlib.util.spec_from_file_location("scan_credentials", ROOT / SCAN)
scan_credentials = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(scan_credentials)

# --- values that look like credentials --------------------------------------

MIXED = "Ab1"
"""Letters and digits, repeated to the length a kind of token has."""

GENERATED = "".join(
    map("".join, zip("qwertyuiop", "ASDFGHJKLM", "1234567890", strict=True))
)
"""A value of 30 characters that looks made by a machine."""

GITHUB = "ghp_" + MIXED * 12
JENKINS = "11" + "0a" * 16

KEY = "-----BEGIN {}" + "PRIVATE KEY-----"
"""The header of a private key of a kind, `RSA ` say, or of none."""


def key(*body, end=True):
    """A private key of these lines."""
    start = KEY.format("")
    lines = [start, *body, *([start.replace("BEGIN", "END")] if end else [])]
    return "".join(f"{line}\n" for line in lines)


LITERAL = "a literal password, token or key"


def _of(length, signs="Ab1_-"):
    """So many characters of a token, of all the sorts that its kind has."""
    return (signs * length)[:length]


def _with(signs):
    """A generated value with each of these signs among its first characters."""
    return (
        "".join(map("".join, zip(GENERATED, signs, strict=False)))
        + GENERATED[len(signs) :]
    )


TOKENS = [
    *(("a GitHub token", f"gh{kind}_" + _of(36, MIXED)) for kind in "pousr"),
    ("a GitHub token", "github_pat_" + _of(60, "Ab1_")),
    ("a GitLab token", "glpat-" + _of(20)),
    ("an Anthropic key", "sk-ant-" + _of(24)),
    ("an OpenAI key", "sk-" + _of(40)),
    ("an AWS key id", "AKIA" + _of(16, "AB12")),
    ("an AWS key id", "ASIA" + _of(16, "AB12")),
    ("a Google key", "AIza" + _of(35)),
    *(("a Slack token", f"xox{kind}-" + _of(20, "Ab1-")) for kind in "abeoprs"),
    ("a Telegram bot's token", "12345678" + ":AA" + _of(33)),
    ("a Telegram bot's token", "1234567890" + ":AA" + _of(33, "b_-")),
    *(("a Vault token", f"hv{kind}." + _of(24)) for kind in "sbr"),
    ("a YouTrack token", "perm" + ":a+/=.1-." + _of(20, MIXED)),
    ("a YouTrack token", "perm" + "-YWRh./=." + _of(20, MIXED)),
    ("an npm token", "npm_" + _of(36, MIXED)),
    ("a PyPI token", "pypi-" + "AgE" + _of(40)),
    *(("a Docker token", f"dckr_{kind}at_" + _of(24)) for kind in "ops"),
    ("a Jenkins token", JENKINS),
    ("a signed JWT", ".".join(["eyJ" + _of(16)] * 2 + [_of(32)])),
    *(("an OpenBao token", f"X-Any: {kind}.{_with('_-')[:24]}") for kind in "sbr"),
]
"""Each kind of token, whoever's it is, as short as one can be."""

OF_ONE_LENGTH = {
    "an AWS key id",
    "a Google key",
    "a Telegram bot's token",
    "an npm token",
    "a Jenkins token",
}
"""The kinds that a longer run of letters and digits is none of."""

WITH_NO_PREFIX = {"an OpenAI key", "a Jenkins token", "an OpenBao token"}
"""The kinds whose first characters other text has as well."""

CREDENTIALS = [
    *(
        ("a private key", KEY.format(kind))
        for kind in ("", "RSA ", "SSH2 ENCRYPTED ", "ANY ")
    ),
    ("a private key", KEY.format("PGP ").replace("KEY", "KEY BLOCK")),
    *(
        (
            "a private key in base64",
            base64.b64encode(KEY.format(kind).encode()).decode(),
        )
        for kind in ("", "RSA ", "EC ", "OPENSSH ", "ENCRYPTED ", "SSH2 ENCRYPTED ")
    ),
    *(
        (
            "a private key in base64",
            base64.b64encode(f"{before}{key}".encode()).decode(),
        )
        for before in ("\n", "{\n")
        for key in [KEY.format("")]
    ),
    *TOKENS,
    ("an OpenAI key", "sk-proj-" + _of(40)),
    ("a password in a URL", f"postgresql://ada:{GENERATED}@db.invalid/pilot"),
    ("a password in a URL", f"redis://:{GENERATED[:12]}@cache.invalid/0"),
    ("a literal Authorization header", f"curl -H 'X-Any: Bearer {GENERATED}'"),
    ("a literal Authorization header", f"authorization: basic  {GENERATED[:20]}"),
    ("a literal Authorization header", f"Bearer {_with('+/_=.~-')}"),
]
"""Each kind of token or key, whoever's it is."""

LITERALS = [
    f'db_password = "{GENERATED}"',
    f"passwd: '{GENERATED}'",
    f"client_secret=`{GENERATED}`",
    f'"ADA_TOKEN" => "{GENERATED}",',
    f"apiKey: {GENERATED}",
    f"API_KEY={GENERATED}",
    f'private-key := "{GENERATED}"',
    f"export INVENTED_ACCESS_KEY={GENERATED}",
    f"credential: {GENERATED}",
    f"api-key: {GENERATED}",
    f"private_key: {GENERATED}",
    f"privateKey: {GENERATED}",
    f"access-key: {GENERATED}",
    f"accessKey: {GENERATED}",
    f"token.of-ada: {GENERATED}",
    f"password: {_with('+/_=-')}",
    f"credentials: {GENERATED}",
    f'"password_of_ada": "{GENERATED}"',
    f'token = "{GENERATED[:16]}"',
    f'token = "{GENERATED[:10] * 2}"',
    *(
        f'token = "{"".join(value)}"'
        for value in (
            ("abcd123", "efgh456", "ijkl789"),
            ("abc12", "def34", "ghi56", "jkl78"),
            ("ABC12", "DEF34", "GHI56", "JKL78"),
            ("abcDEFg1", "hijKLMn2", "opqRSTu3"),
        )
    ),
    f"DB_PASSWORD={GENERATED[:16]}",
    f"{{password: {GENERATED}, user: ada}}",
    f"{{user: ada, password: {GENERATED}}}",
    *(f"password={GENERATED}{end}user=ada" for end in " ,;&)}]\"'`\\<"),
    f'["-e", "DB_PASSWORD={GENERATED}"]',
    f'curl -d "{{\\"password\\":\\"{GENERATED}\\"}}"',
    rf'"{{\\\"password\\\":\\\"{GENERATED}\\\"}}"',
    f'token: str = "{GENERATED}"',
    f'const token: string | undefined = "{GENERATED}";',
    f'token: typing.Optional[str] = "{GENERATED}"',
    f'token ??= "{GENERATED}"',
    f'os.environ.get("API_TOKEN", "{GENERATED}")',
    f'os.environ.get("API_TOKEN" , "{GENERATED}")',
    f'os.environ["API_TOKEN"] or "{GENERATED}"',
    f'os.environ.get("API_TOKEN") or "{GENERATED}"',
    f'process.env.API_TOKEN ?? "{GENERATED}"',
    f'process.env.API_TOKEN || "{GENERATED}"',
    f"${{API_TOKEN:-{GENERATED}}}",
    f'${{API_TOKEN:-"{GENERATED}"}}',
    f"tool --password {GENERATED} run",
    f"tool --api-token-of-ada '{GENERATED}'",
    f'{{"name": "DB_PASSWORD", "value": "{GENERATED}"}}',
    f'{{"name" : "THE_DB_PASSWORD_OF_ADA", "value" : "{GENERATED}"}}',
    f'<add name="DB_PASSWORD" value="{GENERATED}"/>',
    f'password = "{GENERATED}\\/{GENERATED}"',
    f'password = "{GENERATED[:8]}\\u002B{GENERATED[8:]}"',
    f'password = "{GENERATED[:8]}\\\\/{GENERATED[8:]}"',
    f'password = "{GENERATED[:8]}.{GENERATED[8:]}!"',
    f'token = "{_of(24, MIXED)}.{_of(6, MIXED)}.{GENERATED}"',
    *(f'password = "{GENERATED[:8]}{sign}{GENERATED[8:]}"' for sign in "${}()<>"),
    f"password: {GENERATED[:8]}!{GENERATED[8:]}",
    f'passphrase = "{GENERATED}"',
    f"PWD={GENERATED}",
    f"set -x API_TOKEN {GENERATED}",
    f"DB_PASS={GENERATED}",
    *(f"{kind}_KEY={GENERATED}" for kind in ("ACCOUNT", "ENCRYPTION", "SIGNING")),
    f'token = b"{GENERATED}"',
    f'token = """{GENERATED}"""',
    f'assert token == "{GENERATED}"',
    f'TOKENS = ["{GENERATED}"]',
    f"The password is {GENERATED}",
    f"**Password:** {GENERATED}",
    f"| password | {GENERATED} |",
    f"set API_TOKEN {GENERATED}",
    f"CREATE USER ada WITH PASSWORD '{GENERATED}'",
    f'print("password: \\"{GENERATED}\\n\\"")',
    f'password = "{GENERATED}\\n"',
    f'SecretStr("{GENERATED}")',
    f"<password>{GENERATED}</password>",
    f"ENV  THE_API_TOKEN_OF_ADA  {GENERATED}",
    f"curl -u ada:{GENERATED[:12]} https://db.invalid",
    f"curl -uada:{GENERATED}",
    f"curl --user=ada-of-the-lamps@example.invalid:{GENERATED}",
    f"curl --user 'ada:{GENERATED}'",
    f'["curl", "-u", "ada:{GENERATED}"]',
]
"""A generated value written where a credential stands."""

NO_CREDENTIALS = [
    'JENKINS_TOKEN = "a-token"',
    'password = "an-invented-password-of-the-tests-1"',
    'password = "abcdefghijklmnopqrstuvwx"',
    'password = "aB1aB1aB1aB1aB1aB1aB1aB1"',
    f'token = "{GENERATED[:9] * 2}"',
    'token = "' + "abcd1234" + "efgh5678" + '"',
    f'token = "{GENERATED[:15]}"',
    f"DB_PASSWORD={GENERATED[:15]}",
    'token: "${PILOT_TOKEN_A1_B2_C3}"',
    'token: "{token_a1_b2_c3_d4}"',
    'token: "<token-a1-b2-c3-d4>"',
    'token: "$pilot_a1_b2_c3_d4_e5"',
    'token: "a1b2c3d4-$PILOT_E5_F6_G7"',
    'token: "a1b2c3d4-$(made-e5-f6-g7)"',
    'token: "settings.fleet2.token1.of3"',
    'token: "made(a1,b2,c3,d4,e5)"',
    *(f'token: "{start}/a1/b2/c3/d4/e5/f6/g7"' for start in ("", ".", "~")),
    'token: "a1...b2c3d4e5f6g7h8i9"',
    'token: "a1b2://c3d4e5f6g7h8i9"',
    'token: "app2.env3.key4.v5"',
    "Authorization: Bearer $JENKINS_TOKEN_A1_B2_C3",
    "git clone https://ada:$GH_TOKEN_A1_B2@git.invalid/pilot",
    "token = settings.fleet2.token1",
    "tasks.readTheValueOf2TokensNow()",
    "s.readTheValuesOfAllTheseTokens()",
    "disk-of-the-second-node-1-and-the-third-node-2-and-3",
    f"0{JENKINS}",
    f"A{JENKINS}",
    "hvs-" + _of(24),
    f"X-Any: s-{GENERATED[:24]}",
    "perm" + ":YWR.UHJv." + _of(20, MIXED),
    "perm" + ":YWRh.U." + _of(20, MIXED),
    ".".join(["eyJ" + _of(15), "eyJ" + _of(16), _of(32)]),
    ".".join(["eyJ" + _of(16), "eyJ" + _of(15), _of(32)]),
    ".".join(["eyJ" + _of(16), _of(19), _of(32)]),
    f"redis://:{GENERATED[:11]}@cache.invalid/0",
    f"image://pilot:{GENERATED}",
    f'["db://ada:1","{GENERATED}@db.invalid"]',
    f"curl -u ada:{GENERATED[:11]} https://db.invalid",
    f"x-user-of:{GENERATED}",
    f"Authorization: Bearer {GENERATED[:19]}",
    f"credentialsId: '{GENERATED}'",
    f'{{"name": "API_TOKEN_ID", "value": "{GENERATED}"}}',
    f"digest: {GENERATED}",
]
"""What only looks like one: an invented value, a reference to one, its id."""

ALL = CREDENTIALS + [(LITERAL, line) for line in LITERALS]

# --- a repository with commits to push, and the scan of them ----------------

GIT = {
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
    "GIT_AUTHOR_NAME": "Ada",
    "GIT_AUTHOR_EMAIL": "ada@example.com",
    "GIT_COMMITTER_NAME": "Ada",
    "GIT_COMMITTER_EMAIL": "ada@example.com",
}
"""Has git read no configuration but the repository's."""


def git(tree, *arguments):
    return subprocess.run(["git", "-C", str(tree), *arguments], capture_output=True,
                          check=True, text=True).stdout.strip()


def setting(**variables):
    """The environment with these variables beside those it has."""
    return mock.patch.dict(os.environ, variables)


class Repo:
    """A checkout of `main` under `folder`, and its origin, which has the first
    commit alone."""

    def __init__(self, folder, name="AIWorkflow"):
        origin = folder / "origin" / f"{name}.git"
        origin.mkdir(parents=True)
        git(origin, "init", "--quiet", "--bare", "-b", "main")
        self.root = folder / name
        self.root.mkdir()
        git(self.root, "init", "--quiet", "-b", "main")
        git(self.root, "remote", "add", "origin", str(origin))
        self.first = self.commit({"README.md": "A page.\n"})
        self.push()

    def commit(self, files=None, message="A change"):
        """Commits the files as given, beside those there are; the commit."""
        for path, text in (files or {}).items():
            file = self.root / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(text)
        git(self.root, "add", "--all")
        git(self.root, "commit", "--quiet", "--allow-empty", "-m", message)
        return git(self.root, "rev-parse", "HEAD")

    def push(self):
        git(self.root, "push", "--quiet", "origin", "main")

    def back(self, commit=None):
        """Has the checkout stand on the commit, or on the first."""
        git(self.root, "reset", "--quiet", "--hard", commit or self.first)

    def merge(self, theirs, own, mine="Mine\n"):
        """A merge into what is to be pushed of what origin has gained, both of
        which wrote `page.txt`, with a line of its own between the two."""
        self.commit({"page.txt": f"{theirs}\n"})
        self.push()
        self.back()
        self.commit({"page.txt": mine})
        git(self.root, "merge", "--quiet", "--strategy=ours", "--no-commit", "origin/main")
        return self.commit({"page.txt": f"Mine\n{own}\n{theirs}\n"})


def scan(*arguments):
    """The exit of a scan of the repository that is the working folder, and what
    it printed."""
    out = io.StringIO()
    with mock.patch.object(sys, "argv", [SCAN, *arguments]), contextlib.redirect_stdout(out):
        status = scan_credentials.main()
    return status, out.getvalue()


def found(*arguments):
    """The hits, each by its id; the exit says whether there are any."""
    status, printed = scan(*arguments)
    hits = re.findall(r"^HIT (.+) \[([0-9a-f]{12})\](.*)$", printed, re.M)
    assert len(hits) == printed.count("HIT ") - printed.count("Each HIT "), printed
    assert status == (1 if hits else 0), printed
    assert ("nothing found" in printed) == (not hits and "ACCEPTED" not in printed), printed
    return {id: hit + more for hit, id, more in hits}


def hits():
    """The hits without their ids."""
    return list(found().values())


def places():
    """The hits without their ids and commits."""
    return [hit.partition(" ")[2] for hit in hits()]


def of(commit, *places):
    """The hits of a commit at these places."""
    return [f"{commit[:12]} {place}" for place in places]


@contextlib.contextmanager
def a_push(**variables):
    """A checkout of AIWorkflow as the working folder, in an environment with no
    secret and none of the run loop's variables but those given: a gate runs these
    tests with some set."""
    alone = {name: value for name, value in os.environ.items()
             if not re.search(r"^(?:DEV|GIT)_|(?:TOKEN|PASSWORD|SECRET)$", name)}
    with tempfile.TemporaryDirectory() as tmp, \
            mock.patch.dict(os.environ, alone | GIT | variables, clear=True):
        repo = Repo(Path(tmp))
        with contextlib.chdir(repo.root):
            yield repo


def a_file_each(lines):
    """A file for each line, so that each is a hit of its own, or none."""
    return {f"notes/{number:03}.txt": f"First\n{line}\nLast\n"
            for number, line in enumerate(lines)}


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
WORDS = "sixteen of words"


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
