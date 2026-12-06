"""Germany, the Netherlands, Australia and New Zealand: immigrants' origin regions by area (D-061).

Same method as D-059 and D-060: the destination's overrides keep the origins below as placeholders and
convert rows (taxonomy/overlays/convert_<iso>_diaspora.csv) give each area the mix of the origin regions
its people are tied to (scripts/diaspora_origin_models.py: region mixes x population x Meta's Social
Connectedness Index between the area and the region). Areas are geoBoundaries units (what the overlay
selects by name); the SCI's GADM 3.6 units are matched to them by location (each unit's representative
point), and units that overlap (municipal mergers, Auckland's local boards) are merged into one area
whose SCI is the mean of its GADM units.

- Netherlands, by municipality (geoBoundaries 2022): Morocco, India, Pakistan, Ghana, Nigeria, Ethiopia.
  Weights: CBS 85458NED, herkomstland by gemeente, 1 Jan 2025 (own or mother's/father's country of birth).
  Morocco is calibrated: Al Hoceima and Nador get one factor so that the Netherlands as a whole stays
  44.8 % Riffian, the NLD <- MAR override this replaces (Bovenkerk & Fokkema 2016, table 1: the share of
  Moroccan-Dutch men 15-25 descending from those provinces, taken there as a lower bound for the Rif).
- Germany, by Land (geoBoundaries ADM1; the SCI is the mean of the Land's Kreise): India, Morocco,
  Lebanon, Pakistan, Nigeria, Ghana, Ethiopia, Sri Lanka, Cameroon. No open table gives foreigners by
  nationality and Land, so every Land gets a row and the national summary weights Länder by all
  foreigners (Ausländerzentralregister, 31 Dec 2025, Destatis). The DEU crosswalk counts these origins
  inside "rest of the world" citizens (Eurostat migr_pop1ctz 2022 split): their part of that row now goes
  to the placeholders (each origin's Eurostat share; its national mix taken out of the row), so the
  second-generation overlay, which counts by leaf, adds to them instead of counting them twice.
- Australia, by LGA (geoBoundaries 2022). Indian ancestry: no SCI. The national mix (the AUS <- IND
  override: ABS 2021 languages used at home) is tilted in each LGA by how common each language is
  there per person of Indian ancestry (G13 and G08, clipped to x1/3..x3), then raked so Australia as a
  whole keeps the national mix. Lebanese and Sri Lankan ancestry (G08) and Pakistan-born (G09, as the
  weight of the Pakistani ancestry answers in "other"): SCI.
- New Zealand, by territorial authority (Auckland as one area). Indian ethnicity: SCI-weighted Indian
  state mixes restricted to the languages of the NZL <- IND override, Indo-Fijian kept at its national
  share, then raked to the national override. Weights: Asian ethnicity by SA2 (Census 2023), since
  Indian ethnicity below the national level needs a Stats NZ API key.

Inputs (not committed): see --help; the origin inputs are those of diaspora_origin_models.INPUTS.
"""
from __future__ import annotations

import argparse
import collections
import csv
import io
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import diaspora_origin_models as O  # noqa: E402
import make_can_diaspora_splits as C  # noqa: E402
import make_us_diaspora_origins as D  # noqa: E402

ROOT = D.ROOT
TAG = "D-061"
MIN_BORN = 300
CLIP = 3.0
ORIGINS = {"NLD": ["MAR", "IND", "PAK", "GHA", "NGA", "ETH"],
           "DEU": ["IND", "MAR", "LBN", "PAK", "NGA", "GHA", "ETH", "LKA", "CMR"],
           "AUS": ["IND", "LBN", "LKA", "PAK"],
           "NZL": ["IND"]}
FRIEND = {"NLD": "NL", "DEU": "DE", "AUS": "AU", "NZL": "NZ"}
LEVEL = {"NLD": 2, "DEU": 1, "AUS": 2, "NZL": 2}
NL_CODE = {"MAR": "H008673", "IND": "H008631", "PAK": "H008710", "GHA": "H008612", "NGA": "H008699", "ETH": "H008599"}
NL_MERGED = {"Voorne aan Zee": ["Brielle", "Hellevoetsluis", "Westvoorne"], "Weesp": ["Amsterdam"]}
RIF = {"alhoceima", "nador"}
RIF_SHARE = 0.448
EUROSTAT = {"IND": "IN", "MAR": "MA", "LBN": "LB", "PAK": "PK", "NGA": "NG", "GHA": "GH", "ETH": "ET", "LKA": "LK", "CMR": "CM"}
DE_REST = "DE|Sonstige_Welt|rest"
AUS_STATE = {"1": "New South Wales", "2": "Victoria", "3": "Queensland", "4": "South Australia", "5": "Western Australia",
             "6": "Tasmania", "7": "Northern Territory", "8": "Australian Capital Territory", "9": "Other Territories"}
