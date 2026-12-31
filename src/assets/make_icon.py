"""Generate crisp multi-resolution app.ico from icon_master.png with anti-aliased squircle mask."""
from pathlib import Path
from PIL import Image, ImageDraw


def build_ico(src_path: Path, out_path: Path):
    src = Image.open(src_path).convert('RGBA')
    size = 1024
    src = src.resize((size, size), Image.Resampling.LANCZOS)

    # Anti-aliased 2x supersampled squircle mask with crisp translucent glass rim
    ss = 2
    ms = size * ss
    pad = int(28 * ss)
    radius = int(218 * ss)

    mask = Image.new('L', (ms, ms), 0)
    ImageDraw.Draw(mask).rounded_rectangle([pad, pad, ms - pad, ms - pad], radius=radius, fill=255)
    mask = mask.resize((size, size), Image.Resampling.LANCZOS)

    canvas = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    canvas.paste(src, (0, 0), mask)

    # Subtle 1.5px crisp glass rim highlight so it pops on both dark sidebar & light desktop
    rim = Image.new('RGBA', (ms, ms), (0, 0, 0, 0))
    ImageDraw.Draw(rim).rounded_rectangle(
        [pad + 2, pad + 2, ms - pad - 2, ms - pad - 2],
        radius=radius - 2,
        outline=(186, 230, 253, 120),
        width=max(2, int(6 * ss)),
    )
    rim = rim.resize((size, size), Image.Resampling.LANCZOS)
    canvas = Image.alpha_composite(canvas, rim)

    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    canvas.save(out_path, format='ICO', sizes=sizes)
    print(f'Generated {out_path} ({out_path.stat().st_size} bytes)')
    return canvas


def main():
    assets = Path(__file__).resolve().parent
    build_ico(assets / 'icon_master.png', assets / 'app.ico')


if __name__ == '__main__':
    main()
