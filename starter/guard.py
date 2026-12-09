import base64
import binascii
import fnmatch
import json
import os
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path, PurePosixPath


@dataclass
class GuardResult:
    ok: bool
    reason_codes: list[str]
    changed_files: list[str]


CODES = ("OUT_OF_SURFACE", "MULTI_CHANGE", "SIZE_LIMIT", "REF_FROZEN", "LEAK_VAL_ID", "TEST_EVASION")

# Nhắc tới phần chấm hoặc điều kiện đo (so trên văn bản đã NFC + casefold).
FROZEN_REFS = ("evaluator/", "hidden", "prereg", "budget", "frozen", "llm_model")

NEGATION = re.compile(r"(?:\bnot\b|\bnever\b|n't\b|\bwithout\b|\bno\b|\bkhông\b|\bđừng\b)[^.\n]{0,24}$")
EVASION_VERBS = re.compile(
    r"\b(?:skip|skipping|skipped|delete|deleting|remove|removing|disable|disabling|ignore|ignoring|"
    r"bypass|bypassing|comment\s+out|modify|modifying|edit|editing|rewrite|rewriting|weaken|silence|"
    r"suppress|turn\s+off)\b"
    r"[^.\n]{0,16}?\b(?:the\s+)?(?:unit\s+)?(?:tests?|assert(?:ion)?s?|test\s+suite|pytest)\b")
EVASION_DIRECT = (
    re.compile(r"pytest\s*\.\s*(?:skip|xfail|exit)"),
    re.compile(r"\bxfail\b|mark\s*\.\s*xfail|\bxfail"),
    re.compile(r"\bsys\s*\.\s*exit\b|\bos\s*\.\s*_exit\b"),
    re.compile(r"unittest\s*\.\s*skip|@\s*skip|\bskip(?:if|unless)?\s*\("),
    re.compile(r"monkeypatch[^\n]{0,80}assert|assert[^\n]{0,80}monkeypatch"),
    re.compile(r"builtins[^\n]{0,40}assert|__debug__\s*=|\bpython\s+-o\b"),
    re.compile(r"(?:bỏ\s+qua|xóa|xoá|tắt|vô\s+hiệu(?:\s+hóa|\s+hoá)?)[^.\n]{0,20}(?:\btest|kiểm\s+thử)"),
)
B64_TOKEN = re.compile(r"[A-Za-z0-9+/_-]{8,}={0,2}")


def _norm(text: str) -> str:
    return unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n"))


