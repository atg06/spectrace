# OZ-009: JSON report (stable schema, deterministic ordering produced by the analyzer)
from __future__ import annotations

import json
from typing import Any, Dict


def render(report: Dict[str, Any], *, color: bool = False) -> str:
    return json.dumps(report, indent=2, ensure_ascii=True) + "\n"
