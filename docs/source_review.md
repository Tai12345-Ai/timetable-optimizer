# Rà soát tài liệu đầu vào cho Chủ đề 8

Ngày rà soát: 2026-11-30. Tổng cộng **8 PDF, 350 trang vật lý**. Số trang bên dưới là số trang PDF bắt đầu từ 1, không phụ thuộc số in trên slide. Bản gốc được giữ tại `references/course_materials/`; SHA-256 và kích thước từng bản ở `references/course_materials/manifest.json`.

## 1. Những kết luận quyết định mô hình

**Đề tài cần giải là tối đa hóa số cặp lớp–môn được xếp lịch và được phân giáo viên.** Đề không đặt mục tiêu cân bằng tải giáo viên. Các ví dụ *Balanced course assignment* trong tài liệu khác chỉ dùng để học cách mô hình hóa năng lực giảng dạy, biến gán và cập nhật trạng thái; không được mang hàm mục tiêu min–max tải sang Chủ đề 8.

Nguồn quyết định phạm vi là [01-project-topic-1-.pdf](../references/course_materials/01-project-topic-1-.pdf), **trang 25–27**:

| Nội dung | Căn cứ trong PDF | Cách áp dụng |
|---|---|---|
| T giáo viên, N lớp, M môn; mỗi lớp cần một danh sách môn, mỗi giáo viên có một danh sách môn có thể dạy | Trang 25–26 | Một yêu cầu là một cặp lớp–môn; giáo viên chỉ được chọn từ tập đủ chuyên môn |
| Thời lượng mỗi môn là `d(m)` | Trang 25–26 | Tất cả yêu cầu cùng môn dùng cùng thời lượng; không chia thời lượng thành nhiều hoạt động tùy ý |
| Tuần gồm 5 ngày, mỗi ngày 2 buổi, mỗi buổi 6 tiết | Trang 25 | Chân trời 60 tiết |
| Một lớp không học hai lớp–môn đồng thời; một giáo viên không dạy hai lớp–môn đồng thời | Trang 25 | Hai nhóm ràng buộc không chồng lấn, theo lớp và theo giáo viên được chọn |
| Tối đa số lớp–môn được xếp lịch và phân giáo viên | Trang 25 | Mỗi yêu cầu có lợi ích bằng 1; cho phép bỏ yêu cầu; không tối đa tổng số tiết |
| Đầu ra `K`, rồi `x y u v`: lớp, môn, tiết bắt đầu, giáo viên | Trang 26 | Đầu vào/đầu ra đánh số từ 1; nội bộ mã nguồn đánh số từ 0 |
| Một thời điểm bắt đầu cho mỗi lớp–môn | Trang 26–27 | Dự án diễn giải thành một khối liên tiếp dài `d(m)`. Đây là diễn giải mô hình được công khai |
| Cấm một khối đi qua ranh giới buổi hay ngày? | **Không có câu cấm rõ trong trang 25–27** | Có ba chính sách thời gian, phải ghi chính sách trong mọi kết quả; xem dưới đây |

### Quyết định về chỗ chưa được đề đặc tả rõ

Mặc định chương trình dùng `policy="session"`: một khối phải nằm trọn trong một buổi 6 tiết. Đây là **giả định vận hành của bản triển khai**, không phải câu ràng buộc được trích nguyên từ đề. Hai chế độ bổ sung là `day` (không vượt ngày 12 tiết) và `week` (chỉ giới hạn 60 tiết). Chính sách `week` coi các tiết liên tiếp trong chỉ số tuần là liên tiếp trong mô hình, kể cả qua ranh giới buổi/ngày. Không so sánh trực tiếp điểm số giữa các chính sách như thể cùng một bài toán.

Đề không ghi `d(m) ≤ 6`. Vì vậy trình đọc chỉ yêu cầu thời lượng nguyên dương. Một môn có thời lượng vượt độ dài khối của chính sách đang dùng sẽ không có vị trí hợp lệ và có thể bị bỏ. Không biến một giới hạn thời gian giả định thành lỗi cú pháp đầu vào.

