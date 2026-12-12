# Kết quả đánh giá trên bộ benchmark thống nhất (12/12/2026)

Tài liệu này tóm tắt đợt đo cuối (P6) trên bộ `data/suite` ([thiết kế](benchmark_suite.md)) cho 9 phương pháp cộng HYB v2 làm mốc so sánh. Mọi số liệu ở đây sinh ra từ `results/suite/<nhóm>/runs.jsonl` bằng `scripts/suite/analyze.py` và `scripts/suite/plot.py`; bảng đầy đủ nằm trong `results/suite/<nhóm>/analysis.md` và `results/suite/<nhóm>/tables/*.csv`, biểu đồ trong `results/suite/figures/`.

## 1. Thiết lập

| Mục | Giá trị |
|---|---|
| Máy | laptop i5-1145G7, Windows 11, Python 3.13, OR-Tools 9.15; 4 lượt chạy song song, mỗi solver 1 luồng |
| Mã nguồn | hash `fc0ef71e9a21…` (sha256 trên `timetable/**/*.py`), ghi trong từng lượt; script từ chối trộn lượt của mã khác |
| Phương pháp | `greedy`, `cp_sat`, `mip`, `ils`, `sa`, `lns`, `tabu_gls`, `memetic`, `hybrid` (= **HYB v3**), và `hybrid_v2` (HYB v2 giữ nguyên làm mốc) |
| Seed | phương pháp ngẫu nhiên 5 seed (policy, policy_all: 3 seed; xlong: 2 seed); Greedy, CP-SAT, MILP 1 lượt |
| Chỉ số | gap % = 100·(K* − K)/K*, với K* là nghiệm tốt nhất biết được (lớn nhất trong cận tham chiếu lúc dựng bộ và mọi lượt hợp lệ ở mọi nhóm). Seed được lấy trung bình trước, rồi mới so theo instance |
| Kiểm định | Friedman trên thứ hạng theo instance; Wilcoxon có dấu hạng (xấp xỉ chuẩn, hiệu chỉnh hạng bằng nhau) giữa phương pháp đứng đầu và từng phương pháp còn lại; hiệu chỉnh Holm; r là hệ số rank-biserial |
| Lọc | instance có cờ `uniform` (giải đúng được bằng `exact_uniform`) bị loại khỏi xếp hạng và báo cáo riêng |

| Nhóm | Instance | Ngân sách | Lượt | Lượt không hợp lệ |
|---|---|---|---|---|
| sanity (A) | 10 | 1 s, 3 policy | 300 | 0 |
| main (B–F, mọi split) | 217 (199 xếp hạng) | 5 s, `session` | 8 246 | 0 |
| long (E + bậc 4 của B, D trên test) | 26 | 30 s, `session` | 936 | 0 |
| policy (D test) | 32 | 5 s, `day` và `week` | 1 344 | 0 |
| policy_all (B, C, E test + F ood) | 118 (100 xếp hạng) | 5 s, `day` và `week` | 4 956 | 0 |
| xlong (E + bậc 4 của D trên test) | 20 | 120 s, `session`, có MILP | 320 | 0 |
| **Tổng** | | | **16 102** | **0** |

Mọi nghiệm đều được validator của dự án kiểm lại sau khi solver trả về. Hai nhóm `policy_all` và `xlong` được chạy sau (12/12) bằng cùng mã; các lượt mới có thể nâng K* của một số instance, nên gap ở mọi nhóm trong tài liệu này đã được tính lại trên toàn bộ 16 102 lượt (gap trung bình của mỗi nhóm tăng ≤ 0,07 điểm phần trăm, theo từng loại ≤ 0,1, chủ yếu ở E_hard; thứ hạng và kết luận kiểm định ở main, long, policy không đổi).

**Chỉ số.** Ngoài gap trung bình, `analysis.md` của mỗi nhóm có: trung vị và gap xấu nhất; % lượt đạt K*; % lượt đạt tối ưu đã chứng minh; gap trên các instance biết tối ưu; % lượt cách K* không quá 1 % sau 1 s và khi hết ngân sách; thời gian trung vị tới mức 1 %; thời gian vượt ngân sách. Gap là chỉ số chính vì so được giữa các instance có cỡ khác nhau (K tuyệt đối thì không).

