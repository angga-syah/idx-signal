--
-- PostgreSQL database dump
--

-- Dumped from database version 16.15
-- Dumped by pg_dump version 16.11

-- Started on 2026-09-04 10:21:17

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- TOC entry 2 (class 3079 OID 68195)
-- Name: pg_stat_statements; Type: EXTENSION; Schema: -; Owner: -
--

CREATE EXTENSION IF NOT EXISTS pg_stat_statements WITH SCHEMA public;


--
-- TOC entry 3739 (class 0 OID 0)
-- Dependencies: 2
-- Name: EXTENSION pg_stat_statements; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON EXTENSION pg_stat_statements IS 'track planning and execution statistics of all SQL statements executed';


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- TOC entry 236 (class 1259 OID 33074)
-- Name: accumulation_signals; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.accumulation_signals (
    id integer NOT NULL,
    stock_id integer NOT NULL,
    signal_date date NOT NULL,
    generated_at timestamp without time zone DEFAULT now(),
    total_score double precision NOT NULL,
    confidence character varying(20) NOT NULL,
    ma_spread_pct double precision,
    price_to_ma20_pct double precision,
    above_all_ma boolean,
    consecutive_days integer,
    is_fresh boolean,
    macd_bullish boolean,
    stoch_bullish boolean,
    indicator_score integer,
    volume_ratio double precision,
    atr_pct double precision,
    volume_divergence boolean,
    entry_price double precision,
    stop_loss double precision,
    target_1 double precision,
    also_eod boolean,
    also_live boolean,
    stockbit_score double precision,
    bandar_accdist character varying(30)
);


--
-- TOC entry 235 (class 1259 OID 33073)
-- Name: accumulation_signals_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.accumulation_signals_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- TOC entry 3740 (class 0 OID 0)
-- Dependencies: 235
-- Name: accumulation_signals_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.accumulation_signals_id_seq OWNED BY public.accumulation_signals.id;


--
-- TOC entry 246 (class 1259 OID 33948)
-- Name: accumulation_tracking; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.accumulation_tracking (
    id integer NOT NULL,
    signal_id integer NOT NULL,
    tracking_day integer NOT NULL,
    target_date date NOT NULL,
    actual_date date,
    close_price double precision,
    high_since_signal double precision,
    low_since_signal double precision,
    price_change_pct double precision,
    hit_target boolean,
    hit_stop_loss boolean,
    is_filled boolean
);


--
-- TOC entry 245 (class 1259 OID 33947)
-- Name: accumulation_tracking_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.accumulation_tracking_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- TOC entry 3741 (class 0 OID 0)
-- Dependencies: 245
-- Name: accumulation_tracking_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.accumulation_tracking_id_seq OWNED BY public.accumulation_tracking.id;


--
-- TOC entry 260 (class 1259 OID 42132)
-- Name: ai_daily_analysis; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_daily_analysis (
    id integer NOT NULL,
    date date NOT NULL,
    generated_at timestamp without time zone DEFAULT now(),
    model_used character varying(100),
    candidates_count integer,
    prepump_count integer,
    ara_count integer,
    acc_count integer,
    market_view text,
    top_picks text,
    watch_list text,
    avoid_list text,
    key_risks text,
    confidence character varying(20),
    tokens_input integer,
    tokens_output integer,
    cost_usd double precision,
    raw_response text,
    error text
);


--
-- TOC entry 259 (class 1259 OID 42131)
-- Name: ai_daily_analysis_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.ai_daily_analysis_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- TOC entry 3742 (class 0 OID 0)
-- Dependencies: 259
-- Name: ai_daily_analysis_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.ai_daily_analysis_id_seq OWNED BY public.ai_daily_analysis.id;


--
-- TOC entry 216 (class 1259 OID 32217)
-- Name: alembic_version; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alembic_version (
    version_num character varying(32) NOT NULL
);


--
-- TOC entry 258 (class 1259 OID 41996)
-- Name: ara_signals; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ara_signals (
    id integer NOT NULL,
    stock_id integer NOT NULL,
    ticker character varying(10) NOT NULL,
    scan_date date NOT NULL,
    created_at timestamp without time zone DEFAULT now(),
    total_score integer NOT NULL,
    confidence character varying(10) NOT NULL,
    score_momentum integer,
    score_volume integer,
    score_smart_money integer,
    score_technical integer,
    close double precision NOT NULL,
    today_gain_pct double precision,
    ara_limit_pct double precision,
    ara_price double precision,
    volume_ratio double precision,
    asing_streak integer,
    has_prepump boolean,
    consecutive_up_days integer,
    broke_20d_high boolean,
    pct_from_52w_high double precision,
    stretch_3d double precision,
    score_broksum integer,
    combo_bonus integer DEFAULT 0,
    broksum_hhi double precision,
    pattern_a_active boolean,
    days_since_ara integer
);


--
-- TOC entry 257 (class 1259 OID 41995)
-- Name: ara_signals_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.ara_signals_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- TOC entry 3743 (class 0 OID 0)
-- Dependencies: 257
-- Name: ara_signals_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.ara_signals_id_seq OWNED BY public.ara_signals.id;


--
-- TOC entry 254 (class 1259 OID 40139)
-- Name: bandar_detectors; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.bandar_detectors (
    id integer NOT NULL,
    stock_id integer NOT NULL,
    ticker character varying(10) NOT NULL,
    date date NOT NULL,
    accdist character varying(30),
    number_broker_buysell integer,
    total_buyer integer,
    total_seller integer,
    average_price double precision
);


--
-- TOC entry 253 (class 1259 OID 40138)
-- Name: bandar_detectors_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.bandar_detectors_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- TOC entry 3744 (class 0 OID 0)
-- Dependencies: 253
-- Name: bandar_detectors_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.bandar_detectors_id_seq OWNED BY public.bandar_detectors.id;


--
-- TOC entry 252 (class 1259 OID 40119)
-- Name: broker_flows; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.broker_flows (
    id integer NOT NULL,
    stock_id integer NOT NULL,
    ticker character varying(10) NOT NULL,
    date date NOT NULL,
    broker_code character varying(10) NOT NULL,
    side character varying(4) DEFAULT 'buy'::character varying NOT NULL,
    net_lot bigint,
    total_lot bigint,
    net_value double precision,
    total_value double precision,
    avg_price double precision,
    broker_type character varying(20),
    freq integer,
    source character varying(20) DEFAULT 'stockbit'::character varying
);


