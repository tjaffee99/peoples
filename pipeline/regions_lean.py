"""Memory-lean regional model (D-020), written for China and Russia and used for every country.

Same method and same outputs as model_regions (D-020); only the bookkeeping differs, so that
China's 160 M populated cells fit beside other jobs in the shared 15 GB:
- no full-country float64 coordinate arrays: coordinates are computed (float32) only for the
  cells a step needs;
- the nearest-labelled-cell fill subsamples labelled cells by a fixed stride instead of
  drawing them with Generator.choice (which needs a full-length index array);
- class ids come from a dense lookup over the bounded key space instead of
  np.unique(..., return_inverse=True) on an int64 key;
- rasterisation uses smaller row blocks (Russia's grid is 432,000 columns wide).
Now the pipeline implementation: pipeline.model_tier4.model_regions delegates here.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from pipeline import cells as C
from pipeline import model_tier4 as M
from pipeline.build import AdapterResult

MAX_TREE = 20_000_000


def _xy(cells: C.Cells, sel: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    i = cells.idx[sel]
    t = cells.transform
    x = (np.float32(t.c) + ((i % cells.shape[1]).astype(np.float32) + np.float32(0.5)) * np.float32(t.a))
    y = (np.float32(t.f) + ((i // cells.shape[1]).astype(np.float32) + np.float32(0.5)) * np.float32(t.e))
    return x, y


def _fill(cells: C.Cells, lab: np.ndarray, max_km: float) -> tuple[np.ndarray, dict]:
    """As cells.fill_unlabelled, without full-length temporaries."""
    miss = lab == 0
    mi = np.flatnonzero(miss)
    info = {"unlabelled_cells": int(len(mi)), "unlabelled_pop": float(cells.pop[mi].sum())}
    if len(mi) == 0 or len(mi) == len(lab):
        info["filled_pop"] = 0.0
        return lab, info
    n_have = len(lab) - len(mi)
    step = max(1, n_have // MAX_TREE)
    have = np.arange(0, len(lab), step, dtype=np.int64)
    have = have[~miss[have]]
    del miss
    hx, hy = _xy(cells, have)
    k = np.float32(np.cos(np.radians(float(np.mean(hy, dtype=np.float64)))))
    tree = cKDTree(np.column_stack([hx * k, hy]))
    del hx, hy
    mx, my = _xy(cells, mi)
    d, j = tree.query(np.column_stack([mx * k, my]), distance_upper_bound=max_km / 111.0)
    ok = np.isfinite(d)
    lab = lab.copy()
    lab[mi[ok]] = lab[have[j[ok]]]
    info["filled_pop"] = float(cells.pop[mi[ok]].sum())
    info["still_unlabelled_pop"] = float(cells.pop[mi[~ok]].sum())
    return lab, info


def unit_labels(cells: C.Cells, units, max_km: float = 50.0, block_rows: int = 512) -> tuple[np.ndarray, dict]:
    """Label i+1 for the i-th unit polygon on every populated cell (lean fill within max_km)."""
    orig_rows = C.BLOCK_ROWS
    C.BLOCK_ROWS = block_rows
    try:
        u = units.reset_index(drop=True)
        ulab = C.rasterize_labels(cells, u.geometry, np.arange(1, len(u) + 1, dtype=np.uint32))
    finally:
        C.BLOCK_ROWS = orig_rows
    return _fill(cells, ulab, max_km)


def model_regions(iso3: str, units, counts: pd.DataFrame, max_km: float = 50.0, block_rows: int = 512,
                  ulab: np.ndarray | None = None) -> AdapterResult:
    """`ulab`: optional unit labels from `unit_labels(cells, units)` (label i+1 = i-th row of `units`),
    for adapters that need the units' grid population before fitting their counts (CHN)."""
    iso3 = iso3.upper()
    orig_rows = C.BLOCK_ROWS
    C.BLOCK_ROWS = block_rows
    try:
        cells = C.load_cells(iso3)
        u = units.reset_index(drop=True).copy()
        u["unit_id"] = u["unit_id"].astype(str)
        u["label"] = np.arange(1, len(u) + 1, dtype=np.uint32)
        if ulab is None:
            ulab = C.rasterize_labels(cells, u.geometry, u["label"].to_numpy())
            ulab, uinfo = _fill(cells, ulab, max_km)
        else:
            if len(ulab) != len(cells.pop) or int(ulab.max(initial=0)) > len(u):
                raise ValueError("ulab does not match the cells or the units")
            uinfo = {}
        G = M.greg()
        bx, by = _xy(cells, np.array([0, len(cells.idx) - 1]))
        cols = cells.idx % cells.shape[1]
        cmin, cmax = int(cols.min()), int(cols.max())
        del cols
        t = cells.transform
        x0, x1 = t.c + cmin * t.a, t.c + (cmax + 1) * t.a
        y1, y0 = float(by[0]) - t.e, float(by[1]) + t.e  # rows are sorted: first/last cell give the y range
        poly = G.cx[x0 - 0.5:x1 + 0.5, y0 - 0.5:y1 + 0.5].copy()
        xw = M.greg_xwalk()
        unmapped: set[str] = set()
        poly["label"] = np.arange(1, len(poly) + 1, dtype=np.uint32)
        plab = C.rasterize_labels(cells, poly.geometry.reset_index(drop=True), poly["label"].to_numpy()) if len(poly) else np.zeros(len(cells.pop), np.uint32)
        plab, _ = _fill(cells, plab, 50.0)
    finally:
        C.BLOCK_ROWS = orig_rows
    mixes = [M.polygon_mix(r, iso3, xw, unmapped) for r in poly.itertuples(index=False)]
    npoly = len(poly) + 1
    K = (len(u) + 1) * npoly * 2
    if K >= 2**32:
        raise ValueError("key space too large")
    key = ulab.astype(np.uint32)
    del ulab
    key *= np.uint32(npoly)
    key += plab
    del plab
    key *= np.uint32(2)
    key += (cells.pop >= M.URBAN_PER_CELL).astype(np.uint32)
    present = np.bincount(key, minlength=K) > 0
    uniq = np.flatnonzero(present).astype(np.int64)
    remap = np.zeros(K, dtype=np.uint32)
    remap[uniq] = np.arange(len(uniq), dtype=np.uint32)
    inv = remap[key]
    del key, remap, present
    P = np.bincount(inv, weights=cells.pop, minlength=len(uniq)).astype(np.float64)
    k_unit = uniq // 2 // npoly
    k_poly = (uniq // 2) % npoly
    k_urban = (uniq % 2).astype(bool)
    lab2uid = dict(zip(u["label"], u["unit_id"]))
    c = counts.copy(); c["unit_id"] = c["unit_id"].astype(str)
    meta_cols = c.groupby(["unit_id", "group_id"]).agg(basis=("basis", "first"), confidence=("confidence", "first"),
                                                      source_id=("source_id", "first"), year=("year", "first"))
    tgt = c.groupby(["unit_id", "group_id"])["count"].sum()
    rows = []
    fit_err = 0.0
    for ul in np.unique(k_unit):
        ks = np.flatnonzero(k_unit == ul)
        uid = lab2uid.get(int(ul))
        if uid is None or uid not in tgt.index.get_level_values(0):
            continue
        tt = tgt.loc[uid]
        groups = list(tt.index); gi = {g: i for i, g in enumerate(groups)}
        Pu = P[ks]
        colsum = tt.to_numpy() / tt.sum() * Pu.sum()
        ref = colsum / colsum.sum()
        W0 = np.zeros((len(ks), len(groups)))
        for r, kk in enumerate(ks):
            p = k_poly[kk]
            if p > 0:
                for g, s in mixes[p - 1].items():
                    if g in gi:
                        W0[r, gi[g]] += s
        W0[k_urban[ks]] = (1 - M.URBAN_MIX) * W0[k_urban[ks]] + M.URBAN_MIX * ref
        W = Pu[:, None] * (W0 + M.EPSILON * ref[None, :])
        X = M.ipf(W, Pu, colsum)
        fit_err += float(np.abs(X.sum(0) - colsum).sum())
        for r, kk in enumerate(ks):
            for j in np.flatnonzero(X[r] > 1e-6):
                rows.append((f"k{uniq[kk]}", groups[j], float(X[r, j]), uid))
    out = pd.DataFrame(rows, columns=["unit_id", "group_id", "count", "region"])
    m = meta_cols.reset_index().rename(columns={"unit_id": "region"})
    out = out.merge(m, on=["region", "group_id"], how="left").drop(columns="region")
    present_ids = sorted(set(out.unit_id))
    idx = {s: i + 1 for i, s in enumerate(present_ids)}
    kid = np.array([f"k{v}" for v in uniq])
    lut = np.array([idx.get(s, 0) for s in kid], dtype=np.uint32)
    labels = lut[inv]
    del inv
    label_units = pd.DataFrame({"label": np.arange(1, len(present_ids) + 1, dtype=np.uint32), "unit_id": present_ids,
                                "name": present_ids, "admin_level": -1,
                                "source_pop": pd.Series(P, index=kid).reindex(present_ids).to_numpy()})
    if "base_pop" in u.columns:      # internal_migration (D-066): the unit's base population, shared by grid people
        unitP = np.bincount(k_unit, weights=P, minlength=len(u) + 1)
        ratio = np.zeros(len(u) + 1)
        ratio[u["label"].to_numpy()] = u["base_pop"].fillna(0.0).to_numpy(dtype=float)
        ratio = np.divide(ratio, unitP, out=np.zeros_like(ratio), where=unitP > 0)
        k_of = {f"k{uniq[i]}": i for i in range(len(uniq))}
        ii = np.array([k_of[s] for s in present_ids])
        label_units["base_pop"] = P[ii] * ratio[k_unit[ii]]
        label_units["growth_group"] = [lab2uid.get(int(k_unit[i]), "") for i in ii]
        label_units["urban"] = k_urban[ii]
    meta = {"model": "regions+greg (lean copy of model_regions)", "regions": int(len(u)), "classes": int(len(present_ids)),
            "ipf_error_share": round(fit_err / max(P.sum(), 1), 5), "unmapped_greg": sorted(unmapped),
            "pop_without_region_counts": float(P[lut == 0].sum()),
            **{k: v for k, v in uinfo.items() if "pop" in k}}
    return AdapterResult(counts=out, labels=labels, label_units=label_units, meta=meta)