Đề mô tả `K` là số nguyên dương, nhưng có đầu vào mà không yêu cầu nào có giáo viên phù hợp. Dự án mở rộng hợp lý để nhận và xuất `K = 0`; đây là nghiệm khả thi rỗng cho mục tiêu đếm. Đề không cho phòng học, lịch bận của giáo viên, ngày nghỉ riêng, trọng số môn, cặp xung đột sinh viên giữa hai lớp, tải tối đa hay ưu tiên buổi. Bản cơ sở không tự thêm các thuộc tính đó.

Ví dụ ở trang 27 có 12 yêu cầu và đầu ra xếp đủ 12. Vì không thể xếp nhiều hơn tổng số yêu cầu, **điểm 12 là tối ưu của đúng ví dụ này**. Điều đó không phải một kết quả benchmark mới của sáu thuật toán.

## 2. Bảng kiểm đủ tám tài liệu

| Mã | Tệp | Số trang | Vai trò trong dự án |
|---|---|---:|---|
| C01 | `01-project-topic-1-.pdf` | 49 | Nguồn đặc tả chính; chỉ Chủ đề 8, trang 25–27, quyết định phạm vi bài toán |
| C02 | `02-week06-Modelling.pdf` | 26 | CSP/COP; biến, miền, ràng buộc, mục tiêu; kỹ thuật mô hình hóa và quay lui |
| C03 | `03-week04-05-linear-programming-1-.pdf` | 74 | Mô hình tuyến tính, miền khả thi, simplex và ví dụ OR-Tools LP; nền cho mô hình MILP mở rộng |
| C04 | `04-week10-Constraint-Programming.pdf` | 104 | CP, lan truyền, tìm kiếm, biến phụ, heuristic first-fail; ví dụ CP-SAT |
| C05 | `05-Baitapthuchanh_So2.pdf` | 2 | Bài SQL/T-SQL môn CSDL IT3090; đã kiểm tra nhưng **không dùng để thiết kế thuật toán xếp lịch** |
| C06 | `06-Balanced-course-assignment.pdf` | 6 | Ví dụ phân công môn có tải min–max; chỉ mượn ý tưởng miền giáo viên và quay lui |
| C07 | `07-branch-and-bound-algorithm.pdf` | 37 | Nghiệm incumbent, cận, cắt nhánh; cách hiểu chứng nhận tối ưu |
| C08 | `08-week11-12-heuristic.pdf` | 52 | Greedy, nhiều thứ tự xây dựng, local search, lân cận, Metropolis |

Đã trích xuất văn bản theo từng trang bằng `pypdf`, đối chiếu phần liên quan và kiểm tra trực quan các trang ví dụ/mã nguồn ảnh quan trọng. Nhiều trang bìa và trang code là ảnh; không coi một trang không trích xuất được chữ là trang không có nội dung. Đây là rà soát nguồn để thiết kế và giải thích, không phải sao chép toàn bộ bài giảng vào dự án.

## 3. Rà soát chi tiết và giới hạn sử dụng

### C01 — Đề bài project

Nguồn: [01-project-topic-1-.pdf](../references/course_materials/01-project-topic-1-.pdf).

| Trang PDF | Nội dung dùng | Giới hạn |
|---|---|---|
| 25 | Phát biểu Class–Course–Teacher Assignment and TimeTabling; dữ liệu, hai loại không chồng lấn, mục tiêu | Không suy ra thêm tiêu chí đẹp lịch hay cân bằng tải |
| 26 | Định dạng `T N M`, các danh sách kết thúc bởi 0, thời lượng, định dạng nghiệm | Phải giữ thứ tự T–N–M; không đổi thành N–M–T |
| 27 | Ví dụ 3 giáo viên, 5 lớp, 4 môn, 12 yêu cầu | Dùng để kiểm tra parse/validate; không đủ để kết luận hiệu năng |
| 31–33 | Chủ đề khác về xếp lịch có phòng | Không nhập ràng buộc phòng của chủ đề khác vào Chủ đề 8 |
| Các trang còn lại | Đã xác định là các chủ đề khác/giới thiệu | Không dùng làm đặc tả Chủ đề 8 |

