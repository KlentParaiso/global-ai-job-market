"""
Shared cleaning rules for Phase 2 (imported by 03_clean_nextgig.py and 06_validate.py).

Every rule here is a plain, documented function or keyword list - no machine learning.
Each rule is described in reports/phase2_cleaning_report.md (section "Cleaning decisions").

Guiding principles
------------------
* Raw files are never changed. Cleaned values go into new *_clean columns; the original
  value is kept next to it as *_raw so every change can be checked.
* A value is corrected only when the data itself contains evidence (e.g. a pay unit that
  contradicts the amount, a US state code in the country field confirmed by coordinates).
* Missing values are never filled with guesses. Missing salary amounts, currencies and
  pay periods stay missing.
"""

from __future__ import annotations

import json
import re
import unicodedata

import pandas as pd
import pycountry

# The Hugging Face snapshot was published on 2026-06-06 (repo last modified 23:49 UTC).
# A posting cannot have been posted after the snapshot was published.
SNAPSHOT_DATE = pd.Timestamp("2026-06-06")


# =============================================================================
# Text normalisation
# =============================================================================
_DASHES = dict.fromkeys(map(ord, "‐‑‒–—−"), "-")


def norm_text(value) -> str | None:
    """Unicode-normalise, turn special dashes into '-', collapse spaces, strip.
    Non-breaking spaces become normal spaces (NFKC does this)."""
    if not isinstance(value, str):
        return None
    s = unicodedata.normalize("NFKC", value).translate(_DASHES)
    s = re.sub(r"\s+", " ", s).strip()
    return s or None


def parse_json_list(value) -> tuple[list[str] | None, str]:
    """List columns are stored as JSON text like '["Python", "SQL"]'.
    Returns (list, status). 161 rows hold plain comma-separated text instead of JSON;
    those are split on commas (status 'repaired_comma_split')."""
    if not isinstance(value, str) or not value.strip():
        return None, "missing"
    try:
        parsed = json.loads(value)
        if isinstance(parsed, list):
            return [str(x) for x in parsed], "json"
        return None, "invalid"
    except json.JSONDecodeError:
        if value.strip().startswith("["):
            return None, "invalid"
        return [p for p in value.split(",")], "repaired_comma_split"


# =============================================================================
# Countries
# =============================================================================
US_STATES = set(
    "AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH "
    "NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC".split()
)
US_STATE_NAMES = {
    s.name.lower() for s in pycountry.subdivisions.get(country_code="US")
}
CA_PROVINCES = set("AB BC MB NB NL NS NT NU ON PE QC SK YT".split())

COUNTRY_ALIASES = {
    "usa": "USA", "us": "USA", "u.s.": "USA", "u.s.a.": "USA", "united states": "USA",
    "united states of america": "USA", "unitedstates": "USA", "continental united states": "USA",
    "america": "USA",
    "uk": "GBR", "gb": "GBR", "united kingdom": "GBR", "england": "GBR", "scotland": "GBR",
    "wales": "GBR", "northern ireland": "GBR", "great britain": "GBR",
    "uae": "ARE", "south korea": "KOR", "korea": "KOR", "republic of korea": "KOR",
    "russia": "RUS", "vietnam": "VNM", "turkey": "TUR", "turkiye": "TUR", "türkiye": "TUR",
    "czech republic": "CZE", "czechia": "CZE", "hong kong": "HKG", "taiwan": "TWN",
    "deutschland": "DEU", "méxico": "MEX", "mexico": "MEX", "españa": "ESP", "brasil": "BRA",
    "the netherlands": "NLD", "holland": "NLD", "nederland": "NLD", "the philippines": "PHL",
    "ivory coast": "CIV", "côte d'ivoire": "CIV", "macau": "MAC", "laos": "LAO",
    "bolivia": "BOL", "venezuela": "VEN", "iran": "IRN", "syria": "SYR", "tanzania": "TZA",
    "moldova": "MDA", "palestine": "PSE", "kosovo": "XKX",
}


