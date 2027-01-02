"""Turn live enriched Puget Sound permits into contractor-ready digests, CSVs, and HTML previews."""
from __future__ import annotations

import csv
import html
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from .config import get_settings
from .live_sources import infer_county, is_residential_record
from .scoring import annotate_leads, is_public_agency_permit

NOISE_TITLES = (
    "row street use",
    "row franchise",
    "row single family",
    "right of way",
    "right-of-way",
    "oversized load",
    "reasonable accommodation",
    "special event",
    "banner",
    "film permit",
    "block party",
    "tree removal",
    "removal of two existing trees",
    "programmatic vegetation",
    "vegetation management",
    "predevelopment services",
    "preapplication conference",
    "pre-application",
    "shoreline exemption",
    "peer review",
    "third party",
    "utility extension",
    "utility extensions",
    "critical area",
    "boundary line",
    "lot line",
    "binding site plan",
    "wireless",
    "small cell",
    "cell tower",
    "antenna",
    "sign permit",
)

CSV_COLUMNS = [
    "lead_score",
    "county",
    "city",
    "permit_number",
    "filed_date",
    "status",
    "early_stage",
    "owner_builder",
    "absentee_owner",
    "owner_name",
    "contractor",
    "gc_phone",
    "gc_principal",
    "gc_license",
    "site_address",
    "zip",
    "mailing_address",
    "est_project_cost",
    "assessed_property_value",
    "lot_sqft",
    "zoning",
    "present_use",
    "trade_tags",
    "pitch_angle",
    "project_summary",
    "permit_url",
    "assessor_url",
    "maps_url",
]


def _is_noise_permit(p: dict) -> bool:
    blob = f"{p.get('title', '')} {p.get('summary', '')}".lower()
    return any(tok in blob for tok in NOISE_TITLES)


def _is_trivial_otc(p: dict) -> bool:
    """Over-the-counter 'No Plan Review' permits with no valuation (1 outlet/toilet/charger)."""
    title_l = str(p.get("title") or "").lower()
    return "no plan review" in title_l and float(p.get("valuation") or 0.0) <= 0.0


def _site_dedupe_key(p: dict) -> str:
    city = str(p.get("city") or p.get("source") or "").strip().lower()
    parcel = "".join(ch for ch in str(p.get("parcel_number") or "") if ch.isdigit())
    if len(parcel) >= 8:
        return f"{city}:pin:{parcel}"
    addr = " ".join(str(p.get("address") or "").upper().split())
    if addr:
        return f"{city}:addr:{addr}"
    return f"{city}:id:{p.get('id', '')}"


def _consolidate_site_permits(ranked_city_items: list[dict]) -> list[dict]:
    """Merge multi-permit filings on the exact same parcel/address into 1 rich lead."""
    grouped: dict[str, list[dict]] = {}
    order: list[str] = []
    for p in ranked_city_items:
        key = _site_dedupe_key(p)
        if key not in grouped:
            grouped[key] = []
            order.append(key)
        grouped[key].append(p)

    consolidated: list[dict] = []
    for key in order:
        items = grouped[key]
        primary = dict(items[0])
        if len(items) > 1:
            merged_tags: list[str] = []
            seen_tags: set[str] = set()
            for it in items:
                for t in it.get("tags") or []:
                    if t not in seen_tags:
                        seen_tags.add(t)
                        merged_tags.append(t)
            primary["tags"] = merged_tags
            extra = len(items) - 1
            suffix = f" (+{extra} related permit{'s' if extra > 1 else ''} on site)"
            if suffix not in str(primary.get("title") or ""):
                primary["title"] = f"{primary.get('title', '')}{suffix}"
        consolidated.append(primary)
    return consolidated


