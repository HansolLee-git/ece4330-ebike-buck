# Appendix A: Final Design Checklist

Source: handout Appendix A. Status: ✅ done · ⚠️ partly done · ☐ open.
Evidence points to a file in this repository or to the paper (table/figure label).
Draft 2026-12-04; the verification and parts lead checks every row before submission.

## Requirements

| ID | Requirement | Target | Result (worst case) | Evidence | Status |
|---|---|---|---|---|---|
| R1 | Output voltage, all six operating points | 17.1 to 18.9 V | 17.66 V (−1.9 %), full load; 17.95 V light load | `results/graph_scr/metrics.csv`, `sim_full_load.pdf`, `sim_light_load.pdf`; paper `tab:sim_criteria` | ✅ |
| R2 | Output voltage ripple, all operating points | ≤ 180 mV pk-pk | 1.9 mV at 29.4 V | same as R1 | ✅ |
| R3 | Inductor ripple at worst case; light-load mode stated | ≤ 0.6 A pk-pk | 0.43 A at 29.4 V; light load stays in CCM (i_L,min = 37 mA) | same as R1 | ✅ |
| R4 | Load step 0.25 → 2.0 A and back, 24 V | 16.2 to 19.8 V | 16.69 V min (0.25 → 2 A), 18.99 V max (2 → 0.25 A); hand estimate ΔI·√(L/C) = 1.29 V | `archive/models/buck_load_step_r4.plecs`, `results/load_step/` | ✅ |
| R5 | Efficiency at 24 V | ≥ 94 % full, ≥ 85 % light | 97.3 % / 98.1 % (gate drive and controller not included) | `models/buck_thermal.plecs` (Vin = 24, Rload = 9 / 72) | ✅ |
| R6 | Junction temperatures; L and C within ratings | T_j ≤ T_j,max − 25 °C at 50 °C ambient | HS MOSFET 69.7 °C (limit 150 °C); inductor 76 °C (rating 125 °C); no heat sink | `scripts/plot_component_losses.py`, `models/buck_thermal.plecs`; paper `tab:thermal` | ✅ |
| R7 | Component ratings | V ≥ 1.5 × max voltage; L: I_sat ≥ 1.25 I_pk, I_rated ≥ I_rms | MOSFET and D_L 60 V (2.0×); C 35 V (1.9×); I_sat 3.51 A ≥ 2.77 A; 2.5 A ≥ 2.0 A | `datasheet/`, `bom/BOM_group4.xlsx` | ✅ |
| R8 | Height and board area | ≤ 20 mm; area reported | Tallest part: inductor 8.05 mm max. Footprint of the BOM parts ≈ 3.1 cm² (L 151, C 47, 2 × MOSFET 22, D_L 7, UCC27211A 16, TLC555 29, LM311 29, LM4040 7 mm²), bias supply and passives not included | `datasheet/` | ✅ |

## Duty cycle, cost and system

| ID | Requirement | Target | Result | Evidence | Status |
|---|---|---|---|---|---|
| S1 | Feedforward duty cycle with carrier comparison; PWM controller and gate driver in BOM | Implemented and listed | d = V_o,ref / V_in compared with a 200 kHz sawtooth in PLECS; TLC555 carrier, LM311 comparator, LM4040 reference, UCC27211A gate driver | `models/buck_load_step_nonparam.plecs`, `bom/BOM_group4.xlsx` | ✅ |
| S2 | Total parts cost | Reported; expensive parts justified | $31.84 (BOM, qty 1). Output capacitor $20.76 = 65 % of the total: low ESR (2.2 mΩ), no wear-out at 50 °C, and C ≥ L (µH→µF) for R4. A 150 µF / 35 V polymer capacitor would cost about $1–2 and still meet R2, but its ESR raises the ripple and its life is temperature-limited | `bom/BOM_group4.xlsx` | ⚠️ write justification in the paper |

## Design rules

| ID | Rule | Evidence | Status |
|---|---|---|---|
| D1 | Real parts with part numbers, datasheets, prices and dates | `bom/BOM_group4.xlsx`, `datasheet/` | ⚠️ BOM misses the Schottky D_L (TSSW3U45H), the dead-time logic and the bias supply; write full MPNs (UCC27211ADRMR, LM4040A25IDBZT, NVTFS5C680NLWFETAG); LM311DR link points to UMW, not TI |
| D2 | No pre-built converters or integrated-switch regulators | BOM: discrete MOSFETs with an external gate driver | ✅ |
| D3 | Inductor checked as in rule D3 (L at I_pk, I_sat, I_rated, DCR loss, core loss) | `appendix/inductor_selection.md`, `scripts/plot_component_losses.py` | ✅ I_pk = 2.21 A is 63 % of I_sat (3.51 A at −20 % L). Linear worst case: L(I_pk) ≥ 82 × (1 − 0.2 × 0.63) ≈ 72 µH, giving Δi_L ≤ 0.49 A < 0.6 A. I_rated 2.5 A ≥ I_rms 2.0 A; DCR 574 mW; core 12 mW |
| D4 | Thermal method, all five steps, including PLECS thermal simulation | paper `tab:thermal`; `models/buck_thermal.plecs` | ✅ |
| D5 | Every claim calculated and simulated | paper `tab:sim_criteria`, `tab:thermal` | ✅ |
| D6 | Every number traceable | this repository (see README, "Reproduce the results") | ⚠️ check numbers in the final paper |

## Decisions and deliverables

| # | Item | Where | Status |
|---|---|---|---|
| 1 | Switching frequency: at least two frequencies compared with numbers | paper; `archive/data/runs/` (200 kHz vs 500 kHz candidates) | ⚠️ confirm in paper |
| 2 | One more tradeoff justified with numbers | paper | ☐ |
| 3 | Heat sink decision justified by calculation | paper `tab:thermal` (margin ≥ 48 °C, no heat sink) | ✅ |
| 4 | Every gap above 5 % between predicted and simulated values explained | paper (LS MOSFET loss: reverse recovery and Schottky D_L; inductor: load current) | ✅ |
| 5 | PLECS files run on another computer | `models/`; thermal XML files in `models/buck_thermal_plecs/` | ☐ test on a teammate's PC |
| 6 | Exported AI log with index; AI-use statement in the paper | `ai_log/`, paper | ⚠️ all members' logs and index |
| 7 | Paper within 6 pages, in the template, guidance text removed | paper | ☐ |
| 8 | Every member can explain every design choice and key number | final exam | ☐ |
