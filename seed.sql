INSERT INTO settings(key,value) VALUES
('stars_unit_price','200'),
('payment_card','8600 0000 0000 0000'),
('payment_owner','Ism Familiya'),
('payment_note','To‘lov izohida ORDER/PAY kodi ko‘rsatilishi mumkin')
ON CONFLICT(key) DO UPDATE SET value=EXCLUDED.value;
INSERT INTO star_packages(quantity,active) VALUES (50,true),(75,true),(100,true),(200,true),(500,true),(1000,true)
ON CONFLICT(quantity) DO NOTHING;
-- Mandatory channel and gifts should be inserted with your real Telegram IDs/file_ids.
