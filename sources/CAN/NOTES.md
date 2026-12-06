# Canada (CAN)

**Source.** Census Profile 2021 (98-401-X2021006), DA level, from the Borealis mirror
(doi:10.5683/SP3/V8OZ4R; the six regional DA zips, 5.0 GB; www12/www150.statcan.gc.ca return 403).
Only characteristic 1 (population 2021) and 1698-1948 (ethnic or cultural origin, 250 origins, 25 %
sample) are kept; `ext_<region>.csv` were cut with `unzip -p | grep` (command in adapter.py) and
cached as `profile_ethnic_2021.parquet`.

**Method.**
- Origin responses (multiple per person) are scaled to the DA's 2021 population (brief §5).
- 627 DAs (25,478 people) with suppressed origins (symbol x) get their census division's mix, `confidence: low`.
- Crosswalk: "Canadian" and provincial/regional identities (Ontarian, Albertan, Nova Scotian,
  Cape Bretoner, Gaspesian, United Empire Loyalist…) → `edn.canadian`; Newfoundlander, Franco
  Ontarian, Québécois, French Canadian, Acadian, Pennsylvania Dutch → their own leaves; "French"
  → `nwe.french_people` (reported origin wins); "Caucasian (White)" and "European, n.o.s." →
  `edn.white_can`; First Nations n.o.s. and named nations → `ind.*`; Métis → `mix.metis`;
  "African, n.o.s." and "Black, n.o.s." → `afd.black_canadian` (low/medium); religious answers →
  `unk.religious_answer` except Sikh and Jatt → Punjabi; Mennonite → German (low; a Mennonite leaf
  would be better); Fijian → Indo-Fijian (low; Fijians in Canada are mostly Indo-Fijian).

**Population-group constraint (Dec 2026, `popgroup.py`).** Ethnic origin alone under-counted
racialised groups whose members often report long-settled origins (e.g. North Preston, NS: DA
12090798 is 58 % Black in the population-group question but only 39 % of origin-based persons were
Black; nationally the origin method gave European 74 %, South Asian 5.6 %, African 2.7 %, Indigenous
2.9 % against census population groups of about 70 % white, 7.1 % South Asian, 4.2 % Black and 5.0 %
Indigenous identity). Each DA's people are now first split by visible minority (chars 1685-1697) and
Indigenous identity (1403-1409, scaled to the DA population), then each bucket is split by the
compatible origins reported in that DA plus 5 persons' worth of the census division's mix for that
bucket (province, then Canada as fallbacks); default leaves (e.g. Black -> Black Canadian) when no
compatible origin is reported. 56,072 of 57,758 DAs have population-group data; the rest keep the
origin method. Result: European 69.6 %, South Asian 7.4 %, East Asian 5.3 %, African 4.2 %,
Southeast Asian 3.4 %, Indigenous American 3.4 % + Métis.

**Boundaries (problem).** 2021 DA polygons could not be fetched: the geo.statcan.gc.ca query service
answered 503/504 ("The website is currently unavailable") on 2026-12-01 and the boundary zips are on
www12. The 2016 DA file on ftp.maps.canada.ca (56,590 polygons) is used:
- 54,789 2021 DAs keep their 2016 code and polygon.
- 2,927 2021 DAs (3.28 M people) have new codes; their CSD is read from the profile's row order
  (99.8 % agreement on matched DAs). Per CSD they are pooled onto the union of the CSD's retired 2016
  polygons; where a CSD has none, they are spread over its DAs by population (60,618 people);
  40,075 people in CSDs without any 2016 DA are dropped.
- `rescale_group` = census division.
Swap in the 2021 DA file (lda_000b21a_e) when reachable; the pooling code then becomes a no-op.

**Check.** Adapter person shares vs national response shares (origin responses / all responses of the
250 origins): Canadian 12.8 vs 10.5; English 9.7 vs 9.4; French 8.6 vs 7.1; Irish 8.3 vs 7.8; Scottish
8.0 vs 7.7; German 5.5 vs 5.5; Chinese 4.0 vs 3.2; Italian 3.2 vs 2.7; Indian 2.9 vs 2.4; Québécois
2.5 vs 1.7. The >1 pp gaps (Canadian, French) are the intended effect of the 1/k split: in Quebec and
other francophone DAs people report fewer origins each (often "Canadian" or "French" alone), so each
response there stands for more people than in anglophone DAs where three or four British Isles
origins per person are common. StatCan's "% of population reporting" (Canadian 15.6 %, English
14.7 %) is higher again because it counts people once per origin.

**Build (2026-12-01): 399,132 dots**; shares after rescaling equal the adapter shares above to 0.01 pp;
still_unlabelled_pop = 13,923 (grid cells more than 5 km from any DA, mostly the far north).

D-057: Indian, Filipino, Pakistani, Nigerian, Ghanaian, Ethiopian and Lebanese answers stay unspecified
through resolve and are split by census subdivision in taxonomy/overlays/convert_can_diaspora.csv,
which also turns part of Mestizo Mexicans and Ladino Guatemalans Indigenous
(scripts/make_can_diaspora_splits.py).

- D-067: post-census newcomers (growth_since_census.csv) are placed by census division
  (growth_regions.csv, scripts/make_can_growth_regions.py; the adapter's rescale_group is the CDUID) and lean
  towards each unit's own mix of the origin's groups (alpha 1).
