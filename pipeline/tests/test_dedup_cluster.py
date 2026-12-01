import tempfile
import unittest
from pathlib import Path

from pipeline.common import JsonlCache
from pipeline.dedup_cluster import _compute_tfidf_vectors, cluster_items


class TestDedupCluster(unittest.TestCase):
    def test_tfidf_clustering_merges_near_duplicates_and_keeps_distinct(self) -> None:
        items = [
            {
                "id": "Q-0359",
                "title": "Function Calling 的完整流程是什么？",
                "source_type": "question",
                "category": "agent",
                "category_title": "Agent 原理与系统",
                "categories": ["agent"],
                "topic": "工具调用与 Function Calling",
                "topics": ["工具调用与 Function Calling"],
                "question_type": "原理机制",
                "level": "进阶",
                "upstream_priority": "优先准备",
                "focus": "工具定义、调用参数、执行回填",
                "keywords": [],
                "frequency": 2,
                "source_ids": ["Q-0359"],
                "variants": [],
                "collections": [],
                "source_refs": [],
                "updated_at": "2026-11-04",
            },
            {
                "id": "COL-JAVAGUIDE-LLM-020",
                "title": "Function Calling 的完整链路是什么",
                "source_type": "collection_item",
                "category": "llm",
                "category_title": "模型基础与推理",
                "categories": ["llm"],
                "topic": "JavaGuide · LLM",
                "topics": ["JavaGuide · LLM"],
                "question_type": "",
                "level": "",
                "upstream_priority": "",
                "focus": "",
                "keywords": [],
                "frequency": 1,
                "source_ids": ["COL-JAVAGUIDE-LLM-020"],
                "variants": [],
                "collections": [{"id": "COL-JAVAGUIDE-LLM", "title": "JavaGuide · LLM"}],
                "source_refs": [],
                "updated_at": "2026-10-17",
            },
            {
                "id": "Q-0028",
                "title": "Redis 的内存淘汰策略有哪些，什么时候触发？",
                "source_type": "question",
                "category": "software",
                "category_title": "软件工程基础",
                "categories": ["software"],
                "topic": "Redis 与缓存",
                "topics": ["Redis 与缓存"],
                "question_type": "原理机制",
                "level": "进阶",
                "upstream_priority": "按岗位选读",
                "focus": "LRU/LFU/TTL",
                "keywords": [],
                "frequency": 1,
                "source_ids": ["Q-0028"],
                "variants": [],
                "collections": [],
                "source_refs": [],
                "updated_at": "2026-11-04",
            },
        ]

        vecs = _compute_tfidf_vectors([x["title"] for x in items], ngram_range=(2, 4))
        clustered = cluster_items(items, vecs, threshold=0.68)

        self.assertEqual(len(clustered), 2)
        fc_cluster = next(c for c in clustered if c["id"] == "Q-0359")
        self.assertEqual(fc_cluster["frequency"], 3)
        self.assertEqual(fc_cluster["cluster_size"], 2)
        self.assertIn("Function Calling 的完整链路是什么", fc_cluster["variants"])
        self.assertEqual(fc_cluster["source_ids"], ["Q-0359", "COL-JAVAGUIDE-LLM-020"])

    def test_jsonl_cache_resume_and_corrupt_line_tolerance(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cache_path = Path(tmp) / "test.jsonl"
            cache = JsonlCache(cache_path, key_field="key")
            cache.put("k1", {"value": 42})
            # Simulate interrupted partial line at EOF
            with cache_path.open("a", encoding="utf-8") as fh:
                fh.write('{"key": "k2", "broken": \n')

            reloaded = JsonlCache(cache_path, key_field="key")
            self.assertIn("k1", reloaded)
            self.assertNotIn("k2", reloaded)
            self.assertEqual(reloaded.get("k1")["value"], 42)


if __name__ == "__main__":
    unittest.main()
