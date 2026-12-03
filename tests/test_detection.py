import pandas as pd
import pytest

from detection import *

# A tiny made-up campus so every answer can be checked by hand.
#   OFFICE: open 8-17, closed all weekend (weekend_factor 0)
#   GYM:    open 6-22, open on weekends too (weekend_factor 0.5)
#   DORM:   open 0-24, never closed
# base_kw is included on purpose, to check detection never copies it in.
FAKE_BUILDINGS = pd.DataFrame({
    "building_id": ["OFFICE", "GYM", "DORM"],
    "open_hour": [8, 6, 0],
    "close_hour": [17, 22, 24],
    "weekend_factor": [0.0, 0.5, 1.0],
    "base_kw": [25, 50, 60],
})

# 2026-09-02 is a Wednesday, 2026-09-05 is a Saturday.
WEDNESDAY = "2026-09-02"
SATURDAY = "2026-09-05"


def make_readings(rows):
    """Build a small readings table like validate() returns.
    rows: list of (date, hour, building_id)."""
    return pd.DataFrame({
        "timestamp": [pd.Timestamp(f"{date} {hour:02d}:00") for date, hour, _ in rows],
        "building_id": [building for _, _, building in rows],
        "kwh": [10.0] * len(rows),
    })


# mark_off_hours tests
#1
def test_mark_off_hours_weekday_uses_open_and_close():
    readings = make_readings([
        (WEDNESDAY, 3, "OFFICE"),   # before opening -> off
        (WEDNESDAY, 8, "OFFICE"),   # opening hour -> open
        (WEDNESDAY, 12, "OFFICE"),  # midday -> open
        (WEDNESDAY, 17, "OFFICE"),  # closing hour -> off
    ])
    marked = mark_off_hours(readings, FAKE_BUILDINGS)
    assert marked["off_hours"].tolist() == [True, False, False, True]

#2
def test_mark_off_hours_weekend_closed_only_when_factor_is_zero():
    readings = make_readings([
        (SATURDAY, 12, "OFFICE"),  # weekend_factor 0 -> off all day
        (SATURDAY, 12, "GYM"),     # weekend_factor 0.5 -> normal hours, open at noon
        (SATURDAY, 3, "GYM"),      # still closed overnight on weekends
    ])
    marked = mark_off_hours(readings, FAKE_BUILDINGS)
    assert marked["off_hours"].tolist() == [True, False, True]

#3
def test_mark_off_hours_residence_hall_never_off():
    readings = make_readings([
        (WEDNESDAY, 0, "DORM"),
        (WEDNESDAY, 3, "DORM"),
        (WEDNESDAY, 23, "DORM"),
        (SATURDAY, 3, "DORM"),
    ])
    marked = mark_off_hours(readings, FAKE_BUILDINGS)
    assert not marked["off_hours"].any()

#4
def test_mark_off_hours_columns_and_rows():
    readings = make_readings([(WEDNESDAY, 3, "OFFICE"), (SATURDAY, 12, "GYM")])
    marked = mark_off_hours(readings, FAKE_BUILDINGS)
    # same number of rows: the merge didn't add or lose any
    assert len(marked) == len(readings)
    # only the promised new columns; helper columns dropped, base_kw never brought in
    assert list(marked.columns) == ["timestamp", "building_id", "kwh", "hour", "is_weekend", "off_hours"]
    # the caller's table wasn't changed
    assert list(readings.columns) == ["timestamp", "building_id", "kwh"]

#5
def test_mark_off_hours_on_real_data():
    buildings = pd.read_csv("data/buildings.csv")
    readings = pd.read_csv("data/meter_readings.csv", parse_dates=["timestamp"])
    marked = mark_off_hours(readings, buildings)
    share_off = marked.groupby("building_id")["off_hours"].mean()
    # residence halls have no off-hours
    assert share_off["B04"] == 0
    assert share_off["B05"] == 0
    # Founders Hall (open 8-17, closed weekends) is closed the most
    assert share_off.idxmax() == "B03"