--
-- TOC entry 251 (class 1259 OID 40118)
-- Name: broker_flows_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.broker_flows_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- TOC entry 3745 (class 0 OID 0)
-- Dependencies: 251
-- Name: broker_flows_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.broker_flows_id_seq OWNED BY public.broker_flows.id;


--
-- TOC entry 224 (class 1259 OID 32265)
-- Name: buy_signals; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.buy_signals (
    id integer NOT NULL,
    stock_id integer NOT NULL,
    signal_date date NOT NULL,
    generated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    total_score double precision NOT NULL,
    technical_score double precision NOT NULL,
    fundamental_score double precision NOT NULL,
    risk_level character varying(20) NOT NULL,
    market_cap_category character varying(20),
    confidence character varying(20) NOT NULL,
    entry_price double precision NOT NULL,
    stop_loss double precision NOT NULL,
    target_1 double precision NOT NULL,
    target_2 double precision,
    risk_reward_ratio double precision,
    close_price double precision NOT NULL,
    open_price double precision,
    volume_on_date bigint,
    avg_volume_20d bigint,
    market_cap bigint,
    tracking_status character varying(20),
    final_result character varying(20),
    premium_tier boolean DEFAULT false NOT NULL,
    pre_breakout_consolidation boolean DEFAULT false NOT NULL
);


--
-- TOC entry 223 (class 1259 OID 32264)
-- Name: buy_signals_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.buy_signals_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- TOC entry 3746 (class 0 OID 0)
-- Dependencies: 223
-- Name: buy_signals_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.buy_signals_id_seq OWNED BY public.buy_signals.id;


--
-- TOC entry 244 (class 1259 OID 33926)
-- Name: corporate_action_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.corporate_action_events (
    id integer NOT NULL,
    ticker character varying(10) NOT NULL,
    stock_id integer,
    event_date date NOT NULL,
    ca_type character varying(60) NOT NULL,
    ca_type_raw character varying(50),
    source character varying(20),
    color character varying(20),
    ratio character varying(50),
    detail character varying(500),
    jumlah_saham bigint,
    jumlah_setelah bigint,
    amount double precision,
    fetched_at timestamp with time zone DEFAULT now()
);


--
-- TOC entry 243 (class 1259 OID 33925)
-- Name: corporate_action_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.corporate_action_events_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- TOC entry 3747 (class 0 OID 0)
-- Dependencies: 243
-- Name: corporate_action_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.corporate_action_events_id_seq OWNED BY public.corporate_action_events.id;


--
-- TOC entry 226 (class 1259 OID 32283)
-- Name: daily_prices; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.daily_prices (
    id integer NOT NULL,
    stock_id integer NOT NULL,
    date date NOT NULL,
    open double precision NOT NULL,
    high double precision NOT NULL,
    low double precision NOT NULL,
    close double precision NOT NULL,
    volume bigint NOT NULL
);


--
-- TOC entry 225 (class 1259 OID 32282)
-- Name: daily_prices_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.daily_prices_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- TOC entry 3748 (class 0 OID 0)
-- Dependencies: 225
-- Name: daily_prices_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.daily_prices_id_seq OWNED BY public.daily_prices.id;


--
-- TOC entry 238 (class 1259 OID 33761)
-- Name: foreign_flows; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.foreign_flows (
    id integer NOT NULL,
    stock_id integer NOT NULL,
    date date NOT NULL,
    foreign_buy bigint,
    foreign_sell bigint,
    net_foreign bigint,
    volume bigint,
    value double precision,
    frequency integer
);


--
-- TOC entry 237 (class 1259 OID 33760)
-- Name: foreign_flows_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.foreign_flows_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- TOC entry 3749 (class 0 OID 0)
-- Dependencies: 237
-- Name: foreign_flows_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.foreign_flows_id_seq OWNED BY public.foreign_flows.id;


--
-- TOC entry 228 (class 1259 OID 32300)
-- Name: fundamental_snapshots; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.fundamental_snapshots (
    id integer NOT NULL,
    stock_id integer NOT NULL,
    date date NOT NULL,
    market_cap bigint,
    pbv double precision,
    per double precision,
    forward_pe double precision,
    eps double precision,
    book_value double precision,
    dividend_yield double precision,
    roe double precision,
    roa double precision,
    debt_to_equity double precision,
    profit_margin double precision,
    operating_margin double precision,
    revenue_growth double precision,
    earnings_growth double precision,
    beta double precision,
    free_float double precision,
    piotroski_score integer,
    piotroski_details text
);


--
-- TOC entry 227 (class 1259 OID 32299)
-- Name: fundamental_snapshots_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.fundamental_snapshots_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- TOC entry 3750 (class 0 OID 0)
-- Dependencies: 227
-- Name: fundamental_snapshots_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.fundamental_snapshots_id_seq OWNED BY public.fundamental_snapshots.id;


--
-- TOC entry 250 (class 1259 OID 35676)
-- Name: idx_daily_summary; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.idx_daily_summary (
    id integer NOT NULL,
    date date NOT NULL,
    ticker character varying(10) NOT NULL,
    name character varying(200),
    previous double precision,
    open double precision,
    high double precision,
    low double precision,
    close double precision,
    change double precision,
    change_pct double precision,
    volume bigint,
    nilai double precision,
    frequency integer,
    foreign_buy bigint,
    foreign_sell bigint,
    snapshot_at timestamp with time zone DEFAULT now()
);


--
-- TOC entry 249 (class 1259 OID 35675)
-- Name: idx_daily_summary_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.idx_daily_summary_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- TOC entry 3751 (class 0 OID 0)
-- Dependencies: 249
-- Name: idx_daily_summary_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.idx_daily_summary_id_seq OWNED BY public.idx_daily_summary.id;


--
-- TOC entry 240 (class 1259 OID 33778)
-- Name: intraday_prices; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.intraday_prices (
    id integer NOT NULL,
    stock_id integer NOT NULL,
    datetime_utc timestamp without time zone NOT NULL,
    open double precision NOT NULL,
    high double precision NOT NULL,
    low double precision NOT NULL,
    close double precision NOT NULL,
    volume bigint NOT NULL
);


