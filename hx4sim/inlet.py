"""Inlet (intake) total-pressure recovery.

* HX-4 streamline-traced external-compression (STEX) intake, ported from the
  design study: a 5 deg leading-edge shock, a 0.6 deg second ramp, 12.2 deg of
  isentropic compression and a terminal normal shock, calibrated to NASA Glenn CFD
  at Mach 2 (recovery about 0.946).
* Generic references: MIL-E-5007D, pitot (normal-shock) intake, and a
  ground-test bellmouth.
"""
from __future__ import annotations

import math
from functools import lru_cache

from .gasdyn import normal_shock, oblique_shock, pm_mach, pm_nu

D2R = math.pi / 180.0

STEX = {"type": "stex", "th1": 5.0, "d2": 0.6, "d3": 12.2, "ptInt": 0.990, "ptDiff": 0.985, "bleed": 0.05,
        "spillDes": 0.034, "CDw": 0.0187}
RAMP2D = {"type": "2d", "th1": 7.0, "d2": 7.0, "d3": 6.0, "ptInt": 0.995, "ptDiff": 0.985, "bleed": 0.05,
          "spillDes": 0.0, "CDw": 0.1095}


def stex_external_recovery(M0: float, inlet=STEX) -> float:
    """Total-pressure ratio across the external shock system at Mach M0 (fixed STEX geometry)."""
    if M0 < 1.30:
        return normal_shock(max(M0, 1.0001))["pt"]
    th1 = inlet["th1"] * D2R
    s1 = oblique_shock(M0, th1)
    if s1 is None:
        return normal_shock(max(M0, 1.0001))["pt"]
    s2 = oblique_shock(s1["M2"], inlet["d2"] * D2R)
    if s2 is None:
        return normal_shock(max(M0, 1.0001))["pt"]
    d3 = inlet["d3"] * D2R
    overturn = pm_nu(s2["M2"]) - d3 < pm_nu(1.10)
    Mlast = s2["M2"] if overturn else pm_mach(pm_nu(s2["M2"]) - d3)
    return s1["pt"] * s2["pt"] * normal_shock(max(Mlast, 1.0001))["pt"]


@lru_cache(maxsize=4)
def _rec_table(kind: str):
    inlet = STEX if kind == "stex" else RAMP2D
    tab = []
    M = 1.0
    while M <= 2.401:
        tab.append((M, stex_external_recovery(M, inlet)))
        M += 0.02
    return tuple(tab)


def pt_ext(M0: float, kind: str = "stex") -> float:
    L = _rec_table(kind)
    if M0 >= L[-1][0]:
        return L[-1][1]
    i = max(0, min(int((M0 - 1.0) / 0.02), len(L) - 2))
    t = (M0 - L[i][0]) / (L[i + 1][0] - L[i][0])
    return L[i][1] + t * (L[i + 1][1] - L[i][1])


def hx4_recovery(M0: float, d: dict) -> float:
    """Inlet recovery used by the HX-4 cycle (same function as the design study)."""
    if d.get("bellmouth") and M0 < 0.05:
        return d.get("pi_bellmouth", 0.995)
    if M0 < 0.05:
        return d["pi_static"]
    if M0 <= 1:
        return d["pi_sub"] - 0.004 * max(0.0, 0.6 - M0) / 0.6
    inlet = STEX if d.get("inlet", "stex") == "stex" else RAMP2D
    kint = d["pi_sub"] - (d["pi_sub"] - inlet["ptInt"] * inlet["ptDiff"]) * min(max((M0 - 1) / 0.3, 0.0), 1.0)
    return pt_ext(M0, inlet["type"]) * kint


def mil_e_5007d(M0: float) -> float:
    """MIL-E-5007D standard supersonic inlet recovery."""
    if M0 <= 1:
        return 1.0
    if M0 <= 5:
        return 1 - 0.075 * (M0 - 1) ** 1.35
    return 800 / (M0 ** 4 + 935)


def pitot_recovery(M0: float, duct: float = 0.98) -> float:
    return duct * (normal_shock(M0)["pt"] if M0 > 1 else 1.0)


def bellmouth_design(W: float, Tt: float = 288.15, Pt: float = 101325.0, M_throat: float = 0.45):
    """Size a ground-test bellmouth: throat diameter for a target throat Mach number,
    elliptical lip with 2:1 axes (ASME/ISO style flow nozzle). Units: m."""
    from .gasdyn import ffun
    A = W * math.sqrt(Tt) / (Pt * ffun(M_throat, 1.4))
    D = math.sqrt(4 * A / math.pi)
    return {"throat_area_m2": A, "throat_diameter_m": D, "lip_major_axis_m": 0.5 * D,
            "lip_minor_axis_m": 0.25 * D, "outer_diameter_m": 2.0 * D, "length_m": 0.75 * D,
            "throat_mach": M_throat, "recovery": 0.995,
            "note": "Use the bellmouth throat static pressure (4 taps, 90 deg apart) with Pt = ambient to measure airflow."}
