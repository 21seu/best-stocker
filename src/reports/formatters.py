"""Rich terminal formatters for beautiful CLI output."""

from __future__ import annotations

from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from src.reports.builders import AnalysisReport

console = Console()

# Color scheme
COLOR_GOOD = "green"
COLOR_BAD = "red"
COLOR_WARN = "yellow"
COLOR_NEUTRAL = "blue"
COLOR_HEADER = "bold cyan"
COLOR_SUBHEADER = "bold blue"
COLOR_VALUE = "white"
COLOR_DIM = "dim"


def sentiment_color(sentiment: str) -> str:
    """Map sentiment to display color."""
    if "利多" in sentiment:
        return "red"
    elif "利空" in sentiment:
        return "green"
    elif "偏多" in sentiment:
        return "bright_red"
    elif "偏空" in sentiment:
        return "bright_green"
    return "dim"


def importance_stars(n: int) -> str:
    """Convert importance number to star string."""
    return "★" * n + "☆" * (5 - n)


def format_pct(value: float | None, decimals: int = 2) -> str:
    """Format a percentage value with color."""
    if value is None:
        return "[dim]—[/dim]"
    if value > 0:
        return f"[{COLOR_GOOD}]+{value:.{decimals}f}%[/{COLOR_GOOD}]"
    elif value < 0:
        return f"[{COLOR_BAD}]{value:.{decimals}f}%[/{COLOR_BAD}]"
    return f"{value:.{decimals}f}%"


def format_number(value: float | None, unit: str = "亿", decimals: int = 2) -> str:
    """Format a numeric value."""
    if value is None:
        return "[dim]—[/dim]"
    if abs(value) >= 1e8:
        return f"{value / 1e8:.{decimals}f}{unit}"
    if abs(value) >= 1e4:
        return f"{value / 1e4:.{decimals}f}万"
    return f"{value:.{decimals}f}"


# ── Report Renderers ─────────────────────────────────────────────────────────

def render_analysis_header(report: AnalysisReport) -> None:
    """Render the analysis report header."""
    console.print()
    title = Text(f"🔍 A股个股深度分析：{report.stock_name}（{report.stock_code}）", style=COLOR_HEADER)
    console.print(Panel(title, expand=False))
    console.print(f"[dim]生成时间: {report.generated_at.strftime('%Y-%m-%d %H:%M')}  "
                  f"| 数据截止: {report.data_cutoff}[/dim]")
    if report.data_quality_warning:
        console.print(f"[{COLOR_WARN}]⚠ {report.data_quality_warning}[/{COLOR_WARN}]")
    console.print()


def render_profile(report: AnalysisReport) -> None:
    """Render company profile section."""
    console.print(Panel("1. 公司概览", style=COLOR_SUBHEADER))

    if report.profile is None:
        console.print("[dim]公司概览数据未获取[/dim]")
        return

    table = Table(show_header=True, header_style="bold")
    table.add_column("项目", style="dim", width=15)
    table.add_column("内容", style=COLOR_VALUE)

    p = report.profile
    table.add_row("股票名称", p.name if p.name else "未获取")
    table.add_row("股票代码", report.stock_code)
    table.add_row("上市板块", p.market_segment or "未获取")
    table.add_row("所属交易所", p.exchange or "未获取")
    table.add_row("申万一级行业", p.industry_sw_l1 or "未获取")
    table.add_row("总市值", f"{p.total_market_cap:.2f} 亿元" if p.total_market_cap else "未获取")
    table.add_row("流通市值", f"{p.circulating_market_cap:.2f} 亿元" if p.circulating_market_cap else "未获取")
    table.add_row("主营业务", p.main_business or "未获取")

    console.print(table)