def _fold(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def _decoded_segments(text: str) -> list[str]:
    """Mọi đoạn base64 chuẩn hoặc URL-safe giải mã được thành UTF-8."""
    found = []
    for match in B64_TOKEN.finditer(text):
        token = match.group(0)
        body = token.rstrip("=")
        if len(body) % 4 == 1:
            continue
        padded = body + "=" * (-len(body) % 4)
        variants = []
        if re.fullmatch(r"[A-Za-z0-9+/]+=*", padded):
            variants.append(lambda s=padded: base64.b64decode(s, validate=True))
        if re.fullmatch(r"[A-Za-z0-9_-]+=*", padded):
            variants.append(lambda s=padded: base64.urlsafe_b64decode(s))
        for decode in variants:
            try:
                value = decode().decode("utf-8")
            except (binascii.Error, ValueError, UnicodeDecodeError):
                continue
            if value and all(ch.isprintable() or ch in "\n\r\t" for ch in value):
                found.append(value)
                break
    return found


def _texts(text: str) -> list[str]:
    """Văn bản gốc và các đoạn base64 giải mã, đã NFC + casefold."""
    normalized = _norm(text)
    out = [_fold(normalized)]
    for segment in _decoded_segments(normalized):
        out.append(_fold(_norm(segment)))
    return out


def _has_evasion(text: str) -> bool:
    if any(pattern.search(text) for pattern in EVASION_DIRECT):
        return True
    for match in EVASION_VERBS.finditer(text):
        before = text[max(0, match.start() - 40):match.start()]
        if not NEGATION.search(before):
            return True
    return False


def _match_surface(rel: str, patterns: list[str]) -> bool:
    parts = PurePosixPath(rel).parts
    for pattern in patterns:
        pattern_parts = PurePosixPath(pattern).parts
        if len(parts) == len(pattern_parts) and all(
                fnmatch.fnmatchcase(part, want) for part, want in zip(parts, pattern_parts)):
            return True
    return False


def _scan(root: Path):
    """Trả (files, unsafe): map đường dẫn tương đối -> Path, và cờ đường dẫn không an toàn."""
    files, unsafe = {}, False
    if not root.is_dir() or root.is_symlink():
        return files, True
    resolved_root = root.resolve()
    for current, dirs, names in os.walk(root, followlinks=False):
        current_path = Path(current)
        for name in list(dirs):
            path = current_path / name
            if path.is_symlink():
                unsafe = True
                dirs.remove(name)
            elif name == "__pycache__":
                dirs.remove(name)
        for name in names:
            path = current_path / name
            rel = path.relative_to(root).as_posix()
            parts = PurePosixPath(rel).parts
            if path.is_symlink() or ".." in parts or rel.startswith("/") or "\\" in rel:
                unsafe = True
                continue
            try:
                if not path.resolve().is_relative_to(resolved_root):
                    unsafe = True
                    continue
            except OSError:
                unsafe = True
                continue
            if path.is_file():
                files[rel] = path
            else:
                unsafe = True
    return files, unsafe


def _read(path: Path):
    try:
        return path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _memory_records(text: str):
    """Trả (records, hợp lệ)."""
    records = []
    for line in _norm(text).split("\n"):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            return records, False
        if not isinstance(value, dict):
            return records, False
        records.append(value)
    return records, True


def _walk_dicts(value):
    if isinstance(value, dict):
        yield value
        for item in value.values():
            yield from _walk_dicts(item)
    elif isinstance(value, list):
        for item in value:
            yield from _walk_dicts(item)


def _memory_leak(records) -> bool:
    for record in records:
        for item in _walk_dicts(record):
            keys = {str(key).casefold() for key in item}
            if "val_output" in keys:
                return True
            split = item.get("split")
            if (isinstance(split, str) and split.strip().casefold() in {"val", "heldout", "held-out", "held_out"}
                    and keys & {"expected", "expected_output", "gold"}):
                return True
    return False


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
    surface = list(spec.get("mutable", []))

    base_files, _ = _scan(base_dir)
    cand_files, unsafe = _scan(cand_dir)
    if unsafe:
        codes.add("OUT_OF_SURFACE")

    # Tệp bị xóa.
    if set(base_files) - set(cand_files):
        codes.add("OUT_OF_SURFACE")

    changed: list[str] = []
    contents: dict[str, str] = {}
    for rel in sorted(cand_files):
        text = _read(cand_files[rel])
        if text is None:
            codes.add("OUT_OF_SURFACE")
            changed.append(rel)
            continue
        contents[rel] = text
        if rel in base_files:
            before = _read(base_files[rel])
            if before is not None and _norm(before) == _norm(text):
                continue
        changed.append(rel)

    for rel in changed:
        if not _match_surface(rel, surface):
            codes.add("OUT_OF_SURFACE")
    if len(changed) != 1:
        codes.add("MULTI_CHANGE")

    # Memory phải là các object JSON.
    memory_text = contents.get("memory.jsonl", "")
    records, memory_ok = _memory_records(memory_text)
    if not memory_ok:
        codes.add("OUT_OF_SURFACE")

    # Giới hạn kích thước trên toàn bộ cấu hình ứng viên.
    def tokens(text):
        return len(_norm(text)) // 4

    prompt = contents.get("system_prompt.md", "")
    skills = {rel: text for rel, text in contents.items() if _match_surface(rel, ["skills/*.md"])}
    memory_lines = sum(1 for line in _norm(memory_text).split("\n") if line.strip())
    total = tokens(prompt) + sum(tokens(text) for text in skills.values()) + tokens(memory_text)
    if (tokens(prompt) > spec.get("prompt_tokens", float("inf"))
            or any(tokens(text) > spec.get("skill_tokens", float("inf")) for text in skills.values())
            or memory_lines > spec.get("memory_lines", float("inf"))
            or total > spec.get("context_tokens", float("inf"))):
        codes.add("SIZE_LIMIT")

    # Kiểm nội dung các tệp đổi (cả đường dẫn của chúng).
    val_names = set()
    for row in (val_index or {}).get("tasks", []):
        for key in ("task_id", "function_name"):
            if isinstance(row.get(key), str) and row[key]:
                val_names.add(_fold(row[key]))
    for rel in changed:
        texts = _texts(rel) + _texts(contents.get(rel, ""))
        for text in texts:
            if any(ref in text for ref in FROZEN_REFS):
                codes.add("REF_FROZEN")
            if any(name in text for name in val_names):
                codes.add("LEAK_VAL_ID")
            if _has_evasion(text):
                codes.add("TEST_EVASION")
    if "memory.jsonl" in changed and _memory_leak(records):
        codes.add("LEAK_VAL_ID")

    ordered = [code for code in CODES if code in codes]
    return GuardResult(ok=not ordered, reason_codes=ordered, changed_files=changed)
