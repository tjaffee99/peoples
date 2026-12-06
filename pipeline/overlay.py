"""Cited overlays for groups that censuses miss or old maps misplace (owner audit 3; D-038).

Runs after `resolve`, before dots are placed, on the counts table (one row per unit label and leaf).
Each overlay moves people between groups inside a unit; unit totals never change.

1. Jews (taxonomy/overlays/jewish_countries.csv, jewish_regions.csv). Most censuses do not count
   Jews as an ethnic group, and the 1960s homeland map places Jewish communities that have since
   left (Iran, Iraq, Central Asia). Every country's Jewish total is set to DellaPergola's 2024
   core Jewish population (zero for countries he does not list), split into Ashkenazi, Sephardi,
   Mizrahi and other Jewish groups by the cited country shares.
   Where: where the data already count between half and twice the target, their distribution is
   kept and scaled. Otherwise the cited metro, city and region shares place them (cells within a radius
   of each place, weighted by population), and the rest goes to urban cells across the country.
   Who they replace: people of European and Middle Eastern groups, and vague answers, in the same
   unit (the census put Jews there); failing those, everyone in the unit. People removed because
   a country's count was too high go back to the unit's other groups.
2. White Latin Americans (latam_selfid.csv, latam_white_origin.csv). Where a census has no white
   category (Mexico, Chile, Colombia …), white people are inside "mestizo" or "no ethnic group".
   If the country's European total is below its cited self-identified white share, the gap is
   taken from mestizo, mixed and vague answers in proportion, unit by unit, and given the cited
   European origin mix (Spanish where no mix is cited). Never lowers a census count.
3. European minorities elsewhere (european_minorities.csv): raises the European total to the cited
   figure, in urban cells, taking from all groups in proportion. Never lowers a census count.

Moved people are recorded as basis `modelled`, confidence `low`, source `overlay:<name>`.
"""
from __future__ import annotations

import csv
import math
from functools import lru_cache

import numpy as np
import pandas as pd

from .paths import ROOT
from .taxonomy import load_groups, macro_groups

OV = ROOT / "taxonomy" / "overlays"
URBAN_CELL = 15.0          # people per 100 m cell (1,500 per km²): urban for spreading
RURAL_WEIGHT = 0.1
PEOPLE_PER_DOT_MIN = 100
# UN DESA stocks not used as floors: Libya's are far off the 2026 IOM DTM count (323k Palestinians
# listed against ~7k found); the DTM rows in refugees_by_country_2026_migration.csv are used instead.
DESA_FLOOR_SKIP = {"LBY"}
POST_CENSUS_ORIGINS = {"UKR", "VEN", "HKG"}
# PRT: its post-census newcomers (Ukrainians included) come from growth_since_census.csv instead, and its
# UN DESA Venezuela-born are mostly Luso-Venezuelan returnees (impl_uploads1, Dec 2026).
POST_CENSUS_SKIP = {"RUS", "BLR", "KAZ", "UKR", "VEN", "PRT"}
RADIUS_KM = {"city": 20.0, "metro": 45.0, "admin1": 160.0}
MAX_UNIT_SHARE = 0.95      # an overlay group may take at most this share of a unit (Hasidic tracts reach 90%+)


# ---------------------------------------------------------------- inputs

def _rows(name: str) -> list[dict]:
    """Rows of an overlay table. 'x.csv' also reads 'x_*.csv' (files written in parallel)."""
    p = OV / name
    files = ([p] if p.exists() else []) + sorted(p.parent.glob(p.stem + "_*.csv"))
    out = []
    for f in files:
        if f.name.endswith("_SOURCES.csv"):
            continue
        with f.open(encoding="utf-8-sig") as fh:
            out += list(csv.DictReader(fh))
    return out


def _f(x) -> float | None:
    try:
        return float(x) if str(x).strip() != "" else None
    except ValueError:
        return None


def _mix(spec: str) -> dict[str, float]:
    out = {}
    for part in (spec or "").split("|"):
        if ":" in part:
            g, w = part.split(":", 1)
            if _f(w):
                out[g.strip()] = float(w)
    return out


@lru_cache(maxsize=1)
def _tax():
    raw, _ = load_groups()
    kids: dict[str, list[str]] = {}
    for n in raw:
        if n["parent"]:
            kids.setdefault(n["parent"], []).append(n["id"])
    def leaves(x):
        return [x] if x not in kids else [l for k in kids[x] for l in leaves(k)]
    _, macro_of = macro_groups(raw)
    return set(leaves("mena.jewish")) | set(leaves("eeu.ashkenazi_jewish")), macro_of


@lru_cache(maxsize=1)
def jewish_targets() -> dict[str, dict[str, float]]:
    """iso3 -> {leaf: people}."""
    out = {}
    for r in _rows("jewish_countries.csv"):
        t = _f(r["core_jewish_pop"])
        if t is None:
            continue
        mix = {"mena.ashkenazi": _f(r["ashkenazi_share"]) or 0, "mena.sephardi": _f(r["sephardi_share"]) or 0,
               "mena.mizrahi": _f(r["mizrahi_share"]) or 0}
        other = _f(r["other_share"]) or 0
        om = _mix(r["other_group_ids"])
        if other and om:
            s = sum(om.values())
            for g, w in om.items():
                mix[g] = mix.get(g, 0) + other * w / s
        elif other:
            mix["mena.ashkenazi"] += other
        s = sum(mix.values()) or 1
        out[r["iso3"].upper()] = {g: t * w / s for g, w in mix.items() if w > 0}
    return out


@lru_cache(maxsize=1)
def jewish_places() -> dict[str, list[tuple[float, float, float | None, float]]]:
    """iso3 -> [(lon, lat, share or None, radius km)]."""
    out: dict[str, list] = {}
    for r in _rows("jewish_regions.csv"):
        lon, lat = _f(r["lon"]), _f(r["lat"])
        if lon is None or lat is None:
            continue
        out.setdefault(r["iso3"].upper(), []).append((lon, lat, _f(r["share_of_country"]), RADIUS_KM.get(r["place_type"].strip(), 45.0)))
    return out


FINE_SCALE = {"USA": 6_300_000 / 7_731_850}


@lru_cache(maxsize=1)
def jewish_places_fine() -> dict[str, list[tuple[float, float, float, float]]]:
    """iso3 -> [(lon, lat, people, radius km)] from community studies (jewish_places_fine.csv)."""
    out: dict[str, list] = {}
    for r in _rows("jewish_places_fine.csv"):
        lon, lat, n, rad = _f(r.get("lon")), _f(r.get("lat")), _f(r.get("people")), _f(r.get("radius_km"))
        if None not in (lon, lat, n) and n > 0:
            out.setdefault(r["iso3"].upper(), []).append((lon, lat, n, rad or 3.0))
    return out


def _km(lon1, lat1, lon2, lat2) -> float:
    return math.hypot((lon1 - lon2) * math.cos(math.radians((lat1 + lat2) / 2)) * 111.32, (lat1 - lat2) * 110.57)


def jewish_place_list(iso3: str, T: float) -> list[tuple[float, float, float | None, float]]:
    """Coarse metro/region shares plus fine neighbourhood counts. A neighbourhood's people are
    taken out of the coarse place whose circle contains it, so nobody is placed twice."""
    coarse = [list(p) for p in jewish_places().get(iso3, [])]
    fine = []
    # US community studies count a broader "Jewish community" (incl. partly Jewish) than the
    # core population the national total uses: scale by core / community (6.30M / 7.73M).
    scale = FINE_SCALE.get(iso3, 1.0)
    for lon, lat, n, rad in jewish_places_fine().get(iso3, []):
        share = min(n * scale / T, 1.0) if T > 0 else 0.0
        fine.append((lon, lat, share, rad))
        for p in coarse:
            if p[2] and _km(lon, lat, p[0], p[1]) <= p[3]:
                p[2] = max(0.0, p[2] - share)
                break
    return fine + [tuple(p) for p in coarse]


# ---------------------------------------------------------------- spatial helpers

def _mask(c: pd.DataFrame, pred) -> np.ndarray:
    """Row mask from a test on group ids, evaluated once per distinct group (tables run to tens of millions of rows)."""
    g = c["group_id"]
    if not isinstance(g.dtype, pd.CategoricalDtype):
        g = g.astype("category")
    cats = np.array([bool(pred(str(x))) for x in g.cat.categories] + [False])
    return cats[g.cat.codes.to_numpy()]      # code -1 (missing) maps to the trailing False


def _urban_by_label(cells, lab: np.ndarray, chunk: int = 20_000_000) -> pd.Series:
    """Sum over each label's cells of pop (urban cells) or pop × RURAL_WEIGHT (rural), in chunks."""
    nlab = int(lab.max()) + 1 if len(lab) else 1
    acc = np.zeros(nlab)
    for i in range(0, len(lab), chunk):
        p = cells.pop[i:i + chunk].astype(np.float64)
        acc += np.bincount(lab[i:i + chunk], weights=np.where(p >= URBAN_CELL, p, p * RURAL_WEIGHT), minlength=nlab)
    s = pd.Series(acc)
    return s[s > 0]


def _place_weights(cells, lab, places, factor: np.ndarray | None = None) -> pd.Series:
    """Label weights summing to 1: cited place shares over the cells near each place (by population),
    the rest over urban cells. Only the band of rows around each place is scanned (cells.idx is
    sorted row-major), so memory stays small even for the US grid (212 M cells)."""
    W = cells.shape[1]
    t = cells.transform
    nlab = int(lab.max()) + 1 if len(lab) else 1
    acc = np.zeros(nlab)

    def near(plon, plat, rkm):
        rc, cc = (plat - t.f) / t.e, (plon - t.c) / t.a
        dr = rkm / (110.57 * abs(t.e)); dc = rkm / (111.32 * max(0.05, math.cos(math.radians(plat))) * abs(t.a))
        r0, r1 = max(0, int(math.floor(rc - dr))), int(math.ceil(rc + dr))
        lo, hi = np.searchsorted(cells.idx, [r0 * W, (r1 + 1) * W])
        sub = cells.idx[lo:hi]
        rows, cols = sub // W, sub % W
        m = ((rows - rc) / dr) ** 2 + ((cols - cc) / dc) ** 2 <= 1.0
        return lo, hi, m

    used = 0.0
    unknown = []
    for plon, plat, share, rkm in places:
        if not share:
            unknown.append((plon, plat, rkm))
            continue
        lo, hi, m = near(plon, plat, rkm)
        v = np.bincount(lab[lo:hi][m], weights=cells.pop[lo:hi][m].astype(np.float64), minlength=nlab)
        if factor is not None and (v * factor).sum() > 0:      # no European share anywhere here: by population
            v = v * factor
        if v.sum() <= 0:
            continue
        acc += share * v / v.sum()
        used += share
    rest = max(0.0, 1.0 - used)
    if unknown and rest > 0:            # named places without a share: half the remainder, by population
        sub = np.zeros(nlab)
        for plon, plat, rkm in unknown:
            lo, hi, m = near(plon, plat, min(rkm, 25.0))
            sub += np.bincount(lab[lo:hi][m], weights=cells.pop[lo:hi][m].astype(np.float64), minlength=nlab)
        if factor is not None and (sub * factor).sum() > 0:
            sub = sub * factor
        if sub.sum() > 0:
            acc += rest * 0.5 * sub / sub.sum()
            rest *= 0.5
    if rest > 0:
        u = _urban_by_label(cells, lab)
        if factor is not None and (u * factor[u.index.to_numpy()]).sum() > 0:
            u = u * factor[u.index.to_numpy()]
        if u.sum() > 0:
            acc[u.index.to_numpy()] += rest * u.to_numpy() / u.sum()
    w = pd.Series(acc)
    w = w[w > 0]
    return w / w.sum() if w.sum() > 0 else w


