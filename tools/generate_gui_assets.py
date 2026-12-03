# -*- coding: utf-8 -*-
"""Draws the SessionStats graphical assets (Phase 14C): the icon family, the emblem and two branding images.

Development tool only (Python 3 with Pillow). It is not part of the package and the build never runs it: the PNG files it
writes under src/gameface/assets are committed sources, listed explicitly in tools/build_wotmod.py (GUI_IMAGE_NAMES).
Every shape is drawn here from primitives, so the artwork is original to this project and has no third-party source.

    python tools\\generate_gui_assets.py            # (re)writes the PNG files and src/gameface/styles/icons.css
    python tools\\generate_gui_assets.py --check    # fails if a file is missing or is not in the inventory

Icons are drawn at 4x and reduced with a Lanczos filter, filled with a three-stop metallic gradient and saved as
transparent 48x48 RGBA PNG. Navigation icons come in a muted and an active variant. Result and profit icons use the
same semantic tones as the Python palette fallbacks (victory/profit green, defeat/loss red, draw grey).
"""
import math
import os
import sys

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
sys.path.insert(0, HERE)
import build_wotmod  # noqa: E402

ASSETS = os.path.join(ROOT, 'src', 'gameface', 'assets')
ICONS_CSS = os.path.join(ROOT, 'src', 'gameface', 'styles', 'icons.css')
SIZE = 48
SS = 4

# Metallic gradients: (highlight, light, dark, base). Orange is the Driftkings identity colour.
ORANGE = ((255, 214, 138), (240, 165, 60), (184, 105, 26), (217, 130, 25))
SILVER = ((196, 198, 196), (150, 152, 148), (104, 106, 104), (126, 128, 124))
GREEN = ((190, 226, 160), (145, 189, 112), (96, 138, 68), (119, 154, 81))
RED = ((240, 170, 160), (206, 118, 107), (150, 70, 62), (166, 83, 72))
GREY = ((206, 206, 198), (180, 178, 167), (122, 124, 118), (138, 140, 132))


class Canvas(object):
    """A 48-unit drawing surface: white is ink, black erases; coordinates are in icon units."""

    def __init__(self, size=SIZE):
        self.size = size
        self.mask = Image.new('L', (size * SS, size * SS), 0)
        self.pen = ImageDraw.Draw(self.mask)

    def _p(self, points):
        return [(x * SS, y * SS) for x, y in points]

    def _c(self, value):
        return 255 if value else 0

    def rect(self, x0, y0, x1, y1, ink=True, radius=0):
        box = [x0 * SS, y0 * SS, x1 * SS - 1, y1 * SS - 1]
        if radius:
            self.pen.rounded_rectangle(box, radius=radius * SS, fill=self._c(ink))
        else:
            self.pen.rectangle(box, fill=self._c(ink))

    def poly(self, points, ink=True):
        self.pen.polygon(self._p(points), fill=self._c(ink))

    def circle(self, cx, cy, r, ink=True):
        self.pen.ellipse([(cx - r) * SS, (cy - r) * SS, (cx + r) * SS - 1, (cy + r) * SS - 1], fill=self._c(ink))

    def ellipse(self, x0, y0, x1, y1, ink=True):
        self.pen.ellipse([x0 * SS, y0 * SS, x1 * SS - 1, y1 * SS - 1], fill=self._c(ink))

    def ring(self, cx, cy, outer, inner, ink=True):
        self.circle(cx, cy, outer, ink)
        self.circle(cx, cy, inner, not ink)

    def line(self, x0, y0, x1, y1, width, ink=True):
        self.pen.line(self._p([(x0, y0), (x1, y1)]), fill=self._c(ink), width=int(width * SS))
        for x, y in ((x0, y0), (x1, y1)):   # round caps
            self.circle(x, y, width / 2.0, ink)

    def path(self, points, width, ink=True):
        for first, second in zip(points, points[1:]):
            self.line(first[0], first[1], second[0], second[1], width, ink)

    def pie(self, cx, cy, r, start, end, ink=True):
        self.pen.pieslice([(cx - r) * SS, (cy - r) * SS, (cx + r) * SS - 1, (cy + r) * SS - 1], start, end,
                          fill=self._c(ink))

    def star(self, cx, cy, outer, inner, points, rotation=-90, ink=True):
        pts = []
        for i in range(points * 2):
            radius = outer if i % 2 == 0 else inner
            angle = math.radians(rotation + i * 180.0 / points)
            pts.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
        self.poly(pts, ink)


