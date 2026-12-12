# Kiến trúc chương trình và hợp đồng API

## 1. Các thành phần chính

Ba giao diện dùng chung các solver và cùng bộ kiểm: CLI, Streamlit và script benchmark. Định nghĩa một yêu cầu, policy và hàm mục tiêu chỉ nằm ở tầng lõi. Công thức mô hình được giải thích trong [methodology.md](methodology.md); ở đây tập trung vào quan hệ module và dữ liệu đi qua chương trình.

```mermaid
flowchart TD
    CLI["CLI"] --> Parse["Đọc Instance"]
    UI["Streamlit"] --> Parse
    Bench["Benchmark"] --> Parse
    Parse --> Dispatch["Chọn solver (9 phương pháp / 4 nhóm)"]
    Dispatch --> G1["Nhóm 1: MILP (u/v) & Bounds (exact_uniform)"]
    Dispatch --> G2["Nhóm 2: CP-SAT & Adaptive CP-LNS"]
    G2 --> Repair["CP-SAT repair"]
    Dispatch --> G3["Nhóm 3: Greedy / Dirty-ILS / Dirty-SA"]
    Dispatch --> G4["Nhóm 4: Tabu-GLS / Memetic / HYB v2"]
    G1 --> Result["Solution"]
    Repair --> Result
    G3 --> Result
    G4 --> Result
    Result --> Check["Validator độc lập"]
    Check --> Export["TXT / JSON / CSV / giao diện"]
```

Trong LNS, CP repair trả ứng viên cho vòng tìm kiếm LNS, sau đó LNS giữ nghiệm tốt nhất để xuất; sơ đồ chỉ thể hiện quan hệ gọi và kiểm cuối, không có nghĩa từng repair được xuất thành kết quả toàn cục.

| Module | Trách nhiệm | Điều không nên đặt vào module này |
|---|---|---|
| `timetable/core.py` | Schema, ràng buộc chung, parser/exporter, occupancy, validator, cận sức chứa | Quy tắc chấp nhận SA hoặc điểm chọn greedy |
| `timetable/bounds.py` | Cận cấu hình `relaxation_bound` (`O(|y|)`) và giải đúng `exact_uniform` cho mọi thời lượng đồng nhất `d` | Heuristic không chứng minh được cận |
| `timetable/solvers/__init__.py` | Danh sách 9 `METHODS` và nạp solver theo tên | Một mô hình bài toán riêng cho từng method |
| `greedy.py` | Portfolio xây lịch, `_dirty_pool`, `_augment_teacher_insert` và helper chung | Tự đổi mục tiêu đếm thành tổng thời lượng |
| `ils.py`, `sa.py` | Nhóm 3: Tìm kiếm quỹ đạo khả thi với dirty-pool & đường tăng đổi giáo viên | Xuất cận giả từ việc hết giờ/chưa cải thiện |
| `cp_sat.py` | Nhóm 2: Mô hình optional interval + cắt buổi/ngày, hỗ trợ `require_improvement` | Coi optimality của vùng cố định là toàn cục |
| `lns.py` | Nhóm 2: Conflict-Cluster CP-LNS, VNS mở rộng vùng, mảng owner `O(d)`, cache vùng UNSAT | Trực tiếp viết lại bản sao ràng buộc CP |
| `mip.py` | Nhóm 1: Mô hình 0–1 ILP phân rã biến `u[c,m,s]`/`v[t,m,s]` (hoặc `expanded`), chọn backend MIP | Dùng LP liên tục làm lịch nguyên |
| `tabu_gls.py` | Nhóm 4: Guided Tabu Search + Strategic Oscillation (`_ConflictState`, GLS utility, duration trade) | Lưu lịch còn xung đột vào `best` |
| `memetic.py` | Nhóm 4: Quần thể tinh hoa, 3 phép lai bảo toàn cấu trúc, Path Relinking, thay thế giữ đa dạng | Sinh cá thể con vi phạm ràng buộc cứng |
| `hybrid.py` | Nhóm 4: HYB v2 (`exact_uniform` + Tabu-GLS Strategic Oscillation + Dirty-ILS/SA thích nghi) | Ghi đè `bound_source` hoặc phá tương thích ngược |
| `cli.py` | Parse tham số, gọi solve, validate, xuất kết quả và mã thoát | Một thuật toán tìm kiếm ẩn riêng cho CLI |
| `app.py` | Nhập dữ liệu, gọi solver, lưu phiên chạy và trình bày | Tự sửa lịch sau validator mà không kiểm lại |
| `generator.py` | Sinh input đúng schema, metadata, nhân chứng planted | Gắn nhãn dữ liệu tổng hợp là benchmark chính thức |
| `scripts/legacy/set1_benchmark.py` | Cấu hình thí nghiệm, đo từng lượt, receipt/hash/CSV | Điền giá trị cho lượt chưa chạy |
| `scripts/legacy/set1_run_experiments.py` | Gọi tuần tự các nhóm main/repeats/cold start/stress, phân tích main và tổng hợp bổ sung khi yêu cầu | Trộn số đo nhiều budget vào một thư mục |
| `scripts/legacy/set1_analyze.py` | Tổng hợp số đã đo và vẽ hình | Phân tích bộ đang chạy dở như bộ đầy đủ |
| `scripts/legacy/set1_verify_artifacts.py` | Kiểm hash tệp, witness và output đã serialize so với JSON/validator | Suy tính đúng của tệp đầu ra chỉ từ unit test đã chạy trước đó |

