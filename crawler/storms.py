#!/usr/bin/env python3
"""Storm tracks for the wireframe globe.

Keeps data/storms.json up to date from two public sources:
  * IBTrACS (NOAA NCEI), the global record of tropical cyclone tracks:
    the last three years, checked every few days, and storms active now.
  * GDACS (the UN and European Commission's disaster alert system):
    the current position and alert level of active tropical cyclones.

Plain Python 3.9+ standard library. Any source that fails is skipped and
named in the log; the file keeps what it had.

Usage:
  python crawler/storms.py
  python crawler/storms.py --fixtures tests/storms   # read saved files instead
"""
import argparse, csv, datetime as dt, email.utils, io, json, os, re, sys
import urllib.request, urllib.error
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
UA = 'GlobeNewsCrawler/1.0 (storm tracks)'
IBTRACS = 'https://www.ncei.noaa.gov/data/international-best-track-archive-for-climate-stewardship-ibtracs/v04r01/access/csv/'
SOURCES = {
    'last3years': IBTRACS + 'ibtracs.last3years.list.v04r01.csv',
    'active': IBTRACS + 'ibtracs.ACTIVE.list.v04r01.csv',
    'gdacs': 'https://www.gdacs.org/xml/rss.xml',
}
BASINS = {'NA': 'North Atlantic', 'EP': 'Eastern Pacific', 'WP': 'Western Pacific', 'NI': 'North Indian',
          'SI': 'South Indian', 'SP': 'South Pacific', 'SA': 'South Atlantic', 'MM': 'Unknown basin'}


def category(kt):
    """Saffir-Simpson style class from wind in knots: -1 depression, 0 storm, 1-5 hurricane categories."""
    if kt is None or kt < 34:
        return -1
    if kt < 64:
        return 0
    for c, top in ((1, 83), (2, 96), (3, 113), (4, 137)):
        if kt < top:
            return c
    return 5


def num(s):
    try:
        v = float(str(s).strip())
        return None if v != v else v
    except ValueError:
        return None


def nice_name(n):
    n = (n or '').strip().upper()
    if not n or n in ('NOT_NAMED', 'UNNAMED', 'NAMELESS', 'NONAME'):
        return 'Unnamed storm'
    return '-'.join(p.capitalize() for p in n.replace(':', '-').split('-'))


def tracks_from_rows(rows, min_wind=34):
    """rows: dicts with SID, BASIN, NAME, ISO_TIME, LAT, LON, USA_WIND, WMO_WIND, TRACK_TYPE (optional)."""
    by = {}
    for r in rows:
        if r.get('TRACK_TYPE', 'main').strip() not in ('main', 'PROVISIONAL', ''):
            continue
        t = (r.get('ISO_TIME') or '').strip()
        if len(t) < 13 or t[11:13] not in ('00', '06', '12', '18') or t[14:16] not in ('00', ''):
            continue
        la, lo = num(r.get('LAT')), num(r.get('LON'))
        if la is None or lo is None:
            continue
        w = num(r.get('USA_WIND'))
        if w is None:
            w = num(r.get('WMO_WIND'))
        s = by.setdefault(r['SID'].strip(), {'n': nice_name(r.get('NAME')), 'b': (r.get('BASIN') or 'MM').strip() or 'MM', 'p': [], 't': []})
        lo = ((lo + 180) % 360) - 180
        s['p'].append([round(la, 1), round(lo, 1), int(w) if w is not None else -1])
        s['t'].append(t[:16])
    out = []
    for sid, s in by.items():
        winds = [p[2] for p in s['p'] if p[2] >= 0]
        w = max(winds) if winds else -1
        if w < min_wind:
            continue
        out.append({'id': sid, 'n': s['n'], 'b': s['b'], 'y': int(s['t'][0][:4]), 'w': w, 'c': category(w),
                    's': s['t'][0][:10], 'e': s['t'][-1][:10], 'le': s['t'][-1].replace(' ', 'T') + 'Z', 'p': s['p']})
    return out


def fetch(url, timeout=60, limit=200_000_000):
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(limit)


def read_source(name, fixtures):
    if fixtures:
        p = os.path.join(fixtures, name + ('.xml' if name == 'gdacs' else '.csv'))
        if not os.path.exists(p):
            raise FileNotFoundError(p)
        return open(p, 'rb').read()
    return fetch(SOURCES[name])


def ibtracs_csv(raw):
    text = raw.decode('utf-8', 'replace')
    rd = csv.DictReader(io.StringIO(text))
    rows = []
    for i, r in enumerate(rd):
        if i == 0 and (r.get('SEASON') or '').strip() in ('Year', ''):
            continue  # units row
        rows.append(r)
    return rows


def local(tag):
    return tag.rsplit('}', 1)[-1].lower()


