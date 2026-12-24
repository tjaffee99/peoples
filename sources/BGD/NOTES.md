# Bangladesh (BGD) — notes (national targets only, Tier 4)

`national_targets.csv` (new, audit 5, 1 Dec 2026) replaces the EPR 2021 sizes and the UN DESA migrant
fill used by the homeland-map model. Shares sum to 1, so groups not listed get no one.

## What changed

- **Ethnic minorities from the 2022 census.** BBS Population and Housing Census 2022, Preliminary
  Report pp. 33-34, counts 1,650,159 people in 50 named ethnic groups (1.0% of 165,158,616). The old
  model put the Chittagong Hill Tracts peoples at about 1.65x the census (EPR lump split by homeland
  polygons: Chakma 837k vs 483k, Marma 390k vs 224k, Tripuri 270k vs 157k, Mru 90k vs 52k) and had
  almost no plains minorities (Santal 434, Oraon 176, Munda 117; no Garo, Khasi, Koch, Rakhine).
  Every census group now has its count, on an existing leaf:
  Santal, Oraon (Kurukh), Munda, Garo, Khasi, Koch, Rakhine, Hajong, Bhumij, Mahali, Mal Pahari,
  Kharia, Kol, Turi, Sabar (Sora), Kondo (Kondh), Kharwar, Ho, Bhil, Lusai (Mizo), Bom (Bawm), Khumi,
  Chak (Kadu), Patro (Tiwa), Khyang and Pankho (other Kuki-Chin), Boraik (Nagpuri/Sadri), Kurmi
  Mahato (Kurmali), Gurkha (Nepali).
- **Groups without a leaf** (all below the 50,000 threshold): Barman 44,657 → `tbu.other` (Bodo-Koch
  origin); Monipuri 22,978 split 45/55 between `tbu.meitei` and `sas.bishnupriya` (estimate; the
  census does not split them); Bagdi, Malo/Ghasimalo, Bedia, Banai, Bhuimali, Dalu, Gonju, Gorait,
  Hudi, Kora, Lohar, Musahar, Rajoar, Teli and the table's "Others" (68,538) → `dsa.other_adivasi_other`
  (129,385 in all).
- **Rohingya** (not in the census): UNHCR 1,148,529 (July 2025), added to the denominator.
- **Urdu-speaking "Biharis"**: about 300,000 (estimate within the commonly reported 250,000-500,000;
  the map had 346,000), taken out of the Bengali remainder.
- **No UN DESA migrant fill.** With a targets file and no `unk.foreign_unspecified` row the build adds
  no migrants. This removes the model-imputed UN stock rows the audit flagged (Vietnamese 32k, Khmer
  26k, Bahraini 20k, Japanese 18k, Norwegian 16k, English 30k, Brazilians 16k, Nepal-origin 54k,
  Thai, Singapore Chinese); the census counts all residents, and Bangladesh's foreign-born are
  overwhelmingly partition-era India-born Bengalis/Biharis already in the remainder.

## Regional Bengali groups (D-051, Dec 2026)

The targets keep Sylheti and Chittagonian inside `sas.bengali` (the census does not ask), so the
map showed 700 Sylheti and 200 Chittagonians. `taxonomy/overlays/convert_regional_subgroups.csv`
now shows 90% of Bengalis in Sylhet division as `sas.sylheti`, and 85% (Chattogram) and 90% (Cox's
Bazar) as `sas.chittagonian`: about 9.8 M and 10.3 M. Emigrants take the new national mix unless a
diaspora override applies (UK, Gulf, USA, Canada). Eastern Mymensingh (Kishoreganj, Netrokona haor)
shares Sylheti features but is left as Bengali.

## Not done / wanted (taxonomy/proposed/south_asia_notes.md)

- **Placement.** Rohingya have no GREG homeland in Bangladesh, so the model spreads them where their
  closest relatives (Bengali) live; UNHCR's register puts all of them in the Cox's Bazar camps
  (Ukhia and Teknaf, plus Bhasan Char). Plains minorities likewise borrow homelands. Division or
  district counts (census 2022 district ethnic tables) would need a region-level model (code change).

Confidence: high for census groups; low for the Monipuri split, Urdu-speakers and the "other" pool.

## Sources

- BBS, Population and Housing Census 2022, Preliminary Report (August 2022), pp. 33-34,
  https://sid.portal.gov.bd/sites/default/files/files/sid.portal.gov.bd/publications/01ad1ffe_cfef_4811_af97_594b6c64d7c3/PHC_Preliminary_Report_(English)_August_2022.pdf
  (table as reproduced in Wikipedia "Ethnic minorities in Bangladesh"; matches the national report
  Table P29 figures within a few people).
- UNHCR Bangladesh operational data portal, Rohingya refugee response (July 2025).

## Before (data/stats, 1 Dec 2026 build) and after (targets, before overlays and resolution of unk.*)

| Before | % | After | % |
|---|---|---|---|
| sas.bengali | 97.93 | sas.bengali | 98.14 |
| sas.rohingya | 0.71 | sas.rohingya | 0.69 |
| tbu.chakma | 0.48 | tbu.chakma | 0.29 |
| tbu.marma | 0.22 | sas.urdu | 0.18 |
| sas.urdu | 0.20 | tbu.marma | 0.13 |
| tbu.tripuri | 0.15 | tbu.tripuri | 0.09 |
| tbu.mru | 0.05 | dsa.other_adivasi_other | 0.08 |
| tbu.tanchangya | 0.04 | dsa.santal | 0.08 |
| msea.viet | 0.02 | dsa.oraon | 0.05 |
| nwe.english | 0.02 | tbu.garo | 0.05 |
