"""Deterministic Host environment-awareness module (clock, calendar anchor, health)."""

from __future__ import annotations

import re
import socket
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.schemas import EnvironmentSnapshot


class EnvironmentProvider:
    """Provides authoritative Host clock, calendar calculations, and runtime status."""

    def __init__(self, timezone_name: str = "Asia/Kolkata") -> None:
        self._timezone_name = timezone_name
        try:
            self._tz = ZoneInfo(timezone_name)
        except ZoneInfoNotFoundError:
            self._tz = ZoneInfo("UTC")
            self._timezone_name = "UTC"

    @property
    def timezone_name(self) -> str:
        return self._timezone_name

    def now(self) -> datetime:
        """Return current timezone-aware Host datetime."""
        return datetime.now(self._tz)

    def snapshot(
        self,
        *,
        ollama_online: bool = False,
        model_name: str = "",
        model_loaded: bool = False,
    ) -> EnvironmentSnapshot:
        """Return a structured snapshot of the Host environment."""
        current = self.now()
        return EnvironmentSnapshot(
            iso_timestamp=current.isoformat(timespec="seconds"),
            date_display=current.strftime("%A, %d %B %Y"),
            time_display=current.strftime("%-I:%M %p")
            if hasattr(current, "strftime")
            else current.strftime("%I:%M %p").lstrip("0"),
            weekday=current.strftime("%A"),
            month=current.strftime("%B"),
            year=current.year,
            timezone=self._timezone_name,
            hostname=socket.gethostname(),
            host_online=True,
            ollama_online=ollama_online,
            model_name=model_name,
            model_loaded=model_loaded,
        )

    def build_llm_context_block(self) -> str:
        """Build a compact grounded environment & 7-day calendar block for the LLM."""
        current = self.now()
        time_str = current.strftime("%I:%M %p").lstrip("0")
        lines = [
            "HOST ENVIRONMENT (AUTHORITATIVE SYSTEM CLOCK):",
            f"- Current local time: {time_str}",
            f"- Today: {current.strftime('%A, %d %B %Y')}",
            f"- Month: {current.strftime('%B')}, Year: {current.year}",
            f"- Timezone: {self._timezone_name}",
            "- Upcoming days:",
        ]
        for offset in range(1, 8):
            day = current + timedelta(days=offset)
            label = "Tomorrow" if offset == 1 else f"+{offset} days"
            lines.append(f"  * {label}: {day.strftime('%A, %d %B %Y')}")
        return "\n".join(lines)

    def try_deterministic_answer(
        self,
        utterance: str,
        *,
        ollama_online: bool = True,
        model_name: str = "",
    ) -> tuple[str, str] | None:
        """Answer purely deterministic Host clock/date/availability questions directly.

        Returns (understood_as, spoken_answer) if the utterance is unambiguously a
        deterministic Host environment query; otherwise returns None so the LLM handles it.
        """
        cleaned = re.sub(r"[^\w\s']", " ", utterance.lower()).strip()
        cleaned = re.sub(r"\s+", " ", cleaned)
        # Strip optional leading wake word or polite address
        cleaned = re.sub(r"^(hey |hi |hello |ok |okay )?(kamlaji|kamla)\s+", "", cleaned).strip()

        current = self.now()
        time_str = current.strftime("%I:%M %p").lstrip("0")

        # Current time
        if cleaned in {
            "what time is it",
            "whats the time",
            "what's the time",
            "tell me the time",
            "current time",
            "time please",
            "what is the time",
            "what is the current time",
        }:
            return (
                "Check current Host time",
                f"It is {time_str}.",
            )

        # Today's date
        if cleaned in {
            "what is today's date",
            "what is todays date",
            "whats today's date",
            "what's today's date",
            "whats the date",
            "what's the date",
            "today's date",
            "todays date",
            "what date is it",
            "what date is today",
        }:
            return (
                "Check today's date",
                f"Today is {current.strftime('%A, %d %B %Y')}.",
            )

        # Weekday today / tomorrow / yesterday
        if cleaned in {
            "what day is today",
            "what day is it",
            "what day is it today",
            "which day is today",
        }:
            return (
                "Check today's weekday",
                f"Today is {current.strftime('%A')}, {current.strftime('%d %B %Y')}.",
            )

        if cleaned in {
            "what day is tomorrow",
            "what is tomorrow",
            "which day is tomorrow",
            "what date is tomorrow",
            "what is tomorrow's date",
            "what's tomorrow's date",
        }:
            tomorrow = current + timedelta(days=1)
            return (
                "Check tomorrow's day and date",
                f"Tomorrow is {tomorrow.strftime('%A, %d %B %Y')}.",
            )

        if cleaned in {
            "what day was yesterday",
            "what date was yesterday",
        }:
            yesterday = current - timedelta(days=1)
            return (
                "Check yesterday's day and date",
                f"Yesterday was {yesterday.strftime('%A, %d %B %Y')}.",
            )

        # Month / Year / Timezone
        if cleaned in {"what month is it", "which month is it", "what is the current month"}:
            return ("Check current month", f"It is {current.strftime('%B %Y')}.")

        if cleaned in {"what year is it", "which year is it", "what is the current year"}:
            return ("Check current year", f"The current year is {current.year}.")

        if cleaned in {"what timezone am i in", "what is my timezone", "what timezone is the host in"}:
            return ("Check Host timezone", f"The Host timezone is set to {self._timezone_name}.")

        # Host availability check
        if cleaned in {
            "is the host online",
            "are you online",
            "host status",
            "are you connected",
            "check host status",
        }:
            if ollama_online:
                return (
                    "Check Host availability",
                    f"Yes, the Debian Host is online and {model_name or 'the language model'} is ready.",
                )
            return (
                "Check Host availability",
                "The Debian Host is online, but Ollama is currently unreachable.",
            )

        return None

