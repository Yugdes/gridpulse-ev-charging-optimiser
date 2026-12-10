"""All model parameters in one place. Sources are listed in docs/PARAMETERS.md."""

CLUSTERS = ["Delhi NCR", "Mumbai MMR", "Bengaluru", "Hyderabad", "Chennai"]
KEYS = ["DEL", "MUM", "BLR", "HYD", "CHE"]
LATLON = {"DEL": (28.61, 77.21), "MUM": (19.08, 72.88), "BLR": (12.97, 77.59),
          "HYD": (17.39, 78.49), "CHE": (13.08, 80.27)}

# Network size (case brief)
TOTAL_MW = 1200.0
DC_SHARE, SWAP_SHARE = 0.60, 0.40
STORAGE_MWH = 600.0
BESS_MWH, PACK_MWH = 360.0, 240.0          # assumed split of the 600 MWh
CLUSTER_SHARE = {"DEL": 0.28, "MUM": 0.24, "BLR": 0.20, "HYD": 0.15, "CHE": 0.13}  # assumed
RE_SHARE = 0.35                            # share of energy from open-access solar + wind
SOLAR_OF_RE = 0.6                          # assumed energy split solar:wind = 60:40
GRID_LIMIT_FACTOR = 0.50                   # grid connection limit / charger MW; re-calibrated at run time so baseline reliability = 78%
DEMAND_SCALE = 1.1                         # mean demand = 0.44 x DC MW and 0.20 x swap MW in 2025 (assumed)
RESERVE = 0.05                             # 5% uncommitted capacity and pack inventory

# Efficiencies and losses
ETA_DC = 0.94          # DC fast charger, INL test 92-95%
ETA_PACK_FAST = 0.91   # swap rack charging at 1C incl. cooling; re-calibrated at run time so baseline losses = 10%
ETA_PACK_SLOW = 0.95   # swap rack charging at 0.5C (assumed)
DIST_LOSS = 0.015      # transformer + LT distribution, 1-2% (assumed)
BESS_RTE = 0.85        # NREL ATB 2024 system round-trip efficiency
BESS_C_RATE = 0.5      # 2-hour battery
BESS_AUX = 0.0005      # per hour, HVAC/BMS standby on stored energy (assumed)
PACK_C_FAST, PACK_C_SLOW = 1.0, 0.5
PACK_STANDBY = 0.004   # per hour on charged idle packs: rack cooling + BMS in Indian heat (assumed)

# Battery health
BESS_SOH0, PACK_SOH0 = 0.93, 0.90          # state of health at start of year 5 (simulated history)
CYCLE_LIFE = 6000                          # LFP cycles to 80% SoH at 80% DoD
BESS_CAPEX_INR_KWH = 15000                 # ~US$175/kWh system x Rs 85
PACK_CAPEX_INR_KWH = 12000                 # swap pack incl. BMS and enclosure (assumed from BNEF pack price)
GRID_CAPEX_CR_PER_MW = 0.6                 # HT connection augmentation incl. DISCOM charges (assumed)
DEG_COST = 2.5                             # Rs/kWh throughput, derived (capex / (cycles x DoD x 2 x ...))

# Prices (Rs/kWh, excl. GST)
IEX_MEAN = 4.47        # FY2024-25 DAM average
IEX_CAP, IEX_FLOOR = 10.0, 0.0
DISCOM = {"DEL": 4.50, "MUM": 8.24, "BLR": 5.90, "HYD": 6.00, "CHE": 7.50}   # EV category energy charge
DISCOM_TOD_PEAK = 1.00                     # +Rs/kWh 18:00-22:00 (TGERC ToD style, applied to all)
RE_LANDED = 5.50                           # PPA ~3.75 + open-access charges ~1.75, take-or-pay
UNDERDRAW_REFUND = 0.5                     # unused DAM volume recovers 50% of its cost (assumed)
PRICE = {"retail": 18.5, "ride": 15.5, "logistics": 14.5}   # DC tariffs; retail = Jio-bp list
SWAP_PRICE = 34.0                          # Rs per kWh of pack energy (ICCT all-in model)
KWH_PER_SWAP = 2.0                         # e-rickshaw / 3W pack
VOLL = 40.0                                # penalty per kWh unserved in the optimiser (not a cash cost)
SHIFT_DISCOUNT = 0.15                      # off-peak discount paid on shifted fleet energy
FLEX = {"retail": 0.05, "ride": 0.25, "logistics": 0.35, "swap": 0.15}   # shiftable share within a day
ELASTICITY = {"retail": -0.3, "ride": -0.5, "logistics": -0.4, "swap": -0.2}
PASS_THROUGH = 0.30                        # share of forecast IEX change passed into daily tariff
PRICE_BAND = 0.20                          # +/-20% of previous day's average tariff

# Opex (EBITDA)
VAR_OPEX = 0.04                            # payment, app, network fees as share of revenue
# FIXED_OPEX per MW-year is calibrated so the baseline network EBITDA margin is 12.5%
GROWTH = 0.15                              # yearly demand growth in simulated history

# Economics of the AI programme (assumed, Rs crore)
IMPL_CAPEX = 32.0      # software, EMS integration, metering, 5 clusters
IMPL_OPEX = 6.0        # per year: cloud, data team, model upkeep
WACC = 0.11
HORIZON_YRS = 5
SEED = 7
