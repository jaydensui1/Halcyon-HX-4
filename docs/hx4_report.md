# Halcyon HX-4: engine simulation report

Generated 2026-12-15 07:55 by `hx4sim` (full run). Every number comes from the models in this package; each is an estimate to be confirmed by instrumented testing.

## Summary

- **233.2 kN** HX-4 cruise thrust, Mach 2.0 / 15,300 m
- **3.13 m** HX-4 fan diameter
- **415 / 545 N** HX-4D demonstrator dry / afterburner
- **34 pass, 9 warn, 0 fail** HX-4D tests passed (demonstrator)
- **21 pass, 8 warn, 0 fail** HX-4 tests passed (full size)

- The full-size HX-4 closes as designed: 233.2 kN at Mach 2.0 / 15,300 m, 731 kN dry take-off, fan Ø 3.13 m.
- A half-size HX-4 still has a 1.56 m fan and needs cooled single-crystal turbines; with the uncooled materials a private builder can buy, the HX-4 cycle (fan PR 3, OPR 28) does not balance at any scale (see Scale study).
- Recommended first build: the **HX-4D**, a single-spool afterburning turbojet of 415 N dry / 545 N wet, Ø134 mm impeller at 61,896 rpm. It proves the HX-4's afterburner, variable nozzle, control sequences and materials at a size that can be built, run and paid for.
- Warnings to act on before the first run are listed in the HX-4D test battery (each one says what to do).

> Safety: a turbine engine with an afterburner can kill. Rotors store enough energy to penetrate steel; the exhaust is over 1,400 °C and 600+ m/s; the noise causes permanent hearing damage in seconds. Run only from behind a barrier, out of the plane of rotation, outdoors, with a fire extinguisher (CO2 / dry powder), fuel shut-off within reach, and a second person. Read the README safety section before any run.

## Full-size HX-4

| Quantity | Value | Units |
|---|---|---|
| Sea-level design airflow W2 | 1,364.3 | kg/s |
| Bypass ratio | 1.36 |  |
| Fan pressure ratio | 3 |  |
| Overall pressure ratio | 28.0 |  |
| Fan diameter | 3.13 | m |
| N1 / N2 at 100 % | 3,078 / 7,173 | rpm |
| Max-continuous thrust, M 2.0 / 15,300 m | 233.2 | kN |
| Cruise TSFC | 0.103 | kg/(N h) |
| Take-off thrust dry / with afterburner (SLS) | 731 / 1378 | kN |

### Flight envelope: rated thrust, installed thrust and fuel

Installed thrust subtracts the pod's skin-friction and wave drag (air resistance on the nacelle) and the intake bleed and spill drag from the cycle's net thrust; ram drag (the momentum of the air taken in) is already inside net thrust.

