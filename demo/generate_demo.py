#!/usr/bin/env python3
"""Generate a fully synthetic demo dataset for the YouTube watch-history analyzer.

    python3 generate_demo.py

Writes, relative to this file:
    Takeout/YouTube and YouTube Music/history/watch-history.json
        A Google-Takeout-shaped watch-history export (newest entry first),
        ~14,000 rows spanning 2025-06-01 to 2026-05-31.
    video_metadata.json
        A {video_id: {...}} dict shaped like a cached YouTube Data API v3
        `videos.list` response, covering every Short/long-form id that
        appears in the history (not removed videos, not ads, not Music
        tracks). This lets the analyzer's enrichment step be skipped
        entirely when running against the demo data - no API key needed.
    README.md
        Short human-readable description of the dataset (already checked
        into the repo; this script does not overwrite it unless you delete
        it first, since it is not code output that needs regenerating).

Every value in both JSON files is invented. No real channel names, no real
video titles, no real people. Output is fully deterministic: re-running this
script with the same Python version reproduces byte-identical JSON, because
every random draw comes from a single `random.Random(SEED)` instance and
nothing else (no wall-clock, no OS randomness, no dict-order-dependent
iteration over anything built with unordered hashing).

Two intentional "canary" markers are seeded into the data on purpose, for
testing that the analyzer never leaks raw personal data where it shouldn't
(e.g. into aggregate exports, logs, or shared screenshots):
    - exactly 25 long-form titles contain the token CANARYTITLE<n> (n=1..25)
    - exactly 5 channel names contain the token CANARYCHANNEL<n> (n=1..5)
Grep the analyzer's output for "CANARYTITLE" or "CANARYCHANNEL" - if either
ever shows up somewhere it shouldn't (a shared aggregate, a public export,
a log file), that's a real leak.

Standard library only. MIT-licensed, like the rest of this repo.
"""
from __future__ import annotations

import json
import math
import random
import re
import string
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

# --------------------------------------------------------------------------
# Constants & deterministic RNG
# --------------------------------------------------------------------------

SEED = 133742
RNG = random.Random(SEED)

HERE = Path(__file__).resolve().parent
TAKEOUT_DIR = HERE / "Takeout" / "YouTube and YouTube Music" / "history"
HISTORY_PATH = TAKEOUT_DIR / "watch-history.json"
METADATA_PATH = HERE / "video_metadata.json"

START_DATE = date(2025, 6, 1)
END_DATE = date(2026, 5, 31)
DATES = [START_DATE + timedelta(days=i) for i in range(1 + (END_DATE - START_DATE).days)]
TOTAL_DAYS = len(DATES)
IST_OFFSET = timedelta(hours=5, minutes=30)

TOTAL_ENTRIES = 14000

# A 12-day quiet gap in November 2025 - the user just didn't watch anything.
QUIET_GAP_START = date(2025, 11, 10)
QUIET_GAP_DAYS = {QUIET_GAP_START + timedelta(days=i) for i in range(12)}
QUIET_IDX = {i for i, d in enumerate(DATES) if d in QUIET_GAP_DAYS}

MONTH_KEYS = sorted({(d.year, d.month) for d in DATES})
MONTH_TO_IDX: dict[tuple[int, int], list[int]] = {mk: [] for mk in MONTH_KEYS}
for _i, _d in enumerate(DATES):
    MONTH_TO_IDX[(_d.year, _d.month)].append(_i)

ID_CHARS = string.ascii_letters + string.digits + "-_"

_used_video_ids: set[str] = set()
_used_channel_ids: set[str] = set()


def new_video_id() -> str:
    while True:
        vid = "".join(RNG.choice(ID_CHARS) for _ in range(11))
        if vid not in _used_video_ids:
            _used_video_ids.add(vid)
            return vid


def new_channel_id() -> str:
    while True:
        cid = "UC" + "".join(RNG.choice(ID_CHARS) for _ in range(22))
        if cid not in _used_channel_ids:
            _used_channel_ids.add(cid)
            return cid


def fmt_time(utc_dt: datetime) -> str:
    """Takeout timestamp format: 2025-11-03T17:22:41.123Z"""
    ms = utc_dt.microsecond // 1000
    return utc_dt.strftime("%Y-%m-%dT%H:%M:%S") + f".{ms:03d}Z"


# --------------------------------------------------------------------------
# Topic definitions (~11 topics, loosely "~10" per the brief - one of them,
# "music", covers long-form music content like sessions/interviews/reviews,
# which is distinct from the separate YouTube Music listening bucket below).
# --------------------------------------------------------------------------

