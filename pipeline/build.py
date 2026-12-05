"""Country build: adapter output -> harmonise -> rescale to grid -> sample dots (brief section 7).

An adapter returns an `AdapterResult` with polygon `units` and a long `counts` table
(`unit_id, group_id, count, basis, confidence, source_id, year`). The Tier 4 model returns
labels directly instead of polygons.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import logging
import time
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from . import cells as C
from .paths import DOTS, SOURCES, STATS, interim
from .taxonomy import load_groups

log = logging.getLogger("dots")
PEOPLE_PER_DOT = 100
COUNT_COLUMNS = ["unit_id", "group_id", "count", "basis", "confidence", "source_id", "year"]


@dataclass
class AdapterResult:
    counts: pd.DataFrame                    # COUNT_COLUMNS
    units: "object | None" = None           # GeoDataFrame: unit_id, name, admin_level, geometry, source_pop
    labels: "np.ndarray | None" = None      # alternative to units: label per populated cell
    label_units: "pd.DataFrame | None" = None  # label -> unit_id, name, admin_level, source_pop
    meta: dict = field(default_factory=dict)
    # Optional finer placement inside units (city detail, Dec 2026; see refine_fine): a sub-unit per
    # populated cell (0 = none) and placement weights (sub, group_id, count) from a finer table.
    fine_labels: "np.ndarray | None" = None
    fine_counts: "pd.DataFrame | None" = None


# ---------------------------------------------------------------- hashing (deterministic RNG)

def _splitmix64(x: np.ndarray) -> np.ndarray:
    x = x.astype(np.uint64, copy=True)
    with np.errstate(over="ignore"):
        x += np.uint64(0x9E3779B97F4A7C15)
        x = (x ^ (x >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
        x = (x ^ (x >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
        x ^= x >> np.uint64(31)
    return x


def _u01(x: np.ndarray) -> np.ndarray:
    return (_splitmix64(x) >> np.uint64(11)).astype(np.float64) / float(1 << 53)


def _seed(*parts) -> int:
    return int.from_bytes(hashlib.sha256("|".join(map(str, parts)).encode()).digest()[:8], "little")


# ---------------------------------------------------------------- taxonomy lookups

def leaf_table() -> pd.DataFrame:
    raw, tax = load_groups()
    parents = {n["parent"] for n in raw if n["parent"]}
    l1_gid = {n["id"]: n["gid"] for n in raw if n["level"] == 1}
    rows = []
    for n in raw:
        rows.append(dict(group_id=n["id"], gid=n["gid"], level=n["level"], leaf=n["id"] not in parents,
                         l1=tax.l1_of(n["id"]), l1_gid=l1_gid[tax.l1_of(n["id"])]))
    return pd.DataFrame(rows).set_index("group_id")


# ---------------------------------------------------------------- stages

def run_adapter(iso3: str) -> AdapterResult:
    path = SOURCES / iso3.upper() / "adapter.py"
    spec = importlib.util.spec_from_file_location(f"adapter_{iso3}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.run()


def harmonise(iso3: str, counts: pd.DataFrame, leaves: pd.DataFrame) -> pd.DataFrame:
    missing = set(COUNT_COLUMNS) - set(counts.columns)
    if missing:
        raise ValueError(f"{iso3}: counts missing columns {sorted(missing)}")
    c = counts[COUNT_COLUMNS].copy()
    c["unit_id"] = c["unit_id"].astype(str)
    unknown = sorted(set(c.group_id) - set(leaves.index))
    if unknown:
        raise ValueError(f"{iso3}: unknown group ids {unknown[:20]}")
    notleaf = sorted(g for g in set(c.group_id) if not leaves.at[g, "leaf"])
    if notleaf:
        raise ValueError(f"{iso3}: counts must use leaves, got {notleaf[:20]}")
    if (c["count"] < 0).any():
        raise ValueError(f"{iso3}: negative counts")
    c = c[c["count"] > 0]
    # Same unit+group from several source rows (fractional splits) are summed.
    agg = c.groupby(["unit_id", "group_id"], as_index=False).agg(
        count=("count", "sum"), basis=("basis", "first"), confidence=("confidence", "first"),
        source_id=("source_id", "first"), year=("year", "first"))
    return agg


def label_units(iso3: str, res: AdapterResult, cells: C.Cells) -> tuple[np.ndarray, pd.DataFrame, dict]:
    """Return per-cell labels, a unit table (label, unit_id, …) and diagnostics."""
    info: dict = {}
    if res.labels is not None:
        lab = res.labels.astype(np.uint32, copy=False)
        ut = res.label_units.copy()
    else:
        u = res.units.reset_index(drop=True).copy()
        u["unit_id"] = u["unit_id"].astype(str)
        u["label"] = np.arange(1, len(u) + 1, dtype=np.uint32)
        t0 = time.time()
        lab = C.rasterize_labels(cells, u.geometry, u["label"].to_numpy())
        info["rasterize_s"] = round(time.time() - t0, 1)
        lab, finfo = C.fill_unlabelled(cells, lab)
        info.update(finfo)
        ut = pd.DataFrame(u.drop(columns="geometry"))
        # Units too small to own a populated cell: hand their counts to the unit at their
        # representative point (positions are then accurate to the neighbouring unit).
        owned = np.bincount(lab, minlength=len(u) + 1)[1:] > 0
        ut["merged_into"] = ut["unit_id"]
        if (~owned).any():
            rp = u.geometry[~owned].representative_point()
            tgt = C.nearest_label(cells, lab, rp.x.to_numpy(), rp.y.to_numpy())
            lab2uid = dict(zip(ut["label"], ut["unit_id"]))
            ut.loc[~owned, "merged_into"] = [lab2uid[int(t)] for t in tgt]
            info["units_without_cells"] = int((~owned).sum())
    ut = ut.reset_index(drop=True)
    if "merged_into" not in ut:
        ut["merged_into"] = ut["unit_id"]
    return lab, ut, info


def rescale(iso3: str, counts: pd.DataFrame, lab: np.ndarray, ut: pd.DataFrame, cells: C.Cells) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Scale each unit's counts to the population the grid puts inside it (stage 4)."""
    info: dict = {}
    remap = dict(zip(ut["unit_id"], ut["merged_into"]))
    c = counts.copy()
    c["unit_id"] = c["unit_id"].map(lambda x: remap.get(x, x))
    lost = sorted(set(c.unit_id) - set(ut.unit_id))
    if lost:
        info["counts_for_unknown_units"] = len(lost)
        c = c[c.unit_id.isin(ut.unit_id)]
    c = c.groupby(["unit_id", "group_id"], as_index=False).agg(
        count=("count", "sum"), basis=("basis", "first"), confidence=("confidence", "first"),
        source_id=("source_id", "first"), year=("year", "first"))
    uid2lab = dict(zip(ut["unit_id"], ut["label"]))
    nlab = int(max(lab.max(initial=0), ut["label"].max())) + 2
    gpop = np.bincount(lab, weights=cells.pop.astype(np.float64), minlength=nlab)
    rest_label = nlab - 1
    if gpop[0] > 0:
        # Populated cells no unit claims, far from every unit: give them the national mix.
        lab = lab.copy()
        lab[lab == 0] = rest_label
        gpop = np.bincount(lab, weights=cells.pop.astype(np.float64), minlength=nlab)
        info["rest_pop"] = float(gpop[rest_label])
    c["label"] = c["unit_id"].map(uid2lab).astype(np.int64)
    if "rescale_group" in ut.columns:
        # Small census units (D-014): match the grid at a coarser region and keep the census's
        # own distribution between the units inside it. Units are drawn only where counts exist.
        grp = dict(zip(ut["label"], ut["rescale_group"]))
        c["rg"] = c["label"].map(grp)
        lab_rg = pd.Series(gpop, index=np.arange(nlab)).rename("g").to_frame()
        lab_rg["rg"] = lab_rg.index.map(grp)
        g_rg = lab_rg.groupby("rg")["g"].sum()
        t_rg = c.groupby("rg")["count"].sum()
        f = (g_rg / t_rg).reindex(c["rg"]).to_numpy()
        c["count"] = c["count"] * f
        c = c.drop(columns="rg")
        info["rescale_level"] = "rescale_group"
        rr = (g_rg / t_rg).dropna()
        info["rescale_ratio_p5_p50_p95"] = [round(float(rr.quantile(q)), 3) for q in (0.05, 0.5, 0.95)]
        info["grid_pop_total"] = float(gpop.sum())
        have_counts = set(c["label"])
        moved = 0.0
        counted_rg = set(t_rg[t_rg > 0].index)
        for l in range(1, nlab):
            # The rest unit, and units whose whole group has no counts, keep their grid people: they
            # take the national mix below (before, they were dropped: 5.3M in Pakistan's AJK/GB).
            if l not in have_counts and l != rest_label and grp.get(l) in counted_rg:
                moved += gpop[l]
                gpop[l] = 0.0  # their grid people are drawn in the counted units of the same group
        info["grid_pop_in_units_without_counts"] = moved
    else:
        tot = c.groupby("label")["count"].transform("sum")
        c["count"] = c["count"] * gpop[c["label"]] / tot
    national = c.groupby("group_id")["count"].sum()
    national = national / national.sum()
    # Units with grid population but no counts, and the rest unit, take the national mix.
    have = set(c["label"])
    need = [l for l in range(1, nlab) if gpop[l] > 0 and l not in have]
    if need:
        extra = pd.DataFrame([(l, g, gpop[l] * s) for l in need for g, s in national.items()],
                             columns=["label", "group_id", "count"])
        extra["basis"] = "modelled"; extra["confidence"] = "low"; extra["source_id"] = "national_mix"; extra["year"] = None
        extra["unit_id"] = [("_rest" if l == rest_label else ut.loc[ut.label == l, "unit_id"].iloc[0]) for l in extra["label"]]
        info["units_given_national_mix"] = len(need)
        info["_need_labels"] = [int(l) for l in need]
        info["pop_given_national_mix"] = float(sum(gpop[l] for l in need))
        c = pd.concat([c, extra], ignore_index=True)
    c = c[c["count"] > 0]
    units = ut.copy()
    units["grid_pop"] = gpop[units["label"].to_numpy()]
    if "source_pop" in units:
        sp = units.groupby("merged_into")["source_pop"].transform("sum")
        units["ratio"] = np.where(sp > 0, units["grid_pop"] / sp, np.nan)
        big = units[(units.unit_id == units.merged_into) & ((units.ratio > 1.15) | (units.ratio < 1 / 1.15))]
        info["units_ratio_off_15pct"] = int(len(big))
    info["grid_pop"] = info.pop("grid_pop_total", float(gpop.sum()))
    info["counted_pop"] = float(c["count"].sum())
    return c, units, info, lab


