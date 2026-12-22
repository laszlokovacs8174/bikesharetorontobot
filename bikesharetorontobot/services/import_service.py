"""
Import external station-availability archives into the local history store.

Official Open Data publishes trips, not dock availability, but community
archives of the GBFS ``station_status`` feed exist. This module converts them
into the same hourly buckets as ``stations record`` (see
:mod:`~bikesharetorontobot.services.history_service`), so ``capacity`` can
compute observed full/empty percentages straight away.

Supported sources (``kind:path``):

* ``snapshots:<dir>`` — ``<unix_ts>.tar.xz`` files each holding one GBFS
  ``station_status`` JSON payload (e.g. siefkenj/toronto-bikeshare-data).
  Standard library only.
* ``parquet:<file>`` — station-snapshot table with ``ts, station_id, source,
  bikes, docks, ebike, installed, renting`` columns (e.g. the daily-refreshed
  ``toronto_bikeshare_snapshots.parquet``). ``parquet:https://…`` streams a
  remote parquet file via DuckDB's httpfs (use ``--since``/``--until`` to
  keep it quick). Requires the optional ``bikesharetorontobot[history]``
  extra (DuckDB).
* ``csv:<file>`` / ``jsonl:<file>`` — one observation per row with ``ts``
  (unix seconds or ISO-8601; naive values are treated as UTC), ``station_id``,
  ``bikes``, ``docks`` and optional ``ebike``, ``installed``, ``renting``.
  Standard library only.

Sources merge through :class:`HistoryWriter`, which keeps one owning source
per (day, hour): when several sources cover the same hour the highest-ranked
one wins (see ``history_service.SOURCE_RANKS``), and imports never overwrite
locally recorded hours. Sources are processed lowest-precedence first, so the
outcome does not depend on the order they are passed on the command line.
"""

from __future__ import annotations

import csv
import json
import lzma
import tarfile
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional, Sequence, Union

from .history_service import (
    BUCKET_LENGTH,
    EMPTY,
    FULL,
    OFFLINE,
    SAMPLES,
    SUM_BIKES,
    SUM_DOCKS,
    SUM_EBIKES,
    HistoryWriter,
    local_day_start_utc,
    to_local,
)

SOURCE_KINDS = ("parquet", "snapshots", "csv", "jsonl")

# Expected precedence of each kind, used to order sources low -> high.
_KIND_RANK = {
    "csv": 50,
    "jsonl": 50,
    "snapshots": 80,
    "parquet": 90,
}

Bucket = dict[str, list[int]]
HourBucket = tuple[date, int, str, Bucket]

_TIME_FIELDS = ("ts", "timestamp", "time", "datetime")
_STATION_FIELDS = ("station_id", "stationid", "station", "id")
_BIKES_FIELDS = ("bikes", "num_bikes_available", "bikes_available")
_DOCKS_FIELDS = ("docks", "num_docks_available", "docks_available")
_EBIKE_FIELDS = ("ebike", "ebikes", "num_ebike", "e-bikes")
_INSTALLED_FIELDS = ("installed", "is_installed")
_RENTING_FIELDS = ("renting", "is_renting")

_TRUE_STRINGS = {"true", "t", "yes", "y", "1"}
_FALSE_STRINGS = {"false", "f", "no", "n", "0"}


@dataclass
class ImportStats:
    """Coverage and merge results for one import source."""

    source: str
    kind: str
    observations: int = 0
    skipped_rows: int = 0
    accepted_hours: int = 0
    skipped_hours: int = 0
    first_date: Optional[date] = None
    last_date: Optional[date] = None


@dataclass(frozen=True)
class Observation:
    """One station snapshot at a Toronto-local timestamp."""

    when: datetime
    station_id: str
    bikes: int
    docks: int
    ebikes: int
    online: bool