AUS_LANG = {"sas.punjabi": "Punjabi", "sas.hindi": "Hindi", "sas.gujarati": "Guj", "dsa.malayali": "Malayalam",
            "dsa.tamil": "Tamil", "sas.bengali": "Bengali", "sas.urdu": "Urdu"}


# --- areas -------------------------------------------------------------------------------------------

def areas(gadm_zip: Path, gb_path: Path, gb1_path: Path | None = None):
    """geoBoundaries units merged where they overlap GADM units. Returns (unit -> area key,
    GADM GID_2 -> area key, geoBoundaries GeoDataFrame with columns name, key)."""
    import geopandas as gpd
    with zipfile.ZipFile(gadm_zip) as z:
        g = gpd.read_file(io.BytesIO(z.read(z.namelist()[0])))
    gb = gpd.read_file(gb_path).to_crs(g.crs).reset_index(drop=True)
    gb["name"] = gb.shapeName.astype(str).str.strip()
    if gb.name.duplicated().any():
        if gb1_path is None:
            raise SystemExit(f"{gb_path.name}: repeated names and no ADM1 to qualify them")
        a1 = gpd.read_file(gb1_path).to_crs(g.crs)
        j = gpd.sjoin(gb.set_geometry(gb.geometry.representative_point())[["geometry"]], a1[["shapeName", "geometry"]],
                      how="left", predicate="within")
        j = j[~j.index.duplicated()]
        dup = gb.name.duplicated(keep=False)
        gb.loc[dup, "name"] = j.loc[dup[dup].index, "shapeName"].astype(str) + "/" + gb.loc[dup, "name"]
    gb["adm1"] = None
    parent = {}

    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        parent[find(a)] = find(b)
    p1 = gpd.sjoin(g.set_geometry(g.geometry.representative_point())[["GID_2", "geometry"]], gb[["geometry"]],
                   how="inner", predicate="within")
    for gid, i in zip(p1.GID_2, p1.index_right):
        union(("g", gid), ("b", int(i)))
    p2 = gpd.sjoin(gb.set_geometry(gb.geometry.representative_point())[["geometry"]], g[["GID_2", "geometry"]],
                   how="inner", predicate="within")
    for i, gid in zip(p2.index, p2.GID_2):
        union(("b", int(i)), ("g", gid))
    for i in gb.index:
        find(("b", int(i)))
    groups = collections.defaultdict(list)
    for x in list(parent):
        groups[find(x)].append(x)
    key_of = {}
    for members in groups.values():
        names = sorted(gb.loc[i, "name"] for t, i in members if t == "b")
        if not names:
            continue
        k = "|".join(names)
        for m in members:
            key_of[m] = k
    gb["key"] = [key_of[("b", int(i))] for i in gb.index]
    return {gid: k for (t, gid), k in key_of.items() if t == "g"}, gb


# --- weights -----------------------------------------------------------------------------------------

def nld_weights(cbs: Path, regios: Path, gb) -> pd.DataFrame:
    title = {x["Key"].strip(): x["Title"] for x in json.loads(regios.read_text())["value"]}
    by_norm = {O.norm(n): n for n in gb.name}
    inv = {v: k for k, v in NL_CODE.items()}
    out = collections.Counter()
    for x in json.loads(cbs.read_text())["value"]:
        t = title[x["RegioS"].strip()]
        if t.startswith("Gemeenten;"):
            continue
        plain = re.sub(r"\s*\(.*\)$", "", t)
        names = NL_MERGED.get(plain) or [by_norm.get(O.norm(t)) or by_norm.get(O.norm(plain))]
        if names[0] is None:
            raise SystemExit(f"gemeente without a geoBoundaries unit: {t}")
        for n in names:
            out[(n, inv[x["Herkomstland"].strip()])] += float(x["Bevolking_1"] or 0) / len(names)
    return pd.Series(out).unstack().fillna(0.0)


