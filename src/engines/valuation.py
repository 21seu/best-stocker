"""Valuation analysis engine.

Computes valuation metrics and historical percentile rankings:
- PE (TTM/Forward) percentile vs 3Y/5Y history
- PB percentile vs 3Y/5Y history
- PS TTM
- PEG ratio
- Dividend yield and payout ratio
- EV/EBITDA (if data available)
- DCF reference valuation (simplified)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

import numpy as np
import pandas as pd
from loguru import logger


@dataclass
class ValuationResult:
    """Complete valuation analysis for one stock."""

    code: str

    # Current valuation
    pe_ttm: float | None = None
    pe_forward: float | None = None
    pb: float | None = None
    ps_ttm: float | None = None
    ev_ebitda: float | None = None
    dividend_yield: float | None = None     # 股息率 (%)
    dividend_payout: float | None = None    # 股利支付率 (%)

    # Historical percentiles
    pe_pct_3y: float | None = None          # 3-year PE percentile (0-100)
    pe_pct_5y: float | None = None          # 5-year PE percentile (0-100)
    pb_pct_3y: float | None = None
    pb_pct_5y: float | None = None
    pe_min_5y: float | None = None
    pe_max_5y: float | None = None
    pe_median_5y: float | None = None

    # PEG
    peg: float | None = None                # PE / Earnings Growth Rate

    # Industry comparison
    industry_pe_avg: float | None = None
    industry_pe_median: float | None = None
    industry_pb_avg: float | None = None
    industry_pb_median: float | None = None

    # Assessment
    valuation_level: str = ""               # "低估"/"合理"/"偏高"/"高估"
    valuation_summary: str = ""

    # Metadata
    data_source: str = ""
    data_date: str = ""


class ValuationCalculator:
    """Compute valuation metrics and percentile rankings.

    Input:
        - Current valuation metrics (from real-time data)
        - Historical PE/PB data series (from daily price × financial data)
        - Growth rate estimate (for PEG)
        - Industry peer data
    Output: ValuationResult
    """

    def compute(
        self,
        code: str,
        current_pe: float | None = None,
        current_pb: float | None = None,
        current_ps: float | None = None,
        current_dividend_yield: float | None = None,
        pe_history: pd.Series | None = None,
        pb_history: pd.Series | None = None,
        earnings_growth: float | None = None,  # Expected growth rate for PEG
        industry_pe_avg: float | None = None,
        industry_pe_median: float | None = None,
        industry_pb_avg: float | None = None,
        industry_pb_median: float | None = None,
    ) -> ValuationResult:
        """Compute comprehensive valuation analysis."""
        result = ValuationResult(code=code)

        # Current metrics
        result.pe_ttm = current_pe
        result.pb = current_pb
        result.ps_ttm = current_ps
        result.dividend_yield = current_dividend_yield
        result.industry_pe_avg = industry_pe_avg
        result.industry_pe_median = industry_pe_median
        result.industry_pb_avg = industry_pb_avg
        result.industry_pb_median = industry_pb_median

        # ── Historical Percentiles ──

        if pe_history is not None and len(pe_history) > 0:
            pe_clean = pe_history.dropna()
            pe_clean = pe_clean[pe_clean > 0]  # Remove negative PE
            pe_clean = pe_clean[pe_clean < pe_clean.quantile(0.99)]  # Remove extreme outliers

            if len(pe_clean) > 0 and result.pe_ttm is not None:
                # Count values below current PE
                below = (pe_clean < result.pe_ttm).sum()
                percentile = below / len(pe_clean) * 100

                # Determine if 3Y or 5Y based on data length
                if len(pe_clean) >= 750:  # ~3 years of trading days
                    result.pe_pct_3y = round(percentile, 1)
                    # Use last 3Y for 3Y-specific
                    pe_3y = pe_clean.iloc[-750:]
                    below_3y = (pe_3y < result.pe_ttm).sum()
                    result.pe_pct_3y = round(below_3y / len(pe_3y) * 100, 1)

                if len(pe_clean) >= 1250:  # ~5 years
                    result.pe_pct_5y = round(percentile, 1)
                    pe_5y = pe_clean.iloc[-1250:]
                    below_5y = (pe_5y < result.pe_ttm).sum()
                    result.pe_pct_5y = round(below_5y / len(pe_5y) * 100, 1)

                result.pe_min_5y = round(float(pe_clean.min()), 2)
                result.pe_max_5y = round(float(pe_clean.max()), 2)
                result.pe_median_5y = round(float(pe_clean.median()), 2)

        if pb_history is not None and len(pb_history) > 0:
            pb_clean = pb_history.dropna()
            pb_clean = pb_clean[pb_clean > 0]

            if len(pb_clean) > 0 and result.pb is not None:
                if len(pb_clean) >= 750:
                    pb_3y = pb_clean.iloc[-750:]
                    below_3y = (pb_3y < result.pb).sum()
                    result.pb_pct_3y = round(below_3y / len(pb_3y) * 100, 1)

                if len(pb_clean) >= 1250:
                    pb_5y = pb_clean.iloc[-1250:]
                    below_5y = (pb_5y < result.pb).sum()
                    result.pb_pct_5y = round(below_5y / len(pb_5y) * 100, 1)

        # ── PEG ──

        if result.pe_ttm is not None and earnings_growth is not None and earnings_growth > 0:
            result.peg = round(result.pe_ttm / earnings_growth, 2)

        # ── Valuation Level Assessment ──

        result.valuation_level, result.valuation_summary = self._assess_level(result)

        return result

    def _assess_level(self, r: ValuationResult) -> tuple[str, str]:
        """Determine valuation level using multiple signals."""
        signals: list[tuple[str, float]] = []  # (direction, weight)
        reasons: list[str] = []

        # PE percentile signal
        if r.pe_pct_5y is not None:
            if r.pe_pct_5y < 20:
                signals.append(("low", 2.0))
                reasons.append(f"PE处于5年{r.pe_pct_5y:.0f}%分位(低位)")
            elif r.pe_pct_5y < 40:
                signals.append(("low", 1.0))
                reasons.append(f"PE处于5年{r.pe_pct_5y:.0f}%分位(偏低)")
            elif r.pe_pct_5y > 80:
                signals.append(("high", 2.0))
                reasons.append(f"PE处于5年{r.pe_pct_5y:.0f}%分位(高位)")
            elif r.pe_pct_5y > 60:
                signals.append(("high", 1.0))
                reasons.append(f"PE处于5年{r.pe_pct_5y:.0f}%分位(偏高)")

        # PB percentile signal
        if r.pb_pct_5y is not None:
            if r.pb_pct_5y < 20:
                signals.append(("low", 1.0))
                reasons.append(f"PB处于5年{r.pb_pct_5y:.0f}%分位(低位)")
            elif r.pb_pct_5y > 80:
                signals.append(("high", 1.0))

        # Industry comparison signal
        if r.pe_ttm is not None and r.industry_pe_median is not None and r.industry_pe_median > 0:
            ratio = r.pe_ttm / r.industry_pe_median
            if ratio < 0.5:
                signals.append(("low", 1.5))
                reasons.append(f"PE远低于行业中位数({r.industry_pe_median:.1f})")
            elif ratio < 0.8:
                signals.append(("low", 0.5))
            elif ratio > 2.0:
                signals.append(("high", 1.5))
            elif ratio > 1.5:
                signals.append(("high", 0.5))

        # PEG signal
        if r.peg is not None:
            if r.peg < 0.5:
                signals.append(("low", 2.0))
                reasons.append(f"PEG={r.peg:.2f}(<0.5，可能低估)")
            elif r.peg < 1.0:
                signals.append(("low", 1.0))
            elif r.peg > 2.0:
                signals.append(("high", 1.0))
            elif r.peg > 1.5:
                signals.append(("high", 0.5))

        # Aggregate signals
        if not signals:
            return "数据不足", "估值数据不足，无法评估"

        total_low = sum(w for d, w in signals if d == "low")
        total_high = sum(w for d, w in signals if d == "high")

        if total_low - total_high > 2.0:
            level = "低估"
        elif total_low - total_high > 0.5:
            level = "偏低"
        elif total_high - total_low > 2.0:
            level = "高估"
        elif total_high - total_low > 0.5:
            level = "偏高"
        else:
            level = "合理"

        summary = "；".join(reasons[:5]) if reasons else "估值处于合理区间"
        return level, summary

    def compute_from_price_history(
        self,
        code: str,
        close_prices: pd.Series,
        pe_series: pd.Series | None = None,
        pb_series: pd.Series | None = None,
        current_pe: float | None = None,
        current_pb: float | None = None,
    ) -> ValuationResult:
        """Convenience method: compute with historical price/financial data.

        Args:
            close_prices: Daily close prices (index = date)
            pe_series: Daily PE values (same index)
            pb_series: Daily PB values (same index)
            current_pe: Current PE (if not at end of series)
            current_pb: Current PB
        """
        return self.compute(
            code=code,
            current_pe=current_pe or (float(pe_series.iloc[-1]) if pe_series is not None and len(pe_series) > 0 else None),
            current_pb=current_pb or (float(pb_series.iloc[-1]) if pb_series is not None and len(pb_series) > 0 else None),
            pe_history=pe_series,
            pb_history=pb_series,
        )
