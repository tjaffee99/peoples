"""China: 2020 census province x nationality totals, placed by county with the 2000 census.

Counts: China Population Census Yearbook 2020, table 1-4 "各地区分性别、民族的人口" (A0104.xls),
56 nationalities + "undetermined" + naturalised foreigners for the 31 mainland provinces
(Hong Kong, Macau and Taiwan are separate WorldPop countries).

Placement (city detail, Dec 2026): the 2000 census county tables (China Data Lab, "2000 Population
Census Data Assembly", table A0106, Harvard Dataverse, CC0: 2,859 counties x 58 nationalities)
and the China Data Lab county polygons with GB codes and 2000/2010 census populations
(doi:10.7910/DVN/VKGEBX, CC0). In each province the county x nationality table is fitted by IPF
(pipeline.model_tier4.ipf) to
- rows: each county's 2025 grid population (what the build scales each unit to), and
- columns: the province's 2020 counts by nationality (scaled to the province's grid population),
so province totals by nationality are exactly the 2020 census's (as before) and the 2000 table
only shapes the distribution between counties. Every county seed is blended with 1% of the
province's 2020 mix (people of every nationality can appear anywhere; 2020 migrants).

Matching 2000 table counties to polygons (`match_counties`): GB code, then Chinese or pinyin name
within the province, then the polygon's own 2000 census population, which equals the sum of the
table counties it contains (county->district renamings, merged districts). 33 polygons are a
whole city's districts ("市辖区"); inside them the current districts (geoBoundaries ADM3, OSM)
become units, seeded by the 2000 district of the same name (else the city's mix) and fitted to
the city's counts (`fit`). Hainan's 2000 table is empty for 11 counties (the Li and Miao areas
and the west coast): they form one 'rest' unit, seeded with the province's 2020 mix at its 2000
size minus the counted counties' 2000 counts.

Inside each unit the counts are placed by GREG homelands and urban cells
(pipeline.regions_lean.model_regions, D-020), as the provinces were before.
"""
from __future__ import annotations

import gzip
import itertools
import json
import re
from difflib import SequenceMatcher
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
RAW = ROOT / "data" / "raw" / "chn"
FINE = RAW / "fine"
ISO3 = "CHN"
SOURCE_ID = "CHN"
YEAR = 2020
EPS = 0.01          # share of the province's 2020 mix blended into every seed row

# Yearbook province label (spaces removed) -> ISO 3166-2 (Natural Earth iso_3166_2)
PROVINCES = {
    "北京": "CN-BJ", "天津": "CN-TJ", "河北": "CN-HE", "山西": "CN-SX", "内蒙古": "CN-NM",
    "辽宁": "CN-LN", "吉林": "CN-JL", "黑龙江": "CN-HL", "上海": "CN-SH", "江苏": "CN-JS",
    "浙江": "CN-ZJ", "安徽": "CN-AH", "福建": "CN-FJ", "江西": "CN-JX", "山东": "CN-SD",
    "河南": "CN-HA", "湖北": "CN-HB", "湖南": "CN-HN", "广东": "CN-GD", "广西": "CN-GX",
    "海南": "CN-HI", "重庆": "CN-CQ", "四川": "CN-SC", "贵州": "CN-GZ", "云南": "CN-YN",
    "西藏": "CN-XZ", "陕西": "CN-SN", "甘肃": "CN-GS", "青海": "CN-QH", "宁夏": "CN-NX",
    "新疆": "CN-XJ",
}
# GB province code (first two digits of a county code) -> ISO 3166-2
GB_PROV = {"11": "CN-BJ", "12": "CN-TJ", "13": "CN-HE", "14": "CN-SX", "15": "CN-NM", "21": "CN-LN", "22": "CN-JL",
           "23": "CN-HL", "31": "CN-SH", "32": "CN-JS", "33": "CN-ZJ", "34": "CN-AH", "35": "CN-FJ", "36": "CN-JX",
           "37": "CN-SD", "41": "CN-HA", "42": "CN-HB", "43": "CN-HN", "44": "CN-GD", "45": "CN-GX", "46": "CN-HI",
           "50": "CN-CQ", "51": "CN-SC", "52": "CN-GZ", "53": "CN-YN", "54": "CN-XZ", "61": "CN-SN", "62": "CN-GS",
           "63": "CN-QH", "64": "CN-NX", "65": "CN-XJ"}
