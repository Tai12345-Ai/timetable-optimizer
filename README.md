# Chủ đề 8: Phân công giáo viên và xếp thời khóa biểu

Bài tập lớn học phần Tối ưu lập kế hoạch: **Class–Course–Teacher Assignment and TimeTabling**. Mỗi cặp lớp–môn cần một khối `d(m)` tiết liên tiếp và một giáo viên đủ chuyên môn trong tuần 60 tiết (5 ngày × 2 buổi × 6 tiết). Lớp và giáo viên không được trùng lịch. Mục tiêu: **tối đa số cặp lớp–môn được xếp trọn**.

Báo cáo của bản 7 phương pháp (`16c2b53`) ghi lại mô hình và thực nghiệm đã công bố. [Bản Word](report/bao_cao_chu_de_8.docx) · [Bản PDF](report/bao_cao_chu_de_8.pdf).

## 1. Chạy nhanh

Cần Python 3.12 trở lên.

```bat
python -m venv .venv
.venv\Scripts\activate.bat
python -m pip install -r requirements-demo.txt
python -m timetable solve data/examples/sample.txt --method ils --time-limit 5 --output outputs/sample.solution.txt --json outputs/sample.json
python -m timetable validate data/examples/sample.txt outputs/sample.solution.txt
python -m streamlit run app.py
```

Linux/macOS: thay dòng kích hoạt bằng `source .venv/bin/activate`. Trên Windows có thể chạy `run_demo.bat`.

## 2. Phương pháp (9 thuật toán · 4 nhóm tách biệt)

| Nhóm | `--method` | Ý tưởng |
|---|---|---|
| **Nhóm 1 · Chính xác IP & Đồ thị** | `mip` | 0–1 ILP phân rã biến chính xác `u[c,m,s]` / `v[t,m,s]` theo môn–tiết (SCIP/CBC), giảm tới 14× số biến so với `x[r,t,s]`, kèm cắt theo buổi/ngày |
| **Nhóm 2 · CP & Matheuristic** | `cp_sat` | Optional interval + `NoOverlap` + cắt đóng gói theo buổi/ngày (OR-Tools CP-SAT), nối trace khởi tạo Greedy |
| **Nhóm 2 · CP & Matheuristic** | `lns` | Adaptive Conflict-Cluster CP-LNS / Fix-and-Optimize: mảng owner `O(d)`, VNS mở rộng vùng tăng dần, bộ nhớ đệm vùng UNSAT |
| **Nhóm 3 · Heuristic & Quỹ đạo khả thi** | `greedy` | Danh mục 5 thứ tự xây dựng (`scarcity`, `shortest`, `demand`, `longest`, `mrv`) + helper `_dirty_pool` và đường tăng đổi giáo viên `_augment_teacher_insert` |
| **Nhóm 3 · Heuristic & Quỹ đạo khả thi** | `ils` | Dirty-pool ILS: sửa tập tài nguyên bẩn trước, đường tăng đổi giáo viên rồi chuỗi đẩy (ejection chain), restart sạch |
| **Nhóm 3 · Heuristic & Quỹ đạo khả thi** | `sa` | Simulated Annealing trên lịch khả thi với sửa cục bộ `_dirty_pool` có giới hạn thời gian từng bước |
| **Nhóm 4 · Trí nhớ/Xung đột, Quần thể & Lai ghép** | `tabu_gls` | Guided Tabu Search với Strategic Oscillation: ép chèn `K+1`, tìm kiếm Tabu + phạt tiện ích GLS (`u = clash/(1+pen)`) + đánh đổi rút ngắn thời lượng |
| **Nhóm 4 · Trí nhớ/Xung đột, Quần thể & Lai ghép** | `memetic` | Thuật toán Memetic: quần thể tinh hoa đa dạng, 3 phép lai bảo toàn cấu trúc (Class-Block, Session-Block, Backbone-Union), Path Relinking và thay thế giữ đa dạng |
| **Nhóm 4 · Trí nhớ/Xung đột, Quần thể & Lai ghép** | `hybrid` | HYB v2: Pha 0 giải đúng `exact_uniform` cho mọi thời lượng đồng nhất `d`, Pha 1 Greedy + đường tăng + ejection, Pha 2 kết hợp thích nghi Tabu-GLS Strategic Oscillation & Dirty-ILS/SA |

