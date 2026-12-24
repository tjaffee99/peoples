# Regional sub-groups at home and abroad (D-051, December 2026)

Rows: `taxonomy/overlays/convert_regional_subgroups.csv` (108) and six `USA,BGD` / `CAN,BGD` rows
in `taxonomy/diaspora_overrides.csv`, all written by `scripts/make_regional_subgroups.py`
(its docstring lists the inputs and how to fetch them).

## What was wrong (docs/compositions.csv before this change)

| Country | Before |
|---|---|
| Bangladesh | Bengali 171.2 M, Sylheti 700, Chittagonian 200 |
| India | Bengali 105.1 M, Sylheti 0 |
| USA | Han unspecified 4.77 M, Cantonese 237k, Foochow 0; Bengali 448k, Sylheti 0 |
| Canada | Han unspecified 1.59 M, Cantonese 31k; Bengali 185k, Sylheti 283 |
| Australia / New Zealand | Han unspecified 1.20 M / 257k; Cantonese 101k / 12k |
| Malaysia / Indonesia / Thailand | Han unspecified 7.52 M / 3.46 M / 8.30 M |

## Sylheti and Chittagonian abroad: Social Connectedness Index

Source: Meta's Social Connectedness Index (HDX, release covering 26 Dec 2025 to 25 Jan 2026,
CC0). The `gadm2` file pairs every Bangladeshi district with every US, Canadian and UK county.
Only the Bangladesh shard was read (by HTTP range request from the 5 GB zip). For each county, the
district SCIs are weighted by district population (BBS PHC 2022), and the share pointing to Sylhet
division and to Chattogram + Cox's Bazar is taken.

Raw shares understate regional origin because everyone has friends in Dhaka. Calibration (logit
scale, slope 1.43): a county with no special link keeps the national population share (Sylhet
6.7%, Chittagong + Cox's Bazar 5.6%), and the UK's Sylheti hubs (Oldham, Bradford, Luton; raw
0.68) map to 0.90, the share of British Bangladeshis from Sylhet already used for `GBR,BGD`.

| Hub | Raw Sylhet | Raw Chittagong | Sylheti | Chittagonian |
|---|---:|---:|---:|---:|
| Wayne County MI (Hamtramck, Detroit) | 0.661 | 0.033 | 0.89 | 0.03 |
| Macomb County MI (Warren, Sterling Heights) | 0.706 | 0.032 | 0.92 | 0.02 |
| Passaic County NJ (Paterson) | 0.673 | 0.035 | 0.90 | 0.03 |
| Essex County NJ (Newark, Irvington) | 0.338 | 0.048 | 0.54 | 0.05 |
| Atlantic County NJ (Atlantic City) | 0.140 | 0.231 | 0.19 | 0.38 |
| Bronx NY (Parkchester, Castle Hill) | 0.362 | 0.039 | 0.58 | 0.03 |
| Queens NY (Jackson Heights, Jamaica, Ozone Park) | 0.192 | 0.062 | 0.28 | 0.07 |
| Manhattan NY | 0.173 | 0.053 | 0.25 | 0.05 |
| Brooklyn NY (Kensington) | 0.090 | 0.114 | 0.10 | 0.15 |
| Erie County NY (Buffalo East Side) | 0.258 | 0.075 | 0.41 | 0.08 |
| Philadelphia PA | 0.270 | 0.102 | 0.43 | 0.13 |
| Gwinnett County GA | 0.193 | 0.068 | 0.29 | 0.07 |
| Suffolk County MA (Boston) | 0.096 | 0.117 | 0.11 | 0.16 |
| Middlesex County MA | 0.096 | 0.127 | 0.11 | 0.18 |
| Toronto ON | 0.379 | 0.053 | 0.61 | 0.05 |
| Montreal QC | 0.456 | 0.061 | 0.71 | 0.06 |

Non-hub counties come out near the national share (Los Angeles 0.09/0.10, Cook 0.11/0.08,
Harris 0.07/0.09, Dallas 0.08/0.12, Fairfax 0.08/0.13, Hudson 0.10/0.09), which sets the US
background at 10% / 10%. Peel (0.28) and York (0.14) set Canada's at 20% / 10%.

The hubs agree with what is known: Hamtramck's community came from Sylhet (Conant Avenue
settlement since the late 1990s), and Paterson, Buffalo's East Side, the Bronx and Toronto's
Danforth East are Sylheti-heavy. OpenStreetMap restaurant tags are too sparse to measure anything
(29 Bangladeshi-tagged restaurants in the sampled metros). They do cluster where the SCI points:
Toronto east 10, Bronx Parkchester 4, Buffalo 2, Kensington 2.

Two signals were found but not used: Brooklyn's strong ties to Noakhali (0.36 raw; there is no
Noakhailla leaf), and Atlantic City's Chittagong ties (0.38 after calibration; used).

