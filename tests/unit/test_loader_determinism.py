import csv
import gzip
import hashlib
from pathlib import Path

import pytest

from data.dataset import DatasetDigestMismatchError, DatasetRow, sample_rows, verify_digest


def write_fixture(path: Path, rows: list[dict[str, str]]) -> str:
    with gzip.open(path, "wt", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fixture_rows(count=12):
    return [
        DatasetRow(
            source_index=index,
            identity=f"fixture-{index:05d}",
            arm="mens" if index % 2 else "control",
            recency=1,
            history_segment="1",
            history=100.0,
            zip_code="Urban",
            newbie=0,
            channel="Web",
            segment="Mens E-Mail" if index % 2 else "No E-Mail",
            visit=1,
            conversion=0,
            spend=0.0,
        )
        for index in range(count)
    ]


def test_same_seed_produces_byte_identical_identity_lists():
    rows = fixture_rows()
    first = sample_rows(rows, sample_size=8, seed=123)
    second = sample_rows(rows, sample_size=8, seed=123)
    assert [row.identity for row in first] == [row.identity for row in second]
    assert len(first) == 8


def test_different_seed_can_produce_different_order_but_same_size():
    rows = fixture_rows()
    first = sample_rows(rows, sample_size=8, seed=123)
    second = sample_rows(rows, sample_size=8, seed=456)
    assert len(first) == len(second) == 8


def test_wrong_digest_raises_typed_error(tmp_path):
    path = tmp_path / "fixture.csv.gz"
    write_fixture(path, [{"a": "1"}, {"a": "2"}])
    with pytest.raises(DatasetDigestMismatchError, match="observed"):
        verify_digest(path, "0" * 64)


def test_full_cohort_flag_returns_every_row():
    rows = fixture_rows(64)
    assert len(sample_rows(rows, sample_size=64, seed=123)) == 64
    assert len(sample_rows(rows, sample_size=64000, seed=123)) == 64
