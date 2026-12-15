"""Engine noise: sources, propagation, A-weighting, perceived noise, hearing-safety
distances, and the role of materials (casing transmission loss, liners, damping).

Source methods are ported from the HX-4 design study's ``Noise`` module:

* jet mixing noise - SAE ARP876 / NASA ANOPP 8.4 tabulated D, F and xi functions;
* broadband shock-associated noise - ANOPP 8.5 (Harper-Bourne & Fisher);
* fan noise - Heidmann (NASA TM X-71763) with rotor-stator tones and buzz-saw;
* core (combustion) noise - GE method, ANOPP 8.2;
* atmospheric absorption - ISO 9613-1;
* perceived noise level - ICAO Annex 16 noy tables.
"""
from __future__ import annotations

import json
import math
import os
from functools import lru_cache

from .gasdyn import ffun, mach_sup

NB = 24
FN = [50, 63, 80, 100, 125, 160, 200, 250, 315, 400, 500, 630, 800, 1000, 1250, 1600, 2000, 2500, 3150, 4000, 5000, 6300, 8000, 10000]
F = [1000 * 10 ** ((i - 13) / 10) for i in range(NB)]
PREF = 2e-5
RS = 0.3048
AW = [-30.2, -26.2, -22.5, -19.1, -16.1, -13.4, -10.9, -8.6, -6.6, -4.8, -3.2, -1.9, -0.8, 0, 0.6, 1.0, 1.2, 1.3, 1.2, 1.0, 0.5, -0.1, -1.1, -2.5]


@lru_cache(maxsize=1)
def _TB():
    with open(os.path.join(os.path.dirname(__file__), "data", "noise_tables.json")) as f:
        return json.load(f)


def _seg(xs, x):
    n = len(xs)
    if x <= xs[0]:
        return 0, 0.0
    if x >= xs[n - 1]:
        return n - 2, 1.0
    i = 0
    while x > xs[i + 1]:
        i += 1
    return i, (x - xs[i]) / (xs[i + 1] - xs[i])


def interp1(xs, ys, x):
    i, t = _seg(xs, x)
    return ys[i] + (ys[i + 1] - ys[i]) * t


def interp2(rows, cols, v, r, c):
    i, a = _seg(rows, r)
    j, b = _seg(cols, c)
    return (1 - a) * ((1 - b) * v[i][j] + b * v[i][j + 1]) + a * ((1 - b) * v[i + 1][j] + b * v[i + 1][j + 1])


def _jetF(th, Tt, lv, ls):
    JF = _TB()["jetF"]
    nT, nV, nS = len(JF["T"]), len(JF["logV"]), len(JF["logSt"])
    i, ti = _seg(JF["theta"], th)
    j, tj = _seg(JF["T"], Tt)
    k, tk = _seg(JF["logV"], lv)
    l, tl = _seg(JF["logSt"], ls)
    s = 0.0
    v = JF["v"]
    for a in (0, 1):
        for b in (0, 1):
            for c in (0, 1):
                for d in (0, 1):
                    w = (ti if a else 1 - ti) * (tj if b else 1 - tj) * (tk if c else 1 - tk) * (tl if d else 1 - tl)
                    if w:
                        s += w * v[(((i + a) * nT + (j + b)) * nV + (k + c)) * nS + (l + d)]
    return s


def dbsum(arr):
    s = sum(10 ** (v / 10) for v in arr)
    return 10 * math.log10(s) if s > 0 else -99.0


OMEGA_X = [-0.45, -0.4, -0.35, -0.3, -0.25, -0.2, -0.15, -0.1, -0.05, 0, 0.05, 0.1, 0.15, 0.2, 0.25]
OMEGA_Y = [-1, -0.9, -0.76, -0.58, -0.41, -0.22, 0, 0.22, 0.5, 0.77, 1.07, 1.39, 1.74, 1.95, 2]
PDEV_X = [-0.4, -0.35, -0.3, -0.25, -0.2, -0.15, -0.1, -0.05, 0, 0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.4]
PDEV_Y = [-0.13, -0.13, -0.13, -0.13, -0.13, -0.12, -0.1, -0.05, 0, 0.1, 0.21, 0.32, 0.41, 0.43, 0.41, 0.31, 0.14]
MTH_Y = [3, 1.65, 1.1, 0.5, 0.2, 0, 0, 0.1, 0.4, 1, 1.9, 3, 4.7, 7, 8.5, 8.5, 8.5, 8.5, 8.5]
TH19 = [i * 10 for i in range(19)]


