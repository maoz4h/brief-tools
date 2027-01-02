"""What should the child wear tomorrow? Standard library only: no network, no calendar, no files (wear.py has those).

Three sources, strongest first:
  1. what the plan itself says to wear ("orange shirt"). It always wins, and is shown as the plan's own words.
  2. the day's activities, from the plan and from that child's calendar: gardening, PE, a trip, a ceremony.
  3. the forecast for the hours the child is out.
2 and 3 are advice, and the title says so. The title is built from this file's own words and the clothes the plan
names, so nothing else a plan or an event says can get into it.
"""
from __future__ import annotations

import html
import re

from calendar_rule import EN_DAYS, HE_DAYS

ICON = "👕"
TITLE_MAX = 180


def _w(text: str) -> frozenset:
    return frozenset(text.split())


# ---------- the words of a plan ----------

HE_COLOURS = ("אדום אדומה אדומים אדומות כחול כחולה כחולים כחולות ירוק ירוקה ירוקים ירוקות צהוב צהובה צהובים צהובות "
              "כתום כתומה כתומים כתומות סגול סגולה סגולים סגולות ורוד ורודה ורודים ורודות שחור שחורה שחורים שחורות "
              "לבן לבנה לבנים לבנות אפור אפורה אפורים אפורות חום חומה חומים חומות תכלת טורקיז בז")
EN_COLOURS = "red blue green yellow orange purple pink black white grey gray brown turquoise navy beige"
COLOURS = _w(HE_COLOURS + " " + EN_COLOURS)
HE_KIND = _w("ספורט התעמלות הליכה סגור סגורה סגורים סגורות נוח נוחה נוחים נוחות ישן ישנה ישנים ישנות חגיגי חגיגית "
             "חגיגיים חגיגיות ארוך ארוכה ארוכים ארוכות קצר קצרה קצרים קצרות חם חמה חמים חמות טריקו ים גומי גשם שמש "
             "צבעוני צבעונית צבעוניים צבעוניות חלק חלקה בית ספר כיתתית קיץ חורף")
EN_KIND = _w("sports sport gym running walking hiking closed comfortable old festive smart long short warm school "
             "class plain colourful colorful rain sun winter summer sleeved")
ADJ = COLOURS | HE_KIND | EN_KIND
# garment: what it covers
GARMENTS = {w: slot for slot, words in {
    "top": "חולצה חולצת חולצות טישירט shirt shirts tshirt tshirts blouse top",
    "bottom": "מכנס מכנסיים מכנסי טייץ טייטס חצאית חצאיות trousers pants shorts skirt leggings",
    "body": "בגדים בגדי לבוש תלבושת תחפושת תחפושות שמלה שמלת שמלות חליפה חליפת clothes clothing uniform costume dress outfit",
    "shoes": "נעליים נעלי סנדלים סנדלי מגפיים מגפי כפכפים קרוקס shoes trainers sneakers boots sandals crocs",
    "hat": "כובע כובעים hat hats cap",
    "coat": "מעיל מעילי זקט קפוצון סוודר coat jacket raincoat sweater hoodie jumper",
    "extra": "סינר apron",
}.items() for w in words.split()}
OPEN_SHOES = _w("סנדלים סנדלי כפכפים קרוקס sandals crocs")
WEAR = _w("ללבוש לבוש לבושים לבושות לבושה להתלבש לובשים לבוא להגיע באים מגיעים לנעול לחבוש wear wearing dress dressed come")
BRING = _w("להביא מביאים לצייד לארוז bring pack")
NOT = _w("לא אין בלי ללא אסור no not without dont never")
SPARE = _w("להחלפה החלפה ספייר נוסף נוספת נוספים רזרבי רזרביים spare extra change")
NO_NEED = re.compile(r"(?:אין|בלי|ללא)\s+(?:צורך|חובה)|(?:לא)\s+(?:צריך|צריכים|חייבים|חובה|נדרש|נדרשת)"
                     r"|no\s+need|not\s+(?:needed|required|necessary)|(?:don'?t|do\s+not)\s+need", re.I)
