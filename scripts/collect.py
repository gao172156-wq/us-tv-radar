#!/usr/bin/env python3
"""Free/public-source US TV radar collector. All signals retain their own definitions."""
import csv, io, json, os, re, sys, time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
from html.parser import HTMLParser
from urllib.parse import quote

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
TZ = ZoneInfo("America/New_York")
UA = "US-TV-Radar/2.0 (public research dashboard; contact via GitHub repository)"

def get_bytes(url, timeout=35):
    req = Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urlopen(req, timeout=timeout) as r:
        return r.read()

def get_json(url):
    return json.loads(get_bytes(url).decode("utf-8"))

def show_from_episode(ep, source):
    show = ep.get("show") or ep.get("_embedded", {}).get("show") or {}
    channel = show.get("network") or show.get("webChannel") or {}
    return {
        "name": show.get("name") or "Unknown title",
        "airdate": ep.get("airdate") or (ep.get("airstamp") or "")[:10] or None,
        "airtime": ep.get("airtime") or None,
        "channel": channel.get("name") or "Not listed",
        "channel_country": (channel.get("country") or {}).get("code"),
        "channel_type": "streaming/web" if show.get("webChannel") else "linear/network",
        "genres": show.get("genres") or [],
        "status": show.get("status"),
        "premiered": show.get("premiered"),
        "url": show.get("url") or "https://www.tvmaze.com/",
        "season": ep.get("season"), "episode": ep.get("number"),
        "episode_name": ep.get("name"),
        "source": source, "metric_type": "schedule"
    }

def collect_tvmaze(start):
    rows, errors = [], []
    # Linear US networks and both US-local + global streaming schedules.
    endpoints = [
        ("US linear schedule", "https://api.tvmaze.com/schedule?country=US&date={}"),
        ("US web schedule", "https://api.tvmaze.com/schedule/web?country=US&date={}"),
        ("Global web schedule", "https://api.tvmaze.com/schedule/web?date={}")
    ]
    for offset in range(7):
        day = (start + timedelta(days=offset)).isoformat()
        for label, template in endpoints:
            try:
                data = get_json(template.format(day))
                if isinstance(data, list):
                    rows.extend(show_from_episode(x, "TVmaze · " + label) for x in data if isinstance(x, dict))
                else:
                    errors.append(label + " " + day + ": unexpected response")
            except Exception as e:
                errors.append(label + " " + day + ": " + type(e).__name__ + ": " + str(e)[:180])
            time.sleep(0.12)
    seen, out = set(), []
    for x in rows:
        k = (x["name"], x["airdate"], x["airtime"], x["season"], x["episode"], x["channel"])
        if k not in seen:
            seen.add(k); out.append(x)
    out.sort(key=lambda x: (x.get("airdate") or "", x.get("airtime") or "", x["name"]))
    return out, errors

def collect_netflix_top10():
    """Netflix's own downloadable weekly Top 10 data; preserve weekly rank, not views."""
    urls = [
        "https://www.netflix.com/tudum/top10/data/all-weeks-countries.tsv",
        "https://www.netflix.com/tudum/top10/data/all-weeks-global.tsv"
    ]
    records, errors = [], []
    for url in urls:
        try:
            raw = get_bytes(url).decode("utf-8-sig")
            reader = csv.DictReader(io.StringIO(raw), delimiter="\t")
            for row in reader:
                low = {str(k).strip().lower(): (v or "").strip() for k, v in row.items() if k}
                country = low.get("country_iso2") or low.get("country") or ""
                category = low.get("category") or ""
                title = low.get("show_title") or low.get("title") or ""
                week = low.get("week") or low.get("week_start") or ""
                rank = low.get("weekly_rank") or low.get("rank") or ""
                if not title or not week or not rank:
                    continue
                if "countries" in url and country.upper() != "US":
                    continue
                if category and not any(t in category.lower() for t in ("tv", "series")):
                    continue
                try: rank_num = int(float(rank))
                except: continue
                if rank_num <= 10:
                    records.append({"name": title, "week": week, "rank": rank_num,
                                    "category": category or "TV (Netflix data category)",
                                    "source": "Netflix Tudum Top 10", "metric_type": "official_weekly_rank",
                                    "country": country or "Global"})
        except Exception as e:
            errors.append("Netflix Top 10: " + type(e).__name__ + ": " + str(e)[:180])
    # Deduplicate country/global duplicate entries.
    uniq = {}
    for r in records:
        uniq[(r["name"], r["week"], r["country"])] = r
    return sorted(uniq.values(), key=lambda x: (x["week"], x["rank"])), errors

