"""Audit the `## 背景铺垫与直觉` section across knowledge cards.

Checks presence, four-block structure, hard length bounds, the plain-language
opening line (no Latin abbreviations, <= 60 chars), the concept-bullet count
matching its header, and boundary conflicts where `本卡不展开` names something
the card body actually covers. Read-only; `--strict` fails on errors only,
`--strict-warnings` also fails on warnings.
"""

from __future__ import annotations

import argparse
import re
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
TARGET_MIN_CHARS = 300
TARGET_MAX_CHARS = 450
MAX_ONE_LINER = 60
CONCEPT_HEADER = re.compile(r"\*\*先补齐\s*(\d+)?\s*个概念\*\*")
BOUNDARY_LINE = re.compile(r"\*\*本卡不展开\*\*：(.*)")
BOUNDARY_ITEM_SPLIT = re.compile(r"[、，,；;。]")
BOUNDARY_NOISE = {
    "这些",
    "留给",
    "专门",
    "细节",
    "方案",
    "实现",
    "设计",
    "对比",
    "选型",
    "参数",
    "策略",
    "能力",
    "问题",
    "流程",
    "具体",
    "横向",
    "进阶",
    "差异",
}
BOUNDARY_INTERROGATIVES = ("怎么", "如何", "什么", "为什", "是否", "能否", "哪些", "何时")


def _context_block(body: str) -> str:
    return body.split(CONTEXT_SECTION, 1)[1].split("\n## ", 1)[0].strip()


def _boundary_warnings(card_id: str, context: str, body: str) -> list[str]:
    match = BOUNDARY_LINE.search(context)
    if not match:
        return []
    headings = " ".join(re.findall(r"(?m)^#{2,4} (.+)$", body))
    warnings: list[str] = []
    for item in BOUNDARY_ITEM_SPLIT.split(match.group(1)):
        item = item.strip()
        if len(item) < 4:
            continue
        for token in re.findall(r"[\u4e00-\u9fff]{3,4}", item):
            if token in BOUNDARY_NOISE:
                continue
            if any(word in token for word in BOUNDARY_INTERROGATIVES):
                continue
            if token in headings:
                warnings.append(
                    f"{card_id}: boundary overlaps body heading via '{token}' ({item})"
                )
                break
    return warnings


def audit_card(path: Path) -> tuple[list[str], list[str]]:
    """Return `(errors, warnings)` for one card."""
    issues: list[str] = []
    warnings: list[str] = []
    raw = path.read_text(encoding="utf-8")
    _, body = split_card(raw)
    card_id = path.stem
    if CONTEXT_SECTION not in body:
        return [f"{card_id}: missing context section"], []
    if body.count(CONTEXT_SECTION) > 1:
        issues.append(f"{card_id}: duplicated context heading")

    context = _context_block(body)
    length = len(re.sub(r"\s", "", context))
    if not MIN_CHARS <= length <= MAX_CHARS:
        issues.append(f"{card_id}: context length {length} out of {MIN_CHARS}~{MAX_CHARS}")
    elif not TARGET_MIN_CHARS <= length <= TARGET_MAX_CHARS:
        warnings.append(
            f"{card_id}: context length {length} outside target "
            f"{TARGET_MIN_CHARS}~{TARGET_MAX_CHARS}"
        )
    for block in REQUIRED_BLOCKS:
        if block not in context:
            issues.append(f"{card_id}: missing block {block}")
    if "TODO" in context:
        issues.append(f"{card_id}: TODO placeholder in context")
    if "## " in context:
        issues.append(f"{card_id}: nested H2 inside context")

    header = CONCEPT_HEADER.search(context)
    if header:
        declared = header.group(1)
        segment = context[header.end() :].split("**没有它之前怎么做**")[0]
        bullets = len(re.findall(r"(?m)^- ", segment))
        if declared and int(declared) != bullets:
            issues.append(
                f"{card_id}: header declares {declared} concepts but lists {bullets}"
            )
        elif not declared and not 2 <= bullets <= 5:
            issues.append(f"{card_id}: concept bullet count {bullets} out of 2~5")

    warnings.extend(_boundary_warnings(card_id, context, body))

    if ONE_LINER not in body:
        issues.append(f"{card_id}: missing one-liner")
    else:
        line = body.split(ONE_LINER, 1)[1].splitlines()[0].strip()
        if not line:
            issues.append(f"{card_id}: empty one-liner")
        else:
            if len(line) > MAX_ONE_LINER:
                issues.append(f"{card_id}: one-liner too long ({len(line)} chars)")
            latin = re.findall(r"[A-Za-z]{2,}", line)
            if latin:
                issues.append(f"{card_id}: one-liner contains term {latin}")
    return issues, warnings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit context sections across cards.")
    parser.add_argument("--kb-dir", type=Path, default=KNOWLEDGE_BASE_DIR)
    parser.add_argument("--show", type=int, default=30, help="Maximum issue lines to print.")
    parser.add_argument("--show-warnings", type=int, default=10, help="Maximum warning lines to print.")
    parser.add_argument("--strict", action="store_true", help="Exit non-zero when issues are found.")
    parser.add_argument(
        "--strict-warnings",
        action="store_true",
        help="Exit non-zero when issues or warnings are found.",
    )
    args = parser.parse_args(argv)

    paths = sorted(
        p for p in args.kb_dir.glob("*/*.md") if p.name not in {"README.md", "TEMPLATE.md"}
    )
    all_issues: list[str] = []
    all_warnings: list[str] = []
    for path in paths:
        issues, warnings = audit_card(path)
        all_issues.extend(issues)
        all_warnings.extend(warnings)

    missing = sum(1 for item in all_issues if "missing context section" in item)
    print(
        f"context audit: cards={len(paths)}, missing={missing}, "
        f"issues={len(all_issues)}, warnings={len(all_warnings)}, "
        f"ok={len(paths) - missing}"
    )
    for item in all_issues[: args.show]:
        print(f"  - {item}")
    if len(all_issues) > args.show:
        print(f"  ... {len(all_issues) - args.show} more")
    for item in all_warnings[: args.show_warnings]:
        print(f"  ~ {item}")
    if len(all_warnings) > args.show_warnings:
        print(f"  ... {len(all_warnings) - args.show_warnings} more warnings")
    if args.strict_warnings and (all_issues or all_warnings):
        return 2
    return 2 if args.strict and all_issues else 0


if __name__ == "__main__":
    raise SystemExit(main())
