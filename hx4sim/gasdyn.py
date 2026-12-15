"""One-dimensional compressible-flow relations: isentropic flow, shocks,
Prandtl-Meyer expansion, stream states, mixer and convergent-divergent nozzle.

Ported from the ``SS`` module of the HX-4 design study and extended."""
from __future__ import annotations

import math

from .thermo import R_AIR as R, gamma, h, phi, T_from_h, T_from_phi


def ffun(M: float, g: float) -> float:
    """Corrected mass flow function  W sqrt(Tt) / (Pt A)."""
    return math.sqrt(g / R) * M * (1 + 0.5 * (g - 1) * M * M) ** (-(g + 1) / (2 * (g - 1)))


def ps_pt(M: float, g: float) -> float:
    return (1 + 0.5 * (g - 1) * M * M) ** (-g / (g - 1))


def ts_tt(M: float, g: float) -> float:
    return 1.0 / (1 + 0.5 * (g - 1) * M * M)


def area_ratio(M: float, g: float) -> float:
    """A / A* for Mach M."""
    return (1 / M) * ((2 / (g + 1)) * (1 + 0.5 * (g - 1) * M * M)) ** ((g + 1) / (2 * (g - 1)))


def mach_sub(Q: float, g: float):
    """Subsonic Mach number for flow function Q. Returns (M, over) where over>1 means choked."""
    Qmax = ffun(1.0, g)
    if Q >= Qmax:
        return 1.0, Q / Qmax
    lo, hi = 1e-5, 1.0
    for _ in range(56):
        m = 0.5 * (lo + hi)
        if ffun(m, g) > Q:
            hi = m
        else:
            lo = m
    return 0.5 * (lo + hi), Q / Qmax


def mach_sup(AR: float, g: float) -> float:
    """Supersonic Mach number for area ratio A/A*."""
    lo, hi = 1.0, 7.0
    for _ in range(56):
        m = 0.5 * (lo + hi)
        if area_ratio(m, g) < AR:
            lo = m
        else:
            hi = m
    return 0.5 * (lo + hi)


def mach_sub_from_ar(AR: float, g: float) -> float:
    lo, hi = 1e-5, 1.0
    for _ in range(56):
        m = 0.5 * (lo + hi)
        if area_ratio(m, g) > AR:
            lo = m
        else:
            hi = m
    return 0.5 * (lo + hi)


def stream_state(W, Tt, Pt, A, far):
    g = gamma(Tt * 0.94, far)
    Q = W * math.sqrt(Tt) / (Pt * A)
    M, over = mach_sub(Q, g)
    Ps = Pt * ps_pt(M, g)
    if over > 1:
        Ps /= over * over  # continuous penalty when the passage would choke
    Ts = Tt * ts_tt(M, g)
    V = M * math.sqrt(g * R * Ts)
    return {"M": M, "Ps": Ps, "Ts": Ts, "V": V, "I": Ps * A + W * V, "g": g, "over": over}


def _impF(M, g):
    return (1 + g * M * M) / (M * math.sqrt(g * (1 + 0.5 * (g - 1) * M * M)))


def mach_from_impulse(F, g):
    if F <= _impF(1.0, g):
        return 1.0
    lo, hi = 1e-4, 1.0
    for _ in range(56):
        m = 0.5 * (lo + hi)
        if _impF(m, g) > F:
            lo = m
        else:
            hi = m
    return 0.5 * (lo + hi)


def mixer(c, b, A6, A16, pi_mix):
    """Constant-area mixer: core stream ``c`` + bypass ``b`` -> mixed-out stream."""
    s6 = stream_state(c["W"], c["Tt"], c["Pt"], A6, c["far"])
    s16 = stream_state(b["W"], b["Tt"], b["Pt"], A16, 0.0)
    W = c["W"] + b["W"]
    Wf = c["W"] * c["far"] / (1 + c["far"])
    far = Wf / (W - Wf)
    hm = (c["W"] * h(c["Tt"], c["far"]) + b["W"] * h(b["Tt"], 0.0)) / W
    Tt = T_from_h(hm, far, 0.5 * (c["Tt"] + b["Tt"]))
    A = A6 + A16
    g = gamma(Tt * 0.94, far)
    I = s6["I"] + s16["I"]
    M = mach_from_impulse(I / (W * math.sqrt(R * Tt)), g)
    Pt = W * math.sqrt(Tt) / (A * ffun(M, g)) * pi_mix
    return {"W": W, "Tt": Tt, "Pt": Pt, "far": far, "M": M, "s6": s6, "s16": s16,
            "res": (s16["Ps"] - s6["Ps"]) / s6["Ps"]}


