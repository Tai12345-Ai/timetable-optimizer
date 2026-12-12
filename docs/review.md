# Review dự án trước khi redesign (10/12/2026)

Phạm vi: bộ benchmark, 9 phương pháp, quy trình đánh giá và kết quả hiện có (`results/legacy/set2` và đợt sơ bộ `results/v2_9methods_6hard`, nay đã gỡ khỏi kho vì không truy vết được mã), tính đến commit `5adc75f`.
Cách kiểm tra: đọc mã, thống kê manifest của các bộ dữ liệu, đọc kết quả từng instance, chạy toàn bộ test (166/166 pass trong `.venv`).
Tài liệu này chưa sửa gì trong mã.

---

## 1. Kiểm chứng các nhận định ban đầu

| # | Nhận định | Kết luận | Bằng chứng chính |
|---|---|---|---|
| 1 | Benchmark chưa bao phủ hết các tình huống | **Đúng** | Không có giáo viên linh hoạt (mỗi môn 3–6 GV), không có lớp tải lệch nhiều, tải tối đa chỉ ρ = 1,2, bộ chính chỉ dùng policy `session` (§2.1) |
| 2 | Các loại benchmark chưa cân bằng | **Đúng** | Họ sweep chiếm 35/55 instance (64 %). Mỗi ô thiết kế chỉ có 1 instance (seed 0). Cỡ XL chỉ có ở ρ = 1,0 (§2.2) |
| 3 | Thiếu bộ cực khó để phân định phương pháp | **Đúng một phần** | Có vài bộ khó (tight, short/teacherbound lớn). Nhưng thiếu bộ cực khó **có tối ưu biết trước**. Tập "6 hard" lại không ghi quy tắc chọn (§2.3) |
| 4 | Thiếu bộ trộn mọi loại | **Đúng** | Cấu trúc `mixed` chỉ trộn độ dài tiết. Không instance nào kết hợp cùng lúc khan GV, thiếu GV, tiết dài, quá tải và lớp lệch tải (§2.4) |
| 5 | Các method đề xuất có thể overfit / phụ thuộc benchmark | **Rủi ro có thật, nhưng chưa đo được** | Tập dùng để ablation trùng 3/6 với tập đánh giá. Không có tập test độc lập hay tập OOD nên chưa thể định lượng mức overfit (§3, §4) |
| 6 | HYB có nhiều siêu tham số phụ thuộc benchmark | **Đúng về số lượng, chưa chứng minh được phần "phụ thuộc"** | Tầng điều khiển của HYB v2 có khoảng 30 hằng số chỉnh tay, gồm cả trần thời gian tuyệt đối. Không có rẽ nhánh theo tên hay họ instance (đã grep `metadata`, `.name`, `family`: không có). Chưa từng làm phân tích độ nhạy (§3.1) |
| 7 | Cần redesign rồi kiểm chứng lại tất cả | **Đồng ý, nhưng phải đổi thứ tự** | Phải chốt benchmark và quy trình (có chia TUNE/TEST) **trước** khi redesign. Nếu redesign trước rồi đo lại trên đúng bộ cũ thì lặp lại lỗi rò rỉ ở mục 5 (§6) |

---

## 2. Hạn chế của bộ benchmark

### 2.1 Độ bao phủ

Bộ chính `benchmark_v2` có 55 instance (không tính 9 instance edge):

| Họ | Số lượng | Biết tối ưu? | Ghi chú |
|---|---:|---|---|
| sweep | 35 | Không (chỉ có cận) | 5 cấu trúc × (medium, large) × ρ {0,8; 1,0; 1,2} + XL ở ρ = 1,0 |
| tight | 6 | Có (lời giải gieo sẵn) | Tải 100 %, mọi lớp dùng **cùng một mẫu khối** trong mỗi buổi |
| unit | 4 | Có (max-flow) | Mọi môn dài 1 tiết |
| fullblock | 3 | Có (max-flow) | Mọi môn dài 6 tiết |
| hdtt_block2 | 4 | Không | Suy từ XHSTT, mỗi môn có **đúng 1 GV** |
| hdtt_unit2 | 3 | Có | Độ dài đồng nhất, GV cố định |

Các tình huống còn thiếu:

