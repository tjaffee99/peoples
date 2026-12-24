"""Fujianese (Fuzhounese) share of Chinese Americans, estimated from surnames (D-051).

No census category works ("Fuchow" totals 1,315 in the ACS), but surnames differ: Zheng and Lin are
common in Fuzhou and rare in most of China, Zhang and Wang the reverse. Counts of eight pinyin
surnames are fitted as a mix of four origin profiles (Fuzhou, other mainland, Guangdong, Taiwan) by
non-negative least squares. Each fit is repeated with the profiles perturbed (log-normal, sd 0.2).

Counts
  US            Census Bureau, 2020 Census last names (Names2020_LastNames_RaceHispanic.xlsx): people.
  Counties      Property records whose owner has the surname (listed first, except in Cook County,
                where it comes last), read December 2026: NYC DOF
                assessment roll 2026 (8y4t-faws), Philadelphia OPA, NYS Tax Parcels Public, Florida
                Statewide Cadastral, Connecticut CAMA 2025, NC OneMap parcels, Boston
                Property Assessment FY2026, Cook County Assessor parcel addresses 2025 (3723-97qp).
                Homes, not people.
  Nassau NY     No public owner names, so two lists of people: health providers practising in the
                county (NPPES registry) and active real estate licensees with a business address there
                (NY Department of State, data.ny.gov yg7h-zjbf), read December 2026. They go by
                workplace. NPPES gives lower Fujianese shares than owner names do in Queens and
                Philadelphia.
Profiles (% of each origin's people) are approximate and partly ASSUMED. Reported for Fuzhou: Chen 13.4,
Lin 12.9, Huang 4.7 (2020 census, city). Chen is set higher because Changle, a main sending
area, is reported at 27%. The other Fuzhou values are set from rank order.

Run directly to print the estimates.
"""
from __future__ import annotations

import itertools

import numpy as np

