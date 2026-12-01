"""Prepare and decontaminate hologram PNG sprites for Ana.

- Cleans existing sprites in assets/hologram/originals/ (removes dark/white
  edge halos, morphological-opens out baked-in horizontal spikes, bleeds
  nearest interior RGB into transparent pixels for seam-free bilinear scaling).
- Extracts selected reference portraits using rembg, applies subtle
  Blade Runner 2049 cyan/magenta holographic color grading, and saves all 12
  standardized 512x512 RGBA poses into assets/hologram/.
"""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[1]
HOLO_DIR = ROOT / "assets" / "hologram"
ORIG_DIR = HOLO_DIR / "originals"
TARGET_SIZE = 512


def decontaminate_rgba(
    img: Image.Image,
    *,
    alpha_threshold: int = 24,
    erode_px: int = 1,
    remove_spikes: bool = False,
) -> Image.Image:
    """Remove dark/white matte fringes and bleed interior RGB into alpha=0."""
    rgba = np.array(img.convert("RGBA"), dtype=np.float32)
    rgb = rgba[..., :3]
    alpha = rgba[..., 3]

    # 1. Un-premultiply semi-transparent pixels to remove dark/white matte mix
    mask_nz = alpha > 0
    rgb_unpre = rgb.copy()
    factor = np.where(mask_nz, 255.0 / np.maximum(alpha, 1.0), 1.0)
    rgb_unpre = np.clip(rgb_unpre * factor[..., None], 0.0, 255.0)

    # 2. Build clean binary foreground mask
    fg = alpha >= alpha_threshold
    if remove_spikes:
        # Remove thin 1-3px horizontal spikes baked into legacy sprites
        fg = ndimage.binary_opening(fg, structure=np.ones((5, 5), dtype=bool))
        fg = ndimage.binary_closing(fg, structure=np.ones((3, 3), dtype=bool))
    if erode_px > 0:
        fg = ndimage.binary_erosion(fg, iterations=erode_px)

    # Keep only the largest connected component so floating specks vanish
    labeled, num = ndimage.label(fg)
    if num > 1:
        sizes = ndimage.sum(fg, labeled, range(1, num + 1))
        main_label = int(np.argmax(sizes)) + 1
        fg = labeled == main_label

    # Soften alpha boundary by 0.7 px for anti-aliased edges
    new_alpha = np.where(fg, np.minimum(alpha, 255.0), 0.0)
    # Feather just the outer 1px transition
    soft = ndimage.gaussian_filter(fg.astype(np.float32) * 255.0, sigma=0.75)
    inner = ndimage.binary_erosion(fg, iterations=2)
    new_alpha = np.where(inner, new_alpha, np.minimum(new_alpha, soft))
    new_alpha = np.clip(new_alpha, 0.0, 255.0)

    # 3. Bleed nearest solid interior RGB into all transparent/fringe pixels
    # so SmoothPixmapTransform never interpolates with black/white.
    solid = (new_alpha >= 180) & fg
    if np.any(solid):
        _, indices = ndimage.distance_transform_edt(~solid, return_indices=True)
        bled_rgb = rgb_unpre[indices[0], indices[1]]
        final_rgb = np.where(solid[..., None], rgb_unpre, bled_rgb)
    else:
        final_rgb = rgb_unpre

    out = np.dstack([
        np.clip(final_rgb, 0, 255).astype(np.uint8),
        new_alpha.astype(np.uint8),
    ])
    return Image.fromarray(out, mode="RGBA")


def fit_square_rgba(img: Image.Image, size: int = TARGET_SIZE, pad_ratio: float = 0.06) -> Image.Image:
    """Crop to non-transparent bounding box and center in a square canvas."""
    arr = np.array(img)
    ys, xs = np.where(arr[..., 3] > 8)
    if xs.size == 0 or ys.size == 0:
        return img.resize((size, size), Image.Resampling.LANCZOS)
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    cropped = img.crop((x0, y0, x1, y1))

    inner = int(size * (1.0 - 2 * pad_ratio))
    cw, ch = cropped.size
    scale = min(inner / cw, inner / ch)
    nw, nh = max(1, round(cw * scale)), max(1, round(ch * scale))
    resized = cropped.resize((nw, nh), Image.Resampling.LANCZOS)

    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ox = (size - nw) // 2
    oy = size - nh  # anchor bottom so torso meets bottom edge cleanly
    canvas.paste(resized, (ox, oy))
    return canvas


def grade_hologram_palette(img: Image.Image, cyan_mix: float = 0.24, magenta_mix: float = 0.14) -> Image.Image:
    """Apply subtle Blade Runner 2049 cyan/magenta holographic color grading."""
    arr = np.array(img.convert("RGBA"), dtype=np.float32)
    rgb = arr[..., :3] / 255.0
    luma = 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]

    cyan = np.array([94.0 / 255.0, 242.0 / 255.0, 1.0], dtype=np.float32)
    magenta = np.array([1.0, 79.0 / 255.0, 216.0 / 255.0], dtype=np.float32)

    # Highlights lean cyan, midtones/shadows lean subtle magenta
    tint = cyan * (luma[..., None] * cyan_mix) + magenta * ((1.0 - luma[..., None]) * magenta_mix)
    graded = np.clip(rgb * (1.0 - 0.22) + tint + 0.04 * luma[..., None], 0.0, 1.0)
    # Soft bottom fade so torso dissolves smoothly into projector cone
    h = arr.shape[0]
    y_norm = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    bottom_fade = np.clip((1.0 - y_norm) / 0.12, 0.0, 1.0)
    alpha = arr[..., 3] * bottom_fade

    out = np.dstack([
        (graded * 255.0).astype(np.uint8),
        np.clip(alpha, 0, 255).astype(np.uint8),
    ])
    return Image.fromarray(out, mode="RGBA")


