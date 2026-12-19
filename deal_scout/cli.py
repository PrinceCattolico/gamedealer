from __future__ import annotations

import argparse
import csv
import sys
import urllib.error
from pathlib import Path

from .config import get_flask_config
from .db import (
    add_watchlist_item,
    get_game_price_history,
    ingest_deals,
    ingest_stores,
    init_db,
    query_deals,
    run_named_query,
    seed_demo_data,
)
from .fetcher import fetch_deals, fetch_stores


def _print_table(headers: list[str], rows: list[list[object]]) -> None:
    if not rows:
        print("  (no records found)")
        return
    str_rows = [[str(c) for c in r] for r in rows]
    widths = [max(len(h), *(len(r[i]) for r in str_rows)) for i, h in enumerate(headers)]
    sep = "+-" + "-+-".join("-" * w for w in widths) + "-+"
    fmt = "| " + " | ".join(f"{{:<{w}}}" for w in widths) + " |"
    print(sep)
    print(fmt.format(*headers))
    print(sep)
    for r in str_rows:
        print(fmt.format(*r))
    print(sep)


def cmd_init(args: argparse.Namespace) -> int:
    path = init_db(args.db)
    print(f"Initialized PC Game Deal Scout database at: {path}")
    return 0


def cmd_seed(args: argparse.Namespace) -> int:
    count = seed_demo_data(args.db)
    if count:
        print(f"Seeded {count} historical price snapshots + sample watchlist targets.")
    else:
        print("Database already contains price snapshots; skipping seed.")
    return 0


def cmd_sync(args: argparse.Namespace) -> int:
    try:
        stores = fetch_stores()
        ingest_stores(stores, args.db)
        deals = fetch_deals(
            limit=args.limit,
            max_price=args.max_price,
            min_steam_rating=args.min_rating,
            title=args.title,
        )
        inserted = ingest_deals(deals, args.db)
        print(f"Synced {len(stores)} stores and {inserted} live PC game deals from CheapShark.")
        return 0
    except urllib.error.URLError as exc:
        print(f"Network error while reaching CheapShark API: {exc}", file=sys.stderr)
        return 1


def cmd_deals(args: argparse.Namespace) -> int:
    rows = query_deals(
        search=args.search,
        store_name=args.store,
        max_price=args.max_price,
        min_savings=args.min_savings,
        atl_only=args.atl,
        limit=args.limit,
        db_path=args.db,
    )
    print("\n=== PC Game Deals (SQL Window-Analyzed) ===")
    _print_table(
        ["Game ID", "Title", "Store", "Sale", "Normal", "Save%", "Hist Low", "ATL?", "Delta"],
        [
            [
                r["game_id"],
                r["title"][:34],
                r["store_name"],
                f"${r['sale_price']:.2f}",
                f"${r['normal_price']:.2f}",
                f"{r['savings_pct']:.0f}%",
                f"${r['historical_low']:.2f}",
                "YES" if r["is_all_time_low"] else "no",
                f"{r['price_delta']:+.2f}",
            ]
            for r in rows
        ],
    )
    return 0


def cmd_watch(args: argparse.Namespace) -> int:
    wid = add_watchlist_item(args.title, args.target_price, notes=args.notes, db_path=args.db)
    print(f"Added watchlist #{wid}: '{args.title}' <= ${args.target_price:.2f}")
    return 0


def cmd_alerts(args: argparse.Namespace) -> int:
    rows = run_named_query("watchlist_matches", args.db)
    print("\n=== Watchlist Price Target Status ===")
    _print_table(
        ["ID", "Watch Query", "Target", "Best Live Price", "Store", "Status"],
        [
            [
                r["watchlist_id"],
                r["game_title_query"],
                f"${r['target_price']:.2f}",
                f"${r['current_price']:.2f}" if r["current_price"] is not None else "n/a",
                r["store_name"] or "-",
                "TARGET HIT!" if r["target_hit"] else "Watching",
            ]
            for r in rows
        ],
    )
    return 0