def parse_source_spec(spec: str) -> tuple[str, Union[Path, str]]:
    """
    Split ``kind:path`` into ``(kind, location)`` and validate both.

    ``location`` is a :class:`Path` for local sources, or the ``http(s)://``
    URL string for ``parquet:`` sources (DuckDB reads remote parquet files
    over HTTPS). Raises ValueError for unknown kinds or missing paths.
    """
    text = (spec or "").strip()
    if ":" not in text:
        raise ValueError(
            f"Source must look like 'kind:path' with kind in "
            f"{', '.join(SOURCE_KINDS)}; got {spec!r}"
        )
    kind, raw_path = text.split(":", 1)
    kind = kind.strip().lower()
    if kind not in SOURCE_KINDS:
        raise ValueError(
            f"Unknown source kind {kind!r}; expected one of "
            f"{', '.join(SOURCE_KINDS)}"
        )
    location = raw_path.strip()
    if location.lower().startswith(("http://", "https://")):
        if kind != "parquet":
            raise ValueError(
                f"Only parquet sources support http(s):// URLs; got {spec!r}"
            )
        return kind, location
    path = Path(location)
    if not path.exists():
        raise ValueError(
            f"Source path not found: {path} — download the archive first, "
            "or pass an https:// URL for parquet sources"
        )
    return kind, path


def _as_int(value: object, default: int = 0) -> int:
    """Best-effort integer conversion with a fallback."""
    if value is None:
        return default
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return int(value)
    text = str(value).strip()
    if not text:
        return default
    try:
        return int(text)
    except ValueError:
        try:
            return int(float(text))
        except ValueError:
            return default


def _optional_int(value: object) -> Optional[int]:
    """Integer conversion that returns None for missing/invalid values."""
    if value is None:
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return int(value)
    text = str(value).strip()
    if not text:
        return None
    try:
        return int(text)
    except ValueError:
        try:
            return int(float(text))
        except ValueError:
            return None


def _as_bool(value: object, default: bool = True) -> bool:
    """Best-effort boolean conversion (GBFS uses 0/1, CSV may say true/false)."""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().lower()
    if text in _TRUE_STRINGS:
        return True
    if text in _FALSE_STRINGS:
        return False
    return default


def _pick(row: Mapping[str, object], names: tuple[str, ...]) -> object:
    """First non-empty value among ``names``."""
    for name in names:
        if name in row and row[name] not in (None, ""):
            return row[name]
    return None


