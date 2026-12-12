# Chủ đề 8: Phân công giáo viên và xếp thời khóa biểu

Bài tập lớn học phần Tối ưu lập kế hoạch: **Class–Course–Teacher Assignment and TimeTabling**. Mỗi cặp lớp–môn cần một khối `d(m)` tiết liên tiếp và một giáo viên đủ chuyên môn trong tuần 60 tiết (5 ngày × 2 buổi × 6 tiết). Lớp và giáo viên không được trùng lịch. Mục tiêu: **tối đa số cặp lớp–môn được xếp trọn**.

Báo cáo đầy đủ (mô hình, 9 phương pháp, mọi bộ benchmark): [bản PDF](report/topic8_timetabling_report.pdf) · [bản Word](report/topic8_timetabling_report.docx). Kết quả bộ thống nhất có thể xem tương tác trong [report/dashboard.html](report/dashboard.html) (mở bằng trình duyệt, không cần mạng).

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

## 2. Phương pháp (9 thuật toán · 4 nhóm tách biệt, cộng HYB v2 làm mốc)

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
| **Nhóm 4 · Trí nhớ/Xung đột, Quần thể & Lai ghép** | `hybrid` | HYB v3: Pha 0 giải đúng `exact_uniform` cho mọi thời lượng đồng nhất `d`, Pha 1 Greedy + đường tăng + ejection, Pha 2 bộ chọn Thompson sampling theo số lần cải thiện / giây giữa hai toán tử Tabu-GLS và ILS (dùng lại đúng mã của hai solver độc lập), chấp nhận theo luật ILS. Không có bảng thưởng hay hằng số điều khiển chỉnh tay |
| (mốc so sánh) | `hybrid_v2` | HYB v2 giữ nguyên để so sánh: kết hợp thích nghi Tabu-GLS Strategic Oscillation & Dirty-ILS/SA với các trần giây tuyệt đối |

Công cụ cận trên & giải đúng đồ thị ([timetable/bounds.py](timetable/bounds.py)): cận sức chứa, cận nới lỏng theo mẫu buổi (`relaxation_bound`, `O(|y|)`) và giải đúng bằng luồng cực đại + tô cạnh König (`exact_uniform`) cho **mọi thời lượng đồng nhất `d`** dưới `session`, `day`, `week`.

Chính sách khối học: `session` (mặc định, khối nằm trọn một buổi), `day`, `week`. Chỉ so điểm giữa các lượt cùng chính sách.

## 3. Định dạng

Input: dòng `T N M`; `N` dòng môn của từng lớp và `T` dòng môn từng giáo viên dạy được, mỗi dòng kết thúc bằng `0`; dòng cuối là `M` thời lượng.

Output: dòng `K`, rồi `K` dòng `lớp môn tiết_bắt_đầu giáo_viên` (đánh số từ 1, tiết 1..60).

## 4. Dữ liệu

| Thư mục | Nội dung |
|---|---|
| `data/suite/` | **Bộ thống nhất (dùng cho kết quả mới nhất)**: 227 instance chia theo loại A_sanity, B_exact, C_structure, D_mixed, E_hard, F_xhstt, bậc 1–4, split tune / test / ood. Xem [docs/benchmark_suite.md](docs/benchmark_suite.md) |
| `data/legacy/set1_synthetic/` | Bộ 1: 60 instance tổng hợp (planted, mixed, scarce, overload) |
| `data/legacy/set2_structured/` | Bộ 2: 64 instance tự xây: edge, unit, fullblock, tight, hdtt, sweep; cỡ tới 100×100×100 |
| `data/legacy/set3_xhstt/` | Bộ 3: 18 instance dẫn xuất từ 5 trường thật trong XHSTT-2014 (Brazil, Phần Lan) |
| `data/legacy/set1_stress/` | T=N=M=100, 10.000 yêu cầu, tối ưu 6.000 |
| `data/external/` | Receipt của hai archive XHSTT; tải lại bằng `python scripts/fetch_external_data.py --dataset all --extract` |

Bộ 2 (phần hdtt) và bộ 3 là **dữ liệu dẫn xuất**: đã bỏ phòng và ràng buộc mềm, đổi tuần học, tăng tải. Không so được với kết quả XHSTT công bố. Nhóm giáo viên trong các biến thể `pool3` là giả định của dự án.

## 5. Kết quả thực nghiệm

**Bộ thống nhất `data/suite` (12/12/2026, mã hiện tại).** 16 102 lượt trong 6 nhóm, 0 lượt không hợp lệ; `scripts/suite/audit.py` đạt 10/10 kiểm tra. Tham số chỉ được chỉnh trên split TUNE bằng luật chọn viết trước; TEST và OOD chỉ dùng một lần trong đợt đo cuối. Chi tiết, kiểm định và hạn chế: [docs/results_suite.md](docs/results_suite.md); bảng đầy đủ: `results/suite/<nhóm>/analysis.md` và `tables/*.csv`; biểu đồ: `results/suite/figures/`.

