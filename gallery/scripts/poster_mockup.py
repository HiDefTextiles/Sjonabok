#!/usr/bin/env python3
"""A framed mock-up of the band poster: a picture of how it looks behind
the white card mount in the frame and mount the format is made for.

    python3 gallery/scripts/poster_mockup.py poster-bands-a2.png a2 mockup-a2.png --dpi 60

The PNG must be the whole poster page drawn at --dpi (pdftoppm -r <dpi>).
Only the mount opening is shown, as the card would show it.
"""
import argparse
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from poster_bands import FORMATS  # noqa: E402


class FramedMockup:
    """A drawn frame (not a photo). Styles: "aluminium", a thin black metal
    profile with mitred corners, light catching the inner edge, as on IKEA
    LOMVIKEN, on a pale studio wall; "walnut", a wood-effect frame."""

    STYLES = {
        "aluminium": dict(frame=(30, 30, 31), edge=(78, 78, 80), mitre=(64, 64, 66),
                          card=(248, 248, 246), card_low=(238, 238, 235), wall=(244, 244, 242),
                          shadow=(205, 205, 202)),
        "walnut": dict(frame=(104, 74, 50), edge=(140, 104, 76), mitre=(88, 62, 42),
                       card=(250, 249, 246), card_low=(243, 241, 236), wall=(226, 223, 216),
                       shadow=(150, 146, 138)),
    }

    def __init__(self, fmt, px_per_mm, style="aluminium"):
        self.fmt, self.s, self.c = fmt, px_per_mm, self.STYLES[style]
        self.FRAME, self.MOUNT = fmt.frame, fmt.card

    def px(self, v):
        return int(round(v * self.s))

    def box(self, x, y, w, h):
        return [self.px(x), self.px(y), self.px(x + w) - 1, self.px(y + h) - 1]

    def render(self, page):
        c, pad = self.c, 70
        (FW, FH), (MW, MH) = self.FRAME, self.MOUNT
        img = Image.new("RGB", (self.px(FW + 2 * pad), self.px(FH + 2 * pad)), c["wall"])
        fx = fy = pad
        # soft shadow on the wall, a little below the frame
        shadow = Image.new("L", img.size, 0)
        ImageDraw.Draw(shadow).rectangle(self.box(fx + 2, fy + 7, FW, FH), fill=150)
        img.paste(c["shadow"], mask=shadow.filter(ImageFilter.GaussianBlur(self.px(9))))
        d = ImageDraw.Draw(img)
        d.rectangle(self.box(fx, fy, FW, FH), fill=c["frame"])
        mx, my = fx + (FW - MW) / 2, fy + (FH - MH) / 2
        # mitres: hairlines from each outer corner to the inner corner
        hair = max(1, self.px(0.4))
        for (ox, oy), (ix, iy) in (((fx, fy), (mx, my)), ((fx + FW, fy), (mx + MW, my)),
                                   ((fx, fy + FH), (mx, my + MH)), ((fx + FW, fy + FH), (mx + MW, my + MH))):
            d.line([self.px(ox), self.px(oy), self.px(ix), self.px(iy)], fill=c["mitre"], width=hair)
        # the card, a touch darker towards the bottom
        top, low = c["card"], c["card_low"]
        card = Image.new("RGB", (self.px(MW), self.px(MH)))
        cd = ImageDraw.Draw(card)
        for y in range(card.height):
            t = y / max(1, card.height - 1)
            cd.line([0, y, card.width, y], fill=tuple(round(a + (b - a) * t) for a, b in zip(top, low)))
        img.paste(card, (self.px(mx), self.px(my)))
        # light on the inner lip of the profile, and its shadow on the card
        d.rectangle(self.box(mx - 0.8, my - 0.8, MW + 1.6, MH + 1.6), outline=c["edge"], width=max(1, self.px(0.6)))
        lip = Image.new("L", img.size, 0)
        ImageDraw.Draw(lip).rectangle(self.box(mx, my, MW, 3), fill=60)
        ImageDraw.Draw(lip).rectangle(self.box(mx, my, 2, MH), fill=40)
        img.paste((180, 180, 178), mask=lip.filter(ImageFilter.GaussianBlur(self.px(1.5))))
        # the window of the page, as the card shows it
        Wn, Hn = self.fmt.window
        ox, oy = self.fmt.origin(self.fmt.window)
        k = page.width / self.fmt.paper[0]
        left, top_px = ox * k, (self.fmt.paper[1] - oy - Hn) * k
        crop = page.crop((round(left), round(top_px), round(left + Wn * k), round(top_px + Hn * k)))
        wx, wy = mx + (MW - Wn) / 2, my + (MH - Hn) / 2
        img.paste(crop.convert("RGB").resize((self.px(Wn), self.px(Hn)), Image.LANCZOS), (self.px(wx), self.px(wy)))
        # bevel of the mount opening: bright on top and left, a shade below and right
        b = max(1, self.px(1.5))
        d = ImageDraw.Draw(img)
        X0, Y0, X1, Y1 = self.px(wx), self.px(wy), self.px(wx + Wn), self.px(wy + Hn)
        d.rectangle([X0 - b, Y0 - b, X1 + b - 1, Y0 - 1], fill=(255, 255, 255))
        d.rectangle([X0 - b, Y0 - b, X0 - 1, Y1 + b - 1], fill=(255, 255, 255))
        d.rectangle([X0 - b, Y1, X1 + b - 1, Y1 + b - 1], fill=(228, 228, 225))
        d.rectangle([X1, Y0 - b, X1 + b - 1, Y1 + b - 1], fill=(234, 234, 231))
        return img


