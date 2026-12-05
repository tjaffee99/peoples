"""Indian and Filipino Americans by county language (D-052).

"Asian Indian" and "Filipino" answers in the US took one national language mix everywhere, so
Edison looked like Fremont and Honolulu like Daly City. Here the US resolves those answers to
"Indian, unspecified" and "Filipino, unspecified" (taxonomy/diaspora_overrides.csv), and convert
rows split them county by county by the languages spoken at home there (ACS 2009-2013 detailed
language tables). A rest-of-country row carries the old national mix, adjusted so the national
totals stay where they were.

Sources
  Indian Americans: ACS 2019-2023 5-year table B16001 (language spoken at home), published for
    PUMAs only; PUMAs are rolled up to counties with the 2020 tract-to-PUMA file, so every county
    is covered (a PUMA that spans several counties gives one row naming all of them).
  Filipino Americans: ACS 2009-2013 detailed language tables, the last ACS tables to give Ilocano
    on its own (from 2016 B16001 lumps it with Samoan and Hawaiian, which would wreck Hawaii). The
    county tables cover about 150 large counties; for the rest of each state a state row uses the
    state table less those counties (so Kauai gets Hawaii's remainder). Convert applies rows in
    file order, so a state row only reaches people the county rows left unconverted.

Method, per place:
  local share of g = national share of g x (place share of g among the languages read) /
                     (national share of g among them),
renormalised so the languages read keep their combined national share. Place shares are smoothed
toward the national ones with a prior of PRIOR speakers (small counties stay close to the national
mix). B16001 lumps Marathi with Nepali and other Indic languages, so Marathi is estimated as that
line less the Nepali speakers implied by each place's Nepalese and Bhutanese population (the larger
of the race count and those born in Nepal or Bhutan, since many give another race answer) and the
Sinhala speakers implied by its Sri Lankans (B02015); where Nepalese and Bhutanese are over half of
the line (Columbus, Pittsburgh, Tarrant) the remainder is noise and Marathi keeps the national
share. Bengali is netted the same way: Bengali speakers less the Bangladeshi population (larger of race
count and Bangladesh-born), not read
where Bangladeshis are over half the speakers (Queens, Hamtramck, Paterson). Urdu cannot be netted
(Pakistanis outnumber Urdu speakers nationally) and keeps its national share, as do groups the
tables do not list (Odia, Konkani, Sindhi; Bisaya, Cebuano and the other Filipino languages). Malayalam and Kannada share one
B16001 line and move together.

Writes
  taxonomy/overlays/convert_us_languages.csv
  taxonomy/diaspora_overrides.csv   (USA <- IND and USA <- PHL rows, replaced in place)

Inputs (downloaded by hand; not committed):
  --b16001      acsdt5y2023-b16001.dat, https://www2.census.gov/programs-surveys/acs/summary_file/2023/
                table-based-SF/data/5YRData/
  --b02015      acsdt5y2023-b02015.dat (Asian groups; Nepalese, Bhutanese, Sri Lankan), same folder
  --b05006      B05006 (place of birth) columns GEO_ID, born_bgd, born_btn, born_npl for the nation and
                PUMAs, cut from acsdt5y2023-b05006.dat (E058 Bangladesh, E059 Bhutan, E063 Nepal), same folder
  --tract-puma  2020_Census_Tract_to_2020_PUMA.txt, https://www2.census.gov/geo/docs/maps-data/data/rel2020/
  --gazetteer   2020_Gaz_counties_national.txt, https://www2.census.gov/geo/docs/maps-data/data/gazetteer/
  --acs-county, --acs-state   2009-2013-acs-lang-tables-{county,state}.xls,
                https://www.census.gov/data/tables/2013/demo/2009-2013-lang-tables.html
  --usa-adm2    geoBoundaries gbOpen USA ADM2 GeoJSON (optional; checks county names)
"""
from __future__ import annotations

import argparse
import csv
import io
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "taxonomy" / "overlays" / "convert_us_languages.csv"
DIASPORA = ROOT / "taxonomy" / "diaspora_overrides.csv"
TAG = "D-052"
ACS13_URL = "https://www.census.gov/data/tables/2013/demo/2009-2013-lang-tables.html"
ACS23_URL = "https://www2.census.gov/programs-surveys/acs/summary_file/2023/table-based-SF/data/5YRData/"
NEPALI_PER_PERSON = 1.0   # Nepali speakers per Nepalese or Bhutanese person: in Nepali-heavy places (Tarrant TX,
                          # Baltimore County) the lumped line about equals that population, so some Nepali
                          # speakers chose another race answer; that offsets the under-5s
