"""BuildFilings Public Permit Explorer & Programmatic SEO Site Generator.

Daylight PNW Architectural Blueprint workspace combining OpenWashington-inspired
clarity with authoritative, deduplicated Puget Sound permit data:
  - Canonical tokens from DESIGN.md (Space Grotesk + Plus Jakarta Sans + tabular-nums,
    strict 3-size body scale, WCAG AA contrast across every component pair)
  - Split-screen desktop workspace: Esri Light Gray Puget Sound Leaflet map on the
    left paired with a compact, calm, paginated permit feed on the right, plus
    1-click Trade Quick-Start and "Near me" geolocation distance sorting
  - Clean 2-column per-permit Job Dossier pages (permit-*.html) with sentence-case
    Scope + Bid Opportunity split, At-a-Glance sidebar, 4-stage milestone timeline,
    nearby related filings, and "Follow this permit" status-change capture
  - Contractor-friendly pricing: Free Live Radar, Pay-Per-Postcard Direct Mail
    ($3/card, no subscription), and Pro Builder & Status-Flip Alerts ($49/mo)
  - Rich programmatic SEO + GEO: unique local market snapshots, FAQPage +
    BreadcrumbList JSON-LD, OpenGraph tags, WA business builder pages, and llms.txt
"""
from __future__ import annotations

import base64
import hashlib
import html
import json
import re
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import median

from .config import get_settings
from .live_sources import filter_business_entity_name, infer_county, is_business_entity
from .scoring import bidscore_factors, compute_sub_trades, format_sms_href, synthesize_outreach_script

SEO_TRADES = [
    ("adu", "ADUs & Backyard Cottages"),
    ("remodel", "Home Remodels & Additions"),
    ("commercial_ti", "Commercial Build-Outs"),
    ("hvac", "HVAC & Mechanical"),
    ("electrical", "Electrical & Panels"),
    ("foundation", "Foundation & Structural"),
    ("roof", "Roofing"),
    ("plumbing", "Plumbing"),
    ("owner_builder", "Owner-Builder (No GC Listed)"),
    ("pre_construction", "Early Planning & Land Use"),
]

TRADE_PLAIN_LABELS = dict(SEO_TRADES)
TRADE_PLAIN_LABELS.update({
    "new_build": "New Construction",
    "solar": "Solar & Battery",
    "fence_deck": "Decks & Fences",
    "pool": "Pools & Spas",
    "investor_owner": "Off-Site Property Owner",
    "high_value": "$100k+ Job",
    "mid_value": "$25k+ Job",
    "general": "General Building",
})

CITY_COORDS: dict[str, tuple[float, float]] = {
    # King County
    "seattle": (47.6062, -122.3321),
    "bellevue": (47.6101, -122.2015),
    "kirkland": (47.6769, -122.2060),
    "kent": (47.3809, -122.2348),
    "redmond": (47.6740, -122.1215),
    "renton": (47.4829, -122.2171),
    "woodinville": (47.7543, -122.1635),
    "king county": (47.5480, -122.1800),
    # Snohomish County
    "everett": (47.9790, -122.2021),
    "lynnwood": (47.8209, -122.3151),
    "bothell": (47.7623, -122.2054),
    "snohomish": (47.9129, -122.0982),
    "marysville": (48.0518, -122.1771),
    "edmonds": (47.8107, -122.3774),
    "mukilteo": (47.9445, -122.3046),
    "stanwood": (48.2412, -122.3707),
    "monroe": (47.8554, -121.9710),
    "arlington": (48.1987, -122.1251),
    "lake stevens": (48.0151, -122.0637),
    "mill creek": (47.8601, -122.2043),
    "mountlake terrace": (47.7882, -122.3087),
    "snohomish county": (47.9500, -122.1500),
    # Pierce County
    "tacoma": (47.2529, -122.4443),
    "gig harbor": (47.3293, -122.5801),
    "puyallup": (47.1854, -122.2929),
    "spanaway": (47.1040, -122.4346),
    "graham": (47.0529, -122.2943),
    "bonney lake": (47.1770, -122.1865),
    "buckley": (47.1632, -122.0276),
    "lakewood": (47.1718, -122.5185),
    "sumner": (47.2032, -122.2404),
    "pierce county": (47.1520, -122.3800),
    # Kitsap County
    "silverdale": (47.6445, -122.6951),
    "port orchard": (47.5404, -122.6363),
    "poulsbo": (47.7359, -122.6465),
    "kingston": (47.7965, -122.4993),
    "bremerton": (47.5673, -122.6329),
    "bainbridge island": (47.6262, -122.5212),
    "central kitsap": (47.6250, -122.6600),
    "indianola": (47.7468, -122.5238),
    "seabeck": (47.6426, -122.8288),
    "kitsap county": (47.6400, -122.6500),
    # Clark County
    "vancouver": (45.6387, -122.6615),
    "camas": (45.5871, -122.3995),
    "washougal": (45.5826, -122.3534),
    "ridgefield": (45.8151, -122.7426),
    "battle ground": (45.7809, -122.5334),
    "la center": (45.8626, -122.6704),
    "woodland": (45.9046, -122.7437),
    "brush prairie": (45.7337, -122.5484),
    "clark county": (45.7400, -122.5400),
}

COUNTY_ORDER = ["King", "Snohomish", "Pierce", "Kitsap", "Clark"]

PRESERVE_ACRONYMS = {
    "ADU", "DADU", "AADU", "HVAC", "ADA", "LLC", "INC", "CORP", "WA",
    "SE", "NE", "NW", "SW", "SF", "TI", "ROW", "EV", "PV", "MEP", "GC",
    "L&I", "STFI", "SFR", "MFR", "LED", "RTU", "HOA", "USA", "AMI", "GIS",
}

LOGO_SVG = """<svg width="30" height="30" viewBox="0 0 32 32" fill="none" aria-hidden="true">
  <rect x="8" y="2.5" width="19" height="23" rx="3" fill="#DBEAFE" stroke="#1D4ED8" stroke-width="1.6"/>
  <path d="M5 7.5C5 6.4 5.9 5.5 7 5.5H18.5L24.5 11.5V27.5C24.5 28.6 23.6 29.5 22.5 29.5H7C5.9 29.5 5 28.6 5 27.5V7.5Z" fill="#0F172A"/>
  <path d="M18.5 5.5V11.5H24.5L18.5 5.5Z" fill="#2563EB"/>
  <rect x="8.5" y="17.5" width="3.2" height="7" rx="0.8" fill="#FFFFFF"/>
  <rect x="13.2" y="13.5" width="3.2" height="11" rx="0.8" fill="#38BDF8"/>
  <rect x="17.9" y="16" width="3.2" height="8.5" rx="0.8" fill="#FFFFFF"/>
  <line x1="7.5" y1="26" x2="22" y2="26" stroke="#60A5FA" stroke-width="1.4" stroke-linecap="round"/>
</svg>"""

PHONE_SVG = """<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z"/></svg>"""

MAP_SVG = """<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/></svg>"""

DOC_SVG = """<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>"""

DOWNLOAD_SVG = """<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>"""

SMS_SVG = """<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>"""

COPY_SVG = """<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="9" width="13" height="13" rx="2" ry="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>"""

MAIL_SVG = """<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="2" y="4" width="20" height="16" rx="2"/><path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7"/></svg>"""

LOCK_SVG = """<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>"""

BELL_SVG = """<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/></svg>"""

LOC_SVG = """<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="M12 2v3m0 14v3M2 12h3m14 0h3"/></svg>"""

MENU_SVG = """<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><line x1="3" y1="6" x2="21" y2="6"/><line x1="3" y1="12" x2="21" y2="12"/><line x1="3" y1="18" x2="21" y2="18"/></svg>"""

FILTER_SVG = """<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polygon points="22 3 2 3 10 12.46 10 19 14 21 14 12.46 22 3"/></svg>"""

SHARED_CSS = """
  :root {
    /* Canonical tokens synced with DESIGN.md (Pacific Architectural Slate & Blueprint Cobalt) */
    --surface: #F8FAFC;
    --surface-card: #FFFFFF;
    --surface-subtle: #F1F5F9;
    --outline: #E2E8F0;
    --outline-strong: #64748B;
    --primary: #0F172A;
    --on-primary: #FFFFFF;
    --primary-soft: #1D4ED8;
    --secondary: #1D4ED8;
    --secondary-hover: #1E40AF;
    --secondary-container: #EFF6FF;
    --on-secondary: #FFFFFF;
    --on-secondary-container: #1E40AF;
    --on-surface: #0F172A;
    --on-surface-muted: #475569;
    --call: #047857;
    --call-hover: #065F46;
    --call-container: #ECFDF5;
    --on-call-container: #065F46;
    --ob-accent: #C2410C;
    --ob-container: #FFF7ED;
    --on-ob-container: #9A3412;
    --info-container: #EFF6FF;
    --on-info-container: #1E40AF;
    --warning-container: #FFFBEB;
    --on-warning-container: #92400E;
    --danger-container: #FEF2F2;
    --on-danger-container: #991B1B;

    /* Strict 2-font architectural system + 3-size body scale */
    --serif: "Space Grotesk", "Space Grotesk Fallback", system-ui, -apple-system, "Segoe UI", sans-serif;
    --sans: "Plus Jakarta Sans", "Jakarta Fallback", system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
    --text-heading: 1.25rem;
    --text-body: 1rem;
    --text-meta: 0.875rem;
    --radius-sm: 6px;
    --radius-md: 8px;
    --radius-lg: 12px;
    --ease-out: cubic-bezier(0.22, 1, 0.36, 1);
    --dur-state: 150ms;
    --target-min: 44px;
  }

  @font-face {
    font-family: "Space Grotesk Fallback";
    src: local("Segoe UI"), local("Arial");
    size-adjust: 103%;
    ascent-override: 96%;
    descent-override: 24%;
    line-gap-override: 0%;
  }
  @font-face {
    font-family: "Jakarta Fallback";
    src: local("Segoe UI"), local("Arial");
    size-adjust: 102%;
    ascent-override: 97%;
    descent-override: 25%;
    line-gap-override: 0%;
  }

  @media (max-width: 760px), (pointer: coarse) {
    :root { --target-min: 48px; }
    .site-header { position: static; }
    .job-title a, .detail-item a, .breadcrumb a, .builder-link, .nearby-link, .builder-mini a, .section-sub a {
      display: inline-flex;
      align-items: center;
      min-height: 48px;
      min-width: 48px;
    }
  }

  *, *::before, *::after { box-sizing: border-box; }
  html {
    font-size: 16px;
    scroll-padding-top: 80px;
  }
  body {
    margin: 0;
    font-family: var(--sans);
    font-size: var(--text-body);
    color: var(--on-surface);
    background: var(--surface);
    line-height: 1.55;
    overflow-wrap: break-word;
    -webkit-font-smoothing: antialiased;
  }
  a {
    color: var(--primary-soft);
    text-underline-offset: 3px;
    transition: color var(--dur-state) var(--ease-out);
  }
  a:hover { color: var(--secondary-hover); }
  :where(a, code) { overflow-wrap: anywhere; }
  :focus-visible {
    outline: 3px solid var(--secondary);
    outline-offset: 2px;
    border-radius: 4px;
  }

  /* Always-hidden input class for custom segmented radios/checkboxes (never pops up native control on click/focus) */
  .sr-input {
    position: absolute !important;
    width: 1px !important;
    height: 1px !important;
    padding: 0 !important;
    margin: -1px !important;
    overflow: hidden !important;
    clip-path: inset(50%) !important;
    white-space: nowrap !important;
    border: 0 !important;
    opacity: 0 !important;
    pointer-events: none !important;
  }
  .visually-hidden {
    position: absolute !important;
    clip-path: inset(50%) !important;
    overflow: hidden !important;
    width: 1px !important;
    height: 1px !important;
    margin: -1px !important;
    padding: 0 !important;
    border: 0 !important;
    white-space: nowrap !important;
  }
  .skip-link:focus-visible {
    position: fixed !important;
    clip-path: none !important;
    overflow: visible !important;
    width: auto !important;
    height: auto !important;
    margin: 0 !important;
    top: 10px;
    left: 12px;
    z-index: 1000;
    background: var(--primary);
    color: var(--on-primary);
    padding: 10px 16px;
    border-radius: var(--radius-md);
    font-weight: 600;
    text-decoration: none;
    min-height: var(--target-min);
    display: inline-flex;
    align-items: center;
  }

  .wrap { max-width: 1200px; margin: 0 auto; padding: 0 20px; }
  .wrap.narrow { max-width: 1060px; }
  .tabular { font-variant-numeric: tabular-nums; font-feature-settings: "tnum" 1; }

  /* Light-First Crisp Architectural Header (single compact row on mobile with native Popover menu) */
  .site-header {
    background: var(--surface-card);
    border-bottom: 1px solid var(--outline);
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
    position: sticky;
    top: 0;
    z-index: 500;
  }
  .nav-bar {
    display: flex;
    align-items: center;
    gap: 8px;
    min-height: 60px;
    flex-wrap: nowrap;
    padding: 6px 0;
  }
  .brand {
    display: inline-flex;
    align-items: center;
    gap: 9px;
    text-decoration: none;
    color: var(--on-surface);
    font-family: var(--serif);
    font-size: 1.25rem;
    font-weight: 700;
    letter-spacing: -0.03em;
    margin-right: auto;
    min-height: var(--target-min);
    white-space: nowrap;
  }
  .brand-accent { color: var(--secondary); }
  .brand:hover { color: var(--on-surface); }
  .header-actions {
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .site-nav {
    display: flex;
    align-items: center;
    gap: 4px;
  }
  .menu-button {
    anchor-name: --menu-button;
    color: var(--on-surface);
    background: var(--surface-subtle);
    border: 1px solid var(--outline);
    border-radius: var(--radius-md);
    font-family: var(--sans);
    font-size: var(--text-meta);
    font-weight: 600;
    padding: 8px 12px;
    min-height: var(--target-min);
    min-width: var(--target-min);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
    cursor: pointer;
    white-space: nowrap;
  }
  .menu-button:hover { background: var(--surface-card); border-color: var(--outline-strong); }
  .site-menu {
    list-style: none;
    margin: 0;
    padding: 8px;
  }
  .site-menu[popover] {
    position: fixed;
    inset: auto;
    inset-block-start: 4.25rem;
    inset-block-start: anchor(--menu-button bottom);
    inset-inline-end: 16px;
    inline-size: min(82dvw, 17rem);
    max-block-size: calc(100dvh - 5.5rem);
    margin-block-start: 6px;
    background: var(--surface-card);
    border: 1px solid var(--outline-strong);
    border-radius: var(--radius-lg);
    box-shadow: 0 18px 42px rgba(15, 23, 42, 0.18);
    overflow: auto;
  }
  .site-menu[popover]:is(:popover-open, .\\:popover-open) {
    display: grid;
    gap: 2px;
  }
  @supports not selector(:popover-open) {
    .site-menu[popover]:not(.\\:popover-open) { display: none; }
  }
  .site-menu a {
    color: var(--on-surface);
    text-decoration: none;
    font-family: var(--sans);
    font-size: var(--text-meta);
    font-weight: 600;
    padding: 10px 13px;
    border-radius: var(--radius-md);
    min-height: var(--target-min);
    min-width: var(--target-min);
    display: flex;
    align-items: center;
    white-space: nowrap;
    transition: background-color var(--dur-state) var(--ease-out), color var(--dur-state) var(--ease-out);
  }
  .site-menu a:hover { background: var(--surface-subtle); color: var(--on-surface); }
  .site-menu a[aria-current="page"] { color: var(--secondary); font-weight: 700; }
  @media (min-width: 860px) {
    .menu-button { display: none; }
    .site-menu {
      position: static;
      display: flex;
      align-items: center;
      gap: 4px;
      padding: 0;
      border: 0;
      background: transparent;
      box-shadow: none;
    }
    .site-menu a { color: var(--on-surface-muted); padding: 9px 12px; }
  }
  .nav-cta {
    background: var(--primary);
    color: var(--on-primary);
    text-decoration: none;
    font-family: var(--sans);
    font-size: var(--text-meta);
    font-weight: 600;
    padding: 8px 13px;
    border-radius: var(--radius-md);
    min-height: var(--target-min);
    min-width: var(--target-min);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
    border: 0;
    cursor: pointer;
    white-space: nowrap;
    transition: background-color var(--dur-state) var(--ease-out), color var(--dur-state) var(--ease-out);
  }
  .nav-cta:hover { background: var(--secondary); color: var(--on-secondary); }
  .nav-cta.is-unlocked { background: var(--call); color: var(--on-primary); }
  .nav-cta.is-unlocked:hover { background: var(--call-hover); }

  /* Mobile Content-First Controls & Compact Masthead */
  .mobile-bar {
    display: none;
    gap: 8px;
    align-items: center;
    flex-wrap: wrap;
    margin-bottom: 12px;
  }
  .mobile-bar .btn { flex: 1 1 auto; }
  .mobile-bar .sort-select { flex: 1 1 140px; width: auto; }
  @media (max-width: 859px) {
    main { padding: 12px 0 48px; }
    .masthead { padding: 14px 16px; margin-bottom: 12px; }
    .masthead h1 { font-size: 1.4rem; margin-bottom: 6px; }
    .masthead-sub { font-size: 0.9375rem; margin-bottom: 10px; }
    .masthead-actions { display: flex; gap: 8px; flex-wrap: nowrap; }
    .masthead-actions .btn { flex: 1 1 0; padding: 8px 10px; font-size: 0.875rem; white-space: nowrap; }
    .trade-summary { margin-top: 8px; }
    .mobile-bar { display: flex; }
    .filter-dock[data-mobile-collapsed="true"] { display: none; }
    .map-column[data-mobile-collapsed="true"] { display: none; }
  }
  .masthead-actions {
    display: flex;
    gap: 10px;
    flex-wrap: wrap;
    align-items: center;
  }
  .trade-hint {
    font-size: var(--text-meta);
    color: var(--on-surface-muted);
    margin: 2px 0 0;
  }
  .signup-status {
    margin-top: 10px;
    padding: 10px 12px;
    border-radius: var(--radius-md);
    font-size: var(--text-meta);
    font-weight: 500;
  }
  .signup-status[hidden] { display: none; }
  .signup-status.is-error {
    background: var(--danger-container);
    color: var(--on-danger-container);
    border: 1px solid #FECACA;
  }
  .signup-status.is-error a { color: var(--on-danger-container); font-weight: 700; }
  .signup-status.is-ok {
    background: var(--call-container);
    color: var(--on-call-container);
    border: 1px solid #A7F3D0;
  }
  .empty-capture {
    background: var(--surface-card);
    border: 1px solid var(--outline);
    border-radius: var(--radius-lg);
    padding: 20px 22px;
  }
  .empty-capture-form {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
    margin-top: 12px;
    align-items: center;
  }
  .empty-capture-form .text-input { flex: 1 1 210px; max-width: 300px; }
  .builders-strip {
    margin-top: 28px;
    background: var(--surface-card);
    border: 1px solid var(--outline);
    border-radius: var(--radius-lg);
    padding: 20px 22px;
  }
  .builders-strip-head {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 10px;
    flex-wrap: wrap;
    margin-bottom: 12px;
  }
  .builders-mini-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(230px, 1fr));
    gap: 10px;
  }
  .builder-mini {
    background: var(--surface);
    border: 1px solid var(--outline);
    border-radius: var(--radius-md);
    padding: 12px 14px;
    display: flex;
    flex-direction: column;
    gap: 4px;
  }
  .builder-mini a { font-weight: 700; text-decoration: none; color: var(--on-surface); }
  .builder-mini a:hover { color: var(--secondary); text-decoration: underline; }
  .builder-mini-meta { font-size: var(--text-meta); color: var(--on-surface-muted); }
  .postcard-addon {
    margin-top: 14px;
    background: var(--surface-card);
    border: 1px solid var(--outline);
    border-radius: var(--radius-lg);
    padding: 16px 20px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
    font-size: var(--text-meta);
  }
  .compare-grid.two-col {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  @media (max-width: 780px) { .compare-grid.two-col { grid-template-columns: 1fr; } }

  /* Architectural Blueprint Masthead & Typography */
  main { padding: 20px 0 64px; }
  h1 {
    font-family: var(--serif);
    font-size: clamp(1.75rem, 2.8vw, 2.3rem);
    font-weight: 700;
    line-height: 1.12;
    letter-spacing: -0.03em;
    margin: 0 0 8px;
    color: var(--on-surface);
    text-wrap: balance;
  }
  h2.section-title {
    font-family: var(--serif);
    font-size: var(--text-heading);
    font-weight: 700;
    letter-spacing: -0.02em;
    line-height: 1.24;
    margin: 0 0 6px;
    color: var(--on-surface);
    text-wrap: balance;
  }
  h3 {
    font-family: var(--serif);
    font-size: var(--text-heading);
    font-weight: 700;
    letter-spacing: -0.02em;
    line-height: 1.24;
    margin: 0 0 6px;
    color: var(--on-surface);
    text-wrap: balance;
  }
  p, li { text-wrap: pretty; }

  .breadcrumb {
    display: flex;
    gap: 6px;
    align-items: center;
    flex-wrap: wrap;
    font-size: var(--text-meta);
    color: var(--on-surface-muted);
    margin: 0 0 12px;
  }

  .masthead {
    position: relative;
    padding: 20px 24px 18px;
    margin-bottom: 18px;
    background-color: var(--surface-card);
    background-image:
      linear-gradient(to right, rgba(29, 78, 216, 0.045) 1px, transparent 1px),
      linear-gradient(to bottom, rgba(29, 78, 216, 0.045) 1px, transparent 1px);
    background-size: 28px 28px;
    border: 1px solid var(--outline);
    border-radius: var(--radius-lg);
  }
  .masthead-sub {
    font-size: var(--text-body);
    color: var(--on-surface-muted);
    margin: 0 0 14px;
    max-width: 68ch;
  }
  .trade-summary {
    font-size: var(--text-meta);
    font-weight: 600;
    color: var(--primary-soft);
    margin: 12px 0 0;
  }

  /* Buttons */
  .btn {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 7px;
    min-height: var(--target-min);
    min-width: var(--target-min);
    padding: 10px 16px;
    border-radius: var(--radius-md);
    border: 1px solid transparent;
    background: var(--secondary);
    color: var(--on-secondary);
    font-family: var(--sans);
    font-size: var(--text-body);
    font-weight: 600;
    text-decoration: none;
    cursor: pointer;
    transition: background-color var(--dur-state) var(--ease-out), border-color var(--dur-state) var(--ease-out), color var(--dur-state) var(--ease-out), transform 120ms var(--ease-out);
  }
  .btn:hover { background: var(--secondary-hover); color: var(--on-secondary); }
  .btn:active { transform: translateY(1px); }
  .btn.pine {
    background: var(--primary);
    color: var(--on-primary);
    font-size: var(--text-meta);
  }
  .btn.pine:hover { background: var(--primary-soft); color: var(--on-primary); }
  .btn.ghost-light {
    background: rgba(255, 255, 255, 0.12);
    color: var(--on-primary);
    border-color: rgba(255, 255, 255, 0.36);
    font-size: var(--text-meta);
  }
  .btn.ghost-light:hover { background: rgba(255, 255, 255, 0.22); color: var(--on-primary); }
  .btn.secondary {
    background: var(--surface-card);
    color: var(--on-surface);
    border-color: var(--outline-strong);
    font-size: var(--text-meta);
  }
  .btn.secondary:hover { background: var(--surface-subtle); color: var(--on-surface); border-color: var(--primary); }
  .btn.secondary[aria-pressed="true"] {
    background: var(--primary);
    color: var(--on-primary);
    border-color: var(--primary);
  }
  .btn.call {
    background: var(--call);
    color: var(--on-primary);
    font-size: var(--text-meta);
    font-variant-numeric: tabular-nums;
    font-feature-settings: "tnum" 1;
  }
  .btn.call:hover { background: var(--call-hover); color: var(--on-primary); }
  .btn.sm {
    min-height: var(--target-min);
    padding: 8px 13px;
    font-size: var(--text-meta);
  }
  .btn.text-action {
    background: transparent;
    border-color: transparent;
    color: var(--primary-soft);
    font-size: var(--text-meta);
    padding: 8px 10px;
  }
  .btn.text-action:hover {
    background: var(--surface-subtle);
    color: var(--on-surface);
  }
  .btn.text-action[aria-pressed="true"] {
    background: var(--call-container);
    color: var(--on-call-container);
  }

  /* Filter Workbench & Connected Segmented Controls */
  .section-sub {
    color: var(--on-surface-muted);
    margin: 0 0 16px;
    max-width: 68ch;
    font-size: var(--text-body);
  }
  .filter-dock {
    background: var(--surface-card);
    border: 1px solid var(--outline);
    border-radius: var(--radius-lg);
    padding: 14px 16px;
    margin-bottom: 16px;
    display: grid;
    gap: 10px;
  }
  .seg-fieldset {
    border: 0;
    margin: 0;
    padding: 0;
    display: flex;
    gap: 8px 10px;
    align-items: center;
    flex-wrap: wrap;
    min-inline-size: 0;
  }
  .seg-legend {
    font-size: var(--text-meta);
    font-weight: 700;
    color: var(--on-surface-muted);
    padding: 0;
    float: left;
    min-width: 62px;
  }
  .seg-track {
    display: inline-flex;
    flex-wrap: wrap;
    gap: 4px;
    background: var(--surface-subtle);
    border: 1px solid var(--outline);
    border-radius: var(--radius-md);
    padding: 4px;
    max-width: 100%;
  }
  .seg-option {
    position: relative;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-height: var(--target-min);
    min-width: var(--target-min);
    padding: 6px 11px;
    border: 0;
    background: transparent;
    border-radius: var(--radius-sm);
    font-family: var(--sans);
    font-size: var(--text-meta);
    font-weight: 600;
    color: var(--on-surface);
    cursor: pointer;
    user-select: none;
    transition: background-color var(--dur-state) var(--ease-out), color var(--dur-state) var(--ease-out);
  }
  .seg-option:hover { background: var(--surface-card); }
  .seg-option:has(input:checked),
  .seg-option[aria-pressed="true"] {
    background: var(--primary);
    color: var(--on-primary);
  }
  .seg-option.seg-ob:has(input:checked) {
    background: var(--ob-accent);
    color: var(--on-primary);
  }
  .seg-option.seg-gc:has(input:checked) {
    background: var(--call);
    color: var(--on-primary);
  }
  .seg-option.seg-watch:has(input:checked) {
    background: var(--secondary);
    color: var(--on-secondary);
  }
  .seg-option:has(input:focus-visible) {
    outline: 3px solid var(--secondary);
    outline-offset: 2px;
  }

  .utility-row {
    display: flex;
    gap: 8px 10px;
    flex-wrap: wrap;
    align-items: center;
    padding-top: 10px;
    border-top: 1px solid var(--outline);
  }
  .search-input {
    min-height: var(--target-min);
    padding: 8px 12px;
    border: 1px solid var(--outline-strong);
    border-radius: var(--radius-md);
    font-family: var(--sans);
    font-size: var(--text-body);
    background: var(--surface-card);
    color: var(--on-surface);
    flex: 1 1 210px;
    max-width: 300px;
  }
  .sort-select {
    min-height: var(--target-min);
    padding: 8px 12px;
    border: 1px solid var(--outline-strong);
    border-radius: var(--radius-md);
    font-family: var(--sans);
    font-size: var(--text-meta);
    font-weight: 600;
    background: var(--surface-card);
    color: var(--on-surface);
    max-width: 100%;
  }
  @media (max-width: 640px) {
    .search-input, .sort-select { max-width: none; width: 100%; flex: 1 1 100%; }
  }

  /* OpenWashington-Style Split-Screen Map + Compact List Workspace */
  .workspace-split {
    display: grid;
    grid-template-columns: minmax(0, 1.15fr) minmax(360px, 0.95fr);
    gap: 18px;
    align-items: start;
  }
  .workspace-split.map-hidden { grid-template-columns: 1fr; }
  .workspace-split.map-hidden .map-column { position: static; }
  @media (max-width: 980px) {
    .workspace-split { grid-template-columns: 1fr; }
  }
  .map-column {
    position: sticky;
    top: 78px;
  }
  @media (max-width: 980px) {
    .map-column { position: static; }
  }
  .map-panel {
    background: var(--surface-card);
    border: 1px solid var(--outline);
    border-radius: var(--radius-lg);
    overflow: hidden;
  }
  .map-bar {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px 12px;
    flex-wrap: wrap;
    padding: 10px 14px;
    background: var(--surface-subtle);
    border-bottom: 1px solid var(--outline);
    font-size: var(--text-meta);
  }
  .map-legend {
    display: flex;
    gap: 8px 14px;
    flex-wrap: wrap;
    align-items: center;
    color: var(--on-surface);
    font-weight: 500;
  }
  .legend-item { display: inline-flex; align-items: center; gap: 6px; }
  .legend-swatch {
    width: 11px;
    height: 11px;
    border-radius: 50%;
    border: 2px solid #FFFDF9;
    box-shadow: 0 0 0 1px rgba(16, 42, 35, 0.25);
    display: inline-block;
  }
  #permit-map {
    width: 100%;
    height: 540px;
    background: var(--surface-subtle);
    position: relative;
    z-index: 1;
  }
  @media (max-width: 980px) {
    #permit-map { height: 320px; }
  }
  @media (max-width: 640px) {
    #permit-map { height: 250px; }
  }
  .map-fallback {
    padding: 20px;
    color: var(--on-surface-muted);
    font-size: var(--text-meta);
  }
  .leaflet-bar a,
  .leaflet-touch .leaflet-bar a {
    width: var(--target-min) !important;
    height: var(--target-min) !important;
    line-height: var(--target-min) !important;
    color: var(--on-surface) !important;
    font-weight: 700 !important;
  }
  .leaflet-popup-content {
    font-family: var(--sans);
    font-size: var(--text-meta);
    color: var(--on-surface);
    line-height: 1.45;
  }
  .leaflet-popup-content .map-pop-btn { margin-top: 8px; width: 100%; }

  .results-bar {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 6px 14px;
    flex-wrap: wrap;
    margin: 0 0 10px;
    font-size: var(--text-meta);
    color: var(--on-surface-muted);
  }
  .results-count { font-weight: 700; color: var(--on-surface); }

  /* Clean Uniform Hairline Permit Cards (Zero AI Left-Edge Colored Stripes) */
  .jobs-grid {
    display: grid;
    grid-template-columns: 1fr;
    gap: 12px;
    container: jobs / inline-size;
  }
  .job-card {
    background: var(--surface-card);
    border: 1px solid var(--outline);
    border-radius: var(--radius-lg);
    padding: 18px 20px;
    transition: border-color var(--dur-state) var(--ease-out), box-shadow var(--dur-state) var(--ease-out);
  }
  .job-card:hover {
    border-color: #94A3B8;
    box-shadow: 0 4px 14px rgba(15, 23, 42, 0.05);
  }
  .job-card:nth-child(n+5) {
    content-visibility: auto;
    contain-intrinsic-size: auto none auto 240px;
  }
  .job-card.is-highlighted {
    border-color: var(--secondary);
    box-shadow: 0 0 0 2px var(--secondary-container);
  }

  .job-top {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 6px 10px;
    flex-wrap: wrap;
    margin-bottom: 8px;
    font-size: var(--text-meta);
    color: var(--on-surface-muted);
  }
  .job-meta-line {
    display: flex;
    gap: 6px 8px;
    flex-wrap: wrap;
    align-items: center;
  }
  .meta-sep { color: #CBD5E1; }
  .meta-loc { font-weight: 700; color: var(--on-surface); }
  .sig-inline {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-weight: 600;
  }
  .sig-dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    flex-shrink: 0;
    background: currentColor;
  }
  .signal-ob { color: var(--on-ob-container); font-weight: 700; }
  .signal-ob .sig-dot { background: var(--ob-accent); }
  .signal-gc { color: var(--on-call-container); font-weight: 700; }
  .signal-gc .sig-dot { background: var(--call); }
  .signal-inv { color: var(--on-info-container); font-weight: 700; }
  .signal-inv .sig-dot { background: var(--secondary); }
  .signal-std { color: var(--on-surface-muted); font-weight: 600; }
  .signal-stage { color: var(--on-warning-container); font-weight: 700; }
  .signal-sample { color: var(--primary-soft); font-weight: 700; }
  .window-label { font-weight: 700; color: var(--on-surface); }

  .score-badge {
    display: inline-flex;
    align-items: center;
    padding: 2px 8px;
    border-radius: var(--radius-sm);
    font-size: var(--text-meta);
    font-weight: 700;
    font-variant-numeric: tabular-nums;
    font-feature-settings: "tnum" 1;
    white-space: nowrap;
  }
  .score-badge.tier-top { background: var(--primary); color: var(--on-primary); }
  .score-badge.tier-strong { background: var(--call-container); color: var(--on-call-container); }
  .score-badge.tier-std { background: var(--surface-subtle); color: var(--on-surface-muted); }

  .job-title {
    font-family: var(--serif);
    font-size: var(--text-heading);
    line-height: 1.24;
    margin: 0 0 6px;
  }
  .job-title a { color: var(--on-surface); text-decoration: none; }
  .job-title a:hover { color: var(--secondary-hover); text-decoration: underline; }
  .job-why {
    font-size: var(--text-meta);
    font-weight: 600;
    color: var(--primary-soft);
    margin: 0 0 5px;
  }
  .job-desc {
    font-size: var(--text-meta);
    color: var(--on-surface-muted);
    margin: 0 0 10px;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
  }
  .compact-metrics {
    display: flex;
    gap: 8px 18px;
    flex-wrap: wrap;
    padding: 10px 0 0;
    border-top: 1px solid var(--outline);
    font-size: var(--text-meta);
    color: var(--on-surface-muted);
  }
  .compact-metrics strong {
    color: var(--on-surface);
    font-variant-numeric: tabular-nums;
    font-feature-settings: "tnum" 1;
  }

  .shield-bar {
    margin-top: 10px;
    padding-top: 10px;
    border-top: 1px solid var(--outline);
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px 12px;
    flex-wrap: wrap;
  }
  .shield-items {
    display: flex;
    gap: 6px 14px;
    flex-wrap: wrap;
    align-items: center;
    font-size: var(--text-meta);
    color: var(--on-surface-muted);
  }
  .shield-item { display: inline-flex; align-items: center; gap: 6px; }
  .blur-mask {
    display: inline-block;
    filter: blur(4px);
    user-select: none;
    pointer-events: none;
    color: var(--on-surface);
    font-variant-numeric: tabular-nums;
  }
  .job-actions {
    margin-top: 10px;
    padding-top: 10px;
    border-top: 1px solid var(--outline);
    display: flex;
    gap: 6px 8px;
    flex-wrap: wrap;
    align-items: center;
  }
  .dnc-note {
    margin-top: 6px;
    font-size: var(--text-meta);
    color: var(--on-surface-muted);
  }

  .pager-bar {
    margin-top: 14px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
    padding: 12px 16px;
    background: var(--surface-card);
    border: 1px solid var(--outline);
    border-radius: var(--radius-lg);
    font-size: var(--text-meta);
    color: var(--on-surface-muted);
  }

  /* Deep Slate Architectural Unlock Band (Zero Left Stripe) */
  .unlock-strip {
    margin-top: 32px;
    background-color: var(--primary);
    background-image:
      linear-gradient(to right, rgba(148, 163, 184, 0.08) 1px, transparent 1px),
      linear-gradient(to bottom, rgba(148, 163, 184, 0.08) 1px, transparent 1px);
    background-size: 28px 28px;
    border: 1px solid #1E293B;
    border-radius: var(--radius-lg);
    padding: 26px 28px;
    color: var(--on-primary);
  }
  .unlock-strip.is-open {
    background-color: var(--call-container);
    background-image: none;
    border: 1px solid #A7F3D0;
    color: var(--on-call-container);
  }
  .unlock-strip-head h2 {
    font-family: var(--serif);
    font-size: var(--text-heading);
    line-height: 1.24;
    margin: 0 0 6px;
    color: var(--on-primary);
  }
  .unlock-strip.is-open .unlock-strip-head h2 { color: var(--on-call-container); }
  .unlock-strip-copy {
    font-size: var(--text-meta);
    color: #CBD5E1;
    margin: 0 0 16px;
    max-width: 68ch;
  }
  .unlock-strip.is-open .unlock-strip-copy { color: var(--on-call-container); }
  .unlock-strip:not(.is-open) .field-group label { color: #E2E8F0; }
  .unlock-strip:not(.is-open) .btn { background: #2563EB; border-color: #3B82F6; color: #FFFFFF; }
  .unlock-strip:not(.is-open) .btn:hover { background: #1D4ED8; }
  .unlock-inline-form {
    display: grid;
    grid-template-columns: minmax(220px, 1.3fr) minmax(180px, 0.9fr) auto;
    gap: 10px 12px;
    align-items: start;
  }
  @media (max-width: 780px) { .unlock-inline-form { grid-template-columns: 1fr; } }
  .field-group label {
    display: block;
    font-size: var(--text-meta);
    font-weight: 600;
    color: var(--on-surface);
    margin-bottom: 4px;
  }
  .text-input, .select-input {
    width: 100%;
    min-height: var(--target-min);
    padding: 9px 12px;
    border: 1px solid var(--outline-strong);
    border-radius: var(--radius-md);
    font-family: var(--sans);
    font-size: var(--text-body);
    background: var(--surface-card);
    color: var(--on-surface);
    transition: border-color var(--dur-state) var(--ease-out), background-color var(--dur-state) var(--ease-out);
  }
  :is(.text-input, .select-input, .search-input):is(:user-invalid, .user-invalid-fallback) {
    border-color: var(--on-danger-container);
    background-color: var(--danger-container);
  }
  :is(.text-input, .select-input):is(:user-invalid, .user-invalid-fallback) + .field-error { display: block; }
  .text-input:user-valid { border-color: var(--call); }
  .field-error {
    display: none;
    margin-top: 6px;
    padding: 6px 10px;
    border-radius: var(--radius-sm);
    background: var(--danger-container);
    color: var(--on-danger-container);
    font-size: var(--text-meta);
    font-weight: 500;
  }
  .unlock-submit-col { padding-top: 25px; }
  @media (max-width: 780px) { .unlock-submit-col { padding-top: 2px; } }
  .unlock-fine { font-size: var(--text-meta); color: var(--on-surface-muted); margin: 10px 0 0; }

  /* OpenWashington-Style 2-Column Per-Permit Job Dossier Layout */
  .dossier-hero {
    background: var(--surface-card);
    border: 1px solid var(--outline);
    border-radius: var(--radius-lg);
    padding: 24px 26px;
    margin-bottom: 18px;
  }
  .dossier-grid {
    display: grid;
    grid-template-columns: minmax(0, 1.65fr) minmax(270px, 0.95fr);
    gap: 18px;
    align-items: start;
  }
  @media (max-width: 860px) { .dossier-grid { grid-template-columns: 1fr; } }
  .dossier-card {
    background: var(--surface-card);
    border: 1px solid var(--outline);
    border-radius: var(--radius-lg);
    padding: 22px 24px;
  }
  .dossier-block {
    padding-top: 16px;
    margin-top: 16px;
    border-top: 1px solid var(--outline);
  }
  .dossier-block:first-child { padding-top: 0; margin-top: 0; border-top: 0; }
  .dossier-label {
    font-size: var(--text-meta);
    font-weight: 700;
    color: var(--primary-soft);
    margin: 0 0 6px;
  }
  .glance-list {
    list-style: none;
    margin: 0;
    padding: 0;
    display: grid;
    gap: 10px;
  }
  .glance-list li {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 12px;
    padding-bottom: 10px;
    border-bottom: 1px solid var(--outline);
    font-size: var(--text-meta);
    color: var(--on-surface-muted);
  }
  .glance-list li:last-child { border-bottom: 0; padding-bottom: 0; }
  .glance-list strong {
    font-size: var(--text-body);
    color: var(--on-surface);
    font-variant-numeric: tabular-nums;
    font-feature-settings: "tnum" 1;
    text-align: right;
  }
  .dossier-split-row {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 18px;
    margin-top: 18px;
  }
  @media (max-width: 780px) { .dossier-split-row { grid-template-columns: 1fr; } }

  /* 4-Stage Milestone Timeline */
  .stage-steps {
    list-style: none;
    margin: 12px 0 0;
    padding: 0;
    display: grid;
    gap: 10px;
  }
  .stage-step {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 10px 12px;
    border-radius: var(--radius-md);
    background: var(--surface);
    border: 1px solid var(--outline);
    font-size: var(--text-meta);
    color: var(--on-surface-muted);
  }
  .stage-step.is-done {
    background: var(--call-container);
    border-color: var(--outline);
    color: var(--on-call-container);
    font-weight: 600;
  }
  .stage-step.is-current {
    background: var(--primary);
    border-color: var(--primary);
    color: var(--on-primary);
    font-weight: 700;
  }
  .stage-dot {
    width: 10px;
    height: 10px;
    border-radius: 50%;
    background: currentColor;
    flex-shrink: 0;
  }
  .nearby-list {
    list-style: none;
    margin: 12px 0 0;
    padding: 0;
    display: grid;
    gap: 10px;
  }
  .nearby-list li {
    padding-bottom: 10px;
    border-bottom: 1px solid var(--outline);
    font-size: var(--text-meta);
  }
  .nearby-list li:last-child { border-bottom: 0; padding-bottom: 0; }

  dl.detail-grid {
    margin: 8px 0 0;
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
    gap: 12px 18px;
  }
  .detail-item dt { font-size: var(--text-meta); color: var(--on-surface-muted); margin: 0 0 2px; }
  .detail-item dd { margin: 0; font-size: var(--text-meta); font-weight: 600; color: var(--on-surface); word-break: break-word; }

  /* City Portal vs. BuildFilings Live Side-by-Side Comparison */
  .vs-band {
    margin-top: 36px;
    background: var(--surface-card);
    border: 1px solid var(--outline);
    border-radius: var(--radius-lg);
    padding: 24px 26px;
  }
  .vs-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 20px;
    margin-top: 16px;
    padding-top: 16px;
    border-top: 1px solid var(--outline);
  }
  @media (max-width: 760px) { .vs-grid { grid-template-columns: 1fr; } }
  .vs-col {
    padding: 16px 18px;
    border-radius: var(--radius-md);
    background: var(--surface);
    border: 1px solid var(--outline);
  }
  .vs-col.is-bf {
    background: var(--surface-card);
    border: 2px solid var(--primary);
  }
  .vs-col h3 { font-size: var(--text-body); font-family: var(--sans); font-weight: 700; margin: 0 0 10px; }
  .vs-list { list-style: none; margin: 0; padding: 0; display: grid; gap: 8px; font-size: var(--text-meta); }
  .vs-list li { display: flex; justify-content: space-between; gap: 12px; padding-bottom: 8px; border-bottom: 1px solid var(--outline); }
  .vs-list li:last-child { border-bottom: 0; padding-bottom: 0; }
  .vs-miss { color: var(--on-surface-muted); text-align: right; }
  .vs-hit { color: var(--on-call-container); font-weight: 700; text-align: right; }

  /* BidScore Explainer Band */
  .bidscore-band {
    margin-top: 36px;
    background: var(--surface-card);
    border: 1px solid var(--outline);
    border-radius: var(--radius-lg);
    padding: 24px 26px;
  }
  .bidscore-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 16px;
    margin-top: 18px;
    padding-top: 18px;
    border-top: 1px solid var(--outline);
  }
  @media (max-width: 860px) { .bidscore-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
  @media (max-width: 520px) { .bidscore-grid { grid-template-columns: 1fr; } }
  .bs-pts {
    font-size: var(--text-meta);
    font-weight: 700;
    color: var(--on-secondary-container);
    margin-bottom: 4px;
    font-variant-numeric: tabular-nums;
  }
  .bs-pillar h3 { margin: 0 0 6px; font-size: var(--text-body); font-family: var(--sans); font-weight: 700; }
  .bs-pillar p { margin: 0; font-size: var(--text-meta); color: var(--on-surface-muted); line-height: 1.5; }

  /* 3-Option Access & Pricing Section */
  .compare-section { margin-top: 36px; }
  .compare-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 18px;
    margin-top: 16px;
  }
  @media (max-width: 920px) { .compare-grid { grid-template-columns: 1fr; } }
  .plan-card {
    background: var(--surface-card);
    border: 1px solid var(--outline);
    border-radius: var(--radius-lg);
    padding: 22px 24px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }
  .plan-card.featured { border: 1.5px solid var(--secondary); box-shadow: 0 8px 24px rgba(29, 78, 216, 0.08); }
  .plan-card.pro { border: 1px solid var(--outline-strong); }
  .plan-price {
    font-size: var(--text-heading);
    font-weight: 700;
    color: var(--on-surface);
    margin: 6px 0 12px;
    font-variant-numeric: tabular-nums;
  }
  .plan-price span { font-size: var(--text-meta); font-weight: 500; color: var(--on-surface-muted); }
  .plan-list { margin: 0 0 20px; padding-left: 18px; color: var(--on-surface); font-size: var(--text-meta); line-height: 1.55; }
  .plan-list li { margin-bottom: 7px; }

  /* Local Market Snapshot + FAQ Blocks on SEO Pages */
  .market-strip {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 12px;
    margin: 16px 0 0;
    padding-top: 16px;
    border-top: 1px solid var(--outline);
  }
  @media (max-width: 780px) { .market-strip { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
  .market-stat { font-size: var(--text-meta); color: var(--on-surface-muted); }
  .market-stat strong {
    display: block;
    font-size: var(--text-heading);
    font-family: var(--serif);
    color: var(--on-surface);
    font-variant-numeric: tabular-nums;
  }
  .faq-band {
    margin-top: 36px;
    background: var(--surface-card);
    border: 1px solid var(--outline);
    border-radius: var(--radius-lg);
    padding: 22px 24px;
  }
  .faq-list { margin: 14px 0 0; display: grid; gap: 14px; }
  .faq-item { padding-top: 14px; border-top: 1px solid var(--outline); }
  .faq-item:first-child { padding-top: 0; border-top: 0; }
  .faq-item h3 { font-size: var(--text-body); font-family: var(--sans); font-weight: 700; margin: 0 0 4px; }
  .faq-item p { margin: 0; font-size: var(--text-meta); color: var(--on-surface-muted); max-width: 72ch; }

  /* Modern Web Guidance Native <details> FAQ Accordion (crawlable & find-in-page searchable) */
  .faq-accordion { margin-top: 14px; display: grid; gap: 10px; }
  details.faq-details {
    border: 1px solid var(--outline);
    border-radius: var(--radius-md);
    background: var(--surface);
    padding: 0 16px;
  }
  details.faq-details summary {
    list-style: none;
    display: flex;
    align-items: center;
    gap: 10px;
    min-height: var(--target-min);
    padding: 10px 0;
    font-size: var(--text-body);
    font-weight: 700;
    color: var(--on-surface);
    cursor: pointer;
  }
  details.faq-details summary::-webkit-details-marker { display: none; }
  details.faq-details summary::before {
    content: "";
    inline-size: 16px;
    block-size: 16px;
    flex-shrink: 0;
    background-color: var(--primary-soft);
    -webkit-mask: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='2.6' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpolyline points='6 9 12 15 18 9'/%3E%3C/svg%3E") no-repeat center / contain;
    mask: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='2.6' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpolyline points='6 9 12 15 18 9'/%3E%3C/svg%3E") no-repeat center / contain;
    rotate: -90deg;
  }
  details.faq-details[open] > summary::before { rotate: 0deg; }
  details.faq-details::details-content {
    interpolate-size: allow-keywords;
    overflow: clip;
    contain: layout;
  }
  details.faq-details:not([open])::details-content { block-size: 0; }
  @media (prefers-reduced-motion: no-preference) {
    details.faq-details summary::before { transition: rotate 0.18s var(--ease-out); }
    details.faq-details::details-content {
      transition: block-size 0.24s var(--ease-out), content-visibility 0.24s var(--ease-out), display 0.24s var(--ease-out);
      transition-behavior: allow-discrete;
    }
  }
  .faq-answer {
    margin: 0 0 14px;
    padding-left: 26px;
    font-size: var(--text-meta);
    color: var(--on-surface-muted);
    max-width: 72ch;
    line-height: 1.55;
  }

  /* Zero-Prompt Quick Queries & Parsed Natural-Language Intent Bar */
  .quick-queries {
    display: flex;
    gap: 6px 8px;
    flex-wrap: wrap;
    align-items: center;
    padding-top: 8px;
    border-top: 1px solid var(--outline);
    font-size: var(--text-meta);
    color: var(--on-surface-muted);
  }
  .quick-query-btn {
    background: var(--surface);
    border: 1px solid var(--outline-strong);
    color: var(--on-surface);
    border-radius: var(--radius-sm);
    padding: 6px 11px;
    min-height: var(--target-min);
    font-family: var(--sans);
    font-size: var(--text-meta);
    font-weight: 500;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    transition: border-color var(--dur-state) var(--ease-out), background-color var(--dur-state) var(--ease-out), color var(--dur-state) var(--ease-out);
  }
  .quick-query-btn:hover { border-color: var(--primary); background: var(--surface-subtle); color: var(--primary); }
  .quick-query-btn[aria-pressed="true"] { background: var(--primary); border-color: var(--primary); color: var(--on-primary); }
  .nl-intent-bar {
    display: flex;
    gap: 8px 10px;
    flex-wrap: wrap;
    align-items: center;
    padding: 8px 12px;
    border-radius: var(--radius-md);
    background: var(--info-container);
    color: var(--on-info-container);
    font-size: var(--text-meta);
    font-weight: 600;
  }
  .nl-intent-bar[hidden] { display: none; }

  /* Anti-Slop Verifiable Public-Record Provenance Grid */
  .provenance-band {
    margin-top: 36px;
    background: var(--surface-card);
    border: 1px solid var(--outline);
    border-radius: var(--radius-lg);
    padding: 22px 24px;
  }
  .provenance-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(175px, 1fr));
    gap: 10px;
    margin-top: 14px;
    padding-top: 14px;
    border-top: 1px solid var(--outline);
  }
  .prov-item {
    background: var(--surface);
    border: 1px solid var(--outline);
    border-radius: var(--radius-md);
    padding: 10px 12px;
    font-size: var(--text-meta);
    color: var(--on-surface-muted);
  }
  .prov-item strong {
    display: block;
    color: var(--on-surface);
    font-size: var(--text-body);
    font-variant-numeric: tabular-nums;
    font-feature-settings: "tnum" 1;
  }

  /* Builder Directory */
  .builder-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(290px, 1fr));
    gap: 14px;
    margin-top: 16px;
  }
  .builder-card {
    background: var(--surface-card);
    border: 1px solid var(--outline);
    border-radius: var(--radius-lg);
    padding: 18px 20px;
    display: flex;
    flex-direction: column;
    gap: 6px;
    transition: border-color var(--dur-state) var(--ease-out), box-shadow var(--dur-state) var(--ease-out);
  }
  .builder-card:hover {
    border-color: #94A3B8;
    box-shadow: 0 4px 14px rgba(15, 23, 42, 0.05);
  }
  .builder-card h3 { font-size: var(--text-body); font-family: var(--sans); font-weight: 700; margin: 0; }
  .builder-meta { font-size: var(--text-meta); color: var(--on-surface-muted); }

  /* Native <dialog> Modals with Pure-CSS Scroll Containment */
  dialog.pc-dialog {
    border: 1px solid var(--outline-strong);
    border-radius: var(--radius-lg);
    padding: 0;
    max-width: 680px;
    width: calc(100% - 28px);
    background: var(--surface);
    color: var(--on-surface);
    box-shadow: 0 24px 60px rgba(15, 23, 42, 0.28);
  }
  dialog.pc-dialog.narrow { max-width: 470px; }
  dialog.pc-dialog:modal { overscroll-behavior: contain; }
  dialog.pc-dialog::backdrop {
    background: rgba(15, 23, 42, 0.56);
    overflow: hidden;
    overscroll-behavior: contain;
  }
  .pc-head {
    background: var(--primary);
    color: var(--on-primary);
    padding: 14px 20px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
  }
  .pc-head h2 { margin: 0; font-family: var(--serif); font-size: var(--text-heading); color: var(--on-primary); }
  .pc-body { padding: 20px 22px 24px; }
  .pc-inputs { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-bottom: 14px; }
  @media (max-width: 600px) { .pc-inputs { grid-template-columns: 1fr; } }
  .pc-card-preview {
    background: var(--surface-card);
    border: 1px solid var(--outline-strong);
    border-radius: var(--radius-md);
    overflow: hidden;
    margin-bottom: 12px;
  }
  @media print {
    body > *:not(#postcard-modal) { display: none !important; }
    dialog.pc-dialog { position: static; border: 0; box-shadow: none; max-width: 100%; width: 100%; background: #fff; }
    .pc-head, .pc-inputs, .pc-actions-bar { display: none !important; }
    .pc-card-preview { page-break-inside: avoid; margin-bottom: 16px; border: 1px solid #ccc; }
  }

  /* Hub-and-Spoke Directory Links */
  .hub-groups { display: grid; gap: 18px; margin-top: 14px; }
  .hub-group h3 { font-family: var(--sans); font-size: var(--text-meta); font-weight: 700; color: var(--on-surface-muted); margin: 0 0 8px; }
  .browse-links { display: flex; flex-wrap: wrap; gap: 8px; }
  .browse-chip {
    background: var(--surface-card);
    border: 1px solid var(--outline);
    color: var(--on-surface);
    text-decoration: none;
    font-size: var(--text-meta);
    font-weight: 500;
    padding: 10px 14px;
    border-radius: var(--radius-md);
    min-height: var(--target-min);
    display: inline-flex;
    align-items: center;
    transition: border-color var(--dur-state) var(--ease-out), background-color var(--dur-state) var(--ease-out), color var(--dur-state) var(--ease-out);
  }
  .browse-chip:hover { border-color: var(--primary); color: var(--primary); background: var(--surface-subtle); }

  .site-footer {
    background: var(--surface-card);
    border-top: 1px solid var(--outline);
    padding: 24px 0;
    color: var(--on-surface-muted);
    font-size: var(--text-meta);
  }
  .footer-inner { display: flex; justify-content: space-between; gap: 16px; flex-wrap: wrap; align-items: center; }
  .footer-links { display: flex; gap: 12px 18px; flex-wrap: wrap; align-items: center; }
  .footer-links a { min-height: var(--target-min); min-width: var(--target-min); display: inline-flex; align-items: center; justify-content: center; }

  .legal-panel {
    background: var(--surface-card);
    border: 1px solid var(--outline);
    border-radius: var(--radius-lg);
    padding: 26px 28px;
    max-width: 760px;
  }
  .legal-panel p { margin: 0 0 14px; font-size: var(--text-body); }
  .legal-panel p:last-child { margin-bottom: 0; }

  @media (prefers-reduced-motion: reduce) {
    *, *::before, *::after {
      animation-duration: 0.01ms !important;
      transition-duration: 0.01ms !important;
      scroll-behavior: auto !important;
    }
  }
"""

