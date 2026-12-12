# Phương pháp giải Chủ đề 8

Tài liệu này mô tả **mô hình và mã đã triển khai** trong dự án. Kết quả chạy nằm trong các tệp báo cáo/CSV sinh từ benchmark; ở đây không gán trước thứ hạng hay thời gian cho thuật toán. Căn cứ bài giảng theo từng trang được trình bày trong [source_review.md](source_review.md). Danh mục nguồn ngoài có tại [references.bib](references.bib) và [sources.json](../references/sources.json).

## 1. Phạm vi chính xác của bài toán

Theo đề gốc C01, trang PDF 25–27, cần chọn giáo viên và thời điểm bắt đầu cho các cặp lớp–môn trong một tuần 60 tiết, sao cho không trùng lịch của lớp hoặc giáo viên, và **tối đa số cặp được xếp hoàn chỉnh**. Một môn dài 2 tiết và một môn dài 6 tiết đều đóng góp 1 vào mục tiêu nếu được xếp. Đây không phải mục tiêu cân bằng tải ở tài liệu *Balanced course assignment*.

Không thêm phòng học, độ rỗng lịch, giáo viên yêu thích, tải tối đa hay bắt buộc xếp đủ. Những thuộc tính đó có thể là hướng mở rộng, nhưng sẽ tạo bài toán và thang điểm khác. Mã không chia một lớp–môn thành nhiều buổi: một yêu cầu là một khoảng liên tiếp.

Đề nêu cấu trúc 5 ngày × 2 buổi × 6 tiết nhưng không viết rõ cấm khối đi qua buổi. Dự án công khai ba cách diễn giải:

| `policy` | Độ dài đoạn b | Ràng buộc bổ sung | Vai trò |
|---|---:|---|---|
| `session` | 6 | Khối nằm trọn trong một buổi | Mặc định của bản triển khai; là giả định vận hành |
| `day` | 12 | Khối nằm trọn trong một ngày | Phân tích độ nhạy theo cách hiểu đề |
| `week` | 60 | Chỉ giới hạn trong 60 tiết | Mô hình chỉ số tiết liên tục trong tuần |

Một khối vượt buổi/ngày dưới `week` là diễn giải toán học, không khẳng định nhà trường dạy xuyên giờ nghỉ. Cần chốt chính sách với giảng viên trước khi nộp. Mọi phương pháp trong một bảng so sánh phải dùng cùng chính sách.

## 2. Mô hình toán học chung

### 2.1. Tập dữ liệu và miền thời gian

Ký hiệu:

- C là tập lớp, G là tập giáo viên, M là tập môn.
- R = {(c,m): lớp c yêu cầu môn m} là tập yêu cầu; Q = |R|.
- Với yêu cầu r, c(r) là lớp, m(r) là môn, d_r = d(m(r)) là thời lượng nguyên dương.
- E_r ⊆ G là những giáo viên có thể dạy môn m(r).
- H = 60; trong chương trình, tiết bắt đầu là số nguyên từ 0. Tệp đầu ra cộng 1.

Với độ dài đoạn b ∈ {6,12,60}, miền bắt đầu của một yêu cầu là:

\[
S_r(b)=\{s\in\mathbb Z:0\le s\le H-d_r,\quad (s\bmod b)+d_r\le b\}.
\]

Nếu E_r rỗng hoặc S_r rỗng, yêu cầu không thể được xếp trong mô hình đã chọn. Nó vẫn là một yêu cầu của dữ liệu gốc và vẫn được ghi trong danh sách chưa xếp; không được lặng lẽ xóa khỏi mẫu số Q khi tính tỷ lệ đáp ứng. Đề giới hạn T,N,M trong 1..100, do đó Q có thể tới 10.000.

### 2.2. Biến và ràng buộc

Biến hiện diện y_r ∈ {0,1} cho biết có xếp r hay không. Nếu y_r = 1, chọn g_r ∈ E_r và s_r ∈ S_r. Khoảng chiếm tài nguyên là nửa mở [s_r, s_r + d_r), để hai khối có điểm kết thúc/bắt đầu bằng nhau không bị coi là chồng lấn.

Với mọi cặp r ≠ q cùng lớp và đều được chọn:

\[
c(r)=c(q),\ y_r=y_q=1
\Rightarrow (s_r+d_r\le s_q)\lor(s_q+d_q\le s_r).
\]

Với mọi cặp đều được chọn và có cùng giáo viên:

\[
g_r=g_q,\ y_r=y_q=1
\Rightarrow (s_r+d_r\le s_q)\lor(s_q+d_q\le s_r).
\]

Hàm mục tiêu duy nhất:

\[
\max K=\sum_{r\in R}y_r.
\]

Mỗi yêu cầu được chọn nhiều nhất một lần. Giáo viên được quyết định đồng thời với thời gian, không gán cố định bằng greedy rồi bắt mọi thuật toán tuân theo gán đó. Nghiệm rỗng K = 0 luôn khả thi khi cho phép bỏ mọi yêu cầu. Vì vậy solver báo vô nghiệm cho mô hình cơ sở là dấu hiệu cần kiểm tra mô hình/triển khai, không phải kết luận rằng dữ liệu không xếp đủ.

### 2.3. Cận trên chung để diễn giải chất lượng

