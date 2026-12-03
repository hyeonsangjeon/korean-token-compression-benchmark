"""Caveman-style telegraphic compressor and orthogonal output-protocol directives.

    python -m src.compressors.caveman data/public
    python -m src.compressors.caveman data/public --check

Pure Python standard library, deterministic, zero-ML, CPU-only.

Two orthogonal axes (kept strictly separate so input and output interventions
never confound each other):

1. **Input-side tool-output compression** (`CavemanCompressor`, registered as
   `caveman_lite`, `caveman_full`, `caveman_ultra`):
   - `caveman_lite` (strength 1): lossless-leaning telegraphic cleanup. Strips
     English/Korean conversational filler, pleasantries, and hedges; collapses
     redundant whitespace/markdown decoration; removes empty log/prose filler
     lines; compacts JSON whitespace. Strictly preserves fenced code blocks,
     inline code, file paths, `file:line` references, numbers, and JSON keys.
   - `caveman_full` (strength 2): builds cumulatively on `lite`. Strips English
     articles/auxiliaries/filler relatives and Korean polite/verbose endings &
     redundant connectives inside natural-language prose lines/strings while
     protecting fenced code blocks, inline code, JSON keys, identifiers, file
     paths, and line numbers. Compresses prose JSON string values (>= 24 chars)
     and verbose log messages while keeping timestamps/severity/error IDs.
   - `caveman_ultra` (strength 3, `lossy=True`): builds cumulatively on `full`.
     Additionally strips prose comments/explanations, drops non-essential JSON
     descriptive fields and aggressively truncates long prose values, and drops
     INFO/DEBUG/TRACE log chatter. Designed to probe the Korean vs English
     quality and `reference_integrity` (`dangling_rate`) cliff alongside
     `structural_l4`..`l6`.

2. **Output-side terse response protocols** (`PROMPT_PROTOCOLS` and
   `apply_prompt_protocol`):
   - `standard`: byte-for-byte identical system prompt (`cache_prefix_modified=False`).
   - `caveman_output_lite` / `caveman_output_full` / `caveman_output_ultra`:
     bilingual (`en`/`ko`) response-style directives appended to the system
     prompt (`cache_prefix_modified=True`, reporting exact `system_delta_bytes`
     to document H4 prompt-cache prefix impact).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from .base import CompressionResult, register

LEVELS: tuple[str, ...] = ("lite", "full", "ultra")
STRENGTH_BY_LEVEL: dict[str, int] = {"lite": 1, "full": 2, "ultra": 3}
LEVEL_BY_STRENGTH: dict[int, str] = {v: k for k, v in STRENGTH_BY_LEVEL.items()}

DEFAULT_PROMPT_PROTOCOL = "standard"

# ---------------------------------------------------------------------------
# Output-side terse response protocols (orthogonal to input compression)
# ---------------------------------------------------------------------------

PROMPT_PROTOCOLS: dict[str, dict[str, str]] = {
    "standard": {
        "en": "",
        "ko": "",
    },
    "caveman_output_lite": {
        "en": (
            "Response style (terse): Be concise and drop filler or pleasantries. "
            "Preserve exact required output headers, file:line citations, quoted "
            "code anchors, or runnable code blocks."
        ),
        "ko": (
            "응답 스타일(간결): 인사말과 군더더기를 빼고 핵심만 짧게 답한다. "
            "요구된 출력 머리말, 파일:라인 표기, 인용 코드 근거, 실행 가능한 "
            "코드 블록은 그대로 유지한다."
        ),
    },
    "caveman_output_full": {
        "en": (
            "Response style (telegraphic): Drop articles, filler, and pleasantries. "
            "Use bare fragments only while preserving required output format, exact "
            "file:line citations, code anchors, or runnable code."
        ),
        "ko": (
            "응답 스타일(전보체): 군더더기·서술어미·접속사를 줄여 짧은 구 단위로만 "
            "답한다. 요구된 출력 형식, 정확한 파일:라인 표기, 코드 근거, 실행 가능한 "
            "코드는 그대로 유지한다."
        ),
    },
    "caveman_output_ultra": {
        "en": (
            "Response style (minimal tokens): Output bare symbols, fragments, or "
            "code only. Zero prose explanation beyond required format."
        ),
        "ko": (
            "응답 스타일(최소 토큰): 기호·핵심 단편·코드만 출력한다. "
            "요구된 출력 형식 외 설명 문장은 쓰지 않는다."
        ),
    },
}


def apply_prompt_protocol(
    system: str,
    lang: str,
    protocol: str = DEFAULT_PROMPT_PROTOCOL,
) -> tuple[str, dict[str, Any]]:
    """Apply an output-side response-style protocol to a system prompt.

    Returns ``(updated_system, meta)`` where ``meta`` records:
      - ``protocol``: protocol identifier
      - ``lang``: resolved directive language (``"ko"`` or ``"en"``)
      - ``system_delta_bytes``: UTF-8 byte delta added to the system prompt
      - ``cache_prefix_modified``: ``False`` for ``"standard"``, ``True`` when
        the system prompt text is modified (H4 cache-prefix impact marker)
    """
    if protocol not in PROMPT_PROTOCOLS:
        known = ", ".join(sorted(PROMPT_PROTOCOLS))
        raise ValueError(f"Unknown prompt_protocol {protocol!r}. Allowed: {known}")

    resolved_lang = "ko" if (lang or "").lower().startswith("ko") else "en"
    directive = PROMPT_PROTOCOLS[protocol][resolved_lang]

    if protocol == DEFAULT_PROMPT_PROTOCOL or not directive:
        return system, {
            "protocol": protocol,
            "lang": resolved_lang,
            "system_delta_bytes": 0,
            "cache_prefix_modified": False,
        }

    updated = f"{system}\n\n{directive}" if system else directive
    delta = _blen(updated) - _blen(system)
    return updated, {
        "protocol": protocol,
        "lang": resolved_lang,
        "system_delta_bytes": delta,
        "cache_prefix_modified": updated != system,
    }


# ---------------------------------------------------------------------------
# Helpers & protection patterns
# ---------------------------------------------------------------------------

def _blen(text: str) -> int:
    return len(text.encode("utf-8"))


def _never_expand(candidate: str, previous: str) -> str:
    return candidate if _blen(candidate) <= _blen(previous) else previous


# Protected spans masked before prose regexes run (longest/broadest first).
_PROTECTED_PATTERNS: tuple[re.Pattern[str], ...] = (
    # Fenced code blocks
    re.compile(r"```[^\n]*\n[\s\S]*?(?:```|\Z)"),
    # Inline code spans
    re.compile(r"`[^`\n]+`"),
    # URLs
    re.compile(r"https?://[^\s<>)\"']+"),
    # file:line references (with optional range or column)
    re.compile(r"(?<![A-Za-z0-9_])[A-Za-z0-9_./\\-]+\.[A-Za-z][A-Za-z0-9]{0,5}:\d+(?:[-~]\d+|:\d+)?"),
    # File / URI paths containing at least one slash
    re.compile(
        r"(?<![A-Za-z0-9_])(?:/[A-Za-z0-9_.-]+)+(?:\?[^\s)'\"]*)?"
        r"|(?<![A-Za-z0-9_])[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+"
    ),
    # key=value pairs (e.g., page=4, stage=extract, batch=32)
    re.compile(r"(?<![A-Za-z0-9_])[A-Za-z_][A-Za-z0-9_.-]*=[^\s,;)\"]+"),
    # Short function calls (e.g., fetch_chunk(), parse_size("5mb"))
    re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*\([^()\n]{0,40}\)"),
    # Dotted code identifiers (e.g., resp.body, upload.max, json.loads)
    re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]+)+\b"),
    # snake_case identifiers (e.g., per_page, retry_after_ms)
    re.compile(r"\b[A-Za-z][A-Za-z0-9]*_[A-Za-z0-9_]+\b"),
    # CamelCase / PascalCase identifiers (e.g., ValueError, JSONDecodeError, KiB)
    re.compile(r"\b(?:[A-Z][a-z]+[A-Z][A-Za-z0-9]*|[a-z]+[A-Z][A-Za-z0-9]*)\b"),
    # ALL_CAPS tokens / units / HTTP methods / severity names (e.g., KB, GET, UTC)
    re.compile(r"\b[A-Z][A-Z0-9_]{1,}\b"),
)


def _choose_sentinel(text: str) -> str:
    base = "\x00CV"
    while base in text:
        base += "X"
    return base


def _mask_protected(text: str) -> tuple[str, list[str], str]:
    sentinel = _choose_sentinel(text)
    slots: list[str] = []

    def _stash(match: re.Match[str]) -> str:
        idx = len(slots)
        slots.append(match.group(0))
        return f"{sentinel}{idx}\x00"

    masked = text
    for pattern in _PROTECTED_PATTERNS:
        masked = pattern.sub(_stash, masked)
    return masked, slots, sentinel


def _unmask_protected(text: str, slots: list[str], sentinel: str) -> str:
    if not slots:
        return text
    token_re = re.compile(re.escape(sentinel) + r"(\d+)\x00")
    # Unmask repeatedly in case an outer span ever wrapped an inner sentinel.
    prev = None
    cur = text
    while cur != prev:
        prev = cur
        cur = token_re.sub(lambda m: slots[int(m.group(1))], cur)
    return cur


# Stack-trace line detection (preserved at lite & full).
_STACK_TRACE_HEAD_RE = re.compile(r"^Traceback \(most recent call last\):\s*$")
_STACK_TRACE_FILE_RE = re.compile(r'^\s+File ".*", line \d+')
_STACK_TRACE_AT_RE = re.compile(r"^\s+at\s+\S+\([^)]+:\d+\)")
_STACK_TRACE_EXC_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.]*(?:Error|Exception|Warning):")

# Decorative markdown divider / emphasis
_MD_DIVIDER_RE = re.compile(r"^\s*(?:[-*_]\s*){3,}$")
_MD_BOLD_RE = re.compile(r"\*\*([^*\n]+?)\*\*")
_MD_ITALIC_STAR_RE = re.compile(r"(?<!\*)\*([^*\n]+?)\*(?!\*)")
_MULTI_SPACE_RE = re.compile(r"[ \t]{2,}")
_MULTI_BLANK_RE = re.compile(r"\n{3,}")
_SPACE_BEFORE_PUNCT_RE = re.compile(r" +([,.;:!?])")
_DUP_PUNCT_RE = re.compile(r"([,;:])(?:\s*[,;:])+")
_LEAD_PUNCT_RE = re.compile(r"(?m)^([ \t]*)[,;:]+\s+")


# ---------------------------------------------------------------------------
# Level 1 (lite): conversational filler / pleasantry / hedge cleanup
# ---------------------------------------------------------------------------

_EN_LITE_PHRASES: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pat, re.IGNORECASE), repl)
    for pat, repl in (
        (r"\bplease\s+(?:be\s+aware|note)\s+that\b[,:]?\s*", ""),
        (r"\bkindly\s+note\s+that\b[,:]?\s*", ""),
        (r"\bit\s+(?:is\s+worth|should\s+be)\s+not(?:ing|ed)\s+that\b[,:]?\s*", ""),
        (r"\bit\s+is\s+worth\s+noting\b[,:]?\s*", ""),
        (r"\bas\s+a\s+matter\s+of\s+fact\b[,:]?\s*", ""),
        (r"\bfor\s+what\s+it\s+is\s+worth\b[,:]?\s*", ""),
        (r"\bneedless\s+to\s+say\b[,:]?\s*", ""),
        (r"\bas\s+(?:mentioned|noted|stated)\s+above\b[,:]?\s*", ""),
        (r"\bas\s+(?:shown|described|listed)\s+below\b[,:]?\s*", ""),
        (r"\bas\s+you\s+can\s+see\b[,:]?\s*", ""),
        (r"\bplease\s+find\s+below\b[,:]?\s*", ""),
        (r"\bat\s+the\s+end\s+of\s+the\s+day\b[,:]?\s*", ""),
        (r"\bat\s+this\s+point\s+in\s+time\b", "now"),
        (r"\bat\s+this\s+time\b", "now"),
        (r"\bdue\s+to\s+the\s+fact\s+that\b", "because"),
        (r"\bin\s+spite\s+of\s+the\s+fact\s+that\b", "although"),
        (r"\bfor\s+the\s+purpose\s+of\b", "for"),
        (r"\bin\s+order\s+to\b", "to"),
        (r"\bin\s+the\s+event\s+that\b", "if"),
        (r"\bprior\s+to\b", "before"),
        (r"\bsubsequent\s+to\b", "after"),
        (r"\ba\s+large\s+number\s+of\b", "many"),
        (r"\bwith\s+(?:respect|regard)\s+to\b", "on"),
        (r"\bin\s+terms\s+of\b", "on"),
        (r"\bfor\s+(?:example|instance)\b,?", "e.g."),
        (r"\bsuch\s+as\b", "e.g."),
        (r"\bin\s+other\s+words\b[,:]?\s*", ""),
        (r"\bthat\s+is\s+to\s+say\b[,:]?\s*", ""),
        (r"\bjust\s+to\s+clarify\b[,:]?\s*", ""),
        (r"\bto\s+be\s+honest\b[,:]?\s*", ""),
        (r"\bone\s+more\s+thing\b[,:]?\s*", ""),
        (r"\bthank\s+you\s+for\b", ""),
        (r"\bthanks\s+for\b", ""),
        (r"\bfeel\s+free\s+to\b\s*", ""),
        (r"\bhope\s+this\s+helps\b[.!]?\s*", ""),
        (r"\buntil\s+now\b", "before"),
        (r"\bfrom\s+now\s+on\b", "now"),
        (r"\bin\s+fact\b,?\s*", ""),
        (r"\bof\s+course\b,?\s*", ""),
        (r"\bat\s+all\b", ""),
        (
            r"\b(?:basically|actually|essentially|literally|certainly|"
            r"obviously|clearly|simply|noticeably|entirely|perfectly|"
            r"really|quite|somewhat)\b,?\s*",
            "",
        ),
    )
)

_KO_LITE_PHRASES: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pat), repl)
    for pat, repl in (
        (r"참고로\s*말씀드리(?:면|자면)[,:]?\s*", ""),
        (r"(?:결론적으로|간단히)\s*말씀드리(?:면|자면)[,:]?\s*", ""),
        (r"(?:위에서\s*언급한|앞서\s*말씀드린|말씀드린)\s*바와\s*같이[,]?\s*", ""),
        (r"확인해\s*보시기\s*바랍니다\.?", "확인"),
        (r"확인하시기\s*바랍니다\.?", "확인"),
        (r"확인\s*부탁드립니다\.?", "확인"),
        (r"참고하시기\s*바랍니다\.?", "참고"),
        (r"참고\s*부탁드립니다\.?", "참고"),
        (r"주의하시기\s*바랍니다\.?", "주의"),
        (r"(?:다음|아래)과\s*같습니다\.?", ""),
        (r"한\s*가지\s*덧붙이면[,]?\s*", ""),
        (r"덧붙이면[,]?\s*", ""),
        (r"참고로[,]?\s*", ""),
        (r"말씀드리(?:면|자면)[,:]?\s*", ""),
        (r"안녕하세요[.,!]?\s*", ""),
        (r"감사합니다[.,!]?\s*", ""),
        (r"부탁드립니다[.,!]?\s*", ""),
        (r"알려드립니다[.,!]?\s*", ""),
        (r"안내드립니다[.,!]?\s*", ""),
        (r"지금까지는", "기존"),
        (r"앞으로는", "향후"),
        (
            r"(?:^|(?<=\s))(?:기본적으로|사실상|실제로|단순히|확실히|"
            r"분명히|어쨌든|아무튼|일단|우선|한편으로는|눈에\s*띄게|"
            r"완전히|아무런|그냥|결국|오히려)[,]?(?=\s|$)",
            "",
        ),
    )
)

# ---------------------------------------------------------------------------
# Level 2 (full): telegraphic prose compression (EN + KO)
# ---------------------------------------------------------------------------

# English articles, copulas, auxiliaries, and filler relatives/connectives.
# Preserves negation (not, no, never, cannot, must) and content words.
_EN_FULL_STOPWORDS_RE = re.compile(
    r"\b(?:"
    r"the|an|a|"
    r"is|are|was|were|be|been|being|"
    r"has|have|had|do|does|did|"
    r"will|would|should|could|might|shall|"
    r"that|which|who|whom|whose|"
    r"there|this|these|those|"
    r"it|its|we|our|us|you|your|they|their|them|"
    r"also|furthermore|moreover|additionally|however|therefore|"
    r"consequently|meanwhile|already|still"
    r")\b",
    re.IGNORECASE,
)

# Korean redundant connectives & discourse adverbials (preserves negation).
_KO_FULL_CONNECTIVES_RE = re.compile(
    r"(?:^|(?<=\s))(?:"
    r"그리고|또한|따라서|그러나|하지만|그런데|그러므로|그래서|"
    r"반면에|한편|게다가|더불어|아울러|특히|주로|대체로|보통|대부분|"
    r"매우|아주|상당히|굉장히|너무|더욱|점점|계속|함께|같이|다시|"
    r"이미|아직|바로|직접|스스로|서로|모두|각각|전부|항상|늘|매번"
    r")[,]?(?=\s|$)"
)

# Standalone spaced Korean particles (common in mixed KO+EN technical prose,
# e.g. `page 는 1부터`, `ValueError 를 발생`).
_KO_SPACED_PARTICLE_RE = re.compile(r"(?<=\S) (?:은|는|이|가|을|를|의)(?= )")

# Korean verbose polite & declarative endings -> concise stem/noun form.
_KO_FULL_ENDINGS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pat), repl)
    for pat, repl in (
        # Verbose modal/recommendation phrases
        (r"하는\s*것이\s*좋(?:습니다|다)(?=[.,!?\s]|$)", "권장"),
        (r"하는\s*편이\s*좋(?:습니다|다)(?=[.,!?\s]|$)", "권장"),
        (r"할\s*수\s*있어야\s*하(?:ㅂ니다|ㄴ다|기\s*때문이다|기\s*때문입니다)", "가능 필수"),
        (r"할\s*수\s*있(?:습니다|다)(?=[.,!?\s]|$)", "가능"),
        (r"할\s*수\s*없(?:습니다|다)(?=[.,!?\s]|$)", "불가"),
        (r"할\s*필요가\s*있(?:습니다|다)(?=[.,!?\s]|$)", "필요"),
        (r"할\s*필요가\s*없(?:습니다|다)(?=[.,!?\s]|$)", "불필요"),
        (r"해야\s*(?:합니다|한다)(?=[.,!?\s]|$)", "필수"),
        # Polite verb/adjective endings -> stem/noun form
        (r"([가-힣]+)하(?:시기\s*바랍니다|십시오|세요|셔야\s*합니다)(?=[.,!?\s]|$)", r"\1"),
        (r"([가-힣]+)해\s*(?:주시기\s*바랍니다|주십시오|주세요|보세요)(?=[.,!?\s]|$)", r"\1"),
        (r"([가-힣]+)(?:합니다|했습니다|됩니다|되었습니다|됐습니다|입니다|였습니다|이었습니다)(?=[.,!?\s]|$)", r"\1"),
        # Common -습니다 / plain declarative endings -> compact noun form
        (r"있(?:습니다|다)(?=[.,!?\s]|$)", "있음"),
        (r"없(?:습니다|다)(?=[.,!?\s]|$)", "없음"),
        (r"않(?:습니다|는다|다)(?=[.,!?\s]|$)", "않음"),
        (r"같(?:습니다|다)(?=[.,!?\s]|$)", "같음"),
        (r"다릅니다(?=[.,!?\s]|$)", "다름"),
        (r"좋습니다(?=[.,!?\s]|$)", "좋음"),
        (r"많습니다(?=[.,!?\s]|$)", "많음"),
        (r"못(?:합니다|한다)(?=[.,!?\s]|$)", "불가"),
        # Plain declarative -한다/-했다/-된다/-이다 -> stem/noun form
        (r"([가-힣]{2,})(?:시킨다|시켰다|합니다|한다|했다|된다|되었다|됐다)(?=[.,!?\s]|$)", r"\1"),
        (r"([가-힣]{2,})(?:이었다|였다|이다)(?=[.,!?\s]|$)", r"\1"),
        (r"기\s*때문(?:입니다|이다)(?=[.,!?\s]|$)", " 때문"),
        (r"때문(?:입니다|이다)(?=[.,!?\s]|$)", "때문"),
        (r"것(?:입니다|이다)(?=[.,!?\s]|$)", "것"),
        (r"뿐(?:입니다|이다)(?=[.,!?\s]|$)", "뿐"),
        (r"탓(?:이었다|입니다|이다)(?=[.,!?\s]|$)", "탓"),
        # Verbose postpositions / connectors
        (r"에\s*대해(?:서는|서|)?(?=\s)", "관련"),
        (r"에\s*대한(?=\s)", "관련"),
        (r"의\s*경우(?:에는|는)?(?=\s)", "시"),
        (r"통해(?:서)?(?=\s)", "로"),
        (r"위해(?:서)?(?=\s)", "용"),
        (r"있기\s*때문에(?=\s)", "있어"),
        (r"하기\s*때문에(?=\s)", "해"),
    )
)

# ---------------------------------------------------------------------------
# Level 3 (ultra, lossy): aggressive telegraphic fragments & drops
# ---------------------------------------------------------------------------

_EN_ULTRA_DROP_RE = re.compile(
    r"\b(?:of|for|to|in|on|at|by|with|from|into|onto|upon|about|around|"
    r"through|during|while|when|where|as|than|then|so|but|and|or)\b",
    re.IGNORECASE,
)

# Parenthetical prose commentary (>= 12 chars, not immediately attached to an
# identifier like `fn(...)`).
_PROSE_PAREN_RE = re.compile(r"(?<=\s)\([^()\n]{12,}\)")

# JSON keys safe to protect from prose rewriting at lite/full
_PROTECTED_JSON_KEYS = frozenset({
    "file", "path", "module", "function", "signature", "snippet", "code",
    "call", "id", "version", "url", "uri", "endpoint", "timestamp",
    "captured_on", "severity", "tool", "result", "expected",
})

# Non-essential descriptive JSON fields dropped in caveman_ultra (lossy)
_ULTRA_DROP_JSON_KEYS = frozenset({
    "note", "notes", "hint", "hints", "description", "comment", "comments",
    "explanation", "captured_on", "source", "version", "title", "target",
})

# Code-like markers used to avoid mangling code snippets embedded in JSON strings
_CODE_LIKE_MARKERS = (
    "def ", "class ", "import ", "return ", "SELECT ", "except:", "raise ",
    "->", "=>", "::", "==", "!=", "<=", ">=", 'f"', "f'",
)

# Structured log line prefix parser
_LOG_PREFIX_RE = re.compile(
    r"^(?P<ts>(?:\[\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?Z?\]"
    r"|\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?Z?)\s+)?"
    r"(?P<sev>FATAL|CRITICAL|ERROR|WARNING|WARN|INFO|DEBUG|TRACE)\b"
    r"(?P<sep>\s+)"
    r"(?P<comp>[A-Za-z0-9_./-]+:\s*)?"
    r"(?P<msg>.*)$"
)
_ULTRA_CHATTER_SEVERITIES = frozenset({"INFO", "DEBUG", "TRACE"})


def _cleanup_spacing(text: str) -> str:
    text = _MULTI_SPACE_RE.sub(" ", text)
    text = _SPACE_BEFORE_PUNCT_RE.sub(r"\1", text)
    text = _DUP_PUNCT_RE.sub(r"\1", text)
    text = _LEAD_PUNCT_RE.sub(r"\1", text)
    lines = [ln.rstrip() for ln in text.split("\n")]
    return "\n".join(lines).strip()


def _is_stack_trace_line(line: str, prev_was_file_frame: bool) -> tuple[bool, bool]:
    if _STACK_TRACE_HEAD_RE.match(line) or _STACK_TRACE_AT_RE.match(line) or _STACK_TRACE_EXC_RE.match(line):
        return True, False
    if _STACK_TRACE_FILE_RE.match(line):
        return True, True
    if prev_was_file_frame and line.startswith(("    ", "\t")):
        return True, False
    return False, False


def _compress_prose_segment_lite(segment: str, *, strip_markdown: bool = False) -> str:
    masked, slots, sentinel = _mask_protected(segment)
    out = masked
    if strip_markdown:
        out = _MD_BOLD_RE.sub(r"\1", out)
        out = _MD_ITALIC_STAR_RE.sub(r"\1", out)
    for rx, repl in _EN_LITE_PHRASES:
        out = rx.sub(repl, out)
    for rx, repl in _KO_LITE_PHRASES:
        out = rx.sub(repl, out)
    out = _cleanup_spacing(out)
    out = _unmask_protected(out, slots, sentinel)
    return _never_expand(out, segment)


def _compress_prose_segment_full(segment: str) -> str:
    masked, slots, sentinel = _mask_protected(segment)
    out = masked
    out = _EN_FULL_STOPWORDS_RE.sub("", out)
    out = _KO_FULL_CONNECTIVES_RE.sub("", out)
    out = _KO_SPACED_PARTICLE_RE.sub(" ", out)
    for rx, repl in _KO_FULL_ENDINGS:
        out = rx.sub(repl, out)
    out = _cleanup_spacing(out)
    out = _unmask_protected(out, slots, sentinel)
    return _never_expand(out, segment)


def _truncate_telegraphic(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    cut = text[:max_chars].rstrip(" .,;:-")
    # Prefer cutting on a space boundary if it keeps at least half the budget
    sp = cut.rfind(" ")
    if sp >= max_chars // 2:
        cut = cut[:sp].rstrip(" .,;:-")
    candidate = cut + ".."
    return _never_expand(candidate, text)


def _compress_prose_segment_ultra(segment: str, max_chars: int | None = None) -> str:
    masked, slots, sentinel = _mask_protected(segment)
    out = masked
    out = _PROSE_PAREN_RE.sub("", out)
    out = _EN_ULTRA_DROP_RE.sub("", out)
    # Also drop residual standalone Korean particles when surrounded by spaces
    out = re.sub(r"(?<=\S) (?:에서|으로|로|와|과|도|만|부터|까지)(?= )", " ", out)
    out = _cleanup_spacing(out)
    out = _unmask_protected(out, slots, sentinel)
    if max_chars is not None and len(out) > max_chars:
        # Avoid slicing inside a fenced code block
        if "```" not in out:
            out = _truncate_telegraphic(out, max_chars)
    return _never_expand(out, segment)


def _compress_text_lite(text: str) -> tuple[str, list[str]]:
    rules: list[str] = []
    norm = text.replace("\r\n", "\n").replace("\r", "\n")

    # Split around fenced code blocks so code blocks stay byte-identical.
    fence_re = re.compile(r"(```[^\n]*\n[\s\S]*?(?:```|\Z))")
    parts = fence_re.split(norm)

    out_parts: list[str] = []
    for part in parts:
        if not part:
            continue
        if part.startswith("```"):
            out_parts.append(part)
            continue

        lines_out: list[str] = []
        prev_was_file = False
        for line in part.split("\n"):
            is_trace, is_file = _is_stack_trace_line(line, prev_was_file)
            prev_was_file = is_file
            if is_trace:
                lines_out.append(line.rstrip())
                continue
            if _MD_DIVIDER_RE.match(line):
                continue
            stripped = line.strip()
            if not stripped:
                lines_out.append("")
                continue
            cleaned = _compress_prose_segment_lite(stripped, strip_markdown=True)
            if cleaned:
                lines_out.append(cleaned)

        chunk = "\n".join(lines_out)
        chunk = _MULTI_BLANK_RE.sub("\n\n", chunk)
        out_parts.append(chunk)

    candidate = "".join(out_parts).strip("\n")
    out = _never_expand(candidate, text)
    if out != text:
        rules.append("prose_lite")
    return out, rules


def _compress_text_full(lite_text: str) -> tuple[str, list[str]]:
    rules: list[str] = []
    fence_re = re.compile(r"(```[^\n]*\n[\s\S]*?(?:```|\Z))")
    parts = fence_re.split(lite_text)

    out_parts: list[str] = []
    for part in parts:
        if not part:
            continue
        if part.startswith("```"):
            out_parts.append(part)
            continue

        lines_out: list[str] = []
        prev_was_file = False
        for line in part.split("\n"):
            is_trace, is_file = _is_stack_trace_line(line, prev_was_file)
            prev_was_file = is_file
            if is_trace:
                lines_out.append(line)
                continue
            stripped = line.strip()
            if not stripped:
                continue  # collapse blank lines in telegraphic full mode
            lines_out.append(_compress_prose_segment_full(stripped))

        out_parts.append("\n".join(lines_out))

    candidate = "\n".join(p for p in out_parts if p)
    out = _never_expand(candidate, lite_text)
    if out != lite_text:
        rules.append("prose_full")
    return out, rules


def _compress_text_ultra(full_text: str) -> tuple[str, list[str]]:
    rules: list[str] = []
    fence_re = re.compile(r"(```[^\n]*\n[\s\S]*?(?:```|\Z))")
    parts = fence_re.split(full_text)

    out_parts: list[str] = []
    for part in parts:
        if not part:
            continue
        if part.startswith("```"):
            # Strip standalone prose comment lines inside fenced code at ultra
            kept_code = [
                ln for ln in part.split("\n")
                if not re.match(r"^\s*#(?!\!)", ln)
            ]
            out_parts.append(_never_expand("\n".join(kept_code), part))
            continue

        lines_out: list[str] = []
        prev_was_file = False
        for line in part.split("\n"):
            is_trace, is_file = _is_stack_trace_line(line, prev_was_file)
            prev_was_file = is_file
            if is_trace:
                lines_out.append(line)
                continue
            stripped = line.strip()
            if not stripped:
                continue
            # Drop prose comment lines starting with `#` or `//`
            if re.match(r"^(?:#(?!\!)|//)\s+", stripped):
                continue
            # Aggressively shorten long prose paragraphs to telegraphic fragment
            compressed = _compress_prose_segment_ultra(stripped, max_chars=96)
            if compressed:
                lines_out.append(compressed)

        out_parts.append("\n".join(lines_out))

    candidate = "\n".join(p for p in out_parts if p)
    out = _never_expand(candidate, full_text)
    if out != full_text:
        rules.append("prose_ultra_lossy")
    return out, rules


# ---------------------------------------------------------------------------
# JSON compression (valid JSON preserved across all 3 levels)
# ---------------------------------------------------------------------------

def _is_prose_string(value: str, key: str | None = None, min_len: int = 24) -> bool:
    if key is not None and key.lower() in _PROTECTED_JSON_KEYS:
        return False
    if len(value) < min_len:
        return False
    stripped = value.strip()
    if not stripped or " " not in stripped:
        return False
    # Skip leading-indented code snippets
    if value.startswith(("  ", "\t")):
        return False
    # Skip URLs and pure paths
    if stripped.startswith(("http://", "https://", "/", "./", "../")):
        return False
    # Skip code-like expressions
    if any(marker in value for marker in _CODE_LIKE_MARKERS):
        return False
    if stripped.startswith(("{", "[", "<")) and stripped.endswith(("}", "]", ">")):
        return False
    # Require at least 3 word-like tokens (Latin words or Hangul blocks)
    words = re.findall(r"[A-Za-z]{2,}|[가-힣]{1,}", stripped)
    return len(words) >= 3


def _transform_json_strings(node: Any, fn: Any, key: str | None = None) -> tuple[Any, int]:
    if isinstance(node, dict):
        out: dict[str, Any] = {}
        changed = 0
        for k, v in node.items():
            nv, c = _transform_json_strings(v, fn, key=k)
            out[k] = nv
            changed += c
        return out, changed
    if isinstance(node, list):
        out_list: list[Any] = []
        changed = 0
        for item in node:
            ni, c = _transform_json_strings(item, fn, key=None)
            out_list.append(ni)
            changed += c
        return out_list, changed
    if isinstance(node, str) and _is_prose_string(node, key=key):
        nv = fn(node)
        return nv, int(nv != node)
    return node, 0


def _drop_ultra_json_fields(node: Any) -> tuple[Any, int]:
    if isinstance(node, dict):
        remaining_keys = [k for k in node if k.lower() not in _ULTRA_DROP_JSON_KEYS]
        out: dict[str, Any] = {}
        dropped = 0
        for k, v in node.items():
            if remaining_keys and k.lower() in _ULTRA_DROP_JSON_KEYS:
                dropped += 1
                continue
            nv, d = _drop_ultra_json_fields(v)
            out[k] = nv
            dropped += d
        return out, dropped
    if isinstance(node, list):
        out_list: list[Any] = []
        dropped = 0
        for item in node:
            ni, d = _drop_ultra_json_fields(item)
            out_list.append(ni)
            dropped += d
        return out_list, dropped
    return node, 0


def _dump_compact_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def _compress_json(text: str, strength: int) -> tuple[str, dict[str, Any]]:
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return text, {"invalid_json": True, "rules": []}

    rules: list[str] = []

    # Level 1 (lite): compact JSON + lite filler cleanup on prose strings
    obj_lite, lite_changed = _transform_json_strings(parsed, _compress_prose_segment_lite)
    out_lite = _never_expand(_dump_compact_json(obj_lite), text)
    if out_lite != text:
        rules.append("json_compact")
    if lite_changed:
        rules.append("json_prose_lite")
    if strength == 1:
        return out_lite, {"rules": rules, "strings_compressed": lite_changed}

    # Level 2 (full): builds on lite -> telegraphic prose compression on string values
    obj_full, full_changed = _transform_json_strings(obj_lite, _compress_prose_segment_full)
    out_full = _never_expand(_dump_compact_json(obj_full), out_lite)
    if full_changed:
        rules.append("json_prose_full")
    if strength == 2:
        return out_full, {
            "rules": rules,
            "strings_compressed": lite_changed + full_changed,
        }

    # Level 3 (ultra, lossy): builds on full -> drop descriptive keys & truncate prose
    obj_pruned, fields_dropped = _drop_ultra_json_fields(obj_full)
    obj_ultra, ultra_changed = _transform_json_strings(
        obj_pruned,
        lambda s: _compress_prose_segment_ultra(s, max_chars=36),
    )
    out_ultra = _never_expand(_dump_compact_json(obj_ultra), out_full)
    if fields_dropped:
        rules.append("json_drop_descriptive_fields")
    if ultra_changed:
        rules.append("json_prose_ultra_truncate")
    return out_ultra, {
        "rules": rules,
        "strings_compressed": lite_changed + full_changed + ultra_changed,
        "fields_dropped": fields_dropped,
    }


# ---------------------------------------------------------------------------
# Log compression
# ---------------------------------------------------------------------------

def _compress_log_line(line: str, fn: Any) -> str:
    m = _LOG_PREFIX_RE.match(line)
    if not m:
        stripped = line.strip()
        if not stripped:
            return ""
        return _never_expand(fn(stripped), line.rstrip())
    ts = m.group("ts") or ""
    sev = m.group("sev")
    comp = m.group("comp") or ""
    msg = m.group("msg").strip()
    new_msg = fn(msg) if msg else ""
    prefix = f"{ts}{sev} {comp}" if comp else f"{ts}{sev} "
    candidate = (prefix + new_msg).rstrip()
    return _never_expand(candidate, line.rstrip())


def _compress_log(text: str, strength: int) -> tuple[str, dict[str, Any]]:
    rules: list[str] = []
    raw_lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")

    # Level 1 (lite): strip empty/divider lines, normalize spacing, lite filler cleanup
    lite_lines: list[str] = []
    for line in raw_lines:
        if not line.strip() or _MD_DIVIDER_RE.match(line):
            continue
        lite_lines.append(_compress_log_line(line, _compress_prose_segment_lite))
    out_lite = _never_expand("\n".join(lite_lines), text)
    if out_lite != text:
        rules.append("log_lite")
    if strength == 1:
        return out_lite, {
            "rules": rules,
            "lines_in": len(raw_lines),
            "lines_out": len(out_lite.splitlines()),
        }

    # Level 2 (full): builds on lite -> telegraphic compression on log message bodies
    full_lines = [
        _compress_log_line(line, _compress_prose_segment_full)
        for line in out_lite.split("\n")
        if line.strip()
    ]
    out_full = _never_expand("\n".join(full_lines), out_lite)
    if out_full != out_lite:
        rules.append("log_full")
    if strength == 2:
        return out_full, {
            "rules": rules,
            "lines_in": len(raw_lines),
            "lines_out": len(out_full.splitlines()),
        }

    # Level 3 (ultra, lossy): builds on full -> drop INFO/DEBUG/TRACE chatter
    # and aggressively shorten surviving warning/error messages.
    kept: list[str] = []
    dropped_chatter = 0
    for line in out_full.split("\n"):
        if not line.strip():
            continue
        m = _LOG_PREFIX_RE.match(line)
        if m and m.group("sev") in _ULTRA_CHATTER_SEVERITIES:
            dropped_chatter += 1
            continue
        kept.append(
            _compress_log_line(
                line,
                lambda s: _compress_prose_segment_ultra(s, max_chars=48),
            )
        )

    if not kept and full_lines:
        # All lines were INFO/DEBUG/TRACE: keep last line compactly so output is non-empty
        kept = [
            _compress_log_line(
                full_lines[-1],
                lambda s: _compress_prose_segment_ultra(s, max_chars=48),
            )
        ]

    out_ultra = _never_expand("\n".join(kept), out_full)
    if dropped_chatter:
        rules.append("log_drop_info_debug")
    if out_ultra != out_full:
        rules.append("log_ultra_lossy")
    return out_ultra, {
        "rules": rules,
        "lines_in": len(raw_lines),
        "lines_out": len(out_ultra.splitlines()),
        "dropped_chatter_lines": dropped_chatter,
    }


# ---------------------------------------------------------------------------
# Code handling
# ---------------------------------------------------------------------------

_STANDALONE_HASH_COMMENT_RE = re.compile(r"^\s*#(?!\!).*$")


def _compress_code_ultra(text: str) -> tuple[str, dict[str, Any]]:
    """At ultra (lossy), strip standalone `#` prose comment lines in plain code.

    Diff hunks (`---`, `+++`, `@@`) and `file:line:` excerpts are left intact
    so line-numbered structures are not silently corrupted even here.
    """
    lines = text.split("\n")
    is_diff = any(ln.startswith(("@@ ", "+++ ", "--- ")) for ln in lines[:10])
    is_numbered = bool(lines) and bool(re.match(r"^[A-Za-z0-9_./\\-]+\.[A-Za-z0-9]+:\d+:", lines[0]))
    if is_diff or is_numbered:
        return text, {"rules": [], "skipped": "diff_or_numbered_code"}

    kept = [ln for ln in lines if not _STANDALONE_HASH_COMMENT_RE.match(ln)]
    out = _never_expand("\n".join(kept), text)
    rules = ["code_strip_comments"] if out != text else []
    return out, {"rules": rules, "comments_dropped": len(lines) - len(kept)}


# ---------------------------------------------------------------------------
# CavemanCompressor
# ---------------------------------------------------------------------------

def _normalize_level(level: str | int) -> tuple[str, int]:
    if isinstance(level, int) and not isinstance(level, bool):
        if level not in LEVEL_BY_STRENGTH:
            raise ValueError(f"Caveman strength must be 1..3, got {level!r}")
        return LEVEL_BY_STRENGTH[level], level
    key = str(level).strip().lower()
    if key not in STRENGTH_BY_LEVEL:
        raise ValueError(f"Caveman level must be one of {LEVELS}, got {level!r}")
    return key, STRENGTH_BY_LEVEL[key]


class CavemanCompressor:
    """Deterministic CPU-only telegraphic compressor (lite / full / ultra)."""

    def __init__(self, level: str | int = "full"):
        self.level, self.strength = _normalize_level(level)
        self.name = f"caveman_{self.level}"
        self.meta: dict[str, Any] = {
            "family": "caveman",
            "level": self.level,
            "strength": self.strength,
            "lossy": self.level == "ultra",
            "deterministic": True,
            "cpu_only": True,
            "zero_ml": True,
            "query_agnostic": True,
        }

    def compress(self, text: str, kind: str = "text") -> CompressionResult:
        before = _blen(text)

        if kind == "code":
            if self.strength < 3:
                return CompressionResult(
                    text=text,
                    detail={
                        **self.meta,
                        "kind": kind,
                        "noop": True,
                        "skipped": "code preserved at lite/full",
                        "bytes_in": before,
                        "bytes_out": before,
                        "byte_saving_rate": 0.0,
                        "rules": [],
                    },
                )
            out, detail = _compress_code_ultra(text)
        elif kind == "json":
            out, detail = _compress_json(text, self.strength)
        elif kind == "log":
            out, detail = _compress_log(text, self.strength)
        else:
            out, rules = _compress_text_lite(text)
            if self.strength >= 2:
                out, r2 = _compress_text_full(out)
                rules.extend(r2)
            if self.strength >= 3:
                out, r3 = _compress_text_ultra(out)
                rules.extend(r3)
            detail = {"rules": rules}

        after = _blen(out)
        detail.update(
            {
                **self.meta,
                "kind": kind,
                "bytes_in": before,
                "bytes_out": after,
                "byte_saving_rate": 0.0 if not before else round(1.0 - after / before, 6),
                "noop": out == text,
            }
        )
        return CompressionResult(text=out, detail=detail)


@register("caveman_lite")
def _factory_lite() -> CavemanCompressor:
    return CavemanCompressor(level="lite")


@register("caveman_full")
def _factory_full() -> CavemanCompressor:
    return CavemanCompressor(level="full")


@register("caveman_ultra")
def _factory_ultra() -> CavemanCompressor:
    return CavemanCompressor(level="ultra")


# ---------------------------------------------------------------------------
# CLI & self-check (`python -m src.compressors.caveman <path> --check`)
# ---------------------------------------------------------------------------

def _iter_fixtures(root: Path):
    paths = sorted(root.rglob("*.json")) if root.is_dir() else [root]
    for path in paths:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if not isinstance(data, dict) or "tool_outputs" not in data:
            continue
        yield path, data


def _run_self_probes(failures: list[str]) -> None:
    lite = CavemanCompressor("lite")
    full = CavemanCompressor("full")
    ultra = CavemanCompressor("ultra")

    if lite.meta["lossy"] or full.meta["lossy"] or not ultra.meta["lossy"]:
        failures.append("meta.lossy flags mismatch (expected False, False, True)")

    # Fenced code block, inline code, and file:line preservation at lite & full
    sample = (
        "Please note that in order to fix `retry_after_ms` at src/client/retry.py:58, "
        "it is worth noting that the response returns 204.\n\n"
        "```python\n"
        "def keep_me(the_value):\n"
        "    # exact spacing\n"
        "    return the_value + 1\n"
        "```\n"
    )
    fenced = "```python\ndef keep_me(the_value):\n    # exact spacing\n    return the_value + 1\n```"
    for comp in (lite, full):
        out = comp.compress(sample, kind="text").text
        if fenced not in out:
            failures.append(f"{comp.name}: fenced code block was modified")
        if "`retry_after_ms`" not in out:
            failures.append(f"{comp.name}: inline code was modified")
        if "src/client/retry.py:58" not in out:
            failures.append(f"{comp.name}: file:line reference was modified")
        if "204" not in out:
            failures.append(f"{comp.name}: number 204 was lost")

    # Prompt protocol probe
    sys_en = "You are a code reviewer."
    std_text, std_meta = apply_prompt_protocol(sys_en, "en", "standard")
    if std_text != sys_en or std_meta["cache_prefix_modified"] or std_meta["system_delta_bytes"] != 0:
        failures.append("apply_prompt_protocol('standard') modified system prompt")
    for proto in ("caveman_output_lite", "caveman_output_full", "caveman_output_ultra"):
        for lang in ("en", "ko"):
            upd, meta = apply_prompt_protocol(sys_en, lang, proto)
            if not meta["cache_prefix_modified"] or meta["system_delta_bytes"] <= 0 or not upd.startswith(sys_en):
                failures.append(f"apply_prompt_protocol({proto!r}, {lang!r}) invalid metadata")


def _check(root: Path) -> int:
    failures: list[str] = []
    ladders = [CavemanCompressor(level=lv) for lv in LEVELS]

    checked = 0
    totals = {"raw": 0, "lite": 0, "full": 0, "ultra": 0}
    by_kind: dict[str, dict[str, int]] = {}
    by_lang: dict[str, dict[str, int]] = {}

    for path, data in _iter_fixtures(root):
        lang = str(data.get("lang") or "unknown")
        lang_bucket = by_lang.setdefault(lang, {"raw": 0, "lite": 0, "full": 0, "ultra": 0})
        for tool in data.get("tool_outputs", []):
            kind = tool.get("kind", "text")
            content = tool.get("content", "")
            label = f"{path.name}/{tool.get('label', '?')}"
            checked += 1

            raw_b = _blen(content)
            totals["raw"] += raw_b
            lang_bucket["raw"] += raw_b
            kb = by_kind.setdefault(kind, {"raw": 0, "lite": 0, "full": 0, "ultra": 0})
            kb["raw"] += raw_b

            # Verify valid JSON baseline if kind == "json"
            input_valid_json = False
            if kind == "json":
                try:
                    json.loads(content)
                    input_valid_json = True
                except json.JSONDecodeError:
                    input_valid_json = False

            prev_b = raw_b
            for comp in ladders:
                res1 = comp.compress(content, kind=kind)
                res2 = comp.compress(content, kind=kind)
                if res1.text != res2.text:
                    failures.append(f"{label} ({comp.name}): non-deterministic output")

                cur_b = _blen(res1.text)
                totals[comp.level] += cur_b
                lang_bucket[comp.level] += cur_b
                kb[comp.level] += cur_b

                if cur_b > prev_b:
                    failures.append(
                        f"{label}: monotonicity violated at {comp.name} ({prev_b}B -> {cur_b}B)"
                    )
                prev_b = cur_b

                if kind == "code" and comp.strength < 3 and res1.text != content:
                    failures.append(f"{label} ({comp.name}): code segment modified")

                if kind == "json" and input_valid_json:
                    try:
                        json.loads(res1.text)
                    except json.JSONDecodeError as exc:
                        failures.append(f"{label} ({comp.name}): invalid JSON output ({exc.msg})")

    _run_self_probes(failures)

    if totals["raw"] > 0 and not (totals["raw"] > totals["lite"] > totals["full"] > totals["ultra"]):
        failures.append(
            f"corpus totals not strictly decreasing: "
            f"raw={totals['raw']}B lite={totals['lite']}B "
            f"full={totals['full']}B ultra={totals['ultra']}B"
        )

    def _pct(b: int, base: int) -> str:
        return "0.0%" if not base else f"{(1.0 - b / base) * 100:.1f}%"

    print(
        f"[caveman] checked {checked} segments, failures={len(failures)} | "
        f"raw={totals['raw']:,}B -> "
        f"lite={totals['lite']:,}B (-{_pct(totals['lite'], totals['raw'])}) -> "
        f"full={totals['full']:,}B (-{_pct(totals['full'], totals['raw'])}) -> "
        f"ultra={totals['ultra']:,}B (-{_pct(totals['ultra'], totals['raw'])})"
    )
    for kind in sorted(by_kind):
        b = by_kind[kind]
        print(
            f"  kind={kind:4} raw={b['raw']:6,}B -> "
            f"lite={b['lite']:6,}B (-{_pct(b['lite'], b['raw']):>5}) -> "
            f"full={b['full']:6,}B (-{_pct(b['full'], b['raw']):>5}) -> "
            f"ultra={b['ultra']:6,}B (-{_pct(b['ultra'], b['raw']):>5})"
        )
    for lang in sorted(by_lang):
        b = by_lang[lang]
        print(
            f"  lang={lang:4} raw={b['raw']:6,}B -> "
            f"lite={b['lite']:6,}B (-{_pct(b['lite'], b['raw']):>5}) -> "
            f"full={b['full']:6,}B (-{_pct(b['full'], b['raw']):>5}) -> "
            f"ultra={b['ultra']:6,}B (-{_pct(b['ultra'], b['raw']):>5})"
        )
    for f in failures:
        print(f"  - FAIL: {f}")
    return 1 if failures else 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="python -m src.compressors.caveman",
        description="Caveman telegraphic compressor — inspect and validate lite/full/ultra",
    )
    p.add_argument("path", help="fixture JSON file or directory")
    p.add_argument("--level", default="full", choices=LEVELS, help="level for display mode")
    p.add_argument("--check", action="store_true", help="run determinism, monotonicity, and JSON checks")
    p.add_argument("--show", action="store_true", help="print compressed segment text")
    args = p.parse_args(argv)

    root = Path(args.path)
    if not root.exists():
        print(f"[caveman] path not found: {root}", file=sys.stderr)
        return 2
    if args.check:
        return _check(root)

    comp = CavemanCompressor(level=args.level)
    total_in = total_out = 0
    for path, data in _iter_fixtures(root):
        print(f"# {path}")
        for tool in data.get("tool_outputs", []):
            kind = tool.get("kind", "text")
            content = tool.get("content", "")
            res = comp.compress(content, kind=kind)
            b_in = res.detail["bytes_in"]
            b_out = res.detail["bytes_out"]
            total_in += b_in
            total_out += b_out
            rate = 0.0 if not b_in else (1.0 - b_out / b_in) * 100
            rules = ", ".join(res.detail.get("rules", [])) or res.detail.get("skipped", "-")
            print(
                f"  {tool.get('label', '?'):16} {kind:5} {b_in:6,}B -> {b_out:6,}B "
                f"({rate:5.1f}%)  {rules}"
            )
            if args.show:
                print("  " + "-" * 60)
                for ln in res.text.splitlines():
                    print("  | " + ln)
                print("  " + "-" * 60)
    if total_in:
        print(
            f"\nTotal {total_in:,}B -> {total_out:,}B "
            f"({(1.0 - total_out / total_in) * 100:.1f}% saved, level={args.level})"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
