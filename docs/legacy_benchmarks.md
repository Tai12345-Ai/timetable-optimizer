# Benchmark v2, phương pháp HYB và quy trình đánh giá

Tài liệu này mô tả phần bổ sung ngày 04/12/2026. Bộ 1 (`data/legacy/set1_synthetic`) được giữ nguyên và đo lại bằng mã hiện tại vào `results/legacy/set1/main` cùng các nhóm bổ sung. Kết quả v2 nằm trong `results/legacy/set2/`, bộ trường thật trong `results/legacy/set3/`.

Cơ sở lý thuyết và tài liệu tham khảo nằm ở [tổng quan tài liệu](literature_review.md).

## 1. Vì sao cần bộ v2

Bộ cũ có ba hạn chế:

- Cận trên quá lỏng: khoảng cách trung bình tới cận là 9 %, trong khi khoảng cách thật ở mức dưới 1 %.
- Độ phân biệt thấp: ở 16/60 instance cả sáu phương pháp ra cùng kết quả.
- Cỡ lớn nhất chỉ đến T=18, N=44, M=48, trong khi đề cho tới 100.

Bộ v2 bổ sung ba thứ:

1. Các họ instance có **tối ưu đã chứng minh** ở mọi cỡ, kể cả 100×100×100.
2. Một **cận trên mới chặt hơn** cho các instance chưa biết tối ưu.
3. Quét theo **cấu trúc** và theo **hệ số tải**.

Không có bộ dữ liệu công khai nào khớp đúng Topic 8. hdtt4–8 (Abramson, có trong OR-Library và XHSTT-2014A) là bộ gần nhất chuyển đổi được. Chúng được dùng với nhãn *derived_from_XHSTT_not_official*.

## 2. Cận trên và các trường hợp giải đúng (`timetable/bounds.py`)

| Công cụ | Ý tưởng | Tính hợp lệ |
|---|---|---|
| `capacity_bound` | Cận cũ: xếp môn ngắn trước vào sức chứa từng lớp, gộp thời gian của giáo viên | Giữ nguyên |
| `relaxation_bound` | Bỏ thời điểm bắt đầu. Giữ việc gán giáo viên đủ điều kiện, tải ≤ 60 tiết, và **xếp khối chính xác vào 10 buổi theo từng lớp và từng giáo viên** (configuration model của bin packing: mỗi buổi chọn một mẫu tối đại, gồm 11 mẫu cho độ dài 1..6). Giải bằng CP-SAT. | Mọi thời khóa biểu thật đều là một nghiệm của mô hình nới lỏng này, nên cận CP-SAT chứng minh được là cận trên của K*. Chỉ dùng cận khi CP-SAT trả OPTIMAL hoặc FEASIBLE; trạng thái UNKNOWN có thể báo cận bằng 0, khi đó lấy cận sức chứa. Đã kiểm với tối ưu chính xác trên các instance nhỏ. |
| `exact_uniform` | Khi mọi môn dài 1 tiết, hoặc mọi môn kín đúng một khối policy (6 tiết với `session`): max flow nguồn → lớp (60/L) → request (1) → giáo viên (60/L) → đích, rồi tô màu cạnh đồ thị hai phía bằng đường Kempe (định lý König) | Cho lời giải tối ưu, có thể kiểm tra được. Giải 100×100×100 (8000 request) trong khoảng 0,1 s. |

## 3. Bộ dữ liệu (`timetable/generator_v2.py`, `scripts/legacy/set2_build.py`)

