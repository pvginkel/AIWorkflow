#!/usr/bin/env python3
"""What a run asks the operator before it goes on: the actions owed before it starts, the
asks of a stop, a writer's question or action with its renders, and the document they go
into. Stdlib only.
"""

import contextlib
from collections.abc import Sequence
from pathlib import Path

import asks
import asks_checks
import checks
from close_out_store import prerun_actions
from close_out_text import _join, _prose
from kc_environment import oom_killed_ask
from loop_errors import Bailout
from review_funding import REVIEW_ROUND_CAP, ReviewCall


def check_results(check: str | None, repo_root: Path,
                  spec_root: Path) -> list[tuple[str, bool, str]]:
    """What an action's checks say now, a `(check, holds, why)` each. Empty
    where the check is `manual`, absent or not the vocabulary's: there is
    nothing to evaluate."""
    try:
        parsed = checks.parse(check) if check else []
    except checks.CheckError:
        parsed = []
    if checks.is_manual(parsed):
        return []
    return [(c.text, *checks.evaluate(c, repo_root=repo_root,
                                      spec_root=spec_root)) for c in parsed]


def prerun_status(slice_dir: Path, repo_root: Path, spec_root: Path,
                  skip: Sequence[str] = ()) -> list[dict]:
    """Each action the run needs before it starts, but those in `skip`, with
    what its checks say now (AIWF-88): the action's fields, `results`
    (`check_results`) and `met`. Every check holding meets it, struck or not;
    one failing leaves it open, a strike notwithstanding (a strike does not
    make the fact true: slice 007). An action with nothing to evaluate is met
    once a person struck it."""
    out = []
    for action in prerun_actions(slice_dir):
        if action["id"] in skip:
            continue
        results = check_results(action["check"], repo_root, spec_root)
        met = (all(holds for _, holds, _ in results) if results
               else action["struck"])
        out.append({**action, "results": results, "met": met})
    return out


def _prerun_ask(action: dict) -> dict:
    """The `action` ask of a pre-run action still open: its body, then what
    stands between it and the run."""
    if action["results"]:
        said = "\n".join(f"- `{check}`: {why}" for check, holds, why
                          in action["results"] if not holds)
        tail = ("**Not met yet.** The run starts once every check holds; it "
                "evaluates them again when it resumes:\n\n" + said)
    else:
        tail = ("**Open.** No check shows this done: once you report it done, "
                "the action is struck and the run starts.")
    body = "\n\n".join(part for part in (_prose(action["body"].splitlines()), tail)
                        if part.strip())
    ask = {"kind": "action", "id": action["id"], "headline": action["headline"],
           "body": body}
    if action.get("check"):
        ask["check"] = action["check"]
    return ask


# What each operator question's document says about itself: its file's
# slug, the title's tail, what happens once it is answered, and — for a
# reason whose raise site gives no asks — the one ask it puts.
QUESTION_DOCS = {
    "operator_question": (
        "run-question", "a question from the run",
        "Your answer goes into plan.md's rulings in your words, and the run "
        "resumes where it stopped: the next writer reads the ruling there."),
    "run_action": (
        "run-action", "an action from the run",
        "Once it is done, what you paste back with Done goes into plan.md's "
        "rulings, and the run resumes where it stopped: the role after it "
        "reads it there."),
    "review_question": (
        "review-question", "a review it does not settle on its own",
        "Your answer goes into plan.md's rulings in your words, and the run "
        "resumes where it stopped without reviewing that round again: into "
        "the further fix round, or on to what follows the review. A slice "
        "you stop stays stopped."),
    "red_question": (
        "red-question", "a red nothing settled",
        "Your answer goes into plan.md's rulings in your words, and the run "
        "resumes where it stopped: into the further phase, or on over the red "
        "you accept. A slice you stop stays stopped."),
    "delivery_hold": (
        "push-check", "a check that holds its push",
        "Nothing of the slice goes out from that repo until this is settled. "
        "Then the run resumes where it stopped. A slice you stop stays "
        "stopped."),
    "delivery_red": (
        "red-build", "a red build nobody settled",
        "The slice's push is on origin, and its build is red. Your answer is "
        "carried out, and the run resumes: it looks at that build once more "
        "and has the same code built again where it is still red, or runs the "
        "phase that fixes it. A slice you stop stays stopped."),
    "owed_hold": (
        "before-the-push", "what it owes before its push",
        "Nothing more of the slice goes out until this is settled. Your "
        "answer is written into "
        "the close-out report, or into plan.md where the fix is a phase, and "
        "the run resumes where it stopped: it reads the report again before "
        "anything goes out. A slice you stop stays stopped."),
    "another_run": (
        "another-run", "what another run left where it pushes",
        "Nothing more of this slice goes out from there until this is settled. "
        "Where you let those commits out, the run resumes and pushes them with "
        "its own. Else it stays stopped, and looks again when it is started."),
    "push_ask": (
        "push", "a push nobody asked you about",
        "Nothing of the slice goes out from there until this is settled. On "
        "your word the run resumes and pushes it. A repo whose push you hold "
        "is left for you to push, and the rest of the slice goes on."),
    "prerun_action": (
        "before-the-run", "owed before its run",
        "The run starts once every action here is done: it evaluates the "
        "checks it can run, and an action without one is struck once you "
        "report it done."),
    "generation_exhausted": (
        "follow-up-cap", "follow-up work past its cap",
        "Your answer goes into plan.md's rulings in your words; the run-slice "
        "session edits the plan to it and resumes the run."),
    "plan_doc": (
        "plan-fix", "a fix to its plan",
        "Your answer goes into plan.md's rulings in your words; the run-slice "
        "session corrects the plan to it and resumes the run."),
    "missing_tools": (
        "missing-tools", "tool containers its repos call",
        "The run resumes in the environment once it runs them; it checks "
        "again before it dispatches anything."),
    "missing_services": (
        "missing-services", "services its environment declares",
        "The run resumes in the environment once it runs them; it checks "
        "again before it dispatches anything."),
    "service_oom_killed": (
        "service-oom-killed", "a container killed for memory",
        "The run resumes in the environment once the container has the "
        "memory, and the gate it killed runs again."),
}
# The same for the fixes pass's own questions (fixes_questions.py). Its slice is
# delivered and its close-out answered, so nothing here waits on them but the
# fixes themselves.
_PASS_GOES_ON = ("The slice itself is out, and only its fixes pass waits. Your "
                 "answer has that go on from where it stopped")
