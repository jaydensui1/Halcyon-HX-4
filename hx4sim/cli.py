"""Command-line interface:  python -m hx4sim <command> [options]

Commands
--------
report        run everything, write Markdown + HTML + JSON report
point         HX-4 operating point at an altitude / Mach / day (rated, or at a T4 or thrust)
envelope      HX-4 rated thrust over the flight corridor
mission       reference supersonic mission: range, fuel load and fuel burn
scale         HX-4 at reduced scales (is a smaller model feasible?)
demo          HX-4D demonstrator design point, running line and ambient sweep
sequence      simulate start / accel / afterburner / shutdown, optionally with a fault
qualify       run a test battery (demonstrator or full-size)
fuels         fuel properties, blends and flame temperatures
nozzle        nozzle dimensions for a demonstrator or HX-4 point
noise         noise levels and safe distances
materials     material database and part assignments
calibrate     fit the HX-4D model to your measured test-stand data (CSV)
"""
from __future__ import annotations

import argparse
import json
import sys

from . import demonstrator as demo
from .atmosphere import FlightCondition


def _p(rows, keys=None, fmt="{:>12}"):
    if not rows:
        print("(no rows)")
        return
    keys = keys or list(rows[0].keys())
    print("  ".join(fmt.format(k[:12]) for k in keys))
    for r in rows:
        out = []
        for k in keys:
            v = r.get(k)
            if isinstance(v, float):
                v = f"{v:.4g}"
            out.append(fmt.format(str(v)[:12] if v is not None else "-"))
        print("  ".join(out))


def _demo_params(a):
    p = {}
    for k, name in (("W", "W_des"), ("PR", "PR_des"), ("T4", "T4_des"), ("utip", "U_tip_des")):
        v = getattr(a, k, None)
        if v is not None:
            p[name] = v
    return p


def cmd_report(a):
    from .report import write
    paths = write(a.out, quick=a.quick, demo_params=_demo_params(a) or None)
    print(json.dumps(paths, indent=1))


def cmd_point(a):
    from .engine import HX4Engine, tsfc
    e = HX4Engine({"ab_fit": a.ab > 0})
    fc = FlightCondition(alt=a.alt, mach=a.mach, dT=a.dT, rh=a.rh)
    c = fc.cond(noEj=True)
    if a.thrust:
        s = e.at_thrust(c, a.thrust)
        o = s["o"]
    elif a.T4:
        o = e.at_T4(c, a.T4)["o"]
    else:
        r = e.rated(c, a.rating)
        o = r["o"]
        print(f"rating limit: {r['limit']}")
        if a.ab > 0:
            o = e.with_afterburner(c, a.ab, r)["o"]
    print(fc.label)
    keys = ["Fn", "Fg", "W2", "BPR", "pi_f", "OPR", "T3", "P3", "T4", "T5", "Wf", "WfT", "N1", "N2", "T7", "A8"]
    for k in keys:
        if k in o and isinstance(o[k], (int, float)):
            print(f"  {k:>6} = {o[k]:.5g}")
    print(f"  TSFC = {tsfc(o):.5f} kg/(N h)")
    sm = e.stall_margins(o)
    print(f"  stall margin fan {sm['fan'] * 100:.1f} %, HPC {sm['hpc'] * 100:.1f} %")


def cmd_envelope(a):
    from .envelope import hx4_envelope
    rows = hx4_envelope(days={"ISA": a.dT} if a.dT is not None else None)
    _p(rows, ["day", "alt_m", "mach", "Fn", "Fn_installed", "Wf", "TSFC", "T4", "limit", "SM_fan", "SM_hpc"])


def cmd_mission(a):
    from .mission import fly_mission
    m = fly_mission(payload_kg=a.payload, fuel_kg=a.fuel)
    _p([{**s, "fuel_t": s["fuel_kg"] / 1e3, "min": s["time_s"] / 60, "km": s["dist_m"] / 1e3} for s in m["segments"]],
       ["seg", "fuel_t", "min", "km"], "{:>14}")
    print(f"range {m['range_km']:,.0f} km, trip fuel {m['trip_fuel'] / 1e3:.1f} t, TOM {m['TOM'] / 1e3:.1f} t")