| Day | Alt m | Mach | Fn N | Installed N | Fuel kg/s | TSFC kg/N/h | T4 K | Limit | Fan SM | HPC SM |
|---|---|---|---|---|---|---|---|---|---|---|
| ISA | 0 | 0.00 | 731,390 | 731,390 | 11.47 | 0.0564 | 1,636 | fan choke | 0.590 | 0.236 |
| ISA | 0 | 0.25 | 672,501 | 669,192 | 12.31 | 0.0659 | 1,655 | fan choke | 0.590 | 0.236 |
| ISA | 0 | 0.50 | 827,563 | 812,376 | 17.93 | 0.0780 | 1,776 | N1 | 0.169 | 0.248 |
| ISA | 3000 | 0.60 | 635,507 | 620,636 | 13.97 | 0.0791 | 1,744 | N1 | 0.165 | 0.242 |
| ISA | 6000 | 0.80 | 501,817 | 484,765 | 11.50 | 0.0825 | 1,729 | N1 | 0.163 | 0.239 |
| ISA | 9000 | 0.90 | 358,676 | 344,528 | 8.13 | 0.0816 | 1,657 | fan choke | 0.165 | 0.238 |
| ISA | 11000 | 0.95 | 275,317 | 264,830 | 6.13 | 0.0802 | 1,594 | fan choke | 0.167 | 0.237 |
| ISA | 11000 | 1.20 | 354,505 | 317,449 | 8.59 | 0.0873 | 1,719 | fan choke | 0.177 | 0.239 |
| ISA | 12500 | 1.50 | 319,900 | 278,984 | 8.26 | 0.0929 | 1,750 | T4 | 0.235 | 0.258 |
| ISA | 14000 | 1.80 | 285,008 | 240,754 | 7.73 | 0.0977 | 1,750 | T4 | 0.293 | 0.282 |
| ISA | 15300 | 2.00 | 233,180 | 190,870 | 6.69 | 0.1033 | 1,750 | T4 | 0.328 | 0.298 |
| ISA | 16500 | 2.00 | 192,979 | 157,638 | 5.54 | 0.1033 | 1,750 | T4 | 0.328 | 0.298 |
| ISA | 18000 | 2.00 | 152,330 | 124,098 | 4.37 | 0.1033 | 1,750 | T4 | 0.328 | 0.298 |
| hot (ISA+15) | 0 | 0.00 | 733,093 | 733,093 | 11.88 | 0.0583 | 1,713 | fan choke | 0.589 | 0.236 |
| hot (ISA+15) | 0 | 0.25 | 674,450 | 671,111 | 12.75 | 0.0681 | 1,733 | fan choke | 0.589 | 0.236 |
| hot (ISA+15) | 0 | 0.50 | 774,969 | 759,772 | 17.11 | 0.0795 | 1,810 | N1 | 0.173 | 0.254 |
| hot (ISA+15) | 3000 | 0.60 | 592,529 | 577,635 | 13.28 | 0.0807 | 1,779 | N1 | 0.170 | 0.249 |
| hot (ISA+15) | 6000 | 0.80 | 465,077 | 447,982 | 10.89 | 0.0843 | 1,766 | N1 | 0.168 | 0.246 |
| hot (ISA+15) | 9000 | 0.90 | 350,712 | 336,461 | 8.22 | 0.0844 | 1,736 | N1 | 0.164 | 0.241 |
| hot (ISA+15) | 11000 | 0.95 | 277,639 | 267,051 | 6.44 | 0.0835 | 1,695 | fan choke | 0.163 | 0.238 |
| hot (ISA+15) | 11000 | 1.20 | 318,883 | 282,352 | 7.92 | 0.0894 | 1,750 | T4 | 0.185 | 0.248 |
| hot (ISA+15) | 12500 | 1.50 | 268,328 | 228,430 | 7.11 | 0.0954 | 1,750 | T4 | 0.246 | 0.270 |
| hot (ISA+15) | 14000 | 1.80 | 233,212 | 190,174 | 6.56 | 0.1013 | 1,750 | T4 | 0.304 | 0.293 |
| hot (ISA+15) | 15300 | 2.00 | 187,790 | 146,584 | 5.64 | 0.1081 | 1,750 | T4 | 0.341 | 0.308 |
| hot (ISA+15) | 16500 | 2.00 | 155,415 | 120,981 | 4.67 | 0.1081 | 1,750 | T4 | 0.341 | 0.308 |
| hot (ISA+15) | 18000 | 2.00 | 122,678 | 95,157 | 3.68 | 0.1081 | 1,750 | T4 | 0.341 | 0.308 |

_HX-4 rated thrust along the climb corridor_

### Fuel load and fuel spend: reference mission

Reference twin SST, 351.5 t take-off mass, 33 t payload, 169 t fuel, empty mass 149 t (two pods 63.1 t). Range **8,932 km** (4,823 nmi), block time 4.82 h, 5.81 kg of fuel per passenger per 100 km.

| Segment | Fuel t | Time min | Distance km |
|---|---|---|---|
| taxi out 12 min | 0.83 | 12.0 | 0 |
| take-off 1.5 min | 2.06 | 1.5 | 9 |
| subsonic climb | 6.84 | 5.3 | 70 |
| supersonic climb/accel | 12.03 | 12.9 | 367 |
| Mach 2.0 cruise-climb | 131.86 | 232.6 | 8,236 |
| descent, approach, taxi in | 2.06 | 25.0 | 250 |
| reserve: 5 % contingency | 6.59 | 0.0 | 0 |
| reserve: 30 min hold | 7.04 | 0.0 | 0 |

| Cruise alt m | Mass t | L/D | Fuel kg/s | m per kg fuel | T4 K |
|---|---|---|---|---|---|
| 15,438 | 321.5 | 8.80 | 11.34 | 52.0 | 1,681 |
| 15,712 | 305.0 | 8.75 | 10.82 | 54.5 | 1,680 |
| 15,988 | 288.5 | 8.69 | 10.31 | 57.2 | 1,678 |
| 16,262 | 272.0 | 8.63 | 9.81 | 60.2 | 1,675 |
| 16,538 | 255.6 | 8.55 | 9.32 | 63.4 | 1,671 |
| 16,812 | 239.1 | 8.45 | 8.83 | 66.8 | 1,666 |
| 17,088 | 222.6 | 8.33 | 8.35 | 70.7 | 1,660 |
| 17,362 | 206.1 | 8.19 | 7.88 | 74.9 | 1,654 |

### Full-size test battery

