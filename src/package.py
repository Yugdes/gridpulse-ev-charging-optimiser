"""Builds submission/ and EROH_R2_Submission.zip in a tidy layout:
  README.txt      one-page guide with headline numbers (from results/summary.json)
  1_Report/       report PDF + LaTeX source and figures
  2_Dashboard/    offline dashboard (double-click to open)
  3_Code/         everything needed to rerun: python run_all.py
The venv, caches and parquet files are excluded."""
import json, os, shutil, sys, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STAGE = os.path.join(ROOT, "submission")
ZIP = os.path.join(ROOT, "EROH_R2_Submission.zip")
CODE = ["run_all.py", "README.md", "requirements.txt", "src", "tests", "docs/MODEL.md", "docs/PARAMETERS.md",
        "data/sample_2wk.csv", "data/weather_source.json", "data/weather", "results"]
EXCLUDED = set()
IGNORE = shutil.ignore_patterns("__pycache__", ".pytest_cache", "*.parquet", "*.pyc", "*_log.txt", "report_tex.py")


def _copy(src, dst):
    if os.path.isdir(src): shutil.copytree(src, dst, ignore=IGNORE)
    elif os.path.exists(src):
        os.makedirs(os.path.dirname(dst), exist_ok=True); shutil.copy2(src, dst)


def readme_txt():
    s = json.load(open(os.path.join(ROOT, "results", "summary.json")))
    B, A = s["baseline"], s["ai"]
    pay = s["economics"][0]["payback_months"]
    return f"""GridPulse - EROH Round 2 submission (Yug Mitulkumar Desai)

Start here:
  1_Report/GridPulse_Report.pdf        the full report (LaTeX source and figures in 1_Report/latex_source/).
  2_Dashboard/GridPulse_Dashboard.html interactive dashboard. Double-click to open in any browser, works offline.
  3_Code/                              all code and results. To rerun everything: pip install -r requirements.txt, then python run_all.py

Headline results (2025 test year, simulated data calibrated to the case, forecasts not hindsight):
  Service reliability        {B['reliability_pct']:.1f}% today  ->  {A['reliability_pct']:.1f}% with GridPulse   (target 89.7%)
  Storage/conversion losses  {B['loss_pct']:.2f}% today ->  {A['loss_pct']:.2f}% with GridPulse  (target 8%)
  Lowest city EBITDA margin  {B['min_cluster_margin_pct']:.1f}% today  ->  {A['min_cluster_margin_pct']:.1f}% with GridPulse   (target above 12%)
  Network EBITDA             Rs {B['ebitda_cr']:,.0f} crore -> Rs {A['ebitda_cr']:,.0f} crore a year (payback {pay:.1f} months)

All operating data (demand, swaps, renewables, IEX prices, battery health) is simulated by our code.
Hourly weather for the five cities is real (Open-Meteo archive, 2021-2025).
"""


def main():
    if os.path.exists(STAGE): shutil.rmtree(STAGE)
    rep = os.path.join(ROOT, "deliverables", "report_latex")
    _copy(os.path.join(ROOT, "deliverables", "EROH_R2_GridPulse_Report.pdf"), os.path.join(STAGE, "1_Report", "GridPulse_Report.pdf"))
    _copy(os.path.join(rep, "GridPulse_Report.tex"), os.path.join(STAGE, "1_Report", "latex_source", "GridPulse_Report.tex"))
    _copy(os.path.join(rep, "figures"), os.path.join(STAGE, "1_Report", "latex_source", "figures"))
    _copy(os.path.join(ROOT, "deliverables", "dashboard", "GridPulse_dashboard.html"),
          os.path.join(STAGE, "2_Dashboard", "GridPulse_Dashboard.html"))
    for rel in CODE:
        _copy(os.path.join(ROOT, rel), os.path.join(STAGE, "3_Code", rel))
    open(os.path.join(STAGE, "README.txt"), "w", encoding="utf-8").write(readme_txt())
    if os.path.exists(ZIP): os.remove(ZIP)
    names = []
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED) as z:
        for dp, _, fs in os.walk(STAGE):
            for fn in fs:
                p = os.path.join(dp, fn); arc = os.path.relpath(p, STAGE)
                z.write(p, os.path.join("EROH_R2_Submission", arc)); names.append(arc)
    bad = [n for n in names if os.path.basename(n) in EXCLUDED or n.endswith((".parquet", ".pyc"))
           or ".venv" in n or ".git" in n]
    for n in sorted(names): print("  ", n)
    size = os.path.getsize(ZIP) / 1e6
    print(f"{len(names)} files, {size:.1f} MB, excluded-file check: {'OK' if not bad else bad}")
    assert not bad and size < 50
    return ZIP, size


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
