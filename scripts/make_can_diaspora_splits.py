"""Canada: the US splits of D-052 to D-055 by census subdivision (D-057).

Canadian answers of "Indian (India)", "Filipino", "Pakistani", "Nigerian", "Ghanaian", "Ethiopian" and
"Lebanese" took one national mix everywhere, and "Mexican" and "Guatemalan" all became Mestizo and
Ladino. Here the CAN overrides keep the first six as their unspecified leaves and convert rows
(taxonomy/overlays/convert_can_diaspora.csv) split them per census subdivision (CSD, admin3: the
geoBoundaries ADM3 polygons), with the 2021 Census Profile by CSD (mother tongue single responses,
place of birth of immigrants, ethnic origin) and Meta's Social Connectedness Index (SCI) between
Canada's census divisions (GADM-2) and the origin countries' regions.

- Indian: the D-052 language multiplier. Speakers of each Indian language per CSD, less the part of
  that language spoken by people born in Pakistan, Sri Lanka and Bangladesh (non-negative least
  squares of each language on the four birthplaces across CSDs), scale the national CAN <- IND mix
  (mother tongue, Canada); PRIOR pseudo-speakers of the national mix smooth small places.
- Filipino: the shares of Tagalog, Ilocano, Cebuano, Hiligaynon, Kapampangan and Bikol mother tongue
  in the CSD (smoothed toward Canada's), replacing the US proxy the CAN <- PHL row used.
- Nigerian, Ghanaian, Ethiopian: D-054 (Afrobarometer states, Ghana 2021 and Ethiopia 2007 census
  regions, weighted by population x SCI); Nigeria's northern factor is the one fitted to US data.
- Pakistani: D-055 (2023 census divisions x SCI, Pashtun and Sindhi divisions scaled by the US
  factors), then the Urdu tilt with Canada's Urdu mother tongue per Pakistan-born person.
- Lebanese: D-054's Lebanon rows; share = Lebanon-born / Lebanese origin.
- Mexican, Guatemalan: like D-053 and D-054, a share of Mestizo and Ladino becomes the Indigenous
  peoples of the municipios the CSD's census division is tied to. Mexico: municipal speaker shares
  (INEGI 2020) x 1.36 (emigrant households, D-053), weighted by US emigrants x SCI lift; share =
  that x Mexico-born / Mexican origin. Guatemala: INE 2018 municipios x population x SCI; Canada
  publishes no Guatemala-born count by CSD, so share = Indigenous share x 0.63, the born/origin
  ratio of Guatemalan Americans (JUDGEMENT).

Inputs (not committed): --csd (Census Profile 2021 CSD rows cut to the characteristics in CHARS:
code,name,characteristic id,count; from the Borealis CSD files, doi:10.5683/SP3/V8OZ4R), --can-adm3 and --can-adm1 (geoBoundaries
gbOpen CAN ADM3, ADM1 GeoJSON), --gadm-can (gadm41_CAN_2.json.zip), --sci (SCI rows with friend
country CA for ET, GH, GT, LB, MX, NG, PK), plus the D-054/D-055 inputs (--afb, --gha, --t11,
--gadm-pak, --gadm-gtm) and for Mexico --inegi (municipal aggregates: pop, spk, emi, emil) and
--gadm-inegi (GADM MEX GID_2 -> INEGI code).
"""
from __future__ import annotations

import argparse
import collections
import csv
import io
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_us_diaspora_origins as D  # noqa: E402
import make_us_pakistani_origins as P  # noqa: E402

