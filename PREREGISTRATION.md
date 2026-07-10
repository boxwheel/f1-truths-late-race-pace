# Frozen operational test (before data access)

Inherited prior: a driver's very-late personal fastest lap is associated with a
worse finishing position than a mid-race personal fastest lap, by roughly
0.5–1.5 positions; confidence 55%.

Primary sample: 1996–2024 race results with a recorded personal-fastest-lap lap,
positive grid position, and classified status (status text `Finished` or
`+N Lap(s)`). Fastest-lap timing is divided by the winner's completed laps.

- Exposure: very late, fraction >= 0.85.
- Reference: mid-race, fraction from 0.40 through 0.70 inclusive.
- Outcome: official finishing position (larger is worse).
- Frozen controls: five-position grid band and race fixed effects.
- Estimand: adjusted mean position difference, very late minus mid-race.
- Decision: GREEN only if the adjusted estimate is positive and its race-cluster
  bootstrap 95% CI excludes zero. Otherwise RED; REFUTED if the estimate is
  materially negative with its CI excluding zero.
- Uncertainty: 10,000 race-cluster bootstrap resamples, seed 20260710.
- Sensitivity: cutoffs 0.80/0.90 for late, mid windows 0.30–0.70 and 0.40–0.75,
  all drivers with a numeric classified position, continuous grid control, and
  exclusion of fastest-lap fractions >1.

No outcome data were queried before this document was written.

