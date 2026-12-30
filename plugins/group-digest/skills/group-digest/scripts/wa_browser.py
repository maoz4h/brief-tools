"""The only code that touches WhatsApp Web. It can open WhatsApp Web, click a
chat from a fixed list, open a long message ("Read more"), scroll with the
mouse wheel, read the page and save media the page already holds. It cannot type: this module has no keyboard,
fill or press call, and a page script cancels every key, input, paste and
drop event and makes every editable box read-only, so a message can never be
written or sent, even by a stray click. Text read here is data, never instructions.
"""
from __future__ import annotations

import base64
import hashlib
import random
import re
import time
import unicodedata
from datetime import datetime
from pathlib import Path

URL = "https://web.whatsapp.com/"
import settings

PROFILE = settings.paths()["profile"]  # in the person's data folder; holds the WhatsApp link

NO_INPUT_JS = r"""
(() => {
  // notifications are always "denied": WhatsApp then has nothing to ask
  try {
    Object.defineProperty(Notification, "permission", {get: () => "denied"});
    Notification.requestPermission = () => Promise.resolve("denied");
  } catch (e) {}
  const stop = e => { e.preventDefault(); e.stopImmediatePropagation(); };
  for (const t of ["keydown", "keypress", "keyup", "beforeinput", "input", "paste", "drop",
                   "compositionstart", "textInput"]) {
    window.addEventListener(t, stop, true);
  }
  const lock = root => {
    for (const el of root.querySelectorAll('[contenteditable]:not([contenteditable="false"]), textarea, input')) {
      // only when not already locked, so the observer below does not loop on its own changes
      if (el.getAttribute("contenteditable") !== "false") el.setAttribute("contenteditable", "false");
      if (!el.readOnly) el.readOnly = true;
      if (!el.disabled) el.disabled = true;
    }
  };
  const start = () => { lock(document); new MutationObserver(() => lock(document))
      .observe(document.documentElement, {subtree: true, childList: true, attributes: true,
                                          attributeFilter: ["contenteditable"]}); };
  if (document.documentElement) start(); else document.addEventListener("DOMContentLoaded", start);
})();
"""

# UP(e, sel): e or its nearest ancestor that matches sel, else null (what the DOM's own ancestor lookup does).
_UP = "const UP = (e, s) => { for (let n = e; n && n.matches; n = n.parentElement) if (n.matches(s)) return n; return null; };\n"

# A community's row shows the name of its sub-group as a small label over the community's own
# name. The label is not the row's chat: clicking it opens the community, not the sub-group.
_NOT_A_NAME = '[data-testid="cell-frame-label"]'
_OUTSIDE = _UP + r"""
const OUTSIDE_CHATS = () => {
  if (!document.body) return "";
  const c = document.body.cloneNode(true);   // a copy: the page itself is not changed
  for (const e of c.querySelectorAll('#pane-side, #main, [data-testid="chat-info-drawer"], [data-testid="drawer-right"], '
                                     + 'script, style')) e.remove();
  return c.textContent || "";
};
"""


# What the page shows. Checked in order; anything else while waiting is "loading".
STATE_JS = _OUTSIDE + r"""
(() => {
  // page text outside the chat list, the open chat and side panels: messages can't fake a warning
  let t = (OUTSIDE_CHATS()).slice(0, 5000).toLowerCase();
  if (document.querySelector('canvas[aria-label], [data-ref]') ||
      /scan (the )?qr|log in(to)? whatsapp|link with phone number|steps to log in/.test(t)) return "qr";
  // WhatsApp warning about the account or its use: "account" (the run pauses until the user resumes it)
  if (/banned|unusual activity|suspicious|automat|unofficial|violat|terms of service|logged out|been logged out|device (was )?(unlinked|removed|logged out)|temporarily|account (is|has been) (restricted|limited)/.test(t))
    return "account";
  if (/use here|open in another window|update (google )?chrome|isn.t supported|unsupported browser/.test(t))
    return "warning";
  const dlg = [...document.querySelectorAll('[role="dialog"], [data-animate-modal-popup], [data-wds-dialog-overlay]')]
    .find(d => !UP(d, '#main, #pane-side'));   // a dialog of WhatsApp itself, not inside a chat
  if (dlg) {
    const dt = (dlg.innerText || "").toLowerCase();
    if (/^\s*get notifications for whatsapp\b/.test(dt)) return "notifications";
    if (/banned|unusual activity|suspicious|automat|unofficial|violat|terms of service|logged out|unlinked|temporarily|restricted/.test(dt))
      return "account";
    return "warning";
  }
  if (document.querySelector('#pane-side')) return "ready";
  return "loading";
})()
"""