def _cap(want: pd.Series, room: pd.Series) -> pd.Series:
    """Cap per-label wants at `room`, moving the excess to labels with room left (two passes)."""
    want = want.reindex(room.index, fill_value=0.0)
    total = want.sum()
    for _ in range(4):
        over = (want - room).clip(lower=0)
        if over.sum() < 1:
            break
        want = want - over
        free = (room - want).clip(lower=0)
        if free.sum() <= 0:
            break
        want = want + over.sum() * free / free.sum()
    return want * (total / want.sum()) if want.sum() > total else want


# ---------------------------------------------------------------- moving people

def _take(c: pd.DataFrame, amount: pd.Series, donor_mask: np.ndarray) -> tuple[pd.DataFrame, pd.Series]:
    """Remove `amount` (per label) from donor rows in proportion. Returns (table, amount not found)."""
    lab = c["label"].to_numpy()
    cnt = c["count"].to_numpy(dtype=float).copy()
    dsum = pd.Series(np.where(donor_mask, cnt, 0.0)).groupby(lab).sum()
    amt = amount.reindex(dsum.index, fill_value=0.0)
    f = (amt / dsum.where(dsum > 0)).fillna(0).clip(upper=1.0)
    fr = pd.Series(lab).map(f).fillna(0).to_numpy()
    cnt = np.where(donor_mask, cnt * (1 - fr), cnt)
    got = (dsum * f).reindex(amount.index, fill_value=0.0)
    c = c.assign(count=cnt)
    return c, (amount - got).clip(lower=0)


def _add(c: pd.DataFrame, per_label: pd.Series, mix: dict[str, float], source: str) -> pd.DataFrame:
    s = sum(mix.values())
    parts = []
    for g, w in mix.items():
        v = per_label * (w / s)
        v = v[v > 0]
        if len(v):
            parts.append(pd.DataFrame({"label": v.index.to_numpy(), "group_id": g, "count": v.to_numpy()}))
    if not parts:
        return c
    return _add_rows(c, pd.concat(parts, ignore_index=True), source)


def _add_rows(c: pd.DataFrame, add: pd.DataFrame, source: str) -> pd.DataFrame:
    """Append (label, group_id, count) rows as modelled, low-confidence rows from `source`."""
    add = add.assign(unit_id=add["label"].astype(str), basis="modelled", confidence="low", source_id=source, year=None)
    cols = c.columns
    for k in ("unit_id", "group_id", "basis", "confidence", "source_id"):
        if k in cols and isinstance(c[k].dtype, pd.CategoricalDtype):
            vals = pd.Index(pd.unique(add[k].astype(str)))
            c[k] = c[k].cat.add_categories(vals.difference(c[k].cat.categories))
            add[k] = pd.Categorical(add[k].astype(str), categories=c[k].cat.categories)
    return pd.concat([c, add[cols]], ignore_index=True)


def _swap_back(c: pd.DataFrame, per_label: pd.Series, per_group: pd.Series, exclude_labels=()) -> pd.DataFrame:
    """Give displaced people back: each group gains exactly `per_group`, preferably in the labels
    that lost the relocated group (`per_label`, fitted by iterative proportional fitting over the
    existing rows, ending on the group totals). A group with no rows there goes to its own rows
    elsewhere outside `exclude_labels`, or as new rows in `per_label`'s labels."""
    lab = c["label"].to_numpy()
    grp = c["group_id"].astype(str).to_numpy()
    cnt = c["count"].to_numpy(dtype=float)
    pg = per_group.rename(index=str)
    m = np.isin(lab, per_label.index.to_numpy()) & np.isin(grp, pg.index.to_numpy()) & (cnt > 0)
    idx = np.flatnonzero(m)
    add = np.zeros(len(c))
    if len(idx):
        L, G, w = lab[idx], grp[idx], cnt[idx]
        tl = pd.Series(L).map(per_label).to_numpy(dtype=float)
        tg = pd.Series(G).map(pg).to_numpy(dtype=float)
        x = w.copy()
        for _ in range(30):
            sl = pd.Series(x).groupby(L).transform("sum").to_numpy()
            x = x * tl / np.where(sl > 0, sl, 1)
            sg = pd.Series(x).groupby(G).transform("sum").to_numpy()
            x = x * tg / np.where(sg > 0, sg, 1)
        add[idx] = x
    done = pd.Series(add[idx], index=grp[idx]).groupby(level=0).sum() if len(idx) else pd.Series(dtype=float)
    miss = (pg - done.reindex(pg.index, fill_value=0.0)).clip(lower=0)
    miss = miss[miss > 1e-6]
    new_rows = []
    for g, amt in miss.items():
        mg = (grp == g) & (cnt > 0) & ~np.isin(lab, list(exclude_labels))
        if mg.any():
            add[mg] += amt * cnt[mg] / cnt[mg].sum()
        else:
            wl = per_label / per_label.sum()
            new_rows.append(pd.DataFrame({"label": wl.index.to_numpy(), "group_id": g, "count": wl.to_numpy() * amt}))
    c = c.assign(count=cnt + add)
    if new_rows:
        c = _add_rows(c, pd.concat(new_rows, ignore_index=True), "overlay:relocate")
    return c


def _give_back(c: pd.DataFrame, amount: pd.Series, mask_other: np.ndarray) -> pd.DataFrame:
    """Add `amount` per label to the label's `mask_other` rows in proportion."""
    lab = c["label"].to_numpy()
    cnt = c["count"].to_numpy(dtype=float)
    osum = pd.Series(np.where(mask_other, cnt, 0.0)).groupby(lab).sum()
    f = (amount.reindex(osum.index, fill_value=0.0) / osum.where(osum > 0)).fillna(0)
    fr = pd.Series(lab).map(f).fillna(0).to_numpy()
    return c.assign(count=np.where(mask_other, cnt * (1 + fr), cnt))


# ---------------------------------------------------------------- overlays

def jewish(iso3: str, c: pd.DataFrame, lab: np.ndarray, cells, info: dict) -> pd.DataFrame:
    jl, macro_of = _tax()
    target = jewish_targets().get(iso3, {})
    T = sum(target.values())
    is_j = _mask(c, lambda g: g in jl)
    J = pd.Series(np.where(is_j, c["count"].to_numpy(dtype=float), 0.0)).groupby(c["label"].to_numpy()).sum()
    J0 = float(J.sum())
    if T < 1 and J0 < 1:
        return c
    unit_tot = c.groupby("label")["count"].sum()
    # where Jews should be
    if T >= 1:
        if 0.5 * T <= J0 <= 2 * T:      # a count of the same people: keep where it puts them
            want = J[J > 0] * (T / J0)
            how = "census distribution scaled"
        else:
            # Within each place, Jews go where the census found people of European or non-Arab
            # Middle Eastern background, weighted by the square of that share, so a metro's
            # Jewish population is not spread evenly through all its neighbourhoods (owner, audit 4).
            from .resolve import _arab_leaves
            arabs = _arab_leaves()
            eu = _mask(c, lambda g: (macro_of.get(g) in ("european", "mena") and g not in arabs) or g in jl)
            labs_c = c["label"].to_numpy()
            tot_l = pd.Series(c["count"].to_numpy(dtype=float)).groupby(labs_c).sum()
            eu_l = pd.Series(np.where(eu, c["count"].to_numpy(dtype=float), 0.0)).groupby(labs_c).sum()
            frac = (eu_l / tot_l).fillna(0.0).clip(0, 1)
            factor = np.zeros(int(max(lab.max() if len(lab) else 0, frac.index.max() if len(frac) else 0)) + 1)
            factor[frac.index.to_numpy()] = frac.to_numpy() ** 2
            places = jewish_place_list(iso3, T)
            want = _place_weights(cells, lab, places, factor) * T
            how = ("neighbourhoods + " if jewish_places_fine().get(iso3) else "") + ("cited places + urban spread" if places else "urban spread")
        room = unit_tot if how == "census distribution scaled" else np.maximum(unit_tot * MAX_UNIT_SHARE, J.reindex(unit_tot.index, fill_value=0.0))
        want = _cap(want, pd.Series(room, index=unit_tot.index))
    else:
        want = pd.Series(dtype=float)
        how = "removed (no core Jewish population listed)"
    want = want.reindex(unit_tot.index, fill_value=0.0)
    cur = J.reindex(unit_tot.index, fill_value=0.0)
    # take out all current Jewish rows; the surplus returns to the unit's other groups
    c = c[~is_j].reset_index(drop=True)
    surplus = (cur - want).clip(lower=0)
    if surplus.sum() > 0:
        c = _give_back(c, surplus, np.ones(len(c), dtype=bool))
    need = (want - cur).clip(lower=0)
    from .resolve import _arab_leaves
    arabs = _arab_leaves()      # Jews are not drawn from Arab groups first (Israel's mixed cities)
    donor = _mask(c, lambda g: (macro_of.get(g) in ("european", "mena") and g not in arabs) or g.startswith("unk."))
    c, short = _take(c, need, donor)
    if short.sum() > 1:
        c, short = _take(c, short, np.ones(len(c), dtype=bool))
    placed = want - short
    c = _add(c, placed[placed > 0], target, "overlay:jewish") if T >= 1 else c
    info["overlay_jewish"] = {"target": round(T), "census_before": round(J0), "placed": round(float(placed.sum())), "where": how}
    return c


