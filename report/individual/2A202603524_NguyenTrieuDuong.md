# Báo cáo cá nhân — Day18 Track3: Memory Systems for AI Agent

## Thông tin và cách tái hiện

- Họ và tên: Nguyễn Triệu Dương.
- MSSV: 2A202603524.
- Link repo và commit code đã chạy: https://github.com/tdisokay2/K5-L3A-Track3-Day18-NguyenTrieuDuong-2A202603524-MemorySystems4Agent. HEAD gốc: `fab9df1fdb1654067011e421e7fe56078792d5dc`. Kết quả được kiểm tra trên working tree dựa trên HEAD này trước khi tạo commit bài nộp; HEAD gốc chưa chứa phần hoàn thiện. Các log ghi SHA-256 của bốn module và file test để đối chiếu phiên bản thực chạy.
- Python, hệ điều hành, lệnh cài đặt và chạy: Python 3.11.9, Windows, pytest 8.4.2, môi trường `.venv`. Các lệnh chạy từ root repo bằng PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r lab/config/requirements.txt
.venv\Scripts\python.exe lab/tools/check_frozen.py
.venv\Scripts\python.exe lab/tools/test_lab.py lab/tests/autograder -q
.venv\Scripts\python.exe lab/tools/test_lab.py lab/tests/student -q
.venv\Scripts\python.exe lab/tools/test_lab.py -q
.venv\Scripts\python.exe lab/src/benchmark.py
.venv\Scripts\python.exe lab/src/benchmark.py
```

## Thiết kế CP1–CP3

Bài làm tách ba lớp memory. Baseline giữ toàn bộ user/assistant messages trong `SessionState` theo thread; mỗi lượt lấy fact từ các user messages trong thread đó, không tạo `User.md`. Advanced dùng recent messages theo thread, hồ sơ bền vững theo user và summary cho lịch sử cũ. Tạo `AdvancedAgent` mới với cùng `state_dir` vẫn đọc được hồ sơ từ đĩa, không cần chia sẻ dict giữa hai instance.

Trong `lab/src/memory_store.py`, `estimate_tokens()` dùng `ceil(len(text.strip()) / 4)`, trả 0 cho chuỗi rỗng. Hai agent dùng chung estimator cho token hội thoại và prompt. Đây là ước lượng theo ký tự, không phải tokenizer của một model cụ thể.

`UserProfileStore` lưu UTF-8 tại `profiles/<sha256(user_id)>/User.md`. Hash toàn bộ ID giúp tránh path traversal và phân biệt `A` với `a` trên Windows; `path_for()` kiểm tra đường dẫn sau resolve vẫn nằm trong root. Hash không mã hóa nội dung hay thay thế xác thực. Các hàm `read_text()`, `write_text()`, `edit_text()` và `file_size()` thực hiện CRUD: user chưa có file trả chuỗi rỗng, edit thay đúng một lần và trả False nếu không tìm thấy. Dung lượng được đo bằng byte thực trên đĩa.

Hồ sơ có tiêu đề `# User` và các dòng `- field: value`, gồm tên, nơi ở, nghề, style trả lời, sở thích, đồ uống, món ăn và thú cưng. `parse_facts()`/`format_facts()` đọc và ghi schema. `extract_profile_updates()` tách câu/mệnh đề và nhận dạng khẳng định ngôi thứ nhất, bỏ câu hỏi, yêu cầu nhắc lại, phủ định, nơi đi họp và câu đùa. Không dùng `expected_contains` hay tên riêng cố định của dataset trong agent.

Correction thay giá trị cũ của cùng field. Ví dụ ngoài dataset: “Tôi không còn ở Quy Nhơn, giờ tôi chuyển sang sống ở Bến Tre.” cập nhật nơi ở thành Bến Tre và giữ nguyên nghề. Khi trả lời, profile mới nhất được ưu tiên hơn summary cũ. `merge_facts()` giữ tối đa ba yêu cầu style bổ sung gần nhất, để yêu cầu giọng văn tự nhiên hơn không tự xóa yêu cầu bullet ngắn gọn; khi có dấu hiệu phủ định/thay đổi thì dùng yêu cầu mới. Đây vẫn là heuristic, chưa hiểu mọi mâu thuẫn ngôn ngữ.

`CompactMemoryManager.append()` đo summary + messages bằng cùng estimator. Khi vượt ngưỡng và có lịch sử cũ ngoài `keep_messages`, phần cũ được chuyển vào summary, recent giữ nguyên nội dung, thứ tự và role. Counter chỉ tăng khi thực sự có phần cũ được đưa vào summary. `summarize_messages()` kế thừa fact từ summary trước, áp dụng fact mới và giữ tối đa sáu trích đoạn khác nhau, mỗi đoạn tối đa 160 ký tự. Ngưỡng compact không phải trần tuyệt đối khi một message hoặc phần recent quá dài.

