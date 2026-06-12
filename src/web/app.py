"""best-stocker Web 主入口.

启动方式:
    streamlit run src/web/app.py
    # 或
    uv run streamlit run src/web/app.py
"""

import streamlit as st

st.set_page_config(
    page_title="best-stocker · 全能A股研究助手",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)


# ── 首页内容 ──
def main():
    st.title("📈 best-stocker · 全能A股研究助手")

    # 快速搜索
    col1, col2, col3 = st.columns([3, 1, 1])
    with col1:
        search_code = st.text_input(
            "🔍 输入股票代码快速分析",
            placeholder="如: 600519 (茅台), 000858 (五粮液), 300750 (宁德时代)",
            key="quick_search",
        )
    with col2:
        if st.button("🚀 分析", type="primary", use_container_width=True) and search_code:
            # 跳转到个股分析页
            st.switch_page("pages/1_个股分析.py")
    with col3:
        if search_code and st.button("📌 加监控", use_container_width=True):
            from src.storage.database import init_db
            from src.modules.news_monitor import NewsMonitor

            init_db()
            monitor = NewsMonitor()
            monitor.add_stock(code=search_code.strip())
            st.toast(f"✅ {search_code.strip()} 已加入监控", icon="📌")

    st.divider()

    # 三列快捷入口
    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown("### 🔍 个股深度分析")
        st.markdown("十维框架拆解：财务、估值、技术、资金、风险...")
        st.markdown("[进入 →](/1_个股分析)")
    with col2:
        st.markdown("### 🎯 智能选股")
        st.markdown("多条件筛选 + 五维评分模型，找出优质标的")
        st.markdown("[进入 →](/2_智能选股)")
    with col3:
        st.markdown("### 📰 消息监控")
        st.markdown("自选股公告/新闻/资金异动，每日简报")
        st.markdown("[进入 →](/3_消息监控)")

    st.divider()

    # 仪表盘概览
    st.subheader("📊 仪表盘概览")

    from src.storage.database import init_db

    init_db()

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        from src.storage.repository import WatchlistRepository
        wl = WatchlistRepository()
        count = wl.count()
        st.metric("📋 监控股票", f"{count} 只")
    with c2:
        from src.storage.repository import AlertRepository
        ar = AlertRepository()
        unread = len(ar.get_unread())
        st.metric("🔔 未读告警", f"{unread} 条", delta=None if unread == 0 else f"{unread}")
    with c3:
        from src.data.cache import get_cache
        cache = get_cache()
        st.metric("💾 缓存条目", f"{cache.size} 条")
    with c4:
        import sys
        st.metric("🐍 Python", sys.version.split()[0])

    # 风险声明
    st.divider()
    st.caption(
        "⚠️ 本工具基于公开数据生成分析，仅供学习研究，**不构成投资建议**。"
        "市场有风险，投资须谨慎。"
    )


if __name__ == "__main__":
    main()
