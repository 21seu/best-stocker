"""News tagging and sentiment analysis engine.

Classifies A-share news items by:
- Sentiment: 利多 (positive), 利空 (negative), 中性 (neutral), 待验证 (unverified)
- Importance: ★1-5 stars based on impact assessment
- News type: 财报, 公告, 行业, 研报, 资金, 政策

Uses rule-based keyword matching. Designed to be transparent and auditable.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


# ── Sentiment Keyword Dictionaries ───────────────────────────────────────────

# Positive keywords (利多)
POSITIVE_KEYWORDS = [
    # Earnings
    "预增", "预盈", "扭亏", "超预期", "业绩增长", "营收增长", "净利增长",
    "毛利率提升", "扣非增长", "业绩向好", "盈利改善",
    # Dividends & buybacks
    "分红", "派息", "高分红", "现金分红", "回购", "增持",
    # Contracts & business
    "中标", "重大合同", "大订单", "战略合作", "框架协议",
    "产能扩张", "产能释放", "新建项目", "投产",
    # Restructuring
    "资产注入", "优质资产", "重组获批", "并购完成",
    # Policy
    "政策利好", "政策支持", "扶持政策", "补贴", "税收优惠",
    # Analyst
    "上调评级", "上调盈利预测", "买入评级", "增持评级",
    "目标价上调",
    # Other
    "新产品", "技术突破", "专利", "市场拓展", "海外扩张",
    "涨价", "量价齐升", "供不应求",
]

# Negative keywords (利空)
NEGATIVE_KEYWORDS = [
    # Earnings
    "预减", "预亏", "亏损", "业绩下滑", "营收下滑", "净利下滑",
    "低于预期", "不及预期", "业绩变脸", "毛利率下降",
    # Regulatory & legal
    "立案调查", "问询函", "关注函", "监管函", "警示函",
    "行政处罚", "责令改正", "通报批评", "ST", "*ST",
    "退市风险", "暂停上市", "强制退市",
    # Shareholder changes
    "减持", "大股东减持", "清仓减持", "被动减持",
    "质押预警", "质押平仓", "被动减持",
    # Debt & liquidity
    "债务违约", "资金链", "流动性危机", "债务逾期",
    "商誉减值", "资产减值", "计提减值",
    # Operations
    "停产", "停工", "限产", "召回", "质量问题",
    "客户流失", "订单取消", "合同终止",
    # Analyst
    "下调评级", "下调盈利预测", "卖出评级", "减持评级",
    # Other
    "诉讼", "仲裁", "专利侵权", "安全事故", "环保处罚",
    "解禁", "大额解禁", "限售股解禁",
    "高管离职", "控制权变更风险",
]

# Importance keyword weights
IMPORTANCE_KEYWORDS = {
    # ★★★★★ Market-moving events
    5: [
        "立案调查", "强制退市", "暂停上市", "重大资产重组",
        "控制权变更", "破产重整", "业绩变脸", "ST警示",
        "重大安全事故", "巨额亏损", "债务违约",
    ],
    # ★★★★ Significant impact
    4: [
        "预增.*100%", "预亏.*亿", "问询函", "大股东减持.*%",
        "商誉减值.*亿", "重大合同.*亿", "中标.*亿",
        "回购.*亿", "增持.*亿", "限售股解禁.*%",
        "评级下调", "立案",
    ],
    # ★★★ Moderate impact
    3: [
        "预增", "预减", "业绩.*增长", "业绩.*下滑",
        "分红", "派息", "减持", "增持",
        "解禁", "中标", "战略合作", "新产品",
        "产能.*投产", "项目.*投产",
        "目标价.*上调", "目标价.*下调",
    ],
    # ★★ Notable but routine
    2: [
        "股东大会", "董事会决议", "高管.*变动",
        "调研", "研报", "投资者关系",
        "行业.*政策", "行业.*景气",
    ],
    # ★ Routine information
    1: [
        "例行公告", "权益分派.*实施", "日常经营",
        "互动", "投资者问答",
    ],
}

# News type classification
NEWS_TYPE_KEYWORDS = {
    "财报": ["年报", "季报", "半年报", "业绩预告", "业绩快报", "财务", "营收", "净利"],
    "公告": ["公告", "董事会", "股东大会", "权益分派", "回购", "增持", "减持", "质押", "解禁"],
    "行业": ["行业", "产业", "板块", "景气", "竞争", "市占率"],
    "研报": ["研报", "评级", "目标价", "盈利预测", "评级"],
    "资金": ["主力资金", "北向资金", "融资融券", "龙虎榜", "大宗交易", "资金流向"],
    "政策": ["政策", "监管", "法规", "发改委", "工信部", "证监会", "国务院"],
}


# ── Result Types ─────────────────────────────────────────────────────────────

@dataclass
class TaggedNews:
    """A tagged news item with sentiment, importance, and type."""

    stock_code: str
    title: str
    summary: str = ""
    source: str = ""
    url: str = ""
    published_at: datetime | None = None

    sentiment: str = "中性"           # 利多/利空/中性/待验证
    importance: int = 1              # 1-5 stars
    news_type: str = ""              # 财报/公告/行业/研报/资金/政策
    tags: list[str] = field(default_factory=list)

    alert_triggered: bool = False
    alert_reason: str = ""


class NewsTaggingEngine:
    """Rule-based news classification engine.

    Tags each news item with sentiment, importance, and type based on
    keyword matching against curated dictionaries.
    """

    def tag(self, news_item: dict[str, Any]) -> TaggedNews:
        """Tag a single news item.

        Args:
            news_item: Dict with keys: code, title, summary, source, url, published_at

        Returns:
            TaggedNews with sentiment, importance, news_type
        """
        title = news_item.get("title", "")
        summary = news_item.get("summary", "")
        combined = f"{title} {summary}"

        sentiment = self._classify_sentiment(combined)
        importance = self._rate_importance(combined)
        news_type = self._classify_type(combined)
        tags = self._extract_tags(combined)

        alert_triggered = False
        alert_reason = ""

        # Trigger alert for high-importance items
        if importance >= 4:
            alert_triggered = True
            alert_reason = f"高重要性事件 (★{importance})"

        # Trigger alert for special events
        special_events = ["立案调查", "ST", "*ST", "强制退市", "控制权变更", "业绩变脸"]
        for event in special_events:
            if event in combined:
                alert_triggered = True
                alert_reason = f"特殊事件: {event}"
                importance = max(importance, 5)
                break

        return TaggedNews(
            stock_code=news_item.get("code", ""),
            title=title,
            summary=summary,
            source=news_item.get("source", ""),
            url=news_item.get("url", ""),
            published_at=news_item.get("published_at"),
            sentiment=sentiment,
            importance=importance,
            news_type=news_type,
            tags=tags,
            alert_triggered=alert_triggered,
            alert_reason=alert_reason,
        )

    def tag_batch(self, news_items: list[dict[str, Any]]) -> list[TaggedNews]:
        """Tag multiple news items."""
        return [self.tag(item) for item in news_items]

    def _classify_sentiment(self, text: str) -> str:
        """Classify sentiment based on keyword counts.

        Returns: '利多', '利空', '中性', or '待验证'
        """
        positive_score = 0
        negative_score = 0

        for kw in POSITIVE_KEYWORDS:
            if kw in text:
                positive_score += 1

        for kw in NEGATIVE_KEYWORDS:
            if kw in text:
                negative_score += 1

        if positive_score == 0 and negative_score == 0:
            return "中性"

        if positive_score > negative_score * 2:
            return "利多"
        elif negative_score > positive_score * 2:
            return "利空"
        elif positive_score > negative_score:
            return "中性偏多"
        elif negative_score > positive_score:
            return "中性偏空"
        else:
            return "中性"

    def _rate_importance(self, text: str) -> int:
        """Rate importance 1-5 based on keyword matching.

        Higher-star keywords take precedence.
        """
        # Check in descending order of importance
        for stars in [5, 4, 3, 2, 1]:
            for pattern in IMPORTANCE_KEYWORDS[stars]:
                if re.search(pattern, text):
                    return stars

        return 1  # Default: routine

    def _classify_type(self, text: str) -> str:
        """Classify news type based on keyword matching."""
        scores: dict[str, int] = {}

        for ntype, keywords in NEWS_TYPE_KEYWORDS.items():
            score = sum(1 for kw in keywords if kw in text)
            if score > 0:
                scores[ntype] = score

        if not scores:
            return "其他"

        # Return type with highest score
        return max(scores, key=scores.get)  # type: ignore[arg-type]

    def _extract_tags(self, text: str) -> list[str]:
        """Extract relevant tags from news text."""
        tags = []

        tag_patterns = [
            # Financial figures
            (r"(\d+\.?\d*)\s*亿", lambda m: f"金额:{m.group(1)}亿"),
            (r"(\d+\.?\d*)\s*%", lambda m: f"比例:{m.group(1)}%"),
            # Key entities
            (r"(证监会|发改委|工信部|央行|银保监会|国务院)", lambda m: f"监管:{m.group(1)}"),
            # Actions
            (r"(分红|回购|增持|减持|质押|解禁|重组|并购)", lambda m: f"动作:{m.group(1)}"),
            # Sectors
            (r"(新能源|半导体|医药|消费|科技|金融|军工|光伏|锂电)", lambda m: f"行业:{m.group(1)}"),
        ]

        for pattern, formatter in tag_patterns:
            match = re.search(pattern, text)
            if match:
                tags.append(formatter(match))

        return tags[:5]  # Max 5 tags


# ── Special Event Detection ───────────────────────────────────────────────────

SPECIAL_EVENT_PATTERNS = {
    "业绩大幅变脸": ["业绩变脸", "业绩预告.*大幅.*差异", "修正.*业绩", "向下修正"],
    "重大资产重组": ["重大资产重组", "发行股份购买资产", "借壳上市", "整体上市"],
    "控制权变更": ["控制权.*变更", "实际控制人.*变更", "控股股东.*变更"],
    "立案调查": ["立案调查", "证监会.*调查", "涉嫌.*信息披露.*违法违规"],
    "ST/*ST风险": ["实施.*ST", "退市风险.*警示", r"\*ST"],
    "大比例解禁": ["限售股.*解禁", "首发.*解禁", "解禁.*亿股"],
    "大股东减持": ["减持.*%", "清仓.*减持", "大股东.*减持"],
    "重大诉讼": ["重大诉讼", "涉案金额.*亿", "诉讼.*进展"],
    "大额商誉减值": ["商誉.*减值.*亿", "计提.*商誉"],
    "退市风险": ["终止上市", "强制退市", "面值退市", "退市整理"],
}


def detect_special_events(text: str) -> list[tuple[str, str]]:
    """Detect special events in news text.

    Returns:
        List of (event_type, matched_text) tuples.
    """
    events = []
    for event_type, patterns in SPECIAL_EVENT_PATTERNS.items():
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                events.append((event_type, match.group(0)))
                break  # One match per event type
    return events
