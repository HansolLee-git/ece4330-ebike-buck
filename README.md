# ECE 4330 — E-Bike Buck Converter (Group 4)

Synchronous buck converter that supplies an **18 V, 2 A** accessory rail from a 7-cell
Li-ion e-bike battery (**21–29.4 V**) at **50 °C** ambient. The duty cycle is set by
open-loop battery-voltage feedforward, `d = 18 / Vin`, compared with a 200 kHz sawtooth carrier.

This repository is the **repository package** of the design project (handout Section 7):
PLECS models, calculation scripts, results, bill of materials, datasheets, checklist and AI log.

---

## Design at a glance

| Item | Choice |
|---|---|
| Switching frequency | 200 kHz |
| Inductor | Codaca SPRH127-820M, 82 µH, DCR 143 mΩ max, I_sat 3.51 A |
| Output capacitor | TDK CAA573X7R1V157M670LJ, 150 µF, 35 V, ESR 2.2 mΩ |
| MOSFETs (high and low side) | onsemi NVTFS5C680NL, 60 V, 26.5 mΩ |
| Dead-time diode | Taiwan Semiconductor TSSW3U45H Schottky |
| Control | TLC555 carrier, LM311 comparator, LM4040 reference, UCC27211A half-bridge driver |
| Dead time | 40.2 ns |

## Results (all requirements met)

| ID | Requirement | Result (worst case) |
|---|---|---|
| R1 | V_o = 18 V ± 5 % | 17.66 V (−1.9 %), full load |
| R2 | ΔV_o ≤ 180 mV p-p | 1.9 mV |
| R3 | Δi_L ≤ 0.6 A p-p | 0.43 A at 29.4 V; CCM at light load |
| R4 | 16.2–19.8 V during 0.25 ↔ 2 A step at 24 V | 16.69–18.99 V |
| R5 | η ≥ 94 % full, ≥ 85 % light, at 24 V | 97.3 % / 98.1 % |
| R6 | T_j ≤ T_j,max − 25 °C at 50 °C | HS MOSFET 69.7 °C; inductor 76 °C; no heat sink |
| R7 | Ratings ≥ 1.5× voltage; L: I_sat ≥ 1.25 I_pk | 60 V / 35 V parts; I_sat 3.51 A ≥ 2.77 A |
| R8 | Height ≤ 20 mm | 8.05 mm (inductor) |
| S2 | Parts cost | $31.84 (`bom/BOM_group4.xlsx`) |

Full status and evidence for every requirement, rule and deliverable: [`checklist.md`](checklist.md).

---

## Folders

```
ece4330-ebike-buck/
├── models/                       PLECS models of the final design
│   ├── buck_load_step_nonparam.plecs   final circuit (R1–R4)
│   ├── buck_thermal.plecs              losses and thermal network (R5, R6)
│   └── buck_thermal_plecs/             thermal descriptions (.xml) of the semiconductors
├── scripts/                      Python: loss estimation, f_s / L / C sweeps, PLECS checks
├── config/                       sweep candidate settings
├── results/                      simulation exports and the figures made from them
│   ├── graph_scr/                  steady-state figures and metrics (R1–R3)
│   ├── load_step/                  load-step test (R4)
│   └── loss_estimation/            hand-calculated loss breakdown
├── bom/                          bill of materials
├── datasheet/                    datasheets of the parts in the BOM
├── appendix/                     inductor selection notes
├── ai_log/                       AI logs with index
├── checklist.md                  Appendix A final design checklist
└── archive/                      earlier work kept for traceability
    ├── models/                     sweep models and the R4 load-step variant
    ├── data/runs/, reports/        f_s / L / C sweep results (November 2026)
    ├── scripts/                    early test script
    └── docs/                       handout, requirement notes, figures, planning slides
```

---

## Reproduce the results

| Result | Model / data | How |
|---|---|---|
| f_s and L/C study | `archive/models/buck_param.plecs`, `archive/models/buck_load_step_param.plecs` | `python scripts/run_candidate_sweep.py`, then `python scripts/summarize_candidate_sweep.py` (earlier runs: `archive/data/runs/`) |
| Steady state, R1–R3 | `models/buck_load_step_nonparam.plecs` → `results/loadR9Ohm_rev.csv`, `results/loadR72Ohm_rev.csv` | see the note below, then `python results/graph_scr/plot_sim_results.py` |
| Load step, R4 | `archive/models/buck_load_step_r4.plecs` → `results/load_step/load_step_24V.csv` | run the model in PLECS, save the scope data as CSV, then `python results/load_step/plot_load_step.py` |
| Loss breakdown | datasheet values inside the script | `python scripts/plot_component_losses.py` |
| Efficiency R5 and thermal R6 | `models/buck_thermal.plecs` | open in PLECS, set `Vin` and `Rload` under Simulation → Simulation Parameters → Initialization, run |

**Steady-state runs (R1–R3).** In `buck_load_step_nonparam.plecs` set *Step to 24V* time = 0.03 s,
*Step to 29.4V* time = 0.06 s, stop time = 0.09 s, max step = 5e-7 s, relative tolerance = 1e-4.
The load switch S2 connects 72 Ω when its gate is 1 and 9 Ω when it is 0 (set the *After* value of Step2).
Save the scope data as CSV (Scope → File → Save data) under the file names above.

The thermal model finds its `.xml` files in `models/buck_thermal_plecs/` automatically;
keep the folder next to the model.

---

## Setup (once)

1. Install **PLECS Standalone 5.0.6**, **Python 3.11+** and **Git**.
2. `pip install matplotlib numpy`
3. Clone the repo into a normal folder (not Dropbox / OneDrive):
   ```bash
   git clone https://github.com/HansolLee-git/ece4330-ebike-buck.git
   ```
4. For the sweep scripts only: in PLECS, **Preferences → General → enable RPC interface, port 1080**,
   then check the connection with `python scripts/test_plecs.py`.

---

## Team workflow

1. **`git pull` before you start working.** Every time.
2. **Tell the team chat before you edit a `.plecs` file**, and push as soon as you're done.
   Only one person edits a model at a time. Close an old copy in PLECS without saving it.
3. `git add <files>` → `git commit -m "what you did"` → `git push`.
   If the push is rejected, `git pull` first, then push again.
4. **Never use `git push --force`.** It can erase your teammates' work.
5. New sweeps write to `data/runs/<date>_<label>_<initials>/`. Never edit data that has been pushed;
   run again instead.

| Problem | Fix |
|---|---|
| `ConnectionRefusedError` | PLECS isn't open, or RPC isn't enabled on port 1080. |
| Conflict in a `.plecs` file after `git pull` | Don't edit the file by hand. Ask in the team chat, then `git checkout --theirs models/<file>.plecs`, `git add`, `git commit`, and redo your change in PLECS. |
| Any Git message you don't understand | Stop and ask in the team chat before trying commands from the internet. |
