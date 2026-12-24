"""convert_han_abroad.csv: matches its generator, valid groups, one region row per place."""
import csv
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import make_han_abroad as m  # noqa: E402


def saved():
    with m.OUT.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_file_matches_generator():
    made = [{k: str(r.get(k, "")) for k in m.FIELDS} for r in m.canada() + m.japan() + m.new_zealand()]
    assert made == saved()


def test_shares_and_groups():
    from pipeline.build import leaf_table
    lt = leaf_table()
    for r in saved():
        mix = {g: float(w) for g, w in (x.split(":") for x in r["to_mix"].split("|"))}
        assert all(lt.at[g, "leaf"] for g in mix), r["place_name"]
        assert 0 < float(r["share_of_from"]) <= 1 and abs(sum(mix.values()) - float(r["share_of_from"])) < 1e-3


def test_every_region_listed_once():
    n = Counter((r["iso3"], r["place_name"]) for r in saved() if r["place_type"] != "point")
    assert max(n.values()) == 1
    assert Counter(c for c, _ in n) == {"CAN": 76, "JPN": 47, "NZL": 88}
