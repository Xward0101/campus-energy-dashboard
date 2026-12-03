import io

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

#15
def test_validate_blank_readings():
    table, report = validate("data/messy_meter_readings.csv", KNOWN_IDS)
    blank_rows = report["issue"] == "blank_reading"
    assert blank_rows.sum() == 3

#16
def test_validate_non_numeric_readings():
    table, report = validate("data/messy_meter_readings.csv", KNOWN_IDS)
    text_rows = report[report["issue"] == "non_numeric_reading"]
    assert len(text_rows) == 2
    assert "ERR" in text_rows["kwh"].values
    assert "n/a" in text_rows["kwh"].values

#17
def test_validate_clean_file_passes_untouched():
    table, report = validate("data/meter_readings.csv", KNOWN_IDS)
    assert report.empty
    assert len(table) == 20160
    assert table.isna().sum().sum() == 0

#18
def test_validate_every_row_is_kept_or_reported():
    raw = load_file("data/messy_meter_readings.csv")
    table, report = validate("data/messy_meter_readings.csv", KNOWN_IDS)
    # missing hours have no line in the file, so only count report rows that came from a line
    rows_from_file = report["file_line"].notna().sum()
    assert len(table) + rows_from_file == len(raw)

#19
def test_validate_negative_readings():
    table, report = validate("data/messy_meter_readings.csv", KNOWN_IDS)
    negative_rows = report["issue"] == "negative_reading"
    assert negative_rows.sum() == 3
    assert (table["kwh"] < 0).sum() == 0

#20
def test_validate_impossible_readings():
    table, report = validate("data/messy_meter_readings.csv", KNOWN_IDS)
    spike_rows = report["issue"] == "impossible_reading"
    assert spike_rows.sum() == 2
    assert 99999 not in table["kwh"].values

#21
def test_validate_malformed_timestamps():
    table, report = validate("data/messy_meter_readings.csv", KNOWN_IDS)
    bad_time_rows = report[report["issue"] == "malformed_timestamp"]
    assert len(bad_time_rows) == 2
    assert "yesterday" in bad_time_rows["timestamp"].values

#22
def test_validate_missing_hours_include_answer_key():
    table, report = validate("data/messy_meter_readings.csv", KNOWN_IDS)
    missing = report[report["issue"] == "missing_hour"]
    # 16 hours with no row at all, plus 6 hours whose row was unusable (bad building or timestamp)
    assert len(missing) == 22
    key = pd.read_csv("data/messy_issues.csv")
    key_missing = key[key["issue"] == "missing_hour"]
    found = set(zip(missing["building_id"], missing["timestamp"]))
    for building, hour in zip(key_missing["building_id"], key_missing["timestamp"]):
        assert (building, hour) in found

#23
def test_validate_conflicting_readings_flags_both_rows():
    table, report = validate("data/messy_meter_readings.csv", KNOWN_IDS)
    conflict_rows = report[report["issue"] == "conflicting_reading"]
    assert sorted(conflict_rows["file_line"]) == [2, 720]

#24
def test_validate_clean_table_is_ready_for_detection():
    table, report = validate("data/messy_meter_readings.csv", KNOWN_IDS)
    assert list(table.columns) == EXPECTED_COLUMNS
    assert pd.api.types.is_datetime64_any_dtype(table["timestamp"])
    assert pd.api.types.is_float_dtype(table["kwh"])
    assert table.isna().sum().sum() == 0


# uploaded file tests
# Streamlit's file_uploader gives an object, not a path: the file's bytes plus a .name.
# FakeUpload copies that shape so these tests don't need Streamlit running.
class FakeUpload(io.BytesIO):
    def __init__(self, data, name):
        super().__init__(data)
        self.name = name

#25
def test_load_file_reads_uploaded_csv():
    with open("data/meter_readings.csv", "rb") as f:
        upload = FakeUpload(f.read(), "meter_readings.csv")
    table = load_file(upload)
    assert len(table) == 20160
    assert list(table.columns) == EXPECTED_COLUMNS

#26
def test_load_file_uploaded_wrong_type_names_the_file():
    upload = FakeUpload(b"some notes", "notes.txt")
    # the message shows the file's name, not the upload object
    with pytest.raises(ValueError, match="notes.txt is an unsupported"):
        load_file(upload)

#27
def test_validate_works_on_uploaded_file():
    with open("data/messy_meter_readings.csv", "rb") as f:
        upload = FakeUpload(f.read(), "messy_meter_readings.csv")
    table, report = validate(upload, KNOWN_IDS)
    # same result as passing the path: 975 clean rows (see README)
    assert len(table) == 975