Công cụ cận trên & giải đúng đồ thị ([timetable/bounds.py](timetable/bounds.py)): cận sức chứa, cận nới lỏng theo mẫu buổi (`relaxation_bound`, `O(|y|)`) và giải đúng bằng luồng cực đại + tô cạnh König (`exact_uniform`) cho **mọi thời lượng đồng nhất `d`** dưới `session`, `day`, `week`.

Chính sách khối học: `session` (mặc định, khối nằm trọn một buổi), `day`, `week`. Chỉ so điểm giữa các lượt cùng chính sách.

## 3. Định dạng

Input: dòng `T N M`; `N` dòng môn của từng lớp và `T` dòng môn từng giáo viên dạy được, mỗi dòng kết thúc bằng `0`; dòng cuối là `M` thời lượng.

Output: dòng `K`, rồi `K` dòng `lớp môn tiết_bắt_đầu giáo_viên` (đánh số từ 1, tiết 1..60).

## 4. Dữ liệu

| Thư mục | Nội dung |
|---|---|
| `data/generated/` | Bộ 1: 60 instance tổng hợp (planted, mixed, scarce, overload) |
| `data/benchmark_v2/` | Bộ 2: 64 instance tự xây: edge, unit, fullblock, tight, hdtt, sweep; cỡ tới 100×100×100 |
| `data/benchmark_real/` | Bộ 3: 18 instance dẫn xuất từ 5 trường thật trong XHSTT-2014 (Brazil, Phần Lan) |
| `data/stress/` | T=N=M=100, 10.000 yêu cầu, tối ưu 6.000 |
| `data/external/` | Receipt của hai archive XHSTT; tải lại bằng `python scripts/fetch_external_data.py --dataset all --extract` |

Bộ 2 (phần hdtt) và bộ 3 là **dữ liệu dẫn xuất**: đã bỏ phòng và ràng buộc mềm, đổi tuần học, tăng tải. Không so được với kết quả XHSTT công bố. Nhóm giáo viên trong các biến thể `pool3` là giả định của dự án.

## 5. Kết quả thực nghiệm

**Bản 9 phương pháp.** Đợt đo sơ bộ gồm 150 lượt trên 6 instance ở ngân sách danh nghĩa 5 giây và policy `session`. Log chỉ lưu số đo và trạng thái kiểm tra tại lúc chạy. Muốn kiểm lịch độc lập và xác định chính xác phiên bản solver cần chạy lại với log đầy đủ. [Tóm tắt đợt đo](results/v2_9methods_6hard/summary.md) · [Kết quả theo instance](results/v2_9methods_6hard/main_by_instance.csv).

**Bản 7 phương pháp (`16c2b53`).** Các bảng dưới đây dùng kết quả lịch sử đo trên laptop i5-1145G7, Windows 11, một luồng mỗi solver. Các lịch được kiểm bằng validator của dự án.

**Bộ 1** (360 lượt, 2 s): tỷ lệ lớp–môn xếp được trung bình: ILS 69,06 %, SA 68,96 %, CP-LNS 68,16 %, CP-SAT 67,88 %, MILP 67,47 %, Greedy 67,42 %.

**Bộ 2** (55 instance, 5 s) và **bộ 3** (18 instance, 5 s): gap trung bình tới tối ưu hoặc cận trên đã chứng minh.

| Phương pháp | Gap bộ 2 (%) | Hạng bộ 2 | Gap bộ 3 (%) | Hạng bộ 3 |
|---|---:|---:|---:|---:|
| HYB | 1,04 | 1,58 | 0,006 | 3,25 |
| ILS | 1,23 | 1,79 | 0,006 | 3,25 |
| SA | 1,78 | 2,99 | 0,097 | 4,06 |
| CP-LNS | 3,65 | 4,20 | 0,033 | 3,75 |
| CP-SAT | 4,58 | 5,57 | 0,006 | 3,33 |
| Greedy | 4,85 | 5,79 | 0,735 | 5,33 |
| MILP | 5,03 | 6,07 | 0,604 | 5,03 |

