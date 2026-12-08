"""Free Google Translate transport used for one-time curriculum translation.

The site's authored UI is translated with gettext. This module covers the
database-backed curriculum (courses, lessons, quizzes, tasks, games, FAQs,
ranks and achievements) that cannot be translated by template tags alone.

Google's public `translate_a/single` endpoint is used only by the
`translate_content` management command. It is deliberately not called during
normal page rendering; the command stores the result in `TranslationEntry`.
"""
from __future__ import annotations

import html
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from django.conf import settings

logger = logging.getLogger("apps.translations.machine")

FREE_ENDPOINT = "https://translate.googleapis.com/translate_a/single"
MAX_BATCH_CHARS = 3000
MAX_SEGMENT_CHARS = 3500
MAX_WORKERS = 4

_FENCED_CODE = re.compile(r"```.*?```", re.S)
_INLINE_CODE = re.compile(r"`[^`\n]+`")
_SEPARATOR = re.compile(r"\[\[\[S(\d+)\]\]\]")


class TranslationUnavailable(RuntimeError):
    pass


def _protect(text: str) -> tuple[str, list[str]]:
    """Keep code and inline code out of the translation engine."""
    tokens: list[str] = []

    def replace(_match):
        tokens.append(_match.group(0))
        return f"[[[C{len(tokens) - 1}]]]"

    protected = _FENCED_CODE.sub(replace, text)
    protected = _INLINE_CODE.sub(replace, protected)
    return protected, tokens


def _restore(text: str, tokens: list[str]) -> str:
    def replace(match):
        index = int(match.group(1))
        return tokens[index] if index < len(tokens) else match.group(0)

    return re.sub(r"\[\[\[C(\d+)\]\]\]", replace, text)


def _request(text: str, target: str) -> str:
    api_key = getattr(settings, "GOOGLE_TRANSLATE_API_KEY", "")
    last_error: Exception | None = None
    for attempt in range(1, 4):
        try:
            if api_key:
                response = requests.post(
                    "https://translation.googleapis.com/language/translate/v2",
                    params={"key": api_key},
                    data={"q": text, "source": "uz", "target": target, "format": "text"},
                    timeout=90,
                )
                response.raise_for_status()
                payload = response.json()
                return html.unescape(payload["data"]["translations"][0]["translatedText"])
            response = requests.get(
                FREE_ENDPOINT,
                params={"client": "gtx", "sl": "uz", "tl": target, "dt": "t", "q": text},
                headers={"User-Agent": "Mozilla/5.0 (Virus-Coding translator)"},
                timeout=90,
            )
            response.raise_for_status()
            payload = response.json()
            return html.unescape("".join(part[0] for part in payload[0] if part and part[0]))
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            logger.warning("Translation attempt %s failed: %s", attempt, type(exc).__name__)
            time.sleep(2 * attempt)
    raise TranslationUnavailable(f"Translation provider failed: {type(last_error).__name__}") from last_error


def _split_for_transport(text: str) -> list[str]:
    if len(text) <= MAX_SEGMENT_CHARS:
        return [text]
    chunks: list[str] = []
    current = ""
    for line in text.splitlines(keepends=True):
        if len(current) + len(line) > MAX_SEGMENT_CHARS and current:
            chunks.append(current)
            current = ""
        if len(line) > MAX_SEGMENT_CHARS:
            for start in range(0, len(line), MAX_SEGMENT_CHARS):
                part = line[start : start + MAX_SEGMENT_CHARS]
                if part:
                    chunks.append(part)
            continue
        current += line
    if current:
        chunks.append(current)
    return chunks or [""]


def _translate_one(text: str, target: str) -> str:
    protected, tokens = _protect(text)
    translated_parts = []
    for part in _split_for_transport(protected):
        if not part.strip():
            translated_parts.append(part)
            continue
        translated_parts.append(_request(part, target))
    return _restore("".join(translated_parts), tokens)


def translate_many(texts: list[str], target: str, *, workers: int = MAX_WORKERS) -> list[str]:
    """Translate a list of strings, batching short UI/content strings together."""
    if not texts:
        return []
    protected: list[str] = []
    token_sets: list[list[str]] = []
    for text in texts:
        value, tokens = _protect(text or "")
        protected.append(value)
        token_sets.append(tokens)

    batches: list[list[int]] = []
    current: list[int] = []
    current_size = 0
    for index, value in enumerate(protected):
        if len(value) > MAX_SEGMENT_CHARS:
            if current:
                batches.append(current)
                current = []
                current_size = 0
            batches.append([index])
            continue
        if current and current_size + len(value) + 20 > MAX_BATCH_CHARS:
            batches.append(current)
            current = []
            current_size = 0
        current.append(index)
        current_size += len(value) + 20
    if current:
        batches.append(current)

    results: list[str | None] = [None] * len(texts)

    def translate_batch(indexes: list[int]) -> dict[int, str]:
        if len(indexes) == 1:
            index = indexes[0]
            return {index: _translate_one(texts[index], target) if (texts[index] or "").strip() else texts[index]}
        joined = "\n".join(f"[[[S{i}]]]\n{protected[i]}" for i in indexes)
        translated = _request(joined, target)
        positions = list(_SEPARATOR.finditer(translated))
        if len(positions) != len(indexes):
            # Some providers can drop unusual markers. Fall back to single calls
            # rather than silently mixing translated content.
            return {index: _request(protected[index], target) if protected[index].strip() else protected[index] for index in indexes}
        result: dict[int, str] = {}
        for pos, index in enumerate(indexes):
            start = positions[pos].end()
            end = positions[pos + 1].start() if pos + 1 < len(positions) else len(translated)
            result[index] = translated[start:end].strip("\n")
        return result

    with ThreadPoolExecutor(max_workers=max(1, min(workers, MAX_WORKERS))) as executor:
        for chunk in executor.map(translate_batch, batches):
            for index, value in chunk.items():
                results[index] = value

    return [
        _restore(value if value is not None else texts[index], token_sets[index])
        for index, value in enumerate(results)
    ]


def translate_one(text: str, target: str) -> str:
    return _translate_one(text or "", target)
