-- [query: all_time_lows]

SELECT
    game_id,
    title,
    store_name,
    sale_price,
    normal_price,
    savings_pct,
    historical_low,
    price_delta,
    steam_rating_pct,
    deal_rating,
    captured_at
FROM v_latest_deals
WHERE is_all_time_low = 1
ORDER BY savings_pct DESC, deal_rating DESC;

-- [query: watchlist_matches]

WITH best_current AS (
    SELECT
        game_id,
        title,
        store_id,
        store_name,
        sale_price,
        normal_price,
        savings_pct,
        is_all_time_low,
        ROW_NUMBER() OVER (PARTITION BY game_id ORDER BY sale_price ASC, savings_pct DESC) AS rn
    FROM v_latest_deals
)
SELECT
    w.id AS watchlist_id,
    w.game_title_query,
    w.target_price,
    w.notes,
    bc.game_id,
    bc.title AS matched_title,
    bc.store_name,
    bc.sale_price AS current_price,
    bc.savings_pct,
    bc.is_all_time_low,
    CASE WHEN bc.sale_price IS NOT NULL AND bc.sale_price <= w.target_price THEN 1 ELSE 0 END AS target_hit,
    ROUND(COALESCE(bc.sale_price - w.target_price, 0.0), 2) AS diff_from_target
FROM watchlist w
LEFT JOIN best_current bc
    ON bc.rn = 1
    AND (
        (w.game_id IS NOT NULL AND bc.game_id = w.game_id)
        OR LOWER(bc.title) LIKE '%' || LOWER(w.game_title_query) || '%'
    )
ORDER BY target_hit DESC, diff_from_target ASC;

-- [query: store_leaderboard]

SELECT
    store_name,
    COUNT(*) AS active_deals,
    ROUND(AVG(savings_pct), 1) AS avg_savings_pct,
    ROUND(AVG(sale_price), 2) AS avg_sale_price,
    SUM(is_all_time_low) AS all_time_low_deals,
    ROUND(MAX(deal_rating), 1) AS best_deal_rating
FROM v_latest_deals
GROUP BY store_id, store_name
ORDER BY all_time_low_deals DESC, avg_savings_pct DESC;

-- [query: biggest_recent_drops]

SELECT
    game_id,
    title,
    store_name,
    sale_price,
    price_delta,
    savings_pct,
    is_all_time_low,
    captured_at
FROM v_latest_deals
WHERE price_delta < 0
ORDER BY price_delta ASC, savings_pct DESC
LIMIT 15;
