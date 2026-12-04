# ECE 4330 — E-Bike Buck Converter

Synchronous buck converter that supplies an 18 V, 2 A accessory rail from a
7-cell Li-ion e-bike battery (21–29.4 V), with open-loop battery-voltage feedforward.
This repository is the **repository package** of the design project: PLECS models,
calculation scripts, results, bill of materials, datasheets and the AI log.

---

## Repository package (handout Section 7)

| Item | Where |
|---|---|
| PLECS models | `models/` |
| Calculation and plotting scripts | `scripts/`, `results/graph_scr/` |
| Simulation results used in the paper | `results/` |
| Bill of materials | `bom/BOM_group4.xlsx` |
| Datasheets of the selected parts | `datasheet/` |
| AI log | `ai_log/` |
| Final checklist (Appendix A) | `checklist.md` |

---

## Folders

```
ece4330-ebike-buck/
├── models/        PLECS models (.plecs)
│   └── buck_thermal_plecs/   thermal descriptions (.xml) used by buck_thermal
├── scripts/       Python scripts: sweeps, loss estimation, PLECS checks
├── config/        sweep candidate settings
├── results/       final simulation exports and the figures made from them
│   ├── graph_scr/        steady-state figures and metrics (R1–R3)
│   ├── load_step/        load-step test (R4)
│   └── loss_estimation/  hand-calculated loss breakdown figure
├── bom/           bill of materials
├── datasheet/     datasheets of the parts in the BOM
├── appendix/      supporting notes (inductor selection)
├── ai_log/        AI log with index
└── archive/       earlier sweeps and reports, sweep/test models (models/), docs/ (handout, notes, figures, slides)
```

---

## Reproduce the results in the paper

| Paper item | Model / data | Command |
|---|---|---|
| Frequency and L/C study | `archive/models/buck_param.plecs`, `archive/models/buck_load_step_param.plecs` | `python scripts/run_candidate_sweep.py`, then `python scripts/summarize_candidate_sweep.py` (results of earlier runs: `archive/data/runs/`) |
| Steady-state waveforms and R1–R3 table | `models/buck_load_step_nonparam.plecs` → `results/loadR9Ohm_rev.csv`, `results/loadR72Ohm_rev.csv` | `python results/graph_scr/plot_sim_results.py` |
| Load step (R4) | `archive/models/buck_load_step_r4.plecs` (24 V; 72 → 9 Ω at 30 ms, back at 60 ms) → `results/load_step/load_step_24V.csv` | `python results/load_step/plot_load_step.py` |
| Loss breakdown (hand calculation) | datasheet values in the script | `python scripts/plot_component_losses.py` |
| Thermal simulation (R6) and efficiency (R5) | `models/buck_thermal.plecs` | open in PLECS, set `Vin` and `Rload` in Simulation Parameters → Initialization, run |

The scope exports in `results/` were saved from PLECS (Scope → File → Save data as CSV).
`results/data.csv` (250 MB) is not in Git.

---

## Setup (once)

1. Install **PLECS Standalone 5.0.6**, **Python 3.11+** and **Git**.
2. `pip install matplotlib numpy` (only for the plotting scripts).
3. Clone the repo into a normal folder (not Dropbox / OneDrive):
   ```bash
   git clone https://github.com/HansolLee-git/ece4330-ebike-buck.git
   ```
4. In PLECS: **Preferences → General → enable RPC interface, port 1080** (needed by the sweep scripts).
5. With PLECS open, check the connection:
   ```bash
   python scripts/test_plecs.py
   ```

---

## Team rules

1. **`git pull` before you start working.** Every time.
2. **Tell the team chat before you edit a `.plecs` file**, and push as soon as you're done.
   Only one person edits a model at a time.
3. **To try different values, change the script, not the schematic.**
4. **Every sweep saves to a new folder** in `data/runs/`. Never overwrite or edit old data.
5. **Don't put this folder in Dropbox / OneDrive / Google Drive.** GitHub is our shared copy.

---

## Everyday Git: 3 commands

```mermaid
flowchart LR
    A["git pull<br/>(get latest)"] --> B["Work<br/>(edit, simulate)"]
    B --> C["git add .<br/>git commit -m 'what I did'"]
    C --> D["git push<br/>(share)"]
```

```bash
git pull                                   # 1. before you start
# ... work ...
git add .
git commit -m "Add 100 kHz sweep results"  # 2. say what you did
git push                                   # 3. share it
```

If `git push` is rejected, someone pushed before you. Run `git pull`, then `git push` again.

> ⚠️ **Never use `git push --force`** (or `-f`). It can permanently erase your teammates' work.

---

## How a simulation works

Python does not change the circuit. It sends **parameter values** to PLECS, runs
the model, and saves the results.

```mermaid
flowchart LR
    S["run_param_study.py<br/>(lists of fs, L, C,<br/>Vin, Rload)"] -- "values for one run" --> P["PLECS<br/>buck_param.plecs"]
    P -- "Vo, iL waveforms" --> S
    S -- "saves" --> D["data/runs/2026-11-14_fsLC-sweep_hl/<br/>results.csv + meta.json"]
    D --> R["summarize_param_study.py"]
    R -- "makes" --> H["reports/...html"]
```

