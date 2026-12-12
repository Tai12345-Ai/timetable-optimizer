# Dữ liệu ngoài: nguồn gốc, cách tải và giới hạn sử dụng

## 1. Các bản gốc đã có trong dự án

Hai archive được tải trực tiếp từ máy chủ chính thức của High School Timetabling Project, University of Twente. Tải thành công ngày 2026-11-30; không chạy mã từ archive. Số instance dưới đây được đếm từ XML đã tải, rồi đối chiếu trang nguồn.

| Bộ dữ liệu | Số instance quan sát | Dung lượng ZIP | Trang chính thức |
|---|---:|---:|---|
| XHSTT-2014A | 9 | 126.444 byte | <https://www.utwente.nl/en/eemcs/dmmp/hstt/archives/XHSTT-2014A/> |
| XHSTT-2014 | 25 | 575.469 byte | <https://www.utwente.nl/en/eemcs/dmmp/hstt/archives/XHSTT-2014/> |

SHA-256 của byte ZIP đã tải:

```text
XHSTT-2014A.zip
f2f211e815866c8bdad7102447757fb9bfe991b6e9266eef49467e533f672d70

XHSTT-2014.zip
b8ab5d4fcea17be528a90cfaa41132e07f94710e50933e0f491d3f7e987db2ed
```

Đây là checksum ghi nhận tại máy tải, giúp xác định và kiểm tra lại đúng các byte đang dùng. Không trình bày nó như checksum có chữ ký do tác giả công bố.

| Đường dẫn | Nội dung |
|---|---|
| `data/external/archives/` | Hai ZIP gốc giữ nguyên |
| `data/external/extracted/` | XML giải nén và receipt từng thành viên |
| `data/external/receipts/XHSTT-2014A.json` | URL, thời gian tải, HTTP metadata, SHA-256 và kiểm kê 9 instance |
| `data/external/receipts/XHSTT-2014.json` | Thông tin tương tự cho 25 instance |
| `data/external/manifest.json` | Manifest tổng hợp |

Metadata tác giả và ràng buộc gốc được giữ trong XML. Khi dùng dữ liệu trong nghiên cứu, trích nguồn dự án XHSTT và bài Post và cộng sự (2014) trong `docs/references.bib`.

## 2. Chạy lại công cụ tải

Từ thư mục gốc dự án:

```bash
python scripts/fetch_external_data.py --list
python scripts/fetch_external_data.py --dataset all --extract --timeout 20
```

Lệnh thứ nhất chỉ in catalog, không truy cập mạng. Lệnh thứ hai dùng thư viện chuẩn Python, kiểm checksum của bản đã có nếu receipt khớp; nếu chưa có thì tải từ đúng URL chính thức. Chỉ dùng `--force` khi chủ đích muốn lấy lại bản đang được máy chủ cung cấp. Một lần tải mới có thể cho byte khác; receipt ghi lại điều đã quan sát.

Các URL ZIP:

- <https://www.utwente.nl/en/eemcs/dmmp/hstt/archives/XHSTT-2014A/XHSTT-2014A.zip>
- <https://www.utwente.nl/en/eemcs/dmmp/hstt/archives/XHSTT-2014/XHSTT-2014.zip>

Công cụ chỉ chấp nhận HTTPS và redirect cùng host chính thức. ZIP được kiểm đường dẫn, symlink, thành viên đặc biệt, mã hóa, số lượng tệp và kích thước giải nén trước khi ghi vào thư mục tạm mới. Không dùng `extractall()` lên một archive chưa kiểm tra và không đặt quyền thực thi theo archive. Nếu lỗi mạng/định dạng/giới hạn xảy ra, receipt ghi `FAILED` và lý do; công cụ không đổi sang proxy, host thay thế hay thực thi script tải từ ngoài.

Phần XML chỉ đếm entities/ràng buộc và ghi metadata. Nó không đánh giá một lịch bằng HSEval, không suy tính khả thi và không giải bài toán XHSTT.

## 3. Kiểm kê XHSTT-2014A và sự khác nhau với Topic8

Bảng trích từ receipt/byte XML đã tải:

| Instance | Số time | Số event | Kiểu tài nguyên thấy trong XML | Điểm cần lưu ý khi chuyển đổi |
|---|---:|---:|---|---|
| ArtificialAbramson15_XHSTT2014A | 30 | 450 | Class, Teacher, Room | Thêm tài nguyên phòng; horizon 30 khác 60 |
| ArtificialAll11_XHSTT2014A | 121 | 1.331 | Class, Teacher, Room | Horizon vượt 60; có phòng |
| ArtificialAll15_XHSTT2014A | 225 | 3.375 | Class, Teacher, Room | Horizon vượt 60; có phòng |
| Artificialhdtt4_XHSTT2014A | 30 | 59 | Class, Teacher, Room | Có event dài hơn 1; phòng và horizon khác |
| Artificialhdtt5_XHSTT2014A | 30 | 88 | Class, Teacher, Room | Có event dài hơn 1; phòng và horizon khác |
| Artificialhdtt6_XHSTT2014A | 30 | 125 | Class, Teacher, Room | Có event dài hơn 1; phòng và horizon khác |
| Artificialhdtt7_XHSTT2014A | 30 | 154 | Class, Teacher, Room | Có event dài hơn 1; phòng và horizon khác |
| Artificialhdtt8_XHSTT2014A | 30 | 197 | Class, Teacher, Room | Có event dài hơn 1; phòng và horizon khác |
| ArtificialSudoku4x4_XHSTT2011A | 4 | 16 | Class, Teacher, Room | Có role chưa gán và các ràng buộc prefer/assign resource; tên ID gốc chứa 2011A |

