"""Belgium and Sweden: immigrants' origin regions by province and kommun (D-060).

Both builds give each country of birth its own national mix (sources/BEL and sources/SWE crosswalks), so
Moroccans in Belgium were 3 % Riffian, though most Belgian Moroccans trace their families to the Rif and
the north-east. As for the US, Canada, the UK and France (D-054, D-055, D-057 to D-059), the BEL and SWE
overrides now keep the origins below as placeholders, and convert rows (taxonomy/overlays/
convert_bel_diaspora.csv, convert_swe_diaspora.csv) give each area the mix of the origin regions its
people are tied to: region mixes weighted by population x Meta's Social Connectedness Index (SCI) between
the area (GADM-2: Belgian province, Swedish kommun) and the region. scripts/diaspora_origin_models.py has
the region data. The second-generation overlay (taxonomy/overlays/second_generation.csv, run before the
convert rows) adds immigrants' children by origin with the same origin mixes, so these rows split them too.

Areas and weights:
- Belgium: the five Flemish provinces, Brussels, Walloon Brabant, and the other four Walloon provinces
  as one area (Hainaut, Liège, Luxembourg, Namur; their SCI is averaged, since birth nationality is
  published for Wallonia as a whole and for Walloon Brabant only). Weights: population by birth
  nationality, 1 January 2026, from the National Register: Flemish provinces from Provincies in Cijfers
  (kubus1117_gnatdetail_zreg, geolevel provincie); Brussels, Walloon Brabant and Wallonia from IBSA
  table 1.3.2.4 (1.3_population_nationalites_20260826.xlsx). Birth nationality is close to country of
  birth for these origins and also counts some children born in Belgium.
- Sweden: 290 kommuner. Weights: SCB BE0101E/FolkmRegFlandKCKM, population by country of birth, 2025.

Origins: Belgium: Morocco, Cameroon, Côte d'Ivoire, Ghana, Guinea, Nigeria, Senegal, India, Lebanon,
Pakistan. Sweden: those and Mali, Ethiopia, Sri Lanka (IBSA does not list these three for Belgium).
Not done: Turkey, DR Congo, Syria, Iraq, Iran, Afghanistan, Somalia, Eritrea (no regional ethnic data
in this repo or in reach without an account).

Inputs (not committed): --swing (JSON from the Provincies in Cijfers query above: {"provincie": {"cols",
"rows"}}), --ibsa (the IBSA xlsx), --scb (JSON-stat-like answer of the SCB API query for the 13 countries,
all regions) and --scb-meta (the table's GET metadata), --gadm-bel and --gadm-swe (gadm41_<ISO>_2.json.zip),
--sci (SCI rows with friend countries BE and SE), and the origin inputs of diaspora_origin_models.INPUTS.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import diaspora_origin_models as O  # noqa: E402
import make_can_diaspora_splits as C  # noqa: E402
import make_us_diaspora_origins as D  # noqa: E402

ROOT = D.ROOT
TAG = "D-060"
MIN_BORN = 300
WAL4 = "Henegouwen|Luik|Luxemburg|Namen"
ORIGINS = {"BEL": ["MAR", "CMR", "CIV", "GHA", "GIN", "NGA", "SEN", "IND", "LBN", "PAK"],
           "SWE": ["MAR", "CMR", "CIV", "GHA", "GIN", "NGA", "SEN", "MLI", "ETH", "IND", "LBN", "PAK", "LKA"]}
ISO2 = {"MAR": "MA", "CMR": "CM", "CIV": "CI", "GHA": "GH", "GIN": "GN", "NGA": "NG", "SEN": "SN", "MLI": "ML",
        "ETH": "ET", "IND": "IN", "LBN": "LB", "PAK": "PK", "LKA": "LK"}
SWING = {"MAR": "Marokko", "CMR": "Kameroen", "CIV": "Ivoorkust", "GHA": "Ghana", "GIN": "Guinee", "NGA": "Nigeria",
         "SEN": "Senegal", "IND": "India", "LBN": "Libanon", "PAK": "Pakistan"}
IBSA = {"MAR": "Maroc", "CMR": "Cameroun", "CIV": "Côte d'Ivoire", "GHA": "Ghana", "GIN": "Guinée", "NGA": "Nigeria",
        "SEN": "Sénégal", "IND": "Inde", "LBN": "Liban", "PAK": "Pakistan"}
FLANDERS = {"Antwerpen (Prov.)": "Antwerpen", "Limburg": "Limburg", "Oost-Vlaanderen": "Oost-Vlaanderen",
            "Vlaams-Brabant": "Vlaams-Brabant", "West-Vlaanderen": "West-Vlaanderen"}
BEL_GADM = {"bruxelles": "Brussels", "antwerpen": "Antwerpen", "limburg": "Limburg", "oostvlaanderen": "Oost-Vlaanderen",
            "vlaamsbrabant": "Vlaams-Brabant", "westvlaanderen": "West-Vlaanderen", "brabantwallon": "Waals-Brabant",
            "hainaut": WAL4, "liege": WAL4, "luxembourg": WAL4, "namur": WAL4}
# D-061: the Dutch calibration (Al Hoceima and Nador x 3.24 keeps the Netherlands at the cited 44.8 % Riffian;
# ties alone give 25 %) applied to Belgian Moroccans, whose migration came from the same provinces in the
# same years; ties alone give Belgium 21 %.
MAR_FACTOR = {"alhoceima": 3.24, "nador": 3.24}
SWE_ALIAS = {"goteborg": "Gothenburg", "malung": "Malung-Sälen", "malungsalen": "Malung-Sälen"}
SWE_SOURCE = "https://api.scb.se/OV0104/v1/doris/en/ssd/BE/BE0101/BE0101E/FolkmRegFlandKCKM"
BEL_SOURCE = "https://provincies.incijfers.be/ ; https://ibsa.brussels/themes/population"


def bel_weights(swing: Path, ibsa: Path) -> pd.DataFrame:
    import openpyxl
    out = {}
    t = json.loads(swing.read_text())["provincie"]
    cols = t["cols"][1:]
    for r in t["rows"]:
        iso = next((k for k, v in SWING.items() if v == r[0]), None)
        if iso:
            for c, v in zip(cols, r[2:]):
                if c in FLANDERS:
                    out[(FLANDERS[c], iso)] = float((v or "0").replace(".", "").replace("-", "0") or 0)
    rows = list(openpyxl.load_workbook(ibsa, read_only=True)["1.3.2.4"].iter_rows(values_only=True))
    hdr = rows[6]
    col = {iso: hdr.index(n) for iso, n in IBSA.items()}
    by = {r[0]: r for r in rows if r and r[0]}
    for iso, j in col.items():
        out[("Brussels", iso)] = float(by["Région de Bruxelles-Capitale"][j])
        out[("Waals-Brabant", iso)] = float(by["Brabant wallon"][j])
        out[(WAL4, iso)] = float(by["Région wallonne"][j]) - float(by["Brabant wallon"][j])
    s = pd.Series(out)
    return s.unstack().fillna(0.0)


def swe_weights(scb: Path, meta: Path, gb_names: set) -> pd.DataFrame:
    m = json.loads(meta.read_text())["variables"]
    name = dict(zip(m[0]["values"], m[0]["valueTexts"]))
    iso_of = {v: k for k, v in ISO2.items()}
    out = {}
    for d in json.loads(scb.read_text())["data"]:
        reg, c = d["key"][0], d["key"][1]
        if len(reg) == 4:
            out[(swe_name(name[reg], gb_names), iso_of[c])] = float(d["values"][0].replace("..", "0") or 0)
    return pd.Series(out).unstack().fillna(0.0)


def swe_name(n: str, gb_names: set) -> str:
    k = O.norm(n)
    hit = n if n in gb_names else SWE_ALIAS.get(k) or next((g for g in gb_names if O.norm(g) == k), None)
    if hit is None:
        raise SystemExit(f"kommun without a geoBoundaries name: {n}")
    return hit


def main():
    sys.path.insert(0, str(ROOT))
    ap = argparse.ArgumentParser()
    for x in ("swing", "ibsa", "scb", "scb-meta", "gadm-bel", "gadm-swe", "swe-adm2", "sci", "gadm1", "afb", "lka",
              "c16", "t11", "gadm-pak", "gha", "hcp"):
        ap.add_argument(f"--{x}", type=Path, required=True)
    ap.add_argument("--only", nargs="*", help="destinations to run (default both)")
    ap.add_argument("--origins", nargs="*", help="origins to regenerate; the file's other rows are kept")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    import geopandas as gpd
    leaf = D.leaves()
    gb_swe = set(gpd.read_file(a.swe_adm2).shapeName)
    W = {"BEL": bel_weights(a.swing, a.ibsa), "SWE": swe_weights(a.scb, a.scb_meta, gb_swe) if not a.only or "SWE" in a.only else None}
    U = {"BEL": {g: BEL_GADM[O.norm(n)] for g, n in O.gadm_names(a.gadm_bel, 2).items()},
         "SWE": {g: swe_name(n, gb_swe) for g, n in O.gadm_names(a.gadm_swe, 2).items()}}
    what = {"BEL": ("province", "GADM-2 provinces; the four southern Walloon provinces averaged as one area",
                    "birth nationality 2026 (Provincies in Cijfers; IBSA 1.3.2.4)"),
            "SWE": ("kommun", "GADM-2 kommuner", "SCB FolkmRegFlandKCKM 2025, born in")}
    for dest, isos in ORIGINS.items():
        if a.only and dest not in a.only:
            continue
        all_isos = isos
        isos = [i for i in isos if not a.origins or i in a.origins]
        unit, sciopt, wsrc = what[dest]
        sciopt = f"Ties: Meta Social Connectedness Index ({sciopt})"
        out, nat = [], {}
        for iso in isos:
            ph = O.PLACEHOLDER[iso][1]
            fac = MAR_FACTOR if (dest, iso) == ("BEL", "MAR") else None
            M, cite, year = O.model(iso, a, leaf, {"BEL": "BE", "SWE": "SE"}[dest], U[dest].get, fac)
            if fac:
                cite += ("; Al Hoceima and Nador x 3.24, the factor that keeps the Netherlands at 44.8 % Riffian "
                         "(D-061; Bovenkerk & Fokkema 2016)")
            w = W[dest][iso].reindex(M.index).fillna(0)
            src = f"{cite}. {sciopt}. Weights: {wsrc} {iso}"
            used = []
            for p in w[w >= MIN_BORN].sort_values(ascending=False).index:
                if C.fmt(M.loc[p]):
                    out.append(dict(iso3=dest, place_type="admin2", place_name=p, lon="", lat="", radius_km="",
                                    from_group=ph, to_mix=C.fmt(M.loc[p]), share_of_from="1", source=src, url=D.SCI_URL,
                                    year=year, confidence="low", note=f"{TAG}: {p}; {w[p]:,.0f} {iso}"))
                    used.append(p)
            nm = M.mul(w, axis=0).sum()
            rest = M.drop(index=used).mul(w.drop(index=used), axis=0).sum()
            out.append(dict(iso3=dest, place_type="*", place_name="*", lon="", lat="", radius_km="", from_group=ph,
                            to_mix=C.fmt(rest if rest.sum() > 0 else nm), share_of_from="1", source=src, url=D.SCI_URL,
                            year=year, confidence="low", note=f"{TAG}: {unit}s with fewer than {MIN_BORN} {iso} (weighted mix)"))
            nat[iso] = nm / nm.sum()
        bad = {g.split(":")[0] for r in out for g in r["to_mix"].split("|")} - leaf
        if bad:
            raise SystemExit(f"not leaves: {bad}")
        for iso, m in nat.items():
            print(dest, iso, f"{W[dest][iso].sum():,.0f}:", ", ".join(f"{g.split('.')[-1]} {v:.3f}" for g, v in m.sort_values(ascending=False).head(6).items()))
        print(dest, "rows:", dict(collections.Counter(r["from_group"] for r in out)))
        if not a.write:
            continue
        f = ROOT / "taxonomy" / "overlays" / f"convert_{dest.lower()}_diaspora.csv"
        if a.origins:
            redo = {O.PLACEHOLDER[i][1] for i in isos}
            new = {g: [r for r in out if r["from_group"] == g] for g in redo}
            merged, done = [], set()
            for r in csv.DictReader(f.open(encoding="utf-8")):
                g = r["from_group"]
                if g in redo:
                    if g not in done:
                        merged += new[g]
                        done.add(g)
                    continue
                merged.append(r)
            out = merged
            isos = all_isos
        with f.open("w", newline="", encoding="utf-8") as fh:
            wr = csv.DictWriter(fh, fieldnames=D.FIELDS)
            wr.writeheader()
            wr.writerows(out)
        if dest == "BEL":
            code_of = lambda c: c[5:] if c.startswith("BE|C|") else None
        else:
            inv = {v: k for k, v in ISO2.items()}
            code_of = lambda c: inv.get(c[3:]) if c.startswith("SE|") else None
        O.set_placeholders(dest, TAG, isos, ROOT / "sources" / dest / "crosswalk.csv", code_of, unit, f.name)
        print(f"wrote {f.relative_to(ROOT)} ({len(out)} rows), {dest} overrides and crosswalk rows for {', '.join(isos)}")


if __name__ == "__main__":
    main()
