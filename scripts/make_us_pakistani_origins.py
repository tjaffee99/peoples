"""Pakistani Americans by county, from where in Pakistan they come and how many speak Urdu (D-055).

Pakistani answers in the US took Pakistan's own mother-tongue mix everywhere (Punjabi, Pashto, Sindhi,
Saraiki and only about 9 % Urdu), while Pakistani Americans come disproportionately from Karachi and
the cities. Here USA <- PAK keeps the answer as sas.pakistani_unspecified and convert rows split it per
county, in two steps:

1. Origins (as D-054): county mix = sum over Pakistan's divisions d of w(c, d) x (mother tongues of d),
   w(c, d) ~ population(d) x SCI(c, d), with Meta's Social Connectedness Index between the county and
   the division (GADM-2) and PBS 2023 census Table 11 (mother tongue by district) summed to divisions.
   Azad Kashmir has no Table 11; it enters as Pahari-Pothwari (JUDGEMENT; its 2017 population).
   Gilgit-Baltistan is left out. The divisions where Pashtuns or Sindhis are the majority are then
   scaled so that each group's national share relative to the Punjabi family equals Pashto (Sindhi)
   speakers relative to Panjabi speakers per Pakistan-born person, from a non-negative least-squares
   fit of ACS 2009-2013 county speakers on Afghanistan-, India- and Pakistan-born (ratios, because
   most Pakistani Americans of every origin speak Urdu at home).
2. Urdu tilt: the county's Urdu speakers per Pakistani-born person, relative to the national figure,
   scale the odds of the Urdu (Muhajir) share: s' = s k / (s k + 1 - s), k = clip(ratio, 1/3, 3);
   the other groups shrink in proportion. Urdu speakers: ACS 2009-2013 detailed languages by county
   (152 counties), less the fitted Urdu speakers per India-born person.
   Pakistan-born: ACS 2019-2023 B05006; the ratio is taken against the national ratio of the same
   counties, so the gap in years cancels if Pakistani numbers grew evenly. Counties without an Urdu
   line keep step 1.

Rows: counties with at least MIN_BORN people born in Pakistan, and a born-weighted rest row.

Inputs (not committed): --sci (Meta SCI GADM-2, user country PK, friend US), --t11 (folder with the
PBS Table 11 district workbooks, as sources/PAK), --gadm-pak (gadm41_PAK_3.json.zip), --gadm-usa,
--gazetteer, --b05006, --lang-county (2009-2013-acs-lang-tables-county.xls), --usa-adm2 (optional).
"""
from __future__ import annotations

import argparse
import collections
import csv
import difflib
import io
import json
import sys
import zipfile
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_us_diaspora_origins as D  # noqa: E402

ROOT = D.ROOT
OUT = ROOT / "taxonomy" / "overlays" / "convert_us_pakistani_origins.csv"
TAG = "D-055"
FROM = "sas.pakistani_unspecified"
MIN_BORN = 500
AJK_POP = 4045366          # Azad Jammu and Kashmir, 2017 census
CLIP = 3.0
BORN_PAK, BORN_IND, BORN_AFG = "B05006_E064", "B05006_E060", "B05006_E057"
LANGS_ACS = ["Urdu", "Pashto", "Sindhi", "Panjabi"]
TARGET = {"Pashto": "iac.pashtun", "Sindhi": "sas.sindhi"}
PUNJABI_FAMILY = ("sas.punjabi", "sas.saraiki", "sas.hindko", "sas.pahari_pothwari")   # would answer "Panjabi"
# Table 11 district (normalised, "DISTRICT" dropped) -> GADM 4.1 district (normalised) where names differ
ALIAS = {"kachhi": "bolan", "sohbatpur": "jafarabad", "dukki": "loralai", "shaheedbenazirabad": "nawabshah",
         "keamari": "karachiwest", "karachikorangi": "karachieast", "karachimalir": "malir",
         "tharparkar": "tharparkar", "lowerchitral": "chitral", "upperchitral": "chitral",
         "lowerdir": "lowerdir", "upperdir": "upperdir", "lowerkohistan": "kohistan", "upperkohistan": "kohistan",
         "kolaipalas": "kohistan", "torghar": "mansehra", "southwaziristan": "southwaziristan",
         "southwaziristanlower": "southwaziristan", "southwaziristanupper": "southwaziristan",
         "orakzai": "orakzai", "malakandprotectedarea": "malakand", "talagang": "chakwal", "murree": "rawalpindi",
         "kotaddu": "muzaffargarh", "wazirabad": "gujranwala", "taunsa": "deraghazikhan", "chamanqillaabdullah": "qillaabdullah",
         "chaman": "qillaabdullah", "surab": "kalat", "hub": "lasbela", "usta muhammad": "jafarabad", "ustamuhammad": "jafarabad",
         "sherani": "zhob", "harnai": "sibi", "shaheedsikandarabad": "kalat", "kohlu": "kohlu", "duki": "loralai"}

