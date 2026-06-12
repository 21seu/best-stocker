"""智能选股页面 - 对应 `best-stocker screen`"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))

import streamlit as st
import pandas as pd

from src.data.pipeline import DataPipeline
from src.engines.screening import ScreeningConditions, ScreeningEngine
from src.data.symbols import is_valid_a_share, normalize_code

st.set_page_config(
    page_title="智能选股 · best-stocker",
    page_icon="🎯",
    layout="wide",
)

st.title("🎯 多条件智能选股")

# ── 左侧筛选条件 ──
with st.sidebar:
    st.header("🔧 筛选条件")

    industry = st.selectbox(
        "行业",
        ["全部", "医药", "半导体", "新能源", "消费", "金融", "军工",
         "光伏", "锂电", "白酒", "汽车", "地产", "银行", "券商",
         "有色", "煤炭", "钢铁", "化工", "软件", "传媒"],
        index=0,
    )

    st.divider()
    st.caption("估值条件")
    pe_max = st.slider("PE (TTM) 上限", 0, 200, 50, step=5, help="0 = 不限制")
    pb_max = st.slider("PB 上限", 0.0, 20.0, 0.0, step=0.5, help="0 = 不限制")

    st.divider()
    st.caption("市值条件 (亿元)")
    mcap_min = st.number_input("最低市值", 0, 10000, 0, step=10, help="0 = 不限制")
    mcap_max = st.number_input("最高市值", 0, 10000, 0, step=100, help="0 = 不限制")

    st.divider()
    st.caption("市场")
    market = st.selectbox("板块", ["全部", "主板", "创业板", "科创板", "北交所"])

    st.divider()
    top_n = st.slider("返回数量", 10, 100, 50, step=10)

    do_screen = st.button("🔍 开始筛选", type="primary", use_container_width=True)

# ── 主区 ──

if do_screen:
    # 构建条件
    conditions = ScreeningConditions(
        industry=industry if industry != "全部" else None,
        pe_max=pe_max if pe_max > 0 else None,
        pb_max=pb_max if pb_max > 0 else None,
        market_cap_min=mcap_min if mcap_min > 0 else None,
        market_cap_max=mcap_max if mcap_max > 0 else None,
        market=market if market != "全部" else None,
        top_n=top_n,
    )

    st.info(f"筛选条件: {conditions}")

    # 获取全市场数据
    with st.spinner("📡 获取全市场股票数据... (约5000只，需要一些时间)"):
        pipeline = DataPipeline()
        try:
            universe = asyncio.run(pipeline.fetch_market_universe())
            st.success(f"已获取 {len(universe)} 只股票")
        except Exception as e:
            st.error(f"❌ 获取市场数据失败: {e}")
            st.stop()

    # 筛选 & 评分
    with st.spinner("🔍 筛选与评分中..."):
        engine = ScreeningEngine()
        results = engine.screen(universe, conditions)

    if not results:
        st.warning("未找到符合条件的结果，请放宽筛选条件后重试")
        st.stop()

    st.success(f"找到 {len(results)} 只符合条件的股票")

    # 结果表格
    st.subheader(f"📊 选股结果 (Top {min(len(results), top_n)})")

    # 转为 DataFrame
    rows = []
    for i, r in enumerate(results[:top_n]):
        m = r["key_metrics"]
        s = r["dimension_scores"]
        rows.append({
            "#": i + 1,
            "代码": r["code"],
            "名称": r["name"],
            "总分": r["total_score"],
            "PE": f"{m['pe']:.1f}" if m.get("pe") else "—",
            "PB": f"{m['pb']:.2f}" if m.get("pb") else "—",
            "市值(亿)": f"{m['market_cap_yi']:.0f}" if m.get("market_cap_yi") else "—",
            "涨跌幅": f"{m['change_pct']:+.2f}%" if m.get("change_pct") else "—",
            "行业": m.get("industry", "—"),
            "基本面": f"{s['fundamentals']:.0f}",
            "技术面": f"{s['technical']:.0f}",
            "资金面": f"{s['capital_flow']:.0f}",
            "题材": f"{s['theme']:.0f}",
            "催化/风险": f"{s['catalyst_risk']:.0f}",
        })

    df = pd.DataFrame(rows)

    # 可点击的表格
    st.dataframe(
        df,
        use_container_width=True,
        hide_index=True,
        column_config={
            "#": st.column_config.NumberColumn("#", width="small"),
            "代码": st.column_config.TextColumn("代码", width="small"),
            "总分": st.column_config.ProgressColumn(
                "总分", min_value=0, max_value=100, format="%.1f", width="medium",
            ),
        },
    )

    # Top 5 股票详情
    st.subheader("🏆 Top 5 个股详情")
    for i, r in enumerate(results[:5]):
        with st.expander(f"#{i+1} **{r['name']}** ({r['code']}) — 总分: {r['total_score']:.1f}"):
            col1, col2 = st.columns(2)
            with col1:
                st.markdown(f"**PE**: {r['key_metrics'].get('pe', '—')} | "
                            f"**PB**: {r['key_metrics'].get('pb', '—')} | "
                            f"**市值**: {r['key_metrics'].get('market_cap_yi', '—')}亿")
                st.markdown(f"**涨跌幅**: {r['key_metrics'].get('change_pct', '—')} | "
                            f"**换手率**: {r['key_metrics'].get('turnover_rate', '—')}%")
            with col2:
                # 五维雷达图
                import plotly.graph_objects as go
                dims = r["dimension_scores"]
                fig = go.Figure(go.Scatterpolar(
                    r=[dims["fundamentals"], dims["technical"], dims["capital_flow"],
                       dims["theme"], dims["catalyst_risk"]],
                    theta=["基本面", "技术面", "资金面", "题材", "催化/风险"],
                    fill="toself",
                    name=r["name"],
                ))
                fig.update_layout(
                    polar=dict(radialaxis=dict(range=[0, 100])),
                    height=250, margin=dict(l=20, r=20, t=20, b=20),
                )
                st.plotly_chart(fig, use_container_width=True)

            # 跳转个股分析
            if st.button(f"🔍 分析 {r['code']}", key=f"analyze_{r['code']}"):
                st.session_state["analysis_code"] = r["code"]
                st.switch_page("pages/1_个股分析.py")

    st.divider()
    st.caption(
        "⚠️ 选股结果基于公开数据和量化模型，仅供研究参考，不构成投资建议。"
        "评分模型可能存在偏差，请结合基本面分析自行判断。"
    )

else:
    # 初始状态 - 显示使用说明
    st.markdown("""
    ### 使用说明

    1. 在左侧边栏设置筛选条件
    2. 点击「开始筛选」
    3. 查看排名结果

    #### 评分模型 (五维)

    | 维度 | 权重 | 核心依据 |
    |---|---|---|
    | 基本面 | 30% | PE/PB估值、市值规模 |
    | 技术面 | 20% | 涨跌幅、换手率活跃度 |
    | 资金面 | 20% | 成交额×涨跌方向 |
    | 题材 | 15% | 行业热度 |
    | 催化/风险 | 15% | 估值极端性、市值风险 |

    #### 默认排除

    - ST / \*ST 股票
    - 退市整理股票
    - 停牌 / 零成交股票
    - 低流动性股票 (日成交额 < 5000万)
    """)
