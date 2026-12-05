"""Indigenous Mexicans among Mexican Americans, by county (D-053).

US "Mexican" answers become mestizo Mexicans (99 %) everywhere, so Oaxacan Mixtecs in Oxnard or
Yucatec Maya in San Francisco never appear unless someone wrote a tribe on the race question. Here
part of each county's Mexican-born population is shown as the Indigenous peoples of the places
they come from, estimated in four steps:

1. Origin mix. For each Mexican municipality, the share of each Indigenous language among its
   people aged 3+ (INEGI, Censo 2020 cuestionario ampliado microdata, weighted). Emigrants are more
   Indigenous than their municipalities: 8.3 % of the 619,853 people who left for the US in
   2015-2020 (the census emigrant roster) lived in households where someone speaks an Indigenous
   language, against 6.1 % for the emigrant-weighted municipal speaker shares, so the shares are
   scaled by that ratio (1.36).
2. Emigrants by municipality: the same roster, destination US.
3. Where they live. Meta's Social Connectedness Index between each Mexican municipality and each
   US county (GADM level 2), as a lift over the municipality's average tie to the US (weighted by
   counties' Mexican-born): county x municipality weights = Mexican-born share x emigrants x lift,
   fitted (IPF) to the counties' Mexican-born (ACS 2019-2023 B05006) and the municipalities'
   emigrants.
4. Each county's Indigenous Mexican-born = sum over municipalities of its weight x step-1 shares;
   divided by the county's Mexican-origin population (B03001) this is the share of mestizo
   Mexicans the convert row turns into those peoples.

Only the Mexican-born are counted (about 29 % of Mexican Americans), so this is a lower bound:
US-born children of Indigenous migrants are left as they answered. People who wrote a Mexican tribe
on the race question are counted by the census already (ind.nahua, ind.maya_unspecified), and a
few may be counted again here.

Writes taxonomy/overlays/convert_us_mexican_indigenous.csv.

Inputs (downloaded by hand; none are committed):
  --microdata  Censo2020_CA_eum_csv.zip (INEGI; 486 MB, Deflate64, read through `unzip -p`)
  --iter       iter_00_cpv2020_csv.zip (INEGI; municipality names)
  --sci        rows of the Meta SCI GADM-2 release (gadm2.zip, shard gadm2_shard_PG.csv) with user
               country MX and friend country US: user_country,friend_country,user_region,
               friend_region,scaled_sci
  --gadm-mex   gadm41_MEX_2.json.zip, --gadm-usa gadm41_USA_2.json.zip (GADM 4.1)
  --gazetteer  2020_Gaz_counties_national.txt
  --b03001, --b05006   ACS 2019-2023 table-based summary files acsdt5y2023-b03001.dat, -b05006.dat
  --usa-adm2   geoBoundaries gbOpen USA ADM2 GeoJSON (optional; checks county names)
"""
from __future__ import annotations

import argparse
import collections
import csv
import difflib
import io
import json
import re
import subprocess
import unicodedata
import zipfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "taxonomy" / "overlays" / "convert_us_mexican_indigenous.csv"
TAG = "D-053"
UNSPEC = "ind.mexican_indigenous_unspecified"
MIN_MEXICAN = 2000      # county rows where the Mexican-origin population is at least this
MIN_GROUP = 0.01        # groups below this share of a county's Indigenous Mexicans are folded into the rest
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
CITE = ("Composition: INEGI, Censo de Poblacion y Vivienda 2020, cuestionario ampliado microdata (Indigenous "
        "language by municipality; US emigrants 2015-2020 and their households' languages). Where they live: "
        "Meta, Social Connectedness Index (GADM-2 release, Mexican municipalities x US counties), fitted to "
        "ACS 2019-2023 B05006 Mexican-born by county; share of B03001 Mexican-origin population. Mexican-born "
        "only (lower bound)")
URL = "https://data.humdata.org/dataset/social-connectedness-index"


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z]", "", s).replace("saint", "st")


def stream_csv(z: Path, member: str):
    p = subprocess.Popen(["unzip", "-p", str(z), member], stdout=subprocess.PIPE)
    return csv.reader(io.TextIOWrapper(p.stdout, encoding="latin-1", newline=""))


