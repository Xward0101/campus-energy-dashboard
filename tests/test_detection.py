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
    "building_name": ["Office Building", "Gym", "Dorm"],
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


# learn_baseline tests
# Five Wednesdays in a row, so one building-hour slot can have several readings.
FIVE_WEDNESDAYS = ["2026-09-02", "2026-09-09", "2026-09-16", "2026-09-23", "2026-09-30"]

#6
def test_learn_baseline_uses_median_not_mean():
    # 3am on five Wednesdays: four normal nights and one waste night
    readings = make_readings([(date, 3, "OFFICE") for date in FIVE_WEDNESDAYS])
    readings["kwh"] = [10.0, 10.0, 10.0, 10.0, 50.0]
    baseline = learn_baseline(mark_off_hours(readings, FAKE_BUILDINGS))
    # median is 10; the mean would be 18 and let the waste night raise "normal"
    assert baseline["normal_kwh"].tolist() == [10.0]

#7
def test_learn_baseline_keeps_weekday_and_weekend_separate():
    readings = make_readings([(WEDNESDAY, 3, "GYM"), (SATURDAY, 3, "GYM")])
    readings["kwh"] = [10.0, 30.0]
    baseline = learn_baseline(mark_off_hours(readings, FAKE_BUILDINGS))
    # two slots for the same building and hour: one weekday, one weekend
    assert len(baseline) == 2
    weekday = baseline[~baseline["is_weekend"]]["normal_kwh"].iloc[0]
    weekend = baseline[baseline["is_weekend"]]["normal_kwh"].iloc[0]
    assert weekday == 10.0
    assert weekend == 30.0

#8
def test_learn_baseline_columns():
    readings = make_readings([(WEDNESDAY, 3, "OFFICE"), (WEDNESDAY, 12, "GYM")])
    baseline = learn_baseline(mark_off_hours(readings, FAKE_BUILDINGS))
    # renamed to normal_kwh so it won't clash with kwh when merged back in flag_waste
    assert list(baseline.columns) == ["building_id", "is_weekend", "hour", "normal_kwh"]

#9
def test_learn_baseline_on_real_data():
    buildings = pd.read_csv("data/buildings.csv")
    readings = pd.read_csv("data/meter_readings.csv", parse_dates=["timestamp"])
    baseline = learn_baseline(mark_off_hours(readings, buildings))
    # 10 buildings x 2 (weekday or weekend) x 24 hours
    assert len(baseline) == 480
    # every slot has a value
    assert baseline["normal_kwh"].notna().all()


# flag_waste tests
def make_baseline(building, is_weekend, hour, normal_kwh):
    """A one-slot baseline, written by hand so these tests don't depend on learn_baseline."""
    return pd.DataFrame({
        "building_id": [building],
        "is_weekend": [is_weekend],
        "hour": [hour],
        "normal_kwh": [normal_kwh],
    })

#10
def test_flag_waste_flags_off_hours_spike_and_counts_extra():
    readings = make_readings([(WEDNESDAY, 3, "OFFICE")])   # 3am, office is closed
    readings["kwh"] = [30.0]
    marked = mark_off_hours(readings, FAKE_BUILDINGS)
    flagged = flag_waste(marked, make_baseline("OFFICE", False, 3, 10.0))
    assert flagged["is_waste"].tolist() == [True]
    # only the amount above normal counts as waste: 30 - 10
    assert flagged["extra_kwh"].tolist() == [20.0]

#11
def test_flag_waste_ignores_spike_during_open_hours():
    readings = make_readings([(WEDNESDAY, 12, "OFFICE")])  # noon, office is open
    readings["kwh"] = [100.0]
    marked = mark_off_hours(readings, FAKE_BUILDINGS)
    flagged = flag_waste(marked, make_baseline("OFFICE", False, 12, 10.0))
    # busy during open hours is normal use, not waste
    assert flagged["is_waste"].tolist() == [False]
    assert flagged["extra_kwh"].tolist() == [0.0]

#12
def test_flag_waste_uses_multiplier_threshold():
    # same closed slot on two Wednesdays, normal is 10
    readings = make_readings([("2026-09-02", 3, "OFFICE"), ("2026-09-09", 3, "OFFICE")])
    readings["kwh"] = [12.0, 13.0]   # 1.2x normal, then 1.3x normal
    marked = mark_off_hours(readings, FAKE_BUILDINGS)
    flagged = flag_waste(marked, make_baseline("OFFICE", False, 3, 10.0))
    # 1.2x is under WASTE_MULTIPLIER (1.25), 1.3x is over it
    assert flagged["is_waste"].tolist() == [False, True]
    assert flagged["extra_kwh"].tolist() == pytest.approx([0.0, 3.0])

