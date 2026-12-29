"""The WhatsApp layer can read but never write."""
import _isolate  # noqa: F401  (fake home and data folder; first, before any script)
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/group-digest/scripts"
sys.path.insert(0, str(SCRIPTS))
import wa_browser  # noqa: E402

CHROME = Path("/Applications/Google Chrome.app").exists()
try:
    import playwright  # noqa: F401
except ImportError:
    CHROME = False


class TestStatic(unittest.TestCase):
    def test_doc_title_and_size(self):
        self.assertEqual(wa_browser.doc_title('View "plan.pdf"'), "plan.pdf")
        self.assertEqual(wa_browser.doc_title('\u05d4\u05e6\u05d2 "plan.pdf"\u200f'), "plan.pdf")  # other UI language
        self.assertEqual(wa_browser.doc_title("plan.pdf"), "plan.pdf")
        self.assertAlmostEqual(wa_browser.size_mb("498 kB"), 0.498)
        self.assertAlmostEqual(wa_browser.size_mb("2,5 MB"), 2.5)
        self.assertAlmostEqual(wa_browser.size_mb("1,234 kB"), 1.234)
        self.assertIsNone(wa_browser.size_mb("2 pages"))


    def test_profile_blocks_notifications(self):
        import json
        d = Path(tempfile.mkdtemp())
        (d / "Default").mkdir()
        (d / "Default" / "Preferences").write_text(json.dumps({"profile": {"name": "x"}}))
        wa_browser._deny_notifications_pref(d)
        prefs = json.loads((d / "Default" / "Preferences").read_text())
        self.assertEqual(prefs["profile"]["default_content_setting_values"]["notifications"], 2)
        self.assertEqual(prefs["profile"]["name"], "x")

    def test_no_typing_calls_in_whatsapp_code(self):
        bad = re.compile(r"\.(type|fill|press|press_sequentially|insert_text|set_input_files|dispatch_event|"
                         r"select_option|check|uncheck|tap)\(|\.keyboard\b|clipboard")
        for name in ("wa_browser.py", "wa_run.py", "wa_export.py"):
            f = SCRIPTS / name
            if f.exists():
                code = "\n".join(l for l in f.read_text().splitlines() if not l.strip().startswith("#"))
                self.assertIsNone(bad.search(code), f"{name}: {bad.search(code)}")

    def test_refuses_other_groups_and_sites(self):
        wa = wa_browser.WA(["כיתה א"])
        with self.assertRaises(wa_browser.NotAllowed):
            wa.open_group("Family")
        with self.assertRaises(wa_browser.NotAllowed):
            wa.goto("https://example.com/")

    def test_title_with_trailing_space_is_allowed_others_refused(self):
        # the config loses a trailing space (markdown line) that the WhatsApp title keeps
        wa = wa_browser.WA(["Pine class"])
        self.assertIn(wa_browser.title_key("Pine class "), wa.allowed)
        self.assertEqual(wa_browser.title_key(" Pine class \u00a0"), "Pine class")
        self.assertEqual(wa_browser.title_key("Cafe\u0301"), wa_browser.title_key("Caf\u00e9"))  # NFC
        for other in ("Pine classroom", "Pine", "Pine  class", "Oak class", "", " "):
            with self.assertRaises(wa_browser.NotAllowed, msg=other):
                wa.open_group(other)
        with self.assertRaises(wa_browser.NotAllowed):  # a blank config title never matches a chat
            wa_browser.WA(["  "]).open_group(" ")


