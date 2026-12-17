"""Learn from what the user deletes in Google Photos (off unless
config learn_deletions is "yes"). For each upload the script recorded, it
asks the API which items are still in the app's albums; an item that is gone
was deleted by the user ("not wanted"). Its face numbers (size, sharpness, rank, match score
and embedding, saved at upload; no image) go to private/state/deletion-labels.json,
together with the items still there, so a focus rule or a "not this child"
example can be set from them. A deleted photo whose match was borderline (score below the person's "sure"
threshold + 0.05) also becomes a "not this child" example; a clear match is
kept as a focus/size label only, since a real photo may be deleted as a bad
shot. Nothing here changes a threshold.
"""
from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from digest import CONFIG, PRIVATE, STATE, load_json, private_dirs, save_json  # noqa: E402

LABELS = STATE / "deletion-labels.json"


def check(photos=None) -> dict:
    cfg = load_json(CONFIG, {})
    up_p = PRIVATE / "uploaded.json"
    up = load_json(up_p, {})
    tracked = {h: v for h, v in up.items() if v.get("media_id") and not v.get("deleted")}
    if not tracked:
        return {"tracked": 0, "deleted": 0}
    if photos is None:
        import gphotos
        photos = gphotos.Photos()
    ids = cfg.get("album_ids", {})
    # an album with no known id can't be checked: never count its uploads as deleted
    tracked = {h: v for h, v in tracked.items() if ids.get(v["album"])}
    present: set[str] = set()
    for title in {v["album"] for v in tracked.values()}:
        present |= {i["id"] for i in photos.album_items(ids[title])}
    labels = load_json(LABELS, [])
    now = datetime.now().isoformat(timespec="seconds")
    deleted, negatives = 0, {}
    for h, v in tracked.items():
        if v["media_id"] not in present:
            v["deleted"] = now
            labels.append({**{k: v[k] for k in v if k not in ("deleted", "feature")}, "kept": False, "seen": now})
            deleted += 1
            # a deleted photo is "not wanted"; it becomes a "not this child" example only
            # when the match was borderline (a clear match may just be a bad shot)
            if is_borderline(v, cfg):
                negatives.setdefault(v["person"], []).append(v["feature"])
    private_dirs()
    for person, feats in negatives.items():
        add_negatives(person, feats)
    save_json(LABELS, labels)
    save_json(up_p, up)
    return {"tracked": len(tracked), "deleted": deleted,
            "negatives": sum(len(f) for f in negatives.values())}


BORDER = 0.05  # within this much above the person's "sure" threshold counts as borderline


def is_borderline(v: dict, cfg: dict) -> bool:
    if not (v.get("person") and v.get("feature") and isinstance(v.get("score"), (int, float))):
        return False
    sure = cfg.get("person_thresholds", {}).get(v["person"], [cfg.get("threshold", 0.42)])[0]
    return v["score"] < sure + BORDER


def add_negatives(person: str, feats: list) -> None:
    import numpy as np
    d = PRIVATE / "negatives"
    d.mkdir(mode=0o700, exist_ok=True)
    p = d / f"{person}.npy"
    new = np.asarray(feats, dtype=np.float32)
    if new.ndim != 2 or new.shape[1] != 128:
        return
    old = np.load(p, allow_pickle=False) if p.exists() else np.zeros((0, 128), np.float32)
    np.save(p, np.vstack([old, new]).astype(np.float32))
    p.chmod(0o600)


def main() -> int:
    if load_json(CONFIG, {}).get("learn_deletions") != "yes":
        print("LEARN_DELETIONS: off")
        return 0
    r = check()
    print(f"LEARN_DELETIONS: {r['deleted']} of {r['tracked']} tracked uploads were deleted by the user, "
          f"{r.get('negatives', 0)} borderline ones added as not-this-child examples")
    return 0


if __name__ == "__main__":
    sys.exit(main())
