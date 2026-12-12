# Kết quả thực nghiệm bổ sung

Tài liệu này được tạo từ CSV và JSON của các lượt chạy **đã hoàn tất và vượt validator**. Không nội suy điểm cho lượt thiếu và không dùng số liệu minh họa.

## 1. Phạm vi và cấu hình

Cùng phiên bản mã `05424da9fbb20c911d3d899fa58eba18f08a3a59902d65e258ec1d64464e0041`, policy `session`, ngân sách **2 giây/lượt**, một worker, chạy tuần tự trên CPU; không dùng GPU. Python 3.13.1, OR-Tools 9.15.6755; CPU: unknown.

| Nhóm | Lượt chạy | Vai trò |
|---|---:|---|
| Main | 360 | 60 instance × 6 phương pháp, solver seed 0 |
| Repeats | 72 | Mixed/scarce, mỗi size lấy generator seed 0; ILS/SA/LNS với solver seed 1–4 |
| Cold start | 24 | CP-SAT/MILP trên 12 instance, không greedy hint |
| Stress | 6 | Sáu phương pháp trên instance 10.000 yêu cầu có optimum 6.000 |

Thời gian trong các bảng là `measured_wall_time`, bao gồm khởi tạo và dựng mô hình. Ngân sách là giới hạn mềm: overhead và kiểm tra deadline định kỳ có thể làm thời gian thực vượt mức yêu cầu. Trường `model_build_time` trong receipt là toàn bộ thời gian trước lần gọi native solver, bao gồm cả seed/setup; không cộng nó với `seed_wall_time` như hai giai đoạn tách biệt.

## 2. Độ biến thiên theo năm seed

Ghép solver seed 0 từ main với seed 1–4 từ repeats, thành **5 lần cho mỗi cặp instance–phương pháp**. SD là độ lệch chuẩn mẫu (`ddof=1`). Các con số K đều đếm lớp–môn, không đếm tiết.

| Instance | Phương pháp | n | K trung bình | SD | K min–max | Thời gian TB (s) |
|---|---|---:|---:|---:|---:|---:|
| mixed_large_s000 | ILS | 5 | 355.20 | 0.45 | 355–356 | 2.001 |
| mixed_large_s000 | CP-LNS | 5 | 344.80 | 1.92 | 342–347 | 2.004 |
| mixed_large_s000 | SA | 5 | 353.60 | 1.52 | 351–355 | 2.001 |
| mixed_medium_s000 | ILS | 5 | 143.40 | 0.55 | 143–144 | 2.000 |
| mixed_medium_s000 | CP-LNS | 5 | 142.40 | 0.89 | 141–143 | 2.003 |
| mixed_medium_s000 | SA | 5 | 144.00 | 0.00 | 144–144 | 2.000 |
| mixed_small_s000 | ILS | 5 | 54.00 | 0.00 | 54–54 | 2.000 |
| mixed_small_s000 | CP-LNS | 5 | 54.00 | 0.00 | 54–54 | 2.001 |
| mixed_small_s000 | SA | 5 | 54.00 | 0.00 | 54–54 | 2.000 |
| scarce_large_s000 | ILS | 5 | 278.40 | 0.55 | 278–279 | 2.000 |
| scarce_large_s000 | CP-LNS | 5 | 275.80 | 0.45 | 275–276 | 1.999 |
| scarce_large_s000 | SA | 5 | 278.80 | 0.84 | 278–280 | 2.000 |
| scarce_medium_s000 | ILS | 5 | 114.00 | 0.00 | 114–114 | 2.000 |
| scarce_medium_s000 | CP-LNS | 5 | 113.40 | 0.55 | 113–114 | 2.002 |
| scarce_medium_s000 | SA | 5 | 114.00 | 0.00 | 114–114 | 2.000 |
| scarce_small_s000 | ILS | 5 | 49.00 | 0.00 | 49–49 | 2.000 |
| scarce_small_s000 | CP-LNS | 5 | 49.00 | 0.00 | 49–49 | 2.001 |
| scarce_small_s000 | SA | 5 | 49.00 | 0.00 | 49–49 | 2.000 |