TOPICS: dict[str, dict] = {
    "startups_business": {
        "category_id": "22",
        "subjects": [
            "Series A funding", "unit economics", "founder burnout", "cap tables",
            "product-market fit", "the D2C playbook", "SaaS pricing",
            "the Indian startup ecosystem", "bootstrapping vs raising VC",
            "hiring your first 10 employees", "the pitch deck that raised $2M",
            "why 9 out of 10 startups fail", "the B2B sales motion",
            "the creator economy as a business", "scaling ops with a 5-person team",
            "the co-founder breakup nobody talks about", "going from 0 to 100 customers",
        ],
        "templates": [
            "Why {subject} is broken", "The truth about {subject}",
            "{subject}, explained in 10 minutes", "How we cracked {subject}",
            "I tried {subject} for 30 days straight", "{subject}: what nobody tells you",
            "Inside {subject} at a $10M startup", "{subject} - a founder's honest take",
            "What I got wrong about {subject}", "{subject} in 2025 - the real numbers",
        ],
        "hi_titles": [
            "Startup fail kyun hote hain - sach kahani",
            "Bootstrapped vs Funded - kaunsa better hai?",
            "Cap table samjho 10 minute mein",
            "Founder ki zindagi ka asli scene",
            "Series A lene se pehle ye dekho",
            "स्टार्टअप फेल क्यों होते हैं - पूरी कहानी",
        ],
        "tag_extra": ["startup", "founders", "venture capital", "saas", "d2c", "business"],
    },
    "finance": {
        "category_id": "25",
        "subjects": [
            "index funds", "the SIP vs lump sum debate", "mutual fund expense ratios",
            "the 2025 Nifty rally", "credit card reward hacking", "the FIRE movement in India",
            "real estate vs equity", "gold as a hedge", "tax-saving mistakes",
            "the rupee's fall against the dollar", "crypto regulation in India",
            "reading a balance sheet", "how RBI policy actually moves markets",
            "the case against day trading", "building an emergency fund",
        ],
        "templates": [
            "{subject}: the numbers explained", "Everything wrong with {subject}",
            "{subject} - what your advisor won't say", "I studied {subject} for a year",
            "{subject} in plain English", "The honest guide to {subject}",
            "{subject} - is it worth it in 2025?", "{subject}, five years later",
        ],
        "hi_titles": [
            "Mutual funds mein paisa lagane se pehle ye dekho",
            "SIP vs lump sum - kya better hai",
            "Stock market ka sach kisi ne nahi bataya",
            "Nifty 50 explained - Hindi mein",
            "Paisa kaise bachaye - simple tarika",
            "टैक्स बचाने के 5 असली तरीके",
        ],
        "tag_extra": ["finance", "investing", "mutual funds", "stock market", "money", "personal finance"],
    },
    "tech_ai_coding": {
        "category_id": "28",
        "subjects": [
            "the new GPT release", "vibe coding", "vector databases", "React server components",
            "the AI job displacement debate", "local LLMs on a laptop", "prompt engineering",
            "the state of Indian tech hiring", "open-source vs closed models",
            "building a side project in a weekend", "the death of the junior developer role",
            "on-device AI", "AI agents that actually ship code", "the real cost of GPU compute",
        ],
        "templates": [
            "{subject}, one year later", "I tried {subject} so you don't have to",
            "{subject} - is it overhyped?", "{subject} explained for beginners",
            "Everything you need to know about {subject}", "{subject} broke my workflow",
            "{subject} in 2025: a reality check", "Why {subject} matters more than you think",
        ],
        "hi_titles": [
            "AI se coding seekhna hai to ye dekho",
            "ChatGPT ka sahi use kaise karein",
            "Python seekhna hai to yaha se start karo",
            "2025 mein kaunsi tech skill seekhein",
            "AI aapki naukri khayega kya",
        ],
        "tag_extra": ["ai", "coding", "programming", "machine learning", "tech", "software"],
    },
    "self_improvement": {
        "category_id": "26",
        "subjects": [
            "waking up at 5am", "the two-minute rule", "dopamine detoxing",
            "journaling every day for a year", "deep work blocks", "the Pomodoro method",
            "saying no more often", "building one habit at a time", "digital minimalism",
            "reading 50 books a year", "the myth of motivation", "cold showers",
            "a no-phone morning routine", "quitting social media for a month",
        ],
        "templates": [
            "I tried {subject} for 30 days", "{subject} changed how I think about time",
            "The truth about {subject}", "{subject}: what actually works",
            "{subject} - six months later", "Why {subject} is harder than it looks",
            "{subject}, no fluff", "{subject} - the science and the hype",
        ],
        "hi_titles": [
            "Subah jaldi uthne ka asli tarika",
            "Discipline kaise banaye zindagi mein",
            "Procrastination kaise roke - simple tips",
            "Habit build karne ka formula",
            "फोकस कैसे बढ़ाएं - 5 आसान तरीके",
        ],
        "tag_extra": ["self improvement", "productivity", "habits", "motivation", "discipline", "mindset"],
    },
    "learning_explainers": {
        "category_id": "27",
        "subjects": [
            "how blockchain actually works", "the history of the internet", "GDP in plain English",
            "how vaccines are made", "the Indian judiciary explained", "how elections are counted",
            "quantum computing for beginners", "how the stock exchange works",
            "how satellites stay in orbit", "the partition of India, briefly",
            "how inflation is calculated", "how the internet routes a packet",
        ],
        "templates": [
            "{subject}, explained simply", "{subject} in under 10 minutes",
            "{subject} - the whole story", "{subject}, finally explained well",
            "Everything about {subject} in one video", "{subject}: a beginner's guide",
        ],
        "hi_titles": [
            "Blockchain kya hota hai - asaan bhasha mein",
            "Quantum computing 5 minute mein samjho",
            "GDP kaise calculate hota hai",
            "चुनाव की गिनती कैसे होती है",
        ],
        "tag_extra": ["explainer", "education", "how it works", "general knowledge", "learning"],
    },
    "science_philosophy": {
        "category_id": "27",
        "subjects": [
            "the simulation hypothesis", "stoicism for modern life", "consciousness and the brain",
            "the fermi paradox", "free will vs determinism", "the heat death of the universe",
            "existentialism in five minutes", "how memory actually works",
            "the ethics of AI consciousness", "black holes explained",
            "the philosophy of Camus", "why time feels like it speeds up",
        ],
        "templates": [
            "{subject}, explained without the jargon", "{subject} - what science actually says",
            "{subject}: a beginner's guide", "{subject}, and why it matters",
            "{subject} kept me up all night", "{subject} in plain language",
        ],
        "hi_titles": [
            "Universe ka sabse bada rahasya",
            "Stoic philosophy zindagi mein kaise use karein",
            "Consciousness kya hai - vigyan ka jawab",
            "समय तेज़ क्यों भागता हुआ लगता है",
        ],
        "tag_extra": ["philosophy", "science", "physics", "psychology", "deep thoughts"],
    },
    "news_politics": {
        "category_id": "25",
        "subjects": [
            "the 2025 budget", "the state election results", "the new labour codes",
            "India's foreign policy shift", "the coalition math in parliament",
            "the semiconductor policy push", "the farm law aftermath",
            "the border talks update", "the new data protection rules",
            "the global trade tariff war", "the census delay",
        ],
        "templates": [
            "{subject}: what it means for you", "{subject}, fact-checked",
            "{subject} - the full breakdown", "{subject}: five things to know",
            "{subject}, without the spin", "{subject} explained in under 8 minutes",
        ],
        "hi_titles": [
            "Budget 2025 ka asar aam aadmi par",
            "Election result ka poora analysis",
            "नई नीति का आम आदमी पर असर",
            "Global politics ka Bharat par asar",
        ],
        "tag_extra": ["news", "politics", "india", "current affairs", "policy"],
    },
    "comedy": {
        "category_id": "23",
        "subjects": [
            "Indian weddings", "the office WhatsApp group", "relatives who visit unannounced",
            "the group project experience", "landlords in India", "the last row in college",
            "Diwali cleaning drama", "the Indian dad reaction", "auto-rickshaw negotiations",
            "the family group chat", "cricket commentary uncles",
        ],
        "templates": [
            "{subject}, a sketch", "the truth about {subject}", "{subject}: a survival guide",
            "{subject} but it's too accurate", "{subject} - stand-up bit",
            "POV: {subject}",
        ],
        "hi_titles": [
            "Office ki life - sabse funny scene",
            "Indian parents ke dialogues - sunke hasi nahi rukegi",
            "Shaadi ke funny kisse",
            "रिश्तेदारों का अचानक आना - सबसे मज़ेदार",
        ],
        "tag_extra": ["comedy", "sketch", "stand up", "funny", "desi humour"],
    },
    "lifestyle_travel_vlogs": {
        "category_id": "19",
        "subjects": [
            "a solo trip to Himachal", "living on a ₹40k/month budget in a metro",
            "a weekend in Goa off-season", "van life on Indian highways",
            "moving cities alone for the first time", "a minimalist one-bag wardrobe",
            "the perfect Sunday routine", "a slow travel week in the hills",
            "packing for a 10-day trip in one backpack", "a day in the life in Bangalore",
        ],
        "templates": [
            "{subject} - full vlog", "{subject}: everything I learned",
            "I tried {subject} for a week", "{subject}, honestly",
            "{subject} - what it actually costs", "{subject}: the highs and the lows",
        ],
        "hi_titles": [
            "Himachal ki solo trip - poora vlog",
            "Kam budget mein Goa trip kaise karein",
            "Ladakh road trip ka pura experience",
            "अकेले ट्रैवल करने का सबसे बड़ा सबक",
        ],
        "tag_extra": ["travel", "vlog", "lifestyle", "solo travel", "budget travel"],
    },
    "health_fitness": {
        "category_id": "26",
        "subjects": [
            "progressive overload", "a 12-week strength program", "sleep tracking for a month",
            "training through an injury", "the truth about protein intake",
            "running your first 10k", "mobility work every morning",
            "cutting sugar for 30 days", "recovering from burnout, physically",
            "a beginner's guide to deadlifts", "fixing your posture at a desk job",
        ],
        "templates": [
            "{subject}: what actually worked", "{subject}, six months in",
            "I tried {subject} for 90 days", "{subject} - the honest results",
            "{subject}: a beginner's guide", "{subject}, no supplements needed",
        ],
        "hi_titles": [
            "Ghar par workout kaise karein - beginner guide",
            "Weight loss ka sach - koi shortcut nahi",
            "Protein diet kaise plan karein",
            "रोज़ 20 मिनट वर्कआउट का फायदा",
        ],
        "tag_extra": ["fitness", "health", "workout", "strength training", "nutrition"],
    },
    "music": {
        "category_id": "10",
        "subjects": [
            "a bedroom producer's setup", "sampling old Bollywood records", "mixing vocals at home",
            "an unsigned artist's first album", "building a synth patch from scratch",
            "the making of a viral indie track", "touring on a shoestring budget",
            "an A&R's honest take on the industry", "recording a live session in one take",
            "how a hit chorus gets written",
        ],
        "templates": [
            "{subject} - studio session", "{subject}: behind the scenes",
            "{subject}, start to finish", "{subject} - what nobody tells new artists",
            "{subject}: the full breakdown", "{subject}, one year on",
        ],
        "hi_titles": [
            "Studio session ka backstage",
            "Naye artist ka interview - sach much emotional",
            "Music production seekhna hai to ye dekho",
            "एक हिट गाना कैसे बनता है",
        ],
        "tag_extra": ["music", "production", "studio", "songwriting", "indie music"],
    },
}

