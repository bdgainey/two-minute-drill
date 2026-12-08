"""Original football diagrams for open graph previews and shared drives."""

from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONT = Path(__file__).resolve().parent.parent / "static/fonts/barlow-condensed-700.ttf"
PALETTE = {"paper": "#f0f4e9", "lime": "#d6fa7b", "muted": "#abb8ac", "bg": "#0c130f"}


def card(result=None):
    img = Image.new("RGB", (1200, 630), PALETTE["bg"])
    draw = ImageDraw.Draw(img)
    draw.rectangle((24, 24, 1176, 606), outline="#425746", width=2)
    draw.rectangle((24, 24, 1176, 32), fill=PALETTE["lime"])
    left = 66

    def text(y, value, size, color, x=left):
        draw.text((x, y), value, font=ImageFont.truetype(str(FONT), size), fill=PALETTE[color], anchor="lt")

    if result:
        title = (
            "HAIL MARY"
            if result["hailMary"]
            else "TOUCHDOWN"
            if result["status"] == "touchdown"
            else "FINAL DRIVE"
        )
        subtitle = title
        line = f"{result['yards']} YDS  /  {result['correct']} CORRECT"
        stamp = f"DAILY DRIVE #{result['daily']['number']}" if result["daily"] else "TWO MINUTE DRILL"
        score = f"{result['score']['home']}–{result['score']['away']} FINAL"
        text(64, stamp, 30, "lime")
        text(193, subtitle, 92, "paper")
        text(297, score, 56, "lime")
        text(469, line, 34, "muted")
    else:
        text(64, "DAILY FOOTBALL TRIVIA", 30, "lime")
        text(175, "TWO MINUTE", 102, "paper")
        text(268, "DRILL.", 132, "lime")
        text(485, "TWO MINUTES. 75 YARDS. ONE DRIVE.", 33, "muted")

    for lane in range(8):
        x = 680 + lane * 51
        draw.rectangle((x, 115, x + 50, 510), fill=("#22573c" if lane % 2 else "#2a6646"))
        draw.line((x, 115, x, 510), fill="#77a68a", width=1)
    draw.rectangle((680, 115, 1088, 510), outline="#9ec9ab", width=2)
    for x in range(689, 1088, 14):
        draw.line((x, 235, x, 243), fill="#c8e2c9", width=1)
        draw.line((x, 397, x, 405), fill="#c8e2c9", width=1)
    for x, y in [(734, 196), (734, 331), (734, 371), (708, 350), (734, 438)]:
        draw.ellipse((x - 6, y - 6, x + 6, y + 6), outline="#f0f4e9", width=2)
    for x, y in [(768, 229), (768, 341), (768, 392), (805, 345)]:
        draw.line((x - 5, y - 5, x + 5, y + 5), fill="#ffd486", width=2)
        draw.line((x - 5, y + 5, x + 5, y - 5), fill="#ffd486", width=2)
    for points, color in [
        ([(745, 196), (830, 196), (877, 166), (1045, 166)], PALETTE["lime"]),
        ([(745, 438), (848, 438), (927, 310), (1027, 310)], "#c6e6c8"),
    ]:
        draw.line(points, fill=color, width=4, joint="curve")
        x, y = points[-1]
        draw.line((x - 12, y - 7, x, y, x - 12, y + 7), fill=color, width=4)
    buffer = BytesIO()
    img.save(buffer, "PNG", optimize=True)
    return buffer.getvalue()


def favicon():
    img = Image.new("RGB", (64, 64), PALETTE["lime"])
    draw = ImageDraw.Draw(img)
    draw.text((32, 29), "2:00", anchor="mm", font=ImageFont.truetype(str(FONT), 33), fill=PALETTE["bg"])
    buffer = BytesIO()
    img.save(buffer, "PNG")
    return buffer.getvalue()
