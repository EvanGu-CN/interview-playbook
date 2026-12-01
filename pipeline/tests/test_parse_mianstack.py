import json
import tempfile
import unittest
from pathlib import Path

from pipeline.common import clean_display_title, normalize_for_exact_dedup
from pipeline.parse_mianstack import exact_deduplicate, load_upstream_records, run_parse


class TestParseMianstack(unittest.TestCase):
    def test_normalization_strips_prefixes_and_preserves_symbols(self) -> None:
        self.assertEqual(clean_display_title("1. 什么是 Prompt Engineering？"), "什么是 Prompt Engineering?")
        self.assertEqual(clean_display_title("Q12：  ConcurrentHashMap 原理 "), "ConcurrentHashMap 原理")
        self.assertEqual(
            normalize_for_exact_dedup("1. 什么是 Prompt Engineering？"),
            normalize_for_exact_dedup("什么是Prompt Engineering? "),
        )
        self.assertNotEqual(
            normalize_for_exact_dedup("C++ 虚函数表原理"),
            normalize_for_exact_dedup("C 虚函数表原理"),
        )
        self.assertNotEqual(
            normalize_for_exact_dedup("B+树和B树区别"),
            normalize_for_exact_dedup("B树和B树区别"),
        )

    def test_load_and_exact_dedup_with_mock_upstream(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "questions").mkdir()
            (root / "collections").mkdir()

            (root / "categories.json").write_text(
                json.dumps([{"id": "software", "title": "软件工程基础", "description": "", "topics": []}], ensure_ascii=False),
                encoding="utf-8",
            )
            (root / "aliases.json").write_text(
                json.dumps([{"from": "Q-1423", "to": "Q-0801", "reason": "duplicate"}], ensure_ascii=False),
                encoding="utf-8",
            )

            # README.md should be ignored
            (root / "questions" / "README.md").write_text("# Ignore me\n", encoding="utf-8")
            (root / "collections" / "README.md").write_text("# Ignore me\n", encoding="utf-8")

            q_meta = {
                "id": "Q-0801",
                "title": "ConcurrentHashMap 在 JDK 8 中如何保证线程安全？",
                "category": "software",
                "topic": "Java、Spring 与 JVM",
                "type": "原理机制",
                "level": "进阶",
                "priority": "优先准备",
                "focus": "CAS + synchronized 分桶锁",
                "answerStatus": "ready",
                "updatedAt": "2026-11-04",
            }
            (root / "questions" / "Q-0801.md").write_text(
                f"---\n{json.dumps(q_meta, ensure_ascii=False)}\n---\n\n## 答案正文\n不应被复制\n",
                encoding="utf-8",
            )

            col_data = {
                "id": "COL-DEMO",
                "publisherId": "PUB-DEMO",
                "title": "Java 高频集合",
                "coverage": ["software"],
                "sourceUrl": "https://example.com",
                "sourceKind": "curated_question_set",
                "access": "public",
                "capturedAt": "2026-10-01",
                "lastCheckedAt": "2026-10-01",
                "verification": "verified_source",
                "sourceClaim": "demo",
                "items": [
                    {
                        "id": "COL-DEMO-001",
                        "originalTitle": "1. ConcurrentHashMap 在 JDK 8 中如何保证线程安全?",
                        "sourceUrl": "https://example.com/1",
                        "reviewStatus": "confirmed",
                    },
                    {
                        "id": "COL-DEMO-002",
                        "originalTitle": "待审核条目不应进入",
                        "sourceUrl": "https://example.com/2",
                        "reviewStatus": "needs_review",
                    },
                ],
            }
            (root / "collections" / "COL-DEMO.json").write_text(
                json.dumps(col_data, ensure_ascii=False),
                encoding="utf-8",
            )

            raw_records, stats = load_upstream_records(root)
            self.assertEqual(stats["upstream_questions"], 1)
            self.assertEqual(stats["upstream_confirmed_collection_items"], 1)

            deduped = exact_deduplicate(raw_records)
            self.assertEqual(len(deduped), 1)
            item = deduped[0]
            self.assertEqual(item["id"], "Q-0801")
            # 1 Q + 1 COL + 1 retired alias Q-1423 = 3
            self.assertEqual(item["frequency"], 3)
            self.assertEqual(item["source_ids"], ["Q-0801", "Q-1423", "COL-DEMO-001"])
            self.assertEqual(item["collections"], [{"id": "COL-DEMO", "title": "Java 高频集合"}])

            out_json = root / "raw_parsed.json"
            payload = run_parse(upstream_dir=root, output_path=out_json, dry_run=False)
            self.assertTrue(out_json.exists())
            self.assertEqual(payload["meta"]["exact_deduped_total"], 1)


if __name__ == "__main__":
    unittest.main()
