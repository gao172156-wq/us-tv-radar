#!/usr/bin/env python3
"""Collect a verifiable US TV schedule snapshot from TVmaze.
This intentionally does not invent streaming rankings or audience figures.
"""
import json, os, sys
from datetime import datetime, timedelta, date
from zoneinfo import ZoneInfo
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
TZ = ZoneInfo('America/New_York')

def fetch_json(url):
    req = Request(url, headers={'User-Agent': 'US-TV-Radar/1.0 (GitHub Actions; public schedule collector)'})
    with urlopen(req, timeout=30) as response:
        return json.loads(response.read().decode('utf-8'))

def clean(item):
    show = item.get('show') or {}
    network = show.get('network') or show.get('webChannel') or {}
    return {
        'name': show.get('name') or 'Unknown title',
        'airdate': item.get('airdate'),
        'airtime': item.get('airtime'),
        'network': network.get('name') or 'Not listed',
        'genres': show.get('genres') or [],
        'url': show.get('url') or 'https://www.tvmaze.com/',
        'season': item.get('season'),
        'number': item.get('number'),
        'episode_name': (item.get('name') or None),
        'source': 'TVmaze'
    }

def main():
    os.makedirs(DATA, exist_ok=True)
    now = datetime.now(TZ)
    start = now.date()
    all_items, errors = [], []
    for offset in range(7):
        day = start + timedelta(days=offset)
        url = f'https://api.tvmaze.com/schedule?country=US&date={day.isoformat()}'
        try:
            rows = fetch_json(url)
            if not isinstance(rows, list):
                raise ValueError('Unexpected API response')
            all_items.extend(clean(x) for x in rows if isinstance(x, dict))
        except (URLError, HTTPError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
            errors.append(f'{day.isoformat()}: {type(exc).__name__}: {exc}')
    # Stable de-duplication
    seen, schedule = set(), []
    for x in all_items:
        key = (x['name'], x['airdate'], x['airtime'], x['season'], x['number'])
        if key not in seen:
            seen.add(key); schedule.append(x)
    schedule.sort(key=lambda x: (x.get('airdate') or '', x.get('airtime') or '', x['name']))
    snapshot = {
        'generated_at': now.isoformat(timespec='seconds'),
        'date': start.isoformat(),
        'status': 'ok' if not errors else ('partial' if schedule else 'error'),
        'schedule': schedule,
        'sources': [
            {'name': 'TVmaze US schedule API', 'status': '成功' if schedule else '无数据/失败'},
            {'name': 'Television Stats', 'status': '未接入可验证结构化热度数据'},
            {'name': 'StreamRank', 'status': '未接入可验证结构化热度数据'},
            {'name': 'Nielsen', 'status': '未接入可验证结构化收视数据'},
            {'name': 'Google Trends', 'status': '未接入'}
        ],
        'collection_errors': errors,
        'data_notes': [
            'TVmaze schedule is a US airing schedule, not a streaming popularity ranking or audience measurement.',
            'No popularity score, view count, or rank is fabricated.',
            'Airing schedules can be incomplete or change at short notice.'
        ]
    }
    latest = os.path.join(DATA, 'latest.json')
    with open(latest, 'w', encoding='utf-8') as f:
        json.dump(snapshot, f, ensure_ascii=False, indent=2)
    hist_path = os.path.join(DATA, 'history.json')
    try:
        with open(hist_path, encoding='utf-8') as f: history = json.load(f)
        if not isinstance(history, list): history = []
    except (OSError, json.JSONDecodeError): history = []
    history.append({'generated_at': snapshot['generated_at'], 'date': snapshot['date'], 'status': snapshot['status'], 'schedule_count': len(schedule)})
    history = history[-90:]
    with open(hist_path, 'w', encoding='utf-8') as f:
        json.dump(history, f, ensure_ascii=False, indent=2)
    print(f"Collected {len(schedule)} schedule rows; status={snapshot['status']}")
    if errors: print('\n'.join(errors), file=sys.stderr)
    if not schedule: raise SystemExit('No schedule data collected; see errors above.')

if __name__ == '__main__': main()
