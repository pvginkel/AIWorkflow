---
name: arch-design
description: Design a well thought out architecture with options and trade-offs, grounded in the project's code base. Proactively suggest to the user to use this skill when creating complex slices that involve cross-cutting decisions or new patterns.
argument-hint: <architectural-question>
---

# Architecture Design

Produce a design document for one architectural question: grounded in the project's code, meeting
the user's requirements, with options only where the requirements leave room. Argument: a short
description of the question (e.g., "how should session decomposition work across the API service
and the worker"). You do the design in this session: it framed the question and gathered the
requirements, and a session handed the design would read all of that again.

`<spec-repo>` below is the path in your `.aiworkflowrc`'s `spec_repo`.

## When to use

Use this skill when a slice or feature involves:

- Cross-subproject coordination (two or more of the target repo's components must agree on an approach).
- New patterns not covered by existing conventions (a new event type, a new delivery pattern, a new storage strategy).
- Structural changes that affect multiple modules or services.
- Decisions where there are genuine trade-offs the user should weigh before committing.

Not for:

- Slices that follow established patterns — `/dev:plan-slice` plans those without a design.
- Implementation-level decisions within a single subproject (callback threading, DI wiring).
- Questions already answered by an app's `docs/` or the project's decision index.

## What it delivers

A design document the user has approved, at `<spec-repo>/slices/<SLICE_DIR>/design_<area>.md`
unless they name another path, in [the shape below](#the-document). It answers one specific
question — a clear subject (which code, module or concern), a clear scope (which decisions) —
never "design this slice". Two orderings matter, and nothing else about how you get there:

- **Requirements before design.** The requirements are what the design must deliver, in the
  user's words: taken verbatim where they are already stated (the slice's `slice.md`), asked for
  where they are not. A question too vague to know where to look is narrowed with the user
  before any research: one round of clarification is cheaper than researching the wrong thing.
- **Approval before a plan cites it.** Present the document to the user — the decisions and
  the options you recommend, the risks, what is still open — and wait for their approval before
  the slice's plan references it or implementation starts.

Once approved, the design reaches the slice through `/dev:plan-slice`: the decisions it settles
go into `plan.md`'s requirements/rulings section in the operator's words, and the document itself
is referenced from the phase that needs it — as a plan attachment where the executor could not
derive it — so the plan-writer and the phase writers read it.

## Bounds

1. **Requirements are design targets, not options.** Meet them. When one carries risk or cost,
   say so under Risks — severity and a mitigation — and still design for it. Never recommend
   against a stated requirement; never substitute or quietly downgrade one for a safer
   alternative.
2. **Precedent is not novel risk.** Where the codebase already handles the same concern one way,
   that is evidence the approach is accepted: note the precedent and move on.
3. **Every decision, constraint and risk rests on the code**: the subject, its callers, its
   dependencies, its tests, and how similar concerns are solved elsewhere, alongside the
   project's recorded decisions (its decision index, with rationale in the project `docs/`) and
   the per-app design under each app's `docs/`. Delegate a piece of work to a sub-agent when it
   is separable — an independent read or search, a component with a clean interface — big enough
   to repay a fresh session's reading, and able to hand back a compact result. Do the rest
   yourself. A sub-agent hands back conclusions with their evidence cited by path and quoted
   line, never file dumps.
4. **Three categories, and only the third gets options.** Requirements are fixed — verify they
   are feasible and note the risks. Codebase constraints — fixed by convention, an architecture
   decision or an established pattern — cite why. Genuine design choices are where the
   requirements leave room: independent of each other (or say which depends on which),
   consequential for callers, tests or extensibility, and non-obvious — a choice with one
   reasonable option is a constraint.
5. **Options are concrete and few.** Two or three per decision, each described so someone could
   implement it, its impact by file, test and caller; the recommendation, which alternatives are
   live and what each costs are written under `/dev:writing`.
6. **Responsibilities and boundaries, not implementation.** No code, no class names, no
   pseudo-code. No final decisions — the operator decides. No plan phases or acceptance criteria
   — `/dev:plan-slice` owns those. Stay inside the question.

## The document

```markdown
# Design: <descriptive title>

## Question

<The specific question being answered.>

## Current state

<What the code looks like today. Key facts from research: file sizes, method counts,
dependency graph, caller counts, test structure. Only include facts that are relevant
to the decisions below.>

## Requirements (from user)

<The user's stated requirements, listed verbatim. These are the design targets.
For each, note whether the codebase has an existing precedent and whether it is
feasible as stated. No alternatives to requirements.>

## Constraints (from codebase)

<Things that are fixed by convention, architecture decisions, or established patterns.
Each constraint should cite why it's fixed.>

## Risks

<Risks that follow from the requirements. For each: what could go wrong, severity,
and a concrete mitigation. Flag risks honestly but do not use them to argue against
requirements. If the codebase already accepts the same risk for a similar feature,
note that precedent.>

## Decisions

### 1. <Decision title>

<Brief description of what needs to be decided.>

**Option A: <name>**
<Description. Trade-offs. Impact.>

**Option B: <name>**
<Description. Trade-offs. Impact.>

**Recommendation:** <which option and why>

### 2. <Decision title>
...

## Impact summary

<Overall picture: how many files change, which test files are affected,
what the caller migration looks like. This helps the user gauge the size of the work.>
```
