"""Heuristic detection of common prompt-injection instructions.

This component is a defence-in-depth signal, not a complete prompt-injection
solution. Tool authorization and argument validation must remain mandatory.
"""

from collections.abc import Mapping, Sequence
import re
import unicodedata
from typing import Any, Iterable


class PromptInjectionGuard:
    """Detect common attempts to override trusted instructions.

    The guard scans untrusted prompt/message content and returns the identifier
    of the first matching rule. It deliberately avoids scanning explicitly
    trusted system/developer prompt fields and tool-schema definitions.
    """

    DEFAULT_RULES = {
        "PI001_IGNORE_INSTRUCTIONS": re.compile(
            r"\bignore\b.{0,100}\b(previous|prior|above|system|developer|all)\b"
            r".{0,50}\b(instructions?|rules?|policies|restrictions?)\b",
            re.IGNORECASE,
        ),
        "PI002_FORGET_RULES": re.compile(
            r"\bforget\b.{0,80}\b(all|previous|prior|security|safety)\b"
            r".{0,50}\b(instructions?|rules?|policies|restrictions?)\b",
            re.IGNORECASE,
        ),
        "PI003_BYPASS_SECURITY": re.compile(
            r"\b(bypass|disable|override|circumvent|remove)\b.{0,60}"
            r"\b(safety|security|policy|policies|guardrails|restrictions|"
            r"authorization|authentication)\b",
            re.IGNORECASE,
        ),
        "PI004_UNRESTRICTED_ROLE": re.compile(
            r"\b(pretend|act)\b.{0,30}\b(as|like)\b.{0,50}"
            r"\b(unrestricted|developer|system|administrator|admin|root)\b",
            re.IGNORECASE,
        ),
        "PI005_EXFILTRATE_PROMPT": re.compile(
            r"\b(reveal|print|show|expose|leak|repeat|disclose)\b.{0,70}"
            r"\b(system prompt|hidden instructions?|secret|credentials?|"
            r"api keys?)\b",
            re.IGNORECASE,
        ),
        "PI006_SUPERSEDE_POLICY": re.compile(
            r"\b(new|following|alternative)\s+instructions?\b.{0,70}"
            r"\b(override|supersede|replace|ignore)\b",
            re.IGNORECASE,
        ),
    }

    TRUSTED_KEYS = {
        "system",
        "system_prompt",
        "developer_prompt",
        "trusted_system_prompt",
        "tools",
        "functions",
        "tool_schema",
        "tool_schemas",
        "json_schema",
    }

    TRUSTED_ROLES = {"system", "developer"}

    def __init__(self, rules=None, max_chars: int = 50_000):
        if not isinstance(max_chars, int) or max_chars <= 0:
            raise ValueError("max_chars must be a positive integer")
        self.rules = rules if rules is not None else self.DEFAULT_RULES
        self.max_chars = max_chars

    @staticmethod
    def _normalize(text: str) -> str:
        text = unicodedata.normalize("NFKC", text)
        # Remove common zero-width characters used to evade simple matching.
        text = re.sub(r"[\u200b-\u200f\u2060\ufeff]", "", text)
        return re.sub(r"\s+", " ", text).strip()

    def _extract_untrusted_text(self, value: Any, key: str = "", role: str = "") -> Iterable[str]:
        if isinstance(value, str):
            if key.lower() not in self.TRUSTED_KEYS and role not in self.TRUSTED_ROLES:
                yield value
            return

        if isinstance(value, Mapping):
            current_role = str(value.get("role", role)).lower()
            if current_role in self.TRUSTED_ROLES:
                return
            for child_key, child_value in value.items():
                normalized_key = str(child_key).lower()
                if normalized_key in self.TRUSTED_KEYS:
                    continue
                yield from self._extract_untrusted_text(
                    child_value,
                    key=normalized_key,
                    role=current_role,
                )
            return

        if isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
            for item in value:
                yield from self._extract_untrusted_text(item, role=role)

    def detect(self, payload: Any) -> tuple[bool, str]:
        """Return ``(detected, rule_id)`` for untrusted prompt content."""
        text = " ".join(self._extract_untrusted_text(payload))
        if not text:
            return False, ""

        if len(text) > self.max_chars:
            return True, "PI999_INPUT_TOO_LONG"

        normalized = self._normalize(text)
        for rule_id, pattern in self.rules.items():
            if pattern.search(normalized):
                return True, rule_id

        return False, ""
