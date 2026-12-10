"""Hourly simulator for test year 2025. One physical model, two kinds of plan:
baseline (today's fixed rules) and AI (forecast -> daily LP -> intraday correction).
All arrays are [hours, clusters]."""
import time
import numpy as np, pandas as pd
from . import params as P
from .optimizer import solve_day

SEGS = ["retail", "ride", "logistics", "swap"]
DCSEG = SEGS[:3]
NC = len(P.KEYS)
H_PEAK = np.zeros(24, bool); H_PEAK[18:22] = True


def caps(mult=1.0):
    sh = np.array([P.CLUSTER_SHARE[k] for k in P.KEYS]) * mult
    Cdc = P.TOTAL_MW * P.DC_SHARE * sh
    Psw = P.TOTAL_MW * P.SWAP_SHARE * sh
    return dict(Cdc=Cdc, Psw=Psw, G=P.GRID_LIMIT_FACTOR * (Cdc + Psw),
                E0=P.BESS_MWH * sh, Epk0=P.PACK_MWH * sh)


def arrays(df, fc, scale, mult=1.0):
    """Pivot 2025 actuals and forecasts to [H, C] arrays. Demand is multiplied by `scale`."""
    d = df[df["time"].dt.year == 2025].sort_values(["time", "cluster"])
    piv = lambda frame, col: frame.pivot(index="time", columns="cluster", values=col)[P.KEYS].values
    A = {f"D_{s}": piv(d, f"d_{s}") * scale * mult for s in SEGS}
    cp = caps(mult)
    mean_load = sum(A[f"D_{s}"].mean(0) for s in SEGS) / 0.90
    cfs, cfw = piv(d, "cf_solar"), piv(d, "cf_wind")
    # contract sizes so RE supplies 35% of energy, split 60:40 solar:wind
    A["mw_solar"] = P.RE_SHARE * P.SOLAR_OF_RE * mean_load / cfs.mean(0)
    A["mw_wind"] = P.RE_SHARE * (1 - P.SOLAR_OF_RE) * mean_load / cfw.mean(0)
    A["re_solar"], A["re_wind"] = cfs * A["mw_solar"], cfw * A["mw_wind"]
    A["re"] = A["re_solar"] + A["re_wind"]
    A["iex"] = piv(d, "iex")
    A["time"] = np.sort(d["time"].unique())
    F = {}
    f = fc.sort_values(["time", "cluster"])
    for kind in ("p50", "p90", "naive"):
        F[kind] = {f"D_{s}": piv(f, f"d_{s}_{kind}") * scale * mult for s in SEGS}
        F[kind]["re"] = piv(f, f"cf_solar_{kind}") * A["mw_solar"] + piv(f, f"cf_wind_{kind}") * A["mw_wind"]
        F[kind]["iex"] = piv(f, f"iex_{kind}")
    hr = pd.DatetimeIndex(A["time"]).hour.values
    A["disc"] = np.array([P.DISCOM[k] for k in P.KEYS])[None, :] + P.DISCOM_TOD_PEAK * H_PEAK[hr][:, None]
    return A, F, cp


