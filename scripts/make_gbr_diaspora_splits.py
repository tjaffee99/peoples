"""United Kingdom: the US and Canada splits of D-052 to D-057 by county and unitary authority (D-058).

In England and Wales, "Indian or British Indian" and "Pakistani or British Pakistani" answers took one
national mix everywhere (main language; Ballard's Mirpur estimate), and "Nigerian", "Ghanaian" and
"Ethiopian" took the whole origin country's ethnic mix (Hausa and Fulani included). Here the GBR
overrides keep all five as their unspecified leaves and convert rows
(taxonomy/overlays/convert_gbr_diaspora.csv) split them per upper-tier local authority (UTLA, admin2:
the geoBoundaries ADM2 polygons), with the Census 2021 bulk tables by UTLA (TS024 main language,
TS012 country of birth, TS022 detailed ethnic group) and Meta's Social Connectedness Index (SCI)
between the UK's GADM-2 areas (Greater London is one) and the origin countries' regions.

- Indian: as D-057. Main-language speakers of each Indian language per UTLA, less the speakers fitted
  to people born in Pakistan, Bangladesh and Sri Lanka (non-negative least squares across UTLAs), give
  the UTLA's shares; PRIOR pseudo-speakers of England and Wales's netted mix smooth small places, and
  "other" keeps its national share. Kenya- and Uganda-born speakers (East African Asians) are not
  netted: they answered "Indian".
- Pakistani: D-055 (2023 census divisions x SCI, Pashtun and Sindhi divisions scaled by the US
  factors). Ties alone give England and Wales about 19 % Pahari-Pothwari, because Pakistan's census
  counts Pothwari speakers around Jhelum and Rawalpindi as Punjabi, so the Azad Kashmir weight is
  scaled until the national share is Ballard's 60 % (the row this replaces; JUDGEMENT). Then a Pahari tilt: the Pahari-Pothwari share moves with the UTLA's "Pakistani Pahari
  (with Mirpuri and Potwari)" main-language speakers per Pakistan-born person, relative to England
  and Wales (clipped to 1/3..3).
- Nigerian, Ghanaian, Ethiopian: D-054 (Afrobarometer states, Ghana 2021 and Ethiopia 2007 census
  regions, weighted by population x SCI); Nigeria's northern factor is the one fitted to US data.
  Weights: Nigeria- and Ghana-born; Ethiopian ethnic group (no Ethiopia-born count by UTLA).
- Mexican: D-053, the Indigenous share of migrants from the municipios the area is tied to.

Scotland and Northern Ireland get the rest-of-UK rows. Filipino answers keep the Philippines' own
mix: the PSA province workbook needs a manual download and the census has only Tagalog.

Inputs (not committed): --bulk (folder with the Nomis Census 2021 bulk zips census2021-ts012.zip,
-ts022.zip, -ts024.zip), --gbr-adm2 (geoBoundaries gbOpen GBR ADM2 GeoJSON), --gadm-gbr
(gadm41_GBR_2.json.zip), --sci (SCI rows with friend country GB for ET, GH, MX, NG, PK), plus the
D-054/D-055 inputs (--afb, --gha, --t11, --gadm-pak) and for Mexico --inegi and --gadm-inegi.
"""
from __future__ import annotations

import argparse
import collections
import csv
import io
import json
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_can_diaspora_splits as C  # noqa: E402
import make_us_diaspora_origins as D  # noqa: E402
import make_us_pakistani_origins as P  # noqa: E402

ROOT = D.ROOT
OUT = ROOT / "taxonomy" / "overlays" / "convert_gbr_diaspora.csv"
TAG = "D-058"
PRIOR = 300
MIN_ORIGIN = 1000          # Indian rows
MIN_BORN = 300             # SCI-based rows
BULK = "https://www.nomisweb.co.uk/sources/census_2021_bulk"
RENAME = {"North Northamptonshire": "Northamptonshire", "West Northamptonshire": "Northamptonshire",
          "Rhondda Cynon Taff": "Rhondda Cynon Taf"}
IND_LANG = {"Panjabi": "sas.punjabi", "Gujarati": "sas.gujarati", "Hindi": "sas.hindi", "Tamil": "dsa.tamil",
            "Malayalam": "dsa.malayali", "Telugu": "dsa.telugu", "Marathi": "sas.marathi", "Urdu": "sas.urdu",
            "Bengali (with Sylheti and Chatgaya)": "sas.bengali"}
