# Câu hỏi bảo vệ bài tập lớn Chủ đề 8

Tài liệu này bám vào mã nguồn trong dự án. Các câu trả lời về chất lượng thuật toán phải đi kèm log thực nghiệm thực tế; không suy ra thứ hạng chỉ từ tên phương pháp. Phạm vi đề và vị trí các trang PDF đã được đối chiếu trong [source_review.md](source_review.md).

## 1. Chính xác nhóm đang tối ưu đại lượng nào?

Nhóm tối đa hóa **số cặp lớp–môn được xếp đủ thời lượng và được phân một giáo viên phù hợp**. Mỗi yêu cầu được xếp có giá trị 1, dù môn đó dài 2 hay 4 tiết. Nếu có `L` yêu cầu và xếp được `K`, hàm mục tiêu là `max K`, với `0 ≤ K ≤ L`.

Một phương án gồm giáo viên và tiết bắt đầu cho từng yêu cầu được chọn. Không có phòng học, tải tối đa của giáo viên, trọng số môn hay tiêu chí lịch đẹp trong bài cơ sở. Cân bằng tải chỉ có thể là một quy tắc chọn trong heuristic, không được thay thế hàm mục tiêu gốc. Đặc tả: đề project, trang PDF 25–27; mã chung: [core.py](../timetable/core.py).

## 2. Vì sao không bắt buộc xếp tất cả yêu cầu?

Đề yêu cầu tối đa số yêu cầu xếp được, nên có quyền bỏ một yêu cầu không phù hợp hoặc cạnh tranh tài nguyên quá mạnh. Trong CP, biến có mặt `y[r]` là Boolean và `sum(p[r,t]) = y[r]`. Trong MILP, tổng các biến phương án của một yêu cầu không vượt quá 1.

Nếu thay bằng “bằng 1” cho mọi yêu cầu, nhóm đã giải một bài khả thi khác: dữ liệu quá tải có thể vô nghiệm. Với mô hình hiện tại, lịch rỗng luôn khả thi. Vì vậy một báo cáo `INFEASIBLE` từ mô hình gốc cần được điều tra, thay vì kết luận rằng không xếp đủ toàn bộ là vô nghiệm.

## 3. Ràng buộc không học xuyên buổi có thực sự nằm trong đề không?

Đề mô tả 5 ngày, mỗi ngày 2 buổi, mỗi buổi 6 tiết nhưng không có câu cấm vượt ranh giới được phát biểu rõ. Dự án công khai ba chính sách:

| Chính sách | Quy tắc cho một khối liên tiếp |
|---|---|
| `session` | Nằm trọn trong một buổi 6 tiết; đây là mặc định |
| `day` | Nằm trọn trong một ngày 12 tiết |
| `week` | Chỉ cần nằm trong chỉ số 60 tiết của tuần |

`week` là một mô hình chỉ số liên tiếp, kể cả qua ranh giới buổi/ngày; không diễn giải nó thành lịch học thực tế không có nghỉ đêm. Mọi bảng kết quả phải ghi chính sách. Thời lượng quá dài so với chính sách làm yêu cầu đó không xếp được, không phải lỗi cú pháp. Chương trình cho phép đầu ra `K=0` để biểu diễn trường hợp không có yêu cầu nào xếp được.

Một ví dụ cho thấy đây là thay đổi bài toán: 12 môn, mỗi môn dài 4 tiết, cùng một lớp và một giáo viên. `session` chỉ xếp tối đa 10 môn vì mỗi buổi chứa được một môn; `week` xếp được cả 12 trong 48 tiết. Trường hợp này có kiểm thử tại [test_exact.py](../tests/test_exact.py).

## 4. Greedy cũng là heuristic, vậy tại sao có hai nhóm phương pháp?

Về phân loại, greedy đúng là một heuristic. Bài tập tách nó thành **heuristic xây dựng** để làm baseline, còn ILS và SA là phương pháp tiếp tục cải thiện/khám phá từ một lịch đang có.

Greedy trong dự án thử một portfolio thứ tự: ít giáo viên, thời lượng ngắn, áp lực nhu cầu, MRV trong một cửa sổ nhỏ và dài trước. Nó lấy lịch tốt nhất trong ngân sách thời gian, không có bảo đảm tối ưu chung. Đặt chỗ tính cả việc tạo khoảng trống và giữ thời gian của giáo viên khan hiếm. Vì mục tiêu là đếm yêu cầu, “môn dài trước luôn tốt hơn” là một kết luận sai; thứ tự dài trước chỉ là một biến thể được kiểm nghiệm. Xem [greedy.py](../timetable/solvers/greedy.py).