- **Giáo viên linh hoạt.** Số GV đủ điều kiện trung bình mỗi môn trong sweep chỉ từ 1,66 đến 2,25, vì generator luôn rút 1–3 GV. Không có chế độ mà phân công GV dễ còn việc xếp giờ mới là nút thắt.
- **Lớp lệch tải.** Tỉ lệ tải lớp lớn nhất / trung bình ≤ 1,19 vì mỗi lớp rút ngẫu nhiên trong ±15 %. Không có kiểu một số lớp quá tải nặng trong khi các lớp khác còn trống.
- **Quá tải mạnh.** ρ tối đa là 1,2 (unit có 1,3). Không có ρ ≥ 1,4, trong khi đó là vùng phải bỏ nhiều yêu cầu và chọn bỏ cái nào.
- **Phân bố độ dài hai đỉnh.** Không có bộ trộn tiết 1 với tiết 5–6, trường hợp khó cho việc xếp khít.
- **Policy `day` và `week`.** Bộ chính chỉ chạy `session`. Hai policy kia chỉ có trong nhóm `policy` gồm 8 instance, 3 seed.
- **Instance nhỏ không đồng nhất có tối ưu chứng minh được.** Đây là chỗ đo được gap thật cho heuristic với độ dài trộn. Hiện chỉ có 6 bộ tight.
- **Dữ liệu sẵn có nhưng không nằm trong bộ chính:** `data/legacy/set1_synthetic` (60 instance v1: planted/mixed/scarce/overload), `data/legacy/set3_xhstt` (18 instance từ dữ liệu trường thật, đang dùng riêng làm "bộ 3"), `data/legacy/set1_stress`.

### 2.2 Độ cân bằng

- **Lệch họ.** Sweep chiếm 64 % nên trung bình gap và hạng Friedman chủ yếu phản ánh họ sweep. Một phương pháp chỉ giỏi sweep sẽ được xếp hạng tốt.
- **Không lặp.** Mỗi tổ hợp (cấu trúc, cỡ, ρ) chỉ có một instance seed 0. Vì vậy không tách được hiệu ứng thật của yếu tố khỏi đặc thù của riêng instance đó.
- **Thiết kế không đầy đủ.** XL chỉ có ở ρ = 1,0. Họ tight không thay đổi độ dài hay mật độ GV một cách có hệ thống.
- **Có biết tối ưu hay không bị lẫn với họ dữ liệu.** 16/55 instance biết tối ưu, nhưng 10 trong số đó có độ dài đồng nhất và HYB giải đúng bằng max-flow ở pha 0 (`exact_uniform`, chỉ có trong `hybrid.py`). Các chỉ số kiểu "gap trên bộ biết tối ưu" vì thế ưu ái HYB. Thực chất chỉ còn 6 bộ tight đo được gap thật với độ dài trộn.
- **Gap được tính tới cận.** 39/55 instance chỉ có cận trên, nên gap 2 % có thể là do nghiệm kém, cũng có thể do cận lỏng. Các họ có độ chặt của cận khác nhau mà lại bị cộng chung vào một trung bình.

### 2.3 Bộ cực khó

- Các bộ khó nhất theo kết quả v2 là `sweep_short_large_r120` (gap tốt nhất 4,82 %), `sweep_teacherbound_xl` (3,74 %) và `sweep_short_xl` (2,31 %). Tuy nhiên đây đều là gap tới cận, nên không biết chúng khó thật hay chỉ do cận lỏng.
- Các bộ khó đã biết tối ưu (tight, gap tốt nhất 0,05–2,5 %) đều chung một cấu trúc gieo đặc thù. Một phương pháp chuyên khai thác cấu trúc này, như Tabu-GLS chèn K → K+1, sẽ có lợi.
- **Tập "6 hard" không ghi lại quy tắc chọn.** Không script nào sinh ra danh sách này. Nhìn theo kết quả v2 thì có vẻ được chọn sau khi đã xem kết quả (chọn theo outcome), nhưng `hdtt7_block2` lại không khó (gap tốt nhất 0,29 %).
- Thiếu bộ tight với khối dài và GV gây nhiễu (decoy), cỡ n ≥ 60, đồng thời thiếu tầng "extreme" được chốt **trước** khi chạy.
- Nhiều instance gần như không phân biệt được các phương pháp. Ví dụ `fullblock_medium` (mọi method đạt 0 %), `fullblock_large`, `sweep_teacherbound_medium_r080`, `sweep_mixed_medium_r080`: ở đó các heuristic chênh nhau dưới 0,1 điểm %, tức là trong phạm vi nhiễu do seed.

