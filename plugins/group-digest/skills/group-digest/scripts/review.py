"""Photo review page: the user sees every candidate photo (sure and maybe) once
in their own browser, on this Mac only, and says for each whether the child is
in it. Kept photos are the only ones uploaded; their child's face becomes a
reference. Rejected photos are deleted; their faces become "not this child"
examples, so the matcher stops picking them.

The page is served on 127.0.0.1 with a random token in the path; the model
never sees the photos (it reads only the counts this prints).
"""
from __future__ import annotations

import html
import json
import secrets
import subprocess
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import faces  # noqa: E402
from digest import MODELS, PRIVATE, REFS, die, load_json, save_json  # noqa: E402

NAMES_HE = {}  # display names come from the labels themselves

PAGE = """<!doctype html><html dir="rtl" lang="he"><head><meta charset="utf-8">
<title>group-digest: בדיקת תמונות</title>
<style>
body{font-family:-apple-system,Arial,sans-serif;margin:16px;background:#fafafa}
.c{display:flex;gap:12px;align-items:flex-start;background:#fff;border:4px solid #2a7;border-radius:10px;padding:10px;margin:0 0 14px;max-width:1150px}
.c.no{border-color:#c33;background:#fdf3f3}
.face{width:160px;height:160px;object-fit:cover;border-radius:8px;background:#eee}
.photo{max-width:760px;max-height:430px;cursor:zoom-in;border-radius:6px;background:#eee}
.side{display:flex;flex-direction:column;gap:8px;min-width:170px}
.btn{font-size:18px;padding:10px 14px;border-radius:8px;border:2px solid #999;background:#fff;cursor:pointer}
.yes.on{background:#2a7;color:#fff;border-color:#2a7}.nope.on{background:#c33;color:#fff;border-color:#c33}
.tag{font-size:14px;color:#555}.bg{color:#b60;font-weight:bold}
.bar{position:sticky;bottom:0;background:#fafafa;padding:10px 0;border-top:1px solid #ddd}
#lb{display:none;position:fixed;inset:0;background:rgba(0,0,0,.9);z-index:9;align-items:center;justify-content:center;cursor:zoom-out}
#lb img{max-width:96vw;max-height:94vh}
</style></head><body>
<h2>מי בתמונה? (נשאר במחשב הזה בלבד)</h2>
<p>בכל שורה: מימין הפנים שזוהו, בגדול; בתמונה הן מסומנות במסגרת צהובה. לחיצה על התמונה פותחת אותה בגודל מלא.
בוחרים לכל תמונה: "כן" (תעלה לאלבום), "אבל לא בפוקוס" (זה הילד או הילדה, אבל קטן או מטושטש: לא תעלה, ומזה אלמד מה נחשב "לא בפוקוס"), או "לא" (זה לא הילד או הילדה). הבחירות נשמרות תוך כדי, וגם אם הדף נסגר הן לא הולכות לאיבוד. בסוף לוחצים "סיום, לשמור" למטה.</p>
<div id="g"></div>
<div class="bar"><button class="btn" onclick="save()">סיום, לשמור</button> <span id="msg"></span> <span id="cnt"></span></div>
<div id="lb" onclick="this.style.display='none'"><img id="lbi"></div>
<script>
const DATA = __DATA__, T = "__TOKEN__", keep = __DRAFT__;
const g = document.getElementById('g');
function count(){const n=Object.values(keep).filter(v=>v===true).length;document.getElementById('cnt').textContent='יעלו: '+n+' מתוך '+DATA.length;}
function draft(){fetch('/draft',{method:'POST',headers:{'X-Token':T},body:JSON.stringify(keep)});count();}
DATA.forEach((p, i) => {
  if (!(i in keep)) keep[i] = p.bg ? (p.sure ? 'blur' : false) : p.sure;
  const c = document.createElement('div');
  const face = document.createElement('img'); face.className='face'; face.loading='lazy'; face.src='/'+T+'/f/'+i+'.jpg';
  const ph = document.createElement('img'); ph.className='photo'; ph.loading='lazy'; ph.src='/'+T+'/t/'+i+'.jpg';
  ph.onclick = () => { document.getElementById('lbi').src='/'+T+'/b/'+i+'.jpg'; document.getElementById('lb').style.display='flex'; };
  const side = document.createElement('div'); side.className='side';
  const yes = document.createElement('button'); yes.className='btn yes'; yes.textContent='כן, זה '+p.who;
  const no = document.createElement('button'); no.className='btn nope'; no.textContent='לא '+p.who;
  const blur = document.createElement('button'); blur.className='btn nope'; blur.textContent=p.who+', אבל לא בפוקוס';
  const set = v => { keep[i]=v; yes.classList.toggle('on',v===true); no.classList.toggle('on',v===false);
    blur.classList.toggle('on',v==='blur'); c.className='c'+(v===true?'':' no'); };
  yes.onclick=()=>{set(true);draft();}; no.onclick=()=>{set(false);draft();}; blur.onclick=()=>{set('blur');draft();};
  const tag = document.createElement('div'); tag.className='tag';
  tag.innerHTML = (p.sure?'בטוח':'אולי') + ' · הפנים ' + p.pct + '% מרוחב התמונה' + (p.bg?' · <span class="bg">ברקע</span>':'') + '<br>' + p.group;
  side.append(face, yes, blur, no, tag); c.append(side, ph); g.append(c); set(keep[i]);
});
count();
async function save() {
  const r = await fetch('/save', {method: 'POST', headers: {'X-Token': T}, body: JSON.stringify(keep)});
  document.getElementById('msg').textContent = r.ok ? 'נשמר. אפשר לסגור את הדף.' : 'שגיאה בשמירה';
}
</script></body></html>"""