def text_to_iso3(value) -> tuple[str | None, str]:
    """Map one country text value to ISO-3.
    Returns (iso3, kind) where kind is:
      'name'       - a full country name or alias (unambiguous)
      'iso_code'   - an ISO-2/3 code that is NOT also a US state code
      'ambiguous'  - a 2-letter code that is both a country and a US state (CA, IN, DE, GA ...)
      'us_state'   - a US state code/name that is not a country code (FL, TX, Florida ...)
      'unmapped' / 'missing'"""
    s = norm_text(value)
    if not s:
        return None, "missing"
    key = s.lower()
    if key in COUNTRY_ALIASES:
        return COUNTRY_ALIASES[key], "name"
    m = re.fullmatch(r"([A-Za-z]{2})\s+\d{5}(?:-\d{4})?", s)  # "NC 27614" = state + ZIP code
    if m and m.group(1).upper() in US_STATES:
        return "USA", "us_state"
    if len(s) == 2:
        up = s.upper()
        c = pycountry.countries.get(alpha_2=up)
        if up in US_STATES:
            return (c.alpha_3 if c else "USA"), ("ambiguous" if c else "us_state")
        return (c.alpha_3, "iso_code") if c else (None, "unmapped")
    if len(s) == 3 and s.isalpha() and s.isupper():
        c = pycountry.countries.get(alpha_3=s)
        return (c.alpha_3, "iso_code") if c else (None, "unmapped")
    try:
        # Country names are checked before US state names: in this file "Georgia" in the
        # country field means the country (Tbilisi, Batumi), not the US state.
        return pycountry.countries.lookup(s).alpha_3, "name"
    except LookupError:
        pass
    if key in US_STATE_NAMES:
        return "USA", "us_state"
    return None, "unmapped"


def iso2_to_iso3(code) -> str | None:
    if not isinstance(code, str):
        return None
    if code == "XK":
        return "XKX"
    c = pycountry.countries.get(alpha_2=code)
    return c.alpha_3 if c else None


def iso3_to_name(code) -> str | None:
    if not isinstance(code, str):
        return None
    if code == "XKX":
        return "Kosovo"
    c = pycountry.countries.get(alpha_3=code)
    if not c:
        return None
    return getattr(c, "common_name", None) or c.name


_REMOTE_WORD = re.compile(r"\(?\bremote\b\)?", re.I)
# Locations that name no single country
REGION_ONLY = re.compile(
    r"(remote|anywhere|worldwide|global|international|multiple locations|north america|south america"
    r"|latin america|latam|europe|emea|apac|asia|asia pacific|americas|middle east|africa|nordics?|dach)",
    re.I,
)


def location_tokens(loc) -> list[str]:
    """Split a location on commas. The word 'Remote' is removed from each part
    ('Remote - OH' -> 'OH', 'Remote-US' -> 'US', 'WI-REMOTE' -> 'WI')."""
    s = norm_text(loc)
    if not s:
        return []
    out = []
    for t in s.split(","):
        t = _REMOTE_WORD.sub(" ", t).strip(" -:()/|")
        if t:
            out.append(t)
    return out


def resolve_country(country_raw, location_resolved, geo_iso3) -> tuple[str | None, str]:
    """Decide the posting country. Returns (iso3, source).

    Order of evidence:
    1. The country field, when it is a full name or an unambiguous code.
    2. If the country field is a code that is also a US state code (CA, IN, DE, GA, PA, VA ...),
       the geocoded coordinates decide (e.g. 'VA' near Richmond -> USA, 'IN' near Bengaluru -> India).
       Without coordinates, the other location tokens decide (a Canadian province -> Canada;
       a US state elsewhere in the string -> USA); otherwise the country field is left unresolved.
    3. A US state code/name in the country field (FL, TX, Florida) -> USA.
    4. Country field missing/unmapped: location_resolved tokens read from right to left
       (e.g. "Gyeonggi-do, Korea, Republic of" -> Korea), then coordinates.
    Coordinates are passed in only when they are not a known bad default point.
    """
    geo_iso3 = geo_iso3 if isinstance(geo_iso3, str) else None  # NaN -> None
    iso, kind = text_to_iso3(country_raw)
    if kind in ("name", "iso_code"):
        return iso, "country_field"
    if kind == "ambiguous":
        # Only two answers are possible: the country with that code, or the USA.
        # Coordinates pointing anywhere else are a geocoding error and are ignored.
        if geo_iso3 in (iso, "USA"):
            return geo_iso3, "country_field_code_disambiguated_by_coordinates"
        toks = [t.upper() for t in location_tokens(location_resolved)]
        if any(t in CA_PROVINCES for t in toks[:-1]):
            return "CAN", "country_field_code_disambiguated_by_location_text"
        if any(t in US_STATES for t in toks[:-1]):
            return "USA", "country_field_code_disambiguated_by_location_text"
        return None, "unresolved_ambiguous_code"
    if kind == "us_state":
        return "USA", "country_field_us_state"
    loc = norm_text(location_resolved) or ""
    if loc and REGION_ONLY.fullmatch(_REMOTE_WORD.sub(" ", loc).strip(" -:()/|,") or "remote"):
        return None, "unresolved_remote_or_region_only"
    toks = location_tokens(location_resolved)
    for i, tok in enumerate(reversed(toks)):
        iso2, kind2 = text_to_iso3(tok)
        # the last token may be a code or a state; earlier tokens must be full country names
        if kind2 == "name" or (i == 0 and kind2 in ("iso_code", "us_state")):
            return iso2, "location_resolved"
    if geo_iso3:
        return geo_iso3, "coordinates"
    return None, "unresolved"


