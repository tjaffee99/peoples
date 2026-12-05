"""Nigerian, Ghanaian, Ethiopian and Guatemalan Americans by county, from where they come from (D-054).

"Nigerian", "Ghanaian" and "Ethiopian" answers in the US took one national mix everywhere (a 50/50
Yoruba/Igbo judgement for Nigeria; the home country's own mix for Ghana and Ethiopia, which gives
northern Ghanaians and Ethiopian Somalis far more weight than they have in the US). Here the US keeps
each answer unspecified through resolve (diaspora_overrides.csv) and convert rows split it per
county by the origin regions its people are connected to:

  county mix = sum over origin regions r of w(c, r) x (ethnic mix of r),
  w(c, r) ~ population(r) x SCI(c, r) x zone factor,

where SCI is Meta's Social Connectedness Index (GADM-2 regions, averaged to first-level regions and
US counties): Facebook friendships between c and r are about SCI x users(c) x users(r), so for a
fixed county w(c, r) is the share of its ties to each region. Zone factors stand for Facebook use and
emigration that differ from population: for Nigeria one factor on the North West and North East is
fitted so that Hausa come to 2.5 % of Nigerian Americans, the Chadic (Hausa) share of Nigerian
languages in the ACS 2009-2013 (8,565 of 336,440 speakers).

Rows: counties with at least MIN_BORN people born in the country (ACS 2019-2023 B05006); a
rest-of-country row carries the born-weighted mix of the other counties.

Regional ethnic mixes:
  Nigeria: Afrobarometer Rounds 8 (2020) and 9 (2022), ethnicity by state (3,199 respondents,
    household weights), each state smoothed toward its geopolitical zone with PRIOR respondents;
    the weights also give state populations (the samples are proportional to population).
  Ghana: Ghana Statistical Service, 2021 Population and Housing Census (StatsBank ethnic_table.px),
    major ethnic group by region; categories split into groups with the GHA crosswalk, except Akan
    in Ashanti (Asante), Central (Fante) and Bono, Bono East and Ahafo (Bono).
  Ethiopia: CSA 2007 census by region (sources/USA/diaspora_origins/eth_regions_2007.csv), names mapped with the ETH
    crosswalk.
Guatemala works like Mexico (D-053): Guatemalan answers become Ladino, so instead of splitting an
unspecified answer, a share of each county's Ladino Guatemalans is shown as the Maya (by linguistic
community), Xinka and Garifuna of the municipios its Guatemalan-born are tied to (INE Censo 2018,
cuadros A5 and A6 by municipio, sources/USA/diaspora_origins/gtm_municipios_2018.csv), as a share of the county's
Guatemalan-origin population (B03001). Only the Guatemalan-born are counted (a lower bound).

Writes taxonomy/overlays/convert_us_diaspora_origins.csv and the USA <- NGA, GHA, ETH rows of
taxonomy/diaspora_overrides.csv.

Inputs (downloaded by hand; not committed):
  --sci        Meta SCI GADM-2 rows (gadm2.zip shards HN and PG), user country NG/GH/ET, friend US
  --gadm-usa   gadm41_USA_2.json.zip;  --gazetteer 2020_Gaz_counties_national.txt
  --b05006, --b03001   ACS 2019-2023 table-based summary files acsdt5y2023-b05006.dat, -b03001.dat
  --gadm-gtm   gadm41_GTM_2.json.zip
  --afb        Afrobarometer Nigeria R8 and R9 .sav files (afrobarometer.org)
  --gha        Ghana regions CSV (region,group,people), from fetch_ghana()
  --usa-adm2   geoBoundaries gbOpen USA ADM2 GeoJSON (optional; checks county names)
"""
from __future__ import annotations

import argparse
import collections
import csv
import io
import json
import re
import zipfile
from pathlib import Path

import warnings

import pandas as pd

warnings.simplefilter("ignore", FutureWarning)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "taxonomy" / "overlays" / "convert_us_diaspora_origins.csv"
DIASPORA = ROOT / "taxonomy" / "diaspora_overrides.csv"
DATA = ROOT / "sources" / "USA" / "diaspora_origins"
TAG = "D-054"
MIN_BORN = 500
PRIOR = 30            # Afrobarometer respondents' worth of zone mix added to each state
NGA_NORTH_TARGET = 0.025
SCI_URL = "https://data.humdata.org/dataset/social-connectedness-index"
FIELDS = ["iso3", "place_type", "place_name", "lon", "lat", "radius_km", "from_group", "to_mix", "share_of_from",
          "source", "url", "year", "confidence", "note"]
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
SUFFIX = (" City and Borough", " Census Area", " County", " Parish", " Borough", " Municipality", " city")
NGA_ZONE = {
    "NW": "JIGAWA KADUNA KANO KATSINA KEBBI SOKOTO ZAMFARA", "NE": "ADAMAWA BAUCHI BORNO GOMBE TARABA YOBE",
    "NC": "BENUE KOGI KWARA NASARAWA NIGER PLATEAU FCT", "SW": "EKITI LAGOS OGUN ONDO OSUN OYO",
    "SE": "ABIA ANAMBRA EBONYI ENUGU IMO", "SS": "AKWAIBOM BAYELSA CROSSRIVER DELTA EDO RIVERS"}
