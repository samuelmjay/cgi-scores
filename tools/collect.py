#!/usr/bin/env python3
"""Collect CGI meet results from MyMeetScores and rebuild data/scores.json.

  python3 tools/collect.py            look for new or corrected meets, then rebuild
  python3 tools/collect.py --all      re-read every meet already in data/config.json, then rebuild
  python3 tools/collect.py --build    rebuild only, no network
  python3 tools/collect.py --live     during a session: read only the meets under way (see `schedule` in data/config.json)
  python3 tools/collect.py --wait     minutes until the next session: 0 if one is on now, nothing if none within 14 hours

Manners: obeys robots.txt, says who it is, waits between pages, and caps pages per run.
Privacy: full names are turned into first name + last initial in memory and are never stored or printed.
"""
import datetime as dt, html, json, pathlib, re, sys, time, unicodedata, urllib.error, urllib.parse, urllib.request, urllib.robotparser, zoneinfo

ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIG, STATE, SCORES, MEETS = (ROOT / 'data' / n for n in ('config.json', 'state.json', 'scores.json', 'meets'))
AGENT = 'cgi-meet-scores/1.0 (parent-run, non-commercial)'
EVENTS = ('vault', 'bars', 'beam', 'floor')


class Unavailable(Exception):
    pass


def load(path, default=None):
    return json.loads(path.read_text(encoding='utf8')) if path.exists() else default


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf8')


def save_rows(path, rows):
    path.write_text('[\n' + ',\n'.join(json.dumps(r, ensure_ascii=False, separators=(',', ':')) for r in rows) + '\n]\n', encoding='utf8')


# ---------- reading the site ----------
class Site:
    def __init__(self, cfg, live=False):
        self.cfg, self.pages, self.last, self.pauses = cfg, 0, 0, (0,) if live else (0, 60, 180)
        self.robots = urllib.robotparser.RobotFileParser()
        self.robots.parse(self._get('/robots.txt').splitlines())

    def _get(self, path):
        wait = self.last + self.cfg['seconds_between_pages'] - time.time()
        if self.last and wait > 0:
            time.sleep(wait)
        try:
            req = urllib.request.Request(self.cfg['base'] + path, headers={'User-Agent': AGENT})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode('utf8', 'replace')
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            raise Unavailable(f'{path}: {e}') from None
        finally:
            self.last = time.time()

    def page(self, path, marker):
        if not self.robots.can_fetch(AGENT.split('/')[0], self.cfg['base'] + path):
            raise SystemExit(f'robots.txt no longer allows {path}. Stopping; see MAINTENANCE.md.')
        for pause in self.pauses:       # the site runs out of database connections now and then
            time.sleep(pause)
            try:
                self.pages += 1
                text = self._get(path)
                if marker in text:
                    return text
                err = Unavailable(f'{path}: no {marker} in the page (site error, or its layout changed)')
            except Unavailable as e:
                err = e
                if ' 403' in str(e) or ' 429' in str(e):
                    break               # refused: do not push
        raise err


def embedded(text, name):
    """The page carries its data as `var NAME = [...]`. Return that list."""
    m = re.search(r'\b' + name + r'\s*=\s*(?=\[)', text)
    if not m:
        raise Unavailable(f'{name} not found: the page layout changed')
    return json.JSONDecoder().raw_decode(text, m.end())[0]


def clean(s):
    return html.unescape(urllib.parse.unquote(str(s or ''))).replace("'", '’').strip()


def day(s):
    return dt.datetime.strptime(s, '%b %d, %Y').date()


# ---------- turning a meet into rows ----------
def display(full, letters=1):
    parts = [p for p in clean(full).split() if not p.startswith('(')]
    first = parts[0].title() if parts[0].isupper() and len(parts[0]) > 2 else parts[0]
    return first + (f' {parts[-1][:letters].title()}.' if len(parts) > 1 else '')


def division(d):
    d = clean(d).replace('.', '')
    d = re.sub(r'^(Jr|JR)\b', 'Junior', d)
    return re.sub(r'^(Sr|SR)\b', 'Senior', d) or 'All'


