"""Operating-envelope sweeps: altitude x Mach x day temperature, with installation drag.

Two engines are covered:

* the full-size HX-4 (two-spool mixed-flow turbofan) across its flight corridor,
  from sea-level static to Mach 2.0 at 18 km, on cold, standard and hot days;
* the HX-4D ground demonstrator across the conditions a ground test cell sees
  (field elevation, ambient temperature, humidity, and forward speed if it is
  ever run on a vehicle or in a wind tunnel).

"Air resistance" enters in two places.  Ram drag (the momentum of the air the
engine swallows, W*V0) is already inside every net thrust the cycle returns.
The external drag of the pod (skin friction + supersonic wave drag) and the
intake installation drag (bleed, spill) are estimated here so that *installed*
thrust can be reported next to uninstalled thrust.
"""
from __future__ import annotations

import math

from .atmosphere import FlightCondition, isa, sutherland_mu
from .engine import HX4Engine, SolveError, tsfc
from . import demonstrator as demo
from .inlet import STEX

# HX-4 flight corridor: (altitude m, Mach) pairs that an SST climb/cruise actually visits
HX4_CORRIDOR = [
    (0, 0.0), (0, 0.25), (0, 0.5), (3000, 0.6), (6000, 0.8), (9000, 0.9), (11000, 0.95),
    (11000, 1.2), (12500, 1.5), (14000, 1.8), (15300, 2.0), (16500, 2.0), (18000, 2.0),
]
DAYS = {"cold (ISA-15)": -15.0, "ISA": 0.0, "hot (ISA+15)": 15.0, "very hot (ISA+30)": 30.0}

# reference pod (1.674 m fan) from the design study: length, max area, wetted perimeter
POD_REF = {"fanD": 1.674, "L": 12.6, "Amax": 3.30, "perim": 6.75, "Acap": 2.05}


def skin_friction_cf(Re, M):
    """Turbulent flat-plate skin friction (Schlichting) with the adiabatic-wall compressibility factor."""
    return 0.455 / math.log10(max(Re, 1e5)) ** 2.58 * (1 + 0.144 * M * M) ** -0.65


def pod_geometry(fan_D):
    s = fan_D / POD_REF["fanD"]
    return {"L": POD_REF["L"] * s, "Amax": POD_REF["Amax"] * s * s, "Swet": POD_REF["perim"] * s * POD_REF["L"] * s,
            "Acap": POD_REF["Acap"] * s * s, "scale": s}


def pod_drag(fan_D, fc: FlightCondition, pod=None, form_factor=1.08):
    """External drag of one engine pod (N): skin friction plus aft-body and cowl wave drag above Mach 0.95."""
    P = pod or pod_geometry(fan_D)
    M = fc.mach
    if M <= 0:
        return {"friction": 0.0, "wave": 0.0, "total": 0.0, "CDA": 0.0}
    Re = fc.Re_per_m * P["L"]
    fric = skin_friction_cf(Re, M) * form_factor * P["Swet"] * (1.15 if M < 0.95 else 1.0)
    wave = 0.0
    if M > 0.95:
        Sx = max(P["Amax"] - P["Acap"], 0.05)
        ideal = 4.5 * Sx * Sx / (P["L"] ** 2)
        tm = (M - 0.95) / 0.10 if M < 1.05 else (1 + 0.6 * math.sin((M - 1.05) / 0.2 * math.pi) if M < 1.25 else 1.0)
        wave = ideal * tm + STEX["CDw"] * min(max((M - 0.95) / 0.25, 0.0), 1.0) * P["Acap"]
    CDA = fric + wave
    return {"friction": fc.q * fric, "wave": fc.q * wave, "total": fc.q * CDA, "CDA": CDA}


def inlet_installation_drag(o, fc: FlightCondition, bleed=STEX["bleed"], spill_des=STEX["spillDes"], M_des=2.0):
    """Intake bleed + spillage drag (N), first-order estimate.

    Bleed air is dumped overboard at roughly half the flight speed; spillage below the design
    Mach number costs an additive drag of about q*A_spill*Cd_add.
    """
    if fc.mach < 0.3:
        return 0.0
    W = o["W2"]
    D_bleed = bleed * W * fc.V * 0.5 if fc.mach > 1.0 else 0.0
    spill = spill_des + (0.15 * max(M_des - fc.mach, 0.0) / M_des if fc.mach > 1.0 else 0.0)
    D_spill = spill * W * fc.V * 0.35
    return D_bleed + D_spill


