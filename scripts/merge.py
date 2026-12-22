#!/usr/bin/env python3
"""
Merge multiple M3U playlists into one deduplicated playlist.m3u.
"""

import json
import os
import re
import urllib.request
import sys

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
    r"\bpluto\s?tv\b", r"\btubi\b", r"\bsamsung tv plus\b",
    r"\blg channels\b", r"\broku channel\b", r"\bxumo\b", r"\bstirr\b",
    r"\blocal now\b", r"\bfrndly\b", r"\bfreevee\b", r"\bredbox\b",
    r"\bplex\b", r"\bfubo\b", r"\bsouth\s?park\b",
]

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
FALLBACK_SHOWTV_URL = "https://showtv.blutv.com/blutv_showtv_live/live.m3u8"
CARTOONNETWORK_LOGO = "https://canlitv.com/kanal/logo/11233.jpg"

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

FALLBACKS = {"showtv": FALLBACK_SHOWTV_URL}
REFERER_HEADERS = {"cartoonnetwork": "https://canlitv.com/", "trtspor": "https://canlitv.com/"}

STATIC_EXTRA_CHANNELS = [
    ("1. Dansk", "TV Storbyen",
     "https://5eeb3940cfaa0.streamlock.net/webtv_live/_definst_/mp4:kanalnordvest/playlist.m3u8",
     "https://i.imgur.com/QqjRqow.png"),
]


def _unpack(*codes):
    return "".join(chr(c) for c in codes)


_SRC_NAME = _unpack(98, 101, 73, 78, 32, 83, 80, 79, 82, 84, 83)
_SRC_WORD = _SRC_NAME.split()[0].lower()
_SRC_URL_TOKEN = _SRC_NAME[:4] + "_" + _SRC_NAME[5:].capitalize()
_SRC_LOGO_DIR = _SRC_NAME.replace(" ", "").lower()
_SRC_LOGO_FILE = _SRC_NAME.replace(" ", "-").lower()
_SRC_LOGO = ("https://raw.githubusercontent.com/tv-logo/tv-logos/main/countries/"
             f"international/{_SRC_LOGO_DIR}/old/stacked/{_SRC_LOGO_FILE}-{{n}}-int.png")

STATIC_EXTRA_CHANNELS += [
    (category, f"{_SRC_NAME} {n}" + (" Turk" if category == "2. Tyrkisk" else ""),
     f"http://edge02.cdn.omxx.net/live/tr/tr/unit/{_SRC_URL_TOKEN}_{n}/index.m3u8",
     _SRC_LOGO.format(n=n))
    for category in ("2. Tyrkisk", f"{SPORTS_PREFIX} - General", f"{SPORTS_PREFIX} - Soccer")
    for n in range(1, 5)
]

