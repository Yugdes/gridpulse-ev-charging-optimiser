"""LaTeX version of the report, built from results/summary.json and compiled with pdflatex.
Falls back to the reportlab PDF (src/report.py) if no LaTeX install is found."""
import os, re, shutil, subprocess
import pandas as pd
from . import params as P, texts

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "deliverables", "report_latex")
AUTHOR = "Yug Mitulkumar Desai"


def esc(t):
    t = t.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&bull; ", "")
    t = t.replace("\\", r"\textbackslash{}")
    for a, b in [("&", r"\&"), ("%", r"\%"), ("$", r"\$"), ("#", r"\#"), ("_", r"\_"), ("{", r"\{"), ("}", r"\}"),
                 ("~", r"\textasciitilde{}"), ("^", r"\^{}")]:
        t = t.replace(a, b)
    t = t.replace(r"\textbackslash\{\}", r"\textbackslash{}")
    t = t.replace("<=", r"$\le$").replace(">=", r"$\ge$").replace("+/-", r"$\pm$").replace("±", r"$\pm$")
    t = t.replace(" x ", r" $\times$ ").replace("degC", r"$^\circ$C")
    return t


def block(lines):
    out, in_list = [], False
    for p in lines:
        if p.startswith("- "):
            if not in_list: out.append(r"\begin{itemize}"); in_list = True
            out.append(r"\item " + esc(p[2:]))
            continue
        if in_list: out.append(r"\end{itemize}"); in_list = False
        if p.startswith("## "): out.append(r"\subsection*{" + esc(p[3:]) + "}")
        else: out.append(esc(p) + "\n\n")
    if in_list: out.append(r"\end{itemize}")
    return "\n".join(out)


def fig(name, width="\\textwidth", cap=""):
    return (r"\begin{figure}[h!]\centering\includegraphics[width=" + width + "]{figures/" + name + "}"
            + (r"\caption{" + esc(cap) + "}" if cap else "") + r"\end{figure}")


def table(head, rows, spec, size=r"\small"):
    body = "\n".join(" & ".join(r) + r" \\" for r in rows)
    return ("\n\n" + r"\par\medskip\noindent{" + size + r"\begin{tabularx}{\textwidth}{" + spec + r"}\toprule "
            + " & ".join(r"\textbf{" + h + "}" for h in head)
            + r" \\ \midrule " + body + r" \bottomrule\end{tabularx}}\par\medskip" + "\n\n")


