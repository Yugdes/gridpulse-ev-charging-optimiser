# Parameters and sources

All values are in `src/params.py`.

- **A** means we assumed the value, because no quick public source was found.
- **C** means we calibrated it in code so the simulated baseline matches the case (78% reliability, 10% losses).
- Research ran on 22 Nov 2026 from web search snippets. We read the figures from search results and did not open the primary PDFs.

| Parameter | Value used | Unit | Source / basis |
|---|---|---|---|
| Installed capacity | 1,200 (60% DC, 40% swap) | MW | Case brief |
| Storage | 600 (360 stationary battery + 240 swap packs) | MWh | Case brief; split is A |
| Cluster shares (DEL/MUM/BLR/HYD/CHE) | 28/24/20/15/13 | % | A, roughly city EV fleet size |
| Renewable share | contracts sized so RE output = 35% of total demand (solar 60%, wind 40% of RE energy) | % | Case brief; split is A. Because demand goes unserved, RE covers about 43% of the energy actually drawn in the baseline |
| Reserve | 5 | % of capacity and pack stock | Case brief |
| Price band | +/-20 | % of previous day | Case brief |
| IEX DAM average price, FY2024-25 | 4.47 | Rs/kWh | IEX via Business Standard, Apr 2025: business-standard.com (IEX records highest-ever volumes in FY25); CERC Market Monitoring Annual Report 2024-25 |
| IEX daily shape | solar-hour low about 2.2, evening peak about 9.4 | Rs/kWh | EAC-PM working paper Jul 2026: May solar-hour MCP 1.1-2.8, evening 8.1-9.7 (eacpm.gov.in) |
| IEX price cap / floor | 10 / 0 | Rs/kWh | CERC order 31 Mar 2023 (cercind.gov.in, Annual Report 2024-25) |
| DISCOM EV tariff, Delhi | 4.50 | Rs/kWh | DERC EV tariff (BSES FAQ; Mercom India) |
| DISCOM EV tariff, Mumbai | 8.24 | Rs/kVAh (taken as Rs/kWh at unity power factor) | MERC MYT order, TPC-D HT EV FY26 (merc.gov.in press note) |
| DISCOM EV tariff, Bengaluru | 5.90 | Rs/kWh | A (KERC single-part EV tariff, exact rate not verified) |
| DISCOM EV tariff, Hyderabad | 6.00 | Rs/kWh | BEE EV tariff annexure (beeindia.gov.in) |
| DISCOM EV tariff, Chennai | 7.50 | Rs/kWh | BEE annexure gives 6-9 with time-of-day; midpoint |
| Time-of-day peak surcharge | +1.00 (18:00-22:00) | Rs/kWh | TGERC ToD order 2025-26 (tgerc.telangana.gov.in), applied to all cities (A) |
| Open-access RE landed cost | 5.50 | Rs/kWh | S&P Global 2025: solar PPA 3.5-5.0, plus open-access charges 1.5-2.0 (CSS 1.8 in Maharashtra/Karnataka) |
| Solar capacity factor | 22 | % | CERC benchmark 21%; Karnataka 22% (CERC RE tariff comments 2024) |
| Wind capacity factor | 24-32 by state | % | CERC RE tariff comments 2024: Karnataka 31-33, Maharashtra 22-30; TN about 29 (A) |
| Weather (temperature, cloud, irradiance, wind at 100 m, rain) | hourly 2021-2025 | various | Open-Meteo historical archive API (archive-api.open-meteo.com), real data |
| Retail DC charging price | 18.5 | Rs/kWh excl. GST | Jio-bp pulse list price 18.25-18.75 (jiobp.com/ev-saver); market range 14-24 (Tata Motors) |
| Ride-hailing / logistics fleet price | 15.5 / 14.5 | Rs/kWh | A: about 16-22% fleet discount |
| Swap price | 34 | Rs per kWh of pack energy | ICCT all-in swap cost model via Marqstats 2026; Battery Smart 100-150 per swap (The Better India) |
| Energy per swap | 2.0 | kWh | Battery Smart e-rickshaw pack (Inc42) |
| DC charger efficiency | 94 | % | INL test of 350 kW charger, 92-95.1% (inldigitallibrary.inl.gov) |
| Distribution and transformer loss | 1.5 | % | A (1-2% typical) |
| Pack charging efficiency, 1C | calibrated, see summary.json (calibration.eta_pack_fast), about 85 | % | C, so baseline losses = 10% (includes rack cooling and cell heat at 1C) |
| Pack charging efficiency, 0.5C | 95 | % | A, charger efficiency plus lower cell heat |
| Battery round-trip efficiency | 85 | % | NREL ATB 2024, utility-scale battery storage |
| Battery power rating | 0.5C (2-hour) | - | Matches Indian 2-hour BESS tenders (pv-magazine India 2025) |
| LFP cycle life | 6,000 | cycles to 80% SoH | Vendor datasheets 2,500-6,000+; NREL ATB 20-35% fade in 10 years |
| Battery capex | 15,000 | Rs/kWh system | BNEF 2024 pack USD 115-125/kWh; India implied system USD 114-126/kWh (Berkeley IEC) |
| Battery wear cost | 2.5 | Rs/kWh throughput | Derived: USD 125-200/kWh x Rs 85 / (6,000 x 0.8) = Rs 2.2-3.5 |
| Pack standby loss (rack cooling, BMS) | 0.4 | % per hour of charged idle pack energy | A. LFP self-discharge alone is only 2-3% per month; the rest is rack cooling in Indian heat |
| Fixed opex | see summary.json (calibration.fixed_opex_lakh_per_mw) | Rs lakh per MW-year | C, so baseline network EBITDA margin = 12.5% |
| Variable opex | 4 | % of revenue | A (payment gateway, app, roaming fees) |
| Grid connection limit | calibrated, see summary.json (calibration.grid_limit_factor), about 0.33 | x installed charger MW | C, so baseline reliability = 78% |
| Demand level (2025) | mean 0.44 x DC MW and 0.20 x swap MW | - | A |
| Flexible demand share | retail 5, ride 25, logistics 35, swap 15 | % | A |
| Price elasticity | retail -0.3, ride -0.5, logistics -0.4, swap -0.2 | - | A, short-run fuel and electricity elasticity range |
| IEX pass-through to tariff | 30 | % | A |
| Under-drawal settlement | 50 | % of cost recovered | A (deviation settlement) |
| Unserved penalty in optimiser | 40 | Rs/kWh | A, a planning weight and not a cash cost |
| Demand growth in history | 15 | % per year | A |
| Day-ahead weather forecast error | temperature 1.5 degC, irradiance 15%, wind 20% | 1 sd | A |
| Swap pack capex | 12,000 | Rs/kWh | A, BNEF pack price plus BMS and enclosure |
| Grid connection upgrade | 0.6 | Rs crore per MW | A, HT augmentation incl. DISCOM charges |
| Programme capex / opex | 32 / 6 per year | Rs crore | A: 5-city EMS, metering and data platform |
| Discount rate (WACC) | 11 | % | Berkeley IEC uses 10% real; 10-12% nominal is typical (A) |