MARKS = re.compile("[֑-ׇ\u200e\u200f\u202a-\u202e\u2066-\u2069]")


def _tokens(text: str) -> list[str]:
    text = re.sub(r"(?<=\w)['\"׳״’](?=\w)", "", MARKS.sub("", text))
    return re.findall(r"\w+|\n|[^\w\s]", text.replace("T-shirt", "Tshirt").replace("t-shirt", "tshirt"))


def _in(word: str, words) -> str:
    """The word as the list has it, also behind up to two Hebrew prefix letters, or ""."""
    w = word.lower()
    for x in (w, w[1:] if len(w) > 3 and w[0] in "ובהלכשמ" else "",
              w[2:] if len(w) > 4 and set(w[:2]) <= set("ובהלכשמ") else ""):
        if x and x in words:
            return x
    return ""


def _hebrew(word: str) -> bool:
    return "א" <= word[:1] <= "ת"


def _garment_at(toks: list[str], i: int) -> tuple[str, int, int]:
    """(phrase, first token, token after the last) of the garment at i, with the words that describe it."""
    name = _in(toks[i], GARMENTS)
    words, a, b = [name], i, i + 1
    if _hebrew(name):
        while len(words) < 4:
            k = b + (toks[b:b + 1] == ["\n"])      # a narrow column breaks "orange shirt" over two lines
            if k < len(toks) and (w := _in(toks[k], ADJ)):
                words.append(w)
                b = k + 1
            else:
                break
    else:
        while len(words) < 4:
            k = a - 1 - (toks[a - 1:a] == ["\n"])
            if k >= 0 and toks[k].lower() in ADJ:
                words.insert(0, toks[k].lower())
                a = k
            else:
                break
    return " ".join(words), a, b


def named(text: str, lang: str = "he") -> list[dict]:
    """[{"text", "slots", "no"}]: what a lesson, a reminder or an event says to wear (or not to wear). A garment
    counts when it is described ("orange shirt") or comes with "wear" or "no". A thing to bring isn't worn, unless
    its colour is named: that is the shirt of the PE lesson."""
    out: list[dict] = []
    for part in re.split(r"[.;!?]|\n\s*\n", MARKS.sub("", text)):
        toks, used = _tokens(part), set()
        low = [t.lower() for t in toks]
        for i, t in enumerate(toks):
            if i in used or not _in(t, GARMENTS):
                continue
            phrase, a, b = _garment_at(toks, i)
            near = low[max(0, a - 8):a]
            verbs = [w for w in near if w in WEAR or w in BRING or _in(w, WEAR | BRING)]
            bring = bool(verbs) and bool(_in(verbs[-1], BRING))
            described = len(phrase.split()) > 1
            colour = any(w in COLOURS for w in phrase.split())
            clause = max((k + 1 for k in range(a) if low[k] == ","), default=0)
            stop = next((k for k in range(b, len(low)) if low[k] == ","), len(low))
            no = any(w in NOT for w in low[max(clause, a - 3):a])
            used |= set(range(a, b))
            if NO_NEED.search(" ".join(low[max(clause, a - 7):min(stop, b + 4)])) or any(
                    _in(w, SPARE) for w in low[max(0, a - 2):a] + low[b:b + 2]):
                continue
            if not (no or (described and not bring) or (bring and colour) or (verbs and not bring)):
                continue
            garment = _in(t, GARMENTS)
            slots = {"top", "bottom"} if GARMENTS[garment] == "body" else {GARMENTS[garment]}
            if no:
                phrase = ("בלי " if _hebrew(phrase) else "no ") + phrase
                if garment in OPEN_SHOES or GARMENTS[garment] == "body":
                    slots = set()       # "no sandals" still leaves room for what to wear instead
            out.append({"text": phrase, "slots": slots, "no": no})
        for i, t in enumerate(low):      # "come in white", "לבוא בלבן": a colour with no garment
            hit = _in(t, COLOURS)
            if not hit or i in used:
                continue
            if _hebrew(t):
                ok = t[0] == "ב" and t != hit and any(_in(w, WEAR) for w in low[max(0, i - 4):i])
                phrase = f"לבוש {hit}"
            else:
                ok = any(w in WEAR for w in low[max(0, i - 2):i])
                phrase = f"{hit} clothes"
            if ok and not any(w in NOT for w in low[max(0, i - 4):i]):
                out.append({"text": phrase, "slots": {"top", "bottom"}, "no": False})
    return _once(out)


