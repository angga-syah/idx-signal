const API_BASE = "/api/v1";

async function fetchApi<T>(path: string, params?: Record<string, string | number | boolean | undefined>, init?: RequestInit): Promise<T> {
  const url = new URL(`${API_BASE}${path}`, window.location.origin);
  if (params) {
    Object.entries(params).forEach(([key, val]) => {
      if (val !== undefined && val !== null && val !== "") {
        url.searchParams.set(key, String(val));
      }
    });
  }
  const headers: Record<string, string> = {};
  if (init?.body) headers["Content-Type"] = "application/json";
  const res = await fetch(url.toString(), { ...init, headers: { ...headers, ...(init?.headers as Record<string, string> ?? {}) } });
  if (!res.ok) {
    const errText = await res.text().catch(() => res.statusText);
    throw new Error(errText || `API Error: ${res.status}`);
  }
  return res.json();
}

// Types
export interface Sector {
  id: number;
  name: string;
  slug: string;
  stock_count: number;
}

export interface Stock {
  id: number;
  ticker: string;
  yf_ticker: string;
  name: string;
  sector_id: number;
  sector_name?: string;
  listing_date?: string;
  shares_outstanding?: number;
  board?: string;
  is_active: boolean;
  last_price_date?: string;
  last_close?: number;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  per_page: number;
  pages: number;
}

export interface LiveSignalLog {
  id: number;
  ticker: string;
  name?: string;
  scanned_at: string;
  total_score: number;
  confidence: string;
  close: number;
  change_pct: number;
  volume: number;
  entry: number;
  stop_loss: number;
  target_1: number;
  target_2?: number;
  is_new: boolean;
}

export interface LiveSignal {
  ticker: string;
  name: string;
  sector: string;
  total_score: number;
  technical_score: number;
  fundamental_score: number;
  confidence: string;
  risk_level: string;
  close: number;
  change_pct: number;
  volume: number;
  entry: number;
  stop_loss: number;
  target_1: number;
  target_2: number;
  market_cap?: number;
  scanned_at: string;
}

export interface Signal {
  id: number;
  stock_id: number;
  ticker: string;
  stock_name: string;
  sector_name: string;
  signal_date: string;
  total_score: number;
  technical_score: number;
  fundamental_score: number;
  risk_level: string;
  market_cap_category?: string;
  confidence: string;
  entry_price: number;
  stop_loss: number;
  target_1: number;
  target_2?: number;
  risk_reward_ratio?: number;
  close_price: number;
  open_price?: number;
  volume_on_date?: number;
  avg_volume_20d?: number;
  market_cap?: number;
  market_cap_display?: string;
  tracking_status: string;
  final_result?: string;
  strategy_details: StrategyDetail[];
  tracking: TrackingEntry[];
  news_summary?: string | null;
  news_sentiment?: string | null;  // "Positif" | "Negatif" | "Netral"
}

export interface StrategyDetail {
  strategy_name: string;
  category: string;
  score: number;
  max_score: number;
  description?: string;
}

export interface TrackingEntry {
  tracking_day: number;
  target_date: string;
  actual_date?: string;
  close_price?: number;
  high_since_signal?: number;
  low_since_signal?: number;
  price_change_pct?: number;
  hit_target: boolean;
  hit_stop_loss: boolean;
  is_filled: boolean;
}

export interface Mover {
  rank: number;
  ticker: string;
  name: string;
  sector_name: string;
  open: number;
  close: number;
  high: number;
  low: number;
  change_pct: number;
  volume: number;
  nilai?: number;          // actual IDR transaction value (from IDX)
  frequency?: number;      // number of trades (from IDX)
  previous?: number;       // previous close (from IDX)
  source?: string;         // "idx" | "db"
  market_cap?: number;
  market_cap_display?: string;
}

export interface SectorHeatmap {
  sector_name: string;
  sector_slug: string;
  avg_change_pct: number;
  stock_count: number;
  advancers: number;
  decliners: number;
  top_gainer?: string;
  top_gainer_pct?: number;
  top_loser?: string;
  top_loser_pct?: number;
}