# Table 11 districts missing from GADM's (older) district list -> their GADM division
DIRECT = {"kolaipalaskohistan": "PAK.5.4_1", "lowerdir": "PAK.5.6_1", "upperdir": "PAK.5.6_1", "chiniot": "PAK.7.3_1",
          "mandibahauddin": "PAK.7.4_1", "kambarshahdadkot": "PAK.8.3_1", "korangi": "PAK.8.2_1", "sujawal": "PAK.8.1_1",
          "tandomuhammadkhan": "PAK.8.1_1", "tharparkar": "PAK.8.4_1", "nushki": "PAK.2.4_1", "washuk": "PAK.2.1_1"}


def table11(folder: Path) -> pd.DataFrame:
    import sources.PAK.adapter as A
    A.RAW = folder.parent if folder.name == "t11" else folder
    t = A.read_table11()
    d = t[t.kind == "D"].copy()
    d["key"] = d.district.str.replace(" DISTRICT", "", regex=False).map(D.norm)
    return d, A.LANGS


def divisions(d: pd.DataFrame, gadm_zip: Path) -> pd.Series:
    """Table 11 district -> GADM GID_2 (division), by district name within the province."""
    with zipfile.ZipFile(gadm_zip) as z:
        props = [f["properties"] for f in json.load(z.open(z.namelist()[0]))["features"]]
    prov = {"Khyber Pakhtunkhwa": ("khyberpakhtunkhwa", "federallyadministeredtribalar"), "Punjab": ("punjab",),
            "Sindh": ("sindh",), "Balochistan": ("balochistan",), "Islamabad": ("islamabad",)}
    idx = collections.defaultdict(dict)
    for p in props:
        idx[D.norm(p["NAME_1"])][D.norm(p["NAME_3"])] = p["GID_2"]
    out = {}
    for r in d.itertuples():
        cand = {k: v for pv in prov[r.prov] for k, v in idx[pv].items()}
        k = ALIAS.get(r.key, r.key)
        g = DIRECT.get(r.key) or cand.get(k)
        if not g:
            m = [v for kk, v in cand.items() if kk.startswith(k) or k.startswith(kk)]
            g = m[0] if len(set(m)) == 1 else None
        if not g:
            c = difflib.get_close_matches(k, list(cand), 1, 0.75)
            g = cand[c[0]] if c else None
        out[r.district] = g
    miss = [k for k, v in out.items() if not v]
    if miss:
        raise SystemExit(f"Table 11 districts without a division: {miss}")
    return pd.Series(out)