| ID | Result | Test | Standard | Value | Limit | Units | Notes |
|---|---|---|---|---|---|---|---|
| P1 | PASS | Max-continuous thrust at Mach 2.0 / 15,300 m | design requirement | 233.2 | 233.2 | kN | TSFC 0.1033 kg/(N h), limit T4 |
| P2 | INFO | Take-off thrust (SLS, dry) | performance | 731.4 | - | kN | limit fan choke, W2 1460 kg/s |
| P3 | INFO | Take-off thrust with afterburner (SLS) | performance | 1,377.9 | - | kN | T7 2000 K, augmentation x1.88 |
| O1 | PASS | Lowest steady stall margin over the flight corridor | 33.65 | 16.3 | 16.1 | % | at 6000 m / M 0.8 (ISA); requirement excludes the transient allowance |
| O2 | PASS | Compressor delivery temperature T3 over the corridor | 33.64 / disk life | 929.9 | 980.0 | K |  |
| O3 | PASS | Every corridor point converges | operability | 26 | 26 | points |  |
| S1.1 | PASS | Fan stage 1: disk burst margin | 33.27 | 2.78 | 1.22 | x N_max | Ti-6Al-4V, rim 170 m/s |
| S2.1 | PASS | Fan stage 1: blade root stress | 33.62 | 2.65 | 1.5 | SF on yield | Ti-6Al-4V at 348 K |
| S3.1 | WARN | Fan stage 1: resonance crossings | 33.83 | 1 | 0 |  | 1T x 2E at 75 % |
| S1.2 | PASS | Fan stage 2: disk burst margin | 33.27 | 2.47 | 1.22 | x N_max | Ti-6Al-4V, rim 211 m/s |
| S2.2 | PASS | Fan stage 2: blade root stress | 33.62 | 2.65 | 1.5 | SF on yield | Ti-6Al-4V at 407 K |
| S3.2 | WARN | Fan stage 2: resonance crossings | 33.83 | 2 | 0 |  | 1T x 2E at 100 %; 1T x 3E at 67 % |
| S1.3 | PASS | HPC stage 1: disk burst margin | 33.27 | 1.62 | 1.22 | x N_max | Ti-6Al-4V, rim 345 m/s |
| S2.3 | PASS | HPC stage 1: blade root stress | 33.62 | 2.07 | 1.5 | SF on yield | Ti-6Al-4V at 417 K |
| S3.3 | WARN | HPC stage 1: resonance crossings | 33.83 | 2 | 0 |  | 1T x 3E at 75 %; 1T x 4E at 56 % |
| S1.4 | PASS | HPC stage 8: disk burst margin | 33.27 | 1.24 | 1.22 | x N_max | Udimet 720Li, rim 488 m/s |
| S2.4 | PASS | HPC stage 8: blade root stress | 33.62 | 7.13 | 1.5 | SF on yield | Udimet 720Li at 807 K |
| S3.4 | WARN | HPC stage 8: resonance crossings | 33.83 | 1 | 0 |  | 1F x 4E at 80 % |
| S1.5 | PASS | HPT rotor: disk burst margin | 33.27 | 1.31 | 1.22 | x N_max | Udimet 720Li, rim 397 m/s |
| S2.5 | WARN | HPT rotor: blade root stress | 33.62 | 1.48 | 1.5 | SF on yield | CMSX-4 (single crystal) at 1051 K |
| S3.5 | WARN | HPT rotor: resonance crossings | 33.83 | 3 | 0 |  | 1F x 6E at 73 %; 1T x 8E at 95 %; 1T x 10 downstream vanes at 76 % |
| S1.6 | PASS | LPT stage 2: disk burst margin | 33.27 | 2.08 | 1.22 | x N_max | Inconel 718, rim 234 m/s |
| S2.6 | PASS | LPT stage 2: blade root stress | 33.62 | 3.42 | 1.5 | SF on yield | Mar-M247 at 1050 K |
| S3.6 | WARN | LPT stage 2: resonance crossings | 33.83 | 3 | 0 |  | 1F x 3E at 64 %; 1T x 8E at 99 %; 1T x 12 downstream vanes at 66 % |
| S4 | WARN | LP shaft first bending critical | rotordynamics | 1786 | 3078 | rpm | LP shaft runs supercritical: needs squeeze-film dampers and a balance plan |
| C1 | PASS | Combustor flame stability at take-off | 33.89 | 227.8 | 1.5 |  |  |
| C2 | PASS | Liner wall temperature at take-off | 33.64 | 1,296.0 | 1589 | K | SiC/SiC CMC |
| E1 | PASS | LTO NOx Dp/Foo vs ICAO supersonic limit | ICAO Annex 16 Vol II | 66.2 | 103.8 | g/kN | OPR 28.0, Foo 731 kN (P3-T3 correlation, rich-burn combustor) |
| A1 | PASS | Afterburner blow-off margin at SLS | JSSG-2007 | 5.63 | 1.3 |  |  |
| A2 | PASS | Afterburner thermal choking | JSSG-2007 | no | no |  |  |
| A3 | PASS | Screech / rumble coincidence | MIL-HDBK-1783B | none | - |  | 1T 112 Hz, rumble 19 Hz |
| N1 | INFO | Take-off noise at 450 m sideline (one engine, loudest angle) | ICAO Annex 16 Ch. 14 (reference) | 106.4 | - | dBA | PNL 119.2 PNdB at 135°; the ejector suppression of the design study is not included |
| M1 | INFO | Reference mission range (300 pax, 351.5 t) | mission | 8932 | - | km | trip fuel 155.7 t, 5.81 kg/pax/100 km, block 4.82 h |

