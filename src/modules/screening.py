"""Module 2: Multi-Condition Stock Screening.

Orchestrates the screening pipeline:
1. Fetch market universe
2. Apply default exclusions + user conditions
3. Score and rank candidates
4. Format and output results
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from loguru import logger
from rich.console import Console
from rich.table import Table

from src.data.pipeline import DataPipeline
from src.engines.screening import ScreeningConditions, ScreeningEngine

console = Console()


async def screen_stocks(
    conditions: ScreeningConditions,
    output: str = "terminal",
    output_dir: str = "output",
) -> list[dict[str, Any]]:
    """Execute multi-condition stock screening.

    Args:
        conditions: Parsed screening conditions
        output: Output format
        output_dir: Directory for file output

    Returns:
        List of scored candidates
    """
    console.print("[bold blue]🔎 正在筛选A股...[/bold blue]")

    # ── Step 1: Fetch Universe ──
    with console.status("[bold]获取全市场股票数据...[/bold]"):
        pipeline = DataPipeline()
        try:
            universe = await pipeline.fetch_market_universe()
            console.print(f"  已获取 {len(universe)} 只股票数据")
        except Exception as e:
            console.print(f"[red]❌ 获取市场数据失败: {e}[/red]")
            return []

    if universe.empty:
        console.print("[red]❌ 未获取到任何股票数据[/red]")
        return []

    # ── Step 2: Screen & Score ──
    with console.status("[bold]条件筛选与评分中...[/bold]"):
        engine = ScreeningEngine()
        results = engine.screen(universe, conditions)

    if not results:
        console.print("[yellow]未找到符合条件的结果。请放宽筛选条件后重试。[/yellow]")
        return []

    # ── Step 3: Output ──

    if output in ("terminal", "both"):
        _render_screening_results(results, conditions)

    return results


def _render_screening_results(
    results: list[dict[str, Any]],
    conditions: ScreeningConditions,
) -> None:
    """Render screening results in a Rich table."""
    console.print()
    console.print(f"[bold]📊 选股结果 (共 {len(results)} 只，按综合评分排序)[/bold]")

    # Build conditions summary
    cond_parts = []
    if conditions.industry:
        cond_parts.append(f"行业: {conditions.industry}")
    if conditions.pe_max:
        cond_parts.append(f"PE ≤ {conditions.pe_max}")
    if conditions.roe_min:
        cond_parts.append(f"ROE ≥ {conditions.roe_min}%")
    if conditions.market_cap_min:
        cond_parts.append(f"市值 ≥ {conditions.market_cap_min}亿")
    console.print(f"[dim]条件: {', '.join(cond_parts) if cond_parts else '默认筛选'}[/dim]")
    console.print()

    # Table
    table = Table(show_header=True, header_style="bold", expand=True)
    table.add_column("#", justify="right", style="dim", width=3)
    table.add_column("代码", style="cyan")
    table.add_column("名称", style="white")
    table.add_column("总分", justify="right", style="bold yellow")
    table.add_column("PE", justify="right")
    table.add_column("PB", justify="right")
    table.add_column("市值(亿)", justify="right")
    table.add_column("涨跌%", justify="right")
    table.add_column("行业", style="dim")

    for i, r in enumerate(results, 1):
        m = r["key_metrics"]
        change = m.get("change_pct")
        change_str = (
            f"[green]{change:+.2f}%[/green]" if change and change > 0
            else f"[red]{change:+.2f}%[/red]" if change and change < 0
            else "—"
        )

        pe = m.get("pe")
        pe_str = f"[green]{pe:.1f}[/green]" if pe and 0 < pe < 30 else f"{pe:.1f}" if pe else "—"

        table.add_row(
            str(i),
            r["code"],
            r["name"],
            f"{r['total_score']:.1f}",
            pe_str,
            f"{m.get('pb', 0):.2f}" if m.get("pb") else "—",
            f"{m.get('market_cap_yi', 0):.0f}" if m.get("market_cap_yi") else "—",
            change_str,
            m.get("industry", "—"),
        )

    console.print(table)

    # Dimension breakdown for top 5
    if len(results) >= 1:
        console.print()
        console.print("[bold]🔝 Top 5 评分明细[/bold]")
        detail_table = Table(show_header=True, header_style="bold")
        detail_table.add_column("股票", style="white")
        detail_table.add_column("总分", justify="right", style="bold yellow")
        detail_table.add_column("基本面", justify="right")
        detail_table.add_column("技术面", justify="right")
        detail_table.add_column("资金面", justify="right")
        detail_table.add_column("题材", justify="right")
        detail_table.add_column("催化/风险", justify="right")

        for r in results[:5]:
            s = r["dimension_scores"]
            detail_table.add_row(
                f"{r['name']}({r['code']})",
                f"{r['total_score']:.1f}",
                f"{s['fundamentals']:.0f}",
                f"{s['technical']:.0f}",
                f"{s['capital_flow']:.0f}",
                f"{s['theme']:.0f}",
                f"{s['catalyst_risk']:.0f}",
            )

        console.print(detail_table)

    # Disclaimer
    console.print()
    console.print(
        "[dim]本内容由AI基于公开数据生成，仅供学习研究，不构成投资建议。"
        "市场有风险，投资须谨慎。[/dim]"
    )
