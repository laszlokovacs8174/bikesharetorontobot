"""
Station history — record GBFS snapshots over time and summarise saturation.

GBFS only ever describes *now*, and no station-status history is published,
so the only way to learn how often a station is actually full or empty is to
record it. ``stations record`` polls the live feed on an interval and stores
compact hourly aggregates (one gzipped JSON file per local day under
``data/station_history``); the ``capacity`` analysis folds them into its
ranking when present.

Storage layout
--------------
``<out_dir>/YYYY-MM-DD.json.gz``::

    {"2026-12-21": {"14": {"7000": [samples, full, empty, offline,
                                    sum_bikes, sum_docks, sum_ebikes]},
                    "sources": {"14": "record"}}}

The optional ``"sources"`` map records which source owns each hour bucket
(``record``, ``snapshots``, ``parquet:live``, …; see :data:`SOURCE_RANKS`).
Imported archives merge through :class:`HistoryWriter`, which keeps the
highest-precedence source per hour and never lets an import overwrite locally
recorded hours.

Bucket fields are ``samples`` (polls in the hour), ``full`` (online and no
free docks), ``empty`` (online and no bikes), ``offline`` (not installed or
not renting) and the per-poll sums of bikes / docks / e-bikes. Hours are
America/Toronto local time to match the ridership CSVs (UTC fallback when the
zone is unavailable).
"""

from __future__ import annotations

import gzip
import json
import os
import time
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timezone, tzinfo
from pathlib import Path
from typing import Optional, Union
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .._config import STATION_HISTORY_DIR
from ..models.station import Station
from .station_service import fetch_all_stations

try:
    _TORONTO_TZ: tzinfo = ZoneInfo("America/Toronto")
except ZoneInfoNotFoundError:  # pragma: no cover - depends on host tzdata
    _TORONTO_TZ = timezone.utc

StationCollection = Union[Mapping[str, Station], Iterable[Station]]

# Indices into the per-station bucket list stored in the day files.
SAMPLES, FULL, EMPTY, OFFLINE, SUM_BIKES, SUM_DOCKS, SUM_EBIKES = range(7)
BUCKET_LENGTH = 7

# Key in a day payload holding the per-hour owning source (e.g. {"14": "record"}).
SOURCES_KEY = "sources"

# One source owns each (day, hour) bucket; higher ranks win merges.
SOURCE_RANKS: dict[str, int] = {
    "record": 100,
    "parquet:live": 90,
    "snapshots": 80,
    "parquet:history": 70,
    "parquet:live_citybikes": 60,
    "generic": 50,
}
DEFAULT_SOURCE_RANK = 40


def source_rank(source: str) -> int:
    """Precedence of a source tag (higher wins); unknown tags get the default."""
    return SOURCE_RANKS.get(source, DEFAULT_SOURCE_RANK)


def to_local(when: datetime) -> datetime:
    """Convert an aware UTC datetime (or naive local) to Toronto local time."""
    return _local(when)


def local_day_start_utc(day: date) -> datetime:
    """UTC instant of Toronto-local midnight at the start of ``day``."""
    return datetime(day.year, day.month, day.day, tzinfo=_TORONTO_TZ).astimezone(
        timezone.utc
    )


def _iter_stations(stations: StationCollection) -> Iterable[Station]:
    """Yield Station objects from a dict keyed by ID or a plain iterable."""
    if isinstance(stations, Mapping):
        return stations.values()
    return stations


def _local(when: Optional[datetime] = None) -> datetime:
    """Interpret ``when`` as Toronto local time (naive input) or convert it."""
    if when is None:
        return datetime.now(_TORONTO_TZ)
    if when.tzinfo is None:
        return when.replace(tzinfo=_TORONTO_TZ)
    return when.astimezone(_TORONTO_TZ)


def _parse_day(filename: str) -> Optional[date]:
    """Extract the ISO date from ``YYYY-MM-DD.json.gz`` (None if malformed)."""
    try:
        return date.fromisoformat(filename[:10])
    except ValueError:
        return None


@dataclass
class StationSaturation:
    """Aggregated observation of one station over recorded snapshots."""

    station_id: str
    samples: int = 0
    full: int = 0
    empty: int = 0
    offline: int = 0
    sum_bikes: int = 0
    sum_docks: int = 0

    @property
    def full_pct(self) -> float:
        """Share of snapshots where the station was online with no free docks."""
        return round(100 * self.full / self.samples, 1) if self.samples else 0.0

    @property
    def empty_pct(self) -> float:
        """Share of snapshots where the station was online with no bikes."""
        return round(100 * self.empty / self.samples, 1) if self.samples else 0.0

    @property
    def offline_pct(self) -> float:
        """Share of snapshots where the station was offline."""
        return round(100 * self.offline / self.samples, 1) if self.samples else 0.0

    @property
    def mean_bikes(self) -> float:
        return round(self.sum_bikes / self.samples, 2) if self.samples else 0.0

    @property
    def mean_docks(self) -> float:
        return round(self.sum_docks / self.samples, 2) if self.samples else 0.0

    @property
    def saturation_pct(self) -> float:
        """Worst of full / empty — how often the station hit a limit."""
        return max(self.full_pct, self.empty_pct)