def jet_mixing(J, th, amb):
    """Jet mixing noise mean-square pressure (re (rho0 c0^2)^2 at RS) per 1/3-octave band."""
    TB = _TB()
    c0 = amb["c0"]
    Vs = J["V"] / c0
    M0 = amb["M0"]
    lv = min(max(math.log10(Vs), -0.4), 0.4)
    omega = 2 if math.log10(Vs) >= 0.25 else interp1(OMEGA_X, OMEGA_Y, max(math.log10(Vs), -0.45))
    P = 10 ** interp1(PDEV_X, PDEV_Y, lv)
    rho = J["rho"] / amb["rho0"]
    Pi = 6.67e-5 * rho ** omega * Vs ** 8 * P
    D = 10 ** interp2(TB["jetD"]["theta"], TB["jetD"]["logV"], TB["jetD"]["v"], th, lv)
    xi = 1.0
    if Vs > 1.4 and th > 120:
        xi = min(1.0, interp2(TB["jetXi"]["V"], TB["jetXi"]["theta"], TB["jetXi"]["v"], Vs, th))
    Dj = math.sqrt(4 * J["A"] / math.pi)
    Tt = min(max(J["Tt"] / amb["T0"], 0.0), 7.0)
    m = interp1(TH19, MTH_Y, th)
    rel = max((Vs - M0) / Vs, 1e-3) ** m
    pre = Pi * J["A"] / (4 * math.pi * RS * RS) * D / (1 - M0 * math.cos(math.radians(th))) * rel
    out = []
    for f in F:
        St = f * Dj / (xi * max(J["V"] - M0 * c0, 1.0))
        out.append(pre * 10 ** (-_jetF(th, Tt, lv, math.log10(St)) / 10))
    return out


C_X = [-0.7, -0.6, -0.5, -0.4, -0.3, -0.2, -0.1, 0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1, 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7, 1.8, 1.9, 2]
C_Y = [0.703, 0.703, 0.71, 0.714, 0.719, 0.724, 0.729, 0.735, 0.74, 0.74, 0.74, 0.735, 0.714, 0.681, 0.635, 0.579, 0.52, 0.46, 0.4, 0.345, 0.29, 0.235, 0.195, 0.15, 0.1, 0.06, 0.03, 0.015]
H_X = [-0.8 + 0.1 * i for i in range(34)]
H_Y = [-5.73, -5.35, -4.97, -4.59, -4.21, -3.83, -3.45, -3.07, -2.69, -2.31, -1.94, -1.59, -1.33, -1.1, -0.94, -0.88, -0.91, -0.99, -1.09, -1.17, -1.3, -1.42, -1.55, -1.67, -1.81, -1.92, -2.06, -2.18, -2.3, -2.42, -2.54, -2.66, -2.78, -2.9]


def jet_shock(J, th, amb):
    beta = math.sqrt(abs(J["Mj"] ** 2 - J["Md"] ** 2))
    if J["Mj"] <= 1 or beta < 0.05:
        return [0.0] * NB
    M0, Vs, Tt = amb["M0"], J["V"] / amb["c0"], J["Tt"] / amb["T0"]
    ct = math.cos(math.radians(th))
    nsh, b = 8, 0.23077
    eta = (1 if Tt < 1.1 else 2) if beta > 1 else 4
    out = []
    for f in F:
        fs = f / amb["c0"]
        sigma = 7.80 * beta * (1 - M0 * ct) * math.sqrt(J["A"]) * fs
        ls = math.log10(sigma)
        C = interp1(C_X, C_Y, ls)
        W = 0.0
        for k in range(1, nsh):
            s = 0.0
            for m in range(nsh - k):
                q = 1.70 * k / Vs * (1 - 0.06 * (m + (k + 1) / 2)) * (1 + 0.7 * Vs * ct)
                s += math.sin(b * sigma * q / 2) / (sigma * q) * math.cos(sigma * q)
            W += 4 / (nsh * b) * s * C ** (k * k)
        lh = interp1(H_X, H_Y, ls)
        if Tt < 1.1:
            lh -= 0.2
        out.append(1.92e-3 * J["A"] / (4 * math.pi * RS * RS) * (1 + W) / (1 - M0 * ct) ** 4 * beta ** eta * 10 ** lh)
    return out


