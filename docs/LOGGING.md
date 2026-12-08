# Logging real mornings

The log turns guesses into measurements. Later PRs use it to work out each
section's real pace and fixed overhead.

**Your log never goes in the repository.** Locally it is saved to
`data/private/shelfpace.db`, which git ignores. On a server it is saved where
`SHELFPACE_DB` points, outside the repository folder. Never commit it, attach
it to an issue, or paste it into a pull request.

## Recording a morning

**On a phone:** log in on the web app's **Log** page, pick the section, fill in
the boxes and press Save. The form remembers the last section you used.

**From the command line,** one entry per section per morning:

```bash
python -m shelfpace log add --section chilled --team 3 --finish 11:10 --break 45 --units cage=17
python -m shelfpace log add --section meat --team 1 --finish 10:55 --break 15 --units dolly=12
python -m shelfpace log add --section produce --team 2 --finish 11:00 --break 45 \
    --units big_tray_pallet=5 small_tray_pallet=2 flower_pallet=1 banana_pallet=2 \
            boxed_dolly=3 salad_dolly=2
```

- `--date` defaults to today. Use `--date 2030-01-04` for an earlier morning.
- `--start` defaults to 04:00.
- `--break` is the **total** for the team, e.g. 30 + 15 = 45.
- `--team` is a number. Never record who was on the team.
- `--notes` is for unusual mornings ("late lorry", "extra rotation").
  **Do not write names.**
- Made a mistake? Run the same command again with `--replace`, or
  `log delete --section meat --date 2030-01-04`.

## What to count as "finish"

The time the section's delivery is shelved **and** the usual date checks and
rotation are done. Be consistent: if you count it differently one day, the
model learns noise.

## Use the same unit names every time

Use the unit types from your profile file (`cage`, `dolly`,
`big_tray_pallet`...). `cage` and `cages` would be treated as different
things.

## Log quiet days too

Pace and fixed overhead can only be separated with a mix of busy **and**
quiet mornings. Aim for at least a few of each before PR 7.

## Looking at your data

```bash
python -m shelfpace log list
python -m shelfpace log list --section meat
python -m shelfpace log export data/private/mornings.csv
```

The CSV has one column per unit type and an `observed_work_hours` column
(team x elapsed time - breaks), ready for pandas.

## Backups

The database is one file. Copy `data/private/shelfpace.db` somewhere safe now
and then. Deleting it deletes your log.
