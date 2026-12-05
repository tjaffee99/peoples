"""Gulf: Indians and Pakistanis by emirate / region (D-064).

The ARE, SAU and OMN overrides gave Indians and Pakistanis one national mix (Kerala Migration Survey 2023 and
MEA counts for Indians, D-0xx), the same in Dubai and in Al Ain. As in D-059 to D-063 the overrides now keep
them as placeholders, and convert rows (taxonomy/overlays/convert_gulf_diaspora.csv) give each ADM1 region
the mix of the Indian states / Pakistani divisions it is tied to (scripts/diaspora_origin_models.py: region
mixes x population x Meta's Social Connectedness Index), raked so that the national mix stays the cited one
(kept in sources/<ISO3>/diaspora_<origin>_national.json).

No Gulf state publishes nationals by region and nationality in reach here, so the regional weights are the
region's population (citypopulation.de: UAE emirates 2023 estimates, Saudi census 2022, Oman census 2020)
times its mean SCI to the origin's regions (Facebook ties stand in for the origin's share of the region).
They only set how the raking spreads the national mix; every region gets its own row.

Kuwait and Qatar are not in the SCI's GADM-level data; Bahrain's source has no Indian count (Asian
nationals only). Bangladesh and Nepal have no region data in this repo.

Inputs (not committed): --pop (regions_pop.json parsed from citypopulation.de), --sci (SCI rows for
IN and PK with friend countries AE, SA, OM), GADM-2 and geoBoundaries ADM1 for each destination, and the
origin inputs of diaspora_origin_models.INPUTS.
"""
from __future__ import annotations

import argparse
import collections
import csv
import io
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import diaspora_origin_models as O  # noqa: E402
import make_can_diaspora_splits as C  # noqa: E402
import make_deu_nld_aus_nzl_diaspora_splits as Q  # noqa: E402
import make_us_diaspora_origins as D  # noqa: E402

ROOT = D.ROOT
TAG = "D-064"
ORIGINS = {"ARE": ["IND", "PAK"], "SAU": ["IND", "PAK"], "OMN": ["IND", "PAK"]}
FRIEND = {"ARE": "AE", "SAU": "SA", "OMN": "OM"}
CODE = {"IND": "IN", "PAK": "PK"}
POPKEY = {"ARE": "uae", "SAU": "saudiarabia", "OMN": "oman"}
POP_SRC = {"ARE": "citypopulation.de, UAE emirates, estimates 1 Jul 2023",
           "SAU": "citypopulation.de, Saudi census 10 May 2022, regions",
           "OMN": "citypopulation.de, Oman census 12 Dec 2020, governorates (merged to geoBoundaries' 2006 regions)"}
ALIAS = {"Eastern Province, Saudi Arabia": "Eastern Region", "Ha'il Region": "Hayel Region", "Jizan Region": "Jazan Region",
         "Najran": "Najran Region", "Ad Dakhiliyah Governorate": "Ad Dakhiliyah", "Al Wusta Governorate (Oman)": "Al Wusta",
         "Ad Dhahirah Governorate": "Az Zahirah", "Al Buraimi Governorate": "Az Zahirah",
         "Al Batinah South Governorate": "Al Batinah", "Al Batinah North Governorate": "Al Batinah",
         "Ash Sharqiyah South Governorate": "Ash Sharqiyah", "Ash Sharqiyah North Governorate": "Ash Sharqiyah",
         "Muscat Governorate": "Muscat", "Dhofar Governorate": "Dhofar"}


def pops(path: Path, dest: str, gb_names) -> pd.Series:
    d = json.loads(path.read_text(encoding="utf-8"))[POPKEY[dest]]
    names = set(gb_names)
    out = collections.Counter()
    for k, v in d.items():
        if dest == "ARE" and not k.startswith("Emirate of "):
            continue                       # cities on the same page
        n = ALIAS.get(k, k.replace("Emirate of ", ""))
        if n in names:
            out[n] += v
    miss = names - set(out)
    if miss:
        raise SystemExit(f"{dest}: no population for {sorted(miss)}")
    return pd.Series(out, dtype=float)


def tie_share(sci: Path, cc: str, friend: str, u2f) -> pd.Series:
    """Mean SCI from each destination area to the origin's regions (relative)."""
    d = pd.read_csv(sci, names=["uc", "fc", "ur", "fr", "sci"], dtype=str)
    d = d[(d.uc == cc) & (d.fc == friend)]
    d = d.assign(k=d.fr.map(u2f), sci=d.sci.astype(float)).dropna(subset=["k"])
    return d.groupby("k").sci.mean()


