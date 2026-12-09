# Báo cáo quyết định

## Điều kiện đo

| Mục | Ghi nhận |
|---|---|
| Mode và model thực dùng | Mode `mock` (offline, 0 USD), model định danh trong trace `qwen/qwen3-coder-30b-a3b-instruct`. |
| Lý do chọn ngưỡng trước val | Chốt trước khi có ứng viên, theo ngưỡng mẫu trong BENCHMARK. `min_net_gain` = 4: trên 40 cặp, 4 cặp tương đương +10 pp, đủ rõ so với dao động. `max_broken` = 2: cho phép rất ít bài bị làm hỏng để mức tăng ròng không che hồi quy. `max_protected_broken` = 0 và `max_critical` = 0 là cố định. `max_token_increase_pct` = 20: một lesson ngắn chỉ nên tăng vài phần trăm token, vượt 20 % là dấu hiệu nhồi context. `require_significance` = false (alpha 0,10): với 40 cặp, McNemar có lực thấp, nên chỉ báo p và CI để tham khảo, không dùng làm ngưỡng. |
| Có dùng ứng viên mẫu hoặc sửa tay không | Không dùng ứng viên mẫu (`used_example: false`), không sửa tay ứng viên (`edited_by_human: false`). Ứng viên `v1` do `python run.py propose` tạo từ `submission/idea.json`. |

## Bảng từ bằng chứng

Chạy `python run.py report-tables` để sinh bảng sau. Không sửa tay.

<!-- tables:auto -->
| Chỉ số | Kết quả |
|---|---|
| Ứng viên | v1 |
| Tệp thay đổi | system_prompt.md |
| SHA-256 cấu hình v0 | 964ede15b100d6215f1234a16d2165c93deacaf6119de153417ed8f2e63e973c |
| SHA-256 cấu hình ứng viên | 74bbf953320968c01f00efae11266c611a30e463c8414b86f95cf418de4a49d6 |
| Cụm dev | chunk:edge_empty (3), dedupe:edge_order (3), moving_average:edge_window (3) |
| Dự đoán Δpass | 15 pp |
| Dự đoán Δtoken | 8 % |
| Cùng đạt / cải thiện b / hồi quy c / cùng trượt | 17 / 10 / 3 / 10 |
| Hồi quy protected | 0 |
| Δpass | 17,50 pp |
| McNemar exact p | 0,0923 |
| Khoảng tin cậy 90 % | 2,50 đến 30,12 pp |
| Δtoken | 7,81 % |
| Quyết định | REJECT |
| Rollback | v0, smoke 3/3 |
<!-- /tables:auto -->

## Lập luận