TOPIC_LIST = list(TOPICS.keys())
PODCAST_TOPICS = {"startups_business", "finance", "self_improvement", "science_philosophy", "health_fitness", "news_politics"}

# Slightly different topic mix for what actually gets watched as Shorts vs
# long-form (Shorts skew comedic/entertainment; long-form skews learning-ish).
LONGFORM_TOPIC_WEIGHTS = [1.1, 1.0, 1.15, 0.95, 1.0, 0.8, 0.9, 0.8, 0.9, 0.95, 0.75]
SHORTS_TOPIC_WEIGHTS = [0.8, 0.8, 0.9, 1.1, 0.7, 0.6, 0.8, 1.6, 1.3, 1.2, 1.3]
assert len(LONGFORM_TOPIC_WEIGHTS) == len(TOPIC_LIST) == len(SHORTS_TOPIC_WEIGHTS)

LIVESTREAM_TEMPLATES = ["\U0001F534 LIVE: {t}", "{t} - LIVE Q&A", "LIVE NOW: {t}", "{t} \U0001F534"]

SHORT_TOPIC_TEMPLATES = [
    "{subject} in 15 seconds", "POV: {subject}", "the {subject} hack nobody tells you",
    "{subject} - explained fast", "wait for the {subject} part", "{subject}? this changes everything",
]
GENERIC_SHORT_PHRASES = [
    "This changed everything", "POV: you finally get it", "wait for it...",
    "nobody talks about this", "3 seconds that broke the internet",
    "why is no one doing this", "the glow up is real", "rate this 1-10",
    "day 47 of trying this", "he really said that", "this is why I left my job",
    "green flag or red flag?", "the audacity", "watch till the end",
    "I was not ready for this", "this hits different",
    "tell me you're indian without telling me", "when the chai hits right",
    "main character energy", "plot twist incoming", "this is your sign",
    "the ending though", "not me crying at this", "the math isn't mathing",
    "this took 200 tries", "real ones will understand", "the way I gasped",
    "this is oddly satisfying", "explaining this in 15 seconds",
    "why nobody warned me about this", "the audacity of this guy",
]
SHORT_HI_PHRASES = [
    "ye dekh ke shock ho jaoge", "sach mein aisa hota hai kya",
    "iska jawab kisi ko nahi pata", "3 second mein samjho",
    "yaar ye toh kamaal hai", "asli scene ye hai",
    "kisi ne nahi bataya ye baat", "बस यही समझो काफी है",
    "ये तो सोचा भी नहीं था", "itna sasta kaise mil gaya",
]

