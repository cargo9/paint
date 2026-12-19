"""Paint projects: a zip with the pixels, the objects and a preview.

A project is either a `.paint` file, or a private copy that Paint keeps when an image with
objects is exported. The copy is found by the hash of the exported file, so objects are
editable again when that image is reopened, even after it was renamed. Nothing is ever
embedded in the exported image: what was covered by an object must stay covered.
"""
import hashlib
import io
import json
import os
import zipfile

import cairo

EXT = "paint"
MIME = "application/x-paint-project"
VERSION = 1
STORE = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"),
                     "paint", "exports")
STORE_MAX_FILES = 60
STORE_MAX_BYTES = 400 * 1024 * 1024
PREVIEW = 512


def is_project(path):
    return os.path.splitext(path)[1].lower() == "." + EXT


def _png(surface):
    buf = io.BytesIO()
    surface.write_to_png(buf)
    return buf.getvalue()


def _scaled(src, limit=None):
    """ARGB32 copy of a surface, reduced to fit the limit if one is given."""
    w, h = src.get_width(), src.get_height()
    k = min(1.0, limit / max(w, h)) if limit else 1.0
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, max(1, round(w * k)), max(1, round(h * k)))
    cr = cairo.Context(s)
    cr.scale(k, k)
    cr.set_source_surface(src, 0, 0)
    cr.paint()
    return s


def _surface(data):
    return _scaled(cairo.ImageSurface.create_from_png(io.BytesIO(data)))


def write(path, raster, objects, bg, flat):
    """Write atomically, so a crash never leaves a broken project behind."""
    images, names, items = [], {}, []
    for o in objects:
        d = {"type": type(o).__name__}
        for k, v in vars(o).items():
            if k.startswith("_"):
                continue
            if isinstance(v, cairo.ImageSurface):
                if id(v) not in names:           # duplicated pictures share one file
                    names[id(v)] = f"images/{len(images)}.png"
                    images.append((names[id(v)], v))
                v = {"image": names[id(v)]}
            d[k] = v
        items.append(d)
    tmp = path + ".tmp"
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED) as z:
            z.writestr("project.json", json.dumps({"version": VERSION, "bg": bg, "objects": items},
                                                  ensure_ascii=False))
            z.writestr("preview.png", _png(_scaled(flat, PREVIEW)))
            z.writestr("canvas.png", _png(raster))
            for name, s in images:
                z.writestr(name, _png(s))
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def read(path, classes):
    """Return (raster, objects, bg). classes maps a type name to its class."""
    with zipfile.ZipFile(path) as z:
        meta = json.loads(z.read("project.json"))
        if meta["version"] > VERSION:
            raise ValueError("made with a newer version of Paint")
        cache, objects = {}, []
        for d in meta["objects"]:
            cls = classes[d.pop("type")]
            o = cls.__new__(cls)
            for k, v in d.items():
                if isinstance(v, dict):
                    name = v["image"]
                    if name not in cache:
                        cache[name] = _surface(z.read(name))
                    v = cache[name]
                elif isinstance(v, list):
                    v = tuple(v)
                setattr(o, k, v)
            objects.append(o)
        bg = meta["bg"]
        return _surface(z.read("canvas.png")), objects, tuple(bg) if bg else None


def write_thumbnail(path, out, size=256):
    with zipfile.ZipFile(path) as z:
        _scaled(_surface(z.read("preview.png")), size).write_to_png(out)


# ------------------------------------------------------------- exported images
def _key(image_path):
    h = hashlib.sha256()
    with open(image_path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return os.path.join(STORE, f"{h.hexdigest()}.{EXT}")


def remember(image_path, raster, objects, bg, flat):
    """Keep the editable version of a freshly exported image."""
    os.makedirs(STORE, mode=0o700, exist_ok=True)
    write(_key(image_path), raster, objects, bg, flat)
    _prune()


def recall(image_path, classes):
    """Editable version of an image, or None if it was not exported from here."""
    if not os.path.isdir(STORE):
        return None
    p = _key(image_path)
    if not os.path.exists(p):
        return None
    os.utime(p)                                  # recently used copies are pruned last
    return read(p, classes)


def _prune():
    files = sorted((e for e in os.scandir(STORE) if e.name.endswith("." + EXT)),
                   key=lambda e: e.stat().st_mtime, reverse=True)
    total = 0
    for i, e in enumerate(files):
        total += e.stat().st_size
        if i and (i >= STORE_MAX_FILES or total > STORE_MAX_BYTES):
            os.unlink(e.path)
