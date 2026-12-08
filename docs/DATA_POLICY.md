# Data policy

## Team level only

- Pace is stored and calculated per **section team**, never per person.
- The app does not record names, staff numbers, or who worked on which cage.
- Logged mornings record team size, not team members.
- Features that would rank, compare or time individual colleagues will not
  be accepted.
- The log's `notes` field is free text. Do not write names in it.
- A test checks that the log tables have no name or person columns.

## No confidential data in the public repository

- All data committed to this repository is **made up** for examples and tests.
- Real logs live in a local SQLite file that is ignored by git (`*.db`,
  `*.sqlite3`, `data/private/`).
- Do not commit: store names or numbers, real delivery volumes, real rotas,
  internal documents, screenshots of internal systems, or anything you have
  been told is confidential.
- The default log location is `data/private/shelfpace.db`. Exported CSVs
  should go in `data/private/` too.
- On a hosted server, the log database lives outside the repository folder
  (`SHELFPACE_DB`, see docs/DEPLOY.md) and only the owner can log in. The
  public pages show made-up example data only.
- Secrets (secret key, password hash) are set on the server and never
  committed.
- Delivery counts in the log are what the owner counts on the shop floor as
  part of the job, not figures copied from store systems.
- If in doubt, leave it out.
