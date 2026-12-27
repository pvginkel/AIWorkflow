#!/usr/bin/env python3
"""The push of the spec repo, which both loops make: whether they may, the push itself,
and what their state file keeps of one that did not land. Stdlib only.
"""

import contextlib
import os
import subprocess
from pathlib import Path

import loop_basics
import project_config
from loop_git import _git_in

# ---------------------------------------------------------------------------
# The spec repo's push (AIWF-159). Both loops push the tree that holds the
# slice folder after each commit of theirs and after each session they
# dispatch returns; a push they could not make is their state file's
# `spec_unpushed`, kept, with the `since` of its first failure, until one
# lands.
# ---------------------------------------------------------------------------

SPEC_PUSH_TIMEOUT = 120
SPEC_PUSH_UNGRANTED = ("push not granted: the loop was launched without "
                       "--spec-push")
SPEC_PUSH_HELP = ("the brief's grants pre-approve a push of the spec repo: "
                  "push it after each commit; without it the push is skipped "
                  "and recorded as spec_unpushed")


def spec_push_refusal(repo_root: Path, granted: bool) -> str | None:
    """Why the loop may not push the spec repo now, or None where it may:
    `push.enabled`, read from the code repo's `.aiworkflowrc` afresh at
    every call — a config that no longer loads is a reason, never a bail —
    then the launch's `--spec-push` grant. One line, as the state file and
    `status` carry it."""
    try:
        enabled = project_config.load(repo_root).push
    except project_config.ConfigError as e:
        first = next((line.strip() for line in str(e).splitlines()
                      if line.strip()), type(e).__name__)
        return f"push.enabled could not be read: {first}"
    if not enabled:
        return ("push is disabled: push.enabled = false in "
                f"{repo_root}/.aiworkflowrc")
    if not granted:
        return SPEC_PUSH_UNGRANTED
    return None


def _push_refusal_line(output: str) -> str:
    """The line of a refused `git push` that says why: the first that opens
    with `!`, `error:` or `fatal:`, else the last one, its runs of blanks
    closed up."""
    lines = [" ".join(line.split()) for line in output.splitlines()
             if line.strip()]
    return next((line for line in lines
                 if line.startswith(("!", "error:", "fatal:"))),
                lines[-1] if lines else "")