AJK = "PAK.1.1_1"          # Azad Jammu and Kashmir in the SCI (D-055)
MIRPURI = 0.60             # Ballard (2003): about 60 % of British Pakistanis from Mirpur and the Pothohar plateau
PAHARI = "Pakistani Pahari (with Mirpuri and Potwari)"
BORN = {"IND": "India", "PAK": "Pakistan", "BGD": "Bangladesh", "LKA": "Sri Lanka", "NGA": "Nigeria", "GHA": "Ghana"}
ORIGIN = {"IND": "Indian or British Indian", "PAK": "Pakistani or British Pakistani", "NGA": "Nigerian",
          "GHA": "Ghanaian", "ETH": "Ethiopian", "MEX": "Mexican"}
# The GBR <- IND row this replaces (ONS TS024 main language, England and Wales), kept so reruns are stable
IND_NATIONAL = pd.Series({"sas.gujarati": 0.2938, "sas.punjabi": 0.2937, "dsa.malayali": 0.1011, "dsa.tamil": 0.0877,
                          "sas.hindi": 0.0797, "dsa.telugu": 0.0486, "sas.urdu": 0.0294, "sas.bengali": 0.0248,
                          "sas.other": 0.0241, "sas.marathi": 0.0171})


def bulk(folder: Path, table: str) -> pd.DataFrame:
    """UTLA rows of a Nomis bulk table, columns named by their last label part."""
    with zipfile.ZipFile(folder / f"census2021-{table}.zip") as z:
        d = pd.read_csv(io.TextIOWrapper(z.open(f"census2021-{table}-utla.csv"), encoding="utf-8-sig"))
    d = d.set_index("geography code")
    names = d.pop("geography")
    d = d.drop(columns=["date"])
    d.columns = [c.split(";")[0].split(":")[-1].strip() if table != "ts022" else c for c in d.columns]
    d.attrs["names"] = names
    return d


def table(folder: Path) -> pd.DataFrame:
    lang = bulk(folder, "ts024")
    born = bulk(folder, "ts012")
    eth = bulk(folder, "ts022")
    T = pd.DataFrame(index=lang.index)
    T["pop3"] = lang.iloc[:, 0]
    for k in list(IND_LANG) + [PAHARI, "Yoruba", "Igbo", "Akan", "Amharic"]:
        T[k] = lang[k]
    for iso, k in BORN.items():
        T["born_" + iso] = born[[c for c in born.columns if c == k]].sum(axis=1)
    for iso, k in ORIGIN.items():
        T["origin_" + iso] = eth[[c for c in eth.columns if c.endswith(": " + k)]].sum(axis=1)
    T["name"] = lang.attrs["names"].map(lambda n: RENAME.get(n, n))
    return T


def places(T: pd.DataFrame, adm2: Path, gadm_gbr: Path) -> tuple[pd.DataFrame, dict]:
    """Sum UTLAs onto geoBoundaries ADM2 names; GADM-2 area of each (representative point)."""
    import geopandas as gpd
    g = gpd.read_file(adm2)
    with zipfile.ZipFile(gadm_gbr) as z:
        ga = gpd.read_file(io.BytesIO(z.read(z.namelist()[0])))
    have = set(g.shapeName)
    miss = sorted(set(T.name) - have)
    if miss:
        raise SystemExit(f"UTLA names not in geoBoundaries GBR ADM2: {miss}")
    T2 = T.groupby("name").sum(numeric_only=True)
    p = g[g.shapeName.isin(T2.index)].copy()
    p["geometry"] = p.representative_point()
    j = gpd.sjoin(p.to_crs(ga.crs), ga[["GID_2", "geometry"]], how="left")
    return T2, dict(zip(j.shapeName, j.GID_2))


def row(place, frm, mix, share, cite, year, conf, note):
    pt = "*" if place == "*" else "admin2"
    return dict(iso3="GBR", place_type=pt, place_name=place, lon="", lat="", radius_km="", from_group=frm, to_mix=mix,
                share_of_from=share, source=cite, url=BULK if "SCI" not in cite else D.SCI_URL, year=year,
                confidence=conf, note=f"{TAG}: {note}")


