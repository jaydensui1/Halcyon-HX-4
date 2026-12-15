"""Qualification test battery.

Runs the analyses that stand in for the tests a new turbine engine has to pass,
and grades each one PASS / WARN / FAIL / INFO with its margin.

The list follows the civil certification standard for engines (14 CFR Part 33:
33.27 overspeed, 33.62 stress analysis, 33.63/33.83 vibration, 33.64 static
parts, 33.65 surge and stall, 33.66 bleed, 33.67 fuel system, 33.68 icing,
33.69 ignition, 33.70 life-limited parts (LCF), 33.71 lubrication, 33.73 power
response, 33.76-33.78 ingestion, 33.87 endurance, 33.88 over-temperature,
33.89 operation, 33.94 containment) and the military afterburner
qualification items of JSSG-2007 / MIL-HDBK-1783B (augmentor light-off and
blow-out, screech and rumble, nozzle-area transients, light-off pulse on the
compressor), plus emissions (ICAO Annex 16 Vol II), noise exposure (OSHA /
NIOSH) and test-stand safety.

A PASS here means *the model predicts margin*, not that the hardware is
qualified: every item must still be demonstrated on an instrumented engine.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from . import demonstrator as demo
from . import sequences as seqm
from . import structures as stc
from . import combustor as cmb
from . import afterburner as abm
from . import stability as stab
from . import acoustics as ac
from . import envelope as env
from . import mission as mis
from .fuels import get_fuel, viscosity_at
from .materials import get_material

PASS, WARN, FAIL, INFO = "PASS", "WARN", "FAIL", "INFO"


@dataclass
class TestResult:
    id: str
    name: str
    standard: str
    status: str
    value: object = None
    limit: object = None
    units: str = ""
    detail: str = ""

    def row(self):
        return {"id": self.id, "test": self.name, "standard": self.standard, "status": self.status, "value": self.value,
                "limit": self.limit, "units": self.units, "detail": self.detail}


@dataclass
class Battery:
    title: str
    results: list = field(default_factory=list)
    data: dict = field(default_factory=dict)

    def add(self, *a, **k):
        r = TestResult(*a, **k)
        self.results.append(r)
        return r

    def grade(self, id, name, standard, ok, value, limit, units="", detail="", warn=False):
        st = PASS if ok else (WARN if warn else FAIL)
        return self.add(id, name, standard, st, _r(value), _r(limit), units, detail)

    @property
    def counts(self):
        c = {PASS: 0, WARN: 0, FAIL: 0, INFO: 0}
        for r in self.results:
            c[r.status] += 1
        return c

    def rows(self):
        return [r.row() for r in self.results]


def _r(v):
    if isinstance(v, float):
        if v == 0 or math.isinf(v) or math.isnan(v):
            return v
        mag = abs(v)
        return round(v, 3 if mag < 10 else (2 if mag < 100 else (1 if mag < 1e4 else 0)))
    return v


# =========================================================================== HX-4D ground demonstrator
def demonstrator_battery(des=None, fuel="Jet-A", target_thrust=400.0, planned_hours=25.0, planned_starts=300,
                         cold_C=-30.0, hot_C=45.0, case_material="SS 321", case_thickness_mm=2.0,
                         impeller_material="Al 2618-T61", operator_distance_m=15.0):
    """Full battery for the HX-4D single-spool afterburning turbojet."""
    des = des or demo.design()
    d, geo, o = des["d"], des["geo"], des["o"]
    B = Battery("HX-4D ground demonstrator")
    f = get_fuel(fuel)
    SLSc = {"T0": 288.15, "P0": 101325.0, "M0": 0.0}

    # ---------------------------------------------------------------- performance
    wet = demo.offdesign(des, o["T4"], dict(SLSc, ab=1.0), des["x"])["o"]
    B.data["design"] = o
    B.data["wet"] = wet
    B.grade("P1", "Design-point thrust (ISA sea-level static, dry)", "performance", o["Fn"] >= target_thrust, o["Fn"], target_thrust, "N",
            f"airflow {o['W']:.3f} kg/s, PR {o['PR']:.2f}, T4 {o['T4']:.0f} K, {geo['N_rpm']:,.0f} rpm")
    aug = wet["Fn"] / o["Fn"]
    B.grade("P2", "Afterburner thrust augmentation", "JSSG-2007 A.4.1", aug >= 1.25, aug, 1.25, "x dry",
            f"wet {wet['Fn']:.0f} N at T7 {wet['T7']:.0f} K, total fuel {wet['WfT'] * 1e3:.1f} g/s", warn=True)
    envl = env.demonstrator_envelope(des, ambients=[("cold", 0, cold_C), ("ISA", 0, 15.0), ("hot", 0, hot_C)])
    B.data["envelope"] = env.demonstrator_envelope(des)
    hot = envl[2]
    cold = envl[0]
    lapse = hot["Fn"] / envl[1]["Fn"]
    B.grade("P3", f"Hot-day thrust ({hot_C:.0f} C)", "performance", lapse >= 0.70, lapse * 100, 70, "% of ISA",
            f"{hot['Fn']:.0f} N, limited by {hot['limit']}", warn=True)
    B.grade("P4", f"Cold-day speed and pressure ({cold_C:.0f} C)", "33.27 / 33.64", cold["N"] <= d["Nmax"] + 1e-3,
            cold["N"] * 100, d["Nmax"] * 100, "% N", f"thrust {cold['Fn']:.0f} N (+{(cold['Fn'] / envl[1]['Fn'] - 1) * 100:.0f} %): "
            f"mount and thrust stand must take the cold-day afterburner load of {cold.get('Fn_ab', 0):.0f} N")

    # ---------------------------------------------------------------- rotor integrity
    rot = stc.demonstrator_rotor(des, impeller_material=impeller_material)
    B.data["rotor"] = {k: ({a: b for a, b in v.items() if a != "stage"} if isinstance(v, dict) else v) for k, v in rot.items()}
    imp, tur = rot["impeller"], rot["turbine"]
    B.grade("S1", "Impeller burst margin at max speed", "33.27 (120 % overspeed)", imp["burst_margin"] >= 1.25, imp["burst_margin"], 1.25,
            "x N_max", f"{imp['material']}, tip {imp['U_tip_m_s']:.0f} m/s, Ø {imp['D_m'] * 1e3:.0f} mm")
    B.grade("S2", "Turbine wheel burst margin at max speed", "33.27", tur["burst"]["burst_margin"] >= 1.25, tur["burst"]["burst_margin"],
            1.25, "x N_max", f"{tur['material']}, disk at {tur['burst']['T_disk_K']:.0f} K")
    B.grade("S3", "Impeller peak stress vs yield", "33.62", imp["SF_yield"] >= 1.25, imp["SF_yield"], 1.25, "safety factor",
            f"{imp['sigma_peak_MPa']:.0f} MPa at {imp['T_metal_K']:.0f} K (yield {imp['yield_MPa']:.0f} MPa)", warn=imp["SF_yield"] >= 1.1)
    B.grade("S4", "Turbine blade root stress vs yield", "33.62", tur["SF_yield"] >= 1.5, tur["SF_yield"], 1.5, "safety factor",
            f"{tur['sigma_root_MPa']:.0f} MPa at {tur['T_blade_K']:.0f} K")
    life = tur["rupture_h"] or 0
    B.grade("S5", "Turbine blade creep-rupture life at max dry", "33.14 / 33.62", life >= 3 * planned_hours, life, 3 * planned_hours, "h",
            f"Larson-Miller, planned running {planned_hours:.0f} h x 3 safety", warn=life >= planned_hours)
    # 33.88 over-temperature: 5 min at limit + 42 K EGT
    mt = get_material(tur["material"])
    T_ot = tur["T_blade_K"] + 42 / 0.82
    life_ot = mt.rupture_life_h(tur["sigma_root_MPa"] * 1e6, T_ot) or 0
    dmg = (5 / 60) / max(life_ot, 1e-9)
    B.grade("S6", "Over-temperature run: 5 min at EGT limit + 42 K", "33.88", dmg < 0.05, dmg * 100, 5, "% creep life used",
            f"blade at {T_ot:.0f} K has {life_ot:.1f} h rupture life", warn=dmg < 0.2)
    lcf = min(imp["LCF_cycles"], tur["LCF_cycles"])
    B.grade("S7", "Low-cycle fatigue (start-stop cycles)", "33.70", lcf >= planned_starts, lcf, planned_starts, "cycles",
            "Manson universal slopes, life / 3")
    cr = stc.campbell(tur["stage"], rot["rpm_max"]) + [dict(c, part="impeller") for c in stc.campbell(imp["stage"], rot["rpm_max"])]
    steady = [c for c in cr if c["in_steady_range"]]
    B.data["campbell"] = cr
    B.add("S8", "Blade resonance crossings in the steady running range", "33.63 / 33.83", WARN if steady else PASS, len(steady), 0,
          "crossings", "; ".join(f"{c.get('part', 'turbine')} {c['mode']} x {c['excitation']} at {c['fraction_of_max'] * 100:.0f} %"
                                 for c in steady) + (" - ping-test the wheels and avoid dwelling at these speeds" if steady else ""))
    sh = rot["shaft"]
    B.grade("S9", "Shaft first bending critical speed", "rotordynamics", sh["critical_margin"] >= 1.2, sh["critical_margin"], 1.2,
            "x N_max", f"shaft Ø {sh['d_outer_mm']:.1f}/{sh['d_inner_mm']:.1f} mm {sh['material']}, sized for {sh['sized_for']}; "
            "rigid-body modes on soft (O-ring damped) bearing mounts must be crossed quickly below idle")
    brg = stc.bearing_dn(max(sh["d_outer_mm"] * 0.6, 8.0), rot["rpm_max"], "oil-mist hybrid ceramic")
    B.grade("S10", "Bearing DN (hybrid ceramic, oil mist)", "33.71", brg["ok"], brg["DN"], brg["limit"], "mm.rpm",
            f"utilisation {brg['utilisation'] * 100:.0f} %; oil-mist or fuel-oil lubrication 4-6 % oil", warn=True)
    st_c = stc.Stage(**{**tur["stage"].__dict__, "T_metal": 850.0})
    cont = stc.containment_thickness(st_c, rot["rpm_max"] * 1.2, case_material)
    B.grade("S11", "Blade containment (one blade at 120 % speed)", "33.94", case_thickness_mm >= cont["thickness_mm"],
            case_thickness_mm, cont["thickness_mm"], "mm", f"{case_material} case; a disk burst can NOT be contained: "
            "keep everybody out of the plane of rotation (±15°) and use a steel/sandbag barrier", warn=True)

    # ---------------------------------------------------------------- combustor
    run = demo.running_line(des, [1.0 - 0.05 * k for k in range(13)])
    idle = min(run, key=lambda p: abs(p["N"] - 0.40))
    geo_c, trade = cmb.design_for_engine(o, idle, f)
    B.data["combustor_geometry"] = geo_c.__dict__
    B.data["combustor_trade"] = trade
    cmax = cmb.analyse(o, geo_c, f)
    cidle = cmb.analyse(idle, geo_c, f)
    B.data["combustor"] = {"max": cmax, "idle": cidle}
    B.grade("C1", "Combustion efficiency at idle (loading parameter)", "33.89", cidle["eta_theta"] >= 0.90, cidle["eta_theta"] * 100, 90,
            "%", f"theta {cidle['theta']:.2e} at T3 {idle['T3']:.0f} K / P3 {idle['P3'] / 1e5:.2f} bar. Lefebvre's correlation is for "
            "pressure atomisers; vaporiser sticks that pre-heat the fuel, or a higher idle speed, raise it. Check with an exhaust CO probe",
            warn=cidle["eta_theta"] >= 0.55)
    B.add("C1b", "Combustor geometry (sized and optimised)", "design", INFO, round(geo_c.pz_air_frac, 2), None, "primary-zone air share",
          f"annular liner Ø{geo_c.D_mean * 1e3:.0f} mm mean, height {geo_c.h_liner * 1e3:.0f} mm, length {geo_c.L_liner * 1e3:.0f} mm, "
          f"casing reference area {geo_c.A_ref * 1e4:.0f} cm², {geo_c.n_injectors} injectors/vaporisers, max-power efficiency "
          f"{cmax['eta_theta'] * 100:.1f} %")
    for lab, c in (("max", cmax), ("idle", cidle)):
        B.grade(f"C2.{1 if lab == 'max' else 2}", f"Flame stability (PSR blow-out) at {lab}", "33.89", c["stability_margin"] >= 1.5, c["stability_margin"], 1.5,
                "x blow-out residence time", f"primary-zone phi {c['phi_primary']:.2f}, residence {c['tau_primary_ms']:.2f} ms")
    rmin = stab.min_decel_ratio(idle, geo_c, f)
    lim = seqm.Limits()
    B.grade("C3", "Deceleration lean blow-out (fuel chop to schedule)", "33.89 / 33.73", rmin <= lim.lean_ratio_min, rmin, lim.lean_ratio_min,
            "Wf/Wf_ss", "minimum ratio that keeps phi >= 1.25 x LBO vs the control's deceleration limiter")
    from .combustor import ignition_analysis
    W_lo = o["W"] * 0.10
    ign = ignition_analysis(W_lo, 295.0, 101325.0 * 1.01, 0.03, geo_c, f, smd=80e-6, igniter_J=2.0)
    B.data["ignition"] = ign
    B.grade("C4", "Light-off at 10 % speed (spark energy margin)", "33.69", ign["energy_margin"] >= 1.0, ign["energy_margin"], 1.0, "x MIE",
            f"primary-zone phi {ign['phi_primary']:.2f}, {ign['V_primary_m_s']:.1f} m/s; a propane/butane start-gas torch is more robust",
            warn=True)
    liner = get_material("Hastelloy X")
    B.grade("C5", "Liner wall temperature", "33.64", cmax["T_liner_K"] <= liner.T_max, cmax["T_liner_K"], liner.T_max, "K",
            f"film effectiveness {geo_c.film_effectiveness:.2f}, Hastelloy X")
    T_hot = cmax["T_hot_streak_K"] - 0.35 * (o["T4"] - o["T5"])
    B.grade("C6", "Hot streak on the turbine wheel", "33.64", T_hot <= mt.T_max, T_hot, mt.T_max, "K",
            f"pattern factor {cmax['pattern_factor']:.2f} (needs a combustor rig test; worst single vaporiser sets the life)", warn=True)
    ta = stab.thermoacoustic_screen(geo_c, o)
    watch = [m for m in ta if m["risk"] == "watch"]
    B.add("C7", "Thermo-acoustic (combustion instability) screen", "33.89", WARN if watch else PASS, len(watch), 0, "modes",
          "; ".join(f"{m['mode']} {m['f_Hz']:.0f} Hz" for m in watch) or "no driven mode predicted")

    # ---------------------------------------------------------------- fuel system
    line = seqm.RunningLine.from_demonstrator(des)
    fs = mis.fuel_system(des, line, fuel)
    B.data["fuel_system"] = fs
    B.grade("F1", "Atomisation at idle (simplex nozzle turndown)", "33.67", fs["SMD_idle_um"] <= 120, fs["SMD_idle_um"], 120, "µm SMD",
            "; ".join(fs["advice"]) or f"turndown {fs['turndown']:.1f}:1", warn=True)
    if f.freeze_C is not None:
        B.grade("F2", f"Fuel freeze point vs coldest ambient ({cold_C:.0f} C)", "33.67", f.freeze_C <= cold_C - 3, f.freeze_C, cold_C - 3, "C",
                f.name)
    if f.flash_C is not None:
        B.grade("F3", f"Fuel flash point vs hottest ambient ({hot_C:.0f} C)", "fire safety", f.flash_C >= hot_C, f.flash_C, hot_C, "C",
                "above the flash point the vapour over the tank is flammable: closed, vented, grounded tank; no open containers", warn=True)
    nu = viscosity_at(f, cold_C)
    if nu:
        B.grade("F4", f"Fuel viscosity at {cold_C:.0f} C", "33.67 / ASTM D1655", nu <= 12.0, nu, 12.0, "cSt",
                "high viscosity coarsens the spray and can stop a cold start: warm the fuel", warn=True)
    B.add("F5", "Fuel pump and lines", "33.67", INFO, round(fs["pump_pressure_bar"], 1), None, "bar",
          f"{fs['pump_flow_L_min']:.2f} L/min incl. AB, {fs['pump_power_W']:.0f} W, line ID >= {fs['line_ID_mm']:.1f} mm, "
          f"{fs['filter_um']} µm filter, AB spray bar {fs['ab_spraybar_holes']} x Ø{fs['ab_hole_d_mm']:.2f} mm at {fs['ab_supply_bar']:.1f} bar")

    # ---------------------------------------------------------------- stability, sequences, operability
    hw = seqm.Hardware.sized_for(line, seqm.spool_inertia_demonstrator(des))
    nominal = seqm.simulate(line, hw, lim)
    B.data["sequence"] = nominal
    stk = stab.stackup(stab.STACKUP_GROUND_MODEL, transient=0.0)
    sm_idle = min(line.SM[:3])
    B.grade("O1", "Steady surge margin at max (vs stack-up)", "33.65", o["SM"] >= stk["required"], o["SM"] * 100, stk["required"] * 100, "%",
            "required = random RSS + deterioration + Reynolds + distortion (transient checked in O3)")
    B.grade("O2", "Steady surge margin near idle", "33.65", sm_idle >= stk["required"], sm_idle * 100, stk["required"] * 100, "%")
    smin = min(s for s in nominal.SM if s is not None)
    B.grade("O3", "Minimum transient surge margin (start, accel, AB light, decel)", "33.65 / 33.73", smin >= lim.SM_min, smin * 100,
            lim.SM_min * 100, "%")
    for c in nominal.checks:
        if "acceleration" in c["check"]:
            B.grade("O4", "Acceleration flight idle -> 95 % thrust", "33.73", c["pass"], c["value"], c["limit"], "s")
    failed = [c["check"] for c in nominal.checks if not c["pass"]]
    B.grade("O5", "Nominal start -> idle -> max -> AB -> cancel -> cool-down -> shutdown", "33.89", not failed and not nominal.aborted,
            len(nominal.checks) - len(failed), len(nominal.checks), "checks passed", "; ".join(failed) or "all sequence checks passed")
    faults = {"no_lightoff": "no light-off", "hot_start": "hot start", "ab_blowout": "AB flame-out", "a8_stuck": "AB INHIBIT"}
    B.data["fault_runs"] = {}
    for k, key in faults.items():
        R = seqm.simulate(line, hw, lim, faults=(k,))
        B.data["fault_runs"][k] = R
        text = (R.aborted or "") + " ".join(e[1] for e in R.events)
        surged = R.aborted and "surge" in R.aborted
        ok = key in text and not surged
        B.grade(f"O6.{list(faults).index(k) + 1}", f"Fault protection: {k.replace('_', ' ')}", "33.89 / 33.28 controls", ok, "detected" if ok else "missed",
                "detected", "", (R.aborted or next((e[1] for e in R.events if key in e[1]), "")))
    B.add("O7", "Fuel per test run / tank size", "test planning", INFO, round(nominal.fuel_used_kg, 2), None, "kg",
          "{tank_L} L tank for {runs} runs/day".format(**mis.test_fuel_budget(nominal, fuel), runs=4))

    # ---------------------------------------------------------------- afterburner
    from .optimize import afterburner_optimize
    abo = afterburner_optimize(wet, f, margin_req=1.5)
    abd = abo["best"]["design"] if abo["best"] else abm.AfterburnerDesign(M_holder=0.16, blockage=0.35, gutter_width=None)
    ab = abm.analyse(wet, abd, f)
    B.data["afterburner"] = ab
    B.data["afterburner_design"] = abd.__dict__
    B.add("A0", "Afterburner flame-holder design (optimised)", "design", INFO, round(ab["duct_diameter_m"] * 1e3), None, "mm duct Ø",
          f"holder Mach {abd.M_holder}, blockage {abd.blockage:.2f}, V-gutter {ab['gutter_width_m'] * 1e3:.0f} mm, "
          f"length {ab['combustion_length_m'] * 1e3:.0f} mm, {sum(1 for r in abo['rows'] if r['ok'])} of {len(abo['rows'])} layouts meet the margins")
    B.grade("A1", "Flame-holder blow-off margin (vitiated air)", "JSSG-2007 A.4.4.1", ab["blowoff_margin"] >= 1.3, ab["blowoff_margin"], 1.3,
            "x lip velocity", f"lip velocity {ab['V_lip_m_s']:.0f} m/s vs blow-off {ab['V_blowoff_m_s']:.0f} m/s, vitiated S_L {ab['S_L_vitiated_m_s']:.2f} m/s")
    B.grade("A2", "No thermal choking in the duct", "JSSG-2007", not ab["thermal_choke"], "no" if not ab["thermal_choke"] else "CHOKED",
            "no", "", f"total-pressure ratio for heat addition {ab['Pt_ratio_heat_addition'] or 0:.3f}")
    co = ab["acoustic_coincidence"]
    B.add("A3", "Screech / rumble vs vortex shedding", "MIL-HDBK-1783B 4.4.1.8", WARN if co else PASS, ", ".join(co) or "none", None, "",
          f"1T {ab['f_screech_1T_Hz']:.0f} Hz, 1R {ab['f_screech_1R_Hz']:.0f} Hz, rumble {ab['f_rumble_Hz']:.0f} Hz, shedding "
          f"{ab['f_vortex_shedding_Hz']:.0f} Hz; liner porosity {ab['screech_liner']['porosity'] * 100:.1f} % "
          f"({'practical' if ab['screech_liner']['practical'] else 'not practical'})")
    sm_ab = min((s for s, p in zip(nominal.SM, nominal.phase) if p == "ab" and s is not None), default=None)
    if sm_ab is not None:
        B.grade("A4", "Light-off pressure pulse on the compressor", "JSSG-2007 A.4.4.2", sm_ab >= lim.SM_min, sm_ab * 100, lim.SM_min * 100, "%",
                "nozzle opens 0.5 s ahead of AB fuel (nozzle leads on light, lags on cancel)")
    B.add("A5", "Variable nozzle opening required", "JSSG-2007", INFO, round(ab["A8_opening_ratio"], 2), None, "x dry A8",
          f"dry A8 {geo['A8'] * 1e4:.1f} cm², wet {geo['A8'] * ab['A8_opening_ratio'] * 1e4:.1f} cm²; a fixed nozzle sized for AB "
          "would lose most of the dry thrust")
    abl = get_material("Haynes 188")
    B.grade("A6", "Afterburner liner temperature (film cooled)", "33.64", True if wet["T7"] * 0.55 + o["T5"] * 0.45 <= abl.T_max else False,
            wet["T7"] * 0.55 + o["T5"] * 0.45, abl.T_max, "K", "needs a cooling liner fed by the core flow (~10 % of the duct flow)",
            warn=True)

    # ---------------------------------------------------------------- environment and safety
    at_op = ac.simple_engine_observer(wet, operator_distance_m, 135)
    at_op_dry = ac.simple_engine_observer(o, operator_distance_m, 135)
    r85, th85 = ac.simple_safe_distance(wet)
    B.data["noise"] = {"dry_dBA": at_op_dry["dBA"], "wet_dBA": at_op["dBA"], "r85_m": r85, "theta": th85,
                       "directivity_wet": [(th, ac.simple_engine_observer(wet, operator_distance_m, th)["dBA"]) for th in range(20, 171, 10)],
                       "directivity_dry": [(th, ac.simple_engine_observer(o, operator_distance_m, th)["dBA"]) for th in range(20, 171, 10)]}
    B.add("N1", f"Noise at the operator ({operator_distance_m:.0f} m, 135°, afterburner)", "OSHA 1910.95 / NIOSH", WARN, round(at_op["dBA"], 1),
          85, "dBA", f"dry {at_op_dry['dBA']:.0f} dBA; allowed unprotected {ac.niosh_permissible_minutes(at_op['dBA']) * 60:.1f} s/day (NIOSH); "
          f"{ac.hearing_protection(at_op['dBA'])}")
    B.add("N2", "Distance to 85 dBA (afterburner, loudest angle)", "OSHA / NIOSH", INFO, round(r85), None, "m",
          f"at {th85}° from the intake axis: neighbours and spectators must be beyond this or behind barriers")
    for j, (mat, t) in enumerate(((case_material, case_thickness_mm / 1e3), ("Inconel 718", 0.0015), ("Ti-6Al-4V", 0.002)), 1):
        cb = ac.casing_breakout(o, {"dTdes": o["T4"] - o["T5"], "core_f_peak": 800.0}, mat, t, r=1.0)
        B.add(f"N3.{j}", f"Combustion noise through the casing: {mat} {t * 1e3:.1f} mm", "materials / sound", INFO,
              round(cb["breakout_dBA_at_r"], 1), None, "dBA at 1 m", f"coincidence {cb['coincidence_Hz']:.0f} Hz, loss factor {cb['loss_factor']}")
    # jet blast: centre-line velocity and excess temperature decay (round jet, x > 6 D)
    Dj = math.sqrt(4 * wet["nz"]["A9"] / math.pi)
    Vj, Tj = wet["nz"]["V"], wet["nz"]["Ts"]
    x_v = 6.2 * Dj * Vj / 10.0
    x_t = 5.0 * Dj * (Tj - 288) / 30.0
    B.data["jet_blast"] = {"V_exit": Vj, "T_exit": Tj, "D_exit": Dj, "x_10m_s": x_v, "x_plus30K": x_t}
    B.add("H1", "Jet-blast hazard zone behind the nozzle (afterburner)", "test-stand safety", INFO, round(max(x_v, x_t), 1), None, "m",
          f"exit {Vj:.0f} m/s, {Tj:.0f} K: centre-line velocity below 10 m/s after {x_v:.1f} m, below +30 K after {x_t:.1f} m; "
          "nothing flammable within 2x this distance")
    cm = B.data["combustor"]["idle"]
    B.add("H2", "Exhaust CO at idle (ventilation)", "ICAO Annex 16 Vol II / OSHA", WARN, round(cm["EI_CO"], 1), None, "g/kg fuel",
          f"{cm['EI_CO'] * idle['Wf']:.2f} g/s CO at idle: run outdoors or with forced extraction only; CO detector at the operator")
    B.add("H3", "Ingestion / FOD (bellmouth with screen)", "33.76-33.78", INFO, None, None, "",
          "fit a 3-5 mm mesh screen over the bellmouth (costs ~1 % pressure recovery), sweep the area, tie down loose items")
    B.add("H4", "Humidity / rain", "33.78", INFO, round(env.demonstrator_envelope(des, ambients=[("ISA", 0, 15.0)], rh=1.0, with_ab=False)[0]["Fn"], 1),
          None, "N at 100 % RH", "humid air costs about 1 % thrust; do not run in rain (igniter and electronics)")
    return B


# =========================================================================== full-size HX-4
def hx4_battery(engine=None, quick=False):
    """Battery for the full-size HX-4 design (cruise and take-off ratings, structures, combustor, AB, noise, emissions)."""
    from .engine import HX4Engine, SLS, cruise_cond, tsfc
    from .chemistry import ICAO_LTO, caep_nox_limit, ei_nox_p3t3
    e = engine or HX4Engine({"ab_fit": True})
    d = e.d
    B = Battery("HX-4 full-size design")
    cr = e.rated(dict(cruise_cond(d), noEj=True), "maxcont")
    oc = cr["o"]
    B.data["cruise"] = oc
    B.grade("P1", "Max-continuous thrust at Mach 2.0 / 15,300 m", "design requirement", oc["Fn"] >= 233.18e3 * 0.999, oc["Fn"] / 1e3, 233.18,
            "kN", f"TSFC {tsfc(oc):.4f} kg/(N h), limit {cr['limit']}")
    to = e.rated(dict(SLS, noEj=True), "takeoff")
    ot = to["o"]
    B.data["takeoff"] = ot
    B.add("P2", "Take-off thrust (SLS, dry)", "performance", INFO, round(ot["Fn"] / 1e3, 1), None, "kN", f"limit {to['limit']}, W2 {ot['W2']:.0f} kg/s")
    try:
        w = e.with_afterburner(dict(SLS, noEj=True), 1.0, to)["o"]
        B.data["takeoff_wet"] = w
        B.add("P3", "Take-off thrust with afterburner (SLS)", "performance", INFO, round(w["Fn"] / 1e3, 1), None, "kN",
              f"T7 {w['T7']:.0f} K, augmentation x{w['Fn'] / ot['Fn']:.2f}")
    except Exception as ex:  # noqa: BLE001
        w = None
        B.add("P3", "Take-off thrust with afterburner (SLS)", "performance", WARN, None, None, "", str(ex)[:120])
    corridor = env.HX4_CORRIDOR if not quick else [(0, 0.0), (11000, 0.95), (15300, 2.0)]
    rows = env.hx4_envelope(e, corridor, {"ISA": 0.0, "hot (ISA+15)": 15.0} if not quick else {"ISA": 0.0})
    B.data["envelope"] = rows
    ok_rows = [r for r in rows if r.get("ok")]
    stk = stab.stackup(stab.STACKUP_FLIGHT, transient=0.0)
    worst = min(ok_rows, key=lambda r: min(r["SM_fan"], r["SM_hpc"]))
    smw = min(worst["SM_fan"], worst["SM_hpc"])
    B.grade("O1", "Lowest steady stall margin over the flight corridor", "33.65", smw >= stk["required"], smw * 100, stk["required"] * 100, "%",
            f"at {worst['alt_m']:.0f} m / M {worst['mach']} ({worst['day']}); requirement excludes the transient allowance", warn=True)
    T3max = max(r["T3"] for r in ok_rows)
    B.grade("O2", "Compressor delivery temperature T3 over the corridor", "33.64 / disk life", T3max <= d["T3max"] + 1, T3max, d["T3max"], "K")
    B.grade("O3", "Every corridor point converges", "operability", len(ok_rows) == len(rows), len(ok_rows), len(rows), "points")
    # structures
    stages = stc.meanline_stages(e.des["o"], e)
    rpm = {"LP": e.N1_rpm_100 * d["N1max"], "HP": e.N2_rpm_100 * d["N2max"]}
    for i, st in enumerate(stages, 1):
        b = stc.disk_burst(st, rpm[st.spool] / 1.0, rpm[st.spool])
        B.grade(f"S1.{i}", f"{st.name}: disk burst margin", "33.27", b["burst_margin"] >= 1.22, b["burst_margin"], 1.22, "x N_max",
                f"{st.disk_material}, rim {b['U_rim_m_s']:.0f} m/s")
        m = get_material(st.blade_material)
        sf = m.yield_at(st.T_metal) / stc.blade_root_stress(st, rpm[st.spool])
        B.grade(f"S2.{i}", f"{st.name}: blade root stress", "33.62", sf >= 1.5, sf, 1.5, "SF on yield",
                f"{st.blade_material} at {st.T_metal:.0f} K", warn=sf >= 1.2)
        cc = [c for c in stc.campbell(st, rpm[st.spool]) if c["in_steady_range"]]
        if cc:
            B.add(f"S3.{i}", f"{st.name}: resonance crossings", "33.83", WARN, len(cc), 0, "",
                  "; ".join(f"{c['mode']} x {c['excitation']} at {c['fraction_of_max'] * 100:.0f} %" for c in cc[:4]))
    lp = stc.shaft(e.des["o"].get("LPT_power", e.des["o"]["W2"] * 2.6e5), e.N1_rpm_100, 4.5 * e.fan_diameter / 3.12, "Inconel 718", 600.0, 0.8)
    B.add("S4", "LP shaft first bending critical", "rotordynamics", WARN if not lp["subcritical"] else PASS, round(lp["critical_rpm"]),
          round(e.N1_rpm_100), "rpm", "LP shaft runs supercritical: needs squeeze-film dampers and a balance plan" if not lp["subcritical"] else "")
    # combustor at take-off
    geo = cmb.CombustorGeometry().scaled(e.des["geo"]["S"] / 1.864)
    c = cmb.analyse(ot, geo)
    B.data["combustor"] = c
    B.grade("C1", "Combustor flame stability at take-off", "33.89", c["stability_margin"] >= 1.5, c["stability_margin"], 1.5, "")
    B.grade("C2", "Liner wall temperature at take-off", "33.64", c["T_liner_K"] <= get_material(geo.material).T_max, c["T_liner_K"],
            get_material(geo.material).T_max, "K", geo.material)
    # LTO NOx vs ICAO supersonic limit
    Foo = ot["Fn"] / 1e3
    Dp = 0.0
    lto = []
    for name, frac, t in ICAO_LTO:
        try:
            s = e.at_thrust(dict(SLS, noEj=True), frac * ot["Fn"])
            ob = s["o"]
        except Exception:  # noqa: BLE001
            continue
        ei = ei_nox_p3t3(ob["P3"], ob["T3"])
        Dp += ei * ob["Wf"] * t
        lto.append({"mode": name, "thrust_frac": frac, "Wf": ob["Wf"], "EI_NOx": ei, "NOx_g": ei * ob["Wf"] * t})
    B.data["lto"] = lto
    opr = e.des["o"].get("OPR", d.get("OPR", 28.0))
    limn = caep_nox_limit(opr, Foo, supersonic=True)
    B.grade("E1", "LTO NOx Dp/Foo vs ICAO supersonic limit", "ICAO Annex 16 Vol II", Dp / Foo <= limn, Dp / Foo, limn, "g/kN",
            f"OPR {opr:.1f}, Foo {Foo:.0f} kN (P3-T3 correlation, rich-burn combustor)")
    if w is not None:
        ab = abm.analyse(w)
        B.data["afterburner"] = ab
        B.grade("A1", "Afterburner blow-off margin at SLS", "JSSG-2007", ab["blowoff_margin"] >= 1.3, ab["blowoff_margin"], 1.3, "")
        B.grade("A2", "Afterburner thermal choking", "JSSG-2007", not ab["thermal_choke"], "no" if not ab["thermal_choke"] else "CHOKED", "no", "")
        B.add("A3", "Screech / rumble coincidence", "MIL-HDBK-1783B", WARN if ab["acoustic_coincidence"] else PASS,
              ", ".join(ab["acoustic_coincidence"]) or "none", None, "", f"1T {ab['f_screech_1T_Hz']:.0f} Hz, rumble {ab['f_rumble_Hz']:.0f} Hz")
    # noise at the 450 m sideline (take-off, no ejector suppression)
    E = ac.engine_description(e)
    obs = max((ac.observer(E, ot, 450.0, th) for th in (40, 90, 120, 135, 150)), key=lambda x: x["dBA"])
    B.data["noise_sideline"] = obs
    B.add("N1", "Take-off noise at 450 m sideline (one engine, loudest angle)", "ICAO Annex 16 Ch. 14 (reference)", INFO,
          round(obs["dBA"], 1), None, "dBA", f"PNL {obs['PNL']:.1f} PNdB at {obs['theta_deg']}°; the ejector suppression of the design study is not included")
    if not quick:
        try:
            m = mis.fly_mission(e)
            B.data["mission"] = m
            B.add("M1", "Reference mission range (300 pax, 351.5 t)", "mission", INFO, round(m["range_km"]), None, "km",
                  f"trip fuel {m['trip_fuel'] / 1e3:.1f} t, {m['fuel_per_pax_100km']:.2f} kg/pax/100 km, block {m['block_time_h']:.2f} h")
        except Exception as ex:  # noqa: BLE001
            B.add("M1", "Reference mission", "mission", WARN, None, None, "", str(ex)[:150])
    return B