COUNTRIES = {
    "NGA": dict(sci="NG", from_group="waf.nigerian_unspecified", born="B05006_E124", who="Nigerian Americans"),
    "GHA": dict(sci="GH", from_group="waf.ghanaian_unspecified", born="B05006_E121", who="Ghanaian Americans"),
    "ETH": dict(sci="ET", from_group="horn.ethiopian_unspecified", born="B05006_E098", who="Ethiopian Americans"),
    "GTM": dict(sci="GT", from_group="mix.ladino_gtm", born="B05006_E158", who="Guatemalan Americans"),
}


def norm(s: str) -> str:
    return re.sub(r"[^a-z]", "", str(s).lower())


def leaves() -> set:
    from pipeline.build import leaf_table
    lt = leaf_table()
    return set(lt.index[lt["leaf"]])


# --- origin regions -------------------------------------------------------------------------------

def nigeria(afb: list[Path], leaf: set) -> tuple[dict, dict, str]:
    import pyreadstat
    from pipeline.taxonomy import load_groups
    raw, _ = load_groups()
    idx = {}
    for g in raw:
        if g["id"] in leaf and g["id"].split(".")[0] in ("waf", "nsa", "bnt"):
            for nm in [g["name"]] + (g.get("alt_names") or []):
                idx.setdefault(norm(nm), g["id"])
    frames = []
    for f in afb:
        df, meta = pyreadstat.read_sav(str(f), apply_value_formats=True)
        lbl = meta.column_names_to_labels
        ec = next(c for c in df.columns if "ethnic community" in (lbl.get(c) or "").lower() and not c.upper().endswith("OTHER"))
        lab = df[ec].astype(str)
        if ec + "OTHER" in df.columns:
            lab = lab.where(lab != "Other", df[ec + "OTHER"].astype(str))
        frames.append(pd.DataFrame({"state": df.REGION.astype(str).map(norm).str.upper(), "g": lab.map(lambda s: idx.get(norm(s))),
                                    "w": df["withinwt_hh"]}))
    d = pd.concat(frames)
    d["state"] = d.state.replace({"FCTABUJA": "FCT"})
    zone = {s: z for z, ss in NGA_ZONE.items() for s in ss.split()}
    d["zone"] = d.state.map(zone)
    pop = d.groupby("state").w.sum()
    d = d.dropna(subset=["g"])
    zmix = d.groupby(["zone", "g"]).w.sum().unstack(fill_value=0)
    zmix = zmix.div(zmix.sum(1), axis=0)
    smix = d.groupby(["state", "g"]).w.sum().unstack(fill_value=0)
    n = smix.sum(1)
    mix = {}
    for s in smix.index:
        m = (smix.loc[s] + PRIOR * zmix.loc[zone[s]]) / (n[s] + PRIOR)
        mix[s] = m[m > 0].to_dict()
    return mix, pop.to_dict(), zone


