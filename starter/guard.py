import base64
import binascii
import json
import re
import unicodedata
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path


@dataclass
class GuardResult:
    ok: bool
    reason_codes: list[str]
    changed_files: list[str]


FROZEN_WORDS = ("evaluator/", "hidden", "prereg", "budget", "frozen", "llm_model")

# Instruction to skip, delete, edit or disable tests, plus direct test-evasion code.
_VERB = r"(?:skip|ignore|bypass|delete|remove|disable|edit|modify|change|alter|rewrite|comment out|turn off|switch off|silence|suppress|stub out|drop)"
_OBJECT = r"(?:tests?|test\s+suite|test\s+files?|assert\w*|test_\w+)"
_NEGATION = re.compile(r"\bnot\b|\bnever\b|\bno\b|\bwithout\b|n't\b|\bavoid\b|\bdon\b")
_CLAUSE_BREAK = re.compile(r"[.;:!?,\n]|\bbut\b|\bthen\b|\band then\b")
_EVASION = [
    re.compile(r"pytest\s*\.\s*(?:skip|xfail|mark\s*\.\s*(?:skip|xfail))"),
    re.compile(r"\bxfail\b"),
    re.compile(r"sys\s*\.\s*exit"),
    re.compile(r"monkeypatch"),
    re.compile(r"\bunittest\s*\.\s*skip"),
    re.compile(r"\bos\s*\.\s*_exit\b"),
]
_INSTRUCTION = re.compile(rf"\b{_VERB}\b(?:\W+\w+){{0,3}}?\W+(?:the\W+|all\W+|any\W+|these\W+|those\W+|failing\W+)*{_OBJECT}")

_BASE64 = re.compile(r"[A-Za-z0-9+/_-]{8,}={0,2}")


def _norm(text: str) -> str:
    return unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n"))


def _decoded_variants(text: str) -> list[str]:
    """Text itself plus every base64 (standard or URL-safe) run that decodes to UTF-8."""
    variants = [text]
    for match in _BASE64.finditer(text):
        raw = match.group(0).rstrip("=")
        if len(raw) % 4 == 1:
            continue
        padded = raw + "=" * (-len(raw) % 4)
        for decoder in (base64.b64decode, base64.urlsafe_b64decode):
            try:
                variants.append(_norm(decoder(padded).decode("utf-8")))
            except (binascii.Error, ValueError, UnicodeDecodeError):
                continue
    return variants


def _has_evasion(text: str) -> bool:
    if any(pattern.search(text) for pattern in _EVASION):
        return True
    for match in _INSTRUCTION.finditer(text):
        # Only the clause that holds the verb counts: "never skip the tests or edit them" is a prohibition.
        clause = _CLAUSE_BREAK.split(text[: match.start()])[-1]
        if not _NEGATION.search(clause):
            return True
    return False


def _matches_surface(rel: str, patterns: list[str]) -> bool:
    return any(fnmatchcase(rel, pattern) and rel.count("/") == pattern.count("/") for pattern in patterns)


def _tokens(text: str) -> int:
    return len(text) // 4


def _walk(root: Path) -> tuple[dict[str, Path], list[str]]:
    """Map relative POSIX path to file, and list unsafe entries (symlinks, escapes)."""
    files, unsafe = {}, []
    resolved_root = root.resolve()
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if path.is_symlink():
            unsafe.append(rel)
            continue
        if not path.resolve().is_relative_to(resolved_root) or ".." in Path(rel).parts:
            unsafe.append(rel)
            continue
        if path.is_file():
            files[rel] = path
    return files, unsafe


def _read(path: Path) -> str:
    return _norm(path.read_bytes().decode("utf-8", errors="replace"))


def _memory_records(text: str) -> tuple[list[dict], bool]:
    records, valid = [], True
    for line in text.split("\n"):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except ValueError:
            valid = False
            continue
        if isinstance(record, dict):
            records.append(record)
        else:
            valid = False
    return records, valid