def hx4_envelope(engine: HX4Engine = None, corridor=None, days=None, rating="auto", installed=True):
    """Rated thrust over the flight corridor on several days. Returns a list of row dicts."""
    engine = engine or HX4Engine()
    corridor = corridor or HX4_CORRIDOR
    days = days or DAYS
    rows = []
    for day, dT in days.items():
        for alt, M in corridor:
            fc = FlightCondition(alt=alt, mach=M, dT=dT)
            row = {"day": day, "dT": dT, "alt_m": alt, "mach": M, "T0": fc.T0, "P0": fc.P0, "V": fc.V, "q": fc.q}
            try:
                r = engine.rated(fc.cond(noEj=True), rating)
                o = r["o"]
                row.update(Fn=o["Fn"], Wf=o["Wf"], TSFC=tsfc(o), T4=r["T4"], limit=r["limit"], W2=o["W2"], T3=o["T3"],
                           N1=o["N1"], N2=o["N2"], BPR=o["BPR"], ok=True)
                if installed:
                    pd = pod_drag(engine.fan_diameter, fc)
                    di = inlet_installation_drag(o, fc)
                    row.update(D_pod=pd["total"], D_inlet=di, Fn_installed=o["Fn"] - pd["total"] - di)
                sm = engine.stall_margins(o)
                row["SM_fan"], row["SM_hpc"] = sm["fan"], sm["hpc"]
            except (SolveError, ValueError, ZeroDivisionError, OverflowError) as e:
                row.update(ok=False, error=str(e)[:120])
            rows.append(row)
    return rows


def hx4_afterburner_envelope(engine: HX4Engine, corridor=None, dT=0.0):
    """Dry vs wet thrust over the corridor (engine must be built with ab_fit=True)."""
    corridor = corridor or [(0, 0.0), (0, 0.4), (11000, 0.95), (11000, 1.2), (15300, 2.0)]
    rows = []
    for alt, M in corridor:
        fc = FlightCondition(alt=alt, mach=M, dT=dT)
        try:
            r = engine.rated(fc.cond(noEj=True))
            w = engine.with_afterburner(fc.cond(noEj=True), 1.0, r)["o"]
            rows.append({"alt_m": alt, "mach": M, "Fn_dry": r["o"]["Fn"], "Fn_wet": w["Fn"], "Wf_dry": r["o"]["Wf"],
                         "Wf_wet": w["WfT"], "TSFC_wet": tsfc(w), "T7": w["T7"], "boost": w["Fn"] / r["o"]["Fn"], "ok": True})
        except (SolveError, ValueError, ZeroDivisionError) as e:
            rows.append({"alt_m": alt, "mach": M, "ok": False, "error": str(e)[:120]})
    return rows


# --------------------------------------------------------------------------- ground demonstrator
GROUND_AMBIENTS = [
    ("arctic -30 C", 0, -30.0), ("cold 0 C", 0, 0.0), ("ISA 15 C", 0, 15.0), ("warm 30 C", 0, 30.0),
    ("hot 45 C", 0, 45.0), ("1000 m field, 15 C", 1000, 15.0), ("2000 m field, 25 C", 2000, 25.0),
]


def _demo_cond(alt, T_C, M=0.0, rh=0.0):
    T_isa, _ = isa(alt)
    fc = FlightCondition(alt=alt, mach=M, dT=T_C + 273.15 - T_isa, rh=rh)
    return fc


def demonstrator_envelope(des=None, ambients=None, machs=(0.0,), with_ab=True, rh=0.0):
    """Maximum dry (and wet) rating of the HX-4D across test-cell ambient conditions."""
    des = des or demo.design()
    ambients = ambients or GROUND_AMBIENTS
    rows = []
    for name, alt, T_C in ambients:
        for M in machs:
            fc = _demo_cond(alt, T_C, M, rh)
            cond = fc.cond()
            row = {"ambient": name, "alt_m": alt, "T_C": T_C, "mach": M, "rho": fc.rho}
            try:
                s, lim = demo.max_rating(des, cond)
                o = s["o"]
                # humid air: water vapour lowers the air mass flow at fixed volume and slightly raises cp
                hum = 1.0 - 0.6 * fc.war
                row.update(Fn=o["Fn"] * hum, Wf=o["Wf"], T4=o["T4"], EGT=o["EGT"], N=o["N"], W=o["W"], SM=o["SM"],
                           limit=lim, TSFC=o["Wf"] / max(o["Fn"], 1e-6) * 3600, ok=s["err"] < 1e-6)
                if with_ab:
                    w = demo.offdesign(des, o["T4"], dict(cond, ab=1.0), s["x"])
                    row.update(Fn_ab=w["o"]["Fn"] * hum, Wf_ab=w["o"]["WfT"], SM_ab=w["o"]["SM"])
                if M > 0:
                    D = 0.5 * fc.rho * fc.V ** 2 * 0.35 * math.pi / 4 * (des["geo"]["D_impeller"] * 1.6) ** 2
                    row["D_nacelle"] = D
                    row["Fn_installed"] = row["Fn"] - D
            except (ValueError, ZeroDivisionError, OverflowError) as e:
                row.update(ok=False, error=str(e)[:120])
            rows.append(row)
    return rows


def lapse_summary(rows, key="Fn", ref_name="ISA 15 C"):
    """Thrust lapse (% of the ISA value) for the ground-envelope rows."""
    ref = next((r[key] for r in rows if r.get("ambient") == ref_name and r.get("ok")), None)
    if not ref:
        return []
    return [(r["ambient"], r.get(key, float("nan")) / ref * 100) for r in rows if r.get("ok")]
