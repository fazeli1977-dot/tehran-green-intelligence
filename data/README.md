# Project data

raw/: original local datasets, excluded from Git.
processed/: generated local datasets, excluded from Git.
sample/: clearly labelled demonstration datasets.

No datasets are included yet.
Future datasets must document their source, date, units,
coordinate reference system where applicable, and limitations.

The current land-cover page uses deterministic synthetic class shares generated
from the demo vegetation and impervious-surface totals. These shares are for UI
testing only and are not classified imagery or real Tehran measurements.

The active application navigation does not expose the synthetic prototype
pages. Live Landsat metadata is discovered through the official USGS STAC API;
real district statistics remain disabled until an official boundary dataset is
verified and the Landsat source bands are acquired and quality-masked.
