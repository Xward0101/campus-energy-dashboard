"""Synthetic data generator for the Campus Energy Waste Dashboard.

Creates hourly electricity meter readings for a fictional campus
(Alder Creek University) with known, planted off-hours waste, so the
dashboard's detection can be tested against an answer key.

Outputs (written to the --out folder, default ./data):
    buildings.csv              building metadata and normal operating hours
    meter_readings.csv         clean hourly readings with planted waste (the demo file)
    planted_waste_events.csv   answer key, one row per planted waste event
    planted_waste_hourly.csv   answer key, one row per affected building-hour
    solar_production.csv       hourly campus solar output (for the stretch feature)
    messy_meter_readings.csv   small file full of data problems, for validation tests
    messy_issues.csv           answer key listing every problem planted in the messy file
    broken_empty.csv           zero-byte file
    broken_header_only.csv     correct header, no rows
    broken_wrong_columns.csv   readable CSV with the wrong column names

Usage:
    python generate_data.py                 # default seed 42, writes ./data
    python generate_data.py --seed 7 --out my_data

Everything is driven by one random seed, so the same seed always
produces identical files.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Campus setup
# ---------------------------------------------------------------------------

START_DATE = "2026-08-31"  # a Monday, first week of fall term
WEEKS = 12
DEFAULT_SEED = 42

# Days the campus runs on its weekend schedule even though they are weekdays.
HOLIDAYS = ["2026-09-07", "2026-10-12", "2026-10-13"]  # Labor Day, fall break

# Columns:
#   base_kw         overnight load when everything is working properly
#                   (fridges, servers, fume hoods, pool pumps, etc.)
#   peak_kw         typical load at the busiest point of an open day
#   open_hour       hour the building's normal day starts (0-23)
#   close_hour      hour the building's normal day ends (1-24)
#   weekend_factor  how busy weekends are compared to weekdays (0 = closed)
#   building_type   "academic", "residential", etc. Residential halls are
#                   occupied around the clock, so they have no off-hours.
BUILDINGS = pd.DataFrame(
    [
        ("B01", "Hartwell Library",            "library",     92000,  40, 180, 7, 23, 0.60),
        ("B02", "Sierra Science & Engineering", "lab",        118000, 220, 420, 7, 20, 0.25),
        ("B03", "Founders Hall",               "admin",       54000,  25, 140, 8, 17, 0.00),
        ("B04", "Cedar Residence Hall",        "residential", 76000,  60, 150, 0, 24, 1.00),
        ("B05", "Willow Residence Hall",       "residential", 61000,  48, 120, 0, 24, 1.00),
        ("B06", "Brennan Recreation Center",   "recreation",  83000,  50, 200, 6, 22, 0.80),
        ("B07", "Mercer Student Union",        "student_life", 70000, 45, 190, 7, 22, 0.50),
        ("B08", "Oakview Dining Commons",      "dining",      48000,  70, 260, 6, 21, 0.90),
        ("B09", "Kensington Hall",             "classroom",   88000,  20, 160, 7, 22, 0.00),
        ("B10", "Lindqvist Fine Arts Center",  "arts",        57000,  18, 110, 9, 21, 0.30),
    ],
    columns=[
        "building_id", "building_name", "building_type", "square_feet",
        "base_kw", "peak_kw", "open_hour", "close_hour", "weekend_factor",
    ],
)

SOLAR_CAPACITY_KW = 1200  # fictional onsite solar array


# ---------------------------------------------------------------------------
# Normal (no-waste) load
# ---------------------------------------------------------------------------

def make_timestamps(start: str = START_DATE, weeks: int = WEEKS) -> pd.DatetimeIndex:
    """Hourly timestamps covering the study period (local clock time, no DST shift)."""
    return pd.date_range(start=start, periods=weeks * 7 * 24, freq="h")


def daily_temperatures(days: pd.DatetimeIndex, rng: np.random.Generator) -> pd.Series:
    """Daily high temperature in F: warm late summer cooling into November."""
    progress = np.linspace(0, 1, len(days))
    trend = 88 - 26 * progress  # roughly 88F in early Sept down to 62F in late Nov
    noise = rng.normal(0, 4, len(days))
    return pd.Series(trend + noise, index=days.normalize())


def is_schedule_weekend(ts: pd.DatetimeIndex) -> np.ndarray:
    """True for Saturdays, Sundays, and campus holidays."""
    holidays = pd.to_datetime(HOLIDAYS)
    return (ts.day_of_week >= 5) | ts.normalize().isin(holidays)


def occupancy_shape(hours: np.ndarray, open_hour: int, close_hour: int) -> np.ndarray:
    """0-1 curve for how busy a non-residential building is at each hour.

    Ramps up over the first two open hours, holds near full through the
    middle of the day, and ramps down over the last two hours.
    """
    shape = np.zeros(len(hours), dtype=float)
    open_mask = (hours >= open_hour) & (hours < close_hour)
    since_open = hours - open_hour
    until_close = close_hour - hours
    ramp = np.minimum(np.minimum(since_open + 1, until_close) / 2.0, 1.0)
    shape[open_mask] = ramp[open_mask]
    # small midday bump
    midday = np.exp(-((hours - 13) ** 2) / 18)
    shape[open_mask] *= 0.85 + 0.15 * midday[open_mask]
    return shape


def residential_shape(hours: np.ndarray) -> np.ndarray:
    """0-1 curve for a residence hall: quiet overnight, morning bump, evening peak."""
    profile = {
        0: 0.55, 1: 0.40, 2: 0.30, 3: 0.25, 4: 0.25, 5: 0.28, 6: 0.40, 7: 0.65,
        8: 0.70, 9: 0.55, 10: 0.45, 11: 0.42, 12: 0.45, 13: 0.45, 14: 0.45,
        15: 0.50, 16: 0.60, 17: 0.75, 18: 0.85, 19: 0.95, 20: 1.00, 21: 1.00,
        22: 0.95, 23: 0.80,
    }
    return np.array([profile[h] for h in hours])


def normal_load(
    building: pd.Series,
    ts: pd.DatetimeIndex,
    temps: pd.Series,
    rng: np.random.Generator,
) -> np.ndarray:
    """Hourly kWh for one building with no waste (1 hour at X kW = X kWh)."""
    hours = ts.hour.to_numpy()
    weekend = is_schedule_weekend(ts)
    span = building.peak_kw - building.base_kw

    if building.building_type == "residential":
        shape = residential_shape(hours)
        # weekends: later mornings, a bit busier midday
        shape = np.where(weekend & (hours >= 7) & (hours <= 10), shape * 0.8, shape)
        shape = np.where(weekend & (hours >= 11) & (hours <= 16), shape * 1.15, shape)
    else:
        shape = occupancy_shape(hours, building.open_hour, building.close_hour)
        shape = np.where(weekend, shape * building.weekend_factor, shape)

    load = building.base_kw + span * shape

    # Cooling: hot days add load, mostly while the building is in use.
    day_temp = temps.reindex(ts.normalize()).to_numpy()
    cooling = np.clip(day_temp - 72, 0, None) * 0.012 * span
    load = load + cooling * (0.25 + 0.75 * shape)

    # Meter noise (about 4 percent) so no two weeks look identical.
    load = load * rng.lognormal(mean=0.0, sigma=0.04, size=len(load))
    return np.round(load, 2)


# ---------------------------------------------------------------------------
# Planted waste (the answer key)
# ---------------------------------------------------------------------------

def planted_waste_events(rng: np.random.Generator) -> list[dict]:
    """Define the waste events. Each has a function that returns extra kWh per hour.

    Four buildings (B01, B04, B05, B08) get no waste. They are controls:
    anything flagged there is a false positive.
    """
    start = pd.Timestamp(START_DATE)

    def night(hours, first, last):
        """Hours in an overnight window like 22-06 (wraps past midnight)."""
        if first > last:
            return (hours >= first) | (hours < last)
        return (hours >= first) & (hours < last)

    # Four random nights in the second half of term for the kiln event.
    kiln_days = sorted(
        rng.choice(np.arange(35, 84), size=4, replace=False).tolist()
    )
    kiln_dates = [start + pd.Timedelta(days=int(d)) for d in kiln_days]

    events = [
        dict(
            event_id="E1",
            building_id="B03",
            waste_type="HVAC schedule stuck on",
            difficulty="easy",
            description="Building automation schedule failed; HVAC ran all night on weeknights for two weeks.",
            start=start + pd.Timedelta(days=14),
            end=start + pd.Timedelta(days=26),  # exclusive
            selector=lambda ts: (ts.day_of_week < 5) & night(ts.hour, 18, 7),
            extra_kw=lambda ts: np.full(len(ts), 70.0),
        ),
        dict(
            event_id="E2",
            building_id="B09",
            waste_type="Weekend lights and HVAC left on",
            difficulty="easy",
            description="Classroom building left running all day on three consecutive weekends.",
            start=start + pd.Timedelta(days=33),  # Sat Oct 3
            end=start + pd.Timedelta(days=49),
            selector=lambda ts: ts.day_of_week >= 5,
            extra_kw=lambda ts: np.full(len(ts), 80.0),
        ),
        dict(
            event_id="E3",
            building_id="B02",
            waste_type="Overnight equipment drift",
            difficulty="hard",
            description="Lab equipment left on overnight, growing from small to large over five weeks.",
            start=start + pd.Timedelta(days=49),
            end=start + pd.Timedelta(days=84),
            selector=lambda ts: night(ts.hour, 22, 6),
            extra_kw=lambda ts: np.interp(
                (ts - (start + pd.Timedelta(days=49))) / pd.Timedelta(days=35),
                [0, 1], [10, 90],
            ),
        ),
        dict(
            event_id="E4",
            building_id="B10",
            waste_type="Kiln left on overnight",
            difficulty="medium",
            description="Ceramics kiln left running on four separate nights (1am to 5am).",
            start=kiln_dates[0],
            end=kiln_dates[-1] + pd.Timedelta(days=1),
            selector=lambda ts: ts.normalize().isin(kiln_dates) & (ts.hour >= 1) & (ts.hour < 5),
            extra_kw=lambda ts: np.full(len(ts), 60.0),
        ),
        dict(
            event_id="E5",
            building_id="B06",
            waste_type="Pool lights and heater left on",
            difficulty="medium",
            description="Pool area lights and heater ran overnight for ten nights in a row.",
            start=start + pd.Timedelta(days=63),
            end=start + pd.Timedelta(days=73),
            selector=lambda ts: night(ts.hour, 23, 5),
            extra_kw=lambda ts: np.full(len(ts), 45.0),
        ),
        dict(
            event_id="E6",
            building_id="B07",
            waste_type="Small overnight load",
            difficulty="hard",
            description="A few display screens and an air handler left on overnight for two weeks; small relative to the building.",
            start=start + pd.Timedelta(days=21),
            end=start + pd.Timedelta(days=35),
            selector=lambda ts: night(ts.hour, 23, 6),
            extra_kw=lambda ts: np.full(len(ts), 15.0),
        ),
    ]
    return events


def apply_waste(
    meters: pd.DataFrame, events: list[dict], rng: np.random.Generator
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Add each event's extra load to the meter data.

    Returns (meters_with_waste, events_summary, hourly_truth).
    """
    meters = meters.copy()
    hourly_rows = []
    summary_rows = []

    for ev in events:
        in_building = meters["building_id"] == ev["building_id"]
        in_window = (meters["timestamp"] >= ev["start"]) & (meters["timestamp"] < ev["end"])
        candidates = meters.loc[in_building & in_window]
        ts = pd.DatetimeIndex(candidates["timestamp"])
        hit = np.asarray(ev["selector"](ts))
        idx = candidates.index[hit]
        hit_ts = ts[hit]

        extra = np.asarray(ev["extra_kw"](hit_ts), dtype=float)
        extra = extra * rng.lognormal(0.0, 0.05, size=len(extra))  # a little wobble
        extra = np.round(extra, 2)
        meters.loc[idx, "kwh"] = np.round(meters.loc[idx, "kwh"].to_numpy() + extra, 2)

        hourly_rows.append(pd.DataFrame({
            "timestamp": hit_ts,
            "building_id": ev["building_id"],
            "event_id": ev["event_id"],
            "extra_kwh": extra,
        }))
        summary_rows.append({
            "event_id": ev["event_id"],
            "building_id": ev["building_id"],
            "waste_type": ev["waste_type"],
            "difficulty": ev["difficulty"],
            "first_hour": hit_ts.min(),
            "last_hour": hit_ts.max(),
            "hours_affected": len(hit_ts),
            "total_extra_kwh": round(float(extra.sum()), 2),
            "description": ev["description"],
        })

    hourly = pd.concat(hourly_rows, ignore_index=True).sort_values(
        ["building_id", "timestamp"]
    ).reset_index(drop=True)
    summary = pd.DataFrame(summary_rows)
    return meters, summary, hourly


