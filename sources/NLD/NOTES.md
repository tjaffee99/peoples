# Netherlands (NLD)

Source: CBS, population by herkomstland, 1 January 2025 (CC BY 4.0).

## Method (two-level)
- Unit: PC4 postcode area (CBS PC4 2025 geometry), 85640NED: Netherlands, Indonesia, Morocco, Dutch Caribbean,
  Suriname, Turkey, Belgium, Germany, Poland, other Europe, Africa excl. Morocco, America & Oceania excl.
  Suriname/Caribbean, Asia excl. Indonesia/Turkey, unknown.
- Remainder categories (and the Dutch Caribbean into Aruba / Curaçao / rest) are split by the PC4's
  municipality (most addresses, CBS pc6hnr 2026) using 85458NED (~50 named countries). What is left after the
  named countries -> unspecified leaves; former Yugoslavia/Czechoslovakia -> `eeu.slavic_unspecified`, former USSR
  -> `eeu.unspecified`.
- Herkomst Nederland -> `nwe.dutch_people` (residual). Rescaled per municipality.

## Decisions
- Herkomstland includes the second generation (mother's, else father's, country of birth).
- Herkomst Indonesia (352,000) is mostly Indo-Dutch and Moluccan, not Javanese/Sundanese: added
  `taxonomy/diaspora_overrides.csv` rows NLD/IDN (mix.indo 0.83, aun.ambonese 0.13, aun.indonesian_unspecified 0.04),
  citing Beets et al. (2002, NIDI) and Smeets & Steijlen (2006). Shares are approximate (low confidence).
- Frisians not counted (rule 8).
- D-061: Morocco, India, Pakistan, Ghana, Nigeria and Ethiopia are placeholders in the crosswalk (NLD overrides), split by
  municipality in taxonomy/overlays/convert_nld_diaspora.csv; Morocco stays 44.8 % Riffian nationally (Bovenkerk & Fokkema 2016).

## Crosswalk

`crosswalk.csv` is generated, not hand-written: `python3 sources/NLD/adapter.py crosswalk` writes one
row per (source category, taxonomy leaf) with the origin country's ethnic mix from this project's own
build of that country (`pipeline.origin.origin_mix`, which also applies `taxonomy/diaspora_overrides.csv`).
Re-run it after origin countries are rebuilt (mixes change), then rebuild NLD. Origins with no build
yet use a single leaf or a cited national split (FALLBACK in adapter.py; e.g. Brazil: IBGE 2022
cor ou raça; Peru: INEI 2017; Ecuador: INEC 2022); tiny territories with no build go to
`unk.foreign_unspecified`.

## Verification (build of 2026-12-01)

- Dots: 183,049; grid population 18,191,058.
- Largest groups, source share vs built share (%): `nwe.dutch_people` 71.53 / 71.45; `iac.turkish` 2.01 / 2.02; `nwe.german_people` 1.8 / 1.79; `mix.indo` 1.62 / 1.62; `mena.moroccan_arab` 1.44 / 1.45; `eeu.polish` 1.36 / 1.36; `eeu.unspecified` 1.21 / 1.21; `unk.asian_unspecified` 1.1 / 1.1.
- Largest differences (source vs built, %): `nwe.dutch_people` 71.53 / 71.45; `mena.moroccan_arab` 1.44 / 1.45; `iac.turkish` 2.01 / 2.02. All within 1 percentage point.
- still_unlabelled_pop: 30.061965942382812; units without cells: 1; counts for unknown units: None; population given the national mix: None; unmatched source units: ['1099', '2268', '2633', '2885', '6679', '6683', '7089', '8292', '9662'].

## Audit 5 (1 Dec 2026)

