# Appendix: Inductor Selection

This appendix includes information about the inductor products selected at each switching frequency (50, 100, 200, 500 kHz). 

## 1. Selection criteria

| Criterion | Requirement | Basis |
|---|---|---|
| Inductance | L_nom ≥ L_min / 0.8 | R3 ripple limit, with a −20 % inductance tolerance |
| Saturation current | I_sat > 2.9 A | R7: I_sat ≥ 1.25 × I_peak |
| Rated (RMS) current | I_rated ≥ I_rms = 2 A | R7: rated current ≥ I_rms at full load |
| Height | < 20 mm | Package case height limit |
| DC resistance | As low as possible | R5 efficiency: P_DCR = I_rms² × DCR |

### Minimum inductance

R3 limits the inductor current ripple to ΔiL ≤ 0.6 A pk-pk (30 % of the
2 A full load). Ripple is largest at the highest input voltage, where the duty
cycle is smallest (Vin = 29.4 V, D = 18 / 29.4 = 0.612):

    L_min = Vo (1 − D) / (ΔiL,max · fs) = 18 V × 0.388 / (0.6 A · fs) = 6.98 V / (0.6 A · fs)

The inductance of a power inductor may be 20 % below nominal, so the nominal
value must be at least L_min / 0.8. The next standard E12 value above that is
the target.

### Current ratings

- Peak current: I_peak = Io + ΔiL / 2 = 2 A + 0.3 A = 2.3 A, so
  I_sat ≥ 1.25 × 2.3 A ≈ 2.9 A.
- The ripple is small against the 2 A load, so I_rms ≈ Io = 2 A.

## 2. Target inductance by switching frequency

ΔiL in the last column is the worst-case ripple (Vin = 29.4 V) with the
inductance 20 % below nominal. All four meet R3 (≤ 0.6 A).

| fs (kHz) | L_min (µH) | L_min / 0.8 (µH) | L_nom, E12 (µH) | ΔiL at −20 % L (A) |
|---:|---:|---:|---:|---:|
| 50  | 232.7 | 290.8 | 330 | 0.53 |
| 100 | 116.3 | 145.4 | 150 | 0.58 |
| 200 | 58.2  | 72.7  | 82  | 0.53 |
| 500 | 23.3  | 29.1  | 33  | 0.53 |

## 3. Candidate parts

One commercial part was found at each target inductance. The DCR loss is
I_rms² × DCR at full load (2 A). For scale, R5 (η ≥ 94 % at 24 V, 36 W out)
allows about 2.3 W of total converter loss.

| fs (kHz) | Part (manufacturer) | L (µH) | I_rated (A) | I_sat (A) | Height (mm) | DCR (mΩ) | P_DCR at 2 A (W) | 
|---:|---|---:|---:|---:|---:|---:|---:|---|
| 50  | PA4310.334NLT (Pulse Electronics) | 330 | 1.8 | not given | 8 | 941 | 3.76 |
| 100 | RL-7500-4-151M (Renco Electronics) | 150 | 2.0 | 2.7 | 10 | 182 | 0.73 |
| 200 | SDR1307-820KL (Bourns) | 82 | 2.1 | 3.2 | 7.3 | 140 | 0.56 |
| 500 | CTDO3340PF-333 (Central Technologies) | 33 | 2.0 | 4.0 | 11.3 | 80 | 0.32 |

## 4. Result

Lower switching frequencies need a larger inductance. At the 2 A rating, that
means more turns of thinner wire, so the DCR rises steeply: from 80 mΩ at
33 µH to 941 mΩ at 330 µH. At 50 kHz and 100 kHz, no part checked meets the
current ratings. At 50 kHz the DCR loss alone would exceed the efficiency
budget.

Both remaining options meet every criterion. The 33 µH part at 500 kHz has
0.24 W less DCR loss than the 82 µH part at 200 kHz. However, the
frequency-dependent MOSFET losses grow by 2.5× from 200 kHz to 500 kHz:
switching, C_oss, reverse recovery and dead time, about 0.27 W at 200 kHz
(Vin = 21 V, full load). That is about 0.4 W more at 500 kHz, which outweighs
the DCR saving.

