#!/usr/bin/env python3
"""What a step of Delivery comes to where a run's round and the fixes pass's part (`Road`), and what
a red that was sent its way came to.

One of the modules of Delivery (delivery.py), each of which takes the `RunLoop` it works for as
`loop`. Stdlib only.
"""

from collections.abc import Callable
from typing import NamedTuple


class Road(NamedTuple):
    """What a step of a round comes to where a run and the fixes pass part
    (fixes_delivery.py). A run has phases for a red to go to, and a session
    that looks at the stage behind the push; the pass has neither. `RUN` is the
    run's."""
    gate_red: Callable      # a red of the gate, sent its way (`_gate_red`)
    build_red: Callable     # a build's reds: whether phases were appended
    hold: Callable          # the stop on a check of the project's (`_hold`)
    ask_build: Callable     # the stop on a red build (`_ask_build`)


# What a red came to, of the gate's or of a build: the test-fixer committed a
# fix, or a red phase was appended.
FIXED, PHASES = "fixed", "phases"
