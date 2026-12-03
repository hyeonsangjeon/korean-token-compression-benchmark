#!/usr/bin/env python3
"""Pre-OSS security, secret, PII, and allowlist hygiene auditor.

Pure Python standard library (>=3.11). Single-source-of-truth allowlist is
parsed directly from ``scripts/release-public.sh`` (``RELEASE_PATHS``).

Strict redaction guarantee:
  No raw secret, API key, JWT, private key, real email address, personal home
  username/path, personal commit author name, or customer/organization literal
  is ever stored unredacted in findings, printed to stdout, or written to JSON
  or Markdown reports.

Usage:
  uv run --python 3.12 python tools/audit_oss.py --allowlist-only
  uv run --python 3.12 python tools/audit_oss.py --full
  uv run --python 3.12 python tools/audit_oss.py --full --json-out audit.json --md-out audit.md
"""

from __future__ import annotations

import argparse
import collections
import datetime as dt
import hashlib
import json
import pathlib
import re
import subprocess
import sys
import zipfile
from typing import Any

# ---------------------------------------------------------------------------
# Pattern definitions (carefully written so source literals never self-match)
# ---------------------------------------------------------------------------

SECRET_PATTERNS: dict[str, re.Pattern[str]] = {
    "jwt": re.compile(r"eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}"),
    "openai_key": re.compile(r"sk-[A-Za-z0-9]{32,}"),
    "anthropic_key": re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}"),
    "github_pat_classic": re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    "github_oauth": re.compile(r"gho_[A-Za-z0-9]{20,}"),
    "github_pat_fine": re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    "google_api_key": re.compile(r"AIza[0-9A-Za-z_-]{30,}"),
    "aws_access_key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "slack_token": re.compile(r"xox[baprs]-[0-9A-Za-z-]{10,}"),
    "private_key_pem": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "azure_resource_endpoint": re.compile(
        r"https://[a-z0-9][a-z0-9-]*\.(?:openai|cognitiveservices)\.azure\.com"
    ),
}

PERSONAL_PATH_PATTERNS: dict[str, re.Pattern[str]] = {
    "macos_users": re.compile(r"/Users/[A-Za-z0-9._-]+"),
    "linux_home": re.compile(r"/home/[a-z][a-z0-9._-]+"),
    "windows_users": re.compile(r"C:\\Users\\[A-Za-z0-9._-]+"),
}

# Local part must start with alphanumeric so diff prefixes (+@decorator) never match.
EMAIL_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._%+-]*@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
NAIVE_DIFF_DECORATOR_RE = re.compile(r"^\+@[A-Za-z0-9_.]+\.[A-Za-z]{2,}")

SYNTHETIC_EMAIL_DOMAINS = frozenset(
    {
        "example.com",
        "example.org",
        "example.test",
        "example.net",
        "users.noreply.github.com",
        "noreply.github.com",
        "localhost",
    }
)
SYNTHETIC_EMAIL_SUFFIXES = (
    ".example.com",
    ".example.org",
    ".example.test",
    ".example.net",
    ".users.noreply.github.com",
    ".localhost",
)
CONSUMER_WEBMAIL_DOMAINS = frozenset(
    {
        "gmail.com",
        "naver.com",
        "kakao.com",
        "daum.net",
        "hanmail.net",
        "outlook.com",
        "hotmail.com",
        "live.com",
        "icloud.com",
        "me.com",
        "proton.me",
        "protonmail.com",
        "yahoo.com",
    }
)

PROHIBITED_DIRS = (
    "docs/private",
    "results/raw",
    "data/external",
    "data/private",
    "data/customer",
)
PROHIBITED_FILES = (".env",)
ALLOWED_FIXTURE_ORIGINS = frozenset({"synthetic", "public"})

BINARY_SKIP_SUFFIXES = frozenset(
    {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".docx", ".zip", ".pyc"}
)

# Markdown relative link patterns
INLINE_MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
REF_MD_LINK_RE = re.compile(r"^\s*\[[^\]]+\]:\s*(\S+)")

# Non-allowlisted internal path mentions in allowlisted docs (advisory inventory)
INTERNAL_PATH_MENTION_RE = re.compile(
    r"(?:results/[A-Za-z0-9._<{}-][^\s`\"'),;\]]*"
    r"|tests/[A-Za-z0-9._-][^\s`\"'),;\]]*"
    r"|tools/[A-Za-z0-9._-][^\s`\"'),;\]]*"
    r"|docs/METHODOLOGY\.md"
    r"|docs/TOOL-GUIDE(?:\.agent|-rev)?\.md"
    r"|docs/BRIEFING(?:\.agent)?\.md"
    r"|docs/BOARD\.md"
    r"|docs/internal(?:/[^\s`\"'),;\]]*)?"
    r"|docs/private(?:/[^\s`\"'),;\]]*)?"
    r"|CLAUDE\.md"
    r"|dist/[^\s`\"'),;\]]*)"
)

NON_ALLOWLIST_RISK_INDICATORS: dict[str, re.Pattern[str]] = {
    "private_project_url": re.compile(r"github\.com/users/[^/\s]+/projects/\d+"),
    "private_dev_repo_name": re.compile(r"korean-token-compression-benchmark-dev"),
    "docs_private_ref": re.compile(r"docs/private/"),
    "internal_or_customer_marker": re.compile(
        r"고객|발주|사내|매니저|스크럼|customer|internal\s+brief|external\s+data\s+crosscheck",
        re.I,
    ),
}

GENERIC_DOCX_CREATORS = frozenset(
    {"author", "pandoc", "python-docx", "libreoffice", "microsoft office word", "word"}
)