SURNAMES = ("ZHENG", "ZHANG", "LIN", "CHEN", "WANG", "LIU", "HUANG", "LI")
PROFILES = np.array([
    [5.5, 3.8, 13.5, 15.0, 4.0, 3.0, 4.7, 3.4],   # Fuzhou
    [0.8, 7.2, 0.7, 4.0, 7.6, 5.6, 1.6, 7.8],     # other mainland
    [1.6, 5.0, 4.0, 9.5, 1.6, 4.0, 7.5, 7.0],     # Guangdong, pinyin spellings
    [0.1, 0.3, 8.3, 11.1, 4.1, 3.2, 6.0, 0.6],    # Taiwan, spellings shared with pinyin
]) / 100
US_2020 = (43117, 122053, 116776, 233798, 169987, 127257, 98330, 165790)
CT = (184, 442, 430, 837, 634, 405, 273, 545)
NC = (479, 1301, 982, 1744, 1698, 1116, 656, 1417)
COUNTIES = {
    "Queens County, NY": (1915, 1756, 3982, 5661, 2417, 1822, 1740, 2597),
    "Kings County, NY": (756, 740, 1662, 3145, 683, 919, 1158, 1781),
    "Richmond County, NY": (441, 360, 922, 1687, 312, 411, 552, 813),
    "Suffolk County, NY": (59, 103, 159, 291, 144, 123, 99, 208),
    "Westchester County, NY": (63, 200, 120, 281, 281, 178, 101, 187),
    "Philadelphia County, PA": (1485, 1078, 2346, 3519, 996, 1249, 1104, 1697),
    "Broward County, FL": (69, 159, 194, 495, 240, 207, 190, 323),
    "Wake County, NC": (166, 602, 316, 665, 754, 498, 271, 569),
    "Suffolk County, MA": (62, 416, 213, 531, 504, 305, 250, 421),      # City of Boston only
    "Maricopa County, AZ": (61, 277, 332, 543, 495, 403, 268, 388),    # Assessor parcels, mail goes to the property
    "Snohomish County, WA": (48, 254, 140, 295, 375, 249, 142, 284),    # same, county parcel layer
    "Franklin County, OH": (18, 62, 63, 98, 96, 62, 43, 78),            # same, auditor's parcels
    "Montgomery County, PA": (77, 162, 152, 251, 223, 138, 103, 230),   # same, county parcel layer
    "Hennepin County, MN": (42, 88, 57, 131, 167, 115, 54, 136),        # same, county parcel layer
    "Cuyahoga County, OH": (23, 77, 62, 121, 121, 75, 65, 109),         # same, county parcel layer
    "Miami-Dade County, FL": (40, 95, 62, 191, 138, 122, 66, 170),      # same, property appraiser's layer
    "Cook County, IL": (293, 992, 704, 1760, 1262, 1040, 811, 1390),
    "Fairfield County, CT": CT,      # statewide counts: the CT layer has towns, not counties
    "New Haven County, CT": CT,
    "Nassau County, NY": (28, 64, 76, 138, 90, 63, 49, 77),             # people, not homes
}
AREAS = {   # New York City by community district: same DOF roll, blocks placed with PLUTO (64uk-42ks)
    "Flushing, Murray Hill, Whitestone": (798, 666, 1623, 2057, 920, 625, 651, 885),
    "Elmhurst, Corona, Jackson Heights": (345, 257, 674, 921, 304, 283, 217, 399),
    "Bayside, Fresh Meadows": (381, 408, 839, 1265, 569, 406, 432, 602),
    "Forest Hills, Woodside, Astoria": (140, 256, 304, 635, 373, 275, 219, 343),
    "Ridgewood, Maspeth, Middle Village": (102, 76, 281, 384, 115, 89, 71, 161),
    "Richmond Hill, Ozone Park, southeast Queens": (149, 93, 261, 399, 136, 144, 150, 207),
    "Sunset Park, Borough Park": (248, 130, 405, 695, 140, 175, 166, 215),
    "Bay Ridge, Dyker Heights": (155, 107, 314, 532, 107, 120, 147, 231),
    "Bensonhurst, Bath Beach": (191, 210, 477, 977, 135, 260, 410, 633),
    "Sheepshead Bay, Coney Island, Flatbush, Canarsie": (119, 143, 302, 632, 93, 188, 308, 540),
    "Downtown and north Brooklyn": (43, 150, 164, 309, 208, 176, 127, 162),
    "Rest of Manhattan": (65, 434, 289, 707, 705, 452, 266, 477),   # without community district 3
    # Massachusetts: MassGIS L3_ASSESS, owner names by town
    "Quincy": (197, 232, 313, 626, 145, 179, 245, 335),
    "Braintree, Randolph, Norwood": (56, 125, 109, 294, 138, 98, 113, 171),   # with Weymouth, Canton, Sharon, Stoughton
    "Rest of Norfolk County": (33, 178, 96, 229, 256, 153, 88, 198),   # Brookline, Milton, Dedham, Needham, Westwood, Wellesley
    "Malden, Medford": (41, 136, 85, 324, 123, 100, 123, 170),
    "Rest of Middlesex County": (158, 1030, 460, 1160, 1194, 782, 512, 1000),   # 27 towns, with Cambridge, Newton, Lexington
    # Honolulu: City and County OWNALL table, owners with a Hawaii mailing address, by tax map zone (2 = Waikiki to Manoa)
    "Waikiki, Makiki, Manoa": (34, 79, 151, 220, 174, 166, 133, 178),
    "Rest of Oahu": (49, 107, 219, 331, 169, 154, 110, 254),
    # Fort Bend County TX: FBCAD public parcel data, owners whose mail goes to the property, by ZIP
    "Katy side, Cinco Ranch, Fulshear": (51, 309, 128, 290, 391, 265, 130, 324),
    "Rest of Fort Bend County": (69, 315, 223, 552, 512, 329, 217, 370),
    # St. Louis County MO: county parcel layer, owners whose mail goes to the property, parcels placed in PUMAs
    "West and inner central St. Louis County": (13, 90, 44, 98, 114, 70, 50, 85),
    "Rest of St. Louis County": (24, 63, 37, 72, 66, 49, 34, 58),
}
WORKPLACE = {"Nassau County, NY"}
REST = tuple(a + b for a, b in zip(CT, NC))       # background for counties not listed


def _nnls(a, y):
    """Exact non-negative least squares for a few columns: best feasible subset."""
    best, out = np.inf, np.zeros(a.shape[1])
    for k in range(1, a.shape[1] + 1):
        for sub in map(list, itertools.combinations(range(a.shape[1]), k)):
            x = np.linalg.lstsq(a[:, sub], y, rcond=None)[0]
            r = ((a[:, sub] @ x - y) ** 2).sum()
            if (x >= 0).all() and r < best:
                best, out = r, np.zeros(a.shape[1])
                out[sub] = x
    return out


def fit(counts, draws=400, sd=0.2, seed=0):
    """(5th, 50th, 95th percentile) of Fujianese people or homes, and of their non-Guangdong share."""
    y = np.array(counts, float)
    w = 1 / np.sqrt(np.maximum(y, 5) + (0.08 * y) ** 2)
    rng, n, g = np.random.default_rng(seed), [], []
    for _ in range(draws):
        p = PROFILES * np.exp(rng.normal(0, sd, PROFILES.shape))
        x = _nnls(p.T * w[:, None], y * w)
        n.append(x[0])
        g.append(x[0] / max(x[0] + x[1] + x[3], 1e-9))
    return np.percentile(n, [5, 50, 95]), np.percentile(g, [5, 50, 95])


def foochow_share(counts, cantonese):
    """Fujianese share of a place's Chinese: their share of non-Cantonese names x (1 - Cantonese)."""
    return round(float(fit(counts)[1][1]) * (1 - cantonese), 3)


if __name__ == "__main__":
    print("US people, 5/50/95%:", fit(US_2020)[0].round(-3))
    for k, v in {**COUNTIES, **AREAS, "Rest (CT+NC)": REST}.items():
        print(f"{k:50s} share of non-Cantonese {fit(v)[1].round(2)}")
