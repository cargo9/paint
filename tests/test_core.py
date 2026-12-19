"""Run from the project folder: python3 -m unittest discover tests"""
import math
import os
import random
import sys
import tempfile
import unittest

import cairo

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ocr  # noqa: E402
import project  # noqa: E402
import shapes  # noqa: E402


class Dummy:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def polyline(*corners, n=25, noise=3):
    """Corners joined by shaky strokes."""
    out = []
    for a, b in zip(corners, corners[1:]):
        out += [(a[0] + (b[0] - a[0]) * i / n + random.uniform(-noise, noise),
                 a[1] + (b[1] - a[1]) * i / n + random.uniform(-noise, noise)) for i in range(n + 1)]
    return out


def arc(rx, ry, turns, n=45, noise=3):
    return [(300 + rx * math.cos(i / n * turns * math.tau) + random.uniform(-noise, noise),
             300 + ry * math.sin(i / n * turns * math.tau) + random.uniform(-noise, noise)) for i in range(n)]


class Shapes(unittest.TestCase):
    CASES = {
        "ellipse": [lambda: arc(120, 115, 1.03), lambda: arc(200, 80, 0.97)],
        "rect": [lambda: polyline((100, 100), (400, 110), (395, 260), (98, 255), (104, 108)),
                 lambda: polyline((0, 0), (0, 200), (200, 200), (200, 0), (0, 0))],
        "line": [lambda: polyline((0, 0), (300, 12)), lambda: polyline((0, 0), (300, 170))],
        "arrow": [lambda: polyline((0, 0), (300, 0), (255, -35), (300, 0), (258, 38)),
                  lambda: polyline((0, 0), (200, 200), (200, 140), (200, 200), (140, 200))],
        None: [lambda: polyline((0, 200), (100, 0), (200, 200), (0, 200)),
               lambda: [(x, 60 * math.sin(x / 20)) for x in range(0, 300, 5)],
               lambda: arc(100, 100, 0.6), lambda: [(5, 5), (6, 5), (6, 6)]],
    }

    def test_kinds(self):
        random.seed(7)
        for kind, makers in self.CASES.items():
            for i, make in enumerate(makers):
                for _ in range(40):
                    found = shapes.recognize(make())
                    self.assertEqual(found and found[0], kind, f"{kind} #{i}")

    def test_almost_circle_becomes_circle(self):
        _k, x1, y1, x2, y2 = shapes.recognize(arc(120, 115, 1, noise=0))
        self.assertAlmostEqual(x2 - x1, y2 - y1)


class Projects(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.addCleanup(setattr, project, "STORE", project.STORE)
        project.STORE = os.path.join(self.dir.name, "store")
        self.raster = cairo.ImageSurface(cairo.FORMAT_ARGB32, 40, 30)
        pic = cairo.ImageSurface(cairo.FORMAT_ARGB32, 5, 6)
        self.objects = [Dummy(text="Привет", color=(1, 0, 0, 1), opacity=0.5, _temp=1),
                        Dummy(surface=pic, x=1.5), Dummy(surface=pic, x=9)]

    def path(self, name):
        return os.path.join(self.dir.name, name)

    def test_round_trip(self):
        p = self.path("a.paint")
        project.write(p, self.raster, self.objects, (1, 1, 1), self.raster)
        raster, objs, bg = project.read(p, {"Dummy": Dummy})
        self.assertEqual((raster.get_width(), raster.get_height(), bg), (40, 30, (1, 1, 1)))
        self.assertEqual(vars(objs[0]), {"text": "Привет", "color": (1, 0, 0, 1), "opacity": 0.5})
        self.assertEqual(objs[1].surface.get_height(), 6)
        self.assertIs(objs[1].surface, objs[2].surface)
        self.assertEqual(os.listdir(self.dir.name), ["a.paint"])

    def test_export_is_recalled_after_rename_but_not_after_change(self):
        img = self.path("a.png")
        self.raster.write_to_png(img)
        self.assertIsNone(project.recall(img, {"Dummy": Dummy}))
        project.remember(img, self.raster, self.objects, None, self.raster)
        os.rename(img, self.path("b.png"))
        self.assertEqual(len(project.recall(self.path("b.png"), {"Dummy": Dummy})[1]), 3)
        with open(self.path("b.png"), "ab") as f:
            f.write(b"x")
        self.assertIsNone(project.recall(self.path("b.png"), {"Dummy": Dummy}))

    def test_old_copies_are_pruned(self):
        self.addCleanup(setattr, project, "STORE_MAX_FILES", project.STORE_MAX_FILES)
        project.STORE_MAX_FILES = 3
        for i in range(6):
            p = self.path(f"{i}.png")
            with open(p, "wb") as f:
                f.write(bytes([i]))
            project.remember(p, self.raster, [], None, self.raster)
        self.assertEqual(len(os.listdir(project.STORE)), 3)


class Ocr(unittest.TestCase):
    TSV = ("level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
           "4\t1\t1\t1\t1\t0\t20\t20\t200\t20\t-1\t\n"
           "5\t1\t1\t1\t1\t1\t20\t20\t80\t20\t96.1\tHello\n"
           "5\t1\t1\t1\t1\t2\t120\t20\t80\t20\t91\t\"мир\n"
           "5\t1\t1\t1\t1\t3\t220\t20\t8\t20\t12\t~\n"
           "5\t1\t1\t1\t2\t1\t20\t60\t80\t20\t90\tline2\n")

    def test_words(self):
        words = ocr.parse_tsv(self.TSV, k=2, dx=100)
        self.assertEqual(ocr.text_of(words), 'Hello "мир\nline2')
        self.assertEqual((words[0].x, words[0].y, words[0].w), (110, 10, 40))


if __name__ == "__main__":
    unittest.main()
