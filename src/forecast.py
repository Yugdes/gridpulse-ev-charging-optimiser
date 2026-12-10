"""Day-ahead forecasts: quantile LightGBM (P10/P50/P90) vs seasonal-naive (same hour last week).
Train on 2021-2024, test on 2025. Weather inputs get day-ahead forecast noise added."""
import os, time
import numpy as np, pandas as pd, lightgbm as lgb
from . import params as P

TARGETS = ["d_retail", "d_ride", "d_logistics", "d_swap", "cf_solar", "cf_wind", "iex"]
QS = {"p10": 0.1, "p50": 0.5, "p90": 0.9}


def features(df, seed=P.SEED):
    rng = np.random.default_rng(seed)
    X = pd.DataFrame(index=df.index)
    t = df["time"]
    X["hour"], X["dow"], X["doy"] = t.dt.hour, t.dt.dayofweek, t.dt.dayofyear
    X["cl"] = df["cluster"].map({k: i for i, k in enumerate(P.KEYS)})
    n = len(df)
    X["temp_fc"] = df["temperature_2m"] + rng.normal(0, 1.5, n)            # day-ahead NWP error (assumed)
    X["tnat_fc"] = df["t_nat"] + rng.normal(0, 1.0, n)
    X["cloud_fc"] = np.clip(df["cloud_cover"] + rng.normal(0, 15, n), 0, 100)
    X["ghi_fc"] = df["shortwave_radiation"] * np.exp(rng.normal(0, 0.15, n))
    X["wind_fc"] = df["wind_speed_100m"] * np.exp(rng.normal(0, 0.20, n))
    X["rain_fc"] = df["precipitation"] * np.exp(rng.normal(0, 0.5, n))
    return X


def run(df, out_dir):
    t0 = time.time()
    df = df.sort_values(["cluster", "time"]).reset_index(drop=True)
    X = features(df)
    g = df.groupby("cluster")
    test = df["time"].dt.year == 2025
    train = (df["time"].dt.year <= 2024) & (df["time"] >= "2021-01-08")
    fc = df.loc[test, ["time", "cluster"]].copy()
    err = []
    for tgt in TARGETS:
        Xt = X.copy()
        Xt["lag48"] = g[tgt].shift(48)
        Xt["lag168"] = g[tgt].shift(168)
        Xt["lag168_2"] = g[tgt].shift(336)
        y = df[tgt]
        fc[f"{tgt}_naive"] = Xt.loc[test, "lag168"].values
        for name, q in QS.items():
            m = lgb.LGBMRegressor(objective="quantile", alpha=q, n_estimators=250, learning_rate=0.06,
                                  num_leaves=63, min_child_samples=40, subsample=0.8, subsample_freq=1,
                                  colsample_bytree=0.9, verbose=-1, random_state=P.SEED)
            m.fit(Xt[train], y[train], categorical_feature=["cl"])
            fc[f"{tgt}_{name}"] = np.clip(m.predict(Xt[test]), 0, None)
        lo, mid, hi = (fc[f"{tgt}_{q}"].values for q in ("p10", "p50", "p90"))
        mid = np.minimum(np.maximum(mid, lo), hi)
        fc[f"{tgt}_p50"] = mid
        act = y[test].values
        fc[f"{tgt}_act"] = act
        for c in (P.KEYS if tgt != "iex" else ["ALL"]):
            m_ = (fc["cluster"] == c).values if c != "ALL" else (fc["cluster"] == P.KEYS[0]).values
            a, f1, f0 = act[m_], mid[m_], fc[f"{tgt}_naive"].values[m_]
            err.append({"target": tgt, "cluster": c,
                        "wape_lgbm": np.abs(a - f1).sum() / np.abs(a).sum() * 100,
                        "wape_naive": np.abs(a - f0).sum() / np.abs(a).sum() * 100,
                        "p10_p90_coverage": ((a >= lo[m_]) & (a <= hi[m_])).mean() * 100})
        print(f"  forecast {tgt} done {time.time() - t0:.0f}s")
    err = pd.DataFrame(err)
    fc.to_parquet(os.path.join(out_dir, "forecasts_2025.parquet"), index=False)
    err.to_csv(os.path.join(out_dir, "forecast_errors.csv"), index=False)
    return fc, err


def load(out_dir):
    return pd.read_parquet(os.path.join(out_dir, "forecasts_2025.parquet"))