# ---------------------------------------------------------------------------
# Redaction helpers
# ---------------------------------------------------------------------------


def _short_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8", errors="replace")).hexdigest()[:8]


def redact_secret(kind: str, raw: str) -> str:
    return f"[REDACTED_SECRET:{kind}:{_short_hash(raw)}]"


def redact_path(kind: str, raw: str) -> str:
    h = _short_hash(raw)
    if kind == "macos_users":
        return f"/Users/[REDACTED:{h}]"
    if kind == "linux_home":
        return f"/home/[REDACTED:{h}]"
    return f"C:\\Users\\[REDACTED:{h}]"


def is_synthetic_email(email: str) -> bool:
    if "@" not in email:
        return False
    dom = email.split("@", 1)[1].lower().rstrip(".")
    return dom in SYNTHETIC_EMAIL_DOMAINS or dom.endswith(SYNTHETIC_EMAIL_SUFFIXES)


def classify_email(email: str) -> dict[str, Any]:
    """Return strictly redacted classification of an email address."""
    if "@" not in email:
        return {"category": "malformed", "redacted": f"[REDACTED_EMAIL:{_short_hash(email)}]"}
    dom = email.split("@", 1)[1].lower().rstrip(".")
    tld = dom.split(".")[-1] if "." in dom else dom
    h = _short_hash(email.lower())
    if is_synthetic_email(email):
        return {
            "category": "synthetic",
            "synthetic": True,
            "domain": dom,
            "redacted": f"[SYNTHETIC_EMAIL:{dom}]",
        }
    is_noreply = "noreply" in email.lower()
    if dom in ("github.com",):
        cat = "github_service_noreply" if is_noreply else "github_service"
        return {"category": cat, "synthetic": False, "tld": f".{tld}", "redacted": f"[REDACTED_EMAIL:{h}]"}
    if dom == "anthropic.com" and is_noreply:
        return {"category": "ai_bot_noreply", "synthetic": False, "tld": ".com", "redacted": f"[REDACTED_EMAIL:{h}]"}
    if dom in CONSUMER_WEBMAIL_DOMAINS:
        return {
            "category": "personal_consumer_webmail",
            "synthetic": False,
            "tld": f".{tld}",
            "redacted": f"[REDACTED_EMAIL:{h}]",
        }
    if "." not in dom or len(dom) <= 2:
        return {
            "category": "local_or_placeholder",
            "synthetic": False,
            "tld": f".{tld}" if "." in dom else "(none)",
            "redacted": f"[REDACTED_EMAIL:{h}]",
        }
    return {
        "category": "custom_or_corporate",
        "synthetic": False,
        "tld": f".{tld}",
        "redacted": f"[REDACTED_EMAIL:{h}]",
    }


def redact_person_name(name: str) -> str:
    low = name.strip().lower()
    if low == "github":
        return "GitHub (platform)"
    if "copilot" in low:
        return f"Copilot (bot:{_short_hash(name)})"
    return f"[REDACTED_PERSON:{_short_hash(name)}]"


# ---------------------------------------------------------------------------
# Allowlist parsing & file discovery
# ---------------------------------------------------------------------------


def parse_release_paths(repo_root: pathlib.Path) -> list[str]:
    """Parse RELEASE_PATHS=( ... ) directly from scripts/release-public.sh."""
    script = repo_root / "scripts" / "release-public.sh"
    if not script.is_file():
        raise FileNotFoundError(f"Missing release script: {script.name}")
    text = script.read_text(encoding="utf-8")
    m = re.search(r"RELEASE_PATHS=\((.*?)\)", text, re.S)
    if not m:
        raise ValueError("Could not parse RELEASE_PATHS array from scripts/release-public.sh")
    entries: list[str] = []
    for raw_line in m.group(1).splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        for token in line.split():
            cleaned = token.strip("\"'")
            if cleaned:
                entries.append(cleaned.rstrip("/"))
    if not entries:
        raise ValueError("RELEASE_PATHS array is empty in scripts/release-public.sh")
    return entries


def expand_allowlist(repo_root: pathlib.Path, release_paths: list[str]) -> tuple[list[str], list[str]]:
    """Expand allowlist entries into sorted repo-relative file paths + missing entries."""
    files: set[str] = set()
    missing: list[str] = []
    for entry in release_paths:
        target = repo_root / entry
        if not target.exists():
            missing.append(entry)
            continue
        if target.is_file():
            files.add(target.relative_to(repo_root).as_posix())
        elif target.is_dir():
            for sub in target.rglob("*"):
                if not sub.is_file():
                    continue
                if "__pycache__" in sub.parts or sub.suffix == ".pyc":
                    continue
                files.add(sub.relative_to(repo_root).as_posix())
    return sorted(files), missing


def git_ls_files(repo_root: pathlib.Path) -> list[str]:
    """List all tracked files using core.quotepath=false so UTF-8/Korean names are preserved."""
    out = subprocess.check_output(
        ["git", "-C", str(repo_root), "-c", "core.quotepath=false", "ls-files"],
        text=True,
    )
    return sorted(line for line in out.splitlines() if line)


def is_in_allowlist(rel_path: str, release_paths: list[str]) -> bool:
    for entry in release_paths:
        if rel_path == entry or rel_path.startswith(entry + "/"):
            return True
    return False


# ---------------------------------------------------------------------------
# Scanners
# ---------------------------------------------------------------------------