def gdacs_storms(raw):
    if b'<!ENTITY' in raw[:4000]:
        raise ValueError('feed declares XML entities; skipped')
    root = ET.fromstring(raw)
    out = []
    for it in root.iter():
        if local(it.tag) != 'item':
            continue
        f = {}
        for c in it.iter():
            k = local(c.tag)
            if k not in f:
                f[k] = (c.text or '').strip()
            if k == 'severity' and c.get('value'):
                f['sev_value'], f['sev_unit'] = c.get('value'), c.get('unit', '')
        if f.get('eventtype', '').upper() != 'TC':
            continue
        la, lo = num(f.get('lat')), num(f.get('long') or f.get('lon'))
        if (la is None or lo is None) and f.get('point'):
            parts = f['point'].split()
            if len(parts) == 2:
                la, lo = num(parts[0]), num(parts[1])
        if la is None or lo is None:
            continue
        kt = None
        v = num(f.get('sev_value'))
        unit = (f.get('sev_unit') or '').lower()
        if v is None:
            m = re.search(r'(\d+(?:\.\d+)?)\s*(km/h|kmh|mph|kts?|knots)', f.get('severity', '') + ' ' + f.get('description', ''), re.I)
            if m:
                v, unit = float(m.group(1)), m.group(2).lower()
        if v is not None:
            kt = v / 1.852 if 'km' in unit else v * 0.869 if 'mph' in unit else v
        name = f.get('eventname') or re.sub(r'(?i)^.*?(tropical cyclone|typhoon|hurricane|cyclone|storm)\s+', '', f.get('title', ''))
        name = re.sub(r'(?i)\b(tropical|cyclone|storm|typhoon|hurricane|depression)\b|[-:]', ' ', name).split()
        when = None
        for k in ('todate', 'pubdate', 'fromdate'):
            if f.get(k):
                try:
                    when = email.utils.parsedate_to_datetime(f[k]).astimezone(dt.timezone.utc)
                    break
                except (TypeError, ValueError):
                    pass
        out.append({'n': nice_name(name[0] if name else ''), 'la': round(la, 1), 'lo': round(lo, 1),
                    'w': int(round(kt)) if kt is not None else -1, 'c': category(kt) if kt is not None else 0,
                    'lvl': (f.get('alertlevel') or '').capitalize()[:6],
                    't': when.strftime('%Y-%m-%dT%H:%MZ') if when else ''})
    return out


SAFE = re.compile(r'^[A-Za-z0-9 .\'-]{1,40}$')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--out', default=os.path.join(HERE, '..', 'data', 'storms.json'))
    ap.add_argument('--fixtures', help='folder with last3years.csv, active.csv and gdacs.xml (for testing)')
    ap.add_argument('--archive-days', type=float, default=3, help='days between archive checks (default 3)')
    ap.add_argument('--now', help='pretend time, ISO format (testing)')
    args = ap.parse_args()
    log = lambda m: print(m, file=sys.stderr)
    now = dt.datetime.fromisoformat(args.now.replace('Z', '+00:00')) if args.now else dt.datetime.now(dt.timezone.utc)
    try:
        data = json.load(open(args.out, encoding='utf-8'))
    except (OSError, ValueError):
        data = {'storms': []}
    storms = {s['id']: s for s in data.get('storms', [])}
    changed = False

    last = data.get('archive_checked', '')
    due = not last or (now - dt.datetime.fromisoformat(last.replace('Z', '+00:00'))).total_seconds() > args.archive_days * 86400
    if due:
        try:
            new = tracks_from_rows(ibtracs_csv(read_source('last3years', args.fixtures)))
            for s in new:
                storms[s['id']] = s
            data['archive_checked'] = now.strftime('%Y-%m-%dT%H:%MZ')
            changed = True
            log(f'Archive: {len(new)} storms from the last three years')
        except (urllib.error.URLError, OSError, ValueError, csv.Error, KeyError) as e:
            log(f'Archive: failed ({type(e).__name__}: {str(e)[:80]})')
    else:
        log('Archive: checked recently, skipped')

    active = []
    try:
        cur = tracks_from_rows(ibtracs_csv(read_source('active', args.fixtures)), min_wind=0)
        for s in cur:
            storms[s['id']] = s
            active.append(s['id'])
        changed = True
        log(f'Active tracks: {len(cur)}')
    except (urllib.error.URLError, OSError, ValueError, csv.Error, KeyError) as e:
        log(f'Active tracks: failed ({type(e).__name__}: {str(e)[:80]})')

    now_pts = []
    try:
        for g in gdacs_storms(read_source('gdacs', args.fixtures)):
            if not SAFE.match(g['n']):
                continue
            try:  # a position more than 2 days old is no longer current
                age = (now - dt.datetime.fromisoformat(str(g.get('t', '')).replace('Z', '+00:00'))).total_seconds()
            except ValueError:
                continue
            if age < 2 * 86400:
                now_pts.append(g)
        changed = True
        log(f'Current positions: {len(now_pts)}')
    except (urllib.error.URLError, OSError, ValueError, ET.ParseError) as e:
        log(f'Current positions: failed ({type(e).__name__}: {str(e)[:80]})')

    if not changed:
        log('Nothing new; storms.json left as it was.')
        return 0
    # an active track counts as current for 2 days after its last point
    fresh = {i for i in active if i in storms and (now - dt.datetime.fromisoformat(storms[i]['le'].replace('Z', '+00:00'))).total_seconds() < 2 * 86400}
    for s in storms.values():
        s.pop('a', None)
        if s['id'] in fresh:
            s['a'] = 1
    for s in storms.values():
        if not SAFE.match(s['n']):
            s['n'] = 'Unnamed storm'
    out = {'updated': now.strftime('%Y-%m-%dT%H:%MZ'), 'archive_checked': data.get('archive_checked', ''),
           'source': 'IBTrACS v04 (NOAA NCEI); current positions from GDACS', 'basins': BASINS,
           'now': now_pts, 'storms': sorted(storms.values(), key=lambda s: (s['s'], s['id']))}
    tmp = args.out + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(out, f, separators=(',', ':'))
    os.replace(tmp, args.out)
    log(f'Wrote {len(out["storms"])} storm tracks, {len(fresh)} active, {len(now_pts)} current positions.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
