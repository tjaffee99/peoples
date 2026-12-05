"""Italy and Spain: immigrants' origin regions by province (D-062).

Same method as D-059 to D-061: the ITA and ESP overrides keep the origins below as placeholders (and the
crosswalk rows they generate become one placeholder row), and convert rows (taxonomy/overlays/
convert_ita_diaspora.csv, convert_esp_diaspora.csv) give each province the mix of the origin regions its
people are tied to (scripts/diaspora_origin_models.py: region mixes x population x Meta's Social
Connectedness Index between the province and the region). Provinces are geoBoundaries units (Italy ADM3,
107; Spain ADM2, 52), matched to the SCI's GADM units by location
(make_deu_nld_aus_nzl_diaspora_splits.areas).

- Italy: Morocco, India, Pakistan, Senegal, Nigeria, Ghana, Sri Lanka, Côte d'Ivoire, Cameroon, Mali,
  Guinea, Ethiopia, Lebanon. Weights: ISTAT RCS, resident foreign citizens by comune and citizenship,
  1 Jan 2025 (Dati_RCS_cittadinanza_2025.zip), its province rows (historic province codes; ISTAT Elenco
  comuni italiani for the names). Foreign citizens only, as the ITA source counts.
- Spain: Morocco, Pakistan, Senegal, Nigeria, Ghana, India, Mali, Guinea, Cameroon, Côte d'Ivoire,
  Ethiopia, Lebanon. Weights: INE Censo anual de población, 1 Jan 2026, table 68525 (population by
  province and country of birth).
- Morocco uses D-061's Dutch calibration (Al Hoceima and Nador x 3.24) in both, as Belgium does (D-061):
  no Italian or Spanish figure was found. Ties alone would understate the Rif, which the Dutch target
  shows they do there by 20 points.

Not done: Latin American origins in Spain (Colombia, Ecuador, Peru, Bolivia, Venezuela; their builds'
department tables are not in reach here), Romania, Albania, Ukraine, China, Bangladesh, the Philippines,
Egypt, Tunisia, Algeria (no regional ethnic data in this repo).

Inputs (not committed): see --help; the origin inputs are those of diaspora_origin_models.INPUTS.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import diaspora_origin_models as O  # noqa: E402
import make_can_diaspora_splits as C  # noqa: E402
import make_deu_nld_aus_nzl_diaspora_splits as Q  # noqa: E402
import make_us_diaspora_origins as D  # noqa: E402

ROOT = D.ROOT
TAG = "D-062"
MIN_BORN = 300
MAR_FACTOR = {"alhoceima": 3.24, "nador": 3.24}     # D-061
ORIGINS = {"ITA": ["MAR", "IND", "PAK", "SEN", "NGA", "GHA", "LKA", "CIV", "CMR", "MLI", "GIN", "ETH", "LBN"],
           "ESP": ["MAR", "PAK", "SEN", "NGA", "GHA", "IND", "MLI", "GIN", "CMR", "CIV", "ETH", "LBN"]}
FRIEND = {"ITA": "IT", "ESP": "ES"}
LEVEL = {"ITA": 3, "ESP": 2}
IT_CODE = {"MAR": "436", "IND": "330", "PAK": "344", "SEN": "450", "NGA": "443", "GHA": "423", "LKA": "311", "CIV": "404",
           "CMR": "411", "MLI": "435", "GIN": "425", "ETH": "420", "LBN": "337"}
IT_ALIAS = {"bolzanobozen": "Bolzano", "reggiocalabria": "Reggio di Calabria", "valledaostavalleedaoste": "Aosta"}
ES_NAME = {"MAR": "Marruecos", "PAK": "Pakistán", "SEN": "Senegal", "NGA": "Nigeria", "GHA": "Ghana", "IND": "India",
           "MLI": "Mali", "GIN": "Guinea", "CMR": "Camerún", "CIV": "Costa de Marfil", "ETH": "Etiopía", "LBN": "Líbano"}


def ita_weights(rcs: Path, elenco: Path, gb) -> pd.DataFrame:
    e = pd.read_csv(elenco, sep=";", encoding="latin1", dtype=str)
    e.columns = [c.replace("\n", " ").strip() for c in e.columns]
    pcol = next(c for c in e.columns if c.startswith("Codice Provincia"))
    ncol = next(c for c in e.columns if c.startswith("Denominazione dell'Unit"))
    by_norm = {O.norm(n): n for n in gb.name}
    prov = {}
    for code, n in zip(e[pcol].str.zfill(3), e[ncol]):
        hit = IT_ALIAS.get(O.norm(n)) or by_norm.get(O.norm(n))
        if hit is None:
            raise SystemExit(f"province without a geoBoundaries unit: {n}")
        prov[code] = hit
    d = pd.read_csv(rcs, sep=";", dtype={"Codice Istat": str, "Codice stato di cittadinanza": str})
    inv = {v: k for k, v in IT_CODE.items()}
    d = d[d["Codice stato di cittadinanza"].isin(inv) & (d["Codice Istat"].str.len() == 3)]     # province rows
    p = d["Codice Istat"].map(prov)
    if p.isna().any():
        raise SystemExit(f"comuni without a province: {sorted(set(d['Codice Istat'][p.isna()]))[:5]}")
    return d.assign(p=p, iso=d["Codice stato di cittadinanza"].map(inv)).pivot_table(
        index="p", columns="iso", values="Totale", aggfunc="sum").fillna(0.0)


def esp_weights(ine: Path, gb) -> pd.DataFrame:
    by_norm = {O.norm(n): n for n in gb.name}
    inv = {v: k for k, v in ES_NAME.items()}
    out = {}
    for x in json.loads(ine.read_text(encoding="utf-8")):
        parts = [s.strip() for s in x["Nombre"].split(". ")]
        if len(parts) < 5 or parts[1:4] != ["Dato base", "Total", "Total"] or parts[4] not in inv:
            continue
        name = parts[0]
        hit = next((by_norm[O.norm(s)] for s in [name] + name.split("/") + [re.sub(r",\s*\w+$", "", name)]
                    if O.norm(s) in by_norm), None)
        if hit is None:
            continue                     # national and autonomous-community totals
        out[(hit, inv[parts[4]])] = float(x["Data"][0]["Valor"] or 0)
    w = pd.Series(out).unstack().fillna(0.0)
    if len(w) != 52:
        raise SystemExit(f"INE 68525: {len(w)} provinces matched")
    return w


def main():
    sys.path.insert(0, str(ROOT))
    ap = argparse.ArgumentParser()
    for x in ("gadm-ita", "gb-ita", "rcs", "elenco", "gadm-esp", "gb-esp", "ine", "sci", "gadm1", "afb", "lka", "c16",
              "t11", "gadm-pak", "gha", "hcp"):
        ap.add_argument(f"--{x}", type=Path, required=True)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    leaf = D.leaves()
    for dest, isos in ORIGINS.items():
        lo = dest.lower()
        u2f, gb = Q.areas(getattr(a, f"gadm_{lo}"), getattr(a, f"gb_{lo}"))
        keys = gb.groupby("key").name.first().index
        unit_of = dict(zip(gb.name, gb.key))
        if dest == "ITA":
            W = ita_weights(a.rcs, a.elenco, gb)
            wsrc = "ISTAT RCS resident foreign citizens by province, 1 Jan 2025, citizens of"
        else:
            W = esp_weights(a.ine, gb)
            wsrc = "INE Censo anual de población 1 Jan 2026, table 68525, born in"
        W = W.groupby(W.index.map(unit_of)).sum().reindex(keys).fillna(0.0)
        sciopt = f"Ties: Meta Social Connectedness Index (GADM units matched to geoBoundaries ADM{LEVEL[dest]} provinces by location)"
        out, nat = [], {}
        for iso in isos:
            ph = O.PLACEHOLDER[iso][1]
            fac = MAR_FACTOR if iso == "MAR" else None
            M, cite, year = O.model(iso, a, leaf, FRIEND[dest], u2f.get, fac)
            if fac:
                cite += "; Al Hoceima and Nador x 3.24, the factor that keeps the Netherlands at 44.8 % Riffian (D-061)"
            M = M.reindex(keys).dropna(how="all")
            w = W[iso].reindex(M.index).fillna(0)
            src = f"{cite}. {sciopt}. Weights: {wsrc} {iso}"
            used = []
            for p in w[w >= MIN_BORN].sort_values(ascending=False).index:
                if C.fmt(M.loc[p]):
                    out.append(dict(iso3=dest, place_type=f"admin{LEVEL[dest]}", place_name=p, lon="", lat="", radius_km="",
                                    from_group=ph, to_mix=C.fmt(M.loc[p]), share_of_from="1", source=src, url=D.SCI_URL,
                                    year=year, confidence="low", note=f"{TAG}: {p}; {w[p]:,.0f} {iso}"))
                    used.append(p)
            nm = M.mul(w, axis=0).sum()
            rest = M.drop(index=used).mul(w.drop(index=used), axis=0).sum()
            out.append(dict(iso3=dest, place_type="*", place_name="*", lon="", lat="", radius_km="", from_group=ph,
                            to_mix=C.fmt(rest if rest.sum() > 0 else nm), share_of_from="1", source=src, url=D.SCI_URL,
                            year=year, confidence="low", note=f"{TAG}: provinces with fewer than {MIN_BORN} {iso} (weighted mix)"))
            nat[iso] = nm / nm.sum()
        bad = {g.split(":")[0] for r in out for g in r["to_mix"].split("|")} - leaf
        if bad:
            raise SystemExit(f"not leaves: {bad}")
        for iso, m in nat.items():
            print(dest, iso, f"{W[iso].sum():,.0f}:", ", ".join(f"{g.split('.')[-1]} {v:.3f}" for g, v in m.sort_values(ascending=False).head(6).items()))
        print(dest, "rows:", dict(collections.Counter(r["from_group"] for r in out)))
        if not a.write:
            continue
        f = ROOT / "taxonomy" / "overlays" / f"convert_{lo}_diaspora.csv"
        with f.open("w", newline="", encoding="utf-8") as fh:
            wr = csv.DictWriter(fh, fieldnames=D.FIELDS)
            wr.writeheader()
            wr.writerows(out)
        if dest == "ITA":
            inv = {v: k for k, v in IT_CODE.items()}
            code_of = lambda c, inv=inv: inv.get(c[3:]) if c.startswith("IT|") else None
        else:
            code_of = lambda c: c[3:] if c.startswith("ES|") else None
        O.set_placeholders(dest, TAG, isos, ROOT / "sources" / dest / "crosswalk.csv", code_of, "province", f.name)
        print(f"wrote {f.relative_to(ROOT)} ({len(out)} rows), {dest} overrides and crosswalk rows for {', '.join(isos)}")


if __name__ == "__main__":
    main()
