export type SessionType = '0810_PRE' | '1530_POST';
export type DirectionType = 'LONG' | 'SHORT';

export interface UsQuote {
  symbol: string;
  date: string;
  close: number;
  change_pct: number;
}

export interface NewsItem {
  title: string;
  url: string;
}

export interface LiveQuote {
  ticker: string;
  price: number;
  prevClose: number;
  change: number;
  changePct: number;
  sparkline: number[];
  marketTime: number | null;
  source: 'twse' | 'yahoo';
}

export type PriceBandKey =
  | 'UNDER_100'
  | 'RANGE_100_200'
  | 'RANGE_200_300'
  | 'RANGE_300_400';

export interface PickMetrics {
  price_band?: PriceBandKey | string;
  quote_date?: string;
  close?: number;
  change_pct?: number;
  volume_lots?: number;
  turnover_yi?: number;
  vol_ratio?: number;
  amplitude_pct?: number;
  ma5?: number;
  ma10?: number;
  bias_5d_pct?: number;
  rsi6?: number;
  atr14?: number;
  pivot?: number;
  r1?: number;
  s1?: number;
  rr_ratio?: number;
  foreign_lots?: number;
  trust_lots?: number;
  foreign_ratio_pct?: number;
  trust_ratio_pct?: number;
  tier?: string;
  us_overnight?: Record<string, UsQuote>;
  news_items?: NewsItem[];
}

export interface DailyPick {
  id: string;
  target_trade_date: string;
  session: SessionType;
  ticker: string;
  name: string;
  direction: DirectionType;
  ref_price: number;
  entry_timing: string;
  entry_zone: string | null;
  take_profit_price: number;
  stop_loss_price: number;
  metrics_json: PickMetrics | null;
  news_titles: string[] | null;
  ai_summary: string | null;
  market_context: string | null;
  days_tracked: number;
  d1_return_pct: number | null;
  d2_return_pct: number | null;
  d3_return_pct: number | null;
  hit_take_profit: boolean;
  hit_stop_loss: boolean;
  status: 'TRACKING' | 'COMPLETED' | string;
  created_at: string;
}
