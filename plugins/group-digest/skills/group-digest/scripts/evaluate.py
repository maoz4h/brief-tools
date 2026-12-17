"""Measure how well face matching works on real exports, on this Mac only.

  index  --eval DIR --work W [W ...]   find every face, keep a small aligned crop
                                        and its embedding, group similar faces
  label  --eval DIR                     local page (127.0.0.1) in the user's own
                                        browser: name each group once, fix faces
  measure --eval DIR [--k 1,3,5]        precision / recall for each child, using
                                        k reference photos, at several thresholds
  cleanup --eval DIR                    delete the crops and everything else

Crops are children's faces: only the user's browser shows them. The model sees
only counts and numbers that this script prints.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import faces  # noqa: E402
import numpy as np  # noqa: E402
from digest import MODELS, THRESHOLD, MAYBE, REFS, PRIVATE  # noqa: E402
import chatparse  # noqa: E402

CLUSTER_SIM = 0.40  # average-link merge threshold for SFace


def die(msg):
    print(f"ERROR: {msg}")
    sys.exit(2)


# ---------- index ----------

def cluster(emb: np.ndarray, thr: float) -> list[int]:
    """Average-link agglomerative clustering on cosine similarity, vectorized:
    keeps the sum of similarities between every pair of groups."""
    n = len(emb)
    sums = (emb @ emb.T).astype(np.float64)
    size = np.ones(n)
    alive = np.ones(n, bool)
    members = {i: [i] for i in range(n)}
    np.fill_diagonal(sums, 0)
    while alive.sum() > 1:
        avg = sums / np.outer(size, size)
        avg[~alive, :] = -9
        avg[:, ~alive] = -9
        np.fill_diagonal(avg, -9)
        a, b = np.unravel_index(np.argmax(avg), avg.shape)
        if avg[a, b] <= thr:
            break
        sums[a, :] += sums[b, :]
        sums[:, a] += sums[:, b]
        sums[a, a] = 0
        size[a] += size[b]
        alive[b] = False
        members[a] += members.pop(b)
    labels = [0] * n
    for g, ids in enumerate(sorted(members.values(), key=len, reverse=True)):
        for i in ids:
            labels[i] = g
    return labels


def cmd_index(a):
    ev = Path(a.eval).expanduser()
    if ev.exists() and any(ev.iterdir()):
        die(f"eval folder is not empty: {ev}")
    (ev / "crops").mkdir(parents=True)
    m = faces.Matcher(MODELS)
    rows, feats, seen, photos = [], [], set(), 0
    for w in a.work:
        export = Path(w).expanduser() / "export"
        for f in sorted(export.iterdir()):
            if chatparse.kind(f.name) != "image":
                continue
            h = hashlib.sha256(f.read_bytes()).hexdigest()[:16]
            if h in seen:  # same photo in two groups
                continue
            seen.add(h)
            img = m.load(f)
            if img is None:
                continue
            photos += 1
            hh, ww = img.shape[:2]
            m.det.setInputSize((ww, hh))
            _, found = m.det.detect(img)
            for det in found if found is not None else []:
                if min(det[2], det[3]) < faces.MIN_FACE:
                    continue
                crop = m.rec.alignCrop(img, det)
                feat = m.rec.feature(crop).flatten().astype(np.float32)
                feat /= np.linalg.norm(feat) or 1
                fid = len(rows)
                faces_cv2_write(ev / "crops" / f"{fid}.jpg", crop)
                rows.append({"id": fid, "photo": h, "size": int(min(det[2], det[3]))})
                feats.append(feat)
    if not feats:
        die("no faces found")
    emb = np.stack(feats)
    refs, _ = faces.load_refs(m, REFS, PRIVATE / "refs-cache.npz")
    for r, c in zip(rows, cluster(emb, a.sim)):
        r["cluster"] = c
        f = emb[r["id"]]
        r["ref"] = max((float(np.max(mat @ f)) for mat in refs.values()), default=0.0)
    np.save(ev / "emb.npy", emb)
    (ev / "faces.json").write_text(json.dumps(rows), "utf-8")
    n_clusters = len({r["cluster"] for r in rows})
    print(f"PHOTOS: {photos}, FACES: {len(rows)}, GROUPS: {n_clusters}, EVAL={ev}")


def faces_cv2_write(path: Path, crop):
    import cv2
    cv2.imwrite(str(path), crop)


# ---------- label ----------

PAGE = """<!doctype html><html lang="he" dir="rtl"><meta charset="utf-8">
<title>group-digest: label faces</title>
<style>
body{font:15px -apple-system,sans-serif;margin:24px;background:#fafafa;color:#222}
h1{font-size:20px} .g{background:#fff;border:1px solid #ddd;border-radius:8px;padding:12px;margin:12px 0}
.g header{display:flex;gap:12px;align-items:center;margin-bottom:8px}
.f{display:inline-block;position:relative;margin:3px;cursor:pointer}
.f img{width:84px;height:84px;border-radius:6px;display:block}
.f span{position:absolute;bottom:2px;right:2px;left:2px;font-size:11px;background:#000a;color:#fff;border-radius:4px;text-align:center}
.f.over img{outline:3px solid #e67e22}
button{font:inherit;padding:8px 16px} #names{margin:8px 0}
</style>
<h1>מי זה? תנו שם לכל קבוצה פעם אחת</h1>
<p>הפנים נשארות במחשב הזה בלבד. הקבוצות הדומות ביותר לילדים שלכם מופיעות ראשונות. סמנו כל קבוצה שהיא אחד הילדים; לחיצה על פנים בודדות מחליפה רק אותן (מסומנות בכתום). אפשר לעצור כשמגיעים לקבוצות שאין בהן אף אחד מהילדים, ולשמור (שמירה בתחתית).</p>
<div id="names">שמות: <input id="newname" placeholder="שם"> <button onclick="addName()">הוספה</button> <span id="namelist"></span></div>
<div id="groups"></div>
<div style="position:sticky;bottom:0;background:#fafafa;padding:10px 0;border-top:1px solid #ddd">
<label><input type="checkbox" id="rest" checked> כל מה שלא סימנתי: לא הילדים שלי</label>
<button onclick="save()">שמירה</button> <span id="msg"></span></div>
<script>
const DATA = __DATA__;
let names = __NAMES__;
const groupLabel = {}, faceLabel = {};
function opts(sel){return ['?','other',...names].map(n=>`<option value="${n}" ${n===sel?'selected':''}>${n==='?'?'לא בטוח':n==='other'?'אחר':n}</option>`).join('')}
function render(){
  document.getElementById('namelist').textContent = names.join(', ');
  const root = document.getElementById('groups'); root.innerHTML='';
  for (const [g, ids] of DATA.entries()) {
    const d = document.createElement('div'); d.className='g';
    d.innerHTML = `<header><b>קבוצה ${+g+1}</b> (${ids.length}) <select data-g="${g}">${opts(groupLabel[g]||'?')}</select></header>`;
    d.querySelector('select').onchange = e => {groupLabel[g]=e.target.value; render()};
    for (const id of ids) {
      const f = document.createElement('div'); f.className='f'+(faceLabel[id]?' over':'');
      const who = faceLabel[id] || groupLabel[g] || '?';
      f.innerHTML = `<img src="/__TOKEN__/crop/${id}.jpg"><span>${who==='?'?'':who==='other'?'אחר':who}</span>`;
      f.onclick = () => {const cyc=['other',...names,'?',undefined]; const cur=faceLabel[id]; faceLabel[id]=cyc[(cyc.indexOf(cur)+1)%cyc.length]; if(!faceLabel[id]) delete faceLabel[id]; render()};
      d.appendChild(f);
    }
    root.appendChild(d);
  }
}
function addName(){const v=document.getElementById('newname').value.trim(); if(v&&!names.includes(v)){names.push(v); render()} document.getElementById('newname').value=''}
async function save(){
  const out = {};
  const rest = document.getElementById('rest').checked ? 'other' : '?';
  for (const [g, ids] of DATA.entries()) for (const id of ids) out[id] = faceLabel[id] || groupLabel[g] || rest;
  const r = await fetch('/labels', {method:'POST', headers:{'Content-Type':'application/json','X-Token':'__TOKEN__'}, body: JSON.stringify(out)});
  document.getElementById('msg').textContent = r.ok ? 'נשמר. אפשר לסגור את הדף.' : 'שגיאה בשמירה';
}
render();
</script></html>"""


def cmd_label(a):
    import secrets
    ev = Path(a.eval).expanduser()
    rows = json.loads((ev / "faces.json").read_text("utf-8"))
    by: dict[int, list[dict]] = {}
    for r in rows:
        by.setdefault(r["cluster"], []).append(r)
    # Nearest to the reference photos first, so the user finds their children quickly.
    order = sorted(by, key=lambda c: -max(x.get("ref", 0) for x in by[c]))
    groups = [[x["id"] for x in sorted(by[c], key=lambda x: -x.get("ref", 0))] for c in order]
    old = json.loads((ev / "labels.json").read_text("utf-8")) if (ev / "labels.json").exists() else {}
    names = sorted({v for v in old.values() if v not in ("?", "other")}
                   | {d.name for d in REFS.iterdir() if d.is_dir()} if REFS.exists() else set())
    token = secrets.token_urlsafe(16)
    page = (PAGE.replace("__DATA__", json.dumps(groups)).replace("__NAMES__", json.dumps(names, ensure_ascii=False))
            .replace("__TOKEN__", token))
    done = threading.Event()

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            path = urllib.parse.urlparse(self.path).path
            if path == "/" + token:
                body, ctype = page.encode(), "text/html; charset=utf-8"
            elif path.startswith(f"/{token}/crop/") and path.endswith(".jpg") \
                    and path[len(token) + 7:-4].isdigit():
                f = ev / "crops" / path[len(token) + 7:]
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
            if self.path != "/labels" or self.headers.get("X-Token") != token:
                return self.send_error(403)
            n = int(self.headers.get("Content-Length", 0))
            data = json.loads(self.rfile.read(min(n, 5_000_000)))
            clean = {str(int(k)): str(v)[:40] for k, v in data.items()}
            (ev / "labels.json").write_text(json.dumps(clean, ensure_ascii=False), "utf-8")
            self.send_response(200)
            self.end_headers()
            done.set()

        def log_message(self, *args):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_port}/{token}"
    if a.no_open:
        print(f"URL={url}")
    else:
        subprocess.run(["/usr/bin/open", url], check=False)
        print("OPENED: the labeling page is in your default browser")
    sys.stdout.flush()
    done.wait(a.timeout)
    time.sleep(0.5)
    srv.shutdown()
    if not done.is_set():
        die("no labels saved before the timeout")
    labels_ = json.loads((ev / "labels.json").read_text("utf-8"))
    counts: dict[str, int] = {}
    for v in labels_.values():
        counts[v] = counts.get(v, 0) + 1
    print("LABELS_SAVED: " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))


# ---------- measure ----------

def photo_scores(emb, rows, ref_ids: list[int], how: str) -> dict[str, float]:
    refs = emb[ref_ids]
    out: dict[str, float] = {}
    for r in rows:
        s = refs @ emb[r["id"]]
        v = float(s.max()) if how == "max" else float(np.sort(s)[-min(3, len(s)):].mean())
        out[r["photo"]] = max(out.get(r["photo"], -1.0), v)
    return out


def cmd_measure(a):
    ev = Path(a.eval).expanduser()
    rows = json.loads((ev / "faces.json").read_text("utf-8"))
    labels_ = json.loads((ev / "labels.json").read_text("utf-8"))
    emb = np.load(ev / "emb.npy")
    for r in rows:
        r["label"] = labels_.get(str(r["id"]), "?")
    people = sorted({r["label"] for r in rows} - {"?", "other"})
    all_photos = {r["photo"] for r in rows}
    ks = [int(x) for x in a.k.split(",")]
    rng = random.Random(7)
    print(f"FACES: {len(rows)} in {len(all_photos)} photos with faces; "
          + ", ".join(f"{p}={sum(r['label'] == p for r in rows)}" for p in people)
          + f", other={sum(r['label'] == 'other' for r in rows)}, unsure={sum(r['label'] == '?' for r in rows)}")
    grid = [round(x, 2) for x in np.arange(0.20, 0.71, 0.02)]
    for p in people:
        pos_photos = sorted({r["photo"] for r in rows if r["label"] == p})
        for k in ks:
            if len(pos_photos) < k + 2:
                print(f"{p} k={k}: too few photos ({len(pos_photos)})")
                continue
            for how in ("max", "top3"):
                tp = {t: 0 for t in grid}
                fp = {t: 0 for t in grid}
                pos_total = 0
                for _ in range(a.trials):
                    ref_photos = set(rng.sample(pos_photos, k))
                    ref_ids = [rng.choice([r["id"] for r in rows if r["photo"] == ph and r["label"] == p])
                               for ph in ref_photos]
                    test = [r for r in rows if r["photo"] not in ref_photos and r["label"] != "?"]
                    sc = photo_scores(emb, test, ref_ids, how)
                    truth = {ph: False for ph in sc}
                    for r in test:
                        if r["label"] == p:
                            truth[r["photo"]] = True
                    pos_total += sum(truth.values())
                    for t in grid:
                        for ph, v in sc.items():
                            if v >= t:
                                tp[t] += truth[ph]
                                fp[t] += not truth[ph]

                def pr(t):
                    prec = tp[t] / (tp[t] + fp[t]) if tp[t] + fp[t] else 1.0
                    return prec, tp[t] / pos_total if pos_total else 0.0
                at = {t: pr(t) for t in grid}
                cur = min(grid, key=lambda t: abs(t - a.threshold))
                curm = min(grid, key=lambda t: abs(t - a.maybe))
                good = [t for t in grid if at[t][0] >= a.target]
                best = min(good) if good else None
                line = (f"{p} k={k} {how}: at {cur:.2f} precision {at[cur][0]:.0%} recall {at[cur][1]:.0%}; "
                        f"with maybe ({curm:.2f}) precision {at[curm][0]:.0%} recall {at[curm][1]:.0%}")
                line += (f"; {a.target:.0%} precision from {best:.2f} with recall {at[best][1]:.0%}" if best is not None
                         else f"; never reaches {a.target:.0%} precision")
                print(line)


def cmd_adopt(a):
    """Add the faces the user labeled as <person> to that person's references
    (embeddings only, in private/refs-extra; no images are kept)."""
    ev = Path(a.eval)
    rows = json.loads((ev / "faces.json").read_text("utf-8"))
    labels_ = json.loads((ev / "labels.json").read_text("utf-8"))
    emb = np.load(ev / "emb.npy")
    ids = [r["id"] for r in rows if labels_.get(str(r["id"])) == a.person]
    if not ids:
        sys.exit(f"no faces labeled {a.person}")
    out = PRIVATE / "refs-extra"
    out.mkdir(parents=True, exist_ok=True)
    f = out / f"{a.person}.npy"
    old = np.load(f, allow_pickle=False) if f.exists() else np.zeros((0, emb.shape[1]), emb.dtype)
    np.save(f, np.concatenate([old, emb[ids]]))
    f.chmod(0o600)
    print(f"ADOPTED: {len(ids)} faces of {a.person}; references from groups now {len(old) + len(ids)}")


def cmd_cleanup(a):
    ev = Path(a.eval).expanduser()
    if not (ev / "faces.json").exists():
        die("not an eval folder")
    shutil.rmtree(ev)
    print(f"DELETED: {ev}")


def main():
    ap = argparse.ArgumentParser(prog="evaluate.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("index")
    p.add_argument("--eval", required=True)
    p.add_argument("--work", nargs="+", required=True)
    p.add_argument("--sim", type=float, default=CLUSTER_SIM)
    p.set_defaults(fn=cmd_index)
    p = sub.add_parser("label")
    p.add_argument("--eval", required=True)
    p.add_argument("--timeout", type=int, default=1800)
    p.add_argument("--no-open", action="store_true")
    p.set_defaults(fn=cmd_label)
    p = sub.add_parser("measure")
    p.add_argument("--eval", required=True)
    p.add_argument("--k", default="1,3,5")
    p.add_argument("--trials", type=int, default=30)
    p.add_argument("--threshold", type=float, default=THRESHOLD)
    p.add_argument("--maybe", type=float, default=MAYBE)
    p.add_argument("--target", type=float, default=0.95)
    p.set_defaults(fn=cmd_measure)
    p = sub.add_parser("adopt")
    p.add_argument("--eval", required=True)
    p.add_argument("--person", required=True)
    p.set_defaults(fn=cmd_adopt)
    p = sub.add_parser("cleanup")
    p.add_argument("--eval", required=True)
    p.set_defaults(fn=cmd_cleanup)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