def scan_text_content(rel_path: str, text: str) -> dict[str, list[dict[str, Any]]]:
    """Scan UTF-8 text content for secrets, personal paths, and emails (strictly redacted)."""
    secrets: list[dict[str, Any]] = []
    paths: list[dict[str, Any]] = []
    emails_non_synthetic: list[dict[str, Any]] = []
    emails_synthetic: list[dict[str, Any]] = []

    for lineno, line in enumerate(text.splitlines(), 1):
        for kind, rx in SECRET_PATTERNS.items():
            for m in rx.finditer(line):
                secrets.append(
                    {
                        "file": rel_path,
                        "line": lineno,
                        "kind": kind,
                        "redacted": redact_secret(kind, m.group(0)),
                    }
                )
        for kind, rx in PERSONAL_PATH_PATTERNS.items():
            for m in rx.finditer(line):
                paths.append(
                    {
                        "file": rel_path,
                        "line": lineno,
                        "kind": kind,
                        "redacted": redact_path(kind, m.group(0)),
                    }
                )
        for m in EMAIL_RE.finditer(line):
            raw_email = m.group(0)
            info = classify_email(raw_email)
            entry = {
                "file": rel_path,
                "line": lineno,
                "category": info["category"],
                "redacted": info["redacted"],
            }
            if info.get("synthetic"):
                entry["domain"] = info["domain"]
                emails_synthetic.append(entry)
            else:
                entry["tld"] = info.get("tld", "")
                emails_non_synthetic.append(entry)

    return {
        "secrets": secrets,
        "personal_paths": paths,
        "emails_non_synthetic": emails_non_synthetic,
        "emails_synthetic": emails_synthetic,
    }


def scan_files(repo_root: pathlib.Path, rel_paths: list[str]) -> dict[str, Any]:
    """Scan a list of repo-relative text files."""
    agg: dict[str, list[dict[str, Any]]] = {
        "secrets": [],
        "personal_paths": [],
        "emails_non_synthetic": [],
        "emails_synthetic": [],
    }
    scanned_text = 0
    skipped_binary = 0
    for rel in rel_paths:
        full = repo_root / rel
        if not full.is_file():
            continue
        if full.suffix.lower() in BINARY_SKIP_SUFFIXES:
            skipped_binary += 1
            continue
        try:
            text = full.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            skipped_binary += 1
            continue
        scanned_text += 1
        res = scan_text_content(rel, text)
        for key in agg:
            agg[key].extend(res[key])
    return {
        "files_total": len(rel_paths),
        "text_files_scanned": scanned_text,
        "binary_files_skipped": skipped_binary,
        **agg,
    }


def check_prohibited_paths(
    repo_root: pathlib.Path,
    release_paths: list[str],
    allowlist_only: bool,
) -> list[dict[str, str]]:
    """Check whether prohibited directories or .env exist in allowlist or workspace."""
    hits: list[dict[str, str]] = []
    if allowlist_only:
        for entry in release_paths:
            for pdir in PROHIBITED_DIRS:
                if entry == pdir or entry.startswith(pdir + "/"):
                    hits.append({"path": entry, "reason": "prohibited_dir_in_allowlist"})
            for pfile in PROHIBITED_FILES:
                if entry == pfile or entry.endswith("/" + pfile):
                    hits.append({"path": entry, "reason": "prohibited_file_in_allowlist"})
    else:
        for pdir in PROHIBITED_DIRS:
            if (repo_root / pdir).exists():
                hits.append({"path": pdir, "reason": "prohibited_dir_present_in_workspace"})
        for pfile in PROHIBITED_FILES:
            if (repo_root / pfile).exists():
                hits.append({"path": pfile, "reason": "prohibited_file_present_in_workspace"})
    return hits


def check_fixture_origins(repo_root: pathlib.Path, rel_paths: list[str]) -> list[dict[str, str]]:
    """Verify every task fixture JSON under data/ declares source.origin in {synthetic, public}."""
    bad: list[dict[str, str]] = []
    for rel in rel_paths:
        if not (rel.startswith("data/") and rel.endswith(".json")):
            continue
        full = repo_root / rel
        try:
            data = json.loads(full.read_text(encoding="utf-8"))
        except Exception as exc:
            bad.append({"file": rel, "reason": f"json_parse_error: {type(exc).__name__}"})
            continue
        if not isinstance(data, dict) or "task_id" not in data:
            continue
        origin = (data.get("source") or {}).get("origin")
        if origin not in ALLOWED_FIXTURE_ORIGINS:
            bad.append({"file": rel, "reason": f"invalid_source_origin:{origin!r}"})
    return bad