Caveats: Facebook users are not a census. The calibration rests on one external anchor. Convert
rows act on all `sas.bengali` in a county, including West Bengal-origin Indians, which is why
hubs were limited to counties where Bengali speakers are mostly Bangladeshi (ACS 2009-2013 county
language table: Queens 50k, Kings 17k, Bronx 13k, Wayne 8k, Passaic 4k Bengali speakers).

## Cantonese and Foochow among Chinese Americans

Source: US Census Bureau, ACS 2020-2024 5-year PUMS (`scripts/cantonese_pums.py`; results in
`scripts/cantonese_pums_2020_2024.csv`). The Cantonese share is Cantonese / (Cantonese + Mandarin)
speakers. Min Nan is left out because most of it is Taiwanese and Taiwanese are their own leaf.
Nationally the share is 0.409, and 0.274 outside the 62 listed counties. The counties are those with
5,000+ Chinese speakers in the 2009-2013 ACS language table. The share is applied to "Chinese, except
Taiwanese" (`eas.han.unspecified`). The rest stays unspecified: mostly Mandarin speakers from many
provinces, which the ACS cannot place.

An earlier version of these rows used the 2009-2013 table, where the national share was 0.483. The
newer share is lower in 46 of the 62 counties, and in 30 of them by more than its margin of error.
Queens, Brooklyn, Los Angeles and San Francisco moved by about 0.04 or less.

Alameda, Los Angeles, San Mateo, Santa Clara and Orange counties are split, because their parts differ
too much for one share (`scripts/cantonese_pums_areas_2020_2024.csv`). Alameda:

| Area | Chinese speakers | Cantonese (90% margin) | How it is placed |
|---|---:|---:|---|
| Oakland to Hayward, with Alameda and San Leandro | 70,324 | 0.76 (±0.03) | two circles |
| Fremont, Newark, Union City | 48,924 | 0.33 (±0.03) | circle |
| Pleasanton, Dublin, Livermore | 16,198 | 0.40 (±0.07) | circle |
| Berkeley, Albany | 9,949 | 0.21 (±0.07) | county row |

The county row takes the lowest share and the circles raise it. The circles do not overlap and hold 93
to 98% of each area's immigrants from China and Hong Kong (ACS 2020-2024 tracts, table B05006). People
outside every circle get the Berkeley share, so the county averages 0.54 on a test grid against 0.55
in the survey.

Los Angeles:

| Area | Chinese speakers | Cantonese (90% margin) | How it is placed | Average on a test grid |
|---|---:|---:|---|---:|
| Chinatown, Downtown, Northeast LA | 20,756 | 0.65 (±0.07) | circle | 0.58 |
| Monterey Park to West Covina, with Alhambra and El Monte | 123,625 | 0.56 (±0.03) | three circles | 0.53 |
| Arcadia, San Gabriel, Temple City, Pasadena | 68,114 | 0.38 (±0.04) | two circles | 0.39 |
| Rest of the county, with Diamond Bar, Rowland Heights and the Westside | 158,000 | 0.26 (±0.02) | county row | 0.27 |

These areas interlock, so the circles fit less well than in Alameda. They hold 82%, 93% and 61% of the
first three areas' immigrants from China and Hong Kong. Another 21% of the Arcadia and Pasadena area
falls in a neighbour's circle, San Gabriel city among them, and gets 0.56. The county averages 0.40
on the test grid against 0.41 in the survey. Weighted by those immigrants, a tract's share is on average
0.03 from its area's survey share. With one share for the whole county it was 0.13. No circle reaches
immigrants in Orange, San Bernardino or Ventura counties.

San Mateo and Santa Clara:

| Area | Chinese speakers | Cantonese (90% margin) | How it is placed | Average on map |
|---|---:|---:|---|---:|
| Daly City, Pacifica, South San Francisco, San Bruno | 28,501 | 0.88 (±0.03) | circle | 0.85 |
| Millbrae, Burlingame, north San Mateo | 12,549 | 0.51 (±0.08) | circle | 0.49 |
| Rest of San Mateo County, with Foster City, Redwood City and Menlo Park | 26,259 | 0.27 (±0.04) | county row | 0.27 |
| Milpitas, Berryessa, East San Jose, Evergreen, with Morgan Hill and Gilroy | 44,192 | 0.47 (±0.05) | two circles | 0.44 |
| Sunnyvale, Santa Clara, central and north San Jose | 54,431 | 0.27 (±0.04) | two circles | 0.26 |
| Rest of Santa Clara County, with Cupertino, Palo Alto and Almaden | 86,054 | 0.18 (±0.03) | county row | 0.18 |

The averages spread each tract's immigrants over a disc of the tract's area, because Daly City's tracts
sit right on the county line. The circles hold 95% and 87% of the first two San Mateo areas' immigrants
and 89% and 83% of the first two Santa Clara areas'. San Mateo averages 0.55 (0.57 if every tract had its
area's share) and Santa Clara 0.26 (0.27). The Daly City circle crosses the San Francisco line by about
350 m. That raises about 1,500 of San Francisco's 94,000 immigrants from 0.81 to 0.97. Gilroy and Morgan
Hill are outside the circles and get 0.18.