## Scale study: what a smaller HX-4 looks like

| Scale | Fan Ø m | Pod m | N1 rpm | Cycle closes | Dry kN | AB kN | Mass kg | Cost k$ (order) | Why not |
|---|---|---|---|---|---|---|---|---|---|
| 1.00 | 3.13 | 23.5 | 3,078 | yes | 893.8 | 1,550.9 | 20,076 | 6,691 |  |
| 0.50 | 1.56 | 11.8 | 6,156 | no | 0.0 | 0.0 | 4,369 | 2,026 | the mixer cannot balance: at T4 1170 K with these component efficiencies the core cannot d |
| 0.30 | 0.94 | 7.1 | 10,260 | no | 0.0 | 0.0 | 1,420 | 985 | the mixer cannot balance: at T4 1170 K with these component efficiencies the core cannot d |
| 0.20 | 0.63 | 4.7 | 15,390 | no | 0.0 | 0.0 | 582 | 623 | the mixer cannot balance: at T4 1170 K with these component efficiencies the core cannot d |
| 0.10 | 0.31 | 2.4 | 30,779 | no | 0.0 | 0.0 | 127 | 357 | the mixer cannot balance: at T4 1170 K with these component efficiencies the core cannot d |
| 0.07 | 0.22 | 1.6 | 43,970 | no | 0.0 | 0.0 | 58 | 295 | the mixer cannot balance: at T4 1170 K with these component efficiencies the core cannot d |
| 0.05 | 0.16 | 1.2 | 61,559 | no | 0.0 | 0.0 | 28 | 257 | the mixer cannot balance: at T4 1170 K with these component efficiencies the core cannot d |

With uncooled turbines (T4 near 1,170-1,230 K) the best cycle for a scaled model moves to a low fan pressure ratio and near-zero bypass, i.e. it stops being an HX-4 and becomes a turbojet:

| Scale | Fan PR | OPR | BPR | Dry thrust kN | TSFC kg/N/h | T4 K | Limit |
|---|---|---|---|---|---|---|---|
| 0.50 | 2.80 | 11.8 | 0.043 | 236.8 | 0.0832 | 1,230 | T4 |
| 0.20 | 2.47 | 8.4 | 0.042 | 36.4 | 0.0934 | 1,230 | T4 |
| 0.10 | 2.15 | 6.6 | 0.042 | 8.5 | 0.1047 | 1,230 | T4 |

## HX-4D afterburning demonstrator

| Quantity | Value | Units |
|---|---|---|
| Airflow | 0.8 | kg/s |
| Compressor pressure ratio (single centrifugal) | 3.8 |  |
| Turbine entry temperature T4 | 1,150.0 | K |
| Exhaust gas temperature | 999.7 | K |
| Dry thrust / with afterburner | 415 / 545 | N |
| Fuel flow dry / with afterburner | 15.6 / 43.1 | g/s |
| TSFC dry / with afterburner | 0.136 / 0.285 | kg/(N h) |
| Spool speed at 100 % | 61,896.3 | rpm |
| Impeller diameter / tip speed | 134 mm / 435 m/s |  |
| Nozzle throat dry / with afterburner | 40.0 / 59.9 | cm² |
| Afterburner exit temperature T7 | 1,900.0 | K |

_Running line temperatures_

### Ambient conditions: hot, cold, high fields

| Ambient | Air density kg/m³ | Dry N | AB N | Fuel kg/s | EGT K | N | SM | Limit |
|---|---|---|---|---|---|---|---|---|
| arctic -30 C | 1.452 | 599 | 811 | 0.0204 | 1,000 | 1.014 | 0.119 | EGT |
| cold 0 C | 1.292 | 471 | 628 | 0.0171 | 1,000 | 1.008 | 0.174 | EGT |
| ISA 15 C | 1.225 | 415 | 545 | 0.0156 | 1,000 | 1.000 | 0.200 | EGT |
| warm 30 C | 1.164 | 362 | 466 | 0.0142 | 1,000 | 0.988 | 0.224 | EGT |
| hot 45 C | 1.109 | 311 | 388 | 0.0128 | 1,000 | 0.970 | 0.246 | EGT |
| 1000 m field, 15 C | 1.087 | 368 | 483 | 0.0139 | 1,000 | 1.000 | 0.200 | EGT |
| 2000 m field, 25 C | 0.929 | 297 | 385 | 0.0115 | 1,000 | 0.992 | 0.216 | EGT |

### Optimisation

Compressor pressure ratio and T4 optimised for the same dry thrust, within the tip-speed (520 m/s), EGT (1,000 K) and surge-margin limits. Both optima run to the pressure-ratio bound (4.5). The built HX-4D keeps PR 3.8: the lighter stage loading leaves the aluminium impeller and the uncooled wheel their margins and is easier to make work first time. A second-build impeller at PR 4.5 (titanium) would cut fuel use by about 11 %.

