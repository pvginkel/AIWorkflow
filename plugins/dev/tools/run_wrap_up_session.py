#!/usr/bin/env python3
"""The wrap-up's session: the repos it may change, the files the slice changed there, what it
checks a fix with, and its dispatch, which the fixes pass makes too.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import shlex
import subprocess
import textwrap
import time
from pathlib import Path

import driver_config
import kc_session
import loop_basics
from close_out import dispatch_line, verb_usage
from close_out_worklist import worklist_view
from driver_config import MODELS, TIMEOUTS
from gate_commands import NOTHING_RAN_HINT
from kc_session import SPAWN_ENV, _transcript_path, spawn_flags
from loop_basics import _clip, _read_json
from loop_errors import NewerPlugin
from loop_halts import UsageLimitHalt, session_limit_notice, usage_limit_notice
from plugin_install import TOOLS_DIR
from role_verdicts import WRAP_UP_LISTS, _verdict_valid
from spec_repo_push import pushing_after
from tail_prompts import (
    MECHANICAL_RESIDUE,
    WRAP_UP_DIFF_BLOCK,
    WRAP_UP_HOLD_BLOCK,
    WRAP_UP_NEVER_PRINT_BLOCK,
    WRAP_UP_NEVER_PRINT_ROW,
    WRAP_UP_PROMPT,
)


class RunWrapUpSession:
    """What `RunLoop` hands the wrap-up, and its session."""

    def _wrap_up_repos(self, held: dict[str, str]) -> list[tuple[Path, str]]:
        """The code repos the wrap-up may change, primary first, each with
        the base branch the run recorded there: the roots of the slice's
        merged phases and the primary repo, less the repos the plan holds
        and less a shared repo — the spec repo among them — which it commits
        into on its base, as every agent does, and never branches: whatever
        branch a shared checkout stands on is every session's."""
        held_roots = {Path(key).resolve() for key in held}
        roots = [self.repo_root]
        roots += [r for r in self._phase_roots() if not self._is_primary(r)]
        out: list[tuple[Path, str]] = []
        for root in roots:
            if root.resolve() in held_roots:
                continue
            if self._works_in_worktree(root):
                continue
            out.append((root, self._base_branch(root)))
        return out

    def _wrap_up_gate_text(self, root: Path, fixes: bool = False) -> str:
        """What the wrap-up checks its fixes with in `root`: the targeted
        tests of what it changed, and the verbs that are cheap by nature,
        written for the component it changed; never the suites, which the
        driver's gate after its hand-back runs, once (AIWF-313: in 13 of 13
        wrap-ups that changed code the session ran a component's whole gate,
        13 to 21 minutes, and the driver ran the suites again behind it; no
        red it met was a fix's). Where the gate behind it runs a selection
        (AIWF-345), as in the fixes pass (`fixes`) any repo's can and else the
        primary's alone, it says that no full run follows. A repo whose gate a
        ruling waives, or with no manifest, has none of the driver's behind it,
        and says so."""
        if not self._is_primary(root):
            target = self._repo_path_target(str(root), root)
            ruling = self._gate_ruling(target)
            if ruling is not None:
                return ("the driver gates nothing there — waived by plan.md's "
                        "`## Driver rulings` (substitute: "
                        f"{ruling.substitute_text})")
            if target.gate_argv is None:
                return (f"the driver gates nothing there — {root} has no kc "
                        "manifest; check a fix per that repo's own "
                        "conventions")
        runs = "the driver runs the suites once, after your hand-back."
        if (fixes or self._is_primary(root)) and self._doc_gate_selects(root):
            runs = ("after your hand-back the driver runs a selection of the "
                    "suites, what the project selects from the paths changed, "
                    "and no full run follows before the push. So every "
                    "existing test your change can break is one of your "
                    "targeted tests.")
        return ("the targeted tests of what you changed, in one process, then "
                f"`kc project lint` and `kc project build` from {root}, each "
                "with `--project <component>` for the component you changed. "
                f"{NOTHING_RAN_HINT}. Not `kc project test`: {runs}")

    def _slice_files(self, root: Path) -> list[str]:
        """The files the slice changed in `root`: those of each range its
        phases landed there and of each commit the run's own rounds made
        (`_own_commits`), never of the base since the slice began, which
        carries another slice's work once origin was taken in. Without the
        paths the plan marks never to print."""
        pairs, _ = self._landed_here(root)
        pairs += [(commit.parent, commit.sha)
                  for *_, made in self._own_commits(self._landed()[0])
                  for commit in made if not commit.lost
                  and Path(commit.repo).resolve() == Path(root).resolve()]
        spec = self._section_spec(str(root), self._never_print_here(root))
        return sorted({name for base, head in pairs
                       for name in self.git(
                           "diff", "--name-only", "-z", f"{base}..{head}",
                           *spec, root=root, check=False).split("\0") if name})

    def _wrap_up_secrets(self) -> str:
        """The dispatch's word on a diff the wrap-up reads itself: through the
        redactor, and with the paths the plan marks never to print held out,
        a row per repo a phase that names some landed in."""
        tool = TOOLS_DIR / "redact_secrets.py"
        held = self._doc_never_print(self._landed()[0])
        rows = "\n".join(WRAP_UP_NEVER_PRINT_ROW.format(
            root=root, paths=", ".join(f"`{p}`" for p in paths),
            excludes=" ".join(shlex.quote(f":(exclude){p}") for p in paths))
            for root, paths in held.items())
        return WRAP_UP_DIFF_BLOCK.format(tool=tool) + (
            WRAP_UP_NEVER_PRINT_BLOCK.format(rows=rows) if rows else "")

    def _wrap_up_prompt(self, repos: list[tuple[Path, str]], branch: str,
                        verdict_path: Path) -> str:
        """WRAP_UP_PROMPT. Each repo's row names the files the slice changed
        there, which is where residue is the wrap-up's to fix; past
        SLICE_FILES_CAP they are in `wrap_up_files.txt`, by their full
        paths."""
        rows, listed = [], []
        for root, _ in repos:
            files = self._slice_files(root)
            named = ", ".join(f"`{name}`" for name in files)
            if len(files) > driver_config.SLICE_FILES_CAP:
                listed += [f"{root / name}\n" for name in files]
                named = (f"{len(files)}, listed in "
                         f"{self.slice_dir / 'wrap_up_files.txt'}")
            rows.append(
                f"  - {root} — branch {branch}"
                + (f" — the files the slice changed there: {named}"
                   if files else "")
                + f" — check: {self._wrap_up_gate_text(root)}")
        if listed:
            (self.slice_dir / "wrap_up_files.txt").write_text("".join(listed))
        spec_prose = (", prose of the spec repo"
                      if any(self._is_spec_root(root)
                             for root in self._phase_roots()) else "")
        return WRAP_UP_PROMPT.format(
            slice_name=self.slice_name,
            close_out_line=dispatch_line(self.report_path),
            close_out_verbs=textwrap.indent(
                verb_usage("worklist", "show", "list", "relabel", "restate", "propose",
                           "fold", "amend"),
                "  "),
            worklist=textwrap.indent(worklist_view(self.slice_dir), "  "),
            repo_rows="\n".join(rows) or "  (none — the plan holds every code "
                                         "repo this slice touched)",
            diff_block=self._wrap_up_secrets(),
            spec_root=self.spec_root, spec_prose=spec_prose,
            hold_block=self._hold_block(WRAP_UP_HOLD_BLOCK),
            plan_path=self.plan_path, slice_dir=self.slice_dir,
            verification_path=self.verification_path,
            residue=MECHANICAL_RESIDUE,
            philosophy_line=self._philosophy_line(),
            verdict_path=verdict_path)

    def _dispatch_wrap_up(self, prompt: str, verdict_path: Path,
                          wu: dict, label: str = "[wrap-up]",
                          round_: int = 1, kind: str = "first") -> str | None:
        """The wrap-up's session, through a path of its own: `_spawn` ends
        in `_rule_on_round`, whose protocol failure bails the run, and the
        wrap-up's may not. Kept from the ordinary dispatch: the session
        mechanics (`run_kc_session`), the log lines, the in-flight record,
        the spec tree's base assertion, the account session-limit wait and
        redispatch, and one history row with
        the session and its transcript whatever the outcome — the row the
        run records and the labeller read the role from. Dropped: the verdict nudge, the
        lost-wait recovery, the commit nudge, every bail, the salvage of a
        verdict a timed-out session had written, and the reattach — a resume
        into the stage starts it over. Returns None for a verdict the
        landing may go on from, else the soft failure's reason. The session
        over, whatever its outcome, the spec repo is pushed (`_push_spec`):
        the wrap-up commits the store there on its base. The fixes pass's
        dispatch is the same session under its own `label` and `round_`, and
        its rows' `kind` is `fixes` where the first wrap-up's is `first`."""
        with pushing_after(self._push_spec):
            return self._dispatch_wrap_up_session(prompt, verdict_path, wu,
                                                  label, round_, kind)

    def _dispatch_wrap_up_session(self, prompt: str, verdict_path: Path,
                                  wu: dict, label: str = "[wrap-up]",
                                  round_: int = 1,
                                  kind: str = "first") -> str | None:
        """`_dispatch_wrap_up`'s session and its ruling."""
        role, cwd = "wrap-up", self.repo_root
        model, effort = MODELS[role]
        facts = self._round_facts(role, kind)

        def _note_session(sid: str) -> None:
            self.log(f"{label} session {sid} — transcript "
                     f"{_transcript_path(cwd, sid)}")
            wu["session"] = sid
            self._add_conversation(sid)
            in_flight = self.state.get("in_flight")
            if in_flight and in_flight.get("session") != sid:
                in_flight["session"] = sid
            self._save_state()

        while True:
            # The wrap-up never reattaches: a halt here leaves the stage for
            # the resume to start over from a clean slate, as an interrupt.
            self._halt_point(f"before the {label} session")
            self.log(f"{label} session starting")
            self.announce(label.strip("[]"))
            verdict_path.unlink(missing_ok=True)
            facts["started_at"] = loop_basics._now_iso()
            self.state["in_flight"] = {
                "phase": None, "role": role, "round": round_,
                "verdict_path": str(verdict_path), "session": None,
                **facts,
                **({"behind": self._reattach} if self._reattach else {}),
            }
            self._save_state()
            t0 = time.monotonic()
            try:
                self._assert_spec_on_base()
                self._assert_current()
                returncode, result = kc_session.run_kc_session(
                    prompt=prompt, cwd=str(cwd), timeout=TIMEOUTS[role],
                    agent=role, model=model, effort=effort,
                    extra_env=SPAWN_ENV,
                    flags=spawn_flags(role, self.log),
                    progress=lambda line: self._emit(f"    {label} {line}"),
                    on_session=_note_session,
                )
            except subprocess.TimeoutExpired:
                sid = (self.state.get("in_flight") or {}).get("session")
                self.state["in_flight"] = self._reattach
                why = f"the session timed out after {TIMEOUTS[role]}s"
                self._record(None, role, round_, "timeout", why, sid,
                             TIMEOUTS[role],
                             transcript=_transcript_path(cwd, sid),
                             dispatch=facts)
                self._debrief(role, None, round_, TIMEOUTS[role])
                self.log(f"{label} → timeout: {why}")
                return why
            except (Exception, NewerPlugin):
                # Never a session to reattach to: the resume starts over.
                self.state["in_flight"] = self._reattach
                self._save_state()
                raise
            duration_s = int(time.monotonic() - t0)
            session_id = result.session_id
            verdict = _read_json(verdict_path)
            valid = isinstance(verdict, dict) and _verdict_valid(role, verdict)
            notice = None if valid else session_limit_notice(result)
            limit = None if valid else usage_limit_notice(result)
            if notice is None and limit is not None:
                # Never a session to reattach to: the resume starts over.
                self.state["in_flight"] = self._reattach
                self._save_state()
                raise UsageLimitHalt(f"in the {label} session", limit)
            if notice is None:
                break
            self.state["in_flight"] = self._reattach
            self._record(None, role, round_, "session_limit",
                         notice.replace("\n", " ")[:200], session_id,
                         duration_s, transcript=_transcript_path(cwd, session_id),
                         dispatch=facts)
            self._wait_out_session_limit(notice, label)

        self.state["in_flight"] = self._reattach
        transcript = _transcript_path(cwd, session_id)
        if not valid:
            if verdict is None:
                why = "it wrote no verdict"
            else:
                outcome = verdict.get("outcome") if isinstance(verdict, dict) \
                    else type(verdict).__name__
                why = f"its verdict is invalid (outcome {outcome!r})"
            summary = f"{why}; the session ended rc={returncode}"
            self._record(None, role, round_, "invalid", summary, session_id,
                         duration_s, transcript=transcript, dispatch=facts)
            self._debrief(role, None, round_, duration_s, verdict)
            self.log(f"{label} → invalid: {summary}")
            return why
        if returncode != 0:
            self.log(f"{label} session ended rc={returncode} but had written "
                     f"{verdict_path.name} — taken")
        outcome = verdict["outcome"]
        summary = str(verdict.get("summary") or "")
        lists = {key: [str(x) for x in verdict[key]] for key in WRAP_UP_LISTS
                 if isinstance(verdict.get(key), list)}
        self._record(None, role, round_, outcome, summary, session_id,
                     duration_s, transcript=transcript, extra=lists,
                     dispatch=facts)
        self._debrief(role, None, round_, duration_s, verdict)
        self.log(f"{label} → {outcome}: {summary[:160]}")
        if outcome == "blocked":
            return "it answered blocked" + (f": {_clip(summary, 200)}"
                                            if summary else "")
        return None