CORE_D = [-0.85, -0.8, -0.75, -0.7, -0.65, -0.6, -0.53, -0.46, -0.39, -0.16, 0.08, 0.31, 0.5, 0.35, 0.12, -0.19, -0.51, -0.8, -0.9]
CORE_SX = [-1.1 + 0.1 * i for i in range(28)]
CORE_SY = [-3.87, -3.47, -3.12, -2.72, -2.32, -1.99, -1.7, -1.41, -1.17, -0.97, -0.82, -0.72, -0.82, -0.97, -1.17, -1.41, -1.7, -1.99, -2.32, -2.72, -3.12, -3.47, -3.87, -4.32, -4.72, -5.22, -5.7, -6.2]


def core(Cs, th, amb, f_peak=400.0):
    md = Cs["W3"] / (amb["rho0"] * amb["c0"])
    gTT = (Cs["dTdes"] / amb["T0"]) ** -4
    Pi = 8.85e-7 * md * ((Cs["T4"] - Cs["T3"]) / Cs["T3"]) ** 2 * (Cs["P3"] / amb["P0"]) ** 2 * gTT
    ct = math.cos(math.radians(th))
    D = 10 ** interp1(TH19, CORE_D, th)
    fp = f_peak / (1 - amb["M0"] * ct)
    pre = Pi / (4 * math.pi * RS * RS) * D / (1 - amb["M0"] * ct) ** 4
    return [pre * 10 ** interp1(CORE_SX, CORE_SY, math.log10(f / fp)) for f in F]


