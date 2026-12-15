"""HX-4 engine cycle: two-spool mixed-flow turbofan with variable-area bypass
injector (VABI), lobed mixer, optional mixed-flow afterburner (augmentor),
variable convergent-divergent nozzle and take-off mixer-ejector.

This is a faithful Python port of the ``SS`` cycle module in the HX-4 design study
(index.html), so design-point and rated-point numbers match the interactive model.
Additions over the original:

* the afterburner is fitted by default (the build target), and its dry pressure
  loss is included when the nozzle throat is sized;
* a ground-test bellmouth option for the inlet;
* geometric scaling of a solved design (see :mod:`hx4sim.scaling`);
* convenience wrappers (:class:`HX4Engine`) with flight conditions, ratings and
  thrust-matching.

Station numbering (SAE AS755): 0 free stream, 2 fan face, 13 fan bypass exit,
21 core booster exit, 25 HPC inlet, 3 HPC exit, 4 combustor exit, 41 HPT rotor
inlet, 44/45 HPT exit / LPT inlet, 5 LPT exit, 16 bypass duct, 6 mixer core
entry, 64 mixed-out, 7 afterburner exit, 8 nozzle throat, 9 nozzle exit.
"""
from __future__ import annotations

import copy
import math

from .gasdyn import cd_nozzle, ffun, mixer, ps_pt
from .inlet import hx4_recovery
from .thermo import (G0, LHV_JETA as LHV, R_AIR as R, T_from_h, compress, expand_work, gamma, h, phi)

# --------------------------------------------------------------------------- baseline
HX4_BASE = dict(
    name="HX-4", inlet="stex",
    # sizing requirements (twin-engine Mach 2 transport): max-continuous thrust at M 2.0 / 15,300 m
    Fcr=233.18e3, alt_des=15300.0, Fto=424.4e3, FPR=3.00, OPR=28.0, T4=1650.0, mixPR=1.00, M6=0.42,
    pi_static=0.965, pi_sub=0.985, M_des=2.0,
    # component technology: 2-stage fan, 8-stage HPC, 1-stage HPT, 2-stage LPT
    eta_f=0.890, eta_fc=0.880, kc=0.93, pi_icd=0.990, eta_c=0.870,
    pi_byd=0.975, pi_cc=0.955, eta_t=0.900, eta_tl=0.915, pi_itd=0.990, pi_tex=0.990, eta_m=0.995,
    piMix=0.985, Cd8=0.985, Cfg_to=0.975, Cfg_cr=0.985,
    c_ngv=0.060, c_r1=0.040, c_lpt=0.012, c_leak=0.006, cca_eff=0.45,
    gF=0.020, wpF=0.86, klF=0.55, gC=0.020, wpC=0.86, klC=0.45, gT=0.006, wpT=0.80, klT=0.20,
    eps_idle=0.012, T3_idle=560.0, tau_cc=45.0,
    # variable-geometry schedule
    mode_to=0.45, kv_to=1.45, k8_to=1.40, kv_sub=0.92, k8_sub=0.98, kv_sup=0.88, k8_sup=1.08,
    AR_to=1.30, AR_sub=1.45, AR_sup=2.30,
    # take-off mixer-ejector
    ej_fit=True, ej_rsh=0.955, ej_tflap=0.02, ej_ram=0.60, ej_eta=0.97, ej_mix=0.88,
    ej_type="2d", ej_Am=3.0, ej_W=2.20, ej_chute=0.10, ejIL=13.0,
    # mixed-flow augmentor
    ab_fit=False, pi_abDry=0.985, ab_loss=0.035, T7max=2000.0, eta_ab=0.90,
    # limits
    T3max=980.0, T3max_cr=950.0, T4max_cr=1750.0, T4max_to=1900.0, N1max=1.06, N2max=1.05, wcMax=1.07,
    phiMax=1.15, phiHold=1.08, SMf=1.22, SMc=1.25,
    N1ref=5750.0, N2ref=13400.0,   # rpm at 100 % for the 1.674 m reference fan
    guess=[395.0, 1.46, 3.0],
    # extras used by this package
    bellmouth=False, pi_bellmouth=0.995,
)
REF_FAN_D = 1.674      # m, reference fan diameter at W2c_ref = 405.1 kg/s
REF_W2C = 405.1
SLS = {"T0": 288.15, "P0": 101325.0, "M0": 0.0}


class SolveError(RuntimeError):
    pass


# --------------------------------------------------------------------------- helpers
def eff_factor(wc, g, wp, kl):
    if wc >= wp:
        q = (wc - wp) / (1 - wp)
        return 1 + g * (1 - q * q)
    return 1 + g - kl * (wp - wc) * (wp - wc)


def stodola(PR):
    PR = max(PR, 1.0001)
    return math.sqrt(max(1 - 1 / (PR * PR), 1e-6))