def metallic(mask, palette, size=SIZE):
    """Fills a mask with a vertical three-stop metallic gradient and a faint top highlight; returns the RGBA image."""
    high, light, dark, base = palette
    stops = [(0.0, high), (0.18, light), (0.52, base), (0.54, dark), (1.0, base)]
    strip = Image.new('RGB', (1, size * SS))
    for y in range(size * SS):
        t = y / float(size * SS - 1)
        for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
            if t0 <= t <= t1:
                k = (t - t0) / (t1 - t0) if t1 > t0 else 0.0
                strip.putpixel((0, y), tuple(int(round(c0[i] + (c1[i] - c0[i]) * k)) for i in range(3)))
                break
    fill = strip.resize((size * SS, size * SS))
    out = Image.new('RGBA', (size * SS, size * SS), (0, 0, 0, 0))
    out.paste(fill, (0, 0), mask)
    return out.resize((size, size), Image.LANCZOS)


def shield(c, scale=1.0):
    pts = [(24, 4), (41, 10), (41, 26), (24, 44), (7, 26), (7, 10)]
    c.poly([(24 + (x - 24) * scale, 24 + (y - 24) * scale) for x, y in pts])


# ---- statistics ------------------------------------------------------------------------------------------------
def stat_battles(c):
    c.line(9, 9, 36, 36, 4.4)
    c.line(39, 9, 12, 36, 4.4)
    c.line(30, 41, 41, 30, 3.4)
    c.line(7, 30, 18, 41, 3.4)
    c.circle(8, 8, 3.2)
    c.circle(40, 8, 3.2)


def stat_victory(c):
    shield(c)
    c.path([(15, 24), (22, 31), (33, 17)], 4.4, ink=False)


def stat_defeat(c):
    shield(c)
    c.line(16, 16, 32, 32, 4.4, ink=False)
    c.line(32, 16, 16, 32, 4.4, ink=False)


def stat_draw(c):
    shield(c)
    c.rect(14, 18, 34, 22.5, ink=False)
    c.rect(14, 27, 34, 31.5, ink=False)


def stat_damage(c):
    c.star(24, 24, 22, 10.5, 9, rotation=-90)
    c.circle(24, 24, 4.2, ink=False)


def stat_received(c):
    shield(c)
    c.path([(26, 6), (20, 19), (28, 24), (21, 42)], 3.6, ink=False)


def stat_ratio(c):
    c.rect(22.5, 8, 25.5, 40)
    c.rect(14, 38, 34, 42, radius=1)
    c.line(7, 14, 41, 14, 3.2)
    c.line(9, 14, 5, 28, 1.8)
    c.line(9, 14, 13, 28, 1.8)
    c.line(39, 14, 35, 24, 1.8)
    c.line(39, 14, 43, 24, 1.8)
    c.pie(9, 27, 7.5, 0, 180)
    c.pie(39, 23, 5.5, 0, 180)


def stat_accuracy(c):
    c.ring(24, 24, 18, 14.5)
    c.ring(24, 24, 10, 6.5)
    c.circle(24, 24, 3)
    for box in ((22.5, 2, 25.5, 11), (22.5, 37, 25.5, 46), (2, 22.5, 11, 25.5), (37, 22.5, 46, 25.5)):
        c.rect(*box)


def stat_penetration(c):
    c.rect(29, 7, 38, 41, radius=1.5)
    c.rect(26, 19.5, 40, 28.5, ink=False)
    c.rect(4, 21.5, 33, 26.5)
    c.poly([(30, 15), (45, 24), (30, 33)])


def stat_frags(c):
    c.circle(24, 20, 15)
    c.rect(15, 26, 33, 40, radius=3)
    c.circle(17.5, 20.5, 4.4, ink=False)
    c.circle(30.5, 20.5, 4.4, ink=False)
    c.poly([(24, 25), (21.2, 30), (26.8, 30)], ink=False)
    for x in (20.5, 24, 27.5):
        c.rect(x - 0.7, 33.5, x + 0.7, 40, ink=False)


def stat_spotting(c):
    c.ellipse(3, 11, 45, 37)
    c.circle(24, 24, 10.5, ink=False)
    c.circle(24, 24, 6.2)
    c.circle(21.5, 21.5, 1.8, ink=False)


def stat_assistance(c):
    c.ring(24, 24, 20, 16.5)
    c.rect(21, 11, 27, 37, radius=1)
    c.rect(11, 21, 37, 27, radius=1)


def stat_survival(c):
    c.circle(16.5, 17, 9.5)
    c.circle(31.5, 17, 9.5)
    c.poly([(7.5, 21), (40.5, 21), (24, 43)])


def stat_xp(c):
    c.star(24, 25, 21, 9, 5)