Orange County gets one circle, for Little Saigon (Westminster, Garden Grove, Stanton, west Santa Ana).
Its 5,183 Chinese speakers are 0.58 (±0.12) Cantonese against 0.22 (±0.03) in the rest of the county. The
row is low confidence because only 129 sample records name a variety. About 43% of its Cantonese speakers
were born in Vietnam, so their share says little about Hong Kong or Guangdong migration. The circle holds
70% of the area's immigrants from China and Hong Kong and about 70 people from outside it. The other
parts of the county are too close to each other for the survey to separate.

Queens and Brooklyn are split into eleven areas made of community districts, for Cantonese and Foochow:

| Area | Chinese speakers | Cantonese, survey | Cantonese, corrected (90% margin) | Foochow | Average on map, Cantonese / Foochow |
|---|---:|---:|---:|---:|---:|
| Flushing, Murray Hill, Whitestone | 89,033 | 0.30 | 0.20 (±0.04) | 0.55 | 0.20 / 0.50 |
| Elmhurst, Corona, Jackson Heights | 25,121 | 0.40 | 0.40 (±0.07) | 0.44 | 0.38 / 0.44 |
| Bayside, Fresh Meadows | 45,588 | 0.41 | 0.36 (±0.06) | 0.36 | 0.35 / 0.35 |
| Forest Hills, Woodside, Astoria | 29,869 | 0.41 | 0.35 (±0.06) | 0.19 | 0.33 / 0.20 |
| Ridgewood, Maspeth, Middle Village | 8,707 | 0.41 | 0.28 (±0.10) | 0.54 | 0.27 / 0.51 |
| Richmond Hill, Ozone Park, southeast Queens | 15,672 | 0.66 | 0.66 (±0.11) | 0.22 | 0.52 / 0.22 |
| Sunset Park, Borough Park | 39,784 | 0.63 | 0.25 (±0.05) | 0.67 | 0.26 / 0.59 |
| Bay Ridge, Dyker Heights | 19,568 | 0.59 | 0.59 (±0.08) | 0.37 | 0.53 / 0.30 |
| Bensonhurst, Bath Beach | 53,168 | 0.88 | 0.87 (±0.05) | 0.10 | 0.85 / 0.10 |
| Sheepshead Bay, Coney Island, Flatbush, Canarsie | 31,990 | 0.80 | 0.76 (±0.09) | 0.16 | 0.71 / 0.15 |
| Downtown and north Brooklyn | 21,211 | 0.52 | 0.52 (±0.07) | 0.06 | 0.48 / 0.07 |

Fujianese speakers often answer only "Chinese". In Sunset Park 85% of speakers do, so its survey share
of 0.65 comes from the other 15% and overstates Cantonese. In Bensonhurst and Sheepshead Bay, where few
owners have Fujianese surnames, 40% of speakers name a variety. The corrected share assumes Cantonese
speakers name theirs at that rate everywhere in the two boroughs, and never exceeds the survey share.
The correction does not use surnames, but it agrees better with them: across 17 neighbourhoods its
correlation with the Fujianese share fitted from surnames alone is -0.73, against -0.59 for the survey
share. It is also used for Manhattan (below), where 32% name a variety, and nowhere else.

Philadelphia (30%) was checked and left alone. The Brooklyn rate would lower Cantonese from 0.46 to 0.34
(±0.08), but the local evidence does not support that rate. In the four Pennsylvania suburban counties
only 31% name a variety, and that rate gives 0.44 (surnames there were not checked). Inside the city 18%
name one in the Northeast and 50% in South Philadelphia and Center City, yet both have mostly Fujianese
surnames among owners. So the low rate there is not a clear sign of Fujianese speakers.

Foochow is fitted to the same city property roll as before, with each block placed in its community
district by PLUTO. The county rows carry the lowest Cantonese and the lowest Foochow share of any area
and 19 circles raise them. Each area's circles hold 68 to 96% of its immigrants from China and Hong Kong.
People they miss mostly stay unspecified, so Queens averages 0.30 Cantonese and 0.40 Foochow on the map
(0.31 and 0.43 if none were missed) and Brooklyn 0.59 and 0.25 (0.62 and 0.28). An immigrant's place on
the map has on average 3% of its mix wrong. With one mix per borough it was 16%.

Manhattan is split in two, with the same correction:

| Area | Chinese speakers | Cantonese, survey | Cantonese, corrected (90% margin) | Foochow |
|---|---:|---:|---:|---:|
| Chinatown, Lower East Side, East Village (community district 3) | 30,219 | 0.67 | 0.41 (±0.08) | 0.50 |
| Rest of Manhattan | 48,831 | 0.37 | 0.33 (±0.09) | 0.02 |

The borough still totals 20% Foochow, from published estimates. The rest of Manhattan gets the 2% its
owners' surnames give and district 3 gets what is left of the 20%. Owner surnames in district 3 point the
same way but give only 24%, because its Fuzhounese mostly rent. Three circles hold 93% of the district's
immigrants from China and Hong Kong.