def eta_cc(T3, d):
    """Combustion efficiency against compressor delivery temperature (falls at idle)."""
    return 1 - min(0.05, d["eps_idle"] * math.exp(-(T3 - d["T3_idle"]) / d["tau_cc"]))


def mode(M0, d):
    if M0 < d["mode_to"]:
        return dict(id="to", label="Take-off / low speed", kv=d["kv_to"], k8=d["k8_to"], AR=d["AR_to"], ejector=True, Cfg=d["Cfg_to"])
    if M0 < 1.1:
        return dict(id="sub", label="Subsonic / transonic", kv=d["kv_sub"], k8=d["k8_sub"], AR=d["AR_sub"], ejector=False, Cfg=d["Cfg_cr"])
    t = min(max((M0 - 1.1) / (d["M_des"] - 1.1), 0.0), 1.4)
    tm = min(t, 1.0)
    return dict(id="sup", label="Supersonic cruise", kv=d["kv_sub"] + (d["kv_sup"] - d["kv_sub"]) * tm,
                k8=d["k8_sub"] + (d["k8_sup"] - d["k8_sub"]) * tm, AR=d["AR_sup"], ejector=False, Cfg=d["Cfg_cr"])


def _softplus(ex, k=0.015):
    if ex > 0:
        return ex + k * math.log1p(math.exp(-ex / k))
    return k * math.log1p(math.exp(ex / k))


