#!/usr/bin/env python3
"""Paint — простой редактор в стиле macOS dark glass.

Холст (пиксели) + объекты поверх (фигуры, стрелки, текст, картинки), которые
можно двигать и менять, пока не сохранишь. Перетаскивание файлов, Ctrl+V/C.
"""
import math
import os
import subprocess
import sys
import tempfile
import threading
import urllib.parse
import urllib.request

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango, PangoCairo  # noqa: E402
import cairo  # noqa: E402
import numpy as np  # noqa: E402

import ocr  # noqa: E402
import project  # noqa: E402
import shapes  # noqa: E402

GLib.set_prgname("paint")
GLib.set_application_name("Paint")

HOME = os.path.expanduser("~")
TAILDROP = os.path.join(HOME, ".local/bin/taildrop-send")
ACCENT = (0.04, 0.52, 1.0)
HISTORY_MAX = 40
HISTORY_BYTES = 800 * 1024 * 1024   # a 4K canvas takes 32 MB per changed copy
HOLD_MS = 550               # keep the brush still this long to get a clean shape
SNAP_PX = 7                 # guide distance, in screen pixels
GUIDE = (1.0, 0.22, 0.62)
SAVE_FORMATS = {"png": "PNG", "jpg": "JPEG", "jpeg": "JPEG", "webp": "WEBP", "bmp": "BMP",
                "tif": "TIFF", "tiff": "TIFF", "avif": "AVIF", "gif": "GIF", "ico": "ICO"}
OPEN_EXTS = {project.EXT}
for _f in GdkPixbuf.Pixbuf.get_formats():
    OPEN_EXTS.update(e.lower() for e in _f.get_extensions())

SWATCHES = ["#ff3b30", "#ff9500", "#ffcc00", "#34c759", "#00c7be", "#0a84ff",
            "#5e5ce6", "#bf5af2", "#ff2d55", "#a2845e", "#ffffff", "#8e8e93", "#3a3a3c", "#000000"]

# --------------------------------------------------------------- иконки (SVG)
_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" '
        'stroke="#f2f2f7" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{}</svg>')
ICONS = {
    "select": '<path d="M6 3.5l12 8.2-5.6 1.2-3 5.6z"/>',
    "brush": '<path d="M4 20l1.2-4.2L15.8 5.2a2 2 0 0 1 3 3L8.2 18.8z"/><path d="M13.8 7.2l3 3"/>',
    "marker": '<path d="M7.5 14.5l7.8-9.3a2 2 0 0 1 2.9-.2l1 1a2 2 0 0 1-.2 2.9l-9.3 7.8z"/>'
              '<path d="M7.5 14.5L6 18l1 1-3 1 1-3 1-1"/><path d="M12 20h8" stroke-opacity=".5" stroke-width="2.5"/>',
    "eraser": '<path d="M9 19.5h11"/><path d="M5 15.2l8.6-8.6a2 2 0 0 1 2.8 0l2.9 2.9a2 2 0 0 1 0 2.8L12.4 19.5H9.3z"/>'
              '<path d="M9.4 10.8l5.8 5.8"/>',
    "fill": '<path d="M4.5 11.5L11 5l7 7-6.5 6.5a1.5 1.5 0 0 1-2.1 0l-4.9-4.9a1.5 1.5 0 0 1 0-2.1z"/>'
            '<path d="M8 3l3 2"/><path d="M4.5 12h13"/><path d="M20 15.5s1.7 2.2 1.7 3.4a1.7 1.7 0 0 1-3.4 0c0-1.2 1.7-3.4 1.7-3.4z"/>',
    "line": '<path d="M5 19L19 5"/>',
    "arrow": '<path d="M5 19L19 5"/><path d="M10.5 5H19v8.5"/>',
    "rect": '<rect x="4" y="6" width="16" height="12" rx="2"/>',
    "ellipse": '<ellipse cx="12" cy="12" rx="8.5" ry="6.5"/>',
    "text": '<path d="M5.5 6.5V5h13v1.5"/><path d="M12 5v14"/><path d="M9.5 19h5"/>',
    "pixelate": '<rect x="4" y="4" width="16" height="16" rx="2"/>'
                '<path d="M4 9.3h16M4 14.7h16M9.3 4v16M14.7 4v16" stroke-opacity=".55"/>'
                '<path d="M9.3 4h5.4v5.3H9.3zM4 9.3h5.3v5.4H4zM14.7 14.7H20v5.3h-5.3z" fill="#f2f2f7" stroke="none"/>',
    "picker": '<path d="M13.5 6.5l4 4"/><path d="M15 5l1.6-1.6a2 2 0 0 1 2.9 0l1.1 1.1a2 2 0 0 1 0 2.9L19 9"/>'
              '<path d="M14.5 9.5l-8.3 8.3L4 20l2.2-2.2"/><path d="M6.2 17.8l-.7.7"/>',
    "image": '<rect x="3.5" y="5" width="17" height="14" rx="2"/><circle cx="9" cy="10" r="1.6"/>'
             '<path d="M4 17l5-4.5 4 3.5 3-2.5 4 3.5"/>',
    "import": '<rect x="3.5" y="6" width="13" height="12" rx="2"/><circle cx="8" cy="10.2" r="1.3"/>'
              '<path d="M4 16.5l3.8-3.4 3 2.6 2-1.6 3.2 2.6"/><path d="M19.5 4v8M15.5 8h8"/>',
    "crop": '<path d="M7 3v14h14"/><path d="M3 7h14v14"/>',
    "scan": '<path d="M4 8V5.5A1.5 1.5 0 0 1 5.5 4H8M16 4h2.5A1.5 1.5 0 0 1 20 5.5V8M20 16v2.5a1.5 1.5 0 0 1-1.5 1.5H16'
            'M8 20H5.5A1.5 1.5 0 0 1 4 18.5V16"/><path d="M8.5 9h7M12 9v7"/>',
    "ruler": '<rect x="2.5" y="8" width="19" height="8" rx="1.5"/><path d="M6.5 8v3M10 8v4.5M13.5 8v3M17 8v4.5"/>',
    "magnet": '<path d="M5 4h4v8a3 3 0 0 0 6 0V4h4v8a7 7 0 0 1-14 0z"/><path d="M5 8h4M15 8h4"/>',
    "fillshape": '<rect x="4" y="6" width="16" height="12" rx="2" fill="#f2f2f7"/>',
}


def svg_pixbuf(name, size=18):
    loader = GdkPixbuf.PixbufLoader.new_with_type("svg")
    loader.set_size(size, size)
    loader.write(_SVG.format(ICONS[name]).encode())
    loader.close()
    return loader.get_pixbuf()


def svg_image(name, size=18):
    return Gtk.Image.new_from_pixbuf(svg_pixbuf(name, size))


CSS = b"""
window.paint { background-color: rgba(28, 28, 30, 0.80); color: #f2f2f7; }
scrolledwindow viewport { background: transparent; }
.toolbar { padding: 5px 8px; border-bottom: 1px solid rgba(255,255,255,0.08);
           background-color: rgba(255,255,255,0.03); }
.toolbar button, .toolbar menubutton > button {
    background: transparent; background-image: none; border: none; box-shadow: none;
    border-radius: 7px; padding: 4px 6px; min-height: 0; min-width: 0; color: #f2f2f7; outline: none; }
.toolbar button:hover, .toolbar menubutton > button:hover { background-color: rgba(255,255,255,0.12); }
.toolbar button:checked, .toolbar menubutton > button:checked { background-color: rgba(255,255,255,0.20); }
.toolbar button:disabled { opacity: 0.35; }
.tools { background-color: rgba(255,255,255,0.06); border-radius: 9px; padding: 2px; }
.tools button:checked { background-color: #0a84ff; }
.sep { background-color: rgba(255,255,255,0.12); min-width: 1px; margin: 5px 5px; }
.zoom-label { font-feature-settings: "tnum"; min-width: 46px; font-size: 12px; }
.status { color: rgba(242,242,247,0.55); font-size: 11px; background-color: rgba(28,28,30,0.7);
          border-radius: 7px; padding: 3px 8px; }
.toast { background-color: rgba(44,44,48,0.94); border-radius: 12px; padding: 8px 14px;
         border: 1px solid rgba(255,255,255,0.10); }
.drop-hint { background-color: rgba(10,132,255,0.18); border: 2px dashed rgba(10,132,255,0.9);
             border-radius: 16px; font-size: 16px; font-weight: 600; }
popover, dialog, messagedialog { background-color: rgba(40,40,44,0.97); color: #f2f2f7; }
popover { border: 1px solid rgba(255,255,255,0.10); border-radius: 12px; }
popover .heading { font-weight: 600; }
popover .key, dialog .key { color: rgba(242,242,247,0.55); }
popover button.item { background: transparent; background-image: none; border: none; box-shadow: none;
    border-radius: 7px; padding: 5px 10px; color: #f2f2f7; }
popover button.item:hover { background-color: rgba(255,255,255,0.10); }
popover button.item label { font-weight: normal; }
.swatch { border-radius: 11px; min-width: 22px; min-height: 22px; padding: 0;
          border: 2px solid rgba(255,255,255,0.15); background-image: none; box-shadow: none; }
.swatch:hover { border-color: rgba(255,255,255,0.6); }
.primary { background: #0a84ff; background-image: none; color: #fff; border: none; box-shadow: none;
           border-radius: 8px; padding: 5px 14px; }
.primary:hover { background: #2a94ff; }
.plain { background: rgba(255,255,255,0.10); background-image: none; border: none; box-shadow: none;
         border-radius: 8px; padding: 5px 14px; color: #f2f2f7; }
.font-btn { background: rgba(255,255,255,0.07); background-image: none; border: none; box-shadow: none;
            border-radius: 7px; padding: 3px 9px; font-size: 12px; color: #f2f2f7; min-height: 0; }
.font-btn:hover { background: rgba(255,255,255,0.14); }
.swatch.small { min-width: 20px; min-height: 20px; border-radius: 10px; }
popover .plain:checked { background: #0a84ff; color: #fff; }
.fontlist { background: transparent; }
.fontlist row { border-radius: 7px; color: #f2f2f7; }
.fontlist row:selected { background-color: #0a84ff; }
.fontlist row:hover:not(:selected) { background-color: rgba(255,255,255,0.08); }
.texteditor { background-color: rgba(255,255,255,0.06); border-radius: 8px; padding: 6px; }
.texteditor text { background-color: transparent; color: #f2f2f7; }
"""


# --------------------------------------------------------------- утилиты
def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def new_surface(w, h):
    return cairo.ImageSurface(cairo.FORMAT_ARGB32, max(1, int(w)), max(1, int(h)))


def copy_surface(src):
    s = new_surface(src.get_width(), src.get_height())
    cr = cairo.Context(s)
    cr.set_source_surface(src, 0, 0)
    cr.set_operator(cairo.OPERATOR_SOURCE)
    cr.paint()
    return s


def surface_from_pixbuf(pb):
    s = new_surface(pb.get_width(), pb.get_height())
    cr = cairo.Context(s)
    Gdk.cairo_set_source_pixbuf(cr, pb, 0, 0)
    cr.paint()
    return s


def load_surface(path):
    if project.is_project(path):                 # as a plain picture, for import
        doc = Doc(1, 1)
        doc.raster, doc.objects, doc.bg = project.read(path, OBJ_CLASSES)
        return doc.flatten()
    try:
        pb = GdkPixbuf.Pixbuf.new_from_file(path)
        pb = pb.apply_embedded_orientation() or pb
    except GLib.Error:
        out = subprocess.run(["magick", path + "[0]", "-auto-orient", "png:-"],
                             capture_output=True, check=True).stdout
        loader = GdkPixbuf.PixbufLoader.new_with_type("png")
        loader.write(out)
        loader.close()
        pb = loader.get_pixbuf()
    return surface_from_pixbuf(pb)


