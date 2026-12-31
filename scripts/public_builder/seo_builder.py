"""BuildFilings Public Permit Explorer & SEO Site Generator.

Daylight PNW Architectural Blueprint directory-index UI paired with an
ExploreDrop-style newsletter gate:
  - Canonical tokens from DESIGN.md (Fraunces + Plus Jakarta Sans + tabular-nums,
    strict 3-size body scale, WCAG AA contrast across every component pair)
  - Directory-index utility layout opening directly into live filterable permits
    with connected radio/checkbox segmented controls and BidScore (0-100) ranking
  - Modern native web patterns: <dialog closedby="any"> with Safari fallback and
    pure-CSS overscroll-behavior scroll-lock, content-visibility: auto on off-screen
    cards, container queries, :user-invalid post-interaction validation, and
    assistive-tech-safe shielding on locked records
"""
from __future__ import annotations

import base64
import html
import json
import re
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from .config import get_settings
from .live_sources import filter_business_entity_name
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
    .job-title a, .detail-item a { display: inline-flex; align-items: center; min-height: 48px; min-width: 48px; }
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
    z-index: 100;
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
    z-index: 30;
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

  /* Directory-Index Utility Masthead (opens directly into live permits) */
  main { padding: 24px 0 64px; }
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

  .masthead {
    padding-bottom: 18px;
    margin-bottom: 18px;
    border-bottom: 1px solid var(--outline);
  }
  .masthead-sub {
    font-size: var(--text-body);
    color: var(--on-surface-muted);
    margin: 0 0 16px;
    max-width: 65ch;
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
    margin-bottom: 12px;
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
    max-width: 65ch;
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

  /* Filter Workbench with Non-Button Segmented Controls */
  .section-sub {
    color: var(--on-surface-muted);
    margin: 0 0 18px;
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
    min-width: 56px;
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

  /* Shielded Contact Strip (hairline divider, no nested boxes, a11y-safe blur) */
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

  /* BidScore Explainer Band */
  .bidscore-band {
    margin-top: 40px;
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

  /* Access Tiers Section */
  .compare-section { margin-top: 40px; }
  .compare-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 20px;
    margin-top: 16px;
  }
  @media (max-width: 780px) { .compare-grid { grid-template-columns: 1fr; } }
  .plan-card {
    background: var(--surface-card);
    border: 1px solid var(--outline);
    border-radius: var(--radius-lg);
    padding: 24px 26px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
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
    padding-left: 20px;
    color: var(--on-surface);
    font-size: var(--text-body);
    line-height: 1.55;
  }
  .plan-list li { margin-bottom: 6px; }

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

  .browse-links { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }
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


def _slug(s: str) -> str:
    return s.lower().replace("_", "-").replace(" ", "-")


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
        <a href="index.html#bidscore">BidScore</a>
        <a href="index.html#plans">Access</a>
        <a href="terms.html">Terms</a>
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
      <a href="{html.escape(removal_href)}">Request listing removal</a>
      <a href="terms.html">Terms</a>
      <a href="privacy.html">Privacy</a>
    </div>
  </div>
</footer>"""


def _job_card_html(p: dict, *, locked: bool = False, is_sample: bool = False, unlock_href: str = "index.html#unlock") -> str:
    card_cls, sig_cls, sig_label = _opportunity_badge(p)
    val = float(p.get("valuation") or 0)
    assessed = float(p.get("assessed_value") or 0)
    val_str = f"${val:,.0f}" if val > 0 else "Unlisted"
    assessed_str = f"${assessed:,.0f}" if assessed > 0 else "Unlisted"
    city = html.escape(str(p.get("city") or ""))
    zipcode = html.escape(str(p.get("zip") or ""))
    loc_label = f"{city} {zipcode}".strip()
    stage = html.escape(str(p.get("status") or "Active"))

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

        return f"""<article class="job-card {card_cls} is-shielded">
  <div class="job-top">
    <div class="job-meta-line">{score_pill}{meta_joined}</div>
    <span class="job-stage">{stage}</span>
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

    return f"""<article class="job-card {card_cls}">
  <div class="job-top">
    <div class="job-meta-line">{score_pill}{meta_joined}</div>
    <span class="job-stage">{stage}</span>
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


def _render_interactive_index(
    *,
    permits: list[dict],
    base_url: str,
    nav_links: list[tuple[str, str]],
    cta_url: str = "",
    contact_email: str = "",
) -> str:
    title = "BuildFilings | Puget Sound Building Permits & Contractor Contacts"
    description = (
        "Live index of building permits across Seattle, Bellevue, Kirkland, Tacoma, Kent, and Pierce County "
        "with county property values, owner-builder flags, and Washington L&I contractor contacts."
    )
    json_ld = json.dumps({
        "@context": "https://schema.org",
        "@type": "WebApplication",
        "name": "BuildFilings",
        "description": description,
        "url": f"{base_url.rstrip('/')}/index.html",
        "applicationCategory": "BusinessApplication",
    })

    ob_count = sum(1 for p in permits if p.get("owner_builder"))
    gc_phone_count = sum(1 for p in permits if p.get("gc_phone"))
    greenlit_count = sum(1 for p in permits if _is_greenlit_status(p))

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

    resolved_pro_cta = (cta_url or get_settings().cta_url or "").strip()
    if not resolved_pro_cta:
        if contact_email:
            subj = urllib.parse.quote("BuildFilings Pro Alerts Waitlist")
            body = urllib.parse.quote(
                "Hi,\n\nAdd me to the Pro Alerts list.\n\nMy trade:\nTarget cities or ZIP codes:\nBuilders I want to watch:\n"
            )
            resolved_pro_cta = f"mailto:{contact_email}?subject={subj}&body={body}"
        else:
            resolved_pro_cta = "#unlock"

    js_records = []
    for idx, p in enumerate(ordered_permits):
        pid = str(p.get("id") or f"P-{idx}")
        is_sample = pid in sample_ids
        script_txt = str(p.get("outreach_script") or synthesize_outreach_script(p))
        sms_txt = str(p.get("sms_url") or format_sms_href(str(p.get("gc_phone") or ""), script_txt))
        entity_owner = filter_business_entity_name(str(p.get("owner_name") or ""))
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
        }
        rec = {
            "key": f"r{idx}",
            "sample": is_sample,
            "lead_score": int(p.get("lead_score") or 0),
            "score_factors": list(p.get("score_factors") or bidscore_factors(p)),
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
        _job_card_html(p, locked=(str(p.get("id") or "") not in sample_ids), is_sample=(str(p.get("id") or "") in sample_ids), unlock_href="#unlock")
        for p in ordered_permits[:12]
    )
    related = "".join(
        f'<a class="browse-chip" href="{html.escape(href)}">{html.escape(label)}</a>'
        for href, label in nav_links[:24]
    )
    signup_endpoint = f"https://formsubmit.co/ajax/{urllib.parse.quote(contact_email)}" if contact_email else ""

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(description)}">
<link rel="canonical" href="{html.escape(base_url.rstrip('/') + '/index.html')}">
{FONT_HEAD}
<script type="application/ld+json">{json_ld}</script>
<style>{SHARED_CSS}</style>
</head>
<body>
{_header_html(is_index=True)}

<main id="main-content" tabindex="-1">
  <div class="wrap">
    <div class="masthead" id="unlock">
      <h1>Puget Sound building permits</h1>
      <p class="masthead-sub">
        Active filings across Seattle, the Eastside, and South Sound, ranked by <strong>BidScore (0–100)</strong> with county property equity and WA L&amp;I business phones.
      </p>

      <div class="unlock-strip" id="hero-unlock-box">
        <div id="hero-locked-view">
          <div class="unlock-strip-head">
            <div>
              <h2>Unlock all {len(permits)} full records free</h2>
              <p class="unlock-strip-copy">Two open samples sit below. Join our free newsletter to reveal exact street numbers, business owners, WA L&amp;I phones, intro scripts, 4&times;6 postcards, and CSV exports.</p>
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
              <p class="unlock-strip-copy" style="margin-top:2px;">Exact addresses, business owners, WA L&amp;I phones, intro scripts, and 4&times;6 postcards are unlocked below.</p>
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
            <label class="seg-option"><input class="visually-hidden" type="checkbox" id="chk-greenlit">Approved / Issued ({greenlit_count})</label>
            <label class="seg-option seg-watch"><input class="visually-hidden" type="checkbox" id="chk-saved"><span id="saved-count-label">Saved &amp; Watched (0)</span></label>
          </div>
        </fieldset>

        <div class="utility-row">
          <label class="visually-hidden" for="f-search">Search permits by ZIP, street, or keyword</label>
          <input class="search-input" id="f-search" type="search" enterkeyhint="search" placeholder="Search ZIP, street, or keyword...">

          <label class="visually-hidden" for="f-trade">Filter by trade</label>
          <select class="sort-select" id="f-trade">
            <option value="">Trade: All trades</option>
            <option value="adu">Trade: ADUs &amp; Cottages</option>
            <option value="remodel">Trade: Remodels</option>
            <option value="commercial_ti">Trade: Commercial Build-Outs</option>
            <option value="hvac">Trade: HVAC</option>
            <option value="electrical">Trade: Electrical</option>
            <option value="foundation">Trade: Foundation</option>
            <option value="roof">Trade: Roofing</option>
            <option value="pre_construction">Trade: Early Land Use</option>
          </select>

          <label class="visually-hidden" for="f-sort">Sort permits</label>
          <select class="sort-select" id="f-sort">
            <option value="bidscore">Sort: BidScore (BuildFilings rank)</option>
            <option value="call_first">Sort: Fastest to call (GC phone first)</option>
            <option value="owner_equity">Sort: Owner-builder &amp; parcel equity</option>
            <option value="budget">Sort: Highest job budget</option>
            <option value="property">Sort: Highest property value</option>
          </select>

          <button class="btn secondary sm" id="f-reset" type="button">Reset</button>
          <button class="btn sm" id="dl-filtered" type="button" style="margin-left:auto;">{LOCK_SVG} Export CSV ({len(permits)})</button>
        </div>
      </div>

      <div class="results-bar">
        <div class="results-count tabular" id="match-count" role="status">Showing {len(permits)} active permits</div>
        <div id="access-hint">Two sample records are open. Sign up above to reveal exact addresses, business owners, and WA L&amp;I phones.</div>
      </div>

      <h2 class="visually-hidden">Active permits</h2>
      <div class="jobs-grid" id="permit-ledger">
        {fallback_cards if fallback_cards else '<div class="job-card">No active permits loaded.</div>'}
      </div>
    </section>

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
      <p class="section-sub">Browse the permit index free with a newsletter account, or join the Pro alert list for automated monitoring across your territory.</p>
      <div class="compare-grid">
        <div class="plan-card">
          <div>
            <p class="bs-pts" style="color:var(--on-surface-muted);margin-bottom:4px;">Newsletter access</p>
            <h3>Full board access</h3>
            <div class="plan-price">$0 <span>with email signup</span></div>
            <ul class="plan-list">
              <li>Unlocks exact street addresses, county property records, and owner mailing info across all {len(present_cities) or 3} areas</li>
              <li>Unlocks matched Washington L&amp;I general contractor phone numbers, tap-to-call, and text scripts</li>
              <li>Save permits, watch builders in your browser, print 4&times;6 postcards, and export filtered CSVs</li>
              <li>Email digests of new filings matching your trade</li>
            </ul>
          </div>
          <button class="btn secondary js-open-unlock" type="button">Unlock with email</button>
        </div>
        <div class="plan-card pro">
          <div>
            <p class="bs-pts" style="margin-bottom:4px;">Pro monitoring</p>
            <h3>Territory &amp; builder alerts</h3>
            <div class="plan-price">$99 <span>/ month, cancel anytime</span></div>
            <ul class="plan-list">
              <li><strong>Territory alerts:</strong> get notified when new permits hit your exact trades and ZIP codes</li>
              <li><strong>Status-change alerts:</strong> catch permits the day they move from review to fees due, approved, or issued</li>
              <li><strong>Watched builders:</strong> get notified when a GC you work with pulls a new permit</li>
              <li><strong>Mailed postcards:</strong> print and mail 4&times;6 cards directly to owner tax addresses</li>
            </ul>
          </div>
          <a class="btn" href="{html.escape(resolved_pro_cta)}">Join Pro waitlist</a>
        </div>
      </div>
    </section>

    <section aria-labelledby="browse-areas-heading" style="margin-top:40px;">
      <h2 class="section-title" id="browse-areas-heading">Browse by city, trade, or ZIP code</h2>
      <p class="section-sub" style="margin-bottom:14px;">Direct views for individual Puget Sound areas and building trades.</p>
      <div class="browse-links">{related}</div>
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
    <p style="margin:0 0 14px;font-size:var(--text-meta);color:var(--on-surface-muted);">Enter your email to reveal exact street numbers, business owners, WA L&amp;I phone numbers, intro scripts, 4&times;6 postcards, and CSV exports.</p>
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

const state = {{ city: "", trade: "", ob: false, gc: false, greenlit: false, savedOnly: false, sort: "bidscore", q: "" }};
let CURRENT = RAW_PERMITS.slice();
let activePostcardPermit = null;

function esc(s) {{
  return String(s || "").replace(/[&<>"']/g, c => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}}[c]));
}}
function fmtMoney(n) {{
  return n > 0 ? "$" + Number(n).toLocaleString("en-US") : "Unlisted";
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
  if (p.owner_builder) return ["type-ob", "signal-ob", "Owner-builder (no GC)"];
  if (p.has_gc_phone) return ["type-gc", "signal-gc", "GC phone on file"];
  if ((p.tags || []).includes("pre_construction")) return ["type-plan", "signal-inv", "Early land use"];
  if (p.absentee_owner) return ["type-plan", "signal-inv", "Off-site owner"];
  return ["", "", "Active permit"];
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
      ? "Full access unlocked. Open Permit & property details on any listing for zoning, lot size, and county tax links."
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
  applyFilters();
  announce("Full permit access unlocked for " + clean + ".");
  return true;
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
  const el = document.getElementById("permit-ledger");
  const mc = document.getElementById("match-count");
  const dl = document.getElementById("dl-filtered");
  if (unlocked) {{
    mc.textContent = "Showing " + rows.length + " of " + RAW_PERMITS.length + " active permits";
    dl.innerHTML = DL_ICON + " Export CSV (" + rows.length + ")";
  }} else {{
    const openCount = rows.filter(r => r.sample).length;
    const lockedCount = rows.length - openCount;
    mc.textContent = "Showing " + rows.length + " active permits (" + openCount + " open, " + lockedCount + " locked)";
    dl.innerHTML = LOCK_ICON + " Unlock CSV (" + rows.length + ")";
  }}
  if (!rows.length) {{
    el.innerHTML = '<div class="job-card"><strong>No permits matched those filters.</strong><p class="job-desc" style="margin-top:6px;">Select Reset above or broaden your ZIP or trade filter.</p></div>';
    return;
  }}

  el.innerHTML = rows.map((p, idx) => {{
    const [cardCls, sigCls, sigLabel] = signalFor(p);
    const loc = (p.city + " " + p.zip).trim();
    const priv = getPriv(p);
    const isOpen = Boolean(priv);
    const saved = savedJobs.has(p.key);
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

      return '<article class="job-card ' + cardCls + ' is-shielded">'
        + '<div class="job-top">'
        +   '<div class="job-meta-line">' + scorePill + metaJoined + '</div>'
        +   '<span class="job-stage">' + esc(p.status) + '</span>'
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

    return '<article class="job-card ' + cardCls + '">'
      + '<div class="job-top">'
      +   '<div class="job-meta-line">' + scorePill + metaJoined + '</div>'
      +   '<span class="job-stage">' + esc(p.status) + '</span>'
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
      const priv = getPriv(rows[Number(btn.dataset.idx)]);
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
      applyFilters();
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
      applyFilters();
    }});
  }});
  el.querySelectorAll(".js-open-postcard").forEach(btn => {{
    btn.addEventListener("click", () => {{
      const p = rows[Number(btn.dataset.idx)];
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

function applyFilters() {{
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
  applyFilters();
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

document.querySelectorAll("input[name='area-filter']").forEach(radio => {{
  radio.addEventListener("change", () => {{
    if (radio.checked) {{
      state.city = radio.value;
      applyFilters();
    }}
  }});
}});
document.getElementById("chk-ob").addEventListener("change", e => {{
  state.ob = e.currentTarget.checked;
  applyFilters();
}});
document.getElementById("chk-gc").addEventListener("change", e => {{
  state.gc = e.currentTarget.checked;
  applyFilters();
}});
document.getElementById("chk-greenlit").addEventListener("change", e => {{
  state.greenlit = e.currentTarget.checked;
  applyFilters();
}});
document.getElementById("chk-saved").addEventListener("change", e => {{
  state.savedOnly = e.currentTarget.checked;
  applyFilters();
}});
document.getElementById("f-trade").addEventListener("change", e => {{
  state.trade = e.target.value;
  applyFilters();
}});
document.getElementById("f-search").addEventListener("input", e => {{
  state.q = e.target.value;
  applyFilters();
}});
document.getElementById("f-sort").addEventListener("change", e => {{
  state.sort = e.target.value;
  applyFilters();
}});
document.getElementById("f-reset").addEventListener("click", () => {{
  state.city = ""; state.trade = ""; state.ob = false; state.gc = false; state.greenlit = false; state.savedOnly = false; state.sort = "bidscore"; state.q = "";
  const allArea = document.querySelector("input[name='area-filter'][value='']");
  if (allArea) allArea.checked = true;
  document.getElementById("chk-ob").checked = false;
  document.getElementById("chk-gc").checked = false;
  document.getElementById("chk-greenlit").checked = false;
  document.getElementById("chk-saved").checked = false;
  document.getElementById("f-trade").value = "";
  document.getElementById("f-search").value = "";
  document.getElementById("f-sort").value = "bidscore";
  applyFilters();
  announce("Filters reset.");
}});

syncUnlockUI();
render(RAW_PERMITS);
</script>
</body>
</html>
"""


def _render_subpage(
    *,
    title: str,
    description: str,
    heading: str,
    intro: str,
    permits: list[dict],
    base_url: str,
    canonical_file: str,
    nav_links: list[tuple[str, str]],
    cta_url: str = "",
    contact_email: str = "",
) -> str:
    total_val = sum(float(p.get("valuation") or 0) for p in permits)
    json_ld = json.dumps({
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": title,
        "description": description,
        "url": f"{base_url.rstrip('/')}/{canonical_file}",
    })
    sample_ids = _pick_sample_ids(permits, count=2)
    ordered = sorted(permits, key=lambda p: 0 if str(p.get("id") or "") in sample_ids else 1)
    cards = [
        _job_card_html(
            p,
            locked=(str(p.get("id") or "") not in sample_ids),
            is_sample=(str(p.get("id") or "") in sample_ids),
            unlock_href="index.html#unlock",
        )
        for p in ordered[:30]
    ]
    related = "".join(
        f'<a class="browse-chip" href="{html.escape(href)}">{html.escape(label)}</a>'
        for href, label in nav_links[:18]
    )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(description)}">
<link rel="canonical" href="{html.escape(base_url.rstrip('/') + '/' + canonical_file)}">
{FONT_HEAD}
<script type="application/ld+json">{json_ld}</script>
<style>{SHARED_CSS}</style>
</head>
<body>
{_header_html(is_index=False)}
<main id="main-content" tabindex="-1">
  <div class="wrap">
    <div class="masthead">
      <h1>{html.escape(heading)}</h1>
      <p class="masthead-sub tabular">{html.escape(intro)} {len(permits)} active filings totaling ${total_val:,.0f} in listed project value.</p>
      <div style="display:flex;gap:10px;flex-wrap:wrap;">
        <a class="btn sm" href="index.html#unlock">{LOCK_SVG} Unlock full addresses &amp; phones</a>
        <a class="btn secondary sm" href="index.html#jobs">Open live filter</a>
      </div>
    </div>
    <h2 class="visually-hidden">Active permits</h2>
    <div class="jobs-grid">
      {"".join(cards) if cards else '<div class="job-card">No active permits matched this area right now.</div>'}
    </div>
    <section aria-labelledby="other-areas-heading" style="margin-top:40px;">
      <h2 class="section-title" id="other-areas-heading">Other Puget Sound areas &amp; trades</h2>
      <div class="browse-links">{related}</div>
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


def _render_legal_page(title: str, heading: str, body_html: str, contact_email: str) -> str:
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)} | BuildFilings</title>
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
    """Generate interactive shielded index.html, legal pages, city/trade/ZIP pages, sitemap.xml, and robots.txt."""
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

    pages_spec: list[tuple[str, str, str, list[dict]]] = []
    for city in sorted(by_city):
        city_permits = by_city[city]
        pages_spec.append(
            (
                f"{_slug(city)}-building-permits.html",
                f"{city} WA Building Permits | BuildFilings",
                f"Active building permits in {city}",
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
                        matched,
                    )
                )
    for (city, z), z_rows in sorted(by_city_zip.items()):
        if len(z_rows) >= 2:
            pages_spec.append(
                (
                    f"{_slug(city)}-{z}-permits.html",
                    f"{city} {z} Building Permits | BuildFilings",
                    f"Building permits in {city} ({z})",
                    z_rows,
                )
            )

    nav_links = [(fname, label) for fname, _t, label, _rows in pages_spec]
    written: list[Path] = []

    for fname, page_title, heading, rows in pages_spec:
        html_str = _render_subpage(
            title=page_title,
            description=f"Active {heading} matched with county property values and Washington L&I contractor data.",
            heading=heading,
            intro="Current building permits paired with county tax values and Washington L&I contractor contacts.",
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

    idx_html = _render_interactive_index(
        permits=permits,
        base_url=base_url,
        nav_links=nav_links,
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
            "<p><strong>3. Accounts and paid plans.</strong> Newsletter access unlocks full listings on the live board. Paid territory alert plans are billed month to month and can be canceled in one click, with a 7-day refund window on unintended renewals.</p>"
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
    urls = [
        f"{base_url.rstrip('/')}/index.html",
        f"{base_url.rstrip('/')}/terms.html",
        f"{base_url.rstrip('/')}/privacy.html",
    ] + [f"{base_url.rstrip('/')}/{f}" for f, _, _, _ in pages_spec]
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