def fill_rest_with_model(iso3: str, c: pd.DataFrame, lab: np.ndarray, cells: C.Cells, need: list[int]) -> tuple[pd.DataFrame, np.ndarray]:
    """Populated cells that no source unit counts (territory a census did not cover, or units
    published without counts) get the Tier 4 model's local composition instead of the national mix."""
    from .model_tier4 import model_country
    need = np.array(sorted(set(need)), dtype=np.int64)
    mask = np.isin(lab, need)
    c = c[~c["label"].isin(need)]
    m = model_country(iso3)
    mlab = m.labels[mask].astype(np.int64)
    rest_pop = np.bincount(mlab, weights=cells.pop[mask].astype(np.float64), minlength=len(m.label_units) + 1)
    lu = m.label_units.set_index("unit_id")
    mc = m.counts.copy()
    mc["mlabel"] = mc["unit_id"].map(lu["label"]).astype(np.int64)
    mc["frac"] = rest_pop[mc["mlabel"]] / lu.loc[mc["unit_id"], "source_pop"].to_numpy()
    mc = mc[mc["frac"] > 0]
    base = int(max(lab.max(), c["label"].max())) + 1
    mc["count"] = mc["count"] * mc["frac"]
    mc["label"] = base + mc["mlabel"]
    mc["unit_id"] = "_rest_" + mc["unit_id"]
    new_lab = lab.copy()
    new_lab[mask] = (base + mlab).astype(new_lab.dtype)
    c = pd.concat([c, mc[["unit_id", "group_id", "count", "basis", "confidence", "source_id", "year", "label"]]],
                  ignore_index=True)
    return c, new_lab


