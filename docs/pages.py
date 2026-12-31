"""Draws the templates for the README. Usage: python3 docs/pages.py"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent / "tests"))
from loose import load

draw, model, page, sample = (load(name) for name in ("draw", "model", "page", "sample"))
for i, template in enumerate(sample.TEMPLATES, 1):
    layout, screen = sample.filled(template["tabs"]), model.Screen(758, 1024, 212)
    (Path(__file__).parent / f"images/page-{i}.png").write_bytes(draw.png(page.compose(layout, screen, sample.facts(), page.State()).picture()))
