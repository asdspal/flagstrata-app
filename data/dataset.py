"""Pinned Hillstrom dataset loading and deterministic sampling."""

from __future__ import annotations

import csv
import gzip
import hashlib
import random
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.config import Settings, get_settings

FULL_COHORT_SIZE = 64_000


class DatasetError(RuntimeError):
    """Base dataset-loader failure."""


class DatasetDigestMismatchError(DatasetError):
    """The cached or downloaded bytes do not match the pinned digest."""


@dataclass(frozen=True)
class DatasetRow:
    source_index: int
    identity: str
    arm: str
    recency: int
    history_segment: str
    history: float
    zip_code: str
    newbie: int
    channel: str
    segment: str
    visit: int
    conversion: int
    spend: float

    @property
    def traits(self) -> dict[str, str | float | int]:
        return {
            "hillstrom_segment": self.arm,
            "recency": self.recency,
            "history_segment": self.history_segment,
            "history": self.history,
            "zip_code": self.zip_code,
            "newbie": self.newbie,
            "channel": self.channel,
            "dataset_segment": self.segment,
        }


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_digest(path: Path, expected_sha256: str) -> None:
    observed = sha256_file(path)
    if observed.lower() != expected_sha256.lower():
        raise DatasetDigestMismatchError(f"dataset digest mismatch: observed {observed}, expected {expected_sha256}")


def download_dataset(settings: Settings | None = None) -> Path:
    settings = settings or get_settings()
    path = Path(settings.dataset_cache_path)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + ".tmp")
        with urllib.request.urlopen(settings.dataset_url, timeout=30) as response, temporary.open("wb") as handle:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                handle.write(chunk)
        temporary.replace(path)
    verify_digest(path, settings.dataset_sha256)
    return path


ARM_BY_SEGMENT = {"Mens E-Mail": "mens", "Womens E-Mail": "womens", "No E-Mail": "control"}


def arm_for(raw: dict[str, str]) -> str:
    # The e-mail arm lives in the segment column; the mens/womens flags are
    # merchandise purchase history, present in every row, and never the treatment.
    return ARM_BY_SEGMENT[raw["segment"]]


def read_rows(path: Path) -> list[DatasetRow]:
    rows: list[DatasetRow] = []
    with gzip.open(path, "rt", newline="", encoding="utf-8") as handle:
        for index, raw in enumerate(csv.DictReader(handle)):
            rows.append(
                DatasetRow(
                    source_index=index,
                    identity=f"hillstrom-{index:05d}",
                    arm=arm_for(raw),
                    recency=int(raw["recency"]),
                    history_segment=raw["history_segment"],
                    history=float(raw["history"]),
                    zip_code=raw["zip_code"],
                    newbie=int(raw["newbie"]),
                    channel=raw["channel"],
                    segment=raw["segment"],
                    visit=int(raw["visit"]),
                    conversion=int(raw["conversion"]),
                    spend=float(raw["spend"]),
                )
            )
    return rows


def sample_rows(rows: list[DatasetRow], sample_size: int, seed: int) -> list[DatasetRow]:
    if sample_size >= len(rows):
        return list(rows)
    indexes = list(range(len(rows)))
    random.Random(seed).shuffle(indexes)
    selected = sorted(indexes[:sample_size])
    return [rows[index] for index in selected]


def load_sample(settings: Settings | None = None, sample_size: int | None = None, seed: int | None = None) -> list[DatasetRow]:
    settings = settings or get_settings()
    path = download_dataset(settings)
    rows = read_rows(path)
    return sample_rows(rows, sample_size or settings.sample_size, seed or settings.sample_seed)


@dataclass(frozen=True)
class EventSpec:
    environment_key: str
    event: str
    feature_name: str | None
    timestamp: datetime
    identifier: str
    value: str | None
    traits: dict[str, str | float | int] | None


def exposure_time(row: DatasetRow, window_days: int) -> datetime:
    base = datetime(2008, 3, 10, tzinfo=UTC)
    day = row.source_index % max(window_days, 1)
    hour = (row.source_index * 7) % 24
    minute = (row.source_index * 13) % 60
    return base + timedelta(days=day, hours=hour, minutes=minute)


def raw_events(rows: list[DatasetRow], window_days: int, environment_key: str = "") -> list[EventSpec]:
    events: list[EventSpec] = []
    for row in rows:
        exposure_at = exposure_time(row, window_days)
        events.append(
            EventSpec(
                environment_key=environment_key,
                event="$flag_exposure",
                feature_name="hillstrom_arm",
                timestamp=exposure_at,
                identifier=row.identity,
                value=row.arm,
                traits=row.traits,
            )
        )
        if row.visit:
            events.append(
                EventSpec(
                    environment_key=environment_key,
                    event="visit",
                    feature_name=None,
                    timestamp=exposure_at + timedelta(hours=1),
                    identifier=row.identity,
                    value="1",
                    traits=None,
                )
            )
        if row.conversion:
            events.append(
                EventSpec(
                    environment_key=environment_key,
                    event="purchase",
                    feature_name=None,
                    timestamp=exposure_at + timedelta(hours=2),
                    identifier=row.identity,
                    value=str(row.spend),
                    traits=None,
                )
            )
    return events


def redate_events(
    rows: list[DatasetRow],
    window_days: int,
    now: datetime | None = None,
    environment_key: str = "",
) -> list[EventSpec]:
    now = now or datetime.now(UTC)
    events = raw_events(rows, window_days, environment_key=environment_key)
    latest = max(event.timestamp for event in events)
    now_date = now.date()
    latest_date = latest.date()
    shift = timedelta(days=(now_date - latest_date).days)
    if latest + shift > now:
        # Whole-day shifts preserve hour of day but can push the final day's
        # events past the load moment; the platform's window ends at refresh
        # time, so future events would silently drop out of its rollups.
        shift -= timedelta(days=1)
    return [
        EventSpec(
            environment_key=event.environment_key,
            event=event.event,
            feature_name=event.feature_name,
            timestamp=event.timestamp + shift,
            identifier=event.identifier,
            value=event.value,
            traits=event.traits,
        )
        for event in events
    ]


def count_window_rejections(events: list[EventSpec], now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    lower = now - timedelta(days=10)
    upper = now + timedelta(days=1)
    return sum(1 for event in events if not lower <= event.timestamp <= upper)
