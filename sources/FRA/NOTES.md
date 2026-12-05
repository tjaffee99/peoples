# France (FRA)

Source: INSEE Recensement de la population 2022 (rolling census 2020-2024), géographie 1 Jan 2024.

## Method (two-level proxy, D-011)
- Unit: IRIS (48,569 in metropolitan France; communes without IRIS count as one IRIS), IGN Contours IRIS 2024.
- IRIS total (P22_POP) and immigrants (P22_POP_IMM, 10.4%). Non-immigrants -> `nwe.french_people` (residual).
- Immigrant mix: TD_IMG1B_V1 (11 country groups) at the smallest enclosing territory of 50,000+ that has it
  (commune / municipal arrondissement, EPCI, bassin de vie, unité urbaine, zone d'emploi, aire d'attraction,
  département). 40% of immigrants get their own commune's mix, 21% their EPCI's.
- The grouped V1 categories are split into TD_IMG1B_V2's 47 categories at the smallest enclosing
  territory of 500,000+ (département for 44%).
- Remainders: "Autres pays de l'UE" split by Eurostat migr_pop3ctb FR 2022; "Autres pays d'Europe" ->
  `eeu.unspecified`; "Autres pays d'Afrique" -> `unk.african_unspecified`; "Autres pays d'Asie" ->
  `unk.asian_unspecified`; "Autres pays d'Amérique" -> `unk.foreign_unspecified` (rule 7; no source splits them).
- Rows below 0.1 person per IRIS and group (15M of 18.6M rows, 0.3% of people) are pooled per EPCI and group
  and given to the EPCI's IRIS with most immigrants, to keep the build within memory. Group totals are exact.
- Rescaled to the grid per EPCI (`rescale_group`, D-014).

## Decisions
- INSEE "immigré" = born abroad as a foreigner. French-at-birth people born abroad (pieds-noirs, many harkis'
  families) are not immigrants and stay French: no diaspora override is needed.
- Overseas departments (GLP, MTQ, GUF, REU, MYT) are separate WorldPop countries; their IRIS are dropped here.
  R5 per-territory residual leaves are for their own adapters (not written).
- Regional identities (Breton, Alsatian, Corsican, Basque, Catalan) are not counted: residual French (rule 8).
  The Tier 4 build had given 2% of France to Catalan/Corsican/Basque from EPR; this adapter removes that.
- Second generation invisible in the census (no parents' birthplace in census outputs); the
  second-generation overlay adds them by origin (taxonomy/overlays/second_generation.csv).
- D-059: Senegal, Mali, Côte d'Ivoire, Cameroon, Guinea, Pakistan, Lebanon, Sri Lanka and India are placeholders
  in the crosswalk (FRA overrides), split by département in taxonomy/overlays/convert_fra_diaspora.csv;
  D-060 adds Morocco (RGPH 2014 languages by province).

## Crosswalk

`crosswalk.csv` is generated, not hand-written: `python3 sources/FRA/adapter.py crosswalk` writes one
row per (source category, taxonomy leaf) with the origin country's ethnic mix from this project's own
build of that country (`pipeline.origin.origin_mix`, which also applies `taxonomy/diaspora_overrides.csv`).
Re-run it after origin countries are rebuilt (mixes change), then rebuild FRA. Origins with no build
yet use a single leaf or a cited national split (FALLBACK in adapter.py; e.g. Brazil: IBGE 2022
cor ou raça; Peru: INEI 2017; Ecuador: INEC 2022); tiny territories with no build go to
`unk.foreign_unspecified`.

## Verification (build of 2026-12-01)

- Dots: 666,065; grid population 66,484,179.
- Largest groups, source share vs built share (%): `nwe.french_people` 89.57 / 89.58; `mena.algerian_arab` 1.03 / 1.03; `mena.moroccan_arab` 0.81 / 0.81; `seu.portuguese` 0.73 / 0.73; `unk.asian_unspecified` 0.53 / 0.53; `mena.tunisian_arab` 0.51 / 0.51; `unk.african_unspecified` 0.49 / 0.49; `seu.italian_people` 0.4 / 0.4.
- Largest differences (source vs built, %): `nwe.french_people` 89.57 / 89.58; `mena.moroccan_arab` 0.81 / 0.81; `seu.spanish` 0.32 / 0.32. All within 1 percentage point.
- still_unlabelled_pop: 0.0; units without cells: 6; counts for unknown units: None; population given the national mix: None; unmatched source units: [].

## Audit 5 (1 Dec 2026)

`crosswalk.csv` regenerated with `write_crosswalk()` against the current origin-country builds and `taxonomy/diaspora_overrides.csv` plus the proposed `taxonomy/proposed/europe_overrides.csv` (audit 5). Rows without an origin-mix note were not changed. This removes stale origin mixes from before the audit 3-4 country fixes (Albania 8% Greek / 6.5% Aromanian, Venezuela 12.6% Afro-Venezuelan, Bolivia 31% Quechua, São Tomé 'Fang', old Guinea-Bissau, Turkey 4.6% 'Arab (Turkey)'), and gives Ukrainian citizens/refugees the Razumkov 2017 mix (Ukrainian 0.92, Russian 0.06) instead of the 2001 census (Russian 0.18). Confidence of the affected rows is unchanged (medium for named countries). Not done: DOM-born residents (364,800 in 2008, INSEE) are proposed as second-generation overlay rows; Kabyle, Soninke, Sri Lankan Tamil, Armenian, Chechen shares have no verified source.