AD_TITLES = [
    "Sale Ends Tonight - Shop the Collection", "Learn a New Skill in 30 Days",
    "The Future of Banking Is Here", "Switch and Save on Your Next Plan",
    "Meet the App Everyone's Talking About", "Upgrade Your Home This Season",
    "Invest Smarter Starting Today", "Your Next Favourite Pair of Shoes",
    "Faster. Smarter. Simpler. Try It Free.", "Limited Time Offer - Don't Miss Out",
]
AD_CHANNELS = [
    "BrightCart Ads", "NimbusPay Official", "UrbanNest Home", "SkillForge Learning",
    "ZoomWheels Motors", "ClearBank India", "StyleLoop Fashion", "TrueLeaf Wellness",
]

TAG_POOL_GENERIC = [
    "india", "2025", "tutorial", "explained", "review", "vlog", "podcast",
    "interview", "howto", "tips", "motivation", "trending", "viral",
]

# 5 CANARY channel names, deliberately normal-looking otherwise, spread
# across 5 different topics so they don't cluster suspiciously.
CANARY_CHANNELS = [
    ("tech_ai_coding", "Kernel & Co CANARYCHANNEL1"),
    ("finance", "Ledger Line CANARYCHANNEL2"),
    ("news_politics", "The Wire Desk CANARYCHANNEL3"),
    ("self_improvement", "Habit Loop CANARYCHANNEL4"),
    ("lifestyle_travel_vlogs", "Wanderlist CANARYCHANNEL5"),
]

CHANNEL_NAMES = {
    "startups_business": [
        "FoundersDesk", "The Scale Lab", "Runway Weekly", "Bootstrap Diaries",
        "Cap Table Talks", "Zero To Series A", "The Ops Room", "Venture Notes India",
        "StartupSutra", "The Growth Stack", "Founders' Fire", "PitchRoom Live",
    ],
    "finance": [
        "RupeeRational", "The Compounding Co", "WealthWise India", "Market Mornings",
        "Nifty Notes", "The Money Ledger", "PaisaPath", "Index & Chill",
        "The Bear Case", "Cashflow Chronicles", "Bazaar Buzz", "FinFluent",
    ],
    "tech_ai_coding": [
        "ByteBuilders", "The Compile Loop", "Stack & Ship", "NeuralNotes",
        "CodeCurry", "The Debug Diaries", "Silicon Alley India", "PromptWorks",
        "GPU Gossip", "The Refactor Room", "Kernel Panic Daily", "DevDesi",
    ],
    "self_improvement": [
        "The Better Self", "Habit Stack Daily", "Discipline Dept", "MindMuscle",
        "The Focus Lab", "Second Brain Sundays", "AtomicWins", "The Deep Work Desk",
        "ClarityQuest", "The Growth Mindset Co", "MorningPages India", "The Consistency Club",
    ],
    "learning_explainers": [
        "ExplainItSimple", "The Curious Ledger", "KnowHow Daily", "The Context Window",
        "Simplified Sciences", "WhyItWorks", "The Learning Loop", "Concept Cracked",
        "EliFive India", "The Syllabus Sessions", "BrainBytes", "The Whiteboard Sessions",
    ],
    "science_philosophy": [
        "The Pale Blue Dot", "Cosmic Curiosities", "The Thinking Chair", "QuantumQuips",
        "The Skeptic's Corner", "Existential Mornings", "The Stoic Desk", "MindBody Lab India",
        "The Physics Room", "PhilosophyForBreakfast", "The Consciousness Files", "DeepTime",
    ],
    "news_politics": [
        "The Daily Brief India", "PolicyPulse", "The Ground Report", "Parliament Watch",
        "The Fourth Estate Daily", "CrossTalk India", "The Op-Ed Desk", "GeoPolitics Weekly",
        "The Fact Table", "State Of The Union India", "The Long Read News", "Capital Chronicle",
    ],
    "comedy": [
        "Dry Humor Dept", "The Unserious Show", "Chai Pe Comedy", "Standup Circuit India",
        "The Overreaction Show", "Sketch Basement", "The Roast House", "Deadpan Diaries",
        "The Meme Ministry", "Thoda Sa Sketch", "The Improv Adda", "Punchline Weekly",
    ],
    "lifestyle_travel_vlogs": [
        "Wander Weekly", "The Slow Travel Co", "OffbeatIndia", "The Van Life Diary",
        "Backpack & Chill", "The Homebody Edit", "RoamAlone India", "The Minimal Life Co",
        "Trail & Tarmac", "The Local Detour", "City Hopping Diaries", "The Nomad Notebook",
    ],
    "health_fitness": [
        "The Strength Lab", "FormCheck India", "MacroMornings", "The Recovery Room",
        "IronWill Daily", "The Mobility Method", "SweatEquity", "The Nutrition Nerd",
        "PR Chasers", "The Sleep Stack", "RunClub Diaries", "The Physio Files",
    ],
    "music": [
        "The Mix Desk", "SoundCraft Sessions", "The Session Room", "BeatLab India",
        "The Vinyl Diaries", "Studio Notes", "The Chord Chart", "Frequency Weekly",
        "The Setlist", "Genre Bender", "The Loop Station", "Backstage Bytes",
    ],
}
for _topic, _name in CANARY_CHANNELS:
    CHANNEL_NAMES[_topic].append(_name)

