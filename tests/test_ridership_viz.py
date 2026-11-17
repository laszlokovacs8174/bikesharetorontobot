"""Tests for the ridership charts HTML builder (no browser / data files)."""

from __future__ import annotations

from bikesharetorontobot.viz.ridership_viz import _build_html, generate_ridership_charts


def _html(unknown: list[int] | None = None, sampled: bool = False) -> str:
    return _build_html(
        chart_years=[2023, 2024],
        total_trips_data=[100, 200],
        members_data=[60, 120],
        casual_data=[40, 80],
        unknown_data=unknown if unknown is not None else [0, 0],
        avg_duration_data=[12.5, 13.0],
        sampled=sampled,
        sample_size=5000 if sampled else 0,
        failed_years=[],
    )


class TestBuildHtml:
    """Tests for the chart page template."""

    def test_table_has_one_row_per_year(self) -> None:
        html = _html()
        assert "<td><b>2023</b></td>" in html
        assert "<td><b>2024</b></td>" in html
        assert "avg" not in html.lower() or "min" in html

    def test_unknown_column_hidden_when_zero(self) -> None:
        html = _html(unknown=[0, 0])
        assert '<span class="unknown-badge">Unknown</span>' not in html
        assert "var unknownData = [0, 0];" in html

    def test_unknown_column_shown_when_present(self) -> None:
        html = _html(unknown=[5, 0])
        assert '<span class="unknown-badge">Unknown</span>' in html
        assert "var unknownData = [5, 0];" in html
        assert "<td>5.0%</td>" in html  # 5 / 100

    def test_percentages_are_based_on_total(self) -> None:
        html = _html(unknown=[10, 0])
        assert "<td>60.0%</td>" in html  # members
        assert "<td>40.0%</td>" in html  # casual
        assert "<td>10.0%</td>" in html  # unknown

    def test_sampling_banner_only_when_sampled(self) -> None:
        assert "deterministic sample" not in _html(sampled=False)
        assert "deterministic sample" in _html(sampled=True)
        assert "Total Trips in Sample per Year" in _html(sampled=True)
        assert "Total Trips per Year" in _html(sampled=False)


class TestGenerateChartsGuards:
    """Tests for early returns in generate_ridership_charts."""

    def test_empty_year_list_returns_empty_string(self, capsys) -> None:
        assert generate_ridership_charts(years=[]) == ""
        assert "No years selected" in capsys.readouterr().out


class TestGenerateCharts:
    """End-to-end chart generation with the loader patched."""

    def test_writes_html_for_requested_years(self, tmp_path, monkeypatch, capsys):
        import bikesharetorontobot.viz.ridership_viz as viz
        from bikesharetorontobot.models.trip import Trip

        def fake_load(year, max_rows=None):
            return [
                Trip(
                    trip_id=year * 1000 + i,
                    user_type="Member" if i % 2 else "Casual",
                    trip_duration_seconds=600,
                )
                for i in range(4)
            ]

        monkeypatch.setattr(viz, "load_ridership", fake_load)
        output = tmp_path / "charts.html"

        result = generate_ridership_charts(
            years=[2023, 2024],
            sample_size=10,
            output_path=str(output),
            open_in_browser=False,
        )

        assert result == str(output)
        html = output.read_text()
        assert "2023" in html and "2024" in html
        assert "var years = [2023, 2024];" in html
        assert "Ridership by Year" in html

    def test_returns_empty_string_when_no_year_loads(self, tmp_path, monkeypatch, capsys):
        import bikesharetorontobot.viz.ridership_viz as viz

        monkeypatch.setattr(viz, "load_ridership", lambda year, max_rows=None: [])

        result = generate_ridership_charts(
            years=[2014],
            sample_size=10,
            output_path=str(tmp_path / "charts.html"),
            open_in_browser=False,
        )

        assert result == ""
        assert "No ridership data" in capsys.readouterr().out
