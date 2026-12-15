# Halcyon HX-4 engine simulation (`hx4sim`)

Simulation and test software for the **Halcyon HX-4**, a two-spool mixed-flow
afterburning turbofan for a Mach 2.0 airliner (design study in `index.html`), and
for **HX-4D**, the small single-spool afterburning turbojet recommended as the
first engine to build and fire.

It calculates mass flows, pressures and temperatures at every station, chamber
(combustor) pressure, thrust, fuel flow and nozzle dimensions. It optimises the
cycle, the combustor and the afterburner, and runs the start, acceleration,
afterburner and shutdown sequences with fault injection. It also runs a battery of
the tests used to qualify real engines, and it covers fuels and fuel chemistry,
materials and sound.

Pure Python 3.9+, standard library only. No installation needed:

```bash
python -m hx4sim report --out hx4_report        # everything -> hx4_report/hx4_report.html (+ .md, .json)
python -m hx4sim report --quick                  # ~30 s version (full run ~2 min)
```

A full report from this version is in [`docs/hx4_report.md`](docs/hx4_report.md) (HTML: `docs/hx4_report.html`).

```bash
python -m pytest -q                              # 28 tests, ~30 s
```

## What it found

| | Full-size HX-4 | Half-size HX-4 | HX-4D demonstrator |
|---|---|---|---|
| Fan / impeller diameter | 3.13 m | 1.56 m | 134 mm impeller |
| Dry thrust (sea level) | 731 kN | does not close (see below) | 415 N |
| With afterburner | 1,378 kN | | 545 N |
| Spool speed | 3,078 / 7,173 rpm | 6,156 / 14,346 rpm | 61,900 rpm |
| Turbine | cooled single crystal, T4 1,650-1,900 K | would need the same | uncooled cast Inconel 713C, T4 1,150 K |

1. **The HX-4 design closes.** The Python port reproduces the design study's
   model to within 0.01 %: 233.18 kN maximum-continuous thrust at Mach 2.0 /
   15,300 m, and 733 kN take-off thrust limited by fan choke.
2. **"Half size" is still a 1.56 m, 180-240 kN class engine.** It weighs about
   4.4 t and needs single-crystal, film-cooled turbines and CMC liners.
3. **The HX-4 cycle cannot run on buildable materials.** With uncooled turbines
   (T4 about 1,170-1,230 K), the core cannot drive a fan of pressure ratio 3 at
   OPR 28: the mixer cannot balance and the bypass ratio collapses at every scale.
   Re-optimised for those materials, the cycle becomes a near-zero-bypass
   turbojet (`python -m hx4sim scale --optimise`).
4. **Build the HX-4D first.** It is a single-spool afterburning turbojet that
   tests the HX-4's afterburner, variable nozzle, fuel and control sequences,
   and materials at a size a private builder can make. Its test battery gives
   34 PASS, 9 WARN, 0 FAIL. Each WARN says what to do (see below).

## Commands

| Command | What it does |
|---|---|
| `report [--quick] [--out DIR]` | Runs everything and writes the HTML, Markdown and JSON report |
| `point --alt 15300 --mach 2 --rating maxcont` | HX-4 operating point: thrust, flows, pressures, temperatures, spool speeds, stall margins (`--T4`, `--thrust`, `--ab 1`, `--dT`, `--rh`) |
| `envelope [--dT 15]` | HX-4 rated and installed thrust along the climb corridor, sea level to 18 km, Mach 0 to 2 |
| `mission [--payload kg --fuel kg]` | Reference-aircraft mission: fuel load, fuel burned in each segment, range |
| `scale [--optimise]` | HX-4 at 1.0 to 0.05 scale: size, speeds, mass, cost; whether the cycle closes |
| `demo [--W --PR --T4 --utip]` | HX-4D design point, running line, hot, cold and high-field ambient sweep |
| `sequence [--fault hot_start] [--csv out.csv]` | Start, idle, accel, afterburner light, cancel, cool-down, shutdown; faults `no_lightoff`, `hot_start`, `ab_blowout`, `a8_stuck` |
| `qualify [--engine demo\|hx4] [-v]` | Test battery with PASS/WARN/FAIL; exit code 1 if anything fails |
| `fuels [names] [--blend "Kerosene (1-K)=0.95" "Turbine oil (ester)=0.05"]` | Fuel properties, blends, flame temperatures |
| `nozzle` | Demonstrator nozzle throat and exit dimensions, dry and with afterburner |
| `noise [--ab] [--distance 15]` | Noise against angle, and the distance to fall below 85 dBA |
| `materials` | Material database, HX-4 part materials and what a builder can use instead |
| `calibrate run.csv` | Fits the model to your measured test data (see "After each run") |