def deu_weights(html: Path) -> pd.Series:
    import html as H
    t = html.read_text(encoding="utf-8")
    i = t.find("<table")
    s = H.unescape(re.sub(r"\|+", "|", re.sub(r"<[^>]+>", "|", t[i:t.find("</table>", i)])))
    rows = re.findall(r"\|([^|\d]+?)\|([\d\s]+)\|([\d\s]+)(?=\|)", s.replace("\xa0", " "))
    w = pd.Series({n.strip(): float(re.sub(r"\s", "", a)) for n, a, _ in rows if n.strip() != "Deutschland"})
    if len(w) != 16:
        raise SystemExit(f"Destatis table: {len(w)} Länder parsed")
    return w


def aus_tables(zip_path: Path) -> dict[str, pd.DataFrame]:
    out = {}
    with zipfile.ZipFile(zip_path) as z:
        for n in z.namelist():
            m = re.search(r"2021Census_(G08|G09[A-H]|G13[A-E])_AUST_LGA\.csv$", n)
            if m:
                out[m.group(1)] = pd.read_csv(io.BytesIO(z.read(n)), dtype={"LGA_CODE_2021": str}).set_index("LGA_CODE_2021")
        names = next(n for n in z.namelist() if n.endswith("geog_desc_1st_2nd_3rd_release.xlsx"))
        x = pd.read_excel(io.BytesIO(z.read(names)), "2021_ASGS_Non_ABS_Structures")
    x = x[x.ASGS_Structure == "LGA"]
    out["names"] = pd.Series(x.Census_Name_2021.values, index=x.Census_Code_2021.astype(str))
    return out


def aus_lga_unit(code: str, name: str, gb) -> str | None:
    state = AUS_STATE[code[3]]
    cand = [name, re.sub(r"\s*\(.*\)$", "", name), re.sub(r"\s+(Regional|Shire|City|Council)$", "", name)]
    cand.append(re.sub(r"^The\s+", "", cand[-1]))
    for c in cand:
        for n in (c, f"{state}/{c}"):
            hit = gb[gb.name == n]
            if len(hit) == 1:
                return hit.name.iloc[0]
    return None


def nzl_weights(sa2: Path, gb) -> pd.Series:
    import geopandas as gpd
    f = json.loads(sa2.read_text())
    p = gpd.GeoDataFrame({"n": [max(0, x["attributes"]["VAR_1_161"] or 0) for x in f]},
                         geometry=gpd.points_from_xy([x["centroid"]["x"] for x in f], [x["centroid"]["y"] for x in f]),
                         crs=4326).to_crs(gb.crs)
    j = gpd.sjoin(p, gb[["name", "geometry"]], how="left", predicate="within")
    return j.groupby("name").n.sum()


# --- mixes -------------------------------------------------------------------------------------------

def rake(M: pd.DataFrame, w: pd.Series, target: pd.Series, n: int = 50) -> pd.DataFrame:
    """Rows sum to 1 and the w-weighted national mix equals target (columns outside target dropped)."""
    M = M.reindex(columns=target.index).fillna(0.0)
    empty = M.sum(axis=1) <= 0
    M.loc[empty] = np.tile(target.to_numpy(), (int(empty.sum()), 1))
    t = target / target.sum()
    for _ in range(n):
        M = M.div(M.sum(axis=1), axis=0)
        nat = M.mul(w.reindex(M.index).fillna(0), axis=0).sum()
        M = M * (t / (nat / nat.sum())).replace([np.inf, -np.inf], 0).fillna(0)
    return M.div(M.sum(axis=1), axis=0)


def morocco_nl(inp, u2f):
    mix, pop, gid = O.morocco(inp.hcp, inp.gadm1 / "gadm41_MAR_2.json.zip")
    return D.sci_regions(inp.sci, "MA", u2f, gid.get, "NL"), mix, pop


def national(dest: str, iso: str) -> tuple[pd.Series, str]:
    """The cited national mix of the dest <- iso override, kept in sources/<dest>/diaspora_<iso>_national.json once the
    override itself becomes a placeholder."""
    keep = ROOT / "sources" / dest / f"diaspora_{iso.lower()}_national.json"
    if keep.exists():
        d = json.loads(keep.read_text(encoding="utf-8"))
        return pd.Series(d["mix"]), d["source"]
    with D.DIASPORA.open(encoding="utf-8") as f:
        r = [x for x in csv.DictReader(f) if x["destination_iso3"] == dest and x["origin_iso3"] == iso]
    if not r or r[0]["group_id"] == O.PLACEHOLDER[iso][1]:
        raise SystemExit(f"{dest} <- {iso}: no cited national mix")
    d = {"source": r[0]["source_citation"], "note": f"{TAG}: the {dest} <- {iso} override before it became a placeholder; "
         "the convert rows are raked to this mix", "mix": {x["group_id"]: float(x["share"]) for x in r}}
    keep.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return pd.Series(d["mix"]), d["source"]


