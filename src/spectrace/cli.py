# OZ-007: command line interface (scan, check, show, init, badge), exit codes 0/1/2
# OZ-013: show command
# OZ-014: init command (idempotent, atomic)
# OZ-017: init --agents [FILE] (see agents.py)
# OZ-007: -o errors, OZ-007: -q, --agents DIR handling
# OZ-015: badge command (SVG via the badge reporter, atomic write)
from __future__ import annotations

import argparse
import copy
import os
import sys
from typing import Any, Dict, List, Optional

from . import __version__
from .agents import DEFAULT_FILE as DEFAULT_AGENTS_FILE
from .agents import AgentsFileError, apply_agents
from .analyze import evaluate_gate, scan_project
from .config import ConfigError, load_config, validate_choice
from .model import DEFAULT_FAIL_ON, ISSUE_KINDS, Config
from .reporters import FORMATS, ReporterUnavailable, get_reporter
from .specparse import is_spec_file, parse_spec
from .util import OutputError, atomic_write, clean_control
from .walker import read_text, walk

COMMANDS = ("scan", "check", "show", "init", "badge", "todo", "skeletons", "history", "mcp")
VALUE_OPTS = frozenset(
    ["--config", "--format", "-o", "--output", "--fail-on", "--min-tested", "--min-implemented",
     "--limit", "--lang", "--dir"]
)
USER_FORMATS = ("text", "json", "markdown", "html", "github", "sarif")
DEFAULT_BADGE = "spectrace-badge.svg"


class UsageError(Exception):
    """Bad command line input (exit code 2)."""


def _err(msg: str) -> None:
    line = "spectrace: %s\n" % msg
    try:
        sys.stderr.write(line)
    except UnicodeEncodeError:
        enc = getattr(sys.stderr, "encoding", None) or "ascii"
        sys.stderr.write(line.encode(enc, "replace").decode(enc))


def _build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    common.add_argument("--config", metavar="FILE", help="config file (default: auto-detect)")
    common.add_argument("--format", choices=USER_FORMATS, default="text", help="report format")
    common.add_argument("-o", "--output", metavar="FILE", help="write output to FILE instead of stdout")
    common.add_argument("--no-color", action="store_true", help="disable colors (also NO_COLOR)")
    common.add_argument("-q", "--quiet", action="store_true", help="suppress warnings and status messages")

    parser = argparse.ArgumentParser(
        prog="spectrace",
        allow_abbrev=False,
        description="Trace requirement IDs from specs to the code and tests that mention them.",
        epilog="With no command, 'scan' is assumed. Exit codes: 0 ok, 1 check failed, 2 usage/config error.",
    )
    parser.add_argument("--version", action="version", version="spectrace %s" % __version__)
    sub = parser.add_subparsers(dest="command", metavar="{scan,check,show,init,badge,todo,skeletons,history,mcp}")

    def add(name: str, help_: str) -> argparse.ArgumentParser:
        p = sub.add_parser(name, parents=[common], help=help_, allow_abbrev=False)
        return p

    p = add("scan", "scan the project and print a report (never exits 1)")
    p.add_argument("path", nargs="?", default=".")
    p = add("check", "scan and fail (exit 1) when the gate is not met")
    p.add_argument("path", nargs="?", default=".")
    p.add_argument("--fail-on", metavar="LIST", help="comma separated issue kinds that fail the check")
    p.add_argument("--min-tested", metavar="N", help="minimum tested percentage (0-100)")
    p.add_argument("--min-implemented", metavar="N", help="minimum implemented percentage (0-100)")
    p = add("show", "show one requirement and all its references")
    p.add_argument("id", metavar="ID")
    p.add_argument("path", nargs="?", default=".")
    p = add("init", "write a commented spectrace.toml")
    p.add_argument("path", nargs="?", default=".")
    p.add_argument("--force", action="store_true", help="overwrite an existing spectrace.toml")
    p.add_argument(
        "--agents",
        nargs="?",
        const=DEFAULT_AGENTS_FILE,
        metavar="FILE",
        help="also insert/refresh the spectrace snippet in FILE (default: %s), relative to PATH" % DEFAULT_AGENTS_FILE,
    )
    p = add("badge", "write an SVG coverage badge")
    p.add_argument("path", nargs="?", default=".")
    p = add("todo", "list unfinished work by priority (text, json, markdown)")
    p.add_argument("path", nargs="?", default=".")
    p.add_argument("--limit", metavar="N", help="show at most N items")
    p = add("skeletons", "write skipped test skeletons for requirements without tests")
    p.add_argument("path", nargs="?", default=".")
    p.add_argument("--lang", choices=("python", "js"), default="python")
    p.add_argument("--dir", metavar="DIR", default="spectrace-skeletons", help="output folder inside the project")
    p.add_argument("--force", action="store_true", help="overwrite existing skeleton files")
    p = add("history", "completion per git commit with a chart (text, json, html)")
    p.add_argument("path", nargs="?", default=".")
    p.add_argument("--limit", metavar="N", default="20", help="number of recent commits (1-500, default 20)")
    p = add("mcp", "run an MCP server on stdio so agents can ask what is left to do")
    p.add_argument("path", nargs="?", default=".")
    return parser


