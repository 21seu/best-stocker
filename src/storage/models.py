"""SQLAlchemy ORM models for persistent storage.

Tables:
- watchlist: User's monitored stocks
- news_items: Archived news/announcements
- alerts: Alert history for special events
- screening_history: Saved screening results
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class WatchlistItem(Base):
    """A stock in the user's monitoring watchlist."""

    __tablename__ = "watchlist"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    stock_code: Mapped[str] = mapped_column(String(12), unique=True, index=True, comment="6-digit stock code")
    stock_name: Mapped[str] = mapped_column(String(50), default="", comment="Stock name")
    added_at: Mapped[datetime] = mapped_column(DateTime, default=func.now(), comment="When added to watchlist")
    user_tags: Mapped[str | None] = mapped_column(String(200), nullable=True, comment="Comma-separated tags")
    importance: Mapped[str] = mapped_column(String(10), default="中", comment="Importance: 高/中/低")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True, comment="User notes")
    alert_enabled: Mapped[bool] = mapped_column(Boolean, default=True, comment="Whether alerts are enabled")
    status: Mapped[str] = mapped_column(String(10), default="正常", comment="Status: 正常/暂停/移除")
    last_scanned_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="Last scan time")

    def __repr__(self) -> str:
        return f"<Watchlist {self.stock_code} {self.stock_name}>"


class NewsItem(Base):
    """Archived news/announcement item."""

    __tablename__ = "news_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    stock_code: Mapped[str] = mapped_column(String(12), index=True, comment="Related stock code")
    title: Mapped[str] = mapped_column(String(500), comment="News title")
    summary: Mapped[str | None] = mapped_column(Text, nullable=True, comment="News summary")
    url: Mapped[str | None] = mapped_column(String(1000), nullable=True, comment="Source URL")
    source: Mapped[str] = mapped_column(String(50), default="", comment="Source name")
    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="Original publish time")
    sentiment: Mapped[str | None] = mapped_column(String(10), nullable=True, comment="利多/利空/中性/待验证")
    importance: Mapped[int] = mapped_column(Integer, default=1, comment="Importance 1-5 stars")
    news_type: Mapped[str | None] = mapped_column(String(20), nullable=True, comment="财报/公告/行业/研报/资金/政策")
    tags: Mapped[str | None] = mapped_column(String(200), nullable=True, comment="Comma-separated tags")
    alert_triggered: Mapped[bool] = mapped_column(Boolean, default=False, comment="Whether alert was triggered")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())

    def __repr__(self) -> str:
        return f"<News {self.stock_code} [{self.sentiment}★{self.importance}] {self.title[:40]}>"


class Alert(Base):
    """Special event alert."""

    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    stock_code: Mapped[str] = mapped_column(String(12), index=True)
    alert_type: Mapped[str] = mapped_column(String(50), comment="业绩变脸/重大重组/控制权变更/立案调查/ST风险/解禁/减持/诉讼/商誉")
    title: Mapped[str] = mapped_column(String(500))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    importance: Mapped[int] = mapped_column(Integer, default=5, comment="1-5 stars")
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())

    def __repr__(self) -> str:
        return f"<Alert {self.stock_code} [{self.alert_type}] ★{self.importance}>"


class ScreeningHistory(Base):
    """Saved screening query and results."""

    __tablename__ = "screening_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conditions_json: Mapped[str] = mapped_column(Text, comment="JSON serialized screening conditions")
    result_json: Mapped[str | None] = mapped_column(Text, nullable=True, comment="JSON serialized top results")
    result_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())

    def __repr__(self) -> str:
        return f"<ScreeningHistory {self.id} ({self.result_count} results)>"
