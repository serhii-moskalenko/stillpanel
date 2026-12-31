"""Put pictures of a phone on one sheet to look at. Usage: sheet.py <folder> <beginning of the names>"""
import glob
import sys

from PIL import Image

names = sorted(glob.glob(f"{sys.argv[1]}/{sys.argv[2]}*.png"))
sheet = Image.new("RGB", (400 * min(4, len(names)), 850 * ((len(names) + 3) // 4)), "white")
for i, name in enumerate(names):
    sheet.paste(Image.open(name).convert("RGB").resize((390, 844)), (400 * (i % 4), 850 * (i // 4)))
sheet.save(f"{sys.argv[1]}/sheet.png")
