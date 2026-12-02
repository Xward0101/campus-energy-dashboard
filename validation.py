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

    # By default pandas quietly turns text like "n/a", "NA", or "null" into NaN (missing).
    # We only want truly empty cells to be missing, so text like "n/a" stays as text
    # and can be reported as a non-numeric reading, showing staff what the file actually said.
    try:
        if path_name.endswith(".csv"):
            table = pd.read_csv(file, keep_default_na=False, na_values=[""])
        elif path_name.endswith(".xlsx"):
            table = pd.read_excel(file, keep_default_na=False, na_values=[""])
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
    table = load_file(file)
    table = check_columns(table)
    table = check_has_rows(table)
    table["file_line"] = table.index + 2
    report = pd.DataFrame(columns=REPORT_COLUMNS)
    # --- row checks ---
    table["building_id"] = table["building_id"].astype(str).str.strip().str.upper()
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

    # # --- non-numeric readings ---
    # # 1. convert to numbers; anything that can't convert becomes NaN
    # numeric_kwh = pd.to_numeric(table["kwh"], errors="___")
    # #    blanks are already gone, so any NaN now means text like "ERR"
    # text_mask = numeric_kwh.___()
    # # 2-4. copy, label, add to report (BEFORE replacing kwh, so the report keeps "ERR")
    # texts = table[___].copy()
    # texts["issue"] = "___"
    # texts["detail"] = "___"
    # report = pd.concat([___, ___])
    # # 5. keep the rest, THEN swap in the numbers
    # table = table[___].copy()
    # table["kwh"] = numeric_kwh[___]

    # # --- negative readings ---
    # negative_mask = table["kwh"] ___ 0
    # negatives = table[___].copy()
    # negatives["issue"] = "___"
    # negatives["detail"] = "___"
    # report = pd.concat([___, ___])
    # table = table[___]

    # # --- impossible readings ---
    # # 1. each row gets its own building's median kwh (same length as table)
    # building_median = table.groupby("___")["kwh"].transform("___")
    # # 2. too high = more than SPIKE_MULTIPLIER times that median
    # spike_mask = table["kwh"] > building_median * ___
    # spikes = table[___].copy()
    # spikes["issue"] = "___"
    # spikes["detail"] = "___"
    # report = pd.concat([___, ___])
    # table = table[___]
    
    return table, report
    
