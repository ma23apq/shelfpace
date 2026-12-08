# Roadmap

One small pull request at a time. Each PR has tests and passes CI before the
next one starts.

| # | PR | What it adds | Status |
|---|----|--------------|--------|
| 1 | Calculator | `workload / (pace x time)`, finish time, pace factor | **this PR** |
| 2 | Example data + CLI | Made-up section profiles (YAML/JSON), `python -m shelfpace plan ...` | next |
| 3 | Monte Carlo | Ranges instead of single values for counts and pace; "chance of finishing by 6:30 with N people" | planned |
| 4 | SQLite log | Schema + functions to record a morning: section, day, unit counts, team size, start, finish, breaks | planned |
| 5 | Flask UI | Form to log a morning and view a plan; runs locally only | planned |
| 6 | Pace from logs | Estimate team-level pace per unit type from logged mornings (pandas) | planned |
| 7 | Regression model | scikit-learn model of finish time; only once there are enough logged mornings, and compared honestly against the plain calculator | planned |
| 8 | Recommendations | Suggest moving people between sections (for example, chilled helps meat after 5:30) | planned |

## Open questions (from the project owner's own knowledge)

These are needed to build realistic **made-up** example data. They are not
going into the repo as real data.

- Typical finish times for chilled and produce on the busiest day
- Typical volumes on quiet weekdays
- Whether usual finish times include breaks, and how long breaks are
- Whether colleagues start at the same time or are staggered
- Whether anything else competes for time during shelving (for example
  date checks or rotation)
