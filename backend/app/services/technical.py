"""Technical analysis indicator calculations using pandas."""
import numpy as np
import pandas as pd


def calculate_ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=period, adjust=False).mean()


def calculate_sma(series: pd.Series, period: int) -> pd.Series:
    return series.rolling(window=period).mean()


def calculate_rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = (-delta).where(delta < 0, 0.0)
    avg_gain = gain.ewm(alpha=1 / period, min_periods=period).mean()
    avg_loss = loss.ewm(alpha=1 / period, min_periods=period).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    return rsi


def calculate_macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9):
    ema_fast = calculate_ema(close, fast)
    ema_slow = calculate_ema(close, slow)
    macd_line = ema_fast - ema_slow
    signal_line = calculate_ema(macd_line, signal)
    histogram = macd_line - signal_line
    return macd_line, signal_line, histogram


def calculate_bollinger_bands(close: pd.Series, period: int = 20, std_dev: float = 2.0):
    middle = calculate_sma(close, period)
    std = close.rolling(window=period).std()
    upper = middle + (std * std_dev)
    lower = middle - (std * std_dev)
    bandwidth = ((upper - lower) / middle) * 100
    return upper, middle, lower, bandwidth


def calculate_atr(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> pd.Series:
    prev_close = close.shift(1)
    tr1 = high - low
    tr2 = (high - prev_close).abs()
    tr3 = (low - prev_close).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1 / period, min_periods=period).mean()
    return atr


def calculate_obv(close: pd.Series, volume: pd.Series) -> pd.Series:
    direction = np.sign(close.diff())
    obv = (volume * direction).cumsum()
    return obv


def calculate_all_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Calculate all indicators on a DataFrame with columns: open, high, low, close, volume.
    Returns the DataFrame with indicator columns added."""
    close = df["close"]
    high = df["high"]
    low = df["low"]
    volume = df["volume"].astype(float)

    # Moving averages
    for p in [3, 5, 8, 10, 20, 21, 50, 100, 200, 400]:
        df[f"ema_{p}"] = calculate_ema(close, p)
        if p in [20, 50, 200]:
            df[f"sma_{p}"] = calculate_sma(close, p)

    # RSI
    df["rsi_14"] = calculate_rsi(close, 14)

    # MACD
    df["macd"], df["macd_signal"], df["macd_histogram"] = calculate_macd(close)

    # Bollinger Bands
    df["bb_upper"], df["bb_middle"], df["bb_lower"], df["bb_bandwidth"] = calculate_bollinger_bands(close)

    # ATR
    df["atr_14"] = calculate_atr(high, low, close, 14)

    # OBV
    df["obv"] = calculate_obv(close, volume)

    # Volume MA
    df["volume_sma_20"] = calculate_sma(volume, 20)
    df["volume_ratio"] = volume / df["volume_sma_20"].replace(0, np.nan)

    return df
