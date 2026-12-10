"""Builds deliverables/EROH_R2_GridPulse_Report.pdf from results/summary.json (reportlab + matplotlib)."""
import json, os, re
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Image, Table, TableStyle, PageBreak, KeepTogether)
from . import params as P, texts

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIG = os.path.join(ROOT, "results", "figures")
C = dict(ai="#0F7B7A", base="#9AA4AE", sun="#E2A31B", re="#3E9B5A", iex="#2F6DB5", disc="#7B6BA8", short="#C2453B",
         ink="#17222E", rule="#D5DCDF")
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": "#5C6773", "axes.titlesize": 10, "axes.titleweight": "bold"})


def _save(fig, name):
    os.makedirs(FIG, exist_ok=True)
    p = os.path.join(FIG, name); fig.savefig(p, dpi=160, bbox_inches="tight"); plt.close(fig); return p


def fig_arch():
    fig, ax = plt.subplots(figsize=(9, 3.6)); ax.axis("off"); ax.set_xlim(0, 10); ax.set_ylim(0, 4)
    boxes = [(0.1, 2.4, "Data in (hourly)", "weather, demand logs, swaps,\nIEX prices, RE output,\nbattery health"),
             (2.6, 2.4, "1. Forecast", "quantile LightGBM per city:\nP10 / P50 / P90 demand,\nRE and IEX price"),
             (5.1, 2.4, "2. Plan (day-ahead)", "one LP per city (HiGHS):\nbids, battery, packs,\ntariffs, fleet shifts"),
             (7.6, 2.4, "3. Correct (hourly)", "real-time rules:\nprotect packs, use battery,\nDISCOM top-up"),
             (5.1, 0.2, "Outputs", "IEX limit bids by 10:00,\nprice signals to fleet apps,\ncharger and rack setpoints"),
             (7.6, 0.2, "Fallback", "if a solve fails or data is\nmissing, the city runs\ntoday's rules for the day")]
    for x, y, t, b in boxes:
        ax.add_patch(FancyBboxPatch((x, y), 2.2, 1.45, boxstyle="round,pad=0.04", fc="#EEF5F5", ec=C["ai"], lw=1.2))
        ax.text(x + 1.1, y + 1.18, t, ha="center", va="center", weight="bold", fontsize=9.5, color=C["ink"])
        ax.text(x + 1.1, y + 0.55, b, ha="center", va="center", fontsize=8, color="#33414E")
    for x0, x1 in [(2.3, 2.6), (4.8, 5.1), (7.3, 7.6)]:
        ax.annotate("", xy=(x1, 3.1), xytext=(x0, 3.1), arrowprops=dict(arrowstyle="->", color=C["ink"], lw=1.4))
    ax.annotate("", xy=(6.2, 1.65), xytext=(6.2, 2.4), arrowprops=dict(arrowstyle="->", color=C["ink"], lw=1.4))
    ax.annotate("", xy=(8.7, 1.65), xytext=(8.7, 2.4), arrowprops=dict(arrowstyle="<->", color=C["short"], lw=1.2))
    ax.annotate("actuals feed back into tomorrow's forecast", xy=(1.2, 2.4), xytext=(1.2, 0.8), ha="center", fontsize=8,
                color="#5C6773", arrowprops=dict(arrowstyle="->", color="#5C6773", lw=1))
    return _save(fig, "architecture.png")


def fig_clusters(s):
    b, a = pd.DataFrame(s["baseline_clusters"]), pd.DataFrame(s["ai_clusters"])
    fig, axs = plt.subplots(1, 3, figsize=(10, 3.0))
    x = np.arange(5); w = 0.38
    for ax, col, title, tgt in [(axs[0], "reliability_pct", "Reliability (%)", 89.7), (axs[1], "loss_pct", "Losses (%)", 8.0),
                                (axs[2], "ebitda_margin_pct", "EBITDA margin (%)", 12.0)]:
        ax.bar(x - w / 2, b[col], w, color=C["base"], label="Today's rules")
        ax.bar(x + w / 2, a[col], w, color=C["ai"], label="GridPulse")
        ax.axhline(tgt, color=C["short"], ls="--", lw=1); ax.set_xticks(x, P.KEYS); ax.set_title(title)
        lo = min(b[col].min(), a[col].min(), tgt)
        ax.set_ylim(lo * 0.85 if col != "ebitda_margin_pct" else 0, max(b[col].max(), a[col].max(), tgt) * 1.08)
    axs[0].legend(frameon=False, fontsize=8, loc="lower left")
    fig.text(0.5, -0.03, "Dashed red line = executive target", ha="center", fontsize=8, color="#5C6773")
    return _save(fig, "clusters.png")