FONT_HEAD = """<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect x='8' y='2.5' width='19' height='23' rx='3' fill='%23DBEAFE' stroke='%231D4ED8' stroke-width='1.8'/%3E%3Cpath d='M5 7.5C5 6.4 5.9 5.5 7 5.5H18.5L24.5 11.5V27.5C24.5 28.6 23.6 29.5 22.5 29.5H7C5.9 29.5 5 28.6 5 27.5V7.5Z' fill='%230F172A'/%3E%3Cpath d='M18.5 5.5V11.5H24.5L18.5 5.5Z' fill='%232563EB'/%3E%3Crect x='8.5' y='17.5' width='3.2' height='7' rx='0.8' fill='%23FFFFFF'/%3E%3Crect x='13.2' y='13.5' width='3.2' height='11' rx='0.8' fill='%2338BDF8'/%3E%3Crect x='17.9' y='16' width='3.2' height='8.5' rx='0.8' fill='%23FFFFFF'/%3E%3C/svg%3E">
<link rel="alternate" type="application/json" title="BuildFilings Permit Feed" href="permits-index.json">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700&family=Space+Grotesk:wght@600;700&display=optional" rel="stylesheet">"""

LEAFLET_HEAD = """<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" crossorigin="">
<script defer src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js" crossorigin=""></script>"""


def _slug(s: str) -> str:
    clean = re.sub(r"[^a-z0-9]+", "-", str(s or "").lower()).strip("-")
    return clean or "item"


def _humanize_scope(text: str) -> str:
    """Convert shouting ALL-CAPS municipal permit descriptions into clean sentence case."""
    s = re.sub(r"\s+", " ", str(text or "").replace("\u2014", ", ")).strip()
    s = re.sub(r"\|\s*\.", ".", s)
    if not s:
        return ""
    letters = [ch for ch in s if ch.isalpha()]
    if len(letters) < 12:
        return s
    upper_ratio = sum(1 for ch in letters if ch.isupper()) / len(letters)
    if upper_ratio < 0.62:
        return s

    lowered = s.lower()
    # Capitalize start of each sentence
    result = re.sub(r"(^|[.!?]\s+)([a-z])", lambda m: m.group(1) + m.group(2).upper(), lowered)
    # Restore construction/geographic acronyms
    for acr in PRESERVE_ACRONYMS:
        result = re.sub(rf"\b{re.escape(acr.lower())}\b", acr, result)
    return result


def _plain_title(p: dict) -> str:
    t = str(p.get("title") or "").strip()
    t = re.sub(r"^Building/Residential\s*[\u2014-]\s*", "Residential Build at ", t)
    t = re.sub(r"^Building/Commercial\s*[\u2014-]\s*", "Commercial Project at ", t)
    t = re.sub(r"^Building/Mechanical\s*[\u2014-]\s*", "Mechanical / HVAC Job at ", t)
    t = re.sub(r"^Addition/Alteration\s*[\u2014-]\s*", "Remodel / Addition at ", t)
    t = re.sub(r"^Master Use Permit\s*[\u2014-]\s*", "Land-Use Filing at ", t)
    t = re.sub(r"^Single Family New\s*[\u2014-]\s*", "New Custom Home at ", t)
    t = re.sub(r"^New\s*[\u2014-]\s*", "New Construction at ", t)
    t = re.sub(r"^Tenant Improv(?:e)?ment\s*[\u2014-]\s*", "Commercial Build-Out at ", t)
    t = re.sub(r"\s*[\u2014\u2013]\s*", " at ", t)
    t = t.replace("\u2014", "-")
    return t


def _street_name_only(addr: str) -> str:
    s = str(addr or "").strip()
    if not s:
        return "local street"
    street_only = re.sub(r"^\s*\d+[A-Za-z\-]*\s+", "", s).strip()
    return street_only if street_only and street_only != s else "local street"


def _mask_title(p: dict) -> str:
    raw = _plain_title(p)
    addr = str(p.get("address") or "").strip()
    if addr and addr in raw:
        street = _street_name_only(addr)
        masked = raw.replace(f" at {addr}", f" on {street}").replace(addr, street)
    else:
        masked = re.sub(r"\b\d{3,6}[A-Za-z]?\s+", "", raw)
        masked = re.sub(r"\b\d{3,6}\b", "", masked)
    masked = re.sub(r"\([A-Za-z0-9\-\s]{4,}\)$", "", masked)
    return re.sub(r"\s{2,}", " ", masked).strip()


def _dossier_filename(p: dict, idx: int) -> str:
    """Build a human-readable, privacy-safe SEO slug (never embeds locked exact house numbers)."""
    city = _slug(str(p.get("city") or p.get("source") or "puget"))
    masked = _slug(_mask_title(p))[:48].rstrip("-")
    short_hash = hashlib.sha256(str(p.get("id") or f"p{idx}").encode("utf-8")).hexdigest()[:6]
    return f"permit-{city}-{masked}-{short_hash}.html"


def _mask_phone(phone: str) -> str:
    m = re.match(r"^\((\d{3})\)", str(phone or "").strip())
    return f"({m.group(1)}) •••-••••" if m else "(•••) •••-••••"


def _phone_area_code(phone: str) -> str:
    m = re.match(r"^\((\d{3})\)", str(phone or "").strip())
    return m.group(1) if m else ""


def _mask_permit_id(pid: str) -> str:
    s = str(pid or "").strip()
    if len(s) <= 4:
        return "hidden"
    return s[:3] + "•••••"


def _action_window(p: dict) -> str:
    tags = set(p.get("tags") or [])
    st = str(p.get("status") or "").strip().lower()
    if "pre_construction" in tags:
        return "Pitch early (land use)"
    if any(k in st for k in ("permit fees due", "fees due", "ready to issue", "approved")):
        return "Subs booking now"
    if "issued" in st:
        return "Active job site"
    return "Bid window open"


def _stage_index(p: dict) -> int:
    """Return 0..3 index along the 4-stage permit timeline."""
    st = str(p.get("status") or "").strip().lower()
    if "issued" in st:
        return 3
    if any(k in st for k in ("permit fees due", "fees due", "ready to issue", "approved")):
        return 2
    if any(k in st for k in ("review", "correction", "check", "awaiting", "open")):
        return 1
    return 0


def _resolve_coords(p: dict) -> tuple[float, float, float, float]:
    """Return (exact_lat, exact_lon, approx_lat, approx_lon) with neighborhood jitter for locked views."""
    lat = p.get("latitude")
    lon = p.get("longitude")
    city_key = str(p.get("city") or p.get("source") or "").strip().lower()
    fallback = CITY_COORDS.get(city_key, (47.52, -122.28))
    try:
        elat = float(lat) if lat is not None else fallback[0]
        elon = float(lon) if lon is not None else fallback[1]
    except (TypeError, ValueError):
        elat, elon = fallback
    if not (45.4 <= elat <= 49.0 and -124.8 <= elon <= -116.8):
        elat, elon = fallback
    digest = hashlib.sha256(str(p.get("id") or p.get("title") or "").encode("utf-8")).digest()
    dlat = ((digest[0] / 255.0) - 0.5) * 0.011
    dlon = ((digest[1] / 255.0) - 0.5) * 0.015
    if abs(dlat) < 0.0018:
        dlat = 0.0028 if dlat >= 0 else -0.0028
    if abs(dlon) < 0.0018:
        dlon = 0.0032 if dlon >= 0 else -0.0032
    alat = round(elat + dlat, 4)
    alon = round(elon + dlon, 4)
    return round(elat, 6), round(elon, 6), alat, alon


def _extract_scope_only(raw_summary: str) -> str:
    """Strip piped metadata prefix (Est. $, Contractor, Owner, Status, Filed) so Scope reads cleanly as plain prose."""
    raw = str(raw_summary or "").strip()
    if not raw:
        return ""
    body = raw
    if " | " in raw:
        parts = [seg.strip() for seg in raw.split(" | ") if seg.strip()]
        kept: list[str] = []
        meta_prefixes = (
            "est. $", "contractor:", "owner:", "applicant:", "owner-builder",
            "status:", "filed:", "assessed:", "lot:", "zoning:",
            "single family", "commercial", "multifamily", "duplex", "residential",
        )
        for seg in parts:
            low = seg.lower()
            if low.startswith(("status:", "filed:")):
                if ". " in seg:
                    after = seg.split(". ", 1)[1].strip()
                    if after:
                        kept.append(after)
                continue
            if any(low.startswith(pref) for pref in meta_prefixes):
                continue
            if kept or not any(k in seg for k in ("Contractor:", "Owner:", "Applicant:", "Status:", "Filed:", "OWNER-BUILDER", "Est. $")):
                kept.append(seg)
        body = " ".join(kept).strip()
    elif ". " in raw and any(k in raw[:180] for k in ("Contractor:", "Owner:", "Applicant:", "Status:", "Filed:", "OWNER-BUILDER")):
        body = raw.split(". ", 1)[1].strip()
    body = re.sub(r"Filed:\s*\d{4}-\d{2}-\d{2}", "", body)
    return _humanize_scope(body)


