# Bộ benchmark thống nhất (`data/suite`)

Bộ này thay cho cách chia theo phiên bản (v1 `data/legacy/set1_synthetic`, v2 `data/legacy/set2_structured`, `data/legacy/set3_xhstt`).
Ở đây benchmark được chia theo **loại**. Mỗi loại được dựng thành **thang bậc 1–4**, và mỗi instance có nhãn **tách tập** (tune / test / ood).
Các bộ cũ vẫn được giữ nguyên để tái lập báo cáo cũ, nhưng không còn dùng cho các đánh giá mới.

- Mã sinh: `benchmarks/factors.py` (bộ sinh theo yếu tố), `benchmarks/catalog.py` (6 loại), `benchmarks/build.py` (ghi file + tham chiếu), `benchmarks/survey.py` (khảo sát).
- Mã sinh nằm ngoài `timetable/`, nên khi sửa benchmark thì hash mã của solver không đổi.
- Lệnh: `python -m benchmarks.build all` rồi `python -m benchmarks.survey`. Cùng lệnh thì cho ra file instance giống hệt từng byte.

## 1. Vì sao phải dựng lại

Tóm tắt từ [review.md](review.md) và [khảo sát](../results/suite_survey/survey.md):

| Vấn đề ở bộ cũ | Cách bộ mới xử lý |
|---|---|
| Họ sweep chiếm 64 % bộ v2; mỗi ô thiết kế chỉ có 1 instance | Thiết kế Graeco-Latin cân bằng mọi cặp yếu tố; có bản lặp |
| Tải GV gắn với cỡ: số GV cố định theo cỡ, nên medium bị thiếu GV (τ 1,27–1,87) ngay cả ở ρ = 0,8 | Số GV T được **suy ra từ τ**: cỡ và tải GV là hai yếu tố độc lập |
| Tải danh nghĩa không đạt: `sweep_short_medium_r120` thực tế chỉ 1,03, `unit_medium_r100` cũng thiếu tải | Ghi lại tải thực đạt được; loại instance lệch quá 10 % (`check_factors`); M = 100 cho mọi cỡ |
| Thiếu kiểu GV linh hoạt (mỗi môn 3–6 GV), lớp lệch tải, độ dài hai đỉnh | Thêm yếu tố `eligibility` (flex/normal/scarce/single), `spread` (uniform/hetero), `durations` (thêm bimodal) |
| Bộ "mixed" chỉ trộn độ dài tiết | Bộ D_mixed trộn cả 6 yếu tố |
| Gap thật chỉ đo được trên 6 bộ tight; 10/16 bộ biết tối ưu có độ dài đồng nhất | Bộ B_exact: 40 instance biết tối ưu ở 4 bậc. Bộ độ dài đồng nhất được gắn cờ `uniform` để báo cáo riêng |
| Tập đánh giá trùng tập dùng để chỉnh | Nhãn `split`: chỉ được chỉnh trên `tune`, báo cáo trên `test` và `ood` |
| Bộ "khó" được chọn sau khi đã xem kết quả | E_hard được định nghĩa bằng tổ hợp yếu tố, chốt trong mã **trước** mọi lượt chạy |

## 2. Sáu yếu tố của bộ sinh

| Yếu tố | Mức | Ý nghĩa |
|---|---|---|
| `size` | S (N 10), M (25), L (40), XL (55); M = 100 môn | Số lớp |
| `rho` | 0,8 · 1,0 · 1,3 · 1,6 | Tải lớp = tiết yêu cầu trung bình / 60 |
| `tau` | 0,9 · 1,0 · 1,5 · 2,5 | Tải GV = tổng tiết yêu cầu / (60·T); T suy ra từ τ |
| `eligibility` | flex (3–6 GV/môn) · normal (1–3) · scarce (1/3 số môn thuộc vài GV chuyên) · single (đúng 1 GV, như dữ liệu trường thật) | Mức linh hoạt khi phân công |
| `durations` | short · mixed · long · bimodal (1–2 hoặc 5–6 tiết) | Phân bố độ dài khối |
| `spread` | uniform (×0,85–1,15) · hetero (×0,5–1,5) | Độ lệch tải giữa các lớp |

