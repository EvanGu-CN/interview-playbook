"""Batch apply hand-authored `## 背景铺垫与直觉` sections to knowledge cards.

This is the offline counterpart of `backfill_context.py` (which needs an LLM key).
Three modes:

  --digest  read a task list of card paths and print compact card digests
  (default) apply a marker batch file authored by a writer
  --verify  check that every card in a task list already has the context section

Batch file format:

    @@@ Q-0068
    [CONTEXT]
    **这题在问什么**：...
    ...
    [ONE_LINER]
    一句话人话版内容
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.backfill_context import insert_context, split_card
from pipeline.common import KNOWLEDGE_BASE_DIR, REPO_ROOT
from pipeline.generate_cards import CONTEXT_SECTION, LEGACY_SECTIONS, validate_card_markdown

DIGEST_CONCLUSION_CHARS = 900
RECORD_MARKER = "@@@ "
CONTEXT_MARKER = "[CONTEXT]"
ONE_LINER_MARKER = "[ONE_LINER]"


def _load_task_paths(input_path: Path) -> list[Path]:
    raw = json.loads(input_path.read_text(encoding="utf-8"))
    paths: list[Path] = []
    for entry in raw:
        path = Path(str(entry))
        paths.append(path if path.is_absolute() else REPO_ROOT / path)
    return paths


def _read_meta(raw_text: str) -> tuple[dict[str, Any], str]:
    meta_raw, body = split_card(raw_text)
    import yaml

    return yaml.safe_load(meta_raw) or {}, body


def _conclusion_excerpt(body: str) -> str:
    heading = LEGACY_SECTIONS[0]
    start = body.find(heading)
    if start == -1:
        return ""
    start += len(heading)
    end = body.find("\n## ", start)
    excerpt = body[start:end if end != -1 else len(body)].strip()
    return excerpt[:DIGEST_CONCLUSION_CHARS]


def _print_digest(paths: list[Path], offset: int, limit: int) -> int:
    selected = paths[offset : offset + limit] if limit > 0 else paths[offset:]
    for path in selected:
        meta, body = _read_meta(path.read_text(encoding="utf-8"))
        tags = "、".join(str(t) for t in (meta.get("tags") or []))
        print(f"@@@ {meta.get('id', path.stem)} | {meta.get('title', '')}")
        print(f"TAGS: {tags}")
        print(f"CONCLUSION: {_conclusion_excerpt(body)}")
        print()
    return 0


def _parse_batch(text: str) -> list[dict[str, str]]:
    records: list[dict[str, str]] = []
    for chunk in re.split(r"(?m)^@@@ ", text)[1:]:
        lines = chunk.splitlines()
        card_id = lines[0].strip()
        rest = "\n".join(lines[1:])
        if CONTEXT_MARKER not in rest or ONE_LINER_MARKER not in rest:
            raise ValueError(f"Batch record {card_id} missing [CONTEXT] or [ONE_LINER]")
        context_part, one_liner_part = rest.split(ONE_LINER_MARKER, 1)
        context_md = context_part.split(CONTEXT_MARKER, 1)[1].strip()
        if not context_md:
            raise ValueError(f"Batch record {card_id} has empty context")
        records.append(
            {
                "id": card_id,
                "context": context_md,
                "one_liner": one_liner_part.strip(),
            }
        )
    return records


def _apply_records(
    records: list[dict[str, str]],
    kb_dir: Path,
    overwrite: bool,
    dry_run: bool,
) -> dict[str, Any]:
    index: dict[str, Path] = {}
    for path in kb_dir.glob("*/*.md"):
        if path.name in {"README.md", "TEMPLATE.md"}:
            continue
        meta, _ = _read_meta(path.read_text(encoding="utf-8"))
        index[str(meta.get("id", path.stem))] = path

    applied: list[str] = []
    skipped: list[str] = []
    failed: list[dict[str, str]] = []
    for record in records:
        card_id = record["id"]
        path = index.get(card_id)
        if path is None:
            failed.append({"id": card_id, "error": "card not found"})
            continue
        try:
            raw = path.read_text(encoding="utf-8")
            meta_raw, body = split_card(raw)
            if CONTEXT_SECTION in body and not overwrite:
                skipped.append(card_id)
                continue
            new_body = insert_context(body, record["context"], record["one_liner"])
            new_meta = re.sub(
                r"(?m)^updated_at:.*$", f"updated_at: '{date.today().isoformat()}'", meta_raw
            )
            new_text = f"---\n{new_meta}\n---\n\n{new_body.strip()}\n"
            validate_card_markdown(new_text)
            if not dry_run:
                path.write_text(new_text, encoding="utf-8")
            applied.append(card_id)
        except Exception as exc:
            failed.append({"id": card_id, "error": str(exc)})
    return {"applied": applied, "skipped": skipped, "failed": failed, "dry_run": dry_run}


def _verify(paths: list[Path]) -> int:
    missing: list[str] = []
    invalid: list[str] = []
    for path in paths:
        raw = path.read_text(encoding="utf-8")
        meta, body = _read_meta(raw)
        card_id = str(meta.get("id", path.stem))
        if CONTEXT_SECTION not in body:
            missing.append(card_id)
            continue
        try:
            validate_card_markdown(raw)
        except ValueError as exc:
            invalid.append(f"{card_id}: {exc}")
    print(
        f"verify: total={len(paths)}, with_context={len(paths) - len(missing)}, "
        f"missing={len(missing)}, invalid={len(invalid)}"
    )
    for card_id in missing:
        print(f"MISSING: {card_id}")
    for item in invalid:
        print(f"INVALID: {item}")
    return 0 if not missing and not invalid else 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Apply context sections to cards in batches.")
    parser.add_argument("--input", type=Path, required=True, help="Task list JSON or marker batch file.")
    parser.add_argument("--kb-dir", type=Path, default=KNOWLEDGE_BASE_DIR, help="Knowledge base directory.")
    parser.add_argument("--digest", action="store_true", help="Print compact card digests from a task list.")
    parser.add_argument("--verify", action="store_true", help="Verify a task list has context sections.")
    parser.add_argument("--offset", type=int, default=0, help="Digest offset into the task list.")
    parser.add_argument("--limit", type=int, default=0, help="Digest batch size (0 = rest).")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing context sections.")
    parser.add_argument("--dry-run", action="store_true", help="Validate in memory without writing files.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not args.input.exists():
        print(f"[ERROR] input not found: {args.input}")
        return 1

    if args.digest:
        return _print_digest(_load_task_paths(args.input), args.offset, args.limit)
    if args.verify:
        return _verify(_load_task_paths(args.input))

    records = _parse_batch(args.input.read_text(encoding="utf-8"))
    summary = _apply_records(records, args.kb_dir, args.overwrite, args.dry_run)
    mode = "[DRY-RUN]" if summary["dry_run"] else "[APPLIED]"
    print(
        f"{mode} apply_context: records={len(records)}, applied={len(summary['applied'])}, "
        f"skipped={len(summary['skipped'])}, failed={len(summary['failed'])}"
    )
    for item in summary["failed"]:
        print(f"  !! {item['id']}: {item['error']}")
    return 0 if not summary["failed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
