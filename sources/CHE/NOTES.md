# Switzerland (CHE)

Source: BFS STATPOP 2024 hectare data (31 Dec 2024) by nationality group, with BFS px-x-0103010000_101
(permanent residents 2024 by canton and nationality) for each canton's group totals and nationality mix (city
detail, 3 Dec 2026; replaces the Eurostat Census 2021 1 km birthplace grid).

## Method
- Hectares (`data/raw/che/city/statpop2024.zip`, `STATPOP2024.csv`, LV95 south-west corners): Swiss (BB11),
  EU/EFTA (BB13), other European (BB14), non-European (BB15), not stated (BB16). Values 1-3 are published as 3
  (hectare sums are 9.12 M against 9.05 M); they are read as 2.
- Each hectare gets a canton (geoBoundaries ADM1, nearest polygon). Each canton's total of each group, from
  px101 (nationalities grouped by `taxonomy/country_groups.csv` `statpop_group`; it reproduces BB13-BB15 within
  0.3%), is split over the canton's hectares by the hectare values. So canton and national totals are exact and
  the published rounding only moves people inside a canton.
- Units: 1 km cells (LV95) built from the hectares, rescaled to the WorldPop grid per 10 km cell (labels path,
  `pipeline.gridlabels`). Counts per km and group are expanded with the km's canton mix:
  `crosswalk.csv` has one row set per canton and group (`CH|<canton>|EU_EFTA` ...), each the mix of that canton's
  nationalities in the group (pipeline.origin.origin_mix), pruned at 0.05%.
- Dots are placed inside each km by hectare (`fine_labels` / `fine_counts`, `pipeline.build.refine_fine`):
  hectares with 20+ people are sub-units of their own, the rest of the km is one. Overlays (second generation,
  region_split, Jewish) work on the km cells as before; groups the hectare table does not know (the language
  split of the Swiss, overlay additions without a hectare pattern) fill each hectare up to its census population.

## Decisions
- **Nationality, not birthplace** (owner, Dec 2026). Naturalised Swiss are in the Swiss residual; the
  second-generation overlay raises its 56 listed origins to the people with that migration background.
  Origins it does not list (Korea, Japan, Cape Verde ...) lose their naturalised immigrants (-25 to -47%).
  Birthplace would be a small switch: BB27-BB29 and px-x-0103010000_425 (canton x country of birth).
- Canton mixes instead of the national mix: Portuguese and French in Geneva and Vaud, Italians in Ticino,
  Germans in Zurich, Kosovars in eastern Switzerland.
- Swiss nationals are one leaf (`nwe.swiss`), split by canton language by the region_split overlay.

## Crosswalk

`crosswalk.csv` is generated: `python3 sources/CHE/adapter.py crosswalk` (canton x group mixes from
px101 and the origin countries' current builds via `pipeline.origin.origin_mix`). Re-run it after origin
countries are rebuilt, then rebuild CHE.

## Verification (build of 3 Dec 2026)

- Build 293 s (before 25 s), peak memory 1.9 GB; dots 89,675 (before 89,657).
- Hectare-level dissimilarity from counts (STATPOP / map / 1 km build): Portuguese in Zurich 0.22 / 0.22 / 0.10,
  Albanians in Geneva 0.28 / 0.30 / 0.15. Totals by group and the other cities: `docs/reports/city_detail/impl_b.md`.
- Rescale ratio (WorldPop / STATPOP) per 10 km cell: median 1.00, p5 0.86; 10 km cells above 1.5 hold 0.3% of
  the grid population (alpine and border cells with a handful of STATPOP residents).

- D-063: Sri Lanka, India, Morocco, Ethiopia, Cameroon, Pakistan, Nigeria, Lebanon, Côte d'Ivoire, Senegal, Ghana and
  Guinea are placeholders inside the CH|<canton>|NON_EUR rows (CHE overrides), split by canton in
  taxonomy/overlays/convert_che_diaspora.csv. Regenerating the crosswalk with write_crosswalk() gives the same placeholders.
