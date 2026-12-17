#!/usr/bin/env python3
"""Brewed to Perfection: a sleepy owl barista's first latte art.

Stdlib-only storybook illustration. Renders at 2x with a tiny scanline
rasteriser, box-downscales to 1024x1024, and writes a PNG via zlib/struct.
"""
import math
import os
import struct
import zlib

SS = 2                 # supersampling factor
W = H = 1024 * SS      # internal canvas

# ---------------------------------------------------------------- palette
INK      = (74, 44, 32, 255)     # warm dark-brown outline
CREAM    = (255, 243, 222, 255)
PAPER    = (255, 250, 238, 255)
PEACH    = (250, 205, 160, 255)
BROWN    = (169, 113, 75, 255)   # owl feathers
BROWN_D  = (128, 79, 50, 255)
BROWN_L  = (205, 155, 105, 255)
TEAL     = (38, 128, 128, 255)
TEAL_D   = (24, 92, 98, 255)
TEAL_L   = (96, 178, 170, 255)
TERRA    = (205, 102, 66, 255)
ORANGE   = (240, 150, 55, 255)
PINK     = (244, 150, 140, 160)
COFFEE   = (92, 52, 30, 255)
COFFEE_L = (150, 95, 52, 255)
CREMA    = (216, 164, 102, 255)
MILK     = (255, 248, 230, 255)
STEEL    = (196, 205, 212, 255)
STEEL_D  = (128, 142, 152, 255)
WOOD     = (146, 92, 56, 255)
WOOD_D   = (110, 66, 40, 255)
WOOD_L   = (190, 132, 84, 255)
LEAF     = (86, 150, 92, 255)
GOLD     = (250, 196, 84, 255)
WHITE    = (255, 255, 255, 255)


def rgba(c, a):
    return (c[0], c[1], c[2], a)


class Canvas:
    def __init__(self):
        self.px = bytearray(W * H * 3)

    # -- low level span fill (internal coords, colour may have alpha) --
    def span(self, y, x0, x1, c):
        if y < 0 or y >= H:
            return
        x0 = max(0, x0); x1 = min(W - 1, x1)
        if x1 < x0:
            return
        a = c[3]
        base = (y * W + x0) * 3
        n = x1 - x0 + 1
        if a >= 255:
            self.px[base:base + n * 3] = bytes(c[:3]) * n
        elif a > 0:
            ia = 255 - a
            r, g, b = c[0], c[1], c[2]
            px = self.px
            for i in range(base, base + n * 3, 3):
                px[i]     = (r * a + px[i] * ia) // 255
                px[i + 1] = (g * a + px[i + 1] * ia) // 255
                px[i + 2] = (b * a + px[i + 2] * ia) // 255

    # -- shapes, all in 1024-space coordinates --
    def rect(self, x, y, w, h, c):
        x0, y0 = int(x * SS), int(y * SS)
        x1, y1 = int((x + w) * SS) - 1, int((y + h) * SS) - 1
        for yy in range(y0, y1 + 1):
            self.span(yy, x0, x1, c)

    def ellipse(self, cx, cy, rx, ry, c):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        y0, y1 = int(cy - ry), int(cy + ry)
        for yy in range(y0, y1 + 1):
            t = (yy + 0.5 - cy) / ry
            if abs(t) >= 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self.span(yy, int(cx - dx), int(cx + dx), c)

    def circle(self, cx, cy, r, c):
        self.ellipse(cx, cy, r, r, c)

    def poly(self, pts, c):
        p = [(x * SS, y * SS) for x, y in pts]
        ys = [q[1] for q in p]
        y0, y1 = int(min(ys)), int(max(ys))
        n = len(p)
        for yy in range(y0, y1 + 1):
            yc = yy + 0.5
            xs = []
            for i in range(n):
                x1, y1e = p[i]
                x2, y2e = p[(i + 1) % n]
                if (y1e <= yc < y2e) or (y2e <= yc < y1e):
                    xs.append(x1 + (yc - y1e) * (x2 - x1) / (y2e - y1e))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(yy, int(xs[i]), int(xs[i + 1]), c)

    def rrect(self, x, y, w, h, r, c):
        self.rect(x + r, y, w - 2 * r, h, c)
        self.rect(x, y + r, w, h - 2 * r, c)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, c)

    def line(self, x1, y1, x2, y2, w, c):
        """Thick segment: quad plus round caps."""
        dx, dy = x2 - x1, y2 - y1
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / ln * w / 2, dx / ln * w / 2
        self.poly([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                   (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], c)
        self.circle(x1, y1, w / 2, c)
        self.circle(x2, y2, w / 2, c)

    def path(self, pts, w, c):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], w, c)

    def curve(self, p0, p1, p2, w, c, steps=28, w_end=None):
        """Quadratic bezier stroke, optionally tapering to w_end."""
        prev = None
        for i in range(steps + 1):
            t = i / steps
            x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
            y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
            ww = w if w_end is None else w + (w_end - w) * t
            if prev is not None:
                self.line(prev[0], prev[1], x, y, ww, c)
            prev = (x, y)

    def arc(self, cx, cy, rx, ry, a0, a1, w, c, steps=40):
        pts = [(cx + rx * math.cos(a0 + (a1 - a0) * i / steps),
                cy + ry * math.sin(a0 + (a1 - a0) * i / steps))
               for i in range(steps + 1)]
        self.path(pts, w, c)

    def outline_ellipse(self, cx, cy, rx, ry, w, c):
        self.arc(cx, cy, rx, ry, 0, 2 * math.pi, w, c, steps=72)


