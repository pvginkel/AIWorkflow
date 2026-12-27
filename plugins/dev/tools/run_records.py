#!/usr/bin/env python3
"""A slice's run records, kept in the installed plugin's data folder, which every
environment shares: where they are (`run_records_dir`), the writes, which never hold up a
run (`RunRecords`), and the facts of the slice and the rules of the project they hold.

`runner-state.md` § The run records has what is in them. Stdlib only.
"""

import contextlib
import json
import os
import re
import tempfile
from pathlib import Path

import loop_basics
import plugin_install
from loop_basics import _read_json, _write_json_atomic
from loop_git import _git_in, spec_root_for
from plugin_install import plugin_version


def repo_name(root: Path) -> str:
    """A repository's name in the run records: the last component of its
    `origin` remote's URL less `.git` (`git@github.com:o/PilotAppSpecs.git`
    → `PilotAppSpecs`), else the root's directory name."""
    try:
        url = _git_in(Path(root), "remote", "get-url", "origin")
    except ValueError:
        url = ""
    name = re.split(r"[/:]", url.rstrip("/"))[-1].removesuffix(".git")
    return name or Path(root).name


def spec_repo_name(spec_root: Path) -> str:
    """A spec repo's name in the run records (`repo_name`)."""
    return repo_name(spec_root)


def run_records_dir(slice_dir: Path,
                    data_dir: Path | None = None) -> Path | None:
    """Where a slice's run records are kept: `<data>/runs/<spec-repo>/
    <slice-folder>/` — the plugin's data folder (`plugin_data_dir`, unless
    `data_dir` is given), the spec repo's name (`spec_repo_name`) and the
    slice folder's own (`NNN_slug`, the same as it moves from `backlog/` to
    `active/` to `completed/`). The home is shared by every environment, so
    every slice of every project keeps its records under the one folder. The
    spec root is the parent of the `slices/` tree the slice sits in, else
    the slice folder's git toplevel. None when the data folder or the spec
    root cannot be told; never raises. Needs no running loop: a seed script
    gets the folder a run would."""
    try:
        data = data_dir or plugin_install.plugin_data_dir()
        if data is None:
            return None
        slice_dir = Path(slice_dir).resolve()
        root = spec_root_for(slice_dir)
        if root is None:
            try:
                root = Path(_git_in(slice_dir, "rev-parse", "--show-toplevel"))
            except ValueError:
                return None
        return Path(data) / "runs" / spec_repo_name(root) / slice_dir.name
    except Exception:
        return None


