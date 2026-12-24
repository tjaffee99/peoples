"""Han sub-groups in Canada, Japan and New Zealand -> taxonomy/overlays/convert_han_abroad.csv.

Inputs are the three tables written by han_abroad_inputs.py. Every region of each country gets a row, so a
country-wide '*' row for `eas.han.unspecified` has nothing left to convert.

Canada       share of each Chinese language among mother tongues that name one, by economic region. Around
             Toronto and Vancouver the region row carries the share outside three circles, and each circle
             raises Cantonese to the average of the postal areas inside it.
Japan        home provinces of registered Chinese residents (2011), turned into Han sub-groups with the average
             mix of each province's counties in convert_asia_han.csv.
New Zealand  Yue / (Yue + Northern Chinese), by district and Auckland local board.

Usage: python scripts/make_han_abroad.py
"""
import csv
import math
import unicodedata
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).parent
OVERLAYS = HERE.parent / "taxonomy" / "overlays"
OUT = OVERLAYS / "convert_han_abroad.csv"
FIELDS = ["iso3", "place_type", "place_name", "lon", "lat", "radius_km", "from_group", "to_mix", "share_of_from",
          "source", "url", "year", "confidence", "note"]
SMALL = 200       # areas with fewer named speakers share one pooled figure

CA_SOURCE = ("Statistics Canada, Census Profile, 2021 Census of Population: mother tongue, single responses, "
             "100% data (Yue, Mandarin, Min Nan, Min Dong, Wu, Hakka)")
CA_URL = "https://api.statcan.gc.ca/census-recensement/profile/sdmx/rest/data/STC_CP,DF_ER"
CA_GROUPS = {"cantonese": "eas.han.cantonese", "wu": "eas.han.shanghainese", "hakka": "eas.han.hakka"}
CA_NAMED = ["cantonese", "mandarin", "min_dong", "min_nan", "wu", "hakka"]
PROVINCE = {"10": "Newfoundland and Labrador", "11": "Prince Edward Island", "12": "Nova Scotia", "13": "New Brunswick",
            "24": "Quebec", "35": "Ontario", "46": "Manitoba", "47": "Saskatchewan", "48": "Alberta",
            "59": "British Columbia", "60": "Yukon", "61": "Northwest Territories", "62": "Nunavut"}
CA_NAME = {   # economic regions whose name is bilingual or cut short in geoBoundaries CAN ADM2
    "1020": "South Coast--Burin Peninsula *", "1030": "West Coast--Northern Peninsul*",
    "1040": "Notre Dame--Central Bonavista*", "1110": "Prince Edward Island / Île-du", "1220": "North Shore / Côte-nord",
    "1240": "Southern / Sud", "2410": "Gaspésie--Îles-de-la-Madelei", "3590": "Northeast / Nord-est",
    "3595": "Northwest / Nord-ouest", "4610": "Southeast / Sud-est", "4620": "South Central / Centre sud",
    "4630": "Southwest / Sud-ouest", "4640": "North Central / Centre nord", "4680": "North / Nord",
    "4760": "Northern / Nord", "4840": "Banff--Jasper--Rocky Mountain*", "4870": "Athabasca--Grande Prairie--Pe*",
    "5910": "Vancouver Island and Coast / *", "5920": "Lower Mainland--Southwest / L*", "5960": "North Coast / Côte-nord",
    "5980": "Northeast / Nord-est", "6110": "Northwest Territories / Terri*"}
CA_CIRCLES = {    # region -> (first letters of its postal areas, circles as name, lon, lat, km)
    "3530": ("LM", [("Markham, Stouffville and north Scarborough", -79.254, 43.883, 13.66),
                    ("East York, the Beaches and south Scarborough", -79.240, 43.668, 9.89),
                    ("West Toronto", -79.492, 43.676, 6.77)]),
    "5920": ("V", [("Vancouver East Side", -123.051, 49.252, 4.15),
                   ("Richmond and south Vancouver", -123.157, 49.106, 13.33),
                   ("Burnaby, New Westminster and Coquitlam", -122.856, 49.292, 10.32)])}

JP_SOURCE = ("Ministry of Justice of Japan, 登録外国人統計 2011, table 7-1 都道府県別本籍地別外国人登録者（中国）, "
             "last year with home provinces; sub-group mix per province from convert_asia_han.csv")