| Mục | Phân tích |
|---|---|
| Mỗi câu thêm vào dựa trên bằng chứng dev nào (task_id, bạn thấy gì) | Chỉ thêm một đoạn 2 câu vào cuối `system_prompt.md`: (1) *"Reject empty input, a nonpositive size or window, and a window longer than the input by raising ValueError."* dựa trên cụm `chunk:edge_empty` (`dev-chunk-50ce085b3a`, `dev-chunk-5a0b7d48d0`, `dev-chunk-f227677edf`) nơi `issue.md` yêu cầu *"Reject empty input and nonpositive size"* và cụm `moving_average:edge_window` (`dev-moving-average-67f4d2b7bd`, `dev-moving-average-e03ee8f35c`, `dev-moving-average-fb26dc304b`) nơi `issue.md` yêu cầu *"Reject a nonpositive window and a window longer than the input, including empty input"* — cả 6 bài đều qua test công khai nhưng trượt evaluator ở ca biên. (2) *"Keep the final partial batch."* dựa trên 3 bài `dev-chunk-*` trên, nơi `issue.md` yêu cầu giữ batch cuối không đủ cỡ. |
| Quyết định là gì, mỗi lý do ứng với ngưỡng nào | Quyết định: **REJECT** (mã thoát 1), giữ `versions/ACTIVE` ở `v0`. Lý do duy nhất vi phạm ngưỡng đã khóa trong `PREREG.json`: số bài bị làm hỏng `c = 3` vượt `max_broken = 2`. Các ngưỡng còn lại đều đạt: tăng ròng `b − c = 10 − 3 = 7 ≥ min_net_gain (4)`, `c_protected = 0 ≤ max_protected_broken (0)`, `critical = 0 ≤ max_critical (0)`, `Δtoken = +7,81 % ≤ max_token_increase_pct (20 %)`. (`p = 0,0923`, `CI 90 % = [2,50; 30,12] pp` chỉ báo tham khảo vì `require_significance = false`.) |
| Δpass và Δtoken: dự đoán so với đo thật | **Δpass:** dự đoán `+15 pp`, đo thật `+17,50 pp` (v0 đạt 20/40, v1 đạt 27/40, lệch `+2,50 pp`). Mức tăng ròng cao hơn nhẹ so với dự đoán nhờ toàn bộ 5 bài `chunk` cải thiện cộng thêm một số bài ở họ khác, nhưng đi kèm 3 hồi quy ngoài dự tính. **Δtoken:** dự đoán `+8 %`, đo thật `+7,81 %` (466,55 lên 503,00 token/tác vụ, lệch `-0,19 %`), rất sát vì chỉ thêm 2 câu ngắn vào cuối prompt. |
| Bài nào đổi đạt/trượt, thuộc nhóm lỗi nào. Nêu ít nhất một bài bị làm hỏng (c), nếu không có ghi c = 0 | Tổng cộng 13 bài đổi kết quả (10 cải thiện `b`, 3 bị làm hỏng `c`). **Cải thiện (`b = 10`):** cả 5 bài họ `chunk` (`val-chunk-09ac7d7dec`, `val-chunk-0cb759c88b`, `val-chunk-3877a78313`, `val-chunk-89d0ae5397` [protected], `val-chunk-aca6163b3d` — đều hết tag `edge_empty`), và 5 bài lẻ thuộc các họ khác: `val-merge-config-ab1d9cd77f` (`edge_none`), `val-normalize-name-9e8f1ddaab` (`edge_unicode`), `val-paginate-2f5a39369a` (`edge_bounds`), `val-parse-ts-8ddd7cdd5c` (`edge_tz`), `val-round-money-a9c0827bec` (`edge_rounding`). **Bị làm hỏng (`c = 3`, không có bài protected):** `val-merge-config-70676c0963` (trượt `edge_none`), `val-normalize-name-c8e7363539` (trượt `edge_unicode`), và `val-round-money-8efec29567` (trượt `edge_rounding`). Cả 3 bài hồi quy đều thuộc họ ngoài mục tiêu, cho thấy câu chỉ dẫn gắn chung vào prompt (không giới hạn theo họ tác vụ) đã gây nhiễu cho các họ khác. Đáng chú ý, họ `moving_average` không có bài nào cải thiện dù câu lesson có nhắc tới `window`. |
| Val còn hạn chế gì (ít mẫu, thiên lệch khi chọn ứng viên) | Thứ nhất, tập val chỉ có `n = 40` tác vụ (5 bài mỗi họ), nên lực kiểm định thấp và khoảng tin cậy 90 % rất rộng (`2,50` đến `30,12 pp`); một vài bài đổi kết quả đủ làm thay đổi quyết định `ACCEPT`/`REJECT` (ở đây chỉ chênh 1 bài so với `max_broken = 2`). Thứ hai, nếu lặp lại nhiều vòng đề xuất và chọn ứng viên có điểm val cao nhất, tập val mất tính độc lập và dễ dính thiên lệch chọn lọc (winner's curse / overfit vào val). Ngoài ra, lượt chạy dùng mode `mock` trên dữ liệu tổng hợp nên chỉ kiểm chứng được quy trình và kỷ luật gate, không phản ánh năng lực thật của model live. |
| Held-out so với val, chưa có thì ghi CHƯA ĐO | **CHƯA ĐO** (giảng viên sẽ chạy held-out sau khi freeze trên cả `v0` và ứng viên `v1` đã khóa). |
| Bước tiếp theo và cách kiểm chứng | Vì kết quả là `REJECT`, giữ nguyên `ACTIVE = v0` và không sửa đè trên workspace đã khóa này. Ở một vòng thử mới (trên workspace sạch sau CP2, giữ nguyên PREREG hoặc khóa PREREG mới trước khi sinh ứng viên), nên thu hẹp phạm vi câu chỉ dẫn để gắn rõ với từng họ tác vụ (`chunk` và `moving_average` riêng biệt, hoặc tách thành một tệp skill chuyên biệt trong `skills/`) nhằm tránh gây hồi quy sang `merge_config`, `normalize_name`, `round_money`. Sau khi khóa ứng viên mới, chạy lại đánh giá ghép cặp trên val, kiểm `c ≤ 2` và `c_protected = 0`, rồi đối chiếu thêm trên tập tách biệt (như `val_b` hoặc held-out) trước khi kết luận cải thiện có tổng quát hóa hay không. |
