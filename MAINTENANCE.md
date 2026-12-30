# Maintenance

Scores are collected twice a day, and about every 5 minutes while a meet on the schedule is running. Whether they are truly live depends on when MyMeetScores posts them. That is first tested at the Sweetheart Invitational, Jan 8 to 10, 2027.

## How it works

1. **Collect.** GitHub runs `tools/collect.py` twice a day (`.github/workflows/collect.yml`). It reads the MyMeetScores meet list, opens recent Colorado meets and the travel meets on the watch list, and keeps every division, Levels 2 to 10, that has a CGI athlete.
2. **Check.** Each all-around must match its four events, or the whole meet is refused and the old copy stays. Then `tests/` run.
3. **Save.** Results go to `data/meets/`, and are merged into `data/scores.json`.
4. **Publish.** The same run puts the page and its data on GitHub Pages. Nothing is copied by hand. An open page looks for new scores every minute.

On a phone, the page installs from Share, Add to Home Screen.

| File | What it holds | Edit by hand? |
|---|---|---|
| `data/config.json` | Season, `schedule`, meet list, clubs, watch list, collection settings | Only the season, schedule, watch list and settings |
| `data/meets/*.json`, `data/scores.json`, `data/state.json` | Collected data | No |
| `tools/collect.py` | The collector. Python standard library only | When the source changes |
| `index.html`, `manifest.webmanifest`, `icons/`, `fonts/` | The app. Type is set in Anybody, which stretches: `fit()` widens or narrows it to fill the line. No build step, no libraries | For new features |
| `tests/fall-2026/` | Ten meets read and totalled by hand, used to prove the collector right | No |

## Start of each season (August)

1. In `data/config.json`: set `season` and `source.season_start`, update `source.watch_names` with travel meets outside Colorado, empty `meets`, and replace `schedule` with the new meet schedule.
2. Move last season's `data/meets/*.json` and `data/state.json` to `archive/<season>/`.
3. Re-read the MyMeetScores terms and `robots.txt`. If they now forbid this, stop.
4. Actions tab, Collect meet scores, Run workflow. Compare five gymnasts with the source page.

## Meet days

Each entry in `schedule` has `match` (words in the meet's name at MyMeetScores), its time zone and its dates. With no `sessions`, scores are read all day, 8 am to 9 pm local time. When the host posts times, add `sessions` as `[start, end, level]`, with the gym as an optional fourth value: fewer reads, and parents see the times in the app. Add only sessions with CGI athletes.

Optional fields for the meet guide on the Schedule tab: `starts` and `ends` (what the two times are, such as Open stretch and Awards), `logo` (a file in `logos/`), `address` (also turns the venue into a Google Maps link), `site`, `tickets` (a link), and `info` as `[title, text]`. If the host gives no end time, enter four hours after the start so scores are still read, and leave out `ends` so the guess is not shown.

Never enter which gymnast is in which session. This page is public, and that would say where a named child will be and when. Each family picks its level and session, and the choice is kept only on that phone.

A run that sees a session within 14 hours starts the next run, and so on until the last session ends. To stop it, cancel the run in the Actions tab.

## Following gymnasts before their first meet

`roster` in `data/config.json` lists first name, last initial and level. To check last initials, run the workflow "Find gymnasts from last season" with the levels and first names, as in `8: Ann, Bea C; 9: Cy`. Keep it alphabetical, and never note a session. For a gymnast who moved up during the season, add `from` with the earlier level so the scores stay together. If the results use another spelling, add it as `aka`. A first name alone matches any last initial at that level; when the initial is known, put it in `n` and keep the first name in `aka`.

## Leaving a meet out

Add its MyMeetScores id to `source.skip_ids` and take it out of `meets`. The August and December 2026 CGI mobility meets are left out this way. `source.skip_names` leaves out any meet whose name has those words, so a new mobility meet stays out too.

## Leaving a child out

Put her athlete id from the source in `source.hide` in `data/config.json`, then run the collector with "Re-read every meet" ticked.

## Travel meets

Colorado meets are found automatically. For any other state, add part of the meet's name to `source.watch_names`, or its MyMeetScores id to `source.watch_ids`.

## When something breaks

- GitHub emails the repository owner if a run fails. The site is often down for a while, so the collector only fails after three days without a good read.
- "layout changed": the page used to carry its data as `var MEETS = [...]` and `var MEET_RESULTS = [...]`. Find the new form and fix `embedded()`.
- "refused" (403 or 429): do not work around it. Ask the site.
- "a total does not match": the source has an error. Usually it corrects itself within days; meets are re-read for 14 days.

## Rules that must not be broken

- A missing score is missing, never zero. A 0.000 at the source is treated as not posted.
- All-arounds are compared between meets only when all four events are posted.
- First name and last initial only. Full names are never stored or logged. Remove any child whose parent asks.
- Keep the wait between pages and the page cap. This is a guest on someone else's site.

## Known limits

- Two CGI gymnasts with the same first name, last initial and level at one meet are told apart with an extra letter. If they only meet in some meets, their seasons could mix. The fix is to key on the source's athlete id.
- Stars are saved on one phone or browser only.
- State 2026, session 8: no vault or bars for five CGI Level 3 athletes. Level 2: no scores for one. Blank at the source.

## Decision log

| Date | Decision | Why |
|---|---|---|
| Dec 29, 2026 | Data kept apart from the app | Yearly updates should not touch code |
| Dec 29, 2026 | MyMeetScores collected automatically | Its terms call names and scores "factual public information", and nothing found there bars automatic collection. Its robots file allows ordinary programs. It blocks many AI crawlers, so an ordinary program collects, not an AI |
| Dec 29, 2026 | ScoreCat not used | Results pages bar automatic collection without prior written permission |
| Dec 29, 2026 | MeetScoresOnline not used | Bars scraping. It has an API (`meetscoresonline.com/MSOApi`) that needs a key from them |
| Dec 29, 2026 | Not relied on for live scores | During a live meet in Illinois, ScoreCat was posting while MyMeetScores still had nothing 90 minutes later. Re-test at the Sweetheart Invitational, Jan 8 to 10, 2027 |
| Dec 29, 2026 | Public page and code, first names and last initials only | Updates itself, opens from one link, and parents need no account |
