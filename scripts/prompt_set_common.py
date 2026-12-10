"""Word lists, patterns and small helpers shared by the scripts that build the prompt set."""
from __future__ import annotations

import collections
import hashlib
import re
from pathlib import Path


NAME_IN_LINE_MIN_LEN = 2


PHONE_LINE = re.compile(r"\b(answer the phone|pick up the phone|pick up,|hello\?|on the line|can you hear me|hang up|call me back|i'm calling|you're on speaker)\b", re.I)


PHONE_ACTION = re.compile(r"\b(phone to (his|her) ear|into the phone|into (his|her) phone|dials|dialing|answers the (phone|call)|on the phone|speakerphone|video call|picks up the phone|hangs up)\b", re.I)


DICT_WORDS = set(w.strip().lower() for w in open("/usr/share/dict/words", encoding="utf-8", errors="ignore")) if Path("/usr/share/dict/words").exists() else set()


SETTING_FAMILIES = [  # (family, regex over the scene heading)
    ("hospital", r"hospital|\bward\b|clinic|operating|delivery room|icu|emergency|consultation|doctor's office|infirmary|nurses"),
    ("bedroom", r"bedroom|bedchamber|dormitory|dorm room"),
    ("home", r"living room|apartment|house|home|villa|residence|mansion|kitchen|dining room|study|bathroom|hallway|attic|basement|cottage|hut|cabin|balcony|flat\b"),
    ("office", r"office|conference|boardroom|meeting room|company|headquarters|lobby of|cubicle|workspace|studio"),
    ("street", r"street|roadside|alley|sidewalk|crosswalk|parking|bus stop|road\b|plaza|square|entrance|gate|compound|intersection|bridge|overpass"),
    ("restaurant", r"restaurant|caf[eé]|coffee|diner|bar\b|ktv|banquet|tea ?house|canteen|cafeteria|pub\b|night ?club|lounge|tavern|inn\b"),
    ("wedding", r"wedding|church|chapel|ceremony|ballroom"),
    ("palace", r"palace|throne|imperial|chamber|court\b|ancestral|manor|pavilion|temple|shrine|hall\b|courtyard|estate|sect|academy|tent|camp\b|battlefield|prison cell|dungeon"),
    ("vehicle", r"\bcar\b|sedan|limousine|taxi|train|bus\b|van\b|truck|plane|yacht|boat|helicopter|helipad|garage|cockpit|carriage"),
    ("hotel", r"hotel|suite|motel|resort|spa"),
    ("industrial", r"warehouse|factory|workshop|construction|dock|pier|rooftop|parking garage|mine\b|quarry|shipyard|plant\b"),
    ("nature", r"forest|park|river|lake|cave|mountain|cemetery|garden|beach|cliff|field|farm|countryside|woods|hill|valley|village|orchard|graveyard|sea\b|shore"),
    ("public_building", r"courtroom|police|interrogation|station|airport|bank\b|school|classroom|university|campus|library|museum|gallery|theater|theatre|auditorium|stage|gym|club|arena|stadium|hospital lobby|mall|shop|store|market|boutique|salon|pharmacy|funeral|mourning|morgue|lab\b|laboratory|exhibition|showroom|office building"),
]


