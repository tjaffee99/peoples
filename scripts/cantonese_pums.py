"""Cantonese share of Chinese speakers by US county, 2020-2024 (D-051).

Downloads the ACS 2020-2024 5-year PUMS person files (Census Bureau, public domain, about 3 GB in
all, one state at a time, deleted after reading) and rewrites scripts/cantonese_pums_2020_2024.csv,
which make_regional_subgroups.py reads.

  share     Cantonese / (Cantonese + Mandarin), home language codes LANP 2050 and 2000. Speakers who
            answer only "Chinese" (1970) name no variety and are left out. So is Min Nan (2030),
            because most of it is Taiwanese and Taiwanese are their own leaf.
  moe       90% margin of error from the 80 replicate weights.
  speakers  Chinese, Mandarin and Cantonese speakers. people: sample records behind the share.

PUMS places people by PUMA (2020). A PUMA counts for the county that holds most of its tracts.
PUMAs cross county lines around Fairfield and New Haven CT and Fairfax VA.

The county list is the CSV's own first column: the 62 counties with 5,000+ Chinese speakers in the
2009-2013 ACS language table. Row "*" is everyone else. AREAS splits a county by PUMA where the parts
differ, into scripts/cantonese_pums_areas_2020_2024.csv (its "survey" column is the share before UNNAMED_FIX). Needs numpy, pandas and curl.
"""
from __future__ import annotations

import csv
import subprocess
import tempfile
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).with_name("cantonese_pums_2020_2024.csv")
AREAS_OUT = Path(__file__).with_name("cantonese_pums_areas_2020_2024.csv")
AREAS = {   # county FIPS -> area -> 2020 PUMAs (None: every other PUMA in the county)
    "06001": {"Oakland to Hayward": (111, 112, 113, 114, 115, 116, 122, 123),   # with Alameda, San Leandro
              "Fremont, Newark, Union City": (117, 118, 121),
              "Pleasanton, Dublin, Livermore": (119, 120),
              "Berkeley, Albany": (101,)},
    "06037": {"Chinatown, Downtown, Northeast LA": (3734, 3735, 3744),
              # with Alhambra, Rosemead, El Monte, Montebello, Baldwin Park, La Puente
              "Monterey Park to West Covina": (3710, 3715, 3716, 3736, 3737, 3738, 3740),
              "Arcadia, San Gabriel, Pasadena": (3709, 3717, 3718),   # with Temple City
              "Rest of Los Angeles County": None},
    "06081": {"Daly City to San Bruno": (8101, 8102),   # with Pacifica, South San Francisco
              "Millbrae, Burlingame, north San Mateo": (8103,),
              "Rest of San Mateo County": None},
    "06085": {"Milpitas, East San Jose, Evergreen": (8505, 8506, 8518, 8520, 8521),   # with Gilroy, Morgan Hill
              "Sunnyvale, Santa Clara, central San Jose": (8510, 8516, 8517, 8519),
              "Rest of Santa Clara County": None},
    "06059": {"Little Saigon": (5912, 5913, 5916),   # Westminster, Garden Grove, Stanton, west Santa Ana
              "Rest of Orange County": None},
    "36081": {"Flushing, Murray Hill, Whitestone": (4407,),
              "Elmhurst, Corona, Jackson Heights": (4403, 4404),
              "Bayside, Fresh Meadows": (4408, 4411),
              "Forest Hills, Woodside, Astoria": (4401, 4402, 4406),
              "Ridgewood, Maspeth, Middle Village": (4405,),
              "Richmond Hill, Ozone Park, southeast Queens": (4409, 4410, 4412, 4413, 4414)},
    "36047": {"Sunset Park, Borough Park": (4307, 4312),
              "Bay Ridge, Dyker Heights": (4310,),
              "Bensonhurst, Bath Beach": (4311,),
              "Sheepshead Bay, Coney Island, Flatbush, Canarsie": (4313, 4314, 4315, 4317, 4318),
              "Downtown and north Brooklyn": (4301, 4302, 4303, 4304, 4305, 4306, 4308, 4309, 4316)},
    "36061": {"Chinatown, Lower East Side": (4103,),   # community district 3, with the East Village
              "Rest of Manhattan": None},
    "25021": {"Quincy": (903,),
              "Braintree, Randolph, Norwood": (904, 905),   # with Weymouth, Canton, Sharon, Stoughton
              "Rest of Norfolk County": None},
    "25017": {"Malden, Medford": (609,),
              "Rest of Middlesex County": None},
    "53033": {"Southeast and West Seattle": (23312, 23313),
              "Renton, Tukwila, Burien": (23310, 23311),
              "Kent, Auburn, Federal Way": (23306, 23307, 23308, 23309),
              "Rest of King County": None},   # Bellevue, Redmond, Sammamish, Shoreline and the rest of Seattle
    "15003": {"Waikiki, Makiki, Manoa": (304,),
              "Rest of Oahu": None},
    "32003": {"Spring Valley": (410, 411),
              "Rest of Clark County": None},
    "06071": {"Chino, Chino Hills": (7119,),
              "Rest of San Bernardino County": None},
    "48157": {"Katy side, Cinco Ranch, Fulshear": (4904, 4906),
              "Rest of Fort Bend County": None},
    "06065": {"Eastvale, Jurupa Valley": (6514,),
              "Rest of Riverside County": None},
    "41051": {"Southeast and East Portland, Gresham": (5102, 5103, 5116),
              "Rest of Multnomah County": None},
    "29189": {"West and inner central St. Louis County": (1904, 1905),
              "City of St. Louis": (2001, 2002,),   # its own county, but the map gives both the row "Missouri/St. Louis"
              "Rest of St. Louis County": None},
}
# Fujianese speakers often answer only "Chinese". In Sunset Park 85% of speakers do, so the few who name a
# variety overstate Cantonese. In Bensonhurst and Sheepshead Bay, where few owners have Fujianese names,
# 40% name one. In UNNAMED_FIX counties the Cantonese share of all speakers is taken as Cantonese answers /
# (that rate x speakers), never above the share of those who name a variety.
UNNAMED_FIX = ("36081", "36047", "36061")
NAMING_REFERENCE = (36, (4311, 4315))
PUMS = "https://www2.census.gov/programs-surveys/acs/data/pums/2024/5-Year/csv_p{}.zip"
TRACTS = "https://www2.census.gov/geo/docs/maps-data/data/rel2020/2020_Census_Tract_to_2020_PUMA.txt"
STATES = ("al ak az ar ca co ct de dc fl ga hi id il in ia ks ky la me md ma mi mn ms mo mt ne nv nh nj nm ny "
          "nc nd oh ok or pa ri sc sd tn tx ut vt va wa wv wi wy").split()
