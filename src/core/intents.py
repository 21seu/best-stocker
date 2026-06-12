"""Intent patterns for Chinese natural language understanding.

Regex-based patterns map user queries to intent types and extract entities.
Covers ~80% of common A-share research queries.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class IntentType(str, Enum):
    STOCK_ANALYSIS = "stock_analysis"
    SCREENING = "screening"
    NEWS_MONITOR = "news_monitor"
    PORTFOLIO = "portfolio"
    UNKNOWN = "unknown"
    REFUSED = "refused"


@dataclass
class ParsedIntent:
    """Result of NL intent parsing."""

    intent: IntentType = IntentType.UNKNOWN
    stock_codes: list[str] = field(default_factory=list)
    stock_names: list[str] = field(default_factory=list)
    conditions: dict[str, Any] = field(default_factory=dict)
    action: str = ""  # "add", "remove", "list", "scan", "briefing"
    confidence: float = 0.0
    raw_input: str = ""

    @property
    def is_valid(self) -> bool:
        return self.intent != IntentType.UNKNOWN and self.intent != IntentType.REFUSED


# ── Stock code extraction ────────────────────────────────────────────────────

STOCK_CODE_RE = re.compile(r"(\d{6})")

# Common stock name patterns
STOCK_NAME_PATTERNS = [
    r"([一-龥]{2,4})(?:股票|股份|集团|银行|保险|证券|科技|医药|汽车|电子|能源|食品|饮料|酒业|矿业|钢铁|化工|地产|航空|铁路|港口|高速|电力|水务|燃气|环保|传媒|通信|软件|硬件|芯片|光伏|锂电|新能源)",
    r"分析[一下]?(?:股票)?[:：]?\s*(\d{6})",
    r"(?:看看|查[一查]?|研究|帮我分析|拆解|深度)[一下]?(?:股票)?[:：]?\s*(\d{6})",
    r"(?:看看|查[一查]?|研究)([一-龥]{2,4})",
]


# ── Intent patterns ──────────────────────────────────────────────────────────

ANALYSIS_PATTERNS = [
    # Direct stock code analysis
    (r"分析[一下]?(?:股票|这[只个]股票)?[:：]?\s*(\d{6})", 0.9),
    (r"分析[一下]?([一-龥]{2,4}(?:股票|股份|集团|银行|保险|证券|科技|医药|汽车)?)", 0.7),
    (r"(?:看看|帮我看[一下]?|查[一查]?|研究[一下]?)(?:股票)?[:：]?\s*(\d{6})", 0.85),
    (r"(?:看看|帮我看[一下]?)([一-龥]{2,4})", 0.6),
    (r"([一-龥]{2,4})(?:的)?(?:基本面|财务|技术面|估值|资金).*(?:分析|怎么看|如何|怎么样)", 0.75),
    (r"(?:深度|全面|详细).*(?:分析|拆解|研究|看一下).*?(\d{6})", 0.9),
    (r"(?:帮我)?.*?(?:分析|拆解).*?([一-龥]{2,4})", 0.7),
    (r"(\d{6}).*?(?:基本面|财务状况|估值水平|技术走势)", 0.8),
    (r"(?:值不值得|可以.*(?:关注|买|投资)).*?(\d{6})", 0.6),
]

SCREENING_PATTERNS = [
    (r"(?:选股|筛选|找.*股票|有哪些.*股票|推荐.*股票|候选.*股票)", 0.7),
    (r"(PE|PB|ROE|市盈率|市净率|净资产收益率)[<>]", 0.8),
    (r"(?:医药|科技|消费|金融|新能源|军工|半导体|光伏|锂电|白酒|汽车|地产|银行|券商|保险|有色|煤炭|钢铁|化工|农业|传媒|软件).*?(?:行业|板块).*?(?:股票|选|筛选)", 0.75),
    (r"(?:毛利率|净利率|营收增速|净利增速|现金流).*?(?:大于|小于|高于|低于|超过)", 0.7),
    (r"(?:选出|找出|列出).*?(?:ROE|PE|PB|市值).*?(?:最高|最低|大于|小于)", 0.75),
    (r"(?:主力|北向).*?(?:流入|加仓|增持).*?(?:股票|个股)", 0.65),
    (r"(?:连续|持续).*?(?:上涨|下跌|放量|缩量).*?(?:股票|个股)", 0.6),
]

NEWS_MONITOR_PATTERNS = [
    (r"(?:加入|添加|新增).*?(?:监控|自选|关注|watchlist)", 0.8),
    (r"(?:移出|移除|删除|去掉).*?(?:监控|自选|关注)", 0.8),
    (r"(?:显示|查看|列出).*?(?:监控列表|自选列表|关注列表)", 0.9),
    (r"(?:扫描|查看|今天有什么).*?(?:消息|新闻|公告)", 0.8),
    (r"(?:每日|今日|今天).*?(?:简报|快报|要闻|消息汇总)", 0.85),
    (r"(?:监控|关注|跟踪).*?(\d{6})", 0.75),
    (r"(\d{6}).*?(?:有什么|出了什么).*?(?:消息|新闻|公告)", 0.7),
    (r"(?:设置|开启|关闭).*?(?:提醒|推送|通知)", 0.7),
]

PORTFOLIO_PATTERNS = [
    (r"(?:持仓|仓位|组合|portfolio)", 0.7),
    (r"(?:我的).*?(?:持仓|仓位|组合|股票)", 0.75),
    (r"(?:加仓|减仓|调仓|建仓|清仓)", 0.6),
    (r"(?:仓位).*?(?:控制|管理|多少|几成)", 0.7),
    (r"(?:要不要|应该|可以).*?(?:调整|操作).*?(?:持仓|仓位)", 0.6),
]

# ── Condition extraction ─────────────────────────────────────────────────────

def extract_conditions(text: str) -> dict[str, Any]:
    """Extract screening conditions from NL text."""
    conditions: dict[str, Any] = {}

    # PE
    m = re.search(r"PE[<>]\s*(\d+\.?\d*)", text, re.IGNORECASE)
    if not m:
        m = re.search(r"市盈率[<>]\s*(\d+\.?\d*)", text)
    if not m:
        m = re.search(r"市盈率.*?(?:小于|低于|大于|高于|不超过|不高于).*?(\d+\.?\d*)", text)
    if m:
        conditions["pe_max"] = float(m.group(1))

    # ROE
    m = re.search(r"ROE[<>]\s*(\d+\.?\d*)", text, re.IGNORECASE)
    if not m:
        m = re.search(r"净资产收益率.*?(?:大于|高于|超过).*?(\d+\.?\d*)", text)
    if m:
        conditions["roe_min"] = float(m.group(1))

    # Industry
    industries = ["医药", "科技", "消费", "金融", "新能源", "军工", "半导体",
                  "光伏", "锂电", "白酒", "汽车", "地产", "银行", "券商",
                  "保险", "有色", "煤炭", "钢铁", "化工", "农业", "传媒", "软件"]
    for ind in industries:
        if ind in text and ("行业" in text or "板块" in text or "领域" in text):
            conditions["industry"] = ind
            break

    # Market cap
    m = re.search(r"市值.*?(?:大于|高于|超过).*?(\d+\.?\d*)\s*亿", text)
    if m:
        conditions["market_cap_min"] = float(m.group(1))
    m = re.search(r"市值.*?(?:小于|低于|不超过).*?(\d+\.?\d*)\s*亿", text)
    if m:
        conditions["market_cap_max"] = float(m.group(1))

    # Gross margin
    m = re.search(r"毛利率.*?(?:大于|高于|超过).*?(\d+\.?\d*)", text)
    if m:
        conditions["gross_margin_min"] = float(m.group(1))

    # Revenue growth
    m = re.search(r"营收增速.*?(?:大于|高于|超过).*?(\d+\.?\d*)", text)
    if m:
        conditions["revenue_growth_min"] = float(m.group(1))

    # Top N
    m = re.search(r"(?:返回|显示|列出|前|top)\s*(\d+)\s*(?:只|个|家)", text, re.IGNORECASE)
    if m:
        conditions["top_n"] = int(m.group(1))

    return conditions


class IntentRecognizer:
    """Recognize user intent from natural language input.

    Uses pattern matching (regex) for speed and transparency.
    Falls back to UNKNOWN for unparseable inputs.
    """

    def __init__(self):
        self._patterns = {
            IntentType.STOCK_ANALYSIS: ANALYSIS_PATTERNS,
            IntentType.SCREENING: SCREENING_PATTERNS,
            IntentType.NEWS_MONITOR: NEWS_MONITOR_PATTERNS,
            IntentType.PORTFOLIO: PORTFOLIO_PATTERNS,
        }

    def recognize(self, user_input: str) -> ParsedIntent:
        """Parse user input into ParsedIntent.

        Args:
            user_input: Free-form Chinese natural language input

        Returns:
            ParsedIntent with intent type, extracted codes, and conditions
        """
        text = user_input.strip()
        if not text:
            return ParsedIntent(raw_input=user_input)

        # Extract stock codes from anywhere in the text
        codes = STOCK_CODE_RE.findall(text)
        # Filter to valid A-share codes (basic check: 6 digits, starts with 0/3/6/8)
        codes = [c for c in codes if c[0] in "0368"]

        # Try each intent pattern group
        best_intent = IntentType.UNKNOWN
        best_confidence = 0.0

        for intent_type, patterns in self._patterns.items():
            for pattern, confidence in patterns:
                if re.search(pattern, text):
                    if confidence > best_confidence:
                        best_intent = intent_type
                        best_confidence = confidence
                    break  # One match per intent type is enough

        # Build result
        result = ParsedIntent(
            intent=best_intent,
            stock_codes=codes,
            confidence=best_confidence,
            raw_input=user_input,
        )

        # Extract screening conditions if applicable
        if best_intent == IntentType.SCREENING:
            result.conditions = extract_conditions(text)

        # Extract action for news monitoring
        if best_intent == IntentType.NEWS_MONITOR:
            if any(w in text for w in ["加入", "添加", "新增"]):
                result.action = "add"
            elif any(w in text for w in ["移出", "移除", "删除", "去掉"]):
                result.action = "remove"
            elif any(w in text for w in ["显示", "查看", "列出"]):
                result.action = "list"
            elif any(w in text for w in ["扫描", "查看消息", "有什么消息"]):
                result.action = "scan"
            elif any(w in text for w in ["简报", "快报", "要闻", "汇总"]):
                result.action = "briefing"

        return result
