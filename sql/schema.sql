PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS stores (
    store_id    TEXT PRIMARY KEY,
    store_name  TEXT NOT NULL,
    is_active   INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS games (
    game_id         TEXT PRIMARY KEY,
    title           TEXT NOT NULL,
    steam_app_id    TEXT,
    metacritic_score INTEGER,
    steam_rating_pct INTEGER,
    thumb_url       TEXT,
    first_seen_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE TABLE IF NOT EXISTS price_snapshots (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id         TEXT NOT NULL,
    store_id        TEXT NOT NULL,
    deal_id         TEXT NOT NULL,
    sale_price      REAL NOT NULL CHECK (sale_price >= 0),
    normal_price    REAL NOT NULL CHECK (normal_price >= 0),
    savings_pct     REAL NOT NULL CHECK (savings_pct >= 0),
    deal_rating     REAL NOT NULL DEFAULT 0,
    captured_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    FOREIGN KEY (game_id) REFERENCES games(game_id) ON DELETE CASCADE,
    FOREIGN KEY (store_id) REFERENCES stores(store_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS watchlist (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    game_title_query TEXT NOT NULL,
    game_id         TEXT,
    target_price    REAL NOT NULL CHECK (target_price >= 0),
    notes           TEXT DEFAULT '',
    created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    FOREIGN KEY (game_id) REFERENCES games(game_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS alert_events (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    watchlist_id    INTEGER NOT NULL,
    game_id         TEXT NOT NULL,
    store_id        TEXT NOT NULL,
    triggered_price REAL NOT NULL,
    target_price    REAL NOT NULL,
    triggered_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    FOREIGN KEY (watchlist_id) REFERENCES watchlist(id) ON DELETE CASCADE,
    FOREIGN KEY (game_id) REFERENCES games(game_id) ON DELETE CASCADE,
    FOREIGN KEY (store_id) REFERENCES stores(store_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_snapshots_game_time ON price_snapshots(game_id, captured_at DESC);
CREATE INDEX IF NOT EXISTS idx_snapshots_price ON price_snapshots(sale_price ASC, savings_pct DESC);
CREATE INDEX IF NOT EXISTS idx_games_title ON games(title);

CREATE VIEW IF NOT EXISTS v_latest_deals AS
WITH windowed AS (
    SELECT
        ps.id AS snapshot_id,
        ps.game_id,
        ps.store_id,
        ps.deal_id,
        ps.sale_price,
        ps.normal_price,
        ps.savings_pct,
        ps.deal_rating,
        ps.captured_at,
        MIN(ps.sale_price) OVER (PARTITION BY ps.game_id) AS historical_low,
        MAX(ps.sale_price) OVER (PARTITION BY ps.game_id) AS historical_high,
        LAG(ps.sale_price) OVER (PARTITION BY ps.game_id, ps.store_id ORDER BY ps.captured_at ASC, ps.id ASC) AS prev_price,
        ROW_NUMBER() OVER (PARTITION BY ps.game_id, ps.store_id ORDER BY ps.captured_at DESC, ps.id DESC) AS rn
    FROM price_snapshots ps
)
SELECT
    w.snapshot_id,
    w.game_id,
    g.title,
    w.store_id,
    s.store_name,
    w.deal_id,
    ROUND(w.sale_price, 2) AS sale_price,
    ROUND(w.normal_price, 2) AS normal_price,
    ROUND(w.savings_pct, 1) AS savings_pct,
    ROUND(w.deal_rating, 1) AS deal_rating,
    g.metacritic_score,
    g.steam_rating_pct,
    ROUND(w.historical_low, 2) AS historical_low,
    CASE WHEN w.sale_price <= w.historical_low + 0.001 THEN 1 ELSE 0 END AS is_all_time_low,
    ROUND(COALESCE(w.sale_price - w.prev_price, 0.0), 2) AS price_delta,
    w.captured_at
FROM windowed w
JOIN games g ON g.game_id = w.game_id
JOIN stores s ON s.store_id = w.store_id
WHERE w.rn = 1;
