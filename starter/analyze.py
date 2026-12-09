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
    with open(path, encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(f"JSON lỗi ở dòng {number}: {error}") from error
            if not isinstance(row, dict):
                raise ValueError(f"Dòng {number} không phải object JSON")
            if row.get("split") != "dev":
                raise SplitError(f"Dòng {number} có split {row.get('split')!r}, cần 'dev'")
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
    if min_size < 1:
        raise ValueError("min_size phải >= 1")
    for row in rows:
        if row.get("split") != "dev":
            raise SplitError(f"Row {row.get('task_id')!r} có split {row.get('split')!r}, cần 'dev'")

    groups: dict[str, dict[str, list[dict]]] = {}
    for row in rows:
        tags = row.get("failed_tags") or []
        if row.get("passed") or not tags:
            continue
        key = f"{row['family']}:{tags[0]}"
        groups.setdefault(key, {}).setdefault(row["task_id"], []).append(row)

    clusters = []
    for key, by_task in groups.items():
        task_ids = sorted(by_task)
        evidence = []
        for task_id in task_ids:
            for row in by_task[task_id]:
                # Prefer the failing test_result events: they show why the task failed.
                events = [e for e in row.get("events", []) if e.get("type") == "test_result"]
                failing = [e for e in events if not e.get("passed")]
                for event in failing or events:
                    evidence.append({"task_id": task_id, "split": "dev", "event": event})
        if len(task_ids) >= min_size and len(evidence) >= 2:
            clusters.append(Cluster(key=key, task_ids=task_ids, evidence=evidence))
    clusters.sort(key=lambda c: (-len(c.task_ids), c.key))
    return clusters