ROOT = D.ROOT
OUT = ROOT / "taxonomy" / "overlays" / "convert_can_diaspora.csv"
TAG = "D-057"
PRIOR = 300
MIN_ORIGIN = 1000          # Indian, Filipino rows
MIN_BORN = 300             # SCI-based rows (born or origin count)
NGA_NORTH = 0.013          # D-054, fitted to US data
PAK_FACTOR = {"iac.pashtun": 0.863, "sas.sindhi": 0.262}   # D-055, fitted to US data
MEX_SCALE = 1.36           # D-053
GTM_BORN_SHARE = 0.63      # Guatemalan-born / Guatemalan origin, ACS 2019-2023 (US)
PROFILE = "https://www12.statcan.gc.ca/census-recensement/2021/dp-pd/prof/index.cfm"
PROV = {"10": "Newfoundland and Labrador", "11": "Prince Edward Island", "12": "Nova Scotia", "13": "New Brunswick",
        "24": "Quebec", "35": "Ontario", "46": "Manitoba", "47": "Saskatchewan", "48": "Alberta", "59": "British Columbia",
        "60": "Yukon", "61": "Northwest Territories", "62": "Nunavut"}
IND_LANG = {621: "sas.punjabi", 611: "sas.gujarati", 612: "sas.hindi", 550: "dsa.malayali", 551: "dsa.tamil",
            552: "dsa.telugu", 610: "sas.bengali", 616: "sas.marathi", 625: "sas.urdu", 549: "dsa.kannadiga",
            615: "sas.konkani", 619: "sas.odia", 623: "sas.sindhi"}
PHL_LANG = {537: "aun.tagalog", 527: "aun.ilocano", 524: "aun.cebuano", 526: "aun.hiligaynon", 535: "aun.kapampangan",
            522: "aun.bikol"}
BORN = {"IND": 1599, "PAK": 1600, "LKA": 1601, "BGD": 1598, "PHL": 1596, "ETH": 1579, "NGA": 1581, "LBN": 1589, "MEX": 1552}
ORIGIN = {"IND": 1707, "PHL": 1713, "PAK": 1728, "LBN": 1740, "MEX": 1750, "NGA": 1784, "ETH": 1805, "GHA": 1825, "GTM": 1838}
URDU, PASHTO = 625, 631


def profile(path: Path) -> tuple[pd.DataFrame, dict]:
    v, names = collections.defaultdict(dict), {}
    with path.open(encoding="utf-8") as f:
        for code, name, ch, x in csv.reader(f):
            try:
                v[code][int(ch)] = float(x)
            except ValueError:
                pass
            names[code] = name.rsplit(", ", 1)[0]
    return pd.DataFrame(v).T.fillna(0.0), names


def gb_name(name: str, have: set) -> str | None:
    """The geoBoundaries ADM3 shapeName for a CSD name: its UTF-8 bytes read as Latin-1 (as stored),
    cut to 29 characters and '*' when longer than 30."""
    m = name.encode("utf-8").decode("latin-1")
    for cand in (m, m[:29] + "*", m[:30]):
        if cand in have:
            return cand
    return None


def places(names: dict, adm3: Path, adm1: Path, gadm_can: Path) -> tuple[dict, dict]:
    """CSD code -> 'Province/shapeName' and CSD code -> GADM CAN GID_2 (census division), by the
    ADM3 polygon's representative point."""
    import geopandas as gpd
    g3 = gpd.read_file(adm3)
    g1 = gpd.read_file(adm1).rename(columns={"shapeName": "prov"})
    import zipfile
    with zipfile.ZipFile(gadm_can) as z:
        g2 = gpd.read_file(io.BytesIO(z.read(z.namelist()[0])))
    pt = g3.copy()
    pt["geometry"] = g3.geometry.representative_point()
    pt = gpd.sjoin(pt, g1[["prov", "geometry"]], predicate="within").drop(columns="index_right")
    pt = gpd.sjoin(pt, g2[["GID_2", "geometry"]].to_crs(pt.crs), predicate="within")
    key = {}
    for r in pt.itertuples():
        key.setdefault((r.prov, r.shapeName), []).append(r.GID_2)
    have = {n for _, n in key}
    label, cd = {}, {}
    for code, name in names.items():
        p = PROV[code[:2]]
        n = gb_name(name, have)
        if n and key.get((p, n)):                        # names repeating inside a province select all of them
            label[code] = f"{p}/{n}"
            cd[code] = key[(p, n)][0]
    return label, cd