def _normalize(argv: List[str]) -> List[str]:
    """Put the command first (default 'scan'), then options, then positionals."""
    cmd = None
    opts: List[str] = []
    pos: List[str] = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--":
            pos.extend(argv[i + 1 :])
            break
        if a == "--agents":
            # optional value: FILE is the next token unless it looks like an option
            if i + 1 < len(argv) and not argv[i + 1].startswith("-"):
                if os.path.isdir(argv[i + 1]):
                    # an existing directory is PATH, not the agents FILE
                    opts.append("--agents=" + DEFAULT_AGENTS_FILE)
                else:
                    opts.append("--agents=" + argv[i + 1])
                    i += 1
            else:
                opts.append("--agents=" + DEFAULT_AGENTS_FILE)
        elif a.startswith("--agents=") and os.path.isdir(a[len("--agents=") :]):
            opts.append("--agents=" + DEFAULT_AGENTS_FILE)
            pos.append(a[len("--agents=") :])
        elif a.startswith("-") and a != "-":
            opts.append(a)
            if a in VALUE_OPTS and i + 1 < len(argv):
                opts.append(argv[i + 1])
                i += 1
        elif cmd is None and not pos and a in COMMANDS:
            cmd = a
        else:
            pos.append(a)
        i += 1
    return [cmd or "scan"] + opts + pos


def use_color(stream, no_color_flag: bool, environ=None) -> bool:
    env = os.environ if environ is None else environ
    if no_color_flag or env.get("NO_COLOR", "") != "" or env.get("TERM") == "dumb":
        return False
    isatty = getattr(stream, "isatty", None)
    try:
        return bool(isatty and isatty())
    except Exception:
        return False


def _emit(text: str) -> None:
    out = sys.stdout
    try:
        out.write(text)
    except UnicodeEncodeError:
        enc = getattr(out, "encoding", None) or "ascii"
        out.write(text.encode(enc, "replace").decode(enc))
    try:
        out.flush()
    except Exception:
        pass


def _resolve_root(path: str) -> str:
    root = os.path.abspath(path)
    if not os.path.isdir(root):
        raise UsageError("not a directory: %s" % path)
    return root


def _parse_percent(name: str, value: str) -> float:
    try:
        n = float(value)
    except ValueError:
        raise UsageError("%s expects a number from 0 to 100, got %r" % (name, value))
    if not (0 <= n <= 100):
        raise UsageError("%s must be between 0 and 100, got %s" % (name, value))
    return int(n) if n == int(n) else n


def _load(args, root: str):
    config, warnings, _src = load_config(root, args.config)
    if not args.quiet:
        for w in warnings:
            _err("warning: %s" % w)
    return config


def _apply_check_overrides(args, config: Config) -> None:
    if args.fail_on is not None:
        kinds = [k.strip() for k in args.fail_on.split(",") if k.strip()]
        try:
            validate_choice("--fail-on", kinds, ISSUE_KINDS, "command line")
        except ConfigError as exc:
            raise UsageError(str(exc))
        config.fail_on = kinds
    if args.min_tested is not None:
        config.min_tested = _parse_percent("--min-tested", args.min_tested)
    if args.min_implemented is not None:
        config.min_implemented = _parse_percent("--min-implemented", args.min_implemented)


def _render(fmt: str, data: Dict[str, Any], color: bool, to_file: bool) -> str:
    reporter = get_reporter(fmt)
    if fmt == "text":
        return reporter.render(data, color=color, unicode=True if to_file else None)
    return reporter.render(data, color=color)


def _deliver(args, text: str) -> None:
    if args.output:
        atomic_write(args.output, text)
        if not args.quiet:
            _err("wrote %s" % args.output)
    else:
        if text and not text.endswith("\n"):
            text += "\n"
        _emit(text)


