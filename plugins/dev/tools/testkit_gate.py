"""What a gate's command prints in the suites, and a repo's components with the paths they
name. Stdlib only.
"""

from pathlib import Path

from testkit_driver import PROJECT


def dockerimages_components(cwd):
    cwd = Path(cwd)
    return {"backup-server": cwd / "backup-server" / "src",
            "architecture": cwd, "git-sync": cwd / "git-sync",
            "webhook-relay": cwd / "webhook-relay" / "src"}


ARCH_YAML = "git-sync/architecture.yaml"

# kc's full output past the cap, in bytes the tests can write by hand: a
# 16-byte head, a 32-byte tail (AIWF-131).
SMALL_CAP = {"FULL_OUTPUT_HEAD": 16, "FULL_OUTPUT_TAIL": 32}

FULL_TAIL = "tail-line-abcde\n== 12 passed ==\n"   # 32 bytes

APP_TEST = f"kc project test --project {PROJECT}"

GOLDEN_EXIT = ("Exit: /wt/RecipeImportServerSpecs/golden holds no kept card.",
               "! _pytest.outcomes.Exit: /wt/golden holds no kept card. !")
COVERAGE_BAR = ("FAIL Required test coverage of 80% not reached. Total "
                "coverage: 79.12%", "==== 88 passed in 83.74s ====")