| Họ | Số instance | Tham chiếu | Kiểm tra điều gì |
|---|---:|---|---|
| `edge_*` | 9 | Tối ưu tính tay | d>6, d=60, d=61, môn không ai dạy, giáo viên rảnh, lớp rỗng, một giáo viên nghẽn, lớp quá tải. Kiểm dưới cả 3 policy. |
| `unit_*` | 4 | Tối ưu (max flow) | Mọi môn dài 1 tiết, có chọn giáo viên, cỡ tới 100×100×100, tải 1,0–1,3 |
| `fullblock_*` | 3 | Tối ưu (max flow) | Mọi môn kín một buổi 6 tiết |
| `tight_*` | 6 | Tối ưu (lịch gài sẵn) | **Mọi lớp và mọi giáo viên kín 60/60 tiết**, khối dài 1..6, có chọn giáo viên trong nhóm, một biến thể có giáo viên mồi; N=T từ 10 đến 100 |
| `hdtt*_unit2` | 3 | Tối ưu (König) | hdtt4–6 bỏ phòng, tách thành tiết đơn, nhân đôi để kín 60 tiết |
| `hdtt*_block2` | 4 | Cận relaxation | hdtt4–7 giữ khối liền, nhân đôi |
| `sweep_<cấu trúc>_<cỡ>_r<tải>` | 35 | Cận relaxation | 5 cấu trúc (`mixed`, `short`, `long`, `scarce`, `teacherbound`) × cỡ medium/large với tải 0,8/1,0/1,2, cộng cỡ xl (100×100×100) với tải 1,0 |

Mỗi instance có file `.meta.json`. File này ghi đặc trưng của instance (tải lớp, tỷ lệ cầu trên giáo viên, số giáo viên đủ điều kiện trung bình, phân bố độ dài) và giá trị tham chiếu cho từng policy. Lịch chứng minh tối ưu được lưu thành `.solution.txt` khi có.

## 4. Phương pháp HYB (`timetable/solvers/hybrid.py`)

Cấu hình mặc định, được chọn sau khi chạy ablation:

1. Nhận diện trường hợp giải đúng (`exact_uniform`). Nếu khớp thì trả lời giải tối ưu ngay.
2. Khởi tạo như ILS (danh mục greedy), rồi chạy một lượt ejection chain.
3. Lõi ILS (ejection chain kiểu FET/KHE, destroy/repair) với **tiêu chí chấp nhận kiểu SA** trên số request xếp được. GOAL, đội vô địch ITC2011, cũng kết hợp SA và ILS.

Các toán tử tùy chọn đã cài và kiểm thử nhưng mặc định tắt, vì ablation cho thấy chúng không cải thiện ILS:

- `kempe`: Kempe chain theo buổi.
- `mirror`: lật đối xứng trong một buổi.
- `window`: CP-SAT sửa chính xác một cửa sổ (fix-and-optimize hoặc lân cận cặp tài nguyên).
- `breakout`: ưu tiên những request hay bị bỏ ra ngoài.
- `bound_share`: dành một phần thời gian để tính cận và tự chứng minh tối ưu.

Số liệu ablation ở mục 8 và mục 9.

## 5. Quy trình đánh giá (`scripts/legacy/set2_evaluate.py`, `scripts/legacy/set2_analyze.py`)

| Nhóm | Cấu hình |
|---|---|
| `edge` | 9 bộ × 3 policy × 7 phương pháp, 1 s |
| `main` | Policy session, 5 s/lượt, 1 luồng/solver, 4 lượt song song (máy có 4 nhân vật lý). ILS/SA/CP-LNS/HYB chạy 10 seed, CP-SAT 3 seed, Greedy/MILP 1 lượt. |
| `long` | 30 s, 10 seed, so ILS, SA, HYB trên 8 instance có gap lớn nhất ở nhóm main |
| `policy` | Policy day và week, 5 s, trên 8 instance đại diện |

Cách đo:

- Gap tính so với tối ưu nếu đã biết, nếu không thì so với cận đã chứng minh. Như vậy gap luôn là cận trên của gap thật, và không còn so với "kết quả tốt nhất từng thấy".
- Đường anytime lấy từ trace.
- Kiểm định: Friedman, rồi Wilcoxon signed-rank cặp đôi với hiệu chỉnh Holm. Thêm Wilcoxon trên 10 seed cho từng instance. Với 5 seed, kiểm định Wilcoxon không bao giờ đạt p < 0,05, nên dùng 10 seed.
- Mọi lời giải đều qua validator độc lập. Lượt không hợp lệ được ghi lại chứ không bị loại bỏ.

Chạy lại toàn bộ:

