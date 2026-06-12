from pathlib import Path

from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parent.parent
destination = ROOT / "assets" / "icon.ico"

image = Image.new("RGBA", (256, 256), (16, 19, 25, 255))
draw = ImageDraw.Draw(image)
draw.rounded_rectangle((0, 0, 255, 255), radius=58, fill=(16, 19, 25, 255))
gradient = Image.new("RGBA", image.size)
gradient_pixels = gradient.load()
start = (79, 157, 255)
end = (37, 99, 235)
for y in range(256):
    for x in range(256):
        ratio = (x + y) / 510
        gradient_pixels[x, y] = tuple(
            round(start[index] + (end[index] - start[index]) * ratio)
            for index in range(3)
        ) + (255,)
mask = Image.new("L", image.size, 0)
ImageDraw.Draw(mask).ellipse((37, 37, 219, 219), fill=255)
image.alpha_composite(Image.composite(gradient, Image.new("RGBA", image.size), mask))
draw = ImageDraw.Draw(image)
for points, width in [
    ([(73, 104), (100, 94), (132, 92), (160, 96), (186, 105)], 16),
    ([(80, 136), (106, 127), (134, 127), (158, 130), (177, 137)], 14),
    ([(89, 166), (111, 159), (137, 159), (163, 168)], 12),
]:
    draw.line(points, fill=(16, 19, 25, 255), width=width, joint="curve")

image.save(destination, format="ICO", sizes=[(16, 16), (32, 32), (48, 48), (256, 256)])
print(destination)
