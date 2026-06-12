"""Abstract base class for data providers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class DataProvider(ABC):
    """Abstract interface for stock data providers.

    Each provider (akshare, tushare, custom scraper) implements this interface.
    Providers are ordered by priority in the pipeline — lower priority value = tried first.
    """

    name: str = "base"
    priority: int = 100  # Lower = higher priority in fallback chain

    @abstractmethod
    async def supports(self, data_type: str) -> bool:
        """Check if this provider can fetch the given data type.

        data_type examples:
            - 'profile'       - Stock basic info
            - 'price_daily'   - Daily K-line history
            - 'financials'    - Financial statements
            - 'valuation'     - Real-time valuation metrics
            - 'capital_flow'  - Capital flow data
            - 'news'          - News & announcements
            - 'industry'      - Industry/peer data
            - 'universe'      - Full market stock list
        """
        ...

    @abstractmethod
    async def fetch(self, code: str, data_type: str, **params: Any) -> Any:
        """Fetch data for a stock.

        Args:
            code: 6-digit stock code (normalized)
            data_type: Type of data to fetch
            **params: Additional parameters (e.g., start_date, end_date)

        Returns:
            Data in a format specific to the data_type.
            Should raise DataSourceError or DataUnavailableError on failure.
        """
        ...

    async def fetch_batch(
        self,
        codes: list[str],
        data_type: str,
        **params: Any,
    ) -> dict[str, Any]:
        """Fetch data for multiple stocks. Default: iterate sequentially.

        Providers may override for batch-optimized fetching.
        """
        results: dict[str, Any] = {}
        for code in codes:
            try:
                results[code] = await self.fetch(code, data_type, **params)
            except Exception:
                results[code] = None
        return results

    def __repr__(self) -> str:
        return f"{self.name}(priority={self.priority})"
