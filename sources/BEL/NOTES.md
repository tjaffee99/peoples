# Belgium (BEL)

Sources:
- Counts: Eurostat Census 2021 population grid V3 (Belgian cells from Statbel) and Eurostat migr_pop3ctb BE 2021.
- City detail (December 2026; full report in `docs/reports/city_detail/impl_bel.md`):
  - Provincies in Cijfers: birth nationality by Flemish statistical sector and commune, 1 Jan 2026.
  - IBSA: birth nationality by Brussels commune, 2026; Monitoring des quartiers nationality groups by Brussels sector, 2025.
  - Statbel statistical sectors, from geo.api.vlaanderen.be.

## Method

1. **Counts.** The 1 km grid cells give born in Belgium (`BE|NAT` -> `nwe.belgian`, residual), born in another EU state, and born outside the EU. Cells under 50 people use their 10 km cell's shares. The cells are cut by the 565 communes (2025) and shared out by area.
2. **Country of birth by commune.** IPF, with:
   - rows: 285 Flemish communes, 19 Brussels communes, and Wallonia as one row, each with its EU-born and non-EU-born total;
   - columns: the Eurostat country-of-birth totals, kept exactly (205 origins);
   - seed: the row's birth-nationality mix (Flanders: 218 countries; Brussels: 70 countries + "other" per continent; Wallonia: IBSA's Walloon row), blended 2 % with the national mix.
3. **Former states.** Born in the USSR, Yugoslavia or Czechoslovakia (`SUN`, `YUG`, `CSK`; 111 k people) take their successor states' mixes, weighted by Belgian country-of-birth counts. Before, these people were dropped from the weights.
4. **Sectors** (`pipeline.finesplit.disaggregate`, commune = `rescale_group`).
   - **Flanders, 9,845 sectors.** An origin is placed by its own birth-nationality count by sector (the 50 largest origins), else by its group (14 groups), else by population. Born in Belgium is placed by population − 0.8 × foreign birth nationality. Suppressed cells (1–4 people) are filled from the commune remainder.
   - **Brussels, 724 sectors.** An origin is placed by its current-nationality group share × sector population (EU-14, French, EU-13, Turkey, North Africa, sub-Saharan Africa, Latin America, other OECD, other). Born in Belgium is placed by the remainder.
5. **Wallonia.** 1 km cells cut to Wallonia, with the Walloon country split from step 2 and the 10 km rescale group.

The downloads are in `data/raw/bel/city/` (36 MB). `sources/BEL/fetch_city.py` re-fetches them by hand: Statbel's own site answers scripts with a captcha, but the Flemish Swing viewer API, the IBSA files and the Flemish geo service serve the same register data.

## Problems
- Each level has a different base: the counts are people born abroad (2021); the commune seeds and the Flemish sector placement use birth nationality (2026); the Brussels sector placement uses current-nationality groups (2025). Only shares inside a unit are used, so the people move inside a commune, never between communes.
- Brussels sectors have 9 nationality groups only, and "rest of Europe" has no 2025 sector series: western non-EU Europe is placed like EU-14, the rest like EU-13. Congolese-origin Belgians are placed by sub-Saharan nationals, who are not concentrated in Matonge.
- Wallonia (Liège, Charleroi) has no origin table below the region that is reachable here. A manual Statbel download (nationality by commune or sector) would allow the same step.
- The second-generation overlay caps additions at 60 % of a unit's other people. At sector level this binds where a group is a local majority (Dutch border villages), costing -4 k Dutch nationally.
- Second generation invisible in the counts; no Flemish/Walloon split of the residual (rule 8).
- D-060: Morocco, Cameroon, Côte d'Ivoire, Ghana, Guinea, Nigeria, Senegal, India, Lebanon and Pakistan are
  placeholders in the crosswalk (BEL overrides), split by province in taxonomy/overlays/convert_bel_diaspora.csv
  (SCI-weighted origin-region mixes; Moroccans 39 % Riffian instead of 3 %, with D-061's Dutch
  calibration of Al Hoceima and Nador).

