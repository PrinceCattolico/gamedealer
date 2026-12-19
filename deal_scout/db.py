from __future__ import annotations

from contextlib import contextmanager
import re
import sqlite3
from pathlib import Path
from typing import Any, Iterator

from .config import PROJECT_ROOT, get_db_path

SQL_DIR = PROJECT_ROOT / "sql"


@contextmanager
def connect(db_path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    resolved = get_db_path(db_path)
    conn = sqlite3.connect(str(resolved))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: str | Path | None = None) -> Path:
    resolved = get_db_path(db_path)
    schema_sql = (SQL_DIR / "schema.sql").read_text(encoding="utf-8")
    with connect(resolved) as conn:
        conn.executescript(schema_sql)
    return resolved


def load_analytics_queries() -> dict[str, str]:
    raw = (SQL_DIR / "analytics.sql").read_text(encoding="utf-8")
    pattern = re.compile(r"--\s*\[query:\s*([a-zA-Z0-9_]+)\s*\]")
    matches = list(pattern.finditer(raw))
    queries: dict[str, str] = {}
    for idx, m in enumerate(matches):
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(raw)
        queries[m.group(1)] = raw[start:end].strip()
    return queries


def seed_demo_data(db_path: str | Path | None = None) -> int:
    init_db(db_path)
    with connect(db_path) as conn:
        existing = conn.execute("SELECT COUNT(*) AS cnt FROM price_snapshots").fetchone()["cnt"]
        if existing > 0:
            return 0
        seed_sql = (SQL_DIR / "seed.sql").read_text(encoding="utf-8")
        conn.executescript(seed_sql)
        count = conn.execute("SELECT COUNT(*) AS cnt FROM price_snapshots").fetchone()["cnt"]
    record_watchlist_alerts(db_path)
    return int(count)


def ingest_stores(stores: list[dict[str, Any]], db_path: str | Path | None = None) -> int:
    init_db(db_path)
    with connect(db_path) as conn:
        for s in stores:
            conn.execute(
                """
                INSERT INTO stores (store_id, store_name, is_active)
                VALUES (?, ?, ?)
                ON CONFLICT(store_id) DO UPDATE SET
                    store_name = excluded.store_name,
                    is_active = excluded.is_active
                """,
                (s["store_id"], s["store_name"], s.get("is_active", 1)),
            )
    return len(stores)


def ingest_deals(deals: list[dict[str, Any]], db_path: str | Path | None = None) -> int:
    init_db(db_path)
    inserted = 0
    with connect(db_path) as conn:
        for d in deals:
            conn.execute(
                "INSERT OR IGNORE INTO stores (store_id, store_name, is_active) VALUES (?, ?, 1)",
                (d["store_id"], f"Store #{d['store_id']}"),
            )
            conn.execute(
                """
                INSERT INTO games (game_id, title, steam_app_id, metacritic_score, steam_rating_pct, thumb_url)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(game_id) DO UPDATE SET
                    title = excluded.title,
                    metacritic_score = COALESCE(excluded.metacritic_score, games.metacritic_score),
                    steam_rating_pct = COALESCE(excluded.steam_rating_pct, games.steam_rating_pct),
                    thumb_url = COALESCE(excluded.thumb_url, games.thumb_url)
                """,
                (
                    d["game_id"],
                    d["title"],
                    d.get("steam_app_id"),
                    d.get("metacritic_score"),
                    d.get("steam_rating_pct"),
                    d.get("thumb_url"),
                ),
            )
            conn.execute(
                """
                INSERT INTO price_snapshots (
                    game_id, store_id, deal_id, sale_price, normal_price, savings_pct, deal_rating
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    d["game_id"],
                    d["store_id"],
                    d["deal_id"],
                    d["sale_price"],
                    d["normal_price"],
                    d["savings_pct"],
                    d.get("deal_rating", 0.0),
                ),
            )
            inserted += 1
    record_watchlist_alerts(db_path)
    return inserted


def add_watchlist_item(
    game_title_query: str,
    target_price: float,
    notes: str = "",
    game_id: str | None = None,
    db_path: str | Path | None = None,
) -> int:
    init_db(db_path)
    with connect(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO watchlist (game_title_query, game_id, target_price, notes)
            VALUES (?, ?, ?, ?)
            """,
            (game_title_query.strip(), game_id, float(target_price), notes.strip()),
        )
        wid = int(cur.lastrowid)
    record_watchlist_alerts(db_path)
    return wid


