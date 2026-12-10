"""One command for everything: python run_all.py
Data -> forecasts -> calibration -> baseline vs AI year -> levers, stress tests, scaling, economics
-> tests -> report PDF, dashboard HTML, descriptions, README numbers. About 10 minutes on a laptop."""
import os, sys, time, subprocess
os.environ.setdefault("LOKY_MAX_CPU_COUNT", "4")
ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
import warnings; warnings.filterwarnings("ignore")
from src import data_gen, forecast, pipeline, report, dashboard, texts
try:
    from src import report_tex   # LaTeX builder, optional
except ImportError:
    report_tex = None


def main():
    t0 = time.time()
    os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
    print("1/6 data (weather cached in data/weather/)")
    df, src = data_gen.build()
    print("   weather source:", set(src.values()))
    print("2/6 forecasts (quantile LightGBM vs seasonal-naive)")
    fc, err = forecast.run(df, os.path.join(ROOT, "results"))
    print("3/6 calibration, simulation, levers, stress tests, scaling, economics")
    summary, series = pipeline.main(df, fc)
    print("4/6 tests")
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", os.path.join(ROOT, "tests")], cwd=ROOT)
    summary_ok = r.returncode == 0
    print("5/6 dashboard and texts")
    print("   ", dashboard.build(summary, series))
    texts.write_all(summary)
    print("6/6 report PDF")
    print("   ", (report_tex and report_tex.build(summary)) or report.build(summary))   # LaTeX if installed, else reportlab
    print(f"done in {(time.time() - t0) / 60:.1f} min; tests {'passed' if summary_ok else 'FAILED'}")


if __name__ == "__main__":
    main()