def stat_rating(c):
    c.path([(9, 20), (24, 9), (39, 20)], 5.2)
    c.path([(9, 31), (24, 20), (39, 31)], 5.2)
    c.path([(9, 42), (24, 31), (39, 42)], 5.2)


# ---- finance ---------------------------------------------------------------------------------------------------
def fin_credits(c):
    for top in (28, 19, 10):
        c.ellipse(7, top, 41, top + 13, ink=False)
        c.ellipse(8.5, top + 1.5, 39.5, top + 11.5)
    c.ellipse(13, 13.5, 35, 21)


def fin_ammunition(c):
    c.poly([(17, 21), (18.5, 12), (24, 4), (29.5, 12), (31, 21)])
    c.rect(17, 20, 31, 41)
    c.rect(17, 28, 31, 30, ink=False)
    c.rect(14.5, 40, 33.5, 44.5, radius=1)


def fin_repairs(c):
    c.line(11, 38, 29, 20, 6.6)
    c.circle(34, 14, 10.5)
    c.poly([(34, 14), (45, 5), (46, 17)], ink=False)
    c.circle(9, 39, 5)
    c.circle(9, 39, 1.8, ink=False)


def fin_consumables(c):
    c.rect(5, 15, 43, 41, radius=4)
    c.rect(17, 7, 31, 15, radius=2)
    c.rect(20.5, 19, 27.5, 37, ink=False)
    c.rect(14.5, 25, 33.5, 31, ink=False)


def fin_expenses(c):
    c.rect(20.5, 5, 27.5, 24)
    c.poly([(10, 22), (38, 22), (24, 38)])
    c.path([(8, 43), (40, 43)], 3.6)


def fin_profit(c):
    c.path([(6, 36), (17, 25), (25, 31), (38, 15)], 4.6)
    c.poly([(30, 9), (43, 7), (41, 21)])


def fin_loss(c):
    c.path([(6, 12), (17, 23), (25, 17), (38, 33)], 4.6)
    c.poly([(30, 39), (43, 41), (41, 27)])


def fin_reserve(c):
    c.ring(24, 21, 11, 6.8)
    c.rect(9, 21, 39, 43, radius=3.5)
    c.circle(24, 29.5, 3.6, ink=False)
    c.rect(22.6, 30, 25.4, 37, ink=False)


def fin_coverage(c):
    c.ring(24, 24, 20, 16.5)
    c.pie(24, 24, 12, -90, 180)


# ---- navigation ------------------------------------------------------------------------------------------------
def nav_overview(c):
    c.rect(6, 27, 15, 41, radius=1.2)
    c.rect(19.5, 17, 28.5, 41, radius=1.2)
    c.rect(33, 7, 42, 41, radius=1.2)
    c.rect(4, 43, 44, 45.5, radius=1)


def nav_vehicles(c):
    c.poly([(5, 31), (43, 31), (39, 41), (9, 41)])
    c.poly([(14, 31), (17, 21), (31, 21), (35, 31)])
    c.rect(31, 24, 46, 27.6, radius=1)
    for x in (13, 21, 29, 36):
        c.circle(x, 36, 2.1, ink=False)


def nav_history(c):
    c.ring(24, 24, 20, 16)
    c.rect(22.2, 11, 25.8, 25.5, radius=1)
    c.rect(22.2, 22.2, 33, 25.8, radius=1)
    c.circle(24, 24, 2.6)


def nav_finance(c):
    c.ring(24, 24, 20, 16)
    c.poly([(24, 10.5), (34.5, 24), (24, 37.5), (13.5, 24)])
    c.poly([(24, 17), (28.5, 24), (24, 31), (19.5, 24)], ink=False)


STATISTICS = (
    ('battles', stat_battles, ORANGE), ('victory', stat_victory, GREEN), ('defeat', stat_defeat, RED),
    ('draw', stat_draw, GREY), ('damage', stat_damage, ORANGE), ('received', stat_received, ORANGE),
    ('ratio', stat_ratio, ORANGE), ('accuracy', stat_accuracy, ORANGE), ('penetration', stat_penetration, ORANGE),
    ('frags', stat_frags, ORANGE), ('spotting', stat_spotting, ORANGE), ('assistance', stat_assistance, ORANGE),
    ('survival', stat_survival, ORANGE), ('xp', stat_xp, ORANGE), ('rating', stat_rating, ORANGE),
)
FINANCE = (
    ('credits', fin_credits, ORANGE), ('ammunition', fin_ammunition, ORANGE), ('repairs', fin_repairs, ORANGE),
    ('consumables', fin_consumables, ORANGE), ('expenses', fin_expenses, RED), ('profit', fin_profit, GREEN),
    ('loss', fin_loss, RED), ('reserve', fin_reserve, SILVER), ('coverage', fin_coverage, ORANGE),
)
NAVIGATION = (('overview', nav_overview), ('vehicles', nav_vehicles), ('history', nav_history), ('finance', nav_finance))