## 2. Tinh chỉnh trước khi đo (chỉ dùng split TUNE)

Trước đợt đo, tham số được kiểm tra bằng phân tích độ nhạy một-tham-số-một-lần trên 67 instance TUNE × 2 seed × 5 s (5 628 lượt, `results/suite_tune/sens`). Luật chọn được viết trước khi chạy: chỉ đổi mặc định khi biến thể tốt hơn có ý nghĩa sau hiệu chỉnh Holm trong nhóm biến thể của cùng phương pháp (p < 0,05) **và** instance xấu nhất của mọi loại không tệ đi. Chỉ chạy một vòng.

| Kết quả | Biến thể | Gap TB (mặc định → biến thể) | W/T/L | p Holm |
|---|---|---|---|---|
| **ADOPT** | Tabu-GLS `max_steps` 240 → 120 | 1,95 → 1,59 | 44/13/10 | 1,5·10⁻⁵ |
| Bị loại dù có ý nghĩa | SA `initial_acceptance` 0,70 → 0,35 | 1,05 → 0,86 | 40/18/9 | 7·10⁻⁵, nhưng instance xấu nhất loại C tệ đi (2,49 → 2,87) |
| Bị loại dù có ý nghĩa | SA `final_acceptance` 0,01 → 0,005 | 1,05 → 0,94 | 35/13/19 | 0,045, nhưng instance xấu nhất loại D tệ đi (2,11 → 2,93) |
| Kém đi có ý nghĩa | ILS `ejection_depth` = 1; SA `initial_acceptance` = 0,90; LNS `max_requests` = 160 | | | |
| Không khác biệt | 30 biến thể còn lại (gồm Memetic không lai ghép, HYB v3 dùng chấp nhận SA, HYB v3 ×0,5/×2 ngân sách con) | | | |

Ablation Memetic không lai ghép (`crossover=False`) không khác biệt có ý nghĩa so với bản đầy đủ (p Holm = 1). Đây là bằng chứng rằng phần tiến hóa đóng góp ít trong ngân sách 5 s. Biểu đồ: `results/suite/figures/sensitivity.png`.

HYB v3 được thiết kế lại cũng chỉ dựa trên TUNE: một biến thể "đặt lại bằng chứng" của bộ chọn Thompson kém hơn có ý nghĩa (p = 0,005) và đã bị bỏ (`results/suite_tune/hyb3_reset`).

## 3. Kết quả chính (main, 199 instance, 5 s)

Friedman χ² = 1118, df = 9, p ≈ 6·10⁻²³⁵.

| Hạng TB | Phương pháp | Gap TB % | Trung vị | Xấu nhất | Đạt K* % | So với HYB v3: W/T/L | p Holm |
|---|---|---|---|---|---|---|---|
| 3,16 | **HYB v3** | **0,716** | 0,594 | **3,89** | 37,4 | — | — |
| 3,25 | ILS | 0,767 | 0,487 | 3,89 | 35,7 | 74/54/71 | 0,56 |
| 3,44 | HYB v2 | 0,816 | 0,512 | 4,80 | 39,0 | 81/55/63 | 0,016 |
| 4,38 | Memetic | 1,033 | 0,903 | 4,16 | 27,7 | 127/45/27 | 6·10⁻¹⁵ |
| 4,50 | SA | 1,088 | 0,736 | 5,68 | 26,5 | 109/33/57 | 1,2·10⁻⁶ |
| 4,94 | Tabu-GLS | 1,613 | 1,153 | 9,79 | 31,6 | 122/52/25 | 2,3·10⁻¹⁷ |
| 6,19 | LNS | 2,056 | 1,802 | 7,93 | 24,0 | 160/35/4 | 2,5·10⁻²⁷ |
| 7,67 | CP-SAT | 3,917 | 4,076 | 11,13 | 22,1 | 154/42/3 | 1,2·10⁻²⁶ |
| 8,68 | MILP | 4,554 | 4,702 | 11,62 | 10,1 | 178/20/1 | 3,2·10⁻³⁰ |
| 8,79 | Greedy | 4,663 | 4,795 | 11,62 | 9,0 | 180/18/1 | 1,7·10⁻³⁰ |

