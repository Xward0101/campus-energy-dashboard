import pandas as pd

EXPECTED_COLUMNS = ["timestamp", "building_id", "kwh"]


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


