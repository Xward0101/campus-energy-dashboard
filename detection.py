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
    # 1. add an hour column (0-23) from timestamp
    #    hint: .dt.hour
    table["hour"] = table["timestamp"].dt.hour 
    # 2. add an is_weekend column (True on Saturday and Sunday)
    table["is_weekend"] = table["timestamp"].dt.day_of_week >= 5
    # 3. bring in each building's open_hour, close_hour, weekend_factor
    #    hint: merge on building_id, keeping only those three columns plus building_id
    table = table.merge(
        buildings[["building_id","open_hour","close_hour","weekend_factor"]], on="building_id", how="left"
        )
    # 4. closed_by_clock = hour is before open_hour OR at/after close_hour
    #    (a residence hall with open 0 and close 24 is never closed by clock)
    closed_by_clock = (table["hour"]<table["open_hour"]) | (table["hour"]>=table["close_hour"])
    # 5. closed_for_weekend = is_weekend AND weekend_factor == 0
    #    (weekend_factor 0 means the building is closed all weekend)
    closed_for_weekend = (table["is_weekend"]) & (table["weekend_factor"]==0)
    # 6. off_hours = closed_by_clock OR closed_for_weekend
    #    hint: use | for "or" and & for "and" on pandas columns, with parentheses
    table["off_hours"] = closed_by_clock | closed_for_weekend
    # 7. drop open_hour, close_hour, weekend_factor (no longer needed) and return
    table = table.drop(columns=["open_hour","close_hour","weekend_factor"])
    return table 


def learn_baseline(table):
    """Learn each building's normal kWh for each hour, separately for weekdays and weekends.

    Input: the table from mark_off_hours() (needs building_id, is_weekend, hour, kwh)

    Returns: a small table with one row per building + is_weekend + hour,
             and a column normal_kwh (the median kwh for that slot)
    """
    # 1. group by building_id, is_weekend, hour
    # 2. take the median kwh of each group
    #    why median and not mean: waste is a few unusual nights. The median ignores
    #    them, so the waste doesn't drag "normal" up and hide itself.
    # 3. rename the kwh column to normal_kwh
    # 4. reset_index so the group columns become normal columns, then return
    pass


def flag_waste(table, baseline):
    """Flag off-hours readings that are well above normal and work out the extra kWh.

    Inputs:
        table: from mark_off_hours()
        baseline: from learn_baseline()

    Returns: a copy of table with three new columns:
        normal_kwh, is_waste (True/False), extra_kwh (0 when not waste)
    """
    # 1. merge baseline onto table on building_id, is_weekend, hour
    # 2. is_waste = off_hours AND kwh > normal_kwh * WASTE_MULTIPLIER
    # 3. extra_kwh = kwh - normal_kwh where is_waste is True, otherwise 0
    #    hint: (table["kwh"] - table["normal_kwh"]).where(table["is_waste"], 0)
    # 4. return
    pass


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
    #    hint: .agg(waste_hours=("is_waste", "sum"), extra_kwh=("extra_kwh", "sum"))
    # 2. cost = extra_kwh * rate
    # 3. merge in building_name from buildings
    # 4. sort by cost, highest first, reset_index, and return
    #    (buildings with no waste stay in with $0, so staff can see they were checked)
    pass


def run_detection(table, buildings, rate):
    """Run every step in order. This is the one function app.py calls.

    Returns (flagged, ranking):
        flagged: every reading with off_hours, normal_kwh, is_waste, extra_kwh (for the heat map)
        ranking: cost per building from rank_by_cost()
    """
    # 1. marked = mark_off_hours(table, buildings)
    # 2. baseline = learn_baseline(marked)
    # 3. flagged = flag_waste(marked, baseline)
    # 4. ranking = rank_by_cost(flagged, buildings, rate)
    # 5. return flagged, ranking
    pass