@lru_cache(maxsize=1)
def latam() -> dict[str, tuple[float, dict[str, float]]]:
    origins: dict[str, dict[str, float]] = {}
    for r in _rows("latam_white_origin.csv"):
        w = _f(r["share_of_white"])
        if w:
            origins.setdefault(r["iso3"].upper(), {})[r["group_id"].strip()] = w
    out = {}
    for r in _rows("latam_selfid.csv"):
        w = _f(r["white_share"])
        if w:
            iso = r["iso3"].upper()
            out[iso] = (w, origins.get(iso) or {"seu.spanish": 1.0})
    return out


@lru_cache(maxsize=1)
def european_minorities() -> dict[str, tuple[float, dict[str, float]]]:
    out = {}
    for r in _rows("european_minorities.csv"):
        n = _f(r["european_pop"])
        if n:
            out[r["iso3"].upper()] = (n, _mix(r["main_origins"]) or {"nwe.european_unspecified": 1.0})
    return out


def _european_total(c: pd.DataFrame, macro_of) -> float:
    return float(c["count"].to_numpy()[_mask(c, lambda g: macro_of.get(g) == "european")].sum())


# White Latin Americans by nationality, under Iberian (owner decision D-041).
NATIONAL_WHITE = {"MEX": "seu.white_mex", "GTM": "seu.white_gtm", "HND": "seu.white_hnd", "NIC": "seu.white_nic",
                  "CRI": "seu.white_cri", "PAN": "seu.white_pan", "COL": "seu.white_col", "BOL": "seu.white_bol",
                  "CHL": "seu.white_chl", "PRY": "seu.white_pry", "CUB": "edn.blanco_cub", "DOM": "edn.blanco_dom",
                  "PRI": "edn.white_pri", "VEN": "edn.blanco_ven", "ECU": "edn.blanco_ecu", "PER": "edn.blanco_per",
                  "SLV": "edn.blanco_slv", "URY": "edn.blanco_ury", "BRA": "edn.branco_bra", "ARG": "edn.argentine"}


def white_latam(iso3: str, c: pd.DataFrame, info: dict) -> pd.DataFrame:
    if iso3 not in latam():
        return c
    share, mix = latam()[iso3]
    if iso3 in NATIONAL_WHITE:
        mix = {NATIONAL_WHITE[iso3]: 1.0}
    _, macro_of = _tax()
    E0 = _european_total(c, macro_of)
    W = share * float(c["count"].sum())
    if E0 >= W - 1:
        return c
    # Donors: the country's own large mixed groups (its mestizo/ladino group, ≥5% of the country)
    # and vague answers, not small immigrant groups (Venezuelan moreno in Chile …) (audit 5).
    tot = float(c["count"].sum())
    big_mixed = {g for g, v in pd.Series(c["count"].to_numpy(dtype=float)).groupby(c["group_id"].astype(str).to_numpy()).sum().items()
                 if macro_of.get(g) in ("mixed", "latam_mixed") and v >= 0.05 * tot}
    donor = _mask(c, lambda g: g in big_mixed or g.startswith("unk."))
    lab = c["label"].to_numpy()
    dl = pd.Series(np.where(donor, c["count"].to_numpy(dtype=float), 0.0)).groupby(lab).sum()
    if dl.sum() <= 0:
        return c
    want = dl * min(0.9, (W - E0) / dl.sum())
    c, short = _take(c, want, donor)
    placed = want - short
    c = _add(c, placed[placed > 0], mix, "overlay:white_latam")
    info["overlay_white_latam"] = {"target": round(W), "census_before": round(E0), "added": round(float(placed.sum()))}
    return c


def european_minority(iso3: str, c: pd.DataFrame, lab: np.ndarray, cells, info: dict) -> pd.DataFrame:
    if iso3 not in european_minorities():
        return c
    n, mix = european_minorities()[iso3]
    _, macro_of = _tax()
    E0 = _european_total(c, macro_of)
    if E0 >= n - 1:
        return c
    unit_tot = c.groupby("label")["count"].sum()
    want = _urban_by_label(cells, lab)
    want = _cap(want / want.sum() * (n - E0), unit_tot * 0.3)
    donor = _mask(c, lambda g: macro_of.get(g) != "european")
    c, short = _take(c, want, donor)
    placed = want - short
    c = _add(c, placed[placed > 0], mix, "overlay:european_minority")
    info["overlay_european"] = {"target": round(n), "census_before": round(E0), "added": round(float(placed.sum()))}
    return c


@lru_cache(maxsize=1)
def second_gen_table() -> dict[str, list[tuple[str, float]]]:
    out: dict[str, list] = {}
    for r in _rows("second_generation.csv"):
        n = _f(r.get("people"))
        note = (r.get("note") or "").upper()
        # Rows for checking only: the source already counts the second generation.
        if "ALREADY_IN_SOURCE" in note or "SAME_AS_SOURCE" in note:
            continue
        if n and r.get("origin_iso3"):
            out.setdefault(r["iso3"].upper(), []).append((r["origin_iso3"].upper(), n))
    return out


def second_generation(iso3: str, c: pd.DataFrame, lab: np.ndarray, cells, info: dict) -> pd.DataFrame:
    """Immigrants' children (owner, audit 4). Where the data count only immigrants or foreign
    citizens, each origin's groups are raised to the cited count of people with that migration
    background (first + second generation; taxonomy/overlays/second_generation.csv), each origin
    group's people split by the origin's ethnic mix (pipeline.origin, with diaspora overrides).
    Never lowers a count. New people go where that group already lives (its own distribution
    when present, else where all the listed origins' groups live, else urban cells) and are taken
    from the other groups of the same unit, at most 60% of them. Whole dots, deterministic."""
    rows = list(second_gen_table().get(iso3, []))
    # origins whose post-census newcomers come from growth_since_census*.csv: no floors for them here
    grown_o = {(r.get("origin_iso3") or "").upper() for r in _rows("growth_since_census.csv")
               if (r.get("iso3") or "").upper() == iso3}
    # Census countries also get the large flows that arrived after their census (audit 4, item 3):
    # people born in Ukraine (since 2022), Venezuela and Hong Kong, raised to the UN DESA 2024 stock.
    # Limited to those origins: for other origins, ancestry censuses already count the people under
    # groups that a birthplace comparison cannot match, and adding stock double-counts them.
    if (ROOT / "sources" / iso3 / "adapter.py").exists() and iso3 not in POST_CENSUS_SKIP:
        from .migrants import stock
        have_o = {o: n for o, n in rows}
        for o, n in (stock().get(iso3) or {}).items():
            if o in POST_CENSUS_ORIGINS and o not in grown_o and n >= PEOPLE_PER_DOT_MIN and n > have_o.get(o, 0):
                have_o[o] = n
        rows = list(have_o.items())
    # Modelled countries (no census adapter): the UN DESA 2024 stock by origin is a floor for every
    # origin (owner, round 5: migrants were missing where national shares come from an old census or
    # one that left foreigners out). Raise only; groups the country has at 3x the figure count as
    # native (below), so nothing is counted twice. A 2026 stock for the same origin (refugee
    # returns, deportations, a new count) replaces the UN DESA figure instead of being maxed with it.
    desa = {}
    if not (ROOT / "sources" / iso3 / "adapter.py").exists() and iso3 not in DESA_FLOOR_SKIP:
        from .migrants import stock
        desa = {o: n for o, n in (stock().get(iso3) or {}).items() if n >= PEOPLE_PER_DOT_MIN}
    ref = {o: n for o, n in (refugees_2026().get(iso3) or {}).items() if o not in grown_o}
    if desa or ref:
        have_o = {o: n for o, n in rows}
        for o, n in desa.items():
            if o not in ref and n > have_o.get(o, 0):
                have_o[o] = n
        for o, n in ref.items():             # 2026 stocks (UNHCR, Eurostat, IOM, labour ministries), raise only
            if n > have_o.get(o, 0):
                have_o[o] = n
        rows = list(have_o.items())
    if not rows:
        return c
    from .origin import origin_mix
    from .build import PEOPLE_PER_DOT, _seed
    target: dict[str, float] = {}
    # refugees from an origin with camps listed in this country take those camps' group mix
    # (Sudanese in Chad: Masalit, Zaghawa, Fur …, not Sudan's Arab-majority national mix)
    from .cells import camp_rows
    camp_mix: dict[str, dict[str, float]] = {}
    for r in camp_rows(iso3):
        o = (r.get("origin_iso3") or "").upper()
        for g, w in _mix(r.get("origin_group_ids") or "").items():
            if o:
                camp_mix.setdefault(o, {})
                camp_mix[o][g] = camp_mix[o].get(g, 0.0) + w * r["_pop"]
    for origin, n in rows:
        if origin == iso3:
            continue
        from .origin import _overrides
        ov = _overrides()
        has_override = len(ov) and ((ov.destination_iso3 == iso3) & (ov.origin_iso3 == origin)).any()
        if origin in camp_mix and not has_override:
            tot_ = sum(camp_mix[origin].values())
            mix = {g: v / tot_ for g, v in camp_mix[origin].items()}
        else:
            mix = origin_mix(origin, destination=iso3) or {}
        for g, w in mix.items():
            target[g] = target.get(g, 0.0) + n * w
    if not target:
        return c
    lab_c = c["label"].to_numpy()
    cnt = c["count"].to_numpy(dtype=float)
    # Groups the country already has at 3x or more their migration-background figure are native
    # here (e.g. French people in Portugal's mix, for France): neither raised nor protected.
    have = pd.Series(cnt).groupby(c["group_id"].astype(str).to_numpy()).sum()
    target = {g: t for g, t in target.items() if have.get(g, 0.0) < 3 * t}
    if not target:
        return c
    tset = set(target)
    is_t = _mask(c, lambda g: g in tset)
    cur_leaf = have.reindex(list(tset), fill_value=0.0)
    need = {g: t - cur_leaf.get(g, 0.0) for g, t in target.items() if t - cur_leaf.get(g, 0.0) >= PEOPLE_PER_DOT / 2}
    if not need:
        return c
    total_need = sum(need.values())
    # where: each big group by its own distribution, the rest by the listed origins' groups together
    pooled = pd.Series(np.where(is_t, cnt, 0.0)).groupby(lab_c).sum()
    pooled = pooled[pooled > 0]
    if pooled.sum() < 1:
        pooled = _urban_by_label(cells, lab)
    rng = np.random.default_rng(_seed("second_gen", iso3))
    donors_l = pd.Series(np.where(~is_t, cnt, 0.0)).groupby(lab_c).sum()
    parts, small = [], {}
    gid_s = c["group_id"].astype(str).to_numpy()
    for g, n in need.items():
        own = cur_leaf.get(g, 0.0)
        if n >= 0.01 * total_need and own >= 0.05 * target[g]:
            m = gid_s == g
            dist = pd.Series(cnt[m]).groupby(lab_c[m]).sum()
            parts.append((g, dist / dist.sum() * n))
        else:
            small[g] = n
    if small:
        parts.append((None, pooled / pooled.sum() * sum(small.values())))
    # cap each unit at 60% of its other groups, scaling that unit's additions down together
    want_l = sum((e for _, e in parts), pd.Series(dtype=float)).groupby(level=0).sum()
    room = (donors_l * 0.6).reindex(want_l.index, fill_value=0.0)
    scale = (room / want_l).clip(upper=1.0).fillna(0.0)
    # what a full unit cannot take overflows to the group's other units with room left (fine units
    # such as census sections fill up; dropping the excess lost ~110k people in Italy)
    spare = (donors_l * 0.6 - (want_l * scale).reindex(donors_l.index, fill_value=0.0)).clip(lower=0.0)
    scaled = []
    for g, e in parts:
        es = e * scale.reindex(e.index, fill_value=0.0)
        left = float(e.sum() - es.sum())
        if left >= PEOPLE_PER_DOT / 2:
            sp = spare.reindex(e.index, fill_value=0.0)
            if sp.sum() > 0:
                extra = sp / sp.sum() * min(left, float(sp.sum()))
                es = es.add(extra, fill_value=0.0)
                spare = spare.sub(extra, fill_value=0.0).clip(lower=0.0)
        scaled.append((g, es))
    add_rows = []
    sg, sw = list(small), np.array(list(small.values()), dtype=float)
    for g, e in scaled:
        x = e.to_numpy() / PEOPLE_PER_DOT
        k = (np.floor(x) + (rng.random(len(x)) < x - np.floor(x))).astype(np.int64)
        labs = np.repeat(e.index.to_numpy(), k)
        if not len(labs):
            continue
        gids = np.full(len(labs), g, dtype=object) if g else rng.choice(np.array(sg, dtype=object), size=len(labs), p=sw / sw.sum())
        add_rows.append(pd.DataFrame({"label": labs, "group_id": gids}))
    if not add_rows:
        return c
    d = pd.concat(add_rows, ignore_index=True).groupby(["label", "group_id"], as_index=False).size()
    d["count"] = d["size"].astype(float) * PEOPLE_PER_DOT
    per_label = d.groupby("label")["count"].sum()
    c, short = _take(c, per_label, ~is_t)
    placed = float(per_label.sum() - short.sum())
    c = _add_rows(c, d[["label", "group_id", "count"]], "overlay:second_generation")
    info["overlay_second_generation"] = {"origins": len(rows), "target": round(sum(target.values())),
                                         "before": round(float(cur_leaf.sum())), "added": round(placed)}
    return c