def filter_and_rank(
    permits: list[dict],
    *,
    trade: str = "all",
    min_value: float = 0.0,
    max_value: float = 0.0,
    early_only: bool = True,
    residential_only: bool = False,
    exclude_public_agencies: bool = True,
    dedupe_by_site: bool = True,
    limit: int = 30,
) -> list[dict]:
    trade_norm = (trade or "all").strip().lower()
    filtered = []
    for p in permits:
        if _is_noise_permit(p):
            continue
        if exclude_public_agencies and is_public_agency_permit(p):
            continue
        if early_only and p.get("early_stage") is False:
            continue
        # Guardrail: never flag commercial/institutional/mega-parcels as residential owner-builders
        if p.get("owner_builder") and (not is_residential_record(p) or float(p.get("assessed_value") or 0.0) >= 8_000_000):
            p["owner_builder"] = False
            p["tags"] = [t for t in (p.get("tags") or []) if t != "owner_builder"]
        if residential_only and not is_residential_record(p):
            continue
        val = float(p.get("valuation") or 0.0)
        tags = set(p.get("tags") or [])
        substantive_unlisted = bool(p.get("valuation_unlisted")) and bool(
            tags & {"adu", "new_build", "remodel", "commercial_ti", "foundation", "hvac", "roof", "solar"}
        )
        if min_value > 0 and _is_trivial_otc(p):
            continue
        if (
            min_value > 0
            and val < min_value
            and not p.get("owner_builder")
            and "pre_construction" not in tags
            and not substantive_unlisted
        ):
            continue
        if max_value > 0 and val > max_value:
            continue
        if trade_norm != "all" and trade_norm not in tags:
            continue
        filtered.append(p)

    annotate_leads(filtered)

    # Rank within each city by composite lead_score, then valuation, then parcel wealth
    def _rank_key(p: dict):
        return (
            int(p.get("lead_score") or 0),
            float(p.get("valuation") or 0.0),
            float(p.get("assessed_value") or 0.0),
            str(p.get("filed") or ""),
        )

    by_city: dict[str, list[dict]] = defaultdict(list)
    for p in filtered:
        if not p.get("county"):
            p["county"] = infer_county(str(p.get("source") or ""), str(p.get("city") or ""))
        by_city[p.get("city") or p.get("source", "Other")].append(p)
    for city_key, items in list(by_city.items()):
        items.sort(key=_rank_key, reverse=True)
        if dedupe_by_site:
            by_city[city_key] = _consolidate_site_permits(items)

    # County-first round-robin across cities so every WA county gets fair representation
    by_county: dict[str, list[dict]] = {}
    cities_per_county: dict[str, list[str]] = defaultdict(list)
    for city_key, items in by_city.items():
        if not items:
            continue
        cty = str(items[0].get("county") or "Other")
        cities_per_county[cty].append(city_key)

    for cty, c_names in cities_per_county.items():
        c_names.sort()
        interleaved: list[dict] = []
        c_idx = 0
        while True:
            progressed = False
            for cn in c_names:
                if c_idx < len(by_city[cn]):
                    interleaved.append(by_city[cn][c_idx])
                    progressed = True
            if not progressed:
                break
            c_idx += 1
        by_county[cty] = interleaved

    selected: list[dict] = []
    county_names = sorted(by_county)
    idx = 0
    while len(selected) < limit and county_names:
        progressed = False
        for cty in county_names:
            if idx < len(by_county[cty]) and len(selected) < limit:
                selected.append(by_county[cty][idx])
                progressed = True
        if not progressed:
            break
        idx += 1

    selected.sort(key=_rank_key, reverse=True)
    return selected