Hồ sơ tách theo user; messages, summary và counter tách theo thread. Hai agent từ chối user khác dùng lại thread đã có chủ sở hữu. `offline_answer()` chọn field theo từ khóa câu hỏi, trả fact đã biết hoặc báo chưa đủ thông tin. Cả hai agent dùng cùng extraction và cách trả lời, khác nhau ở phạm vi memory; phần bắt buộc chạy offline xác định và không gọi mạng.

## Hai bảng benchmark CP4

Số liệu lấy từ [lab/results/benchmark.txt](../../lab/results/benchmark.txt).

**Standard:** 10 conversation, 101 lượt training và 14 câu recall.

| Agent | Agent tokens only | Prompt tokens processed | Cross-session recall | Response quality | Memory growth (bytes) | Compactions |
|---|---:|---:|---:|---:|---:|---:|
| Baseline | 2655 | 11852 | 0.0000 | 0.0000 | 0 | 0 |
| Advanced | 3024 | 23314 | 1.0000 | 5.0000 | 531 | 0 |

**Long-Context Stress:** 1 conversation, 16 lượt training và 3 câu recall.

| Agent | Agent tokens only | Prompt tokens processed | Cross-session recall | Response quality | Memory growth (bytes) | Compactions |
|---|---:|---:|---:|---:|---:|---:|
| Baseline | 2770 | 21534 | 0.0000 | 0.0000 | 0 | 0 |
| Advanced | 2959 | 10343 | 1.0000 | 5.0000 | 607 | 15 |

Với mỗi câu recall, chuẩn hóa answer và từng chuỗi kỳ vọng bằng Unicode NFC rồi `casefold()`. Gọi `h` là số chuỗi kỳ vọng xuất hiện, `n` là tổng số chuỗi kỳ vọng: `R = 0` nếu `n = 0` hoặc `h = 0`; `R = 1` nếu `n > 0` và `h = n`; các trường hợp còn lại có `R = 0.5`. Công thức quality là `Q = 5 × R`. Hai chỉ số trong bảng là trung bình trên các câu recall của suite. Quality chỉ chấm độ phủ chuỗi, không phải đánh giá ngữ nghĩa độc lập; không phạt câu trả lời thừa hoặc chứa thêm fact sai. Test correction vì vậy kiểm tra cả giá trị cũ không xuất hiện.

`Agent tokens only` cộng `E(user) + E(assistant)` của mọi lượt training và recall, không cộng lại lịch sử. `Prompt tokens processed` cộng context xử lý mỗi lượt: Baseline tính toàn bộ lịch sử; Advanced tính profile + summary + recent, trong đó user hiện tại đã được append đúng một lần. Mô phỏng không có system prompt. Compact là xử lý local nên không tính token gọi model tạo summary, không đo chi phí API hay latency.

Memory growth là tổng byte profile của các user sau suite trừ trước suite; Baseline bằng 0. Compactions cộng counter trên mọi thread training và recall. Compact có thể xảy ra lúc append user hoặc assistant nên không đồng nghĩa số lượt hội thoại.

`run_agent_benchmark()` đưa từng conversation vào training thread riêng, hỏi recall ngay sau conversation đó và tạo thread mới cho từng câu hỏi. Cùng user tiếp tục dùng profile trong suite; chỉ hàm chấm được đọc `expected_contains`. `main()` tạo state tạm riêng cho từng cặp suite/agent và dùng `force_offline=True`; state được dọn khi kết thúc. Hai lần chạy cuối có stdout giống hệt nhau, đều thoát mã 0; cả hai output và kết quả đối chiếu được lưu trong log.

## Phân tích và test CP5

Ở Standard, Advanced đạt recall 1.0 nhưng xử lý 23.314 prompt token so với 11.852 của Baseline, tăng khoảng 96,7%. Thread ngắn chưa kích hoạt compact ở ngưỡng mặc định 600 token, trong khi profile vẫn được đưa vào mỗi prompt. Token hội thoại tăng từ 2.655 lên 3.024 vì câu trả lời recall có nội dung dài hơn câu báo chưa biết của Baseline.

Ở Stress, Advanced xử lý 10.343 prompt token so với 21.534, giảm khoảng 52,0%, với 15 lần compact. Token hội thoại vẫn tăng từ 2.770 lên 2.959. Giảm lịch sử phải xử lý lặp lại vì vậy không đồng nghĩa giảm số token user/assistant phát sinh. Compact có lợi ở thread dài, còn profile tạo thêm chi phí ở thread ngắn.

Memory trên đĩa tăng 531 byte ở Standard và 607 byte ở Stress. Hồ sơ giữ giá trị hiện tại thay vì nối toàn bộ lịch sử, nhưng giá trị dài, ghi chú và số user vẫn làm dung lượng tăng. Summary/recent nằm trong RAM và không thuộc chỉ số memory growth. Chưa có TTL hay decay. Recall sau tạo instance mới được kiểm tra bằng test; benchmark kiểm tra đổi thread trong cùng instance. Chưa thử khởi động lại toàn bộ máy.

