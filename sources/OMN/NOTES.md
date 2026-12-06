# Oman (OMN) — notes (national targets only, Tier 4)

`national_targets.csv`: Omanis 56.8% (NCSI mid-2024 via GLMM 11432); the 43.2% expatriates split by
NCSI 2018 population by country of citizenship (selected nationalities: India, Bangladesh,
Pakistan, Egypt, Philippines, Uganda, Sri Lanka, Nepal, Tanzania, Indonesia, Ethiopia; the
remaining 5.9% → `unk.foreign_unspecified`), each converted to leaves with origin_mix(…, "OMN") when
the file was written (2026-12-01). Regenerate after the origin countries are rebuilt.
Omani/expatriate counts by wilaya (2021-2023, GLMM 10857) were downloaded but not used: the only
boundaries at hand (geoBoundaries OMN ADM1, 2010) predate the 11 governorates. An adapter on wilaya
boundaries would be the upgrade. India's whole mix is applied (Kerala bias not corrected).

## Audit 5 (2026-12-01): file regenerated

The 2018 split froze India's whole national language mix (Malayali 0.65%, Bhil/Gond/Santal 0.8%) and an old Bangladeshi share.
- Omanis 56.8% as before (NCSI mid-2024), of whom Omani Baluch 6.5%: Peterson ('The Baluch Presence in the Persian Gulf', 2013,
  pp. 232-233) estimates 205,000-245,000 on the 2010 base; midpoint scaled by the growth of Omani nationals (1,957,336 in the 2010
  census → 2,955,171). LOW CONFIDENCE.
- Expatriates: NCSI expatriate workforce May 2025 (Oman Observer/Zawya): 1,810,354; Bangladeshi 623,186, Indian 507,695, Pakistani
  318,208. Bangladeshi and Pakistani workers are taken as residents (few dependants) → 12.0% and 6.1% of the population; the rest of the
  expatriates are split between Indians (14.7%) and others by worker counts. Others split by UN DESA 2024 Oman stock (Egypt, Philippines,
  Sri Lanka, Sudan, Tanzania, Nepal, Jordan).
- India, Bangladesh, Pakistan, Sri Lanka, Philippines, Nepal, Tanzania are national-origin leaves now, so they resolve with the Gulf
  origin overrides (OMN,IND: Malayali ~20% of Indians ≈ 3% of Oman, close to the Kerala Migration Survey 2023's 137,874) instead of
  frozen national mixes. No `unk.foreign_unspecified`.
Not added: Shahri/Jibbali (20,000-30,000, below the 50,000 threshold; inside Omani).

### Before and after (audit 5)

| Before (docs/compositions.csv) | % | After (national_targets.csv, before resolution of unk.* and national-origin leaves) | % |
|---|---|---|---|
| mena.omani | 56.82 | mena.omani | 50.27 |
| sas.bengali | 16.71 | sas.indian_unspecified | 14.67 |
| sas.hindi | 4.80 | sas.bangladeshi_unspecified | 11.98 |
| sas.punjabi | 2.59 | iac.baloch | 6.53 |
| sas.urdu | 1.22 | sas.pakistani_unspecified | 6.12 |
| sas.marathi | 1.15 | mena.egyptian.unspecified | 3.30 |

- D-064: Indians and Pakistanis are placeholders (overrides), split by region in
  taxonomy/overlays/convert_gulf_diaspora.csv; the cited national mixes are in diaspora_ind_national.json and
  diaspora_pak_national.json.
