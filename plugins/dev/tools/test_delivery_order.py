"""Tests for delivery_order.py: what plan.md's `## Push order` is read as, what in it is an
error, and what a dry run holds it against.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_delivery_order.py` or via pytest.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import delivery_order  # noqa: E402
from loop_errors import Bailout  # noqa: E402
from testkit_delivery import conf, door, quiet  # noqa: E402


def test_the_plans_order_is_the_pushes_order():
    with door(plan="## Push order\n\n- ../Deploy — its key is pinned\n- app") \
            as d:
        assert d.deliver() is False
        assert [Path(row["repo"]).name for row in d.rows] == ["Deploy", "App"]
    # one it leaves out goes after those it names
    with door(plan="## Push order\n\n- ../Deploy") as d:
        assert d.deliver() is False
        assert [Path(row["repo"]).name for row in d.rows] == ["Deploy", "App"]


def test_the_order_is_read_from_its_section_alone():
    text = ("# Plan\n\n## Push order\n\n<!-- - ../Not — a comment -->\n"
            "Prose is fine.\n- `../Deploy` — the key first\n* **app**\n"
            "- by hand — the first deploy\n\n## Not in scope\n\n- ../Other\n")
    assert delivery_order.parse_order(text) == (["../Deploy", "app"],
                                                "the first deploy", [])
    assert delivery_order.parse_order("# Plan\n\n- ../Deploy\n") == ([], None, [])


def test_a_bullet_that_is_no_row_of_the_order_is_an_error():
    text = ("## Push order\n\n- ../Deploy goes first\n- by hand\n- app\n"
            "- app — again\n- by hand — one\n- by hand — two\n")
    targets, by_hand, errors = delivery_order.parse_order(text)
    assert (targets, by_hand) == (["app"], "one")
    assert [e.split(":")[0] for e in errors] == [
        "line 3", "line 4", "line 6", "line 8"]


def test_an_item_of_another_kind_of_list_is_an_error():
    text = ("## Push order\n\n1. ../Deploy\n2) app — last\n+ app\n"
            "  10. by hand — the first deploy\n- root\n")
    targets, by_hand, errors = delivery_order.parse_order(text)
    assert (targets, by_hand) == (["root"], None)
    assert [e.split(":")[0] for e in errors] == [
        "line 3", "line 4", "line 5", "line 6"]
    assert "`1. ../Deploy` is no row" in errors[0]
    assert all("`- <target>`" in e for e in errors)
    # nor does a section of prose alone say it
    targets, _, [error] = delivery_order.parse_order(
        "## Push order\n\n<!-- one row a repo -->\n../Deploy, then app\n")
    assert not targets and error.startswith("line 4: the push order names no")
    assert delivery_order.parse_order("## Push order\n\n") == ([], None, [])


def test_a_number_that_opens_a_line_of_prose_is_no_item():
    text = ("## Push order\n\nThe chart was split in\n2026. It goes first, as "
            "in slice\n094. Its build takes\n1.5 hours, or\n2 with a roll.\n"
            "- ../Deploy\n")
    assert delivery_order.parse_order(text) == (["../Deploy"], None, [])


def test_the_headings_tail_and_a_comment_behind_a_row_change_nothing():
    """The order was by path then, with no word of it (review of the driver's
    next fixes)."""
    for head in ("## Push order:", "## Push order (chart first)",
                 "## **Push order**", "## push order — the chart first"):
        assert delivery_order.parse_order(
            f"{head}\n\n- ../Deploy <!-- its key -->\n- app \n") == (
            ["../Deploy", "app"], None, []), head
    # rows in a comment are none, wherever it begins
    assert delivery_order.parse_order(
        "## Push order\n\nThe chart first. <!-- it was:\n- app\n"
        "- ../Deploy\n-->\n- ../Deploy\n- app\n") == (
        ["../Deploy", "app"], None, [])


def test_a_delivery_by_hand_that_no_row_says_is_an_error():
    rows = "- ../Deploy\n- app\n"
    for text, line in (
            ("## Push order\n\nBy hand — the first deploy, in this order:\n\n"
             + rows, 3),
            (f"## Push order\n\n{rows}\nDelivered by hand.\n", 6),
            (f"## Push order: by hand\n\n{rows}", 1),
            ("## Push order\n\n- ../Deploy — by hand, the first deploy\n", 3)):
        _, by_hand, [error] = delivery_order.parse_order(text)
        assert by_hand is None and error.startswith(f"line {line}: "), error
        assert "`- by hand — <why>`" in error
    # said in a row of its own, or of something else under its row
    for text in ("By hand, since\n\n- by hand — the first deploy\n",
                 "- ../Deploy — its key is put there\n  by hand first\n- app\n"):
        assert not delivery_order.parse_order(f"## Push order\n\n{text}")[2]


def test_a_list_under_a_row_or_an_open_comment_is_an_error():
    """`app` went first, which was to wait for what stands under it."""
    targets, _, [error] = delivery_order.parse_order(
        "## Push order\n\n- app — once these are out:\n  - ../Deploy\n")
    assert targets == ["app"] and error.startswith("line 4: `- ../Deploy` is a "
                                                   "row under another row")
    # indented alike they are one list, and so are two with prose between
    for text in ("  - ../Deploy\n   - app\n", "- ../Deploy\n\nThen\n\n  - app\n"):
        assert delivery_order.parse_order(f"## Push order\n\n{text}") == (
            ["../Deploy", "app"], None, [])
    for end in ("", "\n## Phases\n\n<!-- one each -->\n"):
        targets, _, [error] = delivery_order.parse_order(
            f"## Push order\n\n<!-- the order\n- ../Deploy\n- app\n{end}")
        assert not targets and error.startswith("line 3: a comment")


def test_an_order_the_run_cannot_follow_is_a_plan_problem():
    with door() as d:
        for order, config, said in (
                ("- ../Nowhere", None, "is not an existing directory"),
                ("- app\n- root", None, "`root` is neither"),
                ("- app\n- /{app}", None, "is in it already"),
                ("- ../specs", None, "the driver pushes the spec repo"),
                ("- by hand — x", conf(test=False, table=False),
                 "has `test_phase` off")):
            (d.app / ".aiworkflowrc").write_text(config or conf())
            d.r._cfg = None
            text = "## Push order\n\n" + order.replace(
                "/{app}", str(d.app)) + "\n"
            errors = delivery_order.read_order(d.r, text).errors
            assert len(errors) == 1 and said in errors[0], (order, errors)
        # and the run stops on it, as on any other
        plan = d.slice_dir / "plan.md"
        plan.write_text(plan.read_text() + "\n## Push order\n\n- ../Nowhere\n")
        try:
            quiet(d.r._load_plan)
        except Bailout as bail:
            assert bail.reason == "plan_doc" and "../Nowhere" in bail.details
        else:
            raise AssertionError("an order nobody can follow was let through")


def test_a_dry_run_holds_the_order_against_the_repos_the_phases_target():
    with door() as d:
        def problems(text, *roots):
            return delivery_order.order_problems(
                d.r, "## Push order\n\n" + text, list(roots))
        assert problems("- ../Deploy\n- app\n", d.app, d.deploy) == []
        # the primary is always the run's: the docs are written there
        assert problems("- ../Deploy\n- app\n", d.deploy) == []
        [left_out] = problems("- app\n", d.app, d.deploy)
        assert "leaves out" in left_out and str(d.deploy) in left_out
        [not_there] = problems("- ../Deploy\n- app\n", d.app)
        assert "no phase targets it" in not_there
        # held is not owed a place, and by hand alone gives no order
        assert problems("- app\n\n## Push holds\n\n- ../Deploy — his\n",
                        d.app, d.deploy) == []
        assert problems("- by hand — the first deploy\n",
                        d.app, d.deploy) == []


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
