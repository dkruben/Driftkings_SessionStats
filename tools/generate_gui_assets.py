# -*- coding: utf-8 -*-
"""Draws the SessionStats graphical assets (Phase 14C, refined): the icon family, the DK emblem and two branding images.

Development tool only (Python 3 with Pillow). It is not part of the package and the build never runs it: the PNG files it
writes under src/gameface/assets are committed sources, listed explicitly in tools/build_wotmod.py (GUI_IMAGE_NAMES).
Every shape is drawn here from primitives (lines, polygons, circles, gradients), so the artwork is original to this project
and has no third-party source.

    python tools\\generate_gui_assets.py            # (re)writes the PNG files and src/gameface/styles/icons.css
    python tools\\generate_gui_assets.py --check    # fails if a file is missing or is not in the inventory

Style: thin, consistent outlines. Each icon has two layers: a primary layer (off-white to silver stroke) and an accent layer
(metallic orange; green for victory/profit, red for defeat/loss/expenses). Navigation icons come in a muted variant (grey, no
accent) and an active variant (off-white with the orange accent). Icons are drawn at 4x and reduced with a Lanczos filter to
transparent 48x48 RGBA PNG, to read at 16-24 rendered units.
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
W = 2.8   # primary stroke width in icon units

# Gradients: (top, bottom).
OFFWHITE = ((250, 249, 244), (176, 178, 176))
GREYED = ((168, 170, 168), (112, 114, 112))
ORANGE = ((255, 206, 120), (214, 122, 24))
GREEN = ((178, 226, 142), (104, 160, 72))
RED = ((244, 160, 148), (196, 84, 72))
MUTED = ((150, 152, 150), (104, 106, 104))


class Canvas(object):
    """A 48-unit drawing surface with two layers: `ink` (primary) and `acc` (accent). White is ink, black erases."""

    def __init__(self):
        self.layers = {
            False: Image.new('L', (SIZE * SS, SIZE * SS), 0),
            True: Image.new('L', (SIZE * SS, SIZE * SS), 0),
        }
        self.pens = dict((key, ImageDraw.Draw(image)) for key, image in self.layers.items())

    def _p(self, points):
        return [(x * SS, y * SS) for x, y in points]

    def line(self, x0, y0, x1, y1, width=W, acc=False, ink=True):
        pen = self.pens[acc]
        fill = 255 if ink else 0
        pen.line(self._p([(x0, y0), (x1, y1)]), fill=fill, width=int(width * SS))
        for x, y in ((x0, y0), (x1, y1)):
            r = width / 2.0
            pen.ellipse([(x - r) * SS, (y - r) * SS, (x + r) * SS - 1, (y + r) * SS - 1], fill=fill)

    def path(self, points, width=W, acc=False, closed=False, ink=True):
        pts = list(points) + ([points[0]] if closed else [])
        for first, second in zip(pts, pts[1:]):
            self.line(first[0], first[1], second[0], second[1], width, acc, ink)

    def fill_poly(self, points, acc=False, ink=True):
        self.pens[acc].polygon(self._p(points), fill=255 if ink else 0)

    def disc(self, cx, cy, r, acc=False, ink=True):
        self.pens[acc].ellipse([(cx - r) * SS, (cy - r) * SS, (cx + r) * SS - 1, (cy + r) * SS - 1],
                               fill=255 if ink else 0)

    def ring(self, cx, cy, r, width=W, acc=False):
        self.disc(cx, cy, r + width / 2.0, acc)
        self.disc(cx, cy, r - width / 2.0, acc, ink=False)

    def ellipse_outline(self, x0, y0, x1, y1, width=W, acc=False):
        pen = self.pens[acc]
        pen.ellipse([x0 * SS, y0 * SS, x1 * SS - 1, y1 * SS - 1], fill=255)
        pen.ellipse([(x0 + width) * SS, (y0 + width) * SS, (x1 - width) * SS - 1, (y1 - width) * SS - 1], fill=0)

    def rect_outline(self, x0, y0, x1, y1, width=W, acc=False, radius=2.0):
        pen = self.pens[acc]
        pen.rounded_rectangle([x0 * SS, y0 * SS, x1 * SS - 1, y1 * SS - 1], radius=radius * SS, fill=255)
        pen.rounded_rectangle([(x0 + width) * SS, (y0 + width) * SS, (x1 - width) * SS - 1, (y1 - width) * SS - 1],
                              radius=max(0, radius - width) * SS, fill=0)

    def rect(self, x0, y0, x1, y1, acc=False, ink=True, radius=0.0):
        self.pens[acc].rounded_rectangle([x0 * SS, y0 * SS, x1 * SS - 1, y1 * SS - 1], radius=radius * SS,
                                         fill=255 if ink else 0)

    def erase(self, x0, y0, x1, y1):
        for acc in (False, True):
            self.pens[acc].rectangle([x0 * SS, y0 * SS, x1 * SS - 1, y1 * SS - 1], fill=0)

    def pie(self, cx, cy, r, start, end, acc=True):
        self.pens[acc].pieslice([(cx - r) * SS, (cy - r) * SS, (cx + r) * SS - 1, (cy + r) * SS - 1], start, end, fill=255)


def gradient_layer(mask, colors, size):
    top, bottom = colors
    strip = Image.new('RGB', (1, mask.height))
    for y in range(mask.height):
        t = y / float(mask.height - 1)
        strip.putpixel((0, y), tuple(int(round(top[i] + (bottom[i] - top[i]) * t)) for i in range(3)))
    layer = Image.new('RGBA', mask.size, (0, 0, 0, 0))
    layer.paste(strip.resize(mask.size), (0, 0), mask)
    return layer


def compose(canvas, primary, accent):
    out = Image.new('RGBA', (SIZE * SS, SIZE * SS), (0, 0, 0, 0))
    out.alpha_composite(gradient_layer(canvas.layers[False], primary, SIZE))
    out.alpha_composite(gradient_layer(canvas.layers[True], accent, SIZE))
    return out.resize((SIZE, SIZE), Image.LANCZOS)


def star_points(cx, cy, outer, inner, points, rotation=-90):
    pts = []
    for i in range(points * 2):
        radius = outer if i % 2 == 0 else inner
        angle = math.radians(rotation + i * 180.0 / points)
        pts.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    return pts


def shield_points(scale=1.0, cx=24, cy=24):
    base = [(24, 5), (40, 11), (40, 26), (24, 43), (8, 26), (8, 11)]
    return [(cx + (x - 24) * scale, cy + (y - 24) * scale) for x, y in base]


def heart_points(cx=24, cy=24, scale=1.0):
    pts = []
    for i in range(72):
        t = 2 * math.pi * i / 72.0
        x = 16 * math.sin(t) ** 3
        y = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
        pts.append((cx + x * 1.2 * scale, cy + 1 + y * 1.2 * scale))
    return pts


# ---- statistics ------------------------------------------------------------------------------------------------
def stat_battles(c):
    c.line(8, 8, 34, 34)
    c.line(40, 8, 14, 34)
    c.line(28, 38, 40, 26, acc=True)
    c.line(8, 26, 20, 38, acc=True)
    c.line(34, 34, 41, 41)
    c.line(14, 34, 7, 41)


def stat_victory(c):
    c.path(shield_points(), closed=True)
    c.path([(16, 24), (22, 30), (33, 17)], width=3.6, acc=True)


def stat_defeat(c):
    c.path(shield_points(), closed=True)
    c.line(17, 17, 31, 31, width=3.4, acc=True)
    c.line(31, 17, 17, 31, width=3.4, acc=True)


def stat_draw(c):
    # Two interlocked rings with a centre bar: a shared outcome, clearly unlike the shield family.
    c.ring(17, 24, 11)
    c.ring(31, 24, 11)
    c.line(19, 24, 29, 24, width=3.2, acc=True)


def stat_damage(c):
    c.path(star_points(24, 24, 21, 11, 8), closed=True)
    c.disc(24, 24, 4.4, acc=True)


def stat_received(c):
    c.path(shield_points(), closed=True)
    c.path([(27, 9), (21, 21), (28, 26), (22, 40)], width=3.2, acc=True)


def stat_ratio(c):
    # Opposed arrows: damage dealt (accent, to the right) against damage received (primary, to the left).
    c.line(6, 16, 40, 16, acc=True)
    c.path([(33, 9), (41, 16), (33, 23)], acc=True)
    c.line(42, 33, 8, 33)
    c.path([(15, 26), (7, 33), (15, 40)])


def stat_accuracy(c):
    c.ring(24, 24, 15)
    c.ring(24, 24, 7)
    c.disc(24, 24, 2.6, acc=True)
    for box in ((23, 3, 25, 11), (23, 37, 25, 45), (3, 23, 11, 25), (37, 23, 45, 25)):
        c.rect(*box, acc=True)


def stat_penetration(c):
    # A plate in section with a bolt that goes straight through it and a spray of fragments on the far side.
    c.rect_outline(21, 6, 31, 42, radius=2.0)
    c.erase(19, 20, 33, 28)
    c.line(4, 24, 36, 24, width=3.2, acc=True)
    c.path([(31, 17), (39, 24), (31, 31)], width=3.2, acc=True)
    c.line(36, 12, 42, 8)
    c.line(38, 24, 45, 24)
    c.line(36, 36, 42, 40)


def stat_frags(c):
    c.ring(24, 20, 12)
    c.rect_outline(16, 30, 32, 42, width=2.6, radius=2.5)
    c.disc(19, 20, 3.4, acc=True)
    c.disc(29, 20, 3.4, acc=True)
    c.line(24, 29, 24, 41, width=2.2)


def stat_spotting(c):
    c.ellipse_outline(3, 11, 45, 37)
    c.ring(24, 24, 7)
    c.disc(24, 24, 3.4, acc=True)


def stat_assistance(c):
    c.ring(24, 24, 18)
    c.line(24, 14, 24, 34, width=3.6, acc=True)
    c.line(14, 24, 34, 24, width=3.6, acc=True)


def stat_survival(c):
    c.path(heart_points(), closed=True)
    c.path([(10, 25), (19, 25), (22, 18), (26, 31), (29, 25), (38, 25)], width=2.6, acc=True)


def stat_xp(c):
    c.path(star_points(24, 25, 20, 9, 5), closed=True)
    c.fill_poly(star_points(24, 25, 8.5, 3.6, 5), acc=True)


def stat_rating(c):
    c.path([(9, 36), (24, 25), (39, 36)])
    c.path([(9, 26), (24, 15), (39, 26)])
    c.path([(9, 16), (24, 5), (39, 16)], acc=True)


# ---- finance ---------------------------------------------------------------------------------------------------
def fin_credits(c):
    c.ellipse_outline(7, 30, 41, 42)
    c.ellipse_outline(7, 21, 41, 33)
    c.ellipse_outline(7, 12, 41, 24, acc=True)


def fin_ammunition(c):
    c.path([(17, 22), (18, 13), (24, 5), (30, 13), (31, 22)], closed=False)
    c.path([(17, 22), (17, 41), (31, 41), (31, 22)])
    c.line(17, 31, 31, 31, acc=True)
    c.line(14, 44, 34, 44)


def fin_repairs(c):
    c.line(11, 38, 28, 21, width=3.6)
    c.ring(33, 15, 8, acc=True)
    c.fill_poly([(33, 15), (46, 4), (47, 20)], acc=True, ink=False)
    c.ring(9, 40, 3.6)


def fin_consumables(c):
    c.rect_outline(5, 15, 43, 42, radius=4)
    c.rect_outline(17, 7, 31, 16, width=2.6, radius=2)
    c.line(24, 21, 24, 36, width=3.6, acc=True)
    c.line(16.5, 28.5, 31.5, 28.5, width=3.6, acc=True)


def fin_expenses(c):
    c.line(24, 5, 24, 26, width=3.4, acc=True)
    c.path([(14, 19), (24, 29), (34, 19)], width=3.4, acc=True)
    c.path([(7, 31), (7, 42), (41, 42), (41, 31)])


def fin_profit(c):
    c.path([(6, 6), (6, 42), (44, 42)])
    c.path([(12, 34), (21, 25), (28, 30), (41, 13)], width=3.4, acc=True)
    c.path([(32, 12), (41, 12), (41, 21)], width=3.2, acc=True)


def fin_loss(c):
    c.path([(6, 6), (6, 42), (44, 42)])
    c.path([(12, 14), (21, 23), (28, 18), (41, 35)], width=3.4, acc=True)
    c.path([(32, 36), (41, 36), (41, 27)], width=3.2, acc=True)


def fin_reserve(c):
    c.path([(15, 21), (15, 15), (19, 9), (29, 9), (33, 15), (33, 21)])
    c.rect_outline(9, 21, 39, 43, radius=4)
    c.disc(24, 31, 3.2, acc=True)
    c.line(24, 31, 24, 37, width=2.8, acc=True)


def fin_coverage(c):
    c.ring(24, 24, 18)
    c.pie(24, 24, 12, -90, 180)


# ---- navigation ------------------------------------------------------------------------------------------------
def nav_overview(c):
    c.rect_outline(6, 27, 15, 42, width=2.6, radius=1.5)
    c.rect_outline(19.5, 18, 28.5, 42, width=2.6, radius=1.5)
    c.rect(33, 8, 42, 42, acc=True, radius=1.5)
    c.line(4, 45, 44, 45, width=2.4)


def nav_vehicles(c):
    c.path([(5, 32), (43, 32), (39, 42), (9, 42)], closed=True)
    c.path([(13, 32), (16, 22), (31, 22), (35, 32)])
    c.line(31, 26, 46, 26, width=3.2, acc=True)
    for x in (14, 22, 30):
        c.ring(x, 37, 1.6, width=2.0)


def nav_finance(c):
    fin_credits(c)


def nav_history(c):
    c.rect_outline(6, 10, 42, 43, radius=4)
    c.line(6, 19, 42, 19, width=2.6)
    c.line(15, 5, 15, 13, width=3.2, acc=True)
    c.line(33, 5, 33, 13, width=3.2, acc=True)
    c.rect(14, 26, 22, 34, acc=True, radius=1.5)


STATISTICS = (
    ('battles', stat_battles, ORANGE), ('victory', stat_victory, GREEN), ('defeat', stat_defeat, RED),
    ('draw', stat_draw, ORANGE), ('damage', stat_damage, ORANGE), ('received', stat_received, ORANGE),
    ('ratio', stat_ratio, ORANGE), ('accuracy', stat_accuracy, ORANGE), ('penetration', stat_penetration, ORANGE),
    ('frags', stat_frags, ORANGE), ('spotting', stat_spotting, ORANGE), ('assistance', stat_assistance, ORANGE),
    ('survival', stat_survival, ORANGE), ('xp', stat_xp, ORANGE), ('rating', stat_rating, ORANGE),
)
FINANCE = (
    ('credits', fin_credits, ORANGE), ('ammunition', fin_ammunition, ORANGE), ('repairs', fin_repairs, ORANGE),
    ('consumables', fin_consumables, ORANGE), ('expenses', fin_expenses, RED), ('profit', fin_profit, GREEN),
    ('loss', fin_loss, RED), ('reserve', fin_reserve, ORANGE), ('coverage', fin_coverage, ORANGE),
)
NAVIGATION = (('overview', nav_overview), ('vehicles', nav_vehicles), ('finance', nav_finance), ('history', nav_history))


# ---- branding --------------------------------------------------------------------------------------------------
def emblem():
    """72x40: the DK slash mark. Two italic letters built from strokes and sheared, in metallic orange, with a silver
    speed slash under them."""
    width, height, ss = 72, 40, 4
    mask = Image.new('L', (width * ss, height * ss), 0)
    pen = ImageDraw.Draw(mask)

    def stroke(points, w):
        for first, second in zip(points, points[1:]):
            pen.line([(first[0] * ss, first[1] * ss), (second[0] * ss, second[1] * ss)], fill=255, width=int(w * ss))
            for x, y in (first, second):
                pen.ellipse([(x - w / 2.0) * ss, (y - w / 2.0) * ss, (x + w / 2.0) * ss, (y + w / 2.0) * ss], fill=255)

    stroke([(9, 7), (9, 29)], 7)                                   # D stem
    stroke([(9, 7), (21, 7), (28, 13), (28, 23), (21, 29), (9, 29)], 6.4)   # D bowl
    stroke([(40, 7), (40, 29)], 7)                                 # K stem
    stroke([(58, 7), (42, 18), (58, 29)], 6.6)                     # K arms
    shear = 0.34
    mask = mask.transform(mask.size, Image.AFFINE, (1, shear, -shear * height * ss * 0.5, 0, 1, 0), Image.BICUBIC)
    top, bottom = ORANGE
    strip = Image.new('RGB', (1, height * ss))
    for y in range(height * ss):
        t = y / float(height * ss - 1)
        k = t * 1.0
        strip.putpixel((0, y), tuple(int(round(top[i] + (bottom[i] - top[i]) * k)) for i in range(3)))
    out = Image.new('RGBA', mask.size, (0, 0, 0, 0))
    out.paste(strip.resize(mask.size), (0, 0), mask)
    slash = Image.new('L', mask.size, 0)
    ImageDraw.Draw(slash).polygon([(4 * ss, 37 * ss), (68 * ss, 37 * ss), (72 * ss, 34 * ss), (8 * ss, 34 * ss)], fill=255)
    out.alpha_composite(gradient_layer(slash, OFFWHITE, SIZE))
    return out.resize((width, height), Image.LANCZOS)


def header_banner():
    """768x44: a soft orange wash on the left, two broad diagonal metallic streaks, fine hatching and a metallic top rule."""
    width, height, ss = 768, 44, 2
    big = Image.new('RGBA', (width * ss, height * ss), (0, 0, 0, 0))
    px = big.load()
    for x in range(width * ss):
        fx = x / float(width * ss - 1)
        wash = max(0.0, 0.12 * (1.0 - fx * 1.7))
        for y in range(height * ss):
            fy = y / float(height * ss - 1)
            px[x, y] = (217, 130, 25, int(255 * wash * (1.0 - 0.5 * fy)))
    streaks = Image.new('RGBA', big.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(streaks)
    for x0, span, alpha in ((470, 46, 62), (548, 16, 48), (578, 7, 70)):
        sd.polygon([((x0 + 30) * ss, 0), ((x0 + 30 + span) * ss, 0), ((x0 - 20 + span) * ss, height * ss),
                    ((x0 - 20) * ss, height * ss)], fill=(240, 150, 40, alpha))
    big.alpha_composite(streaks)
    draw = ImageDraw.Draw(big)
    for start in range(-height, width, 10):
        alpha = int(255 * min(0.07, max(0.0, (start / float(width) - 0.45) * 0.14)))
        if alpha > 0:
            draw.line([(start * ss, height * ss), ((start + height) * ss, 0)], fill=(255, 255, 255, alpha), width=ss)
    rule = Image.new('L', big.size, 0)
    ImageDraw.Draw(rule).rectangle([0, 0, width * ss, 2 * ss - 1], fill=255)
    gradient = Image.new('RGB', (width * ss, 1))
    for x in range(width * ss):
        t = x / float(width * ss - 1)
        c0, c1 = ((255, 214, 138), (184, 105, 26)) if t < 0.3 else ((184, 105, 26), (240, 165, 60))
        k = t / 0.3 if t < 0.3 else (t - 0.3) / 0.7
        gradient.putpixel((x, 0), tuple(int(c0[i] + (c1[i] - c0[i]) * k) for i in range(3)))
    big.paste(gradient.resize(big.size), (0, 0), rule)
    ImageDraw.Draw(big).line([(0, height * ss - 1), (width * ss, height * ss - 1)], fill=(255, 255, 255, 22), width=1)
    return big.resize((width, height), Image.LANCZOS)


def card_accent():
    """64x64: two slanted metallic rules in the top-right corner, fading toward the card."""
    size, ss = 64, 4
    big = Image.new('RGBA', (size * ss, size * ss), (0, 0, 0, 0))
    draw = ImageDraw.Draw(big)
    for offset, alpha, width in ((0, 200, 2), (7, 120, 2), (13, 70, 1)):
        draw.line([((size - 34 + offset) * ss, 0), (size * ss, (34 - offset) * ss)], fill=(240, 165, 60, alpha),
                  width=width * ss)
    return big.resize((size, size), Image.LANCZOS)


def build_images():
    images = {}
    for name, drawer, accent in STATISTICS:
        c = Canvas()
        drawer(c)
        images['icons/statistics/%s.png' % name] = compose(c, OFFWHITE, accent)
    for name, drawer, accent in FINANCE:
        c = Canvas()
        drawer(c)
        images['icons/finance/%s.png' % name] = compose(c, OFFWHITE, accent)
    for name, drawer in NAVIGATION:
        c = Canvas()
        drawer(c)
        images['icons/navigation/%s.png' % name] = compose(c, GREYED, MUTED)
        images['icons/navigation/%s_active.png' % name] = compose(c, OFFWHITE, ORANGE)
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
