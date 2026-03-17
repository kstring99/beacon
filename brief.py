"""Intelligence brief generator."""

from __future__ import annotations

from datetime import datetime

from models import Company, Event, EventCategory, ImpactScore
from detector import sort_events, filter_events, summarize_events, IMPACT_ORDER

IMPACT_ICON = {
    ImpactScore.HIGH: "🔴",
    ImpactScore.MEDIUM: "🟡",
    ImpactScore.LOW: "⚪",
}

CATEGORY_LABEL = {
    EventCategory.MATERIAL: "Material Event",
    EventCategory.STRATEGIC: "Strategic Signal",
    EventCategory.ROUTINE: "Routine",
}


def generate_brief(company: Company, events: list[Event], days: int = 30) -> str:
    """Generate a Markdown intelligence brief for a company."""
    events = sort_events(events)
    summary = summarize_events(events)
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    lines: list[str] = []

    # Header
    lines.append(f"# Beacon Intelligence Brief — {company.name} ({company.ticker})")
    lines.append(f"*Generated {now} | Covering last {days} days*")
    lines.append("")

    # Executive Summary
    lines.append("## Executive Summary")
    lines.append("")
    lines.append(_build_summary_paragraph(company, events, summary, days))
    lines.append("")

    # Key Events (HIGH impact only)
    high_events = filter_events(events, impact=ImpactScore.HIGH)
    if high_events:
        lines.append("## Key Events")
        lines.append("")
        for event in high_events:
            lines.append(_format_event(event))
        lines.append("")

    # SEC Filings
    sec_events = filter_events(events, source="sec")
    if sec_events:
        lines.append("## SEC Filings")
        lines.append("")
        for event in sec_events:
            lines.append(_format_event(event))
        lines.append("")

    # News
    news_events = filter_events(events, source="news")
    if news_events:
        lines.append("## News")
        lines.append("")
        for event in news_events:
            lines.append(_format_event(event))
        lines.append("")

    # Patents
    patent_events = filter_events(events, source="patent")
    if patent_events:
        lines.append("## Patents")
        lines.append("")
        for event in patent_events:
            lines.append(_format_event(event))
        lines.append("")

    # Hiring Signals
    jobs_events = filter_events(events, source="jobs")
    if jobs_events:
        lines.append("## Hiring Signals")
        lines.append("")
        for event in jobs_events:
            lines.append(_format_event(event))
        lines.append("")

    # Stats footer
    lines.append("---")
    lines.append(
        f"*{summary['total_events']} events detected across "
        f"{len(summary['by_source'])} sources | "
        f"HIGH: {summary['by_impact'].get('HIGH', 0)} · "
        f"MEDIUM: {summary['by_impact'].get('MEDIUM', 0)} · "
        f"LOW: {summary['by_impact'].get('LOW', 0)}*"
    )

    return "\n".join(lines)


def _build_summary_paragraph(
    company: Company,
    events: list[Event],
    summary: dict,
    days: int,
) -> str:
    """Build the executive summary paragraph."""
    total = summary["total_events"]
    high = summary["by_impact"].get("HIGH", 0)
    medium = summary["by_impact"].get("MEDIUM", 0)

    if total == 0:
        return (
            f"No significant events detected for {company.name} "
            f"in the last {days} days."
        )

    parts = []
    parts.append(
        f"Beacon detected **{total} events** for {company.name} "
        f"over the last {days} days."
    )

    if high > 0:
        parts.append(
            f"**{high} high-impact event{'s' if high != 1 else ''}** "
            f"require{'s' if high == 1 else ''} attention."
        )

        # Mention the top high-impact events
        high_events = filter_events(events, impact=ImpactScore.HIGH)[:3]
        highlights = []
        for e in high_events:
            highlights.append(e.title)
        if highlights:
            parts.append("Notable: " + "; ".join(highlights) + ".")

    if medium > 0:
        parts.append(f"{medium} medium-impact signals detected.")

    source_parts = []
    for src, count in sorted(summary["by_source"].items()):
        source_parts.append(f"{src}: {count}")
    parts.append("Sources: " + ", ".join(source_parts) + ".")

    return " ".join(parts)


def _format_event(event: Event) -> str:
    """Format a single event as a Markdown bullet."""
    icon = IMPACT_ICON.get(event.impact, "⚪")
    label = CATEGORY_LABEL.get(event.category, "")
    date_part = f" ({event.date})" if event.date else ""

    line = f"- {icon} **{event.title}**{date_part}"
    if event.url:
        line += f" — [source]({event.url})"
    line += f"  \n  *{label} · {event.impact.value}*"
    if event.description:
        line += f"  \n  {event.description}"

    return line