def _once(found: list[dict]) -> list[dict]:
    """Each once; "shirt" goes when "orange shirt" is there."""
    out: list[dict] = []
    for x in found:
        words = set(x["text"].split())
        if any(words <= set(y["text"].split()) for y in out):
            continue
        out = [y for y in out if not set(y["text"].split()) <= words] + [x]
    return out


_B, _E = r"(?<!\w)[ולבהכמש]{0,2}", r"(?!\w)"
# (kind, name in Hebrew, name in English, words)
ACTIVITIES = [(k, he, en, re.compile(f"{_B}(?:{h}){_E}|(?<!\\w)(?:{e}){_E}", re.I)) for k, he, en, h, e in (
    ("dirty", "גינון", "gardening", r"גינון|גינה|גינת|שתילה|לשתול|שותלים|נטיעות|נטיעה|חקלאות|בוץ",
     r"gardening|garden|planting|mud"),
    ("dirty", "חימר", "clay", r"חימר|חמר|קרמיקה|פיסול|קדרות", r"clay|pottery|ceramics|sculpting"),
    ("dirty", "צבע ויצירה", "paint", r"צבעי\s+(?:גואש|מים|ידיים|אצבעות)|גואש|צביעה|ציור|לצייר|אמנות|אומנות",
     r"paint|painting|paints|art\s+(?:class|lesson|workshop)|finger\s?paint(?:ing)?"),
    ("dirty", "אפייה", "baking", r"אפייה|אפיה|אפיית|לאפות|אופים|בצק", r"baking|bake|dough"),
    ("dirty", "בישול", "cooking", r"בישול|בישולים|לבשל|מבשלים", r"cooking|cook"),
    ("pe", "ספורט", "sports", r"חינוך\s+גופני|חנג|ספורט|התעמלות|כדורגל|כדורסל|כדורעף|אתלטיקה",
     r"physical\s+education|phys\s+ed|gym\s+class|gym|gymnastics|sports?|football|soccer|basketball|athletics"),
    ("trip", "טיול", "a trip", r"טיול|טיולים|סיור|מטיילים|הליכה\s+ב\w+",
     r"trip|hike|hiking|outing|excursion|field\s+day"),
    ("ceremony", "טקס", "a ceremony", r"טקס|מסיבה|מסיבת|הופעה|הופעת",
     r"ceremony|concert|recital|performance|party"),
)]
PE = re.compile(r"(?<!\w)P\.?\s?E\.?(?!\w)")     # only in capitals: "pe" alone is no lesson
CANCELLED = re.compile(r"בוטל|בוטלה|מבוטל|מבוטלת|לא\s+(?:יתקיים|תתקיים|מתקיים|מתקיימת)|cancell?ed|called\s+off", re.I)