# Table counties whose pinyin name is garbled in the 2000 file: (province, block index) -> GB code
GARBLED = {("42", 2): "420104",    # 硚口区 (Wuhan)
           ("42", 30): "420505"}   # 猇亭区 (Yichang)
# 2000 district name -> current (geoBoundaries) district name, both normalised, inside merged city polygons
DISTRICT_ALIAS = {"shayibake": "saybagh", "wulumuqixinshiqu": "xinshi", "lvyuan": "luyuan", "fanyu": "panyu",
                  "panzhihuadongqu": "dong", "panzhihuaxiqu": "xi", "xiangyang": "xiangzhou",
                  "hangzhoushangcheng": "shangcheng", "hangzhouxiacheng": "xiacheng", "nanningjiangnan": "jiangnan",
                  "liuzhouchengzhong": "chengzhong", "beiguanqu": "beiguan", "yuanhuiqu": "yuanhui",
                  # districts merged or renamed after 2000 (successor that holds most of the old district)
                  "yinchuanchengqu": "xingqing", "yinchuanxinchengqu": "xixia", "yinchuanjiaoqu": "jinfeng",
                  "nanningxincheng": "qingxiu", "nanningyongxin": "xixiangtang", "zhongshi": "luyang",
                  "canglang": "gusu", "pingjiang": "gusu", "jinchang": "gusu", "chongan": "liangxi",
                  "nanchang": "liangxi", "beitang": "liangxi"}
DISTRICT_ALIAS_CITY = {("650101", "dongshan"): "midong",          # Ürümqi: Dongshan became Midong (2007),
                       ("650101", "nanquan"): "dabancheng",       # Nanquan became Dabancheng
                       ("650101", "wulumuqixian"): "rmqi"}        # Ürümqi County ("Ürümqi" loses its ü)


def crosswalk() -> pd.DataFrame:
    return pd.read_csv(HERE / "crosswalk.csv", dtype=str, keep_default_na=False).assign(share=lambda d: d.share.astype(float))


def read_table() -> pd.DataFrame:
    """Long table: unit_id, source_code, n (both sexes). Checks every province sums to its total."""
    d = pd.read_excel(RAW / "A0104.xls", header=None)
    cols = {i: str(d.iloc[3, i]).replace(" ", "") for i in range(1, d.shape[1], 3)}
    assert cols[1] == "合计" and len(cols) == 59, cols
    rows = []
    for r in range(6, d.shape[0]):
        name = d.iloc[r, 0]
        if not isinstance(name, str):
            continue
        name = name.replace(" ", "").replace("　", "")
        if name == "全国":
            continue
        code = PROVINCES[name]
        total = int(d.iloc[r, 1])
        vals = {cols[i]: int(d.iloc[r, i]) for i in cols if i != 1}
        if sum(vals.values()) != total:
            raise ValueError(f"{name}: groups sum {sum(vals.values())} != total {total}")
        rows += [(code, k, v) for k, v in vals.items()]
    out = pd.DataFrame(rows, columns=["unit_id", "source_code", "n"])
    if out.unit_id.nunique() != 31:
        raise ValueError("expected 31 provinces")
    return out


# ---------------------------------------------------------------- 2000 census, county level

