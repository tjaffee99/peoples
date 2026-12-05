# New Zealand (NZL)

**Source.** Stats NZ 2023 Census, "2023 Census totals by topic for individuals by SA2" (ArcGIS Online
feature service of StatsNZGeospatial, layer 0 clipped to coastline): ethnicity grouped total
responses (level 1: European, Māori, Pacific Peoples, Asian, MELAA, New Zealander, Other nec, Not
elsewhere included) and the usually resident population, with SA2 2023 polygons in the same layer.
National SA2 sums equal Stats NZ's published 2023 totals (European 3,383,742; Māori 887,493; Asian
861,576; Pacific 442,632; MELAA 92,760).

**Why level 1.** The level-3 table by SA2 (Aotearoa Data Explorer dataflow CEN23_ECI_016,
"Ethnicity (detailed total responses level 3), age, and gender … SA2") exists, but its data endpoint
(api.data.stats.govt.nz) returns 401 without a Stats NZ subscription key (free registration at
portal.apis.stats.govt.nz). Datafinder downloads also need an account. With a key the upgrade is:
`GET https://api.data.stats.govt.nz/rest/data/STATSNZ,CEN23_ECI_016,1.0/2023..all.99.99` (header
`Ocp-Apim-Subscription-Key`), then split each SA2's level-1 counts by its own level-3 mix.

**Method.** Total responses are scaled to each SA2's persons (brief §5). Level-1 groups are split by
2023 national level-3 counts (rule 8; figures from Wikipedia's "Demographics of New Zealand", which
reproduces Stats NZ's table — a labelled mirror):
- European: NZ European 91.6 %, British and Irish 3.6, South African European 1.4 (`edn.white_zaf`),
  Dutch 0.9, Australian 0.9, other European 1.5 (`nwe.european_unspecified`).
- Pacific: Samoan, Tongan, Cook Islands Māori, Niuean, Fijian in proportion to their responses
  (smaller Pacific groups are absorbed; the five named groups' responses exceed the level-1 total
  because of multiple Pacific responses).
- Asian: Indian 33.9 %, Chinese 32.4, Filipino 12.6, Korean 4.5, other Asian 16.6 % →
  `unk.other_unspecified` (no pan-Asian leaf).
- MELAA → `unk.other_unspecified` (spans three L1s); New Zealander → `edn.new_zealander`.
Confidential cells (-999) count as 0. `rescale_group` = territorial authority 2023 (by the SA2's
representative point).

**Limits.** The split is uniform inside each level-1 group: Indian and Chinese dots are mixed in the
same proportion everywhere; Auckland's very different local Asian mixes are not shown. Treat this as
an interim Tier 1 (level 1 local, level 3 national).

**Check (build 2026-12-01: 52,290 dots).** Person shares after rescaling vs national response shares
(level-1 responses / all responses, 5.72 M): European groups 59.5 vs 59.1; Māori 15.1 vs 15.5;
Pacific 7.6 vs 7.7; Asian (Indian + Chinese + Filipino + Korean + other Asian) 15.1 vs 15.1;
New Zealander 0.75 vs 0.75. All within 1 pp. still_unlabelled_pop = 0.


## Audit 5 (1 Dec 2026): crosswalk changes

"Other Asian" (16.6% of Asian responses, 143,214) and MELAA (92,760) were `unk.other_unspecified` and
dissolved into the other groups. They are now split nationally by the 2023 detailed counts from Stats
NZ's place and ethnic group summaries (https://tools.summaries.stats.govt.nz/ethnic-group/<group>):
Japanese 19,488, Sinhalese 14,436, Vietnamese 14,157, Thai 12,858, Cambodian 11,514, Afghan 8,721,
Pakistani 8,094, Indonesian 7,614, Nepali 6,948, Sri Lankan nfd 5,100, Malay 4,797, Sri Lankan Tamil
4,221, Bangladeshi 3,552, Burmese 3,453, Lao 1,860, Eurasian 1,296, Chin 1,110, Karen 780 (rest of the
Asian remainder, incl. Asian nfd 12,645 and Southeast Asian nfd 8,235, → `unk.asian_unspecified`);
Middle Eastern 33,309 (Iranian 5,613, Israeli/Jewish 2,757, Iraqi 2,490, Lebanese 1,878, Egyptian
1,854, Turkish 1,779, Syrian 1,233, Assyrian 1,101, Kurd 990, Palestinian 390, rest → `mena.arab_unspecified`),
Latin American 38,154 (Brazilian 9,216 split white/pardo by estimate, Chilean 4,083, Argentinian 2,826,
Colombian 2,226, Mexican 1,965; the 15,861 nfd and others in proportion), African 21,795 (Zimbabwean
2,760, Somali 2,376, Ethiopian 2,148, Nigerian 1,365 …; nfd 6,402 and rest → `unk.african_unspecified`).
The split is still national inside each level-1 group (the per-SA2 level-3 table needs the API key).
Confidence: low (national split), high (counts).

- D-061: Indian stays a placeholder (NZL override) and is split by territorial authority in
  taxonomy/overlays/convert_nzl_diaspora.csv, raked to the national language mix kept in sources/NZL/diaspora_ind_national.json.
