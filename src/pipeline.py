"""Runs everything after the data and forecasts exist and writes results/summary.json."""
import json, os, time
import numpy as np, pandas as pd
from . import params as P, simulate as S
from .optimizer import solve_day

RES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "results")


def _bisect(f, lo, hi, target, decreasing, it=14):
    for _ in range(it):
        mid = (lo + hi) / 2
        v = f(mid)
        if (v > target) == decreasing: lo = mid
        else: hi = mid
    return (lo + hi) / 2


def calibrate(df, fc):
    """Demand scale -> baseline reliability 78%; pack standby -> baseline losses 10%;
    fixed opex -> baseline network EBITDA margin 12.5%."""
    sigma, scale = P.PACK_STANDBY, P.DEMAND_SCALE

    def loss_at(eta, A, F, cp):
        P.ETA_PACK_FAST = eta
        return S.run(A, F, cp, "baseline", sigma, 0)["total"]["loss_pct"]

    def rel_at(g):
        P.GRID_LIMIT_FACTOR = g
        return S.run(*S.arrays(df, fc, scale), "baseline", sigma, 0)["total"]["reliability_pct"]
    for _ in range(2):
        P.GRID_LIMIT_FACTOR = _bisect(rel_at, 0.20, 0.70, 78.0, decreasing=False, it=12)
        A, F, cp = S.arrays(df, fc, scale)
        P.ETA_PACK_FAST = _bisect(lambda x: loss_at(x, A, F, cp), 0.75, 0.95, 10.0, decreasing=True, it=12)
    r = S.run(A, F, cp, "baseline", sigma, 0)
    K, mw = r["K"], (cp["Cdc"] + cp["Psw"]).sum()
    rev = K["rev"].sum()
    fixed_total = rev * (1 - P.VAR_OPEX) - K["e_cost"].sum() - K["deg"].sum() - 0.125 * rev   # Rs thousand
    fixed_opex = fixed_total / (mw * 100)                                                  # Rs lakh / MW-yr
    return dict(scale=scale, standby=sigma, eta_pack_fast=P.ETA_PACK_FAST, grid_limit_factor=P.GRID_LIMIT_FACTOR,
                fixed_opex_lakh_per_mw=fixed_opex)


def upgrades(A, F, cp, cal, base_total, ai_total):
    """Asset top-ups on top of the AI layer: where does the next rupee of capex go?"""
    rows = []
    opts = {"AI only (no new assets)": {}, "AI + 25% more swap packs": {"Epk0": 1.25},
            "AI + 50% stationary battery": {"E0": 1.5}, "AI + 3% grid connection": {"G": 1.03},
            "AI + 5% grid connection": {"G": 1.05}, "AI + 10% grid connection": {"G": 1.10}}
    for name, m in opts.items():
        c2 = dict(cp)
        for k, v in m.items(): c2[k] = cp[k] * v
        r = ai_total if not m else S.run(A, F, c2, "ai", cal["standby"], cal["fixed_opex_lakh_per_mw"])["total"]
        capex = (m.get("Epk0", 1) - 1) * cp["Epk0"].sum() * 1e3 * P.PACK_CAPEX_INR_KWH / 1e7 \
            + (m.get("E0", 1) - 1) * cp["E0"].sum() * 1e3 * P.BESS_CAPEX_INR_KWH / 1e7 \
            + (m.get("G", 1) - 1) * cp["G"].sum() * P.GRID_CAPEX_CR_PER_MW
        rows.append({"option": name, "reliability_pct": r["reliability_pct"], "loss_pct": r["loss_pct"],
                     "ebitda_cr": r["ebitda_cr"], "min_cluster_margin_pct": r["min_cluster_margin_pct"],
                     "asset_capex_cr": capex,
                     "extra_ebitda_vs_ai_cr": r["ebitda_cr"] - ai_total["ebitda_cr"]})
        print("  upgrade:", name, round(r["reliability_pct"], 1), round(r["loss_pct"], 2))
    return pd.DataFrame(rows)