# ---- branding --------------------------------------------------------------------------------------------------
def emblem():
    """64x64: a graphite plate with an orange frame and three ascending bars cut on a diagonal."""
    size = 64
    ss = 4
    big = Image.new('RGBA', (size * ss, size * ss), (0, 0, 0, 0))
    draw = ImageDraw.Draw(big)
    plate = [(6, 2), (58, 2), (62, 6), (62, 58), (58, 62), (6, 62), (2, 58), (2, 6)]
    draw.polygon([(x * ss, y * ss) for x, y in plate], fill=(24, 25, 27, 255))
    mask = Image.new('L', (size * ss, size * ss), 0)
    pen = ImageDraw.Draw(mask)
    pen.polygon([(x * ss, y * ss) for x, y in plate], fill=255)
    inner = Image.new('L', (size * ss, size * ss), 0)
    ImageDraw.Draw(inner).polygon([(x * ss, y * ss) for x, y in
                                   [(8, 5), (56, 5), (59, 8), (59, 56), (56, 59), (8, 59), (5, 56), (5, 8)]], fill=255)
    frame = Image.new('L', (size * ss, size * ss), 0)
    frame.paste(mask, (0, 0))
    frame.paste(0, (0, 0), inner)
    gradient = Image.new('RGB', (1, size * ss))
    for y in range(size * ss):
        t = y / float(size * ss - 1)
        c0, c1 = ((255, 214, 138), (184, 105, 26)) if t < 0.5 else ((184, 105, 26), (240, 165, 60))
        k = t * 2 if t < 0.5 else (t - 0.5) * 2
        gradient.putpixel((0, y), tuple(int(c0[i] + (c1[i] - c0[i]) * k) for i in range(3)))
    gradient = gradient.resize((size * ss, size * ss))
    big.paste(gradient, (0, 0), frame)
    bars = Image.new('L', (size * ss, size * ss), 0)
    pen = ImageDraw.Draw(bars)
    # Three bars, each a parallelogram leaning right; heights ascend.
    for index, (x, height) in enumerate(((14, 16), (27, 28), (40, 40))):
        top = 52 - height
        pen.polygon([(x * ss, 52 * ss), ((x + 9) * ss, 52 * ss), ((x + 16) * ss, top * ss),
                     ((x + 7) * ss, top * ss)], fill=255)
    pen.polygon([(10 * ss, 55 * ss), (54 * ss, 55 * ss), (54 * ss, 57 * ss), (10 * ss, 57 * ss)], fill=255)
    metal = metallic(bars.resize((size * ss, size * ss)), ORANGE, size=size)
    metal = metal.resize((size * ss, size * ss), Image.LANCZOS)
    big.alpha_composite(metal)
    return big.resize((size, size), Image.LANCZOS)


def header_banner():
    """768x44: a muted orange wash on the left, fine diagonal hatching on the right and a metallic top rule."""
    width, height = 768, 44
    ss = 2
    big = Image.new('RGBA', (width * ss, height * ss), (0, 0, 0, 0))
    px = big.load()
    for x in range(width * ss):
        fx = x / float(width * ss - 1)
        wash = max(0.0, 0.16 * (1.0 - fx * 1.6))
        for y in range(height * ss):
            fy = y / float(height * ss - 1)
            px[x, y] = (217, 130, 25, int(255 * wash * (1.0 - 0.5 * fy)))
    draw = ImageDraw.Draw(big)
    for start in range(-height, width, 9):
        x0 = (start + 0) * ss
        # hatching strength grows to the right
        alpha = int(255 * min(0.09, max(0.0, (start / float(width) - 0.35) * 0.18)))
        if alpha > 0:
            draw.line([(x0, height * ss), (x0 + height * ss, 0)], fill=(255, 255, 255, alpha), width=ss)
    rule = Image.new('L', (width * ss, height * ss), 0)
    ImageDraw.Draw(rule).rectangle([0, 0, width * ss, 3 * ss - 1], fill=255)
    ImageDraw.Draw(rule).polygon([(width * ss - 150 * ss, 0), (width * ss, 0), (width * ss, 3 * ss), (width * ss - 156 * ss, 3 * ss)], fill=255)
    gradient = Image.new('RGB', (width * ss, 1))
    for x in range(width * ss):
        t = x / float(width * ss - 1)
        c0, c1 = ((255, 214, 138), (184, 105, 26)) if t < 0.3 else ((184, 105, 26), (240, 165, 60))
        k = t / 0.3 if t < 0.3 else (t - 0.3) / 0.7
        gradient.putpixel((x, 0), tuple(int(c0[i] + (c1[i] - c0[i]) * k) for i in range(3)))
    gradient = gradient.resize((width * ss, height * ss))
    big.paste(gradient, (0, 0), rule)
    ImageDraw.Draw(big).line([(0, height * ss - 1), (width * ss, height * ss - 1)], fill=(255, 255, 255, 22), width=1)
    return big.resize((width, height), Image.LANCZOS)


