# Australia (AUS)

**Source.** ABS Census 2021 General Community Profile DataPack at SA1 (61,845 units): G01 Indigenous
status and G08 Ancestry (total responses). G08 "Other ancestry" is split with Table 4 (ancestry by
state, full classification, ~330 ancestries) of the ABS Cultural diversity data summary 2021.

**Method.**
1. Indigenous persons (G01): Aboriginal → `pma.aboriginal`, Torres Strait Islander →
   `pma.torres_strait_islander`, both → 50/50 (self-identification).
2. Remaining persons = total − Indigenous. They are spread over the SA1's G08 responses, excluding
   "Australian Aboriginal" (already counted via G01), and scaled to sum to the persons (brief §5).
   Ancestry not stated → `unk.no_response`.
3. G08 "Other" responses: split by the state's mix of every Table 4 ancestry outside the 30 G08
   categories (codes `T4|…`). Other Territories (state 9) use the national column. Table 4's residual
   sums to 3.73 M responses against 3.51 M in G08 "Other" (ABS perturbation and table differences);
   only the shares are used.
4. Units: SA1 2021 polygons; `rescale_group` = SA3 (D-014). 52,883 persons in "no usual address",
   migratory and offshore SA1s have no polygon and are dropped.

**Check (build 2026-12-01: 268,056 dots).** Shares of people vs Table 4 response shares (national):
English 23.6 vs 24.0; Australian 21.4 vs 21.7; Irish 6.8 vs 6.9; Scottish 6.1 vs 6.2; not stated 4.6
vs 4.5; Chinese 4.3 vs 4.0; Italian 3.2 vs 3.2; German 2.9 vs 2.9; Indian 2.4 vs 2.2. Aboriginal and
Torres Strait Islander: 2.9 + 0.2 % from Indigenous status (persons) vs 2.1 % "Australian Aboriginal"
ancestry responses; the difference (<1 pp) is the change of basis (self-identified status, one per
person). ABS's own "% of people reporting" figures (English 33.0 %, Australian 29.9 %) are higher
because people give up to two ancestries; the map splits each person (1/k).

**Choices to review.** Sikh → Punjabi (medium); Sudanese → `nsa.unspecified` (most Sudanese-ancestry
Australians came from what is now South Sudan); South African → `edn.white_zaf`; Mauritian →
`sas.indo_mauritian`; Singaporean → Han; Brazilian/Cuban → white leaves; Guyanese → mixed Guyanese;
Asian/Creole "so described" → `unk.other_unspecified`; African "so described" → `bnt.unspecified`.
Leaves that would help: Timorese, Malaysian, Sudanese and South African "unspecified" leaves; an
Anglo-Burmese leaf (now `mix.other`).


## Audit 5 (1 Dec 2026): crosswalk changes

- `T4|Torres Strait Islander` → `unk.no_response`. Torres Strait Islanders were 10.5% of the Indigenous
  dots (103k) against about 6.4% from G01 with the 50/50 rule (ABS 2021: 4.2% TSI only, 4.4% both, of
  812,728). Cause: Indigenous persons come from G01, but the Table 4 "Torres Strait Islander" ancestry
  responses (mostly from Indigenous persons) were also drawn for non-Indigenous persons through the
  G08 "Other" split. TSI now come only from G01. Confidence medium.
- `T4|Bhutanese` → Ngalop 0.54 / Sharchop 0.40 / Nepali 0.06 (was all Nepali). ABS QuickStats 2021,
  Bhutan-born (12,002): ancestry Bhutanese 9,334, Nepalese 2,586; Buddhism 64.2%, Hinduism 26.2%.
  Most "Bhutanese" answers come from recent Drukpa migrants; Lhotshampa mostly answer Nepalese.
  Split by sources/BTN Ngalop:Sharchop (estimate, low).
- `T4|Mauritian` → Mauritian Creole 0.80 / Indo-Mauritian 0.15 / Franco-Mauritian 0.05 (was all
  Indo-Mauritian). ABS QuickStats 2021, Mauritius-born (25,981): ancestry Mauritian 13,673, French
  5,674, Indian 3,873, Chinese 2,751; Catholic 59.2%, Hindu 12.9%, Islam 3.2% (estimate, low).
- `T4|Timorese` → Timor-Leste 2015 census mother-tongue mix (Tetum 0.37, Mambai 0.17, Makasae
  0.11 …) instead of `aun.unspecified`. ABS QuickStats Timor-born: Chinese 5,676 and Timorese 5,086
  answers, so "Timorese" answers are indigenous Timorese (low).

Sources: https://www.abs.gov.au/census/find-census-data/quickstats/2021/7102_AUS,
https://www.abs.gov.au/census/find-census-data/quickstats/2021/9214_AUS,
https://www.abs.gov.au/census/find-census-data/quickstats/2021/5206_AUS,
https://www.abs.gov.au/statistics/people/aboriginal-and-torres-strait-islander-peoples/aboriginal-and-torres-strait-islander-people-census/2021,
https://pmc.ncbi.nlm.nih.gov/articles/PMC9411783/ (TLS mother tongue).

- D-061: Indian, Lebanese, Sri Lankan and Pakistani answers stay placeholders (AUS overrides) and are split by LGA in
  taxonomy/overlays/convert_aus_diaspora.csv; Indians by languages used at home, raked to the national mix kept in
  sources/AUS/diaspora_ind_national.json.
