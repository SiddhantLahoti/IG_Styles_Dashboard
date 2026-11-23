import os
import csv
import sqlite3
import zipfile
from io import BytesIO
from concurrent.futures import ThreadPoolExecutor
from PIL import Image

DB_PATH = "catalog.db"
ZIP_PATH = "kaggle_images.zip"
MANIFEST_PATH = "manifest.csv"
MAX_SIZE = 512
WORKERS = 8

def _prepare_resized_jpeg(item):
    idx, style_code, img_type, path = item
    try:
        mtime = os.path.getmtime(path)
        with Image.open(path) as im:
            # Composite transparent PNGs/sketches onto a clean white background
            if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
                rgba = im.convert("RGBA")
                bg = Image.new("RGB", rgba.size, (255, 255, 255))
                bg.paste(rgba, mask=rgba.split()[3])
                im = bg
            elif im.mode != "RGB":
                im = im.convert("RGB")

            # Resize only if larger than 512x512, preserving exact aspect ratio
            if max(im.size) > MAX_SIZE:
                im.thumbnail((MAX_SIZE, MAX_SIZE), Image.Resampling.LANCZOS)

            buf = BytesIO()
            im.save(buf, format="JPEG", quality=92, optimize=True)
            return (style_code, img_type, path, mtime, f"{idx}.jpg", buf.getvalue())
    except Exception:
        return None

def main():
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("SELECT Dmcd, image_500_path, image_ld_path FROM styles;").fetchall()
    conn.close()

    tasks = []
    idx = 0
    for s_code, p500, pld in rows:
        if not s_code:
            continue
        code_clean = str(s_code).strip()
        for img_type, path in [("500", p500), ("sketch", pld)]:
            if path and str(path).strip():
                tasks.append((idx, code_clean, img_type, str(path).strip()))
                idx += 1

    print(f"Found {len(tasks):,} candidate paths. Fetching & resizing to {MAX_SIZE}x{MAX_SIZE}...")

    saved_count = 0
    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_STORED) as zf, \
         open(MANIFEST_PATH, "w", newline="", encoding="utf-8") as f, \
         ThreadPoolExecutor(max_workers=WORKERS) as executor:

        writer = csv.writer(f)
        writer.writerow(["style_code", "image_type", "orig_path", "mtime", "zip_name"])

        for result in executor.map(_prepare_resized_jpeg, tasks, chunksize=32):
            if result is None:
                continue
            style_code, img_type, orig_path, mtime, zip_name, jpg_bytes = result
            zf.writestr(zip_name, jpg_bytes)
            writer.writerow([style_code, img_type, orig_path, mtime, zip_name])
            saved_count += 1

            if saved_count % 10000 == 0:
                size_gb = os.path.getsize(ZIP_PATH) / (1024 ** 3)
                print(f"Packed {saved_count:,} images | Current ZIP size: {size_gb:.2f} GB")

    final_gb = os.path.getsize(ZIP_PATH) / (1024 ** 3)
    print(f"Done! Packed {saved_count:,} images into {ZIP_PATH} ({final_gb:.2f} GB).")

if __name__ == "__main__":
    main()