def fan(Fs, th, amb, comp):
    """Heidmann fan noise (inlet or aft radiated), msap re (rho0 c0^2)^2 at RS."""
    TB = _TB()
    M0 = amb["M0"]
    ct = math.cos(math.radians(th))
    dop = 1 - M0 * ct
    bpf = Fs["N"] * Fs["B"] / 60 / dop
    Mt, Md, RSS = Fs["Mrel"], Fs["Mdes"], Fs["RSS"]
    lg = math.log10
    tsq = 20 * lg(max(Fs["dT"], 1e-3) / 0.5556) + 10 * lg(Fs["W"] / 0.45359) - 40 * lg(dop)
    F2B = -5 * lg(min(RSS, 100) / 300)
    F2T = -10 * lg(min(RSS, 100) / 300)
    out = [0.0] * NB

    def add_band(fr, L):
        i = round(10 * lg(fr / 1000)) + 13
        if 0 <= i < NB:
            out[i] += 10 ** (L / 10)

    mdT = 20 * lg(Md) if Md > 1 else 0.0
    if comp == "inlet":
        F1 = 58.5 + mdT - (20 * lg(Mt / 0.9) if Mt > 0.9 else 0)
        F3B = interp1([0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 180], [-2, -1, 0, 0, 0, -2, -4.5, -7.5, -11, -15, -19.5, -25, -63.5], th)
        bb = tsq + F1 + F2B + F3B
        F1T = 60.5 + mdT
        if Mt > 0.72:
            F1T = min(60.5 + mdT + 50 * lg(Mt / 0.72), 59.5 + 80 * lg(max(Md, 1) / Mt))
        F3T = interp1([0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 180], [-3, -1.5, 0, 0, 0, -1.2, -3.5, -6.8, -10.5, -14.5, -19, -55], th)
        ton = tsq + F1T + F2T + F3T
    else:
        F1 = 60 + mdT - (20 * lg(Mt) if Mt > 1 else 0)
        F3B = interp1([0, 60, 70, 80, 90, 100, 110, 120, 130, 140, 150, 160, 170, 180], [-41.6, -15.8, -11.5, -8, -5, -2.7, -1.2, -0.3, 0, -2, -6, -10, -15, -20], th)
        bb = tsq + F1 + F2B + F3B
        F1T = 63 + mdT - (20 * lg(Mt) if Mt > 1 else 0)
        F3T = interp1([0, 60, 70, 80, 90, 100, 110, 120, 130, 140, 150, 160, 170, 180], [-39, -15, -11, -8, -5, -3, -1, 0, 0, -2, -5.5, -9, -13, -18], th)
        ton = tsq + F1T + F2T + F3T
    for i, f in enumerate(F):
        out[i] += 10 ** ((bb - 3.4929944 * math.log(f / (2.5 * bpf)) ** 2) / 10)
    Mtan = Fs["Mtan"]
    cut = abs(Mtan / (1 - Fs["V"] / Fs["B"])) < 1.05 and Mtan < 1
    for n in range(1, 11):
        add_band(n * bpf, ton - ((8 if cut else 0) if n == 1 else 3 * (n - 1)))
    if comp == "inlet" and Mt >= 1:
        F2C = interp1([0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 180], [-9.5, -8.5, -7, -5, -2, 0, 0, -3.5, -7.5, -9, -13.5], th)
        MT = [0, 1.14, 1.25, 1.61]
        S1 = [0, 785.68, 391.81, 199.2]
        S2 = [0, -49.62, -50.06, -49.89]
        Y1 = [0, 30, 30, 30]
        Y2 = [0, 79.44, 83.57, 81.52]
        SL3 = [0, -30, -50, -30]
        SL4 = [0, 30, 50, 50]
        YI3 = [0, -9.0309, -30.103, -27.0927]
        YI4 = [0, 9.0309, 30.103, 45.1545]
        for K in (1, 2, 3):
            F1C = S1[K] * lg(Mt) + Y1[K] if Mt < MT[K] else S2[K] * lg(Mt) + Y2[K]
            L = tsq + F1C + F2C
            FK = 2 ** K
            for i, f in enumerate(F):
                q = f / bpf
                F3 = SL4[K] * lg(q) + YI4[K] if q <= 1 / FK else SL3[K] * lg(q) + YI3[K]
                out[i] += 10 ** ((L + F3) / 10)
    tbl = TB["liner_inlet_suppression"] if comp == "inlet" else TB["liner_discharge_suppression"]
    extra = 10 ** (-(Fs.get("inletAtt", 0) if comp == "inlet" else Fs.get("aftAtt", 0)) / 10)
    k = PREF * PREF / (amb["rho0"] * amb["c0"] ** 2) ** 2 / (RS * RS)
    return [p * (max(interp2(tbl["f"], tbl["theta"], tbl["v"], F[i], th), 1e-3) if Fs.get("liner") else 1.0) * extra * k
            for i, p in enumerate(out)]


def alpha_iso(f, T=298.15, RH=70.0, pa=101.325):
    """Atmospheric absorption (dB/m), ISO 9613-1."""
    T0, T01, pr = 293.15, 273.16, 101.325
    C = -6.8346 * (T01 / T) ** 1.261 + 4.6151
    h = RH * 10 ** C * (pa / pr)
    frO = (pa / pr) * (24 + 4.04e4 * h * (0.02 + h) / (0.391 + h))
    frN = (pa / pr) * (T / T0) ** -0.5 * (9 + 280 * h * math.exp(-4.170 * ((T / T0) ** (-1 / 3) - 1)))
    return 8.686 * f * f * (1.84e-11 * (pa / pr) ** -1 * (T / T0) ** 0.5 + (T / T0) ** -2.5 * (
        0.01275 * math.exp(-2239.1 / T) / (frO + f * f / frO) + 0.1068 * math.exp(-3352.0 / T) / (frN + f * f / frN)))


def to_spl(ms, r, amb, extra_db=0.0, RH=70.0):
    k = 20 * math.log10(amb["rho0"] * amb["c0"] ** 2 / PREF)
    return [(10 * math.log10(m) + k if m > 0 else -99) - 20 * math.log10(r / RS) - alpha_iso(F[i], amb["T0"], RH, amb["P0"] / 1000) * (r - RS) + extra_db
            for i, m in enumerate(ms)]


