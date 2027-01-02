"""BuildFilings Public Permit Explorer & Programmatic SEO Site Generator.

Daylight PNW Architectural Blueprint directory-index UI paired with an
ExploreDrop-style newsletter gate:
  - Canonical tokens from DESIGN.md (Fraunces + Plus Jakarta Sans + tabular-nums,
    strict 3-size body scale, WCAG AA contrast across every component pair)
  - De-cluttered page 1: 1-click trade quick-start bar, interactive Puget Sound
    Leaflet permit map (privacy-jittered pins before unlock, exact parcel coords
    on unlock), top-8 paginated permit ledger with Load More, plain action-stage
    windows, and a live "City Portal vs. BuildFilings" side-by-side comparison
  - Contractor-friendly pricing: Free Live Radar, Pay-Per-Postcard Direct Mail
    ($3/card, no subscription), and Pro Builder & Status-Flip Alerts ($49/mo)
  - Rich programmatic SEO: unique local market snapshots, FAQPage + BreadcrumbList
    JSON-LD, OpenGraph tags, hub-and-spoke internal links, and WA business builder
    directory pages (strictly business entities only, zero private PII)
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
from .live_sources import filter_business_entity_name, is_business_entity
from .scoring import bidscore_factors, format_sms_href, synthesize_outreach_script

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

# Fallback neighborhood centroids when a record lacks raw GIS geometry
CITY_COORDS: dict[str, tuple[float, float]] = {
    "seattle": (47.6062, -122.3321),
    "bellevue": (47.6101, -122.2015),
    "kirkland": (47.6769, -122.2060),
    "tacoma": (47.2529, -122.4443),
    "kent": (47.3809, -122.2348),
    "gig harbor": (47.3293, -122.5801),
    "puyallup": (47.1854, -122.2929),
    "spanaway": (47.1040, -122.4346),
    "graham": (47.0529, -122.2943),
    "bonney lake": (47.1770, -122.1865),
    "pierce county": (47.1520, -122.3800),
}

LOGO_SVG = """<svg width="28" height="28" viewBox="0 0 28 28" fill="none" aria-hidden="true">
  <rect width="28" height="28" rx="6" fill="#B8421A"/>
  <path d="M5.5 14.5L14 7L22.5 14.5" stroke="#FFFDF9" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M8.5 13V21H19.5V13" stroke="#FFFDF9" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M12.5 21V16.5H15.5V21" stroke="#FFFDF9" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>
</svg>"""

PHONE_SVG = """<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z"/></svg>"""

MAP_SVG = """<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/></svg>"""

DOC_SVG = """<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>"""

DOWNLOAD_SVG = """<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>"""

SMS_SVG = """<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>"""

COPY_SVG = """<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="9" width="13" height="13" rx="2" ry="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>"""

MAIL_SVG = """<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="2" y="4" width="20" height="16" rx="2"/><path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7"/></svg>"""

LOCK_SVG = """<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>"""