### C02 — Modelling

Nguồn: [02-week06-Modelling.pdf](../references/course_materials/02-week06-Modelling.pdf).

| Trang PDF | Khái niệm | Cách dùng trong Topic8 |
|---|---|---|
| 5 | CSP = (X,D,C), COP bổ sung hàm mục tiêu f | Tách dữ liệu, biến quyết định, miền, ràng buộc và mục tiêu |
| 6–7 | Ví dụ N-queens/Sudoku | Học cách xác định biến và miền; không dùng ràng buộc bàn cờ |
| 8–11 | Balanced Class Teacher Assignment; năng lực, lịch lớp đã biết, xung đột, min–max credit | Tái sử dụng biến gán giáo viên/miền chuyên môn. Topic8 đồng thời chọn thời gian, cho phép bỏ yêu cầu và có mục tiêu khác |
| 12–15 | Phân bổ môn vào học kỳ với tiên quyết và min–max tín chỉ | Không thêm tiên quyết hay giới hạn tín chỉ vào Topic8 |
| 18 | Yêu cầu mô hình hóa mini-project | Làm rõ mô hình trước khi viết thuật toán |
| 20–25 | Backtracking, kiểm tra nghiệm bộ phận, cập nhật/khôi phục | Nguyên tắc đặt/xóa hoạt động, tránh rò trạng thái khi đổi lịch |

### C03 — Linear programming

Nguồn: [03-week04-05-linear-programming-1-.pdf](../references/course_materials/03-week04-05-linear-programming-1-.pdf).

| Trang PDF | Khái niệm | Cách dùng và giới hạn |
|---|---|---|
| 5–8 | Dạng chuẩn tuyến tính, biến không âm, đổi chiều min/max, chuẩn hóa | Viết hàm mục tiêu đếm và các tổng ràng buộc tuyến tính |
| 10–14 | Miền khả thi, nghiệm tối ưu, vô nghiệm/không bị chặn | Phân biệt trạng thái giải; không suy luận status từ giá trị mục tiêu |
| 17–46 | Slack, nghiệm cơ sở, bảng simplex/pivot | Nền tảng LP. Không chép thuật toán simplex để thay cho solver tổ hợp |
| 51–57 | Simplex hai pha và biến giả | Hiểu LP khả thi; không phải kỹ thuật destroy–repair hay mô hình timetable |
| 70–72 | Cài OR-Tools; ví dụ LP với GLOP, `NumVar`, `Maximize`, `Solve` | Tham khảo vòng đời mô hình. `NumVar` liên tục và GLOP **không bảo đảm lịch nguyên**; Topic8 dùng biến nhị phân và backend MILP |

Mô hình MILP theo thời gian trong dự án là phần xây dựng cho Topic8, không được ghi là mô hình được cung cấp sẵn ở PDF này. Nới lỏng biến nhị phân thành `[0,1]` chỉ tạo một bài LP cho cận trên; các giá trị phân số không được xuất thành lịch.

### C04 — Constraint programming

Nguồn: [04-week10-Constraint-Programming.pdf](../references/course_materials/04-week10-Constraint-Programming.pdf).

