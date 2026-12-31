"""Git for the suites: the fake that the scripted loops ask, and the real one,
isolated from the machine's config, with what a test commits and pushes by it.
Stdlib only.
"""

import contextlib
import os
import shutil
import subprocess
from pathlib import Path

import kc_environment
from testkit_driver import Bailout


class FakeGit:
    """Answers the git queries the driver makes; records mutations. The
    driver roots calls per target repo via the `root=` kwarg; the fake
    records it so cross-repo tests can assert where a mutation landed."""

    def __init__(self, spec_root=""):
        self.calls = []          # (root, args)
        self.branches = set()
        self.head = "abc123"
        self.revs = {}           # ref → its sha, overriding `head`
        # `rev-parse <ref>^{tree}`: ref → its tree. A ref not in it has a
        # tree of its own, so a phase's range is not empty unless a test
        # gives its base and HEAD the same tree.
        self.trees = {}
        self.spec_root = spec_root   # what `rev-parse --show-toplevel` says
        # str(root) → what `rev-parse --show-toplevel` says there instead —
        # a ledger's clone ("" for a directory that is no checkout).
        self.toplevels = {}
        self.branch = "main"     # the branch every root is checked out on
        self.branch_at = {}      # str(root) → its branch, overriding `branch`
        self.diff_files = ""     # what `diff --name-only` reports
        # pathspec → what a `diff --name-only … -- <pathspecs>` naming it
        # reports instead of `diff_files` (the answers of every pathspec it
        # names, joined) — a `[[component_paths]]` glob's matches
        self.pathspec_files = {}
        self.stat = ""           # what `diff --stat` reports
        self.stats = {}          # "<base>..<head>" → its stat, over `stat`
        self.diff = ""           # what a plain `diff <range>` reports
        self.diffs = []          # plain-diff answers, consumed in order first
        # What `git_raw("show", "<rev>:<path>")` reads — (rev, path) → the
        # blob's text; a pair not in it is refused, as git refuses a path
        # its commit does not have.
        self.blobs = {}
        self.merge_bases = []    # `merge-base` answers, consumed in order
        self.merge_base = "base123"   # the answer once `merge_bases` is spent
        # The commit of `origin/<base>` a phase's branch has, as `merge-base`
        # answers it: none, a repo with no such ref.
        self.origin_merged = ""
        # What `merge_base` becomes once `rebase` ran, when set: the branch
        # rebased onto its moved base has a merge base of its own.
        self.rebased_merge_base = None
        self.dirty = ""          # what `status --porcelain` reports
        self.dirty_roots = {}    # str(root) → porcelain, overriding `dirty`
        self.branch_files = ""   # what `log --name-only` and `ls-tree` report
        self.unpushed = {}       # str(root) → `rev-list --count` answer
        # Whether a merge into a base leaves it a commit ahead of its origin
        # until it is pushed. Off, the test agent of the script is taken to
        # have pushed what the run merged.
        self.counts_landings = False
        self.no_origin = set()   # roots where `origin/<base>` does not exist
        # What `rev-parse --verify` answers for a fully qualified
        # `refs/remotes/…` ref — the one the base sync and the origin-ahead
        # line read. Absent is no such ref: no base moves and no dispatch
        # says origin is ahead (the real-git tests cover both).
        self.remote_refs = {}
        self.ahead = {}          # "<base>..<branch>" → commits it is ahead by
        # shas with a second parent: what `rev-parse --verify <sha>^2`
        # answers a merge by (none: not a merge)
        self.merges = set()
        self.lost = set()        # shas no ref in this repo reaches any more
        self.merged = set()      # shas the base branch carries
        self.rebased_head = None  # sha `rebase` moves HEAD to, when set
        self.fails = set()       # argv tuples this git refuses, as git does
        self.not_in = set()      # (sha-or-ref, ref) ancestry answered no
        self.commits = 0         # pathspec commits made through `root=`
        # A per-repo ref model, opt-in per root (the wrap-up's tests): the
        # branches of that repo with their shas, and a commit graph that
        # `rev-list --count` walks. A root not in `refs` answers as above.
        self.refs = {}           # str(root) → {ref: sha}
        # sha → its parent; in any repo, also what `rev-parse --verify
        # <sha>^` answers (none: a root commit).
        self.parents = {}
        # The spec repo as `git -C <slice dir>` sees it: its HEAD, the text
        # each path had at the last commit through it, and the store as it
        # stood each time HEAD was read, the criteria beside it — what
        # `show <sha>:` and `ls-tree <sha>` answer.
        self.spec_head = "spec0"
        self.specs_committed = {}
        self.spec_snapshots = {}
        self.specs_commits = []   # the messages, in order
        # A shared repo's phase worktrees, and the merge base's measurement
        # worktree: path → branch (the commit, for one added `--detach`),
        # made on disk by `worktree add` (a `.git` file, so the driver finds
        # one there, and the repo's kc manifest, as a checkout of its base
        # carries it — the gate reads it in the phase's tree) and gone at
        # `worktree remove`; the lock reason of each add; what
        # `worktree list --porcelain` answers; and the answers of the git
        # commands the driver reads rather than bails on (`_git_attempt`),
        # consumed in order — (0, "Fast-forward") once spent.
        self.worktrees = {}
        self.lock_reasons = []
        self.worktree_list = ""
        self.attempts = []
        # What a resume sets aside from a dirty tree: str(root) → the text
        # `diff --output=<file>` writes there, and → the paths `ls-files
        # --others` lists (the files themselves are the test's to make).
        self.uncommitted = {}
        self.untracked = {}

    def __call__(self, *args, root=None, check=True):
        self.calls.append((root, args))
        if args in self.fails:
            if check:
                raise Bailout("protocol_failure",
                              details=f"git {' '.join(args)} failed")
            return ""
        if args and args[0] == "-C":
            answer = self._spec(args[1], args[2:])
            if answer is not None:
                return answer
        refs = self.refs.get(str(root))
        if refs is not None:
            answer = self._modelled(refs, args, str(root))
            if answer is not None:
                return answer
        if args[:3] == ("rev-parse", "--abbrev-ref", "HEAD"):
            return self.branch_at.get(str(root), self.branch)
        if args[:2] == ("rev-parse", "--show-toplevel"):
            return self.toplevels.get(str(root), self.spec_root)
        if args[0] == "diff" and any(a.startswith("--output=") for a in args):
            out = next(a for a in args if a.startswith("--output="))
            Path(out.removeprefix("--output=")).write_text(
                self.uncommitted.get(str(root), ""))
            return ""
        if args[:2] == ("ls-files", "--others"):
            return "".join(f"{p}\0" for p in self.untracked.get(str(root), ()))
        if args[0] == "diff" and "--name-only" in args:
            specs = args[args.index("--") + 1:] if "--" in args else ()
            if any(spec in self.pathspec_files for spec in specs):
                return "\n".join(self.pathspec_files[spec] for spec in specs
                                 if spec in self.pathspec_files)
            return (self.diff_files.replace("\n", "\0") if "-z" in args
                    else self.diff_files)
        if args[0] == "diff" and any(a.startswith("--stat") for a in args):
            rng = next((a for a in args if ".." in a), None)
            return self.stats.get(rng, self.stat)
        if args[0] == "diff":
            return self.diffs.pop(0) if self.diffs else self.diff
        if args[0] == "rev-list" and "--count" not in args:
            return ""       # no commit there; a modelled repo lists its own
        if args[0] == "rev-list":
            if args[-1].startswith("origin/"):
                return self.unpushed.get(str(root), "0")
            return self.ahead.get(args[-1], "0")
        if args[:2] == ("rev-parse", "--verify") \
                and args[-1].startswith("refs/remotes/"):
            return self.remote_refs.get(args[-1], "")
        if args[:2] == ("rev-parse", "--verify") \
                and args[-1].endswith("^{commit}"):
            rev = args[-1].removesuffix("^{commit}")
            return self.revs.get(rev, rev)
        if args[:2] == ("rev-parse", "--verify") and args[-1].endswith("^"):
            return self.parents.get(args[-1].removesuffix("^"), "")
        if args[:2] == ("rev-parse", "--verify") and args[-1].endswith("^2"):
            return ("f2" * 20 if args[-1].removesuffix("^2") in self.merges
                    else "")
        if args[:2] == ("rev-parse", "--verify"):
            return "" if str(root) in self.no_origin else self.head
        if args[0] == "rev-parse" and args[-1].endswith("^{tree}"):
            ref = args[-1].removesuffix("^{tree}")
            return self.trees.get(ref, f"tree-{ref}")
        if args[0] == "rev-parse":
            return self.revs.get(args[-1], self.head)
        if args[0] == "merge-base" and args[1].startswith("refs/remotes/"):
            return self.origin_merged
        if args[0] == "merge-base":
            return (self.merge_bases.pop(0) if self.merge_bases
                    else self.merge_base)
        if args[0] in ("log", "ls-tree"):
            return self.branch_files
        if args[0] == "status":
            return self._status(args, root)
        if args[0] == "branch" and args[1] == "--list":
            return args[2] if args[2] in self.branches else ""
        if args[0] == "checkout" and args[1] == "-b":
            self.branches.add(args[2])
            self.branch_at[str(root)] = args[2]
            return ""
        if args[0] == "checkout":
            self.branch_at[str(root)] = args[1]
            return ""
        if args[0] == "branch" and args[1] == "-D":
            self.branches.discard(args[2])
            return ""
        if args[0] == "rebase" and args[1] != "--abort" and self.rebased_head:
            self.head = self.rebased_head
            if self.rebased_merge_base:
                self.merge_base = self.rebased_merge_base
            return ""
        if args[0] == "commit" and "--" in args:
            self._commit_paths(args, root)
            return ""
        if args[:2] == ("merge", "--ff-only") and self.counts_landings:
            key = str(root)
            self.unpushed[key] = str(int(self.unpushed.get(key, "0")) + 1)
            return ""
        if args[:2] == ("push", "origin") and self.counts_landings:
            self.unpushed.pop(str(root), None)
            return ""
        if args[:2] == ("worktree", "add"):
            return self._worktree_add(args[2:], root)
        if args[:2] == ("worktree", "list"):
            return self.worktree_list
        return ""

    def _worktree_add(self, rest, root=None):
        detached = "--detach" in rest
        rest = [a for a in rest if a not in ("--lock", "--detach")]
        if "--reason" in rest:
            i = rest.index("--reason")
            self.lock_reasons.append(rest[i + 1])
            del rest[i:i + 2]
        path = Path(rest[0])
        branch = rest[2] if rest[1] == "-b" else rest[1]
        if rest[1] == "-b":
            self.branches.add(branch)
        path.mkdir(parents=True, exist_ok=True)
        (path / ".git").write_text("gitdir: a fake's\n")
        manifest = Path(root or "") / kc_environment.MANIFEST_REL
        if root is not None and manifest.is_file():
            (path / kc_environment.MANIFEST_REL).parent.mkdir(exist_ok=True)
            shutil.copyfile(manifest, path / kc_environment.MANIFEST_REL)
        self.branch_at[str(path)] = "HEAD" if detached else branch
        self.worktrees[str(path)] = branch
        return ""

    def _spec(self, where, args):
        if args[:2] == ("rev-parse", "HEAD"):
            self.spec_snapshots[self.spec_head] = {
                name: (Path(where) / name).read_text()
                for name in ("close-out.json", "verification.json")
                if (Path(where) / name).exists()}
            return self.spec_head
        if args[0] == "show":
            sha, _, path = args[1].partition(":")
            return self.spec_snapshots.get(sha, {}).get(
                path.removeprefix("./"), "").strip()
        if args[:2] == ("ls-tree", "--name-only"):
            stood = self.spec_snapshots.get(args[2], {})
            return "\n".join(name for name in args[args.index("--") + 1:]
                             if name in stood)
        if args[0] == "status" and "--" in args:
            paths = args[args.index("--") + 1:]
            return "\n".join(
                f" M {path}" for path in paths if Path(path).exists()
                and Path(path).read_text() != self.specs_committed.get(path))
        if args[0] == "commit" and "--" in args:
            for path in args[args.index("--") + 1:]:
                if Path(path).exists():
                    self.specs_committed[path] = Path(path).read_text()
            self.specs_commits.append(args[args.index("-m") + 1])
            # numbered on from the head a resumed run's fake was given
            self.spec_head = f"spec{int(self.spec_head[4:]) + 1}"
            return ""
        return None

    def _ancestors(self, sha):
        seen = set()
        while sha and sha not in seen:
            seen.add(sha)
            sha = self.parents.get(sha)
        return seen

    def _modelled(self, refs, args, key):
        cur = self.branch_at.get(key, self.branch)

        def resolve(name):
            return refs.get(cur if name == "HEAD" else name, name)

        if args[0] == "rev-parse" and len(args) == 2 \
                and not args[1].startswith("-"):
            return resolve(args[1])
        if args[:2] == ("branch", "--list"):
            return args[2] if args[2] in refs else ""
        if args[:2] == ("checkout", "-b"):
            refs[args[2]] = resolve(args[3] if len(args) > 3 else "HEAD")
            self.branch_at[key] = args[2]
            return ""
        if args[0] == "checkout" and len(args) == 2:
            self.branch_at[key] = args[1]
            return ""
        if args[:2] == ("branch", "-D"):
            refs.pop(args[2], None)
            return ""
        if args[:2] == ("branch", "-f"):
            refs[args[2]] = resolve(args[3])
            return ""
        if args[:2] == ("merge", "--ff-only"):
            refs[cur] = resolve(args[2])
            return ""
        if args[:2] == ("reset", "--hard"):
            if len(args) > 2 and args[2] != "HEAD":
                refs[cur] = resolve(args[2])
            self.dirty_roots[key] = ""
            return ""
        if args[0] in ("clean", "restore"):
            self.dirty_roots[key] = ""
            return ""
        if args[:2] == ("rev-list", "--count"):
            low, _, high = args[2].partition("..")
            return str(len(self._ancestors(resolve(high))
                           - self._ancestors(resolve(low))))
        if args[:2] == ("rev-list", "--reverse"):
            low, _, high = args[2].partition("..")
            older, sha, listed = self._ancestors(resolve(low)), None, []
            sha = resolve(high)
            while sha and sha not in older:
                listed.append(sha)
                sha = self.parents.get(sha)
            return "\n".join(reversed(listed))
        if args[:2] == ("push", "origin"):
            what, _, to = args[2].rpartition(":refs/heads/")
            refs[f"origin/{to}"] = resolve(
                what.removeprefix("refs/heads/") or to)
            return ""
        if args[0] in ("rebase", "fetch"):
            return ""
        return None

    def commit_on(self, root, ref, sha):
        """A commit `sha` on `ref` in a modelled repo."""
        refs = self.refs[str(root)]
        self.parents[sha] = refs[ref]
        refs[ref] = sha

    @staticmethod
    def _under(path, spec):
        return path == spec or path.startswith(spec + "/")

    def _status(self, args, root):
        """Porcelain, honouring `:(exclude)<dir>` — the pathspec the driver
        holds its own bookkeeping out with when the target repo holds the
        slice folder — a plain `<dir>` pathspec, and `--untracked-files=no`."""
        text = self.dirty_roots.get(str(root), self.dirty)
        excluded = [a[len(":(exclude)"):] for a in args
                    if a.startswith(":(exclude)")]
        tail = args[args.index("--") + 1:] if "--" in args else ()
        included = [a for a in tail if not a.startswith(":(") and a != "."]
        return "\n".join(
            line for line in text.splitlines()
            if not any(self._under(line[3:], x) for x in excluded)
            and (not included
                 or any(self._under(line[3:], x) for x in included))
            and not ("--untracked-files=no" in args
                     and line.startswith("??")))

    def _commit_paths(self, args, root):
        """`commit … -- <dir> [:(exclude)<path>…]`: the tracked changes the
        pathspec matches are committed — the untracked stay dirty, and so
        does everything outside it — and HEAD moves to a new commit."""
        tail = args[args.index("--") + 1:]
        excluded = [a[len(":(exclude)"):] for a in tail
                    if a.startswith(":(exclude)")]
        included = [a for a in tail if not a.startswith(":(")]

        def committed(path):
            return (any(self._under(path, x) for x in included)
                    and not any(self._under(path, x) for x in excluded))

        key = str(root)
        text = self.dirty_roots.get(key, self.dirty)
        kept = "\n".join(line for line in text.splitlines()
                         if line.startswith("??") or not committed(line[3:]))
        if key in self.dirty_roots:
            self.dirty_roots[key] = kept
        else:
            self.dirty = kept
        self.commits += 1
        self.head = f"slicecommit{self.commits}"

    def ok(self, *args, root=None):
        """`git_ok` — the queries answered by an exit status. A recorded
        commit is on its phase branch unless the test says it was lost, and
        in the base branch only when the test says it merged."""
        self.calls.append((root, args))
        if args[:2] == ("merge-base", "--is-ancestor"):
            sha, ref = args[2], args[3]
            if (sha, ref) in self.not_in:
                return False
            if ref.startswith("phase/"):
                return sha not in self.lost
            return sha in self.merged
        if args[:2] == ("cat-file", "-e"):
            rev, _, path = args[2].partition(":")
            return not path or (rev, path) in self.blobs
        if args[:2] == ("worktree", "remove"):
            shutil.rmtree(args[-1], ignore_errors=True)
            self.worktrees.pop(args[-1], None)
        return True

    def raw(self, *args, root=None, check=True):
        """`git_raw` — a blob from `blobs` for `show <rev>:<path>`; anything
        else (the diffs the redactor reads) as `__call__` answers it."""
        if args and args[0] == "show":
            self.calls.append((root, args))
            rev, _, path = args[1].partition(":")
            if (rev, path) not in self.blobs or args in self.fails:
                raise Bailout("protocol_failure",
                              details=f"git {' '.join(args)} failed:\n"
                                      f"fatal: path '{path}' does not exist "
                                      f"in '{rev}'")
            return self.blobs[(rev, path)]
        return self(*args, root=root, check=check)

    def mutations(self, verb):
        return [(root, c) for root, c in self.calls if c[0] == verb]

    def specs_ops(self):
        """The `git -C <specs>` calls (the driver's own stamp commits)."""
        return [c for _, c in self.calls if c and c[0] == "-C"]


