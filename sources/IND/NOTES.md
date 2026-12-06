# India (IND) — notes

## Sources

- **Census 2011 C-16** *Population by mother tongue*, one XLSX per state/UT from the ORGI NADA
  catalogue (catalog 10191–10226). Rows: state, district, sub-district; each scheduled or
  non-scheduled language (`LLL000`), its detailed mother tongues (`LLLnnn`) and a per-language
  "Others" row (`LLL999`); a final "124 OTHERS" row has no detail. The adapter uses the detailed
  rows (plus "124 OTHERS"), so Hindi is split into Bhojpuri, Rajasthani, Chhattisgarhi, Magahi,
  Haryanvi, Marwari … and only "Hindi" proper (322M) stays `sas.hindi`. Detail + lone headers sum to
  1,210,854,977 = census total.
- **A-11 Appendix** *District-wise Scheduled Tribe population* (catalog 43004–43033): each named
  tribe by district. Nagaland's "Naga" row (505) is the total of its listed sub-tribes and is dropped.
- **PCA 2011 sub-district file** (catalog 42558): total and ST population per sub-district (to spread
  district tribe counts, R16) and a check of C-16 totals (identical except Shajapur, below).
- **Boundaries**: SHRUG 2.0 open sub-district polygons (Development Data Lab, CC BY-NC-SA 4.0), with
  Census 2011 codes, fetched from the ramSeraph/indian_admin_boundaries GitHub release
  `census-2011` (GitHub release downloads work from this machine although github.com pages do not).
  DataMeet `maps` (git clone works) has only 2011 *district* polygons. A BharatMaps (NIC) 2011
  sub-district layer in the same release also carries census codes but lacks 53.8M people's units
  (all "Area not under any Sub-district" polygons) and has no stated licence; SHRUG covers every
  C-16 unit except 23 town remainders. If the non-commercial licence matters, the BharatMaps layer
  (`SubDistricts_2011.parquet`) is the fallback.

## Method

1. Mother tongue → leaf via `crosswalk.csv` (`MT|<code>`, state override `MT|<state>|<code>`;
   basis `language`). Notable calls:
   - "Hindi: Others" (16.7M, 14.9M of them in Bihar) → `sas.other`. Not split into Bajjika/Angika (rule 8).
   - "Pahari" → `sas.himachali` in Himachal, `sas.pahari_pothwari` in J&K, `sas.unspecified` in Uttarakhand.
   - "124 Others" → `unk.other_unspecified`, but `tbu.unspecified` in Arunachal and Nagaland, where
     every small language is Tibeto-Burman (Nagaland's 241k are likely mostly Sumi: Sema mother
     tongue is only 10.8k against 236k Sema tribe members).
   - "Angami: Others" (112k, Nagaland) → `tbu.naga.unspecified`; Paola (Poumai Naga) → `tbu.naga.other`.
   - English (260k) and Sanskrit → `sas.indian_unspecified`; Arabic → `mena.arab_unspecified` (low).
   - Bhili group: Wagdi, Barel, Vasava, Pawri, Tadavi, Garasia → `dsa.bhil`; Bhilali → `dsa.bhilala`.
   - Lamani/Lambadi, Banjari, Sugali, Gorboli → `sas.lambadi`; Sadri/Nagpuria → `sas.nagpuri`.
2. **R16 (Scheduled Tribes override language).** Each named tribe (`ST|<state>|<code>`, basis
   `official_category`) is spread from its district to the district's sub-districts by PCA total-ST
   population. In each sub-district the tribe is first taken from speakers of its own language —
   mother tongues mapping to the same leaf, plus `also_own:` leaves in the crosswalk note
   (`Bhil, Bhilala, Barela, Patelia` also claims Bhilali speakers; `Lodha, Kheria, Kharia` claims
   Kharia speakers). The remainder is taken pro rata from every other remaining mother tongue of the
   sub-district. Tribes are processed largest first. Totals: 98.29M named ST; 36.7M found among
   own-language speakers; 61.6M taken pro rata; no overflow.