Sáu instance được chọn cho phần lặp không đại diện cho mọi dữ liệu của bài toán. Năm seed là một phép kiểm độ ổn định ban đầu; báo cáo không gán ý nghĩa thống kê hay khẳng định thứ hạng phổ quát. Cùng seed nhưng khác lịch CPU vẫn có thể chạy được số vòng khác nhau trong ngân sách wall time.

## 3. Ablation greedy hint của CP-SAT/MILP

Ghép đúng instance và phương pháp giữa warm main và cold start. Warm chạy trọn thứ tự greedy đầu tiên, các thứ tự sau trong `min(1 giây, 20% ngân sách tổng)`, để tạo greedy hint; cả warm và cold vẫn có cùng ngân sách tổng 2 giây. Đặt **ΔK = K_warm − K_cold**; số dương nghĩa warm tìm được nhiều yêu cầu hơn trong lần đo này.

| Phương pháp | Số cặp | ΔK trung bình | Warm hơn / bằng / thấp | Thời gian warm TB (s) | Cold TB (s) |
|---|---:|---:|---:|---:|---:|
| CP-SAT | 12 | 130.42 | 10 / 2 / 0 | 1.557 | 1.758 |
| MILP | 12 | 72.25 | 8 / 3 / 1 | 1.750 | 1.688 |

Đây là 24 so sánh ghép cặp với solver seed 0, không phải thử nghiệm nhiều seed cho mỗi cấu hình exact. Trạng thái và cận của từng cặp được giữ trong JSON; `UNKNOWN`/`NOT_SOLVED` có thể trả incumbent hợp lệ nhưng không được gọi là một chứng minh tối ưu. Nếu warm chạm cận bằng seed, chứng nhận đến từ cận toàn cục, không chứng minh native solver đã chạy nhanh hơn.

## 4. Stress ở giới hạn T=N=M=100

`max_size_sparse` có 10.000 yêu cầu, mỗi yêu cầu dài một tiết và mỗi môn có một giáo viên duy nhất. Optimum **6.000** có chứng nhận: 100 lớp × 60 tiết là cận trên và lịch cyclic đạt đúng cận. Đây là một instance tổng hợp có cấu trúc; không đại diện cho mọi instance cực đại.

| Phương pháp | K / 6.000 | K/optimum (%) | Trạng thái | Thời gian thực (s) |
|---|---:|---:|---|---:|
| Greedy | 5412 / 6.000 | 90.20 | `FEASIBLE` | 0.578 |
| CP-SAT | 5412 / 6.000 | 90.20 | `UNKNOWN` | 2.064 |
| ILS | 5839 / 6.000 | 97.32 | `FEASIBLE` | 2.004 |
| SA | 5769 / 6.000 | 96.15 | `FEASIBLE` | 2.003 |
| CP-LNS | 5412 / 6.000 | 90.20 | `FEASIBLE` | 2.024 |
| MILP | 5412 / 6.000 | 90.20 | `SKIPPED_MODEL_LIMIT` | 0.422 |

**Các lượt bị guard:**

- MILP: `SKIPPED_MODEL_LIMIT`. Số biến dự kiến 600,000, vượt ngưỡng 250,000. K=5412 là lịch khởi tạo còn giữ lại; không phải kết quả của lượt tìm kiếm đã hoàn tất.

Lịch hợp lệ và trạng thái giải là hai thông tin khác nhau. Timeout, bỏ qua mô hình và thiếu chứng nhận tối ưu được giữ nguyên trong bảng; không loại các lượt đó để làm đẹp tỷ lệ kết quả.

## 5. Dữ liệu truy vết

[supplemental_summary.json](../results/legacy/set1/supplemental_summary.json) chứa từng seed, toàn bộ 24 cặp warm/cold, trạng thái stress, thời gian thực, SHA-256 của CSV/environment và thông tin môi trường. Các nguồn gốc là `main/`, `repeats/`, `cold_start/`, `stress/` dưới thư mục kết quả đã truyền vào script. Các số liệu ở đây chỉ áp dụng cho phiên bản mã, dữ liệu và ngân sách ghi trong receipt.
