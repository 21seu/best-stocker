"""个股深度分析页面 - 对应 `best-stocker analyze`"""

import asyncio
import sys
from pathlib import Path

# 确保项目根目录在 sys.path 中
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))

import streamlit as st
import pandas as pd

from src.data.pipeline import DataPipeline
from src.data.symbols import is_valid_a_share, normalize_code
from src.reports.builders import ReportBuilder
from src.storage.database import init_db

init_db()

# ── 组件 ──
from src.web.components.profile_card import render_profile_card
from src.web.components.financial_tables import render_financial_tables
from src.web.components.technical_chart import render_technical_chart, render_technical_panel
from src.web.components.valuation_gauge import render_valuation
from src.web.components.news_feed import render_news_feed, render_alerts

st.set_page_config(
    page_title="个股分析 · best-stocker",
    page_icon="🔍",
    layout="wide",
)

st.title("🔍 个股深度分析")

# ── 输入区 ──
col1, col2, col3, col4 = st.columns([3, 1, 1, 1])
with col1:
    code_input = st.text_input(
        "股票代码",
        placeholder="输入6位代码，如 600519 (茅台)、000858 (五粮液)、300750 (宁德时代)",
        key="analysis_code",
    )
with col2:
    do_analyze = st.button("🚀 开始分析", type="primary", use_container_width=True)
with col3:
    output_md = st.button("📄 导出MD", use_container_width=True)
with col4:
    do_monitor = st.button("📌 加入监控", use_container_width=True)

# ── 加入监控 ──
if do_monitor and code_input:
    normalized = normalize_code(code_input.strip()) if is_valid_a_share(code_input) else None
    if normalized:
        from src.modules.news_monitor import NewsMonitor
        monitor = NewsMonitor()
        result = monitor.add_stock(code=normalized)
        st.toast(f"✅ {result}", icon="📌")
    else:
        st.error("无效的股票代码")

# ── 分析逻辑 ──
if do_analyze and code_input:
    code = code_input.strip()
    if not is_valid_a_share(code):
        st.error("❌ 无效的股票代码，请输入6位A股数字代码")
        st.stop()

    normalized = normalize_code(code)
    st.info(f"🔍 正在分析 **{normalized}** ...")

    # 获取数据
    with st.spinner("获取股票数据..."):
        pipeline = DataPipeline()
        try:
            bundle = asyncio.run(pipeline.fetch_stock_bundle(normalized))
        except Exception as e:
            st.error(f"❌ 数据获取失败: {e}")
            st.stop()

    if not bundle.has_data:
        st.error("❌ 未能获取该股票的有效数据，请检查代码和网络连接")
        st.stop()

    st.success(f"数据获取完成: {bundle.summary()}")

    # 计算指标
    with st.spinner("计算财务/技术/估值指标..."):
        builder = ReportBuilder()
        report = builder.build(bundle)

    # ── Tab 式布局 ──
    tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
        "📊 公司概览", "📈 财务基本面", "📉 技术分析",
        "💰 估值分析", "📰 消息面", "🎯 综合评估",
    ])

    with tab1:
        st.subheader("公司概览")
        render_profile_card(report.profile, report.stock_code, report.stock_name)

        # 资金流向
        if report.capital_flow:
            st.subheader("💰 资金动向")
            cf = report.capital_flow
            cols = st.columns(4)
            with cols[0]:
                st.metric("当日主力净流入", f"{cf.main_net_inflow:.2f}亿" if cf.main_net_inflow else "—")
            with cols[1]:
                st.metric("5日主力净流入", f"{cf.main_net_inflow_5d:.2f}亿" if cf.main_net_inflow_5d else "—")
            with cols[2]:
                st.metric("20日主力净流入", f"{cf.main_net_inflow_20d:.2f}亿" if cf.main_net_inflow_20d else "—")
            with cols[3]:
                st.metric("北向持股", f"{cf.north_bound_holding:.2f}%" if cf.north_bound_holding else "—")

    with tab2:
        st.subheader("财务基本面")
        render_financial_tables(report.fundamentals)

        if report.data_quality_warning:
            st.warning(report.data_quality_warning)

    with tab3:
        st.subheader("技术分析")
        render_technical_chart(report.price_bars, report.technical)
        render_technical_panel(report.technical)

    with tab4:
        st.subheader("估值分析")
        render_valuation(report.valuation)
        if report.valuation and report.valuation.valuation_summary:
            st.info(report.valuation.valuation_summary)

    with tab5:
        st.subheader("最新消息")
        render_news_feed(report.news_items)

        # 告警
        from src.storage.repository import AlertRepository
        ar = AlertRepository()
        alerts = ar.get_unread()
        if alerts:
            render_alerts(alerts)

    with tab6:
        st.subheader("综合评估")

        st.markdown("#### 🟢 看多因素")
        for f in report.bull_factors:
            if f and "数据不足" not in f:
                st.markdown(f"- {f}")

        st.markdown("#### 🔴 看空因素")
        for f in report.bear_factors:
            if f and "数据不足" not in f:
                st.markdown(f"- {f}")

        st.markdown(f"#### ⚖️ 风险收益特征")
        st.markdown(report.risk_reward_summary)

        st.markdown("#### 🔍 风险检查")
        if report.risk_checks:
            risk_df = pd.DataFrame(
                {"风险类型": list(report.risk_checks.keys()),
                 "状态": list(report.risk_checks.values())}
            )
            st.dataframe(risk_df, use_container_width=True, hide_index=True)

    # 数据缺口
    if bundle.errors:
        with st.expander("⚠️ 数据缺口"):
            for dtype, err in bundle.errors.items():
                st.caption(f"- {dtype}: {err}")

    # 导出 Markdown
    if output_md:
        from src.reports.exporters import export_markdown
        filepath = export_markdown(report)
        st.success(f"✅ 报告已导出: {filepath}")
        with open(filepath, "r", encoding="utf-8") as f:
            st.download_button(
                "⬇️ 下载报告",
                f.read(),
                file_name=filepath.name,
                mime="text/markdown",
            )

    # 固定风险声明
    st.divider()
    st.caption(
        "⚠️ 本内容由AI基于公开数据生成，仅供学习研究，**不构成投资建议**。"
        "市场有风险，投资须谨慎。"
    )

elif not do_analyze:
    # 首次加载 - 显示说明
    st.markdown("""
    ### 使用说明

    1. 在上方输入框输入6位A股代码
    2. 点击「开始分析」
    3. 查看十维分析报告

    **示例代码**: `600519` (贵州茅台), `000858` (五粮液), `300750` (宁德时代), `688981` (中芯国际)

    ---

    #### 十维分析框架

    | 维度 | 内容 |
    |---|---|
    | 1. 公司概览 | 基本信息、主营业务、股权结构 |
    | 2. 财务基本面 | ROE/ROA/ROIC、杜邦拆解、成长性、现金流、偿债能力 |
    | 3. 估值分析 | PE/PB历史分位、PEG、行业对比 |
    | 4. 股东资金 | 十大股东、北向资金、融资融券 |
    | 5. 技术分析 | K线图、均线、MACD/RSI/KDJ/布林带 |
    | 6. 资金面 | 主力资金流、龙虎榜 |
    | 7. 消息面 | 公告、新闻、研报 |
    | 8. 行业竞争 | 行业景气度、竞争对手 |
    | 9. 风险扫描 | 财务、解禁、监管、经营风险 |
    | 10. 综合评估 | 多空因素、情景推演 |
    """)