def push_spec(spec_root: Path, *, refused: str | None,
              previous: dict | None, branch: str | None = None) -> dict | None:
    """Push the spec repo's `branch` — the base the loop recorded for it;
    None, the branch checked out — to its upstream, and return None where
    nothing on it is unpushed afterwards — it was pushed, or there was
    nothing to push — else the record of why it is: {tip, ahead,
    environment, since, error}, `since` carried from `previous`. A named
    branch is read and pushed by its ref whatever HEAD stands on, so a tree
    left on a hand-checked-out branch never has that branch pushed; a named
    branch the repo does not have is a record, `no branch <branch> in the
    spec repo`, since the base the loop commits to is gone.

    Nothing ahead of the upstream's remote-tracking ref is None with no
    push and no record, `refused` or not. Then `refused` (the loop's
    `spec_push_refusal`) is the record's error with no push; so is a branch
    with no upstream. Else a plain `git push <remote>
    refs/heads/<branch>:<merge>` — never forced, no `+` refspec, no prompt,
    SPEC_PUSH_TIMEOUT — whose refusal or timeout is the error. Never raises:
    any other failure is a record too, and a repo that cannot be read
    answers `previous` as it stands, since nothing is known to have
    changed."""
    kept = previous if isinstance(previous, dict) else None

    def git(*args: str, timeout: float | None = None,
            env: dict | None = None) -> tuple[int, str, str]:
        result = subprocess.run(["git", *args], cwd=str(spec_root),
                                capture_output=True, text=True,
                                timeout=timeout, env=env)
        return result.returncode, result.stdout.strip(), result.stderr.strip()

    try:
        code, _, _ = git("rev-parse", "--git-dir")
        if code == 0 and branch is None:
            code, tip, _ = git("rev-parse", "--verify", "--quiet", "HEAD")
        elif code == 0:
            _, tip, _ = git("rev-parse", "--verify", "--quiet",
                            f"refs/heads/{branch}")
    except Exception:   # no such directory, no git
        return kept
    if code != 0:       # not a repo, or nothing committed on HEAD yet
        return kept
    ahead: int | None = None

    def record(error: str) -> dict:
        return {"tip": tip or None, "ahead": ahead,
                "environment": os.environ.get("KUBECODER_ENVIRONMENT_ID")
                or None,
                "since": (kept.get("since") if kept else None) or loop_basics._now_iso(),
                "error": error}

    try:
        if branch is not None and not tip:
            return record(f"no branch {branch} in the spec repo")
        if branch is None:
            _, branch, _ = git("rev-parse", "--abbrev-ref", "HEAD")
            branch = branch or "HEAD"
        remote = merge = ""
        if branch != "HEAD":
            _, remote, _ = git("config", "--get", f"branch.{branch}.remote")
            _, merge, _ = git("config", "--get", f"branch.{branch}.merge")
        upstream = bool(remote and merge)
        if upstream:
            code, count, _ = git("rev-list", "--count",
                                 f"{branch}@{{u}}..{tip}")
            if code == 0 and count.isdigit():
                ahead = int(count)
        if ahead == 0:
            return None
        if refused is not None:
            return record(refused)
        if not upstream:
            return record(f"no upstream for {branch}")
        try:
            code, out, err = git(
                "push", remote, f"refs/heads/{branch}:{merge}",
                timeout=SPEC_PUSH_TIMEOUT,
                env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
        except subprocess.TimeoutExpired:
            return record(f"git push timed out after {SPEC_PUSH_TIMEOUT}s")
        if code == 0:
            return None
        return record("git push refused: "
                      + (_push_refusal_line(f"{err}\n{out}")
                         or f"git exited {code}"))
    except Exception as e:
        return record(f"the push could not be made: {type(e).__name__}: {e}")


def _spec_unpushed_facts(record: dict) -> tuple[str, str, str]:
    ahead = record.get("ahead")
    return (str(record.get("tip") or "?")[:12],
            "?" if ahead is None else str(ahead),
            record.get("environment") or "(unset)")


def spec_unpushed_line(record: dict) -> str:
    """A loop's `status` line for its state file's `spec_unpushed`."""
    tip, ahead, env = _spec_unpushed_facts(record)
    return (f"spec repo unpushed since {record.get('since') or '?'}: {tip}, "
            f"{ahead} ahead, environment {env} — {record.get('error')}")


def settle_spec_push(state: dict, record: dict | None, spec_root: Path,
                     branch: str | None = None) -> tuple[bool, str | None]:
    """`push_spec`'s answer into a loop's state: `spec_unpushed` set to the
    record, or dropped on None. Returns whether the state changed, and the
    log line owed — only on a change of story: a record that is new or
    says another error than the one before, or one cleared, naming the sha
    `branch` (None: HEAD) stands at. A push that lands with no record before
    it is no news."""
    had = "spec_unpushed" in state
    previous = state.get("spec_unpushed")
    if record is None:
        if not had:
            return False, None
        state.pop("spec_unpushed", None)
        try:
            head = _git_in(spec_root, "rev-parse", "--verify",
                           f"refs/heads/{branch}" if branch else "HEAD")[:12]
        except ValueError:
            head = "?"
        return True, f"[spec-push] pushed {head} — spec_unpushed cleared"
    state["spec_unpushed"] = record
    changed = record != previous
    if isinstance(previous, dict) and previous.get("error") == record["error"]:
        return changed, None
    tip, ahead, env = _spec_unpushed_facts(record)
    return changed, (f"[spec-push] not pushed: {record['error']} — tip {tip}, "
                     f"{ahead} ahead, environment {env}")


@contextlib.contextmanager
def pushing_after(push):
    """Run `push()` once the block ends, whether it returned or raised — a
    bail or a halt included, so a round that stops still pushes what its
    session committed — but not on an interrupt: `stop` waits on the
    driver, and the resume's first push takes what this one would have."""
    try:
        yield
    except KeyboardInterrupt:
        raise
    except BaseException:
        push()
        raise
    push()