## 2. Schema và chỉ số

### `Instance`

Một `Instance` chứa `n_teachers`, `n_classes`, `n_subjects`, `class_subjects`, `teacher_subjects`, `durations`, `name` và `metadata`. Các danh sách môn được chuyển thành tuple. Constructor kiểm số lượng T/N/M trong 1..100, kích thước các danh sách, ID môn hợp lệ, không lặp môn trong một danh sách và thời lượng nguyên dương.

`requests` được dựng theo thứ tự lớp, rồi theo thứ tự môn của lớp trong input. Mỗi `Request` có `id`, `class_id`, `subject_id`, `duration`, `eligible_teachers`. `pair_to_id` chuyển từ cặp lớp–môn sang request ID. Các thuộc tính tính sẵn dùng cache, nên không sửa in-place những trường cấu trúc của `Instance` sau khi đã truy cập các thuộc tính này; muốn đổi dữ liệu, tạo một `Instance` mới.

`load_instance(path)` đọc `.txt` và đọc thêm `.meta.json` cùng tên nếu có. Metadata phục vụ provenance, family, seed và chứng nhận dữ liệu; không bổ sung ràng buộc ngầm cho solver.

### `Assignment`, `Solution` và đơn vị

`Assignment(teacher, start)` là dataclass bất biến. ID giáo viên/lớp/môn và `start` **nội bộ đều từ 0**. `solution_text()` cộng 1 khi xuất; `parse_solution()` trừ 1 khi nhập. Duration luôn đo bằng tiết.

`Solution` lưu:

| Trường | Nội dung |
|---|---|
| `assignments` | `dict[int, Assignment]`; khóa là request ID |
| `objective` | Property bằng `len(assignments)` |
| `method`, `status` | Phương pháp và trạng thái có ý nghĩa đã được mô tả trong README |
| `wall_time` | Thời gian của lời gọi solver, gồm khởi tạo/dựng mô hình ở mức triển khai |
| `bound` | Cận trên toàn cục nếu có; bài CP repair bị hạn chế để `None` |
| `seed` | Seed thuật toán |
| `trace` | Các mốc cải thiện incumbent để xem quá trình tìm kiếm |
| `info` | Cấu hình thực, trạng thái backend, tham số, lý do dừng/chứng nhận |

Không suy `OPTIMAL` chỉ từ K lớn. Không giả định trường `info.solver_status` luôn có: một cận dung lượng khép ngay hoặc budget hết trước khi gọi backend có thể kết thúc sớm.

## 3. Biểu diễn lịch và validator độc lập

`Schedule` giữ hai mảng số nguyên 60 bit: `class_busy` và `teacher_busy`. Mỗi bit biểu diễn tài nguyên đang dùng ở một tiết. Mặt nạ cho một yêu cầu dài d, bắt đầu s là `((1 << d) - 1) << s`.

