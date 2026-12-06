# United States — notes

## Sources

- **2020 Census Detailed DHC-A**, table T01001 (bulk zip, no key needed). 2,996 population groups:
  30 detailed Hispanic origins and, for each race, detailed groups "alone" and "alone or in any
  combination" (AOIC). Published for tracts when a group's noisy count is at least 22.
  The group list and codes come from the *2020 Census Hispanic Origin and Race Iterations List* (xlsx).
- **2020 Census P.L. 94-171**, P1 (race, 63 categories) and P2 (Hispanic, and not Hispanic by race)
  for every tract, from the 51 state zips plus Puerto Rico. These give the tract population and an
  exact partition of it. The Census API needs a key from this machine; the bulk files do not.
- **ACS 2020-2024 5-year** B04006 (ancestry responses) and B04007 (ancestry specified / not) at tract,
  used only to split White people who wrote no origin (rule 8 second source).
- **Boundaries**: 2020 cartographic boundary tracts (cb_2020_us_tract_500k). 84,414 tracts in the 50
  states and DC; the island areas and Puerto Rico are left to their own grids/adapters.

## Method (one person, one dot)

Per tract, P1/P2 give these pools, which add up exactly to the tract population:

| Pool | Size (US) | Split by |
|---|---|---|
| AIAN alone, any Hispanic origin | 3.73 M | AIAN tribes "alone" |
| Hispanic, not AIAN alone | 60.6 M | 30 Hispanic origins (ethnicity question) |
| Not Hispanic, one race (W, B, A, NHPI, SOR) | 253.6 M | that race's detailed groups "alone" |
| Not Hispanic, two or more races | 13.5 M | 1/k to each of the k races, then AOIC − alone of that race's groups |

Details and choices:

1. **Indigenous identity first.** All AIAN-alone people (including 1.47 M Hispanic) go to tribes, because
   the DDHC-A tribe counts include Hispanic people (Maya, Aztec, Mexican American Indian, Taíno…) and
   the brief puts Indigenous identity ahead of the mestizo residual.
2. **Hispanic people by origin, whatever their race** (coordinator: keep it simple). Mexican →
   mix.mestizo_mex, Puerto Rican → mix.puerto_rican, Dominican → mix.mestizo_dom, Salvadoran →
   mix.mestizo_slv, Spaniard → seu.spanish, "Hispanic"/"Latino"/"Spanish"/other → mix.latino_unspecified,
   Argentinean → edn.argentine. Hispanic Black people (about 1.2 M) are not split out as Afro-Latino:
   no tract table crosses origin with race.
3. **Hispanic people in the race tables.** DDHC-A race groups count people of any origin. Hispanic people
   who ticked a race box with no write-in sit in that race's "…, not specified" group; that group is
   reduced by the tract's Hispanic people of that race alone (P1 − P2) before it is used for the
   non-Hispanic pool. Hispanic answers in the race question (SOR "Mexican", "Hispanic"…) are dropped
   from the race tables.
