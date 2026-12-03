"""Backfill the `## 背景铺垫与直觉` section into existing knowledge cards.

Only the new context section and a one-line plain-language opening are produced;
the rest of each card is left untouched. Supports `--ids`, `--track`,
`--priority`, `--limit`, `--dry-run`, `--overwrite`, and JSONL breakpoint resume.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

import yaml

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.common import (
    CACHE_DIR,
    KNOWLEDGE_BASE_DIR,
    JsonlCache,
    OpenAICompatClient,
    extract_json_object,
    load_env_and_settings,
)
from pipeline.generate_cards import (
    CONTEXT_SECTION,
    LEGACY_SECTIONS,
    validate_card_markdown,
)

CARD_PATTERN = "*/*.md"
EXCLUDED_NAMES = {"README.md", "TEMPLATE.md"}
ONE_LINER_PREFIX = "**一句话人话版**："

SYSTEM_PROMPT = (
    "你是高级技术面试教练，擅长把术语密集的面试答案讲给完全没接触过该领域的读者听。\n"
    "请只输出一个 JSON 对象，包含两个字段：\n"
    '1. "context"：`## 背景铺垫与直觉` 这一段的正文（不含二级标题本身），350~450 字，必须包含四块：\n'
    "   - `**这题在问什么**`：把题目里的行话翻译成一句人话，点明真正考点；\n"
    "   - `**先补齐核心概念**`：3~4 个前置概念，每个按「是什么 / 解决什么问题 / 没有它会怎样」写 2~3 句，"
    "尽量用生活类比，术语先解释再出现；\n"
    "   - `**没有它之前怎么做**`：交代技术演进动机与旧方案的具体痛点；\n"
    "   - `**本卡不展开**`：明确边界，避免读者卡在半路。列出的每一项都必须是 `existing_body_headings` 里"
    "没有覆盖的内容，正文已经展开的机制不能再写进这一栏。\n"
    '2. "one_liner"：不超过 60 字、不含任何英文缩写或拉丁字母的一句话，说清这项技术解决什么问题。\n'
    "硬约束：缩写首次出现写成「中文全称（English，缩写）」；不写代码、不写指标；不复述卡片已有的结论；"
    "不要输出 Markdown 代码围栏，不要输出除 JSON 之外的内容。"
)


def split_card(raw_text: str) -> tuple[str, str]:
    normalized = raw_text.replace("\r\n", "\n")
    match = re.match(r"^---\n([\s\S]*?)\n---\n([\s\S]*)$", normalized)
    if not match:
        raise ValueError("Invalid YAML frontmatter")
    return match.group(1), match.group(2)


def _iter_cards(kb_dir: Path) -> list[Path]:
    return sorted(
        p for p in kb_dir.glob(CARD_PATTERN) if p.is_file() and p.name not in EXCLUDED_NAMES
    )


def _build_messages(meta: dict[str, Any], body: str) -> list[dict[str, str]]:
    body_excerpt = body.strip()
    headings = re.findall(r"(?m)^#{2,3} .+$", body_excerpt)
    user_payload = {
        "question": meta.get("title", ""),
        "track": meta.get("track", ""),
        "tags": meta.get("tags", []),
        "existing_body_headings": headings,
        "existing_body_excerpt": body_excerpt[:6000],
    }
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": str(user_payload)},
    ]


def strip_context_section(body: str) -> str:
    """Remove an existing `## 背景铺垫与直觉` block so it can be regenerated."""
    start = body.find(CONTEXT_SECTION)
    if start == -1:
        return body
    rest = body[start + len(CONTEXT_SECTION) :]
    nxt = rest.find("\n## ")
    if nxt == -1:
        return body[:start].rstrip("\n") + "\n"
    return body[:start] + rest[nxt + 1 :]


def strip_one_liner(body: str) -> str:
    """Remove the existing `**一句话人话版**：` line so it can be regenerated."""
    return re.sub(r"(?m)^\*\*一句话人话版\*\*：.*\n?", "", body, count=1)


def insert_context(body: str, context_md: str, one_liner: str) -> str:
    block = context_md.strip()
    if not block.startswith(CONTEXT_SECTION):
        block = f"{CONTEXT_SECTION}\n\n{block}"

    anchor = LEGACY_SECTIONS[0]
    anchor_pos = body.find(anchor)
    if anchor_pos == -1:
        raise ValueError(f"Card body missing anchor section: {anchor}")
    body = body[:anchor_pos] + block + "\n\n" + body[anchor_pos:]

    if ONE_LINER_PREFIX not in body:
        head_pos = body.find(anchor) + len(anchor)
        rest = body[head_pos:].lstrip("\n")
        body = body[:head_pos] + f"\n\n{ONE_LINER_PREFIX}{one_liner.strip()}\n\n" + rest
    return body


def _resolve_targets(
    kb_dir: Path,
    ids: list[str] | None,
    track: str | None,
    priority: str | None,
) -> list[Path]:
    targets: list[Path] = []
    wanted_ids = set(ids or [])
    for path in _iter_cards(kb_dir):
        if wanted_ids and path.stem not in wanted_ids:
            continue
        if track and path.parent.name != track:
            continue
        if priority:
            meta_raw, _ = split_card(path.read_text(encoding="utf-8"))
            meta = yaml.safe_load(meta_raw) or {}
            if str(meta.get("priority", "")).upper() != priority.upper():
                continue
        targets.append(path)
    return targets


def backfill_card(
    path: Path,
    client: OpenAICompatClient,
    cache: JsonlCache,
    model: str,
    dry_run: bool,
    overwrite: bool,
) -> str:
    raw = path.read_text(encoding="utf-8")
    meta_raw, body = split_card(raw)
    meta = yaml.safe_load(meta_raw) or {}

    if CONTEXT_SECTION in body and not overwrite:
        return "skipped"

    body_hash = hashlib.sha1(body.encode("utf-8")).hexdigest()[:12]
    cache_key = f"{model}::{meta.get('id', path.stem)}::{body_hash}"
    cached = cache.get(cache_key)
    if cached and cached.get("context") and cached.get("one_liner"):
        context_md, one_liner = cached["context"], cached["one_liner"]
    else:
        content = client.chat_completion(
            _build_messages(meta, body), temperature=0.3, json_mode=True
        )
        payload = extract_json_object(content)
        context_md = str(payload.get("context", "")).strip()
        one_liner = str(payload.get("one_liner", "")).strip()
        if not context_md or not one_liner:
            raise ValueError(f"LLM response missing context/one_liner for {path.name}")
        cache.put(cache_key, {"id": meta.get("id", path.stem), "context": context_md, "one_liner": one_liner})

    base_body = strip_one_liner(strip_context_section(body))
    new_body = insert_context(base_body, context_md, one_liner)
    if new_body.count(CONTEXT_SECTION) != 1:
        raise ValueError(f"Generated body has duplicated context section for {path.name}")
    new_meta = re.sub(
        r"(?m)^updated_at:.*$", f"updated_at: '{date.today().isoformat()}'", meta_raw
    )
    if "updated_at:" not in new_meta:
        new_meta = new_meta.rstrip() + f"\nupdated_at: '{date.today().isoformat()}'"
    new_text = f"---\n{new_meta}\n---\n\n{new_body.strip()}\n"
    validate_card_markdown(new_text)

    if not dry_run:
        path.write_text(new_text, encoding="utf-8")
    return "generated"


def run_backfill(
    kb_dir: Path = KNOWLEDGE_BASE_DIR,
    ids: list[str] | None = None,
    track: str | None = None,
    priority: str | None = None,
    limit: int = 0,
    dry_run: bool = False,
    overwrite: bool = False,
) -> dict[str, Any]:
    settings = load_env_and_settings()
    if not settings.llm_api_key:
        raise RuntimeError("LLM_API_KEY 未配置，无法生成背景铺垫段")

    targets = _resolve_targets(kb_dir, ids, track, priority)
    if limit > 0:
        targets = targets[:limit]

    client = OpenAICompatClient(settings)
    cache = JsonlCache(CACHE_DIR / "backfilled_context.jsonl", key_field="key")

    generated: list[str] = []
    skipped: list[str] = []
    failed: list[dict[str, str]] = []
    for path in targets:
        try:
            result = backfill_card(
                path, client, cache, settings.llm_model, dry_run=dry_run, overwrite=overwrite
            )
            (generated if result == "generated" else skipped).append(str(path))
        except Exception as exc:  # keep batch running; report failures at the end
            failed.append({"path": str(path), "error": str(exc)})

    return {
        "selected_count": len(targets),
        "generated_count": len(generated),
        "skipped_count": len(skipped),
        "failed": failed,
        "generated_paths": generated,
        "dry_run": dry_run,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Backfill the context section into knowledge cards.")
    parser.add_argument("--kb-dir", type=Path, default=KNOWLEDGE_BASE_DIR, help="Knowledge base directory.")
    parser.add_argument("--ids", nargs="*", default=None, help="Specific question IDs to backfill.")
    parser.add_argument("--track", type=str, default=None, help="Filter by track ID.")
    parser.add_argument("--priority", type=str, default=None, help="Filter by priority (P0/P1/P2).")
    parser.add_argument("--limit", type=int, default=0, help="Maximum number of cards (0 = all).")
    parser.add_argument("--dry-run", action="store_true", help="Validate in memory without writing files.")
    parser.add_argument("--overwrite", action="store_true", help="Regenerate cards that already have the section.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        summary = run_backfill(
            kb_dir=args.kb_dir,
            ids=args.ids,
            track=args.track,
            priority=args.priority,
            limit=args.limit,
            dry_run=args.dry_run,
            overwrite=args.overwrite,
        )
    except RuntimeError as exc:
        print(f"[ERROR] {exc}")
        return 1

    mode = "[DRY-RUN]" if summary["dry_run"] else "[SAVED]"
    print(
        f"{mode} backfill_context: selected={summary['selected_count']}, "
        f"generated={summary['generated_count']}, skipped={summary['skipped_count']}, "
        f"failed={len(summary['failed'])}"
    )
    for path in summary["generated_paths"]:
        print(f"  -> {path}")
    for item in summary["failed"]:
        print(f"  !! {item['path']}: {item['error']}")
    return 0 if not summary["failed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
