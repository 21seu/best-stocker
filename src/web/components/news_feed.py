"""消息时间线组件."""

import streamlit as st
import pandas as pd


def render_news_feed(news_items, max_items: int = 20) -> None:
    """渲染消息列表。

    Args:
        news_items: list of dict with keys: title, sentiment, importance, source, published_at
        max_items: 最多显示条数
    """
    if not news_items:
        st.info("暂无相关消息")
        return

    items = news_items[:max_items]

    for n in items:
        sentiment = n.get("sentiment", "中性")
        importance = n.get("importance", 1)

        # 颜色映射
        if "利多" in sentiment:
            icon = "🟢"
            tag_color = "#ef5350"  # 红色表示利好(A股习惯)
        elif "利空" in sentiment:
            icon = "🔴"
            tag_color = "#26a69a"  # 绿色表示利空
        else:
            icon = "⚪"
            tag_color = "gray"

        stars = "★" * importance + "☆" * (5 - importance)

        title = n.get("title", "")
        source = n.get("source", "")
        published = n.get("published_at", "")

        if hasattr(published, "strftime"):
            published = published.strftime("%m-%d %H:%M")

        st.markdown(
            f"{icon} **{title[:80]}**  "
            f"<span style='color:{tag_color};font-size:0.85em'>{sentiment}</span> "
            f"<span style='color:gold'>{stars}</span>  "
            f"<span style='color:gray;font-size:0.8em'>{source} · {published}</span>",
            unsafe_allow_html=True,
        )


def render_alerts(alerts, max_items: int = 10) -> None:
    """渲染告警列表。

    Args:
        alerts: list of Alert objects (from storage.models)
        max_items: 最多显示
    """
    if not alerts:
        return

    st.subheader("🔔 未读告警")
    for a in alerts[:max_items]:
        stars = "★" * a.importance
        st.warning(
            f"**[{a.alert_type}]** {a.title[:100]} {stars}",
            icon="⚠️",
        )
