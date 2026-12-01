import tempfile
import unittest
from pathlib import Path

from pipeline.common import load_profile, write_json
from pipeline.generate_cards import TODO_ANCHOR, run_generate_cards, validate_card_markdown
from pipeline.role_filter import classify_by_rules


class TestRoleFilterAndCards(unittest.TestCase):
    def setUp(self) -> None:
        self.profile = load_profile()

    def test_rule_classifier_matches_profile_dimensions(self) -> None:
        cases = [
            (
                {
                    "id": "Q-1",
                    "canonical_question": "线上 JVM CPU 飙升和 OOM 如何用 jcmd/jstat 排查？",
                    "category": "software",
                    "topic": "Java、Spring 与 JVM",
                    "question_type": "故障排查",
                    "level": "深入",
                    "focus": "GC 日志与线程栈定位",
                },
                "01-java-jvm-concurrency",
                "P0",
            ),
            (
                {
                    "id": "Q-2",
                    "canonical_question": "Spring Cloud Gateway 如何透传 userId 与 traceId？",
                    "category": "software",
                    "topic": "系统架构与业务设计",
                    "question_type": "方案设计",
                    "level": "进阶",
                    "focus": "GlobalFilter 与请求头/Reactor Context",
                },
                "02-distributed-middleware",
                "P0",
            ),
            (
                {
                    "id": "Q-3",
                    "canonical_question": "AI 网关如何设计多模型路由、Token 限流与降级策略？",
                    "category": "ai_engineering",
                    "topic": "AI 应用架构与接口",
                    "question_type": "系统设计",
                    "level": "深入",
                    "focus": "限流、配额与熔断",
                },
                "03-ai-gateway-governance",
                "P0",
            ),
            (
                {
                    "id": "Q-4",
                    "canonical_question": "MCP 中 SSE 与 Streamable HTTP 有什么区别？",
                    "category": "agent",
                    "topic": "MCP、A2A 与工具协议",
                    "question_type": "比较选型",
                    "level": "进阶",
                    "focus": "传输机制",
                },
                "04-agent-rag-architecture",
                "P0",
            ),
            (
                {
                    "id": "Q-5",
                    "canonical_question": "RAG 中混合检索（BM25 + 向量）与 Rerank 如何组合？",
                    "category": "rag",
                    "topic": "混合检索与重排序",
                    "question_type": "方案设计",
                    "level": "进阶",
                    "focus": "RRF 与 Cross-Encoder",
                },
                "04-agent-rag-architecture",
                "P1",
            ),
            (
                {
                    "id": "Q-6",
                    "canonical_question": "手写线程安全的 LRU 缓存与令牌桶限流器。",
                    "category": "coding",
                    "topic": "并发、文件与工程编码",
                    "question_type": "代码题",
                    "level": "进阶",
                    "focus": "双向链表与并发控制",
                },
                "05-coding-system-design",
                "P2",
            ),
            (
                {
                    "id": "Q-7",
                    "canonical_question": "GRPO 强化学习与 DPO 对齐算法的奖励函数推导是什么？",
                    "category": "training",
                    "topic": "偏好对齐",
                    "question_type": "原理机制",
                    "level": "深入",
                    "focus": "数学推导",
                },
                "skip",
                "SKIP",
            ),
        ]

        for item, expected_track, expected_priority in cases:
            res = classify_by_rules(item, self.profile)
            self.assertEqual(res["track"], expected_track, msg=f"Failed track for {item['id']}: {res}")
            self.assertEqual(res["priority"], expected_priority, msg=f"Failed priority for {item['id']}: {res}")

    def test_generate_cards_template_validation_and_overwrite_guard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pool_path = root / "canonical_pool.json"
            kb_dir = root / "knowledge-base"
            write_json(
                pool_path,
                {
                    "meta": {"kept_count": 1},
                    "items": [
                        {
                            "id": "Q-0016",
                            "canonical_question": "MCP 中 SSE 与 Streamable HTTP 有什么区别？",
                            "track": "04-agent-rag-architecture",
                            "priority": "P0",
                            "tags": ["MCP"],
                            "frequency": 2,
                            "source_ids": ["Q-0016"],
                            "variants": ["MCP 传输协议演变"],
                            "collections": [],
                            "focus": "双工与连接复用差异",
                        }
                    ],
                },
            )

            summary1 = run_generate_cards(pool_path=pool_path, kb_dir=kb_dir, limit=1, dry_run=False)
            self.assertEqual(summary1["generated_count"], 1)
            card_path = kb_dir / "04-agent-rag-architecture" / "Q-0016.md"
            text = card_path.read_text(encoding="utf-8")
            validate_card_markdown(text)
            self.assertIn(TODO_ANCHOR, text)

            # Second run without --overwrite skips existing card
            summary2 = run_generate_cards(pool_path=pool_path, kb_dir=kb_dir, limit=1, overwrite=False, dry_run=False)
            self.assertEqual(summary2["generated_count"], 0)
            self.assertEqual(summary2["skipped_existing_count"], 1)


if __name__ == "__main__":
    unittest.main()