def audit_allowlisted_markdown_links(
    repo_root: pathlib.Path,
    allow_files: list[str],
    release_paths: list[str],
) -> dict[str, Any]:
    """Check relative Markdown links (blocking) and plain-text internal path refs (advisory)."""
    md_files = [f for f in allow_files if f.endswith(".md")]
    allow_set = set(allow_files)
    total_relative_links = 0
    broken_links: list[dict[str, Any]] = []
    valid_links: list[dict[str, Any]] = []
    internal_mentions: list[dict[str, Any]] = []

    for rel in md_files:
        full = repo_root / rel
        text = full.read_text(encoding="utf-8")
        in_fence = False
        for lineno, line in enumerate(text.splitlines(), 1):
            stripped = line.strip()
            if stripped.startswith("```"):
                in_fence = not in_fence
                continue

            # 1. Clickable Markdown links (skip fenced code blocks)
            if not in_fence:
                candidates: list[str] = []
                for m in INLINE_MD_LINK_RE.finditer(line):
                    candidates.append(m.group(1).strip().split()[0])
                m_ref = REF_MD_LINK_RE.match(line)
                if m_ref:
                    candidates.append(m_ref.group(1).strip("<>"))

                for raw_target in candidates:
                    if not raw_target or raw_target.startswith(("http://", "https://", "mailto:", "#")):
                        continue
                    target_no_frag = raw_target.split("#", 1)[0]
                    if not target_no_frag:
                        continue
                    total_relative_links += 1
                    resolved = (full.parent / target_no_frag).resolve()
                    try:
                        resolved_rel = resolved.relative_to(repo_root.resolve()).as_posix()
                    except ValueError:
                        broken_links.append(
                            {
                                "file": rel,
                                "line": lineno,
                                "target": raw_target,
                                "reason": "escapes_repo_root",
                            }
                        )
                        continue
                    exists = resolved.exists()
                    allowed = resolved_rel in allow_set or is_in_allowlist(resolved_rel, release_paths)
                    if not exists:
                        broken_links.append(
                            {
                                "file": rel,
                                "line": lineno,
                                "target": raw_target,
                                "resolved": resolved_rel,
                                "reason": "target_missing",
                            }
                        )
                    elif not allowed:
                        broken_links.append(
                            {
                                "file": rel,
                                "line": lineno,
                                "target": raw_target,
                                "resolved": resolved_rel,
                                "reason": "target_not_in_allowlist",
                            }
                        )
                    else:
                        valid_links.append(
                            {"file": rel, "line": lineno, "target": raw_target, "resolved": resolved_rel}
                        )

            # 2. Plain-text / YAML internal path mentions (advisory inventory)
            for m in INTERNAL_PATH_MENTION_RE.finditer(line):
                ref = m.group(0)
                if "<" in ref or ref.startswith("results/<"):
                    cls = "cli_placeholder"
                elif rel == "docs/RESEARCH.md" and ref == "tests/test_evals_multilingual.py":
                    cls = "external_upstream_ref"
                elif ref.startswith("docs/private") or ref == "CLAUDE.md":
                    cls = "private_path_mention"
                elif rel == "docs/PAPER.agent.md":
                    cls = "documented_work_repo_provenance"
                else:
                    cls = "other_internal_ref"
                internal_mentions.append(
                    {"file": rel, "line": lineno, "reference": ref, "classification": cls}
                )

    mention_by_file = collections.Counter(item["file"] for item in internal_mentions)
    mention_by_class = collections.Counter(item["classification"] for item in internal_mentions)
    return {
        "markdown_files_checked": md_files,
        "relative_links_total": total_relative_links,
        "relative_links_valid": len(valid_links),
        "broken_or_non_allowlisted_links": broken_links,
        "advisory_internal_path_mentions_total": len(internal_mentions),
        "advisory_mentions_by_file": dict(sorted(mention_by_file.items())),
        "advisory_mentions_by_class": dict(sorted(mention_by_class.items())),
        "advisory_private_path_mentions": [
            item for item in internal_mentions if item["classification"] == "private_path_mention"
        ],
    }


def audit_docx_archives(repo_root: pathlib.Path, tracked_files: list[str]) -> dict[str, Any]:
    """Inspect word/document.xml, docProps/core.xml, docProps/app.xml, and .rels inside all .docx files."""
    docx_files = [f for f in tracked_files if f.lower().endswith(".docx")]
    results: list[dict[str, Any]] = []
    totals = collections.Counter()

    meta_tags = ("dc:creator", "cp:lastModifiedBy", "dc:title", "dc:subject", "Company", "Manager", "Application")
    xml_targets = ("word/document.xml", "docProps/core.xml", "docProps/app.xml")

    for rel in docx_files:
        full = repo_root / rel
        entry: dict[str, Any] = {
            "file": rel,
            "xml_parts_scanned": [],
            "secrets": [],
            "personal_paths": [],
            "emails_non_synthetic": [],
            "emails_synthetic": [],
            "metadata": {},
            "external_link_hosts": [],
        }
        try:
            with zipfile.ZipFile(full) as zf:
                names = set(zf.namelist())
                for part in xml_targets:
                    if part not in names:
                        continue
                    entry["xml_parts_scanned"].append(part)
                    txt = zf.read(part).decode("utf-8", errors="replace")
                    scan = scan_text_content(f"{rel}!{part}", txt)
                    for key in ("secrets", "personal_paths", "emails_non_synthetic", "emails_synthetic"):
                        entry[key].extend(scan[key])
                        totals[key] += len(scan[key])
                    if part in ("docProps/core.xml", "docProps/app.xml"):
                        for tag in meta_tags:
                            m = re.search(rf"<{tag}[^>]*>([^<]+)</{tag}>", txt)
                            if not m:
                                continue
                            val = m.group(1).strip()
                            if not val:
                                continue
                            if tag == "Application":
                                entry["metadata"][f"{part}:{tag}"] = val
                            elif tag in ("dc:title", "dc:subject"):
                                entry["metadata"][f"{part}:{tag}"] = f"present(len={len(val)})"
                            elif val.lower() in GENERIC_DOCX_CREATORS:
                                entry["metadata"][f"{part}:{tag}"] = f"generic_placeholder({val})"
                            else:
                                entry["metadata"][f"{part}:{tag}"] = (
                                    f"[REDACTED_META:{tag}:{_short_hash(val)}]"
                                )
                                totals["non_generic_metadata"] += 1

                hosts: set[str] = set()
                for n in names:
                    if not n.endswith(".rels"):
                        continue
                    rtxt = zf.read(n).decode("utf-8", errors="replace")
                    for hm in re.finditer(r'Target="(https?://[^"]+|mailto:[^"]+|file:[^"]+)"', rtxt):
                        url = hm.group(1)
                        if url.startswith(("mailto:", "file:")):
                            hosts.add(url.split(":", 1)[0] + ":[REDACTED]")
                        else:
                            hosts.add(url.split("://", 1)[1].split("/", 1)[0])
                entry["external_link_hosts"] = sorted(hosts)
        except zipfile.BadZipFile:
            entry["error"] = "bad_zip_archive"
            totals["bad_zip"] += 1
        results.append(entry)

    return {
        "docx_count": len(docx_files),
        "totals": dict(totals),
        "archives": results,
    }