### 2.4 Bộ trộn

`mixed` trong generator chỉ có nghĩa là trọng số độ dài trộn `[1,2,3,3,2,1]`. Mỗi cấu trúc sweep chỉ thay đổi **một** yếu tố gây khó. Không có instance kết hợp nhiều yếu tố, ví dụ khan GV + tiết dài + quá tải + lớp lệch tải. Vì vậy không đo được phương pháp xử lý thế nào khi các yếu tố tương tác.

---

## 3. Hạn chế của từng phương pháp (overfit / phụ thuộc benchmark)

Số hằng số trong mã: đếm literal số ≥ 10 hoặc có dấu thập phân.

| Phương pháp | Hằng số | Tham số cho phép chỉnh | Nhận xét |
|---|---:|---|---|
| Greedy | 48 | `portfolio_time` | Tất định, cửa sổ MRV 12, 12 GV ứng viên. Ít rủi ro overfit |
| ILS | 27 | `ejection_depth` | Ổn định trên mọi họ. Có trần thời gian tuyệt đối (0,25 s; 0,03 s) |
| SA | 25 | `initial/final_acceptance` | Lịch nhiệt định nghĩa theo xác suất (không phụ thuộc thang đo) nên khá bền |
| CP-LNS | 43 | 7 tham số | Chỉ chạy khoảng 25 vòng trong 5 s |
| Tabu-GLS | 55 | `max_steps` | Tenure 5–12, λ = 0,35, ngưỡng trade 22/36 và nhiều trần ứng viên (10/14/16/20/8/4) đều cố định |
| Memetic | 55 | `pop_size` | Quần thể 8 nếu ≤ 800 yêu cầu, ngược lại 6 |
| HYB v2 | 63 | 5 tham số | Xem §3.1 |
| CP-SAT / MILP | 12 / 50 | nhiều | Mô hình chính xác. Hạn chế nằm ở ngân sách thời gian (§3.4) |

### 3.1 HYB v2: nhận định "nhiều siêu tham số" là đúng

Chỉ riêng tầng điều khiển (phần lõi của các thành phần không tính) đã có:

- Bảng thưởng chọn toán tử: Tabu {6,5; 2,2; 1,4; 0,25}, ILS {6,0; 1,5; 1,0; 0,3}. Cộng thêm EMA 0,85/0,15, sàn trọng số 0,12 và trọng số ưu tiên ban đầu 1,2 cho Tabu.
- Mỗi lượt Tabu chạy tối đa 3 episode, `max_steps = 180`. Con số này **khác** giá trị 240 của Tabu-GLS chạy độc lập, tức là đã chỉnh riêng cho HYB.
- Xác suất 0,65 bắt đầu từ `best` thay cho `current`.
- Trọng số chọn yêu cầu đích: `(1 + 0,5·fails) / (d^1,5 · |E|^0,5)`, danh sách ứng viên 10 + 10 + 8, ngưỡng 24. Đoạn này chép lại từ Tabu-GLS.
- Các lát thời gian: `min(0,25; max(0,015; 0,06·T))`, khởi tạo `min(1,0; 0,2·T)`, tìm kiếm cục bộ `min(0,35; 0,15·T)`, sửa sau trade 0,04 s.
- Kích thước nhiễu loạn ILS `min(35; 1 + stagnant/4 + K/120)`, 16 lần thử, cứ mỗi 3 vòng thì ngẫu nhiên hóa một lần. Lịch SA p₀ = 0,30, p_f = 0,01.

Vì sao đây là rủi ro phụ thuộc benchmark:

1. **Rò rỉ dữ liệu.** Tập toán tử (Tabu-GLS + ILS) được chọn bằng `scripts/legacy/set2_ablation.py` trên 6 instance: `sweep_mixed_large_r100`, `sweep_short_large_r100`, `sweep_long_large_r120`, `sweep_teacherbound_large_r120`, `tight_n30`, `tight_n50`. Ba instance cuối cũng nằm trong tập đánh giá "6 hard".
2. **Trần thời gian tính bằng giây tuyệt đối.** Hành vi thay đổi theo tốc độ máy và ngân sách: với T = 5 s, trần 0,25 s có tác dụng; với 30 s thì không. Các hằng số đúng cho laptop i5 ở 5 s chưa chắc đúng ở điều kiện khác.
3. **Chưa có phân tích độ nhạy.** Không biết nếu tăng hoặc giảm mỗi tham số ×0,5/×2 thì kết quả đổi bao nhiêu.
4. **Pha 0 (`exact_uniform`)** giải chính xác các instance độ dài đồng nhất. Đây là một thuật toán đúng, nhưng là trường hợp đặc biệt: nó làm đẹp trung bình của HYB trên 10 instance unit/fullblock/hdtt_unit2, mà không phương pháp nào khác có. Cần báo cáo riêng phần này.

Điểm chưa chứng minh được: HYB không rẽ nhánh theo tên hay họ instance, và các điều kiện rẽ nhánh đều dựa trên đặc trưng cấu trúc (policy, số yêu cầu còn thiếu). Để kết luận nó "overfit" cần đo trên một tập chưa từng dùng để chỉnh (§4).

### 3.2 Tabu-GLS: chuyên biệt theo kiểu instance

Gap 0,70 % trên tight nhưng 6,12 % trên sweep (kết quả 6 hard). Cơ chế chèn K → K+1 rồi gỡ xung đột hiệu quả khi vẫn tồn tại lịch xếp khít hết (tight). Trên các bộ quá tải thì mỗi lần chèn đều buộc phải bỏ một yêu cầu khác, nên cơ chế này không còn hiệu quả. Đây là chuyên biệt hóa chứ chưa phải overfit, nhưng nó giải thích vì sao HYB cần một bộ điều khiển chọn toán tử. Chính bộ điều khiển đó lại là nơi tập trung các hằng số chỉnh tay.

### 3.3 Memetic: phần tiến hóa đóng góp ít

Trong 5 s chỉ chạy được 66–130 thế hệ với quần thể 6–8, nên kết quả chủ yếu đến từ `_local_intensify` (dirty repair, augment, ejection). Ngưỡng 800 yêu cầu để đổi cỡ quần thể là tùy ý. Chưa có ablation "Memetic không lai ghép" để chứng minh phần GA có ích.

### 3.4 CP-SAT, MILP, CP-LNS

- Ở 5 s, CP-SAT/MILP không đạt OPTIMAL lần nào trên 6 hard (0/18). Có 3 lượt BUILD_TIMEOUT và 3 lượt SKIPPED_MODEL_LIMIT, khi đó solver chỉ trả lại nghiệm khởi tạo.
- **Warm start kém hơn Greedy chạy riêng.** Ở `tight_n50`, Greedy đạt 1562 còn CP-SAT/MILP chỉ 1533, LNS 1537–1545. Nguyên nhân là warm start gọi Greedy với `portfolio_time` nên chỉ chạy một phần danh mục thứ tự (`cp_sat.py:69`, `lns.py:174`). So sánh này bất lợi cho nhóm chính xác.
- CP-LNS chỉ chạy khoảng 25 vòng trong 5 s, phần lớn thời gian dành cho dựng mô hình.

### 3.5 Rủi ro chung

ILS, Tabu-GLS, Memetic và HYB đều dùng chung `_fill`, `_dirty_pool`, `_augment_teacher_insert`, `_EjectionEngine`. Mỗi lần sửa phần dùng chung này sẽ làm thay đổi tất cả cùng lúc, nên ablation phải giữ cố định phần dùng chung.

---

## 4. Hạn chế của quy trình đánh giá

