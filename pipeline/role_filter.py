"""Stage 2 Step 3: Role-profile tagging and filtering -> canonical_pool.json & study_roadmap.md.

Classifies clustered questions against `pipeline/config/profile.yaml`:
  - `track`: 01-java-jvm-concurrency | 02-distributed-middleware |
             03-ai-gateway-governance | 04-agent-rag-architecture |
             05-coding-system-design | skip
  - `priority`: P0 | P1 | P2 | SKIP
  - `seniority`: junior | senior | architect
  - `tags`: list[str]
  - `keep_reason`: str

Supports OpenAI-compatible Chat Completions with JSONL breakpoint resume
(`index/cache/role_filter.jsonl`), `--limit N`, `--dry-run`, and zero-key
deterministic rule fallback when `LLM_API_KEY` is not configured.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.common import (
    CACHE_DIR,
    DEFAULT_CONFIG_PATH,
    INDEX_DIR,
    VALID_PRIORITIES,
    VALID_SENIORITIES,
    VALID_TRACKS,
    JsonlCache,
    OpenAICompatClient,
    extract_json_object,
    load_env_and_settings,
    load_profile,
    normalize_for_exact_dedup,
    read_json,
    write_json,
)

PRIORITY_ORDER = {"P0": 0, "P1": 1, "P2": 2, "SKIP": 3}

_TAG_CANONICAL_MAP = {
    "jvm": "JVM",
    "gc": "GC",
    "g1": "G1",
    "zgc": "ZGC",
    "oom": "OOM",
    "jmm": "JMM",
    "aqs": "AQS",
    "cas": "CAS",
    "jcmd": "jcmd",
    "jstat": "jstat",
    "arthas": "Arthas",
    "线程池": "线程池",
    "concurrenthashmap": "ConcurrentHashMap",
    "reentrantlock": "ReentrantLock",
    "synchronized": "synchronized",
    "threadlocal": "ThreadLocal",
    "spring": "Spring",
    "spring cloud gateway": "Spring Cloud Gateway",
    "gateway": "API网关",
    "nacos": "Nacos",
    "kafka": "Kafka",
    "rocketmq": "RocketMQ",
    "rabbitmq": "RabbitMQ",
    "mq": "消息队列",
    "幂等": "幂等性",
    "redis": "Redis",
    "mysql": "MySQL",
    "innodb": "InnoDB",
    "mvcc": "MVCC",
    "分布式锁": "分布式锁",
    "ai 网关": "AI网关",
    "ai网关": "AI网关",
    "prompt": "Prompt工程",
    "结构化输出": "结构化输出",
    "structured output": "结构化输出",
    "json mode": "JSON Mode",
    "eval": "Eval评测",
    "评测": "Eval评测",
    "幻觉": "幻觉治理",
    "护栏": "安全护栏",
    "ai coding": "AI Coding",
    "agent": "Agent",
    "agent loop": "Agent Loop",
    "tool calling": "Tool Calling",
    "function calling": "Function Calling",
    "mcp": "MCP",
    "a2a": "A2A",
    "上下文工程": "上下文工程",
    "context engineering": "上下文工程",
    "harness": "Harness",
    "记忆": "记忆系统",
    "langgraph": "LangGraph",
    "多 agent": "多Agent",
    "rag": "RAG",
    "混合检索": "混合检索",
    "bm25": "BM25",
    "rerank": "Rerank",
    "重排": "Rerank",
    "text-to-sql": "Text-to-SQL",
    "nl2sql": "Text-to-SQL",
    "kv cache": "KV Cache",
    "lru": "LRU",
    "限流": "限流",
    "阻塞队列": "阻塞队列",
    "sql": "SQL调优",
}


def validate_classification(raw: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize one classification JSON object."""
    track = str(raw.get("track", "")).strip()
    priority = str(raw.get("priority", "")).strip().upper()
    seniority = str(raw.get("seniority", "senior")).strip().lower()
    keep_reason = str(raw.get("keep_reason", "")).strip()
    tags_raw = raw.get("tags", [])

    if track not in VALID_TRACKS:
        raise ValueError(f"Invalid track: {track!r}")
    if priority not in VALID_PRIORITIES:
        raise ValueError(f"Invalid priority: {priority!r}")
    if seniority not in VALID_SENIORITIES:
        seniority = "senior"
    if priority == "SKIP":
        track = "skip"
    elif track == "skip":
        priority = "SKIP"

    if not isinstance(tags_raw, list):
        tags_raw = [str(tags_raw)] if tags_raw else []
    tags = [str(t).strip() for t in tags_raw if str(t).strip()][:6]
    if not keep_reason:
        keep_reason = "符合目标职业画像规则。" if priority != "SKIP" else "不在目标考察范围内。"

    return {
        "track": track,
        "priority": priority,
        "seniority": seniority,
        "tags": tags,
        "keep_reason": keep_reason,
    }


