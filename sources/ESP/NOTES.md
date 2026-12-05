# Spain (ESP)

Source: INE Censo anual de población, 1 January 2026, by sección censal and country of birth (city detail,
3 Dec 2026; replaces the Padrón 2022 by municipio and nationality).

## Method
- Unit: sección censal (36,701 in 2026; median ~1,300 people). Polygons: INE seccionado of 1 Jan 2025 as
  republished by Esri España (ArcGIS feature service `SeccionCensal25Continua_Spain`, CC BY 4.0, saved as
  `data/raw/esp/city/secciones2025/secciones2025_esri.parquet`); www.ine.es, which has the 2026 seccionado,
  times out from the build machine. The 148 sections created for 2026 (224,000 people) have no 2025 polygon:
  each is merged into the 2025 section of its census district that lost the most people between 2025 and 2026,
  i.e. the one it was split from (median: the parent lost 0.97 times the child's population). Rescaled to the
  grid per province, as before (D-014).
- Counts: INE tables "Población por sexo y país de nacimiento (principales países)", one per province
  (`data/raw/esp/city/censo2026/nacim_<id>.json.gz`; Madrid, Barcelona and Valencia in 200-section chunks).
  Section codes come from the same tables' metadata (`geo_codes_nacim.parquet`, fetched with `tip=AM`), matched
  on (table, name, total) because a few section names repeat inside a province.
- Categories per section: born in Spain -> `seu.spanish` (residual); 14 named birth countries (France, UK,
  Romania, Ukraine, Morocco, Cuba, Dominican Republic, Argentina, Bolivia, Colombia, Ecuador, Peru, Venezuela,
  China) -> origin mix; five remainders (other Europe, other Africa, other America, other Asia, Oceania).
- Remainders, two-level: in the 151 provincial capitals and main cities, by the city's country-of-birth table
  (INE 68548, 60 countries); elsewhere, by the province's table (INE 68525, 102 countries) minus those cities.
  The tables' own "Otros países de X" are split by the parent table (city -> province -> Spain), and at the
  national level by the UN DESA 2024 migrant stock in European destinations (about 73,000 people in all).
  Region membership (EU, other Europe, Africa ...) follows INE's lists, built from `taxonomy/country_groups.csv`.
- `crosswalk.csv` has one row per birth country (`ES|<ISO3>`), with that country's mix.
- Rows under one person (after the crosswalk) are rounded systematically per (municipio, leaf), which keeps
  municipio and national totals to within a person and cuts the table from ~10 M to 2.75 M rows.

## Decisions
- **Country of birth, not nationality** (owner, Dec 2026). Naturalised Latin Americans and Moroccans (the main gap
  of the padrón build) are now counted by origin, at section level. People born in Venezuela, Argentina, Cuba,
  France, Germany, Switzerland ... take that country's mix whatever their nationality, through
  `pipeline.origin.origin_mix` (no ESP diaspora override for them yet). Italians fall 8% because many Italian
  citizens in Spain were born in Argentina or Venezuela.
- Basque, Catalan, Galician and Gitano are not counted by any source: they stay in `seu.spanish` (rule 8), and the
  overlays (convert_rest*, minorities) add them by region as before.
- D-062: Morocco, Pakistan, Senegal, Nigeria, Ghana, India, Mali, Guinea, Cameroon, Côte d'Ivoire, Ethiopia and Lebanon
  are placeholders in the crosswalk (ESP overrides), split by province in taxonomy/overlays/convert_esp_diaspora.csv.

## Crosswalk

`crosswalk.csv` is generated, not hand-written: `python3 sources/ESP/adapter.py crosswalk` writes one row per
(birth country, taxonomy leaf) with the origin country's mix from this project's own build of that country
(`pipeline.origin.origin_mix`, with `taxonomy/diaspora_overrides.csv`). Re-run it after origin countries are
rebuilt, then rebuild ESP. Regenerated on 3 Dec 2026: China's mix is now split into Han subgroups, and Morocco's
"Amazigh (unspecified)" share has gone into Moroccan Arab, from those countries' current builds.

## Verification (build of 3 Dec 2026)

- Dots 479,004 (before 478,937); grid population 47.91 M; build 262 s (before 114 s); peak memory 3.9 GB.
- National totals by group: see `docs/reports/city_detail/impl_b.md`. Spanish residual -1.1%, Latin American
  groups +5 to +12%, El Salvador-born now counted (35,000, before in the America remainder), Italians -8%,
  Bulgarians -14%, Dutch -20%; Moroccan, Romanian, Ukrainian, British, French, German within 1.5%.
- Madrid by distrito (dots): Usera 6.5% Chinese (source 6.5% China-born), Latin American 26-28% in Carabanchel,
  Usera, Puente de Vallecas and Villaverde against 10-11% in Retiro and Chamartín; Moroccan 2.9% in
  Villaverde and 2.8% in Villa de Vallecas (Cañada Real; the top Morocco-born sections are 18045 and 19001 at
  25-27%). Before, every distrito had the city-wide mix.
- units_without_cells 204 (sections smaller than a grid cell, merged into their neighbour); still_unlabelled_pop 41.
