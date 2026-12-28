#!/usr/bin/env python3
"""The checks that ask `kc`: it is on PATH, its control plane is up, the repo's manifest lists
components and has no app called `github`, no shared repo's manifest declares a setup, and the
baseline builds.

Under run the baseline *acts* first: `kc project setup` installs what the repo's lockfiles ask for
before the build, so an install behind its lockfile does not read as a red baseline. A red or
timed-out setup is a `warning:` line when the build is green (docs/preflight.md, "Notes on the run
baseline").
"""

import json
import re
import shutil
import subprocess
from pathlib import Path

import github_target
import held_elsewhere
import kc_environment
from close_out_text import _join
from gate_commands import GATE_OUTCOME_LABELS, KC_NOTHING_RAN, kc_outcome
from preflight_answer import CONTRACT_DOC, fail, note
from repo_apps import app_of


def check_kc() -> None:
    if shutil.which("kc") is None:
        fail(2, "kc", "`kc` is not on PATH, and this pipeline is kc-native: it "
                      "requires the KubeCoder CLI.",
             "Run inside a KubeCoder pod, where `kc` is always available.")


def check_kc_status() -> None:
    """The control plane must be up before a command that dispatches sessions.

    `kc status` probes the worker daemon (one loopback /healthz) and the
    controller (the authenticated env self-read), and exits non-zero when
    either fails. Both probes are bounded by the CLI itself (5s + 10s), so no
    timeout is needed here. Its report goes to stdout; a precondition failure
    (a broken or outdated pod) goes to stderr — relay whichever spoke.
    """
    result = subprocess.run(["kc", "status"], capture_output=True, text=True)
    if result.returncode != 0:
        report = (result.stdout + result.stderr).strip()
        fail(2, "kc_status",
             "`kc status` reports a broken control plane. Every agent this "
             "pipeline dispatches runs through `kc session`, so the first "
             "dispatch would fail.",
             "Mend the half of the control plane the report names as down.",
             report)


def list_components(root: Path, check: str) -> list[dict]:
    """`kc project list --output=json` in `root`: kc's components, each
    {name, cwd, description}, in manifest order. A list kc cannot give, or
    gives as no JSON, fails `check`."""
    result = subprocess.run(
        ["kc", "project", "list", "--output=json"],
        cwd=str(root), capture_output=True, text=True)
    if result.returncode != 0:
        fail(1, check,
             "No valid `.kubecoder/project.yaml` manifest: `kc project list "
             f"--output=json` failed (rc={result.returncode}).",
             f"Author a manifest so `kc project list` returns the components "
             f"(the project contract: {CONTRACT_DOC}).",
             (result.stderr or result.stdout).strip())
    try:
        return json.loads(result.stdout)
    except (json.JSONDecodeError, ValueError):
        fail(1, check,
             "`kc project list --output=json` did not emit valid JSON.",
             f"Correct the manifest, `.kubecoder/project.yaml` (the project "
             f"contract: {CONTRACT_DOC}).")


def check_manifest(root: Path) -> None:
    """The manifest lists components, none of them of an app called `github`: a
    plan names a repo on GitHub in the same form as such a component. One whose
    files another repo holds is a `warning:` line."""
    components = list_components(root, "manifest")
    if not components:
        fail(1, "manifest", "`.kubecoder/project.yaml` declares no components.",
             f"Add at least one (the project contract: {CONTRACT_DOC}).")
    github = [c["name"] for c in components
              if app_of(c["name"]) == github_target.PREFIX.rstrip(":")]
    if github:
        fail(1, "manifest",
             "`.kubecoder/project.yaml` has an app called `github`, by "
             + _join([f"`{name}`" for name in github])
             + ": what stands before the colon in a component's name is its "
             "app, and a plan names a repo on GitHub as "
             "`github:<owner>/<name>`, so such a component would be read as "
             "a repo.",
             f"Give the app another name (the project contract: "
             f"{CONTRACT_DOC}).")
    away = held_elsewhere.outside(
        {c["name"]: Path(c["cwd"]) for c in components if c.get("cwd")}, root)
    for name, cwd in away.items():
        note("manifest", held_elsewhere.warning(name, root, cwd))


