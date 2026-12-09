"""Local-only Cloudflare analytics report. Python 3.10+, standard library."""
import argparse
import getpass
import html
import json
import os
import re
import sys
import urllib.request
import urllib.error
import webbrowser
from datetime import datetime, timedelta, timezone
from pathlib import Path

DEFAULT = "ukrainian-winter-music.zvuchyt-ukr.workers.dev"
QUERY = """query WebAnalytics($accountTag: string!, $host: string!, $start: Time!, $end: Time!) {
  viewer { accounts(filter: {accountTag: $accountTag}) {
    rumPageloadEventsAdaptiveGroups(limit: 1, filter: {requestHost: $host, datetime_geq: $start, datetime_leq: $end}) {
      count sum { visits }
    }
  } }
}"""
def metrics(token, account, host, start, end):
    iso = lambda d: d.strftime("%Y-%m-%dT%H:%M:%SZ")
    data = json.dumps({"query": QUERY, "variables": {"accountTag": account, "host": host, "start": iso(start), "end": iso(end)}}).encode()
    req = urllib.request.Request("https://api.cloudflare.com/client/v4/graphql", data=data,
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=15) as response:
        result = json.load(response)
    if result.get("errors"):
        raise ValueError("API rejected query")
    accounts = result["data"]["viewer"]["accounts"]
    if len(accounts) != 1:
        raise ValueError("Account unavailable")
    rows = accounts[0]["rumPageloadEventsAdaptiveGroups"]
    return sum(x["sum"]["visits"] for x in rows), sum(x["count"] for x in rows)

def report(rows, start, end):
    cards = []
    for host, value in rows:
        safe_host = html.escape(host)
        if value is None:
            body = "<p>Дані недоступні — перевірте API, дозволи або квоти.</p>"
        else:
            visits, events = value
            body = f'<div class="metrics"><div><small>Відвідування</small><strong>{visits:,}</strong></div><div><small>Події завантаження (RUM)</small><strong>{events:,}</strong></div></div>'
        cards.append(f'<article><h2>{safe_host}</h2>{body}<a href="https://{safe_host}/">Відкрити сайт</a></article>')
    return '''<!doctype html><html lang="uk"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Приватна аналітика вебпроєктів</title><style>*{box-sizing:border-box}body{margin:0;background:#f2f5f1;color:#19382f;font:16px system-ui}main{max-width:960px;margin:auto;padding:24px}h1{font-size:clamp(26px,5vw,42px);margin-bottom:8px}p,small{color:#51675d}article{background:white;border:1px solid #d8e4d9;border-radius:14px;padding:20px;margin:20px 0;overflow-wrap:anywhere}h2{font-size:18px}.metrics{display:grid;grid-template-columns:repeat(2,1fr);gap:16px;margin:16px 0}strong{display:block;font-size:36px}a{color:#236448}</style><main><h1>Приватна аналітика вебпроєктів</h1>''' + f'<p>Період UTC: {start:%Y-%m-%d %H:%M} — {end:%Y-%m-%d %H:%M}. Дані API можуть відрізнятися від панелі з фільтром ботів.</p>' + "".join(cards) + '<p>Локальний звіт. Не публікувати. Для оновлення повторно запустіть програму. <a href="https://dash.cloudflare.com/">Cloudflare Dashboard</a></p></main></html>'

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", action="append", help="Cloudflare Web Analytics hostname; repeat for multiple sites")
    parser.add_argument("--days", type=int, choices=[1, 7], default=1)
    parser.add_argument("--demo", action="store_true", help="Render a clearly labelled demo with no API requests")
    args = parser.parse_args()
    hosts = list(dict.fromkeys(args.host or [DEFAULT]))
    if len(hosts) > 10 or any(not re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9.-]{0,251}[a-zA-Z0-9])?", h) or "." not in h for h in hosts):
        sys.exit("Use up to 10 valid hostnames")
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=args.days)
    rows = []
    if args.demo:
        rows = [(h, None) for h in hosts]
    else:
        token = os.environ.get("CLOUDFLARE_API_TOKEN") or getpass.getpass("Read-only Cloudflare API token: ")
        account = os.environ.get("CLOUDFLARE_ACCOUNT_ID") or getpass.getpass("Cloudflare account ID: ")
        if not token or not re.fullmatch("[a-fA-F0-9]{32}", account):
            sys.exit("Missing token or invalid account ID")
        for host in hosts:
            try:
                rows.append((host, metrics(token, account, host, start, end)))
            except urllib.error.HTTPError as exc:
                rows.append((host, None))
                if exc.code in (401, 403, 429):
                    break
            except (ValueError, KeyError, TypeError, OSError):
                rows.append((host, None))
                break
    # Keep reports outside the source repository and deployment directory.
    folder = Path.home() / "CloudflarePrivateReports"
    folder.mkdir(mode=0o700, exist_ok=True)
    path = folder / ("demo.html" if args.demo else "analytics-" + end.strftime("%Y%m%d-%H%M%S") + ".html")
    path.write_text(report(rows, start, end).replace("<h1>Приватна аналітика вебпроєктів</h1>", "<h1>Демонстрація — без реальних даних</h1>") if args.demo else report(rows, start, end), encoding="utf-8")
    print("Local report:", path)
    webbrowser.open(path.resolve().as_uri())

if __name__ == "__main__":
    main()