def indian(T: pd.DataFrame) -> list[dict]:
    nat = IND_NATIONAL / IND_NATIONAL.sum()
    X = T[["born_IND", "born_PAK", "born_BGD", "born_LKA"]]
    S = pd.DataFrame({g: T[k] * C.nnls_share(X, T[k], "born_IND")[0] for k, g in IND_LANG.items()})
    read = list(S.columns)
    nshare = S.sum() / S.values.sum()
    nat_read = nat[read].sum()
    cite = ("ONS Census 2021 TS024 main language by UTLA: Indian languages, less the speakers fitted to people born in "
            f"Pakistan, Bangladesh and Sri Lanka (TS012; least squares across UTLAs); {PRIOR} pseudo-speakers of England "
            "and Wales's netted mix")
    out, used = [], set()
    for p in T.index[T.origin_IND >= MIN_ORIGIN].sort_values(key=lambda i: -T.loc[i, "origin_IND"]):
        m = nat.copy()
        m[read] = nat_read * (S.loc[p] + PRIOR * nshare) / (S.loc[p].sum() + PRIOR)
        out.append(row(p, "sas.indian_unspecified", C.fmt(m), "1", cite, "2021", "medium",
                       f"{p}; {T.loc[p, 'origin_IND']:,.0f} Indian (TS022)"))
        used.add(p)
    rest = S.drop(index=list(used)).sum()
    m = nat.copy()
    m[read] = nat_read * (rest + PRIOR * nshare) / (rest.sum() + PRIOR)
    out.append(row("*", "sas.indian_unspecified", C.fmt(m), "1", cite, "2021", "medium",
                   "rest of the UK (smaller areas; Scotland and Northern Ireland)"))
    print(f"IND {len(out) - 1} rows; England and Wales (netted):", {k.split(".")[1]: round(float(v), 3) for k, v in nshare.items()})
    return out


def tilt(m: pd.Series, g: str, k: float) -> pd.Series:
    s = m.get(g, 0.0)
    if not 0 < s < 1:
        return m
    s2 = s * k / (s * k + 1 - s)
    out = m * (1 - s2) / (1 - s)
    out[g] = s2
    return out


def per_area(M: pd.DataFrame, gid: dict, idx) -> pd.DataFrame:
    keep = [p for p in idx if gid.get(p) in M.index]
    return pd.DataFrame(M.loc[[gid[p] for p in keep]].values, index=keep, columns=M.columns)


def split_rows(frm, Mc, w, cite, year, what):
    w = w.reindex(Mc.index).fillna(0)
    out, used = [], []
    for p in w[w >= MIN_BORN].sort_values(ascending=False).index:
        if C.fmt(Mc.loc[p]):
            out.append(row(p, frm, C.fmt(Mc.loc[p]), "1", cite, year, "low", f"{p}; {w[p]:,.0f} {what}"))
            used.append(p)
    rest = Mc.drop(index=used).mul(w.drop(index=used), axis=0).sum()
    out.append(row("*", frm, C.fmt(rest), "1", cite, year, "low",
                   f"areas with fewer than {MIN_BORN} {what}, Scotland and Northern Ireland (weighted mix)"))
    nat = Mc.mul(w, axis=0).sum()
    return out, nat / nat.sum()


