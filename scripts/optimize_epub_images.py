#!/usr/bin/env python3
"""Reduce EPUB image payloads while retaining every image and its pixel dimensions."""
from pathlib import Path
from PIL import Image
import io
import sys

ROOTS = [Path("build") / sys.argv[-1]] if len(sys.argv) > 1 else [Path("build/biology-2e"), Path("build/concepts-biology")]
JPEG_QUALITY = 82
PHOTO_PNG_QUALITY = 88
total_before = total_after = converted = recompressed = kept_png = 0

for root in ROOTS:
    for path in root.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in {".jpg", ".jpeg", ".png"}:
            continue
        before = path.stat().st_size
        total_before += before
        result_path = path
        try:
            with Image.open(path) as im:
                im.load()
                original_size = im.size
                has_alpha = "A" in im.getbands() or "transparency" in im.info
                if path.suffix.lower() in {".jpg", ".jpeg"}:
                    # Keep dimensions and colour mode; use high-quality optimized JPEG.
                    if im.mode not in ("RGB", "L"):
                        im = im.convert("RGB")
                    out = io.BytesIO()
                    im.save(out, format="JPEG", quality=JPEG_QUALITY,
                            optimize=False, progressive=False, subsampling=0)
                    data = out.getvalue()
                    if len(data) < before:
                        path.write_bytes(data)
                        recompressed += 1
                else:
                    # Keep diagrams, line art, and transparent images losslessly.
                    # Only convert very complex, opaque photographic PNGs to high-quality JPEG.
                    # Classify using a small thumbnail; scanning every source pixel
                    # in Python is unnecessarily expensive for this large textbook.
                    sample = im.convert("RGB")
                    sample.thumbnail((256, 256))
                    colors = sample.getcolors(maxcolors=4096)
                    complex_photo = (not has_alpha and colors is None and
                                     sample.entropy() >= 6.5 and
                                     im.width >= 700 and im.height >= 500)
                    if complex_photo:
                        rgb = im.convert("RGB")
                        out = io.BytesIO()
                        rgb.save(out, format="JPEG", quality=PHOTO_PNG_QUALITY,
                                 optimize=True, progressive=True, subsampling=0)
                        data = out.getvalue()
                        if len(data) < before * 0.92:
                            # Change the Markdown/resource extension and every reference safely.
                            new_path = path.with_name(path.stem + "-optimized.jpg")
                            if new_path.exists():
                                raise RuntimeError(f"refusing to overwrite {new_path}")
                            new_path.write_bytes(data)
                            path.unlink()
                            result_path = new_path
                            for md in root.glob("*.md"):
                                text = md.read_text(encoding="utf-8")
                                old_ref = path.relative_to(root).as_posix()
                                new_ref = new_path.relative_to(root).as_posix()
                                if old_ref in text:
                                    md.write_text(text.replace(old_ref, new_ref), encoding="utf-8")
                            converted += 1
                        else:
                            kept_png += 1
                    else:
                        # Pillow's optimize path is lossless and keeps the PNG format.
                        out = io.BytesIO()
                        im.save(out, format="PNG", optimize=True)
                        data = out.getvalue()
                        if len(data) < before:
                            path.write_bytes(data)
                        kept_png += 1
            total_after += result_path.stat().st_size
        except Exception as exc:
            raise SystemExit(f"Image optimization failed for {path}: {exc}") from exc

saved = total_before - total_after
print(f"Image optimization: {recompressed} JPEGs recompressed at quality {JPEG_QUALITY}; "
      f"{converted} complex opaque PNGs converted to JPEG at quality {PHOTO_PNG_QUALITY}; "
      f"{kept_png} PNGs retained; bytes before={total_before:,}, after={total_after:,}, "
      f"saved={saved:,} ({saved / total_before:.1%})")