--
-- TOC entry 239 (class 1259 OID 33777)
-- Name: intraday_prices_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.intraday_prices_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- TOC entry 3752 (class 0 OID 0)
-- Dependencies: 239
-- Name: intraday_prices_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.intraday_prices_id_seq OWNED BY public.intraday_prices.id;


--
-- TOC entry 218 (class 1259 OID 32223)
-- Name: job_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.job_runs (
    id integer NOT NULL,
    job_name character varying(100) NOT NULL,
    started_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    completed_at timestamp without time zone,
    status character varying(20) NOT NULL,
    stocks_processed integer,
    errors_count integer,
    error_details text,
    duration_seconds double precision
);


--
-- TOC entry 217 (class 1259 OID 32222)
-- Name: job_runs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.job_runs_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- TOC entry 3753 (class 0 OID 0)
-- Dependencies: 217
-- Name: job_runs_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.job_runs_id_seq OWNED BY public.job_runs.id;


--
-- TOC entry 234 (class 1259 OID 32872)
-- Name: live_signal_logs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.live_signal_logs (
    id integer NOT NULL,
    stock_id integer NOT NULL,
    ticker character varying(10) NOT NULL,
    scanned_at timestamp without time zone NOT NULL,
    total_score double precision NOT NULL,
    technical_score double precision NOT NULL,
    fundamental_score double precision NOT NULL,
    confidence character varying(20) NOT NULL,
    risk_level character varying(20),
    close double precision NOT NULL,
    change_pct double precision NOT NULL,
    volume bigint NOT NULL,
    entry double precision NOT NULL,
    stop_loss double precision NOT NULL,
    target_1 double precision NOT NULL,
    target_2 double precision,
    is_new boolean NOT NULL,
    score_intraday double precision,
    score_smart_money double precision,
    ihsg_regime character varying(20)
);


--
-- TOC entry 233 (class 1259 OID 32871)
-- Name: live_signal_logs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.live_signal_logs_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- TOC entry 3754 (class 0 OID 0)
-- Dependencies: 233
-- Name: live_signal_logs_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.live_signal_logs_id_seq OWNED BY public.live_signal_logs.id;


--
-- TOC entry 248 (class 1259 OID 34595)
-- Name: market_news; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.market_news (
    id integer NOT NULL,
    news_date date NOT NULL,
    generated_at timestamp with time zone DEFAULT now(),
    summary text,
    sentiment character varying(20),
    sources json,
    model character varying(50)
);


--
-- TOC entry 247 (class 1259 OID 34594)
-- Name: market_news_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.market_news_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- TOC entry 3755 (class 0 OID 0)
-- Dependencies: 247
-- Name: market_news_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.market_news_id_seq OWNED BY public.market_news.id;


--
-- TOC entry 242 (class 1259 OID 33887)
-- Name: news_analysis; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.news_analysis (
    id integer NOT NULL,
    stock_id integer NOT NULL,
    signal_date date NOT NULL,
    generated_at timestamp with time zone DEFAULT now(),
    summary text,
    sentiment character varying(20),
    sources json
);


--
-- TOC entry 241 (class 1259 OID 33886)
-- Name: news_analysis_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.news_analysis_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- TOC entry 3756 (class 0 OID 0)
-- Dependencies: 241
-- Name: news_analysis_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.news_analysis_id_seq OWNED BY public.news_analysis.id;


--
-- TOC entry 256 (class 1259 OID 40263)
-- Name: prepump_signals; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.prepump_signals (
    id integer NOT NULL,
    stock_id integer NOT NULL,
    signal_date date NOT NULL,
    generated_at timestamp without time zone DEFAULT now(),
    total_score double precision DEFAULT '0'::double precision NOT NULL,
    confidence character varying(20) DEFAULT 'watch'::character varying NOT NULL,
    asing_streak integer,
    asing_net_value double precision,
    bandar_accdist character varying(30),
    stockbit_score double precision,
    number_broker_buysell integer,
    price_range_5d_pct double precision,
    volume_trend character varying(20),
    above_ma20 boolean DEFAULT false,
    atr_pct double precision,
    entry_price double precision,
    stop_loss double precision,
    target_1 double precision,
    target_2 double precision,
    has_broken_out boolean DEFAULT false,
    breakout_date date,
    breakout_pct double precision
);


--
-- TOC entry 255 (class 1259 OID 40262)
-- Name: prepump_signals_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.prepump_signals_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- TOC entry 3757 (class 0 OID 0)
-- Dependencies: 255
-- Name: prepump_signals_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.prepump_signals_id_seq OWNED BY public.prepump_signals.id;


--
-- TOC entry 220 (class 1259 OID 32234)
-- Name: sectors; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.sectors (
    id integer NOT NULL,
    name character varying(100) NOT NULL,
    slug character varying(100) NOT NULL,
    stock_count integer,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);


--
-- TOC entry 219 (class 1259 OID 32233)
-- Name: sectors_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.sectors_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- TOC entry 3758 (class 0 OID 0)
-- Dependencies: 219
-- Name: sectors_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.sectors_id_seq OWNED BY public.sectors.id;


--
-- TOC entry 230 (class 1259 OID 32319)
-- Name: signal_strategy_details; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.signal_strategy_details (
    id integer NOT NULL,
    signal_id integer NOT NULL,
    strategy_name character varying(50) NOT NULL,
    category character varying(20) NOT NULL,
    score double precision NOT NULL,
    max_score double precision NOT NULL,
    description text,
    parameters text
);


--
-- TOC entry 229 (class 1259 OID 32318)
-- Name: signal_strategy_details_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.signal_strategy_details_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- TOC entry 3759 (class 0 OID 0)
-- Dependencies: 229
-- Name: signal_strategy_details_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.signal_strategy_details_id_seq OWNED BY public.signal_strategy_details.id;


--
-- TOC entry 232 (class 1259 OID 32335)
-- Name: signal_tracking; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.signal_tracking (
    id integer NOT NULL,
    signal_id integer NOT NULL,
    tracking_day integer NOT NULL,
    target_date date NOT NULL,
    actual_date date,
    close_price double precision,
    high_since_signal double precision,
    low_since_signal double precision,
    price_change_pct double precision,
    hit_target boolean,
    hit_stop_loss boolean,
    is_filled boolean
);