# =============================================================================
# Simple categorical fields
# =============================================================================
def clean_work_model(value) -> str | None:
    s = norm_text(value)
    if not s:
        return None
    k = s.lower().replace("_", "-").replace(" ", "-")
    if k in {"on-site", "onsite", "on-site-only", "in-office", "office"}:
        return "On-site"
    if k == "hybrid":
        return "Hybrid"
    if k == "remote":
        return "Remote"
    return None


# "Remote"/"Hybrid" written as a label in the title or location, e.g. "Nurse (Remote)",
# "Remote - Data Entry", "Analyst | Hybrid". Excludes job content such as "Remote Sensing".
_REMOTE_LABEL = re.compile(
    r"(?:^|[(\[\-|,/]\s*)(?:fully\s+|100%\s+)?remote(?:\s+(?:position|role|opportunity|work|us|usa))?\s*(?:$|[)\]\-|,/])"
    r"|work\s+from\s+home|\bwfh\b",
    re.I,
)
_REMOTE_CONTENT = re.compile(r"remote\s+(sensing|monitoring|patient|pilot|operat|access|site)", re.I)
_HYBRID_LABEL = re.compile(r"(?:^|[(\[\-|,/]\s*)hybrid\s*(?:$|[)\]\-|,/])", re.I)


def work_model_from_text(*texts) -> str | None:
    for t in texts:
        s = norm_text(t)
        if not s:
            continue
        if _REMOTE_LABEL.search(s) and not _REMOTE_CONTENT.search(s):
            return "Remote"
        if _HYBRID_LABEL.search(s):
            return "Hybrid"
    return None


EMPLOYMENT_TOKENS = [
    (re.compile(r"intern|student|apprentice|trainee", re.I), "Internship"),
    (re.compile(r"contract|freelance|independent|consultant", re.I), "Contract/Freelance"),
    (re.compile(r"temp|seasonal|casual|per ?diem|prn", re.I), "Temporary/Seasonal"),
    (re.compile(r"^part|part[- ]?time", re.I), "Part-time"),
    (re.compile(r"^full|full[- ]?time|fulltime", re.I), "Full-time"),
]


def clean_employment_type(value) -> str | None:
    """One category per posting. Contract/Internship/Temporary describe the *type* of
    contract and take priority over hours ('Full-time Contract' -> Contract/Freelance).
    'Full-time|Part-time' -> 'Full-time or Part-time'. Truncated 'Full-' -> Full-time."""
    s = norm_text(value)
    if not s or s.strip(". ") == "":
        return None
    parts = [p for p in re.split(r"[|,;/]| to ", s) if p.strip()]
    found = set()
    for p in parts:
        for pat, label in EMPLOYMENT_TOKENS:
            if pat.search(p.strip()):
                found.add(label)
                break
    if not found:
        return "Other"
    for label in ("Internship", "Contract/Freelance", "Temporary/Seasonal"):
        if label in found:
            others = found - {label, "Full-time", "Part-time"}
            return label if not others else "Multiple types"
    if found == {"Full-time", "Part-time"}:
        return "Full-time or Part-time"
    return found.pop()


