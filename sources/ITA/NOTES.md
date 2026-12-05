# Italy (ITA)

Source: ISTAT RCS, resident population 1 January 2025 by comune and single citizenship (CC BY 4.0).

## Method
- Unit: comune (7,896), ISTAT generalised boundaries 1 Jan 2025; rescaled per province (COD_UTS).
- Italian citizens -> `seu.italian_people` (residual); each foreign citizenship -> origin mix. Stateless and
  Vatican -> `unk.foreign_unspecified`.

## Decisions
- Citizenship (D-008) rather than country of birth: the birth file counts ~1M Italians born abroad (oriundi
  from Argentina, Brazil, Venezuela, Switzerland, Germany; Istrian and Libyan Italians). Using citizenship avoids
  needing oriundi overrides; naturalised Italians (~1.6M since 2002) go to the residual instead.
- Historic minorities not counted (rule 8). A later improvement: South Tyrol's 2011/2024 language-group
  declarations (ASTAT) by Gemeinde would add `nwe.south_tyrolean` and `seu.ladin` with counts.
- Note: the Tier 4 build had Sardinian/Friulian/Greek/Arbëreshë shares from EPR; this adapter drops them.
- D-062: Morocco, India, Pakistan, Senegal, Nigeria, Ghana, Sri Lanka, Côte d'Ivoire, Cameroon, Mali, Guinea, Ethiopia and
  Lebanon are placeholders in the crosswalk (ITA overrides), split by province in taxonomy/overlays/convert_ita_diaspora.csv.

## Crosswalk

`crosswalk.csv` is generated, not hand-written: `python3 sources/ITA/adapter.py crosswalk` writes one
row per (source category, taxonomy leaf) with the origin country's ethnic mix from this project's own
build of that country (`pipeline.origin.origin_mix`, which also applies `taxonomy/diaspora_overrides.csv`).
Re-run it after origin countries are rebuilt (mixes change), then rebuild ITA. Origins with no build
yet use a single leaf or a cited national split (FALLBACK in adapter.py; e.g. Brazil: IBGE 2022
cor ou raça; Peru: INEI 2017; Ecuador: INEC 2022); tiny territories with no build go to
`unk.foreign_unspecified`.

## Verification (build of 2026-12-01)

- Dots: 592,679; grid population 59,250,593.
- Largest groups, source share vs built share (%): `seu.italian_people` 90.89 / 90.89; `eeu.romanian` 1.63 / 1.63; `seu.albanian_people` 0.65 / 0.65; `eas.han.unspecified` 0.5 / 0.5; `mena.moroccan_arab` 0.42 / 0.42; `eeu.ukrainian` 0.4 / 0.4; `sas.bengali` 0.38 / 0.38; `mena.egyptian.unspecified` 0.27 / 0.27.
- Largest differences (source vs built, %): `eeu.romanian` 1.63 / 1.63; `seu.albanian_people` 0.65 / 0.65; `sas.bengali` 0.38 / 0.38. All within 1 percentage point.
- still_unlabelled_pop: 0.0; units without cells: None; counts for unknown units: None; population given the national mix: None; unmatched source units: [].

## Audit 5 (1 Dec 2026)

`crosswalk.csv` regenerated with `write_crosswalk()` against the current origin-country builds and `taxonomy/diaspora_overrides.csv` plus the proposed `taxonomy/proposed/europe_overrides.csv` (audit 5). Rows without an origin-mix note were not changed. This removes stale origin mixes from before the audit 3-4 country fixes (Albania 8% Greek / 6.5% Aromanian, Venezuela 12.6% Afro-Venezuelan, Bolivia 31% Quechua, São Tomé 'Fang', old Guinea-Bissau, Turkey 4.6% 'Arab (Turkey)'), and gives Ukrainian citizens/refugees the Razumkov 2017 mix (Ukrainian 0.92, Russian 0.06) instead of the 2001 census (Russian 0.18). Confidence of the affected rows is unchanged (medium for named countries). Not done: German- and Ladin-speaking South Tyroleans, Slovenes of Friuli-Venezia Giulia, Rom and Sinti citizens (overlays proposed); Indian (mostly Punjabi), Nigerian (mostly Edo) and Romanian (few Hungarians) diaspora mixes (no citable split).

## Census sections (city detail, 3 Dec 2026)
- Every comune is split into its populated census sections with `pipeline.finesplit.disaggregate`
  (approach B): the RCS 2025 comune x citizenship counts stay; inside the comune each citizenship
  follows the 2023 section census. Chains (first category with people in the comune wins):
  Italians -> IT (IT1+IT2+IT3); a citizenship named in that capital -> its CIT_n column; other EU
  -> EU_REST (ST16 minus the named EU columns, capitals only) -> EU (ST16); other non-EU ->
  NEU_REST -> NEU (ST19); stateless -> FOR (ST1). EU membership from
  `taxonomy/country_groups.csv`. Venice's CIT_9_KOS is Kosovo (XKX).
- Citizenships named in no capital share one chain, so counts rows are not multiplied by origin.
  Small rows are cut into chunks of 50 people placed on sections drawn by the section weights
  (`QUANTUM`, deterministic seed); large rows (Italians) are split exactly. 3.3M counts rows
  (2.2M before). Comune totals and national totals are exact (check_invariant).
- Units: 448,351 populated sections + one polygon per comune for its unpopulated sections
  (`<PRO_COM>~rest`, no counts: its 2.4M grid people are drawn in the province's counted sections).
  Parent comune = the section's 2021 PRO_COM where it still exists, else the 2025 comune at the
  section's representative point (8 merged comuni). rescale_group = province, as before.
  45,796 sections own no populated 100 m cell; the pipeline hands them to the unit at their
  representative point (a neighbouring section).
- Data prep: `python3 sources/ITA/adapter.py sections [region numbers]` reads the two ISTAT zips
  into `data/raw/ita/city/sez2023_table.parquet` (P1, IT, ST1, ST16, ST19 per section) and
  `sez2023_capitals_cit.parquet` (CIT columns, long), then downloads each region's basi
  territoriali 2021, keeps populated sections (simplified 3 m, WGS84) and the dissolved
  unpopulated area per comune in `sez21/R<nn>.parquet` (284 MB for Italy), and deletes the
  archive (SHA-256 and URL kept in `sez21/R<nn>.sha256` and source.yaml).
- Build: 322 s (was 118 s with today's code); RSS seen up to 4.3 GB during the build (adapter alone 5.6 GB peak in a dry run).
- Check (build 2026-12-03): stage counts by group within 0.01% of before. Dot shares in known
  neighbourhoods (sections within 0.4-0.6 km), after / census 2023 / before:
  Milan via Paolo Sarpi Chinese 14.4% / 12.9 / 2.6; Rome Esquilino Bangladeshi 11.1 / 7.6 / 0.0;
  Rome Torpignattara 9.2 / 9.9 / 2.1; Rome Parioli 1.1 / 0.1 / 1.1; Turin Barriera di Milano
  Moroccan 15.2 / 8.0 / 1.4; Turin Crocetta 1.3 / 0.3 / 4.5. Final stats: the second-generation
  overlay adds 1.33M instead of 1.44M people, because its cap (60% of a unit's other groups) binds
  more often in sections; Han (south-western) -8%, Punjabi -4%, other groups within 3%.