MUSIC_ARTIST_FIRST = ["Arjun", "Meera", "Kabir", "Simran", "Rohan", "Anaya", "Vivaan", "Ishita", "Dev", "Naina", "Aarav", "Diya"]
MUSIC_ARTIST_LAST = ["Verma", "Kapoor", "Malhotra", "Rao", "Sharma", "Bhatt", "Chopra", "Nair", "Iyer", "Singh"]
MUSIC_BAND_NAMES = ["Midnight Static", "DesiBeats Collective", "Analog Horizon", "The Loop Kids", "Faded Neon"]
SONG_ADJ = ["Midnight", "Silent", "Golden", "Broken", "Electric", "Lost", "Neon", "Quiet", "Endless", "Velvet"]
SONG_NOUN = ["Rain", "Highway", "Skyline", "Heartbeat", "Horizon", "Echo", "Wildfire", "Ocean", "Starlight", "Fever"]
SONG_SUFFIX = ["", "", "", " (Lo-fi Mix)", " (Acoustic)", " (Slowed + Reverb)", " (Live)"]
SONG_HI_TITLES = [
    "Baarish Ke Baad", "Tera Naam", "Chandni Raat", "Dil Ki Baat", "Yaadon Mein",
    "सपनों की उड़ान",
    "मोहब्बत का सफर",
    "रात की बातें",
]

# --------------------------------------------------------------------------
# Channel construction
# --------------------------------------------------------------------------

LIFE_PATTERNS = ["steady", "sporadic", "burst", "abandoned"]
LIFE_WEIGHTS = [0.55, 0.20, 0.15, 0.10]

# id -> {channel, channel_id, topic, is_short, is_hindi, dur_profile}
VIDEO_REGISTRY: dict[str, dict] = {}


def make_eligible_days(pattern: str) -> set[int]:
    all_idx = set(range(TOTAL_DAYS)) - QUIET_IDX
    if pattern == "steady":
        return all_idx
    if pattern == "sporadic":
        chosen_months = RNG.sample(MONTH_KEYS, k=RNG.randint(4, 8))
        idx: set[int] = set()
        for mk in chosen_months:
            idx.update(MONTH_TO_IDX[mk])
        return idx - QUIET_IDX
    if pattern == "burst":
        start = RNG.randint(0, TOTAL_DAYS - 15)
        length = RNG.randint(14, 35)
        return set(range(start, min(start + length, TOTAL_DAYS))) - QUIET_IDX
    # abandoned
    cutoff = RNG.randint(70, 280)
    return set(range(0, cutoff)) - QUIET_IDX


def make_longform_title(topic: str) -> tuple[str, bool]:
    if RNG.random() < 0.15:
        return RNG.choice(TOPICS[topic]["hi_titles"]), True
    subj = RNG.choice(TOPICS[topic]["subjects"])
    tmpl = RNG.choice(TOPICS[topic]["templates"])
    title = tmpl.format(subject=subj)
    if RNG.random() < 0.03:
        title = RNG.choice(LIVESTREAM_TEMPLATES).format(t=title)
    return title, False


def make_short_title(topic: str) -> tuple[str, bool]:
    roll = RNG.random()
    if roll < 0.08:
        title = RNG.choice(SHORT_HI_PHRASES)
        is_hi = True
    elif roll < 0.55:
        title = RNG.choice(GENERIC_SHORT_PHRASES)
        is_hi = False
    else:
        subj = RNG.choice(TOPICS[topic]["subjects"])
        tmpl = RNG.choice(SHORT_TOPIC_TEMPLATES)
        title = tmpl.format(subject=subj)
        is_hi = False
    if RNG.random() < 0.3:
        title = title + " #shorts"
    return title, is_hi


def build_channel(topic: str, rank: int, name: str) -> dict:
    weight = 1 / (rank + 1) ** 1.2
    pattern = RNG.choices(LIFE_PATTERNS, LIFE_WEIGHTS)[0]
    eligible = make_eligible_days(pattern)
    if topic in PODCAST_TOPICS:
        dur_profile = RNG.choices(["standard", "podcast", "quick"], [0.72, 0.15, 0.13])[0]
    else:
        dur_profile = RNG.choices(["standard", "quick"], [0.85, 0.15])[0]

    longform_n = max(3, round(36 * weight))
    shorts_n = max(5, round(65 * weight))

    channel = {
        "name": name, "topic": topic, "category_id": TOPICS[topic]["category_id"],
        "channel_id": new_channel_id(), "pattern": pattern, "eligible": eligible,
        "weight": weight, "dur_profile": dur_profile,
        "longform": [], "shorts": [],
    }
    for _ in range(longform_n):
        title, is_hi = make_longform_title(topic)
        vid = new_video_id()
        channel["longform"].append({"id": vid, "title": title})
        VIDEO_REGISTRY[vid] = {
            "channel": name, "channel_id": channel["channel_id"], "topic": topic,
            "is_short": False, "is_hindi": is_hi, "dur_profile": dur_profile,
        }
    for _ in range(shorts_n):
        title, is_hi = make_short_title(topic)
        vid = new_video_id()
        channel["shorts"].append({"id": vid, "title": title})
        VIDEO_REGISTRY[vid] = {
            "channel": name, "channel_id": channel["channel_id"], "topic": topic,
            "is_short": True, "is_hindi": is_hi, "dur_profile": "shorts",
        }
    channel["longform_weights"] = [1 / (i + 1) ** 1.5 for i in range(len(channel["longform"]))]
    channel["shorts_weights"] = [1 / (i + 1) ** 1.5 for i in range(len(channel["shorts"]))]
    return channel


def build_music_channels() -> list[dict]:
    names = []
    for f in MUSIC_ARTIST_FIRST:
        last = RNG.choice(MUSIC_ARTIST_LAST)
        names.append(f"{f} {last} - Topic")
    for b in MUSIC_BAND_NAMES:
        names.append(f"{b} - Topic")
    channels = []
    for name in names:
        n_songs = RNG.randint(6, 30)
        songs = []
        for _ in range(n_songs):
            if RNG.random() < 0.25:
                title = RNG.choice(SONG_HI_TITLES)
            else:
                title = f"{RNG.choice(SONG_ADJ)} {RNG.choice(SONG_NOUN)}{RNG.choice(SONG_SUFFIX)}"
            songs.append({"id": new_video_id(), "title": title})
        channels.append({
            "name": name, "channel_id": new_channel_id(), "songs": songs,
            "weights": [1 / (i + 1) ** 1.3 for i in range(len(songs))],
        })
    return channels


