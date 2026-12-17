# OZ-021: SARIF 2.1.0 output (GitHub code scanning, GitLab, Azure DevOps, IDEs)
from __future__ import annotations

import json
from typing import Any, Dict, List
from urllib.parse import quote

from ..util import clean_control

SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"
RULE_HELP = {
    "unimplemented": "A requirement in the spec has no code that mentions its ID.",
    "untested": "A requirement has code but no test that mentions its ID.",
    "orphan": "An ID is referenced in code or tests but defined in no spec.",
    "duplicate": "The same requirement ID is defined more than once.",
    "claimed_untested": "The spec checkbox says done but the requirement is not implemented and tested.",
    "deprecated_referenced": "A deprecated requirement is still referenced in code.",
}
_LEVEL = {"error": "error", "warning": "warning"}


def _uri(path: str) -> str:
    return quote(clean_control(path).replace("\\", "/"), safe="/")


def render(report: Dict[str, Any], *, color: bool = False) -> str:
    rules = [
        {"id": "spectrace/" + k, "name": k, "shortDescription": {"text": k.replace("_", " ")},
         "fullDescription": {"text": v}}
        for k, v in RULE_HELP.items()
    ]
    index = {k: n for n, k in enumerate(RULE_HELP)}
    results: List[Dict[str, Any]] = []
    for i in report.get("issues", []):
        kind = i.get("kind", "")
        res: Dict[str, Any] = {
            "ruleId": "spectrace/" + kind,
            "level": _LEVEL.get(i.get("severity"), "warning"),
            "message": {"text": clean_control(str(i.get("message", "")))},
            "properties": {"requirementId": clean_control(str(i.get("id", "")))},
        }
        if kind in index:
            res["ruleIndex"] = index[kind]
        if i.get("file"):
            loc: Dict[str, Any] = {"artifactLocation": {"uri": _uri(str(i["file"])), "uriBaseId": "%SRCROOT%"}}
            if isinstance(i.get("line"), int) and i["line"] >= 1:
                loc["region"] = {"startLine": i["line"]}
            res["locations"] = [{"physicalLocation": loc}]
        results.append(res)
    doc = {
        "$schema": SCHEMA,
        "version": "2.1.0",
        "runs": [{
            "tool": {"driver": {"name": "spectrace", "version": str(report.get("version", "")),
                                "informationUri": "https://github.com/atg06/spectrace", "rules": rules}},
            "results": results,
        }],
    }
    return json.dumps(doc, indent=2, ensure_ascii=True) + "\n"
