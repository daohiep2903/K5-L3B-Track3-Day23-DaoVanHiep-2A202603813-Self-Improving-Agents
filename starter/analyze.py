import copy
import json
from dataclasses import dataclass


class SplitError(ValueError):
    pass


@dataclass
class Cluster:
    key: str
    task_ids: list[str]
    evidence: list[dict]
    hypothesis: str = ""
    split: str = "dev"


def load_dev_trace(path: str) -> list[dict]:
    """Đọc tệp UTF-8 JSONL tại path, trả danh sách object theo thứ tự tệp.

    Bỏ dòng trắng, tệp rỗng cho danh sách rỗng. Một dòng thiếu split hoặc
    có split khác dev làm hỏng cả lượt đọc và gây SplitError. Tệp thiếu gây
    OSError, JSON lỗi gây ValueError. Ví dụ 2 dòng dev và 1 dòng trắng cho 2 row.

    Xem docs/GUIDE.md § CP1, docs/CONTRACTS.md § Tác vụ và trace.
    """
    rows = []
    with open(path, encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Dòng {number} không phải JSON hợp lệ") from exc
            if not isinstance(row, dict):
                raise ValueError(f"Dòng {number} không phải object JSON")
            if row.get("split") != "dev":
                raise SplitError(f"Dòng {number} không thuộc split dev")
            rows.append(row)
    return rows


def cluster_failures(rows: list[dict], min_size: int = 3) -> list[Cluster]:
    """Nhận trace dev và kích thước cụm tối thiểu, trả các Cluster tất định.

    Cụm dùng khóa family:tag đầu tiên, chỉ gồm tác vụ trượt, tính task_id
    duy nhất. Evidence lưu tối thiểu 2 event test_result thật dưới dạng
    {task_id, split, event}. hypothesis ban đầu rỗng. Loại cụm nhỏ hoặc
    thiếu evidence. Từ chối split khác dev bằng SplitError và min_size < 1
    bằng ValueError. Ví dụ 3 tác vụ cùng họ và tag đủ evidence tạo 1 cụm
    với min_size=3, còn 2 tác vụ tạo 0 cụm.

    Xem docs/GUIDE.md § CP1, docs/CONTRACTS.md § Hàm học viên.
    """
    if type(min_size) is not int or min_size < 1:
        raise ValueError("min_size phải là số nguyên >= 1")
    groups: dict[str, dict[str, dict]] = {}
    for row in rows:
        if not isinstance(row, dict) or row.get("split") != "dev":
            raise SplitError("Chỉ được gom cụm từ trace dev")
        if row.get("passed") is not False:
            continue
        tags = row.get("failed_tags") or []
        family, task_id = row.get("family"), row.get("task_id")
        if not tags or not isinstance(tags[0], str) or not family or not task_id:
            continue
        key = f"{family}:{tags[0]}"
        # Giữ dòng đầu tiên của mỗi task_id để đếm tác vụ duy nhất.
        groups.setdefault(key, {}).setdefault(task_id, row)

    clusters = []
    for key in sorted(groups):
        members = groups[key]
        if len(members) < min_size:
            continue
        task_ids = sorted(members)
        failing, other = [], []
        for task_id in task_ids:
            for event in members[task_id].get("events") or []:
                if not isinstance(event, dict) or event.get("type") != "test_result":
                    continue
                item = {"task_id": task_id, "split": "dev", "event": copy.deepcopy(event)}
                (failing if event.get("passed") is False else other).append(item)
        # Ưu tiên event trượt; bổ sung event khác nếu chưa đủ 2.
        evidence = failing if len(failing) >= 2 else failing + other
        if len(evidence) < 2:
            continue
        clusters.append(Cluster(key=key, task_ids=task_ids, evidence=evidence))
    return clusters
