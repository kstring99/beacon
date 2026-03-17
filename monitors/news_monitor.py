"""News monitor via RSS feeds."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from html import unescape
from urllib.parse import quote_plus

import httpx

from models import Company, Event, EventCategory, ImpactScore

# RSS feed URLs
GOOGLE_NEWS_RSS = "https://news.google.com/rss/search?q={query}&hl=en-US&gl=US&ceid=US:en"
GLOBENEWSWIRE_RSS = "https://www.globenewswire.com/RssFeed/subjectcode/01-Business%20Operations/feedTitle/GlobeNewswire%20-%20Business%20Operations"
BUSINESSWIRE_RSS = "https://feed.businesswire.com/rss/home/?rss=G1QFDERJXkJeEFpRWQ=="
PRNEWSWIRE_RSS = "https://www.prnewswire.com/rss/news-releases-list.rss"

# Keywords that indicate high-impact news
MATERIAL_KEYWORDS = [
    "acquisition", "acquire", "merger", "merge", "buyout",
    "ipo", "earnings", "revenue", "profit", "loss",
    "ceo", "cfo", "cto", "executive", "leadership",
    "layoff", "restructuring", "bankruptcy", "lawsuit", "sec investigation",
    "fda approval", "recall", "data breach", "hack",
]

STRATEGIC_KEYWORDS = [
    "partnership", "collaboration", "launch", "expand",
    "patent", "innovation", "ai", "autonomous",
    "contract", "deal", "investment", "funding",
]


class NewsMonitor:
    """Monitor news via Google News and wire service RSS feeds."""

    def __init__(self, client: httpx.AsyncClient | None = None):
        self.client = client

    async def scan(self, company: Company, days: int = 7) -> list[Event]:
        """Fetch recent news for a company from multiple RSS sources."""
        close_client = False
        client = self.client
        if client is None:
            client = httpx.AsyncClient(timeout=30)
            close_client = True

        try:
            events = []

            # Google News RSS — most reliable free source
            google_events = await self._fetch_google_news(client, company, days)
            events.extend(google_events)

            # Wire services — filter by company name
            wire_events = await self._fetch_wire_services(client, company, days)
            events.extend(wire_events)

            # Deduplicate by title similarity
            events = self._deduplicate(events)
            return events
        finally:
            if close_client:
                await client.aclose()

    async def _fetch_google_news(
        self, client: httpx.AsyncClient, company: Company, days: int
    ) -> list[Event]:
        """Fetch from Google News RSS."""
        query = quote_plus(f'"{company.name}" OR "{company.ticker}"')
        url = GOOGLE_NEWS_RSS.format(query=query)

        return await self._parse_rss(client, url, company, days, "Google News")

    async def _fetch_wire_services(
        self, client: httpx.AsyncClient, company: Company, days: int
    ) -> list[Event]:
        """Fetch from wire service RSS feeds, filtered by company."""
        events = []
        feeds = [
            (GLOBENEWSWIRE_RSS, "GlobeNewswire"),
            (BUSINESSWIRE_RSS, "BusinessWire"),
            (PRNEWSWIRE_RSS, "PRNewswire"),
        ]

        for feed_url, source_name in feeds:
            feed_events = await self._parse_rss(
                client, feed_url, company, days, source_name
            )
            events.extend(feed_events)

        return events

    async def _parse_rss(
        self,
        client: httpx.AsyncClient,
        url: str,
        company: Company,
        days: int,
        source_name: str,
    ) -> list[Event]:
        """Parse an RSS feed and extract relevant items."""
        try:
            resp = await client.get(url, follow_redirects=True)
            resp.raise_for_status()
        except httpx.HTTPError as e:
            print(f"  [news] Error fetching {source_name}: {e}")
            return []

        try:
            root = ET.fromstring(resp.text)
        except ET.ParseError:
            return []

        cutoff = datetime.now() - timedelta(days=days)
        events = []
        search_terms = self._build_search_terms(company)

        for item in root.iter("item"):
            title_el = item.find("title")
            link_el = item.find("link")
            pub_date_el = item.find("pubDate")
            desc_el = item.find("description")

            title = unescape(title_el.text or "") if title_el is not None else ""
            link = link_el.text or "" if link_el is not None else ""
            description = unescape(desc_el.text or "") if desc_el is not None else ""

            # Strip HTML from description
            description = re.sub(r"<[^>]+>", "", description).strip()

            # Parse date
            pub_date = None
            if pub_date_el is not None and pub_date_el.text:
                try:
                    pub_date = parsedate_to_datetime(pub_date_el.text)
                except (ValueError, TypeError):
                    continue

            if pub_date and pub_date.replace(tzinfo=None) < cutoff:
                continue

            # For wire services, filter by company relevance
            if source_name != "Google News":
                text = f"{title} {description}".lower()
                if not any(term in text for term in search_terms):
                    continue

            date_str = pub_date.strftime("%Y-%m-%d") if pub_date else ""
            category, impact = self._classify_news(title, description)

            # Truncate long descriptions
            snippet = description[:300] + "..." if len(description) > 300 else description

            events.append(
                Event(
                    source="news",
                    title=title,
                    date=date_str,
                    url=link,
                    description=snippet,
                    category=category,
                    impact=impact,
                    metadata={"news_source": source_name},
                )
            )

        return events

    def _build_search_terms(self, company: Company) -> list[str]:
        """Build lowercase search terms for filtering."""
        terms = [company.name.lower(), company.ticker.lower()]
        terms.extend(a.lower() for a in company.aliases)
        return terms

    def _classify_news(
        self, title: str, description: str
    ) -> tuple[EventCategory, ImpactScore]:
        """Classify news by keyword matching."""
        text = f"{title} {description}".lower()

        for kw in MATERIAL_KEYWORDS:
            if kw in text:
                return EventCategory.MATERIAL, ImpactScore.HIGH

        for kw in STRATEGIC_KEYWORDS:
            if kw in text:
                return EventCategory.STRATEGIC, ImpactScore.MEDIUM

        return EventCategory.ROUTINE, ImpactScore.LOW

    def _deduplicate(self, events: list[Event]) -> list[Event]:
        """Remove near-duplicate events by normalized title."""
        seen: set[str] = set()
        unique = []
        for event in events:
            normalized = re.sub(r"[^a-z0-9]", "", event.title.lower())[:80]
            if normalized not in seen:
                seen.add(normalized)
                unique.append(event)
        return unique