def sample(iso3: str, c: pd.DataFrame, lab: np.ndarray, cells: C.Cells, leaves: pd.DataFrame) -> pd.DataFrame:
    """Counts -> dots (stage 6). Deterministic: identical inputs give identical dots."""
    ckey = np.uint64(_seed(iso3) & 0xFFFFFFFFFFFF)
    gid = leaves.loc[c["group_id"], "gid"].to_numpy().astype(np.uint64)
    labs = c["label"].to_numpy().astype(np.uint64)
    # Random rounding seeded by (country, unit, group).
    with np.errstate(over="ignore"):
        u = _u01((labs * np.uint64(1_000_003) + gid) ^ ckey)
    people = c["count"].to_numpy() / PEOPLE_PER_DOT
    k = np.floor(people).astype(np.int64) + (u < (people - np.floor(people)))
    dot_lab = np.repeat(labs.astype(np.int64), k)
    dot_gid = np.repeat(gid.astype(np.uint16), k)
    if len(dot_lab) == 0:
        return pd.DataFrame(columns=["lon", "lat", "gid", "l1"])
    # Cells grouped by label with a cumulative population index.
    order = np.argsort(lab, kind="stable")
    slab = lab[order]
    cum = np.cumsum(cells.pop[order].astype(np.float64))
    lo = np.searchsorted(slab, dot_lab, side="left")
    hi = np.searchsorted(slab, dot_lab, side="right")
    base = np.where(lo > 0, cum[np.maximum(lo - 1, 0)], 0.0)
    span = cum[hi - 1] - base
    rng = np.random.default_rng(_seed("pos", iso3))
    target = base + rng.random(len(dot_lab)) * span
    pos = np.clip(np.searchsorted(cum, target, side="right"), lo, hi - 1)
    cell = cells.idx[order[pos]]
    rows, cols = cell // cells.shape[1], cell % cells.shape[1]
    t = cells.transform
    lon = t.c + (cols + rng.random(len(cell))) * t.a
    lat = t.f + (rows + rng.random(len(cell))) * t.e
    l1 = leaves.set_index("gid").loc[dot_gid.astype(int), "l1_gid"].to_numpy().astype(np.uint8)
    perm = rng.permutation(len(lon))  # shuffle so no group is drawn on top
    return pd.DataFrame({"lon": lon[perm].astype(np.float32), "lat": lat[perm].astype(np.float32),
                         "gid": dot_gid[perm], "l1": l1[perm]})


