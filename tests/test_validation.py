import pandas as pd
import pytest

from validation import *

KNOWN_IDS = pd.read_csv("data/buildings.csv")["building_id"].tolist()

#load_file tests
#1
def test_load_file_reads_good_csv():
    table = load_file("data/meter_readings.csv")
    assert len(table) == 20160
    assert list(table.columns) == EXPECTED_COLUMNS

#2
def test_load_file_empty_csv_raises_clear_message():
    with pytest.raises(ValueError, match="empty"):
        load_file("data/broken_empty.csv")

#3
def test_load_file_unsupported_type_raises_clear_message():
    with pytest.raises(ValueError, match="unsupported"):
        load_file("fake_notes.txt")

#4
def test_load_file_reads_xlsx(tmp_path):
    small = pd.DataFrame({
        "timestamp": ["2026-09-01 00:00", "2026-09-01 01:00"],
        "building_id": ["B01", "B01"],
        "kwh": [10.5, 11.2],
    })
    file_path = tmp_path / "small.xlsx"
    small.to_excel(file_path, index=False)
    excel_table = load_file(str(file_path))
    assert len(excel_table) == len(small)
    assert list(excel_table.columns) == list(small.columns)

#5
def test_load_file_accepts_uppercase_extension(tmp_path):
    small = pd.DataFrame({
        "timestamp": ["2026-09-01 00:00", "2026-09-01 01:00"],
        "building_id": ["B01", "B01"],
        "kwh": [10.5, 11.2],
    })
    file_path = tmp_path / "SMALL.CSV"
    small.to_csv(file_path, index=False)
    csv_table = load_file(str(file_path))
    assert len(csv_table) == len(small)
    assert list(csv_table.columns) == list(small.columns)

#check_columns test
#6
def test_check_columns_good_file_passes():
    table = load_file("data/meter_readings.csv")
    result = check_columns(table) 
    assert list(result.columns) == EXPECTED_COLUMNS

#7
def test_check_columns_wrong_columns_raises_clear_message():
    table = load_file("data/broken_wrong_columns.csv")
    with pytest.raises(ValueError, match="wrong column"):
        check_columns(table)

#8
def test_check_columns_tidies_messy_headers():
    messy = pd.DataFrame({
        " Timestamp": ["2026-09-01 00:00"],
        "BUILDING_ID ": ["B01"],
        " kWh": [10.5],
    })
    result = check_columns(messy)
    assert list(result.columns) == EXPECTED_COLUMNS

#9
def test_check_columns_drops_extra_columns():
    extra = pd.DataFrame({
        "timestamp": ["2026-09-01 00:00"],
        "building_id": ["B01"],
        "kwh": [10.5],
        "notes": ["some notes"]
    })
    result = check_columns(extra)
    assert "notes" not in result.columns

#10
def test_check_columns_number_header_gives_clear_message():
    number_header = pd.DataFrame({
        2026: [1],
        "kwh": [10.5],
    })
    with pytest.raises(ValueError, match="Found: 2026"):
        check_columns(number_header)

#check_has_rows test
#11
def test_check_has_rows_good_table():
    table = load_file("data/meter_readings.csv")
    result = check_has_rows(table)
    assert len(result) == 20160

#12
def test_check_has_rows_table_with_no_rows():
    table = load_file("data/broken_header_only.csv")
    with pytest.raises(ValueError, match="but no data rows"):
        check_has_rows(table)

#validate
#13
def test_validate_duplicate_row_check():
    table, report = validate("data/messy_meter_readings.csv", KNOWN_IDS)
    dupe_rows = report["issue"] == "duplicate_row"
    assert dupe_rows.sum() == 2

#14
def test_validate_unknown_buildings():
    table, report = validate("data/messy_meter_readings.csv", KNOWN_IDS)
    unknown_rows = report["issue"] == "unknown_building"
    assert unknown_rows.sum() == 3
    assert "B09" in table["building_id"].values
