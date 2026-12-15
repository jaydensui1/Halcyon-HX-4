"""Fuel load and fuel spend.

1. Full-size mission: the reference twin supersonic transport from the design
   study (351.5 t MTOM, 900 m2 wing, two HX-4 pods) is flown through taxi,
   take-off, subsonic climb, transonic acceleration, Mach 2.0 cruise-climb,
   descent and reserves.  Climb and acceleration use the energy method
   (specific excess power), cruise integrates specific range step by step.
   Aircraft drag = skin friction + volume wave drag + lift-dependent drag +
   the two engine pods (see :mod:`hx4sim.envelope`).

2. Ground model: fuel budget per test run and per test day, tank size, pump
   flow and pressure, atomiser sizing, fuel-line size, for the HX-4D.
"""
from __future__ import annotations

import math

from .atmosphere import FlightCondition
from .engine import HX4Engine, SolveError, SLS
from .envelope import pod_drag, inlet_installation_drag, skin_friction_cf
from .fuels import get_fuel
from .combustion import pressure_swirl_smd, flow_number

G = 9.80665
NM = 1852.0

AC = dict(name="HST-2 reference twin SST", n=2, MTOM=351.5e3, MLM=236e3, S=900.0, l=92.0, pax=300, mPax=100.0,
          cargo=3000.0, afFrac=0.232, opItems=4500.0, fuelCap=215e3,
          Swet={"wing": 1576.0, "fus": 1032.0, "tail": 180.0}, ffWing=1.06, ffFus=1.06, ffTail=1.05, misc=0.08)
POL = dict(M=[0.2, 0.6, 0.85, 0.95, 1.0, 1.05, 1.1, 1.2, 1.4, 1.6, 1.8, 2.0, 2.2, 2.4],
           Dw=[0, 0, 0.0001, 0.0004, 0.0025, 0.0045, 0.0055, 0.0056, 0.0045, 0.0033, 0.0023, 0.0016, 0.0013, 0.0011],
           K=[0.1665, 0.1665, 0.170, 0.175, 0.190, 0.200, 0.210, 0.230, 0.260, 0.290, 0.325, 0.360, 0.395, 0.430])
# pod mass at the 1.674 m reference fan (design study)
POD_MASS_REF = {"W2c": 405.1, "bare": 4455.0, "inlet": 1460.0, "kg_per_m2": 18.0}


def _tab(xs, ys, x):
    if x <= xs[0]:
        return ys[0]
    for i in range(len(xs) - 1):
        if x <= xs[i + 1]:
            return ys[i] + (x - xs[i]) / (xs[i + 1] - xs[i]) * (ys[i + 1] - ys[i])
    return ys[-1]


def airframe_cd0(fc: FlightCondition, ac=AC):
    rpm = fc.Re_per_m
    W = ac["Swet"]
    cw, cfu, ct = skin_friction_cf(rpm * 25, fc.mach), skin_friction_cf(rpm * ac["l"], fc.mach), skin_friction_cf(rpm * 8, fc.mach)
    fric = (W["wing"] * cw * ac["ffWing"] + W["fus"] * cfu * ac["ffFus"] + W["tail"] * ct * ac["ffTail"]) * (1 + ac["misc"]) / ac["S"]
    return fric + _tab(POL["M"], POL["Dw"], fc.mach)


def aircraft_drag(mass, fc: FlightCondition, fan_D, ac=AC):
    q = max(fc.q, 1.0)
    CL = mass * G / (q * ac["S"])
    CD0 = airframe_cd0(fc, ac)
    K = _tab(POL["M"], POL["K"], fc.mach)
    D_pods = ac["n"] * pod_drag(fan_D, fc)["total"]
    D = q * ac["S"] * (CD0 + K * CL * CL) + D_pods
    return {"D": D, "CL": CL, "LD": mass * G / D, "D_pods": D_pods, "CD0": CD0}


