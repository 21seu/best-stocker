"""消息监控页面 - 对应 `best-stocker watchlist` + `best-stocker news`"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))

import streamlit as st
import pandas as pd

from src.data.symbols import is_valid_a_share, normalize_code
from src.storage.database import init_db
from src.web.components.news_feed import render_news_feed, render_alerts

init_db()

st.set_page_config(
    page_title="消息监控 · best-stocker",
    page_icon="📰",
    layout="wide",
)

st.title("📰 消息监控")

# ── Tab 布局 ──
tab1, tab2, tab3, tab4 = st.tabs([
    "📋 监控列表", "🔍 消息扫描", "📊 每日简报", "🔔 告警中心",
])

# ═══════════════════════════════════════════════════
# Tab 1: 监控列表
# ═══════════════════════════════════════════════════

with tab1:
    st.subheader("📋 监控列表管理")

    col1, col2 = st.columns([3, 2])
    with col1:
        add_code = st.text_input("添加股票代码", placeholder="如: 600519", key="wl_add_code")
    with col2:
        add_tags = st.text_input("标签 (可选)", placeholder="持仓, 观察, 事件驱动", key="wl_add_tags")
    col1, col2, col3 = st.columns([1, 1, 3])
    with col1:
        if st.button("📌 添加", use_container_width=True) and add_code:
            if is_valid_a_share(add_code):
                normalized = normalize_code(add_code.strip())
                from src.modules.news_monitor import NewsMonitor
                monitor = NewsMonitor()
                result = monitor.add_stock(code=normalized, tags=add_tags)
                st.toast(f"✅ {result}", icon="📌")
                st.rerun()
            else:
                st.error("无效的股票代码")
    with col2:
        if st.button("🗑 清空", use_container_width=True):
            st.warning("请使用 CLI `best-stocker watchlist remove <CODE>` 移除单只股票")

    st.divider()

    # 显示监控列表
    from src.storage.repository import WatchlistRepository
    wl = WatchlistRepository()
    items = wl.list_all(active_only=True)

    if not items:
        st.info("监控列表为空，请添加股票")
    else:
        st.metric("监控股票数", f"{len(items)} 只")

        wl_data = []
        for item in items:
            wl_data.append({
                "代码": item.stock_code,
                "名称": item.stock_name,
                "标签": item.user_tags or "",
                "重要级别": item.importance,
                "加入时间": item.added_at.strftime("%Y-%m-%d") if item.added_at else "—",
                "上次扫描": item.last_scanned_at.strftime("%Y-%m-%d %H:%M") if item.last_scanned_at else "从未",
            })
        df = pd.DataFrame(wl_data)
        st.dataframe(df, use_container_width=True, hide_index=True)

        # 快速操作
        st.subheader("快速操作")
        col1, col2 = st.columns(2)
        with col1:
            if st.button("📰 扫描全部", type="primary", use_container_width=True):
                with st.spinner("扫描消息中..."):
                    from src.modules.news_monitor import run_scan
                    asyncio.run(run_scan())
                st.rerun()
        with col2:
            if st.button("📊 生成简报", use_container_width=True):
                with st.spinner("生成简报中..."):
                    from src.modules.news_monitor import run_briefing
                    asyncio.run(run_briefing())
                st.rerun()

# ═══════════════════════════════════════════════════
# Tab 2: 消息扫描
# ═══════════════════════════════════════════════════

with tab2:
    st.subheader("🔍 消息扫描")

    scan_code = st.text_input("股票代码 (留空则扫描全部监控列表)", placeholder="如: 600519", key="scan_code")
    scan_days = st.slider("回溯天数", 1, 30, 3, key="scan_days")

    if st.button("🔍 开始扫描", type="primary"):
        codes = [scan_code.strip()] if scan_code else None
        with st.spinner(f"扫描 {scan_days} 天内的消息..."):
            from src.modules.news_monitor import NewsMonitor
            monitor = NewsMonitor()
            results = asyncio.run(monitor.scan(codes=codes, days=scan_days))

        if results:
            st.success(f"获取到 {len(results)} 条消息")
            render_news_feed(results, max_items=50)
        else:
            st.info("未获取到新消息")

# ═══════════════════════════════════════════════════
# Tab 3: 每日简报
# ═══════════════════════════════════════════════════

with tab3:
    st.subheader("📊 每日简报")

    # 检查监控列表
    items = wl.list_all(active_only=True)
    if not items:
        st.warning("监控列表为空，请先在「监控列表」页添加股票")
    else:
        if st.button("📊 生成本日简报", type="primary"):
            with st.spinner("生成简报中..."):
                from src.modules.news_monitor import NewsMonitor as NM
                monitor = NM()
                asyncio.run(monitor.generate_briefing())

        st.divider()

        # 显示最近的新闻条目
        from src.storage.repository import NewsRepository
        nr = NewsRepository()

        st.subheader("📋 最近消息记录")
        for item in items:
            news = nr.get_for_stock(item.stock_code, limit=5)
            if news:
                st.markdown(f"**{item.stock_name or item.stock_code}** ({item.stock_code})")
                news_dicts = [
                    {
                        "title": n.title,
                        "sentiment": n.sentiment or "中性",
                        "importance": n.importance or 1,
                        "source": n.source or "",
                        "published_at": n.published_at,
                    }
                    for n in news
                ]
                render_news_feed(news_dicts, max_items=5)
                st.divider()

# ═══════════════════════════════════════════════════
# Tab 4: 告警中心
# ═══════════════════════════════════════════════════

with tab4:
    st.subheader("🔔 告警中心")

    from src.storage.repository import AlertRepository
    ar = AlertRepository()
    alerts = ar.get_unread(limit=50)

    if not alerts:
        st.success("✅ 暂无未读告警")

    else:
        st.warning(f"🔔 {len(alerts)} 条未读告警")
        st.divider()

        for a in alerts:
            with st.container():
                stars = "★" * a.importance
                icon_map = {
                    "业绩变脸": "📉", "重大重组": "🔄", "控制权变更": "👤",
                    "立案调查": "⚖️", "ST风险": "⚠️", "解禁": "🔓",
                    "减持": "📤", "诉讼": "⚖️", "商誉": "💣",
                }
                icon = icon_map.get(a.alert_type, "🔔")
                st.warning(
                    f"{icon} **[{a.alert_type}]** {a.title[:100]}  "
                    f"<span style='color:gold'>{stars}</span>  "
                    f"<span style='color:gray'>{a.created_at.strftime('%m-%d %H:%M') if a.created_at else ''}</span>",
                    icon=False,
                )
                if a.description:
                    st.caption(a.description)

                if st.button("✓ 标记已读", key=f"read_{a.id}"):
                    ar.mark_read(a.id)
                    st.rerun()

                st.divider()

# ── 风险声明 ──
st.divider()
st.caption(
    "⚠️ 消息数据来自公开来源，可能存在延迟或遗漏。所有分析仅供研究参考，不构成投资建议。"
)
