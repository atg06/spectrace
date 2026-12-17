# OZ-009: report model; to_dict() matches the JSON report schema exactly
# OZ-005: issue kinds, severities and ordering
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from . import __version__

ISSUE_KINDS = (
    "unimplemented",
    "untested",
    "orphan",
    "duplicate",
    "claimed_untested",
    "deprecated_referenced",
)
SEVERITY = {
    "unimplemented": "error",
    "untested": "error",
    "orphan": "error",
    "duplicate": "error",
    "claimed_untested": "warning",
    "deprecated_referenced": "warning",
}
DEFAULT_FAIL_ON = ["unimplemented", "untested", "orphan", "duplicate"]
DEFAULT_SPECS = [
    "SPEC.md",
    "SPECS.md",
    "REQUIREMENTS.md",
    "docs/**/*.md",
    "specs/**/*.md",
    "spec/**/*.md",
    "requirements/**/*.md",
    ".kiro/specs/**/*.md",
]
DEFAULT_TESTS = [
    "tests/**",
    "test/**",
    "**/__tests__/**",
    "**/test_*.*",
    "**/*_test.*",
    "**/*.test.*",
    "**/*.spec.*",
    "**/src/test/**",
    "spec/**/*_spec.rb",
]

_ID_SPLIT = re.compile(r"^(.*)-(\d+)$")


def natural_key(req_id: str):
    """Sort key: prefix alphabetically, then number numerically."""
    m = _ID_SPLIT.match(req_id)
    if not m:
        return (req_id, 0, req_id)
    return (m.group(1), int(m.group(2)), req_id)


def prefix_of(req_id: str) -> str:
    return req_id.rsplit("-", 1)[0]


@dataclass
class Ref:
    file: str
    line: int

    def to_dict(self) -> Dict[str, Any]:
        return {"file": self.file, "line": self.line}


@dataclass
class Definition:
    id: str
    title: str
    file: str
    line: int
    checked: Optional[bool] = None
    deprecated: bool = False

    @property
    def prefix(self) -> str:
        return prefix_of(self.id)


@dataclass
class FileRef:
    id: str
    file: str
    line: int
    kind: str  # "code" | "test" | "doc"


@dataclass
class Config:
    specs: List[str] = field(default_factory=lambda: list(DEFAULT_SPECS))
    tests: List[str] = field(default_factory=lambda: list(DEFAULT_TESTS))
    exclude: List[str] = field(default_factory=list)
    prefixes: List[str] = field(default_factory=list)
    require: List[str] = field(default_factory=lambda: ["code", "test"])
    fail_on: List[str] = field(default_factory=lambda: list(DEFAULT_FAIL_ON))
    min_tested: float = 0
    min_implemented: float = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "specs": list(self.specs),
            "tests": list(self.tests),
            "exclude": list(self.exclude),
            "prefixes": list(self.prefixes),
            "require": list(self.require),
            "fail_on": list(self.fail_on),
            "min_tested": self.min_tested,
            "min_implemented": self.min_implemented,
        }


@dataclass
class Requirement:
    id: str
    title: str
    status: str
    checked: Optional[bool]
    defined_at: Ref
    code_refs: List[Ref] = field(default_factory=list)
    test_refs: List[Ref] = field(default_factory=list)
    doc_refs: List[Ref] = field(default_factory=list)

    @property
    def prefix(self) -> str:
        return prefix_of(self.id)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "prefix": self.prefix,
            "title": self.title,
            "status": self.status,
            "checked": self.checked,
            "defined_at": self.defined_at.to_dict(),
            "code_refs": [r.to_dict() for r in self.code_refs],
            "test_refs": [r.to_dict() for r in self.test_refs],
            "doc_refs": [r.to_dict() for r in self.doc_refs],
        }


@dataclass
class Issue:
    kind: str
    id: str
    message: str
    file: Optional[str] = None
    line: Optional[int] = None

    @property
    def severity(self) -> str:
        return SEVERITY[self.kind]

    def sort_key(self):
        return (
            0 if self.severity == "error" else 1,
            ISSUE_KINDS.index(self.kind),
            natural_key(self.id),
            self.file or "",
            self.line or 0,
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "kind": self.kind,
            "severity": self.severity,
            "id": self.id,
            "message": self.message,
            "file": self.file,
            "line": self.line,
        }


@dataclass
class Summary:
    total: int = 0
    active: int = 0
    deprecated: int = 0
    done: int = 0
    untested: int = 0
    unimplemented: int = 0
    implemented_pct: float = 100.0
    tested_pct: float = 100.0
    issues: Dict[str, int] = field(default_factory=lambda: {k: 0 for k in ISSUE_KINDS})
    errors: int = 0
    warnings: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total": self.total,
            "active": self.active,
            "deprecated": self.deprecated,
            "done": self.done,
            "untested": self.untested,
            "unimplemented": self.unimplemented,
            "implemented_pct": self.implemented_pct,
            "tested_pct": self.tested_pct,
            "issues": dict(self.issues),
            "errors": self.errors,
            "warnings": self.warnings,
        }


def by_spec(requirements: List["Requirement"], spec_files: List[str]) -> List[Dict[str, Any]]:
    """OZ-018: per spec file breakdown (deprecated items are listed but not counted in percentages)."""
    rows: Dict[str, Dict[str, Any]] = {
        f: {"file": f, "total": 0, "active": 0, "done": 0, "untested": 0, "unimplemented": 0,
            "deprecated": 0, "_impl": 0, "_tested": 0}
        for f in spec_files
    }
    for r in requirements:
        row = rows.setdefault(r.defined_at.file, {"file": r.defined_at.file, "total": 0, "active": 0, "done": 0,
                              "untested": 0, "unimplemented": 0, "deprecated": 0, "_impl": 0, "_tested": 0})
        row["total"] += 1
        if r.status == "deprecated":
            row["deprecated"] += 1
            continue
        row["active"] += 1
        row[r.status] += 1
        row["_impl"] += 1 if r.code_refs else 0
        row["_tested"] += 1 if r.test_refs else 0
    out = []
    for f in sorted(rows):
        row = rows[f]
        a = row["active"]
        row["implemented_pct"] = round(row.pop("_impl") * 100.0 / a, 1) if a else 100.0
        row["tested_pct"] = round(row.pop("_tested") * 100.0 / a, 1) if a else 100.0
        out.append(row)
    return out


@dataclass
class Report:
    root: str
    config: Config
    files_scanned: int
    spec_files: List[str]
    summary: Summary
    requirements: List[Requirement]
    issues: List[Issue]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tool": "spectrace",
            "version": __version__,
            "schema": 1,
            "root": self.root,
            "config": self.config.to_dict(),
            "files_scanned": self.files_scanned,
            "spec_files": list(self.spec_files),
            "summary": self.summary.to_dict(),
            "requirements": [r.to_dict() for r in self.requirements],
            "issues": [i.to_dict() for i in self.issues],
            "by_spec": by_spec(self.requirements, self.spec_files),
        }