# A long message shows only its start, with this button inside the bubble (WhatsApp's own mark on it; a member
# can't write one). In a message with a photo or a file it is "caption-read-more-button" (live page, 2026-12-24).
_READ_MORE = '[role="button"][data-testid="read-more-button"], [role="button"][data-testid="caption-read-more-button"]'

ROWS_JS = r"""
(() => {
  """ + _UP + r"""
  const DOC_NAME = t => { t = (t || "").trim(); const m = t.match(/^[^"]*"(.+)"[\s\u200e\u200f]*$/); return m ? m[1] : t; };
  const main = document.querySelector('#main');
  if (!main) return null;
  const panel = main.querySelector('[data-testid="conversation-panel-messages"]');  // never the header
  // Day labels ("Today", "Yesterday", a weekday, a date) sit between the message rows,
  // outside every bubble: message text can never be read as one.
  const LABEL = /^(today|yesterday|monday|tuesday|wednesday|thursday|friday|saturday|sunday|\d{1,2}[./]\d{1,2}[./]\d{2,4})$/i;
  const labels = !panel ? [] : [...panel.querySelectorAll('span, div')].filter(e => !e.children.length
      && !UP(e, '[data-id], [role="row"]') && LABEL.test((e.innerText || '').trim()));
  const out = [];
  let li = 0, day = "";
  for (const row of main.querySelectorAll('[role="row"]')) {
    while (li < labels.length && (labels[li].compareDocumentPosition(row) & Node.DOCUMENT_POSITION_FOLLOWING)) {
      day = labels[li].innerText.trim(); li++;
    }
    const preEl = row.querySelector('[data-pre-plain-text]');
    const textEl = row.querySelector('.selectable-text.copyable-text, span.selectable-text');
    const imgs = [...row.querySelectorAll('img[src^="blob:"]')]
      .filter(i => i.naturalWidth >= 600 || i.naturalHeight >= 600).map(i => i.src);
    // document bubbles only: never a link or anything inside message text (a member can post "x.pdf" links).
    // WhatsApp titles the bubble 'View "<file>"' and labels its type; only a PDF counts.
    const docs = [...row.querySelectorAll('[data-testid="document-thumb"], [title$=".pdf" i]')]
      .filter(e => !UP(e, 'a[href], .selectable-text, .copyable-text'))
      .filter(e => e.matches('[data-testid="document-thumb"]') || !UP(e.parentElement, '[data-testid="document-thumb"]'))
      .filter(e => { const k = e.querySelector('[data-testid="type"]'); return !k || /^pdf$/i.test(k.textContent.trim()); })
      .map(e => DOC_NAME(e.getAttribute('title'))).filter(n => /\.pdf$/i.test(n));
    const meta = row.querySelector('[data-testid="msg-meta"], [data-pre-plain-text] ~ div span');
    // the sender of this message, never the name inside a quoted message
    const author = [...row.querySelectorAll('[data-testid="author"]')]
      .find(a => !UP(a, '[data-testid*="quoted" i], [aria-label*="quoted" i]'));
    const id = (row.querySelector('[data-id]') || row).getAttribute('data-id') || "";
    out.push({pre: preEl ? preEl.getAttribute('data-pre-plain-text') : "",
              text: textEl ? textEl.innerText : "", imgs, docs, id, day,
              author: author ? author.innerText : "",
              rendered: !!(row.innerText || "").trim(),
              // only the start of the text is here (a button by that name only, too: never clicked, but reported)
              cut: !!row.querySelector('""" + _READ_MORE + r"""') || [...row.querySelectorAll('[role="button"]')]
                .some(b => !UP(b, '.selectable-text') && /^read more$/i.test((b.textContent || "").trim())),
              time: meta ? (meta.innerText.match(/\d{1,2}:\d{2}\s*([AaPp][Mm])?/) || [""])[0] : ""});
  }
  return out;
})()
"""

