"""Stage 2 Step 1: Parse upstream/mianstack into exact-deduped raw records.

Reads strictly from `upstream/mianstack` (read-only):
  - `categories.json`
  - `aliases.json`
  - `questions/Q-*.md` (JSON frontmatter only; never copies answer bodies)
  - `collections/COL-*.json` (`reviewStatus == "confirmed"` items only)

Performs literal exact deduplication (after stripping numbering prefixes,
unifying NFKC full/half-width characters, and collapsing punctuation/spaces)
and outputs `index/raw_parsed.json`.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.common import (
    INDEX_DIR,
    KNOWLEDGE_BASE_DIR,
    UPSTREAM_DIR,
    UPSTREAM_PRIORITY_RANK,
    clean_display_title,
    normalize_for_exact_dedup,
    read_json,
    write_json,
)

_QUESTION_FILE_RE = re.compile(r"^Q-(\d+)\.md$")
_COLLECTION_FILE_RE = re.compile(r"^COL-[A-Z0-9-]+\.json$")
_FRONTMATTER_RE = re.compile(r"^---\r?\n([\s\S]*?)\r?\n---")


def _extract_q_num(item_id: str) -> int:
    match = re.match(r"^Q-(\d+)$", item_id)
    return int(match.group(1)) if match else 10**9


def _parse_json_frontmatter(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    match = _FRONTMATTER_RE.match(text)
    if not match:
        raise ValueError(f"Missing JSON frontmatter in {path}")
    data = json.loads(match.group(1))
    if not isinstance(data, dict):
        raise ValueError(f"Frontmatter is not a JSON object in {path}")
    return data


def load_upstream_records(upstream_dir: Path = UPSTREAM_DIR) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Load raw question and confirmed collection records from `upstream/mianstack`."""
    if not upstream_dir.exists():
        raise FileNotFoundError(f"Upstream directory not found: {upstream_dir}")

    categories_raw = read_json(upstream_dir / "categories.json")
    category_map = {c["id"]: c["title"] for c in categories_raw}

    aliases_raw = read_json(upstream_dir / "aliases.json")
    aliases_by_target: dict[str, list[str]] = defaultdict(list)
    for entry in aliases_raw:
        if entry.get("from") and entry.get("to"):
            aliases_by_target[entry["to"]].append(entry["from"])

    raw_records: list[dict[str, Any]] = []
    q_count = 0
    col_file_count = 0
    col_item_count = 0

    questions_dir = upstream_dir / "questions"
    if questions_dir.exists():
        for path in sorted(questions_dir.iterdir()):
            if not path.is_file() or not _QUESTION_FILE_RE.match(path.name):
                continue
            meta = _parse_json_frontmatter(path)
            qid = str(meta["id"])
            title = str(meta["title"]).strip()
            cat_id = str(meta.get("category", "")).strip()
            retired_aliases = sorted(set(aliases_by_target.get(qid, [])))
            raw_records.append(
                {
                    "id": qid,
                    "source_type": "question",
                    "raw_title": title,
                    "clean_title": clean_display_title(title) or title,
                    "category": cat_id,
                    "category_title": category_map.get(cat_id, cat_id),
                    "topic": str(meta.get("topic", "")).strip(),
                    "question_type": str(meta.get("type", "")).strip(),
                    "level": str(meta.get("level", "")).strip(),
                    "upstream_priority": str(meta.get("priority", "")).strip(),
                    "focus": str(meta.get("focus", "")).strip(),
                    "answer_status": str(meta.get("answerStatus", "")).strip(),
                    "updated_at": str(meta.get("updatedAt", "")).strip(),
                    "keywords": list(meta.get("aliases") or []),
                    "retired_aliases": retired_aliases,
                    "collection": None,
                    "source_url": f"https://mianstack.com/question/{qid.lower()}",
                }
            )
            q_count += 1

    collections_dir = upstream_dir / "collections"
    if collections_dir.exists():
        for path in sorted(collections_dir.iterdir()):
            if not path.is_file() or not _COLLECTION_FILE_RE.match(path.name):
                continue
            col_data = read_json(path)
            col_file_count += 1
            col_id = str(col_data["id"])
            col_title = str(col_data["title"])
            coverage = [str(c) for c in col_data.get("coverage", [])]
            cat_id = coverage[0] if coverage else ""
            for item in col_data.get("items", []):
                if item.get("reviewStatus") != "confirmed":
                    continue
                item_id = str(item["id"])
                orig_title = str(item["originalTitle"]).strip()
                raw_records.append(
                    {
                        "id": item_id,
                        "source_type": "collection_item",
                        "raw_title": orig_title,
                        "clean_title": clean_display_title(orig_title) or orig_title,
                        "category": cat_id,
                        "category_title": category_map.get(cat_id, cat_id),
                        "topic": col_title,
                        "question_type": "",
                        "level": "",
                        "upstream_priority": "",
                        "focus": "",
                        "answer_status": "",
                        "updated_at": str(col_data.get("lastCheckedAt", "")).strip(),
                        "keywords": [],
                        "retired_aliases": [],
                        "collection": {
                            "id": col_id,
                            "title": col_title,
                            "coverage": coverage,
                        },
                        "source_url": str(item.get("sourceUrl", "")).strip(),
                    }
                )
                col_item_count += 1

    stats = {
        "upstream_questions": q_count,
        "upstream_collections": col_file_count,
        "upstream_confirmed_collection_items": col_item_count,
        "total_raw_records": len(raw_records),
    }
    return raw_records, stats