## 5. CP tránh trùng lịch bằng cách nào?

Mỗi yêu cầu có một thời điểm bắt đầu và một biến có mặt. Một optional interval gắn với lớp hoạt động khi yêu cầu được chọn. Mỗi giáo viên đủ chuyên môn có một optional interval khác, cùng start và duration; đúng một interval giáo viên có mặt nếu yêu cầu được chọn.

`NoOverlap` trên các interval của từng lớp và từng giáo viên bảo đảm không chồng lấn. Chỉ cho các thời điểm bắt đầu thuộc miền hợp lệ của chính sách. `allDifferent(start)` không thay thế được `NoOverlap`: hai môn bắt đầu khác nhau vẫn có thể chồng tiết khi dài hơn một tiết. Interval vắng mặt không chiếm tài nguyên. Xem [cp_sat.py](../timetable/solvers/cp_sat.py).

## 6. MILP khác mô hình CP ở đâu, và tại sao không dùng simplex thuần túy?

MILP tạo `x[r,t,s] ∈ {0,1}` cho từng cách chọn giáo viên đủ chuyên môn và tiết bắt đầu hợp lệ. Có ba nhóm tổng không vượt 1: mỗi yêu cầu, mỗi lớp–tiết, mỗi giáo viên–tiết. Mục tiêu là tổng các biến này.

CP biểu diễn khoảng thời gian trực tiếp và dùng ràng buộc lập lịch; MILP khai triển các phương án theo thời gian. Cả hai cùng giải một tập nghiệm hợp lệ và một mục tiêu, nhưng kích thước mô hình và cơ chế tìm kiếm khác nhau. MILP có thể cần nhiều biến hơn đáng kể. Nới biến về `[0,1]` là LP relaxation, có thể dùng cho cận nhưng nghiệm phân số không phải lịch. Code chọn SCIP, dự phòng CBC, và từ chối backend LP liên tục như GLOP. Xem [mip.py](../timetable/solvers/mip.py).

## 7. CP-SAT có phải “cứ chạy xong là tối ưu” không?

Không. Tính chính xác nói về khả năng chứng minh tối ưu khi tìm kiếm và cận đã đủ; nó không bảo đảm một lần chạy có giới hạn thời gian sẽ hoàn tất chứng minh.

| Trạng thái | Cách trình bày |
|---|---|
| `OPTIMAL` | Có chứng nhận tối ưu cho bài đầy đủ, hoặc nghiệm đã chạm một cận trên toàn cục hợp lệ |
| `FEASIBLE` | Có lịch hợp lệ, chưa chứng minh tối ưu toàn cục |
| `UNKNOWN` / `NOT_SOLVED` | Solver chưa trả được kết luận giải trong lần chạy; có thể trả lại incumbent đã biết |
| `BUILD_TIMEOUT` | Ngân sách hết trong lúc tạo mô hình; không được báo như đã hoàn tất tìm kiếm |
| `SKIPPED_MODEL_LIMIT` | Chủ động không dựng mô hình vượt giới hạn kích thước |
| Lỗi mô hình/backend/phụ thuộc | Báo rõ lỗi; không coi lịch rỗng dự phòng là một lần giải thành công |

CP-SAT trong dự án đặt gap tuyệt đối và tương đối bằng 0. CP/MILP mặc định khởi tạo một lịch greedy khả thi để làm hint, gồm một lượt greedy trọn vẹn, các thứ tự sau trong `min(1 giây, 20% tổng thời gian)`. Thời gian này nằm trong ngân sách đã công bố. Hint hỗ trợ có incumbent sớm, không phải ràng buộc cố định giáo viên/thời gian. Khi dùng CP làm bộ sửa LNS, trạng thái tối ưu của bài con được giữ riêng; kết quả sửa không tự được gắn `OPTIMAL` cho bài đầy đủ.

## 8. Với bài tối đa hóa, cận trên và cận dưới nằm phía nào?

Nếu lịch tốt nhất có `K` và optimum chưa biết là `K*`, thì `K ≤ K*`. Một cận lạc quan toàn cục `U` thỏa `K* ≤ U`. Do đó:

```text
K ≤ K* ≤ U
```

Khi `K=U`, đã chứng minh tối ưu. Cận dung lượng dùng chung của dự án bỏ qua một số xung đột: với từng lớp, đếm số yêu cầu ngắn nhất có thể chứa trong 60 tiết; đồng thời gộp tổng thời gian của tất cả giáo viên. Bỏ ràng buộc chỉ có thể làm số yêu cầu tối đa tăng lên, nên đây là cận trên hợp lệ. Nó có thể lỏng do ranh giới buổi và thiếu chuyên môn.