## Crosswalk

`crosswalk.csv` is generated, not hand-written: `python3 sources/BEL/adapter.py crosswalk` writes one
block per origin (`BE|C|<ISO3>`, 207 source codes) with the origin country's ethnic mix from this project's
own build of that country (`pipeline.origin.origin_mix`, which also applies `taxonomy/diaspora_overrides.csv`);
leaves under 0.1 % of an origin are dropped. Wallonia's EU / non-EU mixes are built from these rows at run time.
Re-run it after origin countries are rebuilt (mixes change), then rebuild BEL. Origins with no build
yet use a single leaf or a cited national split (FALLBACK in adapter.py; e.g. Brazil: IBGE 2022
cor ou raça; Peru: INEI 2017; Ecuador: INEC 2022); tiny territories with no build go to
`unk.foreign_unspecified`.

## Verification (build of 2026-12-01)

- Dots: 117,291; grid population 11,749,843.
- Largest groups, source share vs built share (%): `nwe.belgian` 82.11 / 82.13; `nwe.french_people` 1.59 / 1.59; `mena.moroccan_arab` 1.47 / 1.47; `seu.italian_people` 1.01 / 1.01; `nwe.dutch_people` 0.9 / 0.89; `iac.turkish` 0.88 / 0.88; `eeu.romanian` 0.84 / 0.84; `nwe.german_people` 0.74 / 0.74.
- Largest differences (source vs built, %): `nwe.belgian` 82.11 / 82.13; `mena.moroccan_arab` 1.47 / 1.47; `nwe.french_people` 1.59 / 1.59. All within 1 percentage point.
- still_unlabelled_pop: 1.0425119400024414; units without cells: 10; counts for unknown units: None; population given the national mix: None; unmatched source units: n/a.

## Audit 5 (1 Dec 2026)

`crosswalk.csv` regenerated with `write_crosswalk()` against the current origin-country builds and `taxonomy/diaspora_overrides.csv` plus the proposed `taxonomy/proposed/europe_overrides.csv` (audit 5). Rows without an origin-mix note were not changed. This removes stale origin mixes from before the audit 3-4 country fixes (Albania 8% Greek / 6.5% Aromanian, Venezuela 12.6% Afro-Venezuelan, Bolivia 31% Quechua, São Tomé 'Fang', old Guinea-Bissau, Turkey 4.6% 'Arab (Turkey)'), and gives Ukrainian citizens/refugees the Razumkov 2017 mix (Ukrainian 0.92, Russian 0.06) instead of the 2001 census (Russian 0.18). Confidence of the affected rows is unchanged (medium for named countries). Not done (see taxonomy/proposed/europe_notes.md): Statbel origin rows for the second-generation overlay; German-speaking Community placement; Riffian share of Moroccans (no Belgian source).

## City detail (3 Dec 2026)

The adapter now places origins by statistical sector in Flanders and Brussels, and splits countries of birth by commune and region (see Method). Build of 3 Dec 2026: 117,718 dots, 22,194 units.

National totals after all overlays, against the 1 Dec build:
- Moroccan +0.7 %, Italian -0.3 %, French +0.6 %, Turkish -0.7 %, German -0.4 %, Romanian +0.2 %, Polish -0.7 %, Dutch -2.8 % (the 60 % cap).
- Russians and Serbs are up (former states counted).
- Spanish, "Amazigh unspecified", "Han unspecified" and "Akan unspecified" are down because the origin countries' mixes are now sub-ethnic (crosswalk refresh).

Regions (share of each group in Flanders / Brussels / Wallonia), before -> after:
- Dutch 41/26/33 -> 88/5/7
- Italian 41/26/33 -> 18/18/64
- Moroccan 47/29/25 -> 37/40/23
- Turkish 45/30/25 -> 59/18/23

Antwerp check: before overlays, the sector shares match Stad in Cijfers' own herkomst-by-buurt table at r = 0.97–1.00 for Moroccans, Turks, Poles, Romanians and Bulgarians.