def cmd_scale(a):
    from .scaling import scale_study
    rows = scale_study(scales=a.scales)
    _p([{**r, "cost_k$": r["cost"]["total_usd"] / 1e3} for r in rows],
       ["scale", "fan_diameter_m", "N1_rpm", "closes", "Fn_dry_N", "Fn_ab_N", "mass_kg", "cost_k$"])
    for r in rows:
        if r.get("reason"):
            print(f"  scale {r['scale']}: {r['reason']}")
    if a.optimise:
        from .optimize import model_cycle
        for s in a.scales:
            if s < 1:
                b = model_cycle(s)["best"]
                print(f"  re-optimised cycle at scale {s}: {b}")


def cmd_demo(a):
    from .envelope import demonstrator_envelope
    des = demo.design(_demo_params(a) or None)
    o, g = des["o"], des["geo"]
    print(f"HX-4D: W {o['W']:.3f} kg/s, PR {o['PR']:.2f}, T4 {o['T4']:.0f} K, EGT {o['EGT']:.0f} K, Fn {o['Fn']:.1f} N, "
          f"Wf {o['Wf'] * 1e3:.2f} g/s, {g['N_rpm']:,.0f} rpm, impeller {g['D_impeller'] * 1e3:.1f} mm, A8 {g['A8'] * 1e4:.2f} cm2")
    w = demo.offdesign(des, o["T4"], {"T0": 288.15, "P0": 101325.0, "M0": 0.0, "ab": 1.0}, des["x"])["o"]
    print(f"with afterburner: Fn {w['Fn']:.1f} N, total fuel {w['WfT'] * 1e3:.2f} g/s, T7 {w['T7']:.0f} K, A8 {w['A8'] * 1e4:.2f} cm2")
    print("\nrunning line:")
    _p([{k: p[k] for k in ("N", "W", "PR", "T4", "EGT", "Fn", "Wf", "SM")} for p in demo.running_line(des)])
    print("\nambient sweep:")
    _p(demonstrator_envelope(des), ["ambient", "Fn", "Fn_ab", "Wf", "EGT", "N", "SM", "limit"])


def cmd_sequence(a):
    from . import sequences as S
    des = demo.design(_demo_params(a) or None)
    line = S.RunningLine.from_demonstrator(des)
    hw = S.Hardware.sized_for(line, S.spool_inertia_demonstrator(des))
    R = S.simulate(line, hw, faults=tuple(a.fault or ()))
    for t, e in R.events:
        print(f"{t:8.2f} s  {e}")
    print(f"aborted: {R.aborted}" if R.aborted else "completed")
    for c in R.checks:
        print(f"  [{'PASS' if c['pass'] else 'FAIL'}] {c['check']}: {c['value']} (limit {c['limit']}) {c['note']}")
    print(f"fuel used {R.fuel_used_kg:.2f} kg")
    if a.csv:
        with open(a.csv, "w") as fh:
            fh.write("t,N,T4,EGT,Fn,Wf,SM,phase\n")
            for i in range(len(R.t)):
                fh.write(f"{R.t[i]:.2f},{R.N[i]:.4f},{R.T4[i]:.1f},{R.EGT[i]:.1f},{R.Fn[i]:.2f},{R.Wf[i]:.6f},{R.SM[i] if R.SM[i] is not None else ''},{R.phase[i]}\n")
        print(f"time history written to {a.csv}")


def cmd_qualify(a):
    from . import qualification as Q
    B = Q.hx4_battery(quick=a.quick) if a.engine == "hx4" else Q.demonstrator_battery(demo.design(_demo_params(a) or None))
    for r in B.results:
        print(f"[{r.status}] {r.id:6} {r.name} - {r.value} {r.units} (limit {r.limit}) [{r.standard}]")
        if r.detail and a.verbose:
            print(f"         {r.detail}")
    print(B.counts)
    return 1 if B.counts["FAIL"] else 0


