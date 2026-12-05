Inputs for scripts/make_us_diaspora_origins.py (D-054).

- eth_regions_2007.csv: CSA Ethiopia, 2007 Population and Housing Census, Country Level, Table 3.1
  (groups of at least 1 % of a region, percent of the region). Archived copy:
  https://web.archive.org/web/20171117005406/http://www.csa.gov.et:80/census-report/census-tables/category/301-census-tables.html?download=655:countrylevel
- gtm_municipios_2018.csv: INE Guatemala, XII Censo Nacional de Poblacion 2018, cuadro A5 (pueblos)
  and cuadro A6 (Maya population by linguistic community), municipio sheets, from datos.ine.gob.gt:
  https://datos.ine.gob.gt/dataset/78019333-d80b-45e8-b694-fb3b8d65e19e
  `total:maya` is the base of the `lang:` rows.
- gadm41_*_1_names.tsv: GADM 4.1 first-level ids and names (spaces removed), used to read the SCI
  region ids.
- lbn_cazas_voters_2022.csv: registered voters by caza and confession of the civil register, 2022
  final voter lists (3,967,507), counted from L'Orient Today's republication of the Ministry of
  Interior roll ("Registered Voters by District", R. Salame, May 2022,
  https://today.lorientlejour.com/article/1297803/data-and-statistics.html). Caza totals match the
  Directorate General of Civil Status (https://www.dgcs.gov.lb/arabic/statistics-map?y=2022).
  Voters register by family origin, not residence.
