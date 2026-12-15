"""Rotor and casing structures: mean-line annulus sizing from the cycle, blade
centrifugal stress (AN^2), disk burst margin, blade natural frequencies and
Campbell-diagram crossings, shaft torque and critical speed, bearing DN,
blade-containment thickness, thermal growth of tip clearances and low-cycle
fatigue life.

The methods are the standard preliminary-design ones (Saravanamuttoo, Gas
Turbine Theory; Mattingly, Aircraft Engine Design; Manson universal slopes).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from .gasdyn import ffun
from .materials import get_material

TAU = 2 * math.pi


@dataclass
class Stage:
    name: str
    spool: str                # 'LP' or 'HP'
    r_tip: float              # m
    r_hub: float              # m
    n_blades: int
    chord: float              # m
    t_c: float                # max thickness / chord
    blade_material: str
    disk_material: str
    T_metal: float            # K
    taper: float = 0.6        # blade area taper factor in AN^2 stress
    disk_k: float = 0.40      # average-tangential-stress factor of the disk (x rho U_rim^2)
    n_vanes_up: int = 0       # upstream vane / strut count (excitation)
    n_vanes_down: int = 0

    @property
    def height(self):
        return self.r_tip - self.r_hub

    @property
    def annulus(self):
        return math.pi * (self.r_tip ** 2 - self.r_hub ** 2)


def annulus_from_flow(W, Tt, Pt, M_axial, hub_tip, g=1.4):
    A = W * math.sqrt(Tt) / (Pt * ffun(M_axial, g))
    r_tip = math.sqrt(A / (math.pi * (1 - hub_tip ** 2)))
    return r_tip, r_tip * hub_tip, A


def meanline_stages(o, engine, blade_mats=None):
    """Mean-line stage geometry of the HX-4 from a (design) cycle point and the engine's
    shaft speeds. Hub-tip ratios and axial Mach numbers are typical values for each module.
    For the fan the reference geometry from the 3-D model is used."""
    S = engine.des["geo"]["S"]
    s_mod = math.sqrt(o["W2"] / engine.des["W2"]) if engine.des["W2"] else 1.0
    bm = blade_mats or {}
    stages = []
    # fan from the 3-D model: tip 0.836, hub 0.266 (ref units), 22 blades, 46 OGVs
    stages.append(Stage("Fan stage 1", "LP", 0.836 * S, 0.266 * S, 22, 0.28 * S, 0.05, bm.get("fan", "Ti-6Al-4V"), "Ti-6Al-4V",
                        o["T2"] + 0.5 * (o["T13"] - o["T2"]), taper=0.55, disk_k=0.35, n_vanes_up=26, n_vanes_down=46))
    stages.append(Stage("Fan stage 2", "LP", 0.832 * S, 0.33 * S, 34, 0.17 * S, 0.06, bm.get("fan", "Ti-6Al-4V"), "Ti-6Al-4V",
                        o["T13"], taper=0.55, disk_k=0.35, n_vanes_up=46, n_vanes_down=40))
    rt, rh, _ = annulus_from_flow(o["W25"], o["T25"], o["P25"], 0.50, 0.55)
    stages.append(Stage("HPC stage 1", "HP", rt, rh, 32, 0.30 * (rt - rh) * 2.0, 0.06, bm.get("hpc_front", "Ti-6Al-4V"), "Ti-6Al-4V",
                        o["T25"] + 15, taper=0.6, disk_k=0.40, n_vanes_up=40, n_vanes_down=52))
    rt3, rh3, _ = annulus_from_flow(o["W3"] * 1.06, o["T3"], o["P3"], 0.30, 0.90)
    stages.append(Stage("HPC stage 8", "HP", rt3, rh3, 70, 0.025 * S, 0.05, bm.get("hpc_rear", "Udimet 720Li"), "Udimet 720Li",
                        o["T3"], taper=0.7, disk_k=0.40, n_vanes_up=80, n_vanes_down=90))
    # HPT: mean blade speed ~470 m/s at 100 % N2 (single-stage HPT loading); annulus from the exit flow at M 0.45
    w2 = engine.N2_rpm_100 * TAU / 60
    r_m = 470.0 / w2
    A4 = (o["W41"] * 1.03) * math.sqrt(o["T44"]) / (o["P44"] * ffun(0.45, 1.3))
    hgt = A4 / (TAU * r_m)
    rt4, rh4 = r_m + hgt / 2, r_m - hgt / 2
    T_hpt = o["T41"] - 0.4 * (o["T41"] - o["T44"]) + 0.08 * (o["T4"] - o["T3"])
    Tm_hpt = T_hpt - 0.52 * (T_hpt - o["Tcool"]) if engine.d["c_r1"] > 0.005 else T_hpt
    stages.append(Stage("HPT rotor", "HP", rt4, rh4, 70, 1.2 * (rt4 - rh4), 0.20, bm.get("hpt", "CMSX-4 (single crystal)"), "Udimet 720Li",
                        Tm_hpt, taper=0.75, disk_k=0.45, n_vanes_up=36, n_vanes_down=10))
    rt5, rh5, _ = annulus_from_flow(o["W45"], o["T5"], o["P5"], 0.45, 0.62, g=1.33)
    stages.append(Stage("LPT stage 2", "LP", rt5, rh5, 90, 0.8 * (rt5 - rh5) * 0.6, 0.12, bm.get("lpt", "Mar-M247"), "Inconel 718",
                        o["T5"] + 0.3 * (o["T45"] - o["T5"]), taper=0.65, disk_k=0.40, n_vanes_up=80, n_vanes_down=12))
    return stages


def blade_root_stress(st: Stage, rpm):
    """Centrifugal root stress of an untwisted, tapered blade: sigma = rho w^2 A / (2 pi) * K_taper."""
    m = get_material(st.blade_material)
    w = rpm * TAU / 60
    return m.density * w * w * st.annulus / TAU * st.taper


def disk_burst(st: Stage, rpm, rpm_max):
    """Average-tangential-stress disk burst speed (Robinson): N_burst = N sqrt(0.85 UTS / sigma_avg)."""
    m = get_material(st.disk_material)
    w = rpm * TAU / 60
    U_rim = w * st.r_hub
    # blade pull adds to the rim load: equivalent extra rim stress ~ blade root stress x (blade area fraction)
    sigma_avg = st.disk_k * m.density * U_rim ** 2 + 0.35 * blade_root_stress(st, rpm) * 0.5
    T_disk = st.T_metal - 0.3 * max(st.T_metal - 500, 0)
    uts = m.uts_at(T_disk)
    n_burst = rpm * math.sqrt(0.85 * uts / sigma_avg)
    return {"sigma_avg_MPa": sigma_avg / 1e6, "UTS_MPa": uts / 1e6, "burst_rpm": n_burst, "burst_margin": n_burst / rpm_max,
            "U_rim_m_s": U_rim, "T_disk_K": T_disk}


def blade_frequencies(st: Stage, rpm):
    """First flap (1F) and first torsion (1T) frequencies (Hz) at speed, with centrifugal stiffening."""
    m = get_material(st.blade_material)
    L = st.height
    t = st.t_c * st.chord
    E = m.E_at(st.T_metal)
    f1f0 = (1.875 ** 2 / TAU) * math.sqrt(E * t * t / (12 * m.density)) / (L * L)
    f1t0 = 1.0 / (4 * L) * math.sqrt(E / (2 * (1 + m.poisson) * m.density)) * (2 * t / st.chord) * 1.1
    n = rpm / 60
    f1f = math.sqrt(f1f0 ** 2 + 1.25 * n ** 2)
    f1t = math.sqrt(f1t0 ** 2 + 0.1 * n ** 2)
    return {"1F_Hz": f1f, "1T_Hz": f1t, "1F_static_Hz": f1f0, "1T_static_Hz": f1t0}


def campbell(st: Stage, rpm_max, orders=(1, 2, 3, 4, 6, 8), op_range=(0.55, 1.05), margin=0.10):
    """Crossings of blade modes with engine orders and vane-passing orders inside the running range.
    Returns crossings where the resonance falls within the operating range (+/- margin)."""
    exc = [(f"{k}E", k) for k in orders]
    if st.n_vanes_up:
        exc.append((f"{st.n_vanes_up} upstream vanes", st.n_vanes_up))
    if st.n_vanes_down:
        exc.append((f"{st.n_vanes_down} downstream vanes", st.n_vanes_down))
    out = []
    for mode in ("1F_Hz", "1T_Hz"):
        for label, k in exc:
            # solve f_mode(N) = k N/60
            lo, hi = 1.0, rpm_max * 2.0
            fl = blade_frequencies(st, lo)[mode] - k * lo / 60
            fh = blade_frequencies(st, hi)[mode] - k * hi / 60
            if fl * fh > 0:
                continue
            for _ in range(50):
                mid = 0.5 * (lo + hi)
                fm = blade_frequencies(st, mid)[mode] - k * mid / 60
                if fl * fm <= 0:
                    hi = mid
                else:
                    lo, fl = mid, fm
            N = 0.5 * (lo + hi)
            frac = N / rpm_max
            if op_range[0] * (1 - margin) <= frac <= op_range[1] * (1 + margin):
                out.append({"mode": mode[:2], "excitation": label, "rpm": N, "fraction_of_max": frac,
                            "in_steady_range": op_range[0] <= frac <= op_range[1]})
    return out


def shaft(power_W, rpm, length, material="Inconel 718", T=600.0, hollow_ratio=0.75, safety=2.0, disk_mass=0.0):
    """Shaft sizing for torque (Tresca, safety factor) and first bending critical speed
    (simply supported, uniform hollow shaft with a central disk mass, Dunkerley)."""
    m = get_material(material)
    Tq = power_W / (rpm * TAU / 60)
    tau_allow = 0.5 * m.yield_at(T) / safety
    k = hollow_ratio
    d_o = (16 * Tq / (math.pi * tau_allow * (1 - k ** 4))) ** (1 / 3)
    d_o = max(d_o, 0.01 * length)
    d_i = k * d_o
    I = math.pi / 64 * (d_o ** 4 - d_i ** 4)
    A = math.pi / 4 * (d_o ** 2 - d_i ** 2)
    E = m.E_at(T)
    w1 = (math.pi / length) ** 2 * math.sqrt(E * I / (m.density * A))
    if disk_mass > 0:
        k_c = 48 * E * I / length ** 3
        w_disk = math.sqrt(k_c / disk_mass)
        w1 = 1 / math.sqrt(1 / w1 ** 2 + 1 / w_disk ** 2)
    n_crit = w1 * 60 / TAU
    return {"torque_Nm": Tq, "d_outer_mm": d_o * 1e3, "d_inner_mm": d_i * 1e3, "critical_rpm": n_crit,
            "critical_margin": n_crit / rpm, "subcritical": n_crit > 1.2 * rpm, "material": m.name}


BEARING_DN_LIMITS = {"grease steel ball": 0.6e6, "oil-mist hybrid ceramic": 1.6e6, "jet-oil M50 / ceramic": 2.4e6}


def bearing_dn(bore_mm, rpm, kind="jet-oil M50 / ceramic"):
    dn = bore_mm * rpm
    lim = BEARING_DN_LIMITS[kind]
    return {"DN": dn, "limit": lim, "utilisation": dn / lim, "ok": dn <= lim, "kind": kind}


def containment_thickness(st: Stage, rpm, case_material="Ti-6Al-4V", safety=1.5):
    """Hardwall containment thickness for a released blade (energy method: the fragment
    must shear a plug out of the case; E_absorb ~ tau_u * perimeter * t^2 / 2)."""
    mb = get_material(st.blade_material)
    mc = get_material(case_material)
    blade_mass = mb.density * st.height * st.chord * st.t_c * st.chord * 0.7
    r_cg = st.r_hub + 0.45 * st.height
    V = rpm * TAU / 60 * r_cg
    KE = 0.5 * blade_mass * V * V
    per = 2 * (st.chord + st.t_c * st.chord)
    tau_u = 0.6 * mc.uts_at(st.T_metal)
    t = math.sqrt(2 * KE * safety / (tau_u * per))
    return {"blade_mass_kg": blade_mass, "release_speed_m_s": V, "KE_kJ": KE / 1e3, "thickness_mm": t * 1e3, "case_material": mc.name}


def tip_clearance(st: Stage, rpm, T_case, cold_clearance):
    """Running clearance from blade/disk stretch (centrifugal + thermal) and case thermal growth."""
    mb = get_material(st.blade_material)
    md = get_material(st.disk_material)
    w = rpm * TAU / 60
    # centrifugal radial growth of a rotating disk rim ~ rho w^2 r^3 (3+nu)/(4E)
    d_cent = md.density * w * w * st.r_hub ** 3 * (3 + md.poisson) / (4 * md.E_at(st.T_metal)) + \
        mb.density * w * w * st.r_tip * st.height ** 2 / (2 * mb.E_at(st.T_metal))
    d_th_rotor = st.r_tip * md.cte * (st.T_metal - 293)
    d_th_case = st.r_tip * 12e-6 * (T_case - 293)
    running = cold_clearance - d_cent - d_th_rotor + d_th_case
    return {"centrifugal_mm": d_cent * 1e3, "rotor_thermal_mm": d_th_rotor * 1e3, "case_thermal_mm": d_th_case * 1e3,
            "running_clearance_mm": running * 1e3, "rub": running < 0}


def lcf_cycles(sigma_max_Pa, material, T=600.0, safety_on_life=3.0, kt=1.5):
    """Low-cycle-fatigue crack-initiation life (start-stop cycles) by Manson's universal slopes
    for a 0 -> max -> 0 stress cycle with a stress concentration kt."""
    m = get_material(material)
    E, su = m.E_at(T), m.uts_at(T)
    eps = kt * sigma_max_Pa / E
    D = math.log(1 / (1 - 0.5))   # ductility (RA ~ 50 %)

    def strain(N):
        return 3.5 * su / E * N ** -0.12 + D ** 0.6 * N ** -0.6

    lo, hi = 1.0, 1e9
    if strain(hi) > eps:
        return float("inf")
    for _ in range(100):
        mid = math.sqrt(lo * hi)
        if strain(mid) > eps:
            lo = mid
        else:
            hi = mid
    return math.sqrt(lo * hi) / safety_on_life


# --------------------------------------------------------------------------- HX-4D demonstrator rotor
def demonstrator_rotor(des, impeller_material="Al 2618-T61", n_turbine_blades=27, turbine_loading=1.8, n_ngv=19,
                       n_diffuser_vanes=17, shaft_length=None):
    """Preliminary geometry and stresses of the HX-4D rotor: centrifugal impeller + single-stage
    axial turbine wheel (one-piece cast blisk) on a common shaft.

    Turbine mean blade speed from the stage loading  psi = dh / U^2.  Impeller peak (bore) stress
    ~0.40 rho U_tip^2, average tangential stress ~0.27 rho U_tip^2 (backswept, bored hub).
    """
    d, geo, o = des["d"], des["geo"], des["o"]
    rpm = geo["N_rpm"]
    rpm_max = rpm * d["Nmax"]
    w = rpm * TAU / 60
    # ---- impeller
    mi = get_material(impeller_material)
    U = geo["U_tip"]
    R_imp = geo["D_impeller"] / 2
    T_imp = o["T3"] - 0.3 * (o["T3"] - o["T2"])
    sig_peak = 0.40 * mi.density * U ** 2
    sig_avg = 0.27 * mi.density * U ** 2
    imp_burst = rpm * math.sqrt(0.85 * mi.uts_at(T_imp) / sig_avg)
    # ---- turbine
    dh_t = o["P_comp"] / d["eta_m"] / o["W4"]
    U_m = math.sqrt(dh_t / turbine_loading)
    r_m = U_m / w
    A = o["W4"] * math.sqrt(o["T5"]) / (o["P5"] * ffun(0.45, 1.33))
    h = A / (TAU * r_m)
    T_blade = o["T4"] - 0.35 * (o["T4"] - o["T5"]) + 0.10 * (o["T4"] - o["T3"])     # relative temperature + hot streak
    st = Stage("Turbine wheel", "HP", r_m + h / 2, r_m - h / 2, n_turbine_blades, 1.0 * h, 0.12, d.get("wheel_material", "Inconel 713C"),
               d.get("wheel_material", "Inconel 713C"), T_blade, taper=0.7, disk_k=0.42, n_vanes_up=n_ngv, n_vanes_down=6)
    st_imp = Stage("Impeller (inducer)", "HP", R_imp * 0.62, R_imp * 0.25, 7, R_imp * 0.5, 0.05, impeller_material, impeller_material,
                   T_imp, taper=0.5, disk_k=0.27, n_vanes_up=0, n_vanes_down=n_diffuser_vanes)
    sig_root = blade_root_stress(st, rpm_max)
    mt = get_material(st.blade_material)
    burst_t = disk_burst(st, rpm, rpm_max)
    # shaft: carries compressor power; bearing span ~ 1.4 x impeller diameter
    L = shaft_length or 1.1 * geo["D_impeller"] + 0.03
    m_turb = mt.density * math.pi * st.r_hub ** 2 * 0.3 * st.r_hub
    m_imp = mi.density * math.pi * R_imp ** 2 * 0.15 * R_imp
    disk_mass = m_turb + m_imp
    # rotor masses sit next to the bearings: ~25 % participates in the first bending mode (mode-shape factor)
    sh = shaft(o["P_comp"], rpm_max, L, "Inconel 718", T=500.0, hollow_ratio=0.0, safety=3.0, disk_mass=0.25 * disk_mass)
    sh["sized_for"] = "torque"
    if sh["critical_margin"] < 1.2:
        # grow the (hollow) shaft until the first bending critical is 20 % above maximum speed
        for k in range(1, 200):
            trial = shaft(o["P_comp"], rpm_max, L, "Inconel 718", T=500.0, hollow_ratio=0.5, safety=3.0, disk_mass=0.25 * disk_mass)
            dmin = sh["d_outer_mm"] * (1 + 0.02 * k) / 1e3
            m = get_material("Inconel 718")
            I = math.pi / 64 * (dmin ** 4 - (0.5 * dmin) ** 4)
            Aa = math.pi / 4 * (dmin ** 2 - (0.5 * dmin) ** 2)
            E = m.E_at(500.0)
            w1 = (math.pi / L) ** 2 * math.sqrt(E * I / (m.density * Aa))
            w_d = math.sqrt(48 * E * I / L ** 3 / (0.25 * disk_mass))
            w1 = 1 / math.sqrt(1 / w1 ** 2 + 1 / w_d ** 2)
            nc = w1 * 60 / TAU
            if nc >= 1.2 * rpm_max:
                sh = dict(trial, d_outer_mm=dmin * 1e3, d_inner_mm=0.5 * dmin * 1e3, critical_rpm=nc, critical_margin=nc / rpm_max,
                          subcritical=True, sized_for="stiffness (first bending critical >= 1.2 x max rpm)")
                break
    return {
        "rpm_100": rpm, "rpm_max": rpm_max,
        "impeller": {"material": mi.name, "D_m": 2 * R_imp, "U_tip_m_s": U, "T_metal_K": T_imp, "sigma_peak_MPa": sig_peak / 1e6,
                     "yield_MPa": mi.yield_at(T_imp) / 1e6, "SF_yield": mi.yield_at(T_imp) / sig_peak, "burst_rpm": imp_burst,
                     "burst_margin": imp_burst / rpm_max, "LCF_cycles": lcf_cycles(sig_peak, mi.name, T_imp, kt=1.3),
                     "stage": st_imp},
        "turbine": {"material": mt.name, "r_mean_m": r_m, "U_mean_m_s": U_m, "blade_height_m": h, "D_tip_m": 2 * st.r_tip,
                    "T_blade_K": T_blade, "sigma_root_MPa": sig_root / 1e6, "yield_MPa": mt.yield_at(T_blade) / 1e6,
                    "SF_yield": mt.yield_at(T_blade) / sig_root, "rupture_h": mt.rupture_life_h(sig_root, T_blade),
                    "burst": burst_t, "LCF_cycles": lcf_cycles(burst_t["sigma_avg_MPa"] * 1e6 * 1.6, mt.name, burst_t["T_disk_K"], kt=1.5),
                    "stage": st},
        "shaft": sh, "shaft_length_m": L, "rotor_mass_kg": disk_mass,
    }