## What is modelled

| Area | Module | Method |
|---|---|---|
| Atmosphere, humidity | `atmosphere` | US Standard Atmosphere 1976 to 51 km, ISA deviation, Buck saturation pressure, Sutherland viscosity |
| Gas properties | `thermo` | Walsh & Fletcher cp(T, FAR) polynomials, entropy function |
| Gas dynamics | `gasdyn`, `nozzle` | Isentropic flow, normal and oblique shocks, Prandtl-Meyer, C-D nozzle with under- and over-expansion, divergence losses |
| Intake | `inlet` | STEX streamline-traced intake (design study), MIL-E-5007D, pitot, bellmouth |
| HX-4 cycle | `engine` | Port of the design study: Newton off-design matching (turbine capacities, mixer static-pressure balance, nozzle continuity); ratings limited by T4, T3, N1, N2 and fan choke |
| Demonstrator cycle | `demonstrator` | Single-spool turbojet with afterburner; compressor efficiency fall-off, Stodola turbine, surge line, flow-dependent losses |
| Fuels | `fuels` | 15 fuels (Jet-A, JP-8, JP-5, kerosene, diesel, HEFA SAF, propane, methane, hydrogen, alcohols, oil); blends; viscosity against temperature |
| Chemistry | `chemistry` | NASA 7-coefficient thermo (GRI-Mech 3.0), 11-species chemical equilibrium (element potentials), adiabatic flame temperature (checked against Cantera within 1 K), NOx/CO emission indices, ICAO LTO and NOx limits |
| Combustion | `combustion`, `combustor` | Laminar flame speed, PSR blow-out loop with one-step kinetics, Lefebvre loading parameter, atomisation (SMD), evaporation, spark ignition energy, liner temperature, pattern factor; combustor sizing and optimisation |
| Afterburner | `afterburner` | Flame-holder blow-off in vitiated air, Rayleigh loss and thermal choking, screech, rumble and vortex-shedding frequencies, screech liner, light-off schedule; optimisation |
| Stability | `stability` | Surge-margin stack-up, transient working line, deceleration lean blow-out, thermo-acoustic screen |
| Sequences | `sequences` | Spool dynamics with starter, igniter, speed governor, acceleration, deceleration and EGT limiters, afterburner arm and nozzle interlock, abort logic |
| Structures | `structures` | Annulus sizing, blade centrifugal stress, disk burst, blade frequencies and Campbell crossings, shaft critical speed, bearing DN, containment, tip clearance, low-cycle fatigue |
| Materials | `materials` | 20 alloys and composites: strength against temperature, Larson-Miller creep, expansion, conductivity, damping, cost, buildability, sound transmission loss |
| Noise | `acoustics` | SAE ARP876 / ANOPP jet mixing, shock-cell noise, Heidmann fan noise, combustion noise, ISO 9613-1 absorption, PNL and dBA, OSHA/NIOSH exposure, casing break-out by material, liner tuning |
| Envelope, drag | `envelope` | Altitude × Mach × day sweeps; pod skin-friction and wave drag; intake bleed and spill drag |
| Mission, fuel | `mission` | Energy-method climb, cruise-climb specific range, reserves; demonstrator fuel system (pump, injectors, lines, spray bar), fuel budget, fuel trade |
| Optimisation | `optimize` | Nelder-Mead and Pareto; HX-4 cycle trades, cycle re-optimisation for scaled models, demonstrator PR/T4, afterburner layout |
| Test battery | `qualification` | Items modelled on 14 CFR Part 33 (33.27, 33.62-33.94), JSSG-2007 / MIL-HDBK-1783B afterburner items, ICAO emissions, noise exposure, test-stand safety |
| Calibration | `calibrate` | Least-squares fit of component efficiencies to measured run data |

## Accuracy

These are preliminary-design models, the kind used before hardware exists.
Expect performance within about ±5-10 % once the model is calibrated to your
engine, and treat stresses, lives and noise as ±20-30 %. Blade frequencies,
combustor efficiency at idle and afterburner stability need rig or engine tests.
Never use the model to justify running past a limit that the hardware has not
demonstrated.

Validation in `tests/`:

* the HX-4 cycle against the original JavaScript model;
* flame temperatures against Cantera;
* gas-dynamic and ISA identities;
* sequence fault handling;
* calibration recovering known efficiencies.

## The test battery

`python -m hx4sim qualify -v` grades about 55 items. The demonstrator warnings
to act on before the first run:

| Item | Action |
|---|---|
| Blade resonances in the running range | Ping-test (tap-test) the turbine wheel and impeller, and move or step through the crossing speeds |
| Containment | The case cannot hold a disk burst. Fit a steel containment ring, use a sandbag or steel barrier, and keep everyone out of the plane of rotation (±15°) |
| Idle combustion efficiency | Use vaporiser sticks or a duplex nozzle, and confirm with an exhaust CO probe; raise idle speed if needed |
| Atomisation at idle | The fuel system turndown is too large for one simplex nozzle; use duplex or vaporisers |
| Fuel flash point (38 °C) below hot ambient | Use a closed, vented, earthed tank; no open containers |
| Hot streak and afterburner liner temperature | Do a combustor rig test with a thermocouple rake; film-cool the afterburner liner with about 10 % of the flow |
| Noise (≈125 dBA at 15 m with afterburner) | Run from a control position behind a barrier, with double hearing protection |
| CO at idle | Run outdoors only, and keep a CO detector at the operator |

## Safety: building and firing a jet engine with an afterburner

This software cannot make an engine safe. People are killed and maimed by
small turbines: by rotor bursts, fuel fires, burns and hearing loss. Follow
these rules as a minimum:

1. **Build up in steps; never go straight to afterburner.**
   1. Spin-test each rotor to 120 % speed in a pit or containment rig. This is
      the 33.27 overspeed test.
   2. Balance the rotor assembly to G2.5 or better.
   3. Motor the engine with the starter and no fuel. Check bearings,
      vibration and oil.
   4. Light off and hold idle.
   5. Step the speed up in 10 % increments, holding at each step. Record data
      and calibrate the model at each step.
   6. Run at maximum dry.
   7. Only then light the afterburner, starting with the pilot zone alone.
2. **Engine stand.**
   * Bolt it to a heavy thrust stand rated for at least 3 times the cold-day
     afterburner thrust (2.5 kN).
   * Use a load cell for thrust.
   * Keep a clear zone at least 40 m behind the nozzle (jet blast).
   * Keep nothing flammable downstream.
3. **People.**
   * Stand behind a steel or sandbag barrier, outside the plane of rotation.
   * Have at least two people present, and a remote fuel shut-off and
     ignition kill.
   * Keep a CO2 or dry-powder extinguisher of 6 kg or more, plus a second
     one, at the stand.
   * Wear double hearing protection, eye protection and fire-resistant
     clothing.
4. **Controls.**
   * The controller must enforce every limit in `sequences.Limits`: N_max
     103 %, EGT 1,000 K (1,100 K during starts), hung-start and no-light-off
     timers, acceleration and deceleration limiters.
   * The afterburner nozzle interlock must be in place.
   * Every abort must shut the fuel off automatically. Test each abort with
     the fuel cold before the first live run. The `sequence --fault ...`
     scenarios show the expected behaviour.
5. **Instrumentation.**
   * Spool speed (two independent sensors, one feeding the overspeed trip).
   * EGT: at least four thermocouples, averaged, plus a fast single
     thermocouple for the trip.
   * Compressor delivery pressure P3 and fuel pressure.
   * Fuel flow (turbine meter or a tank on a load cell).
   * Thrust load cell, vibration accelerometer, oil pressure.
   * Afterburner T7 or a flame detector, and nozzle-position feedback.
6. **Site and law.**
   * Run outdoors and away from buildings and people.
   * Check local noise ordinances and fire codes. Tell the fire service if
     your area requires it.
   * The 85 dBA distance with the afterburner lit is about 800 m. Neighbours
     will hear it.
7. **Fuel.**
   * Use Jet-A or kerosene with 4-6 % turbine oil only if the bearings are
     fuel-lubricated. The model includes the blend.
   * Never use gasoline or alcohol without redesigning the fuel system. The
     fuel table shows why: alcohols need 1.7-2.3 times the flow.

## After each run: feed the data back

Save steady points to a CSV. `examples/format_example_not_real_data.csv` shows
the format; its values are made up. Then run:

```bash
python -m hx4sim calibrate my_run.csv
```

This fits compressor and turbine efficiency, combustion efficiency and the
nozzle thrust coefficient to your engine, and prints model against measured
values. The more speeds you log, from idle to maximum, the better the fit.
Re-run `qualify` with the calibrated values before raising any limit.

## Using it from Python

```python
from hx4sim.engine import HX4Engine
from hx4sim.atmosphere import FlightCondition
from hx4sim import demonstrator as demo, sequences, qualification

e = HX4Engine({"ab_fit": True})
r = e.rated(FlightCondition(alt=11000, mach=1.2).cond(noEj=True))
print(r["o"]["Fn"], r["limit"])

des = demo.design(PR_des=4.0, T4_des=1180)          # try a variant of the demonstrator
B = qualification.demonstrator_battery(des)
print(B.counts)
```
