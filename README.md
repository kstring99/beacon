# Beacon

**Point it at any company. Know everything.**

Beacon is a real-time competitive intelligence engine. It monitors multiple public sources, detects material events, and generates intelligence briefs — all from free, public APIs with no authentication required.

## What It Monitors

| Source | API | What It Catches |
|--------|-----|-----------------|
| **SEC EDGAR** | EDGAR Submissions | 8-K (material events), 10-K/10-Q (financials), S-1 (IPO), Form 4 (insider trades), SC 13D/G (activist investors) |
| **News** | Google News RSS, GlobeNewswire, BusinessWire, PRNewswire | M&A, earnings, leadership changes, lawsuits, partnerships |
| **Patents** | USPTO PatentsView | New patent grants, filing trends, technology signals |
| **Jobs** | Google News (hiring signals) | Hiring surges, AI team buildout, new offices, layoffs |

## Installation

```bash
pip install -r requirements.txt
```

Requires Python 3.12+. The only dependency is `httpx` for async HTTP.

## Usage

```bash
# Full scan — hit all sources at once
python main.py scan TSLA

# Generate an intelligence brief
python main.py brief TSLA
python main.py brief TSLA -o brief.md    # save to file

# Individual sources
python main.py filings TSLA --days 30
python main.py patents NVDA --days 90
python main.py news AAPL --days 7

# Continuous monitoring
python main.py watch TSLA --interval 60
```

## Sample Brief Output

```
# Beacon Intelligence Brief — Tesla, Inc. (TSLA)
*Generated 2025-01-15 09:30 | Covering last 30 days*

## Executive Summary

Beacon detected **47 events** for Tesla, Inc. over the last 30 days.
**3 high-impact events** require attention. Notable: TSLA — 8-K: CEO
Compensation Update; Tesla Acquires Battery Startup. Sources: sec: 12,
news: 28, patent: 4, jobs: 3.

## Key Events

- 🔴 **TSLA — 8-K: CEO Compensation Update** (2025-01-14)
  *Material Event · HIGH*

## SEC Filings

- 🟡 **TSLA — 10-K: Annual Report** (2025-01-10)
  *Material Event · MEDIUM*

## Hiring Signals

- 🟡 **Tesla Expands AI Team with 200 New Roles** (2025-01-08)
  *Strategic Signal · MEDIUM*
```

## Event Classification

Events are scored on two dimensions:

**Category:**
- `MATERIAL` — 8-K filings, earnings, M&A, leadership changes, lawsuits
- `STRATEGIC` — Patents, hiring patterns, partnerships, product launches
- `ROUTINE` — Quarterly filings, routine press releases

**Impact:**
- `HIGH` — Requires immediate attention
- `MEDIUM` — Worth reviewing
- `LOW` — Background noise

## Company Config

Pre-configured companies live in `companies.json`. Add your own:

```json
{
  "name": "Acme Corp",
  "ticker": "ACME",
  "cik": "0001234567",
  "aliases": ["Acme", "Acme Corporation"],
  "sector": "Technology"
}
```

Find CIK numbers at [SEC EDGAR Company Search](https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany).

## Architecture

```
main.py          CLI interface
├── monitors/
│   ├── sec_monitor.py      SEC EDGAR filings
│   ├── news_monitor.py     RSS news aggregation
│   ├── patent_monitor.py   USPTO PatentsView
│   └── jobs_monitor.py     Hiring signal detection
├── detector.py             Event classification & scoring
├── brief.py                Markdown brief generation
├── models.py               Shared data models
└── companies.json          Company configuration
```

All monitors run concurrently via `asyncio`. No API keys needed.

## Designed for Extension

The MVP uses pure rule-based classification. Future additions:
- LLM-powered summarization (plug in Claude for executive summaries)
- Slack/email alerts for high-impact events
- Historical trend analysis
- Sentiment scoring on news
- Web dashboard

## Author

Kyle Stringfellow
