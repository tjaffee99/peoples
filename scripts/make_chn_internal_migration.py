"""China: interprovincial Han migrants placed by growth since 2000 (D-066).

taxonomy/overlays/convert_asia_han_migrants.csv (main) gave each province's Han migrants (NBS 2020 census table
7-3, residents registered in another province, x each origin's Han share and the map/census factor) the
sub-group mix of their origin provinces, but spread them evenly over the Han left unspecified after
convert_asia_han.csv. This rewrites those rows for pipeline/overlay.py internal_migration
(taxonomy/overlays/internal_migration_chn.csv): the same mix and the same total per province, placed in the
counties and city districts that grew faster than their province since the 2000 census (urban classes first),
replacing unspecified Han only. The old file is removed so they are not counted twice.

No Facebook data covers China (the SCI has no Chinese regions), so origins do not vary within a province.
"""
from __future__ import annotations

import csv
import io
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "taxonomy" / "overlays" / "internal_migration_chn.csv"
FIELDS = ["iso3", "place_type", "place_name", "from_group", "to_mix", "total", "alpha", "cap", "source", "url", "year",
          "confidence", "note"]
CAP = 0.7       # at most 70 % of a unit's unspecified Han (judgment: the fastest-growing districts are mostly migrants)


def main():
    raw = subprocess.run(["git", "-C", str(ROOT), "show", "main:taxonomy/overlays/convert_asia_han_migrants.csv"],
                         capture_output=True, text=True, check=True).stdout
    out = []
    for r in csv.DictReader(io.StringIO(raw)):
        m = re.search(r"= ([\d,]+) Han migrants", r["note"])
        if r["iso3"] != "CHN" or not m:
            raise SystemExit(f"unexpected row: {r['place_name']}")
        out.append(dict(iso3="CHN", place_type="admin1", place_name=r["place_name"], from_group=r["from_group"],
                        to_mix=r["to_mix"], total=m.group(1).replace(",", ""), alpha="1", cap=str(CAP),
                        source=r["source"] + "; placed by growth since the 2000 census (D-066)", url=r["url"],
                        year=r["year"], confidence="low",
                        note="D-066: " + r["note"].replace("The share applies evenly to the remaining unspecified Han, so migrants "
                                                            "land where convert_asia_han left the largest 'not reported' share "
                                                            "(big cities). ", "")))
    with OUT.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(out)
    print(f"wrote {OUT.relative_to(ROOT)} ({len(out)} rows, {sum(int(r['total']) for r in out):,} Han migrants)")


if __name__ == "__main__":
    main()
