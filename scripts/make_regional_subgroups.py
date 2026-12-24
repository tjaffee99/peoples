"""Regional sub-groups at home and abroad (D-051): Sylheti and Chittagonian in Bangladesh, Assam's
Barak Valley and the North American diaspora; Cantonese and Foochow among Chinese Americans; Han
dialect groups in Canada, Australia, New Zealand, Malaysia (by state), Indonesia (by province) and
Thailand.

Writes
  taxonomy/overlays/convert_regional_subgroups.csv   (convert overlay rows)
  taxonomy/diaspora_overrides.csv                    (USA/CAN <- BGD background rows, replaced in place)

Inputs (downloaded by hand; none are committed):
  --sci-bd     Rows of the Meta Social Connectedness Index (HDX "Facebook Social Connectedness Index",
               release 2026-01, CC0) file gadm2.zip, member gadm2_shard_BO.csv, with user_country BD
               and friend_country US, CA or GB (about 230,000 rows; columns user_country,
               friend_country, user_region, friend_region, scaled_sci).
  --gadm       Directory with GADM 4.1 gadm41_{BGD,USA,CAN,GBR}_2.json.zip (names for GID_2 codes).
  --usa-adm2   geoBoundaries gbOpen USA ADM2 GeoJSON, to check every county name the rows use.

Cantonese shares for the US come from scripts/cantonese_pums_2020_2024.csv, which is committed and
written by scripts/cantonese_pums.py.

Method, Sylheti/Chittagonian abroad. The SCI gives, for a county c and a Bangladeshi district d, the
relative probability that a Facebook user in c and one in d are friends. Weighting each district by
its population (BBS census 2022) gives the share of c's Bangladeshi ties that point to Sylhet
division (Sylheti homeland) and to Chittagong + Cox's Bazar districts (Chittagonian homeland). Ties
over-represent Dhaka (the capital), so raw shares understate regional origin. They are calibrated on
a logit scale through two points: a county with no special link keeps the national population share,
and the UK's Sylheti hubs (Oldham, Bradford, Luton: raw 0.68) map to 0.90, the share of British
Bangladeshis from Sylhet (Gardner 1995; the repo's existing GBR override). Counties named below get a
convert row raising Sylheti and Chittagonian from the national background to their calibrated value.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import math
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

from foochow_surnames import AREAS as SURNAME_AREAS, COUNTIES as SURNAME_COUNTIES, REST as SURNAME_REST, WORKPLACE, \
    foochow_share

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "taxonomy" / "overlays" / "convert_regional_subgroups.csv"
DIASPORA = ROOT / "taxonomy" / "diaspora_overrides.csv"
TAG = "D-051"

SCI_CITE = ("Meta, Social Connectedness Index (HDX 'Facebook Social Connectedness Index', release covering "
            "26 Dec 2025 - 25 Jan 2026, CC0), gadm2 pairs Bangladesh district x county; ties weighted by "
            "BBS PHC 2022 district population and calibrated to the UK (Oldham, Bradford, Luton = 0.90 Sylheti; "
            "Gardner 1995); scripts/make_regional_subgroups.py")
SCI_URL = "https://data.humdata.org/dataset/social-connectedness-index"
PUMS = Path(__file__).with_name("cantonese_pums_2020_2024.csv")
PUMS_AREAS = Path(__file__).with_name("cantonese_pums_areas_2020_2024.csv")
PUMS_CITE = ("US Census Bureau, ACS 2020-2024 5-year PUMS, language spoken at home: Cantonese / (Cantonese + "
             "Mandarin) speakers; people who answer only 'Chinese' and Min Nan speakers left out (Taiwanese are "
             "their own leaf); scripts/cantonese_pums.py. Applied to 'Chinese, except Taiwanese'; the rest stays "
             "Han, unspecified")
PUMS_URL = "https://www2.census.gov/programs-surveys/acs/data/pums/2024/5-Year/"

# BBS Population and Housing Census 2022 (millions): divisions, and districts named in the buckets.
DIV_POP = {"Barisal": 9.10, "Chittagong": 33.20, "Dhaka": 44.22, "Khulna": 17.42, "Mymensingh": 12.23,
           "Rajshahi": 20.35, "Rangpur": 17.61, "Sylhet": 11.03}
DIST_POP = {"Chittagong": 9.17, "Cox's Bazar": 2.82, "Sylhet": 3.86, "Maulvibazar": 2.12, "Habiganj": 2.36,
            "Sunamganj": 2.70, "Dhaka": 14.73, "Noakhali": 3.63, "Comilla": 6.21}
UK_HUBS = ["GBR.1.68_1", "GBR.1.10_1", "GBR.1.53_1"]          # Oldham, Bradford, Luton (GADM 4.1)
UK_TRUE = 0.90

# National background for Bangladeshi-origin people (diaspora_overrides.csv). Median calibrated share
# over the large non-hub counties printed by this script (Los Angeles, Cook, Harris, Dallas, Fairfax,
# Hudson, Middlesex NJ; Peel and York for Canada), rounded.
BACKGROUND = {"USA": {"sas.sylheti": 0.10, "sas.chittagonian": 0.10, "sas.bengali": 0.80},
              "CAN": {"sas.sylheti": 0.20, "sas.chittagonian": 0.10, "sas.bengali": 0.70}}

# Hub counties: GADM GID_2 -> (place_type, place_name, lon, lat, radius_km, label). Chosen where
# the census counts many Bengali speakers (ACS 2009-2013 county language table) or the community is
# documented, so that sas.bengali there is mostly Bangladeshi rather than West Bengal-origin.
HUBS = {
    "USA.23.86_1": ("admin2", "Michigan/Wayne", "", "", "", "Wayne County MI (Hamtramck, Detroit)"),
    "USA.23.54_1": ("admin2", "Michigan/Macomb", "", "", "", "Macomb County MI (Warren, Sterling Heights)"),
    "USA.31.16_1": ("admin2", "New Jersey/Passaic", "", "", "", "Passaic County NJ (Paterson)"),
    "USA.31.7_1": ("admin2", "New Jersey/Essex", "", "", "", "Essex County NJ (Newark, Irvington)"),
    "USA.31.1_1": ("admin2", "New Jersey/Atlantic", "", "", "", "Atlantic County NJ (Atlantic City)"),
    "USA.33.3_1": ("admin2", "New York/Bronx", "", "", "", "Bronx NY (Parkchester, Castle Hill)"),
    "USA.33.42_1": ("admin2", "New York/Queens", "", "", "", "Queens NY (Jackson Heights, Jamaica, Ozone Park)"),
    "USA.33.32_1": ("admin2", "New York/New York", "", "", "", "Manhattan NY"),
    "USA.33.24_1": ("admin2", "New York/Kings", "", "", "", "Brooklyn NY (Kensington)"),
    "USA.33.15_1": ("admin2", "New York/Erie", "", "", "", "Erie County NY (Buffalo East Side)"),
    "USA.39.51_1": ("admin2", "Pennsylvania/Philadelphia", "", "", "", "Philadelphia PA"),
    "USA.11.67_1": ("admin2", "Georgia/Gwinnett", "", "", "", "Gwinnett County GA"),
    "USA.22.13_1": ("admin2", "Massachusetts/Suffolk", "", "", "", "Suffolk County MA (Boston)"),
    "USA.22.9_1": ("admin2", "Massachusetts/Middlesex", "", "", "", "Middlesex County MA"),
    # Canada's geoBoundaries ADM2 are not census divisions: use the city as a point.
    "CAN.9.50_1": ("point", "Toronto (Danforth East, Crescent Town, Victoria Park)", -79.36, 43.70, 16, "Toronto ON"),
    "CAN.11.20_1": ("point", "Montreal island (Parc-Extension, Cote-des-Neiges)", -73.64, 45.52, 14, "Montreal QC"),
}
ISO = {"USA": "USA", "CAN": "CAN"}

# Fuzhounese (Foochow): no census category ("Fuchow" is near zero in the ACS because speakers answer
# "Chinese" or Mandarin). Shares come from surnames in property records (foochow_surnames.py),
# or in professional registers for Nassau NY, which has no public owner names. Manhattan
# keeps a published-estimate share, because its Fuzhounese (East Broadway) mostly rent.
FUZHOU = {"New York County, NY": 0.20}
FUZHOU_CITE = ("Fuzhounese in Manhattan: no census category; share set from published NYC estimates (70,000+ to "
               "150,000-200,000), centred on East Broadway; Guest, God in Chinatown (NYU Press 2003); Wikipedia "
               "'Fuzhounese Americans'")
SURNAME_CITE = ("Foochow: surname mix (Zheng, Zhang, Lin, Chen, Wang, Liu, Huang, Li) of property owners in public "
                "parcel records, December 2026, fitted to origin profiles that are partly assumed; "
                "scripts/foochow_surnames.py")
WORKPLACE_CITE = ("Foochow: surname mix (Zheng, Zhang, Lin, Chen, Wang, Liu, Huang, Li) of health providers (NPPES) and "
                  "real estate licensees (NY Department of State, data.ny.gov yg7h-zjbf) working in the county, "
                  "December 2026, fitted to origin profiles that are partly assumed; scripts/foochow_surnames.py")

# Counties whose parts differ too much for one share. The county row takes the lowest area's share and
# circles raise the others. A convert row only moves people who are still unspecified, so a circle's row
# carries (area - base) / (1 - all base shares). Circles must not overlap, or the overlap is converted twice.
# (lon, lat, km) are fitted to the 2020-2024 ACS tract counts of people born in China and Hong Kong
# (B05006). They hold 93-98% of each area's immigrants in Alameda, 95% and 87% in San Mateo and 89%
# and 83% in Santa Clara (these two with each tract spread over its area). In Los Angeles the areas
# interlock, so they hold 82%, 93% and 61%. Little Saigon's circle holds 70%. The rest get the base
# share or a neighbour's. Queens and Brooklyn count people a circle misses at the base, mostly unspecified.
# Manhattan's circles hold 93%, Quincy's 98%, and the other two Massachusetts areas' 84% and 82%.
AREA_BASE = {"06001": "Berkeley, Albany", "06037": "Rest of Los Angeles County",
             "06081": "Rest of San Mateo County", "06085": "Rest of Santa Clara County",
             "06059": "Rest of Orange County",
             "36061": "Rest of Manhattan",
             "25021": "Rest of Norfolk County", "25017": "Rest of Middlesex County",
             "53033": "Rest of King County",
             "15003": "Waikiki, Makiki, Manoa", "32003": "Rest of Clark County",
             "06071": "Chino, Chino Hills", "48157": "Katy side, Cinco Ranch, Fulshear",
             "06065": "Eastvale, Jurupa Valley", "41051": "Rest of Multnomah County",
             "29189": "West and inner central St. Louis County"}   # not listed: the lowest value of each group in any area
AREA_CIRCLES = {
    "06001": [("Oakland to Hayward", "Oakland and Alameda", -122.242, 37.787, 7.5),
              ("Oakland to Hayward", "San Leandro, Castro Valley and Hayward", -122.079, 37.692, 9.6),
              ("Fremont, Newark, Union City", "Fremont, Newark and Union City", -122.007, 37.516, 10.3),
              ("Pleasanton, Dublin, Livermore", "Pleasanton, Dublin and Livermore", -121.818, 37.654, 11.5)],
    "06037": [("Chinatown, Downtown, Northeast LA", "Chinatown and Northeast LA", -118.236, 34.078, 4.8),
              ("Monterey Park to West Covina", "Monterey Park, Alhambra and San Gabriel", -118.112, 34.048, 6.5),
              ("Monterey Park to West Covina", "El Monte, Baldwin Park and West Covina", -117.961, 34.069, 7.1),
              ("Monterey Park to West Covina", "Azusa", -117.897, 34.146, 2.7),
              ("Arcadia, San Gabriel, Pasadena", "Pasadena and San Marino", -118.163, 34.147, 4.8),
              ("Arcadia, San Gabriel, Pasadena", "Arcadia and Temple City", -118.058, 34.140, 4.3)],
    "06081": [("Daly City to San Bruno", "Daly City, Pacifica and South San Francisco", -122.443, 37.657, 6.0),
              ("Millbrae, Burlingame, north San Mateo", "Millbrae and Burlingame", -122.368, 37.574, 4.8)],
    "06085": [("Milpitas, East San Jose, Evergreen", "Milpitas, Berryessa and East San Jose", -121.830, 37.419, 8.2),
              ("Milpitas, East San Jose, Evergreen", "Evergreen", -121.766, 37.296, 5.9),
              ("Sunnyvale, Santa Clara, central San Jose", "Sunnyvale and Santa Clara", -121.996, 37.369, 5.4),
              ("Sunnyvale, Santa Clara, central San Jose", "Central San Jose", -121.892, 37.310, 4.6)],
    "06059": [("Little Saigon", "Little Saigon", -117.960, 33.762, 5.0)],
    "36081": [("Flushing, Murray Hill, Whitestone", "Flushing", -73.818, 40.751, 1.59),
              ("Flushing, Murray Hill, Whitestone", "Whitestone and College Point", -73.829, 40.783, 2.05),
              ("Elmhurst, Corona, Jackson Heights", "Elmhurst and Jackson Heights", -73.871, 40.753, 2.26),
              ("Bayside, Fresh Meadows", "Bayside and Oakland Gardens", -73.758, 40.750, 3.42),
              ("Bayside, Fresh Meadows", "Fresh Meadows", -73.808, 40.722, 1.71),
              ("Forest Hills, Woodside, Astoria", "Woodside and Long Island City", -73.928, 40.748, 2.48),
              ("Forest Hills, Woodside, Astoria", "Forest Hills", -73.847, 40.723, 1.58),
              ("Ridgewood, Maspeth, Middle Village", "Ridgewood and Maspeth", -73.892, 40.715, 2.25),
              ("Richmond Hill, Ozone Park, southeast Queens", "Rockaways", -73.765, 40.590, 2.6),
              ("Richmond Hill, Ozone Park, southeast Queens", "Richmond Hill and Ozone Park", -73.829, 40.652, 6.04)],
    "36047": [("Sunset Park, Borough Park", "Borough Park", -73.983, 40.641, 1.04),
              ("Sunset Park, Borough Park", "Sunset Park", -74.009, 40.644, 1.18),
              ("Bay Ridge, Dyker Heights", "Bay Ridge", -74.033, 40.624, 1.77),
              ("Bay Ridge, Dyker Heights", "Dyker Heights", -74.005, 40.626, 0.51),
              ("Bensonhurst, Bath Beach", "Bensonhurst", -73.996, 40.605, 1.9),
              ("Sheepshead Bay, Coney Island, Flatbush, Canarsie", "Coney Island and Sheepshead Bay", -73.931, 40.542, 6.97),
              ("Sheepshead Bay, Coney Island, Flatbush, Canarsie", "Flatbush and Midwood", -73.935, 40.633, 3.02),
              ("Downtown and north Brooklyn", "Williamsburg and Bedford-Stuyvesant", -73.948, 40.689, 3.21),
              ("Downtown and north Brooklyn", "Cypress Hills", -73.899, 40.685, 0.84)],
    "36061": [("Chinatown, Lower East Side", "Chinatown and Two Bridges", -73.990, 40.712, 1.01),
              ("Chinatown, Lower East Side", "Lower East Side", -73.972, 40.719, 0.6),
              ("Chinatown, Lower East Side", "East Village", -73.984, 40.728, 0.75)],
    "25021": [("Quincy", "Quincy", -70.996, 42.274, 4.67),
              ("Braintree, Randolph, Norwood", "Braintree, Randolph and Weymouth", -70.994, 42.177, 5.95),
              ("Braintree, Randolph, Norwood", "Norwood, Canton and Sharon", -71.163, 42.133, 7.62)],
    "25017": [("Malden, Medford", "Malden and Medford", -71.081, 42.424, 2.9)],
    "53033": [("Southeast and West Seattle", "Southeast and West Seattle", -122.359, 47.515, 9.34),
              ("Renton, Tukwila, Burien", "Renton and Tukwila", -122.174, 47.473, 5.21),
              ("Kent, Auburn, Federal Way", "Kent, Auburn and Federal Way", -122.268, 47.347, 10.32)],
    "15003": [("Rest of Oahu", "Nuuanu, Kalihi and Kaneohe", -157.868, 21.389, 9.18),
              ("Rest of Oahu", "Pearl City, Mililani and Ewa", -158.072, 21.399, 11.9),
              ("Rest of Oahu", "East Honolulu", -157.722, 21.256, 10.12)],
    "32003": [("Spring Valley", "Spring Valley", -115.312, 36.079, 7.01)],
    "06071": [("Rest of San Bernardino County", "Rancho Cucamonga, Upland and Fontana", -117.557, 34.177, 13.76),
              ("Rest of San Bernardino County", "Ontario", -117.613, 34.017, 4.6),
              ("Rest of San Bernardino County", "San Bernardino, Loma Linda and Redlands", -117.242, 34.144, 14.98),
              ("Rest of San Bernardino County", "Victorville and Hesperia", -117.37, 34.457, 11.18)],
    "48157": [("Rest of Fort Bend County", "Sugar Land, Missouri City and Richmond", -95.637, 29.527, 14.98)],
    "06065": [("Rest of Riverside County", "Riverside", -117.336, 33.937, 9.11),
              ("Rest of Riverside County", "Corona and Lake Elsinore", -117.530, 33.801, 14.15),
              ("Rest of Riverside County", "Temecula, Murrieta and Menifee", -117.164, 33.579, 14.99),
              ("Rest of Riverside County", "Moreno Valley and San Jacinto", -117.086, 33.873, 14.96),
              ("Rest of Riverside County", "Palm Springs and Palm Desert", -116.381, 33.774, 14.98)],
    "41051": [("Southeast and East Portland, Gresham", "East Portland and Gresham", -122.480, 45.516, 6.48),
              ("Southeast and East Portland, Gresham", "Southeast Portland", -122.599, 45.480, 3.52)],
    "29189": [("Rest of St. Louis County", "Maryland Heights, Bridgeton and Florissant", -90.425, 38.737, 7.41),
              ("Rest of St. Louis County", "Ballwin, Manchester and Fenton", -90.574, 38.515, 10.57),
              ("Rest of St. Louis County", "Webster Groves, Affton and Mehlville", -90.378, 38.545, 6.68),
              ("City of St. Louis", "City of St. Louis", -90.222, 38.608, 8.25)],
}

STATE = {"AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
         "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia",
         "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
         "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts",
         "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana",
         "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico",
         "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
         "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
         "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
         "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming"}

FIELDS = ["iso3", "place_type", "place_name", "lon", "lat", "radius_km", "from_group", "to_mix", "share_of_from",
          "source", "url", "year", "confidence", "note"]


# Malaysia: Chinese dialect groups by state, 2000 (Department of Statistics, unpublished, as tabulated
# in Voon 2024, Table 2; % of each state's Chinese). Columns: Hakka, Hokkien, Cantonese, Teochew,
# Hainanese, Foochow, Kwongsai. National totals (10,000s) match Ember, Ember & Skoggard (2004): Hokkien
# 2,020,914, Hakka 1,092,835, Cantonese 1,068,008. The remainder (Henghua, Hockchia, others) stays
# Han, unspecified. Labuan and Putrajaya are not in the table and take the national shares.
MYS_COLS = ("eas.han.hakka", "eas.han.hokkien", "eas.han.cantonese", "eas.han.teochew", "eas.han.hainanese",
            "eas.han.foochow", "eas.han.kwongsai")
MYS_2000 = {"Selangor": (17.6, 43.5, 24.9, 5.0, 2.3, 0.8, 0.4), "Johor": (16.9, 50.3, 11.8, 11.0, 3.4, 1.4, 1.0),
            "Penang": (7.2, 54.2, 11.7, 22.3, 2.0, 0.6, 0.1), "Kuala Lumpur": (18.5, 34.7, 33.7, 4.1, 2.8, 0.9, 0.4),
            "Perak": (21.6, 24.9, 32.6, 9.7, 1.6, 4.6, 1.9), "Kedah": (10.6, 45.1, 11.0, 27.4, 1.6, 0.6, 0.3),
            "Malacca": (19.0, 47.7, 10.0, 6.5, 6.5, 0.5, 0.3), "Sarawak": (31.5, 13.5, 5.7, 7.4, 1.5, 34.8, 0.1),
            "Negeri Sembilan": (30.1, 30.8, 26.7, 2.1, 3.8, 2.6, 1.1), "Pahang": (18.1, 28.5, 29.9, 5.2, 3.6, 1.5, 9.5),
            "Sabah": (58.0, 13.3, 12.3, 4.5, 2.6, 2.0, 0.2), "Kelantan": (8.0, 67.0, 12.5, 2.2, 3.5, 0.3, 0.5),
            "Terengganu": (9.1, 47.6, 17.0, 4.2, 13.0, 0.6, 0.6), "Perlis": (21.0, 48.0, 9.5, 14.7, 2.3, 0.3, 1.7)}
MYS_TOTAL = (109.3, 202.1, 106.8, 49.7, 14.1, 25.2, 5.2)        # 10,000s, all states
MYS_ALL = 536.6                                                  # Ember et al. total, 5,365,875
MYS_CITE = ("Department of Statistics Malaysia, Population of Chinese dialect groups 2000 (unpublished), as tabulated "
            "in Voon, P.K. (2024) 'The Hakkas of Malaysia to 1970', Malaysian Journal of Chinese Studies 13(1): 37-59, "
            "Table 2 (seven dialect groups by state, % of the state's Chinese); national totals as in Ember, Ember & "
            "Skoggard (2004) Encyclopedia of Diasporas p. 698. Other groups (Henghua, Hockchia, others) stay unspecified")
MYS_URL = "https://doi.org/10.6993/MJCS.202406_13(1).0003"


def malaysia_rows() -> list[dict]:
    out = []
    for st, pct in MYS_2000.items():
        out.append(dict(iso3="MYS", place_type="admin1", place_name=st, from_group="eas.han.unspecified",
                        to_mix="|".join(f"{g}:{v}" for g, v in zip(MYS_COLS, pct) if v > 0),
                        share_of_from=f"{sum(pct) / 100:.3f}", source=MYS_CITE, url=MYS_URL, year="2000",
                        confidence="medium", note=f"{TAG}: {st}"))
    out.append(dict(iso3="MYS", place_type="*", place_name="*", from_group="eas.han.unspecified",
                    to_mix="|".join(f"{g}:{v}" for g, v in zip(MYS_COLS, MYS_TOTAL)),
                    share_of_from=f"{sum(MYS_TOTAL) / MYS_ALL:.3f}", source=MYS_CITE, url=MYS_URL, year="2000",
                    confidence="medium", note=f"{TAG}: Labuan and Putrajaya (national shares)"))
    return out


# Indonesia. Dialects: no census or survey gives shares, only which group dominates where (Wikipedia 'Chinese
# Indonesians', 'Pontianak Teochew', 'Singkawang Hakka', 'Chinese in the Bangka Belitung Islands', 'Medan
# Hokkien'). Rule: a group called the majority or dominant in an area gets 0.55, the least a majority claim
# supports; the rest stays Han, unspecified. Not split: Jakarta, West Java and Banten (mixed; most speak
# no Chinese variety), Riau Islands (sources disagree: Teochew vs Hokkien), eastern Indonesia (mixed).
IDN_DIALECT = [  # place_type, place_name, group, claim
    ("admin2", "Kota Singkawang|Bengkayang|Sambas|Mempawah", "eas.han.hakka",
     "northern West Kalimantan (Singkawang, Pemangkat, Mempawah): Hakka majority"),
    ("admin2", "Kota Pontianak|Kubu Raya|Ketapang|Kayong Utara", "eas.han.teochew",
     "central and southern West Kalimantan (Pontianak, Ketapang, Kendawangan): Teochew majority"),
    ("admin1", "Bangka-Belitung Islands", "eas.han.hakka", "Bangka-Belitung: Hakka majority (tin-mining migration)"),
    ("admin1", "Aceh", "eas.han.hakka", "Aceh: Hakka majority"),
    ("admin1", "North Sumatra|Riau|Jambi|West Sumatra", "eas.han.hokkien",
     "north-east and west Sumatra: predominantly Hokkien (Medan Hokkien, Riau Hokkien; Padang)"),
    ("admin1", "Central Java|East Java", "eas.han.hokkien", "Central and East Java: Hokkien the dominant group"),
]
IDN_DIALECT_URL = "https://en.wikipedia.org/wiki/Chinese_Indonesians"


def indonesia_convert_rows() -> list[dict]:
    return [dict(iso3="IDN", place_type=pt, place_name=pn, from_group="eas.han.unspecified", to_mix=f"{g}:1",
                 share_of_from="0.55",
                 source="Dominant dialect group by area (Wikipedia 'Chinese Indonesians', 'Pontianak Teochew', "
                        "'Singkawang Hakka', 'Chinese in the Bangka Belitung Islands', 'Medan Hokkien'); no census "
                        "or survey gives shares, so a majority claim is given 0.55, the least it supports",
                 url=IDN_DIALECT_URL, year="2024", confidence="low", note=f"{TAG}: {claim}")
            for pt, pn, g, claim in IDN_DIALECT]


def logit(p): return math.log(p / (1 - p))
def expit(x): return 1 / (1 + math.exp(-x))


def gadm_names(d: Path) -> tuple[dict, dict]:
    bgd, other = {}, {}
    for c in ("BGD", "USA", "CAN", "GBR"):
        with zipfile.ZipFile(d / f"gadm41_{c}_2.json.zip") as z:
            fs = json.loads(z.read(z.namelist()[0]))["features"]
        for f in fs:
            p = f["properties"]
            (bgd if c == "BGD" else other)[p["GID_2"]] = (p["NAME_1"], p["NAME_2"])
    return bgd, other


def sci_shares(path: Path, bgd: dict) -> tuple[dict, dict]:
    by_div = defaultdict(list)
    for dv, ds in bgd.values():
        by_div[dv].append(ds)
    pop = {}
    for g, (dv, ds) in bgd.items():
        if ds in DIST_POP:
            pop[g] = DIST_POP[ds]
        else:
            rest = DIV_POP[dv] - sum(DIST_POP[x] for x in by_div[dv] if x in DIST_POP)
            pop[g] = rest / sum(1 for x in by_div[dv] if x not in DIST_POP)

    def bucket(g):
        dv, ds = bgd[g]
        return "syl" if dv == "Sylhet" else "ctg" if ds in ("Chittagong", "Cox's Bazar") else "rest"
    base = Counter()
    for g, p in pop.items():
        base[bucket(g)] += p
    t = sum(base.values())
    base = {k: v / t for k, v in base.items()}
    acc = defaultdict(Counter)
    with path.open() as f:
        for r in csv.DictReader(f, fieldnames=["uc", "fc", "ur", "fr", "sci"]):
            if r["ur"] in bgd:
                acc[r["fr"]][bucket(r["ur"])] += float(r["sci"]) * pop[r["ur"]]
    return {k: {b: c[b] / sum(c.values()) for b in ("syl", "ctg", "rest")} for k, c in acc.items()}, base


def calibrator(base: float, raw_hub: float):
    """Logit-linear map with base -> base and raw_hub -> UK_TRUE."""
    k = (logit(UK_TRUE) - logit(base)) / (logit(raw_hub) - logit(base))
    return lambda p: expit(logit(base) + k * (logit(min(max(p, 1e-4), 1 - 1e-4)) - logit(base))), k


def county_place(name: str) -> str:
    county, st = name.rsplit(", ", 1)
    county = county.replace("Prince George s", "Prince George's")
    for suf in (" County", " Parish", " Municipality", " city"):
        if county.endswith(suf):
            county = county[: -len(suf)]
    return f"{STATE[st]}/{county}"


def check_names(rows, usa_adm2: Path | None):
    if usa_adm2 is None:
        return
    fs = json.loads(usa_adm2.read_text())["features"]
    names = {f["properties"]["shapeName"] for f in fs}
    bad = [r["place_name"] for r in rows if r["iso3"] == "USA" and r["place_type"] == "admin2"
           and r["place_name"].split("/", 1)[1] not in names]
    if bad:
        raise SystemExit(f"county names not in geoBoundaries USA ADM2: {bad}")


def area_rows(fips: str, county: str, areas: dict) -> list[dict]:
    """The county row at the lowest area's share, then a circle row for each other area."""
    cant = {a: float(r["share"]) for a, r in areas.items()}
    fz = {a: foochow_share(SURNAME_AREAS[a], c) if a in SURNAME_AREAS else 0.0 for a, c in cant.items()}
    if county in FUZHOU:   # published borough total: the area with no surname fit gets what the others leave
        n = {a: int(r["speakers"]) for a, r in areas.items()}
        rest, = (a for a in areas if a not in SURNAME_AREAS)
        fz[rest] = round((FUZHOU[county] * sum(n.values()) - sum(fz[a] * n[a] for a in n if a != rest)) / n[rest], 3)
    a0 = AREA_BASE.get(fips)
    base = cant[a0] if a0 else min(cant.values())
    fbase = fz[a0] if a0 else min(fz.values())
    has_fz = any(fz.values())
    circles = AREA_CIRCLES[fips]
    everywhere = [c for cs in AREA_CIRCLES.values() for c in cs]   # neighbouring counties' circles count too
    for i, (_, n1, x1, y1, r1) in enumerate(everywhere):
        for _, n2, x2, y2, r2 in everywhere[:i]:
            if math.hypot((x1 - x2) * 111.32 * math.cos(math.radians(y1)), (y1 - y2) * 110.57) <= r1 + r2:
                raise SystemExit(f"circles overlap: {n1} / {n2}")
    say = lambda a: (f"{int(areas[a]['speakers']):,} Chinese speakers, Cantonese {float(areas[a]['share']):.2f} "
                     f"(+/- {float(areas[a]['moe']):.2f}) of " + ("named" if areas[a]["share"] == areas[a]["survey"] else
                     f"all speakers, corrected for 'Chinese' answers ({float(areas[a]['survey']):.2f} of named)"))
    mix = lambda c, f: dict(to_mix="|".join(f"{g}:{w:.3f}" for g, w in (("eas.han.cantonese", c), ("eas.han.foochow", f))
                                            if round(w, 3) > 0), share_of_from=f"{c + f:.3f}")
    common = dict(iso3="USA", from_group="eas.han.unspecified", url=PUMS_URL, year="2024",
                  source=PUMS_CITE + ("; " + SURNAME_CITE if has_fz else "") + ("; " + FUZHOU_CITE if county in FUZHOU else ""))
    origin = f"base share, from {a0}: {say(a0)}" if a0 else "lowest Cantonese and lowest Foochow share of any area"
    rows = [dict(common, place_type="admin2", place_name=county_place(county), **mix(base, fbase),
                 confidence="low" if has_fz else "medium",
                 note=f"{TAG}: {county}: {origin}. Circle rows raise the rest of the county")]
    for a, name, lon, lat, km in circles:
        s, left = cant[a], 1 - base - fbase
        raised = f"{base:.2f} to {s:.2f}" + (f", Foochow {fbase:.2f} to {fz[a]:.2f}" if has_fz else "")
        rows.append(dict(common, place_type="point", place_name=f"{county_place(county)}: {name}", lon=lon, lat=lat,
                         radius_km=km, **mix((s - base) / left, max(0, fz[a] - fbase) / left),
                         confidence="low" if has_fz or float(areas[a]["moe"]) >= 0.10 else "medium",
                         note=f"{TAG}: {a}: {say(a)}. Raises the county row's {raised}"))
    return rows