def main():
    sys.path.insert(0, str(ROOT))
    ap = argparse.ArgumentParser()
    for a in ("bulk", "gbr-adm2", "gadm-gbr", "sci", "gha", "t11", "gadm-pak", "inegi", "gadm-inegi"):
        ap.add_argument(f"--{a}", type=Path, required=True)
    ap.add_argument("--afb", type=Path, nargs="+", required=True)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    leaf = D.leaves()
    T, gid = places(table(a.bulk), a.gbr_adm2, a.gadm_gbr)
    print(f"{len(T)} areas; GADM-2 areas used {len(set(gid.values()))}")
    ident = lambda x: x
    out, nat = [], {}
    out += indian(T)

    sciopt = "Ties: Meta Social Connectedness Index (GADM-2 areas of the UK; Greater London is one)"
    rn = {}
    for iso in ("NGA", "GHA", "ETH"):
        with (D.DATA / f"gadm41_{iso}_1_names.tsv").open() as f:
            rn[iso] = dict(csv.reader(f, delimiter="\t"))
    mix, pop, zone = D.nigeria(a.afb, leaf)
    reg = {g: D.norm(n).upper().replace("FEDERALCAPITALTERRITORY", "FCT") for g, n in rn["NGA"].items()}
    sci = D.sci_regions(a.sci, "NG", ident, lambda x: reg.get(".".join(x.split(".")[:2]) + "_1"), "GB")
    M = D.county_mixes(sci, mix, pop, {s: C.NGA_NORTH for s, z in zone.items() if z in ("NW", "NE")})
    r, nat["NGA"] = split_rows("waf.nigerian_unspecified", per_area(M, gid, T.index), T.born_NGA,
                               f"Afrobarometer Nigeria R8/R9 by state (D-054, northern factor {C.NGA_NORTH} from US data). "
                               f"{sciopt}. Weights: Census 2021 Nigeria-born (TS012)", "2022", "Nigeria-born")
    out += r
    mix, pop = D.ghana(a.gha)
    reg = {g: D.norm(n) for g, n in rn["GHA"].items()}
    sci = D.sci_regions(a.sci, "GH", ident, lambda x: reg.get(x.split(".")[0] + "_2"), "GB")
    r, nat["GHA"] = split_rows("waf.ghanaian_unspecified", per_area(D.county_mixes(sci, mix, pop), gid, T.index), T.born_GHA,
                               f"Ghana 2021 census by region (D-054). {sciopt}. Weights: Census 2021 Ghana-born (TS012)",
                               "2021", "Ghana-born")
    out += r
    mix, pop = D.ethiopia(D.DATA / "eth_regions_2007.csv")
    reg = {g: D.ETH_GADM.get(D.norm(n), D.norm(n)) for g, n in rn["ETH"].items()}
    sci = D.sci_regions(a.sci, "ET", ident, lambda x: reg.get(".".join(x.split(".")[:2]) + "_1"), "GB")
    r, nat["ETH"] = split_rows("horn.ethiopian_unspecified", per_area(D.county_mixes(sci, mix, pop), gid, T.index),
                               T.origin_ETH, f"CSA 2007 census by region (D-054). {sciopt}. Weights: Census 2021 "
                               "Ethiopian ethnic group (TS022)", "2007", "Ethiopian")
    out += r

    # Pakistan (D-055) with a Pahari tilt
    d11, langs = P.table11(a.t11)
    div = P.divisions(d11, a.gadm_pak)
    mix, pop = P.division_mixes(d11, langs, div)
    sci = D.sci_regions(a.sci, "PK", ident, lambda x: x if x in mix else None, "GB")
    major = {g: {r_ for r_, m in mix.items() if m.get(g, 0) / sum(m.values()) > 0.5} for g in C.PAK_FACTOR}
    fac = {r_: C.PAK_FACTOR[g] for g in C.PAK_FACTOR for r_ in major[g]}
    b = T.born_PAK

    have = [p for p in T.index if b[p] >= MIN_BORN]
    ratio = T.loc[have, PAHARI].sum() / b[have].sum()
    k = {p: float(np.clip(T.loc[p, PAHARI] / b[p] / ratio, 1 / P.CLIP, P.CLIP)) for p in have}

    def pahari_share(f):
        Mc = per_area(D.county_mixes(sci, mix, pop, {**fac, AJK: f}), gid, T.index)
        for p in Mc.index.intersection(have):
            Mc.loc[p] = tilt(Mc.loc[p], "sas.pahari_pothwari", k[p])
        t = Mc.mul(b.reindex(Mc.index), axis=0).sum()
        return Mc, t["sas.pahari_pothwari"] / t.sum()
    lo, hi = 1.0, 100.0
    for _ in range(40):
        mid = (lo * hi) ** 0.5
        lo, hi = (mid, hi) if pahari_share(mid)[1] < MIRPURI else (lo, mid)
    Mc, _ = pahari_share(lo)
    print(f"PAK Pahari-Pothwari {pahari_share(1.0)[1]:.3f} from ties and tilt alone; Azad Kashmir factor {lo:.2f} "
          f"for {MIRPURI}; Pahari main language per Pakistan-born {ratio:.3f} ({len(have)} areas)")
    r, nat["PAK"] = split_rows("sas.pakistani_unspecified", Mc, b,
                               "PBS 2023 census Table 11 by division (D-055; Pashtun and Sindhi factors from US data); "
                               f"{sciopt}; Azad Kashmir weight x {lo:.2f} so England and Wales is {MIRPURI:.0%} "
                               "Pahari-Pothwari (Ballard 2003, the GBR <- PAK row this replaces; JUDGEMENT); Pahari tilt: Census 2021 TS024 Pakistani Pahari main language per Pakistan-born "
                               "person (TS012). Weights: Census 2021 Pakistan-born", "2023", "Pakistan-born")
    out += r

    # Mexico (D-053); share = the Indigenous share of migrants from the tied municipios
    agg = json.loads(a.inegi.read_text())
    xw = {}
    with (ROOT / "sources" / "MEX" / "crosswalk.csv").open(encoding="utf-8") as f:
        for r_ in csv.DictReader(f):
            if r_["source_code"].startswith("LANG|"):
                xw[r_["source_code"][5:]] = r_["group_id"]
    g2i = dict(csv.reader(a.gadm_inegi.open()))
    comp = {m: collections.Counter() for m in agg["pop"]}
    for m, c in agg["spk"].items():
        c = json.loads(c.replace("'", '"')) if isinstance(c, str) else c
        for k, v in c.items():
            comp[m][xw.get(k, "ind.mexican_indigenous_unspecified")] += float(v) / float(agg["pop"][m]) * C.MEX_SCALE
    E = pd.Series({k: float(v) for k, v in agg["emi"].items()})
    sci = D.sci_regions(a.sci, "MX", ident, lambda x: g2i.get(x), "GB")
    sci = sci[sci.r.isin(E.index)].copy()
    base = sci.groupby("r").sci.mean()
    sci["w"] = sci.r.map(E) * sci.sci / sci.r.map(base)
    sci["w"] /= sci.groupby("fips").w.transform("sum")
    cm = pd.DataFrame([(m, g, v) for m, c in comp.items() for g, v in c.items()], columns=["r", "g", "s"])
    j = sci.merge(cm, on="r")
    j["x"] = j.w * j.s
    G = per_area(j.groupby(["fips", "g"]).x.sum().unstack(fill_value=0.0), gid, T.index)
    den = T.origin_MEX.reindex(G.index).fillna(0)
    cite = (f"INEGI 2020 municipal speaker shares x {C.MEX_SCALE} (D-053), weighted by US emigrants x SCI lift. {sciopt}. "
            "Share: the Indigenous share of migrants from the tied municipios")
    used = []
    for p in den[den >= MIN_BORN].sort_values(ascending=False).index:
        out.append(row(p, "mix.mestizo_mex", C.fmt(G.loc[p]), f"{min(G.loc[p].sum(), 0.9):.4f}", cite, "2020", "low",
                       f"{p}; {den[p]:,.0f} Mexican (TS022)"))
        used.append(p)
    R = G.drop(index=used).mul(den.drop(index=used), axis=0).sum()
    out.append(row("*", "mix.mestizo_mex", C.fmt(R), f"{min(R.sum() / den.drop(index=used).sum(), 0.9):.4f}", cite, "2020",
                   "low", f"areas with fewer than {MIN_BORN} Mexican"))
    print(f"MEX Indigenous share {G.mul(den, axis=0).values.sum() / den.sum():.3f} of {den.sum():,.0f} Mexican")

    bad = {g.split(":")[0] for r_ in out for g in r_["to_mix"].split("|")} - leaf
    if bad:
        raise SystemExit(f"not leaves: {bad}")
    for iso, m in nat.items():
        print(iso, "E&W:", ", ".join(f"{g.split('.')[-1]} {v:.3f}" for g, v in m.sort_values(ascending=False).head(7).items()))
    print("rows:", dict(collections.Counter(r_["from_group"] for r_ in out)))
    if not a.write:
        return
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=D.FIELDS)
        w.writeheader()
        w.writerows(out)
    holders = {"IND": "sas.indian_unspecified", "PAK": "sas.pakistani_unspecified", "NGA": "waf.nigerian_unspecified",
               "GHA": "waf.ghanaian_unspecified", "ETH": "horn.ethiopian_unspecified"}
    raw = D.DIASPORA.read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    rd = csv.DictReader(io.StringIO(raw, newline=""))
    keep = [r_ for r_ in rd if not (r_["destination_iso3"] == "GBR" and r_["origin_iso3"] in holders)]
    for iso, g in holders.items():
        keep.append(dict(destination_iso3="GBR", origin_iso3=iso, group_id=g, share="1",
                         source_citation=f"{TAG}: kept as {g} and split by local authority in taxonomy/overlays/convert_gbr_diaspora.csv",
                         note=f"{TAG}: placeholder; the convert rows give the mix"))
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=rd.fieldnames, lineterminator=nl)
    w.writeheader()
    w.writerows(keep)
    D.DIASPORA.write_bytes(buf.getvalue().encode("utf-8"))
    print(f"wrote {OUT.relative_to(ROOT)} ({len(out)} rows) and GBR overrides for {', '.join(holders)}")


if __name__ == "__main__":
    main()
