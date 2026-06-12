"""Technical analysis engine.

Computes common technical indicators using pure pandas/numpy formulas.
All formulas are explicitly implemented for auditability.

Indicators:
- Moving Averages: SMA (5,10,20,60,120,250), EMA (12,26)
- MACD: DIF, DEA, Histogram (12/26/9)
- RSI: Relative Strength Index (14)
- KDJ: Stochastic Oscillator (9,3,3)
- Bollinger Bands: Middle, Upper, Lower (20,2)
- Volume: Volume MA, Volume Ratio
- Trend: Price position vs MAs, trend strength assessment
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

import numpy as np
import pandas as pd
from loguru import logger


# ── Result Types ─────────────────────────────────────────────────────────────

@dataclass
class MAValues:
    """Moving average values for a single date."""
    ma5: float | None = None
    ma10: float | None = None
    ma20: float | None = None
    ma60: float | None = None
    ma120: float | None = None
    ma250: float | None = None
    ema12: float | None = None
    ema26: float | None = None


@dataclass
class MACDResult:
    """MACD indicator results."""
    dif: float                    # DIF = EMA(12) - EMA(26)
    dea: float                    # DEA = EMA(DIF, 9)
    histogram: float              # 2 * (DIF - DEA)
    signal: str = ""              # "金叉" / "死叉" / "多头" / "空头"
    golden_cross_dates: list[date] = field(default_factory=list)
    dead_cross_dates: list[date] = field(default_factory=list)
    divergence: str = ""          # "顶背离" / "底背离" / ""


@dataclass
class TechnicalIndicators:
    """Complete set of technical indicators for one stock."""

    code: str
    latest_date: date | None = None

    # Moving averages
    ma: MAValues = field(default_factory=MAValues)
    price_vs_ma: dict[str, str] = field(default_factory=dict)  # "above"/"below"

    # MACD
    macd: MACDResult | None = None

    # RSI
    rsi_6: float | None = None
    rsi_14: float | None = None
    rsi_status: str = ""  # "超买(>80)"/"超卖(<20)"/"中性"

    # KDJ
    k: float | None = None
    d: float | None = None
    j: float | None = None
    kdj_status: str = ""  # "超买"/"超卖"/"金叉"/"死叉"/"中性"

    # Bollinger Bands
    bollinger_upper: float | None = None
    bollinger_middle: float | None = None
    bollinger_lower: float | None = None
    bollinger_width: float | None = None     # Band width (%)
    bollinger_position: str = ""             # "上轨附近"/"中轨"/"下轨附近"

    # Volume
    volume_ma5: float | None = None
    volume_ma20: float | None = None
    volume_ratio: float | None = None        # Current volume / MA20 volume

    # Trend assessment
    trend_strength: str = ""    # "强势"/"中性"/"弱势"
    trend_direction: str = ""   # "多头排列"/"空头排列"/"交叉震荡"
    support_levels: list[float] = field(default_factory=list)
    resistance_levels: list[float] = field(default_factory=list)

    # Volatility
    volatility_20d: float | None = None      # 20-day annualized volatility (%)
    max_drawdown_1y: float | None = None     # 1-year max drawdown (%)


# ── Core calculation functions ───────────────────────────────────────────────

def sma(series: pd.Series, period: int) -> pd.Series:
    """Simple Moving Average."""
    return series.rolling(window=period, min_periods=period).mean()


def ema(series: pd.Series, period: int) -> pd.Series:
    """Exponential Moving Average (Wilder's smoothing)."""
    return series.ewm(span=period, adjust=False).mean()


def compute_macd(
    close: pd.Series,
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
) -> tuple[pd.Series, pd.Series, pd.Series]:
    """Compute MACD.

    Returns:
        (dif, dea, histogram) as pandas Series
    """
    ema_fast = ema(close, fast)
    ema_slow = ema(close, slow)
    dif = ema_fast - ema_slow
    dea = ema(dif, signal)
    histogram = 2 * (dif - dea)
    return dif, dea, histogram


def compute_rsi(close: pd.Series, period: int = 14) -> pd.Series:
    """Compute RSI using Wilder's smoothing method."""
    delta = close.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = (-delta).where(delta < 0, 0.0)

    avg_gain = gain.ewm(alpha=1 / period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, adjust=False).mean()

    rs = avg_gain / avg_loss
    rsi = 100.0 - (100.0 / (1.0 + rs))
    return rsi


def compute_kdj(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    n: int = 9,
    m1: int = 3,
    m2: int = 3,
) -> tuple[pd.Series, pd.Series, pd.Series]:
    """Compute KDJ indicator.

    RSV = (C - Ln) / (Hn - Ln) * 100
    K = EMA(RSV, m1)
    D = EMA(K, m2)
    J = 3K - 2D

    Returns:
        (K, D, J) as pandas Series
    """
    lowest_low = low.rolling(window=n, min_periods=n).min()
    highest_high = high.rolling(window=n, min_periods=n).max()

    rsv = (close - lowest_low) / (highest_high - lowest_low) * 100
    rsv = rsv.fillna(50)  # Default to 50 when range is 0

    # Smooth RSV with EMA-like weighting
    k = rsv.ewm(alpha=1 / m1, adjust=False).mean()
    d = k.ewm(alpha=1 / m2, adjust=False).mean()
    j = 3 * k - 2 * d

    return k, d, j


def compute_bollinger(
    close: pd.Series,
    period: int = 20,
    std_mult: float = 2.0,
) -> tuple[pd.Series, pd.Series, pd.Series]:
    """Compute Bollinger Bands.

    Returns:
        (upper, middle, lower) as pandas Series
    """
    middle = sma(close, period)
    std = close.rolling(window=period, min_periods=period).std()
    upper = middle + std_mult * std
    lower = middle - std_mult * std
    return upper, middle, lower


def compute_volatility(close: pd.Series, period: int = 20, trading_days: int = 252) -> pd.Series:
    """Compute annualized historical volatility."""
    log_returns = np.log(close / close.shift(1))
    return log_returns.rolling(window=period).std() * np.sqrt(trading_days) * 100


def compute_max_drawdown(close: pd.Series) -> float:
    """Compute maximum drawdown from peak (%).

    Returns a negative number (e.g., -25.0 means 25% drawdown).
    """
    rolling_max = close.expanding().max()
    drawdown = (close - rolling_max) / rolling_max * 100
    return float(drawdown.min())


def detect_cross(
    series1: pd.Series,
    series2: pd.Series,
    direction: str = "golden",
) -> list[date]:
    """Detect golden cross (s1 crosses above s2) or dead cross (s1 crosses below s2).

    Args:
        direction: 'golden' for golden cross, 'dead' for dead cross
    """
    cross_dates: list[date] = []
    prev_diff = None

    for idx in range(len(series1)):
        current_diff = series1.iloc[idx] - series2.iloc[idx]
        if pd.isna(current_diff):
            continue

        if prev_diff is not None:
            if direction == "golden" and prev_diff <= 0 and current_diff > 0:
                cross_dates.append(series1.index[idx].date() if hasattr(series1.index[idx], 'date') else series1.index[idx])
            elif direction == "dead" and prev_diff >= 0 and current_diff < 0:
                cross_dates.append(series1.index[idx].date() if hasattr(series1.index[idx], 'date') else series1.index[idx])

        prev_diff = current_diff

    return cross_dates


# ── Calculator ───────────────────────────────────────────────────────────────

class TechnicalCalculator:
    """Compute technical indicators from price history.

    Input: List of PriceBar objects
    Output: TechnicalIndicators
    """

    # Configurable parameters
    MA_PERIODS = [5, 10, 20, 60, 120, 250]
    MACD_PARAMS = (12, 26, 9)
    RSI_PERIOD = 14
    KDJ_PARAMS = (9, 3, 3)
    BOLLINGER_PARAMS = (20, 2.0)

    def compute(self, price_bars: list[Any], code: str = "") -> TechnicalIndicators:
        """Compute all technical indicators from price bars.

        Args:
            price_bars: List of PriceBar objects (sorted by date ascending)
            code: Stock code for identification

        Returns:
            TechnicalIndicators with all computed metrics
        """
        result = TechnicalIndicators(code=code)

        if not price_bars or len(price_bars) < 20:
            return result

        # Convert to DataFrame
        df = pd.DataFrame([{
            "date": b.date,
            "open": b.open,
            "high": b.high,
            "low": b.low,
            "close": b.close,
            "volume": b.volume,
            "amount": b.amount,
        } for b in price_bars])

        if df.empty:
            return result

        df = df.set_index("date").sort_index()
        result.latest_date = df.index[-1].date() if hasattr(df.index[-1], 'date') else df.index[-1]

        close = df["close"]
        high = df["high"]
        low = df["low"]
        volume = df["volume"]

        # ── Moving Averages ──

        for period in self.MA_PERIODS:
            ma_vals = sma(close, period)
            latest_ma = float(ma_vals.iloc[-1]) if not pd.isna(ma_vals.iloc[-1]) else None
            setattr(result.ma, f"ma{period}", round(latest_ma, 2) if latest_ma else None)

        # Price vs MA assessment
        latest_close = float(close.iloc[-1])
        for period in [5, 20, 60, 120]:
            ma_val = getattr(result.ma, f"ma{period}")
            if ma_val:
                result.price_vs_ma[f"MA{period}"] = "上方" if latest_close > ma_val else "下方"

        result.ma.ema12 = round(float(ema(close, 12).iloc[-1]), 2)
        result.ma.ema26 = round(float(ema(close, 26).iloc[-1]), 2)

        # ── MACD ──

        dif, dea, hist = compute_macd(close, *self.MACD_PARAMS)
        latest_dif = float(dif.iloc[-1])
        latest_dea = float(dea.iloc[-1])
        latest_hist = float(hist.iloc[-1])

        macd_result = MACDResult(
            dif=round(latest_dif, 2),
            dea=round(latest_dea, 2),
            histogram=round(latest_hist, 2),
        )

        # MACD signal
        if latest_dif > latest_dea and latest_dif > 0:
            macd_result.signal = "多头"
        elif latest_dif < latest_dea and latest_dif < 0:
            macd_result.signal = "空头"
        elif latest_dif > latest_dea:
            macd_result.signal = "偏多"
        else:
            macd_result.signal = "偏空"

        # Detect crosses in last 60 periods
        recent_dif = dif.iloc[-60:] if len(dif) > 60 else dif
        recent_dea = dea.iloc[-60:] if len(dea) > 60 else dea
        macd_result.golden_cross_dates = detect_cross(recent_dif, recent_dea, "golden")
        macd_result.dead_cross_dates = detect_cross(recent_dif, recent_dea, "dead")

        # Divergence detection (simplified)
        macd_result.divergence = self._detect_divergence(close, dif)

        result.macd = macd_result

        # ── RSI ──

        rsi6 = compute_rsi(close, 6)
        rsi14 = compute_rsi(close, self.RSI_PERIOD)
        result.rsi_6 = round(float(rsi6.iloc[-1]), 2)
        result.rsi_14 = round(float(rsi14.iloc[-1]), 2)

        if result.rsi_14 and result.rsi_14 > 80:
            result.rsi_status = "超买"
        elif result.rsi_14 and result.rsi_14 < 20:
            result.rsi_status = "超卖"
        else:
            result.rsi_status = "中性"

        # ── KDJ ──

        k, d, j = compute_kdj(high, low, close, *self.KDJ_PARAMS)
        result.k = round(float(k.iloc[-1]), 2)
        result.d = round(float(d.iloc[-1]), 2)
        result.j = round(float(j.iloc[-1]), 2)

        if result.j and result.j > 100:
            result.kdj_status = "超买"
        elif result.j and result.j < 0:
            result.kdj_status = "超卖"
        elif result.k and result.d and result.k > result.d:
            result.kdj_status = "金叉区域"
        else:
            result.kdj_status = "中性"

        # ── Bollinger Bands ──

        upper, middle, lower = compute_bollinger(close, *self.BOLLINGER_PARAMS)
        result.bollinger_upper = round(float(upper.iloc[-1]), 2)
        result.bollinger_middle = round(float(middle.iloc[-1]), 2)
        result.bollinger_lower = round(float(lower.iloc[-1]), 2)

        if middle.iloc[-1] > 0:
            result.bollinger_width = round(
                (float(upper.iloc[-1]) - float(lower.iloc[-1])) / float(middle.iloc[-1]) * 100, 2
            )

        # Position within bands
        if latest_close >= upper.iloc[-1] * 0.98:
            result.bollinger_position = "上轨附近"
        elif latest_close <= lower.iloc[-1] * 1.02:
            result.bollinger_position = "下轨附近"
        elif abs(latest_close - middle.iloc[-1]) / middle.iloc[-1] < 0.02:
            result.bollinger_position = "中轨附近"
        else:
            if latest_close > middle.iloc[-1]:
                result.bollinger_position = "中上轨间"
            else:
                result.bollinger_position = "中下轨间"

        # ── Volume ──

        volume_ma5 = sma(volume, 5)
        volume_ma20 = sma(volume, 20)
        result.volume_ma5 = round(float(volume_ma5.iloc[-1]), 2) if not pd.isna(volume_ma5.iloc[-1]) else None
        result.volume_ma20 = round(float(volume_ma20.iloc[-1]), 2) if not pd.isna(volume_ma20.iloc[-1]) else None

        if result.volume_ma20 and result.volume_ma20 > 0:
            result.volume_ratio = round(float(volume.iloc[-1]) / result.volume_ma20, 2)

        # ── Trend Assessment ──

        result.trend_direction = self._assess_trend(close, result)
        result.trend_strength = self._assess_strength(close, result)

        # ── Support / Resistance ──

        result.support_levels = self._find_levels(df, "support")
        result.resistance_levels = self._find_levels(df, "resistance")

        # ── Volatility & Risk ──

        result.volatility_20d = round(float(compute_volatility(close).iloc[-1]), 2)
        if len(close) >= 252:
            result.max_drawdown_1y = round(compute_max_drawdown(close.iloc[-252:]), 2)
        else:
            result.max_drawdown_1y = round(compute_max_drawdown(close), 2)

        return result

    # ── Trend Helpers ──────────────────────────────────────────────────────

    def _assess_trend(self, close: pd.Series, indicators: TechnicalIndicators) -> str:
        """Assess trend direction based on MA alignment."""
        mas = [
            (5, indicators.ma.ma5),
            (10, indicators.ma.ma10),
            (20, indicators.ma.ma20),
            (60, indicators.ma.ma60),
            (120, indicators.ma.ma120),
        ]

        valid_mas = [(p, v) for p, v in mas if v is not None]
        if len(valid_mas) < 3:
            return "数据不足"

        # Check bullish alignment: MA(p1) > MA(p2) for p1 < p2
        bullish = all(
            valid_mas[i][1] > valid_mas[i + 1][1]
            for i in range(len(valid_mas) - 1)
        )

        # Check bearish alignment
        bearish = all(
            valid_mas[i][1] < valid_mas[i + 1][1]
            for i in range(len(valid_mas) - 1)
        )

        if bullish:
            return "多头排列"
        elif bearish:
            return "空头排列"
        else:
            return "交叉震荡"

    def _assess_strength(self, close: pd.Series, indicators: TechnicalIndicators) -> str:
        """Assess trend strength based on multiple factors."""
        score = 0

        latest_close = float(close.iloc[-1])

        # Price above key MAs
        for period in [20, 60, 120]:
            ma_val = getattr(indicators.ma, f"ma{period}")
            if ma_val and latest_close > ma_val:
                score += 1
            elif ma_val:
                score -= 1

        # MACD signal
        if indicators.macd:
            if "多" in indicators.macd.signal:
                score += 1
            elif "空" in indicators.macd.signal:
                score -= 1

        # RSI
        if indicators.rsi_14:
            if 40 <= indicators.rsi_14 <= 60:
                pass  # Neutral
            elif indicators.rsi_14 > 60:
                score += 1
            else:
                score -= 1

        if score >= 3:
            return "强势"
        elif score <= -3:
            return "弱势"
        else:
            return "中性"

    def _find_levels(self, df: pd.DataFrame, level_type: str) -> list[float]:
        """Find support/resistance levels using local min/max."""
        close = df["close"]
        levels = []

        if len(close) < 20:
            return levels

        # Find local minima (support) or maxima (resistance)
        window = 5
        for i in range(window, len(close) - window):
            window_slice = close.iloc[i - window : i + window + 1]
            current = close.iloc[i]

            if level_type == "support":
                if current == window_slice.min():
                    levels.append(float(current))
            else:
                if current == window_slice.max():
                    levels.append(float(current))

        # Return nearest levels (closest to current price)
        latest = float(close.iloc[-1])
        if level_type == "support":
            levels = [l for l in levels if l < latest]
            levels.sort(reverse=True)
        else:
            levels = [l for l in levels if l > latest]
            levels.sort()

        return levels[:5]  # Top 5 nearest

    def _detect_divergence(self, close: pd.Series, dif: pd.Series) -> str:
        """Detect MACD divergence (simplified)."""
        if len(close) < 60:
            return ""

        recent_close = close.iloc[-60:]
        recent_dif = dif.iloc[-60:]

        # Find peaks in last 60 bars
        close_peak = recent_close.max()
        dif_peak_idx = recent_dif.idxmax()
        dif_peak = recent_dif.max()

        close_peak_idx = recent_close.idxmax()

        # Top divergence: price makes higher high, DIF makes lower high
        # (Simplified: check if recent DIF peak is declining while price is near highs)
        if pd.notna(close_peak) and pd.notna(dif_peak):
            if recent_close.iloc[-1] >= close_peak * 0.95 and recent_dif.iloc[-1] < dif_peak * 0.5:
                return "顶背离(参考)"
            if recent_close.iloc[-1] <= recent_close.min() * 1.05 and recent_dif.iloc[-1] > dif_peak * 0.5:
                return "底背离(参考)"

        return ""
