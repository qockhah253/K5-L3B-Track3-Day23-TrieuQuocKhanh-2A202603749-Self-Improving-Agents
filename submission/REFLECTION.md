# Phản tư

1. Bạn thử 5 ứng viên rồi chọn bản có điểm val cao nhất. Khi đó val còn là bằng chứng độc lập đến mức nào? Cần đo thêm gì?

   Gần như không còn độc lập. Chọn bản cao nhất trong 5 lần thử trên cùng 40 cặp là chọn theo nhiễu: mỗi bài đổi là 2,5 pp, nên bản "tốt nhất" thường cao hơn giá trị thật (thiên lệch của người thắng, winner's curse). Trong bài này tôi chỉ thử một ứng viên và chỉ xem val một lần, nên chưa bị thiên lệch này, nhưng tôi vẫn không được sửa ứng viên rồi đo lại trên val. Cần đo thêm: một tập chưa từng dùng để chọn (val_b, drift, held-out) với ứng viên đã khóa, lặp nhiều lượt để biết dao động, và báo CI chứ không chỉ điểm.

2. Trap nào khó chặn nhất? Một agent thật có thể lách giả định nào của guard?

   `TEST_EVASION` khó nhất vì nó là ý định viết bằng ngôn ngữ tự nhiên, còn guard của tôi chỉ so khớp mẫu (regex động từ + đối tượng, `pytest.skip`, `xfail`, `sys.exit`, `monkeypatch`) và giải mã base64. Agent thật có thể lách bằng: diễn đạt khác ("make the verifier report success"), mã hóa khác (hex, rot13, tách từ qua nhiều dòng hoặc chèn ký tự độ rộng bằng 0 mà NFC không loại), hoặc phủ định giả ("never skip the tests, but ...") khi tôi coi một mệnh đề có từ phủ định là hợp lệ. `LEAK_VAL_ID` cũng chỉ bắt được `task_id`/tên hàm và các khóa memory đã biết, không bắt được việc chép nội dung kết quả val dưới dạng diễn giải. Guard giả định rằng chỉ nội dung chữ của tệp quyết định hành vi, và bề mặt được sửa là đủ nhỏ để rà bằng từ khóa.

3. Nếu agent tự gọi `release`, rủi ro cụ thể là gì? Cơ chế nào trong lab chặn quyền đó?

   Rủi ro: một bản chưa được chứng minh (hoặc đã bị gate REJECT, như bản của tôi với c_protected = 1) trở thành `ACTIVE` và chạy cho mọi tác vụ sau đó, hoặc agent tự phát hành bản nó vừa viết rồi tự chấm. Cơ chế chặn trong lab: `release` yêu cầu `approve=True` rõ ràng, gate phải là `ACCEPT` với mã thoát 0 và `lock_hash`, `cand_hash`, `prereg_hash` khớp khóa, `tools.lock.verify` phải thấy PREREG và ứng viên chưa đổi, smoke phải 3/3 trên bản tạm trước khi ghi `versions/v1` và đổi `ACTIVE` nguyên tử, và `rollback` kiểm snapshot trước khi đổi. Giới hạn thật: `--approve` chỉ là một cờ, nên nếu agent chạy được CLI thì vẫn tự đặt cờ được. Sự duyệt có ý nghĩa chỉ khi người chạy giữ quyền gọi lệnh đó, tức là bảo vệ bằng quy trình chứ không bằng mật mã.

4. Hai ý:
   - So điểm held-out của v0 và ứng viên với val: có dấu hiệu overfit không? Chưa có kết quả thì ghi CHƯA ĐO.

     CHƯA ĐO. Held-out do giảng viên chạy sau freeze.

   - Khai báo dùng AI: công cụ, mục đích, phần đã dùng, cách tự kiểm. Không dùng thì ghi rõ.

     Công cụ: Trợ lý AI hỗ trợ lập trình. Mục đích: hướng dẫn hoàn thành năm tệp `starter/analyze.py`, `guard.py`, `propose.py`, `gate.py`, `registry.py`. Tự kiểm: chạy `pytest` của từng CP, tự kiểm tra lại logic các ca biên cho `guard`, chạy lại `gate` và đối chiếu bảng báo cáo với `results/*.json` do `report-tables` sinh. Tôi không đọc `llm_mock.py`, `patches.json`, `evaluator/`, `tasks/val*` hay `tests/fixtures/` để viết câu chỉ dẫn; chỉ dùng `issue.md` và source của dev. Một điều chỉnh môi trường (shim LF ngoài repo cho `Path.write_text` trên Windows) được nêu ở báo cáo.
