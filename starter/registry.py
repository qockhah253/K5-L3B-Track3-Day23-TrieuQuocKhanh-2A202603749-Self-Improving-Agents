import shutil
import tempfile
from pathlib import Path

from harness.contracts import atomic_text, file_hash, read_json, tree_hash, write_json
from tools import lock as candidate_lock

# Giữ nguyên tên smoke ở mức module: test thay hàm này bằng bản giả.
# Cho sẵn thêm: harness.registry_ops.snapshot(registry_dir, version) kiểm schema
# state, checksum memory và manifest <version>.sha256.json; harness.contracts có
# file_hash, tree_hash, write_json, atomic_text; tools.lock có verify.
from harness.registry_ops import ReleaseBlocked, smoke, smoke_label, snapshot


def release(version: str, gate_report: Path, lock: Path, approve: bool) -> dict:
    """Nhận phiên bản v1, đường dẫn biên bản gate, lock và phê duyệt tường minh.

    lock là <workspace>/results/lock.json, vì vậy workspace = lock.parent.parent
    và registry = workspace/"versions". Trình tự:

    1. Chặn khi approve khác True hoặc version khác "v1".
    2. tools.lock.verify(workspace, lock) xác minh ứng viên và PREREG còn khớp.
    3. Biên bản gate phải ACCEPT, exit_code 0, lock_hash bằng file_hash(lock),
       cand_hash và prereg_hash khớp lock.
    4. Chép candidates/<tên trong lock> sang thư mục tạm, ghi lại
       state.json.memory_sha256 = file_hash(memory.jsonl).
    5. smoke(thư mục tạm, workspace) trả {"passed": 3, "total": 3} mới đi tiếp.
    6. Tạo versions/v1 (đã có mà tree_hash khác thì chặn), ghi
       versions/v1.sha256.json = {"snapshot_hash": ...}, rồi atomic_text ACTIVE.

    Trả {"active": "v1", "smoke": "3/3", "snapshot_hash": ...}; smoke là chuỗi
    do smoke_label tạo. Mọi điều kiện không đạt ném ReleaseBlocked và giữ
    ACTIVE. Ví dụ smoke 2/3 chặn phát hành v1.

    Xem docs/GUIDE.md § CP5, docs/CONTRACTS.md § Registry.
    """
    if approve is not True:
        raise ReleaseBlocked("Release cần người chạy duyệt tường minh (approve)")
    if version != "v1":
        raise ReleaseBlocked("Chỉ phát hành v1")
    lock, gate_report = Path(lock), Path(gate_report)
    workspace = lock.parent.parent
    registry = workspace / "versions"
    try:
        locked = candidate_lock.verify(workspace, lock)
        report = read_json(gate_report)
        lock_hash = file_hash(lock)
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise ReleaseBlocked(f"Không xác minh được khóa hoặc biên bản gate: {error}") from error
    if not isinstance(report, dict) or report.get("decision") != "ACCEPT" or report.get("exit_code") != 0             or type(report.get("exit_code")) is not int:
        raise ReleaseBlocked("Biên bản gate không phải ACCEPT với mã thoát 0")
    if (report.get("lock_hash") != lock_hash or report.get("cand_hash") != locked.get("cand_hash")
            or report.get("prereg_hash") != locked.get("prereg_hash")):
        raise ReleaseBlocked("Biên bản gate không khớp khóa ứng viên hoặc PREREG")

    registry.mkdir(exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".stage-v1-", dir=registry))
    try:
        candidate = staging / "v1"
        shutil.copytree(candidate_lock.candidate_path(workspace, locked["candidate"]), candidate)
        state = read_json(candidate / "state.json")
        state["memory_sha256"] = file_hash(candidate / "memory.jsonl")
        write_json(candidate / "state.json", state)
        result = smoke(candidate, workspace)
        if result.get("passed") != 3 or result.get("total") != 3:
            raise ReleaseBlocked(f"Smoke {smoke_label(result)}, cần 3/3")
        destination = registry / "v1"
        if destination.exists():
            if tree_hash(destination) != tree_hash(candidate):
                raise ReleaseBlocked("versions/v1 đã tồn tại với nội dung khác")
        else:
            candidate.replace(destination)
        snapshot_hash = tree_hash(destination)
        write_json(registry / "v1.sha256.json", {"snapshot_hash": snapshot_hash})
        atomic_text(registry / "ACTIVE", "v1\n")
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return {"active": "v1", "smoke": smoke_label(result), "snapshot_hash": snapshot_hash}


def rollback(to: str, registry_dir: Path) -> dict:
    """Nhận phiên bản đích và thư mục registry, trả biên bản khôi phục.

    snapshot(registry_dir, to) kiểm snapshot và state trước, sau đó
    smoke(đường dẫn snapshot) phải đạt, cuối cùng mới đổi ACTIVE nguyên tử bằng
    atomic_text. registry_dir có thể là bản nháp ngoài versions/, smoke mặc
    định lấy tác vụ từ workspace của lab. Trả active, smoke (chuỗi "3/3"),
    state_restored, state_sha256 (file_hash của state.json), memory_sha256
    (giá trị trong state). Nếu ACTIVE đã đúng đích, không ghi lại con trỏ và
    trả cùng biên bản. Snapshot thiếu, lỗi schema hoặc smoke trượt gây
    ReleaseBlocked. Ví dụ v1 về v0 cho active="v0", state_restored=True.

    Xem docs/GUIDE.md § CP5, docs/CONTRACTS.md § Registry.
    """
    registry_dir = Path(registry_dir)
    path, state = snapshot(registry_dir, to)
    result = smoke(path)
    if result.get("passed") != 3 or result.get("total") != 3:
        raise ReleaseBlocked(f"Smoke {smoke_label(result)}, cần 3/3")
    pointer = registry_dir / "ACTIVE"
    try:
        current = pointer.read_text(encoding="utf-8").strip()
    except OSError:
        current = None
    if current != to:
        atomic_text(pointer, to + "\n")
    return {"active": to, "smoke": smoke_label(result), "state_restored": True,
            "state_sha256": file_hash(path / "state.json"), "memory_sha256": state["memory_sha256"]}