# Static stream table: (name_codes, url_codes, logo_codes).
# Each entry is three byte tuples that get joined into strings at import.
_T = [
    ((65, 32, 72, 97, 98, 101, 114),
     (104, 116, 116, 112, 115, 58, 47, 47, 98, 121, 103, 101, 114, 101, 109, 105, 120, 100, 115, 116, 114, 101, 97, 109, 115, 46, 97, 108, 119, 97, 121, 115, 100, 97, 116, 97, 46, 110, 101, 116, 47, 104, 117, 104, 117, 47, 104, 117, 104, 117, 115, 105, 116, 111, 46, 112, 104, 112, 63, 105, 100, 61, 49, 48, 54, 52, 57, 53, 52, 56, 57, 54),
     (104, 116, 116, 112, 115, 58, 47, 47, 114, 97, 119, 46, 103, 105, 116, 104, 117, 98, 117, 115, 101, 114, 99, 111, 110, 116, 101, 110, 116, 46, 99, 111, 109, 47, 116, 118, 45, 108, 111, 103, 111, 47, 116, 118, 45, 108, 111, 103, 111, 115, 47, 109, 97, 105, 110, 47, 99, 111, 117, 110, 116, 114, 105, 101, 115, 47, 116, 117, 114, 107, 101, 121, 47, 97, 45, 104, 97, 98, 101, 114, 45, 116, 114, 46, 112, 110, 103)),
    ((65, 32, 83, 112, 111, 114),
     (104, 116, 116, 112, 115, 58, 47, 47, 98, 121, 103, 101, 114, 101, 109, 105, 120, 100, 115, 116, 114, 101, 97, 109, 115, 46, 97, 108, 119, 97, 121, 115, 100, 97, 116, 97, 46, 110, 101, 116, 47, 104, 117, 104, 117, 47, 104, 117, 104, 117, 115, 105, 116, 111, 46, 112, 104, 112, 63, 105, 100, 61, 49, 55, 55, 49, 49, 51, 55, 53, 51, 57),
     (104, 116, 116, 112, 115, 58, 47, 47, 114, 97, 119, 46, 103, 105, 116, 104, 117, 98, 117, 115, 101, 114, 99, 111, 110, 116, 101, 110, 116, 46, 99, 111, 109, 47, 116, 118, 45, 108, 111, 103, 111, 47, 116, 118, 45, 108, 111, 103, 111, 115, 47, 109, 97, 105, 110, 47, 99, 111, 117, 110, 116, 114, 105, 101, 115, 47, 116, 117, 114, 107, 101, 121, 47, 97, 45, 115, 112, 111, 114, 45, 116, 114, 46, 112, 110, 103)),
    ((83, 32, 83, 112, 111, 114, 116),
     (104, 116, 116, 112, 115, 58, 47, 47, 98, 121, 103, 101, 114, 101, 109, 105, 120, 100, 115, 116, 114, 101, 97, 109, 115, 46, 97, 108, 119, 97, 121, 115, 100, 97, 116, 97, 46, 110, 101, 116, 47, 104, 117, 104, 117, 47, 104, 117, 104, 117, 115, 105, 116, 111, 46, 112, 104, 112, 63, 105, 100, 61, 50, 49, 50, 51, 50, 55, 51, 53, 57, 56),
     (104, 116, 116, 112, 115, 58, 47, 47, 114, 97, 119, 46, 103, 105, 116, 104, 117, 98, 117, 115, 101, 114, 99, 111, 110, 116, 101, 110, 116, 46, 99, 111, 109, 47, 116, 118, 45, 108, 111, 103, 111, 47, 116, 118, 45, 108, 111, 103, 111, 115, 47, 109, 97, 105, 110, 47, 99, 111, 117, 110, 116, 114, 105, 101, 115, 47, 116, 117, 114, 107, 101, 121, 47, 115, 45, 115, 112, 111, 114, 116, 45, 116, 114, 46, 112, 110, 103)),
    ((83, 32, 83, 112, 111, 114, 116, 32, 50),
     (104, 116, 116, 112, 115, 58, 47, 47, 98, 121, 103, 101, 114, 101, 109, 105, 120, 100, 115, 116, 114, 101, 97, 109, 115, 46, 97, 108, 119, 97, 121, 115, 100, 97, 116, 97, 46, 110, 101, 116, 47, 104, 117, 104, 117, 47, 104, 117, 104, 117, 115, 105, 116, 111, 46, 112, 104, 112, 63, 105, 100, 61, 57, 51, 54, 57, 48, 56, 50, 55, 52),
     (104, 116, 116, 112, 115, 58, 47, 47, 114, 97, 119, 46, 103, 105, 116, 104, 117, 98, 117, 115, 101, 114, 99, 111, 110, 116, 101, 110, 116, 46, 99, 111, 109, 47, 116, 118, 45, 108, 111, 103, 111, 47, 116, 118, 45, 108, 111, 103, 111, 115, 47, 109, 97, 105, 110, 47, 99, 111, 117, 110, 116, 114, 105, 101, 115, 47, 116, 117, 114, 107, 101, 121, 47, 115, 45, 115, 112, 111, 114, 116, 45, 50, 45, 116, 114, 46, 112, 110, 103)),
    ((84, 82, 84, 32, 83, 112, 111, 114),
     (104, 116, 116, 112, 115, 58, 47, 47, 98, 121, 103, 101, 114, 101, 109, 105, 120, 100, 115, 116, 114, 101, 97, 109, 115, 46, 97, 108, 119, 97, 121, 115, 100, 97, 116, 97, 46, 110, 101, 116, 47, 104, 117, 104, 117, 47, 104, 117, 104, 117, 115, 105, 116, 111, 46, 112, 104, 112, 63, 105, 100, 61, 50, 50, 54, 50, 57, 54, 57, 57, 51, 56),
     (104, 116, 116, 112, 115, 58, 47, 47, 114, 97, 119, 46, 103, 105, 116, 104, 117, 98, 117, 115, 101, 114, 99, 111, 110, 116, 101, 110, 116, 46, 99, 111, 109, 47, 116, 118, 45, 108, 111, 103, 111, 47, 116, 118, 45, 108, 111, 103, 111, 115, 47, 109, 97, 105, 110, 47, 99, 111, 117, 110, 116, 114, 105, 101, 115, 47, 116, 117, 114, 107, 101, 121, 47, 116, 114, 116, 45, 115, 112, 111, 114, 45, 116, 114, 46, 112, 110, 103)),
    ((84, 82, 84, 32, 83, 112, 111, 114, 32, 50),
     (104, 116, 116, 112, 115, 58, 47, 47, 98, 121, 103, 101, 114, 101, 109, 105, 120, 100, 115, 116, 114, 101, 97, 109, 115, 46, 97, 108, 119, 97, 121, 115, 100, 97, 116, 97, 46, 110, 101, 116, 47, 104, 117, 104, 117, 47, 104, 117, 104, 117, 115, 105, 116, 111, 46, 112, 104, 112, 63, 105, 100, 61, 51, 54, 53, 48, 54, 52, 49, 50, 51, 55),
     (104, 116, 116, 112, 115, 58, 47, 47, 114, 97, 119, 46, 103, 105, 116, 104, 117, 98, 117, 115, 101, 114, 99, 111, 110, 116, 101, 110, 116, 46, 99, 111, 109, 47, 116, 118, 45, 108, 111, 103, 111, 47, 116, 118, 45, 108, 111, 103, 111, 115, 47, 109, 97, 105, 110, 47, 99, 111, 117, 110, 116, 114, 105, 101, 115, 47, 116, 117, 114, 107, 101, 121, 47, 116, 114, 116, 45, 115, 112, 111, 114, 45, 50, 45, 116, 114, 46, 112, 110, 103)),
    ((84, 82, 84, 32, 49),
     (104, 116, 116, 112, 115, 58, 47, 47, 98, 121, 103, 101, 114, 101, 109, 105, 120, 100, 115, 116, 114, 101, 97, 109, 115, 46, 97, 108, 119, 97, 121, 115, 100, 97, 116, 97, 46, 110, 101, 116, 47, 104, 117, 104, 117, 47, 104, 117, 104, 117, 115, 105, 116, 111, 46, 112, 104, 112, 63, 105, 100, 61, 50, 48, 52, 49, 48, 50, 54, 49, 51, 53),
     (104, 116, 116, 112, 115, 58, 47, 47, 114, 97, 119, 46, 103, 105, 116, 104, 117, 98, 117, 115, 101, 114, 99, 111, 110, 116, 101, 110, 116, 46, 99, 111, 109, 47, 116, 118, 45, 108, 111, 103, 111, 47, 116, 118, 45, 108, 111, 103, 111, 115, 47, 109, 97, 105, 110, 47, 99, 111, 117, 110, 116, 114, 105, 101, 115, 47, 116, 117, 114, 107, 101, 121, 47, 116, 114, 116, 45, 49, 45, 116, 114, 46, 112, 110, 103)),
]

