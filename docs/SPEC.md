# Quej — Design Spec v0.2

> **Find it early. Never lose track of when it ends. Get a good day out with one tap.**
> A personal app that turns "I saw it on Instagram" into "I went, on time, on a good route."

| | |
|---|---|
| Status | Draft v0.2 · Phase 0 (Crate) built, see §15 |
| Date | 2026-12-06 |
| Scope | Single-user web app (PWA), Seoul only |
| Working name | **Quej** (the repo name; read it as a DJ's *cue*) |

---

## 0. TL;DR

Instagram saves are bookmarks with no sense of time. But almost everything you save is really a **window**. A bar is open certain hours. An exhibition ends on the 27th. A DJ set starts at 21:00 on Saturday. Ginkgo trees peak for about ten days. You only get to go while the window is open.

Quej turns every save into a window. Then it runs two schedulers over your whole saved list:

- **Season** (the next few weeks): picks which free day each time-limited thing goes on. Nothing ends without you noticing. If you miss something, it's because you decided to.
- **Set List** (one day): turns that day's options into 2–3 ready routes in seconds. It accounts for Seoul transit, opening hours, ticketed set times, golden hour, crowds and weather.

Two features feed it new things:

- **Radar** watches venues, artists and curators directly, plus official open data. You hear about things when they're *announced*, not when a post finally reaches your feed.
- **Dig** finds new things the way crate-digging does. It follows real-world connections (who played where, who curated what), and it never uses popularity to rank.

**In one sentence:** save something in one tap, stop tracking dates yourself, and press one button for a good day out.

---

## 1. What goes wrong today, and why

| What you experience | Why it happens | What Quej does |
|---|---|---|
| "I only found out after it ended." | Feeds rank by engagement. A post reaches you once it's popular, which is often late in an event's run. | **Radar** watches the source: the venue, artist or curator, plus official feeds and newsletters. Alerts fire when something is *announced* and when *tickets open*, not when it goes viral. |
| "I saved it, forgot, and it ended." | A save has no dates attached. A list of 400 saves can't tell you which 3 are about to close. | Every save gets a **window** and an end date. **Last Call** and **Chances left** show what's urgent. **Season** books it onto your free days ahead of time. |
| "Planning a day takes forever." | You're solving a routing puzzle by hand: hours, closed days, set times, transit, walking, meals, light. | **Set List** solves it in seconds. (In technical terms it's an orienteering problem with time windows, §8.3.) |
| "The details are spread across posters, captions and stories, in Korean shorthand." | The content is mostly images, with no structure. | **Capture** reads screenshots and posters with a vision model and fills in a fixed set of fields. Each field has to quote the text it came from. |
| "Everything feels algorithmic and the same." | Engagement-ranked discovery drifts toward what's already popular. | **Dig** ranks by how closely something connects to what you love in real life. It *leaves popularity out*. Every feed has an end. |

### What "organic" means here

1. **You find things through real connections, not an engagement score.** Example: the DJ from the LP bar you loved is playing a pop-up.
2. **It's finite and calm.** No infinite scroll. Radar ends with "You're caught up."
3. **It's spontaneous.** *Drift* shows what's good right where you are, right now.
4. **Your taste comes from where you actually went** (Liner notes), not from what you tapped on.

### Non-goals

- Not a social network, a review site or a ticket seller.
- No scraping of logged-in content, and never your Instagram password (§9.6).
- No push notifications to "keep you engaged."

---

## 2. Product principles

1. **Windows, not bookmarks.** The basic unit is *where × when × how much I want it*, not a link.
2. **Go to the source, not the feed.** The best time to hear about something is when it's announced.
3. **Every miss should be a choice.** Quej may tell you "you can't fit all of these." It never lets something expire quietly.
4. **The AI reads; the scheduling code decides.** Models pull facts out of posts and cite the text they came from. Ordinary deterministic code (same input, same output) computes windows, routes and schedules. The model never makes up opening hours.
5. **Every fact shows where it came from and how old it is.** Hours copied a year ago aren't the same as hours confirmed this morning. The app shows how sure it is.
6. **Plans are throwaway; what you want to visit is kept.** Re-plan as often as you like, mid-day included, without losing anything.
7. **You set the amount of surprise.** You choose how much detour and novelty a plan may include.
8. **Calm, finite, yours.** Built for one person first.
9. **Built for Seoul.** Korean maps and transit, 휴관일 (closed days), 브레이크타임 (break time), 오픈런 (queueing at opening), last trains and 미세먼지 (fine dust) are all built in.

---

## 3. A week with Quej (storyboard)

**Tue 23:40, on the subway.** You see a poster for a vinyl pop-up in Seongsu on Instagram. You share it to Quej. About six seconds later a card appears:

> **Pop-up · Seongsu-dong** · Dec 5 (Sat) – Dec 27 (Sun) · daily 11:00–20:00, last entry 19:30
> Walk-in queue, busy on weekends · **Chances left: 6** · ✓ dates from poster · ~ hours from poster

There's nothing else to do.

**Thu 19:00. One notification (the weekly "Dispatch"):**

> 2 things you saved end Sunday, and Saturday is the only day both fit (already pencilled in).
> New: a funk DJ you listen to plays a small Euljiro bar next Friday. **Tickets open tomorrow 20:00.** (reminder set)

**Sat 10:00. "Plan my day."** 11:00–24:00, from home, back home, normal pace. Three options in about 2 seconds:

- **A · Seongsu → Euljiro, "Analog Night":** the pop-up right at opening (short queue), lunch, a print exhibition, a record-store dig, a rooftop at golden hour, dinner, LP bar from 19:00.
- **B · Seochon, "Paper & Light":** a print exhibition, a hanok café, a golden-hour alley walk, a jazz bar.
- **C · Hannam/Itaewon, "Late Funk":** a record store dig, a design exhibition, dinner, a funk night.

You pick A. The pre-flight checklist shows: *"Check the LP bar's Instagram for 임시휴무 (temporary closure)? [open]"* · Weather clear · Fine dust moderate.

**Sat 14:30.** The exhibition is great and you want another hour. You tap **+60 min**. The plan's slack can't absorb all of it, so Quej moves the record store into the free gap after dinner and keeps the golden-hour rooftop where it was. Nothing else moves.

**Sun 11:00. Liner notes.** Your stops are listed, with photos matched by time and location and one-tap ratings. The DJ from last night now shows up in Dig: *"plays a monthly funk night at a Mangwon bar. Because you loved [LP bar]."*

---

## 4. System at a glance: a closed loop

The usual path is a one-way funnel that leaks at every step: see a post (late) → save → forget → find it again → check dates → check hours → open a map → juggle → often miss it. Quej turns that into a loop that improves itself:

```mermaid
flowchart LR
    C[Capture<br/>share / screenshot / poster] --> K[(Crate<br/>windows + urgency)]
    R[Radar<br/>follows + official feeds] --> K
    D[Dig<br/>credit graph] --> K
    K --> S[Season<br/>weeks: which day?]
    S --> P[Set List<br/>day: which route?]
    P --> L[Live<br/>adjust on the go]
    L --> N[Liner notes<br/>visits, photos, ratings]
    N --> T((Taste + graph))
    T --> R
    T --> D
```

