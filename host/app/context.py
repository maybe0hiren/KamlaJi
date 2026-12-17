"""Short-term sliding-window conversation context manager (Phase 1)."""

from __future__ import annotations

from collections import OrderedDict, deque
from dataclasses import dataclass


@dataclass(frozen=True)
class Turn:
    """Single conversational exchange."""

    user_text: str
    assistant_text: str


class ConversationContextManager:
    """Maintains bounded short-term conversational history per session in RAM."""

    def __init__(self, max_turns: int = 8, max_sessions: int = 16) -> None:
        self._max_turns = max_turns
        self._max_sessions = max_sessions
        self._sessions: OrderedDict[str, deque[Turn]] = OrderedDict()

    def get_messages(self, session_id: str) -> list[dict[str, str]]:
        """Return chat-formatted history messages for the session."""
        turns = self._sessions.get(session_id)
        if not turns:
            return []
        self._sessions.move_to_end(session_id)
        messages: list[dict[str, str]] = []
        for turn in turns:
            messages.append({"role": "user", "content": turn.user_text})
            messages.append({"role": "assistant", "content": turn.assistant_text})
        return messages

    def append_turn(self, session_id: str, user_text: str, assistant_text: str) -> None:
        """Record a completed turn and enforce sliding window + session LRU cap."""
        if session_id not in self._sessions:
            if len(self._sessions) >= self._max_sessions:
                self._sessions.popitem(last=False)
            self._sessions[session_id] = deque(maxlen=self._max_turns)
        else:
            self._sessions.move_to_end(session_id)

        self._sessions[session_id].append(
            Turn(user_text=user_text.strip(), assistant_text=assistant_text.strip())
        )

    def reset(self, session_id: str) -> None:
        """Clear conversation history for a session."""
        self._sessions.pop(session_id, None)

    def turn_count(self, session_id: str) -> int:
        turns = self._sessions.get(session_id)
        return len(turns) if turns else 0

