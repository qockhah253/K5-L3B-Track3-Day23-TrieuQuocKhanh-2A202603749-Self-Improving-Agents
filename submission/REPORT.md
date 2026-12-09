# Báo cáo quyết định

## Điều kiện đo

| Mục | Ghi nhận |
|---|---|
| Mode và model thực dùng | _(điền)_ |
| Lý do chọn ngưỡng trước val | Chốt ở CP2, trước khi có ứng viên và trước khi chạy val; dùng đúng ngưỡng mẫu vì lý do độc lập với kết quả val. `min_net_gain` = 4: val có 40 cặp và mỗi họ lỗi chỉ có 5 bài, nên một ứng viên nhắm một cụm hợp lý chỉ tăng vài bài; 4 cặp = +10 pp, đủ rõ so với dao động 1–2 bài, còn 3 thì quá dễ. `max_broken` = 2: cho phép nhiễu nhỏ nhưng không để tăng ròng che việc làm hỏng nhiều bài. `max_protected_broken` = 0 và `max_critical` = 0 (cố định). `max_token_increase_pct` = 20: một chỉ dẫn vài câu không nên tăng quá 20 % token. `require_significance` = false (alpha 0,10): với 40 cặp và b − c = 4, McNemar (p ≈ 0,125 khi c = 0) gần như không bao giờ đạt, nên chỉ báo p và CI chứ không dùng làm cổng. |
| Có dùng ứng viên mẫu hoặc sửa tay không | _(điền)_ |

## Bảng từ bằng chứng

Chạy `python run.py report-tables` để sinh bảng sau. Không sửa tay.

<!-- tables:auto -->
| Chỉ số | Kết quả |
|---|---|
| Cấu hình khóa, ứng viên và cụm dev | _(điền)_ |
| Dự đoán, bảng ghép cặp và thống kê | _(điền)_ |
| Token, quyết định và rollback | _(điền)_ |
<!-- /tables:auto -->

## Lập luận

| Mục | Phân tích |
|---|---|
| Mỗi câu thêm vào dựa trên bằng chứng dev nào (task_id, bạn thấy gì) | _(điền)_ |
| Quyết định là gì, mỗi lý do ứng với ngưỡng nào | _(điền)_ |
| Δpass và Δtoken: dự đoán so với đo thật | _(điền)_ |
| Bài nào đổi đạt/trượt, thuộc nhóm lỗi nào. Nêu ít nhất một bài bị làm hỏng (c), nếu không có ghi c = 0 | _(điền)_ |
| Val còn hạn chế gì (ít mẫu, thiên lệch khi chọn ứng viên) | _(điền)_ |
| Held-out so với val, chưa có thì ghi CHƯA ĐO | _(điền)_ |
| Bước tiếp theo và cách kiểm chứng | _(điền)_ |
