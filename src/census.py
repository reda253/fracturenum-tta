"""Census, household, CEE and douar layers, plus the commune-level estimate of
internet use that validates the IVNC.

One row per commune, joined on the HCP ``code_commune`` stored as text. The
module reads the RGPH 2024 workbook published by the HCP and the two companion
workbooks (economic establishments, douars), and writes:

data/processed/census_communes.csv     features + flags, one row per commune
data/processed/internet_validation.csv provincial fit and leave-one-out errors
data/processed/ict_validation.csv      same diagnostics for mobile and computer
data/interim/douars_tta.csv            douars with their commune code
data/crosswalks/douars_communes.csv    Arabic commune name -> HCP code
data/crosswalks/douar_overrides.csv    six hand-checked douar -> commune pairs
data/crosswalks/hcp_internet_rates.csv hand-entered HCP rates (versioned input)

Internet use is not published at commune level. The estimate is built from the
regional cross-tables (age, education, urban/rural x sex) applied to each
commune's structure, combined on the logit scale and calibrated on the eight
provincial rates. The female/male split uses each sex's own age and education
structure. It is a validation target, never an index input. The same estimator
produces mobile-phone and computer ownership (context only, no index axis).
"""
from __future__ import annotations

import re
import sqlite3
import unicodedata
import urllib.request

import numpy as np
import pandas as pd
from scipy.optimize import brentq, linear_sum_assignment, minimize_scalar

from src import config
from src.utils import check_commune_table

# --- conventional signs (HCP "Signes_Conventionnels" sheet) ----------------
#   "…" n'ayant pas lieu de figurer   -> not applicable, structural missing
#   "." indisponible                  -> missing
#   "-" néant                         -> zero/empty, treated as missing in rates
MISSING_TOKENS = {"…", ".", "-", "", "nan", "none", "x"}

PROVINCE_AR = {
    "الحسيمة": "Al Hoceima",
    "العرائش": "Larache",
    "المضيق - الفنيدق": "M'diq-Fnideq",
    "تطوان": "Tétouan",
    "شفشاون": "Chefchaouen",
    "طنجة - أصيلة": "Tanger-Assilah",
    "فحص - انجرة": "Fahs-Anjra",
    "وزان": "Ouezzane",
}

AGE_BANDS = [
    "0-4 ans", "5-9 ans", "10-14 ans", "15-19 ans", "20-24 ans", "25-29 ans",
    "30-34 ans", "35-39 ans", "40-44 ans", "45-49 ans", "50-54 ans", "55-59 ans",
    "60-64 ans", "65-69 ans", "70-74 ans", "75 ans ou plus",
]
EDU_LEVELS = [
    "Aucun niveau d'études", "Préscolaire", "Primaire",
    "Secondaire collégial", "Secondaire qualifiant", "Supérieur",
]

def _read_douar_overrides(path=None) -> dict:
    """``(province, arabic name) -> hcp code`` from the manual crosswalk.

    The six pairs whose Arabic names differ enough that similarity alone is not
    trustworthy live in ``data/crosswalks/douar_overrides.csv``, the same
    convention as M2 for ``osm_hcp_communes.csv`` (point 7.8.2).
    """
    path = path or config.DOUAR_OVERRIDES
    if not path.exists():
        return {}
    frame = pd.read_csv(path, dtype={"hcp_code": str})
    missing = {"province", "hcp_code", "name_ar"} - set(frame.columns)
    if missing:
        raise ValueError(f"{path.name}: missing columns {sorted(missing)}")
    return {
        (str(row.province).strip(), str(row.name_ar).strip()): str(row.hcp_code).strip()
        for row in frame.itertuples()
    }

GROUPED_DOUAR = "دوار مجمع"
DISPERSED_DOUARS = {"دوار مجزأ", "دوار مشتت"}

# coverage below this share of the commune population is flagged ``low_sample``
LOW_SAMPLE_COVERAGE = 90.0

# quality columns allowed to be missing for the 17 urban communes
STRUCTURAL_MISSING = {
    "dist_paved_road_km",
    "n_douars",
    "pop_per_douar_mean",
    "dispersed_douar_pop_pct",
    "douar_pop_coverage_pct",
    "douar_match_rate_pct",
}


# --- small helpers ---------------------------------------------------------
def _slug(value) -> str:
    """Lower-case accent-free key used to match spreadsheet headers."""
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return ""
    text = str(value)
    for apostrophe in ("’", "‘", "´", "`"):
        text = text.replace(apostrophe, "'")
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", text.lower())).strip()


def _norm_ar(value) -> str:
    """Arabic key: no diacritics, unified alef/ya/ta, no spaces or article."""
    text = str(value)
    text = re.sub(r"[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed\u0640]", "", text)
    for old, new in (
        ("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ٱ", "ا"),
        ("ة", "ه"), ("ى", "ي"), ("ئ", "ي"), ("ؤ", "و"),
        ("ڭ", "ك"), ("گ", "ك"), ("ڤ", "ف"),
    ):
        text = text.replace(old, new)
    text = re.sub(r"[^\u0621-\u064a]", "", text)
    return text[2:] if text.startswith("ال") else text


def _to_float(value) -> float:
    """Spreadsheet cell -> float. HCP missing signs become NaN, never zero."""
    if value is None:
        return float("nan")
    if isinstance(value, (int, float, np.integer, np.floating)):
        return float("nan") if pd.isna(value) else float(value)
    text = str(value).strip()
    if text.lower() in MISSING_TOKENS:
        return float("nan")
    text = (
        text.replace("\u00a0", "").replace("\u202f", "").replace(" ", "")
        .replace(",", ".").replace("%", "")
    )
    try:
        return float(text)
    except ValueError:
        return float("nan")