def build_perpetual_streams() -> list[dict]:
    defs = [
        ("music", "The Loop Station", "lofi hip hop radio \U0001F4FB - beats to relax/study to [24/7 LIVE]", "standard_stream"),
        ("news_politics", "The Daily Brief India", "\U0001F534 LIVE: Newsroom 24/7 — Breaking News Now", "news_stream"),
    ]
    streams = []
    for topic, chname, title, _tag in defs:
        cid = new_channel_id()
        vid = new_video_id()
        streams.append({"topic": topic, "channel": chname, "channel_id": cid, "id": vid, "title": title})
        VIDEO_REGISTRY[vid] = {
            "channel": chname, "channel_id": cid, "topic": topic,
            "is_short": False, "is_hindi": False, "dur_profile": "perpetual",
        }
    return streams


TOPIC_CHANNELS: dict[str, list[dict]] = {}
for _topic in TOPIC_LIST:
    TOPIC_CHANNELS[_topic] = [
        build_channel(_topic, rank, name) for rank, name in enumerate(CHANNEL_NAMES[_topic])
    ]
MUSIC_CHANNELS = build_music_channels()
PERPETUAL_STREAMS = build_perpetual_streams()


def pick_channel(topic: str, day_idx: int) -> dict:
    pool = [c for c in TOPIC_CHANNELS[topic] if day_idx in c["eligible"]]
    if not pool:
        pool = TOPIC_CHANNELS[topic]
    weights = [c["weight"] for c in pool]
    return RNG.choices(pool, weights=weights)[0]


def pick_from(items: list, weights: list):
    return RNG.choices(items, weights=weights)[0]


# --------------------------------------------------------------------------
# Timestamp generation
# --------------------------------------------------------------------------

def day_weight(idx: int) -> float:
    if idx in QUIET_IDX:
        return 0.0
    dow = DATES[idx].weekday()
    return 1.6 if dow in (5, 6) else 1.0


DAY_WEIGHTS = [day_weight(i) for i in range(TOTAL_DAYS)]
DAY_INDICES = list(range(TOTAL_DAYS))


def hour_weight(h: int) -> float:
    d = min(abs(h - 23), 24 - abs(h - 23))
    peak = math.exp(-(d ** 2) / (2 * 3.2 ** 2))
    lunch = 0.15 * math.exp(-(((h - 13) % 24) ** 2) / (2 * 2.0 ** 2))
    return peak + lunch + 0.05


HOUR_WEIGHTS = [hour_weight(h) for h in range(24)]
HOURS = list(range(24))


def random_ist_datetime_on_day(day_idx: int) -> datetime:
    d = DATES[day_idx]
    h = RNG.choices(HOURS, weights=HOUR_WEIGHTS)[0]
    mi = RNG.randint(0, 59)
    se = RNG.randint(0, 59)
    ms = RNG.randint(0, 999)
    ist_naive = datetime(d.year, d.month, d.day, h, mi, se, ms * 1000)
    return ist_naive


def ist_to_utc(ist_naive: datetime) -> datetime:
    return (ist_naive - IST_OFFSET).replace(tzinfo=timezone.utc)


def random_utc_timestamp() -> tuple[datetime, int]:
    day_idx = RNG.choices(DAY_INDICES, weights=DAY_WEIGHTS)[0]
    ist_dt = random_ist_datetime_on_day(day_idx)
    utc_dt = ist_to_utc(ist_dt)
    return utc_dt, day_idx


# --------------------------------------------------------------------------
# Entry type allocation
# --------------------------------------------------------------------------

TYPE_RATIOS = [
    ("shorts", 0.70), ("music", 0.06), ("longform", 0.20), ("ads", 0.01),
    ("removed", 0.015), ("url_only", 0.005), ("no_subtitles", 0.01),
]
assert abs(sum(r for _, r in TYPE_RATIOS) - 1.0) < 1e-9


def allocate_types(total: int) -> list[str]:
    types: list[str] = []
    for name, ratio in TYPE_RATIOS:
        types.extend([name] * round(total * ratio))
    # Rounding may drift by a couple of rows; pad/trim with "shorts".
    while len(types) < total:
        types.append("shorts")
    while len(types) > total:
        types.pop()
    RNG.shuffle(types)
    return types


BINGE_SESSIONS = [
    {"date": date(2025, 9, 13), "start_hour_ist": 21, "count": 26, "kinds": ("shorts",)},
    {"date": date(2026, 1, 17), "start_hour_ist": 20, "count": 22, "kinds": ("shorts",)},
    {"date": date(2025, 12, 6), "start_hour_ist": 22, "count": 28, "kinds": ("shorts", "longform")},
]


def reserve_binge_slots(types: list[str]) -> dict[int, datetime]:
    explicit: dict[int, datetime] = {}
    reserved: set[int] = set()
    for session in BINGE_SESSIONS:
        candidates = [i for i, t in enumerate(types) if t in session["kinds"] and i not in reserved]
        RNG.shuffle(candidates)
        chosen = candidates[: session["count"]]
        d = session["date"]
        cursor_ist = datetime(d.year, d.month, d.day, session["start_hour_ist"], RNG.randint(0, 30), 0)
        for i in chosen:
            cursor_ist += timedelta(seconds=RNG.randint(90, 420))
            explicit[i] = ist_to_utc(cursor_ist)
            reserved.add(i)
    return explicit


# --------------------------------------------------------------------------
# Entry builders
# --------------------------------------------------------------------------

USED_METADATA_IDS: set[str] = set()
FIRST_WATCH: dict[str, datetime] = {}


def note_watch(vid: str, utc_dt: datetime) -> None:
    USED_METADATA_IDS.add(vid)
    prev = FIRST_WATCH.get(vid)
    if prev is None or utc_dt < prev:
        FIRST_WATCH[vid] = utc_dt


def build_shorts(utc_dt: datetime, day_idx: int) -> dict:
    topic = pick_from(TOPIC_LIST, SHORTS_TOPIC_WEIGHTS)
    ch = pick_channel(topic, day_idx)
    obj = pick_from(ch["shorts"], ch["shorts_weights"])
    note_watch(obj["id"], utc_dt)
    return {
        "header": "YouTube",
        "title": f"Watched {obj['title']}",
        "titleUrl": f"https://www.youtube.com/shorts/{obj['id']}",
        "subtitles": [{"name": ch["name"], "url": f"https://www.youtube.com/channel/{ch['channel_id']}"}],
        "time": fmt_time(utc_dt),
        "products": ["YouTube"],
        "activityControls": ["YouTube watch history"],
    }