--
-- TOC entry 231 (class 1259 OID 32334)
-- Name: signal_tracking_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.signal_tracking_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- TOC entry 3760 (class 0 OID 0)
-- Dependencies: 231
-- Name: signal_tracking_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.signal_tracking_id_seq OWNED BY public.signal_tracking.id;


--
-- TOC entry 222 (class 1259 OID 32247)
-- Name: stocks; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.stocks (
    id integer NOT NULL,
    ticker character varying(10) NOT NULL,
    yf_ticker character varying(15) NOT NULL,
    name character varying(200) NOT NULL,
    sector_id integer NOT NULL,
    listing_date date,
    shares_outstanding bigint,
    board character varying(50),
    is_active boolean,
    last_price_date date,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);


--
-- TOC entry 221 (class 1259 OID 32246)
-- Name: stocks_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.stocks_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- TOC entry 3761 (class 0 OID 0)
-- Dependencies: 221
-- Name: stocks_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.stocks_id_seq OWNED BY public.stocks.id;


--
-- TOC entry 3401 (class 2604 OID 33077)
-- Name: accumulation_signals id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.accumulation_signals ALTER COLUMN id SET DEFAULT nextval('public.accumulation_signals_id_seq'::regclass);


--
-- TOC entry 3409 (class 2604 OID 33951)
-- Name: accumulation_tracking id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.accumulation_tracking ALTER COLUMN id SET DEFAULT nextval('public.accumulation_tracking_id_seq'::regclass);


--
-- TOC entry 3427 (class 2604 OID 42135)
-- Name: ai_daily_analysis id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_daily_analysis ALTER COLUMN id SET DEFAULT nextval('public.ai_daily_analysis_id_seq'::regclass);


--
-- TOC entry 3424 (class 2604 OID 41999)
-- Name: ara_signals id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ara_signals ALTER COLUMN id SET DEFAULT nextval('public.ara_signals_id_seq'::regclass);


--
-- TOC entry 3417 (class 2604 OID 40142)
-- Name: bandar_detectors id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.bandar_detectors ALTER COLUMN id SET DEFAULT nextval('public.bandar_detectors_id_seq'::regclass);


--
-- TOC entry 3414 (class 2604 OID 40122)
-- Name: broker_flows id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.broker_flows ALTER COLUMN id SET DEFAULT nextval('public.broker_flows_id_seq'::regclass);


--
-- TOC entry 3392 (class 2604 OID 32268)
-- Name: buy_signals id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.buy_signals ALTER COLUMN id SET DEFAULT nextval('public.buy_signals_id_seq'::regclass);


--
-- TOC entry 3407 (class 2604 OID 33929)
-- Name: corporate_action_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.corporate_action_events ALTER COLUMN id SET DEFAULT nextval('public.corporate_action_events_id_seq'::regclass);


--
-- TOC entry 3396 (class 2604 OID 32286)
-- Name: daily_prices id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.daily_prices ALTER COLUMN id SET DEFAULT nextval('public.daily_prices_id_seq'::regclass);


--
-- TOC entry 3403 (class 2604 OID 33764)
-- Name: foreign_flows id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.foreign_flows ALTER COLUMN id SET DEFAULT nextval('public.foreign_flows_id_seq'::regclass);


--
-- TOC entry 3397 (class 2604 OID 32303)
-- Name: fundamental_snapshots id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fundamental_snapshots ALTER COLUMN id SET DEFAULT nextval('public.fundamental_snapshots_id_seq'::regclass);


--
-- TOC entry 3412 (class 2604 OID 35679)
-- Name: idx_daily_summary id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.idx_daily_summary ALTER COLUMN id SET DEFAULT nextval('public.idx_daily_summary_id_seq'::regclass);


--
-- TOC entry 3404 (class 2604 OID 33781)
-- Name: intraday_prices id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.intraday_prices ALTER COLUMN id SET DEFAULT nextval('public.intraday_prices_id_seq'::regclass);


--
-- TOC entry 3385 (class 2604 OID 32226)
-- Name: job_runs id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.job_runs ALTER COLUMN id SET DEFAULT nextval('public.job_runs_id_seq'::regclass);


--
-- TOC entry 3400 (class 2604 OID 32875)
-- Name: live_signal_logs id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.live_signal_logs ALTER COLUMN id SET DEFAULT nextval('public.live_signal_logs_id_seq'::regclass);


--
-- TOC entry 3410 (class 2604 OID 34598)
-- Name: market_news id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.market_news ALTER COLUMN id SET DEFAULT nextval('public.market_news_id_seq'::regclass);


--
-- TOC entry 3405 (class 2604 OID 33890)
-- Name: news_analysis id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.news_analysis ALTER COLUMN id SET DEFAULT nextval('public.news_analysis_id_seq'::regclass);


--
-- TOC entry 3418 (class 2604 OID 40266)
-- Name: prepump_signals id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.prepump_signals ALTER COLUMN id SET DEFAULT nextval('public.prepump_signals_id_seq'::regclass);


--
-- TOC entry 3387 (class 2604 OID 32237)
-- Name: sectors id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sectors ALTER COLUMN id SET DEFAULT nextval('public.sectors_id_seq'::regclass);


--
-- TOC entry 3398 (class 2604 OID 32322)
-- Name: signal_strategy_details id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.signal_strategy_details ALTER COLUMN id SET DEFAULT nextval('public.signal_strategy_details_id_seq'::regclass);


--
-- TOC entry 3399 (class 2604 OID 32338)
-- Name: signal_tracking id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.signal_tracking ALTER COLUMN id SET DEFAULT nextval('public.signal_tracking_id_seq'::regclass);


--
-- TOC entry 3389 (class 2604 OID 32250)
-- Name: stocks id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.stocks ALTER COLUMN id SET DEFAULT nextval('public.stocks_id_seq'::regclass);


--
-- TOC entry 3488 (class 2606 OID 33080)
-- Name: accumulation_signals accumulation_signals_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.accumulation_signals
    ADD CONSTRAINT accumulation_signals_pkey PRIMARY KEY (id);


--
-- TOC entry 3523 (class 2606 OID 33953)
-- Name: accumulation_tracking accumulation_tracking_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.accumulation_tracking
    ADD CONSTRAINT accumulation_tracking_pkey PRIMARY KEY (id);


