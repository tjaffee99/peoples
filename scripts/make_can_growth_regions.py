"""Canada: post-census newcomers by census division (D-067).

taxonomy/overlays/growth_regions.csv gave the growth overlay (pipeline/overlay.py) each province's newcomers,
July 2021-June 2026 (immigrants plus the change in non-permanent residents). Inside a province they were
placed where each origin's groups already lived, so nothing told Peel's arrivals from Toronto's or Halton's.
This splits each province's total over its census divisions in proportion to the census division's own
immigrants plus net non-permanent residents, July 2021-June 2025 (Statistics Canada table 17-10-0153, the
latest year it has), fetched from the Web Data Service (no key). A census division with at least MIN people
gets its own row (place_type unit_group: the CAN adapter's rescale_group, the CDUID); the rest stays in the
province row. Province totals are unchanged.
"""
from __future__ import annotations

import csv
import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "taxonomy" / "overlays" / "growth_regions.csv"
WDS = "https://www150.statcan.gc.ca/t1/wds/rest/"
PID = 17100153
COMPONENTS = (3, 10)          # immigrants, net non-permanent residents
PERIODS = 4                   # 2021/2022 .. 2024/2025
MIN = 2000
ALPHA = "1"                   # newcomers lean towards their groups' local mix (D-067)
FIELDS = ["iso3", "region", "people", "source", "url", "place_type", "alpha", "note"]
PROV = {"10": "Newfoundland and Labrador", "11": "Prince Edward Island", "12": "Nova Scotia", "13": "New Brunswick",
        "24": "Quebec", "35": "Ontario", "46": "Manitoba", "47": "Saskatchewan", "48": "Alberta",
        "59": "British Columbia", "60": "Yukon", "61": "Northwest Territories", "62": "Nunavut"}
SRC = ("Province total as before; split by census division in proportion to immigrants plus net non-permanent "
       "residents July 2021-June 2025 (Statistics Canada 17-10-0153, 2021 boundaries)")
URL = "https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=1710015301"


def post(method: str, body) -> list:
    req = urllib.request.Request(WDS + method, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "User-Agent": "peoples-pipeline/1.0"})
    try:
        import certifi, ssl
        ctx = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        ctx = None
    with urllib.request.urlopen(req, timeout=120, context=ctx) as r:
        return json.load(r)


def cd_arrivals() -> dict[str, tuple[str, float]]:
    meta = post("getCubeMetadata", [{"productId": PID}])[0]["object"]
    cds = [m for m in meta["dimension"][0]["member"] if m["geoLevel"] == 3 and not m["terminated"]]
    coords = [(m, k) for m in cds for k in COMPONENTS]
    out: dict[str, list] = {}
    for i in range(0, len(coords), 100):
        part = coords[i:i + 100]
        res = post("getDataFromCubePidCoordAndLatestNPeriods",
                   [{"productId": PID, "coordinate": f"{m['memberId']}.{k}.1.1.0.0.0.0.0.0", "latestN": PERIODS} for m, k in part])
        for (m, k), o in zip(part, res):
            if o["status"] != "SUCCESS":
                raise SystemExit(f"WDS: {m['memberNameEn']} component {k}: {o}")
            v = sum(p["value"] or 0.0 for p in o["object"]["vectorDataPoint"])
            rec = out.setdefault(m["classificationCode"], [m["memberNameEn"], 0.0])
            rec[1] += v
    return {cd: (nm, max(v, 0.0)) for cd, (nm, v) in out.items()}


def main():
    rows = list(csv.DictReader(OUT.open(encoding="utf-8")))
    others = [r for r in rows if r["iso3"] != "CAN"]
    total: dict[str, float] = {}
    keep: dict[str, dict] = {}
    for r in rows:                                   # province totals = province row + its census division rows
        if r["iso3"] != "CAN":
            continue
        pt = (r.get("place_type") or "admin1").strip()
        prov = r["region"] if pt == "admin1" else PROV[r["region"][:2]]
        total[prov] = total.get(prov, 0.0) + float(r["people"])
        if pt == "admin1":
            keep[prov] = r
    arr = cd_arrivals()
    out = []
    for prov, tot in total.items():
        mine = {cd: v for cd, v in arr.items() if PROV[cd[:2]] == prov}
        s = sum(v for _, v in mine.values())
        rest = tot
        for cd, (nm, v) in sorted(mine.items()):
            n = round(tot * v / s) if s > 0 else 0
            if n >= MIN:
                out.append(dict(iso3="CAN", region=cd, people=str(n), source=SRC, url=URL, place_type="unit_group",
                                alpha=ALPHA, note=f"D-067: {nm} (CDUID {cd}); {v:,.0f} immigrants + net NPR 2021-2025"))
                rest -= n
        p = keep[prov]
        out.append(dict(iso3="CAN", region=prov, people=str(round(rest)), source=p["source"], url=p["url"], place_type="admin1",
                        alpha=ALPHA, note=f"D-067: province total {tot:,.0f} less its census division rows"))
    with OUT.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(others + sorted(out, key=lambda r: (r["place_type"], r["region"])))
    print(f"wrote {len(out)} CAN rows ({sum(r['place_type'] == 'unit_group' for r in out)} census divisions)")


if __name__ == "__main__":
    main()