Norfolk and Middlesex counties MA are split too, without the correction:

| Area | Chinese speakers | Cantonese (90% margin) | Foochow | Average on map, Cantonese / Foochow |
|---|---:|---:|---:|---:|
| Quincy | 15,439 | 0.69 (±0.11) | 0.24 | 0.68 / 0.23 |
| Braintree, Randolph, Weymouth, Norwood, Canton, Sharon | 10,542 | 0.75 (±0.11) | 0.08 | 0.68 / 0.08 |
| Rest of Norfolk County, with Brookline and Needham | 10,193 | 0.30 (±0.08) | 0.05 | 0.30 / 0.05 |
| Malden, Medford | 11,073 | 0.60 (±0.12) | 0.06 | 0.53 / 0.06 |
| Rest of Middlesex County, with Cambridge, Newton and Lexington | 49,323 | 0.24 (±0.04) | 0.04 | 0.24 / 0.04 |

Foochow comes from owner names by town in the state's assessor records (MassGIS L3_ASSESS). The Malden
and Middlesex ranges include zero. The circles hold 98% of
Quincy's immigrants from China and Hong Kong, 84% in the Braintree to Sharon area and 82% in Malden and
Medford. About 80 immigrants in Plymouth and Bristol counties fall inside a circle. None in Boston do.

King County WA is split on Cantonese only, without the correction:

| Area | Chinese speakers | Cantonese (90% margin) | Average on map |
|---|---:|---:|---:|
| Southeast and West Seattle | 9,939 | 0.77 (±0.09) | 0.75 |
| Renton, Tukwila, Burien | 8,712 | 0.64 (±0.11) | 0.61 |
| Kent, Auburn, Federal Way | 6,772 | 0.48 (±0.12) | 0.42 |
| Rest of the county, with Bellevue, Redmond and the rest of Seattle | 83,239 | 0.24 (±0.03) | 0.24 |

The rest includes Shoreline, Bothell and Woodinville, which have 0.40 (±0.10) on their own. They are too
spread out for a circle. Foochow stays at 0 here. The latest buyer names in the county assessor's sales
file (about 14,300 with one of the eight surnames) give 1% and every area's range includes zero. The circles hold 96%, 74% and 69%
of the three areas' immigrants from China and Hong Kong. Another 18% of the Renton area falls in a neighbour's circle.

Honolulu and Clark County NV are split too, without the correction:

| Area | Chinese speakers | Cantonese (90% margin) | Foochow | Average on map, Cantonese / Foochow |
|---|---:|---:|---:|---:|
| Waikiki, Makiki, Manoa | 8,555 | 0.35 (±0.12) | 0.05 | 0.36 / 0.06 |
| Rest of Oahu | 25,519 | 0.63 (±0.08) | 0.08 | 0.62 / 0.08 |
| Spring Valley NV, with the Las Vegas Chinatown | 13,557 | 0.55 (±0.13) | 0 | 0.52 / 0 |
| Rest of Clark County NV | 18,504 | 0.34 (±0.08) | 0 | 0.35 / 0 |

Foochow in Honolulu comes from 2,300 owner names in the county's property tax records. I counted only
owners with a Hawaii mailing address. A smaller list of health providers gives about 2% for the county
against 7% here. Foochow stays at 0 in Clark County because owner names there give about 2% with a range
that includes zero. Three circles hold 96% of the immigrants from China and Hong Kong on the rest of Oahu.
One circle holds 84% of those in Spring Valley.

San Bernardino County CA and Fort Bend County TX are split too, without the correction:

| Area | Chinese speakers | Cantonese (90% margin) | Foochow | Average on map, Cantonese / Foochow |
|---|---:|---:|---:|---:|
| Chino, Chino Hills | 19,531 | 0.18 (±0.06) | 0 | 0.18 / 0 |
| Rest of San Bernardino County | 24,863 | 0.32 (±0.08) | 0 | 0.31 / 0 |
| Katy side of Fort Bend (Cinco Ranch, Fulshear) | 12,840 | 0.12 (±0.10) | 0.05 | 0.12 / 0.05 |
| Rest of Fort Bend, with Sugar Land | 17,809 | 0.31 (±0.12) | 0.05 | 0.30 / 0.05 |

Fort Bend's Foochow comes from about 4,500 owner names in the appraisal district's public data. Maricopa
County AZ is not split but gets 4% Foochow from about 2,800 owner names in the assessor's parcel data. I
counted only owners who get their mail at the property. Both ranges come close to zero. San Bernardino
stays at 0 because I only have names from licence lists there. The circles hold 87% of the immigrants from
China and Hong Kong outside Chino in San Bernardino and 97% of those outside the Katy side in Fort Bend.

Riverside County CA is split on Cantonese only, without the correction:

| Area | Chinese speakers | Cantonese (90% margin) | Average on map |
|---|---:|---:|---:|
| Eastvale, Jurupa Valley | 8,342 | 0.12 (±0.10) | 0.12 |
| Rest of Riverside County | 15,697 | 0.31 (±0.08) | 0.28 |

