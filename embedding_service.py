import os
import io
import sqlite3
import threading
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import time
import numpy as np
import faiss
import torch
from PIL import Image as PILImage
from transformers import AutoProcessor, AutoModel
from concurrent.futures import ThreadPoolExecutor
import uuid
# Stores recent AI search results: {search_id: {"codes": [...], "created_at": float}}
_ai_search_cache: Dict[str, dict] = {}
_ai_cache_lock = threading.Lock()
MAX_AI_CACHE_ENTRIES = 50

from config import (
    DB_PATH,
    EMBEDDINGS_DB_PATH,
    FAISS_INDEX_PATH,
    SIGLIP_MODEL_NAME,
    COL_STYLE,
    HF_CACHE_DIR
)

# Thread-safe locks and in-memory state
_model_lock = threading.Lock()
_index_lock = threading.RLock()
_sync_lock = threading.Lock()

_processor = None
_model = None
_device = "cuda" if torch.cuda.is_available() else "cpu"

_faiss_index: Optional[faiss.IndexFlatIP] = None
_id_to_meta: List[Tuple[str, str]] = []  # Maps FAISS row idx -> (style_code, image_type)

embedding_status = {
    "is_indexing": False,
    "indexed_vectors": 0,
    "pending": 0,
    "step": "Idle",
}

def save_ai_search_results(ordered_codes: List[str]) -> str:
    """Saves ranked style codes in memory and returns a short search ID."""
    search_id = str(uuid.uuid4())
    with _ai_cache_lock:
        # Keep memory bounded by evicting oldest entries beyond MAX_AI_CACHE_ENTRIES
        while len(_ai_search_cache) >= MAX_AI_CACHE_ENTRIES:
            oldest_key = next(iter(_ai_search_cache))
            _ai_search_cache.pop(oldest_key, None)
        _ai_search_cache[search_id] = {
            "codes": list(ordered_codes),
            "created_at": time.time(),
        }
    return search_id


def get_ai_search_results(search_id: Optional[str]) -> Optional[List[str]]:
    """Retrieves ranked style codes for a given search_id (None if not provided)."""
    if not search_id:
        return None
    with _ai_cache_lock:
        entry = _ai_search_cache.get(search_id)
        return entry["codes"] if entry else []
    
    