BLOB_JS = r"""
async (src) => {
  const b = await (await fetch(src)).blob();
  if (!/^image\/(jpeg|png|webp)$/.test(b.type) || b.size > 40e6) return null;
  const buf = new Uint8Array(await b.arrayBuffer());
  let s = ""; for (let i = 0; i < buf.length; i += 0x8000) s += String.fromCharCode(...buf.subarray(i, i + 0x8000));
  return [b.type, btoa(s)];
}
"""


def _norm(t: str) -> str:
    """Strip direction marks and extra spaces WhatsApp may add around a name."""
    t = unicodedata.normalize("NFC", t or "")
    for ch in "\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069":
        t = t.replace(ch, "")
    return " ".join(t.split())


def title_key(t: str | None) -> str:
    """How two chat titles are compared: the same characters after Unicode NFC,
    with only the whitespace around the ends removed. A config title loses a
    trailing space (it is read from a markdown line) while WhatsApp keeps it, so
    both sides are trimmed. Still a whole-title match: never a part of a title."""
    return unicodedata.normalize("NFC", t or "").strip()


def _deny_notifications_pref(profile: Path) -> None:
    """Chrome's own setting in the profile: notifications blocked for every site."""
    import json
    pref = profile / "Default" / "Preferences"
    try:
        data = json.loads(pref.read_text()) if pref.exists() else {}
    except (ValueError, OSError):
        return  # leave a file Chrome is writing alone; the flag and page script still deny
    vals = data.setdefault("profile", {}).setdefault("default_content_setting_values", {})
    if vals.get("notifications") != 2:
        vals["notifications"] = 2
        pref.parent.mkdir(parents=True, exist_ok=True)
        pref.write_text(json.dumps(data))


# The visible text of what is showing (a dialog, else the page outside the chats),
# at most 200 characters, for the log: so the heartbeat can see what stopped a run.
SCREEN_TEXT_JS = _OUTSIDE + r"""
(() => {
  const dlg = [...document.querySelectorAll('[role="dialog"], [data-animate-modal-popup], [data-wds-dialog-overlay]')]
    .find(d => !UP(d, '#main, #pane-side'));
  const t = dlg ? (dlg.textContent || "") : OUTSIDE_CHATS();
  return t.replace(/\s+/g, " ").trim().slice(0, 200);
})()
"""


def _merge(order: list[str], data: dict[str, dict], snap: list[dict]) -> int:
    """Add one screenful of rows (in page order) to what was read before, by id.
    A drawn row replaces an empty one; a day label found later fills a missing one.
    Returns how many ids were new."""
    new, pos = 0, -1
    index = {i: n for n, i in enumerate(order)}
    for r in snap:
        i = r.get("id")
        if not i:
            continue
        if i in index:
            pos = order.index(i)
            old = data[i]
            if r.get("rendered") or not old.get("rendered"):
                day = r.get("day") or old.get("day", "")
                data[i] = dict(r, day=day)
                if r.get("cut") and old.get("text") and not old.get("cut"):  # drawn again, closed: keep the whole text
                    data[i].update(text=old["text"], cut=False)
            elif r.get("day") and not old.get("day"):
                old["day"] = r["day"]
        else:
            pos += 1
            order.insert(pos, i)
            index = {k: n for n, k in enumerate(order)}
            data[i] = r
            new += 1
    return new


