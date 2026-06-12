"""公司概览卡片组件."""

import streamlit as st


def render_profile_card(profile, stock_code: str, stock_name: str) -> None:
    """渲染公司概览信息卡片。

    Args:
        profile: StockProfile 或 None
        stock_code: 股票代码
        stock_name: 股票名称
    """
    if profile is None:
        st.warning("公司概览数据未获取")
        return

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("股票名称", profile.name or stock_name)
    with col2:
        st.metric("总市值", f"{profile.total_market_cap:.0f}亿" if profile.total_market_cap else "—")
    with col3:
        st.metric("流通市值", f"{profile.circulating_market_cap:.0f}亿" if profile.circulating_market_cap else "—")
    with col4:
        st.metric("上市板块", profile.market_segment or "—")

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("所属交易所", profile.exchange or "—")
    with col2:
        st.metric("申万行业", profile.industry_sw_l1 or "—")
    with col3:
        st.metric("实控人", profile.actual_controller or "—")
    with col4:
        st.metric("上市日期", str(profile.listing_date) if profile.listing_date else "—")

    if profile.main_business:
        with st.expander("主营业务"):
            st.write(profile.main_business)
