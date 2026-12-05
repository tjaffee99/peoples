# United Arab Emirates (ARE) — notes (national targets only, Tier 4)

No federal nationality data. `national_targets.csv`: Emiratis 15.0% from emirate statistics
(Abu Dhabi 2016, Dubai 2016, Sharjah census 2015, Ras Al Khaimah 2012, Fujairah 2016; Ajman and
Umm Al Quwain missing) via GLMM table 7126; 85% non-Emiratis → `unk.foreign_unspecified`.
This replaces the old Tier 4 result (100% Emirati). Upgrade: emirate-level model_regions with these
figures, and a nationality mix from UN DESA migrant stock (blocked from here) labelled modelled.

- D-064: Indians and Pakistanis are placeholders (overrides), split by region in
  taxonomy/overlays/convert_gulf_diaspora.csv; the cited national mixes are in diaspora_ind_national.json and
  diaspora_pak_national.json.