def _clean_summary_for_locked(p: dict) -> str:
    body = _extract_scope_only(str(p.get("summary") or ""))
    if not body:
        return ""
    body = re.sub(r"\b\d{4,6}\s+[A-Za-z0-9]+\s+(?:AVE|ST|RD|DR|PL|WAY|LN|CT|BLVD|PKWY)\b", "site address", body, flags=re.IGNORECASE)
    for sensitive in (p.get("owner_name"), p.get("contractor"), p.get("applicant_name")):
        s = str(sensitive or "").strip()
        if len(s) >= 4:
            body = re.sub(re.escape(s), "listed party", body, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", body).strip()


def _fmt_filed_date(iso: str) -> str:
    s = str(iso or "").strip()[:10]
    if len(s) < 10:
        return ""
    try:
        dt = datetime.strptime(s, "%Y-%m-%d")
        return f"Filed {dt.strftime('%b')} {dt.day}, {dt.year}"
    except ValueError:
        return f"Filed {s}"


def _plain_why_unlocked(p: dict) -> str:
    tags = set(p.get("tags") or [])
    assessed = float(p.get("assessed_value") or 0)
    val = float(p.get("valuation") or 0)
    if p.get("gc_phone"):
        gc = p.get("contractor") or "General contractor"
        return f"Builder on file: {gc}. Active WA L&I business phone matched."
    if p.get("owner_builder"):
        worth = f" on a ${assessed:,.0f} assessed parcel" if assessed >= 500_000 else ""
        return f"Residential owner-builder filing{worth}. No general contractor listed."
    if "pre_construction" in tags:
        return "Early land-use review. Building permits have not been issued yet."
    if p.get("absentee_owner"):
        return "Property owner lives off-site. County tax mailing address is on file."
    if val >= 200_000:
        return f"${val:,.0f} project currently in review."
    return f"Active permit filing in {p.get('city') or 'Western Washington'}."


def _plain_why_locked(p: dict) -> str:
    tags = set(p.get("tags") or [])
    assessed = float(p.get("assessed_value") or 0)
    val = float(p.get("valuation") or 0)
    if p.get("gc_phone"):
        return "Listed business builder matched with an active WA L&I phone."
    if p.get("owner_builder"):
        worth = f" on a ${assessed:,.0f} assessed parcel" if assessed >= 500_000 else ""
        return f"Residential owner-builder filing{worth} with no general contractor listed."
    if "pre_construction" in tags:
        return "Early land-use application in review before construction starts."
    if p.get("absentee_owner"):
        return "Off-site property owner detected; county tax mailing address available on unlock."
    if val >= 200_000:
        return f"${val:,.0f} project currently in review."
    return f"Active permit filing in {p.get('city') or 'Western Washington'}."


def _is_greenlit_status(p: dict) -> bool:
    if p.get("status_changed"):
        return True
    st = str(p.get("status") or "").strip().lower()
    return any(k in st for k in ("permit fees due", "fees due", "ready to issue", "approved", "issued"))


def _opportunity_badge(p: dict) -> tuple[str, str, str]:
    tags = set(p.get("tags") or [])
    if p.get("owner_builder"):
        return "type-ob", "signal-ob", "Owner-builder (no GC)"
    if p.get("gc_phone"):
        return "type-gc", "signal-gc", "GC phone on file"
    if "pre_construction" in tags:
        return "type-plan", "signal-inv", "Early land use"
    if p.get("absentee_owner"):
        return "type-plan", "signal-inv", "Off-site owner"
    return "", "", "Active permit"


def _pick_sample_ids(permits: list[dict], count: int = 2) -> set[str]:
    chosen: list[str] = []
    gc_pick = next((str(p.get("id") or "") for p in permits if p.get("gc_phone") and p.get("id")), "")
    ob_pick = next((str(p.get("id") or "") for p in permits if p.get("owner_builder") and p.get("id") and str(p.get("id")) != gc_pick), "")
    for cid in (gc_pick, ob_pick):
        if cid:
            chosen.append(cid)
    for p in permits:
        if len(chosen) >= count:
            break
        pid = str(p.get("id") or "")
        if pid and pid not in chosen:
            chosen.append(pid)
    return set(chosen[:count])


def _encode_priv(payload: dict) -> str:
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return base64.b64encode(raw).decode("ascii")


def _og_meta(title: str, description: str, url: str) -> str:
    return (
        f'<meta property="og:type" content="website">\n'
        f'<meta property="og:site_name" content="BuildFilings">\n'
        f'<meta property="og:title" content="{html.escape(title)}">\n'
        f'<meta property="og:description" content="{html.escape(description)}">\n'
        f'<meta property="og:url" content="{html.escape(url)}">\n'
        f'<meta name="twitter:card" content="summary">'
    )


NAV_SCRIPT = """<script>
(() => {
  if (!Object.hasOwn(HTMLElement.prototype, "popover")) {
    const s = document.createElement("script");
    s.src = "https://unpkg.com/@oddbird/popover-polyfill@latest/dist/popover.min.js";
    s.defer = true;
    document.head.appendChild(s);
  }
  const menu = document.getElementById("site-menu");
  if (!menu) return;
  const mq = window.matchMedia("(min-width: 860px)");
  const syncMenu = () => {
    if (mq.matches) {
      menu.removeAttribute("popover");
    } else {
      menu.setAttribute("popover", "auto");
    }
  };
  syncMenu();
  if (mq.addEventListener) mq.addEventListener("change", syncMenu);
  menu.querySelectorAll("a").forEach(a => {
    a.addEventListener("click", () => {
      if (!mq.matches && typeof menu.hidePopover === "function") {
        try { menu.hidePopover(); } catch (_e) {}
      }
    });
  });
})();
</script>"""


def _header_html(is_index: bool = False, active: str = "") -> str:
    if is_index:
        cta_el = '<button class="nav-cta" id="nav-unlock-btn" type="button">Weekly leads</button>'
    else:
        cta_el = '<a class="nav-cta" href="index.html#unlock">Weekly leads</a>'
    cur_idx = ' aria-current="page"' if active == "index" else ""
    cur_bld = ' aria-current="page"' if active == "builders" else ""
    cur_abt = ' aria-current="page"' if active == "about" else ""
    return f"""<a class="skip-link visually-hidden" href="#main-content">Skip to permits</a>
<header class="site-header">
  <div class="wrap">
    <div class="nav-bar">
      <a class="brand" href="index.html">{LOGO_SVG}<span>Build<span class="brand-accent">Filings</span></span></a>
      <nav class="site-nav" aria-label="Primary">
        <button class="menu-button" type="button" popovertarget="site-menu" popovertargetaction="toggle" aria-controls="site-menu">
          {MENU_SVG}<span>Menu</span>
        </button>
        <ul id="site-menu" class="site-menu" popover="auto">
          <li><a href="index.html#jobs"{cur_idx}>Permits</a></li>
          <li><a href="builders.html"{cur_bld}>Builders</a></li>
          <li><a href="about.html"{cur_abt}>How it works</a></li>
          <li><a href="index.html#plans">Pricing</a></li>
        </ul>
      </nav>
      <div class="header-actions">{cta_el}</div>
    </div>
  </div>
</header>"""


def _footer_html(contact_email: str) -> str:
    mail = (
        f'<a href="mailto:{html.escape(contact_email)}">{html.escape(contact_email)}</a>'
        if contact_email
        else "<span>Email support</span>"
    )
    removal_href = (
        f"mailto:{urllib.parse.quote(contact_email)}?subject={urllib.parse.quote('BuildFilings Listing Removal Request')}"
        f"&body={urllib.parse.quote('Please remove the following permit or business contact from BuildFilings:\\n\\nPermit or address:\\nReason:\\n')}"
        if contact_email
        else "privacy.html"
    )
    return f"""<footer class="site-footer">
  <div class="wrap footer-inner">
    <div><strong>BuildFilings</strong>: Western Washington building permits across King, Snohomish, Pierce, Kitsap, and Clark Counties paired with county tax records and active Washington L&amp;I business registrations. Public records only; verify with the issuing jurisdiction and confirm TCPA/DNC compliance before contacting any business.</div>
    <div class="footer-links">
      {mail}
      <a href="builders.html">Active WA Builders</a>
      <a href="about.html">How it works</a>
      <a href="{html.escape(removal_href)}">Request listing removal</a>
      <a href="terms.html">Terms</a>
      <a href="privacy.html">Privacy</a>
    </div>
  </div>
</footer>
{NAV_SCRIPT}"""


def _job_card_html(
    p: dict,
    *,
    locked: bool = False,
    is_sample: bool = False,
    unlock_href: str = "index.html#unlock",
    card_id: str = "",
    dossier_href: str = "",
) -> str:
    card_cls, sig_cls, sig_label = _opportunity_badge(p)
    val = float(p.get("valuation") or 0)
    assessed = float(p.get("assessed_value") or 0)
    val_str = f"${val:,.0f}" if val > 0 else "Unlisted"
    assessed_str = f"${assessed:,.0f}" if assessed > 0 else "Unlisted"
    city = html.escape(str(p.get("city") or ""))
    county = html.escape(str(p.get("county") or infer_county(str(p.get("source") or ""), str(p.get("city") or ""))))
    zipcode = html.escape(str(p.get("zip") or ""))
    loc_label = f"{city}, {county} Co. {zipcode}".strip() if (city and county and county.lower() not in city.lower()) else f"{city} {zipcode}".strip()
    stage = html.escape(str(p.get("status") or "Active"))
    action_win = html.escape(_action_window(p))

    score_val = int(p.get("lead_score") or 0)
    score_tier = "tier-top" if score_val >= 75 else ("tier-strong" if score_val >= 55 else "tier-std")
    score_pill = f'<span class="score-badge {score_tier}">BidScore {score_val}</span>' if score_val > 0 else ""

    meta_parts = []
    if loc_label:
        meta_parts.append(f'<span class="meta-loc tabular">{loc_label}</span>')
    filed_lbl = _fmt_filed_date(str(p.get("filed") or ""))
    if filed_lbl:
        meta_parts.append(f'<span class="tabular">{html.escape(filed_lbl)}</span>')
    if sig_label:
        scls = sig_cls or "signal-std"
        meta_parts.append(f'<span class="sig-inline {scls}"><span class="sig-dot" aria-hidden="true"></span>{sig_label}</span>')
    if is_sample:
        meta_parts.append('<span class="signal-sample">Open sample</span>')
    if _is_greenlit_status(p) and p.get("status"):
        meta_parts.append(f'<span class="signal-stage">{stage}</span>')
    meta_joined = ' <span class="meta-sep" aria-hidden="true">&middot;</span> '.join(meta_parts)

    metrics_bits = [
        f'<span>Budget: <strong>{val_str}</strong></span>',
        f'<span>Assessed parcel: <strong>{assessed_str}</strong></span>',
    ]
    if p.get("lot_sqft"):
        metrics_bits.append(f'<span>Lot: <strong>{int(p["lot_sqft"]):,} sq ft</strong></span>')
    id_attr = f' id="{html.escape(card_id)}"' if card_id else ""

    if locked:
        masked_title = html.escape(_mask_title(p))
        title_inner = f'<a href="{html.escape(dossier_href)}">{masked_title}</a>' if dossier_href else masked_title
        street = html.escape(_street_name_only(str(p.get("address") or "")))
        why = html.escape(_plain_why_locked(p))
        scope = html.escape(_clean_summary_for_locked(p))
        shield_bits = [
            f'<span class="shield-item">{LOCK_SVG} '
            f'<span><span class="blur-mask" aria-hidden="true">14208</span> {street}'
            f'<span class="visually-hidden"> (house number hidden until email unlock)</span></span></span>'
        ]
        if p.get("gc_phone"):
            area = html.escape(_phone_area_code(str(p["gc_phone"])))
            area_sr = f"Area code {area} " if area else ""
            shield_bits.append(
                f'<span class="shield-item">{PHONE_SVG} '
                f'<span aria-hidden="true">{html.escape(_mask_phone(str(p["gc_phone"])))}</span>'
                f'<span class="visually-hidden">{area_sr}WA L&amp;I business phone hidden until email unlock</span></span>'
            )
        dossier_btn = f'<a class="btn text-action sm" href="{html.escape(dossier_href)}">View dossier</a>' if dossier_href else ""

        return f"""<article class="job-card {card_cls} is-shielded"{id_attr}>
  <div class="job-top">
    <div class="job-meta-line">{score_pill}{meta_joined}</div>
    <span class="window-label">{action_win}</span>
  </div>
  <h3 class="job-title">{title_inner}</h3>
  <p class="job-why">{why}</p>
  <p class="job-desc">{scope}</p>
  <div class="compact-metrics">{"".join(metrics_bits)}</div>
  <div class="shield-bar">
    <div class="shield-items">{"".join(shield_bits)}</div>
    <div style="display:flex;gap:6px;flex-wrap:wrap;">
      {dossier_btn}
      <a class="btn sm" href="{html.escape(unlock_href)}">{LOCK_SVG} Unlock</a>
    </div>
  </div>
</article>"""

    title = html.escape(_plain_title(p))
    why = html.escape(_plain_why_unlocked(p))
    scope = html.escape(_extract_scope_only(str(p.get("summary") or "")))
    url = html.escape(str(p.get("url") or "#"))
    title_href = html.escape(dossier_href) if dossier_href else url
    title_target = "" if dossier_href else ' target="_blank" rel="noopener"'
    script_raw = str(p.get("outreach_script") or synthesize_outreach_script(p))
    sms_raw = str(p.get("sms_url") or format_sms_href(str(p.get("gc_phone") or ""), script_raw))

    actions = []
    if p.get("gc_phone"):
        ph = html.escape(str(p["gc_phone"]))
        actions.append(f'<a class="btn call sm" href="tel:{ph}">{PHONE_SVG} Call {ph}</a>')
    if sms_raw:
        actions.append(f'<a class="btn secondary sm" href="{html.escape(sms_raw)}">{SMS_SVG} Text GC</a>')
    actions.append(
        f'<button class="btn secondary sm copy-script-btn" type="button" data-script="{html.escape(script_raw)}">'
        f'{COPY_SVG} Copy Intro Script</button>'
    )
    if dossier_href:
        actions.append(f'<a class="btn text-action sm" href="{html.escape(dossier_href)}">View dossier</a>')
    actions.append(f'<a class="btn text-action sm" href="{url}" target="_blank" rel="noopener">{DOC_SVG} City Permit</a>')

    dnc_line = (
        '<div class="dnc-note">Phone from active WA L&amp;I public business registry. Not DNC-scrubbed; manual B2B inquiries only.</div>'
        if p.get("gc_phone")
        else ""
    )

    return f"""<article class="job-card {card_cls}"{id_attr}>
  <div class="job-top">
    <div class="job-meta-line">{score_pill}{meta_joined}</div>
    <span class="window-label">{action_win}</span>
  </div>
  <h3 class="job-title"><a href="{title_href}"{title_target}>{title}</a></h3>
  <p class="job-why">{why}</p>
  <p class="job-desc">{scope}</p>
  <div class="compact-metrics">{"".join(metrics_bits)}</div>
  <div class="job-actions">{"".join(actions)}</div>
  {dnc_line}
</article>"""


def _render_vs_city_portal_html(sample_permit: dict | None) -> str:
    if not sample_permit:
        return ""
    city = html.escape(str(sample_permit.get("city") or "Puget Sound"))
    title = html.escape(_plain_title(sample_permit))
    status = html.escape(str(sample_permit.get("status") or "In Review"))
    val = float(sample_permit.get("valuation") or 0)
    val_city = f"${val:,.0f}" if val > 0 else "Blank / unlisted"
    assessed = float(sample_permit.get("assessed_value") or 0)
    assessed_str = f"${assessed:,.0f} county tax assessment" if assessed > 0 else "County parcel & zoning joined"
    score = int(sample_permit.get("lead_score") or 80)
    action_win = html.escape(_action_window(sample_permit))
    if sample_permit.get("gc_phone"):
        contact_bf = f"Active WA L&amp;I phone ({html.escape(str(sample_permit['gc_phone']))}) + SMS intro"
    elif sample_permit.get("owner_builder"):
        contact_bf = "Owner-builder flagged + 1-click 4&times;6 mailed postcard"
    else:
        contact_bf = "Entity record + 1-click intro script &amp; 4&times;6 postcard"

    return f"""<section class="vs-band" id="compare">
  <h2 class="section-title">Why not just check the {city} permit site?</h2>
  <p class="section-sub" style="margin-bottom:0;">City and county portals are built for submitting your own permit, not tracking work across five Washington counties. Here is one live record compared side by side:</p>
  <div class="vs-grid">
    <div class="vs-col">
      <h3>What the raw {city} portal gives you</h3>
      <ul class="vs-list">
        <li><span>Listing</span><span class="vs-miss">{title}</span></li>
        <li><span>Raw status</span><span class="vs-miss">{status}</span></li>
        <li><span>Listed project budget</span><span class="vs-miss tabular">{val_city}</span></li>
        <li><span>Assessed value &amp; zoning</span><span class="vs-miss">Not shown (separate county lookup)</span></li>
        <li><span>Builder phone / owner flag</span><span class="vs-miss">Not shown (search WA L&amp;I manually)</span></li>
        <li><span>Builder tracking across counties</span><span class="vs-miss">None (check 10 portals by hand)</span></li>
      </ul>
    </div>
    <div class="vs-col is-bf">
      <h3>What BuildFilings adds automatically</h3>
      <ul class="vs-list">
        <li><span>Priority rank</span><span class="vs-hit tabular">BidScore {score} / 100</span></li>
        <li><span>Hiring window</span><span class="vs-hit">{action_win}</span></li>
        <li><span>Assessed parcel value</span><span class="vs-hit tabular">{assessed_str}</span></li>
        <li><span>Decision-maker path</span><span class="vs-hit">{contact_bf}</span></li>
        <li><span>Noise removal</span><span class="vs-hit">Government &amp; minor OTC filings stripped</span></li>
        <li><span>Cross-county coverage</span><span class="vs-hit">5 WA counties (10 feeds) in one view</span></li>
      </ul>
    </div>
  </div>
</section>"""


def _render_permit_dossier_page(
    *,
    p: dict,
    dossier_file: str,
    is_sample: bool,
    nearby_links: list[tuple[str, str, str]],
    builder_href: str,
    base_url: str,
    contact_email: str,
) -> str:
    """Render an OpenWashington-inspired calm 2-column dossier page for a single permit."""
    city = str(p.get("city") or "Puget Sound")
    zipcode = str(p.get("zip") or "")
    city_href = f"{_slug(city)}-building-permits.html"
    canonical = f"{base_url.rstrip('/')}/{dossier_file}"

    masked_title = _mask_title(p)
    open_title = _plain_title(p)
    page_heading = open_title if is_sample else masked_title
    page_title = f"{masked_title}, {city}: Permit Status, Value & Scope | BuildFilings"
    val = float(p.get("valuation") or 0)
    assessed = float(p.get("assessed_value") or 0)
    val_str = f"${val:,.0f}" if val > 0 else "Unlisted"
    assessed_str = f"${assessed:,.0f}" if assessed > 0 else "Unlisted"
    lot_str = f"{int(p['lot_sqft']):,} sq ft" if p.get("lot_sqft") else "Unlisted"
    score = int(p.get("lead_score") or 0)
    score_tier = "tier-top" if score >= 75 else ("tier-strong" if score >= 55 else "tier-std")
    action_win = _action_window(p)
    stage = str(p.get("status") or "Active")
    factors = list(p.get("score_factors") or bidscore_factors(p))
    card_cls, sig_cls, sig_label = _opportunity_badge(p)

    description = (
        f"{masked_title} in {city} {zipcode}. BidScore {score}/100, {action_win}, "
        f"estimated budget {val_str}, county parcel value {assessed_str}."
    )
    json_ld = json.dumps({
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "WebPage",
                "name": page_title,
                "description": description,
                "url": canonical,
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "Puget Sound Permits", "item": f"{base_url.rstrip('/')}/index.html"},
                    {"@type": "ListItem", "position": 2, "name": f"{city} Permits", "item": f"{base_url.rstrip('/')}/{city_href}"},
                    {"@type": "ListItem", "position": 3, "name": masked_title, "item": canonical},
                ],
            },
        ],
    })

    script_txt = str(p.get("outreach_script") or synthesize_outreach_script(p))
    sms_txt = str(p.get("sms_url") or format_sms_href(str(p.get("gc_phone") or ""), script_txt))
    entity_owner = filter_business_entity_name(str(p.get("owner_name") or ""))
    priv_payload = {
        "id": str(p.get("id") or ""),
        "title": open_title,
        "why": _plain_why_unlocked(p),
        "scope": _extract_scope_only(str(p.get("summary") or "")) or "Active building permit filing.",
        "owner_name": entity_owner,
        "contractor": str(p.get("contractor") or ""),
        "gc_phone": str(p.get("gc_phone") or ""),
        "gc_license": str(p.get("gc_license") or ""),
        "address": str(p.get("address") or ""),
        "mailing_address": str(p.get("mailing_address") or ""),
        "outreach_script": script_txt,
        "sms_url": sms_txt,
        "url": str(p.get("url") or ""),
        "assessor_url": str(p.get("assessor_url") or ""),
        "maps_url": str(p.get("maps_url") or ""),
    }

    locked_scope = _clean_summary_for_locked(p) or "Active municipal building permit filing."
    open_scope = priv_payload["scope"]
    locked_why = _plain_why_locked(p)
    open_why = priv_payload["why"]
    street_only = _street_name_only(str(p.get("address") or ""))
    nice_tags = ", ".join(TRADE_PLAIN_LABELS.get(t, t) for t in (p.get("tags") or []))
    cur_idx = _stage_index(p)

    stage_labels = [
        ("Filed & Intake Screening", "Initial application submitted to the city portal"),
        ("Plan Review & Corrections", "Reviewers check code; best window for early bids"),
        ("Permit Fees Due / Approved", "Project greenlit; GCs finalize subcontractor schedules"),
        ("Permit Issued / Active Site", "Active construction; finish trades and job-site suppliers"),
    ]
    timeline_html = []
    for i, (st_title, st_note) in enumerate(stage_labels):
        cls = "is-current" if i == cur_idx else ("is-done" if i < cur_idx else "")
        timeline_html.append(
            f'<li class="stage-step {cls}"><span class="stage-dot" aria-hidden="true"></span>'
            f'<div><div>{html.escape(st_title)}</div><div style="opacity:0.85;font-weight:400;">{html.escape(st_note)}</div></div></li>'
        )

    nearby_html = "".join(
        f'<li><a class="nearby-link" href="{html.escape(href)}"><strong>{html.escape(lbl)}</strong></a>'
        f'<div style="color:var(--on-surface-muted);">{html.escape(meta)}</div></li>'
        for href, lbl, meta in nearby_links
    ) or f'<li><a class="nearby-link" href="{html.escape(city_href)}">Browse all active {html.escape(city)} permits</a></li>'

    signup_endpoint = f"https://formsubmit.co/ajax/{urllib.parse.quote(contact_email)}" if contact_email else ""
    filed_lbl = _fmt_filed_date(str(p.get("filed") or ""))
    dossier_data = {
        "permit_key": dossier_file,
        "sample": is_sample,
        "city": city,
        "zip": zipcode,
        "filed_lbl": filed_lbl,
        "status": stage,
        "score": score,
        "val_str": val_str,
        "assessed_str": assessed_str,
        "action_win": action_win,
        "factors": factors,
        "canonical": canonical,
        "masked_title": masked_title,
        "masked_street": street_only,
        "masked_phone": _mask_phone(str(p.get("gc_phone") or "")) if p.get("gc_phone") else "",
        "phone_area": _phone_area_code(str(p.get("gc_phone") or "")) if p.get("gc_phone") else "",
        "has_gc_phone": bool(p.get("gc_phone")),
        "owner_builder": bool(p.get("owner_builder")),
        "zoning": str(p.get("zoning") or ""),
        "present_use": str(p.get("present_use") or ""),
        "lot_str": lot_str,
        "nice_tags": nice_tags,
        "locked_scope": locked_scope,
        "locked_why": locked_why,
        "builder_href": builder_href,
        "contact_email": contact_email,
        "priv": _encode_priv(priv_payload),
    }
    if is_sample:
        dossier_data["open"] = priv_payload

    data_json = json.dumps(dossier_data).replace("</", "<\\/")

    # SSR defaults (strictly shielded for non-samples)
    init_scope = html.escape(open_scope if is_sample else locked_scope)
    init_why = html.escape(open_why if is_sample else locked_why)
    init_addr = (
        html.escape(f"{priv_payload['address']}, {city} {zipcode}".strip(", "))
        if is_sample
        else f'<span class="blur-mask" aria-hidden="true">14208</span> {html.escape(street_only)}<span class="visually-hidden"> (house number hidden until email unlock)</span>'
    )
    init_permit_num = html.escape(priv_payload["id"]) if is_sample else "Unlock to view"

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(page_title)}</title>
<meta name="description" content="{html.escape(description)}">
<link rel="canonical" href="{html.escape(canonical)}">
{_og_meta(page_title, description, canonical)}
{FONT_HEAD}
<script type="application/ld+json">{json_ld}</script>
<style>{SHARED_CSS}</style>
</head>
<body>
{_header_html(is_index=False)}

<main id="main-content" tabindex="-1">
  <div class="wrap narrow">
    <nav class="breadcrumb" aria-label="Breadcrumb">
      <a href="index.html">All permits</a>
      <span aria-hidden="true">/</span>
      <a href="{html.escape(city_href)}">{html.escape(city)}</a>
      <span aria-hidden="true">/</span>
      <span>Job dossier</span>
    </nav>

    <section class="dossier-hero">
      <div class="job-top" style="margin-bottom:10px;">
        <div class="job-meta-line">
          <span class="score-badge {score_tier}">BidScore {score}</span>
          <span class="meta-loc tabular">{html.escape(f"{city} {zipcode}".strip())}</span>
          {f'<span class="meta-sep" aria-hidden="true">&middot;</span><span class="tabular">{html.escape(filed_lbl)}</span>' if filed_lbl else ''}
          <span class="meta-sep" aria-hidden="true">&middot;</span>
          <span class="sig-inline {sig_cls or 'signal-std'}"><span class="sig-dot" aria-hidden="true"></span>{html.escape(sig_label)}</span>
          <span class="meta-sep" aria-hidden="true">&middot;</span>
          <span class="window-label">{html.escape(action_win)}</span>
        </div>
        <span style="font-size:var(--text-meta);color:var(--on-surface-muted);">{html.escape(stage)}</span>
      </div>
      <h1 id="dossier-heading">{html.escape(page_heading)}</h1>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:14px;" id="dossier-top-actions">
        <a class="btn pine sm" href="#follow-permit">{BELL_SVG} Follow this permit</a>
        <button class="btn secondary sm" id="dossier-copy-md" type="button">{DOC_SVG} Copy brief (.md)</button>
        <button class="btn secondary sm" id="dossier-share-btn" type="button">{COPY_SVG} Share link</button>
      </div>
    </section>

    <div class="dossier-grid">
      <div class="dossier-card">
        <div class="dossier-block">
          <h2 class="dossier-label">Project Scope</h2>
          <p id="dossier-scope" style="margin:0;">{init_scope}</p>
        </div>

        <div class="dossier-block">
          <h2 class="dossier-label">Bid Opportunity Summary</h2>
          <p id="dossier-why" style="margin:0;font-weight:500;">{init_why}</p>
          {f'<p style="margin:8px 0 0;font-size:var(--text-meta);color:var(--on-surface-muted);">BidScore signals: {" &middot; ".join(html.escape(f) for f in factors)}</p>' if factors else ''}
        </div>

        <div class="dossier-block">
          <h2 class="dossier-label">Filing &amp; Property Record</h2>
          <dl class="detail-grid" id="dossier-dl">
            <div class="detail-item"><dt>Site Address</dt><dd>{init_addr}</dd></div>
            <div class="detail-item"><dt>Permit Number</dt><dd class="tabular">{init_permit_num}</dd></div>
            <div class="detail-item"><dt>City Status</dt><dd>{html.escape(stage)}</dd></div>
            <div class="detail-item"><dt>Zoning</dt><dd>{html.escape(str(p.get("zoning") or "Unlisted"))}</dd></div>
            <div class="detail-item"><dt>Property Type</dt><dd>{html.escape(str(p.get("present_use") or "Unlisted"))}</dd></div>
            <div class="detail-item"><dt>Matched Trades</dt><dd>{html.escape(nice_tags or "General Building")}</dd></div>
          </dl>
          <div id="dossier-unlocked-actions" style="margin-top:14px;"></div>
        </div>
      </div>

      <aside class="dossier-card" aria-label="Permit numbers at a glance">
        <h2 class="dossier-label">At a Glance</h2>
        <ul class="glance-list">
          <li><span>BidScore rank</span><strong>{score} / 100</strong></li>
          {f'<li><span>Filing date</span><strong>{html.escape(filed_lbl.replace("Filed ", ""))}</strong></li>' if filed_lbl else ''}
          <li><span>Estimated budget</span><strong>{val_str}</strong></li>
          <li><span>Assessed parcel value</span><strong>{assessed_str}</strong></li>
          <li><span>Lot size</span><strong>{lot_str}</strong></li>
          <li><span>Hiring window</span><strong>{html.escape(action_win)}</strong></li>
        </ul>
        <div class="dossier-block" id="dossier-contact-card">
          <h2 class="dossier-label">Direct Outreach</h2>
          <p style="margin:0 0 12px;font-size:var(--text-meta);color:var(--on-surface-muted);">Unlock with your email below to reveal exact street numbers, business entity records, WA L&amp;I phones, intro scripts, and printable 4&times;6 postcards.</p>
          <a class="btn sm" href="#follow-permit" style="width:100%;">{LOCK_SVG} Unlock full contact record</a>
        </div>
      </aside>
    </div>

    <div class="dossier-split-row">
      <section class="dossier-card" aria-labelledby="timeline-heading">
        <h2 class="dossier-label" id="timeline-heading">Permit Stage Timeline</h2>
        <ol class="stage-steps">{"".join(timeline_html)}</ol>
      </section>

      <section class="dossier-card" aria-labelledby="nearby-heading">
        <h2 class="dossier-label" id="nearby-heading">Related Active Filings in {html.escape(city)}</h2>
        <ul class="nearby-list">{nearby_html}</ul>
      </section>
    </div>

    <section class="unlock-strip" id="follow-permit" aria-labelledby="follow-heading">
      <div id="dossier-locked-form-wrap">
        <div class="unlock-strip-head">
          <h2 id="follow-heading">Follow this permit &amp; join BuildFilings Weekly</h2>
          <p class="unlock-strip-copy">We will email you if this filing moves to Fees Due, Approved, or Issued, send our free weekly local brief, and unlock exact street numbers and WA L&amp;I business phones right after confirmation.</p>
        </div>
        <form class="unlock-inline-form" id="dossier-unlock-form">
          <div class="field-group">
            <label for="dossier-email">Work email</label>
            <input class="text-input" id="dossier-email" name="email" type="email" required autocomplete="email" spellcheck="false" enterkeyhint="done" placeholder="you@company.com" data-error="dossier-email-error">
            <div id="dossier-email-error" class="field-error">Enter a valid work email like name@company.com.</div>
          </div>
          <div class="field-group">
            <label for="dossier-trade">Primary trade</label>
            <select class="select-input" id="dossier-trade" name="trade">
              <option value="all">All building trades</option>
              <option value="remodel">Remodels &amp; additions</option>
              <option value="adu">ADUs &amp; cottages</option>
              <option value="commercial_ti">Commercial build-outs</option>
              <option value="hvac">HVAC &amp; mechanical</option>
              <option value="electrical">Electrical &amp; panels</option>
              <option value="foundation">Foundation &amp; concrete</option>
              <option value="roof">Roofing</option>
              <option value="plumbing">Plumbing</option>
            </select>
          </div>
          <div class="unlock-submit-col">
            <button class="btn" id="dossier-submit-btn" type="submit">Follow &amp; unlock free</button>
          </div>
        </form>
        <div id="dossier-signup-status" class="signup-status" role="alert" hidden></div>
      </div>
      <div id="dossier-unlocked-unfollowed" hidden>
        <div class="unlock-strip-head">
          <h2>Want alerts if this permit changes status?</h2>
          <p class="unlock-strip-copy" style="margin-bottom:12px;">Your email (<span id="dossier-unfollowed-email"></span>) already unlocks full details above, but you are not following this specific permit yet.</p>
        </div>
        <button class="btn" id="dossier-follow-only-btn" type="button">{BELL_SVG} Follow this permit</button>
        <div id="dossier-follow-status" class="signup-status" role="alert" hidden></div>
      </div>
      <div id="dossier-unlocked-banner" hidden>
        <strong style="color:var(--on-call-container);">Following this permit for <span id="dossier-member-email"></span></strong>
        <p class="unlock-strip-copy" style="margin:4px 0 0;">Exact address, business entity record, and outreach links are unlocked above. Return to the <a href="index.html#jobs">live Western WA permit feed</a> anytime.</p>
      </div>
    </section>
  </div>
</main>

{_footer_html(contact_email)}
<div id="bf-announcer" class="visually-hidden" aria-live="polite"></div>

<script>
const DOSSIER = {data_json};
const SIGNUP_ENDPOINT = {json.dumps(signup_endpoint)};
const PHONE_ICON = {json.dumps(PHONE_SVG)};
const SMS_ICON = {json.dumps(SMS_SVG)};
const COPY_ICON = {json.dumps(COPY_SVG)};
const MAP_ICON = {json.dumps(MAP_SVG)};
const DOC_ICON = {json.dumps(DOC_SVG)};

