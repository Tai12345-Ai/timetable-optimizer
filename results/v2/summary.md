# Kết quả benchmark v2

- Tổng số lượt chạy: **3110**; lượt không hợp lệ hoặc lỗi: **0**.

## 1. Edge cases (đúng/sai)

189 lượt (9 bộ × 3 policy × 7 phương pháp, 1 s). Đạt đúng giá trị tham chiếu: 189/189; vượt tối ưu (lỗi nghiêm trọng): 0.


## 2. Main (policy session, 5 s/lượt, 1 luồng/solver)

55 instance; seeds: ILS/SA/CP-LNS/HYB 10, CP-SAT 3, Greedy/MILP 1. Gap = (tham chiếu − K)/tham chiếu, tham chiếu = tối ưu đã chứng minh nếu có, nếu không = cận trên đã chứng minh (nên gap là cận trên của gap thật).

| Phương pháp | Gap TB (%) | Gap TB bộ biết tối ưu (%) | Gap TB bộ chưa biết (%) | Số bộ đạt tối ưu/cận (theo trung bình seed) | Thời gian TB (s) |
|---|---:|---:|---:|---:|---:|
| Greedy | 4.853 | 3.289 | 5.494 | 1/55 | 0.84 |
| CP-SAT | 4.583 | 3.384 | 5.076 | 1/55 | 5.00 |
| ILS | 1.230 | 1.136 | 1.268 | 4/55 | 4.51 |
| SA | 1.776 | 1.547 | 1.869 | 5/55 | 4.72 |
| CP-LNS | 3.653 | 3.072 | 3.892 | 1/55 | 4.92 |
| MILP | 5.034 | 4.002 | 5.457 | 1/55 | 5.02 |
| HYB (mới) | 1.039 | 0.586 | 1.225 | 11/55 | 3.85 |

### Gap trung bình theo họ dữ liệu (%)

| Họ | n | Greedy | CP-SAT | ILS | SA | CP-LNS | MILP | HYB (mới) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| fullblock | 3 | 1.83 | 1.83 | 0.45 | 0.33 | 1.36 | 1.83 | 0.00 |
| hdtt_block2 | 4 | 6.16 | 2.36 | 0.65 | 2.38 | 1.98 | 5.74 | 0.50 |
| hdtt_unit2 | 3 | 2.87 | 1.76 | 0.00 | 0.00 | 0.42 | 2.87 | 0.00 |
| sweep | 35 | 5.42 | 5.39 | 1.34 | 1.81 | 4.11 | 5.42 | 1.31 |
| tight | 6 | 4.02 | 4.22 | 1.46 | 2.97 | 3.76 | 4.87 | 1.56 |
| unit | 4 | 3.61 | 4.52 | 2.02 | 1.48 | 5.31 | 5.17 | 0.00 |

### Họ sweep: gap TB (%) của ILS / SA / HYB theo cấu trúc

| Cấu trúc | ILS | SA | HYB | Greedy | CP-SAT |
|---|---:|---:|---:|---:|---:|
| long | 1.26 | 1.55 | 1.15 | 5.28 | 5.27 |
| mixed | 1.16 | 1.71 | 1.12 | 5.34 | 5.29 |
| scarce | 0.60 | 0.91 | 0.68 | 3.34 | 3.21 |
| short | 2.05 | 2.60 | 2.02 | 5.25 | 5.29 |
| teacherbound | 1.63 | 2.28 | 1.57 | 7.88 | 7.88 |

| Hệ số tải ρ | ILS | SA | HYB | Greedy | CP-SAT |
|---|---:|---:|---:|---:|---:|
| 0.8 | 0.77 | 1.06 | 0.73 | 4.52 | 4.52 |
| 1.0 | 1.43 | 2.07 | 1.44 | 5.45 | 5.40 |
| 1.2 | 1.77 | 2.17 | 1.69 | 6.27 | 6.24 |

### Kiểm định thống kê (trên gap trung bình mỗi instance)

Friedman: χ² = 256.5, df = 6, p = 1.68e-52 (n = 55 instance).

| Phương pháp | Hạng TB (thấp = tốt) |
|---|---:|
| HYB (mới) | 1.58 |
| ILS | 1.79 |
| SA | 2.99 |
| CP-LNS | 4.20 |
| CP-SAT | 5.57 |
| Greedy | 5.79 |
| MILP | 6.07 |