def microdata(z: Path) -> dict:
    """Per municipality: weighted people 3+, speakers by INALI code, US emigrants 2015-2020, and US
    emigrants from households where someone speaks an Indigenous language (by the household's most
    common language)."""
    r = stream_csv(z, "Personas00.CSV"); h = next(r)
    ix = {k: h.index(k) for k in ("ENT", "MUN", "ID_VIV", "FACTOR", "EDAD", "HLENGUA", "QDIALECT_INALI")}
    pop = collections.Counter(); spk = collections.defaultdict(collections.Counter)
    hh = collections.defaultdict(collections.Counter)
    for row in r:
        try:
            age = int(row[ix["EDAD"]])
        except ValueError:
            age = 999
        if not 3 <= age <= 130:
            continue
        m = row[ix["ENT"]] + row[ix["MUN"]]; f = float(row[ix["FACTOR"]] or 0)
        pop[m] += f
        if row[ix["HLENGUA"]] == "1":
            code = row[ix["QDIALECT_INALI"]][:4] or "unk"
            spk[m][code] += f; hh[row[ix["ID_VIV"]]][code] += 1
    hlang = {v: c.most_common(1)[0][0] for v, c in hh.items()}
    r = stream_csv(z, "Migrantes00.CSV"); h = next(r)
    ix = {k: h.index(k) for k in ("ENT", "MUN", "ID_VIV", "FACTOR", "MPAIDES_C")}
    emi = collections.Counter(); emil = collections.Counter()
    for row in r:
        if row[ix["MPAIDES_C"]] != "221":          # United States
            continue
        m = row[ix["ENT"]] + row[ix["MUN"]]; f = float(row[ix["FACTOR"]] or 0)
        emi[m] += f
        if row[ix["ID_VIV"]] in hlang:
            emil[m] += f
    return dict(pop=pop, spk=spk, emi=emi, emil=emil)


def municipality_names(iter_zip: Path) -> list[tuple[str, str, str]]:
    with zipfile.ZipFile(iter_zip) as z:
        name = next(n for n in z.namelist() if n.endswith("conjunto_de_datos_iter_00CSV20.csv"))
        with z.open(name) as f:
            r = csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig"))
            return [(x["ENTIDAD"] + x["MUN"], x["NOM_ENT"], x["NOM_MUN"]) for x in r
                    if x["LOC"] == "0000" and x["MUN"] != "000"]


def gadm_props(zip_path: Path) -> list[dict]:
    with zipfile.ZipFile(zip_path) as z:
        return [f["properties"] for f in json.load(z.open(z.namelist()[0]))["features"]]


def match_mexico(gadm: list[dict], inegi: list[tuple]) -> dict[str, str]:
    """GADM GID_2 -> INEGI municipality code, by state and name (GADM drops spaces and truncates)."""
    alias = {"coahuiladezaragoza": "coahuila", "michoacandeocampo": "michoacan",
             "veracruzdeignaciodelallave": "veracruz", "ciudaddemexico": "distritofederal"}
    idx: dict[str, dict] = {}
    for code, st, mun in inegi:
        idx.setdefault(alias.get(norm(st), norm(st)), {})[norm(mun)] = code
    out = {"MEX.20.39_2": "20043"}     # GADM truncates "Heroica Ciudad de Juchitan de Zaragoza"
    for p in gadm:
        if p["GID_2"] in out:
            continue
        cand = idx.get(norm(p["NAME_1"]), {})
        n = norm(p["NAME_2"])
        code = cand.get(n)
        if not code:
            pre = [v for k, v in cand.items() if k.startswith(n) or n.startswith(k)]
            code = pre[0] if len(pre) == 1 else None
        if not code:
            k = difflib.get_close_matches(n, list(cand), 1, 0.8)
            code = cand[k[0]] if k else None
        if code:
            out[p["GID_2"]] = code
    return out


def strip_suffix(name: str) -> str:
    for suf in SUFFIX:
        if name.endswith(suf):
            return name[: -len(suf)]
    return name


def gazetteer(path: Path) -> dict[str, tuple[str, str]]:
    """FIPS -> (state, county name as in the Gazetteer)."""
    out = {}
    with path.open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            r = {k.strip(): v.strip() for k, v in r.items()}
            if r["USPS"] in STATE:
                out[r["GEOID"]] = (STATE[r["USPS"]], r["NAME"])
    return out