1. **Không chia TUNE/TEST/OOD.** Cùng một tập dữ liệu vừa dùng để thiết kế/chỉnh vừa dùng để báo cáo, nên không đo được khoảng cách tổng quát hóa.
2. **Cỡ mẫu nhỏ.** Với 6 instance và Holm cho 8 phép so sánh, p nhỏ nhất của Wilcoxon chỉ còn 0,031 × 8 = 0,25. Nghĩa là không kết quả nào có thể có ý nghĩa thống kê. Thêm nữa, mỗi instance chỉ có 3 seed.
3. **Không truy vết được mã.** Cả 150 lượt trong `v2_9methods_6hard` không có `code_sha256`. Còn `results/legacy/set2` (55 instance) được đo với mã 7 phương pháp cũ nên đã lỗi thời so với mã hiện tại.
4. **Chỉ số tổng hợp trộn nhiều thang đo.** Gap trung bình cộng chung các họ có độ chặt của cận khác nhau. Chưa có chỉ số theo trường hợp xấu nhất (gap kém nhất theo họ/yếu tố), cũng chưa có chỉ số so với nghiệm tốt nhất đã biết (relative-to-best).
5. **Ngân sách và phần cứng.** Chủ yếu chạy 5 s (30 s chỉ cho heuristic, ở nhóm `long`). Giới hạn đo bằng wall-clock Python trong khi chạy song song nhiều tiến trình nên dễ bị ảnh hưởng khi CPU bận.
6. **Anytime.** Các mốc 0,5 / 1 / 2 s được lấy từ trace của lượt 5 s. Các phương pháp tự chia pha theo ngân sách nên con số ở các mốc này chỉ là xấp xỉ.
7. **Lỗi nhỏ.** `hdtt7_block2` đã đạt K = 308 = cận, tức tối ưu đã chứng minh, nhưng vẫn bị ghi `known_optimum = False`.
8. **Môi trường test.** Test chỉ pass khi chạy trong `.venv`. Python hệ thống thiếu OR-Tools, nên `test_exact` báo `DEPENDENCY_MISSING`.

---

## 5. Điểm mạnh nên giữ

- Validator độc lập; 0 lượt không hợp lệ trong mọi đợt đo.
- Tham chiếu có chứng chỉ (planted witness, max-flow + König, cận relaxation) và ghi rõ trạng thái của từng tham chiếu.
- `scripts/legacy/set2_evaluate.py` đã có cơ chế hash mã, thứ tự chạy xáo trộn và chạy tiếp được sau khi dừng; chỉ cần dùng nó thật sự.
- Các phương pháp có điểm mạnh bổ trợ nhau theo họ dữ liệu, đây là nội dung đáng viết vào báo cáo.

---

## 6. Lộ trình sửa: từng phần, phần trước xong mới làm phần sau

