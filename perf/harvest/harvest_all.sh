#!/bin/bash
# Harvest plan (about 265 production requests; see harvest_granules.py for the sampling method).
# args: concept-id, range start, range end, windows K, page size S
set -e
cd "$(dirname "$0")"
python3 harvest_granules.py C2980666614-LAADS    2012-01-19 2026-11-01   6 700   # VNP46A1, 10-degree tiles
python3 harvest_granules.py C2202497474-LPCLOUD  2000-02-24 2026-11-01   8 400   # MOD09GA, sinusoidal tiles
python3 harvest_granules.py C2709161906-ASF      2014-10-01 2026-11-01 150 200   # Sentinel-1 bursts
python3 harvest_granules.py C2076090826-LPCLOUD  2018-07-09 2026-11-01  80 250   # ECO_L2T_LSTE, bounding rectangles
python3 harvest_granules.py C3628339521-GES_DISC 2019-10-01 2025-07-29  20 500   # GNSS-RO, 2-point lines