def cd_nozzle(Pt, Tt, far, P0, A8, ARmax, Cd, Cfg):
    """Variable convergent-divergent nozzle: throat A8, exit area up to ARmax*A8.

    Returns flow, thrust and exit state. ``Fg`` is gross thrust (N)."""
    g = gamma(Tt * 0.85, far)
    crit = 1 / ps_pt(1.0, g)
    NPR = max(Pt / P0, 1.000001)
    choked = NPR >= crit
    if not choked:
        M9 = math.sqrt(2 / (g - 1) * (NPR ** ((g - 1) / g) - 1))
        Ps = P0
        A9 = A8
        W = Cd * A8 * ffun(M9, g) * Pt / math.sqrt(Tt)
    else:
        W = Cd * A8 * ffun(1.0, g) * Pt / math.sqrt(Tt)
        M9i = math.sqrt(2 / (g - 1) * (NPR ** ((g - 1) / g) - 1))
        ARi = area_ratio(M9i, g)
        if ARi <= ARmax:
            A9, M9, Ps = A8 * ARi, M9i, P0
        else:
            A9 = A8 * ARmax
            M9 = mach_sup(ARmax, g)
            Ps = Pt * ps_pt(M9, g)
    Ts = T_from_phi(phi(Tt, far) - R * math.log(Pt / Ps), far, Tt * ts_tt(M9, g))
    V = math.sqrt(max(2 * (h(Tt, far) - h(Ts, far)), 1.0))
    Fg = Cfg * (W * V + (Ps - P0) * A9)
    Tfe = T_from_phi(phi(Tt, far) - R * math.log(NPR), far, Ts)
    Vfe = math.sqrt(max(2 * (h(Tt, far) - h(Tfe, far)), 1.0))
    return {"W": W, "V": V * math.sqrt(Cfg), "Vfe": Vfe, "Ps": Ps, "Ts": Ts, "Fg": Fg, "NPR": NPR, "M": M9,
            "A9": A9, "A8": A8, "choked": choked, "crit": crit, "ARused": A9 / A8, "g": g}


# ---------------------------------------------------------------- shocks
def normal_shock(M: float, g: float = 1.4):
    M2 = math.sqrt((1 + 0.5 * (g - 1) * M * M) / (g * M * M - 0.5 * (g - 1)))
    pt = (((g + 1) * M * M) / ((g - 1) * M * M + 2)) ** (g / (g - 1)) * ((g + 1) / (2 * g * M * M - (g - 1))) ** (1 / (g - 1))
    return {"M2": M2, "pt": pt, "ps": 1 + 2 * g / (g + 1) * (M * M - 1), "Ts_ratio": (2 * g * M * M - (g - 1)) * ((g - 1) * M * M + 2) / ((g + 1) ** 2 * M * M)}


def oblique_shock(M: float, delta: float, g: float = 1.4):
    """Weak oblique shock for a flow deflection ``delta`` (rad). None if detached."""
    if M <= 1.0001:
        return None
    mu = math.asin(1 / M)
    if delta <= 1e-7:
        return {"beta": mu, "M2": M, "pt": 1.0, "ps": 1.0, "delta": 0.0, "dmax": 0.0}

    def f(b):
        return math.atan(2 / math.tan(b) * (M * M * math.sin(b) ** 2 - 1) / (M * M * (g + math.cos(2 * b)) + 2))

    a, c = mu + 1e-7, math.pi / 2 - 1e-7
    for _ in range(70):
        m1, m2 = a + (c - a) * 0.382, a + (c - a) * 0.618
        if f(m1) < f(m2):
            a = m1
        else:
            c = m2
    bmax = 0.5 * (a + c)
    dmax = f(bmax)
    if dmax < delta:
        return None
    lo, hi = mu + 1e-7, bmax
    for _ in range(60):
        m = 0.5 * (lo + hi)
        if f(m) < delta:
            lo = m
        else:
            hi = m
    beta = 0.5 * (lo + hi)
    ns = normal_shock(M * math.sin(beta), g)
    return {"beta": beta, "M2": ns["M2"] / math.sin(beta - delta), "pt": ns["pt"], "ps": ns["ps"], "delta": delta, "dmax": dmax}


def pm_nu(M: float, g: float = 1.4) -> float:
    if M <= 1:
        return 0.0
    k = math.sqrt((g + 1) / (g - 1))
    return k * math.atan(math.sqrt(M * M - 1) / k) - math.atan(math.sqrt(M * M - 1))


def pm_mach(nu: float, g: float = 1.4) -> float:
    if nu <= 0:
        return 1.0
    lo, hi = 1.0, 8.0
    for _ in range(60):
        m = 0.5 * (lo + hi)
        if pm_nu(m, g) < nu:
            lo = m
        else:
            hi = m
    return 0.5 * (lo + hi)