TROPE_KEYWORDS = {  # title + description, lowercase; word-boundary prefix match; FIRST class in TROPE_PRIORITY with a hit wins
    "Time Travel & Rebirth": [
        "reborn", "rebirth", "reincarnat", "transmigrat", "time travel", "time-travel", "travels back", "traveled back",
        "travels through time", "travel through time", "through time", "time-slip", "crossed over to",
        "travelled back", "past life", "previous life", "wakes up in", "woke up in", "goes back in time", "back in time",
        "sent back", "regress", "returns to the day", "future self", "relive", "start over", "do-over", "back to the past",
        "another world", "transported", "time loop", "time-jump", "time jump", "1978", "years in the past", "years earlier",
    ],
    "Ancient Court Intrigue": [
        "ancient", "palace", "emperor", "empress", "concubine", "consort", "prince", "princess", "dynasty", "imperial",
        "harem", "eunuch", "throne", "royal", "kingdom", "sect", "cultivat", "immortal", "martial", "magistrate",
        "courtesan", "dowager", "regent", "crown", "sword", "bandit", "monk", "warlord", "general's", "nobleman", "noblewoman",
    ],
    "Suspense & Thriller": [
        "murder", "kill", "kidnap", "missing", "disappear", "detective", "police", "investigat", "crime", "criminal",
        "suspect", "mystery", "conspiracy", "trapped", "hostage", "poison", "assassin", "stalker", "blackmail", "evidence",
        "serial", "horror", "ghost", "haunted", "hacker", "cyberattack", "dead body", "corpse", "cult", "trafficker",
        "ransom", "cover-up", "escape room", "locked in", "interrogat", "abduct", "sabotage",
    ],
    "Corporate & Business War": [
        "company", "companies", "corporat", "boardroom", "board", "shareholder", "shares", "acquisition", "merger", "investor",
        "bankrupt", "takeover", "startup", "group", "tycoon", "conglomerate", "bid", "competitor", "rival firm",
        "stock", "franchise", "entrepreneur", "family business", "business", "empire", "chairman", "executive",
        "tender", "factory owner", "firm", "enterprise", "corporation", "ceo of", "president of", "award", "industry",
    ],
    "Underdog Comeback": [
        "hidden identity", "true identity", "secret identity", "real identity", "turns out to be", "turn out to be",
        "actually a", "actually the", "secretly", "disguis", "humiliat", "look down", "looked down", "looks down", "despise",
        "underestimat", "son-in-law", "mocked", "comeback", "revenge", "slap", "prove", "rise", "heir", "overnight",
        "divorce", "ex-husband", "ex-wife", "regret", "intern", "janitor", "delivery", "security guard", "cleaner", "waiter",
        "nobody", "loser", "useless", "trash", "big shot", "counterattack", "war god", "inherit", "poor",
        "rags", "ridicul", "scorn", "belittl", "underdog", "down on his luck", "down on her luck", "fallen",
    ],
    "Social Realism": [
        "hospital", "doctor", "nurse", "surgery", "illness", "terminal", "cancer", "patient", "pregnan", "workplace",
        "overtime", "fired", "laid off", "salary", "wage", "migrant", "construction", "mother-in-law", "in-laws", "filial",
        "elderly", "caregiver", "custody", "single mother", "adopt", "orphan", "tuition", "education", "debt", "loan",
        "poverty", "rent", "evict", "school", "bully", "village", "rural", "countryside", "accident", "organ", "kidney",
        "donor", "blood", "disabled", "dementia", "medical", "gambling", "abusive", "collects trash", "teacher", "student",
        "exam", "scholarship", "worker", "father", "mother", "daughter", "son", "family",
    ],
    "Sweet Romance": [
        "love", "romance", "romantic", "marriage", "married", "marry", "wedding", "bride", "groom", "fianc", "boyfriend",
        "girlfriend", "crush", "date", "dating", "kiss", "reunite", "reconcil", "childhood sweetheart", "pursue", "confess",
        "propos", "honeymoon", "heart", "sweet", "husband", "wife", "affair", "mistress", "cheat", "lover",
        "jealous", "couple", "engagement", "ex-", "stepsister", "suitor", "blind date", "newlywed", "divorc",
    ],
}


TROPE_PRIORITY = ["Time Travel & Rebirth", "Ancient Court Intrigue", "Suspense & Thriller", "Corporate & Business War",
                  "Underdog Comeback", "Social Realism", "Sweet Romance"]


FEMALE_ROLE = re.compile(r"\b(Mother|Mom|Mum|Mama|Wife|Girlfriend|Empress|Princess|Queen|Concubine|Consort|Mrs|Miss|Madam|Madame|"
                         r"Lady|Aunt|Auntie|Grandmother|Grandma|Daughter|Sister|Woman|Girl|Maid|Handmaiden|Nanny|Bride|Widow|"
                         r"Mother-In-Law|Sister-In-Law|Daughter-In-Law|Stepmother|Niece|Female|Ms|Actress|Waitress|Hostess|Nun|Heiress)\b")


MALE_ROLE = re.compile(r"\b(Father|Dad|Papa|Husband|Boyfriend|Emperor|Prince|King|Mr|Master|Uncle|Grandfather|Grandpa|Son|Brother|"
                       r"Man|Boy|Butler|Bodyguard|Groom|Widower|Father-In-Law|Brother-In-Law|Son-In-Law|Stepfather|Nephew|Male|"
                       r"Monk|Duke|Lord|Sir|Guy|Dude|Chairman|Crown Prince|Young Master|General|Minister|Eunuch)\b")


def words(text: str) -> int:
    """Whitespace-delimited words, the conventional count (so '9:16' and 'over-the-top' are one word each)."""
    return len(text.split())


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def setting_family(heading: str) -> str:
    h = heading.lower()
    for fam, rx in SETTING_FAMILIES:
        if re.search(rx, h):
            return fam
    return "other"


def kw_hits(text: str, kws: list[str]) -> list[str]:
    """Word-boundary prefix match: 'heir' hits 'heiress' but not 'their'."""
    return [k for k in kws if re.search(r"(?<![a-z])" + re.escape(k), text)]


