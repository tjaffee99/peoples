"""Portugal and Switzerland: immigrants' origin regions by municipality / canton (D-063).

Same method as D-059 to D-062: the PRT and CHE overrides keep the origins below as placeholders, and
convert rows (taxonomy/overlays/convert_prt_diaspora.csv, convert_che_diaspora.csv) give each area the mix
of the origin regions its people are tied to (scripts/diaspora_origin_models.py: region mixes x population
x Meta's Social Connectedness Index between the area and the region). Areas are geoBoundaries units
(Portugal ADM2, 308 municipalities; Switzerland ADM1, 26 cantons) matched to the SCI's GADM units by
location (make_deu_nld_aus_nzl_diaspora_splits.areas).

- Portugal: India, Pakistan, Morocco, Senegal, Guinea, Nigeria (the other origins with region data have
  fewer than 200 nationals in the 2021 census). Weights: INE Censos 2021 indicator 0014632, nationals by
  municipality, for India and Pakistan; Morocco, Senegal, Guinea and Nigeria are not named there, so their
  Eurostat cens_21ctz_r3 national count is spread over municipalities by the 'other African countries'
  column of the same INE table. The PRT crosswalk blocks PT|C|<ISO3> become one placeholder row each.
- Switzerland: Sri Lanka, India, Morocco, Ethiopia, Cameroon, Pakistan, Nigeria, Lebanon, Côte d'Ivoire,
  Senegal, Ghana, Guinea. Weights: BFS px-x-0103010000_101, permanent residents 2024 by canton and
  nationality. The CHE crosswalk pools nationalities into canton x group rows (CH|<canton>|NON_EUR), so each
  origin's part of those rows (its nationals' share of the group x its old mix, as
  sources/CHE/adapter.py write_crosswalk builds them) is replaced by its placeholder at the same share.
  Sri Lankans are raked to the cited CHE <- LKA mix (92.5 % Sri Lankan Tamil; kept in
  sources/CHE/diaspora_lka_national.json).
- Morocco uses D-061's Dutch factor (Al Hoceima and Nador x 3.24) in both.

Inputs (not committed): see --help; the origin inputs are those of diaspora_origin_models.INPUTS.
"""
from __future__ import annotations

import argparse
import collections
import csv
import difflib
import io
import json
import re
import subprocess
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import diaspora_origin_models as O  # noqa: E402
import make_can_diaspora_splits as C  # noqa: E402
import make_deu_nld_aus_nzl_diaspora_splits as Q  # noqa: E402
import make_us_diaspora_origins as D  # noqa: E402

ROOT = D.ROOT
TAG = "D-063"
MIN_BORN = 300
MAR_FACTOR = {"alhoceima": 3.24, "nador": 3.24}     # D-061
ORIGINS = {"PRT": ["IND", "PAK", "MAR", "SEN", "GIN", "NGA"],
           "CHE": ["LKA", "IND", "MAR", "ETH", "CMR", "PAK", "NGA", "LBN", "CIV", "SEN", "GHA", "GIN"]}
FRIEND = {"PRT": "PT", "CHE": "CH"}
LEVEL = {"PRT": 2, "CHE": 1}
PT_NAMED = {"IND": "IN", "PAK": "PK"}
PT_PROXY = {"MAR": "MA", "SEN": "SN", "GIN": "GN", "NGA": "NG"}
RAKE = {("CHE", "LKA")}
REST_MIN = 0.0005      # sources/CHE/adapter.py


# --- areas ---------------------------------------------------------------------------------------------

def prt_units(gb_path: Path, gb1_path: Path, out: Path) -> Path:
    """geoBoundaries PRT ADM2 with exclaves dissolved and the names that repeat across ADM1 units (Lagoa,
    Calheta) qualified as '<ADM1 shapeName>/<name>', which is how the overlay selects them."""
    import geopandas as gpd
    g = gpd.read_file(gb_path)
    a1 = gpd.read_file(gb1_path).to_crs(g.crs)
    rp = g.set_geometry(g.geometry.representative_point())[["geometry"]]
    j = gpd.sjoin_nearest(rp.to_crs(3857), a1[["shapeName", "geometry"]].to_crs(3857), how="left")
    g["a1"] = j[~j.index.duplicated()].shapeName.reindex(g.index).to_numpy()
    g["shapeName"] = g.shapeName.astype(str).str.strip()
    multi = g.groupby("shapeName").a1.nunique()
    q = g.shapeName.isin(multi[multi > 1].index)
    g.loc[q, "shapeName"] = g.loc[q, "a1"] + "/" + g.loc[q, "shapeName"]
    g = g.dissolve(by="shapeName", as_index=False)[["shapeName", "geometry"]]
    g.to_file(out, driver="GeoJSON")
    return out


