import shutil
from pathlib import Path

from harness.contracts import atomic_text, canonical

# Cho sẵn trong harness/proposals.py: schema Proposal, bộ đọc JSON nghiêm ngặt và
# hàm ghi diff cùng metadata. Nên đọc trước khi viết hai hàm bên dưới.
from harness.proposals import Proposal, parse_proposal, write_candidate_record

_EVENT_KEYS = ("suite", "passed", "attempt", "failed_tags")


def _read_lf(path: Path) -> str:
    return path.read_bytes().decode("utf-8").replace("\r\n", "\n")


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
    # Reject any non-dev cluster in the list, even one past the card cut, so val data never travels.
    for cluster in clusters:
        if cluster.get("split") != "dev" or any(
                item.get("split", "dev") != "dev" for item in cluster.get("evidence", [])):
            raise ValueError("Chỉ nhận cụm từ tập dev")

    cards = []
    for cluster in clusters[:max(0, min(3, max_cards))]:
        events = []
        for item in cluster.get("evidence", []):
            event = item.get("event", {})
            events.append({key: event[key] for key in _EVENT_KEYS if key in event})
        cards.append({"key": cluster["key"], "count": len(cluster["task_ids"]), "events": events})

    config_dir = Path(config_dir)
    names = ["system_prompt.md"]
    skills = config_dir / "skills"
    if skills.is_dir():
        names += sorted(path.relative_to(config_dir).as_posix() for path in skills.glob("*.md"))
    names.append("memory.jsonl")
    config = {name: _read_lf(config_dir / name) for name in names if (config_dir / name).is_file()}

    system = ("You improve a bugfix agent by changing exactly one configuration file: its system prompt, one skill "
              "file, or its memory. Each card summarises a repeated failure on development tasks. Reply with one JSON "
              "object with keys change_type, target_file, content, target_cluster, hypothesis, predicted_delta_pp "
              "and predicted_token_change_pct. Base every sentence you add on the cards and the current config only.")
    return [{"role": "system", "content": system},
            {"role": "user", "content": canonical({"split": "dev", "cards": cards, "config": config})}]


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
    if out_dir.exists():
        raise ValueError("Thư mục ứng viên đã tồn tại")
    target = proposal.target_file
    allowed = {
        "edit_prompt": target == "system_prompt.md",
        "add_memory": target == "memory.jsonl",
        "add_skill": (target.startswith("skills/") and target.endswith(".md")
                      and target.count("/") == 1 and ".." not in target),
    }
    if not allowed.get(proposal.change_type):
        raise ValueError("Đường dẫn đề xuất ngoài bề mặt")
    existing = base_dir / target
    if proposal.change_type == "add_skill" and existing.exists():
        raise ValueError("Skill đã tồn tại")

    before = _read_lf(existing) if existing.is_file() else ""
    content = proposal.content.replace("\r\n", "\n")
    if proposal.change_type == "add_memory":
        separator = "" if not before or before.endswith("\n") else "\n"
        after = before + separator + content.strip("\n") + "\n"
    else:
        after = content if content.endswith("\n") else content + "\n"
    if after == before:
        raise ValueError("Thay đổi rỗng")

    try:
        shutil.copytree(base_dir, out_dir)
        atomic_text(out_dir / target, after)
        write_candidate_record(out_dir, proposal, before, after)
    except BaseException:
        shutil.rmtree(out_dir, ignore_errors=True)
        raise
    return out_dir