export interface DashboardSummary {
  date: string;
  total_signals: number;
  strong_signals: number;
  moderate_signals: number;
  total_stocks: number;
  stocks_with_data: number;
}

export interface OHLCVData {
  time: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface IntradayOHLCV {
  time: number;  // Unix timestamp (seconds, UTC) — compatible with lightweight-charts v4
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface DayPerf {
  day: number;
  tracked: number;
  win_rate: number;
  avg_return: number;
  best: number;
  worst: number;
}

export interface Fundamental {
  date: string;
  market_cap?: number;
  pbv?: number;
  per?: number;
  forward_pe?: number;
  eps?: number;
  book_value?: number;
  dividend_yield?: number;
  roe?: number;
  roa?: number;
  debt_to_equity?: number;
  profit_margin?: number;
  operating_margin?: number;
  revenue_growth?: number;
  earnings_growth?: number;
  beta?: number;
  piotroski_score?: number;
}

export interface DatePerf {
  date: string;
  count: number;
  win_rate: number;
  avg_return: number;
  best: number;
  worst: number;
}

export interface PerformanceSummary {
  total_signals: number;
  completed_signals: number;
  overall_win_rate: number;
  avg_return_pct: number;
  by_day: DayPerf[];
  by_date?: DatePerf[];
}

export interface LiveSignalPerfRow {
  ticker: string;
  name: string;
  signal_date: string;
  score: number;
  confidence: string;
  entry_price: number;
  stop_loss: number;
  target_1: number;
  d1_close?: number;
  d1_return?: number;
  d3_close?: number;
  d3_return?: number;
  d5_close?: number;
  d5_return?: number;
}

export interface LivePerformanceSummary extends PerformanceSummary {
  ref_day?: number;
  signals: LiveSignalPerfRow[];
}

export interface AccumulationSignal {
  id: number;
  stock_id: number;
  ticker: string;
  stock_name: string;
  sector_name: string;
  signal_date: string;
  total_score: number;
  confidence: string;
  ma_spread_pct: number;
  price_to_ma20_pct: number;
  above_all_ma: boolean;
  consecutive_days: number;
  is_fresh: boolean;
  macd_bullish: boolean;
  stoch_bullish: boolean;
  indicator_score: number;
  volume_ratio: number;
  atr_pct: number;
  volume_divergence: boolean;
  entry_price: number;
  stop_loss: number;
  target_1: number;
  also_eod: boolean;
  also_live: boolean;
}

export interface AccumulationHistoryItem {
  id: number;
  ticker: string;
  stock_name: string;
  sector_name: string;
  signal_date: string;
  total_score: number;
  confidence: string;
  ma_spread_pct: number;
  consecutive_days: number;
  is_fresh: boolean;
  also_eod: boolean;
  breakout_date: string | null;
  days_to_breakout: number | null;
  broke_out: boolean;
}

export interface AccumulationPerfRow {
  ticker: string;
  name: string;
  signal_date: string;
  score: number;
  confidence: string;
  entry_price: number;
  ma_spread_pct: number;
  consecutive_days: number;
  d5_close?: number;
  d5_return?: number;
  d10_close?: number;
  d10_return?: number;
  d20_close?: number;
  d20_return?: number;
  d30_close?: number;
  d30_return?: number;
}

export interface AccumulationPerformance {
  total_signals: number;
  completed_signals: number;
  overall_win_rate: number;
  avg_return_pct: number;
  ref_day?: number;
  by_day: DayPerf[];
  signals: AccumulationPerfRow[];
}

// API functions
export const api = {
  getSectors: () => fetchApi<Sector[]>("/sectors"),

  getStocks: (params?: { sector_id?: number; search?: string; sort_by?: string; sort_dir?: string; page?: number; per_page?: number }) =>
    fetchApi<PaginatedResponse<Stock>>("/stocks", params as Record<string, string | number>),

  createStock: (body: { ticker: string; name: string; sector_id: number; board?: string; shares_outstanding?: number }) =>
    fetchApi<Stock>("/stocks", undefined, { method: "POST", body: JSON.stringify(body) }),

  getStock: (ticker: string) => fetchApi<Stock>(`/stocks/${ticker}`),

  getStockPrices: (ticker: string, params?: { start_date?: string; end_date?: string; limit?: number }) =>
    fetchApi<Array<{ date: string; open: number; high: number; low: number; close: number; volume: number }>>(`/stocks/${ticker}/prices`, params as Record<string, string | number>),

  getStockFundamentals: (ticker: string) =>
    fetchApi<Fundamental[]>(`/stocks/${ticker}/fundamentals`),

  getSignals: (params?: {
    signal_date?: string; min_score?: number; max_score?: number;
    risk_level?: string; sector_id?: number; market_cap_category?: string;
    confidence?: string; sort_by?: string; sort_dir?: string;
    page?: number; per_page?: number;
  }) => fetchApi<PaginatedResponse<Signal>>("/signals", params as Record<string, string | number>),

  getSignal: (id: number) => fetchApi<Signal>(`/signals/${id}`),

  getLiveHistory: (params?: { date?: string }) =>
    fetchApi<{ history: LiveSignalLog[]; count: number }>("/signals/live/history", params as Record<string, string>),

  getLivePerformance: (params?: { start_date?: string; end_date?: string }) =>
    fetchApi<LivePerformanceSummary>("/signals/live/performance", params as Record<string, string>),

  getLiveSignals: () => fetchApi<{
    signals: LiveSignal[];
    last_updated: string | null;
    status: string;
    scanned: number;
    candidates: number;
    count: number;
  }>("/signals/live"),

  getSignalHistory: (params?: { start_date?: string; end_date?: string; ticker?: string; min_score?: number; page?: number; per_page?: number }) =>
    fetchApi<PaginatedResponse<Signal>>("/signals/history", params as Record<string, string | number>),

  getPerformance: (params?: { start_date?: string; end_date?: string; day?: number; confidence?: string }) =>
    fetchApi<PerformanceSummary>("/signals/performance", params as Record<string, string | number>),

  getDashboardSummary: (params?: { target_date?: string }) =>
    fetchApi<DashboardSummary>("/dashboard/summary", params as Record<string, string | number>),

  getMovers: (params?: { target_date?: string; mover_type?: string; sector_id?: number; limit?: number }) =>
    fetchApi<Mover[]>("/dashboard/movers", params as Record<string, string | number>),

  getHeatmap: (params?: { start_date?: string; end_date?: string; period?: string }) =>
    fetchApi<SectorHeatmap[]>("/dashboard/heatmap", params as Record<string, string | number>),

  getChartOHLCV: (ticker: string, params?: { period?: string; start_date?: string; end_date?: string }) =>
    fetchApi<OHLCVData[]>(`/charts/${ticker}/ohlcv`, params as Record<string, string | number>),

  getChartIndicators: (ticker: string, params?: { period?: string; indicators?: string }) =>
    fetchApi<Record<string, Array<{ time: string; value: number }>>>(`/charts/${ticker}/indicators`, params as Record<string, string | number>),

  getChartSignals: (ticker: string, params?: { start_date?: string; end_date?: string }) =>
    fetchApi<Array<{ time: string; position: string; color: string; shape: string; text: string; score: number }>>(`/charts/${ticker}/signals`, params as Record<string, string | number>),

  getTradingDates: (params?: { start_date?: string; end_date?: string }) =>
    fetchApi<string[]>("/dashboard/trading-dates", params as Record<string, string>),

  getSignalDates: () => fetchApi<string[]>("/dashboard/signal-dates"),

  getSystemStatus: () => fetchApi<{ status: string; scheduler_enabled: boolean; total_stocks: number; stocks_with_data: number }>("/system/status"),

  // Scanner (Accumulation signals)
  getScannerSignals: (params?: {
    date?: string; min_score?: number; confidence?: string;
    above_all_ma?: boolean; fresh_only?: boolean;
    sort_by?: string; sort_dir?: string;
    page?: number; per_page?: number;
  }) => fetchApi<PaginatedResponse<AccumulationSignal> & { signal_date: string | null }>("/scanner", params as Record<string, string | number | boolean>),

  getScannerDates: () => fetchApi<string[]>("/scanner/dates"),

  getScannerPerformance: (params?: { start_date?: string; end_date?: string; confidence?: string }) =>
    fetchApi<AccumulationPerformance>("/scanner/performance", params as Record<string, string>),

  getAccumulationHistory: (ticker: string, params?: { start_date?: string; end_date?: string }) =>
    fetchApi<AccumulationSignal[]>(`/scanner/history/${ticker}`, params as Record<string, string>),

  getAccumulationHistoryList: (params?: {
    ticker?: string;
    start_date?: string;
    end_date?: string;
    page?: number;
    per_page?: number;
  }) => fetchApi<PaginatedResponse<AccumulationHistoryItem>>('/scanner/history', params as Record<string, string | number>),

  getAccumulationMarkers: (ticker: string, params?: { start_date?: string; end_date?: string }) =>
    fetchApi<Array<{ time: string; position: string; color: string; shape: string; text: string; score: number }>>(`/scanner/markers/${ticker}`, params as Record<string, string>),

  getMarketCondition: () => fetchApi<MarketCondition>("/market/condition"),

  getMarketBreadth: (days?: number) =>
    fetchApi<MarketBreadth>("/market/breadth", days ? { days } : undefined),

  getCaCalendar: (params?: { days_back?: number; days_ahead?: number; ca_type?: string }) =>
    fetchApi<CaCalendar>("/market/calendar", params as Record<string, string | number>),

  getCorporateActions: (ticker: string) =>
    fetchApi<CorporateActions>(`/stocks/${ticker}/corporate-actions`),

  getForeignFlow: (ticker: string, params?: { start_date?: string; end_date?: string; limit?: number }) =>
    fetchApi<ForeignFlowEntry[]>(`/stocks/${ticker}/foreign-flow`, params as Record<string, string | number>),

  getAiNews: (ticker: string, params?: { company_name?: string; signal_date?: string }) =>
    fetchApi<AiNews>(`/ai/news/${ticker}`, params as Record<string, string>),

  getIntradayOHLCV: (ticker: string, days?: number) =>
    fetchApi<IntradayOHLCV[]>(`/charts/${ticker}/intraday`, days ? { days } : undefined),

  getMarketForeignFlow: (days?: number) =>
    fetchApi<MarketForeignFlowBar[]>("/market/foreign-flow", days ? { days } : undefined),

  getMarketBreadthDetail: (days?: number) =>
    fetchApi<BreadthDetailBar[]>("/market/breadth-detail", days ? { days } : undefined),

  getMarketNews: (params?: { news_date?: string }) =>
    fetchApi<MarketNews>("/market/news", params as Record<string, string>),

  getDividendPredictions: (params?: { days_ahead?: number; confidence?: string }) =>
    fetchApi<DividendPredictionsResponse>("/dividends/predictions", params as Record<string, string | number>),

  getPrepumpDates: () => fetchApi<string[]>("/signals/prepump/dates"),

  getRadarDates: () => fetchApi<string[]>("/signals/radar/dates"),

  getRadar: (params?: { signal_date?: string }) =>
    fetchApi<RadarResponse>("/signals/radar", params as Record<string, string>),

  getPrepumpSignals: (params?: {
    signal_date?: string;
    confidence?: string;
    page?: number;
    per_page?: number;
  }) => fetchApi<PrepumpResponse>("/signals/prepump/list", params as Record<string, string | number>),

  getPortfolioHealth: () => fetchApi<{
    sl_hit_rate: number;
    adjusted_risk: number;
    warning: string | null;
    sample_size: number;
    ihsg_regime: string;
    ihsg_close: number;
    ema50: number;
    signals_blocked: boolean;
  }>("/signals/risk/portfolio-health"),

  getPositionSize: (params: {
    entry_price: number;
    stop_loss: number;
    portfolio_value: number;
    risk_pct?: number;
  }) => fetchApi<{
    lots: number;
    shares: number;
    position_idr: number;
    position_pct: number;
    risk_idr: number;
    risk_pct: number;
    risk_per_share: number;
    target_2rr: number;
    stop_loss_pct: number;
    portfolio_health: { sl_hit_rate: number; adjusted_risk: number; warning: string | null };
    effective_risk_pct: number;
  }>("/signals/risk/position-size", params as Record<string, number>),

  getFundamentals: (params?: {
    sector_id?: number;
    min_score?: number;
    min_yield?: number;
    max_per?: number;
    max_pbv?: number;
    sort_by?: string;
    sort_dir?: string;
    page?: number;
    per_page?: number;
  }) => fetchApi<{ items: FundamentalStock[]; total: number; page: number; per_page: number; pages: number }>(
    "/fundamentals/screener", params as Record<string, string | number>
  ),

  // ── Broker Flows ────────────────────────────────────────────────────────────
  getBrokerFlowDates: () => fetchApi<string[]>("/broker-flows/dates"),

  getBrokerFlowSummary: (ticker: string, params?: {
    mode?: "1d" | "7d" | "range";
    start_date?: string;
    end_date?: string;
  }) => fetchApi<BrokerFlowSummary>(`/broker-flows/summary/${ticker}`, params as Record<string, string>),

  getBrokerFlows: (params?: {
    mode?: "1d" | "7d" | "range";
    start_date?: string;
    end_date?: string;
    ticker?: string;
    broker_type?: string;
    sort_by?: string;
    min_abs_value?: number;
    page?: number;
    per_page?: number;
  }) => fetchApi<BrokerFlowListResponse>("/broker-flows", params as Record<string, string | number>),

  getBrokerFlowTopStocks: (params?: {
    mode?: "1d" | "7d" | "range";
    start_date?: string;
    end_date?: string;
    broker_type?: string;
    limit?: number;
  }) => fetchApi<BrokerFlowTopStocks>("/broker-flows/top-stocks", params as Record<string, string | number>),

  // ── ARA Detector ────────────────────────────────────────────────────────────
  getAraCandidates: (params?: {
    scan_date?: string;
    threshold?: number;
    limit?: number;
    confidence?: string;
    force_refresh?: boolean;
  }) => fetchApi<AraResponse>("/ara", params as Record<string, string | number | boolean>),

  getAraLatest: () => fetchApi<AraResponse>("/ara/latest"),

  getAraHistory: (params?: { days?: number }) =>
    fetchApi<AraHistoryResponse>("/ara/history", params as Record<string, number>),

  getAraByDate: (scan_date: string, params?: { confidence?: string }) =>
    fetchApi<AraDateResponse>(`/ara/date/${scan_date}`, params as Record<string, string>),

  getAraPerformance: (params?: { days?: number; confidence?: string }) =>
    fetchApi<AraPerformanceResponse>("/ara/performance", params as Record<string, string | number>),
};

// ── Broker Flow types ─────────────────────────────────────────────────────────
export interface BrokerRow {
  broker_code: string;
  broker_type: string;
  net_value: number;
  buy_value: number;
  sell_value: number;
  net_lot: number;
  buy_lot: number;
  sell_lot: number;
  buy_freq: number;
  sell_freq: number;
  days_active: number;
}

export interface BrokerFlowSummary {
  ticker: string;
  stock_name: string;
  start_date: string;
  end_date: string;
  mode: string;
  n_net_buyers: number;
  n_net_sellers: number;
  total_asing_net: number;
  total_lokal_net: number;
  total_pem_net: number;
  brokers: BrokerRow[];
}

export interface BrokerFlowItem {
  ticker: string;
  broker_code: string;
  broker_type: string;
  net_value: number;
  buy_value: number;
  sell_value: number;
  net_lot: number;
  days_active: number;
}

export interface BrokerFlowListResponse {
  start_date: string;
  end_date: string;
  mode: string;
  total: number;
  page: number;
  per_page: number;
  pages: number;
  items: BrokerFlowItem[];
}

export interface BrokerFlowTopStocks {
  start_date: string;
  end_date: string;
  broker_type: string;
  top_buy: Array<{ ticker: string; net_value: number; buy_value: number; sell_value: number }>;
  top_sell: Array<{ ticker: string; net_value: number; buy_value: number; sell_value: number }>;
}

// ── ARA types ─────────────────────────────────────────────────────────────────
export interface AraCandidate {
  id?: number;
  ticker: string;
  stock_name: string;
  scan_date: string;
  close: number;
  today_gain_pct: number;
  ara_limit_pct: number;
  ara_price: number;
  total_score: number;
  confidence: "high" | "medium" | "watch";
  score_momentum: number;
  score_volume: number;
  score_smart_money: number;
  score_technical: number;
  score_broksum?: number | null;
  combo_bonus?: number | null;
  consecutive_up_days: number;
  volume_ratio: number;
  asing_streak: number;
  has_prepump: boolean;
  broke_20d_high: boolean;
  pct_from_52w_high: number;
  stretch_3d?: number;
  broksum_hhi?: number | null;
  pattern_a_active?: boolean | null;
  days_since_ara?: number | null;
}

export interface AraResponse {
  scan_date: string | null;
  total: number;
  candidates: AraCandidate[];
  ai_analysis: string | null;
  cached?: boolean;
}

export interface AraHistoryEntry {
  scan_date: string;
  high: number;
  medium: number;
  watch: number;
  total: number;
}

export interface AraHistoryResponse {
  days: number;
  history: AraHistoryEntry[];
}

export interface AraDateResponse {
  scan_date: string;
  total: number;
  candidates: AraCandidate[];
}

export interface AraPerformanceDay {
  scan_date: string;
  next_date: string | null;
  total_signals: number;
  total_ara_actual: number;
  tp: number;
  fp: number;
  fn: number;
  precision: number;
  recall: number;
}

export interface AraPerformanceResponse {
  days: number;
  overall_precision: number;
  overall_recall: number;
  total_signals: number;
  total_tp: number;
  total_ara_actual: number;
  by_day: AraPerformanceDay[];
}

export interface PrepumpSignal {
  id: number;
  ticker: string;
  stock_name: string;
  signal_date: string;
  total_score: number;
  confidence: string;
  asing_streak: number | null;
  bandar_accdist: string | null;
  stockbit_score: number | null;
  number_broker_buysell: number | null;
  price_range_5d_pct: number | null;
  volume_trend: string | null;
  above_ma20: boolean;
  entry_price: number;
  stop_loss: number;
  target_1: number;
  target_2: number | null;
  has_broken_out: boolean;
  breakout_pct: number | null;
}

export interface PrepumpResponse {
  total: number;
  page: number;
  per_page: number;
  pages: number;
  items: PrepumpSignal[];
}

export interface FundamentalStock {
  ticker: string;
  name: string;
  sector: string | null;
  sector_id: number | null;
  fund_score: number;
  grade: string;
  score_valuation: number;
  score_dividend: number;
  score_quality: number;
  score_growth: number;
  per: number | null;
  pbv: number | null;
  forward_pe: number | null;
  eps: number | null;
  dividend_yield: number | null;
  roe: number | null;
  roa: number | null;
  debt_to_equity: number | null;
  piotroski_score: number | null;
  profit_margin: number | null;
  operating_margin: number | null;
  revenue_growth: number | null;
  earnings_growth: number | null;
  market_cap: number | null;
  beta: number | null;
  data_date: string | null;
}

export interface CorporateAction {
  date: string;
  amount?: number;   // for dividend
  ratio?: number;    // for split
  label?: string;    // "5:1" etc
  type: "dividend" | "split";
}

export interface ForeignFlowEntry {
  date: string;
  foreign_buy: number;
  foreign_sell: number;
  net_foreign: number;
  volume: number;
  close_price?: number | null;
}

export interface IdxCaEvent {
  date: string;
  type: string;             // "Dividen Saham" | "Stock Split" | "Rights Issue" | etc.
  type_raw: string;         // original caType from IDX
  color: string;            // badge color
  ratio?: string | null;    // "1:5" for splits
  detail?: string | null;   // e.g. "Diterbitkan: 100,000,000 saham"
  jumlah_saham?: number | null;
  jumlah_setelah?: number | null;
}

export interface CorporateActions {
  ticker: string;
  dividends: CorporateAction[];
  splits: CorporateAction[];
  calendar: {
    next_earnings?: string;
    ex_dividend_date?: string;
    eps_estimate?: number;
    revenue_estimate?: number;
  };
  idx_events?: IdxCaEvent[];
  idx_available?: boolean;
}

export interface AiNewsSource {
  title: string;
  url: string;
}

export interface AiNews {
  ticker: string;
  company_name: string;
  signal_date?: string;
  summary: string;
  sentiment?: string;
  sources: AiNewsSource[];
  generated_at: string;
  model: string;
}

export interface MarketCondition {
  condition: string;
  condition_id: string;
  label: string;
  color: string;
  ihsg: number | null;
  ema20?: number;
  ema50?: number;
  ema200?: number | null;
  chg_5d: number | null;
  chg_20d: number | null;
  chg_60d: number | null;
  market_atr_pct?: number;
  drawdown_from_peak?: number;
  above_ema20?: boolean;
  above_ema50?: boolean;
  above_ema200?: boolean | null;
  tp_mult: number;
  sl_mult: number;
  hold_days: string;
  advice: string;
  as_of: string;
}

export interface BreadthBar {
  date: string;
  advance: number;
  decline: number;
  unchanged: number;
  total: number;
  ad_ratio: number | null;
}

export interface IhsgBar {
  date: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface MarketBreadth {
  breadth: BreadthBar[];
  ihsg: IhsgBar[];
  days: number;
}

export interface CaCalendarEvent {
  id: number;
  ticker: string;
  ca_type: string;
  ca_type_raw: string;
  color: string;
  ratio: string | null;
  detail: string | null;
  amount: number | null;
  source: string;
}

export interface CaCalendarDate {
  date: string;
  is_today: boolean;
  is_past: boolean;
  events: CaCalendarEvent[];
}

export interface CaCalendar {
  today: string;
  days_back: number;
  days_ahead: number;
  total_events: number;
  upcoming_count: number;
  type_counts: Record<string, number>;
  dates: CaCalendarDate[];
}

export interface BreadthDetailBar {
  date: string;
  new_high: number;
  new_low: number;
}

export interface MarketForeignFlowBar {
  date: string;
  foreign_buy: number;
  foreign_sell: number;
  net_foreign: number;  // positive = net buy, negative = net sell
}

export interface MarketNews {
  news_date: string;
  summary: string | null;
  sentiment: string | null;  // "Positif" | "Negatif" | "Netral"
  sources: AiNewsSource[];
  model: string | null;
  generated_at: string | null;
  cached: boolean;
}

export interface DividendPrediction {
  ticker: string;
  predicted_ex_date: string;
  days_until: number;
  estimated_amount: number;
  last_amount: number;
  frequency_per_year: number;
  confidence: "high" | "medium" | "low";
  std_days: number;
  years_of_data: number;
  in_buy_window: boolean;
  buy_window_start: string;
  buy_window_end: string;
  slot: number;
  last_close: number | null;
  div_yield: number | null;
}

export interface RadarStock {
  ticker: string;
  stock_name: string;
  sector: string | null;
  buckets: string[];
  bucket_count: number;
  signals: {
    bs?: number | null;
    live?: number | null;
    acc?: number | null;
    prepump?: number | null;
    ara?: number | null;
  };
}

export interface RadarResponse {
  date: string | null;
  stocks: RadarStock[];
}

export interface DividendPredictionsResponse {
  total: number;
  in_buy_window: number;
  high_confidence: number;
  predictions: DividendPrediction[];
}
