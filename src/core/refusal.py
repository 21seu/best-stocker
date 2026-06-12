"""Safety refusal engine.

Checks user input against configurable refusal rules (config/refusal_rules.yaml).
Rejects requests involving:
- Short-term price prediction
- Insider trading / "庄股" recommendations
- Market manipulation
- Guaranteed returns
- Explicit buy/sell orders
- Leverage speculation
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import ClassVar

import yaml


@dataclass
class RefusalRule:
    """A single refusal rule loaded from config."""

    rule_id: str
    description: str
    patterns: list[str]
    response: str
    note: str = ""

    def matches(self, text: str) -> re.Match | None:
        """Check if any pattern matches the input text."""
        for pattern in self.patterns:
            m = re.search(pattern, text, re.IGNORECASE)
            if m:
                return m
        return None


@dataclass
class RefusalResult:
    """Result of a refusal check."""

    allowed: bool
    reason: str = ""
    rule_id: str = ""
    response: str = ""


@dataclass
class RefusalEngine:
    """Checks user input against refusal rules."""

    rules: list[RefusalRule] = field(default_factory=list)

    # Default path to refusal rules YAML
    DEFAULT_RULES_PATH: ClassVar[Path] = (
        Path(__file__).resolve().parent.parent.parent / "config" / "refusal_rules.yaml"
    )

    @classmethod
    def from_yaml(cls, path: Path | None = None) -> "RefusalEngine":
        """Load refusal rules from a YAML file."""
        path = path or cls.DEFAULT_RULES_PATH
        if not path.exists():
            return cls(rules=[])

        with open(path, "r", encoding="utf-8") as f:
            raw = yaml.safe_load(f)

        rules = [
            RefusalRule(
                rule_id=r["id"],
                description=r.get("description", ""),
                patterns=r.get("patterns", []),
                response=r.get("response", ""),
                note=r.get("note", ""),
            )
            for r in raw.get("rules", [])
        ]
        return cls(rules=rules)

    def check(self, text: str) -> RefusalResult:
        """Check input text against all rules.

        Returns RefusalResult with allowed=False if any rule matches.
        """
        for rule in self.rules:
            match = rule.matches(text)
            if match:
                return RefusalResult(
                    allowed=False,
                    reason=rule.description,
                    rule_id=rule.rule_id,
                    response=rule.response.strip(),
                )
        return RefusalResult(allowed=True)

    def check_or_raise(self, text: str) -> None:
        """Check input; raise RefusalError if blocked.

        This import is deferred to avoid circular imports.
        """
        from src.core.exceptions import RefusalError

        result = self.check(text)
        if not result.allowed:
            raise RefusalError(reason=result.response, rule_id=result.rule_id)


# ── Singleton ────────────────────────────────────────────────────────────────

_refusal_engine: RefusalEngine | None = None


def get_refusal_engine() -> RefusalEngine:
    """Return the singleton RefusalEngine."""
    global _refusal_engine
    if _refusal_engine is None:
        _refusal_engine = RefusalEngine.from_yaml()
    return _refusal_engine