W/T/L đếm số instance HYB v3 tốt hơn / bằng / kém. Biểu đồ: `rank_main.png`, `gap_heatmap.png`.

Các chỉ số khác (tính theo lượt chạy):

| Phương pháp | Đạt K* % | Đạt tối ưu đã chứng minh % | ≤ 1 % sau 1 s % | ≤ 1 % khi hết giờ % | Gap trên instance biết tối ưu % |
|---|---|---|---|---|---|
| HYB v3 | 37,4 | 34,0 | 35,9 | **73,4** | **0,56** |
| ILS | 35,7 | 31,9 | 34,3 | 70,2 | 0,63 |
| HYB v2 | **39,0** | **35,5** | 34,5 | 68,5 | 0,57 |
| Memetic | 27,7 | 26,6 | 27,0 | 56,2 | 0,83 |
| SA | 26,5 | 22,3 | 22,3 | 56,7 | 1,10 |
| Tabu-GLS | 31,6 | 30,6 | 29,7 | 48,2 | 1,00 |
| LNS | 24,0 | 23,9 | 22,5 | 32,4 | 1,41 |
| CP-SAT | 22,1 | 22,1 | 17,1 | 23,6 | 2,79 |
| MILP | 10,1 | 10,1 | 13,1 | 14,1 | 3,65 |
| Greedy | 9,0 | 9,0 | 13,1 | 13,1 | 3,83 |

HYB v2 đạt đúng K* thường hơn một chút, nhưng HYB v3 về gần K* (≤ 1 %) thường hơn. CP-SAT, MILP và Greedy có tỷ lệ "đạt K*" không nhỏ chủ yếu nhờ các instance F (XHSTT dẫn xuất) và bậc 1 của B, D: ví dụ CP-SAT đạt K* trên 29/36 instance F, 0/12 instance E.

**Đọc kết quả.**

- HYB v3 đứng đầu nhưng **không khác biệt có ý nghĩa với ILS** (p Holm = 0,56). Kết luận đúng là "HYB v3 và ILS cùng nhóm dẫn đầu"; HYB v3 nhỉnh hơn ở gap trung bình và instance xấu nhất.
- HYB v3 tốt hơn HYB v2 có ý nghĩa (p Holm = 0,016) dù có ít hằng số chỉnh tay hơn.
- Ba phương pháp chính xác (CP-SAT, MILP) chỉ hơn Greedy một chút trong 5 s: mô hình quá lớn để thu hẹp khoảng cách trong ngân sách này.

### 3.1 Theo loại instance (gap TB %)

| Loại | n | Greedy | CP-SAT | MILP | ILS | SA | LNS | Tabu-GLS | Memetic | HYB v3 | HYB v2 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| B_exact | 36 | 4,10 | 3,54 | 3,92 | 1,13 | 1,92 | 2,33 | 1,14 | 1,36 | 1,09 | **1,00** |
| C_structure | 51 | 5,65 | 5,16 | 5,65 | 0,67 | 1,07 | 2,27 | 1,71 | 1,04 | **0,66** | 0,78 |
| D_mixed | 64 | 5,60 | 4,91 | 5,48 | 0,72 | 0,84 | 2,37 | 2,23 | 1,04 | **0,71** | 0,85 |
| E_hard | 12 | 5,50 | 5,03 | 5,12 | 2,46 | 2,09 | 3,97 | 4,08 | 2,52 | **2,02** | 2,61 |
| F_xhstt | 36 | 1,88 | 0,41 | 1,81 | 0,07 | 0,39 | 0,28 | 0,04 | 0,18 | **0,01** | 0,03 |

Instance xấu nhất theo loại (gap tối đa %): HYB v3 thấp nhất hoặc bằng thấp nhất ở 4/5 loại (B 3,45; C 1,60; D 2,63; F 0,29); ở E_hard ILS thấp hơn (3,62 so với 3,89).

