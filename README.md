# shelfpace

Estimate how many colleagues a supermarket department needs to shelve a
morning delivery before the store opens, and how fast they would need to work.

> **Status: early (v0.6.0).** A calculator, a Monte Carlo simulation, a
> morning log, a command-line tool and a small web app. It is
> a simple formula, not a prediction model, and every number in the examples
> is made up. See [docs/ROADMAP.md](docs/ROADMAP.md).

![Home page of the web demo](docs/images/home.png)

## Web app

```bash
pip install -e ".[dev]"
flask --app wsgi run
```

Open http://127.0.0.1:5000. The **Plan** and **Simulate** pages run on the
made-up example data. The **Log** page is password-protected and is for the
owner to record real mornings from a phone; see [docs/DEPLOY.md](docs/DEPLOY.md)
for hosting on PythonAnywhere and setting the password.

<img src="docs/images/simulate-phone.png" alt="Simulate page on a phone" width="300">

## Command line

```bash
python -m shelfpace plan examples/sections.json --day busy
```

```
Day: busy   Start: 04:00
Section  Work (h)  Team  Team finishes  Need by 06:30  Need by 07:00  Need by 08:00
-------  --------  ----  -------------  -------------  -------------  -------------
chilled  20.3      3     11:00          9              7              6
produce  15.8      2     12:15          7              6              4
meat     7.2       1     11:32          3              3              2
TOTAL    43.2      6     12:15          19             16             12
```

Options:

- `--day quiet` to see the quiet example day
- `--deadline 09:30` (repeatable) to plan for other deadlines
- `--breaks-before-deadline` if breaks are taken before the deadline

### With uncertainty (Monte Carlo)

Real mornings vary. Counts in the profile can be ranges such as `[11, 15]`,
and `pace_spread` says how much faster or slower a morning can go.

```bash
python -m shelfpace simulate examples/sections.json --day quiet --seed 1
```

```
Section  Work P10-P90 (h)  Team  Finish P50  Finish P90  Need by 06:30  Need by 07:00  Need by 08:00
-------  ----------------  ----  ----------  ----------  -------------  -------------  -------------
chilled  8.5-12.1          3     07:40       08:17       5              4              3
produce  4.6-8.2           2     07:34       08:28       4              3              2
meat     3.9-4.9           1     08:44       09:15       2              2              2
TOTAL    18.6-23.6         6     08:45       09:15       11             9              7

Chance the usual team has finished shelving by:
Section  06:30  07:00  08:00
-------  -----  -----  -----
chilled  0%     22%    88%
produce  15%    40%    87%
meat     0%     0%     16%
```

- **Finish P50 / P90**: the usual team is done by this time on half / 90%
  of simulated mornings (breaks included).
- **Need by**: people needed to finish on 80% of mornings. Change with
  `--confidence 0.9`.
- `--runs`, `--seed`, `--deadline` and `--breaks-before-deadline` also work.

The example file [examples/sections.json](examples/sections.json) is
**made up**. Copy it outside the repo (or into `data/private/`, which git
ignores) to try your own numbers.

### Logging real mornings

```bash
python -m shelfpace log add --section meat --team 1 --finish 10:55 --break 15 --units dolly=12
python -m shelfpace log list
python -m shelfpace log export data/private/mornings.csv
```

The log is a SQLite file in `data/private/` (or wherever `SHELFPACE_DB`
points on a server), never in the repository. It stores team size, never names. See [docs/LOGGING.md](docs/LOGGING.md).

## What it does today

For one section (for example meat, chilled or produce) you give:

- the delivery: how many of each unit type (cages, dollies, pallets...)
- a team-level **pace** per unit type: units one person shelves per hour, on average
- a fixed **overhead** in hours: work that takes about the same time every
  morning whatever the delivery size, such as date checks and rotation
- start time, deadline, and total break minutes for the team
- the current team size

It returns:

- workload in person-hours
- people needed to finish by opening (always rounded up)
- when the current team would finish
- how much faster than usual the current team would need to work

```python
from datetime import time
from shelfpace.calculator import LoadItem, plan_section

plan = plan_section(
    items=[LoadItem("dolly", 14)],
    pace={"dolly": 2.0},          # made-up example
    start=time(4, 0),
    deadline=time(6, 30),
    current_team=1,
)
print(plan.people_needed)              # 3
print(plan.finish_with_current_team)   # 11:00:00
```

## Rules this project follows

1. **Team-level numbers only.** Pace is an average for a section's team. The
   app never records, estimates or compares the speed of individual people.
2. **No confidential store data in this repository.** All example data is
   invented. Real logs stay on your own machine (see `.gitignore`).

See [docs/DATA_POLICY.md](docs/DATA_POLICY.md).

## Limitations

Read [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md) before trusting any number.
The main one: the calculator assumes twice the people means half the time,
which is not true in a crowded aisle.

## Development

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
ruff check .
pytest
```

CI runs the same lint and tests on every push and pull request.

## Licence

MIT. See [LICENSE](LICENSE).

This is a personal project. It is not affiliated with, or endorsed by, any
retailer.
