# United Kingdom (GBR) — notes

Census 2021 (England and Wales, Northern Ireland) and Scotland's Census 2022; see adapter.py for the method.

## Audit 5 (1 Dec 2026): crosswalk.csv edits

- **Mixed categories kept as mixed** (docs/known_issues.md: census mixed categories are kept). TS022 'White and Black
  Caribbean' (513,042 in E&W), 'White and Asian (unspecified)' (488,225) and 'White and Black African' (249,596) map to the
  proposed leaves `mix.white_black_caribbean_gbr`, `mix.white_asian_gbr`, `mix.white_black_african_gbr`
  (taxonomy/proposed/europe_new_leaves.csv); they were split 50/50 into British and Afro-Caribbean / South Asian / African,
  which put about 1.5M mixed people into other groups and inflated Afro-Caribbean. Other two-group write-ins under 'Other
  Mixed' (Black and White, White and Arab, Chinese and White …) map to `mix.mixed_gbr`. Until the leaves are merged, the
  build will reject the three new ids.
- **Black African, no country written in** ('African unspecified' 613,547 in E&W, 'Any other', 'Portuguese'; Scotland's
  African codes; NI 'Black African'): national distribution of the named Black African write-ins of TS022 (750,600 people:
  Nigerian 36%, Somali 23%, Ghanaian 15%, Zimbabwean 6%, Eritrean 3%, Congolese 3% …) instead of `unk.african_unspecified`.
  The resolve step spread those answers over the unit's African groups other than national-origin answers, i.e. mostly Somali,
  Eritrean and Sudanese: 953k Somali on the map against 177k Somali ethnic or national identities (ONS). It also removes the
  'Black South African' (161k) and 'Nilotic and Saharan, unspecified' (117k) artefacts. A pipeline fix is proposed in
  taxonomy/proposed/europe_notes.md; after it, these rows could go back to the unspecified leaf to keep local detail.
- **White, European origin not named** ('European Mixed' 646,118 and 'Other White, White unspecified' 211,287 in E&W; Scotland
  'Other White'): national distribution of named European write-ins (Polish 29%, Romanian 16%, Italian 7%, Lithuanian 5% …);
  'Other Eastern European' (166,179) that of named Eastern European write-ins. These were 'European, unspecified' (1.16M) and
  'Eastern European, unspecified' (180k).

Not done (see europe_notes.md): NI 'White' split by national identity; Nigerian, Sri Lankan and Iraqi/Arab diaspora mixes;
'Other Black' stays a continent-only answer resolved by the unit's mix (D-033).

Sources: ONS Census 2021 TS021 and TS022 (England and Wales, country level, data/raw/gbr/ts022/census2021-ts022-ctry.csv).
Confidence: high for the mixed categories, low for the national distributions.

D-058: Indian, Pakistani, Nigerian, Ghanaian and Ethiopian answers stay unspecified through resolve and
are split by upper-tier local authority in taxonomy/overlays/convert_gbr_diaspora.csv, which also turns
part of Mestizo Mexicans Indigenous (scripts/make_gbr_diaspora_splits.py).
