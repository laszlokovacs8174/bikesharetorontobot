"""Tests for bikesharetorontobot.services.geo_service."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from bikesharetorontobot.models.station import Station
from bikesharetorontobot.models.trip import Trip
from bikesharetorontobot.services.geo_service import (
    EARTH_RADIUS_M,
    ODFlow,
    ODFlows,
    coordinate_index,
    haversine_metres,
    load_coordinate_index,
    load_stations_from_geojson,
    nearest_stations,
    normalise_station_id,
    od_flows,
    od_flows_to_geojson,
    station_name_index,
    stations_to_geojson,
    write_geojson,
)

UNION = (43.6453, -79.3806)
SPADINA = (43.6675, -79.4036)
YORKVILLE = (43.6712, -79.3905)


def _station(
    station_id: str = "7000",
    name: str = "Union Station",
    lat: float | None = UNION[0],
    lon: float | None = UNION[1],
    **overrides,
) -> Station:
    base = dict(
        station_id=station_id,
        name=name,
        lat=lat,
        lon=lon,
        capacity=20,
        num_bikes_available=10,
        num_docks_available=10,
        is_installed=True,
        is_renting=True,
    )
    base.update(overrides)
    return Station(**base)


def _three_stations() -> dict[str, Station]:
    return {
        "7000": _station("7000", "Union Station", *UNION),
        "7001": _station("7001", "Spadina Station", *SPADINA),
        "7002": _station("7002", "Yorkville Village", *YORKVILLE),
    }


def _trip(
    start_id: int | None = 7000,
    end_id: int | None = 7001,
    start_name: str = "Union Station",
    end_name: str = "Spadina Station",
) -> Trip:
    return Trip(
        trip_id=1,
        start_station_id=start_id,
        end_station_id=end_id,
        start_station_name=start_name,
        end_station_name=end_name,
    )


class TestHaversine:
    """Spherical great-circle distances in metres."""

    def test_same_point_is_zero(self) -> None:
        assert haversine_metres(*UNION, *UNION) == 0.0

    def test_one_degree_of_latitude(self) -> None:
        """1° of latitude is ~111.2 km on a sphere of the mean Earth radius."""
        expected = EARTH_RADIUS_M * 3.141592653589793 / 180
        assert haversine_metres(0.0, 0.0, 1.0, 0.0) == pytest.approx(expected)

    def test_symmetry(self) -> None:
        assert haversine_metres(*UNION, *SPADINA) == pytest.approx(
            haversine_metres(*SPADINA, *UNION)
        )

    def test_union_to_spadina(self) -> None:
        """Union Station -> Spadina Station is ~3.09 km as the crow flies."""
        assert haversine_metres(*UNION, *SPADINA) == pytest.approx(3085, rel=0.01)


class TestNormaliseStationId:
    """Trip CSV IDs (int, float and "7037.0") map onto GBFS string IDs."""

    @pytest.mark.parametrize(
        "value,expected",
        [
            ("7037", "7037"),
            ("7037.0", "7037"),
            (" 7037 ", "7037"),
            (7037, "7037"),
            (7037.0, "7037"),
            ("abc", "abc"),
        ],
    )
    def test_normalises(self, value, expected: str) -> None:
        assert normalise_station_id(value) == expected

    @pytest.mark.parametrize("value", [None, "", "   ", True, False])
    def test_empty_values(self, value) -> None:
        assert normalise_station_id(value) == ""

    def test_non_integral_float_is_kept(self) -> None:
        assert normalise_station_id(70.5) == "70.5"


class TestCoordinateIndex:
    def test_indexes_dict_and_iterable(self) -> None:
        stations = _three_stations()
        index = coordinate_index(stations)
        assert index["7000"] == UNION
        assert coordinate_index(list(stations.values())) == index

    def test_skips_stations_without_coordinates(self) -> None:
        stations = {
            "7000": _station(lat=None),
            "7001": _station("7001", "Spadina Station", *SPADINA),
        }
        assert coordinate_index(stations) == {"7001": SPADINA}

    def test_normalises_ids(self) -> None:
        stations = {"x": _station("7037.0")}
        assert "7037" in coordinate_index(stations)

    def test_name_index_is_lowercased(self) -> None:
        index = station_name_index({"7000": _station()})
        assert index["union station"] == UNION


class TestLoadCoordinateIndex:
    def test_reads_stations_export(self, tmp_path: Path) -> None:
        """A ``stations export`` file round-trips back into an index."""
        collection = stations_to_geojson(_three_stations())
        path = tmp_path / "stations.geojson"
        write_geojson(collection, path)

        index = load_coordinate_index(path)
        assert index["7000"] == pytest.approx(UNION)
        assert set(index) == {"7000", "7001", "7002"}

    def test_reads_flat_mapping(self, tmp_path: Path) -> None:
        path = tmp_path / "coords.json"
        path.write_text(json.dumps({"7000": [43.6453, -79.3806]}), encoding="utf-8")
        assert load_coordinate_index(path) == {"7000": UNION}

    def test_skips_non_point_features_and_bad_rows(self, tmp_path: Path) -> None:
        path = tmp_path / "mixed.geojson"
        path.write_text(
            json.dumps({
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "geometry": {"type": "LineString", "coordinates": [[0, 0], [1, 1]]},
                        "properties": {"station_id": "7000"},
                    },
                    {
                        "type": "Feature",
                        "geometry": {"type": "Point", "coordinates": [-79.38, 43.64]},
                        "properties": {"station_id": "7001"},
                    },
                    {"type": "Feature", "geometry": None, "properties": {"station_id": "7002"}},
                ],
            }),
            encoding="utf-8",
        )
        assert load_coordinate_index(path) == {"7001": (43.64, -79.38)}

    def test_non_dict_file_returns_empty(self, tmp_path: Path) -> None:
        path = tmp_path / "list.json"
        path.write_text("[1, 2, 3]", encoding="utf-8")
        assert load_coordinate_index(path) == {}


class TestNearestStations:
    def test_sorted_by_distance(self) -> None:
        results = nearest_stations(_three_stations(), *UNION)
        names = [station.name for station, _ in results]
        # Yorkville ("Station 2") is ~2.99 km from Union; Spadina is ~3.09 km.
        assert names == ["Union Station", "Yorkville Village", "Spadina Station"]
        distances = [distance for _, distance in results]
        assert distances == sorted(distances)

    def test_limit(self) -> None:
        results = nearest_stations(_three_stations(), *UNION, limit=2)
        assert len(results) == 2

    def test_max_radius(self) -> None:
        results = nearest_stations(_three_stations(), *UNION, max_radius_m=500)
        assert [station.name for station, _ in results] == ["Union Station"]

    def test_online_only(self) -> None:
        stations = {
            "7000": _station(is_installed=False, is_renting=False),
            "7001": _station("7001", "Spadina Station", *SPADINA),
        }
        results = nearest_stations(stations, *UNION, online_only=True)
        assert [station.station_id for station, _ in results] == ["7001"]

    def test_skips_stations_without_coordinates(self) -> None:
        stations = {"7000": _station(lat=None)}
        assert nearest_stations(stations, *UNION) == []

    def test_distance_value(self) -> None:
        station, distance = nearest_stations(_three_stations(), *UNION)[2]
        assert station.station_id == "7001"
        assert distance == pytest.approx(3085, rel=0.01)


class TestOdFlows:
    def test_counts_and_ranks(self) -> None:
        index = coordinate_index(_three_stations())
        trips = [
            _trip(7000, 7001),
            _trip(7000, 7001),
            _trip(7001, 7002, "Spadina Station", "Yorkville Village"),
        ]
        result = od_flows(trips, index)
        assert result.total_trips == 3
        assert result.resolved_trips == 3
        assert result.skipped_trips == 0
        assert result.same_station_trips == 0
        assert [(f.start_id, f.end_id, f.trips) for f in result.flows] == [
            ("7000", "7001", 2),
            ("7001", "7002", 1),
        ]
        assert result.flows[0].start_coord == UNION
        assert result.flows[0].distance_m == pytest.approx(3085, rel=0.01)

    def test_accepts_generator(self) -> None:
        index = coordinate_index(_three_stations())
        result = od_flows((t for t in [_trip(7000, 7001)]), index)
        assert result.resolved_trips == 1

    def test_same_station_excluded(self) -> None:
        index = coordinate_index(_three_stations())
        result = od_flows([_trip(7000, 7000, "Union Station", "Union Station")], index)
        assert result.flows == []
        assert result.same_station_trips == 1
        assert result.resolved_trips == 0

    def test_unresolved_ids_counted_as_skipped(self) -> None:
        index = coordinate_index(_three_stations())
        result = od_flows([_trip(9999, 7001)], index)
        assert result.flows == []
        assert result.skipped_trips == 1

    def test_empty_ids_are_skipped(self) -> None:
        index = coordinate_index(_three_stations())
        result = od_flows([_trip(None, 7001, "", "Spadina Station")], index)
        assert result.skipped_trips == 1

    def test_name_fallback_resolves_retired_id(self) -> None:
        stations = _three_stations()
        result = od_flows(
            [_trip(9999, 7001, "Union Station", "Spadina Station")],
            coordinate_index(stations),
            name_index=station_name_index(stations),
        )
        assert result.resolved_trips == 1
        assert result.flows[0].start_id == "9999"
        assert result.flows[0].start_coord == UNION

    def test_top_and_min_trips(self) -> None:
        index = coordinate_index(_three_stations())
        trips = [
            _trip(7000, 7001),
            _trip(7000, 7001),
            _trip(7001, 7002, "Spadina Station", "Yorkville Village"),
        ]
        assert len(od_flows(trips, index, top=1).flows) == 1
        assert [f.trips for f in od_flows(trips, index, min_trips=2).flows] == [2]

    def test_ties_break_on_station_ids(self) -> None:
        index = coordinate_index(_three_stations())
        trips = [
            _trip(7001, 7002, "Spadina Station", "Yorkville Village"),
            _trip(7000, 7001),
        ]
        flows = od_flows(trips, index).flows
        assert [(f.start_id, f.end_id) for f in flows] == [
            ("7000", "7001"),
            ("7001", "7002"),
        ]


class TestStationsToGeojson:
    def test_feature_collection_shape(self) -> None:
        collection = stations_to_geojson(_three_stations())
        assert collection["type"] == "FeatureCollection"
        assert len(collection["features"]) == 3
        feature = collection["features"][0]
        assert feature["type"] == "Feature"
        assert feature["id"] == "7000"
        properties = feature["properties"]
        assert properties["station_id"] == "7000"
        assert properties["name"] == "Union Station"
        assert properties["capacity"] == 20
        assert properties["is_online"] is True
        assert properties["groups"] == []

    def test_coordinates_are_lon_lat(self) -> None:
        feature = stations_to_geojson([_station()])["features"][0]
        lon, lat = feature["geometry"]["coordinates"]
        assert lon == UNION[1]
        assert lat == UNION[0]

    def test_skips_stations_without_coordinates(self) -> None:
        collection = stations_to_geojson({"7000": _station(lat=None)})
        assert collection["features"] == []

    def test_is_json_serialisable(self) -> None:
        json.dumps(stations_to_geojson(_three_stations()))


class TestOdFlowsToGeojson:
    def _flows(self) -> ODFlows:
        index = coordinate_index(_three_stations())
        return od_flows([_trip(7000, 7001), _trip(7000, 7001)], index)

    def test_linestring_features(self) -> None:
        collection = od_flows_to_geojson(self._flows())
        assert collection["type"] == "FeatureCollection"
        assert len(collection["features"]) == 1
        feature = collection["features"][0]
        assert feature["geometry"] == {
            "type": "LineString",
            "coordinates": [[-79.3806, 43.6453], [-79.4036, 43.6675]],
        }
        properties = feature["properties"]
        assert properties["from_id"] == "7000"
        assert properties["to_id"] == "7001"
        assert properties["trips"] == 2
        assert properties["distance_m"] == pytest.approx(3085, abs=1)
        assert "metadata" not in collection

    def test_accepts_plain_flow_list(self) -> None:
        flow = ODFlow(
            start_id="7000",
            start_name="Union Station",
            end_id="7001",
            end_name="Spadina Station",
            start_coord=UNION,
            end_coord=SPADINA,
            trips=1,
        )
        collection = od_flows_to_geojson([flow])
        assert len(collection["features"]) == 1

    def test_metadata_only_when_given(self) -> None:
        collection = od_flows_to_geojson(
            self._flows(), generated_at="2026-01-01T00:00:00+00:00"
        )
        assert collection["metadata"] == {"generated_at": "2026-01-01T00:00:00+00:00"}

    def test_empty_flows(self) -> None:
        assert od_flows_to_geojson(ODFlows())["features"] == []


class TestWriteGeojson:
    def test_writes_utf8_and_creates_parents(self, tmp_path: Path) -> None:
        path = tmp_path / "nested" / "out.geojson"
        written = write_geojson(stations_to_geojson(_three_stations()), path)
        assert written == str(path)
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["type"] == "FeatureCollection"
        assert len(data["features"]) == 3


class TestLoadStationsFromGeojson:
    def test_round_trip_from_export(self, tmp_path: Path) -> None:
        station = _station(
            "7000",
            "Union Station",
            *UNION,
            capacity=30,
            num_bikes_available=12,
            num_docks_available=17,
            is_installed=True,
            is_renting=True,
        )
        path = tmp_path / "stations.geojson"
        write_geojson(stations_to_geojson([station]), path)

        stations = load_stations_from_geojson(path)
        assert set(stations) == {"7000"}
        loaded = stations["7000"]
        assert loaded.name == "Union Station"
        assert loaded.capacity == 30
        assert loaded.num_bikes_available == 12
        assert loaded.num_docks_available == 17
        assert loaded.lat == pytest.approx(UNION[0])
        assert loaded.lon == pytest.approx(UNION[1])
        assert loaded.is_online is True

    def test_skips_non_point_and_bad_features(self, tmp_path: Path) -> None:
        path = tmp_path / "mixed.geojson"
        path.write_text(
            json.dumps({
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "geometry": {"type": "LineString", "coordinates": [[0, 0], [1, 1]]},
                        "properties": {"station_id": "7000"},
                    },
                    {
                        "type": "Feature",
                        "geometry": {"type": "Point", "coordinates": ["x", "y"]},
                        "properties": {"station_id": "7001"},
                    },
                    {
                        "type": "Feature",
                        "geometry": {"type": "Point", "coordinates": [-79.38, 43.64]},
                        "properties": {},
                    },
                    {
                        "type": "Feature",
                        "geometry": {"type": "Point", "coordinates": [-79.38, 43.64]},
                        "properties": {"station_id": "7002", "capacity": 15},
                    },
                ],
            }),
            encoding="utf-8",
        )
        stations = load_stations_from_geojson(path)
        assert set(stations) == {"7002"}
        assert stations["7002"].capacity == 15