SHARED_CSS = """
  :root {
    /* Canonical tokens synced with DESIGN.md */
    --surface: #F5F2EB;
    --surface-card: #FFFFFF;
    --surface-subtle: #EFECE3;
    --outline: #DDD7CB;
    --outline-strong: #8A8172;
    --primary: #102A23;
    --on-primary: #FFFDF9;
    --primary-soft: #1D4B3E;
    --secondary: #B8421A;
    --secondary-hover: #9A3512;
    --secondary-container: #FDF1EC;
    --on-secondary: #FFFDF9;
    --on-secondary-container: #9A3512;
    --on-surface: #1A1F1D;
    --on-surface-muted: #47524E;
    --call: #16573D;
    --call-hover: #10412D;
    --call-container: #E3F3EC;
    --on-call-container: #124832;
    --info-container: #EBF1F6;
    --on-info-container: #1D4263;
    --warning-container: #FEF3C7;
    --on-warning-container: #7C360A;
    --danger-container: #FEE2E2;
    --on-danger-container: #991B1B;

    /* Strict 2-font system + 3-size body scale */
    --serif: "Fraunces", "Fraunces Fallback", Georgia, "Times New Roman", serif;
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
    font-family: "Fraunces Fallback";
    src: local("Georgia"), local("Times New Roman");
    size-adjust: 105%;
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
    .job-title a, .detail-item a, .breadcrumb a, .builder-link {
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

  .visually-hidden:where(:not(:focus-within, :active)) {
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
    position: fixed;
    top: 10px;
    left: 12px;
    z-index: 1000;
    background: var(--secondary);
    color: var(--on-secondary);
    padding: 10px 16px;
    border-radius: var(--radius-md);
    font-weight: 600;
    text-decoration: none;
    min-height: var(--target-min);
    display: inline-flex;
    align-items: center;
  }

  .wrap { max-width: 1120px; margin: 0 auto; padding: 0 20px; }
  .tabular { font-variant-numeric: tabular-nums; font-feature-settings: "tnum" 1; }

  /* Sticky Single-Line Architectural Header */
  .site-header {
    background: var(--primary);
    border-bottom: 3px solid var(--secondary);
    position: sticky;
    top: 0;
    z-index: 500;
  }
  .nav-bar {
    display: flex;
    align-items: center;
    gap: 8px;
    min-height: 64px;
    flex-wrap: wrap;
    padding: 8px 0;
  }
  .brand {
    display: inline-flex;
    align-items: center;
    gap: 10px;
    text-decoration: none;
    color: var(--on-primary);
    font-family: var(--serif);
    font-size: 1.25rem;
    font-weight: 700;
    letter-spacing: -0.02em;
    margin-right: auto;
    min-height: var(--target-min);
  }
  .brand:hover { color: var(--on-primary); }
  .nav-links { display: flex; gap: 4px; align-items: center; flex-wrap: wrap; }
  .nav-links a, .nav-links button.nav-btn {
    color: rgba(255, 253, 249, 0.88);
    text-decoration: none;
    font-family: var(--sans);
    font-size: var(--text-meta);
    font-weight: 500;
    padding: 9px 13px;
    border-radius: var(--radius-md);
    min-height: var(--target-min);
    min-width: var(--target-min);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
    border: 0;
    background: transparent;
    cursor: pointer;
    white-space: nowrap;
    transition: background-color var(--dur-state) var(--ease-out), color var(--dur-state) var(--ease-out);
  }
  .nav-links a:hover, .nav-links button.nav-btn:hover {
    background: rgba(255, 255, 255, 0.12);
    color: var(--on-primary);
  }
  .nav-links button.nav-btn.nav-cta,
  .nav-links a.nav-cta {
    background: var(--secondary);
    color: var(--on-secondary);
    font-weight: 600;
    margin-left: 4px;
  }
  .nav-links button.nav-btn.nav-cta:hover,
  .nav-links a.nav-cta:hover { background: var(--secondary-hover); color: var(--on-secondary); }
  .nav-links button.nav-btn.nav-cta.is-unlocked,
  .nav-links a.nav-cta.is-unlocked { background: var(--call); color: var(--on-primary); }
  .nav-links button.nav-btn.nav-cta.is-unlocked:hover,
  .nav-links a.nav-cta.is-unlocked:hover { background: var(--call-hover); }

  /* Directory-Index Utility Masthead */
  main { padding: 22px 0 64px; }
  h1 {
    font-family: var(--serif);
    font-size: clamp(1.65rem, 2.8vw, 2.2rem);
    font-weight: 700;
    line-height: 1.14;
    letter-spacing: -0.025em;
    margin: 0 0 8px;
    color: var(--on-surface);
    text-wrap: balance;
  }
  h2.section-title {
    font-family: var(--serif);
    font-size: var(--text-heading);
    font-weight: 700;
    letter-spacing: -0.015em;
    line-height: 1.25;
    margin: 0 0 6px;
    color: var(--on-surface);
    text-wrap: balance;
  }
  h3 {
    font-family: var(--serif);
    font-size: var(--text-heading);
    font-weight: 700;
    letter-spacing: -0.015em;
    line-height: 1.25;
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
    margin: 0 0 10px;
  }

  .masthead {
    padding-bottom: 18px;
    margin-bottom: 18px;
    border-bottom: 1px solid var(--outline);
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
    margin: 10px 0 16px;
  }

  /* Compact Inline ExploreDrop-Style Unlock Strip */
  .unlock-strip {
    background: var(--surface-card);
    border: 1px solid var(--outline);
    border-left: 5px solid var(--secondary);
    border-radius: var(--radius-lg);
    padding: 16px 20px;
  }
  .unlock-strip.is-open {
    border-left-color: var(--call);
    background: var(--call-container);
  }
  .unlock-strip-head {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 12px;
    flex-wrap: wrap;
    margin-bottom: 10px;
  }
  .unlock-strip-head h2 {
    font-family: var(--serif);
    font-size: var(--text-heading);
    line-height: 1.25;
    margin: 0;
    color: var(--on-surface);
  }
  .unlock-strip-copy {
    font-size: var(--text-meta);
    color: var(--on-surface-muted);
    margin: 4px 0 0;
    max-width: 68ch;
  }
  .unlock-inline-form {
    display: grid;
    grid-template-columns: minmax(220px, 1.3fr) minmax(180px, 0.9fr) auto;
    gap: 10px 12px;
    align-items: start;
  }
  @media (max-width: 780px) {
    .unlock-inline-form { grid-template-columns: 1fr; }
  }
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
  :is(.text-input, .select-input):is(:user-invalid, .user-invalid-fallback) + .field-error {
    display: block;
  }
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
  .unlock-fine {
    font-size: var(--text-meta);
    color: var(--on-surface-muted);
    margin: 10px 0 0;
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

  /* Interactive Permit Map Shell */
  .map-panel {
    background: var(--surface-card);
    border: 1px solid var(--outline);
    border-radius: var(--radius-lg);
    overflow: hidden;
    margin-bottom: 16px;
  }
  .map-bar {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 10px 16px;
    flex-wrap: wrap;
    padding: 10px 16px;
    background: var(--surface-subtle);
    border-bottom: 1px solid var(--outline);
    font-size: var(--text-meta);
  }
  .map-legend {
    display: flex;
    gap: 10px 16px;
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
    height: 340px;
    background: var(--surface-subtle);
    position: relative;
    z-index: 1;
  }
  @media (max-width: 760px) {
    #permit-map { height: 260px; }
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
  .leaflet-popup-content .map-pop-btn {
    margin-top: 8px;
    width: 100%;
  }

  /* Filter Workbench with Non-Button Segmented Controls */
  .section-sub {
    color: var(--on-surface-muted);
    margin: 0 0 16px;
    max-width: 65ch;
    font-size: var(--text-body);
  }
  .filter-dock {
    background: var(--surface-card);
    border: 1px solid var(--outline);
    border-radius: var(--radius-lg);
    padding: 16px 18px;
    margin-bottom: 16px;
    display: grid;
    gap: 12px;
  }
  .seg-fieldset {
    border: 0;
    margin: 0;
    padding: 0;
    display: flex;
    gap: 10px;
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
    padding: 6px 12px;
    border-radius: var(--radius-sm);
    font-size: var(--text-meta);
    font-weight: 600;
    color: var(--on-surface);
    cursor: pointer;
    user-select: none;
    transition: background-color var(--dur-state) var(--ease-out), color var(--dur-state) var(--ease-out);
  }
  .seg-option:hover { background: var(--surface-card); }
  .seg-option:has(input:checked) {
    background: var(--primary);
    color: var(--on-primary);
  }
  .seg-option.seg-ob:has(input:checked) {
    background: var(--secondary);
    color: var(--on-secondary);
  }
  .seg-option.seg-gc:has(input:checked) {
    background: var(--call);
    color: var(--on-primary);
  }
  .seg-option.seg-watch:has(input:checked) {
    background: var(--on-info-container);
    color: var(--on-primary);
  }
  .seg-option:has(input:focus-visible) {
    outline: 3px solid var(--secondary);
    outline-offset: 2px;
  }

  .utility-row {
    display: flex;
    gap: 10px;
    flex-wrap: wrap;
    align-items: center;
    padding-top: 12px;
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
    flex: 1 1 220px;
    max-width: 320px;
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

  .results-bar {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px 16px;
    flex-wrap: wrap;
    margin: 0 0 14px;
    font-size: var(--text-meta);
    color: var(--on-surface-muted);
  }
  .results-count { font-weight: 700; color: var(--on-surface); }

  /* Permit Job Sheet Cards (container-driven + content-visibility: auto) */
  .jobs-grid {
    display: grid;
    grid-template-columns: 1fr;
    gap: 16px;
    container: jobs / inline-size;
  }
  .job-card {
    background: var(--surface-card);
    border: 1px solid var(--outline);
    border-left: 5px solid var(--primary);
    border-radius: var(--radius-lg);
    padding: 20px 22px;
  }
  .job-card:nth-child(n+4) {
    content-visibility: auto;
    contain-intrinsic-size: auto none auto 300px;
  }
  .job-card.type-ob { border-left-color: var(--secondary); }
  .job-card.type-gc { border-left-color: var(--call); }
  .job-card.type-plan { border-left-color: var(--on-info-container); }
  .job-card.is-highlighted {
    border-color: var(--secondary);
    box-shadow: 0 0 0 2px var(--secondary-container);
  }

  .job-top {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px 14px;
    flex-wrap: wrap;
    margin-bottom: 10px;
    font-size: var(--text-meta);
    color: var(--on-surface-muted);
  }
  .job-meta-line {
    display: flex;
    gap: 8px 10px;
    flex-wrap: wrap;
    align-items: center;
  }
  .meta-sep { color: var(--outline-strong); }
  .meta-loc { font-weight: 700; color: var(--on-surface); }
  .signal-ob { color: var(--on-secondary-container); font-weight: 700; }
  .signal-gc { color: var(--on-call-container); font-weight: 700; }
  .signal-inv { color: var(--on-info-container); font-weight: 700; }
  .signal-stage { color: var(--on-warning-container); font-weight: 700; }
  .signal-sample { color: var(--primary-soft); font-weight: 700; }
  .window-label { font-weight: 700; color: var(--on-surface); }

  .score-badge {
    display: inline-flex;
    align-items: center;
    padding: 3px 9px;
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

  .job-body {
    display: grid;
    grid-template-columns: 1fr;
    gap: 14px;
  }
  .money-col {
    border-top: 1px solid var(--outline);
    padding-top: 12px;
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
    gap: 10px 18px;
  }
  @container jobs (inline-size > 42rem) {
    .job-body {
      grid-template-columns: minmax(0, 1fr) 220px;
      gap: 22px;
      align-items: start;
    }
    .money-col {
      border-top: 0;
      padding-top: 0;
      border-left: 1px solid var(--outline);
      padding-left: 20px;
      grid-template-columns: 1fr;
      gap: 10px;
    }
  }

  .job-title {
    font-family: var(--serif);
    font-size: var(--text-heading);
    line-height: 1.25;
    margin: 0 0 6px;
  }
  .job-title a { color: var(--on-surface); text-decoration: none; }
  .job-title a:hover { color: var(--secondary-hover); text-decoration: underline; }
  .score-reasons {
    font-size: var(--text-meta);
    font-weight: 600;
    color: var(--primary-soft);
    margin: 0 0 8px;
  }
  .job-why {
    font-size: var(--text-body);
    font-weight: 500;
    color: var(--on-surface);
    margin: 0 0 6px;
    max-width: 65ch;
  }
  .job-desc {
    font-size: var(--text-meta);
    color: var(--on-surface-muted);
    margin: 0;
    max-width: 65ch;
  }
  .money-row { font-size: var(--text-meta); color: var(--on-surface-muted); }
  .money-row strong {
    display: block;
    font-size: var(--text-body);
    font-weight: 700;
    color: var(--on-surface);
    font-variant-numeric: tabular-nums;
    font-feature-settings: "tnum" 1;
  }

  /* Pagination Footer under Ledger */
  .pager-bar {
    margin-top: 18px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
    padding: 14px 18px;
    background: var(--surface-card);
    border: 1px solid var(--outline);
    border-radius: var(--radius-lg);
    font-size: var(--text-meta);
    color: var(--on-surface-muted);
  }

  /* Shielded Contact Strip */
  .shield-bar {
    margin-top: 14px;
    padding-top: 14px;
    border-top: 1px solid var(--outline);
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
  }
  .shield-items {
    display: flex;
    gap: 8px 18px;
    flex-wrap: wrap;
    align-items: center;
    font-size: var(--text-meta);
    color: var(--on-surface-muted);
  }
  .shield-item {
    display: inline-flex;
    align-items: center;
    gap: 6px;
  }
  .blur-mask {
    display: inline-block;
    filter: blur(4px);
    user-select: none;
    pointer-events: none;
    color: var(--on-surface);
    font-variant-numeric: tabular-nums;
  }

  .job-actions {
    margin-top: 14px;
    padding-top: 14px;
    border-top: 1px solid var(--outline);
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
    align-items: center;
  }
  .dnc-note {
    margin-top: 8px;
    font-size: var(--text-meta);
    color: var(--on-surface-muted);
  }

  /* Expandable Details Drawer with Semantic <dl> */
  details.more-details {
    margin-top: 10px;
    font-size: var(--text-meta);
  }
  details.more-details summary {
    cursor: pointer;
    color: var(--primary-soft);
    font-weight: 600;
    min-height: var(--target-min);
    display: inline-flex;
    align-items: center;
    padding: 6px 4px;
    user-select: none;
  }
  details.more-details summary:hover { color: var(--secondary-hover); }
  dl.detail-grid {
    margin: 8px 0 0;
    padding: 14px 0 0;
    border-top: 1px solid var(--outline);
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
    gap: 12px 18px;
  }
  .detail-item dt {
    font-size: var(--text-meta);
    color: var(--on-surface-muted);
    margin: 0 0 2px;
  }
  .detail-item dd {
    margin: 0;
    font-size: var(--text-meta);
    font-weight: 600;
    color: var(--on-surface);
    word-break: break-word;
  }

  /* City Portal vs. BuildFilings Live Side-by-Side Comparison */
  .vs-band {
    margin-top: 40px;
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
  .vs-list {
    list-style: none;
    margin: 0;
    padding: 0;
    display: grid;
    gap: 8px;
    font-size: var(--text-meta);
  }
  .vs-list li {
    display: flex;
    justify-content: space-between;
    gap: 12px;
    padding-bottom: 8px;
    border-bottom: 1px solid var(--outline);
  }
  .vs-list li:last-child { border-bottom: 0; padding-bottom: 0; }
  .vs-miss { color: var(--on-surface-muted); }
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

  /* Repositioned 3-Option Access & Pricing Section */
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
  .plan-card.featured {
    border: 2px solid var(--secondary);
  }
  .plan-card.pro {
    border: 2px solid var(--primary);
  }
  .plan-price {
    font-size: var(--text-heading);
    font-weight: 700;
    color: var(--on-surface);
    margin: 6px 0 12px;
    font-variant-numeric: tabular-nums;
  }
  .plan-price span { font-size: var(--text-meta); font-weight: 500; color: var(--on-surface-muted); }
  .plan-list {
    margin: 0 0 20px;
    padding-left: 18px;
    color: var(--on-surface);
    font-size: var(--text-meta);
    line-height: 1.55;
  }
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
  .faq-list {
    margin: 14px 0 0;
    display: grid;
    gap: 14px;
  }
  .faq-item {
    padding-top: 14px;
    border-top: 1px solid var(--outline);
  }
  .faq-item:first-child { padding-top: 0; border-top: 0; }
  .faq-item h3 { font-size: var(--text-body); font-family: var(--sans); font-weight: 700; margin: 0 0 4px; }
  .faq-item p { margin: 0; font-size: var(--text-meta); color: var(--on-surface-muted); max-width: 72ch; }

  /* Builder Directory Table */
  .builder-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(290px, 1fr));
    gap: 14px;
    margin-top: 16px;
  }
  .builder-card {
    background: var(--surface-card);
    border: 1px solid var(--outline);
    border-left: 4px solid var(--call);
    border-radius: var(--radius-lg);
    padding: 18px 20px;
    display: flex;
    flex-direction: column;
    gap: 6px;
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
    box-shadow: 0 24px 60px rgba(16, 42, 35, 0.28);
  }
  dialog.pc-dialog.narrow { max-width: 470px; }
  dialog.pc-dialog:modal {
    overscroll-behavior: contain;
  }
  dialog.pc-dialog::backdrop {
    background: rgba(16, 42, 35, 0.58);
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
  .pc-head h2 {
    margin: 0;
    font-family: var(--serif);
    font-size: var(--text-heading);
    color: var(--on-primary);
  }
  .pc-body { padding: 20px 22px 24px; }
  .pc-inputs {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 12px;
    margin-bottom: 14px;
  }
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
  .hub-groups {
    display: grid;
    gap: 18px;
    margin-top: 14px;
  }
  .hub-group h3 {
    font-family: var(--sans);
    font-size: var(--text-meta);
    font-weight: 700;
    color: var(--on-surface-muted);
    margin: 0 0 8px;
  }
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

FONT_HEAD = """<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 28 28'%3E%3Crect width='28' height='28' rx='6' fill='%23B8421A'/%3E%3Cpath d='M5.5 14.5L14 7L22.5 14.5M8.5 13V21H19.5V13' fill='none' stroke='%23FFFDF9' stroke-width='2.2' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,600;9..144,700&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=optional" rel="stylesheet">"""

LEAFLET_HEAD = """<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" crossorigin="">
<script defer src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js" crossorigin=""></script>"""


def _slug(s: str) -> str:
    clean = re.sub(r"[^a-z0-9]+", "-", str(s or "").lower()).strip("-")
    return clean or "item"