LEVEL_ORDER = ["Intern", "Entry", "Mid", "Senior", "Lead/Staff/Principal", "Manager/Director", "Executive"]
LEVEL_MAP = {
    "intern": "Intern", "internship": "Intern",
    "entry": "Entry", "entry level": "Entry", "entry-level": "Entry", "junior": "Entry",
    "graduate": "Entry", "associate": "Entry",
    "mid": "Mid", "mid-level": "Mid", "mid level": "Mid", "intermediate": "Mid",
    "professional": "Mid", "experienced": "Mid",
    "senior": "Senior", "senior associate": "Senior", "sr": "Senior",
    "lead": "Lead/Staff/Principal", "staff": "Lead/Staff/Principal",
    "principal": "Lead/Staff/Principal", "expert": "Lead/Staff/Principal",
    "manager": "Manager/Director", "senior manager": "Manager/Director",
    "director": "Manager/Director", "senior director": "Manager/Director",
    "vp": "Executive", "vice president": "Executive", "executive": "Executive",
    "c-level": "Executive", "head": "Manager/Director",
}


def clean_level(value) -> str | None:
    s = norm_text(value)
    if not s or "|" in s:  # multi-level strings ("Intern|Entry|...|Executive") say nothing
        return None
    return LEVEL_MAP.get(s.lower())


# Seniority stated in the title. 'Staff' is excluded ("Staff Nurse" is not a level).
TITLE_LEVEL = [
    (re.compile(r"\bintern(ship)?\b|\bco-?op\b|\bapprentice\b", re.I), "Intern"),
    (re.compile(r"\b(vice president|vp|svp|evp|chief|cxo|c[a-z]o)\b", re.I), "Executive"),
    (re.compile(r"\b(director|head of)\b", re.I), "Manager/Director"),
    (re.compile(r"\bprincipal\b|\blead\b(?![- ]gen)", re.I), "Lead/Staff/Principal"),
    (re.compile(r"\b(senior|sr\.?)\b", re.I), "Senior"),
    (re.compile(r"\b(junior|jr\.?|entry[- ]level|graduate)\b", re.I), "Entry"),
]


def level_from_title(title) -> str | None:
    s = norm_text(title)
    if not s:
        return None
    for pat, label in TITLE_LEVEL:
        if pat.search(s):
            return label
    return None


# Years of experience written in qualification text, e.g. "4+ years in payment processing".
_YEARS = re.compile(
    r"(?<![\d.])(\d{1,2})\s*(?:\+|plus)?\s*(?:(?:-|to)\s*(\d{1,2})\s*\+?\s*)?(?:years?|yrs?)\b", re.I
)
_NOT_EXPERIENCE = re.compile(
    r"years? of age|years? old|\bage\b|(?:last|past|within|over the)\s+\d+\s*(?:years?|yrs?)"
    r"|degree|college|university|coursework|education|warranty",
    re.I,
)


def years_from_qualifications(items: list[str] | None) -> int | None:
    """Highest *minimum* number of years mentioned across qualification lines.
    Lines about age ('18 years of age'), time windows ('in the last 5 years') or education
    ('2 years of college') are ignored, unless the line also says 'experience'.
    Values above 30 are ignored as implausible."""
    if not items:
        return None
    best = None
    for item in items:
        s = norm_text(item) or ""
        if _NOT_EXPERIENCE.search(s) and "experience" not in s.lower():
            continue
        if re.search(r"years? of age|years? old", s, re.I):
            continue
        for m in _YEARS.finditer(s):
            v = int(m.group(1))
            if 0 <= v <= 30:
                best = v if best is None else max(best, v)
    return best


def years_band(v) -> str | None:
    if v is None or pd.isna(v):
        return None
    v = float(v)
    if v < 2:
        return "0-1 years"
    if v < 5:
        return "2-4 years"
    if v < 10:
        return "5-9 years"
    return "10+ years"


