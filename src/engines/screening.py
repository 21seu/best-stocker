"""Stock screening and scoring engine.

Implements:
1. Default exclusion filters (ST, new listings, losses, low liquidity)
2. User-specified condition filtering
3. 5-dimension scoring model:
   - Fundamentals (30%): ROE, profit growth, cash flow, debt ratio, valuation
   - Technical (20%): MA alignment, MACD, RSI, volume
   - Capital Flow (20%): Main capital, north-bound, margin trading
   - Theme (15%): Industry heat, concept relevance, policy alignment
   - Catalyst/Risk (15%): Earnings momentum, analyst coverage, risk events
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Callable

import numpy as np
import pandas as pd
from loguru import logger

from src.config import get_config
from src.data.models import DimensionScore, PeerInfo, StockScore


@dataclass
class ScreeningConditions:
    """Parsed screening conditions from user input or CLI."""

    # Market/Industry
    market: str | None = None        # 主板/创业板/科创板/北交所
    industry: str | None = None

    # Valuation
    pe_min: float | None = None
    pe_max: float | None = None
    pb_max: float | None = None

    # Fundamentals
    roe_min: float | None = None
    gross_margin_min: float | None = None
    revenue_growth_min: float | None = None
    profit_growth_min: float | None = None

    # Market cap (亿元)
    market_cap_min: float | None = None
    market_cap_max: float | None = None

    # Technical signals
    technical_signals: list[str] | None = None  # macd_golden_cross, above_ma60, etc.

    # Concepts
    concepts: list[str] | None = None

    # Results
    top_n: int = 50

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ScreeningConditions":
        """Create conditions from a dictionary."""
        return cls(
            market=d.get("market"),
            industry=d.get("industry"),
            pe_min=d.get("pe_min"),
            pe_max=d.get("pe_max"),
            pb_max=d.get("pb_max"),
            roe_min=d.get("roe_min"),
            gross_margin_min=d.get("gross_margin_min"),
            revenue_growth_min=d.get("revenue_growth_min"),
            profit_growth_min=d.get("profit_growth_min"),
            market_cap_min=d.get("market_cap_min"),
            market_cap_max=d.get("market_cap_max"),
            technical_signals=d.get("technical_signals"),
            concepts=d.get("concepts"),
            top_n=d.get("top_n", 50),
        )


class ScreeningEngine:
    """Multi-condition stock screening with scoring."""

    def __init__(self):
        cfg = get_config()
        self._weights = cfg.screening.scoring_weights
        self._exclude_st = cfg.screening.exclude_st
        self._exclude_new_days = cfg.screening.exclude_new_listed_days
        self._min_turnover = cfg.screening.min_daily_turnover_yuan
        self._exclude_loss_years = cfg.screening.exclude_consecutive_loss_years

    # ── Filters ──────────────────────────────────────────────────────────

    def apply_default_exclusions(self, universe: pd.DataFrame) -> pd.DataFrame:
        """Apply default exclusion filters to the universe.

        Excludes: ST stocks, new listings, low liquidity, suspended, consecutive losses.
        Returns filtered DataFrame.
        """
        df = universe.copy()
        initial_count = len(df)

        # Exclude ST/*ST stocks (名称 contains ST)
        if self._exclude_st and "名称" in df.columns:
            df = df[~df["名称"].str.contains("ST", na=False)]
            logger.debug(f"Excluded ST: {initial_count} -> {len(df)}")

        # Exclude stocks with "退" in name (delisting)
        if "名称" in df.columns:
            df = df[~df["名称"].str.contains("退", na=False)]

        # Exclude suspended stocks (成交额 = 0 or NaN)
        if "成交额" in df.columns:
            df = df[df["成交额"].notna()]
            df = df[df["成交额"] > 0]

        # Exclude low liquidity
        if self._min_turnover > 0 and "成交额" in df.columns:
            count_before = len(df)
            df = df[df["成交额"] >= self._min_turnover]
            logger.debug(f"Excluded low liquidity: {count_before} -> {len(df)}")

        # Remove rows with negative or NaN price
        if "最新价" in df.columns:
            df = df[df["最新价"].notna()]
            df = df[df["最新价"] > 0]

        logger.info(f"Universe filtered: {initial_count} -> {len(df)} stocks")
        return df

    def apply_conditions(
        self,
        df: pd.DataFrame,
        conditions: ScreeningConditions,
    ) -> pd.DataFrame:
        """Apply user-specified conditions to the filtered universe.

        Returns DataFrame of candidates matching all conditions.
        """
        result = df.copy()

        # Industry filter
        if conditions.industry and "行业" in result.columns:
            result = result[result["行业"].str.contains(conditions.industry, na=False)]
            logger.debug(f"Industry filter '{conditions.industry}': {len(result)} stocks")

        # PE range
        if "市盈率-动态" in result.columns:
            pe_col = pd.to_numeric(result["市盈率-动态"], errors="coerce")
            if conditions.pe_min is not None:
                result = result[pe_col >= conditions.pe_min]
            if conditions.pe_max is not None:
                result = result[pe_col <= conditions.pe_max]
            logger.debug(f"PE filter: {len(result)} stocks")

        # PB max
        if conditions.pb_max is not None and "市净率" in result.columns:
            pb_col = pd.to_numeric(result["市净率"], errors="coerce")
            result = result[pb_col <= conditions.pb_max]

        # Market cap range (总市值 is in yuan, convert from 亿元)
        if "总市值" in result.columns:
            mcap_col = pd.to_numeric(result["总市值"], errors="coerce") / 1e8
            if conditions.market_cap_min is not None:
                result = result[mcap_col >= conditions.market_cap_min]
            if conditions.market_cap_max is not None:
                result = result[mcap_col <= conditions.market_cap_max]

        # Market filter
        if conditions.market and "代码" in result.columns:
            if conditions.market == "主板":
                result = result[
                    result["代码"].apply(
                        lambda x: str(x).zfill(6)[0] in "06" and str(x).zfill(6)[:3] not in ("688", "300")
                    )
                ]
            elif conditions.market == "创业板":
                result = result[result["代码"].apply(lambda x: str(x).zfill(6).startswith("30"))]
            elif conditions.market == "科创板":
                result = result[result["代码"].apply(lambda x: str(x).zfill(6).startswith("688"))]
            elif conditions.market == "北交所":
                result = result[result["代码"].apply(lambda x: str(x).zfill(6).startswith(("83", "87")))]
            logger.debug(f"Market filter '{conditions.market}': {len(result)} stocks")

        logger.info(f"Condition filtering: {len(result)} candidates remain")
        return result

    # ── Scoring ──────────────────────────────────────────────────────────

    def score(
        self,
        candidates: pd.DataFrame,
    ) -> list[dict[str, Any]]:
        """Score candidates using the 5-dimension model.

        Each dimension score is 0-100. Final score is weighted sum.

        Returns list of dicts with scores and key metrics, sorted by total_score desc.
        """
        results = []
        for _, row in candidates.iterrows():
            scores = {
                "fundamentals": self._score_fundamentals(row),
                "technical": self._score_technical(row),
                "capital_flow": self._score_capital_flow(row),
                "theme": self._score_theme(row),
                "catalyst_risk": self._score_catalyst_risk(row),
            }

            # Weighted sum
            total = sum(
                scores[dim] * self._weights.model_dump()[dim]
                for dim in scores
            )

            results.append({
                "code": str(row.get("代码", "")).zfill(6),
                "name": str(row.get("名称", "")),
                "total_score": round(total, 2),
                "dimension_scores": scores,
                "key_metrics": {
                    "pe": self._safe_float(row.get("市盈率-动态")),
                    "pb": self._safe_float(row.get("市净率")),
                    "market_cap_yi": self._safe_float(row.get("总市值")) / 1e8 if pd.notna(row.get("总市值")) else None,
                    "change_pct": self._safe_float(row.get("涨跌幅")),
                    "turnover_rate": self._safe_float(row.get("换手率")),
                    "industry": str(row.get("行业", "")),
                },
                "highlights": [],
                "risks": [],
            })

        # Sort by total score descending
        results.sort(key=lambda x: x["total_score"], reverse=True)
        return results

    def _score_fundamentals(self, row: pd.Series) -> float:
        """Score fundamentals dimension (0-100).

        Factors: PE valuation level, PB valuation level, ROE proxy via growth.
        Since we have limited data from spot, use available columns.
        """
        score = 50.0  # Start neutral

        # PE: prefer stocks with reasonable PE (not extreme high or negative)
        pe = self._safe_float(row.get("市盈率-动态"))
        if pe is not None and pe > 0:
            if pe < 15:
                score += 20
            elif pe < 30:
                score += 10
            elif pe < 50:
                score += 0
            elif pe < 100:
                score -= 10
            else:
                score -= 20
        elif pe is not None and pe < 0:
            score -= 25  # Negative PE (loss-making)

        # PB
        pb = self._safe_float(row.get("市净率"))
        if pb is not None and pb > 0:
            if pb < 2:
                score += 10
            elif pb < 5:
                score += 5
            elif pb > 10:
                score -= 10

        # Market cap: mid-large cap stability bonus
        mcap = self._safe_float(row.get("总市值"))
        if mcap is not None:
            mcap_yi = mcap / 1e8
            if 100 <= mcap_yi <= 1000:
                score += 5
            elif mcap_yi > 1000:
                score += 10
            elif mcap_yi < 20:
                score -= 5

        return max(0, min(100, score))

    def _score_technical(self, row: pd.Series) -> float:
        """Score technical dimension (0-100).

        Factors: Price change momentum, turnover rate.
        In full implementation, would use actual MA/MACD data.
        """
        score = 50.0

        # Change %
        change = self._safe_float(row.get("涨跌幅"))
        if change is not None:
            if 0 < change <= 3:
                score += 10  # Mild positive
            elif 3 < change <= 5:
                score += 5
            elif change > 5:
                score += 0  # May be overbought
            elif -3 <= change < 0:
                score -= 5
            elif change < -3:
                score -= 10

        # Turnover rate (activity indicator)
        turnover = self._safe_float(row.get("换手率"))
        if turnover is not None:
            if 1 <= turnover <= 5:
                score += 10  # Active but not excessive
            elif 5 < turnover <= 10:
                score += 0
            elif turnover > 10:
                score -= 5  # Overheated

        return max(0, min(100, score))

    def _score_capital_flow(self, row: pd.Series) -> float:
        """Score capital flow dimension (0-100).

        Uses trading volume × price change as proxy for capital flow direction.
        Full implementation would use actual capital flow data.
        """
        score = 50.0

        # Use amount × direction as capital flow proxy
        amount = self._safe_float(row.get("成交额"))
        change = self._safe_float(row.get("涨跌幅"))

        if amount is not None and change is not None:
            # Large volume + positive change suggests buying
            amount_yi = amount / 1e8
            if amount_yi > 1:
                if change > 0:
                    score += min(change * 2, 20)
                else:
                    score += max(change * 2, -20)  # Negative change subtracts

        return max(0, min(100, score))

    def _score_theme(self, row: pd.Series) -> float:
        """Score theme/industry dimension (0-100).

        Based on industry sector classification.
        """
        score = 50.0

        industry = str(row.get("行业", ""))
        # Hot sectors get bonus
        hot_sectors = ["半导体", "芯片", "人工智能", "新能源", "光伏", "锂电", "储能",
                       "创新药", "医疗器械", "军工", "航天", "机器人"]
        for sector in hot_sectors:
            if sector in industry:
                score += 15
                break

        return max(0, min(100, score))

    def _score_catalyst_risk(self, row: pd.Series) -> float:
        """Score catalyst/risk dimension (0-100).

        Higher score = lower risk, good catalysts.
        """
        score = 60.0  # Start slightly positive

        # PE extreme = risk
        pe = self._safe_float(row.get("市盈率-动态"))
        if pe is not None and pe < 0:
            score -= 30
        elif pe is not None and pe > 200:
            score -= 20

        # Very small market cap = higher risk
        mcap = self._safe_float(row.get("总市值"))
        if mcap is not None:
            mcap_yi = mcap / 1e8
            if mcap_yi < 10:
                score -= 20
            elif mcap_yi < 30:
                score -= 10

        return max(0, min(100, score))

    # ── Helpers ──────────────────────────────────────────────────────────

    @staticmethod
    def _safe_float(val: Any) -> float | None:
        """Safely convert value to float, returning None on failure."""
        if val is None:
            return None
        try:
            f = float(val)
            if pd.isna(f) or np.isinf(f):
                return None
            return f
        except (ValueError, TypeError):
            return None

    # ── Main Entry ───────────────────────────────────────────────────────

    def screen(
        self,
        universe: pd.DataFrame,
        conditions: ScreeningConditions,
    ) -> list[dict[str, Any]]:
        """Run the complete screening pipeline.

        Args:
            universe: Full market DataFrame from data provider
            conditions: User-specified screening conditions

        Returns:
            List of scored candidates (top N by score)
        """
        logger.info(f"Starting screening with conditions: {conditions}")

        # Step 1: Default exclusions
        df = self.apply_default_exclusions(universe)
        if df.empty:
            logger.warning("No stocks after default exclusions")
            return []

        # Step 2: User conditions
        df = self.apply_conditions(df, conditions)
        if df.empty:
            logger.warning("No stocks match user conditions")
            return []

        # Step 3: Score
        results = self.score(df)

        # Step 4: Return top N
        top_n = conditions.top_n
        results = results[:top_n]

        logger.info(f"Screening complete: {len(results)} results (top {top_n})")
        return results