def pod_mass(engine: HX4Engine):
    r = engine.des["geo"]["W2c_ref"] / POD_MASS_REF["W2c"]
    s = engine.fan_diameter / 1.674
    bare = POD_MASS_REF["bare"] * r ** 1.1 * 1.065
    inlet = POD_MASS_REF["inlet"] * r ** 1.15
    nac = POD_MASS_REF["kg_per_m2"] * 6.75 * s * 12.6 * s
    ab = 0.07 * bare if engine.d.get("ab_fit") else 0.0
    return {"bare": bare, "inlet": inlet, "nacelle": nac, "augmentor": ab, "total": bare + inlet + nac + ab}


def _level_fuel_flow(engine, mass, fc, ac):
    """Per-engine state for steady level flight; returns (Wf_total kg/s, state, drag)."""
    dr = aircraft_drag(mass, fc, engine.fan_diameter, ac)
    cond = fc.cond(noEj=True)
    top = engine.rated(cond, "maxcont" if fc.mach >= 1.1 else "auto")
    need = dr["D"] / ac["n"] + inlet_installation_drag(top["o"], fc)
    if need >= top["o"]["Fn"]:
        return top["o"]["Wf"] * ac["n"], top, dr, False
    s = engine.at_thrust(cond, need, start=(top["s"]["x"], top["T4"]))
    return s["o"]["Wf"] * ac["n"], s, dr, True


def _energy_segment(engine, mass, pts, ac, label, rating="auto"):
    """Climb/accelerate through a list of (alt, M) points with maximum rating (energy method)."""
    t = fuel = dist = 0.0
    log = []
    prev = None
    for alt, M in pts:
        fc = FlightCondition(alt=alt, mach=M)
        r = engine.rated(fc.cond(noEj=True), rating)
        o = r["o"]
        dr = aircraft_drag(mass, fc, engine.fan_diameter, ac)
        T_av = ac["n"] * (o["Fn"] - inlet_installation_drag(o, fc))
        Ps = (T_av - dr["D"]) * fc.V / (mass * G)
        he = alt + fc.V ** 2 / (2 * G)
        if prev is not None:
            Ps_avg = max(0.5 * (Ps + prev["Ps"]), 0.5)
            dt = (he - prev["he"]) / Ps_avg
            wf = 0.5 * (o["Wf"] + prev["Wf"]) * ac["n"]
            t += dt
            fuel += wf * dt
            dist += 0.5 * (fc.V + prev["V"]) * dt
            mass -= wf * dt
        prev = {"Ps": Ps, "he": he, "Wf": o["Wf"], "V": fc.V}
        log.append({"seg": label, "alt_m": alt, "mach": M, "Fn_avail_kN": T_av / 1e3, "D_kN": dr["D"] / 1e3, "Ps_m_s": Ps,
                    "climb_ft_min": Ps / 0.3048 * 60, "LD": dr["LD"], "limit": r["limit"]})
    return {"time_s": t, "fuel_kg": fuel, "dist_m": dist, "mass_end": mass, "log": log}