def _plain_title(p: dict) -> str:
    t = str(p.get("title") or "").strip()
    t = re.sub(r"^Building/Residential\s*[\u2014-]\s*", "Residential Build at ", t)
    t = re.sub(r"^Building/Commercial\s*[\u2014-]\s*", "Commercial Project at ", t)
    t = re.sub(r"^Building/Mechanical\s*[\u2014-]\s*", "Mechanical / HVAC Job at ", t)
    t = re.sub(r"^Addition/Alteration\s*[\u2014-]\s*", "Remodel / Addition at ", t)
    t = re.sub(r"^Master Use Permit\s*[\u2014-]\s*", "Land-Use Filing at ", t)
    t = re.sub(r"^Single Family New\s*[\u2014-]\s*", "New Custom Home at ", t)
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
    """Translate raw city permit stage into a plain contractor timing window."""
    tags = set(p.get("tags") or [])
    st = str(p.get("status") or "").strip().lower()
    if "pre_construction" in tags:
        return "Pitch early (land use)"
    if any(k in st for k in ("permit fees due", "fees due", "ready to issue", "approved")):
        return "Subs booking now"
    if "issued" in st:
        return "Active job site"
    return "Bid window open"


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
    if not (46.5 <= elat <= 48.5 and -123.5 <= elon <= -121.0):
        elat, elon = fallback
    # Deterministic ~0.005 deg (~0.35 mi) offset so locked pins show the neighborhood without exposing exact house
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


def _clean_summary_for_locked(p: dict) -> str:
    """Keep project scope readable while stripping owner names, contractor names, and batch dates."""
    raw = str(p.get("summary") or "").strip()
    if not raw:
        return ""
    if ". " in raw and any(k in raw[:180] for k in ("Contractor:", "Owner:", "Applicant:", "Status:", "Filed:")):
        body = raw.split(". ", 1)[1].strip()
    else:
        body = raw
    body = re.sub(r"Filed:\s*\d{4}-\d{2}-\d{2}", "", body)
    body = re.sub(r"\b\d{4,6}\s+[A-Za-z0-9]+\s+(?:AVE|ST|RD|DR|PL|WAY|LN|CT|BLVD|PKWY)\b", "site address", body, flags=re.IGNORECASE)
    for sensitive in (p.get("owner_name"), p.get("contractor"), p.get("applicant_name")):
        s = str(sensitive or "").strip()
        if len(s) >= 4:
            body = re.sub(re.escape(s), "listed party", body, flags=re.IGNORECASE)
    body = body.replace("\u2014", ", ")
    body = re.sub(r"\|\s*\.", ".", body)
    return re.sub(r"\s+", " ", body).strip()


def _plain_why_unlocked(p: dict) -> str:
    tags = set(p.get("tags") or [])
    assessed = float(p.get("assessed_value") or 0)
    val = float(p.get("valuation") or 0)
    if p.get("owner_builder"):
        worth = f" on a ${assessed:,.0f} parcel" if assessed >= 500_000 else ""
        return f"Owner-builder filing{worth}. No general contractor is listed."
    if p.get("gc_phone"):
        gc = p.get("contractor") or "General contractor"
        return f"Listed builder: {gc}. Active WA L&I registry phone on file."
    if "pre_construction" in tags:
        return "In early city land-use review. Building permits have not been issued yet."
    if p.get("absentee_owner"):
        return "Property owner lives off-site. County tax mailing address is in the record below."
    if val >= 200_000:
        return f"${val:,.0f} project in city plan review."
    return f"Active permit filing in {p.get('city') or 'Puget Sound'}."


def _plain_why_locked(p: dict) -> str:
    tags = set(p.get("tags") or [])
    assessed = float(p.get("assessed_value") or 0)
    val = float(p.get("valuation") or 0)
    if p.get("owner_builder"):
        worth = f" on a ${assessed:,.0f} parcel" if assessed >= 500_000 else ""
        return f"Owner-builder filing{worth} with no general contractor listed. Unlock to view the parcel and mailing address."
    if p.get("gc_phone"):
        return "Listed general contractor matched with a direct WA L&I phone number. Unlock to call or text."
    if "pre_construction" in tags:
        return "Early land-use application in city review. Unlock to see the exact parcel and filing details."
    if p.get("absentee_owner"):
        return "Off-site property owner detected. Unlock to view their county tax mailing address."
    if val >= 200_000:
        return f"${val:,.0f} project currently in city review. Unlock to see the exact address and city permit."
    return "Active permit filing. Unlock to see the exact address, owner record, and permit link."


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
    """Pick up to 2 representative permits (1 verified GC phone + 1 owner-builder) as open previews."""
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


def _header_html(is_index: bool = False) -> str:
    if is_index:
        cta_el = '<button class="nav-btn nav-cta" id="nav-unlock-btn" type="button">' + LOCK_SVG + ' Unlock full access</button>'
    else:
        cta_el = '<a class="nav-cta" href="index.html#unlock">' + LOCK_SVG + ' Unlock full access</a>'
    return f"""<a class="skip-link visually-hidden" href="#main-content">Skip to permits</a>
<header class="site-header">
  <div class="wrap">
    <div class="nav-bar">
      <a class="brand" href="index.html">{LOGO_SVG}<span>BuildFilings</span></a>
      <nav class="nav-links" aria-label="Primary">
        <a href="index.html#jobs">Live permits</a>
        <a href="index.html#compare">vs. City Portals</a>
        <a href="index.html#bidscore">BidScore</a>
        <a href="builders.html">Builders</a>
        <a href="index.html#plans">Pricing</a>
        {cta_el}
      </nav>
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
    <div><strong>BuildFilings</strong>: Puget Sound building permits paired with county tax records and active Washington L&amp;I business registrations. Public records only; verify with the issuing city and confirm TCPA/DNC compliance before contacting any business.</div>
    <div class="footer-links">
      {mail}
      <a href="builders.html">Active WA Builders</a>
      <a href="{html.escape(removal_href)}">Request listing removal</a>
      <a href="terms.html">Terms</a>
      <a href="privacy.html">Privacy</a>
    </div>
  </div>
</footer>"""