@contextlib.contextmanager
def plain_git():
    """Real git, isolated from the machine's config and with an identity to
    commit as — set in os.environ, since the driver's git and the tests'
    run as subprocesses that inherit it."""
    env = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "Test",
           "GIT_COMMITTER_EMAIL": "t@example.invalid"}
    saved = {k: os.environ.get(k) for k in env}
    os.environ.update(env)
    try:
        yield
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def sh(cwd, *args):
    """git in `cwd`, checked; its stdout."""
    return subprocess.run(["git", *args], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout.strip()


def edit(repo, rel, text):
    (repo / rel).parent.mkdir(parents=True, exist_ok=True)
    (repo / rel).write_text(text)
    sh(repo, "add", "-A")
    sh(repo, "commit", "-qm", f"edit {rel}")


def with_origin(tmp, repo):
    """A bare origin for `repo`, its main pushed there, and another clone of
    it — another environment's — to push from."""
    bare = Path(tmp) / f"{repo.name}-origin.git"
    sh(tmp, "init", "-q", "--bare", "-b", "main", str(bare))
    sh(repo, "remote", "add", "origin", str(bare))
    sh(repo, "push", "-q", "-u", "origin", "main")
    other = Path(tmp) / f"{repo.name}-elsewhere"
    sh(tmp, "clone", "-q", str(bare), str(other))
    return other


def pushed(clone, path, text):
    """A commit of `path` in `clone`, pushed to origin; its sha."""
    file = clone / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text)
    sh(clone, "add", path)
    sh(clone, "commit", "-qm", f"elsewhere: {path}")
    sh(clone, "push", "-q", "origin", "main")
    return sh(clone, "rev-parse", "HEAD")


