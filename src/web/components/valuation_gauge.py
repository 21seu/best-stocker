"""估值分析组件."""

import streamlit as st
import pandas as pd
import plotly.graph_objects as go


def render_valuation(valuation) -> None:
    """渲染估值分析。

    Args:
        valuation: ValuationResult
    """
    if valuation is None:
        st.warning("估值数据未获取")
        return

    # 估值指标卡片
    col1, col2, col3, col4, col5 = st.columns(5)

    with col1:
        label = "PE (TTM)"
        if valuation.valuation_level in ("低估", "偏低"):
            label += " 🟢"
        elif valuation.valuation_level in ("高估", "偏高"):
            label += " 🔴"
        st.metric(label, f"{valuation.pe_ttm:.2f}" if valuation.pe_ttm else "—")

    with col2:
        st.metric("PB", f"{valuation.pb:.2f}" if valuation.pb else "—")

    with col3:
        peg_color = "off"
        if valuation.peg:
            if valuation.peg < 1:
                peg_color = "normal"
            elif valuation.peg > 2:
                peg_color = "inverse"
        st.metric("PEG", f"{valuation.peg:.2f}" if valuation.peg else "—", delta_color=peg_color)

    with col4:
        pct_5y = f"{valuation.pe_pct_5y:.0f}%" if valuation.pe_pct_5y else "—"
        st.metric("PE 5年分位", pct_5y)

    with col5:
        st.metric("股息率", f"{valuation.dividend_yield:.2f}%" if valuation.dividend_yield else "—")

    # 估值水平
    level_color = {
        "低估": "green", "偏低": "lightgreen",
        "合理": "blue", "偏高": "orange", "高估": "red",
    }.get(valuation.valuation_level, "gray")

    st.markdown(f"**估值评估**: :{level_color}[{valuation.valuation_level}] — {valuation.valuation_summary}")

    # 行业对比
    if valuation.industry_pe_median or valuation.industry_pb_median:
        st.subheader("🏭 行业对比")
        col1, col2, col3 = st.columns(3)
        with col1:
            if valuation.pe_ttm:
                st.metric("PE (公司)", f"{valuation.pe_ttm:.2f}")
        with col2:
            if valuation.industry_pe_median:
                st.metric("PE (行业中位数)", f"{valuation.industry_pe_median:.2f}")
        with col3:
            if valuation.pe_ttm and valuation.industry_pe_median and valuation.industry_pe_median > 0:
                ratio = valuation.pe_ttm / valuation.industry_pe_median
                st.metric("相对行业", f"{ratio:.2f}x", delta="折价" if ratio < 1 else "溢价")

    # PE分位可视化
    if valuation.pe_pct_5y is not None:
        fig = go.Figure(go.Indicator(
            mode="gauge+number",
            value=valuation.pe_pct_5y,
            title={"text": "PE 5年分位"},
            gauge={
                "axis": {"range": [0, 100]},
                "bar": {"color": "darkblue"},
                "steps": [
                    {"range": [0, 20], "color": "#26a69a"},
                    {"range": [20, 40], "color": "#80cbc4"},
                    {"range": [40, 60], "color": "#ffeb3b"},
                    {"range": [60, 80], "color": "#ff9800"},
                    {"range": [80, 100], "color": "#ef5350"},
                ],
                "threshold": {
                    "line": {"color": "white", "width": 2},
                    "thickness": 0.8,
                    "value": valuation.pe_pct_5y,
                },
            },
        ))
        fig.update_layout(height=250, margin=dict(l=20, r=20, t=40, b=20))
        st.plotly_chart(fig, use_container_width=True)