def _cmd_scan_check(args, checking: bool) -> int:
    root = _resolve_root(args.path)
    config = _load(args, root)
    if checking:
        _apply_check_overrides(args, config)
    report = scan_project(root, config)
    data = report.to_dict()
    failures = evaluate_gate(report) if checking else []
    suppress = checking and not failures and args.quiet
    if not suppress:
        color = (not args.output) and use_color(sys.stdout, args.no_color)
        _deliver(args, _render(args.format, data, color, bool(args.output)))
    if checking:
        if failures:
            _err("check FAILED: " + "; ".join(failures))
            return 1
        if not args.quiet:
            _err("check passed")
    return 0


def _cmd_show(args) -> int:
    root = _resolve_root(args.path)
    config = _load(args, root)
    data = scan_project(root, config).to_dict()
    wanted = args.id.strip().upper()
    req = next((r for r in data["requirements"] if r["id"] == wanted), None)
    if req is None:
        raise UsageError("unknown requirement ID: %s" % args.id)
    if args.format == "json":
        import json

        text = json.dumps(req, indent=2) + "\n"
    else:
        checked = {True: "[x]", False: "[ ]", None: "-"}[req["checked"]]
        lines = [
            "%s  %s" % (req["id"], clean_control(req["title"])),
            "  status:   %s" % req["status"],
            "  defined:  %s:%d" % (clean_control(req["defined_at"]["file"]), req["defined_at"]["line"]),
            "  checkbox: %s" % checked,
        ]
        for label, key in (("code refs", "code_refs"), ("test refs", "test_refs"), ("doc refs", "doc_refs")):
            refs = req[key]
            lines.append("  %s (%d):" % (label, len(refs)))
            for r in refs:
                lines.append("    %s:%d" % (clean_control(r["file"]), r["line"]))
        text = "\n".join(lines) + "\n"
        if not args.output:
            text = text.encode(getattr(sys.stdout, "encoding", None) or "ascii", "replace").decode(
                getattr(sys.stdout, "encoding", None) or "ascii"
            )
    _deliver(args, text)
    return 0


def _cmd_todo(args) -> int:
    from . import todo

    if args.format not in ("text", "json", "markdown"):
        raise UsageError("todo supports --format text, json or markdown")
    root = _resolve_root(args.path)
    items = todo.build_todo(scan_project(root, _load(args, root)).to_dict())
    if args.limit is not None:
        items = items[: _parse_limit(args.limit, 100000)]
    if args.format == "json":
        import json

        text = json.dumps({"tool": "spectrace", "kind": "todo", "count": len(items), "items": items}, indent=2) + "\n"
    elif args.format == "markdown":
        text = todo.render_markdown(items)
    else:
        text = todo.render_text(items)
    _deliver(args, text)
    return 0


def _parse_limit(value: str, high: int) -> int:
    try:
        n = int(value)
    except ValueError:
        raise UsageError("--limit expects a whole number, got %r" % value)
    if not (1 <= n <= high):
        raise UsageError("--limit must be between 1 and %d" % high)
    return n


def _cmd_skeletons(args) -> int:
    from . import skeleton

    root = _resolve_root(args.path)
    data = scan_project(root, _load(args, root)).to_dict()
    try:
        written = skeleton.generate(root, data, args.dir, args.lang, args.force)
    except skeleton.UnsafePath as exc:
        raise UsageError(str(exc))
    if not args.quiet:
        for w in written:
            _emit("wrote %s\n" % w)
        if not written:
            _emit("no skeletons written (nothing missing, or files exist; use --force)\n")
    return 0


def _cmd_history(args) -> int:
    from . import history

    if args.format not in ("text", "json", "html"):
        raise UsageError("history supports --format text, json or html")
    root = _resolve_root(args.path)
    limit = _parse_limit(args.limit, history.MAX_COMMITS)
    try:
        entries = history.collect(root, limit)
    except history.HistoryError as exc:
        raise UsageError(str(exc))
    text = {"text": history.render_text, "json": history.render_json, "html": history.render_html}[args.format](entries)
    _deliver(args, text)
    return 0


def _cmd_mcp(args) -> int:
    from . import mcp_server

    root = _resolve_root(args.path)
    config = _load(args, root)
    mcp_server.serve(root, config, sys.stdin, sys.stdout)
    return 0