def remove_watchlist_item(watchlist_id: int, db_path: str | Path | None = None) -> None:
    init_db(db_path)
    with connect(db_path) as conn:
        conn.execute("DELETE FROM watchlist WHERE id = ?", (watchlist_id,))


def record_watchlist_alerts(db_path: str | Path | None = None) -> int:
    matches = run_named_query("watchlist_matches", db_path)
    logged = 0
    with connect(db_path) as conn:
        for m in matches:
            if not m.get("target_hit") or not m.get("game_id"):
                continue
            store_row = conn.execute(
                "SELECT store_id FROM stores WHERE store_name = ? LIMIT 1",
                (m["store_name"],),
            ).fetchone()
            if not store_row:
                continue
            existing = conn.execute(
                """
                SELECT 1 FROM alert_events
                WHERE watchlist_id = ? AND game_id = ? AND ABS(triggered_price - ?) < 0.01
                LIMIT 1
                """,
                (m["watchlist_id"], m["game_id"], m["current_price"]),
            ).fetchone()
            if existing:
                continue
            conn.execute(
                """
                INSERT INTO alert_events (watchlist_id, game_id, store_id, triggered_price, target_price)
                VALUES (?, ?, ?, ?, ?)
                """,
                (m["watchlist_id"], m["game_id"], store_row["store_id"], m["current_price"], m["target_price"]),
            )
            logged += 1
    return logged


def run_named_query(name: str, db_path: str | Path | None = None) -> list[dict[str, Any]]:
    queries = load_analytics_queries()
    if name not in queries:
        raise KeyError(f"Unknown analytics query: {name}")
    init_db(db_path)
    with connect(db_path) as conn:
        rows = conn.execute(queries[name]).fetchall()
    return [dict(r) for r in rows]


def query_deals(
    *,
    search: str | None = None,
    store_name: str | None = None,
    max_price: float | None = None,
    min_savings: float | None = None,
    atl_only: bool = False,
    limit: int = 100,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    init_db(db_path)
    clauses = ["1 = 1"]
    params: list[Any] = []
    if search:
        clauses.append("LOWER(title) LIKE ?")
        params.append(f"%{search.strip().lower()}%")
    if store_name:
        clauses.append("LOWER(store_name) = ?")
        params.append(store_name.strip().lower())
    if max_price is not None:
        clauses.append("sale_price <= ?")
        params.append(float(max_price))
    if min_savings is not None:
        clauses.append("savings_pct >= ?")
        params.append(float(min_savings))
    if atl_only:
        clauses.append("is_all_time_low = 1")

    sql = f"""
        SELECT *
        FROM v_latest_deals
        WHERE {' AND '.join(clauses)}
        ORDER BY is_all_time_low DESC, savings_pct DESC, sale_price ASC
        LIMIT ?
    """
    params.append(limit)
    with connect(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


def get_game_price_history(game_id: str, db_path: str | Path | None = None) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    init_db(db_path)
    with connect(db_path) as conn:
        game = conn.execute("SELECT * FROM games WHERE game_id = ?", (game_id,)).fetchone()
        if not game:
            return None, []
        snapshots = conn.execute(
            """
            SELECT
                ps.id,
                s.store_name,
                ROUND(ps.sale_price, 2) AS sale_price,
                ROUND(ps.normal_price, 2) AS normal_price,
                ROUND(ps.savings_pct, 1) AS savings_pct,
                ps.captured_at
            FROM price_snapshots ps
            JOIN stores s ON s.store_id = ps.store_id
            WHERE ps.game_id = ?
            ORDER BY ps.captured_at ASC, ps.id ASC
            """,
            (game_id,),
        ).fetchall()
    return dict(game), [dict(r) for r in snapshots]


def get_dashboard_stats(db_path: str | Path | None = None) -> dict[str, Any]:
    init_db(db_path)
    with connect(db_path) as conn:
        row = conn.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM games) AS tracked_games,
                (SELECT COUNT(*) FROM price_snapshots) AS total_snapshots,
                (SELECT COUNT(*) FROM v_latest_deals WHERE is_all_time_low = 1) AS atl_count,
                (SELECT COUNT(*) FROM watchlist) AS watchlist_count
            """
        ).fetchone()
    watchlist_hits = sum(1 for r in run_named_query("watchlist_matches", db_path) if r.get("target_hit"))
    return {
        "tracked_games": row["tracked_games"] or 0,
        "total_snapshots": row["total_snapshots"] or 0,
        "atl_count": row["atl_count"] or 0,
        "watchlist_count": row["watchlist_count"] or 0,
        "watchlist_hits": watchlist_hits,
    }