def classify_trope(title: str, desc: str) -> tuple[str | None, dict]:
    text = f"{title} {desc}".lower()
    hits = {cat: found for cat, kws in TROPE_KEYWORDS.items() if (found := kw_hits(text, kws))}
    for cat in TROPE_PRIORITY:
        if cat in hits:
            return cat, hits
    return None, hits


def infer_gender(speaker: str, script_text: str) -> tuple[str, str]:
    if FEMALE_ROLE.search(speaker) and not MALE_ROLE.search(speaker):
        return "female", "role-word"
    if MALE_ROLE.search(speaker) and not FEMALE_ROLE.search(speaker):
        return "male", "role-word"
    up = speaker.upper()
    subj = collections.Counter()
    anywhere = collections.Counter()
    for ln in script_text.split("\n"):
        s = ln.strip()
        if not s or s.isupper() or s.startswith("(") or s.startswith(("INT", "EXT")):
            continue
        for sent in re.split(r"(?<=[.!?])\s+", s):
            if up not in sent.upper():
                continue
            f = len(re.findall(r"\b(she|her|hers|herself)\b", sent, re.I))
            m = len(re.findall(r"\b(he|his|him|himself)\b", sent, re.I))
            if re.match(r"^\W*" + re.escape(up), sent.upper()):
                subj["f"] += f; subj["m"] += m
            anywhere["f"] += f; anywhere["m"] += m
    for cnt, tag in ((subj, "subject-sentence pronouns"), (anywhere, "pronouns")):
        if cnt["f"] > cnt["m"]:
            return "female", f"{tag}:{cnt['f']}f/{cnt['m']}m"
        if cnt["m"] > cnt["f"]:
            return "male", f"{tag}:{cnt['f']}f/{cnt['m']}m"
    return "unknown", f"pronouns:{anywhere['f']}f/{anywhere['m']}m"


def script_names(script_text: str) -> set[str]:
    """Personal-name tokens: words of dialogue cues plus all-caps words in action lines (Fountain capitalizes a character's
    first appearance), minus English dictionary words so that SLAM or NURSE are not treated as names."""
    names = set()
    for ln in script_text.split("\n"):
        s = ln.strip()
        if not s or s.startswith(("INT", "EXT")):
            continue
        if s.isupper() and len(s) < 40:
            s = re.sub(r"\s*\(.*\)$", "", s)
            for part in s.split():
                if len(part) >= NAME_IN_LINE_MIN_LEN and part.isalpha():
                    names.add(part.title())
        else:
            for part in re.findall(r"\b[A-Z][A-Z'’]{2,}\b", s):
                if part.lower() not in DICT_WORDS and part.lower().rstrip("s") not in DICT_WORDS:
                    names.add(part.title())
    return names


def excerpt_around(text: str, anchor: str, limit: int = 300) -> str:
    """Verbatim window of `text` that contains `anchor`, cut at sentence-ish boundaries, <= limit chars."""
    i = text.find(anchor)
    assert i >= 0, anchor
    start = i
    # back up to the start of the sentence / shot that holds the anchor
    for j in range(i - 1, -1, -1):
        if text[j] in ".;" and j < i - 1 and text[j + 1] == " ":
            start = j + 2
            break
        if i - j > limit - len(anchor) - 10:
            start = j + 1
            break
    end = i + len(anchor)
    while end < len(text) and text[end] not in ".;\n" and end - start < limit - 1:
        end += 1
    if end < len(text) and text[end] in ".;":
        end += 1
    out = text[start:end]
    if len(out) > limit:
        out = out[len(out) - limit:]
    assert out in text
    return out


def table(counter: dict, title: str, order=None) -> str:
    keys = order or sorted(counter)
    lines = [f"| {title} | n |", "|---|---|"] + [f"| {k} | {counter.get(k, 0)} |" for k in keys]
    return "\n".join(lines)


def cross_table(rows: list[dict], a: str, b: str, a_order, b_order) -> str:
    cnt = collections.Counter((r[a], r[b]) for r in rows)
    head = f"| {a} \\ {b} | " + " | ".join(b_order) + " | total |"
    out = [head, "|" + "---|" * (len(b_order) + 2)]
    for x in a_order:
        out.append(f"| {x} | " + " | ".join(str(cnt[(x, y)]) for y in b_order) + f" | {sum(cnt[(x, y)] for y in b_order)} |")
    out.append("| total | " + " | ".join(str(sum(cnt[(x, y)] for x in a_order)) for y in b_order) + f" | {len(rows)} |")
    return "\n".join(out)
