"""France: immigrants' origin regions by département (D-059).

INSEE counts immigrants by country of birth, and the FRA crosswalk gives each country its own national
mix, so French Sri Lankans were 75 % Sinhalese, French Indians 28 % Hindi and French Malians 8 %
Soninke. As for the US, Canada and the UK (D-054, D-055, D-057, D-058), the FRA overrides now keep
ten origins as placeholders and convert rows (taxonomy/overlays/convert_fra_diaspora.csv) give
each département the mix of the origin regions its people are tied to: region mixes weighted by
population x Meta's Social Connectedness Index (SCI) between the département (GADM-2) and the region
(scripts/diaspora_origin_models.py lists the region data: Afrobarometer for Senegal, Mali, Côte
d'Ivoire, Cameroon and Guinea; Pakistan D-055; Lebanon D-054; Sri Lanka 2024 census; India C-16 2011;
Morocco RGPH 2014, D-060).
The second-generation overlay (taxonomy/overlays/second_generation.csv, run before convert rows) adds
immigrants' children by origin with the same origin mixes, so these rows split them too.

Weights: immigrants from the country in the département (RP 2022 TD_IMG1B_V2, or the région's V2 shares
within V1 where the département has no V2).

Not done: Algeria (strong regional signal, e.g. Tizi Ouzou is tied 7-10 times more to Paris than other
wilayas are, but no wilaya language table in reach here), Mauritania (no placeholder leaf), Congo and
DR Congo (no Afrobarometer).

Inputs (not committed): --insee (folder with TD_IMG1A_2022.csv, TD_IMG1B_V1_2022.csv, TD_IMG1B_V2_2022.csv), --fra-adm2
(geoBoundaries gbOpen FRA ADM2), --gadm-fra (gadm41_FRA_2.json.zip), --sci (SCI
rows with friend country FR), --gadm1 (folder with gadm41_<ISO>_1.json.zip for SEN MLI CMR GIN IND LKA and
gadm41_CIV_2.json.zip), --afb (folder: sen_r9.sav, mli_r10.sav, cdi_r10.sav, cam_r10.sav, gui_r10.sav),
--lka, --c16, --t11, --gadm-pak, --hcp (see diaspora_origin_models.INPUTS; --gadm1 also needs
gadm41_MAR_2.json.zip).
"""
from __future__ import annotations

import argparse
import collections
import csv
import io
import sys
import zipfile
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_can_diaspora_splits as C  # noqa: E402
import make_us_diaspora_origins as D  # noqa: E402
import diaspora_origin_models as O  # noqa: E402

ROOT = D.ROOT
OUT = ROOT / "taxonomy" / "overlays" / "convert_fra_diaspora.csv"
XW = ROOT / "sources" / "FRA" / "crosswalk.csv"
TAG = "D-059"
MIN_BORN = 300
# V2 code, ISO3, SCI code, placeholder
ORIGINS = {"18": ("SEN", "SN", "waf.senegalese_unspecified"), "21": ("MLI", "ML", "waf.malian_unspecified"),
           "19": ("CIV", "CI", "waf.ivorian_unspecified"), "20": ("CMR", "CM", "bnt.cameroonian_unspecified"),
           "27": ("GIN", "GN", "waf.guinean_unspecified"), "38": ("PAK", "PK", "sas.pakistani_unspecified"),
           "35": ("LBN", "LB", "mena.lebanese.unspecified"), "36": ("LKA", "LK", "sas.sri_lankan_unspecified"),
           "37": ("IND", "IN", "sas.indian_unspecified"), "16": ("MAR", "MA", "mena.moroccan_unspecified")}
V1_OF = {"01": "02", "02": "03", "03": "04", "15": "07", "16": "08", "17": "09", "31": "11"}
V1_OF.update({c: "05" for c in ("05", "06", "07", "08", "09", "10")})
V1_OF.update({c: "06" for c in ("04", "11", "12", "13", "14")})
V1_OF.update({c: "10" for c in ("18", "19", "20", "21", "22", "23", "24", "25", "26", "27", "28", "29", "30")})
V1_OF.update({c: "12" for c in [f"{i}" for i in range(32, 48)]})

def dep_of_com(code: str) -> str:
    return code[:3] if code.startswith("97") else code[:2]