def table2000() -> tuple[pd.DataFrame, np.ndarray]:
    """County rows of the 31 A0106 tables: (pp, blk, name, code, ch) and an (n x 58) array of persons
    by nationality in the A0104 order (Han, 55 minorities, undetermined, naturalised).

    The files list each county as a 'Total' row followed by its townships; a few counties (Hainan)
    have township rows only, or none. County names are aligned with the GB codes listed in the
    dataset descriptions (same order, a few counties missing from the list)."""
    meta = json.loads((FINE / "chn2000_township_nationality_meta.json").read_text())
    pat = re.compile(r"([A-Z][A-Za-z0-9'’ \.\-\(\)]*?)\s+(\S+?)\s*\((\d{6})\)")
    out, vals = [], []
    for m in sorted(meta, key=lambda m: m["file"]):
        pp = m["file"][1:3]
        desc = pat.findall(m["description"])
        with gzip.open(FINE / (m["file"] + ".gz"), "rt", encoding="latin-1") as f:
            t = pd.read_csv(f, sep="\t", dtype=str, quoting=3)
        t = t[t.V1.notna()].reset_index(drop=True)          # one broken township line in Zhejiang
        t["V1"] = t.V1.str.strip()
        t["V2"] = t.V2.fillna("").str.strip()
        v = t[[f"V{i}" for i in range(3, 180, 3)]].apply(pd.to_numeric, errors="coerce").fillna(0).to_numpy()
        blk = ((t.V1 != t.V1.shift()) | (t.V2 == "Total")).cumsum().to_numpy()
        names, rows = [], []
        for b in np.unique(blk):
            sel = blk == b
            tot = t.V2.to_numpy()[sel] == "Total"
            rows.append(v[sel][tot][0] if tot.any() else v[sel].sum(0))
            names.append(t.V1.to_numpy()[sel][0])
        sm = SequenceMatcher(None, names, [d[0].strip() for d in desc], autojunk=False)
        code = {}
        for op, a0, a1, b0, b1 in sm.get_opcodes():
            if op in ("equal", "replace") and a1 - a0 == b1 - b0:
                code.update({a0 + i: desc[b0 + i] for i in range(a1 - a0)})
        for i, (n, r) in enumerate(zip(names, rows)):
            d = code.get(i)
            out.append(dict(pp=pp, blk=i, name=n, code=GARBLED.get((pp, i)) or (d[2] if d else None), ch=d[1] if d else None))
            vals.append(r)
    tab = pd.DataFrame(out)
    V = np.array(vals, dtype=np.float64)
    if not np.allclose(V[:, 1:].sum(1), V[:, 0]):
        raise ValueError("2000 table: nationalities do not sum to county totals")
    keep = V[:, 0] > 0                                          # Hainan's 14 empty counties
    return tab[keep].reset_index(drop=True), V[keep, 1:]


def counties() -> gpd.GeoDataFrame:
    g = gpd.read_file(FINE / "county0010" / "county0010.gpkg")
    g["pp"] = g.GBCounty.str[:2]
    g["pop00"] = g.A101004_00.fillna(0).astype(np.int64)
    g["geometry"] = g.geometry.make_valid()
    return g


def match_counties(tab: pd.DataFrame, tot: np.ndarray, g: gpd.GeoDataFrame) -> pd.Series:
    """GB code of the polygon that holds each table county (NaN if none found)."""
    norm = lambda s: re.sub(r"[^A-Z]", "", str(s).upper())
    rem = dict(zip(g.GBCounty, g.pop00))
    gen = g.assign(EN=g.County_EN.map(norm))
    poly: dict[int, str] = {}

    def take(i, p):
        poly[i] = p
        rem[p] -= int(tot[i])
    for i, x in tab.iterrows():                                 # 1. GB code
        if isinstance(x.code, str) and rem.get(x.code, -1) >= tot[i]:
            take(i, x.code)
    for i, x in tab.iterrows():                                 # 2. name within the province
        if i in poly:
            continue
        c = gen[(gen.pp == x.pp) & ((gen.County_CH == x.ch) | (gen.EN == norm(x["name"])))]
        c = c[c.GBCounty.map(rem) >= tot[i]]
        if len(c) == 1:
            take(i, c.GBCounty.iloc[0])
    # 3. a polygon's remaining 2000 population = the sum of some unmatched counties of its province
    #    (single counties and small sets, else all unmatched counties of one 2000 prefecture)
    for pp, grp in tab[~tab.index.isin(list(poly))].groupby("pp"):
        for p in sorted((p for p in g.GBCounty[g.pp == pp] if rem[p] > 0), key=lambda p: rem[p]):
            left = [i for i in grp.index if i not in poly]
            found = None
            for k in range(1, min(len(left), 5) + 1):
                found = next((s for s in itertools.combinations(left, k) if sum(int(tot[i]) for i in s) == rem[p]), None)
                if found:
                    break
            if found is None and left:
                pref = pd.Series(left).groupby(tab.loc[left, "code"].fillna("").str[:4].to_numpy())
                found = next((list(s) for _, s in pref if sum(int(tot[i]) for i in s) == rem[p]), None)
            for i in found or ():
                take(i, p)
    return pd.Series(poly, dtype=object).reindex(tab.index)


