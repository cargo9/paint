"""Text recognition with tesseract: word boxes in reading order."""
import csv
import io
import shutil
import subprocess
from dataclasses import dataclass

PREFERRED = ("eng", "rus", "ukr", "deu")
MIN_CONFIDENCE = 35
MAX_PIXELS = 24_000_000
INSTALL = "sudo pacman -S tesseract tesseract-data-eng tesseract-data-rus tesseract-data-ukr tesseract-data-deu"


class Unavailable(Exception):
    """tesseract or its language data is not installed."""


@dataclass
class Word:
    text: str
    x: float
    y: float
    w: float
    h: float
    line: tuple


def languages():
    if not shutil.which("tesseract"):
        raise Unavailable
    out = subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True).stdout
    have = set(out.split("\n")[1:]) - {"osd", ""}
    if not have:
        raise Unavailable
    return [p for p in PREFERRED if p in have] or sorted(have)[:3]


def parse_tsv(data, k=1.0, dx=0, dy=0):
    rows = csv.DictReader(io.StringIO(data), delimiter="\t", quoting=csv.QUOTE_NONE)
    return [Word(r["text"].strip(), int(r["left"]) / k + dx, int(r["top"]) / k + dy,
                 int(r["width"]) / k, int(r["height"]) / k,
                 (int(r["block_num"]), int(r["par_num"]), int(r["line_num"])))
            for r in rows
            if r["level"] == "5" and (r["text"] or "").strip() and float(r["conf"]) >= MIN_CONFIDENCE]


def recognize(image, dx=0, dy=0):
    """image: PIL image. Returns words; coordinates are shifted by (dx, dy)."""
    from PIL import Image, ImageStat
    langs = "+".join(languages())
    if image.mode == "RGBA":
        bg = Image.new("RGB", image.size, (255, 255, 255))
        bg.paste(image, mask=image.split()[3])
        image = bg
    gray = image.convert("L")
    if ImageStat.Stat(gray).median[0] < 110:     # light text on dark reads better inverted
        gray = gray.point(lambda v: 255 - v)
    # Screen text is too small for tesseract; enlarge within a sane pixel budget.
    k = min(3.0, (MAX_PIXELS / (gray.width * gray.height)) ** 0.5)
    if k > 1.05:
        gray = gray.resize((round(gray.width * k), round(gray.height * k)), Image.LANCZOS)
    else:
        k = 1.0
    buf = io.BytesIO()
    gray.save(buf, "PNG", compress_level=1)

    def run(psm):
        res = subprocess.run(["tesseract", "stdin", "stdout", "-l", langs, "--psm", str(psm),
                              "--dpi", "220", "tsv"], input=buf.getvalue(), capture_output=True, timeout=90)
        if res.returncode:
            raise RuntimeError(res.stderr.decode(errors="replace").strip()[-200:])
        return parse_tsv(res.stdout.decode(), k, dx, dy)

    return run(3) or run(11)                     # 11: scattered text, such as a poster


def text_of(words):
    out, prev = [], None
    for w in words:
        if prev is not None:
            out.append(" " if w.line == prev else "\n")
        out.append(w.text)
        prev = w.line
    return "".join(out)
