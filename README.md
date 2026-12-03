# Campus Energy Waste Dashboard

A Streamlit dashboard for campus facilities and sustainability staff. It loads hourly electricity readings for each building, flags off-hours use that breaks a building's normal pattern, and ranks buildings by estimated wasted cost so staff know where to act first.

The demo runs on Alder Creek University, a fictional campus with synthetic data. No real university data is used. See [`data/README.md`](data/README.md) for what each data file is.

## Getting started

You need Python 3 and Git. The project was built and tested on Python 3.14.

**1. Get the code**

```
git clone https://github.com/Xward0101/campus-energy-dashboard.git
cd campus-energy-dashboard
```

**2. Create and activate a virtual environment**

```
python -m venv .venv
.venv\Scripts\activate          # Windows
source .venv/bin/activate       # Mac or Linux
```

**3. Install the packages**

```
pip install -r requirements.txt
```

**4. Run the tests**

```
python -m pytest
```

You should see 50 passed.

**5. Start the dashboard**

```
streamlit run app.py
```

A browser tab opens at http://localhost:8501. Press Ctrl + C in the terminal to stop it.

**6. Try it out**

- Tick **Use Demo Data** in the sidebar to load 12 weeks of readings for 10 buildings.
- Or upload `data/messy_meter_readings.csv` to see the problem report in action.
- Or upload any `data/broken_*.csv` file to see a clear error message instead of a crash.
- Drag the **Electricity rate** slider to see the costs update.

The data files are already included. To rebuild them, run `python generate_data.py`. It gives the same output every time (seed 42).

## What the dashboard shows

1. **Data check:** how many rows were kept and how many problems were found, with the full problem report in a dropdown.
2. **Estimated waste:** total wasted cost, the most expensive building, and the number of waste hours flagged.
3. **Cost ranking:** a bar chart and table of buildings, most expensive first.
4. **Heat map:** wasted cost for each building on each day, so staff can see when the waste happened.

## How it fits together

```
meter file (.csv or .xlsx) ──> validation.py ──> detection.py ──> app.py
                                    │                                ▲
                                    └──── problem report ────────────┘
```

| File | Job |
|---|---|
| `generate_data.py` | Makes all synthetic data. Stands in for a real meter export. |
| `validation.py` | Is this file usable? Returns a clean table plus a problem report. |
| `detection.py` | Where is the waste and what does it cost? |
| `app.py` | Streamlit interface only. No business logic. |
| `tests/` | 50 pytest tests, one file per module. |

All logic lives in plain Python modules so it can be tested with pytest. Streamlit only draws the results.

## Validation

`validate(file, known_building_ids)` takes a meter file and returns two tables:

- **table**: the usable rows, with columns `timestamp, building_id, kwh`, real dates in `timestamp` and real numbers in `kwh`. This is what detection receives.
- **report**: one row per problem, with the file line it came from, what the file said, an issue label, and a plain-English detail for staff.

### File-level checks

These stop with a clear error, because the file can't be used at all:

| Check | Example message |
|---|---|
| Unsupported file type | "Please upload a .csv or .xlsx file." |
| Empty file | "The file ... is empty." |
| Wrong columns | Lists the expected, found, and missing columns |
| Header but no rows | "The file has column headers but no data rows." |

Headers are tidied first (spaces trimmed, lowercased), so `kWh` or ` Timestamp` still work. Extra columns are dropped.

### Row-level checks

Problem rows are moved into the report and the rest carry on. They run in this order, and the order matters:

| # | Issue | What it catches |
|---|---|---|
| 1 | `duplicate_row` | Exact copy of an earlier row. The first copy is kept. |
| 2 | `unknown_building` | Building ID not in `buildings.csv`. IDs are trimmed and uppercased first, so `' b09'` counts as `B09`. |
| 3 | `malformed_timestamp` | Text that isn't a date and hour, like `yesterday` |
| 4 | `missing_hour` | A building with no reading for an hour inside the file's time range |
| 5 | `conflicting_reading` | Same building and hour with two different readings |
| 6 | `blank_reading` | Empty kWh cell |
| 7 | `non_numeric_reading` | kWh is text, like `ERR` or `n/a` |
| 8 | `negative_reading` | kWh below zero |
| 9 | `impossible_reading` | kWh more than 20 times the building's median |

