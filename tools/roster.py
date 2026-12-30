#!/usr/bin/env python3
"""Find CGI gymnasts by first name in past results, so families can follow them before their first meet.

  python3 tools/roster.py "8: Ann, Bea C; 9: Cy" 2026-01-01 2026-12-31

Give the last initial where it is known. Prints first name, last initial and the levels seen, only for the names asked
about and near spellings. Nothing is saved: add the right ones to `roster` in data/config.json.
"""
import datetime as dt, difflib, re, sys, unicodedata
import collect as c

plain = lambda s: unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode().lower().replace("'", '')


def asked(text):
    """'8: Ann, Bea C' -> [(8, 'Ann', ''), (8, 'Bea', 'C')]"""
    out = []
    for part in text.split(';'):
        level, _, names = part.partition(':')
        for n in filter(None, (x.strip(' .') for x in names.split(','))):
            first, _, last = n.partition(' ')
            out.append((int(level), first, last.strip(' .')))
    return out


def look(level, first, last, seen):
    """Same first name at a level close by, then near spellings with the same initial."""
    near = {str(level + k) for k in (-2, -1, 0, 1)}
    f = lambda g: plain(g['n'].split()[0])
    initial = lambda g: not last or plain(g['n'].split()[-1])[:1] == plain(last)[:1]
    hit = [g for g in seen if (f(g) == plain(first) or len(first) == 1 and f(g).startswith(plain(first))) and g['l'] & near]
    if hit:
        return 'same' if any(initial(g) for g in hit) else 'other initial', [g for g in hit if initial(g)] or hit
    like = [g for g in seen if last and initial(g) and g['l'] & near and difflib.SequenceMatcher(None, f(g), plain(first)).ratio() >= .6]
    if like:
        return 'near spelling', like
    far = [g for g in seen if f(g) == plain(first) and initial(g)]
    return ('other level', far) if far else ('not found', [])


def main(names, start, end, pages=10):
    want = asked(names)
    src = c.load(c.CONFIG)['source']
    site = c.Site(src)
    a, b = (dt.date.fromisoformat(x) for x in (start, end))
    todo = []
    for m in c.embedded(site.page('/meets.php', '"hasScores"'), 'MEETS'):
        try:
            d = c.day(m['date'])
        except (ValueError, KeyError):
            continue
        if a <= d <= b and m.get('gymnasts') and m.get('state') in src['states'] and not re.search('xcel|platinum|diamond|sapphire', m['name'], re.I):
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
    for level, first, last in want:
        how, hit = look(level, first, last, seen.values())
        print(f'{level} {first} {last}'.strip() + f': {how}', '; '.join(f'{g["n"]} (Level {", ".join(sorted(g["l"]))})' for g in hit))


if __name__ == '__main__':
    main(*sys.argv[1:4])