function esc(s) {{
  return String(s || "").replace(/[&<>"']/g, c => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}}[c]));
}}
function announce(msg) {{
  const el = document.getElementById("bf-announcer");
  if (!el) return;
  el.textContent = "";
  setTimeout(() => {{ el.textContent = msg; }}, 100);
}}
function decodePriv(b64) {{
  try {{
    const bin = atob(b64);
    const bytes = Uint8Array.from(bin, c => c.charCodeAt(0));
    return JSON.parse(new TextDecoder().decode(bytes));
  }} catch (_e) {{ return {{}}; }}
}}

let memberEmail = "";
try {{ memberEmail = (localStorage.getItem("bf_member_email") || "").trim(); }} catch (_e) {{}}
function loadFollowedSet() {{
  try {{ return new Set(JSON.parse(localStorage.getItem("bf_followed_permits") || "[]")); }}
  catch (_e) {{ return new Set(); }}
}}
function saveFollowedSet(s) {{
  try {{ localStorage.setItem("bf_followed_permits", JSON.stringify(Array.from(s))); }}
  catch (_e) {{}}
}}
const followedPermits = loadFollowedSet();

async function postPermitFollow(payload) {{
  if (!SIGNUP_ENDPOINT) return {{ ok: false, reason: "Signup service is not configured." }};
  try {{
    const res = await fetch(SIGNUP_ENDPOINT, {{
      method: "POST",
      headers: {{ "Content-Type": "application/json", "Accept": "application/json" }},
      body: JSON.stringify(payload)
    }});
    if (!res.ok) return {{ ok: false, reason: "Could not confirm signup (HTTP " + res.status + ")." }};
    let data = {{}};
    try {{ data = await res.json(); }} catch (_e) {{}}
    if (data && String(data.success).toLowerCase() === "false") {{
      return {{ ok: false, reason: data.message || "Signup service rejected the request." }};
    }}
    return {{ ok: true }};
  }} catch (_err) {{
    return {{ ok: false, reason: "Request was blocked or offline. Please try again." }};
  }}
}}

function renderDossierState() {{
  const priv = DOSSIER.open || (memberEmail ? decodePriv(DOSSIER.priv) : null);
  const isFollowed = followedPermits.has(DOSSIER.permit_key);
  const strip = document.getElementById("follow-permit");
  const formWrap = document.getElementById("dossier-locked-form-wrap");
  const unfollowedWrap = document.getElementById("dossier-unlocked-unfollowed");
  const followedWrap = document.getElementById("dossier-unlocked-banner");

  if (memberEmail && isFollowed) {{
    if (strip) strip.classList.add("is-open");
    if (formWrap) formWrap.hidden = true;
    if (unfollowedWrap) unfollowedWrap.hidden = true;
    if (followedWrap) followedWrap.hidden = false;
    document.getElementById("dossier-member-email").textContent = memberEmail;
  }} else if (memberEmail) {{
    if (strip) strip.classList.remove("is-open");
    if (formWrap) formWrap.hidden = true;
    if (unfollowedWrap) unfollowedWrap.hidden = false;
    if (followedWrap) followedWrap.hidden = true;
    document.getElementById("dossier-unfollowed-email").textContent = memberEmail;
  }} else {{
    if (strip) strip.classList.remove("is-open");
    if (formWrap) formWrap.hidden = false;
    if (unfollowedWrap) unfollowedWrap.hidden = true;
    if (followedWrap) followedWrap.hidden = true;
  }}
  if (!priv) return;

  document.getElementById("dossier-heading").textContent = priv.title || DOSSIER.masked_title;
  document.getElementById("dossier-scope").textContent = priv.scope || "";
  document.getElementById("dossier-why").textContent = priv.why || "";

  const rows = [
    ["Site Address", esc((priv.address + ", " + DOSSIER.city + " " + DOSSIER.zip).trim())],
    ["Permit Number", esc(priv.id)],
    ["City Status", esc(DOSSIER.status)],
    ["Zoning", esc(DOSSIER.zoning || "Unlisted")],
    ["Lot Size", esc(DOSSIER.lot_str || "Unlisted")],
    ["Matched Trades", esc(DOSSIER.nice_tags || "General Building")]
  ];
  if (priv.owner_name) rows.push(["Entity / Business Owner", esc(priv.owner_name)]);
  if (priv.contractor) {{
    const gcVal = DOSSIER.builder_href
      ? '<a href="' + esc(DOSSIER.builder_href) + '">' + esc(priv.contractor) + '</a>'
      : esc(priv.contractor);
    rows.push(["Listed Contractor", gcVal]);
  }}
  if (priv.gc_license) rows.push(["WA L&I License #", esc(priv.gc_license)]);
  if (priv.mailing_address) rows.push(["Tax Mailing Address", esc(priv.mailing_address)]);
  if (priv.assessor_url) rows.push(["County Tax Record", '<a href="' + esc(priv.assessor_url) + '" target="_blank" rel="noopener">Open County Assessor</a>']);

  document.getElementById("dossier-dl").innerHTML = rows.map(([k, v]) =>
    '<div class="detail-item"><dt>' + k + '</dt><dd class="tabular">' + v + '</dd></div>'
  ).join("");

  const acts = [];
  if (priv.gc_phone) acts.push('<a class="btn call sm" href="tel:' + esc(priv.gc_phone) + '">' + PHONE_ICON + ' Call ' + esc(priv.gc_phone) + '</a>');
  if (priv.sms_url) acts.push('<a class="btn secondary sm" href="' + esc(priv.sms_url) + '">' + SMS_ICON + ' Text GC</a>');
  acts.push('<button class="btn secondary sm" id="dossier-copy-script" type="button">' + COPY_ICON + ' Copy Intro Script</button>');
  if (priv.maps_url) acts.push('<a class="btn text-action sm" href="' + esc(priv.maps_url) + '" target="_blank" rel="noopener">' + MAP_ICON + ' Street View</a>');
  if (priv.url) acts.push('<a class="btn text-action sm" href="' + esc(priv.url) + '" target="_blank" rel="noopener">' + DOC_ICON + ' Official City Permit</a>');

  const dnc = priv.gc_phone ? '<p class="dnc-note">Phone from active WA L&amp;I public business registry. Not DNC-scrubbed; manual B2B inquiries only.</p>' : '';
  document.getElementById("dossier-unlocked-actions").innerHTML = '<div class="job-actions" style="border-top:0;padding-top:0;">' + acts.join("") + '</div>' + dnc;

  const contactCard = document.getElementById("dossier-contact-card");
  if (contactCard) {{
    contactCard.innerHTML = '<h2 class="dossier-label">Direct Outreach</h2>'
      + '<p style="margin:0 0 10px;font-size:var(--text-meta);color:var(--on-surface-muted);">Full contact and parcel links are unlocked above.</p>'
      + (priv.gc_phone ? ('<a class="btn call sm" style="width:100%;" href="tel:' + esc(priv.gc_phone) + '">' + PHONE_ICON + ' Call ' + esc(priv.gc_phone) + '</a>') : '<a class="btn secondary sm" style="width:100%;" href="index.html#plans">Order 4&times;6 mailed postcard</a>');
  }}

  const copyBtn = document.getElementById("dossier-copy-script");
  if (copyBtn) {{
    copyBtn.addEventListener("click", () => {{
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(priv.outreach_script || "");
      copyBtn.textContent = "Copied Intro Script";
      announce("Intro script copied to clipboard.");
      setTimeout(() => {{ copyBtn.innerHTML = COPY_ICON + " Copy Intro Script"; }}, 1800);
    }});
  }}
}}

function buildDossierMarkdown() {{
  const priv = DOSSIER.open || (memberEmail ? decodePriv(DOSSIER.priv) : null);
  const heading = priv ? (priv.title || DOSSIER.masked_title) : DOSSIER.masked_title;
  const scope = priv ? (priv.scope || "") : (DOSSIER.locked_scope || "");
  const why = priv ? (priv.why || "") : (DOSSIER.locked_why || "");
  const lines = [
    "# " + heading,
    "",
    "- **City / ZIP:** " + (DOSSIER.city + " " + DOSSIER.zip).trim(),
    "- **BidScore:** " + DOSSIER.score + " / 100" + (DOSSIER.factors && DOSSIER.factors.length ? " (" + DOSSIER.factors.join("; ") + ")" : ""),
    "- **Hiring Window:** " + DOSSIER.action_win + " (" + DOSSIER.status + ")",
    "- **Estimated Budget:** " + DOSSIER.val_str,
    "- **County Parcel Value:** " + DOSSIER.assessed_str,
    "- **Lot Size / Zoning:** " + (DOSSIER.lot_str || "Unlisted") + " / " + (DOSSIER.zoning || "Unlisted"),
    "- **Matched Trades:** " + (DOSSIER.nice_tags || "General Building")
  ];
  if (priv) {{
    lines.push("- **Site Address:** " + (priv.address + ", " + DOSSIER.city + " " + DOSSIER.zip).trim());
    if (priv.id) lines.push("- **Permit #:** " + priv.id);
    if (priv.contractor) lines.push("- **Listed Contractor:** " + priv.contractor + (priv.gc_license ? " (WA L&I #" + priv.gc_license + ")" : ""));
    if (priv.gc_phone) lines.push("- **WA L&I Business Phone:** " + priv.gc_phone + " (not DNC-scrubbed; manual B2B inquiries only)");
    if (priv.owner_name) lines.push("- **Entity / Business Owner:** " + priv.owner_name);
    if (priv.mailing_address) lines.push("- **Tax Mailing Address:** " + priv.mailing_address);
    if (priv.url) lines.push("- **Official City Permit:** " + priv.url);
  }} else {{
    lines.push("- **Street Corridor:** " + DOSSIER.masked_street + " (exact house number and contact unlock free at " + DOSSIER.canonical + ")");
  }}
  lines.push("", "## Project Scope", scope, "", "## Bid Opportunity", why);
  if (priv && priv.outreach_script) {{
    lines.push("", "## Tailored Outreach Draft", priv.outreach_script);
  }}
  lines.push("", "Source: " + DOSSIER.canonical);
  return lines.join("\\n");
}}

document.getElementById("dossier-copy-md").addEventListener("click", e => {{
  const md = buildDossierMarkdown();
  if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(md);
  const btn = e.currentTarget;
  const prev = btn.innerHTML;
  btn.textContent = "Copied brief (.md)";
  announce("Markdown permit brief copied to clipboard.");
  setTimeout(() => {{ btn.innerHTML = prev; }}, 1800);
}});

document.getElementById("dossier-share-btn").addEventListener("click", e => {{
  if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(window.location.href);
  const btn = e.currentTarget;
  const prev = btn.innerHTML;
  btn.textContent = "Link copied";
  announce("Permit dossier link copied.");
  setTimeout(() => {{ btn.innerHTML = prev; }}, 1800);
}});

document.getElementById("dossier-unlock-form").addEventListener("submit", async e => {{
  e.preventDefault();
  const clean = String(document.getElementById("dossier-email").value || "").trim().toLowerCase();
  const trade = document.getElementById("dossier-trade").value || "all";
  const statusEl = document.getElementById("dossier-signup-status");
  const submitBtn = document.getElementById("dossier-submit-btn");
  if (!/^[^\\s@]+@[^\\s@]+\\.[^\\s@]+$/.test(clean)) return;
  if (statusEl) {{ statusEl.hidden = true; statusEl.className = "signup-status"; }}
  if (submitBtn) {{ submitBtn.disabled = true; submitBtn.textContent = "Confirming..."; }}

  const res = await postPermitFollow({{
    email: clean,
    trade,
    followed_permit: DOSSIER.masked_title + " (" + DOSSIER.city + ")",
    permit_url: DOSSIER.canonical,
    source: "BuildFilings Permit Dossier",
    _subject: "BuildFilings permit follow (" + clean + ")",
    _captcha: "false"
  }});

  if (submitBtn) {{ submitBtn.disabled = false; submitBtn.textContent = "Follow & unlock free"; }}
  if (!res.ok) {{
    const fallback = DOSSIER.contact_email
      ? (' Or <a href="mailto:' + esc(DOSSIER.contact_email) + '?subject=' + encodeURIComponent("Follow permit: " + DOSSIER.masked_title) + '">email us directly</a>.')
      : "";
    if (statusEl) {{
      statusEl.className = "signup-status is-error";
      statusEl.innerHTML = esc(res.reason) + fallback;
      statusEl.hidden = false;
    }}
    announce("Could not confirm permit follow. Please try again.");
    return;
  }}

  memberEmail = clean;
  followedPermits.add(DOSSIER.permit_key);
  try {{ localStorage.setItem("bf_member_email", clean); }} catch (_e) {{}}
  saveFollowedSet(followedPermits);
  renderDossierState();
  announce("Permit followed and full record unlocked.");
}});

const followOnlyBtn = document.getElementById("dossier-follow-only-btn");
if (followOnlyBtn) {{
  followOnlyBtn.addEventListener("click", async () => {{
    const statusEl = document.getElementById("dossier-follow-status");
    if (statusEl) {{ statusEl.hidden = true; statusEl.className = "signup-status"; }}
    followOnlyBtn.disabled = true;
    const prevHtml = followOnlyBtn.innerHTML;
    followOnlyBtn.textContent = "Saving follow...";
    const res = await postPermitFollow({{
      email: memberEmail,
      followed_permit: DOSSIER.masked_title + " (" + DOSSIER.city + ")",
      permit_url: DOSSIER.canonical,
      source: "BuildFilings Permit Follow",
      _subject: "BuildFilings permit follow (" + memberEmail + ")",
      _captcha: "false"
    }});
    followOnlyBtn.disabled = false;
    followOnlyBtn.innerHTML = prevHtml;
    if (!res.ok) {{
      if (statusEl) {{
        statusEl.className = "signup-status is-error";
        statusEl.textContent = res.reason;
        statusEl.hidden = false;
      }}
      announce("Could not save permit follow.");
      return;
    }}
    followedPermits.add(DOSSIER.permit_key);
    saveFollowedSet(followedPermits);
    renderDossierState();
    announce("Now following this permit.");
  }});
}}

renderDossierState();
</script>
</body>
</html>
"""


def _render_about_page(
    *,
    permits: list[dict],
    base_url: str,
    contact_email: str,
) -> str:
    """Dedicated How BuildFilings Works, vs. City Portals, BidScore methodology, Data Sources, and FAQ page."""
    title = "How BuildFilings Works: BidScore, Sources & FAQ | BuildFilings"
    description = (
        "How BuildFilings turns 10 official Western Washington permit portals, 5 county assessor feeds, "
        "and active WA State L&I registrations into weekly contractor leads."
    )
    canonical = f"{base_url.rstrip('/')}/about.html"
    ob_permits = [p for p in permits if p.get("owner_builder")]
    ob_count = len(ob_permits)
    gc_phone_count = sum(1 for p in permits if p.get("gc_phone"))
    total_val = sum(float(p.get("valuation") or 0) for p in permits)
    ob_assessed = [float(p.get("assessed_value") or 0) for p in ob_permits if float(p.get("assessed_value") or 0) > 0]
    avg_ob_parcel = (sum(ob_assessed) / len(ob_assessed)) if ob_assessed else 0.0

    source_labels = {
        "seattle": "Seattle SDCI",
        "seattle_landuse": "Seattle Land Use",
        "bellevue": "Bellevue Permits",
        "kirkland": "Kirkland Open Data",
        "kent": "Kent Open Data",
        "tacoma": "Tacoma Accela",
        "pierce_county": "Pierce County PALS",
        "snohomish_county": "Snohomish County PDS",
        "kitsap_county": "Kitsap County DCD",
        "clark_county": "Clark County Permits",
    }
    source_counts = Counter(str(p.get("source") or "").strip().lower() for p in permits if p.get("source"))
    prov_items_html = "".join(
        f'<div class="prov-item"><strong>{source_counts[k]}</strong>{html.escape(lbl)}</div>'
        for k, lbl in source_labels.items()
        if source_counts.get(k, 0) > 0
    ) or f'<div class="prov-item"><strong>{len(permits)}</strong>Washington Feeds</div>'

    ob_stat_phrase = (
        f"Right now {ob_count} active residential {'filing is an' if ob_count == 1 else 'filings are'} owner-builder "
        f"{'permit' if ob_count == 1 else 'permits'} with no general contractor listed"
        + (f" (average assessed parcel value ${avg_ob_parcel:,.0f})." if avg_ob_parcel > 0 else ".")
    )
    faqs = [
        (
            "Where can contractors find Western Washington building permits across county lines?",
            f"BuildFilings combines 10 official city and county portals across five Washington counties (King, Snohomish, Pierce, Kitsap, and Clark) into one workspace, indexing {len(permits)} active filings totaling ${total_val:,.0f} alongside official county tax assessments.",
        ),
        (
            "How does BidScore (0-100) rank contractor permit opportunities?",
            "BidScore strips government agency work and non-biddable noise (peer reviews, tree removals, utility extensions), then scores private projects up to 100 across actionable builder/WA L&I phone access (up to 28 pts), multi-trade build scope (up to 22 pts), published project budget (up to 22 pts), construction stage timing (up to 14 pts), filing freshness (up to 8 pts), and county assessed parcel value (up to 6 pts).",
        ),
        (
            "Why do roofing, electrical, HVAC, and plumbing filters show new home builds?",
            "A standalone reroof or furnace permit often means the homeowner already hired a competing specialty contractor. BuildFilings surfaces general-contractor new builds, ADUs, additions, and commercial build-outs that hire downstream subs while excluding rival specialty companies in your exact trade.",
        ),
        (
            "How do subcontractors get active WA L&I business phone numbers?",
            f"Every business builder on the board is matched against the public Washington State L&I active contractor registry ({gc_phone_count} active business phones matched right now). Join BuildFilings Weekly free to unlock exact numbers; confirm TCPA and DNC compliance before outreach.",
        ),
        (
            "Can local contractors mail residential owner-builders without a monthly fee?",
            f"{ob_stat_phrase} You can print DIY 4x6 postcards free from unlocked cards, or order a $3/card pay-per-batch mailing with no subscription.",
        ),
    ]
    faq_details_html = "".join(
        f'<details class="faq-details"{" open" if i == 0 else ""}>'
        f'<summary>{html.escape(q)}</summary>'
        f'<p class="faq-answer">{html.escape(a)}</p>'
        f'</details>'
        for i, (q, a) in enumerate(faqs)
    )
    json_ld = json.dumps({
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "AboutPage", "name": title, "description": description, "url": canonical},
            {
                "@type": "FAQPage",
                "mainEntity": [
                    {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
                    for q, a in faqs
                ],
            },
        ],
    })
    sample_for_vs = permits[0] if permits else None

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(description)}">
<link rel="canonical" href="{html.escape(canonical)}">
{_og_meta(title, description, canonical)}
{FONT_HEAD}
<script type="application/ld+json">{json_ld}</script>
<style>{SHARED_CSS}</style>
</head>
<body>
{_header_html(is_index=False, active="about")}
<main id="main-content" tabindex="-1">
  <div class="wrap narrow">
    <nav class="breadcrumb" aria-label="Breadcrumb">
      <a href="index.html">All permits</a>
      <span aria-hidden="true">/</span>
      <span>How BuildFilings works</span>
    </nav>

    <div class="masthead">
      <h1>How BuildFilings turns public filings into biddable leads</h1>
      <p class="masthead-sub">We pull official filings from 10 Western Washington portals, remove government work and minor noise, join county tax assessments and active WA L&amp;I builder phones, and match projects to the trades that actually get hired.</p>
      <div class="masthead-actions">
        <a class="btn sm" href="index.html#jobs">Browse live permits</a>
        <a class="btn secondary sm" href="builders.html">See active WA builders</a>
      </div>
    </div>

    {_render_vs_city_portal_html(sample_for_vs)}

    <section class="bidscore-band" id="bidscore">
      <h2 class="section-title">How BidScore (0–100) ranks jobs</h2>
      <p class="section-sub" style="margin-bottom:0;">City portals mix minor outlet swaps, public agency projects, and multi-trade builds in one feed. BidScore filters out government projects and ranks private builds across practical bidding signals.</p>
      <div class="bidscore-grid">
        <div class="bs-pillar">
          <div class="bs-pts">Up to 28 pts</div>
          <h3>Reachable builder</h3>
          <p>Active general contractors matched to a WA L&amp;I business phone and verified residential owner-builders rank ahead of blind filings.</p>
        </div>
        <div class="bs-pillar">
          <div class="bs-pts">Up to 22 pts</div>
          <h3>Multi-trade build scope</h3>
          <p>New homes, ADUs, commercial build-outs, and major remodels that hire multiple subs outrank narrow single-item permits.</p>
        </div>
        <div class="bs-pillar">
          <div class="bs-pts">Up to 22 pts</div>
          <h3>Published budget</h3>
          <p>Real construction budgets ($75k to $1.8M) carry major weight so blank consultations cannot crowd out funded builds.</p>
        </div>
        <div class="bs-pillar">
          <div class="bs-pts">Up to 28 pts</div>
          <h3>Timing, freshness &amp; parcel</h3>
          <p>Pre-issue review stage, recent filing dates, and county assessed parcel values break ties cleanly across all five counties.</p>
        </div>
      </div>
    </section>

    <section class="provenance-band" aria-labelledby="provenance-heading">
      <h2 class="section-title" id="provenance-heading">Official public-record sources indexed right now</h2>
      <p class="section-sub" style="margin-bottom:0;">Every record comes directly from public municipal portals, five Washington county tax parcel layers (King, Snohomish, Pierce, Kitsap, and Clark), and active WA State L&amp;I business registrations.</p>
      <div class="provenance-grid">
        {prov_items_html}
        <div class="prov-item"><strong>{gc_phone_count}</strong>WA L&amp;I Active Phones</div>
      </div>
    </section>

    <section class="faq-band" aria-labelledby="about-faq-heading">
      <h2 class="section-title" id="about-faq-heading">Common questions from Washington contractors</h2>
      <div class="faq-accordion">{faq_details_html}</div>
    </section>
  </div>
</main>
{_footer_html(contact_email)}
</body>
</html>
"""


def _render_interactive_index(
    *,
    permits: list[dict],
    dossier_map: dict[str, str],
    base_url: str,
    county_links: list[tuple[str, str]],
    city_links: list[tuple[str, str]],
    trade_links: list[tuple[str, str]],
    zip_links: list[tuple[str, str]],
    builders: list[dict] | None = None,
    cta_url: str = "",
    contact_email: str = "",
) -> str:
    builders_list = list(builders or [])
    builder_count = len(builders_list)
    title = "BuildFilings | Western WA Building Permits & Active Builders"
    description = (
        "Find which local builders are starting new homes, remodels, ADUs, and commercial build-outs across "
        "King, Snohomish, Pierce, Kitsap, and Clark Counties with WA L&I business phones and free weekly alerts."
    )
    canonical = f"{base_url.rstrip('/')}/index.html"
    ob_permits = [p for p in permits if p.get("owner_builder")]
    ob_count = len(ob_permits)
    gc_phone_count = sum(1 for p in permits if p.get("gc_phone"))
    greenlit_count = sum(1 for p in permits if _is_greenlit_status(p))
    total_val = sum(float(p.get("valuation") or 0) for p in permits)
    vals_for_med = sorted(float(p.get("valuation") or 0) for p in permits if float(p.get("valuation") or 0) > 0)
    med_val = median(vals_for_med) if vals_for_med else 0.0
    ob_assessed = [float(p.get("assessed_value") or 0) for p in ob_permits if float(p.get("assessed_value") or 0) > 0]
    avg_ob_parcel = (sum(ob_assessed) / len(ob_assessed)) if ob_assessed else 0.0

    county_counts = Counter(
        str(p.get("county") or infer_county(str(p.get("source") or ""), str(p.get("city") or ""))).strip()
        for p in permits
    )
    county_counts.pop("", None)
    present_counties = sorted(
        county_counts.keys(),
        key=lambda c: (COUNTY_ORDER.index(c) if c in COUNTY_ORDER else 99, c),
    )
    county_names_str = ", ".join(present_counties) if present_counties else "King, Snohomish, Pierce, Kitsap, and Clark"

    index_faqs = [
        (
            "Where can contractors find Western Washington building permits across county lines?",
            f"BuildFilings combines 10 official city and county portals across five Washington counties (King, Snohomish, Pierce, Kitsap, and Clark) into one view, indexing {len(permits)} active filings totaling ${total_val:,.0f}.",
        ),
        (
            "How does subcontractor trade matching work on BuildFilings?",
            "When you pick a trade such as Roofing, Electrical, HVAC, Plumbing, or Foundation, BuildFilings surfaces general-contractor new builds, ADUs, additions, and commercial build-outs that hire your trade while excluding rival specialty companies.",
        ),
        (
            "What is included in Free vs. Pro ($49/month)?",
            f"Free includes the live 5-county map, BuildFilings Weekly email brief, unlocked street addresses, {gc_phone_count} active WA L&I business phones, and individual permit follows. Pro ($49/month) adds automated monitoring for your target builders across all 5 counties, status-flip alerts, and bulk CSV exports.",
        ),
    ]

    root_url = base_url.rstrip("/")
    json_ld = json.dumps({
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "Organization",
                "name": "BuildFilings",
                "url": f"{root_url}/index.html",
                "description": "Western Washington building permit map and active builder directory combining 10 official municipal and county portals across King, Snohomish, Pierce, Kitsap, and Clark Counties with county assessor records and active WA L&I business registrations.",
                "areaServed": "Western Washington (King, Snohomish, Pierce, Kitsap, and Clark Counties)",
            },
            {
                "@type": "WebApplication",
                "name": "BuildFilings",
                "description": description,
                "url": canonical,
                "applicationCategory": "BusinessApplication",
                "areaServed": "Western Washington (King, Snohomish, Pierce, Kitsap, and Clark Counties)",
                "offers": [
                    {"@type": "Offer", "name": "BuildFilings Weekly & Live Radar", "price": "0", "priceCurrency": "USD"},
                    {"@type": "Offer", "name": "Pro Builder Monitoring & Alerts", "price": "49", "priceCurrency": "USD"},
                    {"@type": "Offer", "name": "Pay-Per-Postcard Direct Mail", "price": "3", "priceCurrency": "USD"},
                ],
            },
            {
                "@type": "Dataset",
                "name": "Western Washington Active Building Permits & BidScore Index",
                "description": (
                    f"{len(permits)} active building and land-use permits across {county_names_str} Counties totaling ${total_val:,.0f} "
                    f"(median listed budget ${med_val:,.0f}, {ob_count} residential owner-builder filings, {gc_phone_count} active WA L&I business phones)."
                ),
                "url": canonical,
                "spatialCoverage": "Western Washington (King, Snohomish, Pierce, Kitsap, and Clark Counties)",
                "creator": {"@type": "Organization", "name": "BuildFilings", "url": f"{root_url}/index.html"},
                "variableMeasured": [
                    "BidScore (0-100)",
                    "Estimated Construction Valuation",
                    "County Assessed Parcel Value",
                    "Filing Date",
                    "County & City Jurisdiction",
                    "Permit Stage",
                    "Owner-Builder Indicator",
                ],
                "distribution": [
                    {"@type": "DataDownload", "encodingFormat": "application/json", "contentUrl": f"{root_url}/permits-index.json"},
                    {"@type": "DataDownload", "encodingFormat": "text/markdown", "contentUrl": f"{root_url}/llms-full.txt"},
                ],
            },
            {
                "@type": "FAQPage",
                "mainEntity": [
                    {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
                    for q, a in index_faqs
                ],
            },
        ],
    })

    priority_cities = [
        "Seattle", "Bellevue", "Kirkland", "Everett", "Lynnwood", "Bothell",
        "Tacoma", "Gig Harbor", "Silverdale", "Port Orchard", "Poulsbo", "Bremerton",
        "Vancouver", "Camas", "Kent", "Puyallup",
    ]
    present_cities = sorted(
        {str(p.get("city") or "").strip() for p in permits if str(p.get("city") or "").strip()},
        key=lambda c: (priority_cities.index(c) if c in priority_cities else 99, c),
    )
    county_checks_html = "".join(
        f'<label class="seg-option" for="county-chk-{_slug(cty)}">'
        f'<input class="sr-input" id="county-chk-{_slug(cty)}" type="checkbox" name="county-filter" value="{html.escape(cty)}">'
        f'{html.escape(cty)} ({county_counts[cty]})</label>'
        for cty in present_counties
    )
    city_radios_html = "".join(
        f'<label class="seg-option" for="city-rad-{_slug(c)}">'
        f'<input class="sr-input" id="city-rad-{_slug(c)}" type="radio" name="area-filter" value="{html.escape(c)}">'
        f'{html.escape(c)}</label>'
        for c in present_cities[:12]
    )

    sample_ids = _pick_sample_ids(permits, count=2)
    ordered_permits = sorted(
        permits,
        key=lambda p: (
            0 if str(p.get("id") or "") in sample_ids else 1,
            -int(p.get("lead_score") or 0),
            -float(p.get("valuation") or 0),
            -float(p.get("assessed_value") or 0),
        ),
    )
    sample_for_vs = ordered_permits[0] if ordered_permits else None

    resolved_pro_cta = (cta_url or get_settings().cta_url or "").strip()
    if not resolved_pro_cta:
        if contact_email:
            subj = urllib.parse.quote("BuildFilings Pro Alerts Waitlist")
            body = urllib.parse.quote(
                "Hi,\n\nAdd me to the Pro Builder & Status-Flip Alerts list ($49/mo).\n\nMy trade:\nTarget cities or ZIP codes:\nBuilders I want to watch:\n"
            )
            resolved_pro_cta = f"mailto:{contact_email}?subject={subj}&body={body}"
        else:
            resolved_pro_cta = "#unlock"

    if contact_email:
        pc_subj = urllib.parse.quote("BuildFilings 4x6 Postcard Batch Request")
        pc_body = urllib.parse.quote(
            "Hi,\n\nI want to mail a pay-per-card batch of 4x6 postcards ($3/card, no subscription).\n\nMy trade:\nTarget city or ZIP:\nNumber of jobs (e.g. 10 or 25):\n"
        )
        postcard_cta = f"mailto:{contact_email}?subject={pc_subj}&body={pc_body}"
    else:
        postcard_cta = "#unlock"

    js_records = []
    for idx, p in enumerate(ordered_permits):
        pid = str(p.get("id") or f"P-{idx}")
        is_sample = pid in sample_ids
        script_txt = str(p.get("outreach_script") or synthesize_outreach_script(p))
        sms_txt = str(p.get("sms_url") or format_sms_href(str(p.get("gc_phone") or ""), script_txt))
        entity_owner = filter_business_entity_name(str(p.get("owner_name") or ""))
        elat, elon, alat, alon = _resolve_coords(p)
        priv_payload = {
            "id": pid,
            "filed": str(p.get("filed") or ""),
            "title": _plain_title(p),
            "why": _plain_why_unlocked(p),
            "owner_name": entity_owner,
            "contractor": str(p.get("contractor") or ""),
            "gc_phone": str(p.get("gc_phone") or ""),
            "gc_license": str(p.get("gc_license") or ""),
            "address": str(p.get("address") or ""),
            "mailing_address": str(p.get("mailing_address") or ""),
            "outreach_script": script_txt,
            "sms_url": sms_txt,
            "summary": _extract_scope_only(str(p.get("summary") or "")),
            "url": str(p.get("url") or ""),
            "assessor_url": str(p.get("assessor_url") or ""),
            "maps_url": str(p.get("maps_url") or ""),
            "lat": elat,
            "lon": elon,
        }
        rec = {
            "key": f"r{idx}",
            "sample": is_sample,
            "dossier": dossier_map.get(pid, ""),
            "lead_score": int(p.get("lead_score") or 0),
            "score_factors": list(p.get("score_factors") or bidscore_factors(p)),
            "action_window": _action_window(p),
            "filed": str(p.get("filed") or ""),
            "filed_lbl": _fmt_filed_date(str(p.get("filed") or "")),
            "county": str(p.get("county") or infer_county(str(p.get("source") or ""), str(p.get("city") or ""))),
            "city": str(p.get("city") or ""),
            "zip": str(p.get("zip") or ""),
            "status": str(p.get("status") or "Active"),
            "greenlit": _is_greenlit_status(p),
            "owner_builder": bool(p.get("owner_builder")),
            "absentee_owner": bool(p.get("absentee_owner")),
            "has_gc_phone": bool(p.get("gc_phone")),
            "has_contractor": bool(p.get("contractor") and not p.get("owner_builder")),
            "valuation": int(float(p.get("valuation") or 0)),
            "assessed_value": int(float(p.get("assessed_value") or 0)),
            "lot_sqft": int(float(p.get("lot_sqft") or 0)),
            "zoning": str(p.get("zoning") or ""),
            "present_use": str(p.get("present_use") or ""),
            "tags": list(p.get("tags") or []),
            "sub_trades": list(p.get("sub_trades") or compute_sub_trades(p)),
            "contractor_specialty": str(p.get("contractor_specialty") or ""),
            "nice_tags": ", ".join(TRADE_PLAIN_LABELS.get(t, t) for t in (p.get("tags") or [])),
            "approx_lat": alat,
            "approx_lon": alon,
            "masked_id": _mask_permit_id(pid),
            "masked_title": _mask_title(p),
            "masked_street": _street_name_only(str(p.get("address") or "")),
            "masked_phone": _mask_phone(str(p.get("gc_phone") or "")) if p.get("gc_phone") else "",
            "phone_area": _phone_area_code(str(p.get("gc_phone") or "")) if p.get("gc_phone") else "",
            "masked_why": _plain_why_locked(p),
            "masked_summary": _clean_summary_for_locked(p),
            "priv": _encode_priv(priv_payload),
        }
        if is_sample:
            rec["open"] = priv_payload
        js_records.append(rec)

    data_json = json.dumps(js_records).replace("</", "<\\/")
    fallback_cards = "".join(
        _job_card_html(
            p,
            locked=(str(p.get("id") or "") not in sample_ids),
            is_sample=(str(p.get("id") or "") in sample_ids),
            unlock_href="#unlock",
            card_id=f"card-r{i}",
            dossier_href=dossier_map.get(str(p.get("id") or ""), ""),
        )
        for i, p in enumerate(ordered_permits[:8])
    )

    county_chips = "".join(f'<a class="browse-chip" href="{html.escape(h)}">{html.escape(l)}</a>' for h, l in county_links)
    city_chips = "".join(f'<a class="browse-chip" href="{html.escape(h)}">{html.escape(l)}</a>' for h, l in city_links)
    trade_chips = "".join(f'<a class="browse-chip" href="{html.escape(h)}">{html.escape(l)}</a>' for h, l in trade_links[:16])
    zip_chips = "".join(f'<a class="browse-chip" href="{html.escape(h)}">{html.escape(l)}</a>' for h, l in zip_links[:14])
    signup_endpoint = f"https://formsubmit.co/ajax/{urllib.parse.quote(contact_email)}" if contact_email else ""
    n_counties = len(present_counties) or 1
    summary_init = (
        f"{len(permits)} active filings totaling ${total_val:,.0f} across {n_counties} WA "
        f"{'county' if n_counties == 1 else 'counties'} and {len(present_cities) or 1} cities "
        f"({ob_count} owner-builder, {gc_phone_count} with WA L&I business phones)."
    )

    builders_mini_html = "".join(
        f'<article class="builder-mini">'
        f'<a href="{html.escape(b["file"])}">{html.escape(b["name"])}</a>'
        f'<div class="builder-mini-meta tabular">{len(b["permits"])} active {"permit" if len(b["permits"]) == 1 else "permits"} &middot; {html.escape(", ".join(b["cities"][:2]))}</div>'
        f'<div class="builder-mini-meta">{"WA L&amp;I phone matched" if b["has_phone"] else "Public permit record"}</div>'
        f'</article>'
        for b in builders_list[:6]
    )
    builders_strip_html = (
        f'<section class="builders-strip" aria-labelledby="active-builders-heading">'
        f'<div class="builders-strip-head">'
        f'<div><h2 class="section-title" id="active-builders-heading" style="margin-bottom:2px;">Active builders pulling permits now</h2>'
        f'<p class="section-sub" style="margin:0;font-size:var(--text-meta);">Subcontractors use Pro builder monitoring to get alerted whenever these companies start new projects across county lines.</p></div>'
        f'<a class="btn secondary sm" href="builders.html">All {builder_count} builders</a>'
        f'</div>'
        f'<div class="builders-mini-grid">{builders_mini_html}</div>'
        f'</section>'
        if builders_mini_html
        else ""
    )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(description)}">
<link rel="canonical" href="{html.escape(canonical)}">
{_og_meta(title, description, canonical)}
{FONT_HEAD}
{LEAFLET_HEAD}
<script type="application/ld+json">{json_ld}</script>
<style>{SHARED_CSS}</style>
</head>
<body>
{_header_html(is_index=True, active="index")}