def old_mix(iso: str) -> dict:
    """The origin's national mix as the main-branch SWE crosswalk has it (pipeline.origin needs the builds)."""
    raw = subprocess.run(["git", "-C", str(ROOT), "show", "main:sources/SWE/crosswalk.csv"], capture_output=True,
                         text=True, check=True).stdout
    code = "SE|" + EUROSTAT[iso]
    return {r["group_id"]: float(r["share"]) for r in csv.DictReader(io.StringIO(raw)) if r["source_code"] == code}


def deu_rest(eurostat: Path, isos: list[str]):
    """Move the listed origins' part of DE|Sonstige_Welt|rest to their placeholders."""
    sys.path.insert(0, str(ROOT / "sources" / "DEU"))
    import adapter as A
    d = json.loads(eurostat.read_text())
    idx = d["dimension"]["citizen"]["category"]["index"]
    n = {k: float(d["value"].get(str(i), 0) or 0) for k, i in idx.items()}
    europe = set(A.EU) | set(A.EUROPE_NON_EU) | {"DE", "YT", "GG", "JE", "FO", "GI", "IM"}
    keys = [k for k in n if (len(k) == 2 or k == "RS_ME") and k not in europe]
    w = {k: n[k] for k in keys if k not in A.NAMED_ISO2 and n[k] > 0}
    tot = sum(w.values())
    xw = ROOT / "sources" / "DEU" / "crosswalk.csv"
    raw = xw.read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    rd = csv.DictReader(io.StringIO(raw, newline=""))
    rows = list(rd)
    rest = [r for r in rows if r["source_code"] == DE_REST]
    m = collections.Counter({r["group_id"]: float(r["share"]) for r in rest})
    moved = {}
    for iso in isos:
        f = w[EUROSTAT[iso]] / tot
        for g, s in old_mix(iso).items():
            m[g] = max(0.0, m[g] - f * s)
        m[O.PLACEHOLDER[iso][1]] += f
        moved[iso] = f
    m = {g: v for g, v in m.items() if v >= 1e-6}
    t = sum(m.values())
    items = sorted(((g, v / t) for g, v in m.items()), key=lambda x: -x[1])
    shares = [round(v, 8) for _, v in items]
    shares[0] = round(shares[0] + 1 - sum(shares), 8)
    first = rest[0]
    note = first["note"].split(" | ")[0] + " | " + f"{TAG}: " + ", ".join(f"{i} {v:.3f}" for i, v in moved.items()) + " to placeholders"
    new = [{**first, "group_id": g, "share": repr(s), "note": note} for (g, _), s in zip(items, shares)]
    i = rows.index(first)
    rows = [r for r in rows if r["source_code"] != DE_REST]
    rows[i:i] = new
    buf = io.StringIO(newline="")
    wr = csv.DictWriter(buf, fieldnames=rd.fieldnames, lineterminator=nl)
    wr.writeheader()
    wr.writerows(rows)
    return buf.getvalue().encode("utf-8"), moved


# --- main --------------------------------------------------------------------------------------------

