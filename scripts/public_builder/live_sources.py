"""Live public government permit APIs + King & Pierce County Assessor enrichment.

Official free public endpoints (no API key required):
  - seattle         : City of Seattle Building Permits (data.seattle.gov/resource/76t5-zqzr.json)
  - seattle_landuse : City of Seattle Master Use / Land Use Permits (data.seattle.gov/resource/ht3q-kdvx.json)
  - bellevue        : City of Bellevue Permits ArcGIS FeatureServer (owner + contractor + ADU fields)
  - kirkland        : City of Kirkland EnerGov Permits ArcGIS FeatureServer (Eastside building & ADU permits)
  - tacoma          : City of Tacoma Accela Permits ArcGIS FeatureServer
  - pierce_county   : Pierce County PALS Building Permits (Gig Harbor, Puyallup, Spanaway, Graham, Bonney Lake)
  - kent            : City of Kent BuildKent Development & Commercial Projects ArcGIS FeatureServer
  - king_county     : King County Assessor Parcel GIS (PIN + spatial enrichment)
  - pierce_parcels  : Pierce County Tax Parcels GIS (mailing address + value + exemption enrichment)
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
    r"PROTECTION|FIRE|SOLAR|CONTRACTING|REMODELING|RESTORATION|DESIGN|ARCHITECTS|ENGINEERING|"
    r"STUDIOS|SOLUTIONS|CLINIC|CENTER|PLAZA|APARTMENTS|CONDO|HOA|ASSOCIATION|CHURCH)\b",
    re.IGNORECASE,
)


def is_business_entity(name: str) -> bool:
    """Return True when a name clearly identifies a business/corporate entity rather than an individual."""
    s = (name or "").strip()
    if len(s) < 3 or s.upper() in GENERIC_CONTRACTOR_VALUES:
        return False
    # Exclude personal family trusts that contain individual homeowner names (e.g. 'Smith, John TTEE ... Trust')
    if re.search(r"\b(TTEE|TRUSTEE|REVOCABLE|LIVING TRUST|FAMILY TRUST)\b", s, re.IGNORECASE):
        return False
    return bool(BUSINESS_ENTITY_RE.search(s))


def filter_business_entity_name(name: str) -> str:
    """Keep business/corporate entity names and strip private individual names for public-records hygiene."""
    cleaned = _clean_text(str(name or ""), 90)
    return cleaned if is_business_entity(cleaned) else ""
KC_OUT_FIELDS = "PIN,ADDR_FULL,ZIP5,POSTALCTYNAME,LOTSQFT,APPRLNDVAL,APPR_IMPR,KCA_ZONING,PREUSE_DESC"
PIERCE_OUT_FIELDS = (
    "TaxParcelNumber,Delivery_Address,City_State,Zipcode,Site_Address,"
    "Business_Name,Land_Acres,Land_Value,Improvement_Value,Landuse_Description,Exemption_Code"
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
        "foundation", "underpinning", "retaining wall", "seismic retrofit",
        "shoring", "pier", "crawlspace", "basement", "structural",
    ),
    "roof": ("roof", "reroof", "re-roof", "shingle", "standing seam", "tpo"),
    "hvac": (
        "hvac", "heat pump", "furnace", "air conditioning", "mechanical",
        "ductless", "mini-split", "mini split", "chiller", "boiler",
    ),
    "solar": ("solar", "photovoltaic", "pv array", "pv system", "battery storage"),
    "electrical": ("electrical", "panel upgrade", "200a", "ev charger", "service upgrade", "generator"),
    "plumbing": ("plumbing", "sewer", "side sewer", "water heater", "repipe", "septic"),
    "fence_deck": ("fence", "deck", "porch", "patio cover", "pergola", "gazebo"),
    "pool": ("pool", "spa", "hot tub"),
    "commercial_ti": (
        "tenant improvement", "tenant fit-out", "fit-out", "commercial",
        "retail", "restaurant", "office", "warehouse", "storefront",
    ),
    "new_build": ("new single", "new multifamily", "new residential", "new building", "new construction", "subdivide"),
    "remodel": ("remodel", "renovation", "addition", "alteration", "kitchen", "bathroom"),
}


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
        "address": "", "city": "", "zip": "", "mailing_address": "",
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
    desc = _clean_text(str(attrs.get("PROJECTDESCRIPTION") or attrs.get("PROJECTNAME") or ""), 380)
    val = _parse_float(attrs.get("VALUATION"))
    applied = _epoch_ms_to_iso(attrs.get("APPLIEDDATE") or attrs.get("ISSUEDDATE"))
    status = _clean_text(str(attrs.get("PERMITSTATUS") or ""), 60)
    raw_contractor = _clean_text(str(attrs.get("CONTRACTOR") or ""), 80)
    owner_builder = raw_contractor.upper() in ("", "OWNER", "SELF", "HOMEOWNER", "TBD", "N/A")
    contractor = "" if owner_builder else filter_business_entity_name(raw_contractor)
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
        valuation=val, lot_sqft=lot_sqft, present_use=subtype,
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
    desc = _clean_text(
        str(attrs.get("CaseDescription") or attrs.get("ProjectDescription") or attrs.get("ProjectName") or ""),
        380,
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


def _apply_kc_parcel_attrs(permit: dict, attrs: dict) -> None:
    pin = re.sub(r"\D", "", str(attrs.get("PIN") or ""))
    if pin:
        permit["parcel_number"] = pin
        permit["assessor_url"] = f"https://blue.kingcounty.com/Assessor/eRealProperty/Detail.aspx?ParcelNbr={pin}"
    land = _parse_float(attrs.get("APPRLNDVAL"))
    impr = _parse_float(attrs.get("APPR_IMPR"))
    if land + impr > 0:
        permit["assessed_value"] = land + impr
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
    if lat is not None and lon is not None and 46.5 <= lat <= 48.5 and -123.5 <= lon <= -121.0:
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


LIVE_ADAPTERS = {
    "seattle": fetch_seattle_permits,
    "seattle_landuse": fetch_seattle_landuse_permits,
    "bellevue": fetch_bellevue_permits,
    "kirkland": fetch_kirkland_permits,
    "tacoma": fetch_tacoma_permits,
    "pierce_county": fetch_pierce_county_permits,
    "kent": fetch_kent_permits,
}


def fetch_live_source(adapter_name: str, days: int = 14, limit: int = 150) -> list[dict]:
    fn = LIVE_ADAPTERS.get(adapter_name)
    if fn is None:
        raise ValueError(f"Unknown live adapter: {adapter_name}")
    return fn(days=days, limit=limit)