def activities(text: str) -> list[tuple[str, str, str]]:
    """(kind, Hebrew name, English name) of each activity a text names and doesn't call off. "Sports clothes" and
    "a gym shirt" are clothes, not a lesson."""
    out = []
    for line in re.sub(r"(?<=\w)['\"׳״’](?=\w)", "", MARKS.sub("", text)).splitlines():
        if CANCELLED.search(line):
            continue
        for kind, he, en, words in ACTIVITIES:
            hits = list(words.finditer(line)) + (list(PE.finditer(line)) if kind == "pe" else [])
            for m in hits:
                before, after = _tokens(line[:m.start()]), _tokens(line[m.end():])
                if (before and (_in(before[-1], GARMENTS) or before[-1].lower() in NOT)) \
                        or (after and not _hebrew(after[0]) and _in(after[0], GARMENTS)):
                    continue
                if (kind, he, en) not in out:
                    out.append((kind, he, en))
                break
    return out


# ---------- the forecast ----------

def weather(hours: list[dict], start: int, end: int) -> dict | None:
    """hours: [{"hour", "temp", "feels", "rain" (%), "mm", "wind" (km/h), "uv" or None}] of that day. None when an
    hour the child is out is missing a number: then there is no forecast, never a guess."""
    by = {h["hour"]: h for h in hours}
    day = [by.get(h) for h in range(start, end + 1)]
    if not day or any(h is None or any(h.get(k) is None for k in ("temp", "feels", "rain", "mm", "wind")) for h in day):
        return None
    noon = [h for h in day if 11 <= h["hour"] <= 15] or day
    top = max(noon, key=lambda h: h["feels"])
    return {"start": start, "end": end, "morning": day[0]["temp"], "morning_feels": day[0]["feels"],
            "noon_hour": top["hour"], "noon": top["temp"], "noon_feels": top["feels"],
            "low": min(h["feels"] for h in day), "high": max(h["feels"] for h in day),
            "rain": max(h["rain"] for h in day), "mm": sum(h["mm"] for h in day),
            "wind": max(h["wind"] for h in day), "uv": max((h["uv"] for h in day if h.get("uv") is not None), default=0)}


