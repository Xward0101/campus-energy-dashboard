import pandas as pd

EXPECTED_COLUMNS = ["timestamp", "building_id", "kwh"]

# A reading more than this many times its building's median is treated as a meter error.
# Highest real ratio in meter_readings.csv (12 weeks, waste included): about 7x.
# Smallest impossible reading in messy_meter_readings.csv: about 482x.
# 20 leaves room above normal use (so waste is never removed) and well below meter errors.
SPIKE_MULTIPLIER = 20

REPORT_COLUMNS = ["file_line", "timestamp", "building_id", "kwh", "issue", "detail"]


def load_file(file):
    name = getattr(file, "name", file)
    path_name = name.lower()
    # By default pandas turns text like "n/a", "NA", or "null" into NaN (missing).
    # We only want truly empty cells to be missing, so text like "n/a" stays as text
    # and can be reported as a non-numeric reading, showing staff what the file actually said.
    try:
        if path_name.endswith(".csv"):
            table = pd.read_csv(file, keep_default_na=False, na_values=[""])
        elif path_name.endswith(".xlsx"):
            table = pd.read_excel(file, keep_default_na=False, na_values=[""])
        else:
            raise ValueError(f"The file {name} is an unsupported file type. Please upload a .csv or .xlsx file.")
    except pd.errors.EmptyDataError:
        raise ValueError(f"The file {name} is empty.")
    
    return table 


def check_columns(table):
    table.columns = table.columns.astype(str).str.strip().str.lower()

    missing_columns = []
    for column in EXPECTED_COLUMNS:
        if column not in table.columns:
            missing_columns.append(column)

    if missing_columns:
        expected = ", ".join(EXPECTED_COLUMNS)
        found = ", ".join(list(table.columns))
        missing = ", ".join(missing_columns)
        raise ValueError(
            f"The file has the wrong column headers. "
            f"Expected: {expected}. "
            f"Found: {found}. "
            f"Missing: {missing}."
        )

    table = table[EXPECTED_COLUMNS]
    return table


def check_has_rows(table):
    if table.empty:
        raise ValueError("The file has column headers but no data rows.")

    return table