def write_leads_csv(permits: list[dict], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for p in permits:
            writer.writerow(
                {
                    "lead_score": p.get("lead_score", ""),
                    "county": p.get("county", ""),
                    "city": p.get("city", ""),
                    "permit_number": p.get("id", ""),
                    "filed_date": p.get("filed", ""),
                    "status": p.get("status", ""),
                    "early_stage": "yes" if p.get("early_stage", True) else "no",
                    "owner_builder": "yes" if p.get("owner_builder") else "no",
                    "absentee_owner": "yes" if p.get("absentee_owner") else "no",
                    "owner_name": p.get("owner_name", ""),
                    "contractor": p.get("contractor", ""),
                    "gc_phone": p.get("gc_phone", ""),
                    "gc_principal": p.get("gc_principal", ""),
                    "gc_license": p.get("gc_license", ""),
                    "site_address": p.get("address", ""),
                    "zip": p.get("zip", ""),
                    "mailing_address": p.get("mailing_address", ""),
                    "est_project_cost": int(p["valuation"]) if p.get("valuation") else "",
                    "assessed_property_value": int(p["assessed_value"]) if p.get("assessed_value") else "",
                    "lot_sqft": p.get("lot_sqft") or "",
                    "zoning": p.get("zoning", ""),
                    "present_use": p.get("present_use", ""),
                    "trade_tags": ",".join(p.get("tags") or []),
                    "pitch_angle": p.get("pitch_angle", ""),
                    "project_summary": p.get("summary", ""),
                    "permit_url": p.get("url", ""),
                    "assessor_url": p.get("assessor_url", ""),
                    "maps_url": p.get("maps_url", ""),
                }
            )
    return path


def render_plain_digest(
    permits: list[dict],
    *,
    days: int = 14,
    trade: str = "all",
    min_value: float = 0.0,
    max_value: float = 0.0,
    early_only: bool = True,
    source_errors: dict[str, str] | None = None,
) -> str:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    trade_label = "All Qualified Trades" if trade == "all" else trade.upper()
    by_city: dict[str, list[dict]] = defaultdict(list)
    for p in permits:
        by_city[p.get("city") or p.get("source", "Other").title()].append(p)

    total_val = sum(float(p.get("valuation") or 0.0) for p in permits)
    enriched_count = sum(1 for p in permits if float(p.get("assessed_value") or 0) > 0)
    owner_count = sum(1 for p in permits if p.get("owner_builder"))

    band = []
    if early_only:
        band.append("early/pre-hire stage only")
    if min_value > 0:
        band.append(f"min ${min_value:,.0f}")
    if max_value > 0:
        band.append(f"max ${max_value:,.0f}")

    lines = [
        f"Subject: BuildFilings Puget Sound Trade Leads ({today}, {len(permits)} leads, {trade_label})",
        "",
        "Hi,",
        "",
        f"Here are {len(permits)} recent building and land-use permits from the last {days} days "
        f"(pulled {today} from King, Snohomish, Pierce, Kitsap, and Clark County permit portals and assessor records).",
        f"Filters: {', '.join(band) if band else 'all active'} | Combined est. value: ${total_val:,.0f} | "
        f"{enriched_count} matched to county parcels"
        + (f" | {owner_count} owner-builder filings" if owner_count else "")
        + ".",
        "",
    ]

    if source_errors:
        lines.append("DEGRADED SOURCES THIS RUN (excluded cleanly):")
        for k, err in source_errors.items():
            lines.append(f"  - {k}: {err}")
        lines.append("")

    for city in sorted(by_city):
        items = by_city[city]
        lines.append(f"=== {city.upper()} ({len(items)}) ===")
        lines.append("")
        for p in items:
            val = float(p.get("valuation") or 0.0)
            val_str = f"Est. ${val:,.0f}" if val > 0 else "Project val. unlisted"
            ob = " [OWNER-BUILDER]" if p.get("owner_builder") else ""
            sc = f" [Score {p['lead_score']}/100]" if p.get("lead_score") else ""
            tags = ", ".join(p.get("tags") or [])
            lines.append(f"[{p.get('source','')}] {p.get('title','')} ({val_str}){ob}{sc}")
            if p.get("pitch_angle"):
                lines.append(f"  Angle:    {p['pitch_angle']}")
            meta = []
            if p.get("owner_name"):
                meta.append(f"Owner: {p['owner_name']}")
            if p.get("gc_phone"):
                who = f", {p['gc_principal']}" if p.get("gc_principal") else ""
                meta.append(f"GC Phone: {p['gc_phone']}{who}")
            if float(p.get("assessed_value") or 0) > 0:
                meta.append(f"Assessed Home/Parcel: ${float(p['assessed_value']):,.0f}")
            if p.get("lot_sqft"):
                meta.append(f"Lot: {int(p['lot_sqft']):,} sq ft")
            if p.get("zoning"):
                meta.append(f"Zone: {p['zoning']}")
            if p.get("absentee_owner") and p.get("mailing_address"):
                meta.append(f"Mail To: {p['mailing_address']}")
            if meta:
                lines.append("  Property: " + " | ".join(meta))
            lines.append(f"  Tags: {tags}")
            if p.get("summary"):
                lines.append(f"  {p['summary']}")
            if p.get("url"):
                lines.append(f"  Permit:   {p['url']}")
            if p.get("assessor_url"):
                lines.append(f"  Assessor: {p['assessor_url']}")
            if p.get("maps_url"):
                lines.append(f"  Map:      {p['maps_url']}")
            lines.append("")

    price_lbl = get_settings().price_label
    lines += [
        "--",
        "The companion CSV imports directly into Lob, PostGrid, Click2Mail, or your CRM.",
        f"Want this filtered to your trade and ZIP codes every Monday for {price_lbl}? Reply with your trade.",
        "",
        "Sourced from public city permit portals and county assessor APIs. Verify details independently before bidding.",
        "Email replies within 72 hours. No phone support. Cancel anytime.",
    ]
    return "\n".join(lines)


def render_html_preview(
    permits: list[dict],
    *,
    days: int = 14,
    trade: str = "all",
    min_value: float = 0.0,
    csv_filename: str = "",
    cta_url: str = "",
) -> str:
    settings = get_settings()
    price_lbl = settings.price_label
    resolved_cta = (cta_url or settings.cta_url or "").strip()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    total_val = sum(float(p.get("valuation") or 0.0) for p in permits)
    cities = sorted({p.get("city") or "Other" for p in permits})
    owner_count = sum(1 for p in permits if p.get("owner_builder"))
    enriched_count = sum(1 for p in permits if float(p.get("assessed_value") or 0) > 0)

    rows_html = []
    for p in permits:
        val = float(p.get("valuation") or 0.0)
        val_str = f"Est. ${val:,.0f}" if val > 0 else "Project val. unlisted"
        assessed = float(p.get("assessed_value") or 0.0)
        city = html.escape(str(p.get("city") or ""))
        title = html.escape(str(p.get("title") or ""))
        filed = html.escape(str(p.get("filed") or ""))
        summary = html.escape(str(p.get("summary") or ""))
        url = html.escape(str(p.get("url") or "#"))
        assessor_url = html.escape(str(p.get("assessor_url") or ""))

        prop_bits = []
        if p.get("gc_phone"):
            prop_bits.append(f'<b>GC Phone:</b> <a href="tel:{html.escape(str(p["gc_phone"]))}">{html.escape(str(p["gc_phone"]))}</a>')
        if p.get("owner_name"):
            prop_bits.append(f"<b>Owner:</b> {html.escape(str(p['owner_name']))}")
        if assessed > 0:
            prop_bits.append(f"<b>Assessed Value:</b> ${assessed:,.0f}")
        if p.get("lot_sqft"):
            prop_bits.append(f"<b>Lot:</b> {int(p['lot_sqft']):,} sq ft")
        if p.get("zoning"):
            prop_bits.append(f"<b>Zoning:</b> {html.escape(str(p['zoning']))}")
        if p.get("maps_url"):
            prop_bits.append(f'<a href="{html.escape(str(p["maps_url"]))}" target="_blank" rel="noopener">Google Maps</a>')
        if assessor_url:
            prop_bits.append(f'<a href="{assessor_url}" target="_blank" rel="noopener">County Assessor</a>')
        prop_html = f'<div class="prop">{" &middot; ".join(prop_bits)}</div>' if prop_bits else ""

        score_val = int(p.get("lead_score") or 0)
        score_cls = "score top" if score_val >= 75 else ("score strong" if score_val >= 55 else "score")
        score_badge = f'<span class="{score_cls}">BidScore {score_val}</span>' if score_val else ""
        ob_label = '<span class="ob-note">Owner-builder</span>' if p.get("owner_builder") else ""
        pitch_html = f'<div class="pitch">{html.escape(str(p["pitch_angle"]))}</div>' if p.get("pitch_angle") else ""
        rows_html.append(
            f"""<article class="lead">
  <div class="lead-top">
    {score_badge}
    <span class="city">{city}</span>
    {ob_label}
    <span class="val">{val_str}</span>
    <span class="date">{filed}</span>
  </div>
  <h3><a href="{url}" target="_blank" rel="noopener">{title}</a></h3>
  {pitch_html}
  {prop_html}
  <p>{summary}</p>
</article>"""
        )

    csv_btn = (
        f'<a class="csv-btn" href="{html.escape(csv_filename)}" download>Download Mail-Merge CSV</a>'
        if csv_filename
        else ""
    )
    cta_btn = (
        f'<a class="cta-btn" href="{html.escape(resolved_cta)}" target="_blank" rel="noopener">Subscribe ({html.escape(price_lbl)})</a>'
        if resolved_cta
        else f'<a class="cta-btn" href="#subscribe-setup" onclick="event.preventDefault();alert(\'Set QUIET_CTA_URL to your live Stripe Payment Link and re-run live-digest.\');">Subscribe ({html.escape(price_lbl)})</a>'
    )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>BuildFilings | Puget Sound Enriched Trade Leads ({today})</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,600;9..144,700&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
  :root {{
    --surface:#F5F2EB; --surface-card:#FFFFFF; --surface-subtle:#EFECE3;
    --outline:#DDD7CB; --outline-strong:#8A8172;
    --primary:#102A23; --on-primary:#FFFDF9; --primary-soft:#1D4B3E;
    --secondary:#B8421A; --secondary-hover:#9A3512; --secondary-container:#FDF1EC; --on-secondary-container:#9A3512;
    --on-surface:#1A1F1D; --on-surface-muted:#47524E;
    --call-container:#E3F3EC; --on-call-container:#124832;
    --serif:"Fraunces",Georgia,"Times New Roman",serif;
    --sans:"Plus Jakarta Sans",system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
  }}
  *, *::before, *::after {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:var(--sans); font-size:1rem; background:var(--surface); color:var(--on-surface); line-height:1.55; }}
  .wrap {{ max-width:960px; margin:0 auto; padding:2rem 1.25rem 4rem; }}
  .hero {{ border-bottom:1px solid var(--outline); padding-bottom:1.25rem; margin-bottom:1.5rem; }}
  h1 {{ margin:0 0 .45rem; font-family:var(--serif); font-size:clamp(1.65rem,3vw,2.15rem); letter-spacing:-.025em; line-height:1.15; text-wrap:balance; }}
  .sub {{ color:var(--on-surface-muted); margin:0 0 1rem; max-width:65ch; }}
  .stats {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(160px,1fr)); gap:.75rem; margin:1rem 0 0; }}
  .stat {{ background:var(--surface-card); border:1px solid var(--outline); border-radius:8px; padding:.85rem 1rem; }}
  .stat strong {{ display:block; font-variant-numeric:tabular-nums; font-feature-settings:"tnum" 1; font-size:1.25rem; color:var(--on-surface); }}
  .stat span {{ font-size:.875rem; color:var(--on-surface-muted); }}
  .cta-box {{ background:var(--secondary-container); border:1px solid var(--outline); border-left:5px solid var(--secondary); border-radius:12px; padding:1rem 1.25rem; display:flex; align-items:center; justify-content:space-between; gap:1rem; flex-wrap:wrap; margin-bottom:1.5rem; }}
  .cta-actions {{ display:flex; gap:.6rem; flex-wrap:wrap; }}
  .cta-btn {{ background:var(--secondary); color:var(--on-primary); font-weight:600; text-decoration:none; padding:.7rem 1.2rem; border-radius:8px; min-height:48px; display:inline-flex; align-items:center; }}
  .cta-btn:hover {{ background:var(--secondary-hover); }}
  .csv-btn {{ background:var(--surface-card); color:var(--on-surface); border:1px solid var(--outline-strong); font-weight:600; text-decoration:none; padding:.7rem 1.1rem; border-radius:8px; min-height:48px; display:inline-flex; align-items:center; }}
  .ledger {{ background:var(--surface-card); border:1px solid var(--outline); border-radius:12px; overflow:hidden; }}
  .lead {{ padding:1.15rem 1.25rem; border-bottom:1px solid var(--outline); }}
  .lead:nth-child(n+4) {{ content-visibility:auto; contain-intrinsic-size:auto none auto 220px; }}
  .lead:last-child {{ border-bottom:0; }}
  .lead-top {{ display:flex; align-items:center; gap:.65rem; font-size:.875rem; color:var(--on-surface-muted); margin-bottom:.4rem; flex-wrap:wrap; font-variant-numeric:tabular-nums; }}
  .city {{ font-weight:700; color:var(--on-surface); }}
  .ob-note {{ color:var(--on-secondary-container); font-weight:700; }}
  .val {{ font-variant-numeric:tabular-nums; font-feature-settings:"tnum" 1; font-weight:700; color:var(--on-surface); }}
  .score {{ background:var(--surface-subtle); color:var(--on-surface-muted); padding:2px 8px; border-radius:6px; font-weight:700; font-size:.875rem; font-variant-numeric:tabular-nums; }}
  .score.top {{ background:var(--primary); color:var(--on-primary); }}
  .score.strong {{ background:var(--call-container); color:var(--on-call-container); }}
  .pitch {{ font-size:1rem; color:var(--on-surface); margin:.25rem 0 .45rem; font-weight:500; }}
  .lead h3 {{ margin:0 0 .35rem; font-family:var(--serif); font-size:1.25rem; line-height:1.25; }}
  .lead h3 a {{ color:var(--on-surface); text-decoration:none; }}
  .lead h3 a:hover {{ color:var(--secondary-hover); text-decoration:underline; }}
  .prop {{ font-size:.875rem; color:var(--on-surface); border-top:1px solid var(--outline); padding:.55rem 0; margin:.5rem 0; font-variant-numeric:tabular-nums; }}
  .prop a {{ color:var(--primary-soft); font-weight:600; }}
  .lead p {{ margin:0; color:var(--on-surface-muted); font-size:.875rem; }}
  footer {{ margin-top:2rem; padding-top:1rem; border-top:1px solid var(--outline); color:var(--on-surface-muted); font-size:.875rem; }}
