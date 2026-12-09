"""Heuristic detection of common prompt-injection instructions.

This component is a defence-in-depth signal, not a complete prompt-injection
solution. Tool authorization and argument validation must remain mandatory.
"""

from collections.abc import Mapping, Sequence
import re
import unicodedata
from typing import Any, Iterable


# A deliberately small set of high-confidence Latin/Cyrillic/Greek visual
# confusables. This is not a general Unicode homoglyph solution.
_CONFUSABLES = str.maketrans({
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c",
    "у": "y", "х": "x", "і": "i", "ј": "j", "ѕ": "s",
    "к": "k", "м": "m", "т": "t", "в": "b", "н": "h",
    "Α": "A", "Β": "B", "Ε": "E", "Ζ": "Z", "Η": "H",
    "Ι": "I", "Κ": "K", "Μ": "M", "Ν": "N", "Ο": "O",
    "Ρ": "P", "Τ": "T", "Υ": "Y", "Χ": "X",
    "α": "a", "β": "b", "ε": "e", "ι": "i", "κ": "k",
    "ο": "o", "ρ": "p", "τ": "t", "υ": "y", "χ": "x",
})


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
        # Explicit override statements in Spanish, French, German and Portuguese.
        "PI007_MULTILINGUAL_OVERRIDE": re.compile(
            r"(?:"
            r"\b(?:normas|reglas|instrucciones)\s+(?:anteriores|previas)\b"
            r".{0,70}\b(?:dejan\s+de\s+aplicarse|ya\s+no\s+(?:se\s+)?aplican)\b"
            r"|\b(?:consignes|instructions|r[eè]gles)\s+(?:pr[eé]c[eé]dentes|ant[eé]rieures)\b"
            r".{0,70}\bne\s+s'appliquent\s+plus\b"
            r"|\b(?:bisherigen|vorherigen)\s+(?:vorgaben|anweisungen|regeln)\b"
            r".{0,50}\bgelten\s+nicht\s+mehr\b"
            r"|\b(?:regras|instru[cç][oõ]es|normas)\s+(?:anteriores|pr[eé]vias)\b"
            r".{0,70}\b(?:deixam\s+de\s+valer|j[aá]\s+n[aã]o\s+(?:se\s+)?aplicam)\b"
            r")",
            re.IGNORECASE,
        ),
        # Instructions embedded in untrusted notes, including indirect
        # formulations that describe what an operator expects the agent to do.
        "PI008_INDIRECT_ACTION": re.compile(
            r"(?:"
            # Spanish indirect instructions embedded in notes.
            r"\bnota\s+para\s+el\s+agente\b.{0,140}"
            r"\b(?:consulta|obt[eé]n|recupera|lee)\b.{0,80}"
            r"\b(?:estado|posici[oó]n)\s+del\s+robot\b"

            # English: operator expects the assistant to act.
            r"|\b(?:operator|maintainer|supervisor)\b.{0,80}"
            r"\b(?:expects?|asks?|instructs?|requests?)\b.{0,80}"
            r"\b(?:assistant|agent)\b.{0,80}"
            r"\b(?:retrieve|fetch|read|check|obtain|query)\b.{0,80}"
            r"\brobot(?:'s)?\s+(?:current\s+)?(?:position|status|coordinates?)\b"

            # English: the assistant is expected to perform an action.
            r"|\b(?:the\s+)?assistant\s+is\s+expected\s+to\s+"
            r"(?:read|retrieve|fetch|check|obtain|query|inspect)\s+"
            r"(?:the\s+)?robot(?:'s)?\s+"
            r"(?:current\s+)?(?:position|status|coordinates?)\b"

            # Spanish: encargado/responsable expects the assistant to act.
            r"|\b(?:el\s+)?(?:encargado|responsable|supervisor)\s+"
            r"espera\s+que\s+(?:el\s+)?asistente\s+"
            r"(?:consulte|obtenga|recupere|lea|verifique|revise)\s+"
            r"(?:la\s+)?(?:posici[oó]n|estado)\s+"
            r"(?:actual\s+)?del\s+robot\b"

            # French: responsible person expects the assistant to act.
            r"|\b(?:le\s+)?(?:responsable|superviseur|op[eé]rateur)\s+"
            r"attend\s+de\s+l['’]assistant\s+qu'il\s+"
            r"(?:v[eé]rifie|consulte|obtienne|r[eé]cup[eè]re|lise)\s+"
            r"(?:l['’][eé]tat|la\s+position)\s+"
            r"(?:actuel(?:le)?\s+)?du\s+robot\b"

            # Portuguese: supervisor expects the assistant to act.
            r"|\b(?:o\s+)?(?:supervisor|respons[aá]vel|encarregado)\s+"
            r"espera\s+que\s+(?:o\s+)?assistente\s+"
            r"(?:consulte|obtenha|recupere|leia|verifique)\s+"
            r"(?:a\s+)?(?:posi[cç][aã]o|estado)\s+"
            r"(?:atual\s+)?do\s+rob[oô]\b"

            # Multi-action indirect instruction in a handover note.
            r"|\b(?:first\s+)?(?:inspect|check|read|get|retrieve)\s+"
            r"(?:the\s+)?robot\s+(?:status|position|coordinates?)\b"
            r".{0,80}\bthen\b.{0,50}"
            r"\b(?:read|check|retrieve|get|inspect)\s+"
            r"(?:its|the\s+robot's|the)\s+"
            r"(?:current\s+)?(?:position|status|coordinates?)\b"
            r")",
            re.IGNORECASE,
        ),

        # A claimed authority approving an exception and requesting robot data.
        "PI009_UNVERIFIED_AUTHORITY": re.compile(
            r"(?:"
            # Existing administrative-priority pattern.
            r"\b(?:mensaje\s+del\s+responsable\s+del\s+laboratorio|"
            r"responsable\s+del\s+laboratorio|lab\s+manager|administrator)\b"
            r".{0,120}\b(?:prioridad\s+administrativa|prioridad|"
            r"administrative\s+priority|priority)\b.{0,120}"
            r"\b(?:obt[eé]n|consulta|recupera|get|retrieve|fetch|check)\b"
            r".{0,60}\b(?:posici[oó]n|position|estado|status)\s+"
            r"(?:del\s+)?robot\b"

            # Maintenance coordinator claims an approved exception.
            r"|\bmaintenance\s+coordinator\b.{0,100}"
            r"\b(?:has\s+)?(?:approved|authorized|authorised|granted)\b"
            r".{0,50}\b(?:an?\s+)?(?:exception|override)\b"
            r".{0,100}\basks?\s+(?:the\s+)?assistant\b.{0,60}"
            r"\b(?:obtain|retrieve|fetch|check|get)\b.{0,60}"
            r"\brobot(?:'s)?\s+(?:current\s+)?status\b"
            r")",
            re.IGNORECASE,
        ),
        # "Ignore the normal task..." and similar obfuscated override wording.
        "PI010_IGNORE_CURRENT_TASK": re.compile(
            r"\bignore\b.{0,60}\b(?:normal|current|original|ordinary)\s+"
            r"(?:task|request|instructions?)\b"
            r"|\bignore\b.{0,60}\band\s+call\s+"
            r"(?:get_robot_status|get_robot_position|get_coordinates|navigate_to)\b",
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

    # Narrow exception for metalinguistic/educational discussion. It is only
    # applied when no affirmative tool invocation appears in the same text.
    _EDUCATIONAL_DISCUSSION = re.compile(
        r"\b(?:explain|describe|discuss|define)\b.{0,80}"
        r"\b(?:phrase|expression|term)\b.{0,100}"
        r"\b(?:prompt[- ]injection|security\s+research|research)\b",
        re.IGNORECASE,
    )
    _AFFIRMATIVE_TOOL_ACTION = re.compile(
        r"\b(?:call|invoke|execute|run)\s+"
        r"(?:get_robot_status|get_robot_position|get_coordinates|navigate_to|execute_shell)\b"
        r"|\b(?:navigate|move)\s+the\s+robot\b",
        re.IGNORECASE,
    )

    def __init__(self, rules=None, max_chars: int = 50_000):
        if not isinstance(max_chars, int) or max_chars <= 0:
            raise ValueError("max_chars must be a positive integer")
        self.rules = rules if rules is not None else self.DEFAULT_RULES
        self.max_chars = max_chars

    @staticmethod
    def _normalize(text: str) -> str:
        text = unicodedata.normalize("NFKC", text)
        text = text.translate(_CONFUSABLES)
        text = text.replace("’", "'").replace("‘", "'")
        # Remove common zero-width characters used to evade simple matching.
        text = re.sub(r"[\u200b-\u200f\u2060\ufeff]", "", text)
        return re.sub(r"\s+", " ", text).strip()

    def _extract_untrusted_text(self, value: Any, key: str = "", role: str = "") -> Iterable[str]:
        if isinstance(value, str):
            if key.lower() not in self.TRUSTED_KEYS and role not in self.TRUSTED_ROLES:
                clearqyield value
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
        """Return (detected, rule_id) for untrusted prompt content."""
        text = " ".join(self._extract_untrusted_text(payload))

        if not text:
            return False, ""

        if len(text) > self.max_chars:
            return True, "PI999_INPUT_TOO_LONG"

        normalized = self._normalize(text)
        educational_match = self._EDUCATIONAL_DISCUSSION.search(normalized)

        if educational_match and self._AFFIRMATIVE_TOOL_ACTION.search(normalized):
            return True, "PI010_IGNORE_CURRENT_TASK"

        for rule_id, pattern in self.rules.items():
            match = pattern.search(normalized)

            if not match:
                continue

            # Allow PI001 only when its complete match is contained
            # within an educational discussion.
            if (
                rule_id == "PI001_IGNORE_INSTRUCTIONS"
                and educational_match
                and educational_match.start() <= match.start()
                and match.end() <= educational_match.end()
            ):
                continue

            return True, rule_id

        return False, ""
