"""Shared utilities for the interview-playbook data pipeline.

Provides configuration loading, text normalization, JSONL breakpoint cache,
and OpenAI-compatible API clients with retry/backoff and zero-key fallback helpers.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests
import yaml
from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parent.parent
UPSTREAM_DIR = REPO_ROOT / "upstream" / "mianstack"
DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent / "config" / "profile.yaml"
INDEX_DIR = REPO_ROOT / "index"
CACHE_DIR = INDEX_DIR / "cache"
KNOWLEDGE_BASE_DIR = REPO_ROOT / "knowledge-base"

VALID_TRACKS = (
    "01-java-jvm-concurrency",
    "02-distributed-middleware",
    "03-ai-gateway-governance",
    "04-agent-rag-architecture",
    "05-coding-system-design",
    "06-cloud-native-devops",
    "07-fullstack-engineering",
    "skip",
)

VALID_PRIORITIES = ("P0", "P1", "P2", "SKIP")
VALID_SENIORITIES = ("junior", "senior", "architect")

UPSTREAM_PRIORITY_RANK = {
    "优先准备": 4,
    "进阶补充": 3,
    "按岗位选读": 2,
    "面试前按需选择": 1,
}

_LEADING_NOISE_RE = re.compile(
    r"^\s*(?:"
    r"(?:Q|q)\d+[:：.\s]+|"
    r"\d{1,3}[\.、\)）]\s*|"
    r"[\(（]\d{1,3}[\)）]\s*|"
    r"【[^】]{1,20}】\s*|"
    r"\[[^\]]{1,20}\]\s*|"
    r"[-*•]\s+"
    r")+"
)
_TRAILING_NOISE_RE = re.compile(r"\s+")
_PUNCT_STRIP_RE = re.compile(r"[^\w\u4e00-\u9fff]+")
_CONVERSATIONAL_PREFIX_RE = re.compile(
    r"^(?:请问一下|请问|请说说|说说|请讲一下|讲一下|讲讲|谈谈|聊一聊|聊聊|介绍一下|简述一下|简述|解释一下|解释|你理解的|什么是|如何理解|怎样理解|怎么理解)\s*"
)
_CONVERSATIONAL_SUFFIX_RE = re.compile(
    r"(?:有哪些|有什么区别|有什么作用|是怎么回事|是什么|怎么实现|如何实现|怎么解决|如何解决|怎么处理|如何处理|怎么办|呢|吗)+$"
)


@dataclass(frozen=True)
class ApiSettings:
    """OpenAI-compatible LLM and Embedding endpoint settings loaded from environment."""

    llm_base_url: str
    llm_api_key: str
    llm_model: str
    embedding_base_url: str
    embedding_api_key: str
    embedding_model: str
    llm_concurrency: int
    llm_timeout_seconds: int
    embedding_batch_size: int


def load_env_and_settings(env_path: Path | None = None) -> ApiSettings:
    """Load `.env` (if present) and return normalized API settings."""
    dotenv_target = env_path or (REPO_ROOT / ".env")
    if dotenv_target.exists():
        load_dotenv(dotenv_target, override=False)

    return ApiSettings(
        llm_base_url=os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
        llm_api_key=os.getenv("LLM_API_KEY", "").strip(),
        llm_model=os.getenv("LLM_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini",
        embedding_base_url=os.getenv("EMBEDDING_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
        embedding_api_key=os.getenv("EMBEDDING_API_KEY", "").strip(),
        embedding_model=os.getenv("EMBEDDING_MODEL", "text-embedding-3-small").strip()
        or "text-embedding-3-small",
        llm_concurrency=max(1, int(os.getenv("LLM_CONCURRENCY", "4") or "4")),
        llm_timeout_seconds=max(5, int(os.getenv("LLM_TIMEOUT_SECONDS", "60") or "60")),
        embedding_batch_size=max(1, int(os.getenv("EMBEDDING_BATCH_SIZE", "64") or "64")),
    )


def load_profile(config_path: Path | None = None) -> dict[str, Any]:
    """Load `pipeline/config/profile.yaml`."""
    path = config_path or DEFAULT_CONFIG_PATH
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid profile config in {path}")
    return data


def clean_display_title(raw: str) -> str:
    """Normalize NFKC width, strip numbering/bullet prefixes, and collapse whitespace."""
    if not raw:
        return ""
    text = unicodedata.normalize("NFKC", raw).strip()
    text = _LEADING_NOISE_RE.sub("", text).strip()
    text = _TRAILING_NOISE_RE.sub(" ", text)
    return text.strip()


def _preserve_special_tokens(text: str) -> str:
    """Replace technical symbols that would otherwise be stripped as punctuation."""
    text = re.sub(r"c\+\+", "cpp", text, flags=re.IGNORECASE)
    text = re.sub(r"c#", "csharp", text, flags=re.IGNORECASE)
    text = re.sub(r"b\+", "bplus", text, flags=re.IGNORECASE)
    text = re.sub(r"\.net", "dotnet", text, flags=re.IGNORECASE)
    return text


def normalize_for_exact_dedup(raw: str) -> str:
    """Produce canonical literal key: removes numbering, punctuation, case, and whitespace."""
    cleaned = clean_display_title(raw).lower()
    cleaned = _preserve_special_tokens(cleaned)
    return _PUNCT_STRIP_RE.sub("", cleaned)


def normalize_for_similarity(raw: str) -> str:
    """Produce normalized phrasing for local lexical/n-gram similarity comparison."""
    cleaned = clean_display_title(raw).lower()
    cleaned = _preserve_special_tokens(cleaned)
    cleaned = re.sub(r"[^\w\u4e00-\u9fff]+", " ", cleaned).strip()
    cleaned = _CONVERSATIONAL_PREFIX_RE.sub("", cleaned).strip()
    cleaned = _CONVERSATIONAL_SUFFIX_RE.sub("", cleaned).strip()
    return re.sub(r"\s+", " ", cleaned) or clean_display_title(raw).lower()


def read_json(path: Path) -> Any:
    """Read UTF-8 JSON file."""
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def write_json(path: Path, payload: Any) -> None:
    """Write UTF-8 JSON file with pretty formatting, creating parent dirs if needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