CHINESE, MANDARIN, CANTONESE = 1970, 2000, 2050
REPS = [f"PWGTP{i}" for i in range(1, 81)]


def fetch(url: str, to: Path) -> Path:
    subprocess.run(["curl", "-sSf", "--retry", "2", "-m", "600", "-o", str(to), url], check=True)
    return to


def state_speakers(st: str) -> pd.DataFrame:
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(fetch(PUMS.format(st), Path(tmp) / "p.zip")) as z:
            name = next(n for n in z.namelist() if n.endswith(".csv"))
            parts = pd.read_csv(z.open(name), usecols=["STATE", "PUMA", "LANP", "PWGTP"] + REPS, chunksize=200_000)
            return pd.concat([c[c.LANP.isin([CHINESE, MANDARIN, CANTONESE])] for c in parts])


def puma_county() -> dict[int, str]:
    n = defaultdict(Counter)
    with tempfile.TemporaryDirectory() as tmp:
        with fetch(TRACTS, Path(tmp) / "t.txt").open(encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                n[int(r["STATEFP"] + r["PUMA5CE"])][r["STATEFP"] + r["COUNTYFP"]] += 1
    return {p: c.most_common(1)[0][0] for p, c in n.items()}


def estimate(d: pd.DataFrame) -> dict:
    named, cant = d[d.LANP != CHINESE], d[d.LANP == CANTONESE]
    share = cant.PWGTP.sum() / named.PWGTP.sum()
    reps = cant[REPS].sum().to_numpy() / named[REPS].sum().to_numpy()
    moe = 1.645 * np.sqrt(4 / 80 * ((reps - share) ** 2).sum())
    return dict(share=f"{share:.3f}", moe=f"{moe:.3f}", speakers=int(d.PWGTP.sum()), people=len(named))


def adjusted(d: pd.DataFrame, ref: pd.DataFrame) -> dict:
    """estimate() with the share corrected for speakers who answer only "Chinese" (UNNAMED_FIX)."""
    cols = ["PWGTP"] + REPS
    rate = ref.loc[ref.LANP != CHINESE, cols].sum() / ref[cols].sum()
    cant, named = d.loc[d.LANP == CANTONESE, cols].sum(), d.loc[d.LANP != CHINESE, cols].sum()
    v = np.minimum(cant / named, cant / (rate * d[cols].sum())).to_numpy()
    moe = 1.645 * np.sqrt(4 / 80 * ((v[1:] - v[0]) ** 2).sum())
    return dict(estimate(d), share=f"{v[0]:.3f}", moe=f"{moe:.3f}")


def main():
    with OUT.open(encoding="utf-8", newline="") as f:
        listed = [(r["county"], r["fips"]) for r in csv.DictReader(f) if r["county"] != "*"]
    with ProcessPoolExecutor(4) as ex:
        d = pd.concat(ex.map(state_speakers, STATES))
    county = (d.STATE.astype(int) * 100_000 + d.PUMA.astype(int)).map(puma_county())
    if county.isna().any():
        raise SystemExit("PUMA missing from the tract file")
    rows = [dict(county=n, fips=k, **estimate(d[county == k])) for n, k in listed]
    rows.sort(key=lambda r: -r["speakers"])
    rows.append(dict(county="*", fips="", **estimate(d[~county.isin([k for _, k in listed])])))
    with OUT.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["county", "fips", "share", "moe", "speakers", "people"], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    areas = []
    for k, parts in AREAS.items():
        named = [p for ps in parts.values() if ps for p in ps]
        in_state, puma = d.STATE.astype(int) == int(k[:2]), d.PUMA.astype(int)
        for a, ps in parts.items():
            pick = in_state & puma.isin(ps) if ps else (county == k) & ~puma.isin(named)
            e = estimate(d[pick])
            if k in UNNAMED_FIX:
                ref = d[(d.STATE.astype(int) == NAMING_REFERENCE[0]) & puma.isin(NAMING_REFERENCE[1])]
                areas.append(dict(fips=k, area=a, **adjusted(d[pick], ref), survey=e["share"]))
            else:
                areas.append(dict(fips=k, area=a, **e, survey=e["share"]))
    with AREAS_OUT.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["fips", "area", "share", "moe", "speakers", "people", "survey"], lineterminator="\n")
        w.writeheader()
        w.writerows(areas)
    print("national", estimate(d), "rest", rows[-1])


if __name__ == "__main__":
    main()