def choice(v):
    """A page answer: True (keep), False (not this child) or "blur" (this child, not in focus)."""
    return "blur" if v == "blur" else bool(v)


focus_features = faces.focus_features


def candidates(works: list[Path]) -> list[dict]:
    out = []
    for w in works:
        res = load_json(w / "photos.json", {})
        meta = load_json(w / "meta.json", {})
        who = res.get("who", {})
        for sure, key, bg in ((True, "matched_files", False), (False, "maybe_files", False),
                              (False, "background_files", True)):
            for f in res.get(key, []):
                if Path(f).is_file():
                    out.append({"file": f, "work": str(w), "sure": sure, "background": bg,
                                "who": (who.get(f) or ["?"])[0], "group": meta.get("group", "")})
    return out


def thumbs(items: list[dict], folder: Path, matcher=None) -> None:
    """For each candidate: t/ the photo (900 px) and b/ a big copy (2000 px), both
    with a yellow box on the matched face, and f/ that face cropped. Also sets
    each item's face width share (pct) and background flag for display."""
    import cv2
    m = matcher or faces.Matcher(MODELS)
    refs, _ = faces.load_refs(m, REFS, PRIVATE / "refs-cache.npz")
    negs = faces.load_negatives(PRIVATE)
    for sub in ("t", "b", "f"):
        (folder / sub).mkdir(parents=True, exist_ok=True)
    for i, it in enumerate(items):
        img = cv2.imread(it["file"])
        if img is None:
            continue
        h, w = img.shape[:2]
        small = m.load(Path(it["file"]))
        fs = m.faces(small) if small is not None else []
        box = None
        if fs and it["who"] in refs:
            j = faces.best_face(fs, it["who"], refs, negs)
            k = w / small.shape[1]
            box = [int(v * k) for v in fs[j].box]
            it["pct"] = round(100 * fs[j].box[2] / small.shape[1], 1)
            it["bg_now"] = not faces.in_focus(small, fs, j, float(load_json(PRIVATE / "config.json", {})
                                                                .get("min_face_frac", faces.MIN_FACE_FRAC)))
        if box:
            x, y, bw, bh = box
            pad = int(0.35 * max(bw, bh))
            crop = img[max(0, y - pad):y + bh + pad, max(0, x - pad):x + bw + pad]
            if crop.size:
                cv2.imwrite(str(folder / "f" / f"{i}.jpg"), cv2.resize(crop, (320, 320 * crop.shape[0] // crop.shape[1])),
                            [cv2.IMWRITE_JPEG_QUALITY, 88])
            cv2.rectangle(img, (x - 4, y - 4), (x + bw + 4, y + bh + 4), (0, 230, 255), max(4, w // 300))
        for sub, side in (("t", 900), ("b", 2000)):
            k = side / max(h, w)
            out = cv2.resize(img, (int(w * k), int(h * k)), interpolation=cv2.INTER_AREA) if k < 1 else img
            cv2.imwrite(str(folder / sub / f"{i}.jpg"), out, [cv2.IMWRITE_JPEG_QUALITY, 85])


def serve(items: list[dict], folder: Path, timeout: float, open_page: bool = True,
          draft_file: Path | None = None) -> dict | None:
    token = secrets.token_urlsafe(16)
    shown = [{"sure": it["sure"], "bg": bool(it.get("background") or it.get("bg_now")), "pct": it.get("pct", "?"),
              "who": html.escape(it["who"]), "group": html.escape(it["group"])} for it in items]
    draft = load_json(draft_file, {}) if draft_file else {}
    draft = {str(int(k)): choice(v) for k, v in draft.items() if str(k).isdigit() and int(k) < len(items)}
    page = (PAGE.replace("__DATA__", json.dumps(shown, ensure_ascii=False)).replace("__TOKEN__", token)
            .replace("__DRAFT__", json.dumps(draft)))
    got: dict = {}
    done = threading.Event()

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            path = urllib.parse.urlparse(self.path).path
            parts = path.split("/")
            if path == "/" + token:
                body, ctype = page.encode(), "text/html; charset=utf-8"
            elif (len(parts) == 4 and parts[1] == token and parts[2] in ("t", "b", "f")
                  and parts[3].endswith(".jpg") and parts[3][:-4].isdigit()):
                f = folder / parts[2] / parts[3]
                if not f.is_file():
                    return self.send_error(404)
                body, ctype = f.read_bytes(), "image/jpeg"
            else:
                return self.send_error(404)
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            if self.path not in ("/save", "/draft") or self.headers.get("X-Token") != token:
                return self.send_error(403)
            n = int(self.headers.get("Content-Length", 0))
            data = json.loads(self.rfile.read(min(n, 1_000_000)))
            clean = {int(k): choice(v) for k, v in data.items() if str(k).isdigit() and int(k) < len(items)}
            if draft_file:
                save_json(draft_file, {str(k): v for k, v in clean.items()})
            self.send_response(200)
            self.end_headers()
            if self.path == "/save":
                got.update(clean)
                done.set()

        def log_message(self, *args):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_port}/{token}"
    if open_page:
        subprocess.run(["/usr/bin/open", url], check=False)
        print("OPENED: the review page is in your default browser")
    else:
        print(f"URL={url}")
    sys.stdout.flush()
    done.wait(timeout)
    time.sleep(0.5)
    srv.shutdown()
    return got if done.is_set() else None


def apply(items: list[dict], keep: dict[int, bool], private: Path = PRIVATE, matcher=None) -> dict:
    """Kept photos stay for upload (sure or maybe alike); rejected ones are
    deleted. The child's best face in a kept photo becomes a reference; every
    face that scored for the child in a rejected photo becomes a negative."""
    m = matcher or faces.Matcher(MODELS)
    refs, _ = faces.load_refs(m, REFS, private / "refs-cache.npz")
    new_refs: dict[str, list] = {}
    new_negs: dict[str, list] = {}
    stats = {"kept_sure": 0, "rejected_sure": 0, "kept_maybe": 0, "rejected_maybe": 0,
             "kept_background": 0, "rejected_background": 0, "not_in_focus": 0}
    focus_labels = []
    kept_by_work: dict[str, list[str]] = {}
    for i, it in enumerate(items):
        person = it["who"]
        v = choice(keep.get(i, it["sure"]))
        k = v is True
        kind = "background" if (it.get("background") or it.get("bg_now")) else "sure" if it["sure"] else "maybe"
        if v == "blur":
            stats["not_in_focus"] += 1
        else:
            stats[("kept_" if k else "rejected_") + kind] += 1
        img = m.load(Path(it["file"]))
        fs = m.faces(img) or []
        if person in refs and fs:
            scored = sorted(((faces.person_score(f.feature, refs[person]), j) for j, f in enumerate(fs)),
                            key=lambda x: -x[0])
            best = scored[0][1]
            if v is True or v == "blur":
                try:
                    focus_labels.append({"person": person, "in_focus": k, **focus_features(img, fs, best)})
                except Exception:
                    pass
            scored = [(sc, fs[j]) for sc, j in scored]
            if v == "blur":
                pass  # it is the child: neither a reference (blurred) nor a negative
            elif k:
                new_refs.setdefault(person, []).append(scored[0][1].feature)
            elif not (it.get("background") or it.get("bg_now")):  # a background photo rejected is still the child
                new_negs.setdefault(person, []).extend(f.feature for s, f in scored if s >= 0.3)
        if k:
            kept_by_work.setdefault(it["work"], []).append(it["file"])
        else:
            Path(it["file"]).unlink(missing_ok=True)
    for sub, new in (("refs-extra", new_refs), ("negatives", new_negs)):
        d = private / sub
        d.mkdir(parents=True, exist_ok=True)
        for person, feats in new.items():
            if not feats:
                continue
            p = d / f"{person}.npy"
            old = np.load(p, allow_pickle=False) if p.exists() else np.zeros((0, len(feats[0])), np.float32)
            np.save(p, np.concatenate([old, np.stack(feats).astype(old.dtype)]))
            p.chmod(0o600)
    for w in {it["work"] for it in items}:
        res = load_json(Path(w) / "photos.json", {})
        res["matched_files"] = kept_by_work.get(w, [])
        res["maybe_files"] = []
        res["background_files"] = []
        res["reviewed"] = True
        save_json(Path(w) / "photos.json", res)
    if focus_labels:
        p = private / "state" / "focus-labels.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        save_json(p, load_json(p, []) + focus_labels)
    stats["references_added"] = sum(len(v) for v in new_refs.values())
    stats["negatives_added"] = sum(len(v) for v in new_negs.values())
    return stats


def main():
    import argparse
    ap = argparse.ArgumentParser(description="review candidate photos before upload")
    ap.add_argument("--work", nargs="+", required=True)
    ap.add_argument("--timeout", type=float, default=6 * 3600)
    ap.add_argument("--no-open", action="store_true")
    a = ap.parse_args()
    works = [Path(w).expanduser() for w in a.work]
    items = candidates(works)
    if not items:
        die("no candidate photos: run photos first")
    folder = works[0] / "review-thumbs"
    thumbs(items, folder)
    draft_file = works[0] / "review-draft.json"  # choices so far: a reopened page keeps them
    bg = sum(bool(i.get("background") or i.get("bg_now")) for i in items)
    isbg = [bool(i.get("background") or i.get("bg_now")) for i in items]
    sure = sum(i["sure"] and not b for i, b in zip(items, isbg))
    print(f"CANDIDATES: {sure} sure, {len(items) - sure - bg} maybe, {bg} background (of them)")
    keep = serve(items, folder, a.timeout, not a.no_open, draft_file)
    import shutil
    shutil.rmtree(folder, ignore_errors=True)
    if keep is None:
        die("the page was not saved before the timeout; nothing changed")
    s = apply(items, keep)
    draft_file.unlink(missing_ok=True)
    sure = s["kept_sure"] + s["rejected_sure"]
    print(f"REVIEWED: sure kept {s['kept_sure']} of {sure}"
          + (f" (precision {100 * s['kept_sure'] / sure:.0f}%)" if sure else "")
          + f", maybe kept {s['kept_maybe']} of {s['kept_maybe'] + s['rejected_maybe']}"
          + f", background kept {s['kept_background']} of {s['kept_background'] + s['rejected_background']}"
          + f", the child but not in focus {s['not_in_focus']}; "
          f"references +{s['references_added']}, not-this-child faces +{s['negatives_added']}")
    print("NEXT: upload sends only the kept photos")


if __name__ == "__main__":
    main()