def check_shared_setup() -> None:
    """A `warning:` line for each repo kc marks `shared` whose manifest
    declares a setup, by `kc project info`'s `setup:` line. A phase on a
    shared repo works in a linked worktree of its own, and the run loop runs
    `kc project setup` in the shared checkout alone, never in that worktree
    (run-loop.md § The plan is the queue), so a gate there that needs what setup installs
    goes red on code that is fine and sends the writer into fix rounds. The
    shared repos are spec repos, with no manifest and the plugin's own
    stdlib spec check for a gate, so the limit is warned on rather than
    built. kc not answering, and a shared repo with no manifest, pass."""
    try:
        shared = kc_environment.shared_repo_dirs()
    except ValueError:
        return
    for repo in sorted(shared):
        if not (repo / kc_environment.MANIFEST_REL).is_file():
            continue
        try:
            info = subprocess.run(["kc", "project", "info"], cwd=str(repo),
                                  capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if info.returncode == 0 and re.search(r"^\s*-\s*setup:", info.stdout,
                                              re.MULTILINE):
            note("shared_setup",
                 f"{repo} is a repo kc marks shared, and its manifest declares "
                 f"a setup: a phase on it works in a worktree where the run "
                 f"loop runs no `kc project setup`, so a gate there that needs "
                 f"what setup installs goes red on code that is fine. Keep "
                 f"that repo's gate free of setup")


# How much of each command's output a red baseline's message carries.
SETUP_TAIL = 20
BUILD_TAIL = 40


def _captured(stream: str | bytes | None) -> str:
    """A captured stream as text: a TimeoutExpired's partial output may be
    bytes, or None when nothing was read before the kill."""
    if isinstance(stream, bytes):
        return stream.decode(errors="replace")
    return stream or ""


def check_baseline_build(root: Path) -> None:
    """`kc project setup`, then the baseline `kc project build`. Setup runs
    first so a dependency added since the last setup does not read as a red
    baseline — PilotApp's type-check met TS2307 "Cannot find module 'pg'"
    after a template sync added `pg` to its lockfile, and setup made it
    green. As in the run loop's `_setup_targets`, setup does not decide, the
    build does: a red or timed-out setup is one `warning:` line under a green
    build, and a red build's message carries setup's outcome and last lines,
    a failed setup named as the first thing to fix. SETUP_TIMEOUT bounds a
    hung setup; exit 3 (nothing ran) passes for both verbs."""
    try:
        setup = subprocess.run(
            ["kc", "project", "setup"], cwd=str(root), capture_output=True,
            text=True, timeout=kc_environment.SETUP_TIMEOUT)
    except subprocess.TimeoutExpired as expired:
        setup_output = _captured(expired.stdout) + _captured(expired.stderr)
        outcome = "timed_out"
        setup_said = setup_failed = f"timed out after {kc_environment.SETUP_TIMEOUT}s"
    else:
        setup_output = setup.stdout + setup.stderr
        outcome = kc_outcome(setup.returncode)
        setup_said = (f"{GATE_OUTCOME_LABELS[outcome]} "
                      f"(exit {setup.returncode})")
        setup_failed = (f"failed (exit {setup.returncode})"
                        if outcome == "red" else None)
    setup_lines = setup_output.strip().splitlines()

    result = subprocess.run(
        ["kc", "project", "build"], cwd=str(root), capture_output=True, text=True)
    if result.returncode in (0, KC_NOTHING_RAN):
        if setup_failed:
            built = ("was green" if result.returncode == 0
                     else f"had nothing to build (exit {KC_NOTHING_RAN})")
            last = next((line.strip() for line in reversed(setup_lines)
                         if line.strip()), "")
            note("baseline_build",
                 f"`kc project setup` {setup_failed}, but the baseline "
                 f"`kc project build` {built}, so the run goes on — the phase "
                 f"gates meet what setup could not install"
                 + (f" (setup's last line: {last})" if last else ""))
        return

    fix = "Fix the baseline, or narrow the manifest's build list."
    if setup_failed:
        about_setup = f"`kc project setup`, run before it, {setup_failed}."
        fix = ("Fix setup's own failure first — the build may be red only "
               "for what setup could not install. Then " + fix[0].lower()
               + fix[1:])
    elif outcome == "green":
        about_setup = ("`kc project setup` ran green before it, so the red is "
                       "not install state.")
    else:
        about_setup = ("The repo defines no `kc project setup`, so none ran "
                       "before it.")
    tail = (result.stdout + result.stderr).strip().splitlines()[-BUILD_TAIL:]
    fail(1, "baseline_build",
         "Baseline `kc project build` failed — the suite must be green before "
         "a slice runs (a baseline-broken build screams on task 1 otherwise). "
         + about_setup,
         fix,
         "\n\n".join([
             "\n".join([f"`kc project setup` → {setup_said}:",
                        *setup_lines[-SETUP_TAIL:]]),
             "\n".join([f"`kc project build` → RED (exit {result.returncode}):",
                        *tail])]))
