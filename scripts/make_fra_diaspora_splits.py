"""France: immigrants' origin regions by département (D-059).

INSEE counts immigrants by country of birth, and the FRA crosswalk gives each country its own national
mix, so French Sri Lankans were 75 % Sinhalese, French Indians 28 % Hindi and French Malians 8 %
Soninke. As for the US, Canada and the UK (D-054, D-055, D-057, D-058), the FRA overrides now keep
nine origins as placeholders and convert rows (taxonomy/overlays/convert_fra_diaspora.csv) give
each département the mix of the origin regions its people are tied to: region mixes weighted by
population x Meta's Social Connectedness Index (SCI) between the département (GADM-2) and the region.
The second-generation overlay (taxonomy/overlays/second_generation.csv, run before convert rows) adds
immigrants' children by origin with the same origin mixes, so these rows split them too.

Region mixes:
- Senegal, Mali, Côte d'Ivoire, Cameroon, Guinea: Afrobarometer ethnic group by region (Senegal round 9,
  2022; the others round 10, 2024), weighted; regions sized by their weighted sample share.
- Pakistan: D-055 (2023 census divisions; Pashtun and Sindhi factors fitted to US data).
- Lebanon: D-054 (2022 voter roll by caza and confession).
- Sri Lanka: 2024 census, Table 6.1.11, ethnic group by district.
- India: 2011 census C-16 mother tongue by state, through sources/IND/crosswalk.csv (Telangana takes
  undivided Andhra Pradesh).

Weights: immigrants from the country in the département (RP 2022 TD_IMG1B_V2, or the région's V2 shares
within V1 where the département has no V2).

Not done: Algeria and Morocco (strong regional signal, e.g. Tizi Ouzou is tied 7-10 times more to
Paris than other wilayas are, but no wilaya language table in reach here; Morocco's commune data are
owner uploads), Mauritania (no placeholder leaf), Congo and DR Congo (no Afrobarometer).

Inputs (not committed): --insee (folder with TD_IMG1A_2022.csv, TD_IMG1B_V1_2022.csv, TD_IMG1B_V2_2022.csv), --fra-adm2
(geoBoundaries gbOpen FRA ADM2), --gadm-fra (gadm41_FRA_2.json.zip), --sci (SCI
rows with friend country FR), --gadm1 (folder with gadm41_<ISO>_1.json.zip for SEN MLI CMR GIN IND LKA and
gadm41_CIV_2.json.zip), --afb (folder: sen_r9.sav, mli_r10.sav, cdi_r10.sav, cam_r10.sav, gui_r10.sav),
--lka (Table 6.1.11 as text, pdftotext -layout of CPH2024_Final_Eng.pdf), --c16 (state rows of C-16:
st,state,mt,name,total), --t11, --gadm-pak.
"""
from __future__ import annotations

import argparse
import collections
import csv
import io
import re
import sys
import unicodedata
import zipfile
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_can_diaspora_splits as C  # noqa: E402
import make_us_diaspora_origins as D  # noqa: E402
import make_us_pakistani_origins as P  # noqa: E402

ROOT = D.ROOT
OUT = ROOT / "taxonomy" / "overlays" / "convert_fra_diaspora.csv"
XW = ROOT / "sources" / "FRA" / "crosswalk.csv"
TAG = "D-059"
MIN_BORN = 300
AFB_URL = "https://www.afrobarometer.org/data/"
# V2 code, ISO3, SCI code, placeholder
ORIGINS = {"18": ("SEN", "SN", "waf.senegalese_unspecified"), "21": ("MLI", "ML", "waf.malian_unspecified"),
           "19": ("CIV", "CI", "waf.ivorian_unspecified"), "20": ("CMR", "CM", "bnt.cameroonian_unspecified"),
           "27": ("GIN", "GN", "waf.guinean_unspecified"), "38": ("PAK", "PK", "sas.pakistani_unspecified"),
           "35": ("LBN", "LB", "mena.lebanese.unspecified"), "36": ("LKA", "LK", "sas.sri_lankan_unspecified"),
           "37": ("IND", "IN", "sas.indian_unspecified")}