NEPALI_MAJORITY = 0.5     # where Nepalese + Bhutanese exceed this share of the line, Marathi is not read; the
                          # same for Bangladeshis and Bengali
SINHALA_PER_PERSON = 0.5  # Sinhala speakers per Sri Lankan (about half the community is Tamil or English-speaking)
PRIOR = 300           # speakers of national-mix pseudo-counts added to each place
MIN_SPEAKERS = 1000   # rows only where the languages read have at least this many speakers

SETS = {
    "IND": dict(from_group="sas.indian_unspecified",
                national={"sas.hindi": 0.2499, "dsa.telugu": 0.1528, "sas.gujarati": 0.1389, "dsa.tamil": 0.0972,
                          "sas.punjabi": 0.0948, "dsa.malayali": 0.0891, "sas.marathi": 0.0513,
                          "sas.bengali": 0.0428, "sas.urdu": 0.0323, "dsa.kannadiga": 0.0297, "sas.odia": 0.0086,
                          "sas.konkani": 0.0063, "sas.sindhi": 0.0063},
                national_cite="national mix as formerly in diaspora_overrides.csv: Pew Research Center, Indians "
                              "in the U.S. fact sheet (2021-23 ACS via IPUMS), top four rebased to non-English "
                              "speakers, the rest split by ACS 2020 language counts",
                # B16001 line -> groups that move with it
                read={"045": ("sas.gujarati",), "048": ("sas.hindi",), "054": ("sas.punjabi",),
                      "066": ("dsa.telugu",), "069": ("dsa.tamil",), "072": ("dsa.malayali", "dsa.kannadiga"),
                      "MAR": ("sas.marathi",), "BEN": ("sas.bengali",)},
                who="Indian Americans",
                cite="US Census Bureau, ACS 2019-2023 5-year, table B16001 Language Spoken at Home (PUMAs, summed "
                     "to counties with the 2020 Census tract-to-PUMA file): speakers of Gujarati, Hindi, Punjabi, "
                     "Telugu, Tamil, Malayalam/Kannada/other Dravidian, and Marathi estimated as Nepali/Marathi/"
                     "other Indic less Nepalis and Bhutanese less 0.5 x Sri Lankan, and Bengali less Bangladeshis "
                     "(each group the larger of its B02015 race count and B05006 births there), each not read "
                     "where the subtracted group is over half of the line",
                url=ACS23_URL, year="2023",
                caveat="Hindi also counts Indo-Fijians and some Indo-Caribbeans; Punjabi also counts some "
                       "Pakistanis; the Marathi estimate still holds Sindhi, Konkani and Odia; Urdu keeps its national "
                       "share (Pakistanis outnumber Urdu speakers, so it cannot be netted)"),
    "PHL": dict(from_group="aun.filipino_unspecified",
                national={"aun.tagalog": 0.9202, "aun.ilocano": 0.0489, "aun.bisaya": 0.0170, "aun.cebuano": 0.0090,
                          "aun.kapampangan": 0.0032, "aun.pangasinan": 0.0013, "aun.bikol": 0.0004},
                national_cite="national mix as formerly in diaspora_overrides.csv: ACS 2009-2013 national language "
                              "table (Tagalog 1,613,346; Ilocano 85,755; Bisayan 29,800; Sebuano 15,700; "
                              "Pampangan 5,620; Pangasinan 2,265; Bikol 695)",
                read={"Tagalog": ("aun.tagalog",), "Ilocano": ("aun.ilocano",)},
                who="Filipino Americans",
                cite="US Census Bureau, Detailed Languages Spoken at Home for the Population 5 Years and Over, "
                     "2009-2013 ACS (county tables, and state tables less those counties for the rest of each "
                     "state): Tagalog and Ilocano speakers",
                url=ACS13_URL, year="2013",
                caveat="the last ACS tables with Ilocano on its own; Tagalog includes Filipino"),
}
STATE = {"AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
         "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia",
         "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
         "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts",
         "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana",
         "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico",
         "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
         "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
         "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
         "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming"}
FIELDS = ["iso3", "place_type", "place_name", "lon", "lat", "radius_km", "from_group", "to_mix", "share_of_from",
          "source", "url", "year", "confidence", "note"]