EDU_ORDER = ["No formal requirement", "High school", "Vocational/Certificate", "Associate", "Bachelor", "Master", "Doctorate"]
EDU_PATTERNS = [
    ("High school", re.compile(r"high ?school|\bged\b|secondary|hsd|\bhs diploma|\bgcse|a-levels?|\bbac\b(?!\s*\+)", re.I)),
    ("Vocational/Certificate", re.compile(r"vocational|\bcap\b|\bbep\b|trade school|apprenticeship|certificate program|\bnvq\b", re.I)),
    ("Associate", re.compile(r"associate'?s?(?: degree)?\b(?! director)|\baa\b|\bbac\s*\+\s*2\b|\badn\b|2-year degree|two-year degree", re.I)),
    ("Bachelor", re.compile(r"\bbsn\b|\bbac\s*\+\s*[34]\b|15 years (of )?full[- ]time education|\b(any )?graduation\b|bachelor|\bba\b|\bbs\b|\bbsc\b|\bb\.?s\.?\b|\bb\.?a\.?\b|\bbtech\b|\bb\.?e\.?\b|undergraduate|4-year degree|four-year degree", re.I)),
    ("Master", re.compile(r"\bbac\s*\+\s*5\b|\bmsn\b|master|\bmba\b|\bms\b|\bmsc\b|\bm\.?s\.?\b|\bma\b|\bmtech\b|postgraduate", re.I)),
    ("Doctorate", re.compile(r"\bph\.?d|doctor|doctorate|\bmd\b|\bpharmd\b|\bdnp\b|\bjd\b|\bdds\b|\bdvm\b", re.I)),
]


def clean_education(value) -> str | None:
    """The LOWEST level mentioned (the minimum needed to apply).
    'Bachelor's or Master's' -> Bachelor. Unrecognised text -> 'Other'."""
    s = norm_text(value)
    if not s:
        return None
    if re.fullmatch(r"(none|no|n/a|not required|no degree required|no formal education.*)", s, re.I):
        return "No formal requirement"
    found = [label for label, pat in EDU_PATTERNS if pat.search(s)]
    if not found:
        return "Other"
    return min(found, key=EDU_ORDER.index)


def clean_bool(value, true_pat: str, false_pat: str) -> bool | None:
    s = norm_text(value)
    if not s:
        return None
    if re.search(false_pat, s, re.I):
        return False
    if re.search(true_pat, s, re.I):
        return True
    return None


RELOCATION_TRUE = r"^(true|yes)$|relocation (assistance |package |support )?(is )?(available|offered|provided)"
RELOCATION_FALSE = r"^(false|no|none|not (available|offered|provided))$|no relocation"
TRAVEL_TRUE = r"^(true|yes|occasional|frequent|required|regular|some|minimal|limited)\b|^\s*[1-9]\d?\s*%?$|^\s*[1-9]\d?\s*%"
TRAVEL_FALSE = r"^(false|no|none|not required|0\s*%?|no travel)$"

VISA_NO = (
    r"^(no|false|none|not available|not offered)$|no (new )?(h-?1b )?(visa )?sponsorship(?! required)"
    r"|not (able|provide|offer|available)|unable to sponsor|will not sponsor|cannot sponsor"
    r"|does not sponsor|citizenship required|must be (a )?(us )?citizen"
)
VISA_YES = r"^(yes|true|available)$|sponsorship (is )?(available|offered|provided)|will sponsor|h-?1b transfer"


def clean_visa(value) -> str | None:
    s = norm_text(value)
    if not s:
        return None
    if re.search(VISA_NO, s, re.I):
        return "No"
    if re.search(VISA_YES, s, re.I):
        return "Yes"
    return None  # region codes ("US", "WW"), "No sponsorship required" (ambiguous) etc.


def clean_salary_type(value) -> str | None:
    """Only real pay-type words are kept. Values that belong to other fields
    ('Full-time', 'Engineering', 'Retail' ...) become missing."""
    s = norm_text(value)
    if not s:
        return None
    k = s.lower()
    if re.search(r"commission", k):
        return "Commission-based"
    if re.search(r"hourly|per hour|wage", k):
        return "Hourly"
    if re.search(r"salar|annual", k):
        return "Salaried"
    if re.search(r"stipend", k):
        return "Stipend"
    if re.search(r"piece ?rate|per (visit|session|mile)", k):
        return "Per unit of work"
    return None