class TableParser(HTMLParser):
    def __init__(self):
        super().__init__(); self.tables=[]; self.in_table=False; self.in_row=False; self.in_cell=False
        self.cell=""; self.row=[]; self.table=[]
    def handle_starttag(self, tag, attrs):
        if tag=="table": self.in_table=True; self.table=[]
        elif self.in_table and tag=="tr": self.in_row=True; self.row=[]
        elif self.in_table and self.in_row and tag in ("td","th"): self.in_cell=True; self.cell=""
    def handle_data(self, data):
        if self.in_cell: self.cell += data
    def handle_endtag(self, tag):
        if tag in ("td","th") and self.in_cell:
            self.row.append(" ".join(self.cell.split())); self.in_cell=False
        elif tag=="tr" and self.in_row:
            if self.row: self.table.append(self.row)
            self.in_row=False
        elif tag=="table" and self.in_table:
            if self.table: self.tables.append(self.table)
            self.in_table=False

def collect_nielsen():
    url = "https://www.nielsen.com/data-center/top-ten/"
    try:
        html = get_bytes(url).decode("utf-8", "replace")
        p = TableParser(); p.feed(html)
        out=[]
        for table in p.tables:
            if not table: continue
            headers=[x.lower() for x in table[0]]
            # Only extract tables with an explicit program + rank + audience/minutes field.
            if not any("program" in h for h in headers) or not any("rank" in h for h in headers):
                continue
            for row in table[1:]:
                if len(row)<2: continue
                d={headers[i]: row[i] for i in range(min(len(headers),len(row)))}
                title=next((v for k,v in d.items() if "program" in k), "")
                rank=next((v for k,v in d.items() if "rank" in k), "")
                if not title: continue
                out.append({"name":title, "rank_label":rank,
                            "audience_fields":{k:v for k,v in d.items() if any(t in k for t in ("viewer","minute","rating"))},
                            "source":"Nielsen Top 10", "metric_type":"measured_audience_public_table"})
        return out, ([] if out else ["Nielsen page reachable, but no stable server-rendered table was parsed; see source link."])
    except Exception as e:
        return [], ["Nielsen: " + type(e).__name__ + ": " + str(e)[:180]]

def collect_wikipedia_interest(titles, end_date):
    """Wikipedia pageviews are an attention proxy, never viewing figures."""
    out, errors = [], []
    end = end_date
    start = end - timedelta(days=13)
    for title in titles[:45]:
        slug = quote(title.replace(" ", "_"), safe="()_,'!-")
        url = (f"https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/"
               f"en.wikipedia.org/all-access/user/{slug}/daily/{start:%Y%m%d}00/{end:%Y%m%d}00")
        try:
            data=get_json(url)
            items=data.get("items",[])
            vals=[int(x.get("views",0)) for x in items]
            recent=sum(vals[-7:]); prior=sum(vals[-14:-7])
            change=None if prior==0 else round((recent-prior)/prior*100,1)
            out.append({"name":title, "recent_7d_pageviews":recent, "previous_7d_pageviews":prior,
                        "change_pct":change, "source":"Wikimedia Pageviews API",
                        "metric_type":"public_attention_proxy"})
        except Exception as e:
            errors.append(title + ": " + type(e).__name__)
        time.sleep(0.08)
    out.sort(key=lambda x:x["recent_7d_pageviews"], reverse=True)
    return out, errors


