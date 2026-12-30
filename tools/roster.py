#!/usr/bin/env python3
"""Find CGI gymnasts by first name in last season's results, so families can follow them before their first meet.

  python3 tools/roster.py "Ann, Bea, Cy" 8 2026-01-01 2026-07-31

Prints first name, last initial and last season's levels only. Nothing is saved: add the right ones to `roster` in data/config.json.
"""
import datetime as dt, re, sys, unicodedata
import collect as c

plain = lambda s: unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode().lower().replace("'", '')


def main(names, level, start, end, pages=9):
    want = [n.strip() for n in names.split(',') if n.strip()]
    src = c.load(c.CONFIG)['source']
    site = c.Site(src)
    a, b = (dt.date.fromisoformat(x) for x in (start, end))
    todo = []
    for m in c.embedded(site.page('/meets.php', '"hasScores"'), 'MEETS'):
        try:
            d = c.day(m['date'])
        except (ValueError, KeyError):
            continue
        if a <= d <= b and m.get('gymnasts') and m.get('state') in src['states']:
            todo.append(m)
    first = lambda m: 0 if re.search('winterfest', m['name'], re.I) else 1 if re.search('state', m['name'], re.I) else 2
    todo.sort(key=lambda m: (first(m), -int(m['gymnasts'])))
    print(len(todo), 'meets with scores in that period')
    seen = {}
    for m in todo[:pages]:
        try:
            rows = c.embedded(site.page(f'/meet-results.php?id={m["id"]}', 'MEET_RESULTS'), 'MEET_RESULTS')
        except c.Unavailable as e:
            print('SKIPPED', e); continue
        ours = [r for r in rows if r['team_id'] == src['team_id']]
        print(f'{c.clean(m["name"])}, {m["date"]}: {len(ours)} CGI results')
        for r in ours:
            g = seen.setdefault(r['gymnast_id'], {'n': c.display(r['name']), 'l': set()})
            g['l'].add(str(r['level']).strip())
    print(len(seen), 'CGI gymnasts seen')
    near = {str(int(level) + k) for k in (-2, -1, 0, 1)}
    for w in want:
        hit = [g for g in seen.values() if plain(g['n'].split()[0]) == plain(w) or len(w) == 1 and plain(g['n']).startswith(plain(w))]
        close = [g for g in hit if g['l'] & near] or hit
        print(f'{w}:', '; '.join(f'{g["n"]} (Level {", ".join(sorted(g["l"]))})' for g in close) or 'NOT FOUND')
    print(f'Others at Levels {int(level) - 1} and {level}:', ', '.join(sorted(g['n'] for g in seen.values() if g['l'] & {str(int(level) - 1), level} and not any(plain(g['n'].split()[0]) == plain(w) for w in want))))


if __name__ == '__main__':
    main(*sys.argv[1:5])
