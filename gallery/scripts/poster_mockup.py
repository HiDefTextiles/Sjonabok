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
    WOOD = (104, 74, 50)      # walnut effect
    CARD = (250, 249, 246)
    WALL = (226, 223, 216)

    def __init__(self, fmt, px_per_mm):
        self.fmt, self.s = fmt, px_per_mm
        self.FRAME, self.MOUNT = fmt.frame, fmt.card

    def px(self, v):
        return int(round(v * self.s))

    def render(self, page):
        wall_pad = 60
        W, H = (self.FRAME[0] + 2 * wall_pad, self.FRAME[1] + 2 * wall_pad)
        img = Image.new("RGB", (self.px(W), self.px(H)), self.WALL)
        fx, fy = wall_pad, wall_pad
        # soft shadow under the frame
        shadow = Image.new("L", img.size, 0)
        ImageDraw.Draw(shadow).rectangle([self.px(fx + 4), self.px(fy + 8), self.px(fx + self.FRAME[0] + 4),
                                          self.px(fy + self.FRAME[1] + 8)], fill=110)
        shadow = shadow.filter(ImageFilter.GaussianBlur(self.px(8)))
        img.paste((150, 146, 138), mask=shadow)
        d = ImageDraw.Draw(img)
        d.rectangle([self.px(fx), self.px(fy), self.px(fx + self.FRAME[0]), self.px(fy + self.FRAME[1])], fill=self.WOOD)
        mx, my = fx + (self.FRAME[0] - self.MOUNT[0]) / 2, fy + (self.FRAME[1] - self.MOUNT[1]) / 2
        d.rectangle([self.px(mx), self.px(my), self.px(mx + self.MOUNT[0]), self.px(my + self.MOUNT[1])], fill=self.CARD)
        # the window of the page, as the card shows it
        Wn, Hn = self.fmt.window
        ox, oy = self.fmt.origin(self.fmt.window)                     # from the page's lower-left
        k = page.width / self.fmt.paper[0]
        left, top = ox * k, (self.fmt.paper[1] - oy - Hn) * k
        crop = page.crop((round(left), round(top), round(left + Wn * k), round(top + Hn * k)))
        crop = crop.resize((self.px(Wn), self.px(Hn)), Image.LANCZOS)
        wx, wy = mx + (self.MOUNT[0] - Wn) / 2, my + (self.MOUNT[1] - Hn) / 2
        img.paste(crop.convert("RGB"), (self.px(wx), self.px(wy)))
        # bevel: a thin light edge round the opening
        bevel = max(1, self.px(2))
        d.rectangle([self.px(wx) - bevel, self.px(wy) - bevel, self.px(wx + Wn) + bevel, self.px(wy + Hn) + bevel],
                    outline=(255, 255, 255), width=bevel)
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
        mock = FramedMockup(fmt, args.dpi / 25.4)
    mock.render(page).save(args.out_png, optimize=True)
    print(args.out_png)


if __name__ == "__main__":
    main()