- N dừng ở 55 để mọi cặp (ρ, τ) đều có T ≤ 100. Cặp gắt nhất là ρ = 1,6, τ = 0,9, cần 98 GV.
- Hệ số tải lớp được phân tầng (chia đều rồi xáo trộn), nên trung bình luôn đúng bằng ρ ngay cả khi N nhỏ.
- Đã kiểm tra trên toàn bộ 4⁵·2 = 2048 tổ hợp × 3 bản lặp: không instance nào lệch tải quá 10 % (`tests/test_benchmark_suite.py`).

## 3. Sáu bộ và các bậc

| Bộ | Mục đích | Bậc 1 → 4 | Tối ưu | Tách tập |
|---|---|---|---|---|
| **A_sanity** | Kiểm tra đúng/sai: tình huống biên, đủ 3 policy, cỡ tối đa T = N = M = 100 | (một bậc) | Có | sanity, không xếp hạng |
| **B_exact** | Đo **gap thật** | 1: planted dày (S, M) · 2: planted L + độ dài đồng nhất · 3: planted 100 % tải N = 20–40 · 4: planted 100 % tải N = 60–80 | Có (lời giải gieo / max-flow) | bản lặp 0 tune, 1 test; độ dài đồng nhất chỉ test |
| **C_structure** | Tác động riêng của từng yếu tố: thay một yếu tố, giữ các yếu tố khác ở điểm gốc (M, ρ 1, τ 1, normal, mixed, uniform) | Vị trí giá trị trên thang của yếu tố | Cận; instance nhỏ có thể được chứng minh | bản lặp 0 tune, 1–2 test |
| **D_mixed** | Tương tác giữa các yếu tố: Graeco-Latin 4×4 (hàng = cỡ, cột = eligibility, 3 hình vuông Latin trực giao cho ρ, τ, durations) × spread | Cỡ S, M, L, XL | Cận | bản lặp 0 tune, 1 test |
| **E_hard** | Trường hợp cực khó, chốt trước khi chạy | (đều bậc 4) | 4 planted N 80–100 có tối ưu; 8 tổ hợp yếu tố gắt nhất | chỉ test |
| **F_xhstt** | Ngoài phân phối: suy ra từ kho XHSTT bản mới nhất (ALL_INSTANCES, 16/11/2022). Nhóm con `real_school` (14 trường: Brazil 1–7, Phần Lan ×5, Hy Lạp WGU 3/5) và `artificial` (hdtt4–7, Abramson15, Sudoku4x4) | Theo số yêu cầu L | Hầu hết biết tối ưu | chỉ ood |

**Bậc** được định nghĩa bằng tham số cấu trúc, chốt trước. Việc độ khó có tăng theo bậc hay không được kiểm tra sau bằng **Greedy**, một baseline không nằm trong các method đề xuất (mục 5).

**Planted dày** (`planted_random`, `packed=True`): bắt đầu từ một instance quá tải, đặt từng yêu cầu ngẫu nhiên nhưng ưu tiên vị trí kề các khối đã có, rồi bỏ những yêu cầu không đặt được. Mọi yêu cầu còn lại đều có trong lời giải gieo, nên tối ưu = L. Khảo sát cho thấy loại này **dễ** (ILS 2 s luôn đạt tối ưu), vì vậy chỉ dùng ở bậc 1–2.

**Planted 100 % tải** (`tight`): mọi lớp và mọi GV bận đủ 60 tiết. Khảo sát cho thấy độ khó tăng theo N. GV decoy làm bài **dễ hơn** vì có thêm GV để chọn, nên các bậc khó không dùng decoy.

## 4. Tham chiếu của mỗi instance

Với mỗi policy, tham chiếu được lấy theo thứ tự mạnh nhất trước:

1. `PLANTED_WITNESS`: có lời giải gieo xếp hết mọi yêu cầu.
2. `EXACT_FLOW`: độ dài đồng nhất; giải bằng max-flow + tô màu König.
3. `BOUND_MET`: một lời giải tìm được trong lúc build (Greedy, hoặc CP-SAT nếu L ≤ 400) chạm cận relaxation.
4. `CP_SAT_OPTIMAL`: CP-SAT đóng được mô hình đầy đủ (L ≤ 400, 8 luồng).
5. `BOUND`: chỉ có cận trên.

