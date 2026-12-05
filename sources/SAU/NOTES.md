# Saudi Arabia (SAU) — notes

Census 2022 (GASTAT) via the GLMM database (stats.gov.sa is a JS app; portal.saudicensus.sa and
data.gov.sa unreachable). Saudi/non-Saudi by region (13; table 9681) and non-Saudis by country of
citizenship nationally (Arab 10430, non-Arab Asian 11033, sub-Saharan African 10249, European 11031;
these cover 99.66% of non-Saudis; the rest → `unk.foreign_unspecified`). Two-level: each region's
non-Saudi total takes the national citizenship mix. Each nationality → origin_mix (all origins had
builds at build time). Regions are placed with model_regions (D-020).

Check: Saudi 58.28 vs 58.41. Largest foreign groups: Bengali 7.0 (Bangladesh 2.12 M), Yemeni 5.6,
Egyptian 4.2, then India's and Pakistan's mixes.

**Known problem (selective emigration).** Indian nationals in the Gulf come disproportionately from
Kerala, Tamil Nadu, Andhra/Telangana, UP and Bihar; India's whole-country mix is applied (Hindi,
Marathi, Bengali ...). A cited `diaspora_overrides.csv` row set (e.g. from MEA e-Migrate clearances
by state, or the Kerala Migration Survey) would fix this; none was added here. Same for Pakistan
(Punjab/KP-heavy) and the Philippines.

- D-064: Indians and Pakistanis are placeholders (overrides), split by region in
  taxonomy/overlays/convert_gulf_diaspora.csv; the cited national mixes are in diaspora_ind_national.json and
  diaspora_pak_national.json.