def clean_pay_frequency(value) -> str | None:
    s = norm_text(value)
    if not s:
        return None
    k = s.lower()
    for pat, label in [
        (r"bi-?weekly|every (two|2) weeks|fortnight", "Biweekly"),
        (r"semi-?monthly|twice (a|per) month", "Semi-monthly"),
        (r"weekly", "Weekly"),
        (r"monthly", "Monthly"),
        (r"daily|same[- ]day|instant pay", "Daily"),
    ]:
        if re.search(pat, k):
            return label
    return None


# =============================================================================
# Dates
# =============================================================================
_DATE_FORMATS = ["%m/%d/%Y", "%Y-%m-%d", "%m/%d/%y", "%m/%d/%Y %H:%M"]


def parse_date(value) -> tuple[pd.Timestamp | None, str]:
    """Returns (date, status). Status: ok / missing / placeholder / unparseable."""
    s = norm_text(value)
    if not s:
        return None, "missing"
    if s.upper() in {"MM/DD/YYYY", "YYYY-MM-DD", "DD/MM/YYYY"}:
        return None, "placeholder"
    for fmt in _DATE_FORMATS:
        try:
            return pd.Timestamp(pd.to_datetime(s, format=fmt)).normalize(), "ok"
        except (ValueError, TypeError):
            continue
    return None, "unparseable"


# =============================================================================
# Salary
# =============================================================================
UNIT_MAP = {
    "hour": "hour", "hourly": "hour", "hr": "hour", "per hour": "hour", "hours": "hour",
    "year": "year", "yearly": "year", "annual": "year", "annually": "year", "per annum": "year",
    "annum": "year", "yr": "year", "p.a.": "year", "per year": "year", "years": "year",
    "annuelle": "year", "jährlich": "year",
    "month": "month", "monthly": "month", "per month": "month", "months": "month",
    "week": "week", "weekly": "week", "per week": "week",
    "day": "day", "daily": "day", "per day": "day",
}


def clean_period(value) -> str | None:
    s = norm_text(value)
    if not s:
        return None
    return UNIT_MAP.get(s.lower(), "other")


def clean_currency(value) -> str | None:
    s = norm_text(value)
    if not s:
        return None
    s = s.upper()
    if s in {"US$", "USD$", "US DOLLAR", "US DOLLARS"}:
        s = "USD"
    return s if pycountry.currencies.get(alpha_3=s) else None


# Plausible US-dollar ranges used to detect mislabelled pay periods.
USD_HOURLY_RANGE = (7.25, 200.0)       # US federal minimum wage .. very high hourly rate
USD_ANNUAL_RANGE = (15_000.0, 1_000_000.0)


def in_range(v, rng) -> bool:
    return v is not None and not pd.isna(v) and rng[0] <= v <= rng[1]


