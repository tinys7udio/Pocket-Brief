# IREO Country Schema (Pocket Brief data contract)

`data/countries.json` lists the briefs the app offers: `{ default: "<iso3>", countries: [ { iso3, name, name_local?,
lang?, region?, sub_region?, file, flag?, status, last_refresh, last_reviewed?, sources, coverage, engagement?, bluf?,
spend?, personnel?, hero?, emblem?, leaders?, signals? } ] }`.
It is generated from the country files by `tools/build_manifest.py`, so it never holds facts of its own:
- `coverage` counts the nine IREO areas the file covers: structure and organisation, budget, concept of operations,
  capabilities and emerging tech, key leadership and their words, news outlets and scholarship, how the SAF can learn,
  the engagement angle, and what we want and offer.
- `engagement` is the highest `level_now` across `engagement.lines`, with its ladder label, and `target`, the highest
  `level_target`.
- `bluf` is `snapshot.bluf.text`.
- `spend` is the latest `force.budget.trend` point with a `pct_gdp` (`{ pct_gdp, year, basis, estimate }`);
  `personnel` the latest `trends.personnel` point (`{ value, year }`).
- `hero` is the `hero_photo` (`{ src, alt: caption, credit: "author · licence" }`); `emblem` the last `forces` symbol.
- `leaders` is the first six `leadership` entries (`{ name, short?: short_name, role: role_short or appointment, photo }`).
- `signals` is every signal with a `short` headline (`{ date, short, event_date?, event_end? }`), for Pulse.

