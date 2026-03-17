"""SEC EDGAR filing monitor."""

from __future__ import annotations

import httpx
from datetime import datetime, timedelta

from models import Company, Event, EventCategory, ImpactScore

# SEC EDGAR requires a User-Agent header with contact info
EDGAR_HEADERS = {
    "User-Agent": "Beacon/1.0 (competitive-intelligence-tool)",
    "Accept": "application/json",
}

# EDGAR full-text search API
EFTS_BASE = "https://efts.sec.gov/LATEST/search-index"
EDGAR_SUBMISSIONS = "https://data.sec.gov/submissions"

# Filing types and their significance
MATERIAL_FORMS = {"8-K", "8-K/A"}
FINANCIAL_FORMS = {"10-K", "10-K/A", "10-Q", "10-Q/A"}
IPO_FORMS = {"S-1", "S-1/A"}
INSIDER_FORMS = {"4", "4/A"}
ACTIVIST_FORMS = {"SC 13D", "SC 13D/A", "SC 13G", "SC 13G/A"}

HIGH_IMPACT_FORMS = MATERIAL_FORMS | IPO_FORMS | ACTIVIST_FORMS
MEDIUM_IMPACT_FORMS = FINANCIAL_FORMS | INSIDER_FORMS


class SECMonitor:
    """Monitor SEC EDGAR for company filings."""

    def __init__(self, client: httpx.AsyncClient | None = None):
        self.client = client

    async def scan(self, company: Company, days: int = 30) -> list[Event]:
        """Fetch recent SEC filings for a company."""
        if not company.cik:
            return []

        close_client = False
        client = self.client
        if client is None:
            client = httpx.AsyncClient(timeout=30)
            close_client = True

        try:
            events = await self._fetch_filings(client, company, days)
            return events
        finally:
            if close_client:
                await client.aclose()

    async def _fetch_filings(
        self, client: httpx.AsyncClient, company: Company, days: int
    ) -> list[Event]:
        """Fetch filings from EDGAR submissions endpoint."""
        cik = company.cik.lstrip("0") if company.cik else ""
        cik_padded = company.cik.zfill(10)
        url = f"{EDGAR_SUBMISSIONS}/CIK{cik_padded}.json"

        try:
            resp = await client.get(url, headers=EDGAR_HEADERS)
            resp.raise_for_status()
        except httpx.HTTPError as e:
            print(f"  [sec] Error fetching filings for {company.ticker}: {e}")
            return []

        data = resp.json()
        recent = data.get("filings", {}).get("recent", {})
        if not recent:
            return []

        cutoff = datetime.now() - timedelta(days=days)
        events = []

        forms = recent.get("form", [])
        dates = recent.get("filingDate", [])
        descriptions = recent.get("primaryDocDescription", [])
        accession_numbers = recent.get("accessionNumber", [])
        primary_docs = recent.get("primaryDocument", [])

        for i in range(len(forms)):
            filing_date_str = dates[i] if i < len(dates) else ""
            try:
                filing_date = datetime.strptime(filing_date_str, "%Y-%m-%d")
            except ValueError:
                continue

            if filing_date < cutoff:
                continue

            form_type = forms[i] if i < len(forms) else ""
            desc = descriptions[i] if i < len(descriptions) else ""
            accession = accession_numbers[i] if i < len(accession_numbers) else ""
            primary_doc = primary_docs[i] if i < len(primary_docs) else ""

            accession_clean = accession.replace("-", "")
            filing_url = (
                f"https://www.sec.gov/Archives/edgar/data/"
                f"{cik}/{accession_clean}/{primary_doc}"
            )

            category, impact = self._classify_filing(form_type)

            title = f"{company.ticker} — {form_type}"
            if desc:
                title += f": {desc}"

            events.append(
                Event(
                    source="sec",
                    title=title,
                    date=filing_date_str,
                    url=filing_url,
                    description=f"{form_type} filing for {company.name}",
                    category=category,
                    impact=impact,
                    metadata={"form_type": form_type, "accession": accession},
                )
            )

        return events

    def _classify_filing(
        self, form_type: str
    ) -> tuple[EventCategory, ImpactScore]:
        """Classify a filing by form type."""
        if form_type in HIGH_IMPACT_FORMS:
            return EventCategory.MATERIAL, ImpactScore.HIGH
        if form_type in MEDIUM_IMPACT_FORMS:
            return EventCategory.MATERIAL, ImpactScore.MEDIUM
        if form_type in INSIDER_FORMS:
            return EventCategory.STRATEGIC, ImpactScore.MEDIUM
        return EventCategory.ROUTINE, ImpactScore.LOW