Ngoài ra, `best_known` lưu nghiệm khả thi tốt nhất tìm được khi build, dùng cho chỉ số "so với nghiệm tốt nhất đã biết".

## 5. Kết quả khảo sát

Xem [results/suite_survey/survey.md](../results/suite_survey/survey.md) (bảng đầy đủ) và hình `results/suite_survey/instance_space.png`.

Kết quả build ngày 10/12/2026: 227 instance, trong đó 10 sanity, 67 tune, 150 test + ood.

| Bộ | n | Bậc 1/2/3/4 | Tách tập | Tham chiếu |
|---|---:|---|---|---|
| A_sanity | 10 | 10/0/0/0 | sanity | 10 EXACT_FLOW |
| B_exact | 40 | 8/8/12/12 | 18 tune, 22 test | 36 lời giải gieo, 4 max-flow |
| C_structure | 51 | 15/6/15/15 | 17 tune, 34 test | 51 chỉ có cận |
| D_mixed | 64 | 16/16/16/16 | 32 tune, 32 test | 12 biết tối ưu (10 CP-SAT, 2 cận được chạm), 52 cận |
| E_hard | 12 | 0/0/0/12 | 12 test | 4 lời giải gieo, 8 cận |
| F_xhstt | 50 | 12/22/16/0 | 50 ood | 47 biết tối ưu (max-flow 18, cận được chạm 16, CP-SAT 13), 3 chỉ có cận |

**Đã đạt**

- **Cân bằng.** Trong D_mixed, mọi cặp yếu tố có số lần gặp đúng bằng nhau: 4 lần cho mỗi tổ hợp mức của cặp 4×4, 8 lần cho cặp có `spread`. Tune và test chia đều 32/32.
- **Tách được tải GV khỏi tải lớp.** Trong hình `instance_space.png`, bộ cũ nằm trên các vệt chéo (τ tăng cùng ρ, vì số GV cố định theo cỡ). Bộ mới tạo thành lưới, nên τ và ρ là hai yếu tố độc lập.
- **Biết tối ưu:** 103/217 instance được xếp hạng (47 %). Bộ cũ: v2 29 %, v1 25 %, real 0 %.
- **Bậc khó, kiểm bằng Greedy (gap TB, %).** D_mixed tăng đều 4,13 → 7,11 → 7,68 → 8,09. E_hard cao nhất (10,98). Trong B_exact, bậc 3–4 (4,74 và 7,77) khó hơn rõ so với bậc 1–2.
- **Phủ không gian:** lưới ρ × τ 33 ô (bộ cũ 31), lưới GV/môn × độ dài 20 ô (bộ cũ 16). Thêm vùng single (đúng 1 GV), vùng flex (khoảng 4,5 GV/môn) và nhóm GV lớn (8–20).

**Giới hạn còn lại, cần biết khi đọc kết quả**

- **Vùng τ > 2,7 không còn.** Bộ cũ có teacherbound với τ 3–6. Bộ mới dừng ở 2,5, vì khi τ = 6 chỉ phục vụ được khoảng 1/6 nhu cầu, và tình huống đó khó gặp trong thực tế. Riêng phần tự sinh (A–E) phủ 28 ô của lưới ρ × τ; tổng 33 ô là nhờ F_xhstt bổ sung vùng tải thấp. Muốn giữ vùng τ cao thì có thể thêm một mức τ = 4 vào thang C mà không phải đổi thiết kế.
- **Bậc của C là vị trí trên thang yếu tố, không phải độ khó.** Greedy cho thấy:
  - τ càng cao càng khó (6,5 → 10,1);
  - bimodal là kiểu độ dài khó nhất (11,1);
  - flex và scarce lại *dễ hơn* normal (4,4 và 4,3 so với 8,2);
  - ρ > 1 làm gap giảm (4,9 và 4,7 so với 8,2).

  Gap ở bộ C được tính tới cận, nên một phần chênh lệch có thể đến từ độ lỏng của cận chứ không phải từ nghiệm.