def audit_tests_emails(repo_root: pathlib.Path, tracked_files: list[str]) -> dict[str, Any]:
    """Explicitly inspect tests/ for real emails, synthetic emails, and decorator false-positive traps."""
    test_files = [f for f in tracked_files if f.startswith("tests/")]
    real_emails: list[dict[str, Any]] = []
    synthetic_emails: list[dict[str, Any]] = []
    decorator_traps: dict[str, int] = {}

    for rel in test_files:
        full = repo_root / rel
        if not full.is_file() or full.suffix.lower() in BINARY_SKIP_SUFFIXES:
            continue
        text = full.read_text(encoding="utf-8", errors="replace")
        scan = scan_text_content(rel, text)
        real_emails.extend(scan["emails_non_synthetic"])
        synthetic_emails.extend(scan["emails_synthetic"])
        # Check Python decorators like @pytest.mark.parametrize that naive diff scanners match as +@foo.bar
        dec_count = sum(
            1
            for line in text.splitlines()
            if re.match(r"^\s*@[A-Za-z0-9_]+\.[A-Za-z0-9_.]+\.[A-Za-z]{2,}", line)
        )
        if dec_count:
            decorator_traps[rel] = dec_count

    return {
        "test_files_scanned": len(test_files),
        "real_emails_count": len(real_emails),
        "synthetic_emails_count": len(synthetic_emails),
        "real_emails": real_emails,
        "synthetic_emails": synthetic_emails,
        "pytest_decorator_diff_false_positive_files": decorator_traps,
        "pytest_decorator_diff_false_positive_lines": sum(decorator_traps.values()),
    }


def audit_non_allowlisted_groups(
    repo_root: pathlib.Path,
    non_allow_files: list[str],
) -> dict[str, Any]:
    """Summarize risk indicators across non-allowlisted tracked file groups (strictly redacted)."""

    def _group(rel: str) -> str:
        if rel.startswith("docs/internal/"):
            return "docs/internal/"
        if rel.startswith("docs/external-research/"):
            return "docs/external-research/"
        if rel.startswith("docs/assets/"):
            return "docs/assets/ (non-paper)"
        if rel.startswith("docs/BRIEFING"):
            return "docs/BRIEFING*"
        if rel.startswith("docs/TOOL-GUIDE"):
            return "docs/TOOL-GUIDE*"
        if rel.startswith("docs/PAPER-DELIVERY"):
            return "docs/PAPER-DELIVERY*"
        if rel in ("CLAUDE.md", "docs/BOARD.md", "docs/METHODOLOGY.md", "docs/DECISION-BRIEF.md"):
            return rel
        if rel.startswith("dist/"):
            return "dist/"
        if rel.startswith("results/"):
            return "results/"
        if rel.startswith("tests/"):
            return "tests/"
        if rel.startswith("tools/"):
            return "tools/"
        return "other"

    group_files: dict[str, list[str]] = collections.defaultdict(list)
    for rel in non_allow_files:
        group_files[_group(rel)].append(rel)

    summary: dict[str, Any] = {}
    for grp in sorted(group_files):
        files = group_files[grp]
        ind_counts: collections.Counter[str] = collections.Counter()
        docx_cnt = 0
        jsonl_cnt = 0
        for rel in files:
            full = repo_root / rel
            if not full.is_file():
                continue
            if full.suffix.lower() == ".docx":
                docx_cnt += 1
                try:
                    with zipfile.ZipFile(full) as zf:
                        txt = "\n".join(
                            zf.read(n).decode("utf-8", errors="replace")
                            for n in ("word/document.xml", "docProps/core.xml", "docProps/app.xml")
                            if n in zf.namelist()
                        )
                except zipfile.BadZipFile:
                    txt = ""
            elif full.suffix.lower() in BINARY_SKIP_SUFFIXES:
                continue
            else:
                if full.suffix == ".jsonl":
                    jsonl_cnt += 1
                txt = full.read_text(encoding="utf-8", errors="replace")
            for ind_name, rx in NON_ALLOWLIST_RISK_INDICATORS.items():
                n = len(rx.findall(txt))
                if n:
                    ind_counts[ind_name] += n

        summary[grp] = {
            "file_count": len(files),
            "docx_count": docx_cnt,
            "jsonl_count": jsonl_cnt,
            "risk_indicators": dict(sorted(ind_counts.items())),
        }
    return summary