def convert(meet_id, results, team_id, hide=()):
    """Rows for every division, Levels 2 to 10, that has at least one CGI athlete."""
    rows = [r for r in results if re.fullmatch(r'[2-9]|10', str(r['level']).strip()) and r['gymnast_id'] not in hide]
    key = lambda r: (str(r['session']), str(r['level']), str(r['division']))
    keep = {key(r) for r in rows if r['team_id'] == team_id}
    out, clubs, seen = [], {}, {}
    for r in (r for r in rows if key(r) in keep):
        v = [None if not r[e] else round(float(r[e]), 3) for e in EVENTS]    # 0.000 and blank both mean "not posted"
        if abs(sum(x or 0 for x in v) - float(r['aa'] or 0)) > 0.0015:
            raise ValueError(f'{meet_id}: a total does not match its four events (session {r["session"]}, level {r["level"]})')
        ours = r['team_id'] == team_id
        club = 'CGI' if ours else str(r['team_id'])
        clubs[club] = 'CGI' if ours else clean(r['team'])
        n, letters = display(r['name']), 1
        while ours and seen.get((n, str(r['level'])), r['gymnast_id']) != r['gymnast_id'] and letters < 4:
            letters += 1
            n = display(r['name'], letters)                                  # two gymnasts, same first name and initial
        if ours:
            seen[(n, str(r['level']))] = r['gymnast_id']
        s = re.sub(r'\D', '', str(r['session'] or '')) or '1'
        out.append(dict(m=meet_id, s=int(s), l=int(r['level']), d=division(r['division']), n=n, c=club, v=v))
    out.sort(key=lambda r: (r['s'], r['l'], r['d'], -sum(x or 0 for x in r['v']), r['n']))
    return out, clubs


def describe(m):
    a, b = day(m['date']), day(m.get('endDate') or m['date'])
    name = clean(m['name'])
    short = re.sub(r'\b20\d\d\b|\bInvitational\b|\bGymnastics\b', '', name)
    short = re.sub(r'\s+', ' ', short).strip(' -') or name
    span = f'{a:%b} {a.day}' + ('' if a == b else f'–{b.day}' if a.month == b.month else f' – {b:%b} {b.day}') + f', {b.year}'
    slug = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode().lower()
    return dict(id=re.sub(r'[^a-z0-9]+', '-', slug).strip('-') + f'-{m["id"]}', name=name, short=short, day=f'{a:%b} {a.day}', dates=span,
                place=', '.join(x for x in (clean(m.get('city')), clean(m.get('state'))) if x), source='MyMeetScores',
                url=f'https://mymeetscores.com/meet-results.php?id={m["id"]}', source_id=m['id'], start=a.isoformat())


# ---------- deciding what to read ----------
def candidates(listing, cfg, state, today):
    src, known = cfg['source'], {m['source_id'] for m in cfg['meets']}
    out = []
    for m in listing:
        if m['id'] in src.get('skip_ids', ()) or any(w.lower() in clean(m.get('name')).lower() for w in src.get('skip_names', ())):
            # left out on purpose
            continue
        try:
            a, b = day(m['date']), day(m.get('endDate') or m['date'])
        except (ValueError, KeyError):
            continue
        near = m.get('state') in src['states'] or m['id'] in src['watch_ids'] or m['id'] in known \
            or any(w.lower() in clean(m['name']).lower() for w in src['watch_names'])
        if not near or a > today or a.isoformat() < src['season_start'] or not m.get('gymnasts'):
            continue
        old = state['meets'].get(str(m['id']), {})
        changed = old.get('gymnasts') != m['gymnasts']
        fresh = (today - b).days <= src['recheck_days'] and old.get('cgi', 1)
        if changed and (m['id'] not in known or old) or fresh:
            out.append(m)
    return sorted(out, key=lambda m: day(m['date']), reverse=True)