def _job_card_html(
    p: dict,
    *,
    locked: bool = False,
    is_sample: bool = False,
    unlock_href: str = "index.html#unlock",
    card_id: str = "",
) -> str:
    card_cls, sig_cls, sig_label = _opportunity_badge(p)
    val = float(p.get("valuation") or 0)
    assessed = float(p.get("assessed_value") or 0)
    val_str = f"${val:,.0f}" if val > 0 else "Unlisted"
    assessed_str = f"${assessed:,.0f}" if assessed > 0 else "Unlisted"
    city = html.escape(str(p.get("city") or ""))
    zipcode = html.escape(str(p.get("zip") or ""))
    loc_label = f"{city} {zipcode}".strip()
    stage = html.escape(str(p.get("status") or "Active"))
    action_win = html.escape(_action_window(p))

    score_val = int(p.get("lead_score") or 0)
    score_tier = "tier-top" if score_val >= 75 else ("tier-strong" if score_val >= 55 else "tier-std")
    score_pill = f'<span class="score-badge {score_tier}">BidScore {score_val}</span>' if score_val > 0 else ""

    meta_parts = []
    if loc_label:
        meta_parts.append(f'<span class="meta-loc tabular">{loc_label}</span>')
    if sig_label:
        meta_parts.append(f'<span class="{sig_cls}">{sig_label}</span>' if sig_cls else f"<span>{sig_label}</span>")
    if is_sample:
        meta_parts.append('<span class="signal-sample">Open sample</span>')
    if _is_greenlit_status(p) and p.get("status"):
        meta_parts.append(f'<span class="signal-stage">{stage}</span>')
    meta_joined = ' <span class="meta-sep" aria-hidden="true">&middot;</span> '.join(meta_parts)

    factors = list(p.get("score_factors") or bidscore_factors(p))
    factors_html = (
        f'<p class="score-reasons">Ranked for: {" &middot; ".join(html.escape(f) for f in factors)}</p>'
        if factors
        else ""
    )

    lot_zone = []
    if p.get("lot_sqft"):
        lot_zone.append(f"{int(p['lot_sqft']):,} sq ft")
    if p.get("zoning"):
        lot_zone.append(f"Zone {html.escape(str(p['zoning']))}")
    lot_row = f'<div class="money-row tabular">{" &middot; ".join(lot_zone)}</div>' if lot_zone else ""
    id_attr = f' id="{html.escape(card_id)}"' if card_id else ""

    if locked:
        masked_title = html.escape(_mask_title(p))
        street = html.escape(_street_name_only(str(p.get("address") or "")))
        why = html.escape(_plain_why_locked(p))
        summary = html.escape(_clean_summary_for_locked(p))
        shield_bits = [
            f'<span class="shield-item">{LOCK_SVG} '
            f'<span>Address: <span class="blur-mask" aria-hidden="true">14208</span> {street}'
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
        elif p.get("owner_builder") or p.get("owner_name"):
            shield_bits.append(f'<span class="shield-item">{LOCK_SVG} <span>Business owner &amp; mailing address hidden</span></span>')
        else:
            shield_bits.append(f'<span class="shield-item">{LOCK_SVG} <span>Permit link &amp; contacts hidden</span></span>')

        return f"""<article class="job-card {card_cls} is-shielded"{id_attr}>
  <div class="job-top">
    <div class="job-meta-line">{score_pill}{meta_joined}</div>
    <span class="window-label">{action_win}</span>
  </div>
  <div class="job-body">
    <div>
      <h3 class="job-title">{masked_title}</h3>
      {factors_html}
      <p class="job-why">{why}</p>
      <p class="job-desc">{summary}</p>
    </div>
    <div class="money-col">
      <div class="money-row">Estimated budget<strong>{val_str}</strong></div>
      <div class="money-row">County parcel value<strong>{assessed_str}</strong></div>
      {lot_row}
    </div>
  </div>
  <div class="shield-bar">
    <div class="shield-items">{"".join(shield_bits)}</div>
    <a class="btn sm" href="{html.escape(unlock_href)}">{LOCK_SVG} Unlock full record</a>
  </div>
</article>"""

    title = html.escape(_plain_title(p))
    why = html.escape(_plain_why_unlocked(p))
    summary = html.escape(str(p.get("summary") or "").replace("\u2014", ", "))
    url = html.escape(str(p.get("url") or "#"))
    maps_url = html.escape(str(p.get("maps_url") or ""))
    assessor_url = html.escape(str(p.get("assessor_url") or ""))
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
    if maps_url:
        actions.append(f'<a class="btn text-action sm" href="{maps_url}" target="_blank" rel="noopener">{MAP_SVG} Street View</a>')
    actions.append(f'<a class="btn text-action sm" href="{url}" target="_blank" rel="noopener">{DOC_SVG} City Permit</a>')

    entity_owner = filter_business_entity_name(str(p.get("owner_name") or ""))
    details = []
    if p.get("id"):
        details.append(("Permit Number", html.escape(str(p["id"]))))
    if p.get("status"):
        details.append(("City Status", stage))
    if p.get("address"):
        details.append(("Job Site Address", html.escape(f"{p['address']}, {city} {zipcode}".strip(", "))))
    if entity_owner:
        details.append(("Entity / Business Owner", html.escape(entity_owner)))
    if p.get("contractor"):
        details.append(("Listed Contractor / Applicant", html.escape(str(p["contractor"]))))
    if p.get("gc_license"):
        details.append(("WA L&I License #", html.escape(str(p["gc_license"]))))
    if p.get("mailing_address"):
        details.append(("Tax Mailing Address", html.escape(str(p["mailing_address"]))))
    if p.get("lot_sqft"):
        details.append(("Lot Size", f"{int(p['lot_sqft']):,} sq ft"))
    if p.get("zoning"):
        details.append(("Zoning Code", html.escape(str(p["zoning"]))))
    if p.get("present_use"):
        details.append(("Property Type", html.escape(str(p["present_use"]))))
    if p.get("tags"):
        nice_tags = ", ".join(TRADE_PLAIN_LABELS.get(t, t) for t in p["tags"])
        details.append(("Trades", html.escape(nice_tags)))
    if assessor_url:
        details.append(("County Tax Record", f'<a href="{assessor_url}" target="_blank" rel="noopener">Open County Assessor</a>'))

    detail_items = "".join(f'<div class="detail-item"><dt>{k}</dt><dd class="tabular">{v}</dd></div>' for k, v in details)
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
  <div class="job-body">
    <div>
      <h3 class="job-title"><a href="{url}" target="_blank" rel="noopener">{title}</a></h3>
      {factors_html}
      <p class="job-why">{why}</p>
      <p class="job-desc">{summary}</p>
    </div>
    <div class="money-col">
      <div class="money-row">Estimated budget<strong>{val_str}</strong></div>
      <div class="money-row">County parcel value<strong>{assessed_str}</strong></div>
      {lot_row}
    </div>
  </div>
  <div class="job-actions">
    {"".join(actions)}
  </div>
  {dnc_line}
  <details class="more-details">
    <summary>Permit &amp; property details</summary>
    <dl class="detail-grid">{detail_items}</dl>
  </details>
</article>"""


def _render_vs_city_portal_html(sample_permit: dict | None) -> str:
    """Render a live side-by-side comparison proving why BuildFilings beats raw city portals."""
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
  <p class="section-sub" style="margin-bottom:0;">City portals are built for submitting your own permit, not finding new work across seven jurisdictions. Here is one live record from the index above compared side by side:</p>
  <div class="vs-grid">
    <div class="vs-col">
      <h3>What the raw {city} portal gives you</h3>
      <ul class="vs-list">
        <li><span>Listing</span><span class="vs-miss">{title}</span></li>
        <li><span>Raw status</span><span class="vs-miss">{status}</span></li>
        <li><span>Listed project budget</span><span class="vs-miss tabular">{val_city}</span></li>
        <li><span>Property value &amp; zoning</span><span class="vs-miss">Not shown (separate county lookup)</span></li>
        <li><span>Builder phone / owner flag</span><span class="vs-miss">Not shown (search WA L&amp;I manually)</span></li>
        <li><span>Outreach &amp; cross-city alerts</span><span class="vs-miss">None (check 7 portals by hand)</span></li>
      </ul>
    </div>
    <div class="vs-col is-bf">
      <h3>What BuildFilings adds automatically</h3>
      <ul class="vs-list">
        <li><span>Priority rank</span><span class="vs-hit tabular">BidScore {score} / 100</span></li>
        <li><span>Hiring window</span><span class="vs-hit">{action_win}</span></li>
        <li><span>County parcel equity</span><span class="vs-hit tabular">{assessed_str}</span></li>
        <li><span>Decision-maker path</span><span class="vs-hit">{contact_bf}</span></li>
        <li><span>Noise removal</span><span class="vs-hit">Government &amp; minor OTC filings stripped</span></li>
        <li><span>Multi-city coverage</span><span class="vs-hit">7 King &amp; Pierce feeds in one map</span></li>
      </ul>
    </div>
  </div>
</section>"""


def _render_interactive_index(
    *,
    permits: list[dict],
    base_url: str,
    city_links: list[tuple[str, str]],
    trade_links: list[tuple[str, str]],
    zip_links: list[tuple[str, str]],
    builder_count: int = 0,
    cta_url: str = "",
    contact_email: str = "",
) -> str:
    title = "BuildFilings | Puget Sound Building Permits & Contractor Contacts"
    description = (
        "Live Puget Sound building permit map and index across Seattle, Bellevue, Kirkland, Tacoma, Kent, and Pierce County "
        "with BidScore rankings, county parcel values, active WA L&I business phones, and 1-click postcards."
    )
    canonical = f"{base_url.rstrip('/')}/index.html"
    json_ld = json.dumps({
        "@context": "https://schema.org",
        "@type": "WebApplication",
        "name": "BuildFilings",
        "description": description,
        "url": canonical,
        "applicationCategory": "BusinessApplication",
        "areaServed": "Puget Sound, Washington",
    })

    ob_count = sum(1 for p in permits if p.get("owner_builder"))
    gc_phone_count = sum(1 for p in permits if p.get("gc_phone"))
    greenlit_count = sum(1 for p in permits if _is_greenlit_status(p))
    total_val = sum(float(p.get("valuation") or 0) for p in permits)

    priority_cities = ["Seattle", "Bellevue", "Kirkland", "Tacoma", "Gig Harbor", "Puyallup", "Kent"]
    present_cities = sorted(
        {str(p.get("city") or "").strip() for p in permits if str(p.get("city") or "").strip()},
        key=lambda c: (priority_cities.index(c) if c in priority_cities else 99, c),
    )
    city_radios_html = "".join(
        f'<label class="seg-option">'
        f'<input class="visually-hidden" type="radio" name="area-filter" value="{html.escape(c)}">'
        f'{html.escape(c)}</label>'
        for c in present_cities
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
            "summary": str(p.get("summary") or "").replace("\u2014", ", "),
            "url": str(p.get("url") or ""),
            "assessor_url": str(p.get("assessor_url") or ""),
            "maps_url": str(p.get("maps_url") or ""),
            "lat": elat,
            "lon": elon,
        }
        rec = {
            "key": f"r{idx}",
            "sample": is_sample,
            "lead_score": int(p.get("lead_score") or 0),
            "score_factors": list(p.get("score_factors") or bidscore_factors(p)),
            "action_window": _action_window(p),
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
    # Render only the top 8 SSR fallback cards to match initial client pagination and eliminate vertical overload
    fallback_cards = "".join(
        _job_card_html(
            p,
            locked=(str(p.get("id") or "") not in sample_ids),
            is_sample=(str(p.get("id") or "") in sample_ids),
            unlock_href="#unlock",
            card_id=f"card-r{i}",
        )
        for i, p in enumerate(ordered_permits[:8])
    )

    city_chips = "".join(f'<a class="browse-chip" href="{html.escape(h)}">{html.escape(l)}</a>' for h, l in city_links)
    trade_chips = "".join(f'<a class="browse-chip" href="{html.escape(h)}">{html.escape(l)}</a>' for h, l in trade_links[:16])
    zip_chips = "".join(f'<a class="browse-chip" href="{html.escape(h)}">{html.escape(l)}</a>' for h, l in zip_links[:14])
    signup_endpoint = f"https://formsubmit.co/ajax/{urllib.parse.quote(contact_email)}" if contact_email else ""
    summary_init = (
        f"{len(permits)} active filings totaling ${total_val:,.0f} across {len(present_cities) or 3} Puget Sound areas "
        f"({ob_count} owner-builder, {gc_phone_count} with WA L&I business phones)."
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
{_header_html(is_index=True)}

<main id="main-content" tabindex="-1">
  <div class="wrap">
    <div class="masthead" id="unlock">
      <h1>Puget Sound building permits, ready to bid</h1>
      <p class="masthead-sub">
        Seven city and county portals combined into one map, ranked by <strong>BidScore (0–100)</strong> with county parcel values, active WA L&amp;I business phones, and 1-click 4&times;6 postcards.
      </p>

      <fieldset class="seg-fieldset" style="margin-bottom:4px;">
        <legend class="seg-legend">Your trade</legend>
        <div class="seg-track">
          <label class="seg-option"><input class="visually-hidden" type="radio" name="trade-start" value="" checked>All trades</label>
          <label class="seg-option"><input class="visually-hidden" type="radio" name="trade-start" value="remodel">Remodels</label>
          <label class="seg-option"><input class="visually-hidden" type="radio" name="trade-start" value="adu">ADUs</label>
          <label class="seg-option"><input class="visually-hidden" type="radio" name="trade-start" value="commercial_ti">Commercial TI</label>
          <label class="seg-option"><input class="visually-hidden" type="radio" name="trade-start" value="hvac">HVAC</label>
          <label class="seg-option"><input class="visually-hidden" type="radio" name="trade-start" value="electrical">Electrical</label>
          <label class="seg-option"><input class="visually-hidden" type="radio" name="trade-start" value="foundation">Foundation</label>
          <label class="seg-option"><input class="visually-hidden" type="radio" name="trade-start" value="roof">Roofing</label>
          <label class="seg-option"><input class="visually-hidden" type="radio" name="trade-start" value="pre_construction">Early Land Use</label>
        </div>
      </fieldset>
      <p class="trade-summary tabular" id="trade-summary">{html.escape(summary_init)}</p>

      <div class="unlock-strip" id="hero-unlock-box">
        <div id="hero-locked-view">
          <div class="unlock-strip-head">
            <div>
              <h2>Unlock all {len(permits)} full records free</h2>
              <p class="unlock-strip-copy">Two open samples sit below. Join our free newsletter to snap map pins to exact parcels and reveal street numbers, business owners, WA L&amp;I phones, scripts, postcards, and CSV exports.</p>
            </div>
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
                <option value="adu">ADUs &amp; cottages</option>
                <option value="remodel">Remodels &amp; additions</option>
                <option value="commercial_ti">Commercial build-outs</option>
                <option value="hvac">HVAC &amp; mechanical</option>
                <option value="electrical">Electrical &amp; panels</option>
                <option value="foundation">Foundation &amp; concrete</option>
                <option value="roof">Roofing</option>
                <option value="plumbing">Plumbing</option>
              </select>
            </div>
            <div class="unlock-submit-col">
              <button class="btn" type="submit">Unlock full access</button>
            </div>
          </form>
        </div>

        <div id="hero-unlocked-view" hidden>
          <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;">
            <div>
              <strong style="color:var(--on-call-container);">Full access active for <span id="hero-member-email"></span></strong>
              <p class="unlock-strip-copy" style="margin-top:2px;">Exact addresses, map parcel locations, business owners, WA L&amp;I phones, intro scripts, and 4&times;6 postcards are unlocked below.</p>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;">
              <button class="btn sm" id="hero-dl-btn" type="button">{DOWNLOAD_SVG} Export filtered CSV</button>
              <button class="btn secondary sm" id="hero-switch-btn" type="button">Lock / switch email</button>
            </div>
          </div>
        </div>
      </div>
    </div>

    <section id="jobs" aria-label="Permit directory">
      <div class="map-panel" id="permit-map-wrap">
        <div class="map-bar">
          <div class="map-legend">
            <span class="legend-item"><span class="legend-swatch" style="background:#B8421A;"></span>Owner-builder</span>
            <span class="legend-item"><span class="legend-swatch" style="background:#16573D;"></span>WA L&amp;I GC phone</span>
            <span class="legend-item"><span class="legend-swatch" style="background:#1D4263;"></span>Early land use / off-site</span>
            <span class="legend-item"><span class="legend-swatch" style="background:#102A23;"></span>Active filing</span>
          </div>
          <button class="btn secondary sm" id="toggle-map-btn" type="button" aria-expanded="true" aria-controls="permit-map">Hide map</button>
        </div>
        <div id="permit-map" role="region" aria-label="Interactive Puget Sound permit map">
          <div class="map-fallback">Loading Puget Sound permit map...</div>
        </div>
      </div>

      <div class="filter-dock" role="search" aria-label="Filter building permits">
        <fieldset class="seg-fieldset">
          <legend class="seg-legend">Area</legend>
          <div class="seg-track">
            <label class="seg-option"><input class="visually-hidden" type="radio" name="area-filter" value="" checked>All</label>
            {city_radios_html}
          </div>
        </fieldset>

        <fieldset class="seg-fieldset">
          <legend class="seg-legend">Signal</legend>
          <div class="seg-track">
            <label class="seg-option seg-ob"><input class="visually-hidden" type="checkbox" id="chk-ob">Owner-builder ({ob_count})</label>
            <label class="seg-option seg-gc"><input class="visually-hidden" type="checkbox" id="chk-gc">GC phone on file ({gc_phone_count})</label>
            <label class="seg-option"><input class="visually-hidden" type="checkbox" id="chk-greenlit">Subs booking now ({greenlit_count})</label>
            <label class="seg-option seg-watch"><input class="visually-hidden" type="checkbox" id="chk-saved"><span id="saved-count-label">Saved &amp; Watched (0)</span></label>
          </div>
        </fieldset>

        <div class="utility-row">
          <label class="visually-hidden" for="f-search">Search permits by ZIP, street, or keyword</label>
          <input class="search-input" id="f-search" type="search" enterkeyhint="search" placeholder="Search ZIP, street, or keyword...">

          <label class="visually-hidden" for="f-sort">Sort permits</label>
          <select class="sort-select" id="f-sort">
            <option value="bidscore">Sort: BidScore (BuildFilings rank)</option>
            <option value="call_first">Sort: Fastest to call (GC phone first)</option>
            <option value="owner_equity">Sort: Owner-builder &amp; parcel equity</option>
            <option value="budget">Sort: Highest job budget</option>
            <option value="property">Sort: Highest property value</option>
          </select>

          <button class="btn secondary sm" id="f-reset" type="button">Reset</button>
          <button class="btn sm" id="dl-filtered" type="button" style="margin-left:auto;">{LOCK_SVG} Unlock CSV ({len(permits)})</button>
        </div>
      </div>

      <div class="results-bar">
        <div class="results-count tabular" id="match-count" role="status">Showing top {min(8, len(permits))} of {len(permits)} active permits</div>
        <div id="access-hint">Two sample records are open. Sign up above to reveal exact addresses, business owners, and WA L&amp;I phones.</div>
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
    </section>

    {_render_vs_city_portal_html(sample_for_vs)}

    <section class="bidscore-band" id="bidscore">
      <h2 class="section-title">How BidScore (0–100) ranks jobs</h2>
      <p class="section-sub" style="margin-bottom:0;">City portals mix minor outlet swaps, public agency projects, and multi-million dollar custom builds in one raw feed. BidScore filters out government projects and ranks every biddable permit across four practical signals.</p>
      <div class="bidscore-grid">
        <div class="bs-pillar">
          <div class="bs-pts">Up to 30 pts</div>
          <h3>Direct decision-maker</h3>
          <p>Owner-builders without a general contractor and listings matched to an active WA L&amp;I business phone rank ahead of blind filings.</p>
        </div>
        <div class="bs-pillar">
          <div class="bs-pts">Up to 36 pts</div>
          <h3>Pre-lock timing</h3>
          <p>Early land-use applications, plan-review filings, and permits that just changed stage outrank work that is already staffed up.</p>
        </div>
        <div class="bs-pillar">
          <div class="bs-pts">Up to 20 pts</div>
          <h3>Sweet-spot budget</h3>
          <p>Local crew budgets ($75k to $1.8M) score highest so minor $500 repairs and giant institutional towers do not crowd your feed.</p>
        </div>
        <div class="bs-pillar">
          <div class="bs-pts">Up to 14 pts</div>
          <h3>County parcel equity</h3>
          <p>King and Pierce County tax assessments lift $1M+ properties even when a city portal leaves the job valuation blank.</p>
        </div>
      </div>
    </section>

    <section class="compare-section" id="plans">
      <h2 class="section-title">How access works</h2>
      <p class="section-sub">Use the live permit map and board free with your email. Pay only when you want us to mail postcards for you or watch specific builders automatically.</p>
      <div class="compare-grid">
        <div class="plan-card">
          <div>
            <p class="bs-pts" style="color:var(--on-surface-muted);margin-bottom:4px;">Free live radar</p>
            <h3>Full board access</h3>
            <div class="plan-price">$0 <span>with email signup</span></div>
            <ul class="plan-list">
              <li>Exact street addresses, parcel pins, and county values across all {len(present_cities) or 3} Puget Sound areas</li>
              <li>Active WA L&amp;I business phones, tap-to-call links, and tailored intro text scripts</li>
              <li>Save permits, watch builders in your browser, print 4&times;6 postcards, and export CSVs</li>
            </ul>
          </div>
          <button class="btn secondary js-open-unlock" type="button">Unlock with email</button>
        </div>

        <div class="plan-card featured">
          <div>
            <p class="bs-pts" style="margin-bottom:4px;">No monthly subscription</p>
            <h3>Pay-per-postcard direct mail</h3>
            <div class="plan-price">$3 <span>/ printed &amp; mailed 4&times;6 card</span></div>
            <ul class="plan-list">
              <li>Pick 10 or 25 high-equity owner-builder or off-site investor permits in your ZIPs</li>
              <li>We print, address, stamp, and drop first-class 4&times;6 postcards in the mail for you</li>
              <li>Zero recurring fee; pay only for the batch you send when you want new bids</li>
            </ul>
          </div>
          <a class="btn" href="{html.escape(postcard_cta)}">Order a postcard batch</a>
        </div>

        <div class="plan-card pro">
          <div>
            <p class="bs-pts" style="color:var(--primary-soft);margin-bottom:4px;">For weekly bidders &amp; subs</p>
            <h3>Builder &amp; status-flip alerts</h3>
            <div class="plan-price">$49 <span>/ month, cancel anytime</span></div>
            <ul class="plan-list">
              <li><strong>Watched builders:</strong> get notified the day a GC you sub for pulls a new permit in any city</li>
              <li><strong>Status-flip triggers:</strong> instant alerts when permits move from Review to Fees Due or Approved</li>
              <li><strong>Capped trade seats:</strong> optional exclusive territory alerts so you are not fighting 20 bidders</li>
            </ul>
          </div>
          <a class="btn secondary" href="{html.escape(resolved_pro_cta)}">Join Pro waitlist</a>
        </div>
      </div>
    </section>

    <section aria-labelledby="browse-areas-heading" style="margin-top:40px;">
      <h2 class="section-title" id="browse-areas-heading">Browse local permit pages &amp; active builders</h2>
      <p class="section-sub" style="margin-bottom:12px;">Jump straight to market snapshots by city, trade, ZIP code, or active Washington business builders.</p>
      <div class="hub-groups">
        <div class="hub-group">
          <h3>Cities &amp; Counties</h3>
          <div class="browse-links">{city_chips}<a class="browse-chip" href="builders.html">Active WA Builders ({builder_count})</a></div>
        </div>
        <div class="hub-group">
          <h3>Popular Trade Feeds</h3>
          <div class="browse-links">{trade_chips}</div>
        </div>
        <div class="hub-group">
          <h3>Active ZIP Codes</h3>
          <div class="browse-links">{zip_chips}</div>
        </div>
      </div>
    </section>
  </div>
</main>

{_footer_html(contact_email)}

<dialog class="pc-dialog narrow" id="unlock-modal" closedby="any" aria-labelledby="unlock-modal-title">
  <div class="pc-head">
    <h2 id="unlock-modal-title">Unlock all {len(permits)} permit records</h2>
    <button class="btn ghost-light sm" id="unlock-close" type="button">Close</button>
  </div>
  <div class="pc-body">
    <p style="margin:0 0 14px;font-size:var(--text-meta);color:var(--on-surface-muted);">Enter your email to snap map pins to exact parcels and reveal street numbers, business owners, WA L&amp;I phone numbers, intro scripts, 4&times;6 postcards, and CSV exports.</p>
    <form id="modal-unlock-form">
      <div class="field-group" style="margin-bottom:12px;">
        <label for="modal-email">Work email</label>
        <input class="text-input" id="modal-email" name="email" type="email" required autocomplete="email" spellcheck="false" enterkeyhint="done" placeholder="you@company.com" data-error="modal-email-error">
        <div id="modal-email-error" class="field-error">Enter a valid work email like name@company.com.</div>
      </div>
      <div class="field-group" style="margin-bottom:14px;">
        <label for="modal-trade">Primary trade</label>
        <select class="select-input" id="modal-trade" name="trade">
          <option value="all">All building trades</option>
          <option value="adu">ADUs &amp; cottages</option>
          <option value="remodel">Remodels &amp; additions</option>
          <option value="commercial_ti">Commercial build-outs</option>
          <option value="hvac">HVAC &amp; mechanical</option>
          <option value="electrical">Electrical &amp; panels</option>
          <option value="foundation">Foundation &amp; concrete</option>
          <option value="roof">Roofing</option>
          <option value="plumbing">Plumbing</option>
        </select>
      </div>
      <button class="btn" type="submit" style="width:100%;">Unlock full access</button>
      <p class="unlock-fine">Free newsletter signup. Unsubscribe anytime in one click.</p>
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
const PHONE_ICON = {json.dumps(PHONE_SVG)};
const SMS_ICON = {json.dumps(SMS_SVG)};
const COPY_ICON = {json.dumps(COPY_SVG)};
const MAIL_ICON = {json.dumps(MAIL_SVG)};
const MAP_ICON = {json.dumps(MAP_SVG)};
const DOC_ICON = {json.dumps(DOC_SVG)};
const DL_ICON = {json.dumps(DOWNLOAD_SVG)};
const LOCK_ICON = {json.dumps(LOCK_SVG)};

const INITIAL_PAGE_SIZE = 8;
const LOAD_MORE_STEP = 10;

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
  }} catch (_e) {{
    return {{}};
  }}
}}