def match_usa(gadm: list[dict], gaz: dict) -> dict[str, str]:
    """GADM USA GID_2 -> FIPS."""
    idx = {}
    for fips, (st, name) in gaz.items():
        base = strip_suffix(name)
        keys = {norm(name), norm(base)} if not name.endswith(" city") else {norm(name), norm(base + " City")}
        for k in keys:
            idx.setdefault((norm(st), k), fips)
    out = {}
    for p in gadm:
        s, n = norm(p["NAME_1"]), norm(p["NAME_2"])
        f = idx.get((s, n)) or idx.get((s, n + "county")) or idx.get((s, n + "city"))
        if f:
            out[p["GID_2"]] = f
    return out


def acs_county(path: Path, cols: dict[str, str]) -> pd.DataFrame:
    rows = []
    with path.open(encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="|"):
            if r["GEO_ID"].startswith("0500000US"):
                rows.append({"fips": r["GEO_ID"][-5:], **{k: float(r[v] or 0) for k, v in cols.items()}})
    return pd.DataFrame(rows).set_index("fips")


def crosswalk() -> dict[str, str]:
    out = {}
    with (ROOT / "sources" / "MEX" / "crosswalk.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["source_code"].startswith("LANG|"):
                out[r["source_code"][5:]] = r["group_id"]
    return out


def model(agg: dict, g2i: dict, u2f: dict, sci: Path, mex: pd.Series, born: pd.Series) -> tuple[pd.DataFrame, dict]:
    xw = crosswalk()
    comp = {m: collections.Counter() for m in agg["pop"]}
    for m, c in agg["spk"].items():
        for k, v in c.items():
            comp[m][xw.get(k, UNSPEC)] += v / agg["pop"][m]
    E = pd.Series(agg["emi"], dtype=float)
    direct = sum(agg["emil"].values()) / E.sum()
    implied = sum(E.get(m, 0) * sum(comp[m].values()) for m in comp) / E.sum()
    ratio = direct / implied
    d = pd.read_csv(sci, names=["uc", "fc", "ur", "fr", "sci"], dtype=str)
    d = d[(d.uc == "MX") & (d.fc == "US")]
    d = pd.DataFrame({"m": d.ur.map(g2i), "fips": d.fr.map(u2f), "sci": d.sci.astype(float)}).dropna()
    d = d.groupby(["fips", "m"], as_index=False).sci.mean()
    pi = born / born.sum()
    d = d[d.fips.isin(pi.index) & d.m.isin(E.index)].copy()
    d["pi"] = d.fips.map(pi)
    base = (d.sci * d.pi).groupby(d.m).sum() / d.groupby("m").pi.sum()
    d["K"] = d.pi * d.m.map(E) * d.sci / d.m.map(base)
    rows_t, cols_t = born, E / E.sum() * born.sum()
    for _ in range(30):
        d["K"] *= d.fips.map(rows_t / d.groupby("fips").K.sum()).fillna(0)
        d["K"] *= d.m.map(cols_t / d.groupby("m").K.sum()).fillna(0)
    cm = pd.DataFrame([(m, g, v * ratio) for m, c in comp.items() for g, v in c.items()], columns=["m", "g", "s"])
    j = d[["fips", "m", "K"]].merge(cm, on="m")
    j["I"] = j.K * j.s
    I = j.groupby(["fips", "g"]).I.sum().unstack(fill_value=0.0)
    stats = dict(emigrants=E.sum(), direct=direct, implied=implied, ratio=ratio, total=float(I.values.sum()),
                 born=float(born.sum()), mexican=float(mex.sum()))
    return I, stats


def fmt(mix: pd.Series) -> str:
    mix = mix[mix > 0].sort_values(ascending=False)
    keep = mix[mix / mix.sum() >= MIN_GROUP]
    return "|".join(f"{g}:{v / keep.sum():.4f}" for g, v in keep.items())


def main():
    ap = argparse.ArgumentParser()
    for a in ("microdata", "iter", "sci", "gadm-mex", "gadm-usa", "gazetteer", "b03001", "b05006"):
        ap.add_argument(f"--{a}", type=Path, required=True)
    ap.add_argument("--agg-cache", type=Path, help="JSON cache of the microdata aggregate (built if missing)")
    ap.add_argument("--usa-adm2", type=Path)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    if a.agg_cache and a.agg_cache.exists():
        agg = json.loads(a.agg_cache.read_text())
    else:
        agg = microdata(a.microdata)
        if a.agg_cache:
            a.agg_cache.write_text(json.dumps(agg))
    g2i = match_mexico(gadm_props(a.gadm_mex), municipality_names(a.iter))
    gaz = gazetteer(a.gazetteer)
    u2f = match_usa(gadm_props(a.gadm_usa), gaz)
    mex = acs_county(a.b03001, {"mexican": "B03001_E004"}).mexican
    born = acs_county(a.b05006, {"born": "B05006_E160"}).born
    I, st = model(agg, g2i, u2f, a.sci, mex, born)
    print(f"GADM->INEGI {len(g2i)}, GADM->FIPS {len(u2f)}")
    print(f"US emigrants 2015-20 {st['emigrants']:,.0f}; from speaking households {st['direct']:.3f}; municipal "
          f"speaker share weighted by emigrants {st['implied']:.3f}; factor {st['ratio']:.2f}")
    print(f"Indigenous Mexican-born {st['total']:,.0f} = {st['total'] / st['born']:.3f} of Mexican-born, "
          f"{st['total'] / st['mexican']:.4f} of Mexican-origin")
    tot = I.sum(axis=1)
    share = (tot / mex).reindex(tot.index)
    rows, covered_I, covered_mex = [], 0.0, 0.0
    for f in sorted(tot.index, key=lambda f: -tot[f]):
        if mex.get(f, 0) < MIN_MEXICAN or f not in gaz or not share[f] > 0:
            continue
        st_, name = gaz[f]
        rows.append(dict(iso3="USA", place_type="admin2", place_name=f"{st_}/{strip_suffix(name)}",
                         from_group="mix.mestizo_mex", to_mix=fmt(I.loc[f]), share_of_from=f"{min(share[f], 0.5):.4f}",
                         source=CITE, url=URL, year="2023", confidence="low",
                         note=f"{TAG}: {name}, {st_}; {tot[f]:,.0f} Indigenous Mexican-born of {mex[f]:,.0f} Mexican-origin"))
        covered_I += tot[f]; covered_mex += mex[f]
    rest_mix = I.drop(index=[f for f in I.index if mex.get(f, 0) >= MIN_MEXICAN and f in gaz]).sum()
    rest_share = (st["total"] - covered_I) / max(st["mexican"] - covered_mex, 1)
    rows.append(dict(iso3="USA", place_type="*", place_name="*", from_group="mix.mestizo_mex", to_mix=fmt(rest_mix),
                     share_of_from=f"{rest_share:.4f}", source=CITE, url=URL, year="2023", confidence="low",
                     note=f"{TAG}: counties with fewer than {MIN_MEXICAN:,} Mexican Americans"))
    # merge counties whose geoBoundaries names collide (a row naming one would take the other)
    seen = collections.Counter(r["place_name"] for r in rows if r["place_type"] == "admin2")
    dup = {n for n, c in seen.items() if c > 1}
    if dup:
        print("dropping duplicate names (the larger county keeps its row):", sorted(dup))
        kept, used = [], set()
        for r in rows:
            if r["place_name"] in dup and r["place_name"] in used:
                continue
            used.add(r["place_name"]); kept.append(r)
        rows = kept
    if a.usa_adm2:
        names = {f["properties"]["shapeName"] for f in json.loads(a.usa_adm2.read_text())["features"]}
        bad = [r["place_name"] for r in rows if r["place_type"] == "admin2" and r["place_name"].split("/", 1)[1] not in names]
        if bad:
            print(f"dropping {len(bad)} county names not in geoBoundaries USA ADM2: {bad[:10]}")
            rows = [r for r in rows if r["place_name"] not in bad]
    print(f"{len(rows) - 1} county rows; rest of country {rest_share:.4f}")
    if a.write:
        with OUT.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS)
            w.writeheader()
            w.writerows(rows)
        print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