def by_place(T: pd.DataFrame, label: dict, cd: dict) -> tuple[pd.DataFrame, dict, dict]:
    """Sum CSDs that share a place name (Hamilton city and township, Langley city and district): the
    row covers every polygon of that name, so it gets their combined counts; its census division is
    the largest one's."""
    t = T.loc[[c for c in T.index if c in label]]
    lab = pd.Series({c: label[c] for c in t.index})
    big = t[1].groupby(lab).idxmax()
    T2 = t.groupby(lab).sum()
    return T2, {l: l for l in T2.index}, {l: cd[big[l]] for l in T2.index}


def row(place, frm, mix, share, cite, year, conf, note):
    pt = "*" if place == "*" else "admin3"
    return dict(iso3="CAN", place_type=pt, place_name=place, lon="", lat="", radius_km="", from_group=frm, to_mix=mix,
                share_of_from=share, source=cite, url=PROFILE if "SCI" not in cite else D.SCI_URL, year=year,
                confidence=conf, note=f"{TAG}: {note}")


def fmt(m: pd.Series) -> str:
    m = m[m >= 0.005]
    return "|".join(f"{g}:{v / m.sum():.4f}" for g, v in m.sort_values(ascending=False).items())


def nnls_share(X: pd.DataFrame, y: pd.Series, own: str) -> tuple[pd.Series, dict]:
    """Fraction of y in each row left to column `own` after taking away the other columns' fitted
    speakers (non-negative least squares across rows), as D-052 subtracts Nepali and Bangladeshi."""
    from scipy.optimize import nnls
    coef, _ = nnls(X.values, y.values)
    j = list(X.columns).index(own)
    others = X.values @ np.where(np.arange(len(coef)) == j, 0.0, coef)
    left = (y.values - others).clip(min=0)
    return pd.Series(np.where(y.values > 0, left / np.where(y.values > 0, y.values, 1), 1.0), index=X.index), dict(zip(X.columns, coef))


# The CAN <- IND row this replaces (Census 2021 mother tongue, Canada), kept here so reruns are stable
IND_NATIONAL = pd.Series({"sas.punjabi": 0.4285, "sas.gujarati": 0.1663, "sas.hindi": 0.1306, "dsa.malayali": 0.0616,
                          "dsa.tamil": 0.0522, "sas.indo_fijian": 0.0435, "dsa.telugu": 0.0342, "sas.urdu": 0.0268,
                          "sas.bengali": 0.0249, "sas.marathi": 0.0161, "dsa.kannadiga": 0.0071, "sas.konkani": 0.0039,
                          "sas.sindhi": 0.0023, "sas.odia": 0.0020})


# --- language-based splits ------------------------------------------------------------------------

def indian(T: pd.DataFrame, label: dict, nat: pd.Series) -> list[dict]:
    X = T[[BORN["IND"], BORN["PAK"], BORN["LKA"], BORN["BGD"]]].rename(columns=str)
    speak = {}
    coefs = {}
    for ch, g in IND_LANG.items():
        f, coefs[g] = nnls_share(X, T[ch], str(BORN["IND"]))
        speak[g] = T[ch] * f
    S = pd.DataFrame(speak)
    read = [g for g in S.columns if g in nat.index]
    natR = S[read].sum()
    nshare = natR / natR.sum()
    nat_read = nat[read].sum()
    cite = ("Statistics Canada, Census 2021 Profile by census subdivision: mother tongue (single responses) of Indian "
            "languages, less the speakers fitted to people born in Pakistan, Sri Lanka and Bangladesh (least squares across "
            f"CSDs); {PRIOR} pseudo-speakers of Canada's netted mix")
    out, used = [], set()
    for code in T.index[(T[ORIGIN["IND"]] >= MIN_ORIGIN)].sort_values(key=lambda i: -T.loc[i, ORIGIN["IND"]]):
        if code not in label:
            continue
        loc = (S.loc[code, read] + PRIOR * nshare) / (S.loc[code, read].sum() + PRIOR)
        m = nat.copy()
        m[read] = nat_read * loc
        out.append(row(label[code], "sas.indian_unspecified", fmt(m), "1", cite, "2021", "medium",
                       f"{label[code]}; {T.loc[code, ORIGIN['IND']]:,.0f} Indian origin"))
        used.add(code)
    rest = S.drop(index=list(used))[read].sum()
    m = nat.copy()
    m[read] = nat_read * ((rest + PRIOR * nshare) / (rest.sum() + PRIOR))
    out.append(row("*", "sas.indian_unspecified", fmt(m), "1", cite, "2021", "medium", "rest of Canada"))
    print(f"IND {len(out) - 1} CSD rows; Canada (netted):", {k.split(".")[1]: round(float(v), 3) for k, v in nshare.items()})
    return out


