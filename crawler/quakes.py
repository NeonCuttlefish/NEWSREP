#!/usr/bin/env python3
"""Earthquakes for the globe: the USGS feed of the past week (M2.5 and up), kept above M3.0.

Writes data/quakes.json. The page reads the live USGS feed itself when it can, and uses
this file when it can't (for example where a page may not load other sites).
Plain Python standard library.
"""
import argparse, json, math, os, re, sys, urllib.request, urllib.error, datetime as dt

HERE = os.path.dirname(os.path.abspath(__file__))
FEED = 'https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/2.5_week.geojson'
UA = 'globe-news-site quakes/1.0'
MIN_MAG = 3.0
EVENT = re.compile(r'^https://earthquake\.usgs\.gov/earthquakes/eventpage/[A-Za-z0-9_-]{2,40}$')


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def num(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def parse(raw):
    d = json.loads(raw)
    out = []
    for f in d.get('features', []) if isinstance(d, dict) else []:
        p, g = f.get('properties') or {}, (f.get('geometry') or {}).get('coordinates') or []
        if p.get('type', 'earthquake') != 'earthquake' or len(g) < 2:
            continue
        m, lo, la, dep, t = num(p.get('mag')), num(g[0]), num(g[1]), num(g[2]) if len(g) > 2 else None, num(p.get('time'))
        if m is None or m <= MIN_MAG or lo is None or la is None or t is None or not (-180 <= lo <= 180 and -90 <= la <= 90):
            continue
        url = str(p.get('url') or '')
        out.append({'id': str(f.get('id', ''))[:40], 'm': round(m, 1), 'lo': round(lo, 3), 'la': round(la, 3),
                    'd': round(dep, 1) if dep is not None else None, 't': int(t),
                    'p': re.sub(r'[\x00-\x1f<>]', '', str(p.get('place') or ''))[:120],
                    'ts': 1 if p.get('tsunami') == 1 else 0, 'fe': int(num(p.get('felt')) or 0),
                    'al': p.get('alert') if p.get('alert') in ('green', 'yellow', 'orange', 'red') else '',
                    'u': url if EVENT.match(url) else ''})
    out.sort(key=lambda q: -q['t'])
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out', default=os.path.join(HERE, '..', 'data', 'quakes.json'))
    ap.add_argument('--file', help='read the feed from a file instead (testing)')
    a = ap.parse_args()
    try:
        if a.file:
            raw = open(a.file, 'rb').read()
        else:
            req = urllib.request.Request(FEED, headers={'User-Agent': UA, 'Accept': 'application/geo+json, application/json'})
            with urllib.request.urlopen(req, timeout=40) as r:
                raw = r.read(30_000_000)
        qs = parse(raw)
    except (urllib.error.URLError, OSError, ValueError) as e:
        log(f'Earthquakes: failed ({type(e).__name__}: {str(e)[:80]}); file left as it was.')
        return 0
    out = {'updated': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), 'source': 'USGS Earthquake Hazards Program', 'min': MIN_MAG, 'q': qs}
    tmp = a.out + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, a.out)
    log(f'Wrote {len(qs)} earthquakes above M{MIN_MAG}.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