Nếu báo khoảng cách theo cận, có thể dùng `(U-K)/max(1,U)` và ghi rõ mẫu số. Nếu chưa biết `K*`, không gọi khoảng cách đến BKS là khoảng cách đến optimum. Cận từ CP/MILP toàn cục có thể chặt hơn cận dung lượng.

## 9. Vì sao một kết quả Greedy hoặc ILS có thể mang trạng thái OPTIMAL?

Heuristic tự nó không chứng minh không còn nghiệm tốt hơn. Tuy nhiên một **chứng nhận độc lập** có thể xác nhận lời giải mà heuristic tình cờ tìm được. Chẳng hạn xếp đủ `L` yêu cầu thì không thể có hơn `L`; hoặc lịch có `K` đúng bằng cận dung lượng toàn cục `U`.

Trong các trường hợp đó, trạng thái `OPTIMAL` xuất phát từ khép cận, không phải một định lý rằng greedy luôn tối ưu. Khi chưa khép cận, các phương pháp heuristic chỉ được báo `FEASIBLE`. Không suy ra chất lượng chung từ test mẫu vốn xếp đủ được 12 yêu cầu.

## 10. ILS của nhóm làm gì nhiều hơn việc đổi chỗ ngẫu nhiên?

ILS bắt đầu bằng lịch tham lam, rồi dùng chèn yêu cầu đang thiếu, chuỗi đẩy chỗ có giới hạn và destroy–repair. Khi một yêu cầu cần chỗ đang bị chiếm, bộ sửa thử chuyển các yêu cầu chắn sang thời gian hoặc giáo viên khác. Nếu chuỗi sửa thất bại hoặc hết thời gian, nó hoàn tác chính xác trạng thái cũ.

Giới hạn độ sâu, số nút và số ứng viên giữ thời gian tìm kiếm hữu hạn. Vì thế không tìm thấy một phép chèn không chứng minh yêu cầu đó bất khả thi. ILS có bước bằng điểm, perturbation và restart để thoát vùng không cải thiện; luôn giữ riêng lịch tốt nhất. Tất cả lịch được giữ đều khả thi. Xem [ils.py](../timetable/solvers/ils.py).

## 11. SA có thật sự đi qua lời giải kém hơn không?

Có. Lân cận của SA bao gồm thao tác bỏ một yêu cầu mà không lập tức chèn lại, nên số yêu cầu thực sự có thể giảm. Nếu `Δ = K_new - K_current < 0`, xác suất chấp nhận là `exp(Δ/temperature)`. Nếu `Δ ≥ 0`, chấp nhận.

Nhiệt độ mặc định được suy từ xác suất chấp nhận giảm một yêu cầu: đầu quá trình là 0,70, cuối là 0,01. Quá trình làm nguội theo phần thời gian tìm kiếm đã dùng. Đây là tham số thiết kế, không phải kết quả thực nghiệm hay bảo đảm hội tụ trong ngân sách hữu hạn. SA giữ riêng lịch tốt nhất; việc trạng thái hiện tại giảm điểm không làm mất incumbent. Code không cho phép xung đột cứng rồi trả một nghiệm sai. Xem [sa.py](../timetable/solvers/sa.py).

## 12. Vì sao LNS phải đưa cả yêu cầu chưa xếp vào bài sửa?

Nếu chỉ đổi vị trí của các yêu cầu đã xếp mà không thêm yêu cầu đang thiếu, số lượng có thể giữ nguyên mãi. LNS chọn một phần lịch để mở lại, cộng thêm yêu cầu chưa xếp, rồi dùng CP-SAT sửa. Những gán ngoài lân cận được cố định.

Dự án có toán tử random, theo lớp, theo giáo viên và theo tập yêu cầu đang chắn một vị trí. Trọng số chọn toán tử được cập nhật theo kết quả sửa. LNS chấp nhận một số cách bố trí bằng điểm để đổi cấu trúc, đồng thời giữ lịch tốt nhất.

Một bài sửa tối ưu có thể chỉ tốt nhất khi phần còn lại bị cố định. Cận của nó không phải cận toàn cục. Code chỉ chuyển cận CP sang kết quả tổng khi bài sửa thực sự đã mở toàn bộ bài; các lần sửa thông thường dùng cận toàn cục đã biết từ trước. Xem [lns.py](../timetable/solvers/lns.py).

## 13. Vì sao không tải XHSTT hoặc ITC rồi tuyên bố đã giải cùng benchmark?