def fly_mission(engine: HX4Engine = None, payload_kg=None, fuel_kg=None, ac=AC, cruise_alt=(15300.0, 17500.0), M_cruise=2.0,
                n_cruise_steps=8, hold_min=30.0, contingency=0.05, dT=0.0):
    """Fly the reference mission and return range, block fuel and a segment log."""
    engine = engine or HX4Engine()
    pm = pod_mass(engine)
    OEW = ac["afFrac"] * ac["MTOM"] + ac["n"] * pm["total"] + ac["opItems"]
    PL = payload_kg if payload_kg is not None else ac["pax"] * ac["mPax"] + ac["cargo"]
    fuel = fuel_kg if fuel_kg is not None else min(ac["MTOM"] - OEW - PL, ac["fuelCap"])
    TOM = OEW + PL + fuel
    segs = []
    m = TOM
    # taxi-out 12 min at ground idle (about 5 % of take-off fuel flow)
    to = engine.rated(dict(SLS, noEj=False), "takeoff")
    wf_taxi = 0.05 * to["o"]["Wf"] * ac["n"]
    segs.append({"seg": "taxi out 12 min", "fuel_kg": wf_taxi * 720, "time_s": 720, "dist_m": 0})
    # take-off and initial climb to 450 m: 1.5 min at take-off rating
    segs.append({"seg": "take-off 1.5 min", "fuel_kg": to["o"]["Wf"] * ac["n"] * 90, "time_s": 90, "dist_m": 90 * 100})
    m -= sum(s["fuel_kg"] for s in segs)
    climb = _energy_segment(engine, m, [(450, 0.3), (3000, 0.6), (6000, 0.8), (9000, 0.9), (11000, 0.95)], ac, "subsonic climb")
    m = climb["mass_end"]
    accel = _energy_segment(engine, m, [(11000, 0.95), (11000, 1.2), (12500, 1.5), (14000, 1.8), (cruise_alt[0], M_cruise)], ac,
                            "transonic acceleration")
    m = accel["mass_end"]
    segs += [{"seg": "subsonic climb", **{k: climb[k] for k in ("fuel_kg", "time_s", "dist_m")}},
             {"seg": "supersonic climb/accel", **{k: accel[k] for k in ("fuel_kg", "time_s", "dist_m")}}]
    # descent + approach + landing + taxi-in (idle-ish fuel flow for ~25 min, 250 km)
    descent_fuel = 0.06 * to["o"]["Wf"] * ac["n"] * 1500
    # reserves: hold at M 0.6 / 4500 m + contingency on trip fuel
    fc_h = FlightCondition(alt=4500, mach=0.6, dT=dT)
    m_land_est = ac["MLM"] * 0.9
    wf_hold, _, _, _ = _level_fuel_flow(engine, m_land_est, fc_h, ac)
    hold_fuel = wf_hold * hold_min * 60
    used = sum(s["fuel_kg"] for s in segs)
    cruise_fuel = fuel - used - descent_fuel - hold_fuel
    cruise_fuel /= (1 + contingency)
    if cruise_fuel <= 0:
        raise ValueError("not enough fuel to reach cruise")
    # cruise-climb: altitude rises linearly with weight loss between the two cruise altitudes
    dist = t = 0.0
    m0 = m
    dm = cruise_fuel / n_cruise_steps
    clog = []
    for i in range(n_cruise_steps):
        mm = m - 0.5 * dm
        frac = (m0 - mm) / max(cruise_fuel, 1)
        alt = cruise_alt[0] + frac * (cruise_alt[1] - cruise_alt[0])
        fc = FlightCondition(alt=alt, mach=M_cruise, dT=dT)
        wf, st, dr, ok = _level_fuel_flow(engine, mm, fc, ac)
        SR = fc.V / wf
        dt = dm / wf
        dist += SR * dm
        t += dt
        m -= dm
        clog.append({"seg": "cruise", "alt_m": alt, "mass_t": mm / 1e3, "LD": dr["LD"], "Wf_kg_s": wf, "SR_m_per_kg": SR,
                     "thrust_ok": ok, "T4": st.get("T4") or st["o"]["T4"]})
    segs.append({"seg": f"Mach {M_cruise} cruise-climb", "fuel_kg": cruise_fuel, "time_s": t, "dist_m": dist})
    segs.append({"seg": "descent, approach, taxi in", "fuel_kg": descent_fuel, "time_s": 1500, "dist_m": 250e3})
    trip = sum(s["fuel_kg"] for s in segs)
    segs.append({"seg": f"reserve: {contingency * 100:.0f} % contingency", "fuel_kg": contingency * cruise_fuel, "time_s": 0, "dist_m": 0})
    segs.append({"seg": f"reserve: {hold_min:.0f} min hold", "fuel_kg": hold_fuel, "time_s": 0, "dist_m": 0})
    rng = sum(s["dist_m"] for s in segs)
    return {"OEW": OEW, "payload": PL, "fuel": fuel, "TOM": TOM, "pod_mass": pm, "segments": segs, "trip_fuel": trip,
            "range_km": rng / 1e3, "range_nm": rng / NM, "block_time_h": sum(s["time_s"] for s in segs) / 3600,
            "fuel_per_pax_100km": trip / max(ac["pax"], 1) / (rng / 1e5), "climb_log": climb["log"] + accel["log"], "cruise_log": clog}