# ------------------------------------------------------------ perceived noise
NOY = dict(
    a=[91, 85.9, 87.3, 79, 79.8, 76, 74, 74.9, 94.6] + [1e8] * 13 + [44.3, 50.7],
    b=[64, 60, 56, 53, 51, 48, 46, 44, 42, 40, 40, 40, 40, 40, 38, 34, 32, 30, 29, 29, 30, 31, 34, 37],
    c=[52, 51, 49, 47, 46, 45, 43, 42, 41, 40, 40, 40, 40, 40, 38, 34, 32, 30, 29, 29, 30, 31, 34, 37],
    d=[49, 44, 39, 34, 30, 27, 24, 21, 18, 16, 16, 16, 16, 16, 15, 12, 9, 5, 4, 5, 6, 10, 17, 21],
    e=[55, 51, 46, 42, 39, 36, 33, 30, 27, 25, 25, 25, 25, 25, 23, 21, 18, 15, 14, 14, 15, 17, 23, 29],
    mb=[0.043478, 0.04057, 0.036831, 0.036831, 0.035336, 0.033333, 0.033333, 0.032051, 0.030675] + [0.030103] * 6 + [0.02996] * 7 + [0.042285, 0.042285],
    mc=[0.030103] * 9 + [0] * 13 + [0.02996, 0.02996],
    md=[0.07952, 0.06816, 0.06816, 0.05964] + [0.053013] * 10 + [0.05964, 0.053013, 0.053013, 0.047712, 0.047712, 0.053013, 0.053013, 0.06816, 0.07952, 0.05964],
    me=[0.058098, 0.058098, 0.052288, 0.047534, 0.043573, 0.043573, 0.040221, 0.037349] + [0.034859] * 7 + [0.040221, 0.037349, 0.034859, 0.034859, 0.034859, 0.034859, 0.037349, 0.037349, 0.043573],
)


def _noy(spl, i):
    n = NOY
    if spl >= n["a"][i]:
        return 10 ** (n["mc"][i] * (spl - n["c"][i]))
    if spl >= n["b"][i]:
        return 10 ** (n["mb"][i] * (spl - n["b"][i]))
    if spl >= n["e"][i]:
        return 0.3 * 10 ** (n["me"][i] * (spl - n["e"][i]))
    if spl >= n["d"][i]:
        return 0.1 * 10 ** (n["md"][i] * (spl - n["d"][i]))
    return 0.0


def pnl(spl):
    N = [_noy(s, i) for i, s in enumerate(spl)]
    nmax = max(N)
    tot = nmax + 0.15 * (sum(N) - nmax)
    return 0.0 if tot < 1e-10 else 40 + 10 / math.log10(2) * math.log10(tot)


def dBA(spl):
    return dbsum([v + AW[i] for i, v in enumerate(spl)])


# ------------------------------------------------------------ engine description & sources
def engine_description(engine, inlet_att_db=None, liner=True, fan_B=22, fan_V=46, ejector_IL=None):
    """Noise description of an :class:`~hx4sim.engine.HX4Engine` (fan scaled at constant tip speed)."""
    S = engine.des["geo"]["S"]
    d = engine.d
    if inlet_att_db is None:
        # HX-4 intake: 5 dB lined walls plus near-sonic throat at take-off (sonic attenuation ~14 dB at throat M 0.85)
        aS = min(25.0, 25.0 * max(0.0, (0.85 - 0.5) / 0.45) ** 2.2)
        inlet_att_db = 5.0 + aS
    return {"N1ref": d["N1ref"] / S, "fan": {"B": fan_B, "V": fan_V, "D": 1.674 * S, "Aface": math.pi * (0.837 ** 2 - 0.268 ** 2) * S * S,
                                             "RSS": 150, "Mdes": 1.6, "aftAtt": 8 if liner else 0, "stages": 2, "inletAtt": inlet_att_db,
                                             "liner": liner},
            "ejIL": ejector_IL if ejector_IL is not None else d.get("ejIL", 10), "ejILslope": 4, "dTdes": engine.des["o"]["T4"] - engine.des["o"]["T5"],
            "scale": S, "core_f_peak": 400.0 / max(S / 1.86, 0.02) ** 0.5}