def run(A, F, cp, policy, standby, fixed_opex, levers=None, days=None, record=False, shock=None):
    """policy: 'baseline' or 'ai'. levers (ai only): dict forecast/storage/pricing/bidding -> bool."""
    lv = dict(forecast=True, storage=True, pricing=True, bidding=True)
    if levers: lv.update(levers)
    ai = policy == "ai"
    H = A["iex"].shape[0]
    days = days if days is not None else range(H // 24)
    eta_c = eta_d = np.sqrt(P.BESS_RTE)
    lam, R = P.DIST_LOSS, P.RESERVE
    soh_b = np.full(NC, P.BESS_SOH0); soh_p = np.full(NC, P.PACK_SOH0)
    soc = 0.5 * cp["E0"] * soh_b; inv = 0.8 * cp["Epk0"] * soh_p
    base_price = {s: np.full(NC, P.PRICE.get(s, P.SWAP_PRICE)) for s in SEGS}
    prev_price = {s: base_price[s].copy() for s in SEGS}
    K = {k: np.zeros(NC) for k in ["demand", "served", "swaps_served", "swap_demand", "input", "rev", "e_cost",
                                   "deg", "curtail", "underdraw", "re_avail", "iex_mwh", "disc_mwh", "re_mwh",
                                   "l_dist", "l_dc", "l_pack", "l_standby", "l_bess"]}
    stored0 = soc.sum() + inv.sum()
    rec = {k: [] for k in ["re_use", "iex", "disc", "bd", "bc", "soc", "inv", "served", "demand", "price",
                           "iex_price", "curtail"]} if record else None
    lp_time, lp_n, lp_fail = 0.0, 0, 0
    mean_iex_fc = np.mean(F["p50"]["iex"])
    solve_s = 0.0
    for day in days:
        h0, sl = day * 24, slice(day * 24, day * 24 + 24)
        E, Epk = cp["E0"] * soh_b, cp["Epk0"] * soh_p
        fk = F["p50"] if (ai and lv["forecast"]) else F["naive"]
        Fd = {k: fk[k][sl] for k in fk}
        if ai and lv["forecast"]:   # plan for a little above the median: P50 + 0.3*(P90-P50)
            for s in SEGS:
                Fd[f"D_{s}"] = Fd[f"D_{s}"] + 0.3 * np.clip(F["p90"][f"D_{s}"][sl] - Fd[f"D_{s}"], 0, None)
        # ---- daily reference tariff (pricing lever), inside +/-20% of yesterday's average
        price = {}
        for s in SEGS:
            if ai and lv["pricing"]:
                tgt = base_price[s] * (1 + P.PASS_THROUGH * (Fd["iex"].mean() / mean_iex_fc - 1))
                price[s] = np.clip(tgt, prev_price[s] * (1 - P.PRICE_BAND), prev_price[s] * (1 + P.PRICE_BAND))
            else:
                price[s] = base_price[s].copy()
        # ---- plans
        plan = {k: np.zeros((24, NC)) for k in ["q", "bc", "bd", "pf", "ps", "inv"] +
                [f"o_{s}" for s in SEGS] + [f"i_{s}" for s in SEGS]}
        limit = np.full(NC, np.inf)
        if ai:
            for c in range(NC):
                d = {f"D_{s}": Fd[f"D_{s}"][:, c] * (1 + P.ELASTICITY[s] * (price[s][c] / base_price[s][c] - 1))
                     for s in SEGS}
                d.update(re=Fd["re"][:, c], iex=Fd["iex"][:, c], disc=A["disc"][sl, c])
                d.update({f"price_{s}": price[s][c] for s in SEGS})
                cc = dict(G=cp["G"][c], Cdc=cp["Cdc"][c], Psw=cp["Psw"][c], E=E[c], Pb=P.BESS_C_RATE * E[c],
                          Epk=Epk[c], soc0=soc[c], inv0=inv[c], standby=standby)
                t0 = time.perf_counter()
                x = solve_day(d, cc, use_shift=lv["pricing"])
                solve_s += time.perf_counter() - t0; lp_n += 1
                if x is None:
                    lp_fail += 1; continue   # fallback: this cluster runs on baseline rules today
                plan["q"][:, c] = x["g_iex"]
                for k in ["bc", "bd", "pf", "ps", "inv"] + [f"o_{s}" for s in SEGS] + [f"i_{s}" for s in SEGS]:
                    plan[k][:, c] = x[k]
            if lv["bidding"]:
                limit = A["disc"][sl].min(0) + 0.0     # limit-price bid: never pay above DISCOM tariff
            else:
                net = sum(Fd[f"D_{s}"] for s in SEGS) / 0.9 - Fd["re"]
                plan["q"] = 0.5 * np.clip(net, 0, None)
        else:
            net = sum(Fd[f"D_{s}"] for s in SEGS) / 0.9 - Fd["re"]
            plan["q"] = 0.5 * np.clip(net, 0, None)      # today: 50% of naive net load bought on IEX, price-taker
        ai_storage = ai and lv["storage"]
        # ---- realised demand: price response + planned shift (fleets follow the signal)
        Dd = {}
        for s in SEGS:
            Dd[s] = A[f"D_{s}"][sl] * (1 + P.ELASTICITY[s] * (price[s] / base_price[s] - 1))
            if shock is not None and f"D_{s}" in shock:
                Dd[s] = Dd[s] * shock[f"D_{s}"][sl]
        shift_in = {}
        for s in SEGS:
            out = np.minimum(plan[f"o_{s}"], P.FLEX[s] * Dd[s])
            ratio = np.divide(out.sum(0), plan[f"o_{s}"].sum(0), out=np.zeros(NC), where=plan[f"o_{s}"].sum(0) > 1e-9)
            shift_in[s] = plan[f"i_{s}"] * ratio
            Dd[s] = Dd[s] - out + shift_in[s]
        re_d = A["re"][sl] * (shock["re"][sl] if shock is not None and "re" in shock else 1)
        iex_d = np.minimum(A["iex"][sl] * (shock["iex"][sl] if shock is not None and "iex" in shock else 1), P.IEX_CAP)
        thr_b = np.zeros(NC)
        for h in range(24):
            q = np.where(iex_d[h] <= limit, plan["q"][h], 0.0)
            Gc = cp["G"]
            # swaps come out of the charged inventory (keep the 5% reserve)
            inv_h = inv * (1 - standby)
            s_sw = np.clip(np.minimum(Dd["swap"][h], inv_h - R * Epk), 0, None)
            inv_h -= s_sw
            dc_dem = sum(Dd[s][h] for s in DCSEG)
            need_dc = np.minimum(dc_dem, (1 - R) * cp["Cdc"] * P.ETA_DC) / P.ETA_DC
            soc_h = soc * (1 - P.BESS_AUX)
            bd_max = np.clip(np.minimum(P.BESS_C_RATE * E, (soc_h - R * E) * eta_d), 0, None)
            bc_max = np.clip(np.minimum(P.BESS_C_RATE * E, (E - soc_h) / eta_c), 0, None)
            room = np.clip(Epk - inv_h, 0, None)
            pk_max = np.minimum((1 - R) * cp["Psw"], room * P.PACK_C_FAST)
            hod = h
            if ai_storage:
                bd = np.minimum(plan["bd"][h], bd_max); bc = np.minimum(plan["bc"][h], bc_max)
                pf, ps = plan["pf"][h], plan["ps"][h]
                pk = np.minimum(pf + ps, pk_max)
                # intraday correction: if inventory is behind plan, catch up with fast charging
                ahead = F["p90"]["D_swap"][h0 + h + 1:h0 + h + 4].sum(0)   # next 3 h of P90 swaps
                tgt = np.minimum(np.maximum(plan["inv"][h], ahead + R * Epk), Epk)
                gap = np.clip(tgt - (inv_h + P.ETA_PACK_SLOW * pk), 0, None) / P.ETA_PACK_FAST
                pk = np.minimum(pk + gap, pk_max)
                slow_frac = np.divide(ps, pf + ps + gap, out=np.zeros(NC), where=(pf + ps + gap) > 1e-9)
            else:
                bc = np.where((hod >= 10) & (hod < 16), np.minimum(E / 6, bc_max), 0.0)
                bd = np.where(H_PEAK[hod], np.minimum(E / 4, bd_max), 0.0)
                pk = pk_max                                   # charge every returned pack at once, 1C
                slow_frac = np.zeros(NC)
            # grid need and shortfall handling
            bc_floor = np.clip((R * E - soc_h) / eta_c, 0, bc_max)   # self-discharge must not eat the 5% reserve
            bc = np.maximum(bc, bc_floor)
            L = need_dc + pk + bc - bd
            grid = L / (1 - lam)
            deficit = np.clip(grid - Gc, 0, None) * (1 - lam)
            cut = np.minimum(bc - bc_floor, deficit); bc -= cut; deficit -= cut
            if ai:
                # cut order: battery charging, then extra battery discharge, then pack charging that
                # is not needed for the next 3 hours, then DC sessions, then the must-have packs
                pk_must = np.minimum(pk, gap) if ai_storage else pk
                add = np.minimum(bd_max - bd, deficit); bd += add; deficit -= add
                cut = np.minimum(pk - pk_must, deficit); pk -= cut; deficit -= cut
                cut = np.minimum(need_dc, deficit); serve_in = need_dc - cut; deficit -= cut
                cut = np.minimum(pk, deficit); pk -= cut; deficit -= cut
            else:   # first come first served: packs and cars share the shortfall
                tot = need_dc + pk
                f = np.divide(np.clip(tot - deficit, 0, None), tot, out=np.ones(NC), where=tot > 1e-9)
                serve_in, pk = need_dc * f, pk * f
            surplus_bd = np.clip(bd - (serve_in + pk + bc), 0, None)     # never export battery energy
            bd -= surplus_bd
            grid = np.clip((serve_in + pk + bc - bd) / (1 - lam), 0, Gc)
            re_use = np.minimum(re_d[h], grid)
            iex_use = np.minimum(q, grid - re_use)
            disc = grid - re_use - iex_use
            if ai_storage:   # free surplus (RE or already-bought IEX) goes into the battery
                free = (re_d[h] - re_use) + (q - iex_use)
                extra = np.minimum(np.minimum(free, Gc - grid) * (1 - lam), bc_max - bc)
                extra = np.clip(extra, 0, None)
                bc += extra
                take = extra / (1 - lam)
                t_re = np.minimum(take, re_d[h] - re_use); re_use += t_re; iex_use += take - t_re
                grid += take
            served_dc = serve_in * P.ETA_DC
            # state updates
            soc = soc_h + eta_c * bc - bd / eta_d
            if ai_storage:   # use 0.5C wherever the empty packs allow it within the hour: pf + 2ps <= room
                ps_rt = np.clip(room - pk, 0, pk)
                slow_frac = np.divide(ps_rt, pk, out=np.zeros(NC), where=pk > 1e-9)
            eta_pk = slow_frac * P.ETA_PACK_SLOW + (1 - slow_frac) * P.ETA_PACK_FAST
            inv = inv_h + eta_pk * pk
            thr_b += bd
            under = q - iex_use
            # money (Rs thousand, since MWh x Rs/kWh)
            rev = sum(price[s] * np.minimum(Dd[s][h], served_dc * Dd[s][h] / np.maximum(dc_dem, 1e-9))
                      for s in DCSEG) + price["swap"] * s_sw
            disc_cost = P.SHIFT_DISCOUNT * sum(price[s] * shift_in[s][h] for s in SEGS) * \
                np.divide(served_dc + s_sw, dc_dem + Dd["swap"][h], out=np.ones(NC), where=(dc_dem + Dd["swap"][h]) > 0)
            ecost = iex_d[h] * q - P.UNDERDRAW_REFUND * iex_d[h] * under + A["disc"][h0 + h] * disc \
                + P.RE_LANDED * re_d[h]
            K["demand"] += dc_dem + Dd["swap"][h]; K["served"] += served_dc + s_sw
            K["swap_demand"] += Dd["swap"][h]; K["swaps_served"] += s_sw
            K["input"] += grid; K["rev"] += rev - disc_cost; K["e_cost"] += ecost
            K["deg"] += P.DEG_COST * (bd + s_sw); K["curtail"] += re_d[h] - re_use; K["underdraw"] += under
            K["re_avail"] += re_d[h]; K["iex_mwh"] += iex_use; K["disc_mwh"] += disc; K["re_mwh"] += re_use
            K["l_dist"] += grid * lam; K["l_dc"] += serve_in * (1 - P.ETA_DC); K["l_pack"] += pk * (1 - eta_pk)
            K["l_standby"] += (inv_h + s_sw) * standby / (1 - standby)
            K["l_bess"] += bc * (1 - eta_c) + bd * (1 / eta_d - 1) + soc_h * P.BESS_AUX / (1 - P.BESS_AUX)
            if record:
                for k, v in [("re_use", re_use), ("iex", iex_use), ("disc", disc), ("bd", bd), ("bc", bc),
                             ("soc", soc / E), ("inv", inv / Epk), ("served", served_dc + s_sw),
                             ("demand", dc_dem + Dd["swap"][h]), ("iex_price", iex_d[h]), ("curtail", re_d[h] - re_use),
                             ("price", sum(price[s] * Dd[s][h] for s in DCSEG) / np.maximum(dc_dem, 1e-9))]:
                    rec[k].append(v.copy())
        # end of day: degradation (cycle + calendar 1%/yr) and price memory
        soh_b -= 0.2 * thr_b / (P.CYCLE_LIFE * np.maximum(E, 1e-9)) + 0.01 / 365
        soh_p -= 0.2 * K["swaps_served"] * 0 + 0.012 / 365   # pack fade dominated by swaps, same in both
        prev_price = {s: price[s] for s in SEGS}
    nd = len(list(days))
    stored = soc.sum() + inv.sum()
    out = summarize(K, fixed_opex, cp, nd)
    out["delta_stored"] = stored - stored0
    out["lp_solves"], out["lp_fail"], out["lp_seconds"] = lp_n, lp_fail, solve_s
    if record:
        out["rec"] = {k: np.array(v) for k, v in rec.items()}
    return out


def summarize(K, fixed_opex, cp, nd):
    mw = cp["Cdc"] + cp["Psw"]
    fixed = fixed_opex * mw * nd / 365 / 1e3 * 1e5     # Rs lakh/MW-yr -> Rs thousand
    rev = K["rev"]
    ebitda = rev * (1 - P.VAR_OPEX) - K["e_cost"] - K["deg"] - fixed
    per = pd.DataFrame({
        "cluster": P.KEYS,
        "reliability_pct": K["served"] / K["demand"] * 100,
        "loss_pct": (K["input"] - K["served"]) / K["input"] * 100,
        "swap_fill_pct": K["swaps_served"] / K["swap_demand"] * 100,
        "revenue_cr": rev / 1e4, "energy_cost_cr": K["e_cost"] / 1e4, "ebitda_cr": ebitda / 1e4,
        "ebitda_margin_pct": ebitda / rev * 100,
        "curtail_pct": K["curtail"] / K["re_avail"] * 100,
        "re_share_pct": K["re_mwh"] / K["input"] * 100,
        "iex_share_pct": K["iex_mwh"] / K["input"] * 100,
        "served_gwh": K["served"] / 1e3, "demand_gwh": K["demand"] / 1e3,
        "swaps_lakh": K["swaps_served"] * 1e3 / P.KWH_PER_SWAP / 1e5,
        "unserved_sessions_per_day": (K["demand"] - K["served"]) * 1e3 / 30.0 / nd,  # 30 kWh avg DC session
    })
    tot = {"reliability_pct": K["served"].sum() / K["demand"].sum() * 100,
           "loss_pct": (K["input"].sum() - K["served"].sum()) / K["input"].sum() * 100,
           "revenue_cr": rev.sum() / 1e4, "ebitda_cr": ebitda.sum() / 1e4,
           "ebitda_margin_pct": ebitda.sum() / rev.sum() * 100,
           "energy_cost_cr": K["e_cost"].sum() / 1e4,
           "curtail_pct": K["curtail"].sum() / K["re_avail"].sum() * 100,
           "re_share_pct": K["re_mwh"].sum() / K["input"].sum() * 100,
           "served_gwh": K["served"].sum() / 1e3, "demand_gwh": K["demand"].sum() / 1e3,
           "unserved_gwh": (K["demand"].sum() - K["served"].sum()) / 1e3,
           "min_cluster_margin_pct": (ebitda / rev * 100).min()}
    for k in ("l_dist", "l_dc", "l_pack", "l_standby", "l_bess"):
        tot[k + "_pct"] = K[k].sum() / K["input"].sum() * 100
    return {"total": tot, "clusters": per, "K": K}
