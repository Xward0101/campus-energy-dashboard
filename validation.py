import pandas as pd

EXPECTED_COLUMNS = ["timestamp", "building_id", "kwh"]

# A reading more than this many times its building's median is treated as a meter error.
# Highest real ratio in meter_readings.csv (12 weeks, waste included): about 7x.
# Smallest impossible reading in messy_meter_readings.csv: about 482x.
# 20 leaves room above normal use (so waste is never removed) and well below meter errors.
SPIKE_MULTIPLIER = 20

REPORT_COLUMNS = ["file_line", "timestamp", "building_id", "kwh", "issue", "detail"]


def load_file(file):
    path_name = file.lower()

    try:
        if path_name.endswith(".csv"):
            table = pd.read_csv(file)
        elif path_name.endswith(".xlsx"):
            table = pd.read_excel(file)
        else:
            raise ValueError(f"The file {file} is an unsupported file type. Please upload a .csv or .xlsx file.")
    except pd.errors.EmptyDataError:
        raise ValueError(f"The file {file} is empty.")
    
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
    # --- file-level checks (stop with a clear error if the file can't be used) ---
    table = load_file(file)
    table = check_columns(table)
    table = check_has_rows(table)
    # --- prepare for row checks ---
    #     (do this BEFORE removing anything, so each row keeps its original line)
    table["file_line"] = table.index + 2
    report = pd.DataFrame(columns=REPORT_COLUMNS)
    # --- row checks (we'll fill these in next) ---
    table["building_id"] = table["building_id"].astype(str).str.strip().str.upper()
    # --- duplicates ---
    dupe_mask = table.duplicated(subset=EXPECTED_COLUMNS)
    dupes = table[dupe_mask].copy()
    dupes["issue"] = "duplicate_row"
    dupes["detail"] = "exact copy of another row"
    report = pd.concat([report, dupes])
    table = table[~dupe_mask]
    # --- unknown buildings ---
    # 1. Make a True/False mask: which rows have a building_id NOT in known_building_ids?
    unknown_mask = ~table["building_id"].isin(known_building_ids)
    # 2. Pull those rows out into their own table, as a copy
    unknowns = table[unknown_mask].copy()
    # 3. Add an "issue" column and a "detail" column
    unknowns["issue"] = "unknown_building"
    unknowns["detail"] = "building id is not in buildings.csv"
    # 4. Stack that table onto the bottom of the report
    report = pd.concat([report, unknowns])
    # 5. Keep only the rows that are NOT unknown
    table = table[~unknown_mask]
    # return the clean table and the report
    return table, report
    