# --------------------------------------------------------------------------- one operating point
def run_point(x, T4, cond, d, geo, design):
    """Evaluate the engine for unknowns x = [W2, BPR, fan PR, HPC PR] at combustor exit T4.

    With ``geo`` given, returns matching residuals in ``o['res']`` (HPT and LPT flow
    capacity, mixer static-pressure balance, nozzle continuity)."""
    W2, alpha, pi_f, pi_c = x
    T0, P0, M0 = cond["T0"], cond["P0"], cond["M0"]
    V0 = M0 * math.sqrt(1.4 * R * T0)
    Tt0 = T_from_h(h(T0) + 0.5 * V0 * V0, 0.0, T0)
    Pt0 = P0 * math.exp((phi(Tt0) - phi(T0)) / R)
    eta_r = cond.get("eta_r") or hx4_recovery(M0, d)
    T2, P2 = Tt0, Pt0 * eta_r
    W2c = W2 * math.sqrt(T2 / 288.15) / (P2 / 101325.0)
    md0 = mode(M0, d)
    if cond.get("geometry") == "max-thrust" and md0["id"] == "to":
        md0.update(kv=d["kv_sub"], k8=d["k8_sub"], AR=d["AR_sub"], ejector=False)
    md = dict(md0, kv=1.0, k8=1.0, ejector=False, label="Aero design point (nominal geometry)") if design else dict(md0)
    wc2 = fF = fC = fT = wc25 = 1.0
    if not design:
        wc2 = W2c / geo["W2c_ref"]
        fF = eff_factor(wc2, d["gF"], d["wpF"], d["klF"])
        fT = eff_factor(wc2, d["gT"], d["wpT"], d["klT"])
    W13 = W2 * alpha / (1 + alpha)
    W21 = W2 / (1 + alpha)
    T13, dh_f = compress(T2, pi_f, d["eta_f"] * fF)
    P13 = P2 * pi_f
    pi_fc = 1 + d["kc"] * (pi_f - 1)
    T21, dh_fc = compress(T2, pi_fc, d["eta_fc"] * fF)
    P21 = P2 * pi_fc
    W25, T25, P25 = W21, T21, P21 * d["pi_icd"]
    W25c = W25 * math.sqrt(T25 / 288.15) / (P25 / 101325.0)
    if not design:
        wc25 = W25c / geo["W25c_ref"]
        fC = eff_factor(wc25, d["gC"], d["wpC"], d["klC"])
    T3, dh_c = compress(T25, pi_c, d["eta_c"] * fC)
    P3 = P25 * pi_c
    Tmid, dh_mid = compress(T25, math.sqrt(pi_c), d["eta_c"] * fC)
    bleed = cond.get("bleed", 0.0)
    W_hpcool = W25 * (d["c_ngv"] + d["c_r1"])
    W_lpt = W25 * d["c_lpt"]
    W3 = W25 * (1 - d["c_ngv"] - d["c_r1"] - d["c_lpt"] - d["c_leak"] - bleed)
    HPC_power = (W25 - W_lpt) * dh_c + W_lpt * dh_mid
    Tcool = T3 - d["cca_eff"] * (T3 - T13)
    Qcca = W_hpcool * (h(T3) - h(Tcool))
    e_cc = (0.9999 if design else eta_cc(T3, d) * cond.get("eta_cc_factor", 1.0)) * d.get("eta_cc_scale", 1.0)
    lhv = cond.get("LHV", LHV)
    Wf = 0.022 * W3
    for _ in range(40):
        far = Wf / W3
        hT4 = h(T4, far)
        res = W3 * h(T3) + Wf * lhv * e_cc - (W3 + Wf) * hT4
        dres = lhv * e_cc - hT4 - (W3 + Wf) * (h(T4, far + 1e-5) - hT4) / 1e-5 / W3
        Wf -= res / dres
        if abs(res) < 1e-2:
            break
    far4, W4, P4 = Wf / W3, W3 + Wf, P3 * d["pi_cc"]
    W41 = W4 + W25 * d["c_ngv"]
    far41 = Wf / (W41 - Wf)
    T41 = T_from_h((W4 * h(T4, far4) + W25 * d["c_ngv"] * h(Tcool)) / W41, far41, T4 - 60)
    P41 = P4
    PX = cond.get("PX", 0.0)
    HPT_power = (HPC_power + PX) / d["eta_m"]
    T44r, PR_hpt = expand_work(T41, HPT_power / W41, d["eta_t"] * fT, far41)
    P44 = P41 / PR_hpt
    W44 = W41 + W25 * d["c_r1"]
    far44 = Wf / (W44 - Wf)
    T44 = T_from_h((W41 * h(T44r, far41) + W25 * d["c_r1"] * h(Tcool)) / W44, far44, T44r)
    W45 = W44 + W_lpt + W25 * d["c_leak"]
    far45 = Wf / (W45 - Wf)
    T45 = T_from_h((W44 * h(T44, far44) + W_lpt * h(Tmid) + W25 * d["c_leak"] * h(T3)) / W45, far45, T44)
    P45 = P44 * d["pi_itd"]
    fan_power = W13 * dh_f + W21 * dh_fc
    LPT_power = fan_power / d["eta_m"]
    T5, PR_lpt = expand_work(T45, LPT_power / W45, d["eta_tl"] * fT, far45)
    P5 = P45 / PR_lpt * d["pi_tex"]
    T16 = T_from_h(h(T13) + Qcca / max(W13, 1e-6), 0.0, T13)
    P16 = P13 * d["pi_byd"]
    o = dict(V0=V0, Tt0=Tt0, Pt0=Pt0, T0=T0, P0=P0, M0=M0, eta_r=eta_r, T2=T2, P2=P2, T13=T13, P13=P13, T16=T16, P16=P16,
             T21=T21, P21=P21, T25=T25, P25=P25, T3=T3, P3=P3, T4=T4, P4=P4, T41=T41, P41=P41, T44=T44, P44=P44,
             T45=T45, P45=P45, T5=T5, P5=P5, W2=W2, W13=W13, W21=W21, W25=W25, W3=W3, W4=W4, W41=W41, W45=W45,
             Wf=Wf, far4=far4, far45=far45, pi_f=pi_f, pi_fc=pi_fc, pi_c=pi_c, alpha=alpha, BPR=alpha, OPR=P3 / P2,
             dh_f=dh_f, dh_fc=dh_fc, dh_c=dh_c, HPC_power=HPC_power, HPT_power=HPT_power, LPT_power=LPT_power,
             fan_power=fan_power, PR_hpt=PR_hpt, PR_lpt=PR_lpt, W2c=W2c, W25c=W25c, wc2=wc2, wc25=wc25, eta_cc=e_cc,
             fF=fF, fC=fC, fT=fT, Tcool=Tcool, Qcca=Qcca, Tmid=Tmid, PX=PX, bleed=bleed, Wcool=W_hpcool + W_lpt, mode=md)
    if geo is None:
        return o
    # fan corrected speed from a linear work-coefficient characteristic
    cpsi = 1.2
    dhc = (dh_f / T2) / (geo["dh_f_ref"] / 288.15)
    N1c = (cpsi * wc2 + math.sqrt(cpsi * cpsi * wc2 * wc2 + 4 * (1 + cpsi) * max(dhc, 1e-4))) / (2 * (1 + cpsi))
    o["N1c"] = N1c
    o["phiF"] = wc2 / max(N1c, 1e-3)
    o["N1"] = N1c * math.sqrt(T2 / 288.15) * geo["N1_des"]
    k8 = md["k8"]
    if md["id"] == "to" and not design and cond.get("geometry") != "max-thrust":
        ex = o["phiF"] - d["phiHold"]
        k8 = max(0.70, md["k8"] * (1 - 6 * _softplus(ex)))
        md["k8"] = k8
    A16 = geo["A16"] * md["kv"]
    A8d = geo["A8"] * k8
    mx = mixer({"W": W45, "Tt": T5, "Pt": P5, "far": far45}, {"W": W13, "Tt": T16, "Pt": P16}, geo["A6"], A16, d["piMix"])
    ab_fit = bool(d.get("ab_fit"))
    abx = max(0.0, min(1.0, cond.get("ab", 0.0))) if ab_fit else 0.0
    P7d = mx["Pt"] * (d["pi_abDry"] if ab_fit else 1.0)
    P7, T7, far7, W7, Wfab = P7d, mx["Tt"], mx["far"], mx["W"], 0.0
    if abx > 0:
        T7max = cond.get("T7max", d["T7max"])
        T7t = mx["Tt"] + abx * max(T7max - mx["Tt"], 0.0)
        Wf64 = mx["W"] * mx["far"] / (1 + mx["far"])
        Wair = mx["W"] - Wf64
        wf = 0.01 * mx["W"]
        eta_ab = cond.get("eta_ab", d["eta_ab"])
        for _ in range(30):
            fr = (Wf64 + wf) / Wair
            r = mx["W"] * h(mx["Tt"], mx["far"]) + wf * lhv * eta_ab - (mx["W"] + wf) * h(T7t, fr)
            dr = lhv * eta_ab - h(T7t, fr) - (mx["W"] + wf) * (h(T7t, fr + 1e-5) - h(T7t, fr)) / 1e-5 / Wair
            wf -= r / dr
            if abs(r) < 1e-2:
                break
        Wfab = max(wf, 0.0)
        W7 = mx["W"] + Wfab
        far7 = (Wf64 + Wfab) / Wair
        T7 = T7t
        P7 = P7d * (1 - d["ab_loss"] * abx)
    # the nozzle throat opens with sqrt(T7) so the fan operating line does not move when the augmentor lights
    kab = (W7 / mx["W"]) * math.sqrt(T7 / mx["Tt"]) * (P7d / P7) if abx > 0 else 1.0
    kab *= cond.get("A8_trim", 1.0)
    A8 = A8d * kab
    nz = cd_nozzle(P7, T7, far7, P0, A8, md["AR"], d["Cd8"], md["Cfg"])
    o.update(mx=mx, nz=nz, A16=A16, A8=A8, A8dry=A8d, A6=geo["A6"], T64=mx["Tt"], P64=mx["Pt"], W64=mx["W"], far64=mx["far"],
             ab=abx, abFit=ab_fit, T7=T7, P7=P7, W7=W7, far7=far7, Wfab=Wfab, WfT=Wf + Wfab, Fg=nz["Fg"], Fn=nz["Fg"] - W2 * V0)
    o["res"] = [
        (W41 * math.sqrt(T41) / P41 - geo["C_HPT"] * stodola(PR_hpt) / geo["st_hpt"]) / geo["C_HPT"],
        (W45 * math.sqrt(T45) / P45 - geo["C_LPT"] * stodola(PR_lpt) / geo["st_lpt"]) / geo["C_LPT"],
        mx["res"],
        (W7 - nz["W"]) / mx["W"],
    ]
    o["N2"] = math.sqrt(max(dh_c, 0.0) / geo["dh_c_ref"]) * geo["N2_des"]
    o["N2c"] = o["N2"] / math.sqrt(T25 / geo["T25_ref"])
    o["ej"] = None
    if md["ejector"] and d.get("ej_fit", True) and not cond.get("noEj") and abx == 0:
        ejector(o, d, geo.get("S", 1.0))
    return o