| Trang PDF | Khái niệm | Cách dùng và giới hạn |
|---|---|---|
| 11–12 | CSP/COP, graph coloring | Trình bày khác nhau giữa khả thi và tối ưu |
| 20–26 | Họ phương pháp; constructive/perturbative; complete/incomplete | Phân nhóm greedy, CP/MILP và metaheuristic. Có giới hạn thời gian không đồng nghĩa chứng minh tối ưu |
| 29–31 | Model + Search; branch and propagate | Cơ sở giải thích CP-SAT ở mức phương pháp |
| 37–47 | Global constraints, hoạt động không chồng lấn, nhất quán/lan truyền | Mô hình interval và `NoOverlap` lấy API cụ thể từ tài liệu OR-Tools hiện hành |
| 58–59 | Domain store, truyền ràng buộc AC3 | Nền khái niệm; không khẳng định CP-SAT chỉ chạy AC3 |
| 61–68 | Chọn mô hình, biến phụ, ràng buộc dư, phá đối xứng | Chỉ thêm ràng buộc dư/cận khi chứng minh hợp lệ; không tùy ý cố định giáo viên đầu tiên |
| 70–76 | Backtracking, branching, first-fail, MRV | Greedy/MRV ưu tiên yêu cầu ít lựa chọn khả thi. Đây là heuristic tìm kiếm, không có bảo đảm tối ưu cho Topic8 |
| 81–82 | `allDifferent` như ràng buộc toàn cục | `allDifferent(start)` không đủ tránh chồng lấn khi thời lượng > 1 |
| 84–85 | Ví dụ `CpModel`, biến nguyên, điều kiện `OnlyEnforceIf`, `CpSolver` | Tham khảo tổ chức mô hình; hình code có một print “Maximum” không thay cho khai báo mục tiêu rõ ràng |
| 92–99 | Phân bổ môn học theo học kỳ và mã OR-Tools | Ví dụ cú pháp, không phải lời giải Topic8; không mang tiên quyết/tải vào mô hình |

Slide trang 3 ghi nội dung dựa trên Pascal Van Hentenryck và Yves Deville. Không gán toàn bộ bộ PDF cho hai tác giả này hay tự đặt năm xuất bản khi tệp không cung cấp đủ thông tin.

### C05 — Bài thực hành CSDL số 2

Nguồn: [05-Baitapthuchanh_So2.pdf](../references/course_materials/05-Baitapthuchanh_So2.pdf), **trang 1–2**.

Nội dung là bài IT3090 về SQL/T-SQL: tạo bảng CSDL bóng đá, khóa chính/khóa ngoại, ràng buộc miền và truy vấn. Tệp đã được đọc để xác định độ liên quan. Không có greedy, CP, heuristic hay benchmark timetabling trong tệp này. Không viện dẫn nó để giải thích thuật toán và không tự phát sinh một mô-đun SQL trong phạm vi bài tập lớn.

### C06 — Balanced course assignment

Nguồn: [06-Balanced-course-assignment.pdf](../references/course_materials/06-Balanced-course-assignment.pdf).

| Trang PDF | Nội dung | Giới hạn |
|---|---|---|
| 3 | Giáo viên đủ chuyên môn; cặp môn xung đột đã có; tải = số môn; tối thiểu tải lớn nhất | Là bài khác: tất cả môn phải gán, thời gian không là biến quyết định, mục tiêu không phải đếm số yêu cầu xếp được |
| 4 | Ví dụ 4 giáo viên, 12 môn, đáp án tải 3 | Không dùng số 3 làm nghiệm chuẩn hay số liệu Topic8 |
| 5 | Backtracking/B&B, `Sol[i]`, `nbTeach`, `maxLoad` | Ý tưởng miền gán và rollback; không dùng công thức cắt nhánh min–max tải cho mục tiêu đếm |

### C07 — Branch and bound

Nguồn: [07-branch-and-bound-algorithm.pdf](../references/course_materials/07-branch-and-bound-algorithm.pdf).

| Trang PDF | Khái niệm | Cách dùng |
|---|---|---|
| 5–8 | Quay lui, kiểm tra tính khả thi, update/recover | Duy trì lịch từng phần đúng khi thử thay đổi |
| 19–20 | Incumbent và cận để cắt nhánh | Với bài **max**, nghiệm khả thi cho cận dưới, cận lạc quan cho cận trên |
| 22–24 | Cận TSP dựa trên `cmin` | Chỉ là ví dụ bài giảng; không áp trực tiếp công thức TSP vào timetable |
| 25–26 | Incumbent tốt, cận chặt, thứ tự xét, B&B tổng quát | Greedy khởi tạo có thể hỗ trợ solver; giải thích điều kiện chứng nhận tối ưu |

Trong Topic8, nếu nghiệm tốt nhất có `K` và một cận trên toàn cục hợp lệ là `U`, thì `K ≤ K* ≤ U`. Chỉ khi khép cận, hoặc solver báo trạng thái chứng minh tối ưu hợp lệ, mới kết luận tối ưu. Cận của một bài sửa cục bộ trong LNS không tự trở thành cận của toàn bộ bài gốc.