def prt_name_map(gb_names, ine_rows) -> dict:
    """INE municipality code -> geoBoundaries name."""
    cand = collections.defaultdict(list)
    for n in gb_names:
        cand[O.norm(n.split("/")[-1])].append(n)
    out = {}
    for code, name in ine_rows:
        k = O.norm(re.sub(r"\s*\(.*\)", "", name).replace("Vila da Praia", "Praia"))
        if k not in cand:          # geoBoundaries misspellings (Setubul, Barriero, Alcanenena, ...)
            k = next(iter(difflib.get_close_matches(k, list(cand), 1, 0.85)), k)
        c = cand.get(k, [])
        if len(c) > 1:
            # the ADM1 names are mojibake ('AÃ§ores'); 'regiao' marks the two autonomous regions
            isl = lambda n: "regiao" in O.norm(n.split("/")[0])
            mad = lambda n: "madeira" in O.norm(n.split("/")[0])
            c = [n for n in c if (isl(n) and not mad(n)) if code[0] == "4"] if code[0] == "4" else \
                [n for n in c if mad(n)] if code[0] == "3" else [n for n in c if not isl(n)]
        if len(c) != 1:
            raise SystemExit(f"INE municipality {code} {name}: {c}")
        out[code] = c[0]
    return out


# --- weights -------------------------------------------------------------------------------------------

def _ine(path: Path) -> dict:
    d = json.loads(path.read_text(encoding="utf-8"))[0]["Dados"]["2021"]
    return {(r["geocod"], r["geodsg"]): float(r.get("valor") or 0) for r in d if len(r["geocod"]) == 4}


def prt_weights(ine_dir: Path, eurostat: Path, gb_names) -> pd.DataFrame:
    cols = {iso: _ine(ine_dir / f"n_{c}.json") for iso, c in PT_NAMED.items()}
    afr = _ine(ine_dir / "n_2OP.json")
    e = json.loads(eurostat.read_text(encoding="utf-8"))
    idx = e["dimension"]["citizen"]["category"]["index"]
    tot = sum(afr.values())
    for iso, c in PT_PROXY.items():
        n = float(e["value"][str(idx[c])])
        cols[iso] = {k: n * v / tot for k, v in afr.items()}
    name = prt_name_map(gb_names, list(afr))
    return pd.DataFrame({iso: {name[k[0]]: v for k, v in col.items()} for iso, col in cols.items()}).fillna(0.0)


def che_table(px: Path) -> pd.DataFrame:
    """sources/CHE/adapter.py canton_nationality() on the BFS px101 json-stat (canton, iso3, group, people)."""
    sys.path.insert(0, str(ROOT / "sources" / "CHE"))
    import adapter as A
    d = json.loads(px.read_text(encoding="utf-8"))
    d = d.get("dataset", d)
    d.setdefault("id", d["dimension"].get("id"))
    d.setdefault("size", d["dimension"].get("size"))
    tmp = px.with_name(px.stem + "_flat.json")
    tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    A.PX101 = tmp
    A.canton_nationality.cache_clear()
    return A.canton_nationality()


def che_weights(t: pd.DataFrame, meta: Path, gb_names) -> pd.DataFrame:
    lab = json.loads(meta.read_text(encoding="utf-8"))["variables"][1]
    by = {O.norm(n): n for n in gb_names}
    name = {}
    for k, txt in zip(lab["values"], lab["valueTexts"]):
        hit = next((by[O.norm(s)] for s in [txt] + txt.split(" / ") if O.norm(s) in by), None)
        if hit:
            name[k] = hit
    if len(name) != 26:
        raise SystemExit(f"px101: {len(name)} cantons matched")
    t = t[t.canton.isin(name)]
    return t.assign(c=t.canton.map(name)).pivot_table(index="c", columns="iso3", values="people", aggfunc="sum").fillna(0.0)