def _keyword_in_text(kw: str, text_lower: str) -> bool:
    """Match ASCII keywords on alphanumeric boundaries to avoid false hits like 'react' in 'reactor'."""
    kw_low = kw.lower().strip()
    if not kw_low:
        return False
    if re.fullmatch(r"[a-z0-9_.+#\-/\s]+", kw_low):
        return bool(re.search(rf"(?<![a-z0-9]){re.escape(kw_low)}(?![a-z0-9])", text_lower))
    return kw_low in text_lower


def _extract_tags(text_lower: str, matched_kws: list[str], topic: str) -> list[str]:
    tags: list[str] = []
    for kw in matched_kws:
        label = _TAG_CANONICAL_MAP.get(kw, kw)
        if label not in tags:
            tags.append(label)
    for kw, label in _TAG_CANONICAL_MAP.items():
        if _keyword_in_text(kw, text_lower) and label not in tags:
            tags.append(label)
        if len(tags) >= 5:
            break
    if not tags and topic:
        tags.append(topic[:20])
    return tags[:5]


def _match_rule_group(
    text_lower: str,
    topics: set[str],
    group_rules: dict[str, dict[str, Any]],
) -> tuple[str | None, list[str], int]:
    best_track: str | None = None
    best_hits: list[str] = []
    best_score = 0

    for track_id, cfg in group_rules.items():
        score = 0
        hits: list[str] = []
        cfg_topics = set(cfg.get("topics", []))
        if topics & cfg_topics:
            score += 3
        for kw in cfg.get("keywords", []):
            kw_low = str(kw).lower()
            if _keyword_in_text(kw_low, text_lower):
                score += 2
                hits.append(kw_low)
        if score > best_score:
            best_score = score
            best_track = track_id
            best_hits = hits

    return best_track, best_hits, best_score