Các bộ đó có thể cố định giáo viên, có phòng, curricula chồng nhau, chia một môn thành nhiều buổi, lịch nhiều tuần hoặc mục tiêu phạt mềm. Thay thời gian thành 60 tiết, bỏ phòng và đổi mục tiêu sẽ tạo bài khác. Không được mang BKS hay chứng nhận optimum của bài gốc sang bản đã đổi.

Bộ chính của dự án được sinh theo đúng định dạng Chủ đề 8 và ghi là dữ liệu tổng hợp. Dữ liệu công khai bên ngoài là nguồn nghiên cứu/track bổ sung, phải giữ thông tin nguồn và công bố quy tắc chuyển đổi. Một instance được dựng từ lịch xếp đủ mọi yêu cầu có optimum bằng số yêu cầu; một instance ngẫu nhiên hoặc quá tải không tự có optimum đã biết. Xem [source_review.md](source_review.md), nguồn benchmark trong tài liệu tham khảo và [generator.py](../timetable/generator.py).

## 14. Nhóm so sánh công bằng các phương pháp như thế nào?

Cần cùng input, chính sách, mục tiêu, validator, ngân sách thời gian và cấu hình máy. Thời gian khởi tạo greedy của ILS/SA/LNS và thời gian dựng mô hình CP/MILP đều được tính trong lần giải. Mặc định CP dùng một worker và MILP một thread; nếu đổi số worker thì phải ghi riêng.

Báo `K`, tỷ lệ `K/L`, thời gian, trạng thái, cận toàn cục, tính hợp lệ và seed. Với phương pháp ngẫu nhiên, dùng nhiều seed rồi thống kê trung bình/độ lệch/best; tách seed tinh chỉnh khỏi seed đánh giá. Greedy không ngẫu nhiên nên lặp seed không tạo những mẫu độc lập. Ghi rõ các lần skip/timeout/lỗi, không âm thầm loại chúng để nâng điểm trung bình. Baseline CP/MILP mặc định dùng greedy hint và đã tính chi phí đó; `info.initialization`, `seed_objective`, `seed_wall_time` ghi rõ cách khởi tạo. So sánh cold start bằng `warm_start=False` trong API (CLI: `--cold-start`), giữ cùng ngân sách tổng và ghi thành kịch bản ablation riêng.

Không nói “CP luôn thắng” hay “heuristic luôn nhanh hơn” từ một vài test dễ. Muốn kết luận phải xem loại dữ liệu quá tải, số lựa chọn giáo viên, thời lượng và kích thước mà thử nghiệm đã bao phủ.

## 15. Dự án có dùng GPU không, và cùng seed có tái lập y hệt không?

Các solver được hiện thực ở đây chạy trên CPU; không có pipeline CUDA/GPU. `workers` của CP-SAT điều khiển tìm kiếm trên CPU, không kích hoạt GPU. Tăng số worker có thể thay đổi cả thời gian lẫn đường tìm kiếm, nên không dùng kết quả đó như cùng cấu hình một worker.

Seed cố định tái lập các lựa chọn ngẫu nhiên, nhưng giới hạn wall time và lịch chạy của hệ điều hành vẫn có thể làm số vòng lặp khác nhau giữa hai máy hoặc hai lần chạy. Cần lưu phiên bản Python/OR-Tools, CPU, số worker, chính sách, thời gian và dữ liệu đầu vào. Không hứa cùng seed tạo kết quả giống hệt ở mọi môi trường.

Để bảo vệ tính đúng, dự án có oracle độc lập cho trường hợp mỗi yêu cầu chiếm cả tuần: duyệt bỏ/chọn yêu cầu và chọn giáo viên, kiểm tra tối đa một yêu cầu trên mỗi lớp và giáo viên. CP và MILP được đối chiếu với optimum này trên các instance nhỏ; ngoài ra có kiểm tra ranh giới buổi, thiếu giáo viên, thời lượng không vừa, cận của bài sửa và bộ kiểm tra lịch độc lập. Các kiểm thử tính đúng hỗ trợ kết luận mô hình/code, không thay thế benchmark hiệu năng.

## Bằng chứng nên mở khi trả lời

- Phát biểu đề và chính sách thời gian đang chạy.
- Một file input, output theo chuẩn đề và kết quả validator độc lập.
- Mô hình CP hoặc MILP tương ứng đúng dữ liệu đó.
- JSON ghi `status`, `bound`, `wall_time`, seed, thông tin solver và trace.
- Bảng benchmark thật, kèm các trường hợp lỗi/skip/timeout và thông tin môi trường.

Không dùng một đoạn lịch nhìn đẹp làm bằng chứng cho tính tối ưu. Không dùng số liệu ví dụ trong thuyết minh như số đã đo trên máy.
