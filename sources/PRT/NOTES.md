# Portugal (PRT)

Source: Eurostat Census 2021 population grid V3 (Portuguese cells from INE); Eurostat migr_pop1ctz PT 2021.

## Method
- As BEL: 1 km cell born in Portugal / EU / elsewhere; born in Portugal -> `seu.portuguese` (residual).
- Portugal reports no country-of-birth detail to Eurostat (migr_pop3ctb empty for 2019-2024), so the foreign-born
  are split by the national mix of foreign citizens (migr_pop1ctz 2021).

## Problems
- Retornados and emigrants' children born abroad with Portuguese nationality (Angola, Mozambique, France,
  Venezuela, Brazil) are in the foreign-born count and receive the foreign-citizen mix: the Portuguese share is
  understated by up to ~3 points (foreign-born 10.5% vs ~5.4% foreign citizens). A cited override or INE's own
  census tables (country of birth by nationality) would fix this.

## Crosswalk

`crosswalk.csv` is generated, not hand-written: `python3 sources/PRT/adapter.py crosswalk` writes one
row per (source category, taxonomy leaf) with the origin country's ethnic mix from this project's own
build of that country (`pipeline.origin.origin_mix`, which also applies `taxonomy/diaspora_overrides.csv`).
Re-run it after origin countries are rebuilt (mixes change), then rebuild PRT. Origins with no build
yet use a single leaf or a cited national split (FALLBACK in adapter.py; e.g. Brazil: IBGE 2022
cor ou raça; Peru: INEI 2017; Ecuador: INEC 2022); tiny territories with no build go to
`unk.foreign_unspecified`.

## Verification (build of 2026-12-01)

- Dots: 104,151; grid population 10,419,834.
- Largest groups, source share vs built share (%): `seu.portuguese` 89.5 / 89.48; `mix.pardo_bra` 1.53 / 1.53; `edn.branco_bra` 1.48 / 1.48; `nwe.british_unspecified` 0.68 / 0.68; `mix.cape_verdean` 0.62 / 0.62; `eeu.ukrainian` 0.41 / 0.41; `eas.han.unspecified` 0.37 / 0.37; `seu.italian_people` 0.36 / 0.36.
- Largest differences (source vs built, %): `seu.portuguese` 89.5 / 89.48; `seu.italian_people` 0.36 / 0.36; `eeu.romanian` 0.34 / 0.34. All within 1 percentage point.
- still_unlabelled_pop: 99.88933563232422; units without cells: 16; counts for unknown units: None; population given the national mix: None; unmatched source units: n/a.

## Audit 5 (1 Dec 2026)

`crosswalk.csv` regenerated with `write_crosswalk()` against the current origin-country builds and `taxonomy/diaspora_overrides.csv` plus the proposed `taxonomy/proposed/europe_overrides.csv` (audit 5). Rows without an origin-mix note were not changed. This removes stale origin mixes from before the audit 3-4 country fixes (Albania 8% Greek / 6.5% Aromanian, Venezuela 12.6% Afro-Venezuelan, Bolivia 31% Quechua, São Tomé 'Fang', old Guinea-Bissau, Turkey 4.6% 'Arab (Turkey)'), and gives Ukrainian citizens/refugees the Razumkov 2017 mix (Ukrainian 0.92, Russian 0.06) instead of the 2001 census (Russian 0.18). Confidence of the affected rows is unchanged (medium for named countries). Fang (São Tomé) and the old Guinea-Bissau mix are gone. Not done: Roma (overlay proposed; INE ICOT 2023); White Brazilians shown as Spanish is fixed by D-041 (owner) at the next build.

## NUTS 3 regional mix (city detail, 4 Dec 2026)
- `pipeline.nuts3mix`: each of the 25 NUTS 3 regions splits its grid EU-born and non-EU-born into
  countries by its own foreign citizens (Eurostat census 2021 `cens_21ctz_r3`, in
  `data/raw/eurostat_fine/`), by IPF to the region's grid totals and the national migr_pop1ctz 2021
  counts (so national country totals are unchanged). Cells are assigned to NUTS 3 by centre (GISCO
  NUTS 2021). Each country's ethnic mix comes from the new `crosswalk.csv` blocks `PT|C|<ISO3>`
  (origin_mix, leaves >= 0.1% of the origin, renormalised per origin). The old class rows `PT|EU_OTH`
  and `PT|OTH` are still written but no longer used.