FIXES_DOCS = {
    "delivery_hold": (
        "push-check", "a check that holds the push of its fixes",
        f"{_PASS_GOES_ON}: with that push, or to its end with the fixes left "
        "out."),
    "delivery_red": (
        "red-build", "a red build of its fixes",
        f"{_PASS_GOES_ON}: it looks at that build once more and has the same "
        "code built again where it is still red, or goes on over it."),
    "rollout_failed": (
        "failed-rollout", "a failed rollout of its fixes",
        f"{_PASS_GOES_ON}: it follows that push once more, or goes on over "
        "it."),
    "owed_hold": (
        "before-the-push", "what its fixes owe before their push",
        f"{_PASS_GOES_ON}: it reads the close-out report again, or ends with "
        "the fixes left out."),
    "push_ask": (
        "push", "a push of its fixes nobody asked you about",
        f"{_PASS_GOES_ON}: with that push, or to its end with the fixes left "
        "out."),
    "service_oom_killed": (
        "service-oom-killed", "a container killed for memory",
        f"{_PASS_GOES_ON}, in the environment once the container has the "
        "memory: the gate it killed runs again."),
}
_QUESTION_DEFAULT = (
    "run-question", "a question from the run",
    "Your answer goes into plan.md's rulings in your words, and the run "
    "resumes where it stopped.")


def question_asks(bail: Bailout) -> list[dict]:
    """The asks of an operator question's document: the raise site's own, or
    the one its reason puts — a decision with the driver's proposal for a
    plan problem or an exhausted generation, an `action` for an
    environment fact, a question otherwise."""
    if bail.asks:
        return bail.asks
    body = _prose((bail.details or "").splitlines()) or "(no details)"
    where = f" in P{bail.phase}" if bail.phase else ""
    if bail.reason == "generation_exhausted":
        return [{"kind": "decision", "headline": "Stop the follow-up work here",
                 "body": body,
                 "proposal": "Stop here: the work appended last goes to the "
                             "close-out for a later slice, its phases taken "
                             "out of plan.md, and the run goes on to its "
                             "docs and its push."}]
    if bail.reason == "plan_doc":
        return [{"kind": "decision", "headline": f"Correct plan.md{where}",
                 "body": body,
                 "proposal": "The run-slice session corrects plan.md as each "
                             "problem says, commits it and resumes the run."}]
    if bail.reason == "missing_tools":
        return [{"kind": "action",
                 "headline": "Give this environment the tool containers",
                 "body": body,
                 "check": "the pod runs every tool container the run's repos "
                          "call (`kc env describe`)"}]
    if bail.reason == "missing_services":
        return [{"kind": "action",
                 "headline": "Give this environment the services",
                 "body": body,
                 "check": "the pod runs every service the host's environment "
                          "config declares (`kc env describe`)"}]
    if bail.reason == "service_oom_killed":
        return [oom_killed_ask([], bail.details)]
    return [{"kind": "question", "headline": f"The run's question{where}",
             "body": body}]


RENDER_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg")


