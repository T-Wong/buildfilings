"""Live public government permit APIs + 5-County WA Assessor enrichment (King, Snohomish, Pierce, Kitsap, Clark).

Official free public endpoints (no API key required):
  - seattle          : City of Seattle Building Permits (data.seattle.gov/resource/76t5-zqzr.json)
  - seattle_landuse  : City of Seattle Master Use / Land Use Permits (data.seattle.gov/resource/ht3q-kdvx.json)
  - bellevue         : City of Bellevue Permits ArcGIS FeatureServer (owner + contractor + ADU fields)
  - kirkland         : City of Kirkland EnerGov Permits ArcGIS FeatureServer (Eastside building & ADU permits)
  - kent             : City of Kent BuildKent Development & Commercial Projects ArcGIS FeatureServer
  - tacoma           : City of Tacoma Accela Permits ArcGIS FeatureServer
  - pierce_county    : Pierce County PALS Building Permits (Gig Harbor, Puyallup, Spanaway, Graham, Bonney Lake)
  - snohomish_county : Snohomish County PDS Active Permits + Parcel Centroids GIS (Everett, Lynnwood, Bothell, Marysville)
  - kitsap_county    : Kitsap County DCD SmartGov Permits + Major Permits (Silverdale, Port Orchard, Poulsbo, Bremerton)
  - clark_county     : Clark County Building Permits + Taxlots GIS (Vancouver, Camas, Washougal, Ridgefield, Battle Ground)
  - king_county      : King County Assessor Parcel GIS (PIN + spatial enrichment)
  - pierce_parcels   : Pierce County Tax Parcels GIS (mailing address + value + exemption enrichment)
"""
from __future__ import annotations

import html
import json
import re
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone

USER_AGENT = "BuildFilings/2.0 (+https://t-wong.github.io/buildfilings)"
DEFAULT_TIMEOUT = 20

SEATTLE_ENDPOINT = "https://data.seattle.gov/resource/76t5-zqzr.json"
SEATTLE_LANDUSE_ENDPOINT = "https://data.seattle.gov/resource/ht3q-kdvx.json"
BELLEVUE_ENDPOINT = (
    "https://services1.arcgis.com/EYzEZbDhXZjURPbP/arcgis/rest/services/"
    "Bellevue_Permits/FeatureServer/0/query"
)
TACOMA_ENDPOINT = (
    "https://services3.arcgis.com/SCwJH1pD8WSn5T5y/arcgis/rest/services/"
    "Accela_Permit_Data_(Tacoma)_DEV/FeatureServer/0/query"
)
KIRKLAND_ENDPOINT = (
    "https://maps.kirklandwa.gov/appx/rest/services/"
    "StreetSmart_BRW_Energov_Ext/FeatureServer/0/query"
)
PIERCE_COUNTY_PERMITS_ENDPOINT = (
    "https://services2.arcgis.com/1UvBaQ5y1ubjUPmd/arcgis/rest/services/"
    "Permits_Pierce_County/FeatureServer/0/query"
)
KENT_ENDPOINT = (
    "https://services3.arcgis.com/AME2ELqJ7UG0JjrU/arcgis/rest/services/"
    "BK_BuildKentProjectsPublicView/FeatureServer/0/query"
)
KING_COUNTY_PARCEL_ENDPOINT = (
    "https://gismaps.kingcounty.gov/arcgis/rest/services/Property/"
    "KingCo_PropertyInfo/MapServer/2/query"
)
PIERCE_COUNTY_PARCEL_ENDPOINT = (
    "https://services2.arcgis.com/1UvBaQ5y1ubjUPmd/arcgis/rest/services/"
    "Tax_Parcels/FeatureServer/0/query"
)
SNOHOMISH_PERMITS_ENDPOINT = (
    "https://services6.arcgis.com/z6WYi9VRHfgwgtyW/arcgis/rest/services/"
    "Active_Permits/FeatureServer/0/query"
)
SNOHOMISH_PARCEL_ENDPOINT = (
    "https://services6.arcgis.com/z6WYi9VRHfgwgtyW/arcgis/rest/services/"
    "Parcel_Centroids/FeatureServer/0/query"
)
KITSAP_PERMITS_ENDPOINT = (
    "https://services6.arcgis.com/qt3UCV9x5kB4CwRA/arcgis/rest/services/"
    "Permit_Activity_DCD_Permits_view/FeatureServer/0/query"
)
KITSAP_MAJOR_PERMITS_ENDPOINT = (
    "https://services6.arcgis.com/qt3UCV9x5kB4CwRA/arcgis/rest/services/"
    "MajorPermitActivity2026_view/FeatureServer/0/query"
)
KITSAP_PARCEL_DETAILS_ENDPOINT = (
    "https://services6.arcgis.com/qt3UCV9x5kB4CwRA/arcgis/rest/services/"
    "ParcelDetails/FeatureServer/0/query"
)
KITSAP_PARCEL_ADDRESS_ENDPOINT = (
    "https://services6.arcgis.com/qt3UCV9x5kB4CwRA/arcgis/rest/services/"
    "Parcel_Address/FeatureServer/0/query"
)
CLARK_PERMITS_ENDPOINT = (
    "https://services2.arcgis.com/ylxwjFBdCPBzP16d/arcgis/rest/services/"
    "PermitsBuilding/FeatureServer/0/query"
)
CLARK_PARCEL_ENDPOINT = (
    "https://services2.arcgis.com/ylxwjFBdCPBzP16d/arcgis/rest/services/"
    "TaxlotsforPublicUse/FeatureServer/0/query"
)
WA_LI_CONTRACTOR_LOOKUP_ENDPOINT = "https://data.wa.gov/resource/m8qx-ubtq.json"
GENERIC_CONTRACTOR_VALUES = {
    "", "OWNER", "SELF", "HOMEOWNER", "TBD", "N/A", "NONE",
    "NO PRIMARY APPLICANT AVAILABLE", "APPLICANT", "UNKNOWN",
    "MBP CONTACT 2022 V2", "MBP CONTACT", "MBP DAILY BILLING CONTACT",
}
LEGAL_SUFFIX_RE = re.compile(
    r"\b(LLC|L\.L\.C\.|INC|INCORPORATED|CORP|CORPORATION|CO|COMPANY|LTD|LIMITED|LP|LLP|PLLC|PC|THE)\b",
    re.IGNORECASE,
)
BUSINESS_ENTITY_RE = re.compile(
    r"\b(LLC|L\.L\.C\.|INC|INCORPORATED|CORP|CORPORATION|CO|COMPANY|LTD|LIMITED|LP|LLP|PLLC|PC|"
    r"PROPERTIES|HOLDINGS|DEVELOPMENT|DEVELOPMENTS|BUILDERS|CONSTRUCTION|HOMES|GROUP|PARTNERS|"
    r"ENTERPRISES|ASSOCIATES|INVESTMENTS|VENTURES|CAPITAL|MANAGEMENT|REALTY|SERVICES|SYSTEMS|"
    r"ELECTRIC|ELECTRICAL|PLUMBING|MECHANICAL|HVAC|HEATING|COOLING|ROOFING|CONCRETE|PAVING|"
    r"PROTECTION|FIRE|SOLAR|CONTRACTING|REMODELING|RESTORATION|DESIGN|ARCHITECTS|ARCHITECTURE|"
    r"ENGINEERING|ENGINEERS|EXCAVATING|EXCAVATION|FRAMING|MASONRY|"
    r"STUDIOS|SOLUTIONS|CLINIC|CENTER|PLAZA|APARTMENTS|CONDO|HOA|ASSOCIATION|CHURCH)\b",
    re.IGNORECASE,
)

SOURCE_TO_COUNTY: dict[str, str] = {
    "seattle": "King",
    "seattle_landuse": "King",
    "bellevue": "King",
    "kirkland": "King",
    "kent": "King",
    "tacoma": "Pierce",
    "pierce_county": "Pierce",
    "snohomish_county": "Snohomish",
    "kitsap_county": "Kitsap",
    "clark_county": "Clark",
}

CITY_TO_COUNTY: dict[str, str] = {
    "seattle": "King", "bellevue": "King", "kirkland": "King", "kent": "King",
    "redmond": "King", "renton": "King", "shoreline": "King", "burien": "King",
    "auburn": "King", "federal way": "King", "issaquah": "King", "sammamish": "King",
    "mercer island": "King", "tukwila": "King", "woodinville": "King", "king county": "King",
    "tacoma": "Pierce", "gig harbor": "Pierce", "puyallup": "Pierce", "spanaway": "Pierce",
    "graham": "Pierce", "bonney lake": "Pierce", "buckley": "Pierce", "lakewood": "Pierce",
    "university place": "Pierce", "sumner": "Pierce", "orting": "Pierce", "pierce county": "Pierce",
    "everett": "Snohomish", "lynnwood": "Snohomish", "bothell": "Snohomish", "snohomish": "Snohomish",
    "marysville": "Snohomish", "edmonds": "Snohomish", "mukilteo": "Snohomish", "stanwood": "Snohomish",
    "monroe": "Snohomish", "arlington": "Snohomish", "lake stevens": "Snohomish", "mill creek": "Snohomish",
    "mountlake terrace": "Snohomish", "sultan": "Snohomish", "granite falls": "Snohomish", "snohomish county": "Snohomish",
    "silverdale": "Kitsap", "port orchard": "Kitsap", "poulsbo": "Kitsap", "kingston": "Kitsap",
    "bremerton": "Kitsap", "bainbridge island": "Kitsap", "central kitsap": "Kitsap", "kitsap county": "Kitsap",
    "vancouver": "Clark", "camas": "Clark", "washougal": "Clark", "ridgefield": "Clark",
    "battle ground": "Clark", "la center": "Clark", "yacolt": "Clark", "brush prairie": "Clark",
    "woodland": "Clark", "clark county": "Clark",
}


def infer_county(source: str = "", city: str = "") -> str:
    """Resolve Washington county name from permit source key or city name."""
    s = (source or "").strip().lower()
    if s in SOURCE_TO_COUNTY:
        return SOURCE_TO_COUNTY[s]
    c = (city or "").strip().lower()
    if c in CITY_TO_COUNTY:
        return CITY_TO_COUNTY[c]
    return ""


def is_business_entity(name: str) -> bool:
    """Return True when a name clearly identifies a business/corporate entity rather than an individual."""
    s = (name or "").strip()
    if len(s) < 3 or s.upper() in GENERIC_CONTRACTOR_VALUES:
        return False
    # Exclude personal family trusts that contain individual homeowner names (e.g. 'Smith, John TTEE ... Trust')
    if re.search(r"\b(TTEE|TRUSTEE|REVOCABLE|LIVING TRUST|FAMILY TRUST)\b", s, re.IGNORECASE):
        return False
    return bool(BUSINESS_ENTITY_RE.search(s))


TRAILING_CONTACT_AFTER_SUFFIX_RE = re.compile(
    r"^(.+?\b(?:L\.L\.C\.|LLC|INCORPORATED|INC\.?|CORPORATION|CORP\.?|LIMITED|LTD\.?|PLLC|LLP|LP|P\.C\.|PC))(?:\s*[-/,|]\s*|\s+).+$",
    re.IGNORECASE,
)


def filter_business_entity_name(name: str) -> str:
    """Keep business/corporate entity names and strip private individual names for public-records hygiene."""
    cleaned = _clean_text(str(name or ""), 90)
    if not is_business_entity(cleaned):
        return ""
    m = TRAILING_CONTACT_AFTER_SUFFIX_RE.match(cleaned)
    if m:
        cleaned = m.group(1).strip(" ,-/|")
    return cleaned
