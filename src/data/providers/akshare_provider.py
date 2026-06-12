"""akshare data provider.

Wraps akshare functions for A-share stock data. akshare is the primary data source
and provides free access to data from 东方财富, 同花顺, 新浪财经, etc.

Data types supported:
- profile: Stock basic info
- price_daily: Daily K-line history
- price_realtime: Real-time price quote
- financials: Financial statements (income, balance, cash flow)
- valuation: PE/PB/PS metrics
- capital_flow: Main capital flow, north-bound, margin trading
- news: Stock news and announcements
- industry: Industry classification and peer comparison
- universe: Full A-share stock list
"""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta
from typing import Any

import akshare as ak
import pandas as pd
from loguru import logger

from src.data.cache import get_cache
from src.data.models import (
    BalanceSheet,
    CapitalFlow,
    CashFlowStatement,
    FinancialBundle,
    IncomeStatement,
    PeerInfo,
    PriceBar,
    StockProfile,
    ValuationMetrics,
)
from src.data.providers.base import DataProvider
from src.data.symbols import (
    detect_exchange,
    get_market_segment,
    normalize_code,
    to_akshare_code,
)
from src.core.exceptions import DataSourceError, DataUnavailableError


class AkshareProvider(DataProvider):
    """Data provider using the akshare library."""

    name = "akshare"
    priority = 0  # Primary source

    # ── Capability Map ───────────────────────────────────────────────────────

    SUPPORTED_TYPES = {
        "profile",
        "price_daily",
        "price_realtime",
        "financials",
        "valuation",
        "capital_flow",
        "news",
        "industry",
        "universe",
    }

    async def supports(self, data_type: str) -> bool:
        return data_type in self.SUPPORTED_TYPES

    # ── Main fetch dispatcher ────────────────────────────────────────────────

    async def fetch(self, code: str, data_type: str, **params: Any) -> Any:
        """Dispatch to the appropriate fetch method."""
        normalized = normalize_code(code)

        # Check cache first
        cache = get_cache()
        if cache.enabled:
            cached = cache.get(data_type, normalized, *params.values())
            if cached is not None:
                logger.debug(f"Cache hit: {data_type} for {normalized}")
                return cached

        # Fetch
        try:
            method = getattr(self, f"_fetch_{data_type}")
            result = await asyncio.to_thread(method, normalized, **params)
        except AttributeError:
            raise DataUnavailableError(data_type, normalized, f"Unsupported type: {data_type}")
        except Exception as e:
            raise DataSourceError(self.name, str(e))

        # Cache result (async-compatible: wrap in thread)
        if cache.enabled and result is not None:
            await asyncio.to_thread(cache.set, data_type, normalized, *params.values(), value=result)

        return result

    # ── Profile ──────────────────────────────────────────────────────────────

    def _fetch_profile(self, code: str, **kwargs) -> StockProfile:
        """Fetch basic stock profile."""
        try:
            # Use akshare's stock individual info
            info_df = ak.stock_individual_info_em(symbol=code)
            if info_df is None or info_df.empty:
                raise DataUnavailableError("profile", code, "No data returned")

            info_dict = dict(zip(info_df["item"], info_df["value"]))

            return StockProfile(
                code=code,
                name=info_dict.get("股票简称", ""),
                exchange="上海" if detect_exchange(code) == "sh" else "深圳",
                market_segment=get_market_segment(code),
                total_market_cap=float(info_dict.get("总市值", 0)) / 1e8 if info_dict.get("总市值") else None,
                circulating_market_cap=float(info_dict.get("流通市值", 0)) / 1e8 if info_dict.get("流通市值") else None,
                industry_sw_l1=info_dict.get("行业", ""),
                main_business=info_dict.get("主营业务", ""),
            )
        except Exception as e:
            if isinstance(e, DataUnavailableError):
                raise
            raise DataSourceError(self.name, f"Failed to fetch profile for {code}: {e}")

    # ── Price Data ───────────────────────────────────────────────────────────

    def _fetch_price_daily(
        self,
        code: str,
        start_date: str | None = None,
        end_date: str | None = None,
        **kwargs,
    ) -> list[PriceBar]:
        """Fetch daily K-line history."""
        akshare_code = to_akshare_code(code)

        # Default: 1 year of data
        if start_date is None:
            start_date = (date.today() - timedelta(days=365)).strftime("%Y%m%d")
        if end_date is None:
            end_date = date.today().strftime("%Y%m%d")

        try:
            df = ak.stock_zh_a_hist(
                symbol=code,
                period="daily",
                start_date=start_date,
                end_date=end_date,
                adjust="qfq",  # 前复权
            )
        except Exception:
            # Fallback: try akshare format
            df = ak.stock_zh_a_hist(
                symbol=code,
                period="daily",
                start_date=start_date,
                end_date=end_date,
                adjust="qfq",
            )

        if df is None or df.empty:
            raise DataUnavailableError("price_daily", code, "No price data")

        bars = []
        for _, row in df.iterrows():
            bars.append(PriceBar(
                date=pd.Timestamp(row["日期"]).date(),
                open=float(row["开盘"]),
                high=float(row["最高"]),
                low=float(row["最低"]),
                close=float(row["收盘"]),
                volume=float(row["成交量"]),
                amount=float(row["成交额"]),
                turnover_rate=float(row.get("换手率", 0)) if pd.notna(row.get("换手率")) else None,
                change_pct=float(row.get("涨跌幅", 0)) if pd.notna(row.get("涨跌幅")) else None,
            ))
        return bars

    def _fetch_price_realtime(self, code: str, **kwargs) -> dict[str, Any]:
        """Fetch real-time price quote."""
        try:
            df = ak.stock_zh_a_spot_em()
            row = df[df["代码"] == code]
            if row.empty:
                raise DataUnavailableError("price_realtime", code, "Not found in spot data")

            r = row.iloc[0]
            return {
                "code": code,
                "name": r["名称"],
                "price": float(r["最新价"]),
                "change_pct": float(r["涨跌幅"]),
                "change_amount": float(r["涨跌额"]),
                "volume": float(r["成交量"]),
                "amount": float(r["成交额"]),
                "turnover_rate": float(r.get("换手率", 0)),
                "high": float(r["最高"]),
                "low": float(r["最低"]),
                "open": float(r["今开"]),
                "prev_close": float(r["昨收"]),
                "pe_ttm": float(r.get("市盈率-动态", 0)) if pd.notna(r.get("市盈率-动态")) else None,
                "total_market_cap": float(r.get("总市值", 0)),
                "circulating_market_cap": float(r.get("流通市值", 0)),
                "timestamp": datetime.now(),
            }
        except Exception as e:
            if isinstance(e, DataUnavailableError):
                raise
            raise DataSourceError(self.name, f"Failed to fetch realtime price: {e}")

    # ── Financial Statements ─────────────────────────────────────────────────

    def _fetch_financials(self, code: str, **kwargs) -> FinancialBundle:
        """Fetch financial statements: income, balance sheet, cash flow."""
        bundle = FinancialBundle(code=code, fetch_time=datetime.now())

        try:
            # Income statement
            income_df = ak.stock_financial_abstract_ths(symbol=code, indicator="按报告期")
            if income_df is not None and not income_df.empty:
                bundle.income = self._parse_income(income_df)

            # Balance sheet
            balance_df = ak.stock_financial_abstract_ths(symbol=code, indicator="按报告期")
            if balance_df is not None and not balance_df.empty:
                bundle.balance = self._parse_balance(balance_df)

            # Cash flow
            cashflow_df = ak.stock_financial_cash_flow_ths(symbol=code, indicator="按报告期")
            if cashflow_df is not None and not cashflow_df.empty:
                bundle.cashflow = self._parse_cashflow(cashflow_df)

        except Exception as e:
            logger.warning(f"Partial financial data for {code}: {e}")

        return bundle

    def _parse_income(self, df: pd.DataFrame) -> list[IncomeStatement]:
        """Parse income statement from akshare output."""
        statements = []
        # Try to transpose if dates are columns
        if df is not None and not df.empty:
            for _, row in df.iterrows():
                try:
                    statements.append(IncomeStatement(
                        period=str(row.get("报告期", "")),
                        revenue=float(row.get("营业总收入", 0)) / 1e8,
                        operating_cost=float(row.get("营业总成本", 0)) / 1e8,
                        operating_profit=float(row.get("营业利润", 0)) / 1e8,
                        net_profit=float(row.get("净利润", 0)) / 1e8,
                        net_profit_deducted=float(row.get("扣非净利润", 0)) / 1e8,
                        eps=float(row.get("基本每股收益", 0)) if pd.notna(row.get("基本每股收益")) else None,
                    ))
                except (ValueError, KeyError):
                    continue
        return statements

    def _parse_balance(self, df: pd.DataFrame) -> list[BalanceSheet]:
        """Parse balance sheet from akshare output."""
        statements = []
        if df is not None and not df.empty:
            for _, row in df.iterrows():
                try:
                    statements.append(BalanceSheet(
                        period=str(row.get("报告期", "")),
                        total_assets=float(row.get("资产总计", 0)) / 1e8,
                        total_liabilities=float(row.get("负债合计", 0)) / 1e8,
                        current_assets=float(row.get("流动资产合计", 0)) / 1e8,
                        current_liabilities=float(row.get("流动负债合计", 0)) / 1e8,
                        goodwill=float(row.get("商誉", 0)) / 1e8 if pd.notna(row.get("商誉")) else None,
                        equity=float(row.get("归属母公司股东权益合计", 0)) / 1e8,
                    ))
                except (ValueError, KeyError):
                    continue
        return statements

    def _parse_cashflow(self, df: pd.DataFrame) -> list[CashFlowStatement]:
        """Parse cash flow statement from akshare output."""
        statements = []
        if df is not None and not df.empty:
            for _, row in df.iterrows():
                try:
                    operating_cf = float(row.get("经营活动产生的现金流量净额", 0)) / 1e8
                    investing_cf = float(row.get("投资活动产生的现金流量净额", 0)) / 1e8
                    capex = float(row.get("购建固定资产、无形资产和其他长期资产支付的现金", 0)) / 1e8
                    fcf = operating_cf + capex if capex else None

                    statements.append(CashFlowStatement(
                        period=str(row.get("报告期", "")),
                        operating_cf=operating_cf,
                        investing_cf=investing_cf,
                        financing_cf=float(row.get("筹资活动产生的现金流量净额", 0)) / 1e8,
                        capex=capex if capex else None,
                        free_cash_flow=fcf,
                    ))
                except (ValueError, KeyError):
                    continue
        return statements

    # ── Valuation ────────────────────────────────────────────────────────────

    def _fetch_valuation(self, code: str, **kwargs) -> ValuationMetrics:
        """Fetch valuation metrics."""
        try:
            # Use akshare's stock info
            df = ak.stock_zh_a_spot_em()
            row = df[df["代码"] == code]

            if row.empty:
                return ValuationMetrics()

            r = row.iloc[0]
            return ValuationMetrics(
                pe_ttm=float(r["市盈率-动态"]) if pd.notna(r.get("市盈率-动态")) else None,
                pb=float(r["市净率"]) if pd.notna(r.get("市净率")) else None,
            )
        except Exception:
            return ValuationMetrics()

    # ── Capital Flow ─────────────────────────────────────────────────────────

    def _fetch_capital_flow(self, code: str, **kwargs) -> CapitalFlow:
        """Fetch capital flow data including north-bound and margin trading."""
        try:
            # Individual stock capital flow (last trading day)
            flow_df = ak.stock_individual_fund_flow(stock=code, market="sh" if detect_exchange(code) == "sh" else "sz")
            if flow_df is None or flow_df.empty:
                return CapitalFlow(code=code, date=date.today())

            latest = flow_df.iloc[-1] if len(flow_df) > 0 else flow_df.iloc[0]

            # Calculate 5-day and 20-day net inflows
            if len(flow_df) >= 5:
                main_5d = flow_df.tail(5)["主力净流入-净额"].sum()
            else:
                main_5d = None

            if len(flow_df) >= 20:
                main_20d = flow_df.tail(20)["主力净流入-净额"].sum()
            else:
                main_20d = None

            return CapitalFlow(
                code=code,
                date=pd.Timestamp(latest["日期"]).date() if "日期" in latest else date.today(),
                main_net_inflow=float(latest.get("主力净流入-净额", 0)) / 1e8 if pd.notna(latest.get("主力净流入-净额")) else None,
                main_net_inflow_5d=float(main_5d) / 1e8 if main_5d else None,
                main_net_inflow_20d=float(main_20d) / 1e8 if main_20d else None,
            )
        except Exception:
            return CapitalFlow(code=code, date=date.today())

    # ── News ─────────────────────────────────────────────────────────────────

    def _fetch_news(self, code: str, **kwargs) -> list[dict[str, Any]]:
        """Fetch stock-related news from akshare."""
        try:
            df = ak.stock_news_em(symbol=code)
            if df is None or df.empty:
                return []

            news_list = []
            for _, row in df.head(30).iterrows():
                news_list.append({
                    "code": code,
                    "title": row.get("标题", ""),
                    "summary": row.get("内容", "")[:200] if row.get("内容") else "",
                    "url": row.get("新闻链接", ""),
                    "source": "东方财富",
                    "published_at": row.get("发布时间", datetime.now()),
                })
            return news_list
        except Exception:
            return []

    # ── Industry ─────────────────────────────────────────────────────────────

    def _fetch_industry(self, code: str, **kwargs) -> dict[str, Any]:
        """Fetch industry classification and peer stocks."""
        try:
            # Get stock industry from spot data
            df = ak.stock_zh_a_spot_em()
            row = df[df["代码"] == code]
            if row.empty:
                return {"industry_l1": "", "industry_l2": "", "peers": []}

            r = row.iloc[0]
            industry = r.get("行业", "")

            # Find peers in the same industry
            peers_df = df[df["行业"] == industry].head(10) if industry else pd.DataFrame()
            peers = []
            for _, p in peers_df.iterrows():
                if p["代码"] != code:
                    peers.append(PeerInfo(
                        code=p["代码"],
                        name=p["名称"],
                        pe_ttm=float(p["市盈率-动态"]) if pd.notna(p.get("市盈率-动态")) else None,
                        pb=float(p["市净率"]) if pd.notna(p.get("市净率")) else None,
                        market_cap=float(p["总市值"]) / 1e8 if pd.notna(p.get("总市值")) else None,
                    ))

            return {
                "industry_l1": industry,
                "industry_l2": "",
                "peers": peers,
            }
        except Exception:
            return {"industry_l1": "", "industry_l2": "", "peers": []}

    # ── Universe ─────────────────────────────────────────────────────────────

    def _fetch_universe(self, **kwargs) -> pd.DataFrame:
        """Fetch the full A-share stock universe with basic metrics."""
        df = ak.stock_zh_a_spot_em()
        logger.info(f"Fetched {len(df)} stocks from akshare universe")
        return df
