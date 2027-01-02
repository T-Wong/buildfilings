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
    "fire station",
    "fire dist",
    "fire district",
    "public utility",
    "facilities maintenance",
    "housing authority",
)

HIGH_MARGIN_TRADES = {"adu", "foundation", "remodel", "hvac", "solar", "roof", "commercial_ti", "new_build"}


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
    """Compute a 0-100 bid-worthiness score + human pitch angle for a contractor."""
    score = 10
    reasons: list[str] = []
    tags = set(p.get("tags") or [])
    val = float(p.get("valuation") or 0.0)
    assessed = float(p.get("assessed_value") or 0.0)

    if p.get("early_stage", True):
        score += 22
        reasons.append("early/pre-hire stage")
    if "pre_construction" in tags:
        score += 18
        reasons.append("pre-construction land-use trigger")
    if p.get("owner_builder"):
        score += 24
        reasons.append("owner-builder (no GC listed)")
    if p.get("absentee_owner"):
        score += 8
        reasons.append("off-site/investor mailing address")

    if 75_000 <= val <= 1_800_000:
        score += 20
        reasons.append(f"${val:,.0f} sweet-spot budget")
    elif 25_000 <= val < 75_000:
        score += 12
        reasons.append(f"${val:,.0f} budget")
    elif val > 1_800_000:
        score += 10
        reasons.append(f"${val:,.0f} major project")

    if assessed >= 1_000_000:
        score += 14
        reasons.append(f"${assessed:,.0f} parcel value")
    elif assessed >= 600_000:
        score += 8
        reasons.append(f"${assessed:,.0f} parcel value")

    matched_trades = sorted(tags & HIGH_MARGIN_TRADES)
    if matched_trades:
        score += 10
        reasons.append(f"trades: {', '.join(matched_trades[:3])}")

    filed = str(p.get("filed") or "")
    if len(filed) >= 10:
        try:
            dt = datetime.strptime(filed[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
            age_days = (datetime.now(timezone.utc) - dt).days
            if age_days <= 7:
                score += 6
                reasons.append("filed this week")
        except ValueError:
            pass

    if p.get("gc_phone"):
        score += 6
        reasons.append("direct WA L&I GC phone matched")

    score = max(0, min(100, score))

    # Synthesize a plain, direct estimator note (humanized, no hype or em-dashes)
    city = p.get("city") or "local"
    if "pre_construction" in tags:
        pitch = f"Early {city} land-use review. Construction permits have not been issued yet."
    elif p.get("owner_builder") and assessed >= 900_000:
        pitch = f"Owner-builder filing on a ${assessed:,.0f} {city} parcel with no general contractor listed."
    elif p.get("owner_builder"):
        pitch = f"Owner-builder filing in {city} with no general contractor listed."
    elif p.get("gc_phone") and p.get("contractor"):
        pitch = f"Listed builder: {p['contractor']}. Active WA L&I registry phone {p['gc_phone']}."
    elif p.get("absentee_owner"):
        pitch = f"Off-site property owner in {city}. County tax mailing address differs from the job site."
    elif val >= 200_000:
        pitch = f"${val:,.0f} {city} project currently in city plan review."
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
    if _field(p, "owner_builder", False):
        factors.append("Owner-builder")
    elif _field(p, "gc_phone", ""):
        factors.append("Active WA L&I phone")
    if "pre_construction" in tags:
        factors.append("Early land use")
    elif _field(p, "absentee_owner", False):
        factors.append("Off-site owner")
    if 75_000 <= val <= 1_800_000:
        factors.append(f"{_short_money(val)} sweet-spot budget")
    elif val > 1_800_000:
        factors.append(f"{_short_money(val)} major project")
    if assessed >= 1_000_000:
        factors.append(f"{_short_money(assessed)} parcel")
    elif assessed >= 600_000 and len(factors) < 3:
        factors.append(f"{_short_money(assessed)} parcel")
    if not factors and _field(p, "early_stage", True):
        factors.append("Early stage")
    return factors[:3]


def annotate_leads(permits: list[dict]) -> list[dict]:
    for p in permits:
        sc, _reasons, pitch = score_lead(p)
        p["lead_score"] = sc
        p["pitch_angle"] = pitch
        p["score_factors"] = bidscore_factors(p)
        script = synthesize_outreach_script(p)
        p["outreach_script"] = script
        p["sms_url"] = format_sms_href(str(p.get("gc_phone") or ""), script)
    return permits