SUFFIX = (" City and Borough", " Census Area", " County", " Parish", " Borough", " Municipality", " city")


def acs13_tables(path: Path, langs: set) -> dict[str, dict[str, float | None]]:
    """Table title (county or metro) -> language -> speakers (None where the table does not list it)."""
    import xlrd
    b = xlrd.open_workbook(str(path))
    out = {}
    for n in b.sheet_names()[1:]:
        s = b.sheet_by_name(n)
        title = str(s.cell_value(1, 0)).rsplit(" for ", 1)[1].rsplit(":", 1)[0].strip()
        d: dict = {}
        for r in range(s.nrows):
            lab = str(s.cell_value(r, 0)).strip(".").strip()
            v = s.cell_value(r, 1)
            if lab in langs and lab not in d:
                d[lab] = float(v) if isinstance(v, float) else None
        out[title] = d
    return out


def strip_suffix(county: str) -> str:
    for suf in SUFFIX:
        if county.endswith(suf):
            return county[: -len(suf)]
    return county


def county_place(name: str) -> str:
    county, st = name.rsplit(", ", 1)
    return f"{STATE[st]}/{strip_suffix(county)}"


def gazetteer(path: Path) -> dict[str, str]:
    """county FIPS -> 'State/County'."""
    out = {}
    with path.open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            r = {k.strip(): v.strip() for k, v in r.items()}
            if r["USPS"] in STATE:
                out[r["GEOID"]] = f"{STATE[r['USPS']]}/{strip_suffix(r['NAME'])}"
    return out


def puma_counties(b16001: Path, b02015: Path, b05006: Path, tract_puma: Path, gaz: dict, lines: set) -> tuple[list, dict]:
    """B16001 PUMA rows summed into groups of counties: a group is the smallest set of counties whose
    PUMAs cover exactly them. Returns [(place names, {line: speakers})] and the national counts."""
    with tract_puma.open(encoding="utf-8-sig") as f:
        pc: dict[str, set] = {}
        for r in csv.DictReader(f):
            pc.setdefault(r["STATEFP"] + r["PUMA5CE"], set()).add(r["STATEFP"] + r["COUNTYFP"])
    parent: dict = {}
    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for cs in pc.values():
        cs = sorted(cs)
        for c in cs[1:]:
            parent[find(c)] = find(cs[0])
    groups: dict[str, dict] = {}
    nat = {}
    lines = (set(lines) - {"MAR", "BEN"}) | {"060", "057", "BGD", "NEP", "B027"}
    rows = {}
    with b02015.open(encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="|"):
            if r["GEO_ID"][:9] in ("0100000US", "795P200US"):
                rows[r["GEO_ID"]] = {f"B{n}": float(r[f"B02015_E{n}"] or 0) for n in ("022", "023", "024", "027")}
    # Many Bangladeshis and Nepalis give another race answer, so each PUMA takes the larger of the race
    # count and the number born there (B05006: Bangladesh; Nepal + Bhutan).
    with b05006.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            x = rows.setdefault(r["GEO_ID"], {"B022": 0.0, "B023": 0.0, "B024": 0.0, "B027": 0.0})
            x["BGD"] = max(x.pop("B022"), float(r["born_bgd"] or 0))
            x["NEP"] = max(x.pop("B023") + x.pop("B024"), float(r["born_btn"] or 0) + float(r["born_npl"] or 0))
    for x in rows.values():          # PUMAs without birthplace counts keep the race counts
        if "B022" in x:
            x["BGD"], x["NEP"] = x.pop("B022"), x.pop("B023") + x.pop("B024")
    with b16001.open(encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="|"):
            g = r["GEO_ID"]
            vals = {l: float(r[f"B16001_E{l}"] or 0) for l in lines if l[0].isdigit()}
            vals.update(rows.get(g, {"BGD": 0.0, "NEP": 0.0, "B027": 0.0}))
            if g.startswith("0100000US"):
                nat = vals
            elif g.startswith("795P200US"):
                key = find(sorted(pc[g[-7:]])[0])
                d = groups.setdefault(key, {l: 0.0 for l in lines})
                for l in lines:
                    d[l] += vals[l]
    members: dict[str, list] = {}
    for c in {c for cs in pc.values() for c in cs}:
        members.setdefault(find(c), []).append(c)
    def marathi(d, place=True):
        d = dict(d)
        lump, nep = d.pop("060"), NEPALI_PER_PERSON * d.pop("NEP")
        rest = max(0.0, lump - nep - SINHALA_PER_PERSON * d.pop("B027"))
        d["MAR"] = None if place and lump and nep > NEPALI_MAJORITY * lump else rest
        ben, bgd = d.pop("057"), d.pop("BGD")
        d["BEN"] = None if place and ben and bgd > NEPALI_MAJORITY * ben else max(0.0, ben - bgd)
        return d
    out = []
    for key, d in groups.items():
        names = sorted(gaz[c] for c in members[key] if c in gaz)
        if names:
            out.append(("|".join(names), marathi(d)))
    # the national figures for the netted lines are the sums of the per-place figures (unclipped places
    # included), so place shares and national shares are on the same footing
    total = marathi(nat, place=False)
    for k in ("MAR", "BEN"):
        total[k] = sum(marathi(d, place=False)[k] for d in groups.values())
    return out, total