def _norm_district(s: str) -> str:
    return re.sub(r"[^a-z]", "", re.sub(r" (District|County|City|Banner)$", "", str(s)).lower())


def city_districts(g: gpd.GeoDataFrame, merged: list[str], tab: pd.DataFrame, V: np.ndarray) -> tuple[gpd.GeoDataFrame, dict]:
    """Current districts (geoBoundaries ADM3, OSM 2017) inside polygons that hold a whole city's
    districts, clipped to the polygon, plus the uncovered rest. Returns the pieces
    (unit_id '<city code>/<district>', parent, dname, geometry) and {unit_id: 2000 seed or None}."""
    a = gpd.read_file(RAW / "geoBoundaries-CHN-ADM3.geojson")[["shapeName", "shapeID", "geometry"]]
    a["geometry"] = a.geometry.make_valid()
    rp = a.set_geometry(a.geometry.representative_point())
    m = g[g.GBCounty.isin(merged)][["GBCounty", "geometry"]]
    j = gpd.sjoin(rp, m, predicate="within")[["shapeID", "GBCounty"]]
    pieces, seed = [], {}
    for code, sub in j.groupby("GBCounty"):
        mpoly = m[m.GBCounty == code].geometry.iloc[0]
        names: dict[str, list[int]] = {}
        for i in tab.index[tab.poly == code]:
            n0 = _norm_district(tab.at[i, "name"])
            n = DISTRICT_ALIAS_CITY.get((code, n0)) or DISTRICT_ALIAS.get(n0) or n0
            names.setdefault(n, []).append(i)
        covered = None
        for r in a[a.shapeID.isin(sub.shapeID)].itertuples(index=False):
            geom = r.geometry.intersection(mpoly)
            if geom.is_empty or geom.area < 1e-6:
                continue
            key = _norm_district(r.shapeName)
            hit = names.get(key) or next((v for k, v in names.items() if len(key) >= 4 and k.endswith(key)), None)
            uid = f"{code}/{r.shapeName}"
            seed[uid] = V[hit].sum(0) if hit else None
            pieces.append((uid, code, r.shapeName, geom))
            covered = geom if covered is None else covered.union(geom)
        rest = mpoly.difference(covered) if covered is not None else mpoly
        if not rest.is_empty and rest.area > 1e-5:
            pieces.append((f"{code}/rest", code, "rest", rest))
            seed[f"{code}/rest"] = None
    out = gpd.GeoDataFrame(pd.DataFrame(pieces, columns=["unit_id", "parent", "dname", "geometry"]), geometry="geometry", crs=g.crs)
    return out, seed


def units_and_seeds() -> tuple[gpd.GeoDataFrame, dict, dict, dict]:
    """Units (county polygons, city districts, one 'rest' unit per province for polygons without
    2000 data) and their 2000 seeds. Returns (units, seed by unit or city code, 2000 population of
    each province's polygons, info)."""
    tab, V = table2000()
    g = counties()
    tot = V.sum(1)
    tab["poly"] = match_counties(tab, tot, g)
    um = tab.poly.isna().to_numpy()
    info = {"table_counties": int(len(tab)), "table_pop_2000": float(tot.sum()),
            "unmatched_table_counties": tab[um][["pp", "name"]].values.tolist(), "unmatched_table_pop": float(tot[um].sum())}
    if info["unmatched_table_pop"] > 0.001 * tot.sum():
        raise ValueError(f"too many unmatched 2000 counties: {info['unmatched_table_counties'][:20]}")
    seed: dict[str, np.ndarray | None] = {}
    have = tab.dropna(subset=["poly"]).groupby("poly").groups
    for p, idx in have.items():
        seed[p] = V[np.asarray(idx)].sum(0)
    merged = [p for p in g.GBCounty[g.County_CH.str.contains("市辖区")] if p in have and len(have[p]) >= 2]
    pieces, pseed = city_districts(g, merged, tab, V)
    split = set(pieces.parent)
    rows = []
    for r in g.itertuples(index=False):
        if r.GBCounty in split:
            continue
        counted = r.GBCounty in seed
        rows.append((r.GBCounty if counted else f"{r.pp}/rest", r.County_CH if counted else "rest", r.pp,
                     r.GBCounty if counted else "", r.geometry))
    u = gpd.GeoDataFrame(pd.DataFrame(rows, columns=["unit_id", "name", "pp", "parent", "geometry"]), geometry="geometry", crs=g.crs)
    u = u.dissolve(by="unit_id", aggfunc="first").reset_index()       # one 'rest' unit per province
    pieces["pp"] = pieces.parent.str[:2]
    pieces["name"] = pieces.parent.map(dict(zip(g.GBCounty, g.County_CH))) + "/" + pieces.dname
    u = gpd.GeoDataFrame(pd.concat([u, pieces[["unit_id", "name", "pp", "parent", "geometry"]]], ignore_index=True),
                         geometry="geometry", crs=g.crs)
    seed.update(pseed)
    info.update(merged_city_polygons=len(merged), city_district_units=int(len(pieces)),
                city_districts_seeded=int(sum(v is not None for v in pseed.values())),
                rest_units=sorted(x for x in u.unit_id if re.fullmatch(r"\d\d/rest", x)))
    pop00 = g.groupby("pp").pop00.sum().astype(float).to_dict()
    return u, seed, pop00, info


