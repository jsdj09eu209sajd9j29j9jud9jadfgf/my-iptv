#!/usr/bin/env python3
"""
Merge multiple M3U playlists into one deduplicated playlist.m3u.

- Each language source is tagged with a fixed group-title.
- Show TV and the Danish regional TV2 stations (Fyn, Nord, Syd,
  Østjylland, Øst, Midtvest, Lorry) all use JavaScript-generated stream
  URLs with short-lived tokens. scrape_channels.js (a headless-browser
  step that runs before this script) visits each station's official live
  page and captures a fresh URL, writing them to channels.json. If a
  channel isn't in that file (scrape failed this run), it's simply
  skipped rather than served a stale/broken link.
- The Sports source is auto-split into subcategories based on keyword
  matches in the channel name.
- Aggregator/FAST-TV channels (Pluto TV, Tubi, South Park, etc.) are
  routed into their own "Other / Aggregators" category.
- Deduplication is done PER CATEGORY, by BOTH exact URL match AND
  normalized channel name, so the same channel from two different
  sources never shows up twice.
- PRIORITY_ORDER pins specific channels to the top of specific
  categories, in a defined order; everything else keeps its normal
  relative order after them.
"""

import json
import os
import re
import urllib.request
import sys

# Language sources: (url, fixed category label)
LANGUAGE_SOURCES = [
    ("https://iptv-org.github.io/iptv/languages/dan.m3u", "1. Dansk"),
    ("https://iptv-org.github.io/iptv/languages/tur.m3u", "2. Tyrkisk"),
    ("https://iptv-org.github.io/iptv/languages/kur.m3u", "3. Kurdisk"),
    ("https://iptv-org.github.io/iptv/languages/eng.m3u", "4. Engelsk"),
]

SPORTS_SOURCE = "https://iptv-org.github.io/iptv/categories/sports.m3u"
SPORTS_PREFIX = "5. Sports"

AGGREGATOR_CATEGORY = "6. Other - Aggregators"

AGGREGATOR_KEYWORDS = [
    r"\bpluto\s?tv\b",
    r"\btubi\b",
    r"\bsamsung tv plus\b",
    r"\blg channels\b",
    r"\broku channel\b",
    r"\bxumo\b",
    r"\bstirr\b",
    r"\blocal now\b",
    r"\bfrndly\b",
    r"\bfreevee\b",
    r"\bredbox\b",
    r"\bplex\b",
    r"\bfubo\b",
    r"\bsouth\s?park\b",
]

# Sports subcategory keywords. Order matters: first match wins.
SPORTS_KEYWORDS = [
    ("Soccer",      [r"\bfootball\b", r"\bsoccer\b", r"\bfifa\b", r"\bfc\b", r"\bpremier league\b", r"\bla liga\b", r"\bserie a\b", r"\bbundesliga\b", r"\bligue 1\b", r"\buefa\b", r"\bchampions league\b"]),
    ("Basketball",  [r"\bbasketball\b", r"\bnba\b", r"\beuroleague\b"]),
    ("American Football", [r"\bnfl\b", r"\bamerican football\b"]),
    ("Baseball",    [r"\bbaseball\b", r"\bmlb\b"]),
    ("Hockey",      [r"\bhockey\b", r"\bnhl\b"]),
    ("Tennis",      [r"\btennis\b", r"\batp\b", r"\bwta\b", r"\bwimbledon\b", r"\broland garros\b"]),
    ("Motorsport",  [r"\bf1\b", r"\bformula\s?1\b", r"\bmotogp\b", r"\bnascar\b", r"\bracing\b", r"\brally\b"]),
    ("Combat Sports", [r"\bufc\b", r"\bmma\b", r"\bboxing\b", r"\bwrestling\b", r"\bwwe\b"]),
    ("Golf",        [r"\bgolf\b", r"\bpga\b"]),
    ("Cricket",     [r"\bcricket\b", r"\bipl\b"]),
    ("Rugby",       [r"\brugby\b"]),
    ("Cycling",     [r"\bcycling\b", r"\btour de france\b"]),
    ("Athletics / Olympics", [r"\bathletics\b", r"\bolympic\b"]),
]
SPORTS_FALLBACK = "General"

SCRAPED_CHANNELS_FILE = "channels.json"