AFB = {
    "SEN": ("sen_r9.sav", "Q84A", "round 9 (2022)", {
        "Wolof": "waf.wolof", "Pulaar/Toucouleur": "waf.fula|waf.toucouleur", "Serer": "waf.serer",
        "Mandinka/Bambara": "waf.mandinka", "Diola": "waf.jola", "Soninke": "waf.soninke", "Manjack": "waf.manjak"}),
    "MLI": ("mli_r10.sav", "Q83A", "round 10 (2024)", {
        "Bambara": "waf.bambara", "Peulh / Fulfulde": "waf.fula", "Malinké": "waf.malinke", "Dogon": "waf.dogon",
        "Minianka": "waf.minyanka", "Soninké / Sarakollé": "waf.soninke", "Sonrhaï": "waf.songhai_people",
        "Senufo": "waf.senufo", "Tamasheq": "mena.tuareg", "Bozo": "waf.bozo", "Bobo": "waf.bobo",
        "Kakolo": "waf.other_mande", "Samogo": "waf.other_mande", "Arabe": "mena.arab_unspecified",
        "Maure": "mena.bidhan", "Khassonké": "waf.khassonke"}),
    "CIV": ("cdi_r10.sav", "Q83A", "round 10 (2024)", {
        "Baoulé": "waf.akan.baoule", "Sénoufo": "waf.senufo", "Malinké / Maninka": "waf.malinke", "Dioula": "waf.dyula",
        "Agny": "waf.akan.anyi", "Attié": "waf.attie", "Yacouba": "waf.dan", "Gouro": "waf.guro", "Bété": "waf.bete",
        "Koulango": "waf.kulango", "Guéré": "waf.krahn", "Wobe": "waf.krahn", "Lobi": "waf.lobi", "Abidji": "waf.other_kwa",
        "Dida": "waf.dida", "Abron": "waf.akan.bono", "Djimini": "waf.senufo", "Koyaka": "waf.other_mande",
        "Adjoukrou": "waf.adioukrou", "Abbey": "waf.abbey", "Bambara": "waf.bambara"}),
    "CMR": ("cam_r10.sav", "Q83A", "round 10 (2024)", {
        "Bamiléké": "bnt.bamileke", "Beti": "bnt.beti", "Peule": "waf.fula", "Toupouri": "waf.tupuri", "Bassa": "bnt.basaa",
        "Sawa": "bnt.duala", "Oku": "bnt.other_grassfields", "Bayangi": "bnt.other_northwest", "Maka": "bnt.maka",
        "Guiziga": "waf.giziga", "Guider": "waf.other_chadic", "Gbaya": "waf.gbaya", "Moudan": "waf.mundang",
        "Mandara": "waf.other_chadic", "Mbamois": "bnt.yambassa", "Haoussa": "waf.hausa", "Batibo": "bnt.other_grassfields",
        "Mafa": "waf.mafa", "Massa": "waf.masa", "Bafut": "bnt.ngemba", "Fali": "waf.fali", "Wimbum": "bnt.wimbum",
        "Mousgoum": "waf.musgum", "Bamoun": "bnt.bamum", "Mankon": "bnt.ngemba", "Bafia": "bnt.bafia", "Mboum": "waf.mbum",
        "Nso": "bnt.nso", "Yamba": "bnt.other_grassfields", "Hina": "waf.other_chadic", "Bangwa": "bnt.bamileke",
        "Bakweri": "bnt.bakweri", "Arabe choua": "mena.chadian_arab", "Tikari": "bnt.tikar"}),
    "GIN": ("gui_r10.sav", "Q83A", "round 10 (2024)", {
        "Peulh": "waf.fula", "Malinké": "waf.malinke", "Soussou": "waf.susu", "Guérzé": "waf.kpelle", "Kissi": "waf.kissi",
        "Toma": "waf.loma"}),
}
REGION_ALIAS = {"grandsponts": "grandponts", "menaka": "gao", "taoudenit": "timbuktu", "tombouctou": "timbuktu"}
V1_OF = {"01": "02", "02": "03", "03": "04", "15": "07", "16": "08", "17": "09", "31": "11"}
V1_OF.update({c: "05" for c in ("05", "06", "07", "08", "09", "10")})
V1_OF.update({c: "06" for c in ("04", "11", "12", "13", "14")})
V1_OF.update({c: "10" for c in ("18", "19", "20", "21", "22", "23", "24", "25", "26", "27", "28", "29", "30")})
V1_OF.update({c: "12" for c in [f"{i}" for i in range(32, 48)]})

