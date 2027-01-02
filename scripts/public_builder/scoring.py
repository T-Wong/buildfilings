"""Lead quality scoring (0-100), non-biddable agency filtering, and pitch angle synthesis."""
from __future__ import annotations

from datetime import datetime, timezone
import re
import urllib.parse

PUBLIC_AGENCY_MARKERS = (
    "city of seattle",
    "city of tacoma",
    "city of bellevue",
    "city of kirkland",
    "city of kent",
    "city of everett",
    "city of lynnwood",
    "city of vancouver",
    "city of camas",
    "city of bremerton",
    "city of poulsbo",
    "king county",
    "pierce county",
    "snohomish county",
    "kitsap county",
    "clark county",
    "sound transit",
    "community transit",
    "kitsap transit",
    "c-tran",
    "port of seattle",
    "port of tacoma",
    "port of everett",
    "port of bremerton",
    "port of vancouver",
    "wsdot",
    "washington state department",
    "university of washington",
    "seattle public schools",
    "tacoma public schools",
    "bellevue school district",
    "lake washington school district",
    "kent school district",
    "puyallup school district",
    "peninsula school district",
    "everett school district",
    "edmonds school district",
    "central kitsap school",
    "north kitsap school",
    "south kitsap school",
    "vancouver public schools",
    "evergreen school district",
    "camas school district",
    "battle ground school",
    "clark public utilities",
    "metro parks",
    "city parks",
    "county parks",
    "state parks",
    "parks & recreation",
    "parks and recreation",
    "government",
    "municipal",
    "public works",
    "school district",
    "schl dist",
    "water district",
    "sewer district",
    "mental health services",
    "fire station",
    "fire dist",
    "fire district",
    "public utility",
    "facilities maintenance",
    "housing authority",
)

HIGH_MARGIN_TRADES = {"adu", "foundation", "remodel", "hvac", "solar", "roof", "commercial_ti", "new_build"}
MULTI_TRADE_SCOPES = {"new_build", "adu", "remodel", "commercial_ti"}

SPECIALTY_CONTRACTOR_PATTERNS: dict[str, re.Pattern[str]] = {
    "roof": re.compile(r"\b(roof|roofing|shingle|gutter)\b", re.IGNORECASE),
    "hvac": re.compile(r"\b(hvac|heating|cooling|air\s+conditioning|mechanical|furnace|climate)\b", re.IGNORECASE),
    "electrical": re.compile(r"\b(electric|electrical|wiring|lighting|solar)\b", re.IGNORECASE),
    "plumbing": re.compile(r"\b(plumb|plumbing|sewer|drain|rooter|pipe)\b", re.IGNORECASE),
    "foundation": re.compile(r"\b(concrete|foundation|paving|excavat|shoring|masonry)\b", re.IGNORECASE),
}

# Which subcontractor trades can realistically bid on a given project scope
SCOPE_TO_SUB_TRADES: dict[str, tuple[str, ...]] = {
    "new_build": ("roof", "electrical", "hvac", "plumbing", "foundation", "remodel"),
    "adu": ("roof", "electrical", "hvac", "plumbing", "foundation", "remodel", "adu"),
    "commercial_ti": ("electrical", "hvac", "plumbing", "commercial_ti"),
    "remodel": ("electrical", "hvac", "plumbing", "remodel"),
    "pre_construction": ("pre_construction", "foundation", "new_build"),
}


def detect_contractor_specialty(contractor_name: str) -> str:
    """Return the specialty trade key if the listed contractor is a single-trade specialty company (e.g. Matrix Roofing)."""
    name = (contractor_name or "").strip()
    if not name:
        return ""
    # General contractors often include 'Builders', 'Construction', 'Homes', 'General'
    if re.search(r"\b(general\s+contract|home\s*builder|custom\s+homes|homes\s+inc|homes\s+llc)\b", name, re.IGNORECASE):
        return ""
    for trade_key, rx in SPECIALTY_CONTRACTOR_PATTERNS.items():
        if rx.search(name):
            return trade_key
    return ""


def compute_sub_trades(p: dict) -> list[str]:
    """Return trade filters where this permit is a genuine subcontracting or direct opportunity (excluding rival specialty subs)."""
    tags = set(p.get("tags") or [])
    val = float(p.get("valuation") or 0.0)
    contractor = str(p.get("contractor") or p.get("applicant_name") or "").strip()
    specialty = detect_contractor_specialty(contractor)
    is_ob = bool(p.get("owner_builder"))

    out: list[str] = []
    seen: set[str] = set()

    def _add(t: str) -> None:
        if t and t not in seen:
            seen.add(t)
            out.append(t)

    # 1. Multi-trade GC / builder-led builds hire every downstream sub trade!
    for scope_tag, downstream in SCOPE_TO_SUB_TRADES.items():
        if scope_tag in tags:
            _add(scope_tag)
            for dt in downstream:
                if dt != specialty:
                    _add(dt)
    # Major additions / $100k+ remodels also need roofing & foundation subs
    if "remodel" in tags and (val >= 100_000 or "addition" in f"{p.get('title','')} {p.get('summary','')}".lower()):
        for dt in ("roof", "foundation"):
            if dt != specialty:
                _add(dt)

    # 2. Direct single-trade permits (include if owner-builder or no rival specialty contractor in the exact same trade)
    for direct in ("roof", "hvac", "electrical", "plumbing", "foundation", "solar", "fence_deck", "pool", "adu", "remodel", "commercial_ti", "new_build", "pre_construction"):
        if direct in tags:
            if is_ob or not specialty or specialty != direct:
                _add(direct)

    return out if (out or specialty) else list(tags)