def filipino(T: pd.DataFrame, label: dict) -> tuple[list[dict], pd.Series]:
    S = T[list(PHL_LANG)].rename(columns=PHL_LANG)
    nat = S.sum() / S.values.sum()
    cite = ("Statistics Canada, Census 2021 Profile by census subdivision: mother tongue (single responses) Tagalog, "
            f"Ilocano, Cebuano, Hiligaynon, Kapampangan, Bikol; {PRIOR} pseudo-speakers of Canada's mix")
    out, used = [], set()
    for code in T.index[T[ORIGIN["PHL"]] >= MIN_ORIGIN].sort_values(key=lambda i: -T.loc[i, ORIGIN["PHL"]]):
        if code not in label:
            continue
        m = (S.loc[code] + PRIOR * nat) / (S.loc[code].sum() + PRIOR)
        out.append(row(label[code], "aun.filipino_unspecified", fmt(m), "1", cite, "2021", "medium",
                       f"{label[code]}; {T.loc[code, ORIGIN['PHL']]:,.0f} Filipino origin"))
        used.add(code)
    rest = S.drop(index=list(used)).sum()
    out.append(row("*", "aun.filipino_unspecified", fmt((rest + PRIOR * nat) / (rest.sum() + PRIOR)), "1", cite, "2021",
                   "medium", "rest of Canada"))
    print(f"PHL {len(out) - 1} CSD rows; Canada:", {k.split('.')[1]: round(v, 3) for k, v in nat.items()})
    return out, nat


# --- SCI-based splits -----------------------------------------------------------------------------

def per_csd(M: pd.DataFrame, cd: dict, codes) -> pd.DataFrame:
    """Census-division mixes given to each CSD."""
    idx = [c for c in codes if cd.get(c) in M.index]
    return pd.DataFrame(M.loc[[cd[c] for c in idx]].values, index=idx, columns=M.columns)


def split_rows(frm, Mc: pd.DataFrame, w: pd.Series, label: dict, cite: str, year: str, what: str) -> tuple[list, pd.Series]:
    w = w.reindex(Mc.index).fillna(0)
    out, used = [], []
    for code in w[w >= MIN_BORN].sort_values(ascending=False).index:
        if code in label and fmt(Mc.loc[code]):
            out.append(row(label[code], frm, fmt(Mc.loc[code]), "1", cite, year, "low", f"{label[code]}; {w[code]:,.0f} {what}"))
            used.append(code)
    rest = Mc.drop(index=used).mul(w.drop(index=used), axis=0).sum()
    out.append(row("*", frm, fmt(rest), "1", cite, year, "low", f"CSDs with fewer than {MIN_BORN} {what} (weighted mix)"))
    nat = Mc.mul(w, axis=0).sum()
    return out, nat / nat.sum()


