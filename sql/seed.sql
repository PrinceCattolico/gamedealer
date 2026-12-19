INSERT OR IGNORE INTO stores (store_id, store_name, is_active) VALUES
('1', 'Steam', 1),
('7', 'GOG', 1),
('11', 'Humble Store', 1),
('3', 'GreenManGaming', 1),
('15', 'Fanatical', 1);

INSERT OR IGNORE INTO games (game_id, title, steam_app_id, metacritic_score, steam_rating_pct) VALUES
('218889', 'Hades', '1145360', 93, 98),
('197732', 'Disco Elysium - The Final Cut', '632470', 97, 93),
('169422', 'Hollow Knight', '367520', 87, 97),
('247545', 'Cyberpunk 2077', '1091500', 86, 84),
('203890', 'Slay the Spire', '646570', 89, 97),
('188912', 'Celeste', '504230', 88, 97),
('255101', 'Balatro', '2379780', 90, 97);

INSERT INTO price_snapshots (game_id, store_id, deal_id, sale_price, normal_price, savings_pct, deal_rating, captured_at) VALUES
('218889', '1',  'demo-hades-1', 14.99, 24.99, 40.0, 8.2, '2026-10-01T12:00:00Z'),
('218889', '1',  'demo-hades-2', 12.49, 24.99, 50.0, 8.9, '2026-11-15T12:00:00Z'),
('218889', '1',  'demo-hades-3',  8.74, 24.99, 65.0, 9.6, '2026-12-10T12:00:00Z'),
('218889', '7',  'demo-hades-g',  9.99, 24.99, 60.0, 9.1, '2026-12-10T12:00:00Z'),

('197732', '7',  'demo-disco-1', 15.99, 39.99, 60.0, 8.8, '2026-10-20T12:00:00Z'),
('197732', '7',  'demo-disco-2',  9.99, 39.99, 75.0, 9.8, '2026-12-11T12:00:00Z'),

('169422', '1',  'demo-hk-1',     7.49, 14.99, 50.0, 9.2, '2026-10-05T12:00:00Z'),
('169422', '1',  'demo-hk-2',    10.49, 14.99, 30.0, 7.6, '2026-12-09T12:00:00Z'),
('169422', '11', 'demo-hk-h',     7.49, 14.99, 50.0, 9.2, '2026-12-09T12:00:00Z'),

('247545', '3',  'demo-cp-1',    29.99, 59.99, 50.0, 8.1, '2026-11-01T12:00:00Z'),
('247545', '3',  'demo-cp-2',    23.99, 59.99, 60.0, 9.0, '2026-12-12T12:00:00Z'),

('203890', '15', 'demo-sts-1',    9.99, 24.99, 60.0, 8.9, '2026-11-01T12:00:00Z'),
('203890', '15', 'demo-sts-2',    6.24, 24.99, 75.0, 9.7, '2026-12-12T12:00:00Z'),

('188912', '1',  'demo-cel-1',    4.99, 19.99, 75.0, 9.5, '2026-12-11T12:00:00Z'),
('255101', '11', 'demo-bal-1',   12.74, 14.99, 15.0, 7.8, '2026-12-12T12:00:00Z');

INSERT INTO watchlist (game_title_query, game_id, target_price, notes) VALUES
('Hades', '218889', 10.00, 'Buy when under $10'),
('Cyberpunk 2077', '247545', 20.00, 'Waiting for $20 or less'),
('Slay the Spire', '203890', 7.50, 'Great Steam Deck deal');
