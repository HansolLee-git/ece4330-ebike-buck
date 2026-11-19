# Notes: 2026-11-19_fs200k-500k-candidates_hl

- 200 kHz and 500 kHz candidate grids (5 x 5 each), steady at 29.4 V (R1-R3) and load step at 24 V (R4).
- 17 / 25 pass R1-R4 at each fs. Smallest L fails R1 + R3 (DCM); C is set by R4, not R2.
- Main picks: **200 kHz: 82 uH / 150 uF**, **500 kHz: 33 uH / 56 uF** (R4 margin ~0.5 V, CCM at light load).
- Full candidate list, values and MOSFET criteria: `docs/design_candidates.md`.