def departements(insee: Path, adm2: Path, gadm_fra: Path):
    """geoBoundaries name per département code, non-immigrants, immigrants by V2 country (V2 where the
    département has it, else its région's V2 shares within V1, national for Corsica), région names."""
    import geopandas as gpd
    # départements: geoBoundaries name, région
    g = gpd.read_file(adm2)
    with zipfile.ZipFile(gadm_fra) as z:
        ga = gpd.read_file(io.BytesIO(z.read(z.namelist()[0])))
    gb = {O.norm(n): n for n in g.shapeName}
    gb.setdefault(O.norm("Côtes-d'Armor"), gb.get(O.norm("Côtes d'Armor")))
    name = {r.CC_2: gb[O.norm(r.NAME_2)] for r in ga.itertuples()}
    if len(name) != 96 or None in name.values():
        raise SystemExit("département names do not all match geoBoundaries FRA ADM2")

    # non-immigrants and immigrants by département
    i1a = pd.read_csv(insee / "TD_IMG1A_2022.csv", sep=";", dtype={"CODGEO": str})
    i1a = i1a[i1a.NIVGEO == "COM"]
    i1a["dep"] = i1a.CODGEO.map(dep_of_com)
    nonimm = i1a[i1a.IMMI == 2].groupby("dep").NB.sum().reindex(list(name)).fillna(0)

    def tab(f, var):
        d = pd.read_csv(insee / f, sep=";", dtype={"CODGEO": str, var: str, "SEXE": str, "AGE4": str})
        d = d[(d.SEXE == "ENS") & (d.AGE4 == "ENS") & (d[var] != "ENS")]
        return d
    v1 = tab("TD_IMG1B_V1_2022.csv", "PNAI12_A")
    v2 = tab("TD_IMG1B_V2_2022.csv", "PNAI48_A")
    V1 = v1[v1.NIVGEO == "DEP"].pivot_table(index="CODGEO", columns="PNAI12_A", values="NB", aggfunc="sum").reindex(list(name)).fillna(0)
    V2d = v2[v2.NIVGEO == "DEP"].pivot_table(index="CODGEO", columns="PNAI48_A", values="NB", aggfunc="sum")
    V2r = v2[v2.NIVGEO == "REG"].pivot_table(index="LIBGEO", columns="PNAI48_A", values="NB", aggfunc="sum")
    regname = {r.CC_2: r.NAME_1 for r in ga.itertuples()}
    rk = {O.norm(k): k for k in V2r.index}
    imm = pd.DataFrame(0.0, index=list(name), columns=sorted(V1_OF))
    for dep in name:
        if dep in V2d.index:
            imm.loc[dep] = V2d.loc[dep].reindex(imm.columns).fillna(0)
            continue
        key = rk.get(O.norm(regname[dep]))
        reg = (V2r.loc[key] if key else V2r.sum()).reindex(imm.columns).fillna(0)     # Corsica: no V2, national shares
        for code in imm.columns:
            same = [c for c in imm.columns if V1_OF[c] == V1_OF[code]]
            tot = reg[same].sum()
            imm.loc[dep, code] = V1.loc[dep, V1_OF[code]] * (reg[code] / tot if tot else 0)

    return name, nonimm, imm, regname


def main():
    sys.path.insert(0, str(ROOT))
    ap = argparse.ArgumentParser()
    for x in ("insee", "fra-adm2", "gadm-fra", "sci", "gadm1", "afb", "lka", "c16", "t11", "gadm-pak", "hcp"):
        ap.add_argument(f"--{x}", type=Path, required=True)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    leaf = D.leaves()
    name, nonimm, imm, _ = departements(a.insee, a.fra_adm2, a.gadm_fra)
    g2d = _gadm_fra(a.gadm_fra)
    sciopt = "Ties: Meta Social Connectedness Index (GADM-2 départements)"
    out, nat = [], {}

    def rows_for(code, M, cite, year):
        iso, cc, ph = ORIGINS[code]
        Mc = M.reindex([d for d in name if d in M.index])
        w = imm[code].reindex(Mc.index).fillna(0)
        used = []
        for d in w[w >= MIN_BORN].sort_values(ascending=False).index:
            if C.fmt(Mc.loc[d]):
                out.append(dict(iso3="FRA", place_type="admin2", place_name=name[d], lon="", lat="", radius_km="",
                                from_group=ph, to_mix=C.fmt(Mc.loc[d]), share_of_from="1", source=cite, url=D.SCI_URL,
                                year=year, confidence="low", note=f"{TAG}: {name[d]} ({d}); {w[d]:,.0f} born in {iso}"))
                used.append(d)
        rest = Mc.drop(index=used).mul(w.drop(index=used), axis=0).sum()
        nm = Mc.mul(w, axis=0).sum()
        out.append(dict(iso3="FRA", place_type="*", place_name="*", lon="", lat="", radius_km="", from_group=ph,
                        to_mix=C.fmt(rest if rest.sum() > 0 else nm), share_of_from="1", source=cite, url=D.SCI_URL,
                        year=year, confidence="low",
                        note=f"{TAG}: départements with fewer than {MIN_BORN} born in {iso} (weighted mix)"))
        nat[iso] = nm / nm.sum()

    for code, (iso, cc, ph) in ORIGINS.items():
        M, cite, year = O.model(iso, a, leaf, "FR", g2d)
        rows_for(code, M, f"{cite}. {sciopt}. Weights: RP 2022 born in {iso}", year)

    bad = {g.split(":")[0] for r_ in out for g in r_["to_mix"].split("|")} - leaf
    if bad:
        raise SystemExit(f"not leaves: {bad}")
    for iso, m in nat.items():
        print(iso, "France:", ", ".join(f"{g.split('.')[-1]} {v:.3f}" for g, v in m.sort_values(ascending=False).head(6).items()))
    print("rows:", dict(collections.Counter(r_["from_group"] for r_ in out)))
    if not a.write:
        return
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=D.FIELDS)
        w.writeheader()
        w.writerows(out)
    O.set_placeholders("FRA", TAG, [v[0] for v in ORIGINS.values()], XW,
                       lambda c: ORIGINS.get(c[3:], (None,))[0], "département", OUT.name)
    print(f"wrote {OUT.relative_to(ROOT)} ({len(out)} rows), FRA overrides and crosswalk rows for "
          + ", ".join(v[0] for v in ORIGINS.values()))


def _gadm_fra(path: Path) -> dict:
    import geopandas as gpd
    with zipfile.ZipFile(path) as z:
        g = gpd.read_file(io.BytesIO(z.read(z.namelist()[0])))
    return dict(zip(g.GID_2, g.CC_2))


if __name__ == "__main__":
    main()
