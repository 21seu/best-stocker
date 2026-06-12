"""Report builder — assembles data and calculations into structured reports."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from src.data.models import CapitalFlow, StockProfile
from src.data.pipeline import StockDataBundle
from src.engines.fundamentals import FundamentalCalculator, FundamentalIndicators
from src.engines.technical import TechnicalCalculator, TechnicalIndicators
from src.engines.valuation import ValuationCalculator, ValuationResult


@dataclass
class AnalysisReport:
    """Complete 10-dimension analysis report."""

    stock_code: str
    stock_name: str
    generated_at: datetime = field(default_factory=datetime.now)

    # Data
    profile: StockProfile | None = None
    price_bars: list[Any] = field(default_factory=list)
    news_items: list[dict[str, Any]] = field(default_factory=list)
    industry: dict[str, Any] = field(default_factory=dict)
    capital_flow: CapitalFlow | None = None

    # Computed
    fundamentals: FundamentalIndicators | None = None
    technical: TechnicalIndicators | None = None
    valuation: ValuationResult | None = None

    # Assessment
    bull_factors: list[str] = field(default_factory=list)
    bear_factors: list[str] = field(default_factory=list)
    risk_reward_summary: str = ""
    risk_checks: dict[str, str] = field(default_factory=dict)
    roe_assessment: str = ""

    # Metadata
    sources: list[str] = field(default_factory=list)
    data_cutoff: str = ""
    data_quality_warning: str = ""


class ReportBuilder:
    """Build a complete analysis report from a StockDataBundle."""

    def __init__(self):
        self.fundamental_calc = FundamentalCalculator()
        self.technical_calc = TechnicalCalculator()
        self.valuation_calc = ValuationCalculator()

    def build(self, bundle: StockDataBundle) -> AnalysisReport:
        """Build a full analysis report from a data bundle.

        Args:
            bundle: Aggregated data from DataPipeline

        Returns:
            Complete AnalysisReport with all 10 dimensions
        """
        report = AnalysisReport(
            stock_code=bundle.code,
            stock_name=bundle.name or bundle.code,
            profile=bundle.profile,
            price_bars=bundle.price_bars,
            news_items=bundle.news,
            industry=bundle.industry,
            capital_flow=bundle.capital_flow,
            sources=list(bundle.sources.values()),
            data_cutoff=bundle.fetch_time.strftime("%Y-%m-%d %H:%M"),
        )

        # Check data quality
        if not bundle.has_data:
            report.data_quality_warning = "无法获取股票数据，请检查网络连接和股票代码。"
            return report

        # ── Compute Fundamentals ──
        if bundle.financials:
            try:
                report.fundamentals = self.fundamental_calc.compute(
                    income=bundle.financials.income,
                    balance=bundle.financials.balance,
                    cashflow=bundle.financials.cashflow,
                    code=bundle.code,
                )
            except Exception as e:
                report.data_quality_warning = f"基本面计算异常: {e}"

        # ── Compute Technicals ──
        if bundle.price_bars:
            try:
                report.technical = self.technical_calc.compute(
                    price_bars=bundle.price_bars,
                    code=bundle.code,
                )
            except Exception as e:
                pass  # Non-critical

        # ── Compute Valuation ──
        current_pe = None
        current_pb = None
        if bundle.valuation:
            current_pe = bundle.valuation.pe_ttm
            current_pb = bundle.valuation.pb

        industry_pe_median = None
        if bundle.industry:
            peers = bundle.industry.get("peers", [])
            if peers:
                pe_values = [p.pe_ttm for p in peers if p.pe_ttm]
                if pe_values:
                    industry_pe_median = sorted(pe_values)[len(pe_values) // 2]

        try:
            report.valuation = self.valuation_calc.compute(
                code=bundle.code,
                current_pe=current_pe,
                current_pb=current_pb,
                industry_pe_median=industry_pe_median,
            )
        except Exception:
            pass

        # ── Generate Assessment ──

        report.bull_factors = self._generate_bull_factors(report)
        report.bear_factors = self._generate_bear_factors(report)
        report.risk_reward_summary = self._generate_risk_reward(report)
        report.risk_checks = self._generate_risk_checks(report)
        report.roe_assessment = self._assess_roe(report.fundamentals)

        return report

    # ── Assessment Generators ──────────────────────────────────────────────

    def _generate_bull_factors(self, r: AnalysisReport) -> list[str]:
        """Generate bullish factors from computed data."""
        factors: list[str] = []

        # Fundamentals
        if r.fundamentals:
            if r.fundamentals.roe_ttm and r.fundamentals.roe_ttm > 15:
                factors.append(f"ROE {r.fundamentals.roe_ttm:.1f}%，盈利能力优秀")
            if r.fundamentals.gross_margin_ttm and r.fundamentals.gross_margin_ttm > 40:
                factors.append(f"毛利率 {r.fundamentals.gross_margin_ttm:.1f}%，产品竞争力强")
            if r.fundamentals.growth and r.fundamentals.growth.profit_cagr_3y:
                if r.fundamentals.growth.profit_cagr_3y > 20:
                    factors.append(
                        f"3年净利CAGR {r.fundamentals.growth.profit_cagr_3y:.1f}%，高成长性"
                    )
            if r.fundamentals.solvency and r.fundamentals.solvency.debt_to_assets < 40:
                factors.append(
                    f"资产负债率 {r.fundamentals.solvency.debt_to_assets:.1f}%，财务稳健"
                )

        # Technical
        if r.technical:
            if r.technical.trend_direction == "多头排列":
                factors.append("均线多头排列，趋势向好")
            if r.technical.rsi_14 and r.technical.rsi_14 < 30:
                factors.append("RSI进入超卖区域，可能反弹")

        # Valuation
        if r.valuation:
            if r.valuation.valuation_level in ("低估", "偏低"):
                factors.append(f"估值{r.valuation.valuation_level}，安全边际充足")

        # Capital flow
        if r.capital_flow:
            if r.capital_flow.main_net_inflow_5d and r.capital_flow.main_net_inflow_5d > 0:
                factors.append("近5日主力资金净流入")

        return factors[:5] if factors else ["数据不足，无法生成看多因素"]

    def _generate_bear_factors(self, r: AnalysisReport) -> list[str]:
        """Generate bearish factors from computed data."""
        factors: list[str] = []

        if r.fundamentals:
            if r.fundamentals.roe_ttm is not None and r.fundamentals.roe_ttm < 5:
                factors.append(f"ROE仅 {r.fundamentals.roe_ttm:.1f}%，盈利能力偏弱")
            if r.fundamentals.solvency and r.fundamentals.solvency.debt_to_assets > 70:
                factors.append(
                    f"资产负债率 {r.fundamentals.solvency.debt_to_assets:.1f}%，负债水平高"
                )
            if r.fundamentals.solvency and r.fundamentals.solvency.goodwill_to_equity:
                if r.fundamentals.solvency.goodwill_to_equity > 30:
                    factors.append(
                        f"商誉/净资产 {r.fundamentals.solvency.goodwill_to_equity:.1f}%，减值风险高"
                    )

        if r.technical:
            if r.technical.trend_direction == "空头排列":
                factors.append("均线空头排列，趋势偏弱")
            if r.technical.rsi_14 and r.technical.rsi_14 > 70:
                factors.append("RSI进入超买区域，短期过热")
            if r.technical.max_drawdown_1y and r.technical.max_drawdown_1y < -40:
                factors.append(f"1年最大回撤 {abs(r.technical.max_drawdown_1y):.1f}%，波动剧烈")

        if r.valuation:
            if r.valuation.valuation_level in ("高估", "偏高"):
                factors.append(f"估值{r.valuation.valuation_level}，下行风险较大")

        return factors[:5] if factors else ["数据不足，无法生成看空因素"]

    def _generate_risk_reward(self, r: AnalysisReport) -> str:
        """Generate risk-reward profile summary."""
        bull_count = len([f for f in r.bull_factors if f and "数据不足" not in f])
        bear_count = len([f for f in r.bear_factors if f and "数据不足" not in f])

        if bull_count > bear_count:
            return f"当前看多因素({bull_count}条)多于看空因素({bear_count}条)，风险收益比偏正面。但需警惕黑天鹅事件。"
        elif bear_count > bull_count:
            return f"当前看空因素({bear_count}条)多于看多因素({bull_count}条)，风险收益比偏负面。建议更加审慎。"
        else:
            return "多空因素相对均衡，风险收益中性。需更多信息判断方向。"

    def _generate_risk_checks(self, r: AnalysisReport) -> dict[str, str]:
        """Generate risk checklist."""
        checks: dict[str, str] = {}

        # Financial risk
        if r.fundamentals and r.fundamentals.solvency:
            if r.fundamentals.solvency.goodwill_to_equity and r.fundamentals.solvency.goodwill_to_equity > 30:
                checks["audit"] = "⚠ 商誉占净资产比例较高"
            elif r.fundamentals.solvency.debt_to_assets > 70:
                checks["audit"] = "⚠ 资产负债率较高"
            else:
                checks["audit"] = "✓ 财务指标基本正常"
        else:
            checks["audit"] = "未检查"

        checks["pledge"] = "未获取(需查质押数据)"
        checks["lockup"] = "未获取(需查解禁计划)"
        checks["regulatory"] = "未获取(需查问询/关注/立案)"
        checks["liquidity"] = "未获取"

        return checks

    def _assess_roe(self, fundamentals: FundamentalIndicators | None) -> str:
        """Assess ROE level."""
        if not fundamentals or fundamentals.roe_ttm is None:
            return "未获取"
        roe = fundamentals.roe_ttm
        if roe > 20:
            return "优秀 (>20%)"
        elif roe > 15:
            return "良好 (15-20%)"
        elif roe > 10:
            return "一般 (10-15%)"
        elif roe > 5:
            return "偏低 (5-10%)"
        else:
            return "很差 (<5%)"
