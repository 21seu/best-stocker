"""K线图 + 技术指标图表组件."""

import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots


def render_technical_chart(price_bars, technical) -> None:
    """渲染K线图和技术指标。

    Args:
        price_bars: list of PriceBar
        technical: TechnicalIndicators
    """
    if not price_bars:
        st.warning("价格数据未获取")
        return

    # 转为 DataFrame
    df = pd.DataFrame([{
        "date": b.date,
        "open": b.open,
        "high": b.high,
        "low": b.low,
        "close": b.close,
        "volume": b.volume,
    } for b in price_bars])
    df["date"] = pd.to_datetime(df["date"])
    df = df.set_index("date").sort_index()

    # 取最近 120 个交易日
    df = df.iloc[-120:]

    # 创建子图: K线 + 成交量
    fig = make_subplots(
        rows=3, cols=1,
        shared_xaxes=True,
        vertical_spacing=0.03,
        row_heights=[0.6, 0.2, 0.2],
        subplot_titles=("K线 & 均线 & 布林带", "成交量", "MACD"),
    )

    # ── K线 ──
    fig.add_trace(
        go.Candlestick(
            x=df.index,
            open=df["open"],
            high=df["high"],
            low=df["low"],
            close=df["close"],
            name="K线",
            increasing_line_color="#ef5350",
            decreasing_line_color="#26a69a",
        ),
        row=1, col=1,
    )

    # 均线叠加
    if len(df) >= 5:
        ma5 = df["close"].rolling(5).mean()
        fig.add_trace(go.Scatter(x=df.index, y=ma5, mode="lines", name="MA5",
                                  line=dict(color="blue", width=1)), row=1, col=1)
    if len(df) >= 20:
        ma20 = df["close"].rolling(20).mean()
        fig.add_trace(go.Scatter(x=df.index, y=ma20, mode="lines", name="MA20",
                                  line=dict(color="orange", width=1)), row=1, col=1)
    if len(df) >= 60:
        ma60 = df["close"].rolling(60).mean()
        fig.add_trace(go.Scatter(x=df.index, y=ma60, mode="lines", name="MA60",
                                  line=dict(color="purple", width=1)), row=1, col=1)

    # 布林带
    if len(df) >= 20:
        bb_mid = df["close"].rolling(20).mean()
        bb_std = df["close"].rolling(20).std()
        bb_up = bb_mid + 2 * bb_std
        bb_low = bb_mid - 2 * bb_std
        fig.add_trace(go.Scatter(x=df.index, y=bb_up, mode="lines", name="布林上轨",
                                  line=dict(color="gray", width=0.5, dash="dot")), row=1, col=1)
        fig.add_trace(go.Scatter(x=df.index, y=bb_low, mode="lines", name="布林下轨",
                                  line=dict(color="gray", width=0.5, dash="dot")), row=1, col=1)

    # ── 成交量 ──
    colors = ["#ef5350" if df["close"].iloc[i] >= df["open"].iloc[i] else "#26a69a"
              for i in range(len(df))]
    fig.add_trace(
        go.Bar(x=df.index, y=df["volume"], name="成交量", marker_color=colors,
               marker_line_width=0),
        row=2, col=1,
    )

    # ── MACD ──
    if len(df) >= 26:
        ema12 = df["close"].ewm(span=12).mean()
        ema26 = df["close"].ewm(span=26).mean()
        dif = ema12 - ema26
        dea = dif.ewm(span=9).mean()
        hist = 2 * (dif - dea)

        fig.add_trace(go.Scatter(x=df.index, y=dif, mode="lines", name="DIF",
                                  line=dict(color="white", width=1)), row=3, col=1)
        fig.add_trace(go.Scatter(x=df.index, y=dea, mode="lines", name="DEA",
                                  line=dict(color="yellow", width=1)), row=3, col=1)

        hist_colors = ["#ef5350" if h >= 0 else "#26a69a" for h in hist]
        fig.add_trace(go.Bar(x=df.index, y=hist, name="MACD柱",
                              marker_color=hist_colors, marker_line_width=0), row=3, col=1)

    # 布局
    fig.update_layout(
        height=600,
        showlegend=True,
        legend=dict(orientation="h", y=1.02, x=0),
        margin=dict(l=0, r=0, t=30, b=0),
        xaxis_rangeslider_visible=False,
        template="plotly_dark",
    )
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(title_text="价格", row=1, col=1)
    fig.update_yaxes(title_text="量", row=2, col=1)
    fig.update_yaxes(title_text="MACD", row=3, col=1)

    st.plotly_chart(fig, use_container_width=True)


def render_technical_panel(technical) -> None:
    """渲染技术指标面板（数值 + 信号）。

    Args:
        technical: TechnicalIndicators
    """
    if technical is None:
        st.warning("技术指标未获取")
        return

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric("趋势方向", technical.trend_direction)
        st.metric("趋势强度", technical.trend_strength)

    with col2:
        if technical.macd:
            st.metric("MACD DIF", f"{technical.macd.dif:.2f}")
            st.metric("MACD 信号", technical.macd.signal)

    with col3:
        if technical.rsi_14:
            delta_color = "inverse" if technical.rsi_14 > 70 else "normal" if technical.rsi_14 < 30 else "off"
            st.metric("RSI(14)", f"{technical.rsi_14:.2f}", technical.rsi_status, delta_color=delta_color)
        if technical.k is not None:
            st.metric("KDJ", f"K:{technical.k:.0f} D:{technical.d:.0f} J:{technical.j:.0f}")

    with col4:
        if technical.bollinger_middle:
            st.metric("布林带位置", technical.bollinger_position)
        if technical.volatility_20d:
            st.metric("20日波动率", f"{technical.volatility_20d:.2f}%")
        if technical.max_drawdown_1y:
            st.metric("1年最大回撤", f"{technical.max_drawdown_1y:.2f}%")

    # 支撑/压力
    if technical.support_levels or technical.resistance_levels:
        st.caption(
            f"支撑位: {', '.join(f'{v:.2f}' for v in technical.support_levels[:3])} | "
            f"压力位: {', '.join(f'{v:.2f}' for v in technical.resistance_levels[:3])}"
        )