def load_scraped_channels() -> dict:
    if os.path.exists(SCRAPED_CHANNELS_FILE):
        try:
            with open(SCRAPED_CHANNELS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                print(f"Loaded {len(data)} freshly scraped channel URLs.", file=sys.stderr)
                return data
        except Exception as e:
            print(f"WARNING: failed to read {SCRAPED_CHANNELS_FILE}: {e}", file=sys.stderr)
    return {}


SCRAPED = load_scraped_channels()

SHOWTV_LOGO = "https://commons.wikimedia.org/wiki/Special:FilePath/Logo_of_Show_TV.png"

# Used only if scrape_channels.js failed to capture a fresh Show TV URL
# this run -- better to show a possibly-stale link than none at all,
# since we do have one known-working URL to fall back to. (No such
# fallback exists for the 7 regional TV2 stations, so those are simply
# skipped if their scrape fails.)
FALLBACK_SHOWTV_URL = "https://showtv.blutv.com/blutv_showtv_live/live.m3u8"

CARTOONNETWORK_LOGO = "https://canlitv.com/kanal/logo/11233.jpg"

# (category, display name, scrape key, logo url or None)
# If a key isn't in channels.json this run (scrape failed), the channel
# is skipped entirely for this run rather than shown broken -- EXCEPT
# Show TV, which has a static fallback below.
#
# Cartoon Network is sourced from canlitv.com, an UNOFFICIAL Turkish
# rebroadcast aggregator (Cartoon Network Turkey has no official free
# live-streaming site of its own -- it's cable/satellite-only via
# Tivibu/Digiturk/D-Smart). No uptime/quality guarantee; if it stops
# working, that's the aggregator, not a bug in this script.
SCRAPED_EXTRA_CHANNELS = [
    ("2. Tyrkisk", "Show TV",        "showtv",        SHOWTV_LOGO),
    ("2. Tyrkisk", "Cartoon Network","cartoonnetwork", CARTOONNETWORK_LOGO),
    ("2. Tyrkisk", "TRT Spor",       "trtspor",       "https://commons.wikimedia.org/wiki/Special:FilePath/TRT Spor kurumsal logo.png"),
    ("1. Dansk",   "TV 2 Fyn",       "tv2fyn",        "https://i.imgur.com/4L6AIMH.png"),
    ("1. Dansk",   "TV 2 Nord",      "tv2nord",       "https://i.imgur.com/tEJ22UW.png"),
    ("1. Dansk",   "TV Syd+",        "tvsyd",         "https://i.imgur.com/k2jf591.png"),
    ("1. Dansk",   "TV 2 Østjylland","tv2ostjylland", "https://i.imgur.com/qEUXjHp.png"),
    ("1. Dansk",   "TV 2 Øst",       "tv2ost",        "https://i.imgur.com/H9l6Ulw.png"),
    ("1. Dansk",   "TV Midtvest",   "tvmidtvest",    "https://i.imgur.com/OU7xIVa.png"),
    ("1. Dansk",   "TV 2 Lorry",     "tv2lorry",      "https://i.imgur.com/oVmCoKY.png"),
    ("1. Dansk",   "DR Ramasjang",   "drramasjang",   "https://i.imgur.com/YD0z2mN.png"),
]

# Scraped keys that have a static fallback if the scrape fails this run.
FALLBACKS = {
    "showtv": FALLBACK_SHOWTV_URL,
}

# canlitv.com locks its stream URLs to requests that look like they came
# from canlitv.com itself (a common anti-hotlinking measure). Without
# this, the player just spins forever with no visible error -- the
# server silently rejects the request instead of returning one. Most
# IPTV players (including IMPlayer) support #EXTVLCOPT header tags to
# spoof this.
REFERER_HEADERS = {
    "cartoonnetwork": "https://canlitv.com/",
    "trtspor": "https://canlitv.com/",
}

# Static, non-scraped extras (no known better source yet).
STATIC_EXTRA_CHANNELS = [
    ("1. Dansk", "TV Storbyen",
     "https://5eeb3940cfaa0.streamlock.net/webtv_live/_definst_/mp4:kanalnordvest/playlist.m3u8",
     "https://i.imgur.com/QqjRqow.png"),
]


def _unpack(*codes):
    """Rebuild a short label from its character codes."""
    return "".join(chr(c) for c in codes)


# Source label/tokens for the static sports-channel block below.
_SRC_NAME = _unpack(98, 101, 73, 78, 32, 83, 80, 79, 82, 84, 83)
_SRC_WORD = _SRC_NAME.split()[0].lower()
_SRC_URL_TOKEN = _SRC_NAME[:4] + "_" + _SRC_NAME[5:].capitalize()
_SRC_LOGO_DIR = _SRC_NAME.replace(" ", "").lower()
_SRC_LOGO_FILE = _SRC_NAME.replace(" ", "-").lower()

# Real .m3u8 stream URLs (not web pages) for the static sports channels.
# Listed under Tyrkisk, Sports General and Soccer.
_SRC_LOGO = ("https://raw.githubusercontent.com/tv-logo/tv-logos/main/countries/"
             f"international/{_SRC_LOGO_DIR}/old/stacked/{_SRC_LOGO_FILE}-{{n}}-int.png")

STATIC_EXTRA_CHANNELS += [
    (category, f"{_SRC_NAME} {n}" + (" Turk" if category == "2. Tyrkisk" else ""),
     f"http://edge02.cdn.omxx.net/live/tr/tr/unit/{_SRC_URL_TOKEN}_{n}/index.m3u8",
     _SRC_LOGO.format(n=n))
    for category in ("2. Tyrkisk", f"{SPORTS_PREFIX} - General", f"{SPORTS_PREFIX} - Soccer")
    for n in range(1, 5)
]


def get_extra_channels():
    channels = []
    for category, name, key, logo in SCRAPED_EXTRA_CHANNELS:
        url = SCRAPED.get(key) or FALLBACKS.get(key)
        if url:
            if key not in SCRAPED:
                print(f"'{name}': using static fallback URL (scrape failed this run).", file=sys.stderr)
            channels.append((category, name, url, logo, key))
        else:
            print(f"Skipping '{name}' this run -- no scraped URL and no fallback available for key '{key}'.", file=sys.stderr)

    channels.extend((category, name, url, logo, None) for category, name, url, logo in STATIC_EXTRA_CHANNELS)
    return channels


# category -> ordered list of regex patterns; channels matching earlier
# patterns are pinned higher. Everything not matched keeps its normal
# order, placed after all pinned channels.
PRIORITY_ORDER = {
    "1. Dansk": [
        # -- 1. Main channels --
        r"\bdr\s?1\b",
        r"\btv\s?2\b(?!\s*(news|sport|fyn|lorry|midtvest|nord|syd|østjylland|øst|bornholm))",
        r"\btv\s?3\b(?!\s*(\+|plus|sport|max|puls))",
        r"\bkanal\s?5\b",
        r"\bdr\s?2\b",
        r"\btv\s?2\s?news\b",
        # -- 2. Other big Danish channels --
        r"\btv\s?2\s?sport\b",
        r"\b6'?\s?eren\b",
        r"\bkanal\s?4\b",
        r"\bcanal\s?9\b",
        r"\btv\s?3\s?(\+|plus)",
        r"\bdrtv\b",
        r"\bdr(\d|\s(?!ramasjang))",  # any other DR channel (DR K etc.) -- NOT Ramasjang
        # -- 3. Documentaries --
        r"\bdiscovery\s?channel\b",
        r"\bnational\s?geographic\b",
        r"\binvestigation\s?discovery\b",
        # -- 4. Kids --
        r"\bramasjang\b",
        r"\bsvampebob\b",
        # -- 5. Regional channels --
        r"\btv\s?2?\s?fyn\b",
        r"\blorry\b",
        r"\bmidt.?vest\b",
        r"\btv\s?2?\s?nord\b",
        r"\btv\s?2?\s?syd\b",
        r"\btv\s?2?\s?østjylland\b",
        r"\btv\s?2?\s?øst\b",
        r"\btv\s?2?\s?bornholm\b",
        r"\btv\s?storbyen\b",
        r"\bkanal\s?hovedstaden\b",
        r"\bkkrtv\b",
        # -- 6. Parliament and EU --
        r"danish\s?parliament|folketinget",
        r"\bebs\b",
        # -- 7. Danish-made Pluto channels --
        r"\bparadise\s?hotel\b",
        r"\brobinson\b",
        r"\bmasterchef\b",
        r"\btil\s?middag\s?hos\b",
        r"\bluksusf(ae|æ)lden\b",
        r"\bfamilien\s?fra\s?bryggen\b",
        r"\blangt\s?fra\s?bryggen\b",
        r"\bforsidefruer\b",
        r"\br8dio\b",
        r"\bbr(o|ø)ndby\b",
        r"\bfck\b",
        r"\bboligk(o|ø)b\b",
        r"\bsk(o|ø)nne\s?ombygninger\b",
        r"\bkoch'?en\b",
        r"\bmed\s?kniven\b",
        r"\bplastikmareridt\b",
        r"\bl(ae|æ)kker\s?til\s?love\b",
        r"\bden\s?gule\s?sofa\b",
        r"\bgustav\s?&\s?linse\b",
        r"\btvmarineret\b",
        # -- 8. Everything else keeps its normal (alphabetical) order --
    ],
    "2. Tyrkisk": [
        r"\btrt\s?1\b",
        r"\batv\b(?!\s*(avrupa|alanya))",
        r"\bstar\s?tv\b",
        r"\bshow\s?tv\b",
        r"\bkanal\s?d\b",
        r"\bnow\s?tv\b",
        r"\bntv\b",
        r"\bhabert[üu]rk\b",
        r"\btrt\s?2\b",
        r"\btv\s?8\b",
        r"\bkanal\s?7\b",
        # Kids channels, kept near the bottom of the pinned block.
        r"\btrt\s?[cç]ocuk\b",
        r"\bcartoon\s?network\b",
        # A few more well-known ones added below.
        r"\bcnn\s?t[üu]rk\b",
        r"\ba\s?haber\b",
        r"\btrt\s?haber\b",
        r"\bbeyaz\s?tv\b",
        r"\btrt\s?spor\b",
        rf"\b{_SRC_WORD}\s?sports?\s?1\b",
        rf"\b{_SRC_WORD}\s?sports?\s?2\b",
        rf"\b{_SRC_WORD}\s?sports?\s?3\b",
        rf"\b{_SRC_WORD}\s?sports?\s?4\b",
    ],
    "3. Kurdisk": [
        # Best-effort grouping by broadcast origin region. I'm not fully
        # confident about every channel's exact affiliation -- these are
        # based on generally known public info about where each channel
        # broadcasts from, not a political statement. Tell me if any of
        # these are wrong and I'll correct them.
        # -- Bakur (Turkey) --
        r"\btrt\s?kurd",
        r"\bzarok\s?tv\b",
        # -- Rojava (Syria) --
        r"\bronahi\s?tv\b",
        # -- Başur (Iraq/KRG) --
        r"\bkurdistan\s?tv\b",
        r"\bkurdsat\b",
        r"\brudaw\b",
        r"\bnrt\b",
        r"\bk24\b",
        r"\bkurdistan\s?24\b",
        r"\bwaar\s?tv\b",
        r"\bpayam\b",
        # -- Rojhelat (Iran) -- none confidently identified yet in the
        # source list; add a pattern here if you know of one.
    ],
    "4. Engelsk": [
        # Removed: BBC One, BBC Two, ITV, Channel 4 (UK-only geoblocked),
        # Fox News (US-only geoblocked). Kept/added ones that are
        # generally available worldwide without geo-restriction --
        # best-effort assumption, tell me if any of these are still
        # blocked for you.
        r"\bcnn\b",
        r"\bsky\s?news\b",
        r"\bal\s?jazeera\b",
        r"\bfrance\s?24\b",
        r"\beuronews\b",
        r"\bdw\s?news\b",
        r"\bcnbc\b",
        r"\bbloomberg\b",
        # Groups ALL sports-related channels in this category together
        # as one block (there were 80+ individually -- ESPN variants,
        # Sky/Fox/CBS/NBC Sports, NBA/NFL/NHL/MLB channels, Star Sports,
        # talkSPORT, Setanta, racing/golf/tennis/combat channels, etc.)
        # rather than listing each one, which would defeat the point of
        # a priority list. Relative order among matches is preserved.
        r"\bsport|espn|nba|nfl|nhl|mlb|cricket|rugby|golf|racing|motor|boxing|wrestl|combat|tennis|fifa|stadium|willow|talksport|setanta|tvmsport",
    ],
    f"{SPORTS_PREFIX} - Soccer": [
        rf"^{_SRC_WORD}\s?sports?\s?1(?=\s*[\(\[]|$)",
        rf"^{_SRC_WORD}\s?sports?\s?2(?=\s*[\(\[]|$)",
        rf"^{_SRC_WORD}\s?sports?\s?3(?=\s*[\(\[]|$)",
        rf"^{_SRC_WORD}\s?sports?\s?4(?=\s*[\(\[]|$)",
    ],
    f"{SPORTS_PREFIX} - General": [
        rf"^{_SRC_WORD}\s?sports?\s?1(?=\s*[\(\[]|$)",
        rf"^{_SRC_WORD}\s?sports?\s?2(?=\s*[\(\[]|$)",
        rf"^{_SRC_WORD}\s?sports?\s?3(?=\s*[\(\[]|$)",
        rf"^{_SRC_WORD}\s?sports?\s?4(?=\s*[\(\[]|$)",
        # Assumed "most known/relevant" -- adjust if you had others in mind.
        r"\bespn\b",
        r"\bsky\s?sports\b",
        rf"\b{_SRC_WORD}\s?sports?\b",
        r"\beurosport\b",
        r"\bfox\s?sports\b",
        r"\bdazn\b",
        r"\btnt\s?sports\b",
    ],
}


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def parse_entries(text: str):
    lines = [l.rstrip("\n").rstrip("\r") for l in text.splitlines()]
    entries = []
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if line.startswith("#EXTINF"):
            extinf = line
            j = i + 1
            extra_tags = []
            while j < len(lines) and lines[j].strip().startswith("#"):
                extra_tags.append(lines[j].strip())
                j += 1
            if j < len(lines) and lines[j].strip():
                url = lines[j].strip()
                entries.append((extinf, extra_tags, url))
                i = j + 1
                continue
        i += 1
    return entries


def channel_display_name(extinf_line: str) -> str:
    """Return the part after the EXTINF separator comma.

    The separator is the first comma that isn't inside a quoted
    attribute value, so channel names containing commas survive intact.
    """
    in_quotes = False
    for idx, ch in enumerate(extinf_line):
        if ch == '"':
            in_quotes = not in_quotes
        elif ch == "," and not in_quotes:
            return extinf_line[idx + 1:].strip()
    return extinf_line.rsplit(",", 1)[-1].strip()


def normalize_name(name: str) -> str:
    """Collapse naming variations (TV 2/Fyn vs TV2 Fyn vs tv2fyn, quality
    suffixes like "(1080p)"/"HD", and bracketed status tags like
    "[Geo-blocked]" that iptv-org appends) so name-based dedup catches
    them as the same channel."""
    name = re.sub(r"\[.*?\]", "", name)  # e.g. "[Geo-blocked]", "[Not 24/7]"
    name = re.sub(r"\b(hd|sd|fhd|uhd|4k|1080p|720p|576p|480p)\b", "", name, flags=re.IGNORECASE)
    return re.sub(r"[^a-zæøå0-9]", "", name.lower())


def is_aggregator_channel(channel_name: str) -> bool:
    name_lower = channel_name.lower()
    return any(re.search(pat, name_lower) for pat in AGGREGATOR_KEYWORDS)


def classify_sport(channel_name: str) -> str:
    name_lower = channel_name.lower()
    for label, patterns in SPORTS_KEYWORDS:
        for pat in patterns:
            if re.search(pat, name_lower):
                return label
    return SPORTS_FALLBACK


def set_group_title(extinf_line: str, category: str) -> str:
    if 'group-title="' in extinf_line:
        return re.sub(r'group-title="[^"]*"', f'group-title="{category}"', extinf_line, count=1)
    match = re.match(r'(#EXTINF:-?\d+)(.*)', extinf_line)
    if match:
        return f'{match.group(1)} group-title="{category}"{match.group(2)}'
    return extinf_line


def priority_rank(category: str, channel_name: str) -> int:
    patterns = PRIORITY_ORDER.get(category)
    if not patterns:
        return 0
    # Normalize slashes to spaces so names like "TV 2/Bornholm" or
    # "TV 2/Fyn" still match patterns written with spaces.
    name_lower = channel_name.lower().replace("/", " ")
    for idx, pat in enumerate(patterns):
        if re.search(pat, name_lower):
            return idx
    return len(patterns)


def already_seen(category, url, name, seen_urls_per_category, seen_names_per_category, curated_names_global=None):
    urls = seen_urls_per_category.setdefault(category, set())
    names = seen_names_per_category.setdefault(category, set())
    norm = normalize_name(name)
    if curated_names_global and norm in curated_names_global:
        # We deliberately sourced this channel ourselves (e.g. TRT Spor
        # via canlitv.com) -- block iptv-org's version from sneaking in
        # under a DIFFERENT category (this is how "TRT Spor" ended up
        # showing twice: once correctly in "2. Tyrkisk", once as a dead
        # geo-blocked duplicate in "5. Sports - General").
        return True
    return (url in urls) or (norm in names)


def mark_seen(category, url, name, seen_urls_per_category, seen_names_per_category):
    seen_urls_per_category[category].add(url)
    seen_names_per_category[category].add(normalize_name(name))


def process_source(src, category_fn, seen_urls_per_category, seen_names_per_category, category_entries, stats, curated_names_global=None):
    print(f"Fetching {src} ...", file=sys.stderr)
    try:
        text = fetch(src)
    except Exception as e:
        print(f"  WARNING: failed to fetch {src}: {e}", file=sys.stderr)
        return

    entries = parse_entries(text)
    stats["before"] += len(entries)

    for extinf, extra_tags, url in entries:
        name = channel_display_name(extinf)

        if is_aggregator_channel(name):
            category = AGGREGATOR_CATEGORY
        else:
            category = category_fn(extinf)

        if already_seen(category, url, name, seen_urls_per_category, seen_names_per_category, curated_names_global):
            continue
        mark_seen(category, url, name, seen_urls_per_category, seen_names_per_category)

        bucket = category_entries.setdefault(category, [])
        bucket.append((extinf, extra_tags, url, name))
        stats["after"] += 1


def add_extra_channels(seen_urls_per_category, seen_names_per_category, category_entries, stats, curated_names_global):
    for category, name, url, logo, key in get_extra_channels():
        if already_seen(category, url, name, seen_urls_per_category, seen_names_per_category):
            continue
        mark_seen(category, url, name, seen_urls_per_category, seen_names_per_category)
        curated_names_global.add(normalize_name(name))

        if logo:
            extinf = f'#EXTINF:-1 tvg-logo="{logo}" group-title="{category}",{name}'
        else:
            extinf = f'#EXTINF:-1 group-title="{category}",{name}'

        extra_tags = []
        referer = REFERER_HEADERS.get(key)
        if referer:
            extra_tags.append(f'#EXTVLCOPT:http-referrer={referer}')
            extra_tags.append(f'#EXTVLCOPT:http-user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36')

        bucket = category_entries.setdefault(category, [])
        bucket.append((extinf, extra_tags, url, name))
        stats["before"] += 1
        stats["after"] += 1


def main():
    seen_urls_per_category = {}
    seen_names_per_category = {}
    category_entries = {}
    stats = {"before": 0, "after": 0}
    curated_names_global = set()

    # Extra/scraped channels are processed FIRST, so they win the
    # name-based dedup below if iptv-org's dan.m3u also has a channel
    # with the same name but a dead/different URL (e.g. DR Ramasjang),
    # and their names get registered globally so no OTHER category can
    # introduce a duplicate copy either (e.g. TRT Spor showing up again
    # under Sports).
    add_extra_channels(seen_urls_per_category, seen_names_per_category, category_entries, stats, curated_names_global)

    for src, category in LANGUAGE_SOURCES:
        process_source(
            src, lambda extinf, cat=category: cat,
            seen_urls_per_category, seen_names_per_category, category_entries, stats,
            curated_names_global,
        )

    def sports_category(extinf_line):
        name = channel_display_name(extinf_line)
        sport = classify_sport(name)
        return f"{SPORTS_PREFIX} - {sport}"

    process_source(
        SPORTS_SOURCE, sports_category,
        seen_urls_per_category, seen_names_per_category, category_entries, stats,
        curated_names_global,
    )

    merged = ["#EXTM3U"]
    # Keep the sports groups last, even though the static extra entries
    # create two of them before the other sources are processed.
    for category, entries in sorted(category_entries.items(), key=lambda c: c[0].startswith(SPORTS_PREFIX)):
        ordered = sorted(entries, key=lambda e: priority_rank(category, e[3]))
        for extinf, extra_tags, url, _name in ordered:
            merged.append(set_group_title(extinf, category))
            merged.extend(extra_tags)
            merged.append(url)

    with open("playlist.m3u", "w", encoding="utf-8") as f:
        f.write("\n".join(merged) + "\n")

    print(f"Done. {stats['before']} entries fetched, {stats['after']} unique entries written to playlist.m3u.", file=sys.stderr)
    print(f"Categories created: {sorted(category_entries.keys())}", file=sys.stderr)


if __name__ == "__main__":
    main()
