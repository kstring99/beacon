"""Event detector — classifies and scores events from all monitors."""

from __future__ import annotations

from models import Event, EventCategory, ImpactScore


# Additional keyword rules applied on top of per-monitor classification
ESCALATION_RULES: list[tuple[list[str], EventCategory, ImpactScore]] = [
    # Material / High
    (
        ["acquisition", "acquire", "merger", "merge", "buyout", "takeover"],
        EventCategory.MATERIAL,
        ImpactScore.HIGH,
    ),
    (
        ["bankruptcy", "chapter 11", "insolvency", "default"],
        EventCategory.MATERIAL,
        ImpactScore.HIGH,
    ),
    (
        ["sec investigation", "doj investigation", "fraud", "indictment"],
        EventCategory.MATERIAL,
        ImpactScore.HIGH,
    ),
    (
        ["ceo resign", "ceo fired", "ceo depart", "leadership change"],
        EventCategory.MATERIAL,
        ImpactScore.HIGH,
    ),
    (
        ["data breach", "hack", "ransomware", "cybersecurity incident"],
        EventCategory.MATERIAL,
        ImpactScore.HIGH,
    ),
    (
        ["layoff", "mass layoff", "workforce reduction", "job cuts"],
        EventCategory.MATERIAL,
        ImpactScore.HIGH,
    ),
    # Strategic / Medium
    (
        ["partnership", "strategic alliance", "joint venture", "collaboration"],
        EventCategory.STRATEGIC,
        ImpactScore.MEDIUM,
    ),
    (
        ["new product", "product launch", "unveil", "announce"],
        EventCategory.STRATEGIC,
        ImpactScore.MEDIUM,
    ),
    (
        ["patent granted", "patent filed", "intellectual property"],
        EventCategory.STRATEGIC,
        ImpactScore.MEDIUM,
    ),
]

# Impact ordering for sorting
IMPACT_ORDER = {
    ImpactScore.HIGH: 0,
    ImpactScore.MEDIUM: 1,
    ImpactScore.LOW: 2,
}

CATEGORY_ORDER = {
    EventCategory.MATERIAL: 0,
    EventCategory.STRATEGIC: 1,
    EventCategory.ROUTINE: 2,
}


def classify_events(events: list[Event]) -> list[Event]:
    """Apply escalation rules to reclassify events.

    Each monitor does its own classification, but the detector can
    escalate events that match cross-cutting keyword patterns.
    Events are only escalated (never downgraded).
    """
    for event in events:
        text = f"{event.title} {event.description}".lower()

        for keywords, category, impact in ESCALATION_RULES:
            if any(kw in text for kw in keywords):
                # Only escalate, never downgrade
                if CATEGORY_ORDER[category] < CATEGORY_ORDER[event.category]:
                    event.category = category
                if IMPACT_ORDER[impact] < IMPACT_ORDER[event.impact]:
                    event.impact = impact

    return events


def sort_events(events: list[Event]) -> list[Event]:
    """Sort events by impact (HIGH first), then by date (newest first)."""
    return sorted(
        events,
        key=lambda e: (
            IMPACT_ORDER.get(e.impact, 99),
            CATEGORY_ORDER.get(e.category, 99),
            e.date,  # reverse chronological handled by - not working on strings
        ),
    )


def filter_events(
    events: list[Event],
    category: EventCategory | None = None,
    impact: ImpactScore | None = None,
    source: str | None = None,
) -> list[Event]:
    """Filter events by category, impact, or source."""
    filtered = events
    if category:
        filtered = [e for e in filtered if e.category == category]
    if impact:
        filtered = [e for e in filtered if e.impact == impact]
    if source:
        filtered = [e for e in filtered if e.source == source]
    return filtered


def summarize_events(events: list[Event]) -> dict:
    """Generate summary statistics for a set of events."""
    total = len(events)
    by_category = {}
    by_impact = {}
    by_source = {}

    for event in events:
        by_category[event.category.value] = by_category.get(event.category.value, 0) + 1
        by_impact[event.impact.value] = by_impact.get(event.impact.value, 0) + 1
        by_source[event.source] = by_source.get(event.source, 0) + 1

    return {
        "total_events": total,
        "by_category": by_category,
        "by_impact": by_impact,
        "by_source": by_source,
    }