| Bước | Nội dung | Tiêu chí hoàn thành |
|---|---|---|
| **P1. Bộ benchmark thống nhất** — ✅ xong 10/12, xem [benchmark_suite.md](benchmark_suite.md). Không dùng tên "v3": bộ được chia theo loại (A–F), mỗi loại có bậc 1–4 | Thiết kế cân bằng (Graeco-Latin 4×4) theo 5 yếu tố: cỡ {S, M, L, XL} × chế độ GV {linh hoạt, thường, khan, thiếu GV} × tải {0,8; 1,0; 1,2; 1,4} × độ dài {ngắn, trộn, dài, hai đỉnh} × độ lệch tải lớp {đều, lệch}, 3 bản lặp. Thêm họ planted có tối ưu biết trước, đổi độ dài, cỡ và decoy. Tầng extreme chốt **trước khi chạy**. Chia TUNE (bản lặp 0) / TEST (bản lặp 1–2) / OOD (hdtt_block2 + benchmark_real) | Manifest ghi tầng của từng instance. Mỗi mức yếu tố xuất hiện số lần bằng nhau. Không instance nào của TEST/OOD được dùng khi chỉnh |
| **P2. Quy trình và phân tích** — ✅ xong 11/12: `scripts/suite/evaluate.py` (nhóm sanity/main/long/policy, hash mã, chạy tiếp được), `scripts/suite/analyze.py` (Friedman, Wilcoxon–Holm, rank-biserial, theo loại/bậc/yếu tố/split, ổn định thứ hạng), `scripts/suite/plot.py` | Báo cáo theo tầng và theo yếu tố. Thêm chỉ số trường hợp xấu nhất, relative-to-best, khoảng cách tổng quát hóa (TUNE → TEST → OOD). Friedman + Holm-Wilcoxon trên ≥ 30 instance TEST, 5 seed. Bắt buộc có hash mã | Script phân tích chạy được trên kết quả giả lập |
| **P3. Sửa lỗi chung** — ✅ xong 11/12: warm start dùng đủ danh mục Greedy (CP-SAT, MILP, LNS); cờ tối ưu khi K = cận và báo cáo vượt ngân sách tính trong phân tích; chống lỗi nội bộ OR-Tools 9.15 (`symmetry_level=0` khi CP-SAT ném `IndexError`) | Warm start dùng đủ danh mục Greedy. Sửa cờ tối ưu khi K = cận | Test hồi quy: warm start ≥ Greedy chạy riêng |
| **P4. Redesign HYB v3** — ✅ xong 11/12: `hybrid` = HYB v3 (Thompson sampling theo cải thiện / giây, dùng lại toán tử Tabu-GLS và ILS, ngân sách theo tỉ lệ trong `_budget.py`); HYB v2 giữ là `hybrid_v2` | Bộ điều khiển không cần chỉnh tham số: chọn toán tử theo tỉ lệ cải thiện / giây với Laplace smoothing, không bảng thưởng. Dùng đúng tham số mặc định của Tabu-GLS/ILS/SA chạy độc lập. Bỏ trần giây tuyệt đối khi có thể. Báo cáo pha 0 riêng. Giữ HYB v2 để so sánh | Số hằng số chỉnh tay ở tầng điều khiển ≈ 0 |
| **P5. Độ nhạy siêu tham số (chỉ trên TUNE)** — ✅ xong 11/12: 36 biến thể × 67 instance × 2 seed (`results/suite_tune/sens`); luật chọn viết trước chỉ chấp nhận Tabu-GLS `max_steps` 240 → 120; hai biến thể SA có ý nghĩa nhưng bị loại vì instance xấu nhất tệ đi | Mỗi tham số chính của Tabu-GLS, Memetic, ILS, SA, HYB thử ×0,5 và ×2. Thêm ablation Memetic không lai ghép | Bảng độ nhạy; tham số nào nhạy thì xem lại thiết kế |
| **P6. Đánh giá cuối** — ✅ xong 11/12, bổ sung 12/12 (`policy_all`: policy day/week trên B, C, E, F; `xlong`: 120 s trên 20 instance khó nhất, có MILP): 16 102 lượt, 0 không hợp lệ, audit 10/10; xem [results_suite.md](results_suite.md) | Chạy cả 9 phương pháp + HYB v2 trên TEST và OOD, nhóm `long` 30 s, policy `day`/`week`. Cập nhật README và báo cáo | Toàn bộ lượt có hash; kết luận dựa trên kiểm định có ý nghĩa thống kê |

## 7. Kết quả sau khi sửa (cập nhật 12/12/2026)

Kết quả đầy đủ ở [results_suite.md](results_suite.md). Đối chiếu với các nhận định ở mục 3:

- **HYB v2 nhiều siêu tham số (3.1):** HYB v3 bỏ bảng thưởng và hằng số điều khiển, và tốt hơn HYB v2 có ý nghĩa trên main (p Holm = 0,016); trên TUNE hai bản ngang nhau, phần hơn nằm ở TEST/OOD. HYB v3 vẫn không tách được khỏi ILS (p Holm = 0,56).
- **Tabu-GLS chuyên biệt theo kiểu instance (3.2):** vẫn đúng sau tinh chỉnh: gap 1,14 % trên B_exact (gần nhóm đầu) nhưng 2,23 % trên D_mixed và 4,08 % trên E_hard; ở 120 s Tabu-GLS vẫn kém nhóm đầu có ý nghĩa (p Holm = 0,022).
- **Memetic, phần tiến hóa đóng góp ít (3.3):** ablation không lai ghép không khác biệt có ý nghĩa (p Holm = 1).
- **CP-SAT, MILP (3.4):** trong 5 s chỉ hơn Greedy ít; MILP không dừng đúng giờ trên mô hình lớn (tối đa 52 s ở ngân sách 5 s) và gần như không cải thiện nghiệm Greedy ở policy `day`/`week` (cả trên D lẫn các loại khác). Cho 120 s cũng không bắt kịp: CP-SAT gap 3,97 %, MILP 4,94 % so với 0,36–0,41 % của nhóm đầu; MILP đứng yên từ 30 s.
- **Ngân sách dài:** ở 30 s và 120 s nhóm dẫn đầu (ILS, HYB v3, HYB v2, SA, Memetic) không tách được; lợi thế của HYB v3 so với HYB v2 chỉ thấy ở 5 s.
- **Overfit (3.5):** thứ hạng tune–test tương quan 0,98; không phương pháp nào tụt hạng trên TEST.
