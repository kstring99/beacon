"""Job postings monitor."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from html import unescape
from urllib.parse import quote_plus

import httpx

from models import Company, Event, EventCategory, ImpactScore

# Google search for job postings on common boards
GOOGLE_NEWS_JOBS_RSS = (
    "https://news.google.com/rss/search?q={query}&hl=en-US&gl=US&ceid=US:en"
)

# Hiring signal keywords
EXPANSION_KEYWORDS = [
    "hiring", "new office", "expanding", "new location",
    "headcount", "growth", "recruiting",
]

AI_TEAM_KEYWORDS = [
    "ai engineer", "machine learning", "data scientist",
    "ai research", "llm", "deep learning", "ml engineer",
    "ai team", "artificial intelligence",
]

LEADERSHIP_KEYWORDS = [
    "vp of", "vice president", "director of", "head of",
    "chief", "c-suite", "executive",
]

LAYOFF_KEYWORDS = [
    "layoff", "laid off", "workforce reduction", "restructuring",
    "downsizing", "job cuts", "severance",
]


class JobsMonitor:
    """Monitor hiring signals via news and job board searches."""

    def __init__(self, client: httpx.AsyncClient | None = None):
        self.client = client

    async def scan(self, company: Company, days: int = 30) -> list[Event]:
        """Detect hiring patterns via news search."""
        close_client = False
        client = self.client
        if client is None:
            client = httpx.AsyncClient(timeout=30)
            close_client = True

        try:
            events = []

            # Search for hiring news
            hiring_events = await self._search_hiring_news(client, company, days)
            events.extend(hiring_events)

            return events
        finally:
            if close_client:
                await client.aclose()

    async def _search_hiring_news(
        self, client: httpx.AsyncClient, company: Company, days: int
    ) -> list[Event]:
        """Search for hiring-related news via Google News RSS."""
        terms = [
            f'"{company.name}" hiring',
            f'"{company.name}" jobs layoffs',
        ]

        events = []
        cutoff = datetime.now() - timedelta(days=days)

        for term in terms:
            query = quote_plus(term)
            url = GOOGLE_NEWS_JOBS_RSS.format(query=query)

            try:
                resp = await client.get(url, follow_redirects=True)
                resp.raise_for_status()
            except httpx.HTTPError as e:
                print(f"  [jobs] Error searching hiring news: {e}")
                continue

            try:
                root = ET.fromstring(resp.text)
            except ET.ParseError:
                continue

            for item in root.iter("item"):
                title_el = item.find("title")
                link_el = item.find("link")
                pub_date_el = item.find("pubDate")
                desc_el = item.find("description")

                title = unescape(title_el.text or "") if title_el is not None else ""
                link = link_el.text or "" if link_el is not None else ""
                description = (
                    unescape(desc_el.text or "") if desc_el is not None else ""
                )
                description = re.sub(r"<[^>]+>", "", description).strip()

                pub_date = None
                if pub_date_el is not None and pub_date_el.text:
                    try:
                        pub_date = parsedate_to_datetime(pub_date_el.text)
                    except (ValueError, TypeError):
                        continue

                if pub_date and pub_date.replace(tzinfo=None) < cutoff:
                    continue

                date_str = pub_date.strftime("%Y-%m-%d") if pub_date else ""
                category, impact = self._classify_hiring_signal(title, description)

                snippet = (
                    description[:300] + "..."
                    if len(description) > 300
                    else description
                )

                events.append(
                    Event(
                        source="jobs",
                        title=title,
                        date=date_str,
                        url=link,
                        description=snippet,
                        category=category,
                        impact=impact,
                        metadata={"signal_type": self._detect_signal(title, description)},
                    )
                )

        # Deduplicate
        seen: set[str] = set()
        unique = []
        for event in events:
            normalized = re.sub(r"[^a-z0-9]", "", event.title.lower())[:80]
            if normalized not in seen:
                seen.add(normalized)
                unique.append(event)
        return unique

    def _detect_signal(self, title: str, description: str) -> str:
        """Detect the type of hiring signal."""
        text = f"{title} {description}".lower()

        if any(kw in text for kw in LAYOFF_KEYWORDS):
            return "layoff"
        if any(kw in text for kw in AI_TEAM_KEYWORDS):
            return "ai_hiring"
        if any(kw in text for kw in LEADERSHIP_KEYWORDS):
            return "leadership_hiring"
        if any(kw in text for kw in EXPANSION_KEYWORDS):
            return "expansion"
        return "general"

    def _classify_hiring_signal(
        self, title: str, description: str
    ) -> tuple[EventCategory, ImpactScore]:
        """Classify hiring signal significance."""
        signal = self._detect_signal(title, description)

        if signal == "layoff":
            return EventCategory.MATERIAL, ImpactScore.HIGH
        if signal in ("ai_hiring", "leadership_hiring"):
            return EventCategory.STRATEGIC, ImpactScore.MEDIUM
        if signal == "expansion":
            return EventCategory.STRATEGIC, ImpactScore.MEDIUM
        return EventCategory.ROUTINE, ImpactScore.LOW
