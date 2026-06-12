"""Data pipeline orchestrator.

Coordinates data fetching across multiple providers with caching,
fallback chains, and rate limiting. Returns aggregated StockDataBundle
objects consumed by analysis modules.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any, AsyncIterator

import pandas as pd
from loguru import logger

from src.config import get_config
from src.data.models import (
    CapitalFlow,
    FinancialBundle,
    NewsItem,
    PeerInfo,
    PriceBar,
    StockProfile,
    ValuationMetrics,
)
from src.data.providers.akshare_provider import AkshareProvider
from src.data.providers.base import DataProvider
from src.data.symbols import is_valid_a_share, normalize_code
from src.core.exceptions import DataUnavailableError


class StockDataBundle:
    """Aggregated data for one stock from all sources."""

    def __init__(self, code: str):
        self.code = normalize_code(code)
        self.name: str = ""
        self.profile: StockProfile | None = None
        self.price_bars: list[PriceBar] = []
        self.realtime: dict[str, Any] = {}
        self.financials: FinancialBundle | None = None
        self.valuation: ValuationMetrics | None = None
        self.capital_flow: CapitalFlow | None = None
        self.news: list[dict[str, Any]] = []
        self.industry: dict[str, Any] = {}
        self.fetch_time: datetime = datetime.now()
        self.sources: dict[str, str] = {}  # data_type → provider name
        self.errors: dict[str, str] = {}   # data_type → error message

    @property
    def price_df(self) -> pd.DataFrame:
        """Convert price bars to pandas DataFrame."""
        if not self.price_bars:
            return pd.DataFrame()
        return pd.DataFrame([b.model_dump() for b in self.price_bars]).set_index("date")

    @property
    def has_data(self) -> bool:
        """Whether any data was successfully fetched."""
        return self.profile is not None or len(self.price_bars) > 0

    def summary(self) -> str:
        """One-line summary of data availability."""
        parts = []
        if self.profile:
            parts.append("profile✓")
        if self.price_bars:
            parts.append(f"price({len(self.price_bars)}d)✓")
        if self.financials:
            parts.append("financials✓")
        if self.valuation:
            parts.append("valuation✓")
        if self.errors:
            parts.append(f"errors:{len(self.errors)}")
        return f"{self.code} [{', '.join(parts)}]"


class DataPipeline:
    """Orchestrates data fetching with provider fallback and caching.

    Usage:
        pipeline = DataPipeline()
        bundle = await pipeline.fetch_stock_bundle("600519")
    """

    def __init__(self, providers: list[DataProvider] | None = None):
        self._providers: list[DataProvider] = providers or []
        if not self._providers:
            # Default: only akshare (no API key needed)
            self._providers = [AkshareProvider()]

        # Sort by priority
        self._providers.sort(key=lambda p: p.priority)

        # Build capability map: data_type → [providers in priority order]
        self._capability_map: dict[str, list[DataProvider]] = {}

    async def _ensure_capability_map(self) -> None:
        """Build the provider capability map."""
        if self._capability_map:
            return

        for provider in self._providers:
            for data_type in getattr(provider, "SUPPORTED_TYPES", set()):
                if data_type not in self._capability_map:
                    self._capability_map[data_type] = []
                self._capability_map[data_type].append(provider)

    async def fetch_stock_bundle(
        self,
        code: str,
        data_types: set[str] | None = None,
    ) -> StockDataBundle:
        """Fetch all available data for a stock.

        Args:
            code: Stock code (any valid format)
            data_types: Specific data types to fetch (default: all available)

        Returns:
            StockDataBundle with all fetched data
        """
        if not is_valid_a_share(code):
            raise DataUnavailableError("all", code, "Invalid stock code")

        normalized = normalize_code(code)
        bundle = StockDataBundle(normalized)

        await self._ensure_capability_map()

        # Default to all supported types
        if data_types is None:
            data_types = set(self._capability_map.keys())

        # Fetch each data type with fallback
        tasks = []
        for dtype in data_types:
            tasks.append(self._fetch_with_fallback(normalized, dtype))

        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Populate bundle
        for dtype, result in zip(data_types, results):
            if isinstance(result, Exception):
                bundle.errors[dtype] = str(result)
                continue

            if result is None:
                continue

            # Map result to bundle field
            self._populate_bundle(bundle, dtype, result)

        return bundle

    async def _fetch_with_fallback(
        self,
        code: str,
        data_type: str,
    ) -> Any:
        """Try fetching with each capable provider in priority order."""
        providers = self._capability_map.get(data_type, [])

        if not providers:
            return None

        last_error = None
        for provider in providers:
            try:
                result = await provider.fetch(code, data_type)
                if result is not None:
                    return result
            except Exception as e:
                logger.warning(f"Provider {provider.name} failed for {data_type}/{code}: {e}")
                last_error = e
                continue

        if last_error:
            logger.error(f"All providers failed for {data_type}/{code}")
            raise last_error
        return None

    def _populate_bundle(self, bundle: StockDataBundle, dtype: str, result: Any) -> None:
        """Map fetched data to the correct bundle field."""
        if dtype == "profile" and isinstance(result, StockProfile):
            bundle.profile = result
            bundle.name = result.name
            bundle.sources["profile"] = "akshare"
        elif dtype == "price_daily" and isinstance(result, list):
            bundle.price_bars = result
            bundle.sources["price_daily"] = "akshare"
        elif dtype == "price_realtime" and isinstance(result, dict):
            bundle.realtime = result
            bundle.sources["price_realtime"] = "akshare"
            if not bundle.name:
                bundle.name = result.get("name", "")
        elif dtype == "financials" and isinstance(result, FinancialBundle):
            bundle.financials = result
            bundle.sources["financials"] = "akshare"
        elif dtype == "valuation" and isinstance(result, ValuationMetrics):
            bundle.valuation = result
            bundle.sources["valuation"] = "akshare"
        elif dtype == "capital_flow" and isinstance(result, CapitalFlow):
            bundle.capital_flow = result
            bundle.sources["capital_flow"] = "akshare"
        elif dtype == "news" and isinstance(result, list):
            bundle.news = result
            bundle.sources["news"] = "akshare"
        elif dtype == "industry" and isinstance(result, dict):
            bundle.industry = result
            bundle.sources["industry"] = "akshare"

    # ── Market Universe ──────────────────────────────────────────────────────

    async def fetch_market_universe(self) -> pd.DataFrame:
        """Fetch the full A-share market universe with basic metrics.

        Returns a DataFrame with columns: 代码, 名称, 最新价, 涨跌幅,
        市盈率-动态, 市净率, 总市值, 流通市值, 行业, etc.
        """
        await self._ensure_capability_map()

        providers = self._capability_map.get("universe", [])
        for provider in providers:
            try:
                df = await provider.fetch("", "universe")
                if df is not None and not df.empty:
                    return df
            except Exception as e:
                logger.warning(f"Universe fetch from {provider.name} failed: {e}")
                continue

        raise DataUnavailableError("universe", "", "All providers failed")

    # ── Batch Fetching ───────────────────────────────────────────────────────

    async def fetch_batch(
        self,
        codes: list[str],
        data_types: set[str] | None = None,
        concurrency: int = 5,
    ) -> AsyncIterator[StockDataBundle]:
        """Fetch data for multiple stocks concurrently.

        Args:
            codes: List of stock codes
            data_types: Data types to fetch per stock
            concurrency: Max concurrent fetches
        """
        semaphore = asyncio.Semaphore(concurrency)

        async def fetch_one(code: str) -> StockDataBundle:
            async with semaphore:
                try:
                    return await self.fetch_stock_bundle(code, data_types)
                except Exception as e:
                    logger.error(f"Failed to fetch bundle for {code}: {e}")
                    bundle = StockDataBundle(code)
                    bundle.errors["_fetch"] = str(e)
                    return bundle

        tasks = [fetch_one(c) for c in codes]
        for coro in asyncio.as_completed(tasks):
            bundle = await coro
            yield bundle