JP_URL = "https://www.e-stat.go.jp/stat-search/files?lid=000001111183&layout=datalist"
FUQING = "Liu-Farrer, Debt, Networks and Reciprocity, APJJF (most Fujianese in Japan come from Fuqing)"
PREFECTURE = dict(zip(
    "北海道 青森 岩手 宮城 秋田 山形 福島 茨城 栃木 群馬 埼玉 千葉 東京 神奈川 新潟 富山 石川 福井 山梨 長野 岐阜 静岡 愛知 三重 "
    "滋賀 京都 大阪 兵庫 奈良 和歌山 鳥取 島根 岡山 広島 山口 徳島 香川 愛媛 高知 福岡 佐賀 長崎 熊本 大分 宮崎 鹿児島 沖縄".split(),
    "Hokkaido,Aomori,Iwate,Miyagi,Akita,Yamagata,Fukushima,Ibaraki,Tochigi,Gunma,Saitama,Chiba,Tokyo,Kanagawa,Niigata,"
    "Toyama,Ishikawa Prefecture,Fukui Prefecture,Yamanashi,Nagano,Gifu Prefecture,Shizuoka,Aichi Prefecture,"
    "Mie Prefecture,Shiga,Kyoto Prefecture,Osaka Prefecture,Hyogo Prefecture,Nara Prefecture,Wakayama Prefecture,"
    "Tottori Prefecture,Shimane,Okayama Prefecture,Hiroshima,Yamaguchi,Tokushima Prefecture,Kagawa Prefecture,"
    "Ehime Prefecture,Kochi Prefecture,Fukuoka Prefecture,Saga Prefecture,Nagasaki Prefecture,Kumamoto,Oita,"
    "Miyazaki Prefecture,Kagoshima Prefecture,Okinawa Prefecture".split(",")))
JP_PROVINCE = {   # home province -> name in convert_asia_han.csv; autonomous regions are left unspecified
    "遼寧": "Liaoning Province", "吉林": "Jilin Province", "黒竜江": "Heilongjiang Province", "河北": "Hebei Province",
    "山西": "Shanxi Province", "陜西": "Shaanxi Province", "甘粛": "Gansu Province", "青海": "Qinghai Province",
    "山東": "Shandong Province", "江蘇": "Jiangsu Province", "安徽": "Anhui Province", "浙江": "Zhejiang Province",
    "河南": "Henan Province", "湖北": "Hubei Province", "湖南": "Hunan Province", "江西": "Jiangxi Province",
    "広東": "Guangzhou Province", "四川": "Sichuan Province", "貴州": "Guizhou Province", "雲南": "Yunnan Province",
    "海南": "Hainan Province", "北京": "Beijing Municipality", "上海": "Shanghai Municipality"}
JP_FIXED = {"福建": {"eas.han.hokchia": 0.55},     # "most" are from Fuqing: 0.55 is the least that supports
            "香港": {"eas.han.cantonese": 0.90}}
KOREAN = 0.08     # Korean-Chinese share of Chinese residents (diaspora_overrides.csv, JPN,CHN)
KOREAN_HOME = {"吉林": 940_165, "黒竜江": 270_123, "遼寧": 229_158}     # Koreans by province, 2020 census (sources/CHN, table 1-4)

NZ_SOURCE = "Stats NZ, 2023 Census, languages spoken (CEN23_ECI_021), via figure.nz: Yue and Northern Chinese"
NZ_URL = "https://figure.nz/table/hB3R3c3VaZfZVHa2"