- Citizenship stays the proxy: `cens_21cob_r3` has country of birth per NUTS 3 too, but would give
  157,000 Angola-born and 65,000 Mozambique-born (mostly retornados) the Angolan / Mozambican mix.
- `crosswalk.csv` was regenerated (`python3 sources/PRT/adapter.py crosswalk`). The refresh of the
  origin mixes alone (old class rows, old vs new) moves Han -86% (China's build splits Han), Spanish
  -48% (Spain's build has Catalans, Andalusians ...), Germans +24%, Italians -9%, Ovimbundu -17%;
  dropping the class-level tail cut (REST_MIN) lowers the other non-EU groups by ~4%.

### Verification (build 4 Dec 2026)
- Final totals vs the 3 Dec build: Portuguese +0.1%, Pardo Brazilians -0.3%, White Brazilians +0.1%,
  Cape Verdeans -3.2%, English -1.0%, Ukrainians -1.4%, Romanians +1.1%, Hindi +2.2%, Bengali -1.1%;
  Italians -11.5%, Spanish -47%, Han -86%, Germans +22% (mix refresh, above).
- Regional distribution of dots vs the census citizenship table (index of dissimilarity across the
  25 NUTS 3, before -> after): Cape Verdeans 0.36 -> 0.06 (Lisbon AML 47 -> 79% of them, census
  81%), English 0.52 -> 0.21 (Algarve 7 -> 29%, census 49% of UK citizens), Ukrainians 0.23 -> 0.12,
  South Asians 0.24 -> 0.14, Brazilians 0.08 -> 0.08.
- Build 56 s (was 13 s), peak RSS 2.3 GB.

## Freguesia nationality (uploads 1, 4 Dec 2026)

`run()` now reads census 2021 nationality by freguesia; the 1 km grid adapter is kept as `run_grid()`.
See `docs/reports/city_detail/impl_uploads1.md`.

- Source: INE indicator 0014632 (Censos 2021, geography 2025, HM, all ages), owner upload
  `data/raw/prt/fine/nationality_by_country_by_freguesia_2021.csv`: 3,259 freguesias, T, PT, EST, 47
  named countries, 5 'other countries' columns, stateless (APA). The file's line breaks are literal
  '\n' text (handled by `read_freguesias`). INE: CC BY 4.0 with the source named.
- Boundaries: DGT CAOP 2025 (Continente, Madeira, Açores gpkg; sha256 in source.yaml), freguesias
  simplified to 10 m in `fine/caop/freguesias_caop2025_s10m.parquet`; every INE code has a polygon.
  Rescale group = municipality (first 4 digits; D-014).
- Foreign nationals (542,165) and stateless (149): each country -> its ethnic mix (crosswalk blocks
  `PT|C|<ISO3>`); 'other countries' columns split by the NUTS 3 citizenship table (cens_21ctz_r3).
- Naturalised (JUDGEMENT): per NUTS 3 and country, Portuguese nationals born there =
  cens_21cob_r3 - cens_21ctz_r3; the share (1 - PT_SHARE) is taken as naturalised immigrants with the
  country's mix, placed by that country's nationals (80%) and all foreigners (20%), capped at half of a
  freguesia's Portuguese nationals. PT_SHARE (share of ethnic Portuguese: retornados, emigrants'
  children): France, Switzerland, Luxembourg, Andorra 1.0; rest of Western Europe 0.95; Mozambique,
  South Africa, USA, Canada, Australia, NZ 0.9; Venezuela, Macau 0.8; Angola 0.75; Argentina, Uruguay
  0.7; India (Goa), Timor, Chile 0.5; Brazil 0.3; São Tomé 0.2; Cape Verde, Guinea-Bissau 0.1; Eastern
  Europe and the rest 0. Result: 186,712 naturalised (1.8%).
- Portuguese (`seu.portuguese`) = T - foreign - stateless - naturalised (residual). Rows under half a
  person are pooled per municipality on its largest freguesia.
- Overlays: the 2021-2025 newcomers are 11 rows in `taxonomy/overlays/growth_since_census.csv` (INE
  2025 estimates for BRA, IND, BGD, NPL; AIMA 2024 (via PORDATA's release) for AGO, UKR, PAK, CPV, GNB,
  STP, GBR; stock minus census 2021 nationals x 1.1045). Italy (AIMA 40,021) is left out: many are
  Italo-Brazilians. About 188k of the 2021-2025 foreign increase (other nationalities) is not
  attributed. PRT is in `POST_CENSUS_SKIP` (pipeline/overlay.py), and its rows in
  `displacement/refugees_by_country_2026.csv` (UKR 62,355) and `_migrants.csv` (BRA 574,195, IND
  93,683) were removed, so the stocks are not added twice. No `growth_regions.csv` rows: no regional
  table by nationality was reachable (INE's API answered 403 / timed out; the AIMA RIFA PDF failed TLS
  verification and then returned 503).

### Verification (build 4 Dec 2026)

- Adapter: total 10,343,066 = census; foreign 542,165 = census; per-freguesia totals within 0.93-1.07
  of the census (small-row pooling). Group-level grid ratio p5-p50-p95 1.095 / 1.103 / 1.107 (growth
  2021-2025).
- National, map (before, grid adapter): Portuguese 86.0% (87.4%); Pardo Brazilians 284k (258k); White
  Brazilians 174k (159k); Cape Verdeans 99k (66k); Ukrainians 88k (57k); Bengali 61k (23k); Afro-
  Brazilians 65k (58k); Forros 41k (16k); Ovimbundu 39k (14k); English 34k (67k: the grid adapter gave
  UK-born children of emigrants the British mix); Romanians 15k (38k); French 16k (30k). Growth overlay
  added 786k, short 0.
- Freguesias (source 2021 % / map before overlays % / map final %):

| Freguesia | Foreign nationals | BD+NP+IN+PK nationals vs South Asian groups | Bangladeshi vs Bengali | Cape Verdean | Brazilian | Final non-Portuguese |
|---|---|---|---|---|---|---|
| Arroios | 23.3 | 7.4 / 6.2 / 9.4 | 2.8 / 2.9 | 0.24 / 0.85 | 5.6 / 5.9 / 9.0 | 58.9 |
| Santa Maria Maior | 33.3 | 19.0 / 18.4 / 36.9 | 15.2 / 15.4 | 0.21 / 0.97 | 4.8 / 5.3 / 10.6 | 84.6 |
| Águas Livres (Amadora) | 13.9 | 1.0 / 0.9 / 1.0 | | 4.6 / 8.5 / 10.1 | 3.8 / 4.0 / 4.7 | 36.1 |
| Encosta do Sol (Amadora) | 11.9 | | | 1.8 / 3.6 / 4.2 | | |
| Venteira (Amadora) | 13.2 | | | 2.1 / 4.0 / 4.7 | | |
| São Teotónio (Odemira) | 44.7 | 31.6 / 22.6 / 45.3 | | | | 89.4 |

  Nepali nationals map to Nepal's mix (Khas Nepali about a third, Maithili, Bhojpuri, Magar, Tamang
  ...), so 'Nepali' dots are fewer than Nepal nationals and some go to Tibeto-Burman groups. Cape
  Verdean on the map includes naturalised Cape Verdeans (PT_SHARE 0.1), hence about twice the
  nationals. The final column includes the growth overlay; the dots inside the CAOP polygons agree with
  the counts (Santa Maria Maior 108 dots: Bengali 38.9%, Portuguese 20.4%; Águas Livres 415 dots: Cape
  Verdean 10.8%).
- Open: the growth overlay concentrates newcomers in 2021 enclaves (Santa Maria Maior goes from 62%
  to 15% Portuguese, Bengali 41%; São Teotónio 11% Portuguese). A regional total per district would
  spread them; INE 'população estrangeira com estatuto legal de residente' by municipality would be the
  source.

- D-063: India, Pakistan, Morocco, Senegal, Guinea and Nigeria are placeholders in the crosswalk (PT|C|<ISO3>; PRT
  overrides), split by municipality in taxonomy/overlays/convert_prt_diaspora.csv.
