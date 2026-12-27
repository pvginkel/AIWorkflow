"""What the suites of scan-credentials.py share: values that look like credentials, a repository
with commits to push, and the scan of them.

The scan reads this file too, before every push, so each credential here is
invented and put together when a test runs. Stdlib only.
"""

import base64
import contextlib
import importlib.util
import io
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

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
WORDS = "sixteen of words"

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
