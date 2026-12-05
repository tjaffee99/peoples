"""Origin-region models shared by the European diaspora generators (France D-059, Belgium and Sweden D-060).

model(iso, inp, leaf, friend, u2f) gives, for each destination area, the mix of the origin regions its
people are tied to: region mixes weighted by population x Meta's Social Connectedness Index (SCI)
between the area and the region (as for the US, Canada and the UK: D-054, D-055, D-057, D-058).
`u2f` maps the SCI friend id (GADM 3.6 level 2 of the destination) to the area key; `inp` holds the
input paths (see INPUTS).

Region mixes:
- Senegal, Mali, Côte d'Ivoire, Cameroon, Guinea: Afrobarometer ethnic group by region (Senegal round 9,
  2022; the others round 10, 2024), weighted; regions sized by their weighted sample share.
- Nigeria, Ghana, Ethiopia: D-054 (Afrobarometer R8/R9 by state with the northern factor; Ghana 2021
  census by region; CSA 2007 census by region).
- Pakistan: D-055 (2023 census divisions; Pashtun and Sindhi factors fitted to US data).
- Lebanon: D-054 (2022 voter roll by caza and confession).
- Sri Lanka: 2024 census, Table 6.1.11, ethnic group by district.
- India: 2011 census C-16 mother tongue by state, through sources/IND/crosswalk.csv (Telangana takes
  undivided Andhra Pradesh).
- Morocco: HCP RGPH 2014 "Indicateurs communaux", local languages used (Tachelhit, Tamazight, Tarifit,
  Hassania; % of the population) by province, folded into the GADM 3.6 provinces of the SCI (provinces
  created since 2009 go to the province they were cut from, PARENT); the rest of each province is
  counted as Moroccan Arab. The same 2014 split is what the MAR build uses for the Amazigh varieties.
"""
from __future__ import annotations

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
# ISO3 -> SCI country code, placeholder leaf
PLACEHOLDER = {"SEN": ("SN", "waf.senegalese_unspecified"), "MLI": ("ML", "waf.malian_unspecified"),
               "CIV": ("CI", "waf.ivorian_unspecified"), "CMR": ("CM", "bnt.cameroonian_unspecified"),
               "GIN": ("GN", "waf.guinean_unspecified"), "NGA": ("NG", "waf.nigerian_unspecified"),
               "GHA": ("GH", "waf.ghanaian_unspecified"), "ETH": ("ET", "horn.ethiopian_unspecified"),
               "PAK": ("PK", "sas.pakistani_unspecified"), "LBN": ("LB", "mena.lebanese.unspecified"),
               "LKA": ("LK", "sas.sri_lankan_unspecified"), "IND": ("IN", "sas.indian_unspecified"),
               "MAR": ("MA", "mena.moroccan_unspecified")}
INPUTS = {
    "sci": "SCI rows (user country, friend country, user region, friend region, sci) for the destination",
    "gadm1": "folder with gadm41_<ISO>_1.json.zip for SEN MLI CMR GIN IND LKA, gadm41_CIV_2 and gadm41_MAR_2",
    "afb": "folder with sen_r9.sav, mli_r10.sav, cdi_r10.sav, cam_r10.sav, gui_r10.sav, nig_r8.sav, nig_r9.sav",
    "lka": "Table 6.1.11 as text (pdftotext -layout of the 2024 census final report, CPH2024_Final_Eng.pdf)",
    "c16": "state rows of India's 2011 C-16 (st,state,mt,name,total)",
    "t11": "PBS 2023 census Table 11 folder (D-055)",
    "gadm-pak": "gadm41_PAK_3.json.zip",
    "gha": "Ghana 2021 census population by region (D-054 regions.csv)",
    "hcp": "RGPH 2014 Indicateurs communaux, individus (xlsx, https://rgph2014.hcp.ma/file/190479/)",
}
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
LKA_COLS = ["sas.sinhalese", "dsa.sri_lankan_tamil", "dsa.malaiyaha_tamil", "dsa.sri_lankan_moor", "mix.burgher", "aun.malay"]
# RGPH 2014 provinces created since GADM 3.6's division -> the province they were cut from (normalised names)
PARENT = {"driouch": "nador", "guercif": "taza", "berkane": "berkanetaourirt", "taourirt": "berkanetaourirt",
          "midelt": "khenifra", "tinghir": "ouarzazate", "sidiifni": "tiznit", "fquihbensalah": "benimellal",
          "sidibennour": "eljadida", "berrechid": "settat", "rehamna": "elkelaadessraghna", "youssoufia": "safi",
          "sidislimane": "kenitra", "ouezzane": "sidikacem", "mediouna": "casablanca", "nouaceur": "casablanca",
          "mdiqfnideq": "tetouan", "moulayyacoub": "zouaghamoulayyacoub", "mohammadia": "mohammedia",
          "tarfaya": "laayoune", "boujdour": "laayoune", "essemara": "laayoune", "aousserd": "laayoune",
          "ouededdahab": "laayoune"}