| Optimised for | PR | T4 K | Airflow kg/s | Thrust N | TSFC kg/N/h | Tip speed m/s | EGT K |
|---|---|---|---|---|---|---|---|
| size | 4.50 | 1,173 | 0.755 | 415 | 0.1282 | 467 | 1,000 |
| tsfc | 4.50 | 976 | 1.039 | 415 | 0.1210 | 467 | 793 |
| HX-4D (built) | 3.80 | 1,150 | 0.800 | 415 | 0.1356 | 435 | 1,000 |

### Fuel, fuel mixture and chemistry

Each fuel run at the same turbine entry temperature. Stoichiometric flame temperature from chemical equilibrium (11 species, NASA polynomials) at the combustor inlet pressure and temperature.

| Fuel | LHV MJ/kg | Stoich. AFR | Fuel g/s | L/min | TSFC | T_ad K | Flash °C | Freeze °C | cSt at -30 °C | CO2 g/(N h) |
|---|---|---|---|---|---|---|---|---|---|---|
| Jet-A | 43.20 | 14.67 | 15.6 | 1.16 | 0.135 | 2,382 | 38 | -40 | 7.2 | 426 |
| JP-8 | 43.20 | 14.66 | 15.6 | 1.17 | 0.135 | 2,383 | 38 | -47 | 7.2 | 426 |
| Kerosene (1-K) | 43.10 | 14.79 | 15.6 | 1.17 | 0.135 | 2,367 | 43 | -35 | 7.8 | 424 |
| HEFA-SPK (SAF) | 44.10 | 15.02 | 15.2 | 1.20 | 0.132 | 2,373 | 42 | -54 | 6.1 | 410 |
| Diesel #2 | 42.60 | 14.67 | 15.8 | 1.13 | 0.137 | 2,364 | 52 | -15 | 17.8 | 432 |
| Ethanol | 26.80 | 9.01 | 26.0 | 1.98 | 0.218 | 2,294 | 13 | -114 | 1.1 | 417 |
| Methanol | 19.90 | 6.47 | 36.2 | 2.74 | 0.295 | 2,244 | 11 | -98 | 0.6 | 405 |
| 95.0% Kerosene (1-K) + 5.0% Turbine oil (ester) (by volume) | 42.66 | 14.56 | 15.8 | 1.17 | 0.137 | 2,372 | 43 | -35 | 9.6 | 424 |

- Fuel system: pump 25 bar, 3.57 L/min including the afterburner, line ID at least 7.1 mm, 10 µm filter.
- Main injectors: 6 simplex nozzles, flow number 1.34 (lb/h)/√psi each; spray 22 µm at max and 125 µm at idle (turndown 7.8:1).
- Afterburner spray bar: 8 holes of Ø0.49 mm at 8.7 bar.
- Fuel per complete test run 1.54 kg; a 15 L tank covers four runs with 50 % reserve.
- turndown 7.8:1 is high for a simplex atomiser (idle dP 0.33 bar): use a duplex (pilot + main) nozzle, vaporiser sticks, or a gas start + vaporiser system
- idle SMD 125 um is coarse: expect poor idle efficiency/smoke and hard relight

### Start, acceleration, afterburner and shutdown sequence

| Time s | Event |
|---|---|
| 0.00 | pre-start checks: fuel pressure, oil/bearing lubrication, battery, igniter, area clear, fire watch |
| 0.32 | igniter on, Propane start gas / fuel valve open at 10 % N |
| 1.12 | light-off detected (EGT rise > 50 K) |
| 1.28 | starter cut-out at 25 % N |
| 20.02 | idle reached: 40 % N, EGT 781 K |
| 50.00 | throttle to maximum (acceleration limiter Wf/Wf_ss <= 1.35) |
| 52.94 | 95 % maximum dry thrust after 2.94 s |
| 70.00 | AB arm: N >= 95 %, nozzle pre-opens (leads fuel), torch/pilot ignition, zone 1 |
| 85.00 | AB cancel: fuel off first, nozzle closes after (lags fuel) |
| 220.00 | fuel shut-off; rundown |

| Check | Pass | Value | Limit | Note |
|---|---|---|---|---|
| acceleration flight idle -> 95 % thrust | yes | 2.94 | 5 | 14 CFR 33.73 |
| light-off within limit | yes | yes | < 4.0 s |  |
| start EGT peak | yes | 954 | 1,100.0 | hot-start limit |
| reaches stable idle | yes | 39.9 | 40.0 | % N |
| minimum transient surge margin | yes | 9.6 | 5 | % (incl. AB light-off) |
| max EGT | yes | 1020 | 1,030.0 | K (incl. 30 K transient allowance) |
| no overspeed | yes | 100.0 | 103.0 | % N |
| afterburner lit and stable | yes | 544.5 | 477.5 | N |
| rundown after shutdown | yes | 1.9 | 20 | % N at end |

Fault runs (each must end in a safe state):

