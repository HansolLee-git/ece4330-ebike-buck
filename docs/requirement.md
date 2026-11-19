# Design Requirements: E-Bike Buck Converter

Source: `docs/ECE4330_DesignProject_EBikeBuck_Handout.pdf`
Last updated: 2026-11-19

## 1. Goal

Design buck converter for E bike, satisfying performances and cost

## 2. Fixed Conditions (handout p.2)

| Item | Value | Notes |
|---|---|---|
| Battery pack | Vin 21 - 29.4 V. Nominal voltage of 24 V | include series resistance of 50 mOhm |
| Load | 2 A (heavy load) or 0.25 A (light load) at 18 V |  |
| Environment | 50 degC ambient temp. Package case height is 20 mm. | |

### Operating points

3 voltage conditions (21 / 24 / 29.4 V) and 2 load conditions (2 / 0.25 A). Total 6 conditions.

## 3. Requirements

Status: ✅ verified · ⚠️ partly verified · ❌ fails · — not checked yet

### 3.1 Performance (p.3)

| ID | Requirement | Target | Test condition | Status |
|---|---|---|---|---|
| R1 | Output voltage | Average Vo 17.1 to 18.9 V (18 V ± 5%) | Steady state, all 6 operating points | — |
| R2 | Output voltage ripple | ≤ 180 mV pk-pk (1% of 18 V) | All 6 operating points | — |
| R3 | Inductor current ripple | ΔiL ≤ 0.6 A pk-pk (30% of 2.0 A full load) | Worst-case Vin = 29.4 V (smallest D). Also state CCM/DCM at light load and show R1 still met | — |
| R4 | Load step | Vo stays within 16.2 to 19.8 V (18 V ± 10%) during the whole transient | Vin = 24 V; load steps 0.25 → 2.0 A (72 → 9 Ω) and back 2.0 → 0.25 A | — |
| R5 | Efficiency | η ≥ 94% at full load, η ≥ 85% at light load | Vin = 24 V; real-part losses included (MOSFET, diode, inductor DCR and core, capacitor ESR) | — |

### 3.2 Thermal Ratings and Size (p.3)

| ID | Requirement | Target | Test condition | Status |
|---|---|---|---|---|
| R6 | Thermal | Every semiconductor: Tj ≤ Tj,max − 25 °C. Capacitors and inductor within their rated temperatures | 50 °C ambient, worst operating point per part (MOSFET: 21 V full load; diode: 29.4 V full load); Section 5 method incl. PLECS thermal sim | — |
| R7 | Component ratings | MOSFET, diode, capacitors: voltage rating ≥ 1.5 × highest voltage seen. Inductor: Isat ≥ 1.25 × Ipeak, rated current ≥ Irms | Worst case over all operating points (highest voltage 29.4 V → ≥ 44 V, so 60 V parts are typical) | — |
| R8 | Size | Every part incl. heat sink ≤ 20 mm tall. Total board area reported | — | — |

### 3.3 Duty Cycle, Cost, and System (p.3)

| ID | Requirement | Target | Status |
|---|---|---|---|
| S1 | Duty-cycle control | Open loop with battery-voltage feedforward, D = 18 / Vin. In PLECS: duty signal compared with a carrier at fs (no fixed Pulse Generator). BOM names the real PWM controller (or MCU) and gate driver; controller max duty must exceed 0.86 | — |
| S2 | Cost | Report total parts cost. No limit, but among passing designs the cheaper one is better. Justify any part much more expensive than alternatives | — |

### 3.4 Design Rules (p.4)

| ID | Rule | Summary | Status |
|---|---|---|---|
| D1 | Real parts only | | — |
| D2 | No pre-built converters | | — |
| D3 | Inductor | | — |
| D4 | Thermal method | | — |
| D5 | Verify in PLECS | | — |
| D6 | Traceability | | — |

## 4. Key Insights

Hand estimates that link requirements to each other. Each one still needs a PLECS check.

**K1. Light-load DCM sets the minimum L through R1, not only R3.**
At Vin = 29.4 V, ΔiL is largest (D = 0.61, smallest), so the CCM/DCM boundary
Io = ΔiL / 2 is highest there. If L just meets R3 (ΔiL = 0.6 A), the boundary is
0.3 A > 0.25 A, so light load runs in DCM (at 21 V and 24 V it stays in CCM).
In DCM, Vo ≠ D·Vin and Vo rises above 18 V, because the feedforward D = 18 / Vin assumes CCM.
Sweep `2026-11-09_fsLC-sweep_hl`, fs = 100 kHz, 29.4 V, light load:

| L | Mode | Vo avg | R1 |
|---|---|---|---|
| 100 µH | DCM | 19.65 V | ❌ |
| 120 µH | DCM | 18.75 V | ✅ (0.15 V margin) |
| 150 µH | CCM | 17.99 V | ✅ |

Inductance tolerance (often ±20%) can push a just-passing L into failure, so keep margin.

**K2. R4 (load step) likely sets the minimum C, not R2.**
The design is open loop, so after a load step nothing corrects Vo. The LC filter rings,
and the peak deviation is roughly ΔV ≈ ΔI · √(L / C) (lightly damped).
With ΔI = 1.75 A and ΔV ≤ 1.8 V: √(L / C) ≤ ~1.0 Ω, so C ≥ L · (1.75 / 1.8)² ≈ L (in µH → µF).
Example: L = 120 µH needs C ≳ 110 µF for R4, while R2 alone needs only
C ≥ ΔiL / (8 · fs · ΔVpp) ≈ 4 µF at 100 kHz.

**K3. R5 sets a loss budget, and light load is about fixed losses.**
Full load: Ploss ≤ 36 / 0.94 − 36 ≈ 2.3 W. Light load: Ploss ≤ 4.5 / 0.85 − 4.5 ≈ 0.79 W.
Conduction losses scale with current and fall at light load, but switching, gate-drive and
inductor core losses depend mostly on Vin and fs. At light load these dominate, which pushes
toward a lower fs.

## 5. Design Decisions Left to the Team (p.4)

<!-- Not requirements: the open choices we must justify with numbers. -->

| Decision | Our choice | Reason |
|---|---|---|
| | | |

## 6. Interpretations and Assumptions

<!-- Places where the handout is unclear and what the team decided. -->

| # | Topic | Decision | Reason | Date |
|---|---|---|---|---|
| A1 | | | | |

## 7. Open Questions

<!-- Questions to ask the instructor or settle as a team. -->

- [ ]