def ejector(o, d, S=1.0):
    """Take-off mixer-ejector: 1-D constant-area mixing duct entraining ambient air."""
    nz = o["nz"]
    P0, Tts = o["P0"], o["Tt0"]
    Pts = P0 + d["ej_ram"] * (o["Pt0"] - P0)
    cpa, ga = 1005.0, 1.4
    rPe = math.sqrt(nz["A9"] / math.pi) + d["ej_tflap"] * S
    two_d = d["ej_type"] == "2d"
    Am = d["ej_Am"] * S * S if two_d else math.pi * (d["ej_rsh"] * S) ** 2
    As = max(Am - (nz["A9"] * (1 + d["ej_chute"]) if two_d else math.pi * rPe * rPe), 0.02)
    Wp = nz["W"]
    Ip = nz["Fg"] + P0 * nz["A9"]
    T7, far7 = o.get("T7") or o["T64"], o.get("far7") or o["far64"]
    hp = h(T7, far7)

    def state(Ps):
        Vs = math.sqrt(max(2 * cpa * Tts * (1 - (Ps / Pts) ** ((ga - 1) / ga)), 0.0))
        Tss = Tts - Vs * Vs / (2 * cpa)
        Ws = Ps / (R * Tss) * Vs * As
        W = Wp + Ws
        ht = (Wp * hp + Ws * h(Tts)) / W
        farm = far7 * Wp / W
        Ve = (Ip + Ps * As + Ws * Vs - P0 * Am) / W
        Tt = T_from_h(ht, farm, T7)
        Te = T_from_h(ht - 0.5 * Ve * Ve, farm, Tt)
        return dict(Vs=Vs, Ws=Ws, W=W, Ve=Ve, Tt=Tt, Te=Te, farm=farm, res=W - P0 / (R * Te) * Ve * Am)

    lo, hi = 0.55 * Pts, Pts * 0.99999
    s = state(hi)
    if s["res"] < 0:
        for _ in range(60):
            m = 0.5 * (lo + hi)
            if state(m)["res"] < 0:
                hi = m
            else:
                lo = m
        s = state(0.5 * (lo + hi))
    Ps = 0.5 * (lo + hi)
    Vp = nz["Fg"] / max(Wp, 1e-9)
    V = s["Ve"] * d["ej_eta"]
    Fg = s["W"] * V
    Fn = Fg - (o["W2"] + s["Ws"]) * o["V0"]
    Me = s["Ve"] / math.sqrt(1.4 * R * s["Te"])
    Vnoise = d["ej_mix"] * V + (1 - d["ej_mix"]) * Vp
    o["ej"] = dict(eps=s["Ws"] / Wp, Wp=Wp, Ws=s["Ws"], W=s["W"], Vp=Vp, Vs=s["Vs"], V=V, Tt=s["Tt"], Ts=s["Te"], Aex=Am, As=As,
                   Ap=nz["A9"], Psec=Ps, Me=Me, Fg=Fg, Fn=Fn, Vnoise=Vnoise, aug=Fg / nz["Fg"], loss=1 - Fn / o["Fn"])
    o["Fn_noEj"] = o["Fn"]
    o["Fn"] = Fn
    o["Fg"] = Fg


