# Campus Energy Waste Dashboard

## Future improvements

### Let staff match their own column names

Right now the dashboard expects three columns: `timestamp`, `building_id`, and `kwh`. Headers are tidied first, so small differences like `kWh` or a stray space still work. But a file whose headers say `date`, `meter`, and `usage` is rejected with a message showing the expected and found columns.

That can feel picky, since `date` and `timestamp` clearly mean the same thing. We chose not to guess on purpose. A wrong guess doesn't crash. It quietly produces cost numbers that look right but aren't. For example, `meter` might hold building names instead of IDs, and `usage` might be in kW instead of kWh. A clear error is safer than a confident wrong answer.

A better fix would be to let the user decide. When the columns don't match, the app could show a dropdown for each required column ("Which of your columns is the timestamp?") and let the staff member pick. Staff stay in control, nothing is guessed, and files from different meter systems can still be used.