| Module | What it does | Section |
|---|---|---|
| Capture | Any input → a structured place or event with evidence | §6.1 |
| Crate | Your saved list, organized by window and urgency | §6.2 |
| Season | Spreads deadline-bound items across your free days | §6.3 |
| Set List | Builds the day's route | §6.4 |
| Live | Re-plans on the go, changing as little as possible | §6.5 |
| Radar | Follows venues, artists, curators and open data | §6.6 |
| Dig | Finds new things through real-world connections | §6.7 |
| Drift | "I have 2 hours, right here" | §6.8 |
| Light | Photo-specific timing: light, crowds, seasons | §6.9 |
| Liner notes | A journal of where you went, which updates your taste | §6.10 |

---

## 5. Core concepts and data model

### 5.1 Entities

| Entity | What it is | Key fields |
|---|---|---|
| **Place** | A permanent location: LP bar, jazz club, gallery, record store, café, photo spot | names (ko/en), location, Kakao/Naver/Google place IDs, category, weekly hours + break time + last order, closed days, holiday rule, nearest station + exit, cluster, IG handle, photo metadata (which way the front faces, indoor light notes), cover charge, request policy (LP bars), seat count |
| **Happening** | Something with an end date at one or more places | type (exhibition, pop-up, gig, DJ set, listening session 음감회, festival, market, fan event, seasonal), date range, own hours *or* the venue's, closed days, sessions, booking info, price, lineup, series (for recurring events) |
| **Session** | One timed occurrence | start, doors, end, sold-out flag |
| **Agent** | Artist / DJ / curator / organizer / label / brand | handles, genres, links to happenings and places (residencies) |
| **Capture** | Raw input plus what was extracted from it | channel, URL, images, text, extraction JSON, evidence, links to resolved entities |
| **Intention** | *Your* relationship to a Place or Happening | desire (curious / want / must), moods, photo intent, companions, notes, state (§5.3), pins/overrides |
| **Window** | *Computed*: when you can actually go | per-day intervals over the next 60 days, plus confidence |
| **Booking task** | A moment you must act *before* the visit | e.g. "tickets open Fri 20:00 on [platform]", reservation release |
| **Availability** | When you're free | blocks from Google Calendar free/busy plus a default weekly template |
| **Plan / Stop / Leg** | A route through one day | stops with arrival/dwell/slack; legs with mode, duration, station exit, cost |
| **Fact** | A value, where it came from, and how old it is | (entity, field, value, source, observed_at, confidence) |
| **Visit** | A Liner-notes entry | stop, actual arrival/departure, photos, rating, notes |

### 5.2 "Everything is a window"

Quej treats very different things the same way: each is a set of time intervals at a place. That's what lets one solver plan all of them together.

