"""Time-domain engine sequences: start, idle, acceleration, afterburner light and
cancel, deceleration, cool-down and shutdown, with abort logic (no light-off /
wet start, hot start, hung start, overspeed, surge, afterburner blow-out).

The dynamic model is a lumped single-spool model built on a steady running
line (from :mod:`hx4sim.demonstrator` or the HX-4 cycle):

    J w dw/dt = P_turbine - P_compressor - P_aux + P_starter

where near the running line P_turbine = P_comp,ss(N) * (T4 / T4_ss(N)) and
T4 follows the fuel flow: T4 = T3_ss + (Wf / Wf_ss(N)) (T4_ss - T3_ss). Below
the lowest steady point (sub-idle) compressor power is extrapolated as N^3 and
the required T4 rises as in a real start (the 'hung start' region). The
transient compressor working line rises with sqrt(T4/T4_ss) (choked turbine).

This is the standard preliminary-design transient model; it predicts
light-off-to-idle times, acceleration times, temperature overshoots and surge
margin use well enough to set the start schedule, fuel limits and abort limits
that the real engine controller (ECU) will then be tuned against.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .stability import transient_sm


def _interp(xs, ys, x):
    if x <= xs[0]:
        return ys[0] + (ys[1] - ys[0]) * (x - xs[0]) / (xs[1] - xs[0])
    for i in range(len(xs) - 1):
        if x <= xs[i + 1]:
            return ys[i] + (ys[i + 1] - ys[i]) * (x - xs[i]) / (xs[i + 1] - xs[i])
    return ys[-1] + (ys[-1] - ys[-2]) * (x - xs[-1]) / (xs[-1] - xs[-2])


@dataclass
class RunningLine:
    """Steady running line, ascending in speed N (fraction of 100 %)."""
    N: list
    T3: list
    T4: list
    Wf: list
    Fn: list
    EGT: list
    P_comp: list
    SM: list
    W: list
    rpm_100: float
    Fn_ab: float = 0.0
    Wf_ab: float = 0.0
    T7_ab: float = 0.0
    label: str = ""

    @classmethod
    def from_demonstrator(cls, des, speeds=None):
        from . import demonstrator as dm
        from .engine import tsfc
        speeds = speeds or [1.0 - 0.05 * k for k in range(15)]
        pts = dm.running_line(des, speeds)
        pts = sorted(pts, key=lambda o: o["N"])
        w = dm.offdesign(des, des["d"]["T4_des"], {"T0": 288.15, "P0": 101325.0, "M0": 0.0, "ab": 1.0})["o"]
        return cls(N=[o["N"] for o in pts], T3=[o["T3"] for o in pts], T4=[o["T4"] for o in pts], Wf=[o["Wf"] for o in pts],
                   Fn=[o["Fn"] for o in pts], EGT=[o["EGT"] for o in pts], P_comp=[o["P_comp"] for o in pts], SM=[o["SM"] for o in pts],
                   W=[o["W"] for o in pts], rpm_100=des["geo"]["N_rpm"], Fn_ab=w["Fn"], Wf_ab=w["WfT"], T7_ab=w["T7"],
                   label=des["d"]["name"])

    @classmethod
    def from_hx4(cls, engine, cond=None, T4s=None):
        from .engine import solve_cont, SLS, SolveError
        cond = cond or dict(SLS, noEj=True, geometry="max-thrust")
        r = engine.rated(cond, "takeoff")
        x, T = r["s"]["x"], r["T4"]
        T4s = T4s or [r["T4"] - k * (r["T4"] - 900) / 9 for k in range(10)]
        pts = []
        for T4 in T4s:
            try:
                s = solve_cont(T, x, T4, cond, engine.d, engine.des["geo"])
            except SolveError:
                break
            x, T = s["x"], T4
            o = s["o"]
            sm = engine.stall_margins(o)
            pts.append(dict(N=o["N2"], T3=o["T3"], T4=T4, Wf=o["Wf"], Fn=o["Fn"], EGT=o["T5"], P_comp=o["HPC_power"],
                            SM=min(sm["hpc"], sm["fan"]), W=o["W2"]))
        pts = sorted(pts, key=lambda p: p["N"])
        ab = {}
        if engine.d.get("ab_fit"):
            w = engine.with_afterburner(cond, 1.0, r)["o"]
            ab = dict(Fn_ab=w["Fn"], Wf_ab=w["WfT"], T7_ab=w["T7"])
        return cls(**{k: [p[k] for p in pts] for k in ("N", "T3", "T4", "Wf", "Fn", "EGT", "P_comp", "SM", "W")},
                   rpm_100=engine.N2_rpm_100, label="HX-4 (HP spool)", **ab)

    # steady-state functions of speed, with sub-idle extrapolation
    def ss(self, N):
        N0 = self.N[0]
        if N >= N0:
            return {k: _interp(self.N, getattr(self, k), min(N, self.N[-1] * 1.08)) for k in ("T3", "T4", "Wf", "Fn", "EGT", "P_comp", "SM", "W")}
        r = max(N, 1e-3) / N0
        T3 = 288.15 + (self.T3[0] - 288.15) * r * r
        # required T4 rises below the lowest steady point (sub-idle): component efficiencies collapse
        slope = (self.T4[1] - self.T4[0]) / (self.N[1] - self.N[0])
        T4 = self.T4[0] + max(-slope, 300.0) * (N0 - N) * (1 + 2.5 * (N0 - N))
        P = self.P_comp[0] * r ** 3
        W = self.W[0] * r
        Wf = self.Wf[0] * r * (T4 - T3) / max(self.T4[0] - self.T3[0], 1.0)
        return {"T3": T3, "T4": T4, "Wf": Wf, "Fn": self.Fn[0] * r * r, "EGT": T3 + 0.82 * (T4 - T3), "P_comp": P,
                "SM": self.SM[0] * (0.6 + 0.4 * r), "W": W}


@dataclass
class Limits:
    N_max: float = 1.03
    T4_max: float = 1230.0
    EGT_max: float = 1000.0
    EGT_start_max: float = 1100.0
    SM_min: float = 0.05
    lightoff_time_s: float = 4.0
    hung_start_s: float = 30.0
    lean_ratio_min: float = 0.55        # min Wf / Wf_ss during decel (lean blow-out protection)
    accel_ratio_max: float = 1.35       # max Wf / Wf_ss during accel (surge / overtemperature protection)
    t95_max_s: float = 5.0              # 14 CFR 33.73: idle to 95 % take-off thrust within 5 s


@dataclass
class Hardware:
    J: float = 4e-4                 # spool polar inertia, kg m2
    starter_stall_torque: float = 0.25   # N m
    starter_free_rpm: float = 30000.0
    ignition_N: float = 0.10        # light the igniter at this speed fraction
    starter_cutout_N: float = 0.25
    idle_N: float = 0.40
    flight_idle_N: float = 0.60       # "approach/flight idle" from which the 33.73 accel test starts
    P_aux: float = 300.0
    fuel_pump_max_kg_s: float = 0.05
    ab_pump_max_kg_s: float = 0.05
    A8_slew_s: float = 0.4          # nozzle actuator time constant
    start_fuel: str = "Propane"

    @classmethod
    def sized_for(cls, line: "RunningLine", J: float, **kw):
        """Starter sized to give 1.6x the compressor drag power at cut-out speed (with a
        linear torque-speed motor whose free speed is 1.5x the cut-out speed)."""
        hw = cls(J=J, **kw)
        n_cut = hw.starter_cutout_N
        w_cut = n_cut * line.rpm_100 * 2 * math.pi / 60
        P_need = 1.6 * (line.ss(n_cut)["P_comp"] + hw.P_aux * n_cut ** 2)
        tq_cut = P_need / w_cut
        hw.starter_free_rpm = 1.5 * n_cut * line.rpm_100
        hw.starter_stall_torque = tq_cut / (1 - 1 / 1.5)
        hw.fuel_pump_max_kg_s = 1.25 * line.Wf[-1]
        hw.ab_pump_max_kg_s = 1.25 * max(line.Wf_ab - line.Wf[-1], 0.0)
        return hw


def spool_inertia_demonstrator(des):
    """Polar inertia (kg m2) of the demonstrator rotor: aluminium impeller + cast nickel turbine wheel + shaft."""
    D = des["geo"]["D_impeller"]
    m_imp = 2800 * math.pi / 4 * D ** 2 * 0.35 * D * 0.35
    m_tur = 7900 * math.pi / 4 * (0.85 * D) ** 2 * 0.25 * D * 0.30
    return 0.40 * m_imp * (D / 2) ** 2 + 0.45 * m_tur * (0.85 * D / 2) ** 2 + 0.002 * D ** 2


@dataclass
class SequenceResult:
    t: list = field(default_factory=list)
    N: list = field(default_factory=list)
    T4: list = field(default_factory=list)
    EGT: list = field(default_factory=list)
    Fn: list = field(default_factory=list)
    Wf: list = field(default_factory=list)
    SM: list = field(default_factory=list)
    phase: list = field(default_factory=list)
    events: list = field(default_factory=list)
    checks: list = field(default_factory=list)
    fuel_used_kg: float = 0.0
    aborted: str | None = None

    def log(self, t, msg):
        self.events.append((round(t, 2), msg))

    def check(self, name, ok, value, limit, note=""):
        self.checks.append({"check": name, "pass": bool(ok), "value": value, "limit": limit, "note": note})


def simulate(line: RunningLine, hw: Hardware = None, lim: Limits = None, dt=0.02, schedule=None, faults=()):
    """Run the full test sequence. ``faults`` may include 'no_lightoff', 'hot_start', 'ab_blowout',
    'a8_stuck' to exercise abort logic."""
    hw = hw or Hardware()
    lim = lim or Limits()
    R = SequenceResult()
    w100 = line.rpm_100 * 2 * math.pi / 60
    N, t = 0.0, 0.0
    lit, ab_on, A8_ratio = False, False, 1.0
    ab_inhibit = False
    schedule = schedule or [("start", 0.0), ("idle", 20.0), ("flight_idle", 40.0), ("accel", 50.0), ("max", 58.0), ("ab", 70.0), ("ab_cancel", 85.0),
                            ("decel", 92.0), ("cooldown", 100.0), ("shutdown", 220.0), ("end", 260.0)]
    phase_at = lambda tt: [p for p, ts in schedule if ts <= tt][-1]
    t_light_cmd = None
    t_accel_start = None
    t95_done = False
    peak_EGT_start = 0.0
    min_SM = 9.0
    Wf_cmd = 0.0
    T4_ab = 0.0
    R.log(0.0, "pre-start checks: fuel pressure, oil/bearing lubrication, battery, igniter, area clear, fire watch")
    idle_ss = line.ss(hw.idle_N)
    max_ss = line.ss(1.0)
    while t < schedule[-1][1]:
        ph = phase_at(t)
        ss = line.ss(max(N, 1e-3))
        w = max(N * w100, 0.01 * w100)
        # ---------- starter
        P_st = 0.0
        if ph == "start" and N < hw.starter_cutout_N:
            rpm = N * line.rpm_100
            torque = hw.starter_stall_torque * max(0.0, 1 - rpm / hw.starter_free_rpm)
            P_st = torque * w
        if ph == "start" and N >= hw.starter_cutout_N and not any("starter cut-out" in e[1] for e in R.events):
            R.log(t, f"starter cut-out at {N * 100:.0f} % N")
        # ---------- fuel command: speed governor with acceleration, deceleration and start-temperature limiters
        if ph == "start" and N >= hw.ignition_N and not lit:
            if t_light_cmd is None:
                t_light_cmd = t
                R.log(t, f"igniter on, {hw.start_fuel} start gas / fuel valve open at {N * 100:.0f} % N")
            if "no_lightoff" not in faults and t - t_light_cmd > 0.8:
                lit = True
                R.log(t, "light-off detected (EGT rise > 50 K)")
            elif t - t_light_cmd > lim.lightoff_time_s:
                R.aborted = "no light-off: fuel off, purge with starter motoring (wet-start drain) for 10 s"
                R.log(t, "ABORT - " + R.aborted)
                break
        if ph in ("accel", "max", "ab", "ab_cancel"):
            N_target = 1.0
            if t_accel_start is None:
                t_accel_start = t
                R.log(t, "throttle to maximum (acceleration limiter Wf/Wf_ss <= %.2f)" % lim.accel_ratio_max)
        elif ph == "flight_idle":
            N_target = hw.flight_idle_N
        else:
            N_target = hw.idle_N
        if ph == "shutdown":
            if Wf_cmd > 0:
                R.log(t, "fuel shut-off; rundown")
            Wf_cmd = 0.0
        else:
            gov = line.ss(N_target)["Wf"] * (1 + 6.0 * (N_target - N) / N_target)
            hi_lim = lim.accel_ratio_max * ss["Wf"]
            if ph == "start":
                T4_target = ss["T4"] + min(150.0, (lim.EGT_start_max - 20 - ss["EGT"]) / 0.82)
                if "hot_start" in faults:
                    T4_target = ss["T4"] + 420
                hi_lim = ss["Wf"] * (T4_target - ss["T3"]) / max(ss["T4"] - ss["T3"], 1.0)
                if "hot_start" in faults:
                    gov = hi_lim
            else:
                # EGT limiter: never schedule more fuel than gives EGT_max + 25 K transient allowance
                T4_cap = ss["T4"] + (lim.EGT_max + 20.0 - ss["EGT"]) / 0.82
                hi_lim = min(hi_lim, ss["Wf"] * (T4_cap - ss["T3"]) / max(ss["T4"] - ss["T3"], 1.0))
            lo_lim = lim.lean_ratio_min * ss["Wf"]
            pump_max = hw.fuel_pump_max_kg_s if "hot_start" not in faults else 1e9   # failed-open metering valve
            Wf_cmd = min(max(gov, lo_lim), max(hi_lim, lo_lim), pump_max)
        if not lit:
            Wf_cmd = 0.0
        # ---------- afterburner
        if ph == "ab" and not ab_on:
            if N >= 0.95:
                ab_on = True
                R.log(t, "AB arm: N >= 95 %, nozzle pre-opens (leads fuel), torch/pilot ignition, zone 1")
        if ph != "ab" and ab_on:
            ab_on = False
            R.log(t, "AB cancel: fuel off first, nozzle closes after (lags fuel)")
        # nozzle area: required ratio with AB lit = sqrt(T7/T5); actuator first-order lag
        A8_req = math.sqrt(line.T7_ab / max(ss["EGT"], 1.0)) if ab_on and line.T7_ab else 1.0
        if "a8_stuck" not in faults:          # a stuck actuator leaves the nozzle closed whatever is commanded
            A8_ratio += (A8_req - A8_ratio) * min(dt / hw.A8_slew_s, 1.0)
        ab_frac = 0.0
        if ab_on:
            t_ab = t - [ts for p, ts in schedule if p == "ab"][0]
            ab_frac = min(max((t_ab - 0.5) / 2.0, 0.0), 1.0)   # fuel follows the nozzle by 0.5 s, 2 s ramp
            # interlock: AB fuel only while the nozzle position feedback confirms it has opened
            if A8_req > 1.0 and A8_ratio < 1.0 + 0.8 * (A8_req - 1.0) * (1 - math.exp(-t_ab / hw.A8_slew_s)) - 1e-6 and t_ab > 0.3:
                ab_frac = 0.0
                if not ab_inhibit:
                    ab_inhibit = True
                    R.log(t, "AB INHIBIT: nozzle position feedback does not confirm opening - AB fuel held off, AB cancelled")
            if "ab_blowout" in faults and t_ab > 4.0:
                ab_frac = 0.0
                if not any("AB flame-out" in e[1] for e in R.events):
                    R.log(t, "AB flame-out detected (no T7 rise): AB fuel off, relight attempt after 1 s")
        # ---------- spool dynamics
        T4 = ss["T3"] + (Wf_cmd / max(ss["Wf"], 1e-9)) * (ss["T4"] - ss["T3"]) if lit and Wf_cmd > 0 else ss["T3"]
        P_turb = ss["P_comp"] * (T4 / ss["T4"]) * (1 if lit and Wf_cmd > 0 else 0.0)
        if not lit or Wf_cmd == 0:
            # windmilling turbine recovers a little of the compressor power
            P_turb = 0.15 * ss["P_comp"] * min(N / 0.3, 1.0)
        P_net = P_turb - ss["P_comp"] - hw.P_aux * N * N + P_st
        N = max(N + P_net / (hw.J * w) * dt / w100, 0.0)
        # ---------- outputs and checks
        EGT = ss["EGT"] + (T4 - ss["T4"]) * 0.82
        T4_ratio = T4 / max(ss["T4"], 1.0) if lit and Wf_cmd > 0 else 1.0
        # nozzle lagging the AB fuel back-pressures the compressor
        ab_backpressure = 1.0
        if ab_on and line.T7_ab and ab_frac > 0:
            T7 = ss["EGT"] + ab_frac * (line.T7_ab - ss["EGT"])
            need = math.sqrt(T7 / ss["EGT"])
            ab_backpressure = max(need / A8_ratio, 1.0)
        SM = transient_sm(ss["SM"], T4_ratio) - 0.6 * (ab_backpressure - 1)
        Fn = ss["Fn"] * max(min(N / max(N, 1e-6), 1.0), 0) if N > line.N[0] else ss["Fn"]
        Fn = max(Fn, 0.0)
        Wf_tot = Wf_cmd
        if ab_on and ab_frac > 0:
            Fn = Fn + ab_frac * (line.Fn_ab - line.Fn[-1]) * min(N, 1.0) ** 2
            Wf_tot += ab_frac * (line.Wf_ab - line.Wf[-1])
        R.fuel_used_kg += Wf_tot * dt
        if ph == "start" and lit:
            peak_EGT_start = max(peak_EGT_start, EGT)
            if EGT > lim.EGT_start_max:
                R.aborted = f"hot start: EGT {EGT:.0f} K > {lim.EGT_start_max:.0f} K - fuel off, motor to cool"
                R.log(t, "ABORT - " + R.aborted)
                break
        if ph == "start" and t > lim.hung_start_s and N < hw.idle_N * 0.9:
            R.aborted = f"hung start: stuck at {N * 100:.0f} % N"
            R.log(t, "ABORT - " + R.aborted)
            break
        if N > lim.N_max:
            R.aborted = f"overspeed {N * 100:.1f} %"
            R.log(t, "ABORT - " + R.aborted)
            break
        if lit and N > 0.3:
            min_SM = min(min_SM, SM)
            if SM < 0:
                R.aborted = f"compressor surge (SM {SM * 100:.1f} %) - " + ("AB fuel off, " if ab_on else "") + "fuel cut to idle"
                R.log(t, "ABORT - " + R.aborted)
                break
        if t_accel_start is not None and not t95_done and Fn >= 0.95 * line.Fn[-1]:
            t95_done = True
            R.log(t, f"95 % maximum dry thrust after {t - t_accel_start:.2f} s")
            R.check("acceleration flight idle -> 95 % thrust", t - t_accel_start <= lim.t95_max_s, round(t - t_accel_start, 2), lim.t95_max_s, "14 CFR 33.73")
        if ph == "idle" and not any("idle reached" in e[1] for e in R.events) and abs(N - hw.idle_N) < 0.02:
            R.log(t, f"idle reached: {N * 100:.0f} % N, EGT {EGT:.0f} K")
        R.t.append(t)
        R.N.append(N)
        R.T4.append(T4)
        R.EGT.append(EGT)
        R.Fn.append(Fn)
        R.Wf.append(Wf_tot)
        R.SM.append(SM if lit else None)
        R.phase.append(ph)
        t += dt
    # ---------- summary checks
    if not R.aborted:
        idx_idle = [i for i, p in enumerate(R.phase) if p == "idle"]
        R.check("light-off within limit", t_light_cmd is not None, "yes" if t_light_cmd is not None else "no", f"< {lim.lightoff_time_s} s")
        R.check("start EGT peak", peak_EGT_start <= lim.EGT_start_max, round(peak_EGT_start), lim.EGT_start_max, "hot-start limit")
        if idx_idle:
            R.check("reaches stable idle", abs(R.N[idx_idle[-1]] - hw.idle_N) < 0.05, round(R.N[idx_idle[-1]] * 100, 1), round(hw.idle_N * 100, 1), "% N")
        R.check("minimum transient surge margin", min_SM >= lim.SM_min, round(min_SM * 100, 1), lim.SM_min * 100, "% (incl. AB light-off)")
        R.check("max EGT", max(R.EGT) <= lim.EGT_max + 30, round(max(R.EGT)), lim.EGT_max + 30, "K (incl. 30 K transient allowance)")
        R.check("no overspeed", max(R.N) <= lim.N_max, round(max(R.N) * 100, 1), lim.N_max * 100, "% N")
        ab_idx = [i for i, p in enumerate(R.phase) if p == "ab"]
        if ab_idx:
            R.check("afterburner lit and stable", R.Fn[ab_idx[-1]] > 1.15 * line.Fn[-1], round(R.Fn[ab_idx[-1]], 1), round(1.15 * line.Fn[-1], 1), "N")
        R.check("rundown after shutdown", R.N[-1] < 0.2, round(R.N[-1] * 100, 1), 20, "% N at end")
    return R