`can_place()` kiểm yêu cầu chưa được gán, giáo viên đủ chuyên môn, thời gian thuộc miền và không giao mặt nạ bận. `place()` chỉ nhận gán khả thi. `remove()` xóa gán cùng các bit; thao tác này đúng nhờ bất biến lịch hiện tại không có hai hoạt động chồng lấn trên một tài nguyên. `copy()` sao chép dictionaries/mảng chiếm dụng để các lần thử không cùng sửa một lịch.

ILS có thêm owner arrays và log undo phục vụ tìm blocker/rollback trong chuỗi đẩy. Khi thử thất bại hoặc hết giờ giữa đệ quy, nó phục hồi trạng thái trước lần thử. Không cho một thao tác mới ghi thẳng vào `assignments` rồi quên cập nhật occupancy.

`validate_solution()` dùng **mảng từng tiết**, không tái dùng bitmask `Schedule`. Nó kiểm ID yêu cầu, giáo viên, chuyên môn, chân trời 60 tiết, ranh giới policy và va chạm lớp/giáo viên. CLI, UI và benchmark đều gọi validator sau khi solve. Bộ test còn có phép liệt kê độc lập cho bài nhỏ để tránh chỉ so các solver cùng dựa vào một hàm kiểm.

Parser và validator đảm nhiệm hai lớp khác nhau. `parse_solution()` phát hiện cặp lớp–môn không tồn tại, dòng trùng và số phần tử sai; validator kiểm gán thực tế có khả thi không. Trình đọc không tự biến hai dòng trùng thành một lịch có vẻ hợp lệ.

## 4. Gọi solver từ Python

Chạy ví dụ sau tại thư mục gốc dự án:

```python
from pathlib import Path

from timetable.core import load_instance, validate_solution, solution_text
from timetable.solvers import solve

instance = load_instance("data/examples/sample.txt")
solution = solve(
    instance,
    method="cp_sat",
    time_limit=10.0,
    seed=0,
    policy="session",
    workers=1,
    warm_start=True,
)
errors = validate_solution(instance, solution, policy="session")
if errors:
    raise ValueError(errors)

Path("outputs").mkdir(exist_ok=True)
Path("outputs/api.solution.txt").write_text(
    solution_text(instance, solution), encoding="utf-8"
)
print(solution.objective, solution.status, solution.bound)
```

Các phương pháp đều có `solve(instance, time_limit, seed, policy, **kwargs)`. Dispatcher nhận thêm `method` rồi gọi module tương ứng. Một option chỉ có ý nghĩa ở solver hỗ trợ nó; ví dụ `workers` không biến ILS thành đa luồng. CLI chỉ đưa ra tập tham số phổ biến; API Python mở thêm những option phục vụ nghiên cứu.

### Một số option có chủ đích

| Solver | Option | Ý nghĩa |
|---|---|---|
| CP-SAT/MILP | `warm_start=False` | Không tự tạo greedy hint; dùng cho cold-start ablation |
| CP-SAT/MILP | `hint=Solution(...)` hoặc dict gán | Incumbent khả thi do người gọi cung cấp; override automatic warm start |
| CP-SAT | `workers`, `max_intervals` | Số worker và giới hạn alternative interval |
| CP-SAT | `movable`, `fixed_assignments` | Hợp đồng bài sửa LNS, mô tả bên dưới |
| MILP | `formulation` (`"decomposed"`/`"expanded"`), `backend`, `max_variables` | Chọn dạng mô hình phân rã/mở rộng, backend MIP và giới hạn số biến |
| ILS | `ejection_depth` | Giới hạn sâu chuỗi đẩy, được chặn trong khoảng của triển khai |
| SA | `initial_acceptance`, `final_acceptance` | Hiệu chuẩn nhiệt độ theo mất một yêu cầu |
| LNS | `initial`/`hint`, `max_requests`, `repair_time`, `destroy_fraction`, `max_iterations` | Nghiệm khởi tạo và quy mô/vòng sửa |
| Tabu-GLS | `max_steps` | Số bước tối đa mỗi pha Strategic Oscillation |
| Memetic | `pop_size` | Kích thước quần thể tinh hoa (mặc định 6–8) |
| HYB v2 | `operators`, `acceptance`, `breakout`, `bound_share`, `exact_special_cases` | Tùy chọn động cơ, quy tắc chấp nhận và trường hợp đặc biệt cho ablation |

