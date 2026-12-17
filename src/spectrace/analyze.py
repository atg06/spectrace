# OZ-005: analysis (status, issues, coverage) and check gate
# OZ-004: scan pipeline wiring discovery -> definitions -> references
# OZ-001: pipeline starts with file discovery
# OZ-008: paths in the report model are display-safe (invalid UTF-8 -> backslashreplace)
from __future__ import annotations

from collections import defaultdict
from typing import Dict, List

from .model import (
    ISSUE_KINDS,
    Config,
    Definition,
    FileRef,
    Issue,
    Ref,
    Report,
    Requirement,
    Summary,
    natural_key,
)
from .refs import SKELETON_MARK, SKELETON_SNIFF, extract_refs
from .specparse import is_spec_file, parse_spec
from .util import display_path
from .walker import read_text, walk


def _pct(part: int, whole: int) -> float:
    if whole == 0:
        return 100.0
    return round(part * 100.0 / whole, 1)


def _status(code: bool, test: bool, require: List[str]) -> str:
    need_code = "code" in require
    need_test = "test" in require
    if need_code and not code:
        return "unimplemented"
    if need_test and not test:
        return "untested"
    return "done"


def _label(req_id: str, title: str) -> str:
    return "%s (%s)" % (req_id, title) if title else req_id


def analyze(
    root: str,
    config: Config,
    definitions: List[Definition],
    refs: List[FileRef],
    files_scanned: int,
    spec_files: List[str],
) -> Report:
    issues: List[Issue] = []
    first: Dict[str, Definition] = {}
    for d in sorted(definitions, key=lambda d: (d.file, d.line)):
        if d.id in first:
            f = first[d.id]
            issues.append(
                Issue(
                    "duplicate",
                    d.id,
                    "%s is defined more than once (first at %s:%d)" % (d.id, f.file, f.line),
                    d.file,
                    d.line,
                )
            )
        else:
            first[d.id] = d

    buckets: Dict[str, Dict[str, List[Ref]]] = {
        k: defaultdict(list) for k in ("code", "test", "doc")
    }
    for r in sorted(refs, key=lambda r: (r.file, r.line, r.id)):
        if r.id in first:
            buckets[r.kind][r.id].append(Ref(r.file, r.line))
        elif r.kind in ("code", "test"):
            issues.append(
                Issue(
                    "orphan",
                    r.id,
                    "%s is referenced in %s but not defined in any spec" % (r.id, r.kind),
                    r.file,
                    r.line,
                )
            )

    requirements: List[Requirement] = []
    summary = Summary()
    impl = 0
    tested = 0
    for rid in sorted(first, key=natural_key):
        d = first[rid]
        code = buckets["code"].get(rid, [])
        test = buckets["test"].get(rid, [])
        doc = buckets["doc"].get(rid, [])
        if d.deprecated:
            status = "deprecated"
        else:
            status = _status(bool(code), bool(test), config.require)
        req = Requirement(
            id=rid,
            title=d.title,
            status=status,
            checked=d.checked,
            defined_at=Ref(d.file, d.line),
            code_refs=code,
            test_refs=test,
            doc_refs=doc,
        )
        requirements.append(req)
        summary.total += 1
        label = _label(rid, d.title)
        if status == "deprecated":
            summary.deprecated += 1
            if code:
                issues.append(
                    Issue(
                        "deprecated_referenced",
                        rid,
                        "%s is deprecated but still referenced in code (%d refs)" % (label, len(code)),
                        d.file,
                        d.line,
                    )
                )
            continue
        summary.active += 1
        if code:
            impl += 1
        if test:
            tested += 1
        if status == "done":
            summary.done += 1
        elif status == "untested":
            summary.untested += 1
            msg = "%s has code but no tests" % label if code else "%s has no tests" % label
            issues.append(Issue("untested", rid, msg, d.file, d.line))
        else:
            summary.unimplemented += 1
            issues.append(
                Issue("unimplemented", rid, "%s has no code implementing it" % label, d.file, d.line)
            )
        if d.checked is True and status != "done":
            issues.append(
                Issue(
                    "claimed_untested",
                    rid,
                    "%s is checked [x] but its status is %s" % (label, status),
                    d.file,
                    d.line,
                )
            )

    issues.sort(key=lambda i: i.sort_key())
    summary.implemented_pct = _pct(impl, summary.active)
    summary.tested_pct = _pct(tested, summary.active)
    counts = {k: 0 for k in ISSUE_KINDS}
    for i in issues:
        counts[i.kind] += 1
        if i.severity == "error":
            summary.errors += 1
        else:
            summary.warnings += 1
    summary.issues = counts
    return Report(
        root=display_path(root),
        config=config,
        files_scanned=files_scanned,
        spec_files=sorted(spec_files),
        summary=summary,
        requirements=requirements,
        issues=issues,
    )


def scan_project(root: str, config: Config) -> Report:
    """Discover files, parse specs, extract references and analyze."""
    paths = walk(root, config)
    files_scanned = 0
    spec_files: List[str] = []
    definitions: List[Definition] = []
    others: List[str] = []
    for p in paths:
        if is_spec_file(p, config):
            text = read_text(root, p)
            if text is None:
                continue
            files_scanned += 1
            spec_files.append(display_path(p))
            definitions.extend(parse_spec(display_path(p), text))
        else:
            others.append(p)
    prefixes = {d.prefix for d in definitions} | set(config.prefixes)
    refs: List[FileRef] = []
    for p in others:
        text = read_text(root, p)
        if text is None:
            continue
        files_scanned += 1
        if SKELETON_MARK in text[:SKELETON_SNIFF]:
            continue  # OZ-020: an unfinished skeleton must not make a requirement look tested
        refs.extend(extract_refs(display_path(p), text, prefixes, config))
    return analyze(root, config, definitions, refs, files_scanned, spec_files)


def evaluate_gate(report: Report) -> List[str]:
    """Return human-readable reasons the check gate fails (empty list = pass)."""
    cfg = report.config
    s = report.summary
    failures: List[str] = []
    for kind in cfg.fail_on:
        n = s.issues.get(kind, 0)
        if n:
            failures.append("%d %s issue%s" % (n, kind, "" if n == 1 else "s"))
    if s.tested_pct < cfg.min_tested:
        failures.append("tested coverage %.1f%% is below min_tested %s%%" % (s.tested_pct, _num(cfg.min_tested)))
    if s.implemented_pct < cfg.min_implemented:
        failures.append(
            "implemented coverage %.1f%% is below min_implemented %s%%"
            % (s.implemented_pct, _num(cfg.min_implemented))
        )
    return failures


def _num(v) -> str:
    return str(int(v)) if float(v) == int(v) else str(v)