def question_renders(slice_dir: Path, phase_id: str,
                     listed) -> tuple[list[str], list[str]]:
    """The renders a code-writer's `question` or `action` verdict lists, as
    its document attaches them (AIWF-167): (kept, dropped). A path,
    relative to the slice folder, is kept where it resolves — `..` and
    symlinks followed — to a regular file inside the folder's own
    `renders/P<phase_id>/` with an image suffix (RENDER_SUFFIXES, any case): slice-relative, in the
    order given, each once. Every other is dropped, as `<path>: <why>`."""
    root = Path(slice_dir).resolve()
    folder = root / "renders" / f"P{phase_id}"
    kept: list[str] = []
    dropped: list[str] = []
    if listed in (None, []):
        return kept, dropped
    if not isinstance(listed, list):
        return kept, [f"{listed!r}: `renders` is not a list"]
    for item in listed:
        if not isinstance(item, str) or not item.strip():
            dropped.append(f"{item!r}: not a path")
            continue
        try:
            path = (root / item.strip()).resolve()
        except (OSError, RuntimeError) as e:
            dropped.append(f"{item}: not resolved ({e})")
            continue
        if not path.is_relative_to(folder):
            why = f"not inside renders/P{phase_id}/"
        elif path.suffix.lower() not in RENDER_SUFFIXES:
            why = "not an image"
        elif not path.is_file():
            why = "no such file" if not path.exists() else "not a regular file"
        else:
            rel = path.relative_to(root).as_posix()
            if rel not in kept:
                kept.append(rel)
            continue
        dropped.append(f"{item}: {why}")
    return kept, dropped


def renders_sentence(renders: Sequence[str]) -> str:
    """The sentence a question's ask says its attached renders in."""
    names = _join([f"`{r}`" for r in renders])
    return (f"Open the render{'s' if len(renders) > 1 else ''} attached to "
            f"this document before you answer: {names}.")


def writer_question_ask(verdict: dict, phase_id: str | None,
                        renders: Sequence[str] = ()) -> dict:
    """A writer's `question` verdict as its document's ask: a decision where
    it gives `options` (labels, or `{label, line}`) — with its `recommend`
    where it gives one — a question otherwise, its body ending on the
    sentence that names `renders` where it attaches any. The doc phase's
    writer has no phase."""
    role, where = (("code-writer", f" in P{phase_id}") if phase_id
                   else ("doc-writer", " in the doc phase"))
    body = _prose(str(verdict.get("summary") or "").splitlines()) \
        or "(the writer gave no text)"
    if renders:
        body += "\n\n" + renders_sentence(renders)
    ask = {"kind": "question", "headline": f"The {role}'s question{where}",
           "body": body}
    options = verdict.get("options")
    if isinstance(options, list) and options:
        ask.update(kind="decision", options=options)
        if isinstance(verdict.get("recommend"), str) and verdict["recommend"].strip():
            ask["recommend"] = verdict["recommend"].strip()
    return ask


def run_action_ask(verdict: dict, role: str, phase_id: str | None = None,
                   renders: Sequence[str] = ()) -> dict:
    """A run role's `action` verdict as its document's ask (AIWF-266): an
    `action` whose body is its `summary` — what to do and where — then the
    sentence that names `renders` where it attaches any, then, where it
    gives a `paste_back`, the one line of output to paste back with Done.
    `role` is the headline's name for it: the code-writer, in its phase, or
    the test agent, which has none."""
    where = f" in P{phase_id}" if phase_id else ""
    body = _prose(str(verdict.get("summary") or "").splitlines()) \
        or f"(the {role} gave no text)"
    if renders:
        body += "\n\n" + renders_sentence(renders)
    paste_back = " ".join(str(verdict.get("paste_back") or "").split())
    if paste_back:
        body += f"\n\n**What to paste back:** {paste_back}"
    return {"kind": "action", "headline": f"The {role}'s action{where}",
            "body": body}


