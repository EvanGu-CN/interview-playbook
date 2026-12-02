"""Stage 2 Step 2: Semantic clustering deduplication -> index/clustered.json.

Supports:
  1. OpenAI-compatible Embedding API (`EMBEDDING_API_KEY`) with JSONL breakpoint
     resume cache (`index/cache/embeddings.jsonl`) and default threshold `0.88`.
  2. Optional local `sentence-transformers` backend (`--backend sbert`).
  3. Zero-key local fallback using scikit-learn char + word n-gram TF-IDF cosine
     similarity (`local_tfidf_threshold` from `pipeline/config/profile.yaml`).
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
from scipy import sparse
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.common import (
    CACHE_DIR,
    DEFAULT_CONFIG_PATH,
    INDEX_DIR,
    UPSTREAM_PRIORITY_RANK,
    ApiSettings,
    JsonlCache,
    OpenAICompatClient,
    load_env_and_settings,
    load_profile,
    normalize_for_exact_dedup,
    normalize_for_similarity,
    read_json,
    write_json,
)


def _completeness_score(item: dict[str, Any]) -> tuple[int, int, int]:
    """Score phrasing completeness to pick the clearest canonical_question."""
    title = item.get("title", "")
    is_q = 1 if item.get("source_type") == "question" else 0
    has_qmark = 1 if ("?" in title or "？" in title) else 0
    # Prefer informative 10..65 char phrasing over overly terse tags or verbose transcripts
    length = len(title)
    length_score = length if length <= 65 else max(20, 130 - length)
    return (is_q, has_qmark, length_score)


def _compute_tfidf_vectors(texts: list[str], ngram_range: tuple[int, int] = (2, 4)) -> sparse.csr_matrix:
    """Build L2-normalized combined char_wb + word token TF-IDF sparse CSR matrix."""
    normed = [normalize_for_similarity(t) for t in texts]
    min_df = 2 if len(texts) >= 500 else 1
    char_vec = TfidfVectorizer(
        analyzer="char_wb",
        ngram_range=ngram_range,
        sublinear_tf=True,
        min_df=min_df,
    )
    char_mat = char_vec.fit_transform(normed)

    word_vec = TfidfVectorizer(
        token_pattern=r"(?u)[a-z0-9_+#]+",
        ngram_range=(1, 2),
        sublinear_tf=True,
        min_df=min_df,
    )
    try:
        word_mat = word_vec.fit_transform(normed)
        # Upweight technical English/alphanumeric tokens slightly alongside Chinese char n-grams
        combined = sparse.hstack([char_mat * 1.0, word_mat * 1.25], format="csr")
    except ValueError:
        combined = char_mat.tocsr()

    return normalize(combined, norm="l2").astype(np.float32)


def _compute_api_embeddings(
    items: list[dict[str, Any]],
    settings: ApiSettings,
    cache: JsonlCache,
    dry_run: bool = False,
) -> np.ndarray:
    """Compute normalized embedding vectors via OpenAI-compatible API with JSONL cache."""
    client = OpenAICompatClient(settings)
    missing_indices: list[int] = []
    vectors: list[list[float] | None] = [None] * len(items)

    for idx, item in enumerate(items):
        cache_key = f"{settings.embedding_model}::{normalize_for_exact_dedup(item['title'])}"
        cached = cache.get(cache_key)
        if cached and isinstance(cached.get("embedding"), list):
            vectors[idx] = cached["embedding"]
        else:
            missing_indices.append(idx)

    if missing_indices:
        if dry_run:
            raise RuntimeError(
                f"--dry-run cannot call Embedding API for {len(missing_indices)} uncached items; "
                "use --backend tfidf for dry-run."
            )
        batch_size = settings.embedding_batch_size
        for start in range(0, len(missing_indices), batch_size):
            batch_idxs = missing_indices[start : start + batch_size]
            batch_texts = [items[i]["title"] for i in batch_idxs]
            embs = client.create_embeddings(batch_texts)
            for idx, emb in zip(batch_idxs, embs):
                vectors[idx] = emb
                cache_key = f"{settings.embedding_model}::{normalize_for_exact_dedup(items[idx]['title'])}"
                cache.put(cache_key, {"title": items[idx]["title"], "embedding": emb})

    mat = np.asarray(vectors, dtype=np.float32)
    return normalize(mat, norm="l2")


def _compute_sbert_embeddings(items: list[dict[str, Any]]) -> np.ndarray:
    """Optional local SentenceTransformers backend."""
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer("BAAI/bge-small-zh-v1.5")
    embs = model.encode([x["title"] for x in items], normalize_embeddings=True, show_progress_bar=False)
    return np.asarray(embs, dtype=np.float32)


def _cluster_sparse_ordered(
    ordered_indices: list[int],
    vectors: sparse.csr_matrix,
    threshold: float,
    chunk_size: int = 1024,
) -> list[list[int]]:
    """Mathematically equivalent chunked sparse medoid clustering without dense O(N^2) memory."""
    n = len(ordered_indices)
    x_ord = vectors[ordered_indices].tocsr()
    clusters: list[list[int]] = []
    medoid_pos_to_cluster: dict[int, int] = {}

    for start in range(0, n, chunk_size):
        end = min(n, start + chunk_size)
        # Only compare rows [start:end] against earlier rows [0:end] (medoids always precede current row)
        sims = (x_ord[start:end] @ x_ord[:end].T).tocsr()
        indptr = sims.indptr
        indices = sims.indices
        data = sims.data

        for local_r in range(end - start):
            global_r = start + local_r
            orig_idx = ordered_indices[global_r]
            row_start, row_end = indptr[local_r], indptr[local_r + 1]

            best_cluster = -1
            best_sim = -1.0
            for ptr in range(row_start, row_end):
                col = int(indices[ptr])
                if col >= global_r:
                    continue
                cluster_id = medoid_pos_to_cluster.get(col)
                if cluster_id is None:
                    continue
                sim = float(data[ptr])
                if sim >= threshold and (sim > best_sim or (sim == best_sim and cluster_id < best_cluster)):
                    best_sim = sim
                    best_cluster = cluster_id

            if best_cluster != -1:
                clusters[best_cluster].append(orig_idx)
            else:
                medoid_pos_to_cluster[global_r] = len(clusters)
                clusters.append([orig_idx])

    return clusters


def _cluster_dense_ordered(
    ordered_indices: list[int],
    vectors: np.ndarray,
    threshold: float,
) -> list[list[int]]:
    """Pre-allocated dense buffer medoid clustering (avoids O(N^2) np.vstack reallocations)."""
    n = len(ordered_indices)
    dim = int(vectors.shape[1]) if vectors.ndim == 2 else 0
    clusters: list[list[int]] = []
    medoid_buf = np.empty((n, dim), dtype=np.float32)
    medoid_count = 0

    for idx in ordered_indices:
        vec = vectors[idx]
        if medoid_count == 0:
            clusters.append([idx])
            medoid_buf[0] = vec
            medoid_count = 1
            continue

        sims = medoid_buf[:medoid_count] @ vec
        best_cluster = int(np.argmax(sims))
        best_sim = float(sims[best_cluster])
        if best_sim >= threshold:
            clusters[best_cluster].append(idx)
        else:
            clusters.append([idx])
            medoid_buf[medoid_count] = vec
            medoid_count += 1

    return clusters


def cluster_items(
    items: list[dict[str, Any]],
    vectors: np.ndarray | sparse.spmatrix,
    threshold: float,
) -> list[dict[str, Any]]:
    """Medoid-anchored cosine similarity clustering (prevents transitive chain drift)."""
    if not items:
        return []

    ordered_indices = sorted(
        range(len(items)),
        key=lambda i: (
            0 if items[i].get("source_type") == "question" else 1,
            -int(items[i].get("frequency", 1)),
            -UPSTREAM_PRIORITY_RANK.get(items[i].get("upstream_priority", ""), 0),
            -_completeness_score(items[i])[2],
            items[i]["id"],
        ),
    )

    if sparse.issparse(vectors):
        clusters = _cluster_sparse_ordered(ordered_indices, vectors.tocsr(), threshold=threshold)
    else:
        clusters = _cluster_dense_ordered(ordered_indices, np.asarray(vectors, dtype=np.float32), threshold=threshold)

    clustered_records: list[dict[str, Any]] = []
    for member_idxs in clusters:
        members = [items[i] for i in member_idxs]
        # Canonical question: most complete phrasing (preferring Q-* on ties)
        best_canon_member = max(
            members,
            key=lambda m: (
                _completeness_score(m),
                UPSTREAM_PRIORITY_RANK.get(m.get("upstream_priority", ""), 0),
                int(m.get("frequency", 1)),
            ),
        )
        # Primary metadata holder: prefer Q-* with highest priority/frequency
        primary_meta = min(
            members,
            key=lambda m: (
                0 if m.get("source_type") == "question" else 1,
                -UPSTREAM_PRIORITY_RANK.get(m.get("upstream_priority", ""), 0),
                -int(m.get("frequency", 1)),
                m["id"],
            ),
        )

        canonical_question = best_canon_member["title"]
        total_frequency = sum(int(m.get("frequency", 1)) for m in members)

        source_ids: list[str] = []
        seen_ids: set[str] = set()
        variants: list[str] = []
        seen_variants: set[str] = {canonical_question}
        collections: list[dict[str, str]] = []
        seen_cols: set[str] = set()
        categories: list[str] = []
        topics: list[str] = []
        keywords: list[str] = []
        source_refs: list[str] = []

        for m in members:
            for sid in m.get("source_ids") or [m["id"]]:
                if sid not in seen_ids:
                    seen_ids.add(sid)
                    source_ids.append(sid)
            for candidate_title in [m["title"], *m.get("variants", [])]:
                if candidate_title and candidate_title not in seen_variants:
                    seen_variants.add(candidate_title)
                    variants.append(candidate_title)
            for col in m.get("collections", []):
                cid = col.get("id", "")
                if cid and cid not in seen_cols:
                    seen_cols.add(cid)
                    collections.append(col)
            for cat in m.get("categories") or ([m["category"]] if m.get("category") else []):
                if cat and cat not in categories:
                    categories.append(cat)
            for tp in m.get("topics") or ([m["topic"]] if m.get("topic") else []):
                if tp and tp not in topics:
                    topics.append(tp)
            for kw in m.get("keywords", []):
                if kw and kw not in keywords:
                    keywords.append(kw)
            for ref in m.get("source_refs", []):
                if ref and ref not in source_refs:
                    source_refs.append(ref)

        clustered_records.append(
            {
                "id": primary_meta["id"],
                "canonical_question": canonical_question,
                "variants": variants,
                "frequency": total_frequency,
                "cluster_size": len(members),
                "source_ids": source_ids,
                "source_type": primary_meta.get("source_type", ""),
                "category": primary_meta.get("category", ""),
                "category_title": primary_meta.get("category_title", ""),
                "categories": categories,
                "topic": primary_meta.get("topic", ""),
                "topics": topics,
                "question_type": primary_meta.get("question_type", ""),
                "level": primary_meta.get("level", ""),
                "upstream_priority": primary_meta.get("upstream_priority", ""),
                "focus": primary_meta.get("focus", ""),
                "keywords": keywords,
                "collections": collections,
                "source_refs": source_refs[:15],
                "updated_at": primary_meta.get("updated_at", ""),
            }
        )

    clustered_records.sort(
        key=lambda item: (
            -item["frequency"],
            -UPSTREAM_PRIORITY_RANK.get(item.get("upstream_priority", ""), 0),
            0 if item.get("source_type") == "question" else 1,
            item["id"],
        )
    )
    return clustered_records


def resolve_backend_and_threshold(
    backend: str,
    threshold: float | None,
    settings: ApiSettings,
    profile: dict[str, Any],
    dry_run: bool,
) -> tuple[str, float]:
    """Resolve effective similarity backend and threshold."""
    dedup_cfg = profile.get("dedup", {})
    api_thresh = float(dedup_cfg.get("similarity_threshold", 0.88))
    tfidf_thresh = float(dedup_cfg.get("local_tfidf_threshold", 0.68))

    if backend == "auto":
        if settings.embedding_api_key and not dry_run:
            chosen = "api"
        else:
            chosen = "tfidf"
    else:
        chosen = backend

    if threshold is not None:
        return chosen, float(threshold)
    return chosen, (api_thresh if chosen in ("api", "sbert") else tfidf_thresh)


def run_dedup(
    input_path: Path = INDEX_DIR / "raw_parsed.json",
    output_path: Path = INDEX_DIR / "clustered.json",
    config_path: Path = DEFAULT_CONFIG_PATH,
    limit: int = 0,
    threshold: float | None = None,
    backend: str = "auto",
    dry_run: bool = False,
) -> dict[str, Any]:
    """Execute Stage 2 Step 2 semantic clustering."""
    settings = load_env_and_settings()
    profile = load_profile(config_path)

    if input_path.exists():
        raw_payload = read_json(input_path)
        items = list(raw_payload.get("items", []))
    elif dry_run:
        from pipeline.parse_mianstack import run_parse

        raw_payload = run_parse(limit=limit or 50, dry_run=True)
        items = list(raw_payload.get("items", []))
    else:
        raise FileNotFoundError(f"Input not found: {input_path}. Run parse_mianstack.py first.")

    if limit > 0:
        items = items[:limit]

    effective_backend, effective_threshold = resolve_backend_and_threshold(
        backend=backend,
        threshold=threshold,
        settings=settings,
        profile=profile,
        dry_run=dry_run,
    )

    if effective_backend == "api":
        cache = JsonlCache(CACHE_DIR / "embeddings.jsonl", key_field="key")
        vectors = _compute_api_embeddings(items, settings, cache, dry_run=dry_run)
    elif effective_backend == "sbert":
        vectors = _compute_sbert_embeddings(items)
    else:
        ngram_cfg = profile.get("dedup", {}).get("char_ngram_range", [2, 4])
        vectors = _compute_tfidf_vectors(
            [x["title"] for x in items],
            ngram_range=(int(ngram_cfg[0]), int(ngram_cfg[1])),
        )

    clustered = cluster_items(items, vectors, threshold=effective_threshold)
    merged_clusters = sum(1 for c in clustered if c["cluster_size"] > 1)

    payload = {
        "meta": {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "input_count": len(items),
            "clustered_count": len(clustered),
            "semantic_clusters_merged": merged_clusters,
            "reduction_count": len(items) - len(clustered),
            "backend": effective_backend,
            "threshold": effective_threshold,
            "fallback_reason": (
                ""
                if effective_backend != "tfidf"
                else "EMBEDDING_API_KEY 未配置或处于 dry-run 模式，已降级为本地 char+word n-gram TF-IDF 余弦相似度聚类"
            ),
        },
        "items": clustered,
    }
    if not dry_run:
        write_json(output_path, payload)
    return payload


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Semantic deduplication and clustering.")
    parser.add_argument("--input", type=Path, default=INDEX_DIR / "raw_parsed.json", help="Input raw_parsed.json path.")
    parser.add_argument("--output", type=Path, default=INDEX_DIR / "clustered.json", help="Output clustered.json path.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH, help="Path to profile.yaml.")
    parser.add_argument("--limit", type=int, default=0, help="Process at most N items (0 = all).")
    parser.add_argument("--threshold", type=float, default=None, help="Override cosine similarity threshold.")
    parser.add_argument(
        "--backend",
        choices=("auto", "api", "sbert", "tfidf"),
        default="auto",
        help="Embedding backend (default: auto).",
    )
    parser.add_argument("--dry-run", action="store_true", help="Run without calling paid API or writing output.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    payload = run_dedup(
        input_path=args.input,
        output_path=args.output,
        config_path=args.config,
        limit=args.limit,
        threshold=args.threshold,
        backend=args.backend,
        dry_run=args.dry_run,
    )
    meta = payload["meta"]
    mode = "[DRY-RUN]" if args.dry_run else "[SAVED]"
    if meta["fallback_reason"]:
        print(f"[INFO] {meta['fallback_reason']}")
    print(
        f"{mode} dedup_cluster: input={meta['input_count']} -> clusters={meta['clustered_count']} "
        f"(merged_clusters={meta['semantic_clusters_merged']}, reduced={meta['reduction_count']}, "
        f"backend={meta['backend']}, threshold={meta['threshold']}) -> {args.output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