const savedJobs = loadSet("bf_saved_jobs");
const watchedGcs = loadSet("bf_watched_gcs");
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
  city: "",
  trade: "",
  ob: false,
  gc: false,
  greenlit: false,
  savedOnly: false,
  sort: "bidscore",
  q: "",
  visibleLimit: INITIAL_PAGE_SIZE,
  highlightedKey: ""
}};
let CURRENT = RAW_PERMITS.slice();
let activePostcardPermit = null;
let leafletMap = null;
let markersLayer = null;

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
  if (p.owner_builder) return ["type-ob", "signal-ob", "Owner-builder (no GC)", "#B8421A"];
  if (p.has_gc_phone) return ["type-gc", "signal-gc", "GC phone on file", "#16573D"];
  if ((p.tags || []).includes("pre_construction")) return ["type-plan", "signal-inv", "Early land use", "#1D4263"];
  if (p.absentee_owner) return ["type-plan", "signal-inv", "Off-site owner", "#1D4263"];
  return ["", "", "Active permit", "#102A23"];
}}

function syncUnlockUI() {{
  const unlocked = Boolean(memberEmail);
  const strip = document.getElementById("hero-unlock-box");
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
    navBtn.innerHTML = unlocked ? ("Unlocked: " + esc(memberEmail)) : (LOCK_ICON + " Unlock full access");
  }}
  const hint = document.getElementById("access-hint");
  if (hint) {{
    hint.textContent = unlocked
      ? "Full access unlocked. Map pins show exact parcels; open Permit & property details on any card for zoning and tax links."
      : "Two sample records are open. Sign up above to reveal exact addresses, business owners, and WA L&I phones.";
  }}
}}

