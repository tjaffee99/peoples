"""Input tables for make_han_abroad.py: language or home-province counts of Chinese residents abroad.

Writes three small CSVs next to this file:
  han_canada_2021.csv  2021 Census mother tongue (100% data, single responses) by economic region, and by
                       forward sortation area (FSA) with a GeoNames point for the Toronto and Vancouver regions
  han_japan_2011.csv   registered Chinese residents by prefecture and home province, end of 2011 (last year published)
  han_nz_2023.csv      2023 Census languages spoken by region, territorial authority and Auckland local board

Needs openpyxl and xlrd. Usage: python scripts/han_abroad_inputs.py
"""
import csv
import io
import re
import subprocess
import tempfile
import zipfile
from collections import defaultdict
from pathlib import Path

import pandas as pd

HERE = Path(__file__).parent
STATCAN = "https://api.statcan.gc.ca/census-recensement/profile/sdmx/rest"
JAPAN = "https://www.e-stat.go.jp/stat-search/file-download?statInfId=000013164194&fileKind=0"
NZ = "https://figure.nz/table/hB3R3c3VaZfZVHa2/download-source-dataset"   # Stats NZ CEN23_ECI_021
GEONAMES = "https://download.geonames.org/export/zip/CA.zip"
LANGS = {"676": "cantonese", "672": "mandarin", "673": "min_dong", "674": "min_nan", "675": "wu", "671": "hakka",
         "677": "chinese_nos", "678": "chinese_nie"}
FSA_REGIONS = {"3530": "LM", "5920": "V"}      # economic region -> first letters of its FSAs


def get(url: str, *headers: str) -> bytes:
    cmd = ["curl", "-sSfL", "--retry", "2", "-m", "300", "-A", "Mozilla/5.0", url]
    for h in headers:
        cmd += ["-H", h]
    return subprocess.run(cmd, check=True, capture_output=True).stdout


def statcan(level: str) -> dict:
    txt = get(f"{STATCAN}/data/STC_CP,DF_{level}/A5..1.{'+'.join(LANGS)}.1", "Accept: application/vnd.sdmx.data+csv")
    out = defaultdict(lambda: dict.fromkeys(LANGS.values(), 0))
    for r in csv.DictReader(io.StringIO(txt.decode("utf-8-sig"))):
        out[r["REF_AREA"]][LANGS[r["CHARACTERISTIC"]]] = int(float(r["OBS_VALUE"] or 0))
    return out


def names(level: str) -> dict:
    xml = get(f"{STATCAN}/codelist/STC_CP/CL_GEO_{level}").decode()
    return {m[1]: re.search(r'<common:Name xml:lang="en">([^<]*)', m[2])[1]
            for m in re.finditer(r'<structure:Code [^>]*?id="([^"]+)"(.*?)</structure:Code>', xml, re.S)}


def write(name: str, fields: list, rows: list):
    with (HERE / name).open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(name, len(rows))


def canada():
    er = names("ER")
    rows = [dict(level="region", code=k[-4:], name=er[k], **v) for k, v in sorted(statcan("ER").items())]
    z = zipfile.ZipFile(io.BytesIO(get(GEONAMES))).read("CA.txt").decode()
    pt = {c[1]: (c[10], c[9]) for c in (ln.split("\t") for ln in z.splitlines())}
    for k, v in sorted(statcan("FSA").items()):
        if k[-3:] in pt and k[-3] in "".join(FSA_REGIONS.values()) and sum(v.values()):
            rows.append(dict(level="fsa", code=k[-3:], name="", lon=pt[k[-3:]][0], lat=pt[k[-3:]][1], **v))
    write("han_canada_2021.csv", ["level", "code", "name", "lon", "lat", *LANGS.values()], rows)


def japan():
    with tempfile.NamedTemporaryFile(suffix=".xls") as f:
        f.write(get(JAPAN))
        f.flush()
        d = pd.read_excel(f.name, header=None).iloc[3:]
    head = [str(x).strip().removesuffix("市") for x in d.iloc[0]]
    rows = []
    for r in d.iloc[1:].itertuples(index=False):
        place = str(r[0] if str(r[0]) != "nan" else r[1]).strip()
        rows.append(dict(prefecture=place, **{head[i]: 0 if str(r[i]).strip() in ("-", "nan") else int(r[i])
                                              for i in range(2, len(head))}))
    write("han_japan_2011.csv", ["prefecture", *head[2:]], rows)


def one_byte(c: str) -> bytes:
    try:
        return c.encode("cp1252")
    except UnicodeEncodeError:
        return c.encode("latin-1")


def new_zealand():
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(get(NZ)), read_only=True)
    lang = {"Yue": "cantonese", "Northern Chinese": "mandarin", "Sinitic not further defined": "chinese_nos"}
    rows = []
    for sheet, level in (("Region", "region"), ("TA", "ta"), ("LBA", "local_board")):
        it = wb[sheet].iter_rows(values_only=True)
        ix = {h: i for i, h in enumerate(next(it))}
        d = defaultdict(dict)
        for r in it:
            total = all(str(r[ix[c]]).startswith("Total") for c in ("Birthplace", "Age", "Gender"))
            if str(r[ix["Census year"]]) == "2023" and total and r[ix["Languages spoken"]] in lang:
                area = str(r[ix["Area"]])
                if any(c in area for c in "ÃÅÄÂ"):          # UTF-8 read as Windows-1252 upstream
                    area = b"".join(one_byte(c) for c in area).decode("utf-8")
                d[area.replace("\xa0", " ")][lang[r[ix["Languages spoken"]]]] = int(r[ix["OBS_VALUE"]] or 0)
        rows += [dict(level=level, name=a, **v) for a, v in d.items()]
    write("han_nz_2023.csv", ["level", "name", "cantonese", "mandarin", "chinese_nos"], rows)


if __name__ == "__main__":
    canada()
    japan()
    new_zealand()