- **B bậc 2 dễ hơn bậc 1** (1,33 so với 2,76), vì bậc 2 chứa các bộ độ dài đồng nhất mà Greedy xếp gần như tối ưu. Bậc 1–2 nên đọc chung là "tầng dễ".
- **C và hầu hết D chỉ có cận.** CP-SAT chạy 20 s với 8 luồng không đóng được instance C nào, kể cả cỡ S (L ≈ 170). So sánh trên C và D nên dùng thêm chỉ số so với nghiệm tốt nhất đã biết (`best_known`, cập nhật từ mọi lượt chạy), không chỉ dùng gap tới cận.
- **F_xhstt dễ.** 47/50 instance đạt tối ưu chứng minh được ngay khi build, gap Greedy chỉ 1,3–1,9 %. Bộ này dùng để kiểm tra method không hỏng khi gặp dữ liệu thật, chứ không phân định được các method mạnh. Ba instance còn mở là `brazil5_full_pool3`, `brazil7_full_pool3` và `finland_secondary2_stretch2_pool3`.
- **Dữ liệu công khai khớp với mô hình của đề rất ít.** Ngoài XHSTT, các bộ gần nhất là ITC-2007 Track 3 (Udine) và ITC 2019. Cả hai đều là thời khóa biểu đại học (curriculum, chia sinh viên, phòng học) nên không đưa vào. Xem mục 6.

## 6. Rà soát kho XHSTT (bản mới nhất)

- **Nguồn.** Tệp `ALL_INSTANCES.zip` tải từ trang lưu trữ của Đại học Twente (bảng ghi: phiên bản 16/11/2022, 12 nước, 48 bộ), tải bằng `scripts/fetch_external_data.py --dataset ALL_INSTANCES --extract`. Biên nhận và SHA-256 nằm trong `data/external/receipts/`. Zip thực tế chứa **49** file XML: bảng trên trang ghi 48, có thể vì không tính Sudoku4x4.
- **So với bản cũ.** Nội dung 6 trường đã dùng trước đây (Brazil 2/4/6, Phần Lan High/Secondary/College) giống hệt giữa ALL_INSTANCES và XHSTT-2014. Dữ liệu không đổi; chỉ nguồn được chuyển sang bản mới nhất.
- **Quy tắc, áp cùng một cách cho cả 49 file** (`catalog.xhstt_review`). Quyết định và lý do của từng file nằm trong `data/suite/F_xhstt/source_review.json`.
  - R1: ≥ 90 % sự kiện có đúng 1 lớp + 1 GV.
  - R2: tuần gốc có tối đa 60 tiết.
  - R3: sau khi chuyển đổi, T, N, M ≤ 100.
- **Kết quả.** Nhận 20 file (14 trường thật, 6 nhân tạo), cho 50 instance. Loại 29 file:

| Lý do | Số file | File |
|---|---:|---|
| R1: không đủ 90 % sự kiện "1 lớp + 1 GV" | 22 | Úc ×3, Séc, Đan Mạch ×3 (không có lớp, chỉ có học sinh), Phần Lan ArtificialSchool (82 %), Hy Lạp ×5, Ý 1, Hà Lan ×5, Nam Phi Woodlands (77 %), Tây Ban Nha, Mỹ (không có lớp) |
| R2: tuần gốc > 60 tiết | 4 | All11 (121), All15 (225), Kosovo (62), Nam Phi Lewitt (148, có khối dài 45 tiết) |
| R3: > 100 môn hoặc GV sau chuyển đổi | 3 | Anh St Paul, Ý 4, hdtt8 |

- **Thay đổi so với bản F trước.** Bỏ ZA-WD-09 (Nam Phi Woodlands), vì chỉ giữ được 77 % sự kiện. Thêm Brazil 1/3/5/7, Phần Lan Elementary/Secondary2, Hy Lạp WGU 3/5, Abramson15, Sudoku4x4. Bỏ biến thể `x2` của Brazil, vì cùng vai trò với `full`.
- **Biến thể của mỗi trường.** Mỗi trường được nhận có 2–3 instance, chọn theo quy tắc cố định:
  - `native`: giữ nguyên tiết.
  - Một biến thể đầy tải: `full` (lặp tiết đến 60) hoặc `stretch2` (nhân đôi độ dài).
  - Bản `pool3` của biến thể đầy tải: GV được **ghép nhóm 3 một cách tự đặt** để tạo lựa chọn GV.

  Biến thể nào vượt giới hạn thì lấy biến thể kế tiếp theo thứ tự.