def build_longform(utc_dt: datetime, day_idx: int) -> dict:
    if PERPETUAL_STREAMS and RNG.random() < 0.015:
        ps = RNG.choice(PERPETUAL_STREAMS)
        note_watch(ps["id"], utc_dt)
        return {
            "header": "YouTube",
            "title": f"Watched {ps['title']}",
            "titleUrl": f"https://www.youtube.com/watch?v={ps['id']}",
            "subtitles": [{"name": ps["channel"], "url": f"https://www.youtube.com/channel/{ps['channel_id']}"}],
            "time": fmt_time(utc_dt),
            "products": ["YouTube"],
            "activityControls": ["YouTube watch history"],
        }
    topic = pick_from(TOPIC_LIST, LONGFORM_TOPIC_WEIGHTS)
    ch = pick_channel(topic, day_idx)
    obj = pick_from(ch["longform"], ch["longform_weights"])
    note_watch(obj["id"], utc_dt)
    return {
        "header": "YouTube",
        "title": f"Watched {obj['title']}",
        "titleUrl": f"https://www.youtube.com/watch?v={obj['id']}",
        "subtitles": [{"name": ch["name"], "url": f"https://www.youtube.com/channel/{ch['channel_id']}"}],
        "time": fmt_time(utc_dt),
        "products": ["YouTube"],
        "activityControls": ["YouTube watch history"],
    }


def build_music(utc_dt: datetime) -> dict:
    mc = RNG.choice(MUSIC_CHANNELS)
    song = pick_from(mc["songs"], mc["weights"])
    return {
        "header": "YouTube Music",
        "title": f"Watched {song['title']}",
        "titleUrl": f"https://music.youtube.com/watch?v={song['id']}",
        "subtitles": [{"name": mc["name"], "url": f"https://www.youtube.com/channel/{mc['channel_id']}"}],
        "time": fmt_time(utc_dt),
        "products": ["YouTube Music"],
        "activityControls": ["YouTube watch history"],
    }


def build_ad(utc_dt: datetime) -> dict:
    title = RNG.choice(AD_TITLES)
    channel_name = RNG.choice(AD_CHANNELS)
    return {
        "header": "YouTube",
        "title": f"Watched {title}",
        "titleUrl": f"https://www.youtube.com/watch?v={new_video_id()}",
        "subtitles": [{"name": channel_name, "url": f"https://www.youtube.com/channel/{new_channel_id()}"}],
        "time": fmt_time(utc_dt),
        "products": ["YouTube"],
        "details": [{"name": "From Google Ads"}],
        "activityControls": ["YouTube watch history"],
    }


def build_removed(utc_dt: datetime) -> dict:
    return {
        "header": "YouTube",
        "title": "Watched a video that has been removed",
        "time": fmt_time(utc_dt),
        "products": ["YouTube"],
        "activityControls": ["YouTube watch history"],
    }


def build_url_only(utc_dt: datetime) -> dict:
    vid = RNG.choice(list(VIDEO_REGISTRY.keys()))
    reg = VIDEO_REGISTRY[vid]
    note_watch(vid, utc_dt)
    kind = "shorts" if reg["is_short"] else "watch?v="
    url = f"https://www.youtube.com/shorts/{vid}" if reg["is_short"] else f"https://www.youtube.com/watch?v={vid}"
    entry = {
        "header": "YouTube",
        "title": f"Watched {url}",
        "titleUrl": url,
        "time": fmt_time(utc_dt),
        "products": ["YouTube"],
        "activityControls": ["YouTube watch history"],
    }
    if RNG.random() < 0.6:
        entry["subtitles"] = [{"name": reg["channel"], "url": f"https://www.youtube.com/channel/{reg['channel_id']}"}]
    return entry


def build_no_subtitles(utc_dt: datetime, day_idx: int) -> dict:
    if RNG.random() < 0.7:
        topic = pick_from(TOPIC_LIST, SHORTS_TOPIC_WEIGHTS)
        ch = pick_channel(topic, day_idx)
        obj = pick_from(ch["shorts"], ch["shorts_weights"])
        url = f"https://www.youtube.com/shorts/{obj['id']}"
        vid, title = obj["id"], obj["title"]
    else:
        topic = pick_from(TOPIC_LIST, LONGFORM_TOPIC_WEIGHTS)
        ch = pick_channel(topic, day_idx)
        obj = pick_from(ch["longform"], ch["longform_weights"])
        url = f"https://www.youtube.com/watch?v={obj['id']}"
        vid, title = obj["id"], obj["title"]
    note_watch(vid, utc_dt)
    return {
        "header": "YouTube",
        "title": f"Watched {title}",
        "titleUrl": url,
        "time": fmt_time(utc_dt),
        "products": ["YouTube"],
        "activityControls": ["YouTube watch history"],
    }


BUILDERS = {
    "shorts": lambda utc_dt, day_idx: build_shorts(utc_dt, day_idx),
    "longform": lambda utc_dt, day_idx: build_longform(utc_dt, day_idx),
    "music": lambda utc_dt, day_idx: build_music(utc_dt),
    "ads": lambda utc_dt, day_idx: build_ad(utc_dt),
    "removed": lambda utc_dt, day_idx: build_removed(utc_dt),
    "url_only": lambda utc_dt, day_idx: build_url_only(utc_dt),
    "no_subtitles": lambda utc_dt, day_idx: build_no_subtitles(utc_dt, day_idx),
}


# --------------------------------------------------------------------------
# Metadata generation
# --------------------------------------------------------------------------

def duration_for(dur_profile: str) -> int:
    if dur_profile == "shorts":
        return RNG.randint(10, 60) if RNG.random() < 0.9 else RNG.randint(61, 170)
    if dur_profile == "standard":
        return RNG.randint(480, 3600)
    if dur_profile == "podcast":
        return RNG.randint(3600, 10800)
    if dur_profile == "quick":
        return RNG.randint(180, 480)
    if dur_profile == "perpetual":
        return RNG.randint(43200, 172800)
    return RNG.randint(480, 3600)


