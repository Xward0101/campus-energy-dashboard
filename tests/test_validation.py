import pandas as pd
import pytest

from validation import load_file, check_columns, check_has_rows, EXPECTED_COLUMNS

#load_file tests
def test_load_file_reads_good_csv():
    table = load_file("data/meter_readings.csv")
    assert len(table) == 20160
    assert list(table.columns) == ["timestamp","building_id","kwh"]


def test_load_file_empty_csv_raises_clear_message():
    with pytest.raises(ValueError, match="empty"):
        load_file("data/broken_empty.csv")


def test_load_file_unsupported_type_raises_clear_message():
    with pytest.raises(ValueError, match="unsupported"):
        load_file("fake_notes.txt")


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

#check_columns test
def test_check_columns_good_file_passes():
    table = load_file("data/meter_readings.csv")
    result = check_columns(table) 
    assert list(result.columns) == EXPECTED_COLUMNS

def test_check_columns_wrong_columns_raises_clear_message():
    table = load_file("data/broken_wrong_columns.csv")
    with pytest.raises(ValueError, match="wrong column"):
        check_columns(table)

def test_check_columns_tidies_messy_headers():
    messy = pd.DataFrame({
        " Timestamp": ["2026-09-01 00:00"],
        "BUILDING_ID ": ["B01"],
        " kWh": [10.5],
    })
    result = check_columns(messy)
    assert list(result.columns) == EXPECTED_COLUMNS

def test_check_columns_drops_extra_columns():
    extra = pd.DataFrame({
        "timestamp": ["2026-09-01 00:00"],
        "building_id": ["B01"],
        "kwh": [10.5],
        "notes": ["some notes"]
    })
    result = check_columns(extra)
    assert "notes" not in result.columns

#check_has_rows test
def test_check_has_rows_good_table():
    table = load_file("data/meter_readings.csv")
    result = check_has_rows(table)
    assert len(result) == 20160

def test_check_has_rows_table_with_no_rows():
    table = load_file("data/broken_header_only.csv")
    with pytest.raises(ValueError, match="but no data rows"):
        check_has_rows(table)