MAR_COLS = {"tarif": "mena.riffian", "tach": "mena.shilha", "tamz": "mena.central_atlas_amazigh", "hass": "mena.sahrawi"}


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.replace("\xa0", " ").strip()).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z]", "", s)


def gadm_names(path: Path, level: int) -> dict:
    import geopandas as gpd
    with zipfile.ZipFile(path) as z:
        g = gpd.read_file(io.BytesIO(z.read(z.namelist()[0])))
    return {r[f"GID_{level}"]: r[f"NAME_{level}"] for _, r in g.iterrows()}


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


def morocco(path: Path, gadm2: Path) -> tuple[dict, dict, dict]:
    """Province mixes from RGPH 2014 local languages, folded into GADM 3.6 provinces; also GID_2 -> key."""
    d = pd.read_excel(path, "Indic.Ensemble", header=None, skiprows=3)
    d = d[[6, 7, 9, 47, 48, 49, 50]]
    d.columns = ["code", "name", "pop", "tach", "tamz", "tarif", "hass"]
    d = d[d.code.notna()].copy()
    d = d[d.code.astype(str).str.strip(".").str.count(r"\.") == 1]
    gid = {g: norm(n) for g, n in gadm_names(gadm2, 2).items()}
    keys = set(gid.values())
    mix, pop = collections.defaultdict(collections.Counter), collections.Counter()
    for _, r in d.iterrows():
        k = norm(str(r["name"]).split(":", 1)[-1])
        k = PARENT.get(k, k)
        if k not in keys:
            raise SystemExit(f"RGPH 2014 province without GADM match: {r['name']}")
        n = float(r["pop"])
        sh = {g: float(r[c]) / 100 for c, g in MAR_COLS.items()}
        for g, s in sh.items():
            mix[k][g] += n * s
        mix[k]["mena.moroccan_arab"] += n * max(0.0, 1 - sum(sh.values()))
        pop[k] += n
    if set(pop) != keys:
        raise SystemExit(f"GADM provinces without RGPH 2014 rows: {sorted(keys - set(pop))}")
    return {k: dict(v) for k, v in mix.items()}, dict(pop), gid


