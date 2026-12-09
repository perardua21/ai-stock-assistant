ALTER TABLE stock_theme
DROP CONSTRAINT IF EXISTS stock_theme_source_check;

ALTER TABLE stock_theme
ADD CONSTRAINT stock_theme_source_check
CHECK (source IN ('krx', 'openai', 'manual', 'dart'));

ALTER TABLE stock_theme_history
ADD COLUMN IF NOT EXISTS evidence JSONB;

ALTER TABLE stock_theme_history
ADD COLUMN IF NOT EXISTS products JSONB;

ALTER TABLE stock_theme_history
ADD COLUMN IF NOT EXISTS confidence VARCHAR(10);

ALTER TABLE stock_theme_history
ADD COLUMN IF NOT EXISTS content_hash VARCHAR(64);
