# shelfpace

Estimate how many colleagues a supermarket department needs to shelve a
morning delivery before the store opens, and how fast they would need to work.

> **Status: early (v0.1.0).** Only the calculator exists so far. It is
> a simple formula, not a prediction model, and the pace numbers in it are
> made up. See [docs/ROADMAP.md](docs/ROADMAP.md).

## What it does today

For one section (for example meat, chilled or produce) you give:

- the delivery: how many of each unit type (cages, dollies, pallets...)
- a team-level **pace** per unit type: units one person shelves per hour, on average
- start time, opening time, and break minutes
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