`cardinality_upper_bound()` loại khỏi tập xét cận những yêu cầu không có giáo viên/miền thời gian, rồi tính hai phép nới lỏng:

1. Với mỗi lớp, sắp thời lượng tăng dần và đếm số yêu cầu ngắn nhất có tổng thời lượng không quá 60. Cộng các số đếm theo lớp được U_class.
2. Gom toàn bộ giáo viên thành một tài nguyên dung lượng 60T. Đếm nhiều nhất các yêu cầu ngắn nhất có tổng thời lượng không quá 60T, được U_teacher.

Đặt U = min(U_class, U_teacher). Mọi lịch hợp lệ đều thỏa cả hai giới hạn dung lượng nên K ≤ K* ≤ U. Việc bỏ qua năng lực cụ thể, chồng lấn giữa hai nhóm tài nguyên và phân mảnh buổi chỉ làm bài nới lỏng dễ hơn. U có thể lỏng: nhiều khối dài 4 không thể lấp hoàn hảo buổi 6 tiết dù tổng thời lượng tuần còn đủ.

Nếu một heuristic tìm được K = U thì nó đã có **chứng nhận tối ưu bằng cận**, dù cơ chế tìm kiếm là heuristic. Nếu K < U thì chưa thể kết luận khoảng cách thật là U − K; đó chỉ là khoảng chưa khép cận. Nguyên lý incumbent/cận dựa trên C07, trang 19–26, với chiều cận được đổi từ ví dụ min sang bài max.

## 3. Cấu trúc mã chung và kiểm tra tính đúng

`timetable/core.py` chứa:

| Thành phần | Ý nghĩa |
|---|---|
| `Instance` | Danh sách môn của lớp, năng lực giáo viên, thời lượng và metadata |
| `Request` | Một cặp lớp–môn với ID, thời lượng và tập giáo viên phù hợp |
| `Assignment(teacher, start)` | Gán một giáo viên và một tiết bắt đầu, bất biến |
| `Solution.assignments` | Từ điển `request_id -> Assignment`; số phần tử là K |
| `Schedule` | Lịch bộ phận khả thi, hai nhóm bitmask chiếm dụng 60 bit |
| `valid_starts()` | Miền thời gian theo chính sách `session/day/week` |
| `validate_solution()` | Bộ kiểm độc lập bằng mảng từng tiết, không gọi lại logic bitmask |

Các solver có cùng giao diện:

```python
solution = solve(instance, time_limit=10.0, seed=0, policy="session", **options)
```

Các tệp trong `timetable/solvers/` triển khai **9 phương pháp chia thành 4 nhóm thuật toán tách biệt** cùng dùng chung giao diện và bộ kiểm độc lập `validate_solution()`:

1. **Nhóm 1 — Chính xác IP & Đồ thị:** `mip.py` (0–1 ILP phân rã biến `u[c,m,s]`/`v[t,m,s]` với SCIP/CBC) cùng `timetable/bounds.py` (`exact_uniform` giải đúng bằng luồng cực đại + tô cạnh König cho mọi thời lượng đồng nhất `d`, và cận nới lỏng cấu hình `relaxation_bound`).
2. **Nhóm 2 — Lập trình Ràng buộc & Matheuristic:** `cp_sat.py` (optional interval + `NoOverlap` + cắt đóng gói buổi/ngày) và `lns.py` (Adaptive Conflict-Cluster CP-LNS với mảng owner `O(d)`, mở rộng vùng kiểu VNS và cache vùng UNSAT).
3. **Nhóm 3 — Heuristic xây dựng & Tìm kiếm quỹ đạo khả thi:** `greedy.py` (portfolio 5 thứ tự + `_dirty_pool` + `_augment_teacher_insert`), `ils.py` (Dirty-ILS + đường tăng đổi giáo viên + chuỗi đẩy), `sa.py` (Simulated Annealing với dirty repair giới hạn bước).
4. **Nhóm 4 — Tìm kiếm Có Trí nhớ/Xung đột, Quần thể Tiến hóa Lai & HYB v2:** `tabu_gls.py` (Guided Tabu Search với Strategic Oscillation), `memetic.py` (Memetic Algorithm với 3 phép lai bảo toàn cấu trúc & Path Relinking), `hybrid.py` (HYB v2 kết hợp `exact_uniform` + Tabu-GLS + Dirty-ILS/SA).

`Solution` lưu K, lịch, trạng thái, thời gian thực, cận, seed, trace cải thiện và thông tin thuật toán. Bộ kiểm xác nhận đúng yêu cầu, năng lực giáo viên, độ dài/miền, ranh giới thời gian và mọi va chạm tài nguyên. Việc kiểm bằng một cách biểu diễn khác giúp phát hiện lỗi mà các hàm xây dựng lịch dùng chung có thể cùng mắc.

## 4. Greedy: nhiều thứ tự và chọn vị trí giữ khả năng xếp tiếp

### 4.1. Vì sao không dùng một thứ tự duy nhất?

“Khó trước” bảo vệ yêu cầu ít giáo viên, còn “ngắn trước” có lợi cho mục tiêu đếm. Hai tiêu chí có thể mâu thuẫn. Vì vậy baseline thử một portfolio cố định các lượt xây dựng độc lập và giữ lịch tốt nhất trong cùng ngân sách. Đây là cách áp dụng gợi ý thử nhiều thứ tự của C08, trang 13, cùng first-fail/MRV ở C04, trang 74–76.