def review_question_ask(review: int, round_: int, call: "ReviewCall",
                        path: str, attached: bool = True,
                        critical: bool = False) -> dict:
    """The ask the driver's own review question puts (`review_call`'s
    `ask`): the rule's sentence, the findings it names, the review file
    (`path`, slice-relative) attached where it is on disk, and the
    courses, a fourth of them where the review said `critical`: what it
    found may be in a commit that no later one takes it out of. `review` is
    the slice review's number, `round_` its round over the work it read."""
    named = "\n".join(
        f"- {f.get('id', '?')} ({f.get('severity', '?')}, "
        f"{f.get('anchor', '?')}): "
        + (" ".join(str(f.get("summary") or "").split()) or "(no summary)")
        for f in call.asked)
    body = call.why + (f"\n\nThe findings:\n\n{named}" if named else "")
    body += (f"\n\nThe review is `{path}`"
             + (", attached to this document. " if attached else
                ", which the run did not find to attach. ")
             + "Each course goes on from this review as it stands: none "
             "reviews it again.")
    after = round_ + 1
    fix_line = ("One further fix round for these findings, then review round "
                f"{after}: a finding that still clears the bar there asks you "
                "again" if after >= REVIEW_ROUND_CAP else
                "One further fix round for these findings, then review round "
                f"{after}, which goes on by the loop's own rule")
    return {"kind": "decision",
            "headline": f"How the slice goes on after review {review}",
            "body": body,
            "options": [
                {"label": "Fix once more", "line": fix_line + "."},
                *([{"label": "Take it out",
                    "line": "For what a commit must not carry, a private text "
                            "or a secret: the run's session takes it out of "
                            "the commit that has it, none of which is on "
                            "origin yet. It gets no fix phase, and any other "
                            "finding here still does."}] if critical else []),
                {"label": "Go on",
                 "line": "The slice goes on with the findings as they stand, "
                         "recorded in the close-out report."},
                {"label": "Stop the slice",
                 "line": "The run stays stopped here."}]}


def _append_ask(store: dict, ask: dict) -> None:
    """One ask into the store; where its block's fields are refused — a
    writer's options asks.py will not take — the ask goes as a plain
    question with the options said in its body, never dropped."""
    fields = {k: ask[k] for k in asks_checks.BLOCK_KEYS if ask.get(k) not in (None, "", [])}
    try:
        asks.append(store, ask["kind"], ask["headline"], ask["body"],
                    id=ask.get("id"), **fields)
        return
    except asks_checks.AskError:
        if not fields:
            raise
    said = [f"- {o.get('label') if isinstance(o, dict) else o}"
            + (f": {o['line']}" if isinstance(o, dict) and o.get("line") else "")
            for o in fields.get("options") or ()]
    body = ask["body"]
    if said:
        body += "\n\nThe options it gave:\n\n" + "\n".join(said)
        if fields.get("recommend"):
            body += f"\n\nIt recommends {fields['recommend']}."
    asks.append(store, "question", ask["headline"], body)


def render_asks_document(slice_dir: Path, slug: str, title: str,
                         step: str | None, summary: str | None,
                         context: list[str], entries: list[dict]) -> Path:
    """A loop's asks — `{kind, headline, body, options?, recommend?,
    proposal?, check?}` each — as a new document in the slice's `asks/`,
    rendered through asks.py for the stage's session to register: its path.
    AskError or OSError when it cannot be written; a store left without its
    document is removed. Both loops' exit-4 documents come through here."""
    path = asks.create(slice_dir, slug, title, step=step, summary=summary,
                       context=context)
    try:
        with asks.editing(path) as store:
            for ask in entries:
                _append_ask(store, ask)
        return asks.render_file(path)
    except BaseException:
        with contextlib.suppress(OSError):
            path.unlink()
        raise


def render_question_document(slice_dir: Path, bail: Bailout,
                             step: str | None, fixes: bool = False) -> Path:
    """The document an operator question puts (`question_asks`), rendered
    into the slice's `asks/` before the run exits 4, for the run-slice
    session to register: its path. `fixes` where the fixes pass puts it."""
    slug, what, after = (FIXES_DOCS if fixes else {}).get(
        bail.reason) or QUESTION_DOCS.get(bail.reason, _QUESTION_DEFAULT)
    num = Path(slice_dir).name.split("_")[0]
    where = (f" in P{bail.phase}" if bail.phase else "")
    entries = question_asks(bail)
    why = _REASON_WORDS.get(bail.reason, f"`{bail.reason}`")
    whose = "fixes pass" if fixes else "run"
    return render_asks_document(
        slice_dir, slug, f"Slice {num}: {what}", step,
        f"Slice {num}'s {whose} waits on {len(entries)} asks before it can go "
        "on",
        [f"The {whose} of slice {num} stopped{where} on {why}. {after}"],
        entries)


_REASON_WORDS = {
    "operator_question": "a writer's question only you can answer",
    "run_action": "an action that has to be done outside the run",
    "review_question": "review findings only you can rule on",
    "red_question": "a red neither the test-fixer nor a phase settled",
    "delivery_hold": "the project's own check before a push",
    "delivery_red": "a red build of what it pushed",
    "rollout_failed": "a failed rollout of what it pushed",
    "owed_hold": "close-out entries owed before anything goes out",
    "another_run": "commits of another run that its push would take along",
    "push_ask": "a push that you were not asked about",
    "prerun_action": "actions owed before it starts",
    "generation_exhausted": "follow-up work appended past its cap",
    "plan_doc": "a plan problem only you can fix",
    "missing_tools": "tool containers this environment does not run",
    "missing_services": "services this environment does not run",
    "service_oom_killed": "a container killed for memory while a gate ran",
}
