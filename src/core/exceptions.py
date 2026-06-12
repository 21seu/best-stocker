"""Domain-specific exceptions for best-stocker."""

from __future__ import annotations


class BestStockerError(Exception):
    """Base exception for best-stocker."""


# ── Data exceptions ──────────────────────────────────────────────────────────

class DataUnavailableError(BestStockerError):
    """Raised when required data cannot be fetched from any source."""

    def __init__(self, data_type: str, code: str | None = None, reason: str = ""):
        self.data_type = data_type
        self.code = code
        self.reason = reason
        msg = f"无法获取{data_type}数据"
        if code:
            msg += f" (股票: {code})"
        if reason:
            msg += f": {reason}"
        super().__init__(msg)


class DataSourceError(BestStockerError):
    """Raised when a specific data source fails."""

    def __init__(self, source: str, detail: str = ""):
        self.source = source
        msg = f"数据源 '{source}' 出错"
        if detail:
            msg += f": {detail}"
        super().__init__(msg)


class RateLimitError(DataSourceError):
    """Raised when rate limit is exceeded."""

    def __init__(self, source: str, retry_after: float = 0):
        self.retry_after = retry_after
        super().__init__(source, f"请求频率超限，需等待 {retry_after:.0f}s")


# ── Refusal exceptions ───────────────────────────────────────────────────────

class RefusalError(BestStockerError):
    """Raised when a user request is refused by safety rules."""

    def __init__(self, reason: str, rule_id: str = ""):
        self.reason = reason
        self.rule_id = rule_id
        super().__init__(reason)


# ── Validation exceptions ────────────────────────────────────────────────────

class InvalidStockCodeError(BestStockerError):
    """Raised when a stock code is invalid."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(f"无效的股票代码: {code}")


class CalculationError(BestStockerError):
    """Raised when a financial/technical calculation fails."""

    def __init__(self, indicator: str, detail: str = ""):
        self.indicator = indicator
        msg = f"计算指标 '{indicator}' 失败"
        if detail:
            msg += f": {detail}"
        super().__init__(msg)


class InsufficientDataError(CalculationError):
    """Raised when there is insufficient data for a calculation."""

    def __init__(self, indicator: str, required: int, available: int):
        super().__init__(
            indicator,
            f"数据不足：需要 {required} 条记录，实际只有 {available} 条",
        )
