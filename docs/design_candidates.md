# Design Candidates: L, C and MOSFET Criteria

Last updated: 2026-11-19
Source run: `data/runs/2026-11-19_fs200k-500k-candidates_hl/`
Full table (all 50 designs): `reports/2026-11-19_fs200k-500k-candidates_hl/candidate_summary.csv`
(not in git; rebuild with `python scripts/summarize_candidate_sweep.py 2026-11-19_fs200k-500k-candidates_hl`)
Scripts: `scripts/run_candidate_sweep.py`, `scripts/summarize_candidate_sweep.py`

> All numbers come from the **ideal, lossless** model (ideal switch and diode,
> no ESR, DCR or switch resistance). They screen L and C for R1 to R4 only.
> R5 (efficiency), R6 (thermal) and R7 (ratings) still need real parts.

## 1. What the sweep covered

| Item | Value |
|---|---|
| Frequencies | 200 kHz and 500 kHz, 5 x 5 L-C grid each (`config/sweep_candidates.toml`) |
| Steady state | Vin = 29.4 V, full load (9 Ohm) and light load (72 Ohm): R1, R2, R3 |
| Load step | Vin = 24 V, 0.25 -> 2.0 A at 10 ms, back to 0.25 A at 20 ms: R4 |
| Not covered | R1 and R2 at 21 V and 24 V (29.4 V is the worst case for both) |

## 2. Findings

- 17 of 25 designs pass R1 to R4 at each frequency.
- Smallest L fails (56 uH at 200 kHz, 22 uH at 500 kHz): R3 ripple > 0.6 A, and
  light-load DCM pushes Vo above 18.9 V (R1).
- Second-smallest L (68 uH, 27 uH) passes but runs light load in DCM
  (Vo light = 18.13 V, 18.16 V). With -20 % L tolerance it falls into the failing row.
- R2 never limits: Vo ripple <= 4 mV against 180 mV.
- R4 sets the minimum C. The deviation follows dV ~ dI * sqrt(L / C) with dI = 1.75 A,
  so more margin means more C (or less L, which R3 and DCM limit).
- 200 kHz and 500 kHz give near-identical R1 to R4 results, because the candidates
  scale with fs. The choice between them is decided by R5, R6, size and cost.
- Start-up ringing before the step: the sweep's settle check (Vo_pre_pp <= 7 mV) used only
  20 switching periods, shorter than one LC period, so it could not see slow ringing.
  The main-pick waveforms show 19 mV (200 kHz) and 1 mV (500 kHz) of leftover ringing
  at the step, small against the ~0.5 V R4 margin. The check now uses a 2 ms window.

Waveforms and plots of the main picks: `data/runs/2026-11-19_waveforms-main-picks_hl/`
(made by `scripts/plot_design_waveforms.py`).

## 3. Suggested candidates

R4 margin = distance from the step extremes to the band 16.2 to 19.8 V (smaller side).

| fs | L (uH) | C (uF) | Role | Light-load mode | Vo full (V) | Vo light (V) | dVo (mV pk-pk) | diL full (A pk-pk) | Step Vo min (V) | Step Vo max (V) | R4 margin (V) | iL peak (A) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 200 kHz | **82** | **150** | **Main pick** | CCM | 17.939 | 17.992 | 2.0 | 0.424 | 16.76 | 19.22 | 0.56 | 3.55 |
| 200 kHz | 82 | 120 | Cheaper, smaller C | CCM | 17.939 | 17.992 | 2.4 | 0.424 | 16.64 | 19.37 | 0.43 | 3.53 |
| 200 kHz | 82 | 180 | Most margin | CCM | 17.939 | 17.992 | 1.7 | 0.424 | 16.87 | 19.10 | 0.67 | 3.54 |
| 200 kHz | 100 | 180 | Lower ripple, larger L | CCM | 17.939 | 17.992 | 2.1 | 0.348 | 16.76 | 19.22 | 0.56 | 3.51 |
| 500 kHz | **33** | **56** | **Main pick** | CCM | 17.939 | 17.992 | 1.9 | 0.422 | 16.72 | 19.27 | 0.52 | 3.54 |
| 500 kHz | 33 | 47 | Cheaper, smaller C | CCM | 17.939 | 17.992 | 2.2 | 0.422 | 16.61 | 19.39 | 0.41 | 3.53 |
| 500 kHz | 33 | 68 | Most margin | CCM | 17.939 | 17.992 | 1.6 | 0.422 | 16.83 | 19.14 | 0.63 | 3.54 |
| 500 kHz | 39 | 68 | Lower ripple, larger L | CCM | 17.939 | 17.992 | 1.3 | 0.357 | 16.74 | 19.25 | 0.54 | 3.52 |

Steady values are at Vin = 29.4 V; step values at Vin = 24 V.

### Why these

- **L = 82 uH / 33 uH, not 68 / 27 uH:** with -20 % inductor tolerance, 82 -> ~66 uH
  still passes R3 and R1; 68 -> ~54 uH lands in the failing 56 uH row.