4. **Shortfall.** Published "alone" groups do not fill a pool: people who reported two groups of one
   race (German and Irish: 43.7 M White people nationally) are in no "alone" group, groups under 22 are
   suppressed, and some catch-alls ("Other European" 3.4 M, "Other White, specified" 3.0 M, Hispanic
   "Hispanic"/"Latino"/"All other" 4.3 M, "Other Sub-Saharan African") are published only for states.
   The shortfall is split between (a) the tract's multiple-response counts (AOIC − alone, halved because
   each such person gives about two responses) and (b) the county's "unseen" mass of each group
   (county count minus its tracts' published counts, plus state minus counties for state-only groups),
   in proportion to their sizes. Without this, the 4.3 M state-only Hispanic answers were all assigned to
   Mexican (39.9 M instead of 35.9 M).
5. **Multiracial people** (brief section 5): each P2 combination of k races gives 1/k of its people to
   each race, split by that race's AOIC − alone counts in the tract (county, state if none). This keeps
   the multiracial people in their reported groups instead of a "Mixed" leaf. SOR answers "Mixed",
   "Biracial", "Multiracial" go to mix.unspecified.
6. **No write-in.** White checkbox only → edn.white_usa, unless ACS moves them (below). Black checkbox
   only (14.3 M) → afd.unspecified (rule 7: unspecified leaf under the best-known parent; 83% of US Black
   people who wrote an origin wrote African American, but the rest are not split, rule 8). Asian →
   unk.asian_unspecified, NHPI → aun.pacific_islander_unspecified, SOR → unk.other_unspecified, AIAN →
   ind.american_indian_unspecified.
7. **ACS ancestry for White, no write-in.** The edn.white_usa count from "Other White, not specified" in
   each tract is multiplied by the tract's ancestry-reporting rate (B04007 specified / total) and that
   part is split by the tract's ancestry responses among European, "American" and new-nation ancestries
   (B04006; "American" → edn.american). The rest stays edn.white_usa. About 51.8 M of 70.4 M moved.
   Caveats: ACS is a sample with large tract MOEs, counts responses (up to two per person), covers all
   races, and people who wrote no origin in 2020 may differ from those who did. Connecticut's 2020-2024
   ACS uses planning regions; tracts are matched on the unchanged tract code.
8. **Sub-person rows.** The allocation produces about 70 M (tract, group) rows, most under one person.
   Rows under 5 people are randomly rounded to 0 or 5 (seeded by tract and group, unbiased), leaving
   4.5 M rows. A dot is 100 people and the pipeline's own rounding to dots is equally unbiased.
9. **Memory.** States are allocated one at a time (peak about 3.5 GB in the adapter). The generic
   polygon path of the pipeline could not run for the US: the WorldPop grid is 430,706 columns wide
   (the Aleutians cross 180°) with 212 M populated cells, so `load_cells` (2,048 full-width rows at a
   time, 3.5 GB per read) and `fill_unlabelled` (x/y of every cell) were OOM-killed twice. The adapter
   therefore labels the cells itself (`label_cells`: same rules — tract containing the cell centre,
   nearest labelled cell within 5 km, cell-less tracts merged into the unit at their representative
   point — but in 256-row blocks split into column clusters) and returns `labels`/`label_units`.
   `data/interim/USA/cells.npz` (the pipeline's own cache format) was written once by a reader using
   256-row blocks. Build peak RSS was still 12.2 GB (dot sampling over 212 M cells): run it alone.
10. **Rescaling.** rescale_group = county (D-014). Tracts are about 3,900 people.

## Crosswalk

`crosswalk.csv` is generated by `build_crosswalk.py` (MAP for non-AIAN groups, keyword rules for the
1,187 AIAN groups; Alaska rules only for groups under the Alaska Native header). Codes are
"<block>|<group>" for blocks HISP, W, B, AIAN, A, NHPI, SOR, plus "ACS|<ancestry>". Regional
(starred) groups are subtotals and are not used.

National-origin answers that span several L1s use the country's majority or "unspecified" leaf:
Chinese → eas.han.unspecified, Asian Indian → sas.indian_unspecified, Nigerian → waf.nigerian_unspecified,
Congolese → bnt.congolese_drc_unspecified, Sudanese → mena.sudanese_arab (low), Bosnian → eeu.bosniak
(low), Kosovan → seu.albanian_people, Israeli → mena.jewish_unspecified, Iraqi → mena.iraqi_arab,
Malaysian/Bruneian → aun.malay, Singaporean → eas.han.unspecified, Bhutanese → sas.nepali (Lhotshampa
refugees), Guyanese/Surinamese → sas.indo_caribbean, Brazilian → mix.pardo_bra, Belizean →
mix.mestizo_blz, Mauritanian → mena.haratin, Sikh → sas.punjabi (religion answer).

Leaves I would want (not added; existing leaves used meanwhile):
- `mix.cuban_unspecified` "Cuban, unspecified" — Cuban origin (2.2 M) now uses edn.blanco_cub.
- Tribes over 2,000 people (alone) that fall into ind.other_north_american: Chumash, Yurok, Karuk,
  Klamath, Hupa, Pomo, Miwok, Haliwa-Saponi, Catawba, Costanoan (Ohlone), Miami, Acjachemem (Juaneño),
  Tongva (Gabrieleño), Otoe-Missouria, Gros Ventre, plus confederations (Warm Springs, Grand Ronde,
  Siletz, Colorado River Indian Tribes). Omaha, Nez Perce, Pawnee, Ponca and Wampanoag are listed as
  alt names of ind.other_north_american, so they were left there on purpose.

## Results (build 2026-12-01)

3,463,984 dots; grid 346.4 M (2025) vs census 331.4 M (2020). Unlabelled grid population 26,647,
of which 74 stayed unlabelled (national mix); 116 tracts own no populated cell and were merged into a
neighbour. Rescale ratio by county p5/p50/p95 = 0.77 / 0.96 / 1.12. 392 leaves used.

National shares on the map vs the 2020 census (DDHC-A national; "alone" = single group, AOIC = alone
or in any combination):

| Leaf | Map | Census | Note |
|---|---|---|---|
| mix.mestizo_mex | 11.11% | 10.82% (Mexican origin) | +0.3 pp: 2025 grid grew faster in Hispanic counties |
| mix.puerto_rican | 1.70% | 1.69% | |
| edn.blanco_cub (Cuban) | 0.72% | 0.68% | |
| mix.mestizo_slv / mix.mestizo_dom / mix.ladino_gtm | 0.71 / 0.64 / 0.50% | 0.71 / 0.66 / 0.50% | |
| afd.african_american | 7.11% | 6.67% alone, 7.41% AOIC | multiracial shares added |
| afd.unspecified (Black, no write-in) | 4.34% | 4.32% | |
| nwe.english | 12.60% | 7.70% alone, 14.04% AOIC | see below |
| nwe.german_people | 11.02% | 4.66% alone, 13.57% AOIC | see below |
| nwe.irish | 8.79% | 3.29% alone, 11.65% AOIC | see below |
| seu.italian_people | 4.22% | 2.00% alone, 5.07% AOIC | see below |
| eeu.polish | 2.00% | 0.81% alone, 2.59% AOIC | see below |
| edn.white_usa | 6.08% | (no census figure) | White no write-in not moved by ACS, plus "Other White, specified" |
| edn.american | 1.68% | (ACS only) | |
| sas.indian_unspecified | 1.45% | 1.33% alone | multiracial shares |
| eas.han.unspecified | 1.44% | 1.25% alone, 1.57% AOIC | multiracial shares, plus Singaporean |
| aun.filipino_unspecified | 1.19% | 0.93% alone, 1.34% AOIC | multiracial shares |
| ind.navajo | 0.11% | 0.10% alone | |
| aun.native_hawaiian | 0.11% | 0.06% alone, 0.21% AOIC | multiracial shares |

Differences over 1 pp are all European groups. They are expected: the census "alone" count excludes
the 43.7 M White people who wrote two or more origins (German and Irish…) and multiracial people, and
the 51.8 M White people who wrote no origin are split by ACS ancestry. Every European leaf falls
between its census "alone" and "alone or in any combination" share. The map's figures are
1/k-weighted persons, not response totals.

L1 shares: Northern and Western European 41.0%, Mestizo and mixed 17.9%, African diaspora 12.1%,
European-descended new nations 9.0%, Southern European 5.2%, Eastern European 4.1%, East Asian 2.3%,
Indo-Aryan South Asian 1.9%, Indigenous American 1.8%, Austronesian 1.5%, unknown 0.9%.

D-054: Nigerian, Ghanaian and Ethiopian answers stay unspecified through resolve and are split by
county in taxonomy/overlays/convert_us_diaspora_origins.csv; part of mix.ladino_gtm becomes Maya,
Xinka and Garifuna there too (scripts/make_us_diaspora_origins.py, docs/reports/us_diaspora_origins_2026_12.md).

D-055: Pakistani answers stay sas.pakistani_unspecified through resolve and are split by county in
taxonomy/overlays/convert_us_pakistani_origins.csv (scripts/make_us_pakistani_origins.py).
