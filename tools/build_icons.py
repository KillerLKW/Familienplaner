"""Export the existing house/check logo for browser tabs and Home Screen shortcuts.

Developer tool: requires Pillow. The application does not depend on Pillow.
"""
from pathlib import Path
from PIL import Image, ImageDraw

output = Path(__file__).resolve().parents[1] / "web"


def icon(size, rounded=False):
    scale = size * 4 / 40
    image = Image.new("RGBA" if rounded else "RGB", (size * 4, size * 4), (0, 0, 0, 0) if rounded else "#3157d5")
    draw = ImageDraw.Draw(image)
    if rounded:
        draw.rounded_rectangle((0, 0, size * 4 - 1, size * 4 - 1), radius=11 * scale, fill="#3157d5")
    for path in ([(10, 19), (20, 11), (30, 19), (30, 30), (10, 30), (10, 19)],
                 [(15, 23), (18, 26), (25, 19)]):
        points = [(round(x * scale), round(y * scale)) for x, y in path]
        draw.line(points, fill="white", width=round(2 * scale), joint="curve")
        for x, y in points:
            draw.ellipse((x - scale, y - scale, x + scale, y + scale), fill="white")
    return image.resize((size, size), Image.Resampling.LANCZOS)


for size, filename in ((180, "apple-touch-icon.png"), (192, "icon-192.png"), (512, "icon-512.png")):
    icon(size).save(output / filename, optimize=True)
icon(256, rounded=True).save(output / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
print("Logo exported: Apple touch icon, Android icons and favicon.")