LKA_COLS = ["sas.sinhalese", "dsa.sri_lankan_tamil", "dsa.malaiyaha_tamil", "dsa.sri_lankan_moor", "mix.burgher", "aun.malay"]


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.replace("\xa0", " ").strip()).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z]", "", s)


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
    gb = {norm(n): n for n in g.shapeName}
    gb.setdefault(norm("Côtes-d'Armor"), gb.get(norm("Côtes d'Armor")))
    name = {r.CC_2: gb[norm(r.NAME_2)] for r in ga.itertuples()}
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
    rk = {norm(k): k for k in V2r.index}
    imm = pd.DataFrame(0.0, index=list(name), columns=sorted(V1_OF))
    for dep in name:
        if dep in V2d.index:
            imm.loc[dep] = V2d.loc[dep].reindex(imm.columns).fillna(0)
            continue
        key = rk.get(norm(regname[dep]))
        reg = (V2r.loc[key] if key else V2r.sum()).reindex(imm.columns).fillna(0)     # Corsica: no V2, national shares
        for code in imm.columns:
            same = [c for c in imm.columns if V1_OF[c] == V1_OF[code]]
            tot = reg[same].sum()
            imm.loc[dep, code] = V1.loc[dep, V1_OF[code]] * (reg[code] / tot if tot else 0)

    return name, nonimm, imm, regname


def afb_mixes(path: Path, var: str, labels: dict, leaf: set) -> tuple[dict, dict]:
    import pyreadstat
    d, _ = pyreadstat.read_sav(path, apply_value_formats=True, usecols=[var, "REGION", "withinwt_hh"])
    d["r"] = d.REGION.map(lambda x: REGION_ALIAS.get(norm(str(x)), norm(str(x))))
    pop = (d.groupby("r").withinwt_hh.sum() / d.withinwt_hh.sum()).to_dict()
    mix = {}
    for r, g in d.groupby("r"):
        m = collections.Counter()
        for lab, w in g.groupby(var).withinwt_hh.sum().items():
            if lab in labels:
                ls = labels[lab].split("|")
                for x in ls:
                    if x not in leaf:
                        raise SystemExit(f"{path.name}: {x} is not a leaf")
                    m[x] += w / len(ls)
        if m:
            mix[r] = dict(m)
    return mix, pop


def gadm_names(path: Path, level: int) -> dict:
    import geopandas as gpd
    with zipfile.ZipFile(path) as z:
        g = gpd.read_file(io.BytesIO(z.read(z.namelist()[0])))
    return {r[f"GID_{level}"]: r[f"NAME_{level}"] for _, r in g.iterrows()}


def lka_districts(path: Path) -> tuple[dict, dict]:
    """Table 6.1.11 rows: district, total 2012, 2024, then 2012/2024 pairs for seven groups."""
    mix, pop = {}, {}
    for ln in path.read_text().splitlines():
        m = re.match(r"^\s*([A-Z][a-z]+(?: [A-Z][a-z]+)?)\s+([\d,]+(?:\s+[\d,]+){15})\s*$", ln)
        if not m or m.group(1) == "Sri Lanka":
            continue
        v = [int(x.replace(",", "")) for x in m.group(2).split()]
        k = norm(m.group(1))
        pop[k] = v[1]
        mix[k] = {g: v[3 + 2 * i] for i, g in enumerate(LKA_COLS)}
    if len(mix) != 25:
        raise SystemExit(f"Table 6.1.11: {len(mix)} districts parsed, expected 25")
    return mix, pop


