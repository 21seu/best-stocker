"""Router dispatches parsed intents to the appropriate module."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from src.core.intents import IntentType, ParsedIntent


@dataclass
class RouteResult:
    """Result of routing an intent to a module."""
    module: str  # "stock_analysis", "screening", "news_monitor", "portfolio"
    action: str
    params: dict[str, Any]
    messages: list[str]   # User-facing messages (warnings, confirmations)


class Router:
    """Dispatch parsed intents to the appropriate business module."""

    # Stock code minimum validation
    VALID_CODE_LENGTH = 6

    def route(self, intent: ParsedIntent) -> RouteResult:
        """Route a parsed intent to its module.

        Args:
            intent: ParsedIntent from IntentRecognizer

        Returns:
            RouteResult with module name, action, and parameters
        """
        if intent.intent == IntentType.STOCK_ANALYSIS:
            return self._route_analysis(intent)
        elif intent.intent == IntentType.SCREENING:
            return self._route_screening(intent)
        elif intent.intent == IntentType.NEWS_MONITOR:
            return self._route_news_monitor(intent)
        elif intent.intent == IntentType.PORTFOLIO:
            return self._route_portfolio(intent)
        else:
            return RouteResult(
                module="unknown",
                action="help",
                params={"raw_input": intent.raw_input},
                messages=["无法识别您的意图，请尝试更明确的表达，或使用 'best-stocker --help' 查看可用命令。"],
            )

    def _route_analysis(self, intent: ParsedIntent) -> RouteResult:
        """Route stock analysis intent."""
        codes = intent.stock_codes

        if not codes and not intent.stock_names:
            return RouteResult(
                module="stock_analysis",
                action="need_input",
                params={},
                messages=["请提供要分析的股票代码（6位数字，如 600519）或股票名称。"],
            )

        return RouteResult(
            module="stock_analysis",
            action="analyze",
            params={"codes": codes, "names": intent.stock_names},
            messages=[f"即将分析 {len(codes)} 只股票"],
        )

    def _route_screening(self, intent: ParsedIntent) -> RouteResult:
        """Route screening intent."""
        conditions = intent.conditions

        if not conditions:
            return RouteResult(
                module="screening",
                action="need_conditions",
                params={},
                messages=["请提供至少一个筛选条件，如: 'ROE>15% PE<20'，或使用 'best-stocker screen --help' 查看参数。"],
            )

        return RouteResult(
            module="screening",
            action="screen",
            params=conditions,
            messages=[f"按条件筛选: {conditions}"],
        )

    def _route_news_monitor(self, intent: ParsedIntent) -> RouteResult:
        """Route news monitoring intent."""
        codes = intent.stock_codes
        action = intent.action or "scan"

        return RouteResult(
            module="news_monitor",
            action=action,
            params={"codes": codes} if codes else {},
            messages=[f"消息监控操作: {action}"],
        )

    def _route_portfolio(self, intent: ParsedIntent) -> RouteResult:
        """Route portfolio intent."""
        return RouteResult(
            module="portfolio",
            action="show",
            params={},
            messages=["持仓分析功能即将实现。"],
        )