# --------------------------------------------------------------------------- design
def build_design(d, W2, T4, pi_f, alpha):
    cond = dict(SLS)
    pi_fc = 1 + d["kc"] * (pi_f - 1)
    pi_c = d["OPR"] / (pi_fc * d["pi_icd"])
    x = [W2, alpha, pi_f, pi_c]
    o = run_point(x, T4, cond, d, None, True)
    g6 = gamma(o["T5"] * 0.94, o["far45"])
    A6 = o["W45"] * math.sqrt(o["T5"]) / (o["P5"] * ffun(d["M6"], g6))
    Ps6 = o["P5"] * ps_pt(d["M6"], g6)
    g16 = gamma(o["T16"] * 0.96, 0.0)
    pr16 = max(o["P16"] / Ps6, 1.0005)
    M16 = math.sqrt(2 / (g16 - 1) * (pr16 ** ((g16 - 1) / g16) - 1))
    A16 = o["W13"] * math.sqrt(o["T16"]) / (o["P16"] * ffun(min(M16, 0.98), g16))
    mx = mixer({"W": o["W45"], "Tt": o["T5"], "Pt": o["P5"], "far": o["far45"]}, {"W": o["W13"], "Tt": o["T16"], "Pt": o["P16"]}, A6, A16, d["piMix"])
    P7 = mx["Pt"] * (d["pi_abDry"] if d.get("ab_fit") else 1.0)
    unit = cd_nozzle(P7, mx["Tt"], mx["far"], 101325.0, 1.0, d["AR_to"], d["Cd8"], d["Cfg_to"])
    A8 = mx["W"] / unit["W"]
    geo = dict(A6=A6, A16=A16, A8=A8, C_HPT=o["W41"] * math.sqrt(o["T41"]) / o["P41"], C_LPT=o["W45"] * math.sqrt(o["T45"]) / o["P45"],
               st_hpt=stodola(o["PR_hpt"]), st_lpt=stodola(o["PR_lpt"]), dh_f_ref=o["dh_f"], dh_c_ref=o["dh_c"],
               W2c_ref=o["W2c"], W25c_ref=o["W25c"], T25_ref=o["T25"], N1_des=1.0, N2_des=1.0, M16=M16)
    geo["S"] = math.sqrt(geo["W2c_ref"] / REF_W2C)
    o = run_point(x, T4, cond, d, geo, True)
    return dict(o=o, geo=geo, cond=cond, x=x, mixPR=o["P16"] / o["P5"])


def design_unit(d, W2):
    """Solve the bypass ratio that balances mixer total pressures (P16/P5 = mixPR)."""
    a = d["guess"][1]

    def f(aa):
        return build_design(d, W2, d["T4"], d["FPR"], aa)["mixPR"] - d["mixPR"]

    r = f(a)
    for _ in range(40):
        if abs(r) <= 1e-11:
            break
        dr = (f(a + 1e-4) - r) / 1e-4
        da = -r / dr
        da = max(min(da, 0.4 * a + 0.05), -0.4 * a)
        a = max(a + da, 0.03)
        r = f(a)
    return build_design(d, W2, d["T4"], d["FPR"], a)


def cruise_cond(d, M=None):
    from .atmosphere import isa
    T0, P0 = isa(d["alt_des"])
    return {"T0": T0, "P0": P0, "M0": d["M_des"] if M is None else M}