@dataclass
class HistorySummary:
    """Recorded history across a date range (see :func:`load_history`)."""

    stations: dict[str, StationSaturation] = field(default_factory=dict)
    days_with_data: int = 0
    first_date: Optional[date] = None
    last_date: Optional[date] = None


def _read_day_file(path: Path) -> Optional[dict]:
    """Read one gzipped day file; warn and return None when unreadable."""
    try:
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        print(f"[WARN] Skipping unreadable station history file: {path.name}")
        return None
    return data if isinstance(data, dict) else None


class HistoryWriter:
    """
    Merge hour buckets into day files, with one owning source per hour.

    Each ``(day, hour)`` slot stores a single source's aggregate. A new bucket
    is accepted when the slot is empty, when its source outranks the stored
    one (see :data:`SOURCE_RANKS`), or — with ``force=True`` — when it ties it.
    Day files are read lazily and written once per :meth:`flush`, and only
    days that actually changed are rewritten.
    """

    def __init__(
        self,
        out_dir: Optional[Union[str, Path]] = None,
        *,
        force: bool = False,
        dry_run: bool = False,
    ) -> None:
        self.out_dir = Path(out_dir) if out_dir is not None else STATION_HISTORY_DIR
        self.force = force
        self.dry_run = dry_run
        self.accepted_hours = 0
        self.skipped_hours = 0
        self._loaded: dict[date, dict] = {}
        self._dirty: set[date] = set()

    def _day_path(self, day: date) -> Path:
        return self.out_dir / f"{day.isoformat()}.json.gz"

    def _day_payload(self, day: date) -> dict:
        payload = self._loaded.get(day)
        if payload is None:
            payload = {}
            path = self._day_path(day)
            if path.exists():
                existing = _read_day_file(path)
                if existing is not None:
                    loaded = existing.get(day.isoformat())
                    if isinstance(loaded, dict):
                        payload = loaded
            self._loaded[day] = payload
        return payload

    def add_hour(
        self,
        day: date,
        hour: int,
        bucket: Mapping[str, Sequence[int]],
        source: str,
    ) -> bool:
        """
        Merge one hour bucket if its source wins the precedence check.

        Returns True when the bucket was stored, False when a higher-priority
        (or, unless ``force``, equal-priority) bucket already covers the hour.
        """
        payload = self._day_payload(day)
        key = f"{hour:02d}"
        sources = payload.get(SOURCES_KEY)
        if not isinstance(sources, dict):
            sources = {}
        if key in payload:
            existing_source = sources.get(key)
            if existing_source is None:
                # Written before sources were tracked: it came from the recorder.
                existing_source = "record"
            new_rank = source_rank(source)
            existing_rank = source_rank(str(existing_source))
            if new_rank < existing_rank or (
                new_rank == existing_rank and not self.force
            ):
                self.skipped_hours += 1
                return False
        payload[key] = {str(sid): list(values) for sid, values in bucket.items()}
        sources[key] = source
        payload[SOURCES_KEY] = sources
        self._dirty.add(day)
        self.accepted_hours += 1
        return True

    def _write_day(self, day: date) -> str:
        payload = self._loaded[day]
        path = self._day_path(day)
        self.out_dir.mkdir(parents=True, exist_ok=True)
        tmp_path = path.with_suffix(path.suffix + ".tmp")
        with gzip.open(tmp_path, "wt", encoding="utf-8") as fh:
            json.dump({day.isoformat(): payload}, fh, separators=(",", ":"))
        os.replace(tmp_path, path)
        self._dirty.discard(day)
        return str(path)

    def flush_day(self, day: date) -> Optional[str]:
        """Write one day's changes (if any) and drop it from memory."""
        path: Optional[str] = None
        if day in self._dirty and not self.dry_run:
            path = self._write_day(day)
        else:
            self._dirty.discard(day)
        self._loaded.pop(day, None)
        return path

    def flush(self) -> list[str]:
        """Write every changed day file and return the paths written."""
        written: list[str] = []
        if not self.dry_run:
            for day in sorted(self._dirty):
                written.append(self._write_day(day))
        self._dirty.clear()
        self._loaded.clear()
        return written