<main id="main-content" tabindex="-1">
  <div class="wrap">
    <div class="masthead">
      <h1>Find out which local builders are starting new projects</h1>
      <p class="masthead-sub">
        Track new homes, remodels, ADUs, and commercial build-outs across King, Snohomish, Pierce, Kitsap, and Clark Counties. See who is building, where they filed, and how to reach them.
      </p>
      <div class="masthead-actions">
        <a class="btn sm" href="#unlock">Get weekly leads</a>
        <a class="btn secondary sm" href="builders.html">Builders ({builder_count})</a>
      </div>
      <p class="trade-summary tabular" id="trade-summary">{html.escape(summary_init)}</p>
    </div>

    <section id="jobs" aria-label="Permit directory">
      <div class="mobile-bar">
        <button class="btn secondary sm" id="mobile-filter-toggle" type="button" aria-expanded="false" aria-controls="filter-dock">{FILTER_SVG} Filters</button>
        <button class="btn secondary sm" id="mobile-map-toggle" type="button" aria-expanded="false" aria-controls="map-column">{MAP_SVG} Show map</button>
      </div>

      <div class="filter-dock" id="filter-dock" data-mobile-collapsed="true" role="search" aria-label="Filter building permits">
        <fieldset class="seg-fieldset">
          <legend class="seg-legend">Your trade</legend>
          <div class="seg-track">
            <label class="seg-option" for="trade-rad-all"><input class="sr-input" id="trade-rad-all" type="radio" name="trade-start" value="" checked>All trades</label>
            <label class="seg-option" for="trade-rad-new"><input class="sr-input" id="trade-rad-new" type="radio" name="trade-start" value="new_build">New Homes</label>
            <label class="seg-option" for="trade-rad-rem"><input class="sr-input" id="trade-rad-rem" type="radio" name="trade-start" value="remodel">Remodels</label>
            <label class="seg-option" for="trade-rad-adu"><input class="sr-input" id="trade-rad-adu" type="radio" name="trade-start" value="adu">ADUs</label>
            <label class="seg-option" for="trade-rad-com"><input class="sr-input" id="trade-rad-com" type="radio" name="trade-start" value="commercial_ti">Commercial TI</label>
            <label class="seg-option" for="trade-rad-roof"><input class="sr-input" id="trade-rad-roof" type="radio" name="trade-start" value="roof">Roofing</label>
            <label class="seg-option" for="trade-rad-elec"><input class="sr-input" id="trade-rad-elec" type="radio" name="trade-start" value="electrical">Electrical</label>
            <label class="seg-option" for="trade-rad-hvac"><input class="sr-input" id="trade-rad-hvac" type="radio" name="trade-start" value="hvac">HVAC</label>
            <label class="seg-option" for="trade-rad-plumb"><input class="sr-input" id="trade-rad-plumb" type="radio" name="trade-start" value="plumbing">Plumbing</label>
            <label class="seg-option" for="trade-rad-fnd"><input class="sr-input" id="trade-rad-fnd" type="radio" name="trade-start" value="foundation">Foundation</label>
            <label class="seg-option" for="trade-rad-lu"><input class="sr-input" id="trade-rad-lu" type="radio" name="trade-start" value="pre_construction">Early Land Use</label>
          </div>
          <p class="trade-hint" id="trade-match-hint" hidden></p>
        </fieldset>

        <fieldset class="seg-fieldset">
          <legend class="seg-legend">Counties</legend>
          <div class="seg-track" id="county-track">
            <button class="seg-option" id="county-all-btn" type="button" aria-pressed="true">All counties</button>
            {county_checks_html}
          </div>
        </fieldset>

        <fieldset class="seg-fieldset">
          <legend class="seg-legend">City</legend>
          <div class="seg-track" id="city-track">
            <label class="seg-option" for="city-rad-all"><input class="sr-input" id="city-rad-all" type="radio" name="area-filter" value="" checked>All cities</label>
            {city_radios_html}
          </div>
        </fieldset>

        <fieldset class="seg-fieldset">
          <legend class="seg-legend">Signal</legend>
          <div class="seg-track">
            <label class="seg-option seg-gc" for="chk-gc"><input class="sr-input" type="checkbox" id="chk-gc">WA L&amp;I builder phone ({gc_phone_count})</label>
            <label class="seg-option seg-ob" for="chk-ob"><input class="sr-input" type="checkbox" id="chk-ob">Residential owner-builder ({ob_count})</label>
            <label class="seg-option" for="chk-greenlit"><input class="sr-input" type="checkbox" id="chk-greenlit">Subs booking now ({greenlit_count})</label>
            <label class="seg-option seg-watch" for="chk-saved"><input class="sr-input" type="checkbox" id="chk-saved"><span id="saved-count-label">Saved &amp; Watched (0)</span></label>
          </div>
        </fieldset>

        <div class="utility-row">
          <label class="visually-hidden" for="f-search">Search permits by county, city, ZIP, budget, or keyword</label>
          <input class="search-input" id="f-search" type="search" enterkeyhint="search" placeholder="Try &quot;kitsap over 200k&quot; or &quot;vancouver new home&quot;...">

          <button class="btn secondary sm" id="btn-near-me" type="button" aria-pressed="false">{LOC_SVG} Near me</button>

          <label class="visually-hidden" for="f-sort">Sort permits</label>
          <select class="sort-select" id="f-sort">
            <option value="bidscore">Sort: BidScore (BuildFilings rank)</option>
            <option value="call_first">Sort: Fastest to call (WA L&amp;I phone first)</option>
            <option value="newest">Sort: Newest filing date</option>
            <option value="budget">Sort: Highest listed budget</option>
            <option value="property">Sort: Highest assessed parcel</option>
            <option value="nearest">Sort: Nearest to me</option>
          </select>

          <button class="btn secondary sm" id="f-reset" type="button">Reset</button>
          <a class="btn secondary sm" id="dl-filtered" href="#plans" style="margin-left:auto;">{LOCK_SVG} Bulk CSV (Pro)</a>
        </div>

        <div class="quick-queries" aria-label="One-tap smart queries">
          <span>Quick views:</span>
          <button class="quick-query-btn" type="button" aria-pressed="false" data-query="gc phone">Builders with WA L&amp;I phones</button>
          <button class="quick-query-btn" type="button" aria-pressed="false" data-query="commercial over 250k">Commercial build-outs $250k+</button>
          <button class="quick-query-btn" type="button" aria-pressed="false" data-query="clark">Clark County new builds</button>
        </div>

        <div class="nl-intent-bar" id="nl-intent-bar" hidden>
          <span id="nl-intent-text"></span>
          <button class="btn secondary sm" id="nl-intent-clear" type="button" style="margin-left:auto;">Clear search</button>
        </div>
      </div>

      <div class="workspace-split">
        <div class="map-column" id="map-column" data-mobile-collapsed="true">
          <div class="map-panel" id="permit-map-wrap">
            <div class="map-bar">
              <div class="map-legend">
                <span class="legend-item"><span class="legend-swatch" style="background:#047857;"></span>WA L&amp;I phone</span>
                <span class="legend-item"><span class="legend-swatch" style="background:#C2410C;"></span>Owner-builder</span>
                <span class="legend-item"><span class="legend-swatch" style="background:#1D4ED8;"></span>Early land use</span>
                <span class="legend-item"><span class="legend-swatch" style="background:#334155;"></span>Active</span>
              </div>
              <button class="btn secondary sm" id="toggle-map-btn" type="button" aria-expanded="true" aria-controls="permit-map">Hide map</button>
            </div>
            <div id="permit-map" role="region" aria-label="Interactive Western Washington permit map">
              <div class="map-fallback">Loading Western Washington permit map...</div>
            </div>
          </div>
        </div>

        <div class="feed-column">
          <div class="results-bar">
            <div class="results-count tabular" id="match-count" role="status">Showing {min(8, len(permits))} of {len(permits)} active permits</div>
            <div id="access-hint">2 open samples; click any title for its full dossier.</div>
          </div>

          <h2 class="visually-hidden">Active permits</h2>
          <div class="jobs-grid" id="permit-ledger">
            {fallback_cards if fallback_cards else '<div class="job-card">No active permits loaded.</div>'}
          </div>

          <div class="pager-bar" id="pager-bar"{' hidden' if len(permits) <= 8 else ''}>
            <span class="tabular" id="pager-status">Showing {min(8, len(permits))} of {len(permits)} matched permits</span>
            <div style="display:flex;gap:8px;flex-wrap:wrap;">
              <button class="btn secondary sm" id="btn-load-more" type="button">Show 10 more permits</button>
              <button class="btn text-action sm" id="btn-show-all" type="button">Show all ({len(permits)})</button>
            </div>
          </div>
        </div>
      </div>
    </section>

    {builders_strip_html}

    <section class="unlock-strip" id="unlock" aria-labelledby="unlock-strip-heading">
      <div id="hero-unlock-box">
        <div id="hero-locked-view">
          <div class="unlock-strip-head">
            <h2 id="unlock-strip-heading">BuildFilings Weekly: free local construction opportunities</h2>
            <p class="unlock-strip-copy">One free email each week with newly filed builds, active builders, and permit changes in your service area. Confirming your signup also unlocks exact street numbers and active WA L&amp;I business phones across all {len(permits)} filings.</p>
          </div>
          <form class="unlock-inline-form" id="hero-unlock-form">
            <div class="field-group">
              <label for="hero-email">Work email</label>
              <input class="text-input" id="hero-email" name="email" type="email" required autocomplete="email" spellcheck="false" enterkeyhint="done" placeholder="you@company.com" data-error="hero-email-error">
              <div id="hero-email-error" class="field-error">Enter a valid work email like name@company.com.</div>
            </div>
            <div class="field-group">
              <label for="hero-trade">Primary trade</label>
              <select class="select-input" id="hero-trade" name="trade">
                <option value="all">All building trades</option>
                <option value="new_build">New home construction</option>
                <option value="remodel">Remodels &amp; additions</option>
                <option value="adu">ADUs &amp; cottages</option>
                <option value="commercial_ti">Commercial build-outs</option>
                <option value="roof">Roofing</option>
                <option value="electrical">Electrical</option>
                <option value="hvac">HVAC &amp; mechanical</option>
                <option value="plumbing">Plumbing</option>
                <option value="foundation">Foundation &amp; concrete</option>
              </select>
            </div>
            <div class="field-group">
              <label for="hero-areas">Counties or ZIPs</label>
              <input class="text-input" id="hero-areas" name="service_area" type="text" placeholder="e.g. King, Snohomish or 98684">
            </div>
            <div class="unlock-submit-col">
              <button class="btn" id="hero-submit-btn" type="submit">Get free weekly leads</button>
            </div>
          </form>
          <div id="hero-signup-status" class="signup-status" role="alert" hidden></div>
        </div>

        <div id="hero-unlocked-view" hidden>
          <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;">
            <div>
              <strong style="color:var(--on-call-container);">Subscribed &amp; unlocked for <span id="hero-member-email"></span></strong>
              <p class="unlock-strip-copy" style="margin:4px 0 0;">Exact addresses, parcel map locations, active WA L&amp;I builder phones, and intro scripts are unlocked. Need automated builder alerts and bulk CSV exports? See Pro below.</p>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;">
              <a class="btn sm" href="#plans">Upgrade to Pro ($49/mo)</a>
              <button class="btn secondary sm" id="hero-switch-btn" type="button">Lock / switch email</button>
            </div>
          </div>
        </div>
      </div>
    </section>

    <section class="compare-section" id="plans">
      <h2 class="section-title">Free weekly brief vs. Pro builder monitoring</h2>
      <p class="section-sub">Start with the free live map and weekly email brief. Upgrade to Pro when you want automatic alerts the moment your target builders start new projects across county lines. <a href="about.html">See how BidScore &amp; data matching work.</a></p>
      <div class="compare-grid two-col">
        <div class="plan-card">
          <div>
            <p class="bs-pts" style="color:var(--on-surface-muted);margin-bottom:4px;">Free live radar + newsletter</p>
            <h3>BuildFilings Weekly</h3>
            <div class="plan-price">$0 <span>one email per week</span></div>
            <ul class="plan-list">
              <li>Interactive map &amp; cross-county filter across all {n_counties} WA counties</li>
              <li>Weekly email brief matched to your trade and preferred counties or ZIPs</li>
              <li>Unlocked street addresses, active WA L&amp;I business phones, and individual permit follows</li>
              <li>Printable 4&times;6 DIY postcard template on unlocked residential filings</li>
            </ul>
          </div>
          <button class="btn secondary js-open-unlock" type="button">Join free weekly brief</button>
        </div>

        <div class="plan-card featured">
          <div>
            <p class="bs-pts" style="margin-bottom:4px;">For subcontractors &amp; suppliers</p>
            <h3>Pro Builder Monitoring</h3>
            <div class="plan-price">$49 <span>/ month, cancel anytime</span></div>
            <ul class="plan-list">
              <li><strong>Personalized builder monitoring:</strong> pick the GCs and homebuilders you want to work for and get alerted whenever they pull a permit in any of the 5 counties</li>
              <li><strong>New-match &amp; status-flip alerts:</strong> immediate notices when matching jobs file or hit Fees Due / Approved</li>
              <li><strong>Historical builder activity &amp; bulk CSV exports:</strong> download filtered lists for your CRM or estimator sheet</li>
            </ul>
          </div>
          <a class="btn" href="{html.escape(resolved_pro_cta)}">Request Pro builder monitoring</a>
        </div>
      </div>

      <div class="postcard-addon">
        <div><strong>Optional add-on: Done-for-you 4&times;6 postcards ($3/card, no subscription).</strong> Send a one-off batch to verified residential owner-builders or off-site property owners in your ZIPs.</div>
        <a class="btn secondary sm" href="{html.escape(postcard_cta)}">Ask about a postcard batch</a>
      </div>
    </section>

    <section aria-labelledby="browse-areas-heading" style="margin-top:36px;">
      <h2 class="section-title" id="browse-areas-heading">Browse local permit pages &amp; active builders</h2>
      <div class="hub-groups">
        <div class="hub-group">
          <h3>Counties</h3>
          <div class="browse-links">{county_chips}<a class="browse-chip" href="builders.html">Active WA Builders ({builder_count})</a><a class="browse-chip" href="about.html">How BidScore works</a></div>
        </div>
        <div class="hub-group">
          <h3>Cities</h3>
          <div class="browse-links">{city_chips}</div>
        </div>
        {f'<div class="hub-group"><h3>Popular Trade Feeds</h3><div class="browse-links">{trade_chips}</div></div>' if trade_chips else ''}
        {f'<div class="hub-group"><h3>Active ZIP Codes</h3><div class="browse-links">{zip_chips}</div></div>' if zip_chips else ''}
      </div>
    </section>
  </div>
</main>

{_footer_html(contact_email)}

<dialog class="pc-dialog narrow" id="unlock-modal" closedby="any" aria-labelledby="unlock-modal-title">
  <div class="pc-head">
    <h2 id="unlock-modal-title">Join BuildFilings Weekly free</h2>
    <button class="btn ghost-light sm" id="unlock-close" type="button">Close</button>
  </div>
  <div class="pc-body">
    <p id="unlock-modal-sub" style="margin:0 0 14px;font-size:var(--text-meta);color:var(--on-surface-muted);">Get one free email per week for your trade and unlock exact street numbers and active WA L&amp;I business phones across all {len(permits)} active filings.</p>
    <form id="modal-unlock-form">
      <div class="field-group" style="margin-bottom:12px;">
        <label for="modal-email">Work email</label>
        <input class="text-input" id="modal-email" name="email" type="email" required autocomplete="email" spellcheck="false" enterkeyhint="done" placeholder="you@company.com" data-error="modal-email-error">
        <div id="modal-email-error" class="field-error">Enter a valid work email like name@company.com.</div>
      </div>
      <div class="field-group" style="margin-bottom:12px;">
        <label for="modal-trade">Primary trade</label>
        <select class="select-input" id="modal-trade" name="trade">
          <option value="all">All building trades</option>
          <option value="new_build">New home construction</option>
          <option value="remodel">Remodels &amp; additions</option>
          <option value="adu">ADUs &amp; cottages</option>
          <option value="commercial_ti">Commercial build-outs</option>
          <option value="roof">Roofing</option>
          <option value="electrical">Electrical</option>
          <option value="hvac">HVAC &amp; mechanical</option>
          <option value="plumbing">Plumbing</option>
          <option value="foundation">Foundation &amp; concrete</option>
        </select>
      </div>
      <div class="field-group" style="margin-bottom:14px;">
        <label for="modal-areas">Counties or ZIPs</label>
        <input class="text-input" id="modal-areas" name="service_area" type="text" placeholder="e.g. King, Snohomish or 98684">
      </div>
      <button class="btn" id="modal-unlock-submit" type="submit" style="width:100%;">Get free weekly leads</button>
      <div id="modal-signup-status" class="signup-status" role="alert" hidden></div>
      <p class="unlock-fine">Free weekly brief. Opt out anytime in one click.</p>
    </form>
  </div>
</dialog>

<dialog class="pc-dialog" id="postcard-modal" closedby="any" aria-labelledby="pc-modal-title">
  <div class="pc-head">
    <h2 id="pc-modal-title">4&times;6 property owner postcard</h2>
    <button class="btn ghost-light sm" id="pc-close" type="button">Close</button>
  </div>
  <div class="pc-body">
    <div class="pc-inputs">
      <div class="field-group">
        <label for="pc-sender-name">Your company name</label>
        <input class="text-input" id="pc-sender-name" name="organization" type="text" autocomplete="organization" placeholder="Soundview Remodeling LLC">
      </div>
      <div class="field-group">
        <label for="pc-sender-contact">Your phone or email</label>
        <input class="text-input" id="pc-sender-contact" name="tel" type="text" autocomplete="tel" placeholder="(206) 555-0199">
      </div>
    </div>
    <div id="pc-preview-mount"></div>
    <div class="pc-actions-bar" style="display:flex;justify-content:flex-end;gap:10px;margin-top:14px;flex-wrap:wrap;">
      <button class="btn secondary sm" id="pc-cancel" type="button">Cancel</button>
      <button class="btn sm" id="pc-print" type="button">Print / Save 4&times;6 PDF</button>
    </div>
  </div>
</dialog>

<div id="bf-announcer" class="visually-hidden" aria-live="polite"></div>

<script>
const RAW_PERMITS = {data_json};
const SIGNUP_ENDPOINT = {json.dumps(signup_endpoint)};
const CONTACT_EMAIL = {json.dumps(contact_email)};
const PHONE_ICON = {json.dumps(PHONE_SVG)};
const SMS_ICON = {json.dumps(SMS_SVG)};
const COPY_ICON = {json.dumps(COPY_SVG)};
const MAIL_ICON = {json.dumps(MAIL_SVG)};
const DOC_ICON = {json.dumps(DOC_SVG)};
const DL_ICON = {json.dumps(DOWNLOAD_SVG)};
const LOCK_ICON = {json.dumps(LOCK_SVG)};
const BELL_ICON = {json.dumps(BELL_SVG)};
const LOC_ICON = {json.dumps(LOC_SVG)};
const FILTER_ICON = {json.dumps(FILTER_SVG)};
const MAP_ICON = {json.dumps(MAP_SVG)};

const INITIAL_PAGE_SIZE = 8;
const LOAD_MORE_STEP = 10;
const TRADE_ANGLES = {{
  new_build: {{ label: "New home construction", pitch: "we work with local homebuilders across Western Washington and can turn around competitive trade quotes quickly", cardHead: "New build bid for " }},
  remodel: {{ label: "Remodel & addition", pitch: "we run a licensed local remodeling crew and can turn around a clear bid or cover framing and finish carpentry", cardHead: "Need a local remodel bid at " }},
  adu: {{ label: "ADU / DADU", pitch: "we build and sub on backyard cottages and DADUs across the area and know local utility and setback requirements", cardHead: "Building an ADU at " }},
  commercial_ti: {{ label: "Commercial TI", pitch: "our commercial tenant-improvement crew handles interior build-outs, partitions, and code-compliant finishes on tight schedules", cardHead: "Commercial build-out bid for " }},
  hvac: {{ label: "HVAC & mechanical", pitch: "we are a licensed WA HVAC crew handling heat pumps, ductwork, and Manual J load calcs with fast turnarounds", cardHead: "Need a licensed HVAC quote at " }},
  electrical: {{ label: "Electrical", pitch: "our licensed WA electrical crew handles service upgrades, rough-in wiring, panels, and EV circuits", cardHead: "Need a licensed electrical bid at " }},
  foundation: {{ label: "Foundation & concrete", pitch: "our local concrete and foundation crew has openings for footings, slabs, stem walls, and site prep", cardHead: "Need a foundation & concrete bid at " }},
  roof: {{ label: "Roofing", pitch: "we are a licensed local roofing crew providing fast material and labor quotes for new roofs and tear-offs", cardHead: "Need a roofing quote at " }},
  plumbing: {{ label: "Plumbing", pitch: "our licensed WA plumbing crew handles rough-ins, side-sewer hookups, and fixture installs", cardHead: "Need a licensed plumbing bid at " }},
  pre_construction: {{ label: "Pre-construction", pitch: "we work with owners and builders early during land-use review to provide realistic preliminary budgets and constructability feedback", cardHead: "Early budget support for " }}
}};
const SPECIALTY_TRADE_HINTS = {{
  roof: "Showing new home builds, ADUs, major additions, and direct roofing permits where a roofer can bid (rival roofing contractors excluded).",
  electrical: "Showing new builds, ADUs, remodels, commercial TI, and direct electrical permits (rival electrical contractors excluded).",
  hvac: "Showing new builds, ADUs, remodels, commercial TI, and direct HVAC permits (rival HVAC contractors excluded).",
  plumbing: "Showing new builds, ADUs, remodels, commercial TI, and direct plumbing permits (rival plumbing contractors excluded).",
  foundation: "Showing new homes, ADUs, major additions, and direct foundation/structural filings (rival concrete contractors excluded)."
}};

function buildTradeScript(p, priv) {{
  const base = (priv && priv.outreach_script) || "";
  const angle = state.trade ? TRADE_ANGLES[state.trade] : null;
  if (!angle || !priv) return base;
  const site = priv.address || p.masked_street || p.city;
  if (priv.contractor && !p.owner_builder) {{
    return "Hi " + priv.contractor + " team, saw your " + (p.city || "Puget Sound") + " permit filing at " + site + ". " + angle.pitch.charAt(0).toUpperCase() + angle.pitch.slice(1) + ". Are you still taking " + angle.label.toLowerCase() + " bids for this job?";
  }}
  return "Hi, saw the permit filing at " + site + " in " + (p.city || "Puget Sound") + ". " + angle.pitch.charAt(0).toUpperCase() + angle.pitch.slice(1) + ". Happy to share a clear second quote if you have not locked in your " + angle.label.toLowerCase() + " crew yet.";
}}

function buildTradeSmsHref(p, priv) {{
  if (!priv || !priv.gc_phone) return "";
  const digits = String(priv.gc_phone).replace(/\\D/g, "");
  if (digits.length < 10) return priv.sms_url || "";
  const num = digits.length === 10 ? ("+1" + digits) : ("+" + digits);
  return "sms:" + num + "?body=" + encodeURIComponent(buildTradeScript(p, priv));
}}

function parseNaturalQuery(raw) {{
  const txt = String(raw || "").trim();
  const out = {{ county: "", city: "", trade: "", ob: false, gc: false, greenlit: false, minBudget: 0, minParcel: 0, zip: "", residual: [], labels: [] }};
  if (!txt) return out;
  let rest = " " + txt.toLowerCase() + " ";

  const moneyRx = /(?:over|above|min|at least|>=|>)\\s*\\$?(\\d+(?:\\.\\d+)?)\\s*(k|m)?\\s*(parcel|property|land|equity|assessed)?|\\$?(\\d+(?:\\.\\d+)?)\\s*(k|m)\\+\\s*(parcel|property|land|equity|assessed)?/g;
  rest = rest.replace(moneyRx, (m, n1, u1, t1, n2, u2, t2) => {{
    const num = parseFloat(n1 || n2);
    const unit = (u1 || u2 || "").toLowerCase();
    const isParcel = Boolean(t1 || t2);
    if (!Number.isFinite(num)) return m;
    const val = unit === "m" ? num * 1000000 : (unit === "k" ? num * 1000 : num);
    if (val >= 1000) {{
      if (isParcel) {{
        out.minParcel = Math.max(out.minParcel, val);
        out.labels.push("Parcel >= " + fmtShortMoney(val));
      }} else {{
        out.minBudget = Math.max(out.minBudget, val);
        out.labels.push("Budget >= " + fmtShortMoney(val));
      }}
      return " ";
    }}
    return m;
  }});

  const countyMap = [
    ["snohomish county", "Snohomish"], ["kitsap county", "Kitsap"], ["clark county", "Clark"],
    ["pierce county", "Pierce"], ["king county", "King"],
    ["snohomish", "Snohomish"], ["kitsap", "Kitsap"], ["clark", "Clark"],
    ["pierce", "Pierce"], ["king", "King"]
  ];
  for (const [needle, canonicalCounty] of countyMap) {{
    const rx = new RegExp("\\\\b" + needle + "\\\\b", "i");
    if (rx.test(rest)) {{
      out.county = canonicalCounty;
      out.labels.push(canonicalCounty + " County");
      rest = rest.replace(rx, " ");
      break;
    }}
  }}

  const cityMap = [
    ["gig harbor", "Gig Harbor"], ["port orchard", "Port Orchard"], ["battle ground", "Battle Ground"],
    ["bainbridge island", "Bainbridge Island"], ["central kitsap", "Central Kitsap"],
    ["lake stevens", "Lake Stevens"], ["bonney lake", "Bonney Lake"], ["la center", "La Center"],
    ["seattle", "Seattle"], ["bellevue", "Bellevue"], ["kirkland", "Kirkland"], ["kent", "Kent"],
    ["tacoma", "Tacoma"], ["puyallup", "Puyallup"], ["buckley", "Buckley"],
    ["everett", "Everett"], ["lynnwood", "Lynnwood"], ["bothell", "Bothell"],
    ["marysville", "Marysville"], ["edmonds", "Edmonds"], ["stanwood", "Stanwood"], ["arlington", "Arlington"],
    ["silverdale", "Silverdale"], ["poulsbo", "Poulsbo"], ["bremerton", "Bremerton"], ["kingston", "Kingston"],
    ["vancouver", "Vancouver"], ["camas", "Camas"], ["washougal", "Washougal"], ["ridgefield", "Ridgefield"], ["woodland", "Woodland"]
  ];
  for (const [needle, canonicalCity] of cityMap) {{
    const rx = new RegExp("\\\\b" + needle + "\\\\b", "i");
    if (rx.test(rest)) {{
      out.city = canonicalCity;
      out.labels.push(canonicalCity);
      rest = rest.replace(rx, " ");
      break;
    }}
  }}

  const tradeMap = [
    [/\\b(?:new home|new homes|new build|new construction|single family new)\\b/i, "new_build", "New Homes"],
    [/\\b(?:adu|adus|dadu|aadu|cottage|cottages)\\b/i, "adu", "ADUs"],
    [/\\b(?:commercial|tenant improvement|build-?out|build-?outs|office|ti)\\b/i, "commercial_ti", "Commercial TI"],
    [/\\b(?:hvac|heat pump|mechanical|furnace|ac)\\b/i, "hvac", "HVAC"],
    [/\\b(?:electrical|electric|panel|rewire|ev charger)\\b/i, "electrical", "Electrical"],
    [/\\b(?:foundation|concrete|footing|structural|excavation)\\b/i, "foundation", "Foundation"],
    [/\\b(?:roof|roofing|reroof)\\b/i, "roof", "Roofing"],
    [/\\b(?:plumbing|plumb|sewer)\\b/i, "plumbing", "Plumbing"],
    [/\\b(?:remodel|remodels|addition|additions|kitchen|bath)\\b/i, "remodel", "Remodels"],
    [/\\b(?:land use|pre-?construction|early planning|subdivision)\\b/i, "pre_construction", "Early Land Use"]
  ];
  for (const [rx, tKey, tLbl] of tradeMap) {{
    if (rx.test(rest)) {{
      out.trade = tKey;
      out.labels.push(tLbl);
      rest = rest.replace(rx, " ");
      break;
    }}
  }}

  if (/\\b(?:owner[\\s-]?builder|owner[\\s-]?builders|no gc|without gc|homeowner)\\b/i.test(rest)) {{
    out.ob = true;
    out.labels.push("Owner-builder");
    rest = rest.replace(/\\b(?:owner[\\s-]?builder|owner[\\s-]?builders|no gc|without gc|homeowner)\\b/ig, " ");
  }}
  if (/\\b(?:gc phone|phone|phones|call|wa l&i|l&i)\\b/i.test(rest)) {{
    out.gc = true;
    out.labels.push("WA L&I phone");
    rest = rest.replace(/\\b(?:gc phone|phone|phones|call|wa l&i|l&i)\\b/ig, " ");
  }}
  if (/\\b(?:approved|fees due|ready to issue|greenlit|subs booking|issued)\\b/i.test(rest)) {{
    out.greenlit = true;
    out.labels.push("Subs booking now");
    rest = rest.replace(/\\b(?:approved|fees due|ready to issue|greenlit|subs booking|issued)\\b/ig, " ");
  }}

  const zipM = rest.match(/\\b(98\\d{{3}})\\b/);
  if (zipM) {{
    out.zip = zipM[1];
    out.labels.push("ZIP " + zipM[1]);
    rest = rest.replace(zipM[0], " ");
  }}

  const stop = new Set(["in", "on", "for", "with", "permits", "permit", "jobs", "job", "projects", "project", "under", "and", "or", "the", "a", "an", "near", "wa", "only", "find", "show", "me"]);
  out.residual = rest.replace(/[^a-z0-9\\s-]/g, " ").split(/\\s+/).filter(w => w.length >= 2 && !stop.has(w));
  return out;
}}

const announcerEl = document.getElementById("bf-announcer");
let announceTimer;
function announce(msg) {{
  if (!announcerEl) return;
  clearTimeout(announceTimer);
  announcerEl.textContent = "";
  announceTimer = setTimeout(() => {{ announcerEl.textContent = msg; }}, 120);
}}

/* Safari fallback for <dialog closedby="any"> light-dismiss */
if (!("closedBy" in HTMLDialogElement.prototype)) {{
  document.querySelectorAll("dialog[closedby='any']").forEach(dlg => {{
    dlg.addEventListener("click", event => {{
      if (event.target !== dlg) return;
      const rect = dlg.getBoundingClientRect();
      const inside = (
        rect.top <= event.clientY &&
        event.clientY <= rect.top + rect.height &&
        rect.left <= event.clientX &&
        event.clientX <= rect.left + rect.width
      );
      if (!inside) dlg.close();
    }});
  }});
}}

/* Post-interaction :user-invalid ARIA sync */
(() => {{
  const supportsUI = typeof CSS !== "undefined" && CSS.supports && CSS.supports("selector(:user-invalid)");
  const dirty = new WeakSet();
  const linkErr = (el, shown) => {{
    const errId = el.dataset && el.dataset.error;
    if (!errId) return;
    const ids = (el.getAttribute("aria-describedby") || "").split(/\\s+/).filter(id => id && id !== errId);
    if (shown) ids.push(errId);
    if (ids.length) el.setAttribute("aria-describedby", ids.join(" "));
    else el.removeAttribute("aria-describedby");
  }};
  const syncField = (el, speak) => {{
    if (!el || !el.matches || !el.matches("input, select, textarea")) return;
    let invalid = false;
    if (supportsUI) invalid = el.matches(":user-invalid");
    else if (dirty.has(el) && el.validity) {{
      invalid = !el.validity.valid;
      el.classList.toggle("user-invalid-fallback", invalid);
    }}
    el.setAttribute("aria-invalid", invalid ? "true" : "false");
    linkErr(el, invalid);
    if (invalid && speak && el.dataset && el.dataset.error) {{
      const errNode = document.getElementById(el.dataset.error);
      if (errNode) announce(errNode.textContent.trim());
    }}
  }};
  document.querySelectorAll("input, select, textarea").forEach(el => {{
    if (!el.hasAttribute("aria-invalid")) el.setAttribute("aria-invalid", "false");
  }});
  document.addEventListener("blur", e => {{ dirty.add(e.target); syncField(e.target, true); }}, true);
  document.addEventListener("input", e => {{ if (e.target && e.target.hasAttribute && e.target.hasAttribute("aria-invalid")) syncField(e.target, false); }});
  document.addEventListener("invalid", e => {{ dirty.add(e.target); syncField(e.target, false); }}, true);
}})();

function loadSet(key) {{
  try {{ return new Set(JSON.parse(localStorage.getItem(key) || "[]")); }}
  catch (_e) {{ return new Set(); }}
}}
function saveSet(key, setObj) {{
  try {{ localStorage.setItem(key, JSON.stringify(Array.from(setObj))); }}
  catch (_e) {{}}
}}
function decodePriv(b64) {{
  try {{
    const bin = atob(b64);
    const bytes = Uint8Array.from(bin, c => c.charCodeAt(0));
    return JSON.parse(new TextDecoder().decode(bytes));
  }} catch (_e) {{ return {{}}; }}
}}

const savedJobs = loadSet("bf_saved_jobs");
const watchedGcs = loadSet("bf_watched_gcs");
const followedPermits = loadSet("bf_followed_permits");
let memberEmail = "";
try {{ memberEmail = (localStorage.getItem("bf_member_email") || "").trim(); }} catch (_e) {{}}
const privCache = new Map();

function getPriv(p) {{
  if (p.open) return p.open;
  if (!memberEmail) return null;
  if (!privCache.has(p.key)) privCache.set(p.key, decodePriv(p.priv));
  return privCache.get(p.key);
}}

