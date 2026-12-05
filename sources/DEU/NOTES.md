# Germany (DEU)

Source: Zensus 2022 (reference date 15 May 2022), Destatis Gitterdaten, dl-de/by-2-0.

## Method
- Unit: INSPIRE 1 km grid cell (210,556 populated), rescaled to the grid per 10 km cell.
- Citizenship groups (Germany, EU27, other Europe, rest of world, other/stateless) and 12 named countries
  (BA, GR, IT, KZ, HR, NL, AT, PL, RO, RU, TR, UA) on the same cells. German citizens -> `nwe.german_people`
  (residual). Named countries -> origin mix. Group remainders (EU27 minus 7 named, other Europe minus BA/RU/TR/UA,
  rest of world minus KZ) are split by Eurostat migr_pop1ctz DE 2022 (national; Syria, Afghanistan, Iraq,
  Bulgaria, Hungary, Kosovo, Serbia... ) and combined mixes are pruned at 0.1% of the remainder.
- Cells under 50 people (and cells with all categories zeroed) take their 10 km cell's composition:
  the grid's secrecy procedure sets small values to zero ("Genau Null oder auf Null geändert").
- Rows under 0.1 person per cell and group are pooled per 10 km cell (memory).
- Placement inside each km (city detail, 3 Dec 2026): the dots of each km are placed by the 100 m grid
  (`fine_placement` in adapter.py, `pipeline/gridlabels.py`, `pipeline.build.refine_fine`). Each km's count of each
  of the 17 categories is split over the km's 100 m cells by that category's 100 m values (by the cells' total
  population where the 100 m grid has none of it in the km); cells under 20 people are pooled into one "rest of
  km" sub-unit; the weights are expanded to leaves with the same crosswalk. Counting, rescaling and all overlays
  still run on the 1 km cells, so totals, unit ratios and overlay results are those of the 1 km build. After the
  overlays, every (km, group) count is split over the km's 100 m sub-units by that group's 100 m weights; groups
  without weights in the km (overlay additions such as Jewish, Sorbian, Frisian) fill the sub-units up to their
  100 m population.

## Decisions
- Citizenship rather than birthplace (Geburtsland groups exist but carry no country detail): Aussiedler and
  Spätaussiedler are German citizens and so already in the German residual; no override needed (R6).
- The 100 m grid was first left out because "most foreign counts are zeroed at 100 m". That does not hold: summed over
  all cells, the 100 m grid keeps 99.75% of foreign citizens, 99.66% of Turkish and 97.9-99.1% of the smaller named
  countries (docs/reports/city_detail/audit.md 3.3). Zeroing hits cells with 1-2 people. It is now used for
  placement only (above), which keeps the 1 km counts.
- 100 m cells are not units of their own: overlays add whole dots of 100 people per unit, and units of 20-100 people
  cannot give up that many (a first try with 100 m units added 3 M people to Germany).
- Gemeinde tables with Einwanderungsgeschichte (migration background) need a Zensusdatenbank account
  (GENESIS API 401 for the guest account), so the second generation and naturalised Germans are invisible.
- D-061: India, Morocco, Lebanon, Pakistan, Nigeria, Ghana, Ethiopia, Sri Lanka and Cameroon are placeholders (DEU overrides,
  and their Eurostat share of the DE|Sonstige_Welt|rest row), split by Land in taxonomy/overlays/convert_deu_diaspora.csv.

## Crosswalk

`crosswalk.csv` is generated, not hand-written: `python3 sources/DEU/adapter.py crosswalk` writes one
row per (source category, taxonomy leaf) with the origin country's ethnic mix from this project's own
build of that country (`pipeline.origin.origin_mix`, which also applies `taxonomy/diaspora_overrides.csv`).
Re-run it after origin countries are rebuilt (mixes change), then rebuild DEU. Origins with no build
yet use a single leaf or a cited national split (FALLBACK in adapter.py; e.g. Brazil: IBGE 2022
cor ou raça; Peru: INEI 2017; Ecuador: INEC 2022); tiny territories with no build go to
`unk.foreign_unspecified`.

## Verification (build of 2026-12-01)

- Dots: 843,885; grid population 84,408,542.
- Largest groups, source share vs built share (%): `nwe.german_people` 86.76 / 86.8; `iac.turkish` 1.24 / 1.24; `mena.syrian` 0.96 / 0.95; `eeu.polish` 0.87 / 0.87; `eeu.romanian` 0.83 / 0.83; `seu.italian_people` 0.68 / 0.68; `eeu.ukrainian` 0.63 / 0.63; `eeu.croat` 0.49 / 0.49.
- Largest differences (source vs built, %): `nwe.german_people` 86.76 / 86.8; `mena.syrian` 0.96 / 0.95; `eeu.croat` 0.49 / 0.49. All within 1 percentage point.
- still_unlabelled_pop: 379.25372314453125; units without cells: 43; counts for unknown units: None; population given the national mix: None; unmatched source units: n/a.

## Audit 5 (1 Dec 2026)

`crosswalk.csv` regenerated with `write_crosswalk()` against the current origin-country builds and `taxonomy/diaspora_overrides.csv` plus the proposed `taxonomy/proposed/europe_overrides.csv` (audit 5). Rows without an origin-mix note were not changed. This removes stale origin mixes from before the audit 3-4 country fixes (Albania 8% Greek / 6.5% Aromanian, Venezuela 12.6% Afro-Venezuelan, Bolivia 31% Quechua, São Tomé 'Fang', old Guinea-Bissau, Turkey 4.6% 'Arab (Turkey)'), and gives Ukrainian citizens/refugees the Razumkov 2017 mix (Ukrainian 0.92, Russian 0.06) instead of the 2001 census (Russian 0.18). Confidence of the affected rows is unchanged (medium for named countries). Generated WITHOUT the DEU Aussiedler overrides (KAZ, RUS, POL, ROU, KGZ, German share of UKR): this table counts foreign citizens, and (Spät-)Aussiedler are German citizens. adapter.py mix_for() passes destination='DEU', so a plain `adapter.py crosswalk` run would apply them; see europe_notes.md section 1. The Aussiedler overrides still apply in the second-generation overlay (Mikrozensus migration background), where they belong.

## City detail (3 Dec 2026)

- Build 316 s (before 117 s), peak memory 7.1 GB (adapter + 21 M WorldPop cells labelled by 100 m cell); dots
  845,989 (before 845,126). Group totals are unchanged by the placement step (it moves people only inside a km).
- Berlin (50 x 40 km box): 32% of Turkish citizens live in 100 m cells where they are 10% or more of residents;
  with dots spread evenly inside each km (before) 15% of Turkish dots fell in those cells, now 24%. The rest of
  the gap: cells under 20 people pooled per km, km cells under 50 people using their 10 km composition, and the
  `iac.turkish` leaf also coming from other categories (e.g. Bulgarian citizens) with their own 100 m pattern.
- Dissimilarity over the 100 m sub-units, computed from counts (100 m table / map / 1 km build): Turkish in Berlin
  0.60 / 0.63 / 0.48, Polish in Berlin 0.58 / 0.61 / 0.30, Turkish in Munich 0.55 / 0.56 / 0.31; the other big
  cities are in docs/reports/city_detail/impl_b.md.