function openUnlockModal() {{
  const dlg = document.getElementById("unlock-modal");
  if (dlg && typeof dlg.showModal === "function") {{
    dlg.showModal();
    const inp = document.getElementById("modal-email");
    if (inp) inp.focus();
  }}
}}

function handleNewsletterUnlock(emailVal, tradeVal) {{
  const clean = String(emailVal || "").trim().toLowerCase();
  if (!/^[^\\s@]+@[^\\s@]+\\.[^\\s@]+$/.test(clean)) return false;
  memberEmail = clean;
  try {{
    localStorage.setItem("bf_member_email", clean);
    if (tradeVal && tradeVal !== "all") localStorage.setItem("bf_member_trade", tradeVal);
  }} catch (_e) {{}}
  if (SIGNUP_ENDPOINT) {{
    try {{
      fetch(SIGNUP_ENDPOINT, {{
        method: "POST",
        headers: {{ "Content-Type": "application/json", "Accept": "application/json" }},
        body: JSON.stringify({{
          email: clean,
          trade: tradeVal || "all",
          source: "BuildFilings Live Index",
          _subject: "New BuildFilings newsletter signup (" + clean + ")",
          _captcha: "false"
        }})
      }}).catch(() => {{}});
    }} catch (_e) {{}}
  }}
  const dlg = document.getElementById("unlock-modal");
  if (dlg && dlg.open) dlg.close();
  syncUnlockUI();
  applyFilters(false);
  announce("Full permit access unlocked for " + clean + ".");
  return true;
}}

function focusPermitCard(key) {{
  const idx = CURRENT.findIndex(r => r.key === key);
  if (idx < 0) return;
  if (idx >= state.visibleLimit) {{
    state.visibleLimit = idx + 2;
  }}
  state.highlightedKey = key;
  render(CURRENT);
  const el = document.getElementById("card-" + key);
  if (el) {{
    el.scrollIntoView({{ behavior: "smooth", block: "center" }});
  }}
}}