WORDS = {
    "he": {
        "plan": "ביקשו", "advice": "מומלץ", "no_forecast": "אין תחזית", "no_plan": "התכנון עוד לא הגיע",
        "temps": "{a}° בבוקר, {b}° בצהריים", "rain": "גשם",
        "dirty": "בגדים שאפשר ללכלך", "not_white": "לא נעליים לבנות", "dirty_sport": "בגדי ספורט שאפשר ללכלך",
        "sport": "בגדי ספורט", "sport_bottom": "מכנסי ספורט", "sport_top": "חולצת ספורט", "sport_shoes": "נעלי ספורט",
        "walk": "נעלי הליכה סגורות", "hat": "כובע", "sun_hat": "כובע שמש",
        "warm_coat": "מעיל חם", "rain_coat": "מעיל גשם", "warm_rain_coat": "מעיל חם לגשם", "jacket": "ז'קט",
        "wind_coat": "מעיל רוח", "boots": "מגפי גשם", "boots_bag": "מגפי גשם ונעלי ספורט בתיק",
        "layers": "שכבות", "long": "שרוול ארוך", "light": "בגדים קלילים",
        "ceremony": "לבדוק מה לובשים לטקס",
        "d_plan": "ביקשו ללבוש: {x}.",
        "d_wins": "מה שביקשו קובע. כל השאר הוא המלצה, לא בקשה של בית הספר או הגן.",
        "d_advice": "ההמלצות לא נכתבו בתכנון. הן לפי הפעילויות ומזג האוויר.",
        "d_act": "• {x} ({src}): {y}", "src_plan": "בתכנון", "src_cal": "ביומן",
        "a_dirty": "הבגדים עלולים להתלכלך", "a_pe": "בגדים ונעליים לספורט", "a_trip": "נעלי הליכה סגורות וכובע",
        "a_ceremony": "לפי מה שביקשו", "a_ceremony_none": "לא כתוב מה ללבוש",
        "d_weather": "מזג האוויר, {s}:00 עד {e}:00: בבוקר {m}° (מרגיש כמו {mf}°), בסביבות {nh}:00 {n}° (מרגיש כמו {nf}°). "
                     "סיכוי לגשם עד {r}%. רוח עד {w} קמ\"ש.",
        "d_checked": "תחזית של Open-Meteo, נבדקה ב-{t}.", "d_no_forecast": "לא הצלחתי לקבל תחזית, אז אין כאן המלצה לפי מזג האוויר.",
        "d_no_plan": "התכנון ליום הזה עוד לא הגיע.",
    },
    "en": {
        "plan": "asked for", "advice": "advice", "no_forecast": "no forecast", "no_plan": "the plan hasn't arrived",
        "temps": "{a}° morning, {b}° midday", "rain": "rain",
        "dirty": "clothes that can get dirty", "not_white": "no white shoes", "dirty_sport": "sports clothes that can get dirty",
        "sport": "sports clothes", "sport_bottom": "sports trousers", "sport_top": "a sports shirt", "sport_shoes": "sports shoes",
        "walk": "closed walking shoes", "hat": "a hat", "sun_hat": "a sun hat",
        "warm_coat": "a warm coat", "rain_coat": "a raincoat", "warm_rain_coat": "a warm raincoat", "jacket": "a jacket",
        "wind_coat": "a windproof jacket", "boots": "rain boots", "boots_bag": "rain boots, sports shoes in the bag",
        "layers": "layers", "long": "long sleeves", "light": "light clothes",
        "ceremony": "check what to wear for the ceremony",
        "d_plan": "They asked to wear: {x}.",
        "d_wins": "What they asked for comes first. The rest is advice, not something the school asked for.",
        "d_advice": "The plan didn't ask for these. They come from the day's activities and the weather.",
        "d_act": "• {x} ({src}): {y}", "src_plan": "in the plan", "src_cal": "in the calendar",
        "a_dirty": "clothes may get dirty", "a_pe": "clothes and shoes for sports", "a_trip": "closed walking shoes and a hat",
        "a_ceremony": "what they asked for", "a_ceremony_none": "it doesn't say what to wear",
        "d_weather": "Weather, {s}:00 to {e}:00: {m}° in the morning (feels like {mf}°), {n}° around {nh}:00 (feels like {nf}°). "
                     "Chance of rain up to {r}%. Wind up to {w} km/h.",
        "d_checked": "Open-Meteo forecast, checked at {t}.", "d_no_forecast": "I couldn't get a forecast, so there is no weather advice here.",
        "d_no_plan": "The plan for this day hasn't arrived yet.",
    },
}


def advice(said: list[dict], kinds: set[str], w: dict | None, t: dict) -> list[str]:
    """The advice that is left once the plan's own words have their say: nothing here covers a part of the body
    the plan already dressed."""
    taken = set().union(*(x["slots"] for x in said)) if said else set()
    body = {"top", "bottom"} & taken
    out: list[str] = []
    wet = bool(w) and (w["rain"] >= 50 or w["mm"] >= 1)
    # clothes
    if "pe" in kinds:
        if not body:
            out.append(t["dirty_sport"] if "dirty" in kinds else t["sport"])
        elif body == {"top"}:
            out.append(t["sport_bottom"])
        elif body == {"bottom"}:
            out.append(t["sport_top"])
    elif "dirty" in kinds and not body:
        out.append(t["dirty"])
    # shoes
    if "shoes" not in taken:
        if "trip" in kinds:
            out.append(t["walk"])
        elif wet:
            out.append(t["boots_bag"] if "pe" in kinds else t["boots"])
        elif "pe" in kinds:
            out.append(t["sport_shoes"])
        if "dirty" in kinds and not wet:
            out.append(t["not_white"])
    if "ceremony" in kinds and not any(not x["no"] for x in said):
        out.append(t["ceremony"])
    # the weather
    if w and "coat" not in taken:
        if wet or w["rain"] >= 30:
            out.append(t["warm_rain_coat"] if w["low"] < 10 else t["rain_coat"])
        elif w["low"] < 10:
            out.append(t["warm_coat"])
        elif w["wind"] >= 40 and w["low"] < 20:
            out.append(t["wind_coat"])
        elif w["low"] < 16:
            out.append(t["jacket"])
    if w:
        if w["noon_feels"] - w["morning_feels"] >= 7 and w["morning_feels"] < 20:
            out.append(t["layers"])
        elif w["high"] < 20 and "top" not in taken:
            out.append(t["long"])
        elif w["low"] >= 20 and not body:
            out.append(t["light"])
    if "hat" not in taken:
        sunny = bool(w) and not wet and (w["high"] >= 28 or w["uv"] >= 6)
        if sunny or "trip" in kinds:
            out.append(t["sun_hat"] if sunny else t["hat"])
    return out


