"""USPTO patent monitor via PatentsView API."""

from __future__ import annotations

import httpx
from datetime import datetime, timedelta

from models import Company, Event, EventCategory, ImpactScore

# PatentsView API (free, no key required)
PATENTSVIEW_URL = "https://api.patentsview.org/patents/query"


class PatentMonitor:
    """Monitor USPTO PatentsView for company patents."""

    def __init__(self, client: httpx.AsyncClient | None = None):
        self.client = client

    async def scan(self, company: Company, days: int = 90) -> list[Event]:
        """Fetch recent patents for a company."""
        close_client = False
        client = self.client
        if client is None:
            client = httpx.AsyncClient(timeout=30)
            close_client = True

        try:
            events = await self._fetch_patents(client, company, days)
            return events
        finally:
            if close_client:
                await client.aclose()

    async def _fetch_patents(
        self, client: httpx.AsyncClient, company: Company, days: int
    ) -> list[Event]:
        """Query PatentsView API for recent patents by assignee."""
        cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")

        # Build query: assignee organization matches company name
        search_names = [company.name] + company.aliases

        # PatentsView uses a specific query language
        assignee_conditions = [
            {"_contains": {"assignee_organization": name}} for name in search_names
        ]

        query = {
            "_and": [
                {"_or": assignee_conditions},
                {"_gte": {"patent_date": cutoff}},
            ]
        }

        params = {
            "q": str(query).replace("'", '"'),
            "f": '["patent_number","patent_title","patent_abstract","patent_date","assignee_organization"]',
            "o": '{"page":1,"per_page":25}',
            "s": '[{"patent_date":"desc"}]',
        }

        try:
            resp = await client.get(PATENTSVIEW_URL, params=params)
            resp.raise_for_status()
        except httpx.HTTPError as e:
            print(f"  [patent] Error fetching patents for {company.ticker}: {e}")
            return []

        data = resp.json()
        patents = data.get("patents", [])
        if not patents:
            return []

        events = []
        for patent in patents:
            patent_num = patent.get("patent_number", "")
            title = patent.get("patent_title", "")
            abstract = patent.get("patent_abstract", "") or ""
            patent_date = patent.get("patent_date", "")

            url = f"https://patents.google.com/patent/US{patent_num}"

            # Truncate abstract
            snippet = abstract[:300] + "..." if len(abstract) > 300 else abstract

            category, impact = self._classify_patent(title, abstract)

            events.append(
                Event(
                    source="patent",
                    title=f"{company.ticker} Patent: {title}",
                    date=patent_date,
                    url=url,
                    description=snippet,
                    category=category,
                    impact=impact,
                    metadata={
                        "patent_number": patent_num,
                        "assignee": patent.get("assignee_organization", ""),
                    },
                )
            )

        return events

    def _classify_patent(
        self, title: str, abstract: str
    ) -> tuple[EventCategory, ImpactScore]:
        """Classify patent significance by keyword analysis."""
        text = f"{title} {abstract}".lower()

        high_signal = [
            "artificial intelligence", "machine learning", "neural network",
            "autonomous", "self-driving", "quantum",
            "gene therapy", "crispr", "mrna",
            "blockchain", "cryptocurrency",
            "fusion", "nuclear",
        ]

        for kw in high_signal:
            if kw in text:
                return EventCategory.STRATEGIC, ImpactScore.HIGH

        return EventCategory.STRATEGIC, ImpactScore.LOW
