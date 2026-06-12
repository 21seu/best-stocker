"""CRUD repository for persistent storage operations."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from loguru import logger
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.storage.database import get_session
from src.storage.models import Alert, NewsItem, ScreeningHistory, WatchlistItem


class WatchlistRepository:
    """CRUD operations for watchlist items."""

    def __init__(self, session: Session | None = None):
        self._session = session
        self._own_session = session is None

    def _get_session(self) -> Session:
        if self._session is not None:
            return self._session
        return get_session()

    def add(
        self,
        code: str,
        name: str = "",
        tags: str | None = None,
        importance: str = "中",
        notes: str | None = None,
    ) -> WatchlistItem:
        """Add a stock to the watchlist."""
        session = self._get_session()
        try:
            # Check if already exists
            existing = session.execute(
                select(WatchlistItem).where(WatchlistItem.stock_code == code)
            ).scalar_one_or_none()

            if existing:
                if existing.status == "移除":
                    existing.status = "正常"
                    existing.added_at = datetime.now()
                    if tags:
                        existing.user_tags = tags
                    if notes:
                        existing.notes = notes
                    session.commit()
                    logger.info(f"Reactivated watchlist item: {code}")
                    return existing
                logger.info(f"Watchlist item already exists: {code}")
                return existing

            item = WatchlistItem(
                stock_code=code,
                stock_name=name,
                user_tags=tags,
                importance=importance,
                notes=notes,
            )
            session.add(item)
            session.commit()
            session.refresh(item)
            logger.info(f"Added to watchlist: {code} {name}")
            return item
        finally:
            if self._own_session:
                session.close()

    def remove(self, code: str, soft: bool = True) -> bool:
        """Remove a stock from the watchlist.

        Args:
            code: Stock code
            soft: If True, mark as '移除' instead of deleting
        """
        session = self._get_session()
        try:
            item = session.execute(
                select(WatchlistItem).where(WatchlistItem.stock_code == code)
            ).scalar_one_or_none()

            if not item:
                logger.warning(f"Watchlist item not found: {code}")
                return False

            if soft:
                item.status = "移除"
            else:
                session.delete(item)

            session.commit()
            logger.info(f"Removed from watchlist: {code}")
            return True
        finally:
            if self._own_session:
                session.close()

    def list_all(self, active_only: bool = True) -> list[WatchlistItem]:
        """List all watchlist items."""
        session = self._get_session()
        try:
            stmt = select(WatchlistItem)
            if active_only:
                stmt = stmt.where(WatchlistItem.status == "正常")
            stmt = stmt.order_by(WatchlistItem.added_at.desc())
            return list(session.execute(stmt).scalars().all())
        finally:
            if self._own_session:
                session.close()

    def get(self, code: str) -> WatchlistItem | None:
        """Get a single watchlist item by code."""
        session = self._get_session()
        try:
            return session.execute(
                select(WatchlistItem).where(WatchlistItem.stock_code == code)
            ).scalar_one_or_none()
        finally:
            if self._own_session:
                session.close()

    def update_last_scanned(self, code: str) -> None:
        """Update the last scanned timestamp."""
        session = self._get_session()
        try:
            item = session.execute(
                select(WatchlistItem).where(WatchlistItem.stock_code == code)
            ).scalar_one_or_none()
            if item:
                item.last_scanned_at = datetime.now()
                session.commit()
        finally:
            if self._own_session:
                session.close()

    def count(self) -> int:
        """Count active watchlist items."""
        session = self._get_session()
        try:
            return session.query(WatchlistItem).where(WatchlistItem.status == "正常").count()
        finally:
            if self._own_session:
                session.close()


class NewsRepository:
    """CRUD operations for news items."""

    def __init__(self, session: Session | None = None):
        self._session = session
        self._own_session = session is None

    def _get_session(self) -> Session:
        if self._session is not None:
            return self._session
        return get_session()

    def save_batch(self, news_list: list[dict[str, Any]]) -> int:
        """Save multiple news items, skipping duplicates by title+code."""
        session = self._get_session()
        saved = 0
        try:
            for n in news_list:
                # Check duplicate
                exists = session.execute(
                    select(NewsItem).where(
                        NewsItem.stock_code == n.get("code", ""),
                        NewsItem.title == n.get("title", ""),
                    )
                ).scalar_one_or_none()

                if exists:
                    continue

                item = NewsItem(
                    stock_code=n.get("code", ""),
                    title=n.get("title", ""),
                    summary=n.get("summary", ""),
                    url=n.get("url", ""),
                    source=n.get("source", ""),
                    published_at=n.get("published_at"),
                    sentiment=n.get("sentiment", ""),
                    importance=n.get("importance", 1),
                    news_type=n.get("news_type", ""),
                    tags=",".join(n.get("tags", [])),
                )
                session.add(item)
                saved += 1

            session.commit()
            logger.info(f"Saved {saved} news items")
            return saved
        finally:
            if self._own_session:
                session.close()

    def get_for_stock(self, code: str, limit: int = 50) -> list[NewsItem]:
        """Get recent news for a stock."""
        session = self._get_session()
        try:
            return list(
                session.execute(
                    select(NewsItem)
                    .where(NewsItem.stock_code == code)
                    .order_by(NewsItem.published_at.desc().nulls_last())
                    .limit(limit)
                ).scalars().all()
            )
        finally:
            if self._own_session:
                session.close()

    def get_high_importance(self, min_stars: int = 4, limit: int = 20) -> list[NewsItem]:
        """Get high-importance news across all stocks."""
        session = self._get_session()
        try:
            return list(
                session.execute(
                    select(NewsItem)
                    .where(NewsItem.importance >= min_stars)
                    .order_by(NewsItem.importance.desc(), NewsItem.published_at.desc().nulls_last())
                    .limit(limit)
                ).scalars().all()
            )
        finally:
            if self._own_session:
                session.close()


class AlertRepository:
    """CRUD operations for alerts."""

    def __init__(self, session: Session | None = None):
        self._session = session
        self._own_session = session is None

    def _get_session(self) -> Session:
        if self._session is not None:
            return self._session
        return get_session()

    def create(
        self,
        stock_code: str,
        alert_type: str,
        title: str,
        description: str = "",
        importance: int = 5,
    ) -> Alert:
        """Create a new alert."""
        session = self._get_session()
        try:
            alert = Alert(
                stock_code=stock_code,
                alert_type=alert_type,
                title=title,
                description=description,
                importance=importance,
            )
            session.add(alert)
            session.commit()
            session.refresh(alert)
            logger.info(f"Alert created: [{alert_type}] {title}")
            return alert
        finally:
            if self._own_session:
                session.close()

    def get_unread(self, limit: int = 20) -> list[Alert]:
        """Get unread alerts."""
        session = self._get_session()
        try:
            return list(
                session.execute(
                    select(Alert)
                    .where(Alert.is_read == False)  # noqa: E712
                    .order_by(Alert.importance.desc(), Alert.created_at.desc())
                    .limit(limit)
                ).scalars().all()
            )
        finally:
            if self._own_session:
                session.close()

    def mark_read(self, alert_id: int) -> None:
        """Mark an alert as read."""
        session = self._get_session()
        try:
            alert = session.get(Alert, alert_id)
            if alert:
                alert.is_read = True
                session.commit()
        finally:
            if self._own_session:
                session.close()