def collect_justwatch_us_tv():
    """Fetch public US TV charts; JustWatch popularity is user activity, not measured viewing."""
    url = "https://www.justwatch.com/us/streaming-charts?ct=daily&t=shows"
    aliases = ["Amazon Prime Video","Disney Plus","Disney+","Hulu","Apple TV","Apple TV+",
               "Paramount Plus","Paramount+","Netflix","HBO Max","Max","Peacock","Tubi"]
    try:
        html = get_bytes(url).decode("utf-8", "replace")
        # Parse JSON-LD only; avoid guessing rankings from decorative page text.
         scripts = re.findall(r"""<script[^>]*type=["']application/ld\+json["'][^>]*>(.*?)</script>""", html, re.I | re.S)(r"<script[^>]*type=['\"]application/ld\+json['\"][^>]*>(.*?)</script>", html, re.I | re.S)(r'<script[^>]*type=["\\']application/ld\\+json["\\'][^>]*>(.*?)</script>', html, re.I|re.S)
        found=[]
        def walk(o):
            if isinstance(o, dict):
                title=o.get("name") or o.get("title")
                if isinstance(title,str) and title.strip():
                    blob=json.dumps(o,ensure_ascii=False).lower()
                    providers=sorted(set(a for a in aliases if a.lower() in blob))
                    rank=next((int(v) for k,v in o.items() if str(k).lower() in ("rank","position") and str(v).isdigit()),None)
                    if providers:
                        found.append({"name":title.strip(),"rank":rank,"providers":providers,
                          "source":"JustWatch US TV Streaming Charts",
                          "metric_type":"streaming_interest_chart",
                          "metric_definition":"Based on JustWatch user activity such as streaming-offer clicks, watchlist additions and seen marks; not measured viewing minutes.",
                          "url":url})
                for v in o.values(): walk(v)
            elif isinstance(o,list):
                for v in o: walk(v)
        for raw in scripts:
            try: walk(json.loads(raw))
            except Exception: pass
        unique={}
        for x in found: unique[(x["name"],tuple(x["providers"]))]=x
        rows=list(unique.values())
        return rows, ([] if rows else ["JustWatch page fetched, but its chart rows were not exposed as stable JSON-LD; no ranks were guessed."])
    except Exception as e:
        return [], ["JustWatch: "+type(e).__name__+": "+str(e)[:160]]

def main():
    os.makedirs(DATA, exist_ok=True)
    now=datetime.now(TZ); today=now.date()
    schedule, schedule_errors=collect_tvmaze(today)
    netflix, netflix_errors=collect_netflix_top10()
    justwatch, justwatch_errors=collect_justwatch_us_tv()
    nielsen, nielsen_errors=collect_nielsen()
    titles=list(dict.fromkeys(x["name"] for x in schedule))
    # Add Netflix titles so their attention can be followed even without a current airing.
    titles += [x["name"] for x in netflix if x["name"] not in titles]
    titles += [x["name"] for x in justwatch if x["name"] not in titles]
    wiki, wiki_errors=collect_wikipedia_interest(titles, today-timedelta(days=1))
    snapshot={
      "schema_version":2, "generated_at":now.isoformat(timespec="seconds"), "date":today.isoformat(),
      "status":"ok" if schedule else "partial",
      "coverage":{"services":["Netflix","HBO Max","Prime Video","Hulu","Apple TV+","Paramount+","Peacock","Disney+","Tubi","ABC","NBC","CBS","FOX","CW","Cable networks"],
                  "coverage_note":"Platform labels depend on public source metadata. No single free public source exposes complete comparable viewing figures for every service."},
      "schedule":schedule,
      "rankings":{"netflix_weekly":netflix,"nielsen_public":nielsen,"justwatch_us_tv_daily":justwatch},
      "attention_signals":wiki,
      "sources":[
        {"name":"TVmaze US linear + web schedules","status":f"{len(schedule)} schedule rows" if schedule else "no rows / failed","metric":"US airing and streaming release schedule","url":"https://www.tvmaze.com/api"},
        {"name":"Netflix Tudum Top 10 downloadable data","status":f"{len(netflix)} weekly US/global rows" if netflix else "not parsed / unavailable","metric":"Netflix official weekly rank; not total views","url":"https://www.netflix.com/tudum/top10"},
        {"name":"JustWatch US TV Streaming Charts","status":f"{len(justwatch)} TV rows" if justwatch else "parser unavailable / needs review","metric":"Daily user-activity popularity signal, not measured viewing","url":"https://www.justwatch.com/us/streaming-charts?ct=daily&t=shows"},
        {"name":"Nielsen Top 10","status":f"{len(nielsen)} public table rows" if nielsen else "page available; structured extraction may need review","metric":"Measured audience/rank for the specific published chart only","url":"https://www.nielsen.com/data-center/top-ten/"},
        {"name":"Wikimedia Pageviews API","status":f"{len(wiki)} title signals" if wiki else "no pageview signals","metric":"Wikipedia article attention proxy; not audience/viewership","url":"https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/"},
        {"name":"Google Trends API","status":"not connected; official API currently limited alpha access","metric":"search interest; not viewing figures","url":"https://developers.google.com/search/apis/trends"}
      ],
      "collection_errors":schedule_errors+netflix_errors+justwatch_errors+nielsen_errors+wiki_errors[:20],
      "data_notes":[
        "TVmaze schedule rows are airing/release schedule metadata, not popularity.",
        "Netflix ranks are weekly official Top 10 positions, not a complete Netflix catalog or viewing total.",
        "Nielsen values are only shown when the public table can be parsed; they represent the specific chart and period, not every platform.",
        "Wikipedia pageviews are a public attention proxy and must not be interpreted as viewership.",
        "No single free public dataset provides comparable viewing minutes for every major US streaming service and linear network.",
        "No composite cross-source score is published because the metrics have different definitions and time windows."
      ]
    }
    with open(os.path.join(DATA,"latest.json"),"w",encoding="utf-8") as f: json.dump(snapshot,f,ensure_ascii=False,indent=2)
    hp=os.path.join(DATA,"history.json")
    try:
        with open(hp,encoding="utf-8") as f: history=json.load(f)
        if not isinstance(history,list): history=[]
    except Exception: history=[]
    history.append({"generated_at":snapshot["generated_at"],"date":snapshot["date"],
                    "schedule_count":len(schedule),"netflix_rank_rows":len(netflix),
                    "nielsen_rows":len(nielsen),"attention_titles":len(wiki)})
    with open(hp,"w",encoding="utf-8") as f: json.dump(history[-90:],f,ensure_ascii=False,indent=2)
    print(f"schedule={len(schedule)} netflix={len(netflix)} justwatch={len(justwatch)} nielsen={len(nielsen)} wikipedia={len(wiki)}")
    if not schedule and not netflix and not justwatch and not wiki:
        raise SystemExit("No usable data collected; inspect source errors.")

if __name__=="__main__": main()