def _n(x: float) -> int:
    return int(round(x))


def head(child: str, weekday: int, lang: str) -> str:
    """Starts with the icon, never with the child's name: the checks of the plan's reminders go by titles that
    start with the name, so they can't take this event for one of theirs."""
    return f"{ICON} {child} ({(HE_DAYS if lang == 'he' else EN_DAYS)[weekday]})"


def build(*, child: str, weekday: int, lang: str, plan: list[str], said_in: list[str], events: list[str],
          w: dict | None, checked: str, plan_state: str) -> dict:
    """{"summary", "description"}. plan: the texts to look for activities in. said_in: the texts whose word on
    clothes counts. events: titles from that child's calendar. plan_state: "here", "late" (this child has weekly
    plans, and none for this day yet), "none" (never had one: said in the description only) or "unknown"."""
    t = WORDS[lang]
    said = _once([x for text in said_in + events for x in named(text)])
    from_plan = list(dict.fromkeys(a for text in plan for a in activities(text)))
    from_cal = [a for a in dict.fromkeys(a for text in events for a in activities(text)) if a not in from_plan]
    kinds = {a[0] for a in from_plan + from_cal}
    tips = advice(said, kinds, w, t)
    parts = []
    if said:
        parts.append(f"{t['plan']}: {', '.join(x['text'] for x in said)}")
    if tips:
        parts.append(f"{t['advice']}: {', '.join(tips)}")
    if w:
        parts.append(t["temps"].format(a=_n(w["morning"]), b=_n(w["noon"])) + (f", {t['rain']}" if w["rain"] >= 50 or w["mm"] >= 1 else ""))
    else:
        parts.append(t["no_forecast"])
    if plan_state == "late":
        parts.append(t["no_plan"])
    title = f"{head(child, weekday, lang)}: {' · '.join(parts)}"
    if len(title) > TITLE_MAX:
        title = title[:TITLE_MAX - 1].rstrip(" ,·:") + "…"
    lines = []
    if said:
        lines += [t["d_plan"].format(x=", ".join(x["text"] for x in said)), t["d_wins"]]
    elif tips:
        lines.append(t["d_advice"])
    for acts, src in ((from_plan, t["src_plan"]), (from_cal, t["src_cal"])):
        for kind, he, en in acts:
            key = "a_ceremony_none" if kind == "ceremony" and not said else f"a_{kind}"
            lines.append(t["d_act"].format(x=he if lang == "he" else en, src=src, y=t[key]))
    if w:
        lines.append(t["d_weather"].format(s=f"{w['start']:02d}", e=f"{w['end']:02d}", m=_n(w["morning"]),
                                           mf=_n(w["morning_feels"]), nh=w["noon_hour"], n=_n(w["noon"]),
                                           nf=_n(w["noon_feels"]), r=_n(w["rain"]), w=_n(w["wind"])))
        lines.append(t["d_checked"].format(t=checked))
    else:
        lines.append(t["d_no_forecast"])
    if plan_state in ("late", "none"):
        lines.append(t["d_no_plan"])
    return {"summary": title, "description": html.escape("\n".join(lines), quote=False)}