def heart_pts(cx, cy, sx, sy, lopsided=1.0, bend=0.0, rot=0.0):
    """Parametric heart; lopsided stretches the left lobe, bend curls the tip."""
    pts = []
    cr, sr = math.cos(rot), math.sin(rot)
    for i in range(90):
        t = 2 * math.pi * i / 90
        x = 16 * math.sin(t) ** 3
        y = (13 * math.cos(t) - 5 * math.cos(2 * t)
             - 2 * math.cos(3 * t) - math.cos(4 * t))
        if x < 0:
            x *= lopsided
        else:
            x *= 2.0 - lopsided if lopsided > 1 else 1.0
        # tip (bottom, y very negative in maths coords) bends sideways
        tip = max(0.0, (-y - 4) / 13.0)
        x += bend * tip * tip * 16
        px, py = x * sx, -y * sy
        pts.append((cx + px * cr - py * sr, cy + px * sr + py * cr))
    return pts


def star(cv, cx, cy, r, c):
    pts = []
    for i in range(8):
        ang = math.pi / 4 * i - math.pi / 2
        rad = r if i % 2 == 0 else r * 0.32
        pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    cv.poly(pts, c)


def draw():
    cv = Canvas()

    # ---------------------------------------------------------- wall
    top, bot = (252, 226, 185), (246, 190, 148)
    for yy in range(H):
        t = yy / H
        c = tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)) + (255,)
        cv.span(yy, 0, W - 1, c)
    # soft sun glow upper left
    for r, a in ((430, 14), (330, 18), (240, 24)):
        cv.circle(300, 250, r, rgba((255, 240, 200), a))

    # ---------------------------------------------------------- arched window
    wx, wy, ww, wh = 78, 96, 372, 478          # arch top is a semicircle
    arch = []
    for i in range(33):
        ang = math.pi - math.pi * i / 32
        arch.append((wx + ww / 2 + ww / 2 * math.cos(ang),
                     wy + ww / 2 - ww / 2 * math.sin(ang)))
    arch += [(wx + ww, wy + wh), (wx, wy + wh)]
    cv.poly(arch, (255, 214, 160, 255))                       # dawn sky
    cv.circle(wx + 118, wy + 300, 62, rgba(GOLD, 90))         # sun halo
    cv.circle(wx + 118, wy + 300, 44, GOLD)                   # sun
    cv.poly([(wx + 6, wy + 400), (wx + 150, wy + 322),
             (wx + 300, wy + 392), (wx + ww - 6, wy + 348),
             (wx + ww - 6, wy + wh - 4), (wx + 6, wy + wh - 4)],
            rgba((196, 140, 110), 255))                       # far hills
    cv.poly([(wx + 6, wy + 448), (wx + 190, wy + 386),
             (wx + ww - 6, wy + 440), (wx + ww - 6, wy + wh - 4),
             (wx + 6, wy + wh - 4)], rgba((150, 104, 84), 255))
    # little birds
    for bx, by, s in ((398, 178, 13), (356, 140, 9)):
        cv.arc(bx - s, by, s, s * 0.62, math.pi * 1.08, math.pi * 1.92, 4, INK)
        cv.arc(bx + s, by, s, s * 0.62, math.pi * 1.08, math.pi * 1.92, 4, INK)
    # frame + mullions
    cv.path(arch + [arch[0]], 13, WOOD_D)
    cv.line(wx + ww / 2, wy + 8, wx + ww / 2, wy + wh, 9, WOOD_D)
    cv.line(wx + 6, wy + 292, wx + ww - 6, wy + 292, 9, WOOD_D)
    cv.rrect(wx - 14, wy + wh - 6, ww + 28, 24, 9, WOOD)      # sill
    cv.path([(wx - 14, wy + wh + 18), (wx + ww + 14, wy + wh + 18)], 5, INK)

    # ---------------------------------------------------------- menu board
    mx, my, mw, mh = 648, 84, 302, 252
    cv.rrect(mx - 8, my - 8, mw + 16, mh + 16, 18, WOOD_D)
    cv.rrect(mx, my, mw, mh, 14, (43, 74, 72, 255))
    chalk = rgba((240, 246, 235), 235)
    cv.poly(heart_pts(mx + 62, my + 58, 1.7, 1.7), chalk)     # chalk heart
    cv.line(mx + 108, my + 46, mx + 252, my + 46, 9, chalk)   # title line
    cv.line(mx + 108, my + 72, mx + 208, my + 72, 7, rgba(chalk, 170))
    for i, ln in enumerate((218, 178, 232, 150)):
        y = my + 122 + i * 34
        cv.circle(mx + 40, y, 6, rgba(GOLD, 255))
        cv.line(mx + 62, y, mx + 62 + ln, y, 7, rgba(chalk, 205))
        cv.line(mx + mw - 44, y, mx + mw - 24, y, 7, rgba(chalk, 205))
    # shelf with jars under the board
    cv.rrect(636, 392, 330, 16, 6, WOOD)
    cv.path([(636, 408), (966, 408)], 4, INK)
    for jx, jc, jh in ((668, TERRA, 52), (736, TEAL_L, 66),
                       (812, GOLD, 46), (884, (214, 120, 130, 255), 58)):
        cv.rrect(jx, 392 - jh, 46, jh, 9, jc)
        cv.rrect(jx + 4, 392 - jh - 12, 38, 14, 6, WOOD_D)
        cv.ellipse(jx + 23, 392 - jh / 2, 11, 13, rgba(CREAM, 200))

    # ---------------------------------------------------------- string lights
    for p0, p1, p2 in (((-10, 26), (270, 128), (545, 30)),
                       ((545, 30), (790, 122), (1034, 22))):
        cv.curve(p0, p1, p2, 4, rgba(INK, 200))
        for i in range(1, 8):
            t = i / 8
            x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
            y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
            cv.line(x, y, x, y + 16, 4, INK)
            cv.circle(x, y + 30, 21, rgba(GOLD, 70))
            cv.circle(x, y + 30, 12, (255, 214, 120, 255))
            cv.circle(x - 4, y + 25, 4, WHITE)

    # ---------------------------------------------------------- counter
    cv.rect(0, 706, 1024, 318, WOOD)
    for i in range(9):                                        # plank seams
        x = 64 + i * 112
        cv.line(x, 742, x, 1024, 5, rgba(WOOD_D, 160))
    for i in range(9):                                        # plank knots
        cv.ellipse(112 + i * 112, 880 + (i % 3) * 44, 9, 13, rgba(WOOD_D, 90))
    cv.rect(0, 688, 1024, 46, WOOD_L)                         # counter top
    cv.line(0, 688, 1024, 688, 6, INK)
    cv.line(0, 734, 1024, 734, 6, rgba(INK, 170))
    for i in range(6):                                        # top grain
        cv.line(30 + i * 170, 706 + (i % 2) * 10, 150 + i * 170,
                706 + (i % 2) * 10, 4, rgba(WOOD_D, 110))

    # bunting swags on the counter front
    bunt = [TERRA, GOLD, TEAL_L, (214, 120, 130, 255), CREAM]
    for sx0, sx1 in ((16, 452), (452, 1008)):
        cv.curve((sx0, 756), ((sx0 + sx1) / 2, 836), (sx1, 756), 4,
                 rgba(INK, 170))
        for i in range(7):
            t0, t1 = (i + 0.12) / 7, (i + 0.88) / 7
            def bp(t, a=sx0, b=sx1):
                return ((1 - t) ** 2 * a + 2 * (1 - t) * t * (a + b) / 2 + t * t * b,
                        (1 - t) ** 2 * 756 + 2 * (1 - t) * t * 836 + t * t * 756)
            (ax, ay), (bx3, by3) = bp(t0), bp(t1)
            cv.poly([(ax, ay), (bx3, by3), ((ax + bx3) / 2, max(ay, by3) + 52)],
                    bunt[i % len(bunt)])


    # soft shadows on the counter
    cv.ellipse(352, 700, 196, 26, rgba((90, 50, 30), 80))
    cv.ellipse(700, 700, 238, 28, rgba((90, 50, 30), 70))

    # ---------------------------------------------------------- books (owl's perch)
    cv.rrect(168, 658, 368, 44, 10, TEAL_D)
    cv.rrect(206, 666, 318, 28, 6, CREAM)
    cv.line(214, 680, 516, 680, 4, rgba(BROWN_L, 200))
    cv.rrect(192, 620, 324, 42, 10, TERRA)
    cv.rrect(228, 628, 276, 26, 6, CREAM)
    cv.line(236, 641, 496, 641, 4, rgba(BROWN_L, 200))
    cv.path([(168, 702), (536, 702)], 5, INK)

    # little plant, far left of counter
    cv.poly([(66, 640), (128, 640), (118, 692), (76, 692)], TERRA)
    cv.rrect(60, 626, 74, 20, 7, (178, 82, 52, 255))
    for ang, ln in ((-2.5, 62), (-1.95, 80), (-1.35, 88), (-0.8, 70), (-0.35, 54)):
        ex, ey = 97 + ln * math.cos(ang), 630 + ln * math.sin(ang)
        cv.line(97, 632, ex, ey, 7, LEAF)
        cv.ellipse(ex, ey, 17, 10, LEAF)

    # ========================================================== OWL
    ox, oy = 352, 448                      # body centre
    # ear tufts, uneven + ruffled (drawn first, behind head)
    cv.poly([(ox - 150, oy - 128), (ox - 196, oy - 238), (ox - 138, oy - 196),
             (ox - 168, oy - 262), (ox - 96, oy - 178)], BROWN_D)
    cv.poly([(ox + 138, oy - 140), (ox + 188, oy - 222), (ox + 128, oy - 190),
             (ox + 150, oy - 244), (ox + 92, oy - 172)], BROWN_D)
    # droopy ruffled head feathers
    for fx, fy, tx, ty, bw in ((-64, -188, -120, -238, 34), (-10, -204, -30, -260, 38),
                               (46, -196, 92, -234, 32), (92, -172, 150, -202, 28)):
        cv.poly([(ox + fx - bw / 2, oy + fy + 16), (ox + tx, oy + ty),
                 (ox + fx + bw / 2, oy + fy + 10),
                 (ox + fx + 4, oy + fy - 22)], BROWN)
        cv.path([(ox + fx - bw / 2, oy + fy + 16), (ox + tx, oy + ty),
                 (ox + fx + bw / 2, oy + fy + 10)], 5, rgba(INK, 150))
    # body
    cv.ellipse(ox, oy, 178, 206, BROWN)
    cv.outline_ellipse(ox, oy, 178, 206, 7, INK)
    # feather scallops on the sides
    for sx in (-1, 1):
        for i in range(4):
            cv.arc(ox + sx * (128 - i * 6), oy - 66 + i * 52, 30, 22,
                   math.pi * 0.15, math.pi * 0.85, 5, rgba(BROWN_D, 150))
    # left wing, hanging sleepily
    cv.poly([(ox - 158, oy - 30), (ox - 208, oy + 96), (ox - 172, oy + 168),
             (ox - 112, oy + 118), (ox - 118, oy + 6)], BROWN_D)
    cv.path([(ox - 158, oy - 30), (ox - 208, oy + 96), (ox - 172, oy + 168)], 6, INK)
    for i in range(3):
        cv.arc(ox - 172 + i * 4, oy + 44 + i * 40, 24, 17,
               math.pi * 0.1, math.pi * 0.9, 5, rgba(BROWN_L, 170))

    # face disc (heart-ish cream mask)
    cv.ellipse(ox, oy - 62, 140, 128, CREAM)
    cv.ellipse(ox - 66, oy - 96, 76, 72, CREAM)
    cv.ellipse(ox + 66, oy - 96, 76, 72, CREAM)
    cv.arc(ox, oy - 62, 140, 128, math.pi * 0.08, math.pi * 0.92, 6, rgba(BROWN_D, 190))

    # rosy cheeks
    cv.ellipse(ox - 104, oy - 6, 30, 19, PINK)
    cv.ellipse(ox + 108, oy - 6, 30, 19, PINK)

    # --- left eye: half-shut, droopy lid + long lashes
    ex, ey = ox - 64, oy - 78
    cv.circle(ex, ey, 45, WHITE)
    cv.circle(ex + 6, ey + 16, 21, (94, 58, 34, 255))        # iris peeking low
    cv.circle(ex + 8, ey + 18, 11, INK)
    cv.circle(ex + 13, ey + 12, 4, WHITE)
    # heavy eyelid covering the top ~60%
    lid = [(ex - 47, ey - 6)]
    for i in range(17):
        ang = math.pi + math.pi * i / 16
        lid.append((ex + 47 * math.cos(ang), ey + 47 * math.sin(ang)))
    lid += [(ex + 47, ey - 6), (ex + 20, ey + 12), (ex - 18, ey + 14)]
    cv.poly(lid, BROWN_L)
    cv.arc(ex, ey - 2, 47, 40, math.pi * 1.02, math.pi * 1.98, 6, INK)
    cv.curve((ex - 46, ey - 4), (ex, ey + 22), (ex + 46, ey - 4), 7, INK)  # lid line
    for lx, ly, tx, ty in ((-40, 6, -56, 20), (-14, 15, -20, 34), (16, 15, 14, 35)):
        cv.line(ex + lx, ey + ly, ex + tx, ey + ty, 6, INK)   # lashes
    cv.curve((ex - 42, ey - 58), (ex, ey - 44), (ex + 40, ey - 60), 8, BROWN_D)  # brow

    # --- right eye: round, focused on the mug
    ex, ey = ox + 66, oy - 78
    cv.circle(ex, ey, 47, WHITE)
    cv.outline_ellipse(ex, ey, 47, 47, 6, INK)
    cv.circle(ex + 13, ey + 9, 26, (94, 58, 34, 255))
    cv.circle(ex + 15, ey + 10, 14, INK)
    cv.circle(ex + 22, ey + 2, 6, WHITE)
    cv.circle(ex + 6, ey + 20, 3, WHITE)
    cv.curve((ex - 40, ey - 60), (ex + 4, ey - 72), (ex + 42, ey - 56), 8, BROWN_D)

    # beak, slightly open in concentration, tongue tip out
    bx, by = ox + 2, oy - 16
    cv.poly([(bx - 27, by - 8), (bx + 27, by - 8), (bx, by + 22)], ORANGE)
    cv.poly([(bx - 16, by + 14), (bx + 16, by + 14), (bx, by + 34)],
            (214, 116, 44, 255))
    cv.ellipse(bx + 8, by + 26, 9, 6, (238, 130, 140, 255))
    cv.path([(bx - 27, by - 8), (bx, by + 22), (bx + 27, by - 8)], 5, INK)

    # ---------------------------------------------------------- apron
    cv.line(ox - 66, oy + 32, ox - 124, oy + 14, 11, TEAL_D)  # neck straps
    cv.line(ox + 66, oy + 32, ox + 124, oy + 14, 11, TEAL_D)
    apron = [(ox - 84, oy + 34), (ox + 84, oy + 34), (ox + 118, oy + 120),
             (ox + 128, oy + 196), (ox + 60, oy + 216), (ox - 60, oy + 216),
             (ox - 128, oy + 196), (ox - 118, oy + 120)]
    cv.poly(apron, TEAL)
    cv.path(apron + [apron[0]], 6, INK)
    cv.line(ox - 84, oy + 34, ox + 84, oy + 34, 8, TEAL_L)    # bib trim
    cv.curve((ox - 112, oy + 118), (ox, oy + 140), (ox + 112, oy + 118), 7, TEAL_D)
    # waist bow at the side
    cv.poly([(ox - 118, oy + 122), (ox - 156, oy + 104), (ox - 150, oy + 140)], TEAL_L)
    cv.poly([(ox - 118, oy + 122), (ox - 152, oy + 148), (ox - 124, oy + 160)], TEAL_L)
    cv.circle(ox - 118, oy + 126, 12, TEAL_D)
    # pocket with a spoon + tiny heart
    cv.rrect(ox - 52, oy + 138, 104, 66, 14, TEAL_D)
    cv.path([(ox - 52, oy + 152), (ox + 52, oy + 152)], 5, rgba(CREAM, 220))
    cv.line(ox + 30, oy + 150, ox + 44, oy + 106, 8, STEEL_D)  # spoon handle
    cv.ellipse(ox + 47, oy + 98, 11, 15, STEEL)
    cv.poly(heart_pts(ox - 14, oy + 172, 1.15, 1.15), rgba(CREAM, 235))

    # feet on the books
    for fx in (ox - 74, ox + 66):
        cv.ellipse(fx, oy + 206, 34, 15, ORANGE)
        for toe in (-20, 0, 20):
            cv.line(fx + toe, oy + 212, fx + toe, oy + 222, 5, rgba(INK, 160))

    # ---------------------------------------------------------- Zzz + sparkles
    def zed(cx, cy, s, c, wdt):
        cv.path([(cx - s, cy - s), (cx + s, cy - s), (cx - s, cy + s),
                 (cx + s, cy + s)], wdt, c)
    zed(150, 252, 17, rgba(TEAL_D, 220), 9)
    zed(104, 196, 24, rgba(TEAL_D, 235), 11)
    zed(52, 128, 32, TEAL_D, 13)
    star(cv, 548, 300, 17, rgba(GOLD, 230))
    star(cv, 596, 392, 12, rgba(GOLD, 200))
    star(cv, 168, 420, 12, rgba(GOLD, 190))

    # ========================================================== PITCHER + wing
    # right wing reaching out to hold the pitcher
    cv.poly([(ox + 128, oy + 44), (ox + 196, oy + 66), (ox + 214, oy + 118),
             (ox + 150, oy + 142), (ox + 112, oy + 104)], BROWN_D)
    cv.path([(ox + 128, oy + 44), (ox + 196, oy + 66), (ox + 214, oy + 118)], 6, INK)

    px, py = 596, 538                       # pitcher centre, tilted to pour
    # handle (behind body)
    cv.arc(px - 52, py + 6, 40, 52, math.pi * 0.55, math.pi * 1.62, 15, STEEL_D)
    cv.arc(px - 52, py + 6, 40, 52, math.pi * 0.55, math.pi * 1.62, 8, STEEL)
    # body: slanted trapezoid, spout lip at upper right
    body = [(px - 58, py - 62), (px + 30, py - 84), (px + 88, py - 66),
            (px + 62, py - 34), (px + 54, py + 66), (px + 30, py + 88),
            (px - 38, py + 88), (px - 58, py + 60)]
    cv.poly(body, STEEL)
    cv.path(body + [body[0]], 6, INK)
    # milk surface in the tilted mouth
    cv.poly([(px - 52, py - 60), (px + 30, py - 82), (px + 84, py - 65),
             (px + 58, py - 40), (px - 30, py - 34)], MILK)
    cv.path([(px - 52, py - 60), (px + 30, py - 82), (px + 84, py - 65)], 5, STEEL_D)
    # steel shading + highlight
    cv.poly([(px + 22, py - 30), (px + 54, py + 66), (px + 30, py + 88),
             (px + 2, py + 88)], rgba(STEEL_D, 130))
    cv.line(px - 34, py - 26, px - 26, py + 58, 13, rgba(WHITE, 190))
    cv.curve((px - 56, py + 52), (px, py + 68), (px + 52, py + 50), 5,
             rgba(STEEL_D, 200))
    # wing-tip feathers gripping the handle
    for i in range(3):
        cv.ellipse(px - 84 + i * 6, py - 26 + i * 26, 17, 12, BROWN_D)

    # milk stream arcing from spout into the mug; a soft coffee-coloured
    # under-stroke keeps the white stream readable against the cream wall
    spout = (px + 86, py - 62)
    cv.curve(spout, (714, 570), (690, 698), 19, rgba(COFFEE_L, 150),
             steps=34, w_end=11)
    cv.curve(spout, (714, 570), (690, 698), 14, MILK, steps=34, w_end=8)
    cv.curve(spout, (714, 570), (690, 698), 5, WHITE, steps=34, w_end=3)
    for dx, dy, r in ((706, 612, 6), (724, 648, 5)):   # stray droplets
        cv.circle(dx, dy, r + 2, rgba(COFFEE_L, 150))
        cv.circle(dx, dy, r, MILK)

    # ========================================================== MUG
    gx, gy = 700, 716                       # mug top centre
    # saucer
    cv.ellipse(gx, 952, 252, 42, TEAL_D)
    cv.ellipse(gx, 944, 252, 42, TEAL_L)
    cv.ellipse(gx, 944, 196, 30, TEAL)
    # handle (behind body so ends tuck in)
    cv.arc(gx + 208, 828, 76, 88, -math.pi * 0.52, math.pi * 0.55, 44, INK)
    cv.arc(gx + 208, 828, 76, 88, -math.pi * 0.52, math.pi * 0.55, 32, TEAL)
    cv.arc(gx + 208, 828, 76, 88, -math.pi * 0.52, math.pi * 0.55, 12,
           rgba(TEAL_L, 160))
    # body with gently curved sides
    mug = []
    for i in range(21):                     # left side down
        t = i / 20
        mug.append((gx - 228 + 34 * math.sin(t * math.pi * 0.62), gy + 218 * t))
    for i in range(1, 21):                  # bottom curve
        ang = math.pi - math.pi * i / 20
        mug.append((gx + 196 * math.cos(ang), gy + 218 + 26 * math.sin(ang)))
    for i in range(20, -1, -1):             # right side up
        t = i / 20
        mug.append((gx + 228 - 34 * math.sin(t * math.pi * 0.62), gy + 218 * t))
    cv.poly(mug, TEAL)
    cv.path(mug, 7, INK)
    # glaze bands + highlight
    cv.arc(gx, gy + 128, 216, 66, math.pi * 0.06, math.pi * 0.94, 16,
           rgba(TEAL_L, 150))
    cv.arc(gx, gy + 176, 206, 60, math.pi * 0.08, math.pi * 0.92, 12,
           rgba(TEAL_D, 170))
    cv.line(gx - 178, gy + 52, gx - 164, gy + 168, 22, rgba(WHITE, 90))
    # little cream heart printed on the mug front (the dream vs reality)
    cv.poly(heart_pts(gx - 6, gy + 140, 2.5, 2.5), rgba(CREAM, 215))

    # rim + coffee surface
    cv.ellipse(gx, gy, 228, 78, TEAL_D)
    cv.ellipse(gx, gy - 3, 216, 71, CREAM)
    cv.ellipse(gx, gy - 2, 204, 65, CREMA)
    cv.ellipse(gx, gy - 2, 190, 59, COFFEE)
    cv.ellipse(gx - 40, gy - 10, 120, 34, rgba(COFFEE_L, 120))

    # ---- THE hilariously crooked heart: one huge lobe, one shrunken,
    # tip bent hard sideways, whole heart tipped over (centre shifted
    # right so the fat left lobe stays inside the coffee) ----
    cv.poly(heart_pts(gx + 14, gy - 6, 7.0, 3.65, lopsided=1.32, bend=0.44,
                      rot=-0.07), CREMA)
    cv.poly(heart_pts(gx + 14, gy - 6, 6.5, 3.4, lopsided=1.32, bend=0.44,
                      rot=-0.07), MILK)
    cv.poly(heart_pts(gx - 48, gy - 16, 2.6, 1.35, lopsided=1.3, bend=0.3,
                      rot=0.05), rgba((255, 255, 255), 200))   # foam shine
    # a stray milk splat that missed the shrunken lobe entirely
    cv.ellipse(gx + 96, gy - 32, 16, 8, CREMA)
    cv.ellipse(gx + 96, gy - 32, 12, 6, MILK)
    # drip trail escaping from the bent tip, crema-haloed so it reads
    # against the dark coffee even at thumbnail size
    for dx, dy, r in ((94, 46, 11), (124, 40, 8), (150, 30, 6)):
        cv.ellipse(gx + dx, gy + dy, r + 3, (r + 3) * 0.55, CREMA)
        cv.ellipse(gx + dx, gy + dy, r, r * 0.55, MILK)
    # gentle ripple where the stream lands on the foam
    cv.outline_ellipse(682, 706, 26, 8, 4, rgba(CREMA, 170))
    # milk drip running over the front rim
    cv.line(gx + 168, gy + 34, gx + 176, gy + 108, 13, MILK)
    cv.circle(gx + 177, gy + 116, 10, MILK)

    # steam curls
    for sx, ph in ((gx + 104, 0.4), (gx + 178, 2.0)):
        pts = []
        for i in range(25):
            t = i / 24
            pts.append((sx + 26 * math.sin(ph + t * 5.2), gy - 84 - 150 * t))
        cv.path(pts, 10, rgba(WHITE, 105))
        cv.path(pts, 5, rgba(WHITE, 150))

    # coffee beans + a spoon resting on the counter
    for bx2, by2, rot in ((424, 718, 0.5), (452, 728, -0.4), (946, 722, 0.9)):
        cv.ellipse(bx2, by2, 15, 10, COFFEE)
        cv.line(bx2 - 11 * math.cos(rot), by2 - 11 * math.sin(rot),
                bx2 + 11 * math.cos(rot), by2 + 11 * math.sin(rot), 4, CREMA)

    # warm vignette corners
    for cx, cy in ((0, 1024), (1024, 1024)):
        for r, a in ((520, 12), (400, 15), (290, 18)):
            cv.circle(cx, cy, r, rgba((120, 62, 34), a))

    return cv