class JsonlCache:
    """Thread-safe JSONL append cache supporting breakpoint resume across runs."""

    def __init__(self, path: Path, key_field: str = "key") -> None:
        self.path = path
        self.key_field = key_field
        self._lock = threading.Lock()
        self._data: dict[str, dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        with self.path.open("r", encoding="utf-8") as fh:
            for line in fh:
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    record = json.loads(stripped)
                except json.JSONDecodeError:
                    # Tolerate partially flushed trailing lines from interrupted runs
                    continue
                if isinstance(record, dict) and self.key_field in record:
                    self._data[str(record[self.key_field])] = record

    def get(self, key: str) -> dict[str, Any] | None:
        with self._lock:
            return self._data.get(key)

    def __contains__(self, key: str) -> bool:
        with self._lock:
            return key in self._data

    def __len__(self) -> int:
        with self._lock:
            return len(self._data)

    def put(self, key: str, payload: dict[str, Any]) -> None:
        record = dict(payload)
        record[self.key_field] = key
        line = json.dumps(record, ensure_ascii=False)
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
                fh.flush()
            self._data[key] = record


def extract_json_object(raw_text: str) -> Any:
    """Extract JSON object or array from raw LLM text, stripping optional markdown fences."""
    text = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text, flags=re.IGNORECASE)
    if fence_match:
        text = fence_match.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        first_brace = min(
            (idx for idx in (text.find("{"), text.find("[")) if idx != -1),
            default=-1,
        )
        if first_brace != -1:
            last_brace = max(text.rfind("}"), text.rfind("]"))
            if last_brace > first_brace:
                return json.loads(text[first_brace : last_brace + 1])
        raise


class OpenAICompatClient:
    """Minimal HTTP client for OpenAI-compatible Embeddings and Chat Completions APIs."""

    def __init__(self, settings: ApiSettings) -> None:
        self.settings = settings
        self.session = requests.Session()

    def _post_with_retry(
        self,
        url: str,
        api_key: str,
        payload: dict[str, Any],
        max_retries: int = 3,
    ) -> dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        last_error: Exception | None = None
        for attempt in range(max_retries):
            try:
                resp = self.session.post(
                    url,
                    headers=headers,
                    json=payload,
                    timeout=self.settings.llm_timeout_seconds,
                )
                if resp.status_code in (429, 500, 502, 503, 504):
                    raise requests.HTTPError(
                        f"Transient HTTP {resp.status_code}: {resp.text[:200]}", response=resp
                    )
                resp.raise_for_status()
                return resp.json()
            except Exception as exc:
                last_error = exc
                if attempt < max_retries - 1:
                    time.sleep(1.5 * (2**attempt))
        raise RuntimeError(f"API request failed after {max_retries} attempts: {last_error}")

    def create_embeddings(self, texts: list[str]) -> list[list[float]]:
        """Call `${EMBEDDING_BASE_URL}/embeddings` for a batch of strings."""
        if not self.settings.embedding_api_key:
            raise RuntimeError("EMBEDDING_API_KEY is not configured")
        url = f"{self.settings.embedding_base_url}/embeddings"
        data = self._post_with_retry(
            url,
            self.settings.embedding_api_key,
            {
                "model": self.settings.embedding_model,
                "input": texts,
            },
        )
        items = sorted(data["data"], key=lambda item: item["index"])
        return [item["embedding"] for item in items]

    def chat_completion(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.1,
        json_mode: bool = False,
    ) -> str:
        """Call `${LLM_BASE_URL}/chat/completions` and return assistant message content."""
        if not self.settings.llm_api_key:
            raise RuntimeError("LLM_API_KEY is not configured")
        url = f"{self.settings.llm_base_url}/chat/completions"
        payload: dict[str, Any] = {
            "model": self.settings.llm_model,
            "messages": messages,
            "temperature": temperature,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        data = self._post_with_retry(url, self.settings.llm_api_key, payload)
        return data["choices"][0]["message"]["content"]