def main():
    sys.path.insert(0, str(ROOT))
    ap = argparse.ArgumentParser()
    for x in ("gadm-nld", "gb-nld", "cbs", "cbs-regios", "gadm-deu", "gb-deu", "destatis", "eurostat", "gadm-aus", "gb-aus",
              "gb-aus1", "abs", "gadm-nzl", "gb-nzl", "nz-sa2", "sci", "gadm1", "afb", "lka", "c16", "t11", "gadm-pak",
              "gha", "hcp"):
        ap.add_argument(f"--{x}", type=Path, required=True)
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    leaf = D.leaves()
    for dest in a.only or ORIGINS:
        isos = ORIGINS[dest]
        lo = dest.lower()
        u2f, gb = areas(getattr(a, f"gadm_{lo}"), getattr(a, f"gb_{lo}"), a.gb_aus1 if dest == "AUS" else None)
        keys = gb.groupby("key").name.first().index
        unit_of = dict(zip(gb.name, gb.key))
        if dest == "NLD":
            W = nld_weights(a.cbs, a.cbs_regios, gb).groupby(unit_of).sum()
            wsrc = "CBS 85458NED herkomstland per gemeente, 1 Jan 2025"
        elif dest == "DEU":
            w = deu_weights(a.destatis).rename(index=unit_of)
            W = pd.DataFrame({iso: w for iso in isos})
            wsrc = "national summary only: all foreigners by Land (Ausländerzentralregister, 31 Dec 2025)"
        elif dest == "AUS":
            T = aus_tables(a.abs)
            g09 = pd.concat([T[k] for k in T if k.startswith("G09")], axis=1)
            g13 = pd.concat([T[k] for k in T if k.startswith("G13")], axis=1)
            unit = {c: aus_lga_unit(c, n, gb) for c, n in T["names"].items() if c in T["G08"].index}
            bad = [T["names"][c] for c, u in unit.items() if u is None and not re.match(r"(No usual|Migratory|Unincorp)", T["names"][c])]
            if bad:
                raise SystemExit(f"LGAs without a geoBoundaries unit: {bad}")
            ok = [c for c, u in unit.items() if u]
            area = pd.Series({c: unit_of[unit[c]] for c in ok})
            W = pd.DataFrame({"IND": T["G08"].loc[ok, "Indian_Tot_resp"], "LBN": T["G08"].loc[ok, "Lebanese_Tot_resp"],
                              "LKA": T["G08"].loc[ok, "Sri_Lankan_Tot_resp"], "PAK": g09.loc[ok, "P_Pakistan_Tot"]}).groupby(area).sum()
            L = pd.DataFrame({g: g13.loc[ok, f"POL_{'IAL_' if c in ('Punjabi', 'Hindi', 'Guj', 'Bengali', 'Urdu') else ''}{c}_Tot"]
                              for g, c in AUS_LANG.items()}).groupby(area).sum()
            wsrc = "ABS Census 2021 GCP by LGA: G08 ancestry (Indian, Lebanese, Sri Lankan), G09 born in Pakistan"
        else:
            W = pd.DataFrame({"IND": nzl_weights(a.nz_sa2, gb).groupby(unit_of).sum()})
            wsrc = "Stats NZ Census 2023, Asian ethnicity by SA2"
        W = W.reindex(keys).fillna(0.0)
        sciopt = f"Ties: Meta Social Connectedness Index (GADM units matched to geoBoundaries ADM{LEVEL[dest]} by location)"
        out, nat = [], {}
        for iso in isos:
            ph = O.PLACEHOLDER[iso][1]
            w = W[iso]
            conf = "low"
            if dest == "NLD" and iso == "MAR":
                s, mix, pop = morocco_nl(a, u2f.get)
                def rif(f):
                    m = D.county_mixes(s, mix, pop, {r: f for r in RIF})
                    t = m.mul(w.reindex(m.index).fillna(0), axis=0).sum()
                    return float(t.get("mena.riffian", 0) / t.sum())
                lo_, hi_ = 1.0, 500.0
                for _ in range(40):
                    mid = (lo_ * hi_) ** 0.5
                    lo_, hi_ = (mid, hi_) if rif(mid) < RIF_SHARE else (lo_, mid)
                M = D.county_mixes(s, mix, pop, {r: lo_ for r in RIF})
                print(f"NLD MAR: Riffian {rif(1.0):.3f} from ties alone, Al Hoceima and Nador x {lo_:.2f} for {RIF_SHARE}")
                cite = ("HCP RGPH 2014 Indicateurs communaux, local languages used by province (Tarifit, Tachelhit, Tamazight, "
                        f"Hassania; the rest Moroccan Arab); Al Hoceima and Nador x {lo_:.2f} so that the Netherlands as a whole "
                        f"stays {RIF_SHARE:.1%} Riffian, the NLD <- MAR override this replaces (Bovenkerk & Fokkema 2016, European "
                        "Journal of Criminology 13(3), table 1: 44.8 % of Moroccan-Dutch men 15-25 descend from those two "
                        "provinces; https://repub.eur.nl/pub/79763; a lower bound for the Rif)")
                year = "2014"
            elif dest == "AUS" and iso == "IND":
                nat_mix, ncite = national("AUS", "IND")
                base = pd.DataFrame([nat_mix] * len(keys), index=keys)
                r = L.reindex(keys).div(w.replace(0, np.nan), axis=0)
                r = r / (L.sum() / w.sum())
                base[r.columns] = base[r.columns] * r.clip(1 / CLIP, CLIP).fillna(1.0)
                M = rake(base, w, nat_mix)
                cite = (f"National mix: {ncite.split(':')[0]} (sources/AUS/diaspora_ind_national.json), "
                        f"tilted per LGA by G13 speakers per person of Indian ancestry (G08), clipped to x1/{CLIP:g}..x{CLIP:g}, "
                        "and raked to the national mix")
                year = "2021"
                conf = "medium"
            elif dest == "NZL" and iso == "IND":
                nat_mix, ncite = national("NZL", "IND")
                S, cite0, year = O.model(iso, a, leaf, FRIEND[dest], u2f.get)
                fj = nat_mix.get("sas.indo_fijian", 0.0)
                S = S.reindex(columns=[g for g in nat_mix.index if g != "sas.indo_fijian"]).fillna(0.0)
                S = S.div(S.sum(axis=1), axis=0) * (1 - fj)
                S["sas.indo_fijian"] = fj
                M = rake(S.reindex(keys), w, nat_mix)
                cite = (f"{cite0}, restricted to the languages of the NZL <- IND override (Stats NZ Census 2023 languages "
                        f"spoken: {ncite.split(':')[0]}; sources/NZL/diaspora_ind_national.json), Indo-Fijian at its national share, raked to that "
                        f"national mix. {sciopt}")
            else:
                M, cite, year = O.model(iso, a, leaf, FRIEND[dest], u2f.get)
                cite = f"{cite}. {sciopt}"
            M = M.reindex(keys).dropna(how="all")
            w = w.reindex(M.index).fillna(0)
            src = f"{cite}. Weights: {wsrc}"
            used = []
            cut = 0 if dest == "DEU" else MIN_BORN
            for p in w[w >= cut].sort_values(ascending=False).index:
                if C.fmt(M.loc[p]):
                    out.append(dict(iso3=dest, place_type=f"admin{LEVEL[dest]}", place_name=p, lon="", lat="", radius_km="",
                                    from_group=ph, to_mix=C.fmt(M.loc[p]), share_of_from="1", source=src, url=D.SCI_URL,
                                    year=year, confidence=conf, note=f"{TAG}: {p.split('|')[0]}" + (" and others" if "|" in p else "")
                                    + ("" if dest == "DEU" else f"; {w[p]:,.0f} {iso}")))
                    used.append(p)
            nm = M.mul(w, axis=0).sum()
            rest = M.drop(index=used).mul(w.drop(index=used), axis=0).sum()
            out.append(dict(iso3=dest, place_type="*", place_name="*", lon="", lat="", radius_km="", from_group=ph,
                            to_mix=C.fmt(rest if rest.sum() > 0 else nm), share_of_from="1", source=src, url=D.SCI_URL,
                            year=year, confidence=conf, note=f"{TAG}: areas without a row (weighted mix)"))
            nat[iso] = nm / nm.sum()
        bad = {g.split(":")[0] for r in out for g in r["to_mix"].split("|")} - leaf
        if bad:
            raise SystemExit(f"not leaves: {bad}; e.g. " + str(next(r for r in out if any(g.split(":")[0] in bad for g in r["to_mix"].split("|")))))
        for iso, m in nat.items():
            print(dest, iso, f"{W[iso].sum():,.0f}:", ", ".join(f"{g.split('.')[-1]} {v:.3f}" for g, v in m.sort_values(ascending=False).head(7).items()))
        print(dest, "rows:", dict(collections.Counter(r["from_group"] for r in out)))
        if not a.write:
            continue
        f = ROOT / "taxonomy" / "overlays" / f"convert_{lo}_diaspora.csv"
        with f.open("w", newline="", encoding="utf-8") as fh:
            wr = csv.DictWriter(fh, fieldnames=D.FIELDS)
            wr.writeheader()
            wr.writerows(out)
        if dest == "DEU":
            data, moved = deu_rest(a.eurostat, isos)
            (ROOT / "sources" / "DEU" / "crosswalk.csv").write_bytes(data)
            print("DEU rest row:", {k: round(v, 4) for k, v in moved.items()})
        code_of = {"NLD": lambda c, inv={v: k for k, v in NL_CODE.items()}: inv.get(c[3:]) if c.startswith("NL|") else None,
                   "DEU": lambda c: None, "AUS": lambda c: None, "NZL": lambda c: None}[dest]
        O.set_placeholders(dest, TAG, isos, ROOT / "sources" / dest / "crosswalk.csv", code_of,
                           {"NLD": "municipality", "DEU": "Land", "AUS": "LGA", "NZL": "territorial authority"}[dest], f.name)
        print(f"wrote {f.relative_to(ROOT)} ({len(out)} rows) and {dest} overrides for {', '.join(isos)}")


if __name__ == "__main__":
    main()