def cmd_stores(args: argparse.Namespace) -> int:
    rows = run_named_query("store_leaderboard", args.db)
    print("\n=== Store Deal Leaderboard (SQL Analytics) ===")
    _print_table(
        ["Store", "Active Deals", "Avg Savings", "Avg Sale Price", "All-Time Lows"],
        [
            [
                r["store_name"],
                r["active_deals"],
                f"{r['avg_savings_pct']}%",
                f"${r['avg_sale_price']:.2f}",
                r["all_time_low_deals"],
            ]
            for r in rows
        ],
    )
    return 0


def cmd_history(args: argparse.Namespace) -> int:
    game, snapshots = get_game_price_history(args.game_id, args.db)
    if not game:
        print(f"No game found with game_id={args.game_id}")
        return 1
    print(f"\n=== Price History: {game['title']} (ID: {game['game_id']}) ===")
    _print_table(
        ["Captured At", "Store", "Sale Price", "Normal Price", "Savings"],
        [
            [s["captured_at"], s["store_name"], f"${s['sale_price']:.2f}", f"${s['normal_price']:.2f}", f"{s['savings_pct']}%"]
            for s in snapshots
        ],
    )
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    rows = query_deals(limit=500, db_path=args.db)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "game_id", "title", "store_name", "sale_price", "normal_price",
        "savings_pct", "historical_low", "is_all_time_low", "price_delta", "captured_at",
    ]
    with out.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r.get(k, "") for k in fields})
    print(f"Exported {len(rows)} deals to {out}")
    return 0


def cmd_web(args: argparse.Namespace) -> int:
    from .web import create_app

    host, port, debug = get_flask_config()
    if args.host:
        host = args.host
    if args.port:
        port = args.port
    app = create_app(args.db)
    print(f"Starting PC Game Deal Scout dashboard on http://{host}:{port}")
    app.run(host=host, port=port, debug=debug)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="deal_scout",
        description="PC Game Deal & Price-History Scout (Python + SQL)",
    )
    parser.add_argument("--db", default=None, help="Optional path to SQLite database.")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="Initialize SQLite schema and views.").set_defaults(func=cmd_init)
    sub.add_parser("seed", help="Load sample multi-snapshot price history for offline demo.").set_defaults(func=cmd_seed)

    p_sync = sub.add_parser("sync", help="Fetch live deals from the CheapShark API.")
    p_sync.add_argument("--limit", type=int, default=40, help="Number of deals to fetch (1-60).")
    p_sync.add_argument("--max-price", type=float, default=30.0, help="Upper price cap in USD.")
    p_sync.add_argument("--min-rating", type=int, default=70, help="Minimum Steam rating percentage.")
    p_sync.add_argument("--title", default=None, help="Optional title search filter.")
    p_sync.set_defaults(func=cmd_sync)

    p_deals = sub.add_parser("deals", help="Query tracked deals with historical-low badges.")
    p_deals.add_argument("--search", default=None)
    p_deals.add_argument("--store", default=None)
    p_deals.add_argument("--max-price", type=float, default=None)
    p_deals.add_argument("--min-savings", type=float, default=None)
    p_deals.add_argument("--atl", action="store_true", help="Only show all-time lows.")
    p_deals.add_argument("--limit", type=int, default=30)
    p_deals.set_defaults(func=cmd_deals)

    p_watch = sub.add_parser("watch", help="Add a game target price to your watchlist.")
    p_watch.add_argument("title", help="Game title or substring to watch.")
    p_watch.add_argument("--target-price", type=float, required=True, help="Target price in USD.")
    p_watch.add_argument("--notes", default="", help="Optional reminder note.")
    p_watch.set_defaults(func=cmd_watch)

    sub.add_parser("alerts", help="Check watchlist target hits.").set_defaults(func=cmd_alerts)
    sub.add_parser("stores", help="Show SQL store deal leaderboard.").set_defaults(func=cmd_stores)

    p_hist = sub.add_parser("history", help="Inspect price history for a game_id.")
    p_hist.add_argument("game_id", help="CheapShark game_id.")
    p_hist.set_defaults(func=cmd_history)

    p_exp = sub.add_parser("export", help="Export latest deals to CSV.")
    p_exp.add_argument("--out", default="exports/game_deals.csv")
    p_exp.set_defaults(func=cmd_export)

    p_web = sub.add_parser("web", help="Launch the Flask web dashboard.")
    p_web.add_argument("--host", default=None)
    p_web.add_argument("--port", type=int, default=None)
    p_web.set_defaults(func=cmd_web)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
