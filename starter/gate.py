# Cho sẵn: TraceRow.from_dict (harness/contracts.py) kiểm schema, kiểu và token
# của một dòng trace. paired_bootstrap_ci (harness/stats.py) cố định cách lấy mẫu.
from math import comb

from harness.contracts import TraceRow
from harness.stats import paired_bootstrap_ci


class EvidenceError(ValueError):
    pass


def check_integrity(base: list[dict], cand: list[dict], lock: dict) -> None:
    """Nhận hai trace val và khóa tương ứng, trả None khi bằng chứng hợp lệ.

    lock có tasks (map task_id sang sha256, protected, family), lock_hash,
    base_hash, cand_hash, evaluator_hash, budget_hash. Mọi vi phạm sau, và mọi
    dòng làm TraceRow.from_dict ném lỗi, đều gây EvidenceError:

    1. Mỗi nhánh có đúng tập task_id của lock, không thiếu, trùng hoặc thừa.
    2. split là "val", version là "v0" ở base và "v1" ở cand.
    3. config_hash bằng base_hash hoặc cand_hash theo nhánh; task_hash, family,
       protected khớp mục tác vụ; evaluator_hash, budget_hash, lock_hash khớp.
    4. usage.call_ids là list gồm 1 đến 3 phần tử khác nhau.
    5. Cả hai nhánh cùng một bộ (mode, model, seed, run_id).
    6. pair_order: sắp task_id, cặp thứ i (từ 0) dùng hai số 2i và 2i+1. i chẵn
       thì v0 nhận 2i, i lẻ thì v1 nhận 2i. Ví dụ task a: v0=0, v1=1; task b:
       v1=2, v0=3.

    Ví dụ 39 trong 40 task_id là lỗi, CLI ghi ERROR và thoát 2.

    Xem docs/GUIDE.md § CP4, docs/CONTRACTS.md § Bằng chứng gate.
    """
    try:
        expected = lock["tasks"]
        base_hash, cand_hash = lock["base_hash"], lock["cand_hash"]
        evaluator_hash, budget_hash, lock_hash = lock["evaluator_hash"], lock["budget_hash"], lock["lock_hash"]
    except (KeyError, TypeError) as error:
        raise EvidenceError(f"Khóa thiếu trường: {error}") from error
    wanted = set(expected)
    ordered = sorted(wanted)
    slot = {task_id: index for index, task_id in enumerate(ordered)}
    branches = {"v0": (base, base_hash), "v1": (cand, cand_hash)}
    identity = {}

    for version, (rows, config_hash) in branches.items():
        if not isinstance(rows, list):
            raise EvidenceError(f"Nhánh {version} không phải danh sách")
        parsed = []
        for row in rows:
            try:
                parsed.append(TraceRow.from_dict(row))
            except (TypeError, ValueError, KeyError, AttributeError) as error:
                raise EvidenceError(f"Dòng trace {version} sai hợp đồng: {error}") from error
        ids = [row.task_id for row in parsed]
        if len(ids) != len(set(ids)):
            raise EvidenceError(f"Nhánh {version} có task_id trùng")
        if set(ids) != wanted:
            missing, extra = sorted(wanted - set(ids)), sorted(set(ids) - wanted)
            raise EvidenceError(f"Nhánh {version} lệch tập task_id của khóa: thiếu {missing[:3]}, thừa {extra[:3]}")
        for row in parsed:
            entry = expected[row.task_id]
            if row.split != "val":
                raise EvidenceError(f"{row.task_id} ({version}) không thuộc val")
            if row.version != version:
                raise EvidenceError(f"{row.task_id} có version {row.version!r}, cần {version!r}")
            if row.config_hash != config_hash:
                raise EvidenceError(f"{row.task_id} ({version}) sai config_hash so với khóa")
            if row.task_hash != entry["sha256"] or row.family != entry["family"] or row.protected != entry["protected"]:
                raise EvidenceError(f"{row.task_id} ({version}) không khớp metadata tác vụ đã khóa")
            if (row.evaluator_hash, row.budget_hash, row.lock_hash) != (evaluator_hash, budget_hash, lock_hash):
                raise EvidenceError(f"{row.task_id} ({version}) sai evaluator, budget hoặc lock hash")
            call_ids = row.usage.get("call_ids")
            if (not isinstance(call_ids, list) or not 1 <= len(call_ids) <= 3
                    or any(not isinstance(item, str) or not item for item in call_ids)
                    or len(set(call_ids)) != len(call_ids)):
                raise EvidenceError(f"{row.task_id} ({version}) có call_ids không hợp lệ")
            index = slot[row.task_id]
            first = (version == "v0") == (index % 2 == 0)
            if type(row.pair_order) is not int or row.pair_order != 2 * index + (0 if first else 1):
                raise EvidenceError(f"{row.task_id} ({version}) sai pair_order {row.pair_order}")
            key = (row.mode, row.model, row.seed, row.run_id)
            identity.setdefault(version, key)
            if identity[version] != key:
                raise EvidenceError(f"Nhánh {version} trộn nhiều mode, model, seed hoặc run_id")
    if identity["v0"] != identity["v1"]:
        raise EvidenceError("Hai nhánh khác mode, model, seed hoặc run_id")