def model(iso: str, inp, leaf: set, friend: str, u2f, factor: dict | None = None) -> tuple[pd.DataFrame, str, str]:
    """Area x leaf mix for one origin, with the region-data citation and its year. `factor` (Morocco only)
    multiplies the weight of the named regions (normalised GADM names)."""
    cc = PLACEHOLDER[iso][0]
    a1 = lambda x: ".".join(x.split(".")[:2]) + "_1"     # GADM-2 id -> its GADM-1 id
    def sci(region_of):
        s = D.sci_regions(inp.sci, cc, u2f, region_of, friend)
        if s.empty:
            raise SystemExit(f"{iso}: no SCI rows with friend country {friend}")
        return s
    if iso in AFB:
        f, var, rnd, labels = AFB[iso]
        mix, pop = afb_mixes(inp.afb / f, var, labels, leaf)
        lvl = 2 if iso == "CIV" else 1
        reg = {g: REGION_ALIAS.get(norm(n), norm(n)) for g, n in gadm_names(inp.gadm1 / f"gadm41_{iso}_{lvl}.json.zip", lvl).items()}
        miss = sorted(set(mix) - set(reg.values()))
        if miss:
            raise SystemExit(f"{iso}: Afrobarometer regions without GADM match: {miss}")
        key = a1 if lvl == 1 else (lambda x: x)
        return D.county_mixes(sci(lambda x: reg.get(key(x))), mix, pop), \
            f"Afrobarometer {iso} {rnd}, ethnic group by region (weighted)", rnd[-5:-1]
    if iso == "NGA":
        mix, pop, zone = D.nigeria([inp.afb / "nig_r8.sav", inp.afb / "nig_r9.sav"], leaf)
        reg = {g: D.norm(n).upper().replace("FEDERALCAPITALTERRITORY", "FCT") for g, n in _names("NGA").items()}
        return D.county_mixes(sci(lambda x: reg.get(a1(x))), mix, pop, {s: C.NGA_NORTH for s, z in zone.items() if z in ("NW", "NE")}), \
            f"Afrobarometer Nigeria R8/R9 by state (D-054, northern factor {C.NGA_NORTH} from US data)", "2022"
    if iso == "GHA":
        mix, pop = D.ghana(inp.gha)
        reg = {g: D.norm(n) for g, n in _names("GHA").items()}
        return D.county_mixes(sci(lambda x: reg.get(x.split(".")[0] + "_2")), mix, pop), \
            "Ghana 2021 census by region (D-054)", "2021"
    if iso == "ETH":
        mix, pop = D.ethiopia(D.DATA / "eth_regions_2007.csv")
        reg = {g: D.ETH_GADM.get(D.norm(n), D.norm(n)) for g, n in _names("ETH").items()}
        return D.county_mixes(sci(lambda x: reg.get(a1(x))), mix, pop), "CSA 2007 census by region (D-054)", "2007"
    if iso == "PAK":
        d11, langs = P.table11(inp.t11)
        mix, pop = P.division_mixes(d11, langs, P.divisions(d11, inp.gadm_pak))
        major = {g: {r for r, m in mix.items() if m.get(g, 0) / sum(m.values()) > 0.5} for g in C.PAK_FACTOR}
        return D.county_mixes(sci(lambda x: x if x in mix else None), mix, pop,
                              {r: C.PAK_FACTOR[g] for g in C.PAK_FACTOR for r in major[g]}), \
            "PBS 2023 census Table 11 by division (D-055; Pashtun and Sindhi factors from US data)", "2023"
    if iso == "LBN":
        mix, pop = D.lebanon(D.DATA / "lbn_cazas_voters_2022.csv")
        return D.county_mixes(sci(lambda x: D.LBN_SCI.get(x)), mix, pop), \
            "2022 voter roll by caza and confession (D-054)", "2022"
    if iso == "LKA":
        mix, pop = lka_districts(inp.lka)
        gn = {k: norm(v) for k, v in gadm_names(inp.gadm1 / "gadm41_LKA_1.json.zip", 1).items()}
        return D.county_mixes(sci(lambda x: gn.get(a1(x))), mix, pop), \
            "Department of Census and Statistics, Census of Population and Housing 2024, Table 6.1.11, ethnic group by district", "2024"
    if iso == "IND":
        mix, pop = ind_states(inp.c16)
        gn = {k: norm(v) for k, v in gadm_names(inp.gadm1 / "gadm41_IND_1.json.zip", 1).items()}
        alias = {"andamanandnicobar": "andamanandnicobarislands"}
        S = sci(lambda x: alias.get(gn.get(a1(x)), gn.get(a1(x))))
        miss = sorted(set(S.r) - set(mix))
        if miss:
            raise SystemExit(f"IND: SCI states without C-16 rows: {miss}")
        return D.county_mixes(S, mix, pop), \
            "Census of India 2011 C-16 mother tongue by state, through sources/IND/crosswalk.csv (Telangana: undivided Andhra Pradesh)", "2011"
    if iso == "MAR":
        mix, pop, gid = morocco(inp.hcp, inp.gadm1 / "gadm41_MAR_2.json.zip")
        return D.county_mixes(sci(lambda x: gid.get(x)), mix, pop, factor), \
            "HCP RGPH 2014 Indicateurs communaux, local languages used by province (Tarifit, Tachelhit, Tamazight, Hassania; the rest Moroccan Arab)", "2014"
    raise KeyError(iso)


def _names(iso: str) -> dict:
    with (D.DATA / f"gadm41_{iso}_1_names.tsv").open() as f:
        return dict(csv.reader(f, delimiter="\t"))


def set_placeholders(dest: str, tag: str, isos: list[str], xw: Path, code_of, what: str, convert_file: str):
    """Destination overrides (what the adapter's crosswalk command reads) set to the placeholders, and the
    matching crosswalk rows collapsed to one placeholder row per source code (code_of(source_code) -> ISO3),
    as the adapter's crosswalk command would write them."""
    raw = D.DIASPORA.read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    rd = csv.DictReader(io.StringIO(raw, newline=""))
    keep = [r for r in rd if not (r["destination_iso3"] == dest and r["origin_iso3"] in isos)]
    for iso in isos:
        ph = PLACEHOLDER[iso][1]
        keep.append(dict(destination_iso3=dest, origin_iso3=iso, group_id=ph, share="1",
                         source_citation=f"{tag}: kept as {ph} and split by {what} in taxonomy/overlays/{convert_file}",
                         note=f"{tag}: placeholder; the convert rows give the mix"))
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=rd.fieldnames, lineterminator=nl)
    w.writeheader()
    w.writerows(keep)
    D.DIASPORA.write_bytes(buf.getvalue().encode("utf-8"))
    raw = xw.read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    rd = csv.DictReader(io.StringIO(raw, newline=""))
    rows, done = [], set()
    for r in rd:
        iso = code_of(r["source_code"])
        if iso in isos:
            if r["source_code"] not in done:
                rows.append({**r, "group_id": PLACEHOLDER[iso][1], "share": "1.0"})
                done.add(r["source_code"])
            continue
        rows.append(r)
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=rd.fieldnames, lineterminator=nl)
    w.writeheader()
    w.writerows(rows)
    xw.write_bytes(buf.getvalue().encode("utf-8"))
