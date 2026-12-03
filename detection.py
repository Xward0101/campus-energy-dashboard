import pandas as pd

# A reading is flagged as waste when it is more than this many times its normal reading.
# Checked against meter_readings.csv: in off-hours, buildings with no planted waste
# never go above about 1.24x normal, while planted waste runs about 1.2x to 4.8x.
# 1.25 sits just above normal noise. Tune it later with the answer-key test.
WASTE_MULTIPLIER = 1.25


def mark_off_hours(table, buildings):
    """Add an off_hours column: True when the building is normally closed at that hour.

    Inputs:
        table: clean readings from validate() (timestamp, building_id, kwh)
        buildings: buildings.csv as a DataFrame (needs open_hour, close_hour, weekend_factor)

    Returns: a copy of table with three new columns: hour, is_weekend, off_hours
    """
    table = table.copy() 
    table["hour"] = table["timestamp"].dt.hour 
    table["is_weekend"] = table["timestamp"].dt.day_of_week >= 5
    table = table.merge(
        buildings[["building_id","open_hour","close_hour","weekend_factor"]], on="building_id", how="left"
        )
    closed_by_clock = (table["hour"]<table["open_hour"]) | (table["hour"]>=table["close_hour"])
    closed_for_weekend = (table["is_weekend"]) & (table["weekend_factor"]==0)
    table["off_hours"] = closed_by_clock | closed_for_weekend
    table = table.drop(columns=["open_hour","close_hour","weekend_factor"])
    return table 


def learn_baseline(table):
    """Learn each building's normal kWh for each hour, separately for weekdays and weekends.

    Input: the table from mark_off_hours() (needs building_id, is_weekend, hour, kwh)

    Returns: a small table with one row per building + is_weekend + hour,
             and a column normal_kwh (the median kwh for that slot)
    """
    normal = table.groupby(["building_id", "is_weekend", "hour"])["kwh"].median().reset_index()
    normal = normal.rename(columns={"kwh": "normal_kwh"})
    return normal


def flag_waste(table, baseline):
    """Flag off-hours readings that are well above normal and work out the extra kWh.

    Inputs:
        table: from mark_off_hours()
        baseline: from learn_baseline()

    Returns: a copy of table with three new columns:
        normal_kwh, is_waste (True/False), extra_kwh (0 when not waste)
    """
    table = table.merge(
        baseline, on=["building_id","is_weekend","hour"], how="left"
        )
    table["is_waste"] = (table["off_hours"]) & (table["kwh"]>table["normal_kwh"]*WASTE_MULTIPLIER)
    table["extra_kwh"] = (table["kwh"] - table["normal_kwh"]).where(table["is_waste"], 0)
    return table 


def rank_by_cost(flagged, buildings, rate):
    """Total the wasted kWh and cost per building, most expensive first.

    Inputs:
        flagged: from flag_waste()
        buildings: buildings.csv (used only for building_name)
        rate: electricity price in dollars per kWh (from the app's slider)

    Returns: one row per building with columns
        building_id, building_name, waste_hours, extra_kwh, cost
        sorted by cost, highest first
    """
    # 1. group flagged by building_id and add up:
    #       waste_hours = how many rows have is_waste True  (hint: sum of a True/False column counts the Trues)
    #       extra_kwh   = total extra_kwh
    ranking = flagged.groupby("building_id").agg(
        waste_hours=("is_waste", "sum"),
        extra_kwh=("extra_kwh", "sum"),
    ).reset_index()
    # 2. cost = extra_kwh * rate
    ranking["cost"] = ranking["extra_kwh"] * rate
    # 3. merge in building_name from buildings
    ranking = ranking.merge(
        buildings[["building_id", "building_name"]], on="building_id", how="left"
    )
    # 4. sort by cost, highest first, reset_index, and return
    #    (buildings with no waste stay in with $0, so staff can see they were checked)
    ranking = ranking.sort_values("cost", ascending=False, kind="stable").reset_index(drop=True)
    ranking = ranking[["building_id", "building_name", "waste_hours", "extra_kwh", "cost"]]
    return ranking


def run_detection(table, buildings, rate):
    """Run every step in order. This is the one function app.py calls.

    Returns (flagged, ranking):
        flagged: every reading with off_hours, normal_kwh, is_waste, extra_kwh (for the heat map)
        ranking: cost per building from rank_by_cost()
    """
    marked = mark_off_hours(table, buildings)
    baseline = learn_baseline(marked)
    flagged = flag_waste(marked, baseline)
    ranking = rank_by_cost(flagged, buildings, rate)
    return flagged, ranking
    

def daily_waste(flagged, rate):
    """Wasted cost per building per day, for the heat map.

    Inputs:
        flagged: from flag_waste() (has timestamp, building_id, extra_kwh)
        rate: electricity price in dollars per kWh

    Returns: a table with one row per building and one column per date,
        holding that day's wasted cost (0 when there was no waste)
    """
    daily = flagged.copy()
    daily["date"] = daily["timestamp"].dt.date          # just the date part, no hour
    daily["cost"] = daily["extra_kwh"] * rate                 # same cost rule as rank_by_cost
    pivot = daily.pivot_table(
        index="building_id",          # one row per building
        columns="date",        # one column per day
        values="cost",
        aggfunc="sum",        # add up the hours in each day
        fill_value=0,
    )
    return pivot