def solve_design(d, W2=None):
    """Design the engine. With ``W2`` None the engine is sized so its maximum-continuous
    thrust at the design cruise point equals ``Fcr`` (as in the design study); otherwise
    the sea-level design airflow is fixed at ``W2`` (kg/s)."""
    if W2 is None:
        W0 = 100.0
        u = design_unit(d, W0)
        des0 = dict(W2=W0, BPR=u["x"][1], T4=d["T4"], FPR=d["FPR"], x=u["x"], o=u["o"], geo=u["geo"])
        top = rated_point(cruise_cond(d), d, des0, d["T4max_cr"], des0["x"], SLS, des0["T4"])
        k = d["Fcr"] / top["s"]["o"]["Fn"]
        W2 = W0 * k
        r = build_design(d, W2, d["T4"], d["FPR"], u["x"][1])
    else:
        r = design_unit(d, W2)
        k = 1.0
    return dict(W2=W2, BPR=r["x"][1], T4=d["T4"], FPR=d["FPR"], x=r["x"], o=r["o"], geo=r["geo"], scale=k,
                err=abs(r["mixPR"] - d["mixPR"]))


def stall_margins(o, des, d):
    """Fan / HPC stall-margin proxies: stall line through SMf/SMc x design PR at design corrected flow.
    Returns fractional margins (PR_stall/PR_op - 1) at the operating corrected flow."""
    smF = (1 + (des["o"]["pi_f"] * d["SMf"] - 1) * max(o["wc2"], 0.05) ** 1.7) / o["pi_f"] - 1
    smC = (1 + (des["o"]["pi_c"] * d["SMc"] - 1) * max(o["wc25"], 0.05) ** 1.4) / o["pi_c"] - 1
    return {"fan": smF, "hpc": smC}


# --------------------------------------------------------------------------- off-design Newton
def _solve_linear(J, r):
    n = len(r)
    M = [list(J[i]) + [r[i]] for i in range(n)]
    for c in range(n):
        p = max(range(c, n), key=lambda i: abs(M[i][c]))
        M[c], M[p] = M[p], M[c]
        piv = M[c][c] or 1e-30
        for i in range(c + 1, n):
            f = M[i][c] / piv
            for k in range(c, n + 1):
                M[i][k] -= f * M[c][k]
    s = [0.0] * n
    for i in range(n - 1, -1, -1):
        v = M[i][n]
        for k in range(i + 1, n):
            v -= M[i][k] * s[k]
        s[i] = v / (M[i][i] or 1e-30)
    return s


def _maxabs(a):
    return max(abs(v) for v in a)


def offdesign(T4, cond, d, geo, x0, maxit=60, tol=1e-9):
    x = list(x0)

    def F(v):
        o = run_point(v, T4, cond, d, geo, False)
        return o["res"], o

    r, o = F(x)
    for _ in range(maxit):
        if _maxabs(r) < tol:
            break
        J = [[0.0] * 4 for _ in range(4)]
        for j in range(4):
            xp = list(x)
            dx = 1e-6 * max(abs(x[j]), 1e-3)
            xp[j] += dx
            rp = F(xp)[0]
            for i in range(4):
                J[i][j] = (rp[i] - r[i]) / dx
        step = _solve_linear(J, [-q for q in r])
        lim = [0.10 * x[0], 0.12 * x[1] + 0.02, 0.20 * (x[2] - 1) + 0.01, 0.10 * x[3]]
        sc = max(abs(s) / lim[i] for i, s in enumerate(step))
        if sc > 1:
            step = [s / sc for s in step]
        lam = 1.0
        while True:
            xn = [q + lam * step[i] for i, q in enumerate(x)]
            xn[2] = max(xn[2], 1.02)
            xn[3] = max(xn[3], 1.3)
            xn[1] = max(xn[1], 0.03)
            ok = True
            try:
                rn, on = F(xn)
                if not all(math.isfinite(v) for v in rn):
                    ok = False
            except (ValueError, ZeroDivisionError, OverflowError):
                ok = False
            if ok and (_maxabs(rn) < _maxabs(r) or lam < 1e-3):
                break
            lam *= 0.5
            if lam < 1e-4:
                if not ok:
                    raise SolveError("offdesign failed")
                break
        x, r, o = xn, rn, on
    return {"x": x, "o": o, "err": _maxabs(r)}


def solve_cont(T4from, xfrom, T4to, cond, d, geo, depth=0):
    try:
        s = offdesign(T4to, cond, d, geo, xfrom)
        if s["err"] < 1e-6 and all(math.isfinite(v) for v in s["x"]):
            return s
    except SolveError:
        pass
    if depth > 7:
        raise SolveError("no convergence")
    Tm = 0.5 * (T4from + T4to)
    m = solve_cont(T4from, xfrom, Tm, cond, d, geo, depth + 1)
    return solve_cont(Tm, m["x"], T4to, cond, d, geo, depth + 1)


