CREATE TABLE IF NOT EXISTS public.daily_picks (
  id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
  target_trade_date DATE NOT NULL,
  session VARCHAR(15) NOT NULL,             -- '1530_POST' 或 '0810_PRE'
  ticker VARCHAR(10) NOT NULL,
  name VARCHAR(50) NOT NULL,
  direction VARCHAR(10) DEFAULT 'LONG',     -- 'LONG' / 'SHORT'
  ref_price NUMERIC(10, 2) NOT NULL,
  entry_timing TEXT NOT NULL,
  entry_zone VARCHAR(30),
  take_profit_price NUMERIC(10, 2) NOT NULL,
  stop_loss_price NUMERIC(10, 2) NOT NULL,
  metrics_json JSONB,
  news_titles TEXT[],
  ai_summary TEXT,
  market_context TEXT,
  days_tracked INT DEFAULT 0,
  d1_return_pct NUMERIC(6, 2),
  d2_return_pct NUMERIC(6, 2),
  d3_return_pct NUMERIC(6, 2),
  hit_take_profit BOOLEAN DEFAULT FALSE,
  hit_stop_loss BOOLEAN DEFAULT FALSE,
  status VARCHAR(20) DEFAULT 'TRACKING',
  created_at TIMESTAMPTZ DEFAULT NOW(),
  UNIQUE(target_trade_date, session, ticker)
);

CREATE INDEX IF NOT EXISTS idx_daily_picks_status ON public.daily_picks (status);
CREATE INDEX IF NOT EXISTS idx_daily_picks_date_session ON public.daily_picks (target_trade_date DESC, session);

ALTER TABLE public.daily_picks ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Allow public read access" ON public.daily_picks;
CREATE POLICY "Allow public read access"
  ON public.daily_picks
  FOR SELECT
  TO anon, authenticated
  USING (true);

GRANT SELECT ON TABLE public.daily_picks TO anon, authenticated;
GRANT ALL ON TABLE public.daily_picks TO service_role;
