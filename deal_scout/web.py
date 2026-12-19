from __future__ import annotations

import csv
import io
import urllib.error
from pathlib import Path

from flask import Flask, Response, jsonify, redirect, render_template, request, url_for

from .config import PROJECT_ROOT
from .db import (
    add_watchlist_item,
    get_dashboard_stats,
    get_game_price_history,
    ingest_deals,
    ingest_stores,
    init_db,
    load_analytics_queries,
    query_deals,
    remove_watchlist_item,
    run_named_query,
    seed_demo_data,
)
from .fetcher import fetch_deals, fetch_stores


def _build_sparkline_points(snapshots: list[dict]) -> str:
    if not snapshots:
        return ""
    prices = [float(s["sale_price"]) for s in snapshots]
    low, high = min(prices), max(prices)
    span = max(high - low, 0.5)
    width, height, pad = 520, 140, 18
    step = (width - 2 * pad) / max(len(prices) - 1, 1)
    pts = []
    for i, price in enumerate(prices):
        x = pad + i * step
        y = height - pad - ((price - low) / span) * (height - 2 * pad)
        pts.append(f"{x:.1f},{y:.1f}")
    return " ".join(pts)


def create_app(db_path: str | Path | None = None) -> Flask:
    app = Flask(
        __name__,
        template_folder=str(PROJECT_ROOT / "templates"),
        static_folder=str(PROJECT_ROOT / "static"),
    )
    app.config["DB_PATH"] = db_path
    init_db(db_path)

    @app.route("/", methods=["GET"])
    def index():
        db = app.config["DB_PATH"]
        search = request.args.get("search", "").strip() or None
        store = request.args.get("store", "").strip() or None
        max_price_raw = request.args.get("max_price", "").strip()
        min_savings_raw = request.args.get("min_savings", "").strip()
        atl_only = request.args.get("atl_only") == "1"
        notice = request.args.get("notice", "").strip()

        max_price = float(max_price_raw) if max_price_raw else None
        min_savings = float(min_savings_raw) if min_savings_raw else None

        stats = get_dashboard_stats(db)
        deals = query_deals(
            search=search,
            store_name=store,
            max_price=max_price,
            min_savings=min_savings,
            atl_only=atl_only,
            db_path=db,
        )
        watchlist = run_named_query("watchlist_matches", db)
        stores = run_named_query("store_leaderboard", db)
        sql_queries = load_analytics_queries()

        return render_template(
            "index.html",
            stats=stats,
            deals=deals,
            watchlist=watchlist,
            stores=stores,
            sql_queries=sql_queries,
            filters={
                "search": search or "",
                "store": store or "",
                "max_price": max_price_raw,
                "min_savings": min_savings_raw,
                "atl_only": atl_only,
            },
            notice=notice,
        )

    @app.route("/sync", methods=["POST"])
    def sync_route():
        db = app.config["DB_PATH"]
        try:
            stores = fetch_stores()
            ingest_stores(stores, db)
            deals = fetch_deals(limit=40, max_price=35.0, min_steam_rating=70)
            count = ingest_deals(deals, db)
            return redirect(url_for("index", notice=f"Synced {count} live PC deals from CheapShark."))
        except urllib.error.URLError as exc:
            return redirect(url_for("index", notice=f"Offline or API error: {exc.reason}"))

    @app.route("/seed", methods=["POST"])
    def seed_route():
        seed_demo_data(app.config["DB_PATH"])
        return redirect(url_for("index", notice="Loaded demo multi-date price snapshots."))

    @app.route("/watch", methods=["POST"])
    def watch_route():
        title = request.form.get("game_title_query", "").strip()
        target_raw = request.form.get("target_price", "").strip()
        notes = request.form.get("notes", "").strip()
        game_id = request.form.get("game_id", "").strip() or None
        if title and target_raw:
            add_watchlist_item(title, float(target_raw), notes=notes, game_id=game_id, db_path=app.config["DB_PATH"])
        return redirect(url_for("index"))

    @app.route("/watch/<int:watchlist_id>/delete", methods=["POST"])
    def delete_watch(watchlist_id: int):
        remove_watchlist_item(watchlist_id, app.config["DB_PATH"])
        return redirect(url_for("index"))

    @app.route("/game/<game_id>", methods=["GET"])
    def game_history(game_id: str):
        game, snapshots = get_game_price_history(game_id, app.config["DB_PATH"])
        if not game:
            return redirect(url_for("index"))
        points = _build_sparkline_points(snapshots)
        prices = [s["sale_price"] for s in snapshots]
        return render_template(
            "history.html",
            game=game,
            snapshots=snapshots,
            sparkline_points=points,
            min_price=min(prices) if prices else 0.0,
            max_price=max(prices) if prices else 0.0,
        )

    @app.route("/export.csv", methods=["GET"])
    def export_csv():
        rows = query_deals(limit=500, db_path=app.config["DB_PATH"])
        buf = io.StringIO()
        fields = [
            "game_id", "title", "store_name", "sale_price", "normal_price",
            "savings_pct", "historical_low", "is_all_time_low", "price_delta", "captured_at",
        ]
        writer = csv.DictWriter(buf, fieldnames=fields)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r.get(k, "") for k in fields})
        return Response(
            buf.getvalue(),
            mimetype="text/csv",
            headers={"Content-Disposition": "attachment; filename=pc_game_deals.csv"},
        )

    @app.route("/api/deals", methods=["GET"])
    def api_deals():
        db = app.config["DB_PATH"]
        return jsonify({
            "stats": get_dashboard_stats(db),
            "all_time_lows": run_named_query("all_time_lows", db),
            "watchlist": run_named_query("watchlist_matches", db),
        })

    return app
