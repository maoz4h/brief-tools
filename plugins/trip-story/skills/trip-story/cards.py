"""One card at a time: Morning's card engine, copied so trip-story works without Morning.

Don't change the code between the marks here. Change it in plugins/morning/skills/morning/morning.py and copy it;
tests/test_trip.py fails when the two differ."""
import json
import re

TITLE = "Your trip, one card at a time, with a Send answers button at the end."

# --- copied from morning.py ---
TIERS = ("urgent", "risk", "today", "rest")  # urgent today, security or quality risk, time-bound, the rest
KINDS = ("ask", "info", "pick")              # buttons, "Got it", or several options to tick
MAX_CARDS = 60
LABELS = {
    "back": "Back", "skip": "Skip", "got_it": "Got it", "add": "Add selected", "none": "None",
    "progress": "{done} of {total} answered", "send": "Send answers", "summary": "Your answers",
    "skipped": "skipped", "header": "Morning answers", "no_date": "no date",
    "copy": "Copy these answers into the chat and send them:",
    "type": "Or type your own answer", "reply": "Reply", "note": "note", "empty": "Type something first",
}
NOTE_MAX = 300  # a typed reply: one line, cut at this length
_URL = re.compile(r"https?://[^\s\"'<>`\\]+\Z")


def _text(v, limit):
    """Non-empty text on one line: a line break in a title or button could add a fake line to the answers.
    Half an emoji (a subject cut in the middle of one) is refused too: it can't be printed."""
    return (isinstance(v, str) and v.strip() != "" and len(v) <= limit
            and not re.search(r"[\x00-\x1f\x7f\u2028\u2029\ud800-\udfff]", v))


def _plain(t, tag=False):
    """Title and tag text come from email and pages. In the answers line, the first ' \u2014 ' after the tag
    starts the answer and '[...]' holds the tag, so a dash in a title can't pass as part of an answer
    (such as '\u2014 note: pay now', which reads as the person's own words)."""
    t = re.sub(r"[\u2013\u2014\u2015\u2012]", "-", t)
    return t.replace("[", "(").replace("]", ")") if tag else t