def window(A, start, days):
    t = pd.DatetimeIndex(A["time"])
    d0 = int(np.where((t.month == start[0]) & (t.day == start[1]) & (t.hour == 0))[0][0] // 24)
    return list(range(d0, d0 + days))


def stress_tests(A, F, cp, cal):
    H, NC = A["iex"].shape
    hr = pd.DatetimeIndex(A["time"]).hour.values
    one = lambda: np.ones((H, NC))
    out = []
    cfs_part = None
    scen = {
        "Heat wave (+15% demand, +25% IEX, 14 days in May)": ((5, 10), {"D_retail": 1.15, "D_ride": 1.15,
                                                                      "D_logistics": 1.15, "D_swap": 1.15, "iex": 1.25}),
        "Monsoon cloud cover (solar -55%, 14 days in July)": ((7, 1), {"solar": 0.45}),
        "Wind lull (wind -70%, 14 days in August)": ((8, 1), {"wind": 0.30}),
        "IEX price spike to the Rs 10 cap (evenings, x1.6 rest, 14 days in Oct)": ((10, 1), {"spike": True}),
        "Fleet demand surge (+25% ride, logistics, swaps, 14 days in Dec)": ((12, 1), {"D_ride": 1.25, "D_logistics": 1.25,
                                                                                    "D_swap": 1.25}),
    }
    for name, (start, spec) in scen.items():
        days = window(A, start, 14)
        sh = {}
        for k, v in spec.items():
            if k.startswith("D_") or k == "iex":
                sh[k] = np.full((H, NC), v)
        if "solar" in spec or "wind" in spec:
            # rebuild RE with one component scaled
            sol = A["re_solar"] * spec.get("solar", 1); wnd = A["re_wind"] * spec.get("wind", 1)
            sh["re"] = np.divide(sol + wnd, A["re"], out=np.ones((H, NC)), where=A["re"] > 1e-9)
        if spec.get("spike"):
            m = np.full((H, NC), 1.6); m[(hr >= 18) & (hr < 23)] = 100.0   # clipped to the cap in the sim
            sh["iex"] = m
        row = {"scenario": name}
        for pol in ("baseline", "ai"):
            r = S.run(A, F, cp, pol, cal["standby"], cal["fixed_opex_lakh_per_mw"], days=days, shock=sh)["total"]
            row[f"{pol}_reliability"] = r["reliability_pct"]; row[f"{pol}_loss"] = r["loss_pct"]
            row[f"{pol}_margin"] = r["ebitda_margin_pct"]; row[f"{pol}_min_cluster_margin"] = r["min_cluster_margin_pct"]
        out.append(row)
        print("  stress:", name[:40], round(row["baseline_reliability"], 1), "->", round(row["ai_reliability"], 1))
    return pd.DataFrame(out), scen


def scaling(A, F, cp, cal):
    rows = []
    rng = np.random.default_rng(1)
    for mult in (1, 2, 5, 10):
        nodes = 5 * mult
        t0 = time.perf_counter(); n = 0
        for day in (20, 120, 200, 300):
            sl = slice(day * 24, day * 24 + 24)
            for j in range(nodes):
                c = j % 5; f = rng.uniform(0.8, 1.2)
                d = {f"D_{s}": F["p50"][f"D_{s}"][sl, c] * f for s in S.SEGS}
                d.update(re=F["p50"]["re"][sl, c] * f, iex=F["p50"]["iex"][sl, c], disc=A["disc"][sl, c])
                d.update({f"price_{s}": P.PRICE.get(s, P.SWAP_PRICE) for s in S.SEGS})
                E, Epk = cp["E0"][c] * f, cp["Epk0"][c] * f
                cc = dict(G=cp["G"][c] * f, Cdc=cp["Cdc"][c] * f, Psw=cp["Psw"][c] * f, E=E, Pb=0.5 * E, Epk=Epk,
                          soc0=0.5 * E, inv0=0.8 * Epk, standby=cal["standby"])
                solve_day(d, cc); n += 1
        per = (time.perf_counter() - t0) / n
        rows.append({"network_x": mult, "nodes": nodes, "lp_vars_per_node": 21 * 24, "sec_per_node_day": per,
                     "sec_per_planning_day": per * nodes, "min_per_year_serial": per * nodes * 365 / 60})
    return pd.DataFrame(rows)


def economics(base, ai):
    gain = ai["ebitda_cr"] - base["ebitda_cr"]
    cases = {"Central case": (1.0, 1.0), "Only 50% of gain realised": (0.5, 1.0),
             "Only 25% of gain realised": (0.25, 1.0), "Cost doubles": (1.0, 2.0),
             "25% of gain and cost doubles": (0.25, 2.0)}
    rows = []
    for name, (g, c) in cases.items():
        annual = gain * g - P.IMPL_OPEX * c
        capex = P.IMPL_CAPEX * c
        # year 1 is a pilot: half the benefit
        flows = [-capex] + [annual * (0.5 if y == 1 else 1.0) for y in range(1, P.HORIZON_YRS + 1)]
        npv = sum(f / (1 + P.WACC) ** i for i, f in enumerate(flows))
        rows.append({"case": name, "annual_net_benefit_cr": annual, "capex_cr": capex,
                     "payback_months": (capex / (0.5 * annual) * 12 if capex <= 0.5 * annual else 12 + (capex - 0.5 * annual) / annual * 12)
                     if annual > 0 else float("inf"), "npv_5yr_cr": npv})
    return pd.DataFrame(rows), gain


def sample_series(rec, A, days):
    """Hourly series for the dashboard (a few weeks only, to keep the file small)."""
    idx = np.concatenate([np.arange(d * 24, d * 24 + 168) for d in days])
    t = pd.DatetimeIndex(A["time"])[idx].strftime("%Y-%m-%d %H:00").tolist()
    out = {"time": t}
    for k, v in rec.items():
        out[k] = np.round(v[idx], 3).T.tolist()
    return out


def main(df, fc):
    t0 = time.time()
    cal = calibrate(df, fc)
    print("  calibrated:", {k: round(v, 4) for k, v in cal.items()}, f"{time.time() - t0:.0f}s")
    A, F, cp = S.arrays(df, fc, cal["scale"])
    args = (A, F, cp)
    base = S.run(*args, "baseline", cal["standby"], cal["fixed_opex_lakh_per_mw"], record=True)
    t1 = time.time()
    ai = S.run(*args, "ai", cal["standby"], cal["fixed_opex_lakh_per_mw"], record=True)
    ai_secs = time.time() - t1
    print(f"  baseline {base['total']['reliability_pct']:.1f}% -> AI {ai['total']['reliability_pct']:.1f}%, "
          f"loss {base['total']['loss_pct']:.2f} -> {ai['total']['loss_pct']:.2f}, AI year {ai_secs:.0f}s")
    levers = []
    for lv in ("forecast", "storage", "pricing", "bidding"):
        r = S.run(*args, "ai", cal["standby"], cal["fixed_opex_lakh_per_mw"], levers={lv: False})["total"]
        levers.append({"lever": lv,
                       "reliability_pts": ai["total"]["reliability_pct"] - r["reliability_pct"],
                       "loss_pts": r["loss_pct"] - ai["total"]["loss_pct"],
                       "ebitda_cr": ai["total"]["ebitda_cr"] - r["ebitda_cr"]})
        print("  lever off:", lv, round(r["reliability_pct"], 1), round(r["loss_pct"], 2), round(r["ebitda_cr"]))
    levers = pd.DataFrame(levers)
    stress, _ = stress_tests(A, F, cp, cal)
    scale_df = scaling(A, F, cp, cal)
    upg = upgrades(A, F, cp, cal, base["total"], ai["total"])
    # perfect-foresight run: how close is the AI to the best possible plan with today's assets?
    O = {k: dict(F[k]) for k in F}
    for k in ("p50", "p90"):
        for s in S.SEGS: O[k][f"D_{s}"] = A[f"D_{s}"]
        O[k]["re"], O[k]["iex"] = A["re"], A["iex"]
    oracle = S.run(A, O, cp, "ai", cal["standby"], cal["fixed_opex_lakh_per_mw"])["total"]
    print("  oracle:", round(oracle["reliability_pct"], 2), round(oracle["loss_pct"], 2))
    econ, gain = economics(base["total"], ai["total"])
    t = pd.DatetimeIndex(A["time"])
    week_days = [int(np.where((t.month == m) & (t.day == 1) & (t.hour == 0))[0][0] // 24) for m in (1, 5, 7, 10)]
    dash = {"weeks": ["January", "May", "July", "October"],
            "baseline": sample_series(base["rec"], A, week_days), "ai": sample_series(ai["rec"], A, week_days)}
    # stress windows hourly (first 7 days of each) for the dashboard switcher
    summary = {
        "calibration": cal,
        "baseline": base["total"], "ai": ai["total"],
        "baseline_clusters": base["clusters"].to_dict("records"), "ai_clusters": ai["clusters"].to_dict("records"),
        "levers": levers.to_dict("records"), "stress": stress.to_dict("records"),
        "scaling": scale_df.to_dict("records"), "upgrades": upg.to_dict("records"), "oracle": oracle, "economics": econ.to_dict("records"), "ebitda_gain_cr": gain,
        "ai_year_runtime_s": ai_secs, "lp_solves": ai["lp_solves"], "lp_fail": ai["lp_fail"],
        "lp_seconds": ai["lp_seconds"],
        "forecast_errors": pd.read_csv(os.path.join(RES, "forecast_errors.csv")).to_dict("records"),
        "capacity": {"total_mw": P.TOTAL_MW, "dc_mw": P.TOTAL_MW * P.DC_SHARE, "swap_mw": P.TOTAL_MW * P.SWAP_SHARE,
                     "bess_mwh": P.BESS_MWH, "pack_mwh": P.PACK_MWH,
                     "grid_mw": float(cp["G"].sum()),
                     "re_solar_mw": float(A["mw_solar"].sum()), "re_wind_mw": float(A["mw_wind"].sum())},
    }
    json.dump(summary, open(os.path.join(RES, "summary.json"), "w"), indent=1, default=float)
    json.dump(dash, open(os.path.join(RES, "dashboard_series.json"), "w"), default=float)
    base["clusters"].to_csv(os.path.join(RES, "clusters_baseline.csv"), index=False)
    ai["clusters"].to_csv(os.path.join(RES, "clusters_ai.csv"), index=False)
    levers.to_csv(os.path.join(RES, "levers.csv"), index=False)
    stress.to_csv(os.path.join(RES, "stress_tests.csv"), index=False)
    scale_df.to_csv(os.path.join(RES, "scaling.csv"), index=False)
    upg.to_csv(os.path.join(RES, "upgrades.csv"), index=False)
    econ.to_csv(os.path.join(RES, "economics.csv"), index=False)
    print(f"  pipeline done {time.time() - t0:.0f}s")
    return summary, dash
