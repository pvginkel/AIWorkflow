#!/usr/bin/env python3
"""The run loop's bail, what the wrap-up and the fixes pass are left out or
stopped by, and Pilot's halt, which both loops raise.

A leaf, so that a step in a module of its own raises the class the driver
catches. run_loop.py runs as `__main__`, and its suite loads it by path, so
a module that imports it loads a second copy; a class defined there would be
another one in each copy, and one copy's `except Bailout` would miss the
other's. run_loop.py re-exports them. The plan loop's bail is a class of its
own (plan_loop.py). Stdlib only, and it imports nothing of the plugin's.
"""


class Bailout(Exception):
    """A terminal stop. `question=True` marks an operator question (exit 4);
    everything else is an error (exit 3). A question's `asks` are the asks
    its document puts (`question_asks`), each `{kind, headline, body}` with
    the block's fields; without them the reason's own are put."""

    def __init__(self, reason: str, phase: str | None = None,
                 details: str = "", question: bool = False,
                 asks: list[dict] | None = None,
                 attach: list[str] | None = None,
                 about: dict | None = None):
        super().__init__(reason)
        self.reason = reason
        self.phase = phase
        self.details = details
        self.question = question
        self.asks = asks
        # files the question's document carries, slice-relative
        # (`question_renders`)
        self.attach = list(attach or [])
        # what the question is about, kept with the stop's own record for the
        # driver that reads the answer (`check_table.about`)
        self.about = about


class FixesLeftOut(Exception):
    """A soft failure of the fixes pass (`RunLoop._fixes_pass`): no stop, the
    reason why what it has not pushed does not go out — every entry whose fix
    that is, and that the wrap-up did not take back itself, is carded with
    it."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class Halted(BaseException):
    """Pilot's halt file, seen at a safe point (`halt_requested`). A
    BaseException, as KeyboardInterrupt is: it passes every `except
    Exception` on its way out — the wrap-up's leave-out among them — along
    the path an interrupt takes, and the loop's top level turns it into
    EXIT_HALTED with its state current. `where` says where the loop stood."""

    def __init__(self, where: str):
        super().__init__(where)
        self.where = where


class WrapUpLeftOut(Exception):
    """A soft failure of the wrap-up (`RunLoop._wrap_up`): never a stop, the
    reason it was left out of the landing."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class FixesSetupFailed(Exception):
    """A repo the fixes pass works in is gone (`RunLoop._fixes_repos_there`)
    or cannot be set up (`_fixes_setup`): a stop, never a soft failure —
    `_fixes_pass` lets it through, and `_fixes` bails `fixes_setup` with
    nothing carded and every `fix now` mark left on. `details` holds a line per
    repo."""

    def __init__(self, details: str):
        super().__init__(details)
        self.details = details