def _get_emb_db() -> sqlite3.Connection:
    conn = sqlite3.connect(EMBEDDINGS_DB_PATH, timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    return conn


def init_embeddings_db():
    """Creates embeddings.db table if it does not exist yet."""
    conn = _get_emb_db()
    with conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS style_embeddings (
                style_code TEXT NOT NULL,
                image_type TEXT NOT NULL,      -- '500' or 'sketch'
                file_path TEXT NOT NULL,
                mtime REAL NOT NULL,
                embedding BLOB NOT NULL,       -- float32 numpy bytes
                PRIMARY KEY (style_code, image_type)
            );
        """)
    conn.close()


def _load_siglip_model():
    """Lazy-loads Google SigLIP 2 model and processor once into memory."""
    global _processor, _model

    if _model is not None and _processor is not None:
        return _processor, _model

    with _model_lock:
        if _model is None or _processor is None:
            print(f"[INFO] Loading SigLIP 2 model from {SIGLIP_MODEL_NAME} on {_device.upper()}...")

            _processor = AutoProcessor.from_pretrained(
                SIGLIP_MODEL_NAME,
                local_files_only=True
            )

            _model = AutoModel.from_pretrained(
                SIGLIP_MODEL_NAME,
                local_files_only=True,
                low_cpu_mem_usage=True,
            )

            _model.to(_device)
            _model.eval()

            print("[SUCCESS] SigLIP 2 model loaded and ready.")

    return _processor, _model


def _extract_tensor(output) -> torch.Tensor:
    """Handles both Tensor and ModelOutput objects across transformers versions."""
    if isinstance(output, torch.Tensor):
        return output
    if hasattr(output, "pooler_output") and output.pooler_output is not None:
        return output.pooler_output
    return output[0]


def _prepare_clean_image(img: PILImage.Image) -> PILImage.Image:
    """Flattens transparency onto a crisp white background and converts to RGB."""
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        bg = PILImage.new("RGB", img.size, (255, 255, 255))
        rgba = img.convert("RGBA")
        bg.paste(rgba, mask=rgba.split()[3])
        return bg
    return img.convert("RGB")


def encode_images_batch(pil_images: List[PILImage.Image]) -> np.ndarray:
    """Encodes a batch of PIL images into L2-normalized float32 embeddings."""
    processor, model = _load_siglip_model()
    clean_imgs = [_prepare_clean_image(im) for im in pil_images]
    inputs = processor(images=clean_imgs, return_tensors="pt").to(_device)

    with torch.inference_mode():
        feats = _extract_tensor(model.get_image_features(**inputs))
        feats = feats / feats.norm(p=2, dim=-1, keepdim=True)

    return feats.cpu().numpy().astype("float32")


def encode_text_query(text_query: str) -> np.ndarray:
    """Encodes a natural language prompt into an L2-normalized float32 embedding."""
    processor, model = _load_siglip_model()
    # SigLIP 2 expects padding='max_length' and max_length=64
    inputs = processor(
        text=[text_query.strip()],
        padding="max_length",
        max_length=64,
        truncation=True,
        return_tensors="pt",
    ).to(_device)

    with torch.no_grad():
        feats = _extract_tensor(model.get_text_features(**inputs))
        feats = feats / feats.norm(p=2, dim=-1, keepdim=True)

    return feats.cpu().numpy().astype("float32")


def rebuild_faiss_from_db():
    """Loads all saved vectors from embeddings.db into an in-memory FAISS index and saves to disk."""
    global _faiss_index, _id_to_meta
    init_embeddings_db()

    conn = _get_emb_db()
    rows = conn.execute(
        "SELECT style_code, image_type, embedding FROM style_embeddings ORDER BY style_code ASC, image_type ASC;"
    ).fetchall()
    conn.close()

    with _index_lock:
        if not rows:
            _faiss_index = None
            _id_to_meta = []
            embedding_status["indexed_vectors"] = 0
            return

        new_meta: List[Tuple[str, str]] = []
        vectors: List[np.ndarray] = []

        for r in rows:
            vec = np.frombuffer(r["embedding"], dtype="float32")
            if vec.size > 0:
                new_meta.append((r["style_code"], r["image_type"]))
                vectors.append(vec)

        if not vectors:
            _faiss_index = None
            _id_to_meta = []
            embedding_status["indexed_vectors"] = 0
            return

        mat = np.vstack(vectors).astype("float32")
        dim = mat.shape[1]
        index = faiss.IndexFlatIP(dim)  # Inner Product on normalized vectors == Cosine Similarity
        index.add(mat)

        _faiss_index = index
        _id_to_meta = new_meta
        embedding_status["indexed_vectors"] = len(new_meta)

        try:
            faiss.write_index(index, FAISS_INDEX_PATH)
        except Exception as e:
            print(f"[WARNING] Could not write FAISS index to disk: {e}")


def sync_new_embeddings(batch_size: int = 64):
    """
    Incrementally embeds ONLY new or modified 500x500 and Sketch images.
    Saves to embeddings.db after every batch so progress is never lost if interrupted.
    """
    if not _sync_lock.acquire(blocking=False):
        print("[INFO] Embedding sync already running; skipping duplicate trigger.")
        return

    try:
        init_embeddings_db()
        rebuild_faiss_from_db()

        if not os.path.exists(DB_PATH):
            print("[WARNING] catalog.db not found yet; skipping embedding sync.")
            return

        embedding_status["is_indexing"] = True
        embedding_status["step"] = "Checking for new 500 & Sketch images..."

        # 1. Read resolved 500 and Sketch paths from catalog.db
        cat_conn = sqlite3.connect(DB_PATH, timeout=30.0)
        cat_conn.row_factory = sqlite3.Row
        style_rows = cat_conn.execute(
            f"SELECT {COL_STYLE} as style_code, image_500_path, image_ld_path FROM styles;"
        ).fetchall()
        cat_conn.close()

        # 2. Load already-indexed file paths from embeddings.db (instant in-memory lookup)
        emb_conn = _get_emb_db()
        existing_paths = {
            (r["style_code"], r["image_type"]): r["file_path"]
            for r in emb_conn.execute("SELECT style_code, image_type, file_path FROM style_embeddings;").fetchall()
        }

        # 3. Collect only new or changed file paths (zero slow disk checks)
        to_process: List[Tuple[str, str, str, float]] = []
        valid_keys = set()

        for r in style_rows:
            s_code = str(r["style_code"] or "").strip()
            if not s_code:
                continue

            for img_type, col_key in [("500", "image_500_path"), ("sketch", "image_ld_path")]:
                p_str = r[col_key]
                if not p_str:
                    continue
                valid_keys.add((s_code, img_type))
                if existing_paths.get((s_code, img_type)) != p_str:
                    to_process.append((s_code, img_type, p_str, 0.0))

        # Remove stale embeddings if an image was deleted from disk
        stale_keys = set(existing_paths.keys()) - valid_keys
        if stale_keys:
            with emb_conn:
                emb_conn.executemany(
                    "DELETE FROM style_embeddings WHERE style_code = ? AND image_type = ?;",
                    list(stale_keys),
                )

        total_pending = len(to_process)
        embedding_status["pending"] = total_pending

        if total_pending == 0:
            emb_conn.close()
            if stale_keys:
                rebuild_faiss_from_db()
            embedding_status["is_indexing"] = False
            embedding_status["step"] = "Up to date"
            print(f"[INFO] AI Embeddings up-to-date ({embedding_status['indexed_vectors']:,} vectors ready).")
            return

        print(f"[INFO] Generating SigLIP 2 embeddings for {total_pending:,} new/updated images...",flush=True)

        # 4. Process in batches and commit incrementally
        processed_count = 0
        sync_start_time = time.time()

        def _format_eta(seconds: float) -> str:
            secs = max(0, int(seconds))
            hrs, rem = divmod(secs, 3600)
            mins, s = divmod(rem, 60)
            if hrs > 0:
                return f"{hrs}h {mins}m {s}s"
            if mins > 0:
                return f"{mins}m {s}s"
            return f"{s}s"

        def _load_single_image(item: Tuple[str, str, str, float]):
            s_code, img_type, p_str, mtime = item
            try:
                with PILImage.open(p_str) as im:
                    im.load()
                    return (s_code, img_type, p_str, mtime), _prepare_clean_image(im)
            except Exception:
                return None

        def _fetch_chunk_parallel(executor: ThreadPoolExecutor, chunk: List[Tuple[str, str, str, float]]):
            batch_meta = []
            batch_imgs = []
            for res in executor.map(_load_single_image, chunk):
                if res is not None:
                    meta, clean_im = res
                    batch_meta.append(meta)
                    batch_imgs.append(clean_im)
            return batch_meta, batch_imgs

        chunks = [to_process[i : i + batch_size] for i in range(0, total_pending, batch_size)]

        with ThreadPoolExecutor(max_workers=6) as io_executor:
            # Kick off fetching Batch 0 immediately
            next_future = io_executor.submit(_fetch_chunk_parallel, io_executor, chunks[0]) if chunks else None

            for idx, chunk in enumerate(chunks):
                # Wait for current batch images (already downloaded in background)
                batch_meta, batch_imgs = next_future.result()

                # Immediately start fetching the NEXT batch while CPU encodes the current one
                if idx + 1 < len(chunks):
                    next_future = io_executor.submit(_fetch_chunk_parallel, io_executor, chunks[idx + 1])
                else:
                    next_future = None

                if batch_imgs:
                    vectors = encode_images_batch(batch_imgs)
                    records = [
                        (s_code, img_type, p_str, mtime, vec.tobytes())
                        for (s_code, img_type, p_str, mtime), vec in zip(batch_meta, vectors)
                    ]
                    with emb_conn:
                        emb_conn.executemany(
                            """
                            INSERT OR REPLACE INTO style_embeddings
                            (style_code, image_type, file_path, mtime, embedding)
                            VALUES (?, ?, ?, ?, ?);
                            """,
                            records,
                        )

                processed_count += len(chunk)
                elapsed = max(0.001, time.time() - sync_start_time)
                rate = processed_count / elapsed
                remaining = max(0, total_pending - processed_count)
                eta_str = _format_eta(remaining / rate) if rate > 0 else "calculating..."
                pct = (processed_count / total_pending) * 100.0

                embedding_status["pending"] = remaining
                embedding_status["step"] = f"Embedding: {processed_count:,}/{total_pending:,} ({pct:.1f}%) • ETA {eta_str}"

                print(
                    f"[INFO] AI Embeddings: {processed_count:,}/{total_pending:,} ({pct:.1f}%) "
                    f"| Speed: {rate:.1f} img/s | ETA: {eta_str}",
                    flush=True,
                )

                # Refresh live FAISS index every 256 images so searches work even while indexing
                if processed_count % 256 == 0 or processed_count == total_pending:
                    rebuild_faiss_from_db()

        emb_conn.close()
        embedding_status["is_indexing"] = False
        embedding_status["step"] = "Up to date"
        print(f"[SUCCESS] AI Embedding sync complete! Total vectors: {embedding_status['indexed_vectors']:,}")

    except Exception as e:
        embedding_status["is_indexing"] = False
        embedding_status["step"] = f"Error: {e}"
        print(f"[ERROR] Embedding sync failed: {e}")
    finally:
        _sync_lock.release()


def _search_vector(query_vec: np.ndarray, top_k_styles: int = 2000, is_text: bool = False) -> Dict[str, float]:
    """
    Searches FAISS across both 500 and Sketch vectors, deduplicates by style_code
    keeping the highest score, and returns an ordered dict {style_code: match_percent}.
    """
    with _index_lock:
        if _faiss_index is None or not _id_to_meta:
            return {}

        # Search 2.5x vectors to account for styles having both 500 and sketch entries
        raw_k = min(len(_id_to_meta), top_k_styles * 3)
        scores, indices = _faiss_index.search(query_vec, raw_k)

        best_raw_by_style: Dict[str, float] = {}
        for sim, idx in zip(scores[0], indices[0]):
            if idx < 0 or idx >= len(_id_to_meta):
                continue
            s_code, _ = _id_to_meta[idx]
            sim_val = float(sim)
            if s_code not in best_raw_by_style or sim_val > best_raw_by_style[s_code]:
                best_raw_by_style[s_code] = sim_val

    # Sort styles by highest similarity score descending
    sorted_styles = sorted(best_raw_by_style.items(), key=lambda x: x[1], reverse=True)[:top_k_styles]

    results: Dict[str, float] = {}
    for s_code, raw_sim in sorted_styles:
        if is_text:
            # Calibrate SigLIP 2 text-image cosine range (~0.10-0.34) to intuitive 15%-99% badge
            pct = ((raw_sim - 0.08) / 0.26) * 84.0 + 15.0
            pct = round(min(99.0, max(12.0, pct)), 1)
        else:
            pct = round(min(100.0, max(0.0, raw_sim * 100.0)), 1)
        results[s_code] = pct

    return results


def search_by_image_bytes(image_bytes: bytes, top_k_styles: int = 2000) -> Dict[str, float]:
    """Finds top visually similar styles from uploaded/cropped image bytes."""
    with PILImage.open(io.BytesIO(image_bytes)) as im:
        im.load()
        q_vec = encode_images_batch([im.copy()])
    return _search_vector(q_vec, top_k_styles=top_k_styles, is_text=False)


def search_by_text(text_query: str, top_k_styles: int = 2000) -> Dict[str, float]:
    """Finds top matching styles from a natural language description."""
    if not text_query or not text_query.strip():
        return {}
    q_vec = encode_text_query(text_query)
    return _search_vector(q_vec, top_k_styles=top_k_styles, is_text=True)

