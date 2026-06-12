"""best-stocker CLI entry point.

Usage:
    best-stocker analyze <CODE>              # Deep stock analysis (Module 1)
    best-stocker screen [OPTIONS]            # Multi-condition screening (Module 2)
    best-stocker watchlist <add|remove|list> # Watchlist management (Module 3)
    best-stocker news <scan|briefing>        # News monitoring (Module 3)
    best-stocker config <show|set>           # Configuration management
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Annotated, Optional

import typer
from loguru import logger
from rich.console import Console
from rich.panel import Panel

from src import __version__

app = typer.Typer(
    name="best-stocker",
    help="全能A股研究助手 - All-purpose A-share Research Assistant",
    add_completion=False,
    no_args_is_help=True,
)

console = Console()

# ── Constants ────────────────────────────────────────────────────────────────

DISCLAIMER = (
    "[dim]本内容由AI基于公开数据生成，仅供学习研究，不构成投资建议。"
    "市场有风险，投资须谨慎。[/dim]"
)


def _setup_logging(verbose: bool = False) -> None:
    """Configure Loguru logging."""
    logger.remove()
    level = "DEBUG" if verbose else "INFO"
    logger.add(
        sys.stderr,
        level=level,
        format="<level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan> - <level>{message}</level>",
        colorize=True,
    )


def _check_refusal(text: str) -> None:
    """Check input against refusal rules. Exits if blocked."""
    from src.core.refusal import get_refusal_engine

    engine = get_refusal_engine()
    result = engine.check(text)
    if not result.allowed:
        console.print()
        console.print(Panel(result.response, title="⚠ 请求被拒绝", border_style="red"))
        console.print()
        raise typer.Exit(code=1)


# ── Global callback ──────────────────────────────────────────────────────────

@app.callback()
def main_callback(
    ctx: typer.Context,
    verbose: Annotated[
        bool,
        typer.Option("--verbose", "-v", help="启用详细日志输出"),
    ] = False,
    version: Annotated[
        bool,
        typer.Option("--version", help="显示版本信息"),
    ] = False,
):
    """best-stocker - 全能A股研究助手."""
    if version:
        console.print(f"best-stocker v{__version__}")
        raise typer.Exit()

    _setup_logging(verbose)
    # Store in context for subcommands
    ctx.ensure_object(dict)
    ctx.obj["verbose"] = verbose


# ═══════════════════════════════════════════════════════════════════════════════
# Module 1: Stock Deep Analysis
# ═══════════════════════════════════════════════════════════════════════════════

analyze_app = typer.Typer(help="个股深度分析", no_args_is_help=True)
app.add_typer(analyze_app, name="analyze")


@analyze_app.command("stock")
def analyze_stock_cmd(
    code: Annotated[
        str,
        typer.Argument(help="股票代码 (6位数字，如 600519)"),
    ],
    dimensions: Annotated[
        Optional[str],
        typer.Option("--dimensions", "-d", help="分析维度 (1-10，逗号分隔，默认全部)"),
    ] = None,
    output: Annotated[
        str,
        typer.Option("--output", "-o", help="输出格式: terminal, md, both"),
    ] = "terminal",
    output_dir: Annotated[
        Optional[Path],
        typer.Option("--output-dir", help="文件输出目录"),
    ] = None,
):
    """对指定股票进行十维深度分析。

    示例:
        best-stocker analyze 600519
        best-stocker analyze 000858 --dimensions 1,2,3,7,9
        best-stocker analyze 600519 --output md
    """
    import asyncio

    from src.data.symbols import is_valid_a_share, normalize_code

    _check_refusal(f"分析股票 {code}")

    # Validate code
    if not is_valid_a_share(code):
        console.print(f"[red]❌ 无效的股票代码: {code}[/red]")
        console.print("请输入6位A股数字代码 (如 600519、000858、300750)")
        raise typer.Exit(code=1)

    normalized = normalize_code(code)

    # Parse dimensions
    dims = None
    if dimensions:
        try:
            dims = [int(d.strip()) for d in dimensions.split(",") if d.strip()]
        except ValueError:
            console.print("[red]❌ 维度参数格式错误，请使用逗号分隔的数字 (如: 1,2,3,7,9)[/red]")
            raise typer.Exit(code=1)

    # Run analysis
    try:
        asyncio.run(
            _run_analysis(
                code=normalized,
                output=output,
                output_dir=str(output_dir) if output_dir else "output",
                dimensions=dims,
            )
        )
    except Exception as e:
        console.print(f"[red]❌ 分析过程出错: {e}[/red]")
        logger.exception("Analysis failed")
        raise typer.Exit(code=1)


async def _run_analysis(
    code: str,
    output: str = "terminal",
    output_dir: str = "output",
    dimensions: list[int] | None = None,
) -> None:
    """Run the analysis pipeline."""
    from src.modules.stock_analysis import analyze_stock as do_analyze

    report = await do_analyze(
        code=code,
        output=output,
        output_dir=output_dir,
        dimensions=dimensions,
    )

    if report is None:
        console.print("[red]❌ 分析未能生成有效报告[/red]")
        raise typer.Exit(code=1)


# ═══════════════════════════════════════════════════════════════════════════════
# Module 2: Multi-Condition Screening
# ═══════════════════════════════════════════════════════════════════════════════

screen_app = typer.Typer(help="多条件智能选股", no_args_is_help=True)
app.add_typer(screen_app, name="screen")


@screen_app.command("run")
def screen_stocks(
    industry: Annotated[
        Optional[str],
        typer.Option("--industry", "-i", help="行业筛选 (如: 医药、半导体、新能源)"),
    ] = None,
    pe_min: Annotated[
        Optional[float],
        typer.Option("--pe-min", help="最低市盈率 (TTM)"),
    ] = None,
    pe_max: Annotated[
        Optional[float],
        typer.Option("--pe-max", help="最高市盈率 (TTM)"),
    ] = None,
    pb_max: Annotated[
        Optional[float],
        typer.Option("--pb-max", help="最高市净率"),
    ] = None,
    roe_min: Annotated[
        Optional[float],
        typer.Option("--roe-min", help="最低ROE (%%)"),
    ] = None,
    market_cap_min: Annotated[
        Optional[float],
        typer.Option("--market-cap-min", help="最低总市值 (亿元)"),
    ] = None,
    market_cap_max: Annotated[
        Optional[float],
        typer.Option("--market-cap-max", help="最高总市值 (亿元)"),
    ] = None,
    market: Annotated[
        Optional[str],
        typer.Option("--market", "-m", help="市场: 主板/创业板/科创板/北交所"),
    ] = None,
    concept: Annotated[
        Optional[str],
        typer.Option("--concept", "-c", help="概念板块筛选"),
    ] = None,
    top_n: Annotated[
        int,
        typer.Option("--top", "-n", help="返回数量"),
    ] = 50,
    output: Annotated[
        str,
        typer.Option("--output", "-o", help="输出格式: terminal, md, xlsx"),
    ] = "terminal",
):
    """根据条件筛选A股股票。

    示例:
        best-stocker screen --industry 医药 --pe-max 30 --roe-min 15
        best-stocker screen --roe-min 20 --market-cap-min 100 --top 20
        best-stocker screen --concept 人工智能 --pe-max 50
    """
    conditions_text = f"筛选: industry={industry}, pe={pe_min}-{pe_max}, roe>={roe_min}"
    _check_refusal(conditions_text)

    import asyncio
    from src.engines.screening import ScreeningConditions

    cond = ScreeningConditions(
        industry=industry,
        pe_min=pe_min,
        pe_max=pe_max,
        pb_max=pb_max,
        roe_min=roe_min,
        market_cap_min=market_cap_min,
        market_cap_max=market_cap_max,
        market=market,
        concepts=[concept] if concept else None,
        top_n=top_n,
    )

    try:
        asyncio.run(
            _run_screening(conditions=cond, output=output)
        )
    except Exception as e:
        console.print(f"[red]❌ 筛选过程出错: {e}[/red]")
        logger.exception("Screening failed")
        raise typer.Exit(code=1)


async def _run_screening(conditions, output: str = "terminal") -> None:
    """Run the screening pipeline."""
    from src.modules.screening import screen_stocks as do_screen

    await do_screen(conditions=conditions, output=output)


# ═══════════════════════════════════════════════════════════════════════════════
# Module 3: Watchlist & News Monitoring
# ═══════════════════════════════════════════════════════════════════════════════

watchlist_app = typer.Typer(help="监控列表管理", no_args_is_help=True)
app.add_typer(watchlist_app, name="watchlist")

news_app = typer.Typer(help="消息监控", no_args_is_help=True)
app.add_typer(news_app, name="news")


@watchlist_app.command("add")
def watchlist_add(
    codes: Annotated[
        list[str],
        typer.Argument(help="要添加的股票代码 (可多个)"),
    ],
    tags: Annotated[
        Optional[str],
        typer.Option("--tags", "-t", help="关注标签 (逗号分隔，如: 持仓,观察,事件驱动)"),
    ] = None,
    importance: Annotated[
        str,
        typer.Option("--importance", help="重要级别: 高/中/低"),
    ] = "中",
):
    """将股票加入消息监控列表。

    示例:
        best-stocker watchlist add 600519
        best-stocker watchlist add 600519 000858 300750 --tags 持仓 --importance 高
    """
    code_list = ", ".join(codes)
    from src.storage.database import init_db
    from src.modules.news_monitor import NewsMonitor

    init_db()
    monitor = NewsMonitor()
    for code in codes:
        result = monitor.add_stock(code=code, tags=tags, importance=importance)
        console.print(f"[bold green]📌 {result}[/bold green]")


@watchlist_app.command("remove")
def watchlist_remove(
    codes: Annotated[
        list[str],
        typer.Argument(help="要移除的股票代码 (可多个)"),
    ],
):
    """从监控列表移除股票。

    示例:
        best-stocker watchlist remove 600519
    """
    from src.storage.database import init_db
    from src.modules.news_monitor import NewsMonitor

    init_db()
    monitor = NewsMonitor()
    for code in codes:
        result = monitor.remove_stock(code)
        console.print(f"[bold]🗑 {result}[/bold]")


@watchlist_app.command("list")
def watchlist_list():
    """显示当前监控列表。"""
    from src.storage.database import init_db
    from src.modules.news_monitor import NewsMonitor
    from rich.table import Table as RichTable

    init_db()
    monitor = NewsMonitor()
    items = monitor.list_watchlist()

    if not items:
        console.print("[dim]监控列表为空，使用 'best-stocker watchlist add <CODE>' 添加股票[/dim]")
    else:
        table = RichTable(show_header=True, header_style="bold")
        table.add_column("代码", style="cyan")
        table.add_column("名称")
        table.add_column("标签")
        table.add_column("重要级别")
        table.add_column("加入时间")
        for item in items:
            table.add_row(
                item["code"], item["name"], item["tags"],
                item["importance"],
                item["added_at"].strftime("%Y-%m-%d") if item["added_at"] else "—"
            )
        console.print(table)


@news_app.command("scan")
def news_scan(
    codes: Annotated[
        Optional[list[str]],
        typer.Argument(help="要扫描的股票代码 (不指定则扫描整个监控列表)"),
    ] = None,
    days: Annotated[
        int,
        typer.Option("--days", "-d", help="回溯天数"),
    ] = 1,
):
    """扫描指定股票或监控列表的最新消息。

    示例:
        best-stocker news scan
        best-stocker news scan 600519 000858 --days 3
    """
    import asyncio
    from src.modules.news_monitor import run_scan

    try:
        asyncio.run(run_scan(codes=list(codes) if codes else None, days=days))
    except Exception as e:
        console.print(f"[red]❌ 消息扫描出错: {e}[/red]")
        logger.exception("News scan failed")


@news_app.command("briefing")
def news_briefing(
    date: Annotated[
        Optional[str],
        typer.Option("--date", help="指定日期 (YYYY-MM-DD，默认今天)"),
    ] = None,
):
    """生成每日消息简报。

    示例:
        best-stocker news briefing
        best-stocker news briefing --date 2026-06-11
    """
    import asyncio
    from src.modules.news_monitor import run_briefing

    try:
        asyncio.run(run_briefing(date_str=date))
    except Exception as e:
        console.print(f"[red]❌ 简报生成出错: {e}[/red]")
        logger.exception("Briefing failed")


# ═══════════════════════════════════════════════════════════════════════════════
# Config Management
# ═══════════════════════════════════════════════════════════════════════════════

config_app = typer.Typer(help="配置管理", no_args_is_help=True)
app.add_typer(config_app, name="config")


@config_app.command("show")
def config_show():
    """显示当前配置。"""
    from src.config import get_config

    cfg = get_config()
    console.print("[bold blue]⚙ 当前配置[/bold blue]")
    console.print_json(cfg.model_dump_json(indent=2))


@config_app.command("check")
def config_check():
    """检查环境和依赖状态。"""
    import platform

    console.print("[bold blue]🔧 环境检查[/bold blue]")
    console.print(f"  Python: {platform.python_version()}")
    console.print(f"  系统: {platform.system()} {platform.release()}")

    # Check akshare
    try:
        import akshare

        console.print(f"  akshare: {akshare.__version__} ✓")
    except ImportError:
        console.print("  akshare: [red]未安装 ✗[/red]")

    # Check other key deps
    for dep in ["pandas", "numpy", "httpx", "sqlalchemy", "rich", "yaml"]:
        try:
            __import__(dep)
            console.print(f"  {dep}: ✓")
        except ImportError:
            console.print(f"  {dep}: [red]✗[/red]")

    # Check config
    from src.config import CONFIG_DIR, PROJECT_ROOT

    console.print(f"  项目目录: {PROJECT_ROOT}")
    console.print(f"  配置目录: {CONFIG_DIR}")

    default_config = CONFIG_DIR / "default.yaml"
    if default_config.exists():
        console.print(f"  配置文件: {default_config} ✓")
    else:
        console.print(f"  配置文件: [red]缺失 ✗[/red]")

    # Check refusal rules
    refusal_config = CONFIG_DIR / "refusal_rules.yaml"
    if refusal_config.exists():
        console.print(f"  拒绝规则: {refusal_config} ✓")
        from src.core.refusal import get_refusal_engine

        engine = get_refusal_engine()
        console.print(f"  已加载规则: {len(engine.rules)} 条")
    else:
        console.print(f"  拒绝规则: [red]缺失 ✗[/red]")


# ═══════════════════════════════════════════════════════════════════════════════
# Entry Point
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    """Entry point for CLI."""
    app()


if __name__ == "__main__":
    main()
