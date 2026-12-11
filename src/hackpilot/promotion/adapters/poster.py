"""Simple poster images with Pillow (1080x1350, the Instagram portrait size)."""

import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from hackpilot.promotion.domain import EventDetails, Phase, Post
from hackpilot.promotion.ports import PosterRenderer

SIZE = (1080, 1350)
BACKGROUND = (17, 24, 39)
ACCENT = (250, 204, 21)
TEXT = (243, 244, 246)
BANNER = {
    Phase.TEASER: "COMING SOON",
    Phase.LAUNCH: "REGISTRATIONS OPEN",
    Phase.REMINDER: "DON'T MISS IT",
    Phase.LAST_CALL: "LAST CALL",
}


class PillowPoster(PosterRenderer):
    def render(self, event: EventDetails, post: Post, path: Path) -> None:
        image = Image.new("RGB", SIZE, BACKGROUND)
        draw = ImageDraw.Draw(image)
        big = ImageFont.load_default(size=96)
        medium = ImageFont.load_default(size=52)
        small = ImageFont.load_default(size=38)
        draw.rectangle((0, 0, SIZE[0], 140), fill=ACCENT)
        draw.text((60, 38), BANNER[post.phase], font=medium, fill=BACKGROUND)
        y = 260
        for line in textwrap.wrap(event.name, width=16)[:3]:
            draw.text((60, y), line, font=big, fill=TEXT)
            y += 118
        if event.tagline:
            for line in textwrap.wrap(event.tagline, width=36)[:2]:
                draw.text((60, y + 20), line, font=small, fill=ACCENT)
                y += 50
        when = event.start_date.strftime("%d %b %Y")
        if event.end_date != event.start_date:
            when = f"{event.start_date:%d %b} - {event.end_date:%d %b %Y}"
        details = [when, f"{event.venue}, {event.city}"]
        if event.tracks:
            details.append(" · ".join(event.tracks[:4]))
        details.append(f"Register by {event.registration_deadline:%d %b}")
        y = max(y + 80, 820)
        for line in details:
            draw.text((60, y), line, font=medium, fill=TEXT)
            y += 80
        path.parent.mkdir(parents=True, exist_ok=True)
        image.save(path, format="PNG")
