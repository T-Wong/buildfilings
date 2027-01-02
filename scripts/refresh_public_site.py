#!/usr/bin/env python3
"""Standalone Monday morning Puget Sound permit refresh for GitHub Pages.

Uses only Python standard library + public municipal/county/WA L&I open-data APIs.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from public_builder.digest_builder import filter_and_rank  # noqa: E402
from public_builder.live_sources import (  # noqa: E402
    LIVE_ADAPTERS,
    enrich_permits_with_parcels,
    fetch_live_source,
)
from public_builder.seo_builder import build_seo_site  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, default=14)
    parser.add_argument("--min-value", type=float, default=20000.0)
    parser.add_argument("--max-value", type=float, default=2500000.0)
    parser.add_argument("--limit", type=int, default=120)
    parser.add_argument("--out-dir", default=".")
    parser.add_argument("--base-url", default="https://t-wong.github.io/buildfilings")
    parser.add_argument("--contact-email", default="wongtyler1@gmail.com")
    args = parser.parse_args()

    all_permits: list[dict] = []
    for name in LIVE_ADAPTERS:
        try:
            rows = fetch_live_source(name, days=args.days, limit=150)
            print(f"[refresh] {name}: fetched {len(rows)} permits")
            all_permits.extend(rows)
        except Exception as exc:  # noqa: BLE001
            print(f"[refresh] {name}: WARNING {type(exc).__name__}: {exc}")

    ranked = filter_and_rank(
        all_permits,
        min_value=args.min_value,
        max_value=args.max_value,
        early_only=True,
        limit=max(args.limit + 45, 165),
    )
    if len(ranked) < 5:
        print(f"[refresh] ERROR: only {len(ranked)} permits ranked; aborting fail-closed.")
        return 1

    n_enr = enrich_permits_with_parcels(ranked)
    print(f"[refresh] enriched {n_enr}/{len(ranked)} permits with county assessor + WA L&I contacts")
    ranked = filter_and_rank(
        ranked,
        min_value=args.min_value,
        max_value=args.max_value,
        early_only=True,
        limit=args.limit,
    )

    out_dir = Path(args.out_dir).resolve()
    # Clean previous dynamic *-permits.html, builder-*.html, and permit-*.html pages before writing fresh set
    for old_page in (
        list(out_dir.glob("*-permits.html"))
        + list(out_dir.glob("builder-*.html"))
        + list(out_dir.glob("permit-*.html"))
    ):
        old_page.unlink(missing_ok=True)

    written = build_seo_site(
        ranked,
        out_dir,
        base_url=args.base_url,
        contact_email=args.contact_email,
    )
    print(f"[refresh] built {len(written)} files ({len(ranked)} active permits) in {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
