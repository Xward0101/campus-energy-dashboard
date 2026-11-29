# Synthetic data: Alder Creek University (fictional)

All files are made by `generate_data.py` with seed 42. Run `python generate_data.py` to rebuild them, or `--seed N` for a different but equally structured campus.

Study period: Mon 2026-08-31 to Sun 2026-11-22 (12 weeks, hourly). Labor Day (Sep 7) and fall break (Oct 12-13) follow the weekend schedule. Times are local clock time with no daylight saving shift.

## Demo files

| File | What it is |
|---|---|
| `buildings.csv` | 10 buildings with type, size, base and peak load, normal open/close hours, and how busy weekends are (`weekend_factor`, 0 = closed). Residence halls are open 0-24, so they have no off-hours. |
| `meter_readings.csv` | 20,160 rows: `timestamp, building_id, kwh`. Clean, with planted waste mixed in. This is the file the dashboard loads. |
| `solar_production.csv` | Hourly output of a 1,200 kW campus solar array. For the solar timing stretch feature. |

## Answer key (do not load into the app)

| File | What it is |
|---|---|
| `planted_waste_events.csv` | One row per waste event: building, type, difficulty, first and last hour, hours affected, total extra kWh. |
| `planted_waste_hourly.csv` | Every building-hour that has planted waste and how much was added. Use this to measure how much the detector catches. |

| Event | Building | Waste | Difficulty |
|---|---|---|---|
| E1 | B03 Founders Hall | HVAC ran all night on weeknights for two weeks | easy |
| E2 | B09 Kensington Hall | Building left running on three weekends | easy |
| E3 | B02 Science & Engineering | Overnight load creeping up over five weeks | hard |
| E4 | B10 Fine Arts | Kiln left on four separate nights | medium |
| E5 | B06 Recreation Center | Pool lights and heater on for ten nights | medium |
| E6 | B07 Student Union | Small overnight load for two weeks | hard |

B01, B04, B05 and B08 have no planted waste. Anything flagged there is a false positive.

## Validation test files

| File | What it is |
|---|---|
| `messy_meter_readings.csv` | Two weeks of three buildings with planted problems: missing hours (including a six-hour outage), negative readings, impossible spikes, blank and text values, bad timestamps, unknown building IDs, and duplicate rows. |
| `messy_issues.csv` | Answer key for the messy file. Row problems list their CSV line number (header = line 1); missing hours list the building and hour that should be there. |
| `broken_empty.csv` | Zero-byte file. |
| `broken_header_only.csv` | Correct header, no data. |
| `broken_wrong_columns.csv` | Valid CSV with the wrong column names. |
