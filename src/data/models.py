"""Pydantic data models for all entities in the system.

These models define the shape of data flowing through the system,
from raw provider output to computed results.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field


# ── Stock Profile ────────────────────────────────────────────────────────────

class StockProfile(BaseModel):
    """Basic stock information."""
    code: str = Field(description="6-digit stock code")
    name: str = Field(description="Stock name in Chinese")
    exchange: str = Field(description="Exchange: 上海/深圳/北京")
    market_segment: str = Field(description="Market segment: 主板/科创板/创业板/北交所")
    listing_date: date | None = Field(default=None, description="IPO date")
    total_market_cap: float | None = Field(default=None, description="Total market cap (亿元)")
    circulating_market_cap: float | None = Field(default=None, description="Circulating market cap (亿元)")
    industry_sw_l1: str | None = Field(default=None, description="申万一级行业")
    industry_sw_l2: str | None = Field(default=None, description="申万二级行业")
    main_business: str | None = Field(default=None, description="Main business description")
    actual_controller: str | None = Field(default=None, description="Actual controller name")


# ── Price Data ───────────────────────────────────────────────────────────────

class PriceBar(BaseModel):
    """Single price bar (daily K-line)."""
    date: date
    open: float
    high: float
    low: float
    close: float
    volume: float           # Shares traded
    amount: float            # Turnover in yuan
    turnover_rate: float | None = None   # Turnover rate (%)
    change_pct: float | None = None      # Daily change (%)


# ── Financial Data ───────────────────────────────────────────────────────────

class IncomeStatement(BaseModel):
    """Key income statement items."""
    period: str              # e.g. "2024Q3", "2023"
    revenue: float           # 营业收入 (亿元)
    operating_cost: float    # 营业成本 (亿元)
    operating_profit: float  # 营业利润 (亿元)
    net_profit: float        # 归母净利润 (亿元)
    net_profit_deducted: float  # 扣非净利润 (亿元)
    gross_margin: float | None = None     # 毛利率 (%)
    net_margin: float | None = None       # 净利率 (%)
    eps: float | None = None              # 每股收益
    revenue_yoy: float | None = None      # 营收同比增速 (%)
    profit_yoy: float | None = None       # 净利同比增速 (%)


class BalanceSheet(BaseModel):
    """Key balance sheet items."""
    period: str
    total_assets: float          # 总资产 (亿元)
    total_liabilities: float     # 总负债 (亿元)
    current_assets: float        # 流动资产 (亿元)
    current_liabilities: float   # 流动负债 (亿元)
    interest_bearing_debt: float | None = None  # 有息负债 (亿元)
    goodwill: float | None = None               # 商誉 (亿元)
    equity: float                               # 归母权益 (亿元)


class CashFlowStatement(BaseModel):
    """Key cash flow items."""
    period: str
    operating_cf: float      # 经营活动现金流净额 (亿元)
    investing_cf: float      # 投资活动现金流净额 (亿元)
    financing_cf: float      # 筹资活动现金流净额 (亿元)
    free_cash_flow: float | None = None  # 自由现金流 (亿元)
    capex: float | None = None           # 资本支出 (亿元)


class FinancialBundle(BaseModel):
    """Complete financial data for one stock."""
    code: str
    income: list[IncomeStatement] = Field(default_factory=list)
    balance: list[BalanceSheet] = Field(default_factory=list)
    cashflow: list[CashFlowStatement] = Field(default_factory=list)
    fetch_time: datetime = Field(default_factory=datetime.now)


# ── Valuation Data ───────────────────────────────────────────────────────────

class ValuationMetrics(BaseModel):
    """Valuation indicators."""
    pe_ttm: float | None = None
    pe_forward: float | None = None
    pb: float | None = None
    ps_ttm: float | None = None
    ev_ebitda: float | None = None
    dividend_yield: float | None = None     # 股息率 (%)
    dividend_payout: float | None = None    # 股利支付率 (%)
    pe_percentile_3y: float | None = None   # 3年PE分位 (%)
    pe_percentile_5y: float | None = None   # 5年PE分位 (%)
    pb_percentile_3y: float | None = None
    pb_percentile_5y: float | None = None
    peg: float | None = None                # PEG ratio


# ── Capital Flow ─────────────────────────────────────────────────────────────

class CapitalFlow(BaseModel):
    """Capital flow data for a stock."""
    code: str
    date: date
    main_net_inflow: float | None = None       # 主力净流入 (亿元)
    main_net_inflow_5d: float | None = None    # 5日主力净流入 (亿元)
    main_net_inflow_20d: float | None = None   # 20日主力净流入 (亿元)
    north_bound_holding: float | None = None   # 北向持股占比 (%)
    north_bound_change: float | None = None    # 北向持仓变化 (%)
    margin_balance: float | None = None        # 融资余额 (亿元)
    short_balance: float | None = None         # 融券余额 (亿元)


# ── News & Announcements ─────────────────────────────────────────────────────

class NewsItem(BaseModel):
    """A news or announcement item."""
    code: str
    title: str
    summary: str = ""
    url: str = ""
    source: str = ""              # 公告/新闻/研报
    published_at: datetime | None = None
    sentiment: str = ""           # 利多/利空/中性/待验证
    importance: int = 1           # 1-5 stars
    news_type: str = ""           # 财报/公告/行业/研报/资金/政策
    tags: list[str] = Field(default_factory=list)


# ── Shareholder Data ─────────────────────────────────────────────────────────

class ShareholderInfo(BaseModel):
    """Top 10 shareholder information."""
    code: str
    period: str                  # Reporting period
    rank: int                    # 1-10
    name: str                    # Shareholder name
    holding_shares: float        # Shares held (万股)
    holding_pct: float           # Holding percentage (%)
    change: str = ""             # Change direction (增持/减持/不变/新进)
    shareholder_type: str = ""   # 机构/个人/政府/外资


# ── Industry & Peer ──────────────────────────────────────────────────────────

class PeerInfo(BaseModel):
    """Peer company basic information for comparison."""
    code: str
    name: str
    pe_ttm: float | None = None
    pb: float | None = None
    roe: float | None = None
    revenue_growth: float | None = None
    market_cap: float | None = None


# ── Scoring ──────────────────────────────────────────────────────────────────

class DimensionScore(BaseModel):
    """Score for one dimension."""
    dimension: str              # fundamentals/technical/capital_flow/theme/catalyst_risk
    score: float                # 0-100
    weight: float               # Weight used
    weighted_score: float       # score * weight
    key_factors: list[str] = Field(default_factory=list)  # Factors contributing to score


class StockScore(BaseModel):
    """Complete scoring result for a stock."""
    code: str
    name: str
    total_score: float
    dimensions: list[DimensionScore] = Field(default_factory=list)
    key_metrics: dict[str, Any] = Field(default_factory=dict)
    highlights: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