def _init_text(specs: List[str], prefixes: List[str]) -> str:
    found = ", ".join(specs) if specs else "none yet"
    pfx = ", ".join('"%s"' % p for p in prefixes)
    return (
        "# spectrace configuration (all keys optional; values shown are the defaults)\n"
        "# Detected spec files: %s\n"
        "# Detected ID prefixes: %s\n"
        "\n"
        "# Globs of files that DEFINE requirements.\n"
        '# specs = ["SPEC.md", "SPECS.md", "REQUIREMENTS.md", "docs/**/*.md", "specs/**/*.md",\n'
        '#          "spec/**/*.md", "requirements/**/*.md", ".kiro/specs/**/*.md"]\n'
        "\n"
        "# Globs of test files (references there count as tests).\n"
        '# tests = ["tests/**", "test/**", "**/__tests__/**", "**/test_*.*", "**/*_test.*",\n'
        '#          "**/*.test.*", "**/*.spec.*", "**/src/test/**", "spec/**/*_spec.rb"]\n'
        "\n"
        "# Extra globs to skip (gitignore-style), on top of .gitignore and built-in excludes.\n"
        "# exclude = []\n"
        "\n"
        "# Extra ID prefixes to treat as known (prefixes of defined IDs are always known).\n"
        "# prefixes = [%s]\n"
        "\n"
        '# What counts as done: "code", "test", or both.\n'
        '# require = ["code", "test"]\n'
        "\n"
        "# Issue kinds that make `spectrace check` exit with 1.\n"
        "# Kinds: unimplemented, untested, orphan, duplicate, claimed_untested, deprecated_referenced\n"
        '# fail_on = ["unimplemented", "untested", "orphan", "duplicate"]\n'
        "\n"
        "# Coverage gates in percent (0-100).\n"
        "# min_tested = 0\n"
        "# min_implemented = 0\n"
    ) % (found, ", ".join(prefixes) if prefixes else "none yet", pfx)


def _init_agents(args, root: str) -> int:
    if args.agents is None:
        return 0
    if not args.agents:
        raise UsageError("--agents needs a file name")
    path = os.path.join(root, args.agents)
    try:
        status = apply_agents(path)
    except AgentsFileError as exc:
        raise UsageError("%s: %s" % (args.agents, exc))
    if not args.quiet:
        msg = {
            "created": "created %s with the spectrace block",
            "updated": "updated the spectrace block in %s",
            "unchanged": "%s is already up to date",
        }[status]
        _emit(msg % args.agents + "\n")
    return 0


def _cmd_init(args) -> int:
    root = _resolve_root(args.path)
    target = os.path.join(root, "spectrace.toml")
    if os.path.exists(target) and not args.force:
        if not args.quiet:
            _emit("spectrace.toml already exists, leaving it untouched (use --force to overwrite)\n")
        return _init_agents(args, root)
    cfg = Config()
    specs: List[str] = []
    prefixes: List[str] = []
    for p in walk(root, cfg):
        if is_spec_file(p, cfg):
            text = read_text(root, p)
            if text is None:
                continue
            specs.append(p)
            for d in parse_spec(p, text):
                if d.prefix not in prefixes:
                    prefixes.append(d.prefix)
    prefixes.sort()
    atomic_write(target, _init_text(specs, prefixes))
    if not args.quiet:
        _emit("wrote %s\n" % target)
    return _init_agents(args, root)


def _cmd_badge(args) -> int:
    root = _resolve_root(args.path)
    config = _load(args, root)
    data = scan_project(root, config).to_dict()
    svg = get_reporter("badge").render(data)
    out = args.output or os.path.join(root, DEFAULT_BADGE)
    atomic_write(out, svg)
    if not args.quiet:
        _emit("wrote %s\n" % out)
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--version" in argv:
        _emit("spectrace %s\n" % __version__)
        return 0
    parser = _build_parser()
    if argv and argv[0] in ("-h", "--help"):
        parser.print_help()
        return 0
    try:
        args = parser.parse_args(_normalize(argv))
    except SystemExit as exc:
        code = exc.code
        return code if isinstance(code, int) else (0 if code is None else 2)
    try:
        if args.command == "scan":
            return _cmd_scan_check(args, False)
        if args.command == "check":
            return _cmd_scan_check(args, True)
        if args.command == "show":
            return _cmd_show(args)
        if args.command == "init":
            return _cmd_init(args)
        if args.command == "badge":
            return _cmd_badge(args)
        if args.command == "todo":
            return _cmd_todo(args)
        if args.command == "skeletons":
            return _cmd_skeletons(args)
        if args.command == "history":
            return _cmd_history(args)
        if args.command == "mcp":
            return _cmd_mcp(args)
        parser.print_help()
        return 2
    except (UsageError, ConfigError) as exc:
        _err("error: %s" % exc)
        return 2
    except ReporterUnavailable as exc:
        _err("error: %s" % exc)
        return 2
    except OutputError as exc:
        _err(str(exc))
        return 2
    except OSError as exc:
        _err("error: %s" % exc)
        return 2
    except KeyboardInterrupt:
        return 130
