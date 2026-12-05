#!/usr/bin/env python3
"""A framed mock-up of the band poster: a picture of how it looks behind
the white card mount in a 61x91 cm frame (RÖDALM size).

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
    FRAME = (630, 930)        # outer size of the frame, mm
    MOUNT = (610, 910)        # card (picture size without mount), mm
    WOOD = (104, 74, 50)      # walnut effect
    CARD = (250, 249, 246)
    WALL = (226, 223, 216)

    def __init__(self, fmt, px_per_mm):
        self.fmt, self.s = fmt, px_per_mm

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


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("page_png")
    ap.add_argument("format", choices=sorted(FORMATS))
    ap.add_argument("out_png")
    ap.add_argument("--dpi", type=float, default=60)
    args = ap.parse_args()
    page = Image.open(args.page_png)
    FramedMockup(FORMATS[args.format], args.dpi / 25.4).render(page).save(args.out_png, optimize=True)
    print(args.out_png)


if __name__ == "__main__":
    main()
