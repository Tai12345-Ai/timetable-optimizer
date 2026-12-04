# Kết quả bộ trường thật

- Tổng số lượt chạy: **810**; lượt không hợp lệ hoặc lỗi: **0**.

## 2. Main (policy session, 5 s/lượt, 1 luồng/solver)

18 instance; seeds: ILS/SA/CP-LNS/HYB 10, CP-SAT 3, Greedy/MILP 1. Gap = (tham chiếu − K)/tham chiếu, tham chiếu = tối ưu đã chứng minh nếu có, nếu không = cận trên đã chứng minh (nên gap là cận trên của gap thật).

| Phương pháp | Gap TB (%) | Gap TB bộ biết tối ưu (%) | Gap TB bộ chưa biết (%) | Số bộ đạt tối ưu/cận (theo trung bình seed) | Thời gian TB (s) |
|---|---:|---:|---:|---:|---:|
| Greedy | 0.735 | – | 0.735 | 9/18 | 0.10 |
| CP-SAT | 0.006 | – | 0.006 | 17/18 | 1.77 |
| ILS | 0.006 | – | 0.006 | 17/18 | 1.45 |
| SA | 0.097 | – | 0.097 | 13/18 | 2.01 |
| CP-LNS | 0.033 | – | 0.033 | 14/18 | 1.69 |
| MILP | 0.604 | – | 0.604 | 10/18 | 2.95 |
| HYB (mới) | 0.006 | – | 0.006 | 17/18 | 1.45 |

### Gap trung bình theo họ dữ liệu (%)

| Họ | n | Greedy | CP-SAT | ILS | SA | CP-LNS | MILP | HYB (mới) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| real_full | 3 | 2.77 | 0.04 | 0.03 | 0.51 | 0.17 | 2.10 | 0.03 |
| real_full_pool3 | 3 | 0.63 | 0.00 | 0.00 | 0.07 | 0.01 | 0.63 | 0.00 |
| real_native | 5 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| real_stretch2 | 2 | 0.81 | 0.00 | 0.00 | 0.00 | 0.03 | 0.63 | 0.00 |
| real_stretch2_pool3 | 2 | 0.31 | 0.00 | 0.00 | 0.00 | 0.00 | 0.31 | 0.00 |
| real_x2 | 3 | 0.26 | 0.00 | 0.00 | 0.00 | 0.00 | 0.26 | 0.00 |

### Kiểm định thống kê (trên gap trung bình mỗi instance)

Friedman: χ² = 17.2, df = 6, p = 8.45e-03 (n = 18 instance).

| Phương pháp | Hạng TB (thấp = tốt) |
|---|---:|
| ILS | 3.25 |
| HYB (mới) | 3.25 |
| CP-SAT | 3.33 |
| CP-LNS | 3.75 |
| SA | 4.06 |
| MILP | 5.03 |
| Greedy | 5.33 |

Wilcoxon signed-rank cặp đôi so với phương pháp hạng tốt nhất (**ILS**), hiệu chỉnh Holm:

| So với | ILS thắng/hòa/thua | p (Holm) |
|---|---|---:|
| Greedy | 9/9/0 | 2.34e-02 |
| MILP | 8/10/0 | 3.91e-02 |
| SA | 5/13/0 | 2.50e-01 |
| CP-LNS | 4/14/0 | 3.75e-01 |
| CP-SAT | 1/17/0 | 1.00e+00 |
| HYB (mới) | 0/18/0 | 1.00e+00 |

Theo từng instance (Wilcoxon trên 10 seed, α = 0,05): HYB tốt hơn ILS có ý nghĩa ở **0** instance, kém hơn ở **0**, không khác biệt ở 18.

### Anytime: gap TB (%) theo thời gian (lấy từ trace của lượt 5 s)

| Phương pháp | 0,5 s | 1 s | 2 s | 5 s |
|---|---:|---:|---:|---:|
| Greedy | 0.74 | 0.74 | 0.74 | 0.74 |
| CP-SAT | 2.41 | 0.45 | 0.14 | 0.01 |
| ILS | 0.11 | 0.04 | 0.02 | 0.01 |
| SA | 0.22 | 0.21 | 0.21 | 0.10 |
| CP-LNS | 0.43 | 0.24 | 0.10 | 0.03 |
| MILP | 0.74 | 0.74 | 0.74 | 0.60 |
| HYB (mới) | 0.07 | 0.04 | 0.02 | 0.01 |

Lưu ý: ILS/SA/HYB tự chia thời gian theo ngân sách, nên giá trị ở 0,5–2 s lấy từ lượt 5 s chỉ xấp xỉ một lượt chạy với ngân sách ngắn hơn.