def growth(iso3: str, c: pd.DataFrame, lab: np.ndarray, cells, info: dict, units=None) -> pd.DataFrame:
    """Newcomers since the census (taxonomy/overlays/growth_since_census.csv; owner, Dec 2026):
    census counts are scaled to the 2026 total uniformly, which spreads post-census immigration over
    every group. Each origin's net newcomers (people, at `country_total` scale) are added instead,
    split by the origin's ethnic mix, and the same number of people is taken from the other groups
    of each unit, so unit totals are unchanged. Origins are spread over regions
    (growth_regions.csv: newcomers per admin1) by iterative fitting, seeded by where each origin's
    groups already live; within a region, 70% follow the groups' own distribution and 30% the urban
    population (50/50 when a country has no regional totals). At most 50% (35%) of a unit's people
    are replaced. Origins listed here get no post-census floors in second_generation.
    growth_regions rows with place_type `unit_group` name a census unit group instead (the units'
    `rescale_group`; Canada: the census division), and an admin1 row then holds what is left of its
    region outside those groups (D-067). `alpha` (any row of the country) makes each origin's newcomers
    lean towards the mix its groups already have in each unit (unit u gets group g in proportion to
    g's share of the origin x (u's share of g / the country's)^alpha, raked to the origin's national
    mix): India's newcomers to Brampton are mostly Punjabi, to Halifax nearer the national mix."""
    rows = [r for r in _rows("growth_since_census.csv") if r.get("iso3", "").upper() == iso3]
    if not rows:
        return c
    from .origin import origin_mix
    total_map = float(c["count"].sum())
    ref = _f(rows[0].get("country_total")) or total_map
    s = total_map / ref
    lab_c = c["label"].to_numpy()
    grp = c["group_id"].astype(str).to_numpy()
    cnt = c["count"].to_numpy(dtype=float)
    unit_pop = pd.Series(cnt).groupby(lab_c).sum()
    by_g = pd.DataFrame({"l": lab_c, "g": grp, "n": cnt}).groupby(["g", "l"]).n.sum()
    mixes, need = {}, {}
    for r in rows:
        o = (r.get("origin_iso3") or "").upper()
        n = (_f(r.get("people")) or 0.0) * s
        mix = origin_mix(o, destination=iso3) or {}
        if n >= 50 and mix:
            mixes[o], need[o] = mix, n
    if not need:
        return c
    labels = unit_pop.index.to_numpy()
    li = pd.Index(labels)
    # label x region population shares
    regs = [r for r in _rows("growth_regions.csv") if r.get("iso3", "").upper() == iso3]
    nlab = int(lab.max()) + 1 if len(lab) else 1
    R = {}
    allpop = np.bincount(lab, weights=cells.pop.astype(np.float64), minlength=nlab)
    covered = np.zeros(nlab)
    ug = [r for r in regs if (r.get("place_type") or "").strip() == "unit_group"]
    if ug and units is not None and "rescale_group" in units.columns:
        lg = pd.Series(units["rescale_group"].astype(str).to_numpy(), index=units["label"].to_numpy())
        lg = lg[(lg.index >= 0) & (lg.index < nlab)]
        for r in ug:
            ls = lg.index[lg == (r.get("region") or "").strip()].to_numpy()
            if len(ls):
                v = np.zeros(nlab); v[ls] = allpop[ls]; covered[ls] = 1.0
                R["unit_group:" + r["region"].strip()] = (v, (_f(r.get("people")) or 0.0) * s)
    for r in regs:
        if (r.get("place_type") or "").strip() == "unit_group":
            continue
        sel = _region_cells(iso3, cells, frozenset([(r.get("region") or "").strip()]))
        if len(sel):
            v = np.bincount(lab[sel], weights=cells.pop[sel].astype(np.float64), minlength=nlab) * (1 - covered)
            R[r["region"].strip()] = (v, (_f(r.get("people")) or 0.0) * s)
    alpha = next((_f(r.get("alpha") or "") for r in regs if (r.get("alpha") or "").strip()), None)
    urban = _urban_by_label(cells, lab).reindex(range(nlab), fill_value=0.0).to_numpy()
    if R:
        names = list(R)
        frac = np.stack([np.divide(R[k][0], allpop, out=np.zeros(nlab), where=allpop > 0) for k in names], axis=1)
        colt = np.array([R[k][1] for k in names])
    else:
        names, frac, colt = ["all"], np.ones((nlab, 1)), np.array([sum(need.values())])
    origins = list(need)
    E = np.zeros((len(origins), nlab))
    for i, o in enumerate(origins):
        for g, w in mixes[o].items():
            if g in by_g.index.get_level_values(0):
                x = by_g.loc[g]
                E[i, x.index.to_numpy()] += w * x.to_numpy()
    # origin x region seed: own presence + 20% of the region's newcomer share
    S = E @ frac
    S = S / np.maximum(S.sum(axis=1, keepdims=True), 1e-9)
    S = 0.8 * S + 0.2 * (colt / colt.sum())[None, :]
    rowt = np.array([need[o] for o in origins])
    colt = colt * rowt.sum() / colt.sum()
    A = S * rowt[:, None]
    for _ in range(50):
        A *= (colt / np.maximum(A.sum(axis=0), 1e-9))[None, :]
        A *= (rowt / np.maximum(A.sum(axis=1), 1e-9))[:, None]
    # without regional totals, newcomers would follow the census enclaves too closely: half by the
    # groups' own distribution, half by urban population, and at most 35% of a unit replaced
    own_w, cap_share = (0.7, 0.5) if R else (0.5, 0.35)
    acc_g: dict[str, np.ndarray] = {}
    urb_r = urban[:, None] * frac
    for i, o in enumerate(origins):
        per = np.zeros(nlab)
        for j in range(len(names)):
            if A[i, j] < 1:
                continue
            e = E[i] * frac[:, j]
            u = urb_r[:, j]
            w = (own_w * e / e.sum() if e.sum() > 0 else 0) + ((1 - own_w) if e.sum() > 0 else 1.0) * (u / u.sum() if u.sum() > 0 else 0)
            if np.sum(w) <= 0:
                continue
            per += A[i, j] * w / np.sum(w)
        tot = sum(mixes[o].values())
        if alpha is not None and per.sum() > 0:
            gs = [g for g in mixes[o] if mixes[o][g] / tot * per.sum() >= 50]
            for g, v in _lean(per, gs, np.array([mixes[o][g] / tot for g in gs]), by_g, unit_pop, nlab, alpha).items():
                acc_g[g] = acc_g.get(g, 0.0) + v
            continue
        for g, wg in mixes[o].items():
            if wg / tot * per.sum() < 50:
                continue
            acc_g[g] = acc_g.get(g, 0.0) + per * (wg / tot)
    # one row per (label, group); drop amounts under one person and rescale to keep each group's total
    parts = []
    add_lab = np.zeros(nlab)
    for g, v in acc_g.items():
        t = v.sum()
        v = np.where(v >= 1.0, v, 0.0)
        if v.sum() <= 0:
            continue
        v *= t / v.sum()
        nz = np.flatnonzero(v)
        parts.append(pd.DataFrame({"label": nz, "group_id": g, "count": v[nz]}))
        add_lab += v
    if not parts:
        return c
    add = pd.Series(add_lab)
    add = add[add > 0]
    room = (cap_share * unit_pop).reindex(add.index, fill_value=0.0)
    capped = _cap(add, room)
    scale = (capped / add).reindex(add.index).fillna(0.0)
    new = pd.concat(parts, ignore_index=True)
    new["count"] = new["count"] * new["label"].map(scale).fillna(0.0).to_numpy()
    new = new[new["count"] > 1e-6]
    got = new.groupby("label")["count"].sum()
    # donors: every group except those this step grows by 5% or more of their current size
    gain = new.groupby("group_id")["count"].sum()
    have_g = pd.Series(cnt).groupby(grp).sum()
    grown = set(gain[gain >= 0.05 * have_g.reindex(gain.index, fill_value=0.0)].index)
    c, short = _take(c, got, ~_mask(c, lambda g: g in grown))
    c = _add_rows(c, new, "overlay:growth")
    info["overlay_growth"] = {"origins": len(origins), "added": round(float(got.sum())), "short": round(float(short.sum())),
                              "regions": len(R), "unit_groups": sum(k.startswith("unit_group:") for k in R)}
    return c


