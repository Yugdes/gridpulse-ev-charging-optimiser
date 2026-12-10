"""Builds 5 years (2021-2025) of hourly data for 5 clusters.

Weather is real (Open-Meteo archive, cached in data/weather/) when the download works,
otherwise synthetic. Demand, swaps, renewable output, IEX prices and battery health are
SIMULATED from that weather with the rules below.
"""
import json, os, time
import numpy as np, pandas as pd, requests
from . import params as P

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
WVARS = ["temperature_2m", "cloud_cover", "shortwave_radiation", "wind_speed_100m", "precipitation"]
IDX = pd.date_range("2021-01-01", "2025-12-31 23:00", freq="h")


def _fetch(key):
    path = os.path.join(DATA, "weather", f"{key}.csv")
    if os.path.exists(path):
        return pd.read_csv(path, index_col=0, parse_dates=True)
    lat, lon = P.LATLON[key]
    url = ("https://archive-api.open-meteo.com/v1/archive?latitude=%s&longitude=%s"
           "&start_date=2021-01-01&end_date=2025-12-31&hourly=%s&timezone=Asia%%2FKolkata"
           % (lat, lon, ",".join(WVARS)))
    r = requests.get(url, timeout=60)
    r.raise_for_status()
    h = r.json()["hourly"]
    df = pd.DataFrame({v: h[v] for v in WVARS}, index=pd.to_datetime(h["time"]))
    df = df[~df.index.duplicated()].reindex(IDX).interpolate().bfill().ffill()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    df.to_csv(path)
    return df


def _synthetic_weather(key, rng):
    doy, hr = IDX.dayofyear.values, IDX.hour.values
    base = {"DEL": 25, "MUM": 27.5, "BLR": 24, "HYD": 27, "CHE": 29}[key]
    amp = {"DEL": 9, "MUM": 2, "BLR": 2.5, "HYD": 5, "CHE": 3}[key]
    t = base + amp * np.sin(2 * np.pi * (doy - 105) / 365) + 4 * np.sin(2 * np.pi * (hr - 9) / 24)
    monsoon = ((doy > 160) & (doy < 270)).astype(float)
    cloud = np.clip(25 + 50 * monsoon + rng.normal(0, 20, len(IDX)), 0, 100)
    ghi = np.clip(1000 * np.sin(np.pi * (hr - 6) / 12), 0, None) * (1 - 0.7 * (cloud / 100) ** 2)
    wind = np.clip(4 + 3 * monsoon + rng.normal(0, 1.5, len(IDX)), 0, None)
    rain = np.where(rng.random(len(IDX)) < 0.05 + 0.25 * monsoon, rng.exponential(2, len(IDX)), 0)
    return pd.DataFrame({"temperature_2m": t, "cloud_cover": cloud, "shortwave_radiation": ghi,
                         "wind_speed_100m": wind, "precipitation": rain}, index=IDX)


def weather():
    rng = np.random.default_rng(P.SEED)
    out, src = {}, {}
    for k in P.KEYS:
        try:
            out[k] = _fetch(k); src[k] = "Open-Meteo archive (real)"
        except Exception as e:  # network down: fall back so the pipeline still runs
            out[k] = _synthetic_weather(k, rng); src[k] = f"synthetic ({type(e).__name__})"
    return out, src


# Hourly shape of charging energy by segment (relative, mean 1). Assumed from Bolt.Earth
# 2026 data (sessions peak 6 pm, energy peaks 9 pm) and fleet shift patterns.
SHAPES = {
    "retail":    [.35,.25,.2,.2,.2,.3,.5,.8,1.0,1.1,1.1,1.1,1.1,1.0,1.0,1.1,1.3,1.6,2.0,2.2,2.1,1.8,1.2,.7],
    "ride":      [1.2,1.0,.6,.4,.4,.6,1.0,1.1,.9,.8,.9,1.0,1.1,1.4,1.5,1.3,1.1,1.2,1.4,1.5,1.4,1.3,1.5,1.4],
    "logistics": [1.6,1.6,1.5,1.4,1.3,1.1,.8,.6,.5,.6,.8,1.0,1.2,1.3,1.2,.9,.7,.7,.8,.9,1.0,1.2,1.4,1.5],
    "swap":      [.3,.2,.15,.15,.2,.4,.8,1.1,1.2,1.2,1.2,1.3,1.5,1.4,1.2,1.1,1.2,1.5,1.9,2.0,1.7,1.2,.7,.4],
}
SEG_MIX = {"retail": 0.40, "ride": 0.35, "logistics": 0.25}   # DC energy split (assumed)


def _shape(name):
    s = np.array(SHAPES[name]); return s / s.mean()


