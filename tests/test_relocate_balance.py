"""relocate with mode=balance (D-056): surplus inside a listed place drains to places short of their share."""
import numpy as np
import pandas as pd

from pipeline import overlay


def _run(rows, c):
    atoms = {"A": 1, "B": 2}           # A and B are listed places; label 3 is outside the list
    overlay._place_labels = lambda iso3, r, c, lab, cells, regions: (c, lab, {atoms[r["place_name"]]}, False)
    overlay._rows = lambda name: rows
    info = {}
    out, _ = overlay.relocate("XXX", c, np.zeros(1), None, info)
    return out.groupby(["label", "group_id"])["count"].sum().unstack(fill_value=0.0), info


def test_balance_drains_surplus_in_listed_place():
    # g: 9,000 in A (wants 30 % of 10,000 = 3,000), 500 in B (wants 60 %), 500 outside
    c = pd.DataFrame([(1, "g", 9000.0), (1, "x", 1000.0), (2, "g", 500.0), (2, "x", 20000.0),
                      (3, "g", 500.0), (3, "x", 5000.0)], columns=["label", "group_id", "count"])
    base = dict(iso3="XXX", group_id="g", place_type="admin1", donors="", share_of_group_in_place="")
    rows = [dict(base, place_name="A", share_of_group_in_place="0.3"), dict(base, place_name="B", share_of_group_in_place="0.6")]
    plain, _ = _run([dict(r, mode="") for r in rows], c.copy())
    bal, info = _run([dict(r, mode="balance") for r in rows], c.copy())
    for t in (plain, bal):                                   # unit and group totals kept
        assert np.allclose(t.sum(axis=1).values, c.groupby("label")["count"].sum().values)
        assert np.allclose(t.sum(axis=0).values, c.groupby("group_id")["count"].sum().values)
    assert plain.loc[1, "g"] > 8900                          # without balance, A keeps its surplus
    assert abs(bal.loc[2, "g"] - 6000) < 1                   # with it, B reaches its 60 %
    assert bal.loc[1, "g"] < 4500 and info["overlay_relocate"]["g"] > 5000