| Kind | Example | Shape of the window |
|---|---|---|
| Permanent place | LP bar, record store, café | weekly hours − closed days − break time − holidays |
| Run | exhibition, pop-up | date range ∩ (its own hours or the venue's) − closed days − holiday rules |
| Session | gig, DJ set, docent tour, listening session | fixed start (and doors) with a small tolerance |
| Seasonal | cherry blossoms, ginkgo, Christmas lights, first snow | predicted date range, updated by forecasts |
| Booking task | ticket open, reservation release | a single moment to act, before the visit window |

Permanent places have no deadline. They sit in **Someday** and come back as *fillers* when a route passes nearby.

### 5.3 Intention lifecycle

```mermaid
stateDiagram-v2
    [*] --> Inbox: captured
    Inbox --> Active: confirmed
    Inbox --> Dropped: not interested
    Active --> Pencilled: Season assigns a day
    Pencilled --> Active: day changed
    Active --> Planned: in an accepted Set List
    Pencilled --> Planned
    Planned --> Visited
    Planned --> Active: skipped, windows remain
    Active --> Missed: no windows left
    Pencilled --> Missed: no windows left
    Active --> Dropped: decided to skip
    Visited --> [*]
    Missed --> [*]
    Dropped --> [*]
```

`Missed` and `Dropped` are tracked separately. Dropped is a decision; Missed is a failure of the product (§14).

The nightly sweep marks an item Missed 3 days after its last day, and never one saved in the last 3 days: something you save after it ended stays in **Just ended** long enough for you to see that it did.

### 5.4 Facts and where they came from

Any attribute that can change (hours, dates, booking status, price) is stored as **fact rows**, not a single column. When sources disagree, the resolver picks the winner in this order:

1. **You confirmed it** (e.g. "I called / checked the story")
2. **Official source, recent** (venue website, ticketing page, KOPIS, Seoul open data)
3. **A poster or caption you captured** (with an evidence quote)
4. **A third-party listing** (map service hours)
5. **Inferred** (category defaults)

Confidence falls with age: a value's confidence is `base × 0.5^(age / half_life)`. The half-life depends on the field: about 90 days for weekly hours, 7 days for "sold out." The UI marks each fact: **✓ confirmed**, **~ likely**, **? unverified**.

### 5.5 Urgency: "Chances left"

"Ends in 14 days" is misleading. What matters is **on how many of *your* free days you could actually go**:

```
chances_left(i) = number of days d in the horizon with a free block b where
                  arrive = max(open, b.start + travel_buffer) ≤ latest_entry
                  and arrive + min(min_dwell(i), close − arrive) ≤ b.end
```

A day counts once, however many free blocks it has: two free blocks on Saturday are one chance, not two. Today counts only from now plus travel time. A night that runs past midnight counts on the day it started. A set shorter than `min_dwell` (a 60-minute gig) fits a block that holds the whole set.

- An exhibition ends in 21 days, closes Mondays, and you're free only on weekend afternoons → **6 chances**. Relaxed.
- A pop-up ends in 9 days and you're only free Saturday → **1 chance**. **Last Call**.
- A 2-day birthday café (생일카페) on weekdays while you're at work → **0 chances**. Quej says so at capture time ("You can't make this unless you free up Thu evening"), so you can decide right away.

Urgency tiers: `0` impossible · `1` last call · `2–3` soon · `4+` relaxed. Season and Set List both use urgency in their scoring (§8.3, §8.4).

---

## 6. Modules

### 6.1 Capture

**Goal:** any input becomes a structured place or event in under 10 seconds, with at most one question.

#### Ways to capture

| Channel | Platform | Notes |
|---|---|---|
| Share sheet → installed PWA (Web Share Target) | Android | Receives URL, text and images directly |
| Share sheet → **iOS Shortcut** | iOS | Safari doesn't support Web Share Target. The Shortcut posts the URL and screenshots to the API with a personal token. |
| Paste / drag-drop / multi-screenshot upload | All | For carousels: drop all the slides at once |
| Camera | All | Street posters, flyers at record stores |
| Personal inbound email address | All | Forward newsletters and ticket confirmations; subscribe venue newsletters to it (feeds Radar) |
| Instagram data export import | One-off | "Backlog rescue", see below |
| KakaoTalk channel / Telegram bot | Later | Share from Instagram into a chat |

**About Instagram links:** a link alone carries little data. Post pages need a login, and Meta stopped returning `thumbnail_url` and `author_name` from Instagram oEmbed on Nov 3, 2025. So the capture UI asks for **screenshots** of the slides that have the details (poster, caption, last slide), and uses the link only as a pointer back to the post. The same applies to **X**, where K-pop fan events (birthday cafés 생일카페, album pop-ups, listening sessions 음감회) are mostly announced.

Map links (Kakao/Naver place URLs) and ticketing links are parsed directly. They give exact IDs, so no guessing is needed.

#### Processing pipeline

```mermaid
sequenceDiagram
    participant U as You (share sheet)
    participant A as Quej API
    participant X as Extractor (Claude, vision)
    participant G as Geo (Kakao / Naver)
    participant W as Window engine
    U->>A: POST /captures (url, text, images)
    A-->>U: 202 + placeholder card
    A->>X: images + text + schema
    X-->>A: fields + evidence quotes + confidence
    A->>G: resolve venue (keyword, address, handle)
    G-->>A: candidates
    A->>W: compute windows + chances left
    W-->>U: push: card complete (or one question)
```

1. **Ingest:** store the raw images and text. Return a placeholder card right away.
2. **Pre-fetch:** read public page metadata where it's available. Parse map and ticketing deep links.
3. **Extract:** a vision model fills a strict JSON schema (below). **Every non-null field must quote the text it came from.** A field with no quote becomes `null`, never a guess.
4. **Normalize Korean dates and hours** (deterministic code, §7):
   - `12.5(토) – 12.27(일)` → dates. If the year is missing, the weekday pins it.
   - `~12/27` (open-ended start) → runs until Dec 27.
   - `매주 월요일 휴관` → closed Mondays.
   - `브레이크타임 15:00–17:00` → break time.
   - `라스트오더` → last order.
   - `입장 마감 19:30` → last entry 19:30.
   - `사전예약` / `현장대기` / `선착순` → reservation required / walk-in queue / first come, first served.
   - Times past midnight such as `01:00` are stored as `25:00` on the same business day.
5. **Resolve the venue:** search Kakao Local (keyword + address). Use Naver local search as a second opinion. Score candidates (§8.6). Accept automatically if the top match clearly wins; otherwise ask **one** question ("Which branch: Seongsu or Hannam?").
6. **Deduplicate:** the same event captured twice (title + venue + overlapping dates) is merged. Both captures are kept as evidence.
7. **Enrich:** add hours from official sources, nearest station and exit, neighborhood cluster, and category defaults (typical dwell time, queue risk).
8. **Compute** windows, chances left and booking tasks. If the Season plan changes, Season recomputes.

#### Extraction schema (example output)

```json
{
  "kind": "happening",
  "happening_type": "popup",
  "title": { "ko": "…바이닐 팝업", "en": null },
  "venue": {
    "name": "…",
    "address_hint": "서울 성동구 연무장길 …",
    "ig_handle": "@…",
    "neighborhood_hint": "성수"
  },
  "date_range": { "start": "2026-12-05", "end": "2026-12-27", "year_inferred": true },
  "hours": [{ "days": ["mon","tue","wed","thu","fri","sat","sun"], "open": "11:00", "close": "20:00", "last_entry": "19:30" }],
  "closed_days": [],
  "sessions": [],
  "booking": { "mode": "walk_in_queue", "platform": "waitlist app", "url": null, "opens_at": null },
  "price": { "amount": 0, "currency": "KRW", "note": "무료 입장" },
  "lineup": [],
  "tags": ["vinyl", "fashion", "popup"],
  "evidence": [
    { "field": "date_range", "quote": "12.5(토) – 12.27(일)", "asset": "image_1" },
    { "field": "hours", "quote": "11:00 – 20:00 (입장 마감 19:30)", "asset": "image_1" },
    { "field": "price", "quote": "무료 입장", "asset": "caption" }
  ],
  "confidence": { "date_range": 0.96, "hours": 0.9, "venue": 0.7 }
}
```

**Checks after extraction:**
- The written weekday matches the date. `12.5(토)` is a Saturday in 2026.
- `end ≥ start`.
- Hours look sane.
- A happening with no dates is flagged *dates unknown*. It stays useful, but its windows are marked `?` and Quej suggests checking the source before going.

**Targets:**
- Placeholder card shown in under 1 s; finished card in a median of ≤ 8 s.
- At least 80% of captures need no question.
- Date fields at least 97% correct on an evaluation set (§9.5).

#### Backlog rescue: your Instagram saves

Instagram's "Download your information" export includes your saved posts. They come only as links, timestamps and account names; the post content isn't included. Quej can't read the old posts. But **your saves still show *who* you care about**, even when the specific post is out of date:

1. Group the saves by account, then match each account to a venue, artist, curator or brand. For example: "Your 412 saves come from 138 accounts: 61 venues, 22 artists, 9 curators."
2. Offer to **follow** them in Radar in bulk. Old saves become a list of sources to watch.
3. Check the upstream sources (§6.6) for each venue's current and upcoming events.
4. Offer a fast **swipe triage** for the rest: open the post, screenshot it if it's still relevant, or swipe it away.

Bulk extraction runs as a batch job at lower cost (§9.4).

---

### 6.2 Crate (your saved list)

Four views of the same list:

- **Last Call:** sorted by chances left, then by how much you want it. This is the default view.
- **Window Ribbon** (the app's signature view): a 5-week timeline with one bar per item and your free blocks shaded. You can see clashes, gaps and closing dates at a glance.
- **Map:** grouped by neighborhood, with an "open at [time]" filter.
- **Someday:** permanent places with no urgency.

```
WINDOW RIBBON              Dec ▸  Sa5 Su6 · · · · Sa12 Su13 · · · · Sa19 Su20 · · · · Sa26 Su27
you're free                       ███ ███ ░ ░ ░ ░  ███  ███  ░ ░ ░ ░  ███  ███  ░ ░ ░ ░  ███  ███
● vinyl pop-up · Seongsu   [6]    ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┫ 27
● print exhibition · Seochon [4]  ━━━━━━━━━ ✕mon ━━━━━━━━━ ✕mon ━━━━━━━━━━━━┫ 20
◆ funk night · Euljiro            ·   ·   ·   ·   ·   ·   ·  ◆Fr18 21:00   (tix open Dec 11 20:00 ⏰)
❄ holiday light façade · Myeong-dong  ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━▶ (seasonal, to Jan)
```

**Triage controls:** desire (curious / want / must), mood tags (chill, loud, solo, date, rainy day), photo intent, companions. Swiping to drop something logs it as a *decided* miss.

---

### 6.3 Season (the next few weeks)

**Input:**
- Your availability: Google Calendar free/busy plus a default template, e.g. weekdays 19:00–24:00 and weekends 11:00–24:00.
- Active intentions and their windows.
- Booking tasks.

**Output:**
- Days **pencilled in** for deadline-bound items (soft and editable).
- Booking reminders.
- An honest **"can't fit"** list ("these 3 won't happen unless you free up Thursday evening").

**How it works:** a small integer optimization program (§8.4). It recomputes nightly and whenever anything changes. It prefers to group items in the same neighborhood onto the same day.

**Notifications** (intentionally few):

| When | What |
|---|---|
| Weekly, Thu 19:00 | **Dispatch:** this weekend's windows, new Radar finds (≤ 7 items), anything pencilled in |
| Something is down to 1 chance and not yet pencilled in | One alert |
| Tickets open in 24 h, and again 5 min before | Booking-task reminders |
| Morning of a planned day | Pre-flight check (§6.4) |
| 23:00–09:00 | Quiet hours: nothing is sent |

---

### 6.4 Set List (the day planner)

**Inputs** (all have defaults, so "Plan my day" is one tap):

| Input | Default |
|---|---|
| Date and time span | Today, now → 24:00 |
| Start / end location | Home / home (or "wherever I end up") |
| Pace | Normal (chill ≈ 3–4 stops, normal ≈ 5–6, marathon ≈ 7–9) |
| Must-include pins | Pencilled-in items for the day |
| Travel modes | Subway, bus and walking. Taxi allowed after 22:00, up to a budget. |
| Meals | Lunch and dinner slots if the span covers them |
| Theme weighting (optional) | Music / art / photo walk / balanced |
| Novelty budget | 1 wildcard stop from Dig |

**Hard constraints:** opening windows, session start times, last entry, closed days, booking required but not booked (left out, with a "book now?" prompt), the end deadline, and last train or taxi budget.

**Soft preferences:**
- Golden or blue hour for stops you marked for photos.
- Avoid crowd peaks at hotspots.
- Indoor stops when it rains or fine dust is bad.
- Meals at mealtimes, and not during a restaurant's break time.
- Limit long walks, with extra cost for hilly areas (Haebangchon, Bukchon).
- Variety: no four cafés in a row.
- Leave some slack.

**Output:** 2–3 **genuinely different** plans (different neighborhoods or themes). Each has a short name and a "why" chip on every stop.

```
A · "Analog Night"  Seongsu → Euljiro       11:00–22:15 · 5 stops + 2 meals · ~60 min transit · 3.4 km walk
──────────────────────────────────────────────────────────────────────────────────────────────
10:52  🚇  Seongsu Stn (Line 2) exit 3 · 6 min walk
11:00  ● Vinyl pop-up                    50m   [arrive at opening: short queue] [ends Dec 27]
11:55  ◌ Lunch near Yeonmujang-gil        60m   [before break time 15:00]
13:00  🚇  Seongsu → Euljiro 3-ga · 17 min · exit 10
13:25  ● Print exhibition                 75m   [closed Mon · ends Dec 20 · 4 chances left]
14:45  ● Record store, Jongno 3-ga        45m   [Dig: its owner DJs at tonight's LP bar]
15:30  ··· slack 55m
16:30  ◎ Rooftop, Euljiro                 30m   [golden hour 16:35–17:15 · faces west]
17:10  ◌ Dinner (Euljiro)                 70m
18:20  ··· slack 40m
19:00  ● LP bar (jazz/funk, requests OK)  2h30  [opens 19:00 · 12 seats: arrive early]
21:40  🚇  Euljiro 3-ga → home · 34 min        [last train 23:52 ✓]

  ✓ 4 facts confirmed · ~ 2 likely · ? 1 unverified (LP bar holiday hours)   [Pre-flight ▸]
```

**Pre-flight** (morning of, or on accept):
- Re-check weather, fine dust and crowd forecasts.
- Re-check volatile facts.
- Show a one-tap checklist: open each small venue's Instagram profile to look for **임시휴무** (temporary closure) posts or stories. These are common in Seoul and invisible to any API.
- Remind you of reservations.
- Re-solve if something changed.

**Export:** each leg deep-links into KakaoMap or Naver Map for turn-by-turn directions. You can also add the plan to Google Calendar, or share it as an image (a "set list" poster card).

---

### 6.5 Live mode

- A **Now / Next** card with the leg to the next stop, station exit, and time left before the next window closes.
- One-tap actions: **+15 / +30 / +60 min**, **skip**, **add something nearby**, **end early**.
- With location sharing on (opt-in), Quej notices when you're running behind and offers a re-plan. It doesn't re-plan on its own.
- **Re-planning changes as little as possible.** The solver keeps what's already settled and only rearranges what it has to (§8.3).
- **Last-train guard:** a warning 30 minutes before you'd miss the last train home, with the taxi estimate.

---

### 6.6 Radar (hearing about things early)

**Follow entities, not posts.** You follow venues, artists, DJs, curators, labels and galleries. Radar collects their new events from sources you're allowed to access:

| Source | Covers | How |
|---|---|---|
| **KOPIS** (Korea's performing arts database) Open API | Concerts and performances reported to KOPIS (popular music, jazz, musicals…) | Daily poll by genre, venue and date |
| **Seoul Open Data** cultural events (서울시 문화행사 정보) | Public exhibitions, performances, festivals | Daily poll |
| **Korea Tourism Organization TourAPI** | Festivals and seasonal events | Weekly poll |
| Venue and gallery websites | Programming pages | Change detection + LLM extraction, only where site terms allow |
| **Inbound email** | Newsletters from venues, labels, galleries, ticketing | Same extraction pipeline as Capture |
| Ticketing platforms | Ticket-open dates and sold-out status | Official feeds or partner APIs where available; otherwise link-out plus manual capture |
| Your captures | Everything you share in | Each capture also updates the graph (§6.7) |

- **Alerts are tied to announcements.** You get "New: [artist] at [venue], Dec 18. Tickets open Dec 11 20:00." Booking tasks are created automatically.
- **Lead time is measured.** For each event, Quej compares when Radar first saw it with when you captured it from Instagram. The goal is for Quej to see it first (§14).
- **The feed is finite.** Feedback options are 👍, "not my scene," and "**already knew**." The last one tells Quej it was late.

---

### 6.7 Dig (discovery through real connections)

A **graph** links Places, Happenings and Agents, with edges such as `performed_at`, `resident_dj_of`, `curated`, `released_on`, `part_of_series`, `same_owner` and `collab_with`. The edges come from captures (lineups, "curated by," "with"), KOPIS cast lists, venue programming pages and newsletters. You can also add them by hand.

Ranking is explained in §8.5. In short, a candidate scores higher when it's close in the graph to things you loved, matches your taste, is new to you, fits your free time, and was announced recently. **Popularity is not used.** It's stored only to predict queues and sell-outs.

Every suggestion explains itself:

> *Because you loved* **[LP bar]** → **[DJ]** spins there monthly → **[DJ]** is doing an all-vinyl funk set at **[pop-up]** on Saturday.

About 1 in 7 results is a labeled **wildcard**: 2–3 steps away in the graph, or a neighboring genre.

**Optional listening data:** connect Spotify (your top and followed artists) and/or Last.fm (your listening history and similar artists). These seed your taste for music events. Note: some Spotify endpoints, such as related artists and recommendations, are no longer available to new apps (since 2024). Quej uses its own graph and Last.fm for "similar" instead.

---

### 6.8 Drift (right now, right here)

"I have 2 hours around Hapjeong." Drift shows items from your Crate and Radar that are **open now, walkable, and fit the time**. It favors things with few chances left and lets you set a detour budget. It then builds a walking loop that ends somewhere convenient for your next plan or the subway home.

---

### 6.9 Light (the photo layer)

For any stop you marked for photos:

- **Golden hour and blue hour** for that date, computed on-device from sun position. In Seoul in mid-December, sunset is around 17:15.
- **Which way the front faces** (you set it, or it's estimated from map geometry). West-facing fronts score higher near sunset; east-facing ones in the morning.
- **Crowd forecast** from Seoul's real-time city data. It covers about 120 major hotspots with current congestion plus a 12-hour forecast, refreshed about every 5 minutes. Elsewhere, Quej uses heuristics by category, weekday and hour.
- **Weather and air:** cloud cover and rain from the Korea Meteorological Administration short-term forecast. PM2.5 from AirKorea. Hazy days push outdoor photo stops down the list.
- **Seasonal windows** (§5.2): cherry blossoms, ginkgo, autumn leaves, snow, holiday lights, treated like events with predicted date ranges.
- **Rainy-day list:** places that look good wet (reflections, neon, hanok eaves) get a boost when it rains.
- **Shot list:** for each plan, a short list of "what to shoot, and when."

---

### 6.10 Liner notes (journal and taste)

- After an outing: your stops, with your photos matched to each stop by EXIF time and location (only from photos you upload), plus a one-tap rating and a note.
- **Actual time spent** at each stop replaces the category defaults for how long you'll stay at similar places.
- Ratings drive taste. Places you went and loved count more than saves, and saves count more than listening data.
- Year-end **"Your Seoul, 2026"**: a recap of venues, neighborhoods, genres and the best light you caught.
- Export: Markdown, a photo contact-sheet image, or JSON.

---

## 7. Seoul knowledge built in

| Situation | How Quej handles it |
|---|---|
| Museums and galleries close on Mondays; some close the next weekday when a Monday is a public holiday | `closed_days` + `holiday_rule` (`closed_on_holiday`, `open_on_holiday_close_next_weekday`, …). Holidays come from the Korea Astronomy and Space Science Institute (KASI) holiday API on data.go.kr. |
| Seollal and Chuseok, when many small places close | Low confidence on those dates unless confirmed; an automatic pre-flight prompt |
| Break time (브레이크타임), usually 15:00–17:00 | Removed from the window; meals are never scheduled into it |
| Last order (라스트오더) and last entry (입장 마감) | The latest start becomes `min(last_entry, close − min_dwell)` |
| Pop-up queues and 오픈런 (queueing before opening) | A queue-risk model: busy on weekends, in the opening week and in the final week. The planner suggests arriving at opening. Online waitlist apps are recorded as the booking mode. |
| 임시휴무 (temporary closures) posted only in Instagram stories | The pre-flight checklist opens the profile directly. You can mark "confirmed open." |
| Station exits | Each leg names the exit (`exit 3`). Each place stores its best exit. |
| Hilly neighborhoods (Haebangchon, Bukchon, Huam-dong) | A slope factor on walking time for the cluster |
| Last trains and late-night taxi surcharge | A last-train guard. Taxi estimates include the late-night surcharge. |
| Rainy season (장마, late June–July), deep cold, fine dust | Weather and air-quality preferences in the planner |
| Short-lived K-pop fan events (birthday cafés, cup-sleeve events, album pop-ups), mostly announced on X | X screenshots and links supported in Capture. Typically 1–3 days, so they're always marked urgent. |
| LP bar specifics | Request policy (신청곡), genre focus, cover or drink minimum, seat count (small bars fill up), and listening-focused rules (감상 위주) |
| Two address systems (road-name vs. lot-number) | Both are stored. Matching accepts either. |
| Neighborhood clusters | Seed list: Seongsu, Euljiro / Jongno 3-ga, Ikseon, Seochon / Samcheong / Bukchon, Hannam / Itaewon / Haebangchon, Yeonnam / Mangwon / Hapjeong, Mullae, Dosan / Apgujeong, Huam. Clusters are polygons you can edit. |

---

## 8. Algorithms

### 8.1 Window computation

```python
def windows(item, start: date, end: date) -> list[DayWindow]:
    out = []
    for day in daterange(start, end):
        if item.happening and not item.happening.runs_on(day):
            continue
        rules = item.happening.rules if item.happening and item.happening.has_own_hours else item.place.rules
        if rules.closed_on(day, holidays):            # weekday closures + holiday rules + exceptions
            continue
        if item.happening and item.happening.sessions:
            intervals = [s.as_interval() for s in item.happening.sessions_on(day)]
        else:
            intervals = rules.hours_on(day) - rules.break_times_on(day)
            intervals = [iv.with_latest_start(min(iv.last_entry, iv.close - item.min_dwell))
                         for iv in intervals]
        if intervals:
            out.append(DayWindow(day, intervals, confidence=min_fact_confidence(item, day)))
    return out
```

Results are saved for the next 60 days and recomputed whenever a fact changes. Property-based tests (tests that check rules over many generated inputs) cover holiday edge cases, hours past midnight (`25:00`), and runs that cross into a new year.

### 8.2 Chances left

```
blocks       = availability_blocks(horizon = 60d)
chances(i)   = |{ day(b) : b ∈ blocks, fits(windows(i), b, min_dwell(i), travel = 30min) }|   -- §5.5
urgency(i)   = 1.0 if chances==1 else 0.6 if chances<=3 else 0.2 if chances<=6 else 0.05
```

A block on a day already full of pencilled-in items counts as **½**, so urgency is honest about competing plans.

### 8.3 Set List: the day route

**Formulation.** This is a prize-collecting orienteering problem with multiple time windows and travel times that depend on the time of day. In plain terms: pick a subset of stops and an order that collects the most value before a deadline, respecting when each place is open.

For candidate stop `i` with dwell `dᵢ`, allowed start intervals `TWᵢ`, and visit start time `sᵢ`:

```
maximize   Σᵢ yᵢ · vᵢ · fᵢ(sᵢ)
         − λ_t · total_travel_min − λ_w · walk_over_cap − λ_$ · taxi_cost
         + diversity_bonus
where      vᵢ = desire_wᵢ · (1 + κ · urgencyᵢ) · mood_fitᵢ · weather_fitᵢ
           fᵢ(s) = time-of-day fit (golden hour, crowd forecast, meal timing, queue risk)
subject to sᵢ ∈ TWᵢ;  s_j ≥ sᵢ + dᵢ + t_ij(sᵢ + dᵢ) if j follows i;
           start ≥ T0 at origin;  arrive at end ≤ T1;  pins ⇒ yᵢ = 1;
           category caps;  last train / taxi budget
```

**Solver:** OR-Tools routing with one vehicle and a time dimension.
- Each stop gets its window via `CumulVar(i).SetRange(…)` plus `RemoveInterval(…)` to cut out closed gaps, so a stop can have several open intervals in a day.
- An optional stop is a *disjunction* (a stop the solver may skip). The penalty for skipping it is `round(vᵢ · 100)`.
- **Time-of-day value via node cloning:** stop *X* becomes "*X* @ golden hour" (narrow window, high value) and "*X* @ any time" (wide window, base value), in a disjunction so at most one is visited. This captures `fᵢ(s)` without a non-linear objective.
- **Travel times that depend on departure time:** solve with off-peak estimates, recompute each used leg for its actual departure-time bucket, and solve again. Two rounds are enough in practice.
- Typical size is 10–40 candidates. Time limit is 1.5 s per plan.

**Estimate wide, confirm narrow** (keeps API use low):
- *Travel-time table (all pairs):* estimated locally.
  - Walking: straight-line distance × 1.3 detour factor at 4.3 km/h, times the cluster's slope factor.
  - Subway: shortest path on a local station graph (inter-station times + transfer penalties) plus walking to and from stations.
  - Taxi: road-distance heuristics.
- *Chosen legs only* (6–12 per plan) are confirmed with real routing APIs: ODsay for transit, TMAP pedestrian routing for walking, Kakao Mobility for car ETA and taxi fare. If a confirmed time is far from the estimate, the plan is solved again.
- Confirmed legs are cached by (origin H3 cell, destination H3 cell, weekday-hour bucket) for 7 days. H3 is a hexagonal grid; resolution 9 cells are about 0.1 km².

**Alternatives:** plan B is solved with plan A's main cluster penalized; plan C with different theme weights. A plan is thrown out if it shares more than 60% of its stops (Jaccard similarity) with one already kept. Names and "why" chips are written by a fast LLM call from the solver's own output; the model never changes the route.

**Re-planning in Live mode** adds a stability term:
`− ρ · (number of stops removed or reordered compared with the current plan)`.
Stops you've already visited are fixed, and the origin becomes your current location and time.

**Dwell times:** category defaults (pop-up 40 min + queue, gallery 60, LP bar 90+, record store 45, photo spot 20, café 50, meal 60–75), replaced over time by your actual times from Liner notes.

### 8.4 Season: assigning items to days

The decision variables are `x_{i,d} ∈ {0,1}` (item `i` goes on day `d`), defined only for pairs where `windows(i)` and your availability on `d` overlap. `z_{k,d}` marks that cluster `k` is used on day `d`.

```
maximize   Σ w_{i,d} · x_{i,d}  −  α · Σ z_{k,d}  −  β · Σ_{i expiring in horizon} wᵢ · (1 − Σ_d x_{i,d})
subject to Σ_d x_{i,d} ≤ 1
           Σᵢ (dwellᵢ + travel_est) · x_{i,d} ≤ 0.7 · free_minutes_d     (leave slack)
           x_{i,d} ≤ z_{cluster(i),d};   Σ_k z_{k,d} ≤ 3
           fixed-time sessions on the same day must not overlap
           pinned items stay where you pinned them
w_{i,d} = desire_wᵢ · (1 + κ · urgencyᵢ) · day_fit_{i,d}   (forecast weather for outdoor/photo items)
```

Solved with CP-SAT, typically ≤ 200 items × ≤ 28 days in under a second. Items that stay unassigned but expire inside the horizon form the **"can't fit"** list.

### 8.5 Dig ranking

```
score(h) = taste(h) · adjacency(h) · novelty(h) · feasibility(h) · freshness(h)

taste        cosine(embedding(h.tags, h.genres, h.medium), taste_vector)
             taste_vector = weighted mean of: loved visits (3.0) > visits (1.5) > saves (1.0) > listening data (0.7)
adjacency    max over paths p from your anchors (loved venues/artists) to h, up to 3 hops,
             of Π edge_weight · 0.5^(hops − 1)
novelty      1.0 for a venue/artist new to you · 0.6 familiar · 0 if already seen or dismissed
feasibility  1 if h has a window during your free time in the horizon, else 0.2 (shown muted)
freshness    exp(−days_since_announced / 14)
```

**There is deliberately no popularity term.** Follower counts and likes feed only `queue_risk` and `sellout_risk`.

Embeddings come from a multilingual (Korean + English) open-source embedding model, stored in pgvector. 1 in 7 slots is a labeled wildcard, sampled from 2–3 hops away or a neighboring genre.

### 8.6 Matching a capture to a real venue

```
match = 0.45 · name_sim + 0.25 · address_match + 0.15 · handle_match + 0.10 · category_match + 0.05 · neighborhood_match
name_sim: max(jamo-level similarity, transliteration similarity across ko/en names)
auto-accept if top ≥ 0.80 and (top − second) ≥ 0.15; otherwise ask one question with the top 3
```

Jamo-level matching splits each Hangul syllable into its letters (jamo) before comparing. That makes small spelling differences and spacing variants match (`성수 바이닐` vs `성수바이닐`).

---

## 9. Architecture

### 9.1 Components

```mermaid
flowchart TB
    PWA[React PWA, served by the core API<br/>web push, offline shell]
    SC[iOS Shortcut]
    API[Core API<br/>Python / FastAPI]
    Q[[Postgres-backed job queue]]
    ING[Capture pipeline]
    RAD[Radar pollers]
    SEA[Season scheduler<br/>CP-SAT]
    SET[Set List solver<br/>OR-Tools routing]
    DB[(Postgres + PostGIS + pgvector)]
    OBJ[(Object storage<br/>screenshots, photos)]
    LLM{{Claude API}}
    GEO{{Kakao / Naver / ODsay / TMAP}}
    OPEN{{KOPIS / Seoul Open Data / KMA / AirKorea / KASI}}
    PWA --> API
    SC --> API
    API --> DB
    API --> Q
    API --> SET
    Q --> ING
    Q --> RAD
    Q --> SEA
    ING --> LLM
    ING --> GEO
    ING --> OBJ
    RAD --> OPEN
    RAD --> LLM
    SET --> GEO
    ING --> DB
    RAD --> DB
    SEA --> DB
```

### 9.2 Technology choices

| Layer | Choice | Why |
|---|---|---|
| Client | **React + Vite (TypeScript) PWA**, built to static files and served by the core service | One origin, so session cookies and CSRF stay simple and there is no Node server to run. Server rendering buys nothing for a single signed-in user, and the iPhone has no Web Share Target anyway. Installable; Web Push (iOS 16.4+ for home-screen apps) |
| Map display | Kakao Maps JS SDK | Best Korean place and road data; deep links into KakaoMap / Naver Map for navigation |
| Core service | **Python + FastAPI** | OR-Tools and CP-SAT are first-class in Python; good libraries for date parsing and geo |
| Database | **Postgres + PostGIS + pgvector** | One store for relational data, geo queries and embeddings |
| Jobs | Postgres-backed queue: Phase 0 claims rows with `FOR UPDATE SKIP LOCKED` in an in-process worker; move to Procrastinate when Radar adds scheduled polling | One less piece of infrastructure |
| Storage | Phase 0: a local volume (images re-encoded to JPEG, metadata stripped). Later S3-compatible (R2 / Supabase Storage) | Screenshots and photos |
| Hosting | Any single region near Seoul (e.g. a Tokyo or Seoul region) | Lower latency to the Korean APIs |
| Auth | Single user. Phase 0: password (Argon2id) with server-side sessions and a capture-only API key for the Shortcut. Passkeys next | No social login needed |

### 9.3 Scheduled jobs

| Job | Frequency |
|---|---|
| Radar: KOPIS, Seoul cultural events | Daily 06:00 |
| Radar: TourAPI | Weekly |
| Radar: website change checks | Daily, staggered |
| Window and chances-left recompute | Nightly, and on any fact change |
| Season solve | Nightly, and on any intention or availability change |
| Pre-flight for planned days | 08:30 on the day |
| Dispatch digest | Thu 19:00 |
| Expire / mark Missed | Nightly |

### 9.4 How the LLM is used

**The LLM reads; the solver decides.** The model is never asked for a fact it can't quote from the input, and never computes a schedule.

| Use | Model setup | Notes |
|---|---|---|
| Capture extraction (vision → JSON) | `claude-opus-5-5`, structured outputs (`output_config.format` with the §6.1 schema), effort tuned on the evaluation set | System prompt + schema are stable, so **prompt caching** applies. Turn on server-side refusal fallbacks. |
| Backlog rescue / bulk re-extraction | Same, via the **Message Batches API** | Asynchronous, about 50% of the normal price |
| Website / newsletter change extraction | Same schema | Text-only, usually cheap |
| Ambiguous venue choice | Short call with the evidence + top-3 candidates | Only when the §8.6 score is unclear |
| Plan names and "why" chips | Short call from the solver output | Purely presentation |

**Cost estimate:** a capture with 3 screenshots is roughly 6–8k input tokens (images ≈ 1.5–2k tokens each, with the cached system prompt billed at the cache rate) plus about 1k output tokens. That's on the order of **$0.03–0.05 per capture** at list prices, so a few dollars a month for heavy personal use. Verify against current pricing.

### 9.5 Quality and tests

- **Extraction evaluation set:** 100+ real posters and screenshots you've captured, labeled by hand. Measure per-field accuracy, especially dates and hours, and check it before any prompt or model change.
- **Window engine:** property-based tests (holidays, hours past midnight, crossing into a new year, exceptions).
- **Solvers:** made-up Seoul scenarios with known best answers, plus speed checks (Set List ≤ 2 s at p95, Season ≤ 1 s).
- **Replay tests:** run past days' inputs through the solver again to catch regressions.

### 9.6 Privacy, terms of service and safety

- Never store or ask for your Instagram, X or ticketing passwords. No automated access to logged-in pages.
- Instagram and X content arrives only as **what you share yourself** (screenshots, text, links) or **your own data export**.
- Websites are checked only where their terms allow. Otherwise Quej links out and you capture manually.
- Location is used only in Live mode, opt-in, and never stored beyond the visit record you keep.
- All data belongs to you and can be exported (JSON) or deleted.

---

## 10. Data model (SQL sketch)

```sql
create table place (
  id uuid primary key,
  name_ko text, name_en text,
  geom geography(point) not null,
  kakao_id text, naver_id text, google_id text,
  category text not null,            -- lp_bar, jazz_club, gallery, record_store, cafe, photo_spot, ...
  cluster_id uuid references cluster(id),
  station text, station_exit text,
  ig_handle text,
  attrs jsonb default '{}'           -- facade_bearing, seat_count, request_policy, cover, ...
);

create table happening (
  id uuid primary key,
  type text not null,                -- exhibition, popup, gig, dj_set, listening_session, festival, fan_event, seasonal
  title_ko text, title_en text,
  starts_on date, ends_on date,      -- null = unknown (flagged)
  own_hours boolean default false,
  series_id uuid,
  attrs jsonb default '{}'           -- price, booking {mode, platform, url, opens_at}, tags
);
create table happening_place (happening_id uuid, place_id uuid, primary key (happening_id, place_id));

create table session (
  id uuid primary key, happening_id uuid references happening(id),
  starts_at timestamptz not null, doors_at timestamptz, ends_at timestamptz, sold_out boolean
);

create table agent (id uuid primary key, kind text, name text, handles jsonb, genres text[]);
create table edge  (src uuid, dst uuid, kind text, weight real default 1, source text, primary key (src, dst, kind));

create table hours_rule (            -- applies to a place or a happening with own hours
  id uuid primary key, owner_id uuid not null,
  dow int[], open_min int, close_min int,      -- minutes from 00:00; close may exceed 1440 for past-midnight
  last_entry_min int, break_start_min int, break_end_min int,
  valid_from date, valid_to date
);
create table closure_rule (owner_id uuid, kind text, value jsonb);  -- weekly dow, holiday policy, specific dates

create table fact (
  id bigserial primary key, entity_id uuid, field text, value jsonb,
  source text, source_ref text, observed_at timestamptz, confidence real
);

create table capture (
  id uuid primary key, channel text, url text, text text,
  assets text[], extraction jsonb, status text, created_at timestamptz default now()
);

create table intention (
  id uuid primary key,
  place_id uuid, happening_id uuid,
  desire smallint check (desire between 1 and 3),
  moods text[], photo_intent boolean, notes text,
  state text not null default 'inbox',  -- inbox, active, pencilled, planned, visited, missed, dropped
  pencilled_on date, pinned boolean default false,
  capture_ids uuid[]
);

create table window_cache (intention_id uuid, day date, intervals int4range[], confidence real,
                           primary key (intention_id, day));

create table availability (id uuid primary key, starts_at timestamptz, ends_at timestamptz, source text);
create table booking_task (id uuid primary key, intention_id uuid, opens_at timestamptz, url text, done boolean);

create table plan (id uuid primary key, day date, variant char(1), name text, state text, score jsonb, created_at timestamptz);
create table plan_stop (plan_id uuid, seq int, intention_id uuid, arrive_at timestamptz, depart_at timestamptz, why text[]);
create table plan_leg (plan_id uuid, seq int, mode text, minutes int, cost_krw int, detail jsonb);

create table follow (agent_or_place_id uuid primary key, since timestamptz);
create table feedback (item_id uuid, kind text, at timestamptz);          -- up, not_my_scene, already_knew
create table visit (id uuid primary key, intention_id uuid, arrived_at timestamptz, left_at timestamptz,
                    rating smallint, note text, photo_keys text[]);
```

---

## 11. API surface (core service)

| Method & path | Purpose |
|---|---|
| `POST /captures` | Multipart: `url`, `text`, `images[]`, `channel`. Returns `202` + placeholder card. |
| `GET /captures/{id}` | Status, extraction, resolved entities, pending question |
| `POST /captures/{id}/answer` | Answer the one question |
| `POST /imports/instagram` | Upload the data export file → backlog rescue job |
| `GET /crate?view=last_call\|ribbon\|map\|someday` | Crate views |
| `PATCH /intentions/{id}` | Desire, moods, state, pin, notes |
| `POST /facts` | Confirm or correct a fact ("confirmed open today") |
| `GET /season?from=&to=` | Pencilled-in days, can't-fit list, booking tasks |
| `POST /plans` | `{date, span, start, end, pace, theme, novelty}` → 2–3 options |
| `POST /plans/{id}/accept` | Lock in a plan, schedule pre-flight |
| `POST /plans/{id}/replan` | `{event: late\|skip\|extend\|add, minutes?, location?}` |
| `GET /drift?lat=&lng=&minutes=` | Drift suggestions + walking loop |
| `GET /radar` | Finite feed since your last visit |
| `POST /follows` · `DELETE /follows/{id}` | Follow or unfollow venues and agents |
| `POST /feedback` | 👍 / not my scene / already knew |
| `POST /visits` | Liner-notes entry + photo upload |

---

## 12. UX and visual direction

**Navigation:** five tabs plus a capture button on every screen.

| Tab | Contents |
|---|---|
| **Today** | Now/Next during a plan; otherwise "this weekend" + Last Call top 3 |
| **Crate** | Last Call · Ribbon · Map · Someday |
| **Plan** | Plan builder → 3 options → set list |
| **Radar** | New from follows · Dig · wildcards (finite) |
| **Notes** | Liner notes, past plans, yearly recap |

**Visual language: "liner notes."**
- Near-black ink background with warm paper-colored cards.
- **Times in monospace**, like a tracklist.
- **Pretendard** for Korean and Latin text.
- Category accents: music amber · art cobalt · photo film-red · food/café sage.
- Typography first, no stock imagery. *Your own captured images are the artwork.*
- Confidence marks (✓ ~ ?) appear everywhere a fact is shown.

**Interaction rules:**
- Capture never blocks you: the card appears immediately and fills in.
- At most one question per capture.
- Every number the solver uses can be tapped to see where it came from ("hours from poster, Dec 1").
- Bilingual: Korean venue names are always shown, with English alongside where known.

---

## 13. External services

| Need | Primary | Fallback / notes |
|---|---|---|
| Place search, geocoding | **Kakao Local API** | Naver Search (local) as second opinion. Map deep links give exact IDs. |
| Opening hours | Your captures + official sources | Google Places as a secondary source where coverage is good. Hours stored as facts with confidence. |
| Transit routing (confirm legs) | **ODsay LAB** | TMAP transit API (paid). Free tiers are limited and ODsay server keys are tied to registered IPs, hence "estimate wide, confirm narrow." |
| Walking routes | **TMAP pedestrian API** | Local estimate (§8.3) |
| Car ETA / taxi fare | **Kakao Mobility** | Distance heuristic |
| Google Maps routing in Korea | Re-evaluate later | Korea conditionally approved Google's map-data export in Feb 2026. Treat full walking/driving support as unconfirmed until it ships. |
| Performances | **KOPIS Open API** | — |
| Public cultural events | **Seoul Open Data** cultural events | — |
| Festivals | **Korea Tourism Organization TourAPI** | — |
| Crowds | **Seoul real-time city data** (about 120 hotspots, one place per request, ~5 min refresh, 12 h forecast) | Category, weekday and hour heuristics |
| Weather | **KMA short-term forecast** (data.go.kr) | — |
| Fine dust | **AirKorea** (data.go.kr) | — |
| Holidays | **KASI holiday API** (data.go.kr) | Hard-coded table as fallback |
| Sun position | Computed locally (suncalc) | — |
| Availability | Google Calendar free/busy | Manual weekly template |
| Listening data | Last.fm, Spotify (top / followed artists) | Optional |
| Extraction | Claude API | See §9.4 |
| Instagram | **No API dependency** | Screenshots / text / links you share + your data export. oEmbed is restricted and no longer returns thumbnail or author (since Nov 3, 2025). |

All of these sit behind **adapters** so a provider can be swapped without touching the solvers. Check quotas, pricing and terms for each before building.

---

## 14. How we'll know it works

| Metric | Definition | Target |
|---|---|---|
| **Forgotten-miss rate** (main metric) | Share of time-limited items that expired without being visited *and* without you dropping them | < 10% (Instagram saves today are likely > 50%) |
| Time to a plan | Median time from "Plan my day" to an accepted plan | < 90 s |
| Easy captures | Captures finished with no questions | ≥ 80% |
| Capture speed | Median time to a finished card | ≤ 8 s |
| Lead time | Share of events where Radar saw it before you captured it from Instagram; median head start in days | > 50%; ≥ 5 days |
| Plan follow-through | Share of planned stops actually visited | ≥ 70% |
| Organic share | Share of visited stops that came from Radar, Dig or Drift instead of Instagram captures | Rising over time |
| Calm | Push notifications per week, excluding booking reminders | ≤ 3 |

---

## 15. Roadmap

Each phase is useful on its own.

| Phase | Builds | You can now… | Done when |
|---|---|---|---|
| **0 · Crate** ✅ built | Capture (paste / upload / iOS Shortcut), extraction + evaluation set, venue matching, window engine, Last Call, Ribbon | stop losing things you saved; see what's ending | 50 real captures processed with ≥ 95% correct dates (measure with `quej eval --ai` on your own screenshots) |
| **1 · Set List** | Travel-time estimates, OR-Tools route solver, leg confirmation, map deep links, pre-flight | plan a day in one tap | You use it for 3 real outings |
| **2 · Season** | Calendar availability, CP-SAT day assignment, booking tasks, Dispatch, web push, Instagram export backlog rescue | stop missing deadlines; never miss a ticket opening | Forgotten-miss rate tracked for 4 weeks |
| **3 · Radar + Dig** | KOPIS / Seoul / TourAPI pollers, email inbox, follows, connection graph, taste vector, Last.fm/Spotify | hear about things early; discover organically | Lead-time metric > 0 |
| **4 · Light + Live + Liner notes** | Sun, crowd and air-quality data, shot lists, Live re-planning, Drift, journal, yearly recap | photo-aware routes; adjust on the go; your taste learns from where you went | — |
| **Later** | Shared crates and co-planning with friends, KakaoTalk bot, other cities | — | — |

### Phase 0 as built

- **Capture:** the capture sheet (paste text and links, add screenshots including HEIC, drop or paste images) and an iOS Shortcut that posts to `/api/captures` with a key that can only add captures. Links are previewed through an SSRF-guarded fetcher; Instagram and X links are kept as pointers only.
- **Extraction:** a deterministic Korean/English parser always runs; with an API key, Claude reads the screenshots and text with structured output, and the parser re-checks the dates it quotes (§5.4). `quej eval` scores both against labelled cases (`eval/`).
- **Venues:** Kakao Local keyword search when a key is set; otherwise the post's own name and area. Ambiguous matches go to "Needs a look".
- **Windows:** the engine in §8.1–8.2, with a weekly free-time template in place of a calendar connection. Crate groups: Last call, Soon, Doesn't fit your free time, Plenty of time, Dates unknown, Coming later, Just ended. The Calendar view is the Ribbon.
- **Not yet:** Android share target, email inbox, Instagram export import, passkeys, web push, a live holiday feed (a static table through 2027 is built in; replace it with the KASI API in Phase 2).

---

## 16. Risks and open questions

| Risk | Mitigation |
|---|---|
| Opening-hours data in Korea is patchy and out of date | Facts with sources and confidence, posters as the main source, pre-flight checks, one-tap "confirmed" |
| Instagram content can't be fetched | Screenshot-first capture design; the data export gives the account graph (§6.1) |
| Ticketing and website terms | Official feeds or partner APIs only; otherwise link out plus manual capture |
| Routing API quotas and cost | "Estimate wide, confirm narrow"; caching legs for 7 days |
| iOS has no Web Share Target | iOS Shortcut now; a native share extension if the app ever goes native |
| The model misreads a date | Evidence quotes required, weekday-consistency check, evaluation set, low-confidence marks |
| Over-optimized plans feel mechanical | Slack time, novelty budget, three distinct options, everything editable |

**Open questions for you:**
1. ~~iPhone or Android?~~ **iPhone** (answered). Capture goes through an iOS Shortcut; Android's share target is not built.
2. Do you plan alone mostly, or with friends? (Shared crates move earlier if with friends.)
3. Are you OK connecting Google Calendar, or would a manual weekly template be enough?
4. How much are taxis allowed in a plan: never, late night only, or within a budget?
5. Interface language: Korean, English, or both side by side?
6. Do you want Spotify/Last.fm connected from the start, or should taste be learned only from places you actually go?

---

## Appendix A: Glossary

| Term | Meaning |
|---|---|
| Window | When something can actually be visited, as computed intervals per day |
| Chances left | On how many of your free days you can still fit an item in |
| Crate | Your list of saved places and events (intentions) |
| Season | Spreading items across days over the next few weeks |
| Set List | The route for one day |
| Pencilled | Softly assigned to a day by Season |
| Pre-flight | The morning-of checklist (closures, weather, bookings) |
| Radar | Watching followed sources for new events |
| Dig | Discovery by following real-world connections between venues, artists and curators |
| Drift | "Open now, right here" suggestions |
| Liner notes | Journal entries for places you went; they update your taste |