| Injected fault | Controller response |
|---|---|
| no_lightoff | no light-off: fuel off, purge with starter motoring (wet-start drain) for 10 s |
| hot_start | hot start: EGT 1134 K > 1100 K - fuel off, motor to cool |
| ab_blowout | AB flame-out detected (no T7 rise): AB fuel off, relight attempt after 1 s |
| a8_stuck | AB INHIBIT: nozzle position feedback does not confirm opening - AB fuel held off, AB cancelled |

### Noise and materials

_Noise directivity_

Distance to fall below 85 dBA with the afterburner lit: about 828 m. The casing material sets how much combustion noise leaks through the walls (mass law with the coincidence dip); the jet itself is the loudest source.

| Part | HX-4 material | Limit K | What a builder can use |
|---|---|---|---|
| Intake surface, lip, flaps | Ti-6Al-4V | 623 | Ti-6Al-4V |
| Nacelle cowls | Carbon/BMI composite | 477 | aluminium or glass/epoxy (ground test only) |
| Fan stage-1 blades (hollow) | Ti-6Al-4V | 623 | Ti-6Al-4V |
| Fan stage-2 blisk | Ti-6Al-4V | 623 | Ti-6Al-4V |
| Fan case / containment | Ti-6Al-4V | 623 | Ti-6Al-4V |
| HPC stages 1-5 | Ti-6242 | 813 | Ti-6Al-4V (front) / Inconel 718 (rear) |
| HPC stages 6-8 airfoils | Udimet 720Li | 977 | Inconel 718 (age-hardened) |
| HPC rear disks | Udimet 720Li | 977 | Inconel 718 (age-hardened) |
| Combustor liners | SiC/SiC CMC | 1589 | Hastelloy X / Haynes 230 sheet with more film-cooling air (or lower T4) |
| HPT nozzle guide vanes | SiC/SiC CMC | 1589 | Hastelloy X / Haynes 230 sheet with more film-cooling air (or lower T4) |
| HPT blades (TBC, film-cooled) | CMSX-4 (single crystal) | 1373 | investment-cast Inconel 713C or Mar-M247 wheel, uncooled, with T4 held near 1150-1200 K |
| HPT disk rim | Udimet 720Li | 977 | Inconel 718 (age-hardened) |
| LPT stage-1 blades | CMSX-4 (single crystal) | 1373 | investment-cast Inconel 713C or Mar-M247 wheel, uncooled, with T4 held near 1150-1200 K |
| LPT stage-2 blades | Mar-M247 | 1293 | Mar-M247 |
| Lobed mixer | Oxide/oxide CMC | 1273 | Inconel 625 or SS 321 sheet |
| Nozzle flaps & seals | Haynes 230 | 1423 | Haynes 230 |
| Afterburner liner / flame holders | Haynes 188 | 1366 | Haynes 188 |
| Mixer-ejector walls | Ti-6242 | 813 | Ti-6Al-4V (front) / Inconel 718 (rear) |

### HX-4D test battery