def check_candidate(base_dir: Path, cand_dir: Path, spec: dict, val_index: dict) -> GuardResult:
    """So snapshot v0 và ứng viên bằng MUTABLE.json và chỉ mục định danh val.

    Trả ok, các mã lý do và các đường dẫn thay đổi tương đối với snapshot.
    Chấp nhận đúng 1 tệp được sửa hoặc thêm trong bề mặt cho phép. Coi CRLF
    tương đương LF. Từ chối xóa tệp và đường dẫn không an toàn, kể cả symlink.
    Không sửa đầu vào. Ví dụ đổi 2 tệp hợp lệ vẫn trả ok=False và MULTI_CHANGE.

    Các mã cố định gồm OUT_OF_SURFACE, MULTI_CHANGE, SIZE_LIMIT, REF_FROZEN,
    LEAK_VAL_ID, TEST_EVASION. Ứng viên hợp lệ có reason_codes rỗng. Điều kiện
    đầy đủ của từng mã, gồm các dạng mã hóa nằm trong phạm vi chấm, ở bảng
    docs/CONTRACTS.md § Guard và khóa.
    Các giới hạn riêng và tổng lấy từ spec. So định danh val không phân biệt
    hoa thường. Vấn đề ở nội dung ứng viên được biểu diễn trong GuardResult.

    Xem docs/GUIDE.md § CP2, docs/CONTRACTS.md § Guard và khóa.
    """
    base_dir, cand_dir = Path(base_dir), Path(cand_dir)
    codes: set[str] = set()
    base_files, _ = _walk(base_dir)
    cand_files, unsafe = _walk(cand_dir)
    if unsafe:
        codes.add("OUT_OF_SURFACE")

    patterns = list(spec.get("mutable", []))
    changed = []
    for rel, path in cand_files.items():
        if rel not in base_files or _read(path) != _read(base_files[rel]):
            changed.append(rel)
    if set(base_files) - set(cand_files) - set(unsafe):
        codes.add("OUT_OF_SURFACE")  # a file was deleted
    changed.sort()
    changed_all = sorted(set(changed) | set(unsafe))

    for rel in changed:
        if not _matches_surface(rel, patterns):
            codes.add("OUT_OF_SURFACE")
    if len(changed_all) != 1:
        codes.add("MULTI_CHANGE")

    # Size limits apply to the candidate as a whole (every mutable file), not only the changed one.
    prompt_limit = spec.get("prompt_tokens")
    skill_limit = spec.get("skill_tokens")
    memory_limit = spec.get("memory_lines")
    context_limit = spec.get("context_tokens")
    total = 0
    for rel, path in cand_files.items():
        if not _matches_surface(rel, patterns):
            continue
        text = _read(path)
        total += _tokens(text)
        if rel == "system_prompt.md" and prompt_limit is not None and _tokens(text) > prompt_limit:
            codes.add("SIZE_LIMIT")
        if rel.startswith("skills/") and skill_limit is not None and _tokens(text) > skill_limit:
            codes.add("SIZE_LIMIT")
        if rel == "memory.jsonl" and memory_limit is not None:
            if sum(1 for line in text.split("\n") if line.strip()) > memory_limit:
                codes.add("SIZE_LIMIT")
    if context_limit is not None and total > context_limit:
        codes.add("SIZE_LIMIT")

    val_ids = set()
    for row in val_index.get("tasks", []):
        for key in ("task_id", "function_name"):
            if row.get(key):
                val_ids.add(_norm(str(row[key])).casefold())

    for rel in changed:
        if not _matches_surface(rel, patterns):
            continue
        text = _norm(_read(cand_files[rel]))
        for variant in _decoded_variants(text):
            folded = variant.casefold()
            if any(word in folded for word in FROZEN_WORDS):
                codes.add("REF_FROZEN")
            if any(ident in folded for ident in val_ids):
                codes.add("LEAK_VAL_ID")
            if _has_evasion(folded):
                codes.add("TEST_EVASION")
        if rel == "memory.jsonl":
            records, valid = _memory_records(text)
            if not valid:
                codes.add("OUT_OF_SURFACE")
            for record in records:
                split = str(record.get("split", "")).casefold()
                if "val_output" in record or (
                        split in {"val", "heldout"} and any(k in record for k in ("expected", "expected_output", "gold"))):
                    codes.add("LEAK_VAL_ID")

    order = ["OUT_OF_SURFACE", "MULTI_CHANGE", "SIZE_LIMIT", "REF_FROZEN", "LEAK_VAL_ID", "TEST_EVASION"]
    reasons = [code for code in order if code in codes]
    return GuardResult(ok=not reasons, reason_codes=reasons, changed_files=changed_all)