def moved(clone, old, new, **more):
    """A commit in `clone` that moves the file `old` to `new` and has the files
    `more`, each by its path, say what is given; pushed to origin."""
    (clone / new).parent.mkdir(parents=True, exist_ok=True)
    sh(clone, "mv", old, new)
    for path, text in more.items():
        (clone / path).parent.mkdir(parents=True, exist_ok=True)
        (clone / path).write_text(text)
    sh(clone, "add", "-A")
    sh(clone, "commit", "-qm", f"elsewhere: {old} moved")
    sh(clone, "push", "-q", "origin", "main")


def local_commit(repo, path):
    """A commit on the code repo's main that origin has not got; its sha."""
    file = repo / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text("local\n")
    sh(repo, "add", path)
    sh(repo, "commit", "-qm", f"local: {path}")
    return sh(repo, "rev-parse", "HEAD")


def real_log(root, ref="main"):
    return sh(root, "log", "--format=%s", ref).splitlines()


def bare_origin(root, name):
    path = Path(root) / "origins" / f"{name}.git"
    path.parent.mkdir(parents=True, exist_ok=True)
    sh(root, "init", "-q", "--bare", "-b", "main", str(path))
    return path


def tracked_repo(path, files):
    """A repo at `path` holding `files`, committed on main and pushed to a
    bare origin of its own that main tracks."""
    path.mkdir(parents=True, exist_ok=True)
    for rel, text in files.items():
        (path / rel).parent.mkdir(parents=True, exist_ok=True)
        (path / rel).write_text(text)
    origin = bare_origin(path.parent, path.name)
    sh(path, "init", "-q", "-b", "main")
    sh(path, "add", "-A")
    sh(path, "commit", "-qm", "init")
    sh(path, "remote", "add", "origin", str(origin))
    sh(path, "push", "-q", "-u", "origin", "main")
    return path


def commit_file(root, rel, text, subject):
    path = Path(root) / rel
    path.write_text(text)
    sh(root, "add", "--", rel)
    sh(root, "commit", "-qm", subject)
    return sh(root, "rev-parse", "HEAD")