def sources(E, o, th, amb):
    out = {}
    nz = o["nz"]
    Tj = nz["Ts"]
    rhoP = amb["P0"] / (287.05 * Tj)
    Ap = nz["W"] / (rhoP * max(nz["V"], 1.0))
    T_jet = o.get("T7", o["T64"])
    if o.get("ej"):
        ej = o["ej"]
        rho = amb["P0"] / (287.05 * ej["Ts"])
        mixed = jet_mixing({"V": ej["Vnoise"], "Tt": ej["Tt"], "rho": rho, "A": ej["Aex"]}, th, amb)
        prim = jet_mixing({"V": nz["V"], "Tt": T_jet, "rho": rhoP, "A": Ap}, th, amb)
        prim = [v * 10 ** (-(E["ejIL"] + 0.5 * max(0.0, math.log10(F[i] / 400)) * E["ejILslope"]) / 10) for i, v in enumerate(prim)]
        out["jet"] = [a + b for a, b in zip(mixed, prim)]
    else:
        out["jet"] = jet_mixing({"V": nz["V"], "Tt": T_jet, "rho": rhoP, "A": Ap}, th, amb)
    g = 1.33
    Mj = math.sqrt(2 / (g - 1) * (max(nz["NPR"], 1) ** ((g - 1) / g) - 1))
    Md = mach_sup(nz["ARused"], g) if nz["choked"] and nz["ARused"] > 1.0001 else (1.0 if nz["choked"] else Mj)
    out["shock"] = [v * (10 ** (-E["ejIL"] / 10) if o.get("ej") else 1.0) for v in
                    jet_shock({"V": nz["V"], "Tt": T_jet, "A": nz["A9"], "Mj": Mj, "Md": Md}, th, amb)]
    fd = E["fan"]
    Utip = o["N1"] * E["N1ref"] / 60 * math.pi * fd["D"]
    Q = o["W2c"] * math.sqrt(288.15) / (101325 * fd["Aface"])
    lo, hi = 1e-4, 0.999
    for _ in range(40):
        m = 0.5 * (lo + hi)
        if ffun(m, 1.4) > Q:
            hi = m
        else:
            lo = m
    Mx = 0.5 * (lo + hi)
    Ts2 = o["T2"] / (1 + 0.2 * Mx * Mx)
    Mtan = Utip / math.sqrt(1.4 * 287.05 * Ts2)
    Mrel = math.sqrt(Mtan ** 2 + Mx ** 2)
    ns = fd.get("stages", 1)
    dTs = (o["T13"] - o["T2"]) / ns
    Fs = {"N": o["N1"] * E["N1ref"], "B": fd["B"], "V": fd["V"], "dT": dTs, "W": o["W2"], "Mrel": Mrel, "Mtan": Mtan, "Mdes": fd["Mdes"],
          "RSS": fd["RSS"], "liner": fd.get("liner", True), "inletAtt": fd["inletAtt"] if o["M0"] < 0.45 else 0.0, "aftAtt": fd["aftAtt"]}
    out["fan_inlet"] = fan(Fs, th, amb, "inlet")
    aft = [v * ns for v in fan(Fs, th, amb, "aft")]
    if o.get("ej"):
        aft = [v * 10 ** (-(E["ejIL"] + 0.5 * max(0.0, math.log10(F[i] / 400)) * E["ejILslope"]) / 10) for i, v in enumerate(aft)]
    out["fan_aft"] = aft
    out["core"] = [v * 10 ** (-(E["ejIL"] * 0.5 if o.get("ej") else 0) / 10) for v in
                   core({"W3": o["W3"], "T3": o["T3"], "T4": o["T4"], "P3": o["P3"], "dTdes": E["dTdes"]}, th, amb, E.get("core_f_peak", 400.0))]
    if o.get("ab", 0) > 0:
        # afterburner combustion roar: treat as a second combustion source scaled with the AB heat release
        q = o["Wfab"] / max(o["Wf"], 1e-9)
        out["afterburner"] = [v * q * 0.5 for v in out["core"]]
    out["_fan"] = dict(Fs, Utip=Utip, Mx=Mx, BPF_Hz=Fs["N"] * fd["B"] / 60)
    return out