def build():
    rng = np.random.default_rng(P.SEED)
    wx, wsrc = weather()
    hr, dow, doy = IDX.hour.values, IDX.dayofweek.values, IDX.dayofyear.values
    yrs = (IDX.year.values - 2025) + (doy - 183) / 365.0
    growth = (1 + P.GROWTH) ** yrs                          # 1.0 in mid-2025
    n, ndays = len(IDX), len(IDX) // 24
    frames = []
    t_nat = np.mean([wx[k]["temperature_2m"].values for k in P.KEYS], axis=0)

    for k in P.KEYS:
        w = wx[k]
        T = w["temperature_2m"].values; rain = w["precipitation"].values
        heat = 1 + 0.012 * np.clip(T - 32, 0, None)          # AC load drains EVs faster (assumed 1.2%/degC)
        wet = 1 + 0.10 * (rain > 1)                           # ride-hailing rush in rain
        day_noise = np.repeat(np.exp(rng.normal(0, 0.07, ndays)), 24)   # daily shocks
        df = pd.DataFrame(index=IDX)
        dc_cap = P.TOTAL_MW * P.DC_SHARE * P.CLUSTER_SHARE[k]
        sw_cap = P.TOTAL_MW * P.SWAP_SHARE * P.CLUSTER_SHARE[k]
        for seg, mix in SEG_MIX.items():
            wk = np.where(dow >= 5, 1.10 if seg == "retail" else 0.85, 1.0)
            ex = wet if seg == "ride" else 1.0
            noise = np.exp(rng.normal(0, 0.06, n))
            # scale 1.0 = mean demand of 40% of charger MW; run-time scale is calibrated later
            df[f"d_{seg}"] = 0.40 * dc_cap * mix * _shape(seg)[hr] * wk * heat * ex * growth * day_noise * noise
        noise = np.exp(rng.normal(0, 0.07, n))
        df["d_swap"] = 0.18 * sw_cap * _shape("swap")[hr] * np.where(dow == 6, 0.8, 1.0) * heat * wet \
            * growth * day_noise * noise

        # Renewable profiles per MW of contract (city weather as a proxy for the supplying park)
        sol = np.clip(w["shortwave_radiation"].values / 1000 * 0.85, 0, 1)
        sol *= 0.22 / sol.mean() if sol.mean() > 0 else 1           # CERC benchmark CUF ~21-22%
        v = w["wind_speed_100m"].values / 3.6                       # km/h -> m/s
        cuf_w = {"DEL": 0.25, "MUM": 0.26, "BLR": 0.32, "HYD": 0.24, "CHE": 0.29}[k]
        lo, hi = 1.0, 30.0
        for _ in range(40):                                         # rated speed giving target CUF
            vr = (lo + hi) / 2
            if np.clip((v / vr) ** 3, 0, 1).mean() > cuf_w: lo = vr
            else: hi = vr
        df["cf_solar"] = np.clip(sol, 0, 1)
        df["cf_wind"] = np.clip((v / vr) ** 3, 0, 1)
        for c in ["temperature_2m", "cloud_cover", "shortwave_radiation", "wind_speed_100m", "precipitation"]:
            df[c] = w[c].values
        df["cluster"] = k
        frames.append(df)

    # IEX DAM price: one all-India price. Shape: cheap solar noon, evening peak near the cap.
    shape = np.array([4.2,3.9,3.7,3.6,3.7,4.2,5.0,5.4,4.6,3.6,2.8,2.4,2.2,2.2,2.4,3.0,4.2,6.4,8.6,9.4,9.0,7.6,6.0,4.9])
    season = 1 + 0.18 * np.sin(2 * np.pi * (doy - 100) / 365) + 0.10 * np.sin(4 * np.pi * (doy - 60) / 365)
    sol_nat = np.mean([f["cf_solar"].values for f in frames], axis=0)
    ar = np.zeros(ndays); e = rng.normal(0, 0.10, ndays)
    for i in range(1, ndays): ar[i] = 0.7 * ar[i - 1] + e[i]
    price = shape[hr] * season * (1 + 0.03 * (t_nat - 27)) * (1 - 0.25 * (sol_nat - 0.22)) \
        * np.exp(np.repeat(ar, 24) + rng.normal(0, 0.08, n))
    yr = IDX.year.values
    for y in np.unique(yr):                                      # year-5 mean matches FY25 4.47
        m = yr == y
        target = P.IEX_MEAN * (1.10 if y < 2024 else 1.0)
        for _ in range(5):
            price[m] = np.clip(price[m] * target / price[m].mean(), P.IEX_FLOOR, P.IEX_CAP)
    for f in frames:
        f["iex"] = price
        f["t_nat"] = t_nat
    df = pd.concat(frames).rename_axis("time").reset_index()
    # Battery state of health history (simulated): linear fade, 1.5-2%/yr
    years = (df["time"].dt.year - 2021 + df["time"].dt.dayofyear / 365).values
    df["soh_bess"] = 1.0 - 0.0175 * years
    df["soh_pack"] = 0.98 - 0.020 * years
    os.makedirs(DATA, exist_ok=True)
    df.to_parquet(os.path.join(DATA, "hourly.parquet"), index=False)
    df[df["time"] < "2025-01-15"].head(24 * 14 * 5).to_csv(os.path.join(DATA, "sample_2wk.csv"), index=False)
    json.dump(wsrc, open(os.path.join(DATA, "weather_source.json"), "w"), indent=1)
    return df, wsrc


def load():
    p = os.path.join(DATA, "hourly.parquet")
    return pd.read_parquet(p) if os.path.exists(p) else build()[0]


if __name__ == "__main__":
    t = time.time(); df, s = build(); print(df.shape, s, round(time.time() - t, 1), "s")
    print(df.groupby(df.time.dt.year)["iex"].mean())
