# Sweden (SWE)

Source: SCB population register, 2025 tables (31 Dec 2025).

## Method (two-level)
- Unit: DeSO 2025 (6,160), counts born in Sweden / Europe / rest of world; rescaled per kommun.
- Kommun (290) country-of-birth table splits each DeSO's Europe-born and rest-of-world-born ("..": zero).
- Born in Sweden -> `nwe.swedish` (residual).

## Decisions
- Birthplace only; foreign background (2nd generation) exists at DeSO but has no country split, so it was not
  mixed in. Sámi and Sweden Finns born in Sweden are not counted (rule 8).
- D-060: Morocco, Cameroon, Côte d'Ivoire, Ghana, Guinea, Nigeria, Senegal, Mali, Ethiopia, India, Lebanon,
  Pakistan and Sri Lanka are placeholders in the crosswalk (SWE overrides), split by kommun in
  taxonomy/overlays/convert_swe_diaspora.csv (SCI-weighted origin-region mixes).

## Crosswalk

`crosswalk.csv` is generated, not hand-written: `python3 sources/SWE/adapter.py crosswalk` writes one
row per (source category, taxonomy leaf) with the origin country's ethnic mix from this project's own
build of that country (`pipeline.origin.origin_mix`, which also applies `taxonomy/diaspora_overrides.csv`).
Re-run it after origin countries are rebuilt (mixes change), then rebuild SWE. Origins with no build
yet use a single leaf or a cited national split (FALLBACK in adapter.py; e.g. Brazil: IBGE 2022
cor ou raça; Peru: INEI 2017; Ecuador: INEC 2022); tiny territories with no build go to
`unk.foreign_unspecified`.

## Verification (build of 2026-12-01)

- Dots: 106,273; grid population 10,632,920.
- Largest groups, source share vs built share (%): `nwe.swedish` 79.16 / 79.24; `mena.syrian` 1.51 / 1.51; `nwe.finnish` 1.12 / 1.12; `mena.iraqi_arab` 1.04 / 1.03; `eeu.polish` 1.03 / 1.03; `eeu.slavic_unspecified` 0.63 / 0.63; `horn.somali` 0.62 / 0.62; `nwe.german_people` 0.6 / 0.6.
- Largest differences (source vs built, %): `nwe.swedish` 79.16 / 79.24; `unk.foreign_unspecified` 0.51 / 0.52; `mena.iraqi_arab` 1.04 / 1.03. All within 1 percentage point.
- still_unlabelled_pop: 0.0; units without cells: None; counts for unknown units: None; population given the national mix: None; unmatched source units: [].

## Audit 5 (1 Dec 2026)

`crosswalk.csv` regenerated with `write_crosswalk()` against the current origin-country builds and `taxonomy/diaspora_overrides.csv` plus the proposed `taxonomy/proposed/europe_overrides.csv` (audit 5). Rows without an origin-mix note were not changed. This removes stale origin mixes from before the audit 3-4 country fixes (Albania 8% Greek / 6.5% Aromanian, Venezuela 12.6% Afro-Venezuelan, Bolivia 31% Quechua, São Tomé 'Fang', old Guinea-Bissau, Turkey 4.6% 'Arab (Turkey)'), and gives Ukrainian citizens/refugees the Razumkov 2017 mix (Ukrainian 0.92, Russian 0.06) instead of the 2001 census (Russian 0.18). Confidence of the affected rows is unchanged (medium for named countries). Not done: Sámi, Tornedalians, Sweden Finns, Roma (overlays proposed); Assyrians/Syriacs and Bosniak share of Bosnia-born (no citable split); Somali Bantu (Somalia's own mix).