def ambient(T0=288.15, P0=101325.0, M0=0.0):
    R = 287.05
    return {"T0": T0, "P0": P0, "rho0": P0 / (R * T0), "c0": math.sqrt(1.4 * R * T0), "M0": M0}


def observer(E, o, r, theta_deg, amb=None, RH=70.0, ground_db=3.0):
    """Band spectrum, OASPL, dBA and PNL at distance r (m) and polar angle theta (deg from the inlet axis)."""
    amb = amb or ambient(o["T0"], o["P0"], o["M0"])
    src = sources(E, o, theta_deg, amb)
    comps = {k: to_spl(v, r, amb, ground_db, RH) for k, v in src.items() if not k.startswith("_")}
    total = [dbsum([comps[k][i] for k in comps]) for i in range(NB)]
    return {"r_m": r, "theta_deg": theta_deg, "bands_Hz": FN, "spl": total, "components": {k: dbsum(v) for k, v in comps.items()},
            "OASPL": dbsum(total), "dBA": dBA(total), "PNL": pnl(total), "fan": src["_fan"]}


def directivity(E, o, r=50.0, angles=range(10, 171, 10), **kw):
    return [observer(E, o, r, th, **kw) for th in angles]


# ------------------------------------------------------------ hearing safety
def osha_permissible_hours(dba):
    """OSHA 29 CFR 1910.95: 8 h at 90 dBA, halving every 5 dB."""
    return 8.0 / 2 ** ((dba - 90) / 5)


def niosh_permissible_minutes(dba):
    """NIOSH REL: 8 h at 85 dBA, halving every 3 dB."""
    return 480.0 / 2 ** ((dba - 85) / 3)


def safe_distance(E, o, limit_dba=85.0, theta_deg=None, r_max=5000.0):
    """Distance beyond which the A-weighted level falls below ``limit_dba`` at the loudest angle."""
    angles = [theta_deg] if theta_deg is not None else [30, 60, 90, 120, 135, 150]
    worst = 0.0
    for th in angles:
        lo, hi = 0.5, r_max
        if observer(E, o, hi, th)["dBA"] > limit_dba:
            worst = max(worst, r_max)
            continue
        for _ in range(40):
            m = math.sqrt(lo * hi)
            if observer(E, o, m, th)["dBA"] > limit_dba:
                lo = m
            else:
                hi = m
        worst = max(worst, hi)
    return worst


def hearing_protection(dba_at_operator):
    """Protection needed for a test-cell operator: required attenuation to bring exposure to 85 dBA."""
    need = dba_at_operator - 85
    if need <= 0:
        return "none required"
    if need <= 20:
        return f"earplugs or earmuffs (real-world attenuation >= {need:.0f} dB)"
    if need <= 35:
        return f"double protection: foam plugs + muffs (>= {need:.0f} dB)"
    return f"{need:.0f} dB needed: remote control room only, nobody near the engine while running"


# ------------------------------------------------------------ materials and sound
def casing_breakout(o, E, material="Inconel 718", thickness=0.003, r=5.0, amb=None):
    """Combustion/turbine noise radiated through an engine casing wall (noise path that matters
    on a test stand with the engine in an enclosure or a nacelle). Uses mass-law transmission loss
    of the casing material with its coincidence dip."""
    from .materials import get_material
    m = get_material(material)
    amb = amb or ambient(o["T0"], o["P0"], o["M0"])
    c = core({"W3": o["W3"], "T3": o["T3"], "T4": o["T4"], "P3": o["P3"], "dTdes": E["dTdes"]}, 90, amb, E.get("core_f_peak", 400.0))
    # interior level is roughly the in-duct level ~ 20 dB above the far-field-equivalent at the casing radius
    inside = to_spl(c, 0.5, amb, 20.0)
    tl = [m.transmission_loss(thickness, f) for f in F]
    outside = [inside[i] - tl[i] - 20 * math.log10(max(r / 0.5, 1.0)) for i in range(NB)]
    return {"material": m.name, "thickness_mm": thickness * 1e3, "coincidence_Hz": m.coincidence_frequency(thickness),
            "TL_dB": tl, "breakout_dBA_at_r": dBA(outside), "loss_factor": m.loss_factor, "Q_resonant": m.resonant_amplification()}