def classify_by_rules(item: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    """Deterministic zero-key classifier driven by `profile.yaml`."""
    rules = profile.get("classification_rules", {})
    title = item.get("canonical_question", "")
    focus = item.get("focus", "")
    topic = item.get("topic", "")
    topics = set(item.get("topics") or ([topic] if topic else []))
    categories = set(item.get("categories") or ([item["category"]] if item.get("category") else []))
    qtype = item.get("question_type", "")
    level = item.get("level", "")
    text_lower = f"{title} {focus} {topic}".lower()

    # 1. Explicit SKIP checks
    skip_cats = set(rules.get("skip_categories", []))
    if categories and categories.issubset(skip_cats):
        return validate_classification(
            {
                "track": "skip",
                "priority": "SKIP",
                "seniority": "junior",
                "tags": sorted(categories)[:3],
                "keep_reason": f"上游分类 {sorted(categories)} 属于非目标赛道（训练/硬件）。",
            }
        )

    skip_types = set(rules.get("skip_types", []))
    if qtype in skip_types:
        return validate_classification(
            {
                "track": "skip",
                "priority": "SKIP",
                "seniority": "junior",
                "tags": [qtype],
                "keep_reason": f"题型为「{qtype}」，属于通用行为/自我介绍/反问话术，直接剔除。",
            }
        )

    skip_topics = set(rules.get("skip_topics", []))
    if topics and topics.issubset(skip_topics):
        return validate_classification(
            {
                "track": "skip",
                "priority": "SKIP",
                "seniority": "junior",
                "tags": sorted(topics)[:3],
                "keep_reason": f"所属专题 {sorted(topics)} 属于非目标技术栈或通用话术。",
            }
        )

    for kw in rules.get("skip_keywords", []):
        if _keyword_in_text(str(kw), text_lower):
            return validate_classification(
                {
                    "track": "skip",
                    "priority": "SKIP",
                    "seniority": "junior",
                    "tags": [str(kw)],
                    "keep_reason": f"命中剔除关键词「{kw}」（模型训练/对齐/前端/非目标八股）。",
                }
            )

    for kw in rules.get("junior_syntax_keywords", []):
        if _keyword_in_text(str(kw), text_lower):
            return validate_classification(
                {
                    "track": "skip",
                    "priority": "SKIP",
                    "seniority": "junior",
                    "tags": [str(kw)],
                    "keep_reason": f"命中初级语法八股关键词「{kw}」，不符合高级后端与 AI 工程定位。",
                }
            )

    # 2. Match P0 -> P1 -> P2 tracks
    seniority = "architect" if (level == "深入" or qtype == "系统设计") else "senior"

    p0_track, p0_hits, p0_score = _match_rule_group(text_lower, topics, rules.get("p0_track_rules", {}))
    p1_track, p1_hits, p1_score = _match_rule_group(text_lower, topics, rules.get("p1_track_rules", {}))
    p2_track, p2_hits, p2_score = _match_rule_group(text_lower, topics, rules.get("p2_track_rules", {}))

    if p0_score >= max(3, p1_score, p2_score) and p0_track:
        return validate_classification(
            {
                "track": p0_track,
                "priority": "P0",
                "seniority": seniority,
                "tags": _extract_tags(text_lower, p0_hits, topic),
                "keep_reason": f"命中 P0 核心维度（{p0_track}），匹配特征：{', '.join(p0_hits[:3]) or topic}。",
            }
        )

    if p1_score >= max(2, p2_score) and p1_track:
        return validate_classification(
            {
                "track": p1_track,
                "priority": "P1",
                "seniority": seniority,
                "tags": _extract_tags(text_lower, p1_hits, topic),
                "keep_reason": f"命中 P1 重点维度（{p1_track}），匹配特征：{', '.join(p1_hits[:3]) or topic}。",
            }
        )

    if p2_score >= 2 and p2_track:
        return validate_classification(
            {
                "track": p2_track,
                "priority": "P2",
                "seniority": "senior",
                "tags": _extract_tags(text_lower, p2_hits, topic),
                "keep_reason": f"命中 P2 保底维度（{p2_track}），匹配特征：{', '.join(p2_hits[:3]) or topic}。",
            }
        )

    # 3. Secondary category-level fallback for broad AI/Software items
    if "ai_engineering" in categories:
        return validate_classification(
            {
                "track": "03-ai-gateway-governance",
                "priority": "P0",
                "seniority": seniority,
                "tags": _extract_tags(text_lower, [], topic or "AI工程化"),
                "keep_reason": "属于 AI 应用工程与治理范畴，匹配核心增量方向。",
            }
        )
    if "agent" in categories:
        return validate_classification(
            {
                "track": "04-agent-rag-architecture",
                "priority": "P0",
                "seniority": seniority,
                "tags": _extract_tags(text_lower, [], topic or "Agent"),
                "keep_reason": "属于 Agent 原理与系统范畴，匹配核心增量方向。",
            }
        )
    if "rag" in categories:
        return validate_classification(
            {
                "track": "04-agent-rag-architecture",
                "priority": "P1",
                "seniority": seniority,
                "tags": _extract_tags(text_lower, [], topic or "RAG"),
                "keep_reason": "属于 RAG 与知识系统范畴，按 P1 重点保留。",
            }
        )
    if "llm" in categories and any(k in text_lower for k in ("推理", "上下文", "窗口", "选型", "kv", "token", "延迟")):
        return validate_classification(
            {
                "track": "05-coding-system-design",
                "priority": "P2",
                "seniority": "senior",
                "tags": _extract_tags(text_lower, [], topic or "推理工程"),
                "keep_reason": "属于模型推理工程常识，按 P2 保底保留。",
            }
        )

    return validate_classification(
        {
            "track": "skip",
            "priority": "SKIP",
            "seniority": "junior",
            "tags": [topic] if topic else ["未匹配"],
            "keep_reason": "未命中目标高级 Java 后端或 AI 工程化核心维度，予以剔除。",
        }
    )


def _build_llm_prompt(batch: list[dict[str, Any]], profile: dict[str, Any]) -> list[dict[str, str]]:
    system_prompt = (
        "你是资深技术面试官与职业规划顾问。请根据以下候选人目标画像，对每道面试母题输出严格 JSON：\n"
        f"- 定位：{profile['profile']['positioning']}\n"
        "- P0 核心保留：Java 并发/JVM/线上排障（01-java-jvm-concurrency）、"
        "Spring Cloud Gateway/Nacos/MQ/Redis/MySQL 高并发分布式（02-distributed-middleware）、"
        "AI 网关/Prompt/Eval/安全护栏/成本优化/AI Coding 管控（03-ai-gateway-governance）、"
        "Agent Loop/记忆/Tool Calling/MCP/多 Agent（04-agent-rag-architecture）。\n"
        "- P1 重点保留：RAG 切分/混合检索/Rerank/增量更新/Eval/Text-to-SQL（04-agent-rag-architecture）、"
        "架构选型 Trade-off/数据迁移/高可用系统设计/故障复盘（05-coding-system-design）。\n"
        "- P2 保底保留：模型推理工程常识（KV Cache/吞吐延迟/选型）、高频并发手写题（LRU/限流器/阻塞队列）与 SQL 调优（05-coding-system-design）。\n"
        "- SKIP 直接剔除（track=\"skip\", priority=\"SKIP\"）：校招初级语法八股、预训练/RLHF/DPO/CUDA 底层训练、偏门竞赛算法、纯 HR 话术。\n\n"
        "请只返回 JSON 对象：{\"results\": [{\"id\": \"...\", \"track\": \"...\", \"priority\": \"P0|P1|P2|SKIP\", "
        "\"seniority\": \"junior|senior|architect\", \"tags\": [\"标签1\", \"标签2\"], \"keep_reason\": \"一句话理由\"}]}。"
    )
    items_payload = [
        {
            "id": x["id"],
            "question": x["canonical_question"],
            "category": x.get("category_title") or x.get("category", ""),
            "topic": x.get("topic", ""),
            "type": x.get("question_type", ""),
            "level": x.get("level", ""),
            "focus": x.get("focus", ""),
        }
        for x in batch
    ]
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": json.dumps(items_payload, ensure_ascii=False)},
    ]