```bash
python scripts/legacy/set2_build.py --bound-time 10 --workers 8
python scripts/legacy/set2_evaluate.py edge   --jobs 4
python scripts/legacy/set2_evaluate.py main   --jobs 4
python scripts/legacy/set2_evaluate.py policy --jobs 4
python scripts/legacy/set2_evaluate.py long   --jobs 4
python scripts/legacy/set2_analyze.py
```

## 6. Lỗi phát hiện nhờ benchmark v2 và cách sửa

Lượt chạy thử đầu tiên của nhóm `main` cho thấy trên `tight_n100_g20_x0_s0` (3500 request, 100 lớp, 100 giáo viên), ILS và SA **thua cả Greedy**: ILS dao động 1767–3428, SA 1541–3398, trong khi Greedy được 3383. Lượt chạy đó đã bị dừng và loại bỏ; toàn bộ kết quả trong `results/legacy/set2/` được đo lại sau khi sửa.

| # | Lỗi | Nguyên nhân | Sửa |
|---|---|---|---|
| 1 | ILS, SA, HYB bắt đầu tìm kiếm từ lịch xây dở | Khởi tạo bị cắt ở min(1 s, 25 %). Một lượt Greedy trên 3500 request mất khoảng 0,85 s khi máy rảnh, khoảng 2 s khi chạy song song 4 tiến trình. | `greedy._construct`: thứ tự đầu tiên luôn chạy xong (chỉ dừng ở deadline tổng); các thứ tự sau vẫn chỉ chạy trong phần ngân sách khởi tạo. |
| 2 | CP-SAT, MILP chỉ được 87 và 150 trên 3500 | Khởi động Greedy bị giới hạn cứng 0,1 s | Một lượt Greedy hoàn chỉnh, các thứ tự sau trong min(1 s, 20 %) (tham số `portfolio_time` của `greedy.solve`) |
| 3 | CP-LNS chỉ khoảng 1100 | Như lỗi 2, với giới hạn 15 % | Như lỗi 2 |
| 4 | Greedy chưa kịp chạy thứ tự tốt nhất | Thứ tự `mrv` (chậm gấp khoảng 2,6 lần) chạy trước `longest` | Thứ tự rẻ chạy trước: scarcity, shortest, demand, longest, mrv. ILS, SA, HYB dùng thêm `longest` khi khởi tạo. |
| 5 | Đường anytime báo 0 trong suốt quá trình xây dựng | `_record` thay điểm cuối khi cách nó dưới 10 ms, nên cả chuỗi chèn liên tục dồn thành một điểm ở cuối | Chỉ gộp trong một khung 10 ms tính từ điểm trước đó. Không giá trị nào bị báo sớm hơn thời điểm thật đạt được. |
| 6 | Sai lệch có hệ thống giữa các phương pháp | `set2_evaluate.py` chạy các seed của cùng một phương pháp cạnh nhau. Khi laptop hạ xung, cả nhóm đó cùng bị chậm (đo được chậm gấp 2,5 lần). | Xáo thứ tự job với seed cố định. Mỗi lượt ghi `code_sha256` và không bao giờ dùng lại lượt đo bằng code khác. |
| 7 | Kiểm tra an toàn file ZIP không bắt được tên có `\` trên Windows | Khi đọc, `zipfile` đổi `\` thành `/` trong `filename` | Kiểm tra thêm `orig_filename` (`scripts/fetch_external_data.py`) |

Sau khi sửa (tight_n100, 4 tiến trình song song): ILS 3432–3436, SA 3389–3400, CP-SAT/MILP/LNS ≥ 3383, đều không thấp hơn Greedy. Code solver v1 thay đổi nên bộ 1 cũng được đo lại (`results/legacy/set1/main`).

## 7. Test mới (`tests/test_bounds_and_generators.py`, 40 test)

**Test hồi quy cho các lỗi ở mục 6.** 4 test đầu đã được chạy trên code cũ và fail đúng như mong đợi:

- khởi tạo luôn có ít nhất một lượt Greedy hoàn chỉnh, kể cả khi phần ngân sách khởi tạo đã hết;
- `portfolio_time=0` vẫn cho trọn một lượt;
- CP-SAT, MILP và LNS khởi động từ một lượt hoàn chỉnh;
- trace giữ các điểm trung gian, với đồng hồ giả lập.

Thêm bất biến: ILS, SA và HYB không bao giờ kết thúc dưới điểm xuất phát Greedy.

Các test có từ trước:

- **Cận:** cận relaxation không bao giờ nhỏ hơn tối ưu (so với CP-SAT trên các instance nhỏ, policy session và day) và không lớn hơn cận sức chứa. Thêm test cho trường hợp UNKNOWN.
- **Trường hợp giải đúng:** `exact_uniform` khớp CP-SAT và cho lịch hợp lệ ở cỡ 100.
- **Quan hệ metamorphic**, so trên tối ưu:
  - Đổi nhãn lớp, giáo viên hay môn không làm tối ưu đổi.
  - Thêm một giáo viên rảnh không làm tối ưu đổi.
  - Nhân đôi một giáo viên hoặc thêm một năng lực dạy không làm tối ưu giảm.
  - Bớt một request làm tối ưu giảm không quá 1.
  - Kéo dài một khối không làm tối ưu tăng.
  - Tối ưu của hợp hai instance rời nhau bằng tổng hai tối ưu.
  - Đảo chiều thời gian trong từng khối policy vẫn cho lịch hợp lệ.
  - Không solver nào vượt cận.
- **HYB:** hợp lệ dưới cả 3 policy, với mọi tổ hợp toán tử và cả khi ngân sách bằng 0. Trace không giảm. Kempe và mirror luôn giữ lịch hợp lệ và giữ nguyên K.
- **Bộ sinh:** chạy lại cho đúng cùng kết quả, không vượt giới hạn 100. Lịch gài sẵn của họ `tight` kín 60/60 tiết cho mọi lớp và giáo viên.
- **Edge:** đúng tối ưu mong đợi dưới cả 3 policy.

## 8. Kết quả (đo ngày 04/12/2026)

Máy đo: laptop i5-1145G7 (4 nhân / 8 luồng), Windows 11, Python 3.13.1, OR-Tools 9.15, 4 lượt song song, 1 luồng mỗi solver. Bảng đầy đủ: [results/legacy/set2/summary.md](../results/legacy/set2/summary.md). Tổng 3110 lượt, không có lượt không hợp lệ hay lỗi; 189/189 lượt edge đúng giá trị tham chiếu.

### Main (5 s, 55 instance)

| Phương pháp | Gap TB, cả 55 bộ (%) | Hạng TB |
|---|---:|---:|
| HYB | 1,04 | 1,58 |
| ILS | 1,23 | 1,79 |
| SA | 1,78 | 2,99 |
| CP-LNS | 3,65 | 4,20 |
| CP-SAT | 4,58 | 5,57 |
| Greedy | 4,85 | 5,79 |
| MILP | 5,03 | 6,07 |

- Friedman p ≈ 2e-52. HYB và ILS đều hơn năm phương pháp còn lại có ý nghĩa.
- **HYB so với ILS không khác biệt có ý nghĩa** (Wilcoxon-Holm p = 0,11). Cả 5 instance mà HYB hơn ILS có ý nghĩa đều là trường hợp giải đúng (4 `unit`, 1 `fullblock`).
- Trên 48 instance không thuộc hai họ giải đúng: gap HYB 1,19 %, ILS 1,21 %, SA 1,89 %; HYB thắng 23, hoà 4, thua 21; p = 0,62.

### Long (30 s, 10 seed, 9 instance khó nhất)

- Hai bộ `unit`: HYB đạt tối ưu (giải đúng).
- Bảy bộ còn lại: HYB có trung bình cao hơn ILS ở 6 bộ, ILS cao hơn ở `tight_n30`. Sau hiệu chỉnh Holm trên 7 bộ, 3 bộ có ý nghĩa (`sweep_short_large_r100`, `sweep_short_large_r120`, `sweep_teacherbound_large_r120`). Chênh lệch nhỏ: 1,5–9 request.
- Kết luận thận trọng: tiêu chí chấp nhận kiểu SA có lợi nhẹ khi ngân sách dài; ở 5 s thì không thấy.

### Policy day / week (5 s, 8 instance, 3 seed)

Gap TB: day HYB 6,86, ILS 6,95, SA 7,35, CP-SAT 10,31, Greedy 10,58; week HYB 6,52, ILS 6,60, SA 7,23, CP-SAT 9,03, Greedy 9,23. Cận ở đây chủ yếu là cận sức chứa (lỏng). Không có kiểm định cho nhóm này.

### Ablation toán tử HYB

Đo trên code trước các sửa lỗi ở mục 6, 6 instance, 3–4 seed: ở 5 s và 20 s, tổng K của ILS (1863,7 và 1880,7) không thua tổ hợp nào có `kempe`, `mirror`, `window`; riêng chấp nhận kiểu SA ngang mức nhiễu ở 5 s (1865,0 so với 1862,0).

### Đo lại một phần và các hạn chế

- Hai đoạn liên tiếp trong thứ tự chạy nhóm main (vị trí 345–400 và 1500–1510, ngay sau khi nối lại phiên) có các lượt bị khựng ở mọi phương pháp, ví dụ một lượt CP-LNS mất 25 s thay vì 5 s. Cả hai đoạn (67 lượt, gồm cả lượt bình thường) được đo lại bằng cùng code: 34 lượt cao hơn, 21 bằng, 12 thấp hơn. Bản gốc: `results/legacy/set2/main/runs_before_remeasure.jsonl`, `remeasured_original.jsonl`. `environment.json` của main ghi phiên đo cuối.
- Nhóm long chọn instance theo gap nhóm main trước khi đo lại, nên có `tight_n100`; sau khi đo lại, `tight_n30` thuộc danh sách và được chạy bổ sung. Giữ cả hai.
- Ở `tight_n50` và `tight_n20_x5`, một số lượt SA/ILS thấp hơn Greedy vài request (tối đa 16 trên 1562): khi 4 lượt chạy song song, thứ tự `longest` không kịp chạy trong phần 1 s dành cho khởi tạo, còn Greedy có đủ 5 s.
- Ở `tight_n100`, một lượt chỉ vừa kịp xây lịch trong 5 s (HYB seed 5: 3260 so với Greedy 3383). Ngân sách 5 s là sát giới hạn cho 3500 request khi chạy song song bằng Python.
- Các lượt dừng theo đồng hồ trên laptop, nên chạy lại sẽ lệch vài request.
- Wilcoxon theo từng instance ở mục main chưa hiệu chỉnh đa kiểm định.

### Bộ v1 đo lại sau khi sửa solver

Vì code solver thay đổi, bộ 360 + 102 lượt cũ được chạy lại trên máy này vào `results/legacy/set1/main`, `repeats`, `cold_start`, `stress` (`python scripts/legacy/set1_verify_artifacts.py` đạt). Thứ hạng giữ nguyên: K trung bình ILS 199,6 (cũ 200,35), SA 199,1 (200,0), CP-LNS 195,1 (195,6), CP-SAT 193,1 (193,4), MILP 192,6 (192,7), Greedy 192,5 (192,5). Hai bộ số đo trên hai máy khác nhau (laptop Windows và máy chủ Linux), nên không dùng chênh lệch để đánh giá thay đổi code.

## 9. Bộ 3: dẫn xuất từ trường thật, và ablation đo lại

`benchmarks/xhstt.py` chuyển năm trường trong XHSTT-2014 (BR-SA-00, BR-SM-00, BR-SN-00, FI-WP-06, FI-MP-06) thành 18 instance trong `data/legacy/set3_xhstt/`. Quy tắc chuyển đổi nằm trong docstring của script và trong tệp meta của từng instance. Đây là dữ liệu dẫn xuất, không so được với chi phí XHSTT; nhóm giáo viên của biến thể `pool3` là giả định.

Đo cùng giao thức main (810 lượt, không có lượt không hợp lệ): [results/legacy/set3/summary.md](../results/legacy/set3/summary.md). Các instance này dễ hơn bộ 2: ILS, HYB và CP-SAT đạt cận trên 17/18 bộ.

Ablation HYB đo lại trên mã hiện tại bằng `scripts/legacy/set2_ablation.py`: [results/legacy/set2_ablation/summary.json](../results/legacy/set2_ablation/summary.json). Các con số ablation ở mục 8 là của mã trước khi sửa lỗi.