def add_numbered_json(directory: Path, stem: str, data: dict) -> Path:
    """`data` as `<directory>/<stem>_<n>.json`, `n` the next number after the
    highest there (1 for the first), and the path it went to. Written whole
    to a temp file, then linked into place, which never replaces a file: two
    writers racing for a number each get one of their own. Where the
    filesystem has no hard links, renamed in where the name is free."""
    taken = re.compile(rf"^{re.escape(stem)}_(\d+)\.json$")
    numbers = [int(m.group(1)) for p in directory.iterdir()
               if (m := taken.match(p.name))]
    n = max(numbers, default=0) + 1
    fd, tmp = tempfile.mkstemp(dir=str(directory), prefix=f".{stem}.",
                               suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
        while True:
            path = directory / f"{stem}_{n}.json"
            try:
                os.link(tmp, path)
                return path
            except FileExistsError:
                n += 1
            except OSError:
                if path.exists():
                    n += 1
                    continue
                os.replace(tmp, path)
                return path
    finally:
        with contextlib.suppress(OSError):
            os.unlink(tmp)


class RunRecords:
    """A slice's run records, in the folder `run_records_dir` names: what a
    loop keeps of the run as it goes, for a reader of every slice of the
    home's at once. Bookkeeping never holds up a run:
    no folder is no records at all, and a write that fails is reported once
    through `report` — one line for the whole run, not one per write — and
    the next write tried as if nothing had happened."""

    def __init__(self, folder: Path | None, report, _once: dict | None = None):
        self.folder = folder
        self._report = report
        # whether a write has failed, shared with the records `beside` opens
        self._once = _once if _once is not None else {"failed": False}

    def beside(self, folder: Path | None) -> "RunRecords":
        """Records in another folder of the data folder — a project's,
        beside the slice's — whose failure is the one line this one's
        is: a run reports one failed write, whichever folder it was in."""
        return RunRecords(folder, self._report, self._once)

    def _failure(self, what: str, e: Exception) -> None:
        if self._once["failed"]:
            return
        self._once["failed"] = True
        with contextlib.suppress(Exception):
            self._report(f"{what} not written to the run records in "
                         f"{self.folder} ({type(e).__name__}: {e})")

    def write(self, name: str, data: dict) -> None:
        """`data` whole as `<folder>/<name>`, over what is there."""
        if self.folder is None:
            return
        try:
            path = self.folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            _write_json_atomic(path, data)
        except Exception as e:
            self._failure(name, e)

    def merge(self, name: str, facts: dict, if_absent: dict | None = None) -> None:
        """`facts` over what `<folder>/<name>` holds, every key another
        writer put there kept, and `if_absent`'s keys only where the file
        has none: read, merged, then written whole as `write` writes."""
        if self.folder is None:
            return
        try:
            old = _read_json(self.folder / name)
            data = dict(old) if isinstance(old, dict) else {}
            data.update({k: v for k, v in (if_absent or {}).items() if k not in data})
            data.update(facts)
            path = self.folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            _write_json_atomic(path, data)
        except Exception as e:
            self._failure(name, e)

    def add(self, subdir: str, stem: str, data: dict) -> Path | None:
        """`data` as `<folder>/<subdir>/<stem>_<n>.json`, the next number
        (`add_numbered_json`): never over an earlier record."""
        if self.folder is None:
            return None
        try:
            directory = self.folder / subdir
            directory.mkdir(parents=True, exist_ok=True)
            return add_numbered_json(directory, stem, data)
        except Exception as e:
            self._failure(f"{subdir}/{stem}_<n>.json", e)
            return None


# A slice's facts in its run records (`runner-state.md` § The run records):
# the file, the front-matter key its card is read from, and the slice.md
# heading its title is.
SLICE_FACTS = "slice.json"
CARD_KEY = "issue"
TITLE_RE = re.compile(r"^# +(.+?)\s*$")


def front_matter(text: str) -> dict[str, str]:
    """The `key: value` lines of a Markdown file's front matter, the block
    between a first line `---` and the next; none where it opens otherwise
    or the block never closes. A key given twice keeps its first value."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    found: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return found
        key, sep, value = line.partition(":")
        if sep and key.strip() and key.strip() not in found:
            found[key.strip()] = value.strip()
    return {}


def slice_card_and_title(slice_dir: Path) -> dict:
    """What `slice.md` says of the slice: its `card`, the front matter's
    `issue:` line as given and unchecked, None where it has none; and its
    `title`, the text of its first `# ` heading below the front matter,
    where it has one. Nothing where there is no slice.md to read."""
    try:
        text = (Path(slice_dir) / "slice.md").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return {}
    facts: dict = {"card": front_matter(text).get(CARD_KEY) or None}
    lines = text.splitlines()
    start = 0
    if lines and lines[0].strip() == "---":
        start = next((n + 1 for n, line in enumerate(lines[1:], 1)
                      if line.strip() == "---"), 0)
    for line in lines[start:]:
        m = TITLE_RE.match(line)
        if m:
            facts["title"] = m.group(1)
            break
    return facts


def stamped(facts: dict) -> dict:
    """`facts` with the time and the plugin of the write that makes them."""
    return {**facts, "updated_at": loop_basics._now_iso(), "plugin_version": plugin_version()}


def keep_slice_facts(records: "RunRecords", slice_dir: Path, facts: dict,
                     if_absent: dict | None = None) -> None:
    """`facts` into the slice's slice.json in its run records, over the keys
    another writer put there, which stay (`RunRecords.merge`)."""
    records.merge(SLICE_FACTS, stamped({"slice": Path(slice_dir).name, **facts}),
                  if_absent=if_absent)


def keep_project_rules(records: "RunRecords", cfg,
                       data_dir: Path | None = None) -> Path | None:
    """The project's file-class rules (`cfg.file_classes`) whole at
    `<data>/projects/<repo>.json`, `[]` where it states none, so a removed
    rule reaches the labeller; `<repo>` the project repository's name
    (`repo_name`). Written through records `beside` the slice's `records`,
    so a failure is their one line. Its path, or None where the data folder
    cannot be told."""
    data = data_dir or plugin_install.plugin_data_dir()
    if data is None:
        return None
    name = repo_name(cfg.root)
    folder = Path(data) / "projects"
    records.beside(folder).write(
        f"{name}.json", stamped({"repo": name,
                                 "file_classes": [dict(r) for r in cfg.file_classes]}))
    return folder / f"{name}.json"