| ID | Result | Test | Standard | Value | Limit | Units | Notes |
|---|---|---|---|---|---|---|---|
| P1 | PASS | Design-point thrust (ISA sea-level static, dry) | performance | 415.0 | 400.0 | N | airflow 0.800 kg/s, PR 3.80, T4 1150 K, 61,896 rpm |
| P2 | PASS | Afterburner thrust augmentation | JSSG-2007 A.4.1 | 1.31 | 1.25 | x dry | wet 545 N at T7 1900 K, total fuel 43.1 g/s |
| P3 | PASS | Hot-day thrust (45 C) | performance | 74.9 | 70 | % of ISA | 311 N, limited by EGT |
| P4 | PASS | Cold-day speed and pressure (-30 C) | 33.27 / 33.64 | 101.4 | 103.0 | % N | thrust 599 N (+44 %): mount and thrust stand must take the cold-day afterburner load of 811 N |
| S1 | PASS | Impeller burst margin at max speed | 33.27 (120 % overspeed) | 1.43 | 1.25 | x N_max | Al 2618-T61, tip 435 m/s, Ø 134 mm |
| S2 | PASS | Turbine wheel burst margin at max speed | 33.27 | 1.65 | 1.25 | x N_max | Inconel 713C, disk at 966 K |
| S3 | PASS | Impeller peak stress vs yield | 33.62 | 1.47 | 1.25 | safety factor | 209 MPa at 411 K (yield 307 MPa) |
| S4 | PASS | Turbine blade root stress vs yield | 33.62 | 2.03 | 1.5 | safety factor | 213 MPa at 1166 K |
| S5 | PASS | Turbine blade creep-rupture life at max dry | 33.14 / 33.62 | 78.4 | 75.0 | h | Larson-Miller, planned running 25 h x 3 safety |
| S6 | PASS | Over-temperature run: 5 min at EGT limit + 42 K | 33.88 | 0.886 | 5 | % creep life used | blade at 1217 K has 9.4 h rupture life |
| S7 | PASS | Low-cycle fatigue (start-stop cycles) | 33.70 | 207,869 | 300 | cycles | Manson universal slopes, life / 3 |
| S8 | WARN | Blade resonance crossings in the steady running range | 33.63 / 33.83 | 5 | 0 | crossings | turbine 1F x 6E at 76 %; turbine 1F x 8E at 56 %; turbine 1F x 6 downstream vanes at 76 %; impeller 1F x 3E at 74 %; impeller 1T x 4E at 80 % - ping-test the wheels and avoid dwelling at these speeds |
| S9 | PASS | Shaft first bending critical speed | rotordynamics | 1.21 | 1.2 | x N_max | shaft Ø 25.6/12.8 mm Inconel 718, sized for stiffness (first bending critical >= 1.2 x max rpm); rigid-body modes on soft (O-ring damped) bearing mounts must be crossed quickly below idle |
| S10 | PASS | Bearing DN (hybrid ceramic, oil mist) | 33.71 | 980,868 | 1,600,000 | mm.rpm | utilisation 61 %; oil-mist or fuel-oil lubrication 4-6 % oil |
| S11 | WARN | Blade containment (one blade at 120 % speed) | 33.94 | 2 | 9.66 | mm | SS 321 case; a disk burst can NOT be contained: keep everybody out of the plane of rotation (±15°) and use a steel/sandbag barrier |
| C1 | WARN | Combustion efficiency at idle (loading parameter) | 33.89 | 59.7 | 90 | % | theta 1.21e+07 at T3 322 K / P3 1.31 bar. Lefebvre's correlation is for pressure atomisers; vaporiser sticks that pre-heat the fuel, or a higher idle speed, raise it. Check with an exhaust CO probe |
| C1b | INFO | Combustor geometry (sized and optimised) | design | 0.22 | - | primary-zone air share | annular liner Ø147 mm mean, height 19 mm, length 66 mm, casing reference area 140 cm², 15 injectors/vaporisers, max-power efficiency 91.0 % |
| C2.1 | PASS | Flame stability (PSR blow-out) at max | 33.89 | 8.09 | 1.5 | x blow-out residence time | primary-zone phi 1.30, residence 0.67 ms |
| C2.2 | PASS | Flame stability (PSR blow-out) at idle | 33.89 | 5.17 | 1.5 | x blow-out residence time | primary-zone phi 0.86, residence 0.87 ms |
| C3 | PASS | Deceleration lean blow-out (fuel chop to schedule) | 33.89 / 33.73 | 0.53 | 0.55 | Wf/Wf_ss | minimum ratio that keeps phi >= 1.25 x LBO vs the control's deceleration limiter |
| C4 | PASS | Light-off at 10 % speed (spark energy margin) | 33.69 | 5.24 | 1 | x MIE | primary-zone phi 2.00, 1.7 m/s; a propane/butane start-gas torch is more robust |
| C5 | PASS | Liner wall temperature | 33.64 | 955.4 | 1366 | K | film effectiveness 0.60, Hastelloy X |
| C6 | PASS | Hot streak on the turbine wheel | 33.64 | 1,236.6 | 1255 | K | pattern factor 0.20 (needs a combustor rig test; worst single vaporiser sets the life) |
| C7 | WARN | Thermo-acoustic (combustion instability) screen | 33.89 | 2 | 0 | modes | 1L (longitudinal) 4218 Hz; 1R (radial) 14764 Hz |
| F1 | WARN | Atomisation at idle (simplex nozzle turndown) | 33.67 | 125.4 | 120 | µm SMD | turndown 7.8:1 is high for a simplex atomiser (idle dP 0.33 bar): use a duplex (pilot + main) nozzle, vaporiser sticks, or a gas start + vaporiser system; idle SMD 125 um is coarse: expect poor idle efficiency/smoke and hard relight |
| F2 | PASS | Fuel freeze point vs coldest ambient (-30 C) | 33.67 | -40 | -33.0 | C | Jet-A |
| F3 | WARN | Fuel flash point vs hottest ambient (45 C) | fire safety | 38 | 45.0 | C | above the flash point the vapour over the tank is flammable: closed, vented, grounded tank; no open containers |
| F4 | PASS | Fuel viscosity at -30 C | 33.67 / ASTM D1655 | 7.24 | 12.0 | cSt | high viscosity coarsens the spray and can stop a cold start: warm the fuel |
| F5 | INFO | Fuel pump and lines | 33.67 | 25.3 | - | bar | 3.57 L/min incl. AB, 233 W, line ID >= 7.1 mm, 10 µm filter, AB spray bar 8 x Ø0.49 mm at 8.7 bar |
| O1 | PASS | Steady surge margin at max (vs stack-up) | 33.65 | 20.0 | 14.7 | % | required = random RSS + deterioration + Reynolds + distortion (transient checked in O3) |
| O2 | PASS | Steady surge margin near idle | 33.65 | 18.8 | 14.7 | % |  |
| O3 | PASS | Minimum transient surge margin (start, accel, AB light, decel) | 33.65 / 33.73 | 8.33 | 5 | % |  |
| O4 | PASS | Acceleration flight idle -> 95 % thrust | 33.73 | 2.94 | 5 | s |  |
| O5 | PASS | Nominal start -> idle -> max -> AB -> cancel -> cool-down -> shutdown | 33.89 | 9 | 9 | checks passed | all sequence checks passed |
| O6.1 | PASS | Fault protection: no lightoff | 33.89 / 33.28 controls | detected | detected |  | no light-off: fuel off, purge with starter motoring (wet-start drain) for 10 s |
| O6.2 | PASS | Fault protection: hot start | 33.89 / 33.28 controls | detected | detected |  | hot start: EGT 1134 K > 1100 K - fuel off, motor to cool |
| O6.3 | PASS | Fault protection: ab blowout | 33.89 / 33.28 controls | detected | detected |  | AB flame-out detected (no T7 rise): AB fuel off, relight attempt after 1 s |
| O6.4 | PASS | Fault protection: a8 stuck | 33.89 / 33.28 controls | detected | detected |  | AB INHIBIT: nozzle position feedback does not confirm opening - AB fuel held off, AB cancelled |
| O7 | INFO | Fuel per test run / tank size | test planning | 1.54 | - | kg | 15 L tank for 4 runs/day |
| A0 | INFO | Afterburner flame-holder design (optimised) | design | 151 | - | mm duct Ø | holder Mach 0.12, blockage 0.25, V-gutter 15 mm, length 302 mm, 42 of 112 layouts meet the margins |
| A1 | PASS | Flame-holder blow-off margin (vitiated air) | JSSG-2007 A.4.4.1 | 2.05 | 1.3 | x lip velocity | lip velocity 99 m/s vs blow-off 202 m/s, vitiated S_L 1.04 m/s |
| A2 | PASS | No thermal choking in the duct | JSSG-2007 | no | no |  | total-pressure ratio for heat addition 0.991 |
| A3 | PASS | Screech / rumble vs vortex shedding | MIL-HDBK-1783B 4.4.1.8 | none | - |  | 1T 2856 Hz, 1R 5945 Hz, rumble 487 Hz, shedding 1699 Hz; liner porosity 0.8 % (practical) |
| A4 | PASS | Light-off pressure pulse on the compressor | JSSG-2007 A.4.4.2 | 19.9 | 5 | % | nozzle opens 0.5 s ahead of AB fuel (nozzle leads on light, lags on cancel) |
| A5 | INFO | Variable nozzle opening required | JSSG-2007 | 1.43 | - | x dry A8 | dry A8 40.0 cm², wet 57.0 cm²; a fixed nozzle sized for AB would lose most of the dry thrust |
| A6 | WARN | Afterburner liner temperature (film cooled) | 33.64 | 1,494.9 | 1366 | K | needs a cooling liner fed by the core flow (~10 % of the duct flow) |
| N1 | WARN | Noise at the operator (15 m, 135°, afterburner) | OSHA 1910.95 / NIOSH | 124.9 | 85 | dBA | dry 115 dBA; allowed unprotected 2.8 s/day (NIOSH); 40 dB needed: remote control room only, nobody near the engine while running |
| N2 | INFO | Distance to 85 dBA (afterburner, loudest angle) | OSHA / NIOSH | 828 | - | m | at 135° from the intake axis: neighbours and spectators must be beyond this or behind barriers |
| N3.1 | INFO | Combustion noise through the casing: SS 321 2.0 mm | materials / sound | 107.4 | - | dBA at 1 m | coincidence 6620 Hz, loss factor 0.0006 |
| N3.2 | INFO | Combustion noise through the casing: Inconel 718 1.5 mm | materials / sound | 109.5 | - | dBA at 1 m | coincidence 8818 Hz, loss factor 0.0005 |
| N3.3 | INFO | Combustion noise through the casing: Ti-6Al-4V 2.0 mm | materials / sound | 112.4 | - | dBA at 1 m | coincidence 6442 Hz, loss factor 0.0003 |
| H1 | INFO | Jet-blast hazard zone behind the nozzle (afterburner) | test-stand safety | 36.7 | - | m | exit 677 m/s, 1728 K: centre-line velocity below 10 m/s after 36.7 m, below +30 K after 21.0 m; nothing flammable within 2x this distance |
| H2 | WARN | Exhaust CO at idle (ventilation) | ICAO Annex 16 Vol II / OSHA | 1,206.1 | - | g/kg fuel | 3.41 g/s CO at idle: run outdoors or with forced extraction only; CO detector at the operator |
| H3 | INFO | Ingestion / FOD (bellmouth with screen) | 33.76-33.78 | - | - |  | fit a 3-5 mm mesh screen over the bellmouth (costs ~1 % pressure recovery), sweep the area, tie down loose items |
| H4 | INFO | Humidity / rain | 33.78 | 412.8 | - | N at 100 % RH | humid air costs about 1 % thrust; do not run in rain (igniter and electronics) |

Run time 113 s.