def make_rounded_o_mouth(img: Image.Image) -> Image.Image:
    """Create a subtle rounded 'O' mouth variant from speaking_small."""
    arr = np.array(img.convert("RGBA"), dtype=np.float32)
    h, w = arr.shape[:2]
    # Locate approximate mouth center (upper-middle face in 512x512 portrait)
    cx, cy = w * 0.50, h * 0.44
    rx, ry = w * 0.065, h * 0.045

    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    dx = (xx - cx) / rx
    dy = (yy - cy) / ry
    dist2 = dx * dx + dy * dy
    weight = np.exp(-dist2 * 1.8)

    # Slightly pull lips inward horizontally and open vertically
    src_x = np.clip(xx + (xx - cx) * 0.14 * weight, 0, w - 1)
    src_y = np.clip(yy - (yy - cy) * 0.18 * weight, 0, h - 1)

    warped = np.empty_like(arr)
    for c in range(4):
        warped[..., c] = ndimage.map_coordinates(arr[..., c], [src_y, src_x], order=1, mode="nearest")
    return Image.fromarray(np.clip(warped, 0, 255).astype(np.uint8), mode="RGBA")


def make_blink_variant(img: Image.Image) -> Image.Image:
    """Create a soft eyelid-closed blink variant from a front-facing portrait."""
    arr = np.array(img.convert("RGBA"), dtype=np.float32)
    h, w = arr.shape[:2]
    # Gentle downward eyelid fold over both eye regions
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    out = arr.copy()
    for eye_cx in (w * 0.41, w * 0.59):
        eye_cy = h * 0.31
        dx = (xx - eye_cx) / (w * 0.055)
        dy = (yy - eye_cy) / (h * 0.022)
        mask = np.exp(-(dx * dx + dy * dy) * 1.6)
        src_y = np.clip(yy - h * 0.018 * mask, 0, h - 1)
        for c in range(3):
            shifted = ndimage.map_coordinates(arr[..., c], [src_y, xx], order=1, mode="nearest")
            out[..., c] = out[..., c] * (1.0 - 0.85 * mask) + shifted * (0.85 * mask)
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), mode="RGBA")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    # 1. Clean existing 5 sprites from originals/
    legacy_specs = {
        "idle.png": {"alpha_threshold": 48, "erode_px": 1, "remove_spikes": False},
        "listening.png": {"alpha_threshold": 48, "erode_px": 1, "remove_spikes": False},
        "lonely_lean.png": {"alpha_threshold": 48, "erode_px": 1, "remove_spikes": False},
        "reaching.png": {"alpha_threshold": 135, "erode_px": 2, "remove_spikes": True},
        "warm_smile.png": {"alpha_threshold": 135, "erode_px": 2, "remove_spikes": True},
    }
    for name, kwargs in legacy_specs.items():
        src = ORIG_DIR / name
        if not src.is_file():
            log.warning("Missing legacy original %s", src)
            continue
        cleaned = decontaminate_rgba(Image.open(src), **kwargs)
        cleaned.save(HOLO_DIR / name, "PNG")
        log.info("Cleaned legacy sprite -> %s", name)

    # 2. Extract and grade new reference poses via rembg
    from rembg import new_session, remove

    session = new_session("u2net_human_seg")
    ref_map: dict[str, tuple[str, tuple[float, float, float, float] | None]] = {
        "speaking_closed.png": ("media_1796121353018_af4dd9c4.jpg", None),
        "speaking_small.png": ("media_1796121353040_803cb95f.jpg", None),
        "speaking_wide.png": ("media_1796121113031_5fec6e52.webp", None),
        "thinking.png": ("media_1796121353020_c4423693.jpg", (0.05, 0.02, 0.95, 0.92)),
        "surprised.png": ("media_1796121113058_dab6706d.webp", (0.28, 0.12, 0.85, 0.95)),
    }
    for out_name, (src_name, crop_box) in ref_map.items():
        src = ORIG_DIR / src_name
        if not src.is_file():
            log.warning("Missing reference %s", src)
            continue
        im = Image.open(src).convert("RGB")
        if crop_box is not None:
            w, h = im.size
            im = im.crop((
                int(w * crop_box[0]),
                int(h * crop_box[1]),
                int(w * crop_box[2]),
                int(h * crop_box[3]),
            ))
        cut = remove(im, session=session)
        cleaned = decontaminate_rgba(cut, alpha_threshold=32, erode_px=1, remove_spikes=False)
        fitted = fit_square_rgba(cleaned, TARGET_SIZE)
        graded = grade_hologram_palette(fitted)
        graded = decontaminate_rgba(graded, alpha_threshold=8, erode_px=0, remove_spikes=False)
        graded.save(HOLO_DIR / out_name, "PNG")
        log.info("Generated reference sprite -> %s", out_name)

    # 3. Generate speaking_o.png and blink.png
    small_path = HOLO_DIR / "speaking_small.png"
    if small_path.is_file():
        o_img = make_rounded_o_mouth(Image.open(small_path))
        o_img.save(HOLO_DIR / "speaking_o.png", "PNG")
        log.info("Generated speaking_o.png")

    closed_path = HOLO_DIR / "speaking_closed.png"
    if closed_path.is_file():
        blink_img = make_blink_variant(Image.open(closed_path))
        blink_img.save(HOLO_DIR / "blink.png", "PNG")
        log.info("Generated blink.png")


if __name__ == "__main__":
    main()