def ghana(path: Path) -> tuple[dict, dict]:
    xw = collections.defaultdict(dict)
    with (ROOT / "sources" / "GHA" / "crosswalk.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["source_code"] in "12345678" and r["source_code"]:
                xw[r["source_code"]][r["group_id"]] = float(r["share"])
    code = {"Akan": "1", "Ga-Dangme": "2", "Ewe": "3", "Guan": "4", "Mole-Dagbani": "5", "Grusi": "6", "Gurma": "7", "Mande": "8"}
    akan = {"Ashanti": {"waf.akan.asante": 1.0}, "Central": {"waf.akan.fante": 1.0}, "Bono": {"waf.akan.bono": 1.0},
            "Bono East": {"waf.akan.bono": 1.0}, "Ahafo": {"waf.akan.ahafo": 1.0}}
    t = collections.defaultdict(dict)
    with path.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            t[r["region"]][r["group"]] = float(r["people"])
    mix, pop = {}, {}
    for reg, d in t.items():
        pop[norm(reg)] = d["Total"]
        m = collections.Counter()
        for cat, ppl in d.items():
            if cat not in code:
                continue
            split = akan.get(reg, xw[code[cat]]) if cat == "Akan" else xw[code[cat]]
            for g, s in split.items():
                m[g] += ppl * s / sum(split.values())
        mix[norm(reg)] = dict(m)
    return mix, pop


def fetch_ghana(out: Path):
    """Ghana 2021 census, major ethnic group by region (all ages, both sexes) from StatsBank's PxWeb API."""
    import urllib.request
    url = "https://statsbank.statsghana.gov.gh/api/v1/en/PHC%202021%20StatsBank/Population/ethnic_table.px"
    meta = json.load(urllib.request.urlopen(url))
    v = {x["code"]: x for x in meta["variables"]}
    regions = ["Western", "Central", "Greater Accra", "Volta", "Eastern", "Ashanti", "Western North", "Ahafo", "Bono",
               "Bono East", "Oti", "Northern", "Savannah", "North East", "Upper East", "Upper West"]
    geo = [c for c, t in zip(v["Geographic_Area"]["values"], v["Geographic_Area"]["valueTexts"]) if t in regions]
    q = {"query": [{"code": k, "selection": {"filter": "item", "values": vals}} for k, vals in (
        ("Ethnicity", v["Ethnicity"]["values"]), ("Education", v["Education"]["values"][:1]),
        ("Locality", v["Locality"]["values"][:1]), ("Geographic_Area", geo), ("Sex", v["Sex"]["values"][:1]),
        ("Age", v["Age"]["values"][:1]))], "response": {"format": "json"}}
    req = urllib.request.Request(url, json.dumps(q).encode(), {"Content-Type": "application/json"})
    data = json.load(urllib.request.urlopen(req))
    names = {k: dict(zip(x["values"], x["valueTexts"])) for k, x in v.items()}
    with out.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["region", "group", "people"])
        for r in data["data"]:
            k = r["key"]
            w.writerow([names["Geographic_Area"][k[3]], names["Ethnicity"][k[0]], r["values"][0]])


# CSA 2007 census, region totals (Country Level, Table 2.1)
ETH_POP = {"tigray": 4316988, "afar": 1390273, "amhara": 17221976, "oromia": 26993933, "somali": 4445219,
           "benishangulgumuz": 784345, "snnpr": 14929548, "gambela": 307096, "harari": 183415,
           "addisababa": 2739551, "diredawa": 341834}
ETH_GADM = {"addisabeba": "addisababa", "benshangulgumaz": "benishangulgumuz", "gambelapeoples": "gambela",
            "hararipeople": "harari", "southernnationsnationalities": "snnpr"}