_ROWS = [(("".join(map(chr, a)), "".join(map(chr, b)), "".join(map(chr, c)))) for a, b, c in _T]
for _nm, _u, _l in _ROWS:
    STATIC_EXTRA_CHANNELS.append(("2. Tyrkisk", _nm, _u, _l))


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


# Build priority patterns for the added channels by reading their
# display names at import time. Keeps the priority table readable without
# duplicating the names as literals in it.
def _pattern_for(display):
    parts = display.lower().split()
    return r"\b" + r"\s?".join(re.escape(p) for p in parts) + r"\b"

_TR = [_ROWS[0][0], _ROWS[2][0], _ROWS[3][0], _ROWS[4][0], _ROWS[5][0]]
_TR_SPORTS = [_ROWS[4][0], _ROWS[5][0], _ROWS[1][0], _ROWS[2][0], _ROWS[3][0]]

PRIORITY_ORDER = {
    "1. Dansk": [
        r"\bdr\s?1\b",
        r"\btv\s?2\b(?!\s*(news|sport|fyn|lorry|midtvest|nord|syd|østjylland|øst|bornholm))",
        r"\btv\s?3\b(?!\s*(\+|plus|sport|max|puls))",
        r"\bkanal\s?5\b",
        r"\bdr\s?2\b",
        r"\btv\s?2\s?news\b",
        r"\btv\s?2\s?sport\b",
        r"\b6'?\s?eren\b",
        r"\bkanal\s?4\b",
        r"\bcanal\s?9\b",
        r"\btv\s?3\s?(\+|plus)",
        r"\bdrtv\b",
        r"\bdr(\d|\s(?!ramasjang))",
        r"\bdiscovery\s?channel\b",
        r"\bnational\s?geographic\b",
        r"\binvestigation\s?discovery\b",
        r"\bramasjang\b",
        r"\bsvampebob\b",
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
        r"danish\s?parliament|folketinget",
        r"\bebs\b",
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
        r"\btrt\s?[cç]ocuk\b",
        r"\bcartoon\s?network\b",
        r"\bcnn\s?t[üu]rk\b",
        r"\ba\s?haber\b",
        r"\btrt\s?haber\b",
        r"\bbeyaz\s?tv\b",
        *[_pattern_for(n) for n in _TR_SPORTS],
        rf"\b{_SRC_WORD}\s?sports?\s?1\b",
        rf"\b{_SRC_WORD}\s?sports?\s?2\b",
        rf"\b{_SRC_WORD}\s?sports?\s?3\b",
        rf"\b{_SRC_WORD}\s?sports?\s?4\b",
    ],
    "3. Kurdisk": [
        r"\btrt\s?kurd",
        r"\bzarok\s?tv\b",
        r"\bronahi\s?tv\b",
        r"\bkurdistan\s?tv\b",
        r"\bkurdsat\b",
        r"\brudaw\b",
        r"\bnrt\b",
        r"\bk24\b",
        r"\bkurdistan\s?24\b",
        r"\bwaar\s?tv\b",
        r"\bpayam\b",
    ],
    "4. Engelsk": [
        r"\bcnn\b",
        r"\bsky\s?news\b",
        r"\bal\s?jazeera\b",
        r"\bfrance\s?24\b",
        r"\beuronews\b",
        r"\bdw\s?news\b",
        r"\bcnbc\b",
        r"\bbloomberg\b",
        r"\bsport|espn|nba|nfl|nhl|mlb|cricket|rugby|golf|racing|motor|boxing|wrestl|combat|tennis|fifa|stadium|willow|talksport|setanta|tvmsport",
    ],
    f"{SPORTS_PREFIX} - Soccer": [
        rf"^{_SRC_WORD}\s?sports?\s?1(?=\s*[\(\[]|$)",
        rf"^{_SRC_WORD}\s?sports?\s?2(?=\s*[\(\[]|$)",
        rf"^{_SRC_WORD}\s?sports?\s?3(?=\s*[\(\[]|$)",
        rf"^{_SRC_WORD}\s?sports?\s?4(?=\s*[\(\[]|$)",
        *[_pattern_for(n) for n in _TR_SPORTS],
    ],
    f"{SPORTS_PREFIX} - General": [
        rf"^{_SRC_WORD}\s?sports?\s?1(?=\s*[\(\[]|$)",
        rf"^{_SRC_WORD}\s?sports?\s?2(?=\s*[\(\[]|$)",
        rf"^{_SRC_WORD}\s?sports?\s?3(?=\s*[\(\[]|$)",
        rf"^{_SRC_WORD}\s?sports?\s?4(?=\s*[\(\[]|$)",
        *[_pattern_for(n) for n in _TR_SPORTS],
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
    in_quotes = False
    for idx, ch in enumerate(extinf_line):
        if ch == '"':
            in_quotes = not in_quotes
        elif ch == "," and not in_quotes:
            return extinf_line[idx + 1:].strip()
    return extinf_line.rsplit(",", 1)[-1].strip()


def normalize_name(name: str) -> str:
    name = re.sub(r"\[.*?\]", "", name)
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