def audit_git_history(repo_root: pathlib.Path) -> dict[str, Any]:
    """Audit full git log -p --all diffs, deleted files, commit bodies, and identities (strictly redacted)."""
    # 1. Commit identities & date range
    log_meta = subprocess.check_output(
        [
            "git",
            "-C",
            str(repo_root),
            "log",
            "--all",
            "--format=%H\t%ad\t%an\t%ae\t%cn\t%ce",
            "--date=short",
        ],
        text=True,
    ).splitlines()

    dates: list[str] = []
    identity_counts: collections.Counter[tuple[str, str, str, str]] = collections.Counter()
    author_email_cats: collections.Counter[str] = collections.Counter()
    committer_email_cats: collections.Counter[str] = collections.Counter()

    for row in log_meta:
        parts = row.split("\t")
        if len(parts) < 6:
            continue
        _, date_str, an, ae, cn, ce = parts[:6]
        dates.append(date_str)
        ae_cls = classify_email(ae)
        ce_cls = classify_email(ce)
        author_email_cats[ae_cls["category"]] += 1
        committer_email_cats[ce_cls["category"]] += 1
        identity_counts[
            (
                redact_person_name(an),
                f"{ae_cls['redacted']} ({ae_cls['category']})",
                redact_person_name(cn),
                f"{ce_cls['redacted']} ({ce_cls['category']})",
            )
        ] += 1

    # 2. Commit message bodies (emails, paths, Co-authored-by trailers)
    bodies = subprocess.check_output(
        ["git", "-C", str(repo_root), "log", "--all", "--format=%B"],
        text=True,
        errors="replace",
    )
    coauthor_trailers: collections.Counter[str] = collections.Counter()
    commit_body_paths = 0
    commit_body_non_trailer_emails = 0
    for line in bodies.splitlines():
        if "co-authored-by:" in line.lower():
            m = re.search(r"<([^>]+)>", line)
            if m:
                cls = classify_email(m.group(1))
                coauthor_trailers[cls["category"]] += 1
            else:
                coauthor_trailers["malformed"] += 1
            continue
        for rx in PERSONAL_PATH_PATTERNS.values():
            if rx.search(line):
                commit_body_paths += 1
        for m in EMAIL_RE.finditer(line):
            if not is_synthetic_email(m.group(0)):
                commit_body_non_trailer_emails += 1

    # 3. Deleted files in history
    del_out = subprocess.check_output(
        [
            "git",
            "-C",
            str(repo_root),
            "-c",
            "core.quotepath=false",
            "log",
            "--all",
            "--diff-filter=D",
            "--summary",
            "--format=COMMIT %h %ad",
            "--date=short",
        ],
        text=True,
        errors="replace",
    )
    deleted_files: list[dict[str, str]] = []
    cur_commit = ""
    cur_date = ""
    for line in del_out.splitlines():
        if line.startswith("COMMIT "):
            bits = line.split()
            cur_commit = bits[1] if len(bits) > 1 else ""
            cur_date = bits[2] if len(bits) > 2 else ""
        elif line.strip().startswith("delete mode "):
            fname = line.strip().split(None, 3)[-1]
            deleted_files.append({"commit": cur_commit, "date": cur_date, "file": fname})

    # 4. Commits touching sensitive non-allowlisted directories
    sensitive_touch_counts: dict[str, int] = {}
    for target in (
        "docs/internal",
        "dist",
        "results",
        "docs/BRIEFING.md",
        "docs/TOOL-GUIDE.md",
        "docs/METHODOLOGY.md",
        "CLAUDE.md",
        "docs/BOARD.md",
        "docs/private",
    ):
        cnt = int(
            subprocess.check_output(
                ["git", "-C", str(repo_root), "rev-list", "--all", "--count", "--", target],
                text=True,
            ).strip()
        )
        sensitive_touch_counts[target] = cnt

    # 5. Full diff scan (git log -p --all) — strip leading +/- BEFORE regex scan!
    proc = subprocess.Popen(
        [
            "git",
            "-C",
            str(repo_root),
            "-c",
            "core.quotepath=false",
            "log",
            "-p",
            "--all",
            "--format=COMMIT %h %ad",
            "--date=short",
        ],
        stdout=subprocess.PIPE,
        text=True,
        errors="replace",
    )
    assert proc.stdout is not None
    diff_lines_scanned = 0
    diff_secrets: list[dict[str, Any]] = []
    diff_paths: list[dict[str, Any]] = []
    diff_emails_real: list[dict[str, Any]] = []
    diff_emails_syn: list[dict[str, Any]] = []
    naive_decorator_matches = 0
    commit_sha = ""
    cur_file = ""

    for raw_line in proc.stdout:
        if raw_line.startswith("COMMIT "):
            commit_sha = raw_line.split()[1]
            cur_file = ""
            continue
        if raw_line.startswith("+++ b/"):
            cur_file = raw_line[6:].strip()
            continue
        if raw_line.startswith("--- a/"):
            if not cur_file:
                cur_file = raw_line[6:].strip()
            continue
        if raw_line.startswith(("+++", "---")) or not raw_line.startswith(("+", "-")):
            continue

        diff_lines_scanned += 1
        if NAIVE_DIFF_DECORATOR_RE.match(raw_line):
            naive_decorator_matches += 1

        sign = raw_line[0]
        body = raw_line[1:]

        for kind, rx in SECRET_PATTERNS.items():
            for m in rx.finditer(body):
                diff_secrets.append(
                    {
                        "commit": commit_sha,
                        "sign": sign,
                        "file": cur_file,
                        "kind": kind,
                        "redacted": redact_secret(kind, m.group(0)),
                    }
                )
        for kind, rx in PERSONAL_PATH_PATTERNS.items():
            for m in rx.finditer(body):
                diff_paths.append(
                    {
                        "commit": commit_sha,
                        "sign": sign,
                        "file": cur_file,
                        "kind": kind,
                        "redacted": redact_path(kind, m.group(0)),
                    }
                )
        for m in EMAIL_RE.finditer(body):
            info = classify_email(m.group(0))
            rec = {
                "commit": commit_sha,
                "sign": sign,
                "file": cur_file,
                "category": info["category"],
                "redacted": info["redacted"],
            }
            if info.get("synthetic"):
                diff_emails_syn.append(rec)
            else:
                diff_emails_real.append(rec)

    proc.wait()

    return {
        "commits_total": len(log_meta),
        "date_range": {"earliest": min(dates) if dates else "", "latest": max(dates) if dates else ""},
        "author_email_categories": dict(sorted(author_email_cats.items())),
        "committer_email_categories": dict(sorted(committer_email_cats.items())),
        "identities_redacted": [
            {
                "commits": cnt,
                "author_name": an,
                "author_email": ae,
                "committer_name": cn,
                "committer_email": ce,
            }
            for (an, ae, cn, ce), cnt in identity_counts.most_common()
        ],
        "coauthor_trailers": dict(sorted(coauthor_trailers.items())),
        "commit_body_personal_paths": commit_body_paths,
        "commit_body_non_trailer_real_emails": commit_body_non_trailer_emails,
        "deleted_files": deleted_files,
        "commits_touching_sensitive_paths": sensitive_touch_counts,
        "diff_lines_scanned": diff_lines_scanned,
        "diff_secrets_count": len(diff_secrets),
        "diff_personal_paths_count": len(diff_paths),
        "diff_non_synthetic_emails_count": len(diff_emails_real),
        "diff_synthetic_emails_count": len(diff_emails_syn),
        "diff_naive_decorator_false_positives_avoided": naive_decorator_matches,
        "diff_secrets": diff_secrets[:50],
        "diff_personal_paths": diff_paths[:50],
        "diff_non_synthetic_emails": diff_emails_real[:50],
    }


