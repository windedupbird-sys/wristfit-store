#!/usr/bin/env python3
"""Validate WristFit SG Store JSON data, optionally refresh FX, and compute landed SGD.

Zero third-party dependencies. Designed for local runs and weekly GitHub Actions.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
MODELS_PATH = ROOT / "data" / "models.json"
PRICES_PATH = ROOT / "data" / "prices.json"

ALLOWED_KINDS = {"AD", "Grey", "Pre-owned"}
ALLOWED_L2L_SOURCES = {"official", "third-party", "unpublished"}
BLOCKED_DOMAINS = ("carousell.sg", "carousell.com")
STALE_DAYS = 14
FRANKFURTER_URL = "https://api.frankfurter.app/latest?from=SGD&to=AUD,USD,EUR,JPY"


def fetch_fx_to_sgd() -> dict[str, float] | None:
    try:
        req = Request(FRANKFURTER_URL, headers={"User-Agent": "WristFitSG-Store/1.0"})
        with urlopen(req, timeout=15) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        rates = payload.get("rates") or {}
        out: dict[str, float] = {"SGD": 1.0}
        for ccy in ("AUD", "USD", "EUR", "JPY"):
            val = rates.get(ccy)
            if val and val > 0:
                out[ccy] = round(1.0 / float(val), 6)
        return out if len(out) > 1 else None
    except Exception as exc:
        print(f"warning: FX refresh failed ({exc}); keeping existing rates", file=sys.stderr)
        return None


def compute_landed_sgd(
    sticker: float,
    currency: str,
    overseas: bool,
    fx_rates: dict[str, float],
    gst_rate: float,
    gst_threshold: float,
) -> tuple[float, float, bool]:
    if currency not in fx_rates:
        raise ValueError(f"Unknown currency: {currency}")
    base_sgd = round(sticker * fx_rates[currency], 2)
    gst_applied = overseas and base_sgd > gst_threshold
    landed = round(base_sgd * (1.0 + gst_rate), 2) if gst_applied else base_sgd
    return base_sgd, landed, gst_applied


def validate_and_build(refresh_fx: bool = False, write: bool = True) -> int:
    models_doc = json.loads(MODELS_PATH.read_text(encoding="utf-8"))
    prices_doc = json.loads(PRICES_PATH.read_text(encoding="utf-8"))

    models = models_doc.get("models")
    if not isinstance(models, list) or not models:
        print("error: data/models.json must contain a non-empty 'models' list", file=sys.stderr)
        return 1

    slug_map: dict[str, dict] = {}
    for m in models:
        slug = m.get("slug")
        if not slug or slug in slug_map:
            print(f"error: invalid or duplicate slug: {slug!r}", file=sys.stderr)
            return 1
        if m.get("l2l_source") not in ALLOWED_L2L_SOURCES:
            print(f"error: invalid l2l_source on {slug}: {m.get('l2l_source')!r}", file=sys.stderr)
            return 1
        if m.get("msrp_sgd") is not None and (not isinstance(m["msrp_sgd"], (int, float)) or m["msrp_sgd"] <= 0):
            print(f"error: invalid msrp_sgd on {slug}: {m['msrp_sgd']!r}", file=sys.stderr)
            return 1
        if not str(m.get("wristfit_url", "")).startswith("https://wristfitsg.com/"):
            print(f"error: wristfit_url must point to https://wristfitsg.com/ on {slug}", file=sys.stderr)
            return 1
        slug_map[slug] = m

    if refresh_fx:
        fresh = fetch_fx_to_sgd()
        if fresh:
            prices_doc["fx_rates_to_sgd"].update(fresh)
            prices_doc["fx_updated_at"] = dt.date.today().isoformat()
            print(f"refreshed FX rates ({prices_doc['fx_updated_at']}): {fresh}")

    fx_rates = prices_doc["fx_rates_to_sgd"]
    gst_rate = float(prices_doc.get("gst_rate", 0.09))
    gst_threshold = float(prices_doc.get("gst_threshold_sgd", 400.0))
    today = dt.date.today()

    stale_count = 0
    above_rrp_count = 0
    listing_count = 0

    for slug, entries in (prices_doc.get("models") or {}).items():
        if slug not in slug_map:
            print(f"error: prices.json references unknown model slug: {slug!r}", file=sys.stderr)
            return 1
        msrp = slug_map[slug].get("msrp_sgd")
        for idx, e in enumerate(entries):
            listing_count += 1
            if e.get("kind") not in ALLOWED_KINDS:
                print(f"error: {slug}[{idx}] invalid kind {e.get('kind')!r}", file=sys.stderr)
                return 1
            sticker = e.get("sticker_price")
            if not isinstance(sticker, (int, float)) or sticker <= 0:
                print(f"error: {slug}[{idx}] invalid sticker_price {sticker!r}", file=sys.stderr)
                return 1
            checked_str = e.get("checked_at")
            checked_dt = dt.date.fromisoformat(checked_str)
            url_str = str(e.get("url") or "").lower()
            if any(bad in url_str for bad in BLOCKED_DOMAINS):
                print(f"error: {slug}[{idx}] blocked source domain (Carousell skipped by policy): {url_str}", file=sys.stderr)
                return 1
            overseas = bool(e.get("overseas", False))
            base_sgd, landed_sgd, gst_applied = compute_landed_sgd(
                float(sticker), e["currency"], overseas, fx_rates, gst_rate, gst_threshold
            )
            e["price_sgd_ex_gst"] = base_sgd
            e["gst_landed_sgd"] = landed_sgd
            e["gst_applied"] = gst_applied
            age_days = (today - checked_dt).days
            if age_days > STALE_DAYS:
                stale_count += 1
                print(f"warning: STALE ({age_days}d) {slug} — {e.get('retailer')}")
            if msrp is not None and landed_sgd > msrp:
                above_rrp_count += 1
                print(f"warning: ABOVE RRP {slug} — landed S${landed_sgd:,.0f} > RRP S${msrp:,.0f}")

    if write:
        PRICES_PATH.write_text(json.dumps(prices_doc, indent=2) + "\n", encoding="utf-8")

    print(
        f"OK: {len(slug_map)} models, {listing_count} listing(s), "
        f"{stale_count} stale (>{STALE_DAYS}d), {above_rrp_count} above RRP."
    )
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh-fx", action="store_true", help="Refresh FX rates from Frankfurter API")
    ap.add_argument("--check-only", action="store_true", help="Validate without modifying prices.json")
    args = ap.parse_args()
    return validate_and_build(refresh_fx=args.refresh_fx, write=not args.check_only)


if __name__ == "__main__":
    raise SystemExit(main())
