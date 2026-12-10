# Kết quả đo sơ bộ v2 (6 instance, 9 phương pháp)

- Tổng số lượt chạy: **150**; lượt không hợp lệ hoặc lỗi: **0**.

- **Kết quả sơ bộ.** 150/150 lượt thiếu hash mã solver trong log.

## 2. Main (policy session, 5 s/lượt, 1 luồng/solver)

6 instance. Số seed quan sát theo phương pháp gồm Greedy 1, CP-SAT 3, MILP 3, ILS 3, SA 3, CP-LNS 3, Tabu-GLS 3, Memetic 3, HYB v2 3. Gap = (tham chiếu − K)/tham chiếu, tham chiếu = tối ưu đã chứng minh nếu có, nếu không = cận trên đã chứng minh (nên gap là cận trên của gap thật).

| Phương pháp | Gap TB (%) | Gap TB bộ biết tối ưu (%) | Gap TB bộ chưa biết (%) | Số bộ đạt tối ưu/cận (theo trung bình seed) | Thời gian TB (s) |
|---|---:|---:|---:|---:|---:|
| Greedy | 5.835 | 3.592 | 8.078 | 0/6 | 1.55 |
| CP-SAT | 5.488 | 4.196 | 6.780 | 0/6 | 4.88 |
| MILP | 6.137 | 4.196 | 8.078 | 0/6 | 4.93 |
| ILS | 2.034 | 1.418 | 2.650 | 0/6 | 5.00 |
| SA | 2.834 | 2.823 | 2.844 | 0/6 | 5.00 |
| CP-LNS | 4.049 | 2.886 | 5.211 | 0/6 | 5.00 |
| Tabu-GLS | 2.391 | 0.699 | 4.083 | 1/6 | 4.36 |
| Memetic | 2.275 | 1.592 | 2.958 | 0/6 | 5.02 |
| HYB v2 | 1.691 | 0.752 | 2.631 | 1/6 | 4.31 |

### Trạng thái mô hình chính xác (tách riêng SKIPPED_MODEL_LIMIT / BUILD_TIMEOUT)

| Phương pháp | Tổng lượt | OPTIMAL | FEASIBLE | UNKNOWN / NOT_SOLVED | BUILD_TIMEOUT | SKIPPED_MODEL_LIMIT |
|---|---:|---:|---:|---:|---:|---:|
| MILP | 18 | 0 | 15 | 0 | 0 | 3 |
| CP-SAT | 18 | 0 | 7 | 8 | 3 | 0 |

Lưu ý: các lượt `SKIPPED_MODEL_LIMIT` và `BUILD_TIMEOUT` của MILP/CP-SAT chỉ trả về nghiệm khởi tạo Greedy (không phải kết quả giải chính xác), cần đọc tách riêng với lượt đã giải.

### Gap trung bình theo họ dữ liệu (%)

| Họ | n | Greedy | CP-SAT | MILP | ILS | SA | CP-LNS | Tabu-GLS | Memetic | HYB v2 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| hdtt_block2 | 1 | 5.19 | 1.30 | 5.19 | 0.54 | 1.95 | 0.87 | 0.00 | 0.65 | 0.00 |
| sweep | 2 | 9.52 | 9.52 | 9.52 | 3.71 | 3.29 | 7.38 | 6.12 | 4.11 | 3.95 |
| tight | 3 | 3.59 | 4.20 | 4.20 | 1.42 | 2.82 | 2.89 | 0.70 | 1.59 | 0.75 |

### Họ sweep: gap TB (%) theo cấu trúc và hệ số tải

| Cấu trúc | Greedy | CP-SAT | MILP | ILS | SA | CP-LNS | Tabu-GLS | Memetic | HYB v2 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| short | 8.62 | 8.62 | 8.62 | 5.15 | 4.59 | 7.48 | 7.39 | 5.27 | 5.29 |
| teacherbound | 10.42 | 10.42 | 10.42 | 2.26 | 2.00 | 7.29 | 4.86 | 2.95 | 2.60 |

| Hệ số tải ρ | Greedy | CP-SAT | MILP | ILS | SA | CP-LNS | Tabu-GLS | Memetic | HYB v2 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1.2 | 9.52 | 9.52 | 9.52 | 3.71 | 3.29 | 7.38 | 6.12 | 4.11 | 3.95 |

### Kiểm định thống kê (trên gap trung bình mỗi instance)

Friedman: χ² = 35.5, df = 8, p = 2.17e-05 (n = 6 instance).

P-value Friedman dùng xấp xỉ χ² trên mẫu nhỏ và mang tính thăm dò.

| Phương pháp | Hạng TB (thấp = tốt) |
|---|---:|
| HYB v2 | 2.42 |
| Tabu-GLS | 2.75 |
| ILS | 2.83 |
| Memetic | 3.50 |
| SA | 4.33 |
| CP-LNS | 5.92 |
| Greedy | 7.50 |
| CP-SAT | 7.67 |
| MILP | 8.08 |

Wilcoxon signed-rank cặp đôi so với phương pháp hạng tốt nhất (**HYB v2**), hiệu chỉnh Holm:

| So với | HYB v2 thắng/hòa/thua | p (Holm) |
|---|---|---:|
| Greedy | 6/0/0 | 2.50e-01 |
| CP-SAT | 6/0/0 | 2.50e-01 |
| MILP | 6/0/0 | 2.50e-01 |
| CP-LNS | 6/0/0 | 2.50e-01 |
| SA | 4/0/2 | 6.25e-01 |
| Memetic | 4/0/2 | 6.56e-01 |
| ILS | 4/0/2 | 6.56e-01 |
| Tabu-GLS | 3/1/2 | 6.56e-01 |

Wilcoxon theo từng instance cần tối thiểu 5 seed ghép cặp. Đã kiểm định 0/6 instance.

### Anytime: gap TB (%) theo thời gian (lấy từ trace của lượt 5 s)

| Phương pháp | 0,5 s | 1 s | 2 s | 5 s |
|---|---:|---:|---:|---:|
| Greedy | 21.99 | 14.01 | 5.84 | 5.84 |
| CP-SAT | 23.37 | 13.57 | 5.85 | 5.49 |
| MILP | 22.88 | 14.27 | 6.14 | 6.14 |
| ILS | 21.44 | 11.71 | 2.78 | 2.03 |
| SA | 22.95 | 12.26 | 3.47 | 2.83 |
| CP-LNS | 19.65 | 13.44 | 4.77 | 4.09 |
| Tabu-GLS | 22.78 | 12.85 | 3.29 | 2.39 |
| Memetic | 22.02 | 11.82 | 2.85 | 2.27 |
| HYB v2 | 22.44 | 12.41 | 2.55 | 1.70 |

Lưu ý: ILS/SA/Tabu-GLS/Memetic/HYB v2 tự chia pha khởi tạo/làm nguội theo ngân sách, nên giá trị ở 0,5–2 s lấy từ trace của lượt 5 s chỉ xấp xỉ lượt chạy ngân sách ngắn hơn. CP-SAT, MILP và CP-LNS đã nối trace khởi tạo Greedy; phần dựng mô hình đi ngang cho đến khi backend tìm nghiệm tốt hơn (MILP qua MPSolver chỉ ghi mốc cuối sau khởi tạo).