- **Tolerance check (estimated from neighbouring grid cells, not simulated):** with
  L +20 % and C -20 % together, 82/150 behaves like ~98/120 (the 100/120 cell passes,
  0.28 V margin) and 33/56 like ~40/45 (39/47 passes, 0.29 V). The cheaper options
  82/120 and 33/47 drop to ~0.14 V margin in that case.
- **Inductor (R7):** iL peak is ~3.6 A during the load step, so Isat >= 1.25 x 3.6
  = **4.5 A**. Rated (RMS) current >= 2.0 A plus margin.

## 4. MOSFET selection criteria

Hand calculations from the duty cycle and simulated ripple. Same for both
frequencies (the ripple is the same).

### Current stress

| Condition | D | diL (A) | I_rms (A) | I_peak (A) | I at turn-on (A) |
|---|---|---|---|---|---|
| 21 V, full load (MOSFET worst case) | 0.857 | 0.16 | **1.85** | 2.08 | 1.92 |
| 24 V, full load (R5 condition) | 0.750 | 0.27 | 1.73 | 2.14 | 1.86 |
| 29.4 V, full load (highest voltage) | 0.612 | 0.42 | 1.57 | 2.21 | 1.79 |
| 24 V load step (simulated) | - | - | - | **3.6** | - |
| Light load (0.25 A) | 0.61-0.86 | 0.16-0.42 | 0.22-0.24 | 0.46 | ~0.1 |

### Criteria

| Parameter | Target | Reason |
|---|---|---|
| Type | N-channel, high side, bootstrap gate driver | P-channel: 2-3x R_DS(on) for the same size, and Vin up to 29.4 V exceeds the usual +-20 V V_GS limit, so the gate needs a clamp |
| V_DSS | **>= 44 V -> use 60 V parts** | R7: 1.5 x 29.4 V. 40 V parts fail |
| I_D continuous | >= ~5 A at 25 degC case | Never the limit for a 60 V power MOSFET; heat is |
| I_D pulsed | >= 3.6 A | Load-step peak |
| R_DS(on) at V_GS = 10 V, 25 degC | **~5 to 30 mOhm** | Hot R_DS(on) ~1.5x. At 21 V, P_cond = 3.43 A^2 x R_DS(on),hot: 30 mOhm -> ~0.15 W. Below ~10 mOhm saves < 0.05 W but raises Qg and Coss |
| Qg total at 10 V | <= ~20 nC (200 kHz), **<= ~10 nC (500 kHz)** | Gate loss = Qg x 10 V x fs; a fixed loss that hurts light-load efficiency |
| Switching | t_r + t_f <~ 20 ns, Coss(25-30 V) <~ 300 pF | P_sw ~ 0.5 x Vin x Io x (t_r + t_f) x fs: ~0.12 W at 200 kHz, ~0.29 W at 500 kHz (29.4 V, 2 A) |
| Gate drive | Standard level, R_DS(on) specified at 10 V | Driver supply ~10-12 V |
| Thermal (R6) | Tj <= Tj,max - 25 degC (125 degC for 150 degC parts, 150 degC for 175 degC parts) | 50 degC ambient leaves 75-100 K. Expected ~0.3 W (200 kHz) to ~0.45 W (500 kHz) at 21 V full load, so R_thJA <= ~170 K/W. Prefer Tj,max = 175 degC |
| Package | SuperSO8 / PowerPAK SO-8 / TSDSON-8 / DPAK, or TO-220 laid flat | R8: <= 20 mm tall. Avoid SOT-23 (R_thJA ~250 K/W) |

### Loss budget (R5, Vin = 24 V)

- Full load: total loss <= 2.3 W. Suggested MOSFET share <= 0.5 W
  (Schottky diode ~0.25 W, plus inductor DCR and core loss, capacitor ESR).
- Light load: total loss <= 0.79 W, dominated by fixed losses. At 500 kHz the MOSFET
  gate and Coss loss is ~0.1 W, plus the diode capacitance loss, so low-Qg parts
  matter more there.

### Distributor search filter

> N-channel MOSFET, V_DSS = 60 V, R_DS(on) <= 30 mOhm at V_GS = 10 V,
> Qg <= 20 nC (<= 10 nC for 500 kHz), Tj,max = 175 degC,
> package SuperSO8 / PowerPAK SO-8 / TSDSON-8 / DPAK, sorted by price.

Rank by **R_DS(on) x Qg** (lower is better), then check R_thJA and hot R_DS(on)
in the datasheet for R6 at 21 V full load.

### Companion parts

- Gate driver: bootstrap high-side driver; the controller allows max duty > 0.86 (S1).
- Diode: 60 V Schottky, >= 3 A. It conducts most (1 - D = 0.39) at 29.4 V.

## 5. Next steps

- [ ] Pick the frequency (200 or 500 kHz) after a first R5 loss estimate with real parts.
- [ ] Choose real L, C, MOSFET and diode parts; add DCR, ESR, R_DS(on), Vf to the model.
- [ ] Re-run R1 to R4 for the chosen design with real parts and tolerances (L +-20 %, C -20 %).
- [ ] Replace the Pulse Generator with a duty-vs-carrier comparator (S1).
