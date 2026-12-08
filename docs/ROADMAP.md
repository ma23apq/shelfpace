# Roadmap

One small pull request at a time. Each PR has tests and passes CI before the
next one starts.

| # | PR | What it adds | Status |
|---|----|--------------|--------|
| 1 | Calculator | `workload / (pace x time)`, finish time, pace factor | done |
| 2 | Example data + CLI | Made-up section profiles (JSON), `python -m shelfpace plan ...`, several deadlines, team break minutes | done |
| 3 | Monte Carlo | Ranges instead of single values for counts and pace; "chance of finishing by 6:30 with N people", `simulate` command | done (v0.3.0) |
| 4 | Fixed overhead | `overhead_hours` per section for date checks and rotation, in plan and simulate | done |
| 5 | SQLite log | `log add/list/export/delete`: section, date, unit counts, team size, start, finish, team break minutes. Local only, no names | done |
| 6 | Flask web app | Public demo (plan, simulate) on made-up data; password-protected phone-friendly log; PythonAnywhere deploy guide | **this PR** |
| 7 | Pace from logs | Estimate team-level pace per unit type **and fixed overhead** from logged mornings (pandas). Needs both busy and quiet mornings | planned |
| 8 | Regression model | scikit-learn model of finish time; only once there are enough logged mornings, and compared honestly against the plain calculator | planned |
| 9 | Recommendations | Quiet days: suggest moving people between sections. Busy days, when every section is short: suggest priorities and how many extra people each deadline needs | planned |

## Answered by the project owner (kept as general shape, not real numbers)

- Busy days are several times over the capacity of the usual team; all
  fresh sections finish well after opening.
- Quiet days are much smaller, roughly a third to a half of a busy day.
- Breaks differ per person (15 or 30 minutes), so breaks are recorded as a
  team total.

- Everyone starts at the same time, so one start time per morning is enough.
- Date checks and rotation happen in every section and take about the same
  time all week, so they are a fixed overhead. Cardboard mainly affects
  sections with cages and grows with the delivery, so it belongs in pace.