def is_public_agency_permit(p: dict) -> bool:
    """Filter out government/institutional projects that small local trades can't cold-bid."""
    if p.get("tax_exempt"):
        return True
    blob = " ".join(
        str(p.get(k) or "")
        for k in ("owner_name", "applicant_name", "contractor", "permit_class", "summary", "title")
    ).lower()
    if "institutional" in (p.get("permit_class") or "").lower():
        return True
    return any(marker in blob for marker in PUBLIC_AGENCY_MARKERS)


def score_lead(p: dict) -> tuple[int, list[str], str]:
    """Compute a 0-100 bid-worthiness score focused on actionable builder access, scope, budget, stage, and freshness."""
    score = 0
    reasons: list[str] = []
    tags = set(p.get("tags") or [])
    val = float(p.get("valuation") or 0.0)
    assessed = float(p.get("assessed_value") or 0.0)
    contractor = str(p.get("contractor") or p.get("applicant_name") or "").strip()
    specialty = detect_contractor_specialty(contractor)
    is_multi_trade = bool(tags & MULTI_TRADE_SCOPES)

    # 1. Decision-maker & direct contact path (up to 28 pts)
    if p.get("gc_phone"):
        if specialty and not is_multi_trade:
            score += 12
            reasons.append("specialty contractor phone matched")
        else:
            score += 28
            reasons.append("active WA L&I builder phone matched")
    elif p.get("owner_builder"):
        score += 22
        reasons.append("residential owner-builder (no GC listed)")
    elif contractor or p.get("owner_name"):
        score += 14
        reasons.append("business entity identified")
    if p.get("absentee_owner"):
        score += 6
        reasons.append("off-site owner mailing address")

    # 2. Biddable project scope (up to 22 pts)
    if is_multi_trade:
        score += 22
        reasons.append("multi-trade build scope")
    elif "pre_construction" in tags:
        score += 20
        reasons.append("early land-use filing")
    elif tags & HIGH_MARGIN_TRADES:
        score += 12
        reasons.append("active trade scope")
    else:
        score += 6

    # 3. Published construction budget (up to 22 pts)
    if 75_000 <= val <= 1_800_000:
        score += 22
        reasons.append(f"${val:,.0f} local crew budget")
    elif val > 1_800_000:
        score += 16
        reasons.append(f"${val:,.0f} major project")
    elif 25_000 <= val < 75_000:
        score += 14
        reasons.append(f"${val:,.0f} project budget")
    elif is_multi_trade or "pre_construction" in tags:
        score += 8
        reasons.append("budget unlisted on portal")

    # 4. Construction stage & timing (up to 14 pts + 6 status-flip bonus)
    st = str(p.get("status") or "").strip().lower()
    if p.get("status_changed"):
        score += 18
        reasons.append("permit status just changed")
    elif p.get("early_stage", True) and "issued" not in st:
        score += 14
        reasons.append("pre-issue / plan review")
    elif p.get("early_stage", True):
        score += 9
        reasons.append("active issued permit")

    # 5. Filing freshness (up to 8 pts)
    filed = str(p.get("filed") or "")
    if len(filed) >= 10:
        try:
            dt = datetime.strptime(filed[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
            age_days = (datetime.now(timezone.utc) - dt).days
            if age_days <= 7:
                score += 8
                reasons.append("filed within 7 days")
            elif age_days <= 14:
                score += 5
                reasons.append("filed within 14 days")
            elif age_days <= 30:
                score += 2
        except ValueError:
            pass

    # 6. Assessed parcel value (modest tie-breaker, capped at 6 pts so $100M office parcels never distort rank)
    if assessed >= 750_000:
        score += 6
        reasons.append(f"${assessed:,.0f} assessed parcel")
    elif assessed >= 450_000:
        score += 3
        reasons.append(f"${assessed:,.0f} assessed parcel")

    score = max(0, min(100, score))

    # Synthesize a plain, direct estimator note (humanized, no hype or em-dashes)
    city = p.get("city") or "local"
    if p.get("gc_phone") and p.get("contractor"):
        pitch = f"Builder on file: {p['contractor']}. Active WA L&I phone {p['gc_phone']}."
    elif "pre_construction" in tags:
        pitch = f"Early {city} land-use review. Construction permits have not been issued yet."
    elif p.get("owner_builder") and assessed >= 750_000:
        pitch = f"Residential owner-builder filing on a ${assessed:,.0f} assessed {city} parcel (no GC listed)."
    elif p.get("owner_builder"):
        pitch = f"Residential owner-builder filing in {city} with no general contractor listed."
    elif val >= 200_000:
        pitch = f"${val:,.0f} {city} project currently in review."
    elif p.get("absentee_owner"):
        pitch = f"Off-site property owner in {city}. County tax mailing address differs from the job site."
    else:
        pitch = f"Active {city} building permit filing."

    return score, reasons, pitch


def _field(obj, key: str, default=""):
    if isinstance(obj, dict):
        val = obj.get(key, default)
    else:
        val = getattr(obj, key, default)
    return default if val is None else val


def _short_company(name: str) -> str:
    cleaned = re.sub(
        r"\b(LLC|L\.L\.C\.|INC|INCORPORATED|CORP|CORPORATION|CO|LTD|PLLC)\b\.?",
        "",
        str(name or ""),
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"[,.\s]+$", "", re.sub(r"\s+", " ", cleaned)).strip()
    if cleaned.isupper():
        return " ".join(w.capitalize() for w in cleaned.split())
    return cleaned


def synthesize_outreach_script(p) -> str:
    """Return a plain, natural text/call intro script tailored to a specific permit."""
    addr = str(_field(p, "address", "")).strip()
    title = str(_field(p, "title", "")).strip()
    if not addr and "—" in title:
        addr = title.split("—", 1)[1].split("(", 1)[0].strip()
    city = str(_field(p, "city", "") or _field(p, "source_key", "") or _field(p, "source", "")).strip()
    loc = f"{addr} in {city}".strip() if (addr and city) else (addr or city or "your upcoming project")

    owner_builder = bool(_field(p, "owner_builder", False))
    contractor = str(_field(p, "contractor", "")).strip()

    if contractor and not owner_builder and contractor.upper() not in ("OWNER", "SELF", "HOMEOWNER", "TBD", "N/A"):
        co = _short_company(contractor) or contractor
        return (
            f"Hi, I saw {co} listed on the permit at {loc}. "
            "We have a licensed crew nearby with room on the schedule. Mind if I send a quick quote for our scope?"
        )
    if owner_builder:
        return (
            f"Hi, I saw the permit filed for {loc}. "
            "We are a licensed local contractor nearby and would be happy to give you a straightforward quote "
            "if you are still lining up builders or trades."
        )
    return (
        f"Hi, I saw the recent project filing at {loc}. "
        "We are a licensed Puget Sound crew and would like to get on your bid list before work starts."
    )


def format_sms_href(phone: str, script: str = "") -> str:
    """Build a cross-platform iOS/Android sms: deep link pre-filled with the intro script."""
    digits = re.sub(r"\D", "", str(phone or ""))
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    if len(digits) != 10:
        return ""
    if script:
        return f"sms:+1{digits}?&body={urllib.parse.quote(script)}"
    return f"sms:+1{digits}"


def _short_money(amount: float) -> str:
    if amount >= 1_000_000:
        return f"${amount / 1_000_000:.1f}M"
    if amount >= 1_000:
        return f"${amount / 1_000:.0f}k"
    return f"${amount:,.0f}"


def bidscore_factors(p) -> list[str]:
    """Return up to 3 concise, plain-English badges explaining why a permit earned its BidScore."""
    factors: list[str] = []
    raw_tags = _field(p, "tags", None)
    if raw_tags is None:
        raw_tags = [t.strip() for t in str(_field(p, "tags_csv", "")).split(",") if t.strip()]
    tags = set(raw_tags or [])
    val = float(_field(p, "valuation", 0) or 0)
    assessed = float(_field(p, "assessed_value", 0) or 0)

    if _field(p, "status_changed", False):
        factors.append("Status just changed")
    if _field(p, "gc_phone", ""):
        factors.append("Active WA L&I phone")
    elif _field(p, "owner_builder", False):
        factors.append("Residential owner-builder")
    if "new_build" in tags:
        factors.append("New construction")
    elif "pre_construction" in tags:
        factors.append("Early land use")
    elif _field(p, "absentee_owner", False):
        factors.append("Off-site owner")
    if 75_000 <= val <= 1_800_000:
        factors.append(f"{_short_money(val)} budget")
    elif val > 1_800_000:
        factors.append(f"{_short_money(val)} major project")
    if assessed >= 750_000 and len(factors) < 3:
        factors.append(f"Assessed {_short_money(assessed)}")
    if not factors and _field(p, "early_stage", True):
        factors.append("Plan review")
    return factors[:3]


def annotate_leads(permits: list[dict]) -> list[dict]:
    for p in permits:
        sc, _reasons, pitch = score_lead(p)
        p["lead_score"] = sc
        p["pitch_angle"] = pitch
        p["score_factors"] = bidscore_factors(p)
        p["sub_trades"] = compute_sub_trades(p)
        p["contractor_specialty"] = detect_contractor_specialty(
            str(p.get("contractor") or p.get("applicant_name") or "")
        )
        script = synthesize_outreach_script(p)
        p["outreach_script"] = script
        p["sms_url"] = format_sms_href(str(p.get("gc_phone") or ""), script)
    return permits
