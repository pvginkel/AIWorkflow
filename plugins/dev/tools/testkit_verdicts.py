"""What a run's sessions hand back in the suites: a review's findings, a writer's handover,
a failed criterion, and a ledger of the commits made in other clones. Stdlib only.
"""

SHA_A = "96ab9a82da98465b6f89cee67412a30e0349f7b9"
SHA_B = "4e533de1d8e74481acc40f8b0f9a0f5c71cbcbf2"
SHA_B2 = "2583334f61ee250bc55324a44ff0a671f0ee3afc"
SHA_C = "b353012c2b5f597d8f711cacf7d4c3d27f9b3de9"


def ledger(*rows):
    """A ledger in slice 036's shape: prose, then a table row per file —
    (repo, clone, sha)."""
    lines = ["# Migration ledger", "",
             "The push list for the repos the run does not track "
             "([consumer files](attachments/consumer-files.md)).", "",
             "| Repo | Job | Clone | Branch | File | Commit |",
             "| --- | --- | --- | --- | --- | --- |"]
    lines += [f"| {repo} | Jobs/{repo} | `{clone}` | `main` | `Jenkinsfile` "
              f"| `{sha}` |" for repo, clone, sha in rows]
    return "\n".join(lines) + "\n"


def bump_row(clone, sha, parent):
    """A ledger row in slice 055's shape: the bump's sha, then its parent."""
    return (f"| B | Jobs/B | `{clone}` | `main` | `Jenkinsfile` | `{sha}` "
            f"| `{parent}` |\n")


HANDOVER = {"changed": [{"behaviour": "the list sorts by name",
                         "plan_line": "P1: sort the list by name"}],
            "breaks": [{"test": "test_list_order",
                        "behaviour": "the list sorts by name"}]}

# The review's funding rule is the driver's own (`review_call`): round 1's
# blocking findings fund fix phases; from round 2 on only a finding tagged
# blocking on an anchor does, whatever its severity, for itself alone; at the last round,
# and on any `critical`, the run asks the operator.
BLOCKER = {"id": "F1", "severity": "Blocker", "impact": "blocking",
           "category": "functional", "anchor": "repro-trace",
           "summary": "the empty input corrupts the row"}
MAJOR = {"id": "F2", "severity": "Major", "impact": "blocking",
         "category": "functional", "anchor": "contradiction",
         "summary": "the limit contradicts R3"}
# A Major the reviewer tagged advisory: below the bar at every round.
ADVISORY = dict(MAJOR, impact="advisory")
MINOR = {"id": "F3", "severity": "Minor", "impact": "advisory",
         "category": "comment-prose", "anchor": "none",
         "summary": "stale comment"}

# AIWF-315: a Major the reviewer tagged advisory although it anchored it on a
# test it saw fail, or on a criterion the diff leaves uncovered, counts as
# tagged blocking (`raised_finding`).
RAISED = {"id": "F1", "severity": "Major", "impact": "advisory",
          "category": "functional", "anchor": "failing-test",
          "summary": "the reopened chat lacks its list"}
RAISED_SAID = (
    " The driver counts F1 as tagged blocking, though the review tags it "
    "advisory: a Major or a Blocker on the anchor `failing-test` or "
    "`coverage-gap` counts as tagged blocking, whatever its tag, unless its "
    "category is `comment-prose`.")

# The reviewer's machine-readable findings (id/severity/impact/category/
# anchor) and the fix phase's refuted-verdict path.
REVIEW_FINDINGS = [
    {"id": "F1", "severity": "Major", "impact": "blocking",
     "category": "functional", "anchor": "repro-trace",
     "summary": "wrong branch on empty input"},
    {"id": "F2", "severity": "Minor", "impact": "advisory",
     "category": "comment-prose", "anchor": "none",
     "summary": "stale comment"},
]

# A clean pass over a criterion ruled `fail` is a contradiction
# (`_settle_failed`, AIWF-315): one nudge to the round's session, then the
# findings route, the stop its corrected answer asks for, or `unverified`.
FAILED = {"verdict": "fail", "rationale": "A first message sent again is\n"
                                          "not counted.",
          "evidence": ["what_changed.py: `Turn.seq >= printed[0].turn`"]}