# --------------------------------------------------------------------------- ground model fuel system
def fuel_system(des, line=None, fuel="Jet-A", n_injectors=6, smd_target_um=60.0, dP_max_bar=20.0, n_ab_holes=8, ab_dP_bar=6.0,
                line_velocity_max=1.5, pump_eta=0.35, T_fuel_C=20.0):
    """Size the HX-4D fuel system from the running line (idle to max) and the afterburner.

    The atomiser is sized so the *maximum* flow uses ``dP_max_bar``; the idle drop then follows
    from dP ~ Wf^2 and decides the idle spray quality (turndown) - a simplex atomiser with
    too much turndown gives poor idle atomisation, which is when a duplex/vaporiser is needed.
    """
    f = get_fuel(fuel)
    o = des["o"]
    Wf_max = o["Wf"] * 1.10                      # 10 % margin for cold day / deterioration
    Wf_idle = (line.Wf[0] if line is not None else 0.3 * o["Wf"])
    dP_max = dP_max_bar * 1e5
    per = Wf_max / n_injectors
    FN = flow_number(per, dP_max, f.density)
    dP_idle = dP_max * (Wf_idle / Wf_max) ** 2
    rho3_max = o["P3"] / (287.05 * o["T3"])
    rho3_idle = rho3_max * 0.45
    smd_max = pressure_swirl_smd(per, dP_max, rho3_max, f, T_fuel_C)
    smd_idle = pressure_swirl_smd(Wf_idle / n_injectors, dP_idle, rho3_idle, f, T_fuel_C)
    turndown = Wf_max / max(Wf_idle, 1e-9)
    Wf_ab = o.get("Wfab", 0.0)
    if Wf_ab == 0.0:
        from . import demonstrator as demo
        Wf_ab = demo.offdesign(des, o["T4"], {"T0": 288.15, "P0": 101325.0, "M0": 0.0, "ab": 1.0}, des["x"])["o"]["Wfab"]
    Wf_ab *= 1.10
    Q_total = (Wf_max + Wf_ab) / f.density        # m3/s
    d_line = math.sqrt(4 * Q_total / (math.pi * line_velocity_max))
    P_pump = o["P3"] + dP_max + 1.5e5            # combustor + atomiser + filter/valves/lines
    P_ab = o["P5"] + ab_dP_bar * 1e5 + 1.0e5
    power = (Wf_max / f.density * (P_pump - 101325) + Wf_ab / f.density * (P_ab - 101325)) / pump_eta
    hole_d = math.sqrt(4 * (Wf_ab / n_ab_holes) / (0.65 * math.sqrt(2 * f.density * ab_dP_bar * 1e5)) / math.pi)
    advice = []
    if turndown > 6:
        advice.append(f"turndown {turndown:.1f}:1 is high for a simplex atomiser (idle dP {dP_idle / 1e5:.2f} bar): use a duplex "
                      "(pilot + main) nozzle, vaporiser sticks, or a gas start + vaporiser system")
    if smd_idle * 1e6 > 2 * smd_target_um:
        advice.append(f"idle SMD {smd_idle * 1e6:.0f} um is coarse: expect poor idle efficiency/smoke and hard relight")
    return {"fuel": f.name, "Wf_max_g_s": Wf_max * 1e3, "Wf_idle_g_s": Wf_idle * 1e3, "Wf_ab_g_s": Wf_ab * 1e3,
            "turndown": turndown, "n_injectors": n_injectors, "flow_number_m2": FN, "flow_number_US": per * 7936.64 / math.sqrt(dP_max / 6894.76),
            "dP_max_bar": dP_max_bar, "dP_idle_bar": dP_idle / 1e5, "SMD_max_um": smd_max * 1e6, "SMD_idle_um": smd_idle * 1e6,
            "pump_pressure_bar": P_pump / 1e5, "ab_supply_bar": P_ab / 1e5, "pump_flow_L_min": Q_total * 60e3,
            "pump_power_W": power, "line_ID_mm": d_line * 1e3, "ab_spraybar_holes": n_ab_holes, "ab_hole_d_mm": hole_d * 1e3,
            "filter_um": 10, "advice": advice}