def _code(value) -> str:
    """HCP geographic code as text (the workbook stores it as a number)."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    if isinstance(value, (float, np.floating)):
        value = int(value)
    return re.sub(r"\s+", "", str(value))


def _logit(p):
    p = np.clip(np.asarray(p, dtype="float64") / 100.0, 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


def _expit(z):
    return 100.0 / (1.0 + np.exp(-np.asarray(z, dtype="float64")))


# --- download --------------------------------------------------------------
def download(force: bool = False) -> None:
    """Fetch the four HCP sources if they are not on disk yet."""
    sources = (
        (config.CENSUS_XLSX, config.POP_XLSX_URL),
        (config.CEE_XLSX, config.CEE_XLSX_URL),
        (config.DOUARS_XLSX, config.DOUARS_XLSX_URL),
        (config.REGIONAL_NOTE_PDF, config.REGIONAL_NOTE_URL),
    )
    for path, url in sources:
        if path.exists() and not force:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        print(f"downloading {url}")
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(request, timeout=240) as src, path.open("wb") as dst:
            dst.write(src.read())
        print(f"  -> {path} ({path.stat().st_size / 1e6:.1f} MB)")


# --- spreadsheet headers ---------------------------------------------------
def _region_block(df: pd.DataFrame, label_col: int = 1):
    """The Tanger-Tetouan-Al Hoceima block, from its region row to the next one."""
    labels = df[label_col].fillna("").astype(str).str.strip()
    start = next(
        (i for i, value in enumerate(labels) if value.startswith("Région de Tanger")),
        None,
    )
    if start is None:
        raise ValueError("region 'Région de Tanger...' not found")
    end = next(
        (i for i in range(start + 1, len(df)) if labels[i].startswith("Région")),
        len(df),
    )
    return df.iloc[start:end], labels.iloc[start:end]


def _header(df: pd.DataFrame, levels: int) -> pd.DataFrame:
    """Forward-filled header levels, slugged, indexed by column position."""
    head = df.iloc[:levels].T.copy()
    head.columns = ["sex", "group", "sub"][-levels:]
    for level in head.columns:
        head[level] = head[level].ffill()
    return head.apply(lambda column: column.map(_slug))


def _pick(head: pd.DataFrame, group: str | None = None, sub: str | None = None,
          sex: str | None = None, exact: bool = False) -> int:
    """Column position matching the header, raising unless it is unique."""
    mask = pd.Series(True, index=head.index)
    if sex is not None:
        mask &= head["sex"] == _slug(f"Sexe : {sex}")
    if group is not None:
        target = _slug(group)
        mask &= (head["group"] == target) if exact else head["group"].str.contains(
            target, regex=False
        )
    if sub is not None:
        mask &= head["sub"] == _slug(sub)
    if int(mask.sum()) != 1:
        raise KeyError(
            f"header lookup is not unique: group={group!r} sub={sub!r} "
            f"sex={sex!r} -> {int(mask.sum())} matches"
        )
    return int(head.index[mask][0])


def _age_columns(head: pd.DataFrame, sex: str) -> dict[str, int]:
    cols = {}
    for band in AGE_BANDS:
        cols[band] = _pick(head, group="Âge quinquennal (%)", sub=band, sex=sex)
    return cols


AGE_GROUPS = ["age_5_14", "age_15_24", "age_25_34", "age_35_49", "age_50p"]
AGE_RATE_LABELS = ["5-14", "15-24", "25-34", "35-49", "50+"]
EDU_GROUPS = ["edu_none", "edu_preschool", "edu_primary",
              "edu_secondary_1", "edu_secondary_2", "edu_higher"]
EDU_LEVEL_NAMES = ["Aucun niveau d'études", "Préscolaire", "Primaire",
                   "Secondaire collégial", "Secondaire qualifiant", "Supérieur"]
EDU_RATE_LABELS = ["aucun", "prescolaire", "primaire", "secondaire_collegial",
                   "secondaire_qualifiant", "superieur"]


def _age_groups(band: dict[str, float]) -> dict[str, float]:
    """Collapse the five-year bands into the five groups used by the HCP tables."""
    return {
        "age_5_14": band["5-9 ans"] + band["10-14 ans"],
        "age_15_24": band["15-19 ans"] + band["20-24 ans"],
        "age_25_34": band["25-29 ans"] + band["30-34 ans"],
        "age_35_49": band["35-39 ans"] + band["40-44 ans"] + band["45-49 ans"],
        "age_50p": sum(band[name] for name in AGE_BANDS[10:]),
    }


# --- population sheet ------------------------------------------------------
def read_population(path=None) -> pd.DataFrame:
    """Census indicators of the 146 communes, one row per ``code_commune``."""
    df = pd.read_excel(path or config.CENSUS_XLSX, sheet_name="Population", header=None)
    block, _ = _region_block(df, label_col=1)
    head = _header(df, 3)

    ens, mal, fem = "Ensemble", "Masculin", "Féminin"
    ages = {sex: _age_columns(head, sex) for sex in (ens, mal, fem)}
    for sex, cols in ages.items():
        if len(cols) != len(AGE_BANDS):
            raise ValueError(f"age bands incomplete for {sex}")

    edu_all = {
        sex: {
            band: _pick(
                head, group="Niveau d'études dans l'enseignement général (%)",
                sub=band, sex=sex,
            )
            for band in EDU_LEVELS
        }
        for sex in (ens, mal, fem)
    }
    edu = edu_all[ens]
    illit10 = _pick(head, group="Taux d'analphabétisme des 10 ans", sex=ens)
    illit10_f = _pick(head, group="Taux d'analphabétisme des 10 ans", sex=fem)
    illit10_m = _pick(head, group="Taux d'analphabétisme des 10 ans", sex=mal)
    french = _pick(head, group="Langues lues et écrites par les alphabètes",
                   sub="Français", sex=ens)
    pct_male = _pick(head, group="Sexe (%)", sub="Masculin", sex=ens)
    pct_female = _pick(head, group="Sexe (%)", sub="Féminin", sex=ens)
    school = _pick(head, group="Taux de scolarisation des 6-11 ans", sex=ens)
    handicap = _pick(head, group="Taux de prévalence du handicap", sex=ens)
    activity = _pick(head, group="Taux d'activité des 15 ans", sex=ens)
    activity_f = _pick(head, group="Taux d'activité des 15 ans", sex=fem)
    unemp = _pick(head, group="Taux de chômage", sex=ens)
    unemp_f = _pick(head, group="Taux de chômage", sex=fem)
    unemp_m = _pick(head, group="Taux de chômage", sex=mal)
    family_aid = _pick(head, group="Statut professionnel des actifs occupés",
                       sub="Aide familial", sex=ens)
    pop_legale = _pick(head, group="Population légale", sex=ens)

    rows = []
    for idx in block.index:
        label = str(block.at[idx, 1]).strip()
        if not label.startswith("Commune"):
            continue
        value = lambda col: _to_float(block.at[idx, col])
        band = {name: value(col) for name, col in ages[ens].items()}
        education = {name: value(col) for name, col in edu.items()}

        age_sum = sum(band.values())
        edu_sum = sum(education.values())
        if not np.isfinite(age_sum) or abs(age_sum - 100) > 0.5:
            raise ValueError(f"{label}: age bands sum to {age_sum}")
        if not np.isfinite(edu_sum) or abs(edu_sum - 100) > 0.5:
            raise ValueError(f"{label}: education levels sum to {edu_sum}")

        # structure of each sex separately: the internet estimate needs it to
        # build the gender gap from composition rather than from one shift
        by_sex = {}
        for sex, suffix in ((fem, "f"), (mal, "m")):
            sex_band = {name: value(col) for name, col in ages[sex].items()}
            sex_edu = {name: value(col) for name, col in edu_all[sex].items()}
            if abs(sum(sex_band.values()) - 100) > 0.5:
                raise ValueError(f"{label}: {sex} age bands do not sum to 100")
            if abs(sum(sex_edu.values()) - 100) > 0.5:
                raise ValueError(f"{label}: {sex} education levels do not sum to 100")
            sex_groups = _age_groups(sex_band)
            for group in AGE_GROUPS:
                by_sex[f"{group}_{suffix}"] = sex_groups[group]
            for group, name in zip(EDU_GROUPS, EDU_LEVEL_NAMES):
                by_sex[f"{group}_{suffix}"] = sex_edu[name]

        groups = _age_groups(band)
        education_block = {
            group: education[name] for group, name in zip(EDU_GROUPS, EDU_LEVEL_NAMES)
        }

        rows.append(
            {
                "code_commune": _code(block.at[idx, 0]),
                "name_hcp": label,
                "pop_legale": value(pop_legale),
                "pct_male": value(pct_male),
                "pct_female": value(pct_female),
                **groups,
                "pop_15_29": band["15-19 ans"] + band["20-24 ans"] + band["25-29 ans"],
                "pop_60p": sum(band[b] for b in AGE_BANDS[12:]),
                "illiteracy_10p_pct": value(illit10),
                "illiteracy_10p_f_pct": value(illit10_f),
                "illiteracy_10p_m_pct": value(illit10_m),
                **education_block,
                **by_sex,
                "reads_french_literate_pct": value(french),
                "schooling_6_11_pct": value(school),
                "disability_pct": value(handicap),
                "activity_pct": value(activity),
                "activity_f_pct": value(activity_f),
                "unemployment_pct": value(unemp),
                "unemployment_f_pct": value(unemp_f),
                "unemployment_m_pct": value(unemp_m),
                "family_aid_pct": value(family_aid),
            }
        )

    out = pd.DataFrame(rows)
    if len(out) != config.N_COMMUNES:
        raise ValueError(f"population sheet: {len(out)} communes, expected {config.N_COMMUNES}")
    if out["code_commune"].duplicated().any():
        raise ValueError("population sheet: duplicated commune codes")
    return out


# --- household sheet -------------------------------------------------------
def read_households(path=None) -> pd.DataFrame:
    """Housing and equipment indicators (Ménages sheet), one row per commune."""
    df = pd.read_excel(path or config.CENSUS_XLSX, sheet_name="Ménages", header=None)
    block, _ = _region_block(df, label_col=1)
    head = _header(df, 2)

    households = _pick(head, group="Ménages", sub="Ménages population", exact=True)
    hh_size = _pick(head, group="Taille moyenne des ménages", sub="Taille moyenne", exact=True)
    precarious = _pick(head, group="Type de logement (%)",
                      sub="Maison sommaire / Bidonville", exact=True)
    rural_housing = _pick(head, group="Type de logement (%)", sub="Logement rural", exact=True)
    electricity = _pick(head, group="Disponibilité des éléments essentiels",
                        sub="Électricité")
    water = _pick(head, group="Disponibilité des éléments essentiels", sub="Eau courante")
    sewer = _pick(head, group="Mode d'évacuation des eaux usées",
                  sub="Réseau public d'assainissement")
    wood = _pick(head, group="Combustible de cuisson", sub="Bois énergie")
    distance = _pick(head, group="Distance moyenne des logements")

    rows = []
    for idx in block.index:
        label = str(block.at[idx, 1]).strip()
        if not label.startswith("Commune"):
            continue
        rows.append(
            {
                "code_commune": _code(block.at[idx, 0]),
                "households_2024": _to_float(block.at[idx, households]),
                "hh_size": _to_float(block.at[idx, hh_size]),
                "precarious_housing_pct": _to_float(block.at[idx, precarious]),
                "rural_housing_pct": _to_float(block.at[idx, rural_housing]),
                "electricity_pct": _to_float(block.at[idx, electricity]),
                "running_water_pct": _to_float(block.at[idx, water]),
                "public_sewer_pct": _to_float(block.at[idx, sewer]),
                "wood_fuel_pct": _to_float(block.at[idx, wood]),
                "dist_paved_road_km": _to_float(block.at[idx, distance]),
            }
        )

    out = pd.DataFrame(rows)
    if len(out) != config.N_COMMUNES:
        raise ValueError(f"household sheet: {len(out)} communes")
    return out


# --- economic establishments (CEE) ----------------------------------------
def _cee_code(row: pd.Series) -> str:
    """Rebuild the HCP commune code from the CEE code columns.

    ``01.051.01.01`` -> region 1, province 051, cercle 01, commune 01
    -> ``10510101``. Tanger's four arrondissements resolve to ``1511010``.
    """
    try:
        reg, pro, cer, com = (int(float(row[col])) for col in (0, 1, 2, 4))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"CEE: malformed code row {row[:6].tolist()}") from exc
    return f"{reg:d}{pro:03d}{cer:02d}{com:02d}"


def read_cee(codes: set[str], path=None) -> pd.DataFrame:
    """Number of economic establishments per commune, from the CEE workbook."""
    df = pd.read_excel(path or config.CEE_XLSX, sheet_name="CEE", header=None)
    labels = df[6].fillna("").astype(str).str.strip()
    start = next(
        (i for i, value in enumerate(labels) if value.startswith("Région") and "Tanger" in value),
        None,
    )
    if start is None:
        raise ValueError("CEE: region row not found")
    end = next(
        (i for i in range(start + 1, len(df)) if labels[i].startswith("Région")),
        len(df),
    )

    rows = []
    for idx in range(start, end):
        label = labels[idx]
        if not label.startswith(("Municipalité:", "Commune Rurale:", "Arrondissement:")):
            continue
        code = _cee_code(df.loc[idx][[0, 1, 2, 4]])
        if code not in codes:
            if code[:7] not in codes:
                raise ValueError(f"CEE: code {code} ({label}) is not in the reference table")
            code = code[:7]
        rows.append({"code_commune": code, "establishments": _to_float(df.at[idx, 7])})

    out = (
        pd.DataFrame(rows)
        .groupby("code_commune", as_index=False)["establishments"]
        .sum()
    )
    if len(out) != config.N_COMMUNES:
        raise ValueError(f"CEE: {len(out)} communes after merging Tanger, expected 146")
    total = int(round(out["establishments"].sum()))
    if total != 145_036:
        raise ValueError(f"CEE: {total} establishments, expected 145,036")
    return out


# --- douars ---------------------------------------------------------------
def _douar_crosswalk(douars: pd.DataFrame, ref: pd.DataFrame) -> pd.DataFrame:
    """Arabic commune name -> HCP code, one-to-one inside each province."""
    rural = ref.loc[_is_rural(ref), ["code_commune", "name_fr", "name_ar", "province"]]
    overrides = _read_douar_overrides()

    pairs = []
    for province, group in douars.groupby("province"):
        names = sorted(group["commune_ar"].unique())
        candidates = rural.loc[rural["province"] == province].reset_index(drop=True)
        if len(names) != len(candidates):
            raise ValueError(
                f"{province}: {len(names)} douar communes vs {len(candidates)} rural communes"
            )

        assigned: dict[str, str] = {}
        for name in names:
            manual = overrides.get((province, name))
            if manual:
                if manual not in set(candidates["code_commune"]):
                    raise ValueError(f"{province}: override {manual} is not a rural commune")
                assigned[name] = manual
        used = set(assigned.values())
        remaining_names = [name for name in names if name not in assigned]
        remaining = candidates[~candidates["code_commune"].isin(used)]

        matrix = np.array(
            [
                [
                    100.0 * _ratio(_norm_ar(name), _norm_ar(row.name_ar))
                    for _, row in remaining.iterrows()
                ]
                for name in remaining_names
            ]
        )
        rows_idx, cols_idx = linear_sum_assignment(-matrix)
        for i, j in zip(rows_idx, cols_idx):
            assigned[remaining_names[i]] = remaining.iloc[j]["code_commune"]

        if len(assigned) != len(names) or len(set(assigned.values())) != len(names):
            raise ValueError(f"{province}: douar matching is not one-to-one")

        for name in names:
            code = assigned[name]
            arabic = candidates.loc[candidates["code_commune"] == code, "name_ar"].iloc[0]
            pairs.append(
                {
                    "province": province,
                    "douar_commune": name,
                    "hcp_code": code,
                    "name_fr": candidates.loc[candidates["code_commune"] == code, "name_fr"].iloc[0],
                    "score": round(100.0 * _ratio(_norm_ar(name), _norm_ar(arabic)), 1),
                    "method": "manual" if (province, name) in overrides else "auto",
                }
            )

    out = pd.DataFrame(pairs).sort_values(["province", "name_fr"]).reset_index(drop=True)
    if len(out) != 129:
        raise ValueError(f"douar crosswalk: {len(out)} rows, expected 129 rural communes")
    return out


def _is_rural(ref: pd.DataFrame) -> pd.Series:
    """Robust boolean for ``is_urban`` read from a CSV or a GeoDataFrame."""
    urban = ref["is_urban"]
    if urban.dtype == bool:
        return ~urban
    return ~urban.astype(str).str.lower().isin(["true", "1", "1.0"])


def _ratio(a: str, b: str) -> float:
    """Difflib similarity, kept local to avoid a hard dependency on rapidfuzz."""
    from difflib import SequenceMatcher

    return SequenceMatcher(None, a, b).ratio()


def build_douars(ref: pd.DataFrame, path=None):
    """Douar table, per-commune dispersion features and the name crosswalk."""
    df = pd.read_excel(path or config.DOUARS_XLSX, sheet_name=0, header=None)
    data = df.iloc[4:].copy()
    data = data[pd.to_numeric(data[8], errors="coerce").notna()].copy()
    data["province"] = data[2].astype(str).str.strip().map(PROVINCE_AR)
    data["commune_ar"] = data[4].astype(str).str.strip()
    if data["province"].isna().any():
        unknown = data.loc[data["province"].isna(), 2].unique().tolist()
        raise ValueError(f"unknown douar provinces: {unknown}")

    if config.DOUARS_XWALK.exists():
        crosswalk = pd.read_csv(config.DOUARS_XWALK, dtype={"hcp_code": str})
    else:
        crosswalk = _douar_crosswalk(data, ref)
        config.DOUARS_XWALK.parent.mkdir(parents=True, exist_ok=True)
        crosswalk.to_csv(config.DOUARS_XWALK, index=False)

    lookup = dict(zip(zip(crosswalk["province"], crosswalk["douar_commune"]),
                      crosswalk["hcp_code"]))
    data["code_commune"] = [
        lookup.get((province, name)) for province, name in zip(data["province"], data["commune_ar"])
    ]
    if data["code_commune"].isna().any():
        raise ValueError("some douars could not be attached to a commune")

    data["code_douar"] = data[0].map(_code)
    data["douar"] = data[6].astype(str).str.strip()
    data["douar_type"] = data[7].astype(str).str.strip()
    data["households"] = pd.to_numeric(data[8], errors="coerce")
    data["population"] = pd.to_numeric(data[9], errors="coerce")
    data["pop_under15_pct"] = pd.to_numeric(data[14], errors="coerce")
    data["pop_15_59_pct"] = pd.to_numeric(data[15], errors="coerce")
    data["pop_60p_pct"] = pd.to_numeric(data[16], errors="coerce")
    data["pop_15plus"] = pd.to_numeric(data[18], errors="coerce")

    table = data[
        ["code_douar", "code_commune", "province", "commune_ar", "douar", "douar_type",
         "households", "population", "pop_under15_pct", "pop_15_59_pct", "pop_60p_pct",
         "pop_15plus"]
    ].rename(columns={"commune_ar": "commune"})
    table = table.sort_values(["code_commune", "code_douar"]).reset_index(drop=True)

    data = data.assign(dispersed=data["douar_type"].isin(DISPERSED_DOUARS))
    grouped = data.groupby("code_commune")
    features = grouped.agg(
        n_douars=("douar", "size"),
        douar_pop=("population", "sum"),
        douar_pop_dispersed=("population", lambda s: s[data.loc[s.index, "dispersed"]].sum()),
    ).reset_index()
    features["pop_per_douar_mean"] = features["douar_pop"] / features["n_douars"]

    out = ref[["code_commune", "pop_2024"]].merge(features, on="code_commune", how="left")
    # numerator and denominator come from the same source and the same coverage:
    # the population of the douars actually listed for the commune -- point 7.2
    out["dispersed_douar_pop_pct"] = (
        100 * out["douar_pop_dispersed"] / out["douar_pop"].where(out["douar_pop"] > 0)
    )
    out["douar_pop_coverage_pct"] = (
        100 * out["douar_pop"] / out["pop_2024"].where(out["pop_2024"] > 0)
    )
    out["douar_match_rate_pct"] = np.where(out["n_douars"].notna(), 100.0, np.nan)
    out = out[
        ["code_commune", "n_douars", "pop_per_douar_mean", "dispersed_douar_pop_pct",
         "douar_pop_coverage_pct", "douar_match_rate_pct"]
    ]
    out["n_douars"] = out["n_douars"].astype("Int64")
    return table, out, crosswalk


# --- small-area estimates ---------------------------------------------------
# One entry per indicator: the regional total, the three composition dimensions
# and the provincial target. Adding an indicator is a matter of adding rows to
# ``hcp_internet_rates.csv`` and one entry here.
_RATE_SPECS = {
    "internet": {
        "total": config.INTERNET_REGION_PCT,
        "age": "age",
        "education": "niveau_etudes",
        "milieu": "milieu_sexe",
        "province": "province",
        "output": "internet_use_est_pct",
    },
    "mobile": {
        "total": config.MOBILE_REGION_PCT,
        "age": "mobile_age",
        "education": "mobile_niveau_etudes",
        "milieu": "mobile_milieu_sexe",
        "province": "mobile_province",
        "output": "mobile_own_est_pct",
    },
    "ordinateur": {
        "total": config.COMPUTER_REGION_PCT,
        "age": "ordinateur_age",
        "education": "ordinateur_niveau_etudes",
        "milieu": "ordinateur_milieu_sexe",
        "province": "ordinateur_province",
        "output": "computer_own_est_pct",
    },
}


def read_internet_rates(path=None) -> dict:
    """Hand-entered HCP rates (note p. 24-25 and 49-50), checked on load."""
    rates = pd.read_csv(path or config.INTERNET_RATES)
    required = {"dimension", "category", "scope", "rate_pct"}
    if not required <= set(rates.columns):
        raise ValueError(f"{config.INTERNET_RATES.name}: missing columns")
    lookup = {}
    for dimension, group in rates.groupby("dimension"):
        lookup[dimension] = dict(zip(group["category"], group["rate_pct"]))

    for indicator, spec in _RATE_SPECS.items():
        for key in ("age", "education", "milieu", "province"):
            if spec[key] not in lookup:
                raise ValueError(
                    f"{config.INTERNET_RATES.name}: dimension {spec[key]!r} missing"
                )
        missing = set(config.PROVINCE_POP) - set(lookup[spec["province"]])
        if missing:
            raise ValueError(f"{spec['province']} rates missing for {sorted(missing)}")
        weighted = sum(
            config.PROVINCE_POP[province] * lookup[spec["province"]][province]
            for province in config.PROVINCE_POP
        ) / config.POP_TOTAL_TTA
        if abs(weighted - spec["total"]) > 0.1:
            raise ValueError(
                f"{indicator}: provincial rates weight to {weighted:.2f}%, "
                f"expected {spec['total']}%: re-read Figures 16-18"
            )

    for category, expected in (
        ("ensemble_ensemble", config.INTERNET_REGION_PCT),
        ("ensemble_feminin", config.INTERNET_REGION_FEMALE_PCT),
        ("ensemble_masculin", config.INTERNET_REGION_MALE_PCT),
    ):
        if abs(lookup["milieu_sexe"][category] - expected) > 0.01:
            raise ValueError(
                f"{config.INTERNET_RATES.name}: {category} is "
                f"{lookup['milieu_sexe'][category]}, expected {expected}"
            )

    # the sex-specific tables drive the gender gap (point 7.1)
    for dimension, count in (
        ("age_sexe", 2 * len(AGE_GROUPS)),
        ("niveau_etudes_sexe", 2 * len(EDU_GROUPS)),
    ):
        if dimension not in lookup or len(lookup[dimension]) != count:
            raise ValueError(
                f"{config.INTERNET_RATES.name}: {dimension} needs {count} categories"
            )
    return lookup


def _compose(frame: pd.DataFrame, columns: list[str], rate_map: dict,
             labels: list[str]) -> pd.Series:
    """Population-weighted mean of a rate table applied to commune shares."""
    total = frame[columns].sum(axis=1)
    shares = frame[columns].div(total, axis=0)
    return sum(shares[column] * rate_map[label] for column, label in zip(columns, labels))


def _predictions(frame: pd.DataFrame, rates: dict, spec: dict,
                 sex_specific: bool = False) -> pd.DataFrame:
    """One prediction per dimension: age, education and urban/rural x sex."""
    age = rates[spec["age"]]
    edu = rates[spec["education"]]
    ms = rates[spec["milieu"]]

    out = pd.DataFrame(index=frame.index)
    out["p_age"] = _compose(frame, AGE_GROUPS, age, AGE_RATE_LABELS)
    out["p_edu"] = _compose(frame, EDU_GROUPS, edu, EDU_RATE_LABELS)

    sex_total = frame[["pct_male", "pct_female"]].sum(axis=1)
    share_m = frame["pct_male"] / sex_total
    share_f = frame["pct_female"] / sex_total
    urban = frame["pop_urban_pct"].clip(0, 100) / 100.0

    def milieu(sex: str) -> pd.Series:
        return urban * ms[f"urbain_{sex}"] + (1 - urban) * ms[f"rural_{sex}"]

    out["p_ms"] = share_m * milieu("masculin") + share_f * milieu("feminin")
    out["p_ms_f"] = milieu("feminin")
    out["p_ms_m"] = milieu("masculin")

    if sex_specific:
        # each sex gets its own age and education structure, so the gap comes
        # from composition rather than from one urban/rural shift (point 7.1)
        for sex, suffix in (("feminin", "f"), ("masculin", "m")):
            out[f"p_age_{suffix}"] = _compose(
                frame, [f"{c}_{suffix}" for c in AGE_GROUPS],
                rates["age_sexe"], [f"{label}_{sex}" for label in AGE_RATE_LABELS],
            )
            out[f"p_edu_{suffix}"] = _compose(
                frame, [f"{c}_{suffix}" for c in EDU_GROUPS],
                rates["niveau_etudes_sexe"],
                [f"{label}_{sex}" for label in EDU_RATE_LABELS],
            )
    return out


def _fit_weight(z_reg: float, dimensions: list[np.ndarray], target: np.ndarray,
                weights: np.ndarray) -> float:
    """The single overlap correction w, fitted on the observed provincial rates."""

    def loss(w: float) -> float:
        predicted = _expit(z_reg + w * sum(component - z_reg for component in dimensions))
        return float(np.sum(weights * (predicted - target) ** 2))

    return float(minimize_scalar(loss, bounds=(0.0, 2.0), method="bounded").x)


def _calibration_offset(z: np.ndarray, target: float, weights: np.ndarray) -> float:
    def gap(offset: float) -> float:
        return float(np.average(_expit(z + offset), weights=weights) - target)

    low, high = -6.0, 6.0
    if gap(low) * gap(high) > 0:
        raise ValueError("calibration offset has no sign change")
    return float(brentq(gap, low, high))


def _calibrate(frame: pd.DataFrame, z: np.ndarray, observed: dict,
               weights: np.ndarray) -> np.ndarray:
    """Shift each province by one constant so its weighted mean matches the HCP."""
    calibrated = np.empty_like(z)
    for province, index in frame.groupby("province").groups.items():
        mask = frame.index.get_indexer(index)
        offset = _calibration_offset(z[mask], observed[province], weights[mask])
        calibrated[mask] = _expit(z[mask] + offset)
    return calibrated


def _split_by_sex(frame: pd.DataFrame, pred: pd.DataFrame, calibrated: np.ndarray,
                  weight: float, z_reg: float):
    """Female and male estimates, keeping every commune total exact.

    The overlap correction ``weight`` is applied to each sex's own age and
    education structure instead of to a single urban/rural shift, so a commune
    where women are less educated gets a wider gap (point 7.1).
    """
    z_f = z_reg + weight * (
        (_logit(pred["p_age_f"]) - z_reg)
        + (_logit(pred["p_edu_f"]) - z_reg)
        + (_logit(pred["p_ms_f"]) - z_reg)
    )
    z_m = z_reg + weight * (
        (_logit(pred["p_age_m"]) - z_reg)
        + (_logit(pred["p_edu_m"]) - z_reg)
        + (_logit(pred["p_ms_m"]) - z_reg)
    )
    total = (frame["pct_male"] + frame["pct_female"]).to_numpy(dtype="float64")
    share_f = frame["pct_female"].to_numpy(dtype="float64") / total
    share_m = 1 - share_f

    female = np.empty_like(calibrated)
    male = np.empty_like(calibrated)
    for i in range(len(frame)):
        target_i = calibrated[i] / 100.0

        def gap(offset: float, zf=z_f[i], zm=z_m[i], sf=share_f[i], sm=share_m[i]):
            return (
                sf * (_expit(zf + offset) / 100.0)
                + sm * (_expit(zm + offset) / 100.0)
                - target_i
            )

        low, high = -3.0, 3.0
        while gap(low) * gap(high) > 0:
            low, high = low * 1.5, high * 1.5
            if high > 60:
                raise ValueError("sex calibration offset has no sign change")
        offset = brentq(gap, low, high)
        female[i] = _expit(z_f[i] + offset)
        male[i] = _expit(z_m[i] + offset)
    return female, male


def _estimate(frame: pd.DataFrame, rates: dict, indicator: str):
    """Fit ``w``, calibrate on the provinces, split by sex for internet use."""
    spec = _RATE_SPECS[indicator]
    sex_specific = indicator == "internet"
    pred = _predictions(frame, rates, spec, sex_specific=sex_specific)

    z_reg = float(_logit(spec["total"]))
    dimensions = [_logit(pred[c]) for c in ("p_age", "p_edu", "p_ms")]
    observed = rates[spec["province"]]
    target = np.array([observed[p] for p in frame["province"]])
    weights = frame["pop_2024"].to_numpy(dtype="float64")
    weight = _fit_weight(z_reg, dimensions, target, weights)

    z_combined = z_reg + weight * sum(component - z_reg for component in dimensions)
    fitted = _expit(z_combined)
    calibrated = _calibrate(frame, z_combined, observed, weights)

    out = frame.copy()
    out[spec["output"]] = np.round(calibrated, 2)
    if sex_specific:
        female, male = _split_by_sex(frame, pred, calibrated, weight, z_reg)
        out["internet_use_f_est_pct"] = np.round(female, 2)
        out["internet_use_m_est_pct"] = np.round(male, 2)
        out["internet_gender_gap_est_pts"] = np.round(female - male, 2)

    diagnostics = _rate_diagnostics(
        frame, observed, z_reg, dimensions, fitted, calibrated, spec["total"]
    )
    return out, diagnostics


def estimate_internet(frame: pd.DataFrame, rates: dict):
    """Small-area estimate of internet use, calibrated on the eight provinces."""
    return _estimate(frame, rates, "internet")


def estimate_ict(frame: pd.DataFrame, rates: dict):
    """Mobile-phone and computer ownership: same estimator, no index axis (B1)."""
    frame, mobile = _estimate(frame, rates, "mobile")
    frame, computer = _estimate(frame, rates, "ordinateur")
    mobile.insert(0, "indicator", "mobile")
    computer.insert(0, "indicator", "ordinateur")
    diagnostics = pd.concat([mobile, computer], ignore_index=True)
    return frame, diagnostics


def _rate_diagnostics(frame, observed, z_reg, dimensions, fitted, calibrated, total):
    """Provincial fit and leave-one-province-out error, for the report."""
    weights = frame["pop_2024"].to_numpy(dtype="float64")
    target = np.array([observed[p] for p in frame["province"]])

    rows = []
    for province in sorted(observed):
        mask = (frame["province"] == province).to_numpy()
        rows.append(
            {
                "province": province,
                "pop_2024": int(frame.loc[mask, "pop_2024"].sum()),
                "observed_pct": observed[province],
                "fitted_pct": round(
                    float(np.average(fitted[mask], weights=weights[mask])), 2
                ),
                "calibrated_pct": round(
                    float(np.average(calibrated[mask], weights=weights[mask])), 2
                ),
                "n_communes": int(mask.sum()),
            }
        )

    # leave-one-province-out: fit w on seven provinces, predict the held-out one
    for row in rows:
        train = (frame["province"] != row["province"]).to_numpy()
        w = _fit_weight(
            z_reg,
            [component[train] for component in dimensions],
            target[train],
            weights[train],
        )
        z_hold = z_reg + w * sum(
            component[~train] - z_reg for component in dimensions
        )
        prediction = float(np.average(_expit(z_hold), weights=weights[~train]))
        row["loo_predicted_pct"] = round(prediction, 2)
        row["loo_abs_error_pp"] = round(abs(prediction - row["observed_pct"]), 2)

    diagnostics = pd.DataFrame(rows)
    diagnostics.loc[len(diagnostics)] = {
        "province": "MAE (leave-one-province-out)",
        "pop_2024": config.POP_TOTAL_TTA,
        "observed_pct": total,
        "fitted_pct": np.nan,
        "calibrated_pct": np.nan,
        "n_communes": config.N_COMMUNES,
        "loo_predicted_pct": np.nan,
        "loo_abs_error_pp": round(float(diagnostics["loo_abs_error_pp"].mean()), 2),
    }
    return diagnostics


# --- assembly --------------------------------------------------------------
def read_reference() -> pd.DataFrame:
    """Reference table from M2: attributes of ``communes_ref.gpkg``.

    The GeoPackage carries the Arabic name needed by the douar crosswalk. The
    CSV written by ``make referential`` is the fallback (no Arabic name, and the
    douar matching then fails loudly).
    """
    gpkg = config.PROCESSED / "communes_ref.gpkg"
    if gpkg.exists():
        connection = sqlite3.connect(gpkg)
        try:
            tables = [
                row[0]
                for row in connection.execute(
                    "select name from sqlite_master where type='table'"
                )
            ]
            table = next((name for name in tables if "commune" in name), None)
            if table is None:
                raise ValueError(f"{gpkg.name}: no commune table")
            reference = pd.read_sql(
                "select code_commune, name_fr, name_ar, province, is_urban, "
                "pop_2024, pop_urban_pct from "
                f'"{table}"',
                connection,
            )
        finally:
            connection.close()
    else:
        reference = pd.read_csv(
            config.INTERIM / "hcp_communes_2024.csv",
            dtype={"code_commune": str, "province_code": str},
        )
        reference["name_ar"] = ""

    reference["code_commune"] = reference["code_commune"].astype(str)
    if len(reference) != config.N_COMMUNES:
        raise ValueError("run `make referential` first: reference table is incomplete")
    return reference


def build_census(ref: pd.DataFrame, population: pd.DataFrame, households: pd.DataFrame,
                 cee: pd.DataFrame, douars: pd.DataFrame) -> pd.DataFrame:
    """Merge every block on ``code_commune`` and derive the final indicators."""
    frame = ref[["code_commune", "name_fr", "province", "is_urban", "pop_2024",
                 "pop_urban_pct"]].copy()
    frame["code_commune"] = frame["code_commune"].astype(str)
    for block, name in ((population, "population"), (households, "households"),
                        (cee, "CEE"), (douars, "douars")):
        block = block.copy()
        block["code_commune"] = block["code_commune"].astype(str)
        frame = frame.merge(block, on="code_commune", how="left", validate="one_to_one")

    missing_codes = frame.loc[frame["pop_legale"].isna(), "code_commune"].tolist()
    if missing_codes:
        raise ValueError(f"communes missing from the population sheet: {missing_codes}")
    gap = (frame["pop_legale"] - frame["pop_2024"]).abs()
    if gap.max() > 0.5:
        raise ValueError(
            "population légale differs from the reference table for "
            f"{frame.loc[gap > 0.5, 'name_fr'].tolist()}"
        )

    frame["illiteracy_gender_gap_pts"] = (
        frame["illiteracy_10p_f_pct"] - frame["illiteracy_10p_m_pct"]
    )
    frame["pop_15_29_pct"] = frame["pop_15_29"]
    frame["pop_60p_pct"] = frame["pop_60p"]
    frame["no_schooling_pct"] = frame["edu_none"]
    frame["primary_or_less_pct"] = (
        frame["edu_none"] + frame["edu_preschool"] + frame["edu_primary"]
    )
    frame["higher_edu_pct"] = frame["edu_higher"]
    frame["reads_french_pct"] = (
        (100 - frame["illiteracy_10p_pct"]) * frame["reads_french_literate_pct"] / 100
    )
    frame["no_electricity_pct"] = 100 - frame["electricity_pct"]
    frame["no_running_water_pct"] = 100 - frame["running_water_pct"]
    frame["no_public_sewer_pct"] = 100 - frame["public_sewer_pct"]
    frame["establishments_per_1000"] = (
        frame["establishments"] / frame["pop_2024"] * 1000
    )

    # the HCP does not publish distance-to-paved-road for urban communes: the
    # source cell is empty and stays empty (no 0, no imputation) -- point 7.3
    frame["flag_dist_paved_road_km"] = np.where(
        frame["dist_paved_road_km"].notna(), "observed", "missing"
    )
    return frame


def _finalise(frame: pd.DataFrame) -> pd.DataFrame:
    """Select, round and flag the published columns."""
    features = [
        "pop_2024", "households_2024", "hh_size", "pop_15_29_pct",
        "illiteracy_10p_pct", "illiteracy_10p_f_pct", "illiteracy_10p_m_pct",
        "illiteracy_gender_gap_pts", "no_schooling_pct", "primary_or_less_pct",
        "higher_edu_pct", "reads_french_pct", "pop_60p_pct", "schooling_6_11_pct",
        "unemployment_pct", "unemployment_f_pct", "unemployment_m_pct",
        "activity_f_pct", "family_aid_pct", "disability_pct",
        "no_electricity_pct", "no_running_water_pct", "no_public_sewer_pct",
        "rural_housing_pct", "precarious_housing_pct", "wood_fuel_pct",
        "establishments_per_1000",
        "dist_paved_road_km", "n_douars", "pop_per_douar_mean",
        "dispersed_douar_pop_pct", "douar_pop_coverage_pct", "douar_match_rate_pct",
        "internet_use_est_pct", "internet_use_f_est_pct", "internet_use_m_est_pct",
        "internet_gender_gap_est_pts", "mobile_own_est_pct", "computer_own_est_pct",
    ]
    out = frame[["code_commune", "name_fr"] + features].copy()

    percent = [c for c in features if c.endswith(("_pct", "_pts", "_per_1000"))]
    out[percent] = out[percent].round(2)
    out[["pop_2024", "households_2024"]] = out[["pop_2024", "households_2024"]].round(0)
    out["pop_2024"] = out["pop_2024"].astype(int)
    out["households_2024"] = out["households_2024"].astype(int)
    out["hh_size"] = out["hh_size"].round(2)
    out["pop_per_douar_mean"] = out["pop_per_douar_mean"].round(1)
    out["dist_paved_road_km"] = out["dist_paved_road_km"].round(3)

    flags = {}
    for column in features:
        if column.startswith(("internet_", "mobile_", "computer_")):
            continue
        if column in out.columns:
            flags[f"flag_{column}"] = np.where(out[column].isna(), "missing", "observed")
    flags["flag_dist_paved_road_km"] = frame["flag_dist_paved_road_km"].to_numpy()
    flags["flag_internet_use"] = "estimated"
    flags["flag_ict_own"] = "estimated"
    # the douar features rest on a partial coverage in 20 communes: flag it so
    # that downstream layers can down-weight them -- point 7.2
    low_sample = out["douar_pop_coverage_pct"] < LOW_SAMPLE_COVERAGE
    for column in ("n_douars", "pop_per_douar_mean", "dispersed_douar_pop_pct",
                   "douar_pop_coverage_pct"):
        flags[f"flag_{column}"] = np.where(
            out[column].isna(), "missing",
            np.where(low_sample, "low_sample", "observed"),
        )
    flags["flag_douar_match_rate_pct"] = np.where(
        out["douar_match_rate_pct"].isna(), "missing", "observed"
    )

    result = pd.concat([out, pd.DataFrame(flags, index=out.index)], axis=1)
    return result.sort_values("code_commune").reset_index(drop=True)


def _save(frame: pd.DataFrame, codes: set[str]) -> None:
    """Run the shared checks, allowing the documented structural missing values."""
    errors = check_commune_table(frame, codes=codes)
    heavy = errors.pop("nan_over_10pct", {}) or {}
    unexpected = {k: v for k, v in heavy.items() if k not in STRUCTURAL_MISSING}
    if unexpected:
        errors["nan_over_10pct"] = unexpected
    if errors:
        raise ValueError(f"census_communes.csv failed its checks: {errors}")
    config.PROCESSED.mkdir(parents=True, exist_ok=True)
    frame.to_csv(config.CENSUS_OUT, index=False)


def main() -> None:
    download()
    reference = read_reference()

    population = read_population()
    households = read_households()
    cee = read_cee(set(reference["code_commune"]))

    douar_table, douar_features, crosswalk = build_douars(reference)
    config.INTERIM.mkdir(parents=True, exist_ok=True)
    douar_table.to_csv(config.DOUARS_OUT, index=False)

    frame = build_census(reference, population, households, cee, douar_features)
    rates = read_internet_rates()
    frame, diagnostics = estimate_internet(frame, rates)
    frame, ict_diagnostics = estimate_ict(frame, rates)
    result = _finalise(frame)
    _save(result, set(reference["code_commune"]))
    diagnostics.to_csv(config.INTERNET_VALIDATION, index=False)
    ict_diagnostics.to_csv(config.ICT_VALIDATION, index=False)

    print(f"rows            {len(result)}")
    print(f"population      {int(result['pop_2024'].sum()):,}")
    print(f"households      {int(result['households_2024'].sum()):,}")
    print(f"establishments  {int(cee['establishments'].sum()):,}")
    print(f"douars          {len(douar_table):,} in {int(crosswalk.shape[0])} rural communes "
          f"({int((crosswalk['method'] == 'manual').sum())} manual pairs)")
    print(f"internet        region {float(np.average(result['internet_use_est_pct'], weights=result['pop_2024'])):.2f}% "
          f"(observed {config.INTERNET_REGION_PCT}%)")
    print(f"MAE (LOO)       {diagnostics['loo_abs_error_pp'].iloc[-1]:.2f} pp")
    print(f"mobile          region {float(np.average(result['mobile_own_est_pct'], weights=result['pop_2024'])):.2f}% "
          f"(observed {config.MOBILE_REGION_PCT}%)")
    print(f"computer        region {float(np.average(result['computer_own_est_pct'], weights=result['pop_2024'])):.2f}% "
          f"(observed {config.COMPUTER_REGION_PCT}%)")
    print(f"gender gap      {float(np.average(result['internet_gender_gap_est_pts'], weights=result['pop_2024'])):.2f} pts "
          f"(observed {config.INTERNET_REGION_FEMALE_PCT - config.INTERNET_REGION_MALE_PCT:.1f})")
    print(f"wrote {config.CENSUS_OUT}")
    print(f"wrote {config.DOUARS_OUT}")
    print(f"wrote {config.INTERNET_VALIDATION}")
    print(f"wrote {config.ICT_VALIDATION}")


if __name__ == "__main__":
    main()
