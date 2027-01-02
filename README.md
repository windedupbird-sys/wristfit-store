# WristFit SG Store (`wristfitsg.store`)

Companion **Singapore watch & grey-market price reference** for [wristfitsg.com](https://wristfitsg.com/).

- Hosted on **GitHub Pages** from `main` branch (`/`).
- Every model's ref, diameter, lug-to-lug, and SG RRP is synced from `wristfitsg.com`.
- Overseas listings automatically compute **estimated landed SGD** (converted FX + **9% SG import GST** above S$400 CIF).
- Listings older than **14 days** are flagged **Stale**, and listings above SG RRP are flagged **Above RRP**.
- **Weekly refresh policy:** Refreshed weekly (Mondays). **Carousell listings are excluded** — use transparent SG retailers (Sky Watches, H2 Hub, City Chain, CreationWatches) or established grey/market benchmarks (Jomashop, SakuraWatches, Chrono24).

## Updating listings

1. Edit `data/prices.json` under `"models": { "<slug>": [...] }`:
   ```json
   {
     "retailer": "Example Grey Dealer",
     "kind": "Grey",
     "condition": "New",
     "currency": "USD",
     "sticker_price": 3200,
     "overseas": true,
     "checked_at": "2027-01-01",
     "url": "https://example.com/listing"
   }
   ```
   - `kind`: `"AD"`, `"Grey"`, or `"Pre-owned"`
   - `overseas`: `true` applies 9% SG import GST when `sticker_price * fx > S$400`
2. Run the validator & landed-SGD calculator:
   ```bash
   python3 scripts/validate_and_build.py --refresh-fx
   ```
3. Commit and push to `main` (GitHub Actions also validates on every push/PR and refreshes FX weekly).

## Disclaimer

Price reference only — not an endorsement or affiliation with any retailer. Always verify warranty, box/papers, serial, and stock with the seller before paying.
