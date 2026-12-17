"""Incremental clause/sentence chunker for low-TTFA streaming TTS."""

from __future__ import annotations

import re

# Sentence-ending punctuation followed by whitespace (avoiding abbreviations like Dr. / 3.5)
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'“‘])")
# Early clause break for the VERY FIRST chunk so speech begins quickly on long sentences
_EARLY_CLAUSE_RE = re.compile(r"(?<=[,;:])\s+")
# Strip markdown formatting that sounds unnatural when spoken aloud
_MARKDOWN_CLEAN_RE = re.compile(r"[*_`#]+")
_URL_RE = re.compile(r"https?://\S+")


def clean_for_speech(text: str) -> str:
    """Remove markdown symbols and raw URLs so TTS sounds natural."""
    cleaned = _URL_RE.sub("", text)
    cleaned = _MARKDOWN_CLEAN_RE.sub("", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


class SpeechChunker:
    """Buffers streamed LLM tokens and emits speakable phrases with minimal delay.

    Strategy:
    - For the very first chunk, flush as soon as a sentence ends OR a clause boundary
      (comma/semicolon/colon) appears after at least `first_chunk_min_chars` characters,
      minimising time-to-first-audio (TTFA).
    - For subsequent chunks, flush on clean sentence boundaries or when the buffer grows
      past `max_chunk_chars` at a word boundary, preventing awkward mid-word breaks.
    """

    def __init__(
        self,
        first_chunk_min_chars: int = 24,
        max_chunk_chars: int = 180,
    ) -> None:
        self._buffer: str = ""
        self._emitted_first: bool = False
        self._first_chunk_min_chars = first_chunk_min_chars
        self._max_chunk_chars = max_chunk_chars

    def push(self, token: str) -> list[str]:
        """Push an incremental token and return 0 or more ready-to-speak chunks."""
        if not token:
            return []
        self._buffer += token
        chunks: list[str] = []

        while True:
            # 1. Check newline boundary (paragraph / list item)
            if "\n" in self._buffer:
                head, tail = self._buffer.split("\n", 1)
                head_clean = clean_for_speech(head)
                self._buffer = tail
                if head_clean:
                    chunks.append(head_clean)
                    self._emitted_first = True
                continue

            # 2. Check clean sentence boundary
            match = _SENTENCE_SPLIT_RE.search(self._buffer)
            if match:
                head = clean_for_speech(self._buffer[: match.start()])
                self._buffer = self._buffer[match.end() :]
                if head:
                    chunks.append(head)
                    self._emitted_first = True
                continue

            # 3. Early clause break ONLY for first chunk to cut TTFA
            if not self._emitted_first and len(self._buffer) >= self._first_chunk_min_chars:
                clause_match = _EARLY_CLAUSE_RE.search(self._buffer)
                if clause_match and clause_match.start() >= self._first_chunk_min_chars // 2:
                    head = clean_for_speech(self._buffer[: clause_match.start()])
                    self._buffer = self._buffer[clause_match.end() :]
                    if head:
                        chunks.append(head)
                        self._emitted_first = True
                    continue

            # 4. Hard cap on very long run-on sentences at word boundary
            if len(self._buffer) >= self._max_chunk_chars:
                split_idx = self._buffer.rfind(" ", 0, self._max_chunk_chars)
                if split_idx > 20:
                    head = clean_for_speech(self._buffer[:split_idx])
                    self._buffer = self._buffer[split_idx + 1 :]
                    if head:
                        chunks.append(head)
                        self._emitted_first = True
                    continue

            break

        return chunks

    def flush(self) -> str | None:
        """Flush any remaining buffered text at stream completion."""
        remaining = clean_for_speech(self._buffer)
        self._buffer = ""
        if remaining:
            self._emitted_first = True
            return remaining
        return None