</style>
</head>
<body>
<div class="wrap">
  <section class="hero">
    <h1>BuildFilings: Puget Sound Enriched Trade Leads</h1>
    <p class="sub">Prepared {today}. Early-stage building and land-use permits from {", ".join(cities)}, joined to King, Snohomish, Pierce, Kitsap, and Clark County Assessor records (appraised value, lot size, zoning, and business owner or tax mailing details).</p>
    <div class="stats">
      <div class="stat"><strong>{len(permits)}</strong><span>Active permits</span></div>
      <div class="stat"><strong>{enriched_count}</strong><span>Matched to county parcels</span></div>
      <div class="stat"><strong>{owner_count}</strong><span>Owner-builder filings</span></div>
      <div class="stat"><strong>${total_val:,.0f}</strong><span>Combined est. value</span></div>
    </div>
  </section>

  <div class="cta-box">
    <div>
      <strong>Get new permits filtered to your trades and ZIP codes</strong>
      <div style="color:var(--on-surface-muted);font-size:.875rem;">Email digest with CSV attached ({html.escape(price_lbl)}, cancel anytime).</div>
    </div>
    <div class="cta-actions">
      {csv_btn}
      {cta_btn}
    </div>
  </div>

  <div class="ledger">
    {"".join(rows_html) if rows_html else '<p style="padding:1rem;color:var(--on-surface-muted)">No permits matched this filter.</p>'}
  </div>

  <footer>
    Sourced from official King, Snohomish, Pierce, Kitsap, and Clark County municipal/county permit feeds, county assessor records, and WA L&amp;I open-data APIs. Informational only; verify permit details and TCPA/DNC compliance independently before contacting any business.
  </footer>
</div>
</body>
</html>
"""