# ---------------------------------------------------------------------------
# Report formatting (strictly redacted)
# ---------------------------------------------------------------------------


def render_markdown_summary(report: dict[str, Any]) -> str:
    mode = report["mode"]
    allow = report["allowlist"]
    links = report["allowlist_markdown_links"]
    lines = [
        "# OSS Audit Summary (Auto-Generated, Strictly Redacted)",
        "",
        f"- **Generated (UTC)**: `{report['generated_utc']}`",
        f"- **Mode**: `{mode}`",
        f"- **Allowlist source**: `scripts/release-public.sh` ({len(report['release_paths'])} entries -> {allow['files_total']} files)",
        f"- **Blocking allowlist verdict**: **{'PASS' if report['blocking_findings_total'] == 0 else 'FAIL'}** ({report['blocking_findings_total']} blocking finding(s))",
        "",
        "## Allowlisted Release Tree",
        "",
        f"- Text files scanned: {allow['text_files_scanned']} (binary skipped: {allow['binary_files_skipped']})",
        f"- Secrets: {len(allow['secrets'])}",
        f"- Personal home paths: {len(allow['personal_paths'])}",
        f"- Non-synthetic emails: {len(allow['emails_non_synthetic'])} (synthetic: {len(allow['emails_synthetic'])})",
        f"- Prohibited dirs/files: {len(report['prohibited_paths'])}",
        f"- Invalid fixture `source.origin`: {len(report['invalid_fixture_origins'])}",
        f"- Relative Markdown links: {links['relative_links_total']} total, {len(links['broken_or_non_allowlisted_links'])} broken/non-allowlisted",
        f"- Advisory plain-text/YAML internal path mentions: {links['advisory_internal_path_mentions_total']} ({links['advisory_mentions_by_class']})",
    ]

    if mode == "full":
        na = report["non_allowlisted"]
        dx = report["docx"]
        te = report["tests_email_inspection"]
        gh = report["git_history"]
        lines.extend(
            [
                "",
                "## Non-Allowlisted Tracked Files",
                "",
                f"- Files total: {na['files_total']} (text scanned: {na['text_files_scanned']}, binary skipped: {na['binary_files_skipped']})",
                f"- Secrets: {len(na['secrets'])} | Personal paths: {len(na['personal_paths'])} | Non-synthetic emails: {len(na['emails_non_synthetic'])}",
                "",
                "## DOCX XML Archives",
                "",
                f"- Archives scanned: {dx['docx_count']} | Totals: {dx['totals']}",
                "",
                "## `tests/` Email Inspection",
                "",
                f"- Test files scanned: {te['test_files_scanned']}",
                f"- Real emails: {te['real_emails_count']} | Synthetic emails: {te['synthetic_emails_count']}",
                f"- Pytest decorator false-positive trap lines (`@pytest.mark.*`): {te['pytest_decorator_diff_false_positive_lines']} across {len(te['pytest_decorator_diff_false_positive_files'])} files",
                "",
                "## Full Git History",
                "",
                f"- Commits scanned: {gh['commits_total']} ({gh['date_range']['earliest']} .. {gh['date_range']['latest']})",
                f"- Author email categories: {gh['author_email_categories']}",
                f"- Committer email categories: {gh['committer_email_categories']}",
                f"- `Co-authored-by` trailers: {gh['coauthor_trailers']}",
                f"- Deleted files in history: {len(gh['deleted_files'])}",
                f"- Diff lines scanned (+/-): {gh['diff_lines_scanned']}",
                f"- Diff secrets: {gh['diff_secrets_count']} | Diff personal paths: {gh['diff_personal_paths_count']} | Diff real emails: {gh['diff_non_synthetic_emails_count']}",
                f"- Naive `+@decorator` false positives avoided: {gh['diff_naive_decorator_false_positives_avoided']}",
            ]
        )

    return "\n".join(lines) + "\n"


