"""Generate placeholder character avatars. Run once, then delete."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ASSETS_DIR = Path(__file__).parent / "assets" / "characters"

CHARACTERS: dict[str, tuple[str, str]] = {
    "kuzuryu": ("#1a1a2e", "#e94560"),   # dark bg, red accent — the game master
    "chishiya": ("#16213e", "#0f3460"),   # deep blue — cold and calculating
    "daimon":   ("#1b1b2f", "#c084fc"),   # purple — analytical mind
    "yashige":  ("#2d2d2d", "#f59e0b"),   # amber — eccentric warmth
    "asuma":    ("#0f2027", "#2ecc71"),   # green — market / money
    "you":      ("#18181b", "#38bdf8"),   # sky blue — the human player
}

SIZE = 256


def generate_avatar(name: str, bg_color: str, accent_color: str) -> None:
    img = Image.new("RGB", (SIZE, SIZE), bg_color)
    draw = ImageDraw.Draw(img)

    initial = name[0].upper()

    # Try to get a large font; fall back to default
    font_size = SIZE // 2
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", font_size)
    except OSError:
        try:
            font = ImageFont.truetype("/usr/share/fonts/TTF/DejaVuSans-Bold.ttf", font_size)
        except OSError:
            font = ImageFont.load_default()

    # Draw diamond shape behind the letter
    cx, cy = SIZE // 2, SIZE // 2
    diamond_r = SIZE // 3
    diamond = [
        (cx, cy - diamond_r),
        (cx + diamond_r, cy),
        (cx, cy + diamond_r),
        (cx - diamond_r, cy),
    ]
    draw.polygon(diamond, fill=accent_color)

    # Draw the initial centered
    bbox = draw.textbbox((0, 0), initial, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    tx = cx - tw // 2
    ty = cy - th // 2 - bbox[1]
    draw.text((tx, ty), initial, fill="white", font=font)

    # Thin border
    draw.rectangle([(0, 0), (SIZE - 1, SIZE - 1)], outline=accent_color, width=3)

    out = ASSETS_DIR / f"{name}.png"
    img.save(out)
    print(f"  {out}")


def main() -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    print("Generating avatars:")
    for name, (bg, accent) in CHARACTERS.items():
        generate_avatar(name, bg, accent)
    print("Done! Replace these with real images anytime.")


if __name__ == "__main__":
    main()
