"""Report generator: runs every analysis and writes Markdown, a self-contained HTML
page (inline SVG charts, no external files) and a JSON dump of the numbers."""
from __future__ import annotations

import datetime as _dt
import html
import json
import math
import os
import time

from . import demonstrator as demo
from . import envelope as env
from . import mission as mis
from . import qualification as qual
from . import scaling as scl
from . import sequences as seqm
from .engine import HX4Engine, SLS, tsfc
from .materials import HX4_PART_MATERIALS, BUILD_SUBSTITUTES, get_material

# chart palette (validated categorical slots 1-3, light and dark)
SERIES_LIGHT = ["#257de0", "#f47230", "#00b894"]
SERIES_DARK = ["#338ced", "#e76624", "#00a888"]


# --------------------------------------------------------------------------- formatting helpers
def _fmt(v, nd=None):
    if v is None:
        return "-"
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, float):
        if math.isnan(v) or math.isinf(v):
            return str(v)
        a = abs(v)
        if nd is not None:
            return f"{v:,.{nd}f}"
        if a >= 1e5:
            return f"{v:,.0f}"
        if a >= 100:
            return f"{v:,.1f}"
        if a >= 1:
            return f"{v:.3g}" if a < 10 else f"{v:.1f}"
        return f"{v:.3g}"
    return str(v)


def md_table(rows, cols):
    """cols: list of (key, header[, decimals])"""
    head = "| " + " | ".join(c[1] for c in cols) + " |\n|" + "|".join("---" for _ in cols) + "|\n"
    body = "".join("| " + " | ".join(_fmt(r.get(c[0]), c[2] if len(c) > 2 else None).replace("|", "/") for c in cols) + " |\n" for r in rows)
    return head + body


def html_table(rows, cols, status_col=None):
    th = "".join(f"<th>{html.escape(c[1])}</th>" for c in cols)
    trs = []
    for r in rows:
        tds = []
        for c in cols:
            v = _fmt(r.get(c[0]), c[2] if len(c) > 2 else None)
            cls = f' class="st st-{v.lower()}"' if status_col and c[0] == status_col else ""
            tds.append(f"<td{cls}>{html.escape(v)}</td>")
        trs.append("<tr>" + "".join(tds) + "</tr>")
    return f'<div class="tw"><table><thead><tr>{th}</tr></thead><tbody>{"".join(trs)}</tbody></table></div>'