- **Step 1 — simulate** (needs PLECS): `python scripts/run_param_study.py`
- **Step 2 — summarize** (no PLECS needed): `python scripts/summarize_param_study.py`
  - with no name it uses the newest run; to choose one, add its folder name:
    `python scripts/summarize_param_study.py 2026-11-09_fsLC-sweep_hl`
  - the report goes to `reports/<run folder name>/param_study_report.html`

Anyone can run step 2 on data that is already in the repo, even without PLECS.

### Running a sweep

1. `git pull`
2. Open `scripts/run_param_study.py` and edit the settings at the top:
   ```python
   RUN_LABEL = "fs100k-check"               # short name of this sweep → folder name
   AUTHOR = ""                              # your initials; empty = from your git name

   FS_LIST = [100e3]                        # Hz
   L_LIST  = [100e-6, 120e-6, 150e-6]       # H
   C_LIST  = [4.7e-6, 10e-6, 22e-6]         # F
   OPERATING_POINTS = [(29.4, 9.0), (29.4, 72.0)]   # (Vin, Rload)
   # number of runs = 1 × 3 × 3 × 2 = 18
   ```
   Tip: try a tiny sweep first (2–4 runs) to check that it works and how long it takes.
3. Open PLECS, then run step 1 and step 2.
4. Look at the report. If the results are wrong, delete that run folder and try again.
5. If they're good: `git add .` → `git commit -m "Add sweep: fs=100k, L/C check"` → `git push`

---

## Data

> Sweeps from November 2026 were moved to `archive/data/runs/`. New sweeps still write to `data/runs/`.

**One sweep = one folder.** The script creates it automatically as `date_RUN_LABEL_initials`
(and adds `-2`, `-3`, ... if that name already exists, so nothing is ever overwritten):

```
data/runs/
├── 2026-11-14_fsLC-sweep_hl/
│   ├── results.csv    one row per simulation
│   ├── meta.json      settings used (written automatically)
│   └── notes.md       optional: what you found, in a few lines
└── 2026-11-15_fs100k-check_jk/
    └── ...
```

**`results.csv`**: column names include the unit, and values are plain SI numbers.

```csv
fs_Hz,L_H,C_F,Vin_V,Rload_ohm,Vo_avg_V,Vo_pp_V,iL_avg_A,iL_pp_A
100000.0,0.00012,1e-05,29.4,9.0,17.94,0.153,1.99,0.48
```

**`meta.json`**: the script writes this automatically, so you can always tell how the data was made.

```json
{
  "run_id": "2026-11-15_fs100k-check_hl",
  "author": "hl",
  "started": "2026-11-15T14:02:11",
  "duration_s": 95,
  "n_runs": 18,
  "model": "models/buck_param.plecs",
  "git_commit": "6d1e4c3",
  "fixed": { "Rs": 0.05, "Vo_ref": 18.0 },
  "swept": { "fs": [100000.0], "L": [0.0001, 0.00012, 0.00015], "C": [4.7e-06, 1e-05, 2.2e-05] },
  "operating_points": [[29.4, 9.0], [29.4, 72.0]],
  "solver": { "TimeSpan": 0.02, "steps_per_cycle": 50, "measure_cycles": 20 }
}
```

If `duration_s` is `null`, the sweep stopped before it finished. Delete that folder.

**`notes.md`** (optional):

```markdown
- C = 4.7 µF fails R2 at full load. 10 µF passes.
- Picking L = 120 µH, C = 10 µF.
```

Data rules:
- **Never edit or delete data that has already been pushed.** If it turns out to be wrong, run again
  (this creates a new folder) and write `WRONG — use 2026-11-18_... instead` in the old folder's `notes.md`.
- When you quote a number in a slide or report, say which run folder it came from.
- Reports are not uploaded. Anyone can rebuild them from the data. 

---

## Editing a PLECS model

```mermaid
flowchart LR
    A["Team chat:<br/>'I'm editing buck_param'"] --> B["git pull"]
    B --> C["Edit in PLECS<br/>and save"]
    C --> D["git commit + push"]
    D --> E["Team chat:<br/>'Done, pushed'"]
```

- Keep it short. Edit, push, and announce it the same day.
- Write the change in circuit terms in the commit message,
  e.g. `buck_param: add 20 mOhm ESR to C`.
- If you **rename a variable** (`Vin`, `Rload`, `fs`, `L`, `C`, `Rs`, `Vo_ref`) or
  **change an output port** (port 1 = `Vo`, port 2 = `iL`), update the scripts too,
  because the scripts use these names.
- For a big redesign, save it as a **new file** (e.g. `buck_closedloop.plecs`).

---

## When something goes wrong

| Problem | Fix |
|---|---|
| `ConnectionRefusedError` | PLECS isn't open, or RPC isn't enabled on port 1080. |
| `git push` rejected | `git pull`, then `git push`. |
| Conflict in a `.plecs` file after `git pull` | Don't edit the file by hand. Ask in the team chat, then run `git checkout --theirs models/<file>.plecs` (keeps the teammate's version), `git add .`, and `git commit`. Redo your change in PLECS. |
| Any Git message you don't understand | **Stop and ask in the team chat** before trying commands you find online. |