--
-- TOC entry 3570 (class 2606 OID 42140)
-- Name: ai_daily_analysis ai_daily_analysis_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_daily_analysis
    ADD CONSTRAINT ai_daily_analysis_pkey PRIMARY KEY (id);


--
-- TOC entry 3430 (class 2606 OID 32221)
-- Name: alembic_version alembic_version_pkc; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alembic_version
    ADD CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num);


--
-- TOC entry 3563 (class 2606 OID 42002)
-- Name: ara_signals ara_signals_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ara_signals
    ADD CONSTRAINT ara_signals_pkey PRIMARY KEY (id);


--
-- TOC entry 3549 (class 2606 OID 40144)
-- Name: bandar_detectors bandar_detectors_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.bandar_detectors
    ADD CONSTRAINT bandar_detectors_pkey PRIMARY KEY (id);


--
-- TOC entry 3541 (class 2606 OID 40126)
-- Name: broker_flows broker_flows_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.broker_flows
    ADD CONSTRAINT broker_flows_pkey PRIMARY KEY (id);


--
-- TOC entry 3448 (class 2606 OID 32271)
-- Name: buy_signals buy_signals_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.buy_signals
    ADD CONSTRAINT buy_signals_pkey PRIMARY KEY (id);


--
-- TOC entry 3515 (class 2606 OID 33934)
-- Name: corporate_action_events corporate_action_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.corporate_action_events
    ADD CONSTRAINT corporate_action_events_pkey PRIMARY KEY (id);


--
-- TOC entry 3455 (class 2606 OID 32288)
-- Name: daily_prices daily_prices_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.daily_prices
    ADD CONSTRAINT daily_prices_pkey PRIMARY KEY (id);


--
-- TOC entry 3497 (class 2606 OID 33766)
-- Name: foreign_flows foreign_flows_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.foreign_flows
    ADD CONSTRAINT foreign_flows_pkey PRIMARY KEY (id);


--
-- TOC entry 3463 (class 2606 OID 32307)
-- Name: fundamental_snapshots fundamental_snapshots_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fundamental_snapshots
    ADD CONSTRAINT fundamental_snapshots_pkey PRIMARY KEY (id);


--
-- TOC entry 3536 (class 2606 OID 35682)
-- Name: idx_daily_summary idx_daily_summary_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.idx_daily_summary
    ADD CONSTRAINT idx_daily_summary_pkey PRIMARY KEY (id);


--
-- TOC entry 3504 (class 2606 OID 33783)
-- Name: intraday_prices intraday_prices_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.intraday_prices
    ADD CONSTRAINT intraday_prices_pkey PRIMARY KEY (id);


--
-- TOC entry 3433 (class 2606 OID 32231)
-- Name: job_runs job_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.job_runs
    ADD CONSTRAINT job_runs_pkey PRIMARY KEY (id);


--
-- TOC entry 3486 (class 2606 OID 32877)
-- Name: live_signal_logs live_signal_logs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.live_signal_logs
    ADD CONSTRAINT live_signal_logs_pkey PRIMARY KEY (id);


--
-- TOC entry 3532 (class 2606 OID 34605)
-- Name: market_news market_news_news_date_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.market_news
    ADD CONSTRAINT market_news_news_date_key UNIQUE (news_date);


--
-- TOC entry 3534 (class 2606 OID 34603)
-- Name: market_news market_news_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.market_news
    ADD CONSTRAINT market_news_pkey PRIMARY KEY (id);


--
-- TOC entry 3511 (class 2606 OID 33895)
-- Name: news_analysis news_analysis_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.news_analysis
    ADD CONSTRAINT news_analysis_pkey PRIMARY KEY (id);


--
-- TOC entry 3559 (class 2606 OID 40273)
-- Name: prepump_signals prepump_signals_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.prepump_signals
    ADD CONSTRAINT prepump_signals_pkey PRIMARY KEY (id);


--
-- TOC entry 3436 (class 2606 OID 32242)
-- Name: sectors sectors_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sectors
    ADD CONSTRAINT sectors_name_key UNIQUE (name);


--
-- TOC entry 3438 (class 2606 OID 32240)
-- Name: sectors sectors_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sectors
    ADD CONSTRAINT sectors_pkey PRIMARY KEY (id);


--
-- TOC entry 3440 (class 2606 OID 32244)
-- Name: sectors sectors_slug_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sectors
    ADD CONSTRAINT sectors_slug_key UNIQUE (slug);


--
-- TOC entry 3472 (class 2606 OID 32326)
-- Name: signal_strategy_details signal_strategy_details_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.signal_strategy_details
    ADD CONSTRAINT signal_strategy_details_pkey PRIMARY KEY (id);


--
-- TOC entry 3476 (class 2606 OID 32340)
-- Name: signal_tracking signal_tracking_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.signal_tracking
    ADD CONSTRAINT signal_tracking_pkey PRIMARY KEY (id);


--
-- TOC entry 3444 (class 2606 OID 32254)
-- Name: stocks stocks_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.stocks
    ADD CONSTRAINT stocks_pkey PRIMARY KEY (id);


--
-- TOC entry 3446 (class 2606 OID 32256)
-- Name: stocks stocks_yf_ticker_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.stocks
    ADD CONSTRAINT stocks_yf_ticker_key UNIQUE (yf_ticker);


--
-- TOC entry 3495 (class 2606 OID 33082)
-- Name: accumulation_signals uq_acc_stock_date; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.accumulation_signals
    ADD CONSTRAINT uq_acc_stock_date UNIQUE (stock_id, signal_date);


--
-- TOC entry 3529 (class 2606 OID 33955)
-- Name: accumulation_tracking uq_acc_tracking_day; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.accumulation_tracking
    ADD CONSTRAINT uq_acc_tracking_day UNIQUE (signal_id, tracking_day);


--
-- TOC entry 3568 (class 2606 OID 42009)
-- Name: ara_signals uq_ara_signals_ticker_date; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ara_signals
    ADD CONSTRAINT uq_ara_signals_ticker_date UNIQUE (ticker, scan_date);


--
-- TOC entry 3554 (class 2606 OID 40146)
-- Name: bandar_detectors uq_bandar_detector_stock_date; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.bandar_detectors
    ADD CONSTRAINT uq_bandar_detector_stock_date UNIQUE (stock_id, date);


