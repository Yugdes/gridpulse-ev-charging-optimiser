# Model formulation

All data in this project is **simulated**, apart from the hourly weather, which is real Open-Meteo archive data for the 5 cities (2021-2025). Code: `src/optimizer.py` (LP), `src/simulate.py` (hourly simulator), `src/forecast.py` (forecasts).

## 1. Sets and indices

- c in C = {Delhi NCR, Mumbai MMR, Bengaluru, Hyderabad, Chennai}, the clusters. Each one is solved on its own: the cities are 600 to 1,400 km apart, so no energy moves between them.
- t in {0..23}, the hours of the next day. The day-ahead plan is made once per day, matching the IEX day-ahead market (DAM) bidding window.
- k in K = {retail, ride, logistics}, the DC fast-charging segments, plus s = swap, the battery-swap segment.

## 2. Inputs (forecast for day d+1)

| Symbol | Meaning | Unit |
|---|---|---|
| D_k,t | demand forecast at the posted price: P50 + 0.3(P90 - P50) from quantile LightGBM | MWh |
| RE_t | open-access solar + wind available (contracted MW x forecast capacity factor) | MWh |
| pi_t | IEX DAM price forecast | Rs/kWh |
| tau_t | DISCOM EV tariff, with +Rs 1/kWh from 18:00 to 22:00 | Rs/kWh |
| p_k | today's posted tariff per segment | Rs/kWh |
| G | grid connection limit = calibrated factor (about 0.33) x installed charger MW | MW |
| C_dc, P_sw | DC charger MW, swap-rack charging MW | MW |
| E, P_b | stationary battery usable MWh (nameplate x state of health) and power (0.5C) | MWh, MW |
| E_pk | swap-pack inventory MWh (nameplate x state of health) | MWh |
| sigma | standby loss on charged idle packs (rack cooling, BMS), 0.4% | per hour |

## 3. Decision variables (per cluster, per hour, all >= 0)

g_iex (IEX purchase), g_disc (DISCOM draw), re (renewable used), bc, bd (battery charge, discharge), soc (battery energy), pf, ps (pack charging, fast 1C or slow 0.5C), inv (charged pack energy), s_k (energy served per segment), o_k, i_k (flexible demand shifted out of, and into, hour t).

That is 21 variables x 24 hours = 504 variables per cluster-day.

## 4. Objective (minimise, Rs thousand)

sum over t of:
  pi_t g_iex + tau_t g_disc + DEG bd
  - sum_k p_k s_k - p_s s_s + DEG s_s
  + VOLL sum_k (D_k - o_k + i_k - s_k)      (unserved energy penalty, VOLL = Rs 40/kWh)
  + delta sum_k p_k i_k                     (discount paid on shifted energy, delta = 15%)

Renewable energy is take-or-pay, so its cost is fixed and has no marginal term. DEG = Rs 2.5/kWh of throughput, the battery wear cost.

## 5. Constraints

1. **Energy balance at the site bus:**
   (1 - lambda)(g_iex + g_disc + re) + bd = bc + pf + ps + sum_k s_k / eta_dc, with lambda = 1.5% distribution loss and eta_dc = 0.94.
2. **Grid connection:** g_iex + g_disc + re <= G. Open-access RE is wheeled through the same connection.
3. **Renewable availability:** re <= RE_t. The rest is curtailed.
4. **Charger capacity with 5% reserve:** sum_k s_k / eta_dc <= 0.95 C_dc; pf + ps <= 0.95 P_sw.
5. **Battery state of charge:** soc_t = (1 - a) soc_{t-1} + eta_c bc - bd / eta_d, with eta_c = eta_d = sqrt(0.85) and a = 0.05%/h auxiliary load. 0.05 E <= soc <= E, and bc, bd <= P_b.
6. **Pack inventory flow:** inv_t = (1 - sigma) inv_{t-1} + 0.91 pf + 0.95 ps - s_s. The 5% reserve is 0.05 E_pk <= inv <= E_pk.
7. **Pack C-rate:** only empty packs can charge, so pf / 1.0 + ps / 0.5 <= E_pk - inv_{t-1}.
8. **Service:** s_k <= D_k - o_k + i_k for every segment.
9. **Demand shifting (pricing lever):** o_k <= f_k D_k and i_k <= 2 f_k mean(D_k). Shifts balance within the day: sum_t i_k = sum_t o_k. Flexible shares f: retail 5%, ride-hailing 25%, logistics 35%, swap 15%.
10. **End of day:** soc_23 >= min(soc_0, 0.5E) and inv_23 >= min(inv_0, 0.6 E_pk), so the plan never borrows energy from tomorrow.

## 6. Pricing rule (outside the LP)

The daily reference tariff per segment is p_k,d = p_k,base x (1 + 0.3 x (mean forecast IEX_d / annual mean forecast - 1)). It is then clipped to +/-20% of the previous day's tariff, which is the case rule. Demand responds with constant elasticity: retail -0.3, ride -0.5, logistics -0.4, swap -0.2. Shifted energy is sold at a 15% discount, which stays inside the band.

## 7. Bidding rule

The LP volume g_iex,t is placed on IEX as a limit-price bid at the DISCOM tariff. If the DAM clears above the limit, the bid does not clear and the hub draws from the DISCOM instead. Volume that clears but is not used is settled at 50% of its cost (under-drawal).

## 8. Real-time correction (each hour, in the simulator)

Actual demand, RE and prices replace the forecasts. If supply falls short, the controller cuts battery charging first, then discharges the battery beyond plan, then cuts pack charging, and only then cuts DC sessions. If the charged-pack stock falls below max(plan, P90 swaps over the next 3 hours + reserve), fast charging tops it up. Spare RE or spare bought IEX energy goes into the battery.

## 9. Battery health

The state of health (SoH) falls by 20% per 6,000 full cycles, plus 1% per year of calendar ageing. Usable capacity E = nameplate x SoH, updated daily. Year 5 starts at SoH 0.93 (battery) and 0.90 (packs).

## 10. Baseline (today's rules), same simulator

- Seasonal-naive forecast (same hour last week).
- 50% of the forecast net load is bought on IEX as a price-taker bid; the rest comes from the DISCOM.
- The battery charges from 10:00 to 16:00 (E/6 per hour) and discharges from 18:00 to 22:00 (E/4 per hour).
- Every returned pack is charged immediately at 1C, sharing the grid with cars (first come, first served).
- Tariffs are flat, and there is no demand shifting.

## 11. Calibration

Three parameters are fitted to the baseline and then held fixed for the AI run:

- the grid connection limit factor, so baseline reliability is 78.0% (demand is fixed at an assumed level);
- the 1C pack-charging efficiency, so baseline losses are 10.0%;
- the fixed opex per MW, so the baseline network EBITDA margin is 12.5%.

KPI definitions:

- **Reliability** = energy delivered (DC plus swap pack energy) / demand at the posted price.
- **Losses** = (grid-side energy drawn - energy delivered) / grid-side energy drawn.
- **EBITDA** = revenue x (1 - 4% variable opex) - energy cost (IEX + DISCOM + take-or-pay RE) - battery wear - fixed opex.
