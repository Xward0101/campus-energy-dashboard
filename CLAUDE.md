# Campus Energy Waste Dashboard (MSBA 270 Final Project)

## What this project is
A Streamlit dashboard for campus facilities and sustainability staff. It loads hourly building meter data, flags off-hours electricity use that breaks each building's normal pattern, and ranks buildings by estimated wasted cost so staff know where to act first. Demoed on a fictional campus (Alder Creek University) with synthetic data. No real university data.

This is a graded class project. The student (Xavier) must be able to explain every line of code, so how you help matters as much as what you produce.

## Working agreement (important)
- **Xavier writes the code** for `validation.py`, `detection.py`, and `app.py`.
- Your job: explain concepts, suggest structure (function names, inputs, outputs), show small examples of new ideas, review his code, help debug, and suggest tests.
- **Do not edit or create files unless Xavier explicitly asks.** When reviewing, describe problems and hints; let him make the fix.
- When he does ask you to write code, write one function at a time and explain it.
- Prefer hints and questions over handing over full answers.
- Keep explanations plain and beginner friendly; he is learning Python and Streamlit.

## Data flow
```
generate_data.py ──> meter_readings.csv ─┐
                     buildings.csv ──────┼──> validation.py ──> detection.py ──> app.py (Streamlit)
                                         │         │                 ▲              │
                                         │         └── problem report ─────────────>│
                                         │                           │              │
                                         │                           └── electricity rate (slider)
                                         └── solar_production.csv (stretch, into detection)
```

## Files
| File | Job | Status |
|---|---|---|
| `generate_data.py` | Makes all synthetic data (seed 42). Stands in for a real meter export. Not imported by the app. | Done (AI-written) |
| `validation.py` | Is this file usable? Load CSV or Excel, check columns and readings, return a cleaned table plus a problem report. | To build |
| `detection.py` | Where is the waste and what does it cost? Learn each building's normal pattern, flag off-hours waste, rank by cost. | To build |
| `app.py` | Streamlit interface only: upload, validation report, heat map, cost ranking, rate slider. No business logic here. | To build |
| `tests/` | pytest tests, one test file per module. | Generator tests done |
| `data/` | Generated files. See `data/README.md` for what each one is. | Done |

## Rules for the logic
- Keep all logic in plain Python modules so it can be tested with pytest. Streamlit only draws results.
- Expected input layout: columns `timestamp, building_id, kwh`, one row per building per hour. Accept `.csv` and `.xlsx` (first sheet).
- Wrong columns must produce a clear message (expected vs. found), never a crash.
- Detection must learn "normal" from the meter data. **Do not use `base_kw` or `peak_kw` from `buildings.csv`**; those are generator inputs and would be peeking at the answer.
- "Off-hours" comes from `open_hour`, `close_hour`, and `weekend_factor` in `buildings.csv`. Residence halls (open 0-24) have no off-hours.
- `planted_waste_*.csv` and `messy_issues.csv` are answer keys for tests and evaluation. **Never load them in the app.**
- Lead with cost, not emissions.

## Commands
```
python generate_data.py        # rebuild data/ (same output every time with seed 42)
python -m pytest               # run all tests
streamlit run app.py           # run the dashboard (once app.py exists)
```

## Out of scope for version one
Natural gas and heating, live meter connections, real university data, solar expansion planning, and automatic handling of other spreadsheet layouts (wide format, split date/hour, multiple sheets).

## Grading reminders
- Git history counts: suggest a commit after each piece works.
- AI help must be logged (task, prompt summary, what was kept or changed, how it was checked). Remind Xavier to log meaningful help.
- README must name at least three course concepts and where they appear in the code.

## Writing style for docs and README
No em dashes. Conversational but polished. Round percentages to whole numbers in prose.