Five circles hold 87% of the immigrants from China and Hong Kong outside Eastvale and Jurupa Valley.
Real estate licensees and health providers there suggest 6% to 8% Foochow. I left it at 0 because licence
lists disagree with owner names elsewhere. Snohomish County WA is not split but gets 4% Foochow from about
1,800 owner names in the county's parcel layer (range 1% to 7%). I counted only owners who get their mail
at the property.

Multnomah County OR and St. Louis County MO are split, without the correction:

| Area | Chinese speakers | Cantonese (90% margin) | Foochow | Average on map |
|---|---:|---:|---:|---:|
| Southeast and East Portland, Gresham | 6,180 | 0.81 (±0.08) | 0.00 | 0.78 / 0.00 |
| Rest of Multnomah | 3,797 | 0.54 (±0.17) | 0.00 | 0.54 / 0.00 |
| West and inner central St. Louis County | 5,293 | 0.11 (±0.09) | 0.03 | 0.12 / 0.04 |
| Rest of St. Louis County | 4,739 | 0.38 (±0.15) | 0.15 | 0.34 / 0.13 |
| City of St. Louis | 2,373 | 0.21 (±0.16) | no names | 0.21 / 0.03 |

The city is separate from the county but geoBoundaries calls both "St. Louis" so the county row covers both.
A circle gives the city its own survey share. That share rests on 31 sample records. The city has the
county row's 3% Foochow because I have no names there. The range for the west of the county (0% to 9%
of non-Cantonese speakers) includes zero.

Five more counties get Foochow from owners who get their mail at the property, counted in each county's
public parcel data:

| County | Owner names | Foochow | Range |
|---|---:|---:|---|
| Montgomery PA | 1,336 | 0.23 | 0.16 to 0.31 |
| Hennepin MN | 790 | 0.12 | 0.06 to 0.19 |
| Miami-Dade FL | 884 | 0.12 | 0.04 to 0.20 |
| Franklin OH | 520 | 0.11 | 0.07 to 0.18 |
| Cuyahoga OH | 653 | 0.06 | 0.03 to 0.11 |

Health provider lists give about 0% in Hennepin and St. Louis County and 2% in Miami-Dade. They also gave
lower shares than owner names in Queens and Philadelphia. In Franklin only about 37% of the parcels with
these surnames have an owner who gets mail there. Multnomah's owner names give 0%.

Facebook's SCI has no Hong Kong, Macau or mainland China rows in this release, so it could not
help here.

Foochow: the 2009-2013 ACS "Fuchow" category is near zero (1,315 nationally) because speakers answer
"Chinese" or Mandarin. Queens (58k) and Brooklyn (19k) have large unnamed "Chinese" remainders,
consistent with that. Published estimates are 70,000 to 200,000 for New York City and 150,000 to
300,000 nationally.

So the Foochow shares come from surnames (`scripts/foochow_surnames.py`). Zheng and Lin are common in
Fuzhou and rare in most of China, Zhang and Wang the reverse. Counts of eight surnames are fitted as a
mix of Fuzhou, other mainland, Guangdong and Taiwan profiles:

- National, 2020 Census surname file: about 434,000 people (290,000 to 620,000 when the profiles are
  perturbed). It has 43,117 Zheng and 122,053 Zhang.
- By place, owner names in public property records: twenty-four counties, plus Connecticut and North Carolina
  pooled as the background for unlisted counties. The share is taken from the non-Cantonese part, so
  Cantonese keeps its survey share. Fairfield and New Haven both use the Connecticut statewide counts.
  Cook County IL gets 6% and Suffolk County MA 1%. The Suffolk counts cover the City of Boston only,
  and its range (0 to 4%) includes zero.
- Nassau County NY gets 15%. It has no public owner names, so its counts are health providers (NPPES)
  and real estate licensees (NY Department of State) who work there, 585 names in all. The two lists
  disagree: 9% from providers and 23% from licensees. NPPES also gives lower shares than owner names
  do in Queens and Philadelphia.
- Manhattan stays at 20% overall from published estimates, nearly all of it in community district 3. Its owners show few Fujianese surnames, but its
  Fuzhounese around East Broadway mostly rent.

Scaled to 4.77 M, the rows give about 489,000 Foochow nationally and 208,000 in New York City, just
above the published range for the city. Each row is weighted by its Chinese speakers. The two
national figures share the same profiles, so they are not fully independent.

Limits: the Fuzhou profile is partly assumed (only Chen, Lin and Huang have reported shares). Wenzhou
also has many Zhengs and could inflate Queens. Owners are not residents. Other listed counties,
including all of California and most of Texas, have no name data here and stay at 0,
which is an undercount. Restaurant names only agree qualitatively: New York City inspection records
list Fuzhou or Changle names in Sunset Park, East Broadway and Flushing.

About 61% of Chinese speakers answer only "Chinese" and name no variety, so the shares describe the
other 39%. English-only Chinese Americans are not counted, and they skew to the older
Cantonese/Taishanese migration, so the shares may be low for all Chinese Americans. PUMAs cross county
lines around Fairfield and New Haven CT and Fairfax VA. Rows with a margin of 0.10 or more are marked
low confidence.

