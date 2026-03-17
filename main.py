#!/usr/bin/env python3
"""Beacon — Real-time competitive intelligence engine.

Point it at any company. Know everything.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import datetime

import httpx

from models import Company, Event, ImpactScore, load_companies, save_company
from monitors import SECMonitor, NewsMonitor, PatentMonitor, JobsMonitor
from detector import classify_events, sort_events, filter_events, summarize_events
from brief import generate_brief


async def run_scan(company: Company, days: int = 30) -> list[Event]:
    """Run all monitors concurrently and return classified events."""
    async with httpx.AsyncClient(timeout=30) as client:
        sec = SECMonitor(client)
        news = NewsMonitor(client)
        patent = PatentMonitor(client)
        jobs = JobsMonitor(client)

        print(f"Scanning {company.name} ({company.ticker})...")
        print(f"  [sec] Checking SEC EDGAR filings...")
        print(f"  [news] Checking news sources...")
        print(f"  [patent] Checking USPTO patents...")
        print(f"  [jobs] Checking hiring signals...")

        results = await asyncio.gather(
            sec.scan(company, days=days),
            news.scan(company, days=min(days, 14)),  # News: max 14 days
            patent.scan(company, days=max(days, 90)),  # Patents: min 90 days
            jobs.scan(company, days=days),
            return_exceptions=True,
        )

    all_events: list[Event] = []
    source_names = ["sec", "news", "patent", "jobs"]

    for name, result in zip(source_names, results):
        if isinstance(result, Exception):
            print(f"  [{name}] Error: {result}")
        else:
            print(f"  [{name}] Found {len(result)} events")
            all_events.extend(result)

    all_events = classify_events(all_events)
    all_events = sort_events(all_events)
    return all_events


def resolve_company(ticker: str) -> Company:
    """Look up a company by ticker, or create a minimal entry."""
    companies = load_companies()
    ticker = ticker.upper()

    if ticker in companies:
        return companies[ticker]

    # Create a stub company
    company = Company(name=ticker, ticker=ticker)
    print(f"Note: {ticker} not in companies.json — using minimal config.")
    print(f"  Add CIK and aliases to companies.json for better results.")
    return company


def print_events(events: list[Event], label: str = "Events") -> None:
    """Print events to stdout in a readable format."""
    if not events:
        print(f"\nNo {label.lower()} found.")
        return

    print(f"\n{label} ({len(events)}):")
    print("-" * 60)

    for event in events:
        impact_marker = {"HIGH": "!!", "MEDIUM": "! ", "LOW": "  "}.get(
            event.impact.value, "  "
        )
        print(f"  [{impact_marker}] {event.date}  {event.title}")
        if event.description:
            desc = event.description[:100] + "..." if len(event.description) > 100 else event.description
            print(f"        {desc}")
        if event.url:
            print(f"        {event.url}")
        print()


async def cmd_scan(args: argparse.Namespace) -> None:
    """Full scan of all sources."""
    company = resolve_company(args.ticker)
    events = await run_scan(company, days=args.days)
    print_events(events, "All Events")

    summary = summarize_events(events)
    print(f"Summary: {summary['total_events']} events — "
          f"HIGH: {summary['by_impact'].get('HIGH', 0)}, "
          f"MEDIUM: {summary['by_impact'].get('MEDIUM', 0)}, "
          f"LOW: {summary['by_impact'].get('LOW', 0)}")


async def cmd_brief(args: argparse.Namespace) -> None:
    """Generate intelligence brief."""
    company = resolve_company(args.ticker)
    events = await run_scan(company, days=args.days)
    brief_text = generate_brief(company, events, days=args.days)

    if args.output:
        with open(args.output, "w") as f:
            f.write(brief_text)
        print(f"\nBrief written to {args.output}")
    else:
        print()
        print(brief_text)


async def cmd_filings(args: argparse.Namespace) -> None:
    """Show recent SEC filings."""
    company = resolve_company(args.ticker)

    async with httpx.AsyncClient(timeout=30) as client:
        monitor = SECMonitor(client)
        print(f"Fetching SEC filings for {company.name}...")
        events = await monitor.scan(company, days=args.days)

    events = classify_events(events)
    events = sort_events(events)
    print_events(events, "SEC Filings")


async def cmd_patents(args: argparse.Namespace) -> None:
    """Show recent patents."""
    company = resolve_company(args.ticker)

    async with httpx.AsyncClient(timeout=30) as client:
        monitor = PatentMonitor(client)
        print(f"Fetching patents for {company.name}...")
        events = await monitor.scan(company, days=args.days)

    events = classify_events(events)
    events = sort_events(events)
    print_events(events, "Patents")


async def cmd_news(args: argparse.Namespace) -> None:
    """Show recent news."""
    company = resolve_company(args.ticker)

    async with httpx.AsyncClient(timeout=30) as client:
        monitor = NewsMonitor(client)
        print(f"Fetching news for {company.name}...")
        events = await monitor.scan(company, days=args.days)

    events = classify_events(events)
    events = sort_events(events)
    print_events(events, "News")


async def cmd_watch(args: argparse.Namespace) -> None:
    """Start monitoring a company (continuous mode)."""
    company = resolve_company(args.ticker)
    save_company(company)

    interval = args.interval * 60  # Convert minutes to seconds
    print(f"Watching {company.name} ({company.ticker})")
    print(f"  Interval: every {args.interval} minutes")
    print(f"  Press Ctrl+C to stop\n")

    try:
        while True:
            events = await run_scan(company, days=args.days)
            high = [e for e in events if e.impact == ImpactScore.HIGH]

            if high:
                print(f"\n{'='*60}")
                print(f"  ALERT: {len(high)} high-impact events detected!")
                print(f"{'='*60}")
                for event in high:
                    print(f"  >> {event.title}")
                    print(f"     {event.url}")
                print()

            summary = summarize_events(events)
            print(
                f"[{datetime.now().strftime('%H:%M:%S')}] "
                f"{summary['total_events']} events — "
                f"HIGH: {summary['by_impact'].get('HIGH', 0)}, "
                f"MEDIUM: {summary['by_impact'].get('MEDIUM', 0)}, "
                f"LOW: {summary['by_impact'].get('LOW', 0)}"
            )
            print(f"  Next scan in {args.interval} minutes...\n")
            await asyncio.sleep(interval)
    except KeyboardInterrupt:
        print("\nStopped watching.")


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="beacon",
        description="Beacon — Real-time competitive intelligence engine",
    )
    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    # scan
    p_scan = subparsers.add_parser("scan", help="One-shot scan of all sources")
    p_scan.add_argument("ticker", help="Company ticker (e.g., TSLA)")
    p_scan.add_argument("--days", type=int, default=30, help="Lookback period in days")

    # brief
    p_brief = subparsers.add_parser("brief", help="Generate intelligence brief")
    p_brief.add_argument("ticker", help="Company ticker (e.g., TSLA)")
    p_brief.add_argument("--days", type=int, default=30, help="Lookback period in days")
    p_brief.add_argument("-o", "--output", help="Output file path")

    # filings
    p_filings = subparsers.add_parser("filings", help="Show recent SEC filings")
    p_filings.add_argument("ticker", help="Company ticker (e.g., TSLA)")
    p_filings.add_argument("--days", type=int, default=30, help="Lookback period in days")

    # patents
    p_patents = subparsers.add_parser("patents", help="Show recent patents")
    p_patents.add_argument("ticker", help="Company ticker (e.g., TSLA)")
    p_patents.add_argument("--days", type=int, default=90, help="Lookback period in days")

    # news
    p_news = subparsers.add_parser("news", help="Show recent news")
    p_news.add_argument("ticker", help="Company ticker (e.g., TSLA)")
    p_news.add_argument("--days", type=int, default=7, help="Lookback period in days")

    # watch
    p_watch = subparsers.add_parser("watch", help="Continuously monitor a company")
    p_watch.add_argument("ticker", help="Company ticker (e.g., TSLA)")
    p_watch.add_argument("--days", type=int, default=7, help="Lookback period in days")
    p_watch.add_argument(
        "--interval", type=int, default=60, help="Scan interval in minutes"
    )

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    cmd_map = {
        "scan": cmd_scan,
        "brief": cmd_brief,
        "filings": cmd_filings,
        "patents": cmd_patents,
        "news": cmd_news,
        "watch": cmd_watch,
    }

    asyncio.run(cmd_map[args.command](args))


if __name__ == "__main__":
    main()
