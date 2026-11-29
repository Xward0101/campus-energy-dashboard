"""Tests for generate_data.py. Run with:  python -m pytest"""

import numpy as np
import pandas as pd
import pytest

import generate_data as gd


@pytest.fixture(scope="module")
def data():
    return gd.generate(seed=42)


def test_same_seed_gives_identical_data():
    a = gd.generate(seed=1)
    b = gd.generate(seed=1)
    for name in a:
        pd.testing.assert_frame_equal(a[name], b[name])


def test_different_seed_gives_different_data():
    a = gd.generate(seed=1)["meter_readings"]
    b = gd.generate(seed=2)["meter_readings"]
    assert not a["kwh"].equals(b["kwh"])


def test_one_reading_per_building_per_hour(data):
    m = data["meter_readings"]
    assert len(m) == 10 * 12 * 7 * 24
    assert not m.duplicated(["timestamp", "building_id"]).any()
    assert m["kwh"].notna().all()
    assert (m["kwh"] > 0).all()


def test_waste_in_meters_matches_answer_key(data):
    """meter_readings minus the no-waste version should equal the hourly answer key exactly."""
    m = data["meter_readings"].set_index(["timestamp", "building_id"])["kwh"]
    clean = data["meter_readings_no_waste"].set_index(["timestamp", "building_id"])["kwh"]
    diff = (m - clean).round(2)
    diff = diff[diff.abs() > 0.001]

    truth = data["planted_waste_hourly"].set_index(["timestamp", "building_id"])["extra_kwh"]
    assert set(diff.index) == set(truth.index)
    assert np.allclose(diff.loc[truth.index].to_numpy(), truth.to_numpy(), atol=0.02)


def test_waste_only_happens_outside_normal_hours(data):
    hourly = data["planted_waste_hourly"].merge(data["buildings"], on="building_id")
    weekend = gd.is_schedule_weekend(pd.DatetimeIndex(hourly["timestamp"]))
    hour = hourly["timestamp"].dt.hour
    during_open_hours = (
        ~weekend
        & (hour >= hourly["open_hour"])
        & (hour < hourly["close_hour"])
    )
    closed_weekend_building = hourly["weekend_factor"] == 0
    # Either outside weekday hours, or on a weekend at a building that is closed weekends.
    assert (~during_open_hours | (weekend & closed_weekend_building)).all()


def test_control_buildings_have_no_waste(data):
    wasted = set(data["planted_waste_hourly"]["building_id"])
    assert wasted.isdisjoint({"B01", "B04", "B05", "B08"})


def test_event_summary_totals_match_hourly(data):
    ev = data["planted_waste_events"].set_index("event_id")
    by_event = data["planted_waste_hourly"].groupby("event_id")["extra_kwh"].agg(["sum", "count"])
    assert np.allclose(ev["total_extra_kwh"], by_event["sum"].round(2), atol=0.05)
    assert (ev["hours_affected"] == by_event["count"]).all()


def test_solar_is_zero_at_night_and_within_capacity(data):
    s = data["solar_production"]
    night = s["timestamp"].dt.hour.isin([0, 1, 2, 3, 4, 22, 23])
    assert (s.loc[night, "solar_kwh"] == 0).all()
    assert s["solar_kwh"].max() <= gd.SOLAR_CAPACITY_KW
    assert s["solar_kwh"].max() > 0


def test_messy_file_contains_every_listed_problem(data):
    messy = data["messy_meter_readings"]
    issues = data["messy_issues"]
    row_issues = issues[issues["csv_line"].notna()]
    for _, row in row_issues.iterrows():
        line = messy.iloc[int(row["csv_line"]) - 2]
        assert line["building_id"] == row["building_id"]
        assert line["timestamp"] == row["timestamp"]

    counts = issues["issue"].value_counts()
    assert counts["missing_hour"] == 16
    assert counts["negative_reading"] == 3
    assert counts["duplicate_row"] == 2
    assert counts["unknown_building"] == 4
    assert messy.duplicated().sum() == 2


def test_broken_files_written(tmp_path, data):
    gd.write_all(data, tmp_path)
    assert (tmp_path / "broken_empty.csv").stat().st_size == 0
    assert len(pd.read_csv(tmp_path / "broken_header_only.csv")) == 0
    assert "kwh" not in pd.read_csv(tmp_path / "broken_wrong_columns.csv").columns