| County | Chinese speakers (2020-24) | Cantonese, survey (90% margin) | Cantonese on map | Foochow | Left unspecified |
|---|---:|---:|---:|---:|---:|
| California/Los Angeles (split, see above) | 370,495 | 0.41 (±0.02) | 0.26 to 0.65 | 0.00 | 0.35 to 0.74 |
| New York/Queens (split, see above) | 213,990 | 0.40 (±0.03) | 0.20 to 0.66 | 0.19 to 0.55 | 0.12 to 0.61 |
| California/Santa Clara (split, see above) | 184,677 | 0.28 (±0.02) | 0.18 to 0.47 | 0.00 | 0.53 to 0.82 |
| New York/Kings (split, see above) | 165,721 | 0.73 (±0.03) | 0.25 to 0.87 | 0.06 to 0.67 | 0.02 to 0.68 |
| California/Alameda (split, see above) | 145,395 | 0.55 (±0.02) | 0.21 to 0.76 | 0.00 | 0.24 to 0.79 |
| California/San Francisco | 139,981 | 0.81 (±0.02) | 0.81 | 0.00 | 0.19 |
| Washington/King (split, see above) | 108,662 | 0.35 (±0.03) | 0.24 to 0.77 | 0.00 | 0.23 to 0.76 |
| California/Orange (split, see above) | 91,026 | 0.24 (±0.03) | 0.22 to 0.58 | 0.00 | 0.42 to 0.78 |
| New York/New York (split, see above) | 79,050 | 0.46 (±0.06) | 0.33 to 0.41 | 0.02 to 0.50 | 0.09 to 0.65 |
| California/San Mateo (split, see above) | 67,309 | 0.60 (±0.04) | 0.27 to 0.88 | 0.00 | 0.12 to 0.73 |
| Illinois/Cook | 67,092 | 0.51 (±0.05) | 0.51 | 0.06 | 0.44 |
| Massachusetts/Middlesex (split, see above) | 60,396 | 0.31 (±0.04) | 0.24 to 0.60 | 0.04 to 0.06 | 0.34 to 0.73 |
| California/San Diego | 50,518 | 0.31 (±0.05) | 0.31 | 0.00 | 0.69 |
| Texas/Harris | 46,129 | 0.35 (±0.05) | 0.35 | 0.00 | 0.65 |
| California/San Bernardino (split, see above) | 44,394 | 0.25 (±0.05) | 0.18 to 0.32 | 0.00 | 0.68 to 0.82 |
| Pennsylvania/Philadelphia | 38,354 | 0.46 (±0.07) | 0.46 | 0.42 | 0.12 |
| New York/Nassau | 38,060 | 0.43 (±0.07) | 0.43 | 0.15 | 0.42 |
| California/Contra Costa | 37,685 | 0.49 (±0.06) | 0.49 | 0.00 | 0.51 |
| Massachusetts/Norfolk (split, see above) | 36,174 | 0.61 (±0.06) | 0.30 to 0.75 | 0.05 to 0.24 | 0.07 to 0.65 |
| Maryland/Montgomery | 36,060 | 0.23 (±0.04) | 0.23 | 0.00 | 0.77 |
| California/Sacramento | 34,365 | 0.68 (±0.06) | 0.68 | 0.00 | 0.32 |
| Hawaii/Honolulu (split, see above) | 34,074 | 0.57 (±0.07) | 0.35 to 0.63 | 0.05 to 0.08 | 0.29 to 0.60 |
| Nevada/Clark (split, see above) | 32,061 | 0.42 (±0.07) | 0.34 to 0.55 | 0.00 | 0.45 to 0.66 |
| Texas/Fort Bend (split, see above) | 30,649 | 0.23 (±0.10) | 0.12 to 0.31 | 0.05 | 0.64 to 0.83 |
| New York/Richmond | 30,469 | 0.71 (±0.07) | 0.71 | 0.26 | 0.03 |
| Massachusetts/Suffolk | 28,382 | 0.56 (±0.06) | 0.56 | 0.01 | 0.43 |
| Texas/Collin | 27,892 | 0.24 (±0.07) | 0.24 | 0.00 | 0.76 |
| Virginia/Fairfax | 27,700 | 0.26 (±0.06) | 0.26 | 0.00 | 0.74 |
| Arizona/Maricopa | 27,284 | 0.30 (±0.08) | 0.30 | 0.04 | 0.66 |
| California/Riverside (split, see above) | 24,039 | 0.25 (±0.07) | 0.12 to 0.31 | 0.00 | 0.69 to 0.88 |
| New Jersey/Middlesex | 23,331 | 0.30 (±0.06) | 0.30 | 0.00 | 0.70 |
| New Jersey/Hudson | 19,863 | 0.22 (±0.06) | 0.22 | 0.00 | 0.78 |
| New Jersey/Bergen | 18,077 | 0.37 (±0.08) | 0.37 | 0.00 | 0.63 |
| Georgia/Gwinnett | 16,607 | 0.28 (±0.08) | 0.28 | 0.00 | 0.72 |
| Michigan/Oakland | 15,567 | 0.46 (±0.12) | 0.46 | 0.00 | 0.54 |
| Georgia/Fulton | 14,969 | 0.23 (±0.10) | 0.23 | 0.00 | 0.77 |
| Texas/Travis | 14,490 | 0.29 (±0.07) | 0.29 | 0.00 | 0.71 |
| Texas/Dallas | 13,246 | 0.28 (±0.10) | 0.28 | 0.00 | 0.72 |
| New York/Suffolk | 13,160 | 0.40 (±0.08) | 0.40 | 0.19 | 0.41 |
| North Carolina/Wake | 12,506 | 0.20 (±0.08) | 0.20 | 0.13 | 0.66 |
| New Jersey/Somerset | 12,027 | 0.20 (±0.08) | 0.20 | 0.00 | 0.80 |
| Washington/Snohomish | 11,812 | 0.36 (±0.09) | 0.36 | 0.04 | 0.61 |
| Pennsylvania/Allegheny | 11,122 | 0.17 (±0.09) | 0.17 | 0.00 | 0.83 |
| Ohio/Franklin | 11,099 | 0.25 (±0.12) | 0.25 | 0.11 | 0.64 |
| Maryland/Howard | 10,940 | 0.46 (±0.13) | 0.46 | 0.00 | 0.54 |
| Pennsylvania/Montgomery | 10,860 | 0.24 (±0.10) | 0.24 | 0.23 | 0.53 |
| New York/Westchester | 10,679 | 0.23 (±0.08) | 0.23 | 0.14 | 0.64 |
| Connecticut/Fairfield | 10,318 | 0.19 (±0.09) | 0.19 | 0.21 | 0.60 |
| Illinois/DuPage | 10,083 | 0.24 (±0.08) | 0.24 | 0.00 | 0.76 |
| Missouri/St. Louis (split, see above) | 10,032 | 0.24 (±0.10) | 0.11 to 0.38 | 0.03 to 0.15 | 0.47 to 0.86 |
| Michigan/Washtenaw | 9,989 | 0.14 (±0.08) | 0.14 | 0.00 | 0.86 |
| Oregon/Multnomah (split, see above) | 9,977 | 0.70 (±0.10) | 0.54 to 0.81 | 0.00 | 0.19 to 0.46 |
| Minnesota/Hennepin | 9,643 | 0.24 (±0.11) | 0.24 | 0.12 | 0.64 |
| Florida/Broward | 9,494 | 0.38 (±0.14) | 0.38 | 0.09 | 0.53 |
| New Jersey/Essex | 9,209 | 0.20 (±0.08) | 0.20 | 0.00 | 0.80 |
| New Jersey/Morris | 9,059 | 0.41 (±0.15) | 0.41 | 0.00 | 0.59 |
| Ohio/Cuyahoga | 8,688 | 0.44 (±0.11) | 0.44 | 0.06 | 0.50 |
| Florida/Miami-Dade | 8,534 | 0.24 (±0.08) | 0.24 | 0.12 | 0.64 |
| Connecticut/New Haven | 7,902 | 0.26 (±0.12) | 0.26 | 0.20 | 0.55 |
| New Jersey/Monmouth | 7,728 | 0.36 (±0.12) | 0.36 | 0.00 | 0.64 |
| Illinois/Lake | 6,965 | 0.17 (±0.10) | 0.17 | 0.00 | 0.83 |
| California/Ventura | 6,474 | 0.19 (±0.09) | 0.19 | 0.00 | 0.81 |
| Rest of the US | 790,908 | 0.27 (±0.01) | 0.27 | 0.19 | 0.54 |