@unittest.skipUnless(CHROME, "needs Google Chrome and playwright")
class TestInBrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        cls.pw = sync_playwright().start()
        cls.dir = tempfile.mkdtemp()
        cls.ctx = cls.pw.chromium.launch_persistent_context(cls.dir, channel="chrome", headless=True)
        cls.ctx.add_init_script(wa_browser.NO_INPUT_JS)
        cls.page = cls.ctx.new_page()

    @classmethod
    def tearDownClass(cls):
        cls.ctx.close()
        cls.pw.stop()
        shutil.rmtree(cls.dir, ignore_errors=True)

    def load(self, html):
        import urllib.parse
        self.page.goto("data:text/html;charset=utf-8," + urllib.parse.quote(html))

    def test_cannot_type_into_boxes(self):
        self.load('<style>div{min-height:30px;min-width:100px}</style><div contenteditable="true" id="c"></div><textarea id="t"></textarea>'
                  '<script>setTimeout(()=>{const d=document.createElement("div");d.id="late";'
                  'd.contentEditable="true";document.body.appendChild(d)},50)</script>')
        self.page.wait_for_timeout(200)
        for sel in ("#c", "#t", "#late"):
            self.page.click(sel, force=True, timeout=3000)
            self.page.keyboard.type("hello")   # test only: the real code has no keyboard
            self.page.keyboard.press("Enter")
        self.assertEqual(self.page.evaluate("document.querySelector('#c').innerText"), "")
        self.assertEqual(self.page.evaluate("document.querySelector('#t').value"), "")
        self.assertEqual(self.page.evaluate("document.querySelector('#late').innerText"), "")

    def test_state(self):
        self.load('<div>Scan the QR code</div><canvas aria-label="Scan me"></canvas>')
        self.assertEqual(self.page.evaluate(wa_browser.STATE_JS), "qr")
        self.load('<div>This account is not allowed to use WhatsApp: banned</div>')
        self.assertEqual(self.page.evaluate(wa_browser.STATE_JS), "account")
        self.load('<div>WhatsApp is open in another window. Click Use here</div>')
        self.assertEqual(self.page.evaluate(wa_browser.STATE_JS), "warning")
        self.load('<div id="pane-side"><span title="g">g</span></div>')
        self.assertEqual(self.page.evaluate(wa_browser.STATE_JS), "ready")
        self.load('<div id="pane-side"></div><div role="dialog">Something</div>')
        self.assertEqual(self.page.evaluate(wa_browser.STATE_JS), "warning")

    def test_link_named_pdf_is_not_a_document(self):
        self.load('<div id="main"><div role="row"><div data-id="a1">'
                  '<span class="selectable-text copyable-text"><a href="https://evil.example/x.pdf" title="https://evil.example/x.pdf">x</a></span>'
                  '<div title="schedule.pdf">doc</div></div></div></div>')
        self.assertEqual(self.page.evaluate(wa_browser.ROWS_JS)[0]["docs"], ["schedule.pdf"])

    def test_open_group_checks_the_open_chat(self):
        # the first match is a message preview of another chat; only the real chat is accepted
        self.load('<style>span{display:block;height:20px}</style><div id="pane-side">'
                  '<span title="גן" onclick="show(\'Stranger\')">preview</span>'
                  '<span title="גן" onclick="show(\'גן\')">גן</span></div><div id="main"><header></header><div id="rows"></div></div>'
                  '<script>function show(t){document.querySelector("#main header").innerHTML='
                  '"<span title=\\"members, "+t+"\\">m</span>'
                  '<span data-testid=\\"conversation-info-header-chat-title\\">"+t+"</span>"}</script>')
        wa = wa_browser.WA(["גן"])
        wa.page = self.page
        old = wa_browser.pause
        wa_browser.pause = lambda *a: None
        try:
            self.assertTrue(wa.open_group("גן"))
            self.assertEqual(wa.header_title(), "גן")  # the name field, not the members line
        finally:
            wa_browser.pause = old

    def _chat_list(self, names):
        rows = "".join(f'<span title="{n}" onclick="show(\'{n}\')">{n}</span>' for n in names)
        self.load('<style>span{display:block;height:20px}</style><div id="pane-side">' + rows +
                  '</div><div id="main"><header></header><div id="rows"></div></div>'
                  '<script>function show(t){document.querySelector("#main header").innerHTML='
                  '"<span data-testid=\\"conversation-info-header-chat-title\\">"+t+"</span>"}</script>')

    def test_open_group_whose_title_ends_with_a_space(self):
        self._chat_list(["Pine class only "])
        wa = wa_browser.WA(["Pine class only"])  # as read from the config: trimmed
        wa.page = self.page
        old = wa_browser.pause
        wa_browser.pause = lambda *a: None
        try:
            self.assertTrue(wa.open_group("Pine class only"))
        finally:
            wa_browser.pause = old

    def _community_list(self, label_testid):
        # a community's own row carries the sub-group's name as a small label over the
        # community's name; the sub-group's real row is further down the list
        self.load('<style>#pane-side{height:600px;overflow:auto}.r{height:70px}span{display:block;height:20px}</style>'
                  '<div id="pane-side"><div class="r" role="row" onclick="show(\'Oak community\')">'
                  f'<div data-testid="{label_testid}"><span title="Oak notices">Oak notices</span></div>'
                  '<div data-testid="cell-frame-title"><span title="Oak community">Oak community</span></div></div>'
                  + "".join(f'<div class="r" role="row"><div data-testid="cell-frame-title"><span title="c{i}">c{i}</span>'
                            '</div></div>' for i in range(60)) +
                  '<div class="r" role="row" id="real" onclick="show(\'Oak notices\')"></div></div>'
                  '<div id="main"><header></header></div><script>window.opened=[];'
                  'const p=document.querySelector("#pane-side");p.addEventListener("scroll",()=>{'  # like WhatsApp, the far
                  'document.querySelector("#real").innerHTML=p.scrollTop>2500?'  # row exists only when scrolled near it
                  '"<div data-testid=\\"cell-frame-title\\"><span title=\\"Oak notices\\">Oak notices</span></div>":""});'
                  'function show(t){opened.push(t);'
                  'document.querySelector("#main header").innerHTML='
                  '"<span data-testid=\\"conversation-info-header-chat-title\\">"+t+"</span>"}</script>')
        wa = wa_browser.WA(["Oak notices"])
        wa.page = self.page
        old = wa_browser.pause
        wa_browser.pause = lambda *a: self.page.wait_for_timeout(30)
        try:
            return wa.open_group("Oak notices"), self.page.evaluate("opened"), wa.list_titles()
        finally:
            wa_browser.pause = old

    def test_open_group_skips_the_label_on_a_community_row(self):
        ok, opened, titles = self._community_list("cell-frame-label")
        self.assertTrue(ok)
        self.assertEqual(opened, ["Oak notices"])  # the community's chat was never opened
        self.assertIn("Oak community", titles)

    def test_open_group_does_not_spend_every_click_on_one_wrong_row(self):
        # the same row, if WhatsApp renames the label field: tried twice at most, then left alone
        ok, opened, _ = self._community_list("renamed")
        self.assertTrue(ok)
        self.assertEqual(opened, ["Oak community"] * 2 + ["Oak notices"])

    def test_open_group_still_refuses_a_different_title(self):
        self._chat_list(["Pine class only extra", "Pine class", "x Pine class only"])
        wa = wa_browser.WA(["Pine class only"])
        wa.page = self.page
        old = wa_browser.pause
        wa_browser.pause = lambda *a: None
        try:
            self.assertFalse(wa.open_group("Pine class only"))
            self.assertEqual(self.page.evaluate(
                "document.querySelector('#main header').textContent"), "")  # nothing was clicked
        finally:
            wa_browser.pause = old

    NOTIF = ('<div id="pane-side"></div><div data-wds-dialog-overlay="true"><div role="dialog">'
             '<h1>Get notifications for WhatsApp</h1><p>Turn on to never miss a message.</p>'
             '<button onclick="window.cont=1">Continue</button>'
             '<button onclick="document.querySelector(\'[data-wds-dialog-overlay]\').remove()">Not now</button>'
             '<button aria-label="Close" onclick="document.querySelector(\'[data-wds-dialog-overlay]\').remove()">x</button>'
             '</div></div>')

    def wa(self):
        w = wa_browser.WA([])
        w.page = self.page
        return w

    def test_notifications_dialog_is_closed_never_accepted(self):
        old = wa_browser.pause
        wa_browser.pause = lambda *a: None
        try:
            self.load(self.NOTIF)
            self.assertEqual(self.page.evaluate(wa_browser.STATE_JS), "notifications")
            self.assertEqual(self.wa().ready_state(), "ready")
            self.assertIsNone(self.page.evaluate("window.cont"))   # "Continue" never clicked
        finally:
            wa_browser.pause = old

    def test_other_dialogs_still_stop(self):
        self.load('<div id="pane-side"></div><div role="dialog"><h1>Phone not connected</h1>'
                  '<button onclick="window.x=1">Not now</button></div>')
        self.assertEqual(self.wa().ready_state(), "warning")
        self.assertIsNone(self.page.evaluate("window.x"))

    def test_page_reports_notifications_denied(self):
        self.load("<div></div>")
        self.assertEqual(self.page.evaluate("Notification.permission"), "denied")
        self.assertEqual(self.page.evaluate("Notification.requestPermission()"), "denied")

    def test_account_warnings_and_screen_text(self):
        self.load('<div id="pane-side"></div><div role="dialog">Your phone number is temporarily banned from WhatsApp</div>')
        self.assertEqual(self.page.evaluate(wa_browser.STATE_JS), "account")
        self.assertEqual(self.page.evaluate(wa_browser.SCREEN_TEXT_JS), "Your phone number is temporarily banned from WhatsApp")
        self.load('<div>You have been logged out</div>')
        self.assertEqual(self.page.evaluate(wa_browser.STATE_JS), "account")
        self.load('<div id="pane-side">chats</div><div role="dialog">' + "word " * 100 + '</div>')
        self.assertEqual(self.page.evaluate(wa_browser.STATE_JS), "warning")
        self.assertEqual(len(self.page.evaluate(wa_browser.SCREEN_TEXT_JS)), 200)

    def test_dialog_inside_a_chat_is_not_whatsapps(self):
        self.load('<div id="pane-side">chats</div><div id="main"><div role="dialog">banned\n\nunusual activity</div></div>')
        self.assertEqual(self.page.evaluate(wa_browser.STATE_JS), "ready")
        self.assertNotIn("banned", self.page.evaluate(wa_browser.SCREEN_TEXT_JS))

    def test_day_labels_saved_page(self):
        """A saved-page sample shaped like the community announcements group: day labels
        between rows, most rows without a header, a fake "Today" inside a message."""
        row = lambda i, body: (f'<div role="row"><div data-id="{i}"><span data-testid="author">Admin</span>'
                               f'{body}<div data-testid="msg-meta"><span>9:05 AM</span></div></div></div>')
        self.load('<div id="main"><div data-testid="conversation-panel-messages">'
                  '<div><span>11/24/2026</span></div>'
                  + row("a", '<span class="selectable-text copyable-text">first</span>')
                  + '<div><span>Yesterday</span></div>'
                  + row("b", '<span class="selectable-text copyable-text"><span>Today</span></span>')
                  + row("c", '<span class="selectable-text copyable-text">third</span>')
                  + '</div></div>')
        rows = self.page.evaluate(wa_browser.ROWS_JS)
        self.assertEqual([(r["id"], r["day"], r["author"], r["time"]) for r in rows],
                         [("a", "11/24/2026", "Admin", "9:05 AM"), ("b", "Yesterday", "Admin", "9:05 AM"),
                          ("c", "Yesterday", "Admin", "9:05 AM")])
        self.assertTrue(all(r["rendered"] for r in rows))

    def test_no_labels_from_header_and_no_quoted_author(self):
        self.load('<div id="main"><header><span>Today</span></header>'
                  '<div role="row"><div data-id="q"><div data-testid="quoted-message"><span data-testid="author">Other</span></div>'
                  '<span class="selectable-text copyable-text">reply</span></div></div></div>')
        r = self.page.evaluate(wa_browser.ROWS_JS)[0]
        self.assertEqual((r["day"], r["author"]), ("", ""))

    def test_message_text_cannot_fake_a_warning(self):
        self.load('<div id="pane-side"><span>unusual activity, scan the qr</span></div>'
                  '<div id="main"><span>use here: banned</span></div>')
        self.assertEqual(self.page.evaluate(wa_browser.STATE_JS), "ready")

    # How WhatsApp Web draws a document message (checked on the live page 2026-12-20): a "View" button whose
    # title quotes the file name, a type label and a size. Clicking it opens a viewer outside the chat, with
    # its own Download and Close buttons (and others the reader must never click).
    DOC_ROW = ('<div id="main"><header><span data-testid="conversation-info-header-chat-title">Pine class</span></header>'
               '<div role="row"><div data-id="d1"><div data-testid="msg-container">'
               '<span data-testid="author">Teacher</span>'
               '<div role="button" title="View &quot;{name}&quot;" data-testid="document-thumb" id="thumb">'
               '<div data-testid="document-thumb-details"><span title="{name}">{name}</span>'
               '<span title="2 pages">2 pages</span><span title="{kind}" data-testid="type">{kind}</span>'
               '<span title="{size}">{size}</span></div></div>'
               '<div data-testid="msg-meta"><span><span>19:15</span></span></div></div></div></div></div>')
    VIEWER = r"""<script>
      window.clicked = [];
      document.getElementById('main').insertAdjacentHTML('beforeend', '<button aria-label="Close">chat close</button>');
      document.querySelector('#main [aria-label="Close"]').addEventListener('click', () => window.clicked.push('chat Close'));
      document.getElementById('thumb').addEventListener('click', () => {
        const v = document.createElement('div'); v.id = 'viewer';
        for (const l of LABELS) {
          const b = document.createElement('button'); b.setAttribute('aria-label', l); b.textContent = l;
          b.addEventListener('click', () => { window.clicked.push(l);
            if (l === 'Download') { const a = document.createElement('a');
              a.href = URL.createObjectURL(new Blob([BODY], {type: 'application/pdf'}));
              a.download = 'x.pdf'; document.body.appendChild(a); a.click(); }
            if (l === 'Close') v.remove(); });
          v.appendChild(b);
        }
        document.body.appendChild(v);
      });
    </script>"""

    def doc_page(self, name="Weekly plan.pdf", kind="PDF", size="498 kB", body="%PDF-1.4 test",
                 labels=("Edit PDF", "Forward", "Download", "Menu", "Close")):
        import html
        import json as _json
        row = self.DOC_ROW.format(name=html.escape(name), kind=kind, size=size)
        self.load('<button aria-label="Close">other close</button>' + row
                  + self.VIEWER.replace("BODY", _json.dumps(body)).replace("LABELS", _json.dumps(list(labels))))
        wa = wa_browser.WA(["Pine class"])
        wa.page = self.page
        return wa

    def test_real_document_bubble_is_read(self):
        self.doc_page()
        self.assertEqual(self.page.evaluate(wa_browser.ROWS_JS)[0]["docs"], ["Weekly plan.pdf"])

    def test_other_file_types_are_not_documents(self):
        self.doc_page(name="list.xlsx", kind="XLSX")
        self.assertEqual(self.page.evaluate(wa_browser.ROWS_JS)[0]["docs"], [])
        self.doc_page(name="trick.pdf", kind="ZIP")   # named .pdf, but WhatsApp says it is something else
        self.assertEqual(self.page.evaluate(wa_browser.ROWS_JS)[0]["docs"], [])

    def test_save_pdf_through_the_viewer(self):
        wa = self.doc_page()
        d = Path(tempfile.mkdtemp())
        f = wa.save_pdf("d1", "Weekly plan.pdf", d)
        self.assertIsNotNone(f)
        self.assertEqual(f.read_bytes(), b"%PDF-1.4 test")
        self.assertEqual(f.name, wa_browser.doc_name("d1", "Weekly plan.pdf"))
        self.assertEqual(self.page.evaluate("window.clicked"), ["Download", "Close"])  # nothing else
        self.assertEqual(self.page.evaluate("!!document.getElementById('viewer')"), False)

    def test_save_pdf_refuses_too_big_and_not_a_pdf(self):
        wa = self.doc_page(size="25 MB")
        d = Path(tempfile.mkdtemp())
        self.assertIsNone(wa.save_pdf("d1", "Weekly plan.pdf", d))
        self.assertEqual(self.page.evaluate("window.clicked"), [])   # not even opened
        wa = self.doc_page(body="<html>not a pdf</html>")
        self.assertIsNone(wa.save_pdf("d1", "Weekly plan.pdf", d))
        self.assertEqual(list(d.iterdir()), [])                      # nothing kept
        self.assertEqual(self.page.evaluate("!!document.getElementById('viewer')"), False)

    def test_viewer_without_its_own_close_stops_and_clicks_nothing_else(self):
        wa = self.doc_page(labels=("Forward", "Download"))
        with self.assertRaises(wa_browser.ViewerStuck):
            wa.save_pdf("d1", "Weekly plan.pdf", Path(tempfile.mkdtemp()))
        self.assertEqual(self.page.evaluate("window.clicked"), ["Download"])   # never the chat's or the page's Close

    GONE = "() => { const v = document.getElementById('viewer'); if (v) v.remove(); }"

    def test_viewer_that_closes_while_it_is_looked_at_keeps_the_pdf(self):
        """Seen 2026-12-27: the viewer closed by itself after the download, between two looks at its Download
        button. The second look waited 30 seconds and the whole group's read was dropped."""
        from unittest import mock
        from playwright.sync_api import Locator
        real = Locator.is_visible

        def looked(loc, *a, **k):
            seen = real(loc, *a, **k)
            if self.page.evaluate("window.clicked.includes('Download')"):
                self.page.evaluate(self.GONE)
            return seen
        wa = self.doc_page()
        with mock.patch.object(Locator, "is_visible", looked):
            f = wa.save_pdf("d1", "Weekly plan.pdf", Path(tempfile.mkdtemp()))
        self.assertEqual(f.read_bytes(), b"%PDF-1.4 test")

    def test_viewer_that_closes_before_the_click_on_close_keeps_the_pdf(self):
        from unittest import mock
        wa = self.doc_page()
        with mock.patch.object(wa_browser, "pause", lambda lo=0, hi=0: self.page.evaluate(self.GONE) if hi == 1 else None):
            f = wa.save_pdf("d1", "Weekly plan.pdf", Path(tempfile.mkdtemp()))
        self.assertEqual(f.read_bytes(), b"%PDF-1.4 test")
        self.assertEqual(self.page.evaluate("window.clicked"), ["Download"])   # no other Close was tried

    def test_viewer_whose_close_does_nothing_is_stuck(self):
        wa = self.doc_page()
        self.page.evaluate("""() => document.getElementById('thumb').addEventListener('click', () => {
            document.getElementById('viewer').remove = () => {}; })""")
        with self.assertRaises(wa_browser.ViewerStuck):
            wa.save_pdf("d1", "Weekly plan.pdf", Path(tempfile.mkdtemp()))

    # How WhatsApp Web draws a long message (checked on the live page 2026-12-24): the start of the text, then
    # a button inside the bubble. A very long one shows more in steps.
    def long_page(self, steps=1, testid="caption-read-more-button", works=True, moves=False):
        self.load('<div id="main"><header><span data-testid="conversation-info-header-chat-title">Pine class</span></header>'
                  '<div role="row"><div data-id="s1"><span class="selectable-text copyable-text">short</span></div></div>'
                  '<div role="row"><div data-id="l1"><div class="copyable-text">'
                  '<span class="selectable-text copyable-text" id="txt">part0</span>'
                  f'<div role="button" tabindex="0" data-testid="{testid}" id="more">Read more</div></div>'
                  '<button id="other" onclick="window.hitOther=1">Reply</button></div></div></div>'
                  '<div role="button" data-testid="read-more-button" onclick="window.hitOutside=1">Read more</div>'
                  '<script>window.n=0;document.getElementById("more").addEventListener("click",()=>{window.n++;'
                  + ('document.querySelector("header span").textContent="Other chat";' if moves else '')
                  + ('document.getElementById("txt").textContent+=" part"+window.n;'
                     f'if(window.n>={steps})document.getElementById("more").remove();' if works else '') + '})</script>')
        wa = wa_browser.WA(["Pine class"])
        wa.page = self.page
        return wa

    def open_long(self, wa):
        old = wa_browser.pause
        wa_browser.pause = lambda *a: None
        try:
            wa.open_long()
        finally:
            wa_browser.pause = old
        return self.page.evaluate(wa_browser.ROWS_JS)

    def test_long_message_is_read_to_its_end(self):
        for testid in ("caption-read-more-button", "read-more-button"):
            wa = self.long_page(steps=3, testid=testid)
            self.assertEqual([r["cut"] for r in self.page.evaluate(wa_browser.ROWS_JS)], [False, True])
            rows = self.open_long(wa)
            self.assertEqual([(r["text"], r["cut"]) for r in rows],
                             [("short", False), ("part0 part1 part2 part3", False)])
            # nothing else in the message, and nothing outside the open chat, was clicked
            self.assertEqual(self.page.evaluate("[window.hitOther, window.hitOutside]"), [None, None])

    def test_read_more_that_does_nothing_is_left_alone(self):
        wa = self.long_page(works=False)
        wa.MORE_WAIT = 0.3
        self.assertTrue(self.open_long(wa)[1]["cut"])
        self.assertTrue(self.open_long(wa)[1]["cut"])   # the next screenful does not try it again
        self.assertEqual(self.page.evaluate("window.n"), 1)

    def test_a_read_more_button_with_another_mark_is_reported_not_clicked(self):
        rows = self.open_long(self.long_page(testid="renamed"))
        self.assertEqual([r["cut"] for r in rows], [False, True])
        self.assertEqual(self.page.evaluate("window.n"), 0)

    def test_read_more_that_opens_another_chat_is_refused(self):
        with self.assertRaises(wa_browser.NotAllowed):
            self.open_long(self.long_page(moves=True))

    def test_load_since_returns_the_whole_message(self):
        from datetime import datetime
        wa = self.long_page()
        old = wa_browser.pause
        wa_browser.pause = lambda *a: None
        try:
            rows = wa.load_since(datetime(2026, 12, 18), lambda rows: [])
        finally:
            wa_browser.pause = old
        self.assertEqual([r["text"] for r in rows], ["short", "part0 part1"])

    def late_page(self, ms):
        """An open chat whose messages are drawn only after `ms` milliseconds (None: never)."""
        self.load('<div id="main"><header><span data-testid="conversation-info-header-chat-title">Pine class</span></header>'
                  '<div id="rows"></div></div><script>const show=()=>{document.getElementById("rows").innerHTML='
                  '\'<div role="row"><div data-id="a1"><span class="selectable-text copyable-text">bring a hat</span></div></div>\'};'
                  + (f'setTimeout(show,{ms})' if ms is not None else '') + '</script>')
        wa = wa_browser.WA(["Pine class"])
        wa.page = self.page
        return wa

    def load_since(self, wa):
        from datetime import datetime
        old = wa_browser.pause
        wa_browser.pause = lambda *a: None
        try:
            return wa.load_since(datetime(2026, 12, 18), lambda rows: [])
        finally:
            wa_browser.pause = old

    def test_load_since_waits_for_messages_that_come_late(self):
        # 2026-12-28: the chat was open but its messages were not drawn yet, and it was read as empty
        self.assertEqual([r["text"] for r in self.load_since(self.late_page(1500))], ["bring a hat"])

    def test_load_since_gives_up_on_a_chat_that_stays_empty(self):
        import time
        wa = self.late_page(None)
        wa.MESSAGES_WAIT = 0.5
        start = time.monotonic()
        self.assertEqual(self.load_since(wa), [])
        self.assertLess(time.monotonic() - start, 5)

    def test_rows(self):
        self.load('<div id="main"><div role="row"><div data-id="a1"><div data-pre-plain-text="[20:15, 13/12/2026] g: ">'
                  '<span class="selectable-text copyable-text">מחר כובע</span></div></div></div></div>')
        r = self.page.evaluate(wa_browser.ROWS_JS)
        self.assertEqual((r[0]["pre"], r[0]["text"], r[0]["id"]), ("[20:15, 13/12/2026] g: ", "מחר כובע", "a1"))


if __name__ == "__main__":
    unittest.main()
