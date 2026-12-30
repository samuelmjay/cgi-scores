"""Run: python3 -m unittest discover tests. No network."""
import datetime as dt, pathlib, sys, unittest
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
import collect as c

def row(name, team, s, l, d, vt, ub, bb, fx, gid, aa=None):
    return dict(name=name, team='x', session=s, level=l, division=d, vault=vt, bars=ub, beam=bb, floor=fx,
                aa=sum(x or 0 for x in (vt, ub, bb, fx)) if aa is None else aa, gymnast_id=gid, team_id=team)

class Collect(unittest.TestCase):
    def test_reads_embedded_data(self):
        self.assertEqual(c.embedded('x; var MEET_RESULTS = [{"a":9.4250000000000007}];\nvar b=1', 'MEET_RESULTS')[0]['a'], 9.425)

    def test_keeps_only_divisions_with_cgi(self):
        rows, clubs = c.convert('m', [row('Ann Able', 1, '2', '8', 'Jr A', 9, 9, 9, 9, 1), row('Bea Best', 5, '2', '8', 'Jr A', 9.1, 9, 9, 9, 2),
                                      row('Cy Cole', 5, '2', '9', 'Jr A', 9, 9, 9, 9, 3), row('Di Dunn', 1, '2', 'Xcel Gold', 'All', 9, 9, 9, 9, 4)], 1)
        self.assertEqual([(r['n'], r['c'], r['l'], r['d']) for r in rows], [('Bea B.', '5', 8, 'Junior A'), ('Ann A.', 'CGI', 8, 'Junior A')])

    def test_missing_is_never_zero(self):
        rows, _ = c.convert('m', [row('Ann Able', 1, '', '3', '', None, 0, 9.225, 9.35, 1)], 1)
        self.assertEqual((rows[0]['v'], rows[0]['s'], rows[0]['d']), ([None, None, 9.225, 9.35], 1, 'All'))

    def test_bad_total_is_refused(self):
        with self.assertRaises(ValueError):
            c.convert('m', [row('Ann Able', 1, '1', '3', 'A', 9, 9, 9, 9, 1, aa=35)], 1)

    def test_same_initial_gets_more_letters(self):
        rows, _ = c.convert('m', [row('Emma Stone', 1, '1', '7', 'A', 9, 9, 9, 9, 1), row('Emma Swift', 1, '1', '7', 'A', 8, 9, 9, 9, 2)], 1)
        self.assertEqual({r['n'] for r in rows}, {'Emma S.', 'Emma Sw.'})

    def test_names(self):
        self.assertEqual([c.display(x) for x in ('Ana Maria Stone', "Ni'Ka Vale", 'SCARLET FROST', 'Kk Lane', 'Juno (Gem) Grant')],
                         ['Ana S.', 'Ni’Ka V.', 'Scarlet F.', 'Kk L.', 'Juno G.'])

    def test_which_meets_are_read(self):
        cfg = {'meets': [], 'source': dict(states=['CO'], watch_ids=[], watch_names=['Kupets'], season_start='2026-08-01', recheck_days=14)}
        def m(i, st, date, g=50, name='A'): return dict(id=i, state=st, date=date, endDate=date, gymnasts=g, name=name)
        got = c.candidates([m(1, 'CO', 'Jan 8, 2027'), m(2, 'TX', 'Jan 8, 2027'), m(3, 'GA', 'Jan 7, 2027', name='Courtney Kupets Pink'),
                            m(4, 'CO', 'Jan 20, 2027'), m(5, 'CO', 'Jan 8, 2027', 0), m(6, 'CO', 'Oct 8, 2025')], cfg, {'meets': {}}, dt.date(2027, 1, 11))
        self.assertEqual([x['id'] for x in got], [1, 3])
        cfg['source']['skip_ids'] = [1]
        self.assertEqual(c.candidates([m(1, 'CO', 'Jan 8, 2027')], cfg, {'meets': {}}, dt.date(2027, 1, 11)), [])
        cfg['source']['skip_names'] = ['mobility meet']
        self.assertEqual(c.candidates([m(7, 'CO', 'Jan 8, 2027', name='2027 CGI Mobility Meet')], cfg, {'meets': {}}, dt.date(2027, 1, 11)), [])

    def test_live_windows_use_the_meets_own_time_zone(self):
        cfg = {'schedule': [{'match': 'Kupets', 'tz': 'America/New_York', 'start': '2027-03-05', 'end': '2027-03-07', 'sessions': [['2027-03-05T08:00', '2027-03-05T12:00']]}]}
        at = lambda s: c.windows(cfg, dt.datetime.fromisoformat(s + '+00:00'))
        self.assertEqual(at('2027-03-05T12:30')[1], 30)            # 7:30 am in Savannah
        self.assertEqual((len(at('2027-03-05T13:00')[0]), at('2027-03-05T13:00')[1]), (1, 0))
        self.assertEqual(at('2027-03-05T17:31'), ([], None))                # half an hour after noon: over
        self.assertEqual(at('2027-03-03T13:00'), ([], None))                # two days ahead: too early to wait
        self.assertEqual(c.windows({}, dt.datetime.now(dt.timezone.utc)), ([], None))

    def test_no_session_times_means_all_day(self):
        cfg = {'schedule': [{'match': 'Sweetheart', 'tz': 'America/Denver', 'start': '2027-01-08', 'end': '2027-01-10'}]}
        at = lambda s: c.windows(cfg, dt.datetime.fromisoformat(s + '-07:00'))
        self.assertEqual((len(at('2027-01-09T08:00')[0]), len(at('2027-01-10T20:59')[0])), (1, 1))
        self.assertEqual(at('2027-01-08T21:00'), ([], 660))                 # 11 hours until the next morning
        self.assertEqual(at('2027-01-10T21:00'), ([], None))

    def test_same_words_in_an_older_meet_do_not_count(self):
        w = {'match': 'State', 'start': '2027-03-19'}
        self.assertFalse(c.same(w, 'Fall State', '2026-12-04')); self.assertTrue(c.same(w, 'Optional State', '2027-03-18'))

    def test_hidden_athletes_are_dropped(self):
        rows, _ = c.convert('m', [row('Ann Able', 1, '1', '3', 'A', 9, 9, 9, 9, 1), row('Bea Best', 1, '1', '3', 'A', 9, 9, 9, 9, 2)], 1, hide=[1])
        self.assertEqual([r['n'] for r in rows], ['Bea B.'])

    def test_fall_2026_matches_hand_checked_scores(self):
        """The ten fall meets were first read and totalled by hand. The collector must agree, gymnast by gymnast."""
        for f in sorted((ROOT / 'tests' / 'fall-2026').glob('*.txt')):
            path = c.MEETS / f'{f.stem}.json'
            if not path.exists(): self.skipTest('meets not collected yet')
            want, lv = set(), None
            for l in f.read_text(encoding='utf8').splitlines():
                if l[0] == '#': lv = int(l.split()[1][1:]); continue
                p = l.split(';')
                if p[1] == 'CGI': want.add((p[0].split()[0], lv, tuple(None if x in '-0' else int(x) / 1000 for x in p[2:6])))
            got = {(r['n'].split()[0], r['l'], tuple(r['v'])) for r in c.load(path) if r['c'] == 'CGI'}
            self.assertEqual(want, got, f.stem)

if __name__ == '__main__':
    unittest.main()