Tabu-GLS mạnh trên B_exact (các instance chặt, gần bằng cận) nhưng yếu trên D/E. Đây là điểm yếu theo loại instance đã nêu trong [review](review.md#32-tabu-gls-chuyên-biệt-theo-kiểu-instance), và vẫn còn sau khi tinh chỉnh.

### 3.2 HYB v3 so với HYB v2

| Tập con | n | HYB v3 | HYB v2 | W/T/L | p | r |
|---|---|---|---|---|---|---|
| tất cả | 199 | 0,716 | 0,816 | 81/55/63 | 0,008 | 0,25 |
| split tune | 67 | 0,792 | 0,824 | 27/12/28 | 0,91 | 0,02 |
| split test | 96 | 0,928 | 1,107 | 49/12/35 | 0,003 | 0,37 |
| split ood | 36 | 0,011 | 0,026 | 5/31/0 | 0,043 | 1,00 |
| B_exact | 36 | 1,085 | 0,995 | 6/13/17 | 0,089 | −0,41 |
| C_structure | 51 | 0,655 | 0,780 | 30/3/18 | 0,023 | 0,38 |
| D_mixed | 64 | 0,710 | 0,853 | 30/8/26 | 0,14 | 0,23 |
| E_hard | 12 | 2,020 | 2,609 | 10/0/2 | 0,023 | 0,74 |

Trên TUNE (dữ liệu dùng để thiết kế) hai bản ngang nhau; phần HYB v3 hơn xuất hiện trên TEST và OOD. Như vậy lợi thế không đến từ việc khớp dữ liệu tune. Điểm yếu còn lại: B_exact, nơi HYB v3 dùng Tabu-GLS ít hơn HYB v2. Biểu đồ: `hybrid_pair.png`.

### 3.3 Khả năng tổng quát hóa (chống overfit)

| Split | n | ILS | SA | Tabu-GLS | Memetic | HYB v3 | HYB v2 |
|---|---|---|---|---|---|---|---|
| tune | 67 | 0,82 | 1,18 | 1,79 | 1,13 | 0,79 | 0,82 |
| test | 96 | 0,99 | 1,28 | 2,08 | 1,28 | 0,93 | 1,11 |
| ood | 36 | 0,07 | 0,39 | 0,04 | 0,18 | 0,01 | 0,03 |

Tương quan Spearman giữa thứ tự xếp hạng các phương pháp: tune–test 0,98; tune–ood 0,81; test–ood 0,76. Không phương pháp nào tụt hạng khi chuyển từ tune sang test. Thứ tự trên OOD (dữ liệu XHSTT dẫn xuất, dễ hơn nhiều) bị nén lại vì phần lớn phương pháp gần như đạt K*.

## 4. Ngân sách dài (long, 26 instance, 30 s)

Friedman χ² = 85,6, df = 7, p ≈ 10⁻¹⁵.

| Hạng TB | Phương pháp | Gap TB % | Xấu nhất | So với ILS: W/T/L | p Holm |
|---|---|---|---|---|---|
| 3,02 | ILS | 0,610 | 1,86 | — | — |
| 3,12 | HYB v3 | 0,621 | **1,60** | 14/2/10 | 1 |
| 3,25 | HYB v2 | 0,644 | 2,37 | 11/2/13 | 1 |
| 3,83 | SA | 0,921 | 3,15 | 13/1/12 | 0,22 |
| 4,13 | Memetic | 0,832 | 4,04 | 18/2/6 | 0,066 |
| 5,04 | Tabu-GLS | 1,908 | 6,15 | 20/0/6 | 0,005 |
| 5,73 | LNS | 1,560 | 4,54 | 24/0/2 | 8·10⁻⁵ |
| 7,88 | CP-SAT | 4,239 | 10,70 | 26/0/0 | 6·10⁻⁵ |

Với 30 s, ILS đứng đầu nhưng HYB v3, HYB v2, SA và Memetic đều **không khác biệt có ý nghĩa** với ILS (p Holm 1; 1; 0,22; 0,066); chỉ Tabu-GLS, LNS và CP-SAT kém hơn có ý nghĩa. HYB v3 có instance xấu nhất tốt nhất. (Bản trước của tài liệu này chỉ nêu ILS, HYB v3, HYB v2 là không phân biệt được; như vậy chưa đầy đủ.)

% lượt cách K* không quá 1 % khi hết 30 s: HYB v3 77,7; ILS 76,9; HYB v2 76,2; Memetic 69,2; SA 57,7; Tabu-GLS 42,3; LNS 41,5; CP-SAT 3,8. Sau 1 s gần như không phương pháp nào ở mức này (≤ 5,4 %): đây là các instance lớn. Đường gap theo thời gian (`anytime_long.png`): CP-SAT tốt nhất ở 1 s nhờ khởi tạo Greedy đầy đủ, sau đó gần như đứng yên từ 5 s; các phương pháp tìm kiếm cục bộ tiếp tục giảm gap gần tuyến tính theo log thời gian.

### 4.1 Ngân sách 120 s (xlong, 20 instance khó nhất, có MILP)

Nhóm này trả lời câu hỏi: nếu cho đủ thời gian, phương pháp chính xác có bắt kịp không. Instance: 12 E_hard và 8 D_mixed bậc 4 (test); 2 seed cho phương pháp ngẫu nhiên. Friedman χ² = 98,8, df = 8, p ≈ 7·10⁻¹⁸.

| Hạng TB | Phương pháp | Gap TB % | Xấu nhất | So với SA: W/T/L | p Holm | Đạt K* % | ≤ 1 % khi hết giờ % |
|---|---|---|---|---|---|---|---|
| 3,10 | SA | 0,373 | 1,47 | — | — | **40,0** | 87,5 |
| 3,17 | HYB v2 | 0,369 | 1,07 | 10/4/6 | 1 | 30,0 | 92,5 |
| 3,42 | ILS | **0,355** | 1,11 | 10/3/7 | 1 | 22,5 | **95,0** |
| 3,48 | HYB v3 | 0,407 | 1,78 | 11/3/6 | 1 | 22,5 | 85,0 |
| 4,08 | Memetic | 0,395 | **0,89** | 12/3/5 | 1 | 12,5 | **95,0** |
| 5,28 | LNS | 0,968 | 3,26 | 12/2/6 | 0,39 | 10,0 | 67,5 |
| 5,85 | Tabu-GLS | 1,725 | 5,17 | 16/0/4 | 0,022 | 7,5 | 35,0 |
| 7,85 | CP-SAT | 3,965 | 9,28 | 19/1/0 | 9·10⁻⁴ | 5,0 | 5,0 |
| 8,78 | MILP | 4,937 | 11,13 | 20/0/0 | 7·10⁻⁴ | 0,0 | 0,0 |

Gap trung bình theo thời gian (`anytime_xlong.png`):

| Phương pháp | 5 s | 30 s | 120 s |
|---|---|---|---|
| ILS | 2,38 | 0,58 | 0,36 |
| Memetic | 2,43 | 0,85 | 0,39 |
| HYB v3 | 3,09 | 0,70 | 0,41 |
| HYB v2 | 2,71 | 0,91 | 0,37 |
| SA | 2,30 | 1,64 | 0,37 |
| LNS | 4,02 | 1,93 | 0,97 |
| Tabu-GLS | 3,69 | 2,35 | 1,72 |
| CP-SAT | 5,75 | 4,43 | 3,97 |
| MILP | 5,47 | 4,94 | 4,94 |

**Đọc kết quả.**

- **Phương pháp chính xác không bắt kịp.** Sau 120 s, CP-SAT còn gap 3,97 % và MILP 4,94 %, gấp khoảng 10 lần nhóm dẫn đầu. MILP không cải thiện gì sau 30 s; CP-SAT chỉ giảm từ 4,43 xuống 3,97 trong 90 s cuối. Chỉ 1/20 lượt CP-SAT đạt K*.
- **Năm phương pháp tìm kiếm cục bộ hòa nhau.** SA, HYB v2, ILS, HYB v3 và Memetic không khác biệt có ý nghĩa (p Holm = 1); LNS cũng chưa tách được (p Holm 0,39) dù gap gấp đôi. Lợi thế của HYB v3 ở 5 s (p Holm 0,016 so với HYB v2) không còn ở 120 s.
- **SA tăng mạnh ở cuối** vì lịch hạ nhiệt kéo dài theo ngân sách: ở 30 s SA còn 1,64 %, đến 120 s xuống 0,37 %. So SA ở các ngân sách khác nhau cần lưu ý điểm này.
- **Ổn định:** Memetic có instance xấu nhất tốt nhất (0,89 %); HYB v3 xấu nhất 1,78 %.
- Theo loại: trên D bậc 4, HYB v2 và SA cùng 0,22 %, ILS 0,23 %; trên E_hard, Memetic 0,40 %, ILS 0,44 %, SA 0,47 %, HYB v2 0,47 %, HYB v3 0,49 %.

Với 20 instance và 2 seed, nhóm này đủ để kết luận "phương pháp chính xác kém xa" (p Holm < 0,001) nhưng không đủ để xếp thứ tự trong nhóm dẫn đầu.

## 5. Chính sách khối học (policy, D_mixed test, 32 instance, 5 s)

| Phương pháp | session | day | week |
|---|---|---|---|
| ILS | 0,71 | 1,07 | 1,04 |
| HYB v3 | 0,75 | 1,02 | 1,05 |
| SA | 0,95 | 1,08 | 1,27 |
| Memetic | 1,10 | 1,53 | 1,50 |
| Tabu-GLS | 2,26 | 2,04 | 1,94 |
| LNS | 2,40 | 2,62 | 2,06 |
| CP-SAT | 4,80 | 4,02 | 3,11 |
| MILP | 5,63 | 4,45 | 3,44 |
| Greedy | 5,63 | 4,45 | 3,44 |

K* của `day` và `week` không được thấp hơn K* của `session`: mọi lịch hợp lệ theo buổi cũng hợp lệ theo ngày và theo tuần, nên tối ưu thỏa session ≤ day ≤ week. Phân tích dùng chuỗi này khi tính K*.

Ở cả `day` và `week`, ILS đứng đầu; HYB v3 (p Holm 1 và 0,62) và SA (1 và 0,2) không khác biệt có ý nghĩa với ILS; Memetic, Tabu-GLS, LNS, CP-SAT, MILP và Greedy kém hơn có ý nghĩa (p Holm ≤ 0,004). Thứ hạng giữa các policy ổn định. Trên cả 64 cặp instance–policy của nhóm này, MILP trả về đúng giá trị của nghiệm khởi tạo Greedy: trong 5 s SCIP không cải thiện được gì. Biểu đồ: `policy_heatmap.png`.

**Các phương pháp chưa tận dụng được ràng buộc nới.** Với ILS, HYB v3, SA và Memetic, gap ở `day`/`week` lớn hơn ở `session`. Trên 10/32 instance, nghiệm tốt nhất mà mọi phương pháp tìm được trong 5 s dưới `day` thấp hơn nghiệm tốt nhất dưới `session` (với `week` cũng 10/32), dù nghiệm `session` vẫn hợp lệ dưới hai policy kia. Một giải thích có thể (chưa kiểm chứng): khi ràng buộc nới, lân cận lớn hơn nên cùng ngân sách đi được ít bước hơn. Hướng sửa rẻ: khởi tạo lần chạy `day`/`week` bằng nghiệm `session`.

### 5.1 Policy trên các loại còn lại (policy_all, 5 s)

Để kiểm tra kết luận ở trên có chỉ đúng với loại D hay không, `day` và `week` được chạy thêm trên B, C, E (test) và F (ood): 118 instance, trong đó 100 xếp hạng (18 instance F có thời lượng đồng nhất bị loại như ở main); 3 seed.

| Phương pháp | session | day | week |
|---|---|---|---|
| HYB v3 | **0,65** | **0,89** | **0,84** |
| ILS | 0,75 | 1,01 | 0,88 |
| Memetic | 0,95 | 1,33 | 1,17 |
| SA | 1,07 | 1,51 | 1,49 |
| Tabu-GLS | 1,29 | 1,41 | 1,32 |
| LNS | 1,69 | 2,37 | 1,74 |
| CP-SAT | 2,99 | 2,99 | 2,58 |
| MILP | 3,74 | 3,65 | 3,10 |
| Greedy | 3,87 | 3,65 | 3,09 |

Gap TB % trên 100 instance xếp hạng (session lấy từ nhóm main). Biểu đồ: `policy_all_heatmap.png`.

| Policy | Friedman | Đứng đầu | Không khác biệt có ý nghĩa | Kém hơn có ý nghĩa (p Holm) |
|---|---|---|---|---|
| day | χ² = 463, p ≈ 6·10⁻⁹⁵ | ILS (hạng 2,85) | HYB v3 (hạng 3,00; p Holm 0,57) | Tabu-GLS, Memetic, SA, LNS, CP-SAT, Greedy, MILP (≤ 5·10⁻⁵) |
| week | χ² = 422, p ≈ 4·10⁻⁸⁶ | HYB v3 (hạng 2,91) | ILS (hạng 3,05; p Holm 0,33) | Memetic, Tabu-GLS, SA, LNS, CP-SAT, Greedy, MILP (≤ 2·10⁻⁷) |

**Kết luận của mục 5 được xác nhận ngoài loại D:**

- ILS và HYB v3 vẫn là cặp dẫn đầu và không tách được nhau. Khác với D, ở đây SA kém hơn có ý nghĩa.
- Hiện tượng "chưa tận dụng ràng buộc nới" lặp lại: trên 22/100 instance (`day`) và 19/100 (`week`), nghiệm tốt nhất mọi phương pháp tìm được còn thấp hơn nghiệm tốt nhất dưới `session`; gap ở cả `day` và `week` lớn hơn `session` với HYB v3, ILS, Memetic, Tabu-GLS, SA và LNS.
- MILP chỉ hơn Greedy rất ít (week 3,10 so với 3,09 ở mức trung bình; giống hệt ở `day`): trong 5 s SCIP gần như không cải thiện nghiệm khởi tạo.
- Theo loại (`day`): trên E_hard SA tốt nhất (1,94 %) và LNS kém nhất trong nhóm tìm kiếm (6,75 %); trên F, Tabu-GLS và HYB v3 gần bằng K* (0,03 %).
- **Lượt bị cắt khi đang dựng nghiệm.** 79/4 956 lượt kết thúc thấp hơn Greedy, tất cả trên B và E trừ 1 lượt F. Với các instance 3 500–3 900 yêu cầu, chỉ riêng bước dựng nghiệm Greedy dưới `day` đã mất gần trọn 5 s; khi máy bận (4 lượt song song), lượt bị cắt trước khi dựng xong. Ví dụ: LNS đạt 1 438 so với 3 755 của Greedy trên E_tight_n100_short_s0 (`seed_wall_time` 4,95 s, 0 vòng lặp); ILS đạt 1 849 so với 3 390 trên E_tight_n100_all_s0. Đây là các gap xấu nhất 17–24 % trong bảng tổng quan của `policy_all/analysis.md`; không phải lỗi solver, mà là hạn chế đã nêu ở mục 7: 5 s quá ngắn cho instance lớn với hiện thực Python.

## 6. Nhóm sanity (A, 1 s)

Mọi phương pháp đạt K* trên 9/10 instance. Instance còn lại là A_max_size (T = N = M = 100, mọi môn cùng thời lượng): pha 0 của HYB v3 và HYB v2 giải đúng bằng luồng cực đại trong khoảng 0,2 s (K = 6 000), còn các phương pháp khác chưa đạt K* trong 1 s ở cả 3 policy (ILS đạt 5 635).

## 7. Hạn chế và lưu ý khi trích dẫn

1. **MILP vượt ngân sách.** SCIP không dừng đúng giờ trong tiền xử lý và LP gốc của mô hình lớn: 23/199 lượt main vượt quá 1 s, tối đa 52 s (F_brazil6_full_pool3) và 45 s (F_brazil4_full_pool3); ở `policy_all` 43/200 lượt, tối đa 42 s; ở `xlong` 10/20 lượt, tối đa 9,3 s. Sai lệch này chỉ có lợi cho MILP, và MILP vẫn xếp cuối hoặc gần cuối, nên kết luận không đổi. Ở nhóm main và long, mọi phương pháp khác vượt tối đa 0,25 s; trên cả 16 102 lượt, tối đa 1,58 s (một lượt LNS ở `policy_all`).
2. **Lỗi nội bộ OR-Tools 9.15.** Phần phát hiện đối xứng của CP-SAT ném `IndexError: raw_hash_map::at` trên một số bài toán con của LNS (tái hiện được: C_size-XL_s0, LNS `max_requests=40`, seed 1). `cp_sat.py` bắt lỗi này và giải lại với `symmetry_level=0`; trường `solver_exception` ghi lại mỗi lần xảy ra.
3. **Số đo phụ thuộc đồng hồ.** Mọi lượt dừng theo thời gian thực trên một laptop chạy 4 lượt song song; chạy lại trên máy khác sẽ cho số hơi khác. Ở 5 s, instance lớn nhất (3 500–3 900 yêu cầu) sát giới hạn: một số lượt bị cắt trước khi dựng xong nghiệm ban đầu (mục 5.1).
4. **Gap là so với K* thực nghiệm**, không phải tối ưu đã chứng minh, trừ các instance có cờ tối ưu đã biết (cột "gap on known-opt" trong `analysis.md`).
5. Instance OOD là dữ liệu XHSTT **đã dẫn xuất** (bỏ phòng và ràng buộc mềm), không so được với kết quả XHSTT công bố.

## 8. Kiểm tra tính nhất quán của số liệu

`scripts/suite/audit.py` kiểm tra lại toàn bộ 16 102 lượt độc lập với script phân tích và ghi kết quả vào `results/suite/audit.md`. Cả 10 kiểm tra cứng đều đạt:

| Kiểm tra | Nội dung |
|---|---|
| Đầy đủ | Mọi lượt đã lên kế hoạch của cả 6 nhóm có mặt đúng một lần, không thừa |
| Mã băm | Mọi lượt cùng một mã solver, trùng với mã hiện tại |
| File instance | 227 file khớp sha256 trong manifest; mọi lượt dùng đúng file đó |
| Hợp lệ | Mọi nghiệm qua validator, không lượt nào lỗi |
| Miền giá trị | 0 ≤ K ≤ L; K không vượt cận tham chiếu (9 802 lượt có cận) và cận do chính solver báo |
| Tối ưu đã biết | Không lượt nào vượt tối ưu đã biết |
| Trạng thái OPTIMAL | Cả 4 313 lượt báo OPTIMAL đều đạt K tốt nhất mà mọi lượt tìm được |
| Cận của solver | Không cận trên nào do solver báo thấp hơn một nghiệm khả thi đã tìm được |
| Anytime | Mọi vết không giảm theo thời gian và không vượt K cuối |
| Pha 0 | HYB v3 và v2 đạt đúng tối ưu luồng cực đại trên cả 236 lượt có thời lượng đồng nhất |

Thông tin thêm: Greedy cho cùng K trên mọi nhóm (tất định, 547 cặp instance–policy); 113/133 tối ưu đã biết được ít nhất một lượt đạt, 20 tối ưu chưa đạt đều thuộc họ `tight` (B và E) có nghiệm gieo sẵn, thiếu 2–21 yêu cầu. Nghiệm tốt nhất thô theo đúng thứ tự session ≤ day ≤ week trên 100/150 instance có đo policy; các ngoại lệ là do tìm kiếm chưa đủ dưới policy nới (mục 5), phân tích đã nâng K* tương ứng.

## 9. Chạy lại

```bat
.venv\Scripts\python.exe scripts/suite/tune.py sens --seeds 2 --jobs 4 --reference ils
.venv\Scripts\python.exe scripts/suite/evaluate.py sanity --jobs 4
.venv\Scripts\python.exe scripts/suite/evaluate.py main --jobs 4
.venv\Scripts\python.exe scripts/suite/evaluate.py long --jobs 4
.venv\Scripts\python.exe scripts/suite/evaluate.py policy --jobs 4
.venv\Scripts\python.exe scripts/suite/evaluate.py policy_all --jobs 4 --seeds 3
.venv\Scripts\python.exe scripts/suite/evaluate.py xlong --jobs 4 --seeds 2
.venv\Scripts\python.exe scripts/suite/analyze.py
.venv\Scripts\python.exe scripts/suite/plot.py
.venv\Scripts\python.exe scripts/suite/plot.py --lang vi
.venv\Scripts\python.exe scripts/suite/audit.py
.venv\Scripts\python.exe scripts/report/build_dashboard.py
```

Đợt đo đầy đủ mất khoảng 8,3 giờ với 4 lượt song song: main 2,2 h, long 1,9 h, policy 0,4 h, policy_all 1,1 h, xlong 2,7 h.