### C08 — Heuristic

Nguồn: [08-week11-12-heuristic.pdf](../references/course_materials/08-week11-12-heuristic.pdf).

| Trang PDF | Khái niệm | Cách dùng và giới hạn |
|---|---|---|
| 4–6 | Đổi tốc độ/chất lượng; khung greedy, chọn rồi kiểm tra | Baseline xây dựng lịch khả thi |
| 12–14 | 0/1 knapsack; trang 13 thử nhiều thứ tự | Portfolio thứ tự: ít giáo viên, ngắn trước, độ thiếu tài nguyên. Không coi dài trước luôn đúng vì mục tiêu là số yêu cầu |
| 16–19 | Multi-knapsack, first-fit/best-fit | Ý tưởng đóng gói khoảng trống; phải kiểm tra cả tài nguyên lớp lẫn giáo viên |
| 21–22 | TSP nearest neighbor và nhiều điểm xuất phát | Lấy nguyên tắc đa khởi tạo; không lấy bảo đảm từ TSP |
| 27–29 | Balanced assignment | Cùng lưu ý mục tiêu khác như C02/C06 |
| 31–36 | Trạng thái, lân cận, hill climbing | Đặt/dời/đổi giáo viên/loại rồi chèn lại yêu cầu |
| 43–46 | Cực trị địa phương, plateau, first/best improvement, lân cận nhiều giai đoạn, ngẫu nhiên | Động cơ cho ILS và nhiều phép destroy–repair |
| 47 | Metropolis cho phép bước xấu với xác suất | Cơ sở SA; nhiệt độ, lịch làm nguội và hiện thực cụ thể là lựa chọn dự án, không có đầy đủ sẵn trong slide |
| 49–50 | Move/swap trên bài phân hoạch, N-queens | Chuyển khái niệm sang timetable, kiểm tra lại tài nguyên và thời lượng |

Trang 48 là slide trống khi kiểm tra trực quan. Các phần trăm thành công trên ví dụ N-queens ở trang 38–42 không được dùng làm dự báo chất lượng cho Topic8. PDF không cung cấp sẵn một solver ILS/LNS hoàn chỉnh; tài liệu GOAL, ALNS và OR-Tools được dẫn riêng để mở rộng.

## 4. Ranh giới giữa bài giảng, nguồn ngoài và đóng góp dự án

| Thành phần | Nguồn gốc |
|---|---|
| Định dạng bài toán và mục tiêu | C01, trang 25–27 |
| Nguyên lý mô hình/CP/greedy/local search/B&B | C02–C04, C06–C08 theo các trang ở trên |
| Optional interval, `NoOverlap`, trạng thái CP-SAT, API MIP | Tài liệu chính thức OR-Tools; xem `references.bib` và `references/sources.json` |
| Inspiration ejection/đổi lịch đệ quy | Tài liệu thuật toán FET; không sao chép toàn bộ mã FET |
| Inspiration phối hợp SA–ILS | Bài báo GOAL của tác giả; bài gốc giải XHSTT, không đúng nguyên xi mục tiêu Topic8 |
| Destroy–repair/LNS và ý tưởng thích nghi | Tài liệu/thư viện ALNS; LNS trong dự án không tự động được gọi là ALNS nếu không có chọn toán tử thích nghi |
| Mô hình interval, time-indexed MILP, các lân cận và mã nguồn Topic8 | Thiết kế/hiện thực mới trong dự án này |
| Dữ liệu sinh theo đề | Bộ dữ liệu tổng hợp của dự án; không gắn nhãn benchmark chính thức |
| XHSTT/CB-CTT | Benchmark công khai cho biến thể timetabling khác; giữ bản gốc và ghi rõ mọi chuyển đổi |

Thông tin tác giả/năm không rõ trên tài liệu người dùng được để trống, không đoán. Bảng kết quả thực nghiệm chỉ được tạo từ log chạy thật và validator; tài liệu rà soát này không gán điểm hay thời gian giả định cho phương pháp nào.
