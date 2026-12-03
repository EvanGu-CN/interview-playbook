"""Stage 2 Step 4: Generate 5-section interview knowledge cards from canonical_pool.json.

Each generated card (`knowledge-base/<track>/<id>.md`) contains:
  - YAML Frontmatter: id, title, track, priority, tags, frequency, source_ids, variants, updated_at
  - Six mandatory H2 sections (legacy five-section cards remain valid):
      0. ## 背景铺垫与直觉
      1. ## 30 秒核心定论
      2. ## 底层机制与核心流程
      3. ## 生产实战与诊断锚点
      4. ## 连环追问清单
      5. ## 方案选型 Trade-off

Supports `--limit N`, `--dry-run`, `--track`, `--priority`, `--ids`, `--overwrite`,
and JSONL breakpoint resume (`index/cache/generated_cards.jsonl`) for LLM mode.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path
from typing import Any

import yaml

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.common import (
    CACHE_DIR,
    INDEX_DIR,
    KNOWLEDGE_BASE_DIR,
    JsonlCache,
    OpenAICompatClient,
    load_env_and_settings,
    read_json,
)

CONTEXT_SECTION = "## 背景铺垫与直觉"

LEGACY_SECTIONS = (
    "## 30 秒核心定论",
    "## 底层机制与核心流程",
    "## 生产实战与诊断锚点",
    "## 连环追问清单",
    "## 方案选型 Trade-off",
)

REQUIRED_SECTIONS = (CONTEXT_SECTION, *LEGACY_SECTIONS)

TODO_ANCHOR = "[TODO: 补充个人真实项目案例与指标]"


def _build_frontmatter(item: dict[str, Any], updated_at: str) -> dict[str, Any]:
    return {
        "id": item["id"],
        "title": item["canonical_question"],
        "track": item["track"],
        "priority": item["priority"],
        "tags": list(item.get("tags") or []),
        "frequency": int(item.get("frequency", 1)),
        "source_ids": list(item.get("source_ids") or [item["id"]]),
        "variants": list(item.get("variants") or []),
        "updated_at": updated_at,
    }


def _generate_draft_body_offline(item: dict[str, Any]) -> str:
    """Create a structured 5-section study draft strictly from metadata (zero fabrication)."""
    title = item["canonical_question"]
    focus = item.get("focus") or f"围绕「{title}」梳理核心原理、关键边界与工程实践取舍。"
    tags = item.get("tags") or []
    tags_text = "、".join(tags) if tags else item.get("topic") or "核心机制"
    variants = item.get("variants") or []
    collections = item.get("collections") or []
    source_ids = item.get("source_ids") or [item["id"]]

    col_note = (
        "、".join(c["title"] for c in collections[:3])
        if collections
        else "上游标准题库"
    )
    variants_bullets = (
        "\n".join(f"  - 常见变体问法：{v}" for v in variants[:4])
        if variants
        else "  - 暂无合并变体问法（单题独立收录）。"
    )

    return "\n".join(
        [
            CONTEXT_SECTION,
            "",
            f"- **这题在问什么**：`[TODO: 用一句人话翻译「{title}」到底在问什么]`",
            "- **先补齐概念**：`[TODO: 列出 2~4 个读者可能没见过的前置概念，按「是什么 / 解决什么问题 / 没有它会怎样」各写 2~3 句，多用生活类比]`",
            "- **没有它之前怎么做**：`[TODO: 交代技术演进动机与旧方案的痛点]`",
            "- **本卡不展开**：`[TODO: 明确本卡不覆盖的相邻主题，避免读者卡住]`",
            "",
            "## 30 秒核心定论",
            "",
            "- **一句话人话版**：`[TODO: 不用任何术语，一句话说清它解决什么问题]`",
            f"- **核心定位**：围绕 **{tags_text}** 的高频面试母题，建议开场先给结论与适用边界，再展开内部机制。",
            f"- **考查焦点（上游摘要）**：{focus}",
            f"- **当前状态**：`[TODO: 补充 2~3 句可直接口述的 30 秒结构化结论]`",
            "",
            "## 底层机制与核心流程",
            "",
            f"- **核心链路梳理**：`[TODO: 补充「{title}」的关键数据结构、状态流转或调用时序（可附 Mermaid 流程图）]`",
            f"- **关联知识锚点**：{tags_text}",
            f"- **来源溯源**：原始题号 `{', '.join(source_ids[:6])}`；来源题集：{col_note}",
            "",
            "## 生产实战与诊断锚点",
            "",
            f"- {TODO_ANCHOR}",
            "- **诊断/观测 checklist**：`[TODO: 补充实际排查使用的指标、日志字段、命令行工具（如 jcmd/jstat/Arthas/Trace）及止血降级手段]`",
            "",
            "## 连环追问清单",
            "",
            "1. **机制深挖**：该方案在极端高并发、长链路或异常边界条件下最先暴露什么瓶颈？如何防护？",
            "   - `[TODO: 补充深入追问与量化边界回答]`",
            "2. **故障演练**：如果线上出现超时抖动、数据不一致或预算超限，如何定位根因并快速降级？",
            "   - `[TODO: 补充排障步骤]`",
            variants_bullets,
            "",
            "## 方案选型 Trade-off",
            "",
            "| 方案 / 维度 | 适用场景 | 核心优势 | 主要代价与风险 |",
            "| :--- | :--- | :--- | :--- |",
            "| `[TODO: 方案 A]` | `[TODO: 场景]` | `[TODO: 优势]` | `[TODO: 代价]` |",
            "| `[TODO: 方案 B]` | `[TODO: 场景]` | `[TODO: 优势]` | `[TODO: 代价]` |",
        ]
    )


def _generate_body_with_llm(item: dict[str, Any], client: OpenAICompatClient) -> str:
    """Generate 5-section card body via OpenAI-compatible Chat Completions API."""
    system_prompt = (
        "你是高级全栈、Java 分布式与 AI Agent 架构面试教练。请针对给定母题生成直接可用于背诵和面试口述的完整知识卡片正文。\n"
        "严格约束：\n"
        "1. 必须严格包含且按顺序输出以下六个二级标题：\n"
        "   ## 背景铺垫与直觉\n"
        "   ## 30 秒核心定论\n"
        "   ## 底层机制与核心流程\n"
        "   ## 生产实战与诊断锚点\n"
        "   ## 连环追问清单\n"
        "   ## 方案选型 Trade-off\n"
        "2. `## 背景铺垫与直觉` 面向完全没接触过该领域的读者，控制在 350~450 字，必须包含四块：\n"
        "   - `**这题在问什么**`：把题目里的行话翻译成一句人话，点明真正考点；\n"
        "   - `**先补齐 N 个概念**`：2~4 个前置概念，每个按「是什么 / 解决什么问题 / 没有它会怎样」写 2~3 句，尽量用生活类比，术语先解释再出现；\n"
        "   - `**没有它之前怎么做**`：交代技术演进动机与旧方案的具体痛点；\n"
        "   - `**本卡不展开**`：明确边界，避免读者卡在半路。\n"
        "   缩写首次出现必须写成「中文全称（English，缩写）」；不写代码、不写指标，不重复 `## 30 秒核心定论` 的结论。\n"
        "3. `## 30 秒核心定论` 的第一行必须是 `**一句话人话版**：`，用不超过 60 字、不含术语的一句话概括它解决什么问题，后续再给术语版结论。\n"
        "4. 在 `## 生产实战与诊断锚点` 中，必须直接给出可直接用于面试口述的**典型生产实战参考案例（包含故障场景、排查命令/工具链、量化参考口径与止血优化措施）**以及核心排障 Checklist，**严禁保留任何 `[TODO: ...]` 占位符**。\n"
        "5. 不要输出 YAML Frontmatter（仅输出正文 Markdown）。\n"
        "6. 在 `## 底层机制与核心流程` 尽量给出清晰分步说明或 Mermaid 流程图；在 `## 连环追问清单` 给出 3~4 个高频追问及回答；在 `## 方案选型 Trade-off` 给出对比表格。"
    )
    user_payload = {
        "id": item["id"],
        "question": item["canonical_question"],
        "track": item["track"],
        "priority": item["priority"],
        "tags": item.get("tags", []),
        "focus": item.get("focus", ""),
        "variants": item.get("variants", [])[:5],
    }
    body = client.chat_completion(
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": str(user_payload)},
        ],
        temperature=0.2,
        json_mode=False,
    ).strip()

    return body


def validate_card_markdown(markdown_text: str) -> None:
    """Verify card frontmatter and required H2 sections.

    Six-section cards (with `## 背景铺垫与直觉`) are validated in full; legacy
    five-section cards remain valid so the existing knowledge base does not break
    while the context section is backfilled progressively.
    """
    if not markdown_text.startswith("---\n"):
        raise ValueError("Card must start with YAML frontmatter '---'")
    parts = markdown_text.split("\n---\n", 1)
    if len(parts) != 2:
        raise ValueError("Card frontmatter closing '---' not found")
    meta = yaml.safe_load(parts[0][4:])
    required_keys = ("id", "title", "track", "priority", "tags", "frequency", "source_ids", "variants", "updated_at")
    for k in required_keys:
        if k not in meta:
            raise ValueError(f"Card frontmatter missing required key: {k}")

    body = parts[1]
    headings = REQUIRED_SECTIONS if CONTEXT_SECTION in body else LEGACY_SECTIONS
    positions: list[int] = []
    for heading in headings:
        pos = body.find(heading)
        if pos == -1:
            raise ValueError(f"Card body missing required section: {heading}")
        if positions and pos < positions[-1]:
            raise ValueError(f"Card section out of order: {heading}")
        positions.append(pos)

    for i, heading in enumerate(headings):
        start = positions[i] + len(heading)
        end = positions[i + 1] if i + 1 < len(headings) else len(body)
        if not body[start:end].strip():
            raise ValueError(f"Card section has empty body: {heading}")


def render_card(item: dict[str, Any], body: str, updated_at: str) -> str:
    """Combine YAML frontmatter and validated 5-section body into full Markdown."""
    fm = _build_frontmatter(item, updated_at=updated_at)
    fm_yaml = yaml.safe_dump(fm, allow_unicode=True, sort_keys=False).strip()
    full_md = f"---\n{fm_yaml}\n---\n\n{body.strip()}\n"
    validate_card_markdown(full_md)
    return full_md


def run_generate_cards(
    pool_path: Path = INDEX_DIR / "canonical_pool.json",
    kb_dir: Path = KNOWLEDGE_BASE_DIR,
    limit: int = 0,
    track: str | None = None,
    priority: str | None = None,
    ids: list[str] | None = None,
    overwrite: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Generate knowledge card drafts for selected items from `canonical_pool.json`."""
    settings = load_env_and_settings()

    if pool_path.exists():
        pool_payload = read_json(pool_path)
        items = list(pool_payload.get("items", []))
    elif dry_run:
        from pipeline.role_filter import run_role_filter

        pool_payload = run_role_filter(limit=50, dry_run=True)
        items = list(pool_payload.get("items", []))
    else:
        raise FileNotFoundError(f"Input not found: {pool_path}. Run role_filter.py first.")

    if track:
        items = [x for x in items if x.get("track") == track]
    if priority:
        items = [x for x in items if x.get("priority") == priority.upper()]
    if ids:
        wanted = set(ids)
        items = [x for x in items if x.get("id") in wanted]
    if limit > 0:
        items = items[:limit]

    use_llm = bool(settings.llm_api_key) and not dry_run
    cache = JsonlCache(CACHE_DIR / "generated_cards.jsonl", key_field="key")
    client = OpenAICompatClient(settings) if use_llm else None
    today_str = date.today().isoformat()

    created_paths: list[str] = []
    skipped_existing: list[str] = []

    for item in items:
        target_path = kb_dir / item["track"] / f"{item['id']}.md"
        if target_path.exists() and not overwrite:
            skipped_existing.append(str(target_path))
            continue

        if use_llm and client is not None:
            ckey = f"{settings.llm_model}::{item['id']}"
            cached = cache.get(ckey)
            if cached and cached.get("body"):
                body = cached["body"]
            else:
                body = _generate_body_with_llm(item, client)
                cache.put(ckey, {"id": item["id"], "body": body})
        else:
            body = _generate_draft_body_offline(item)

        card_md = render_card(item, body, updated_at=today_str)
        if not dry_run:
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_text(card_md, encoding="utf-8")
        created_paths.append(str(target_path))

    return {
        "mode": "llm" if use_llm else "offline_template",
        "fallback_reason": (
            ""
            if use_llm
            else "LLM_API_KEY 未配置或处于 dry-run 模式，已基于元信息与严格五段式模板生成结构化卡片初稿（含 TODO 诊断锚点）"
        ),
        "selected_count": len(items),
        "generated_count": len(created_paths),
        "skipped_existing_count": len(skipped_existing),
        "generated_paths": created_paths,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Batch-generate 5-section interview knowledge cards.")
    parser.add_argument("--input", type=Path, default=INDEX_DIR / "canonical_pool.json", help="Input canonical_pool.json path.")
    parser.add_argument("--kb-dir", type=Path, default=KNOWLEDGE_BASE_DIR, help="Output knowledge-base directory.")
    parser.add_argument("--limit", type=int, default=5, help="Maximum number of cards to generate (0 = all).")
    parser.add_argument("--track", type=str, default=None, help="Filter by track ID.")
    parser.add_argument("--priority", type=str, default=None, help="Filter by priority (P0/P1/P2).")
    parser.add_argument("--ids", nargs="*", default=None, help="Specific question IDs to generate.")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing card files.")
    parser.add_argument("--dry-run", action="store_true", help="Validate generation in memory without writing files.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    summary = run_generate_cards(
        pool_path=args.input,
        kb_dir=args.kb_dir,
        limit=args.limit,
        track=args.track,
        priority=args.priority,
        ids=args.ids,
        overwrite=args.overwrite,
        dry_run=args.dry_run,
    )
    mode = "[DRY-RUN]" if args.dry_run else "[SAVED]"
    if summary["fallback_reason"]:
        print(f"[WARN] {summary['fallback_reason']}")
    print(
        f"{mode} generate_cards: selected={summary['selected_count']}, "
        f"generated={summary['generated_count']}, skipped_existing={summary['skipped_existing_count']}"
    )
    for p in summary["generated_paths"]:
        print(f"  -> {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