def windows(cfg, now):
    """Meets with a session on now, and minutes until the next one. Times are local to the meet.
    With no session times listed, the whole day counts, 8 am to 9 pm. Reading goes on for half an hour after a session."""
    on, waits = [], []
    for m in cfg.get('schedule', []):
        tz, a, b = zoneinfo.ZoneInfo(m['tz']), *(dt.date.fromisoformat(m[k]) for k in ('start', 'end'))
        days = [(a + dt.timedelta(d)).isoformat() for d in range((b - a).days + 1)]
        spans = [(s[0], s[1], 30) for s in m.get('sessions', [])] or [(d + 'T08:00', d + 'T21:00', 0) for d in days]
        for a, b, extra in spans:
            a, b = (dt.datetime.fromisoformat(x).replace(tzinfo=tz) for x in (a, b))
            if a <= now < b + dt.timedelta(minutes=extra):
                on.append(m) if m not in on else None; waits.append(0)
            elif now < a:
                waits.append(-(-(a - now).total_seconds() // 60))
    return on, int(min(waits)) if waits and min(waits) <= 14 * 60 else None


def same(w, name, start):
    """Is this meet at the source the one on our schedule? The words match and it starts at most 4 days early."""
    early = (dt.date.fromisoformat(w['start']) - dt.timedelta(4)).isoformat()
    return w['match'].lower() in clean(name).lower() and (start or '') >= early


def build(cfg):
    rows = []
    for m in cfg['meets']:
        rows += load(MEETS / f'{m["id"]}.json', [])
    save_rows(SCORES, rows)
    return rows


def main(args):
    cfg = load(CONFIG)
    if '--build' in args:
        print(len(build(cfg)), 'rows'); return 0
    on, wait = windows(cfg, dt.datetime.now(dt.timezone.utc))
    if '--wait' in args:
        print('' if wait is None else wait); return 0
    live = '--live' in args
    if live and not on:
        print('no session on now'); return 0
    state = load(STATE, {'meets': {}, 'last_ok': None})
    today, src = dt.date.today(), cfg['source']
    known = {m['source_id']: m for m in cfg['meets']}
    changed = problems = 0
    try:
        site = Site(src, live)
        if '--all' in args:
            todo, limit = [{'id': i} for i in known], 99
        elif live and all(any(same(w, m['name'], m.get('start')) for m in cfg['meets']) for w in on):
            todo, limit = [{'id': m['source_id']} for m in cfg['meets'] if any(same(w, m['name'], m.get('start')) for w in on)], 5
        else:
            listing = embedded(site.page('/meets.php', '"hasScores"'), 'MEETS')
            todo, limit = candidates(listing, cfg, state, today), src['max_pages_per_run']
            if live:                    # first sighting; after that only the meet's own page is read
                todo = [m for m in todo if any(same(w, m['name'], day(m['date']).isoformat()) for w in on)]
        print(len(todo), 'meets to read')
        for item in todo:
            if site.pages >= limit:
                print('page cap reached; the rest wait for the next run'); break
            try:
                text = site.page(f'/meet-results.php?id={item["id"]}', 'MEET_RESULTS')
                info, results = embedded(text, 'MEETS')[0], embedded(text, 'MEET_RESULTS')
                entry = known.get(item['id']) or describe(info)
                rows, clubs = convert(entry['id'], results, src['team_id'], src.get('hide', ()))
            except (Unavailable, ValueError) as e:
                problems += 1; print('SKIPPED', e); continue
            cgi = sum(r['c'] == 'CGI' for r in rows)
            state['meets'][str(item['id'])] = {'gymnasts': info.get('gymnasts', len(results)), 'cgi': cgi, 'read': today.isoformat()}
            print(f'{clean(info["name"])}: {len(results)} athletes, {cgi} CGI (Levels 2 to 10), {len(rows)} rows kept')
            path = MEETS / f'{entry["id"]}.json'
            if not cgi or load(path) == rows:
                continue
            save_rows(path, rows); changed += 1
            entry['full'] = True
            cfg['clubs'].update(clubs)
            if item['id'] not in known:
                cfg['meets'].append(entry); known[item['id']] = entry
        state['last_ok'] = today.isoformat()
    except Unavailable as e:
        problems += 1; print('SITE UNAVAILABLE', e)
    if changed:
        cfg['meets'].sort(key=lambda m: m.get('start') or day(m['dates'].split('–')[0].split(',')[0].strip() + f', {m["dates"][-4:]}').isoformat())
        cfg['clubs'] = dict(sorted(cfg['clubs'].items()))
        cfg['updated'] = today.isoformat()
        cfg['updated_at'] = dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
        save(CONFIG, cfg)
        print(len(build(cfg)), 'rows in scores.json')
    save(STATE, state)
    print(changed, 'meets changed,', problems, 'problems')
    if live:
        return 0                        # a missed reading is retried in five minutes
    # One bad day is normal for this site. Fail, so that GitHub emails the owner, only after three days without a good read.
    last = state['last_ok']
    return int('--all' in args and problems > 0 or last is None or (today - dt.date.fromisoformat(last)).days >= 3)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