Thứ tự thực tế:

| Tên trong code | Ưu tiên |
|---|---|
| `scarcity` | Ít giáo viên trước, ngắn trước, lớp có nhu cầu lớn hơn trước |
| `shortest` | Ngắn trước, rồi ít giáo viên |
| `demand` | Tỷ số số giáo viên / số yêu cầu của môn nhỏ trước, rồi thời lượng ngắn |
| `mrv` | Trong cửa sổ 12 yêu cầu, chọn yêu cầu có ít cặp giáo viên–bắt đầu khả thi nhất |
| `longest` | Ít giáo viên trước, sau đó dài trước; chỉ là một biến thể được thử |

MRV ở đây là bản cửa sổ để giảm chi phí, không tính lại toàn bộ Q yêu cầu sau mọi bước. Thứ tự `longest` được giữ như một đối chứng trong portfolio; dự án không tuyên bố dài trước tối ưu cho mục tiêu số lượng.

### 4.2. Chọn giáo viên và vị trí

Một phép AND bitmask kiểm tra đoạn cần dùng có giao với lịch lớp hoặc giáo viên không. Bộ chọn quét các giáo viên đủ chuyên môn để tìm miền vị trí rảnh. Nó xếp hạng giáo viên theo nhu cầu còn lại và thời gian rảnh, sau đó tính điểm vị trí chi tiết trên tối đa 12 giáo viên đứng đầu. Trong một lượt không bị hết giờ giữa chừng, quy tắc này vẫn tìm được một vị trí nếu tồn tại giáo viên có vị trí rảnh, nhưng không đảm bảo chọn được vị trí tốt nhất cho tương lai.

Một proxy nhu cầu của giáo viên t là tổng d_r / |E_r|² trên các yêu cầu chưa xử lý mà t có thể dạy. Yêu cầu chỉ có một giáo viên góp áp lực nhiều hơn yêu cầu có nhiều lựa chọn. Điểm vị trí còn phạt sự tăng số đoạn rảnh bị tách, cộng tiêu chí phụ về vị trí trong buổi/tuần để phá hòa. Đây là **điểm xây dựng lịch**, không đổi hàm mục tiêu K thành hàm đa mục tiêu.

Greedy thuần xét các đầu mút đoạn bắt đầu khả thi và ranh giới buổi/ngày. Các lượt sửa ngẫu nhiên của ILS/SA bổ sung tối đa 6 vị trí bên trong để mở rộng lân cận. Tất cả vị trí cuối cùng vẫn phải qua kiểm tra khả thi.

```text
best <- lịch rỗng
cho từng thứ tự trong portfolio khi còn giờ:
    S <- lịch rỗng
    cho từng yêu cầu theo thứ tự:
        tìm giáo viên + bắt đầu khả thi có điểm xây dựng thấp
        nếu có thì chèn; nếu không thì bỏ qua
    cập nhật best theo số yêu cầu
trả best
```

Ngân sách ngắn có thể chỉ cho phép một phần portfolio; `variants_completed_or_started` ghi các lượt đã thực sự chạy. Greedy không xóa/đổi quyết định của một lượt đã xây, nên có thể bị kẹt dù còn cách tái bố trí để xếp thêm.

## 5. CP-SAT: mô hình optional interval