class SnapshotRecorder:
    """
    Aggregate station snapshots into hourly buckets and persist them per day.

    ``add()`` is cheap and runs on every poll; ``flush()`` writes completed
    hour buckets to ``out_dir/YYYY-MM-DD.json.gz`` (merging with any existing
    content for that day) and clears them from memory.
    """

    def __init__(self, out_dir: Optional[Union[str, Path]] = None) -> None:
        self.out_dir = Path(out_dir) if out_dir is not None else STATION_HISTORY_DIR
        self._buckets: dict[tuple[date, int], dict[str, list[int]]] = {}

    @property
    def pending_hours(self) -> int:
        """Number of hour buckets waiting to be flushed."""
        return len(self._buckets)

    def add(
        self,
        stations: StationCollection,
        when: Optional[datetime] = None,
    ) -> None:
        """Add one snapshot of every station to the current local-hour bucket."""
        local = _local(when)
        bucket = self._buckets.setdefault((local.date(), local.hour), {})
        for station in _iter_stations(stations):
            station_id = str(station.station_id)
            entry = bucket.get(station_id)
            if entry is None:
                entry = [0] * BUCKET_LENGTH
                bucket[station_id] = entry
            entry[SAMPLES] += 1
            if station.is_online:
                if station.num_docks_available == 0:
                    entry[FULL] += 1
                if station.num_bikes_available == 0:
                    entry[EMPTY] += 1
            else:
                entry[OFFLINE] += 1
            entry[SUM_BIKES] += station.num_bikes_available
            entry[SUM_DOCKS] += station.num_docks_available
            entry[SUM_EBIKES] += station.num_ebike

    def flush(
        self,
        when: Optional[datetime] = None,
        *,
        include_current: bool = False,
    ) -> list[str]:
        """
        Write complete hour buckets to their day files.

        Parameters
        ----------
        when : datetime or None
            "Now" in local time (defaults to the current clock).
        include_current : bool
            Also persist the in-progress hour (used when recording stops).

        Returns
        -------
        list[str]
            Paths of the day files written by this call.
        """
        now_local = _local(when)
        current_hour = (now_local.date(), now_local.hour)
        ready = [
            key
            for key in self._buckets
            if include_current or key < current_hour
        ]

        writer = HistoryWriter(self.out_dir, force=True)
        for key in sorted(ready):
            day, hour = key
            bucket = self._buckets.pop(key)
            writer.add_hour(day, hour, bucket, "record")
        return writer.flush()


def load_history(
    path: Optional[Union[str, Path]] = None,
    start: Optional[date] = None,
    end: Optional[date] = None,
) -> HistorySummary:
    """
    Aggregate recorded day files into per-station saturation statistics.

    Parameters
    ----------
    path : str, Path or None
        History directory (default: ``BST_HISTORY_DIR`` / ``data/station_history``).
    start, end : date or None
        Inclusive local-date bounds; day files outside are ignored.

    Returns
    -------
    HistorySummary
        Per-station sample counts and full/empty/offline percentages plus
        coverage metadata. A missing directory returns an empty summary.
    """
    history_dir = Path(path) if path is not None else STATION_HISTORY_DIR
    summary = HistorySummary()
    if not history_dir.is_dir():
        return summary

    for file_path in sorted(history_dir.glob("*.json.gz")):
        day = _parse_day(file_path.name)
        if day is None:
            continue
        if start is not None and day < start:
            continue
        if end is not None and day > end:
            continue
        data = _read_day_file(file_path)
        if data is None:
            continue
        day_payload = data.get(day.isoformat())
        if not isinstance(day_payload, dict) or not day_payload:
            continue

        summary.days_with_data += 1
        if summary.first_date is None or day < summary.first_date:
            summary.first_date = day
        if summary.last_date is None or day > summary.last_date:
            summary.last_date = day

        for key, hour_bucket in day_payload.items():
            if key == SOURCES_KEY or not isinstance(hour_bucket, dict):
                continue
            for station_id, values in hour_bucket.items():
                if not isinstance(values, list) or len(values) < 6:
                    continue
                saturation = summary.stations.get(str(station_id))
                if saturation is None:
                    saturation = StationSaturation(station_id=str(station_id))
                    summary.stations[saturation.station_id] = saturation
                try:
                    saturation.samples += int(values[SAMPLES])
                    saturation.full += int(values[FULL])
                    saturation.empty += int(values[EMPTY])
                    saturation.offline += int(values[OFFLINE])
                    saturation.sum_bikes += int(values[SUM_BIKES])
                    saturation.sum_docks += int(values[SUM_DOCKS])
                except (TypeError, ValueError, IndexError):
                    continue
    return summary


def record_station_history(
    interval_seconds: int = 60,
    out_dir: Optional[Union[str, Path]] = None,
) -> None:
    """
    Poll live GBFS every ``interval_seconds`` and persist hourly summaries.

    Blocks until interrupted (Ctrl+C), flushing the in-progress hour on the
    way out. Snapshots aggregate in memory first, so disk writes happen once
    per hour plus one final partial hour.
    """
    recorder = SnapshotRecorder(out_dir)
    print(
        f"[INFO] Recording station snapshots every {interval_seconds}s "
        f"→ {recorder.out_dir}"
    )
    print("[INFO] Press Ctrl+C to stop.")
    try:
        while True:
            when = datetime.now(_TORONTO_TZ)
            stations = fetch_all_stations(use_cache=False)
            recorder.add(stations, when)
            for written in recorder.flush(when):
                print(f"[INFO] Wrote {written}")
            print(
                f"[INFO] {when.strftime('%Y-%m-%d %H:%M:%S')} — "
                f"recorded {len(stations)} stations"
            )
            time.sleep(interval_seconds)
    except KeyboardInterrupt:
        for written in recorder.flush(datetime.now(_TORONTO_TZ), include_current=True):
            print(f"[INFO] Wrote {written}")
        print("\n[INFO] Recording stopped.")