def read(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def km(lon1, lat1, lon2, lat2):
    """Great-circle distance."""
    a, b, c, d = map(math.radians, (lat1, lat2, lat2 - lat1, lon2 - lon1))
    return 12742 * math.asin(math.sqrt(math.sin(c / 2) ** 2 + math.cos(a) * math.cos(b) * math.sin(d / 2) ** 2))


def row(iso3, kind, place, mix, **kw):
    mix = {g: round(w, 4) for g, w in mix.items() if round(w, 4) > 0}
    return dict(iso3=iso3, place_type=kind, place_name=place, from_group="eas.han.unspecified",
                to_mix="|".join(f"{g}:{w:.4f}" for g, w in sorted(mix.items(), key=lambda t: -t[1])),
                share_of_from=f"{sum(mix.values()):.4f}", **kw)


def total(rows, cols):
    return {c: sum(int(r[c]) for r in rows) for c in cols}


def canada() -> list[dict]:
    data = read(HERE / "han_canada_2021.csv")
    regions = {r["code"]: r for r in data if r["level"] == "region"}
    named = lambda t: sum(t[c] for c in CA_NAMED)
    pooled = total([r for r in regions.values() if named(total([r], CA_NAMED)) < SMALL], CA_NAMED)
    common = dict(source=CA_SOURCE, url=CA_URL, year="2021")
    out = []
    for code, r in regions.items():
        t = total([r], CA_NAMED)
        place = CA_NAME.get(code, r["name"])
        if "/" in place:        # a bare slash reads as Province/Region
            place = f"{PROVINCE[code[:2]]}/{place}"
        n, use = named(t), t if named(t) >= SMALL else pooled
        mix = {g: use[c] / named(use) for c, g in CA_GROUPS.items()}
        note = f"{r['name']}: {n:,} speakers who name a Chinese language" + ("" if n >= SMALL else "; small regions pooled")
        if code not in CA_CIRCLES:
            out.append(row("CAN", "admin2", place, mix, confidence="high" if n >= SMALL else "medium", note=note, **common))
            continue
        letters, circles = CA_CIRCLES[code]
        fsa = [f for f in data if f["level"] == "fsa" and f["code"][0] in letters]
        inside = [total([f for f in fsa if km(lon, lat, float(f["lon"]), float(f["lat"])) <= r_km], CA_NAMED)
                  for _, lon, lat, r_km in circles]
        rest = {c: t[c] - sum(i[c] for i in inside) for c in CA_NAMED}
        base = rest["cantonese"] / named(rest)
        mix["eas.han.cantonese"] = base
        out.append(row("CAN", "admin2", place, mix, confidence="high", note=note + "; Cantonese share outside the circles", **common))
        left = 1 - sum(round(w, 4) for w in mix.values())
        for (name, lon, lat, r_km), i in zip(circles, inside):
            s = i["cantonese"] / named(i)
            if s <= base:
                raise SystemExit(f"{name}: {s:.3f} is below the region's {base:.3f}")
            out.append(row("CAN", "point", name, {"eas.han.cantonese": (s - base) / left}, lon=lon, lat=lat, radius_km=r_km,
                           confidence="medium", note=f"{named(i):,} speakers in the postal areas inside; raises Cantonese "
                           f"from {base:.3f} to {s:.3f}", **common))
    return out


def province_mixes() -> dict:
    """Average Han mix over the counties of each Chinese province, as this repo already maps them."""
    mix, n = defaultdict(lambda: defaultdict(float)), defaultdict(int)
    for r in read(OVERLAYS / "convert_asia_han.csv"):
        if r["iso3"] != "CHN" or r["place_type"] != "admin2" or r["from_group"] != "eas.han.unspecified":
            continue
        to = {g: float(w) for g, w in (x.split(":") for x in r["to_mix"].split("|"))}
        for place in r["place_name"].split("|"):
            prov = place.split("/", 1)[0]
            n[prov] += 1
            for g, w in to.items():
                mix[prov][g] += w / sum(to.values()) * float(r["share_of_from"])
    return {p: {g: w / n[p] for g, w in m.items()} for p, m in mix.items()}


def japan() -> list[dict]:
    data = {r.pop("prefecture"): {k: int(v) for k, v in r.items()} for r in read(HERE / "han_japan_2011.csv")}
    mixes = province_mixes()
    mixes = {h: mixes[p] for h, p in JP_PROVINCE.items()} | JP_FIXED
    everyone = data.pop("総数")
    koreans = KOREAN * (everyone["総数"] - everyone["台湾"])
    han = {h: 1 - koreans * w / sum(KOREAN_HOME.values()) / everyone[h] for h, w in KOREAN_HOME.items()}
    out = []
    for pref, d in data.items():
        chinese = d["総数"] - d["台湾"]
        n = chinese - sum(d[h] * (1 - k) for h, k in han.items())
        mix = defaultdict(float)
        for h, m in mixes.items():
            for g, w in m.items():
                mix[g] += w * d[h] * han.get(h, 1) / n
        top = sorted(mixes, key=lambda h: -d[h])[:3]
        out.append(row("JPN", "admin1", PREFECTURE[pref], mix, source=f"{JP_SOURCE}; {FUQING}", url=JP_URL, year="2011",
                       confidence="low", note=f"{chinese:,} Chinese residents without Taiwan; largest home provinces "
                       + ", ".join(f"{h} {d[h]:,}" for h in top)))
    return out


def new_zealand() -> list[dict]:
    rows = [r for r in read(HERE / "han_nz_2023.csv") if r["level"] in ("ta", "local_board")
            and r["name"] != "Auckland" and not r["name"].startswith("Total")]
    cols = ["cantonese", "mandarin"]
    pooled = total([r for r in rows if sum(total([r], cols).values()) < SMALL], cols)
    out = []
    for r in rows:
        t = total([r], cols)
        n, use = sum(t.values()), t if sum(t.values()) >= SMALL else pooled
        out.append(row("NZL", "admin2", nz_place(r["name"]), {"eas.han.cantonese": use["cantonese"] / sum(use.values())},
                       source=NZ_SOURCE, url=NZ_URL, year="2023", confidence="medium",
                       note=f"{r['name']}: {n:,} Yue and Northern Chinese answers" + ("" if n >= SMALL else "; small districts pooled")))
    return out


def nz_place(name: str) -> str:
    plain = lambda s: "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c)).lower()
    want = plain(name).removesuffix(" local board area")
    place = next(p for p in NZ_PLACES if plain(p).removesuffix(" local board area") == want)
    return f"Auckland Region/{place}" if "/" in place else place      # a bare slash reads as Region/District


NZ_PLACES = [   # geoBoundaries NZL ADM2 shape names
    "Far North District", "Whangarei District", "Kaipara District", "Thames-Coromandel District",
    "Hauraki District", "Waikato District", "Matamata-Piako District", "Hamilton City", "Waipa District",
    "Ōtorohanga District", "South Waikato District", "Waitomo District", "Taupo District",
    "Western Bay of Plenty District", "Tauranga City", "Rotorua District", "Whakatane District",
    "Masterton District", "Carterton District", "South Wairarapa District", "Tasman District", "Nelson City",
    "Marlborough District", "Kaikoura District", "Buller District", "Grey District", "Westland District",
    "Hurunui District", "Waimakariri District", "Christchurch City", "Selwyn District", "Ashburton District",
    "Timaru District", "Mackenzie District", "Waimate District", "Chatham Islands Territory", "Waitaki District",
    "Central Otago District", "Queenstown-Lakes District", "Dunedin City", "Clutha District",
    "Southland District", "Gore District", "Invercargill City", "Rodney Local Board Area",
    "Hibiscus and Bays Local Board Area", "Upper Harbour Local Board Area", "Kaipātiki Local Board Area",
    "Devonport-Takapuna Local Board Area", "Henderson-Massey Local Board Area",
    "Waitākere Ranges Local Board Area", "Aotea/Great Barrier Local Board Area", "Waiheke Local Board Area",
    "Kawerau District", "Ōpōtiki District", "Gisborne District", "Wairoa District", "Hastings District",
    "Napier City", "Central Hawke's Bay District", "New Plymouth District", "Stratford District",
    "South Taranaki District", "Ruapehu District", "Whanganui District", "Rangitikei District",
    "Manawatu District", "Palmerston North City", "Tararua District", "Horowhenua District",
    "Kapiti Coast District", "Porirua City", "Upper Hutt City", "Lower Hutt City", "Wellington City",
    "Waitematā Local Board Area", "Whau Local Board Area", "Albert-Eden Local Board Area",
    "Puketāpapa Local Board Area", "Ōrākei Local Board Area", "Maungakiekie-Tāmaki Local Board Area",
    "Howick Local Board Area", "Māngere-Ōtāhuhu Local Board Area", "Ōtara-Papatoetoe Local Board Area",
    "Manurewa Local Board Area", "Papakura Local Board Area", "Franklin Local Board Area",
    "Area Outside Territorial Authority"]


def main():
    rows = canada() + japan() + new_zealand()
    with OUT.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, restval="", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"{OUT.name}: {len(rows)} rows")


if __name__ == "__main__":
    main()