| Phương pháp | Hạng TB main (199 inst., 5 s) | Gap TB main % | Gap xấu nhất main % | ≤ 1 % khi hết giờ, main % | Gap TB long (26 inst., 30 s) % | Gap TB xlong (20 inst., 120 s) % |
|---|---:|---:|---:|---:|---:|---:|
| HYB v3 (`hybrid`) | **3,16** | **0,72** | **3,89** | **73,4** | 0,62 | 0,41 |
| ILS | 3,25 | 0,77 | 3,89 | 70,2 | **0,61** | **0,36** |
| HYB v2 (`hybrid_v2`) | 3,44 | 0,82 | 4,80 | 68,5 | 0,64 | 0,37 |
| Memetic | 4,38 | 1,03 | 4,16 | 56,2 | 0,83 | 0,39 |
| SA | 4,50 | 1,09 | 5,68 | 56,7 | 0,92 | 0,37 |
| Tabu-GLS | 4,94 | 1,61 | 9,79 | 48,2 | 1,91 | 1,72 |
| CP-LNS | 6,19 | 2,06 | 7,93 | 32,4 | 1,56 | 0,97 |
| CP-SAT | 7,67 | 3,92 | 11,13 | 23,6 | 4,24 | 3,97 |
| MILP | 8,68 | 4,55 | 11,62 | 14,1 | – | 4,94 |
| Greedy | 8,79 | 4,66 | 11,62 | 13,1 | – | – |

Gap tính tới nghiệm tốt nhất biết được; "≤ 1 % khi hết giờ" là tỷ lệ lượt cách nghiệm đó không quá 1 %. HYB v3 và ILS **không khác biệt có ý nghĩa** (Wilcoxon–Holm p = 0,56 ở main); HYB v3 hơn HYB v2 có ý nghĩa ở main (p = 0,016), và phần hơn này nằm ở TEST/OOD chứ không ở TUNE. Thứ hạng giữa tune và test tương quan 0,98 (Spearman). Ngân sách càng dài thì nhóm dẫn đầu càng khó tách: ở 30 s, HYB v3, HYB v2, SA và Memetic đều không khác biệt có ý nghĩa với ILS; ở 120 s, SA, HYB v2, ILS, HYB v3, Memetic và CP-LNS không tách được, còn CP-SAT và MILP vẫn kém xa (p Holm < 0,001). Với policy `day`/`week`, ILS và HYB v3 dẫn đầu cả trên loại D lẫn các loại còn lại; mọi phương pháp chưa tận dụng được ràng buộc nới (gap lớn hơn ở `session`).

**Các bộ benchmark trước (`data/legacy/`, `results/legacy/`).** Ba bộ dưới đây được đo với bản 7 phương pháp (commit `16c2b53`) trên laptop i5-1145G7, Windows 11, một luồng mỗi solver; các lịch được kiểm bằng validator của dự án. Bộ thống nhất ở trên thay thế chúng làm kết quả chính.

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

HYB và ILS **không khác biệt có ý nghĩa thống kê** trên bộ 2 (Wilcoxon–Holm p = 0,11); phần HYB hơn rõ ràng ở 5 s đến từ các trường hợp giải đúng. Chi tiết: [results/legacy/set2/summary.md](results/legacy/set2/summary.md), [results/legacy/set3/summary.md](results/legacy/set3/summary.md), [docs/legacy_benchmarks.md](docs/legacy_benchmarks.md), [docs/legacy_supplemental_results.md](docs/legacy_supplemental_results.md).

## 6. Chạy lại thực nghiệm

```bat
python -m pip install -r requirements-dev.txt
python scripts/fetch_external_data.py --dataset all --extract

:: bộ thống nhất data/suite (khoảng 8,3 giờ với 4 lượt song song)
python scripts/suite/tune.py sens --seeds 2 --jobs 4 --reference ils
python scripts/suite/evaluate.py sanity --jobs 4
python scripts/suite/evaluate.py main --jobs 4
python scripts/suite/evaluate.py long --jobs 4
python scripts/suite/evaluate.py policy --jobs 4
python scripts/suite/evaluate.py policy_all --jobs 4 --seeds 3
python scripts/suite/evaluate.py xlong --jobs 4 --seeds 2
python scripts/suite/analyze.py
python scripts/suite/plot.py
python scripts/suite/audit.py
python scripts/report/build_dashboard.py

:: báo cáo
python scripts/record_tests.py
python scripts/report/build_report.py

:: bộ 1 (ghi vào thư mục mới)
python scripts/legacy/set1_run_experiments.py --output results/reproduced --time-limit 2 --supplemental

:: bộ 2
python scripts/legacy/set2_evaluate.py edge --data data/legacy/set2_structured --results results/reproduced/v2
python scripts/legacy/set2_evaluate.py main --data data/legacy/set2_structured --results results/reproduced/v2
python scripts/legacy/set2_evaluate.py policy --data data/legacy/set2_structured --results results/reproduced/v2
python scripts/legacy/set2_evaluate.py long --data data/legacy/set2_structured --results results/reproduced/v2
python scripts/legacy/set2_analyze.py --results results/reproduced/v2

:: bộ 3
python scripts/legacy/set2_evaluate.py main --data data/legacy/set3_xhstt --results results/reproduced/real
python scripts/legacy/set2_analyze.py --results results/reproduced/real --title "benchmark trường thật"

:: ablation
python scripts/legacy/set2_ablation.py --output results/reproduced/ablation
```