def render_fundamentals(report: AnalysisReport) -> None:
    """Render fundamental analysis section."""
    console.print(Panel("2. 财务基本面", style=COLOR_SUBHEADER))

    f = report.fundamentals
    if f is None:
        console.print("[dim]财务数据未获取[/dim]")
        return

    # Profitability
    table = Table(show_header=True, header_style="bold")
    table.add_column("指标", style="dim")
    table.add_column("数值", justify="right")
    table.add_column("评价")

    table.add_row("ROE (TTM)", f"{f.roe_ttm:.2f}%" if f.roe_ttm else "—", report.roe_assessment)
    table.add_row("ROA (TTM)", f"{f.roa_ttm:.2f}%" if f.roa_ttm else "—", "")
    table.add_row("ROIC (TTM)", f"{f.roic_ttm:.2f}%" if f.roic_ttm else "—", "")
    table.add_row("毛利率 (TTM)", f"{f.gross_margin_ttm:.2f}%" if f.gross_margin_ttm else "—", "")
    table.add_row("净利率 (TTM)", f"{f.net_margin_ttm:.2f}%" if f.net_margin_ttm else "—", "")
    console.print(table)

    # Growth
    if f.growth:
        g = f.growth
        console.print()
        console.print("[bold]成长性[/bold]")
        table2 = Table(show_header=True, header_style="bold")
        table2.add_column("指标", style="dim")
        table2.add_column("数值", justify="right")
        table2.add_row(
            "3年营收CAGR",
            f"{g.revenue_cagr_3y:.2f}%" if g.revenue_cagr_3y is not None else "—",
        )
        table2.add_row(
            "3年净利CAGR",
            f"{g.profit_cagr_3y:.2f}%" if g.profit_cagr_3y is not None else "—",
        )
        table2.add_row(
            "最新营收同比",
            f"{g.revenue_yoy_latest:.2f}%" if g.revenue_yoy_latest is not None else "—",
        )
        console.print(table2)

    # Solvency
    if f.solvency:
        console.print()
        console.print("[bold]偿债能力[/bold]")
        s = f.solvency
        table3 = Table(show_header=True, header_style="bold")
        table3.add_column("指标", style="dim")
        table3.add_column("数值", justify="right")
        table3.add_row("资产负债率", f"{s.debt_to_assets:.2f}%")
        if s.interest_bearing_debt_ratio:
            table3.add_row("有息负债率", f"{s.interest_bearing_debt_ratio:.2f}%")
        if s.current_ratio:
            table3.add_row("流动比率", f"{s.current_ratio:.2f}")
        if s.goodwill_to_equity:
            label = f"{s.goodwill_to_equity:.2f}%"
            if s.goodwill_to_equity > 30:
                label += f" [{COLOR_WARN}]⚠ 较高[/{COLOR_WARN}]"
            table3.add_row("商誉/净资产", label)
        console.print(table3)


def render_valuation(report: AnalysisReport) -> None:
    """Render valuation analysis section."""
    console.print(Panel("3. 估值分析", style=COLOR_SUBHEADER))

    v = report.valuation
    if v is None:
        console.print("[dim]估值数据未获取[/dim]")
        return

    table = Table(show_header=True, header_style="bold")
    table.add_column("指标", style="dim")
    table.add_column("当前值", justify="right")
    table.add_column("近5年分位", justify="right")
    table.add_column("判断")

    if v.pe_ttm:
        pct = f"{v.pe_pct_5y:.0f}%" if v.pe_pct_5y else "—"
        color = COLOR_GOOD if v.pe_pct_5y and v.pe_pct_5y < 30 else COLOR_BAD if v.pe_pct_5y and v.pe_pct_5y > 70 else ""
        table.add_row("PE (TTM)", f"{v.pe_ttm:.2f}", pct, f"[{color}]{v.valuation_level}[/{color}]" if color else v.valuation_level)

    if v.pb:
        pct = f"{v.pb_pct_5y:.0f}%" if v.pb_pct_5y else "—"
        table.add_row("PB", f"{v.pb:.2f}", pct, "")

    if v.peg:
        peg_color = COLOR_GOOD if v.peg < 1 else COLOR_BAD if v.peg > 2 else COLOR_WARN
        table.add_row("PEG", f"[{peg_color}]{v.peg:.2f}[/{peg_color}]", "—", "")

    console.print(table)
    console.print(f"  评估: {v.valuation_summary}")


