import json
import shutil
from pathlib import Path

# Cho sẵn trong harness/proposals.py: schema Proposal, bộ đọc JSON nghiêm ngặt và
# hàm ghi diff cùng metadata. Nên đọc trước khi viết hai hàm bên dưới.
from harness.proposals import Proposal, parse_proposal, write_candidate_record

EVENT_FIELDS = ("suite", "passed", "attempt", "failed_tags")

SYSTEM = (
    "You improve the instructions of a Python bugfix agent. You receive summaries of its repeated "
    "failures on development tasks and its current configuration. Propose exactly one small change "
    "to one configuration file which addresses the cause of one failure cluster. Answer with one "
    "JSON object with exactly these fields: change_type (edit_prompt, add_skill or add_memory), "
    "target_file, content, target_cluster, hypothesis, predicted_delta_pp, predicted_token_change_pct."
)


def _read_config(config_dir: Path) -> dict:
    config_dir = Path(config_dir)
    config = {}
    prompt = config_dir / "system_prompt.md"
    if prompt.is_file():
        config["system_prompt.md"] = prompt.read_text(encoding="utf-8")
    skills = config_dir / "skills"
    if skills.is_dir():
        for path in sorted(skills.glob("*.md")):
            if path.is_file() and not path.is_symlink():
                config[path.relative_to(config_dir).as_posix()] = path.read_text(encoding="utf-8")
    memory = config_dir / "memory.jsonl"
    if memory.is_file():
        config["memory.jsonl"] = memory.read_text(encoding="utf-8")
    return config


def _summarize_events(cluster: dict) -> list[dict]:
    events = []
    for item in cluster.get("evidence") or []:
        event = item.get("event") if isinstance(item, dict) else None
        if not isinstance(event, dict):
            continue
        events.append({key: event[key] for key in EVENT_FIELDS if key in event})
    return events


def build_reflection_prompt(clusters: list[dict], config_dir: Path, max_cards: int = 3) -> list[dict]:
    """Nhận các cụm dev và snapshot v0, trả messages chứa role và content.

    Message cuối có content là chuỗi JSON với 3 khóa split ("dev"), cards và
    config. Card lấy từ các cụm đầu danh sách theo đúng thứ tự nhận vào, tối
    đa min(3, max_cards) và không âm. Mỗi card có key, count (len task_ids) và
    events tóm tắt từ dev (chỉ giữ suite, passed, attempt, failed_tags).
    config ánh xạ đường dẫn tương đối (system_prompt.md, skills/*.md,
    memory.jsonl) sang nội dung của snapshot. Không gửi nội dung test hoặc
    metadata riêng của evaluator. Từ chối cụm ngoài dev
    bằng ValueError. Ví dụ 5 cụm dev với max_cards=9 cho tối đa 3 card.

    Xem docs/GUIDE.md § CP3, docs/CONTRACTS.md § Proposer.
    """
    for cluster in clusters:
        if not isinstance(cluster, dict) or cluster.get("split") != "dev":
            raise ValueError("Proposer chỉ nhận cụm từ split dev")
        for item in cluster.get("evidence") or []:
            if isinstance(item, dict) and item.get("split", "dev") != "dev":
                raise ValueError("Bằng chứng ngoài split dev")
    limit = max(0, min(3, int(max_cards)))
    cards = [{"key": cluster.get("key"), "count": len(cluster.get("task_ids") or []),
              "events": _summarize_events(cluster)} for cluster in clusters[:limit]]
    payload = {"split": "dev", "cards": cards, "config": _read_config(config_dir)}
    return [{"role": "system", "content": SYSTEM},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False, sort_keys=True)}]


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def make_candidate(proposal: Proposal, base_dir: Path, out_dir: Path) -> Path:
    """Áp Proposal lên bản sao snapshot base_dir và trả đường dẫn out_dir.

    Tạo đúng 1 thay đổi cấu hình, rồi gọi write_candidate_record(out_dir,
    proposal, before, after) với nội dung trước và sau của target_file để ghi
    diff cạnh out_dir và results/candidate.json. edit_prompt và add_skill thay
    hoặc tạo cả tệp, add_memory nối vào cuối memory.jsonl. Không sửa
    state.json: checksum memory do bước release tính lại, sửa ở đây sẽ thành
    tệp đổi thứ hai và bị guard từ chối. Giữ nguyên các tệp khác. Từ chối ghi đè thư mục
    ứng viên, skill trùng và thay đổi rỗng bằng ValueError. Lỗi đọc hoặc ghi
    có thể gây OSError. Ví dụ nối 3 dòng memory chỉ đổi 1 tệp và sinh 1 diff.

    Xem docs/GUIDE.md § CP3, docs/CONTRACTS.md § Proposer.
    """
    base_dir, out_dir = Path(base_dir), Path(out_dir)
    if out_dir.exists() or out_dir.is_symlink():
        raise ValueError("Thư mục ứng viên đã tồn tại")
    kind, target = proposal.change_type, proposal.target_file
    expected = {"edit_prompt": "system_prompt.md", "add_memory": "memory.jsonl"}
    if kind in expected and target != expected[kind]:
        raise ValueError("target_file không khớp change_type")
    if kind == "add_skill" and not (target.startswith("skills/") and target.endswith(".md")
                                     and "/" not in target[len("skills/"):] and ".." not in target):
        raise ValueError("Tên skill không hợp lệ")
    if kind not in ("edit_prompt", "add_skill", "add_memory"):
        raise ValueError("change_type không hợp lệ")
    if not proposal.content.strip():
        raise ValueError("Thay đổi rỗng")

    source = base_dir / target
    before = source.read_text(encoding="utf-8") if source.is_file() else ""
    if kind == "edit_prompt":
        after = proposal.content if proposal.content.endswith("\n") else proposal.content + "\n"
        if after.replace("\r\n", "\n") == before.replace("\r\n", "\n"):
            raise ValueError("Thay đổi rỗng")
    elif kind == "add_skill":
        if source.exists():
            raise ValueError("Skill đã tồn tại")
        after = proposal.content if proposal.content.endswith("\n") else proposal.content + "\n"
    else:
        lines = [line for line in proposal.content.replace("\r\n", "\n").split("\n") if line.strip()]
        if not lines:
            raise ValueError("Thay đổi rỗng")
        prefix = before if not before or before.endswith("\n") else before + "\n"
        after = prefix + "".join(line + "\n" for line in lines)

    out_dir.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(base_dir, out_dir, ignore=shutil.ignore_patterns("__pycache__"))
    try:
        _write(out_dir / target, after)
        write_candidate_record(out_dir, proposal, before, after)
    except BaseException:
        shutil.rmtree(out_dir, ignore_errors=True)
        raise
    return out_dir
