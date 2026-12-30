"""BuildFilings Static Site & SEO Generator — PNW Craftsman Editorial Design.

Built for real Puget Sound contractors (GCs, ADU builders, remodelers, HVAC,
electrical, plumbing, roofing, concrete) checking new jobs on a laptop or phone:
  - Plain-English labels & 3-step visual walkthrough (no raw jargon)
  - Live featured job right in the hero so anyone understands the value in 3 seconds
  - One-tap City & Trade filter pills, ZIP/street search, and instant filtered CSV export
  - Thumb-friendly Call GC (tel:), Google Maps, and Official Permit buttons
  - Expandable "All property & permit details" drawer keeping 100% of county/city data
"""
from __future__ import annotations

import html
import json
import re
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from .config import get_settings
from .digest_builder import write_leads_csv
from .scoring import format_sms_href, synthesize_outreach_script

SEO_TRADES = [
    ("adu", "ADUs & Backyard Cottages"),
    ("remodel", "Home Remodels & Additions"),
    ("commercial_ti", "Commercial Build-Outs"),
    ("hvac", "HVAC & Mechanical"),
    ("electrical", "Electrical & Panels"),
    ("foundation", "Foundation & Structural"),
    ("roof", "Roofing"),
    ("plumbing", "Plumbing"),
    ("owner_builder", "Homeowner (No GC Hired)"),
    ("pre_construction", "Early Planning (Pre-Build)"),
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
  <rect width="28" height="28" rx="6" fill="#C84B1F"/>
  <path d="M5.5 14.5L14 7L22.5 14.5" stroke="#FFFDF9" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M8.5 13V21H19.5V13" stroke="#FFFDF9" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M12.5 21V16.5H15.5V21" stroke="#FFFDF9" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>
</svg>"""

PHONE_SVG = """<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z"/></svg>"""

MAP_SVG = """<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/></svg>"""

DOC_SVG = """<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>"""

DOWNLOAD_SVG = """<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>"""

SMS_SVG = """<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>"""

COPY_SVG = """<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="9" width="13" height="13" rx="2" ry="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>"""

MAIL_SVG = """<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="2" y="4" width="20" height="16" rx="2"/><path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7"/></svg>"""

SHARED_CSS = """
  :root {
    --pine: #102A23;
    --pine-mid: #194035;
    --pine-soft: #225446;
    --cedar: #C84B1F;
    --cedar-hover: #A83B15;
    --cedar-tint: #FDF1EC;
    --paper: #F5F2EB;
    --card: #FFFFFF;
    --tint: #EFECE3;
    --rule: #DDD7CB;
    --rule-strong: #B9B0A0;
    --ink: #1A1F1D;
    --ink-soft: #4A5551;
    --call-bg: #1B5E43;
    --call-hover: #134732;
    --slate-bg: #EBF1F6;
    --slate-ink: #1F4568;
    --serif: "Fraunces", Georgia, "Times New Roman", serif;
    --sans: "Plus Jakarta Sans", system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
    --mono: "JetBrains Mono", ui-monospace, SFMono-Regular, Consolas, monospace;
  }
  *, *::before, *::after { box-sizing: border-box; }
  html { scroll-behavior: smooth; font-size: 16px; }
  body {
    margin: 0;
    font-family: var(--sans);
    color: var(--ink);
    background: var(--paper);
    line-height: 1.55;
    -webkit-font-smoothing: antialiased;
  }
  a { color: var(--pine-soft); text-underline-offset: 3px; }
  a:hover { color: var(--cedar); }
  :focus-visible { outline: 2px solid var(--cedar); outline-offset: 2px; border-radius: 4px; }
  .wrap { max-width: 1120px; margin: 0 auto; padding: 0 22px; }

  /* Header */
  .site-header {
    background: var(--pine);
    border-bottom: 1px solid rgba(255,255,255,0.1);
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
    color: #FFFDF9;
    font-family: var(--serif);
    font-size: 1.25rem;
    font-weight: 700;
    letter-spacing: -0.02em;
    margin-right: auto;
  }
  .brand:hover { color: #FFFDF9; }
  .nav-links { display: flex; gap: 4px; align-items: center; flex-wrap: wrap; }
  .nav-links a {
    color: rgba(255,253,249,0.82);
    text-decoration: none;
    font-size: 0.9rem;
    font-weight: 500;
    padding: 9px 13px;
    border-radius: 7px;
    min-height: 44px;
    display: inline-flex;
    align-items: center;
    transition: background 140ms ease, color 140ms ease;
  }
  .nav-links a:hover { background: rgba(255,255,255,0.1); color: #FFFDF9; }
  .nav-links a.nav-cta {
    background: var(--cedar);
    color: #FFFDF9;
    font-weight: 600;
    margin-left: 4px;
  }
  .nav-links a.nav-cta:hover { background: var(--cedar-hover); }

  /* Full-bleed PNW Evergreen Hero */
  .hero-band {
    background-color: var(--pine);
    background-image:
      linear-gradient(rgba(255,255,255,0.035) 1px, transparent 1px),
      linear-gradient(90deg, rgba(255,255,255,0.035) 1px, transparent 1px);
    background-size: 36px 36px;
    color: #FFFDF9;
    padding: 48px 0 54px;
    border-bottom: 4px solid var(--cedar);
  }
  .hero-grid {
    display: grid;
    grid-template-columns: minmax(0, 1.18fr) minmax(300px, 0.92fr);
    gap: 36px;
    align-items: center;
  }
  @media (max-width: 860px) { .hero-grid { grid-template-columns: 1fr; gap: 26px; } }
  .hero-kicker {
    display: inline-block;
    font-size: 0.85rem;
    font-weight: 600;
    color: #F4C4A8;
    margin-bottom: 10px;
  }
  .hero-band h1 {
    font-family: var(--serif);
    font-size: clamp(2rem, 4.1vw, 3.05rem);
    font-weight: 700;
    line-height: 1.09;
    letter-spacing: -0.025em;
    margin: 0 0 16px;
    color: #FFFDF9;
  }
  .hero-sub {
    font-size: 1.06rem;
    line-height: 1.6;
    color: rgba(255,253,249,0.84);
    margin: 0 0 24px;
    max-width: 54ch;
  }
  .hero-actions { display: flex; gap: 12px; flex-wrap: wrap; align-items: center; }
  .hero-proof {
    margin-top: 22px;
    display: flex;
    gap: 20px;
    flex-wrap: wrap;
    font-size: 0.88rem;
    color: rgba(255,253,249,0.76);
  }
  .hero-proof strong { color: #FFFDF9; font-family: var(--mono); }

  /* Live Featured Job Preview inside Hero */
  .hero-sample {
    background: #FFFDF9;
    color: var(--ink);
    border-radius: 12px;
    padding: 20px 22px;
    box-shadow: 0 22px 48px rgba(0,0,0,0.32);
    border: 1px solid rgba(255,255,255,0.2);
  }
  .hero-sample-label {
    font-size: 0.78rem;
    font-weight: 700;
    color: var(--cedar);
    margin-bottom: 10px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
  }
  .hero-sample h3 {
    font-family: var(--serif);
    font-size: 1.2rem;
    line-height: 1.25;
    margin: 0 0 8px;
  }
  .hero-sample-note {
    font-size: 0.9rem;
    color: var(--ink-soft);
    margin: 0 0 14px;
  }
  .hero-money {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 10px;
    background: var(--paper);
    border: 1px solid var(--rule);
    border-radius: 8px;
    padding: 10px 12px;
    margin-bottom: 14px;
  }
  .hero-money span { display: block; font-size: 0.76rem; color: var(--ink-soft); }
  .hero-money strong { font-family: var(--mono); font-size: 1.05rem; color: var(--ink); }

  /* Buttons */
  .btn {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
    min-height: 46px;
    padding: 10px 18px;
    border-radius: 8px;
    border: 1px solid transparent;
    background: var(--cedar);
    color: #FFFDF9;
    font-family: var(--sans);
    font-size: 0.94rem;
    font-weight: 600;
    text-decoration: none;
    cursor: pointer;
    transition: background 140ms ease, transform 120ms ease;
  }
  .btn:hover { background: var(--cedar-hover); color: #FFFDF9; }
  .btn:active { transform: translateY(1px); }
  .btn.ghost-light {
    background: rgba(255,255,255,0.1);
    color: #FFFDF9;
    border-color: rgba(255,255,255,0.28);
  }
  .btn.ghost-light:hover { background: rgba(255,255,255,0.18); color: #FFFDF9; }
  .btn.secondary {
    background: var(--card);
    color: var(--ink);
    border-color: var(--rule-strong);
  }
  .btn.secondary:hover { background: var(--tint); color: var(--ink); }
  .btn.call {
    background: var(--call-bg);
    color: #FFFDF9;
    font-family: var(--mono);
    font-size: 0.88rem;
  }
  .btn.call:hover { background: var(--call-hover); color: #FFFDF9; }
  .btn.sm { min-height: 40px; padding: 7px 13px; font-size: 0.86rem; }

  /* Plain-English 3-Step Walkthrough Strip */
  .how-band {
    background: var(--card);
    border-bottom: 1px solid var(--rule);
    padding: 36px 0;
  }
  .section-title {
    font-family: var(--serif);
    font-size: clamp(1.45rem, 2.5vw, 1.9rem);
    font-weight: 700;
    letter-spacing: -0.02em;
    margin: 0 0 6px;
  }
  .section-sub { color: var(--ink-soft); margin: 0 0 22px; max-width: 62ch; font-size: 0.96rem; }
  .steps-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 20px;
  }
  @media (max-width: 780px) { .steps-grid { grid-template-columns: 1fr; } }
  .step-card {
    background: var(--paper);
    border: 1px solid var(--rule);
    border-radius: 10px;
    padding: 18px 20px;
  }
  .step-num {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 30px;
    height: 30px;
    border-radius: 50%;
    background: var(--pine);
    color: #FFFDF9;
    font-family: var(--mono);
    font-size: 0.84rem;
    font-weight: 700;
    margin-bottom: 10px;
  }
  .step-card h3 { margin: 0 0 6px; font-size: 1.02rem; }
  .step-card p { margin: 0; font-size: 0.9rem; color: var(--ink-soft); }

  /* Interactive Filter Dock */
  main { padding: 36px 0 72px; }
  .filter-dock {
    background: var(--card);
    border: 1px solid var(--rule);
    border-radius: 12px;
    padding: 20px 22px;
    margin-bottom: 22px;
    box-shadow: 0 4px 16px rgba(16,42,35,0.04);
  }
  .filter-row {
    display: flex;
    gap: 10px;
    flex-wrap: wrap;
    align-items: center;
    margin-bottom: 14px;
  }
  .filter-row:last-child { margin-bottom: 0; }
  .filter-label {
    font-size: 0.82rem;
    font-weight: 700;
    color: var(--ink-soft);
    min-width: 58px;
  }
  .pill-btn {
    min-height: 40px;
    padding: 7px 14px;
    border-radius: 999px;
    border: 1px solid var(--rule-strong);
    background: var(--paper);
    color: var(--ink);
    font-family: var(--sans);
    font-size: 0.86rem;
    font-weight: 600;
    cursor: pointer;
    transition: all 130ms ease;
  }
  .pill-btn:hover { border-color: var(--pine); background: var(--tint); }
  .pill-btn.active {
    background: var(--pine);
    border-color: var(--pine);
    color: #FFFDF9;
  }
  .pill-btn.special-ob.active { background: var(--cedar); border-color: var(--cedar); color: #FFFDF9; }
  .pill-btn.special-gc.active { background: var(--call-bg); border-color: var(--call-bg); color: #FFFDF9; }
  .pill-btn.special-watch.active { background: var(--slate-ink); border-color: var(--slate-ink); color: #FFFDF9; }
  .tag-watch { background: #E3F3EC; color: var(--call-bg); border: 1px solid #9FD3BC; }
  .tag-flip { background: #FEF3C7; color: #92400E; }

  /* Free vs Pro Comparison */
  .compare-section { margin-top: 44px; }
  .compare-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 20px;
    margin-top: 16px;
  }
  @media (max-width: 780px) { .compare-grid { grid-template-columns: 1fr; } }
  .plan-card {
    background: var(--card);
    border: 1px solid var(--rule);
    border-radius: 12px;
    padding: 24px 26px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }
  .plan-card.pro {
    border: 2px solid var(--pine);
    background: #FFFDF9;
  }
  .plan-price {
    font-family: var(--mono);
    font-size: 1.45rem;
    font-weight: 700;
    color: var(--ink);
    margin: 6px 0 12px;
  }
  .plan-price span { font-size: 0.86rem; font-weight: 500; color: var(--ink-soft); font-family: var(--sans); }
  .plan-list {
    margin: 0 0 20px;
    padding-left: 18px;
    color: var(--ink);
    font-size: 0.92rem;
    line-height: 1.6;
  }
  .plan-list li { margin-bottom: 6px; }

  /* 4x6 Postcard Preview Modal */
  dialog.pc-dialog {
    border: 1px solid var(--rule-strong);
    border-radius: 14px;
    padding: 0;
    max-width: 680px;
    width: calc(100% - 28px);
    background: var(--paper);
    color: var(--ink);
    box-shadow: 0 24px 60px rgba(16,42,35,0.35);
  }
  dialog.pc-dialog::backdrop { background: rgba(16,42,35,0.58); }
  .pc-head {
    background: var(--pine);
    color: #FFFDF9;
    padding: 16px 20px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
  }
  .pc-body { padding: 18px 20px 22px; }
  .pc-inputs {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 10px;
    margin-bottom: 14px;
  }
  @media (max-width: 600px) { .pc-inputs { grid-template-columns: 1fr; } }
  .pc-card-preview {
    background: #FFFDF9;
    border: 1px solid var(--rule-strong);
    border-radius: 10px;
    overflow: hidden;
    margin-bottom: 12px;
  }
  @media print {
    body > *:not(#postcard-modal) { display: none !important; }
    dialog.pc-dialog { position: static; border: 0; box-shadow: none; max-width: 100%; width: 100%; background: #fff; }
    .pc-head, .pc-inputs, .pc-actions-bar { display: none !important; }
    .pc-card-preview { page-break-inside: avoid; margin-bottom: 16px; border: 1px solid #ccc; }
  }
  .search-input {
    min-height: 42px;
    padding: 8px 13px;
    border: 1px solid var(--rule-strong);
    border-radius: 8px;
    font-family: var(--sans);
    font-size: 0.92rem;
    background: #FFFDF9;
    color: var(--ink);
    flex: 1 1 220px;
    max-width: 340px;
  }
  .results-bar {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
    margin: 0 0 14px;
  }
  .results-count { font-size: 0.94rem; font-weight: 600; color: var(--ink-soft); }

  /* Job Sheet Cards */
  .jobs-grid {
    display: grid;
    grid-template-columns: 1fr;
    gap: 16px;
  }
  .job-card {
    background: var(--card);
    border: 1px solid var(--rule);
    border-radius: 12px;
    padding: 20px 22px;
    transition: border-color 140ms ease, box-shadow 140ms ease;
  }
  .job-card:hover { border-color: var(--rule-strong); box-shadow: 0 6px 20px rgba(16,42,35,0.06); }
  .job-card.type-ob { border-left: 5px solid var(--cedar); }
  .job-card.type-gc { border-left: 5px solid var(--call-bg); }
  .job-card.type-plan { border-left: 5px solid var(--slate-ink); }
  .job-top {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 16px;
    flex-wrap: wrap;
    margin-bottom: 10px;
  }
  .job-badges { display: flex; gap: 7px; flex-wrap: wrap; align-items: center; }
  .tag-pill {
    display: inline-flex;
    align-items: center;
    padding: 4px 10px;
    border-radius: 6px;
    font-size: 0.79rem;
    font-weight: 700;
  }
  .tag-ob { background: var(--cedar-tint); color: var(--cedar); }
  .tag-gc { background: #E3F3EC; color: var(--call-bg); }
  .tag-inv { background: var(--slate-bg); color: var(--slate-ink); }
  .tag-city { background: var(--tint); color: var(--ink); font-family: var(--mono); font-size: 0.78rem; }
  .job-date { font-size: 0.82rem; color: var(--ink-soft); font-family: var(--mono); }

  .job-body {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(210px, 250px);
    gap: 20px;
    align-items: start;
  }
  @media (max-width: 760px) { .job-body { grid-template-columns: 1fr; gap: 12px; } }

  .job-title {
    font-family: var(--serif);
    font-size: 1.24rem;
    line-height: 1.25;
    margin: 0 0 6px;
  }
  .job-title a { color: var(--ink); text-decoration: none; }
  .job-title a:hover { color: var(--cedar); text-decoration: underline; }
  .job-why {
    font-size: 0.94rem;
    font-weight: 500;
    color: var(--ink);
    margin: 0 0 8px;
  }
  .job-desc {
    font-size: 0.9rem;
    color: var(--ink-soft);
    margin: 0;
    max-width: 68ch;
  }
  .money-box {
    background: var(--paper);
    border: 1px solid var(--rule);
    border-radius: 10px;
    padding: 12px 14px;
    display: grid;
    gap: 10px;
  }
  .money-row span { display: block; font-size: 0.77rem; color: var(--ink-soft); }
  .money-row strong { font-family: var(--mono); font-size: 1.08rem; color: var(--ink); }

  .job-actions {
    margin-top: 16px;
    padding-top: 14px;
    border-top: 1px solid var(--rule);
    display: flex;
    gap: 10px;
    flex-wrap: wrap;
    align-items: center;
  }

  /* Expandable Full Details Drawer (preserves 100% of county/city fields!) */
  details.more-details {
    margin-top: 12px;
    font-size: 0.87rem;
  }
  details.more-details summary {
    cursor: pointer;
    color: var(--pine-soft);
    font-weight: 600;
    padding: 4px 0;
    user-select: none;
  }
  details.more-details summary:hover { color: var(--cedar); }
  .detail-grid {
    margin-top: 10px;
    background: var(--paper);
    border: 1px solid var(--rule);
    border-radius: 8px;
    padding: 12px 14px;
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(185px, 1fr));
    gap: 10px 16px;
  }
  .detail-item span { display: block; font-size: 0.75rem; color: var(--ink-soft); }
  .detail-item strong { font-size: 0.86rem; color: var(--ink); word-break: break-word; }

  /* Bottom Free Weekly Email Callout */
  .email-banner {
    margin-top: 40px;
    background: var(--pine);
    color: #FFFDF9;
    border-radius: 14px;
    padding: 28px 30px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 22px;
    flex-wrap: wrap;
  }
  .email-banner h2 {
    font-family: var(--serif);
    font-size: 1.5rem;
    margin: 0 0 6px;
    color: #FFFDF9;
  }
  .email-banner p { margin: 0; color: rgba(255,253,249,0.82); max-width: 54ch; font-size: 0.94rem; }

  .browse-links { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }
  .browse-chip {
    background: var(--card);
    border: 1px solid var(--rule);
    color: var(--ink);
    text-decoration: none;
    font-size: 0.85rem;
    font-weight: 500;
    padding: 8px 13px;
    border-radius: 8px;
  }
  .browse-chip:hover { border-color: var(--pine); color: var(--pine); background: var(--tint); }

  .site-footer {
    background: var(--card);
    border-top: 1px solid var(--rule);
    padding: 28px 0;
    color: var(--ink-soft);
    font-size: 0.86rem;
  }
  .footer-inner { display: flex; justify-content: space-between; gap: 16px; flex-wrap: wrap; }
  .legal-panel {
    background: var(--card);
    border: 1px solid var(--rule);
    border-radius: 12px;
    padding: 26px 28px;
    max-width: 760px;
  }
  .legal-panel p { margin: 0 0 14px; }
  .legal-panel p:last-child { margin-bottom: 0; }
"""

FONT_HEAD = """<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,600;9..144,700&family=JetBrains+Mono:wght@400;500;600&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap" rel="stylesheet">"""


def _slug(s: str) -> str:
    return s.lower().replace("_", "-").replace(" ", "-")


def _plain_title(p: dict) -> str:
    t = str(p.get("title") or "").strip()
    t = re.sub(r"^Building/Residential\s*[—-]\s*", "Residential Build at ", t)
    t = re.sub(r"^Building/Commercial\s*[—-]\s*", "Commercial Project at ", t)
    t = re.sub(r"^Building/Mechanical\s*[—-]\s*", "Mechanical / HVAC Job at ", t)
    t = re.sub(r"^Addition/Alteration\s*[—-]\s*", "Remodel / Addition at ", t)
    t = re.sub(r"^Master Use Permit\s*[—-]\s*", "Early Land-Use Project at ", t)
    t = re.sub(r"^Single Family New\s*[—-]\s*", "New Custom Home at ", t)
    t = re.sub(r"^Tenant Improv(?:e)?ment\s*[—-]\s*", "Commercial Tenant Build-Out at ", t)
    return t


def _plain_why(p: dict) -> str:
    tags = set(p.get("tags") or [])
    assessed = float(p.get("assessed_value") or 0)
    val = float(p.get("valuation") or 0)
    if p.get("owner_builder"):
        worth = f" on a ${assessed:,.0f} property" if assessed >= 500_000 else ""
        return f"Homeowner filed this themselves{worth} — no general contractor is listed yet."
    if p.get("gc_phone"):
        who = f" (ask for {p['gc_principal']})" if p.get("gc_principal") else ""
        gc = p.get("contractor") or "The general contractor"
        return f"{gc} is on this job{who}. Tap the green button below to call them directly about sub work."
    if "pre_construction" in tags:
        return "Filed in early city planning review — months before shovels hit dirt and bids lock in."
    if p.get("absentee_owner"):
        return "The property owner lives off-site (investor or landlord). Their tax mailing address is included below."
    if val >= 200_000:
        return f"Major ${val:,.0f} project currently in city plan review before construction starts."
    return "Freshly filed with the city — reach out early before crews are fully booked."


def _is_greenlit_status(p: dict) -> bool:
    if p.get("status_changed"):
        return True
    st = str(p.get("status") or "").strip().lower()
    return any(k in st for k in ("permit fees due", "fees due", "ready to issue", "approved", "issued"))


def _opportunity_badge(p: dict) -> tuple[str, str, str]:
    """Return (css_card_class, badge_class, plain_label)."""
    tags = set(p.get("tags") or [])
    if p.get("owner_builder"):
        return "type-ob", "tag-ob", "Homeowner — No GC Hired Yet"
    if p.get("gc_phone"):
        return "type-gc", "tag-gc", "GC Phone Ready to Call"
    if "pre_construction" in tags:
        return "type-plan", "tag-inv", "Early Planning Stage"
    if p.get("absentee_owner"):
        return "type-plan", "tag-inv", "Off-Site / Investor Owner"
    return "", "tag-city", "Active City Filing"


def _header_html(contact_email: str, cta_url: str = "") -> str:
    action_href = (cta_url or get_settings().cta_url or "").strip()
    if not action_href and contact_email:
        subj = urllib.parse.quote("BuildFilings Free Weekly Sheet")
        body = urllib.parse.quote("Hi, send me the free weekly Puget Sound permit list.\n\nMy trade:\nMy cities or ZIP codes:\n")
        action_href = f"mailto:{contact_email}?subject={subj}&body={body}"
    elif not action_href:
        action_href = "buildfilings_puget_sound.csv"
    return f"""<header class="site-header">
  <div class="wrap">
    <div class="nav-bar">
      <a class="brand" href="index.html">{LOGO_SVG}<span>BuildFilings</span></a>
      <nav class="nav-links" aria-label="Main navigation">
        <a href="index.html#jobs">Browse Jobs</a>
        <a href="index.html#how">How It Works</a>
        <a href="index.html#plans">Free vs. Pro</a>
        <a href="buildfilings_puget_sound.csv" download>Download Excel/CSV</a>
        <a href="terms.html">Terms</a>
        <a class="nav-cta" href="{html.escape(action_href)}">Get Free Weekly List</a>
      </nav>
    </div>
  </div>
</header>"""


def _footer_html(contact_email: str) -> str:
    mail = (
        f'<a href="mailto:{html.escape(contact_email)}">{html.escape(contact_email)}</a>'
        if contact_email
        else "Email replies within 72 hours"
    )
    return f"""<footer class="site-footer">
  <div class="wrap footer-inner">
    <div><strong>BuildFilings</strong> &mdash; Free Puget Sound building permits, county property values, and WA L&amp;I contractor phone numbers. Public records only; always double-check details with the city before bidding.</div>
    <div style="display:flex;gap:16px;flex-wrap:wrap;">
      <span>{mail}</span>
      <a href="terms.html">Terms</a>
      <a href="privacy.html">Privacy</a>
    </div>
  </div>
</footer>"""


def _job_card_html(p: dict) -> str:
    card_cls, badge_cls, badge_label = _opportunity_badge(p)
    val = float(p.get("valuation") or 0)
    assessed = float(p.get("assessed_value") or 0)
    val_str = f"${val:,.0f}" if val > 0 else "Not listed"
    assessed_str = f"${assessed:,.0f}" if assessed > 0 else "Not listed"
    city = html.escape(str(p.get("city") or ""))
    zipcode = html.escape(str(p.get("zip") or ""))
    loc_label = f"{city} {zipcode}".strip()
    filed = html.escape(str(p.get("filed") or ""))
    title = html.escape(_plain_title(p))
    why = html.escape(_plain_why(p))
    summary = html.escape(str(p.get("summary") or ""))
    url = html.escape(str(p.get("url") or "#"))
    maps_url = html.escape(str(p.get("maps_url") or ""))
    assessor_url = html.escape(str(p.get("assessor_url") or ""))

    script_raw = str(p.get("outreach_script") or synthesize_outreach_script(p))
    sms_raw = str(p.get("sms_url") or format_sms_href(str(p.get("gc_phone") or ""), script_raw))

    actions = []
    if p.get("gc_phone"):
        ph = html.escape(str(p["gc_phone"]))
        who = f" ({html.escape(str(p['gc_principal']))})" if p.get("gc_principal") else ""
        actions.append(f'<a class="btn call sm" href="tel:{ph}">{PHONE_SVG} Call {ph}{who}</a>')
    if sms_raw:
        actions.append(f'<a class="btn secondary sm" href="{html.escape(sms_raw)}">{SMS_SVG} Text GC</a>')
    actions.append(
        f'<button class="btn secondary sm copy-script-btn" type="button" data-script="{html.escape(script_raw)}">'
        f'{COPY_SVG} Copy Intro Script</button>'
    )
    if maps_url:
        actions.append(f'<a class="btn secondary sm" href="{maps_url}" target="_blank" rel="noopener">{MAP_SVG} Street View / Map</a>')
    actions.append(f'<a class="btn secondary sm" href="{url}" target="_blank" rel="noopener">{DOC_SVG} Official City Permit</a>')

    # Full details drawer (keeps EVERY data point without cluttering first glance)
    details = []
    if p.get("id"):
        details.append(("Permit Number", html.escape(str(p["id"]))))
    if p.get("status"):
        details.append(("City Status", html.escape(str(p["status"]))))
    if p.get("address"):
        details.append(("Job Site Address", html.escape(f"{p['address']}, {city} {zipcode}".strip(", "))))
    if p.get("owner_name"):
        details.append(("Property Owner", html.escape(str(p["owner_name"]))))
    if p.get("contractor"):
        details.append(("Listed Contractor / Applicant", html.escape(str(p["contractor"]))))
    if p.get("gc_license"):
        details.append(("WA L&I License #", html.escape(str(p["gc_license"]))))
    if p.get("mailing_address"):
        details.append(("Owner Tax Mailing Address", html.escape(str(p["mailing_address"]))))
    if p.get("lot_sqft"):
        details.append(("Lot Size", f"{int(p['lot_sqft']):,} sq ft"))
    if p.get("zoning"):
        details.append(("Zoning Code", html.escape(str(p["zoning"]))))
    if p.get("present_use"):
        details.append(("Property Type", html.escape(str(p["present_use"]))))
    if p.get("tags"):
        nice_tags = ", ".join(TRADE_PLAIN_LABELS.get(t, t) for t in p["tags"])
        details.append(("Matched Trades", html.escape(nice_tags)))
    if assessor_url:
        details.append(("County Tax Record", f'<a href="{assessor_url}" target="_blank" rel="noopener">Open County Assessor Page</a>'))

    detail_items = "".join(
        f'<div class="detail-item"><span>{k}</span><strong>{v}</strong></div>'
        for k, v in details
    )

    flip_pill = (
        f'<span class="tag-pill tag-flip">Stage: {html.escape(str(p.get("status") or "Ready"))}</span>'
        if _is_greenlit_status(p) and p.get("status")
        else ""
    )

    return f"""<article class="job-card {card_cls}">
  <div class="job-top">
    <div class="job-badges">
      <span class="tag-pill {badge_cls}">{badge_label}</span>
      {flip_pill}
      <span class="tag-pill tag-city">{loc_label}</span>
    </div>
    <span class="job-date">Filed {filed}</span>
  </div>
  <div class="job-body">
    <div>
      <h3 class="job-title"><a href="{url}" target="_blank" rel="noopener">{title}</a></h3>
      <p class="job-why">{why}</p>
      <p class="job-desc">{summary}</p>
    </div>
    <div class="money-box">
      <div class="money-row"><span>Estimated Job Budget</span><strong>{val_str}</strong></div>
      <div class="money-row"><span>Property Value (County Tax)</span><strong>{assessed_str}</strong></div>
    </div>
  </div>
  <div class="job-actions">
    {"".join(actions)}
  </div>
  <details class="more-details">
    <summary>See all property, owner &amp; city permit details</summary>
    <div class="detail-grid">{detail_items}</div>
  </details>
</article>"""


def _render_cta_href(cta_url: str, contact_email: str) -> tuple[str, str]:
    resolved = (cta_url or get_settings().cta_url or "").strip()
    if resolved:
        return resolved, "Get Weekly Email List"
    if contact_email:
        subj = urllib.parse.quote("Send me the free BuildFilings weekly sheet")
        body = urllib.parse.quote(
            "Hi Tyler,\n\nPlease send me the free Monday Puget Sound permit spreadsheet.\n\n"
            "My trade (e.g. ADU, remodel, HVAC, electrical, commercial):\n"
            "Cities or ZIP codes I work in:\n"
        )
        return f"mailto:{contact_email}?subject={subj}&body={body}", "Email Me This List Every Monday (Free)"
    return "buildfilings_puget_sound.csv", "Download Free Excel / CSV"


def _render_interactive_index(
    *,
    permits: list[dict],
    base_url: str,
    nav_links: list[tuple[str, str]],
    cta_url: str = "",
    contact_email: str = "",
) -> str:
    today = datetime.now(timezone.utc).strftime("%B %d, %Y")
    today_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    title = "BuildFilings — Free Puget Sound & Eastside Building Jobs for Contractors"
    description = (
        "Fresh building permits across Seattle, Bellevue, Kirkland, Tacoma, Kent, and Pierce County suburbs "
        "with county property values, no-GC homeowner flags, WA L&I contractor phone numbers, and 1-click outreach tools."
    )
    json_ld = json.dumps({
        "@context": "https://schema.org",
        "@type": "Dataset",
        "name": title,
        "description": description,
        "dateModified": today_iso,
        "url": f"{base_url.rstrip('/')}/index.html",
        "creator": {"@type": "Organization", "name": "BuildFilings"},
    })

    total_val = sum(float(p.get("valuation") or 0) for p in permits)
    ob_count = sum(1 for p in permits if p.get("owner_builder"))
    gc_phone_count = sum(1 for p in permits if p.get("gc_phone"))
    greenlit_count = sum(1 for p in permits if _is_greenlit_status(p))

    priority_cities = ["Seattle", "Bellevue", "Kirkland", "Tacoma", "Gig Harbor", "Puyallup", "Kent"]
    present_cities = sorted(
        {str(p.get("city") or "").strip() for p in permits if str(p.get("city") or "").strip()},
        key=lambda c: (priority_cities.index(c) if c in priority_cities else 99, c),
    )
    city_pills_html = "".join(
        f'<button class="pill-btn" data-city="{html.escape(c)}" type="button">{html.escape(c)}</button>'
        for c in present_cities
    )

    # Pick the best eye-catching real job to showcase right in the hero!
    featured = next((p for p in permits if p.get("gc_phone")), None) or next((p for p in permits if p.get("owner_builder")), None) or (permits[0] if permits else None)
    if featured:
        f_val = f"${float(featured.get('valuation') or 0):,.0f}" if float(featured.get("valuation") or 0) > 0 else "Not listed"
        f_ass = f"${float(featured.get('assessed_value') or 0):,.0f}" if float(featured.get("assessed_value") or 0) > 0 else "Verified"
        f_badge = _opportunity_badge(featured)[2]
        f_action = (
            f'<a class="btn call sm" style="width:100%;" href="tel:{html.escape(str(featured["gc_phone"]))}">{PHONE_SVG} Tap to Call {html.escape(str(featured["gc_phone"]))}</a>'
            if featured.get("gc_phone")
            else f'<a class="btn sm" style="width:100%;" href="#jobs">See All {len(permits)} Live Jobs Below</a>'
        )
        hero_sample_html = f"""<div class="hero-sample">
  <div class="hero-sample-label">
    <span>REAL JOB FROM THIS WEEK</span>
    <span style="font-family:var(--mono);color:var(--pine-soft);">{html.escape(str(featured.get("city","")))} {html.escape(str(featured.get("zip","")))}</span>
  </div>
  <h3>{html.escape(_plain_title(featured))}</h3>
  <p class="hero-sample-note">{html.escape(_plain_why(featured))}</p>
  <div class="hero-money">
    <div><span>Est. Job Budget</span><strong>{f_val}</strong></div>
    <div><span>Property Worth</span><strong>{f_ass}</strong></div>
  </div>
  <div style="font-size:0.8rem;font-weight:600;color:var(--cedar);margin-bottom:10px;">Status: {html.escape(f_badge)}</div>
  {f_action}
</div>"""
    else:
        hero_sample_html = ""

    cta_href, cta_label = _render_cta_href(cta_url, contact_email)
    pro_subj = urllib.parse.quote("Early Daily Pro Alerts Waitlist (BuildFilings)")
    pro_body = urllib.parse.quote(
        "Hi Tyler,\n\nPut me on the early Daily 7 AM Pro list while it's in Puget Sound beta.\n\n"
        "My trade:\nTarget cities or ZIP codes:\nBuilders / GCs I want to watch:\n"
    )
    pro_href = f"mailto:{contact_email}?subject={pro_subj}&body={pro_body}" if contact_email else cta_href

    js_records = [
        {
            "outreach_script": str(p.get("outreach_script") or synthesize_outreach_script(p)),
            "sms_url": str(
                p.get("sms_url")
                or format_sms_href(str(p.get("gc_phone") or ""), str(p.get("outreach_script") or synthesize_outreach_script(p)))
            ),
            "greenlit": _is_greenlit_status(p),
            "lead_score": int(p.get("lead_score") or 0),
            "city": str(p.get("city") or ""),
            "id": str(p.get("id") or ""),
            "filed": str(p.get("filed") or ""),
            "status": str(p.get("status") or ""),
            "title": _plain_title(p),
            "raw_title": str(p.get("title") or ""),
            "why": _plain_why(p),
            "owner_builder": bool(p.get("owner_builder")),
            "absentee_owner": bool(p.get("absentee_owner")),
            "owner_name": str(p.get("owner_name") or ""),
            "contractor": str(p.get("contractor") or ""),
            "gc_phone": str(p.get("gc_phone") or ""),
            "gc_principal": str(p.get("gc_principal") or ""),
            "gc_license": str(p.get("gc_license") or ""),
            "address": str(p.get("address") or ""),
            "zip": str(p.get("zip") or ""),
            "mailing_address": str(p.get("mailing_address") or ""),
            "valuation": int(float(p.get("valuation") or 0)),
            "assessed_value": int(float(p.get("assessed_value") or 0)),
            "lot_sqft": int(float(p.get("lot_sqft") or 0)),
            "zoning": str(p.get("zoning") or ""),
            "present_use": str(p.get("present_use") or ""),
            "tags": list(p.get("tags") or []),
            "nice_tags": ", ".join(TRADE_PLAIN_LABELS.get(t, t) for t in (p.get("tags") or [])),
            "summary": str(p.get("summary") or ""),
            "url": str(p.get("url") or ""),
            "assessor_url": str(p.get("assessor_url") or ""),
            "maps_url": str(p.get("maps_url") or ""),
        }
        for p in permits
    ]
    data_json = json.dumps(js_records).replace("</", "<\\/")

    fallback_cards = "".join(_job_card_html(p) for p in permits[:15])
    related = "".join(
        f'<a class="browse-chip" href="{html.escape(href)}">{html.escape(label)}</a>'
        for href, label in nav_links[:24]
    )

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
{_header_html(contact_email, cta_url)}

<section class="hero-band">
  <div class="wrap hero-grid">
    <div>
      <div class="hero-kicker">Puget Sound Free Beta &middot; Refreshed every Monday &middot; Updated {today}</div>
      <h1>Fresh building jobs across Seattle, the Eastside &amp; South Sound, before bids lock in.</h1>
      <p class="hero-sub">
        Homeowners and builders file permits before work starts. We pull those filings from Seattle, Bellevue, Kirkland, Tacoma, Kent, and Pierce County, add what the property is worth and the contractor's phone number from WA L&amp;I, and give you a ready-to-send text and a printable postcard for each job.
      </p>
      <div class="hero-actions">
        <a class="btn" href="#jobs">Browse {len(permits)} Live Jobs</a>
        <a class="btn ghost-light" href="buildfilings_puget_sound.csv" download>{DOWNLOAD_SVG} Download Excel / CSV (Free)</a>
      </div>
      <div class="hero-proof">
        <span><strong>{len(permits)}</strong> active jobs</span>
        <span><strong>{len(present_cities) or 3}</strong> cities &amp; suburbs</span>
        <span><strong>${total_val:,.0f}</strong> in listed budgets</span>
        <span><strong>{ob_count}</strong> with no GC hired yet</span>
        <span><strong>{gc_phone_count}</strong> with direct GC phone</span>
      </div>
    </div>
    {hero_sample_html}
  </div>
</section>

<section class="how-band" id="how">
  <div class="wrap">
    <h2 class="section-title">How contractors use this in 2 minutes</h2>
    <p class="section-sub">No confusing software or credit cards. Pick the jobs that fit your crew and reach out directly.</p>
    <div class="steps-grid">
      <div class="step-card">
        <div class="step-num">1</div>
        <h3>Tap your city &amp; trade</h3>
        <p>Filter for ADUs, remodels, commercial build-outs, HVAC, electrical, or type your exact ZIP code so you only see jobs in your driving area.</p>
      </div>
      <div class="step-card">
        <div class="step-num">2</div>
        <h3>See who actually makes the call</h3>
        <p><strong>Are you a GC or remodeler?</strong> Tap <em>No GC Hired Yet</em> to reach homeowners directly. <strong>Are you a sub?</strong> Tap <em>Has GC Phone</em> and call the builder right from your truck.</p>
      </div>
      <div class="step-card">
        <div class="step-num">3</div>
        <h3>Text from your truck or print a postcard</h3>
        <p>Tap <em>Text GC</em> or <em>Copy Intro Script</em> to reach out in about 10 seconds. Watch builders you sub for, or print a 4&times;6 postcard already addressed to the property owner.</p>
      </div>
    </div>
  </div>
</section>

<main id="jobs">
  <div class="wrap">
    <div class="filter-dock" role="region" aria-label="Filter building jobs">
      <div class="filter-row">
        <span class="filter-label">City</span>
        <button class="pill-btn active" data-city="" type="button">All Puget Sound</button>
        {city_pills_html}
      </div>

      <div class="filter-row">
        <span class="filter-label">Who</span>
        <button class="pill-btn special-ob" id="btn-ob" type="button">No GC Hired Yet ({ob_count})</button>
        <button class="pill-btn special-gc" id="btn-gc" type="button">Has GC Phone to Call ({gc_phone_count})</button>
        <button class="pill-btn" id="btn-greenlit" type="button">Approved / Issued ({greenlit_count})</button>
        <button class="pill-btn special-watch" id="btn-saved" type="button">Saved &amp; Watched (0)</button>
      </div>

      <div class="filter-row">
        <span class="filter-label">Trade</span>
        <button class="pill-btn active" data-trade="" type="button">All Trades</button>
        <button class="pill-btn" data-trade="adu" type="button">ADUs &amp; Cottages</button>
        <button class="pill-btn" data-trade="remodel" type="button">Remodels</button>
        <button class="pill-btn" data-trade="commercial_ti" type="button">Commercial Build-Outs</button>
        <button class="pill-btn" data-trade="hvac" type="button">HVAC</button>
        <button class="pill-btn" data-trade="electrical" type="button">Electrical</button>
        <button class="pill-btn" data-trade="foundation" type="button">Foundation</button>
        <button class="pill-btn" data-trade="roof" type="button">Roofing</button>
        <button class="pill-btn" data-trade="pre_construction" type="button">Early Planning</button>
      </div>

      <div class="filter-row" style="margin-top:14px;padding-top:14px;border-top:1px solid var(--rule);">
        <input class="search-input" id="f-search" type="text" placeholder="Search ZIP code, street, builder, or keyword (e.g. 98115, kitchen)..." aria-label="Search jobs by ZIP code, street, or keyword">
        <button class="btn secondary sm" id="f-reset" type="button">Clear All Filters</button>
        <button class="btn sm" id="dl-filtered" type="button" style="margin-left:auto;">{DOWNLOAD_SVG} Download Filtered CSV ({len(permits)})</button>
      </div>
    </div>

    <div class="results-bar">
      <div class="results-count" id="match-count">Showing {len(permits)} of {len(permits)} recent jobs</div>
      <div style="font-size:0.84rem;color:var(--ink-soft);">Tap <strong>See all property, owner &amp; city permit details</strong> on any job for zoning, lot size, mailing address, and county tax link.</div>
    </div>

    <div class="jobs-grid" id="permit-ledger">
      {fallback_cards if fallback_cards else '<div class="job-card">No active permits loaded.</div>'}
    </div>

    <section class="compare-section" id="plans">
      <h2 class="section-title">Free weekly board vs. daily 7 AM alerts</h2>
      <p class="section-sub">The weekly board stays free. The daily plan is for crews who want new filings in their inbox before competitors check the city portals.</p>
      <div class="compare-grid">
        <div class="plan-card">
          <div>
            <span class="tag-pill tag-city">Live now</span>
            <h3 style="font-family:var(--serif);font-size:1.3rem;margin:10px 0 4px;">Weekly public job board</h3>
            <div class="plan-price">$0 <span>forever, refreshed every Monday</span></div>
            <ul class="plan-list">
              <li>New filings from Seattle, Bellevue, Kirkland, Tacoma, Kent, and Pierce County suburbs</li>
              <li>County property values, lot size, zoning, and WA L&amp;I contractor phone numbers</li>
              <li>Call GC, Text GC, Copy Intro Script, and printable 4&times;6 owner postcards</li>
              <li>Save jobs and watch builders in your browser, plus a full Excel/CSV download</li>
            </ul>
          </div>
          <a class="btn secondary" href="buildfilings_puget_sound.csv" download>{DOWNLOAD_SVG} Download this week's CSV</a>
        </div>
        <div class="plan-card pro">
          <div>
            <span class="tag-pill tag-ob">Free during beta</span>
            <h3 style="font-family:var(--serif);font-size:1.3rem;margin:10px 0 4px;">Daily 7 AM alerts</h3>
            <div class="plan-price">$99 <span>/ month after beta, cancel anytime</span></div>
            <ul class="plan-list">
              <li><strong>Every morning at 7 AM:</strong> new jobs for your trades and ZIP codes, with a spreadsheet attached</li>
              <li><strong>Status-flip alerts:</strong> know the day a permit moves from review to fees due, approved, or issued</li>
              <li><strong>Watched builders:</strong> get alerted when a GC you work with pulls a new permit</li>
              <li><strong>Mailed postcards:</strong> one click prints and mails a 4&times;6 card to the owner's tax address</li>
            </ul>
          </div>
          <a class="btn" href="{html.escape(pro_href)}">Request early access (free in beta)</a>
        </div>
      </div>
    </section>

    <section class="email-banner">
      <div>
        <h2>Want this list emailed every Monday morning?</h2>
        <p>Tell us your trade and the ZIP codes you cover. While BuildFilings is in free Puget Sound beta, we'll email your filtered spreadsheet every Monday at no charge.</p>
      </div>
      <a class="btn" href="{html.escape(cta_href)}">{html.escape(cta_label)}</a>
    </section>

    <h2 class="section-title" style="margin-top:44px;">Jump straight to a city, trade, or ZIP page</h2>
    <p class="section-sub" style="margin-bottom:14px;">Bookmark your local area to check fresh filings anytime.</p>
    <div class="browse-links">{related}</div>
  </div>
</main>

{_footer_html(contact_email)}

<dialog class="pc-dialog" id="postcard-modal" aria-labelledby="pc-modal-title">
  <div class="pc-head">
    <strong id="pc-modal-title">4&times;6 property owner postcard</strong>
    <button class="btn ghost-light sm" id="pc-close" type="button">Close</button>
  </div>
  <div class="pc-body">
    <div class="pc-inputs">
      <div>
        <label style="display:block;font-size:0.8rem;font-weight:700;margin-bottom:4px;" for="pc-sender-name">Your company name</label>
        <input class="search-input" id="pc-sender-name" type="text" placeholder="e.g. Soundview Remodeling LLC" style="width:100%;max-width:none;">
      </div>
      <div>
        <label style="display:block;font-size:0.8rem;font-weight:700;margin-bottom:4px;" for="pc-sender-contact">Your phone or email</label>
        <input class="search-input" id="pc-sender-contact" type="text" placeholder="e.g. (206) 555-0199" style="width:100%;max-width:none;">
      </div>
    </div>
    <div id="pc-preview-mount"></div>
    <div class="pc-actions-bar" style="display:flex;justify-content:flex-end;gap:10px;margin-top:14px;">
      <button class="btn secondary sm" id="pc-cancel" type="button">Cancel</button>
      <button class="btn sm" id="pc-print" type="button">Print / Save 4&times;6 PDF</button>
    </div>
  </div>
</dialog>

<script>
const PERMITS = {data_json};
const PHONE_ICON = {json.dumps(PHONE_SVG)};
const SMS_ICON = {json.dumps(SMS_SVG)};
const COPY_ICON = {json.dumps(COPY_SVG)};
const MAIL_ICON = {json.dumps(MAIL_SVG)};
const MAP_ICON = {json.dumps(MAP_SVG)};
const DOC_ICON = {json.dumps(DOC_SVG)};
const DL_ICON = {json.dumps(DOWNLOAD_SVG)};

function loadSet(key) {{
  try {{ return new Set(JSON.parse(localStorage.getItem(key) || "[]")); }}
  catch (_e) {{ return new Set(); }}
}}
function saveSet(key, setObj) {{
  try {{ localStorage.setItem(key, JSON.stringify(Array.from(setObj))); }}
  catch (_e) {{}}
}}
const savedJobs = loadSet("bf_saved_jobs");
const watchedGcs = loadSet("bf_watched_gcs");
const state = {{ city: "", trade: "", ob: false, gc: false, greenlit: false, savedOnly: false, q: "" }};
let CURRENT = PERMITS.slice();
let activePostcardPermit = null;

function isWatchedContractor(p) {{
  if (!p.contractor || p.owner_builder) return false;
  const low = p.contractor.toLowerCase();
  for (const w of watchedGcs) {{
    if (w && low.includes(w.toLowerCase())) return true;
  }}
  return false;
}}
function isSavedOrWatched(p) {{
  return savedJobs.has(p.id) || isWatchedContractor(p);
}}
function updateSavedPillCount() {{
  const btn = document.getElementById("btn-saved");
  if (btn) btn.textContent = "Saved & Watched (" + PERMITS.filter(isSavedOrWatched).length + ")";
}}

function esc(s) {{
  return String(s || "").replace(/[&<>"']/g, c => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}}[c]));
}}
function fmtMoney(n) {{
  return n > 0 ? "$" + Number(n).toLocaleString("en-US") : "Not listed";
}}
function badgeFor(p) {{
  if (p.owner_builder) return ["type-ob", "tag-ob", "Homeowner — No GC Hired Yet"];
  if (p.gc_phone) return ["type-gc", "tag-gc", "GC Phone Ready to Call"];
  if ((p.tags || []).includes("pre_construction")) return ["type-plan", "tag-inv", "Early Planning Stage"];
  if (p.absentee_owner) return ["type-plan", "tag-inv", "Off-Site / Investor Owner"];
  return ["", "tag-city", "Active City Filing"];
}}

function render(rows) {{
  rows = rows.slice().sort((a, b) => (isWatchedContractor(b) - isWatchedContractor(a)) || (savedJobs.has(b.id) - savedJobs.has(a.id)));
  CURRENT = rows;
  updateSavedPillCount();
  const el = document.getElementById("permit-ledger");
  const mc = document.getElementById("match-count");
  const dl = document.getElementById("dl-filtered");
  mc.textContent = "Showing " + rows.length + " of " + PERMITS.length + " recent jobs";
  dl.innerHTML = DL_ICON + " Download Filtered CSV (" + rows.length + ")";
  if (!rows.length) {{
    el.innerHTML = '<div class="job-card"><strong>No jobs matched those filters.</strong><p class="job-desc" style="margin-top:6px;">Try tapping <em>Clear All Filters</em> above or widening your ZIP code search.</p></div>';
    return;
  }}
  el.innerHTML = rows.map((p, idx) => {{
    const [cardCls, badgeCls, badgeLabel] = badgeFor(p);
    const loc = (p.city + " " + p.zip).trim();
    const watched = isWatchedContractor(p);
    const saved = savedJobs.has(p.id);
    const actions = [];
    if (p.gc_phone) {{
      const who = p.gc_principal ? " (" + esc(p.gc_principal) + ")" : "";
      actions.push('<a class="btn call sm" href="tel:' + esc(p.gc_phone) + '">' + PHONE_ICON + ' Call ' + esc(p.gc_phone) + who + '</a>');
    }}
    if (p.sms_url) {{
      actions.push('<a class="btn secondary sm" href="' + esc(p.sms_url) + '">' + SMS_ICON + ' Text GC</a>');
    }}
    actions.push('<button class="btn secondary sm js-copy-script" type="button" data-idx="' + idx + '">' + COPY_ICON + ' Copy Intro Script</button>');
    if (p.address || p.mailing_address) {{
      actions.push('<button class="btn secondary sm js-open-postcard" type="button" data-idx="' + idx + '">' + MAIL_ICON + ' Preview 4&times;6 Postcard</button>');
    }}
    if (p.contractor && !p.owner_builder) {{
      actions.push('<button class="btn secondary sm js-watch-gc" type="button" data-gc="' + esc(p.contractor) + '">' + (watched ? 'Watching Builder &#10003;' : '+ Watch Builder') + '</button>');
    }}
    actions.push('<button class="btn secondary sm js-save-job" type="button" data-id="' + esc(p.id) + '">' + (saved ? 'Saved &#10003;' : 'Save Job') + '</button>');
    if (p.maps_url) {{
      actions.push('<a class="btn secondary sm" href="' + esc(p.maps_url) + '" target="_blank" rel="noopener">' + MAP_ICON + ' Street View / Map</a>');
    }}
    actions.push('<a class="btn secondary sm" href="' + esc(p.url || "#") + '" target="_blank" rel="noopener">' + DOC_ICON + ' Official City Permit</a>');

    const details = [];
    if (p.id) details.push(["Permit Number", esc(p.id)]);
    if (p.status) details.push(["City Status", esc(p.status)]);
    if (p.address) details.push(["Job Site Address", esc((p.address + ", " + p.city + " " + p.zip).trim())]);
    if (p.owner_name) details.push(["Property Owner", esc(p.owner_name)]);
    if (p.contractor) details.push(["Listed Contractor / Applicant", esc(p.contractor)]);
    if (p.gc_license) details.push(["WA L&I License #", esc(p.gc_license)]);
    if (p.mailing_address) details.push(["Owner Tax Mailing Address", esc(p.mailing_address)]);
    if (p.lot_sqft > 0) details.push(["Lot Size", Number(p.lot_sqft).toLocaleString("en-US") + " sq ft"]);
    if (p.zoning) details.push(["Zoning Code", esc(p.zoning)]);
    if (p.present_use) details.push(["Property Type", esc(p.present_use)]);
    if (p.nice_tags) details.push(["Matched Trades", esc(p.nice_tags)]);
    if (p.assessor_url) details.push(["County Tax Record", '<a href="' + esc(p.assessor_url) + '" target="_blank" rel="noopener">Open County Assessor Page</a>']);

    return '<article class="job-card ' + cardCls + '">'
      + '<div class="job-top">'
      +   '<div class="job-badges">'
      +     '<span class="tag-pill ' + badgeCls + '">' + badgeLabel + '</span>'
      +     (watched ? '<span class="tag-pill tag-watch">Watched Builder</span>' : '')
      +     (p.greenlit && p.status ? '<span class="tag-pill tag-flip">Stage: ' + esc(p.status) + '</span>' : '')
      +     '<span class="tag-pill tag-city">' + esc(loc) + '</span>'
      +   '</div>'
      +   '<span class="job-date">Filed ' + esc(p.filed) + '</span>'
      + '</div>'
      + '<div class="job-body">'
      +   '<div>'
      +     '<h3 class="job-title"><a href="' + esc(p.url || "#") + '" target="_blank" rel="noopener">' + esc(p.title) + '</a></h3>'
      +     '<p class="job-why">' + esc(p.why) + '</p>'
      +     '<p class="job-desc">' + esc(p.summary) + '</p>'
      +   '</div>'
      +   '<div class="money-box">'
      +     '<div class="money-row"><span>Estimated Job Budget</span><strong>' + fmtMoney(p.valuation) + '</strong></div>'
      +     '<div class="money-row"><span>Property Value (County Tax)</span><strong>' + fmtMoney(p.assessed_value) + '</strong></div>'
      +   '</div>'
      + '</div>'
      + '<div class="job-actions">' + actions.join("") + '</div>'
      + '<details class="more-details">'
      +   '<summary>See all property, owner &amp; city permit details</summary>'
      +   '<div class="detail-grid">' + details.map(([k,v]) => '<div class="detail-item"><span>' + k + '</span><strong>' + v + '</strong></div>').join("") + '</div>'
      + '</details>'
      + '</article>';
  }}).join("");

  el.querySelectorAll(".js-copy-script").forEach(btn => {{
    btn.addEventListener("click", () => {{
      const p = rows[Number(btn.dataset.idx)];
      if (p && navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(p.outreach_script || "");
      btn.textContent = "Copied Intro Script";
      setTimeout(() => {{ btn.innerHTML = COPY_ICON + " Copy Intro Script"; }}, 1800);
    }});
  }});
  el.querySelectorAll(".js-save-job").forEach(btn => {{
    btn.addEventListener("click", () => {{
      const id = btn.dataset.id;
      if (savedJobs.has(id)) savedJobs.delete(id); else savedJobs.add(id);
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
  const co = (document.getElementById("pc-sender-name").value || "Local Licensed Contractor").trim();
  const contact = (document.getElementById("pc-sender-contact").value || "(206) 555-0199").trim();
  try {{ localStorage.setItem("bf_sender_co", co); localStorage.setItem("bf_sender_contact", contact); }} catch (_e) {{}}
  const owner = p.owner_name || "Current Property Owner";
  const site = p.address || p.title;
  const mailTo = p.mailing_address || (p.address + ", " + p.city + ", WA " + p.zip).trim();
  document.getElementById("pc-preview-mount").innerHTML =
    '<div class="pc-card-preview" style="background:#102A23;color:#FFFDF9;padding:22px;">'
    + '<div style="color:#F4C4A8;font-size:12px;font-weight:700;">A local ' + esc(p.city || "Puget Sound") + ' crew</div>'
    + '<div style="font-family:var(--serif);font-size:1.3rem;font-weight:700;margin:8px 0 10px;">Planning work at ' + esc(site) + '?</div>'
    + '<p style="margin:0 0 14px;font-size:0.88rem;color:rgba(255,253,249,0.86);">We saw the recent permit filing for your property. We are a licensed crew working nearby and can give you a clear second quote or take on a phase you have not booked yet.</p>'
    + '<div style="background:#C84B1F;display:inline-block;padding:7px 12px;border-radius:6px;font-size:0.84rem;font-weight:700;">' + esc(co) + ' &middot; ' + esc(contact) + '</div>'
    + '</div>'
    + '<div class="pc-card-preview" style="padding:20px;display:flex;justify-content:space-between;gap:18px;flex-wrap:wrap;">'
    +   '<div style="flex:1 1 240px;font-size:0.85rem;border-right:1px solid var(--rule);padding-right:14px;">'
    +     '<p style="margin:0 0 8px;"><strong>Hi ' + esc(owner) + ',</strong></p>'
    +     '<p style="margin:0 0 10px;">Saw the permit filing at <strong>' + esc(site) + '</strong>. Reach out anytime if you would like a comparison quote.</p>'
    +     '<p style="margin:0;color:var(--ink-soft);"><strong>' + esc(co) + '</strong><br>' + esc(contact) + '</p>'
    +   '</div>'
    +   '<div style="flex:0 0 210px;display:flex;flex-direction:column;justify-content:space-between;">'
    +     '<div style="align-self:flex-end;border:1px dashed var(--rule-strong);padding:6px 9px;font-size:10px;color:var(--ink-soft);">FIRST-CLASS<br>POSTAGE</div>'
    +     '<div style="font-size:0.84rem;line-height:1.45;margin-top:24px;"><strong>' + esc(owner) + '</strong><br>' + esc(mailTo) + '</div>'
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
document.getElementById("pc-sender-name").addEventListener("input", renderPostcardPreview);
document.getElementById("pc-sender-contact").addEventListener("input", renderPostcardPreview);
document.getElementById("pc-close").addEventListener("click", () => document.getElementById("postcard-modal").close());
document.getElementById("pc-cancel").addEventListener("click", () => document.getElementById("postcard-modal").close());
document.getElementById("pc-print").addEventListener("click", () => window.print());

function applyFilters() {{
  const q = state.q.trim().toLowerCase();
  render(PERMITS.filter(p => {{
    if (state.city && p.city !== state.city) return false;
    if (state.trade && !(p.tags || []).includes(state.trade)) return false;
    if (state.ob && !p.owner_builder) return false;
    if (state.gc && !p.gc_phone) return false;
    if (state.greenlit && !p.greenlit) return false;
    if (state.savedOnly && !isSavedOrWatched(p)) return false;
    if (q) {{
      const hay = [p.city, p.zip, p.address, p.title, p.summary, p.owner_name, p.contractor, p.gc_principal, p.nice_tags].join(" ").toLowerCase();
      if (!hay.includes(q)) return false;
    }}
    return true;
  }}));
}}

document.querySelectorAll("[data-city]").forEach(btn => {{
  btn.addEventListener("click", () => {{
    document.querySelectorAll("[data-city]").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    state.city = btn.dataset.city;
    applyFilters();
  }});
}});
document.querySelectorAll("[data-trade]").forEach(btn => {{
  btn.addEventListener("click", () => {{
    document.querySelectorAll("[data-trade]").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    state.trade = btn.dataset.trade;
    applyFilters();
  }});
}});
document.getElementById("btn-ob").addEventListener("click", e => {{
  state.ob = !state.ob;
  e.currentTarget.classList.toggle("active", state.ob);
  applyFilters();
}});
document.getElementById("btn-gc").addEventListener("click", e => {{
  state.gc = !state.gc;
  e.currentTarget.classList.toggle("active", state.gc);
  applyFilters();
}});
document.getElementById("btn-greenlit").addEventListener("click", e => {{
  state.greenlit = !state.greenlit;
  e.currentTarget.classList.toggle("active", state.greenlit);
  applyFilters();
}});
document.getElementById("btn-saved").addEventListener("click", e => {{
  state.savedOnly = !state.savedOnly;
  e.currentTarget.classList.toggle("active", state.savedOnly);
  applyFilters();
}});
document.getElementById("f-search").addEventListener("input", e => {{
  state.q = e.target.value;
  applyFilters();
}});
document.getElementById("f-reset").addEventListener("click", () => {{
  state.city = ""; state.trade = ""; state.ob = false; state.gc = false; state.greenlit = false; state.savedOnly = false; state.q = "";
  document.getElementById("btn-greenlit").classList.remove("active");
  document.getElementById("btn-saved").classList.remove("active");
  document.querySelectorAll("[data-city]").forEach(b => b.classList.toggle("active", b.dataset.city === ""));
  document.querySelectorAll("[data-trade]").forEach(b => b.classList.toggle("active", b.dataset.trade === ""));
  document.getElementById("btn-ob").classList.remove("active");
  document.getElementById("btn-gc").classList.remove("active");
  document.getElementById("f-search").value = "";
  applyFilters();
}});
function csvCell(v) {{
  const s = String(v == null ? "" : v);
  return /[",\\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
}}
document.getElementById("dl-filtered").addEventListener("click", () => {{
  const cols = ["city","zip","filed","status","title","owner_builder","owner_name","contractor","gc_phone","gc_principal","gc_license","address","mailing_address","valuation","assessed_value","lot_sqft","zoning","nice_tags","why","outreach_script","url","assessor_url","maps_url"];
  const lines = [cols.join(",")].concat(CURRENT.map(r => cols.map(c => csvCell(r[c])).join(",")));
  const blob = new Blob([lines.join("\\n")], {{type:"text/csv;charset=utf-8"}});
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "buildfilings_jobs_{today_iso}.csv";
  a.click();
  URL.revokeObjectURL(a.href);
}});
render(PERMITS);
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
    today = datetime.now(timezone.utc).strftime("%B %d, %Y")
    today_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    total_val = sum(float(p.get("valuation") or 0) for p in permits)
    json_ld = json.dumps({
        "@context": "https://schema.org",
        "@type": "Dataset",
        "name": title,
        "description": description,
        "dateModified": today_iso,
        "url": f"{base_url.rstrip('/')}/{canonical_file}",
        "creator": {"@type": "Organization", "name": "BuildFilings"},
    })
    cards = [_job_card_html(p) for p in permits[:30]]
    related = "".join(
        f'<a class="browse-chip" href="{html.escape(href)}">{html.escape(label)}</a>'
        for href, label in nav_links[:18]
    )
    cta_href, cta_label = _render_cta_href(cta_url, contact_email)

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
{_header_html(contact_email, cta_url)}
<section class="hero-band" style="padding:32px 0 36px;">
  <div class="wrap">
    <div class="hero-kicker"><a href="index.html" style="color:#F4C4A8;">All Puget Sound Jobs</a> &middot; Updated {today}</div>
    <h1 style="font-size:clamp(1.7rem,3.4vw,2.45rem);">{html.escape(heading)}</h1>
    <p class="hero-sub" style="margin-bottom:18px;">{html.escape(intro)} Showing {len(permits)} active jobs totaling ${total_val:,.0f} in estimated budgets.</p>
    <div class="hero-actions">
      <a class="btn" href="index.html#jobs">Open Interactive Filter</a>
      <a class="btn ghost-light" href="buildfilings_puget_sound.csv" download>{DOWNLOAD_SVG} Download Full CSV (Free)</a>
    </div>
  </div>
</section>
<main>
  <div class="wrap">
    <div class="jobs-grid">
      {"".join(cards) if cards else '<div class="job-card">No active permits matched this area right now.</div>'}
    </div>
    <section class="email-banner">
      <div>
        <h2>Want fresh jobs like these emailed every Monday?</h2>
        <p>Free during our Puget Sound beta. Tell us your trade and target ZIP codes.</p>
      </div>
      <a class="btn" href="{html.escape(cta_href)}">{html.escape(cta_label)}</a>
    </section>
    <h2 class="section-title" style="margin-top:40px;">Other Puget Sound areas &amp; trades</h2>
    <div class="browse-links">{related}</div>
  </div>
</main>
{_footer_html(contact_email)}
<script>
document.querySelectorAll(".copy-script-btn").forEach(function(btn) {{
  btn.addEventListener("click", function() {{
    var txt = btn.getAttribute("data-script") || "";
    if (navigator.clipboard && navigator.clipboard.writeText) {{
      navigator.clipboard.writeText(txt);
    }}
    var prev = btn.innerHTML;
    btn.textContent = "Copied Intro Script";
    setTimeout(function() {{ btn.innerHTML = prev; }}, 1800);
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
{_header_html(contact_email)}
<main>
  <div class="wrap">
    <h1 class="section-title" style="font-size:2rem;margin-bottom:18px;">{html.escape(heading)}</h1>
    <div class="legal-panel">{body_html}</div>
  </div>
</main>
{_footer_html(contact_email)}
</body>
</html>
"""


def ping_indexnow(base_url: str, urls: list[str], key: str) -> bool:
    """Notify Bing / IndexNow search engines immediately after weekly SEO rebuild."""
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
    """Generate interactive index.html, CSV download, legal pages, city/trade/ZIP pages, sitemap.xml, and robots.txt."""
    out_dir.mkdir(parents=True, exist_ok=True)
    contact = (contact_email or get_settings().admin_email or "").strip()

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
                f"{city} WA Building Jobs & Permits | BuildFilings",
                f"Fresh building jobs in {city}",
                city_permits,
            )
        )
        for trade_key, trade_label in SEO_TRADES:
            matched = [p for p in city_permits if trade_key in set(p.get("tags") or [])]
            if matched:
                pages_spec.append(
                    (
                        f"{_slug(city)}-{_slug(trade_key)}-permits.html",
                        f"{city} {trade_label} Jobs | BuildFilings",
                        f"{city}: {trade_label}",
                        matched,
                    )
                )
    for (city, z), z_rows in sorted(by_city_zip.items()):
        if len(z_rows) >= 2:
            pages_spec.append(
                (
                    f"{_slug(city)}-{z}-permits.html",
                    f"{city} {z} Building Jobs & Permits | BuildFilings",
                    f"Active building jobs in {city} ({z})",
                    z_rows,
                )
            )

    nav_links = [(fname, label) for fname, _t, label, _rows in pages_spec]
    written: list[Path] = []

    csv_path = write_leads_csv(permits, out_dir / "buildfilings_puget_sound.csv")
    written.append(csv_path)

    for fname, page_title, heading, rows in pages_spec:
        html_str = _render_subpage(
            title=page_title,
            description=f"Recent {heading} pulled from official city permit filings with county property values and WA L&I contractor phone numbers.",
            heading=heading,
            intro="Recent building permits matched with county property values and WA L&I contractor phone numbers.",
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
        else "our email address listed on GitHub"
    )
    terms_path = out_dir / "terms.html"
    terms_path.write_text(
        _render_legal_page(
            "Terms of Service",
            "Terms of Service & Plain-English Notice",
            "<p><strong>1. Public records — always double-check before bidding.</strong> BuildFilings pulls public building permits, land-use applications, county tax assessments, and Washington State L&amp;I contractor listings. City and county records can lag or change at any time. Verify permit details, ownership, and licenses directly with the city or county before acting on them.</p>"
            "<p><strong>2. Free during beta.</strong> The Puget Sound job explorer and CSV downloads are completely free right now. If we add optional paid daily email plans later, they will be month-to-month, cancelable in one click, with a 7-day refund window on unintended renewals.</p>"
            f"<p><strong>3. Support by email.</strong> Reach us at {contact_line}. We reply within 72 hours (no phone support).</p>"
            "<p><strong>4. Provided as-is.</strong> BuildFilings is for informational use only without uptime guarantees.</p>",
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
            "<p><strong>1. No ad trackers.</strong> This site sets no advertising cookies or third-party tracking scripts. If you email us asking for the free weekly list, we keep only your email address and the city/trade filters you requested.</p>"
            "<p><strong>2. How we use your email.</strong> Strictly to send you the weekly permit spreadsheet you asked for and answer your emails. We never sell or rent your contact info.</p>"
            "<p><strong>3. Where the job listings come from.</strong> Every permit, property value, and contractor phone number displayed here comes directly from official public City of Seattle, City of Bellevue, City of Kirkland, City of Tacoma, City of Kent, Pierce County, King County Assessor, Pierce County Assessor, and Washington State L&amp;I open-data portals.</p>"
            f"<p><strong>4. Opt out anytime.</strong> Email {contact_line} to stop receiving lists or delete your email immediately.</p>",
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