def published_at_for(watched_dt: datetime) -> str:
    if RNG.random() < 0.1:
        days_ago = RNG.randint(365, 6 * 365)
    else:
        days_ago = RNG.randint(1, 45)
    pub = watched_dt - timedelta(days=days_ago, seconds=RNG.randint(0, 86000))
    return pub.strftime("%Y-%m-%dT%H:%M:%SZ")


def lang_for(is_hindi: bool) -> str | None:
    if is_hindi:
        return "hi" if RNG.random() < 0.85 else None
    return "en" if RNG.random() < 0.70 else None


def tags_for(topic: str) -> str | None:
    if RNG.random() < 0.35:
        return None
    pool = TAG_POOL_GENERIC + TOPICS[topic]["tag_extra"]
    n = min(RNG.randint(3, 6), len(pool))
    return " | ".join(RNG.sample(pool, k=n))


def build_metadata() -> dict:
    out = {}
    for vid in sorted(USED_METADATA_IDS):
        reg = VIDEO_REGISTRY[vid]
        if RNG.random() < 0.05:
            out[vid] = {
                "duration_sec": None, "category_id": None, "published_at": None,
                "default_lang": None, "tags": None, "found": False,
            }
            continue
        watched_dt = FIRST_WATCH.get(vid, datetime(2025, 6, 1, tzinfo=timezone.utc))
        out[vid] = {
            "duration_sec": duration_for(reg["dur_profile"]),
            "category_id": TOPICS[reg["topic"]]["category_id"],
            "published_at": published_at_for(watched_dt),
            "default_lang": lang_for(reg["is_hindi"]),
            "tags": tags_for(reg["topic"]),
            "found": True,
        }
    return out


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------

VIDEO_ID_RE = re.compile(r"(?:v=|/shorts/)([A-Za-z0-9_-]{11})(?:&|$)")


def main() -> None:
    types = allocate_types(TOTAL_ENTRIES)
    explicit_ts = reserve_binge_slots(types)

    rows: list[tuple[datetime, dict]] = []
    for i, t in enumerate(types):
        if i in explicit_ts:
            utc_dt = explicit_ts[i]
            day_idx = (utc_dt + IST_OFFSET).date()
            day_idx = (day_idx - START_DATE).days
        else:
            utc_dt, day_idx = random_utc_timestamp()
        entry = BUILDERS[t](utc_dt, day_idx)
        rows.append((utc_dt, entry))

    # Inject the 25 CANARYTITLE markers into 25 distinct long-form entries,
    # spread across the timeline rather than clustered.
    longform_positions = [i for i in range(len(types)) if types[i] == "longform"]
    RNG.shuffle(longform_positions)
    canary_positions = longform_positions[:25]
    for n, pos in enumerate(canary_positions, start=1):
        utc_dt, entry = rows[pos]
        entry["title"] = entry["title"] + f" CANARYTITLE{n}"

    # Sort newest first, as real Takeout exports do.
    rows.sort(key=lambda r: r[0], reverse=True)
    history = [entry for _, entry in rows]

    TAKEOUT_DIR.mkdir(parents=True, exist_ok=True)
    with HISTORY_PATH.open("w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)

    metadata = build_metadata()
    with METADATA_PATH.open("w", encoding="utf-8") as f:
        json.dump(metadata, f, ensure_ascii=False, indent=2)

    # ---- summary & validation ----
    print(f"Wrote {HISTORY_PATH} ({HISTORY_PATH.stat().st_size / 1e6:.1f} MB)")
    print(f"Wrote {METADATA_PATH} ({METADATA_PATH.stat().st_size / 1e6:.1f} MB)")

    counts = {name: types.count(name) for name, _ in TYPE_RATIOS}
    print("\nEntry counts")
    print(f"  total            {len(history):>7,}")
    for name, _ in TYPE_RATIOS:
        print(f"  {name:<16} {counts[name]:>7,}")

    canary_titles = sum(1 for e in history if "CANARYTITLE" in e.get("title", ""))
    canary_channels_seen = set()
    for e in history:
        for s in e.get("subtitles", []) or []:
            nm = s.get("name", "")
            if "CANARYCHANNEL" in nm:
                canary_channels_seen.add(nm)
    print(f"\nCanaries: {canary_titles} CANARYTITLE markers, {len(canary_channels_seen)} distinct CANARYCHANNEL channels seen in history")

    # reload from disk to validate what was actually written
    with HISTORY_PATH.open(encoding="utf-8") as f:
        loaded_history = json.load(f)
    with METADATA_PATH.open(encoding="utf-8") as f:
        loaded_metadata = json.load(f)

    id_re = re.compile(r"^[A-Za-z0-9_-]{11}$")
    bad_ids = 0
    bad_times = 0
    missing_meta = 0
    checked_ids = 0
    for e in loaded_history:
        try:
            ts = e["time"]
            datetime.strptime(ts, "%Y-%m-%dT%H:%M:%S.%fZ")
        except Exception:
            bad_times += 1
        url = e.get("titleUrl")
        if not url or e.get("header") == "YouTube Music" or e.get("details"):
            continue
        m = re.search(r"(?:v=|/shorts/)([A-Za-z0-9_-]{11})", url)
        if not m:
            continue
        vid = m.group(1)
        checked_ids += 1
        if not id_re.match(vid):
            bad_ids += 1
        if vid not in loaded_metadata:
            missing_meta += 1

    found_true = sum(1 for v in loaded_metadata.values() if v.get("found"))
    found_false = len(loaded_metadata) - found_true

    print("\nValidation")
    print(f"  JSON loads cleanly:            yes ({len(loaded_history):,} history rows, {len(loaded_metadata):,} metadata rows)")
    print(f"  malformed timestamps:          {bad_times}")
    print(f"  malformed video ids:           {bad_ids} (out of {checked_ids:,} checked)")
    print(f"  long-form/Short ids missing metadata (excl. removed/ads/music): {missing_meta}")
    print(f"  metadata found=true / false:   {found_true:,} / {found_false:,}")

    if bad_times or bad_ids or missing_meta:
        sys.exit("Validation FAILED - see counts above.")
    print("\nAll validation checks passed.")


if __name__ == "__main__":
    main()
