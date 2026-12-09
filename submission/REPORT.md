# Báo cáo quyết định

## Điều kiện đo

| Mục | Ghi nhận |
|---|---|
| Mode và model thực dùng | `mock` (0 USD, 0 lượt gọi mạng), model ghi trong trace là `qwen/qwen3-coder-30b-a3b-instruct`; v0 và v1 cùng mode, model, seed 2311. Python 3.12.10 trên Windows. Lưu ý môi trường: trên Windows `tools/gen_tasks.py` (tệp frozen, không sửa) dùng `Path.write_text` nên ghi CRLF khi sinh lại dữ liệu, làm `preflight` báo `task_hashes_ok: false`. Tôi chạy mọi lệnh với một `sitecustomize.py` nằm **ngoài repo** ép `Path.write_text` ghi LF; không tệp nào của repo bị đổi, kết quả đo không bị ảnh hưởng. |
| Lý do chọn ngưỡng trước val | Chốt ở CP2, trước khi có ứng viên và trước khi chạy val; dùng đúng ngưỡng mẫu vì lý do độc lập với kết quả val. `min_net_gain` = 4: val có 40 cặp và mỗi họ lỗi chỉ có 5 bài, nên một ứng viên nhắm một cụm hợp lý chỉ tăng vài bài; 4 cặp = +10 pp, đủ rõ so với dao động 1–2 bài, còn 3 thì quá dễ. `max_broken` = 2: cho phép nhiễu nhỏ nhưng không để tăng ròng che việc làm hỏng nhiều bài. `max_protected_broken` = 0 và `max_critical` = 0 (cố định). `max_token_increase_pct` = 20: một chỉ dẫn vài câu không nên tăng quá 20 % token. `require_significance` = false (alpha 0,10): với 40 cặp và b − c = 4, McNemar (p ≈ 0,125 khi c = 0) gần như không bao giờ đạt, nên chỉ báo p và CI chứ không dùng làm cổng. |
| Có dùng ứng viên mẫu hoặc sửa tay không | Không dùng `example_v1` (`used_example: false`), không sửa tay (`edited_by_human: false`). Ứng viên do `python run.py propose` đóng gói từ `submission/idea.json`; chỉ thử một ứng viên duy nhất, không chọn lại sau khi xem val. |

## Bảng từ bằng chứng

Chạy `python run.py report-tables` để sinh bảng sau. Không sửa tay.

<!-- tables:auto -->
| Chỉ số | Kết quả |
|---|---|
| Ứng viên | v1 |
| Tệp thay đổi | system_prompt.md |
| SHA-256 cấu hình v0 | 964ede15b100d6215f1234a16d2165c93deacaf6119de153417ed8f2e63e973c |
| SHA-256 cấu hình ứng viên | 758f217ce1578dc1447f631306022955edd609ee897719f834ae329f88c279ce |
| Cụm dev | chunk:edge_empty (3), dedupe:edge_order (3), moving_average:edge_window (3) |
| Dự đoán Δpass | 10 pp |
| Dự đoán Δtoken | 8 % |
| Cùng đạt / cải thiện b / hồi quy c / cùng trượt | 16 / 10 / 4 / 10 |
| Hồi quy protected | 1 |
| Δpass | 15,00 pp |
| McNemar exact p | 0,1796 |
| Khoảng tin cậy 90 % | 0,00 đến 30,00 pp |
| Δtoken | 7,31 % |
| Quyết định | REJECT |
| Rollback | v0, smoke 3/3 |
<!-- /tables:auto -->

## Lập luận

