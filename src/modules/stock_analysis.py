"""Module 1: Individual Stock Deep Analysis.

Orchestrates the full 10-dimension analysis pipeline:
1. Data fetching via DataPipeline
2. Calculation via engines (fundamentals, technical, valuation)
3. Report building and formatting
4. Output (terminal + file export)
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from loguru import logger
from rich.console import Console

from src.data.pipeline import DataPipeline
from src.reports.builders import AnalysisReport, ReportBuilder
from src.reports.exporters import export_markdown
from src.reports.formatters import render_full_report

console = Console()


async def analyze_stock(
    code: str,
    output: str = "terminal",
    output_dir: str | Path = "output",
    dimensions: list[int] | None = None,
) -> AnalysisReport | None:
    """Execute a full 10-dimension stock analysis.

    Args:
        code: Stock code (6 digits)
        output: Output format ("terminal" or "md")
        output_dir: Directory for file output
        dimensions: Specific dimensions to analyze (1-10, None = all)

    Returns:
        AnalysisReport if successful, None if fatal error
    """
    console.print(f"[bold blue]🔍 正在分析 {code} ...[/bold blue]")

    # ── Step 1: Fetch Data ──
    pipeline = DataPipeline()

    with console.status(f"[bold]获取 {code} 数据中...[/bold]"):
        try:
            bundle = await pipeline.fetch_stock_bundle(code)
            logger.info(f"Data fetched: {bundle.summary()}")
        except Exception as e:
            console.print(f"[red]❌ 数据获取失败: {e}[/red]")
            return None

    if not bundle.has_data:
        console.print(f"[red]❌ 未能获取 {code} 的有效数据，请检查股票代码和网络连接。[/red]")
        return None

    console.print(f"  数据获取完成: {bundle.summary()}")

    # ── Step 2: Compute & Build Report ──
    with console.status("[bold]计算指标中...[/bold]"):
        builder = ReportBuilder()
        report = builder.build(bundle)

    # ── Step 3: Output ──

    if output == "terminal" or output == "both":
        render_full_report(report)

    if output in ("md", "both"):
        with console.status("[bold]导出报告中...[/bold]"):
            try:
                filepath = export_markdown(report, output_dir)
                console.print(f"[green]📄 报告已保存: {filepath}[/green]")
            except Exception as e:
                console.print(f"[red]报告导出失败: {e}[/red]")

    # Log errors for transparency
    if bundle.errors:
        console.print()
        console.print("[dim]以下数据未获取:[/dim]")
        for dtype, err in bundle.errors.items():
            console.print(f"  [dim]- {dtype}: {err}[/dim]")

    return report


async def analyze_batch(
    codes: list[str],
    output: str = "terminal",
    output_dir: str | Path = "output",
) -> list[AnalysisReport]:
    """Analyze multiple stocks sequentially.

    Args:
        codes: List of stock codes
        output: Output format
        output_dir: Directory for file output

    Returns:
        List of AnalysisReports (may contain None for failed analyses)
    """
    reports: list[AnalysisReport] = []
    for code in codes:
        report = await analyze_stock(code, output=output, output_dir=output_dir)
        if report:
            reports.append(report)
    return reports
