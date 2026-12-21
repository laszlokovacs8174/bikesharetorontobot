"""
Geospatial helpers — distances, nearest stations, OD flows and GeoJSON export.

Pure standard-library maths (haversine on a spherical Earth) so the core
package stays dependency-free. Distances are great-circle ("as the crow
flies") and accurate to roughly 0.5%, which is plenty for nearest-station
lookups and walking-distance estimates, but not a substitute for a projected
CRS (e.g. UTM zone 17N / EPSG:26917) when buffering polygons.

GeoJSON output follows RFC 7946: coordinates are ``[lon, lat]`` and a
``FeatureCollection`` is a plain ``dict`` ready for ``json.dumps``.
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Union

from ..models.station import Station
from ..models.trip import Trip

EARTH_RADIUS_M = 6_371_008.8

# (lat, lon) in WGS84 degrees.
Coord = tuple[float, float]

# Services accept either the station dict from ``fetch_all_stations`` or any
# iterable of Station objects.
StationCollection = Union[Mapping[str, Station], Iterable[Station]]


def _iter_stations(stations: StationCollection) -> Iterator[Station]:
    """Yield Station objects from a dict keyed by ID or a plain iterable."""
    if isinstance(stations, Mapping):
        return iter(stations.values())
    return iter(stations)


def haversine_metres(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Great-circle distance between two WGS84 points, in metres.

    Uses the mean Earth radius (6,371.0088 km). Spherical approximation —
    expect ~0.5% error versus an ellipsoidal distance.
    """
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    )
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(a)))


def normalise_station_id(value: object) -> str:
    """
    Normalise a station ID to the string form used by GBFS.

    Trip exports mix ``7037``, ``"7037"`` and ``"7037.0"``; GBFS uses
    ``"7037"``. Empty/None becomes ``""`` (so callers can skip it).
    """
    if value is None or isinstance(value, bool):
        return ""
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else str(value)

    text = str(value).strip()
    if not text:
        return ""
    try:
        as_float = float(text)
    except ValueError:
        return text
    if as_float.is_integer():
        return str(int(as_float))
    return text


def coordinate_index(stations: StationCollection) -> dict[str, Coord]:
    """
    Build a ``normalised station ID -> (lat, lon)`` index.

    Stations without coordinates are skipped, so every value is usable for
    distance maths.
    """
    index: dict[str, Coord] = {}
    for station in _iter_stations(stations):
        key = normalise_station_id(station.station_id)
        if not key or station.lat is None or station.lon is None:
            continue
        index[key] = (float(station.lat), float(station.lon))
    return index


def station_name_index(stations: StationCollection) -> dict[str, Coord]:
    """
    Build a ``lower-cased station name -> (lat, lon)`` index.

    Used as a fallback when a trip references a station ID that is no longer
    in the live GBFS feed (retired or re-IDed stations).
    """
    index: dict[str, Coord] = {}
    for station in _iter_stations(stations):
        name = (station.name or "").strip().lower()
        if not name or station.lat is None or station.lon is None:
            continue
        index.setdefault(name, (float(station.lat), float(station.lon)))
    return index


def load_coordinate_index(path: Union[str, Path]) -> dict[str, Coord]:
    """
    Read a ``station ID -> (lat, lon)`` index from a JSON file.

    Accepts the FeatureCollection written by ``stations export`` (Point
    features with a ``station_id`` property) or a flat ``{"id": [lat, lon]}``
    mapping. Features without a Point geometry or coordinates are skipped.
    """
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return {}

    index: dict[str, Coord] = {}
    features = data.get("features")
    if isinstance(features, list):
        for feature in features:
            if not isinstance(feature, dict):
                continue
            geometry = feature.get("geometry") or {}
            if geometry.get("type") != "Point":
                continue
            coords = geometry.get("coordinates") or []
            if len(coords) < 2:
                continue
            properties = feature.get("properties") or {}
            key = normalise_station_id(properties.get("station_id"))
            if not key:
                continue
            try:
                lon, lat = float(coords[0]), float(coords[1])
            except (TypeError, ValueError):
                continue
            index[key] = (lat, lon)
        return index

    for raw_id, value in data.items():
        key = normalise_station_id(raw_id)
        if not key or not isinstance(value, (list, tuple)) or len(value) < 2:
            continue
        try:
            index[key] = (float(value[0]), float(value[1]))
        except (TypeError, ValueError):
            continue
    return index