| Mục | Phân tích |
|---|---|
| Mỗi câu thêm vào dựa trên bằng chứng dev nào (task_id, bạn thấy gì) | Cụm `chunk:edge_empty` gồm `dev-chunk-50ce085b3a`, `dev-chunk-5a0b7d48d0`, `dev-chunk-f227677edf`: test công khai qua nhưng evaluator trượt `edge_empty`. Câu 1 "When dividing items into batches, keep the final partial batch." dựa trên `issue.md` của cả ba bài ("keep the final partial batch") và source dev `range(0, len(items)-size+1, size)` làm mất batch cuối. Câu 2 "Reject empty input and a nonpositive size before doing any work." dựa trên `issue.md` ("Reject empty input and nonpositive size") và việc source không có bước kiểm tra nào. Hai cụm còn lại (`dedupe:edge_order`, `moving_average:edge_window`) cũng đủ 3 bài nhưng tôi chỉ nhắm một cụm để biết tác động đến từ đâu. |
| Quyết định là gì, mỗi lý do ứng với ngưỡng nào | **REJECT** (gate thoát mã 1; chạy lại cho cùng kết quả). Hai ngưỡng bị vi phạm: (1) c = 4 > `max_broken` = 2; (2) `c_protected` = 1 > `max_protected_broken` = 0. Các ngưỡng còn lại đạt: b − c = 6 ≥ `min_net_gain` = 4; critical = 0; Δtoken = +7,31 % ≤ 20 %. `require_significance` tắt nên p = 0,1796 và CI 90 % [0, 30] pp chỉ để báo cáo (CI chạm 0, tức chưa loại được khả năng không có tác dụng). `versions/ACTIVE` giữ ở v0, không release. |
| Δpass và Δtoken: dự đoán so với đo thật | Δpass: dự đoán +10 pp, đo được +15,00 pp (v0 20/40 → v1 26/40). Dự đoán của tôi dựa trên việc val có 5 bài chunk (tối đa +12,5 pp từ cụm đã nhắm); phần chunk quả thật cho +5 bài = +12,5 pp, nhưng số đo cuối cao hơn dự đoán vì 5 bài ngoài chunk cũng đổi sang đạt. Δtoken: dự đoán +8 %, đo được +7,31 % (466,55 → 500,65 token mỗi tác vụ), khá sát. |
| Bài nào đổi đạt/trượt, thuộc nhóm lỗi nào. Nêu ít nhất một bài bị làm hỏng (c), nếu không có ghi c = 0 | **b = 10:** cả 5 bài chunk (`val-chunk-09ac7d7dec`, `-0cb759c88b`, `-3877a78313`, `-89d0ae5397` (protected), `-aca6163b3d`) đúng cụm đã nhắm; thêm 5 bài ngoài cụm: `val-merge-config-ab1d9cd77f`, `val-normalize-name-9e8f1ddaab`, `val-paginate-2f5a39369a`, `val-parse-ts-8ddd7cdd5c`, `val-round-money-a9c0827bec`. **c = 4:** `val-normalize-name-3840694b19` (**protected**), `val-parse-ts-10e8fa469a`, `val-parse-ts-dec8951ad8`, `val-round-money-07efdb38e6`, đều thuộc họ không liên quan đến batch. Câu thêm vào chỉ nói về chia batch, nên tôi **chưa giải thích được** vì sao 9 bài ở họ khác đổi kết quả (5 lên, 4 xuống). Ngoài chunk, tác động ròng chỉ +1 bài và có một hồi quy protected; đây là rủi ro đúng như lab cảnh báo: một thay đổi prompt giúp một cụm vẫn có thể làm hỏng bài khác. Tôi không đọc `llm_mock.py` nên không khẳng định cơ chế; đây là giả thuyết chưa kiểm. |
| Val còn hạn chế gì (ít mẫu, thiên lệch khi chọn ứng viên) | Chỉ 40 cặp, mỗi họ 5 bài, nên một bài đổi là 2,5 pp; p = 0,1796 và CI [0, 30] pp rộng. Các flip ngoài cụm (9 bài) có thể là nhiễu khi chỉ đo một lượt. Tôi chỉ xem val đúng một lần với một ứng viên, nên chưa có thiên lệch chọn lọc, nhưng nếu giờ sửa ứng viên để giảm c rồi đo lại trên cùng val thì val không còn độc lập. Tác vụ là dữ liệu tự sinh nên mức tăng chỉ đúng cho lượt đo này. |
| Held-out so với val, chưa có thì ghi CHƯA ĐO | **CHƯA ĐO.** Held-out do giảng viên chạy sau freeze (`results/FREEZE.json`, `active` = v0). |
| Bước tiếp theo và cách kiểm chứng | Trong một workspace mới (không viết lại ứng viên này): đưa chỉ dẫn chunk vào một skill `skills/*.md` thay vì sửa `system_prompt.md`, rồi so xem hồi quy ở các họ khác có biến mất không. Kiểm bằng một lượt val mới trên cùng bộ ngưỡng đã khóa, lặp vài lần để ước lượng dao động, và đo trên tập tách riêng (val_b, drift) trước khi tin vào kết quả. |