def render_technical(report: AnalysisReport) -> None:
    """Render technical analysis section."""
    console.print(Panel("5. 技术面分析", style=COLOR_SUBHEADER))

    t = report.technical
    if t is None:
        console.print("[dim]技术分析数据未获取[/dim]")
        return

    # MAs
    console.print("[bold]均线系统[/bold]")
    table = Table(show_header=True, header_style="bold")
    table.add_column("均线", style="dim")
    table.add_column("数值", justify="right")
    table.add_column("价格位置")
    ma_map = [("MA5", t.ma.ma5), ("MA20", t.ma.ma20), ("MA60", t.ma.ma60), ("MA120", t.ma.ma120)]
    for name, val in ma_map:
        if val:
            pos = t.price_vs_ma.get(name, "—")
            color = COLOR_GOOD if "上方" in pos else COLOR_BAD if "下方" in pos else ""
            table.add_row(name, f"{val:.2f}", f"[{color}]{pos}[/{color}]" if color else pos)
    console.print(table)

    # Indicators
    console.print()
    console.print("[bold]技术指标[/bold]")
    table2 = Table(show_header=True, header_style="bold")
    table2.add_column("指标", style="dim")
    table2.add_column("数值", justify="right")
    table2.add_column("信号")
    if t.macd:
        table2.add_row("MACD", f"DIF={t.macd.dif:.2f} DEA={t.macd.dea:.2f}", t.macd.signal)
    if t.rsi_14:
        color = COLOR_BAD if t.rsi_14 > 70 else COLOR_GOOD if t.rsi_14 < 30 else ""
        table2.add_row("RSI(14)", f"{t.rsi_14:.2f}", f"[{color}]{t.rsi_status}[/{color}]" if color else t.rsi_status)
    if t.k is not None:
        table2.add_row("KDJ", f"K={t.k:.2f} D={t.d:.2f} J={t.j:.2f}", t.kdj_status)
    if t.bollinger_middle:
        table2.add_row("布林带", f"上={t.bollinger_upper:.2f} 中={t.bollinger_middle:.2f} 下={t.bollinger_lower:.2f}", t.bollinger_position)
    console.print(table2)
    console.print(f"  趋势: [{COLOR_NEUTRAL}]{t.trend_direction}[/{COLOR_NEUTRAL}] | "
                  f"强度: [{COLOR_NEUTRAL}]{t.trend_strength}[/{COLOR_NEUTRAL}]")


def render_comprehensive(report: AnalysisReport) -> None:
    """Render comprehensive assessment."""
    console.print(Panel("10. 综合评估", style=COLOR_SUBHEADER))

    console.print("[bold green]看多因素:[/bold green]")
    for i, f in enumerate(report.bull_factors, 1):
        if f:
            console.print(f"  {i}. {f}")

    console.print()
    console.print("[bold red]看空因素:[/bold red]")
    for i, f in enumerate(report.bear_factors, 1):
        if f:
            console.print(f"  {i}. {f}")

    console.print()
    console.print(f"[bold]风险收益特征:[/bold] {report.risk_reward_summary}")


def render_disclaimer() -> None:
    """Render risk disclaimer."""
    console.print()
    console.print(
        Panel(
            "[dim]本内容由AI基于公开数据生成，仅供学习研究，不构成投资建议。\n"
            "市场有风险，投资须谨慎。过往业绩不预示未来表现。[/dim]",
            title="⚠ 风险声明",
            border_style="yellow",
        )
    )


def render_full_report(report: AnalysisReport) -> None:
    """Render complete analysis report in terminal."""
    render_analysis_header(report)
    render_profile(report)
    console.print()
    render_fundamentals(report)
    console.print()
    render_valuation(report)
    console.print()
    render_technical(report)
    console.print()
    render_comprehensive(report)
    render_disclaimer()
