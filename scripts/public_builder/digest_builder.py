"""Turn live enriched Puget Sound permits into contractor-ready digests, CSVs, and HTML previews."""
from __future__ import annotations

import csv
import html
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from .config import get_settings
from .live_sources import is_residential_record
from .scoring import annotate_leads, is_public_agency_permit

NOISE_TITLES = (
    "row street use",
    "row franchise",
    "right of way",
    "oversized load",
    "reasonable accommodation",
    "special event",
    "banner",
    "film permit",
    "block party",
    "tree removal only",
    "sign permit",
)

CSV_COLUMNS = [
    "lead_score",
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
        by_city[p.get("city") or p.get("source", "Other")].append(p)
    for city_key, items in list(by_city.items()):
        items.sort(key=_rank_key, reverse=True)
        if dedupe_by_site:
            by_city[city_key] = _consolidate_site_permits(items)

    # Round-robin across cities so mega-projects in one city don't crowd out others
    selected: list[dict] = []
    city_names = sorted(by_city)
    idx = 0
    while len(selected) < limit and city_names:
        progressed = False
        for c in city_names:
            if idx < len(by_city[c]) and len(selected) < limit:
                selected.append(by_city[c][idx])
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
        f"(pulled {today} from Seattle, Bellevue, Tacoma, and King and Pierce County Assessor records).",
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
            who = f" ({html.escape(str(p['gc_principal']))})" if p.get("gc_principal") else ""
            prop_bits.append(f'<b>GC Phone:</b> <a href="tel:{html.escape(str(p["gc_phone"]))}">{html.escape(str(p["gc_phone"]))}</a>{who}')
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
        prop_html = f'<div class="prop">{" · ".join(prop_bits)}</div>' if prop_bits else ""

        badges = "".join(
            f'<span class="tag{" ob" if t == "owner_builder" else ""}">{html.escape(t)}</span>'
            for t in (p.get("tags") or [])[:6]
        )
        score_badge = f'<span class="score">Score {int(p["lead_score"])}</span>' if p.get("lead_score") else ""
        pitch_html = f'<div class="pitch">{html.escape(str(p["pitch_angle"]))}</div>' if p.get("pitch_angle") else ""
        rows_html.append(
            f"""<article class="lead">
  <div class="lead-top">
    <span class="city">{city}</span>
    {score_badge}
    <span class="val">{val_str}</span>
    <span class="date">{filed}</span>
  </div>
  <h3><a href="{url}" target="_blank" rel="noopener">{title}</a></h3>
  {pitch_html}
  {prop_html}
  <p>{summary}</p>
  <div class="tags">{badges}</div>
</article>"""
        )

    csv_btn = (
        f'<a class="csv-btn" href="{html.escape(csv_filename)}" download>Download Mail-Merge CSV</a>'
        if csv_filename
        else ""
    )
    cta_btn = (
        f'<a class="cta-btn" href="{html.escape(resolved_cta)}" target="_blank" rel="noopener">Subscribe — {html.escape(price_lbl)}</a>'
        if resolved_cta
        else f'<a class="cta-btn" href="#subscribe-setup" onclick="event.preventDefault();alert(\'Set QUIET_CTA_URL to your live Stripe Payment Link and re-run live-digest.\');">Subscribe — {html.escape(price_lbl)}</a>'
    )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>BuildFilings | Puget Sound Enriched Trade Leads ({today})</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
  :root {{ --sheet:#F6F7F4; --surface:#FFFFFF; --rule:#D6DCE4; --ink:#111827; --muted:#4B5563; --blue:#154B82; --blue-tint:#EAF2FA; --ok:#14532D; --ok-bg:#DCFCE7; --amber:#92400E; --amber-bg:#FEF3C7; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:"IBM Plex Sans",system-ui,-apple-system,"Segoe UI",Roboto,sans-serif; background:var(--sheet); color:var(--ink); line-height:1.55; }}
  .wrap {{ max-width:960px; margin:0 auto; padding:2rem 1.25rem 4rem; }}
  .hero {{ border-bottom:1px solid var(--rule); padding-bottom:1.5rem; margin-bottom:1.5rem; }}
  h1 {{ margin:0 0 .45rem; font-size:clamp(1.6rem,3vw,2.1rem); letter-spacing:-.025em; line-height:1.2; }}
  .sub {{ color:var(--muted); margin:0 0 1.2rem; max-width:68ch; }}
  .stats {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(160px,1fr)); gap:.75rem; margin:1.1rem 0 0; }}
  .stat {{ background:var(--surface); border:1px solid var(--rule); border-radius:6px; padding:.85rem 1rem; }}
  .stat strong {{ display:block; font-family:"IBM Plex Mono",monospace; font-variant-numeric:tabular-nums; font-size:1.3rem; color:var(--ink); }}
  .stat span {{ font-size:.82rem; color:var(--muted); }}
  .cta-box {{ background:var(--blue-tint); border:1px solid #B7CFE8; border-left:4px solid var(--blue); border-radius:6px; padding:1rem 1.25rem; display:flex; align-items:center; justify-content:space-between; gap:1rem; flex-wrap:wrap; margin-bottom:1.5rem; }}
  .cta-actions {{ display:flex; gap:.6rem; flex-wrap:wrap; }}
  .cta-btn {{ background:var(--blue); color:#fff; font-weight:600; text-decoration:none; padding:.7rem 1.2rem; border-radius:6px; min-height:44px; display:inline-flex; align-items:center; }}
  .csv-btn {{ background:var(--surface); color:var(--ink); border:1px solid #94A3B8; font-weight:600; text-decoration:none; padding:.7rem 1.1rem; border-radius:6px; min-height:44px; display:inline-flex; align-items:center; }}
  .ledger {{ background:var(--surface); border:1px solid var(--rule); border-radius:6px; overflow:hidden; }}
  .lead {{ padding:1rem 1.2rem; border-bottom:1px solid var(--rule); }}
  .lead:last-child {{ border-bottom:0; }}
  .lead-top {{ display:flex; align-items:center; gap:.65rem; font-size:.82rem; color:var(--muted); margin-bottom:.35rem; flex-wrap:wrap; }}
  .city {{ font-family:"IBM Plex Mono",monospace; font-weight:600; color:var(--blue); background:var(--blue-tint); padding:.1rem .45rem; border-radius:4px; }}
  .val {{ font-family:"IBM Plex Mono",monospace; font-variant-numeric:tabular-nums; font-weight:600; color:var(--ink); }}
  .score {{ background:var(--ok-bg); color:var(--ok); padding:.1rem .45rem; border-radius:4px; font-weight:600; font-family:"IBM Plex Mono",monospace; font-size:.76rem; }}
  .pitch {{ font-size:.9rem; color:var(--ink); margin:.25rem 0 .45rem; }}
  .lead h3 {{ margin:0 0 .3rem; font-size:1.02rem; }}
  .lead h3 a {{ color:var(--ink); text-decoration:none; }}
  .lead h3 a:hover {{ color:var(--blue); text-decoration:underline; }}
  .prop {{ font-size:.83rem; color:var(--ink); background:var(--sheet); border:1px solid var(--rule); border-radius:5px; padding:.45rem .7rem; margin:.4rem 0 .55rem; }}
  .prop a {{ color:var(--blue); font-weight:600; }}
  .lead p {{ margin:0 0 .6rem; color:var(--muted); font-size:.9rem; }}
  .tags {{ display:flex; gap:.4rem; flex-wrap:wrap; }}
  .tag {{ font-size:.74rem; background:#EFF2F6; color:var(--muted); padding:.15rem .5rem; border-radius:4px; font-family:"IBM Plex Mono",monospace; }}
  .tag.ob {{ background:var(--amber-bg); color:var(--amber); font-weight:600; }}
  footer {{ margin-top:2rem; padding-top:1rem; border-top:1px solid var(--rule); color:var(--muted); font-size:.84rem; }}
</style>
</head>
<body>
<div class="wrap">
  <section class="hero">
    <h1>BuildFilings: Puget Sound Enriched Trade Leads</h1>
    <p class="sub">Updated {today}. Early-stage building and land-use permits from {", ".join(cities)}, joined to King and Pierce County Assessor records (appraised value, lot size, zoning, and public owner or tax mailing details).</p>
    <div class="stats">
      <div class="stat"><strong>{len(permits)}</strong><span>Active permits</span></div>
      <div class="stat"><strong>{enriched_count}</strong><span>Matched to county parcels</span></div>
      <div class="stat"><strong>{owner_count}</strong><span>Owner-builder filings</span></div>
      <div class="stat"><strong>${total_val:,.0f}</strong><span>Combined est. value</span></div>
    </div>
  </section>

  <div class="cta-box">
    <div>
      <strong>Get this filtered to your trade and ZIP codes every Monday</strong>
      <div style="color:var(--muted);font-size:.88rem;">Weekly email digest with CSV attached ({html.escape(price_lbl)}, cancel anytime).</div>
    </div>
    <div class="cta-actions">
      {csv_btn}
      {cta_btn}
    </div>
  </div>

  <div class="ledger">
    {"".join(rows_html) if rows_html else '<p style="padding:1rem;color:var(--muted)">No permits matched this filter.</p>'}
  </div>

  <footer>
    Sourced from official City of Seattle, City of Bellevue, City of Tacoma, King County Assessor, and Pierce County Assessor open-data APIs. Informational only; verify permit details independently before bidding.
  </footer>
</div>
</body>
</html>
"""