def merge_shared_names(places: list) -> list:
    """geoBoundaries gives a county and an independent city the same name (Baltimore, St. Louis,
    Fairfax, Roanoke), so a row naming one also takes the other. Places whose names overlap are
    merged into one row and their counts summed; repeated names are dropped."""
    out: list = []
    for place, label, d, *pt in places:
        names = set(place.split("|"))
        hit = [i for i, o in enumerate(out) if o[3] == (pt[0] if pt else "admin2") and names & o[0]]
        for i in sorted(hit, reverse=True):
            o_names, o_label, o_d, _ = out.pop(i)
            names |= o_names
            label = f"{o_label} + {label}"
            d = {l: (None if d.get(l) is None and o_d.get(l) is None else (d.get(l) or 0) + (o_d.get(l) or 0))
                 for l in set(d) | set(o_d)}
        out.append((names, label, d, pt[0] if pt else "admin2"))
    return [("|".join(sorted(n)), label, d, pt) for n, label, d, pt in out]


def read_overrides() -> tuple[list[dict], str, list[str]]:
    raw = DIASPORA.read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    r = csv.DictReader(io.StringIO(raw, newline=""))
    return list(r), nl, r.fieldnames


def build(key: str, spec: dict, places: list, national_speakers: dict) -> tuple[list, dict]:
    """places: [(place_name, label, {source line: speakers or None}[, place_type])], applied in this order."""
    nat, read = spec["national"], spec["read"]
    moved = [g for gs in read.values() for g in gs]
    a_share = sum(nat[g] for g in moved)
    n_tot = sum(national_speakers[l] for l in read)
    rows = []
    for place, label, d, *pt in places:
        c_tot = sum(v for l, v in d.items() if l in read and v)
        if c_tot < MIN_SPEAKERS:
            continue
        w = {}
        for l, gs in read.items():
            v = d.get(l)
            p_nat = national_speakers[l] / n_tot
            mult = 1.0 if v is None else ((v + PRIOR * p_nat) / (c_tot + PRIOR)) / p_nat
            for g in gs:
                w[g] = nat[g] * mult
        s = sum(w.values())
        mix = {g: v / s * a_share for g, v in w.items()}
        mix.update({g: v for g, v in nat.items() if g not in mix})
        rows.append((place, label, c_tot / n_tot, c_tot, mix, pt[0] if pt else "admin2"))
    covered = sum(r[2] for r in rows)
    rest = {g: max(0.0, v - sum(r[2] * r[4][g] for r in rows)) / max(1 - covered, 1e-9) for g, v in nat.items()}
    s = sum(rest.values())
    rest = {g: v / s for g, v in rest.items()}
    cite = (spec["cite"] + ". Applied as a multiplier on the national mix of " + spec["who"] + "; " +
            spec["caveat"] + ". The " + spec["national_cite"])
    fmt = lambda m: "|".join(f"{g}:{v:.4f}" for g, v in sorted(m.items(), key=lambda x: -x[1]) if v >= 0.00005)
    out = [dict(iso3="USA", place_type=ptype, place_name=place, from_group=spec["from_group"], to_mix=fmt(mix),
                share_of_from="1", source=cite, url=spec["url"], year=spec["year"], confidence="medium",
                note=f"{TAG}: {label}, {c_tot:,.0f} speakers of the languages read")
           for place, label, _, c_tot, mix, ptype in rows]
    out.append(dict(iso3="USA", place_type="*", place_name="*", from_group=spec["from_group"], to_mix=fmt(rest),
                    share_of_from="1", source=cite, url=spec["url"], year=spec["year"], confidence="medium",
                    note=f"{TAG}: rest of the country; national mix less the county rows, weighted by speakers"))
    return out, dict(rows=rows, rest=rest, covered=covered)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--b16001", type=Path, required=True)
    ap.add_argument("--b02015", type=Path, required=True)
    ap.add_argument("--b05006", type=Path, required=True)
    ap.add_argument("--tract-puma", type=Path, required=True)
    ap.add_argument("--gazetteer", type=Path, required=True)
    ap.add_argument("--acs-county", type=Path, required=True)
    ap.add_argument("--acs-state", type=Path, required=True)
    ap.add_argument("--usa-adm2", type=Path)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()

    # Indian Americans: B16001 2019-2023, PUMAs summed to counties
    ind = SETS["IND"]
    groups, nat23 = puma_counties(a.b16001, a.b02015, a.b05006, a.tract_puma, gazetteer(a.gazetteer), set(ind["read"]))
    places = {"IND": [(p, ", ".join(dict.fromkeys(p.split("|"))), d) for p, d in groups]}
    national = {"IND": nat23}
    # Filipino Americans: 2009-2013 tables
    phl = SETS["PHL"]
    langs = set(phl["read"])
    county = acs13_tables(a.acs_county, langs)
    states = acs13_tables(a.acs_state, langs)
    places["PHL"] = [(county_place(t), t, d) for t, d in county.items()]
    for st, d in states.items():
        if st not in STATE.values():
            continue
        mine = [cd for t, cd in county.items() if STATE[t.rsplit(", ", 1)[1]] == st]
        rest = {l: max(0.0, (d.get(l) or 0) - sum(cd.get(l) or 0 for cd in mine)) for l in langs}
        places["PHL"].append((st, f"{st} outside the counties listed", rest, "admin1"))
    national["PHL"] = {l: sum(d.get(l) or 0 for t, d in states.items() if t in STATE.values()) for l in langs}

    out, report = [], {}
    for key, spec in SETS.items():
        rows, rep = build(key, spec, merge_shared_names(places[key]), national[key])
        out += rows
        report[key] = rep
        print(f"{key}: {len(rows) - 1} place rows covering {rep['covered']:.0%} of speakers")
        for place, label, _, c, m, _pt in sorted(rep["rows"], key=lambda x: -x[3])[:14]:
            top = sorted(m.items(), key=lambda x: -x[1])[:4]
            print(f"  {label[:40]:40s}{c:>9,.0f}  " + "  ".join(f"{g.split('.')[1]} {v:.2f}" for g, v in top))
        print("  rest:", "  ".join(f"{g.split('.')[1]} {v:.3f}" for g, v in sorted(rep["rest"].items(), key=lambda x: -x[1])[:6]))
    if a.usa_adm2:
        names = {f["properties"]["shapeName"] for f in json.loads(a.usa_adm2.read_text())["features"]}
        bad = sorted({n for r in out if r["place_type"] == "admin2" for n in r["place_name"].split("|")
                      if n.split("/", 1)[1] not in names})
        bad += [r["place_name"] for r in out if r["place_type"] == "admin1" and r["place_name"] not in STATE.values()]
        if bad:
            raise SystemExit(f"county names not in geoBoundaries USA ADM2: {bad}")
    if not a.write:
        return
    ov, nl, fields = read_overrides()
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(out)
    # the US keeps "Asian Indian" and "Filipino" answers as such; the convert rows split them
    new, done = [], set()
    for r in ov:
        o = r["origin_iso3"]
        if r["destination_iso3"] == "USA" and o in SETS:
            if o not in done:
                spec = SETS[o]
                new.append(dict(destination_iso3="USA", origin_iso3=o, group_id=spec["from_group"], share="1",
                                source_citation=f"{TAG}: kept as {spec['from_group']} and split by county language in "
                                                "taxonomy/overlays/convert_us_languages.csv; its rest-of-country row "
                                                "carries the " + spec["national_cite"],
                                note=f"{TAG}: placeholder; the convert rows give the mix"))
                done.add(o)
            continue
        new.append(r)
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=fields, lineterminator=nl)
    w.writeheader()
    w.writerows(new)
    DIASPORA.write_bytes(buf.getvalue().encode("utf-8"))
    print(f"wrote {OUT.relative_to(ROOT)} ({len(out)} rows); USA,IND and USA,PHL now one row each")


if __name__ == "__main__":
    main()