3. Not overridden (basis `language` rows in the crosswalk, group_id unused): caste-like ST
   categories without a leaf — Karnataka "Naikda, Nayaka…" (3.30M, the Kannada-speaking
   Valmiki/Beda Nayaka), Marati (South Kanara), Maratha (Coorg), Gujarat's Bharwad/Charan/Rabari of
   the Gir nesses, J&K Sippi, Lakshadweep islanders (4 named) — 3.45M in all. About 6.3M ST people
   are not named by tribe ("generic tribes") and stay with their mother tongue.
4. Tribes without a specific leaf: `dsa.other_adivasi_other` (125 state-tribe rows, 4.54M: Andh,
   Dhanka/Tadvi, Pardhi, Koli Dhor, Bharia Bhumia, Saur, Binjhwar, Bagata, Patelia, Damor, Gawda,
   Velip, Kunbi of the Dangs …); `tbu.unspecified` in the north-east. Siddi (African descent,
   Gujarat/Karnataka/Goa, ~20k) → `bnt.unspecified` (low).
5. **Units.** Key = `<district>_<sub-district>` (Mizoram's part-sub-districts span districts).
   "Area not under any Sub-district" (`dt_99999`, statutory towns) has a SHRUG polygon in Kolkata,
   Mumbai, Mumbai Suburban, Chennai and three Karnataka districts (Bangalore among them), but not
   in 23 districts (West Bengal, Tripura, Uttara Kannada): there the C-16 and PCA counts are
   spread over the district's sub-districts by their C-16 urban population. Shajapur (MP): C-16
   reports sub-districts 03518–03522 inside 03523 Kalapipal (sum equals PCA), so the six polygons are
   merged. SHRUG polygons with no census counts: `000_00000` (J&K area outside census coverage),
   `468_00000` (Rann of Kachchh), `328_99998`, `329_99998`; their cells join the nearest unit within
   5 km or take the national mix.

## Checks

Build 2026-12-01: 14,574,425 dots; grid 1,457.4M (2025) vs census 1,210.9M (2011); 5,960 units
(7 Lakshadweep islands own no grid cell and hand their counts to a neighbouring island unit);
`still_unlabelled_pop` 18,193 (national mix). Build time 160 s.

National shares, build (2025 grid) vs adapter output (2011, after R16) vs raw C-16 mother tongue:

| leaf | build | 2011 after R16 | C-16 alone |
|---|---|---|---|
| sas.hindi (Hindi + Khari Boli) | 25.83 | 25.53 | 26.62 |
| sas.bengali | 7.21 | 7.73 | 7.97 |
| sas.marathi | 6.71 | 6.35 | 6.86 |
| dsa.telugu | 6.13 | 6.45 | 6.70 |
| dsa.tamil | 5.18 | 5.63 | 5.69 |
| sas.bhojpuri | 4.21 | 4.09 | 4.18 |
| sas.gujarati | 4.16 | 3.96 | 4.56 |
| sas.urdu | 3.75 | 4.11 | 4.19 |
| dsa.kannadiga | 3.46 | 3.57 | 3.60 |
| sas.odia | 2.21 | 2.42 | 2.84 |
| dsa.bhil | 1.44 | 1.43 | (ST Bhil 1.41) |
| dsa.gond | 1.19 | 1.11 | (ST Gond 1.10) |

No leaf differs from the source by more than 1 percentage point. The differences have two causes:
(1) R16 takes 61.6M tribe members pro rata from other mother tongues (Hindi −1.1 pp before
rescaling; Odia and Gujarati lose most in relative terms because tribes there mostly report the
regional language); (2) rescaling to the 2025 grid per sub-district changes shares by differential
growth (south and east lose, Hindi belt, Maharashtra and Rajasthan gain).

Unit ratio grid/census has median 1.15 (2011→2025 growth); 4,089 units are off by more than 15%
because of that growth, and 247 units (53M census people) have ratios below 0.5 or above 2.5:
fast-growing urban fringes (Bangalore South 10.7, Faridpur-Durgapur 6.9) and a few polygons that do
not fit the census unit (Vijayawada Urban 0.01, whose people are drawn in the surrounding rural unit's
polygon with that unit's mix).

## City detail (4 Dec 2026): rural and urban parts, tribal villages

Plan: `docs/reports/city_detail/audit_asia.md` rank 2; report `docs/reports/city_detail/impl_h.md`.

**Units are now the rural and the urban part of each sub-district** (labels instead of polygons;
9,115 parts with people, rescale group = the sub-district, D-014):

- *Counts.* C-16 gives every mother tongue by rural and urban population per sub-district, and the
  PCA gives total and ST population by rural and urban; both are now read by part. Statutory towns
  outside every sub-district without a polygon (`dt_99999`) are spread over the district's urban
  parts. R16 runs per part: each tribe's district count is spread over the parts by their ST
  population and taken from the part's own languages. National counts move by less than 1% except
  Nagpuri −2.7%, Mewari −1.9%, Malvi −1.2% (tribes now taken from the rural languages they live among).
- *Cells.* The sub-district polygon as before; inside it, the densest WorldPop cells holding the
  2011 urban share of the sub-district's grid people form the urban part (towns have neither open
  polygons nor points: the SHRUG town polygons are CC BY-NC-SA and not downloaded, the census
  village points have no towns). 6.5M cells, 421.6M grid people (28.9%; census 2011 urban 31.1%).
  2,805 parts own no cell (mostly the urban part of sub-districts without towns, which has no counts);
  counts of a part without cells, if any, go to the other part. Lakshadweep's seven island polygons own no cell, as before.
- *Effect.* Urban parts carry the urban mother tongues: Urdu 7.1% of urban vs 2.4% of rural people,
  Sindhi 0.33 vs 0.03, Gujarati 5.1 vs 3.8, Gond 0.34 vs 1.55, Bhil 0.33 vs 1.92, Bhojpuri 1.5 vs 5.4.
  Malegaon: urban part 71% Urdu, rural part 0.3%. Aurangabad (MH): urban 22% Urdu, rural 10%.

**Tribal villages (refine_fine).** Inside each rural part, every WorldPop cell takes the nearest
inhabited census 2011 village point (540,244 villages; `data/raw/ind/fine/census_villages_pc11_points.parquet`).
Village ST population = village population × its SHRUG shrid's ST share (PCA 2011 by shrid, CC0;
96.4% of villages joined by census village code; the rest take the nearest joined village's share
and sub-district). Placement weights (`fine_counts`): each tribe leaf of the part by the village's ST
population (split by the part's tribe mix), and the non-ST population as `"*"` (a weight that only
sets each village's total, a small addition to `pipeline.build.refine_fine`). After the overlays,
tribe leaves are drawn on tribal villages and everyone else fills the rest of each village. Urban
parts have no sub-units.

Checks (dots of the 4 Dec build, villages with 5+ dots; the old build had one ST share per
sub-district by construction):

| District | ST dots in villages >80% ST | in villages <20% ST | correlation of village ST share, dots vs census, within sub-districts |
|---|---|---|---|
| Gumla (JH) | 90% | 16% | 0.90 |
| Ranchi (JH) | 67% | 22% | 0.81 |
| Pashchimi Singhbhum (JH) | 88% | 23% | 0.81 |
| Surguja (CG) | 75% | 13% | 0.88 |
| Bastar (CG) | 97% | 47% | 0.63 |
| Mayurbhanj (OD) | 86% | 19% | 0.90 |
| Koraput (OD) | 69% | 17% | 0.82 |
| Jhabua (MP) | 93% | 48% | 0.76 |
| Nashik (MH) | 93% | 11% | 0.93 |

National totals by group: within 1% of the previous build except the three languages above.
Build 457 s (188 s before); peak memory 11.7 GB for the whole build (finish stage alone 9.7 GB, set by the overlays and sampling; see impl_h.md).

**Not done: town-level C-16 (7,933 towns).** The NADA town tables exist (catalogs ~10227–10248) but
towns have no open geometry here, so they could not be placed; the sub-district urban/rural split
carries most of the town-versus-village difference. With town points (e.g. GeoNames matched by name
within the district) the urban parts could be split into towns the same way.

## Better leaves wanted (not added; existing leaves used)

- `tbu.naga.poumai` (Poumai Naga, 127k ST, 135k Paola speakers; now `tbu.naga.other`).
- A Siddi leaf (now `bnt.unspecified`).
- Karnataka Valmiki/Nayaka (3.3M) if the owner wants caste-like STs shown as groups.
- Leaves for the larger `dsa.other_adivasi_other` tribes: Andh (474k), Pardhi (260k), Dhanka (413k),
  Koli Dhor (402k), Bharia/Bhumia (434k), Binjhwar (281k), Saur (167k).

## Audit 5 (1 Dec 2026)

Crosswalk changes (no adapter change):

- **New tribe leaves** (proposed in `taxonomy/proposed/south_asia_new_leaves.csv`; the crosswalk
  already uses them, so groups.yaml must gain them before the next build): every Scheduled Tribe of
  50,000+ (A-11, all states summed) that sat in `dsa.other_adivasi_other`, `dsa.other_dravidian_adivasi`
  or `dsa.other_munda` and is a tribe rather than a caste-like category — Andh 487k, Dhanka/Tadvi 413k,
  Koli Dhor/Tokre Koli 404k, Naikda (Gujarat, Maharashtra, Rajasthan, DNH, Daman, Goa) 491k, Bharia
  Bhumia 309k, Binjhwar/Binjhal 281k, Lohra (incl. Kol Lohara) 258k, Pardhi 257k, Bedia 191k, Saur
  168k, Bagata 142k, Jatapu 142k, Bhumia (Odisha) 126k, Agariya 126k, Panika/Pankha 123k, Patelia
  118k, Konda Reddi 118k, Majhi (central India) 116k, Sounti 113k, Gawda 107k, Damor 93k, Chik
  Baraik 78k, Karmali 67k, Bhaina 63k, Buksa 59k, Dhanwar 57k, Pao 57k, Majhwar 56k, Kotia 53k
  (85 state-tribe rows). `dsa.other_adivasi_other` drops from 5.09M named-tribe members (2011) to about 0.59M of
  genuinely small tribes.
- **Poumai Naga** (ST 127k) and the Paola mother tongue → the existing leaf `tbu.naga.poumai`
  (was `tbu.naga.other`).
- **Arabic mother tongue** (55k, Indian residents) → `sas.indian_unspecified` like English and
  Sanskrit (was `mena.arab_unspecified`, which the resolve step spread over Gulf and Levant
  nationals: Saudi 20k, Egyptian 11k, Emirati 10k, Kuwaiti 9k ...).

Left for the owner (caste-like ST categories, as in "Better leaves wanted"): Karnataka
Naikda/Nayaka/Valmiki/Beda (3.30M), Kunbi of the Dangs (65k), Kammara (56k), Marati of South Kanara
(82k), Rabari of the Gir nesses (60k), Valmiki of the Andhra agency (71k). Tribes under 50,000 stay in
the residual leaves. Siddi (19.5k) stays `bnt.unspecified` (below the threshold for a leaf).

Not fixable in the crosswalk (see `taxonomy/proposed/south_asia_notes.md`): Tulu (map 4.06M vs 1.85M
in C-16) and Kutchi (2.03M vs 1.03M) are inflated by per-unit rescaling to the 2025 grid; "Hindi:
Others" (16.7M) cannot be split by district because the adapter takes one leaf per mother-tongue code;
Sri Lankan Tamil refugees (about 93k in Tamil Nadu) are inside the Tamil count.

- D-065: post-2011 in-migrants (growth beyond the state's) take district migrant mixes from
  taxonomy/overlays/internal_migration.csv (pipeline/overlay.py internal_migration), leaning to the sub-districts
  where each group lived in 2011.
