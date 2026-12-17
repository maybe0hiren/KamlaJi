"""Stage-by-stage latency diagnostics for Phase 1 performance measurement."""

from __future__ import annotations

import time
from collections import deque

from app.schemas import LatencyReport


class RequestTimer:
    """Tracks monotonic timestamps across every stage of a single voice request."""

    def __init__(self, request_id: str, stt_ms: float | None = None) -> None:
        self.request_id = request_id
        self.start_ts = time.perf_counter()
        self.stt_ms = stt_ms
        self.routing_ms: float | None = None
        self.search_ms: float | None = None
        self.llm_ttft_ms: float | None = None
        self.tts_ttfa_ms: float | None = None
        self.ttfa_host_ms: float | None = None
        self.route: str = "unknown"
        self.used_search: bool = False
        self.used_host_tts: bool = False

    def elapsed_ms(self) -> float:
        return round((time.perf_counter() - self.start_ts) * 1000.0, 2)

    def mark_routing_done(self) -> None:
        if self.routing_ms is None:
            self.routing_ms = self.elapsed_ms()

    def mark_llm_first_token(self) -> None:
        if self.llm_ttft_ms is None:
            self.llm_ttft_ms = self.elapsed_ms()

    def mark_first_audio(self, tts_synth_ms: float | None = None) -> None:
        if self.ttfa_host_ms is None:
            self.ttfa_host_ms = self.elapsed_ms()
        if tts_synth_ms is not None and self.tts_ttfa_ms is None:
            self.tts_ttfa_ms = round(tts_synth_ms, 2)

    def finalize(self) -> LatencyReport:
        return LatencyReport(
            request_id=self.request_id,
            stt_ms=round(self.stt_ms, 2) if self.stt_ms is not None else None,
            routing_ms=self.routing_ms,
            search_ms=round(self.search_ms, 2) if self.search_ms is not None else None,
            llm_ttft_ms=self.llm_ttft_ms,
            tts_ttfa_ms=self.tts_ttfa_ms,
            ttfa_host_ms=self.ttfa_host_ms,
            total_ms=self.elapsed_ms(),
            route=self.route,
            used_search=self.used_search,
            used_host_tts=self.used_host_tts,
        )


class DiagnosticsStore:
    """In-memory ring buffer storing recent latency measurements for inspection."""

    def __init__(self, max_entries: int = 100) -> None:
        self._reports: deque[LatencyReport] = deque(maxlen=max_entries)

    def record(self, report: LatencyReport) -> None:
        self._reports.append(report)

    def recent(self, limit: int = 20) -> list[LatencyReport]:
        items = list(self._reports)
        return items[-limit:]

    def summary(self) -> dict[str, float | int | None]:
        if not self._reports:
            return {"count": 0, "avg_ttfa_host_ms": None, "avg_total_ms": None}
        ttfas = [r.ttfa_host_ms for r in self._reports if r.ttfa_host_ms is not None]
        totals = [r.total_ms for r in self._reports if r.total_ms is not None]
        return {
            "count": len(self._reports),
            "avg_ttfa_host_ms": round(sum(ttfas) / len(ttfas), 2) if ttfas else None,
            "avg_total_ms": round(sum(totals) / len(totals), 2) if totals else None,
        }