def solve_path(cond_to, T4to, d, geo, xfrom, cond_from, T4from, n=24):
    """Continuation in flight condition (Mach, altitude) and T4, in n steps."""
    x = list(xfrom)
    s = None
    extra = {k: v for k, v in cond_to.items() if k not in ("T0", "P0", "M0", "bleed", "PX")}
    for k in range(1, n + 1):
        f = k / n
        c = dict(extra, T0=cond_from["T0"] + (cond_to["T0"] - cond_from["T0"]) * f,
                 P0=cond_from["P0"] * (cond_to["P0"] / cond_from["P0"]) ** f,
                 M0=cond_from["M0"] + (cond_to["M0"] - cond_from["M0"]) * f,
                 bleed=cond_to.get("bleed", 0.0) * f, PX=cond_to.get("PX", 0.0) * f)
        s = solve_cont(T4from + (T4to - T4from) * (k - 1) / n, x, T4from + (T4to - T4from) * f, c, d, geo)
        x = s["x"]
    return s


def limits_ok(o, d, T3lim):
    return (o["N1"] <= d["N1max"] + 1e-6 and o["N2"] <= d["N2max"] + 1e-6 and o["T3"] <= T3lim + 1e-6
            and not (d.get("wcMax") and o["wc2"] > d["wcMax"] + 1e-6) and not (o["phiF"] > (d.get("phiMax") or 9) + 1e-6))


def rated_point(cond, d, des, T4cap, x_start=None, cond_start=None, T4start=None, n=24):
    """Highest T4 (up to T4cap) that respects N1/N2, T3 and fan-choke limits."""
    T3lim = d["T3max_cr"] if (T4cap <= d["T4max_cr"] + 1e-6 and d.get("T3max_cr")) else d["T3max"]
    if cond_start is not None:
        s = solve_path(cond, T4cap, d, des["geo"], x_start, cond_start, T4start, n)
    else:
        s = solve_cont(des["T4"], des["x"], T4cap, cond, d, des["geo"])
    if limits_ok(s["o"], d, T3lim):
        return {"s": s, "T4": T4cap, "limit": "T4"}
    lo, hi, best, xb = 1000.0, T4cap, None, s["x"]
    for _ in range(22):
        Tm = 0.5 * (lo + hi)
        try:
            sm = solve_cont(hi, xb, Tm, cond, d, des["geo"])
        except SolveError:
            hi = Tm
            continue
        if limits_ok(sm["o"], d, T3lim):
            lo, best = Tm, sm
        else:
            hi, xb = Tm, sm["x"]
        if hi - lo < 0.5:
            break
    o = (best or s)["o"]
    if o["T3"] >= T3lim - 2:
        lim = "T3"
    elif o["N1"] >= d["N1max"] - 0.002:
        lim = "N1"
    elif o["N2"] >= d["N2max"] - 0.002:
        lim = "N2"
    elif (d.get("wcMax") and o["wc2"] >= d["wcMax"] - 0.003) or o["phiF"] >= (d.get("phiMax") or 9) - 0.003:
        lim = "fan choke"
    else:
        lim = "T4"
    return {"s": best or s, "T4": lo, "limit": lim}


def tsfc(o):
    """Thrust-specific fuel consumption in kg/(N h)."""
    return (o.get("WfT") or o["Wf"]) / o["Fn"] * 3600.0


def tsfc_imperial(o):
    """lb/(lbf h)."""
    return tsfc(o) * G0


def energy(o):
    Q = (o.get("WfT") or o["Wf"]) * LHV
    W = o["ej"]["W"] if o.get("ej") else o["nz"]["W"]
    Vj = o["Fg"] / W
    Win = o["W2"] + (o["ej"]["Ws"] if o.get("ej") else 0.0)
    KE = 0.5 * (W * Vj * Vj - Win * o["V0"] ** 2)
    Pprop = o["Fn"] * o["V0"]
    unburnt = Q * (1 - o["eta_cc"])
    return dict(Q=Q, KE=KE, Pprop=Pprop, unburnt=unburnt, wake=max(KE - Pprop, 0.0), heat=max(Q - KE - unburnt - o.get("PX", 0.0), 0.0),
                eta_th=KE / Q, eta_p=Pprop / KE if o["V0"] > 1 else 0.0, eta_o=Pprop / Q)


# --------------------------------------------------------------------------- scaling of a solved design
def scale_design(des, s, d):
    """Return a copy of a solved design geometrically scaled by linear factor ``s``.
    Flows and areas scale with s**2, shaft speeds with 1/s. Component efficiencies are
    not changed here (see :func:`hx4sim.scaling.small_engine_params`)."""
    k = s * s
    out = copy.deepcopy(des)
    g = out["geo"]
    for key in ("A6", "A16", "A8", "C_HPT", "C_LPT", "W2c_ref", "W25c_ref"):
        g[key] *= k
    g["S"] = math.sqrt(g["W2c_ref"] / REF_W2C)
    out["x"][0] *= k
    out["W2"] *= k
    return out