def nearest_stations(
    stations: StationCollection,
    lat: float,
    lon: float,
    limit: int = 5,
    max_radius_m: Optional[float] = None,
    online_only: bool = False,
) -> list[tuple[Station, float]]:
    """
    Return up to ``limit`` stations closest to ``(lat, lon)``.

    Results are ``(Station, distance_metres)`` pairs sorted by distance
    (ties broken by station ID). Stations without coordinates are skipped;
    ``max_radius_m`` drops anything farther than that radius and
    ``online_only`` restricts results to installed, renting stations.
    """
    results: list[tuple[Station, float]] = []
    for station in _iter_stations(stations):
        if station.lat is None or station.lon is None:
            continue
        if online_only and not station.is_online:
            continue
        distance = haversine_metres(lat, lon, station.lat, station.lon)
        if max_radius_m is not None and distance > max_radius_m:
            continue
        results.append((station, distance))
    results.sort(key=lambda item: (item[1], item[0].station_id))
    return results[:limit]


# ── Origin-destination flows ──────────────────────────────────────


@dataclass(frozen=True)
class ODFlow:
    """Aggregated trips between one origin and one destination station."""

    start_id: str
    start_name: str
    end_id: str
    end_name: str
    start_coord: Coord
    end_coord: Coord
    trips: int

    @property
    def distance_m(self) -> float:
        """Straight-line distance between the two stations, in metres."""
        return haversine_metres(
            self.start_coord[0], self.start_coord[1],
            self.end_coord[0], self.end_coord[1],
        )


@dataclass
class ODFlows:
    """Ranked OD flows plus coverage stats (see :func:`od_flows`)."""

    flows: list[ODFlow] = field(default_factory=list)
    total_trips: int = 0
    resolved_trips: int = 0
    skipped_trips: int = 0
    same_station_trips: int = 0


def _resolve_coord(
    key: str,
    name: Optional[str],
    index: Mapping[str, Coord],
    name_index: Optional[Mapping[str, Coord]],
) -> Optional[Coord]:
    """Look a station up by ID first, then (optionally) by name."""
    coord = index.get(key)
    if coord is None and name and name_index is not None:
        coord = name_index.get(name.strip().lower())
    return coord


def od_flows(
    trips: Iterable[Trip],
    index: Mapping[str, Coord],
    *,
    top: int = 100,
    min_trips: int = 1,
    name_index: Optional[Mapping[str, Coord]] = None,
) -> ODFlows:
    """
    Count trips per origin -> destination station pair and rank them.

    Parameters
    ----------
    trips : Iterable[Trip]
        Trip records. Pass a generator (e.g.
        :func:`~bikesharetorontobot.services.trip_service.iter_ridership`) to
        stream a full year without holding every trip in memory.
    index : Mapping[str, Coord]
        ``station ID -> (lat, lon)``, e.g. from :func:`coordinate_index`.
    top : int
        Keep only the ``top`` busiest pairs.
    min_trips : int
        Drop pairs with fewer trips than this.
    name_index : Mapping[str, Coord] or None
        Optional ``lower-cased name -> (lat, lon)`` fallback for trip station
        IDs that are missing from ``index`` (see :func:`station_name_index`).

    Returns
    -------
    ODFlows
        Ranked flows (busiest first, ties broken by station IDs) plus counts
        of trips read, resolved, skipped for missing coordinates, and
        excluded because start == destination.
    """
    counts: dict[tuple[str, str], int] = {}
    labels: dict[str, tuple[str, Coord]] = {}
    result = ODFlows()

    for trip in trips:
        result.total_trips += 1

        start_id = normalise_station_id(trip.start_station_id)
        end_id = normalise_station_id(trip.end_station_id)
        start_key = start_id or (trip.start_station_name or "").strip().lower()
        end_key = end_id or (trip.end_station_name or "").strip().lower()

        if not start_key or not end_key:
            result.skipped_trips += 1
            continue
        if start_key == end_key:
            result.same_station_trips += 1
            continue

        start_coord = _resolve_coord(
            start_key, trip.start_station_name, index, name_index
        )
        end_coord = _resolve_coord(
            end_key, trip.end_station_name, index, name_index
        )
        if start_coord is None or end_coord is None:
            result.skipped_trips += 1
            continue

        result.resolved_trips += 1
        counts[(start_key, end_key)] = counts.get((start_key, end_key), 0) + 1
        labels.setdefault(start_key, (trip.start_station_name or start_id, start_coord))
        labels.setdefault(end_key, (trip.end_station_name or end_id, end_coord))

    flows = [
        ODFlow(
            start_id=start_key,
            start_name=labels[start_key][0],
            end_id=end_key,
            end_name=labels[end_key][0],
            start_coord=labels[start_key][1],
            end_coord=labels[end_key][1],
            trips=count,
        )
        for (start_key, end_key), count in counts.items()
        if count >= min_trips
    ]
    flows.sort(key=lambda flow: (-flow.trips, flow.start_id, flow.end_id))
    result.flows = flows[:top]
    return result