def svg_line_chart(series, xlabel, ylabel, title, w=640, h=280, ymin=None, ymax=None, xfmt="{:.0f}", yfmt="{:.0f}"):
    """One-axis line chart, up to three series: [(name, xs, ys), ...]. Native SVG tooltips on points."""
    series = [(n, [x for x, y in zip(xs, ys) if y is not None], [y for y in ys if y is not None]) for n, xs, ys in series[:3]]
    allx = [x for _, xs, _ in series for x in xs]
    ally = [y for _, _, ys in series for y in ys]
    if not allx:
        return ""
    x0, x1 = min(allx), max(allx)
    y0 = min(ally) if ymin is None else ymin
    y1 = max(ally) if ymax is None else ymax
    if y1 == y0:
        y1 = y0 + 1
    pad = (y1 - y0) * 0.06
    y0, y1 = (y0 - pad if ymin is None else y0), y1 + pad
    L, R, T, B = 64, 16, 34, 44
    pw, ph = w - L - R, h - T - B
    sx = lambda x: L + (x - x0) / ((x1 - x0) or 1) * pw
    sy = lambda y: T + (1 - (y - y0) / (y1 - y0)) * ph
    parts = [f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="{html.escape(title)}" class="chart">',
             f'<text x="{L}" y="18" class="ct">{html.escape(title)}</text>']
    for k in range(5):
        yv = y0 + (y1 - y0) * k / 4
        parts.append(f'<line x1="{L}" x2="{L + pw}" y1="{sy(yv):.1f}" y2="{sy(yv):.1f}" class="grid"/>'
                     f'<text x="{L - 6}" y="{sy(yv) + 4:.1f}" class="ax" text-anchor="end">{yfmt.format(yv)}</text>')
    for k in range(6):
        xv = x0 + (x1 - x0) * k / 5
        parts.append(f'<text x="{sx(xv):.1f}" y="{T + ph + 16}" class="ax" text-anchor="middle">{xfmt.format(xv)}</text>')
    parts.append(f'<text x="{L + pw / 2}" y="{h - 6}" class="ax" text-anchor="middle">{html.escape(xlabel)}</text>')
    parts.append(f'<text x="14" y="{T + ph / 2}" class="ax" text-anchor="middle" transform="rotate(-90 14 {T + ph / 2})">{html.escape(ylabel)}</text>')
    for i, (name, xs, ys) in enumerate(series):
        pts = " ".join(f"{sx(x):.1f},{sy(y):.1f}" for x, y in zip(xs, ys))
        parts.append(f'<polyline points="{pts}" class="s{i + 1}" fill="none" stroke-width="2" stroke-linejoin="round"/>')
        step = max(1, len(xs) // 40)
        for x, y in list(zip(xs, ys))[::step]:
            parts.append(f'<circle cx="{sx(x):.1f}" cy="{sy(y):.1f}" r="6" class="hit"><title>{html.escape(name)}: '
                         f'{xlabel} {xfmt.format(x)}, {yfmt.format(y)} {html.escape(ylabel)}</title></circle>')
    if len(series) > 1:
        lx = L + pw
        for i, (name, _, _) in enumerate(reversed(series)):
            j = len(series) - 1 - i
            lx -= 12 + 7 * len(name) + 16
            parts.append(f'<rect x="{lx}" y="8" width="12" height="3" rx="1.5" class="f{j + 1}"/>'
                         f'<text x="{lx + 16}" y="14" class="lg">{html.escape(name)}</text>')
    parts.append("</svg>")
    return "".join(parts)


CSS = """
.viz-root{color-scheme:light;--surface-1:#ffffff;--surface-2:#f6f6f4;--text-primary:#191919;--text-secondary:#666666;--grid:#e4e4e0;
--s1:%s;--s2:%s;--s3:%s;--pass:#008a17;--warn:#b26b00;--fail:#c92a2a;--info:#666666}
@media (prefers-color-scheme: dark){:root:where(:not([data-theme="light"])) .viz-root{color-scheme:dark;--surface-1:#191919;--surface-2:#232323;
--text-primary:#efefef;--text-secondary:#9c9c9c;--grid:#333333;--s1:%s;--s2:%s;--s3:%s;--pass:#0aac23;--warn:#d28e05;--fail:#eb6263;--info:#9c9c9c}}
body{margin:0;background:var(--surface-1);color:var(--text-primary);font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
main{max-width:1060px;margin:0 auto;padding:24px 20px 80px}
h1{font-size:28px;margin:8px 0 4px}h2{font-size:21px;margin:40px 0 8px;padding-top:8px;border-top:1px solid var(--grid)}h3{font-size:16px;margin:24px 0 6px}
p,li{color:var(--text-primary)}.muted{color:var(--text-secondary)}
.tw{overflow-x:auto;margin:8px 0 16px}table{border-collapse:collapse;font-size:13px;min-width:100%%}
th,td{padding:5px 8px;border-bottom:1px solid var(--grid);text-align:left;vertical-align:top}th{color:var(--text-secondary);font-weight:600}
td.st{font-weight:700}.st-pass{color:var(--pass)}.st-warn{color:var(--warn)}.st-fail{color:var(--fail)}.st-info{color:var(--info)}
.chart{width:100%%;max-width:680px;height:auto;display:block;margin:8px 0 18px}.chart .grid{stroke:var(--grid);stroke-width:1}
.chart .ax,.chart .lg{fill:var(--text-secondary);font-size:11px}.chart .ct{fill:var(--text-primary);font-size:13px;font-weight:600}
.chart .s1{stroke:var(--s1)}.chart .s2{stroke:var(--s2)}.chart .s3{stroke:var(--s3)}.chart .f1{fill:var(--s1)}.chart .f2{fill:var(--s2)}.chart .f3{fill:var(--s3)}
.chart .hit{fill:transparent;stroke:none}.chart .hit:hover{fill:var(--text-secondary);fill-opacity:.25}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:10px;margin:12px 0}
.tile{background:var(--surface-2);border-radius:8px;padding:10px 12px}.tile b{display:block;font-size:22px}.tile span{color:var(--text-secondary);font-size:12px}
.callout{background:var(--surface-2);border-left:3px solid var(--warn);padding:10px 14px;border-radius:4px;margin:12px 0}
code{font-size:13px}
""" % tuple(SERIES_LIGHT + SERIES_DARK)


class _Doc:
    """Writes the same content to Markdown and HTML."""

    def __init__(self):
        self.md, self.ht = [], []

    def h(self, level, text):
        self.md.append("#" * level + " " + text + "\n")
        self.ht.append(f"<h{level}>{html.escape(text)}</h{level}>")

    def p(self, text, cls=None):
        self.md.append(text + "\n")
        c = f' class="{cls}"' if cls else ""
        self.ht.append(f"<p{c}>{_inline(text)}</p>")

    def ul(self, items):
        self.md.append("".join(f"- {i}\n" for i in items))
        self.ht.append("<ul>" + "".join(f"<li>{_inline(i)}</li>" for i in items) + "</ul>")

    def callout(self, text):
        self.md.append("> " + text + "\n")
        self.ht.append(f'<div class="callout">{_inline(text)}</div>')

    def table(self, rows, cols, status_col=None):
        self.md.append(md_table(rows, cols))
        self.ht.append(html_table(rows, cols, status_col))

    def tiles(self, items):
        self.md.append("".join(f"- **{v}** {k}\n" for k, v in items))
        self.ht.append('<div class="tiles">' + "".join(f'<div class="tile"><b>{html.escape(str(v))}</b><span>{html.escape(k)}</span></div>'
                                                      for k, v in items) + "</div>")

    def chart(self, svg, caption=""):
        self.ht.append(svg)
        if caption:
            self.md.append(f"_{caption}_\n")


def _inline(t):
    import re
    t = html.escape(t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"`(.+?)`", r"<code>\1</code>", t)
    return t


# --------------------------------------------------------------------------- the report
def build(quick=False, demo_params=None, progress=print):
    """Run all analyses. Returns (markdown, html, data)."""
    t0 = time.time()
    D = _Doc()
    data = {}
    say = progress or (lambda *_: None)

    say("full-size HX-4: design and ratings")
    full = HX4Engine({"ab_fit": True})
    say("demonstrator design")
    des = demo.design(demo_params or None)
    o = des["o"]

    D.h(1, "Halcyon HX-4: engine simulation report")
    D.p(f"Generated {_dt.datetime.now().strftime('%Y-%m-%d %H:%M')} by `hx4sim` ({'quick' if quick else 'full'} run). "
        "Every number comes from the models in this package; each is an estimate to be confirmed by instrumented testing.", "muted")

    # ------------------------------------------------------------------ summary
    say("qualification battery: demonstrator")
    Bd = qual.demonstrator_battery(des)
    say("qualification battery: full-size HX-4")
    Bf = qual.hx4_battery(full, quick=quick)
    D.h(2, "Summary")
    wet = Bd.data["wet"]
    D.tiles([("HX-4 cruise thrust, Mach 2.0 / 15,300 m", f"{Bf.data['cruise']['Fn'] / 1e3:.1f} kN"),
             ("HX-4 fan diameter", f"{full.fan_diameter:.2f} m"),
             ("HX-4D demonstrator dry / afterburner", f"{o['Fn']:.0f} / {wet['Fn']:.0f} N"),
             ("HX-4D tests passed (demonstrator)", f"{Bd.counts['PASS']} pass, {Bd.counts['WARN']} warn, {Bd.counts['FAIL']} fail"),
             ("HX-4 tests passed (full size)", f"{Bf.counts['PASS']} pass, {Bf.counts['WARN']} warn, {Bf.counts['FAIL']} fail")])
    D.ul([
        f"The full-size HX-4 closes as designed: {Bf.data['cruise']['Fn'] / 1e3:.1f} kN at Mach 2.0 / 15,300 m, "
        f"{Bf.data['takeoff']['Fn'] / 1e3:.0f} kN dry take-off, fan Ø {full.fan_diameter:.2f} m.",
        f"A half-size HX-4 still has a {full.fan_diameter / 2:.2f} m fan and needs cooled single-crystal turbines; with the uncooled "
        "materials a private builder can buy, the HX-4 cycle (fan PR 3, OPR 28) does not balance at any scale (see Scale study).",
        f"Recommended first build: the **HX-4D**, a single-spool afterburning turbojet of {o['Fn']:.0f} N dry / {wet['Fn']:.0f} N wet, "
        f"Ø{des['geo']['D_impeller'] * 1e3:.0f} mm impeller at {des['geo']['N_rpm']:,.0f} rpm. It proves the HX-4's afterburner, "
        "variable nozzle, control sequences and materials at a size that can be built, run and paid for.",
        "Warnings to act on before the first run are listed in the HX-4D test battery (each one says what to do).",
    ])
    D.callout("Safety: a turbine engine with an afterburner can kill. Rotors store enough energy to penetrate steel; the exhaust is "
              "over 1,400 °C and 600+ m/s; the noise causes permanent hearing damage in seconds. Run only from behind a barrier, "
              "out of the plane of rotation, outdoors, with a fire extinguisher (CO2 / dry powder), fuel shut-off within reach, "
              "and a second person. Read the README safety section before any run.")

    # ------------------------------------------------------------------ full-size HX-4
    say("full-size HX-4: envelope")
    D.h(2, "Full-size HX-4")
    dd = full.des["o"]
    D.table([{"k": "Sea-level design airflow W2", "v": full.des["W2"], "u": "kg/s"},
             {"k": "Bypass ratio", "v": full.des["BPR"], "u": ""},
             {"k": "Fan pressure ratio", "v": full.d["FPR"], "u": ""},
             {"k": "Overall pressure ratio", "v": full.d["OPR"], "u": ""},
             {"k": "Fan diameter", "v": full.fan_diameter, "u": "m"},
             {"k": "N1 / N2 at 100 %", "v": f"{full.N1_rpm_100:,.0f} / {full.N2_rpm_100:,.0f}", "u": "rpm"},
             {"k": "Max-continuous thrust, M 2.0 / 15,300 m", "v": Bf.data["cruise"]["Fn"] / 1e3, "u": "kN"},
             {"k": "Cruise TSFC", "v": tsfc(Bf.data["cruise"]), "u": "kg/(N h)"},
             {"k": "Take-off thrust dry / with afterburner (SLS)", "v": f"{Bf.data['takeoff']['Fn'] / 1e3:.0f} / "
                                                                         f"{Bf.data.get('takeoff_wet', {}).get('Fn', 0) / 1e3:.0f}", "u": "kN"}],
            [("k", "Quantity"), ("v", "Value"), ("u", "Units")])
    rows = Bf.data["envelope"]
    D.h(3, "Flight envelope: rated thrust, installed thrust and fuel")
    D.p("Installed thrust subtracts the pod's skin-friction and wave drag (air resistance on the nacelle) and the intake bleed and "
        "spill drag from the cycle's net thrust; ram drag (the momentum of the air taken in) is already inside net thrust.")
    D.table([r for r in rows if r.get("ok")], [("day", "Day"), ("alt_m", "Alt m", 0), ("mach", "Mach", 2), ("Fn", "Fn N", 0),
                                                ("Fn_installed", "Installed N", 0), ("Wf", "Fuel kg/s", 2), ("TSFC", "TSFC kg/N/h", 4),
                                                ("T4", "T4 K", 0), ("limit", "Limit"), ("SM_fan", "Fan SM", 3), ("SM_hpc", "HPC SM", 3)])
    isa = [r for r in rows if r.get("ok") and r["day"] == "ISA"]
    D.chart(svg_line_chart([("uninstalled", [r["mach"] for r in isa], [r["Fn"] / 1e3 for r in isa]),
                            ("installed", [r["mach"] for r in isa], [r.get("Fn_installed", 0) / 1e3 for r in isa])],
                           "flight Mach number along the climb corridor", "kN", "HX-4 rated thrust along the climb corridor (ISA)",
                           xfmt="{:.2f}"), "HX-4 rated thrust along the climb corridor")
    if "mission" in Bf.data:
        m = Bf.data["mission"]
        D.h(3, "Fuel load and fuel spend: reference mission")
        D.p(f"Reference twin SST, 351.5 t take-off mass, {m['payload'] / 1e3:.0f} t payload, {m['fuel'] / 1e3:.0f} t fuel, "
            f"empty mass {m['OEW'] / 1e3:.0f} t (two pods {2 * m['pod_mass']['total'] / 1e3:.1f} t). "
            f"Range **{m['range_km']:,.0f} km** ({m['range_nm']:,.0f} nmi), block time {m['block_time_h']:.2f} h, "
            f"{m['fuel_per_pax_100km']:.2f} kg of fuel per passenger per 100 km.")
        D.table([dict(s, fuel_t=s["fuel_kg"] / 1e3, min=s["time_s"] / 60, km=s["dist_m"] / 1e3) for s in m["segments"]],
                [("seg", "Segment"), ("fuel_t", "Fuel t", 2), ("min", "Time min", 1), ("km", "Distance km", 0)])
        D.table(m["cruise_log"], [("alt_m", "Cruise alt m", 0), ("mass_t", "Mass t", 1), ("LD", "L/D", 2), ("Wf_kg_s", "Fuel kg/s", 2),
                                  ("SR_m_per_kg", "m per kg fuel", 1), ("T4", "T4 K", 0)])
    D.h(3, "Full-size test battery")
    D.table(Bf.rows(), [("id", "ID"), ("status", "Result"), ("test", "Test"), ("standard", "Standard"), ("value", "Value"),
                        ("limit", "Limit"), ("units", "Units"), ("detail", "Notes")], status_col="status")

    # ------------------------------------------------------------------ scale study
    say("scale study")
    D.h(2, "Scale study: what a smaller HX-4 looks like")
    sc = scl.scale_study(full)
    data["scale_study"] = sc
    D.table([dict(r, cost_k=r["cost"]["total_usd"] / 1e3, Fn_kN=(r.get("Fn_dry_N") or 0) / 1e3, Fnab_kN=(r.get("Fn_ab_N") or 0) / 1e3,
                  why=r.get("reason", "")[:90]) for r in sc],
            [("scale", "Scale", 2), ("fan_diameter_m", "Fan Ø m", 2), ("pod_length_m", "Pod m", 1), ("N1_rpm", "N1 rpm", 0),
             ("closes", "Cycle closes"), ("Fn_kN", "Dry kN", 1), ("Fnab_kN", "AB kN", 1), ("mass_kg", "Mass kg", 0),
             ("cost_k", "Cost k$ (order)", 0), ("why", "Why not")])
    if not quick:
        rows_mc = []
        for s in (0.5, 0.2, 0.1):
            say(f"re-optimising the cycle at scale {s}")
            try:
                mc = __import__("hx4sim.optimize", fromlist=["model_cycle"]).model_cycle(s, full, maxiter=25)
                b = mc["best"]
                if b.get("ok"):
                    rows_mc.append({"scale": s, "FPR": b["FPR"], "OPR": b["OPR"], "BPR": b.get("BPR"), "Fn_kN": b["Fn_N"] / 1e3,
                                    "tsfc": b["tsfc"], "T4": b["T4"], "limit": b["limit"]})
            except Exception as ex:  # noqa: BLE001
                rows_mc.append({"scale": s, "limit": str(ex)[:60]})
        data["model_cycles"] = rows_mc
        D.p("With uncooled turbines (T4 near 1,170-1,230 K) the best cycle for a scaled model moves to a low fan pressure ratio and "
            "near-zero bypass, i.e. it stops being an HX-4 and becomes a turbojet:")
        D.table(rows_mc, [("scale", "Scale", 2), ("FPR", "Fan PR", 2), ("OPR", "OPR", 1), ("BPR", "BPR", 3), ("Fn_kN", "Dry thrust kN", 1),
                          ("tsfc", "TSFC kg/N/h", 4), ("T4", "T4 K", 0), ("limit", "Limit")])

    # ------------------------------------------------------------------ demonstrator
    say("demonstrator: running line, envelope, fuels")
    D.h(2, "HX-4D afterburning demonstrator")
    g = des["geo"]
    D.table([{"k": "Airflow", "v": o["W"], "u": "kg/s"}, {"k": "Compressor pressure ratio (single centrifugal)", "v": o["PR"], "u": ""},
             {"k": "Turbine entry temperature T4", "v": o["T4"], "u": "K"}, {"k": "Exhaust gas temperature", "v": o["EGT"], "u": "K"},
             {"k": "Dry thrust / with afterburner", "v": f"{o['Fn']:.0f} / {wet['Fn']:.0f}", "u": "N"},
             {"k": "Fuel flow dry / with afterburner", "v": f"{o['Wf'] * 1e3:.1f} / {wet['WfT'] * 1e3:.1f}", "u": "g/s"},
             {"k": "TSFC dry / with afterburner", "v": f"{o['Wf'] / o['Fn'] * 3600:.3f} / {wet['WfT'] / wet['Fn'] * 3600:.3f}", "u": "kg/(N h)"},
             {"k": "Spool speed at 100 %", "v": g["N_rpm"], "u": "rpm"}, {"k": "Impeller diameter / tip speed",
                                                                          "v": f"{g['D_impeller'] * 1e3:.0f} mm / {g['U_tip']:.0f} m/s", "u": ""},
             {"k": "Nozzle throat dry / with afterburner", "v": f"{g['A8'] * 1e4:.1f} / {wet['A8'] * 1e4:.1f}", "u": "cm²"},
             {"k": "Afterburner exit temperature T7", "v": wet["T7"], "u": "K"}],
            [("k", "Quantity"), ("v", "Value"), ("u", "Units")])
    line = seqm.RunningLine.from_demonstrator(des)
    D.chart(svg_line_chart([("T4", [n * 100 for n in line.N], line.T4), ("EGT", [n * 100 for n in line.N], line.EGT)],
                           "spool speed %", "K", "HX-4D steady running line: temperatures"), "Running line temperatures")
    D.chart(svg_line_chart([("thrust", [n * 100 for n in line.N], line.Fn)], "spool speed %", "N", "HX-4D steady running line: thrust"))
    D.chart(svg_line_chart([("surge margin", [n * 100 for n in line.N], [s * 100 for s in line.SM])], "spool speed %", "%",
                           "HX-4D steady surge margin", ymin=0))
    D.h(3, "Ambient conditions: hot, cold, high fields")
    D.table(Bd.data["envelope"], [("ambient", "Ambient"), ("rho", "Air density kg/m³", 3), ("Fn", "Dry N", 0), ("Fn_ab", "AB N", 0),
                                  ("Wf", "Fuel kg/s", 4), ("EGT", "EGT K", 0), ("N", "N", 3), ("SM", "SM", 3), ("limit", "Limit")])
    D.h(3, "Optimisation")
    say("demonstrator optimisation")
    from .optimize import demonstrator_optimize
    opt = {}
    for obj in ("size", "tsfc"):
        r = demonstrator_optimize(target_thrust_N=round(o["Fn"]), objective=obj)
        opt[obj] = {k: v for k, v in r.items() if k != "design"}
    data["demonstrator_optimisation"] = opt
    best_t = opt["tsfc"].get("tsfc") or 0
    D.p("Compressor pressure ratio and T4 optimised for the same dry thrust, within the tip-speed (520 m/s), EGT (1,000 K) and "
        f"surge-margin limits. Both optima run to the pressure-ratio bound (4.5). The built HX-4D keeps PR {o['PR']:.1f}: the lighter "
        "stage loading leaves the aluminium impeller and the uncooled wheel their margins and is easier to make work first time. "
        f"A second-build impeller at PR 4.5 (titanium) would cut fuel use by about {(1 - best_t / (o['Wf'] / o['Fn'] * 3600)) * 100:.0f} %.")
    D.table([dict(v, objective=k) for k, v in opt.items()] + [{"objective": "HX-4D (built)", "PR": o["PR"], "T4": o["T4"], "W": o["W"],
                                                               "Fn_N": o["Fn"], "tsfc": o["Wf"] / o["Fn"] * 3600, "U_tip": g["U_tip"], "EGT": o["EGT"]}],
            [("objective", "Optimised for"), ("PR", "PR", 2), ("T4", "T4 K", 0), ("W", "Airflow kg/s", 3), ("Fn_N", "Thrust N", 0),
             ("tsfc", "TSFC kg/N/h", 4), ("U_tip", "Tip speed m/s", 0), ("EGT", "EGT K", 0)])
    D.h(3, "Fuel, fuel mixture and chemistry")
    ft = mis.fuel_trade(des)
    data["fuel_trade"] = ft
    D.p("Each fuel run at the same turbine entry temperature. Stoichiometric flame temperature from chemical equilibrium "
        "(11 species, NASA polynomials) at the combustor inlet pressure and temperature.")
    D.table(ft, [("fuel", "Fuel"), ("LHV_MJ_kg", "LHV MJ/kg", 2), ("stoich_AFR", "Stoich. AFR", 2), ("Wf_g_s", "Fuel g/s", 1),
                 ("L_per_min", "L/min", 2), ("TSFC_kg_N_h", "TSFC", 3), ("T_ad_stoich_K", "T_ad K", 0), ("flash_C", "Flash °C"),
                 ("freeze_C", "Freeze °C"), ("visc_cold_cSt", "cSt at -30 °C", 1), ("CO2_g_per_N_h", "CO2 g/(N h)", 0)])
    fs = Bd.data["fuel_system"]
    D.ul([f"Fuel system: pump {fs['pump_pressure_bar']:.0f} bar, {fs['pump_flow_L_min']:.2f} L/min including the afterburner, "
          f"line ID at least {fs['line_ID_mm']:.1f} mm, {fs['filter_um']} µm filter.",
          f"Main injectors: {fs['n_injectors']} simplex nozzles, flow number {fs['flow_number_US']:.2f} (lb/h)/√psi each; "
          f"spray {fs['SMD_max_um']:.0f} µm at max and {fs['SMD_idle_um']:.0f} µm at idle (turndown {fs['turndown']:.1f}:1).",
          f"Afterburner spray bar: {fs['ab_spraybar_holes']} holes of Ø{fs['ab_hole_d_mm']:.2f} mm at {fs['ab_supply_bar']:.1f} bar.",
          f"Fuel per complete test run {Bd.data['sequence'].fuel_used_kg:.2f} kg; a 15 L tank covers four runs with 50 % reserve."]
         + fs["advice"])
    D.h(3, "Start, acceleration, afterburner and shutdown sequence")
    R = Bd.data["sequence"]
    k = max(1, len(R.t) // 600)
    D.chart(svg_line_chart([("spool speed %", R.t[::k], [n * 100 for n in R.N[::k]])], "time s", "% N", "Sequence: spool speed"))
    D.chart(svg_line_chart([("EGT", R.t[::k], R.EGT[::k]), ("T4", R.t[::k], R.T4[::k])], "time s", "K", "Sequence: temperatures"))
    D.chart(svg_line_chart([("thrust", R.t[::k], R.Fn[::k])], "time s", "N", "Sequence: thrust (afterburner lit 70-85 s)"))
    D.table([{"t": e[0], "event": e[1]} for e in R.events], [("t", "Time s", 2), ("event", "Event")])
    D.table(R.checks, [("check", "Check"), ("pass", "Pass"), ("value", "Value"), ("limit", "Limit"), ("note", "Note")])
    D.p("Fault runs (each must end in a safe state):")
    D.table([{"fault": k2, "outcome": (r2.aborted or "") or "; ".join(e[1] for e in r2.events if "AB" in e[1] and ("INHIBIT" in e[1] or "flame-out" in e[1]))}
             for k2, r2 in Bd.data["fault_runs"].items()], [("fault", "Injected fault"), ("outcome", "Controller response")])
    D.h(3, "Noise and materials")
    nz = Bd.data["noise"]
    D.chart(svg_line_chart([("afterburner", [a for a, _ in nz["directivity_wet"]], [b for _, b in nz["directivity_wet"]]),
                            ("dry", [a for a, _ in nz["directivity_dry"]], [b for _, b in nz["directivity_dry"]])],
                           "angle from the intake axis, degrees", "dBA", "HX-4D noise at 15 m"), "Noise directivity")
    D.p(f"Distance to fall below 85 dBA with the afterburner lit: about {nz['r85_m']:.0f} m. The casing material sets how much "
        "combustion noise leaks through the walls (mass law with the coincidence dip); the jet itself is the loudest source.")
    D.table([{"part": p, "hx4": m, "build": BUILD_SUBSTITUTES.get(m, m), "tmax": get_material(m).T_max if _has_mat(m) else None}
             for p, m in HX4_PART_MATERIALS],
            [("part", "Part"), ("hx4", "HX-4 material"), ("tmax", "Limit K", 0), ("build", "What a builder can use")])
    D.h(3, "HX-4D test battery")
    D.table(Bd.rows(), [("id", "ID"), ("status", "Result"), ("test", "Test"), ("standard", "Standard"), ("value", "Value"),
                        ("limit", "Limit"), ("units", "Units"), ("detail", "Notes")], status_col="status")
    D.p(f"Run time {time.time() - t0:.0f} s.", "muted")

    data.update(demonstrator_battery=Bd.rows(), hx4_battery=Bf.rows(), demonstrator_design={k: v for k, v in o.items() if not isinstance(v, (dict, list))},
                sequence_events=R.events, sequence_checks=R.checks)
    md = "\n".join(D.md)
    page = ("<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            f"<title>Halcyon HX-4 engine simulation report</title><style>{CSS}</style></head><body class=\"viz-root\"><main>"
            + "".join(D.ht) + "</main></body></html>")
    return md, page, data


def _has_mat(m):
    try:
        get_material(m)
        return True
    except KeyError:
        return False


def write(outdir, quick=False, demo_params=None, progress=print):
    os.makedirs(outdir, exist_ok=True)
    md, page, data = build(quick, demo_params, progress)
    paths = {"md": os.path.join(outdir, "hx4_report.md"), "html": os.path.join(outdir, "hx4_report.html"),
             "json": os.path.join(outdir, "hx4_results.json")}
    with open(paths["md"], "w") as fh:
        fh.write(md)
    with open(paths["html"], "w") as fh:
        fh.write(page)
    with open(paths["json"], "w") as fh:
        json.dump(data, fh, indent=1, default=_json_default)
    return paths


def _json_default(o):
    if hasattr(o, "__dict__"):
        return {k: v for k, v in o.__dict__.items() if not callable(v)}
    return str(o)
