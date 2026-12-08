# Assumptions and limitations

The calculator is deliberately simple. These are the places it is likely to
be wrong. Later PRs will try to measure how wrong.

1. **Linear scaling.** Doubling the team is assumed to halve the time. In
   practice people share aisles, cages and the lift, so extra people help less
   than this. The calculator is therefore optimistic for bigger teams.
2. **Every unit of a type is the same.** A "mixed cage" can be quick or slow
   depending on what is in it. Monte Carlo (PR 3) will model this as a range.
3. **Pace is fixed.** People tire, and the pace at 4:00 is not the pace at
   6:15. Not modelled.
4. **Fixed overhead is the same every morning.** Date checks and rotation are
   modelled as a fixed number of hours per section (`overhead_hours`),
   whatever the delivery size. The project owner reports these stay about the
   same through the week. Work that grows with the delivery, such as
   cardboard from cages, belongs in the pace instead. In the simulation the
   overhead is not drawn from a range and is not affected by the pace factor.
   Splitting overhead from pace needs both busy and quiet mornings; with only
   one kind of day, the overhead gets hidden inside the pace and quiet-day
   predictions come out too early.
5. **Breaks are a team total, spread evenly.** A team with 15 + 30 minutes
   of breaks is treated as each person losing 22.5 minutes. By default breaks
   are assumed to happen *after* the deadline, so they delay the finish time
   but do not reduce the people needed. Use `--breaks-before-deadline` if
   that is wrong for you.
6. **Opening time is the deadline.** It may be more useful to aim for
   "aisles clear" before opening. Choose the deadline you actually care about.
7. **Totals add up rounded people.** The TOTAL row adds each section's
   rounded-up number, which assumes people are not split across sections.
8. **Monte Carlo ranges are guesses too.** Counts are drawn evenly from
   their range, and each morning gets one pace factor from a triangular
   distribution (most likely the usual pace). Real data may look different;
   PR 6 will check this against logged mornings.
9. **Sections are independent in the simulation.** In reality a bad morning
   (late lorry, short staff) may hit every section at once, which would make
   the TOTAL row's spread wider than shown.
10. **"Chance of finishing" and "Finish P50" treat breaks differently.**
    Finish times always include breaks. The chance and "Need by" columns
    only count breaks if `--breaks-before-deadline` is set, matching the
    `plan` command.
11. **Everyone starts at the same time.** One start time per morning.
12. **Logged hours assume the whole team works from start to finish.**
    `observed_work_hours` is team size x (finish - start) - breaks. If someone
    leaves early or arrives to help, the log over- or under-counts. Use
    `--notes` for those mornings so they can be checked or left out later.
13. **Example pace numbers are invented.** They are not measurements from any
   real store.

None of these numbers should be used to judge an individual. The app only
works at team level.