def card_accent():
    """64x64: three slanted orange rules in the top-right corner, fading toward the card."""
    size, ss = 64, 4
    big = Image.new('RGBA', (size * ss, size * ss), (0, 0, 0, 0))
    draw = ImageDraw.Draw(big)
    for index, (offset, alpha) in enumerate(((0, 210), (8, 140), (16, 80))):
        draw.line([((size - 34 + offset) * ss, 0), (size * ss, (34 - offset) * ss)], fill=(240, 165, 60, alpha),
                  width=3 * ss)
    return big.resize((size, size), Image.LANCZOS)


def build_images():
    images = {}
    for name, drawer, palette in STATISTICS:
        c = Canvas()
        drawer(c)
        images['icons/statistics/%s.png' % name] = metallic(c.mask, palette)
    for name, drawer, palette in FINANCE:
        c = Canvas()
        drawer(c)
        images['icons/finance/%s.png' % name] = metallic(c.mask, palette)
    for name, drawer in NAVIGATION:
        c = Canvas()
        drawer(c)
        images['icons/navigation/%s.png' % name] = metallic(c.mask, SILVER)
        images['icons/navigation/%s_active.png' % name] = metallic(c.mask, ORANGE)
    images['images/branding/emblem.png'] = emblem()
    images['images/branding/header_banner.png'] = header_banner()
    images['images/branding/card_accent.png'] = card_accent()
    return images


def icon_rules():
    """The icon class to file mapping used by styles/icons.css and by the JS ICON_NAMES table."""
    rules = []
    for name, _drawer in NAVIGATION:
        rules.append(('nav-' + name, 'icons/navigation/%s.png' % name))
        rules.append(('nav-%s-active' % name, 'icons/navigation/%s_active.png' % name))
    for name, _d, _p in STATISTICS:
        rules.append(('stat-' + name, 'icons/statistics/%s.png' % name))
    for name, _d, _p in FINANCE:
        rules.append(('fin-' + name, 'icons/finance/%s.png' % name))
    rules.append(('brand-emblem', 'images/branding/emblem.png'))
    return rules


def css_text():
    base = 'coui://' + build_wotmod.GAMEFACE_ARCHIVE + build_wotmod.GUI_IMAGE_ROOT
    lines = ['/* Generated by tools/generate_gui_assets.py. Do not edit. Local packaged images only (coui://), no remote requests.',
             ' * One rule per icon: the class name is dss-ico-<name>; the image is a transparent PNG drawn as a background. */']
    for name, rel in icon_rules():
        lines.append(".dss-ico-%s { background-image: url('%s%s'); }" % (name, base, rel))
    lines.append(".dss-banner { background-image: url('%simages/branding/header_banner.png'); }" % base)
    lines.append(".dss-accent { background-image: url('%simages/branding/card_accent.png'); }" % base)
    return '\n'.join(lines) + '\n'


def main(argv):
    images = build_images()
    names = set(images)
    if names != set(build_wotmod.GUI_IMAGE_NAMES):
        raise SystemExit('inventory mismatch: drawn-not-listed=%s listed-not-drawn=%s' % (
            sorted(names - set(build_wotmod.GUI_IMAGE_NAMES)), sorted(set(build_wotmod.GUI_IMAGE_NAMES) - names)))
    if '--check' in argv:
        problems = build_wotmod.gui_image_problems()
        print('\n'.join(problems) or 'image inventory ok')
        return 1 if problems else 0
    for rel in sorted(images):
        path = os.path.join(ASSETS, *rel.split('/'))
        if not os.path.isdir(os.path.dirname(path)):
            os.makedirs(os.path.dirname(path))
        images[rel].save(path, format='PNG', optimize=True)
    with open(ICONS_CSS, 'w', newline='\n') as handle:
        handle.write(css_text())
    total = sum(os.path.getsize(os.path.join(ASSETS, *rel.split('/'))) for rel in images)
    print('wrote %d images (%d bytes) and styles/icons.css' % (len(images), total))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