`scripts/legacy/set2_evaluate.py` ghi hash mã nguồn cho từng lượt và hỗ trợ chạy tiếp với cùng mã. Dùng một thư mục đầu ra mới khi thay phiên bản solver. Kết quả phụ thuộc máy vì các lượt dừng theo đồng hồ.

## 7. Kiểm thử

```bat
python scripts/record_tests.py     :: chạy pytest, ghi results/test_receipt.json
python scripts/legacy/set1_verify_artifacts.py --results-root results/reproduced --output results/reproduced/artifact_verification.json
```

Bộ test gồm parser, validator, đối chiếu solver chính xác với vét cạn, kiểm tra cận, quan hệ metamorphic, hồi quy, bộ sinh và bộ chuyển đổi. Test bộ 3 được bỏ qua nếu chưa tải archive XHSTT-2014. Lệnh `scripts/legacy/set1_verify_artifacts.py` kiểm tra kết quả của bộ 1 sau khi chạy `scripts/legacy/set1_run_experiments.py --supplemental`. Biên nhận test của mã hiện tại: [results/test_receipt.json](results/test_receipt.json) (194 test đạt, cùng mã băm với các lượt đo của bộ thống nhất). Hồ sơ kiểm tra của bản 7 phương pháp nằm trong [results/legacy/set1/](results/legacy/set1/).

## 8. Cấu trúc thư mục

```text
timetable/            mô hình, validator, cận trên, bộ sinh, 9 solver + hybrid_v2 (mốc)
benchmarks/           dựng bộ thống nhất data/suite; xhstt.py chuyển đổi dữ liệu XHSTT
scripts/
  suite/              evaluate, analyze, audit, plot, tune: thực nghiệm trên data/suite
  report/             build_report (+ chapters_*), build_dashboard
  legacy/             set1_*, set2_*: công cụ của ba bộ benchmark trước
  fetch_external_data.py, record_tests.py
tests/                kiểm thử (pytest)
data/
  suite/              bộ thống nhất: 227 instance, loại A–F
  legacy/             set1_synthetic, set1_stress, set2_structured, set3_xhstt
  examples/           ví dụ nhỏ của đề
  external/           receipt của archive XHSTT
results/
  suite/              16 102 lượt đo, bảng, biểu đồ, audit
  suite_tune/         nghiên cứu độ nhạy (chỉ split TUNE)
  suite_survey/       khảo sát độ khó khi dựng bộ
  legacy/             set1, set2, set2_ablation, set3
  test_receipt.json   biên nhận test của mã hiện tại
report/               báo cáo PDF/Word, dashboard.html
docs/                 tài liệu thiết kế và kết quả
```

Tài liệu: [kiến trúc](docs/architecture.md), [phương pháp](docs/methodology.md), [bộ benchmark thống nhất](docs/benchmark_suite.md), [kết quả bộ thống nhất](docs/results_suite.md), [rà soát và lộ trình](docs/review.md), [các bộ benchmark trước](docs/legacy_benchmarks.md), [kết quả bổ sung bộ 1](docs/legacy_supplemental_results.md), [dữ liệu ngoài](docs/external_data.md), [tổng quan tài liệu](docs/literature_review.md), [rà soát nguồn](docs/source_review.md), [chuẩn bị bảo vệ](docs/defense_guide.md).

Các tệp kết quả trong `results/legacy/` giữ nguyên nội dung lúc đo, nên đường dẫn ghi bên trong (ví dụ `data/benchmark_v2/...`) là tên thư mục cũ; bảng đối chiếu ở [results/legacy/README.md](results/legacy/README.md).

Tài liệu học phần (PDF đề và bài giảng) không được đưa lên kho mã; checksum của chúng nằm ở `references/course_materials/manifest.json`.

## 9. Nguồn ý tưởng

[OR-Tools](https://developers.google.com/optimization/), [FET](https://lalescu.ro/liviu/fet/doc/en/generation-algorithm-description.html), [GOAL](https://professor.ufop.br/george/timetabling-solver), [ALNS](https://github.com/N-Wouda/ALNS), [XHSTT](https://www.utwente.nl/en/eemcs/dmmp/hstt/), [OR-Library](https://people.brunel.ac.uk/~mastjjb/jeb/orlib/tableinfo.html). Mã solver là hiện thực riêng cho mô hình của đề; dự án không tuyên bố tái tạo các solver trên.