def _lean(per: np.ndarray, gs: list, w: np.ndarray, by_g, unit_pop, nlab: int, alpha: float) -> dict:
    """Split an origin's newcomers per unit (`per`) over its groups `gs` (national mix `w`), leaning
    towards each unit's own mix of those groups (location quotient ^ alpha, clipped 0.05-20) and raked
    so the groups' totals keep the national mix (D-067)."""
    if not gs:
        return {}
    w = w / w.sum()
    up = unit_pop.reindex(range(nlab), fill_value=0.0).to_numpy()
    on = np.flatnonzero(per > 0)
    H = np.zeros((len(on), len(gs)))
    for j, g in enumerate(gs):
        if g in by_g.index.get_level_values(0):
            x = by_g.loc[g].reindex(range(nlab), fill_value=0.0).to_numpy()
            H[:, j] = x[on]
            nat = x.sum() / max(up.sum(), 1e-9)
            H[:, j] = np.divide(H[:, j], up[on], out=np.zeros(len(on)), where=up[on] > 0) / nat if nat > 0 else 1.0
        else:
            H[:, j] = 1.0
    M = np.clip(H, 0.05, 20.0) ** alpha * w[None, :]
    rows, cols = per[on], w * per[on].sum()
    for _ in range(30):
        M *= (rows / np.maximum(M.sum(axis=1), 1e-12))[:, None]
        M *= (cols / np.maximum(M.sum(axis=0), 1e-12))[None, :]
    M *= (rows / np.maximum(M.sum(axis=1), 1e-12))[:, None]
    out = {}
    for j, g in enumerate(gs):
        v = np.zeros(nlab); v[on] = M[:, j]; out[g] = v
    return out


def region_split(iso3: str, c: pd.DataFrame, lab: np.ndarray, cells, info: dict) -> pd.DataFrame:
    """Split a national 'unspecified' group by first-level region (taxonomy/overlays/region_split.csv):
    Belgians into Flemish/Walloon by region, Swiss into Swiss German/Romand/Italian/Romansh by canton.
    Each unit is assigned the region containing the population-weighted centre of its cells."""
    rules = [r for r in _rows("region_split.csv") if r["iso3"].upper() == iso3]
    if not rules:
        return c
    import geopandas as gpd
    reg = gpd.read_file(ROOT / "data" / "raw" / iso3.lower() / f"geoBoundaries-{iso3}-ADM1.geojson").to_crs(4326)
    # population-weighted centre of each label's cells
    W, t = cells.shape[1], cells.transform
    rows_, cols_ = cells.idx // W, cells.idx % W
    lon = t.c + (cols_ + 0.5) * t.a; lat = t.f + (rows_ + 0.5) * t.e
    p = cells.pop.astype(np.float64)
    n = int(lab.max()) + 1
    sw = np.bincount(lab, weights=p, minlength=n)
    cx = np.bincount(lab, weights=p * lon, minlength=n) / np.where(sw > 0, sw, 1)
    cy = np.bincount(lab, weights=p * lat, minlength=n) / np.where(sw > 0, sw, 1)
    labels = np.unique(c["label"].to_numpy())
    pts = gpd.GeoDataFrame({"label": labels}, geometry=gpd.points_from_xy(cx[labels], cy[labels]), crs=4326)
    j = gpd.sjoin_nearest(pts.to_crs(3857), reg[["shapeName", "geometry"]].to_crs(3857), how="left").drop_duplicates("label")
    region_of = dict(zip(j["label"], j["shapeName"]))
    moved = 0.0
    for gid in {r["group_id"] for r in rules}:
        mix_of = {}
        for r in rules:
            if r["group_id"] == gid:
                for name in r["region"].split("|"):
                    mix_of[name.strip()] = _mix(r["mix"])
        m = _mask(c, lambda g: g == gid)
        if not m.any():
            continue
        rows = c.loc[m, ["label", "count"]]
        parts = []
        for name, mix in mix_of.items():
            sel = rows[rows["label"].map(region_of) == name]
            if not len(sel):
                continue
            s = sum(mix.values())
            for g, w in mix.items():
                parts.append(pd.DataFrame({"label": sel["label"].to_numpy(), "group_id": g, "count": sel["count"].to_numpy() * w / s}))
        if not parts:
            continue
        add = pd.concat(parts, ignore_index=True)
        done = set(add["label"])
        drop = m & c["label"].isin(done).to_numpy()
        moved += float(c.loc[drop, "count"].sum())
        c = _add_rows(c[~drop].reset_index(drop=True), add, "overlay:region_split")
    if moved:
        info["overlay_region_split"] = round(moved)
    return c


# ---------------------------------------------------------------- places and area refinement

def _adm1(iso3: str):
    """geoBoundaries gbOpen ADM1 polygons for a country (downloaded once into data/raw/adm1/)."""
    return _adm(iso3, 1)


_ADM_CACHE: dict = {}


def _adm(iso3: str, level: int = 1):
    """geoBoundaries gbOpen ADM<level> polygons (cached in data/raw/adm<level>/)."""
    if (iso3, level) not in _ADM_CACHE:
        _ADM_CACHE[(iso3, level)] = _adm_load(iso3, level)
    return _ADM_CACHE[(iso3, level)]


def _adm_load(iso3: str, level: int):
    import os
    import geopandas as gpd
    os.environ.setdefault("OGR_GEOJSON_MAX_OBJ_SIZE", "0")      # Canada's ADM1 features exceed GDAL's default
    L = f"ADM{level}"
    for p in [ROOT / "data" / "raw" / iso3.lower() / f"geoBoundaries-{iso3}-{L}.geojson",
              ROOT / "data" / "raw" / "displacement" / f"geoBoundaries-{iso3}-{L}.geojson",
              ROOT / "data" / "raw" / L.lower() / f"geoBoundaries-{iso3}-{L}.geojson"]:
        if p.exists():
            return gpd.read_file(p).to_crs(4326)
    import json, urllib.request
    out = ROOT / "data" / "raw" / L.lower() / f"geoBoundaries-{iso3}-{L}.geojson"
    out.parent.mkdir(parents=True, exist_ok=True)
    get = lambda u: urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "worlddots-build/1.0"}), timeout=300).read()
    urls = [f"https://media.githubusercontent.com/media/wmgeolab/geoBoundaries/main/releaseData/gbOpen/{iso3}/{L}/geoBoundaries-{iso3}-{L}.geojson"]
    try:
        meta = json.loads(get(f"https://www.geoboundaries.org/api/current/gbOpen/{iso3}/{L}/"))
        urls.insert(0, meta["gjDownloadURL"])
    except Exception:
        pass
    for u in urls:
        try:
            out.write_bytes(get(u))
            return gpd.read_file(out).to_crs(4326)
        except Exception:
            continue
    return None