KC_OUT_FIELDS = "PIN,ADDR_FULL,ZIP5,POSTALCTYNAME,LOTSQFT,APPRLNDVAL,APPR_IMPR,KCA_ZONING,PREUSE_DESC"
PIERCE_OUT_FIELDS = (
    "TaxParcelNumber,Delivery_Address,City_State,Zipcode,Site_Address,"
    "Business_Name,Land_Acres,Land_Value,Improvement_Value,Landuse_Description,Exemption_Code"
)
SNOHOMISH_OUT_FIELDS = (
    "PARCEL_ID,SITUSLINE1,SITUSCITY,SITUSZIP,MKTTL,MKLND,MKIMP,"
    "GIS_SQ_FT,USECODE,OWNERNAME,TAXPRLINE1,TAXPRCITY,TAXPRSTATE,TAXPRZIP,XMPTDESCR"
)
CLARK_OUT_FIELDS = (
    "Prop_id,SitusAddrs,SitusCity,SitusZip1,MktTotVal,GISSqft,ZoneDesc,TaxStat,PropertyUseClass"
)

CLOSED_STATUSES = (
    "finaled", "completed", "expired", "canceled", "cancelled",
    "withdrawn", "void", "closed", "denied",
)

TRADE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "adu": (
        "adu", "dadu", "aadu", "accessory dwelling", "mother-in-law",
        "carriage house", "backyard cottage", "unit lot",
    ),
    "foundation": (
        "foundation", "footing", "footings", "stem wall", "underpinning",
        "retaining wall", "seismic retrofit", "shoring", "concrete slab",
        "slab on grade", "structural beam", "structural steel", "structural wall",
    ),
    "roof": ("roof", "reroof", "re-roof", "shingle", "standing seam", "tpo"),
    "hvac": (
        "hvac", "heat pump", "furnace", "air conditioning", "mechanical",
        "ductless", "mini-split", "mini split", "chiller", "boiler",
    ),
    "solar": ("solar", "photovoltaic", "pv array", "pv system", "battery storage"),
    "electrical": ("electrical", "panel upgrade", "panel change", "service panel", "200a", "ev charger", "service upgrade", "generator"),
    "plumbing": ("plumbing", "sewer", "side sewer", "water heater", "repipe", "septic"),
    "fence_deck": ("fence", "deck", "porch", "patio cover", "pergola", "gazebo"),
    "pool": ("pool", "spa", "hot tub"),
    "commercial_ti": (
        "tenant improvement", "tenant fit-out", "fit-out", "commercial",
        "retail", "restaurant", "office", "warehouse", "storefront",
    ),
    "new_build": ("new single", "new multifamily", "new residential", "new building", "new construction", "new home", "subdivide"),
    "remodel": ("remodel", "renovation", "addition", "alteration", "kitchen", "bathroom"),
}

PREFIX_KEEP_WORDS = {
    "PHASE", "BUILDING", "BLDG", "UNIT", "LOT", "SITE", "RESIDENTIAL", "COMMERCIAL",
    "REMODEL", "ADDITION", "NEW", "REPAIR", "INTERIOR", "EXTERIOR", "HVAC", "ADU",
    "DADU", "SOLAR", "ROOF", "ELECTRIC", "ELECTRICAL", "PLUMBING", "STRUCTURAL",
    "SCOPE", "NOTE", "WORK", "DEMO", "FIRE", "PERMIT", "STATION", "SUITE", "FLOOR",
    "LEVEL", "PROJECT", "PROPOSED", "EXISTING", "DETACHED", "ATTACHED", "SINGLE",
    "MULTI", "TOWNHOUSE", "DUPLEX", "GARAGE", "TENANT", "SHELL", "OFFICE", "RETAIL",
}


def strip_personal_prefix(text: str) -> str:
    """Remove leading homeowner surname prefixes like 'STENRETH: ...' or 'FASSIO-MEDINA - ...'."""
    raw = _clean_text(text, 380)
    if not raw:
        return ""
    # Pattern 1: "SURNAME: description..." or "LAST, FIRST: description..."
    m = re.match(r"^([A-Za-z][A-Za-z'\-,\s&]{1,36}):\s+(.+)$", raw)
    if m:
        prefix, rest = m.group(1).strip(), m.group(2).strip()
        words = [w.strip(",&") for w in prefix.split() if w.strip(",&")]
        if (
            rest
            and 1 <= len(words) <= 3
            and not is_business_entity(prefix)
            and not any(w.upper() in PREFIX_KEEP_WORDS for w in words)
        ):
            return rest
    # Pattern 2: "SURNAME - description..."
    if " - " in raw:
        prefix, rest = raw.split(" - ", 1)
        p_clean = prefix.strip()
        words = [w.strip(",&") for w in p_clean.split() if w.strip(",&")]
        if (
            rest.strip()
            and 1 <= len(words) <= 3
            and not is_business_entity(p_clean)
            and not any(w.upper() in PREFIX_KEEP_WORDS for w in words)
        ):
            return rest.strip()
    return raw


