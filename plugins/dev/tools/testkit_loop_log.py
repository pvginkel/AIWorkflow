"""A log that another session replaces under the loop that writes it. Stdlib only.
"""

import os

THEIRS = "the file git put there\n"


def replaced(path, text=THEIRS):
    """Another file at `path`, as a `git stash` or a pull over the tracked log leaves one.
    Returns the one that was there, open to be read."""
    was = open(path)
    beside = path.with_name(path.name + ".theirs")
    beside.write_text(text)
    os.replace(beside, path)
    return was
