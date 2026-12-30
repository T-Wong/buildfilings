"""BuildFilings Public Permit Explorer & SEO Site Generator.

PNW Craftsman Editorial design paired with an ExploreDrop-style newsletter gate:
  - Plain, direct contractor copy (humanizer-checked; zero static batch/schedule tells)
  - Live-app layout: immediate filterable permit index, city/trade/stage pills, sort selector
  - First 2 listings open as live samples; remaining listings shield exact house numbers,
    owner names, mailing addresses, WA L&I phone numbers, scripts, postcards, and CSV export
    until the visitor unlocks with their email
  - Encoded private payloads decoded client-side on newsletter unlock + async email capture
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

LOCK_SVG = """<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>"""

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
  .nav-links a, .nav-links button.nav-btn {
    color: rgba(255,253,249,0.84);
    text-decoration: none;
    font-family: var(--sans);
    font-size: 0.9rem;
    font-weight: 500;
    padding: 9px 13px;
    border-radius: 7px;
    min-height: 44px;
    display: inline-flex;
    align-items: center;
    gap: 6px;
    border: 0;
    background: transparent;
    cursor: pointer;
    transition: background 140ms ease, color 140ms ease;
  }
  .nav-links a:hover, .nav-links button.nav-btn:hover { background: rgba(255,255,255,0.1); color: #FFFDF9; }
  .nav-links .nav-cta {
    background: var(--cedar) !important;
    color: #FFFDF9 !important;
    font-weight: 600 !important;
    margin-left: 4px;
  }
  .nav-links .nav-cta:hover { background: var(--cedar-hover) !important; }
  .nav-links .nav-cta.is-unlocked { background: var(--call-bg) !important; }

  /* Full-bleed PNW Evergreen Hero */
  .hero-band {
    background-color: var(--pine);
    background-image:
      linear-gradient(rgba(255,255,255,0.032) 1px, transparent 1px),
      linear-gradient(90deg, rgba(255,255,255,0.032) 1px, transparent 1px);
    background-size: 36px 36px;
    color: #FFFDF9;
    padding: 40px 0 44px;
    border-bottom: 4px solid var(--cedar);
  }
  .hero-grid {
    display: grid;
    grid-template-columns: minmax(0, 1.15fr) minmax(320px, 0.95fr);
    gap: 34px;
    align-items: center;
  }
  @media (max-width: 860px) { .hero-grid { grid-template-columns: 1fr; gap: 24px; } }
  .live-pill {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    font-size: 0.84rem;
    font-weight: 600;
    color: #D1F0E0;
    background: rgba(27, 94, 67, 0.45);
    border: 1px solid rgba(159, 211, 188, 0.3);
    padding: 5px 12px;
    border-radius: 999px;
    margin-bottom: 14px;
  }
  .live-dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: #4ADE80;
    box-shadow: 0 0 0 3px rgba(74, 222, 128, 0.22);
  }
  .hero-band h1 {
    font-family: var(--serif);
    font-size: clamp(1.95rem, 3.8vw, 2.85rem);
    font-weight: 700;
    line-height: 1.1;
    letter-spacing: -0.025em;
    margin: 0 0 14px;
    color: #FFFDF9;
  }
  .hero-sub {
    font-size: 1.03rem;
    line-height: 1.6;
    color: rgba(255,253,249,0.84);
    margin: 0 0 22px;
    max-width: 54ch;
  }
  .hero-proof {
    display: flex;
    gap: 18px 22px;
    flex-wrap: wrap;
    font-size: 0.88rem;
    color: rgba(255,253,249,0.78);
  }
  .hero-proof strong { color: #FFFDF9; font-family: var(--mono); }

  /* Hero Unlock Card */
  .unlock-card {
    background: #FFFDF9;
    color: var(--ink);
    border-radius: 12px;
    padding: 22px 24px;
    box-shadow: 0 20px 44px rgba(0,0,0,0.28);
    border: 1px solid rgba(255,255,255,0.2);
  }
  .unlock-card h2 {
    font-family: var(--serif);
    font-size: 1.28rem;
    line-height: 1.22;
    margin: 0 0 8px;
    color: var(--ink);
  }
  .unlock-card p {
    font-size: 0.9rem;
    color: var(--ink-soft);
    margin: 0 0 14px;
  }
  .field-group { margin-bottom: 11px; }
  .field-group label {
    display: block;
    font-size: 0.81rem;
    font-weight: 600;
    color: var(--ink);
    margin-bottom: 4px;
  }
  .text-input, .select-input {
    width: 100%;
    min-height: 44px;
    padding: 9px 12px;
    border: 1px solid var(--rule-strong);
    border-radius: 8px;
    font-family: var(--sans);
    font-size: 0.93rem;
    background: #FFFFFF;
    color: var(--ink);
  }
  .unlock-fine {
    font-size: 0.8rem;
    color: var(--ink-soft);
    margin: 10px 0 0;
  }
  .unlocked-badge {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 4px 10px;
    border-radius: 6px;
    background: #E3F3EC;
    color: var(--call-bg);
    font-size: 0.8rem;
    font-weight: 700;
    margin-bottom: 10px;
  }

  /* Buttons */
  .btn {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 7px;
    min-height: 46px;
    padding: 10px 18px;
    border-radius: 8px;
    border: 1px solid transparent;
    background: var(--cedar);
    color: #FFFDF9;
    font-family: var(--sans);
    font-size: 0.93rem;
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
    font-size: 0.87rem;
  }
  .btn.call:hover { background: var(--call-hover); color: #FFFDF9; }
  .btn.sm { min-height: 40px; padding: 7px 13px; font-size: 0.85rem; }

  /* Interactive Filter Dock */
  main { padding: 30px 0 72px; }
  .section-title {
    font-family: var(--serif);
    font-size: clamp(1.4rem, 2.4vw, 1.85rem);
    font-weight: 700;
    letter-spacing: -0.02em;
    margin: 0 0 6px;
  }
  .section-sub { color: var(--ink-soft); margin: 0 0 20px; max-width: 62ch; font-size: 0.95rem; }
  .filter-dock {
    background: var(--card);
    border: 1px solid var(--rule);
    border-radius: 12px;
    padding: 18px 20px;
    margin-bottom: 18px;
    box-shadow: 0 4px 16px rgba(16,42,35,0.04);
  }
  .filter-row {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
    align-items: center;
    margin-bottom: 12px;
  }
  .filter-row:last-child { margin-bottom: 0; }
  .filter-label {
    font-size: 0.82rem;
    font-weight: 700;
    color: var(--ink-soft);
    min-width: 54px;
  }
  .pill-btn {
    min-height: 38px;
    padding: 6px 13px;
    border-radius: 999px;
    border: 1px solid var(--rule-strong);
    background: var(--paper);
    color: var(--ink);
    font-family: var(--sans);
    font-size: 0.85rem;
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
  .search-input {
    min-height: 42px;
    padding: 8px 13px;
    border: 1px solid var(--rule-strong);
    border-radius: 8px;
    font-family: var(--sans);
    font-size: 0.91rem;
    background: #FFFDF9;
    color: var(--ink);
    flex: 1 1 220px;
    max-width: 340px;
  }
  .sort-select {
    min-height: 42px;
    padding: 8px 11px;
    border: 1px solid var(--rule-strong);
    border-radius: 8px;
    font-family: var(--sans);
    font-size: 0.87rem;
    font-weight: 600;
    background: #FFFDF9;
    color: var(--ink);
  }
  .results-bar {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
    margin: 0 0 14px;
  }
  .results-count { font-size: 0.93rem; font-weight: 600; color: var(--ink-soft); }

  /* Job Sheet Cards */
  .jobs-grid {
    display: grid;
    grid-template-columns: 1fr;
    gap: 15px;
  }
  .job-card {
    background: var(--card);
    border: 1px solid var(--rule);
    border-radius: 12px;
    padding: 20px 22px;
  }
  .job-card.type-ob { border-left: 5px solid var(--cedar); }
  .job-card.type-gc { border-left: 5px solid var(--call-bg); }
  .job-card.type-plan { border-left: 5px solid var(--slate-ink); }
  .job-card.is-shielded { background: #FDFCFA; }
  .job-top {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 14px;
    flex-wrap: wrap;
    margin-bottom: 10px;
  }
  .job-badges { display: flex; gap: 7px; flex-wrap: wrap; align-items: center; }
  .tag-pill {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 4px 10px;
    border-radius: 6px;
    font-size: 0.79rem;
    font-weight: 700;
  }
  .tag-ob { background: var(--cedar-tint); color: var(--cedar); }
  .tag-gc { background: #E3F3EC; color: var(--call-bg); }
  .tag-inv { background: var(--slate-bg); color: var(--slate-ink); }
  .tag-city { background: var(--tint); color: var(--ink); font-family: var(--mono); font-size: 0.78rem; }
  .tag-watch { background: #E3F3EC; color: var(--call-bg); border: 1px solid #9FD3BC; }
  .tag-flip { background: #FEF3C7; color: #92400E; }
  .tag-sample { background: #E8F1EE; color: var(--pine); border: 1px solid #BDD6CC; }
  .tag-score { font-family: var(--mono); font-size: 0.78rem; font-weight: 700; }
  .tag-score.tier-top { background: var(--pine); color: #FFFDF9; }
  .tag-score.tier-strong { background: #E3F3EC; color: var(--call-bg); }
  .tag-score.tier-std { background: var(--tint); color: var(--ink-soft); }
  .score-factors {
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
    margin: 0 0 8px;
  }
  .factor-chip {
    font-size: 0.76rem;
    font-weight: 600;
    color: var(--pine-soft);
    background: #F1F6F3;
    border: 1px solid #D3E3DA;
    padding: 2px 8px;
    border-radius: 999px;
  }
  .bidscore-band {
    margin-top: 40px;
    background: var(--card);
    border: 1px solid var(--rule);
    border-radius: 12px;
    padding: 24px 26px;
  }
  .bidscore-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 14px;
    margin-top: 16px;
  }
  @media (max-width: 860px) { .bidscore-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
  @media (max-width: 520px) { .bidscore-grid { grid-template-columns: 1fr; } }
  .bs-pillar {
    background: var(--paper);
    border: 1px solid var(--rule);
    border-radius: 9px;
    padding: 14px 15px;
  }
  .bs-pts {
    font-family: var(--mono);
    font-size: 0.78rem;
    font-weight: 700;
    color: var(--cedar);
    margin-bottom: 5px;
  }
  .bs-pillar h3 { margin: 0 0 5px; font-size: 0.96rem; }
  .bs-pillar p { margin: 0; font-size: 0.85rem; color: var(--ink-soft); line-height: 1.48; }
  .job-stage { font-size: 0.81rem; color: var(--ink-soft); font-weight: 600; }

  .job-body {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(210px, 245px);
    gap: 20px;
    align-items: start;
  }
  @media (max-width: 760px) { .job-body { grid-template-columns: 1fr; gap: 12px; } }

  .job-title {
    font-family: var(--serif);
    font-size: 1.22rem;
    line-height: 1.25;
    margin: 0 0 6px;
  }
  .job-title a { color: var(--ink); text-decoration: none; }
  .job-title a:hover { color: var(--cedar); text-decoration: underline; }
  .job-why {
    font-size: 0.93rem;
    font-weight: 500;
    color: var(--ink);
    margin: 0 0 7px;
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
  .money-row strong { font-family: var(--mono); font-size: 1.06rem; color: var(--ink); }

  /* Shielded / Blurred Contact Strip (ExploreDrop style) */
  .shield-bar {
    margin-top: 14px;
    padding: 12px 14px;
    background: var(--paper);
    border: 1px dashed var(--rule-strong);
    border-radius: 9px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
  }
  .shield-items {
    display: flex;
    gap: 10px 14px;
    flex-wrap: wrap;
    align-items: center;
    font-size: 0.84rem;
    color: var(--ink-soft);
  }
  .shield-chip {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    background: var(--card);
    border: 1px solid var(--rule);
    padding: 4px 10px;
    border-radius: 6px;
    font-size: 0.82rem;
    color: var(--ink-soft);
  }
  .blur-mask {
    display: inline-block;
    filter: blur(4px);
    user-select: none;
    pointer-events: none;
    color: var(--ink);
    font-family: var(--mono);
  }

  .job-actions {
    margin-top: 15px;
    padding-top: 14px;
    border-top: 1px solid var(--rule);
    display: flex;
    gap: 9px;
    flex-wrap: wrap;
    align-items: center;
  }

  .dnc-note {
    margin-top: 8px;
    font-size: 0.78rem;
    color: var(--ink-soft);
  }
  /* Expandable Full Details Drawer */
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

  /* Access Tiers Section */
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
    font-size: 1.42rem;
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

  /* Dialog Modals (Newsletter Unlock + 4x6 Postcard) */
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
  dialog.pc-dialog.narrow { max-width: 470px; }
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
  .pc-body { padding: 20px 22px 24px; }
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
    t = re.sub(r"^Master Use Permit\s*[—-]\s*", "Land-Use Filing at ", t)
    t = re.sub(r"^Single Family New\s*[—-]\s*", "New Custom Home at ", t)
    t = re.sub(r"^Tenant Improv(?:e)?ment\s*[—-]\s*", "Commercial Build-Out at ", t)
    t = t.replace(" — ", " at ")
    return t


def _mask_address(addr: str) -> str:
    s = str(addr or "").strip()
    if not s:
        return "Street address locked"
    street_only = re.sub(r"^\s*\d+[A-Za-z\-]*\s+", "", s).strip()
    if street_only and street_only != s:
        return f"•••• {street_only}"
    return "Street address locked"


def _mask_title(p: dict) -> str:
    raw = _plain_title(p)
    addr = str(p.get("address") or "").strip()
    if addr and addr in raw:
        masked = raw.replace(addr, _mask_address(addr))
    else:
        masked = re.sub(r"\b\d{3,6}\b", "••••", raw)
    # Strip trailing permit numbers in parentheses
    masked = re.sub(r"\([A-Za-z0-9\-\s]{4,}\)$", "", masked).strip()
    return masked


def _mask_phone(phone: str) -> str:
    m = re.match(r"^\((\d{3})\)", str(phone or "").strip())
    return f"({m.group(1)}) •••-••••" if m else "(•••) •••-••••"


def _mask_permit_id(pid: str) -> str:
    s = str(pid or "").strip()
    if len(s) <= 4:
        return "••••"
    return s[:3] + "•••••"


def _clean_summary_for_locked(p: dict) -> str:
    """Keep project scope readable while stripping owner names, contractor names, and batch dates."""
    raw = str(p.get("summary") or "").strip()
    if not raw:
        return ""
    # Strip leading metadata header ("Est. $X | Contractor: Y | Owner: Z | Filed: YYYY-MM-DD. ")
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
        return "type-ob", "tag-ob", "Owner-builder (no GC)"
    if p.get("gc_phone"):
        return "type-gc", "tag-gc", "GC phone on file"
    if "pre_construction" in tags:
        return "type-plan", "tag-inv", "Early land use"
    if p.get("absentee_owner"):
        return "type-plan", "tag-inv", "Off-site owner"
    return "", "tag-city", "Active permit"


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
    return f"""<header class="site-header">
  <div class="wrap">
    <div class="nav-bar">
      <a class="brand" href="index.html">{LOGO_SVG}<span>BuildFilings</span></a>
      <nav class="nav-links" aria-label="Main navigation">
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
        else "Email support"
    )
    removal_href = (
        f"mailto:{urllib.parse.quote(contact_email)}?subject={urllib.parse.quote('BuildFilings Listing Removal Request')}"
        f"&body={urllib.parse.quote('Please remove the following permit or business contact from BuildFilings:\\n\\nPermit or address:\\nReason:\\n')}"
        if contact_email
        else "privacy.html"
    )
    return f"""<footer class="site-footer">
  <div class="wrap footer-inner">
    <div><strong>BuildFilings</strong> Puget Sound building permits paired with county tax records and active Washington L&amp;I business registrations. Public records only; verify with the issuing city and confirm TCPA/DNC compliance before contacting any business.</div>
    <div style="display:flex;gap:16px;flex-wrap:wrap;">
      <span>{mail}</span>
      <a href="{html.escape(removal_href)}">Request listing removal</a>
      <a href="terms.html">Terms</a>
      <a href="privacy.html">Privacy</a>
    </div>
  </div>
</footer>"""