The app opens on the world overview: a dot map of the whole world lit only where a brief exists, five region tiles
and Pulse. `?r=<region id>` opens a region (its map and a card per brief) and `?c=<iso3>#<stage or part>` a brief.
The browser's back button moves between them. In a brief, readers switch from the country card (desktop), the header
(phone), the `C` key or search; "Keep my place" opens the same section in the next country, and the library ("All
briefs") shows every brief with its status, currency, coverage and engagement level.

`data/geo/world.json` holds the home page's maps, built from Natural Earth by `tools/geo/build-world.mjs`:
`{ source, note, home: { iso3, name, lon, lat }, regions: [ { id, name, letter } ], region_of: { <ISO3>: <region id> | null },
maps: { world | <region id>: { frame: { lon0, lon1, lat0, lat1, phi0 }, w, h, step, dots, rows, points: { <ISO3>: [x, y] } } } }`.
`rows` are run-length coded dot rows (`<token><count>`, the token an ISO3 code, `.` for sea, or a region letter for land
without a code), so any country lights up once it has a brief. A country's region on the map comes from its own file's
`region`, matched to `regions[].name`.

One JSON object per country at `data/<iso3>.json`. Generate Zod types from this and validate at load.
Every factual node carries `source` + `confidence`. Dates are ISO `YYYY-MM-DD`.

## Shared building blocks

```
Confidence  = "claimed" | "assessed"          // what they say vs what we judge
SourceTier  = "official" | "reference" | "press" | "state-media" | "think-tank" | "academic"
Status      = "draft" | "validated"
MediaType   = "speech" | "keynote" | "interview" | "news" | "scholarship" | "video" | "doc"

Source      = { id: string, title: string, url: string, tier: SourceTier,
                publisher?: string, date?: string, flagged?: boolean }   // flagged=true for state media

Claim       = { text: string, confidence: Confidence, sourceIds: string[], asOf?: string }
              // the atomic unit: a statement + how sure we are + what backs it
```

## Country object

```
{
  "iso3": "pol",
  "name": "Poland",
  "status": "draft" | "validated",
  "reviewed_by": string | null,          // officer who validated (null while draft)
  "last_reviewed": "YYYY-MM-DD" | null,   // VALIDATION age  (officer)  — do NOT drive freshness from this
  "last_refresh": "YYYY-MM-DD",           // CURRENCY: when OSINT last swept — drives the freshness chip
  "sources": Source[],                    // the source table; everything references these by id

  "snapshot": {                           // the bottom line, read first
    "bluf": Claim,                        // the bottom line: at most 35 words, assessed
    "key_facts": Claim[],                 // 3-5 headline numbers/claims (active strength, budget, posture)
    "so_what_saf": string                 // why a SAF commander should care (assessed, at most 32 words)
  },

  // The first screen (judgement, except the sourced text of changes and ahead). Required: every brief opens on it.
  "front": {
    "as_of": "YYYY-MM-DD",                // when the first screen was written; newer signals are counted from here
    "next": { "do": string,               // the one recommended next step, at most 22 words
              "why": string, "who": string,   // why now, and the SAF lead
              "line": number },           // the engagement.lines entry behind it, counted from 0 ("See the plan")
    "changes": [ Claim + { "date": "YYYY-MM-DD", "so": string } ],        // exactly 3, newest first; so = why it matters
    "ahead": [ Claim + { "when": string,  // as shown: "22 January", "Mid-2027"
                         "until": "YYYY-MM-DD",      // the item disappears after this day
                         "engage"?: true } ]         // up to 4; engage marks a chance to engage (judgement)
  },

  // §1 force structure & budget
  "force": {
    "summary": Claim,
    "active_personnel": Claim,
    "orbat": [ { "name": string, "type": "division"|"brigade"|"command"|"other",
                 "hq"?: string, "note"?: Claim, "children"?: [ ...same shape ] } ],
    "budget": {
      "year": number,
      // Each is a Claim + { figure, figure_note? }: the card shows `figure` large (at most 30 characters, e.g.
      // "PLN 198.1 billion"), `figure_note` small under it (the year and basis, e.g. "2025, SIPRI"), then `text`.
      "local": Claim,
      "usd": Claim,
      "pct_gdp": Claim,
      "trend"?: [ { "year": number, "pct_gdp"?: number, "usd_bn"?: number } ],
      "notes"?: Claim[]
    }
  },

  // §2 concept of operations
  "conops": {
    "posture": Claim,                     // e.g. territorial/forward defence
    "doctrine": Claim[],                  // key doctrinal points
    "programmes"?: Claim[]                // named programmes that express the ConOps (e.g. Eastern Shield)
  },

  // §3 capabilities + upcoming tech
  "capabilities": {
    "current": Claim[],                   // inventory highlights that matter
    "emerging": Claim[]                   // upcoming / emerging-tech acquisitions & R&D
  },

  // §4 leadership + the sourcing rail
  "leadership": [
    { "name": string, "appointment": string, "since"?: string, "bio"?: Claim,
      "media": [ { "type": MediaType, "title": string, "url": string, "date"?: string,
                   "venue"?: string, "sourceTier": SourceTier, "note"?: string } ] }
  ],
  "outlets": [ { "name": string, "url": string, "kind": "official"|"unofficial"|"mil-site", "note"?: string } ],
  "scholarship": [ { "title": string, "author"?: string, "org"?: string, "url": string,
                     "date"?: string, "takeaway"?: string, "tier": SourceTier } ],

  // §5 how the SAF can learn
  "learn_from": [
    { "domain": string,                   // e.g. "Counter-UAS / drones"
      "why": Claim,                       // why them, specifically
      "what": string,                     // what exactly SAF could take
      "confidence": Confidence } ],

  // §6-7 engagement + the trade
  "engagement": {
    "relationship": Claim,                // current state of SG-<country> relationship (honest, incl. "thin")
    "angle": string,                      // the realistic way in
    "we_want": string[],                  // what we want from them
    "we_offer": string[]                  // what we can offer
  },

  // carry-forward: OSINT auto-sweep appends here; currency header reads latest
  "signals": [ { "date": "YYYY-MM", "headline": string,
                 "short": string,                     // about five words, for Pulse on the home page
                 "event_date"?: "YYYY-MM-DD",          // the day the headline names; later than today = "coming up"
                 "event_end"?: "YYYY-MM-DD",           // last day of a multi-day event
                 "sowhat": string, "url": string,      // url: https, never state media alone
                 "publisher"?: string, "tier"?: SourceTier,
                 "auto": boolean } ]                   // true = added by the daily sweep (tools/refresh.py),
                                                       // newest first; older ones move to data/archive/<iso3>-signals.json
}
```

## Rules

- Nothing renders without a `source` behind its `Claim` (except `so_what_saf`/`angle`/`we_*`, which are
  explicitly our assessment and should be styled as assessed).
- `flagged: true` sources (state media) must be visibly flagged and never the only source for a claim.
- `last_refresh` drives freshness; `last_reviewed` is validation age — keep them separate in code and UI.
- Keep it ISO3-keyed and country-agnostic so `data/aus.json` drops in with no code change.

## v2 additions (research stages: Frame → Collect → Analyse → Present)

Readers see plain tab names: Brief (Frame), The force (Collect), Trends (Analyse), Engage (Present). Each page shows its
IREO stage as a small tag. Stage ids in links stay `brief`, `collect`, `analyse` and `present`.

All additive and optional, so a v1 file still loads. Every factual node keeps `source` + `confidence`;
fields marked *judgement* are IREO assessment and are styled as such.

```
"schema": "ireo-country/2",
"demonym": "Polish",                        // adjective for labels, e.g. "Polish counterparts"
"name_local": "Polska", "lang": "pl",        // the country's own name and language tag
"region": "Europe", "sub_region": "Central Europe",   // groups the country switcher and library
"geo": "geo/<iso3>.geo.json",              // pre-projected outline (Natural Earth, public domain) for the ORBAT map;
                                            // the geo file carries its projection and may carry a boundaries `note`
"places": [ { name, lat, lon, kind: "capital" } ],
"photos": [ { key, subject, kind: "portrait"|"equipment"|"hero"|"symbol", src: "img/<file>", file_page, author,
              license, license_url, caption, w, h } ],      // freely licensed only (CC0 / PD / CC BY / CC BY-SA)
"hero_photo": "<photo key>",
"symbols": [ { key: "<photo key>",                          // the image and its credit live in photos[]
               role: "flag"|"forces",                       // flag = national flag (header, contents, tab icon);
                                                            // forces = the armed forces' flags and emblems
               type: "flag"|"emblem", label, name, name_local?, lang?,
               part?: "<part id>" } ],                      // also shown at the top of that part, e.g. "force"
                                                            // SVG symbols must contain no script, event handlers or external links

// 1 · Frame — folded under the first screen: the situation, the talking points, then the framing (judgement)
"overview": { "as_of": "YYYY-MM-DD",
              "items": [ Claim + { headline, when } ] },   // "what's happening": 5-6 sourced points
"talking_points": { "context": string,                    // who the points are for (judgement)
                    "points": [ { kind: "open"|"ask"|"offer"|"avoid", text, why?, sourceIds? } ] },
"frame": { "question": string, "want": string[], "dont_want": string[] },

// 2 · Collect
force.orbat[].hq_geo: [lat, lon]                             // city centre, WGS84 (GeoNames)
force.orbat[].parent?: string                                // parent formation when the list is flat, e.g. "Northern Army"
force.budget.trend[]: { year, pct_gdp?, usd_bn?, estimate: bool, basis?: "NATO"|"SIPRI", note?, sourceIds }
Claim.photo?: "<photo key>"                                  // e.g. capability cards
leadership[] += { role_short?, short_name?, name_local?, born?,   // short_name: the one name a reader would use, e.g. "Khaled" for Mohamed Khaled Nordin;
                                                                 //   needed where the last word is not it (Malay, Thai, Lao, Myanmar names)
                                   // role_short: "Chief of the General Staff"
                  career: [ { years, role, start?, end?, rank?, kind? } ], careerSourceIds,   // career progression, in time order
                                   //   years: display label ("2016–2019", "2025–present"); start/end: "YYYY" or "YYYY-MM" (no end = current post);
                                   //   rank: rank held in that post; kind: command|staff|education|overseas|political|other
                  promotions?: [ { rank, date: "YYYY" | "YYYY-MM" } ],   // the rank ladder, earliest first; only dated promotions
                  gifts?: [ Claim + { idea } ],    // personalised gift ideas: assessed; sources are the interest or tie the idea rests on
                  education: Claim[],
                  positions: Claim[], social: [{platform, handle, url}],   // official accounts only
                  interests: Claim[], family: Claim|null,                  // see privacy rule below
                  hooks: Claim[],                                          // engagement hooks, assessed
                  photo?: "<photo key>", note? }        // photo only when a freely licensed file is in data/img
"partners": [ { country, iso3, types: ("alliance"|"strategic-partner"|"major-supplier"|"industrial-partner"|
               "exercise-partner"|"regional-group")[], depth: 1|2|3 /* judgement */, relation: Claim,
               agreements?: [{ name, year }] } ],
"scholars": [ { name, affiliation, country, focus[], works: [{title, url, date, publisher}], takeaway, tier } ],
"institutions": [ { name, url, kind, note, gov_linked } ],
outlets[].lang?: string                                      // e.g. "pl", "ja", "en", "ja/en"

// 3 · Analyse
"trends": {
  "personnel": [ { year, value, counts, estimate?, sourceIds } ],
  "personnel_targets": Claim[] (+ value?, year?),
  "conops": Event[], "relations": Event[],                   // Event = Claim + { date, headline }
  "supplier_mix": { window, shares: [{country, iso3, pct}], sourceIds } | null,
  "direction": { budget, personnel, conops, relations: Claim }   // direction of travel, assessed
}

// 4 · Present
engagement += {
  "sg_ties": Event[],                                        // what exists between Singapore and the country
  "venues": [ { name, kind: "pme"|"nato-body"|"exercise"|"conference", url, note,
               partner_access: "stated"|"unclear"|"NATO-only", sourceIds } ],
  "saf_units": [ { id, name, short, service, role, url, sourceIds } ],   // public roles only
  "ladder": [ { level: 0..6, label, short } ],               // engagement ladder definition
  "lines": [ { name, objective, basis: Claim, activities: [{kind, text}], level_now, level_target,
              saf_units: unitId[], counterparts[], we_offer[], horizon } ],   // judgement
  "precedents": Event[] (+ partner)                          // how the SAF engages comparable militaries
}
"gift_protocol"?: Claim                                      // the country's public-official gift rules and customs; for Myanmar, why gifts
                                                             //   are not appropriate. Shown with every leader's gift ideas
"gaps": [ { part, text } ]                                   // known research gaps, shown in the app
"review"?: [ { part, text } ]                              // officer-review flags: shown as "For officer review" at the top
                                                             // of that section (part = a section id the app renders, e.g. engage,
                                                             // trade, venues); for judgements an officer must clear before use
```


### Privacy rule for people (leaders, scholars)

Public role information only. `interests` must be self-disclosed or reported by reputable press.
`family` only as stated in an official biography, summarised (e.g. "Married, two sons"): no names of
family members, nothing about children beyond a count, no addresses, no private or unverified accounts.

**Exception (owner's decision, December 2026):** a relative who holds or held public office may be named, with the
relationship, where that relationship is part of the public record of an appointment or succession (e.g. a son who
succeeded his father as defence minister or service chief). Cite a reputable source for it, say it in the leader's
`bio` or `note`, not in `family`, and say nothing about that relative beyond the public office.