def test_fuel_budget(seq_result, fuel="Jet-A", runs_per_day=4, reserve_frac=0.5, purge_kg=0.05, start_gas="Propane",
                     start_gas_g_per_start=8.0, oil_frac=0.0):
    """Fuel per test run and per day from a simulated sequence, plus tank size."""
    f = get_fuel(fuel)
    per_run = seq_result.fuel_used_kg + purge_kg
    day = per_run * runs_per_day
    tank_kg = per_run * (1 + reserve_frac) * max(runs_per_day, 1)
    return {"fuel": f.name, "per_run_kg": per_run, "per_run_L": per_run / f.density * 1e3, "per_day_kg": day,
            "per_day_L": day / f.density * 1e3, "tank_L": math.ceil(tank_kg / f.density * 1e3 / 5) * 5,
            "start_gas": start_gas, "start_gas_kg_per_day": start_gas_g_per_start * runs_per_day / 1e3,
            "oil_premix_L_per_day": day / f.density * 1e3 * oil_frac}


def fuel_trade(des, fuels=("Jet-A", "JP-8", "Kerosene (1-K)", "HEFA-SPK (SAF)", "Diesel #2", "Ethanol", "Methanol"),
               blends=({"Kerosene (1-K)": 0.95, "Turbine oil (ester)": 0.05},), cold_C=-30.0):
    """Run the demonstrator on each fuel at the same turbine entry temperature: fuel flow, TSFC,
    stoichiometry, flame temperature and the cold-day / storage properties that matter."""
    from . import demonstrator as demo
    from .chemistry import adiabatic_flame
    from .fuels import blend, viscosity_at
    cands = [get_fuel(n) for n in fuels] + [blend(b) for b in blends]
    o0 = des["o"]
    rows = []
    for f in cands:
        try:
            d = dict(des["d"], LHV=f.LHV)
            dd = dict(des, d=d)
            s = demo.offdesign(dd, o0["T4"], {"T0": 288.15, "P0": 101325.0, "M0": 0.0}, des["x"])
            o = s["o"]
            Tad = adiabatic_flame(f, phi=1.0, T_air=o["T3"], P=o["P3"])["T_ad"]
            nu = viscosity_at(f, cold_C) if not f.gaseous else None
            rows.append({"fuel": f.name, "LHV_MJ_kg": f.LHV / 1e6, "density": f.density, "stoich_AFR": f.afr_stoich,
                         "Wf_g_s": o["Wf"] * 1e3, "Fn_N": o["Fn"], "TSFC_kg_N_h": o["Wf"] / o["Fn"] * 3600,
                         "L_per_min": o["Wf"] / f.density * 60e3, "T_ad_stoich_K": Tad, "flash_C": f.flash_C, "freeze_C": f.freeze_C,
                         "visc_cold_cSt": nu, "smoke_point_mm": f.smoke_point_mm, "CO2_g_per_N_h": f.ei()["CO2"] * o["Wf"] / o["Fn"] * 3600})
        except Exception as ex:  # noqa: BLE001
            rows.append({"fuel": f.name, "error": str(ex)[:100]})
    return rows