### Hợp đồng CP repair

Một lời gọi có `hint` và `movable` cho phép sửa các request ID trong `movable`. Các yêu cầu đã gán ngoài vùng được cố định; yêu cầu chưa gán ngoài vùng tiếp tục chưa gán. `fixed_assignments` bổ sung các gán cần cố định và được kiểm khả thi.

```python
from timetable.solvers.cp_sat import solve as cp_solve

# instance và solution là kết quả của ví dụ phía trên.
movable = {r.id for r in instance.requests if r.class_id == 0}
repaired = cp_solve(
    instance,
    time_limit=1.0,
    seed=1,
    policy="session",
    hint=solution,
    movable=movable,
    workers=1,
)
assert not validate_solution(instance, repaired, "session")
if not repaired.info["full_problem"]:
    assert repaired.bound is None
    assert repaired.status != "OPTIMAL"
```

Code LNS xây vùng có cả yêu cầu chưa xếp. Ví dụ API trên minh họa cơ chế cố định; nếu muốn tăng K, vùng cần chứa những yêu cầu chưa xếp thích hợp. Hint không hợp lệ bị từ chối thay vì nới ràng buộc để nhận nó.

## 5. Deadline, khởi tạo và đường dừng

Mỗi solver đo `perf_counter()` tại đầu lời gọi và tạo deadline. Greedy có thể chỉ chạy một phần portfolio. ILS/SA khởi tạo trong `min(1 giây, 25% budget)`; LNS dành một phần đầu cho greedy. CP/MILP mặc định khởi tạo greedy trong `min(0.10 giây, 10% budget)` nếu giải toàn cục và chưa có hint. Những thời gian này không được cộng miễn phí ngoài budget.

CP/MILP dựng mô hình rồi giao phần thời gian còn lại cho backend. Nếu thời gian dựng mô hình đã hết, trả lại incumbent và `BUILD_TIMEOUT`. Trường `model_build_time` đo thời gian từ đầu lời gọi đến trước khi gọi solver gốc; do đó nó gồm cả greedy seed, import và kiểm tra trước dựng mô hình. Không diễn giải nó là thời gian thuần dựng mô hình và không cộng chồng với `seed_wall_time`. Giới hạn số biến/interval tạo `SKIPPED_MODEL_LIMIT`. Thiếu thư viện tạo `DEPENDENCY_MISSING`; backend MILP không có hoặc chỉ là LP liên tục tạo `BACKEND_UNAVAILABLE`.

Đây là deadline mềm: chỉ kiểm sau một số bước hoặc sau khi backend trả quyền điều khiển. Chi phí import, cấp phát, callback, I/O và kiểm lịch có thể làm thời gian đo ngoài lớn hơn thời gian solver tự ghi. Benchmark lưu cả `wall_time` và `measured_wall_time`; không chỉnh số đo cho bằng budget.

Một hint đã chạm cận trên toàn cục có thể kết thúc với chứng nhận tối ưu trước khi dựng mô hình. Khi trình bày số liệu, dùng `info.proof`/`info.solver_status` để phân biệt chứng nhận bằng cận và chứng nhận do tìm kiếm backend.

## 6. Luồng benchmark và provenance

`scripts/legacy/set1_benchmark.py` đọc các `.txt`, bỏ qua `.solution.txt`, rồi đọc metadata đi kèm. Nó chạy tuần tự từng instance/method/seed và gọi validator. Một receipt JSON của lượt thành công gồm lịch, trace, số đo, `input_sha256`, `code_sha256`, `benchmark_record` và danh sách lỗi validation.

Sau mỗi lượt, script ghi JSON riêng và cập nhật CSV. Khi toàn bộ vòng chạy kết thúc, `environment.json` thêm `finished_utc`, số lượt và số lỗi. Script phân tích yêu cầu có mốc kết thúc và không chấp nhận bảng chứa lịch không hợp lệ. Không dùng `benchmark.csv` đang tăng dòng như bằng chứng đã hoàn thành đủ bộ.