def load_cards(raw):
    """(doc, problems). doc = {"date", "dir", "labels", "cards": [...]}, cards in priority order (tier, then
    the order the run wrote them), each with its number "n". Any problem means: post the text message instead."""
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        return None, ["the cards file isn't JSON"]
    if isinstance(data, list):
        data = {"cards": data}
    if not isinstance(data, dict) or not isinstance(data.get("cards"), list):
        return None, ["the cards file needs a \"cards\" list"]
    problems, cards = [], []
    if not data["cards"]:
        problems.append("no cards")
    if len(data["cards"]) > MAX_CARDS:
        problems.append("more than %d cards" % MAX_CARDS)
    for i, c in enumerate(data["cards"][:MAX_CARDS], 1):
        where = "card %d" % i
        if not isinstance(c, dict):
            problems.append(where + ": not an object")
            continue
        tier = c.get("tier", "rest")
        kind = c.get("kind", "info")
        card = {"tier": tier, "kind": kind}
        if tier not in TIERS:
            problems.append(where + ": tier must be one of " + ", ".join(TIERS))
        if kind not in KINDS:
            problems.append(where + ": kind must be one of " + ", ".join(KINDS))
        for key, limit in (("tag", 40), ("title", 200)):
            if not _text(c.get(key), limit):
                problems.append("%s: %s must be text, at most %d characters" % (where, key, limit))
            else:
                card[key] = _plain(c[key].strip(), key == "tag")
        ctx = c.get("context", [])
        if isinstance(ctx, str):
            ctx = [ctx]
        if not isinstance(ctx, list) or not all(_text(x, 300) for x in ctx) or len(ctx) > 8:
            problems.append(where + ": context must be up to 8 lines of text")
            ctx = []
        card["context"] = [x.strip() for x in ctx]
        links = c.get("links", [])
        good = []
        if not isinstance(links, list) or len(links) > 8:
            problems.append(where + ": links must be a list of up to 8")
            links = []
        for ln in links:
            if isinstance(ln, str):
                ln = {"label": ln, "url": ln}
            url = ln.get("url") if isinstance(ln, dict) else None
            label = ln.get("label") if isinstance(ln, dict) else None
            if not (isinstance(url, str) and _URL.match(url) and len(url) <= 2000):
                problems.append(where + ": a link must be a plain http or https address")
                continue
            good.append({"label": label.strip() if _text(label, 80) else url[:80], "url": url})
        card["links"] = good
        answers = c.get("answers")
        if kind == "info":
            if answers is None:
                answers = [None]  # the labels' "Got it"
            elif not (isinstance(answers, list) and len(answers) == 1 and _text(answers[0], 40)
                      and "\u00b7" not in answers[0]):
                problems.append(where + ": an info card has one button, at most 40 characters, without '\u00b7'")
                answers = [None]
        elif kind == "ask":
            if not (isinstance(answers, list) and 2 <= len(answers) <= 5 and all(_text(a, 40) for a in answers)
                    and len({a.strip() for a in answers}) == len(answers) and not any("\u00b7" in a for a in answers)):
                problems.append(where + ": an ask card needs 2 to 5 different answers, each at most 40 characters, "
                                "without '\u00b7' (it comes before a typed note in the answers)")
                answers = []
        else:
            opts_ = c.get("options")
            if not (isinstance(opts_, list) and 1 <= len(opts_) <= 15 and all(_text(o, 100) for o in opts_)
                    and len({o.strip() for o in opts_}) == len(opts_) and not any("|" in o or "\u00b7" in o for o in opts_)):
                problems.append(where + ": a pick card needs 1 to 15 different options, each at most 100 characters, "
                                "without '|' or '\u00b7' (they separate the ticked ones and a typed note in the answers)")
                opts_ = []
            card["options"] = [o.strip() for o in opts_]
            answers = None
        if answers is not None:
            card["answers"] = [a.strip() if isinstance(a, str) else a for a in answers]
        if "item" in c:
            if isinstance(c["item"], int) and not isinstance(c["item"], bool) and c["item"] > 0:
                card["item"] = c["item"]
            else:
                problems.append(where + ": item must be the item's number in the text message")
        if "dir" in c:
            if c["dir"] in ("ltr", "rtl"):
                card["dir"] = c["dir"]
            else:
                problems.append(where + ": dir must be ltr or rtl")
        if _text(c.get("section"), 80):
            card["section"] = c["section"].strip()
        card["_i"] = i
        cards.append(card)
    cards.sort(key=lambda c: (TIERS.index(c["tier"]) if c["tier"] in TIERS else len(TIERS), c["_i"]))
    for n, c in enumerate(cards, 1):
        c["n"] = n
        del c["_i"]
    labels = dict(LABELS)
    extra = data.get("labels") or {}
    if not isinstance(extra, dict):
        problems.append("labels must be an object")
        extra = {}
    for k, v in extra.items():
        if k not in LABELS:
            problems.append("unknown label '%s'" % k)
        elif not _text(v, 60):
            problems.append("label '%s' must be short text" % k)
        else:
            labels[k] = v
    if "{done}" not in labels["progress"] or "{total}" not in labels["progress"]:
        problems.append("the progress label needs {done} and {total}")
    direction = data.get("dir", "ltr")
    if direction not in ("ltr", "rtl"):
        problems.append("dir must be ltr or rtl")
    day = data.get("date", "")
    if day and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(day)):
        problems.append("date must be YYYY-MM-DD")
    note = labels["note"]
    if any(ch in note for ch in "\u00b7:|") or any(ch in labels[k] for k in ("skipped", "none") for ch in "\u00b7"):
        problems.append("the note label can't contain '\u00b7', ':' or '|', and skipped and none can't contain '\u00b7'")
    for c in cards:
        if c.get("answers") == [None]:
            c["answers"] = [labels["got_it"]]
        for b in (c.get("answers") or []) + (c.get("options") or []):
            if isinstance(b, str) and (b.lower().startswith(note.lower() + ":")
                                       or b in (labels["skipped"], labels["none"])):
                problems.append("card %d: a button can't start with '%s:' or be the skipped or none label"
                                % (c["n"], note))
    return {"date": day, "dir": direction, "labels": labels, "cards": cards}, problems


def _script_json(obj):
    """JSON that is safe inside a <script> element. Quotes, backslashes, '<', '>', '&' and control characters
    inside the text become \\x escapes, never \\u ones: some apps decode \\u on the way to show_widget, which would
    turn an escaped '<' in a title back into a real one."""
    def esc(found):
        t = found.group(0)
        ch = json.loads('"%s"' % t) if t[0] == "\\" else t
        return "\\x%02x" % ord(ch) if ord(ch) < 256 else " "
    return re.sub("\\\\(?:u[0-9a-f]{4}|.)|[<>&\u2028\u2029]", esc,
                  json.dumps(obj, ensure_ascii=False, separators=(",", ":")))