# --- crosswalks ----------------------------------------------------------------------------------------

def main_mix(iso: str) -> dict:
    """The origin's national mix as the main-branch PRT crosswalk has it (pipeline.origin needs the builds)."""
    raw = subprocess.run(["git", "-C", str(ROOT), "show", "main:sources/PRT/crosswalk.csv"], capture_output=True,
                         text=True, check=True).stdout
    return {r["group_id"]: float(r["share"]) for r in csv.DictReader(io.StringIO(raw)) if r["source_code"] == f"PT|C|{iso}"}


def che_crosswalk(t: pd.DataFrame, isos: list[str], old: dict[str, dict]):
    """Replace each origin's part of the CH|<canton>|<group> rows by its placeholder."""
    xw = ROOT / "sources" / "CHE" / "crosswalk.csv"
    raw = xw.read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    rd = csv.DictReader(io.StringIO(raw, newline=""))
    rows = list(rd)
    share = {}
    for (k, grp), g in t.groupby(["canton", "group"]):
        w = g.groupby("iso3").people.sum()
        for iso in isos:
            if w.get(iso, 0) > 0:
                share[(f"CH|{k}|{grp}", iso)] = w[iso] / w.sum()
    sig_of = {}
    for iso in isos:
        own = {g: v for g, v in old[iso].items() if not any(g in old[o] for o in isos if o != iso)}
        sig_of[iso] = max(own, key=own.get) if own else None
    out, done = [], set()
    for r in rows:
        code = r["source_code"]
        hit = {iso: s for (c, iso), s in share.items() if c == code}
        if not hit:
            out.append(r)
            continue
        if code in done:
            continue
        done.add(code)
        block = [x for x in rows if x["source_code"] == code]
        mix = collections.defaultdict(float)
        for x in block:
            mix[x["group_id"]] += float(x["share"])
        # The block's own share for each origin: its signature group (the one only it contributes, among these
        # origins, with the largest share in its mix) over that group's share of the origin mix. The px101
        # counts fetched now give shares about 10 % lower than the committed rows (a different group total),
        # so they only stand in where the signature group was pruned.
        k = []
        for iso, s in hit.items():
            sig = sig_of[iso]
            if sig and mix.get(sig, 0) > 0:
                k.append(mix[sig] / old[iso][sig] / s)
        k = float(pd.Series(k).median()) if k else 1.0
        # capped at 1.15 x the block's median ratio: a signature group can also come from a nationality
        # outside this list (Pashtun from Afghans)
        hit = {iso: min(mix[sig_of[iso]] / old[iso][sig_of[iso]], s * k * 1.15)
               if sig_of[iso] and mix.get(sig_of[iso], 0) > 0 else s * k for iso, s in hit.items()}
        for iso, s in hit.items():
            for leaf, v in old[iso].items():
                if leaf in mix:
                    mix[leaf] -= s * v
        mix = {g: v for g, v in mix.items() if v >= REST_MIN}
        for iso, s in hit.items():
            mix[O.PLACEHOLDER[iso][1]] = mix.get(O.PLACEHOLDER[iso][1], 0) + s
        tot = sum(mix.values())
        items = sorted(((g, v / tot) for g, v in mix.items()), key=lambda x: -x[1])
        sh = [round(v, 8) for _, v in items]
        sh[0] = round(sh[0] + 1 - sum(sh), 8)
        note = block[0]["note"] + f"; {TAG}: " + ", ".join(sorted(hit)) + " as placeholders (convert_che_diaspora.csv)"
        out += [{**block[0], "group_id": g, "share": repr(float(s)), "note": note} for (g, _), s in zip(items, sh)]
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=rd.fieldnames, lineterminator=nl)
    w.writeheader()
    w.writerows(out)
    xw.write_bytes(buf.getvalue().encode("utf-8"))


