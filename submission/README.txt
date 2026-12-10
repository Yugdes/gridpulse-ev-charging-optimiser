GridPulse - EROH Round 2 submission (Yug Mitulkumar Desai)

Start here:
  1_Report/GridPulse_Report.pdf        the full report (LaTeX source and figures in 1_Report/latex_source/).
  2_Dashboard/GridPulse_Dashboard.html interactive dashboard. Double-click to open in any browser, works offline.
  3_Code/                              all code and results. To rerun everything: pip install -r requirements.txt, then python run_all.py

Headline results (2025 test year, simulated data calibrated to the case, forecasts not hindsight):
  Service reliability        78.0% today  ->  88.2% with GridPulse   (target 89.7%)
  Storage/conversion losses  10.00% today ->  8.29% with GridPulse  (target 8%)
  Lowest city EBITDA margin  10.4% today  ->  19.1% with GridPulse   (target above 12%)
  Network EBITDA             Rs 729 crore -> Rs 1,292 crore a year (payback 1.4 months)

All operating data (demand, swaps, renewables, IEX prices, battery health) is simulated by our code.
Hourly weather for the five cities is real (Open-Meteo archive, 2021-2025).
