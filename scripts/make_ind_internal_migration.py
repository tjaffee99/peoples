"""India: where each district's post-2011 in-migrants come from (D-065).

The IND build scales every sub-district's 2011 mother-tongue mix to the 2025 grid, so Bengaluru, Gurugram or
Hyderabad keep their 2011 mix however many people moved in since. pipeline/overlay.py internal_migration
takes the growth beyond the state's own as in-migrants (computed at build time from the census and grid
populations) and gives them, per district, the mix written here: the 2011 C-16 mother-tongue mix of each
state, weighted by the state's population x the district's mean Meta Social Connectedness Index to the
state's districts (the district's ties to itself left out), as for the diaspora splits (D-054 to D-064).
Within a district the overlay leans each group towards the sub-districts where it already lived in 2011
(alpha = 1), so Bengali newcomers to Delhi go mostly where Bengalis were in 2011.

Districts are geoBoundaries gbOpen IND ADM2 units (names repeated across states qualified as 'ADM1/name'),
matched to the SCI's GADM 3.6 districts by location (make_deu_nld_aus_nzl_diaspora_splits.areas).

Inputs (not committed): --sci (SCI rows IN-IN, GADM level), --gadm2 (gadm41_IND_2.json.zip), --gb2 / --gb1
(geoBoundaries IND ADM2 / ADM1), --gadm1 (folder with gadm41_IND_1.json.zip), --c16 (state C-16 table, as
diaspora_origin_models.INPUTS).
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import diaspora_origin_models as O  # noqa: E402
import make_can_diaspora_splits as C  # noqa: E402
import make_deu_nld_aus_nzl_diaspora_splits as Q  # noqa: E402
import make_us_diaspora_origins as D  # noqa: E402

ROOT = D.ROOT
TAG = "D-065"
OUT = ROOT / "taxonomy" / "overlays" / "internal_migration.csv"
FIELDS = ["iso3", "place_type", "place_name", "to_mix", "alpha", "cap", "source", "url", "year", "confidence", "note"]
ALPHA, CAP = 1.0, 0.5
ALIAS = {"andamanandnicobar": "andamanandnicobarislands"}


def main():
    sys.path.insert(0, str(ROOT))
    ap = argparse.ArgumentParser()
    for x in ("sci", "gadm2", "gb2", "gb1", "gadm1", "c16"):
        ap.add_argument(f"--{x}", type=Path, required=True)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    leaf = D.leaves()
    mix, pop = O.ind_states(a.c16)
    gn = {k: O.norm(v) for k, v in O.gadm_names(a.gadm1 / "gadm41_IND_1.json.zip", 1).items()}
    a1 = lambda x: x.split(".")[0] + "." + x.split(".")[1] + "_1"
    state = lambda x: ALIAS.get(gn.get(a1(x)), gn.get(a1(x)))
    u2f, gb = Q.areas(a.gadm2, a.gb2, a.gb1)
    d = pd.read_csv(a.sci, names=["uc", "fc", "ur", "fr", "sci"], dtype=str)
    d = d[(d.uc == "IN") & (d.fc == "IN") & (d.ur != d.fr)]
    s = pd.DataFrame({"fips": d.fr.map(u2f), "r": d.ur.map(state), "sci": d.sci.astype(float)}).dropna()
    miss = sorted(set(s.r) - set(mix))
    if miss:
        raise SystemExit(f"states without a C-16 mix: {miss}")
    s = s.groupby(["fips", "r"], as_index=False).sci.mean()
    M = D.county_mixes(s, mix, pop)
    M = M[[c for c in M.columns if c in leaf]]
    src = ("Census of India 2011 C-16 mother tongue by state (Telangana = Andhra Pradesh's mix), weighted by state "
           "population x the district's mean Meta Social Connectedness Index to the state's districts (own district "
           "left out). Migrant numbers: the build's grid vs census growth beyond the state's (pipeline/overlay.py "
           "internal_migration)")
    out = []
    for k in sorted(M.index):
        mx = C.fmt(M.loc[k])
        if mx:
            out.append(dict(iso3="IND", place_type="admin2", place_name=k, to_mix=mx, alpha=ALPHA, cap=CAP, source=src,
                            url=D.SCI_URL, year="2011", confidence="low", note=f"{TAG}: {k}"))
    print(f"{len(out)} districts of {gb.key.nunique()}")
    for k in [x for x in M.index if any(t in x for t in ("Bangalore", "Bengaluru", "Gurgaon", "Gurugram", "Hyderabad",
                                                          "South Delhi", "Mumbai", "Pune", "Chennai", "Kolkata"))][:12]:
        print(f"  {k[:34]:<34}", ", ".join(f"{g.split('.')[-1]} {v:.2f}" for g, v in M.loc[k].sort_values(ascending=False).head(6).items()))
    if a.write:
        with OUT.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=FIELDS)
            w.writeheader()
            w.writerows(out)
        print(f"wrote {OUT.relative_to(ROOT)} ({len(out)} rows)")


if __name__ == "__main__":
    main()