def share_rows(frm, I: pd.DataFrame, denom: pd.Series, label: dict, cite: str, year: str, what: str) -> list:
    """Rows moving share_of_from = I.sum / denom of `frm` into I's mix (Mexico, Guatemala, Lebanon)."""
    out, used = [], []
    for code in denom[denom >= MIN_BORN].sort_values(ascending=False).index:
        if code in label and code in I.index and I.loc[code].sum() > 0 and fmt(I.loc[code]):
            sh = min(I.loc[code].sum() / denom[code], 0.9)
            out.append(row(label[code], frm, fmt(I.loc[code]), f"{sh:.4f}", cite, year, "low",
                           f"{label[code]}; {denom[code]:,.0f} {what}"))
            used.append(code)
    R = I.drop(index=[u for u in used if u in I.index])
    rd = denom.drop(index=used).sum()
    if R.values.sum() > 0 and rd > 0:
        out.append(row("*", frm, fmt(R.sum()), f"{min(R.values.sum() / rd, 0.9):.4f}", cite, year, "low",
                       f"CSDs with fewer than {MIN_BORN} {what}"))
    return out


def main():
    sys.path.insert(0, str(ROOT))
    ap = argparse.ArgumentParser()
    for a in ("csd", "can-adm3", "can-adm1", "gadm-can", "sci", "gha", "t11", "gadm-pak", "gadm-gtm", "inegi", "gadm-inegi"):
        ap.add_argument(f"--{a}", type=Path, required=True)
    ap.add_argument("--afb", type=Path, nargs="+", required=True)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    leaf = D.leaves()
    T, names = profile(a.csd)
    label, cd = places(names, a.can_adm3, a.can_adm1, a.gadm_can)
    print(f"{len(label)} of {len(names)} CSDs matched to geoBoundaries ADM3; population unmatched "
          f"{T.loc[[c for c in T.index if c not in label], 1].sum():,.0f}")
    T, label, cd = by_place(T, label, cd)
    ident = lambda x: x
    out, nat = [], {}

    out += indian(T, label, IND_NATIONAL / IND_NATIONAL.sum())
    r, nat["PHL"] = filipino(T, label)
    out += r

    sciopt = "Ties: Meta Social Connectedness Index (GADM-2 census divisions of Canada)"
    # Nigeria, Ghana, Ethiopia (D-054)
    rn = {}
    for iso in ("NGA", "GHA", "ETH"):
        with (D.DATA / f"gadm41_{iso}_1_names.tsv").open() as f:
            rn[iso] = dict(csv.reader(f, delimiter="\t"))
    mix, pop, zone = D.nigeria(a.afb, leaf)
    reg = {g: D.norm(n).upper().replace("FEDERALCAPITALTERRITORY", "FCT") for g, n in rn["NGA"].items()}
    sci = D.sci_regions(a.sci, "NG", ident, lambda x: reg.get(".".join(x.split(".")[:2]) + "_1"), "CA")
    M = D.county_mixes(sci, mix, pop, {s: NGA_NORTH for s, z in zone.items() if z in ("NW", "NE")})
    w = T[BORN["NGA"]]
    r, nat["NGA"] = split_rows("waf.nigerian_unspecified", per_csd(M, cd, T.index), w, label,
                               f"Afrobarometer Nigeria R8/R9 by state (D-054, northern factor {NGA_NORTH} from US data). {sciopt}. "
                               "Weights: Census 2021 Nigeria-born", "2022", "Nigeria-born")
    out += r
    mix, pop = D.ghana(a.gha)
    reg = {g: D.norm(n) for g, n in rn["GHA"].items()}
    sci = D.sci_regions(a.sci, "GH", ident, lambda x: reg.get(x.split(".")[0] + "_2"), "CA")
    r, nat["GHA"] = split_rows("waf.ghanaian_unspecified", per_csd(D.county_mixes(sci, mix, pop), cd, T.index), T[ORIGIN["GHA"]],
                               label, f"Ghana 2021 census by region (D-054). {sciopt}. Weights: Census 2021 Ghanaian origin",
                               "2021", "Ghanaian origin")
    out += r
    mix, pop = D.ethiopia(D.DATA / "eth_regions_2007.csv")
    reg = {g: D.ETH_GADM.get(D.norm(n), D.norm(n)) for g, n in rn["ETH"].items()}
    sci = D.sci_regions(a.sci, "ET", ident, lambda x: reg.get(".".join(x.split(".")[:2]) + "_1"), "CA")
    r, nat["ETH"] = split_rows("horn.ethiopian_unspecified", per_csd(D.county_mixes(sci, mix, pop), cd, T.index), T[BORN["ETH"]],
                               label, f"CSA 2007 census by region (D-054). {sciopt}. Weights: Census 2021 Ethiopia-born",
                               "2007", "Ethiopia-born")
    out += r

    # Pakistan (D-055) with Canada's Urdu
    d11, langs = P.table11(a.t11)
    div = P.divisions(d11, a.gadm_pak)
    mix, pop = P.division_mixes(d11, langs, div)
    sci = D.sci_regions(a.sci, "PK", ident, lambda x: x if x in mix else None, "CA")
    major = {g: {r_ for r_, m in mix.items() if m.get(g, 0) / sum(m.values()) > 0.5} for g in PAK_FACTOR}
    M = D.county_mixes(sci, mix, pop, {r_: PAK_FACTOR[g] for g in PAK_FACTOR for r_ in major[g]})
    Mc = per_csd(M, cd, T.index)
    fu, cu = nnls_share(T[[BORN["IND"], BORN["PAK"]]].rename(columns=str), T[URDU], str(BORN["PAK"]))
    urdu_pak = T[URDU] * fu
    b = T[BORN["PAK"]]
    have = [c for c in Mc.index if b[c] >= MIN_BORN]
    ratio = urdu_pak[have].sum() / b[have].sum()
    for c in have:
        Mc.loc[c] = P.tilt(Mc.loc[c], float(np.clip(urdu_pak[c] / b[c] / ratio, 1 / P.CLIP, P.CLIP)))
    print(f"PAK Urdu mother tongue per Pakistan-born {ratio:.2f} ({len(have)} CSDs)")
    r, nat["PAK"] = split_rows("sas.pakistani_unspecified", Mc, b, label,
                               "PBS 2023 census Table 11 by division (D-055; Pashtun and Sindhi factors from US data); "
                               f"{sciopt}; Urdu tilt: Census 2021 Urdu mother tongue per Pakistan-born person. "
                               "Weights: Census 2021 Pakistan-born", "2023", "Pakistan-born")
    out += r

    # Lebanon (D-054)
    mix, pop = D.lebanon(D.DATA / "lbn_cazas_voters_2022.csv")
    sci = D.sci_regions(a.sci, "LB", ident, lambda x: D.LBN_SCI.get(x), "CA")
    Lc = per_csd(D.county_mixes(sci, mix, pop), cd, T.index)
    I = Lc.mul(T[BORN["LBN"]].reindex(Lc.index).fillna(0), axis=0)
    out += share_rows("mena.lebanese.unspecified", I, T[ORIGIN["LBN"]], label,
                      f"2022 voter roll by caza and confession (D-054). {sciopt}. Share: Census 2021 Lebanon-born over "
                      "Lebanese origin", "2022", "Lebanese origin")

    # Mexico (D-053)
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
            comp[m][xw.get(k, "ind.mexican_indigenous_unspecified")] += float(v) / float(agg["pop"][m]) * MEX_SCALE
    E = pd.Series({k: float(v) for k, v in agg["emi"].items()})
    sci = D.sci_regions(a.sci, "MX", ident, lambda x: g2i.get(x), "CA")
    sci = sci[sci.r.isin(E.index)].copy()
    base = sci.groupby("r").sci.mean()
    sci["w"] = sci.r.map(E) * sci.sci / sci.r.map(base)
    sci["w"] /= sci.groupby("fips").w.transform("sum")
    cm = pd.DataFrame([(m, g, v) for m, c in comp.items() for g, v in c.items()], columns=["r", "g", "s"])
    j = sci.merge(cm, on="r")
    j["x"] = j.w * j.s
    G = per_csd(j.groupby(["fips", "g"]).x.sum().unstack(fill_value=0.0), cd, T.index)
    I = G.mul(T[BORN["MEX"]].reindex(G.index).fillna(0), axis=0)
    print(f"MEX Indigenous Mexico-born {I.values.sum():,.0f} of {T[BORN['MEX']].sum():,.0f}")
    out += share_rows("mix.mestizo_mex", I, T[ORIGIN["MEX"]], label,
                      f"INEGI 2020 municipal speaker shares x {MEX_SCALE} (D-053), weighted by US emigrants x SCI lift. {sciopt}. "
                      "Share: that x Census 2021 Mexico-born over Mexican origin", "2020", "Mexican origin")

    # Guatemala (D-054)
    mix, pop = D.guatemala(D.DATA / "gtm_municipios_2018.csv", leaf)
    g2m = D.match_gtm(D.gadm(a.gadm_gtm), mix.keys())
    s_ = D.sci_regions(a.sci, "GT", ident, lambda x: g2m.get(x), "CA")
    s_ = s_[s_.r.isin(mix)].copy()
    s_["w"] = s_.sci * s_.r.map(pop)
    s_["w"] /= s_.groupby("fips").w.transform("sum")
    mm = pd.DataFrame([(r_, g, v) for r_ in mix for g, v in mix[r_].items()], columns=["r", "g", "s"])
    j = s_.merge(mm, on="r")
    j["x"] = j.w * j.s
    G = per_csd(j.groupby(["fips", "g"]).x.sum().unstack(fill_value=0.0), cd, T.index)
    I = G.mul(T[ORIGIN["GTM"]].reindex(G.index).fillna(0) * GTM_BORN_SHARE, axis=0)
    out += share_rows("mix.ladino_gtm", I, T[ORIGIN["GTM"]], label,
                      f"INE Guatemala Censo 2018 by municipio (D-054). {sciopt}. Share: Indigenous share x {GTM_BORN_SHARE} "
                      "(born/origin ratio of Guatemalan Americans, JUDGEMENT)", "2018", "Guatemalan origin")

    bad = {g.split(":")[0] for r_ in out for g in r_["to_mix"].split("|")} - leaf
    if bad:
        raise SystemExit(f"not leaves: {bad}")
    for iso, m in nat.items():
        print(iso, "Canada:", ", ".join(f"{g.split('.')[-1]} {v:.3f}" for g, v in m.sort_values(ascending=False).head(7).items()))
    cnt = collections.Counter(r_["from_group"] for r_ in out)
    print("rows:", dict(cnt))
    if not a.write:
        return
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=D.FIELDS)
        w.writeheader()
        w.writerows(out)
    holders = {"IND": "sas.indian_unspecified", "PHL": "aun.filipino_unspecified", "NGA": "waf.nigerian_unspecified",
               "GHA": "waf.ghanaian_unspecified", "ETH": "horn.ethiopian_unspecified", "PAK": "sas.pakistani_unspecified"}
    raw = D.DIASPORA.read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    rd = csv.DictReader(io.StringIO(raw, newline=""))
    keep = [r_ for r_ in rd if not (r_["destination_iso3"] == "CAN" and r_["origin_iso3"] in holders)]
    for iso, g in holders.items():
        keep.append(dict(destination_iso3="CAN", origin_iso3=iso, group_id=g, share="1",
                         source_citation=f"{TAG}: kept as {g} and split by census subdivision in taxonomy/overlays/convert_can_diaspora.csv",
                         note=f"{TAG}: placeholder; the convert rows give the mix"))
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=rd.fieldnames, lineterminator=nl)
    w.writeheader()
    w.writerows(keep)
    D.DIASPORA.write_bytes(buf.getvalue().encode("utf-8"))
    print(f"wrote {OUT.relative_to(ROOT)} ({len(out)} rows) and CAN overrides for {', '.join(holders)}")


if __name__ == "__main__":
    main()