def clean_salary_row(smin, smax, currency_raw, unit_raw) -> dict:
    """Clean one posting's salary. Amounts are never invented.

    Steps
    1. Zero or negative bounds -> missing ('0' means "not stated").
    2. min > max -> the two are swapped (flagged).
    3. Only USD is validated (decision 3). For USD rows:
       - labelled 'year' but both bounds look hourly (7.25-200)  -> period corrected to 'hour'
       - labelled 'hour' but both bounds look annual (15k-1M)     -> period corrected to 'year'
       - otherwise outside the plausible range for its period     -> 'usd_implausible'
       - missing period -> NOT inferred ('usd_missing_period')
    """
    out = {
        "salary_min_clean": None, "salary_max_clean": None, "salary_mid_clean": None,
        "salary_currency_clean": clean_currency(currency_raw),
        "salary_period_clean": clean_period(unit_raw),
        "salary_period_corrected": False, "salary_bounds_swapped": False,
        "salary_wide_range": False, "salary_status": None, "salary_issue": None,
    }
    issues = []
    lo = smin if (smin is not None and not pd.isna(smin)) else None
    hi = smax if (smax is not None and not pd.isna(smax)) else None
    if lo is not None and lo <= 0:
        lo = None
        issues.append("min_zero_or_negative")
    if hi is not None and hi <= 0:
        hi = None
        issues.append("max_zero_or_negative")
    if lo is not None and hi is not None and lo > hi:
        lo, hi = hi, lo
        out["salary_bounds_swapped"] = True
        issues.append("min_greater_than_max_swapped")
    out["salary_min_clean"], out["salary_max_clean"] = lo, hi
    if lo is None and hi is None:
        out["salary_status"] = "no_salary"
        out["salary_issue"] = ";".join(issues) or None
        return out
    if lo is not None and hi is not None:
        out["salary_mid_clean"] = (lo + hi) / 2
        out["salary_wide_range"] = hi / lo > 4

    cur, per = out["salary_currency_clean"], out["salary_period_clean"]
    if cur is None:
        status = "missing_or_invalid_currency"
    elif cur != "USD":
        status = "non_usd"
    elif per is None:
        status = "usd_missing_period"
    elif per not in ("year", "hour"):
        status = "usd_other_period"
    else:
        bounds = [b for b in (lo, hi) if b is not None]
        all_h = all(in_range(b, USD_HOURLY_RANGE) for b in bounds)
        all_a = all(in_range(b, USD_ANNUAL_RANGE) for b in bounds)
        if per == "year" and all_a:
            status = "valid_usd_annual"
        elif per == "hour" and all_h:
            status = "valid_usd_hourly"
        elif per == "year" and all_h:
            out["salary_period_clean"] = "hour"
            out["salary_period_corrected"] = True
            issues.append("period_year_corrected_to_hour")
            status = "valid_usd_hourly"
        elif per == "hour" and all_a:
            out["salary_period_clean"] = "year"
            out["salary_period_corrected"] = True
            issues.append("period_hour_corrected_to_year")
            status = "valid_usd_annual"
        else:
            status = "usd_implausible"
            if per == "hour" and any(b < USD_HOURLY_RANGE[0] for b in bounds):
                issues.append("hourly_below_us_federal_minimum")
            elif any(in_range(b, USD_HOURLY_RANGE) for b in bounds) and any(
                in_range(b, USD_ANNUAL_RANGE) for b in bounds
            ):
                issues.append("bounds_mix_hourly_and_annual_amounts")
            else:
                issues.append(f"outside_plausible_{per}ly_range")
    out["salary_status"] = status
    out["salary_issue"] = ";".join(issues) or None
    return out


# =============================================================================
# Skills
# =============================================================================
# Spelling variants merged into one skill. Keys and values are lowercase "skill keys".
SKILL_SYNONYMS = {
    "communication skills": "communication", "communications": "communication",
    "verbal communication": "communication", "written communication": "communication",
    "excellent communication": "communication",
    "customer service skills": "customer service", "customer-service": "customer service",
    "teamwork": "teamwork", "team work": "teamwork",
    "ms office": "microsoft office", "microsoft office suite": "microsoft office", "ms office suite": "microsoft office",
    "ms excel": "excel", "microsoft excel": "excel", "advanced excel": "excel",
    "ms word": "word", "microsoft word": "word",
    "powerbi": "power bi", "microsoft power bi": "power bi",
    "postgres": "postgresql", "js": "javascript", "ts": "typescript",
    "amazon web services": "aws", "amazon web services (aws)": "aws",
    "google cloud platform": "gcp", "google cloud": "gcp", "google cloud platform (gcp)": "gcp",
    "microsoft azure": "azure", "k8s": "kubernetes",
    "ml": "machine learning", "machine-learning": "machine learning",
    "deep-learning": "deep learning",
    "genai": "generative ai", "gen ai": "generative ai", "generative artificial intelligence": "generative ai",
    "llm": "llms", "large language models": "llms", "large language models (llms)": "llms",
    "large language model": "llms", "llms (large language models)": "llms",
    "natural language processing": "nlp", "natural language processing (nlp)": "nlp",
    "nlp (natural language processing)": "nlp",
    "ml ops": "mlops", "scikit learn": "scikit-learn", "sklearn": "scikit-learn",
    "retrieval-augmented generation": "rag", "retrieval augmented generation": "rag",
    "retrieval-augmented generation (rag)": "rag",
    "artificial intelligence": "ai", "artificial intelligence (ai)": "ai",
    "computer vision (cv)": "computer vision",
    "problem-solving": "problem solving", "problem solving skills": "problem solving",
    "time-management": "time management", "attention to detail": "attention to detail",
    "detail-oriented": "attention to detail", "detail oriented": "attention to detail",
}