# --------------------------------------------------------------------------- convenience wrapper
class HX4Engine:
    """A solved HX-4 engine with helpers for ratings and flight conditions.

    Parameters
    ----------
    params : dict, optional
        Overrides on :data:`HX4_BASE` (e.g. ``{'ab_fit': True, 'T7max': 1900}``).
    W2 : float, optional
        Fix the sea-level design airflow (kg/s) instead of sizing for cruise thrust.
    """

    def __init__(self, params=None, W2=None, design=None):
        self.d = dict(HX4_BASE)
        if params:
            self.d.update(params)
        self.des = design if design is not None else solve_design(self.d, W2)
        self._cache = {}

    # geometry --------------------------------------------------------
    @property
    def scale_vs_reference(self):
        return self.des["geo"]["S"]

    @property
    def fan_diameter(self):
        return REF_FAN_D * self.des["geo"]["S"]

    @property
    def N1_rpm_100(self):
        return self.d["N1ref"] / self.des["geo"]["S"]

    @property
    def N2_rpm_100(self):
        return self.d["N2ref"] / self.des["geo"]["S"]

    # solving ----------------------------------------------------------
    def _start(self, cond):
        """Continuation start point nearest to ``cond`` (cached solutions)."""
        best, bd = None, 1e9
        for (M, T0, P0), v in self._cache.items():
            dd = abs(M - cond["M0"]) * 3 + abs(math.log(P0 / cond["P0"])) * 2 + abs(T0 - cond["T0"]) / 60
            if dd < bd:
                best, bd = v, dd
        return best if bd < 0.6 else None

    def rated(self, cond, rating="auto", T4cap=None):
        """Maximum rating at a flight condition. ``rating`` 'takeoff', 'maxcont' or 'auto'."""
        d = self.d
        if T4cap is None:
            if rating == "takeoff" or (rating == "auto" and cond["M0"] < 1.1):
                T4cap = d["T4max_to"]
            else:
                T4cap = d["T4max_cr"]
        is_sls = abs(cond["M0"]) < 1e-6 and abs(cond["T0"] - 288.15) < 1e-6 and abs(cond["P0"] - 101325) < 1e-3
        st = self._start(cond)
        if is_sls and st is None:
            r = rated_point(cond, d, self.des, T4cap)
        elif st is not None:
            c0, x0, T40 = st
            r = rated_point(cond, d, self.des, T4cap, x0, c0, T40, n=8)
        else:
            r = rated_point(cond, d, self.des, T4cap, self.des["x"], SLS, self.des["T4"], n=24)
        o = r["s"]["o"]
        self._cache[(cond["M0"], cond["T0"], cond["P0"])] = (dict(cond), r["s"]["x"], r["T4"])
        r["o"] = o
        return r

    def at_T4(self, cond, T4, start=None):
        """Operating point at a given T4 (power setting)."""
        if start is None:
            r = self.rated(cond)
            start = (r["s"]["x"], r["T4"])
        x0, T40 = start
        return solve_cont(T40, x0, T4, cond, self.d, self.des["geo"])

    def at_thrust(self, cond, Fn, start=None, tol=None):
        """Operating point that gives net thrust ``Fn`` (N), by secant iteration on T4."""
        r = self.rated(cond) if start is None else None
        if start is None:
            xa, Ta = r["s"]["x"], r["T4"]
            sa = r["s"]
        else:
            xa, Ta = start
            sa = solve_cont(Ta, xa, Ta, cond, self.d, self.des["geo"])
        if sa["o"]["Fn"] < Fn:
            return sa  # cannot reach the thrust: return the rated point
        tol = tol or max(25.0, 1e-4 * abs(Fn))
        Tb = Ta - 80
        sb = solve_cont(Ta, sa["x"], Tb, cond, self.d, self.des["geo"])
        for _ in range(20):
            dF = (sb["o"]["Fn"] - sa["o"]["Fn"]) or 1.0
            Tn = Tb + (Fn - sb["o"]["Fn"]) * (Tb - Ta) / dF
            Tn = max(min(Tn, self.d["T4max_to"]), 700.0)
            sn = solve_cont(Tb, sb["x"], Tn, cond, self.d, self.des["geo"])
            Ta, sa, Tb, sb = Tb, sb, Tn, sn
            if abs(sb["o"]["Fn"] - Fn) < tol:
                break
        return sb

    def with_afterburner(self, cond, ab=1.0, base=None, T7max=None):
        """Light the augmentor at fraction ``ab`` (0..1 of the way from T64 to T7max)."""
        if not self.d.get("ab_fit"):
            raise ValueError("afterburner not fitted: create the engine with params={'ab_fit': True}")
        base = base or self.rated(cond)
        c = dict(cond, ab=ab)
        if T7max:
            c["T7max"] = T7max
        return offdesign(base["T4"], c, self.d, self.des["geo"], base["s"]["x"])

    def stall_margins(self, o):
        return stall_margins(o, self.des, self.d)
