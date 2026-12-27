"""Tests for labeller_index — the index of the run records and its blob: what is read again, what
is kept, and what a caller is handed back.

Every data folder is a temp dir built from small invented records. Nothing reads or writes the
real home.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_labeller_index.py` or via pytest.
"""

import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import labeller_index  # noqa: E402
from testkit_labeller import SLICE_JSON, SPEC, K, slice_dir, write  # noqa: E402
from testkit_labeller_records import data_folder, load, stamp_of  # noqa: E402


def test_a_missing_data_folder_is_empty_records():
    with tempfile.TemporaryDirectory() as tmp:
        records, blob = load(Path(tmp) / "absent")
        assert records.slices == {} and records.groups() == []
        assert isinstance(blob, str)


def test_the_blob_reads_nothing_again_when_nothing_changed():
    with data_folder() as data:
        _, blob = load(data)
        records, again = load(data, blob)
        assert again is blob
        assert records.unit_rows([K])[0]["title"] == "001 — The one"


def test_a_minor_or_a_patch_reads_the_blob_and_a_major_rebuilds_it():
    lv = labeller_index.labeller_version
    written = lv.VERSION
    x, y, z = (int(n) for n in written.split("."))
    patch, minor, major = f"{x}.{y}.{z + 1}", f"{x}.{y + 1}.0", f"{x + 1}.0.0"
    with data_folder() as data:
        _, blob = load(data)
        try:
            for now in (patch, minor):
                lv.VERSION = now
                assert labeller_index._decode_blob(blob, data)[0], now
                records, again = load(data, blob)
                assert again is blob, now
                assert records.unit_rows([K])[0]["title"] == "001 — The one"
            lv.VERSION = major
            assert labeller_index._decode_blob(blob, data) == ({}, {}, {})
            records, again = load(data, blob)
            assert again != blob and again.startswith(f"{labeller_index.INDEX_FORMAT}:{x + 1}:")
            assert records.unit_rows([K])[0]["title"] == "001 — The one"
        finally:
            lv.VERSION = written
    assert not hasattr(labeller_index, "plugin_version")


def test_a_changed_file_is_read_again_and_the_rest_kept():
    with data_folder() as data:
        _, blob = load(data)
        facts = dict(SLICE_JSON, title="001 — Renamed")
        path = slice_dir(data) / "slice.json"
        write(path, facts)
        os.utime(path, ns=(1, 1))
        records, again = load(data, blob)
        assert again != blob
        assert records.unit_rows([K])[0]["title"] == "001 — Renamed"


def test_a_stale_foreign_or_broken_blob_is_rebuilt():
    with data_folder() as data:
        fresh, blob = load(data)
        want = fresh.stage_rows(f"{K}|run")
        prefix = blob.split(":", 2)
        for bad in ("garbage", f"{prefix[0]}:0.0.0:{prefix[2]}", f"{prefix[0]}:{prefix[1]}:!!",
                    None, 42):
            records, again = load(data, bad)
            assert records.stage_rows(f"{K}|run") == want
            assert again == blob
        with tempfile.TemporaryDirectory() as other:
            shutil.copytree(data, Path(other) / "data")
            records, again = load(Path(other) / "data", blob)
            assert again != blob and records.stage_rows(f"{K}|run") == want


def test_a_changed_file_keeps_the_slices_other_files_from_its_chunk():
    with data_folder() as data:
        fresh, blob = load(data)
        want = fresh.stage_rows(f"{K}|run")
        path = slice_dir(data) / "slice.json"
        write(path, dict(SLICE_JSON, title="001 — Renamed"))
        os.utime(path, ns=(1, 1))
        read, reduce = [], labeller_index._reduce
        labeller_index._reduce = lambda rel, p: read.append(rel) or reduce(rel, p)
        try:
            records, again = load(data, blob)
        finally:
            labeller_index._reduce = reduce
        assert read == [f"runs/{K}/slice.json"]
        assert records.unit_rows([K])[0]["title"] == "001 — Renamed"
        assert records.stage_rows(f"{K}|run") == [
            dict(r, title="001 — Renamed") if r["key"] == K else r for r in want]


def test_a_broken_chunk_reads_the_slice_again_and_stamps_alike():
    with data_folder() as data:
        fresh, blob = load(data)
        want = fresh.stage_rows(f"{K}|run")
        stamp = stamp_of(fresh, "orch-run")
        head, *chunks = blob.split(".")
        broken = ".".join([head, *("!!" for _ in chunks)])
        records, _ = load(data, broken)
        assert stamp_of(records, "orch-run") == stamp
        assert records.stage_rows(f"{K}|run") == want


def test_stamps_read_no_chunk():
    with data_folder() as data:
        _, blob = load(data)
        records, _ = load(data, blob)
        opened, decode = [], labeller_index._decode_chunk
        labeller_index._decode_chunk = lambda c: opened.append(c) or decode(c)
        try:
            for sid in ("cw-1", "cw-5", "orch-run", "orch-plan", "nobody"):
                stamp_of(records, sid)
        finally:
            labeller_index._decode_chunk = decode
        assert opened == []


def test_a_blob_past_the_cap_is_not_handed_back():
    with data_folder() as data:
        cap = labeller_index.MAX_BLOB
        labeller_index.MAX_BLOB = 100
        try:
            records, blob = load(data)
        finally:
            labeller_index.MAX_BLOB = cap
        assert blob is None and records.slices


def test_a_half_written_file_counts_as_absent():
    with data_folder() as data:
        write(slice_dir(data, "002_two") / "state.json", "{not json")
        records, _ = load(data)
        assert records.unit_rows([f"{SPEC}/002_two"]) == []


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