On the messy test file, 975 rows come out clean and 19 file lines are reported, which adds back up to the 994 rows in the file. Another 22 hours have no usable row at all, so the dashboard shows 41 problems in total. A test checks that every line is either kept or reported, so no row can quietly disappear.

### Design decisions

- **Blank and `n/a` are different problems.** By default pandas turns text like `n/a`, `NA`, and `null` into missing values while loading. `load_file` turns that off, so only truly empty cells count as blank. A blank cell usually means the meter sent nothing; `ERR` or `n/a` means the meter reported a fault. Staff handle those differently.
- **The report shows what the file actually said.** Bad rows are copied into the report before kWh and timestamps are converted, so staff see `ERR` and `yesterday` instead of empty cells.
- **Missing hours are checked before the kWh checks.** An hour whose row was removed for a bad reading already has its own issue, so it isn't reported a second time as missing.
- **Missing hours use the whole file's time range** and only the buildings in the file. A meter that died on the last day still shows up, and a file covering 3 buildings doesn't report thousands of gaps for the other 7.
- **Conflicting readings flag both rows.** The code can't know which reading is right, so both go to the report and staff decide.
- **The spike limit is 20 times the building's median.** The highest real reading in the clean data, waste included, is about 7 times its building's median. The smallest impossible reading in the messy file is about 482 times. 20 sits well between them, so real waste is never thrown out. The median is used instead of the mean because a single 99,999 kWh spike would drag the mean up but barely moves the median.

### Differences from the answer key

`messy_issues.csv` lists 16 missing hours, but validation finds 22. The extra 6 are hours whose row exists but is unusable, such as an unknown building ID or an unreadable timestamp. The answer key knows which building those rows belonged to; validation can't know that and shouldn't guess. Validation also catches one conflicting reading the key misses: the `' b09'` row on line 2 becomes `B09` after tidying and clashes with the B09 reading on line 720.

### Known limitations

- `pd.to_datetime` guesses the date format from the first row. A valid date written a different way, like `2026-09-01 01:00` without seconds, would be reported as malformed.
- Readings are expected on the hour. A reading at 00:30 would not count toward its hour, so that hour would show as missing.
- Blank lines in a CSV are skipped while loading, so line numbers after a blank line would be off by one.

## Detection

Detection takes the clean table from validation and answers one question: where is electricity being used when a building should be quiet, and how much extra is it? It runs in steps, one small function each:

| Step | Function | What it does |
|---|---|---|
| 1 | `mark_off_hours` | Labels each reading as open or off-hours, using each building's `open_hour`, `close_hour`, and `weekend_factor` |
| 2 | `learn_baseline` | Learns each building's normal kWh for every hour, separately for weekdays and weekends |
| 3 | `flag_waste` | Flags off-hours readings more than 1.25 times normal and works out the extra kWh |
| 4 | `rank_by_cost` | Totals the extra kWh per building and turns it into dollars |
| 5 | `daily_waste` | Totals wasted cost per building per day, for the heat map |

### How well it works

The synthetic data has six planted waste events, listed in an answer key that the app never loads. A test runs detection on the full 12 weeks and compares the results against that key:

| Measure | Result |
|---|---|
| Planted waste hours caught | 68% |
| Planted extra kWh caught | 76% |
| Flagged hours that are real planted waste | 93% |
| Buildings with no waste that get flagged | B01 only, for 2 hours |

By event:

| Event | Building | Waste | Caught |
|---|---|---|---|
| E1 | B03 Founders Hall | HVAC on all night for two weeks | 100% |
| E2 | B09 Kensington Hall | Left running on three weekends | 100% |
| E4 | B10 Fine Arts | Kiln left on four nights | 100% |
| E5 | B06 Recreation Center | Pool lights and heater on for ten nights | 100% |
| E6 | B07 Student Union | Small overnight load for two weeks | 94% |
| E3 | B02 Science & Engineering | Overnight load creeping up over five weeks | 19% |