--
-- TOC entry 3547 (class 2606 OID 40128)
-- Name: broker_flows uq_broker_flow_stock_date_broker_side; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.broker_flows
    ADD CONSTRAINT uq_broker_flow_stock_date_broker_side UNIQUE (stock_id, date, broker_code, side);


--
-- TOC entry 3521 (class 2606 OID 33936)
-- Name: corporate_action_events uq_ca_ticker_date_type; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.corporate_action_events
    ADD CONSTRAINT uq_ca_ticker_date_type UNIQUE (ticker, event_date, ca_type_raw);


--
-- TOC entry 3502 (class 2606 OID 33768)
-- Name: foreign_flows uq_foreign_flow_stock_date; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.foreign_flows
    ADD CONSTRAINT uq_foreign_flow_stock_date UNIQUE (stock_id, date);


--
-- TOC entry 3468 (class 2606 OID 32309)
-- Name: fundamental_snapshots uq_fund_stock_date; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fundamental_snapshots
    ADD CONSTRAINT uq_fund_stock_date UNIQUE (stock_id, date);


--
-- TOC entry 3539 (class 2606 OID 35684)
-- Name: idx_daily_summary uq_idx_daily_date_ticker; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.idx_daily_summary
    ADD CONSTRAINT uq_idx_daily_date_ticker UNIQUE (date, ticker);


--
-- TOC entry 3508 (class 2606 OID 33785)
-- Name: intraday_prices uq_intraday_stock_dt; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.intraday_prices
    ADD CONSTRAINT uq_intraday_stock_dt UNIQUE (stock_id, datetime_utc);


--
-- TOC entry 3513 (class 2606 OID 33897)
-- Name: news_analysis uq_news_stock_date; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.news_analysis
    ADD CONSTRAINT uq_news_stock_date UNIQUE (stock_id, signal_date);


--
-- TOC entry 3561 (class 2606 OID 40275)
-- Name: prepump_signals uq_prepump_stock_date; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.prepump_signals
    ADD CONSTRAINT uq_prepump_stock_date UNIQUE (stock_id, signal_date);


--
-- TOC entry 3453 (class 2606 OID 32273)
-- Name: buy_signals uq_signal_stock_date; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.buy_signals
    ADD CONSTRAINT uq_signal_stock_date UNIQUE (stock_id, signal_date);


--
-- TOC entry 3478 (class 2606 OID 32342)
-- Name: signal_tracking uq_signal_tracking_day; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.signal_tracking
    ADD CONSTRAINT uq_signal_tracking_day UNIQUE (signal_id, tracking_day);


--
-- TOC entry 3461 (class 2606 OID 32290)
-- Name: daily_prices uq_stock_date; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.daily_prices
    ADD CONSTRAINT uq_stock_date UNIQUE (stock_id, date);


--
-- TOC entry 3456 (class 1259 OID 32666)
-- Name: idx_daily_prices_chart_optimization; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_daily_prices_chart_optimization ON public.daily_prices USING btree (stock_id, date) INCLUDE (open, high, low, close, volume);


--
-- TOC entry 3489 (class 1259 OID 33089)
-- Name: ix_acc_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_acc_date ON public.accumulation_signals USING btree (signal_date);


--
-- TOC entry 3490 (class 1259 OID 33091)
-- Name: ix_acc_stock_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_acc_stock_date ON public.accumulation_signals USING btree (stock_id, signal_date);


--
-- TOC entry 3524 (class 1259 OID 33964)
-- Name: ix_acc_tracking_unfilled; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_acc_tracking_unfilled ON public.accumulation_tracking USING btree (is_filled, target_date);


--
-- TOC entry 3491 (class 1259 OID 33088)
-- Name: ix_accumulation_signals_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_accumulation_signals_id ON public.accumulation_signals USING btree (id);


--
-- TOC entry 3492 (class 1259 OID 33092)
-- Name: ix_accumulation_signals_signal_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_accumulation_signals_signal_date ON public.accumulation_signals USING btree (signal_date);


--
-- TOC entry 3493 (class 1259 OID 33090)
-- Name: ix_accumulation_signals_stock_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_accumulation_signals_stock_id ON public.accumulation_signals USING btree (stock_id);


--
-- TOC entry 3525 (class 1259 OID 33961)
-- Name: ix_accumulation_tracking_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_accumulation_tracking_id ON public.accumulation_tracking USING btree (id);


--
-- TOC entry 3526 (class 1259 OID 33963)
-- Name: ix_accumulation_tracking_is_filled; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_accumulation_tracking_is_filled ON public.accumulation_tracking USING btree (is_filled);


--
-- TOC entry 3527 (class 1259 OID 33962)
-- Name: ix_accumulation_tracking_signal_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_accumulation_tracking_signal_id ON public.accumulation_tracking USING btree (signal_id);


--
-- TOC entry 3571 (class 1259 OID 42141)
-- Name: ix_ai_daily_analysis_date; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ix_ai_daily_analysis_date ON public.ai_daily_analysis USING btree (date);


--
-- TOC entry 3564 (class 1259 OID 42010)
-- Name: ix_ara_signals_scan_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ara_signals_scan_date ON public.ara_signals USING btree (scan_date);


--
-- TOC entry 3565 (class 1259 OID 42012)
-- Name: ix_ara_signals_stock_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ara_signals_stock_id ON public.ara_signals USING btree (stock_id);


--
-- TOC entry 3566 (class 1259 OID 42011)
-- Name: ix_ara_signals_ticker_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ara_signals_ticker_date ON public.ara_signals USING btree (ticker, scan_date);


--
-- TOC entry 3550 (class 1259 OID 40153)
-- Name: ix_bandar_detector_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_bandar_detector_date ON public.bandar_detectors USING btree (date);


--
-- TOC entry 3551 (class 1259 OID 40152)
-- Name: ix_bandar_detector_stock_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_bandar_detector_stock_date ON public.bandar_detectors USING btree (stock_id, date);


--
-- TOC entry 3552 (class 1259 OID 40154)
-- Name: ix_bandar_detector_ticker_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_bandar_detector_ticker_date ON public.bandar_detectors USING btree (ticker, date);


--
-- TOC entry 3542 (class 1259 OID 40136)
-- Name: ix_broker_flow_broker_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_broker_flow_broker_date ON public.broker_flows USING btree (broker_code, date);