#Validating the data
def validate(file, known_building_ids):
    """Check a meter file and split it into usable rows and a problem report.

    Inputs:
        file: path to a .csv or .xlsx file with columns timestamp, building_id, kwh
        known_building_ids: list of real building IDs (from buildings.csv)

    Returns (table, report):
        table: clean rows only, with real dates in timestamp and real numbers in kwh
        report: one row per problem, with columns REPORT_COLUMNS

    Raises ValueError with a clear message if the file can't be used at all.
    """
    table = load_file(file)
    table = check_columns(table)
    table = check_has_rows(table)
    table["file_line"] = table.index + 2
    report = pd.DataFrame(columns=REPORT_COLUMNS)
    table["building_id"] = table["building_id"].astype(str).str.strip().str.upper()
    
    # --- row checks ---
    # --- duplicates ---
    dupe_mask = table.duplicated(subset=EXPECTED_COLUMNS)
    dupes = table[dupe_mask].copy()
    dupes["issue"] = "duplicate_row"
    dupes["detail"] = "exact copy of another row"
    report = pd.concat([report, dupes])
    table = table[~dupe_mask]
    
    # --- unknown buildings ---
    unknown_mask = ~table["building_id"].isin(known_building_ids)
    unknowns = table[unknown_mask].copy()
    unknowns["issue"] = "unknown_building"
    unknowns["detail"] = "building id is not in buildings.csv"
    report = pd.concat([report, unknowns])
    table = table[~unknown_mask]

    # --- malformed timestamps ---
    # 1. convert timestamp text to real dates; anything unreadable becomes NaT ("not a time")
    #    note: pandas guesses the date format from the first row
    real_times = pd.to_datetime(table["timestamp"], errors="coerce")
    bad_time_mask = real_times.isna()
    # 2-4. copy, label, add to report (BEFORE swapping, so the report keeps "yesterday")
    bad_times = table[bad_time_mask].copy()
    bad_times["issue"] = "malformed_timestamp"
    bad_times["detail"] = "timestamp can't be read as a date and hour"
    report = pd.concat([report, bad_times])
    # 5. keep the rest, THEN swap in the real dates
    table = table[~bad_time_mask].copy()
    table["timestamp"] = real_times[~bad_time_mask]

    # --- missing hours ---
    # Done here, before the kwh checks, so an hour whose row was removed for a bad
    # reading is not ALSO reported as missing. It already has its own issue.
    # 1. every hour from the first to the last in the whole file (all buildings together,
    #    so a meter that died on the last day still shows up)
    if not table.empty:
        all_hours = pd.date_range(table["timestamp"].min(), table["timestamp"].max(), freq="h")
        missing_rows = []
        # 2. only buildings in this file, not every known building, so a file that
        #    covers 3 buildings doesn't report thousands of "missing" hours for the other 7
        for building in table["building_id"].unique():
            building_hours = set(table.loc[table["building_id"] == building, "timestamp"])
            for hour in all_hours:
                if hour not in building_hours:
                    # no file_line or kwh: the row doesn't exist in the file
                    missing_rows.append({
                        "timestamp": hour,
                        "building_id": building,
                        "issue": "missing_hour",
                        "detail": "no reading for this building and hour",
                    })
        # 3. add to the report; nothing is removed from table, we're reporting a gap
        if missing_rows:
            report = pd.concat([report, pd.DataFrame(missing_rows)])

    # --- conflicting readings ---
    # Same building and hour, but different kwh (exact copies were already removed).
    # keep=False flags EVERY row in the clash, because we can't tell which one is right.
    conflict_mask = table.duplicated(subset=["building_id", "timestamp"], keep=False)
    conflicts = table[conflict_mask].copy()
    conflicts["issue"] = "conflicting_reading"
    conflicts["detail"] = "more than one different reading for this building and hour"
    report = pd.concat([report, conflicts])
    table = table[~conflict_mask]

    # --- blank readings ---
    # 1. mask: True where the raw kwh cell is empty
    blank_mask = table["kwh"].isna()
    # 2-4. copy, label, add to report
    blanks = table[blank_mask].copy()
    blanks["issue"] = "blank_reading"
    blanks["detail"] = "kwh cell is empty"
    report = pd.concat([report,blanks])
    # 5. keep the rest
    table = table[~blank_mask]

    # --- non-numeric readings ---
    # 1. convert to numbers; anything that can't convert becomes NaN
    numeric_kwh = pd.to_numeric(table["kwh"], errors="coerce")
    #    blanks are already gone, so any NaN now means text like "ERR"
    text_mask = numeric_kwh.isna()
    # 2-4. copy, label, add to report (BEFORE replacing kwh, so the report keeps "ERR")
    texts = table[text_mask].copy()
    texts["issue"] = "non_numeric_reading"
    texts["detail"] = "kwh reading is non-numeric"
    report = pd.concat([report,texts])
    # 5. keep the rest, THEN swap in the numbers
    table = table[~text_mask].copy()
    table["kwh"] = numeric_kwh[~text_mask]

    # --- negative readings ---
    # a meter can't use less than zero electricity
    negative_mask = table["kwh"] < 0
    negatives = table[negative_mask].copy()
    negatives["issue"] = "negative_reading"
    negatives["detail"] = "kwh is below zero, which a meter can't record"
    report = pd.concat([report, negatives])
    table = table[~negative_mask]

    # --- impossible readings ---
    # 1. each row gets its own building's median kwh (same length as table)
    building_median = table.groupby("building_id")["kwh"].transform("median")
    # 2. too high = more than SPIKE_MULTIPLIER times that median
    spike_mask = table["kwh"] > building_median * SPIKE_MULTIPLIER
    spikes = table[spike_mask].copy()
    spikes["issue"] = "impossible_reading"
    spikes["detail"] = f"kwh is more than {SPIKE_MULTIPLIER} times this building's typical reading"
    report = pd.concat([report, spikes])
    table = table[~spike_mask]

    # --- wrap-up ---
    # 1. report: only the report columns, in order
    report = report[REPORT_COLUMNS]
    # 2. line numbers as whole numbers; missing hours show <NA> since they have no line
    report["file_line"] = report["file_line"].astype("Int64")
    # 3. timestamps as text, so bad ones ("yesterday") and good ones look the same in the report
    report["timestamp"] = report["timestamp"].astype(str)
    # 4. sort by line so staff can follow along in the file; missing hours go at the end
    report = report.sort_values("file_line", na_position="last", kind="stable")
    report = report.reset_index(drop=True)
    # 5. clean table: back to the three expected columns (detection doesn't need file_line)
    table = table[EXPECTED_COLUMNS].reset_index(drop=True)

    return table, report
    