def print_console_summary(report: dict[str, Any]) -> None:
    allow = report["allowlist"]
    links = report["allowlist_markdown_links"]
    print(f"[audit_oss] mode={report['mode']} allowlist_entries={len(report['release_paths'])} allowlist_files={allow['files_total']}")
    print(
        f"[audit_oss] allowlist: secrets={len(allow['secrets'])} "
        f"personal_paths={len(allow['personal_paths'])} "
        f"real_emails={len(allow['emails_non_synthetic'])} "
        f"synthetic_emails={len(allow['emails_synthetic'])} "
        f"prohibited={len(report['prohibited_paths'])} "
        f"bad_origins={len(report['invalid_fixture_origins'])} "
        f"broken_md_links={len(links['broken_or_non_allowlisted_links'])}"
    )
    if links["advisory_internal_path_mentions_total"]:
        print(
            f"[audit_oss] advisory: {links['advisory_internal_path_mentions_total']} plain-text/YAML "
            f"internal path mention(s) in allowlisted docs: {links['advisory_mentions_by_class']}"
        )

    if report["mode"] == "full":
        na = report["non_allowlisted"]
        dx = report["docx"]
        te = report["tests_email_inspection"]
        gh = report["git_history"]
        print(
            f"[audit_oss] non-allowlisted ({na['files_total']} files): "
            f"secrets={len(na['secrets'])} personal_paths={len(na['personal_paths'])} "
            f"real_emails={len(na['emails_non_synthetic'])} synthetic_emails={len(na['emails_synthetic'])}"
        )
        print(f"[audit_oss] docx ({dx['docx_count']} archives): totals={dx['totals']}")
        print(
            f"[audit_oss] tests/ email check ({te['test_files_scanned']} files): "
            f"real={te['real_emails_count']} synthetic={te['synthetic_emails_count']} "
            f"decorator_traps={te['pytest_decorator_diff_false_positive_lines']} "
            f"in {len(te['pytest_decorator_diff_false_positive_files'])} files"
        )
        print(
            f"[audit_oss] git history ({gh['commits_total']} commits, {gh['diff_lines_scanned']} diff lines): "
            f"diff_secrets={gh['diff_secrets_count']} diff_paths={gh['diff_personal_paths_count']} "
            f"diff_real_emails={gh['diff_non_synthetic_emails_count']} "
            f"deleted_files={len(gh['deleted_files'])} "
            f"author_emails={gh['author_email_categories']}"
        )

    verdict = "PASS" if report["blocking_findings_total"] == 0 else "FAIL"
    print(f"[audit_oss] verdict={verdict} (blocking_findings={report['blocking_findings_total']})")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def run_audit(repo_root: pathlib.Path, mode: str) -> dict[str, Any]:
    release_paths = parse_release_paths(repo_root)
    allow_files, missing_allow = expand_allowlist(repo_root, release_paths)
    allow_scan = scan_files(repo_root, allow_files)
    prohibited = check_prohibited_paths(repo_root, release_paths, allowlist_only=(mode == "allowlist-only"))
    bad_origins = check_fixture_origins(repo_root, allow_files)
    md_links = audit_allowlisted_markdown_links(repo_root, allow_files, release_paths)

    blocking = (
        len(allow_scan["secrets"])
        + len(allow_scan["personal_paths"])
        + len(allow_scan["emails_non_synthetic"])
        + len(prohibited)
        + len(bad_origins)
        + len(md_links["broken_or_non_allowlisted_links"])
    )

    report: dict[str, Any] = {
        "generated_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "mode": mode,
        "release_paths": release_paths,
        "missing_release_paths": missing_allow,
        "allowlist": allow_scan,
        "prohibited_paths": prohibited,
        "invalid_fixture_origins": bad_origins,
        "allowlist_markdown_links": md_links,
        "blocking_findings_total": blocking,
    }

    if mode == "full":
        tracked = git_ls_files(repo_root)
        non_allow_files = [f for f in tracked if not is_in_allowlist(f, release_paths)]
        non_allow_scan = scan_files(repo_root, non_allow_files)
        non_allow_groups = audit_non_allowlisted_groups(repo_root, non_allow_files)
        docx_report = audit_docx_archives(repo_root, tracked)
        tests_email = audit_tests_emails(repo_root, tracked)
        git_history = audit_git_history(repo_root)

        # Hard secrets anywhere in tracked files or git diffs also block even in --full mode.
        hard_secret_extra = (
            len(non_allow_scan["secrets"])
            + docx_report["totals"].get("secrets", 0)
            + git_history["diff_secrets_count"]
        )
        report["tracked_files_total"] = len(tracked)
        report["non_allowlisted"] = non_allow_scan
        report["non_allowlisted_groups"] = non_allow_groups
        report["docx"] = docx_report
        report["tests_email_inspection"] = tests_email
        report["git_history"] = git_history
        report["blocking_findings_total"] = blocking + hard_secret_extra

    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Strictly redacted Pre-OSS security, secret, PII, and allowlist auditor."
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--allowlist-only",
        action="store_true",
        help="Audit ONLY files inside RELEASE_PATHS from scripts/release-public.sh (default; CI gate).",
    )
    mode_group.add_argument(
        "--full",
        action="store_true",
        help="Audit allowlisted files, non-allowlisted tracked files, DOCX XML, tests/ emails, and full git history.",
    )
    parser.add_argument("--repo-root", type=pathlib.Path, default=None, help="Repository root path.")
    parser.add_argument("--json-out", type=pathlib.Path, default=None, help="Write redacted JSON report to path.")
    parser.add_argument("--md-out", type=pathlib.Path, default=None, help="Write redacted Markdown summary to path.")
    args = parser.parse_args(argv)

    repo_root = (args.repo_root or pathlib.Path(__file__).resolve().parent.parent).resolve()
    mode = "full" if args.full else "allowlist-only"

    try:
        report = run_audit(repo_root, mode)
    except Exception as exc:
        print(f"[audit_oss] ERROR: {exc}", file=sys.stderr)
        return 2

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if args.md_out:
        args.md_out.parent.mkdir(parents=True, exist_ok=True)
        args.md_out.write_text(render_markdown_summary(report), encoding="utf-8")

    print_console_summary(report)
    return 1 if report["blocking_findings_total"] > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