--
-- TOC entry 3543 (class 1259 OID 40135)
-- Name: ix_broker_flow_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_broker_flow_date ON public.broker_flows USING btree (date);


--
-- TOC entry 3544 (class 1259 OID 40134)
-- Name: ix_broker_flow_stock_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_broker_flow_stock_date ON public.broker_flows USING btree (stock_id, date);


--
-- TOC entry 3545 (class 1259 OID 40137)
-- Name: ix_broker_flow_ticker_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_broker_flow_ticker_date ON public.broker_flows USING btree (ticker, date);


--
-- TOC entry 3449 (class 1259 OID 32279)
-- Name: ix_buy_signals_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_buy_signals_id ON public.buy_signals USING btree (id);


--
-- TOC entry 3450 (class 1259 OID 32280)
-- Name: ix_buy_signals_signal_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_buy_signals_signal_date ON public.buy_signals USING btree (signal_date);


--
-- TOC entry 3451 (class 1259 OID 32281)
-- Name: ix_buy_signals_stock_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_buy_signals_stock_id ON public.buy_signals USING btree (stock_id);


--
-- TOC entry 3516 (class 1259 OID 33943)
-- Name: ix_ca_event_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ca_event_date ON public.corporate_action_events USING btree (event_date);


--
-- TOC entry 3517 (class 1259 OID 33944)
-- Name: ix_ca_stock_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ca_stock_date ON public.corporate_action_events USING btree (stock_id, event_date);


--
-- TOC entry 3518 (class 1259 OID 33942)
-- Name: ix_ca_ticker_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ca_ticker_date ON public.corporate_action_events USING btree (ticker, event_date);


--
-- TOC entry 3519 (class 1259 OID 33945)
-- Name: ix_ca_type_raw; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ca_type_raw ON public.corporate_action_events USING btree (ca_type_raw);


--
-- TOC entry 3457 (class 1259 OID 32296)
-- Name: ix_daily_prices_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_daily_prices_date ON public.daily_prices USING btree (date);


--
-- TOC entry 3458 (class 1259 OID 32297)
-- Name: ix_daily_prices_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_daily_prices_id ON public.daily_prices USING btree (id);


--
-- TOC entry 3459 (class 1259 OID 32298)
-- Name: ix_daily_prices_stock_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_daily_prices_stock_id ON public.daily_prices USING btree (stock_id);


--
-- TOC entry 3498 (class 1259 OID 33776)
-- Name: ix_foreign_flow_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_foreign_flow_date ON public.foreign_flows USING btree (date);


--
-- TOC entry 3499 (class 1259 OID 33775)
-- Name: ix_foreign_flow_stock_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_foreign_flow_stock_date ON public.foreign_flows USING btree (stock_id, date);


--
-- TOC entry 3500 (class 1259 OID 33774)
-- Name: ix_foreign_flows_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_foreign_flows_id ON public.foreign_flows USING btree (id);


--
-- TOC entry 3464 (class 1259 OID 32315)
-- Name: ix_fundamental_snapshots_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_fundamental_snapshots_date ON public.fundamental_snapshots USING btree (date);


--
-- TOC entry 3465 (class 1259 OID 32316)
-- Name: ix_fundamental_snapshots_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_fundamental_snapshots_id ON public.fundamental_snapshots USING btree (id);


--
-- TOC entry 3466 (class 1259 OID 32317)
-- Name: ix_fundamental_snapshots_stock_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_fundamental_snapshots_stock_id ON public.fundamental_snapshots USING btree (stock_id);


--
-- TOC entry 3537 (class 1259 OID 35685)
-- Name: ix_idx_daily_summary_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_idx_daily_summary_date ON public.idx_daily_summary USING btree (date);


--
-- TOC entry 3505 (class 1259 OID 33791)
-- Name: ix_intraday_prices_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_intraday_prices_id ON public.intraday_prices USING btree (id);


--
-- TOC entry 3506 (class 1259 OID 33792)
-- Name: ix_intraday_stock_dt; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_intraday_stock_dt ON public.intraday_prices USING btree (stock_id, datetime_utc);


--
-- TOC entry 3431 (class 1259 OID 32232)
-- Name: ix_job_runs_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_job_runs_id ON public.job_runs USING btree (id);


--
-- TOC entry 3479 (class 1259 OID 32884)
-- Name: ix_live_signal_logs_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_live_signal_logs_id ON public.live_signal_logs USING btree (id);


--
-- TOC entry 3480 (class 1259 OID 33923)
-- Name: ix_live_signal_logs_scan_score; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_live_signal_logs_scan_score ON public.live_signal_logs USING btree (scanned_at, total_score);


--
-- TOC entry 3481 (class 1259 OID 32883)
-- Name: ix_live_signal_logs_scanned_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_live_signal_logs_scanned_at ON public.live_signal_logs USING btree (scanned_at);


--
-- TOC entry 3482 (class 1259 OID 32886)
-- Name: ix_live_signal_logs_stock_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_live_signal_logs_stock_id ON public.live_signal_logs USING btree (stock_id);


--
-- TOC entry 3483 (class 1259 OID 32885)
-- Name: ix_live_signal_logs_ticker; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_live_signal_logs_ticker ON public.live_signal_logs USING btree (ticker);


--
-- TOC entry 3484 (class 1259 OID 33924)
-- Name: ix_live_signal_logs_ticker_scan; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_live_signal_logs_ticker_scan ON public.live_signal_logs USING btree (ticker, scanned_at);


--
-- TOC entry 3530 (class 1259 OID 34606)
-- Name: ix_market_news_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_market_news_date ON public.market_news USING btree (news_date);


--
-- TOC entry 3509 (class 1259 OID 33903)
-- Name: ix_news_signal_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_news_signal_date ON public.news_analysis USING btree (signal_date);


--
-- TOC entry 3555 (class 1259 OID 40281)
-- Name: ix_prepump_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_prepump_date ON public.prepump_signals USING btree (signal_date);


--
-- TOC entry 3556 (class 1259 OID 40282)
-- Name: ix_prepump_stock_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_prepump_stock_date ON public.prepump_signals USING btree (stock_id, signal_date);


--
-- TOC entry 3557 (class 1259 OID 40283)
-- Name: ix_prepump_stock_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_prepump_stock_id ON public.prepump_signals USING btree (stock_id);