def refine_fine(c: pd.DataFrame, lab: np.ndarray, cells: C.Cells, fine_lab: np.ndarray, fine_counts: pd.DataFrame,
                leaves: pd.DataFrame) -> tuple[pd.DataFrame, np.ndarray, dict]:
    """Place each unit's people inside the unit by a finer table, after resolve and overlays.

    Every (unit, group) count is split over the unit's sub-units (cells sharing a unit label and a
    fine label) in proportion to that group's fine count. Groups the fine table has none of in the unit
    (e.g. people an overlay converted or added) fill the sub-units up to each one's share of the unit's
    people in the fine table, so sub-unit totals follow the fine table (without fine people in the
    unit: the sub-units' grid population, as sampling would do anyway). Small rows go whole to one
    sub-unit drawn with these weights. Unit and national totals are unchanged; overlays work on the
    coarse units exactly as without the fine table. A fine_counts row with group_id "*" only adds to
    its sub-unit's people (the fill target), for no group: India's non-tribal population by village."""
    info: dict = {}
    M = int(fine_lab.max()) + 1
    key = lab.astype(np.int64) * M + fine_lab
    # (unit, sub-unit) combos numbered in key order; hash-based factorize instead of np.unique keeps
    # the peak memory of India-sized grids (1e8+ cells) low, with the same numbering.
    codes, uk = pd.factorize(key, sort=False)
    del key
    rank = np.empty(len(uk), dtype=np.uint32)
    o = np.argsort(uk)
    rank[o] = np.arange(1, len(uk) + 1, dtype=np.uint32)
    uk = uk[o]
    new_lab = rank[codes]                                       # one label per (unit, sub-unit)
    del codes, rank, o
    combo = pd.DataFrame({"combo": np.arange(1, len(uk) + 1), "L": uk // M, "sub": uk % M})
    pop = cells.pop
    combo["cpop"] = np.bincount(new_lab, weights=pop, minlength=len(uk) + 1)[1:]
    spop = np.bincount(fine_lab, weights=pop, minlength=M)
    combo["frac"] = combo.cpop / np.where(spop[combo["sub"]] > 0, spop[combo["sub"]], 1)
    gid = leaves["gid"]

    def gids(col: pd.Series) -> np.ndarray:          # group_id -> gid without a string per row
        cat = col.astype("category")
        names = cat.cat.categories.astype(str)
        m = gid.reindex(names).to_numpy(dtype=np.float64, copy=True)
        m[np.asarray(names == "*")] = -1             # "*": weight that only sets sub-unit totals
        codes = cat.cat.codes.to_numpy()
        return np.where(codes >= 0, m[codes], np.nan)

    fc = pd.DataFrame({"sub": fine_counts["sub"].to_numpy().astype(np.int64), "g": gids(fine_counts["group_id"]),
                       "w": fine_counts["count"].to_numpy(dtype=np.float64)})
    fc = fc[(fc.w > 0) & fc.g.notna() & (fc["sub"] > 0)]
    fc["g"] = fc.g.astype(np.int64)
    W = fc.merge(combo[combo["sub"] > 0][["combo", "L", "sub", "frac"]], on="sub")
    W["w"] = W.w * W.frac
    W = W[W.w > 0][["combo", "L", "g", "w"]]
    W["wsum"] = W.groupby(["L", "g"]).w.transform("sum")
    rows = pd.DataFrame({"i": np.arange(len(c)), "L": c["label"].to_numpy().astype(np.int64),
                         "g": gids(c["group_id"]).astype(np.int64),
                         "n": c["count"].to_numpy(dtype=np.float64)})
    a = rows.merge(W, on=["L", "g"])
    a["n"] = a.n * a.w / a.wsum
    done = np.zeros(len(c), bool)
    done[a.i.to_numpy()] = True
    # Groups the fine table does not know in a unit fill each sub-unit up to its share of the unit's
    # people in the fine table (grid population where the fine table has nobody in the unit).
    cw = combo[["combo", "L", "cpop"]].set_index("combo")
    cw["wtot"] = W.groupby("combo").w.sum().reindex(cw.index, fill_value=0.0)
    lw = cw.groupby("L").wtot.transform("sum")
    cw["tshare"] = np.where(lw > 0, cw.wtot / lw.where(lw > 0, 1), cw.cpop / cw.groupby("L").cpop.transform("sum"))
    cw["target"] = cw.tshare * cw.L.map(rows.groupby("L").n.sum()).fillna(0.0)
    cw["cap"] = (cw.target - a.groupby("combo").n.sum().reindex(cw.index, fill_value=0.0)).clip(lower=0)
    lc = cw.groupby("L").cap.transform("sum")
    cw["fw"] = np.where(lc > 0, cw.cap, cw.tshare)
    # Rows of a dot or more are split over the sub-units; smaller rows (most of them) go whole to one
    # sub-unit drawn with those weights (same expected dots, without a row per sub-unit).
    rest = rows[~done]
    big = rest.n.to_numpy() >= PEOPLE_PER_DOT
    b = rest[big].merge(cw.reset_index()[["combo", "L", "fw"]], on="L")
    b["n"] = b.n * b.fw / b.groupby("i").fw.transform("sum").where(lambda x: x > 0, 1)
    sm = rest[~big]
    cs = cw.reset_index().sort_values(["L", "combo"])
    cL = cs.L.to_numpy()
    cum = np.cumsum(cs.fw.to_numpy())
    lo = np.searchsorted(cL, sm.L.to_numpy(), side="left")
    hi = np.searchsorted(cL, sm.L.to_numpy(), side="right")
    ok = hi > lo                                                 # rows whose unit owns cells
    sm, lo, hi = sm[ok], lo[ok], hi[ok]
    base = np.where(lo > 0, cum[np.maximum(lo - 1, 0)], 0.0)
    u = _u01(sm.i.to_numpy().astype(np.uint64) ^ np.uint64(_seed("fine") & 0xFFFFFFFFFFFF))
    pos = np.clip(np.searchsorted(cum, base + u * (cum[hi - 1] - base), side="right"), lo, hi - 1)
    s2 = pd.DataFrame({"i": sm.i.to_numpy(), "combo": cs.combo.to_numpy()[pos], "n": sm.n.to_numpy()})
    out = pd.concat([a[["i", "combo", "n"]], b[["i", "combo", "n"]], s2], ignore_index=True)
    out = out[out.n > 0]
    info["fine_rows"] = int(len(out))
    info["fine_pop_by_fine_table"] = float(a.n.sum())
    info["fine_pop_filled"] = float(b.n.sum() + s2.n.sum())   # groups the fine table lacks (see above)
    info["fine_pop_lost"] = float(rows.n.sum() - out.n.sum())     # rows whose unit owns no cell
    c2 = c.iloc[out.i.to_numpy()].reset_index(drop=True)
    c2["label"] = out.combo.to_numpy()
    c2["count"] = out.n.to_numpy()
    return c2, new_lab, info


def write_outputs(iso3: str, dots: pd.DataFrame, c: pd.DataFrame, units: pd.DataFrame, info: dict, meta: dict) -> None:
    DOTS.mkdir(parents=True, exist_ok=True)
    STATS.mkdir(parents=True, exist_ok=True)
    tbl = pa.Table.from_pandas(dots.assign(iso3=iso3.upper()), preserve_index=False)
    tbl = tbl.set_column(tbl.schema.get_field_index("iso3"), "iso3", tbl.column("iso3").dictionary_encode())
    pq.write_table(tbl, DOTS / f"{iso3.upper()}.parquet", compression="zstd")
    d = interim(iso3)
    c.drop(columns=["label"]).assign(iso3=iso3.upper()).to_parquet(d / "counts_scaled.parquet", index=False)
    units.assign(iso3=iso3.upper()).to_parquet(d / "units.parquet", index=False)
    people = c.groupby("group_id")["count"].sum()
    ndots = dots.groupby("gid").size()
    stats = {"iso3": iso3.upper(), "people": {g: round(float(v), 1) for g, v in people.items()},
             "dots_by_gid": {int(g): int(v) for g, v in ndots.items()}, "n_dots": int(len(dots)),
             "info": info, "meta": meta}
    (STATS / f"{iso3.upper()}.json").write_text(json.dumps(stats, indent=1, default=float))


def build_country(iso3: str, res: AdapterResult | None = None) -> dict:
    iso3 = iso3.upper()
    t0 = time.time()
    leaves = leaf_table()
    res = res or run_adapter(iso3)
    counts = harmonise(iso3, res.counts, leaves)
    cells = C.load_cells(iso3)
    lab, ut, info = label_units(iso3, res, cells)
    c, units, rinfo, lab = rescale(iso3, counts, lab, ut, cells)
    info.update(rinfo)
    need = info.pop("_need_labels", [])
    if res.labels is None and rinfo.get("pop_given_national_mix", 0) > 0.002 * rinfo["grid_pop"]:
        c, lab = fill_rest_with_model(iso3, c, lab, cells, need)
        info["national_mix_filled_by"] = "tier4_model"
    fine = (res.fine_labels, res.fine_counts) if res.fine_labels is not None else None
    save_stage(iso3, c, lab, units, info, res.meta, fine)
    return finish_country(iso3, c, lab, cells, units, info, res.meta, leaves, t0, fine)


# Stages 1-5 (adapter, harmonise, label, rescale) are the slow part. Their result is saved so that
# changes to the later steps (resolve, overlays, sampling) rebuild a country in seconds:
#     python -m pipeline.world build --from-stage ...
STAGE_TEXT = ("unit_id", "group_id", "basis", "confidence", "source_id")


def save_stage(iso3, c, lab, units, info, meta, fine=None) -> None:
    d = interim(iso3)
    if fine is not None:
        np.savez_compressed(d / "stage_fine_labels.npz", lab=fine[0])
        fine[1][["sub", "group_id", "count"]].to_parquet(d / "stage_fine_counts.parquet", index=False)
    else:
        for f in ("stage_fine_labels.npz", "stage_fine_counts.parquet"):
            (d / f).unlink(missing_ok=True)
    c2 = c.copy()
    c2["year"] = c2["year"].astype("string") if "year" in c2 else None
    c2.to_parquet(d / "stage_counts.parquet", index=False)
    np.savez_compressed(d / "stage_labels.npz", lab=lab)
    pd.DataFrame(units.drop(columns="geometry", errors="ignore")).to_parquet(d / "stage_units.parquet", index=False)
    (d / "stage_info.json").write_text(json.dumps({"info": info, "meta": meta}, default=str))


def has_stage(iso3: str) -> bool:
    d = interim(iso3)
    return all((d / f).exists() for f in ("stage_counts.parquet", "stage_labels.npz", "stage_units.parquet", "stage_info.json"))


def resume_country(iso3: str) -> dict:
    """Rebuild a country from its saved stage-5 result: resolve, overlays, dots."""
    iso3 = iso3.upper()
    t0 = time.time()
    d = interim(iso3)
    c = pd.read_parquet(d / "stage_counts.parquet")
    lab = np.load(d / "stage_labels.npz")["lab"]
    units = pd.read_parquet(d / "stage_units.parquet")
    st = json.loads((d / "stage_info.json").read_text())
    cells = C.load_cells(iso3)
    fine = None
    if (d / "stage_fine_labels.npz").exists() and (d / "stage_fine_counts.parquet").exists():
        fine = (np.load(d / "stage_fine_labels.npz")["lab"], pd.read_parquet(d / "stage_fine_counts.parquet"))
    return finish_country(iso3, c, lab, cells, units, st["info"], st["meta"], leaf_table(), t0, fine)


def finish_country(iso3, c, lab, cells, units, info, meta, leaves, t0, fine=None) -> dict:
    from .resolve import resolve
    from .overlay import apply as overlay
    c = c.astype({k: "category" for k in STAGE_TEXT if k in c.columns})
    c, rinfo2 = resolve(iso3, c, leaves)
    if rinfo2:
        info["resolved"] = rinfo2
    c, lab = overlay(iso3, c, lab, cells, info, units)
    cf, labf = c, lab
    if fine is not None:   # counts_scaled.parquet keeps the units; only the dots use the sub-units
        t1 = time.time()
        cf, labf, finfo = refine_fine(c, lab, cells, fine[0], fine[1], leaves)
        info.update(finfo, fine_seconds=round(time.time() - t1, 1))
    dots = sample(iso3, cf, labf, cells, leaves)
    del cf, labf
    info["n_dots"] = int(len(dots))
    info["seconds"] = round(time.time() - t0, 1)
    write_outputs(iso3, dots, c, units, info, meta)
    log.info("%s: %s", iso3, info)
    return info