function ensureMap() {{
  if (leafletMap || typeof window.L === "undefined") return Boolean(leafletMap);
  const container = document.getElementById("permit-map");
  if (!container) return false;
  container.innerHTML = "";
  leafletMap = window.L.map(container, {{ scrollWheelZoom: false }}).setView([47.49, -122.29], 10);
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
      color: "#FFFDF9",
      weight: 2,
      opacity: 1,
      fillOpacity: 0.9
    }});
    const head = priv ? esc(priv.title) : esc(p.masked_title);
    const areaNote = priv ? "" : '<div style="color:#47524E;margin-top:2px;">Approximate neighborhood pin (unlock for exact parcel)</div>';
    const budgetLine = "Budget: <strong>" + fmtMoney(p.valuation) + "</strong> &middot; Parcel: <strong>" + fmtMoney(p.assessed_value) + "</strong>";
    const btnHtml = priv
      ? '<button class="btn secondary sm map-pop-btn" type="button" data-jump-key="' + esc(p.key) + '">Jump to permit card</button>'
      : '<button class="btn sm map-pop-btn js-map-unlock" type="button">Unlock exact address</button>';
    marker.bindPopup(
      '<div style="min-width:210px;">'
      + '<div style="font-weight:700;color:#102A23;margin-bottom:3px;">BidScore ' + Number(p.lead_score) + ' &middot; ' + esc(sigLabel) + '</div>'
      + '<div style="font-weight:700;margin-bottom:4px;">' + head + '</div>'
      + '<div>' + budgetLine + '</div>'
      + areaNote
      + btnHtml
      + '</div>'
    );
    marker.on("popupopen", ev => {{
      const pop = ev.popup.getElement();
      if (!pop) return;
      const jump = pop.querySelector("[data-jump-key]");
      if (jump) jump.addEventListener("click", () => focusPermitCard(jump.getAttribute("data-jump-key")));
      const unl = pop.querySelector(".js-map-unlock");
      if (unl) unl.addEventListener("click", openUnlockModal);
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
  const cities = new Set(rows.map(r => r.city).filter(Boolean)).size;
  const moneyStr = totalV > 0 ? (" totaling " + fmtShortMoney(totalV)) : "";
  sumEl.textContent = rows.length + " matching filings" + moneyStr + " across " + (cities || 1)
    + (cities === 1 ? " area" : " Puget Sound areas")
    + " (" + obC + " owner-builder, " + gcC + " with WA L&I business phones).";
}}

function render(rows) {{
  const unlocked = Boolean(memberEmail);
  rows = rows.slice().sort((a, b) => {{
    if (!unlocked) {{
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
    if (state.sort === "owner_equity") {{
      return ((b.owner_builder ? 1 : 0) - (a.owner_builder ? 1 : 0)) || (b.assessed_value - a.assessed_value) || (b.lead_score - a.lead_score);
    }}
    if (state.sort === "budget") return (b.valuation - a.valuation) || (b.assessed_value - a.assessed_value);
    if (state.sort === "property") return (b.assessed_value - a.assessed_value) || (b.valuation - a.valuation);
    return (b.lead_score - a.lead_score) || (b.valuation - a.valuation) || (b.assessed_value - a.assessed_value);
  }});
  CURRENT = rows;
  updateSavedPillCount();
  updateTradeSummary(rows);
  updateMap(rows);

  const visibleRows = rows.slice(0, state.visibleLimit);
  const el = document.getElementById("permit-ledger");
  const mc = document.getElementById("match-count");
  const dl = document.getElementById("dl-filtered");
  const pager = document.getElementById("pager-bar");
  const pagerStatus = document.getElementById("pager-status");
  const btnMore = document.getElementById("btn-load-more");
  const btnAll = document.getElementById("btn-show-all");

  if (unlocked) {{
    mc.textContent = "Showing " + visibleRows.length + " of " + rows.length + " matched permits";
    dl.innerHTML = DL_ICON + " Export CSV (" + rows.length + ")";
  }} else {{
    const openCount = rows.filter(r => r.sample).length;
    const lockedCount = rows.length - openCount;
    mc.textContent = "Showing " + visibleRows.length + " of " + rows.length + " active permits (" + openCount + " open, " + lockedCount + " locked)";
    dl.innerHTML = LOCK_ICON + " Unlock CSV (" + rows.length + ")";
  }}

  if (pager) {{
    const remaining = rows.length - visibleRows.length;
    pager.hidden = remaining <= 0;
    if (pagerStatus) pagerStatus.textContent = "Showing " + visibleRows.length + " of " + rows.length + " matched permits";
    if (btnMore) btnMore.textContent = "Show " + Math.min(LOAD_MORE_STEP, remaining) + " more permits";
    if (btnAll) btnAll.textContent = "Show all (" + rows.length + ")";
  }}

  if (!visibleRows.length) {{
    el.innerHTML = '<div class="job-card"><strong>No permits matched those filters.</strong><p class="job-desc" style="margin-top:6px;">Select Reset above or switch to All trades.</p></div>';
    return;
  }}

  el.innerHTML = visibleRows.map((p, idx) => {{
    const [cardCls, sigCls, sigLabel] = signalFor(p);
    const loc = (p.city + " " + p.zip).trim();
    const priv = getPriv(p);
    const isOpen = Boolean(priv);
    const saved = savedJobs.has(p.key);
    const hlCls = state.highlightedKey === p.key ? " is-highlighted" : "";
    const scoreTier = p.lead_score >= 75 ? "tier-top" : (p.lead_score >= 55 ? "tier-strong" : "tier-std");
    const scorePill = p.lead_score > 0 ? '<span class="score-badge ' + scoreTier + '">BidScore ' + Number(p.lead_score) + '</span>' : "";
    const factorsHtml = (p.score_factors && p.score_factors.length)
      ? '<p class="score-reasons">Ranked for: ' + p.score_factors.map(f => esc(f)).join(" &middot; ") + '</p>'
      : "";

    const lotBits = [];
    if (p.lot_sqft > 0) lotBits.push(Number(p.lot_sqft).toLocaleString("en-US") + " sq ft");
    if (p.zoning) lotBits.push("Zone " + esc(p.zoning));
    const lotRow = lotBits.length ? '<div class="money-row tabular">' + lotBits.join(" &middot; ") + '</div>' : "";

    const metaParts = [];
    if (loc) metaParts.push('<span class="meta-loc tabular">' + esc(loc) + '</span>');
    if (sigLabel) metaParts.push(sigCls ? ('<span class="' + sigCls + '">' + sigLabel + '</span>') : ('<span>' + sigLabel + '</span>'));
    if (!unlocked && p.sample) metaParts.push('<span class="signal-sample">Open sample</span>');

    if (!isOpen) {{
      if (p.greenlit && p.status) metaParts.push('<span class="signal-stage">' + esc(p.status) + '</span>');
      const metaJoined = metaParts.join(' <span class="meta-sep" aria-hidden="true">&middot;</span> ');
      const shieldBits = [
        '<span class="shield-item">' + LOCK_ICON
        + ' <span>Address: <span class="blur-mask" aria-hidden="true">14208</span> ' + esc(p.masked_street)
        + '<span class="visually-hidden"> (house number hidden until email unlock)</span></span></span>'
      ];
      if (p.has_gc_phone) {{
        const areaSr = p.phone_area ? ("Area code " + esc(p.phone_area) + " ") : "";
        shieldBits.push(
          '<span class="shield-item">' + PHONE_ICON
          + ' <span aria-hidden="true">' + esc(p.masked_phone) + '</span>'
          + '<span class="visually-hidden">' + areaSr + 'WA L&amp;I business phone hidden until email unlock</span></span>'
        );
      }} else if (p.owner_builder) {{
        shieldBits.push('<span class="shield-item">' + LOCK_ICON + ' <span>Business owner &amp; mailing address hidden</span></span>');
      }} else {{
        shieldBits.push('<span class="shield-item">' + LOCK_ICON + ' <span>Permit link &amp; contacts hidden</span></span>');
      }}

      return '<article class="job-card ' + cardCls + ' is-shielded' + hlCls + '" id="card-' + esc(p.key) + '">'
        + '<div class="job-top">'
        +   '<div class="job-meta-line">' + scorePill + metaJoined + '</div>'
        +   '<span class="window-label">' + esc(p.action_window) + '</span>'
        + '</div>'
        + '<div class="job-body">'
        +   '<div>'
        +     '<h3 class="job-title">' + esc(p.masked_title) + '</h3>'
        +     factorsHtml
        +     '<p class="job-why">' + esc(p.masked_why) + '</p>'
        +     '<p class="job-desc">' + esc(p.masked_summary) + '</p>'
        +   '</div>'
        +   '<div class="money-col">'
        +     '<div class="money-row">Estimated budget<strong>' + fmtMoney(p.valuation) + '</strong></div>'
        +     '<div class="money-row">County parcel value<strong>' + fmtMoney(p.assessed_value) + '</strong></div>'
        +     lotRow
        +   '</div>'
        + '</div>'
        + '<div class="shield-bar">'
        +   '<div class="shield-items">' + shieldBits.join("") + '</div>'
        +   '<div style="display:flex;gap:8px;flex-wrap:wrap;">'
        +     '<button class="btn text-action sm js-save-job" type="button" aria-pressed="' + (saved ? "true" : "false") + '" data-key="' + esc(p.key) + '">' + (saved ? 'Saved &#10003;' : 'Save') + '</button>'
        +     '<button class="btn sm js-open-unlock" type="button">' + LOCK_ICON + ' Unlock full record</button>'
        +   '</div>'
        + '</div>'
        + '</article>';
    }}

    const watched = isWatchedContractor(p);
    if (watched) metaParts.push('<span class="signal-gc">Watched Builder</span>');
    if (p.greenlit && p.status) metaParts.push('<span class="signal-stage">' + esc(p.status) + '</span>');
    const metaJoined = metaParts.join(' <span class="meta-sep" aria-hidden="true">&middot;</span> ');

    const actions = [];
    if (priv.gc_phone) {{
      actions.push('<a class="btn call sm" href="tel:' + esc(priv.gc_phone) + '">' + PHONE_ICON + ' Call ' + esc(priv.gc_phone) + '</a>');
    }}
    if (priv.sms_url) {{
      actions.push('<a class="btn secondary sm" href="' + esc(priv.sms_url) + '">' + SMS_ICON + ' Text GC</a>');
    }}
    actions.push('<button class="btn secondary sm js-copy-script" type="button" data-idx="' + idx + '">' + COPY_ICON + ' Copy Intro Script</button>');
    if (priv.address || priv.mailing_address) {{
      actions.push('<button class="btn text-action sm js-open-postcard" type="button" data-idx="' + idx + '">' + MAIL_ICON + ' Preview 4&times;6 Postcard</button>');
    }}
    if (priv.contractor && !p.owner_builder) {{
      actions.push('<button class="btn text-action sm js-watch-gc" type="button" aria-pressed="' + (watched ? "true" : "false") + '" data-gc="' + esc(priv.contractor) + '">' + (watched ? 'Watching Builder &#10003;' : '+ Watch Builder') + '</button>');
    }}
    actions.push('<button class="btn text-action sm js-save-job" type="button" aria-pressed="' + (saved ? "true" : "false") + '" data-key="' + esc(p.key) + '">' + (saved ? 'Saved &#10003;' : 'Save Job') + '</button>');
    if (priv.maps_url) {{
      actions.push('<a class="btn text-action sm" href="' + esc(priv.maps_url) + '" target="_blank" rel="noopener">' + MAP_ICON + ' Street View</a>');
    }}
    actions.push('<a class="btn text-action sm" href="' + esc(priv.url || "#") + '" target="_blank" rel="noopener">' + DOC_ICON + ' City Permit</a>');

    const details = [];
    if (priv.id) details.push(["Permit Number", esc(priv.id)]);
    if (p.status) details.push(["City Status", esc(p.status)]);
    if (priv.address) details.push(["Job Site Address", esc((priv.address + ", " + p.city + " " + p.zip).trim())]);
    if (priv.owner_name) details.push(["Entity / Business Owner", esc(priv.owner_name)]);
    if (priv.contractor) details.push(["Listed Contractor / Applicant", esc(priv.contractor)]);
    if (priv.gc_license) details.push(["WA L&I License #", esc(priv.gc_license)]);
    if (priv.mailing_address) details.push(["Tax Mailing Address", esc(priv.mailing_address)]);
    if (p.lot_sqft > 0) details.push(["Lot Size", Number(p.lot_sqft).toLocaleString("en-US") + " sq ft"]);
    if (p.zoning) details.push(["Zoning Code", esc(p.zoning)]);
    if (p.present_use) details.push(["Property Type", esc(p.present_use)]);
    if (p.nice_tags) details.push(["Trades", esc(p.nice_tags)]);
    if (priv.assessor_url) details.push(["County Tax Record", '<a href="' + esc(priv.assessor_url) + '" target="_blank" rel="noopener">Open County Assessor</a>']);

    const dncNote = priv.gc_phone ? '<div class="dnc-note">Phone from active WA L&amp;I public business registry. Not DNC-scrubbed; manual B2B inquiries only.</div>' : "";

    return '<article class="job-card ' + cardCls + hlCls + '" id="card-' + esc(p.key) + '">'
      + '<div class="job-top">'
      +   '<div class="job-meta-line">' + scorePill + metaJoined + '</div>'
      +   '<span class="window-label">' + esc(p.action_window) + '</span>'
      + '</div>'
      + '<div class="job-body">'
      +   '<div>'
      +     '<h3 class="job-title"><a href="' + esc(priv.url || "#") + '" target="_blank" rel="noopener">' + esc(priv.title) + '</a></h3>'
      +     factorsHtml
      +     '<p class="job-why">' + esc(priv.why) + '</p>'
      +     '<p class="job-desc">' + esc(priv.summary) + '</p>'
      +   '</div>'
      +   '<div class="money-col">'
      +     '<div class="money-row">Estimated budget<strong>' + fmtMoney(p.valuation) + '</strong></div>'
      +     '<div class="money-row">County parcel value<strong>' + fmtMoney(p.assessed_value) + '</strong></div>'
      +     lotRow
      +   '</div>'
      + '</div>'
      + '<div class="job-actions">' + actions.join("") + '</div>'
      + dncNote
      + '<details class="more-details">'
      +   '<summary>Permit &amp; property details</summary>'
      +   '<dl class="detail-grid">' + details.map(([k, v]) => '<div class="detail-item"><dt>' + k + '</dt><dd class="tabular">' + v + '</dd></div>').join("") + '</dl>'
      + '</details>'
      + '</article>';
  }}).join("");

  el.querySelectorAll(".js-open-unlock").forEach(btn => btn.addEventListener("click", openUnlockModal));
  el.querySelectorAll(".js-copy-script").forEach(btn => {{
    btn.addEventListener("click", () => {{
      const priv = getPriv(visibleRows[Number(btn.dataset.idx)]);
      if (priv && navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(priv.outreach_script || "");
      btn.textContent = "Copied Intro Script";
      announce("Intro script copied to clipboard.");
      setTimeout(() => {{ btn.innerHTML = COPY_ICON + " Copy Intro Script"; }}, 1800);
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
  document.getElementById("pc-preview-mount").innerHTML =
    '<div class="pc-card-preview" style="background:#102A23;color:#FFFDF9;padding:22px;">'
    + '<div style="color:#F4C4A8;font-size:14px;font-weight:700;">Local ' + esc(p.city || "Puget Sound") + ' builder</div>'
    + '<div style="font-family:var(--serif);font-size:1.25rem;font-weight:700;margin:8px 0 10px;">Planning work at ' + esc(site) + '?</div>'
    + '<p style="margin:0 0 14px;font-size:0.875rem;color:rgba(255,253,249,0.88);">We saw the permit filing for your property. We are a licensed crew working nearby and can give you a clear second quote or take on a phase you have not booked yet.</p>'
    + '<div style="background:#B8421A;color:#FFFDF9;display:inline-block;padding:7px 12px;border-radius:6px;font-size:0.875rem;font-weight:700;">' + esc(co) + ' | ' + esc(contact) + '</div>'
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
    openUnlockModal();
    return;
  }}
  const cols = ["city","zip","status","title","owner_builder","owner_name","contractor","gc_phone","gc_license","address","mailing_address","valuation","assessed_value","lot_sqft","zoning","nice_tags","outreach_script","url","assessor_url","maps_url"];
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

function applyFilters(resetPage = true) {{
  if (resetPage) {{
    state.visibleLimit = INITIAL_PAGE_SIZE;
    state.highlightedKey = "";
  }}
  const q = state.q.trim().toLowerCase();
  render(RAW_PERMITS.filter(p => {{
    if (state.city && p.city !== state.city) return false;
    if (state.trade && !(p.tags || []).includes(state.trade)) return false;
    if (state.ob && !p.owner_builder) return false;
    if (state.gc && !p.has_gc_phone) return false;
    if (state.greenlit && !p.greenlit) return false;
    if (state.savedOnly && !isSavedOrWatched(p)) return false;
    if (q) {{
      const priv = getPriv(p);
      const hayParts = [p.city, p.zip, p.masked_street, p.masked_title, p.masked_summary, p.nice_tags, p.status];
      if (priv) hayParts.push(priv.address, priv.title, priv.owner_name, priv.contractor, priv.summary);
      if (!hayParts.join(" ").toLowerCase().includes(q)) return false;
    }}
    return true;
  }}));
}}

document.getElementById("hero-unlock-form").addEventListener("submit", e => {{
  e.preventDefault();
  handleNewsletterUnlock(document.getElementById("hero-email").value, document.getElementById("hero-trade").value);
}});
document.getElementById("modal-unlock-form").addEventListener("submit", e => {{
  e.preventDefault();
  handleNewsletterUnlock(document.getElementById("modal-email").value, document.getElementById("modal-trade").value);
}});
document.getElementById("nav-unlock-btn").addEventListener("click", () => {{
  if (memberEmail) {{
    document.getElementById("jobs").scrollIntoView({{ behavior: "smooth" }});
  }} else {{
    openUnlockModal();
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
document.getElementById("hero-dl-btn").addEventListener("click", exportFilteredCsv);
document.getElementById("dl-filtered").addEventListener("click", exportFilteredCsv);
document.querySelectorAll(".js-open-unlock").forEach(btn => btn.addEventListener("click", openUnlockModal));
document.getElementById("unlock-close").addEventListener("click", () => document.getElementById("unlock-modal").close());
document.getElementById("pc-sender-name").addEventListener("input", renderPostcardPreview);
document.getElementById("pc-sender-contact").addEventListener("input", renderPostcardPreview);
document.getElementById("pc-close").addEventListener("click", () => document.getElementById("postcard-modal").close());
document.getElementById("pc-cancel").addEventListener("click", () => document.getElementById("postcard-modal").close());
document.getElementById("pc-print").addEventListener("click", () => window.print());

document.getElementById("toggle-map-btn").addEventListener("click", e => {{
  const mapEl = document.getElementById("permit-map");
  const hiding = !mapEl.hidden;
  mapEl.hidden = hiding;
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
document.getElementById("chk-ob").addEventListener("change", e => {{
  state.ob = e.currentTarget.checked;
  applyFilters(true);
}});
document.getElementById("chk-gc").addEventListener("change", e => {{
  state.gc = e.currentTarget.checked;
  applyFilters(true);
}});
document.getElementById("chk-greenlit").addEventListener("change", e => {{
  state.greenlit = e.currentTarget.checked;
  applyFilters(true);
}});
document.getElementById("chk-saved").addEventListener("change", e => {{
  state.savedOnly = e.currentTarget.checked;
  applyFilters(true);
}});
document.getElementById("f-search").addEventListener("input", e => {{
  state.q = e.target.value;
  applyFilters(true);
}});
document.getElementById("f-sort").addEventListener("change", e => {{
  state.sort = e.target.value;
  applyFilters(false);
}});
document.getElementById("f-reset").addEventListener("click", () => {{
  state.city = ""; state.trade = ""; state.ob = false; state.gc = false; state.greenlit = false; state.savedOnly = false; state.sort = "bidscore"; state.q = "";
  state.visibleLimit = INITIAL_PAGE_SIZE; state.highlightedKey = "";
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
  applyFilters(true);
  announce("Filters reset.");
}});

syncUnlockUI();
render(RAW_PERMITS);
window.addEventListener("load", () => updateMap(CURRENT));
</script>
</body>
</html>
"""


def _compute_market_stats(permits: list[dict], heading: str) -> dict:
    """Compute unique, live data-driven local market stats and FAQs for programmatic SEO pages."""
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

    zip_phrase = f" Most filings are concentrated in ZIP codes {', '.join(zips)}." if zips else ""
    trade_phrase = f" Top active scopes include {', '.join(trades)}." if trades else ""
    stage_phrase = f" Common permit stages right now are {' and '.join(stages)}." if stages else ""
    val_phrase = (
        f"Median listed project budget is ${med_val:,.0f} across {len(vals)} filings with published valuations."
        if vals
        else "Several filings leave project valuation blank on the city portal, so BidScore weights county parcel equity instead."
    )
    parcel_phrase = (
        f" Average county assessed parcel value is ${avg_assessed:,.0f}."
        if avg_assessed > 0
        else ""
    )

    brief = (
        f"BuildFilings currently indexes {len(permits)} active permits for {heading}. "
        f"{val_phrase}{parcel_phrase} {ob_count} filings ({ob_pct}%) are owner-builder permits with no general contractor listed, "
        f"and {gc_count} are matched to active Washington L&I business phone numbers.{zip_phrase}{trade_phrase}{stage_phrase}"
    )

    faqs = [
        (
            f"How many active filings are listed under {heading}?",
            f"There are currently {len(permits)} active permits indexed for {heading}"
            + (f", totaling ${total_val:,.0f} in listed project value." if total_val > 0 else ".")
            + f" {ob_count} are owner-builder filings and {gc_count} have matched WA L&I business contractor phones.",
        ),
        (
            f"What property values and budgets are typical for {heading}?",
            (f"The median listed project budget is ${med_val:,.0f}" if vals else "Many municipal filings omit raw budget estimates")
            + (f", on parcels with an average county tax assessment of ${avg_assessed:,.0f}." if avg_assessed > 0 else ".")
            + (f" Top active ZIP codes right now are {', '.join(zips)}." if zips else ""),
        ),
        (
            f"How do local trade contractors reach decision-makers on {heading}?",
            "Open two live samples directly on this page or join the free BuildFilings newsletter to unlock exact street numbers, "
            "county tax mailing addresses for 4x6 owner postcards, and active WA L&I business phone numbers. "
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
            {
                "@type": "CollectionPage",
                "name": title,
                "description": description,
                "url": canonical,
                "numberOfItems": len(permits),
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": breadcrumbs,
            },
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
  <div class="wrap">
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
    """Group permits by verified public business entity contractors only (zero private individuals)."""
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
    title = "Active Puget Sound General Contractors & Builders | BuildFilings"
    description = (
        f"Directory of {len(builders)} active Washington business builders and contractors currently pulling building permits "
        "across Seattle, Bellevue, Kirkland, Tacoma, Kent, and Pierce County."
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
{_header_html(is_index=False)}
<main id="main-content" tabindex="-1">
  <div class="wrap">
    <nav class="breadcrumb" aria-label="Breadcrumb">
      <a href="index.html">Puget Sound Permits</a>
      <span aria-hidden="true">/</span>
      <span>Active WA Builders</span>
    </nav>
    <div class="masthead">
      <h1>Active Puget Sound business builders</h1>
      <p class="masthead-sub">
        Public business entities currently pulling building permits across Seattle, the Eastside, and South Sound. Private homeowner names and individual principals are excluded; active WA L&amp;I business phones unlock free on the main board.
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


def _render_builder_detail(b: dict, base_url: str, contact_email: str) -> str:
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
        _job_card_html(p, locked=True, is_sample=False, unlock_href="index.html#unlock")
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
  <div class="wrap">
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
        Public business contractor profile compiled from municipal permit feeds and active WA L&amp;I business registrations. Subcontractors can watch this builder on the main board to catch new filings early.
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
  <div class="wrap">
    <h1 style="margin-bottom:18px;">{html.escape(heading)}</h1>
    <div class="legal-panel">{body_html}</div>
  </div>
</main>
{_footer_html(contact_email)}
</body>
</html>
"""


def ping_indexnow(base_url: str, urls: list[str], key: str) -> bool:
    """Notify Bing / IndexNow search engines after rebuilding public pages."""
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
    """Generate interactive mapped & paginated index.html, legal pages, city/trade/ZIP pages, WA builder directory, sitemap.xml, and robots.txt."""
    out_dir.mkdir(parents=True, exist_ok=True)
    contact = (contact_email or get_settings().admin_email or "").strip()

    legacy_csv = out_dir / "buildfilings_puget_sound.csv"
    if legacy_csv.exists():
        legacy_csv.unlink()

    by_city: dict[str, list[dict]] = defaultdict(list)
    by_city_zip: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for p in permits:
        city = (p.get("city") or p.get("source") or "").strip().title()
        if city:
            by_city[city].append(p)
            z = re.sub(r"\D", "", str(p.get("zip") or ""))[:5]
            if len(z) == 5:
                by_city_zip[(city, z)].append(p)

    # Tuple: (filename, page_title, heading, city_label, city_href, kind, rows)
    pages_spec: list[tuple[str, str, str, str, str, str, list[dict]]] = []
    for city in sorted(by_city):
        city_permits = by_city[city]
        city_fname = f"{_slug(city)}-building-permits.html"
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
            if matched:
                pages_spec.append(
                    (
                        f"{_slug(city)}-{_slug(trade_key)}-permits.html",
                        f"{city} {trade_label} Permits | BuildFilings",
                        f"{city}: {trade_label}",
                        city,
                        city_fname,
                        "trade",
                        matched,
                    )
                )
    for (city, z), z_rows in sorted(by_city_zip.items()):
        if len(z_rows) >= 2:
            city_fname = f"{_slug(city)}-building-permits.html"
            pages_spec.append(
                (
                    f"{_slug(city)}-{z}-permits.html",
                    f"{city} {z} Building Permits | BuildFilings",
                    f"Building permits in {city} ({z})",
                    city,
                    city_fname,
                    "zip",
                    z_rows,
                )
            )

    city_links = [(f, c) for f, _t, _h, c, _cf, k, _r in pages_spec if k == "city"]
    trade_links = [(f, h) for f, _t, h, _c, _cf, k, _r in pages_spec if k == "trade"]
    zip_links = [(f, h) for f, _t, h, _c, _cf, k, _r in pages_spec if k == "zip"]
    nav_links = [(f, h) for f, _t, h, _c, _cf, _k, _r in pages_spec]
    written: list[Path] = []

    for fname, page_title, heading, city_label, city_href, _kind, rows in pages_spec:
        html_str = _render_subpage(
            title=page_title,
            description=f"{len(rows)} active {heading} filings matched with county parcel values, BidScore rankings, and active WA L&I business phones.",
            heading=heading,
            city_label=city_label,
            city_href=city_href,
            permits=rows,
            base_url=base_url,
            canonical_file=fname,
            nav_links=[(f, l) for f, l in nav_links if f != fname],
            cta_url=cta_url,
            contact_email=contact,
        )
        p = out_dir / fname
        p.write_text(html_str, encoding="utf-8")
        written.append(p)

    # Programmatic Active WA Business Builders directory (strictly business entities, zero individual PII)
    builders = _collect_business_builders(permits)
    builders_hub_path = out_dir / "builders.html"
    builders_hub_path.write_text(_render_builders_hub(builders, base_url, contact), encoding="utf-8")
    written.append(builders_hub_path)

    builder_files: list[str] = []
    for b in builders[:40]:
        bp = out_dir / b["file"]
        bp.write_text(_render_builder_detail(b, base_url, contact), encoding="utf-8")
        written.append(bp)
        builder_files.append(b["file"])

    idx_html = _render_interactive_index(
        permits=permits,
        base_url=base_url,
        city_links=city_links,
        trade_links=trade_links,
        zip_links=zip_links,
        builder_count=len(builders),
        cta_url=cta_url,
        contact_email=contact,
    )
    idx_path = out_dir / "index.html"
    idx_path.write_text(idx_html, encoding="utf-8")
    written.append(idx_path)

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
            "<p><strong>1. What we collect.</strong> We do not run ad trackers or sell visitor data. When you enter your email to unlock full permit records, we store your email address and selected trade.</p>"
            "<p><strong>2. How we use it.</strong> We send permit updates and answer support replies. We never sell or rent subscriber emails.</p>"
            "<p><strong>3. Public data &amp; personal privacy hygiene.</strong> Permit filings, property assessments, and active business contractor registrations come from public City of Seattle, City of Bellevue, City of Kirkland, City of Tacoma, City of Kent, Pierce County, King County Assessor, Pierce County Assessor, and Washington State L&amp;I open-data portals. We filter out private homeowner personal names and individual principal names so only business entity records and property addresses are displayed.</p>"
            f"<p><strong>4. Opt-out &amp; listing removal.</strong> Email {contact_line} anytime to unsubscribe, delete your email, or request prompt removal of a specific listing or phone number.</p>",
            contact,
        ),
        encoding="utf-8",
    )
    written.append(privacy_path)

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    urls = (
        [
            f"{base_url.rstrip('/')}/index.html",
            f"{base_url.rstrip('/')}/builders.html",
            f"{base_url.rstrip('/')}/terms.html",
            f"{base_url.rstrip('/')}/privacy.html",
        ]
        + [f"{base_url.rstrip('/')}/{f}" for f, *_ in pages_spec]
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
    robots_path.write_text(f"User-agent: *\nAllow: /\nSitemap: {base_url.rstrip('/')}/sitemap.xml\n", encoding="utf-8")
    written.append(robots_path)

    key = (indexnow_key or get_settings().indexnow_key or "").strip()
    if key:
        key_file = out_dir / f"{key}.txt"
        key_file.write_text(key, encoding="utf-8")
        written.append(key_file)
        if ping_search:
            ping_indexnow(base_url, urls, key)
    return written
