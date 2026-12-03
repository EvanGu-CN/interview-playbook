"""Audit the `## 背景铺垫与直觉` section across knowledge cards.

Checks presence, four-block structure, length range, and the plain-language
opening line. Read-only; use `--strict` to fail when any issue is found.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.backfill_context import split_card
from pipeline.common import KNOWLEDGE_BASE_DIR
from pipeline.generate_cards import CONTEXT_SECTION

REQUIRED_BLOCKS = ("**这题在问什么**", "**先补齐", "**没有它之前怎么做**", "**本卡不展开**")
ONE_LINER = "**一句话人话版**："
MIN_CHARS = 150
MAX_CHARS = 600
MAX_ONE_LINER = 80


def audit_card(path: Path) -> list[str]:
    issues: list[str] = []
    raw = path.read_text(encoding="utf-8")
    _, body = split_card(raw)
    card_id = path.stem
    if CONTEXT_SECTION not in body:
        return [f"{card_id}: missing context section"]
    if body.count(CONTEXT_SECTION) > 1:
        issues.append(f"{card_id}: duplicated context heading")

    context = body.split(CONTEXT_SECTION, 1)[1].split("\n## ", 1)[0]
    context = context.strip()
    length = len(context)
    if not MIN_CHARS <= length <= MAX_CHARS:
        issues.append(f"{card_id}: context length {length} out of {MIN_CHARS}~{MAX_CHARS}")
    for block in REQUIRED_BLOCKS:
        if block not in context:
            issues.append(f"{card_id}: missing block {block}")
    if "TODO" in context:
        issues.append(f"{card_id}: TODO placeholder in context")
    if "## " in context:
        issues.append(f"{card_id}: nested H2 inside context")

    if ONE_LINER not in body:
        issues.append(f"{card_id}: missing one-liner")
    else:
        line = body.split(ONE_LINER, 1)[1].splitlines()[0].strip()
        if not line:
            issues.append(f"{card_id}: empty one-liner")
        elif len(line) > MAX_ONE_LINER:
            issues.append(f"{card_id}: one-liner too long ({len(line)} chars)")
    return issues


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit context sections across cards.")
    parser.add_argument("--kb-dir", type=Path, default=KNOWLEDGE_BASE_DIR)
    parser.add_argument("--show", type=int, default=30, help="Maximum issue lines to print.")
    parser.add_argument("--strict", action="store_true", help="Exit non-zero when issues are found.")
    args = parser.parse_args(argv)

    paths = sorted(
        p for p in args.kb_dir.glob("*/*.md") if p.name not in {"README.md", "TEMPLATE.md"}
    )
    all_issues: list[str] = []
    for path in paths:
        all_issues.extend(audit_card(path))

    missing = sum(1 for item in all_issues if "missing context section" in item)
    print(
        f"context audit: cards={len(paths)}, missing={missing}, "
        f"issues={len(all_issues)}, ok={len(paths) - missing}"
    )
    for item in all_issues[: args.show]:
        print(f"  - {item}")
    if len(all_issues) > args.show:
        print(f"  ... {len(all_issues) - args.show} more")
    return 2 if args.strict and all_issues else 0


if __name__ == "__main__":
    raise SystemExit(main())
