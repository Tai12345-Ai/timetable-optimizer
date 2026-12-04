# Chủ đề 8: Phân công giáo viên và xếp thời khóa biểu

Bài tập lớn học phần Tối ưu lập kế hoạch: **Class–Course–Teacher Assignment and TimeTabling**. Mỗi cặp lớp–môn cần một khối `d(m)` tiết liên tiếp và một giáo viên đủ chuyên môn trong tuần 60 tiết (5 ngày × 2 buổi × 6 tiết). Lớp và giáo viên không được trùng lịch. Mục tiêu: **tối đa số cặp lớp–môn được xếp trọn**.

Báo cáo đầy đủ (mô hình, thuật toán, thực nghiệm): [report/bao_cao_chu_de_8.docx](report/bao_cao_chu_de_8.docx) và [bản PDF](report/bao_cao_chu_de_8.pdf).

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

## 2. Phương pháp

| `--method` | Ý tưởng |
|---|---|
| `greedy` | Danh mục 5 thứ tự xây dựng, giữ lịch tốt nhất |
| `cp_sat` | Interval tùy chọn + `NoOverlap` (OR-Tools CP-SAT) |
| `mip` | Biến nhị phân theo yêu cầu–giáo viên–tiết bắt đầu (SCIP) |
| `ils` | Iterated Local Search với chuỗi đẩy (ejection chain) |
| `sa` | Simulated Annealing trên lịch khả thi |
| `lns` | Phá một vùng lịch rồi xếp lại bằng CP-SAT, chọn toán tử thích nghi (CP-LNS) |
| `hybrid` | HYB: giải đúng khi thời lượng đồng nhất (max flow + tô cạnh König), còn lại là ILS với chấp nhận kiểu SA |

Công cụ cận trên ([timetable/bounds.py](timetable/bounds.py)): cận sức chứa và cận nới lỏng theo mẫu buổi.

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

## 5. Kết quả chính

Máy đo: laptop i5-1145G7, Windows 11, mỗi solver 1 luồng. Mọi lời giải được ghi điểm đều qua validator độc lập.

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
python scripts/build_benchmark_v2.py --bound-time 10 --workers 8
python scripts/eval_v2.py edge
python scripts/eval_v2.py main
python scripts/eval_v2.py policy
python scripts/eval_v2.py long
python scripts/analyze_v2.py

:: bộ 3
python scripts/build_benchmark_real.py
python scripts/eval_v2.py main --data data/benchmark_real --results results/real
python scripts/analyze_v2.py --results results/real --title "benchmark trường thật"

:: ablation và báo cáo
python scripts/ablation_hyb.py
python scripts/build_report.py
```

`eval_v2.py` ghi mã băm mã nguồn vào từng lượt, tiếp tục được khi bị ngắt, và từ chối trộn số đo của hai phiên bản mã: muốn đo lại sau khi sửa solver, hãy chuyển thư mục kết quả cũ đi nơi khác. Kết quả phụ thuộc máy vì các lượt dừng theo đồng hồ.

## 7. Kiểm thử

```bat
python -m pytest -q
python scripts/verify_artifacts.py
```

Bộ test gồm parser, validator, đối chiếu solver chính xác với vét cạn, kiểm tra cận, quan hệ metamorphic, hồi quy, bộ sinh và bộ chuyển đổi. Số test của lần chạy gần nhất ở [results/verification.json](results/verification.json). Test bộ 3 được bỏ qua nếu chưa tải archive XHSTT-2014.

## 8. Cấu trúc thư mục

| Đường dẫn | Vai trò |
|---|---|
| `timetable/` | Mô hình, validator, cận, bộ sinh, 7 solver |
| `scripts/` | Sinh dữ liệu, chạy đo, phân tích, tạo báo cáo |
| `tests/` | Kiểm thử |
| `data/`, `results/` | Dữ liệu và số đo từng lượt |
| `report/` | Báo cáo Word/PDF |
| `docs/` | [Kiến trúc](docs/architecture.md), [phương pháp](docs/methodology.md), [benchmark v2](docs/benchmark_v2.md), [tổng quan tài liệu](docs/literature_review.md), [rà soát nguồn](docs/source_review.md), [chuẩn bị bảo vệ](docs/defense_guide.md) |

Tài liệu học phần (PDF đề và bài giảng) không được đưa lên kho mã; checksum của chúng nằm ở `references/course_materials/manifest.json`.

## 9. Nguồn ý tưởng

[OR-Tools](https://developers.google.com/optimization/), [FET](https://lalescu.ro/liviu/fet/doc/en/generation-algorithm-description.html), [GOAL](https://professor.ufop.br/george/timetabling-solver), [ALNS](https://github.com/N-Wouda/ALNS), [XHSTT](https://www.utwente.nl/en/eemcs/dmmp/hstt/), [OR-Library](https://people.brunel.ac.uk/~mastjjb/jeb/orlib/tableinfo.html). Mã solver là hiện thực riêng cho mô hình của đề; dự án không tuyên bố tái tạo các solver trên.
