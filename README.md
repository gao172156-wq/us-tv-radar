# US TV Radar — free public-source upgrade

This build expands the collector beyond the original TVmaze US linear schedule.

## Sources and metric boundaries
- TVmaze `/schedule` + `/schedule/web`: US linear, US-local web, and global web airing/release schedules. TVmaze explicitly notes that global web channels are not included in the country schedule endpoint; the web schedule endpoint is used separately. Attribution and CC BY-SA terms apply.
- JustWatch US daily TV Streaming Charts: attempts to read US TV chart metadata and streaming-provider labels for Amazon Prime Video, Disney+, Hulu, Apple TV+, Paramount+ and other listed services. This is user-activity popularity (clicks, watchlist adds, seen marks), not measured viewing minutes. Parser is conservative; if markup changes, it reports unavailable rather than inventing ranks.
- Netflix Tudum Top 10 downloadable TSV: official weekly Netflix chart ranks where the public TSV is available and parseable. A rank is not total viewing minutes.
- Nielsen Top 10 public page: parser attempts to read server-rendered public tables. If the page layout is dynamic or changes, the source is marked unavailable/needs review rather than fabricating rows.
- Wikimedia Pageviews API: daily Wikipedia article views for a limited set of titles in the current schedule/Netflix chart, summarized as recent 7-day vs previous 7-day change. This is an attention proxy, not viewing.
- Google Trends: not automatically queried. Google's official Trends API is currently alpha with limited tester access; the UI/source status explains this.

## Important limitation
There is no single free public source that provides comparable viewing minutes for every major streaming service and every broadcast/cable network. This version therefore shows source-specific charts/signals separately. It does not manufacture a cross-platform ranking or combine incompatible metrics into a fake score. HBO Max, Prime Video, Hulu, Apple TV+, Paramount+, Peacock, Disney+, Tubi, ABC, NBC, CBS, FOX, CW and cable channels are included in the intended coverage taxonomy, but a platform only receives a measured popularity result when a source actually reports one.

## Install/update
Replace the matching files in the existing `us-tv-radar` GitHub repository:
- `scripts/collect.py`
- `.github/workflows/daily-update.yml`
- `index.html`
- `data/latest.json`
- `data/history.json`
- `README.md`
- `requirements.txt`
- `.nojekyll`

Then run **Actions → Daily TV Radar Update → Run workflow**. The scheduled workflow runs at 00:15 UTC (about 08:15 China time; GitHub may delay scheduled jobs).