def ind_states(path: Path) -> tuple[dict, dict]:
    xw = collections.defaultdict(dict)
    with (ROOT / "sources" / "IND" / "crosswalk.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            xw[r["source_code"].split("|", 1)[1]][r["group_id"]] = float(r["share"])
    d = pd.read_csv(path, dtype=str)
    d = d[(d.state != "INDIA") & ~d.mt.str.endswith("000")]
    mix, pop = {}, {}
    for st, g in d.groupby("state"):
        m = collections.Counter()
        for mt, n in zip(g.mt, g.total.astype(float)):
            for leaf_, s in xw.get(mt, {}).items():
                if not leaf_.startswith("unk."):
                    m[leaf_] += n * s
        k = norm(st.replace("&", "and"))
        mix[k], pop[k] = dict(m), sum(m.values())
    mix["telangana"] = mix["andhrapradesh"]
    pop["telangana"] = pop["andhrapradesh"] * 0.41          # Telangana's share of undivided AP, 2011
    pop["andhrapradesh"] *= 0.59
    return mix, pop


def main():
    sys.path.insert(0, str(ROOT))
    ap = argparse.ArgumentParser()
    for x in ("insee", "fra-adm2", "gadm-fra", "sci", "gadm1", "afb", "lka", "c16", "t11", "gadm-pak"):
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
        if iso in AFB:
            f, var, rnd, labels = AFB[iso]
            mix, pop = afb_mixes(a.afb / f, var, labels, leaf)
            lvl = 2 if iso == "CIV" else 1
            gn = gadm_names(a.gadm1 / f"gadm41_{iso}_{lvl}.json.zip", lvl)
            reg = {gid: REGION_ALIAS.get(norm(n), norm(n)) for gid, n in gn.items()}
            miss = sorted(set(mix) - set(reg.values()))
            if miss:
                raise SystemExit(f"{iso}: Afrobarometer regions without GADM match: {miss}")
            key = (lambda x: ".".join(x.split(".")[:2]) + "_1") if lvl == 1 else (lambda x: x)
            sci = D.sci_regions(a.sci, cc, g2d, lambda x, k=key, r=reg: r.get(k(x)), "FR")
            rows_for(code, D.county_mixes(sci, mix, pop),
                     f"Afrobarometer {iso} {rnd}, ethnic group by region (weighted). {sciopt}. Weights: RP 2022 born in {iso}",
                     rnd[-5:-1])
        elif iso == "PAK":
            d11, langs = P.table11(a.t11)
            div = P.divisions(d11, a.gadm_pak)
            mix, pop = P.division_mixes(d11, langs, div)
            sci = D.sci_regions(a.sci, cc, g2d, lambda x, m=mix: x if x in m else None, "FR")
            major = {g: {r_ for r_, m in mix.items() if m.get(g, 0) / sum(m.values()) > 0.5} for g in C.PAK_FACTOR}
            rows_for(code, D.county_mixes(sci, mix, pop, {r_: C.PAK_FACTOR[g] for g in C.PAK_FACTOR for r_ in major[g]}),
                     "PBS 2023 census Table 11 by division (D-055; Pashtun and Sindhi factors from US data). "
                     f"{sciopt}. Weights: RP 2022 born in Pakistan", "2023")
        elif iso == "LBN":
            mix, pop = D.lebanon(D.DATA / "lbn_cazas_voters_2022.csv")
            sci = D.sci_regions(a.sci, cc, g2d, lambda x: D.LBN_SCI.get(x), "FR")
            rows_for(code, D.county_mixes(sci, mix, pop),
                     f"2022 voter roll by caza and confession (D-054). {sciopt}. Weights: RP 2022 born in Lebanon", "2022")
        elif iso == "LKA":
            mix, pop = lka_districts(a.lka)
            gn = {k: norm(v) for k, v in gadm_names(a.gadm1 / "gadm41_LKA_1.json.zip", 1).items()}
            sci = D.sci_regions(a.sci, cc, g2d, lambda x: gn.get(".".join(x.split(".")[:2]) + "_1"), "FR")
            rows_for(code, D.county_mixes(sci, mix, pop),
                     "Department of Census and Statistics, Census of Population and Housing 2024, Table 6.1.11, ethnic "
                     f"group by district. {sciopt}. Weights: RP 2022 born in Sri Lanka", "2024")
        elif iso == "IND":
            mix, pop = ind_states(a.c16)
            gn = {k: norm(v) for k, v in gadm_names(a.gadm1 / "gadm41_IND_1.json.zip", 1).items()}
            alias = {"andamanandnicobar": "andamanandnicobarislands", "nctofdelhi": "nctofdelhi", "odisha": "odisha"}
            sci = D.sci_regions(a.sci, cc, g2d,
                                lambda x: alias.get(gn.get(".".join(x.split(".")[:2]) + "_1"),
                                                    gn.get(".".join(x.split(".")[:2]) + "_1")), "FR")
            miss = sorted(set(sci.r) - set(mix))
            if miss:
                raise SystemExit(f"IND: SCI states without C-16 rows: {miss}")
            rows_for(code, D.county_mixes(sci, mix, pop),
                     "Census of India 2011 C-16 mother tongue by state, through sources/IND/crosswalk.csv (Telangana: "
                     f"undivided Andhra Pradesh). {sciopt}. Weights: RP 2022 born in India", "2011")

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
    write_placeholders()
    print(f"wrote {OUT.relative_to(ROOT)} ({len(out)} rows), FRA overrides and crosswalk rows for "
          + ", ".join(v[0] for v in ORIGINS.values()))


def _gadm_fra(path: Path) -> dict:
    import geopandas as gpd
    with zipfile.ZipFile(path) as z:
        g = gpd.read_file(io.BytesIO(z.read(z.namelist()[0])))
    return dict(zip(g.GID_2, g.CC_2))


def write_placeholders():
    """FRA overrides (what sources/FRA/adapter.py crosswalk reads) and the matching crosswalk rows."""
    raw = D.DIASPORA.read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    rd = csv.DictReader(io.StringIO(raw, newline=""))
    isos = {v[0]: v[2] for v in ORIGINS.values()}
    keep = [r for r in rd if not (r["destination_iso3"] == "FRA" and r["origin_iso3"] in isos)]
    for iso, ph in isos.items():
        keep.append(dict(destination_iso3="FRA", origin_iso3=iso, group_id=ph, share="1",
                         source_citation=f"{TAG}: kept as {ph} and split by département in taxonomy/overlays/convert_fra_diaspora.csv",
                         note=f"{TAG}: placeholder; the convert rows give the mix"))
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=rd.fieldnames, lineterminator=nl)
    w.writeheader()
    w.writerows(keep)
    D.DIASPORA.write_bytes(buf.getvalue().encode("utf-8"))
    raw = XW.read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    rd = csv.DictReader(io.StringIO(raw, newline=""))
    rows, done = [], set()
    for r in rd:
        code = r["source_code"][3:]
        if code in ORIGINS:
            if code not in done:
                rows.append({**r, "group_id": ORIGINS[code][2], "share": "1.0", "confidence": "medium",
                             "note": f"origin_mix({ORIGINS[code][0]}): {TAG} placeholder (taxonomy/diaspora_overrides.csv)"})
                done.add(code)
            continue
        rows.append(r)
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=rd.fieldnames, lineterminator=nl)
    w.writeheader()
    w.writerows(rows)
    XW.write_bytes(buf.getvalue().encode("utf-8"))


if __name__ == "__main__":
    main()