const state = {{
  counties: new Set(),
  city: "",
  trade: "",
  ob: false,
  gc: false,
  greenlit: false,
  savedOnly: false,
  sort: "bidscore",
  q: "",
  visibleLimit: INITIAL_PAGE_SIZE,
  highlightedKey: "",
  userCoords: null,
  followTarget: "",
  followKey: ""
}};

function saveFilterPrefs() {{
  try {{
    localStorage.setItem("bf_prefs_v1", JSON.stringify({{
      counties: Array.from(state.counties),
      city: state.city,
      trade: state.trade,
      sort: state.sort === "nearest" ? "bidscore" : state.sort
    }}));
  }} catch (_e) {{}}
}}
function loadFilterPrefs() {{
  try {{
    const raw = JSON.parse(localStorage.getItem("bf_prefs_v1") || "null");
    if (!raw || typeof raw !== "object") return;
    if (Array.isArray(raw.counties)) raw.counties.forEach(c => {{ if (c) state.counties.add(String(c)); }});
    if (typeof raw.city === "string") state.city = raw.city;
    if (typeof raw.trade === "string") state.trade = raw.trade;
    if (typeof raw.sort === "string" && raw.sort !== "nearest") state.sort = raw.sort;
  }} catch (_e) {{}}
}}
let CURRENT = RAW_PERMITS.slice();
let activePostcardPermit = null;
let leafletMap = null;
let markersLayer = null;
let userMarker = null;

function esc(s) {{
  return String(s || "").replace(/[&<>"']/g, c => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}}[c]));
}}
function fmtMoney(n) {{
  return n > 0 ? "$" + Number(n).toLocaleString("en-US") : "Unlisted";
}}
function fmtShortMoney(n) {{
  if (n >= 1000000) return "$" + (n / 1000000).toFixed(1) + "M";
  if (n >= 1000) return "$" + Math.round(n / 1000) + "k";
  return "$" + Number(n).toLocaleString("en-US");
}}
function haversineMiles(lat1, lon1, lat2, lon2) {{
  const toRad = d => (d * Math.PI) / 180;
  const R = 3958.8;
  const dLat = toRad(lat2 - lat1);
  const dLon = toRad(lon2 - lon1);
  const a = Math.sin(dLat / 2) ** 2 + Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(a));
}}
function distanceFor(p) {{
  if (!state.userCoords) return null;
  const priv = getPriv(p);
  const lat = priv && priv.lat ? priv.lat : p.approx_lat;
  const lon = priv && priv.lon ? priv.lon : p.approx_lon;
  if (typeof lat !== "number" || typeof lon !== "number") return null;
  return haversineMiles(state.userCoords.lat, state.userCoords.lon, lat, lon);
}}
function isWatchedContractor(p) {{
  const priv = getPriv(p);
  if (!priv || !priv.contractor || p.owner_builder) return false;
  const low = priv.contractor.toLowerCase();
  for (const w of watchedGcs) {{
    if (w && low.includes(w.toLowerCase())) return true;
  }}
  return false;
}}
function isSavedOrWatched(p) {{
  return savedJobs.has(p.key) || isWatchedContractor(p);
}}
function updateSavedPillCount() {{
  const lbl = document.getElementById("saved-count-label");
  if (lbl) lbl.textContent = "Saved & Watched (" + RAW_PERMITS.filter(isSavedOrWatched).length + ")";
}}
function signalFor(p) {{
  if (p.owner_builder) return ["type-ob", "signal-ob", "Owner-builder (no GC)", "#C2410C"];
  if (p.has_gc_phone) return ["type-gc", "signal-gc", "GC phone on file", "#047857"];
  if ((p.tags || []).includes("pre_construction")) return ["type-plan", "signal-inv", "Early land use", "#1D4ED8"];
  if (p.absentee_owner) return ["type-plan", "signal-inv", "Off-site owner", "#1D4ED8"];
  return ["", "signal-std", "Active permit", "#334155"];
}}

function syncUnlockUI() {{
  const unlocked = Boolean(memberEmail);
  const strip = document.getElementById("unlock");
  if (strip) strip.classList.toggle("is-open", unlocked);
  const lockedView = document.getElementById("hero-locked-view");
  const unlockedView = document.getElementById("hero-unlocked-view");
  if (lockedView) lockedView.hidden = unlocked;
  if (unlockedView) unlockedView.hidden = !unlocked;
  const emEl = document.getElementById("hero-member-email");
  if (emEl) emEl.textContent = memberEmail;
  const navBtn = document.getElementById("nav-unlock-btn");
  if (navBtn) {{
    navBtn.classList.toggle("is-unlocked", unlocked);
    navBtn.textContent = unlocked ? "Subscribed" : "Weekly leads";
  }}
  const hint = document.getElementById("access-hint");
  if (hint) {{
    hint.textContent = unlocked
      ? "Full access active; pins show exact parcels."
      : "2 open samples; click any title for its full dossier.";
  }}
}}

function openUnlockModal(followTitle, followKey) {{
  state.followTarget = followTitle || "";
  state.followKey = followKey || "";
  const titleEl = document.getElementById("unlock-modal-title");
  const subEl = document.getElementById("unlock-modal-sub");
  const btnEl = document.getElementById("modal-unlock-submit");
  const statusEl = document.getElementById("modal-signup-status");
  if (statusEl) {{ statusEl.hidden = true; statusEl.className = "signup-status"; }}
  const areasEl = document.getElementById("modal-areas");
  if (areasEl && !areasEl.value) {{
    const chosen = Array.from(state.counties);
    if (state.city) areasEl.value = state.city;
    else if (chosen.length) areasEl.value = chosen.join(", ");
  }}
  const tradeEl = document.getElementById("modal-trade");
  if (tradeEl && state.trade) tradeEl.value = state.trade;
  if (followTitle) {{
    if (titleEl) titleEl.textContent = "Follow this permit";
    if (subEl) subEl.textContent = "Get emailed when " + followTitle + " changes status, join BuildFilings Weekly free, and unlock exact street numbers and WA L&I business phones.";
    if (btnEl) btnEl.textContent = "Follow & unlock free";
  }} else {{
    if (titleEl) titleEl.textContent = "Join BuildFilings Weekly free";
    if (subEl) subEl.textContent = "Get one free email per week for your trade and unlock exact street numbers and active WA L&I business phones across all " + RAW_PERMITS.length + " active filings.";
    if (btnEl) btnEl.textContent = "Get free weekly leads";
  }}
  const dlg = document.getElementById("unlock-modal");
  if (dlg && typeof dlg.showModal === "function") {{
    dlg.showModal();
    const inp = document.getElementById("modal-email");
    if (inp) inp.focus();
  }}
}}

async function submitSignupRequest(payload) {{
  if (!SIGNUP_ENDPOINT) return {{ ok: false, reason: "Signup endpoint is unavailable right now." }};
  try {{
    const res = await fetch(SIGNUP_ENDPOINT, {{
      method: "POST",
      headers: {{ "Content-Type": "application/json", "Accept": "application/json" }},
      body: JSON.stringify(payload)
    }});
    if (!res.ok) return {{ ok: false, reason: "Could not confirm your signup (HTTP " + res.status + ")." }};
    let data = {{}};
    try {{ data = await res.json(); }} catch (_e) {{}}
    if (data && String(data.success).toLowerCase() === "false") {{
      return {{ ok: false, reason: data.message || "Signup service could not accept that email." }};
    }}
    return {{ ok: true }};
  }} catch (_err) {{
    return {{ ok: false, reason: "Signup request was blocked or offline. Please try again." }};
  }}
}}

async function handleNewsletterUnlock(emailVal, tradeVal, areasVal, statusEl, submitBtn) {{
  const clean = String(emailVal || "").trim().toLowerCase();
  if (!/^[^\\s@]+@[^\\s@]+\\.[^\\s@]+$/.test(clean)) return false;
  if (statusEl) {{ statusEl.hidden = true; statusEl.className = "signup-status"; }}
  const prevLabel = submitBtn ? submitBtn.textContent : "";
  if (submitBtn) {{ submitBtn.disabled = true; submitBtn.textContent = "Confirming..."; }}

  const res = await submitSignupRequest({{
    email: clean,
    trade: tradeVal || "all",
    service_area: String(areasVal || "").trim() || "Western WA",
    followed_permit: state.followTarget || "",
    source: "BuildFilings Weekly",
    _subject: state.followTarget
      ? ("BuildFilings permit follow (" + clean + ")")
      : ("New BuildFilings Weekly subscriber (" + clean + ")"),
    _captcha: "false"
  }});

  if (submitBtn) {{ submitBtn.disabled = false; submitBtn.textContent = prevLabel; }}
  if (!res.ok) {{
    const mailFallback = CONTACT_EMAIL
      ? (' Or <a href="mailto:' + esc(CONTACT_EMAIL) + '?subject=' + encodeURIComponent("BuildFilings Weekly Signup") + '&body=' + encodeURIComponent("Email: " + clean + "\\nTrade: " + (tradeVal || "all") + "\\nArea: " + (areasVal || "")) + '">email us directly</a>.')
      : "";
    if (statusEl) {{
      statusEl.className = "signup-status is-error";
      statusEl.innerHTML = esc(res.reason) + mailFallback;
      statusEl.hidden = false;
    }}
    announce("Signup failed. Access remains locked.");
    return false;
  }}

  memberEmail = clean;
  try {{
    localStorage.setItem("bf_member_email", clean);
    if (tradeVal && tradeVal !== "all") localStorage.setItem("bf_member_trade", tradeVal);
    if (areasVal) localStorage.setItem("bf_member_areas", String(areasVal).trim());
  }} catch (_e) {{}}
  if (state.followKey) {{
    followedPermits.add(state.followKey);
    saveSet("bf_followed_permits", followedPermits);
  }}
  const dlg = document.getElementById("unlock-modal");
  if (dlg && dlg.open) dlg.close();
  syncUnlockUI();
  applyFilters(false);
  announce("Confirmed! BuildFilings Weekly subscribed and full records unlocked for " + clean + ".");
  return true;
}}

function focusPermitCard(key) {{
  const idx = CURRENT.findIndex(r => r.key === key);
  if (idx < 0) return;
  if (idx >= state.visibleLimit) state.visibleLimit = idx + 2;
  state.highlightedKey = key;
  render(CURRENT);
  const el = document.getElementById("card-" + key);
  if (el) el.scrollIntoView({{ behavior: "smooth", block: "center" }});
}}

function ensureMap() {{
  if (leafletMap || typeof window.L === "undefined") return Boolean(leafletMap);
  const container = document.getElementById("permit-map");
  if (!container) return false;
  container.innerHTML = "";
  leafletMap = window.L.map(container, {{ scrollWheelZoom: false }}).setView([47.49, -122.29], 10);
  if (leafletMap.attributionControl) leafletMap.attributionControl.setPrefix(false);
  window.L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{{z}}/{{y}}/{{x}}", {{
    attribution: "Tiles &copy; Esri",
    maxZoom: 16
  }}).addTo(leafletMap);
  window.L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Reference/MapServer/tile/{{z}}/{{y}}/{{x}}", {{
    maxZoom: 16,
    pane: "overlayPane"
  }}).addTo(leafletMap);
  markersLayer = window.L.layerGroup().addTo(leafletMap);
  return true;
}}

function updateMap(rows) {{
  if (!ensureMap() || !markersLayer) return;
  markersLayer.clearLayers();
  const bounds = [];
  if (userMarker) {{
    leafletMap.removeLayer(userMarker);
    userMarker = null;
  }}
  if (state.userCoords) {{
    userMarker = window.L.circleMarker([state.userCoords.lat, state.userCoords.lon], {{
      radius: 8,
      fillColor: "#1D4ED8",
      color: "#FFFFFF",
      weight: 3,
      fillOpacity: 1
    }}).bindPopup("<strong>Your location</strong>").addTo(leafletMap);
    bounds.push([state.userCoords.lat, state.userCoords.lon]);
  }}
  rows.forEach(p => {{
    const priv = getPriv(p);
    const lat = priv && priv.lat ? priv.lat : p.approx_lat;
    const lon = priv && priv.lon ? priv.lon : p.approx_lon;
    if (typeof lat !== "number" || typeof lon !== "number") return;
    const [_cls, _sig, sigLabel, color] = signalFor(p);
    const radius = p.lead_score >= 80 ? 10 : (p.lead_score >= 60 ? 8 : 7);
    const marker = window.L.circleMarker([lat, lon], {{
      radius,
      fillColor: color,
      color: "#FFFFFF",
      weight: 2,
      opacity: 1,
      fillOpacity: 0.92
    }});
    const head = priv ? esc(priv.title) : esc(p.masked_title);
    const dist = distanceFor(p);
    const distTxt = dist !== null ? (" &middot; " + dist.toFixed(1) + " mi") : "";
    const areaNote = priv ? "" : '<div style="color:#475569;margin-top:2px;">Approximate neighborhood pin (unlock for exact parcel)</div>';
    const budgetLine = "Budget: <strong>" + fmtMoney(p.valuation) + "</strong> &middot; Parcel: <strong>" + fmtMoney(p.assessed_value) + "</strong>";
    const dossierLink = p.dossier ? ('<a class="btn secondary sm map-pop-btn" href="' + esc(p.dossier) + '">Open job dossier</a>') : "";
    const actionBtn = priv
      ? '<button class="btn text-action sm map-pop-btn" type="button" data-jump-key="' + esc(p.key) + '">Jump to card</button>'
      : '<button class="btn sm map-pop-btn js-map-unlock" type="button">Unlock exact address</button>';
    marker.bindPopup(
      '<div style="min-width:210px;">'
      + '<div style="font-weight:700;color:#0F172A;margin-bottom:3px;">BidScore ' + Number(p.lead_score) + ' &middot; ' + esc(sigLabel) + distTxt + '</div>'
      + '<div style="font-weight:700;margin-bottom:4px;">' + head + '</div>'
      + '<div>' + budgetLine + '</div>'
      + areaNote
      + dossierLink
      + actionBtn
      + '</div>'
    );
    marker.on("popupopen", ev => {{
      const pop = ev.popup.getElement();
      if (!pop) return;
      const jump = pop.querySelector("[data-jump-key]");
      if (jump) jump.addEventListener("click", () => focusPermitCard(jump.getAttribute("data-jump-key")));
      const unl = pop.querySelector(".js-map-unlock");
      if (unl) unl.addEventListener("click", () => openUnlockModal(""));
    }});
    marker.addTo(markersLayer);
    bounds.push([lat, lon]);
  }});
  if (bounds.length >= 2) {{
    leafletMap.fitBounds(bounds, {{ padding: [26, 26], maxZoom: 13 }});
  }} else if (bounds.length === 1) {{
    leafletMap.setView(bounds[0], 13);
  }}
}}

function updateTradeSummary(rows) {{
  const sumEl = document.getElementById("trade-summary");
  if (!sumEl) return;
  const totalV = rows.reduce((acc, r) => acc + (r.valuation || 0), 0);
  const obC = rows.filter(r => r.owner_builder).length;
  const gcC = rows.filter(r => r.has_gc_phone).length;
  const counties = new Set(rows.map(r => r.county).filter(Boolean)).size;
  const cities = new Set(rows.map(r => r.city).filter(Boolean)).size;
  const moneyStr = totalV > 0 ? (" totaling " + fmtShortMoney(totalV)) : "";
  const geoStr = counties > 1
    ? (counties + " WA counties (" + (cities || 1) + " cities)")
    : ((cities || 1) + (cities === 1 ? " city" : " cities"));
  sumEl.textContent = rows.length + " matching filings" + moneyStr + " across " + geoStr
    + " (" + obC + " owner-builder, " + gcC + " with WA L&I business phones).";
}}

function renderCityTrack() {{
  const track = document.getElementById("city-track");
  if (!track) return;
  const pool = state.counties.size > 0
    ? RAW_PERMITS.filter(p => state.counties.has(p.county))
    : RAW_PERMITS;
  const counts = new Map();
  const byCounty = new Map();
  pool.forEach(p => {{
    if (!p.city) return;
    counts.set(p.city, (counts.get(p.city) || 0) + 1);
    const cty = p.county || "Other";
    if (!byCounty.has(cty)) byCounty.set(cty, new Map());
    byCounty.get(cty).set(p.city, (byCounty.get(cty).get(p.city) || 0) + 1);
  }});
  let cities = [];
  if (state.counties.size > 0) {{
    cities = Array.from(counts.keys()).sort((a, b) => (counts.get(b) - counts.get(a)) || a.localeCompare(b));
  }} else {{
    const picked = [];
    const seen = new Set();
    ["King", "Snohomish", "Pierce", "Kitsap", "Clark"].forEach(cty => {{
      const m = byCounty.get(cty);
      if (!m) return;
      Array.from(m.entries()).sort((a, b) => (b[1] - a[1]) || a[0].localeCompare(b[0])).slice(0, 2).forEach(([cn]) => {{
        if (!seen.has(cn)) {{ seen.add(cn); picked.push(cn); }}
      }});
    }});
    Array.from(counts.keys()).sort((a, b) => (counts.get(b) - counts.get(a)) || a.localeCompare(b)).forEach(cn => {{
      if (picked.length < 9 && !seen.has(cn)) {{ seen.add(cn); picked.push(cn); }}
    }});
    cities = picked.slice(0, 9);
  }}
  if (state.city && !counts.has(state.city)) state.city = "";
  const allLbl = state.counties.size > 0 ? "All in selected" : "All cities";
  const allHtml = '<label class="seg-option" for="city-rad-all"><input class="sr-input" id="city-rad-all" type="radio" name="area-filter" value=""' + (state.city === "" ? " checked" : "") + '>' + allLbl + '</label>';
  const optsHtml = cities.map((c, i) => {{
    const cid = "city-rad-dyn-" + i;
    const chk = state.city === c ? " checked" : "";
    return '<label class="seg-option" for="' + cid + '"><input class="sr-input" id="' + cid + '" type="radio" name="area-filter" value="' + esc(c) + '"' + chk + '>' + esc(c) + '</label>';
  }}).join("");
  track.innerHTML = allHtml + optsHtml;
  track.querySelectorAll("input[name='area-filter']").forEach(radio => {{
    radio.addEventListener("change", () => {{
      if (radio.checked) {{
        state.city = radio.value;
        applyFilters(true);
      }}
    }});
  }});
}}