#13
def test_flag_waste_columns_and_rows():
    readings = make_readings([(WEDNESDAY, 3, "OFFICE"), (WEDNESDAY, 12, "OFFICE")])
    marked = mark_off_hours(readings, FAKE_BUILDINGS)
    baseline = learn_baseline(marked)
    flagged = flag_waste(marked, baseline)
    assert len(flagged) == len(marked)
    assert list(flagged.columns) == [
        "timestamp", "building_id", "kwh", "hour", "is_weekend", "off_hours",
        "normal_kwh", "is_waste", "extra_kwh",
    ]

#14
def test_flag_waste_against_answer_key():
    # The answer key is allowed here in tests, never in the app.
    buildings = pd.read_csv("data/buildings.csv")
    readings = pd.read_csv("data/meter_readings.csv", parse_dates=["timestamp"])
    marked = mark_off_hours(readings, buildings)
    flagged = flag_waste(marked, learn_baseline(marked))

    planted = pd.read_csv("data/planted_waste_hourly.csv", parse_dates=["timestamp"])
    planted = planted.merge(flagged, on=["timestamp", "building_id"], how="left")

    # 1. catches most planted waste hours overall (currently about 68%)
    assert planted["is_waste"].mean() >= 0.6
    # 2. catches nearly all of every event except E3, the slow overnight drift
    caught_by_event = planted.groupby("event_id")["is_waste"].mean()
    for event in ["E1", "E2", "E4", "E5", "E6"]:
        assert caught_by_event[event] >= 0.9, f"{event} only {caught_by_event[event]:.0%} caught"
    # 3. buildings with no planted waste and no off-hours stay clean
    waste_hours = flagged.groupby("building_id")["is_waste"].sum()
    for building in ["B04", "B05", "B08"]:
        assert waste_hours[building] == 0
    # 4. few false alarms: at least 90% of flagged hours are real planted waste
    #    (currently about 93%)
    flagged_hours = flagged[flagged["is_waste"]][["timestamp", "building_id"]]
    real = flagged_hours.merge(planted[["timestamp", "building_id"]], on=["timestamp", "building_id"])
    assert len(real) / len(flagged_hours) >= 0.9


# rank_by_cost tests
def make_flagged(rows):
    """A small flagged table with only the columns rank_by_cost uses.
    rows: list of (building_id, is_waste, extra_kwh)."""
    return pd.DataFrame({
        "building_id": [building for building, _, _ in rows],
        "is_waste": [is_waste for _, is_waste, _ in rows],
        "extra_kwh": [extra for _, _, extra in rows],
    })

#15
def test_rank_by_cost_totals_hours_kwh_and_cost():
    flagged = make_flagged([
        ("OFFICE", True, 20.0),
        ("OFFICE", True, 10.0),
        ("OFFICE", False, 0.0),
        ("GYM", True, 5.0),
        ("DORM", False, 0.0),
    ])
    ranking = rank_by_cost(flagged, FAKE_BUILDINGS, 0.20)
    office = ranking[ranking["building_id"] == "OFFICE"].iloc[0]
    assert office["waste_hours"] == 2          # two True rows
    assert office["extra_kwh"] == 30.0         # 20 + 10
    assert office["cost"] == pytest.approx(6.0)  # 30 kWh x $0.20
    assert office["building_name"] == "Office Building"

#16
def test_rank_by_cost_sorts_by_cost_not_hours():
    flagged = make_flagged([
        ("GYM", True, 1.0),     # GYM: 3 waste hours, but only 3 kWh
        ("GYM", True, 1.0),
        ("GYM", True, 1.0),
        ("OFFICE", True, 50.0),  # OFFICE: 1 waste hour, 50 kWh
        ("DORM", False, 0.0),
    ])
    ranking = rank_by_cost(flagged, FAKE_BUILDINGS, 0.20)
    # fewer hours but more money ranks first, since staff act on cost
    assert ranking["building_id"].tolist() == ["OFFICE", "GYM", "DORM"]

#17
def test_rank_by_cost_rate_scales_cost():
    flagged = make_flagged([("OFFICE", True, 30.0), ("GYM", True, 10.0)])
    cheap = rank_by_cost(flagged, FAKE_BUILDINGS, 0.10)
    pricey = rank_by_cost(flagged, FAKE_BUILDINGS, 0.20)
    # doubling the rate doubles every cost and doesn't change the order
    assert pricey["cost"].tolist() == pytest.approx([c * 2 for c in cheap["cost"]])
    assert pricey["building_id"].tolist() == cheap["building_id"].tolist()