def chinese_american_rows() -> list[dict]:
    with PUMS.open(encoding="utf-8", newline="") as f:
        shares = list(csv.DictReader(f))
    areas = defaultdict(dict)
    with PUMS_AREAS.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            areas[r["fips"]][r["area"]] = r
    rows = []
    for d in shares:
        if d["fips"] in areas:
            rows += area_rows(d["fips"], d["county"], areas[d["fips"]])
            continue
        n, cs, moe = d["county"], float(d["share"]), float(d["moe"])
        speakers = f"{int(d['speakers']):,} Chinese speakers, Cantonese {cs:.2f} (+/- {moe:.2f}) of named"
        if n == "*":
            fz = foochow_share(SURNAME_REST, cs)
            rows.append(dict(iso3="USA", place_type="*", place_name="*", from_group="eas.han.unspecified",
                             to_mix=f"eas.han.cantonese:{cs:.3f}|eas.han.foochow:{fz:.3f}", share_of_from=f"{cs + fz:.3f}",
                             source=PUMS_CITE + f"; all counties not listed (US minus {len(shares) - 1} counties); " + SURNAME_CITE,
                             url=PUMS_URL, year="2024", confidence="low", note=f"{TAG}: rest of the US: {speakers}"))
            continue
        fz = foochow_share(SURNAME_COUNTIES[n], cs) if n in SURNAME_COUNTIES else FUZHOU.get(n, 0.0)
        fz_cite = WORKPLACE_CITE if n in WORKPLACE else SURNAME_CITE if n in SURNAME_COUNTIES else FUZHOU_CITE
        # the surname share is taken out of the non-Cantonese part, so Cantonese keeps its survey share
        c_final = cs if n in SURNAME_COUNTIES else cs * (1 - fz)
        mix = "|".join(f"{g}:{w:.3f}" for g, w in (("eas.han.cantonese", c_final), ("eas.han.foochow", fz)) if w > 0)
        rows.append(dict(iso3="USA", place_type="admin2", place_name=county_place(n), from_group="eas.han.unspecified",
                         to_mix=mix, share_of_from=f"{c_final + fz:.3f}",
                         source=PUMS_CITE + ("; " + fz_cite if fz else ""), url=PUMS_URL, year="2024",
                         confidence="low" if fz or moe >= 0.10 else "medium", note=f"{TAG}: {n}: {speakers}"))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sci-bd", type=Path, required=True)
    ap.add_argument("--gadm", type=Path, required=True)
    ap.add_argument("--usa-adm2", type=Path)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()

    bgd, names = gadm_names(a.gadm)
    sh, base = sci_shares(a.sci_bd, bgd)
    raw_hub = sum(sh[g]["syl"] for g in UK_HUBS) / len(UK_HUBS)
    cal_syl, k = calibrator(base["syl"], raw_hub)
    cal_ctg, _ = calibrator(base["ctg"], base["ctg"] + (raw_hub - base["syl"]))   # same slope
    print(f"baseline Sylhet {base['syl']:.3f}, Chittagong {base['ctg']:.3f}; UK hubs raw {raw_hub:.3f}; slope {k:.2f}")

    rows = []
    # 1. Homelands in Bangladesh and Assam.
    rows += [
        dict(iso3="BGD", place_type="admin1", place_name="Sylhet", from_group="sas.bengali", to_mix="sas.sylheti:1",
             share_of_from="0.90",
             source="Sylheti is the language of Sylhet division (about 11 million speakers, mainly in Sylhet division, "
                    "Assam's Barak Valley and northern Tripura: Ethnologue, as cited in Wikipedia 'Sylheti language'); "
                    "BBS PHC 2022: Sylhet division 11.03 million. 10% kept as Bengali for migrants from other divisions",
             url="https://en.wikipedia.org/wiki/Sylheti_language", year="2022", confidence="medium",
             note=f"{TAG}: the map showed 700 Sylheti in Bangladesh"),
        dict(iso3="BGD", place_type="admin2", place_name="Chittagong", from_group="sas.bengali",
             to_mix="sas.chittagonian:1", share_of_from="0.85",
             source="Chittagonian is spoken in Chattogram and Cox's Bazar districts (about 13 million speakers: "
                    "Ethnologue, as cited in Wikipedia 'Chittagonian language'); BBS PHC 2022: Chattogram district 9.17 "
                    "million; 15% kept as Bengali for the city's migrants from other districts",
             url="https://en.wikipedia.org/wiki/Chittagonian_language", year="2022", confidence="medium",
             note=f"{TAG}: the map showed 200 Chittagonians in Bangladesh"),
        dict(iso3="BGD", place_type="admin2", place_name="Cox's Bazar", from_group="sas.bengali",
             to_mix="sas.chittagonian:1", share_of_from="0.90",
             source="Chittagonian is spoken in Chattogram and Cox's Bazar districts (Wikipedia 'Chittagonian language'); "
                    "BBS PHC 2022: Cox's Bazar 2.82 million (Rohingya are a separate group and are not converted)",
             url="https://en.wikipedia.org/wiki/Chittagonian_language", year="2022", confidence="medium",
             note=TAG),
        dict(iso3="IND", place_type="admin2", place_name="Cachar|Karimganj|Hailakandi", from_group="sas.bengali",
             to_mix="sas.sylheti:1", share_of_from="0.90",
             source="Barak Valley (Cachar, Karimganj, Hailakandi; 3.62 million in Census 2011): Bengali is the majority "
                    "language and its local form is Sylheti (Wikipedia 'Barak Valley', 'Cachar district', 'Sylhetis')",
             url="https://en.wikipedia.org/wiki/Barak_Valley", year="2011", confidence="medium",
             note=f"{TAG}: India showed no Sylheti at all; northern Tripura left for later (mixed with Bengali refugees "
                  "from other districts)"),
    ]
    # 2. Bangladeshi diaspora hubs.
    print("\nhub                                          raw syl  raw ctg  ->   syl    ctg")
    for gid, (pt, pn, lon, lat, rad, label) in HUBS.items():
        iso = gid[:3]
        s, c = cal_syl(sh[gid]["syl"]), cal_ctg(sh[gid]["ctg"])
        bg = BACKGROUND[iso]
        ds, dc = max(0.0, s - bg["sas.sylheti"]), max(0.0, c - bg["sas.chittagonian"])
        print(f"{label:45s}{sh[gid]['syl']:8.3f} {sh[gid]['ctg']:8.3f}  -> {s:6.2f} {c:6.2f}")
        if ds + dc < 0.02:
            continue
        mix = "|".join(f"{g}:{w:.3f}" for g, w in (("sas.sylheti", ds), ("sas.chittagonian", dc)) if w > 0)
        rows.append(dict(iso3=iso, place_type=pt, place_name=pn, lon=lon, lat=lat, radius_km=rad,
                         from_group="sas.bengali", to_mix=mix,
                         share_of_from=f"{min(0.99, (ds + dc) / bg['sas.bengali']):.3f}",
                         source=SCI_CITE, url=SCI_URL, year="2026", confidence="low",
                         note=f"{TAG}: {label}; Bangladeshi-origin target Sylheti {s:.2f}, Chittagonian {c:.2f} "
                              f"(background {bg['sas.sylheti']:.2f}/{bg['sas.chittagonian']:.2f})"))
    print("\nbackground check (non-hub counties):")
    for gid in ("USA.5.19_1", "USA.14.16_1", "USA.44.101_1", "USA.44.57_1", "USA.47.40_1", "USA.31.9_1",
                "USA.31.12_1", "CAN.9.38_1", "CAN.9.53_1"):
        if gid in sh:
            print(f"  {', '.join(names[gid][::-1]):34s} syl {cal_syl(sh[gid]['syl']):.2f}  ctg {cal_ctg(sh[gid]['ctg']):.2f}")

    # 3. Chinese Americans by county.
    rows += chinese_american_rows()

    # 4. National Han splits elsewhere.
    rows += [
        dict(iso3="CAN", place_type="*", place_name="*", from_group="eas.han.unspecified", to_mix="eas.han.cantonese:1",
             share_of_from="0.46",
             source="Statistics Canada 2021 Census: Toronto CMA mother tongue Mandarin 4.5%, Cantonese 4.3%; Vancouver "
                    "CMA home language Mandarin 21%, Yue (Cantonese) 18% of non-official home languages (City of "
                    "Toronto 2021 Census Backgrounder: Language; StatCan Daily 17 Aug 2022)",
             url="https://www.toronto.ca/wp-content/uploads/2022/08/868f-2021-Census-Backgrounder-Language-FINAL.pdf",
             year="2021", confidence="medium", note=f"{TAG}: Cantonese / (Cantonese + Mandarin), both metros about 0.46-0.49"),
        dict(iso3="AUS", place_type="*", place_name="*", from_group="eas.han.unspecified", to_mix="eas.han.cantonese:1",
             share_of_from="0.30",
             source="ABS Census 2021, language used at home: Mandarin 685,274, Cantonese 295,281 (980,555 together; "
                    "ABS Cultural diversity: Census 2021; Wikipedia 'Chinese language in Australia')",
             url="https://www.abs.gov.au/statistics/people/people-and-communities/cultural-diversity-census/2021",
             year="2021", confidence="medium", note=f"{TAG}: Cantonese / (Cantonese + Mandarin)"),
        dict(iso3="NZL", place_type="*", place_name="*", from_group="eas.han.unspecified", to_mix="eas.han.cantonese:1",
             share_of_from="0.36",
             source="Stats NZ 2018 Census, languages spoken: Northern Chinese 95,253, Yue 52,767 (Office of Ethnic "
                    "Communities language data; fyi.org.nz release of Stats NZ table)",
             url="https://www.ethniccommunities.govt.nz/resources/our-languages-o-tatou-reo/languages-in-nz/",
             year="2018", confidence="medium", note=f"{TAG}: Yue / (Yue + Northern Chinese)"),
        dict(iso3="THA", place_type="*", place_name="*", from_group="eas.han.unspecified",
             to_mix="eas.han.teochew:56|eas.han.hakka:16|eas.han.hainanese:12|eas.han.hokkien:7|eas.han.cantonese:7",
             share_of_from="0.98",
             source="Commonly cited speech-group split of Thai Chinese: Teochew 56%, Hakka 16%, Hainanese 12%, Hokkien "
                    "7%, Cantonese 7%, other 2% (Wikipedia 'Demographics of Thailand'; primary source not traced). "
                    "Ranking confirmed by Minority Rights Group, World Directory: Thailand - Chinese (2018)",
             url="https://www.refworld.org/reference/countryrep/mrgi/2018/en/64945", year="2018", confidence="low",
             note=f"{TAG}: shares unverified against a primary source; ranking is well attested"),
    ]
    rows += malaysia_rows() + indonesia_convert_rows()
    check_names(rows, a.usa_adm2)
    for r in rows:
        for f in FIELDS:
            r.setdefault(f, "")
    if not a.write:
        print(f"\n{len(rows)} rows (dry run)")
        return
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    # diaspora background rows, replaced in place
    with DIASPORA.open(encoding="utf-8", newline="") as f:      # keep the file's CRLF line ends
        lines = f.read().splitlines(keepends=True)
    eol = "\r\n" if lines and lines[0].endswith("\r\n") else "\n"
    keep = [ln for ln in lines if not any(ln.startswith(f"{d},BGD,") for d in BACKGROUND)]
    cite = ("Background share of Bangladeshi-origin people outside the hub counties: median calibrated Social "
            "Connectedness Index share over large non-hub counties (" + SCI_CITE + "); hubs are raised by "
            "taxonomy/overlays/convert_regional_subgroups.csv")
    buf = io.StringIO()
    wr = csv.writer(buf, lineterminator=eol)
    for d, mix in BACKGROUND.items():
        for g, s in mix.items():
            wr.writerow([d, "BGD", g, f"{s:.4f}", cite, f"{TAG}: low confidence"])
    if keep and not keep[-1].endswith("\n"):
        keep[-1] += eol
    with DIASPORA.open("w", encoding="utf-8", newline="") as f:
        f.write("".join(keep) + buf.getvalue())
    print(f"\nwrote {OUT.relative_to(ROOT)} ({len(rows)} rows) and {len(BACKGROUND) * 3} diaspora rows")


if __name__ == "__main__":
    main()