# ---------------------------------------------------------------- fitting

def fit(units: pd.DataFrame, seed: dict, P: np.ndarray, t2020: pd.DataFrame, codes: list[str], pop00: dict) -> np.ndarray:
    """Unit x nationality counts. Per province: IPF of the 2000 seeds (counties, the 'rest' unit,
    each split city as one row) to the rows' grid population and the province's 2020 counts; then
    each split city's row is shared among its districts by IPF (seed: the 2000 district's mix, else
    the city's, times the district's grid population)."""
    from pipeline.model_tier4 import ipf
    M = t2020.pivot(index="unit_id", columns="source_code", values="n").reindex(columns=codes).fillna(0)
    X = np.zeros((len(units), len(codes)))
    uid = units.unit_id.to_numpy()
    upp = units.pp.to_numpy()
    is_piece = units.unit_id.str.match(r"^\d{6}/").to_numpy()
    city = np.where(is_piece, units.parent.to_numpy(), "")
    for pp, iso in GB_PROV.items():
        share = M.loc[iso].to_numpy(dtype=np.float64)
        share = share / share.sum()
        sel = np.flatnonzero((upp == pp) & ~is_piece)
        cities = sorted(set(city[(upp == pp) & is_piece]))
        keys = [uid[i] for i in sel] + cities
        rows = np.array([P[i] for i in sel] + [P[city == c].sum() for c in cities])
        S = np.array([seed[k] if seed.get(k) is not None else np.zeros(len(codes)) for k in keys])
        rest = [j for j, k in enumerate(keys) if k.endswith("/rest")]
        if rest:   # the province's 2020 mix at its 2000 size, minus what the counted counties hold
            S[rest[0]] = np.clip(share * pop00[pp] - S.sum(0), 0, None)
        S = S + EPS * S.sum(1, keepdims=True) * share[None, :]
        Xp = ipf(S, rows, share * rows.sum())
        X[sel] = Xp[:len(sel)]
        for j, c in enumerate(cities, start=len(sel)):
            ps = np.flatnonzero(city == c)
            cmix = seed[c] / seed[c].sum()
            W = np.array([seed[uid[i]] / seed[uid[i]].sum() if seed.get(uid[i]) is not None else cmix for i in ps])
            W = (W + EPS * cmix[None, :]) * P[ps][:, None]
            X[ps] = ipf(W, P[ps], Xp[j])
    return X