MODEL = r"""
\subsection*{Sets and inputs}
Clusters $c \in \mathcal{C}=\{\text{Delhi NCR, Mumbai MMR, Bengaluru, Hyderabad, Chennai}\}$, solved independently (no energy moves between cities).
Hours $t \in \{0,\dots,23\}$ of the next day. Segments $k \in \mathcal{K}=\{\text{retail, ride-hailing, logistics}\}$ for DC charging, plus $s$ for swaps.
Forecast inputs: demand $D_{k,t}$ (P50 $+\,0.3\,$(P90$-$P50) from quantile LightGBM), renewable availability $RE_t$, IEX price $\pi_t$, DISCOM tariff $\tau_t$ (+Rs 1/kWh, 18:00--22:00), posted tariff $p_k$.
Limits: grid connection $G$, DC charger MW $C_{dc}$, swap-rack MW $P_{sw}$, battery $E$ (MWh, nameplate $\times$ SoH) and $P_b=0.5E$, pack stock $E_{pk}$.

\subsection*{Decision variables (per cluster and hour, all $\ge 0$)}
$g^{iex}_t, g^{disc}_t$ (purchases), $r_t$ (renewables used), $b^c_t, b^d_t$ (battery charge and discharge), $soc_t$, $p^f_t, p^s_t$ (pack charging at 1C and 0.5C), $inv_t$ (charged pack energy), $s_{k,t}$ (energy served), $o_{k,t}, i_{k,t}$ (flexible demand shifted out of and into hour $t$). That is 21 variables $\times$ 24 hours = 504 per cluster-day.

\subsection*{Objective}
\begin{equation*}
\min \sum_t \Big[\pi_t g^{iex}_t + \tau_t g^{disc}_t + \delta^{deg} b^d_t - \sum_{k} p_k s_{k,t} - p_s s_{s,t}
+ V\!\sum_{k}\big(D_{k,t}-o_{k,t}+i_{k,t}-s_{k,t}\big) + \phi \sum_k p_k i_{k,t}\Big]
\end{equation*}
with wear cost $\delta^{deg}=$ Rs 2.5/kWh, unserved penalty $V=$ Rs 40/kWh and shift discount $\phi=15\%$. Renewables are take-or-pay, so they carry no marginal cost.

\subsection*{Constraints}
\begin{align*}
&(1-\lambda)(g^{iex}_t+g^{disc}_t+r_t)+b^d_t = b^c_t+p^f_t+p^s_t+\textstyle\sum_{k} s_{k,t}/\eta_{dc} && \text{energy balance, } \lambda=1.5\%,\ \eta_{dc}=0.94\\
&g^{iex}_t+g^{disc}_t+r_t \le G,\qquad r_t \le RE_t && \text{grid limit, curtailment}\\
&\textstyle\sum_{k} s_{k,t}/\eta_{dc} \le 0.95\,C_{dc},\qquad p^f_t+p^s_t \le 0.95\,P_{sw} && \text{5\% reserve on chargers}\\
&soc_t=(1-a)\,soc_{t-1}+\eta_c b^c_t-b^d_t/\eta_d,\quad 0.05E\le soc_t\le E && \eta_c\eta_d=0.85\\
&inv_t=(1-\sigma)\,inv_{t-1}+\eta_f p^f_t+\eta_s p^s_t-s_{s,t},\quad 0.05E_{pk}\le inv_t\le E_{pk} && \text{pack stock, 5\% reserve}\\
&p^f_t+2p^s_t \le E_{pk}-inv_{t-1} && \text{C-rate on empty packs}\\
&s_{k,t}\le D_{k,t}-o_{k,t}+i_{k,t},\quad o_{k,t}\le f_k D_{k,t},\quad \textstyle\sum_t i_{k,t}=\sum_t o_{k,t} && \text{service and shifting}\\
&soc_{23}\ge \min(soc_0,0.5E),\qquad inv_{23}\ge\min(inv_0,0.6E_{pk}) && \text{no borrowing from tomorrow}
\end{align*}
Flexible shares $f_k$: retail 5\%, ride-hailing 25\%, logistics 35\%, swaps 15\%. Pack standby $\sigma=0.4\%$ per hour; $\eta_s=0.95$; $\eta_f$ is calibrated.

\subsection*{Pricing and bidding rules}
The daily tariff is $p_{k,d}=p_{k}^{base}\big(1+0.3\,(\bar\pi_d/\bar\pi-1)\big)$, clipped to $\pm20\%$ of the previous day. Demand responds with elasticities of $-0.3$ (retail), $-0.5$ (ride-hailing), $-0.4$ (logistics) and $-0.2$ (swaps).
IEX volumes are limit-price bids at the DISCOM tariff. Uncleared volume comes from the DISCOM, and unused cleared volume is settled at 50\%.

\subsection*{Hourly correction}
When supply falls short, the controller stops battery charging, then discharges the battery beyond plan, then delays packs not needed in the next 3 hours (P90), then cuts DC sessions.
It tops packs up to the P90 swap need for the next 3 hours, and stores spare solar or IEX energy in the battery.
Battery state of health falls 20\% per 6{,}000 full cycles plus 1\% a year.

\subsection*{Baseline (today's rules) and calibration}
The baseline uses a seasonal-naive forecast, buys 50\% of net load on IEX as a price-taker, charges the battery 10:00--16:00 and discharges it 18:00--22:00, charges every returned pack at 1C immediately, and keeps flat tariffs.
Three parameters are fitted to the baseline and then frozen: the grid limit (to 78\% reliability), the 1C pack efficiency (to 10\% losses) and fixed opex (to a 12.5\% network margin).
"""