So detection finds five of the six events almost completely, and most of what it flags is real. The test fails if any of these numbers drop below a safe level, so a later change can't quietly make detection worse.

### Design decisions

- **Normal is learned from the meter data only.** `buildings.csv` also has `base_kw` and `peak_kw`, but those are the numbers the data was generated from. Using them would be peeking at the answer, and a real campus wouldn't have them anyway. Only the opening hours come from `buildings.csv`.
- **Normal is the median, not the mean.** Waste happens on a few unusual nights. One waste night barely moves the median, but it would drag the mean up and partly hide itself. A test checks this directly: four nights at 10 kWh and one at 50 gives a normal of 10, not 18.
- **Weekdays and weekends get separate baselines.** Many buildings run lighter on weekends, so 3am on a Saturday is compared with other Saturdays at 3am, not with weeknights.
- **Weekends use `weekend_factor`.** A factor of 0 means the building is closed all weekend, so every weekend hour is off-hours. Any other factor means the building opens on weekends with its normal hours.
- **Residence halls have no off-hours.** They are open 0 to 24, so the clock rule never marks them closed, with no special case needed.
- **The waste threshold is 1.25 times normal.** In off-hours, buildings with no planted waste never go above about 1.24 times their normal reading. Planted waste runs from about 1.2 to 4.8 times normal. 1.25 sits just above everyday noise.
- **Only the amount above normal counts as waste.** The building would have used its normal amount anyway, so `extra_kwh` is the reading minus normal, not the whole reading.
- **Busy open hours are never waste.** A spike at noon on a weekday is normal use, so only off-hours readings can be flagged.
- **The default electricity rate is $0.30 per kWh.** That is about California's average commercial price (30.02 cents per kWh in August 2026, from the U.S. Energy Information Administration's *Electric Power Monthly*, Table 5.6.A). Campuses pay different rates, so the app has a slider from $0.05 to $0.50. Changing the rate changes the dollar amounts but never the order of the ranking, because cost is just extra kWh times the rate.

### Known limitations

- **Slow drift is hard to catch.** Event E3 creeps up over five weeks. Because it runs for so many nights, it pulls the median up with it, so normal rises along with the waste. A baseline learned from an earlier clean period would catch more of it.
- **Holidays count as normal weekdays.** Labor Day and fall break run on a weekend schedule, but detection doesn't know about holidays. It affects only a few days.
- **Small, steady waste below 25% of normal is missed** by design, to keep false alarms low.

## Course concepts

| Concept | Where it appears |
|---|---|
| Functions and modular design | `validation.py` splits loading, column checks, and row checks into small functions; Streamlit is kept out of the logic |
| Exception handling | `load_file` and `check_columns` raise `ValueError` with clear messages, and `app.py` catches it with `try/except` and shows the message in a red box instead of crashing |
| pandas boolean masks and filtering | Every row check in `validate` builds a True/False mask, copies the bad rows, and keeps the rest with `~mask` |
| Grouped aggregation | `groupby("building_id")["kwh"].transform("median")` in the impossible reading check, and the per-building, per-hour medians in `learn_baseline` |
| Reshaping with pivot tables | `daily_waste` uses `pivot_table` to turn hourly readings into a building by day grid of wasted cost for the heat map |
| Joining tables with merge | `mark_off_hours` merges in each building's opening hours; `flag_waste` merges the baseline back onto every reading |
| Unit testing with pytest | `tests/test_validation.py` and `tests/test_detection.py`, including tests that compare against the answer key |

## Future improvements

**Let staff match their own column names.** Right now a file must have `timestamp`, `building_id`, and `kwh` columns (small differences like `kWh` are fine). A file with headers like `date`, `meter`, and `usage` is rejected on purpose, because a wrong guess wouldn't crash. It would quietly produce cost numbers that look right but aren't, for example if `usage` were in kW instead of kWh. A better fix would let staff choose from a dropdown which of their columns is the timestamp, building, and kWh, so nothing is guessed.