def fig_losses(s):
    keys = [("l_dist_pct", "Distribution"), ("l_dc_pct", "DC charger"), ("l_pack_pct", "Pack charging"),
            ("l_standby_pct", "Idle pack standby"), ("l_bess_pct", "Battery round trip")]
    cols = [C["base"], C["iex"], C["sun"], C["disc"], C["re"]]
    fig, ax = plt.subplots(figsize=(7, 2.3))
    for i, (pol, lab) in enumerate([("baseline", "Today's rules"), ("ai", "GridPulse")]):
        left = 0
        for (k, n), c in zip(keys, cols):
            v = s[pol][k]; ax.barh(i, v, left=left, color=c, label=n if i == 0 else None); left += v
        ax.text(left + 0.1, i, f"{left:.2f}%", va="center", fontsize=9, weight="bold")
    ax.set_yticks([0, 1], ["Today's rules", "GridPulse"]); ax.invert_yaxis(); ax.set_xlabel("% of energy drawn")
    ax.axvline(8, color=C["short"], ls="--", lw=1); ax.legend(ncol=5, fontsize=7.5, frameon=False, loc="upper center",
                                                              bbox_to_anchor=(0.5, -0.32))
    return _save(fig, "losses.png")


def fig_week(series, pol, title, name, cl=0):
    d = series[pol]; n = 168; o = 168      # May week
    t = pd.to_datetime(d["time"][o:o + n])
    fig, ax = plt.subplots(figsize=(10, 2.6))
    stack = [np.array(d[k][cl][o:o + n]) for k in ("re_use", "iex", "disc", "bd")]
    ax.stackplot(t, *stack, colors=[C["re"], C["iex"], C["disc"], C["sun"]],
                 labels=["Renewable", "IEX day-ahead", "DISCOM", "Battery discharge"], lw=0)
    ax.plot(t, d["demand"][cl][o:o + n], color=C["ink"], lw=1, ls=":", label="Demand")
    ax.set_ylabel("MWh per hour"); ax.set_title(title); ax.legend(ncol=5, fontsize=7.5, frameon=False, loc="upper left")
    return _save(fig, name)


def fig_levers(s):
    lv = pd.DataFrame(s["levers"])
    names = {"forecast": "Forecasting", "storage": "Storage scheduling", "pricing": "Pricing and fleet shifts",
             "bidding": "IEX bidding"}
    fig, axs = plt.subplots(1, 2, figsize=(9, 2.4))
    axs[0].barh([names[x] for x in lv.lever], lv.reliability_pts, color=C["ai"]); axs[0].set_title("Reliability points lost if lever is removed")
    axs[1].barh([names[x] for x in lv.lever], lv.ebitda_cr, color=C["sun"]); axs[1].set_title("EBITDA lost if removed (Rs crore/yr)")
    axs[1].set_yticks([])
    for ax in axs: ax.invert_yaxis()
    return _save(fig, "levers.png")


def fig_stress(s):
    st = pd.DataFrame(s["stress"]); lab = [re.sub(r" \(.*", "", x) for x in st.scenario]
    fig, axs = plt.subplots(1, 2, figsize=(10, 2.8)); y = np.arange(len(st)); h = 0.38
    for ax, k, t in [(axs[0], "reliability", "Reliability (%)"), (axs[1], "min_cluster_margin", "Lowest cluster EBITDA margin (%)")]:
        ax.barh(y - h / 2, st[f"baseline_{k}"], h, color=C["base"], label="Today's rules")
        ax.barh(y + h / 2, st[f"ai_{k}"], h, color=C["ai"], label="GridPulse"); ax.set_title(t)
        ax.set_yticks(y, lab if ax is axs[0] else [""] * len(y)); ax.invert_yaxis()
    axs[1].axvline(12, color=C["short"], ls="--", lw=1); axs[0].legend(fontsize=7.5, frameon=False, loc="lower left")
    return _save(fig, "stress.png")


