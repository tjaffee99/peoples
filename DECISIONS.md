# Decisions

Every departure from the build plan, and every call the plan left open, with the reason.
Newest last. Status: **settled** (agent's call, within the plan's delegation), **proposed**
(needs the owner), **approved** (owner said yes).

## D-001 Taxonomy identifiers and gid ranges (settled)

L1 ids are short codes (`nwe`, `seu`, … `unk`); every lower node's id starts with its L1 code
(`sas.northwest`), which the validator enforces. Integer `gid`s are frozen on creation in fixed
ranges: L1 = 1–23 (in the brief's table order), L2 = 101–999, L3/L4 = 1000–65535 so a gid fits
in an unsigned 16-bit tile attribute.

## D-002 139 L2 clusters instead of 80–120 (proposed)

The draft has 139 L2 nodes. The overshoot is mostly Austronesian (14) and Bantu (11), where
common usage has many regional clusters. They can be merged later without breaking anything,
because dots carry only the leaf gid and L1. Merging after release would change drill-down
colours, so the owner should approve the L2 list before milestone 2.

## D-003 Palette specified in OKLCH with an automated contrast check (settled)

`taxonomy/colours.yaml` stores each L1 colour as OKLCH; hex values are generated. `dots palette`
checks (a) lightness gap ≥ 0.40 to the dark basemap, (b) OKLab distance ≥ 0.10 between L1s that
share territory, (c) ≥ 0.05 under simulated protanopia and deuteranopia and ≥ 0.03 under
tritanopia (about 100 times rarer, and the brief's hue families make a higher bar unreachable),
and (d) ≥ 0.035 between any two L1s so the legend still separates them. The list of
neighbouring L1 pairs lives in the same file and is part of the test. The hue families follow the
brief, with one adjustment: Horn of Africa is an olive green, because a fifth mid-green next to
turquoise (group 14) and teal (group 21) failed check (d).

## D-004 Additional tag `undercounted` (settled)

Added to the allowed tags (`indigenous`, `ethnoreligious`, `at_risk`, `undercounted`) for groups such as
Roma whose census counts are known to be low and are rescaled (brief section 5).

## D-005 Quilombola is a tag, not a leaf (proposed)

Brazil counts quilombolas as a separate population that cuts across the colour/race question.
Making it a leaf would count those people twice, which breaks rule 3. Shown as a filterable tag instead.

## D-006 Placements beyond the brief's contested list (proposed)

The draft taxonomy places about 25 groups the brief does not mention, each marked `CONTESTED` in
`taxonomy/groups.yaml`. The main ones are Estonians (with Finns), Manchu and Xibe (Tungusic),
Québécois/Acadian/Cajun (European-descended new nations), Bhil and other Indo-Aryan-speaking
Adivasi (Dravidian and Adivasi), Indo-Caribbean and other indentured diasporas (Indo-Aryan
South Asian), Tiv and Middle Belt peoples (West African), Adamawa-Ubangi peoples (West African),
Americo-Liberians and Krio (African diaspora of the Americas), Philippine Negrito peoples
(Austronesian) and Nubians (Nile valley, under MENA).

## D-007 Milestone 1 country is the United Kingdom, not Canada (settled)

The brief allows either. From this environment Statistics Canada's hosts return 403, and Canada's
data is reachable only through a 5 GB academic mirror. Canada's multiple-response, randomly rounded
counts also make the "within 1%" check poorly defined. Every UK source is
downloadable directly (Nomis API, Scotland's Census, NISRA, all OGL v3). Each person has one
ethnic group, and TS022 (288 categories at MSOA) supports splits. Order: England and Wales, then
Scotland, then Northern Ireland.

## D-008 Add `citizenship` to the crosswalk `basis` values (settled)

Japan, Korea, Italy, Germany's grid and the Gulf statistics count citizenship, not birthplace.
Labelling these `birthplace` would misdescribe the proxy (rule 6).

## D-009 Extra `source.yaml` fields (settled)

`mirror_url`, `manual_fetch`, `account_required`, `licence_risk`, `licence_status`, `sha256`,
`mix_level`, `boundary_vintage` and `sample_fraction` (see `sources/TEMPLATE.source.yaml`). These
record what verification found: bot walls, mirrors, licence limits, sample-based counts and
boundary changes.
"Obtainable" now includes a faithful mirror with a checksum and a one-off manual download.
A country drops a tier only when neither works.

## D-010 Tier 2 split into 2a and 2b (settled)

2a = official full-count tables at district level. 2b = district estimates from census
microdata samples (IPUMS 1–10%). The source panel shows the difference. Counts under about 1,000
people from 2b sources are low confidence.

## D-011 Two-level proxy method for Tier 3 (settled)

Where the foreign-origin total is published for small units but the origin mix only for larger
ones (France: IRIS vs areas of 50,000+; Germany: grid vs Gemeinde), the small unit sets the
total and the smallest enclosing unit with detail sets the mix. Both levels are recorded.

## D-012 Group-blind random thinning via per-dot minzoom (settled)

tippecanoe's `-r` drop rate keeps every k-th point along a space-filling curve. That is group-blind
but not random. Each dot instead gets a seeded `tippecanoe.minzoom` drawn so that each lower zoom
keeps 1/2.5 of the dots; tiles are built with `-r1`. Any non-zero tippecanoe exit fails the build,
because tippecanoe exits with code 100 and leaves a partial file when a tile overflows. Details and
test results are in `docs/verification/global.md`.

## D-013 Factbook replacement for cross-checks (settled)

The CIA World Factbook was discontinued on 2026-02-04. National-share checks use EPR 2021 and the
census national totals collected during verification. An archived 2025 Factbook edition is used
only if one can be obtained with a checksum.

## D-014 Small census units are rescaled to the grid by region (settled)

The brief rescales each unit's counts to the grid population inside it. For the UK's output
areas (~300 people) the grid and the census disagree by more than 15% in 153,000 of 239,000
units. That is the grid's modelled placement inside tiny areas, not a census error.
Adapters may give units a `rescale_group` (local authority in the UK). Counts are then scaled
so each group of units matches the grid, and the census's own split between the units is kept.
Grid people inside units with no census residents get no dots. The brief's test ("counts in each
unit sum to grid_pop within 0.5%") applies per rescale group for these countries.

## D-015 Thinning factor 2.0 per zoom (settled)

The brief's 2.5 looked too sparse at mid zoom: London at z9 was 1 dot per 2,000 people. With 2.0
it is 1 per 800. Per-tile feature counts stay far below tippecanoe's limits, because populous
low-zoom tiles cover large areas.

## D-016 Dot files are plain Parquet, not GeoParquet (settled)

`data/dots/<ISO3>.parquet` has `lon, lat` (float32), `gid` (uint16), `l1` (uint8) and `iso3`
(dictionary). The brief's column set is kept. A WKB geometry column for 82 M points would roughly
double the size and nothing downstream reads it.

## D-017 Randomness (settled)

Random rounding of dot counts is seeded by (country, unit, group), as the brief says. Cell
choice, jitter and the final shuffle use one generator seeded by the country code. A rebuild with
the same inputs gives byte-identical dots (tested).

## D-018 Tier 4 model inputs: GREG homelands and EPR 2021 shares (settled, licence flagged)

GREG polygons (no licence stated) give homelands for every country. EPR 2021 group sizes give
national targets where EPR covers the country. That reverses the milestone 0 default of keeping
EPR/GeoEPR out: EPR Core is the only open list of national group shares that covers most
countries, and the Factbook is gone. Only the EPR *Core* table is used, not the GeoEPR polygons.
Its CC BY-NC-SA licence is recorded for every Tier 4 country, so the release licence decision
(milestone 0, decision 1) now covers it. Murdock (Africa) is not used in v1: GREG covers Africa, and a
second crosswalk of 844 names was not worth it for a coarse model.

## D-019 A "not further specified" L2 under every L1 (settled)

Leaves such as "<L1> unspecified", per-country unspecified groups and "Other <L1>" need an L2
parent; `<l1>.nfs` (gid 240–262) provides one.

## D-020 Regional model for Tier 2 sources with large units (settled)

Where a census reports only provinces or regions (China online, Russia federal subjects, Vietnam
provinces), the regional totals are placed inside each region by GREG homelands with IPF
(`pipeline.model_tier4.model_regions`), not spread uniformly. Totals per region are exact.
The placement inside each region is modelled, which the source panel states.

## D-021 Model fill for territory no source unit counts (settled)

Populated cells outside every source unit, and units published without counts (Pakistan's AJK
and Gilgit-Baltistan, Moldova's Transnistria, US/UK non-residential units in no rescale group),
get the Tier 4 model's local composition instead of the national mix, whenever they hold more
than 0.2% of the country's grid population (`pipeline.build.fill_rest_with_model`). The source
panel's year and tier describe the counted part.

## D-022 Target groups missing from the homeland map borrow relatives' homelands (settled)

In the Tier 4 model, a census or EPR group that GREG never names (e.g. Turkana in Kenya) takes the
homeland of its siblings under the same parent, else of its L2 cluster, instead of being spread
evenly across the country.

## D-023 National census totals replace EPR shares where available (settled)

`sources/<ISO3>/national_targets.csv` (Kenya, Uganda, Malawi, Sierra Leone, Oman, Qatar, UAE)
replaces EPR 2021 as the model's national target. The source panel names the census.

## D-024 Origin-country mixes come from this project's own builds (settled)

The birthplace/citizenship proxy (brief section 5) uses the origin country's ethnic composition
as built here (`pipeline/origin.py`), so it stays consistent with the map. Overrides for selective
or co-ethnic emigration are rows in `taxonomy/diaspora_overrides.csv`, each with a citation:
Japanese-descended Brazilians and Peruvians in Japan, Indonesian-origin people in the Netherlands.
Proxy crosswalks must be regenerated after an origin country is rebuilt.

## D-025 Preview without a tile server (settled)

`scripts/build_preview.py` writes a group-blind 1-in-20 sample (4.1 M dots, 1 per ~2,000 people)
for a self-contained WebGL preview page. It is published privately for the owner, and its link is
not a public release.

## D-026 Larger dots at low and mid zoom (settled)

At regional zooms one dot is thousands of people, so 1-pixel dots read as empty land. The radius
interpolates from 1.1 px (z1) to 2.1 px (z7), down to 1.8 px (z10) and up to 3.2 px (z14); the dot-size slider scales all of these.

## D-027 Non-commercial licence (approved by the owner, 2026-12-01)

The published map data (dots, tiles, aggregate counts) will be licensed **CC BY-NC-SA 4.0**.
Non-commercial is the owner's choice. Share-alike is forced by inputs already used (EPR 2021
and the SHRUG India boundaries). Every non-commercial input (EPR, SHRUG, IPUMS, DHS, SIDE)
is therefore compatible. GREG and several national sources state no licence, so they still need
permission or confirmation before public release (`licence_risk` in each `source.yaml`). The code
licence is not decided yet.

## D-028 Data-access registrations in the owner's name (approved by the owner, 2026-12-01)

The owner authorised registering with IPUMS International and the DHS Program in their name.
The research description must say plainly that the output is a public, non-commercial web map of
randomly placed dots from aggregated counts, and must ask IPUMS to confirm this counts as permitted
publication of research results. IPUMS-derived countries stay `licence_status: pending` until
IPUMS confirms.

## D-029 Every group is a shade of its family colour; nested legend (settled, after owner feedback)

The owner asked for nested selection like the ancestrydots reference map. Every leaf now has its
own shade of its L1 colour (`pipeline/webdata.shade_colours`):

- Each L2 cluster gets a hue offset of up to ±21°, and leaves step through lightness offsets of up to ±0.10.
- The largest group of each family keeps the exact L1 colour.
- Dots are coloured by shade by default; "Shade groups" turns it off for flat family colours.

The legend nests family > cluster > group (> sub-group). Checkboxes show partial states, a
swatch click opens a colour picker for that group, and hovering a dot names its group. The
automated palette check still covers L1 colours only: shades stay close to their family hue by
design.

## D-030 DHS account created (2026-12-01)

Registered at dhsprogram.com as Theo Jaffee, independent researcher, under D-028. The password
is in the session scratchpad (`credentials.txt`), for the owner to change.

The owner approved the wording, and the project request was then submitted as DHS project 251087,
"World Ethnicity Dot Map". It asks for survey and GPS datasets for 24 countries: Benin, Burkina Faso,
Cameroon, Central African Republic, Chad, Congo (survey only), DR Congo, Côte d'Ivoire, Gabon,
Gambia, Ghana, Guinea, Kenya, Liberia, Malawi, Mali, Mozambique, Namibia, Niger, Nigeria, Senegal,
Sierra Leone, Togo and Zambia. The DHS conditions of use were accepted; the GPS justification says
coordinates are used only to assign clusters to regions and are never published. Status: pending
DHS review.

IPUMS International: registered and email-verified on 2026-12-01, with the approved research
description. The institution is IPUMS's standard "Personal/Non-Professional Use" entry, and the title
is "Independent researcher". Status: pending IPUMS approval. The description asks IPUMS whether
a public web map of aggregated, randomly placed dots is permitted.

## D-031 Diasporas sit with the family they descend from (approved by the owner, 2026-12-01)

The owner found the two new-world families unintuitive, so both are dissolved. There are now 21 L1s.
The ids `edn`, `afd` and their L2s are retired (`taxonomy/retired.yaml`).

- **European-descended new nations → European families.**
  - Afrikaner goes under Dutch. English-speaking white South Africans, Falkland Islanders and Newfoundlanders go under Britain and Ireland.
  - French Canadians, Québécois, Acadians, Cajuns, Franco-Ontarians, Caldoches and Franco-Mauritians go under French. Pennsylvania Dutch go under German.
  - "American", "Canadian", "Australian", "New Zealand European" and every "White, no origin reported" group outside Latin America go in a new L2, *European diaspora, origin not stated*, under Northern and Western European.
  - Latin American white / blanco / branco groups and Argentines go in a new L2, *Latin American of European descent*, under Southern European.
- **African diaspora of the Americas → West African**, as four L2s keeping the old clusters: African American and Black Canadian, Afro-Caribbean, Afro-Latin American, and Creole, Maroon and Atlantic return. West African is used because the transatlantic trade drew mostly on West and West-Central Africa. Bantu-speaking Central Africa (Kongo, Angola) is also a large share of that ancestry, especially in Brazil, so this placement is a simplification.
- **Ids are not renamed:** moved groups keep their original ids (rule: ids are never renamed), so an id's prefix no longer always names its family. Only new nodes must use their family's prefix.
- **Rebuild:** dots store the leaf gid, so the restructure needs only `python -m pipeline.relabel` and re-tiling, not country rebuilds.

## D-032 England and Wales: White British split by national identity (approved by the owner, 2026-12-01)

Previously the census category "White: English, Welsh, Scottish, Northern Irish or British" all went to *British, unspecified*. The "English" group therefore held mainly English Americans and almost none of England.

Now each output area's White British count is split by that area's national-identity answers (TS027):

- English (English only, English and British) → English.
- Welsh → Welsh, Scottish → Scottish, Cornish → Cornish.
- Northern Irish in Great Britain → British, unspecified.
- "British only" and other UK combinations → the home nation of the output area (English in England, Welsh in Wales).

The "British only → home nation" step goes beyond what rule 8 strictly allows: no count says these people are English rather than British. It was made at the owner's request because, within one nation, it matches common usage. It is marked `confidence: medium`. Scotland is unchanged: White Scottish → Scottish, Other White British → British, unspecified.

## D-033 Top-level groups; vague answers resolved (approved by the owner, 2026-12-01)

The owner's second audit asked for selectable top-level groups, for less "unknown", and for diaspora groups
(such as Dravidians in the US) to appear wherever they live.

- **Top-level groups** (`taxonomy/macro.yaml`): European, Middle Eastern and North African,
  Central Asian and Siberian, South Asian, East Asian, Southeast Asian, Pacific Islander and Aboriginal
  Australian, African, Indigenous American, Mestizo and mixed, Unknown. They sit above the 21
  families, and the legend nests top-level group > family > cluster > group. Polynesian and
  Micronesian clusters are listed under Pacific, and Malagasy under African; colours still follow
  the families.
- **Vague answers are resolved within each source unit before dots are placed** (`pipeline/resolve.py`):
  - National-origin answers abroad ("Indian", "Nigerian") take the origin country's mix (D-024). This replaces D-001-era single "unspecified" leaves abroad.
  - "Foreign, origin not stated" takes the country's UN DESA migrant composition.
  - Continent-only answers ("African/Asian/Black, origin not stated") take the unit's stated composition within that continent.
  - Non-answers ("not stated", "other", national-identity-only) take the unit's stated composition.
  - This reverses milestone 0 decision 6 (Russia's 11% "not stated" shown as Unknown), at the owner's request. Resolved rows are `basis: modelled`, `confidence: low`, and every country's build stats record how many people each rule moved.

## D-034 Immigrants in modelled countries (settled)

The Tier 4 model adds immigrants from the UN DESA International Migrant Stock 2024 (origin by
destination). un.org blocks this machine, so the table was taken from Our World in Data's
republication (`catalog.ourworldindata.org/garden/un/2025-03-12/migrant_stock`). Each origin
country's stock gets that country's ethnic mix, as built here. Migrant groups with no homeland in the
country are placed with weight 1 in urban cells and 0.2 elsewhere. A census "foreign, origin not
stated" share is replaced by the migrant composition, which fixes the UAE and Qatar. Limitation: the
UN table reflects each country's latest census of foreign-born people, so recent or temporary migrants
can be missing; for example, it records no China-born residents in Nigeria.

## D-035 Mobile performance (settled)

- **Preview page:** on touch devices it starts with the first million dots and offers "Load all dots". It renders at 1× pixel density and turns off hover picking.
- **Full app:** caps the pixel ratio at 1.5 on touch devices and turns off hover labels there.

## D-036 DHS data approved; DHS-based adapters for Africa (2026-12-01)

DHS approved survey and GPS access for project 251087. Approval email: GPS points are displaced up
to 2 km (urban) or 5–10 km (rural), and microdata may not be shared or published. The adapters use
the ethnicity variable of each country's latest survey to compute weighted shares per region (ADM2, or
ADM1 where samples are thin, at least ~50 respondents per region). Only those aggregates enter the
build, and they are placed inside regions by the regional model (D-020). Where a census gives national
totals (Kenya, Malawi, Sierra Leone), regional shares are fitted to them. Raw DHS files stay in
`data/raw/dhs/`, which is never committed. DHS asks for a PDF of any resulting publication, sent to
references@dhsprogram.com.

**Implemented (2026-12-01).** 24 countries: NGA, COD, GHA, KEN, CIV, CMR, MOZ, NER, MLI, BFA, MWI,
ZMB, TCD, SEN, GIN, BEN, TGO, SLE, LBR, CAF, NAM, COG, GAB, GMB. Shared code: `sources/_dhs/dhs_regional.py`
(writes only unit totals; respondent records and cluster coordinates never leave it). A unit stands
alone only with ≥ 50 respondents in ≥ 3 clusters, else it is merged within its first-level region.
Departures: Mozambique and Namibia never ask ethnicity, so first or home language stands in (tier 3
in substance); Zambia, Liberia and Niger use older surveys that still ask; Niger 2006 and Congo have
no GPS (survey regions only); the Central African Republic survey is from 1994-95 and marked stale;
coarse survey categories (DR Congo, Benin, Togo, Ghana …) are split by homeland with estimated
proportions, low confidence. Ghana's 2021 census tables would beat the DHS there (future work).

## D-037 Resolve step allocates whole dots (2026-12-01)

Spreading vague answers as fractions over each unit's mix (D-033) turned Australia's 15 million
unit-group rows into 43 million, mostly of a few people each, and the build ran out of memory
(15 GB). `pipeline/resolve.py` now rounds each unit's vague count to dots of 100 people (random
rounding) and draws every dot's group from the unit's mix; this equals the fractional spread in
expectation. Fixed mixes (origin country, migrants, national fallback) keep their largest groups up
to 99.5% of the weight, at most 40. The table is split once rather than copied per group, and text
columns are categorical. Australia: resolve 14 s, peak memory 6.6 GB (in its adapter).

## D-038 Cited overlays: Jews, white Latin Americans, European minorities (2026-12-01)

Owner audit 3: the map had ~7M Jews (15.7M in reality), none in France, 344k in Iran (about 9k),
no Ashkenazi/Sephardi/Mizrahi split, and almost no white people in Mexico, Central America,
Colombia, Chile or Africa outside the south. Causes: censuses that don't count Jews or whites
(they sit inside "white"/"Russian"/"French" or "mestizo"/"no ethnic group"), and the 1960s
homeland map. `pipeline/overlay.py` runs after the resolve step and moves people between groups
inside each unit (unit totals unchanged):

- **Jews:** every country set to DellaPergola, World Jewish Population 2024 (AJYB 2024), core
  Jewish population; 0 where not listed. Split by cited country shares (Pew 2020 US, Pew 2016 +
  CBS Israel, Cohen 2002 France, JPR 2024 UK …; flagged judgement where none). Placement: the
  data's own distribution if it already counts 0.5–2× the target; else cited metro/city/region
  shares (taxonomy/overlays/jewish_regions.csv; cells within 20/45/160 km of each place) and the
  rest over urban cells. Jews replace European, Middle Eastern and vague answers in the same unit.
- **White Latin Americans:** raised (never lowered) to the cited self-identified share (LAPOP
  AmericasBarometer 2026 ETID, Latinobarómetro 2024 for Guatemala, or census where it asks),
  taken from mestizo/mixed/vague answers in proportion; origin mix cited (Spanish by default).
- **European minorities elsewhere:** raised to cited counts (censuses, UN DESA 2024) in urban cells.

Sources and judgement calls: taxonomy/overlays/jewish_SOURCES.md, latam_SOURCES.md. "Moroccan
Jews" moved from Mizrahi to Sephardi alt names (North African, Turkish, Balkan → Sephardi).

## D-039 Owner audit 4: ethnicity, not nationality (2026-12-01)

- **Settler national identities → ancestry** (`taxonomy/settler_identity.csv`, resolve step 3b):
  "American", "Canadian", "Australian" and "White, no origin reported" take the European ancestries
  the same census unit reports (else the country's); New Zealand Europeans a cited settler mix
  (Phillips & Hearn 2008, approximate); white Latin Americans the cited origin mix
  (latam_white_origin.csv); Argentines split white/mestizo by LAPOP 2026 (new leaf
  mix.mestizo_arg); English-speaking white South Africans → English.
- **"Arab, origin not stated"** (UK, Kuwait, Bahrain …) → the country's Arab immigrants by origin
  (UN DESA 2024), else the unit's stated Arab groups. Egyptian/Sudanese (mena.nile_valley) count as Arab.
- **Israel:** CBS "Arabs" → Palestinian, with Druze-majority localities → Druze (approximate
  locality shares, sources/ISR/adapter.py); CBS "others" → FSU Europeans.
- **Malaysia:** "other Bumiputera" split by state with Census 2010 state counts (Iban, Bidayuh,
  Melanau, Kadazan-Dusun, Bajau, Murut, Kedayan; Orang Asli in the peninsula).
- **Ashkenazi Jews under European:** new L2 `eeu.ashkenazi_jewish` (gid 269) holds
  `mena.ashkenazi` (gid unchanged); Sephardi, Mizrahi and other Jewish groups stay under MENA.
- **French overseas territories** (homeland map had them as French): New Caledonia from ISEE
  census 2019 communities; Réunion, Mayotte, Guadeloupe, Martinique from flagged estimates
  (France collects no ethnic statistics) in sources/<ISO3>/national_targets.csv.
- **Malagasy** stay under the African top-level group (Austronesian language, mixed
  Austronesian-Bantu ancestry, African geography).
- **Rebuild speed:** stage-5 results (counts after rescaling, unit labels) are saved per country;
  `pipeline.world build --from-stage` reruns only resolve, overlays and dots.
- **Website:** dark by default; OpenFreeMap street basemap; dots as three PMTiles files of a
  1-in-10 sample (scripts/site_tiles.py), loaded per tile; single-child legend levels collapsed.

## D-040 Owner requests: White Hispanics, Orthodox centres, full detail, dark default (2026-12-01)

- **US Hispanics who are White alone count as European (Spanish).** Per tract, the share of
  Hispanics who are White alone (P1 White alone − P2 non-Hispanic White alone, over P2 Hispanic)
  is moved from every Hispanic-origin row to `seu.spanish` (sources/USA/adapter.py
  `white_hispanic`; also Puerto Rico). The rest keep their origin group (Mexican mestizo …).
- **Jewish neighbourhood concentration:** an overlay group may now take up to 95% of a census
  unit (was 60%), so Hasidic tracts (Borough Park, Williamsburg, Kiryas Joel, Lakewood) can reach
  their real shares.
- **Website full detail:** zoom 12 and closer shows every dot (1 = 100 people) from eight
  longitude-band PMTiles (scripts/site_tiles.py `full_detail`), each under 100 MB; lower zooms
  keep the 1-in-10 sample.
- **Dark map by default** on every device; light only when chosen in Settings. Switching style
  reloads it in full so the dot layers are re-added.

## D-041 White Latin Americans by nationality, under Iberian (2026-12-01)

Owner: label white Hispanics in the US and Latin America as "White Mexican", "White Colombian"
… rather than "Spanish", still under Iberian. The `edn.blanco_*` / `edn.branco_bra` /
`edn.white_pri` / `edn.argentine` leaves move under `seu.iberian` and are renamed (White Cuban,
White Brazilian, White Argentine …); new leaves `seu.white_<iso3>` for Mexico, Guatemala,
Honduras, Nicaragua, Costa Rica, Panama, Colombia, Bolivia, Chile, Paraguay, and
`seu.white_hispanic_us` for US Hispanics of unstated origin. The Latin American white overlay
adds to the country's own White leaf; census white categories are no longer converted to an
origin mix (settler rule removed); White-alone US Hispanics go to the leaf of their stated
origin (sources/USA/crosswalk.csv `WHITE|<origin>`). Spaniards stay Spanish.

## D-042 Iranian, Anatolian and Caucasian peoples as their own top-level group (2026-12-01)

The `iac` family (Persians, Kurds, Pashtuns, Tajiks, Baloch, Turks, Armenians, Georgians …) left
the "Middle Eastern and North African" top-level group for one of its own, so Afghanistan,
Tajikistan and the Caucasus no longer read as MENA. Legend only (taxonomy/macro.yaml).

## D-043 Where people live in 2026: neighbourhoods, war displacement, camps, minorities (2026-12-01)

Owner: place every group where it actually lives in 2026, to city or neighbourhood level, including
refugees and the displaced.
- **Israel and Palestine** (pipeline/isr_pse.py; sources/ISR, sources/PSE): CBS Census 2022
  statistical areas (religion fitted to locality totals, 2025 populations) replace locality
  Voronoi cells; settlements and East Jerusalem neighbourhoods (which WorldPop puts in the
  Palestine grid) get their CBS populations, adding grid cells where WorldPop has none; Palestinian
  West Bank communities from OCHA/PCBS (2026 estimates); Gaza 2026 from the Site Management
  Cluster/IOM site list (1.82M in 1,718 sites, Aug 2026) plus a modelled remainder, nobody east of
  the Yellow Line (UNRWA, May 2026). Jewish totals for Israel and Palestine follow the CBS counts
  (6.68M and 0.72M) rather than DellaPergola. New leaf `mena.bedouin_israel`.
- **War displacement** (taxonomy/overlays/displacement/region_population_2026.csv; cells.py
  `adjust_population`): the WorldPop 2025 grid is the pre-war layout everywhere; Ukraine, Sudan,
  Syria, Lebanon, Haiti, Yemen, South Sudan and Myanmar are rescaled region by region to 2026
  estimates (UN humanitarian baselines, IOM DTM, national figures).
- **Camps** (camps.csv; 248 sites): camp cells are raised to the camp count (cells added where the
  grid has none, the rest of the country scaled down), and camp units get their refugee groups,
  relocated from elsewhere in the country rather than duplicated.
- **Refugee stocks 2026** (refugees_by_country_2026.csv; UNHCR mid-2026, Eurostat temporary
  protection): raise-only origin targets for every host; refugees from an origin with camps listed
  take those camps' group mix.
- **National minorities and descent communities** (minorities.csv; 48 group-country pairs, 11.3M):
  Sorbs, Frisians, Sámi, South Tyroleans, Roma (Council of Europe estimates), Pomaks, Japanese and
  Lebanese Brazilians, Mennonites, Palestinians in Chile and Honduras …, placed by region or city and
  taken from named majority groups.
- Grid labelling now burns overlapping polygons in input order (later polygons win).

## D-044 Regional identities, placement inside modelled countries, territory totals (2026-12-02)

Owner: show regional identities and place groups as accurately as the sources allow.
- **Convert overlay** (taxonomy/overlays/convert*.csv; overlay.py `convert`): in a region or circle,
  a cited share of one group becomes another. Regional identities use the self-identification
  survey shares "only X" + "more X than national": Catalans (CEO 2026, 43.4%), Basques (Sociómetro
  Vasco 2026, 43%; Navarre 22%), Galicians (CIS 2024, 26.5%), Sardinians, Friulians, Corsicans,
  French Basques and Catalans (Ifop 2025), Ryukyuans and Amami, Ainu. Han Chinese are split into
  Cantonese, Hakka, Wu/Shanghainese, Teochew, Hokkien and other sub-groups in their core
  provinces/cities. Azad Kashmir and Gilgit-Baltistan get their own census language mixes.
- **Relocate overlay** (relocate*.csv; overlay.py `relocate`): a group's national total is kept,
  but cited shares of it are moved into named regions or circles (swapping with donor groups
  there). Units of modelled countries are split along region boundaries first, so the move lands
  in the right place. Used for Serbia (2022 census by municipality), Syrians in Turkey (by
  province, Nov 2026), Morocco (2024 census by region), Kurds, Druze, Alawites, Yazidis,
  Assyrians, Kabyles, Nubians, Beja, Nuba, Fur, Afro-Latin American and Caribbean-coast peoples,
  Philippine, Thai, Indonesian and Myanmar regional groups, Hazaras in west Kabul. Shares marked
  `low` confidence are judgement from where sources say a group lives.
- **Territory totals**: nine territories whose grid total was far from the official 2026
  population are scaled nationally (region_population_2026.csv rows with region '*').
- **Canada**: visible-minority and Indigenous counts placed by CMA from the 2021 census
  (minorities_canada.csv); **Serbia** Roma from the 2022 census plus the Council of Europe
  estimate (minorities_srb.csv). Migrant mixes for ~190 origin-host pairs gained cited overrides.

## D-045 Round 2: county-level placement, Han sub-groups, true swaps, totals (2026-12-02)

- **County/district places** (overlay.py `_adm2_select`): convert/relocate rows may name geoBoundaries
  ADM2 units ("Province/County" when a name repeats). Han sub-groups in China are now converted
  county by county (convert_asia_han.csv; Language Atlas of China), replacing the city circles,
  with new leaves Wu, Gan, Xiang, Jin, Huizhou, Pinghua and eight Mandarin groups. Big cities keep a
  "sub-group not reported" share for migrants from other provinces.
- **Relocation is a true swap**: the people a group displaces in its places go back, group by
  group, to where the group came from, so every group's national total stays at its census
  value (previously the freed places went to everyone outside, which shifted totals).
- **Regional identities** (owner rule "only X" + "more X than national"): Bretons, Alsatians,
  Valencians (CIS 2018, 7.2%), Canarians (52.4%), Andalusians (26.7%) added; Syrian Christians and
  Ismailis as their own groups.
- **Placement**: Indonesia by 2010 census province tables (relocate_idn.csv); North Macedonia
  (2021) and Serbia (2022) by municipality; Peru (2025), Venezuela (2011) and Nicaragua (2005)
  Afro-descendant and Indigenous groups by census area; Copts, Zaza and Kurds by province
  (judgement, low confidence); Rohingya camps redrawn so all 1.1M fall inside them.
- **Totals**: 21 countries scaled to their official 2026 population where the 2025 grid was more
  than 5% off (region_population_2026_totals.csv); Beja and Libyan Tuareg totals lowered;
  post-census migrant stocks added for 11 host–origin pairs, Myanmar workers in Thailand
  (2.3M) and Venezuelans in Spain (INE); Svalbard's towns added to the grid.
- **Dot density setting** on the website: tiles are rebuilt in the browser from deeper tiles
  (more dots) or crops of shallower ones (fewer dots).

## D-046 Multiracial people, legend regrouping, expats (2026-12-02)

Owner: show mixed-race people more accurately (Wasians in California; White–East vs White–South
Asian in the UK); Latin American mestizo/pardo is a separate thing from other mixes; group the
same people together in the legend (e.g. all Tamils); more Russians and other expats abroad.
- **Legend**: "Latin American mestizo and mixed" is its own top-level group; the rest of `mix` is
  "Multiracial and other mixed", with a new branch `mix.multiracial`: White and East / South /
  Southeast Asian, White and Black, White and Middle Eastern, White and American Indian, White and
  Pacific Islander, Black and Asian, Black and American Indian, Asian and Pacific Islander, other
  two-race combinations, three or more races (plus the UK's White and Black Caribbean / African).
- **United States**: not-Hispanic two-race combinations without "Some Other Race" and all
  combinations of three or more races (P.L. 94-171 P2, by tract) are these groups instead of 1/k
  to each race. White and Asian is split by the tract's Asian groups reported in combination
  (DDHC-A AOIC minus alone): East, South or Southeast Asian.
- **United Kingdom**: written-in mixes (TS022: "Chinese and White", "White and Arab", "Black and
  Asian" …) map to the groups; "Mixed White and Asian" is split per area by its Asian groups
  weighted by White–Asian couple rates (ONS CT21_0297), calibrated to England and Wales (South
  37.5%, East 29.9%, Southeast 24.9%, West Asian 7.7%; low–medium confidence). Scotland and
  Northern Ireland "Mixed" by published/modelled shares.
- **Canada** (98-10-0324-01, provinces and CMAs) and **New Zealand** (2023 combinations,
  national): counts placed where both parent groups live (overlay.py `multiracial`), taken half
  from each. European–Māori people stay Māori (Stats NZ prioritised ethnicity; whakapapa).
- **Legend regrouping** (taxonomy/proposed/regroup_*): 65 new parent nodes so the same people
  share one node (Tamil, Bengali, Russian, German, Circassian, Syrian, Javanese, Malay, Visayan,
  Yoruba, Fula, Maya, Nahua, Quechua …); White Latin American nationalities under one node within
  Iberian; leaf ids unchanged.
- **Expats and Russians abroad** (minorities_russians.csv, minorities_expats.csv,
  relocate_expats.csv): post-2022 Russians in Dubai, Phuket, Pattaya, Bali, Limassol, Belgrade,
  Yerevan …; Westerners, Chinese and Iranians in the Gulf; Japanese and Koreans across Asia; US
  citizens in Mexico and Costa Rica; Chinese contract workers in Africa; resort placement in Turkey,
  Egypt and Thailand. Many figures are low confidence (flagged per row).

## D-047 South American European origins, identities outside home regions, city mixing (2026-12-02)

- **White South Americans by origin** (owner: not enough northern and western Europeans):
  in Argentina, Uruguay, Brazil, Chile, Paraguay, Venezuela and Bolivia the immigrant-descended
  share of the White <nationality> group is shown by European origin (Italian, Spanish, German,
  French, Basque, Polish, Ukrainian, Swiss, Irish, Welsh, Croat …), by province/state where regional
  settlement is documented (Misiones, Chubut, Rio Grande do Sul, Santa Catarina, Los Lagos,
  Magallanes …); the colonial-era share stays White <nationality> (D-041). Shares are ancestry
  fractions reconstructed from immigration statistics (convert_zlatam_ancestry.csv; mostly low
  confidence). Elsewhere in Latin America the nationality labels stay.
- **Regional identities outside their home region** (owner: every Catalan dot was in Catalonia):
  first-generation people born in the home region times the home identity rate (Spain INE 2026
  birthplace matrix; INSEE studies; ISTAT 2011; Okinawa-born from IPSS 2023); China's 2020
  inter-provincial migrants take their origin province's Han sub-groups (census table 7-3).
- **City mixing in modelled countries** (relocate_cities.csv): Tehran, Karaj and Qom (Azeris and
  others), Baku, Tashkent, Bishkek, Osh, Dushanbe, Kathmandu valley, Colombo, Lima, Arequipa,
  La Paz–El Alto, Cochabamba, Santa Cruz, Greater Cairo, Basra.
- `convert` rows may use place_type '*' (the rest of the country not covered by regional rows of
  the same group); region names are matched after trimming stray spaces.
- Mixed peoples are grouped by parent combination (owner): White and Black, White and East /
  Southeast / South Asian, White and Middle Eastern, White and Indigenous American, White and
  Pacific Islander, Black and Asian, Black and Indigenous American, Asian and Pacific Islander,
  Creole and multi-origin peoples, Mixed (other or unspecified). Named communities sit with the
  census multiracial groups of the same combination (Indo-Dutch and Kristang under White and
  Southeast Asian; Anglo-Indian and Burgher under White and South Asian; Métis under White and
  Indigenous American; Dougla under Black and Asian). The old regional branches are retired.
- Romani, Dom and Lom peoples (Roma, Sinti, Gitano, Romanichal, Dom, Lom, Ashkali, Balkan
  Egyptians) are in the Indo-Aryan South Asian family (owner): Indo-Aryan in origin. They are
  not used to resolve "Asian, not stated" answers. Irish Travellers stay European.


## D-048 Roma estimates, European sub-ethnicities, regional identities abroad, missing peoples (2026-12-03)

- **Roma** (owner: concentrated in a few countries): every European country, Turkey, Russia and
  the Caucasus use the Council of Europe average estimate (or a newer official figure), placed by
  the census regional distribution or known communities (minorities_roma.csv); Brazil (Calon,
  500k, low end), Mexico, US and Canada from cited counts. Emigrants take their origin's Romani
  share as its census counted it, not the estimate (origin.py), which removes the overcount in
  Germany and Austria. Romani, Dom and Lom peoples are South Asian (Indo-Aryan) by origin.
- **European sub-ethnicities** by the same survey rule as Catalans: Asturian, Aragonese, Balearic,
  Navarrese (CIS 3409, 2023), Savoyard (Ifop 2025), Venetian (Demos 2020), Rusyns in Ukraine;
  each nested under its national group and placed elsewhere in its country by birthplace
  matrices. Rejected for lack of a survey that puts the identity first: Bavarian, Swabian,
  Tyrolean, Sicilian, Neapolitan, Lombard, Occitan (4%), Norman, Limburgish, Cretan …
- **Regional identities abroad**: immigrant-descended Spanish in Latin America split by region of
  origin (INE PERE 2026; historical shares for Cuba and Puerto Rico) at the home identity rate —
  Galicians in Argentina, Brazil, Uruguay and Cuba, Canarians in Venezuela and Cuba, Catalans in
  Argentina, Chile, Mexico and Puerto Rico; Basques and Corsicans now also at the identity rate;
  Venetians and Friulians in southern Brazil and Argentina; Spanish emigrants in Europe and
  Andorra. Colonial/immigrant split extended to Cuba, Costa Rica, Peru, Mexico and Puerto Rico.
- **Missing peoples** (gap audit against Glottolog; docs/reports/final_fixes/gaps.md): 88 groups
  added (Nigeria, Cameroon, India, Uganda, Tanzania, Ethiopia — Nao, Odual …), 6.9M people; DR
  Congo, South Sudan, Chad, Papua New Guinea and Myanmar cannot be filled without sources.

## D-049 Migration floors, city detail (first batch) (2026-12-03)

- **Migrants**: modelled countries take the UN DESA 2024 stock by origin as a floor (raise only;
  groups at 3x the figure count as native); a 2026 stock for the same origin (refugee returns,
  deportations, a new count) replaces UN DESA; Libya uses only the IOM DTM count. New 2026 stocks
  (refugees_by_country_2026_migration.csv): Central Asians in Russia, Ethiopians and South Asians in
  Saudi Arabia, South Asians in the UK since 2021, migrants in Libya, Lao in Thailand, Turkmen in
  Turkey, Bolivians in Brazil; Myanmar workers in Thailand 3.33M. North Korea's China-born are
  mostly ethnic Koreans (about 5,000 Han).
- **Small peoples**: when a row's named donor groups are too few in the place, the rest comes from
  everyone there (Nao, Odual reach their cited counts).
- **City detail** (docs/reports/city_detail/): each country's counts are kept and each origin is
  placed inside cities by a finer table (pipeline/finesplit.py): Belgium by statistical sector
  (Flanders, Brussels), Italy by census section (top-10 citizenships in the 14 metro capitals),
  Tallinn and Kohtla-Järve districts, Czech city parts, Riga neighbourhoods, Oslo districts,
  Copenhagen roder, Helsinki areas, Vienna districts; Spain, Germany (100 m) and Switzerland in
  progress.

## D-050 Canada: population group first, then ancestry; newcomers since the census (Dec 2026)

- Owner report: a Halifax neighbourhood looked wrong. Cause: Canada used only ethnic origin, a
  multi-answer ancestry question; many Black Nova Scotians report "Canadian", "Scottish" or
  "English", so North and East Preston looked mostly white, and nationally visible minorities and
  Indigenous people were under-counted (European 74 % vs about 70 % white in the census).
- Each DA is now split first by visible minority and Indigenous identity (same 2021 Census
  Profile, same DAs), then each bucket by the compatible origins reported there
  (sources/CAN/popgroup.py).
- New overlay `growth` (taxonomy/overlays/growth_since_census.csv, growth_regions.csv): net
  newcomers since the census by citizenship (PR admissions + change in NPR stock, July 2021 to
  July 2026, 3.52 M in the top 80 origins; docs/reports/canada_growth_2021_2026.md) are added by
  origin mix, spread over provinces by iterative fitting to provincial newcomer totals, and placed
  where the groups already live (70 %) or by urban population (30 %); the same number is taken from
  the other groups of each unit. Generic: any country can get rows.

## D-051 Regional sub-groups at home and abroad: Sylheti, Chittagonian, Cantonese, Foochow (proposed, Dec 2026)

- Report: Sylheti and Chittagonian people did not appear in their own homelands (Bangladesh showed
  700 Sylheti and 200 Chittagonians against 171 M Bengali), nor among North American Bangladeshis
  (USA 448k Bengali, no Sylheti); Chinese Americans were 4.77 M "Han, unspecified" with only
  237k Cantonese and no Foochow.
- Cause: BGD's `national_targets.csv` has no regional Bengali groups, and nothing split them by
  place afterwards; "Bangladeshi" abroad resolves to that national mix; "Chinese" answers in the
  US, Canada, Australia and New Zealand stay `eas.han.unspecified` (no origin rule).
- Fix, data only (`taxonomy/overlays/convert_regional_subgroups.csv`, written by
  `scripts/make_regional_subgroups.py`; report `docs/reports/regional_subgroups_2026_12.md`):
  - Bangladesh: 90% of Bengalis in Sylhet division shown as Sylheti; 85% in Chattogram and 90% in
    Cox's Bazar districts as Chittagonian. India: 90% of Bengalis in the Barak Valley (Cachar,
    Karimganj, Hailakandi) as Sylheti.
  - Bangladeshi diaspora (USA, Canada): a low national background (`diaspora_overrides.csv`;
    USA 10% Sylheti, 10% Chittagonian; Canada 20%, 10%) raised in 16 hub counties/cities to shares
    estimated from Meta's Social Connectedness Index (ties between each county and Bangladesh's
    districts), calibrated so the UK's Sylheti hubs give the documented 90%. Low confidence; the
    first use of the SCI in this project.
  - Chinese Americans: per county (62 counties with 5,000+ Chinese speakers, plus the rest of the
    country), the Cantonese share of Cantonese and Mandarin speakers in the ACS 2020-2024 PUMS
    (five California counties split into areas: Alameda 0.21 to 0.76, Los Angeles 0.26 to 0.65, San
    Mateo 0.27 to 0.88, Santa Clara 0.18 to 0.47, Orange 0.22 and 0.58 in Little Saigon;
    Queens and Brooklyn split into eleven areas, corrected for Fujianese who answer only "Chinese":
    Flushing 0.20 Cantonese and 0.55 Foochow, Sunset Park 0.25 and 0.67, Bensonhurst 0.87 and 0.10;
    Manhattan split into Chinatown/Lower East Side 0.41 and 0.50, the rest 0.33 and 0.02;
    Norfolk MA split with Quincy at 0.69 and 0.24, Middlesex MA with Malden and Medford at 0.60 and 0.06;
    King WA split on Cantonese only, Southeast and West Seattle 0.77, Renton 0.64, Kent 0.48, the rest 0.24;
    Honolulu split into Waikiki to Manoa 0.35 and 0.05, the rest 0.63 and 0.08;
    Clark NV split on Cantonese only, Spring Valley 0.55, the rest 0.34;
    San Bernardino split on Cantonese only, Chino 0.18, the rest 0.32;
    Riverside split on Cantonese only, Eastvale and Jurupa Valley 0.12, the rest 0.31;
    Multnomah OR split on Cantonese only, Southeast and East Portland 0.81, the rest 0.54;
    St. Louis County MO split into the west 0.11 and 0.03, the rest 0.38 and 0.15, the city 0.21 and 0.03;
    Fort Bend TX split into the Katy side 0.12 and the rest 0.31, both 0.05 Foochow);
    Foochow from surnames of property owners in twenty-four counties and a pooled background, Nassau NY
    from surnames in professional registers, Manhattan from published estimates (about 489,000
    nationally, low confidence; the 2020 Census surname file gives about 434,000, range 290,000 to 620,000). The remainder stays Han, unspecified (mostly
    Mandarin speakers from many
    provinces, which the ACS cannot place). Canada, Australia, New Zealand: national Cantonese
    share from each census. Thailand: commonly cited shares, low confidence.
  - Malaysia: seven dialect groups by state, 2000 (Department of Statistics, unpublished, as
    tabulated in Voon 2024, Malaysian Journal of Chinese Studies 13(1), Table 2): Sabah 58% Hakka,
    Sarawak 35% Foochow, Penang 54% Hokkien, Kuala Lumpur 34% Cantonese and so on.
  - Indonesia: no source gives dialect shares, only which group dominates where. A group called
    the majority or dominant gets 0.55 (the least a majority claim supports), the rest stays
    unspecified: Hakka in northern West Kalimantan, Bangka-Belitung and Aceh; Teochew in central
    and southern West Kalimantan; Hokkien in north-east and west Sumatra and in Central and East
    Java. Low confidence.
- Not done: where the Tier 4 model places Chinese Indonesians. It uses GREG's homeland polygon, and
  the 2010 census puts 22.3% in Jakarta and 51.8% on Java. `relocate` cannot fix this if the
  surplus sits inside a listed province (it only moves people from outside the listed places), so
  it needs province-level targets (an IPUMS-I 2010 adapter, as sources/IDN/NOTES.md says) or a
  relocate mode that drains places above their share. Also not done: Myanmar, the Philippines and
  South Africa (Han, unspecified); Noakhailla (no leaf; the SCI shows strong Brooklyn-Noakhali
  ties); Italy's Bangladeshis (mostly not Sylheti). Needs a rebuild of BGD, IND, USA, CAN, AUS, NZL,
  MYS, IDN, THA and every country whose "Bangladeshi" answers resolve through the BGD mix.
