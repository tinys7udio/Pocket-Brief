# Daily OSINT refresh

Every brief is swept once a day so the app's **currency** chip stays honest. A sweep looks for what changed since
the brief's `last_refresh`, adds new **signals**, and records that the sweep ran. It is AI-drafted: it never
validates anything, and it never rewrites a sourced claim or the brief's first screen. An officer still signs off (`status`, `reviewed_by`,
`last_reviewed`), and that stays separate from currency.

Run it at about 06:00 Singapore time so commanders open a fresh app in the morning.

## Steps

1. Start from the latest `main`. Read `data/countries.json`: one sweep per country, from its `last_refresh` to today.
   "Today" is the date in Singapore (`TZ=Asia/Singapore date +%F`): at 06:00 there the container's UTC clock still
   shows the day before. `swept` is that Singapore date.
2. For each country, search the open web for what happened since `last_refresh`, plus anything scheduled in the next
   30 days. Read the country file's `leadership` (names and posts), `outlets` and existing `signals` first, so you
   search with the right names and do not repeat a signal. What counts, most important first:
   - senior defence and military leadership changes: check each of the six key leaders is still in post, and watch for
     their **promotions and new appointments** (a new rank, a new post, a retirement date announced). Each one is a
     signal and goes under **For officer review** with the leader's name, so an officer can update `career` and
     `promotions` (the sweep never edits them);
   - defence budget and spending; strategy, doctrine and law;
   - major exercises, deployments and incidents;
   - capability deliveries, contracts and fielding; defence industry and exports;
   - anything involving Singapore or the SAF.
3. Write one sweep file per country (in a scratch folder, not the repo):

   ```json
   {"country": "pol", "swept": "YYYY-MM-DD", "signals": [
     {"date": "YYYY-MM", "event_date": "YYYY-MM-DD", "event_end": "YYYY-MM-DD",
      "headline": "One or two plain factual sentences: who, what, when.",
      "short": "About five words, at most 44 characters",
      "sowhat": "One sentence: why it matters to an SAF commander (our judgement).",
      "url": "https://...", "publisher": "Outlet name", "tier": "official|reference|press|think-tank|academic"}]}
   ```

   `event_date` only when the source states the day (a later date shows as "coming up" in Pulse); `event_end` only for
   multi-day events. An empty `signals` list is a valid sweep: nothing new, but the sweep still ran.
   Write a sweep file only for a country you actually swept: with a dozen briefs the search budget can run short, and a
   country left out keeps its old `last_refresh`, so its currency chip stays honest. Name any skipped country in the
   pull request.
4. Apply and check: `python3 -I tools/refresh.py <sweep files>` then
   `python3 -I -m unittest discover -s tools -p 'test_*.py'`. Both must pass; fix the sweep file, never the checks.
   `refresh.py` prints a `FOR OFFICER REVIEW, first screen` line when a coming event has passed or the screen was
   written more than 30 days ago. Copy each one into the pull request.
5. Commit on a branch `refresh/YYYY-MM-DD` as `Daily sweep YYYY-MM-DD: N new signals`, push, and open a pull request
   whose description lists each new signal and anything **for officer review** (below). Do not merge it yourself:
   GitHub's **Checks** workflow (`.github/workflows/checks.yml`) runs the data check and tests and merges a `refresh/`
   pull request when they pass and it changes only files under `data/`. Railway then deploys `main`. A few minutes
   later, confirm the pull request merged; if the checks failed, read the failing step and report it.

## Rules (from CLAUDE.md, non-negotiable)

- **Open sources only.** Every signal links to the page that reports it. Prefer official government and military
  sites, then reference works (Janes, IISS), then reputable defence press. **Never use state media as a signal's
  only source**. State media means party-state, junta and propaganda outlets: Russian, Belarusian, Chinese and North
  Korean state outlets; Viet Nam's VNA, Nhân Dân, Quân đội nhân dân and VTV; Laos's KPL and Vientiane Times; Cambodia's
  AKP; Myanmar junta outlets (Global New Light of Myanmar, MRTV, Myawady). A one-party state's own defence ministry
  site is official; government-owned agencies in pluralist states (Bernama, Antara, Philippine News Agency) are press.
- **Report, do not invent.** Only what the source says, in plain words. If a fact cannot be confirmed, leave it out.
  `sowhat` is our judgement and reads as one.
- **People: public role information only.** No family, home or private details.
- **Do not edit the rest of the brief.** If a key leader has changed or been promoted, a budget or personnel figure is out of date, or
  a signal contradicts a claim, add the signal and list it under **For officer review** in the pull request. Do not
  change `front`, `snapshot`, `leadership`, claims, `status`, `reviewed_by` or `last_reviewed`.
- **Watch the first screen.** It is what a commander reads first: bottom line, so what, next step, three changes and up to
  four coming events (`snapshot` and `front`). Read it before each sweep. If news makes any line wrong, overtakes the next
  step, or matters more than one of the three changes, add the signal and put it at the **top** of **For officer review**:
  name the line and suggest new wording. Until someone updates it, the app tells readers how many newer reports there are.
- **No new countries.** The owner adds countries; the sweep covers only the files in `data/`.
