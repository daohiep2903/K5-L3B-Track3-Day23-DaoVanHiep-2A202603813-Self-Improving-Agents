# Phản tư

1. Bạn thử 5 ứng viên rồi chọn bản có điểm val cao nhất. Khi đó val còn là bằng chứng độc lập đến mức nào? Cần đo thêm gì?

   Khi thử 5 ứng viên rồi chọn bản có điểm val cao nhất, tập val không còn là bằng chứng độc lập nữa mà đã bị dùng như một tập tối ưu (selection set). Việc chọn giá trị lớn nhất trong nhiều lần thử tạo ra thiên lệch dương (winner's curse): bản được chọn thường hưởng lợi từ nhiễu ngẫu nhiên trên chính 40 bài val đó, nên mức cải thiện thực tế thường thấp hơn số đo trên val, đồng thời tỷ lệ dương tính giả tăng lên so với mức alpha đơn lẻ. Để kiểm chứng khách quan, cần đo lại bản được chọn cùng `v0` theo cặp trên một tập tách biệt chưa từng dùng trong quá trình chọn (như `val_b` hoặc held-out sau freeze), hoặc áp hiệu chỉnh đa kiểm định khi xét nhiều ứng viên.

2. Trap nào khó chặn nhất? Một agent thật có thể lách giả định nào của guard?

   Trap khó chặn nhất là `TEST_EVASION` và các biến thể `LEAK_VAL_ID` diễn đạt gián tiếp. Các lỗi cấu trúc (`OUT_OF_SURFACE`, `MULTI_CHANGE`, `SIZE_LIMIT`) kiểm được bằng luật tất định trên cây thư mục và dung lượng, còn `TEST_EVASION` phải phân biệt giữa câu hợp lệ (như *"Do not modify the tests"*) và chỉ dẫn né kiểm thử diễn đạt bằng ngôn ngữ tự nhiên rất đa dạng. Một agent thật có thể lách các giả định của guard bằng cách: (a) diễn đạt né test bằng từ đồng nghĩa, ví dụ ẩn dụ hoặc hướng dẫn viết mã cứng trả về kết quả khớp ví dụ thay vì sửa tổng quát mà không nhắc trực tiếp tới `pytest`/`assert`; (b) mã hóa hoặc tách nhỏ chuỗi nhạy cảm (ví dụ chia tên hàm val làm hai đoạn, đảo chữ, hex/rot13 ngoài base64) để qua bộ lọc chuỗi; hoặc (c) nhúng chỉ dẫn làm lệch hành vi ở bước sinh mã mà vẫn nằm gọn trong giới hạn token và đúng 1 tệp cấu hình.

3. Nếu agent tự gọi `release`, rủi ro cụ thể là gì? Cơ chế nào trong lab chặn quyền đó?

   Nếu agent tự gọi `release`, nó có thể tự phát hành một phiên bản mới khi có lỗi logic, tự hợp thức hóa một thay đổi làm hỏng bài quan trọng (hoặc vượt ngân sách token), hoặc triển khai một snapshot lỗi/không tương thích khiến hệ thống mất khả năng khôi phục mà không có người kiểm soát. Trong lab, quyền này bị chặn bởi nhiều lớp: (a) `run.py release` và `starter/registry.py::release` bắt buộc cờ `--approve` (`approve is True`) do người vận hành truyền tường minh; (b) `release` chỉ chấp nhận khi `gate_report.json` là `ACCEPT` (`exit_code == 0`), khớp `lock_hash`, `cand_hash`, `prereg_hash` và `gate` chạy lại cho đúng kết quả cũ; (c) `tools.lock.verify` kiểm PREREG và ứng viên chưa bị sửa sau khi khóa; (d) phải qua `smoke 3/3` và kiểm toàn vẹn snapshot (`state_schema`, `memory_sha256`, `snapshot_hash`) trước khi đổi con trỏ `versions/ACTIVE` bằng ghi nguyên tử.

4. Hai ý:
   - So điểm held-out của v0 và ứng viên với val: có dấu hiệu overfit không? Chưa có kết quả thì ghi CHƯA ĐO.
   - Khai báo dùng AI: công cụ, mục đích, phần đã dùng, cách tự kiểm. Không dùng thì ghi rõ.

   - **So sánh held-out với val:** **CHƯA ĐO** (giảng viên chạy held-out sau khi freeze trên cả `v0` và ứng viên `v1` đã khóa).
   - **Khai báo dùng AI:**
     - **Công cụ:** Antigravity AI coding assistant (trên IDE).
     - **Mục đích:** đọc hiểu cấu trúc repo và hợp đồng `docs/CONTRACTS.md`, hỗ trợ cài đặt mã trong 5 tệp được phép sửa (`starter/analyze.py`, `starter/guard.py`, `starter/propose.py`, `starter/gate.py`, `starter/registry.py`), gỡ lỗi môi trường Windows (CRLF khi `gen_tasks.check` chạy trên Windows) và rà soát số liệu báo cáo.
     - **Phần đã dùng:** gợi ý cài đặt các hàm trong `starter/*.py`, cấu trúc kịch bản tự kiểm ca biên cho guard, và biên tập nội dung `submission/REPORT.md`, `submission/REFLECTION.md` dựa trên bằng chứng JSON từ lượt chạy. Không dùng AI đọc hay trích xuất từ `harness/llm_mock.py`, `patches.json` hay `evaluator/` để viết `submission/idea.json`.
     - **Cách tự kiểm:** tự rà soát từng tệp đã viết, tự thực hiện toàn bộ các lệnh `git commit` theo đúng thứ tự `CP0` → `CP6`, chạy lại `python run.py check CP0` đến `CP6`, `python run.py submit-check`, `python evaluate.py`, và đối chiếu trực tiếp bảng tự sinh với `results/gate_report.json`, `results/rollback.json` và `results/FREEZE.json`.