#18
def test_rank_by_cost_columns_and_keeps_zero_waste_buildings():
    flagged = make_flagged([("OFFICE", True, 30.0), ("DORM", False, 0.0)])
    ranking = rank_by_cost(flagged, FAKE_BUILDINGS, 0.20)
    assert list(ranking.columns) == ["building_id", "building_name", "waste_hours", "extra_kwh", "cost"]
    # DORM had no waste but still appears with $0, so staff can see it was checked
    dorm = ranking[ranking["building_id"] == "DORM"].iloc[0]
    assert dorm["waste_hours"] == 0
    assert dorm["cost"] == 0


# run_detection tests
#19
def test_run_detection_on_real_data():
    buildings = pd.read_csv("data/buildings.csv")
    readings = pd.read_csv("data/meter_readings.csv", parse_dates=["timestamp"])
    flagged, ranking = run_detection(readings, buildings, 0.30)  # California commercial average
    # flagged keeps every reading for the heat map
    assert len(flagged) == len(readings)
    # one ranking row per building, every building included
    assert sorted(ranking["building_id"]) == sorted(buildings["building_id"])
    # Kensington Hall (three weekends left running) costs the most
    assert ranking["building_id"].iloc[0] == "B09"
    # residence halls have no off-hours, so no waste cost
    assert ranking.set_index("building_id").loc[["B04", "B05"], "cost"].sum() == 0
    # the caller's table wasn't changed
    assert list(readings.columns) == ["timestamp", "building_id", "kwh"]


# daily_waste tests
def make_hourly_waste(rows):
    """Build a small flagged table with only what daily_waste needs.
    rows: list of (date, hour, building_id, extra_kwh)."""
    return pd.DataFrame({
        "timestamp": [pd.Timestamp(f"{date} {hour:02d}:00") for date, hour, _, _ in rows],
        "building_id": [building for _, _, building, _ in rows],
        "extra_kwh": [extra for _, _, _, extra in rows],
    })

WED_DATE = pd.Timestamp(WEDNESDAY).date()
SAT_DATE = pd.Timestamp(SATURDAY).date()

#20
def test_daily_waste_adds_up_hours_in_a_day_and_applies_rate():
    flagged = make_hourly_waste([
        (WEDNESDAY, 2, "OFFICE", 20.0),
        (WEDNESDAY, 3, "OFFICE", 10.0),
        (WEDNESDAY, 12, "OFFICE", 0.0),   # open hour, no waste
    ])
    heat = daily_waste(flagged, 0.20)
    # (20 + 10 + 0) kWh x $0.20 = $6 in one cell
    assert heat.loc["OFFICE", WED_DATE] == pytest.approx(6.0)

#21
def test_daily_waste_one_row_per_building_one_column_per_day():
    flagged = make_hourly_waste([
        (WEDNESDAY, 2, "OFFICE", 10.0),
        (SATURDAY, 2, "OFFICE", 5.0),
        (WEDNESDAY, 2, "GYM", 0.0),
    ])
    heat = daily_waste(flagged, 1.0)
    assert sorted(heat.index) == ["GYM", "OFFICE"]
    assert list(heat.columns) == [WED_DATE, SAT_DATE]
    # different days stay in different cells
    assert heat.loc["OFFICE", WED_DATE] == pytest.approx(10.0)
    assert heat.loc["OFFICE", SAT_DATE] == pytest.approx(5.0)

#22
def test_daily_waste_fills_empty_cells_with_zero():
    flagged = make_hourly_waste([
        (WEDNESDAY, 2, "OFFICE", 10.0),
        (SATURDAY, 2, "GYM", 4.0),
    ])
    heat = daily_waste(flagged, 1.0)
    # GYM has no reading on Wednesday and OFFICE none on Saturday: $0, not blank
    assert heat.loc["GYM", WED_DATE] == 0
    assert heat.loc["OFFICE", SAT_DATE] == 0
    assert not heat.isna().any().any()

#23
def test_daily_waste_on_real_data_matches_ranking_total():
    buildings = pd.read_csv("data/buildings.csv")
    readings = pd.read_csv("data/meter_readings.csv", parse_dates=["timestamp"])
    flagged, ranking = run_detection(readings, buildings, 0.30)
    columns_before = list(flagged.columns)
    heat = daily_waste(flagged, 0.30)
    # 10 buildings x 84 days (12 weeks)
    assert heat.shape == (10, 84)
    # every wasted dollar lands in exactly one building-day cell
    assert heat.values.sum() == pytest.approx(ranking["cost"].sum())
    # the caller's flagged table wasn't changed
    assert list(flagged.columns) == columns_before