`--resume` chỉ nhận cấu hình tương thích về code hash, policy, budget, seed/phương pháp và chế độ warm start. Nó tái dùng receipt đã có. Không sửa thủ công số đo hay kết quả trong receipt để hợp thức hóa một lượt; chạy lại trong output mới khi đổi solver hoặc thí nghiệm.

Hash mã benchmark bao gồm các `.py` dưới `timetable/`, không phải một chữ ký cho toàn bộ gói dự án. Tài liệu, test và downloader có thể thay đổi mà hash này không đổi; giữ package cuối và metadata môi trường khi cần tái lập.

Runner cấp cao `scripts/legacy/set1_run_experiments.py` ghi mỗi nhóm vào một thư mục con của output mới, rồi gọi phân tích. Khi có `--supplemental`, nó tạo thêm `supplemental_summary.json` và `supplemental_results.md` trong output ấy. Kết quả đi kèm ban đầu giữ ở `results/legacy/set1/`; bản diễn giải bổ sung của gói nằm tại `docs/legacy_supplemental_results.md`.

`scripts/legacy/set1_verify_artifacts.py` đọc lại tệp thật đã lưu: PDF/dữ liệu theo checksum, lịch nhân chứng và `.solution.txt` của từng lượt. Nó đối chiếu lịch trong JSON và dùng validator trên output đã parse. Receipt tại `results/legacy/set1/artifact_verification.json` bổ sung cho `results/legacy/set1/test_verification.json` của unit test; hai loại kiểm tra giải quyết những rủi ro khác nhau.

## 7. Dữ liệu ngoài và ranh giới an toàn

`scripts/fetch_external_data.py` là pipeline riêng, không nằm trên đường solve. Nó có catalog cố định URL HTTPS chính thức XHSTT, download có giới hạn byte, SHA-256 receipt và ZIP extraction vào thư mục tạm mới. Từ chối path traversal, đường dẫn tuyệt đối/Windows drive, symlink, case collision và kích thước giải nén quá lớn. Cache phải khớp cả hash archive và hash thành viên.

XML inspector chỉ ghi số time/resource/event/constraint, role chưa gán và nhãn `NOT_ATTEMPTED` cho chuyển đổi Topic8. Không chạy remote code, không đánh giá nghiệm bằng HSEval và không nạp XML vào `parse_instance()`. `tests/test_external_downloader.py` dùng ZIP/XML nhỏ tự tạo và mock network để kiểm các trường hợp lỗi này.

Archive XHSTT gốc và dữ liệu tổng hợp Topic8 có schema/mục tiêu khác nhau. Converter tương lai phải là thành phần riêng có phạm vi hỗ trợ và lý do từ chối rõ ràng; không thêm một parser “bỏ qua tất cả constraint chưa biết” rồi coi kết quả là benchmark gốc.

## 8. Mở rộng mà vẫn giữ so sánh có nghĩa

Để thêm một solver, tạo module có cùng `solve()` trả `Solution`, thêm tên vào `METHODS`, bảo đảm mọi output qua validator và ghi đúng trạng thái/cận. Cấu trúc `Schedule` chỉ giữ lịch khả thi; nếu thử phương pháp cho phép vi phạm tạm thời, cần state riêng và vẫn sửa/kiểm lịch cuối trước khi báo một nghiệm khả thi.

Để thêm phòng, tải tối đa, ưu tiên hay tách tiết, cần thay đặc tả/schema, validator, tất cả mô hình liên quan và dữ liệu thí nghiệm. Không chỉ thêm phạt vào một heuristic rồi so với CP/MILP đang giải bài cũ. Giữ nhãn biến thể riêng và nêu rõ hàm mục tiêu mới.

Để cải thiện tốc độ, ưu tiên đo đoạn tốn thời gian, tránh tính lại miền/chiếm dụng toàn bộ và giữ log kiểm đúng sau tối ưu. Những giới hạn teacher candidates, MRV window hoặc độ sâu chuỗi đẩy là lựa chọn heuristic; thay chúng có thể đổi chất lượng và cần được ghi như cấu hình thí nghiệm.