def exact_deduplicate(raw_records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group records by literal normalized key and merge exact duplicates."""
    buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for rec in raw_records:
        key = normalize_for_exact_dedup(rec["raw_title"])
        if not key:
            key = f"__raw__{rec['id']}"
        buckets[key].append(rec)

    deduped: list[dict[str, Any]] = []
    for norm_key, members in buckets.items():
        # Choose best primary record: prefer Q-* > upstream priority > smaller Q number > cleaner length
        members_sorted = sorted(
            members,
            key=lambda m: (
                0 if m["source_type"] == "question" else 1,
                -UPSTREAM_PRIORITY_RANK.get(m["upstream_priority"], 0),
                _extract_q_num(m["id"]),
                m["id"],
            ),
        )
        primary = members_sorted[0]

        source_ids: list[str] = []
        seen_ids: set[str] = set()
        variants: list[str] = []
        seen_variants: set[str] = {primary["clean_title"]}
        collections: list[dict[str, str]] = []
        seen_cols: set[str] = set()
        categories: list[str] = []
        topics: list[str] = []
        keywords: list[str] = []
        source_refs: list[str] = []
        alias_bonus = 0

        for m in members_sorted:
            for sid in [m["id"], *m["retired_aliases"]]:
                if sid not in seen_ids:
                    seen_ids.add(sid)
                    source_ids.append(sid)
            alias_bonus += len(m["retired_aliases"])

            ct = m["clean_title"]
            if ct and ct not in seen_variants:
                seen_variants.add(ct)
                variants.append(ct)

            if m["collection"]:
                col_id = m["collection"]["id"]
                if col_id not in seen_cols:
                    seen_cols.add(col_id)
                    collections.append({"id": col_id, "title": m["collection"]["title"]})
                for cov in m["collection"].get("coverage", []):
                    if cov and cov not in categories:
                        categories.append(cov)
            elif m["category"] and m["category"] not in categories:
                categories.append(m["category"])

            if m["topic"] and m["topic"] not in topics:
                topics.append(m["topic"])
            for kw in m["keywords"]:
                if kw and kw not in keywords:
                    keywords.append(kw)
            if m["source_url"] and m["source_url"] not in source_refs:
                source_refs.append(m["source_url"])

        deduped.append(
            {
                "id": primary["id"],
                "title": primary["clean_title"],
                "raw_title": primary["raw_title"],
                "normalized_key": norm_key,
                "source_type": primary["source_type"],
                "category": primary["category"],
                "category_title": primary["category_title"],
                "categories": categories,
                "topic": primary["topic"],
                "topics": topics,
                "question_type": primary["question_type"],
                "level": primary["level"],
                "upstream_priority": primary["upstream_priority"],
                "focus": primary["focus"],
                "keywords": keywords,
                "frequency": len(members_sorted) + alias_bonus,
                "source_ids": source_ids,
                "variants": variants,
                "collections": collections,
                "source_refs": source_refs[:10],
                "updated_at": primary["updated_at"],
            }
        )

    deduped.sort(
        key=lambda item: (
            -item["frequency"],
            -UPSTREAM_PRIORITY_RANK.get(item["upstream_priority"], 0),
            0 if item["source_type"] == "question" else 1,
            _extract_q_num(item["id"]),
            item["id"],
        )
    )
    return deduped


def select_stratified_sample(items: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    """Select a deterministic, representative sample of `limit` items.

    When `--limit N` is passed for smoke/sample validation, ensures coverage across:
      - Multi-source exact duplicates (frequency >= 2)
      - Core profile tracks (Java/JVM, Distributed/Middleware, AI Engineering, Agent, RAG, Coding/SQL)
      - Skip categories (training/RLHF, career/HR, frontend/C++)
      - Near-duplicate Q-* and COL-* pairs to exercise semantic clustering in Stage 2 Step 2.
    """
    if limit <= 0 or limit >= len(items):
        return items

    chosen: list[dict[str, Any]] = []
    chosen_ids: set[str] = set()

    def add_item(item: dict[str, Any]) -> None:
        if len(chosen) >= limit:
            return
        if item["id"] not in chosen_ids:
            chosen_ids.add(item["id"])
            chosen.append(item)

    # 0. Always include items that already have curated knowledge cards locally
    if KNOWLEDGE_BASE_DIR.exists():
        card_ids = {
            p.stem
            for p in KNOWLEDGE_BASE_DIR.rglob("*.md")
            if p.name not in {"README.md", "TEMPLATE.md"}
        }
        if card_ids:
            for item in items:
                if item["id"] in card_ids or bool(set(item.get("source_ids", [])) & card_ids):
                    add_item(item)

    # 1. Include top multi-source exact duplicates first
    for item in items:
        if len(chosen) >= max(4, limit // 8):
            break
        if item["frequency"] >= 2 and item["category"] != "career":
            add_item(item)

    # 2. Stratified quotas across upstream topics/categories
    topic_buckets = [
        lambda x: x["topic"] in {"Java、Spring 与 JVM", "并发与异步编程"},
        lambda x: x["topic"] in {"Redis 与缓存", "消息队列与实时通信", "分布式系统与一致性", "数据库与 SQL"},
        lambda x: x["category"] == "ai_engineering",
        lambda x: x["category"] == "agent",
        lambda x: x["category"] == "rag",
        lambda x: x["topic"] in {"并发、文件与工程编码", "SQL 编程题", "推理优化与模型压缩", "系统架构与业务设计"},
        lambda x: x["category"] in {"training", "career"} or x["topic"] in {"前端与 Web", "C/C++、Go 与编译"},
    ]
    per_bucket = max(2, limit // (len(topic_buckets) + 2))
    for pred in topic_buckets:
        taken = 0
        for item in items:
            if item["id"] not in chosen_ids and pred(item):
                add_item(item)
                taken += 1
                if taken >= per_bucket or len(chosen) >= limit:
                    break

    # 3. Pair selected Q-* items with lexically close COL-* items to test semantic clustering
    col_items = [x for x in items if x["source_type"] == "collection_item" and x["id"] not in chosen_ids]
    seed_tokens = []
    for item in list(chosen):
        if item["source_type"] == "question":
            toks = set(re.findall(r"[a-z0-9_]+|[\u4e00-\u9fff]{2}", item["title"].lower()))
            if toks:
                seed_tokens.append((item, toks))

    paired_budget = min(limit - len(chosen), max(6, limit // 4))
    if paired_budget > 0 and seed_tokens:
        candidates: list[tuple[float, dict[str, Any]]] = []
        for c_item in col_items[:4000]:
            ctoks = set(re.findall(r"[a-z0-9_]+|[\u4e00-\u9fff]{2}", c_item["title"].lower()))
            if not ctoks:
                continue
            best_j = max(len(ctoks & stoks) / len(ctoks | stoks) for _, stoks in seed_tokens)
            if 0.35 <= best_j < 0.99:
                candidates.append((best_j, c_item))
        candidates.sort(key=lambda pair: (-pair[0], pair[1]["id"]))
        for _, c_item in candidates[:paired_budget]:
            add_item(c_item)

    # 4. Fill remaining slots by frequency/priority order
    for item in items:
        if len(chosen) >= limit:
            break
        add_item(item)

    return chosen[:limit]


def run_parse(
    upstream_dir: Path = UPSTREAM_DIR,
    output_path: Path = INDEX_DIR / "raw_parsed.json",
    limit: int = 0,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Execute Stage 2 Step 1 and return summary + payload."""
    raw_records, stats = load_upstream_records(upstream_dir)
    deduped = exact_deduplicate(raw_records)
    selected = select_stratified_sample(deduped, limit) if limit > 0 else deduped

    payload = {
        "meta": {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "upstream_dir": str(upstream_dir),
            **stats,
            "exact_deduped_total": len(deduped),
            "exact_duplicates_merged": stats["total_raw_records"] - len(deduped),
            "output_count": len(selected),
            "limit_applied": limit,
        },
        "items": selected,
    }
    if not dry_run:
        write_json(output_path, payload)
    return payload


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Parse upstream/mianstack with literal exact deduplication.")
    parser.add_argument("--upstream", type=Path, default=UPSTREAM_DIR, help="Path to read-only upstream/mianstack.")
    parser.add_argument("--output", type=Path, default=INDEX_DIR / "raw_parsed.json", help="Output JSON path.")
    parser.add_argument("--limit", type=int, default=0, help="Keep N stratified sample records (0 = all).")
    parser.add_argument("--dry-run", action="store_true", help="Run parsing in memory without writing output files.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    payload = run_parse(
        upstream_dir=args.upstream,
        output_path=args.output,
        limit=args.limit,
        dry_run=args.dry_run,
    )
    meta = payload["meta"]
    mode = "[DRY-RUN]" if args.dry_run else "[SAVED]"
    print(
        f"{mode} parse_mianstack: raw={meta['total_raw_records']} "
        f"(Q={meta['upstream_questions']}, COL_confirmed={meta['upstream_confirmed_collection_items']}), "
        f"exact_deduped={meta['exact_deduped_total']} (merged={meta['exact_duplicates_merged']}), "
        f"output={meta['output_count']} -> {args.output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