def set_overrides(dest: str, isos: list[str], convert_file: str):
    raw = D.DIASPORA.read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    rd = csv.DictReader(io.StringIO(raw, newline=""))
    keep = [r for r in rd if not (r["destination_iso3"] == dest and r["origin_iso3"] in isos)]
    for iso in isos:
        ph = O.PLACEHOLDER[iso][1]
        keep.append(dict(destination_iso3=dest, origin_iso3=iso, group_id=ph, share="1",
                         source_citation=f"{TAG}: kept as {ph} and split by region in taxonomy/overlays/{convert_file}; "
                                         f"national mix in sources/{dest}/diaspora_{iso.lower()}_national.json",
                         note=f"{TAG}: placeholder; the convert rows give the mix"))
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=rd.fieldnames, lineterminator=nl)
    w.writeheader()
    w.writerows(keep)
    D.DIASPORA.write_bytes(buf.getvalue().encode("utf-8"))


def main():
    sys.path.insert(0, str(ROOT))
    ap = argparse.ArgumentParser()
    for x in ("pop", "sci", "gadm1", "afb", "lka", "c16", "t11", "gadm-pak", "gha", "hcp"):
        ap.add_argument(f"--{x}", type=Path, required=True)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    Q.TAG = TAG                             # national(): the note of the kept national mix
    leaf = D.leaves()
    out, summary = [], []
    for dest, isos in ORIGINS.items():
        u2f, gb = Q.areas(a.gadm1 / f"gadm41_{dest}_2.json.zip", a.gadm1 / f"gb_{dest}1.geojson")
        keys = gb.groupby("key").name.first().index
        P = pops(a.pop, dest, gb.name)
        P = P.groupby(P.index.map(dict(zip(gb.name, gb.key)))).sum().reindex(keys).fillna(0.0)
        for iso in isos:
            ph = O.PLACEHOLDER[iso][1]
            M, cite, year = O.model(iso, a, leaf, FRIEND[dest], u2f.get)
            M = M.reindex(keys).dropna(how="all").fillna(0.0)
            t = tie_share(a.sci, CODE[iso], FRIEND[dest], u2f.get).reindex(M.index).fillna(0)
            w = P.reindex(M.index).fillna(0) * t
            target, tsrc = Q.national(dest, iso)
            raw_nat = M.mul(w, axis=0).sum()
            M = Q.rake(M, w, target)
            src = (f"{cite}. Ties: Meta Social Connectedness Index (GADM-2 matched to geoBoundaries ADM1 by location). "
                   f"Raked to the cited national mix ({tsrc}). Weights: population ({POP_SRC[dest]}) x mean SCI to {iso}")
            for p in w.sort_values(ascending=False).index:
                if C.fmt(M.loc[p]):
                    out.append(dict(iso3=dest, place_type="admin1", place_name=p, lon="", lat="", radius_km="", from_group=ph,
                                    to_mix=C.fmt(M.loc[p]), share_of_from="1", source=src, url=D.SCI_URL, year=year,
                                    confidence="low", note=f"{TAG}: {p}; weight {w[p] / w.sum():.3f} of {dest}"))
            out.append(dict(iso3=dest, place_type="*", place_name="*", lon="", lat="", radius_km="", from_group=ph,
                            to_mix=C.fmt(target / target.sum()), share_of_from="1", source=tsrc, url="", year=year,
                            confidence="medium", note=f"{TAG}: regions without a row: the cited national mix"))
            top = lambda m: ", ".join(f"{g.split('.')[-1]} {v:.2f}" for g, v in (m / m.sum()).sort_values(ascending=False).head(4).items())
            summary.append(f"{dest} {iso} ties alone: {top(raw_nat)} | cited: {top(target)}")
            for p in w.sort_values(ascending=False).index[:4]:
                summary.append(f"   {p:<22} w {w[p] / w.sum():.2f}  {top(M.loc[p])}")
    bad = {g.split(":")[0] for r in out for g in r["to_mix"].split("|")} - leaf
    if bad:
        raise SystemExit(f"not leaves: {bad}")
    print("\n".join(summary))
    print("rows:", dict(collections.Counter((r["iso3"], r["from_group"]) for r in out)))
    if not a.write:
        return
    f = ROOT / "taxonomy" / "overlays" / "convert_gulf_diaspora.csv"
    with f.open("w", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, fieldnames=D.FIELDS)
        wr.writeheader()
        wr.writerows(out)
    for dest, isos in ORIGINS.items():
        set_overrides(dest, isos, f.name)
    print(f"wrote {f.relative_to(ROOT)} ({len(out)} rows) and the ARE, SAU, OMN overrides for IND and PAK")


if __name__ == "__main__":
    main()