def _parse_ts(value: object) -> Optional[datetime]:
    """Parse unix seconds or ISO-8601 into an aware UTC datetime."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(float(value), tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    text = str(value).strip()
    if not text:
        return None
    try:
        numeric = float(text)
    except ValueError:
        numeric = None
    if numeric is not None:
        try:
            return datetime.fromtimestamp(numeric, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _row_to_observation(row: Mapping[str, object]) -> Optional[Observation]:
    """Convert one generic row into an Observation (None when unusable)."""
    when = _parse_ts(_pick(row, _TIME_FIELDS))
    if when is None:
        return None
    station_id = str(_pick(row, _STATION_FIELDS) or "").strip()
    if not station_id:
        return None
    bikes = _optional_int(_pick(row, _BIKES_FIELDS))
    docks = _optional_int(_pick(row, _DOCKS_FIELDS))
    if bikes is None or docks is None:
        return None
    ebikes = _optional_int(_pick(row, _EBIKE_FIELDS)) or 0
    installed = _as_bool(_pick(row, _INSTALLED_FIELDS), default=True)
    renting = _as_bool(_pick(row, _RENTING_FIELDS), default=True)
    return Observation(
        when=to_local(when),
        station_id=station_id,
        bikes=bikes,
        docks=docks,
        ebikes=ebikes,
        online=installed and renting,
    )


class _BucketBuilder:
    """Accumulate observations into per-(day, hour) station buckets."""

    def __init__(self, source: str) -> None:
        self.source = source
        self._buckets: dict[tuple[date, int], Bucket] = {}

    def add(
        self,
        day: date,
        hour: int,
        station_id: str,
        *,
        bikes: int,
        docks: int,
        ebikes: int,
        online: bool,
    ) -> None:
        bucket = self._buckets.setdefault((day, hour), {})
        entry = bucket.get(station_id)
        if entry is None:
            entry = [0] * BUCKET_LENGTH
            bucket[station_id] = entry
        entry[SAMPLES] += 1
        if online:
            if docks == 0:
                entry[FULL] += 1
            if bikes == 0:
                entry[EMPTY] += 1
        else:
            entry[OFFLINE] += 1
        entry[SUM_BIKES] += bikes
        entry[SUM_DOCKS] += docks
        entry[SUM_EBIKES] += ebikes

    def pop_before(self, day: date) -> list[HourBucket]:
        """Emit buckets for days strictly before ``day`` (sorted)."""
        ready = sorted(key for key in self._buckets if key[0] < day)
        return [self._pop(key) for key in ready]

    def pop_all(self) -> list[HourBucket]:
        """Emit every remaining bucket (sorted)."""
        ready = sorted(self._buckets)
        return [self._pop(key) for key in ready]

    def _pop(self, key: tuple[date, int]) -> HourBucket:
        bucket = self._buckets.pop(key)
        return key[0], key[1], self.source, bucket


def _iter_observation_buckets(
    observations: Iterator[Observation],
    source: str,
    stats: ImportStats,
) -> Iterator[HourBucket]:
    """Aggregate time-sorted observations into hour buckets."""
    builder = _BucketBuilder(source)
    current_day: Optional[date] = None
    warned = False
    for obs in observations:
        day = obs.when.date()
        if current_day is None:
            current_day = day
        elif day > current_day:
            yield from builder.pop_before(day)
            current_day = day
        elif day < current_day:
            stats.skipped_rows += 1
            if not warned:
                print(
                    "[WARN] Observations are not sorted by time; sort the "
                    "input and re-import for complete coverage."
                )
                warned = True
            continue
        builder.add(
            day,
            obs.when.hour,
            obs.station_id,
            bikes=obs.bikes,
            docks=obs.docks,
            ebikes=obs.ebikes,
            online=obs.online,
        )
        stats.observations += 1
    yield from builder.pop_all()


def _validate_header(columns: set[str], label: str) -> None:
    """Fail fast when a generic file lacks a time or station column."""
    if not (columns & set(_TIME_FIELDS)) or not (columns & set(_STATION_FIELDS)):
        raise ValueError(
            f"{label}: needs a time column (one of {', '.join(_TIME_FIELDS)}) "
            f"and a station column (one of {', '.join(_STATION_FIELDS)})"
        )


def _iter_csv_observations(
    path: Path,
    since: Optional[date],
    until: Optional[date],
    stats: ImportStats,
) -> Iterator[Observation]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        header = {
            str(name).strip().lower()
            for name in (reader.fieldnames or [])
            if name is not None
        }
        _validate_header(header, path.name)
        for raw in reader:
            row = {
                str(key).strip().lower(): value
                for key, value in raw.items()
                if key is not None
            }
            observation = _row_to_observation(row)
            if observation is None:
                stats.skipped_rows += 1
                continue
            day = observation.when.date()
            if since is not None and day < since:
                continue
            if until is not None and day > until:
                continue
            yield observation


def _iter_jsonl_observations(
    path: Path,
    since: Optional[date],
    until: Optional[date],
    stats: ImportStats,
) -> Iterator[Observation]:
    checked = False
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            text = line.strip()
            if not text:
                continue
            try:
                raw = json.loads(text)
            except json.JSONDecodeError:
                stats.skipped_rows += 1
                continue
            if not isinstance(raw, dict):
                stats.skipped_rows += 1
                continue
            row = {str(key).strip().lower(): value for key, value in raw.items()}
            if not checked:
                checked = True
                _validate_header(set(row), path.name)
            observation = _row_to_observation(row)
            if observation is None:
                stats.skipped_rows += 1
                continue
            day = observation.when.date()
            if since is not None and day < since:
                continue
            if until is not None and day > until:
                continue
            yield observation


# ── Snapshot archives (``<unix_ts>.tar.xz``) ─────────────────────

_SNAPSHOT_SUFFIX = ".tar.xz"


def _snapshot_timestamp(path: Path) -> Optional[int]:
    """Parse the unix timestamp from ``<unix_ts>.tar.xz`` (None otherwise)."""
    name = path.name
    if not name.endswith(_SNAPSHOT_SUFFIX):
        return None
    stem = name[: -len(_SNAPSHOT_SUFFIX)]
    if not stem.isdigit():
        return None
    return int(stem)


def _read_snapshot_payload(path: Path) -> dict:
    """Read the GBFS JSON payload from one ``.tar.xz`` snapshot archive."""
    with tarfile.open(path, "r:xz") as archive:
        members = [member for member in archive.getmembers() if member.isfile()]
        if not members:
            raise ValueError("archive has no files")
        handle = archive.extractfile(members[0])
        if handle is None:
            raise ValueError("archive member is not readable")
        payload = json.loads(handle.read().decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("payload is not a JSON object")
    return payload


def _iter_snapshot_buckets(
    directory: Path,
    since: Optional[date],
    until: Optional[date],
    stats: ImportStats,
) -> Iterator[HourBucket]:
    """
    Aggregate ``<unix_ts>.tar.xz`` GBFS station_status snapshots by local hour.

    Files are processed in timestamp order; those outside ``[since, until]``
    are skipped by filename before decompression.
    """
    files: list[tuple[int, Path]] = []
    for entry in directory.iterdir():
        if not entry.is_file():
            continue
        timestamp = _snapshot_timestamp(entry)
        if timestamp is not None:
            files.append((timestamp, entry))
    files.sort()

    builder = _BucketBuilder("snapshots")
    current_day: Optional[date] = None
    unreadable = 0
    for timestamp, path in files:
        local = to_local(datetime.fromtimestamp(timestamp, tz=timezone.utc))
        day = local.date()
        if since is not None and day < since:
            continue
        if until is not None and day > until:
            continue
        if current_day is None:
            current_day = day
        elif day > current_day:
            yield from builder.pop_before(day)
            current_day = day
        try:
            payload = _read_snapshot_payload(path)
        except (OSError, ValueError, EOFError, lzma.LZMAError, tarfile.TarError):
            unreadable += 1
            stats.skipped_rows += 1
            if unreadable <= 3:
                print(f"[WARN] Skipping unreadable snapshot archive: {path.name}")
            continue
        data = payload.get("data")
        stations = data.get("stations") if isinstance(data, dict) else None
        if not isinstance(stations, list):
            stats.skipped_rows += 1
            continue
        for station in stations:
            if not isinstance(station, dict):
                continue
            station_id = str(station.get("station_id") or "").strip()
            if not station_id:
                continue
            bikes = _as_int(station.get("num_bikes_available"))
            docks = _as_int(station.get("num_docks_available"))
            types = station.get("num_bikes_available_types")
            ebikes = _as_int(types.get("ebike")) if isinstance(types, dict) else 0
            online = _as_bool(
                station.get("is_installed"), True
            ) and _as_bool(station.get("is_renting"), True)
            builder.add(
                day,
                local.hour,
                station_id,
                bikes=bikes,
                docks=docks,
                ebikes=ebikes,
                online=online,
            )
            stats.observations += 1
    if unreadable > 3:
        print(
            f"[WARN] Skipped {unreadable} unreadable snapshot archives in {directory}"
        )
    yield from builder.pop_all()


# ── Parquet snapshots (DuckDB, optional extra) ───────────────────


def _iter_parquet_buckets(
    path: Union[str, Path],
    since: Optional[date],
    until: Optional[date],
    stats: ImportStats,
) -> Iterator[HourBucket]:
    """
    Aggregate a station-snapshot parquet file via DuckDB.

    Expected columns: ``ts`` (UTC), ``station_id``, ``source``, ``bikes``,
    ``docks``, ``ebike``, ``installed``, ``renting``. Rows are grouped by
    Toronto-local day/hour and source inside DuckDB, then streamed out.
    ``path`` may be a local file or an ``https://`` URL (DuckDB's httpfs
    reads remote parquet via HTTP range requests).
    """
    try:
        import duckdb
    except ImportError as exc:  # pragma: no cover - depends on environment
        raise RuntimeError(
            "Parquet import needs the optional DuckDB dependency. Install it "
            "into the Python you are running (activate your virtualenv "
            'first): pip install "bikesharetorontobot[history]" '
            '(or: pip install "duckdb>=1.4,<2")'
        ) from exc

    source = str(path)
    connection = duckdb.connect()
    try:
        description = connection.execute(
            "DESCRIBE SELECT ts FROM read_parquet(?)", [source]
        ).fetchall()
        ts_type = str(description[0][1]).upper() if description else ""
        has_tz = "WITH TIME ZONE" in ts_type
        if has_tz:
            local_expr = "timezone('America/Toronto', ts)"
        else:
            # Naive timestamps in the source schema are UTC.
            local_expr = "timezone('America/Toronto', ts AT TIME ZONE 'UTC')"

        # Filter on the raw ``ts`` column so DuckDB can skip parquet row groups
        # via their min/max statistics (essential for remote/1 GB+ files).
        inner_filters = ""
        params: list[object] = [source]
        if since is not None:
            lower = local_day_start_utc(since)
            inner_filters += " AND ts >= ?"
            params.append(lower if has_tz else lower.replace(tzinfo=None))
        if until is not None:
            upper = local_day_start_utc(until + timedelta(days=1))
            inner_filters += " AND ts < ?"
            params.append(upper if has_tz else upper.replace(tzinfo=None))

        query = f"""
            SELECT CAST(local_ts AS DATE) AS local_date,
                   CAST(EXTRACT(hour FROM local_ts) AS INTEGER) AS local_hour,
                   COALESCE(source, 'history') AS source_name,
                   station_id,
                   COUNT(*) AS samples,
                   SUM(CASE WHEN online AND COALESCE(docks, 0) = 0 THEN 1 ELSE 0 END) AS full,
                   SUM(CASE WHEN online AND COALESCE(bikes, 0) = 0 THEN 1 ELSE 0 END) AS empty,
                   SUM(CASE WHEN NOT online THEN 1 ELSE 0 END) AS offline,
                   SUM(COALESCE(bikes, 0)) AS sum_bikes,
                   SUM(COALESCE(docks, 0)) AS sum_docks,
                   SUM(COALESCE(ebike, 0)) AS sum_ebikes
            FROM (
                SELECT {local_expr} AS local_ts,
                       CAST(source AS VARCHAR) AS source,
                       CAST(station_id AS VARCHAR) AS station_id,
                       TRY_CAST(bikes AS BIGINT) AS bikes,
                       TRY_CAST(docks AS BIGINT) AS docks,
                       TRY_CAST(ebike AS BIGINT) AS ebike,
                       COALESCE(CAST(installed AS BOOLEAN), TRUE)
                           AND COALESCE(CAST(renting AS BOOLEAN), TRUE) AS online
                FROM read_parquet(?)
                WHERE 1 = 1{inner_filters}
            ) snapshots
            WHERE local_ts IS NOT NULL
            GROUP BY local_date, local_hour, source_name, station_id
            ORDER BY local_date, local_hour, source_name, station_id
        """
        cursor = connection.execute(query, params)
        current_key: Optional[tuple[date, int, str]] = None
        bucket: Bucket = {}
        while True:
            rows = cursor.fetchmany(20_000)
            if not rows:
                break
            for (
                local_date,
                local_hour,
                source_name,
                station_id,
                samples,
                full,
                empty,
                offline,
                sum_bikes,
                sum_docks,
                sum_ebikes,
            ) in rows:
                if local_date is None or not station_id:
                    stats.skipped_rows += 1
                    continue
                day = (
                    local_date
                    if isinstance(local_date, date)
                    else date.fromisoformat(str(local_date))
                )
                source = (
                    f"parquet:{source_name}" if source_name else "parquet:history"
                )
                key = (day, int(local_hour), source)
                if current_key is not None and key != current_key:
                    yield current_key[0], current_key[1], current_key[2], bucket
                    bucket = {}
                current_key = key
                bucket[str(station_id)] = [
                    int(samples),
                    int(full),
                    int(empty),
                    int(offline),
                    int(sum_bikes),
                    int(sum_docks),
                    int(sum_ebikes),
                ]
                stats.observations += int(samples)
        if current_key is not None and bucket:
            yield current_key[0], current_key[1], current_key[2], bucket
    finally:
        connection.close()


# ── Public API ────────────────────────────────────────────────────


def _iter_source_buckets(
    kind: str,
    path: Union[Path, str],
    since: Optional[date],
    until: Optional[date],
    stats: ImportStats,
) -> Iterator[HourBucket]:
    """Yield hour buckets for one parsed source."""
    if kind == "snapshots":
        if isinstance(path, str):
            raise ValueError("snapshots sources must be a local directory")
        if not path.is_dir():
            raise ValueError(
                f"snapshots source must be a directory of *.tar.xz files: {path}"
            )
        yield from _iter_snapshot_buckets(path, since, until, stats)
    elif kind in ("csv", "jsonl"):
        if isinstance(path, str):
            raise ValueError(f"{kind} sources must be local files")
        reader = (
            _iter_csv_observations if kind == "csv" else _iter_jsonl_observations
        )
        yield from _iter_observation_buckets(
            reader(path, since, until, stats), "generic", stats
        )
    else:
        yield from _iter_parquet_buckets(path, since, until, stats)


def import_sources(
    sources: Sequence[str],
    *,
    out_dir: Optional[Union[str, Path]] = None,
    since: Optional[date] = None,
    until: Optional[date] = None,
    force: bool = False,
    dry_run: bool = False,
) -> list[ImportStats]:
    """
    Import one or more archives into the local hourly history store.

    Parameters
    ----------
    sources : sequence of str
        ``kind:path`` specs (``snapshots:``, ``parquet:``, ``csv:``,
        ``jsonl:``). Processed lowest-precedence first, so results do not
        depend on order: the highest-ranked source wins each (day, hour) and
        locally recorded hours are never overwritten.
    out_dir : path or None
        Destination history directory (default: the configured history dir).
    since, until : date or None
        Inclusive Toronto-local date bounds.
    force : bool
        Refresh hours that already belong to the same source.
    dry_run : bool
        Parse and report coverage without writing anything.

    Returns
    -------
    list[ImportStats]
        Per-source coverage and merge statistics in processing order.
    """
    if not sources:
        raise ValueError("No sources given")
    if since is not None and until is not None and since > until:
        raise ValueError("--since must not be after --until")

    parsed = [parse_source_spec(spec) for spec in sources]
    parsed.sort(key=lambda item: _KIND_RANK.get(item[0], 50))

    results: list[ImportStats] = []
    for kind, path in parsed:
        stats = ImportStats(source=f"{kind}:{path}", kind=kind)
        writer = HistoryWriter(out_dir, force=force, dry_run=dry_run)
        current_day: Optional[date] = None
        for day, hour, source, bucket in _iter_source_buckets(
            kind, path, since, until, stats
        ):
            if current_day is not None and day != current_day:
                writer.flush_day(current_day)
            current_day = day
            if writer.add_hour(day, hour, bucket, source):
                stats.accepted_hours += 1
                if stats.first_date is None or day < stats.first_date:
                    stats.first_date = day
                if stats.last_date is None or day > stats.last_date:
                    stats.last_date = day
            else:
                stats.skipped_hours += 1
        if current_day is not None:
            writer.flush_day(current_day)
        results.append(stats)
    return results