def downscale(cv):
    """Box-downscale the 2x canvas to 1024x1024 RGB bytes."""
    src, out = cv.px, bytearray(1024 * 1024 * 3)
    row = W * 3
    for y in range(1024):
        s0 = (2 * y) * row
        s1 = s0 + row
        o = y * 1024 * 3
        for x in range(1024):
            i = s0 + x * 6
            j = s1 + x * 6
            out[o]     = (src[i] + src[i + 3] + src[j] + src[j + 3] + 2) >> 2
            out[o + 1] = (src[i + 1] + src[i + 4] + src[j + 1] + src[j + 4] + 2) >> 2
            out[o + 2] = (src[i + 2] + src[i + 5] + src[j + 2] + src[j + 5] + 2) >> 2
            o += 3
    return bytes(out)


def write_png(path, rgb):
    raw = bytearray()
    stride = 1024 * 3
    for y in range(1024):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    rgb = downscale(draw())
    try:
        os.makedirs("/output", exist_ok=True)
        size = write_png("/output/entry.png", rgb)
        print("wrote /output/entry.png (%d bytes)" % size)
    except OSError:
        here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "entry.png")
        size = write_png(here, rgb)
        print("wrote %s (%d bytes)" % (here, size))


if __name__ == "__main__":
    main()