def cmd_fuels(a):
    from .fuels import FUELS, blend, get_fuel
    from .chemistry import adiabatic_flame
    if a.blend:
        parts = {}
        for item in a.blend:
            name, frac = item.rsplit("=", 1)
            parts[name] = float(frac)
        f = blend(parts)
        print(json.dumps(f.summary(), indent=1))
        fl = [f]
    else:
        fl = [get_fuel(n) for n in (a.names or FUELS)]
    rows = []
    for f in fl:
        s = f.summary()
        s["T_ad_phi1"] = adiabatic_flame(f, phi=a.phi, T_air=a.T_air, P=a.P)["T_ad"]
        rows.append(s)
    _p(rows, ["name", "LHV_MJ_per_kg", "density_kg_m3", "stoich_AFR", "flash_C", "freeze_C", "T_ad_phi1"])


def cmd_nozzle(a):
    from .nozzle import geometry, ideal_exit
    des = demo.design(_demo_params(a) or None)
    o = des["o"]
    w = demo.offdesign(des, o["T4"], {"T0": 288.15, "P0": 101325.0, "M0": 0.0, "ab": 1.0}, des["x"])["o"]
    for lab, p in (("dry", o), ("afterburner", w)):
        g = geometry(p["A8"], p["nz"]["A9"])
        print(lab, {k: (round(v, 5) if isinstance(v, float) else v) for k, v in g.items()}, f"NPR {p['nz']['NPR']:.2f}")


def cmd_noise(a):
    from . import acoustics as ac
    des = demo.design(_demo_params(a) or None)
    o = des["o"]
    if a.ab:
        o = demo.offdesign(des, o["T4"], {"T0": 288.15, "P0": 101325.0, "M0": 0.0, "ab": 1.0}, des["x"])["o"]
    for th in range(20, 171, 15):
        r = ac.simple_engine_observer(o, a.distance, th)
        print(f"{th:4d} deg  {r['dBA']:6.1f} dBA  OASPL {r['OASPL']:6.1f} dB  " +
              "  ".join(f"{k} {v:.0f}" for k, v in r["components"].items()))
    r85, th = ac.simple_safe_distance(o)
    print(f"85 dBA beyond {r85:.0f} m (loudest at {th} deg)")


def cmd_materials(a):
    from .materials import MATERIALS, HX4_PART_MATERIALS, BUILD_SUBSTITUTES
    for m in MATERIALS.values():
        print(f"{m.name:28} {m.family:18} T_max {m.T_max:5.0f} K  rho {m.density:6.0f}  {m.buildable}")
    print()
    for part, m in HX4_PART_MATERIALS:
        print(f"{part:36} {m:26} -> {BUILD_SUBSTITUTES.get(m, m)}")