## Elsewhere

| Country | Rule | Source |
|---|---|---|
| Bangladesh | Sylhet division 90% Sylheti; Chattogram 85%, Cox's Bazar 90% Chittagonian | Language areas (Ethnologue via Wikipedia); BBS PHC 2022 |
| India | Barak Valley (Cachar, Karimganj, Hailakandi) 90% Sylheti | Census 2011 (3.62 M); Wikipedia "Barak Valley" |
| Canada | 46% Cantonese | 2021 Census: Toronto MT Mandarin 4.5%, Cantonese 4.3%; Vancouver home language 21% vs 18% |
| Australia | 30% Cantonese | ABS 2021: Mandarin 685,274, Cantonese 295,281 |
| New Zealand | 36% Cantonese | Stats NZ 2018: Northern Chinese 95,253, Yue 52,767 |
| Thailand | Teochew 56, Hakka 16, Hainanese 12, Hokkien 7, Cantonese 7% | Commonly cited; primary source not traced (low confidence) |

## Malaysia by state

Source: Department of Statistics Malaysia, *Population of Chinese dialect groups, 2000*
(unpublished), as tabulated in Voon (2024), "The Hakkas of Malaysia to 1970", *Malaysian Journal
of Chinese Studies* 13(1): 37-59, Table 2. Its national totals (Hokkien 2.02 M, Hakka 1.09 M,
Cantonese 1.07 M, Teochew 0.50 M, Foochow 0.25 M, Hainanese 0.14 M, Kwongsai 0.05 M) match the
counts in Ember, Ember & Skoggard (2004), *Encyclopedia of Diasporas*, p. 698. Voon notes a 5.7%
gap between this unpublished tabulation and the published Chinese total. The remainder (Henghua,
Hockchia, others) stays unspecified. Labuan and Putrajaya are not in the table and take the
national shares. These rows replace the national 1970 shares used earlier in this branch.