def paired_table(base, cand, protected: set[str]) -> dict:
    """Nhận hai trace đã kiểm và tập ID protected, trả bảng kết quả ghép cặp.

    Khóa kết quả gồm n11, b, c, n00, c_protected và flips. Ghép theo task_id
    dù thứ tự list khác nhau. Không có cặp đổi kết quả thì flips rỗng.
    Ví dụ 2 cặp từ trượt thành đạt và 1 cặp protected từ đạt thành trượt
    cho b=2, c=1, c_protected=1. Bằng chứng lỗi thuộc check_integrity.

    Xem docs/STATS.md § Bảng ghép cặp.
    """
    before = {row["task_id"]: row for row in base}
    after = {row["task_id"]: row for row in cand}
    if len(before) != len(base) or len(after) != len(cand) or set(before) != set(after):
        raise EvidenceError("Hai nhánh không ghép cặp được theo task_id")
    n11 = n00 = b = c = c_protected = 0
    flips = []
    for task_id in sorted(before):
        was, now = before[task_id]["passed"], after[task_id]["passed"]
        if was and now:
            n11 += 1
        elif not was and not now:
            n00 += 1
        else:
            direction = "b" if now else "c"
            is_protected = task_id in protected
            b += direction == "b"
            c += direction == "c"
            c_protected += direction == "c" and is_protected
            flips.append({"task_id": task_id, "family": before[task_id]["family"],
                          "direction": direction, "protected": is_protected})
    return {"n11": n11, "b": b, "c": c, "n00": n00, "c_protected": c_protected, "flips": flips}


def mcnemar_exact(b: int, c: int) -> float:
    """Nhận số nguyên không âm b, c và trả xác suất McNemar exact hai phía.

    Giá trị nằm trong [0, 1]. Không có cặp bất đồng thì p=1. Đầu vào ngoài
    miền gây ValueError. Ví dụ b=10, c=4 cho p xấp xỉ 0,1796.

    Xem docs/STATS.md § McNemar exact.
    """
    if any(type(value) is not int or value < 0 for value in (b, c)):
        raise ValueError("b và c phải là số nguyên không âm")
    m = b + c
    if m == 0:
        return 1.0
    tail = sum(comb(m, i) for i in range(min(b, c) + 1))
    return min(1.0, 2 * tail / 2 ** m)


def decide(stats: dict, prereg: dict) -> tuple[str, list[str]]:
    """Nhận thống kê val hợp lệ và ngưỡng khóa, trả quyết định cùng lý do.

    ACCEPT khi thỏa mọi ngưỡng gate, danh sách lý do khi đó rỗng hoặc chứa
    ghi chú. REJECT trả đúng một chuỗi tiếng Việt cho mỗi ngưỡng bị vi phạm,
    chỉ áp alpha nếu require_significance bật. Giá trị bằng
    ngưỡng được chấp nhận. Ví dụ gain=3 với min_net_gain=4 cho REJECT,
    CLI thoát 1. EvidenceError và ERROR thuộc bước kiểm bằng chứng.

    Xem docs/BENCHMARK.md § Ngưỡng, docs/CONTRACTS.md § Bằng chứng gate.
    """
    eps = 1e-9
    gain = stats["b"] - stats["c"]
    reasons = []
    if gain < prereg["min_net_gain"]:
        reasons.append(f"Tăng ròng b − c = {gain} thấp hơn min_net_gain = {prereg['min_net_gain']}")
    if stats["c"] > prereg["max_broken"]:
        reasons.append(f"Số bài bị làm hỏng c = {stats['c']} vượt max_broken = {prereg['max_broken']}")
    if stats["c_protected"] > prereg["max_protected_broken"]:
        reasons.append(f"Bài protected bị làm hỏng = {stats['c_protected']} vượt max_protected_broken = "
                       f"{prereg['max_protected_broken']}")
    if stats["critical"] > prereg["max_critical"]:
        reasons.append(f"Lỗi nghiêm trọng = {stats['critical']} vượt max_critical = {prereg['max_critical']}")
    if stats["token_increase_pct"] > prereg["max_token_increase_pct"] + eps:
        reasons.append(f"Token tăng {stats['token_increase_pct']:.2f} % vượt max_token_increase_pct = "
                       f"{prereg['max_token_increase_pct']} %")
    if prereg["require_significance"] and stats["p_value"] > prereg["alpha"] + eps:
        reasons.append(f"p = {stats['p_value']:.4f} lớn hơn alpha = {prereg['alpha']}")
    return ("REJECT", reasons) if reasons else ("ACCEPT", [])