Wilcoxon signed-rank cặp đôi so với phương pháp hạng tốt nhất (**HYB (mới)**), hiệu chỉnh Holm:

| So với | HYB (mới) thắng/hòa/thua | p (Holm) |
|---|---|---:|
| Greedy | 54/1/0 | 9.75e-10 |
| CP-LNS | 54/1/0 | 9.75e-10 |
| MILP | 54/1/0 | 9.75e-10 |
| CP-SAT | 53/1/1 | 9.75e-10 |
| SA | 47/5/3 | 4.46e-09 |
| ILS | 29/5/21 | 1.08e-01 |

Theo từng instance (Wilcoxon trên 10 seed, α = 0,05): HYB tốt hơn ILS có ý nghĩa ở **5** instance, kém hơn ở **0**, không khác biệt ở 50.

### Anytime: gap TB (%) theo thời gian (lấy từ trace của lượt 5 s)

| Phương pháp | 0,5 s | 1 s | 2 s | 5 s |
|---|---:|---:|---:|---:|
| Greedy | 9.54 | 7.13 | 6.05 | 4.85 |
| CP-SAT | 41.28 | 23.23 | 6.51 | 4.58 |
| ILS | 7.34 | 4.73 | 2.93 | 1.23 |
| SA | 7.20 | 4.90 | 3.31 | 1.78 |
| CP-LNS | 40.01 | 8.54 | 6.16 | 3.97 |
| MILP | 39.61 | 25.66 | 6.82 | 5.03 |
| HYB (mới) | 6.51 | 4.42 | 2.53 | 1.04 |

Lưu ý: ILS/SA/HYB tự chia thời gian theo ngân sách, nên giá trị ở 0,5–2 s lấy từ lượt 5 s chỉ xấp xỉ một lượt chạy với ngân sách ngắn hơn.

## 3. Long (30 s, 10 seed) trên các instance khó nhất

| Instance | Tham chiếu | ILS TB (min–max) | SA TB | HYB TB (min–max) | p Wilcoxon HYB vs ILS |
|---|---:|---:|---:|---:|---:|
| sweep_short_large_r100_s0 | 2070 | 2024.1 (2019–2027) | 2028.0 | 2033.4 (2026–2039) | 0.004 |
| sweep_short_large_r120_s0 | 2238 | 2143.6 (2140–2147) | 2143.3 | 2151.3 (2148–2155) | 0.002 |
| sweep_teacherbound_large_r080_s0 | 397 | 393.5 (391–395) | 390.7 | 394.6 (394–395) | 0.031 |
| sweep_teacherbound_large_r120_s0 | 384 | 379.5 (378–381) | 377.4 | 381.0 (380–382) | 0.008 |
| sweep_teacherbound_xl_r100_s0 | 829 | 816.7 (814–819) | 815.6 | 818.1 (815–820) | 0.125 |
| tight_n100_g20_x0_s0 | 3500 | 3471.0 (3468–3475) | 3415.3 | 3473.6 (3472–3477) | 0.021 |
| tight_n30_g5_x0_s0 | 870 | 861.9 (855–866) | 845.7 | 860.2 (858–863) | 0.184 |
| unit_xl_r100_s0 | 5448 | 5354.1 (5342–5364) | 5345.2 | 5448.0 (5448–5448) | 0.002 |
| unit_xl_r130_s0 | 5662 | 5658.7 (5655–5661) | 5656.1 | 5662.0 (5662–5662) | 0.002 |

## 4. Policy day / week (5 s)

| Policy | Phương pháp | K TB tổng | Gap TB (%) |
|---|---|---:|---:|
| day | Greedy | 4026.0 | 10.58 |
| day | CP-SAT | 4032.0 | 10.31 |
| day | ILS | 4154.0 | 6.95 |
| day | SA | 4146.3 | 7.35 |
| day | HYB (mới) | 4159.3 | 6.86 |
| week | Greedy | 4066.0 | 9.23 |
| week | CP-SAT | 4070.0 | 9.03 |
| week | ILS | 4162.7 | 6.60 |
| week | SA | 4149.7 | 7.23 |
| week | HYB (mới) | 4167.7 | 6.52 |

Với policy day/week, tham chiếu của instance lớn chỉ là cận sức chứa (lỏng), nên gap ở đây là cận trên thô.