def _job_card_html(p: dict, *, locked: bool = False, is_sample: bool = False, unlock_href: str = "index.html#unlock") -> str:
    card_cls, badge_cls, badge_label = _opportunity_badge(p)
    val = float(p.get("valuation") or 0)
    assessed = float(p.get("assessed_value") or 0)
    val_str = f"${val:,.0f}" if val > 0 else "Unlisted"
    assessed_str = f"${assessed:,.0f}" if assessed > 0 else "Unlisted"
    city = html.escape(str(p.get("city") or ""))
    zipcode = html.escape(str(p.get("zip") or ""))
    loc_label = f"{city} {zipcode}".strip()
    stage = html.escape(str(p.get("status") or "Active"))

    sample_pill = '<span class="tag-pill tag-sample">Open sample</span>' if is_sample else ""
    score_val = int(p.get("lead_score") or 0)
    score_tier = "tier-top" if score_val >= 75 else ("tier-strong" if score_val >= 55 else "tier-std")
    score_pill = f'<span class="tag-pill tag-score {score_tier}">BidScore {score_val}</span>' if score_val > 0 else ""
    factors = list(p.get("score_factors") or bidscore_factors(p))
    factors_html = (
        '<div class="score-factors">' + "".join(f'<span class="factor-chip">{html.escape(f)}</span>' for f in factors) + "</div>"
        if factors
        else ""
    )
    flip_pill = (
        f'<span class="tag-pill tag-flip">{stage}</span>'
        if _is_greenlit_status(p) and p.get("status")
        else ""
    )

    if locked:
        masked_title = html.escape(_mask_title(p))
        why = html.escape(_plain_why_locked(p))
        summary = html.escape(_clean_summary_for_locked(p))
        chips = [f'<span class="shield-chip">{LOCK_SVG} Address: <span class="blur-mask">14208</span> {html.escape(_mask_address(str(p.get("address") or "")))}</span>']
        if p.get("gc_phone"):
            chips.append(f'<span class="shield-chip">{PHONE_SVG} {html.escape(_mask_phone(str(p["gc_phone"])))}</span>')
        elif p.get("owner_builder") or p.get("owner_name"):
            chips.append(f'<span class="shield-chip">{LOCK_SVG} Owner &amp; mailing address hidden</span>')
        else:
            chips.append(f'<span class="shield-chip">{LOCK_SVG} Permit link &amp; contacts hidden</span>')

        meta_bits = []
        if p.get("lot_sqft"):
            meta_bits.append(f"Lot: {int(p['lot_sqft']):,} sq ft")
        if p.get("zoning"):
            meta_bits.append(f"Zone: {html.escape(str(p['zoning']))}")
        meta_line = f'<div style="font-size:0.83rem;color:var(--ink-soft);margin-top:8px;">{" &middot; ".join(meta_bits)}</div>' if meta_bits else ""

        return f"""<article class="job-card {card_cls} is-shielded">
  <div class="job-top">
    <div class="job-badges">
      {score_pill}
      <span class="tag-pill {badge_cls}">{badge_label}</span>
      {flip_pill}
      <span class="tag-pill tag-city">{loc_label}</span>
    </div>
    <span class="job-stage">{stage}</span>
  </div>
  <div class="job-body">
    <div>
      <h3 class="job-title">{masked_title}</h3>
      {factors_html}
      <p class="job-why">{why}</p>
      <p class="job-desc">{summary}</p>
      {meta_line}
    </div>
    <div class="money-box">
      <div class="money-row"><span>Estimated Job Budget</span><strong>{val_str}</strong></div>
      <div class="money-row"><span>Property Value (County Tax)</span><strong>{assessed_str}</strong></div>
    </div>
  </div>
  <div class="shield-bar">
    <div class="shield-items">{"".join(chips)}</div>
    <a class="btn sm" href="{html.escape(unlock_href)}">{LOCK_SVG} Unlock full record</a>
  </div>
</article>"""

    # Open / unlocked card view
    title = html.escape(_plain_title(p))
    why = html.escape(_plain_why_unlocked(p))
    summary = html.escape(str(p.get("summary") or ""))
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
        actions.append(f'<a class="btn secondary sm" href="{maps_url}" target="_blank" rel="noopener">{MAP_SVG} Street View</a>')
    actions.append(f'<a class="btn secondary sm" href="{url}" target="_blank" rel="noopener">{DOC_SVG} City Permit</a>')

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

    detail_items = "".join(f'<div class="detail-item"><span>{k}</span><strong>{v}</strong></div>' for k, v in details)

    dnc_line = (
        '<div class="dnc-note">Phone from active WA L&amp;I public business registry. Not DNC-scrubbed; manual B2B inquiries only.</div>'
        if p.get("gc_phone")
        else ""
    )

    return f"""<article class="job-card {card_cls}">
  <div class="job-top">
    <div class="job-badges">
      {sample_pill}
      {score_pill}
      <span class="tag-pill {badge_cls}">{badge_label}</span>
      {flip_pill}
      <span class="tag-pill tag-city">{loc_label}</span>
    </div>
    <span class="job-stage">{stage}</span>
  </div>
  <div class="job-body">
    <div>
      <h3 class="job-title"><a href="{url}" target="_blank" rel="noopener">{title}</a></h3>
      {factors_html}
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
  {dnc_line}
  <details class="more-details">
    <summary>Permit &amp; property details</summary>
    <div class="detail-grid">{detail_items}</div>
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

    sample_ids = _pick_sample_ids(permits, count=2)
    # Place the 2 open sample records first so visitors immediately inspect real unlocked data
    ordered_permits = sorted(permits, key=lambda p: 0 if str(p.get("id") or "") in sample_ids else 1)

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
            "summary": str(p.get("summary") or ""),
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
            "masked_address": _mask_address(str(p.get("address") or "")),
            "masked_phone": _mask_phone(str(p.get("gc_phone") or "")) if p.get("gc_phone") else "",
            "masked_why": _plain_why_locked(p),
            "masked_summary": _clean_summary_for_locked(p),
            "priv": _encode_priv(priv_payload),
        }
        if is_sample:
            # Open sample records expose their preview fields right away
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

<section class="hero-band" id="unlock">
  <div class="wrap hero-grid">
    <div>
      <div class="live-pill"><span class="live-dot" aria-hidden="true"></span>Live Puget Sound permit index</div>
      <h1>Active building permits across Seattle, the Eastside, and South Sound.</h1>
      <p class="hero-sub">
        Filter current residential and commercial filings by city, trade, or ZIP code. Every permit is ranked by <strong>BidScore (0–100)</strong> using county property equity, direct buyer access, project stage, and budget fit.
      </p>
      <div class="hero-proof">
        <span><strong>{len(permits)}</strong> active filings</span>
        <span><strong>{len(present_cities) or 3}</strong> cities &amp; counties</span>
        <span><strong>${total_val:,.0f}</strong> listed project value</span>
        <span><strong>{ob_count}</strong> owner-builder</span>
        <span><strong>{gc_phone_count}</strong> GC phones on file</span>
      </div>
    </div>

    <div class="unlock-card" id="hero-unlock-box">
      <div id="hero-locked-view">
        <h2>Unlock all {len(permits)} full records</h2>
        <p>Two listings below are open samples. Join our free newsletter to unblur exact street addresses, county tax mailing addresses, WA L&amp;I business phone numbers, intro texts, and CSV exports.</p>
        <form id="hero-unlock-form">
          <div class="field-group">
            <label for="hero-email">Work email</label>
            <input class="text-input" id="hero-email" type="email" required placeholder="you@company.com" autocomplete="email">
          </div>
          <div class="field-group">
            <label for="hero-trade">Primary trade</label>
            <select class="select-input" id="hero-trade">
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
          <button class="btn" type="submit" style="width:100%;">Unlock full access free</button>
          <p class="unlock-fine">Free newsletter access. Opt out anytime in one click.</p>
        </form>
      </div>
      <div id="hero-unlocked-view" style="display:none;">
        <div class="unlocked-badge">Full access active</div>
        <h2>All {len(permits)} permits unlocked</h2>
        <p>Signed in as <strong id="hero-member-email"></strong>. Exact addresses, owner records, WA L&amp;I phones, intro scripts, and 4&times;6 postcards are open below.</p>
        <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;">
          <button class="btn sm" id="hero-dl-btn" type="button">{DOWNLOAD_SVG} Export filtered CSV</button>
          <button class="btn secondary sm" id="hero-switch-btn" type="button">Lock / switch email</button>
        </div>
      </div>
    </div>
  </div>
</section>

<main id="jobs">
  <div class="wrap">
    <div class="filter-dock" role="region" aria-label="Filter building permits">
      <div class="filter-row">
        <span class="filter-label">Area</span>
        <button class="pill-btn active" data-city="" type="button">All Puget Sound</button>
        {city_pills_html}
      </div>

      <div class="filter-row">
        <span class="filter-label">Signal</span>
        <button class="pill-btn special-ob" id="btn-ob" type="button">Owner-builder ({ob_count})</button>
        <button class="pill-btn special-gc" id="btn-gc" type="button">GC phone on file ({gc_phone_count})</button>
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
        <button class="pill-btn" data-trade="pre_construction" type="button">Early Land Use</button>
      </div>

      <div class="filter-row" style="margin-top:12px;padding-top:12px;border-top:1px solid var(--rule);">
        <input class="search-input" id="f-search" type="text" placeholder="Search ZIP code, street name, trade, or keyword..." aria-label="Search permits by ZIP code, street, or keyword">
        <select class="sort-select" id="f-sort" aria-label="Sort permits">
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
      <div class="results-count" id="match-count">Showing {len(permits)} active permits</div>
      <div id="access-hint" style="font-size:0.84rem;color:var(--ink-soft);">Two sample records are open. Sign up above to unblur all addresses, owners, and phone numbers.</div>
    </div>

    <div class="jobs-grid" id="permit-ledger">
      {fallback_cards if fallback_cards else '<div class="job-card">No active permits loaded.</div>'}
    </div>

    <section class="bidscore-band" id="bidscore">
      <h2 class="section-title">How BidScore (0–100) ranks jobs</h2>
      <p class="section-sub" style="margin-bottom:0;">City portals dump small outlet swaps, public agency projects, and multi-million dollar custom builds in the same raw list. BidScore filters out government projects and ranks every biddable permit across four practical signals.</p>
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
            <span class="tag-pill tag-city">Newsletter access</span>
            <h3 style="font-family:var(--serif);font-size:1.28rem;margin:10px 0 4px;">Full board access</h3>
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
            <span class="tag-pill tag-ob">Pro monitoring</span>
            <h3 style="font-family:var(--serif);font-size:1.28rem;margin:10px 0 4px;">Territory &amp; builder alerts</h3>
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

    <h2 class="section-title" style="margin-top:44px;">Browse by city, trade, or ZIP code</h2>
    <p class="section-sub" style="margin-bottom:14px;">Direct views for individual Puget Sound areas and building trades.</p>
    <div class="browse-links">{related}</div>
  </div>
</main>

{_footer_html(contact_email)}

<dialog class="pc-dialog narrow" id="unlock-modal" aria-labelledby="unlock-modal-title">
  <div class="pc-head">
    <strong id="unlock-modal-title">Unlock all {len(permits)} permit records</strong>
    <button class="btn ghost-light sm" id="unlock-close" type="button">Close</button>
  </div>
  <div class="pc-body">
    <p style="margin:0 0 14px;font-size:0.92rem;color:var(--ink-soft);">Enter your email to reveal exact street numbers, property owners, WA L&amp;I phone numbers, intro scripts, 4&times;6 postcards, and CSV exports.</p>
    <form id="modal-unlock-form">
      <div class="field-group">
        <label for="modal-email">Work email</label>
        <input class="text-input" id="modal-email" type="email" required placeholder="you@company.com" autocomplete="email">
      </div>
      <div class="field-group">
        <label for="modal-trade">Primary trade</label>
        <select class="select-input" id="modal-trade">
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
  const btn = document.getElementById("btn-saved");
  if (btn) btn.textContent = "Saved & Watched (" + RAW_PERMITS.filter(isSavedOrWatched).length + ")";
}}
function badgeFor(p) {{
  if (p.owner_builder) return ["type-ob", "tag-ob", "Owner-builder (no GC)"];
  if (p.has_gc_phone) return ["type-gc", "tag-gc", "GC phone on file"];
  if ((p.tags || []).includes("pre_construction")) return ["type-plan", "tag-inv", "Early land use"];
  if (p.absentee_owner) return ["type-plan", "tag-inv", "Off-site owner"];
  return ["", "tag-city", "Active permit"];
}}

function syncUnlockUI() {{
  const unlocked = Boolean(memberEmail);
  document.getElementById("hero-locked-view").style.display = unlocked ? "none" : "block";
  document.getElementById("hero-unlocked-view").style.display = unlocked ? "block" : "none";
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
      ? "Full access unlocked. Click Permit & property details on any listing for zoning, lot size, and county tax links."
      : "Two sample records are open. Sign up with your email to unblur exact addresses, owners, and WA L&I phones.";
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
    el.innerHTML = '<div class="job-card"><strong>No permits matched those filters.</strong><p class="job-desc" style="margin-top:6px;">Click Reset above or broaden your ZIP or trade filter.</p></div>';
    return;
  }}

  el.innerHTML = rows.map((p, idx) => {{
    const [cardCls, badgeCls, badgeLabel] = badgeFor(p);
    const loc = (p.city + " " + p.zip).trim();
    const priv = getPriv(p);
    const isOpen = Boolean(priv);
    const saved = savedJobs.has(p.key);
    const stagePill = (p.greenlit && p.status) ? '<span class="tag-pill tag-flip">' + esc(p.status) + '</span>' : '';
    const scoreTier = p.lead_score >= 75 ? 'tier-top' : (p.lead_score >= 55 ? 'tier-strong' : 'tier-std');
    const scorePill = p.lead_score > 0 ? '<span class="tag-pill tag-score ' + scoreTier + '">BidScore ' + Number(p.lead_score) + '</span>' : '';
    const factorsHtml = (p.score_factors && p.score_factors.length)
      ? '<div class="score-factors">' + p.score_factors.map(f => '<span class="factor-chip">' + esc(f) + '</span>').join("") + '</div>'
      : '';

    if (!isOpen) {{
      const chips = ['<span class="shield-chip">' + LOCK_ICON + ' Address: <span class="blur-mask">14208</span> ' + esc(p.masked_address) + '</span>'];
      if (p.has_gc_phone) {{
        chips.push('<span class="shield-chip">' + PHONE_ICON + ' ' + esc(p.masked_phone) + '</span>');
      }} else if (p.owner_builder) {{
        chips.push('<span class="shield-chip">' + LOCK_ICON + ' Owner &amp; mailing address hidden</span>');
      }} else {{
        chips.push('<span class="shield-chip">' + LOCK_ICON + ' Permit link &amp; contacts hidden</span>');
      }}
      const metaBits = [];
      if (p.lot_sqft > 0) metaBits.push("Lot: " + Number(p.lot_sqft).toLocaleString("en-US") + " sq ft");
      if (p.zoning) metaBits.push("Zone: " + esc(p.zoning));
      const metaLine = metaBits.length ? '<div style="font-size:0.83rem;color:var(--ink-soft);margin-top:8px;">' + metaBits.join(" &middot; ") + '</div>' : '';

      return '<article class="job-card ' + cardCls + ' is-shielded">'
        + '<div class="job-top">'
        +   '<div class="job-badges">'
        +     scorePill
        +     '<span class="tag-pill ' + badgeCls + '">' + badgeLabel + '</span>'
        +     stagePill
        +     '<span class="tag-pill tag-city">' + esc(loc) + '</span>'
        +   '</div>'
        +   '<span class="job-stage">' + esc(p.status) + '</span>'
        + '</div>'
        + '<div class="job-body">'
        +   '<div>'
        +     '<h3 class="job-title">' + esc(p.masked_title) + '</h3>'
        +     factorsHtml
        +     '<p class="job-why">' + esc(p.masked_why) + '</p>'
        +     '<p class="job-desc">' + esc(p.masked_summary) + '</p>'
        +     metaLine
        +   '</div>'
        +   '<div class="money-box">'
        +     '<div class="money-row"><span>Estimated Job Budget</span><strong>' + fmtMoney(p.valuation) + '</strong></div>'
        +     '<div class="money-row"><span>Property Value (County Tax)</span><strong>' + fmtMoney(p.assessed_value) + '</strong></div>'
        +   '</div>'
        + '</div>'
        + '<div class="shield-bar">'
        +   '<div class="shield-items">' + chips.join("") + '</div>'
        +   '<div style="display:flex;gap:8px;flex-wrap:wrap;">'
        +     '<button class="btn secondary sm js-save-job" type="button" data-key="' + esc(p.key) + '">' + (saved ? 'Saved &#10003;' : 'Save') + '</button>'
        +     '<button class="btn sm js-open-unlock" type="button">' + LOCK_ICON + ' Unlock full record</button>'
        +   '</div>'
        + '</div>'
        + '</article>';
    }}

    const watched = isWatchedContractor(p);
    const actions = [];
    if (priv.gc_phone) {{
      actions.push('<a class="btn call sm" href="tel:' + esc(priv.gc_phone) + '">' + PHONE_ICON + ' Call ' + esc(priv.gc_phone) + '</a>');
    }}
    if (priv.sms_url) {{
      actions.push('<a class="btn secondary sm" href="' + esc(priv.sms_url) + '">' + SMS_ICON + ' Text GC</a>');
    }}
    actions.push('<button class="btn secondary sm js-copy-script" type="button" data-idx="' + idx + '">' + COPY_ICON + ' Copy Intro Script</button>');
    if (priv.address || priv.mailing_address) {{
      actions.push('<button class="btn secondary sm js-open-postcard" type="button" data-idx="' + idx + '">' + MAIL_ICON + ' Preview 4&times;6 Postcard</button>');
    }}
    if (priv.contractor && !p.owner_builder) {{
      actions.push('<button class="btn secondary sm js-watch-gc" type="button" data-gc="' + esc(priv.contractor) + '">' + (watched ? 'Watching Builder &#10003;' : '+ Watch Builder') + '</button>');
    }}
    actions.push('<button class="btn secondary sm js-save-job" type="button" data-key="' + esc(p.key) + '">' + (saved ? 'Saved &#10003;' : 'Save Job') + '</button>');
    if (priv.maps_url) {{
      actions.push('<a class="btn secondary sm" href="' + esc(priv.maps_url) + '" target="_blank" rel="noopener">' + MAP_ICON + ' Street View</a>');
    }}
    actions.push('<a class="btn secondary sm" href="' + esc(priv.url || "#") + '" target="_blank" rel="noopener">' + DOC_ICON + ' City Permit</a>');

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

    const sampleBadge = (!unlocked && p.sample) ? '<span class="tag-pill tag-sample">Open sample</span>' : '';
    const watchBadge = watched ? '<span class="tag-pill tag-watch">Watched Builder</span>' : '';
    const dncNote = priv.gc_phone ? '<div class="dnc-note">Phone from active WA L&amp;I public business registry. Not DNC-scrubbed; manual B2B inquiries only.</div>' : '';

    return '<article class="job-card ' + cardCls + '">'
      + '<div class="job-top">'
      +   '<div class="job-badges">'
      +     sampleBadge
      +     scorePill
      +     '<span class="tag-pill ' + badgeCls + '">' + badgeLabel + '</span>'
      +     watchBadge
      +     stagePill
      +     '<span class="tag-pill tag-city">' + esc(loc) + '</span>'
      +   '</div>'
      +   '<span class="job-stage">' + esc(p.status) + '</span>'
      + '</div>'
      + '<div class="job-body">'
      +   '<div>'
      +     '<h3 class="job-title"><a href="' + esc(priv.url || "#") + '" target="_blank" rel="noopener">' + esc(priv.title) + '</a></h3>'
      +     factorsHtml
      +     '<p class="job-why">' + esc(priv.why) + '</p>'
      +     '<p class="job-desc">' + esc(priv.summary) + '</p>'
      +   '</div>'
      +   '<div class="money-box">'
      +     '<div class="money-row"><span>Estimated Job Budget</span><strong>' + fmtMoney(p.valuation) + '</strong></div>'
      +     '<div class="money-row"><span>Property Value (County Tax)</span><strong>' + fmtMoney(p.assessed_value) + '</strong></div>'
      +   '</div>'
      + '</div>'
      + '<div class="job-actions">' + actions.join("") + '</div>'
      + dncNote
      + '<details class="more-details">'
      +   '<summary>Permit &amp; property details</summary>'
      +   '<div class="detail-grid">' + details.map(([k,v]) => '<div class="detail-item"><span>' + k + '</span><strong>' + v + '</strong></div>').join("") + '</div>'
      + '</details>'
      + '</article>';
  }}).join("");

  el.querySelectorAll(".js-open-unlock").forEach(btn => btn.addEventListener("click", openUnlockModal));
  el.querySelectorAll(".js-copy-script").forEach(btn => {{
    btn.addEventListener("click", () => {{
      const priv = getPriv(rows[Number(btn.dataset.idx)]);
      if (priv && navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(priv.outreach_script || "");
      btn.textContent = "Copied Intro Script";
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
    + '<div style="color:#F4C4A8;font-size:12px;font-weight:700;">Local ' + esc(p.city || "Puget Sound") + ' builder</div>'
    + '<div style="font-family:var(--serif);font-size:1.3rem;font-weight:700;margin:8px 0 10px;">Planning work at ' + esc(site) + '?</div>'
    + '<p style="margin:0 0 14px;font-size:0.88rem;color:rgba(255,253,249,0.86);">We saw the permit filing for your property. We are a licensed crew working nearby and can give you a clear second quote or take on a phase you have not booked yet.</p>'
    + '<div style="background:#C84B1F;display:inline-block;padding:7px 12px;border-radius:6px;font-size:0.84rem;font-weight:700;">' + esc(co) + ' | ' + esc(contact) + '</div>'
    + '</div>'
    + '<div class="pc-card-preview" style="padding:20px;display:flex;justify-content:space-between;gap:18px;flex-wrap:wrap;">'
    +   '<div style="flex:1 1 240px;font-size:0.85rem;border-right:1px solid var(--rule);padding-right:14px;">'
    +     '<p style="margin:0 0 8px;"><strong>Hi ' + esc(owner) + ',</strong></p>'
    +     '<p style="margin:0 0 10px;">Saw the permit filing at <strong>' + esc(site) + '</strong>. Reach out anytime if you want a comparison quote.</p>'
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
      const hayParts = [p.city, p.zip, p.masked_address, p.masked_title, p.masked_summary, p.nice_tags, p.status];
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
document.getElementById("f-sort").addEventListener("change", e => {{
  state.sort = e.target.value;
  applyFilters();
}});
document.getElementById("f-reset").addEventListener("click", () => {{
  state.city = ""; state.trade = ""; state.ob = false; state.gc = false; state.greenlit = false; state.savedOnly = false; state.sort = "bidscore"; state.q = "";
  document.querySelectorAll("[data-city]").forEach(b => b.classList.toggle("active", b.dataset.city === ""));
  document.querySelectorAll("[data-trade]").forEach(b => b.classList.toggle("active", b.dataset.trade === ""));
  document.getElementById("btn-ob").classList.remove("active");
  document.getElementById("btn-gc").classList.remove("active");
  document.getElementById("btn-greenlit").classList.remove("active");
  document.getElementById("btn-saved").classList.remove("active");
  document.getElementById("f-search").value = "";
  document.getElementById("f-sort").value = "bidscore";
  applyFilters();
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
<section class="hero-band" style="padding:32px 0 36px;">
  <div class="wrap">
    <div class="live-pill"><span class="live-dot" aria-hidden="true"></span><a href="index.html" style="color:#D1F0E0;text-decoration:none;">All Puget Sound permits</a></div>
    <h1 style="font-size:clamp(1.7rem,3.4vw,2.4rem);">{html.escape(heading)}</h1>
    <p class="hero-sub" style="margin-bottom:18px;">{html.escape(intro)} {len(permits)} active filings totaling ${total_val:,.0f} in listed project value.</p>
    <div style="display:flex;gap:10px;flex-wrap:wrap;">
      <a class="btn" href="index.html#unlock">{LOCK_SVG} Unlock full addresses &amp; phones</a>
      <a class="btn ghost-light" href="index.html#jobs">Open live filter</a>
    </div>
  </div>
</section>
<main>
  <div class="wrap">
    <div class="jobs-grid">
      {"".join(cards) if cards else '<div class="job-card">No active permits matched this area right now.</div>'}
    </div>
    <h2 class="section-title" style="margin-top:40px;">Other Puget Sound areas &amp; trades</h2>
    <div class="browse-links">{related}</div>
  </div>
</main>
{_footer_html(contact_email)}
<script>
document.querySelectorAll(".copy-script-btn").forEach(function(btn) {{
  btn.addEventListener("click", function() {{
    var txt = btn.getAttribute("data-script") || "";
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(txt);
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
{_header_html(is_index=False)}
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

    # Remove any legacy unshielded public CSV so visitors unlock via the newsletter gate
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