class PhotoMockup:
    """The poster pasted into the mount opening of a product photo of the
    frame (e.g. IKEA LOMVIKEN 50x70). The opening is the flat grey area
    round the photo's centre, found by walking out from the centre while
    the colour stays the same; or give it as x0,y0,x1,y1 pixels. The photo
    is not part of the repository: pass your own."""

    def __init__(self, fmt, photo, opening=None, tolerance=6):
        self.fmt, self.photo = fmt, Image.open(photo).convert("RGB")
        self.opening = opening or self.find_opening(tolerance)

    def find_opening(self, tolerance):
        import numpy as np
        a = np.asarray(self.photo.convert("L")).astype(int)
        cy, cx = a.shape[0] // 2, a.shape[1] // 2
        ref = a[cy, cx]

        def run(v, i):
            same = np.abs(v - ref) < tolerance
            lo, hi = i, i
            while lo > 0 and same[lo - 1]:
                lo -= 1
            while hi < len(v) - 1 and same[hi + 1]:
                hi += 1
            return lo, hi + 1

        x0, x1 = run(a[cy], cx)
        y0, y1 = run(a[:, cx], cy)
        return x0, y0, x1, y1

    def render(self, page):
        x0, y0, x1, y1 = self.opening
        Wn, Hn = self.fmt.window
        ox, oy = self.fmt.origin(self.fmt.window)
        k = page.width / self.fmt.paper[0]
        left, top = ox * k, (self.fmt.paper[1] - oy - Hn) * k
        crop = page.crop((round(left), round(top), round(left + Wn * k), round(top + Hn * k)))
        img = self.photo.copy()
        img.paste(crop.convert("RGB").resize((x1 - x0, y1 - y0), Image.LANCZOS), (x0, y0))
        return img


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("page_png")
    ap.add_argument("format", choices=sorted(FORMATS))
    ap.add_argument("out_png")
    ap.add_argument("--dpi", type=float, default=60)
    ap.add_argument("--style", choices=sorted(FramedMockup.STYLES), default="aluminium")
    ap.add_argument("--photo", help="product photo of the frame with an empty grey opening (not committed)")
    ap.add_argument("--opening", help="x0,y0,x1,y1 of the opening in the photo (default: found)")
    args = ap.parse_args()
    page = Image.open(args.page_png)
    fmt = FORMATS[args.format]
    if args.photo:
        opening = tuple(int(v) for v in args.opening.split(",")) if args.opening else None
        mock = PhotoMockup(fmt, args.photo, opening)
        print("opening", mock.opening)
    else:
        mock = FramedMockup(fmt, args.dpi / 25.4, args.style)
    mock.render(page).save(args.out_png, optimize=True)
    print(args.out_png)


if __name__ == "__main__":
    main()