# ── GeoJSON export ────────────────────────────────────────────────


def stations_to_geojson(stations: StationCollection) -> dict:
    """
    Build an RFC 7946 FeatureCollection of live stations (Point features).

    Coordinates are ``[lon, lat]`` as required by RFC 7946. Stations without
    coordinates are skipped.
    """
    features = []
    for station in _iter_stations(stations):
        if station.lat is None or station.lon is None:
            continue
        features.append({
            "type": "Feature",
            "id": station.station_id,
            "geometry": {"type": "Point", "coordinates": [station.lon, station.lat]},
            "properties": {
                "station_id": station.station_id,
                "name": station.name,
                "address": station.address,
                "capacity": station.capacity,
                "num_bikes_available": station.num_bikes_available,
                "num_mechanical": station.num_mechanical,
                "num_ebike": station.num_ebike,
                "num_bikes_disabled": station.num_bikes_disabled,
                "num_docks_available": station.num_docks_available,
                "num_docks_disabled": station.num_docks_disabled,
                "is_online": station.is_online,
                "is_charging_station": station.is_charging_station,
                "groups": list(station.groups),
                "status": station.status,
                "last_reported": station.last_reported,
                "bike_ratio": round(station.bike_ratio, 4),
                "dock_ratio": round(station.dock_ratio, 4),
                "ebike_ratio": round(station.ebike_ratio, 4),
            },
        })
    return {"type": "FeatureCollection", "features": features}


def od_flows_to_geojson(
    flows: Union[ODFlows, Iterable[ODFlow]],
    generated_at: Optional[str] = None,
) -> dict:
    """
    Build a FeatureCollection of OD flows as LineString features.

    Lines connect the two station coordinates directly (straight-line chords,
    not cycling routes). ``trips`` and ``distance_m`` are carried as feature
    properties. Pass ``generated_at`` to record a timestamp in a top-level
    ``metadata`` member.
    """
    flow_list = list(flows.flows) if isinstance(flows, ODFlows) else list(flows)
    features = [
        {
            "type": "Feature",
            "geometry": {
                "type": "LineString",
                "coordinates": [
                    [flow.start_coord[1], flow.start_coord[0]],
                    [flow.end_coord[1], flow.end_coord[0]],
                ],
            },
            "properties": {
                "from_id": flow.start_id,
                "from_name": flow.start_name,
                "to_id": flow.end_id,
                "to_name": flow.end_name,
                "trips": flow.trips,
                "distance_m": round(flow.distance_m, 1),
            },
        }
        for flow in flow_list
    ]
    collection: dict = {"type": "FeatureCollection", "features": features}
    if generated_at:
        collection["metadata"] = {"generated_at": generated_at}
    return collection


def write_geojson(collection: dict, path: Union[str, Path]) -> str:
    """Write a GeoJSON collection to ``path`` (UTF-8) and return the path."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(collection, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return str(target)


def load_stations_from_geojson(path: Union[str, Path]) -> dict[str, Station]:
    """
    Rebuild a station map from a GeoJSON file (e.g. ``stations export``).

    Point features are converted back into :class:`Station` objects so
    analyses can run offline against a saved snapshot (including stations
    that have since been retired). Coordinates come from the geometry;
    features without a Point geometry or a ``station_id`` property are
    skipped.
    """
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    stations: dict[str, Station] = {}
    features = data.get("features") if isinstance(data, dict) else None
    if not isinstance(features, list):
        return stations

    for feature in features:
        if not isinstance(feature, dict):
            continue
        geometry = feature.get("geometry") or {}
        if geometry.get("type") != "Point":
            continue
        coords = geometry.get("coordinates") or []
        if len(coords) < 2:
            continue
        properties = feature.get("properties") or {}
        station_id = normalise_station_id(properties.get("station_id"))
        if not station_id:
            continue
        row = dict(properties)
        row["station_id"] = station_id
        try:
            row["lon"] = float(coords[0])
            row["lat"] = float(coords[1])
        except (TypeError, ValueError):
            continue
        # ``stations export`` stores live status as ``is_online``; map it back
        # onto the GBFS flags so ``Station.is_online`` behaves as expected.
        if "is_online" in properties:
            online = bool(properties["is_online"])
            row.setdefault("is_installed", online)
            row.setdefault("is_renting", online)
            row.setdefault("is_returning", online)
        stations[station_id] = Station.from_dict(row)
    return stations