def _classify_with_llm_batch(
    batch: list[dict[str, Any]],
    client: OpenAICompatClient,
    profile: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    messages = _build_llm_prompt(batch, profile)
    raw_content = client.chat_completion(messages, temperature=0.1, json_mode=True)
    parsed = extract_json_object(raw_content)
    rows = parsed.get("results", parsed) if isinstance(parsed, dict) else parsed
    if not isinstance(rows, list):
        raise ValueError(f"Expected list in LLM JSON response, got: {type(rows)}")

    result_map: dict[str, dict[str, Any]] = {}
    for row in rows:
        if isinstance(row, dict) and row.get("id"):
            result_map[str(row["id"])] = validate_classification(row)
    return result_map


def render_study_roadmap(
    kept_items: list[dict[str, Any]],
    stats: dict[str, Any],
    profile: dict[str, Any],
) -> str:
    """Render `index/study_roadmap.md` Markdown checklist."""
    tracks_cfg = profile.get("tracks", {})
    lines: list[str] = [
        "# 面试冲刺复习路线图（Study Roadmap）",
        "",
        f"> 生成时间：`{stats['generated_at']}` ｜ 职业定位：{profile['profile']['positioning']}",
        "",
        "## 一、全局题池统计",
        "",
        f"- **聚类母题总数**：{stats['input_count']}",
        f"- **保留核心题数（P0 + P1 + P2）**：{stats['kept_count']}（P0: {stats['priority_counts'].get('P0', 0)} / P1: {stats['priority_counts'].get('P1', 0)} / P2: {stats['priority_counts'].get('P2', 0)}）",
        f"- **已剔除题数（SKIP）**：{stats['priority_counts'].get('SKIP', 0)}",
        "",
        "| 赛道模块 | P0 | P1 | P2 | 合计 |",
        "| :--- | ---: | ---: | ---: | ---: |",
    ]

    by_track: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in kept_items:
        by_track[item["track"]].append(item)

    for track_id in VALID_TRACKS:
        if track_id == "skip":
            continue
        items_in_track = by_track.get(track_id, [])
        t_name = tracks_cfg.get(track_id, {}).get("name", track_id)
        c = Counter(x["priority"] for x in items_in_track)
        lines.append(
            f"| `{track_id}` {t_name} | {c.get('P0', 0)} | {c.get('P1', 0)} | {c.get('P2', 0)} | {len(items_in_track)} |"
        )

    lines.append("")
    lines.append("## 二、分赛道母题清单")
    lines.append("")

    for track_id in VALID_TRACKS:
        if track_id == "skip":
            continue
        items_in_track = by_track.get(track_id, [])
        if not items_in_track:
            continue
        t_name = tracks_cfg.get(track_id, {}).get("name", track_id)
        lines.append(f"### {t_name}（`{track_id}`，共 {len(items_in_track)} 题）")
        lines.append("")
        for item in items_in_track:
            tags_str = " ".join(f"`{t}`" for t in item.get("tags", [])[:4])
            lines.append(
                f"- [ ] **[{item['priority']}] {item['id']}** {item['canonical_question']} "
                f"（频次: {item['frequency']} | {tags_str}）"
            )
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def run_role_filter(
    input_path: Path = INDEX_DIR / "clustered.json",
    output_pool_path: Path = INDEX_DIR / "canonical_pool.json",
    output_roadmap_path: Path = INDEX_DIR / "study_roadmap.md",
    config_path: Path = DEFAULT_CONFIG_PATH,
    limit: int = 0,
    dry_run: bool = False,
    batch_size: int = 8,
) -> dict[str, Any]:
    """Execute Stage 2 Step 3 role tagging and filtering."""
    settings = load_env_and_settings()
    profile = load_profile(config_path)

    if input_path.exists():
        clustered_payload = read_json(input_path)
        items = list(clustered_payload.get("items", []))
    elif dry_run:
        from pipeline.dedup_cluster import run_dedup

        clustered_payload = run_dedup(limit=limit or 50, dry_run=True)
        items = list(clustered_payload.get("items", []))
    else:
        raise FileNotFoundError(f"Input not found: {input_path}. Run dedup_cluster.py first.")

    if limit > 0:
        items = items[:limit]

    use_llm = bool(settings.llm_api_key) and not dry_run
    mode_name = "llm" if use_llm else "rule_fallback"
    cache = JsonlCache(CACHE_DIR / "role_filter.jsonl", key_field="key")

    decisions: dict[str, dict[str, Any]] = {}
    pending_llm: list[dict[str, Any]] = []

    if use_llm:
        for item in items:
            ckey = f"{settings.llm_model}::{item['id']}::{normalize_for_exact_dedup(item['canonical_question'])}"
            cached = cache.get(ckey)
            if cached and "result" in cached:
                decisions[item["id"]] = validate_classification(cached["result"])
                continue
            # Fast zero-cost pre-skip for unmistakable non-target upstream categories/types
            rule_guess = classify_by_rules(item, profile)
            if rule_guess["priority"] == "SKIP" and (
                item.get("category") in set(profile.get("classification_rules", {}).get("skip_categories", []))
                or item.get("question_type") in set(profile.get("classification_rules", {}).get("skip_types", []))
            ):
                decisions[item["id"]] = rule_guess
                cache.put(ckey, {"id": item["id"], "result": rule_guess, "source": "prefilter"})
            else:
                pending_llm.append(item)

        if pending_llm:
            client = OpenAICompatClient(settings)
            batches = [pending_llm[i : i + batch_size] for i in range(0, len(pending_llm), batch_size)]
            with ThreadPoolExecutor(max_workers=settings.llm_concurrency) as pool:
                futures = {pool.submit(_classify_with_llm_batch, b, client, profile): b for b in batches}
                for fut in as_completed(futures):
                    batch = futures[fut]
                    try:
                        batch_res = fut.result()
                    except Exception as exc:
                        print(f"[WARN] LLM batch failed ({exc}); falling back to rules for {len(batch)} items.")
                        batch_res = {}
                    for item in batch:
                        res = batch_res.get(item["id"])
                        if res is None:
                            res = classify_by_rules(item, profile)
                        decisions[item["id"]] = res
                        ckey = f"{settings.llm_model}::{item['id']}::{normalize_for_exact_dedup(item['canonical_question'])}"
                        cache.put(ckey, {"id": item["id"], "result": res, "source": "llm"})
    else:
        for item in items:
            decisions[item["id"]] = classify_by_rules(item, profile)

    kept_items: list[dict[str, Any]] = []
    skipped_samples: list[dict[str, Any]] = []
    priority_counts: Counter[str] = Counter()
    track_counts: Counter[str] = Counter()

    for item in items:
        cls = decisions[item["id"]]
        priority_counts[cls["priority"]] += 1
        track_counts[cls["track"]] += 1

        if cls["priority"] == "SKIP" or cls["track"] == "skip":
            if len(skipped_samples) < 20:
                skipped_samples.append(
                    {
                        "id": item["id"],
                        "canonical_question": item["canonical_question"],
                        "keep_reason": cls["keep_reason"],
                    }
                )
            continue

        merged = dict(item)
        merged["track"] = cls["track"]
        merged["priority"] = cls["priority"]
        merged["seniority"] = cls["seniority"]
        merged["tags"] = cls["tags"] or item.get("keywords", [])[:4]
        merged["keep_reason"] = cls["keep_reason"]
        kept_items.append(merged)

    kept_items.sort(
        key=lambda x: (
            PRIORITY_ORDER.get(x["priority"], 9),
            -int(x.get("frequency", 1)),
            x["id"],
        )
    )

    generated_at = datetime.now(timezone.utc).isoformat()
    meta = {
        "generated_at": generated_at,
        "classifier_mode": mode_name,
        "fallback_reason": (
            ""
            if use_llm
            else "LLM_API_KEY 未配置或处于 dry-run 模式，已启用基于 profile.yaml 的本地确定性规则打标（未写入 LLM 缓存）"
        ),
        "input_count": len(items),
        "kept_count": len(kept_items),
        "skipped_count": priority_counts.get("SKIP", 0),
        "priority_counts": dict(priority_counts),
        "track_counts": dict(track_counts),
        "skipped_samples": skipped_samples,
    }
    pool_payload = {"meta": meta, "items": kept_items}
    roadmap_md = render_study_roadmap(kept_items, meta, profile)

    if not dry_run:
        write_json(output_pool_path, pool_payload)
        output_roadmap_path.parent.mkdir(parents=True, exist_ok=True)
        output_roadmap_path.write_text(roadmap_md, encoding="utf-8")

    return pool_payload


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Filter and tag clustered questions against profile.yaml.")
    parser.add_argument("--input", type=Path, default=INDEX_DIR / "clustered.json", help="Input clustered.json path.")
    parser.add_argument(
        "--output-pool",
        type=Path,
        default=INDEX_DIR / "canonical_pool.json",
        help="Output canonical_pool.json path.",
    )
    parser.add_argument(
        "--output-roadmap",
        type=Path,
        default=INDEX_DIR / "study_roadmap.md",
        help="Output study_roadmap.md path.",
    )
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH, help="Path to profile.yaml.")
    parser.add_argument("--limit", type=int, default=0, help="Process at most N clustered items (0 = all).")
    parser.add_argument("--batch-size", type=int, default=8, help="LLM batch size per request.")
    parser.add_argument("--dry-run", action="store_true", help="Run without calling paid API or writing outputs.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    payload = run_role_filter(
        input_path=args.input,
        output_pool_path=args.output_pool,
        output_roadmap_path=args.output_roadmap,
        config_path=args.config,
        limit=args.limit,
        dry_run=args.dry_run,
        batch_size=args.batch_size,
    )
    meta = payload["meta"]
    mode = "[DRY-RUN]" if args.dry_run else "[SAVED]"
    if meta["fallback_reason"]:
        print(f"[WARN] {meta['fallback_reason']}")
    print(
        f"{mode} role_filter: input={meta['input_count']} -> kept={meta['kept_count']} "
        f"(priorities={meta['priority_counts']}) -> {args.output_pool}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