def surface_array(s):
    """numpy-вид на пиксели cairo-поверхности (BGRA, premultiplied), можно писать."""
    s.flush()
    h, stride = s.get_height(), s.get_stride()
    arr = np.ndarray((h, stride // 4, 4), np.uint8, s.get_data())
    return arr[:, :s.get_width()]


def to_pil(s):
    from PIL import Image
    s.flush()
    return Image.frombuffer("RGBA", (s.get_width(), s.get_height()), bytes(s.get_data()),
                            "raw", "BGRa", s.get_stride(), 1)


def draw_pill(cr, text, cx, cy, bounds, color=(0.11, 0.11, 0.12, 0.92)):
    """Small rounded label centred at (cx, cy) and kept inside the widget."""
    lay = PangoCairo.create_layout(cr)
    lay.set_font_description(Pango.FontDescription.from_string("Inter Semi-Bold 9"))
    lay.set_text(text, -1)
    _i, log = lay.get_pixel_extents()
    w, h = log.width + 14, log.height + 6
    x = max(4, min(bounds[0] - w - 4, cx - w / 2))
    y = max(4, min(bounds[1] - h - 4, cy - h / 2))
    r = h / 2
    cr.new_sub_path()
    cr.arc(x + r, y + r, r, math.pi / 2, 1.5 * math.pi)
    cr.arc(x + w - r, y + r, r, -math.pi / 2, math.pi / 2)
    cr.close_path()
    cr.set_source_rgba(*color)
    cr.fill()
    cr.set_source_rgb(1, 1, 1)
    cr.move_to(x + 7, y + 3)
    PangoCairo.show_layout(cr, lay)


def measure_ctx():
    return cairo.Context(new_surface(1, 1))


def flood_region(arr, sx, sy, tol):
    """Связная (4-соседи) область похожих цветов — построчным заполнением отрезков."""
    h, w, _ = arr.shape
    target = arr[sy, sx].astype(np.int16)
    mask = np.abs(arr.astype(np.int16) - target).max(axis=2) <= tol
    filled = np.zeros((h, w), bool)
    runs = {}

    def row_runs(y):
        r = runs.get(y)
        if r is None:
            d = np.diff(np.concatenate(([0], mask[y].astype(np.int8), [0])))
            r = (np.flatnonzero(d == 1), np.flatnonzero(d == -1) - 1)
            runs[y] = r
        return r

    stack = [(sx, sy)]
    while stack:
        x, y = stack.pop()
        starts, ends = row_runs(y)
        i = int(np.searchsorted(starts, x, "right")) - 1
        if i < 0 or ends[i] < x:
            continue
        lo, hi = int(starts[i]), int(ends[i])
        if filled[y, lo]:
            continue
        filled[y, lo:hi + 1] = True
        for ny in (y - 1, y + 1):
            if 0 <= ny < h:
                s2, e2 = row_runs(ny)
                j = int(np.searchsorted(e2, lo, "left"))
                while j < len(s2) and s2[j] <= hi:
                    if not filled[ny, s2[j]]:
                        stack.append((int(s2[j]), ny))
                    j += 1
    # захватываем 1px сглаженного края
    grown = filled.copy()
    grown[1:] |= filled[:-1]; grown[:-1] |= filled[1:]
    grown[:, 1:] |= filled[:, :-1]; grown[:, :-1] |= filled[:, 1:]
    edge = grown & ~filled & (np.abs(arr.astype(np.int16) - target).max(axis=2) <= max(tol * 3, 96))
    return filled | edge


def base_keyname(ev):
    """Имя клавиши в первой раскладке (латиница), чтобы горячие клавиши работали и на русской."""
    km = Gdk.Keymap.get_for_display(Gdk.Display.get_default())
    res = km.translate_keyboard_state(ev.hardware_keycode, Gdk.ModifierType(0), 0)
    if res and res[0] and res[1]:
        name = Gdk.keyval_name(res[1]) or ""
        if name:
            return name
    return Gdk.keyval_name(ev.keyval) or ""


class Mips:
    """Half-size copies of a surface, so drawing a huge image zoomed out stays cheap.

    Only for the screen: saving always uses the original pixels.
    """
    _pictures = {}                               # id(surface) -> Mips, oldest first
    PICTURES_MAX = 24

    def __init__(self, surface):
        self.levels = [surface]
        while max(self.levels[-1].get_width(), self.levels[-1].get_height()) > 512:
            prev = self.levels[-1]
            self.levels.append(new_surface((prev.get_width() + 1) // 2, (prev.get_height() + 1) // 2))
        self.update(0, 0, surface.get_width(), surface.get_height())

    @classmethod
    def for_picture(cls, surface):
        m = cls._pictures.pop(id(surface), None) or cls(surface)
        cls._pictures[id(surface)] = m           # holds the surface, so the id stays valid
        if len(cls._pictures) > cls.PICTURES_MAX:
            del cls._pictures[next(iter(cls._pictures))]
        return m

    def update(self, x, y, w, h):
        """Refresh the copies after a change inside the given rectangle."""
        x1, y1, x2, y2 = x, y, x + w, y + h
        for src, dst in zip(self.levels, self.levels[1:]):
            x1, y1 = math.floor(x1 / 2) - 1, math.floor(y1 / 2) - 1
            x2, y2 = math.ceil(x2 / 2) + 1, math.ceil(y2 / 2) + 1
            cr = cairo.Context(dst)
            cr.rectangle(x1, y1, x2 - x1, y2 - y1)
            cr.clip()
            cr.set_operator(cairo.OPERATOR_SOURCE)
            cr.scale(0.5, 0.5)
            cr.set_source_surface(src, 0, 0)
            cr.get_source().set_filter(cairo.FILTER_BILINEAR)   # exactly a 2x2 average
            cr.get_source().set_extend(cairo.EXTEND_PAD)
            cr.paint()

    def paint(self, cr, scale):
        """Paint at (0, 0) in image units. scale: screen pixels per image pixel."""
        i = 0
        while i + 1 < len(self.levels) and scale * 2 ** (i + 1) <= 1.001:
            i += 1
        s = self.levels[i]
        cr.save()
        cr.rectangle(0, 0, self.levels[0].get_width(), self.levels[0].get_height())
        cr.clip()
        cr.scale(2 ** i, 2 ** i)
        cr.set_source_surface(s, 0, 0)
        cr.get_source().set_filter(cairo.FILTER_NEAREST if scale >= 2 else cairo.FILTER_BILINEAR)
        cr.paint()
        cr.restore()


# --------------------------------------------------------------- объекты
class Obj:
    opacity = 1.0

    def draw(self, cr):
        if self.opacity >= 0.999:
            self._draw(cr)
            return
        cr.push_group()
        self._draw(cr)
        cr.pop_group_to_source()
        cr.paint_with_alpha(self.opacity)

    def clone(self):
        o = self.__class__.__new__(self.__class__)
        o.__dict__.update(self.__dict__)
        return o

    def handles(self):
        x, y, w, h = self.bbox()
        return [(x, y), (x + w / 2, y), (x + w, y), (x + w, y + h / 2),
                (x + w, y + h), (x + w / 2, y + h), (x, y + h), (x, y + h / 2)]

    def hit(self, px, py, tol):
        x, y, w, h = self.bbox()
        return x - tol <= px <= x + w + tol and y - tol <= py <= y + h + tol


def resize_box(box, i, px, py, keep=False):
    """Тянем ручку i (0..7 по часовой с левого-верхнего) прямоугольника box."""
    x1, y1, x2, y2 = box
    if i in (0, 6, 7):
        x1 = px
    if i in (2, 3, 4):
        x2 = px
    if i in (0, 1, 2):
        y1 = py
    if i in (4, 5, 6):
        y2 = py
    if keep and i in (0, 2, 4, 6):
        ow, oh = box[2] - box[0], box[3] - box[1]
        if ow and oh:
            r = abs(ow / oh)
            w, h = x2 - x1, y2 - y1
            if abs(w) / r > abs(h):
                h = math.copysign(abs(w) / r, h or 1)
            else:
                w = math.copysign(abs(h) * r, w or 1)
            if i in (0, 6):
                x1 = x2 - w
            else:
                x2 = x1 + w
            if i in (0, 2):
                y1 = y2 - h
            else:
                y2 = y1 + h
    return x1, y1, x2, y2


class Shape(Obj):
    def __init__(self, kind, x1, y1, x2, y2, color, width, fill):
        self.kind, self.color, self.width, self.fill = kind, color, width, fill
        self.x1, self.y1, self.x2, self.y2 = x1, y1, x2, y2

    @property
    def is_line(self):
        return self.kind in ("line", "arrow")

    def bbox(self):
        x, y = min(self.x1, self.x2), min(self.y1, self.y2)
        return x, y, abs(self.x2 - self.x1), abs(self.y2 - self.y1)

    def handles(self):
        if self.is_line:
            return [(self.x1, self.y1), (self.x2, self.y2)]
        return super().handles()

    def set_handle(self, i, px, py, shift, start):
        if self.is_line:
            if i == 0:
                self.x1, self.y1 = px, py
            else:
                self.x2, self.y2 = px, py
            return
        x, y, w, h = start
        self.x1, self.y1, self.x2, self.y2 = resize_box((x, y, x + w, y + h), i, px, py, shift)

    def move(self, dx, dy):
        self.x1 += dx; self.x2 += dx; self.y1 += dy; self.y2 += dy

    def hit(self, px, py, tol):
        tol += self.width / 2
        if self.is_line:
            ax, ay, bx, by = self.x1, self.y1, self.x2, self.y2
            L2 = (bx - ax) ** 2 + (by - ay) ** 2
            t = 0 if L2 == 0 else max(0, min(1, ((px - ax) * (bx - ax) + (py - ay) * (by - ay)) / L2))
            return math.hypot(px - (ax + t * (bx - ax)), py - (ay + t * (by - ay))) <= tol
        return super().hit(px, py, tol)

    def _draw(self, cr):
        cr.save()
        cr.set_source_rgba(*self.color)
        cr.set_line_width(self.width)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        x, y, w, h = self.bbox()
        if self.kind == "rect":
            r = min(self.width * 1.2, w / 2, h / 2)
            cr.new_sub_path()
            cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
            cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
            cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
            cr.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
            cr.close_path()
            cr.fill() if self.fill else cr.stroke()
        elif self.kind == "ellipse":
            if w > 0.5 and h > 0.5:
                cr.save()
                cr.translate(x + w / 2, y + h / 2)
                cr.scale(w / 2, h / 2)
                cr.arc(0, 0, 1, 0, 2 * math.pi)
                cr.restore()
                cr.fill() if self.fill else cr.stroke()
        else:
            ex, ey = self.x2, self.y2
            if self.kind == "arrow":
                a = math.atan2(self.y2 - self.y1, self.x2 - self.x1)
                L = max(12, self.width * 4)
                L = min(L, math.hypot(self.x2 - self.x1, self.y2 - self.y1) * 0.9 + 1)
                ex, ey = self.x2 - math.cos(a) * L * 0.6, self.y2 - math.sin(a) * L * 0.6
            cr.move_to(self.x1, self.y1)
            cr.line_to(ex, ey)
            cr.stroke()
            if self.kind == "arrow":
                cr.move_to(self.x2, self.y2)
                cr.line_to(self.x2 - math.cos(a - 0.42) * L, self.y2 - math.sin(a - 0.42) * L)
                cr.line_to(self.x2 - math.cos(a + 0.42) * L, self.y2 - math.sin(a + 0.42) * L)
                cr.close_path()
                cr.fill_preserve()
                cr.set_line_width(max(1, self.width * 0.5))
                cr.stroke()
        cr.restore()


class Text(Obj):
    def __init__(self, x, y, text, color, size, font="Inter", bold=True, italic=False):
        self.x, self.y, self.text, self.color, self.size = x, y, text, color, size
        self.font, self.bold, self.italic = font, bold, italic

    def layout(self, cr):
        lay = PangoCairo.create_layout(cr)
        desc = Pango.FontDescription()
        desc.set_family(self.font)
        desc.set_weight(Pango.Weight.BOLD if self.bold else Pango.Weight.NORMAL)
        desc.set_style(Pango.Style.ITALIC if self.italic else Pango.Style.NORMAL)
        desc.set_absolute_size(self.size * Pango.SCALE)
        lay.set_font_description(desc)
        lay.set_text(self.text or " ", -1)
        return lay

    def bbox(self):
        _ink, log = self.layout(measure_ctx()).get_pixel_extents()
        return self.x, self.y, max(log.width, self.size * 0.4), max(log.height, self.size)

    def handles(self):
        x, y, w, h = self.bbox()
        return [(x + w, y + h)]

    def set_handle(self, _i, px, py, _shift, start):
        x, y, w, h = start
        k = max((py - y) / h if h else 1, 0.1)
        self.size = max(6, round(self._start_size * k))

    def move(self, dx, dy):
        self.x += dx; self.y += dy

    def _draw(self, cr):
        cr.save()
        cr.move_to(self.x, self.y)
        cr.set_source_rgba(*self.color)
        PangoCairo.show_layout(cr, self.layout(cr))
        cr.restore()


class Picture(Obj):
    on_screen = False                            # True only while the canvas draws itself

    def __init__(self, surface, x, y, w=None, h=None):
        self.surface = surface
        self.x, self.y = x, y
        self.w = w or surface.get_width()
        self.h = h or surface.get_height()

    def bbox(self):
        return self.x, self.y, self.w, self.h

    def set_handle(self, i, px, py, shift, start):
        x, y, w, h = start
        x1, y1, x2, y2 = resize_box((x, y, x + w, y + h), i, px, py, keep=not shift)
        self.x, self.y = min(x1, x2), min(y1, y2)
        self.w, self.h = max(2, abs(x2 - x1)), max(2, abs(y2 - y1))

    def move(self, dx, dy):
        self.x += dx; self.y += dy

    def _draw(self, cr):
        cr.save()
        cr.translate(self.x, self.y)
        if getattr(self, "flip", False):
            cr.translate(self.w, 0)
            cr.scale(-1, 1)
        kx, ky = self.w / self.surface.get_width(), self.h / self.surface.get_height()
        cr.scale(kx, ky)
        if Picture.on_screen:
            ux, uy = cr.user_to_device_distance(1, 0), cr.user_to_device_distance(0, 1)
            scale = max(math.hypot(*ux), math.hypot(*uy))
            if scale < 1:
                Mips.for_picture(self.surface).paint(cr, scale)
                cr.restore()
                return
        cr.set_source_surface(self.surface, 0, 0)
        cr.get_source().set_filter(cairo.FILTER_GOOD)
        cr.paint()
        cr.restore()


OBJ_CLASSES = {c.__name__: c for c in (Shape, Text, Picture)}


# --------------------------------------------------------------- документ
class Doc:
    def __init__(self, w, h, bg=(1, 1, 1)):
        self.bg = bg                       # None = прозрачный фон
        self.raster = new_surface(w, h)
        if bg:
            cr = cairo.Context(self.raster)
            cr.set_source_rgb(*bg)
            cr.paint()
        self.objects = []
        self.path = None
        self.blank = True                  # новый чистый лист, ничего не загружали
        self.history, self.hpos = [], -1
        self.saved_pos = 0
        self.push()

    @property
    def w(self):
        return self.raster.get_width()

    @property
    def h(self):
        return self.raster.get_height()

    @property
    def dirty(self):
        return self.hpos != self.saved_pos

    @property
    def pristine(self):
        return self.blank and self.path is None and self.hpos == 0 and not self.objects

    def cow(self):
        """Копия холста перед изменением пикселей (старые снимки истории не трогаем)."""
        self.raster = copy_surface(self.raster)
        return self.raster

    def push(self):
        del self.history[self.hpos + 1:]
        self.history.append((self.raster, [o.clone() for o in self.objects], self.bg))
        while len(self.history) > HISTORY_MAX or (len(self.history) > 3 and self._history_bytes() > HISTORY_BYTES):
            self.history.pop(0)
            self.saved_pos -= 1
        self.hpos = len(self.history) - 1

    def _history_bytes(self):
        unique = {id(h[0]): h[0] for h in self.history}.values()
        return sum(r.get_stride() * r.get_height() for r in unique)

    def restore(self, pos):
        self.hpos = pos
        raster, objs, bg = self.history[pos]
        self.raster, self.objects, self.bg = raster, [o.clone() for o in objs], bg

    def undo(self):
        if self.hpos > 0:
            self.restore(self.hpos - 1)
            return True
        return False

    def redo(self):
        if self.hpos < len(self.history) - 1:
            self.restore(self.hpos + 1)
            return True
        return False

    def render(self, cr, with_objects=True):
        cr.set_source_surface(self.raster, 0, 0)
        cr.paint()
        if with_objects:
            for o in self.objects:
                o.draw(cr)

    def flatten(self, rect=None, with_objects=True):
        x, y, w, h = rect or (0, 0, self.w, self.h)
        s = new_surface(w, h)
        cr = cairo.Context(s)
        cr.translate(-x, -y)
        self.render(cr, with_objects)
        return s

    def objects_in(self, rect):
        x, y, w, h = rect
        out = []
        for o in self.objects:
            ox, oy, ow, oh = o.bbox()
            pad = getattr(o, "width", 0)
            if ox - pad < x + w and ox + ow + pad > x and oy - pad < y + h and oy + oh + pad > y:
                out.append(o)
        return out

    def bake(self, objs=None):
        """Впечатать объекты в пиксели."""
        objs = list(self.objects if objs is None else objs)
        if not objs:
            return
        cr = cairo.Context(self.cow())
        for o in objs:
            o.draw(cr)
            self.objects.remove(o)

    def erase_rect(self, x, y, w, h):
        cr = cairo.Context(self.cow())
        cr.rectangle(x, y, w, h)
        if self.bg:
            cr.set_source_rgb(*self.bg)
            cr.fill()
        else:
            cr.set_operator(cairo.OPERATOR_CLEAR)
            cr.fill()


# --------------------------------------------------------------- холст
class Canvas(Gtk.DrawingArea):
    HANDLE = 5

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.scale, self.ox, self.oy = 1.0, 0.0, 0.0
        self.fit_mode = True
        self.mouse = None
        self.op = None                    # текущее действие мышью
        self.marquee = None               # (x, y, w, h) выделение пикселей
        self.space = False
        self.measure = None               # ruler: ((x, y), (x, y))
        self.ocr_range = None             # first and last selected word
        self.guides = ([], [])            # x and y positions of the active guides
        self._hold = 0
        self._mips = None                 # small copies of the canvas pixels
        self._ruler_cache = (None, None)
        self.set_can_focus(True)
        self.add_events(Gdk.EventMask.SCROLL_MASK | Gdk.EventMask.SMOOTH_SCROLL_MASK
                        | Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                        | Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK
                        | Gdk.EventMask.TOUCHPAD_GESTURE_MASK)
        self.connect("draw", self.on_draw)
        self.connect("scroll-event", self.on_scroll)
        self.connect("button-press-event", self.on_press)
        self.connect("button-release-event", self.on_release)
        self.connect("motion-notify-event", self.on_motion)
        self.connect("leave-notify-event", lambda *_: (setattr(self, "mouse", None), self.queue_draw()))
        self.connect("size-allocate", lambda *_: self.fit_mode and self.fit())
        self.pinch = Gtk.GestureZoom.new(self)
        self.pinch.connect("begin", self.on_pinch_begin)
        self.pinch.connect("scale-changed", self.on_pinch)
        self.checker = self._checker()

    @staticmethod
    def _checker():
        s = cairo.ImageSurface(cairo.FORMAT_RGB24, 16, 16)
        cr = cairo.Context(s)
        cr.set_source_rgb(0.80, 0.80, 0.82); cr.paint()
        cr.set_source_rgb(0.92, 0.92, 0.94)
        cr.rectangle(0, 0, 8, 8); cr.rectangle(8, 8, 8, 8); cr.fill()
        p = cairo.SurfacePattern(s)
        p.set_extend(cairo.EXTEND_REPEAT)
        return p

    @property
    def doc(self):
        return self.win.doc

    # --- вид ---
    def size(self):
        a = self.get_allocation()
        return max(a.width, 1), max(a.height, 1)

    def fit(self):
        w, h = self.size()
        pad = 40
        self.scale = min((w - pad) / self.doc.w, (h - pad) / self.doc.h, 1.0)
        self.scale = max(self.scale, 0.02)
        self.ox = (w - self.doc.w * self.scale) / 2
        self.oy = (h - self.doc.h * self.scale) / 2
        self.fit_mode = True
        self.queue_draw()
        self.win.update_status()

    def zoom_to(self, s, mx=None, my=None):
        w, h = self.size()
        s = max(0.02, min(s, 32))
        if mx is None:
            mx, my = w / 2, h / 2
        px, py = self.to_img(mx, my)
        self.scale = s
        self.ox, self.oy = mx - px * s, my - py * s
        self.fit_mode = False
        self.clamp()
        self.queue_draw()
        self.win.update_status()

    def clamp(self):
        """Не даём утащить картинку за пределы окна."""
        w, h = self.size()
        sw, sh = self.doc.w * self.scale, self.doc.h * self.scale
        m = 60
        self.ox = (w - sw) / 2 if sw <= w else min(m, max(w - sw - m, self.ox))
        self.oy = (h - sh) / 2 if sh <= h else min(m, max(h - sh - m, self.oy))

    def to_img(self, x, y):
        return (x - self.ox) / self.scale, (y - self.oy) / self.scale

    def to_scr(self, x, y):
        return x * self.scale + self.ox, y * self.scale + self.oy

    # --- отрисовка ---
    def on_draw(self, _w, cr):
        doc = self.doc
        sw, sh = doc.w * self.scale, doc.h * self.scale
        # тень под листом
        cr.set_source_rgba(0, 0, 0, 0.35)
        cr.rectangle(self.ox + 2, self.oy + 4, sw, sh)
        cr.fill()
        cr.rectangle(self.ox, self.oy, sw, sh)
        cr.set_source(self.checker)
        cr.fill()
        cr.save()
        cr.rectangle(self.ox, self.oy, sw, sh)
        cr.clip()
        cr.translate(self.ox, self.oy)
        cr.scale(self.scale, self.scale)
        if self._mips is None or self._mips.levels[0] is not doc.raster:
            self._mips = Mips(doc.raster)
        self._mips.paint(cr, self.scale * self.get_scale_factor())
        Picture.on_screen = True
        try:
            for o in doc.objects:
                o.draw(cr)
        finally:
            Picture.on_screen = False
        if self.op and self.op.get("preview"):
            self.op["preview"].draw(cr)
        cr.restore()
        self._draw_overlay(cr)

    def _draw_overlay(self, cr):
        if self.win.mode == "ruler":
            self._draw_ruler(cr)
            return
        if self.win.mode == "ocr":
            self._draw_ocr(cr)
            return
        sel = self.win.selected
        cr.set_line_width(1)
        if sel is not None and sel in self.doc.objects:
            x, y, w, h = sel.bbox()
            if not (isinstance(sel, Shape) and sel.is_line):
                (sx, sy), (ex, ey) = self.to_scr(x, y), self.to_scr(x + w, y + h)
                cr.set_source_rgb(*ACCENT)
                cr.set_dash([4, 3])
                cr.rectangle(int(sx) - 3.5, int(sy) - 3.5, int(ex - sx) + 7, int(ey - sy) + 7)
                cr.stroke()
                cr.set_dash([])
            for hx, hy in sel.handles():
                sx, sy = self.to_scr(hx, hy)
                cr.rectangle(int(sx) - self.HANDLE + 0.5, int(sy) - self.HANDLE + 0.5, self.HANDLE * 2, self.HANDLE * 2)
                cr.set_source_rgb(1, 1, 1)
                cr.fill_preserve()
                cr.set_source_rgb(*ACCENT)
                cr.stroke()
        if self.marquee:
            x, y, w, h = self.marquee
            (sx, sy), (ex, ey) = self.to_scr(x, y), self.to_scr(x + w, y + h)
            cr.rectangle(int(sx) + 0.5, int(sy) + 0.5, int(ex - sx), int(ey - sy))
            cr.set_source_rgba(*ACCENT, 0.12)
            cr.fill_preserve()
            cr.set_source_rgb(1, 1, 1)
            cr.stroke_preserve()
            cr.set_source_rgb(*ACCENT)
            cr.set_dash([5, 4])
            cr.stroke()
            cr.set_dash([])
        if self.guides[0] or self.guides[1]:
            x0, y0 = self.to_scr(0, 0)
            x1, y1 = self.to_scr(self.doc.w, self.doc.h)
            cr.set_source_rgb(*GUIDE)
            for x in self.guides[0]:
                sx = int(self.to_scr(x, 0)[0]) + 0.5
                cr.move_to(sx, y0); cr.line_to(sx, y1)
            for y in self.guides[1]:
                sy = int(self.to_scr(0, y)[1]) + 0.5
                cr.move_to(x0, sy); cr.line_to(x1, sy)
            cr.stroke()
        # круг-курсор кисти
        tool = self.win.tool
        if self.mouse and tool in ("brush", "marker", "eraser") and not self.space:
            r = self.win.brush_width(tool) * self.scale / 2
            mx, my = self.mouse
            cr.arc(mx, my, max(r, 1.5), 0, 2 * math.pi)
            cr.set_source_rgba(0, 0, 0, 0.6)
            cr.set_line_width(2.5)
            cr.stroke_preserve()
            cr.set_source_rgba(1, 1, 1, 0.9)
            cr.set_line_width(1)
            cr.stroke()

    # --- smart guides ---
    def _snap_lines(self, skip=None):
        xs, ys = [0, self.doc.w / 2, self.doc.w], [0, self.doc.h / 2, self.doc.h]
        for o in self.doc.objects:
            if o is not skip:
                x, y, w, h = o.bbox()
                xs += [x, x + w / 2, x + w]
                ys += [y, y + h / 2, y + h]
        return xs, ys

    def _snap_shift(self, values, lines):
        """Smallest shift that puts one of the values on a line, or 0."""
        best = min((ln - v for v in values for ln in lines), key=abs)
        return best if abs(best) <= SNAP_PX / self.scale else 0

    def snap_box(self, x, y, w, h, skip):
        xs, ys = self._snap_lines(skip)
        return (x + self._snap_shift((x, x + w / 2, x + w), xs),
                y + self._snap_shift((y, y + h / 2, y + h), ys))

    def snap_point(self, px, py, skip=None):
        xs, ys = self._snap_lines(skip)
        return px + self._snap_shift((px,), xs), py + self._snap_shift((py,), ys)

    def show_guides(self, o):
        """Guides only where the object really lines up with something."""
        x, y, w, h = o.bbox()
        xs, ys = self._snap_lines(o)
        self.guides = (sorted({ln for ln in xs for v in (x, x + w / 2, x + w) if abs(ln - v) < 0.3}),
                       sorted({ln for ln in ys for v in (y, y + h / 2, y + h) if abs(ln - v) < 0.3}))

    # --- ruler ---
    def _gaps(self, px, py):
        """From a pixel, walk in four directions until the color changes."""
        key = (self.doc, self.doc.hpos)
        if self._ruler_cache[0] != key:
            flat = self.doc.flatten()
            self._ruler_cache = (key, flat, surface_array(flat))
        arr = self._ruler_cache[2]
        x, y = int(px), int(py)

        def span(line, i):
            diff = np.abs(line.astype(np.int16) - line[i].astype(np.int16)).max(axis=1) > 20
            edges = np.flatnonzero(diff)
            k = int(np.searchsorted(edges, i))
            return (int(edges[k - 1]) + 1 if k else 0), (int(edges[k]) if k < len(edges) else len(line))
        return *span(arr[y], x), *span(arr[:, x], y)

    def _draw_ruler(self, cr):
        bounds = self.size()
        cr.set_source_rgb(*GUIDE)
        cr.set_line_width(1)
        m = self.measure
        if m:
            (ax, ay), (bx, by) = m
            (sx, sy), (ex, ey) = self.to_scr(ax, ay), self.to_scr(bx, by)
            w, h = abs(bx - ax), abs(by - ay)
            if w and h:
                cr.rectangle(int(min(sx, ex)) + 0.5, int(min(sy, ey)) + 0.5, int(abs(ex - sx)), int(abs(ey - sy)))
                cr.set_source_rgba(*GUIDE, 0.12)
                cr.fill_preserve()
                cr.set_source_rgb(*GUIDE)
                cr.stroke()
            cr.set_line_width(1.5)
            cr.move_to(sx, sy); cr.line_to(ex, ey)
            cr.stroke()
            text = f"{w} × {h}   ⤢ {math.hypot(w, h):.0f}" if w and h else f"{w or h} px"
            draw_pill(cr, text, (sx + ex) / 2, max(sy, ey) + 18, bounds)
            return
        if not self.mouse:
            return
        px, py = self.to_img(*self.mouse)
        if not (0 <= px < self.doc.w and 0 <= py < self.doc.h):
            return
        x1, x2, y1, y2 = self._gaps(px, py)
        mx, my = int(self.mouse[0]) + 0.5, int(self.mouse[1]) + 0.5
        (sx, sy), (ex, ey) = self.to_scr(x1, y1), self.to_scr(x2, y2)
        cr.move_to(sx, my); cr.line_to(ex, my)
        cr.move_to(mx, sy); cr.line_to(mx, ey)
        for x in (sx, ex):
            cr.move_to(x, my - 5); cr.line_to(x, my + 5)
        for y in (sy, ey):
            cr.move_to(mx - 5, y); cr.line_to(mx + 5, y)
        cr.stroke()
        draw_pill(cr, f"{x2 - x1} × {y2 - y1}", mx + 50, my + 20, bounds)

    def _measure_to(self, px, py, shift):
        (ax, ay), _b = self.measure
        bx = max(0, min(self.doc.w, round(px)))
        by = max(0, min(self.doc.h, round(py)))
        if shift:
            if abs(bx - ax) >= abs(by - ay):
                by = ay
            else:
                bx = ax
        self.measure = ((ax, ay), (bx, by))

    # --- text recognition ---
    def _draw_ocr(self, cr):
        bounds = self.size()
        x0, y0 = self.to_scr(0, 0)
        words = self.win.words
        cr.rectangle(x0, y0, self.doc.w * self.scale, self.doc.h * self.scale)
        if words:                                # dim everything except the words
            for w in words:
                sx, sy = self.to_scr(w.x - 2, w.y - 2)
                cr.rectangle(sx, sy, (w.w + 4) * self.scale, (w.h + 4) * self.scale)
                cr.new_sub_path()
        cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
        cr.set_source_rgba(0, 0, 0, 0.35)
        cr.fill()
        cr.set_fill_rule(cairo.FILL_RULE_WINDING)
        if words is None:
            draw_pill(cr, "Reading text…", bounds[0] / 2, 24, bounds)
            return
        lines = {}
        for w in self.ocr_selection():
            lines.setdefault(w.line, []).append(w)
        cr.set_source_rgba(*ACCENT, 0.42)
        for ws in lines.values():
            x, y = min(w.x for w in ws), min(w.y for w in ws)
            x2, y2 = max(w.x + w.w for w in ws), max(w.y + w.h for w in ws)
            sx, sy = self.to_scr(x - 2, y - 2)
            cr.rectangle(sx, sy, (x2 - x + 4) * self.scale, (y2 - y + 4) * self.scale)
        cr.fill()
        draw_pill(cr, "Drag over text to copy   ·   Ctrl+A: copy all   ·   Esc: done", bounds[0] / 2, 24, bounds)

    def ocr_selection(self):
        if self.ocr_range is None or not self.win.words:
            return []
        a, b = sorted(self.ocr_range)
        return self.win.words[a:b + 1]

    def word_at(self, px, py, near=None):
        """Index of the closest word. near: only within this many screen pixels."""
        best, dist = None, None
        for i, w in enumerate(self.win.words or []):
            dx = max(w.x - px, 0, px - w.x - w.w)
            dy = max(w.y - py, 0, py - w.y - w.h)
            d = dx + dy * 4                      # prefer words on the same line
            if dist is None or d < dist:
                best, dist = i, d
        if near is not None and dist is not None and dist * self.scale > near:
            return None
        return best

    # --- smart shapes ---
    def _arm_hold(self, x, y):
        """Restart the timer only after real movement, so a shaky hand still counts as still."""
        at = self.op.get("hold_at")
        if at and math.dist(at, (x, y)) < 4:
            return
        self.op["hold_at"] = (x, y)
        self._disarm_hold()
        self._hold = GLib.timeout_add(HOLD_MS, self._on_hold)

    def _disarm_hold(self):
        if self._hold:
            GLib.source_remove(self._hold)
            self._hold = 0

    def _on_hold(self):
        self._hold = 0
        op = self.op
        if not op or op["type"] != "stroke":
            return False
        found = shapes.recognize(op["pts"], min_size=14 / self.scale)
        if found:
            kind, x1, y1, x2, y2 = found
            win = self.win
            self.doc.raster = op["base"]         # drop the rough stroke
            s = Shape(kind, x1, y1, x2, y2, (*win.color[:3], 1.0), win.width, False)
            self.op = {"type": "smart", "preview": s, "start": op["pts"][-1], "box": (x1, y1, x2, y2)}
            self.queue_draw()
        return False

    def _drag_smart(self, px, py):
        """Still holding after the shape appeared: adjust it."""
        s, (hx, hy), (x1, y1, x2, y2) = self.op["preview"], self.op["start"], self.op["box"]
        if s.is_line:
            s.x2, s.y2 = shapes.straighten(x1, y1, x2 + px - hx, y2 + py - hy, limit=3)
            return
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        k = max(0.1, math.dist((px, py), (cx, cy)) / max(1, math.dist((hx, hy), (cx, cy))))
        w, h = (x2 - x1) / 2 * k, (y2 - y1) / 2 * k
        s.x1, s.y1, s.x2, s.y2 = cx - w, cy - h, cx + w, cy + h

    # --- поиск объектов ---
    def object_at(self, px, py):
        tol = 4 / self.scale
        for o in reversed(self.doc.objects):
            if o.hit(px, py, tol):
                return o
        return None

    def handle_at(self, sx, sy):
        sel = self.win.selected
        if sel is None or sel not in self.doc.objects:
            return None
        for i, (hx, hy) in enumerate(sel.handles()):
            hx, hy = self.to_scr(hx, hy)
            if abs(hx - sx) <= self.HANDLE + 3 and abs(hy - sy) <= self.HANDLE + 3:
                return i
        return None

    # --- мышь ---
    def on_scroll(self, _w, ev):
        dev = ev.get_source_device()
        touchpad = dev is not None and dev.get_source() == Gdk.InputSource.TOUCHPAD
        ctrl = ev.state & Gdk.ModifierType.CONTROL_MASK
        if ev.direction == Gdk.ScrollDirection.SMOOTH:
            _ok, dx, dy = ev.get_scroll_deltas()
        else:
            dx, dy = 0, {Gdk.ScrollDirection.UP: -1, Gdk.ScrollDirection.DOWN: 1}.get(ev.direction, 0)
        if touchpad and not ctrl:
            self.ox -= dx * 30
            self.oy -= dy * 30
            self.fit_mode = False
            self.clamp()
            self.queue_draw()
        elif dy:
            self.zoom_to(self.scale * (1.2 ** (-dy)), ev.x, ev.y)
        return True

    def on_pinch_begin(self, g, _seq):
        self._pinch = self.scale
        ok, x, y = g.get_bounding_box_center()
        self._pinch_xy = (x, y) if ok else (None, None)

    def on_pinch(self, _g, k):
        self.zoom_to(self._pinch * k, *self._pinch_xy)

    def on_press(self, _w, ev):
        self.grab_focus()
        win, doc = self.win, self.doc
        if ev.button == 2 or (ev.button == 1 and self.space):
            self.op = {"type": "pan", "start": (ev.x, ev.y, self.ox, self.oy)}
            return True
        px, py = self.to_img(ev.x, ev.y)
        shift = bool(ev.state & Gdk.ModifierType.SHIFT_MASK)
        if win.mode:
            if ev.button == 1:
                self._press_mode(ev, px, py)
            return True
        if ev.button == 3:
            o = self.object_at(px, py)
            if o:
                win.select(o)
                win.object_menu(ev)
            return True
        if ev.button != 1:
            return False
        tool = win.tool
        dbl = ev.type == Gdk.EventType._2BUTTON_PRESS

        # ручки и перемещение выбранного объекта работают в любом «объектном» инструменте
        if tool in ("select", "line", "arrow", "rect", "ellipse", "text"):
            hi = self.handle_at(ev.x, ev.y)
            if hi is not None:
                sel = win.selected
                if isinstance(sel, Text):
                    sel._start_size = sel.size
                self.op = {"type": "handle", "i": hi, "start": sel.bbox(), "changed": False}
                return True
            o = self.object_at(px, py)
            if o is not None and (tool == "select" or o is win.selected or tool == "text"):
                if dbl and tool == "select":
                    win.select(o)
                    self.op = None
                    win.open_inspector(o)
                    return True
                if dbl and isinstance(o, Text) or (tool == "text" and isinstance(o, Text)):
                    win.select(o)
                    win.edit_text(o)
                    return True
                win.select(o)
                self.op = {"type": "move", "last": (px, py), "changed": False}
                return True

        if tool == "select":
            m = self.marquee
            if m and m[0] <= px <= m[0] + m[2] and m[1] <= py <= m[1] + m[3]:
                pic = win.lift_marquee()
                self.op = {"type": "move", "last": (px, py), "changed": True, "lifted": pic}
                return True
            win.select(None)
            self.marquee = None
            self.op = {"type": "marquee", "start": (px, py)}
        elif tool in ("brush", "marker", "eraser"):
            win.select(None)
            base = doc.raster
            doc.cow()
            self.op = {"type": "stroke", "tool": tool, "base": base, "pts": [(px, py)]}
            self._render_stroke()
            if tool == "brush":
                self._arm_hold(ev.x, ev.y)
        elif tool in ("line", "arrow", "rect", "ellipse"):
            win.select(None)
            if win.snap and not ev.state & Gdk.ModifierType.CONTROL_MASK:
                px, py = self.snap_point(px, py)
            s = Shape(tool, px, py, px, py, win.color, win.width, win.fill and tool in ("rect", "ellipse"))
            self.op = {"type": "shape", "preview": s, "start": (px, py)}
        elif tool == "text":
            t = Text(px, py - win.text_size * 0.6, "", win.color, win.text_size,
                     win.text_font, win.text_bold, win.text_italic)
            doc.objects.append(t)
            win.select(t)
            win.edit_text(t, new=True)
        elif tool == "fill":
            win.flood_fill(int(px), int(py))
        elif tool == "pixelate":
            win.select(None)
            self.op = {"type": "pixelate", "start": (px, py)}
            self.marquee = (px, py, 0, 0)
        elif tool == "picker":
            win.pick_color(px, py)
        self.queue_draw()
        return True

    def _press_mode(self, ev, px, py):
        dbl = ev.type == Gdk.EventType._2BUTTON_PRESS
        if self.win.mode == "ruler":
            p = (max(0, min(self.doc.w, round(px))), max(0, min(self.doc.h, round(py))))
            self.measure = (p, p)
            self.op = {"type": "measure"}
        elif self.win.words:
            i = self.word_at(px, py, near=24)
            self.ocr_range = None if i is None else (i, i)
            if i is not None and dbl:            # double click takes the whole line
                same = [j for j, w in enumerate(self.win.words) if w.line == self.win.words[i].line]
                self.ocr_range = (same[0], same[-1])
            if i is not None:
                self.op = {"type": "words", "first": i, "line": dbl}
        self.queue_draw()

    def on_motion(self, _w, ev):
        self.mouse = (ev.x, ev.y)
        op = self.op
        px, py = self.to_img(ev.x, ev.y)
        shift = bool(ev.state & Gdk.ModifierType.SHIFT_MASK)
        snap = self.win.snap and not ev.state & Gdk.ModifierType.CONTROL_MASK
        self.guides = ([], [])
        self.win.update_status(px, py)
        if not op:
            self._update_cursor(ev.x, ev.y, px, py)
            self.queue_draw()
            return True
        t = op["type"]
        if t == "pan":
            x0, y0, ox, oy = op["start"]
            self.ox, self.oy = ox + ev.x - x0, oy + ev.y - y0
            self.fit_mode = False
            self.clamp()
        elif t == "move":
            sel = self.win.selected
            x, y, w, h = sel.bbox()
            if "grab" not in op:                 # where inside the object it was grabbed
                op["grab"] = (op["last"][0] - x, op["last"][1] - y)
            nx, ny = px - op["grab"][0], py - op["grab"][1]
            if snap:
                nx, ny = self.snap_box(nx, ny, w, h, sel)
            sel.move(nx - x, ny - y)
            if snap:
                self.show_guides(sel)
            op["changed"] = True
        elif t == "handle":
            sel = self.win.selected
            if snap:
                px, py = self.snap_point(px, py, sel)
            sel.set_handle(op["i"], px, py, shift, op["start"])
            if snap:
                self.show_guides(sel)
            op["changed"] = True
        elif t == "marquee" or t == "pixelate":
            x0, y0 = op["start"]
            x1, y1 = max(0, min(x0, px)), max(0, min(y0, py))
            x2, y2 = min(self.doc.w, max(x0, px)), min(self.doc.h, max(y0, py))
            self.marquee = (int(x1), int(y1), max(0, int(x2 - x1)), max(0, int(y2 - y1)))
        elif t == "stroke":
            if shift and len(op["pts"]) >= 1:          # Shift — прямая линия
                op["pts"] = [op["pts"][0], (px, py)]
            else:
                op["pts"].append((px, py))
                if op["tool"] == "brush":
                    self._arm_hold(ev.x, ev.y)
            self._render_stroke()
        elif t == "smart":
            self._drag_smart(px, py)
        elif t == "measure":
            self._measure_to(px, py, shift)
        elif t == "words":
            if not op["line"]:
                self.ocr_range = (op["first"], self.word_at(px, py))
        elif t == "shape":
            s = op["preview"]
            x0, y0 = op["start"]
            if snap:
                px, py = self.snap_point(px, py)
            if shift:
                if s.is_line:   # шаг 45°
                    a = round(math.atan2(py - y0, px - x0) / (math.pi / 4)) * (math.pi / 4)
                    d = math.hypot(px - x0, py - y0)
                    px, py = x0 + math.cos(a) * d, y0 + math.sin(a) * d
                else:           # квадрат / круг
                    d = max(abs(px - x0), abs(py - y0))
                    px, py = x0 + math.copysign(d, px - x0), y0 + math.copysign(d, py - y0)
            s.x2, s.y2 = px, py
            if snap:
                self.show_guides(s)
        self.queue_draw()
        return True

    def on_release(self, _w, ev):
        op, self.op = self.op, None
        self._disarm_hold()
        self.guides = ([], [])
        if not op:
            return True
        win, doc = self.win, self.doc
        t = op["type"]
        if t in ("move", "handle") and op["changed"]:
            win.commit()
        elif t == "marquee":
            if self.marquee and (self.marquee[2] < 2 or self.marquee[3] < 2):
                self.marquee = None
            win.update_actions()
        elif t == "stroke":
            win.commit()
        elif t == "smart":
            doc.objects.append(op["preview"])    # not selected: the brush keeps drawing
            win.commit()
        elif t == "measure":
            if self.measure and self.measure[0] == self.measure[1]:
                self.measure = None              # a plain click clears the measurement
        elif t == "words":
            win.copy_words(self.ocr_selection())
        elif t == "shape":
            s = op["preview"]
            if math.hypot(s.x2 - s.x1, s.y2 - s.y1) * self.scale > 3:
                doc.objects.append(s)
                win.select(s)
                win.commit()
        elif t == "pixelate":
            m, self.marquee = self.marquee, None
            if m and m[2] >= 2 and m[3] >= 2:
                win.pixelate(m)
        self.queue_draw()
        return True

    def _render_stroke(self):
        op = self.op
        win, doc = self.win, self.doc
        pts = op["pts"]
        # Only the end of the stroke changes with a new point, so repaint just that part.
        # A straight line (Shift) is replaced as a whole.
        w = win.brush_width(op["tool"])
        tail = pts if len(pts) <= 4 else pts[-4:]
        xs, ys = [q[0] for q in tail], [q[1] for q in tail]
        box = (min(xs), min(ys), max(xs), max(ys))
        old = op.get("box", box)
        pad = w / 2 + 2
        x1, y1 = math.floor(min(box[0], old[0]) - pad), math.floor(min(box[1], old[1]) - pad)
        x2, y2 = math.ceil(max(box[2], old[2]) + pad), math.ceil(max(box[3], old[3]) + pad)
        op["box"] = box
        if len(pts) == 2 and op.get("count", 0) > 2:     # Shift pressed in the middle of a stroke
            x1, y1, x2, y2 = 0, 0, doc.w, doc.h
        op["count"] = len(pts)
        x1, y1, x2, y2 = max(0, x1), max(0, y1), min(doc.w, x2), min(doc.h, y2)
        if x2 <= x1 or y2 <= y1:
            return
        cr = cairo.Context(doc.raster)
        cr.rectangle(x1, y1, x2 - x1, y2 - y1)
        cr.clip()
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_surface(op["base"], 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        tool = op["tool"]
        cr.set_line_width(w)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        r, g, b, _a = win.color
        if tool == "marker":
            cr.set_source_rgba(r, g, b, 0.4)
        elif tool == "eraser":
            if doc.bg:
                cr.set_source_rgb(*doc.bg)
            else:
                cr.set_operator(cairo.OPERATOR_CLEAR)
        else:
            cr.set_source_rgb(r, g, b)
        # сглаживание: кривая через середины отрезков
        cr.move_to(*pts[0])
        if len(pts) == 1:
            cr.line_to(pts[0][0] + 0.01, pts[0][1])
        elif len(pts) == 2:
            cr.line_to(*pts[1])
        else:
            for i in range(1, len(pts) - 1):
                mx, my = (pts[i][0] + pts[i + 1][0]) / 2, (pts[i][1] + pts[i + 1][1]) / 2
                x0, y0 = cr.get_current_point()
                cx, cy = pts[i]
                cr.curve_to(x0 + 2 / 3 * (cx - x0), y0 + 2 / 3 * (cy - y0),
                            mx + 2 / 3 * (cx - mx), my + 2 / 3 * (cy - my), mx, my)
            cr.line_to(*pts[-1])
        cr.stroke()
        if self._mips is not None and self._mips.levels[0] is doc.raster:
            self._mips.update(x1, y1, x2 - x1, y2 - y1)

    def _update_cursor(self, sx, sy, px, py):
        tool = self.win.tool
        name = "crosshair"
        if self.space:
            name = "grab"
        elif self.win.mode == "ocr":
            name = "text" if self.win.words and self.word_at(px, py, near=24) is not None else "default"
        elif self.win.mode == "ruler":
            name = "crosshair"
        elif tool in ("brush", "marker", "eraser"):
            name = "none"
        elif self.handle_at(sx, sy) is not None:
            name = "move" if isinstance(self.win.selected, Shape) and self.win.selected.is_line else "nwse-resize"
        elif tool in ("select", "line", "arrow", "rect", "ellipse", "text"):
            o = self.object_at(px, py)
            if o is not None and (tool == "select" or o is self.win.selected):
                name = "move"
            elif tool == "text":
                name = "text"
            elif tool == "select":
                m = self.marquee
                name = "move" if m and m[0] <= px <= m[0] + m[2] and m[1] <= py <= m[1] + m[3] else "default"
        elif tool == "picker":
            name = "copy"
        win = self.get_window()
        if win and getattr(self, "_cur", None) != name:
            self._cur = name
            win.set_cursor(Gdk.Cursor.new_from_name(self.get_display(), name))


# --------------------------------------------------------------- окно
TOOLS = [("select", "Select & Move (V)", "v"), ("brush", "Brush (B)\nDraw a shape and hold still: it becomes a clean one", "b"),
         ("marker", "Highlighter (H)", "h"), ("eraser", "Eraser (E)", "e"),
         ("fill", "Fill (G)", "g"), ("line", "Line (L)", "l"), ("arrow", "Arrow (A)", "a"),
         ("rect", "Rectangle (R)", "r"), ("ellipse", "Ellipse (O)", "o"), ("text", "Text (T)", "t"),
         ("pixelate", "Pixelate / Hide (P)", "p"), ("picker", "Color Picker (I)", "i")]

WINDOWS = []


class PaintWindow(Gtk.Window):
    def __init__(self, path=None, surface=None):
        super().__init__(title="Paint")
        WINDOWS.append(self)
        self.set_default_size(1240, 820)
        self.set_size_request(560, 360)
        self.set_icon_name("paint")
        self.get_style_context().add_class("paint")
        visual = self.get_screen().get_rgba_visual()
        if visual:
            self.set_visual(visual)
        self.set_app_paintable(True)

        self.tool = "brush"
        self.prev_tool = "brush"
        self.color = (1.0, 0.23, 0.19, 1.0)
        self.width = 6
        self.text_size = 32
        self.fill = False
        self.text_font = "Inter"
        self.text_bold = True
        self.text_italic = False
        self._inspector = None
        self.snap = False                  # smart guides
        self.mode = None                   # None, "ruler" or "ocr"
        self.words = None                  # recognised words, None while tesseract is running
        self._ocr_job = 0
        self.selected = None
        self.doc = Doc(1600, 1000)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.add(root)
        root.pack_start(self._build_toolbar(), False, False, 0)
        overlay = Gtk.Overlay()
        self.canvas = Canvas(self)
        overlay.add(self.canvas)
        self.status = Gtk.Label()
        self.status.get_style_context().add_class("status")
        self.status.set_halign(Gtk.Align.START)
        self.status.set_valign(Gtk.Align.END)
        self.status.set_margin_start(10)
        self.status.set_margin_bottom(10)
        overlay.add_overlay(self.status)
        overlay.set_overlay_pass_through(self.status, True)
        self.drop_hint = Gtk.Label(label="Drop images here")
        self.drop_hint.get_style_context().add_class("drop-hint")
        for m in ("top", "bottom", "start", "end"):
            getattr(self.drop_hint, f"set_margin_{m}")(24)
        self.drop_hint.set_no_show_all(True)
        overlay.add_overlay(self.drop_hint)
        overlay.set_overlay_pass_through(self.drop_hint, True)
        overlay.add_overlay(self._build_toast())
        root.pack_start(overlay, True, True, 0)

        # перетаскивание файлов / картинок из браузера
        targets = [Gtk.TargetEntry.new("text/uri-list", 0, 0),
                   Gtk.TargetEntry.new("image/png", 0, 1)]
        self.canvas.drag_dest_set(Gtk.DestDefaults.ALL, targets, Gdk.DragAction.COPY)
        self.canvas.connect("drag-data-received", self.on_drop)
        self.canvas.connect("drag-motion", lambda *_: self.drop_hint.show() or False)
        self.canvas.connect("drag-leave", lambda *_: self.drop_hint.hide())

        self.connect("key-press-event", self.on_key)
        self.connect("key-release-event", self.on_key_release)
        self.connect("delete-event", self.on_delete)
        self.connect("destroy", self.on_destroy)

        if path:
            self.open_path(path)
        elif surface is not None:
            self.load_surface(surface, None)
        self.set_tool("brush")
        self.update_title()
        self.update_actions()

    # ---------------------------------------------------------- интерфейс
    def _btn(self, icon, tip, cb, svg=False, toggle=False):
        b = Gtk.ToggleButton() if toggle else Gtk.Button()
        b.set_image(svg_image(icon) if svg else Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.MENU))
        b.set_tooltip_text(tip)
        b.set_relief(Gtk.ReliefStyle.NONE)
        b.set_can_focus(False)
        b.connect("toggled" if toggle else "clicked", lambda *_: cb())
        return b

    @staticmethod
    def _sep():
        s = Gtk.Box()
        s.get_style_context().add_class("sep")
        return s

    def _menubutton(self, image, tip, popover):
        mb = Gtk.MenuButton()
        mb.set_image(image)
        mb.set_tooltip_text(tip)
        mb.set_relief(Gtk.ReliefStyle.NONE)
        mb.set_can_focus(False)
        mb.set_popover(popover)
        return mb

    def _build_toolbar(self):
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        outer.get_style_context().add_class("toolbar")
        row = Gtk.Box(spacing=2)
        self.row2 = Gtk.Box()
        self.row2.set_no_show_all(True)
        outer.pack_start(row, False, False, 0)
        outer.pack_start(self.row2, False, False, 0)
        self.toolbar_row = row
        bar = Gtk.Box(spacing=2)          # левая группа
        self.left_box = bar
        row.pack_start(bar, False, False, 0)

        new_pop = self._build_new_popover()
        self.b_new = self._menubutton(Gtk.Image.new_from_icon_name("document-new-symbolic", Gtk.IconSize.MENU),
                                      "New (Ctrl+N)", new_pop)
        bar.pack_start(self.b_new, False, False, 0)
        bar.pack_start(self._btn("document-open-symbolic", "Open (Ctrl+O)", self.open_dialog), False, False, 0)
        bar.pack_start(self._btn("import", "Import Image onto Canvas (Ctrl+I)", self.import_dialog, svg=True), False, False, 0)
        bar.pack_start(self._btn("document-save-symbolic", "Save (Ctrl+S)", self.save), False, False, 0)
        save_pop = Gtk.Popover()
        box = self._popbox(save_pop)
        box.pack_start(self._item("Export Image…", self.save_as, "Ctrl+Shift+S"), False, False, 0)
        box.pack_start(self._item("Save as Project…", self.save_project_as, "Ctrl+Alt+S"), False, False, 0)
        box.show_all()
        bar.pack_start(self._menubutton(Gtk.Image.new_from_icon_name("document-save-as-symbolic", Gtk.IconSize.MENU),
                                        "Export / Save as project", save_pop), False, False, 0)
        bar.pack_start(self._sep(), False, False, 0)
        self.b_undo = self._btn("edit-undo-symbolic", "Undo (Ctrl+Z)", self.undo)
        self.b_redo = self._btn("edit-redo-symbolic", "Redo (Ctrl+Shift+Z)", self.redo)
        bar.pack_start(self.b_undo, False, False, 0)
        bar.pack_start(self.b_redo, False, False, 0)

        # инструменты — в центре
        center = Gtk.Box(spacing=6)
        tools = Gtk.Box(spacing=1)
        tools.get_style_context().add_class("tools")
        self.tool_buttons = {}
        group = None
        for name, tip, _key in TOOLS:
            b = Gtk.RadioButton.new_from_widget(group)
            group = group or b
            b.set_mode(False)
            b.set_image(svg_image(name))
            b.set_tooltip_text(tip)
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.set_can_focus(False)
            b.connect("toggled", lambda btn, n=name: btn.get_active() and self.set_tool(n, from_button=True))
            tools.pack_start(b, False, False, 0)
            self.tool_buttons[name] = b
        center.pack_start(tools, False, False, 0)

        self.color_area = Gtk.DrawingArea()
        self.color_area.set_size_request(20, 20)
        self.color_area.connect("draw", self._draw_color)
        self.b_color = self._menubutton(self.color_area, "Color", self._build_color_popover())
        center.pack_start(self.b_color, False, False, 0)

        self.width_area = Gtk.DrawingArea()
        self.width_area.set_size_request(44, 20)
        self.width_area.connect("draw", self._draw_width)
        self.b_width = self._menubutton(self.width_area, "Size  ( [ and ] )", self._build_width_popover())
        center.pack_start(self.b_width, False, False, 0)
        self.b_fill = self._btn("fillshape", "Filled shapes (F)", self.toggle_fill, svg=True, toggle=True)
        center.pack_start(self.b_fill, False, False, 0)
        self.b_font = Gtk.Button(label="Inter")
        self.b_font.get_style_context().add_class("font-btn")
        self.b_font.set_can_focus(False)
        self.b_font.set_tooltip_text("Font")
        self.b_font.get_child().set_ellipsize(Pango.EllipsizeMode.END)
        self.b_font.get_child().set_max_width_chars(11)
        self.b_font.connect("clicked", lambda b: self.font_popover(b, self.cur_font(), self.set_font))
        self.b_bold = Gtk.ToggleButton()
        self.b_italic = Gtk.ToggleButton()
        for b, mk, tip in ((self.b_bold, "<b>B</b>", "Bold"), (self.b_italic, "<i>I</i>", "Italic")):
            lbl = Gtk.Label()
            lbl.set_markup(mk)
            lbl.show()
            b.add(lbl)
            b.set_tooltip_text(tip)
            b.set_can_focus(False)
            b.set_relief(Gtk.ReliefStyle.NONE)
        self.b_bold.set_active(True)
        self.b_bold.connect("toggled", lambda b: self.set_text_style(bold=b.get_active()))
        self.b_italic.connect("toggled", lambda b: self.set_text_style(italic=b.get_active()))
        self.text_controls = (self.b_font, self.b_bold, self.b_italic)
        for w in self.text_controls:
            w.set_no_show_all(True)
            center.pack_start(w, False, False, 0)
        self.center_box = center
        row.set_center_widget(center)
        self.layout_mode = "wide"

        right = []
        self.b_ocr = self._btn("scan", "Copy Text from Image (C)",
                               lambda: self.toggle_mode("ocr", self.b_ocr), svg=True, toggle=True)
        self.b_ruler = self._btn("ruler", "Ruler (M): hover for gaps, drag to measure",
                                 lambda: self.toggle_mode("ruler", self.b_ruler), svg=True, toggle=True)
        self.b_snap = self._btn("magnet", "Smart Guides (S): objects snap to each other, hold Ctrl to move freely",
                                self.toggle_snap, svg=True, toggle=True)
        right += [self.b_ocr, self.b_ruler, self.b_snap, self._sep()]
        self.b_image = self._menubutton(svg_image("image"), "Image: crop, resize, rotate", self._build_image_popover())
        right.append(self.b_image)
        right.append(self._sep())
        self.zoom_out_btn = self._btn("zoom-out-symbolic", "Zoom Out (−)", lambda: self.canvas.zoom_to(self.canvas.scale / 1.25))
        right.append(self.zoom_out_btn)
        self.b_zoom = Gtk.Button(label="100%")
        self.b_zoom.get_style_context().add_class("zoom-label")
        self.b_zoom.set_relief(Gtk.ReliefStyle.NONE)
        self.b_zoom.set_can_focus(False)
        self.b_zoom.set_tooltip_text("Fit (0) / Actual size (1)")
        self.b_zoom.connect("clicked", lambda *_: self.canvas.zoom_to(1.0) if self.canvas.fit_mode and abs(self.canvas.scale - 1) > 1e-3 else self.canvas.fit())
        right.append(self.b_zoom)
        self.zoom_in_btn = self._btn("zoom-in-symbolic", "Zoom In (+)", lambda: self.canvas.zoom_to(self.canvas.scale * 1.25))
        right.append(self.zoom_in_btn)
        right.append(self._sep())
        right.append(self._btn("edit-copy-symbolic", "Copy image (Ctrl+C)", self.copy))
        if os.access(TAILDROP, os.X_OK):   # необязательный внешний скрипт
            right.append(self._btn("smartphone-symbolic", "Send to Phone", self.send_phone))
        rbox = Gtk.Box(spacing=2)          # правая группа
        for w in right:
            rbox.pack_start(w, False, False, 0)
        self.right_box = rbox
        row.pack_end(rbox, False, False, 0)
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.EXTERNAL, Gtk.PolicyType.NEVER)
        sw.set_propagate_natural_height(True)
        sw.add(outer)
        sw.get_child().set_shadow_type(Gtk.ShadowType.NONE)
        sw.connect("size-allocate", self._on_toolbar_alloc)
        return sw

    def _on_toolbar_alloc(self, _w, alloc):
        """Широко — инструменты по центру в одну строку; поуже — без кнопок ±зума;
        узко — инструменты на второй строке. Панель лежит в ScrolledWindow без
        прокрутки, поэтому не задаёт окну минимальную ширину и никогда не «распирает» его."""
        W = alloc.width - 16
        lw = self.left_box.get_preferred_width()[1]
        cw = self.center_box.get_preferred_width()[1]
        zoom_w = sum(b.get_preferred_width()[1] + 2 for b in (self.zoom_out_btn, self.zoom_in_btn))
        rw = self.right_box.get_preferred_width()[1]
        if not self.zoom_out_btn.get_visible():
            rw += zoom_w
        if W >= cw + 2 * max(lw, rw) + 24:
            mode, compact = "wide", False
        elif W >= cw + 2 * max(lw, rw - zoom_w) + 24:
            mode, compact = "wide", True
        else:
            mode, compact = "narrow", W < lw + rw + 40
        if mode != self.layout_mode or self.zoom_out_btn.get_visible() == compact:
            self.layout_mode_next = (mode, compact)
            GLib.idle_add(self._relayout)

    def _relayout(self):
        mode, compact = self.layout_mode_next
        for b in (self.zoom_out_btn, self.zoom_in_btn):
            b.set_visible(not compact)
        if mode != self.layout_mode:
            self.layout_mode = mode
            self._apply_layout()
        return False

    def _apply_layout(self):
        c = self.center_box
        parent = c.get_parent()
        if parent is not None:
            if parent is self.toolbar_row:
                self.toolbar_row.set_center_widget(None)
            else:
                parent.remove(c)
        if self.layout_mode == "wide":
            self.toolbar_row.set_center_widget(c)
            self.row2.hide()
        else:
            self.row2.set_center_widget(c)
            self.row2.show()
        c.show_all()
        self.queue_resize()
        return False

    def _item(self, label, cb, accel=""):
        b = Gtk.Button()
        box = Gtk.Box(spacing=24)
        box.pack_start(Gtk.Label(label=label, xalign=0), True, True, 0)
        if accel:
            a = Gtk.Label(label=accel)
            a.get_style_context().add_class("key")
            box.pack_end(a, False, False, 0)
        b.add(box)
        b.get_style_context().add_class("item")
        b.connect("clicked", lambda *_: (b.get_ancestor(Gtk.Popover).popdown(), cb()))
        return b

    def _popbox(self, pop, spacing=2, margin=8):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)
        for m in ("top", "bottom", "start", "end"):
            getattr(box, f"set_margin_{m}")(margin)
        pop.add(box)
        return box

    def _build_new_popover(self):
        pop = Gtk.Popover()
        box = self._popbox(pop)
        h = Gtk.Label(label="New Image", xalign=0)
        h.get_style_context().add_class("heading")
        h.set_margin_start(10); h.set_margin_bottom(4)
        box.pack_start(h, False, False, 0)
        self.new_transparent = Gtk.CheckButton(label="Transparent background")
        self.new_transparent.set_margin_start(8)
        box.pack_start(self._item("From Clipboard", self.new_from_clipboard, "Ctrl+Alt+V"), False, False, 0)
        box.pack_start(self._item("Screenshot of Area…", self.new_from_screenshot), False, False, 0)
        for label, w, h_ in [("1920 × 1080  (Full HD)", 1920, 1080), ("1280 × 720", 1280, 720),
                             ("1080 × 1080  (Square)", 1080, 1080), ("1080 × 1920  (Story)", 1080, 1920),
                             ("A4  2480 × 3508", 2480, 3508), ("Custom…", 0, 0)]:
            box.pack_start(self._item(label, lambda w=w, h_=h_: self.new_doc(w, h_)), False, False, 0)
        box.pack_start(self.new_transparent, False, False, 4)
        box.show_all()
        return pop

    def _build_image_popover(self):
        pop = Gtk.Popover()
        box = self._popbox(pop)
        self.item_crop = self._item("Crop to Selection", self.crop, "Ctrl+Shift+X")
        for w in [self.item_crop,
                  self._item("Trim Borders", self.trim),
                  self._item("Resize Image…", self.resize_dialog, "Ctrl+R"),
                  self._item("Canvas Size…", self.canvas_dialog),
                  self._item("Rotate Left", lambda: self.transform("rotl")),
                  self._item("Rotate Right", lambda: self.transform("rotr")),
                  self._item("Flip Horizontal", lambda: self.transform("fliph")),
                  self._item("Flip Vertical", lambda: self.transform("flipv")),
                  self._item("Merge Objects into Image", lambda: self.bake_all(), "Ctrl+M")]:
            box.pack_start(w, False, False, 0)
        box.show_all()
        return pop

    def _build_color_popover(self):
        pop = Gtk.Popover()
        box = self._popbox(pop, spacing=8, margin=12)
        grid = Gtk.Grid(row_spacing=6, column_spacing=6)
        for i, hx in enumerate(SWATCHES):
            b = Gtk.Button()
            b.get_style_context().add_class("swatch")
            prov = Gtk.CssProvider()
            prov.load_from_data(f"button {{ background-color: {hx}; }}".encode())
            b.get_style_context().add_provider(prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
            b.set_tooltip_text(hx)
            b.connect("clicked", lambda *_, hx=hx: (pop.popdown(), self.set_color((*hex_rgb(hx), 1.0))))
            grid.attach(b, i % 7, i // 7, 1, 1)
        box.pack_start(grid, False, False, 0)
        more = Gtk.Button(label="Custom Color…")
        more.get_style_context().add_class("plain")
        more.connect("clicked", lambda *_: (pop.popdown(), self.custom_color()))
        box.pack_start(more, False, False, 0)
        box.show_all()
        return pop

    def _build_width_popover(self):
        pop = Gtk.Popover()
        box = self._popbox(pop, spacing=8, margin=12)
        self.width_label = Gtk.Label(xalign=0)
        self.width_label.get_style_context().add_class("key")
        box.pack_start(self.width_label, False, False, 0)
        self.width_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 1, 120, 1)
        self.width_scale.set_size_request(220, -1)
        self.width_scale.set_digits(0)
        self.width_scale.set_value_pos(Gtk.PositionType.RIGHT)
        self.width_scale.connect("value-changed", lambda s: self.set_width(int(s.get_value()), from_scale=True))
        box.pack_start(self.width_scale, False, False, 0)
        quick = Gtk.Box(spacing=4, homogeneous=True)
        self.quick_box = quick
        box.pack_start(quick, False, False, 0)
        pop.connect("show", lambda *_: self._refresh_width_popover())
        box.show_all()
        return pop

    def _refresh_width_popover(self):
        is_text = self.size_target() == "text"
        self.width_label.set_text("Font size" if is_text else "Line width")
        for c in self.quick_box.get_children():
            self.quick_box.remove(c)
        for v in ((16, 24, 32, 48, 72) if is_text else (2, 4, 8, 16, 32)):
            b = Gtk.Button(label=str(v))
            b.get_style_context().add_class("plain")
            b.connect("clicked", lambda *_, v=v: self.set_width(v))
            self.quick_box.pack_start(b, True, True, 0)
        self.quick_box.show_all()
        self._syncing = True
        self.width_scale.set_value(self.cur_size())
        self._syncing = False

    def _build_toast(self):
        self.toast = Gtk.Revealer()
        self.toast.set_transition_type(Gtk.RevealerTransitionType.SLIDE_UP)
        self.toast.set_halign(Gtk.Align.CENTER)
        self.toast.set_valign(Gtk.Align.END)
        self.toast.set_margin_bottom(18)
        self.toast_label = Gtk.Label()
        self.toast_label.get_style_context().add_class("toast")
        self.toast_label.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        self.toast_label.set_max_width_chars(70)
        self.toast.add(self.toast_label)
        self._toast_timer = 0
        return self.toast

    def notify(self, text):
        self.toast_label.set_text(text)
        self.toast.set_reveal_child(True)
        if self._toast_timer:
            GLib.source_remove(self._toast_timer)
        self._toast_timer = GLib.timeout_add(2400, self._hide_toast)

    def _hide_toast(self):
        self.toast.set_reveal_child(False)
        self._toast_timer = 0
        return False

    def _draw_color(self, w, cr):
        a = w.get_allocation()
        cr.arc(a.width / 2, a.height / 2, 8, 0, 2 * math.pi)
        cr.set_source_rgb(*self.color[:3])
        cr.fill_preserve()
        cr.set_source_rgba(1, 1, 1, 0.5)
        cr.set_line_width(1.5)
        cr.stroke()

    def _draw_width(self, w, cr):
        a = w.get_allocation()
        v = self.cur_size()
        if self.size_target() == "text":
            cr.set_source_rgb(0.95, 0.95, 0.97)
            lay = PangoCairo.create_layout(cr)
            lay.set_font_description(Pango.FontDescription.from_string("Inter Semi-Bold 9"))
            lay.set_text(f"Aa {v}", -1)
            _i, log = lay.get_pixel_extents()
            cr.move_to((a.width - log.width) / 2, (a.height - log.height) / 2)
            PangoCairo.show_layout(cr, lay)
            return
        r = max(1, min(v, 16) / 2)
        cr.arc(10, a.height / 2, r, 0, 2 * math.pi)
        cr.set_source_rgb(0.95, 0.95, 0.97)
        cr.fill()
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(Pango.FontDescription.from_string("Inter 9"))
        lay.set_text(str(v), -1)
        _i, log = lay.get_pixel_extents()
        cr.move_to(22, (a.height - log.height) / 2)
        PangoCairo.show_layout(cr, lay)

    # ---------------------------------------------------------- modes
    def toggle_snap(self):
        self.snap = self.b_snap.get_active()

    def toggle_mode(self, mode, button):
        if button.get_active():
            self.set_mode(mode)
        elif self.mode == mode:
            self.set_mode(None)

    def set_mode(self, mode):
        if mode == self.mode:
            return
        region = self.canvas.marquee
        self.mode, self.words = mode, None
        self._ocr_job += 1                       # results of an older run are ignored
        self.canvas.measure = self.canvas.ocr_range = self.canvas.op = None
        self.canvas._cur = None
        self.b_ocr.set_active(mode == "ocr")
        self.b_ruler.set_active(mode == "ruler")
        if mode:
            self.select(None)
            self.canvas.marquee = None
        if mode == "ocr":
            self._start_ocr(region)
        self.canvas.queue_draw()

    def _start_ocr(self, region):
        job = self._ocr_job
        x, y, w, h = region or (0, 0, self.doc.w, self.doc.h)
        image = to_pil(self.doc.flatten((x, y, w, h)))

        def work():
            try:
                result = ocr.recognize(image, x, y)
            except Exception as e:  # noqa: BLE001
                result = e
            GLib.idle_add(done, result)

        def done(result):
            if job != self._ocr_job:
                return False
            if isinstance(result, Exception):
                self.set_mode(None)
                if isinstance(result, ocr.Unavailable):
                    self._ocr_help()
                else:
                    self.notify(f"Couldn't read text: {result}")
            elif not result:
                self.set_mode(None)
                self.notify("No text found")
            else:
                self.words = result
                self.canvas.queue_draw()
            return False
        threading.Thread(target=work, daemon=True).start()

    def _ocr_help(self):
        dlg = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.INFO,
                                text="Text recognition needs tesseract")
        dlg.format_secondary_text(f"Install it in a terminal, then try again:\n\n{ocr.INSTALL}")
        dlg.add_button("Close", Gtk.ResponseType.CLOSE)
        dlg.add_button("Copy Command", Gtk.ResponseType.ACCEPT)
        if dlg.run() == Gtk.ResponseType.ACCEPT:
            self._copy_text(ocr.INSTALL)
        dlg.destroy()

    def _copy_text(self, text):
        cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        cb.set_text(text, -1)
        cb.store()

    def copy_words(self, words):
        if words:
            text = ocr.text_of(words)
            self._copy_text(text)
            self.notify("Copied: " + " ".join(text.split()))

    def copy_all_words(self):
        if self.words:
            self.canvas.ocr_range = (0, len(self.words) - 1)
            self.copy_words(self.words)
            self.canvas.queue_draw()

    # ---------------------------------------------------------- состояние
    def set_tool(self, name, from_button=False):
        self.set_mode(None)
        if name != "picker":
            self.prev_tool = name
        self.tool = name
        if not from_button:
            self.tool_buttons[name].set_active(True)
        if name not in ("select",):
            self.canvas.marquee = None
        if name in ("brush", "marker", "eraser", "fill", "pixelate", "picker"):
            self.select(None)
        self.b_fill.set_sensitive(name in ("rect", "ellipse", "select"))
        self.width_area.queue_draw()
        self.canvas.queue_draw()
        self.update_actions()
        self._update_text_controls()

    def size_target(self):
        sel = self.selected
        if isinstance(sel, Text) or (sel is None and self.tool == "text"):
            return "text"
        return "line"

    def cur_size(self):
        if self.size_target() == "text":
            return int(self.selected.size if isinstance(self.selected, Text) else self.text_size)
        if isinstance(self.selected, Shape):
            return int(self.selected.width)
        return int(self.width)

    def brush_width(self, tool):
        return self.width * (3 if tool == "marker" else 1) * (2 if tool == "eraser" else 1)

    def set_width(self, v, from_scale=False):
        if from_scale and getattr(self, "_syncing", False):
            return
        v = max(1, min(int(v), 400))
        sel = self.selected
        if self.size_target() == "text":
            self.text_size = v
            if isinstance(sel, Text):
                sel.size = v
                self.commit()
        else:
            self.width = v
            if isinstance(sel, Shape):
                sel.width = v
                self.commit()
        if not from_scale and hasattr(self, "width_scale"):
            self._syncing = True
            self.width_scale.set_value(v)
            self._syncing = False
        self.width_area.queue_draw()
        self.canvas.queue_draw()

    def set_color(self, c):
        self.color = c
        self.color_area.queue_draw()
        sel = self.selected
        if isinstance(sel, (Shape, Text)):
            sel.color = c
            self.commit()

    def toggle_fill(self):
        self.fill = self.b_fill.get_active()
        if isinstance(self.selected, Shape) and not self.selected.is_line and self.selected.fill != self.fill:
            self.selected.fill = self.fill
            self.commit()

    def custom_color(self):
        dlg = Gtk.ColorChooserDialog(title="Color", transient_for=self)
        rgba = Gdk.RGBA()
        rgba.red, rgba.green, rgba.blue, rgba.alpha = self.color
        dlg.set_rgba(rgba)
        if dlg.run() == Gtk.ResponseType.OK:
            c = dlg.get_rgba()
            self.set_color((c.red, c.green, c.blue, c.alpha))
        dlg.destroy()

    def select(self, o):
        self.selected = o
        if isinstance(o, Shape):
            self.color = o.color
            self.width = int(o.width)
            if not o.is_line:
                self.fill = o.fill
                self._set_fill_button(o.fill)
        elif isinstance(o, Text):
            self.color = o.color
            self.text_size = int(o.size)
            self.text_font, self.text_bold, self.text_italic = o.font, o.bold, o.italic
        if o is not None:
            self.canvas.marquee = None
        self.color_area.queue_draw()
        self.width_area.queue_draw()
        self.canvas.queue_draw()
        self.update_actions()
        self._update_text_controls()

    # ---------------------------------------------------------- шрифт
    def cur_font(self):
        return self.selected.font if isinstance(self.selected, Text) else self.text_font

    def _update_text_controls(self):
        if not hasattr(self, "text_controls"):
            return
        show = self.size_target() == "text"
        self._syncing_text = True
        self.b_font.set_label(self.cur_font())
        self.b_bold.set_active(self.text_bold)
        self.b_italic.set_active(self.text_italic)
        self._syncing_text = False
        for w in self.text_controls:
            if w.get_visible() != show:
                w.set_visible(show)
                if show:
                    w.show_all()

    def set_font(self, fam):
        self.text_font = fam
        self.b_font.set_label(fam)
        if isinstance(self.selected, Text):
            self.selected.font = fam
            self.commit()

    def set_text_style(self, bold=None, italic=None):
        if getattr(self, "_syncing_text", False):
            return
        if bold is not None:
            self.text_bold = bold
        if italic is not None:
            self.text_italic = italic
        t = self.selected
        if isinstance(t, Text):
            t.bold, t.italic = self.text_bold, self.text_italic
            self.commit()

    def font_popover(self, relative_to, current, on_pick):
        """Список шрифтов системы с поиском; каждый шрифт показан им самим."""
        if getattr(self, "_font_pop", None) is None:
            pop = Gtk.Popover()
            box = self._popbox(pop, spacing=8, margin=10)
            search = Gtk.SearchEntry()
            search.set_placeholder_text("Search fonts")
            box.pack_start(search, False, False, 0)
            sw = Gtk.ScrolledWindow()
            sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            sw.set_size_request(280, 340)
            lb = Gtk.ListBox()
            lb.get_style_context().add_class("fontlist")
            fams = sorted({f.get_name() for f in PangoCairo.FontMap.get_default().list_families()},
                          key=str.lower)
            for fam in fams:
                row = Gtk.ListBoxRow()
                row.set_size_request(-1, 30)          # высота фиксирована — шрифт подгружается лениво
                lbl = Gtk.Label(label=fam, xalign=0)
                lbl.set_ellipsize(Pango.EllipsizeMode.END)
                lbl.set_margin_start(6)
                lbl.set_tooltip_text(fam)
                row.add(lbl)
                row.fam, row.lbl, row.styled = fam, lbl, False
                lb.add(row)
            query = [""]
            lb.set_filter_func(lambda row: query[0] in row.fam.lower())

            def style_visible(*_):
                """Рисуем шрифтом только строки, которые видно (загрузка всех — секунды)."""
                adj = sw.get_vadjustment()
                top, bottom = adj.get_value() - 60, adj.get_value() + adj.get_page_size() + 60
                for r in lb.get_children():
                    if r.styled or not r.get_child_visible():
                        continue
                    a = r.get_allocation()
                    if a.y + a.height >= top and a.y <= bottom and a.height > 1:
                        esc = GLib.markup_escape_text(r.fam)
                        r.lbl.set_markup(f'<span font_family="{esc}" size="large">{esc}</span>')
                        r.styled = True
                return False
            self._font_style_visible = style_visible
            sw.get_vadjustment().connect("value-changed", style_visible)

            def on_search(e):
                query[0] = e.get_text().strip().lower()
                lb.invalidate_filter()
                GLib.timeout_add(80, style_visible)
            search.connect("search-changed", on_search)

            def on_activate(_lb, row):
                pop.popdown()
                if self._font_cb:
                    self._font_cb(row.fam)
            lb.connect("row-activated", on_activate)

            def on_enter(_e):
                for row in lb.get_children():
                    if query[0] in row.fam.lower():
                        on_activate(lb, row)
                        return
            search.connect("activate", on_enter)
            sw.add(lb)
            box.pack_start(sw, True, True, 0)
            box.show_all()
            self._font_pop, self._font_lb, self._font_search, self._font_sw = pop, lb, search, sw
        pop, lb = self._font_pop, self._font_lb
        self._font_cb = on_pick
        pop.set_relative_to(relative_to)
        self._font_search.set_text("")
        target = None
        for row in lb.get_children():
            if row.fam.lower() == (current or "").lower():
                target = row
        lb.unselect_all()
        if target:
            lb.select_row(target)

            def scroll():
                a = target.get_allocation()
                adj = self._font_sw.get_vadjustment()
                adj.set_value(max(0, a.y - adj.get_page_size() / 2 + a.height / 2))
                self._font_style_visible()
                return False
            GLib.timeout_add(120, scroll)
        GLib.timeout_add(150, self._font_style_visible)
        pop.popup()
        self._font_search.grab_focus()

    # ---------------------------------------------------------- свойства объекта
    def open_inspector(self, o):
        """Панель свойств объекта (двойной клик курсором): размер, цвет, шрифт…"""
        if self._inspector is not None:
            self._inspector.popdown()
        pop = Gtk.Popover()
        pop.set_relative_to(self.canvas)
        x, y, w, h = o.bbox()
        (sx, sy), (ex, ey) = self.canvas.to_scr(x, y), self.canvas.to_scr(x + w, y + h)
        cw, ch = self.canvas.size()
        x1, x2 = max(0, min(sx, ex)), min(cw, max(sx, ex))
        y1, y2 = max(0, min(sy, ey)), min(ch, max(sy, ey))
        rect = Gdk.Rectangle()
        rect.x, rect.y = int(x1), int(y1)
        rect.width, rect.height = max(1, int(x2 - x1)), max(1, int(y2 - y1))
        pop.set_pointing_to(rect)
        pop.set_position(Gtk.PositionType.RIGHT)
        box = self._popbox(pop, spacing=10, margin=12)
        box.set_size_request(290, -1)
        changed = [False]

        def touch():
            changed[0] = True
            self.canvas.queue_draw()

        kind = ("Text" if isinstance(o, Text) else "Image" if isinstance(o, Picture) else
                {"rect": "Rectangle", "ellipse": "Ellipse", "line": "Line", "arrow": "Arrow"}[o.kind])
        head = Gtk.Box(spacing=2)
        t = Gtk.Label(label=kind, xalign=0)
        t.get_style_context().add_class("heading")
        head.pack_start(t, True, True, 0)

        def hbtn(icon, tip, cb):
            b = Gtk.Button()
            b.set_image(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.MENU))
            b.set_tooltip_text(tip)
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.get_style_context().add_class("item")
            b.connect("clicked", lambda *_: cb())
            head.pack_start(b, False, False, 0)
        hbtn("go-top-symbolic", "Bring to Front", lambda: self._reorder(o, len(self.doc.objects)))
        hbtn("go-bottom-symbolic", "Send to Back", lambda: self._reorder(o, 0))
        hbtn("edit-copy-symbolic", "Duplicate", lambda: (pop.popdown(), self.duplicate()))
        hbtn("user-trash-symbolic", "Delete", lambda: (pop.popdown(), self.delete_selected()))
        box.pack_start(head, False, False, 0)

        def row(label, widget):
            r = Gtk.Box(spacing=10)
            lab = Gtk.Label(label=label, xalign=0)
            lab.get_style_context().add_class("key")
            lab.set_size_request(58, -1)
            r.pack_start(lab, False, False, 0)
            r.pack_start(widget, True, True, 0)
            box.pack_start(r, False, False, 0)

        def scale(lo, hi, val, cb):
            sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, 1)
            sc.set_value(val)
            sc.set_digits(0)
            sc.set_value_pos(Gtk.PositionType.RIGHT)
            sc.set_hexpand(True)
            sc.connect("value-changed", lambda w: (cb(w.get_value()), touch()))
            return sc

        if isinstance(o, Text):
            tv = Gtk.TextView()
            tv.get_style_context().add_class("texteditor")
            tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
            tv.set_size_request(-1, 54)
            tv.get_buffer().set_text(o.text)

            def on_text(buf):
                o.text = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)
                touch()
            tv.get_buffer().connect("changed", on_text)
            box.pack_start(tv, False, False, 0)
            fr = Gtk.Box(spacing=4)
            fb = Gtk.Button(label=o.font)
            fb.get_style_context().add_class("plain")
            fb.get_child().set_ellipsize(Pango.EllipsizeMode.END)
            fb.get_child().set_max_width_chars(14)

            def picked(fam):
                o.font = fam
                self.text_font = fam
                fb.set_label(fam)
                touch()
            fb.connect("clicked", lambda b: self.font_popover(b, o.font, picked))
            fr.pack_start(fb, True, True, 0)
            for attr, mk in (("bold", "<b>B</b>"), ("italic", "<i>I</i>")):
                tb = Gtk.ToggleButton()
                lbl = Gtk.Label()
                lbl.set_markup(mk)
                tb.add(lbl)
                tb.get_style_context().add_class("plain")
                tb.set_active(getattr(o, attr))
                tb.connect("toggled", lambda b, a=attr: (setattr(o, a, b.get_active()), touch()))
                fr.pack_start(tb, False, False, 0)
            row("Font", fr)
            row("Size", scale(6, 300, o.size, lambda v: setattr(o, "size", int(v))))
        elif isinstance(o, Shape):
            row("Width", scale(1, 80, o.width, lambda v: setattr(o, "width", int(v))))
            sw = Gtk.Switch()
            sw.set_halign(Gtk.Align.START)
            if o.is_line:
                sw.set_active(o.kind == "arrow")
                sw.connect("notify::active", lambda w, _p: (setattr(o, "kind", "arrow" if w.get_active() else "line"), touch()))
                row("Arrow", sw)
            else:
                sw.set_active(o.fill)
                sw.connect("notify::active", lambda w, _p: (setattr(o, "fill", w.get_active()), touch()))
                row("Filled", sw)
        else:
            iw, ih = o.surface.get_width(), o.surface.get_height()
            spw = Gtk.SpinButton.new_with_range(2, 20000, 1)
            sph = Gtk.SpinButton.new_with_range(2, 20000, 1)
            spw.set_value(round(o.w)); sph.set_value(round(o.h))
            lock = Gtk.ToggleButton(label="🔗")
            lock.set_tooltip_text("Keep proportions")
            lock.get_style_context().add_class("plain")
            lock.set_active(True)
            busy = [False]

            def on_w(_s):
                if busy[0]:
                    return
                busy[0] = True
                o.w = spw.get_value()
                if lock.get_active():
                    o.h = o.w * ih / iw
                    sph.set_value(round(o.h))
                busy[0] = False
                touch()

            def on_h(_s):
                if busy[0]:
                    return
                busy[0] = True
                o.h = sph.get_value()
                if lock.get_active():
                    o.w = o.h * iw / ih
                    spw.set_value(round(o.w))
                busy[0] = False
                touch()
            spw.connect("value-changed", on_w)
            sph.connect("value-changed", on_h)
            sz = Gtk.Box(spacing=4)
            sz.pack_start(spw, True, True, 0)
            sz.pack_start(Gtk.Label(label="×"), False, False, 0)
            sz.pack_start(sph, True, True, 0)
            sz.pack_start(lock, False, False, 0)
            row("Size", sz)
            acts = Gtk.Box(spacing=6, homogeneous=True)

            def original():
                busy[0] = True
                o.w, o.h = iw, ih
                spw.set_value(iw); sph.set_value(ih)
                busy[0] = False
                touch()

            def flip():
                o.flip = not getattr(o, "flip", False)
                touch()
            for label, cb in (("Original Size", original), ("Flip", flip)):
                b = Gtk.Button(label=label)
                b.get_style_context().add_class("plain")
                b.connect("clicked", lambda *_, cb=cb: cb())
                acts.pack_start(b, True, True, 0)
            row("", acts)

        if not isinstance(o, Picture):
            grid = Gtk.Grid(row_spacing=5, column_spacing=5)
            for i, hx in enumerate(SWATCHES):
                b = Gtk.Button()
                b.get_style_context().add_class("swatch")
                b.get_style_context().add_class("small")
                prov = Gtk.CssProvider()
                prov.load_from_data(f"button {{ background-color: {hx}; }}".encode())
                b.get_style_context().add_provider(prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
                b.set_tooltip_text(hx)
                b.connect("clicked", lambda *_, hx=hx: (setattr(o, "color", (*hex_rgb(hx), 1.0)), touch()))
                grid.attach(b, i % 7, i // 7, 1, 1)

            def custom():
                pop.popdown()
                dlg = Gtk.ColorChooserDialog(title="Color", transient_for=self)
                rgba = Gdk.RGBA()
                rgba.red, rgba.green, rgba.blue, rgba.alpha = o.color
                dlg.set_rgba(rgba)
                if dlg.run() == Gtk.ResponseType.OK:
                    c = dlg.get_rgba()
                    o.color = (c.red, c.green, c.blue, c.alpha)
                    self.select(o)
                    self.commit()
                dlg.destroy()
            more = Gtk.Button()
            more.set_image(Gtk.Image.new_from_icon_name("list-add-symbolic", Gtk.IconSize.MENU))
            more.set_tooltip_text("Custom color…")
            more.get_style_context().add_class("swatch")
            more.get_style_context().add_class("small")
            more.connect("clicked", lambda *_: custom())
            grid.attach(more, len(SWATCHES) % 7, len(SWATCHES) // 7, 1, 1)
            row("Color", grid)
        row("Opacity", scale(5, 100, round(o.opacity * 100), lambda v: setattr(o, "opacity", v / 100)))

        def closed(*_):
            if self._inspector is pop:
                self._inspector = None
            if changed[0]:
                self.commit()
            if o in self.doc.objects:
                self.select(o)
            GLib.idle_add(pop.destroy)
        pop.connect("closed", closed)
        box.show_all()
        self._inspector = pop
        pop.popup()

    def _set_fill_button(self, v):
        if self.b_fill.get_active() != v:
            self.b_fill.set_active(v)

    def commit(self):
        self.set_mode(None)
        self.doc.push()
        self.canvas.queue_draw()
        self.update_title()
        self.update_actions()

    def update_actions(self):
        if not hasattr(self, "b_undo"):
            return
        self.b_undo.set_sensitive(self.doc.hpos > 0)
        self.b_redo.set_sensitive(self.doc.hpos < len(self.doc.history) - 1)
        self.item_crop.set_sensitive(bool(self.canvas.marquee) if hasattr(self, "canvas") else False)

    def update_title(self):
        name = os.path.basename(self.doc.path) if self.doc.path else "Untitled"
        self.set_title(f"{'• ' if self.doc.dirty else ''}{name} — Paint")
        self.update_status()

    def update_status(self, px=None, py=None):
        if not hasattr(self, "status"):
            return
        c = self.canvas
        parts = [f"{self.doc.w} × {self.doc.h}"]
        if px is not None and 0 <= px < self.doc.w and 0 <= py < self.doc.h:
            parts.append(f"{int(px)}, {int(py)}")
        if c.marquee:
            parts.append(f"selection {c.marquee[2]} × {c.marquee[3]}")
        self.status.set_text("   ".join(parts))
        label = f"{round(c.scale * 100)}%"
        if label != self.b_zoom.get_label():
            # не менять размеры виджетов прямо во время раскладки окна — только после неё
            GLib.idle_add(self._set_zoom_label, label)

    def _set_zoom_label(self, label):
        self.b_zoom.set_label(label)
        self.b_zoom.queue_resize()
        return False

    # ---------------------------------------------------------- файлы
    def load_surface(self, s, path):
        doc = Doc(s.get_width(), s.get_height(), bg=None)
        cr = cairo.Context(doc.raster)
        cr.set_source_surface(s, 0, 0)
        cr.paint()
        doc.history = []
        doc.hpos = -1
        doc.push()
        doc.saved_pos = 0 if path else -1   # из буфера/скриншота — ещё не сохранено
        doc.path = path
        self._adopt(doc)

    def load_project(self, data, path):
        doc = Doc(1, 1)
        doc.raster, doc.objects, doc.bg = data
        doc.history, doc.hpos = [], -1
        doc.push()
        doc.path = path
        self._adopt(doc)

    def _adopt(self, doc):
        doc.blank = False
        self.set_mode(None)
        self.doc = doc
        self.selected = None
        self.canvas.marquee = None
        self.canvas.fit()
        self.update_title()
        self.update_actions()

    def open_path(self, path):
        path = os.path.abspath(path)
        try:
            if project.is_project(path):
                self.load_project(project.read(path, OBJ_CLASSES), path)
                return True
            try:
                kept = project.recall(path, OBJ_CLASSES)
            except Exception as e:  # noqa: BLE001
                print(f"paint: ignoring the saved copy of {path}: {e}", file=sys.stderr)
                kept = None
            if kept:
                self.load_project(kept, path)
                self.notify("Objects are editable again")
                return True
            s = load_surface(path)
        except Exception as e:  # noqa: BLE001
            self.notify(f"Can't open {os.path.basename(path)}: {e}")
            return False
        self.load_surface(s, path)
        return True

    def open_in_window(self, path):
        """Открыть файл: в этом окне, если оно пустое, иначе в новом."""
        if self.doc.pristine:
            self.open_path(path)
        else:
            w = PaintWindow(path)
            w.show_all()

    def open_dialog(self):
        dlg = Gtk.FileChooserNative.new("Open Image", self, Gtk.FileChooserAction.OPEN, "Open", "Cancel")
        dlg.set_select_multiple(True)
        flt = Gtk.FileFilter()
        flt.set_name("Images")
        for e in sorted(OPEN_EXTS):
            flt.add_pattern(f"*.{e}")
            flt.add_pattern(f"*.{e.upper()}")
        dlg.add_filter(flt)
        folder = os.path.dirname(self.doc.path) if self.doc.path else os.path.join(HOME, "Pictures")
        dlg.set_current_folder(folder)
        if dlg.run() == Gtk.ResponseType.ACCEPT:
            for p in dlg.get_filenames():
                self.open_in_window(p)
        dlg.destroy()

    def import_dialog(self):
        """Вставить картинки из проводника на холст (объектами)."""
        dlg = Gtk.FileChooserNative.new("Import Image", self, Gtk.FileChooserAction.OPEN, "Import", "Cancel")
        dlg.set_select_multiple(True)
        flt = Gtk.FileFilter()
        flt.set_name("Images")
        for e in sorted(OPEN_EXTS):
            flt.add_pattern(f"*.{e}")
            flt.add_pattern(f"*.{e.upper()}")
        dlg.add_filter(flt)
        last = getattr(PaintWindow, "_import_dir", None)
        dlg.set_current_folder(last or os.path.join(HOME, "Pictures"))
        files = dlg.get_filenames() if dlg.run() == Gtk.ResponseType.ACCEPT else []
        dlg.destroy()
        for i, p in enumerate(files):
            PaintWindow._import_dir = os.path.dirname(p)
            try:
                s = load_surface(p)
            except Exception as e:  # noqa: BLE001
                self.notify(f"Can't open {os.path.basename(p)}: {e}")
                continue
            if self.doc.pristine:
                self.load_surface(s, None)       # на пустой холст — картинка становится холстом
            else:
                cx, cy = self.canvas.to_img(*[v / 2 for v in self.canvas.size()])
                self.insert_picture(s, (cx + i * 30, cy + i * 30))

    def write_project(self, path):
        d = self.doc
        try:
            project.write(path, d.raster, d.objects, d.bg, d.flatten())
        except OSError as e:
            self.notify(f"Couldn't save: {e}")
            return False
        d.path, d.saved_pos = path, d.hpos
        self.update_title()
        self.notify(f"Saved {os.path.basename(path)}")
        return True

    def write_file(self, path):
        if project.is_project(path):
            return self.write_project(path)
        ext = os.path.splitext(path)[1][1:].lower()
        fmt = SAVE_FORMATS.get(ext)
        if not fmt:
            path += ".png"
            ext, fmt = "png", "PNG"
        flat = self.doc.flatten()
        try:
            if fmt == "PNG":
                tmp = path + ".tmp"
                flat.write_to_png(tmp)
                os.replace(tmp, path)
            else:
                from PIL import Image
                im = to_pil(flat)
                if fmt in ("JPEG", "BMP"):
                    bg = Image.new("RGB", im.size, (255, 255, 255))
                    bg.paste(im, mask=im.split()[3])
                    im = bg
                kw = {"quality": 92} if fmt in ("JPEG", "WEBP", "AVIF") else {}
                if fmt == "ICO":
                    kw = {"sizes": [(min(256, im.width), min(256, im.height))]}
                im.save(path, fmt, **kw)
        except Exception as e:  # noqa: BLE001
            self.notify(f"Couldn't save: {e}")
            return False
        if self.doc.objects:
            try:
                project.remember(path, self.doc.raster, self.doc.objects, self.doc.bg, flat)
            except OSError as e:                 # the image itself is already saved
                print(f"paint: couldn't keep the editable copy: {e}", file=sys.stderr)
        if self.doc.path and project.is_project(self.doc.path):
            self.notify(f"Exported {os.path.basename(path)}")
            return True                          # keep working on the project
        self.doc.path = path
        self.doc.saved_pos = self.doc.hpos
        self.update_title()
        self.notify(f"Saved {os.path.basename(path)}")
        return True

    def save(self):
        p = self.doc.path
        if p and (project.is_project(p) or os.path.splitext(p)[1][1:].lower() in SAVE_FORMATS):
            return self.write_file(p)
        return self.save_as()

    def save_project_as(self):
        dlg = Gtk.FileChooserNative.new("Save Project", self, Gtk.FileChooserAction.SAVE, "Save", "Cancel")
        dlg.set_do_overwrite_confirmation(True)
        p = self.doc.path or os.path.join(HOME, "Pictures", "Untitled")
        dlg.set_current_folder(os.path.dirname(p))
        dlg.set_current_name(os.path.splitext(os.path.basename(p))[0] + "." + project.EXT)
        flt = Gtk.FileFilter()
        flt.set_name("Paint Project  (*.paint)")
        flt.add_pattern("*.paint")
        dlg.add_filter(flt)
        path = dlg.get_filename() if dlg.run() == Gtk.ResponseType.ACCEPT else None
        dlg.destroy()
        if not path:
            return False
        return self.write_project(path if project.is_project(path) else path + "." + project.EXT)

    def save_as(self):
        dlg = Gtk.FileChooserNative.new("Save Image", self, Gtk.FileChooserAction.SAVE, "Save", "Cancel")
        dlg.set_do_overwrite_confirmation(True)
        if self.doc.path:
            dlg.set_current_folder(os.path.dirname(self.doc.path))
            dlg.set_current_name(os.path.splitext(os.path.basename(self.doc.path))[0] + ".png")
        else:
            dlg.set_current_folder(os.path.join(HOME, "Pictures"))
            dlg.set_current_name("Untitled.png")
        for label, pats in [("PNG", ["*.png"]), ("JPEG", ["*.jpg", "*.jpeg"]), ("WEBP", ["*.webp"]),
                            ("AVIF", ["*.avif"]), ("BMP", ["*.bmp"]), ("TIFF", ["*.tif", "*.tiff"]),
                            ("GIF", ["*.gif"]), ("ICO", ["*.ico"])]:
            f = Gtk.FileFilter()
            f.set_name(f"{label}  ({', '.join(pats)})")
            for p in pats:
                f.add_pattern(p)
            dlg.add_filter(f)
        ok = False
        if dlg.run() == Gtk.ResponseType.ACCEPT:
            path = dlg.get_filename()
            if not os.path.splitext(path)[1]:
                flt = dlg.get_filter()
                name = flt.get_name().split()[0].lower() if flt else "png"
                path += "." + {"jpeg": "jpg", "tiff": "tiff"}.get(name, name)
            ok = self.write_file(path)
        dlg.destroy()
        return ok

    def new_doc(self, w, h):
        if not w:
            dims = self.size_dialog("New Image", self.doc.w, self.doc.h, keep_ratio=False)
            if not dims:
                return
            w, h = dims
        bg = None if self.new_transparent.get_active() else (1, 1, 1)
        if self.doc.pristine:
            self.doc = Doc(w, h, bg)
            self.selected = None
            self.canvas.fit()
            self.update_title()
            self.update_actions()
        else:
            win = PaintWindow()
            win.doc = Doc(w, h, bg)
            win.show_all()
            win.canvas.fit()
            win.update_title()

    def new_from_clipboard(self):
        s = self._clipboard_surface()
        if s is None:
            self.notify("No image in clipboard")
            return
        if self.doc.pristine:
            self.load_surface(s, None)
        else:
            PaintWindow(surface=s).show_all()

    def new_from_screenshot(self):
        self.iconify()

        def grab():
            try:
                out = subprocess.run(["maim", "-s", "-u"], capture_output=True, timeout=120).stdout
            except (OSError, subprocess.TimeoutExpired):
                out = b""
            self.deiconify()
            self.present()
            if out:
                loader = GdkPixbuf.PixbufLoader.new_with_type("png")
                loader.write(out)
                loader.close()
                s = surface_from_pixbuf(loader.get_pixbuf())
                if self.doc.pristine:
                    self.load_surface(s, None)
                else:
                    PaintWindow(surface=s).show_all()
            return False
        GLib.timeout_add(350, grab)

    # ---------------------------------------------------------- вставка картинок
    def insert_picture(self, s, at=None):
        """Картинка как объект. Если документ пустой — она становится документом."""
        if self.doc.pristine:
            self.load_surface(s, None)
            return
        dw, dh = self.doc.w, self.doc.h
        w, h = s.get_width(), s.get_height()
        k = min(1.0, dw * 0.9 / w, dh * 0.9 / h)
        w, h = w * k, h * k
        if at is None:
            cx, cy = self.canvas.to_img(*[v / 2 for v in self.canvas.size()])
        else:
            cx, cy = at
        x = max(0, min(dw - w, cx - w / 2))
        y = max(0, min(dh - h, cy - h / 2))
        pic = Picture(s, x, y, w, h)
        self.doc.objects.append(pic)
        self.set_tool("select")
        self.select(pic)
        self.commit()

    def _clipboard_surface(self):
        cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        pb = cb.wait_for_image()
        if pb is not None:
            return surface_from_pixbuf(pb)
        uris = cb.wait_for_uris() or []
        if not uris:
            txt = cb.wait_for_text() or ""
            uris = [ln.strip() for ln in txt.splitlines() if ln.strip().startswith(("file://", "/"))]
        for u in uris:
            p = Gio.File.new_for_uri(u).get_path() if "://" in u else u
            if p and os.path.isfile(p):
                try:
                    return load_surface(p)
                except Exception:  # noqa: BLE001
                    pass
        return None

    def paste(self):
        cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        pb = cb.wait_for_image()
        if pb is not None:
            self.insert_picture(surface_from_pixbuf(pb))
            return
        uris = cb.wait_for_uris() or []
        if not uris:
            txt = cb.wait_for_text() or ""
            lines = [ln.strip() for ln in txt.splitlines() if ln.strip()]
            if lines and all(ln.startswith(("file://", "/")) for ln in lines):
                uris = lines
            elif txt.strip():
                # просто текст → текстовый объект
                cx, cy = self.canvas.to_img(*[v / 2 for v in self.canvas.size()])
                t = Text(cx, cy, txt.strip(), self.color, self.text_size,
                         self.text_font, self.text_bold, self.text_italic)
                self.doc.objects.append(t)
                self.set_tool("select")
                self.select(t)
                self.commit()
                return
        n = 0
        for u in uris:
            p = Gio.File.new_for_uri(u).get_path() if "://" in u else u
            if p and os.path.isfile(p):
                try:
                    self.insert_picture(load_surface(p))
                    n += 1
                except Exception:  # noqa: BLE001
                    pass
        if not n:
            self.notify("Nothing to paste")

    def on_drop(self, _w, ctx, x, y, data, info, time_):
        self.drop_hint.hide()
        at = self.canvas.to_img(x, y)
        if info == 1:
            loader = GdkPixbuf.PixbufLoader()
            try:
                loader.write(data.get_data())
                loader.close()
                self.insert_picture(surface_from_pixbuf(loader.get_pixbuf()), at)
            except GLib.Error:
                pass
            return
        uris = data.get_uris() or [u for u in (data.get_text() or "").split() if "://" in u]
        for u in uris:
            try:
                if u.startswith("file://"):
                    p = Gio.File.new_for_uri(u).get_path()
                    if self.doc.pristine:
                        self.open_path(p)
                    else:
                        self.insert_picture(load_surface(p), at)
                elif u.startswith(("http://", "https://")):
                    req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
                    raw = urllib.request.urlopen(req, timeout=10).read()
                    loader = GdkPixbuf.PixbufLoader()
                    loader.write(raw)
                    loader.close()
                    self.insert_picture(surface_from_pixbuf(loader.get_pixbuf()), at)
            except Exception as e:  # noqa: BLE001
                self.notify(f"Couldn't add {urllib.parse.unquote(os.path.basename(u))}: {e}")

    # ---------------------------------------------------------- буфер обмена
    def _copy_surface(self, s):
        pb = Gdk.pixbuf_get_from_surface(s, 0, 0, s.get_width(), s.get_height())
        Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_image(pb)
        Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).store()

    def copy(self):
        sel, m = self.selected, self.canvas.marquee
        if sel is not None:
            x, y, w, h = sel.bbox()
            pad = getattr(sel, "width", 0) * 2 + 2
            rect = (int(x - pad), int(y - pad), int(w + pad * 2), int(h + pad * 2))
            s = new_surface(rect[2], rect[3])
            cr = cairo.Context(s)
            cr.translate(-rect[0], -rect[1])
            sel.draw(cr)
            self._copy_surface(s)
            self.notify("Object copied")
        elif m:
            self._copy_surface(self.doc.flatten(m))
            self.notify("Selection copied")
        else:
            self._copy_surface(self.doc.flatten())
            self.notify("Image copied")

    def cut(self):
        if self.selected is not None:
            self.copy()
            self.delete_selected()
        elif self.canvas.marquee:
            self.copy()
            self.doc.erase_rect(*self.canvas.marquee)
            self.canvas.marquee = None
            self.commit()

    # ---------------------------------------------------------- правка
    def undo(self):
        if self.doc.undo():
            self.selected = None
            self._after_history()

    def redo(self):
        if self.doc.redo():
            self.selected = None
            self._after_history()

    def _after_history(self):
        self.set_mode(None)
        if self.canvas.fit_mode:
            self.canvas.fit()
        self.canvas.clamp()
        self.canvas.queue_draw()
        self.update_title()
        self.update_actions()

    def delete_selected(self):
        if self.selected is not None and self.selected in self.doc.objects:
            self.doc.objects.remove(self.selected)
            self.selected = None
            self.commit()
        elif self.canvas.marquee:
            self.doc.erase_rect(*self.canvas.marquee)
            self.canvas.marquee = None
            self.commit()

    def duplicate(self):
        if self.selected is None:
            return
        o = self.selected.clone()
        o.move(20, 20)
        self.doc.objects.append(o)
        self.select(o)
        self.commit()

    def lift_marquee(self):
        """Вырезать выделенный кусок в перемещаемую картинку."""
        x, y, w, h = self.canvas.marquee
        s = self.doc.flatten((x, y, w, h), with_objects=False)
        self.doc.erase_rect(x, y, w, h)
        pic = Picture(s, x, y, w, h)
        self.doc.objects.append(pic)
        self.canvas.marquee = None
        self.select(pic)
        return pic

    def bake_all(self):
        if self.doc.objects:
            self.doc.bake()
            self.selected = None
            self.commit()

    def object_menu(self, ev):
        menu = Gtk.Menu()
        o = self.selected

        def add(label, cb):
            it = Gtk.MenuItem(label=label)
            it.connect("activate", lambda *_: cb())
            menu.append(it)

        add("Bring to Front", lambda: self._reorder(o, len(self.doc.objects)))
        add("Send to Back", lambda: self._reorder(o, 0))
        add("Edit…  (double-click)", lambda: self.open_inspector(o))
        add("Duplicate  (Ctrl+D)", self.duplicate)
        add("Copy  (Ctrl+C)", self.copy)
        add("Merge into Image", lambda: (self.doc.bake([o]), setattr(self, "selected", None), self.commit()))
        menu.append(Gtk.SeparatorMenuItem())
        add("Delete", self.delete_selected)
        menu.show_all()
        menu.attach_to_widget(self.canvas, None)
        menu.popup_at_pointer(ev)

    def _reorder(self, o, idx):
        self.doc.objects.remove(o)
        self.doc.objects.insert(idx, o)
        self.commit()

    def edit_text(self, t, new=False):
        pop = Gtk.Popover()
        pop.set_relative_to(self.canvas)
        x, y, w, h = t.bbox()
        sx, sy = self.canvas.to_scr(x, y + h)
        rect = Gdk.Rectangle()
        rect.x, rect.y, rect.width, rect.height = int(sx), int(sy), max(1, int(w * self.canvas.scale)), 1
        pop.set_pointing_to(rect)
        pop.set_position(Gtk.PositionType.BOTTOM)
        box = self._popbox(pop, spacing=6, margin=8)
        tv = Gtk.TextView()
        tv.get_style_context().add_class("texteditor")
        tv.set_size_request(260, 60)
        tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        tv.get_buffer().set_text(t.text)
        box.pack_start(tv, True, True, 0)
        hint = Gtk.Label(label="Enter — new line · Ctrl+Enter or click outside — done", xalign=0)
        hint.get_style_context().add_class("key")
        box.pack_start(hint, False, False, 0)
        before = t.text

        def changed(buf):
            t.text = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)
            self.canvas.queue_draw()

        def key(_w, ev):
            if ev.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and ev.state & Gdk.ModifierType.CONTROL_MASK:
                pop.popdown()
                return True
            if ev.keyval == Gdk.KEY_Escape:
                pop.popdown()
                return True
            return False

        def closed(*_):
            if not t.text.strip():
                if t in self.doc.objects:
                    self.doc.objects.remove(t)
                self.selected = None
                if not new:
                    self.commit()
            elif new or t.text != before:
                self.commit()
            self.canvas.queue_draw()
            GLib.idle_add(pop.destroy)

        tv.get_buffer().connect("changed", changed)
        tv.connect("key-press-event", key)
        pop.connect("closed", closed)
        box.show_all()
        pop.popup()
        tv.grab_focus()

    # ---------------------------------------------------------- пиксельные операции
    def flood_fill(self, x, y):
        doc = self.doc
        if not (0 <= x < doc.w and 0 <= y < doc.h):
            return
        under = self.canvas.object_at(x, y)
        if isinstance(under, Picture):      # заливка по вставленной картинке — сначала впечатать её
            doc.bake([under])
            self.selected = None
        raster = doc.cow()
        arr = surface_array(raster)
        region = flood_region(arr, x, y, tol=40)
        r, g, b, _a = self.color
        arr[region] = (int(b * 255), int(g * 255), int(r * 255), 255)
        raster.mark_dirty()
        self.commit()

    def pixelate(self, m):
        x, y, w, h = m
        block = max(6, round(min(w, h) / 12))
        self.doc.bake(self.doc.objects_in(m))   # прячем и объекты, попавшие в область
        src = self.doc.flatten(m)
        small = new_surface(max(1, w // block), max(1, h // block))
        cr = cairo.Context(small)
        cr.scale(small.get_width() / w, small.get_height() / h)
        cr.set_source_surface(src, 0, 0)
        cr.get_source().set_filter(cairo.FILTER_GOOD)
        cr.paint()
        cr = cairo.Context(self.doc.cow())
        cr.rectangle(x, y, w, h)
        cr.clip()
        cr.translate(x, y)
        cr.scale(w / small.get_width(), h / small.get_height())
        cr.set_source_surface(small, 0, 0)
        cr.get_source().set_filter(cairo.FILTER_NEAREST)
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.paint()
        self.commit()

    def pick_color(self, px, py):
        if not (0 <= px < self.doc.w and 0 <= py < self.doc.h):
            return
        s = self.doc.flatten((int(px), int(py), 1, 1))
        b, g, r, a = surface_array(s)[0, 0]
        if a == 0:
            self.notify("Transparent pixel")
        else:
            k = 255 / a  # premultiplied → обычный цвет
            self.set_color((min(1, r * k / 255), min(1, g * k / 255), min(1, b * k / 255), 1.0))
            self.notify(f"Picked #{int(r * k):02x}{int(g * k):02x}{int(b * k):02x}".upper())
        self.set_tool(self.prev_tool)

    def _set_raster(self, s, dx=0, dy=0, move_objects=True):
        self.doc.raster = s
        if move_objects:
            for o in self.doc.objects:
                o.move(dx, dy)
        self.selected = None
        self.canvas.marquee = None
        self.commit()
        self.canvas.fit()

    def crop(self):
        m = self.canvas.marquee
        if not m:
            self.notify("Select an area first (V)")
            return
        x, y, w, h = m
        s = new_surface(w, h)
        cr = cairo.Context(s)
        cr.set_source_surface(self.doc.raster, -x, -y)
        cr.paint()
        self._set_raster(s, -x, -y)

    def trim(self):
        """Обрезать однотонные поля по краям."""
        arr = surface_array(self.doc.flatten())
        corner = arr[0, 0].astype(np.int16)
        diff = np.abs(arr.astype(np.int16) - corner).max(axis=2) > 12
        ys, xs = np.nonzero(diff)
        if not len(xs):
            self.notify("Nothing to trim")
            return
        x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
        self.doc.bake()
        s = new_surface(x1 - x0, y1 - y0)
        cr = cairo.Context(s)
        cr.set_source_surface(self.doc.raster, -int(x0), -int(y0))
        cr.paint()
        self._set_raster(s, move_objects=False)

    def transform(self, kind):
        self.doc.bake()
        src = self.doc.raster
        w, h = src.get_width(), src.get_height()
        nw, nh = (h, w) if kind in ("rotl", "rotr") else (w, h)
        s = new_surface(nw, nh)
        cr = cairo.Context(s)
        if kind == "rotr":
            cr.translate(nw, 0); cr.rotate(math.pi / 2)
        elif kind == "rotl":
            cr.translate(0, nh); cr.rotate(-math.pi / 2)
        elif kind == "fliph":
            cr.translate(w, 0); cr.scale(-1, 1)
        elif kind == "flipv":
            cr.translate(0, h); cr.scale(1, -1)
        cr.set_source_surface(src, 0, 0)
        cr.paint()
        self._set_raster(s, move_objects=False)

    def size_dialog(self, title, w0, h0, keep_ratio=True, extra=None):
        dlg = Gtk.Dialog(title=title, transient_for=self, modal=True)
        dlg.add_button("Cancel", Gtk.ResponseType.CANCEL)
        ok = dlg.add_button("OK", Gtk.ResponseType.OK)
        ok.get_style_context().add_class("primary")
        dlg.set_default_response(Gtk.ResponseType.OK)
        grid = Gtk.Grid(row_spacing=8, column_spacing=10)
        for m in ("top", "bottom", "start", "end"):
            getattr(grid, f"set_margin_{m}")(14)
        sw = Gtk.SpinButton.new_with_range(1, 20000, 1)
        sh = Gtk.SpinButton.new_with_range(1, 20000, 1)
        sw.set_value(w0); sh.set_value(h0)
        for s in (sw, sh):
            s.set_activates_default(True)
        lock = Gtk.CheckButton(label="Keep proportions")
        lock.set_active(keep_ratio)
        busy = [False]

        def sync(src, dst, ratio):
            if lock.get_active() and not busy[0]:
                busy[0] = True
                dst.set_value(round(src.get_value() * ratio))
                busy[0] = False
        sw.connect("value-changed", lambda *_: sync(sw, sh, h0 / w0))
        sh.connect("value-changed", lambda *_: sync(sh, sw, w0 / h0))
        for i, (lbl, wid) in enumerate([("Width", sw), ("Height", sh)]):
            l = Gtk.Label(label=lbl, xalign=1)
            l.get_style_context().add_class("key")
            grid.attach(l, 0, i, 1, 1)
            grid.attach(wid, 1, i, 1, 1)
            grid.attach(Gtk.Label(label="px"), 2, i, 1, 1)
        grid.attach(lock, 1, 2, 2, 1)
        if extra:
            grid.attach(extra, 0, 3, 3, 1)
        dlg.get_content_area().add(grid)
        dlg.show_all()
        res = dlg.run()
        out = (int(sw.get_value()), int(sh.get_value())) if res == Gtk.ResponseType.OK else None
        dlg.destroy()
        return out

    def resize_dialog(self):
        dims = self.size_dialog("Resize Image", self.doc.w, self.doc.h)
        if not dims or dims == (self.doc.w, self.doc.h):
            return
        nw, nh = dims
        self.doc.bake()
        src = self.doc.raster
        s = new_surface(nw, nh)
        cr = cairo.Context(s)
        cr.scale(nw / src.get_width(), nh / src.get_height())
        cr.set_source_surface(src, 0, 0)
        cr.get_source().set_filter(cairo.FILTER_BEST)
        cr.paint()
        self._set_raster(s, move_objects=False)

    def canvas_dialog(self):
        dims = self.size_dialog("Canvas Size (centered)", self.doc.w, self.doc.h, keep_ratio=False)
        if not dims or dims == (self.doc.w, self.doc.h):
            return
        nw, nh = dims
        dx, dy = (nw - self.doc.w) // 2, (nh - self.doc.h) // 2
        s = new_surface(nw, nh)
        cr = cairo.Context(s)
        if self.doc.bg:
            cr.set_source_rgb(*self.doc.bg)
            cr.paint()
        cr.set_source_surface(self.doc.raster, dx, dy)
        cr.paint()
        self._set_raster(s, dx, dy)

    def send_phone(self):
        path = self.doc.path
        if not path or self.doc.dirty:
            tmpdir = tempfile.mkdtemp(prefix="paint-")
            name = os.path.splitext(os.path.basename(path))[0] if path else "drawing"
            path = os.path.join(tmpdir, name + ".png")
            self.doc.flatten().write_to_png(path)
        subprocess.Popen([TAILDROP, path], start_new_session=True)

    # ---------------------------------------------------------- клавиатура
    def on_key(self, _w, ev):
        if self._inspector is not None or (getattr(self, "_font_pop", None) and self._font_pop.get_visible()):
            return False
        focus = self.get_focus()
        if isinstance(focus, (Gtk.Entry, Gtk.TextView, Gtk.SpinButton)):
            return False
        k = base_keyname(ev)
        ctrl = bool(ev.state & Gdk.ModifierType.CONTROL_MASK)
        shift = bool(ev.state & Gdk.ModifierType.SHIFT_MASK)
        alt = bool(ev.state & Gdk.ModifierType.MOD1_MASK)
        kl = k.lower()
        if self.mode == "ocr" and ctrl and kl in ("a", "c"):
            if kl == "a":
                self.copy_all_words()
            else:
                self.copy_words(self.canvas.ocr_selection())
            return True
        if ctrl:
            acts = {
                "z": self.redo if shift else self.undo, "y": self.redo,
                "s": self.save_project_as if alt else self.save_as if shift else self.save, "o": self.open_dialog,
                "n": lambda: self.b_new.set_active(True),
                "c": self.copy, "x": self.crop if shift else self.cut, "i": self.import_dialog,
                "v": self.new_from_clipboard if alt else self.paste,
                "d": self.duplicate, "m": self.bake_all, "r": self.resize_dialog,
                "a": self.select_all, "w": self.close, "q": self.close,
                "plus": lambda: self.canvas.zoom_to(self.canvas.scale * 1.25),
                "equal": lambda: self.canvas.zoom_to(self.canvas.scale * 1.25),
                "minus": lambda: self.canvas.zoom_to(self.canvas.scale / 1.25),
                "0": self.canvas.fit,
            }
            if kl in acts:
                acts[kl]()
                return True
            return False
        if k == "space":
            if not self.canvas.space:
                self.canvas.space = True
                self.canvas._cur = None
            return True
        if k in ("Delete", "BackSpace", "KP_Delete"):
            self.delete_selected(); return True
        if k == "Escape" and self.mode:
            self.set_mode(None)
            return True
        if kl in ("c", "m", "s") and not shift and not self.canvas.op:
            b = {"c": self.b_ocr, "m": self.b_ruler, "s": self.b_snap}[kl]
            b.set_active(not b.get_active())
            return True
        if k == "Escape":
            if self.canvas.op:
                return True
            self.select(None)
            self.canvas.marquee = None
            self.canvas.queue_draw()
            return True
        if k in ("Left", "Right", "Up", "Down") and self.selected is not None:
            step = 10 if shift else 1
            dx = {"Left": -step, "Right": step}.get(k, 0)
            dy = {"Up": -step, "Down": step}.get(k, 0)
            self.selected.move(dx, dy)
            self.commit()
            return True
        if k == "bracketleft":
            self.set_width(self.cur_size() - (1 if self.cur_size() <= 10 else 2)); return True
        if k == "bracketright":
            self.set_width(self.cur_size() + (1 if self.cur_size() < 10 else 2)); return True
        if k in ("plus", "equal", "KP_Add"):
            self.canvas.zoom_to(self.canvas.scale * 1.25); return True
        if k in ("minus", "KP_Subtract"):
            self.canvas.zoom_to(self.canvas.scale / 1.25); return True
        if k in ("0", "KP_0"):
            self.canvas.fit(); return True
        if k == "1":
            self.canvas.zoom_to(1.0); return True
        if kl == "f" and not shift:
            self.b_fill.set_active(not self.b_fill.get_active()); return True
        for name, _tip, key in TOOLS:
            if kl == key and not shift:
                self.set_tool(name)
                return True
        return False

    def on_key_release(self, _w, ev):
        if base_keyname(ev) == "space":
            self.canvas.space = False
            self.canvas._cur = None
        return False

    def select_all(self):
        self.set_tool("select")
        self.canvas.marquee = (0, 0, self.doc.w, self.doc.h)
        self.canvas.queue_draw()
        self.update_actions()

    # ---------------------------------------------------------- закрытие
    def on_delete(self, *_):
        if not self.doc.dirty or self.doc.pristine:
            return False
        name = os.path.basename(self.doc.path) if self.doc.path else "Untitled"
        dlg = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.QUESTION,
                                text=f"Save changes to “{name}”?")
        dlg.format_secondary_text("Your changes will be lost if you don't save them.")
        dlg.add_button("Don't Save", Gtk.ResponseType.REJECT)
        dlg.add_button("Cancel", Gtk.ResponseType.CANCEL)
        sb = dlg.add_button("Save", Gtk.ResponseType.ACCEPT)
        sb.get_style_context().add_class("primary")
        dlg.set_default_response(Gtk.ResponseType.ACCEPT)
        res = dlg.run()
        dlg.destroy()
        if res == Gtk.ResponseType.ACCEPT:
            return not self.save()
        return res != Gtk.ResponseType.REJECT

    def on_destroy(self, *_):
        if self in WINDOWS:
            WINDOWS.remove(self)
        if not WINDOWS:
            Gtk.main_quit()


def main():
    if sys.argv[1:2] == ["--thumbnail"]:         # called by file managers
        project.write_thumbnail(sys.argv[2], sys.argv[3], int(sys.argv[4]))
        return
    style = Gtk.CssProvider()
    style.load_from_data(CSS)
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), style,
                                             Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--screenshot" in sys.argv:
        w = PaintWindow()
        w.show_all()
        w.new_from_screenshot()
    elif "--clipboard" in sys.argv:
        w = PaintWindow()
        w.show_all()
        w.new_from_clipboard()
    elif args:
        for a in args:
            if a.startswith("file://"):
                a = Gio.File.new_for_uri(a).get_path()
            PaintWindow(a).show_all()
    else:
        PaintWindow().show_all()
    Gtk.main()


if __name__ == "__main__":
    main()
