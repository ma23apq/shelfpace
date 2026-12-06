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
4. **No setup or clear-up time.** Moving cages to the shop floor, cardboard
   and cage returns are not counted separately. They should be folded into
   pace for now.
5. **Breaks are a single block** taken out of the available time.
6. **Opening time is the deadline.** It may be more useful to aim for
   "aisles clear" before opening. Choose the deadline you actually care about.
7. **Example pace numbers are invented.** They are not measurements from any
   real store.

None of these numbers should be used to judge an individual. The app only
works at team level.
