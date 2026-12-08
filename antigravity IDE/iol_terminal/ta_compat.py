"""Lightweight technical analysis compatibility wrapper.

Uses pandas_ta when available locally, and falls back to exact pure-pandas/numpy
implementations on slim serverless runtimes like Vercel.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

try:
    import pandas_ta as _pta
except ImportError:
    _pta = None


def sma(close: pd.Series, length: int = 20) -> pd.Series:
    if _pta is not None:
        return _pta.sma(close, length=length)
    return close.rolling(window=length, min_periods=length).mean()


def ema(close: pd.Series, length: int = 20) -> pd.Series:
    if _pta is not None:
        return _pta.ema(close, length=length)
    return close.ewm(span=length, adjust=False, min_periods=length).mean()


def rsi(close: pd.Series, length: int = 14) -> pd.Series:
    if _pta is not None:
        return _pta.rsi(close, length=length)
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    avg_gain = gain.ewm(alpha=1.0 / length, min_periods=length, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / length, min_periods=length, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0.0, np.nan)
    out = 100.0 - (100.0 / (1.0 + rs))
    return out.fillna(100.0).where(avg_gain.notna(), np.nan)


def macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    if _pta is not None:
        return _pta.macd(close, fast=fast, slow=slow, signal=signal)
    ema_fast = close.ewm(span=fast, adjust=False, min_periods=fast).mean()
    ema_slow = close.ewm(span=slow, adjust=False, min_periods=slow).mean()
    macd_line = ema_fast - ema_slow
    sig_line = macd_line.ewm(span=signal, adjust=False, min_periods=signal).mean()
    hist = macd_line - sig_line
    return pd.DataFrame(
        {
            f"MACD_{fast}_{slow}_{signal}": macd_line,
            f"MACDh_{fast}_{slow}_{signal}": hist,
            f"MACDs_{fast}_{slow}_{signal}": sig_line,
        },
        index=close.index,
    )


def bbands(close: pd.Series, length: int = 20, std: float = 2.0) -> pd.DataFrame:
    if _pta is not None:
        return _pta.bbands(close, length=length, std=std)
    mid = close.rolling(window=length, min_periods=length).mean()
    sd = close.rolling(window=length, min_periods=length).std(ddof=0)
    lower = mid - std * sd
    upper = mid + std * sd
    span = (upper - lower).replace(0.0, np.nan)
    bandwidth = 100.0 * span / mid.replace(0.0, np.nan)
    percent_b = ((close - lower) / span).fillna(0.5)
    return pd.DataFrame(
        {
            f"BBL_{length}_{std}": lower,
            f"BBM_{length}_{std}": mid,
            f"BBU_{length}_{std}": upper,
            f"BBB_{length}_{std}": bandwidth,
            f"BBP_{length}_{std}": percent_b,
        },
        index=close.index,
    )


def atr(high: pd.Series, low: pd.Series, close: pd.Series, length: int = 14) -> pd.Series:
    if _pta is not None:
        return _pta.atr(high, low, close, length=length)
    prev_close = close.shift(1)
    tr = pd.concat(
        [
            (high - low).abs(),
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return tr.ewm(alpha=1.0 / length, min_periods=length, adjust=False).mean()


def stoch(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    k: int = 14,
    d: int = 3,
    smooth_k: int = 3,
) -> pd.DataFrame:
    if _pta is not None:
        return _pta.stoch(high, low, close, k=k, d=d, smooth_k=smooth_k)
    lowest = low.rolling(window=k, min_periods=k).min()
    highest = high.rolling(window=k, min_periods=k).max()
    fast_k = 100.0 * (close - lowest) / (highest - lowest).replace(0.0, np.nan)
    slow_k = fast_k.rolling(window=smooth_k, min_periods=smooth_k).mean()
    slow_d = slow_k.rolling(window=d, min_periods=d).mean()
    return pd.DataFrame(
        {
            f"STOCHk_{k}_{d}_{smooth_k}": slow_k,
            f"STOCHd_{k}_{d}_{smooth_k}": slow_d,
        },
        index=close.index,
    )


def cci(high: pd.Series, low: pd.Series, close: pd.Series, length: int = 20) -> pd.Series:
    if _pta is not None:
        return _pta.cci(high, low, close, length=length)
    tp = (high + low + close) / 3.0
    sma_tp = tp.rolling(window=length, min_periods=length).mean()
    mad = tp.rolling(window=length, min_periods=length).apply(
        lambda x: float(np.mean(np.abs(x - np.mean(x)))), raw=True
    )
    return (tp - sma_tp) / (0.015 * mad.replace(0.0, np.nan))


def roc(close: pd.Series, length: int = 10) -> pd.Series:
    if _pta is not None:
        return _pta.roc(close, length=length)
    return ((close / close.shift(length)) - 1.0) * 100.0