function render(rows) {{
  const unlocked = Boolean(memberEmail);
  rows = rows.slice().sort((a, b) => {{
    if (state.sort === "nearest" && state.userCoords) {{
      const da = distanceFor(a);
      const db = distanceFor(b);
      if (da !== null && db !== null && Math.abs(da - db) > 0.05) return da - db;
    }}
    if (!unlocked && state.sort !== "nearest") {{
      const sa = a.sample ? 1 : 0;
      const sb = b.sample ? 1 : 0;
      if (sa !== sb) return sb - sa;
    }}
    const wa = isWatchedContractor(a) ? 1 : 0;
    const wb = isWatchedContractor(b) ? 1 : 0;
    if (wa !== wb) return wb - wa;
    const sva = savedJobs.has(a.key) ? 1 : 0;
    const svb = savedJobs.has(b.key) ? 1 : 0;
    if (sva !== svb) return svb - sva;
    if (state.sort === "call_first") {{
      return ((b.has_gc_phone ? 1 : 0) - (a.has_gc_phone ? 1 : 0)) || (b.lead_score - a.lead_score) || (b.valuation - a.valuation);
    }}
    if (state.sort === "newest") {{
      return String(b.filed || "").localeCompare(String(a.filed || "")) || (b.lead_score - a.lead_score);
    }}
    if (state.sort === "budget") return (b.valuation - a.valuation) || (b.assessed_value - a.assessed_value);
    if (state.sort === "property") return (b.assessed_value - a.assessed_value) || (b.valuation - a.valuation);
    return (b.lead_score - a.lead_score) || (b.valuation - a.valuation) || (b.assessed_value - a.assessed_value);
  }});
  CURRENT = rows;
  updateSavedPillCount();
  updateTradeSummary(rows);
  const mapCol = document.getElementById("map-column");
  const mobileMapHidden = window.innerWidth < 860 && mapCol && mapCol.getAttribute("data-mobile-collapsed") === "true";
  if (!mobileMapHidden) updateMap(rows);

  const visibleRows = rows.slice(0, state.visibleLimit);
  const el = document.getElementById("permit-ledger");
  const mc = document.getElementById("match-count");
  const pager = document.getElementById("pager-bar");
  const pagerStatus = document.getElementById("pager-status");
  const btnMore = document.getElementById("btn-load-more");
  const btnAll = document.getElementById("btn-show-all");

  if (unlocked) {{
    mc.textContent = "Showing " + visibleRows.length + " of " + rows.length + " matched " + (rows.length === 1 ? "permit" : "permits");
  }} else {{
    const openCount = rows.filter(r => r.sample).length;
    const lockedCount = rows.length - openCount;
    mc.textContent = "Showing " + visibleRows.length + " of " + rows.length + " active " + (rows.length === 1 ? "permit" : "permits") + " (" + openCount + " open, " + lockedCount + " locked)";
  }}

  if (pager) {{
    const remaining = rows.length - visibleRows.length;
    pager.hidden = remaining <= 0;
    if (pagerStatus) pagerStatus.textContent = "Showing " + visibleRows.length + " of " + rows.length + " matched permits";
    if (btnMore) btnMore.textContent = "Show " + Math.min(LOAD_MORE_STEP, remaining) + " more permits";
    if (btnAll) btnAll.textContent = "Show all (" + rows.length + ")";
  }}

  if (!visibleRows.length) {{
    const tradeName = (state.trade && TRADE_ANGLES[state.trade]) ? TRADE_ANGLES[state.trade].label.toLowerCase() : "construction";
    const areaName = state.city || (state.counties.size ? (Array.from(state.counties).join(" / ") + " County") : "Western Washington");
    el.innerHTML = '<div class="empty-capture">'
      + '<strong>No matching ' + esc(tradeName) + ' projects in ' + esc(areaName) + ' right now.</strong>'
      + '<p class="job-desc" style="margin:6px 0 0;-webkit-line-clamp:unset;">Want us to email you free when a new ' + esc(tradeName) + ' opportunity is filed in ' + esc(areaName) + '?</p>'
      + '<form class="empty-capture-form" id="empty-alert-form">'
      +   '<label class="visually-hidden" for="empty-alert-email">Work email for alerts</label>'
      +   '<input class="text-input" id="empty-alert-email" type="email" required autocomplete="email" placeholder="you@company.com">'
      +   '<button class="btn sm" id="empty-alert-submit" type="submit">Notify me for free</button>'
      +   '<button class="btn secondary sm" id="empty-reset-btn" type="button">Reset filters</button>'
      + '</form>'
      + '<div id="empty-alert-status" class="signup-status" role="alert" hidden></div>'
      + '</div>';
    const resetInline = document.getElementById("empty-reset-btn");
    if (resetInline) resetInline.addEventListener("click", () => document.getElementById("f-reset").click());
    const emptyForm = document.getElementById("empty-alert-form");
    if (emptyForm) {{
      emptyForm.addEventListener("submit", async ev => {{
        ev.preventDefault();
        const em = String(document.getElementById("empty-alert-email").value || "").trim().toLowerCase();
        const stEl = document.getElementById("empty-alert-status");
        const sb = document.getElementById("empty-alert-submit");
        if (!/^[^\\s@]+@[^\\s@]+\\.[^\\s@]+$/.test(em)) return;
        sb.disabled = true; sb.textContent = "Saving alert...";
        const res = await submitSignupRequest({{
          email: em,
          trade: state.trade || "all",
          service_area: areaName,
          search_query: state.q || "",
          source: "BuildFilings Zero-Result Alert",
          _subject: "BuildFilings new-match alert (" + em + ")",
          _captcha: "false"
        }});
        sb.disabled = false; sb.textContent = "Notify me for free";
        if (!res.ok) {{
          stEl.className = "signup-status is-error";
          stEl.textContent = res.reason;
          stEl.hidden = false;
          return;
        }}
        stEl.className = "signup-status is-ok";
        stEl.textContent = "Saved! We will email " + em + " when new " + tradeName + " jobs appear in " + areaName + ".";
        stEl.hidden = false;
        announce("Alert saved for " + em + ".");
      }});
    }}
    return;
  }}

  el.innerHTML = visibleRows.map((p, idx) => {{
    const [cardCls, sigCls, sigLabel] = signalFor(p);
    const locBase = (p.city && p.county && !p.city.toLowerCase().includes(p.county.toLowerCase()))
      ? (p.city + ", " + p.county + " Co.")
      : (p.city || p.county || "");
    const loc = (locBase + " " + p.zip).trim();
    const priv = getPriv(p);
    const isOpen = Boolean(priv);
    const saved = savedJobs.has(p.key);
    const hlCls = state.highlightedKey === p.key ? " is-highlighted" : "";
    const scoreTier = p.lead_score >= 75 ? "tier-top" : (p.lead_score >= 55 ? "tier-strong" : "tier-std");
    const scorePill = p.lead_score > 0 ? '<span class="score-badge ' + scoreTier + '">BidScore ' + Number(p.lead_score) + '</span>' : "";
    const dist = distanceFor(p);
    const distBadge = dist !== null ? ('<span class="meta-loc tabular">' + dist.toFixed(1) + ' mi</span>') : "";

    const metricsBits = [
      '<span>Budget: <strong>' + fmtMoney(p.valuation) + '</strong></span>',
      '<span>Assessed parcel: <strong>' + fmtMoney(p.assessed_value) + '</strong></span>'
    ];
    if (p.lot_sqft > 0) metricsBits.push('<span>Lot: <strong>' + Number(p.lot_sqft).toLocaleString("en-US") + ' sq ft</strong></span>');

    const metaParts = [];
    if (loc) metaParts.push('<span class="meta-loc tabular">' + esc(loc) + '</span>');
    if (p.filed_lbl) metaParts.push('<span class="tabular">' + esc(p.filed_lbl) + '</span>');
    if (distBadge) metaParts.push(distBadge);
    if (sigLabel) metaParts.push('<span class="sig-inline ' + (sigCls || "signal-std") + '"><span class="sig-dot" aria-hidden="true"></span>' + sigLabel + '</span>');
    if (!unlocked && p.sample) metaParts.push('<span class="signal-sample">Open sample</span>');

    if (!isOpen) {{
      if (p.greenlit && p.status) metaParts.push('<span class="signal-stage">' + esc(p.status) + '</span>');
      const metaJoined = metaParts.join(' <span class="meta-sep" aria-hidden="true">&middot;</span> ');
      const titleInner = p.dossier
        ? '<a href="' + esc(p.dossier) + '">' + esc(p.masked_title) + '</a>'
        : esc(p.masked_title);
      const shieldBits = [
        '<span class="shield-item">' + LOCK_ICON
        + ' <span><span class="blur-mask" aria-hidden="true">14208</span> ' + esc(p.masked_street)
        + '<span class="visually-hidden"> (house number hidden until email unlock)</span></span></span>'
      ];
      if (p.has_gc_phone) {{
        const areaSr = p.phone_area ? ("Area code " + esc(p.phone_area) + " ") : "";
        shieldBits.push(
          '<span class="shield-item">' + PHONE_ICON
          + ' <span aria-hidden="true">' + esc(p.masked_phone) + '</span>'
          + '<span class="visually-hidden">' + areaSr + 'WA L&amp;I business phone hidden until email unlock</span></span>'
        );
      }}
      const dossierLink = p.dossier ? ('<a class="btn text-action sm" href="' + esc(p.dossier) + '">View dossier</a>') : "";

      return '<article class="job-card ' + cardCls + ' is-shielded' + hlCls + '" id="card-' + esc(p.key) + '">'
        + '<div class="job-top">'
        +   '<div class="job-meta-line">' + scorePill + metaJoined + '</div>'
        +   '<span class="window-label">' + esc(p.action_window) + '</span>'
        + '</div>'
        + '<h3 class="job-title">' + titleInner + '</h3>'
        + '<p class="job-why">' + esc(p.masked_why) + '</p>'
        + '<p class="job-desc">' + esc(p.masked_summary) + '</p>'
        + '<div class="compact-metrics">' + metricsBits.join("") + '</div>'
        + '<div class="shield-bar">'
        +   '<div class="shield-items">' + shieldBits.join("") + '</div>'
        +   '<div style="display:flex;gap:6px;flex-wrap:wrap;">'
        +     dossierLink
        +     '<button class="btn secondary sm js-follow-permit" type="button" data-title="' + esc(p.masked_title + " (" + p.city + ")") + '" data-dossier="' + esc(p.dossier || p.key) + '">' + BELL_ICON + ' Follow</button>'
        +     '<button class="btn sm js-open-unlock" type="button">' + LOCK_ICON + ' Unlock</button>'
        +   '</div>'
        + '</div>'
        + '</article>';
    }}

    const watched = isWatchedContractor(p);
    if (watched) metaParts.push('<span class="signal-gc">Watched Builder</span>');
    if (p.greenlit && p.status) metaParts.push('<span class="signal-stage">' + esc(p.status) + '</span>');
    const metaJoined = metaParts.join(' <span class="meta-sep" aria-hidden="true">&middot;</span> ');
    const titleHref = p.dossier ? esc(p.dossier) : esc(priv.url || "#");
    const titleTarget = p.dossier ? "" : ' target="_blank" rel="noopener"';

    const actions = [];
    if (priv.gc_phone) {{
      actions.push('<a class="btn call sm" href="tel:' + esc(priv.gc_phone) + '">' + PHONE_ICON + ' Call ' + esc(priv.gc_phone) + '</a>');
    }}
    const smsHref = buildTradeSmsHref(p, priv);
    if (smsHref) {{
      actions.push('<a class="btn secondary sm" href="' + esc(smsHref) + '">' + SMS_ICON + ' Text GC</a>');
    }}
    const scriptBtnLabel = (state.trade && TRADE_ANGLES[state.trade]) ? ("Copy " + TRADE_ANGLES[state.trade].label + " Script") : "Copy Intro Script";
    actions.push('<button class="btn secondary sm js-copy-script" type="button" data-idx="' + idx + '">' + COPY_ICON + ' ' + esc(scriptBtnLabel) + '</button>');
    if (priv.address || priv.mailing_address) {{
      actions.push('<button class="btn text-action sm js-open-postcard" type="button" data-idx="' + idx + '">' + MAIL_ICON + ' Postcard</button>');
    }}
    if (p.dossier) {{
      actions.push('<a class="btn text-action sm" href="' + esc(p.dossier) + '">View dossier</a>');
    }}
    if (priv.contractor && !p.owner_builder) {{
      actions.push('<button class="btn text-action sm js-watch-gc" type="button" aria-pressed="' + (watched ? "true" : "false") + '" data-gc="' + esc(priv.contractor) + '">' + (watched ? 'Watching &#10003;' : '+ Watch GC') + '</button>');
    }}
    actions.push('<button class="btn text-action sm js-save-job" type="button" aria-pressed="' + (saved ? "true" : "false") + '" data-key="' + esc(p.key) + '">' + (saved ? 'Saved &#10003;' : 'Save') + '</button>');
    actions.push('<a class="btn text-action sm" href="' + esc(priv.url || "#") + '" target="_blank" rel="noopener">' + DOC_ICON + ' Permit</a>');

    const dncNote = priv.gc_phone ? '<div class="dnc-note">Phone from active WA L&amp;I public business registry. Not DNC-scrubbed; manual B2B inquiries only.</div>' : "";

    return '<article class="job-card ' + cardCls + hlCls + '" id="card-' + esc(p.key) + '">'
      + '<div class="job-top">'
      +   '<div class="job-meta-line">' + scorePill + metaJoined + '</div>'
      +   '<span class="window-label">' + esc(p.action_window) + '</span>'
      + '</div>'
      + '<h3 class="job-title"><a href="' + titleHref + '"' + titleTarget + '>' + esc(priv.title) + '</a></h3>'
      + '<p class="job-why">' + esc(priv.why) + '</p>'
      + '<p class="job-desc">' + esc(priv.summary) + '</p>'
      + '<div class="compact-metrics">' + metricsBits.join("") + '</div>'
      + '<div class="job-actions">' + actions.join("") + '</div>'
      + dncNote
      + '</article>';
  }}).join("");

  el.querySelectorAll(".js-open-unlock").forEach(btn => btn.addEventListener("click", () => openUnlockModal("", "")));
  el.querySelectorAll(".js-follow-permit").forEach(btn => {{
    btn.addEventListener("click", () => openUnlockModal(btn.dataset.title || "this permit", btn.dataset.dossier || ""));
  }});
  el.querySelectorAll(".js-copy-script").forEach(btn => {{
    btn.addEventListener("click", () => {{
      const item = visibleRows[Number(btn.dataset.idx)];
      const priv = item ? getPriv(item) : null;
      const msg = priv ? buildTradeScript(item, priv) : "";
      if (msg && navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(msg);
      const prev = btn.innerHTML;
      btn.textContent = "Copied Script";
      announce("Tailored intro script copied to clipboard.");
      setTimeout(() => {{ btn.innerHTML = prev; }}, 1800);
    }});
  }});
  el.querySelectorAll(".js-save-job").forEach(btn => {{
    btn.addEventListener("click", () => {{
      const key = btn.dataset.key;
      if (savedJobs.has(key)) savedJobs.delete(key); else savedJobs.add(key);
      saveSet("bf_saved_jobs", savedJobs);
      applyFilters(false);
    }});
  }});
  el.querySelectorAll(".js-watch-gc").forEach(btn => {{
    btn.addEventListener("click", () => {{
      const gc = btn.dataset.gc;
      let removed = false;
      for (const existing of Array.from(watchedGcs)) {{
        if (existing.toLowerCase() === gc.toLowerCase()) {{ watchedGcs.delete(existing); removed = true; }}
      }}
      if (!removed) watchedGcs.add(gc);
      saveSet("bf_watched_gcs", watchedGcs);
      applyFilters(false);
    }});
  }});
  el.querySelectorAll(".js-open-postcard").forEach(btn => {{
    btn.addEventListener("click", () => {{
      const p = visibleRows[Number(btn.dataset.idx)];
      if (p) openPostcardModal(p);
    }});
  }});
}}

function renderPostcardPreview() {{
  const p = activePostcardPermit;
  if (!p) return;
  const priv = getPriv(p);
  if (!priv) return;
  const co = (document.getElementById("pc-sender-name").value || "Local Licensed Contractor").trim();
  const contact = (document.getElementById("pc-sender-contact").value || "(206) 555-0199").trim();
  try {{ localStorage.setItem("bf_sender_co", co); localStorage.setItem("bf_sender_contact", contact); }} catch (_e) {{}}
  const owner = priv.owner_name || "Current Property Owner";
  const site = priv.address || priv.title;
  const mailTo = priv.mailing_address || (priv.address + ", " + p.city + ", WA " + p.zip).trim();
  const angle = state.trade ? TRADE_ANGLES[state.trade] : null;
  const cardHeadline = angle ? (angle.cardHead + site + "?") : ("Planning work at " + site + "?");
  const cardBody = angle
    ? ("We saw the permit filing for your property. " + angle.pitch.charAt(0).toUpperCase() + angle.pitch.slice(1) + ".")
    : "We saw the permit filing for your property. We are a licensed crew working nearby and can give you a clear second quote or take on a phase you have not booked yet.";
  document.getElementById("pc-preview-mount").innerHTML =
    '<div class="pc-card-preview" style="background:#0F172A;color:#FFFFFF;padding:22px;">'
    + '<div style="color:#93C5FD;font-size:14px;font-weight:700;">Local ' + esc(p.city || "Puget Sound") + (angle ? (" " + esc(angle.label)) : " builder") + '</div>'
    + '<div style="font-family:var(--serif);font-size:1.25rem;font-weight:700;margin:8px 0 10px;">' + esc(cardHeadline) + '</div>'
    + '<p style="margin:0 0 14px;font-size:0.875rem;color:#CBD5E1;">' + esc(cardBody) + '</p>'
    + '<div style="background:#1D4ED8;color:#FFFFFF;display:inline-block;padding:7px 12px;border-radius:6px;font-size:0.875rem;font-weight:700;">' + esc(co) + ' | ' + esc(contact) + '</div>'
    + '</div>'
    + '<div class="pc-card-preview" style="padding:20px;display:flex;justify-content:space-between;gap:18px;flex-wrap:wrap;">'
    +   '<div style="flex:1 1 240px;font-size:0.875rem;border-right:1px solid var(--outline);padding-right:14px;">'
    +     '<p style="margin:0 0 8px;"><strong>Hi ' + esc(owner) + ',</strong></p>'
    +     '<p style="margin:0 0 10px;">Saw the permit filing at <strong>' + esc(site) + '</strong>. Reach out anytime if you want a comparison quote.</p>'
    +     '<p style="margin:0;color:var(--on-surface-muted);"><strong>' + esc(co) + '</strong><br>' + esc(contact) + '</p>'
    +   '</div>'
    +   '<div style="flex:0 0 210px;display:flex;flex-direction:column;justify-content:space-between;">'
    +     '<div style="align-self:flex-end;border:1px dashed var(--outline-strong);padding:6px 9px;font-size:12px;color:var(--on-surface-muted);">FIRST-CLASS<br>POSTAGE</div>'
    +     '<div style="font-size:0.875rem;line-height:1.45;margin-top:24px;"><strong>' + esc(owner) + '</strong><br>' + esc(mailTo) + '</div>'
    +   '</div>'
    + '</div>';
}}

function openPostcardModal(p) {{
  activePostcardPermit = p;
  try {{
    const savedCo = localStorage.getItem("bf_sender_co");
    const savedCt = localStorage.getItem("bf_sender_contact");
    if (savedCo) document.getElementById("pc-sender-name").value = savedCo;
    if (savedCt) document.getElementById("pc-sender-contact").value = savedCt;
  }} catch (_e) {{}}
  renderPostcardPreview();
  const dlg = document.getElementById("postcard-modal");
  if (dlg && typeof dlg.showModal === "function") dlg.showModal();
}}

function exportFilteredCsv() {{
  if (!memberEmail) {{
    openUnlockModal("");
    return;
  }}
  const cols = ["county","city","zip","status","title","owner_builder","owner_name","contractor","gc_phone","gc_license","address","mailing_address","valuation","assessed_value","lot_sqft","zoning","nice_tags","outreach_script","url","assessor_url","maps_url"];
  const csvCell = v => {{
    const s = String(v == null ? "" : v);
    return /[",\\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  }};
  const lines = [cols.join(",")].concat(CURRENT.map(p => {{
    const priv = getPriv(p) || {{}};
    const merged = Object.assign({{}}, p, priv);
    return cols.map(c => csvCell(merged[c])).join(",");
  }}));
  const blob = new Blob([lines.join("\\n")], {{type:"text/csv;charset=utf-8"}});
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "buildfilings_permits.csv";
  a.click();
  URL.revokeObjectURL(a.href);
}}

function updateMobileFilterBadge() {{
  const btn = document.getElementById("mobile-filter-toggle");
  if (!btn) return;
  let active = 0;
  if (state.trade) active++;
  if (state.counties.size > 0) active += state.counties.size;
  if (state.city) active++;
  if (state.ob) active++;
  if (state.gc) active++;
  if (state.greenlit) active++;
  if (state.savedOnly) active++;
  if (state.q.trim()) active++;
  btn.innerHTML = FILTER_ICON + (active > 0 ? (" Filters (" + active + ")") : " Filters");
}}

function applyFilters(resetPage = true) {{
  if (resetPage) {{
    state.visibleLimit = INITIAL_PAGE_SIZE;
    state.highlightedKey = "";
  }}
  saveFilterPrefs();
  updateMobileFilterBadge();

  const hintEl = document.getElementById("trade-match-hint");
  if (hintEl) {{
    const msg = state.trade && SPECIALTY_TRADE_HINTS[state.trade] ? SPECIALTY_TRADE_HINTS[state.trade] : "";
    hintEl.textContent = msg;
    hintEl.hidden = !msg;
  }}

  const parsed = parseNaturalQuery(state.q);
  const intentBar = document.getElementById("nl-intent-bar");
  const intentTxt = document.getElementById("nl-intent-text");
  if (intentBar && intentTxt) {{
    if (parsed.labels.length > 0) {{
      intentBar.hidden = false;
      intentTxt.textContent = "Smart filter matched: " + parsed.labels.join(" · ") + (parsed.residual.length ? (' · text "' + parsed.residual.join(" ") + '"') : "");
    }} else {{
      intentBar.hidden = true;
    }}
  }}
  document.querySelectorAll(".quick-query-btn").forEach(b => {{
    b.setAttribute("aria-pressed", state.q.trim().toLowerCase() === (b.dataset.query || "").toLowerCase() ? "true" : "false");
  }});

  render(RAW_PERMITS.filter(p => {{
    const effCity = state.city || parsed.city;
    const effTrade = state.trade || parsed.trade;
    if (state.counties.size > 0) {{
      if (!state.counties.has(p.county)) return false;
    }} else if (parsed.county) {{
      if (p.county !== parsed.county) return false;
    }}
    if (effCity && p.city !== effCity) return false;
    if (effTrade) {{
      const matchPool = Array.isArray(p.sub_trades) ? p.sub_trades : (p.tags || []);
      if (!matchPool.includes(effTrade)) return false;
    }}
    if ((state.ob || parsed.ob) && !p.owner_builder) return false;
    if ((state.gc || parsed.gc) && !p.has_gc_phone) return false;
    if ((state.greenlit || parsed.greenlit) && !p.greenlit) return false;
    if (parsed.minBudget > 0 && (p.valuation || 0) < parsed.minBudget) return false;
    if (parsed.minParcel > 0 && (p.assessed_value || 0) < parsed.minParcel) return false;
    if (parsed.zip && p.zip !== parsed.zip) return false;
    if (state.savedOnly && !isSavedOrWatched(p)) return false;
    if (parsed.residual.length) {{
      const priv = getPriv(p);
      const hayParts = [p.county, p.city, p.zip, p.masked_street, p.masked_title, p.masked_summary, p.nice_tags, p.status];
      if (priv) hayParts.push(priv.address, priv.title, priv.owner_name, priv.contractor, priv.summary);
      const hay = hayParts.join(" ").toLowerCase();
      for (const tok of parsed.residual) {{
        if (!hay.includes(tok)) return false;
      }}
    }}
    return true;
  }}));
}}

function requestNearMe() {{
  const btn = document.getElementById("btn-near-me");
  if (state.userCoords) {{
    state.userCoords = null;
    if (state.sort === "nearest") {{
      state.sort = "bidscore";
      document.getElementById("f-sort").value = "bidscore";
    }}
    btn.setAttribute("aria-pressed", "false");
    btn.innerHTML = LOC_ICON + " Near me";
    applyFilters(false);
    announce("Location sorting cleared.");
    return;
  }}
  if (!navigator.geolocation) {{
    announce("Location is not available in this browser.");
    return;
  }}
  btn.textContent = "Locating...";
  navigator.geolocation.getCurrentPosition(
    pos => {{
      state.userCoords = {{ lat: pos.coords.latitude, lon: pos.coords.longitude }};
      state.sort = "nearest";
      document.getElementById("f-sort").value = "nearest";
      btn.setAttribute("aria-pressed", "true");
      btn.innerHTML = LOC_ICON + " Near me &#10003;";
      applyFilters(false);
      announce("Sorted permits by distance from your location.");
    }},
    () => {{
      btn.setAttribute("aria-pressed", "false");
      btn.innerHTML = LOC_ICON + " Near me";
      announce("Could not read location; use the Area filter or ZIP search instead.");
    }},
    {{ timeout: 8000 }}
  );
}}

document.getElementById("hero-unlock-form").addEventListener("submit", e => {{
  e.preventDefault();
  state.followTarget = "";
  state.followKey = "";
  handleNewsletterUnlock(
    document.getElementById("hero-email").value,
    document.getElementById("hero-trade").value,
    document.getElementById("hero-areas").value,
    document.getElementById("hero-signup-status"),
    document.getElementById("hero-submit-btn")
  );
}});
document.getElementById("modal-unlock-form").addEventListener("submit", e => {{
  e.preventDefault();
  handleNewsletterUnlock(
    document.getElementById("modal-email").value,
    document.getElementById("modal-trade").value,
    document.getElementById("modal-areas").value,
    document.getElementById("modal-signup-status"),
    document.getElementById("modal-unlock-submit")
  );
}});
document.getElementById("nav-unlock-btn").addEventListener("click", () => {{
  if (memberEmail) {{
    document.getElementById("jobs").scrollIntoView({{ behavior: "smooth" }});
  }} else {{
    openUnlockModal("", "");
  }}
}});
document.getElementById("hero-switch-btn").addEventListener("click", () => {{
  memberEmail = "";
  privCache.clear();
  try {{ localStorage.removeItem("bf_member_email"); }} catch (_e) {{}}
  syncUnlockUI();
  applyFilters(false);
  announce("Permit records locked.");
}});
document.getElementById("btn-near-me").addEventListener("click", requestNearMe);
document.querySelectorAll(".js-open-unlock").forEach(btn => btn.addEventListener("click", () => openUnlockModal("", "")));
document.getElementById("unlock-close").addEventListener("click", () => document.getElementById("unlock-modal").close());
document.getElementById("pc-sender-name").addEventListener("input", renderPostcardPreview);
document.getElementById("pc-sender-contact").addEventListener("input", renderPostcardPreview);
document.getElementById("pc-close").addEventListener("click", () => document.getElementById("postcard-modal").close());
document.getElementById("pc-cancel").addEventListener("click", () => document.getElementById("postcard-modal").close());
document.getElementById("pc-print").addEventListener("click", () => window.print());

const mobileFilterBtn = document.getElementById("mobile-filter-toggle");
const filterDockEl = document.getElementById("filter-dock");
if (mobileFilterBtn && filterDockEl) {{
  mobileFilterBtn.addEventListener("click", () => {{
    const collapsed = filterDockEl.getAttribute("data-mobile-collapsed") !== "false";
    filterDockEl.setAttribute("data-mobile-collapsed", collapsed ? "false" : "true");
    mobileFilterBtn.setAttribute("aria-expanded", collapsed ? "true" : "false");
  }});
}}
const mobileMapBtn = document.getElementById("mobile-map-toggle");
const mapColEl = document.getElementById("map-column");
if (mobileMapBtn && mapColEl) {{
  mobileMapBtn.addEventListener("click", () => {{
    const collapsed = mapColEl.getAttribute("data-mobile-collapsed") !== "false";
    mapColEl.setAttribute("data-mobile-collapsed", collapsed ? "false" : "true");
    mobileMapBtn.setAttribute("aria-expanded", collapsed ? "true" : "false");
    mobileMapBtn.innerHTML = MAP_ICON + (collapsed ? " Hide map" : " Show map");
    if (collapsed) {{
      setTimeout(() => {{
        updateMap(CURRENT);
        if (leafletMap) leafletMap.invalidateSize();
      }}, 50);
    }}
  }});
}}

document.getElementById("toggle-map-btn").addEventListener("click", e => {{
  const mapEl = document.getElementById("permit-map");
  const splitEl = document.querySelector(".workspace-split");
  const hiding = !mapEl.hidden;
  mapEl.hidden = hiding;
  if (splitEl) splitEl.classList.toggle("map-hidden", hiding);
  e.currentTarget.setAttribute("aria-expanded", hiding ? "false" : "true");
  e.currentTarget.textContent = hiding ? "Show map" : "Hide map";
  if (!hiding && leafletMap) setTimeout(() => leafletMap.invalidateSize(), 60);
}});

document.getElementById("btn-load-more").addEventListener("click", () => {{
  state.visibleLimit += LOAD_MORE_STEP;
  render(CURRENT);
}});
document.getElementById("btn-show-all").addEventListener("click", () => {{
  state.visibleLimit = CURRENT.length;
  render(CURRENT);
}});

function syncCountyAllBtn() {{
  const btn = document.getElementById("county-all-btn");
  if (btn) btn.setAttribute("aria-pressed", state.counties.size === 0 ? "true" : "false");
}}
const countyAllBtn = document.getElementById("county-all-btn");
if (countyAllBtn) {{
  countyAllBtn.addEventListener("click", () => {{
    state.counties.clear();
    document.querySelectorAll("input[name='county-filter']").forEach(chk => {{ chk.checked = false; }});
    syncCountyAllBtn();
    renderCityTrack();
    applyFilters(true);
    announce("Showing all counties.");
  }});
}}
document.querySelectorAll("input[name='county-filter']").forEach(chk => {{
  chk.addEventListener("change", () => {{
    if (chk.checked) state.counties.add(chk.value);
    else state.counties.delete(chk.value);
    syncCountyAllBtn();
    renderCityTrack();
    applyFilters(true);
    const chosen = Array.from(state.counties);
    announce(chosen.length ? ("Filtered to " + chosen.join(" and ") + " County.") : "Showing all counties.");
  }});
}});
document.querySelectorAll("input[name='trade-start']").forEach(radio => {{
  radio.addEventListener("change", () => {{
    if (radio.checked) {{
      state.trade = radio.value;
      applyFilters(true);
    }}
  }});
}});
document.querySelectorAll("input[name='area-filter']").forEach(radio => {{
  radio.addEventListener("change", () => {{
    if (radio.checked) {{
      state.city = radio.value;
      applyFilters(true);
    }}
  }});
}});
document.getElementById("chk-ob").addEventListener("change", e => {{ state.ob = e.currentTarget.checked; applyFilters(true); }});
document.getElementById("chk-gc").addEventListener("change", e => {{ state.gc = e.currentTarget.checked; applyFilters(true); }});
document.getElementById("chk-greenlit").addEventListener("change", e => {{ state.greenlit = e.currentTarget.checked; applyFilters(true); }});
document.getElementById("chk-saved").addEventListener("change", e => {{ state.savedOnly = e.currentTarget.checked; applyFilters(true); }});
document.getElementById("f-search").addEventListener("input", e => {{ state.q = e.target.value; applyFilters(true); }});
document.getElementById("nl-intent-clear").addEventListener("click", () => {{
  state.q = "";
  document.getElementById("f-search").value = "";
  applyFilters(true);
  announce("Search filter cleared.");
}});
document.querySelectorAll(".quick-query-btn").forEach(btn => {{
  btn.addEventListener("click", () => {{
    const q = btn.dataset.query || "";
    const active = state.q.trim().toLowerCase() === q.toLowerCase();
    state.q = active ? "" : q;
    document.getElementById("f-search").value = state.q;
    applyFilters(true);
    announce(active ? "Quick view cleared." : ("Applied quick view: " + btn.textContent.trim() + "."));
  }});
}});
document.getElementById("f-sort").addEventListener("change", e => {{
  if (e.target.value === "nearest" && !state.userCoords) {{
    requestNearMe();
    return;
  }}
  state.sort = e.target.value;
  applyFilters(false);
}});
document.getElementById("f-reset").addEventListener("click", () => {{
  state.counties.clear(); state.city = ""; state.trade = ""; state.ob = false; state.gc = false; state.greenlit = false; state.savedOnly = false;
  state.sort = "bidscore"; state.q = ""; state.visibleLimit = INITIAL_PAGE_SIZE; state.highlightedKey = ""; state.userCoords = null;
  document.querySelectorAll("input[name='county-filter']").forEach(chk => {{ chk.checked = false; }});
  syncCountyAllBtn();
  renderCityTrack();
  const allTrade = document.querySelector("input[name='trade-start'][value='']");
  if (allTrade) allTrade.checked = true;
  const allArea = document.querySelector("input[name='area-filter'][value='']");
  if (allArea) allArea.checked = true;
  document.getElementById("chk-ob").checked = false;
  document.getElementById("chk-gc").checked = false;
  document.getElementById("chk-greenlit").checked = false;
  document.getElementById("chk-saved").checked = false;
  document.getElementById("f-search").value = "";
  document.getElementById("f-sort").value = "bidscore";
  const nearBtn = document.getElementById("btn-near-me");
  if (nearBtn) {{ nearBtn.setAttribute("aria-pressed", "false"); nearBtn.innerHTML = LOC_ICON + " Near me"; }}
  applyFilters(true);
  announce("Filters reset.");
}});

loadFilterPrefs();
document.querySelectorAll("input[name='county-filter']").forEach(chk => {{
  if (state.counties.has(chk.value)) chk.checked = true;
}});
if (state.trade) {{
  const tr = document.querySelector("input[name='trade-start'][value='" + state.trade + "']");
  if (tr) tr.checked = true;
}}
if (state.sort) {{
  const sel = document.getElementById("f-sort");
  if (sel) sel.value = state.sort;
}}
syncUnlockUI();
syncCountyAllBtn();
renderCityTrack();
applyFilters(false);
window.addEventListener("load", () => {{
  const mc = document.getElementById("map-column");
  if (!(window.innerWidth < 860 && mc && mc.getAttribute("data-mobile-collapsed") === "true")) {{
    updateMap(CURRENT);
  }}
}});
</script>
</body>
</html>
"""


def _compute_market_stats(permits: list[dict], heading: str) -> dict:
    vals = sorted(float(p.get("valuation") or 0) for p in permits if float(p.get("valuation") or 0) > 0)
    assessed = sorted(float(p.get("assessed_value") or 0) for p in permits if float(p.get("assessed_value") or 0) > 0)
    total_val = sum(vals)
    med_val = median(vals) if vals else 0.0
    avg_assessed = (sum(assessed) / len(assessed)) if assessed else 0.0
    ob_count = sum(1 for p in permits if p.get("owner_builder"))
    gc_count = sum(1 for p in permits if p.get("gc_phone"))
    ob_pct = round((ob_count / len(permits)) * 100) if permits else 0
    zips = [z for z, _ in Counter(str(p.get("zip") or "") for p in permits if len(str(p.get("zip") or "")) == 5).most_common(3)]
    stages = [s for s, _ in Counter(str(p.get("status") or "") for p in permits if p.get("status")).most_common(2)]
    trades = [
        TRADE_PLAIN_LABELS.get(t, t)
        for t, _ in Counter(
            t for p in permits for t in (p.get("tags") or [])
            if t not in ("high_value", "mid_value", "general", "owner_builder", "investor_owner")
        ).most_common(3)
    ]

    n_permits = len(permits)
    p_word = "permit" if n_permits == 1 else "permits"
    val_word = "filing" if len(vals) == 1 else "filings"
    ob_phrase = (
        f"{ob_count} {'filing is a' if ob_count == 1 else 'filings are'} residential owner-builder "
        f"{'permit' if ob_count == 1 else 'permits'} with no general contractor listed"
    )
    zip_phrase = f" Most filings are concentrated in ZIP codes {', '.join(zips)}." if len(zips) > 1 else (f" Active filing is in ZIP code {zips[0]}." if zips else "")
    trade_phrase = f" Top active scopes include {', '.join(trades)}." if trades else ""
    stage_phrase = f" Common permit stages right now are {' and '.join(stages)}." if stages else ""
    val_phrase = (
        f"Median listed project budget is ${med_val:,.0f} across {len(vals)} {val_word} with published valuations."
        if vals
        else "Project valuation is omitted on the source portal for these filings, so BidScore weights builder access, stage, and county assessed parcel value."
    )
    parcel_phrase = f" Average county assessed parcel value is ${avg_assessed:,.0f}." if avg_assessed > 0 else ""

    brief = (
        f"BuildFilings currently indexes {n_permits} active {p_word} for {heading}. "
        f"{val_phrase}{parcel_phrase} {ob_phrase} ({ob_pct}%), "
        f"and {gc_count} {'is' if gc_count == 1 else 'are'} matched to active Washington L&I business phone numbers.{zip_phrase}{trade_phrase}{stage_phrase}"
    )
    sample_phrase = "Open the live sample directly on this page" if n_permits == 1 else "Open two live samples directly on this page"

    faqs = [
        (
            f"How many active filings are listed under {heading}?",
            f"There {'is' if n_permits == 1 else 'are'} currently {n_permits} active {p_word} indexed for {heading}"
            + (f", totaling ${total_val:,.0f} in listed project value." if total_val > 0 else ".")
            + f" {ob_count} {'is a' if ob_count == 1 else 'are'} residential owner-builder {'filing' if ob_count == 1 else 'filings'} and {gc_count} {'has' if gc_count == 1 else 'have'} matched WA L&I business contractor phones.",
        ),
        (
            f"What property values and budgets are typical for {heading}?",
            (f"The median listed project budget is ${med_val:,.0f}" if vals else "Many municipal filings omit raw budget estimates")
            + (f", on parcels with an average county tax assessment of ${avg_assessed:,.0f}." if avg_assessed > 0 else ".")
            + (f" Active ZIP codes right now include {', '.join(zips)}." if zips else ""),
        ),
        (
            f"How do local trade contractors reach decision-makers on {heading}?",
            f"{sample_phrase} or join BuildFilings Weekly free to unlock exact street numbers, "
            "county tax mailing addresses for 4x6 postcards, and active WA L&I business phone numbers. "
            "Always confirm permit status with the issuing jurisdiction and verify TCPA/DNC compliance before outreach.",
        ),
    ]
    return {
        "total_val": total_val,
        "med_val": med_val,
        "avg_assessed": avg_assessed,
        "ob_count": ob_count,
        "gc_count": gc_count,
        "brief": brief,
        "faqs": faqs,
    }


def _render_subpage(
    *,
    title: str,
    description: str,
    heading: str,
    city_label: str,
    city_href: str,
    permits: list[dict],
    dossier_map: dict[str, str],
    base_url: str,
    canonical_file: str,
    nav_links: list[tuple[str, str]],
    cta_url: str = "",
    contact_email: str = "",
) -> str:
    stats = _compute_market_stats(permits, heading)
    canonical = f"{base_url.rstrip('/')}/{canonical_file}"
    breadcrumbs = [
        {"@type": "ListItem", "position": 1, "name": "Puget Sound Permits", "item": f"{base_url.rstrip('/')}/index.html"},
    ]
    bc_html = ['<a href="index.html">Puget Sound Permits</a>']
    if city_href and city_href != canonical_file:
        breadcrumbs.append({"@type": "ListItem", "position": 2, "name": f"{city_label} Permits", "item": f"{base_url.rstrip('/')}/{city_href}"})
        bc_html.append(f'<a href="{html.escape(city_href)}">{html.escape(city_label)}</a>')
    breadcrumbs.append({"@type": "ListItem", "position": len(breadcrumbs) + 1, "name": heading, "item": canonical})
    bc_html.append(f"<span>{html.escape(heading)}</span>")

    json_ld = json.dumps({
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "CollectionPage", "name": title, "description": description, "url": canonical, "numberOfItems": len(permits)},
            {
                "@type": "Dataset",
                "name": f"{heading} Dataset | BuildFilings",
                "description": stats["brief"],
                "url": canonical,
                "spatialCoverage": f"{city_label}, Washington",
                "creator": {"@type": "Organization", "name": "BuildFilings", "url": f"{base_url.rstrip('/')}/index.html"},
                "variableMeasured": [
                    "BidScore (0-100)",
                    "Estimated Construction Valuation",
                    "County Assessed Parcel Value",
                    "Owner-Builder Indicator",
                ],
                "distribution": [
                    {"@type": "DataDownload", "encodingFormat": "application/json", "contentUrl": f"{base_url.rstrip('/')}/permits-index.json"},
                ],
            },
            {"@type": "BreadcrumbList", "itemListElement": breadcrumbs},
            {
                "@type": "FAQPage",
                "mainEntity": [
                    {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
                    for q, a in stats["faqs"]
                ],
            },
        ],
    })

    sample_ids = _pick_sample_ids(permits, count=2)
    ordered = sorted(
        permits,
        key=lambda p: (
            0 if str(p.get("id") or "") in sample_ids else 1,
            -int(p.get("lead_score") or 0),
            -float(p.get("valuation") or 0),
        ),
    )
    cards = [
        _job_card_html(
            p,
            locked=(str(p.get("id") or "") not in sample_ids),
            is_sample=(str(p.get("id") or "") in sample_ids),
            unlock_href="index.html#unlock",
            dossier_href=dossier_map.get(str(p.get("id") or ""), ""),
        )
        for p in ordered[:16]
    ]
    related = "".join(
        f'<a class="browse-chip" href="{html.escape(href)}">{html.escape(label)}</a>'
        for href, label in nav_links[:18]
    )
    faq_html = "".join(
        f'<div class="faq-item"><h3>{html.escape(q)}</h3><p>{html.escape(a)}</p></div>'
        for q, a in stats["faqs"]
    )
    med_str = f"${stats['med_val']:,.0f}" if stats["med_val"] > 0 else "Unlisted"
    avg_parcel_str = f"${stats['avg_assessed']:,.0f}" if stats["avg_assessed"] > 0 else "Unlisted"

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(description)}">
<link rel="canonical" href="{html.escape(canonical)}">
{_og_meta(title, description, canonical)}
{FONT_HEAD}
<script type="application/ld+json">{json_ld}</script>
<style>{SHARED_CSS}</style>
</head>
<body>
{_header_html(is_index=False)}
<main id="main-content" tabindex="-1">
  <div class="wrap narrow">
    <nav class="breadcrumb" aria-label="Breadcrumb">
      {' <span aria-hidden="true">/</span> '.join(bc_html)}
    </nav>
    <div class="masthead">
      <h1>{html.escape(heading)}</h1>
      <p class="masthead-sub">{html.escape(stats['brief'])}</p>
      <div style="display:flex;gap:10px;flex-wrap:wrap;">
        <a class="btn sm" href="index.html#unlock">{LOCK_SVG} Unlock full addresses &amp; phones</a>
        <a class="btn secondary sm" href="index.html#jobs">Open interactive map &amp; filter</a>
      </div>
      <div class="market-strip">
        <div class="market-stat"><strong>{len(permits)}</strong>Active permits</div>
        <div class="market-stat"><strong>{med_str}</strong>Median job budget</div>
        <div class="market-stat"><strong>{avg_parcel_str}</strong>Avg. parcel value</div>
        <div class="market-stat"><strong>{stats['ob_count']} / {stats['gc_count']}</strong>Owner-builder / GC phones</div>
      </div>
    </div>

    <h2 class="visually-hidden">Active permits</h2>
    <div class="jobs-grid">
      {"".join(cards) if cards else '<div class="job-card">No active permits matched this area right now.</div>'}
    </div>

    <section class="faq-band" aria-labelledby="faq-heading">
      <h2 class="section-title" id="faq-heading">Local permit questions</h2>
      <div class="faq-list">{faq_html}</div>
    </section>

    <section aria-labelledby="other-areas-heading" style="margin-top:36px;">
      <h2 class="section-title" id="other-areas-heading">Other Puget Sound areas &amp; trades</h2>
      <div class="browse-links">{related}<a class="browse-chip" href="builders.html">Active WA Builders</a></div>
    </section>
  </div>
</main>
{_footer_html(contact_email)}
<div id="bf-announcer" class="visually-hidden" aria-live="polite"></div>
<script>
document.querySelectorAll(".copy-script-btn").forEach(function (btn) {{
  btn.addEventListener("click", function () {{
    var txt = btn.getAttribute("data-script") || "";
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(txt);
    var prev = btn.innerHTML;
    btn.textContent = "Copied Intro Script";
    var ann = document.getElementById("bf-announcer");
    if (ann) ann.textContent = "Intro script copied to clipboard.";
    setTimeout(function () {{ btn.innerHTML = prev; }}, 1800);
  }});
}});
</script>
</body>
</html>
"""


def _collect_business_builders(permits: list[dict]) -> list[dict]:
    grouped: dict[str, list[dict]] = defaultdict(list)
    display_name: dict[str, str] = {}
    for p in permits:
        if p.get("owner_builder"):
            continue
        raw_gc = str(p.get("contractor") or "").strip()
        clean_gc = filter_business_entity_name(raw_gc)
        if not clean_gc or not is_business_entity(clean_gc):
            continue
        slug = _slug(clean_gc)
        if len(slug) < 3:
            continue
        grouped[slug].append(p)
        if slug not in display_name or len(clean_gc) > len(display_name[slug]):
            display_name[slug] = clean_gc

    builders = []
    for slug, rows in grouped.items():
        cities = sorted({str(r.get("city") or "").strip() for r in rows if r.get("city")})
        lic = next((str(r.get("gc_license") or "").strip() for r in rows if r.get("gc_license")), "")
        has_phone = any(r.get("gc_phone") for r in rows)
        total_val = sum(float(r.get("valuation") or 0) for r in rows)
        max_score = max(int(r.get("lead_score") or 0) for r in rows)
        builders.append({
            "slug": slug,
            "file": f"builder-{slug}.html",
            "name": display_name[slug],
            "cities": cities,
            "license": lic,
            "has_phone": has_phone,
            "total_val": total_val,
            "max_score": max_score,
            "permits": sorted(rows, key=lambda r: (-int(r.get("lead_score") or 0), -float(r.get("valuation") or 0))),
        })
    builders.sort(key=lambda b: (-len(b["permits"]), -int(b["has_phone"]), -b["max_score"], b["name"]))
    return builders


def _render_builders_hub(builders: list[dict], base_url: str, contact_email: str) -> str:
    title = "Active Western Washington General Contractors & Builders | BuildFilings"
    description = (
        f"Directory of {len(builders)} active Washington business builders and contractors currently pulling building permits "
        "across King, Snohomish, Pierce, Kitsap, and Clark Counties."
    )
    canonical = f"{base_url.rstrip('/')}/builders.html"
    json_ld = json.dumps({
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "CollectionPage", "name": title, "description": description, "url": canonical, "numberOfItems": len(builders)},
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "Puget Sound Permits", "item": f"{base_url.rstrip('/')}/index.html"},
                    {"@type": "ListItem", "position": 2, "name": "Active WA Builders", "item": canonical},
                ],
            },
        ],
    })
    cards = []
    for b in builders:
        cities = html.escape(", ".join(b["cities"]) or "Puget Sound")
        lic_line = f'WA L&amp;I #{html.escape(b["license"])}' if b["license"] else "Public municipal filing"
        phone_line = "Active WA L&amp;I phone on file" if b["has_phone"] else "Check city permit record"
        val_line = f" &middot; ${b['total_val']:,.0f} listed" if b["total_val"] > 0 else ""
        cards.append(
            f'<article class="builder-card">'
            f'<h3><a class="builder-link" href="{html.escape(b["file"])}">{html.escape(b["name"])}</a></h3>'
            f'<div class="builder-meta tabular">{len(b["permits"])} active {"permit" if len(b["permits"]) == 1 else "permits"}{val_line} &middot; {cities}</div>'
            f'<div class="builder-meta">{lic_line} &middot; {phone_line}</div>'
            f'</article>'
        )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(description)}">
<link rel="canonical" href="{html.escape(canonical)}">
{_og_meta(title, description, canonical)}
{FONT_HEAD}
<script type="application/ld+json">{json_ld}</script>
<style>{SHARED_CSS}</style>
</head>
<body>
{_header_html(is_index=False, active="builders")}
<main id="main-content" tabindex="-1">
  <div class="wrap narrow">
    <nav class="breadcrumb" aria-label="Breadcrumb">
      <a href="index.html">All permits</a>
      <span aria-hidden="true">/</span>
      <span>Active WA Builders</span>
    </nav>
    <div class="masthead">
      <h1>Active Western Washington business builders</h1>
      <p class="masthead-sub">
        Public business entities currently pulling building permits across King, Snohomish, Pierce, Kitsap, and Clark Counties. Private homeowner names and individual principals are excluded; active WA L&amp;I business phones unlock free on the main board.
      </p>
      <a class="btn sm" href="index.html#unlock">{LOCK_SVG} Unlock WA L&amp;I business phones</a>
    </div>
    <h2 class="visually-hidden">Active Washington builders</h2>
    <div class="builder-grid">
      {"".join(cards) if cards else '<div class="job-card">No active business contractor entities matched this run.</div>'}
    </div>
  </div>