HYB và ILS **không khác biệt có ý nghĩa thống kê** trên bộ 2 (Wilcoxon–Holm p = 0,11); phần HYB hơn rõ ràng ở 5 s đến từ các trường hợp giải đúng. Chi tiết: [results/v2/summary.md](results/v2/summary.md), [results/real/summary.md](results/real/summary.md), [docs/benchmark_v2.md](docs/benchmark_v2.md), [docs/supplemental_results.md](docs/supplemental_results.md).

## 6. Chạy lại thực nghiệm

```bat
python -m pip install -r requirements-dev.txt
python scripts/fetch_external_data.py --dataset all --extract

:: bộ 1 (ghi vào thư mục mới)
python scripts/run_experiments.py --output results/reproduced --time-limit 2 --supplemental

:: bộ 2
python scripts/eval_v2.py edge --data data/benchmark_v2 --results results/reproduced/v2
python scripts/eval_v2.py main --data data/benchmark_v2 --results results/reproduced/v2
python scripts/eval_v2.py policy --data data/benchmark_v2 --results results/reproduced/v2
python scripts/eval_v2.py long --data data/benchmark_v2 --results results/reproduced/v2
python scripts/analyze_v2.py --results results/reproduced/v2

:: bộ 3
python scripts/eval_v2.py main --data data/benchmark_real --results results/reproduced/real
python scripts/analyze_v2.py --results results/reproduced/real --title "benchmark trường thật"

:: ablation
python scripts/ablation_hyb.py --output results/reproduced/ablation
```

`eval_v2.py` ghi hash mã nguồn cho từng lượt và hỗ trợ chạy tiếp với cùng mã. Dùng một thư mục đầu ra mới khi thay phiên bản solver. Kết quả phụ thuộc máy vì các lượt dừng theo đồng hồ.

## 7. Kiểm thử

```bat
python -m pytest -q
python scripts/verify_artifacts.py --results-root results/reproduced --output results/reproduced/artifact_verification.json
```

Bộ test gồm parser, validator, đối chiếu solver chính xác với vét cạn, kiểm tra cận, quan hệ metamorphic, hồi quy, bộ sinh và bộ chuyển đổi. Test bộ 3 được bỏ qua nếu chưa tải archive XHSTT-2014. Lệnh `verify_artifacts.py` kiểm tra kết quả của bộ 1 sau khi chạy `run_experiments.py --supplemental`. Hồ sơ kiểm tra của bản 7 phương pháp nằm trong [results/verification.json](results/verification.json) và [results/artifact_verification.json](results/artifact_verification.json).

## 8. Cấu trúc thư mục

| Đường dẫn | Vai trò |
|---|---|
| `timetable/` | Mô hình, validator, cận & giải đúng đồ thị, bộ sinh, 9 solver (4 nhóm) |
| `scripts/` | Sinh dữ liệu, chạy đo, phân tích, tạo báo cáo |
| `tests/` | Kiểm thử |
| `data/`, `results/` | Dữ liệu và số đo từng lượt |
| `report/` | Báo cáo Word/PDF |
| `docs/` | [Kiến trúc](docs/architecture.md), [phương pháp](docs/methodology.md), [benchmark v2](docs/benchmark_v2.md), [tổng quan tài liệu](docs/literature_review.md), [rà soát nguồn](docs/source_review.md), [chuẩn bị bảo vệ](docs/defense_guide.md) |

Tài liệu học phần (PDF đề và bài giảng) không được đưa lên kho mã; checksum của chúng nằm ở `references/course_materials/manifest.json`.

## 9. Nguồn ý tưởng

[OR-Tools](https://developers.google.com/optimization/), [FET](https://lalescu.ro/liviu/fet/doc/en/generation-algorithm-description.html), [GOAL](https://professor.ufop.br/george/timetabling-solver), [ALNS](https://github.com/N-Wouda/ALNS), [XHSTT](https://www.utwente.nl/en/eemcs/dmmp/hstt/), [OR-Library](https://people.brunel.ac.uk/~mastjjb/jeb/orlib/tableinfo.html). Mã solver là hiện thực riêng cho mô hình của đề; dự án không tuyên bố tái tạo các solver trên.