# ---------------------------------------------------------------------------
# Solar (stretch feature)
# ---------------------------------------------------------------------------

def solar_production(ts: pd.DatetimeIndex, rng: np.random.Generator) -> pd.DataFrame:
    """Hourly campus solar output in kWh. Shorter days and more clouds later in fall."""
    days = ts.normalize().unique()
    progress = np.linspace(0, 1, len(days))
    day_length = 13.0 - 3.0 * progress  # hours of usable sun
    # mostly clear; cloudy days get more common as fall goes on
    cloudy = rng.random(len(days)) < (0.08 + 0.25 * progress)
    clearness = np.where(cloudy, rng.uniform(0.2, 0.6, len(days)), rng.uniform(0.85, 1.0, len(days)))
    per_day = pd.DataFrame({"day_length": day_length, "clearness": clearness}, index=days)

    info = per_day.reindex(ts.normalize())
    solar_noon = 13.0  # clock time during daylight saving
    hour_mid = ts.hour.to_numpy() + 0.5
    sunrise = solar_noon - info["day_length"].to_numpy() / 2
    angle = np.pi * (hour_mid - sunrise) / info["day_length"].to_numpy()
    curve = np.clip(np.sin(angle), 0, None)
    curve[(angle < 0) | (angle > np.pi)] = 0
    kwh = SOLAR_CAPACITY_KW * 0.8 * curve * info["clearness"].to_numpy()
    return pd.DataFrame({"timestamp": ts, "solar_kwh": np.round(kwh, 2)})


