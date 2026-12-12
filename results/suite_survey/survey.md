# Khảo sát benchmark: bộ cũ và bộ mới

## 1. Thành phần và dải đặc trưng

| Bộ | n | Họ lớn nhất | Biết tối ưu | Tải lớp ρ | Tải GV τ | GV/môn | Độ dài TB | CV tải lớp | L |
|---|---|---|---|---|---|---|---|---|---|
| v1 (data/generated) | 60 | planted 25 % | 25 % | 0.32 – 1.71 | 0.74 – 4.19 | 1.56 – 3.07 | 2.60 – 4.14 | 0.06 – 0.39 | 47 – 1194 |
| v2 (data/benchmark_v2) | 55 | sweep 64 % | 29 % | 0.67 – 1.32 | 0.80 – 5.96 | 1.00 – 20.00 | 1.00 – 6.00 | 0.00 – 0.11 | 118 – 7944 |
| real (data/benchmark_real) | 18 | real_native 28 % | 0 % | 0.36 – 1.00 | 0.18 – 0.55 | 1.00 – 3.00 | 1.09 – 3.45 | 0.00 – 0.10 | 63 – 328 |
| mới: A_sanity | 10 | A_sanity 100 % | 100 % | 0.02 – 1.67 | 0.02 – 1.67 | 1.00 – 1.00 | 1.00 – 61.00 | 0.00 – 1.41 | 1 – 10000 |
| mới: B_exact | 40 | B_exact 100 % | 100 % | 0.67 – 1.19 | 0.80 – 1.49 | 1.81 – 16.00 | 1.00 – 6.00 | 0.00 – 0.17 | 147 – 4294 |
| mới: C_structure | 51 | C_structure 100 % | 0 % | 0.81 – 1.62 | 0.90 – 2.52 | 1.00 – 4.48 | 1.54 – 4.44 | 0.08 – 0.29 | 170 – 1080 |
| mới: D_mixed | 64 | D_mixed 100 % | 19 % | 0.80 – 1.62 | 0.89 – 2.69 | 1.00 – 4.66 | 1.51 – 4.46 | 0.08 – 0.29 | 173 – 2401 |
| mới: E_hard | 12 | E_hard 100 % | 33 % | 1.00 – 1.62 | 1.00 – 2.53 | 1.00 – 20.00 | 1.48 – 4.33 | 0.00 – 0.29 | 1000 – 3900 |
| mới: F_xhstt | 50 | F_xhstt 100 % | 94 % | 0.07 – 1.17 | 0.07 – 1.00 | 1.00 – 3.00 | 1.00 – 4.44 | 0.00 – 0.84 | 16 – 476 |

Instance cũ thiếu tải so với danh nghĩa (> 7 %): 2 (unit_medium_r100_s0, sweep_short_medium_r120_s0).

## 2. Độ phủ không gian đặc trưng (số ô lưới có ít nhất một instance)

| Lưới | Bộ cũ | Bộ mới |
|---|---|---|
| ρ (bước 0,2) × τ (bước 0,25) | 31 | 33 |
| GV/môn (bước 1) × độ dài TB (bước 1) | 16 | 20 |

## 3. Cân bằng bộ D_mixed (mọi cặp yếu tố)

| Cặp yếu tố | Số tổ hợp mức | Ít nhất | Nhiều nhất |
|---|---|---|---|
| size × rho | 16 | 4 | 4 |
| size × tau | 16 | 4 | 4 |
| size × eligibility | 16 | 4 | 4 |
| size × durations | 16 | 4 | 4 |
| size × spread | 8 | 8 | 8 |
| rho × tau | 16 | 4 | 4 |
| rho × eligibility | 16 | 4 | 4 |
| rho × durations | 16 | 4 | 4 |
| rho × spread | 8 | 8 | 8 |
| tau × eligibility | 16 | 4 | 4 |
| tau × durations | 16 | 4 | 4 |
| tau × spread | 8 | 8 | 8 |
| eligibility × durations | 16 | 4 | 4 |
| eligibility × spread | 8 | 8 | 8 |
| durations × spread | 8 | 8 | 8 |

## 4. Bộ mới: số instance theo bậc và tách tập

| Bộ | n | Bậc 1/2/3/4 | Tách tập | Biết tối ưu |
|---|---|---|---|---|
| A_sanity | 10 | 10 / 0 / 0 / 0 | sanity 10 | 100 % |
| B_exact | 40 | 8 / 8 / 12 / 12 | test 22, tune 18 | 100 % |
| C_structure | 51 | 15 / 6 / 15 / 15 | test 34, tune 17 | 0 % |
| D_mixed | 64 | 16 / 16 / 16 / 16 | test 32, tune 32 | 19 % |
| E_hard | 12 | 0 / 0 / 0 / 12 | test 12 | 33 % |
| F_xhstt | 50 | 12 / 22 / 16 / 0 | ood 50 | 94 % |

## 5. Kiểm tra bậc khó bằng baseline trung lập (Greedy, 5 s)

Gap Greedy = (tham chiếu − K_greedy) / tham chiếu; tham chiếu = tối ưu nếu biết, nếu không thì cận trên. Trung bình theo bậc.

| Bộ | Bậc 1 | Bậc 2 | Bậc 3 | Bậc 4 |
|---|---|---|---|---|
| B_exact | 2.76 | 1.33 | 4.74 | 7.77 |
| C_structure | 5.31 | 7.92 | 6.50 | 7.89 |
| D_mixed | 4.13 | 7.11 | 7.68 | 8.09 |
| E_hard | – | – | – | 10.98 |
| F_xhstt | 1.28 | 1.82 | 1.88 | – |

Bộ C theo từng thang (gap Greedy TB, %, theo thứ tự giá trị của thang):

| Thang | Giá trị: gap |
|---|---|
| size | S: 5.77 · M: 8.20 · L: 8.74 · XL: 6.80 |
| rho | 0.8: 5.39 · 1.0: 8.20 · 1.3: 4.86 · 1.6: 4.69 |
| tau | 0.9: 6.53 · 1.0: 8.20 · 1.5: 7.91 · 2.5: 10.05 |
| eligibility | flex: 4.38 · normal: 8.20 · scarce: 4.27 · single: 6.78 |
| durations | short: 4.47 · mixed: 8.20 · long: 6.72 · bimodal: 11.11 |
| spread | uniform: 8.20 · hetero: 7.64 |