| State | Hakka | Hokkien | Cantonese | Teochew | Hainanese | Foochow | Kwongsai |
|---|---:|---:|---:|---:|---:|---:|---:|
| Selangor | 17.6 | 43.5 | 24.9 | 5.0 | 2.3 | 0.8 | 0.4 |
| Johor | 16.9 | 50.3 | 11.8 | 11.0 | 3.4 | 1.4 | 1.0 |
| Penang | 7.2 | 54.2 | 11.7 | 22.3 | 2.0 | 0.6 | 0.1 |
| Kuala Lumpur | 18.5 | 34.7 | 33.7 | 4.1 | 2.8 | 0.9 | 0.4 |
| Perak | 21.6 | 24.9 | 32.6 | 9.7 | 1.6 | 4.6 | 1.9 |
| Kedah | 10.6 | 45.1 | 11.0 | 27.4 | 1.6 | 0.6 | 0.3 |
| Malacca | 19.0 | 47.7 | 10.0 | 6.5 | 6.5 | 0.5 | 0.3 |
| Sarawak | 31.5 | 13.5 | 5.7 | 7.4 | 1.5 | 34.8 | 0.1 |
| Negeri Sembilan | 30.1 | 30.8 | 26.7 | 2.1 | 3.8 | 2.6 | 1.1 |
| Pahang | 18.1 | 28.5 | 29.9 | 5.2 | 3.6 | 1.5 | 9.5 |
| Sabah | 58.0 | 13.3 | 12.3 | 4.5 | 2.6 | 2.0 | 0.2 |
| Kelantan | 8.0 | 67.0 | 12.5 | 2.2 | 3.5 | 0.3 | 0.5 |
| Terengganu | 9.1 | 47.6 | 17.0 | 4.2 | 13.0 | 0.6 | 0.6 |
| Perlis | 21.0 | 48.0 | 9.5 | 14.7 | 2.3 | 0.3 | 1.7 |

## Indonesia by province

No census or survey gives dialect shares for Chinese Indonesians, and most on Java speak no
Chinese variety. Sources only say which group dominates where (Wikipedia "Chinese Indonesians",
"Pontianak Teochew", "Singkawang Hakka", "Chinese in the Bangka Belitung Islands", "Medan
Hokkien"). The rule used: a group called the majority or dominant in an area gets 0.55, the least
a majority claim supports, and the rest stays unspecified. Low confidence throughout.

| Area | Group | Claim |
|---|---|---|
| Singkawang, Bengkayang, Sambas, Mempawah | Hakka | northern West Kalimantan is Hakka-majority |
| Pontianak city, Kubu Raya, Ketapang, Kayong Utara | Teochew | central and southern West Kalimantan are Teochew-majority |
| Bangka-Belitung | Hakka | dominated by Hakka (tin-mining migration) |
| Aceh | Hakka | Hakka majority |
| North Sumatra, Riau, Jambi, West Sumatra | Hokkien | predominantly Hokkien (Medan, Riau Hokkien; Padang) |
| Central Java, East Java | Hokkien | Hokkien the dominant group |

Not split: Jakarta, West Java and Banten (mixed), the Riau Islands (one source says Teochew, another
Hokkien), Pematangsiantar's Hainanese (would overlap the North Sumatra row) and eastern Indonesia.

Placement is a separate problem. The Tier 4 model puts Chinese Indonesians in GREG's homeland
polygon, while the 2010 census puts 22.3% in Jakarta and 51.8% on Java, with 8.15% of West
Kalimantan, 8.14% of Bangka-Belitung and 7.66% of the Riau Islands Chinese. A `relocate` attempt was
tested on synthetic units and dropped: relocate only takes people from outside the listed places,
so a surplus inside West Kalimantan or Bangka (likely GREG polygons) would stay. The fix needs
province-level targets (an IPUMS-I 2010 adapter) or a relocate mode that drains places above their
share.

## Left for later

- Where Chinese Indonesians are placed (see above).
- Han, unspecified in Myanmar (1.67 M), South Africa (300k), the Philippines (88k).
- Within-state patterns in Malaysia (Sibu and Sarikei Foochow inside Sarawak, Miri and Sandakan Cantonese).
- Noakhailla, if a leaf is wanted (Brooklyn).
- The UK's Chinese (556k unspecified) and Bangladeshis outside the Sylheti hubs.
