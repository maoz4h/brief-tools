"""What should the child wear tomorrow? Standard library only: no network, no calendar, no files (wear.py has those).

Three sources, strongest first:
  1. what the plan itself says to wear ("orange shirt"). It always wins, and is shown as the plan's own words.
  2. the day's activities, from the plan and from that child's calendar: gardening, PE, a trip, a ceremony.
  3. the forecast for the hours the child is out.
2 and 3 are advice, and the title says so. The title is built from this file's own words and the clothes the plan
names, each with at most a word or two this file doesn't know ("polo shirt", "a shirt in the colour salmon"), letters only: no
sentence, link or number from a plan or an event can get into it.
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
              "לבן לבנה לבנים לבנות אפור אפורה אפורים אפורות חום חומה חומים חומות תכלת תכול תכולה טורקיז טורקיזי טורקיזית בז זהב זהוב זהובה כסוף כסופה "
              "בורדו לילך מנטה שמנת חאקי זית אפרסק פוקסיה")
EN_COLOURS = ("red blue green yellow orange purple pink black white grey gray brown turquoise navy beige gold silver "
              "teal mint maroon burgundy lilac violet cream khaki olive peach coral lime indigo magenta")
COLOURS = _w(HE_COLOURS + " " + EN_COLOURS)
HE_KIND = _w("ספורט התעמלות הליכה סגור סגורה סגורים סגורות נוח נוחה נוחים נוחות ישן ישנה ישנים ישנות חגיגי חגיגית "
             "חגיגיים חגיגיות ארוך ארוכה ארוכים ארוכות קצר קצרה קצרים קצרות חם חמה חמים חמות טריקו ים גומי גשם שמש "
             "צבעוני צבעונית צבעוניים צבעוניות בהיר בהירה בהירים בהירות כהה כהים כהות חלק חלקה בית ספר כיתתית קיץ חורף גינס "
             "פתוח פתוחה פתוחים פתוחות חדש חדשה חדשים חדשות צמר")
EN_KIND = _w("sports sport gym running walking hiking closed comfortable old festive smart long short warm school "
             "open new wool woolly class plain colourful colorful rain sun winter summer sleeved light dark bright")
ADJ = COLOURS | HE_KIND | EN_KIND
# garment: what it covers
GARMENTS = {w: slot for slot, words in {
    "top": "חולצה חולצת חולצות טישירט shirt shirts tshirt tshirts blouse top vest גופיה גופייה סווטשירט שירט sweatshirt tee jersey",
    "bottom": "מכנס מכנסיים מכנסי טייץ טייטס חצאית חצאיות trousers pants shorts skirt leggings tights jeans גינס",
    "body": "בגד בגדים בגדי לבוש תלבושת תחפושת תחפושות שמלה שמלת שמלות חליפה חליפת clothes clothing uniform uniforms costume costumes dress dresses outfit suit swimsuit tracksuit tracksuits טרנינג טרנינגים pyjamas pajamas pyjama pajama פיגמה פיגמות",
    "shoes": "נעליים נעלים נעלי סנדלים סנדלי מגפיים מגפי כפכפים קרוקס shoes trainers sneakers boots sandals crocs slippers flops",
    "hat": "כובע כובעים כובעי hat hats cap",
    "coat": "מעיל מעילים מעילי זקט קפוצון סוודר פליז fleece coat coats jacket jackets raincoat sweater hoodie jumper",
    "extra": "סינר apron גרביים גרבי כפפות צעיף צעיפים מטפחת עניבה socks gloves scarf tie",
}.items() for w in words.split()}
FINE = _w("לבן לבנה לבנים לבנות חגיגי חגיגית חגיגיים חגיגיות תחפושת תחפושות שמלה שמלת שמלות חליפה חליפת white festive smart "
          "costume dress suit")
OPEN_SHOES = _w("סנדלים סנדלי כפכפים קרוקס sandals crocs flops")
WEAR = _w("ללבוש לבוש לבושים לבושות לבושה להתלבש לובשים לבוא להגיע באים מגיעים לנעול לחבוש לשים wear wearing dress dressed come")
BRING = _w("להביא מביאים לצייד לארוז צריך צריכים חובה bring pack need needs must")
NOT = _w("לא אין בלי ללא אסור אל חוץ אינו אינה אינם אינן no not without dont never avoid except cannot cant "
         "isnt arent wont shouldnt mustnt doesnt nobody nothing none אף מלבד")
FORGET = re.compile(r"(?:לא|אל|נא\s+לא)\s+(?:לשכוח|תשכחו|נשכח|שוכחים)|(?:don['’]?t|do\s+not|never)\s+forget", re.I)   # a "not" that means bring
SPARE = _w("להחלפה החלפה ספייר נוסף נוספת נוספים רזרבי רזרביים spare extra change")
NEED = re.compile(r"(?<!\w)[הבל]?(?:צורך|צריך|צריכים|צריכה|נצטרך|תצטרכו|יצטרכו|נדרש\w*|נחוץ\w*|נחוצ\w+|הכרחי\w*|חובה|חייב\w*"
                  r"|need\w*|require\w*|necessary|mandatory)(?!\w)", re.I)          # with a "not": it isn't needed
ONLY = re.compile(r"(?<!\w)(?:not\s+(?:only|just)|לא\s+רק)(?!\w)", re.I)           # a "not" that adds
BANNED = re.compile(r"^\s*(?:(?:are|is)\s+)?(?:not\s+allowed|forbidden|banned)|^\s*(?:אסור\w*|לא\s+מותר\w*)", re.I)
MAYBE = _w("if unless אם instead במקום")                                            # nobody here decides
AWAY = _w("leave leaving remove off home להוריד מורידים")            # taken off, or left at home
NON = re.compile(r"(?<!\w)non[\s-]+(?=uniform)", re.I)                                # "non-uniform day"
MENTION = _w("about story stories book books song buy shop shopping sale סיפור סיפורי שיר לקנות קניית קניות")
BUT = re.compile(r"(?<!\w)(any\w*|everything|all)\s+but(?!\s+not)(?!\w)", re.I)              # "anything but" is "except"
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


OPEN = {"(", ")", "[", "]", ":", "-", "–", "\n"}      # may stand between a garment and its colour; right-to-left text turns brackets
EDGE = OPEN | {",", ";", "+", "•", "/", "&"}         # ends an item of a list
OF = _w("חולצת מכנסי חצאיות בגדי שמלת חליפת נעלי סנדלי מגפי מעילי כובעי גרבי")     # "shoes of": the next word says which
JOIN = _w("אסורים אסורות אסורה מותר מותרים מותרות עם של על את או אם לא כל גם זה יש אין בלי ללא הוא היא לפי about of on with for our your my the a an and or in at to from new "
          "leave remove off some any all is are no not this that his her their if") | WEAR | BRING | NOT
SHOW = {"tshirt": "T-shirt", "tshirts": "T-shirts", "גינס": "ג'ינס", "זקט": "ז'קט", "קפוצון": "קפוצ'ון", "פיגמה": "פיג'מה"}
COLOUR_WORD = re.compile(r"[^\W\d_]{2,15}")


NAMES_COLOUR = _w("colour color colours colors coloured colored צבע בצבע בצבעי בצבעים גוון בגוון")


def _more_colours(toks: list[str], k: int) -> tuple[list[str], int]:
    """"or blue", "/ blue", "dark", a second colour: what goes on naming the colour at k."""
    words: list[str] = []
    while k < len(toks):
        t = toks[k].lower()
        nxt = toks[k + 1].lower() if k + 1 < len(toks) else ""
        if t in COLOURS or t in ("בהיר", "בהירה", "כהה"):
            words.append(t)
            k += 1
        elif t in ("or", "and", "או", "/") and nxt in COLOURS and not _in((toks[k + 2:k + 3] or [""])[0], GARMENTS):
            words += ["או" if _hebrew(nxt) and t == "/" else "or" if t == "/" else t, nxt]
            k += 2
        else:
            break
    return words, k


def _colour_after(toks: list[str], k: int) -> tuple[str, int]:
    """("turquoise", next token) for "בצבע טורקיז", "in turquoise", "(colour: salmon)", "should be red" at k. After
    the word "colour" any one word is its name; without it only a colour this file knows."""
    said = False
    while k < len(toks) and (toks[k] in OPEN or toks[k].lower() in NAMES_COLOUR | _w("in the a of is are should must be")):
        said = said or toks[k].lower() in NAMES_COLOUR
        k += 1
    if k < len(toks) and (toks[k].lower() in COLOURS or (said and _word(toks[k]))):
        more, end = _more_colours(toks, k + 1)
        rest = toks[end:end + 2]
        if not _hebrew(toks[k]) and (any(_in(x, GARMENTS) for x in rest[:1 + (rest[:1] != [] and rest[0].lower() in ADJ)])
                                     or (not said and rest and rest[0] not in EDGE and rest[0].lower() not in ("and", "please"))):
            return "", 0        # "sports clothes (red shirt)", "shirt / red notebook": the colour of the next thing
        return " ".join([toks[k].lower(), *more]), end
    return "", 0


def _word(t: str) -> bool:
    """One plain word that can describe a garment."""
    return bool(COLOUR_WORD.fullmatch(t)) and t.lower() not in JOIN and not _in(t, GARMENTS) and not _in(t, SPARE)


def _starts(toks: list[str], a: int) -> bool:
    """The garment opens an item of a list, or the text."""
    k = a - 1
    while k >= 0 and toks[k].lower() in ("a", "an", "the", "את"):
        k -= 1
    return k < 0 or toks[k] in EDGE or toks[k].lower() == "and" or toks[a][:1] == "ו" or toks[k].lower() in WEAR | BRING


def _garment_at(toks: list[str], i: int) -> tuple[str, int, int]:
    """(phrase, first token, token after the last) of the garment at i, with the words that describe it."""
    name = _in(toks[i], GARMENTS)
    words, a, b = [name], i, i + 1
    if _hebrew(name):
        nxt = toks[b] if b < len(toks) else ""
        if _word(nxt) and nxt[0] != "ו" and not _in(nxt, ADJ) and nxt not in NAMES_COLOUR and (name in OF or (
                _starts(toks, a) and (toks[b + 1:b + 2] or [","])[0] in EDGE)):
            words.append(nxt)       # one word this file doesn't know: "work clothes"
            b += 1
        while len(words) < 6:
            k = b + (b < len(toks) and toks[b] in OPEN)      # a narrow column, or brackets: "shirt (orange)"
            if k + 1 < len(toks) and (_no(toks[k]) or (toks[k] in ("או", "/") and len(words) > 1)) and _in(toks[k + 1], ADJ):
                words += ["לא" if _no(toks[k]) else "או", _in(toks[k + 1], ADJ)]
                b = k + 2
            elif k < len(toks) and (w := _in(toks[k], ADJ)):
                words.append(w)
                b = k + 1
            else:
                break
        nxt = toks[b] if b < len(toks) else ""
        if nxt == "עם" and _word((toks[b + 1:b + 2] or [""])[0]):
            words += [nxt, toks[b + 1]]
            b += 2
        if not COLOURS & set(words):
            colour, end = _colour_after(toks, b)
            if colour:
                words += ["בצבע", colour]
                b = end
    else:
        if a and _word(toks[a - 1]) and toks[a - 1].lower() not in ADJ | {"coloured", "colored"} and (
                a == 1 or toks[a - 2] in EDGE or toks[a - 2].lower() in ADJ | WEAR | BRING | {"a", "an", "the", "and"}):
            words.insert(0, toks[a - 1].lower())       # "polo shirt"
            a -= 1
        while len(words) < 5:
            k = a - 1
            while k >= 0 and toks[k].lower() in ("-", "\n", "coloured", "colored"):
                k -= 1
            if k >= 0 and toks[k].lower() in ADJ:
                words.insert(0, toks[k].lower())
                a = k
            elif k > 0 and toks[k].lower() in ("or", "and", ",", "/") and toks[k - 1].lower() in COLOURS and words[0] in COLOURS:
                words.insert(0, "and" if toks[k].lower() == "and" else "or" if toks[k] != "," else toks[k - 1].lower() + ",")
                if toks[k] != ",":
                    words.insert(0, toks[k - 1].lower())
                a = k - 1
            else:
                break
        k = b + (b < len(toks) and toks[b] in OPEN)
        if k + 1 < len(toks) and toks[k].lower() == "not" and toks[k + 1].lower() in ADJ:
            words += ["not", toks[k + 1].lower()]
            b = k + 2
        elif not COLOURS & set(words):
            colour, end = _colour_after(toks, b)
            if colour:
                words.insert(0, colour)
                b = end
    return " ".join(words), a, b


TURN = {"but", "אלא", "אבל", "ועם"}                 # a "not" before one of these says nothing about what follows
CUT = TURN | OPEN | {","}
FILL = (WEAR | BRING | ADJ | _w("a an the any with in to on be is are was will it את עם שום כל יותר יהיה תהיה יהיו")) - NOT
AFTER_NO = ADJ | {"_g"} | _w("and or to at in on school day please today tomorrow או גם בבקשה היום מחר בגן לגן בית ספר")   # "no hats at school"
GARMENT = "_g"        # stands for a garment already read, with its own words


def _no(word: str) -> bool:
    """A "not", also behind "and" or "that": ולא, שאינה."""
    w = word.lower()
    return w in NOT or (w[:1] in "וש" and w[1:] in NOT)


def _only(words: list[str], allowed) -> bool:
    return all(w in allowed or _in(w, allowed) for w in words)


def _verdict(low: list[str], a: int, b: int) -> str:
    """"yes", "no", "skip" (not needed, or only mentioned) or "unsure" for the garment at a:b. A request needs a
    sentence with no "not" near it; a ban or a "not needed" needs its "not" right at the garment, with nothing but
    small words between. Everything else is "unsure", and the person reads the plan's own line: nothing is ever
    turned around by a guess."""
    first = max((k + 1 for k in range(a) if low[k] in CUT), default=0)
    last = next((k for k in range(b, len(low)) if low[k] in CUT), len(low))
    for k in range(b, last):            # "closed shoes and no sandals": that "not" is the next garment's
        start = k + 1 if _no(low[k]) and low[k][:1] == "ו" else k + 2 if low[k] == "and" and k + 1 < last and _no(low[k + 1]) else 0
        if start and start < last and (low[start] == GARMENT or _in(low[start], GARMENTS)):
            last = k
            break
    pre, post = low[first:a], low[b:last]
    verb = any(_in(w, WEAR | BRING) and not NEED.fullmatch(w) for w in pre)
    for k, w in enumerate(pre):
        if w in MENTION:
            plain = _only(pre[k + 1:], FILL | {"about", "on", "of", "על"}) and low[a][:1] != "ו" and not verb
            return "skip" if plain else "unsure"
    if any(w in MAYBE for w in pre + post) or (low[last:last + 1] == [","] and low[last + 1:last + 2] and low[last + 1] in MAYBE):
        return "unsure"
    if any(_in(w, AWAY) or (w == "בבית" and (k + 1 == len(part) or part[k + 1] != "ספר")) for part in (pre, post) for k, w in enumerate(part)):
        return "unsure"
    clause = " ".join(pre + ["_"] + post)
    nots = [k for k, w in enumerate(pre) if _no(w)]
    after = [k for k, w in enumerate(post) if _no(w)]
    if ONLY.search(clause):
        return "yes" if len(nots) == 1 else "unsure"
    if BANNED.search(" ".join(post)) and not nots:
        return "no"
    if not nots and not after:
        nxt = low[last + 1:last + 3] if last < len(low) else []
        if len(nxt) == 2 and _no(nxt[0]) and _in(nxt[1], ADJ):
            return "unsure"                 # "any shirt but not white"
        return "yes" if verb or not _goes_on(low, first) else "unsure"
    if len(nots) + len(after) > 1:
        return "unsure"
    between = pre[nots[0] + 1:] if nots else []
    needs = [w for w in pre + post if NEED.fullmatch(w)]
    if needs:       # "no need for a hat", "no hat needed", "a hat isn't needed"
        near = [w for w in between + (post if after or not any(w in needs for w in between) else []) if not _no(w) and w not in needs]
        excepted = any(w in _w("except חוץ מלבד avoid") for w in pre + post)
        return "skip" if len(needs) == 1 and not excepted and _only(near, FILL | {"for", "today", "tomorrow", "היום", "מחר"}) else "unsure"
    if after:
        return "unsure"
    if not all(w in AFTER_NO or _in(w, AFTER_NO) or _in(w, GARMENTS) for w in post):
        return "unsure"                     # "no costumes with masks": a ban on some of them only
    if GARMENT in between:
        return "no" if any(w in ("or", "או") for w in between) and _only(between, FILL | {GARMENT, "or", "או"}) else "unsure"
    return "no" if _only(between, FILL) and sum(bool(_in(w, WEAR | BRING)) for w in between) < 2 else "unsure"


def _goes_on(low: list[str], first: int) -> bool:
    """Is a "not" from before this item still open? "No sandals, flip flops", "no lessons today - white shirt". A line
    of its own is a new start, unless the "not" is at the very end of the line before."""
    while first > 0:
        mark = low[first - 1]
        if mark in TURN:
            return False
        start = max((k + 1 for k in range(first - 1) if low[k] in CUT), default=0)
        part = low[start:first - 1]
        if any(map(_no, part[-2:] if mark == "\n" else part)):
            return True
        if mark == "\n" or any(_in(w, WEAR | BRING) for w in part):
            return False
        first = start
    return False


def named(text: str) -> list[dict]:
    """[{"text", "slots", "no", "spare", "fine", "unsure"}]: the clothes a lesson, a reminder or an event names, to
    wear, to bring or not to wear. Nothing that is asked for may get lost, so every garment counts unless it is only
    mentioned ("a story about shoes") or isn't needed. "fine": clothes one wouldn't get dirty."""
    out: list[dict] = []
    for part in re.split(r"[.;!?]|\n\s*\n", BUT.sub("except", FORGET.sub(" bring ", NON.sub("no ", MARKS.sub("", text))))):
        toks, used = _tokens(part), set()
        low = [t.lower() for t in toks]
        for i, t in enumerate(toks):
            if i in used or not _in(t, GARMENTS) or (low[i] in WEAR and low[i] not in ("לבוש", "dress")):
                continue
            phrase, a, b = _garment_at(toks, i)
            used |= set(range(a, b))
            here, low = low, low[:a] + [GARMENT] * (b - a) + low[b:]
            if phrase in ("לבוש", "dress") and not (a and here[a - 1] in ("a", "the")):      # a verb
                continue
            what = _verdict(here, a, b)
            if what == "skip":
                continue
            spare = next((w for w in low[b:b + 1] + low[max(0, a - 3):a] if _in(w, SPARE)), "")
            garment = _in(t, GARMENTS)
            slots = {"top", "bottom"} if GARMENTS[garment] == "body" else {GARMENTS[garment]}
            fine = bool(set(phrase.split()) & FINE) and not {"לא", "not"} & set(phrase.split())
            if what == "no":
                phrase = ("בלי " if _hebrew(phrase) else "no ") + phrase
                if garment in OPEN_SHOES or GARMENTS[garment] == "body":
                    slots = set()       # "no sandals" still leaves room for what to wear instead
            elif spare:                 # packed, not worn
                phrase, slots = (f"{phrase} {spare}" if _hebrew(phrase) else f"spare {phrase}"), set()
            if what == "unsure":
                slots = set()
            covers = {"top", "bottom"} if GARMENTS[garment] == "body" else {GARMENTS[garment]}
            phrase = " ".join(SHOW.get(x, x) for x in phrase.split())
            out.append({"text": phrase, "slots": slots, "no": what == "no", "spare": bool(spare), "unsure": what == "unsure",
                        "fine": what != "no" and not spare and fine, "covers": covers})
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
                out.append({"text": phrase, "slots": {"top", "bottom"}, "no": False, "spare": False,
                            "unsure": False, "fine": hit in FINE, "covers": {"top", "bottom"}})
        if re.search(r"dress\s*code|(?<!\w)יום\s+(?:" + "|".join(HE_COLOURS.split()) + r")(?!\w)|(?<!\w)(?:" + "|".join(EN_COLOURS.split())
                     + r")\s+day(?!\w)", part, re.I) and not out:
            out.append({"text": "", "slots": set(), "no": False, "spare": False, "unsure": True, "fine": False, "covers": set()})
    return _once(out)


def _once(found: list[dict]) -> list[dict]:
    """Each once; "shirt" goes when "orange shirt" is there. A ban, a spare and something to wear never merge."""
    out: list[dict] = []
    for x in found:
        words = set(x["text"].split())
        same = [y for y in out if all(y[k] == x[k] for k in ("no", "spare", "unsure"))]
        if any(words <= set(y["text"].split()) for y in same):
            continue
        out = [y for y in out if y not in same or not set(y["text"].split()) <= words] + [x]
    return out


def quotes(texts: list[str]) -> list[str]:
    """The lines that name clothes, in their own words, so whatever this file misreads can still be read. The ones it
    was unsure about come first, every one of them. No links, and no brackets that could look like our marker."""
    unsure, rest = [], []
    most = 99 if any(x["unsure"] for text in texts for x in named(text)) else 5      # the title sends the person here
    for text in texts:
        for line in re.split(r"\n|(?<=[.;!?])\s", MARKS.sub("", text)):
            line = " ".join(re.sub(r"[\[\]<>]", " ", re.sub(r"(?:https?:|www\.)\S+", "…", line, flags=re.I)).split())
            at = next((m.start() for m in re.finditer(r"\w[\w'\"׳״’-]*", line)
                       if any(_in(t, GARMENTS) and t.lower() not in WEAR for t in _tokens(m.group()))), None)
            doubt = any(x["unsure"] for x in named(line))
            if at is None and not doubt:
                continue
            if len(line) > 200:
                begin = max(0, (at or 0) - 80)
                line = ("…" if begin else "") + line[begin:begin + 200] + "…"
            (unsure if doubt else rest).append(line)
    out: list[str] = []
    for line in unsure + rest:
        if not any(set(_tokens(line)) <= set(_tokens(x)) for x in out) and (line in unsure or len(out) < most):
            out.append(line)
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
        "wind_coat": "מעיל רוח", "boots": "מגפי גשם", "boots_way": "מגפי גשם לדרך", "boots_bag": "מגפי גשם ונעלי ספורט בתיק",
        "layers": "שכבות", "long": "שרוול ארוך", "light": "בגדים קלילים",
        "ceremony": "לבדוק מה לובשים לטקס",
        "d_plan": "ביקשו ללבוש: {x}.",
        "d_wins": "מה שביקשו קובע. כל השאר הוא המלצה, לא בקשה של בית הספר או הגן.",
        "d_advice": "ההמלצות לא נכתבו בתכנון. הן לפי הפעילויות ומזג האוויר.",
        "more": "פרטים בפנים", "left": "ועוד {n}", "d_quote": "כתוב: \"{x}\"",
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
        "wind_coat": "a windproof jacket", "boots": "rain boots", "boots_way": "rain boots for the way", "boots_bag": "rain boots, sports shoes in the bag",
        "layers": "layers", "long": "long sleeves", "light": "light clothes",
        "ceremony": "check what to wear for the ceremony",
        "d_plan": "They asked to wear: {x}.",
        "d_wins": "What they asked for comes first. The rest is advice, not something the school asked for.",
        "d_advice": "The plan didn't ask for these. They come from the day's activities and the weather.",
        "more": "more in the note", "left": "and {n} more", "d_quote": "It says: \"{x}\"",
        "d_act": "• {x} ({src}): {y}", "src_plan": "in the plan", "src_cal": "in the calendar",
        "a_dirty": "clothes may get dirty", "a_pe": "clothes and shoes for sports", "a_trip": "closed walking shoes and a hat",
        "a_ceremony": "what they asked for", "a_ceremony_none": "it doesn't say what to wear",
        "d_weather": "Weather, {s}:00 to {e}:00: {m}° in the morning (feels like {mf}°), {n}° around {nh}:00 (feels like {nf}°). "
                     "Chance of rain up to {r}%. Wind up to {w} km/h.",
        "d_checked": "Open-Meteo forecast, checked at {t}.", "d_no_forecast": "I couldn't get a forecast, so there is no weather advice here.",
        "d_no_plan": "The plan for this day hasn't arrived yet.",
    },
}


MESS, ACTIVITY, WEATHER = 0, 1, 2


def advice(said: list[dict], kinds: set[str], w: dict | None, t: dict) -> list[tuple[int, str]]:
    """The advice that doesn't contradict what was asked for, in the order the title needs it: what can get dirty,
    the day's activities, the weather. Each comes with its group (MESS, ACTIVITY, WEATHER): without room the last
    goes first."""
    taken = set().union(*(x["slots"] for x in said)) if said else set()
    body = {"top", "bottom"} & taken
    out: list[tuple[int, str]] = []
    wet = bool(w) and (w["rain"] >= 50 or w["mm"] >= 1)
    dirty = "dirty" in kinds
    # first what can get dirty: what was asked for stays, unless it is white or festive, and then the two contradict
    if dirty and not any(x["fine"] and x["covers"] & {"top", "bottom"} for x in said):
        out.append((MESS, t["dirty_sport"] if "pe" in kinds and not body else t["dirty"]))
    boots = wet and "shoes" not in taken and "trip" not in kinds
    if dirty and not boots and not any(x["fine"] and "shoes" in x["covers"] for x in said):
        out.append((MESS, t["not_white"]))
    if "pe" in kinds:
        if not body and not dirty:
            out.append((ACTIVITY, t["sport"]))
        elif body == {"top"}:
            out.append((ACTIVITY, t["sport_bottom"]))
        elif body == {"bottom"}:
            out.append((ACTIVITY, t["sport_top"]))
    if "shoes" not in taken:
        if "trip" in kinds:
            out.append((ACTIVITY, t["walk"]))
        elif wet:
            out.append((ACTIVITY, t["boots_bag"] if "pe" in kinds else t["boots"]))
        elif "pe" in kinds:
            out.append((ACTIVITY, t["sport_shoes"]))
    elif wet and not any(_w("מגפיים מגפי boots") & set(x["text"].split()) for x in said):
        out.append((WEATHER, t["boots_way"]))
    if "ceremony" in kinds and not any(not x["no"] and not x["spare"] for x in said):
        out.append((ACTIVITY, t["ceremony"]))
    # the weather
    if w and "coat" not in taken:
        if wet or w["rain"] >= 30:
            out.append((WEATHER, t["warm_rain_coat"] if w["low"] < 10 else t["rain_coat"]))
        elif w["low"] < 10:
            out.append((WEATHER, t["warm_coat"]))
        elif w["wind"] >= 40 and w["low"] < 20:
            out.append((WEATHER, t["wind_coat"]))
        elif w["low"] < 16:
            out.append((WEATHER, t["jacket"]))
    if w:
        if w["noon_feels"] - w["morning_feels"] >= 7 and w["morning_feels"] < 20:
            out.append((WEATHER, t["layers"]))
        elif w["high"] < 20 and "top" not in taken:
            out.append((WEATHER, t["long"]))
        elif w["low"] >= 20 and not body:
            out.append((WEATHER, t["light"]))
    if "hat" not in taken:
        sunny = bool(w) and not wet and (w["high"] >= 28 or w["uv"] >= 6)
        if sunny or "trip" in kinds:
            out.append((ACTIVITY if "trip" in kinds else WEATHER, t["sun_hat"] if sunny else t["hat"]))
    return sorted(out, key=lambda x: x[0])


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
    asked = [x["text"] for x in said if not x["unsure"]]
    unsure = len(asked) < len(said)
    temps = t["temps"].format(a=_n(w["morning"]), b=_n(w["noon"])) + (f", {t['rain']}" if w["rain"] >= 50 or w["mm"] >= 1 else "") if w else ""

    def title_with(names: list[str], shown: list[tuple[int, str]], rest: list[str]) -> str:
        left = len(asked) - len(names)
        names = names + ([t["left"].format(n=left)] if left else []) + ([t["more"]] if unsure else [])
        parts = ([f"{t['plan']}: {', '.join(names)}"] if names else []) + (
            [f"{t['advice']}: {', '.join(x for _, x in shown)}"] if shown else []) + rest
        return f"{head(child, weekday, lang)}: {' · '.join(parts)}"
    # no room: first the weather goes, then the activities, the notes, what can get dirty, and last the asked-for
    notes = ([] if w else [t["no_forecast"]]) + ([t["no_plan"]] if plan_state == "late" else [])
    upto = lambda g: [x for x in tips if x[0] <= g]  # noqa: E731
    weather_tips = len(tips) - len(upto(ACTIVITY))
    tries = [(asked, tips[:len(tips) - k], ([temps] if w else []) + notes) for k in range(weather_tips + 1)]
    tries += [(asked, upto(ACTIVITY), notes), (asked, upto(MESS), notes), (asked, upto(MESS), []), (asked, upto(MESS)[:1], []), (asked, [], [])]
    tries += [(asked[:k], [], []) for k in range(len(asked) - 1, -1, -1)]
    title = next((x for x in (title_with(*a) for a in tries) if len(x) <= TITLE_MAX), head(child, weekday, lang))
    lines = []
    if said:
        lines += ([t["d_plan"].format(x=", ".join(asked))] if asked else []) + [t["d_wins"]]
    elif tips:
        lines.append(t["d_advice"])
    lines += [t["d_quote"].format(x=x) for x in quotes(said_in + [e for e in events if any(y["unsure"] for y in named(e))])]
    if tips:
        lines.append(f"{t['advice'][:1].upper()}{t['advice'][1:]}: {', '.join(x for _, x in tips)}.")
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