def quarter_wave_liner(f_target, T=300.0, porosity=0.08, face_sheet_mm=0.8, hole_mm=1.0):
    """Single-degree-of-freedom liner (perforate over honeycomb) tuned to f_target (e.g. blade-passing).
    Returns the cavity depth with the face-sheet mass correction."""
    c = math.sqrt(1.4 * 287.05 * T)
    t_eff = face_sheet_mm * 1e-3 + 0.85 * hole_mm * 1e-3
    # resonance: cot(k d) = k t_eff / sigma  ->  solve for d
    k = 2 * math.pi * f_target / c
    x = k * t_eff / porosity
    d = math.atan(1 / x) / k
    return {"f_target_Hz": f_target, "cavity_depth_mm": d * 1e3, "quarter_wave_mm": c / (4 * f_target) * 1e3, "porosity": porosity,
            "face_sheet_mm": face_sheet_mm, "hole_mm": hole_mm, "bandwidth_octaves": 1.0}


# ------------------------------------------------------------ small engines (HX-4D demonstrator)
def simple_engine_observer(o, r, theta_deg, dT_turbine=None, f_core_peak=800.0, amb=None, RH=70.0, ground_db=3.0):
    """Jet + shock + core (+ afterburner) noise of a turbojet without a fan, e.g. the HX-4D.

    ``o`` is an operating point with a nozzle solution (``nz``), T3, T4, P3, W3 and, when lit, T7/Wfab.
    Compressor (impeller) whine is not modelled; on small turbojets it adds a strong tone at
    blade-passing frequency (often 8-20 kHz) forward of the engine.
    """
    amb = amb or ambient(o["T0"], o["P0"], o["M0"])
    nz = o["nz"]
    rhoP = amb["P0"] / (287.05 * nz["Ts"])
    Ap = nz["W"] / (rhoP * max(nz["V"], 1.0))
    T_jet = o.get("T7", o.get("T64", o["T5"]))
    comps = {"jet": jet_mixing({"V": nz["V"], "Tt": T_jet, "rho": rhoP, "A": Ap}, theta_deg, amb)}
    g = 1.33
    if nz["choked"] and nz["NPR"] > 1.9:
        Mj = math.sqrt(2 / (g - 1) * (nz["NPR"] ** ((g - 1) / g) - 1))
        Md = mach_sup(nz["ARused"], g) if nz["ARused"] > 1.0001 else 1.0
        comps["shock"] = jet_shock({"V": nz["V"], "Tt": T_jet, "A": nz["A9"], "Mj": Mj, "Md": Md}, theta_deg, amb)
    dTd = dT_turbine or (o["T4"] - o["T5"])
    comps["core"] = core({"W3": o["W3"], "T3": o["T3"], "T4": o["T4"], "P3": o["P3"], "dTdes": dTd}, theta_deg, amb, f_core_peak)
    if o.get("ab", 0) > 0 and o.get("Wfab", 0) > 0:
        q = o["Wfab"] / max(o["Wf"], 1e-9)
        comps["afterburner"] = [v * q * 0.5 for v in comps["core"]]
    spl = {k: to_spl(v, r, amb, ground_db, RH) for k, v in comps.items()}
    total = [dbsum([spl[k][i] for k in spl]) for i in range(NB)]
    return {"r_m": r, "theta_deg": theta_deg, "bands_Hz": FN, "spl": total, "components": {k: dbsum(v) for k, v in spl.items()},
            "OASPL": dbsum(total), "dBA": dBA(total), "PNL": pnl(total)}


def simple_safe_distance(o, limit_dba=85.0, angles=(30, 60, 90, 120, 135, 150), r_max=3000.0, **kw):
    worst, worst_th = 0.0, None
    for th in angles:
        lo, hi = 0.3, r_max
        if simple_engine_observer(o, hi, th, **kw)["dBA"] > limit_dba:
            return r_max, th
        for _ in range(40):
            m = math.sqrt(lo * hi)
            if simple_engine_observer(o, m, th, **kw)["dBA"] > limit_dba:
                lo = m
            else:
                hi = m
        if hi > worst:
            worst, worst_th = hi, th
    return worst, worst_th