def cmd_calibrate(a):
    from . import calibrate as C
    pts = C.load_csv(a.csv)
    res = C.calibrate(pts, demo.design(_demo_params(a) or None))
    print("start:     ", {k: round(v, 4) for k, v in res["start"].items()})
    print("calibrated:", {k: round(v, 4) for k, v in res["params"].items()})
    print(f"rms error {res['rms_before']:.3f} -> {res['rms_after']:.3f}")
    _p([r for r in res["table"] if r], None)
    print("Use these values with: python -m hx4sim qualify (edit DEMO_BASE or pass the design to the API).")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="hx4sim", description="Halcyon HX-4 engine simulation")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def demo_opts(p):
        p.add_argument("--W", type=float, help="demonstrator airflow kg/s")
        p.add_argument("--PR", type=float, help="demonstrator compressor pressure ratio")
        p.add_argument("--T4", type=float, help="demonstrator turbine entry temperature K")
        p.add_argument("--utip", type=float, help="demonstrator impeller tip speed m/s")

    p = sub.add_parser("report", help="run everything and write the report")
    p.add_argument("--out", default="hx4_report")
    p.add_argument("--quick", action="store_true", help="skip the slow cycle re-optimisation and mission")
    demo_opts(p)
    p.set_defaults(fn=cmd_report)

    p = sub.add_parser("point", help="HX-4 operating point")
    p.add_argument("--alt", type=float, default=0.0)
    p.add_argument("--mach", type=float, default=0.0)
    p.add_argument("--dT", type=float, default=0.0, help="ISA deviation K")
    p.add_argument("--rh", type=float, default=0.0, help="relative humidity 0..1")
    p.add_argument("--rating", default="auto", choices=["auto", "takeoff", "maxcont"])
    p.add_argument("--T4", type=float)
    p.add_argument("--thrust", type=float, help="N")
    p.add_argument("--ab", type=float, default=0.0, help="afterburner 0..1")
    p.set_defaults(fn=cmd_point)

    p = sub.add_parser("envelope", help="HX-4 flight-corridor sweep")
    p.add_argument("--dT", type=float)
    p.set_defaults(fn=cmd_envelope)

    p = sub.add_parser("mission", help="reference mission fuel burn")
    p.add_argument("--payload", type=float, help="kg")
    p.add_argument("--fuel", type=float, help="kg")
    p.set_defaults(fn=cmd_mission)

    p = sub.add_parser("scale", help="HX-4 at reduced scale")
    p.add_argument("--scales", type=float, nargs="+", default=[1.0, 0.5, 0.3, 0.2, 0.1, 0.07, 0.05])
    p.add_argument("--optimise", action="store_true", help="re-optimise FPR/OPR at each scale (slow)")
    p.set_defaults(fn=cmd_scale)

    for name, fn, hlp in (("demo", cmd_demo, "HX-4D demonstrator"), ("nozzle", cmd_nozzle, "nozzle dimensions")):
        p = sub.add_parser(name, help=hlp)
        demo_opts(p)
        p.set_defaults(fn=fn)

    p = sub.add_parser("sequence", help="start-to-shutdown sequence simulation")
    demo_opts(p)
    p.add_argument("--fault", action="append", choices=["no_lightoff", "hot_start", "ab_blowout", "a8_stuck"])
    p.add_argument("--csv", help="write the time history to this CSV file")
    p.set_defaults(fn=cmd_sequence)

    p = sub.add_parser("qualify", help="test battery")
    p.add_argument("--engine", choices=["demo", "hx4"], default="demo")
    p.add_argument("--quick", action="store_true")
    p.add_argument("-v", "--verbose", action="store_true")
    demo_opts(p)
    p.set_defaults(fn=cmd_qualify)

    p = sub.add_parser("fuels", help="fuel properties and blends")
    p.add_argument("names", nargs="*")
    p.add_argument("--blend", nargs="+", help='e.g. --blend "Kerosene (1-K)=0.95" "Turbine oil (ester)=0.05"')
    p.add_argument("--phi", type=float, default=1.0)
    p.add_argument("--T_air", type=float, default=298.15)
    p.add_argument("--P", type=float, default=101325.0)
    p.set_defaults(fn=cmd_fuels)

    p = sub.add_parser("noise", help="demonstrator noise")
    demo_opts(p)
    p.add_argument("--distance", type=float, default=15.0)
    p.add_argument("--ab", action="store_true")
    p.set_defaults(fn=cmd_noise)

    p = sub.add_parser("calibrate", help="fit the demonstrator model to measured data")
    p.add_argument("csv", help="CSV with rpm, thrust_N, fuel_g_s, EGT_C, T_amb_C, P_amb_kPa[, P3_kPa]")
    demo_opts(p)
    p.set_defaults(fn=cmd_calibrate)

    p = sub.add_parser("materials", help="material database")
    p.set_defaults(fn=cmd_materials)

    a = ap.parse_args(argv)
    rc = a.fn(a)
    return rc or 0


if __name__ == "__main__":
    sys.exit(main())