Triển khai: `timetable/solvers/cp_sat.py`. Tham khảo API interval/`NoOverlap` từ [OR-Tools Job Shop](https://developers.google.com/optimization/scheduling/job_shop) và tài nguyên thay thế từ [flexible_job_shop_sat.py](https://github.com/google/or-tools/blob/stable/examples/python/flexible_job_shop_sat.py). Mô hình Topic8 dưới đây là phần xây dựng riêng: bỏ các ràng buộc trước–sau và mục tiêu makespan của ví dụ job shop.

Với mỗi yêu cầu có miền không rỗng:

- Tạo biến bắt đầu s_r có miền S_r, và biến hiện diện y_r.
- Tạo một interval lớp I_r = [s_r, s_r + d_r), chỉ hiện diện khi y_r = 1.
- Với mỗi t ∈ E_r, tạo biến a_rt và một interval giáo viên J_rt dùng **cùng s_r**, chỉ hiện diện khi a_rt = 1.
- Thêm tổng a_rt trên E_r bằng y_r.

Như vậy khi bỏ yêu cầu thì mọi a_rt bằng 0; khi chọn yêu cầu thì đúng một giáo viên được chọn. Áp `NoOverlap` lên các I_r của mỗi lớp và các J_rt của mỗi giáo viên, rồi `maximize(sum(y_r))`. Không chỉ dùng `allDifferent(s_r)`: hai khối bắt đầu khác nhau vẫn có thể chồng lấn nếu d_r > 1.

Nghiệm greedy có thể được đưa vào dưới dạng hint. Trong cấu hình mặc định của lượt giải toàn cục khi chưa có hint, CP-SAT tự chạy greedy với ngân sách tối đa min(0,10 giây, 10% tổng ngân sách), tính trong deadline chung. Tùy chọn `warm_start=False` cho phép chạy đối chứng không khởi tạo greedy. Hint hướng dẫn tìm kiếm; nó không cố định các gán trong bài CP toàn cục. Mô hình cũng đặt cận K ≥ K_incumbent và K ≤ U; hai bất đẳng thức này giữ ít nhất một nghiệm tối ưu nếu incumbent đã được kiểm khả thi và U hợp lệ.

CP-SAT có thể trả nghiệm khả thi trước khi chứng minh tối ưu. Trạng thái `FEASIBLE` khác `OPTIMAL`; `UNKNOWN` không đồng nghĩa vô nghiệm. Dự án lưu `solver_status`, thời gian trước khi gọi solver gốc, số nhánh/xung đột và cận. Trường này mang tên `model_build_time` trong JSON nhưng tính từ đầu lời gọi nên bao gồm cả khởi tạo/import/kiểm tra trước dựng mô hình; không được cộng nó thêm với `seed_wall_time`. Tham khảo [trạng thái chính thức](https://developers.google.com/optimization/cp/cp_solver). Các giới hạn gap trong solver được đặt 0 khi dùng trạng thái tối ưu làm chứng nhận.

Độ lớn biểu diễn xấp xỉ Q interval lớp cộng tổng |E_r| interval giáo viên, không nhân thêm tất cả thời điểm bắt đầu. Mặc định giới hạn 200.000 alternative interval để tránh dựng mô hình quá lớn; vượt giới hạn trả `SKIPPED_MODEL_LIMIT`, không giả vờ đã giải CP.

## 6. ILS: cải thiện cục bộ, chuỗi đẩy và khởi động lại

Triển khai: `timetable/solvers/ils.py`. Mỗi trạng thái là một lịch bộ phận khả thi. Khởi tạo bằng ba thứ tự greedy `scarcity`, `shortest`, `demand`, với thời gian khởi tạo tối đa min(1 giây, 25% tổng ngân sách).

### 6.1. Chèn bằng chuỗi đẩy

Với một yêu cầu chưa xếp r, trước hết thử chèn trực tiếp. Nếu không chèn được, thử một vị trí bị một số hoạt động chặn; tạm gỡ chúng, chèn r, rồi đệ quy tìm chỗ mới cho các hoạt động bị gỡ. Khi tìm chỗ mới, hoạt động được phép đổi sang giáo viên đủ chuyên môn khác. Chỉ xác nhận chuỗi thành công nếu đặt lại toàn bộ hoạt động bị đẩy, khi đó số yêu cầu tăng thêm 1.

Giới hạn mặc định là độ sâu 2, tối đa 2 blocker mỗi bước, rộng nhánh 3, 80 nút và khoảng 240 vị trí ứng viên ở bước thăm dò; đây là lân cận hữu hạn. Thất bại không phải bằng chứng không thể chèn bằng một chuỗi dài hơn. Mọi lần thử có log undo: khi thất bại hoặc hết giờ, lịch phải phục hồi đúng trạng thái trước lần thử.

Ý tưởng chịu ảnh hưởng từ recursive swapping của [FET](https://lalescu.ro/liviu/fet/doc/en/generation-algorithm-description.html). Bản dự án thêm lựa chọn giáo viên và yêu cầu có thể bỏ để phù hợp Topic8; không sao chép mã hoặc tuyên bố chạy lại toàn bộ thuật toán FET.

### 6.2. Nhiễu và sửa lịch

Sau khi cải thiện cục bộ, gỡ một tập nhỏ theo một trong bốn kiểu: ngẫu nhiên, cùng lớp với yêu cầu chưa xếp, giáo viên có thể dạy yêu cầu đó, hoặc các khối dài. Sau đó chèn lại bằng greedy có ngẫu nhiên và thử chuỗi đẩy.

Gỡ khối dài là lựa chọn có ý nghĩa với K: một khối dài có thể nhường chỗ cho nhiều khối ngắn. Tuy nhiên việc gỡ rồi sửa vẫn có thể giảm K, nên thuật toán luôn giữ `best` riêng. Nghiệm tốt hơn hoặc bằng `current` được chấp nhận; sau mỗi 12 vòng trì trệ có thể dùng một nghiệm khả thi kém hơn làm tâm khởi động lại; sau 24 vòng trở về tâm `best`.

```text
current <- greedy; best <- current
improve(current)
lặp khi còn giờ:
    candidate <- perturb(current)
    candidate <- greedy repair + bounded ejection search
    nếu candidate tốt hơn best: cập nhật best
    quyết định dùng candidate làm current, gồm bước bằng điểm/restart
trả best
```

GOAL cung cấp một ví dụ nghiên cứu phối hợp ILS với các lân cận xếp lịch; xem [bài PATAT 2012](https://patatconference.org/patat2012/proceedings/5_4.pdf) và [bài journal](https://link.springer.com/article/10.1007/s10479-014-1685-4). Dự án không cài đủ bảy lân cận hay thang phạt XHSTT của GOAL.

## 7. SA: chấp nhận giảm số lượng có kiểm soát

Triển khai: `timetable/solvers/sa.py`. SA dùng cùng kiểu khởi tạo giới hạn thời gian như ILS, nhưng quyết định chấp nhận bước theo nhiệt độ.

Các đề xuất khi lịch không rỗng gồm khoảng 15% gỡ một yêu cầu, 20% đổi giáo viên/thời điểm rồi sửa bằng greedy, và 65% gỡ nhóm rồi sửa. Xóa riêng một yêu cầu tạo ra bước giảm K thật sự; nếu mọi bước đều bắt buộc tăng K thì gọi thuật toán là SA sẽ không có cơ sở. Trong mọi trường hợp, lịch vẫn thỏa các ràng buộc cứng.

Đặt Δ = K(candidate) − K(current). Chấp nhận nếu Δ ≥ 0; khi Δ < 0, chấp nhận với xác suất:

\[
P=\exp(\Delta/T).
\]

Dấu là dương trước Δ vì Δ đã âm ở bước xấu của bài cực đại. Với mục tiêu tối thiểu số chưa xếp Q − K, công thức tương đương exp(−Δcost/T). Nguyên lý Metropolis xuất hiện ở C08, trang 47.

Nhiệt độ được hiệu chuẩn bằng ý nghĩa dễ giải thích: ở đầu pha tìm kiếm, xác suất chấp nhận mất đúng một yêu cầu là p0 = 0,70; cuối pha là pf = 0,01. Do đó T0 = −1/ln(p0), Tf = −1/ln(pf). Với tỷ lệ thời gian pha tìm kiếm đã trôi qua u ∈ [0,1]:

\[
T(u)=T_0\left(T_f/T_0\right)^u.
\]

Lịch làm nguội phụ thuộc thời gian thực; cùng seed không đảm bảo chạy cùng số vòng trên máy khác. Tham số là lựa chọn ban đầu của dự án, cần được điều chỉnh trên tập tuning riêng nếu muốn tối ưu hơn. `best` luôn được lưu riêng với `current`, nên kết quả trả về không mất nghiệm tốt đã gặp vì một bước SA chấp nhận giảm điểm.

## 8. Adaptive CP-LNS: sửa một vùng bằng CP-SAT

Triển khai: `timetable/solvers/lns.py`. Phương pháp bắt đầu bằng greedy, rồi lặp các bài sửa nhỏ bằng cùng mô hình CP-SAT.

### 8.1. Chọn vùng cần sửa

Mỗi vòng chọn một yêu cầu chưa xếp, ưu tiên nhóm ít giáo viên. Các toán tử tạo vùng gồm ngẫu nhiên, theo lớp, theo giáo viên và theo xung đột cản một vị trí chèn. Vùng được phép thay đổi gồm cả một số yêu cầu đã xếp và các yêu cầu chưa xếp. **Chỉ di chuyển các yêu cầu đang xếp sẽ không tăng được mục tiêu đếm.**

Trong bài con, các gán ngoài vùng được cố định; các yêu cầu chưa xếp ngoài vùng giữ nguyên chưa xếp. Bên trong vùng CP được chọn lại thời gian, giáo viên và tập yêu cầu. Mặc định vùng tối đa 80 yêu cầu, thời gian mỗi repair 0,5 giây bao gồm dựng mô hình. Hạn mức này được cắt theo thời gian còn lại.

### 8.2. Lựa chọn toán tử thích nghi

Bốn toán tử bắt đầu có trọng số 1. Mỗi vòng lấy mẫu toán tử theo trọng số. Sau một vòng, trọng số của toán tử đã dùng cập nhật:

\[
w_i\leftarrow0{,}8w_i+0{,}2r_i,
\]

trong đó r_i = 6 nếu cải thiện `best`, 2 nếu một nghiệm khác cùng điểm được chấp nhận, và 1 trong các trường hợp còn lại. Với nghiệm khác cùng điểm, xác suất dùng làm `current` là 0,5. Tỷ lệ phá lịch tăng khi trì trệ, tới một ngưỡng hữu hạn.

Vì có cập nhật trọng số toán tử, đây là **CP-LNS có thành phần thích nghi theo kiểu ALNS**. Nó được tự hiện thực; không phụ thuộc hay chạy trực tiếp thư viện [N-Wouda/ALNS](https://github.com/N-Wouda/ALNS). Tài liệu [Wouda và Lan, 2023](https://joss.theoj.org/papers/10.21105/joss.05028) là nguồn tham khảo kiến trúc destroy–repair và lựa chọn toán tử.

### 8.3. Cận bài con không phải cận bài gốc

CP có thể chứng minh tối ưu trong một vùng nhưng vẫn bỏ lỡ cách cải thiện cần thay đổi ngoài vùng. Vì thế lời giải repair có `full_problem=False` không xuất `Solution.bound` như một cận toàn cục và không trả chứng nhận `OPTIMAL` toàn cục. CP-LNS chỉ sử dụng cận dung lượng chung, hoặc cận của một repair thực sự bao phủ toàn bộ bài toán không còn gán bị cố định.

Chia vùng theo lớp/giáo viên có liên hệ với fix-and-optimize trong [Dorneles và cộng sự, 2014](https://www.sciencedirect.com/science/article/pii/S0305054814001816). Đó là nguồn ý tưởng phân rã, không phải lý do để thêm mục tiêu giảm ngày làm việc hay khoảng rỗng vào Topic8.

## 9. MILP: mô hình nhị phân phân rã biến theo thời gian

Triển khai: `timetable/solvers/mip.py`, qua OR-Tools `MPSolver`, ưu tiên SCIP và thử CBC nếu SCIP không có. Vì thời lượng `d(m)` và tập giáo viên đủ chuyên môn `E(m)` chỉ phụ thuộc vào môn `m` chứ không phụ thuộc vào lớp `c`, bản mặc định (`formulation="decomposed"`) tách thành hai họ biến nhị phân tương đương toán học 100% với mô hình mở rộng `x[r,t,s]`:

- `u[c,m,s] ∈ {0,1}`: lớp `c` học môn `m` bắt đầu ở tiết `s`.
- `v[t,m,s] ∈ {0,1}`: giáo viên `t` dạy môn `m` bắt đầu ở tiết `s`.

Ràng buộc khớp cung–cầu tại từng cặp `(m, s)` là `sum_c u[c,m,s] = sum_t v[t,m,s]`, kết hợp ràng buộc tối đa 1 lần cho mỗi `(c, m)`, không trùng tiết trên từng lớp/giáo viên, và các bất đẳng thức cắt hợp lệ cho khối dài theo buổi/ngày. Từ nghiệm `(u, v)`, ghép từng cặp `(c, t)` tại mỗi `(m, s)` luôn cho lịch hợp lệ có cùng mục tiêu `sum u[c,m,s]`, đồng thời giảm mạnh số biến và phá đối xứng gán lớp–giáo viên. Bản cổ điển `x[r,t,s]` vẫn được giữ qua `formulation="expanded"` để đối chứng.

Nếu chưa có hint, cấu hình mặc định chạy một lượt greedy trọn vẹn (các thứ tự sau trong `min(1 s, 20% budget)`) và nối trace khởi tạo vào `trace` chung. Mặc định giới hạn 250.000 biến và trả `SKIPPED_MODEL_LIMIT` khi vượt; không dùng backend LP liên tục như GLOP để giả làm solver nhị phân.

## 10. Nhóm 4: Tabu-GLS, Memetic và HYB v2

### 10.1. Guided Tabu Search với Strategic Oscillation (`tabu_gls.py`)

Khác với ILS/SA chỉ đi trên lịch khả thi, `tabu_gls` duy trì cấu trúc `_ConflictState` cho phép chồng lấn tạm thời với cập nhật `O(d)` cho mảng chiếm dụng `class_occ`/`teacher_occ`, tập yêu cầu xung đột `conflicting_rids` và bitmask `class_busy`/`teacher_busy`. Mỗi pha Strategic Oscillation:

1. Chọn yêu cầu chưa xếp `r_target` (ưu tiên ít giáo viên, ngắn, hoặc trọng số breakout cao) và **ép chèn** vào `(t, s)` ít xung đột nhất (đạt `K + 1` với `clashes > 0`).
2. Chạy 150–350 bước **Tabu Search + Guided Local Search (GLS)** chỉ trên `conflicting_rids`: di chuyển `(rid -> t', s')` (ưu tiên vị trí 0 xung đột bằng bitmask `_free_starts`), đổi giáo viên hoặc hoán đổi 2 khối; dùng danh sách tabu có nhiệm kỳ ngẫu nhiên 5–12 bước cùng điều kiện aspiration (đưa xung đột về 0 hoặc phá kỷ lục xung đột của phiên).
3. Khi kẹt cục bộ, GLS (Voudouris & Tsang) tính tiện ích `u_i = clash_i / (1 + penalty_i)` trên các ô tài nguyên–tiết đang xung đột và tăng phạt cho các feature có tiện ích lớn nhất để đẩy tìm kiếm thoát bẫy.
4. **Đánh đổi rút ngắn thời lượng:** nếu bỏ một yêu cầu `r_other != r_target` có `d(r_other) > d(r_target)` đưa xung đột về 0, lưu lại phương án đánh đổi giữ nguyên `K` nhưng giảm tổng số tiết chiếm dụng để mở chỗ cho các môn ngắn hơn.
5. Chỉ lưu nghiệm 100% khả thi (`total_clashes == 0`) vào `best`. Khi hết bước mà vẫn còn xung đột, hoàn tác về trạng thái khả thi và áp dụng perturbation theo mức phạt GLS + dirty repair.

### 10.2. Memetic Algorithm với Block-Union Crossover & Path Relinking (`memetic.py`)

Duy trì quần thể tinh hoa đa dạng `pop_size = 6..8` (khởi tạo từ các thứ tự Greedy khác nhau + bản ngẫu nhiên + đánh bóng cục bộ ngắn, luôn bảo đảm tối thiểu 1 lượt Greedy hoàn chỉnh). Mỗi thế hệ:

1. Chọn 2 cá thể cha mẹ khác nhau bằng tournament selection.
2. Áp dụng luân phiên 3 phép lai ghép bảo toàn cấu trúc (mọi cá thể con đều khả thi ngay khi tạo): *Class-Block Crossover* (chọn theo từng lớp), *Session-Block Crossover* (khi `policy != "week"`, chọn theo từng buổi/ngày — không bao giờ phát sinh trùng lịch nội bộ trong cùng buổi), và *Backbone + Greedy Union Crossover* (giữ phần giao giống nhau rồi hợp phần khác biệt ưu tiên môn ngắn/khan hiếm).
3. Định kỳ 25–30% số thế hệ chạy **Path Relinking**: đi từng bước từ cá thể `A` về cá thể tinh hoa `B` bằng cách cấy các phép gán trong `B \ A`, gỡ đúng blocker qua mảng owner `O(d)`, dirty-repair từng bước trung gian và giữ nghiệm tốt nhất trên đường đi.
4. Đánh bóng cá thể con bằng dirty-repair + `_augment_teacher_insert` + chuỗi đẩy ngắn; thay thế cá thể trong quần thể theo khoảng cách Jaccard để bảo toàn đa dạng và tái đa dạng hóa khi quần thể suy biến.

### 10.3. HYB v2 (`hybrid.py`)

Kết hợp 3 pha trên cùng hợp đồng kiểm tra độc lập:

- **Pha 0:** Nếu mọi yêu cầu xếp được có chung một thời lượng `d` (dưới `session`, `day` hoặc `week`), giải đúng tức thì bằng `exact_uniform` (luồng cực đại + tô cạnh König) và giữ nguyên `info["bound_source"]`.
- **Pha 1:** Khởi tạo Greedy portfolio + đường tăng đổi giáo viên `_augment_teacher_insert` + lượt chuỗi đẩy đầu.
- **Pha 2:** Chọn thích nghi giữa 2 động cơ chính: (a) **Tabu-GLS Strategic Oscillation** (mượn trực tiếp từ `tabu_gls.py` để xuyên chuỗi xung đột dài trên bài chặt) và (b) **Dirty-ILS + chấp nhận kiểu SA** (`p_0 = 0,30 -> p_f = 0,01`) để thoát bẫy đóng gói trên bài quá tải. Các tùy chọn cũ (`operators`, `acceptance`, `breakout`, `bound_share`, `exact_special_cases`) được giữ tương thích ngược cho ablation.

## 11. Thiết kế thực nghiệm công bằng

### 11.1. Vai trò của 9 phương pháp

| Nhóm | Phương pháp | Câu hỏi thực nghiệm |
|---|---|---|
| Nhóm 1 | MILP (`mip`) | Phân rã biến `u/v` có thu gọn mô hình và cải thiện khả năng giải/khép cận so với mô hình mở rộng không? |
| Nhóm 2 | CP-SAT (`cp_sat`) | Mô hình optional interval + cắt buổi/ngày có tìm nghiệm tốt và khép cận được trong ngân sách không? |
| Nhóm 2 | CP-LNS (`lns`) | Conflict-Cluster + VNS + cache vùng UNSAT có vượt CP toàn cục trong thời gian ngắn không? |
| Nhóm 3 | Greedy (`greedy`) | Với chi phí xây dựng thấp, portfolio 5 thứ tự xếp được bao nhiêu yêu cầu? |
| Nhóm 3 | ILS (`ils`) | Dirty-pool + đường tăng đổi giáo viên + chuỗi đẩy khắc phục bẫy greedy đến đâu? |
| Nhóm 3 | SA (`sa`) | Chấp nhận bước giảm có kiểm soát kết hợp dirty-pool có giúp thoát plateau trên bài quá tải không? |
| Nhóm 4 | Tabu-GLS (`tabu_gls`) | Strategic Oscillation (cho phép xung đột tạm thời) + GLS có xuyên qua chuỗi đẩy dài trên bài chặt hơn tìm kiếm chỉ đi trên lịch khả thi không? |
| Nhóm 4 | Memetic (`memetic`) | Lai ghép bảo toàn cấu trúc (Class/Session/Backbone) + Path Relinking có kết hợp được cấu trúc tốt từ nhiều lịch khác nhau không? |
| Nhóm 4 | HYB v2 (`hybrid`) | Kết hợp giải đúng thời lượng đồng nhất + Tabu-GLS + Dirty-ILS/SA có đạt chất lượng ổn định nhất trên mọi họ dữ liệu không? |

Không suy trước rằng CP luôn tốt nhất hay heuristic luôn nhanh nhất. Một heuristic chạm U nhanh có thể giải xong trước solver chính xác; một mô hình CP nhỏ có thể tìm tối ưu ngay.

### 10.2. Các thông tin phải lưu

Mỗi dòng kết quả cần instance, nguồn dữ liệu, kích thước Q/T/N/M, policy, method, seed, cấu hình, budget, thời gian thực, K, số chưa xếp, trạng thái, cận nếu có và kết quả validator. Ghi phiên bản Python/OR-Tools, backend MILP, số worker và máy chạy trong metadata. Trong so sánh chính, CP/MIP dùng 1 worker.

Thời gian khởi tạo nằm trong ngân sách của từng phương pháp. CP/MILP mặc định có greedy hint ngắn như mô tả trên, rồi trừ toàn bộ thời gian đã trôi trước khi cấp thời gian tìm kiếm; vì vậy cần gọi đúng cấu hình so sánh là CP/MILP có khởi tạo greedy. `model_build_time` là thời gian trước khi gọi solver gốc, gồm cả seed/import/kiểm tra và dựng mô hình, không phải phép đo thuần phần dựng mô hình. Việc kiểm thời gian ở Python là định kỳ và một lệnh native solver có overhead; đây là ngân sách mềm gần đúng, không phải bộ cưỡng bức tiến trình từng mili giây. Phải báo cả ngân sách yêu cầu lẫn `wall_time`, và đánh dấu `BUILD_TIMEOUT`/`SKIPPED_MODEL_LIMIT` riêng.

Các phương pháp ngẫu nhiên cần nhiều seed. So sánh trung bình/trung vị, tốt nhất và độ phân tán theo instance; không chỉ chọn một seed đẹp. Greedy thuần không dùng seed để xáo thứ tự, nên việc lặp nhiều seed của nó không phải các lần thử ngẫu nhiên độc lập. Trên cùng máy, scheduler/thời hạn vẫn có thể làm một lượt portfolio dừng ở vị trí khác.

### 10.3. Thước đo chất lượng và giới hạn diễn giải

- Tỷ lệ đáp ứng: K/Q, với trường hợp Q=0 phải được xử lý rõ.
- Khi đã biết tối ưu K*, gap = (K* − K)/max(1,K*).
- Khi chỉ có nghiệm tốt nhất quan sát được K_best, dùng tên **gap so với nghiệm tốt nhất đã tìm**, không gọi là optimality gap.
- Khi có cận trên toàn cục U, báo khoảng [K,U] hoặc (U−K)/max(1,U) như khoảng chưa khép cận; cần nói rõ cận có thể lỏng.
- Tỷ lệ khả thi là điều kiện chất lượng bắt buộc. Một lịch có K lớn nhưng vi phạm không được dùng để tuyên bố vượt phương pháp khác.

Trace thể hiện nghiệm incumbent tốt nhất theo thời gian để vẽ đường hội tụ. Với SA/ILS, `current` có thể xấu đi nhưng đường `best` không giảm. Các phép thử bỏ thành phần như không có ejection, không thích nghi LNS hoặc chỉ một thứ tự greedy chỉ được gọi là ablation khi thực sự có mã/cấu hình và log riêng; không suy số liệu từ tên thuật toán.

## 11. Dữ liệu: ba nguồn có vai trò khác nhau

1. **Ví dụ đề gốc:** tệp `data/examples/sample.txt`, đối chiếu C01 trang 27; 12 yêu cầu và nghiệm mẫu xếp đủ. Dùng kiểm tra định dạng và minh họa.
2. **Dữ liệu tổng hợp đúng schema Topic8:** `data/legacy/set1_synthetic/`, có seed và metadata. Dùng thí nghiệm chính của sáu solver. Bộ dữ liệu do dự án sinh không phải benchmark đã được cộng đồng công nhận.
3. **XHSTT chính thức:** hai ZIP gốc tại `data/external/archives/`, bản XML và receipt SHA-256. Đây là tài liệu dữ liệu mở rộng; không được đưa thẳng vào CLI Topic8 hay lấy điểm K so với bảng HSEval.

[XHSTT-2014](https://www.utwente.nl/en/eemcs/dmmp/hstt/archives/XHSTT-2014/) có 25 instance, [XHSTT-2014A](https://www.utwente.nl/en/eemcs/dmmp/hstt/archives/XHSTT-2014A/) có 9 instance nhân tạo. Hai archive đã được tải và đếm đúng các số này trong XML. [Tutorial XHSTT](https://www.utwente.nl/en/eemcs/dmmp/hstt/tutorial/) cho thấy sự khác nhau về chia event, nhiều kiểu tài nguyên và hàm phạt cứng/mềm. Bản dự án chỉ tải/kiểm kê, không công bố bộ chuyển đổi bảo toàn ngữ nghĩa. Chi tiết tại [external_data.md](external_data.md).

Một nguồn mới để học thiết kế lân cận là [Ceschia và cộng sự, 2026](https://www.sciencedirect.com/science/article/pii/S030505482600239X): biến thể LectureKick và SA cho CB-CTT. [Repo tác giả](https://github.com/iolab-uniud/cb-ctt) có mã C++ và thư mục instances. CB-CTT xét phòng, curricula và phạt mềm; không phải một bộ benchmark có thể giữ nguyên điểm chuẩn khi chuyển sang Topic8. Ý tưởng đáng áp dụng là thiết kế lân cận có kiểm khả thi nhanh và tách tập tuning khỏi tập đánh giá, thay vì sao chép tham số/điểm số từ bài khác.

## 12. Phần đóng góp có thể trình bày trong báo cáo

Đóng góp của dự án là chốt một mô hình chung có ghi rõ giả định; sáu cách giải dùng chung input/output; cơ chế đổi giáo viên trong các lân cận; CP optional interval và MILP time-indexed cho cùng mục tiêu; validator độc lập; cận trên để phân biệt nghiệm tốt với chứng minh tối ưu; dữ liệu tổng hợp có nguồn gốc và log tái lập; cuối cùng là tra cứu/tải bộ dữ liệu ngoài có receipt và giới hạn chuyển đổi rõ ràng.

Khi bảo vệ, nên giải thích được một lần chèn bị blocker, một lần đổi giáo viên để giải phóng tài nguyên, công thức SA đúng dấu, và tại sao tối ưu bài con LNS không suy ra tối ưu toàn cục. Những nội dung này trực tiếp nối bài giảng với mã chạy và số liệu, thay vì chỉ liệt kê tên các thuật toán.
