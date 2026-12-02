"""Stage 2 Step 3: Role-profile tagging, value scoring, and quota filtering -> canonical_pool.json & study_roadmap.md.

Classifies clustered questions against `pipeline/config/profile.yaml`:
  - `track`: 01-java-jvm-concurrency | 02-distributed-middleware |
             03-ai-gateway-governance | 04-agent-rag-architecture |
             05-coding-system-design | 06-cloud-native-devops |
             07-fullstack-engineering | skip
  - `priority`: P0 | P1 | P2 | SKIP
  - `seniority`: junior | senior | architect
  - `tags`: list[str]
  - `keep_reason`: str
  - `value_score`: int (0..100 resume relevance & interview ROI score)

Supports OpenAI-compatible Chat Completions with JSONL breakpoint resume
(`index/cache/role_filter.jsonl`), `--limit N`, `--dry-run`, zero-key
deterministic rule fallback, per-track value curation, and merging
`pipeline/config/resume_custom_questions.yaml`.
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

import yaml

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.common import (
    CACHE_DIR,
    DEFAULT_CONFIG_PATH,
    INDEX_DIR,
    KNOWLEDGE_BASE_DIR,
    UPSTREAM_PRIORITY_RANK,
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
DEFAULT_CUSTOM_QUESTIONS_PATH = Path(__file__).resolve().parent / "config" / "resume_custom_questions.yaml"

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
    "jstack": "jstack",
    "arthas": "Arthas",
    "线程池": "线程池",
    "concurrenthashmap": "ConcurrentHashMap",
    "reentrantlock": "ReentrantLock",
    "synchronized": "synchronized",
    "threadlocal": "ThreadLocal",
    "spring": "Spring",
    "mybatis": "MyBatis",
    "dubbo": "Dubbo",
    "spring cloud gateway": "Spring Cloud Gateway",
    "gateway": "API网关",
    "nacos": "Nacos",
    "apollo": "Apollo",
    "kafka": "Kafka",
    "rocketmq": "RocketMQ",
    "rabbitmq": "RabbitMQ",
    "mq": "消息队列",
    "幂等": "幂等性",
    "redis": "Redis",
    "redisson": "Redisson",
    "mysql": "MySQL",
    "sql server": "SQL Server",
    "innodb": "InnoDB",
    "mvcc": "MVCC",
    "分库分表": "分库分表",
    "一致性哈希": "一致性Hash",
    "一致性 hash": "一致性Hash",
    "xxl-job": "XXL-JOB",
    "elastic-job": "Elastic-Job",
    "分布式锁": "分布式锁",
    "分布式事务": "分布式事务",
    "对账": "对账",
    "数据迁移": "数据迁移",
    "oauth": "OAuth2",
    "jwt": "JWT",
    "kubernetes": "Kubernetes",
    "k8s": "Kubernetes",
    "crd": "CRD",
    "operator": "Operator",
    "etcd": "etcd",
    "helm": "Helm",
    "docker": "Docker",
    "cgroup": "cgroup",
    "harbor": "Harbor",
    "jenkins": "Jenkins",
    "ci/cd": "CI/CD",
    "devops": "DevOps",
    "nginx": "Nginx",
    "linux": "Linux",
    "monorepo": "Monorepo",
    "tdd": "TDD",
    "mock": "Mock",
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
    "claude code": "Claude Code",
    "codex": "Codex",
    "agent": "Agent",
    "agent loop": "Agent Loop",
    "react": "ReAct",
    "tool calling": "Tool Calling",
    "function calling": "Function Calling",
    "mcp": "MCP",
    "a2a": "A2A",
    "上下文工程": "上下文工程",
    "context engineering": "上下文工程",
    "harness": "Harness",
    "记忆": "记忆系统",
    "langgraph": "LangGraph",
    "spring ai": "Spring AI",
    "多 agent": "多Agent",
    "rag": "RAG",
    "混合检索": "混合检索",
    "bm25": "BM25",
    "rerank": "Rerank",
    "重排": "Rerank",
    "text-to-sql": "Text-to-SQL",
    "nl2sql": "Text-to-SQL",
    "vue": "Vue 3",
    "typescript": "TypeScript",
    "graphql": "GraphQL",
    "小程序": "微信小程序",
    "微信小程序": "微信小程序",
    "sse": "SSE",
    "websocket": "WebSocket",
    "restful": "REST API",
    "rest api": "REST API",
    "kv cache": "KV Cache",
    "lru": "LRU",
    "限流": "限流",
    "阻塞队列": "阻塞队列",
    "sql": "SQL调优",
}

_AGENT_REACT_HINTS = (
    "agent",
    "thought",
    "action",
    "observation",
    "tool",
    "planning",
    "推理",
    "反思",
    "plan-and-execute",
    "设计模式",
    "大模型",
    "llm",
)

_HIGH_SIGNAL_QTYPES = {"系统设计", "故障排查", "方案设计", "原理机制", "技术决策", "比较选型", "效果评估"}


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

    result: dict[str, Any] = {
        "track": track,
        "priority": priority,
        "seniority": seniority,
        "tags": tags,
        "keep_reason": keep_reason,
    }
    if "value_score" in raw and raw["value_score"] is not None:
        result["value_score"] = max(0, min(100, int(raw["value_score"])))
    return result


def _keyword_in_text(kw: str, text_lower: str) -> bool:
    """Match ASCII keywords on alphanumeric boundaries to avoid false hits like 'react' in 'reactor'."""
    kw_low = kw.lower().strip()
    if not kw_low:
        return False
    if re.fullmatch(r"[a-z0-9_.+#\-/\s]+", kw_low):
        return bool(re.search(rf"(?<![a-z0-9]){re.escape(kw_low)}(?![a-z0-9])", text_lower))
    return kw_low in text_lower


def _is_agent_react_context(item: dict[str, Any], text_lower: str) -> bool:
    """Distinguish ReAct Agent reasoning pattern from React frontend framework."""
    categories = set(item.get("categories") or ([item["category"]] if item.get("category") else []))
    if categories & {"agent", "ai_engineering"}:
        return True
    if "frontend" in text_lower or "前端" in text_lower or "hooks" in text_lower or "fiber" in text_lower:
        return False
    return any(_keyword_in_text(h, text_lower) for h in _AGENT_REACT_HINTS)


def _extract_tags(text_lower: str, matched_kws: list[str], topic: str, track: str = "") -> list[str]:
    tags: list[str] = []
    for kw in matched_kws:
        label = _TAG_CANONICAL_MAP.get(kw, kw)
        if label not in tags:
            tags.append(label)
    for kw, label in _TAG_CANONICAL_MAP.items():
        if kw == "react" and track == "07-fullstack-engineering":
            label = "React"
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


def compute_value_score(
    item: dict[str, Any],
    profile: dict[str, Any],
    matched_hits: list[str],
    priority: str,
    rule_score: int = 0,
) -> int:
    """Compute 0..100 interview ROI & resume relevance score for ranking and filtering."""
    if priority == "SKIP":
        return 0

    title = item.get("canonical_question") or item.get("title") or ""
    focus = item.get("focus", "")
    topic = item.get("topic", "")
    text_lower = f"{title} {focus} {topic}".lower()

    scoring_cfg = profile.get("value_scoring", {})
    strong_kws = scoring_cfg.get("resume_strong_keywords", [])
    resume_hits = sum(1 for kw in strong_kws if _keyword_in_text(str(kw), text_lower))

    # Base priority anchor
    score = {"P0": 32, "P1": 24, "P2": 18}.get(priority, 15)

    # Rule match + resume keyword anchor (0..32)
    score += min(16, rule_score * 2 + len(matched_hits) * 2)
    score += min(18, resume_hits * 6)

    # Upstream priority & cross-collection frequency
    up_prio = str(item.get("upstream_priority", "")).strip()
    if up_prio == "优先准备":
        score += 14
    elif up_prio == "进阶补充":
        score += 7

    freq = int(item.get("frequency", 1))
    if freq >= 5:
        score += 18
    elif freq >= 3:
        score += 13
    elif freq >= 2:
        score += 8

    if len(item.get("collections") or []) >= 2:
        score += 5

    # Question depth & type quality
    level = str(item.get("level", "")).strip()
    if level == "深入":
        score += 12
    elif level == "进阶":
        score += 6

    qtype = str(item.get("question_type", "")).strip()
    if qtype in _HIGH_SIGNAL_QTYPES:
        score += 9
    elif qtype == "代码题":
        score += 8
    elif qtype == "项目深挖":
        score += 5
    elif qtype == "概念解释":
        score += 2

    # Unmerged standalone collection items lack rich metadata; require stronger hits/freq
    if item.get("source_type") == "collection_item" and freq < 2:
        score -= 8

    # Overly terse (< 8 chars) or bloated (> 140 chars) prompts are lower signal
    t_len = len(title.strip())
    if t_len < 8:
        score -= 10
    elif t_len > 140:
        score -= 6

    return max(0, min(100, score))


def classify_by_rules(item: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    """Deterministic zero-key classifier driven by `profile.yaml`."""
    rules = profile.get("classification_rules", {})
    title = item.get("canonical_question") or item.get("title") or ""
    focus = item.get("focus", "")
    topic = item.get("topic", "")
    topics = set(item.get("topics") or ([topic] if topic else []))
    categories = set(item.get("categories") or ([item["category"]] if item.get("category") else []))
    qtype = item.get("question_type", "")
    level = item.get("level", "")
    source_type = item.get("source_type", "question")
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
                "value_score": 0,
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
                "value_score": 0,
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
                "value_score": 0,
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
                    "keep_reason": f"命中剔除关键词「{kw}」（模型训练/对齐/初级切图/非目标八股）。",
                    "value_score": 0,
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
                    "keep_reason": f"命中初级语法八股关键词「{kw}」，不符合9年资深工程师定位。",
                    "value_score": 0,
                }
            )

    seniority = "architect" if (level == "深入" or qtype == "系统设计") else "senior"

    # 2. Disambiguate ReAct Agent vs React frontend before generic matching
    if _keyword_in_text("react", text_lower) and not _is_agent_react_context(item, text_lower):
        # Frontend React goes straight to fullstack track (P1) unless stronger P0 backend/devops hits
        score = compute_value_score(item, profile, ["react"], "P1", rule_score=3)
        return validate_classification(
            {
                "track": "07-fullstack-engineering",
                "priority": "P1",
                "seniority": seniority,
                "tags": _extract_tags(text_lower, ["react"], topic, track="07-fullstack-engineering"),
                "keep_reason": "命中 P1 全栈前端核心机制（React）。",
                "value_score": score,
            }
        )

    # 3. Match P0 -> P1 -> P2 tracks
    p0_track, p0_hits, p0_score = _match_rule_group(text_lower, topics, rules.get("p0_track_rules", {}))
    p1_track, p1_hits, p1_score = _match_rule_group(text_lower, topics, rules.get("p1_track_rules", {}))
    p2_track, p2_hits, p2_score = _match_rule_group(text_lower, topics, rules.get("p2_track_rules", {}))

    if p0_score >= max(3, p1_score, p2_score) and p0_track:
        vscore = compute_value_score(item, profile, p0_hits, "P0", rule_score=p0_score)
        return validate_classification(
            {
                "track": p0_track,
                "priority": "P0",
                "seniority": seniority,
                "tags": _extract_tags(text_lower, p0_hits, topic, track=p0_track),
                "keep_reason": f"命中 P0 核心维度（{p0_track}），匹配特征：{', '.join(p0_hits[:3]) or topic}。",
                "value_score": vscore,
            }
        )

    if p1_score >= max(2, p2_score) and p1_track:
        vscore = compute_value_score(item, profile, p1_hits, "P1", rule_score=p1_score)
        return validate_classification(
            {
                "track": p1_track,
                "priority": "P1",
                "seniority": seniority,
                "tags": _extract_tags(text_lower, p1_hits, topic, track=p1_track),
                "keep_reason": f"命中 P1 重点维度（{p1_track}），匹配特征：{', '.join(p1_hits[:3]) or topic}。",
                "value_score": vscore,
            }
        )

    if p2_score >= 2 and p2_track:
        vscore = compute_value_score(item, profile, p2_hits, "P2", rule_score=p2_score)
        return validate_classification(
            {
                "track": p2_track,
                "priority": "P2",
                "seniority": "senior",
                "tags": _extract_tags(text_lower, p2_hits, topic, track=p2_track),
                "keep_reason": f"命中 P2 保底维度（{p2_track}），匹配特征：{', '.join(p2_hits[:3]) or topic}。",
                "value_score": vscore,
            }
        )

    # 4. Controlled category-level fallback ONLY for structured Q-* items (never flood unmerged COL-*)
    if source_type != "collection_item":
        if "ai_engineering" in categories:
            vscore = compute_value_score(item, profile, [], "P1", rule_score=2)
            return validate_classification(
                {
                    "track": "03-ai-gateway-governance",
                    "priority": "P1",
                    "seniority": seniority,
                    "tags": _extract_tags(text_lower, [], topic or "AI工程化"),
                    "keep_reason": "属于 AI 应用工程与治理范畴（标准 Q-* 母题），按 P1 保留。",
                    "value_score": vscore,
                }
            )
        if "agent" in categories:
            vscore = compute_value_score(item, profile, [], "P0", rule_score=2)
            return validate_classification(
                {
                    "track": "04-agent-rag-architecture",
                    "priority": "P0",
                    "seniority": seniority,
                    "tags": _extract_tags(text_lower, [], topic or "Agent"),
                    "keep_reason": "属于 Agent 原理与系统范畴（标准 Q-* 母题），匹配核心增量方向。",
                    "value_score": vscore,
                }
            )
        if "rag" in categories:
            vscore = compute_value_score(item, profile, [], "P1", rule_score=2)
            return validate_classification(
                {
                    "track": "04-agent-rag-architecture",
                    "priority": "P1",
                    "seniority": seniority,
                    "tags": _extract_tags(text_lower, [], topic or "RAG"),
                    "keep_reason": "属于 RAG 与知识系统范畴（标准 Q-* 母题），按 P1 重点保留。",
                    "value_score": vscore,
                }
            )
        if "llm" in categories and any(k in text_lower for k in ("推理", "上下文", "窗口", "选型", "kv", "token", "延迟")):
            vscore = compute_value_score(item, profile, [], "P2", rule_score=2)
            return validate_classification(
                {
                    "track": "05-coding-system-design",
                    "priority": "P2",
                    "seniority": "senior",
                    "tags": _extract_tags(text_lower, [], topic or "推理工程"),
                    "keep_reason": "属于模型推理工程常识，按 P2 保底保留。",
                    "value_score": vscore,
                }
            )

    return validate_classification(
        {
            "track": "skip",
            "priority": "SKIP",
            "seniority": "junior",
            "tags": [topic] if topic else ["未匹配"],
            "keep_reason": "未命中目标 9 年全栈/AI Agent/DevOps 核心维度，予以剔除。",
            "value_score": 0,
        }
    )


def _load_existing_card_ids(kb_dir: Path = KNOWLEDGE_BASE_DIR) -> set[str]:
    if not kb_dir.exists():
        return set()
    return {
        p.stem
        for p in kb_dir.rglob("*.md")
        if p.is_file() and p.name not in {"README.md", "TEMPLATE.md"}
    }


def load_custom_questions(custom_path: Path = DEFAULT_CUSTOM_QUESTIONS_PATH) -> list[dict[str, Any]]:
    """Load curated resume-specific questions from YAML."""
    if not custom_path.exists():
        return []
    raw = yaml.safe_load(custom_path.read_text(encoding="utf-8")) or {}
    rows = raw.get("questions") or []
    records: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict) or not row.get("id") or not row.get("canonical_question"):
            continue
        cls = validate_classification(
            {
                "track": row.get("track", "05-coding-system-design"),
                "priority": row.get("priority", "P0"),
                "seniority": row.get("seniority", "architect"),
                "tags": row.get("tags", []),
                "keep_reason": row.get("keep_reason", "简历核心项目定制母题。"),
                "value_score": row.get("value_score", 95),
            }
        )
        records.append(
            {
                "id": str(row["id"]).strip(),
                "canonical_question": str(row["canonical_question"]).strip(),
                "variants": [str(v).strip() for v in (row.get("variants") or []) if str(v).strip()],
                "frequency": int(row.get("frequency", 5)),
                "cluster_size": 1,
                "source_ids": [str(row["id"]).strip()],
                "source_type": "resume_custom",
                "category": "resume_custom",
                "category_title": "个人简历专属深挖",
                "categories": ["resume_custom"],
                "topic": str(row.get("topic") or "简历专属深挖").strip(),
                "topics": [str(row.get("topic") or "简历专属深挖").strip()],
                "question_type": str(row.get("question_type") or "项目深挖").strip(),
                "level": "深入",
                "upstream_priority": "优先准备",
                "focus": str(row.get("focus", "")).strip(),
                "keywords": list(cls["tags"]),
                "collections": [{"id": "RESUME-CUSTOM", "title": "顾其凡简历专属高价值题库"}],
                "source_refs": [],
                "updated_at": datetime.now(timezone.utc).date().isoformat(),
                "track": cls["track"],
                "priority": cls["priority"],
                "seniority": cls["seniority"],
                "tags": cls["tags"],
                "keep_reason": cls["keep_reason"],
                "value_score": cls.get("value_score", 95),
            }
        )
    return records


def _build_llm_prompt(batch: list[dict[str, Any]], profile: dict[str, Any]) -> list[dict[str, str]]:
    system_prompt = (
        "你是资深技术面试官与职业规划顾问。请根据以下候选人目标画像，对每道面试母题输出严格 JSON：\n"
        f"- 定位：{profile['profile']['positioning']}\n"
        "- P0 核心保留：Java 并发/JVM/Arthas 线上排障（01-java-jvm-concurrency）、"
        "Gateway/Nacos/Dubbo/MQ/Redis/MySQL/SQL Server/分库分表/OAuth2（02-distributed-middleware）、"
        "AI 网关/Prompt/Eval/安全护栏/Claude Code & Codex 管控（03-ai-gateway-governance）、"
        "Agent Loop/ReAct/记忆/Tool Calling/MCP/A2A/多 Agent（04-agent-rag-architecture）、"
        "K8s(CKA)/CRD/Docker/Harbor/CI-CD/Jenkins/DevOps（06-cloud-native-devops）。\n"
        "- P1 重点保留：RAG 全链路与 Text-to-SQL（04-agent-rag-architecture）、"
        "数据迁移/对账/故障复盘/系统设计（05-coding-system-design）、"
        "容器交付与 Monorepo/TDD（06-cloud-native-devops）、"
        "TypeScript/Vue 3/React/GraphQL/微信小程序/SSE/WebSocket（07-fullstack-engineering）。\n"
        "- P2 保底保留：模型推理工程常识/高频并发手写/SQL 编程（05-coding-system-design）、"
        "TDD/设计模式（01-java-jvm-concurrency）、Linux/OS（06-cloud-native-devops）、Web 网络协议（07-fullstack-engineering）。\n"
        "- SKIP 直接剔除（track=\"skip\", priority=\"SKIP\"）：校招初级语法八股、初级 CSS 切图、预训练/RLHF/DPO/CUDA、C++/Go/Android/iOS、纯 HR 话术。\n\n"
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
        f"- **简历专属定制母题**：{stats.get('custom_questions_added', 0)} 题",
        f"- **已剔除 / 配额裁剪题数**：{stats['skipped_count']}",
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
    lines.append("## 二、分赛道母题清单（按优先级与价值分排序）")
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
            vscore = item.get("value_score", 0)
            lines.append(
                f"- [ ] **[{item['priority']}] {item['id']}** {item['canonical_question']} "
                f"（价值分: {vscore} | 频次: {item['frequency']} | {tags_str}）"
            )
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def _apply_value_curation(
    candidates: list[dict[str, Any]],
    profile: dict[str, Any],
    pinned_ids: set[str],
    apply_curation: bool,
) -> tuple[list[dict[str, Any]], int]:
    """Filter low-ROI noise and cap each track by `max_per_track`, always preserving pinned/custom items."""
    if not apply_curation:
        return candidates, 0

    scoring_cfg = profile.get("value_scoring", {})
    min_scores = scoring_cfg.get("min_value_score", {})
    col_min_freq = int(scoring_cfg.get("unmerged_col_min_frequency", 2))
    max_per_track = scoring_cfg.get("max_per_track", {})

    passed: list[dict[str, Any]] = []
    dropped = 0

    for item in candidates:
        is_pinned = item["id"] in pinned_ids or item.get("source_type") == "resume_custom"
        if is_pinned:
            passed.append(item)
            continue

        if item.get("source_type") == "collection_item" and int(item.get("frequency", 1)) < col_min_freq:
            dropped += 1
            continue

        min_req = int(min_scores.get(item["priority"], 0))
        if int(item.get("value_score", 0)) < min_req:
            dropped += 1
            continue

        passed.append(item)

    if not max_per_track:
        return passed, dropped

    by_track: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in passed:
        by_track[item["track"]].append(item)

    curated: list[dict[str, Any]] = []
    for track_id, group in by_track.items():
        cap = int(max_per_track.get(track_id, 0))
        if cap <= 0 or len(group) <= cap:
            curated.extend(group)
            continue

        pinned_group = [
            x for x in group if x["id"] in pinned_ids or x.get("source_type") == "resume_custom"
        ]
        other_group = [
            x for x in group if not (x["id"] in pinned_ids or x.get("source_type") == "resume_custom")
        ]
        other_group.sort(
            key=lambda x: (
                PRIORITY_ORDER.get(x["priority"], 9),
                -int(x.get("value_score", 0)),
                -int(x.get("frequency", 1)),
                x["id"],
            )
        )
        # Ensure P0/P1/P2 diversity when a track spans multiple priority tiers (e.g., Agent P0 + RAG P1, or P1 + P2)
        p0_items = [x for x in other_group if x["priority"] == "P0"]
        p1_items = [x for x in other_group if x["priority"] == "P1"]
        p2_items = [x for x in other_group if x["priority"] == "P2"]
        remaining_slots = max(0, cap - len(pinned_group))

        if p0_items and p1_items and track_id == "04-agent-rag-architecture":
            # Reserve ~30% slots for P1 RAG items alongside P0 Agent items
            p1_quota = min(len(p1_items), max(15, int(remaining_slots * 0.3)))
            p0_quota = min(len(p0_items), remaining_slots - p1_quota)
            kept_others = p0_items[:p0_quota] + p1_items[:p1_quota]
            if len(kept_others) < remaining_slots:
                leftover = p0_items[p0_quota:] + p1_items[p1_quota:] + p2_items
                kept_others.extend(leftover[: remaining_slots - len(kept_others)])
        elif p1_items and p2_items and track_id == "05-coding-system-design":
            # Reserve ~30% slots for P2 coding/SQL/inference items alongside P1 system design
            p2_quota = min(len(p2_items), max(15, int(remaining_slots * 0.3)))
            p1_quota = min(len(p1_items), remaining_slots - p2_quota)
            kept_others = p1_items[:p1_quota] + p2_items[:p2_quota]
            if len(kept_others) < remaining_slots:
                leftover = p1_items[p1_quota:] + p2_items[p2_quota:]
                kept_others.extend(leftover[: remaining_slots - len(kept_others)])
        else:
            kept_others = other_group[:remaining_slots]

        dropped += len(other_group) - len(kept_others)
        curated.extend(pinned_group)
        curated.extend(kept_others)

    return curated, dropped


def run_role_filter(
    input_path: Path = INDEX_DIR / "clustered.json",
    output_pool_path: Path = INDEX_DIR / "canonical_pool.json",
    output_roadmap_path: Path = INDEX_DIR / "study_roadmap.md",
    config_path: Path = DEFAULT_CONFIG_PATH,
    custom_questions_path: Path = DEFAULT_CUSTOM_QUESTIONS_PATH,
    limit: int = 0,
    dry_run: bool = False,
    batch_size: int = 8,
) -> dict[str, Any]:
    """Execute Stage 2 Step 3 role tagging, value scoring, and curation."""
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
                        rule_fallback = classify_by_rules(item, profile)
                        res = batch_res.get(item["id"])
                        if res is None:
                            res = rule_fallback
                        elif "value_score" not in res:
                            res["value_score"] = compute_value_score(
                                item,
                                profile,
                                [],
                                res["priority"],
                                rule_score=2,
                            )
                        decisions[item["id"]] = res
                        ckey = f"{settings.llm_model}::{item['id']}::{normalize_for_exact_dedup(item['canonical_question'])}"
                        cache.put(ckey, {"id": item["id"], "result": res, "source": "llm"})
    else:
        for item in items:
            decisions[item["id"]] = classify_by_rules(item, profile)

    raw_kept: list[dict[str, Any]] = []
    skipped_samples: list[dict[str, Any]] = []
    raw_skipped_count = 0

    for item in items:
        cls = decisions[item["id"]]
        if cls["priority"] == "SKIP" or cls["track"] == "skip":
            raw_skipped_count += 1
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
        merged["value_score"] = int(
            cls.get("value_score")
            if cls.get("value_score") is not None
            else compute_value_score(item, profile, [], cls["priority"], rule_score=2)
        )
        raw_kept.append(merged)

    pinned_ids = _load_existing_card_ids()
    # Apply value threshold & track quotas on full/large runs (> 200 items); skip quota trimming on tiny smoke tests
    apply_curation = limit == 0 or len(items) > 200
    kept_items, curated_dropped = _apply_value_curation(
        raw_kept,
        profile=profile,
        pinned_ids=pinned_ids,
        apply_curation=apply_curation,
    )

    # Merge resume custom questions (always preserved on full runs)
    custom_added = 0
    if apply_curation:
        existing_ids = {x["id"] for x in kept_items}
        for c_item in load_custom_questions(custom_questions_path):
            if c_item["id"] not in existing_ids:
                kept_items.append(c_item)
                existing_ids.add(c_item["id"])
                custom_added += 1

    kept_items.sort(
        key=lambda x: (
            PRIORITY_ORDER.get(x["priority"], 9),
            -int(x.get("value_score", 0)),
            -int(x.get("frequency", 1)),
            x["id"],
        )
    )

    final_priority_counts: Counter[str] = Counter(x["priority"] for x in kept_items)
    final_track_counts: Counter[str] = Counter(x["track"] for x in kept_items)
    total_skipped = raw_skipped_count + curated_dropped
    final_priority_counts["SKIP"] = total_skipped
    final_track_counts["skip"] = total_skipped

    generated_at = datetime.now(timezone.utc).isoformat()
    meta = {
        "generated_at": generated_at,
        "classifier_mode": mode_name,
        "fallback_reason": (
            ""
            if use_llm
            else "LLM_API_KEY 未配置或处于 dry-run 模式，已启用基于 profile.yaml 的本地确定性规则与价值评分（未写入 LLM 缓存）"
        ),
        "input_count": len(items),
        "kept_count": len(kept_items),
        "custom_questions_added": custom_added,
        "curated_dropped_count": curated_dropped,
        "skipped_count": total_skipped,
        "priority_counts": dict(final_priority_counts),
        "track_counts": dict(final_track_counts),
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
    parser = argparse.ArgumentParser(description="Filter, value-score, and tag clustered questions against profile.yaml.")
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
    parser.add_argument(
        "--custom-questions",
        type=Path,
        default=DEFAULT_CUSTOM_QUESTIONS_PATH,
        help="Path to resume_custom_questions.yaml.",
    )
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
        custom_questions_path=args.custom_questions,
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
        f"(custom={meta['custom_questions_added']}, curated_dropped={meta['curated_dropped_count']}, "
        f"priorities={meta['priority_counts']}) -> {args.output_pool}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
