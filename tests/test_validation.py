import pandas as pd
import pytest

from validation import load_file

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