"""Module 3: News Monitoring and Alerts.

Manages a watchlist and scans for news/announcements/capital movements.
"""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta
from typing import Any

from loguru import logger
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from src.data.models import NewsItem as NewsItemModel
from src.data.pipeline import DataPipeline
from src.engines.news_tagging import NewsTaggingEngine, detect_special_events
from src.storage.models import Alert as AlertModel
from src.storage.models import NewsItem as NewsRecord
from src.storage.repository import AlertRepository, NewsRepository, WatchlistRepository

console = Console()

DISCLAIMER = (
    "[dim]本内容由AI基于公开数据生成，仅供学习研究，不构成投资建议。"
    "市场有风险，投资须谨慎。[/dim]"
)


class NewsMonitor:
    """News and alert monitoring module.

    Manages watchlist, scans for news, generates daily briefings.
    """

    def __init__(self):
        self.watchlist_repo = WatchlistRepository()
        self.news_repo = NewsRepository()
        self.alert_repo = AlertRepository()
        self.tagger = NewsTaggingEngine()

    # ── Watchlist Management ──────────────────────────────────────────────

    def add_stock(
        self, code: str, name: str = "", tags: str = "", importance: str = "中"
    ) -> str:
        """Add a stock to the watchlist."""
        item = self.watchlist_repo.add(
            code=code, name=name, tags=tags, importance=importance
        )
        return f"已添加 {item.stock_code} {item.stock_name} 到监控列表"

    def remove_stock(self, code: str) -> str:
        """Remove a stock from the watchlist."""
        success = self.watchlist_repo.remove(code)
        if success:
            return f"已从监控列表移除 {code}"
        return f"未在监控列表中找到 {code}"

    def list_watchlist(self) -> list[dict[str, Any]]:
        """List all stocks in the watchlist."""
        items = self.watchlist_repo.list_all(active_only=True)
        return [
            {
                "code": item.stock_code,
                "name": item.stock_name,
                "tags": item.user_tags or "",
                "importance": item.importance,
                "added_at": item.added_at,
            }
            for item in items
        ]

    # ── News Scanning ─────────────────────────────────────────────────────

    async def scan(
        self, codes: list[str] | None = None, days: int = 1
    ) -> list[dict[str, Any]]:
        """Scan for news for specified stocks or entire watchlist.

        Args:
            codes: Specific stock codes to scan (None = entire watchlist)
            days: Look back period in days

        Returns:
            List of tagged news items
        """
        # Determine which stocks to scan
        if codes is None:
            watchlist = self.watchlist_repo.list_all(active_only=True)
            codes = [w.stock_code for w in watchlist]
            if not codes:
                console.print("[yellow]监控列表为空，请先添加股票: best-stocker watchlist add <CODE>[/yellow]")
                return []

        console.print(f"[bold blue]📰 正在扫描 {len(codes)} 只股票的消息...[/bold blue]")

        pipeline = DataPipeline()
        all_news: list[dict[str, Any]] = []

        for code in codes:
            try:
                bundle = await pipeline.fetch_stock_bundle(code, data_types={"news"})
                if bundle.news:
                    all_news.extend(bundle.news)
            except Exception as e:
                logger.warning(f"News fetch failed for {code}: {e}")
                continue

        # Tag all news
        tagged = self.tagger.tag_batch(all_news) if all_news else []

        # Save to database
        if tagged:
            news_dicts = [
                {
                    "code": n.stock_code,
                    "title": n.title,
                    "summary": n.summary,
                    "url": n.url,
                    "source": n.source,
                    "published_at": n.published_at,
                    "sentiment": n.sentiment,
                    "importance": n.importance,
                    "news_type": n.news_type,
                    "tags": n.tags,
                }
                for n in tagged
            ]
            saved = self.news_repo.save_batch(news_dicts)
            console.print(f"  已保存 {saved} 条新消息")

        # Generate alerts for high-importance items
        alert_count = 0
        for n in tagged:
            if n.alert_triggered:
                self.alert_repo.create(
                    stock_code=n.stock_code,
                    alert_type=n.news_type or "公告",
                    title=n.title,
                    description=n.summary,
                    importance=n.importance,
                )
                alert_count += 1

        if alert_count > 0:
            console.print(f"[red]  ⚠ 触发 {alert_count} 条告警[/red]")

        # Update last scanned timestamp
        for code in codes:
            self.watchlist_repo.update_last_scanned(code)

        # Convert to dicts for display
        return [
            {
                "code": n.stock_code,
                "title": n.title,
                "sentiment": n.sentiment,
                "importance": n.importance,
                "news_type": n.news_type,
                "source": n.source,
                "published_at": n.published_at,
                "alert": n.alert_triggered,
                "alert_reason": n.alert_reason,
                "tags": n.tags,
            }
            for n in tagged
        ]

    # ── Daily Briefing ────────────────────────────────────────────────────

    async def generate_briefing(self, target_date: date | None = None) -> None:
        """Generate a daily news briefing for the watchlist."""
        if target_date is None:
            target_date = date.today()

        console.print()
        console.print(
            Panel(
                f"📋 A股监控列表消息简报 - {target_date}",
                style="bold blue",
                expand=False,
            )
        )
        console.print(f"数据截止时间: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
        console.print()

        # Scan latest news
        news = await self.scan(days=1)
        if not news:
            console.print("[dim]今日暂无新消息[/dim]")
            console.print(DISCLAIMER)
            return

        # Group by stock
        by_stock: dict[str, list[dict[str, Any]]] = {}
        for n in news:
            code = n["code"]
            if code not in by_stock:
                by_stock[code] = []
            by_stock[code].append(n)

        # ── Section 1: High-priority alerts ──
        high_priority = [n for n in news if n["importance"] >= 4]
        if high_priority:
            console.print("[bold red]1. 今日重点预警[/bold red]")
            console.print()
            alert_table = Table(show_header=True, header_style="bold")
            alert_table.add_column("股票", style="cyan")
            alert_table.add_column("事件", style="white")
            alert_table.add_column("标签", style="red")
            alert_table.add_column("重要性")
            alert_table.add_column("来源")

            for n in high_priority:
                alert_table.add_row(
                    n["code"],
                    n["title"][:60],
                    n["sentiment"],
                    "★" * n["importance"],
                    n.get("source", "—"),
                )
            console.print(alert_table)
            console.print()

        # ── Section 2: Stock-by-stock news ──
        console.print("[bold]2. 个股消息汇总[/bold]")
        console.print()

        for code, items in by_stock.items():
            # Get stock name from watchlist
            item = self.watchlist_repo.get(code)
            name = item.stock_name if item else code
            console.print(f"[bold cyan]{name} ({code})[/bold cyan]")

            stock_table = Table(show_header=True, header_style="bold")
            stock_table.add_column("标签", width=8)
            stock_table.add_column("★", justify="center", width=3)
            stock_table.add_column("消息", style="white")
            stock_table.add_column("来源", style="dim")

            for n in items[:10]:
                tag_color = (
                    "red" if "利多" in n.get("sentiment", "")
                    else "green" if "利空" in n.get("sentiment", "")
                    else "dim"
                )
                stock_table.add_row(
                    f"[{tag_color}]{n['sentiment']}[/{tag_color}]",
                    str(n["importance"]),
                    n["title"][:70],
                    n.get("source", "—"),
                )
            console.print(stock_table)
            console.print()

        # ── Section 3: Today's watch items ──
        console.print("[bold]3. 今日需重点关注[/bold]")
        console.print()
        if high_priority:
            for i, n in enumerate(high_priority[:5], 1):
                console.print(
                    f"  {i}. [{n['code']}] {n['title'][:80]} "
                    f"[{n.get('sentiment', '')}] ★{n['importance']}"
                )
        else:
            console.print("  [dim]今日无重大事件[/dim]")
        console.print()

        # ── Section 4: Unread alerts ──
        unread_alerts = self.alert_repo.get_unread(limit=10)
        if unread_alerts:
            console.print("[bold]4. 未读告警[/bold]")
            console.print()
            for alert in unread_alerts[:5]:
                console.print(
                    f"  [{alert.stock_code}] [{alert.alert_type}] {alert.title[:80]} "
                    f"★{alert.importance}"
                )
            console.print()

        console.print(DISCLAIMER)


# ── Convenience functions ────────────────────────────────────────────────────

async def run_scan(codes: list[str] | None = None, days: int = 1) -> None:
    """Run news scan and display results."""
    monitor = NewsMonitor()
    results = await monitor.scan(codes=codes, days=days)

    if not results:
        return

    # Display results
    table = Table(show_header=True, header_style="bold")
    table.add_column("股票", style="cyan", width=8)
    table.add_column("★", justify="center", width=2)
    table.add_column("标签", width=8)
    table.add_column("消息", style="white")
    table.add_column("来源", style="dim")

    for n in results[:30]:
        tag_color = (
            "red" if "利多" in n.get("sentiment", "")
            else "green" if "利空" in n.get("sentiment", "")
            else "dim"
        )
        table.add_row(
            n["code"],
            str(n["importance"]),
            f"[{tag_color}]{n['sentiment']}[/{tag_color}]",
            n["title"][:70],
            n.get("source", "—"),
        )

    console.print(table)
    console.print(DISCLAIMER)


async def run_briefing(date_str: str | None = None) -> None:
    """Run daily briefing."""
    monitor = NewsMonitor()
    target = date.fromisoformat(date_str) if date_str else date.today()
    await monitor.generate_briefing(target_date=target)
