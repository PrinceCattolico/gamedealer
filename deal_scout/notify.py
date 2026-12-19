from __future__ import annotations

import csv
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from .config import PROJECT_ROOT, load_env_file
from .db import ingest_deals, ingest_stores, query_deals, run_named_query, seed_demo_data
from .fetcher import fetch_deals, fetch_stores


def format_digest(deals: list[dict], limit: int = 8) -> str:
    if not deals:
        return "No all-time-low PC deals found in this run."
    lines = ["**gamedealer — Daily Top Deals**", ""]
    for d in deals[:limit]:
        lines.append(
            f"- **{d['title']}** — ${d['sale_price']:.2f} "
            f"(-{d['savings_pct']:.0f}% at {d['store_name']}, tracked low ${d['historical_low']:.2f})"
        )
    return "\n".join(lines)


def write_daily_snapshots(deals: list[dict], out_dir: Path | None = None) -> tuple[Path, Path]:
    target_dir = out_dir or (PROJECT_ROOT / "data")
    target_dir.mkdir(parents=True, exist_ok=True)

    csv_path = target_dir / "latest_deals.csv"
    fields = [
        "game_id", "title", "store_name", "sale_price", "normal_price",
        "savings_pct", "historical_low", "is_all_time_low", "steam_rating_pct",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for d in deals[:40]:
            writer.writerow({k: d.get(k, "") for k in fields})

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    md_path = target_dir / "DAILY_DEALS.md"
    md_lines = [
        f"# Daily PC Game Deals Snapshot ({today})",
        "",
        "| Game | Store | Sale | Normal | Save | Tracked Low | Steam Rating |",
        "| :--- | :--- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for d in deals[:25]:
        rating = f"{d['steam_rating_pct']}%" if d.get("steam_rating_pct") else "-"
        md_lines.append(
            f"| {d['title']} | {d['store_name']} | ${d['sale_price']:.2f} | "
            f"${d['normal_price']:.2f} | -{d['savings_pct']:.0f}% | "
            f"${d['historical_low']:.2f} | {rating} |"
        )
    md_lines.append("")
    md_path.write_text("\n".join(md_lines), encoding="utf-8")
    return csv_path, md_path


def send_discord_webhook(webhook_url: str, message: str) -> None:
    payload = json.dumps({"content": message[:1950]}).encode("utf-8")
    req = urllib.request.Request(
        webhook_url,
        data=payload,
        headers={"Content-Type": "application/json", "User-Agent": "GameDealScout/1.0"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        resp.read()


def run_daily_digest(
    db_path: str | Path | None = None,
    max_price: float = 20.0,
    write_snapshot: bool = True,
) -> int:
    load_env_file()
    try:
        ingest_stores(fetch_stores(), db_path)
        ingest_deals(fetch_deals(limit=40, max_price=max_price, min_steam_rating=75), db_path)
    except urllib.error.URLError as exc:
        print(f"Sync skipped ({exc}); using existing/seeded database.", file=sys.stderr)
        seed_demo_data(db_path)

    deals = run_named_query("all_time_lows", db_path)
    all_latest = query_deals(limit=40, db_path=db_path)
    if write_snapshot:
        csv_path, md_path = write_daily_snapshots(all_latest)
        print(f"Updated snapshots: {csv_path.name}, {md_path.name}")

    digest = format_digest(deals)
    print(digest)

    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        Path(summary_path).write_text(digest + "\n", encoding="utf-8")

    webhook = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    if webhook:
        send_discord_webhook(webhook, digest)
        print("Sent digest to Discord webhook.")
    return 0


if __name__ == "__main__":
    sys.exit(run_daily_digest())