--
-- TOC entry 3434 (class 1259 OID 32245)
-- Name: ix_sectors_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_sectors_id ON public.sectors USING btree (id);


--
-- TOC entry 3469 (class 1259 OID 32332)
-- Name: ix_signal_strategy_details_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_signal_strategy_details_id ON public.signal_strategy_details USING btree (id);


--
-- TOC entry 3470 (class 1259 OID 32333)
-- Name: ix_signal_strategy_details_signal_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_signal_strategy_details_signal_id ON public.signal_strategy_details USING btree (signal_id);


--
-- TOC entry 3473 (class 1259 OID 32348)
-- Name: ix_signal_tracking_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_signal_tracking_id ON public.signal_tracking USING btree (id);


--
-- TOC entry 3474 (class 1259 OID 32349)
-- Name: ix_signal_tracking_signal_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_signal_tracking_signal_id ON public.signal_tracking USING btree (signal_id);


--
-- TOC entry 3441 (class 1259 OID 32262)
-- Name: ix_stocks_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_stocks_id ON public.stocks USING btree (id);


--
-- TOC entry 3442 (class 1259 OID 32263)
-- Name: ix_stocks_ticker; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ix_stocks_ticker ON public.stocks USING btree (ticker);


--
-- TOC entry 3579 (class 2606 OID 33083)
-- Name: accumulation_signals accumulation_signals_stock_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.accumulation_signals
    ADD CONSTRAINT accumulation_signals_stock_id_fkey FOREIGN KEY (stock_id) REFERENCES public.stocks(id);


--
-- TOC entry 3584 (class 2606 OID 33956)
-- Name: accumulation_tracking accumulation_tracking_signal_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.accumulation_tracking
    ADD CONSTRAINT accumulation_tracking_signal_id_fkey FOREIGN KEY (signal_id) REFERENCES public.accumulation_signals(id) ON DELETE CASCADE;


--
-- TOC entry 3588 (class 2606 OID 42003)
-- Name: ara_signals ara_signals_stock_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ara_signals
    ADD CONSTRAINT ara_signals_stock_id_fkey FOREIGN KEY (stock_id) REFERENCES public.stocks(id);


--
-- TOC entry 3586 (class 2606 OID 40147)
-- Name: bandar_detectors bandar_detectors_stock_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.bandar_detectors
    ADD CONSTRAINT bandar_detectors_stock_id_fkey FOREIGN KEY (stock_id) REFERENCES public.stocks(id);


--
-- TOC entry 3585 (class 2606 OID 40129)
-- Name: broker_flows broker_flows_stock_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.broker_flows
    ADD CONSTRAINT broker_flows_stock_id_fkey FOREIGN KEY (stock_id) REFERENCES public.stocks(id);


--
-- TOC entry 3573 (class 2606 OID 32274)
-- Name: buy_signals buy_signals_stock_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.buy_signals
    ADD CONSTRAINT buy_signals_stock_id_fkey FOREIGN KEY (stock_id) REFERENCES public.stocks(id);


--
-- TOC entry 3583 (class 2606 OID 33937)
-- Name: corporate_action_events corporate_action_events_stock_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.corporate_action_events
    ADD CONSTRAINT corporate_action_events_stock_id_fkey FOREIGN KEY (stock_id) REFERENCES public.stocks(id);


--
-- TOC entry 3574 (class 2606 OID 32291)
-- Name: daily_prices daily_prices_stock_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.daily_prices
    ADD CONSTRAINT daily_prices_stock_id_fkey FOREIGN KEY (stock_id) REFERENCES public.stocks(id);


--
-- TOC entry 3580 (class 2606 OID 33769)
-- Name: foreign_flows foreign_flows_stock_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.foreign_flows
    ADD CONSTRAINT foreign_flows_stock_id_fkey FOREIGN KEY (stock_id) REFERENCES public.stocks(id);


--
-- TOC entry 3575 (class 2606 OID 32310)
-- Name: fundamental_snapshots fundamental_snapshots_stock_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fundamental_snapshots
    ADD CONSTRAINT fundamental_snapshots_stock_id_fkey FOREIGN KEY (stock_id) REFERENCES public.stocks(id);


--
-- TOC entry 3581 (class 2606 OID 33786)
-- Name: intraday_prices intraday_prices_stock_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.intraday_prices
    ADD CONSTRAINT intraday_prices_stock_id_fkey FOREIGN KEY (stock_id) REFERENCES public.stocks(id);


--
-- TOC entry 3578 (class 2606 OID 32878)
-- Name: live_signal_logs live_signal_logs_stock_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.live_signal_logs
    ADD CONSTRAINT live_signal_logs_stock_id_fkey FOREIGN KEY (stock_id) REFERENCES public.stocks(id);


--
-- TOC entry 3582 (class 2606 OID 33898)
-- Name: news_analysis news_analysis_stock_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.news_analysis
    ADD CONSTRAINT news_analysis_stock_id_fkey FOREIGN KEY (stock_id) REFERENCES public.stocks(id);


--
-- TOC entry 3587 (class 2606 OID 40276)
-- Name: prepump_signals prepump_signals_stock_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.prepump_signals
    ADD CONSTRAINT prepump_signals_stock_id_fkey FOREIGN KEY (stock_id) REFERENCES public.stocks(id);


--
-- TOC entry 3576 (class 2606 OID 32327)
-- Name: signal_strategy_details signal_strategy_details_signal_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.signal_strategy_details
    ADD CONSTRAINT signal_strategy_details_signal_id_fkey FOREIGN KEY (signal_id) REFERENCES public.buy_signals(id) ON DELETE CASCADE;


--
-- TOC entry 3577 (class 2606 OID 32343)
-- Name: signal_tracking signal_tracking_signal_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.signal_tracking
    ADD CONSTRAINT signal_tracking_signal_id_fkey FOREIGN KEY (signal_id) REFERENCES public.buy_signals(id) ON DELETE CASCADE;


--
-- TOC entry 3572 (class 2606 OID 32257)
-- Name: stocks stocks_sector_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.stocks
    ADD CONSTRAINT stocks_sector_id_fkey FOREIGN KEY (sector_id) REFERENCES public.sectors(id);


-- Completed on 2026-09-04 10:21:17

--
-- PostgreSQL database dump complete
--