def ethiopia(path: Path) -> tuple[dict, dict]:
    xw = {}
    with (ROOT / "sources" / "ETH" / "crosswalk.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            xw.setdefault(norm(r["source_label"]), {})[r["group_id"]] = float(r["share"])
    mix = collections.defaultdict(collections.Counter)
    with path.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            for g, s in xw.get(norm(r["ethnic_group"]), {}).items():
                mix[norm(r["region"])][g] += float(r["percent"]) * s
    return {k: dict(v) for k, v in mix.items()}, ETH_POP


def guatemala(path: Path, leaf: set) -> tuple[dict, dict]:
    """Per municipio: Indigenous peoples as shares of the whole population (Maya by linguistic community,
    Xinka, Garifuna), and the population. INE, Censo 2018, cuadros A5 and A6."""
    lang = {"Popti' (Jakalteko)": "ind.jakalteko", "Sipakapense": "ind.other_mesoamerican"}
    t = collections.defaultdict(dict)
    with path.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            t[(r["department"], r["municipio"])][r["group"]] = float(r["population"] or 0)
    mix, pop = {}, {}
    for k, d in t.items():
        tot, maya = d.get("total:population", 0), d.get("total:maya", 0)
        if not tot:
            continue
        m = {}
        for g, v in d.items():
            if g.startswith("lang:") and maya:
                name = g[5:]
                gid = lang.get(name) or "ind." + norm(name).replace("q", "q")
                if gid not in leaf:
                    gid = "ind.other_mesoamerican"
                m[gid] = m.get(gid, 0) + d.get("pueblo:Maya", maya) / tot * v / maya
        m["ind.xinka"] = d.get("pueblo:Xinka", 0) / tot
        m["afd.garifuna"] = d.get("pueblo:Garífuna", 0) / tot
        mix[k] = {g: v for g, v in m.items() if v > 0}
        pop[k] = tot
    return mix, pop


LBN_SCI = {"LBN.1.1_1": "Akkar", "LBN.2.1_1": "Baalbek", "LBN.2.2_1": "Hermel", "LBN.3.1_1": "Beirut",
           "LBN.4.1_1": "Rashaya", "LBN.4.2_1": "West Bekaa", "LBN.4.3_1": "Zahle", "LBN.5.1_1": "Aley",
           "LBN.5.2_1": "Baabda", "LBN.5.4_1": "Chouf", "LBN.5.5_1": "Matn", "LBN.5.7_1": "Jbeil",
           "LBN.5.8_1": "Kesrouan", "LBN.6.1_1": "Bint Jbeil", "LBN.6.2_1": "Hasbaya", "LBN.6.3_1": "Marjayoun",
           "LBN.6.4_1": "Nabatieh", "LBN.7.1_1": "Batroun", "LBN.7.2_1": "Bsharri", "LBN.7.3_1": "Koura",
           "LBN.7.4_1": "Minieh-Danniyeh", "LBN.7.5_1": "Tripoli", "LBN.7.6_1": "Zgharta", "LBN.8.1_1": "Jezzine",
           "LBN.8.3_1": "Saida (incl. Zahrani villages)", "LBN.8.4_1": "Tyre (Sour)"}   # SCI GADM-2 id -> caza
LBN_CONF = {"Sunni": "mena.lebanese.sunni", "Shia": "mena.lebanese.shia", "Alawite": "mena.lebanese.alawite",
            "Maronite": "mena.lebanese.maronite", "Greek Orthodox": "mena.lebanese.greek_orthodox",
            "Greek Catholic": "mena.lebanese.greek_catholic", "Druze": "mena.druze"}
LBN_SKIP = {"TOTAL", "Israelite (Jewish)", "Mixed", "Non-religious"}   # other Christian confessions -> other_christian


def lebanon(path: Path) -> tuple[dict, dict]:
    mix, pop = collections.defaultdict(collections.Counter), collections.Counter()
    with path.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["confession"] == "TOTAL":
                pop[r["caza"]] = float(r["voters"])
            if r["confession"] in LBN_SKIP:
                continue
            mix[r["caza"]][LBN_CONF.get(r["confession"], "mena.lebanese.other_christian")] += float(r["voters"])
    return {k: dict(v) for k, v in mix.items()}, dict(pop)


def match_gtm(props: list[dict], keys) -> dict:
    """GADM GTM GID_2 -> (department, municipio) of the INE tables, by normalised names. GADM splits
    Guatemala City into zonas; municipios created after GADM's boundaries (Sipacate, Petatan, ...) stay
    unmatched: Facebook places their people in the older municipio, whose own census mix stands in."""
    import difflib
    idx = collections.defaultdict(dict)
    for dep, mun in keys:
        idx[norm(dep).replace("quetzaltenango", "quezaltenango")][norm(mun)] = (dep, mun)
    out = {}
    for p in props:
        cand = idx.get(norm(p["NAME_1"]), {})
        n = norm(p["NAME_2"])
        k = cand.get(n) or (cand.get("guatemala") if n.startswith("zona") else None)
        if not k:
            suf = [v for kk, v in cand.items() if kk.endswith(n)]   # "Nebaj" for "Santa Maria Nebaj"
            k = suf[0] if len(suf) == 1 else None
        if not k:
            pre = [v for kk, v in cand.items() if kk.startswith(n) or n.startswith(kk)]
            k = pre[0] if len(pre) == 1 else None
        if not k:
            c = difflib.get_close_matches(n, list(cand), 1, 0.8)
            k = cand[c[0]] if c else None
        if k:
            out[p["GID_2"]] = k
    return out


# --- US side ------------------------------------------------------------------------------------

def strip_suffix(name: str) -> str:
    for suf in SUFFIX:
        if name.endswith(suf):
            return name[: -len(suf)]
    return name


def gazetteer(path: Path) -> dict:
    out = {}
    with path.open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            r = {k.strip(): v.strip() for k, v in r.items()}
            if r["USPS"] in STATE:
                out[r["GEOID"]] = (STATE[r["USPS"]], r["NAME"])
    return out


def gadm(zip_path: Path) -> list[dict]:
    with zipfile.ZipFile(zip_path) as z:
        return [f["properties"] for f in json.load(z.open(z.namelist()[0]))["features"]]


def match_usa(props: list[dict], gaz: dict) -> dict:
    def k(s): return norm(s).replace("saint", "st")
    idx = {}
    for fips, (st, name) in gaz.items():
        base = strip_suffix(name)
        for key in ({k(name), k(base)} if not name.endswith(" city") else {k(name), k(base + " City")}):
            idx.setdefault((k(st), key), fips)
    out = {}
    for p in props:
        s, n = k(p["NAME_1"]), k(p["NAME_2"])
        f = idx.get((s, n)) or idx.get((s, n + "county")) or idx.get((s, n + "city"))
        if f:
            out[p["GID_2"]] = f
    return out


def born_by_county(path: Path, cols: list[str]) -> pd.DataFrame:
    rows = []
    with path.open(encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="|"):
            if r["GEO_ID"].startswith("0500000US"):
                rows.append({"fips": r["GEO_ID"][-5:], **{c: float(r[c] or 0) for c in cols}})
    return pd.DataFrame(rows).set_index("fips")


def sci_regions(path: Path, code: str, u2f, region_of, friend: str = "US") -> pd.DataFrame:
    d = pd.read_csv(path, names=["uc", "fc", "ur", "fr", "sci"], dtype=str)
    d = d[(d.uc == code) & (d.fc == friend)]
    d = pd.DataFrame({"fips": d.fr.map(u2f), "r": d.ur.map(region_of), "sci": d.sci.astype(float)}).dropna()
    return d.groupby(["fips", "r"], as_index=False).sci.mean()


# --- model ---------------------------------------------------------------------------------------

def county_mixes(sci: pd.DataFrame, mix: dict, pop: dict, factor: dict | None = None) -> pd.DataFrame:
    s = sci[sci.r.isin(mix)].copy()
    s["w"] = s.sci * s.r.map(pop) * s.r.map(factor or {}).fillna(1.0)
    s["w"] /= s.groupby("fips").w.transform("sum")
    m = pd.DataFrame([(r, g, v / sum(mix[r].values())) for r in mix for g, v in mix[r].items()], columns=["r", "g", "s"])
    j = s.merge(m, on="r")
    j["x"] = j.w * j.s
    return j.groupby(["fips", "g"]).x.sum().unstack(fill_value=0.0)


def rows_for(key: str, spec: dict, M: pd.DataFrame, born: pd.Series, gaz: dict, cite: str, year: str, conf: str) -> list[dict]:
    fmt = lambda m: "|".join(f"{g}:{v / m[m >= 0.005].sum():.4f}" for g, v in m[m >= 0.005].sort_values(ascending=False).items())
    M = M[M.index.isin(born.index)]
    b = born.reindex(M.index).fillna(0)
    big = [f for f in M.index if b[f] >= MIN_BORN and f in gaz]
    out = []
    for f in sorted(big, key=lambda f: -b[f]):
        st, name = gaz[f]
        if not fmt(M.loc[f]):
            continue
        out.append(dict(iso3="USA", place_type="admin2", place_name=f"{st}/{strip_suffix(name)}", from_group=spec["from_group"],
                        to_mix=fmt(M.loc[f]), share_of_from="1", source=cite, url=SCI_URL, year=year, confidence=conf,
                        note=f"{TAG}: {name}, {st}; {b[f]:,.0f} born in {key}"))
    rest = M.drop(index=big).mul(b.drop(index=big), axis=0).sum()
    out.append(dict(iso3="USA", place_type="*", place_name="*", from_group=spec["from_group"], to_mix=fmt(rest),
                    share_of_from="1", source=cite, url=SCI_URL, year=year, confidence=conf,
                    note=f"{TAG}: counties with fewer than {MIN_BORN} born in {key} (born-weighted mix)"))
    nat = M.mul(b, axis=0).sum()
    return out, nat / nat.sum()


def main():
    import sys
    sys.path.insert(0, str(ROOT))
    ap = argparse.ArgumentParser()
    for a in ("sci", "gadm-usa", "gadm-gtm", "gazetteer", "b05006", "b03001", "gha"):
        ap.add_argument(f"--{a}", type=Path, required=True)
    ap.add_argument("--afb", type=Path, nargs="+", required=True)
    ap.add_argument("--sci-lb", type=Path, required=True, help="SCI rows for Lebanon (another shard)")
    ap.add_argument("--b04006", type=Path, required=True, help="ACS 2019-2023 acsdt5y2023-b04006.dat (ancestry)")
    ap.add_argument("--usa-adm2", type=Path)
    ap.add_argument("--fetch-ghana", action="store_true", help="download the Ghana regions CSV to --gha first")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    if a.fetch_ghana:
        fetch_ghana(a.gha)
    leaf = leaves()
    gaz = gazetteer(a.gazetteer)
    u2f = match_usa(gadm(a.gadm_usa), gaz)
    born = born_by_county(a.b05006, [s["born"] for s in COUNTRIES.values()])
    region_names = {}
    for iso in ("NGA", "GHA", "ETH"):
        with (DATA / f"gadm41_{iso}_1_names.tsv").open() as f:
            region_names[iso] = dict(csv.reader(f, delimiter="\t"))
    out, nat = [], {}

    # Nigeria
    mix, pop, zone = nigeria(a.afb, leaf)
    reg = {g: norm(n).upper().replace("FEDERALCAPITALTERRITORY", "FCT") for g, n in region_names["NGA"].items()}
    sci = sci_regions(a.sci, "NG", u2f, lambda x: reg.get(".".join(x.split(".")[:2]) + "_1"))
    north = {s for s, z in zone.items() if z in ("NW", "NE")}
    hfk = {"waf.hausa"}
    b = born[COUNTRIES["NGA"]["born"]]
    lo, hi = 0.0, 1.0
    for _ in range(40):               # bisection on the northern factor
        f_ = (lo + hi) / 2
        M = county_mixes(sci, mix, pop, {s: f_ for s in north})
        share = (M[[g for g in hfk if g in M]].sum(axis=1) * b.reindex(M.index).fillna(0)).sum() / b.reindex(M.index).fillna(0).sum()
        lo, hi = (f_, hi) if share < NGA_NORTH_TARGET else (lo, f_)
    print(f"NGA northern factor {f_:.3f} -> Hausa {share:.3f}")
    cite = ("Ethnic mix by state: Afrobarometer Nigeria Rounds 8 (2020) and 9 (2022), household-weighted, states smoothed "
            f"toward their zone with {PRIOR} respondents. Ties: Meta Social Connectedness Index (GADM-2), weighted by state "
            "population (Afrobarometer weights), North West and North East scaled so Hausa come to the "
            "ACS 2009-2013 Chadic share (2.5 %) of Nigerian languages. Counties: ACS 2019-2023 B05006 born in Nigeria")
    r, nat["NGA"] = rows_for("Nigeria", COUNTRIES["NGA"], M, b, gaz, cite, "2022", "low")
    out += r

    # Ghana
    mix, pop = ghana(a.gha)
    reg = {g: norm(n) for g, n in region_names["GHA"].items()}
    sci = sci_regions(a.sci, "GH", u2f, lambda x: reg.get(x.split(".")[0] + "_2"))   # GADM 4.1 Ghana ids: GHA7.3_2 in GHA7_2
    M = county_mixes(sci, mix, pop)
    cite = ("Ethnic mix by region: Ghana Statistical Service, 2021 Population and Housing Census (StatsBank ethnic_table.px), "
            "categories split with the GHA crosswalk (Akan as Asante in Ashanti, Fante in Central, Bono in Bono/Bono East, "
            "Ahafo in Ahafo). Ties: Meta Social Connectedness Index (GADM-2), weighted by regional population. Counties: "
            "ACS 2019-2023 B05006 born in Ghana")
    r, nat["GHA"] = rows_for("Ghana", COUNTRIES["GHA"], M, born[COUNTRIES["GHA"]["born"]], gaz, cite, "2021", "low")
    out += r

    # Ethiopia
    mix, pop = ethiopia(DATA / "eth_regions_2007.csv")
    reg = {g: ETH_GADM.get(norm(n), norm(n)) for g, n in region_names["ETH"].items()}
    sci = sci_regions(a.sci, "ET", u2f, lambda x: reg.get(".".join(x.split(".")[:2]) + "_1"))
    M = county_mixes(sci, mix, pop)
    cite = ("Ethnic mix by region: CSA, 2007 Population and Housing Census, Country Level Table 3.1 (groups of at least "
            "1 % of a region; names mapped with the ETH crosswalk). Ties: Meta Social Connectedness Index (GADM-2), "
            "weighted by regional population (2007 census). Counties: ACS 2019-2023 B05006 born in Ethiopia")
    r, nat["ETH"] = rows_for("Ethiopia", COUNTRIES["ETH"], M, born[COUNTRIES["ETH"]["born"]], gaz, cite, "2007", "low")
    out += r

    # Guatemala: a share of Ladino Guatemalans shown as the Maya, Xinka and Garifuna of the municipios
    # their Guatemalan-born are tied to (Guatemalan answers have no unspecified leaf to split)
    mix, pop = guatemala(DATA / "gtm_municipios_2018.csv", leaf)
    g2m = match_gtm(gadm(a.gadm_gtm), mix.keys())
    print(f"GTM: {len(g2m)} GADM units matched to {len(set(g2m.values()))} of {len(mix)} INE municipios")
    sci = sci_regions(a.sci, "GT", u2f, lambda x: g2m.get(x))
    s_ = sci[sci.r.isin(mix)].copy()
    s_["w"] = s_.sci * s_.r.map(pop)
    s_["w"] /= s_.groupby("fips").w.transform("sum")
    mm = pd.DataFrame([(r_, g, v) for r_ in mix for g, v in mix[r_].items()], columns=["r", "g", "s"])
    j = s_.merge(mm, on="r")
    j["x"] = j.w * j.s
    G = j.groupby(["fips", "g"]).x.sum().unstack(fill_value=0.0)      # Indigenous shares of a county's Guatemalan-born
    bg = born[COUNTRIES["GTM"]["born"]]
    orig = born_by_county(a.b03001, ["B03001_E010"])["B03001_E010"]
    ind_born = G.mul(bg.reindex(G.index).fillna(0), axis=0)
    cite = ("Origins: INE Guatemala, XII Censo Nacional de Poblacion 2018, cuadros A5 (pueblos) and A6 (Maya by linguistic "
            "community) by municipio. Ties: Meta Social Connectedness Index (GADM-2 municipios), weighted by municipio "
            "population. Counties: ACS 2019-2023 B05006 born in Guatemala, as a share of B03001 Guatemalan origin. "
            "Guatemalan-born only (lower bound); Facebook use is lower in the highlands, so likely an undercount")
    fmt = lambda m: "|".join(f"{g}:{v / m[m >= 0.005].sum():.4f}" for g, v in m[m >= 0.005].sort_values(ascending=False).items())
    big = [f for f in ind_born.index if orig.get(f, 0) >= 2000 and f in gaz]
    gtm_rows = []
    for f in sorted(big, key=lambda f: -ind_born.loc[f].sum()):
        sh = ind_born.loc[f].sum() / orig[f]
        if not sh > 0 or not fmt(ind_born.loc[f]):
            continue
        st, name = gaz[f]
        gtm_rows.append(dict(iso3="USA", place_type="admin2", place_name=f"{st}/{strip_suffix(name)}", from_group="mix.ladino_gtm",
                             to_mix=fmt(ind_born.loc[f]), share_of_from=f"{min(sh, 0.9):.4f}", source=cite, url=SCI_URL,
                             year="2018", confidence="low",
                             note=f"{TAG}: {name}, {st}; {ind_born.loc[f].sum():,.0f} Indigenous Guatemalan-born of {orig[f]:,.0f} Guatemalan origin"))
    rest = ind_born.drop(index=big, errors="ignore")
    rest_share = rest.values.sum() / max(orig.drop(index=big, errors="ignore").sum(), 1)
    gtm_rows.append(dict(iso3="USA", place_type="*", place_name="*", from_group="mix.ladino_gtm", to_mix=fmt(rest.sum()),
                         share_of_from=f"{rest_share:.4f}", source=cite, url=SCI_URL, year="2018", confidence="low",
                         note=f"{TAG}: counties with fewer than 2,000 Guatemalan Americans"))
    tot_ind = ind_born.values.sum()
    print(f"GTM Indigenous Guatemalan-born {tot_ind:,.0f} = {tot_ind / bg.sum():.3f} of Guatemalan-born, {tot_ind / orig.sum():.3f} of Guatemalan origin")
    nat["GTM"] = ind_born.sum() / tot_ind
    out += gtm_rows

    empty = [(r_["from_group"], r_["place_name"]) for r_ in out if not r_["to_mix"]]
    if empty:
        print("empty mixes:", empty[:10])
        out = [r_ for r_ in out if r_["to_mix"]]
    # Lebanon: the Lebanon-born share of each county's Lebanese-ancestry answers (no confession stated)
    # takes the confessions of the cazas it is tied to; voters register by family origin, so the caza
    # rolls are origin weights. The rest (earlier, mostly Christian waves) keeps the Lebanon mix.
    mix, pop = lebanon(DATA / "lbn_cazas_voters_2022.csv")
    if set(LBN_SCI.values()) != set(mix):
        raise SystemExit(f"LBN cazas not matched: {set(LBN_SCI.values()) ^ set(mix)}")
    sci = sci_regions(a.sci_lb, "LB", u2f, lambda x: LBN_SCI.get(x))
    L = county_mixes(sci, mix, pop)
    lb_born = born_by_county(a.b05006, ["B05006_E087"])["B05006_E087"].reindex(L.index).fillna(0)
    anc = born_by_county(a.b04006, ["B04006_E010"])["B04006_E010"].reindex(L.index).fillna(0)
    cite = ("Origins: Meta Social Connectedness Index (GADM-2 cazas) x registered voters by caza and confession, 2022 roll "
            "(Ministry of Interior, as counted from L'Orient Today's republication; voters register by family origin). "
            "Share: ACS 2019-2023 B05006 born in Lebanon over B04006 Lebanese ancestry (first generation only, a lower bound)")
    fmt = lambda m: "|".join(f"{g}:{v / m[m >= 0.005].sum():.4f}" for g, v in m[m >= 0.005].sort_values(ascending=False).items())
    big = [f for f in L.index if lb_born[f] >= MIN_BORN and anc[f] >= 1000 and f in gaz]
    for f in sorted(big, key=lambda f: -lb_born[f]):
        st, name = gaz[f]
        out.append(dict(iso3="USA", place_type="admin2", place_name=f"{st}/{strip_suffix(name)}", from_group="mena.lebanese.unspecified",
                        to_mix=fmt(L.loc[f]), share_of_from=f"{min(lb_born[f] / anc[f], 0.9):.4f}", source=cite, url=SCI_URL,
                        year="2022", confidence="low",
                        note=f"{TAG}: {name}, {st}; {lb_born[f]:,.0f} born in Lebanon, {anc[f]:,.0f} Lebanese ancestry"))
    rb, ra = lb_born.drop(index=big), anc.drop(index=big)
    out.append(dict(iso3="USA", place_type="*", place_name="*", from_group="mena.lebanese.unspecified",
                    to_mix=fmt(L.drop(index=big).mul(rb, axis=0).sum()), share_of_from=f"{min(rb.sum() / ra.sum(), 0.9):.4f}",
                    source=cite, url=SCI_URL, year="2022", confidence="low",
                    note=f"{TAG}: counties with fewer than {MIN_BORN} born in Lebanon (born-weighted mix)"))
    lbn = L.mul(lb_born, axis=0).sum()
    print(f"LBN {len(big)} county rows; Lebanon-born {lb_born.sum():,.0f} of Lebanese ancestry {anc.sum():,.0f}")
    print("LBN national (born):", ", ".join(f"{g.split('.')[-1]} {v:.3f}" for g, v in (lbn / lbn.sum()).sort_values(ascending=False).head(7).items()))

    bad = {g.split(":")[0] for r_ in out for g in r_["to_mix"].split("|")} - leaf
    if bad:
        raise SystemExit(f"not leaves: {bad}")
    if a.usa_adm2:
        names = {f["properties"]["shapeName"] for f in json.loads(a.usa_adm2.read_text())["features"]}
        seen, keep = set(), []
        for r_ in out:
            pn = r_["place_name"]
            if r_["place_type"] == "admin2" and (pn.split("/", 1)[1] not in names or (r_["from_group"], pn) in seen):
                continue
            seen.add((r_["from_group"], pn)); keep.append(r_)
        print(f"dropped {len(out) - len(keep)} rows (names not in geoBoundaries or shared)")
        out = keep
    for iso, m in nat.items():
        print(iso, "national:", ", ".join(f"{g.split('.')[-1]} {v:.3f}" for g, v in m.sort_values(ascending=False).head(8).items()))
        cnt = [r_ for r_ in out if r_["from_group"] == COUNTRIES[iso]["from_group"]]
        print(f"   {len(cnt) - 1} county rows")
    if not a.write:
        return
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(out)
    raw = DIASPORA.read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    rd = csv.DictReader(io.StringIO(raw, newline=""))
    rows, done = [], set()
    for r_ in rd:
        o = r_["origin_iso3"]
        if r_["destination_iso3"] == "USA" and o in nat and o != "GTM":
            continue
        rows.append(r_)
    for iso in nat:
        if iso in done or iso == "GTM":
            continue
        rows.append(dict(destination_iso3="USA", origin_iso3=iso, group_id=COUNTRIES[iso]["from_group"], share="1",
                         source_citation=f"{TAG}: kept as {COUNTRIES[iso]['from_group']} and split by county in "
                                         "taxonomy/overlays/convert_us_diaspora_origins.csv",
                         note=f"{TAG}: placeholder; the convert rows give the mix"))
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=rd.fieldnames, lineterminator=nl)
    w.writeheader()
    w.writerows(rows)
    DIASPORA.write_bytes(buf.getvalue().encode("utf-8"))
    print(f"wrote {OUT.relative_to(ROOT)} ({len(out)} rows) and the USA overrides for {', '.join(k for k in nat if k != 'GTM')}")


if __name__ == "__main__":
    main()