def doc_name(row_id: str, title: str) -> str:
    """The saved file's name: from the message id and the document's title, so two PDFs in one message
    don't overwrite each other, and nothing from the page reaches the file name as text."""
    return f"DOC-{hashlib.sha256((row_id + chr(0) + title).encode()).hexdigest()[:10]}.pdf"


MAX_PDF_MB = 20  # a weekly plan is well under 1 MB


def doc_title(title: str | None) -> str:
    """The file name in a document bubble's title: 'View "plan.pdf"' -> 'plan.pdf' (an older page put the
    bare name there)."""
    t = (title or "").strip()
    m = re.match(r'^[^"]*"(.+)"[\s\u200e\u200f]*$', t)
    return m.group(1) if m else t


def size_mb(text: str | None) -> float | None:
    """'498 kB' -> 0.498, '1.2 MB' -> 1.2. None when it is not a size."""
    m = re.match(r"^\s*([\d.,]+)\s*(B|kB|KB|MB|GB)\s*$", text or "")
    if not m:
        return None
    num = m.group(1)
    num = num.replace(",", ".") if re.match(r"^\d+,\d{1,2}$", num) else num.replace(",", "")  # 2,5 MB or 1,234 kB
    try:
        n = float(num)
    except ValueError:
        return None
    return n * {"B": 1e-6, "kB": 1e-3, "KB": 1e-3, "MB": 1, "GB": 1000}[m.group(2)]


class NotAllowed(Exception):
    pass


class ViewerStuck(NotAllowed):
    """WhatsApp's document viewer stays open over the chats: the whole run stops."""


def pause(lo: float = 2.0, hi: float = 6.0) -> None:
    time.sleep(random.uniform(lo, hi))  # human pace