def skill_key(raw) -> str | None:
    """Lowercase, Unicode-normalised, trimmed, with synonyms merged."""
    s = norm_text(raw)
    if not s:
        return None
    s = s.strip(" .;:-\"'").lower()
    s = re.sub(r"\s*/\s*", "/", s)
    if not s:
        return None
    return SKILL_SYNONYMS.get(s, s)


# =============================================================================
# AI classification (keyword rules, documented and validated by manual review)
# =============================================================================
# Skills used to BUILD or deploy AI systems.
# A bare "AI" / "Artificial Intelligence" skill is NOT here: it does not say whether the job
# builds AI or only works with it, so it counts as broad ('other_ai'), not core.
AI_BUILD = re.compile(
    r"machine[ -]?learning|deep[ -]?learning|\bml\b|ml ?ops|\bai/ml\b"
    r"|generative ai|\bgen ?ai\b|\bllms?\b|large language model|\bnlp\b|natural language processing"
    r"|computer vision|neural net|pytorch|tensorflow|keras|scikit|hugging ?face|langchain|llamaindex"
    r"|\brag\b|retrieval[- ]augmented|prompt engineering|reinforcement learning|vector database"
    r"|\bembeddings?\b|ai agents?|agentic|openai|vertex ai|sagemaker|azure (ai|ml|openai)"
    r"|speech recognition|core ml|model training|fine[- ]tuning|transformer models|\bbert\b|\bgpt\b",
    re.I,
)
# Skills about USING AI tools at work (not building AI)
AI_USE = re.compile(
    r"\bai\b.*(tools?|tooling|assisted|fluency|literacy|scribe|adoption|enablement|utili[sz]ation|productivity)"
    r"|chatgpt|copilot|\bai\b[- ]assisted|\bai\b[- ]powered tools",
    re.I,
)
# Any other skill naming AI (strategy, governance, ethics, security, integration ...)
AI_ANY = re.compile(r"\bai\b|artificial intelligence|\bgenai\b", re.I)

# AI/ML role titles (English plus a few common French/Spanish/German forms)
AI_TITLE = re.compile(
    r"\bai\b|artificial intelligence|machine learning|\bml\b|deep learning|\bllms?\b|\bgenerative\b"
    r"|\bgen ?ai\b|\bnlp\b|natural language|computer vision|ml ?ops|prompt engineer|\bai/ml\b"
    r"|intelligence artificielle|inteligencia artificial|künstliche intelligenz",
    re.I,
)
# Case-sensitive: "IA"/"KI" as standalone words (French/Spanish "IA", German "KI").
# Not after ", " so US state "Iowa" in "Des Moines, IA" is not matched.
AI_TITLE_CS = re.compile(r"(?<!, )\b(IA|KI)\b")
DS_TITLE = re.compile(r"data scien(?:ce|tist)|applied scientist", re.I)
AI_TEXT = re.compile(
    r"\bai\b|artificial intelligence|machine learning|\bllms?\b|\bgenerative ai\b|\bgenai\b", re.I
)


# Checked BEFORE the build list (fixes found in the manual review, round 1):
#   "LLM-assisted development", "LLM tooling", "GenAI tools" -> use, not build
#   "AI/ML awareness", "AI literacy"                          -> knowledge (other_ai), not build
AI_USE_FIRST = re.compile(r"\b(ai|llms?|genai|gen ai)\b[- ]?(assisted|tooling|tools?)\b", re.I)
AI_KNOWLEDGE = re.compile(r"awareness|literacy|fluency|familiarity", re.I)


def classify_skill(key) -> str | None:
    """'build', 'use', 'other_ai' or None for a normalised skill key."""
    if not key:
        return None
    is_ai = AI_BUILD.search(key) or AI_USE.search(key) or AI_ANY.search(key)
    if is_ai and AI_KNOWLEDGE.search(key):
        return "other_ai"
    if AI_USE_FIRST.search(key):
        return "use"
    if AI_BUILD.search(key):
        return "build"
    if AI_USE.search(key):
        return "use"
    if AI_ANY.search(key):
        return "other_ai"
    return None


def is_ai_title(title) -> bool:
    s = norm_text(title) or ""
    return bool(AI_TITLE.search(s) or AI_TITLE_CS.search(s))