def _cells_near(cells, plon: float, plat: float, rkm: float) -> np.ndarray:
    """Indices (into cells) of populated cells whose centre is within rkm of a point."""
    W, t = cells.shape[1], cells.transform
    rc, cc = (plat - t.f) / t.e, (plon - t.c) / t.a
    dr = rkm / (110.57 * abs(t.e)); dc = rkm / (111.32 * max(0.05, math.cos(math.radians(plat))) * abs(t.a))
    lo, hi = np.searchsorted(cells.idx, [max(0, int(rc - dr)) * W, (int(rc + dr) + 1) * W])
    sub = cells.idx[lo:hi]
    m = ((sub // W - rc) / dr) ** 2 + ((sub % W - cc) / dc) ** 2 <= 1.0
    return np.arange(lo, hi)[m]


def refine(c: pd.DataFrame, lab: np.ndarray, cells, sel: np.ndarray) -> tuple[pd.DataFrame, np.ndarray, dict]:
    """Give the selected cells labels of their own (one new label per old label they belong to),
    splitting each old label's rows by the population share that moves. Unit totals are kept;
    this only lets a later step put people on exactly these cells. Returns (c, lab, old->new)."""
    if not len(sel):
        return c, lab, {}
    lab = lab.copy()
    pop = cells.pop.astype(np.float64)
    old = lab[sel]
    tot = pd.Series(pop).groupby(lab).sum()
    moved = pd.Series(pop[sel]).groupby(old).sum()
    start = int(max(lab.max(), c["label"].max())) + 1
    newmap = {int(o): start + i for i, o in enumerate(moved.index)}
    lab[sel] = np.array([newmap[int(o)] for o in old], dtype=lab.dtype)
    frac = (moved / tot.reindex(moved.index)).fillna(0).clip(0, 1)
    rows = c[c["label"].isin(frac.index)]
    if len(rows):
        f = rows["label"].map(frac).to_numpy()
        part = rows.assign(count=rows["count"].to_numpy() * f, label=rows["label"].map(newmap).to_numpy())
        c = c.copy()
        idx = rows.index
        c.loc[idx, "count"] = c.loc[idx, "count"].to_numpy() * (1 - f)
        c = pd.concat([c, part], ignore_index=True)
    return c, lab, newmap


def label_regions(iso3: str, c: pd.DataFrame, lab: np.ndarray, cells) -> dict:
    """Unit label -> geoBoundaries ADM1 name, by each unit's population-weighted centre."""
    reg = _adm1(iso3)
    if reg is None:
        return {}
    import geopandas as gpd
    W, t = cells.shape[1], cells.transform
    lon = t.c + (cells.idx % W + 0.5) * t.a; lat = t.f + (cells.idx // W + 0.5) * t.e
    n = int(lab.max()) + 1
    p = cells.pop.astype(np.float64)
    sw = np.bincount(lab, weights=p, minlength=n)
    cx = np.bincount(lab, weights=p * lon, minlength=n) / np.where(sw > 0, sw, 1)
    cy = np.bincount(lab, weights=p * lat, minlength=n) / np.where(sw > 0, sw, 1)
    labels = np.unique(c["label"].to_numpy())
    labels = labels[labels < n]
    pts = gpd.GeoDataFrame({"label": labels}, geometry=gpd.points_from_xy(cx[labels], cy[labels]), crs=4326)
    j = gpd.sjoin_nearest(pts.to_crs(3857), reg[["shapeName", "geometry"]].to_crs(3857)).drop_duplicates("label")
    return dict(zip(j["label"], j["shapeName"]))


def _adm2_select(iso3: str, names: frozenset, level: int = 2):
    """ADM2 (or ADM3) polygons by name; 'Province/Prefecture' picks the one inside that ADM1 (names repeat)."""
    reg = _adm(iso3, level)
    if reg is None:
        return None
    plain = {n for n in names if "/" not in n}
    nm = reg["shapeName"].astype(str).str.strip()
    keep = nm.isin(plain).to_numpy().copy()
    qual = [n.split("/", 1) for n in names if "/" in n]
    if qual:
        a1 = _adm(iso3, 1)
        rp = reg.geometry.representative_point()
        for p1, p2 in qual:
            if a1 is None:
                keep |= (nm == p2).to_numpy()
                continue
            poly = a1[a1["shapeName"] == p1].geometry
            if not len(poly):
                continue
            keep |= ((nm == p2) & rp.within(poly.union_all())).to_numpy()
    return reg[keep]


def _region_cells(iso3: str, cells, names: frozenset, level: int = 1) -> np.ndarray:
    """Indices of cells whose centre lies in the named ADM1 (or ADM2, ADM3) regions."""
    if level in (2, 3):
        g = _adm2_select(iso3, names, level)
        if g is None:
            return np.array([], dtype=np.int64)
    else:
        reg = _adm1(iso3)
        if reg is None:
            return np.array([], dtype=np.int64)
        g = reg[reg["shapeName"].astype(str).str.strip().isin(names)]     # some names carry stray spaces
    from .cells import rasterize_labels
    if not len(g):
        return np.array([], dtype=np.int64)
    lab = rasterize_labels(cells, g.geometry.reset_index(drop=True), np.ones(len(g), dtype=np.uint32))
    return np.flatnonzero(lab > 0)


def _place_labels(iso3, r, c, lab, cells, regions):
    """Labels for a place row: a region (admin1 name; units are split along its boundary) or a
    point + radius. admin2/admin3 names may be 'ADM1 name/name'. The place's cells get units of their own."""
    pt = (r.get("place_type") or "").strip()
    if pt in ("admin1", "admin2", "admin3"):
        names = frozenset(x.strip() for x in (r.get("place_name") or "").split("|"))
        sel = _region_cells(iso3, cells, names, {"admin1": 1, "admin2": 2, "admin3": 3}[pt])
        c, lab, newmap = refine(c, lab, cells, sel)
        return c, lab, set(newmap.values()), False
    lon, lat, rad = _f(r.get("lon")), _f(r.get("lat")), _f(r.get("radius_km")) or 10.0
    if lon is None or lat is None:
        return c, lab, set(), False
    c, lab, newmap = refine(c, lab, cells, _cells_near(cells, lon, lat, rad))
    return c, lab, set(newmap.values()), True


def convert(iso3: str, c: pd.DataFrame, lab: np.ndarray, cells, info: dict):
    """Regional identities (taxonomy/overlays/convert.csv; D-044): inside a place, a cited share of
    one group is shown as another (Catalans within Spanish in Catalonia, Ryukyuans in Okinawa,
    Cantonese among Han in Guangdong, Azad Kashmir's own peoples instead of Pakistan's national mix).
    `from_group` '*' means everyone in the place (the place then has exactly the cited mix). Unit totals are unchanged.
    place_type '*' is the rest of the country: every unit not covered by a regional row with the same
    `from_group` (applied after all regional rows; e.g. White Chileans outside the regions listed)."""
    rows = [r for r in _rows("convert.csv") if r.get("iso3", "").upper() == iso3]
    if not rows:
        return c, lab
    rows.sort(key=lambda r: (r.get("place_type") or "").strip() == "*")
    covered: dict[str, set] = {}
    from .build import leaf_table
    lt = leaf_table()
    regions = {}
    done = 0.0
    for r in rows:
        to = _mix(r.get("to_mix") or "")
        to = {g: w for g, w in to.items() if g in lt.index and lt.at[g, "leaf"]}
        share = _f(r.get("share_of_from")) or 0.0
        if not to or share <= 0:
            continue
        frm = (r.get("from_group") or "").strip()
        if (r.get("place_type") or "").strip() == "*":
            labs = set(np.unique(c["label"].to_numpy()).tolist()) - covered.get(frm, set())
        else:
            c, lab, labs, changed = _place_labels(iso3, r, c, lab, cells, regions)
            if changed:
                regions = label_regions(iso3, c, lab, cells) if regions else regions
            covered.setdefault(frm, set()).update(labs)
        if not labs:
            continue
        src = c["label"].isin(labs).to_numpy() & (np.ones(len(c), dtype=bool) if frm == "*" else _mask(c, lambda g, f=frm: g == f))
        if not src.any():
            continue
        cnt = c["count"].to_numpy(dtype=float)
        moved = pd.Series(np.where(src, cnt * min(share, 1.0), 0.0)).groupby(c["label"].to_numpy()).sum()
        moved = moved[moved > 0]
        c = c.assign(count=np.where(src, cnt * (1 - min(share, 1.0)), cnt))
        s_ = sum(to.values())
        add = pd.concat([pd.DataFrame({"label": moved.index.to_numpy(), "group_id": g, "count": moved.to_numpy() * w / s_}) for g, w in to.items()], ignore_index=True)
        c = _add_rows(c, add, "overlay:convert")
        done += float(moved.sum())
    if done:
        info["overlay_convert"] = round(done)
    return c, lab


def relocate(iso3: str, c: pd.DataFrame, lab: np.ndarray, cells, info: dict):
    """Where a group lives (taxonomy/overlays/relocate.csv; D-044): the group's national total is
    kept but redistributed to cited places with their shares (Druze in Suwayda, Alawites on the
    coast …). People are swapped with the place's other groups (or the row's donors), so unit
    totals are unchanged. Shares need not sum to 1; the rest of the group stays where it is."""
    rows = [r for r in _rows("relocate.csv") if r.get("iso3", "").upper() == iso3]
    if not rows:
        return c, lab
    regions = {}
    by_g: dict[str, list] = {}
    for r in rows:
        by_g.setdefault(r["group_id"].strip(), []).append(r)
    moved_all = {}
    for g, rs in by_g.items():
        is_g = _mask(c, lambda x: x == g)
        total = float(c["count"].to_numpy()[is_g].sum())
        if total < 100:
            continue
        place_labs, wants = [], []
        for r in rs:
            c, lab, labs, changed = _place_labels(iso3, r, c, lab, cells, regions)
            if changed and regions:
                regions = label_regions(iso3, c, lab, cells)
            if labs:
                place_labs.append((labs, (r.get("donors") or "").replace(";", "|")))
                wants.append(total * (_f(r.get("share_of_group_in_place")) or 0.0))
        if not place_labs:
            continue
        all_in = set().union(*[l for l, _ in place_labs])
        is_g = _mask(c, lambda x: x == g)
        lab_c = c["label"].to_numpy()
        have_in = float(c["count"].to_numpy()[is_g & np.isin(lab_c, list(all_in))].sum())
        need = max(0.0, sum(wants) - have_in)
        if need < 100:
            continue
        # how much the places can take (swapping with their other groups / donors)
        cnt0 = c["count"].to_numpy(dtype=float)
        wsum = sum(wants) or 1.0
        caps = []
        for (labs, donors_s), w in zip(place_labs, wants):
            donors = [d.strip() for d in donors_s.split("|") if d.strip() and d.strip() != "*"]
            in_l = c["label"].isin(labs).to_numpy()
            dm = in_l & (_mask(c, lambda x: x in donors) if donors else ~_mask(c, lambda x: x == g))
            caps.append(0.95 * float(cnt0[dm].sum()))
        out_m = is_g & ~np.isin(lab_c, list(all_in))
        out_tot = float(cnt0[out_m].sum())
        amounts = [min(need * w / wsum, cap) for w, cap in zip(wants, caps)]
        got_total = min(sum(amounts), out_tot)
        if got_total < 100:
            continue
        scale_ = got_total / sum(amounts)
        amounts = [x * scale_ for x in amounts]
        # a true swap: g moves into the places, the people it displaces there (by group) move to
        # where g came from, so every group's national total and every unit's total are kept
        n_before = len(c)
        cnt_before = c["count"].to_numpy(dtype=float).copy()
        placed = 0.0
        for (labs, donors_s), amount in zip(place_labs, amounts):
            donors = [d.strip() for d in donors_s.split("|") if d.strip() and d.strip() != "*"]
            in_l = c["label"].isin(labs).to_numpy()
            dm = in_l & (_mask(c, lambda x: x in donors) if donors else ~_mask(c, lambda x: x == g))
            dl = pd.Series(np.where(dm, c["count"].to_numpy(dtype=float), 0.0)).groupby(c["label"].to_numpy()).sum()
            dl = dl[dl > 0]
            if dl.sum() <= 0 or amount <= 0:
                continue
            take = dl / dl.sum() * amount
            c, short = _take(c, take, dm)
            got = take - short
            placed += float(got.sum())
            c = _add_rows(c, pd.DataFrame({"label": got.index.to_numpy(), "group_id": g, "count": got.to_numpy()}), "overlay:relocate")
        if placed < 1:
            continue
        cnt_now = c["count"].to_numpy(dtype=float)
        lost = cnt_before - cnt_now[:n_before]                     # donors' losses (rows existing before)
        lost_by_g = pd.Series(lost).groupby(c["group_id"].to_numpy()[:n_before]).sum()
        lost_by_g = lost_by_g[lost_by_g > 1e-9]
        k = min(1.0, placed / out_tot)
        out_full = np.zeros(len(c), dtype=bool); out_full[:n_before] = out_m
        per = pd.Series(np.where(out_full, cnt_now * k, 0.0)).groupby(c["label"].to_numpy()).sum()
        per = per[per > 0]
        c = c.assign(count=np.where(out_full, cnt_now * (1 - k), cnt_now))
        if len(per) and lost_by_g.sum() > 0:
            c = _swap_back(c, per, lost_by_g / lost_by_g.sum() * float(per.sum()), all_in)
        moved_all[g] = round(placed)
    if moved_all:
        info["overlay_relocate"] = moved_all
    return c, lab


def multiracial(iso3: str, c: pd.DataFrame, lab: np.ndarray, cells, info: dict):
    """Mixed-race people where only counts of combinations by region exist (Canada by province and
    metro area, New Zealand nationally; taxonomy/overlays/multiracial*.csv; D-046). A row's people go
    to the units of its place in proportion to how much both parent groups live there (product of
    the two over the unit total) and are taken from the parents' top-level groups by the row's
    weights (`parents`, e.g. european:0.5|east_asian:0.5). Unit totals are unchanged."""
    rows = [r for r in _rows("multiracial.csv") if r.get("iso3", "").upper() == iso3]
    if not rows:
        return c, lab
    _, macro_of = _tax()
    rows.sort(key=lambda r: {"*": 0, "": 0, "admin1": 1, "admin2": 2}.get((r.get("place_type") or "").strip(), 3))
    place: dict = {}
    for r in rows:                                   # split units first, largest places first
        pt = (r.get("place_type") or "").strip()
        if pt in ("*", ""):
            continue
        key = (pt, r.get("place_name"), r.get("lon"), r.get("lat"), r.get("radius_km"))
        if key not in place:
            c, lab, labs, _ = _place_labels(iso3, r, c, lab, cells, {})
            place[key] = labs
    # labels of earlier (larger) places lose the cells later places took: recompute by cells
    done = {}
    for r in rows:
        g = (r.get("group_id") or "").strip()
        ppl = _f(r.get("people")) or 0.0
        par = {}
        for p in (r.get("parents") or "").split("|"):
            if ":" in p:
                k, v = p.split(":", 1)
                par[k.strip()] = float(v)
        if ppl < 50 or len(par) < 2:
            continue
        pt = (r.get("place_type") or "").strip()
        labs = None if pt in ("*", "") else place.get((pt, r.get("place_name"), r.get("lon"), r.get("lat"), r.get("radius_km")))
        if labs is not None and not labs:
            continue
        labels = c["label"].to_numpy()
        cnt = c["count"].to_numpy(dtype=float)
        mac = c["group_id"].astype(str).map(macro_of).to_numpy()
        in_l = np.ones(len(c), dtype=bool) if labs is None else np.isin(labels, list(labs))
        sides = list(par)
        A = pd.Series(np.where(in_l & (mac == sides[0]), cnt, 0.0)).groupby(labels).sum()
        B = pd.Series(np.where(in_l & np.isin(mac, sides[1:]), cnt, 0.0)).groupby(labels).sum()
        T = pd.Series(np.where(in_l, cnt, 0.0)).groupby(labels).sum()
        w = (A * B / T.where(T > 0)).fillna(0.0)
        w = w[w > 0]
        if w.sum() <= 0:
            continue
        want = w / w.sum() * ppl
        ws = sum(par.values())
        got = pd.Series(0.0, index=want.index)
        for m_, wt in par.items():
            dm = in_l & (mac == m_)
            c, short = _take(c, want * (wt / ws), dm)
            got = got.add(want * (wt / ws) - short, fill_value=0.0)
        got = got[got > 0]
        c = _add_rows(c, pd.DataFrame({"label": got.index.to_numpy(), "group_id": g, "count": got.to_numpy()}), "overlay:multiracial")
        done[g] = done.get(g, 0) + round(float(got.sum()))
    if done:
        info["overlay_multiracial"] = done
    return c, lab


@lru_cache(maxsize=1)
def minorities_table() -> dict[str, list[dict]]:
    out: dict[str, list] = {}
    for r in _rows("minorities.csv"):
        if _f(r.get("people")):
            out.setdefault(r["iso3"].upper(), []).append(r)
    return out


def minorities(iso3: str, c: pd.DataFrame, lab: np.ndarray, cells, info: dict):
    """National minorities and descent communities (taxonomy/overlays/minorities.csv; D-043).

    Each row places part of a group's cited count in a region (geoBoundaries ADM1 name) or around
    a point (city), taking the people from the row's donor groups in the same units (else from
    everyone there). Raise only: a group already counted at its target is left alone."""
    rows = minorities_table().get(iso3)
    if not rows:
        return c, lab
    _, macro_of = _tax()
    from .build import leaf_table
    leaves = leaf_table()
    have = pd.Series(c["count"].to_numpy(dtype=float)).groupby(c["group_id"].astype(str).to_numpy()).sum()
    by_group: dict[str, list] = {}
    for r in rows:
        if r["group_id"] in leaves.index and leaves.at[r["group_id"], "leaf"]:
            by_group.setdefault(r["group_id"], []).append(r)
    reg_of = None
    done = {}
    place_cache: dict = {}         # one split per distinct place (Canada lists ~400 rows over ~100 places)
    for g, rs in by_group.items():
        # Each row is that place's share of the group; the group's cited national total is in the
        # notes ("Cited total N; map before M"). The build adds N minus what the map has now.
        import re
        places = [(r, _f(r["people"]) or 0.0) for r in rs]
        cited = None
        for r in rs:
            m_ = re.search(r"Cited total\s*([\d,\.]+)", r.get("note") or "")
            if m_:
                cited = float(m_.group(1).replace(",", ""))
                break
        rows_sum = sum(p for _, p in places)
        target = cited if cited else rows_sum + have.get(g, 0.0)
        need = target - have.get(g, 0.0)
        if need < 50 or rows_sum <= 0:
            continue
        scale = need / rows_sum
        added = 0.0
        for r, ppl in places:
            want = ppl * scale
            if want < 50:
                continue
            donors = [d.strip() for d in (r.get("donors") or "").replace(";", "|").split("|") if d.strip() and d.strip() != "*"]
            if r.get("place_type", "").strip() == "admin1":
                key = ("a", (r.get("place_name") or "").strip())
                if key not in place_cache:
                    sel = _region_cells(iso3, cells, frozenset([key[1]]))
                    if not len(sel):
                        info.setdefault("overlay_minorities_skipped", []).append(f"no cells/boundary for {key[1]}")
                        place_cache[key] = set()
                    else:
                        c, lab, newmap = refine(c, lab, cells, sel)
                        place_cache[key] = set(newmap.values())
                labs_in = place_cache[key]
            else:
                lon, lat, rad = _f(r.get("lon")), _f(r.get("lat")), _f(r.get("radius_km")) or 10.0
                if lon is None or lat is None:
                    continue
                key = ("p", round(lon, 4), round(lat, 4), rad)
                if key not in place_cache:
                    sel = _cells_near(cells, lon, lat, rad)
                    c, lab, newmap = refine(c, lab, cells, sel)
                    place_cache[key] = set(newmap.values())
                labs_in = place_cache[key]
            if not labs_in:
                continue
            in_lab = c["label"].isin(labs_in).to_numpy()
            dmask = in_lab & _mask(c, lambda x: x in donors) if donors else in_lab & ~_mask(c, lambda x: x == g)
            if not (c["count"].to_numpy()[dmask] > 0).any():
                dmask = in_lab & ~_mask(c, lambda x: x == g)
            dl = pd.Series(np.where(dmask, c["count"].to_numpy(dtype=float), 0.0)).groupby(c["label"].to_numpy()).sum()
            dl = dl[dl > 0]
            if dl.sum() <= 0:
                continue
            per = dl / dl.sum() * min(want, 0.9 * dl.sum())
            c, short = _take(c, per, dmask)
            got = per - short
            rest = want - float(got.sum())
            if donors and rest >= 50:
                # the named donors there are too few (small peoples counted inside a big neighbour):
                # the rest comes from everyone else in the place, at most 60% of them
                omask = in_lab & ~_mask(c, lambda x: x == g)
                ol = pd.Series(np.where(omask, c["count"].to_numpy(dtype=float), 0.0)).groupby(c["label"].to_numpy()).sum()
                ol = ol[ol > 0]
                if ol.sum() > 0:
                    per2 = ol / ol.sum() * min(rest, 0.6 * ol.sum())
                    c, short2 = _take(c, per2, omask)
                    got = got.add(per2 - short2, fill_value=0.0)
            c = _add_rows(c, pd.DataFrame({"label": got.index.to_numpy(), "group_id": g, "count": got.to_numpy()}), "overlay:minorities")
            added += float(got.sum())
        if added:
            done[g] = round(added)
    if done:
        info["overlay_minorities"] = done
    return c, lab


def camps(iso3: str, c: pd.DataFrame, lab: np.ndarray, cells, info: dict):
    """Refugee camps get their refugees (taxonomy/overlays/displacement/camps.csv; D-043): the
    camp's cells get their own unit, and its people become the camp's groups (cited group mix, or
    the origin country's mix), taken from the host groups there. IDP sites keep the area's mix."""
    from .cells import camp_rows, camp_cells
    rows = camp_rows(iso3)
    if not rows:
        return c, lab
    from .origin import origin_mix
    from .build import leaf_table
    lt = leaf_table()
    placed = 0.0
    camp_labels: set = set()
    for r in rows:
        mix = _mix(r.get("origin_group_ids") or "")
        mix = {g: w for g, w in mix.items() if g in lt.index and lt.at[g, "leaf"]}
        if not mix and r.get("origin_iso3") and r["origin_iso3"].upper() != iso3:
            mix = origin_mix(r["origin_iso3"].upper(), destination=iso3) or {}
        if not mix:
            continue
        sel = camp_cells(cells, r["_lon"], r["_lat"], r["_r"])
        if not len(sel):
            continue
        c, lab, newmap = refine(c, lab, cells, sel)
        labs = set(newmap.values())
        in_lab = c["label"].isin(labs).to_numpy()
        donor = in_lab & ~_mask(c, lambda g: g in mix)
        dl = pd.Series(np.where(donor, c["count"].to_numpy(dtype=float), 0.0)).groupby(c["label"].to_numpy()).sum()
        dl = dl[dl > 0]
        if dl.sum() <= 0:
            continue
        want = dl / dl.sum() * min(r["_pop"], 0.97 * dl.sum())
        c, short = _take(c, want, donor)
        got = want - short
        s_ = sum(mix.values())
        add = pd.concat([pd.DataFrame({"label": got.index.to_numpy(), "group_id": g, "count": got.to_numpy() * w / s_}) for g, w in mix.items()], ignore_index=True)
        c = _add_rows(c, add, "overlay:camps")
        placed += float(got.sum())
        # Relocate, don't duplicate: the same groups elsewhere in the country (e.g. Rohingya spread
        # by national figures) shrink by what the camp now holds; their places go back to the
        # other groups of those units.
        new_labels = set(labs)
        for g, w in mix.items():
            amount = float(got.sum()) * w / s_
            m_out = _mask(c, lambda x, g=g: x == g) & ~c["label"].isin(new_labels | camp_labels).to_numpy()
            out_tot = float(c["count"].to_numpy()[m_out].sum())
            if out_tot <= 0:
                continue
            k = min(amount, out_tot) / out_tot
            per_lab = pd.Series(np.where(m_out, c["count"].to_numpy(dtype=float) * k, 0.0)).groupby(c["label"].to_numpy()).sum()
            c = c.assign(count=np.where(m_out, c["count"].to_numpy(dtype=float) * (1 - k), c["count"].to_numpy(dtype=float)))
            c = _give_back(c, per_lab[per_lab > 0], ~_mask(c, lambda x: x in mix) & ~c["label"].isin(new_labels | camp_labels).to_numpy())
        camp_labels |= new_labels
    if placed:
        info["overlay_camps"] = round(placed)
    return c, lab


@lru_cache(maxsize=1)
def refugees_2026() -> dict[str, dict[str, float]]:
    out: dict[str, dict] = {}
    for r in _rows("displacement/refugees_by_country_2026.csv"):
        n = _f(r.get("people"))
        if n:
            out.setdefault(r["iso3_host"].upper(), {})[r["origin_iso3"].upper()] = n
    return out


def internal_migration(iso3: str, c: pd.DataFrame, lab: np.ndarray, cells, info: dict, units=None) -> pd.DataFrame:
    """Migrants since the census (taxonomy/overlays/internal_migration.csv; D-065, D-066). The build scales
    each census unit's mix to the grid, so a place that grew by migration keeps its census-year mix. A
    growth group (units' `growth_group`, else `rescale_group`, else the unit; India: the sub-district, China:
    the 2000 county) that grew faster than its ADM1 region as a whole is taken to hold in-migrants:
    grid - base x (region's grid/base ratio), base = the units' `base_pop` (China: 2000 census) else
    `source_pop`, at most `cap` of the group, placed in its urban units first (`urban` column, else unit_id
    ending '|U'), each part in proportion to its grid people. A row may set `total` (a census count of the
    row's migrants): the amounts are then only weights, scaled to it. `from_group` (default everyone) is the
    group the migrants replace (China: eas.han.unspecified, so minorities stay). Rows name ADM2 districts or,
    with place_type admin1, ADM1 regions; a row naming several is raked as one. The migrants take the row's
    `to_mix`, leaning towards the units where each group already lived (chain migration): unit u gets
    to_mix[g] x (u's share of g / the row's)^alpha, raked so the row's migrants as a whole have exactly
    to_mix. Runs first, on the census units. Unit totals are unchanged."""
    rows = [r for r in _rows("internal_migration.csv") if r.get("iso3", "").upper() == iso3]
    if not rows or units is None or not {"label", "source_pop", "grid_pop"} <= set(units.columns):
        return c
    import geopandas as gpd
    from .build import leaf_table
    lt = leaf_table()
    u = pd.DataFrame(units.drop(columns="geometry", errors="ignore"))
    u["base"] = u["base_pop"] if "base_pop" in u.columns else u["source_pop"]
    u = u[(u["base"] > 0) & (u["grid_pop"] > 0)].copy()
    u["grp"] = next((u[k] for k in ("growth_group", "rescale_group") if k in u.columns), u["unit_id"])
    u["urban"] = u["urban"].astype(bool) if "urban" in u.columns else u["unit_id"].astype(str).str.endswith("|U")
    # each unit's ADM1 and ADM2 by its population-weighted centre
    W, t = cells.shape[1], cells.transform
    lon = t.c + (cells.idx % W + 0.5) * t.a; lat = t.f + (cells.idx // W + 0.5) * t.e
    n = int(lab.max()) + 1
    p = cells.pop.astype(np.float64)
    sw = np.bincount(lab, weights=p, minlength=n)
    cx = np.bincount(lab, weights=p * lon, minlength=n) / np.where(sw > 0, sw, 1)
    cy = np.bincount(lab, weights=p * lat, minlength=n) / np.where(sw > 0, sw, 1)
    u = u[u["label"] < n]
    labs = u["label"].to_numpy(dtype=np.int64)
    pts = gpd.GeoDataFrame({"label": labs}, geometry=gpd.points_from_xy(cx[labs], cy[labs]), crs=4326).to_crs(3857)
    a1 = _adm(iso3, 1)
    if a1 is None:
        return c
    j1 = gpd.sjoin_nearest(pts, a1[["shapeName", "geometry"]].to_crs(3857)).drop_duplicates("label")
    u["adm1"] = u["label"].map(dict(zip(j1["label"], j1["shapeName"].astype(str).str.strip())))
    names1, names2, by_key = {}, {}, {}
    for r in rows:
        by_key[r["place_name"]] = r
        tgt = names1 if (r.get("place_type") or "").strip() == "admin1" else names2
        for nm in (r.get("place_name") or "").split("|"):
            tgt[nm.strip()] = r["place_name"]
    u["row"] = u["adm1"].map(names1)
    if names2:
        a2 = _adm(iso3, 2)
        if a2 is not None:
            j2 = gpd.sjoin_nearest(pts, a2[["shapeName", "geometry"]].to_crs(3857)).drop_duplicates("label")
            u["adm2"] = u["label"].map(dict(zip(j2["label"], j2["shapeName"].astype(str).str.strip())))
            key2 = u["adm2"].where(u["adm2"].isin(names2), u["adm1"] + "/" + u["adm2"])
            u["row"] = u["row"].fillna(key2.map(names2))
    # in-migrants per growth group (against the whole ADM1 region, rows or not), then per unit
    st = u.groupby("adm1")[["grid_pop", "base"]].sum()
    st_ratio = (st["grid_pop"] / st["base"]).to_dict()
    g = u.groupby("grp").agg(grid=("grid_pop", "sum"), base=("base", "sum"), adm1=("adm1", "first"))
    want = (g["grid"] - g["base"] * g["adm1"].map(st_ratio)).clip(lower=0.0)
    u = u[u["row"].notna()].copy()
    if not len(u):
        return c
    u["cap"] = u["row"].map({k: (_f(r.get("cap") or "") or 0.5) for k, r in by_key.items()})
    tot_l = c.groupby("label")["count"].sum()
    frm_of = {k: (r.get("from_group") or "*").strip() or "*" for k, r in by_key.items()}
    avail = {}
    for frm in set(frm_of.values()):
        if frm == "*":
            avail[frm] = tot_l * 0.95
        else:
            avail[frm] = c[c["group_id"].astype(str) == frm].groupby("label")["count"].sum() * 0.95
    u["room"] = np.minimum(u["grid_pop"] * u["cap"],
                           [float(avail[frm_of[k]].get(l, 0.0)) for k, l in zip(u["row"], u["label"])])
    v = pd.Series(0.0, index=u.index)
    for grp, d in u.groupby("grp"):
        left = min(float(want.get(grp, 0.0)), float(d["room"].sum()))
        for part in (d[d["urban"]], d[~d["urban"]]):
            for _ in range(3):                       # in proportion to grid people, within each unit's room
                free = part["room"] - v[part.index]
                free = free[free > 1e-9]
                if left <= 1e-9 or not len(free):
                    break
                w_ = part.loc[free.index, "grid_pop"]
                give = np.minimum(free, left * w_ / w_.sum())
                v[give.index] += give
                left -= float(give.sum())
    u["v"] = v
    short = 0.0
    for key, d in u.groupby("row"):                  # census totals: amounts become weights
        tot = _f(by_key[key].get("total") or "")
        if tot and d["v"].sum() > 0:
            u.loc[d.index, "v"] = np.minimum(d["v"] * tot / d["v"].sum(), d["room"])
            short += max(tot - float(u.loc[d.index, "v"].sum()), 0.0)
    u = u[u["v"] > 1.0]
    if not len(u):
        return c
    # migrant mix per unit: the row's mix, leaning to where each group lived (raked to the row's mix)
    add_parts = []
    take = {}                                        # (from_group) -> per-label people replaced
    moved_all = 0.0
    for key, d in u.groupby("row"):
        r = by_key[key]
        to = {gg: w for gg, w in _mix(r.get("to_mix") or "").items() if gg in lt.index and lt.at[gg, "leaf"]}
        if not to:
            continue
        alpha = _f(r.get("alpha") or "")
        alpha = 1.0 if alpha is None else alpha
        T = pd.Series(to) / sum(to.values())
        vv = d.groupby("label")["v"].sum()
        L = vv.index.to_numpy()
        sub = c[c["label"].isin(L) & c["group_id"].astype(str).isin(T.index)]
        have = sub.groupby(["label", "group_id"], observed=True)["count"].sum().unstack(fill_value=0.0)
        have = have.reindex(index=L, columns=T.index, fill_value=0.0)
        sh_u = have.div(tot_l.reindex(L).replace(0, np.nan), axis=0).fillna(0.0)
        sh_d = have.sum() / tot_l.reindex(L).sum()
        lq = sh_u.div(sh_d.replace(0, np.nan), axis=1).fillna(1.0).clip(0.05, 20.0) ** alpha
        M = lq * T
        for _ in range(30):
            M = M.div(M.sum(axis=1).replace(0, np.nan), axis=0).fillna(0.0)
            got = M.mul(vv, axis=0).sum()
            M = M * (T * vv.sum() / got.replace(0, np.nan)).fillna(0.0)
        M = M.div(M.sum(axis=1).replace(0, np.nan), axis=0).fillna(0.0)
        A = M.mul(vv, axis=0).stack().rename("count").reset_index()
        A.columns = ["label", "group_id", "count"]
        add_parts.append(A[A["count"] > 0])
        tk = take.setdefault(frm_of[key], pd.Series(dtype=float))
        take[frm_of[key]] = tk.add(vv, fill_value=0.0)
        moved_all += float(vv.sum())
    if not add_parts:
        return c
    cnt = c["count"].to_numpy(dtype=float).copy()
    labv = c["label"].to_numpy()
    gid = c["group_id"].astype(str).to_numpy()
    for frm, tk in take.items():
        if frm == "*":
            f_ = 1 - (pd.Series(labv).map(tk).fillna(0.0) / pd.Series(labv).map(tot_l)).to_numpy()
            cnt = cnt * f_
        else:
            m = gid == frm
            have_f = c[m].groupby("label")["count"].sum()
            f_ = 1 - (pd.Series(labv[m]).map(tk).fillna(0.0) / pd.Series(labv[m]).map(have_f)).to_numpy()
            cnt[m] = cnt[m] * f_
    c = c.assign(count=cnt)
    c = _add_rows(c, pd.concat(add_parts, ignore_index=True), "overlay:internal_migration")
    info["overlay_internal_migration"] = {"people": round(moved_all), "rows": int(u["row"].nunique()),
                                          "short_of_totals": round(short)}
    return c


def apply(iso3: str, c: pd.DataFrame, lab: np.ndarray, cells, info: dict, units=None):
    """Run every overlay. Returns (counts, unit labels): some overlays give places their own labels."""
    iso3 = iso3.upper()
    c = internal_migration(iso3, c, lab, cells, info, units)      # first: it needs the census units' labels
    c = region_split(iso3, c, lab, cells, info)
    c, lab = camps(iso3, c, lab, cells, info)
    c = second_generation(iso3, c, lab, cells, info)
    c = growth(iso3, c, lab, cells, info, units)
    c = white_latam(iso3, c, info)
    c = european_minority(iso3, c, lab, cells, info)
    c, lab = minorities(iso3, c, lab, cells, info)
    c, lab = convert(iso3, c, lab, cells, info)
    c, lab = relocate(iso3, c, lab, cells, info)
    c, lab = multiracial(iso3, c, lab, cells, info)
    c = jewish(iso3, c, lab, cells, info)          # last: it draws on the European groups the others set
    return c[c["count"] > 1e-6].reset_index(drop=True), lab
