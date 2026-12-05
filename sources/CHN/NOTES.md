# China (CHN) notes

## Source
- NBS online *China Population Census Yearbook 2020*, table 1-4 (`A0104.xls`, 59 columns of
  sex x nationality): 31 provinces x (Han + 55 minorities + 未定族称人口 + 入籍). Fetched
  directly from stats.gov.cn (index page `lefte.htm` lists all 464 tables).
- Check in the adapter: each province's groups sum to its printed total. National sum
  1,409,778,724 (the census headline 1,411,778,724 adds ~2 M active-duty military not
  assigned to provinces).
- County data with 56 groups for 2020 exist only in print provincial yearbooks (verification notes).
  Since 4 Dec 2026 the units are counties, shaped by the 2000 census (next section).
- The yearbook also has urban/town/rural splits (A0104a/b/c). Not used: no matching boundaries.

## Boundaries
geoBoundaries CHN ADM1 is traced from a Wikimedia SVG (max 393 vertices per province) and is
off by kilometres along province borders (in a test, dozens of counties straddled two of its
provinces 50/50). Instead the adapter dissolves geoBoundaries CHN **ADM3** (2,864
county-level polygons, OSM) by the Natural Earth 10m admin-1 province each county overlaps
most. Remaining low-overlap counties are coastal/island ones and two south Tibetan counties
whose OSM polygons extend over the Line of Actual Control; all are assigned to the right
province. Counties in Hong Kong/Macau/Taiwan are dropped.

## Crosswalk choices
- Han -> `eas.han.unspecified` (sub-groups not counted, brief section 5).
- Hani -> `tbu.hani.unspecified`, Dai -> `msea.dai.unspecified`, Mongol -> `tms.mongol.unspecified`,
  Tatar -> `tms.tatar.unspecified`: the official category spans several L4s with no split.
- 塔吉克族 (Tajik of China: Sarikoli/Wakhi) -> `iac.pamiri` (alt name "Tajik (China)").
- 京族 Jing -> `msea.viet`; 高山族 Gaoshan -> `aun.formosan_unspecified`; 景颇族 Jingpo -> `tbu.kachin`.
- 未定族称人口 (836,488 undetermined) -> `eas.unrecognised_chn`.
- 入籍 (16,595 naturalised foreigners) -> `unk.foreign_unspecified` (origin not tabulated).

## Build memory
Two builds were OOM-killed at ~9.4 GB RSS inside `model_regions` (160.6 M populated cells:
full-length float64 coordinates held across the function, two more copies plus a full-length
int64 index in `fill_unlabelled`, and `np.unique(return_inverse=True)` on an int64 key).
`lean_regions.py` is a copy of `model_regions` with the same method and outputs but lean
bookkeeping (float32 coordinates only for the cells a step needs, stride subsample instead of
`Generator.choice` for the KD-tree, dense class lookup instead of `np.unique`, 512-row
raster blocks). Checked on Vietnam against the pipeline version: identical group totals and
class counts; 13 of 10.4 M cells take a different (equidistant) neighbour in the fill.
Delete it once the pipeline version is lean enough.


## County placement (city detail, 4 Dec 2026)

- **Seed:** China Data Lab, *2000 Population Census Data Assembly*, table A0106 (分性别、民族的人口)
  for the 31 provinces (Harvard Dataverse, CC0; `data/raw/chn/fine/J<pp>A0106.tab.gz`): 2,859
  counties x 58 categories (Han, 55 minorities, undetermined, naturalised) in the A0104 order.
  Parsing: a county is a 'Total' row and its township rows (latin-1 text; one township line in
  Zhejiang is broken and dropped). County names are aligned (difflib) with the 6-digit GB codes
  in the dataset descriptions; two garbled Hubei names are set by hand (`GARBLED`). Hainan's 14
  counties without a 'Total' row have no data at all and are dropped.
- **Polygons:** China Data Lab county map 2000-2010 (`county0010.gpkg`, CC0) with GB codes and the
  2000 census population of each polygon. Matching (`match_counties`): GB code (2,442), then
  Chinese or pinyin name within the province, then the polygon's remaining 2000 population =
  the sum of some unmatched counties of its province (exact integer equality; county->district
  renamings, merged districts such as Pudong + Nanhui, Binhai = Tanggu + Hangu + Dagang).
  All 2,859 counties are placed. 32 polygons hold a whole city's districts; in 31 of them ("市辖区": Guangzhou,
  Hangzhou, Ürümqi, Nanning, Yinchuan ...) the current districts (geoBoundaries ADM3,
  OSM, clipped to the polygon, plus the uncovered rest) are units, seeded with the 2000 district of
  the same name (aliases in `DISTRICT_ALIAS`; 89 of 116 seeded), else the city's 2000 mix.
- **Fit (`fit`):** per province, IPF (`pipeline.model_tier4.ipf`, 200 rounds) of the seed rows
  (counties, Hainan's rest, each split city as one row) to rows = the unit's 2025 grid
  population and columns = the province's 2020 counts scaled to its grid population. Seeds get
  1% of the province's 2020 mix (people of every group can appear in every county). Split cities
  are then shared among their districts by a second IPF (seed: district mix x district grid
  population; columns: the city's fitted counts). Province totals by nationality are as before.
- **Placement inside units:** `pipeline.regions_lean.model_regions` (GREG + urban mix, D-020) with
  the unit labels computed once in the adapter (`unit_labels`, passed as `ulab`).
- **Rows under one person** (72% of the 511,000 rows: the seed blend spread over 9,333 classes x 58
  groups, 32,000 people in all) become one person with probability equal to their count (seeded
  random draw), so expected totals are kept. The first build with all rows was killed for memory
  in the overlay/sampling phase (9.7 GB RSS while other jobs were running).
- **Han sub-groups:** the convert overlay (`convert_asia_han.csv` by ADM2 name) selects cells by geoBoundaries
  polygons, not by the adapter's units, so it applies unchanged. (The province rows that were in
  `convert_asia_han_migrants.csv` are now `internal_migration_chn.csv`, which does use the units; D-066.)

## Checks (build 4 Dec 2026, details in docs/reports/city_detail/impl_g.md)
- Minorities within ±0.5% of the previous build nationally; Han sub-groups -5.3% to +3.9% (the Han
  convert rows now see the Han where the counties put them).
- D across a province's units (2000 table | dots): Xinjiang Uyghur 0.72 | 0.70 (GREG build 0.50),
  Guangxi Zhuang 0.72 | 0.66 (0.58), Sichuan Tibetan 0.95 | 0.92 (0.75), Jilin Korean 0.67 | 0.69 (0.87).
- Shares: Kashgar city Uyghur 74.5% (2000: 77.4%; GREG build 54.5%), Yining 43.3% (45.5; 15.3),
  Ürümqi 12.1% (13.1; 18.1) with Tianshan district 18.4% and Xinshi 9.8%; Yanji Korean 49.1% (53.5);
  Linxia city Hui 45.4% (45.2; 29.0); Baise Zhuang 69.7% (71.8; 20.2); East Ujimqin Mongol 60.1% (57.8; 35.9).
- Build 1,525 s, peak 10.7 GB (build tree).

- D-066: interprovincial Han migrants (census 2020 table 7-3) are placed by growth since 2000 through
  pipeline/overlay.py internal_migration (taxonomy/overlays/internal_migration_chn.csv); the adapter passes
  each unit's 2000 population as `base_pop`. convert_asia_han_migrants.csv is removed.