# ---------------------------------------------------------------------------
# Messy file for validation testing
# ---------------------------------------------------------------------------

def make_messy_file(
    meters: pd.DataFrame, rng: np.random.Generator
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Take two weeks of three buildings and break it in known ways.

    Returns (messy_rows_as_strings, issues_answer_key).
    The issues file lists the CSV line number (header is line 1) for
    row-level problems, and the expected building/hour for missing hours.
    """
    start = pd.Timestamp(START_DATE) + pd.Timedelta(days=21)
    end = start + pd.Timedelta(days=14)
    keep = meters["building_id"].isin(["B01", "B03", "B09"]) & (
        (meters["timestamp"] >= start) & (meters["timestamp"] < end)
    )
    df = meters.loc[keep].copy()
    df["timestamp"] = df["timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S")
    df["kwh"] = df["kwh"].map(lambda v: f"{v:.2f}")
    df = df.astype(str).reset_index(drop=True)
    df["_issue"] = ""
    df["_detail"] = ""

    missing = []

    # 1. A six-hour outage for B03 (rows removed entirely).
    gap_start = start + pd.Timedelta(days=4, hours=2)
    gap_ts = [(gap_start + pd.Timedelta(hours=h)).strftime("%Y-%m-%d %H:%M:%S") for h in range(6)]
    gap_mask = (df["building_id"] == "B03") & df["timestamp"].isin(gap_ts)
    for t in gap_ts:
        missing.append(("missing_hour", "B03", t, "six-hour meter outage"))
    df = df.loc[~gap_mask].reset_index(drop=True)

    # 2. Ten scattered single missing hours.
    drop_idx = rng.choice(df.index, size=10, replace=False)
    for i in drop_idx:
        missing.append(("missing_hour", df.at[i, "building_id"], df.at[i, "timestamp"], "single dropped reading"))
    df = df.drop(index=drop_idx).reset_index(drop=True)

    # Row-level corruptions. Pick distinct rows so issues don't overlap.
    pool = list(rng.permutation(df.index))

    def take(n):
        return [pool.pop() for _ in range(n)]

    for i in take(3):
        df.at[i, "kwh"] = f"{-float(df.at[i, 'kwh']):.2f}"
        df.at[i, "_issue"], df.at[i, "_detail"] = "negative_reading", "kWh below zero"
    for i, val in zip(take(2), ["48250.00", "99999.00"]):
        df.at[i, "kwh"] = val
        df.at[i, "_issue"], df.at[i, "_detail"] = "impossible_reading", "far above any building's capacity"
    for i in take(3):
        df.at[i, "kwh"] = ""
        df.at[i, "_issue"], df.at[i, "_detail"] = "blank_reading", "kWh cell is empty"
    for i, val in zip(take(2), ["ERR", "n/a"]):
        df.at[i, "kwh"] = val
        df.at[i, "_issue"], df.at[i, "_detail"] = "non_numeric_reading", f"kWh is the text '{val}'"
    for i, val in zip(take(2), ["2026-13-45 25:00:00", "yesterday"]):
        df.at[i, "timestamp"] = val
        df.at[i, "_issue"], df.at[i, "_detail"] = "malformed_timestamp", f"timestamp '{val}' cannot be parsed"
    for i, val in zip(take(3), ["B99", "B11", "Kensington"]):
        df.at[i, "building_id"] = val
        df.at[i, "_issue"], df.at[i, "_detail"] = "unknown_building", f"building_id '{val}' is not in buildings.csv"
    for i in take(1):
        df.at[i, "building_id"] = " b09"
        df.at[i, "_issue"], df.at[i, "_detail"] = "unknown_building", "building_id ' b09' has a space and lowercase; fixable by trimming and uppercasing"

    # Exact duplicate rows (same building, same hour, same value).
    dup_src = take(2)
    dups = df.loc[dup_src].copy()
    dups["_issue"], dups["_detail"] = "duplicate_row", "exact copy of another row"
    df = pd.concat([df, dups], ignore_index=True)

    # Shuffle a little so the file isn't perfectly sorted (real exports often aren't).
    df = df.sample(frac=1.0, random_state=int(rng.integers(0, 2**31 - 1))).reset_index(drop=True)
    df = df.sort_values(["building_id", "timestamp"], kind="stable").reset_index(drop=True)

    issues = df.loc[df["_issue"] != "", ["timestamp", "building_id", "kwh", "_issue", "_detail"]].copy()
    issues.insert(0, "csv_line", issues.index + 2)  # +1 for header, +1 for 1-based lines
    issues = issues.rename(columns={"_issue": "issue", "_detail": "detail"})
    missing_df = pd.DataFrame(missing, columns=["issue", "building_id", "timestamp", "detail"])
    missing_df["csv_line"] = pd.NA
    missing_df["kwh"] = ""
    issues = pd.concat([issues, missing_df[issues.columns]], ignore_index=True)
    issues["csv_line"] = issues["csv_line"].astype("Int64")

    messy = df[["timestamp", "building_id", "kwh"]]
    return messy, issues


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def generate(seed: int = DEFAULT_SEED) -> dict[str, pd.DataFrame]:
    """Build every dataset in memory. Returns a dict of DataFrames.

    Includes "meter_readings_no_waste" (the same readings before waste was
    added). It is not written to disk but is handy for tests.
    """
    rng = np.random.default_rng(seed)
    ts = make_timestamps()
    temps = daily_temperatures(ts.normalize().unique(), rng)

    frames = []
    for _, b in BUILDINGS.iterrows():
        frames.append(pd.DataFrame({
            "timestamp": ts,
            "building_id": b.building_id,
            "kwh": normal_load(b, ts, temps, rng),
        }))
    clean = pd.concat(frames, ignore_index=True)

    events = planted_waste_events(rng)
    meters, summary, hourly = apply_waste(clean, events, rng)
    solar = solar_production(ts, rng)
    messy, issues = make_messy_file(meters, rng)

    return {
        "buildings": BUILDINGS.copy(),
        "meter_readings": meters,
        "meter_readings_no_waste": clean,
        "planted_waste_events": summary,
        "planted_waste_hourly": hourly,
        "solar_production": solar,
        "messy_meter_readings": messy,
        "messy_issues": issues,
    }


def write_all(data: dict[str, pd.DataFrame], out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for name in [
        "buildings", "meter_readings", "planted_waste_events",
        "planted_waste_hourly", "solar_production",
        "messy_meter_readings", "messy_issues",
    ]:
        path = out / f"{name}.csv"
        data[name].to_csv(path, index=False)
        written.append(path)

    # Broken files for "missing or malformed file" validation.
    (out / "broken_empty.csv").write_text("")
    (out / "broken_header_only.csv").write_text("timestamp,building_id,kwh\n")
    (out / "broken_wrong_columns.csv").write_text(
        "date,meter,usage\n2026-09-01 00:00,Library,40.1\n2026-09-01 01:00,Library,39.8\n"
    )
    written += [out / "broken_empty.csv", out / "broken_header_only.csv", out / "broken_wrong_columns.csv"]
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic campus meter data.")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="random seed (default 42)")
    parser.add_argument("--out", type=Path, default=Path("data"), help="output folder (default ./data)")
    args = parser.parse_args()

    data = generate(args.seed)
    for path in write_all(data, args.out):
        print(f"wrote {path}")

    ev = data["planted_waste_events"]
    print(f"\n{len(data['meter_readings']):,} meter readings, "
          f"{len(ev)} planted waste events, "
          f"{ev['total_extra_kwh'].sum():,.0f} kWh of planted waste")


if __name__ == "__main__":
    main()