Không đổi tên Sudoku để ép khớp tên archive: ID trong XML là nguồn quyết định. Các archive được tổ chức theo phiên bản bộ dữ liệu, không buộc mọi ID phải chứa cùng năm.

Trong XHSTT-2014, cấu trúc còn đa dạng hơn: có instance dùng Student thay cho Class; có giáo viên/phòng chưa gán; có SplitEvents, PreferTimes, AvoidUnavailableTimes, LinkEvents, SpreadEvents và các ràng buộc tải. Ví dụ AU-SA-96 có 60 time nhưng vẫn chứa nhiều quy tắc và role mà mô hình Topic8 không hỗ trợ. Chỉ trùng con số 60 không đủ để coi dữ liệu tương đương.

## 4. Vì sao không kèm bộ chuyển đổi tùy tiện?

[Tutorial chính thức XHSTT](https://www.utwente.nl/en/eemcs/dmmp/hstt/tutorial/) mô tả event có thể là một tiết/buổi nguyên khối, hoặc tổng số tiết phải chia thành các event con. Resource có role và có thể là giáo viên, lớp, nhóm học sinh hay phòng. Mục tiêu XHSTT được phân theo chi phí vi phạm cứng và chi phí mềm, trong khi Topic8 chỉ đếm số yêu cầu được xếp hoàn chỉnh.

Các thao tác dưới đây đều thay đổi bài toán:

- Bỏ phòng hoặc nhóm học sinh: bỏ một loại xung đột.
- Đổi horizon 30 thành 60: tăng dung lượng thời gian.
- Tách một event dài thành nhiều yêu cầu có điểm 1: thay đổi cả semantics lẫn mục tiêu đếm.
- Gộp nhiều event vào một lớp–môn: có thể thay đổi thời lượng liên tiếp, giáo viên và quan hệ xung đột.
- Bỏ ràng buộc mềm/cứng chưa hiểu: làm mất chuẩn đánh giá của benchmark gốc.

Vì vậy phiên bản này **không cung cấp `convert_xhstt.py`** và không chạy sáu solver Topic8 trên những XML gốc. Không có bảng điểm tự tạo rồi đặt tên là “kết quả XHSTT chính thức”.

Nếu phát triển converter sau này, cần whitelist một tập con thật sự hỗ trợ: mỗi event đúng một lớp, đúng một giáo viên cố định, thời lượng nguyên khối được xác định rõ, không có ràng buộc bổ sung bị bỏ qua, và biểu diễn thời gian tương đương. Nếu không kiểm chứng được một điều kiện thì phải dừng với lý do. Mọi thay đổi có chủ ý phải xuất một bộ riêng có nhãn **derived_from_XHSTT_not_official**, kèm mapping ID, hash nguồn, quy tắc chuyển đổi và bản mô tả semantics. Không so sánh điểm của bộ dẫn xuất với bảng HSEval gốc.

## 5. Những nơi lấy thêm code và dữ liệu

| Nguồn | Có gì đã xác minh | Cách dùng đúng phạm vi |
|---|---|---|
| [GOAL, trang tác giả](https://professor.ufop.br/george/timetabling-solver) | Link source C/C++, runnable và instances XHSTT | Tham khảo SA–ILS; muốn benchmark GOAL phải dùng mô hình/đánh giá XHSTT |
| [CB-CTT, repo tác giả](https://github.com/iolab-uniud/cb-ctt) | `src/`, `instances/`, HC+SA; EasyLocal++3; LICENSE.txt CC BY 4.0 | Học lân cận và thiết kế thí nghiệm; CB-CTT/UD2 có phòng/curricula/phạt mềm |
| [FET, nguồn chính thức](https://lalescu.ro/liviu/fet/download.html) | Mã C++ được phát hành cùng phần mềm | Đọc recursive swapping; FET không nhận trực tiếp schema Topic8 |
| [ALNS, repo chính thức](https://github.com/N-Wouda/ALNS) | Framework Python MIT và các ví dụ | Cần tự viết state/objective/destroy/repair theo bài mình |
| [OR-Tools, ví dụ chính thức](https://github.com/google/or-tools/blob/stable/examples/python/flexible_job_shop_sat.py) | Code optional interval/tài nguyên thay thế | Điều chỉnh thành chọn giáo viên và yêu cầu có thể bỏ |

Các phần mềm trên không được tải rồi chạy tự động bởi `fetch_external_data.py`. Dữ liệu thực nghiệm chính của bản Topic8 hiện tại là bộ tổng hợp có seed/manifest trong `data/legacy/set1_synthetic/`, đúng schema và đúng mục tiêu của đề.
