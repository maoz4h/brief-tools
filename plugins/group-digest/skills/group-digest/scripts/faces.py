"""Local face matching with OpenCV: YuNet finds faces, SFace turns each face
into a 128-number embedding, and cosine similarity compares it with the
reference photos. Everything runs on this Mac; no image leaves it.
"""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path

os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")  # quiet backend warnings
import cv2  # noqa: E402
import numpy as np  # noqa: E402

YUNET = "face_detection_yunet_2023mar.onnx"
SFACE = "face_recognition_sface_2021dec.onnx"
MAX_SIDE = 1600      # larger photos are shrunk first (speed; WhatsApp sends ~1600 anyway)
MIN_FACE = 24        # pixels; smaller faces are ignored
DETECT_SCORE = 0.8


@dataclass
class Face:
    box: tuple[int, int, int, int]
    feature: np.ndarray  # normalized 128-d


class Matcher:
    def __init__(self, models_dir: Path):
        self.det = cv2.FaceDetectorYN.create(str(models_dir / YUNET), "", (320, 320),
                                             DETECT_SCORE, 0.3, 5000)
        self.rec = cv2.FaceRecognizerSF.create(str(models_dir / SFACE), "")

    @staticmethod
    def load(path: Path):
        data = np.fromfile(str(path), dtype=np.uint8)  # handles non-ASCII paths
        if data.size == 0:
            return None
        img = cv2.imdecode(data, cv2.IMREAD_COLOR)
        if img is None:
            return None
        h, w = img.shape[:2]
        s = MAX_SIDE / max(h, w)
        if s < 1:
            img = cv2.resize(img, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
        return img

    def any_face(self, img) -> bool:
        """The strict question "may a model look at this picture?": any face at all, of any size and at a low
        score, also on an enlarged copy. A document wrongly taken for a photo is fine; the opposite is not."""
        self.det.setScoreThreshold(0.4)
        try:
            for scale in (1, 2):
                big = img if scale == 1 else cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
                self.det.setInputSize((big.shape[1], big.shape[0]))
                _, found = self.det.detect(big)
                if found is not None and len(found):
                    return True
            return False
        finally:
            self.det.setScoreThreshold(DETECT_SCORE)

    def faces(self, img) -> list[Face]:
        h, w = img.shape[:2]
        self.det.setInputSize((w, h))
        _, found = self.det.detect(img)
        out = []
        if found is None:
            return out
        for f in found:
            x, y, fw, fh = (int(v) for v in f[:4])
            if min(fw, fh) < MIN_FACE:
                continue
            crop = self.rec.alignCrop(img, f)
            feat = self.rec.feature(crop).flatten().astype(np.float32)
            n = np.linalg.norm(feat)
            if n:
                out.append(Face((x, y, fw, fh), feat / n))
        return out


def file_hash(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:16]


def load_refs(m: Matcher, refs_dir: Path, cache: Path) -> tuple[dict[str, np.ndarray], list[str]]:
    """Embeddings per person label, from refs/<label>/*. Uses the largest
    face in each reference photo. Cached by file hash. Returns (refs, notes)."""
    old = {}
    if cache.exists():
        with np.load(cache, allow_pickle=False) as z:
            old = {k: z[k] for k in z.files}
    new, refs, notes = {}, {}, []
    for person in sorted(p for p in refs_dir.iterdir() if p.is_dir()) if refs_dir.exists() else []:
        feats = []
        for f in sorted(person.iterdir()):
            if f.name.startswith(".") or not f.is_file():
                continue
            key = f"{person.name}__{file_hash(f)}"
            if key in old:
                feat = old[key]
            else:
                img = m.load(f)
                fs = m.faces(img) if img is not None else []
                if not fs:
                    notes.append(f"no face found in a reference photo of {person.name}: {f.name}")
                    continue
                if len(fs) > 1:
                    notes.append(f"{len(fs)} faces in {person.name}/{f.name}; used the largest")
                feat = max(fs, key=lambda x: x.box[2] * x.box[3]).feature
            new[key] = feat
            feats.append(feat)
        if feats:
            refs[person.name] = np.stack(feats)
    # Faces the user labeled in real group photos (evaluate.py adopt): embeddings only.
    extra_dir = cache.parent / "refs-extra"
    for f in sorted(extra_dir.glob("*.npy")) if extra_dir.exists() else []:
        mat = np.load(f, allow_pickle=False)
        if mat.ndim == 2 and len(mat):
            refs[f.stem] = np.concatenate([refs[f.stem], mat]) if f.stem in refs else mat
    cache.parent.mkdir(parents=True, exist_ok=True)
    if new:
        np.savez(cache, **new)
    else:
        cache.unlink(missing_ok=True)
    return refs, notes


TOP = 3          # mean of the 3 nearest references ...
TOP_FROM = 10    # ... once a person has this many; with fewer, the single nearest


def person_score(feature: np.ndarray, mat: np.ndarray) -> float:
    sims = np.sort(mat @ feature)[::-1]
    return float(np.mean(sims[:TOP if len(mat) >= TOP_FROM else 1]))


def best_match(faces: list[Face], refs: dict[str, np.ndarray]) -> tuple[str | None, float]:
    """Best score of any face in the photo for any person."""
    best, label = -1.0, None
    for face in faces:
        for person, mat in refs.items():
            s = person_score(face.feature, mat)
            if s > best:
                best, label = s, person
    return label, best


def load_negatives(private: Path) -> dict[str, np.ndarray]:
    """Faces the user said are NOT that person (private/negatives/<label>.npy)."""
    d = private / "negatives"
    out = {}
    for f in sorted(d.glob("*.npy")) if d.exists() else []:
        mat = np.load(f, allow_pickle=False)
        if mat.ndim == 2 and len(mat):
            out[f.stem] = mat
    return out


def face_score(feature: np.ndarray, person: str, refs: dict, negs: dict | None = None) -> float:
    """A face's score for a person; -1 when the face is at least as close to a
    face the user rejected for that person as it is to the person."""
    s = person_score(feature, refs[person])
    if negs and person in negs and float(np.max(negs[person] @ feature)) >= s:
        return -1.0
    return s


def scores_by_person(faces: list[Face], refs: dict[str, np.ndarray], negs: dict | None = None) -> dict[str, float]:
    return {p: max((face_score(f.feature, p, refs, negs) for f in faces), default=-1.0)
            for p in refs}


# Upload only photos where the child is a main subject of the photo (the focus rule).
# These are starting values; tune them per family with evaluate.py.
MIN_FACE_FRAC = 0.015  # narrower than this share of the photo width: clearly background
SIZE_MIN = 0.60        # the child's face at least 60% the size (area) of the biggest face ...
SHARP_MIN = 0.55       # ... and at least 55% as sharp as the sharpest face


def best_face(fs: list[Face], person: str, refs: dict, negs: dict | None = None) -> int:
    return max(range(len(fs)), key=lambda i: face_score(fs[i].feature, person, refs, negs))


def sharpness(img, box) -> float:
    x, y, w, h = (int(v) for v in box)
    crop = img[max(0, y):y + h, max(0, x):x + w]
    if crop.size == 0:
        return 0.0
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    gray = cv2.resize(gray, (64, 64), interpolation=cv2.INTER_AREA)  # same scale for every face
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def in_focus(img, fs: list[Face], i: int, min_frac: float = MIN_FACE_FRAC) -> bool:
    """True when face i is a main subject of the photo: not tiny, at least
    SIZE_MIN of the biggest face's area and at least SHARP_MIN as sharp as the
    sharpest face. Anything else is not uploaded."""
    if fs[i].box[2] < min_frac * img.shape[1]:
        return False
    areas = [f.box[2] * f.box[3] for f in fs]
    if areas[i] < SIZE_MIN * max(areas):
        return False
    sharp = [sharpness(img, f.box) for f in fs]
    return max(sharp) == 0 or sharp[i] >= SHARP_MIN * max(sharp)


def focus_features(img, fs: list[Face], i: int) -> dict:
    """What a focus rule looks at, for face i of a photo (numbers only)."""
    areas = [f.box[2] * f.box[3] for f in fs]
    sharp = [sharpness(img, f.box) for f in fs]
    h, w = img.shape[:2]
    x, y, bw, bh = fs[i].box
    centre = (((x + bw / 2) / w - 0.5) ** 2 + ((y + bh / 2) / h - 0.5) ** 2) ** 0.5
    return {"faces": len(fs), "rank": sorted(areas, reverse=True).index(areas[i]) + 1,
            "size_vs_largest": round(areas[i] / max(areas), 3),
            "sharp_vs_best": round(sharp[i] / max(sharp), 3) if max(sharp) else 0.0,
            "width_share": round(bw / w, 4), "from_centre": round(centre, 3)}