def base_2000(units: pd.DataFrame, seed: dict, P: np.ndarray, pop00: dict) -> np.ndarray:
    """Each unit's 2000 census population (D-066): its own seed; a split city's district without its own 2000
    district its city's seed by grid share; a province's 'rest' unit the province's 2000 population less its
    counted units'. NaN where unknown (internal_migration skips those)."""
    uid = units.unit_id.to_numpy()
    upp = units.pp.to_numpy()
    is_piece = units.unit_id.str.match(r"^\d{6}/").to_numpy()
    city = np.where(is_piece, units.parent.to_numpy(), "")
    out = np.full(len(units), np.nan)
    for i, k in enumerate(uid):
        if seed.get(k) is not None:
            out[i] = float(np.sum(seed[k]))
        elif is_piece[i] and seed.get(city[i]) is not None:
            sel = city == city[i]
            have = np.array([seed.get(x) is not None for x in uid[sel]])
            own = sum(float(np.sum(seed[x])) for x in uid[sel] if seed.get(x) is not None)
            rest_p = P[sel][~have].sum()
            out[i] = max(float(np.sum(seed[city[i]])) - own, 0.0) * P[i] / rest_p if rest_p > 0 else np.nan
    for pp in set(upp):
        r = [i for i in np.flatnonzero(upp == pp) if uid[i].endswith("/rest")]
        if r and pp in pop00:
            counted = np.nansum(out[(upp == pp) & ~np.isin(np.arange(len(uid)), r)])
            out[r[0]] = max(float(pop00[pp]) - counted, 0.0) or np.nan
    return out


def run():
    from pipeline import cells as C
    from pipeline import regions_lean as RL
    t2020 = read_table()
    codes = list(dict.fromkeys(t2020.source_code))
    units, seed, pop00, info = units_and_seeds()
    cells = C.load_cells(ISO3)
    lab, finfo = RL.unit_labels(cells, units)
    P = np.bincount(lab, weights=cells.pop, minlength=len(units) + 1)[1:].astype(np.float64)
    del cells
    X = fit(units, seed, P, t2020, codes, pop00)
    xw = crosswalk().set_index("source_code")
    parts = []
    for j, c in enumerate(codes):
        nz = np.flatnonzero(X[:, j] > 1e-9)
        parts.append(pd.DataFrame({"unit_id": units.unit_id.to_numpy()[nz], "group_id": xw.at[c, "group_id"],
                                   "count": X[nz, j], "basis": xw.at[c, "basis"], "confidence": xw.at[c, "confidence"]}))
    counts = pd.concat(parts, ignore_index=True)
    counts["source_id"] = SOURCE_ID
    counts["year"] = YEAR
    units["admin_level"] = 3
    units["source_pop"] = P
    units["base_pop"] = base_2000(units, seed, P, pop00)     # D-066: growth since 2000 (internal_migration)
    holder = [lab]
    del lab
    res = RL.model_regions(ISO3, units[["unit_id", "name", "admin_level", "source_pop", "base_pop", "geometry"]], counts,
                           ulab=holder.pop())
    # Rows under one person (mostly the 1% seed blend spread over 9,000 classes x 58 groups: 72% of
    # rows, 32,000 people) become one person with probability = their count (seeded), so expected
    # totals are kept and the overlays handle a third of the rows (the build ran out of memory).
    c = res.counts
    small = (c["count"] < 1.0).to_numpy()
    u = np.random.default_rng(20261204).random(int(small.sum()))
    keep = np.ones(len(c), bool)
    keep[np.flatnonzero(small)] = u < c["count"].to_numpy()[small]
    c.loc[small, "count"] = 1.0
    res.counts = c[keep].reset_index(drop=True)
    pop = t2020.groupby("unit_id").n.sum()
    res.meta.update({
        "sources": ["NBS China Population Census Yearbook 2020, table 1-4 (A0104.xls)",
                    "China Data Lab, 2000 Population Census Data Assembly (31 provinces), table A0106 (Harvard Dataverse, CC0)",
                    "China Data Lab, China County Map with 2000-2010 Population Census Data (doi:10.7910/DVN/VKGEBX, CC0)"],
        "unit_level": (f"{int((~units.unit_id.str.contains('/')).sum())} county polygons, {info['city_district_units']} city districts, "
                       f"{len(info['rest_units'])} rest unit(s); counts = 2000 county mix fitted (IPF) to 2020 province totals by nationality"),
        "placement": "within-unit by GREG homelands (D-020)",
        "boundaries": "China Data Lab county polygons 2000-2010 (GB codes); geoBoundaries CHN ADM3 (OSM) districts inside merged city polygons",
        "source_total": int(pop.sum()), "county_match": info, "unit_fill": finfo,
        "units_without_cells": int((P == 0).sum()), "rows_under_one_person": int(small.sum()), "rows_kept": int(keep.sum()),
    })
    return res