Bốn test cá nhân trong `lab/tests/student/test_agents.py` dùng state tạm và dữ liệu ngoài dataset:

1. `test_user_markdown_read_write_edit`: đọc user chưa có, ghi/đọc lại bằng store mới, thay đúng một lần, trường hợp không tìm thấy, byte UTF-8, tách `A`/`a` và containment với ID traversal.
2. `test_compact_trigger`: compact nhiều lần, giữ chính xác hai message cuối, giữ tên Mai Chi trong summary, counter độc lập và summary ngắn hơn lịch sử đã thay thế.
3. `test_cross_session_recall`: so cùng thread/thread mới, tạo lại Advanced instance, correction Quy Nhơn → Bến Tre, bỏ nhiễu Hải Phòng/product manager và câu hỏi chứa nơi cũ, xử lý câu hỏi Unicode NFD, tách user và giữ preference bullet khi bổ sung yêu cầu giọng văn.
4. `test_compact_reduces_prompt_load_on_long_thread`: cùng 30 lượt dài cho hai agent, kiểm tra prompt Advanced nhỏ hơn, compact có xảy ra và tổng token bằng tổng user + response thực tế.

[Log core](../../lab/results/pytest-core.txt) ghi `FROZEN OK: 39/39`, 27 autograder test pass và toàn bộ **51 test pass**. [Log student](../../lab/results/pytest-student.txt) ghi **4 test cá nhân pass**. [Log benchmark](../../lab/results/benchmark.txt) ghi hai lần chạy thành công với output trùng nhau.

Lỗi đã phát hiện: mẫu “giờ chuyển sang…” ban đầu nhận “sống ở Bến Tre” thành nghề mới, làm mất `data engineer`. Đã loại các đích bắt đầu bằng “sống”, “ở” khỏi cập nhật nghề; test correction giữ assertion nghề và đã pass sau sửa. Ngoài ra, câu recall không có dấu hỏi như “mình nuôi con gì” từng bị ghi thành fact; đã bổ sung bộ lọc mẫu hỏi/nhắc lại trước extraction.

Giới hạn: regex có thể bỏ sót cách nói khác hoặc nhận nhầm hoạt động tạm thời; chưa hiểu đầy đủ phủ định, giả định và mỉa mai. Fact sai đã ghi có thể tiếp tục được nhắc lại đến khi có correction phù hợp. Summary giới hạn trích đoạn có thể mất chi tiết cũ hoặc giữ nhiễu. Recall Stress 1.0 chỉ chứng minh những fact profile được hỏi, chưa chứng minh giữ toàn bộ chi tiết bốn chủ đề tin tức. So khớp chuỗi không hiểu đồng nghĩa và có thể chấm đúng dù câu trả lời còn fact sai. Profile chưa có khóa ghi đồng thời/giao dịch; thread ownership trong instance chưa phải hệ thống phân quyền. Chưa đo RAM, latency hay kiểm chứng với LLM thật.

## Bonus và tự đánh giá

Không thực hiện bonus confidence threshold, memory decay hoặc live mode; không cài dependency live và không cần API key. Extraction phục vụ các field bắt buộc không được tính thêm bonus.

| Tiêu chí | Tự đánh giá | Căn cứ/giới hạn |
|---|---:|---|
| C1 | 5/5 | Estimator xác định, dùng chung, xử lý chuỗi rỗng |
| C2 | 10/10 | CRUD, tách user, containment và byte UTF-8 |
| C3 | 13/15 | Compact giảm prompt, giữ recent/fact; summary có thể mất chi tiết |
| C4 | 10/10 | Baseline nhớ cùng thread, quên thread mới, counter đúng |
| C5 | 15/15 | Profile trên đĩa, nhớ sau instance mới, context đủ ba lớp |
| C6 | 9/10 | Correction/nhiễu và tách user có test; regex chưa tổng quát |
| C7 | 10/10 | Sáu chỉ số và công thức quality công khai |
| C8 | 10/10 | Recall đúng thứ tự, thread riêng, hai lần state sạch |
| C9 | 5/5 | Bốn test có assertion thực và dữ liệu ngoài dataset |
| C10 | 9/10 | Báo cáo/log đầy đủ; chưa nộp link LMS |
| **Bắt buộc** | **96/100** | Điểm dự kiến, không thay kết luận của TA |
| B1 | 0/3 | Không thực hiện confidence threshold |
| B2 | 0/3 | Không thực hiện memory decay |
| B3 | 0/4 | Không thực hiện live mode |
| **Bonus** | **0/10** | Chấm riêng với phần bắt buộc |

## AI, tài liệu tham khảo và khó khăn

Có sử dụng **Codex** để đọc yêu cầu, hỗ trợ triển khai bốn module và bốn test, chẩn đoán lỗi, chạy kiểm tra/benchmark và soạn báo cáo tiếng Việt. Bằng chứng kiểm chứng gồm test có assertion, kiểm tra file khóa, hai lần benchmark state sạch và SHA-256 của code trong log.