def fig_scaling(s):
    sc = pd.DataFrame(s["scaling"])
    fig, ax = plt.subplots(figsize=(5, 2.4))
    ax.plot(sc.nodes, sc.sec_per_planning_day, "o-", color=C["ai"])
    for _, r in sc.iterrows(): ax.annotate(f"{r.network_x:.0f}x", (r.nodes, r.sec_per_planning_day), textcoords="offset points", xytext=(4, 4), fontsize=8)
    ax.set_xlabel("city nodes planned"); ax.set_ylabel("seconds per planning day"); ax.set_title("Solve time grows linearly")
    return _save(fig, "scaling.png")


def _tbl(rows, widths, head=True, fs=8):
    t = Table(rows, colWidths=widths, repeatRows=1 if head else 0)
    st = [("FONT", (0, 0), (-1, -1), "Helvetica", fs), ("VALIGN", (0, 0), (-1, -1), "TOP"),
          ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor(C["rule"])),
          ("ALIGN", (1, 0), (-1, -1), "RIGHT")]
    if head: st += [("FONT", (0, 0), (-1, 0), "Helvetica-Bold", fs), ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#33414E"))]
    t.setStyle(TableStyle(st)); return t


def params_rows(sty):
    lines = open(os.path.join(ROOT, "docs", "PARAMETERS.md"), encoding="utf-8").read().splitlines()
    rows = [l.strip("|").split("|") for l in lines if l.startswith("|") and not l.startswith("|---")]
    return [[Paragraph(c.strip().replace("&", "&amp;"), sty) for c in r] for r in rows]


def build(s):
    series = json.load(open(os.path.join(ROOT, "results", "dashboard_series.json")))
    figs = dict(arch=fig_arch(), clusters=fig_clusters(s), losses=fig_losses(s), levers=fig_levers(s),
                stress=fig_stress(s), scaling=fig_scaling(s),
                wk_base=fig_week(series, "baseline", "Delhi NCR, week from 1 May 2025, today's rules", "week_base.png"),
                wk_ai=fig_week(series, "ai", "Delhi NCR, same week, GridPulse", "week_ai.png"))
    ss = getSampleStyleSheet()
    body = ParagraphStyle("b", parent=ss["BodyText"], fontName="Helvetica", fontSize=9.6, leading=13.6, spaceAfter=5)
    small = ParagraphStyle("s", parent=body, fontSize=7.4, leading=9.2, spaceAfter=0)
    h1 = ParagraphStyle("h1", parent=ss["Heading1"], fontName="Helvetica-Bold", fontSize=15, textColor=colors.HexColor(C["ink"]), spaceBefore=6, spaceAfter=6)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontName="Helvetica-Bold", fontSize=11, textColor=colors.HexColor(C["ai"]), spaceBefore=6, spaceAfter=3)
    title = ParagraphStyle("t", parent=h1, fontSize=22, leading=26)
    note = ParagraphStyle("n", parent=body, fontSize=8.6, leading=11.5, textColor=colors.HexColor("#5C6773"),
                          borderColor=colors.HexColor(C["sun"]), borderWidth=0, leftIndent=6)
    W = 17.5 * cm
    sec = texts.report_sections(s)
    story = []

    def para_list(key):
        for p in sec[key]:
            if p.startswith("## "): story.append(Paragraph(p[3:], h2))
            elif p.startswith("- "): story.append(Paragraph("&bull; " + p[2:], body))
            else: story.append(Paragraph(p, body))

    def img(path, w=W):
        from reportlab.lib.utils import ImageReader
        iw, ih = ImageReader(path).getSize(); story.append(Image(path, width=w, height=w * ih / iw)); story.append(Spacer(1, 4))

    story += [Paragraph("GridPulse", title),
              Paragraph("An AI decision framework for energy allocation, storage and pricing across a 1,200 MW EV charging and battery-swap network", h2),
              Paragraph("EROH Round 2 case study submission", body),
              Paragraph(sec["sim_note"], note), Spacer(1, 6)]
    story.append(Paragraph("1. Summary", h1)); para_list("summary")
    k = s
    kt = [["Metric", "Today (simulated baseline)", "GridPulse (software only)", "Target"],
          ["Service reliability", f"{k['baseline']['reliability_pct']:.1f}%", f"{k['ai']['reliability_pct']:.1f}%", "89.7%"],
          ["Storage and conversion losses", f"{k['baseline']['loss_pct']:.2f}%", f"{k['ai']['loss_pct']:.2f}%", "8.0%"],
          ["Lowest cluster EBITDA margin", f"{k['baseline']['min_cluster_margin_pct']:.1f}%", f"{k['ai']['min_cluster_margin_pct']:.1f}%", "above 12%"],
          ["Network EBITDA (Rs crore/yr)", f"{k['baseline']['ebitda_cr']:,.0f}", f"{k['ai']['ebitda_cr']:,.0f}", "-"]]
    story += [_tbl(kt, [5.5 * cm, 4.2 * cm, 4.2 * cm, 3.4 * cm], fs=9), Spacer(1, 8)]
    story.append(PageBreak())
    story.append(Paragraph("2. The problem in numbers", h1)); para_list("problem")
    story.append(Paragraph("3. How GridPulse works", h1)); img(figs["arch"]); para_list("how")
    story.append(Paragraph("4. The maths model", h1)); para_list("model")
    story.append(Paragraph("5. Assumptions and sources", h1)); para_list("assumptions")
    story.append(_tbl(params_rows(small), [4.0 * cm, 3.0 * cm, 2.2 * cm, 8.3 * cm], fs=7.4))
    story.append(PageBreak())
    story.append(Paragraph("6. Results for the 2025 test year", h1)); para_list("results")
    img(figs["clusters"])
    cb, ca = pd.DataFrame(s["baseline_clusters"]), pd.DataFrame(s["ai_clusters"])
    rows = [["Cluster", "Reliability", "", "Losses", "", "EBITDA margin", "", "Swap fill", ""],
            ["", "today", "AI", "today", "AI", "today", "AI", "today", "AI"]]
    for i, n in enumerate(P.CLUSTERS):
        b, a = cb.iloc[i], ca.iloc[i]
        rows.append([n, f"{b.reliability_pct:.1f}", f"{a.reliability_pct:.1f}", f"{b.loss_pct:.2f}", f"{a.loss_pct:.2f}",
                     f"{b.ebitda_margin_pct:.1f}", f"{a.ebitda_margin_pct:.1f}", f"{b.swap_fill_pct:.1f}", f"{a.swap_fill_pct:.1f}"])
    story += [_tbl(rows, [3.3 * cm] + [1.78 * cm] * 8), Spacer(1, 6)]
    para_list("results2"); img(figs["losses"], 14 * cm)
    img(figs["wk_base"]); img(figs["wk_ai"]); para_list("week")
    story.append(Paragraph("What each lever is worth", h2)); img(figs["levers"]); para_list("levers")
    fe = pd.DataFrame(s["forecast_errors"])
    fe_rows = [["Target", "LightGBM WAPE %", "Seasonal-naive WAPE %", "P10-P90 coverage %"]]
    names = {"d_retail": "Retail DC demand", "d_ride": "Ride-hailing demand", "d_logistics": "Logistics demand",
             "d_swap": "Swap demand", "cf_solar": "Solar output", "cf_wind": "Wind output", "iex": "IEX price"}
    for tgt, g in fe.groupby("target", sort=False):
        fe_rows.append([names[tgt], f"{g.wape_lgbm.mean():.1f} ({g.wape_lgbm.min():.1f}-{g.wape_lgbm.max():.1f})",
                        f"{g.wape_naive.mean():.1f}", f"{g.p10_p90_coverage.mean():.0f}"])
    story.append(Paragraph("Forecast accuracy on 2025 (trained on 2021-2024)", h2)); para_list("forecast")
    story += [_tbl(fe_rows, [4.5 * cm, 4.5 * cm, 4.3 * cm, 4.2 * cm]), Spacer(1, 6)]
    story.append(PageBreak())
    story.append(Paragraph("7. Stress tests", h1)); para_list("stress"); img(figs["stress"])
    st = pd.DataFrame(s["stress"])
    rows = [["Scenario (14 days)", "Reliability today / AI", "Losses today / AI", "Lowest cluster margin today / AI"]]
    for _, r in st.iterrows():
        rows.append([Paragraph(r.scenario, small), f"{r.baseline_reliability:.1f} / {r.ai_reliability:.1f}",
                     f"{r.baseline_loss:.2f} / {r.ai_loss:.2f}", f"{r.baseline_min_cluster_margin:.1f} / {r.ai_min_cluster_margin:.1f}"])
    story += [_tbl(rows, [6.5 * cm, 3.6 * cm, 3.4 * cm, 4.0 * cm]), Spacer(1, 6)]; para_list("stress2")
    story.append(Paragraph("8. Scaling", h1)); para_list("scaling"); img(figs["scaling"], 9 * cm)
    story.append(PageBreak())
    story.append(Paragraph("9. Economics", h1)); para_list("econ")
    ec = pd.DataFrame(s["economics"])
    rows = [["Case", "Net benefit (Rs cr/yr)", "Capex (Rs cr)", "Payback (months)", "5-year NPV at 11% (Rs cr)"]]
    for _, r in ec.iterrows():
        rows.append([r.case, f"{r.annual_net_benefit_cr:,.0f}", f"{r.capex_cr:,.0f}", f"{r.payback_months:.1f}", f"{r.npv_5yr_cr:,.0f}"])
    story += [_tbl(rows, [5.6 * cm, 3.2 * cm, 2.4 * cm, 2.6 * cm, 3.7 * cm]), Spacer(1, 6)]
    para_list("econ2")
    up = pd.DataFrame(s["upgrades"])
    rows = [["Option", "Reliability %", "Losses %", "Lowest margin %", "Asset capex (Rs cr)", "Extra EBITDA vs AI (Rs cr/yr)"]]
    for _, r in up.iterrows():
        rows.append([r.option, f"{r.reliability_pct:.1f}", f"{r.loss_pct:.2f}", f"{r.min_cluster_margin_pct:.1f}",
                     f"{r.asset_capex_cr:,.0f}", f"{r.extra_ebitda_vs_ai_cr:,.0f}"])
    story += [_tbl(rows, [5.0 * cm, 2.1 * cm, 1.9 * cm, 2.4 * cm, 2.7 * cm, 3.4 * cm]), Spacer(1, 6)]
    para_list("econ3")
    story.append(Paragraph("10. Rollout plan", h1)); para_list("rollout")
    story.append(Paragraph("11. Risks and fallbacks", h1)); para_list("risks")
    story.append(Paragraph("12. Limitations", h1)); para_list("limits")
    story.append(Paragraph("13. References", h1)); para_list("refs")

    def footer(canvas, doc):
        canvas.saveState(); canvas.setFont("Helvetica", 7.5); canvas.setFillColor(colors.HexColor("#5C6773"))
        canvas.drawString(2 * cm, 1.2 * cm, "GridPulse | EROH Round 2 | all operating data simulated, weather real (Open-Meteo)")
        canvas.drawRightString(19 * cm, 1.2 * cm, f"page {doc.page}"); canvas.restoreState()

    out = os.path.join(ROOT, "deliverables", "EROH_R2_GridPulse_Report.pdf")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=1.75 * cm, rightMargin=1.75 * cm, topMargin=1.6 * cm,
                            bottomMargin=1.8 * cm, title="GridPulse - EROH Round 2", author="EROH R2 team")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return out