def main():
    sys.path.insert(0, str(ROOT))
    ap = argparse.ArgumentParser()
    for x in ("gadm-prt", "gb-prt", "gb-prt1", "ine-prt", "eurostat-prt", "gadm-che", "gb-che", "px101", "px101-meta",
              "sci", "gadm1", "afb", "lka", "c16", "t11", "gadm-pak", "gha", "hcp", "work"):
        ap.add_argument(f"--{x}", type=Path, required=True)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    leaf = D.leaves()
    for dest, isos in ORIGINS.items():
        if dest == "PRT":
            gbp = prt_units(a.gb_prt, a.gb_prt1, a.work / "gb_prt_units.geojson")
            u2f, gb = Q.areas(a.gadm_prt, gbp)
            W = prt_weights(a.ine_prt, a.eurostat_prt, list(gb.name))
            wsrc = {**{i: f"INE Censos 2021 (0014632) {i} nationals by municipality" for i in PT_NAMED},
                    **{i: f"Eurostat cens_21ctz_r3 {i} nationals in Portugal, spread by INE 0014632 'other African "
                          "countries' nationals by municipality" for i in PT_PROXY}}
        else:
            u2f, gb = Q.areas(a.gadm_che, a.gb_che)
            t = che_table(a.px101)
            W = che_weights(t, a.px101_meta, list(gb.name))
            wsrc = {i: f"BFS px-x-0103010000_101 2024 {i} nationals by canton" for i in isos}
        keys = gb.groupby("key").name.first().index
        W = W.groupby(W.index.map(dict(zip(gb.name, gb.key)))).sum().reindex(keys).fillna(0.0)
        sciopt = f"Ties: Meta Social Connectedness Index (GADM units matched to geoBoundaries ADM{LEVEL[dest]} by location)"
        out, nat = [], {}
        for iso in isos:
            ph = O.PLACEHOLDER[iso][1]
            fac = MAR_FACTOR if iso == "MAR" else None
            M, cite, year = O.model(iso, a, leaf, FRIEND[dest], u2f.get, fac)
            if fac:
                cite += "; Al Hoceima and Nador x 3.24, the factor that keeps the Netherlands at 44.8 % Riffian (D-061)"
            M = M.reindex(keys).dropna(how="all")
            w = W[iso].reindex(M.index).fillna(0)
            if (dest, iso) in RAKE:
                target, tsrc = Q.national(dest, iso)
                M = Q.rake(M.fillna(0), w, target)
                cite += f"; raked to the cited national mix ({tsrc})"
            src = f"{cite}. {sciopt}. Weights: {wsrc[iso]}"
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
                            year=year, confidence="low", note=f"{TAG}: areas with fewer than {MIN_BORN} {iso} (weighted mix)"))
            nat[iso] = nm / nm.sum()
        bad = {g.split(":")[0] for r in out for g in r["to_mix"].split("|")} - leaf
        if bad:
            raise SystemExit(f"not leaves: {bad}")
        for iso, m in nat.items():
            print(dest, iso, f"{W[iso].sum():,.0f}:", ", ".join(f"{g.split('.')[-1]} {v:.3f}" for g, v in m.sort_values(ascending=False).head(6).items()))
        print(dest, "rows:", dict(collections.Counter(r["from_group"] for r in out)))
        if not a.write:
            continue
        f = ROOT / "taxonomy" / "overlays" / f"convert_{dest.lower()}_diaspora.csv"
        with f.open("w", newline="", encoding="utf-8") as fh:
            wr = csv.DictWriter(fh, fieldnames=D.FIELDS)
            wr.writeheader()
            wr.writerows(out)
        if dest == "PRT":
            O.set_placeholders(dest, TAG, isos, ROOT / "sources" / "PRT" / "crosswalk.csv",
                               lambda c: c[5:] if c.startswith("PT|C|") else None, "municipality", f.name)
        else:
            old = {iso: (Q.national(dest, iso)[0].to_dict() if (dest, iso) in RAKE else main_mix(iso)) for iso in isos}
            O.set_placeholders(dest, TAG, isos, ROOT / "sources" / "CHE" / "crosswalk.csv", lambda c: None, "canton", f.name)
            che_crosswalk(t, isos, old)
        print(f"wrote {f.relative_to(ROOT)} ({len(out)} rows), {dest} overrides and crosswalk rows for {', '.join(isos)}")


if __name__ == "__main__":
    main()