`crosswalk.csv` regenerated with `write_crosswalk()` against the current origin-country builds and `taxonomy/diaspora_overrides.csv` plus the proposed `taxonomy/proposed/europe_overrides.csv` (audit 5). Rows without an origin-mix note were not changed. This removes stale origin mixes from before the audit 3-4 country fixes (Albania 8% Greek / 6.5% Aromanian, Venezuela 12.6% Afro-Venezuelan, Bolivia 31% Quechua, São Tomé 'Fang', old Guinea-Bissau, Turkey 4.6% 'Arab (Turkey)'), and gives Ukrainian citizens/refugees the Razumkov 2017 mix (Ukrainian 0.92, Russian 0.06) instead of the 2001 census (Russian 0.18). Confidence of the affected rows is unchanged (medium for named countries). Proposed override NLD/MAR (Riffian 0.448; Bovenkerk & Fokkema 2016, CBS register) is included: Riffian was 3.9% of Moroccan-origin people. Not done: former Soviet Union / Yugoslavia rows; Surinamese Maroon share; Frisians (overlay proposed).

## Buurt placement (city detail audit 2, 4 Dec 2026)
- Counting units, rescaling and overlays stay on PC4. After the overlays `refine_fine`
  (`fine_labels` / `fine_counts`, `pipeline/build.py`) places each PC4's people of a group on the
  WorldPop cells of its buurten (CBS buurten 2026, PDOK polygons; every cell labelled with the buurt
  its centre falls in). PC4 and buurt boundaries do not nest: refine_fine shares a buurt's weight
  between PC4s by grid population.
- Weights: w[buurt, leaf] = sum over source categories c of N_G[c] x(leaf | c) F[buurt, k(c)] / F[G, k(c)],
  G the buurt's gemeente, N_G the adapter's PC4 counts summed by majority gemeente, x the crosswalk.
  k(c) follows **CBS's own herkomstland grouping**: Turkey, the Caucasus and Central Asia are Asia
  (outside Europe), unlike `taxonomy/country_groups.csv`. Default k: Nederland / Europa / buiten
  Europa (KWB 2026, 86358NED fields 18-20). Unknown herkomstland follows the buurt population.
- Amsterdam (BBGA 2026): Moroccan, Turkish, Surinamese, other Africa, other Asia (incl. Indonesia),
  other America & Oceania (incl. the Dutch Caribbean), Europe, none. All 518 CBS buurten matched.
- Den Haag (114 buurten, name match + 8 hand spellings), Rotterdam (91), Utrecht (111, code match):
  the cities' Swing viewers (same ABF platform as `sources/BEL/fetch_city.py`; fetched with
  `sources/NLD/fetch_city.py`). Den Haag: MOE-landen / GIPS / other Europe, Turkey, Morocco,
  Suriname, Dutch Caribbean, Indonesia, other Africa, other Asia, America & Oceania; Rotterdam adds
  Cape Verde; Utrecht: Morocco, Turkey, Suriname + Caribbean, Europe, outside Europe. European
  codes that may sit in more than one Den Haag column (former Yugoslavia, USSR, Ukraine, Russia,
  "other Europe" remainder) use the Europe total.
- Check (build 2026-12-04): stage counts identical, final totals within 1% for 67 of 68 groups of
  10,000+ (Tagalog +200 people: resolve dot noise). D across buurten of 500+ (source / PC4 only /
  now; leaves with 80%+ of their people from the column's categories): Amsterdam Moroccan 0.44 /
  0.38 / 0.43, Turkish 0.39 / 0.32 / 0.35, Surinamese 0.35 / 0.32 / 0.35, other Africa 0.29 / 0.24 /
  0.29; Den Haag Turkish 0.45 / 0.37 / 0.42; Rotterdam Cape Verdean 0.28 / 0.16 / 0.20; Utrecht
  Moroccan 0.42 / 0.36 / 0.42. Correlation of buurt shares with the source 0.89-1.00 (PC4 only:
  0.44-0.94). Build 72 s, peak 3.3 GB; 8.1 M placement rows, 4.6 s.