</main>
{_footer_html(contact_email)}
</body>
</html>
"""


def _render_builder_detail(b: dict, dossier_map: dict[str, str], base_url: str, contact_email: str) -> str:
    name = b["name"]
    cities = ", ".join(b["cities"]) or "Puget Sound"
    title = f"{name} Active Building Permits ({cities}) | BuildFilings"
    description = (
        f"{name} currently has {len(b['permits'])} active building "
        f"{'permit' if len(b['permits']) == 1 else 'permits'} indexed in {cities}."
    )
    canonical = f"{base_url.rstrip('/')}/{b['file']}"
    json_ld = json.dumps({
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "ProfilePage", "name": title, "description": description, "url": canonical},
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "Puget Sound Permits", "item": f"{base_url.rstrip('/')}/index.html"},
                    {"@type": "ListItem", "position": 2, "name": "Active WA Builders", "item": f"{base_url.rstrip('/')}/builders.html"},
                    {"@type": "ListItem", "position": 3, "name": name, "item": canonical},
                ],
            },
        ],
    })
    cards = "".join(
        _job_card_html(
            p,
            locked=True,
            is_sample=False,
            unlock_href="index.html#unlock",
            dossier_href=dossier_map.get(str(p.get("id") or ""), ""),
        )
        for p in b["permits"][:12]
    )
    lic_txt = f"WA L&I License #{b['license']}" if b["license"] else "Listed on public city permit records"
    val_txt = f"${b['total_val']:,.0f}" if b["total_val"] > 0 else "Unlisted"
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(description)}">
<link rel="canonical" href="{html.escape(canonical)}">
{_og_meta(title, description, canonical)}
{FONT_HEAD}
<script type="application/ld+json">{json_ld}</script>
<style>{SHARED_CSS}</style>
</head>
<body>
{_header_html(is_index=False)}
<main id="main-content" tabindex="-1">
  <div class="wrap narrow">
    <nav class="breadcrumb" aria-label="Breadcrumb">
      <a href="index.html">Puget Sound Permits</a>
      <span aria-hidden="true">/</span>
      <a href="builders.html">Active WA Builders</a>
      <span aria-hidden="true">/</span>
      <span>{html.escape(name)}</span>
    </nav>
    <div class="masthead">
      <h1>{html.escape(name)}</h1>
      <p class="masthead-sub">
        Public business contractor profile compiled from municipal permit feeds and active WA L&amp;I business registrations. Subcontractors can watch this builder on the main map to catch new filings early.
      </p>
      <div style="display:flex;gap:10px;flex-wrap:wrap;">
        <a class="btn sm" href="index.html#unlock">{LOCK_SVG} Unlock WA L&amp;I phone &amp; full addresses</a>
        <a class="btn secondary sm" href="builders.html">All active builders</a>
      </div>
      <div class="market-strip">
        <div class="market-stat"><strong>{len(b['permits'])}</strong>Active permits</div>
        <div class="market-stat"><strong>{html.escape(cities)}</strong>Active jurisdictions</div>
        <div class="market-stat"><strong>{val_txt}</strong>Listed project value</div>
        <div class="market-stat"><strong>{html.escape(lic_txt)}</strong>Registration</div>
      </div>
    </div>
    <h2 class="visually-hidden">Active permits for {html.escape(name)}</h2>
    <div class="jobs-grid">{cards}</div>
    <p class="dnc-note" style="margin-top:16px;">Business records come from public municipal portals and active Washington State L&amp;I registrations. Phone numbers are not DNC-scrubbed; manual B2B inquiries only. Business owners may request removal via the footer link.</p>
  </div>
</main>
{_footer_html(contact_email)}
</body>
</html>
"""


def _render_llms_txt(
    *,
    permits: list[dict],
    county_pages: list[tuple[str, str, list[dict]]],
    city_pages: list[tuple[str, str, list[dict]]],
    builders: list[dict],
    dossier_entries: list[tuple[str, str, str]],
    base_url: str,
) -> str:
    root = base_url.rstrip("/")
    ob_count = sum(1 for p in permits if p.get("owner_builder"))
    gc_count = sum(1 for p in permits if p.get("gc_phone"))
    total_val = sum(float(p.get("valuation") or 0) for p in permits)
    lines = [
        "# BuildFilings",
        "",
        "> Western Washington building permit map and lead index combining 10 official municipal and county feeds "
        "across King, Snohomish, Pierce, Kitsap, and Clark Counties (Seattle, Seattle Land Use, Bellevue, Kirkland, "
        "Kent, Tacoma, Pierce County, Snohomish County, Kitsap County, and Clark County) with official county assessor "
        "parcel valuations and active Washington State L&I business contractor registrations.",
        "",
        "## Live Coverage",
        f"- Active permits indexed: {len(permits)}",
        f"- Washington counties covered: {', '.join(lbl for _f, lbl, _r in county_pages) or 'King, Snohomish, Pierce, Kitsap, Clark'}",
        f"- Combined listed project value: ${total_val:,.0f}",
        f"- Owner-builder filings (no GC listed): {ob_count}",
        f"- Active WA L&I business phones matched: {gc_count}",
        f"- Interactive cross-county map & live filter: {root}/index.html",
        "",
        "## BidScore (0-100) Ranking",
        "- Reachable builder / decision-maker access (up to 28 pts): prioritizes active WA L&I business phones and verified residential owner-builders.",
        "- Multi-trade build scope (up to 22 pts): prioritizes new homes, ADUs, commercial build-outs, and major remodels that hire multiple sub trades.",
        "- Published construction budget (up to 22 pts): prioritizes $75k to $1.8M funded construction projects and strips public agencies and non-biddable noise.",
        "- Stage, filing freshness, and county assessed parcel value (up to 28 pts): prioritizes pre-issue filings and fresh submissions across King, Snohomish, Pierce, Kitsap, and Clark Counties.",
        f"- Full methodology & data sources: {root}/about.html",
        "",
        "## County Permit Feeds",
    ]
    for fname, county_lbl, rows in county_pages:
        unit = "permit" if len(rows) == 1 else "permits"
        lines.append(f"- [{county_lbl} Building Permits]({root}/{fname}): {len(rows)} active {unit}")
    lines.extend(["", "## City Permit Feeds"])
    for fname, city, rows in city_pages:
        unit = "permit" if len(rows) == 1 else "permits"
        lines.append(f"- [{city} Building Permits]({root}/{fname}): {len(rows)} active {unit}")
    lines.extend([
        "",
        "## Active WA Business Builders",
        f"- [Active WA Builders Directory]({root}/builders.html): {len(builders)} public business entities",
    ])
    for b in builders[:12]:
        b_unit = "permit" if len(b["permits"]) == 1 else "permits"
        lines.append(f"- [{b['name']}]({root}/{b['file']}): {len(b['permits'])} active {b_unit} ({', '.join(b['cities'])})")
    if dossier_entries:
        lines.extend(["", "## Featured Job Dossiers"])
        for fname, label, meta in dossier_entries[:15]:
            lines.append(f"- [{label}]({root}/{fname}): {meta}")
    lines.extend([
        "",
        "## Machine-Readable Feeds",
        f"- [Full Markdown Market Brief (llms-full.txt)]({root}/llms-full.txt): Complete city stats, trade mix, builders, and top 30 masked job dossiers",
        f"- [Public JSON Permit Index (permits-index.json)]({root}/permits-index.json): Privacy-shielded BidScore dataset across all indexed Puget Sound filings",
        "",
        "## Compliance & Policies",
        f"- [Terms of Service]({root}/terms.html): Public records notice, TCPA/DNC compliance, RCW 42.56.070",
        f"- [Privacy Policy]({root}/privacy.html): Personal homeowner and individual principal names omitted; listing removal instructions",
        f"- [XML Sitemap]({root}/sitemap.xml)",
    ])
    return "\n".join(lines) + "\n"


def _render_llms_full_txt(
    *,
    permits: list[dict],
    county_pages: list[tuple[str, str, list[dict]]],
    city_pages: list[tuple[str, str, list[dict]]],
    builders: list[dict],
    dossier_permits: list[dict],
    dossier_map: dict[str, str],
    base_url: str,
) -> str:
    """Comprehensive privacy-shielded Markdown brief for AI search engines and RAG pipelines."""
    root = base_url.rstrip("/")
    ob_count = sum(1 for p in permits if p.get("owner_builder"))
    gc_count = sum(1 for p in permits if p.get("gc_phone"))
    total_val = sum(float(p.get("valuation") or 0) for p in permits)
    vals = sorted(float(p.get("valuation") or 0) for p in permits if float(p.get("valuation") or 0) > 0)
    med_val = median(vals) if vals else 0.0
    assessed = [float(p.get("assessed_value") or 0) for p in permits if float(p.get("assessed_value") or 0) > 0]
    avg_parcel = (sum(assessed) / len(assessed)) if assessed else 0.0

    lines = [
        "# BuildFilings: Western Washington Building Permit Market Brief",
        "",
        "> Machine-readable overview of active building and land-use permits across King, Snohomish, Pierce, Kitsap, "
        "and Clark Counties, Washington. Synthesizes 10 official municipal and county portals with official county "
        "assessor parcel records and active Washington State L&I business registrations. Locked street numbers, "
        "phone numbers, and personal homeowner names are intentionally excluded from this public brief.",
        "",
        "## Aggregate Market Snapshot",
        f"- Active permits indexed: {len(permits)}",
        f"- Counties indexed: {', '.join(lbl for _f, lbl, _r in county_pages) or 'King, Snohomish, Pierce, Kitsap, Clark'}",
        f"- Combined listed construction value: ${total_val:,.0f}",
        f"- Median listed job budget (where published): ${med_val:,.0f}",
        f"- Average county assessed parcel value: ${avg_parcel:,.0f}",
        f"- Owner-builder filings (no GC listed): {ob_count}",
        f"- Active WA L&I business phones matched: {gc_count}",
        f"- Interactive cross-county map & natural-language filter: {root}/index.html",
        f"- Structured JSON dataset: {root}/permits-index.json",
        "",
        "## County Breakdown",
    ]
    for fname, county_lbl, rows in county_pages:
        c_val = sum(float(r.get("valuation") or 0) for r in rows)
        c_ob = sum(1 for r in rows if r.get("owner_builder"))
        c_gc = sum(1 for r in rows if r.get("gc_phone"))
        unit = "permit" if len(rows) == 1 else "permits"
        lines.append(
            f"- **{county_lbl}** ({root}/{fname}): {len(rows)} active {unit}, ${c_val:,.0f} listed value, "
            f"{c_ob} owner-builder, {c_gc} WA L&I phones."
        )
    lines.extend(["", "## City Breakdown"])
    for fname, city, rows in city_pages:
        c_val = sum(float(r.get("valuation") or 0) for r in rows)
        c_ob = sum(1 for r in rows if r.get("owner_builder"))
        c_gc = sum(1 for r in rows if r.get("gc_phone"))
        unit = "permit" if len(rows) == 1 else "permits"
        lines.append(
            f"- **{city}** ({root}/{fname}): {len(rows)} active {unit}, ${c_val:,.0f} listed value, "
            f"{c_ob} owner-builder, {c_gc} WA L&I phones."
        )

    lines.extend(["", "## Trade Distribution"])
    trade_counts = Counter(
        t for p in permits for t in (p.get("tags") or [])
        if t in TRADE_PLAIN_LABELS and t not in ("high_value", "mid_value", "general")
    )
    for tkey, cnt in trade_counts.most_common(12):
        lines.append(f"- {TRADE_PLAIN_LABELS[tkey]}: {cnt} active filings")

    lines.extend(["", "## Active WA Business Builders (Public Entities Only)"])
    for b in builders[:20]:
        b_unit = "permit" if len(b["permits"]) == 1 else "permits"
        lic = f" (WA L&I #{b['license']})" if b["license"] else ""
        lines.append(
            f"- **{b['name']}**{lic}: {len(b['permits'])} active {b_unit} in {', '.join(b['cities'])} -> {root}/{b['file']}"
        )

    lines.extend(["", "## Top 30 Privacy-Shielded Job Dossiers"])
    for idx, p in enumerate(dossier_permits):
        pid = str(p.get("id") or f"P-{idx}")
        fname = dossier_map.get(pid, "")
        city = str(p.get("city") or "Puget Sound")
        zipcode = str(p.get("zip") or "")
        val = float(p.get("valuation") or 0)
        pv = float(p.get("assessed_value") or 0)
        val_txt = f"${val:,.0f}" if val > 0 else "Unlisted"
        pv_txt = f"${pv:,.0f}" if pv > 0 else "Unlisted"
        scope = _clean_summary_for_locked(p) or "Active municipal building permit filing."
        lines.extend([
            f"### {_mask_title(p)} ({city} {zipcode})".strip(),
            f"- BidScore: {int(p.get('lead_score') or 0)}/100 | Hiring Window: {_action_window(p)} | Stage: {p.get('status') or 'Active'}",
            f"- Budget: {val_txt} | County Parcel Value: {pv_txt} | Owner-Builder: {'Yes' if p.get('owner_builder') else 'No'} | WA L&I Phone Matched: {'Yes' if p.get('gc_phone') else 'No'}",
            f"- Scope: {scope}",
            f"- Dossier URL: {root}/{fname}",
            "",
        ])
    return "\n".join(lines).strip() + "\n"


def _render_permits_index_json(
    *,
    permits: list[dict],
    dossier_map: dict[str, str],
    base_url: str,
) -> str:
    """Strictly privacy-shielded public JSON feed of active Western Washington permits for AI agents and researchers."""
    root = base_url.rstrip("/")
    source_counts = Counter(str(p.get("source") or "").strip().lower() for p in permits if p.get("source"))
    city_counts = Counter(str(p.get("city") or "").strip() for p in permits if p.get("city"))
    county_counts = Counter(
        str(p.get("county") or infer_county(str(p.get("source") or ""), str(p.get("city") or ""))).strip()
        for p in permits
    )
    county_counts.pop("", None)
    records = []
    for idx, p in enumerate(permits):
        pid = str(p.get("id") or f"P-{idx}")
        fname = dossier_map.get(pid, "")
        cty = str(p.get("county") or infer_county(str(p.get("source") or ""), str(p.get("city") or ""))).strip()
        records.append({
            "bidscore": int(p.get("lead_score") or 0),
            "filed": str(p.get("filed") or ""),
            "county": cty,
            "city": str(p.get("city") or ""),
            "zip": str(p.get("zip") or ""),
            "masked_title": _mask_title(p),
            "masked_street": _street_name_only(str(p.get("address") or "")),
            "status": str(p.get("status") or "Active"),
            "action_window": _action_window(p),
            "valuation_usd": int(float(p.get("valuation") or 0)),
            "county_parcel_value_usd": int(float(p.get("assessed_value") or 0)),
            "lot_sqft": int(float(p.get("lot_sqft") or 0)),
            "owner_builder": bool(p.get("owner_builder")),
            "has_wa_li_business_phone": bool(p.get("gc_phone")),
            "trades": [TRADE_PLAIN_LABELS.get(t, t) for t in (p.get("tags") or []) if t not in ("high_value", "mid_value", "general")],
            "sub_trades": [TRADE_PLAIN_LABELS.get(t, t) for t in (p.get("sub_trades") or compute_sub_trades(p)) if t in TRADE_PLAIN_LABELS],
            "masked_scope": _clean_summary_for_locked(p),
            "dossier_url": f"{root}/{fname}" if fname else f"{root}/index.html",
        })
    payload = {
        "schema": "https://schema.org/Dataset",
        "name": "Western Washington Active Building Permits & BidScore Index",
        "publisher": "BuildFilings",
        "url": f"{root}/index.html",
        "privacy_notice": "Exact house numbers, business phone numbers, and private homeowner names are omitted from this public JSON index.",
        "summary": {
            "active_permits": len(permits),
            "total_listed_valuation_usd": int(sum(float(p.get("valuation") or 0) for p in permits)),
            "owner_builder_count": sum(1 for p in permits if p.get("owner_builder")),
            "wa_li_phone_matched_count": sum(1 for p in permits if p.get("gc_phone")),
            "by_county": dict(sorted(county_counts.items())),
            "by_city": dict(sorted(city_counts.items())),
            "by_source": dict(sorted(source_counts.items())),
        },
        "permits": records,
    }
    return json.dumps(payload, indent=2) + "\n"


def _render_legal_page(title: str, heading: str, body_html: str, contact_email: str) -> str:
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)} | BuildFilings</title>
<meta name="description" content="{html.escape(title)} for BuildFilings Puget Sound building permit index.">
{FONT_HEAD}
<style>{SHARED_CSS}</style>
</head>
<body>
{_header_html(is_index=False)}
<main id="main-content" tabindex="-1">
  <div class="wrap narrow">
    <h1 style="margin-bottom:18px;">{html.escape(heading)}</h1>
    <div class="legal-panel">{body_html}</div>
  </div>
</main>
{_footer_html(contact_email)}
</body>
</html>
"""


def ping_indexnow(base_url: str, urls: list[str], key: str) -> bool:
    key = (key or "").strip()
    if not key or not urls:
        return False
    host = urllib.parse.urlparse(base_url).netloc
    if not host:
        return False
    payload = json.dumps({
        "host": host,
        "key": key,
        "keyLocation": f"{base_url.rstrip('/')}/{key}.txt",
        "urlList": urls[:500],
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.indexnow.org/indexnow",
        data=payload,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return 200 <= resp.status < 300
    except Exception:  # noqa: BLE001
        return False


def build_seo_site(
    permits: list[dict],
    out_dir: Path,
    base_url: str = "https://t-wong.github.io/buildfilings",
    cta_url: str = "",
    indexnow_key: str = "",
    ping_search: bool = False,
    contact_email: str = "",
) -> list[Path]:
    """Generate split-screen index.html, per-permit dossier pages, city/trade/ZIP pages, WA builder directory, llms.txt, sitemap.xml, and robots.txt."""
    out_dir.mkdir(parents=True, exist_ok=True)
    contact = (contact_email or get_settings().admin_email or "").strip()

    legacy_csv = out_dir / "buildfilings_puget_sound.csv"
    if legacy_csv.exists():
        legacy_csv.unlink()

    sample_ids = _pick_sample_ids(permits, count=2)
    ranked_permits = sorted(
        permits,
        key=lambda p: (
            0 if str(p.get("id") or "") in sample_ids else 1,
            -int(p.get("lead_score") or 0),
            -float(p.get("valuation") or 0),
            -float(p.get("assessed_value") or 0),
        ),
    )

    # Pre-assign shareable dossier URLs for EVERY indexed permit (100% coverage across all 5 counties)
    dossier_permits = ranked_permits
    dossier_map: dict[str, str] = {}
    used_fnames: set[str] = set()
    for idx, p in enumerate(dossier_permits):
        pid = str(p.get("id") or f"P-{idx}")
        fname = _dossier_filename(p, idx)
        if fname in used_fnames:
            fname = fname.replace(".html", f"-{idx}.html")
        used_fnames.add(fname)
        dossier_map[pid] = fname

    builders = _collect_business_builders(permits)
    builder_href_by_slug = {b["slug"]: b["file"] for b in builders[:40]}

    by_county: dict[str, list[dict]] = defaultdict(list)
    by_city: dict[str, list[dict]] = defaultdict(list)
    by_city_zip: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for p in permits:
        cty = str(p.get("county") or infer_county(str(p.get("source") or ""), str(p.get("city") or ""))).strip()
        if cty:
            by_county[cty].append(p)
        city = (p.get("city") or p.get("source") or "").strip().title()
        if city:
            by_city[city].append(p)
            z = re.sub(r"\D", "", str(p.get("zip") or ""))[:5]
            if len(z) == 5:
                by_city_zip[(city, z)].append(p)

    pages_spec: list[tuple[str, str, str, str, str, str, list[dict]]] = []
    county_pages_for_llms: list[tuple[str, str, list[dict]]] = []
    city_pages_for_llms: list[tuple[str, str, list[dict]]] = []
    used_page_fnames: set[str] = set()

    ordered_counties = sorted(
        by_county.keys(),
        key=lambda c: (COUNTY_ORDER.index(c) if c in COUNTY_ORDER else 99, c),
    )
    for cty in ordered_counties:
        cty_permits = by_county[cty]
        cty_label = f"{cty} County"
        cty_fname = f"{_slug(cty)}-county-building-permits.html"
        used_page_fnames.add(cty_fname)
        county_pages_for_llms.append((cty_fname, cty_label, cty_permits))
        pages_spec.append(
            (
                cty_fname,
                f"{cty_label} WA Building Permits | BuildFilings",
                f"Active building permits in {cty_label}",
                cty_label,
                cty_fname,
                "county",
                cty_permits,
            )
        )

    is_full_site = len(permits) >= 15
    min_city_count = 2 if is_full_site else 1
    min_trade_count = 3 if is_full_site else 1
    min_zip_count = 3 if is_full_site else 2

    for city in sorted(by_city):
        city_permits = by_city[city]
        if len(city_permits) < min_city_count:
            continue
        city_fname = f"{_slug(city)}-building-permits.html"
        if city_fname not in used_page_fnames:
            used_page_fnames.add(city_fname)
            city_pages_for_llms.append((city_fname, city, city_permits))
            pages_spec.append(
                (
                    city_fname,
                    f"{city} WA Building Permits | BuildFilings",
                    f"Active building permits in {city}",
                    city,
                    city_fname,
                    "city",
                    city_permits,
                )
            )
        for trade_key, trade_label in SEO_TRADES:
            matched = [p for p in city_permits if trade_key in set(p.get("tags") or [])]
            if len(matched) >= min_trade_count:
                tfname = f"{_slug(city)}-{_slug(trade_key)}-permits.html"
                if tfname not in used_page_fnames:
                    used_page_fnames.add(tfname)
                    pages_spec.append(
                        (
                            tfname,
                            f"{city} {trade_label} Permits | BuildFilings",
                            f"{city}: {trade_label}",
                            city,
                            city_fname,
                            "trade",
                            matched,
                        )
                    )
    for (city, z), z_rows in sorted(by_city_zip.items()):
        if len(z_rows) >= min_zip_count:
            city_fname = f"{_slug(city)}-building-permits.html"
            if city_fname not in used_page_fnames:
                cty_fallback = infer_county("", city)
                city_fname = f"{_slug(cty_fallback)}-county-building-permits.html" if cty_fallback else "index.html"
            zfname = f"{_slug(city)}-{z}-permits.html"
            if zfname not in used_page_fnames:
                used_page_fnames.add(zfname)
                pages_spec.append(
                    (
                        zfname,
                        f"{city} {z} Building Permits | BuildFilings",
                        f"Building permits in {city} ({z})",
                        city,
                        city_fname,
                        "zip",
                        z_rows,
                    )
                )

    county_links = [(f, c) for f, _t, _h, c, _cf, k, _r in pages_spec if k == "county"]
    city_links = [(f, c) for f, _t, _h, c, _cf, k, _r in pages_spec if k == "city"]
    trade_links = [(f, h) for f, _t, h, _c, _cf, k, _r in pages_spec if k == "trade"]
    zip_links = [(f, h) for f, _t, h, _c, _cf, k, _r in pages_spec if k == "zip"]
    nav_links = [(f, h) for f, _t, h, _c, _cf, _k, _r in pages_spec]
    written: list[Path] = []

    # 1. Write city / trade / ZIP programmatic SEO pages
    for fname, page_title, heading, city_label, city_href, _kind, rows in pages_spec:
        html_str = _render_subpage(
            title=page_title,
            description=f"{len(rows)} active {heading} filings matched with county parcel values, BidScore rankings, and active WA L&I business phones.",
            heading=heading,
            city_label=city_label,
            city_href=city_href,
            permits=rows,
            dossier_map=dossier_map,
            base_url=base_url,
            canonical_file=fname,
            nav_links=[(f, l) for f, l in nav_links if f != fname],
            cta_url=cta_url,
            contact_email=contact,
        )
        p = out_dir / fname
        p.write_text(html_str, encoding="utf-8")
        written.append(p)

    # 2. Write OpenWashington-inspired 2-column per-permit Job Dossier pages
    dossier_files: list[str] = []
    dossier_llms_entries: list[tuple[str, str, str]] = []
    for idx, p in enumerate(dossier_permits):
        pid = str(p.get("id") or f"P-{idx}")
        fname = dossier_map[pid]
        city_key = (p.get("city") or p.get("source") or "").strip().title()
        nearby_links: list[tuple[str, str, str]] = []
        for other in by_city.get(city_key, []):
            opid = str(other.get("id") or "")
            if opid and opid != pid and opid in dossier_map:
                o_val = float(other.get("valuation") or 0)
                o_meta = f"BidScore {int(other.get('lead_score') or 0)} · {_action_window(other)}" + (f" · ${o_val:,.0f}" if o_val > 0 else "")
                nearby_links.append((dossier_map[opid], _mask_title(other), o_meta))
                if len(nearby_links) >= 3:
                    break
        gc_clean = filter_business_entity_name(str(p.get("contractor") or ""))
        b_href = builder_href_by_slug.get(_slug(gc_clean), "") if gc_clean else ""
        dossier_html = _render_permit_dossier_page(
            p=p,
            dossier_file=fname,
            is_sample=(pid in sample_ids),
            nearby_links=nearby_links,
            builder_href=b_href,
            base_url=base_url,
            contact_email=contact,
        )
        dp = out_dir / fname
        dp.write_text(dossier_html, encoding="utf-8")
        written.append(dp)
        dossier_files.append(fname)
        dossier_llms_entries.append((
            fname,
            f"{_mask_title(p)} ({city_key})",
            f"BidScore {int(p.get('lead_score') or 0)}, {_action_window(p)}",
        ))

    # 3. Write Active WA Business Builders hub + detail pages
    builders_hub_path = out_dir / "builders.html"
    builders_hub_path.write_text(_render_builders_hub(builders, base_url, contact), encoding="utf-8")
    written.append(builders_hub_path)

    builder_files: list[str] = []
    for b in builders[:40]:
        bp = out_dir / b["file"]
        bp.write_text(_render_builder_detail(b, dossier_map, base_url, contact), encoding="utf-8")
        written.append(bp)
        builder_files.append(b["file"])

    # 4. Write Split-Screen Interactive Index & Dedicated About/Methodology Page
    idx_html = _render_interactive_index(
        permits=permits,
        dossier_map=dossier_map,
        base_url=base_url,
        county_links=county_links,
        city_links=city_links,
        trade_links=trade_links,
        zip_links=zip_links,
        builders=builders,
        cta_url=cta_url,
        contact_email=contact,
    )
    idx_path = out_dir / "index.html"
    idx_path.write_text(idx_html, encoding="utf-8")
    written.append(idx_path)

    about_path = out_dir / "about.html"
    about_path.write_text(
        _render_about_page(permits=ranked_permits, base_url=base_url, contact_email=contact),
        encoding="utf-8",
    )
    written.append(about_path)

    # 5. Legal pages
    contact_line = (
        f'<a href="mailto:{html.escape(contact)}">{html.escape(contact)}</a>'
        if contact
        else "our support email"
    )
    terms_path = out_dir / "terms.html"
    terms_path.write_text(
        _render_legal_page(
            "Terms of Service",
            "Terms of Service",
            "<p><strong>1. Verify public records before bidding.</strong> BuildFilings compiles public building permits, land-use filings, county tax assessments, and active business records from the Washington State L&amp;I contractor registry. Private homeowner names and individual contractor principal names are omitted. Municipal portals can lag or change at any time, so confirm permit status, ownership, and licenses with the issuing jurisdiction before relying on them.</p>"
            "<p><strong>2. TCPA, Do Not Call (DNC), and commercial-use compliance.</strong> Business phone numbers shown come directly from the public Washington State L&amp;I contractor registry and are <em>not</em> scrubbed against the National or state Do Not Call registries. BuildFilings does not place calls or send texts on your behalf. You are solely responsible for complying with the federal Telephone Consumer Protection Act (TCPA), FTC Telemarketing Sales Rule, Do Not Call rules, and Washington public-records commercial-use restrictions (including RCW 42.56.070) before calling, texting, or mailing any party. Do not use automated dialers or bulk SMS on registry numbers.</p>"
            "<p><strong>3. Accounts, postcards, and optional alert plans.</strong> Newsletter access unlocks full listings on the live board. Pay-per-postcard mailings are billed per batch with no recurring obligation. Optional builder and status-flip alert plans are billed month to month and can be canceled in one click, with a 7-day refund window on unintended renewals.</p>"
            f"<p><strong>4. Listing removal &amp; email support.</strong> Any business or property owner may request removal of a listing or phone number by emailing {contact_line}. We process removal requests and support replies within 72 hours (no phone support).</p>"
            "<p><strong>5. As-is service.</strong> BuildFilings is provided for informational use without uptime guarantees.</p>",
            contact,
        ),
        encoding="utf-8",
    )
    written.append(terms_path)

    privacy_path = out_dir / "privacy.html"
    privacy_path.write_text(
        _render_legal_page(
            "Privacy Policy",
            "Privacy Policy",
            "<p><strong>1. What we collect.</strong> We do not run ad trackers or sell visitor data. When you enter your email to follow a permit or unlock full permit records, we store your email address and selected trade.</p>"
            "<p><strong>2. How we use it.</strong> We send permit updates and answer support replies. We never sell or rent subscriber emails.</p>"
            "<p><strong>3. Public data &amp; personal privacy hygiene.</strong> Permit filings, property assessments, and active business contractor registrations come from public City of Seattle, City of Bellevue, City of Kirkland, City of Tacoma, City of Kent, Pierce County, Snohomish County, Kitsap County, Clark County, and Washington State L&amp;I open-data portals. We filter out private homeowner personal names and individual principal names so only business entity records and property addresses are displayed.</p>"
            f"<p><strong>4. Opt-out &amp; listing removal.</strong> Email {contact_line} anytime to unsubscribe, delete your email, or request prompt removal of a specific listing or phone number.</p>",
            contact,
        ),
        encoding="utf-8",
    )
    written.append(privacy_path)

    # 6. Auto-generated llms.txt, llms-full.txt, and privacy-shielded permits-index.json for AI search & RAG discoverability
    llms_path = out_dir / "llms.txt"
    llms_path.write_text(
        _render_llms_txt(
            permits=permits,
            county_pages=county_pages_for_llms,
            city_pages=city_pages_for_llms,
            builders=builders,
            dossier_entries=dossier_llms_entries,
            base_url=base_url,
        ),
        encoding="utf-8",
    )
    written.append(llms_path)

    llms_full_path = out_dir / "llms-full.txt"
    llms_full_path.write_text(
        _render_llms_full_txt(
            permits=permits,
            county_pages=county_pages_for_llms,
            city_pages=city_pages_for_llms,
            builders=builders,
            dossier_permits=dossier_permits[:30],
            dossier_map=dossier_map,
            base_url=base_url,
        ),
        encoding="utf-8",
    )
    written.append(llms_full_path)

    json_feed_path = out_dir / "permits-index.json"
    json_feed_path.write_text(
        _render_permits_index_json(
            permits=ranked_permits,
            dossier_map=dossier_map,
            base_url=base_url,
        ),
        encoding="utf-8",
    )
    written.append(json_feed_path)

    # 7. XML Sitemap & robots.txt (explicitly permitting search and AI retrieval bots)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    urls = (
        [
            f"{base_url.rstrip('/')}/index.html",
            f"{base_url.rstrip('/')}/builders.html",
            f"{base_url.rstrip('/')}/about.html",
            f"{base_url.rstrip('/')}/terms.html",
            f"{base_url.rstrip('/')}/privacy.html",
        ]
        + [f"{base_url.rstrip('/')}/{f}" for f, *_ in pages_spec]
        + [f"{base_url.rstrip('/')}/{df}" for df in dossier_files]
        + [f"{base_url.rstrip('/')}/{bf}" for bf in builder_files]
    )
    sitemap = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"  <url><loc>{html.escape(u)}</loc><lastmod>{today}</lastmod></url>\n" for u in urls)
        + "</urlset>\n"
    )
    sm_path = out_dir / "sitemap.xml"
    sm_path.write_text(sitemap, encoding="utf-8")
    written.append(sm_path)

    robots_path = out_dir / "robots.txt"
    robots_lines = [
        "User-agent: GPTBot",
        "Allow: /",
        "",
        "User-agent: OAI-SearchBot",
        "Allow: /",
        "",
        "User-agent: ChatGPT-User",
        "Allow: /",
        "",
        "User-agent: ClaudeBot",
        "Allow: /",
        "",
        "User-agent: PerplexityBot",
        "Allow: /",
        "",
        "User-agent: Google-Extended",
        "Allow: /",
        "",
        "User-agent: *",
        "Allow: /",
        "",
        f"Sitemap: {base_url.rstrip('/')}/sitemap.xml",
        f"# AI index: {base_url.rstrip('/')}/llms.txt",
    ]
    robots_path.write_text("\n".join(robots_lines) + "\n", encoding="utf-8")
    written.append(robots_path)

    key = (indexnow_key or get_settings().indexnow_key or "").strip()
    if key:
        key_file = out_dir / f"{key}.txt"
        key_file.write_text(key, encoding="utf-8")
        written.append(key_file)
        if ping_search:
            ping_indexnow(base_url, urls, key)
    return written