def cards_widget(doc):
    """The widget code for show_widget: one card at a time, a progress bar, Back and Skip, and at the end one
    button that puts every answer in the chat box (sendPrompt), so the person sends them as their own message."""
    return (WIDGET.replace("__DIR__", doc["dir"]).replace("__NOTEMAX__", str(NOTE_MAX))
            .replace("__DATA__", _script_json(doc)))


# No \u escape may reach the printed code (see _script_json): the ones below are Python's, printed as characters.
WIDGET = """<h2 class="sr-only">Morning, one card at a time, with a Send answers button at the end.</h2>
<style>
#mc{padding:1rem 0}#mc .bar{height:6px;border-radius:3px;background:var(--bg-neutral);overflow:hidden}
#mc .fill{height:100%;background:var(--fill-accent);width:0}
#mc .top{display:flex;justify-content:space-between;align-items:center;gap:8px;margin:0 0 8px;font-size:13px;color:var(--text-secondary)}
#mc .card{background:var(--surface-2);border:0.5px solid var(--border);border-radius:12px;padding:1rem 1.25rem;margin-top:12px}
#mc .tag{display:inline-block;font-size:12px;padding:2px 10px;border-radius:var(--radius);background:var(--bg-neutral);color:var(--text-secondary)}
#mc .t-urgent{background:var(--bg-danger);color:var(--text-danger)}#mc .t-risk{background:var(--bg-warning);color:var(--text-warning)}
#mc .t-today{background:var(--bg-accent);color:var(--text-accent)}
#mc h3{margin:10px 0 6px}#mc ul{margin:0 0 8px;padding-inline-start:1.1rem;font-size:14px;color:var(--text-secondary)}
#mc .links a{display:inline-block;margin:0 12px 6px 0;font-size:14px;color:var(--text-accent)}
#mc .row{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}#mc button[aria-pressed="true"]{background:var(--bg-accent);color:var(--text-accent)}
#mc .note{display:flex;gap:8px;margin-top:12px}#mc .note input{flex:1;min-width:0}#mc .err{font-size:13px;color:var(--text-danger);margin-top:4px}
#mc .sum div{padding:6px 0;border-bottom:0.5px solid var(--border);font-size:14px;cursor:pointer}
</style>
<div id="mc" dir="__DIR__"><div class="top"><span id="mc-p"></span><span class="row" style="margin:0"><button type="button" id="mc-back"></button><button type="button" id="mc-skip"></button></span></div>
<div class="bar"><div class="fill" id="mc-f"></div></div><div id="mc-body"></div></div>
<script>
(function(){
var D=__DATA__,L=D.labels,C=D.cards,SKIP={},A=C.map(function(){return null}),T=C.map(function(){return []}),N=C.map(function(){return ""}),NOTE={},i=0;
var $=function(id){return document.getElementById(id)};
function el(tag,cls,text){var e=document.createElement(tag);if(cls)e.className=cls;if(text!=null)e.textContent=text;return e}
function paint(b,on){b.setAttribute("aria-pressed",on?"true":"false");b.style.background=on?"var(--bg-accent)":"";
 b.style.color=on?"var(--text-accent)":"";b.style.borderColor=on?"var(--fill-accent)":"";b.style.fontWeight=on?"500":""}
function btn(text,fn,pressed){var b=el("button",null,text);b.type="button";if(pressed!=null)paint(b,pressed);b.addEventListener("click",fn);return b}
function tick(b,o,on){b.textContent=(on?"\u2713 ":"")+o;paint(b,on)}
function done(){return A.filter(function(a){return a!==null&&a!==SKIP}).length}
function nextOpen(from){for(var k=from;k<C.length;k++)if(A[k]===null)return k;return C.length}
function answer(v){A[i]=v;i=nextOpen(i+1);draw()}
function clean(t){return String(t).replace(/[\\x00-\\x1f\\x7f\\s]+/g," ").trim().slice(0,__NOTEMAX__)}
function shown(k){var a=A[k],t=clean(N[k]);if(a===null||a===SKIP)return L.skipped;var b=Array.isArray(a)?(a.length?a.join(" | "):L.none):a;
 if(a===NOTE)return L.note+": "+t;return t?b+" \u00b7 "+L.note+": "+t:b}
function draw(){
 var n=done();$("mc-p").textContent=L.progress.replace("{done}",n).replace("{total}",C.length);
 $("mc-f").style.width=Math.round(100*n/C.length)+"%";
 $("mc-back").textContent=L.back;$("mc-skip").textContent=L.skip;
 $("mc-back").style.visibility=i>0?"visible":"hidden";$("mc-skip").style.visibility=i<C.length?"visible":"hidden";
 var body=$("mc-body");body.textContent="";var card=el("div","card");body.appendChild(card);
 if(i>=C.length){
  card.appendChild(el("h3",null,L.summary));var s=el("div","sum");
  C.forEach(function(c,k){var r=el("div",null,c.n+". "+c.title+" \u2014 "+shown(k));r.setAttribute("dir",c.dir||D.dir);r.addEventListener("click",function(){i=k;draw()});s.appendChild(r)});
  card.appendChild(s);var row=el("div","row");row.appendChild(btn(L.send+" \u2197",send));card.appendChild(row);return}
 var c=C[i];card.setAttribute("dir",c.dir||D.dir);card.appendChild(el("span","tag t-"+c.tier,c.tag));card.appendChild(el("h3",null,c.n+". "+c.title));
 if(c.context.length){var u=el("ul");c.context.forEach(function(x){u.appendChild(el("li",null,x))});card.appendChild(u)}
 if(c.links.length){var ls=el("div","links");c.links.forEach(function(l){if(!/^https?:\\/\\//.test(l.url))return;var a=el("a",null,l.label+" \u2197");a.setAttribute("href",l.url);a.setAttribute("target","_blank");a.setAttribute("rel","noopener noreferrer");ls.appendChild(a)});card.appendChild(ls)}
 var row=el("div","row");
 if(c.kind==="pick"){var sel=T[i],add=btn(L.add,function(){answer(c.options.filter(function(o){return sel.indexOf(o)>=0}))}),
  none=btn(L.none,function(){sel.length=0;answer([])},Array.isArray(A[i])&&!A[i].length);
  function count(){add.textContent=sel.length?L.add+" ("+sel.length+")":L.add}
  c.options.forEach(function(o){var b=btn(o,function(){var k=sel.indexOf(o);if(k<0)sel.push(o);else sel.splice(k,1);tick(b,o,k<0);
   paint(none,false);count()});tick(b,o,sel.indexOf(o)>=0);row.appendChild(b)});
  count();card.appendChild(row);row=el("div","row");row.appendChild(add);row.appendChild(none)}
 else c.answers.forEach(function(a){row.appendChild(btn(a,function(){answer(a)},A[i]===a?true:null))});
 card.appendChild(row);var k=i,nr=el("div","note"),inp=el("input"),err=el("div","err");inp.type="text";inp.value=N[k];
 inp.setAttribute("placeholder",L.type);inp.setAttribute("aria-label",L.type);inp.setAttribute("maxlength",String(__NOTEMAX__));
 function reply(){N[k]=inp.value;if(!clean(N[k])){err.textContent=L.empty;return}answer(NOTE)}
 inp.addEventListener("input",function(){N[k]=inp.value;err.textContent="";if(A[k]===NOTE&&!clean(N[k])){A[k]=null;
  var n=done();$("mc-p").textContent=L.progress.replace("{done}",n).replace("{total}",C.length);$("mc-f").style.width=Math.round(100*n/C.length)+"%"}});
 inp.addEventListener("keydown",function(e){if(e.key==="Enter"&&!e.isComposing){e.preventDefault();reply()}});
 nr.appendChild(inp);nr.appendChild(btn(L.reply,reply,A[k]===NOTE?true:null));card.appendChild(nr);card.appendChild(err)}
function send(){var out=[L.header+(D.date?" "+D.date:"")+":"];
 C.forEach(function(c,k){out.push(c.n+". ["+c.tag+"] "+(c.title.length>70?c.title.slice(0,69)+"\u2026":c.title)+" \u2014 "+shown(k))});
 var text=out.join("\\n");if(typeof sendPrompt==="function"){sendPrompt(text);return}
 var card=$("mc-body").firstChild;card.appendChild(el("p",null,L.copy));var pre=el("pre",null,text);pre.style.whiteSpace="pre-wrap";card.appendChild(pre)}
$("mc-back").addEventListener("click",function(){if(i>0){i--;draw()}});
$("mc-skip").addEventListener("click",function(){if(i<C.length){if(A[i]===null)A[i]=SKIP;i=nextOpen(i+1);if(i>=C.length&&A.indexOf(null)>=0)i=A.indexOf(null);draw()}});
draw()})();
</script>"""
# --- end of the copy ---


def widget(doc):
    return cards_widget(doc).replace("Morning, one card at a time, with a Send answers button at the end.", TITLE, 1)