def division_mixes(d: pd.DataFrame, langs: list, div: pd.Series) -> tuple[dict, dict]:
    xw = collections.defaultdict(dict)
    with (ROOT / "sources" / "PAK" / "crosswalk.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            xw[r["source_code"]][r["group_id"]] = float(r["share"])
    d = d.assign(div=d.district.map(div))
    mix, pop = collections.defaultdict(collections.Counter), {}
    for gid, g in d.groupby("div"):
        pop[gid] = g.TOTAL.sum()
        for r in g.itertuples():
            for lang in langs:
                code = "MT|BA|OTHERS" if lang == "OTHERS" and r.prov == "Balochistan" else f"MT|{lang}"
                for grp, s in xw[code].items():
                    mix[gid][grp] += getattr(r, lang) * s
    mix["PAK.1.1_1"] = collections.Counter({"sas.pahari_pothwari": 1.0})   # Azad Kashmir (SCI uses GADM 3.6 ids)
    pop["PAK.1.1_1"] = AJK_POP
    return {k: dict(v) for k, v in mix.items()}, pop


def languages_by_county(xls: Path, gaz: dict) -> pd.DataFrame:
    """Speakers of Urdu, Pashto, Sindhi and Panjabi by county, ACS 2009-2013 detailed languages (155 counties)."""
    import xlrd
    by_name = {v: k for k, v in gaz.items()}
    out = {}
    for sh in xlrd.open_workbook(str(xls)).sheets()[1:]:
        title = next((str(sh.row_values(i)[0]) for i in range(min(4, sh.nrows)) if "for " in str(sh.row_values(i)[0])), "")
        place = title.rsplit(" for ", 1)[-1].split(":")[0].strip()      # "Alameda County, CA:  2009-2013"
        if ", " not in place:
            continue
        name, st = place.rsplit(", ", 1)
        fips = by_name.get((D.STATE.get(st, st), name))
        if not fips:
            continue
        d = {}
        for r in range(sh.nrows):
            v = sh.row_values(r)
            k = str(v[0]).strip(".").strip()
            if k in LANGS_ACS and isinstance(v[1], float):
                d[k] = v[1]
        out[fips] = d
    return pd.DataFrame(out).T.reindex(columns=LANGS_ACS).fillna(0.0)


def per_person(lang: pd.DataFrame, born: pd.DataFrame) -> dict:
    """Speakers per person born in each country, by non-negative least squares across counties:
    Urdu, Sindhi and Panjabi on India- and Pakistan-born, Pashto on Afghanistan- and Pakistan-born."""
    from scipy.optimize import nnls
    X = born.reindex(lang.index).fillna(0.0)
    out = {}
    for name, cols in (("Urdu", (BORN_IND, BORN_PAK)), ("Sindhi", (BORN_IND, BORN_PAK)),
                       ("Panjabi", (BORN_IND, BORN_PAK)), ("Pashto", (BORN_AFG, BORN_PAK))):
        coef, _ = nnls(X[list(cols)].values, lang[name].values)
        out[name] = dict(zip(cols, coef))
    return out


def tilt(m: pd.Series, k: float) -> pd.Series:
    s = m.get("sas.urdu", 0.0)
    if not 0 < s < 1:
        return m
    s2 = s * k / (s * k + 1 - s)
    out = m * (1 - s2) / (1 - s)
    out["sas.urdu"] = s2
    return out


def main():
    sys.path.insert(0, str(ROOT))
    ap = argparse.ArgumentParser()
    for a in ("sci", "t11", "gadm-pak", "gadm-usa", "gazetteer", "b05006", "lang-county"):
        ap.add_argument(f"--{a}", type=Path, required=True)
    ap.add_argument("--usa-adm2", type=Path)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    leaf = D.leaves()
    gaz = D.gazetteer(a.gazetteer)
    u2f = D.match_usa(D.gadm(a.gadm_usa), gaz)
    born = D.born_by_county(a.b05006, [BORN_PAK, BORN_IND, BORN_AFG])
    d, langs = table11(a.t11)
    div = divisions(d, a.gadm_pak)
    mix, pop = division_mixes(d, langs, div)
    sci = D.sci_regions(a.sci, "PK", u2f, lambda x: x if x in mix else None)
    lang = languages_by_county(a.lang_county, gaz)
    pp = per_person(lang, born)
    pak = {k: v[BORN_PAK] for k, v in pp.items()}
    ratio = {TARGET[k]: pak[k] / pak["Panjabi"] for k in TARGET}
    print("speakers per Pakistan-born:", {k: round(float(v), 4) for k, v in pak.items()}, "| per India-born, Urdu",
          round(float(pp["Urdu"][BORN_IND]), 4))

    # step 1b: scale the divisions where Pashtuns or Sindhis are the majority until their national share
    # relative to the Punjabi family matches Pashto and Sindhi speakers relative to Panjabi speakers
    major = {g: {r for r, m in mix.items() if m.get(g, 0) / sum(m.values()) > 0.5} for g in ratio}
    factor = {g: 1.0 for g in ratio}

    def national(fr):
        M = D.county_mixes(sci, mix, pop, {r: fr[g] for g in ratio for r in major[g]})
        b = born[BORN_PAK].reindex(M.index).fillna(0)
        return M, b, M.mul(b, axis=0).sum() / b.sum()

    for _ in range(4):
        for g in ratio:
            lo, hi = 0.0, 4.0
            for _ in range(30):
                factor[g] = (lo + hi) / 2
                _, _, nat0 = national(factor)
                rel = nat0.get(g, 0) / sum(nat0.get(x, 0) for x in PUNJABI_FAMILY)
                lo, hi = (factor[g], hi) if rel < ratio[g] else (lo, factor[g])
    M, b, nat0 = national(factor)
    print("ratios to Punjabi family:", {g: round(float(v), 3) for g, v in ratio.items()},
          "| factors:", {g: round(f, 3) for g, f in factor.items()})

    # step 2: Urdu tilt
    urdu_pak = (lang["Urdu"] - pp["Urdu"][BORN_IND] * born[BORN_IND].reindex(lang.index).fillna(0)).clip(lower=0)
    have = [f for f in urdu_pak.index if b.get(f, 0) >= MIN_BORN]
    nat_ratio = urdu_pak[have].sum() / b[have].sum()
    k = (urdu_pak[have] / b[have] / nat_ratio).clip(1 / CLIP, CLIP)
    print(f"Urdu lines for {len(have)} counties with {MIN_BORN}+ Pakistan-born; Urdu per Pakistan-born {nat_ratio:.2f}")
    T = M.copy()
    for f in have:
        T.loc[f] = tilt(M.loc[f], k[f])

    cite = ("Origins: Meta Social Connectedness Index (GADM-2 divisions) x division population and mother tongue, PBS 2023 "
            "census Table 11 by district (Azad Kashmir as Pahari-Pothwari, JUDGEMENT); Pashtun and Sindhi divisions scaled "
            "to Pashto and Sindhi speakers relative to Panjabi speakers (ACS 2009-2013). Urdu tilt: ACS 2009-2013 detailed "
            "languages by county (Urdu, less the fitted India-born share) per ACS 2019-2023 B05006 Pakistan-born, relative to "
            "the national ratio, odds of the Urdu share scaled by it (clipped to 1/3..3)")
    rows, nat = D.rows_for("Pakistan", dict(from_group=FROM), T, b, gaz, cite, "2023", "low")
    for r in rows:
        r["note"] = r["note"].replace("D-054", TAG)
        f = next((f for f, (st, nm) in gaz.items() if r["place_type"] == "admin2" and r["place_name"] == f"{st}/{D.strip_suffix(nm)}"), None)
        if f in k.index:
            r["note"] += f"; Urdu per Pakistan-born {k[f]:.2f}x national"
    bad = {g.split(":")[0] for r in rows for g in r["to_mix"].split("|")} - leaf
    if bad:
        raise SystemExit(f"not leaves: {bad}")
    if a.usa_adm2:
        names = {f["properties"]["shapeName"] for f in json.loads(a.usa_adm2.read_text())["features"]}
        seen, keep = set(), []
        for r in rows:
            if r["place_type"] == "admin2" and (r["place_name"].split("/", 1)[1] not in names or r["place_name"] in seen):
                continue
            seen.add(r["place_name"]); keep.append(r)
        print(f"dropped {len(rows) - len(keep)} rows (names not in geoBoundaries or shared)")
        rows = keep
    prior = M.mul(b, axis=0).sum() / b.sum()
    print("fitted:   ", ", ".join(f"{g.split('.')[-1]} {v:.3f}" for g, v in prior.sort_values(ascending=False).head(8).items()))
    print("with tilt:", ", ".join(f"{g.split('.')[-1]} {v:.3f}" for g, v in nat.sort_values(ascending=False).head(8).items()))
    print(f"{len(rows) - 1} county rows")
    if not a.write:
        return
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=D.FIELDS)
        w.writeheader()
        w.writerows(rows)
    raw = D.DIASPORA.read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    rd = csv.DictReader(io.StringIO(raw, newline=""))
    keep = [r for r in rd if not (r["destination_iso3"] == "USA" and r["origin_iso3"] == "PAK")]
    keep.append(dict(destination_iso3="USA", origin_iso3="PAK", group_id=FROM, share="1",
                     source_citation=f"{TAG}: kept as {FROM} and split by county in taxonomy/overlays/convert_us_pakistani_origins.csv",
                     note=f"{TAG}: placeholder; the convert rows give the mix"))
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=rd.fieldnames, lineterminator=nl)
    w.writeheader()
    w.writerows(keep)
    D.DIASPORA.write_bytes(buf.getvalue().encode("utf-8"))
    print(f"wrote {OUT.relative_to(ROOT)} ({len(rows)} rows) and the USA <- PAK override")


if __name__ == "__main__":
    main()