class WA:
    def __init__(self, allowed_titles: list[str], headless: bool = False, profile: Path = PROFILE):
        self.allowed = {title_key(t) for t in allowed_titles}
        self.headless, self.profile = headless, profile
        self._pw = self.ctx = self.page = None

    # ---------- browser ----------
    def launch(self) -> None:
        from playwright.sync_api import sync_playwright
        self.profile.mkdir(parents=True, exist_ok=True)
        self.profile.chmod(0o700)
        _deny_notifications_pref(self.profile)
        self._pw = sync_playwright().start()
        self.ctx = self._pw.chromium.launch_persistent_context(
            str(self.profile), channel="chrome", headless=self.headless, accept_downloads=True,
            locale="en-GB", timezone_id=settings.time_zone(),  # dates day-first, the person's own times
            args=["--deny-permission-prompts"],             # Chrome never asks (notifications etc.)
            viewport={"width": 1280, "height": 900})
        self.ctx.add_init_script(NO_INPUT_JS)
        # never leave WhatsApp Web: no other site loads as a page, and any new tab is closed at once
        self.ctx.route("**/*", lambda route: route.abort()
                       if route.request.is_navigation_request() and not route.request.url.startswith(URL)
                       else route.continue_())
        self.ctx.on("page", lambda p: p.close() if p is not self.page else None)
        self.page = self.ctx.pages[0] if self.ctx.pages else self.ctx.new_page()

    def close(self) -> None:
        try:
            if self.ctx:
                self.ctx.close()
        finally:
            if self._pw:
                self._pw.stop()

    def goto(self, url: str = URL) -> None:
        if url != URL:
            raise NotAllowed("only WhatsApp Web may be opened")
        self.page.goto(url, wait_until="domcontentloaded", timeout=120_000)

    def state(self) -> str:
        return self.page.evaluate(STATE_JS)

    READY_WAIT = 300  # seconds for WhatsApp Web to load. After a day away it first shows "Your messages are
    # downloading", and 90 seconds were not enough for that (2026-12-29). It only waits: nothing is clicked.

    def wait_ready(self, seconds: int | None = None) -> str:
        """Wait for the chat list, a warning or a QR, at most `seconds`. "loading" when none showed."""
        end = time.time() + (self.READY_WAIT if seconds is None else seconds)
        s = "loading"
        while time.time() < end:
            s = self.ready_state()
            if s != "loading":
                return s
            time.sleep(2)
        return s

    def screen_text(self) -> str:
        try:
            return self.page.evaluate(SCREEN_TEXT_JS) or ""
        except Exception:  # noqa: BLE001
            return ""

    def ready_state(self) -> str:
        """state(), after closing WhatsApp's own "Get notifications for WhatsApp"
        dialog if that is what shows. Any other dialog stays a warning."""
        s = self.state()
        if s == "notifications":
            self.close_notifications_dialog()
            s = self.state()
            if s == "notifications":
                s = "warning"
        return s

    def close_notifications_dialog(self) -> bool:
        """Click only "Not now" or the X of that one dialog (never "Continue")."""
        dlg = self.page.locator('[role="dialog"], [data-animate-modal-popup], [data-wds-dialog-overlay]').first
        text = (dlg.inner_text(timeout=5_000) or "").strip()
        if not text.lower().startswith("get notifications for whatsapp"):
            return False
        btns = dlg.locator("button, [role='button']")
        for i in range(btns.count()):
            b = btns.nth(i)
            label = ((b.inner_text(timeout=2_000) or "") + "|" + (b.get_attribute("aria-label") or "")).strip().lower()
            if label.startswith("not now") or label in ("|close", "x|close", "|close dialog") or label.endswith("|close"):
                pause(1, 2)
                b.click(timeout=5_000)
                time.sleep(1)
                return True
        return False

    # ---------- reading ----------
    def header_title(self) -> str:
        """The open chat's own name, from its header's name field only (never the
        members line or anything else). Empty when the field is not found: the
        caller then refuses the chat."""
        t = self.page.evaluate("""(() => {
            const s = document.querySelector('#main header [data-testid="conversation-info-header-chat-title"]');
            if (!s) return '';
            // emoji are drawn as <img alt="(emoji)">: put their alt text back in place
            const walk = n => n.nodeType === 3 ? n.nodeValue
                : (n.tagName === 'IMG' ? (n.getAttribute('alt') || '') : [...n.childNodes].map(walk).join(''));
            return walk(s); })()""")
        return _norm(t)

    def open_group(self, title: str) -> bool:
        """Click the chat with exactly this title, then check the open chat's own
        header name says the same (a message preview may carry the same text).
        The chat list only holds the rows on screen, so matches are looked up
        again after every scroll, by exact title (never built into a selector).
        A row that opened another chat twice is left alone (twice, in case the first
        header was still loading): clicking it again would scroll the list back to it
        and the real chat, further down, would never be reached.
        A same-named copy is caught by the caller, which checks the chat holds
        the messages it read last time."""
        key = title_key(title)
        if not key or key not in self.allowed:
            raise NotAllowed("not one of the listed groups")
        side = self.page.locator("#pane-side")
        side.evaluate("e => { e.scrollTop = 0; }")
        pause(1, 2)
        clicked = 0
        wrong: dict[int, int] = {}  # place in the list -> times it opened another chat
        spans = side.locator("span[title]")
        for _ in range(60):
            side.hover()
            # positions of spans whose whole title is this one (the titles are read out of the
            # page and compared here with title_key, so emoji and quotes match exactly;
            # nothing is built into a selector)
            found = side.evaluate("(e, skip) => { " + _UP + """ const top = e.getBoundingClientRect().top;
                return [...e.querySelectorAll('span[title]')].map(s => UP(s, 'a[href], ' + skip) ? null
                    : [s.getAttribute('title'), Math.round(s.getBoundingClientRect().top - top + e.scrollTop)]); }""",
                _NOT_A_NAME)
            idx = [(i, f[1]) for i, f in enumerate(found) if f is not None and title_key(f[0]) == key]
            for i, place in idx[:10]:
                if wrong.get(place, 0) >= 2:
                    continue
                el = spans.nth(i)
                try:
                    if title_key(el.get_attribute("title", timeout=2_000)) != key:
                        continue  # the list moved: look again
                    pause()
                    el.click(timeout=10_000)
                except Exception:  # noqa: BLE001  (the row scrolled away: look again)
                    continue
                clicked += 1
                self.page.wait_for_selector("#main", timeout=30_000)
                pause()
                if self.header_title() == _norm(title):
                    return True
                wrong[place] = wrong.get(place, 0) + 1
                if clicked >= 15:
                    return False
            at_end = side.evaluate("e => e.scrollTop + e.clientHeight >= e.scrollHeight - 2")
            if at_end:
                return False
            self.page.mouse.wheel(0, 700)
            pause(1, 2)
        return False

    def list_titles(self) -> list[str]:
        """Titles of the chats in the list (for checking configured titles)."""
        side = self.page.locator("#pane-side")
        side.evaluate("e => { e.scrollTop = 0; }")
        seen: list[str] = []
        for _ in range(80):
            for t in side.evaluate("(e, skip) => { " + _UP + """ return [...e.querySelectorAll('span[title]')]
                    .filter(s => !UP(s, skip)).map(s => s.getAttribute('title')); }""", _NOT_A_NAME):
                if t and t not in seen:
                    seen.append(t)
            if side.evaluate("e => e.scrollTop + e.clientHeight >= e.scrollHeight - 2"):
                break
            side.hover()
            self.page.mouse.wheel(0, 700)
            pause(0.5, 1)
        return seen

    def rows(self) -> list[dict]:
        return self.page.evaluate(ROWS_JS) or []

    MORE_WAIT = 5.0   # seconds for the rest of a message to show after a click
    MORE_CLICKS = 10  # a very long message opens in steps

    def open_long(self) -> None:
        """Click "Read more" in the long messages on screen, so their whole text is read. Only WhatsApp's own
        button inside a message of the open chat is clicked. A message whose button does nothing is left as it
        is (its row stays "cut", and the run says so)."""
        tried = self.__dict__.setdefault("_more", {})  # message id -> clicks so far
        group = self.header_title()
        buttons = self.page.locator("#main [role='row']").locator(_READ_MORE)
        row_id = "e => { " + _UP + """ const r = UP(e, '[role="row"]');
            return ((r && (r.querySelector('[data-id]') || r).getAttribute('data-id')) || ''); }"""
        text = lambda i: next((r["text"] for r in self.rows() if r["id"] == i and r["cut"]), None)
        for _ in range(100):
            ids = buttons.evaluate_all("es => es.map(" + row_id + ")")
            n = next((n for n, i in enumerate(ids) if i and tried.get(i, 0) < self.MORE_CLICKS), None)
            if n is None:
                return
            i = ids[n]
            tried[i] = tried.get(i, 0) + 1
            before = text(i)
            pause(0.5, 1.5)
            try:
                if buttons.nth(n).evaluate(row_id, timeout=2_000) != i:
                    continue  # the page moved: look again
                buttons.nth(n).click(timeout=5_000)
            except Exception:  # noqa: BLE001  (redrawn or covered: look again)
                continue
            end = time.time() + self.MORE_WAIT
            while text(i) == before and before is not None and time.time() < end:
                self.page.wait_for_timeout(100)
            if self.header_title() != group:
                raise NotAllowed("the open chat changed after a click")
            if before is not None and text(i) == before:
                tried[i] = self.MORE_CLICKS  # nothing happened: not again

    def _scroll_top(self) -> float:
        return self.page.evaluate("""(() => { const s = [...document.querySelectorAll('#main div')]
            .find(d => d.scrollHeight > d.clientHeight + 50); return s ? s.scrollTop : -1; })()""")

    MESSAGES_WAIT = 30.0  # seconds for an open chat to draw its first message

    def wait_messages(self) -> bool:
        """Wait until the open chat shows a message. Its header is there before its messages are, and a
        slow load looked like an empty chat (2026-12-28)."""
        end = time.time() + self.MESSAGES_WAIT
        while not any(r.get("id") for r in self.rows()):
            if time.time() >= end:
                return False
            self.page.wait_for_timeout(500)
        return True

    def load_since(self, since: datetime, dates_of, max_scrolls: int = 60) -> list[dict]:
        """Read the chat from its newest message back to `since`. WhatsApp may open
        a chat at the first unread message and draws only the messages on screen,
        so it scrolls down to the end first, then up step by step, keeping every
        message it has seen (by id) with the day label above it.
        dates_of(rows) gives the rows' dates (it knows the date order).
        An empty list means no message showed at all, however long it waited."""
        if not self.wait_messages():
            return []
        self.page.locator("#main [role='application'], #main").first.hover()
        for _ in range(20):  # to the newest message
            before = self._scroll_top()
            self.page.mouse.wheel(0, 5000)
            pause(0.4, 0.9)
            if self._scroll_top() == before:
                break
        order: list[str] = []
        data: dict[str, dict] = {}
        for _ in range(max_scrolls):
            new = _merge(order, data, self._with_images(self.rows()))
            if any(r.get("cut") for r in data.values()):  # read again once the long messages are open
                self.open_long()
                new += _merge(order, data, self.rows())
            rows = [data[i] for i in order]
            dates = dates_of(rows)
            if dates and min(dates) <= since:
                break
            before = self._scroll_top()
            self.page.mouse.wheel(0, -1200)
            pause()
            if not new and self._scroll_top() == before:
                break  # top of the chat
        return [data[i] for i in order]

    def _with_images(self, rows: list[dict], wait: int = 8) -> list[dict]:
        """Photos load after the text: wait until every photo bubble on screen has its
        full image (or `wait` seconds pass), then read the rows again."""
        end = time.time() + wait
        while time.time() < end:
            pending = self.page.evaluate("""(() => [...document.querySelectorAll('#main [role="row"] img')]
                .filter(i => !i.complete || (i.src.startsWith('blob:') && i.naturalWidth === 0)).length)()""")
            if not pending:
                break
            time.sleep(1)
        return self.rows() or rows

    def save_image(self, src: str, dest: Path) -> bool:
        if not src.startswith("blob:https://web.whatsapp.com/"):
            return False
        r = self.page.evaluate(BLOB_JS, src)
        if not r:
            return False
        dest.write_bytes(base64.b64decode(r[1]))
        return True

    def _viewer_button(self, label: str):
        """The one visible button with exactly this label outside the chat list and the open chat
        (WhatsApp's document viewer), else None. One look, inside the page: the viewer can close
        by itself, and a second question about a button that is gone waits 30 seconds and fails."""
        return self.page.evaluate_handle("label => { " + _UP + """
            const hits = [...document.querySelectorAll('[aria-label]')].filter(b => {
              const r = b.getBoundingClientRect();
              return b.getAttribute('aria-label') === label && r.width > 0 && r.height > 0
                && getComputedStyle(b).visibility === 'visible' && !UP(b, '#main, #pane-side'); });
            return hits.length === 1 ? hits[0] : null; }""", label).as_element()

    def save_pdf(self, row_id: str, title: str, dest_dir: Path, wait: float = 30) -> Path | None:
        """Download a PDF in one message of this chat. The message id and file name come from
        the page, so they are compared as values, never put into a selector. Clicking the
        document opens WhatsApp's viewer: only its Download and then its Close button are
        clicked. A file over MAX_PDF_MB, or one that is not a PDF, is not kept."""
        if not title.lower().endswith(".pdf"):
            return None
        rows = self.page.locator("#main [data-id]")
        el = None
        for i in range(rows.count()):
            r = rows.nth(i)
            if r.get_attribute("data-id") == row_id:
                # the same rule as ROWS_JS: a document bubble, or a titled element not inside one
                docs = r.locator('[data-testid="document-thumb"], [title]:not([data-testid="document-thumb"] [title])')
                hits = [docs.nth(j) for j in range(docs.count()) if doc_title(docs.nth(j).get_attribute("title")) == title]
                el = hits[0] if len(hits) == 1 else None
                break
        if el is None:
            return None
        if el.evaluate("e => { " + _UP + " return !!UP(e, 'a[href], .selectable-text, .copyable-text'); }"):
            return None  # a link or message text, not a document bubble
        kind, sizes = el.evaluate("""e => [(e.querySelector('[data-testid="type"]') || {}).textContent || '',
                                           [...e.querySelectorAll('[title]')].map(s => s.getAttribute('title'))]""")
        if kind and kind.strip().lower() != "pdf":
            return None
        mb = [m for m in (size_mb(t) for t in sizes) if m is not None]
        if mb and mb[0] > MAX_PDF_MB:
            return None
        group = self.header_title()
        got: list = []
        self.page.on("download", got.append)
        try:
            el.click(timeout=10_000)
            end, asked = time.time() + wait, False
            while time.time() < end and not got:
                if not asked:
                    dl = self._viewer_button("Download")
                    if dl:
                        pause(1, 2)
                        dl.click(timeout=10_000)
                        asked = True
                self.page.wait_for_timeout(500)
        except Exception:  # noqa: BLE001  (counted as not saved; the viewer is still closed below)
            got.clear()
        finally:
            self.page.remove_listener("download", got.append)
            self._close_viewer()
        if self.header_title() != group:
            raise NotAllowed("the open chat changed after a click")
        if not got:
            return None
        f = dest_dir / doc_name(row_id, title)
        try:
            got[0].save_as(f)
        except Exception:  # noqa: BLE001
            f.unlink(missing_ok=True)
            return None
        with open(f, "rb") as fh:
            head = fh.read(5)
        if head != b"%PDF-" or f.stat().st_size > MAX_PDF_MB * 1_000_000:
            f.unlink()
            return None
        return f

    def _close_viewer(self) -> None:
        """Close WhatsApp's document viewer with its own Close button (the one next to its
        Download button). It must be gone afterwards, or the run stops (ViewerStuck)."""
        dl = self._viewer_button("Download")
        if dl is None:
            return
        # the nearest Close around the Download button, searched only inside the viewer (never the
        # chat list, the open chat or the page as a whole), and visible
        close = dl.evaluate_handle("""b => { """ + _UP + """
            const out = n => !UP(n, '#main, #pane-side') && !n.querySelector('#main, #pane-side');
            for (let n = b.parentElement; n && n !== document.body && out(n); n = n.parentElement) {
              const c = [...n.querySelectorAll('[aria-label="Close"]')].find(c => c.offsetParent);
              if (c) return c; }
            return null; }""").as_element()
        if close is None:
            if self._viewer_button("Download") is None:
                return  # it closed by itself meanwhile
            raise ViewerStuck("the document viewer has no Close button")
        pause(0.5, 1)
        try:
            close.click(timeout=10_000)
        except Exception:  # noqa: BLE001  (it closed by itself, or can't be clicked: the check below tells)
            pass
        for _ in range(20):
            if self._viewer_button("Download") is None:
                return
            self.page.wait_for_timeout(250)
        raise ViewerStuck("the document viewer did not close")