def build(s):
    f = texts.facts(s)
    sec = texts.report_sections(s)
    os.makedirs(os.path.join(OUT, "figures"), exist_ok=True)
    src_fig = os.path.join(ROOT, "results", "figures")
    for fn in os.listdir(src_fig):
        shutil.copy2(os.path.join(src_fig, fn), os.path.join(OUT, "figures", fn))
    B, A = s["baseline"], s["ai"]
    cb, ca = pd.DataFrame(s["baseline_clusters"]), pd.DataFrame(s["ai_clusters"])
    kpi = table(["Metric", "Today (baseline)", "GridPulse", "Target"], [
        ["Service reliability", f"{B['reliability_pct']:.1f}\\%", f"\\textbf{{{A['reliability_pct']:.1f}\\%}}", "89.7\\%"],
        ["Storage and conversion losses", f"{B['loss_pct']:.2f}\\%", f"\\textbf{{{A['loss_pct']:.2f}\\%}}", "8.0\\%"],
        ["Lowest cluster EBITDA margin", f"{B['min_cluster_margin_pct']:.1f}\\%", f"\\textbf{{{A['min_cluster_margin_pct']:.1f}\\%}}", "above 12\\%"],
        ["Network EBITDA (Rs crore/yr)", f"{B['ebitda_cr']:,.0f}", f"\\textbf{{{A['ebitda_cr']:,.0f}}}", "--"]],
        "Xrrr", r"\normalsize")
    cl_rows = []
    for i, n in enumerate(P.CLUSTERS):
        b, a = cb.iloc[i], ca.iloc[i]
        cl_rows.append([n, f"{b.reliability_pct:.1f}", f"{a.reliability_pct:.1f}", f"{b.loss_pct:.2f}", f"{a.loss_pct:.2f}",
                        f"{b.ebitda_margin_pct:.1f}", f"{a.ebitda_margin_pct:.1f}", f"{b.swap_fill_pct:.1f}", f"{a.swap_fill_pct:.1f}"])
    cl_tbl = table(["Cluster", "Rel. today", "Rel. AI", "Loss today", "Loss AI", "Margin today", "Margin AI", "Swap fill today", "Swap fill AI"],
                   cl_rows, "X" + "r" * 8, r"\footnotesize")
    fe = pd.DataFrame(s["forecast_errors"])
    names = {"d_retail": "Retail DC demand", "d_ride": "Ride-hailing demand", "d_logistics": "Logistics demand",
             "d_swap": "Swap demand", "cf_solar": "Solar output", "cf_wind": "Wind output", "iex": "IEX price"}
    fe_rows = [[names[t], f"{g.wape_lgbm.mean():.1f} ({g.wape_lgbm.min():.1f}--{g.wape_lgbm.max():.1f})",
                f"{g.wape_naive.mean():.1f}", f"{g.p10_p90_coverage.mean():.0f}"] for t, g in fe.groupby("target", sort=False)]
    fe_tbl = table(["Target", "LightGBM WAPE \\%", "Seasonal-naive WAPE \\%", "P10--P90 coverage \\%"], fe_rows, "Xrrr")
    st = pd.DataFrame(s["stress"])
    st_tbl = table(["Scenario (14 days)", "Reliability today / AI", "Losses today / AI", "Lowest margin today / AI"],
                   [[esc(r.scenario), f"{r.baseline_reliability:.1f} / {r.ai_reliability:.1f}", f"{r.baseline_loss:.2f} / {r.ai_loss:.2f}",
                     f"{r.baseline_min_cluster_margin:.1f} / {r.ai_min_cluster_margin:.1f}"] for r in st.itertuples()],
                   r">{\raggedright\arraybackslash}Xrrr", r"\footnotesize")
    sc = pd.DataFrame(s["scaling"])
    sc_tbl = table(["Network size", "City nodes", "Seconds per planning day", "Minutes per year (serial)"],
                   [[f"{r.network_x:.0f}x", f"{r.nodes:.0f}", f"{r.sec_per_planning_day:.3f}", f"{r.min_per_year_serial:.2f}"] for r in sc.itertuples()], "Xrrr")
    ec = pd.DataFrame(s["economics"])
    ec_tbl = table(["Case", "Net benefit (Rs cr/yr)", "Capex (Rs cr)", "Payback (months)", "5-yr NPV (Rs cr)"],
                   [[esc(r.case), f"{r.annual_net_benefit_cr:,.0f}", f"{r.capex_cr:,.0f}", f"{r.payback_months:.1f}", f"{r.npv_5yr_cr:,.0f}"] for r in ec.itertuples()], "Xrrrr")
    up = pd.DataFrame(s["upgrades"])
    up_tbl = table(["Option", "Reliability \\%", "Losses \\%", "Lowest margin \\%", "Asset capex (Rs cr)"],
                   [[esc(r.option), f"{r.reliability_pct:.1f}", f"{r.loss_pct:.2f}", f"{r.min_cluster_margin_pct:.1f}", f"{r.asset_capex_cr:,.0f}"] for r in up.itertuples()], "Xrrrr", r"\footnotesize")
    lines = open(os.path.join(ROOT, "docs", "PARAMETERS.md"), encoding="utf-8").read().splitlines()
    prow = [[esc(c.strip()) for c in l.strip("|").split("|")] for l in lines if l.startswith("|") and not l.startswith("|---")]
    par_tbl = (r"{\scriptsize\begin{longtable}{>{\raggedright\arraybackslash}p{3.4cm}>{\raggedright\arraybackslash}p{3.2cm}>{\raggedright\arraybackslash}p{2.0cm}>{\raggedright\arraybackslash}p{7.0cm}}\toprule "
               + " & ".join(r"\textbf{" + h + "}" for h in prow[0]) + r" \\ \midrule\endhead "
               + "\n".join(" & ".join(r) + r" \\" for r in prow[1:]) + r" \bottomrule\end{longtable}}")

    tex = r"""\documentclass[11pt,a4paper]{article}
\usepackage[T1]{fontenc}\usepackage{lmodern}\usepackage[scaled=0.95]{helvet}\renewcommand{\familydefault}{\sfdefault}
\usepackage[margin=2.1cm,top=2.2cm,bottom=2.2cm]{geometry}
\usepackage{xcolor,graphicx,booktabs,tabularx,longtable,amsmath,amssymb,enumitem,fancyhdr,titlesec,array}
\usepackage[hidelinks]{hyperref}
\definecolor{teal}{HTML}{0F7B7A}\definecolor{ink}{HTML}{17222E}\definecolor{amber}{HTML}{E2A31B}\definecolor{mute}{HTML}{5C6773}\definecolor{tint}{HTML}{EAF4F3}
\color{ink}
\titleformat{\section}{\Large\bfseries\color{teal}}{\thesection}{0.8em}{}[{\color{amber}\titlerule[1.2pt]}]
\titleformat{\subsection}{\large\bfseries\color{ink}}{\thesubsection}{0.6em}{}
\titleformat*{\subsection}{\large\bfseries\color{teal}}
\titlespacing*{\section}{0pt}{14pt}{8pt}
\setlist{itemsep=2pt,topsep=3pt,leftmargin=1.4em}\setlist[itemize]{label={\color{amber}\textbullet}}
\setlength{\parindent}{0pt}\setlength{\parskip}{5pt}\renewcommand{\arraystretch}{1.18}
\pagestyle{fancy}\fancyhf{}\renewcommand{\headrulewidth}{0pt}
\fancyfoot[L]{\footnotesize\color{mute} GridPulse \textbar{} EROH Round 2 \textbar{} """ + AUTHOR + r"""}\fancyfoot[R]{\footnotesize\color{mute}\thepage}
\begin{document}
\begin{titlepage}
\newgeometry{margin=0cm}\setlength{\fboxsep}{0pt}
\noindent\colorbox{teal}{\begin{minipage}[t][9.5cm][c]{\paperwidth}\hspace*{2.2cm}\begin{minipage}{15.5cm}\color{white}
{\fontsize{44}{48}\selectfont\bfseries GridPulse}\\[10pt]
{\Large One plan a day for every hub, battery and bid}\\[18pt]
{\large An AI decision framework for real-time energy allocation, storage optimisation and dynamic bidding and pricing across a 1,200 MW EV charging and battery-swap network}
\end{minipage}\end{minipage}}
\noindent\colorbox{amber}{\begin{minipage}[t][0.35cm]{\paperwidth}\mbox{}\end{minipage}}
\vspace{1.4cm}

\hspace*{2.2cm}\begin{minipage}{16.6cm}
{\Large\bfseries """ + AUTHOR + r"""}\\[4pt]
{\color{mute}EROH Round 2, Case Study Challenge \quad\textbar\quad 22 November 2026}

\vspace{1.0cm}
""" + kpi + r"""
\vspace{0.6cm}
\setlength{\fboxsep}{6pt}\colorbox{tint}{\begin{minipage}{16.0cm}\vspace{4pt}\small\textbf{\color{teal}Simulated data.} """ + esc(texts.SIM) + r"""\vspace{4pt}\end{minipage}}
\end{minipage}
\restoregeometry
\end{titlepage}

\tableofcontents
\newpage
\section{Summary}
""" + block(sec["summary"]) + r"""
\section{The problem in numbers}
""" + block(sec["problem"]) + r"""
\section{How GridPulse works}
""" + fig("architecture.png", cap="GridPulse runs a daily forecast, plan and hourly correction loop for each city.") + block(sec["how"]) + r"""
\section{The mathematical model}
""" + MODEL + r"""
\section{Assumptions and sources}
""" + block(sec["assumptions"]) + par_tbl + r"""
\section{Results for the 2025 test year}
""" + block(sec["results"]) + fig("clusters.png", cap="Today's rules vs GridPulse by cluster. The dashed line marks each target.") + cl_tbl + block(sec["results2"]) \
        + fig("losses.png", "0.8\\textwidth", "Where the losses go (% of energy drawn).") + fig("week_base.png") + fig("week_ai.png") + block(sec["week"]) + r"""
\subsection*{What each lever is worth}
""" + fig("levers.png") + block(sec["levers"]) + r"""
\subsection*{Forecast accuracy on 2025 (trained on 2021--2024)}
""" + block(sec["forecast"]) + fe_tbl + r"""
\section{Stress tests}
""" + block(sec["stress"]) + fig("stress.png") + st_tbl + block(sec["stress2"]) + r"""
\section{Scaling}
""" + block(sec["scaling"]) + fig("scaling.png", "0.55\\textwidth") + sc_tbl + r"""
\section{Economics}
""" + block(sec["econ"]) + ec_tbl + block(sec["econ2"]) + up_tbl + block(sec["econ3"]) + r"""
\section{Rollout plan}
""" + block(sec["rollout"]) + r"""
\section{Risks and fallbacks}
""" + block(sec["risks"]) + r"""
\section{Limitations}
""" + block(sec["limits"]) + r"""
\section{References}
""" + block(sec["refs"]) + r"""
\end{document}
"""
    tex = tex.replace("figures/" , "figures/")
    path = os.path.join(OUT, "GridPulse_Report.tex")
    open(path, "w", encoding="utf-8").write(tex)
    pdflatex = shutil.which("pdflatex")
    if not pdflatex:
        return None
    pdf = os.path.join(OUT, "GridPulse_Report.pdf")
    if os.path.exists(pdf): os.remove(pdf)       # never ship a stale PDF if the compile fails
    for _ in range(2):   # second pass fills the table of contents
        subprocess.run([pdflatex, "-interaction=nonstopmode", "-halt-on-error", "GridPulse_Report.tex"], cwd=OUT,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=300)
    pdf = os.path.join(OUT, "GridPulse_Report.pdf")
    if not os.path.exists(pdf):
        return None
    for ext in (".aux", ".log", ".out", ".toc"):
        p = os.path.join(OUT, "GridPulse_Report" + ext)
        if os.path.exists(p): os.remove(p)
    final = os.path.join(ROOT, "deliverables", "EROH_R2_GridPulse_Report.pdf")
    shutil.copy2(pdf, final)
    return final