def _http_get_json(url: str, params: dict[str, str], timeout: int = DEFAULT_TIMEOUT):
    qs = urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
    req = urllib.request.Request(f"{url}?{qs}", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _parse_float(val) -> float:
    if val is None or val == "":
        return 0.0
    try:
        return float(str(val).replace(",", "").replace("$", "").strip())
    except ValueError:
        return 0.0


def _epoch_ms_to_iso(val) -> str:
    if val is None or val == "":
        return ""
    try:
        dt = datetime.fromtimestamp(int(val) / 1000.0, tz=timezone.utc)
        return dt.strftime("%Y-%m-%d")
    except (ValueError, TypeError, OSError):
        return ""


def _fmt_money(amount: float) -> str:
    return f"${amount:,.0f}" if amount > 0 else ""


def _clean_text(text: str, max_len: int = 420) -> str:
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if len(cleaned) > max_len:
        cleaned = cleaned[: max_len - 1].rstrip() + "…"
    return cleaned


def _norm_addr_key(addr: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (addr or "").lower())


def is_early_stage_status(status: str) -> bool:
    s = (status or "").strip().lower()
    if not s:
        return True
    if "application completed" in s:
        return True
    return not any(tok in s for tok in CLOSED_STATUSES)


def is_residential_record(p: dict) -> bool:
    blob = f"{p.get('permit_class','')} {p.get('present_use','')} {p.get('title','')}".lower()
    if any(k in blob for k in ("single family", "duplex", "residential", "adu", "dadu", "townhouse", "home", "unit lot")):
        return True
    if any(k in blob for k in ("commercial", "institutional", "industrial", "nonresidential", "non-residential", "parking")):
        return False
    return "commercial_ti" not in set(p.get("tags") or [])


NEGATED_SCOPE_RE = re.compile(
    r"\b(?:no|without|not\s+including|excludes?)\s+(?:new\s+)?"
    r"(?:plumbing|mechanical|hvac|electrical|roof(?:ing)?|structural|foundation|adu|dadu)"
    r"(?:\s*(?:,|/|or|and|&)\s*(?:plumbing|mechanical|hvac|electrical|roof(?:ing)?|structural|foundation|adu|dadu))*"
    r"|\bnon[-\s]?structural\b",
    re.IGNORECASE,
)


def classify_trade_tags(
    title: str = "",
    description: str = "",
    permit_type: str = "",
    valuation: float = 0.0,
    owner_builder: bool = False,
    is_adu: bool = False,
    extra_tags: tuple[str, ...] = (),
) -> list[str]:
    cleaned_desc = NEGATED_SCOPE_RE.sub(" ", description or "")
    cleaned_title = NEGATED_SCOPE_RE.sub(" ", title or "")
    blob = f" {cleaned_title} {cleaned_desc} {permit_type} ".lower()
    tags: list[str] = list(extra_tags)
    if is_adu and "adu" not in tags:
        tags.append("adu")
    for tag, keywords in TRADE_KEYWORDS.items():
        if tag in tags:
            continue
        for kw in keywords:
            if len(kw) <= 4 and kw.isalpha():
                if re.search(rf"\b{re.escape(kw)}\b", blob):
                    tags.append(tag)
                    break
            elif kw in blob:
                tags.append(tag)
                break
    if owner_builder and "owner_builder" not in tags:
        tags.append("owner_builder")
    if valuation >= 100_000:
        tags.append("high_value")
    elif valuation >= 25_000:
        tags.append("mid_value")
    return tags or ["general"]


def _google_maps_url(addr: str, city: str, zipcode: str = "") -> str:
    q = ", ".join(x for x in (addr.strip(), city.strip(), f"WA {zipcode[:5]}".strip() if zipcode else "WA") if x)
    return f"https://www.google.com/maps/search/?api=1&query={urllib.parse.quote_plus(q)}" if addr.strip() else ""


def _base_permit(**overrides) -> dict:
    rec = {
        "id": "", "source": "", "title": "", "filed": "", "status": "",
        "early_stage": True, "permit_class": "", "url": "", "summary": "",
        "address": "", "city": "", "county": "", "zip": "", "mailing_address": "",
        "absentee_owner": False, "tax_exempt": False,
        "latitude": None, "longitude": None, "parcel_number": "",
        "owner_name": "", "applicant_name": "", "contractor": "",
        "gc_phone": "", "gc_principal": "", "gc_license": "", "gc_license_status": "",
        "owner_builder": False, "valuation": 0.0, "valuation_unlisted": False,
        "assessed_value": 0.0,
        "lot_sqft": 0, "zoning": "", "present_use": "", "assessor_url": "",
        "maps_url": "", "tags": [], "lead_score": 0, "pitch_angle": "",
    }
    rec.update(overrides)
    if not rec["county"]:
        rec["county"] = infer_county(str(rec.get("source") or ""), str(rec.get("city") or ""))
    if not rec["maps_url"] and rec["address"]:
        rec["maps_url"] = _google_maps_url(rec["address"], rec["city"], rec["zip"])
    return rec


def normalize_seattle_record(raw: dict, *, source_key: str = "seattle", extra_tags: tuple[str, ...] = ()) -> dict | None:
    pnum = str(raw.get("permitnum") or "").strip()
    if not pnum:
        return None
    addr = _clean_text(str(raw.get("originaladdress1") or ""), 120)
    raw_zip = re.sub(r"\D", "", str(raw.get("originalzip") or ""))
    zipcode = raw_zip[:5] if len(raw_zip) >= 5 else _clean_text(str(raw.get("originalzip") or ""), 12)
    pdesc = _clean_text(str(raw.get("permittypedesc") or raw.get("permittypemapped") or "Building"), 80)
    pclass = _clean_text(str(raw.get("permitclass") or raw.get("permitclassmapped") or ""), 60)
    desc = _clean_text(str(raw.get("description") or ""), 380)
    contractor = _clean_text(str(raw.get("contractorcompanyname") or ""), 90)
    val = _parse_float(raw.get("estprojectcost"))
    applied = str(raw.get("applieddate") or raw.get("issueddate") or "")[:10]
    status = _clean_text(str(raw.get("statuscurrent") or ""), 60)
    lat = _parse_float(raw.get("latitude"))
    lon = _parse_float(raw.get("longitude"))
    link_obj = raw.get("link")
    url = ""
    if isinstance(link_obj, dict):
        url = str(link_obj.get("url") or "").strip()
    elif isinstance(link_obj, str):
        url = link_obj.strip()
    if not url:
        url = f"https://services.seattle.gov/portal/customize/LinkToRecord.aspx?altId={urllib.parse.quote(pnum)}"

    title = f"{pdesc} — {addr}" if addr else f"{pdesc} ({pnum})"
    tags = classify_trade_tags(
        title=title, description=desc, permit_type=f"{pclass} {pdesc}",
        valuation=val, extra_tags=extra_tags,
    )
    parts = []
    if val > 0:
        parts.append(f"Est. {_fmt_money(val)}")
    if contractor:
        parts.append(f"Contractor: {contractor}")
    if pclass:
        parts.append(pclass)
    if status:
        parts.append(f"Status: {status}")
    if applied:
        parts.append(f"Filed: {applied}")
    header = " | ".join(parts)
    summary = f"{header}. {desc}" if header and desc else (desc or header)

    return _base_permit(
        id=pnum, source=source_key, title=title, filed=applied, status=status,
        early_stage=is_early_stage_status(status), permit_class=pclass, url=url,
        summary=summary, address=addr, city="Seattle", zip=zipcode,
        mailing_address=f"{addr}, Seattle, WA {zipcode}".strip(", ") if addr else "",
        contractor=contractor, latitude=lat or None, longitude=lon or None, valuation=val, tags=tags,
    )


def _is_truthy(val) -> bool:
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return val > 0
    return str(val or "").strip().lower() in ("1", "y", "yes", "true")


def normalize_bellevue_record(attrs: dict) -> dict | None:
    pnum = str(attrs.get("PERMITNUMBER") or "").strip()
    if not pnum:
        return None
    addr = _clean_text(str(attrs.get("SITEADDRESS") or ""), 120)
    raw_zip = re.sub(r"\D", "", str(attrs.get("ZIPCODE") or ""))
    zipcode = raw_zip[:5] if len(raw_zip) >= 5 else _clean_text(str(attrs.get("ZIPCODE") or ""), 12)
    parcel = re.sub(r"\D", "", str(attrs.get("PARCELNUMBER") or ""))
    raw_owner = re.sub(r"\d{10}$", "", _clean_text(str(attrs.get("OWNER") or ""), 90)).strip()
    owner = filter_business_entity_name(raw_owner)
    applicant = filter_business_entity_name(str(attrs.get("APPLICANT") or ""))
    lot_sqft = int(_parse_float(attrs.get("LOTSIZE")))
    pdesc = _clean_text(str(attrs.get("PERMITTYPEDESCRIPTION") or attrs.get("PERMITTYPE") or "Permit"), 80)
    subtype = _clean_text(str(attrs.get("SUBTYPE") or ""), 60)
    desc = strip_personal_prefix(str(attrs.get("PROJECTDESCRIPTION") or attrs.get("PROJECTNAME") or ""))
    val = _parse_float(attrs.get("VALUATION"))
    applied = _epoch_ms_to_iso(attrs.get("APPLIEDDATE") or attrs.get("ISSUEDDATE"))
    status = _clean_text(str(attrs.get("PERMITSTATUS") or ""), 60)
    raw_contractor = _clean_text(str(attrs.get("CONTRACTOR") or ""), 80)
    scope_blob = f"{subtype} {pdesc} {desc}".lower()
    is_residential_building = (
        any(k in f"{subtype} {pdesc}".lower() for k in ("single family", "residential", "duplex", "adu", "townhouse"))
        and not any(
            k in scope_blob
            for k in (
                "nonresidential", "non-residential", "commercial", "government",
                "predevelopment", "preapplication", "pre-application", "shoreline",
                "row ", "right-of-way", "vegetation", "utility extension", "hotel",
                "apartment", "multifamily", "peer review", "clearing", "tree removal",
            )
        )
    )
    explicit_owner = raw_contractor.upper() in ("OWNER", "SELF", "HOMEOWNER")
    blank_contractor = raw_contractor.upper() in ("", "TBD", "N/A")
    owner_builder = is_residential_building and (explicit_owner or blank_contractor)
    contractor = "" if (explicit_owner or blank_contractor) else filter_business_entity_name(raw_contractor)
    is_adu = (
        _is_truthy(attrs.get("ADU"))
        or _parse_float(attrs.get("SQFOOTAGEADU")) > 0
        or _is_truthy(attrs.get("ADUIsDetached"))
    )
    url = str(attrs.get("MBPSTATUSSITE") or "").strip()
    if not url:
        url = f"https://permitsearch.mybuildingpermit.com/PermitDetails/{urllib.parse.quote(pnum)}/BELLEVUE"
    assessor_url = (
        f"https://blue.kingcounty.com/Assessor/eRealProperty/Detail.aspx?ParcelNbr={parcel}"
        if len(parcel) == 10 else ""
    )

    title = f"{pdesc} — {addr}" if addr else f"{pdesc} ({pnum})"
    tags = classify_trade_tags(
        title=title, description=desc, permit_type=f"{subtype} {pdesc}",
        valuation=val, owner_builder=owner_builder, is_adu=is_adu,
    )
    parts = []
    if val > 0:
        parts.append(f"Est. {_fmt_money(val)}")
    if owner_builder:
        parts.append("OWNER-BUILDER")
    elif contractor:
        parts.append(f"Contractor: {contractor}")
    if owner:
        parts.append(f"Owner: {owner}")
    if subtype:
        parts.append(subtype)
    if status:
        parts.append(f"Status: {status}")
    if applied:
        parts.append(f"Filed: {applied}")
    header = " | ".join(parts)
    summary = f"{header}. {desc}" if header and desc else (desc or header)

    return _base_permit(
        id=pnum, source="bellevue", title=title, filed=applied, status=status,
        early_stage=is_early_stage_status(status), permit_class=subtype, url=url,
        summary=summary, address=addr, city="Bellevue", zip=zipcode,
        mailing_address=f"{addr}, Bellevue, WA {zipcode}".strip(", ") if addr else "",
        parcel_number=parcel, owner_name=owner, applicant_name=applicant,
        valuation=val, valuation_unlisted=(val <= 0), lot_sqft=lot_sqft, present_use=subtype,
        assessor_url=assessor_url, contractor=contractor, owner_builder=owner_builder,
        tags=tags,
    )


def normalize_tacoma_record(attrs: dict) -> dict | None:
    pnum = str(attrs.get("permit_number") or "").strip()
    if not pnum:
        return None
    addr = _clean_text(str(attrs.get("address_line_1") or ""), 120)
    zipcode = _clean_text(str(attrs.get("zip") or ""), 12)
    parcel = re.sub(r"\D", "", str(attrs.get("parcel_number") or ""))
    ptype = _clean_text(str(attrs.get("permit_type") or ""), 50)
    psub = _clean_text(str(attrs.get("permit_subtype") or attrs.get("permit_category") or ""), 50)
    label = f"{ptype}/{psub}".strip("/") or "Building Permit"
    desc = _clean_text(str(attrs.get("description") or attrs.get("project_name") or ""), 380)
    val = _parse_float(attrs.get("valuation"))
    applied = _epoch_ms_to_iso(attrs.get("application_date") or attrs.get("issued_date"))
    status = _clean_text(str(attrs.get("current_status") or ""), 60)
    applicant = _clean_text(str(attrs.get("applicant_name") or ""), 80)
    if applicant.upper() in GENERIC_CONTRACTOR_VALUES:
        applicant = ""
    else:
        applicant = filter_business_entity_name(applicant)
    is_adu = str(attrs.get("adu_indicator") or "").strip().lower() in ("y", "yes", "true", "1")
    url = html.unescape(str(attrs.get("link") or "").strip())
    assessor_url = f"https://atip.piercecountywa.gov/app/v2/parcelDetail/{parcel}/summary" if parcel else ""

    title = f"{label} — {addr}" if addr else f"{label} ({pnum})"
    tags = classify_trade_tags(
        title=title, description=desc, permit_type=label, valuation=val, is_adu=is_adu,
    )
    parts = []
    if val > 0:
        parts.append(f"Est. {_fmt_money(val)}")
    if applicant:
        parts.append(f"Applicant: {applicant}")
    if status:
        parts.append(f"Status: {status}")
    if applied:
        parts.append(f"Filed: {applied}")
    header = " | ".join(parts)
    summary = f"{header}. {desc}" if header and desc else (desc or header)

    return _base_permit(
        id=pnum, source="tacoma", title=title, filed=applied, status=status,
        early_stage=is_early_stage_status(status), permit_class=psub or ptype,
        url=url, summary=summary, address=addr, city="Tacoma", zip=zipcode,
        mailing_address=f"{addr}, Tacoma, WA {zipcode}".strip(", ") if addr else "",
        parcel_number=parcel, applicant_name=applicant, contractor=applicant,
        valuation=val, zoning=_clean_text(str(attrs.get("zoning") or ""), 30),
        present_use=psub or ptype, assessor_url=assessor_url, tags=tags,
    )


def normalize_kirkland_record(attrs: dict) -> dict | None:
    pnum = str(attrs.get("CaseNumber") or "").strip()
    if not pnum:
        return None
    addr = _clean_text(str(attrs.get("SiteAddress") or ""), 120)
    if not addr or "NO ADDRESS" in addr.upper():
        return None
    raw_date = str(attrs.get("Date_Application") or attrs.get("Date_Issued") or "").strip()
    applied = ""
    if raw_date:
        for fmt in ("%m/%d/%Y", "%Y-%m-%d"):
            try:
                applied = datetime.strptime(raw_date[:10], fmt).strftime("%Y-%m-%d")
                break
            except ValueError:
                pass
    if applied.startswith("190"):
        return None

    parcel = re.sub(r"\D", "", str(attrs.get("SiteParcelNumber") or ""))
    if len(parcel) != 10:
        parcel = ""
    ctype = _clean_text(str(attrs.get("CaseType") or "Building Permit"), 70)
    wclass = _clean_text(str(attrs.get("CaseWorkClass") or ""), 60)
    desc = strip_personal_prefix(
        str(attrs.get("CaseDescription") or attrs.get("ProjectDescription") or attrs.get("ProjectName") or "")
    )
    status = _clean_text(str(attrs.get("CaseStatus") or attrs.get("GISCaseStatus") or ""), 60)
    raw_app = _clean_text(str(attrs.get("Applicant_Owner") or ""), 90)
    if raw_app.upper() in GENERIC_CONTRACTOR_VALUES or raw_app.upper().startswith("MBP "):
        raw_app = ""
    else:
        raw_app = filter_business_entity_name(raw_app)
    owner_builder = str(attrs.get("Applicant_Owner") or "").strip().upper() in ("OWNER", "HOMEOWNER", "SELF")
    prefix = str(attrs.get("Prefix") or "").strip().upper()
    is_adu = prefix == "ADU" or "accessory dwelling" in ctype.lower() or "adu" in desc.lower()
    url = str(attrs.get("moreinfo") or "").strip()
    if not url:
        url = f"https://permitsearch.mybuildingpermit.com/PermitDetails/{urllib.parse.quote(pnum)}/kirkland"
    assessor_url = (
        f"https://blue.kingcounty.com/Assessor/eRealProperty/Detail.aspx?ParcelNbr={parcel}"
        if len(parcel) == 10 else ""
    )

    label = f"{ctype} ({wclass})" if wclass and wclass.lower() not in ctype.lower() else ctype
    title = f"{label} — {addr}"
    extra: list[str] = []
    if prefix in ("BSF", "BMF", "BLD") and wclass.lower() == "new":
        extra.append("new_build")
    elif prefix in ("BSF", "BMF", "BLD") and ("addition" in wclass.lower() or "alteration" in wclass.lower()):
        extra.append("remodel")
    elif prefix in ("BCM", "BNR"):
        extra.append("commercial_ti")
    tags = classify_trade_tags(
        title=title, description=desc, permit_type=f"{ctype} {wclass}",
        valuation=0.0, owner_builder=owner_builder, is_adu=is_adu, extra_tags=tuple(extra),
    )
    parts = []
    if owner_builder:
        parts.append("OWNER-BUILDER")
    elif raw_app:
        parts.append(f"Applicant: {raw_app}")
    if status:
        parts.append(f"Status: {status}")
    if applied:
        parts.append(f"Filed: {applied}")
    header = " | ".join(parts)
    summary = f"{header}. {desc}" if header and desc else (desc or header)

    return _base_permit(
        id=pnum, source="kirkland", title=title, filed=applied, status=status,
        early_stage=is_early_stage_status(status), permit_class=ctype, url=url,
        summary=summary, address=addr, city="Kirkland", zip="",
        mailing_address=f"{addr}, Kirkland, WA",
        parcel_number=parcel, applicant_name=raw_app, contractor=raw_app,
        owner_builder=owner_builder, valuation=0.0, valuation_unlisted=True,
        present_use=ctype, assessor_url=assessor_url, tags=tags,
    )


def normalize_pierce_county_record(attrs: dict) -> dict | None:
    app_num = str(attrs.get("applicationNumber") or "").strip()
    if not app_num:
        return None
    wtype = _clean_text(str(attrs.get("workType") or ""), 60)
    if "replacement permit" in wtype.lower():
        return None
    addr = _clean_text(str(attrs.get("siteAddress") or ""), 120)
    parcel = re.sub(r"\D", "", str(attrs.get("parcelNumber") or ""))
    atype = _clean_text(str(attrs.get("applicationType") or "Building"), 60)
    btype = _clean_text(str(attrs.get("buildingType") or ""), 60)
    desc = _clean_text(str(attrs.get("workDescription") or ""), 380)
    proj_name = _clean_text(str(attrs.get("projectName") or ""), 90)
    val = max(_parse_float(attrs.get("buildingValuation")), _parse_float(attrs.get("projectValue")))
    applied = _epoch_ms_to_iso(attrs.get("applicationDate") or attrs.get("submittalDate") or attrs.get("issuedDate"))
    status = _clean_text(str(attrs.get("applicationStatus") or ""), 60)
    url = str(attrs.get("urlOnlinePermits") or "").strip()
    if not url:
        url = f"https://pals.piercecountywa.gov/palsonline/permitSearch/permit/departmentStatus?applPermitId={urllib.parse.quote(app_num)}"
    assessor_url = f"https://atip.piercecountywa.gov/app/v2/parcelDetail/{parcel}/summary" if parcel else ""

    label_bits = [x for x in (atype, wtype) if x]
    label = " / ".join(label_bits) or "Building Permit"
    title = f"{label} — {addr}" if addr else f"{label} ({app_num})"
    extra: list[str] = []
    if "new structure" in wtype.lower() and "commercial" not in atype.lower():
        extra.append("new_build")
    elif "commercial" in atype.lower():
        extra.append("commercial_ti")
    tags = classify_trade_tags(
        title=title, description=desc, permit_type=f"{atype} {wtype} {btype}",
        valuation=val, extra_tags=tuple(extra),
    )

    owner_hint = ""
    if proj_name and not any(tok in proj_name.upper() for tok in ("LOT ", "SP ", "ROS ", "PLAT", "PHASE")):
        owner_hint = filter_business_entity_name(proj_name)

    parts = []
    if val > 0:
        parts.append(f"Est. {_fmt_money(val)}")
    if owner_hint:
        parts.append(f"Applicant/Owner: {owner_hint}")
    if btype:
        parts.append(btype)
    if status:
        parts.append(f"Status: {status}")
    if applied:
        parts.append(f"Filed: {applied}")
    header = " | ".join(parts)
    summary = f"{header}. {desc}" if header and desc else (desc or header)

    return _base_permit(
        id=f"PC-{app_num}", source="pierce_county", title=title, filed=applied, status=status,
        early_stage=is_early_stage_status(status), permit_class=btype or atype,
        url=url, summary=summary, address=addr, city="Pierce County", zip="",
        mailing_address=f"{addr}, Pierce County, WA" if addr else "",
        parcel_number=parcel, owner_name=owner_hint, applicant_name=owner_hint,
        valuation=val, present_use=btype or atype, assessor_url=assessor_url, tags=tags,
    )


def normalize_kent_record(attrs: dict) -> dict | None:
    proj_name = _clean_text(str(attrs.get("ProjectName") or ""), 110)
    if proj_name.lower() in ("test", "testing", "sample"):
        return None
    pnum = _clean_text(str(attrs.get("PermitNumber") or attrs.get("ProjectNumber") or ""), 50)
    if not pnum:
        return None
    addr = _clean_text(str(attrs.get("Location") or ""), 120)
    parcel = re.sub(r"\D", "", str(attrs.get("ParcelNumber") or ""))
    if len(parcel) != 10:
        parcel = ""
    desc = _clean_text(str(attrs.get("Description") or ""), 380)
    ptype = _clean_text(str(attrs.get("ProjectType") or "Development Project"), 60)
    status = _clean_text(str(attrs.get("ProjectStatus") or "Under Review"), 60)
    val = _parse_float(attrs.get("EstProjCost"))
    applied = _epoch_ms_to_iso(attrs.get("CreationDate") or attrs.get("EditDate"))
    owner = filter_business_entity_name(str(attrs.get("Owner") or ""))
    contact = _clean_text(str(attrs.get("ContactName") or ""), 90)
    if contact.lower().startswith("planner"):
        contact = ""
    else:
        contact = filter_business_entity_name(contact)
    url = str(attrs.get("Website") or attrs.get("Document1") or "").strip()
    if not url:
        url = "https://www.kentwa.gov/departments/economic-and-community-development/permit-center"
    assessor_url = (
        f"https://blue.kingcounty.com/Assessor/eRealProperty/Detail.aspx?ParcelNbr={parcel}"
        if len(parcel) == 10 else ""
    )

    label = proj_name or ptype
    title = f"{label} — {addr}" if addr else f"{label} ({pnum})"
    is_precon = any(pnum.upper().startswith(px) for px in ("LU", "DIV", "SEPA", "CUP", "SPR", "PRE"))
    extra = ("pre_construction",) if is_precon else ()
    tags = classify_trade_tags(
        title=title, description=desc, permit_type=f"{ptype} {pnum}",
        valuation=val, extra_tags=extra,
    )
    parts = []
    if val > 0:
        parts.append(f"Est. {_fmt_money(val)}")
    if owner:
        parts.append(f"Owner: {owner}")
    if status:
        parts.append(f"Status: {status}")
    if applied:
        parts.append(f"Filed: {applied}")
    header = " | ".join(parts)
    summary = f"{header}. {desc}" if header and desc else (desc or header)

    return _base_permit(
        id=pnum, source="kent", title=title, filed=applied, status=status,
        early_stage=is_early_stage_status(status), permit_class=ptype,
        url=url, summary=summary, address=addr, city="Kent", zip="",
        mailing_address=f"{addr}, Kent, WA" if addr else "",
        parcel_number=parcel, owner_name=owner, applicant_name=contact, contractor=contact,
        valuation=val, valuation_unlisted=(val <= 0), present_use=ptype,
        assessor_url=assessor_url, tags=tags,
    )


SNOHOMISH_PUBLIC_OWNER_MARKERS = (
    "SCHL DIST", "SCHOOL DIST", "CITY OF ", "COUNTY OF ", "SNOHOMISH COUNTY",
    "STATE OF WASH", "FIRE DIST", "PUD ", "WATER DIST", "SEWER DIST",
    "PORT OF ", "HOUSING AUTH", "TRANSIT", "PARKS ",
)

KITSAP_SCOPE_KEYWORDS = (
    "residence", "sfr", "adu", "dadu", "remodel", "addition", "roof", "reroof",
    "commercial", "building", "apts", "apartment", "garage", "shop", "deck",
    "repair", "fire", "solar", "hvac", "new ", "tenant", "shell", "clinic",
    "office", "plaza", "warehouse", "unit", "duplex", "townhouse", "demo",
    "foundation", "septic", "sprinkler", "pool", "fence", "carport", "barn",
    "porch", "detached", "manufactured", "mobile", "alteration", "interior",
    "site", "storage", "retaining", "wall", "utility", "mechanical", "plumbing",
    "electrical", "panel", "generator", "heat pump", "furnace",
)

CLARK_CASE_LABELS: dict[str, str] = {
    "NHC": "New Home Construction",
    "COM": "Commercial Building Permit",
    "RES": "Residential Building Permit",
    "BLD": "Building Permit",
    "ADU": "Accessory Dwelling Unit (ADU)",
    "ADD": "Residential Addition",
    "TI": "Commercial Tenant Improvement",
    "MF": "Multifamily Building Permit",
}


def _kitsap_city_from_jurisdiction(jur: str) -> str:
    j = (jur or "").strip()
    j_clean = re.sub(r"\s+UGA$", "", j, flags=re.IGNORECASE).strip()
    mapping = {
        "silverdale": "Silverdale",
        "port orchard": "Port Orchard",
        "poulsbo": "Poulsbo",
        "kingston": "Kingston",
        "bremerton": "Bremerton",
        "bremerton west": "Bremerton",
        "bremerton east": "Bremerton",
        "bainbridge island": "Bainbridge Island",
        "central kitsap": "Central Kitsap",
        "gorst": "Port Orchard",
        "manchester": "Port Orchard",
        "suquamish": "Poulsbo",
        "keyport": "Poulsbo",
        "olalla": "Port Orchard",
        "hansville": "Kingston",
        "seabeck": "Silverdale",
    }
    low = j_clean.lower()
    if low in mapping:
        return mapping[low]
    if j_clean and low not in ("unincorporated", "unincorporated rural", "kitsap", "kitsap county", "rural", "none"):
        return j_clean.title()
    return "Kitsap County"


def _sanitize_kitsap_project_name(proj_name: str) -> str:
    """Strip personal homeowner surname prefixes from Kitsap project names while keeping business entities."""
    raw = strip_personal_prefix(proj_name)
    if not raw:
        return ""
    low = raw.lower()
    if is_business_entity(raw) or any(kw in low for kw in KITSAP_SCOPE_KEYWORDS):
        return raw
    return ""


def normalize_snohomish_record(attrs: dict, parcel_attrs: dict | None = None) -> dict | None:
    oid = str(attrs.get("OBJECTID") or "").strip()
    parcel = re.sub(r"\D", "", str(attrs.get("PARCEL_ID") or (parcel_attrs or {}).get("PARCEL_ID") or ""))
    if not parcel or not parcel_attrs:
        return None
    addr = _clean_text(str(parcel_attrs.get("SITUSLINE1") or ""), 120)
    city_raw = _clean_text(str(parcel_attrs.get("SITUSCITY") or ""), 50)
    if not addr or "UNKNOWN" in addr.upper() or not city_raw or "UNKNOWN" in city_raw.upper():
        return None
    city = city_raw.title()
    z5 = re.sub(r"\D", "", str(parcel_attrs.get("SITUSZIP") or ""))[:5]

    raw_owner = _clean_text(str(parcel_attrs.get("OWNERNAME") or ""), 90)
    xmpt = str(parcel_attrs.get("XMPTDESCR") or "").strip()
    tax_exempt = bool(xmpt) or any(tok in raw_owner.upper() for tok in SNOHOMISH_PUBLIC_OWNER_MARKERS)
    owner = filter_business_entity_name(raw_owner)

    tax_addr = _clean_text(str(parcel_attrs.get("TAXPRLINE1") or ""), 120)
    tax_city = _clean_text(str(parcel_attrs.get("TAXPRCITY") or ""), 50).title()
    tax_state = _clean_text(str(parcel_attrs.get("TAXPRSTATE") or "WA"), 10).upper()
    tax_zip = re.sub(r"\D", "", str(parcel_attrs.get("TAXPRZIP") or ""))[:5]
    site_key = _norm_addr_key(addr)
    deliv_key = _norm_addr_key(tax_addr)
    absentee = bool(site_key and deliv_key and site_key != deliv_key)
    if absentee:
        mailing = ", ".join(x for x in (tax_addr, tax_city, f"{tax_state} {tax_zip}".strip()) if x)
    else:
        mailing = f"{addr}, {city}, WA {z5}".strip(", ")

    cat = _clean_text(str(attrs.get("GrpCategory") or "Construction-Residential"), 60)
    status = _clean_text(str(attrs.get("GrpStatus") or "In Review"), 60)
    land_val = _parse_float(parcel_attrs.get("MKLND"))
    impr_val = _parse_float(parcel_attrs.get("MKIMP"))
    assessed = _parse_float(parcel_attrs.get("MKTTL")) or (land_val + impr_val)
    lot_sqft = int(_parse_float(parcel_attrs.get("GIS_SQ_FT")))
    filed = _epoch_ms_to_iso(attrs.get("AsOf"))

    extra: list[str] = []
    cat_l = cat.lower()
    if "commercial" in cat_l:
        label = "Commercial Construction Permit"
        pclass = "Commercial"
        extra.append("commercial_ti")
    elif "land use" in cat_l:
        label = "Land-Use Review"
        pclass = "Land Use"
        extra.append("pre_construction")
    else:
        if impr_val <= 10_000 and land_val > 0:
            label = "New Residential Construction"
            extra.append("new_build")
        else:
            label = "Residential Construction Permit"
            extra.append("remodel")
        pclass = "Single Family Residential"
    if absentee:
        extra.append("investor_owner")

    title = f"{label} — {addr}"
    desc = f"Active {label.lower()} filed with Snohomish PDS ({status})."
    tags = classify_trade_tags(
        title=title, description=desc, permit_type=f"{pclass} {cat}",
        valuation=0.0, extra_tags=tuple(extra),
    )
    parts = []
    if owner:
        parts.append(f"Owner: {owner}")
    if pclass:
        parts.append(pclass)
    if status:
        parts.append(f"Status: {status}")
    header = " | ".join(parts)
    summary = f"{header}. {desc}" if header else desc

    lat = parcel_attrs.get("_lat")
    lon = parcel_attrs.get("_lon")
    pnum = f"SNO-{oid or parcel}"
    assessor_url = f"https://www.snoco.org/proptax/search.aspx?parcel_number={parcel}"
    url = "https://scopi.snoco.org/"

    return _base_permit(
        id=pnum, source="snohomish_county", title=title, filed=filed, status=status,
        early_stage=is_early_stage_status(status), permit_class=pclass, url=url,
        summary=summary, address=addr, city=city, county="Snohomish", zip=z5,
        mailing_address=mailing, absentee_owner=absentee, tax_exempt=tax_exempt,
        latitude=lat, longitude=lon, parcel_number=parcel, owner_name=owner,
        applicant_name=owner, valuation=0.0, valuation_unlisted=True,
        assessed_value=assessed, lot_sqft=lot_sqft, present_use=pclass,
        assessor_url=assessor_url, tags=tags,
    )


def normalize_kitsap_record(
    attrs: dict,
    major_info: dict | None = None,
    parcel_info: dict | None = None,
) -> dict | None:
    pnum = _clean_text(str(attrs.get("Permit_Number") or ""), 50)
    if not pnum or "TEST" in pnum.upper():
        return None
    addr = _clean_text(str(attrs.get("Site_Address") or ""), 120)
    if not addr or "NO SITUS" in addr.upper() or "UNKNOWN" in addr.upper():
        return None
    pinfo = parcel_info or {}
    situs_city = _clean_text(str(pinfo.get("SITUS_CITY") or ""), 50)
    city = situs_city.title() if (situs_city and "UNKNOWN" not in situs_city.upper()) else _kitsap_city_from_jurisdiction(str(attrs.get("Jurisdiction") or ""))
    z5 = re.sub(r"\D", "", str(pinfo.get("SITUS_ZIP_CODE") or ""))[:5]
    parcel_raw = str(attrs.get("Parcel_No") or "").strip()
    parcel = re.sub(r"\D", "", parcel_raw)
    ptype = _clean_text(str(attrs.get("Permit_Type_Description") or attrs.get("Permit_Type") or "Building Permit"), 80)
    pcat = _clean_text(str(attrs.get("Permit_Type_Category") or attrs.get("Permit_SubCategory") or ""), 60)
    clean_proj = _sanitize_kitsap_project_name(str(attrs.get("Project_Name") or ""))
    major_desc = _clean_text(str((major_info or {}).get("Project_Description") or ""), 380)
    desc = major_desc or clean_proj or ptype

    raw_app = _clean_text(str((major_info or {}).get("Applicant") or ""), 120)
    if raw_app and re.search(r"\bwith\b", raw_app, flags=re.IGNORECASE):
        raw_app = re.split(r"\bwith\b", raw_app, maxsplit=1, flags=re.IGNORECASE)[-1].strip()
    biz_applicant = filter_business_entity_name(raw_app)
    owner = filter_business_entity_name(str(pinfo.get("CONTACT_NAME") or ""))

    pub_owned = str(pinfo.get("PUB_OWNED") or "N").strip().upper() == "Y"
    tax_stat = str(pinfo.get("TAX_STATUS") or "T").strip().upper()
    tax_exempt = pub_owned or bool(tax_stat and tax_stat != "T")

    assessed = _parse_float(pinfo.get("TOTL_VALUE"))
    acres = _parse_float(pinfo.get("LIS_ACRES"))
    lot_sqft = int(round(acres * 43560)) if acres > 0 else 0
    zoning = _clean_text(str(attrs.get("Zone") or pinfo.get("ZONE_CODE") or ""), 30)
    present_use = _clean_text(str(pinfo.get("DESCRIPTION") or pcat or ptype), 60)

    c_addr = _clean_text(str(pinfo.get("CONTACT_ADDR") or ""), 120)
    c_city = _clean_text(str(pinfo.get("CONTACT_CITY") or ""), 50).title()
    c_state = _clean_text(str(pinfo.get("CONTACT_STATE") or "WA"), 10).upper()
    c_zip = re.sub(r"\D", "", str(pinfo.get("CONTACT_ZIP_CODE") or ""))[:5]
    site_key = _norm_addr_key(addr)
    deliv_key = _norm_addr_key(c_addr)
    absentee = bool(site_key and deliv_key and site_key != deliv_key)
    if absentee:
        mailing = ", ".join(x for x in (c_addr, c_city, f"{c_state} {c_zip}".strip()) if x)
    else:
        mailing = f"{addr}, {city}, WA {z5}".strip(", ")

    val = _parse_float(attrs.get("Value"))
    applied = _epoch_ms_to_iso(attrs.get("Date_Submitted") or attrs.get("DateIssued"))
    status = _clean_text(
        str(attrs.get("Status") or attrs.get("Permit_Status") or attrs.get("Process_State") or "In Review"),
        60,
    )
    lat = _parse_float(attrs.get("latitude"))
    lon = _parse_float(attrs.get("longitude"))
    if not (45.4 <= lat <= 49.0 and -124.8 <= lon <= -116.8):
        lat = lon = None
    url = str(attrs.get("SmartGovlink") or "").strip() or "https://co-kitsap-wa.smartgovcommunity.com/Public/Home"
    assessor_url = f"https://psearch.kitsap.gov/pdetails/Details?parcel={parcel}" if parcel else ""

    blob = f"{ptype} {pcat} {desc}".lower()
    is_adu = "adu" in blob or "accessory dwelling" in blob
    extra: list[str] = []
    if "commercial" in f"{ptype} {pcat}".lower():
        extra.append("commercial_ti")
    elif "single family" in f"{ptype} {pcat}".lower() and "new" in blob:
        extra.append("new_build")
    if absentee:
        extra.append("investor_owner")

    title = f"{ptype} — {addr}"
    tags = classify_trade_tags(
        title=title, description=desc, permit_type=f"{ptype} {pcat}",
        valuation=val, is_adu=is_adu, extra_tags=tuple(extra),
    )
    parts = []
    if val > 0:
        parts.append(f"Est. {_fmt_money(val)}")
    if biz_applicant:
        parts.append(f"Applicant: {biz_applicant}")
    elif owner:
        parts.append(f"Owner: {owner}")
    if pcat:
        parts.append(pcat)
    if status:
        parts.append(f"Status: {status}")
    if applied:
        parts.append(f"Filed: {applied}")
    header = " | ".join(parts)
    summary = f"{header}. {desc}" if header and desc else (desc or header)

    return _base_permit(
        id=pnum, source="kitsap_county", title=title, filed=applied, status=status,
        early_stage=is_early_stage_status(status), permit_class=pcat or ptype,
        url=url, summary=summary, address=addr, city=city, county="Kitsap", zip=z5,
        mailing_address=mailing, absentee_owner=absentee, tax_exempt=tax_exempt,
        latitude=round(lat, 6) if lat else None, longitude=round(lon, 6) if lon else None,
        parcel_number=parcel, owner_name=owner, applicant_name=biz_applicant or owner,
        contractor=biz_applicant, valuation=val, valuation_unlisted=(val <= 0),
        assessed_value=assessed, lot_sqft=lot_sqft, zoning=zoning,
        present_use=present_use, assessor_url=assessor_url, tags=tags,
    )


def normalize_clark_record(attrs: dict, parcel_attrs: dict | None = None) -> dict | None:
    caseno = _clean_text(str(attrs.get("caseno") or ""), 50)
    if not caseno:
        return None
    prop_id = re.sub(r"\D", "", str(attrs.get("sn") or (parcel_attrs or {}).get("Prop_id") or ""))
    addr = _clean_text(str((parcel_attrs or {}).get("SitusAddrs") or ""), 120)
    if not addr or "UNKNOWN" in addr.upper() or "NO SITUS" in addr.upper():
        return None
    city_raw = _clean_text(str((parcel_attrs or {}).get("SitusCity") or ""), 50)
    city = city_raw.title() if (city_raw and "UNKNOWN" not in city_raw.upper()) else "Clark County"
    z5 = re.sub(r"\D", "", str((parcel_attrs or {}).get("SitusZip1") or ""))[:5]

    filed = _epoch_ms_to_iso(attrs.get("issued") or attrs.get("PublishDt"))
    max_allowed = (datetime.now(timezone.utc) + timedelta(days=3)).strftime("%Y-%m-%d")
    if filed and filed > max_allowed:
        return None

    ctype_code = str(attrs.get("case_type") or "").strip().upper()
    ctype_desc = _clean_text(str(attrs.get("CaseType") or ""), 70)
    work_type_raw = _clean_text(str(attrs.get("WorkType") or ""), 80)
    work_map = {
        "NEWBLDG": "New building",
        "REMODEL": "Remodel",
        "ADDITION": "Addition",
        "TI": "Tenant improvement",
        "ALT": "Alteration",
        "DEMO": "Demolition",
    }
    work_type = work_map.get(work_type_raw.upper(), work_type_raw)
    label = CLARK_CASE_LABELS.get(ctype_code) or ctype_desc or "Building Permit"
    if ctype_code == "RES" and work_type_raw.upper() == "NEWBLDG":
        label = "New Home Construction"
    status = _clean_text(str(attrs.get("status") or "Open"), 60)

    raw_name = str(attrs.get("name") or "")
    biz_name = filter_business_entity_name(raw_name)

    assessed = _parse_float((parcel_attrs or {}).get("MktTotVal"))
    lot_sqft = int(_parse_float((parcel_attrs or {}).get("GISSqft")))
    zoning = _clean_text(str((parcel_attrs or {}).get("ZoneDesc") or ""), 30)
    present_use = _clean_text(str((parcel_attrs or {}).get("PropertyUseClass") or ""), 60)
    tax_stat = str((parcel_attrs or {}).get("TaxStat") or "T").strip().upper()
    tax_exempt = bool(tax_stat and tax_stat != "T")

    extra: list[str] = []
    if ctype_code == "NHC" or work_type_raw.upper() == "NEWBLDG":
        extra.append("new_build")
    elif ctype_code in ("COM", "TI"):
        extra.append("commercial_ti")
    elif ctype_code == "ADU":
        extra.append("adu")
    elif ctype_code == "MF":
        extra.extend(["new_build", "commercial_ti"])
    else:
        extra.append("remodel")

    desc = (
        f"{ctype_desc} ({work_type})"
        if (ctype_desc and work_type and work_type.lower() not in ctype_desc.lower())
        else (work_type or ctype_desc or label)
    )
    title = f"{label} — {addr}"
    tags = classify_trade_tags(
        title=title, description=desc, permit_type=f"{ctype_desc} {work_type} {present_use}",
        valuation=0.0, is_adu=(ctype_code == "ADU"), extra_tags=tuple(extra),
    )
    parts = []
    if biz_name:
        parts.append(f"Applicant: {biz_name}")
    if present_use:
        parts.append(present_use)
    if status:
        parts.append(f"Status: {status}")
    if filed:
        parts.append(f"Filed: {filed}")
    header = " | ".join(parts)
    summary = f"{header}. {desc}" if header and desc else (desc or header)

    assessor_url = (
        f"https://gis.clark.wa.gov/gishome/property/?fuseaction=factsheet&account={prop_id}"
        if prop_id else ""
    )
    url = "https://lms.clark.wa.gov/"

    return _base_permit(
        id=caseno, source="clark_county", title=title, filed=filed, status=status,
        early_stage=is_early_stage_status(status), permit_class=present_use or label,
        url=url, summary=summary, address=addr, city=city, county="Clark", zip=z5,
        mailing_address=f"{addr}, {city}, WA {z5}".strip(", "),
        tax_exempt=tax_exempt, parcel_number=prop_id, owner_name=biz_name,
        applicant_name=biz_name, valuation=0.0, valuation_unlisted=True,
        assessed_value=assessed, lot_sqft=lot_sqft, zoning=zoning,
        present_use=present_use or label, assessor_url=assessor_url, tags=tags,
    )


def _apply_kc_parcel_attrs(permit: dict, attrs: dict) -> None:
    pin = re.sub(r"\D", "", str(attrs.get("PIN") or ""))
    if pin:
        permit["parcel_number"] = pin
        permit["assessor_url"] = f"https://blue.kingcounty.com/Assessor/eRealProperty/Detail.aspx?ParcelNbr={pin}"
    land = _parse_float(attrs.get("APPRLNDVAL"))
    impr = _parse_float(attrs.get("APPR_IMPR"))
    if land + impr > 0:
        permit["assessed_value"] = land + impr
        if permit.get("owner_builder") and permit["assessed_value"] >= 8_000_000:
            permit["owner_builder"] = False
            permit["tags"] = [t for t in (permit.get("tags") or []) if t != "owner_builder"]
    lot = int(_parse_float(attrs.get("LOTSQFT")))
    if lot > 0:
        permit["lot_sqft"] = lot
    zoning = _clean_text(str(attrs.get("KCA_ZONING") or ""), 30)
    if zoning:
        permit["zoning"] = zoning
    use = _clean_text(str(attrs.get("PREUSE_DESC") or ""), 60)
    if use:
        permit["present_use"] = use
    if not permit.get("zip") and attrs.get("ZIP5"):
        permit["zip"] = str(attrs["ZIP5"]).strip()[:5]
        if permit.get("address"):
            permit["maps_url"] = _google_maps_url(permit["address"], permit.get("city", ""), permit["zip"])
            if permit.get("mailing_address") and not permit.get("absentee_owner"):
                permit["mailing_address"] = f"{permit['address']}, {permit.get('city', '')}, WA {permit['zip']}".strip(", ")


def _apply_pierce_parcel_attrs(permit: dict, attrs: dict) -> None:
    pin = re.sub(r"\D", "", str(attrs.get("TaxParcelNumber") or ""))
    if pin:
        permit["parcel_number"] = pin
        permit["assessor_url"] = f"https://atip.piercecountywa.gov/app/v2/parcelDetail/{pin}/summary"
    land = _parse_float(attrs.get("Land_Value"))
    impr = _parse_float(attrs.get("Improvement_Value"))
    if land + impr > 0:
        permit["assessed_value"] = land + impr
    acres = _parse_float(attrs.get("Land_Acres"))
    if acres > 0:
        permit["lot_sqft"] = int(round(acres * 43560))
    use = _clean_text(str(attrs.get("Landuse_Description") or ""), 60)
    if use:
        permit["present_use"] = use
    biz = _clean_text(str(attrs.get("Business_Name") or ""), 90)
    if biz and not permit.get("owner_name"):
        permit["owner_name"] = biz
    ex = str(attrs.get("Exemption_Code") or "").strip().upper()
    if ex.startswith("EX"):
        permit["tax_exempt"] = True
    if not permit.get("latitude") and attrs.get("_lat") and attrs.get("_lon"):
        permit["latitude"] = attrs["_lat"]
        permit["longitude"] = attrs["_lon"]
    deliv = _clean_text(str(attrs.get("Delivery_Address") or ""), 120)
    cs = _clean_text(str(attrs.get("City_State") or ""), 50)
    z = _clean_text(str(attrs.get("Zipcode") or ""), 15)
    z5 = re.sub(r"\D", "", z)[:5]
    if deliv:
        full_mail = ", ".join(x for x in (deliv, cs, z) if x)
        permit["mailing_address"] = full_mail
        site_key = _norm_addr_key(permit.get("address", "") or str(attrs.get("Site_Address") or ""))
        deliv_key = _norm_addr_key(deliv)
        if site_key and deliv_key and site_key != deliv_key:
            permit["absentee_owner"] = True
            if "investor_owner" not in permit["tags"]:
                permit["tags"].append("investor_owner")
        else:
            # Owner-occupied parcel: delivery city & ZIP match the physical job site!
            if not permit.get("zip") and len(z5) == 5:
                permit["zip"] = z5
            if permit.get("source") == "pierce_county" and cs:
                town = re.sub(r",?\s*WA\b.*$", "", cs, flags=re.IGNORECASE).strip().title()
                if town:
                    permit["city"] = town
            if permit.get("address"):
                permit["maps_url"] = _google_maps_url(permit["address"], permit.get("city", ""), permit.get("zip", ""))


def fetch_kc_parcels_by_pins(pins: list[str], timeout: int = 12) -> dict[str, dict]:
    clean = sorted({re.sub(r"\D", "", p) for p in pins if len(re.sub(r"\D", "", p)) == 10})
    if not clean:
        return {}
    out: dict[str, dict] = {}
    for i in range(0, len(clean), 25):
        batch = clean[i : i + 25]
        quoted = ",".join(f"'{p}'" for p in batch)
        data = _http_get_json(
            KING_COUNTY_PARCEL_ENDPOINT,
            {"where": f"PIN IN ({quoted})", "outFields": KC_OUT_FIELDS, "returnGeometry": "false", "f": "json"},
            timeout=timeout,
        )
        for feat in data.get("features") or []:
            attrs = feat.get("attributes") or {}
            pin = re.sub(r"\D", "", str(attrs.get("PIN") or ""))
            if pin:
                out[pin] = attrs
    return out


def fetch_pierce_parcels_by_pins(pins: list[str], timeout: int = 12) -> dict[str, dict]:
    clean = sorted({re.sub(r"\D", "", p) for p in pins if len(re.sub(r"\D", "", p)) == 10})
    if not clean:
        return {}
    out: dict[str, dict] = {}
    for i in range(0, len(clean), 25):
        batch = clean[i : i + 25]
        quoted = ",".join(f"'{p}'" for p in batch)
        data = _http_get_json(
            PIERCE_COUNTY_PARCEL_ENDPOINT,
            {"where": f"TaxParcelNumber IN ({quoted})", "outFields": PIERCE_OUT_FIELDS, "returnGeometry": "true", "outSR": "4326", "f": "json"},
            timeout=timeout,
        )
        for feat in data.get("features") or []:
            attrs = feat.get("attributes") or {}
            pin = re.sub(r"\D", "", str(attrs.get("TaxParcelNumber") or ""))
            if pin:
                lat, lon = _extract_arcgis_lat_lon(feat.get("geometry"))
                if lat is not None and lon is not None:
                    attrs = dict(attrs)
                    attrs["_lat"] = lat
                    attrs["_lon"] = lon
                out[pin] = attrs
    return out


def fetch_kc_parcel_by_point(lon: float, lat: float, timeout: int = 8) -> dict | None:
    data = _http_get_json(
        KING_COUNTY_PARCEL_ENDPOINT,
        {
            "geometry": f"{lon},{lat}",
            "geometryType": "esriGeometryPoint",
            "inSR": "4326",
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": KC_OUT_FIELDS,
            "returnGeometry": "false",
            "f": "json",
        },
        timeout=timeout,
    )
    feats = data.get("features") or []
    return feats[0].get("attributes") if feats else None


def _clean_contractor_core(name: str) -> str:
    s = LEGAL_SUFFIX_RE.sub(" ", (name or "").upper())
    s = re.sub(r"[^A-Z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _format_li_phone(raw: str) -> str:
    digits = re.sub(r"\D", "", str(raw or ""))
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    if len(digits) == 10:
        return f"({digits[:3]}) {digits[3:6]}-{digits[6:]}"
    return ""


def _format_li_principal(raw: str) -> str:
    s = re.sub(r"\s+", " ", (raw or "").strip())
    if not s:
        return ""
    if "," in s:
        chunks = [re.sub(r"[^A-Za-z0-9'\-.\s]", "", c).strip() for c in s.split(",")]
        chunks = [c for c in chunks if c]
        if len(chunks) >= 2:
            full = f"{' '.join(chunks[1:])} {chunks[0]}".strip()
        elif chunks:
            full = chunks[0]
        else:
            return ""
    else:
        full = s
    return " ".join(w.capitalize() for w in full.split())


def lookup_wa_li_contractor(company_name: str, timeout: int = 8) -> dict | None:
    """Match an active business contractor against WA State L&I for direct registry business phone."""
    raw = (company_name or "").strip()
    if not is_business_entity(raw) or len(raw) < 4:
        return None
    core = _clean_contractor_core(raw)
    tokens = [t for t in core.split() if len(t) >= 2]
    if not tokens:
        return None
    prefix = " ".join(tokens[:2]) if len(tokens) >= 2 else tokens[0]
    if len(prefix) < 4:
        return None
    safe_prefix = prefix.replace("'", "''")
    rows = _http_get_json(
        WA_LI_CONTRACTOR_LOOKUP_ENDPOINT,
        {
            "$where": f"upper(businessname) LIKE '%{safe_prefix}%' AND phonenumber IS NOT NULL AND statuscode = 'A'",
            "$order": "licenseexpirationdate DESC",
            "$limit": "8",
        },
        timeout=timeout,
    )
    if not rows:
        return None

    # Require active business entity + exact core match or >=2 matching tokens
    best = None
    best_rank = (-1, -1)
    for r in rows:
        if str(r.get("statuscode") or "").upper() != "A":
            continue
        bname = str(r.get("businessname") or "")
        if not is_business_entity(bname):
            continue
        cand_core = _clean_contractor_core(bname)
        if not cand_core:
            continue
        exact = cand_core == core
        cand_tokens = set(cand_core.split())
        overlap = len(set(tokens) & cand_tokens)
        if not exact:
            if len(tokens) == 1:
                if cand_core.split()[0] != tokens[0]:
                    continue
            elif overlap < 2:
                continue
        rank = (1 if exact else 0, 1)
        if rank > best_rank and _format_li_phone(r.get("phonenumber")):
            best_rank = rank
            best = r
    if best is None:
        return None
    return {
        "gc_phone": _format_li_phone(best.get("phonenumber")),
        "gc_principal": "",  # Omitted for individual privacy; show registered business details only
        "gc_license": str(best.get("contractorlicensenumber") or "").strip(),
        "gc_license_status": str(best.get("contractorlicensestatus") or "").strip(),
    }


def enrich_permits_with_li_contacts(permits: list[dict], max_workers: int = 6) -> int:
    """Attach WA L&I GC phone, principal name, and license # to permits with a named contractor."""
    by_name: dict[str, list[dict]] = {}
    for p in permits:
        if p.get("owner_builder") or p.get("gc_phone"):
            continue
        cname = (p.get("contractor") or p.get("applicant_name") or "").strip()
        if cname.upper() in GENERIC_CONTRACTOR_VALUES or len(cname) < 4:
            continue
        key = _clean_contractor_core(cname)
        if key:
            by_name.setdefault(key, []).append(p)
    if not by_name:
        return 0

    enriched = 0
    def _fetch(key: str, sample_name: str):
        return key, lookup_wa_li_contractor(sample_name)

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futs = [
            pool.submit(_fetch, k, (rows[0].get("contractor") or rows[0].get("applicant_name") or ""))
            for k, rows in by_name.items()
        ]
        for fut in as_completed(futs):
            try:
                key, info = fut.result()
                if info:
                    for p in by_name[key]:
                        p.update(info)
                        if not p.get("contractor") and p.get("applicant_name"):
                            p["contractor"] = p["applicant_name"]
                        enriched += 1
            except Exception:  # noqa: BLE001
                pass
    return enriched


def enrich_permits_with_parcels(permits: list[dict], max_workers: int = 6, *, include_li: bool = True) -> int:
    """Attach King County, Pierce County Assessor records, and WA L&I contractor contacts."""
    enriched = 0

    # 1. King County PIN batch (Bellevue, Kirkland, Kent + any Seattle PINs)
    kc_pin_targets = [
        p for p in permits
        if p.get("source") in ("bellevue", "kirkland", "kent", "seattle", "seattle_landuse")
        and len(p.get("parcel_number") or "") == 10
    ]
    if kc_pin_targets:
        try:
            by_pin = fetch_kc_parcels_by_pins([p["parcel_number"] for p in kc_pin_targets])
            for p in kc_pin_targets:
                attrs = by_pin.get(p["parcel_number"])
                if attrs:
                    _apply_kc_parcel_attrs(p, attrs)
                    enriched += 1
        except Exception:  # noqa: BLE001
            pass

    # 2. Pierce County PIN batch (Tacoma + Pierce County suburbs -> mailing address + town + value + exemption!)
    pierce_targets = [
        p for p in permits
        if p.get("source") in ("tacoma", "pierce_county") and len(p.get("parcel_number") or "") == 10
    ]
    if pierce_targets:
        try:
            by_pin = fetch_pierce_parcels_by_pins([p["parcel_number"] for p in pierce_targets])
            for p in pierce_targets:
                attrs = by_pin.get(p["parcel_number"])
                if attrs:
                    _apply_pierce_parcel_attrs(p, attrs)
                    enriched += 1
        except Exception:  # noqa: BLE001
            pass

    # 3. King County spatial lookup for Seattle building + land-use permits
    geo_targets = [
        p for p in permits
        if p.get("source") in ("seattle", "seattle_landuse")
        and not p.get("assessed_value")
        and p.get("latitude")
        and p.get("longitude")
    ]
    if geo_targets:
        def _lookup(p: dict):
            return p, fetch_kc_parcel_by_point(float(p["longitude"]), float(p["latitude"]))

        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futs = [pool.submit(_lookup, p) for p in geo_targets]
            for fut in as_completed(futs):
                try:
                    p, attrs = fut.result()
                    if attrs:
                        _apply_kc_parcel_attrs(p, attrs)
                        enriched += 1
                except Exception:  # noqa: BLE001
                    pass

    # 4. WA State L&I GC phone + principal lookup for subcontractor call sheets
    if include_li:
        enrich_permits_with_li_contacts(permits, max_workers=max_workers)
    return enriched


def fetch_seattle_permits(days: int = 14, limit: int = 150) -> list[dict]:
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT00:00:00.000")
    rows = _http_get_json(
        SEATTLE_ENDPOINT,
        {"$where": f"applieddate >= '{cutoff}'", "$order": "applieddate DESC", "$limit": str(limit)},
    )
    return [n for r in (rows or []) if (n := normalize_seattle_record(r, source_key="seattle"))]


def fetch_seattle_landuse_permits(days: int = 21, limit: int = 100) -> list[dict]:
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    rows = _http_get_json(
        SEATTLE_LANDUSE_ENDPOINT,
        {"$where": f"applieddate >= '{cutoff}'", "$order": "applieddate DESC", "$limit": str(limit)},
    )
    return [
        n
        for r in (rows or [])
        if (n := normalize_seattle_record(r, source_key="seattle_landuse", extra_tags=("pre_construction",)))
    ]


def _extract_arcgis_lat_lon(geom: dict | None) -> tuple[float | None, float | None]:
    """Extract WGS84 (lat, lon) from an ArcGIS point, multipoint, or polygon geometry."""
    if not isinstance(geom, dict):
        return None, None
    lat = lon = None
    if geom.get("x") is not None and geom.get("y") is not None:
        lon = _parse_float(geom.get("x"))
        lat = _parse_float(geom.get("y"))
    elif isinstance(geom.get("rings"), list) and geom["rings"] and geom["rings"][0]:
        pts = [pt for pt in geom["rings"][0] if isinstance(pt, (list, tuple)) and len(pt) >= 2]
        if pts:
            lon = sum(float(pt[0]) for pt in pts) / len(pts)
            lat = sum(float(pt[1]) for pt in pts) / len(pts)
    elif isinstance(geom.get("points"), list) and geom["points"]:
        pts = [pt for pt in geom["points"] if isinstance(pt, (list, tuple)) and len(pt) >= 2]
        if pts:
            lon = sum(float(pt[0]) for pt in pts) / len(pts)
            lat = sum(float(pt[1]) for pt in pts) / len(pts)
    if lat is not None and lon is not None and 45.4 <= lat <= 49.0 and -124.8 <= lon <= -116.8:
        return round(lat, 6), round(lon, 6)
    return None, None


def _attach_feature_coords(rec: dict | None, feat: dict) -> dict | None:
    if rec is None:
        return None
    if rec.get("latitude") is None or rec.get("longitude") is None:
        lat, lon = _extract_arcgis_lat_lon(feat.get("geometry"))
        if lat is not None and lon is not None:
            rec["latitude"] = lat
            rec["longitude"] = lon
    return rec


def fetch_bellevue_permits(days: int = 14, limit: int = 150) -> list[dict]:
    cutoff_date = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    data = _http_get_json(
        BELLEVUE_ENDPOINT,
        {
            "where": f"APPLIEDDATE >= DATE '{cutoff_date}'",
            "outFields": (
                "PERMITNUMBER,PERMITTYPE,PERMITTYPEDESCRIPTION,SITEADDRESS,CITY,ZIPCODE,"
                "PERMITSTATUS,PARCELNUMBER,PROJECTNAME,PROJECTDESCRIPTION,APPLIEDDATE,ISSUEDDATE,"
                "OWNER,APPLICANT,CONTRACTOR,SUBTYPE,LOTSIZE,MBPSTATUSSITE,VALUATION,"
                "ADU,SQFOOTAGEADU,ADUIsDetached"
            ),
            "orderByFields": "APPLIEDDATE DESC",
            "resultRecordCount": str(limit),
            "returnGeometry": "true",
            "outSR": "4326",
            "f": "json",
        },
    )
    if "error" in data:
        raise RuntimeError(f"Bellevue ArcGIS error: {data['error']}")
    return [
        n
        for f in (data.get("features") or [])
        if (n := _attach_feature_coords(normalize_bellevue_record(f.get("attributes") or {}), f))
    ]


def fetch_tacoma_permits(days: int = 14, limit: int = 150) -> list[dict]:
    cutoff_date = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    data = _http_get_json(
        TACOMA_ENDPOINT,
        {
            "where": f"application_date >= DATE '{cutoff_date}'",
            "outFields": (
                "permit_number,permit_type,permit_subtype,permit_category,"
                "current_status,application_date,issued_date,applicant_name,"
                "address_line_1,zip,parcel_number,zoning,description,valuation,link,"
                "project_name,adu_indicator"
            ),
            "orderByFields": "application_date DESC",
            "resultRecordCount": str(limit),
            "returnGeometry": "true",
            "outSR": "4326",
            "f": "json",
        },
    )
    if "error" in data:
        raise RuntimeError(f"Tacoma ArcGIS error: {data['error']}")
    return [
        n
        for f in (data.get("features") or [])
        if (n := _attach_feature_coords(normalize_tacoma_record(f.get("attributes") or {}), f))
    ]


def fetch_kirkland_permits(days: int = 14, limit: int = 150) -> list[dict]:
    now = datetime.now(timezone.utc)
    cutoff_dt = (now - timedelta(days=days)).replace(hour=0, minute=0, second=0, microsecond=0)
    month_patterns = sorted({
        (now - timedelta(days=offset)).strftime("%m/%%/%Y")
        for offset in range(max(1, min(days, 90)) + 1)
    })
    date_clause = " OR ".join(f"Date_Application LIKE '{pat}'" for pat in month_patterns)
    data = _http_get_json(
        KIRKLAND_ENDPOINT,
        {
            "where": (
                "ActiveCase = 'Y' AND Prefix IN ('BSF','BMF','BCM','BNR','BLD','ADU','MSF','ESF','PSF') "
                f"AND ({date_clause})"
            ),
            "outFields": (
                "CaseNumber,CaseStatus,GISCaseStatus,CaseDescription,CaseType,CaseWorkClass,"
                "ProjectName,ProjectDescription,Date_Application,Date_Issued,Applicant_Owner,"
                "SiteAddress,SiteParcelNumber,Prefix,moreinfo"
            ),
            "orderByFields": "CaseNumber DESC",
            "resultRecordCount": str(max(limit * 2, 200)),
            "returnGeometry": "true",
            "outSR": "4326",
            "f": "json",
        },
    )
    if "error" in data:
        raise RuntimeError(f"Kirkland ArcGIS error: {data['error']}")
    cutoff_iso = cutoff_dt.strftime("%Y-%m-%d")
    out: list[dict] = []
    for f in data.get("features") or []:
        rec = _attach_feature_coords(normalize_kirkland_record(f.get("attributes") or {}), f)
        if rec and (not rec["filed"] or rec["filed"] >= cutoff_iso):
            out.append(rec)
            if len(out) >= limit:
                break
    return out


def fetch_pierce_county_permits(days: int = 14, limit: int = 150) -> list[dict]:
    lookback = max(days, 28)
    cutoff_date = (datetime.now(timezone.utc) - timedelta(days=lookback)).strftime("%Y-%m-%d")
    data = _http_get_json(
        PIERCE_COUNTY_PERMITS_ENDPOINT,
        {
            "where": f"applicationDept = '*BUILDING*' AND applicationDate >= DATE '{cutoff_date}'",
            "outFields": (
                "applicationNumber,applicationType,applicationStatus,parcelNumber,workType,"
                "buildingType,housingType,buildingValuation,projectValue,applicationDate,"
                "submittalDate,issuedDate,workDescription,siteAddress,projectName,urlOnlinePermits"
            ),
            "orderByFields": "applicationDate DESC",
            "resultRecordCount": str(limit),
            "returnGeometry": "true",
            "outSR": "4326",
            "f": "json",
        },
    )
    if "error" in data:
        raise RuntimeError(f"Pierce County ArcGIS error: {data['error']}")
    return [
        n
        for f in (data.get("features") or [])
        if (n := _attach_feature_coords(normalize_pierce_county_record(f.get("attributes") or {}), f))
    ]


def fetch_kent_permits(days: int = 30, limit: int = 100) -> list[dict]:
    lookback = max(days, 30)
    cutoff_date = (datetime.now(timezone.utc) - timedelta(days=lookback)).strftime("%Y-%m-%d")
    data = _http_get_json(
        KENT_ENDPOINT,
        {
            "where": f"CreationDate >= DATE '{cutoff_date}'",
            "outFields": (
                "ProjectName,ProjectStatus,Description,Location,ContactName,ProjectType,"
                "EstProjCost,PermitNumber,ProjectNumber,ParcelNumber,Website,Document1,"
                "Owner,CreationDate,EditDate"
            ),
            "orderByFields": "CreationDate DESC",
            "resultRecordCount": str(limit),
            "returnGeometry": "true",
            "outSR": "4326",
            "f": "json",
        },
    )
    if "error" in data:
        raise RuntimeError(f"Kent ArcGIS error: {data['error']}")
    return [
        n
        for f in (data.get("features") or [])
        if (n := _attach_feature_coords(normalize_kent_record(f.get("attributes") or {}), f))
    ]


def fetch_snohomish_parcels_by_ids(parcel_ids: list[str], timeout: int = 15) -> dict[str, dict]:
    clean = sorted({re.sub(r"\D", "", p) for p in parcel_ids if re.sub(r"\D", "", p)})
    if not clean:
        return {}
    out: dict[str, dict] = {}
    for i in range(0, len(clean), 25):
        batch = clean[i : i + 25]
        quoted = ",".join(f"'{p}'" for p in batch)
        data = _http_get_json(
            SNOHOMISH_PARCEL_ENDPOINT,
            {
                "where": f"PARCEL_ID IN ({quoted})",
                "outFields": SNOHOMISH_OUT_FIELDS,
                "returnGeometry": "true",
                "outSR": "4326",
                "f": "json",
            },
            timeout=timeout,
        )
        for feat in data.get("features") or []:
            attrs = dict(feat.get("attributes") or {})
            pid = re.sub(r"\D", "", str(attrs.get("PARCEL_ID") or ""))
            if pid:
                lat, lon = _extract_arcgis_lat_lon(feat.get("geometry"))
                if lat is not None and lon is not None:
                    attrs["_lat"] = lat
                    attrs["_lon"] = lon
                out[pid] = attrs
    return out


def fetch_snohomish_county_permits(days: int = 14, limit: int = 150) -> list[dict]:
    data = _http_get_json(
        SNOHOMISH_PERMITS_ENDPOINT,
        {
            "where": (
                "GrpStatus='In Review' AND GrpCategory IN "
                "('Construction-Commercial','Construction-Residential','Land Use Decision')"
            ),
            "outFields": "OBJECTID,PARCEL_ID,GrpCategory,GrpStatus,AsOf",
            "resultRecordCount": str(min(max(limit * 2, 220), 400)),
            "returnGeometry": "false",
            "f": "json",
        },
    )
    if "error" in data:
        raise RuntimeError(f"Snohomish County ArcGIS error: {data['error']}")
    by_cat: dict[str, list[dict]] = {}
    seen_pids: set[str] = set()
    for feat in data.get("features") or []:
        attrs = feat.get("attributes") or {}
        pid = re.sub(r"\D", "", str(attrs.get("PARCEL_ID") or ""))
        if not pid or pid in seen_pids:
            continue
        seen_pids.add(pid)
        cat = str(attrs.get("GrpCategory") or "Other")
        by_cat.setdefault(cat, []).append(attrs)

    # Interleave commercial, residential, and land-use permits so every category is represented
    selected_attrs: list[dict] = []
    cat_keys = sorted(by_cat)
    idx = 0
    cap = min(limit, 100)
    while len(selected_attrs) < cap and cat_keys:
        progressed = False
        for ck in cat_keys:
            if idx < len(by_cat[ck]) and len(selected_attrs) < cap:
                selected_attrs.append(by_cat[ck][idx])
                progressed = True
        if not progressed:
            break
        idx += 1

    parcels = fetch_snohomish_parcels_by_ids([str(a.get("PARCEL_ID") or "") for a in selected_attrs])
    out: list[dict] = []
    for attrs in selected_attrs:
        pid = re.sub(r"\D", "", str(attrs.get("PARCEL_ID") or ""))
        rec = normalize_snohomish_record(attrs, parcels.get(pid))
        if rec:
            out.append(rec)
    return out


def fetch_kitsap_parcels_by_accts(acct_nos: list[str], timeout: int = 15) -> dict[str, dict]:
    clean = sorted({str(a or "").strip() for a in acct_nos if str(a or "").strip() and "'" not in str(a)})
    if not clean:
        return {}
    out: dict[str, dict] = {}
    for i in range(0, len(clean), 25):
        batch = clean[i : i + 25]
        quoted = ",".join(f"'{a}'" for a in batch)
        try:
            pd = _http_get_json(
                KITSAP_PARCEL_DETAILS_ENDPOINT,
                {
                    "where": f"ACCT_NO IN ({quoted})",
                    "outFields": (
                        "ACCT_NO,TOTL_VALUE,LIS_ACRES,ZONE_CODE,PUB_OWNED,TAX_STATUS,"
                        "CONTACT_NAME,CONTACT_ADDR,CONTACT_CITY,CONTACT_STATE,CONTACT_ZIP_CODE,DESCRIPTION"
                    ),
                    "returnGeometry": "false",
                    "f": "json",
                },
                timeout=timeout,
            )
            for feat in pd.get("features") or []:
                attrs = feat.get("attributes") or {}
                acct = str(attrs.get("ACCT_NO") or "").strip()
                if acct:
                    out.setdefault(acct, {}).update(attrs)
        except Exception:  # noqa: BLE001
            pass
        try:
            pa = _http_get_json(
                KITSAP_PARCEL_ADDRESS_ENDPOINT,
                {
                    "where": f"ACCT_NO IN ({quoted})",
                    "outFields": "ACCT_NO,SITUS_CITY,SITUS_ZIP_CODE",
                    "returnGeometry": "false",
                    "f": "json",
                },
                timeout=timeout,
            )
            for feat in pa.get("features") or []:
                attrs = feat.get("attributes") or {}
                acct = str(attrs.get("ACCT_NO") or "").strip()
                if acct:
                    out.setdefault(acct, {}).update(attrs)
        except Exception:  # noqa: BLE001
            pass
    return out


def fetch_kitsap_county_permits(days: int = 14, limit: int = 150) -> list[dict]:
    lookback = max(days, 45)
    cutoff_ts = (datetime.now(timezone.utc) - timedelta(days=lookback)).strftime("%Y-%m-%d 00:00:00")
    major_by_num: dict[str, dict] = {}
    try:
        mdata = _http_get_json(
            KITSAP_MAJOR_PERMITS_ENDPOINT,
            {
                "where": "1=1",
                "outFields": "Permit_Number,Applicant,Project_Description",
                "resultRecordCount": "200",
                "returnGeometry": "false",
                "f": "json",
            },
            timeout=12,
        )
        for feat in mdata.get("features") or []:
            ma = feat.get("attributes") or {}
            pnum = str(ma.get("Permit_Number") or "").strip()
            if pnum:
                major_by_num[pnum] = ma
    except Exception:  # noqa: BLE001
        pass

    data = _http_get_json(
        KITSAP_PERMITS_ENDPOINT,
        {
            "where": (
                f"Date_Submitted >= TIMESTAMP '{cutoff_ts}' AND Value >= 15000 "
                "AND Permit_Number <> 'Merchant Test' AND Site_Address NOT LIKE '%NO SITUS%'"
            ),
            "outFields": (
                "ObjectId,Permit_Number,Parcel_No,Permit_Status,Status,Process_State,"
                "Permit_Type,Permit_Type_Description,Permit_Type_Category,Project_Name,"
                "Site_Address,Date_Submitted,DateIssued,SmartGovlink,Permit_SubCategory,"
                "Value,Jurisdiction,Zone,latitude,longitude"
            ),
            "orderByFields": "Value DESC, Date_Submitted DESC",
            "resultRecordCount": str(limit),
            "returnGeometry": "true",
            "outSR": "4326",
            "f": "json",
        },
    )
    if "error" in data:
        raise RuntimeError(f"Kitsap County ArcGIS error: {data['error']}")
    features = data.get("features") or []
    parcels = fetch_kitsap_parcels_by_accts([str((f.get("attributes") or {}).get("Parcel_No") or "") for f in features])
    out: list[dict] = []
    for feat in features:
        attrs = feat.get("attributes") or {}
        pnum = str(attrs.get("Permit_Number") or "").strip()
        acct = str(attrs.get("Parcel_No") or "").strip()
        rec = _attach_feature_coords(
            normalize_kitsap_record(attrs, major_by_num.get(pnum), parcels.get(acct)),
            feat,
        )
        if rec:
            out.append(rec)
    return out


def fetch_clark_parcels_by_ids(prop_ids: list[str], timeout: int = 15) -> dict[str, dict]:
    clean = sorted({re.sub(r"\D", "", p) for p in prop_ids if re.sub(r"\D", "", p)})
    if not clean:
        return {}
    out: dict[str, dict] = {}
    for i in range(0, len(clean), 25):
        batch = clean[i : i + 25]
        joined = ",".join(batch)
        data = _http_get_json(
            CLARK_PARCEL_ENDPOINT,
            {
                "where": f"Prop_id IN ({joined})",
                "outFields": CLARK_OUT_FIELDS,
                "returnGeometry": "false",
                "f": "json",
            },
            timeout=timeout,
        )
        for feat in data.get("features") or []:
            attrs = feat.get("attributes") or {}
            pid = re.sub(r"\D", "", str(attrs.get("Prop_id") or ""))
            if pid:
                out[pid] = attrs
    return out


def fetch_clark_county_permits(days: int = 14, limit: int = 150) -> list[dict]:
    lookback = max(days, 30)
    now = datetime.now(timezone.utc)
    cutoff_ts = (now - timedelta(days=lookback)).strftime("%Y-%m-%d 00:00:00")
    max_ts = (now + timedelta(days=2)).strftime("%Y-%m-%d 23:59:59")
    data = _http_get_json(
        CLARK_PERMITS_ENDPOINT,
        {
            "where": (
                f"issued >= TIMESTAMP '{cutoff_ts}' AND issued <= TIMESTAMP '{max_ts}' "
                "AND status IN ('Open','ISSUED','In Review','Pending','Findings','Under Review','Approved') "
                "AND case_type IN ('NHC','COM','RES','BLD','ADU','ADD','TI','MF')"
            ),
            "outFields": "OBJECTID,name,CaseType,case_type,sn,caseno,sn_case,status,issued,WorkType,PublishDt",
            "orderByFields": "issued DESC",
            "resultRecordCount": str(min(limit, 120)),
            "returnGeometry": "true",
            "outSR": "4326",
            "f": "json",
        },
    )
    if "error" in data:
        raise RuntimeError(f"Clark County ArcGIS error: {data['error']}")
    features = data.get("features") or []
    prop_ids = [str((f.get("attributes") or {}).get("sn") or "") for f in features]
    parcels = fetch_clark_parcels_by_ids(prop_ids)
    out: list[dict] = []
    for feat in features:
        attrs = feat.get("attributes") or {}
        pid = re.sub(r"\D", "", str(attrs.get("sn") or ""))
        rec = _attach_feature_coords(normalize_clark_record(attrs, parcels.get(pid)), feat)
        if rec:
            out.append(rec)
    return out


LIVE_ADAPTERS = {
    "seattle": fetch_seattle_permits,
    "seattle_landuse": fetch_seattle_landuse_permits,
    "bellevue": fetch_bellevue_permits,
    "kirkland": fetch_kirkland_permits,
    "kent": fetch_kent_permits,
    "tacoma": fetch_tacoma_permits,
    "pierce_county": fetch_pierce_county_permits,
    "snohomish_county": fetch_snohomish_county_permits,
    "kitsap_county": fetch_kitsap_county_permits,
    "clark_county": fetch_clark_county_permits,
}


def fetch_live_source(adapter_name: str, days: int = 14, limit: int = 150) -> list[dict]:
    fn = LIVE_ADAPTERS.get(adapter_name)
    if fn is None:
        raise ValueError(f"Unknown live adapter: {adapter_name}")
    return fn(days=days, limit=limit)
