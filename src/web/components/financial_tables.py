"""财务数据表格组件."""

import streamlit as st
import pandas as pd


def render_financial_tables(fundamentals) -> None:
    """渲染财务基本面表格。

    Args:
        fundamentals: FundamentalIndicators 对象
    """
    if fundamentals is None:
        st.warning("财务数据未获取")
        return

    # 盈利能力
    st.subheader("📊 盈利能力")
    profit_data = {
        "指标": ["ROE (TTM)", "ROA (TTM)", "ROIC (TTM)", "毛利率 (TTM)", "净利率 (TTM)"],
        "数值": [
            f"{fundamentals.roe_ttm:.2f}%" if fundamentals.roe_ttm else "—",
            f"{fundamentals.roa_ttm:.2f}%" if fundamentals.roa_ttm else "—",
            f"{fundamentals.roic_ttm:.2f}%" if fundamentals.roic_ttm else "—",
            f"{fundamentals.gross_margin_ttm:.2f}%" if fundamentals.gross_margin_ttm else "—",
            f"{fundamentals.net_margin_ttm:.2f}%" if fundamentals.net_margin_ttm else "—",
        ],
    }
    st.dataframe(
        pd.DataFrame(profit_data),
        use_container_width=True,
        hide_index=True,
    )

    # 成长性
    if fundamentals.growth:
        st.subheader("📈 成长性")
        g = fundamentals.growth
        growth_data = {
            "指标": ["3年营收CAGR", "3年净利CAGR", "最新营收同比", "最新净利同比"],
            "数值": [
                f"{g.revenue_cagr_3y:.2f}%" if g.revenue_cagr_3y is not None else "—",
                f"{g.profit_cagr_3y:.2f}%" if g.profit_cagr_3y is not None else "—",
                f"{g.revenue_yoy_latest:.2f}%" if g.revenue_yoy_latest is not None else "—",
                f"{g.profit_yoy_latest:.2f}%" if g.profit_yoy_latest is not None else "—",
            ],
        }
        st.dataframe(
            pd.DataFrame(growth_data),
            use_container_width=True,
            hide_index=True,
        )

    # 杜邦拆解
    if fundamentals.dupont:
        st.subheader("🔬 杜邦拆解")
        dupont_data = {
            "因子": ["ROE", "净利率", "总资产周转率", "权益乘数"],
            "数值": [
                f"{fundamentals.dupont.roe:.2f}%",
                f"{fundamentals.dupont.net_margin:.2f}%",
                f"{fundamentals.dupont.asset_turnover:.2f}",
                f"{fundamentals.dupont.equity_multiplier:.2f}",
            ],
        }
        st.dataframe(
            pd.DataFrame(dupont_data),
            use_container_width=True,
            hide_index=True,
        )

    # 偿债能力
    if fundamentals.solvency:
        st.subheader("🏦 偿债能力")
        s = fundamentals.solvency
        solvency_data = {
            "指标": ["资产负债率", "有息负债率", "流动比率", "速动比率", "商誉/净资产"],
            "数值": [
                f"{s.debt_to_assets:.2f}%",
                f"{s.interest_bearing_debt_ratio:.2f}%" if s.interest_bearing_debt_ratio else "—",
                f"{s.current_ratio:.2f}" if s.current_ratio else "—",
                f"{s.quick_ratio:.2f}" if s.quick_ratio else "—",
                f"{s.goodwill_to_equity:.2f}%" if s.goodwill_to_equity else "—",
            ],
        }
        st.dataframe(
            pd.DataFrame(solvency_data),
            use_container_width=True,
            hide_index=True,
        )

    # 现金流
    if fundamentals.cashflow_quality:
        st.subheader("💵 现金流质量")
        cq = fundamentals.cashflow_quality
        cf_data = {
            "指标": ["经营现金流/净利润", "自由现金流(亿)", "FCF/净利润", "现金流趋势", "股利支付率"],
            "数值": [
                f"{cq.operating_cf_to_net_income:.2f}" if cq.operating_cf_to_net_income else "—",
                f"{cq.free_cash_flow:.2f}" if cq.free_cash_flow else "—",
                f"{cq.fcf_to_net_income:.2f}" if cq.fcf_to_net_income else "—",
                cq.operating_cf_trend or "—",
                f"{cq.dividend_payout_ratio:.2f}%" if cq.dividend_payout_ratio else "—",
            ],
        }
        st.dataframe(
            pd.DataFrame(cf_data),
            use_container_width=True,
            hide_index=True,
        )

    # 历史趋势
    if fundamentals.revenue_history:
        st.subheader("📉 历史趋势")
        import plotly.graph_objects as go

        fig = go.Figure()
        if fundamentals.revenue_history:
            fig.add_trace(go.Bar(
                name="营收(亿)",
                x=fundamentals.periods_analyzed[-len(fundamentals.revenue_history):],
                y=fundamentals.revenue_history,
                yaxis="y",
            ))
        if fundamentals.profit_history:
            fig.add_trace(go.Scatter(
                name="净利润(亿)",
                x=fundamentals.periods_analyzed[-len(fundamentals.profit_history):],
                y=fundamentals.profit_history,
                yaxis="y2",
                mode="lines+markers",
                line=dict(color="red"),
            ))
        fig.update_layout(
            height=300,
            margin=dict(l=0, r=0, t=0, b=0),
            yaxis=dict(title="营收(亿)"),
            yaxis2=dict(title="净利(亿)", overlaying="y", side="right"),
            legend=dict(orientation="h", y=1.1),
        )
        st.plotly_chart(fig, use_container_width=True)
