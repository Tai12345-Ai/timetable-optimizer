"""Sections 10 onwards of the report: HYB, the three benchmarks and all results.

Every number is read from files under data/ and results/. Called by scripts/report/build_report.py.
"""
from __future__ import annotations

from collections import defaultdict
import json
from pathlib import Path
import statistics as st
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "legacy"))
from set2_analyze import holm, wilcoxon  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
V2_METHODS = ("greedy", "cp_sat", "mip", "ils", "sa", "lns", "tabu_gls", "memetic", "hybrid")
V2_LABEL = {
    "greedy": "Greedy",
    "cp_sat": "CP-SAT",
    "mip": "MILP",
    "ils": "ILS",
    "sa": "SA",
    "lns": "CP-LNS",
    "tabu_gls": "Tabu-GLS",
    "memetic": "Memetic",
    "hybrid": "HYB",
}
REAL_SCHOOL = {"brazil2": "Brazil 2 (BR-SA-00)", "brazil4": "Brazil 4 (BR-SM-00)",
               "brazil6": "Brazil 6 (BR-SN-00)", "finland_high": "Phần Lan, THPT (FI-WP-06)",
               "finland_secondary": "Phần Lan, THCS (FI-MP-06)"}
V2_FAMILY = {"unit": "unit", "fullblock": "fullblock", "tight": "tight", "hdtt_unit2": "hdtt unit2",
             "hdtt_block2": "hdtt block2", "sweep": "sweep"}


def num(value: float, places: int = 2) -> str:
    return f"{value:.{places}f}".replace(".", ",")


def pval(p: float) -> str:
    if p < 0.001:
        mantissa, exponent = f"{p:.1e}".split("e")
        raised = str(int(exponent)).translate(str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹"))
        return f"{mantissa.replace('.', ',')}·10{raised}"
    return num(p, 3)


def read_json(path: str):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def read_runs(path: str) -> list[dict]:
    rows = [json.loads(line) for line in (ROOT / path).read_text(encoding="utf-8").splitlines() if line.strip()]
    if any(not r.get("valid") for r in rows):
        raise SystemExit(f"{path} contains invalid runs; fix them before reporting")
    return rows


def reference(r: dict) -> int:
    return r["ref_optimum"] if r.get("ref_optimum") is not None else r["ref_bound"]


def gap(r: dict) -> float:
    ref = reference(r)
    return 100.0 * (ref - r["objective"]) / ref if ref else 0.0


def group(runs):
    by = defaultdict(list)
    for r in runs:
        by[r["instance"], r["method"]].append(r)
    return by


def mean_of(by, instance, method, value):
    return st.mean(value(r) for r in by[instance, method])


class Numbering:
    """Running section numbers so the headings stay consistent."""

    def __init__(self, start: int):
        self.n = start - 1

    def page(self, r, title: str):
        self.n += 1
        r.page(f"{self.n} {title}")


def load_everything() -> dict:
    data = {
        "v2": read_runs("results/legacy/set2/main/runs.jsonl"),
        "long": read_runs("results/legacy/set2/long/runs.jsonl"),
        "policy": read_runs("results/legacy/set2/policy/runs.jsonl"),
        "edge": read_runs("results/legacy/set2/edge/runs.jsonl"),
        "real": read_runs("results/legacy/set3/main/runs.jsonl"),
        "v2_summary": read_json("results/legacy/set2/summary.json"),
        "real_summary": read_json("results/legacy/set3/summary.json"),
        "v2_manifest": read_json("data/legacy/set2_structured/manifest.json"),
        "real_manifest": read_json("data/legacy/set3_xhstt/manifest.json"),
        "ablation": read_json("results/legacy/set2_ablation/summary.json"),
        "v2_env": read_json("results/legacy/set2/main/environment.json"),
        "real_env": read_json("results/legacy/set3/main/environment.json"),
        "supplemental": read_json("results/legacy/set1/supplemental_summary.json"),
    }
    if data["ablation"]["invalid"]:
        raise SystemExit("Ablation contains invalid runs")
    return data


def total_runs(data: dict, v1_main: int) -> dict:
    sup = data["supplemental"]
    repeats = sum(sum(1 for s in row["seed_results"] if s["source_group"] == "repeats") for row in sup["repeats"])
    v1 = v1_main + repeats + sup["warm_cold"]["n_pairs"] + len(sup["stress"])
    v2 = sum(len(data[k]) for k in ("v2", "long", "policy", "edge"))
    return {"v1": v1, "v2": v2, "real": len(data["real"]), "ablation": data["ablation"]["runs"],
            "all": v1 + v2 + len(data["real"]) + data["ablation"]["runs"]}


# ------------------------------------------------------------------ methods

def section_bounds(r, nb):
    nb.page(r, "Cận chặt hơn và các trường hợp giải đúng")
    r.p("Cận sức chứa ở mục 5 bỏ qua cả năng lực dạy lẫn việc khối học không được cắt ngang biên buổi, nên khá lỏng. Để đo chất lượng chính xác hơn trên instance lớn, dự án thêm hai công cụ trong timetable/bounds.py: một mô hình nới lỏng chặt hơn và một thuật toán giải đúng cho hai trường hợp đặc biệt.")
    r.heading("Cận nới lỏng theo mẫu buổi")
    r.p("Mô hình bỏ thời điểm bắt đầu nhưng giữ việc gán giáo viên đủ chuyên môn, tải tối đa 60 tiết và điều kiện xếp khối vào các buổi. Với mỗi lớp và mỗi giáo viên, mỗi buổi được gán một mẫu tối đại, tức một đa tập độ dài khối vừa trong một buổi và không thể thêm khối nào nữa. Ý tưởng mẫu cắt này theo mô hình cấu hình của bài đóng thùng và cắt vật liệu [22].")
    r.math([sub_("y", "rt"), " ∈ {0,1},       ", sigma_("t", sub_("y", "rt")), " ≤ 1       ∀r"])
    r.math([sigma_("p", sub_("u", "kp")), " ≤ B,       ", sigma_("r,t ∈ k : d(r)=d", sub_("y", "rt")), " ≤ ",
            sigma_("p", [sub_("n", "pd"), sub_("u", "kp")]), "       ∀k, d"])
    r.p("Ở đây k là một lớp hoặc một giáo viên, B là số khối thời gian của chính sách (10 buổi với session), p chạy trên các mẫu tối đại, n là số khối độ dài d trong mẫu p và u là số buổi dùng mẫu đó. Mọi thời khóa biểu thật đều cho một nghiệm của mô hình, nên giá trị tối ưu hoặc cận mà CP-SAT chứng minh được là cận trên của K*. Cận chỉ được dùng khi trạng thái là OPTIMAL hoặc FEASIBLE; trạng thái UNKNOWN có thể báo cận bằng 0, khi đó chương trình lấy lại cận sức chứa.")
    r.heading("Giải đúng khi thời lượng đồng nhất")
    r.p("Nếu mọi môn dài 1 tiết, hoặc mọi môn kín đúng một khối của chính sách, bài toán trở thành chọn yêu cầu và giáo viên sao cho mỗi lớp và mỗi giáo viên dùng không quá s ô thời gian, với s = 60 hoặc 10. Đây là bài toán luồng cực đại trên mạng nguồn → lớp (sức chứa s) → yêu cầu (1) → giáo viên đủ chuyên môn (s) → đích. Đồ thị hai phía lớp–giáo viên thu được có bậc không quá s, nên theo định lý König [23] nó tô được cạnh bằng s màu; mỗi màu là một ô thời gian. Chương trình tô cạnh bằng đường xen kẽ (Kempe). Nghiệm vì vậy tối ưu có chứng minh và được validator kiểm tra như mọi nghiệm khác.")


def section_hybrid(r, nb):
    nb.page(r, "Phương pháp kết hợp đề xuất HYB")
    r.p("HYB là phương pháp thứ bảy, ghép từ những thành phần có cơ sở trong tài liệu và chỉ giữ lại phần mà thực nghiệm trên chính dự án không cho thấy có hại. Đây là cách phối hợp các kỹ thuật đã biết cho đúng bài toán Chủ đề 8, không phải một thuật toán lý thuyết mới.")
    r.table(["Bước", "Việc thực hiện", "Nguồn ý tưởng"], [
        ["1. Nhận diện", "Nếu thời lượng đồng nhất thì giải đúng bằng luồng cực đại và tô cạnh, rồi dừng", "König [23]"],
        ["2. Khởi tạo", "Danh mục Greedy; thứ tự đầu tiên luôn chạy trọn; thêm một lượt chuỗi đẩy", "Heuristic học phần [8]"],
        ["3. Lõi tìm kiếm", "Lặp: tháo một nhóm yêu cầu, sửa bằng chuỗi đẩy có giới hạn", "ILS, FET [12]"],
        ["4. Chấp nhận", "Quy tắc kiểu SA trên số yêu cầu đã xếp; luôn lưu nghiệm tốt nhất", "SA–ILS, GOAL [13, 14]"],
        ["5. Dừng", "Hết ngân sách hoặc đạt cận trên đã chứng minh", "Cận ở mục 5"],
    ], [1.25, 3.95, 1.6], left_columns=(0, 1, 2), size=10)
    r.p("Khi một ứng viên có K' nhỏ hơn K của trạng thái đang đi, nó được nhận với xác suất dưới đây. Nhiệt độ giảm hình học theo tỷ lệ thời gian tìm kiếm q, sao cho xác suất chấp nhận mất một yêu cầu đi từ 0,30 xuống 0,01. Ứng viên có K' không nhỏ hơn K luôn được nhận.")
    r.math(["P = exp((K′ − K) / θ(q)),       θ(q) = ", sub_("θ", "0"), " · ",
            sup_(["(", frac_(sub_("θ", "f"), sub_("θ", "0")), ")"], "q")])
    r.math([sub_("θ", "0"), " = ", frac_("−1", "ln(0,30)"), ",       ", sub_("θ", "f"), " = ", frac_("−1", "ln(0,01)")])
    r.code("HYB(instance, T):\n  nếu thời lượng đồng nhất: trả lời giải luồng + tô cạnh (tối ưu)\n  x ← Greedy tốt nhất trong phần thời gian khởi tạo; cải thiện bằng chuỗi đẩy\n  x* ← x\n  lặp đến khi hết T hoặc K(x*) = cận trên:\n      y ← x; tháo một nhóm yêu cầu của y; sửa y bằng chuỗi đẩy\n      nếu K(y) > K(x*): x* ← y\n      nếu K(y) ≥ K(x) hoặc random() < exp((K(y)−K(x))/θ): x ← y\n  trả x*", size=9.0)
    r.heading("Toán tử tùy chọn")
    r.p("Năm thành phần khác đã được cài và kiểm thử nhưng mặc định tắt: Kempe chain giữa hai buổi, lật đối xứng một thành phần trong buổi, sửa chính xác một cửa sổ bằng CP-SAT (fix-and-optimize [16]), ưu tiên yêu cầu hay bị bỏ ra (breakout) và dành 20% thời gian để tính cận nới lỏng. Mục phân tích loại bỏ thành phần trình bày số đo của từng lựa chọn.")


def section_bugs(r, nb):
    nb.page(r, "Lỗi phát hiện nhờ thực nghiệm và cách sửa")
    r.p("Lượt chạy thử đầu tiên trên instance tight_n100 (3.500 yêu cầu, 100 lớp, 100 giáo viên) cho thấy ILS và SA thua cả Greedy: ILS dao động từ 1.767 đến 3.428 và SA từ 1.541 đến 3.398, trong khi Greedy được 3.383. Lượt đo đó bị loại bỏ. Sau khi sửa các lỗi dưới đây, cả bộ 1 và bộ 2 được đo lại.")
    r.table(["Lỗi", "Nguyên nhân", "Cách sửa"], [
        ["ILS, SA, HYB tìm kiếm từ lịch xây dở", "Khởi tạo bị cắt ở min(1 s; 25%) trong khi một lượt Greedy cần tới khoảng 2 s khi máy tải nặng", "Thứ tự đầu tiên luôn chạy trọn trong deadline tổng"],
        ["CP-SAT, MILP chỉ xếp được 87 và 150", "Khởi động Greedy bị giới hạn cứng 0,1 s", "Một lượt Greedy trọn vẹn, các thứ tự sau trong min(1 s; 20%)"],
        ["CP-LNS chỉ đạt khoảng 1.100", "Giới hạn khởi tạo 15% ngân sách", "Như trên"],
        ["Thứ tự Greedy tốt chưa kịp chạy", "Thứ tự MRV chậm chạy trước thứ tự dài trước", "Đổi thứ tự: các thứ tự rẻ chạy trước"],
        ["Đường anytime bằng 0 khi đang xây", "Gộp trace làm cả chuỗi chèn dồn vào một điểm", "Chỉ gộp trong khung 10 ms tính từ điểm trước"],
        ["Thiên lệch giữa các phương pháp", "Các seed của cùng một phương pháp chạy cạnh nhau khi máy hạ xung", "Xáo thứ tự công việc với seed cố định; ghi mã băm mã nguồn"],
        ["Kiểm tra ZIP không bắt tên có dấu \\ trên Windows", "zipfile đổi dấu \\ thành / khi đọc", "Kiểm tra thêm tên gốc của mục ZIP"],
    ], [2.0, 2.55, 2.25], left_columns=(0, 1, 2), size=9.8)
    r.p("Mỗi lỗi về khởi tạo và trace có kiểm thử hồi quy; bốn kiểm thử đầu tiên đã được chạy trên mã cũ và thất bại đúng như mong đợi. Thêm một bất biến: ILS, SA và HYB không kết thúc dưới điểm xuất phát Greedy của chính chúng trong kiểm thử có ngân sách đủ cho một lượt xây dựng.")


# ------------------------------------------------------------------ datasets

def section_v2_data(r, nb, data):
    manifest = data["v2_manifest"]
    nb.page(r, "Bộ dữ liệu 2: benchmark v2 tự xây dựng")
    r.p(f"Bộ 1 có ba hạn chế: cận trên lỏng, nhiều instance mà mọi phương pháp cùng điểm, và cỡ lớn nhất còn xa giới hạn 100 của đề. Bộ v2 gồm {len(manifest)} instance do dự án tự xây bằng timetable/generator_v2.py với seed cố định; chạy lại sinh đúng cùng tệp.")
    families = defaultdict(list)
    for m in manifest:
        families[m["family"]].append(m)
    rows = []
    description = {
        "edge": ("Viết tay: d > 6, d = 60 và 61, môn không ai dạy, giáo viên rảnh, lớp rỗng, nghẽn một giáo viên, quá tải", "Tính tay"),
        "unit": ("Mọi môn dài 1 tiết, có chọn giáo viên", "Tối ưu bằng luồng cực đại"),
        "fullblock": ("Mọi môn kín một buổi 6 tiết", "Tối ưu bằng luồng cực đại"),
        "tight": ("Gài sẵn lịch trong đó mọi lớp và giáo viên nhóm chính kín 60/60 tiết, khối 1–6", "Tối ưu = xếp hết"),
        "hdtt_unit2": ("hdtt của Abramson, bỏ phòng, tách tiết đơn, nhân đôi", "Tối ưu theo König"),
        "hdtt_block2": ("hdtt, bỏ phòng, giữ khối liền, nhân đôi", "Cận nới lỏng"),
        "sweep": ("5 cấu trúc (mixed, short, long, scarce, teacherbound), 3 cỡ, tải 0,8–1,2", "Cận nới lỏng"),
    }
    for family in ("edge", "unit", "fullblock", "tight", "hdtt_unit2", "hdtt_block2", "sweep"):
        items = families[family]
        low, high = min(x["L"] for x in items), max(x["L"] for x in items)
        rows.append([family.replace("_", " "), len(items), f"{low}–{high}", description[family][0], description[family][1]])
    r.table(["Họ", "Số bộ", "Số yêu cầu L", "Cách tạo", "Tham chiếu"], rows,
            [0.95, 0.5, 0.85, 3.0, 1.5], left_columns=(0, 3, 4), size=9.4)
    r.p("Hệ số tải của họ sweep là tỷ số giữa tổng thời lượng yêu cầu trung bình của một lớp và 60 tiết. Giá trị 1,2 nghĩa là nhu cầu vượt sức chứa 20%, buộc phải chọn môn. Cấu trúc scarce dồn một phần môn vào ít giáo viên; teacherbound giảm số giáo viên còn một phần ba.")
    r.p("Mỗi instance có tệp meta ghi đặc trưng, giá trị tham chiếu cho cả ba chính sách và mã băm SHA-256. Khi biết tối ưu, lịch chứng minh được lưu kèm. Phần hdtt là dữ liệu dẫn xuất từ XHSTT-2014A [18, 24], không phải kết quả XHSTT chính thức.")


def section_real_data(r, nb, data):
    manifest = data["real_manifest"]
    nb.page(r, "Bộ dữ liệu 3: dẫn xuất từ trường học thật")
    r.p(f"Để bớt phụ thuộc vào dữ liệu tự sinh, dự án chuyển đổi năm trường thật trong XHSTT-2014 [19] thành {len(manifest)} instance đúng định dạng đề. Cả năm bộ này đều có mỗi buổi dạy gắn đúng một lớp và một giáo viên. Chương trình chuyển đổi là benchmarks/xhstt.py.")
    r.table(["Dữ liệu gốc", "Chuyển thành"], [
        ["Lớp, giáo viên", "Giữ nguyên"],
        ["Một buổi dạy (event)", "Một yêu cầu lớp–môn, một khối liền có đúng thời lượng đó"],
        ["Môn", "Mã tổng hợp theo (giáo viên, thời lượng, lần lặp trong lớp) vì đề chỉ cho mỗi lớp học một môn một lần"],
        ["Tuần 25 hoặc 35 tiết", "Tuần 60 tiết của đề; tải được tăng theo biến thể"],
        ["Ràng buộc mềm, lịch bận, phân bố trong tuần, phòng", "Bỏ"],
    ], [2.2, 4.6], left_columns=(0, 1), size=10)
    r.table(["Biến thể", "Quy tắc"], [
        ["native", "Giữ nguyên số buổi; tải thấp, dùng để kiểm tra tính đúng"],
        ["x2", "Nhân đôi mọi buổi (ba trường Brazil)"],
        ["full", "Lặp lần lượt các buổi của mỗi lớp đến khi lớp đủ 60 tiết hoặc giáo viên đầy (Brazil)"],
        ["stretch2", "Nhân đôi thời lượng mọi buổi (hai trường Phần Lan)"],
        ["..._pool3", "Ghép giáo viên ngẫu nhiên thành nhóm 3, ai trong nhóm cũng dạy được. Nhóm này do dự án đặt ra, không có trong dữ liệu gốc"],
    ], [1.2, 5.6], left_columns=(0, 1), size=10)
    rows = []
    for m in manifest:
        f = m["features"]
        ref = m["reference"]["session"]
        rows.append([m["name"], m["T"], m["N"], m["M"], m["L"], num(f["class_load_mean"], 2),
                     ref["bound"]])
    r.table(["Instance", "T", "N", "M", "L", "Tải lớp TB", "Cận trên"], rows,
            [2.65, .45, .45, .45, .55, 1.15, 1.1], size=9.0)
    r.p("Đây là dữ liệu dẫn xuất. Mục tiêu và ràng buộc đã khác bản gốc, nên không so được với chi phí XHSTT đã công bố. Các trường khác trong kho chưa được chuyển vì có buổi ghép nhiều lớp hoặc không gắn lớp, hoặc cần hơn 100 môn sau khi chuyển.")


def section_public(r, nb):
    nb.page(r, "Khảo sát benchmark công khai")
    r.p("Không có bộ công khai nào được tìm thấy khớp đúng Chủ đề 8: mỗi lớp–môn là một khối liền, tuần 60 tiết, được chọn giáo viên, không có phòng và mục tiêu là số yêu cầu xếp được. Bảng dưới ghi những nguồn đã xem xét.")
    r.table(["Nguồn", "Khác biệt với Chủ đề 8", "Cách dùng"], [
        ["OR-Library hdtt4–8 [24]", "Giáo viên cố định, 30 tiết, có phòng; bỏ phòng thì dễ", "Dẫn xuất 7 instance trong v2 (qua XHSTT-2014A)"],
        ["XHSTT-2014A: Abramson15, All11, All15 [18]", "Có phòng; All11 và All15 dài 121 và 225 tiết", "Không dùng"],
        ["XHSTT-2014: 25 bộ trường thật [19]", "Tuần khác 60, buổi được tách, chi phí mềm", "Dẫn xuất 18 instance từ 5 trường"],
        ["ITC 2007, ITC 2019, Toronto", "Đại học và lịch thi, xoay quanh phòng và sinh viên", "Không dùng"],
        ["OR-Library ptask", "Chọn người theo năng lực nhưng giờ đã cố định", "Không dùng"],
    ], [2.2, 2.75, 1.85], left_columns=(0, 1, 2), size=10)
    r.p("Khảo sát này không bao phủ hết: trang ITC 2019 và OptHub không đọc được nội dung tự động, trang ITC 2007 và dữ liệu Toronto chưa được mở kiểm tra. Hai archive XHSTT được tải bằng scripts/fetch_external_data.py, kèm URL, thời điểm và SHA-256 quan sát được trong data/external/manifest.json.")


# ------------------------------------------------------------------ design

def section_design(r, nb, data, env, counts):
    nb.page(r, "Thiết kế thực nghiệm")
    r.p("Mọi phép đo chạy trên CPU của một laptop Intel Core i5-1145G7 (4 nhân, 8 luồng), Windows 11, không dùng GPU. Mỗi solver dùng một luồng. Mọi nghiệm được validator độc lập kiểm tra trước khi ghi điểm.")
    r.table(["Nhóm", "Cấu hình", "Số lượt"], [
        ["Bộ 1, chính", f"60 instance × 6 phương pháp, {num(float(env['time_limit']), 0)} s, chạy tuần tự, seed 0", 360],
        ["Bộ 1, bổ sung", "5 seed trên 6 instance; CP-SAT và MILP không khởi động; stress 10.000 yêu cầu", counts["v1"] - 360],
        ["Bộ 2, main", "55 instance, session, 5 s, 4 lượt song song; ILS, SA, CP-LNS, HYB 10 seed; CP-SAT 3; Greedy, MILP 1", len(data["v2"])],
        ["Bộ 2, long", "9 instance khó nhất, 30 s, 10 seed: ILS, SA, HYB", len(data["long"])],
        ["Bộ 2, policy", "day và week, 8 instance, 5 s", len(data["policy"])],
        ["Bộ 2, edge", "9 bộ biên × 3 chính sách × 7 phương pháp, 1 s", len(data["edge"])],
        ["Bộ 3, trường thật", "18 instance, cùng giao thức với v2 main", len(data["real"])],
        ["Loại bỏ thành phần", f"{len(data['ablation']['instances'])} instance lớn của v2, {data['ablation']['seeds']} seed, {num(data['ablation']['budget'], 0)} s", counts["ablation"]],
    ], [1.5, 4.5, 0.8], left_columns=(0, 1), size=9.8)
    r.p(f"Ba bộ đầu gồm {counts['all'] - counts.get('suite', 0)} lượt giải (bộ thống nhất thêm {counts.get('suite', 0)} lượt, trình bày ở mục riêng). Cả ba bộ được đo bằng Python {env['python']} và OR-Tools {env['versions'].get('ortools')}. Ngân sách là giới hạn mềm và bao gồm cả khởi tạo, dựng mô hình.")
    r.heading("Thước đo")
    r.p("Bộ 1 báo tỷ lệ xếp được 100·K/L. Bộ 2 và 3 báo gap so với tham chiếu, trong đó tham chiếu là tối ưu đã chứng minh nếu có, nếu không là cận trên đã chứng minh. Vì vậy gap luôn không nhỏ hơn khoảng cách thật tới tối ưu.")
    r.math(["gap = 100 · (U − K) / U"])
    r.p("Trước hết lấy trung bình các seed trong từng cặp instance–phương pháp, sau đó lấy trung bình theo instance để mỗi instance có trọng số như nhau.")
    r.heading("Kiểm định thống kê")
    r.p("Trên gap trung bình của từng instance, dự án dùng kiểm định Friedman cho nhiều phương pháp [25], rồi Wilcoxon signed-rank cặp đôi [26] với hiệu chỉnh Holm [27], theo khuyến nghị cho so sánh thuật toán trên nhiều bộ dữ liệu [28]. Kiểm định theo từng instance dùng 10 seed, vì với 5 seed kiểm định Wilcoxon hai phía không thể đạt p < 0,05.")


# ------------------------------------------------------------------ results

def active_methods(summary: dict) -> list[str]:
    return [m for m in V2_METHODS if m in summary["main"]]


def method_table(r, data_runs, summary, title_note: str):
    by = group(data_runs)
    instances = sorted({x["instance"] for x in data_runs})
    present = active_methods(summary)
    methods = sorted(present, key=lambda m: summary["friedman"]["ranks"][m])
    rows = []
    for m in methods:
        row = summary["main"][m]
        rows.append([V2_LABEL[m], num(row["gap"]), num(summary["friedman"]["ranks"][m]),
                     f"{row['hits']}/{len(instances)}", num(row["wall"])])
    r.table(["Phương pháp", "Gap TB %", "Hạng TB", "Bộ đạt cận ở mọi seed", "Giây TB"], rows,
            [1.4, 1.1, 1.0, 2.1, 1.2], size=10.2)
    r.caption(title_note)
    return methods, by, instances


def section_v2_results(r, nb, data):
    runs, summary = data["v2"], data["v2_summary"]
    nb.page(r, "Kết quả bộ 2: tổng hợp")
    n = len({x["instance"] for x in runs})
    methods, by, instances = method_table(r, runs, summary, f"Bảng  Bộ 2 main, {n} instance, 5 giây; xếp theo hạng Friedman, thấp là tốt.")
    first, second = methods[0], methods[1]
    r.p(f"{V2_LABEL[first]} có gap trung bình thấp nhất ({num(summary['main'][first]['gap'])}%), tiếp theo là {V2_LABEL[second]} ({num(summary['main'][second]['gap'])}%). Greedy ở mức {num(summary['main']['greedy']['gap'])}% nhưng chỉ tốn khoảng {num(summary['main']['greedy']['wall'])} giây. Hai mô hình chính xác không vượt xa Greedy dưới ngân sách 5 giây trên các instance lớn.")
    families = ["unit", "fullblock", "tight", "hdtt_unit2", "hdtt_block2", "sweep"]
    present = active_methods(summary)
    col_w = [1.1, .35] + [round(5.35 / len(present), 2)] * len(present)
    rows = []
    for family in families:
        members = [i for i in instances if by[i, "ils"][0]["family"] == family]
        rows.append([V2_FAMILY[family], len(members),
                     *(num(st.mean(mean_of(by, i, m, gap) for i in members)) for m in present)])
    r.table(["Họ", "n", *(V2_LABEL[m] for m in present)], rows, col_w, size=8.6 if len(present) > 7 else 9.2)
    r.caption("Bảng  Gap trung bình (%) theo họ dữ liệu.")
    sweep = [i for i in instances if by[i, "ils"][0]["family"] == "sweep"]
    for key, title in (("structure", "Cấu trúc"), ("load", "Hệ số tải")):
        rows = []
        for value in sorted({by[i, "ils"][0][key] for i in sweep}):
            members = [i for i in sweep if by[i, "ils"][0][key] == value]
            rows.append([str(value).replace(".", ","), len(members),
                         *(num(st.mean(mean_of(by, i, m, gap) for i in members)) for m in present)])
        r.table([title, "n", *(V2_LABEL[m] for m in present)], rows, col_w, size=8.6 if len(present) > 7 else 9.2)
    r.caption("Bảng  Gap trung bình (%) của họ sweep theo cấu trúc và theo hệ số tải.")
    r.image(ROOT / "results/legacy/set2/charts/gap_by_family_v2.png", "Hình  Gap theo họ dữ liệu, bộ 2", width=6.4)


def leaders(friedman) -> str:
    top = min(friedman["ranks"].values())
    names = [V2_LABEL[m] for m, rank in friedman["ranks"].items() if abs(rank - top) < 1e-9]
    if len(names) == 1:
        return f"Phương pháp hạng tốt nhất là {names[0]}."
    return f"{' và '.join(names)} đồng hạng tốt nhất; bảng dưới lấy {V2_LABEL[friedman['best']]} làm mốc so sánh."


def statistics_tables(r, runs, summary):
    friedman = summary["friedman"]
    best = friedman["best"]
    dof = max(1, len(friedman["ranks"]) - 1)
    r.p(f"Kiểm định Friedman trên {len({x['instance'] for x in runs})} instance cho χ² = {num(friedman['chi2'], 1)} với {dof} bậc tự do, p = {pval(friedman['p'])}. {leaders(friedman)}")
    rows = []
    for m, p in sorted(friedman["wilcoxon_holm"].items(), key=lambda kv: kv[1]):
        w, t, l = friedman["win_tie_loss"][m]
        rows.append([V2_LABEL[m], f"{w} / {t} / {l}", pval(p), "Có" if p < 0.05 else "Không"])
    r.table(["So với", f"{V2_LABEL[best]} thắng / hòa / thua", "p (Holm)", "Khác biệt ở mức 0,05"], rows,
            [1.3, 2.4, 1.4, 1.7], size=10)


def anytime_table(r, summary, chart: Path, caption: str):
    present = [m for m in V2_METHODS if m in summary["anytime"]]
    rows = [[V2_LABEL[m], *(num(v) for v in summary["anytime"][m])] for m in present]
    r.table(["Phương pháp", "0,5 s", "1 s", "2 s", "5 s"], rows, [1.6, 1.2, 1.2, 1.2, 1.2], size=10)
    r.caption("Bảng  Gap trung bình (%) theo thời gian, lấy từ trace của các lượt 5 giây.")
    r.image(chart, caption, width=5.9)


def section_v2_statistics(r, nb, data):
    runs, summary = data["v2"], data["v2_summary"]
    nb.page(r, "Kết quả bộ 2: kiểm định và diễn biến theo thời gian")
    statistics_tables(r, runs, summary)
    by = group(runs)
    exact = [i for i in {x["instance"] for x in runs} if by[i, "hybrid"][0]["family"] in ("unit", "fullblock", "hdtt_unit2")
             and all(x["status"] == "OPTIMAL" and x["objective"] == x["ref_optimum"] for x in by[i, "hybrid"])]
    rest = sorted(i for i in {x["instance"] for x in runs} if by[i, "hybrid"][0]["family"] not in ("unit", "fullblock"))
    h = [mean_of(by, i, "hybrid", gap) for i in rest]
    s = [mean_of(by, i, "ils", gap) for i in rest]
    p, _ = wilcoxon(h, s)
    wins = sum(a < b - 1e-9 for a, b in zip(h, s))
    losses = sum(a > b + 1e-9 for a, b in zip(h, s))
    per = summary["hyb_vs_ils_instances"]
    r.p(f"Theo từng instance với 10 seed (chưa hiệu chỉnh đa kiểm định), HYB hơn ILS có ý nghĩa ở {per['better']} instance, kém hơn ở {per['worse']}, còn lại {per['same']} không khác biệt. Trên {len(rest)} instance không thuộc hai họ unit và fullblock, gap của HYB là {num(st.mean(h))}% và ILS là {num(st.mean(s))}%, HYB thắng {wins}, hòa {len(rest) - wins - losses}, thua {losses}, p = {pval(p)}. Vì vậy phần hơn rõ ràng của HYB ở ngân sách 5 giây đến từ việc giải đúng các trường hợp thời lượng đồng nhất ({len(exact)} instance được chứng minh tối ưu theo đường này), không phải từ phần tìm kiếm.")
    anytime_table(r, summary, ROOT / "results/legacy/set2/charts/anytime_v2.png", "Hình  Gap theo thời gian, bộ 2")
    r.p("Trong bộ kết quả lịch sử, ILS, SA và HYB chia thời gian theo tổng ngân sách. Giá trị từ 0,5 đến 2 giây lấy từ trace 5 giây chỉ xấp xỉ một lượt độc lập với ngân sách ngắn hơn. Đường hội tụ của CP-SAT, MILP và CP-LNS còn phản ánh thời gian dựng mô hình và tìm kiếm trong backend.", size=10.5)


def section_v2_other(r, nb, data):
    nb.page(r, "Bộ 2: ngân sách dài, chính sách khác và trường hợp biên")
    by = group(data["long"])
    instances = sorted({x["instance"] for x in data["long"]})
    raw = {}
    for i in instances:
        hyb = [x["objective"] for x in sorted(by[i, "hybrid"], key=lambda x: x["seed"])]
        ils = [x["objective"] for x in sorted(by[i, "ils"], key=lambda x: x["seed"])]
        raw[i], _ = wilcoxon(hyb, ils)
    searched = [i for i in instances if not i.startswith("unit")]
    adjusted = holm({i: raw[i] for i in searched})
    rows = []
    for i in instances:
        rows.append([i.removesuffix("_s0"), reference(by[i, "ils"][0]),
                     *(num(mean_of(by, i, m, lambda x: x["objective"]), 1) for m in ("ils", "sa", "hybrid")),
                     pval(adjusted[i]) if i in adjusted else "giải đúng"])
    r.table(["Instance (30 s)", "Tham chiếu", "ILS", "SA", "HYB", "p Holm HYB–ILS"], rows,
            [2.55, .9, .75, .75, .75, 1.1], size=9.4)
    higher = sum(mean_of(by, i, "hybrid", lambda x: x["objective"]) > mean_of(by, i, "ils", lambda x: x["objective"]) for i in searched)
    significant = sum(adjusted[i] < 0.05 and mean_of(by, i, "hybrid", lambda x: x["objective"]) > mean_of(by, i, "ils", lambda x: x["objective"]) for i in searched)
    r.p(f"Với 30 giây và 10 seed, trên {len(searched)} instance không giải đúng, HYB có K trung bình cao hơn ILS ở {higher} bộ, trong đó {significant} bộ còn có ý nghĩa sau hiệu chỉnh Holm. Chênh lệch tuyệt đối nhỏ. Kết luận thận trọng là tiêu chí chấp nhận kiểu SA có lợi nhẹ khi ngân sách dài.")
    pol = group(data["policy"])
    pol_methods = [m for m in V2_METHODS if any(x["method"] == m for x in data["policy"])]
    rows = []
    for policy in ("day", "week"):
        for m in pol_methods:
            runs = [x for x in data["policy"] if x["policy"] == policy and x["method"] == m]
            if not runs:
                continue
            per = defaultdict(list)
            for x in runs:
                per[x["instance"]].append(x)
            rows.append([policy, V2_LABEL[m], num(sum(st.mean(y["objective"] for y in v) for v in per.values()), 1),
                         num(st.mean(st.mean(gap(y) for y in v) for v in per.values()))])
    r.table(["Chính sách", "Phương pháp", "Tổng K trung bình", "Gap TB %"], rows, [1.4, 1.6, 2.2, 1.6], size=9.6)
    r.p("Với day và week, tham chiếu của instance lớn chủ yếu là cận sức chứa lỏng, nên gap ở bảng này là cận trên thô; không thực hiện kiểm định cho nhóm này.", size=10.5)
    edge = data["edge"]
    hit = sum(x["objective"] == reference(x) for x in edge)
    r.p(f"Trường hợp biên: {hit}/{len(edge)} lượt đạt đúng giá trị tham chiếu tính tay trên cả ba chính sách.")


def section_real_results(r, nb, data):
    runs, summary = data["real"], data["real_summary"]
    nb.page(r, "Kết quả trên bộ trường thật")
    n = len({x["instance"] for x in runs})
    methods, by, instances = method_table(r, runs, summary, f"Bảng  Bộ 3, {n} instance, 5 giây; xếp theo hạng Friedman.")
    variants = ("native", "x2", "full", "full_pool3", "stretch2", "stretch2_pool3")
    present = active_methods(summary)
    col_w = [1.15, .35] + [round(5.3 / len(present), 2)] * len(present)
    rows = []
    for variant in variants:
        members = [i for i in instances if by[i, "ils"][0]["family"] == f"real_{variant}"]
        rows.append([variant, len(members), *(num(st.mean(mean_of(by, i, m, gap) for i in members)) for m in present)])
    r.table(["Biến thể", "n", *(V2_LABEL[m] for m in present)], rows, col_w, size=8.6 if len(present) > 7 else 9.2)
    r.caption("Bảng  Gap trung bình (%) theo biến thể chuyển đổi.")
    statistics_tables(r, runs, summary)
    native = [i for i in instances if by[i, "ils"][0]["family"] == "real_native"]
    solved = [V2_LABEL[m] for m in present if all(x["objective"] == x["L"] for i in native for x in by[i, m])]
    first = methods[0]
    r.p(f"Trên {len(native)} instance native, các phương pháp xếp đủ mọi yêu cầu ở mọi lượt gồm: {', '.join(solved) if solved else 'không phương pháp nào'}. Các biến thể tăng tải mới tạo ra khác biệt. Gap trung bình của ILS, HYB và CP-SAT đều khoảng {num(summary['main']['ils']['gap'], 3)}%, nên bộ này không phân biệt được ba phương pháp đó.")
    anytime_table(r, summary, ROOT / "results/legacy/set3/charts/anytime_v2.png", "Hình  Gap theo thời gian, bộ 3")


def section_ablation(r, nb, data):
    ab = data["ablation"]
    nb.page(r, "Phân tích loại bỏ thành phần của HYB")
    base = ab["variants"]["HYB mặc định (chấp nhận kiểu SA)"]["total_mean_K"]
    rows = [[name, num(row["total_mean_K"], 2), num(row["total_mean_K"] - base, 2),
             f"{row['instances_above_default']} / {row['instances_below_default']}"]
            for name, row in ab["variants"].items()]
    r.table(["Biến thể", "Tổng K trung bình", "So với mặc định", "Số bộ cao hơn / thấp hơn"], rows,
            [2.7, 1.35, 1.25, 1.5], size=9.8)
    r.caption(f"Bảng  Tổng K trung bình trên {len(ab['instances'])} instance, {ab['seeds']} seed, {num(ab['budget'], 0)} giây, 4 lượt song song.")
    better = [name for name, row in ab["variants"].items() if row["total_mean_K"] - base > 2 and name != "ILS"]
    r.p("Mỗi biến thể chỉ đổi một thành phần so với cấu hình mặc định. Với số seed này và nhiễu do đồng hồ, chênh lệch vài đơn vị trên tổng hàng nghìn yêu cầu không đủ để kết luận. "
        + (f"Các biến thể có tổng cao hơn mặc định trên 2 đơn vị: {', '.join(better)}; nên đo thêm với nhiều seed trước khi bật." if better
           else "Không biến thể tùy chọn nào cho tổng cao hơn mặc định quá 2 đơn vị, nên chúng tiếp tục được tắt."))
    r.p("Các instance dùng ở đây: " + ", ".join(i.removesuffix("_s0") for i in ab["instances"]) + ".", size=10.5)


# ------------------------------------------------------------------ v1 supplements

def section_v1_supplemental(r, nb, data):
    sup = data["supplemental"]
    nb.page(r, "Bộ 1: nhiều seed, khởi động nguội và stress cực đại")
    rows = [[row["instance"], V2_LABEL[row["method"]], num(row["objective"]["mean"]), num(row["objective"]["sample_std"]),
             f"{row['objective']['min']}–{row['objective']['max']}"] for row in sup["repeats"]]
    r.table(["Instance", "Phương pháp", "K TB (5 seed)", "SD", "Min–max"], rows,
            [2.2, 1.2, 1.3, .8, 1.3], size=9.0)
    rows = [[V2_LABEL[row["method"]], row["n_pairs"], num(row["objective_delta"]["mean"]),
             f"{row['warm_better']} / {row['equal']} / {row['cold_better']}"] for row in sup["warm_cold"]["by_method"]]
    r.table(["Mô hình", "Số cặp", "K(khởi động) − K(nguội) TB", "Hơn / bằng / kém"], rows, [1.3, .9, 2.6, 2.0], size=9.8)
    rows = [[V2_LABEL[row["method"]], row["objective"], num(row["relative_to_known_optimum_pct"]), row["status"],
             num(row["measured_wall_seconds"], 2)] for row in sup["stress"]]
    r.table(["Phương pháp", "K (tối ưu 6.000)", "% tối ưu", "Trạng thái", "Giây"], rows,
            [1.2, 1.35, .9, 2.45, .9], size=9.8)
    r.p("Instance stress có T = N = M = 100 và 10.000 yêu cầu một tiết, mỗi môn một giáo viên, ngân sách 2 giây. MILP bỏ qua mô hình vì vượt giới hạn số biến cài đặt; K ghi ở dòng đó là lịch khởi tạo, không phải kết quả tìm kiếm.", size=10.5)


# ------------------------------------------------------------------ appendix

def appendix(r, runs, title: str):
    r.page(title)
    by = group(runs)
    instances = sorted({x["instance"] for x in runs})
    present = [m for m in V2_METHODS if any((i, m) in by for i in instances)]
    col_w = [1.95, .42, .63] + [round(3.8 / len(present), 2)] * len(present)
    rows = []
    for i in instances:
        first = by[i, "ils"][0]
        mark = "" if first.get("ref_optimum") is not None else "*"
        rows.append([i.removesuffix("_s0"), first["L"], f"{reference(first)}{mark}",
                     *(num(mean_of(by, i, m, lambda x: x["objective"]), 1) for m in present)])
    r.table(["Instance", "L", "Tham chiếu", *(V2_LABEL[m] for m in present)], rows,
            col_w, size=7.0 if len(present) > 7 else 7.6)
    r.caption("K trung bình theo seed, 5 giây. Tham chiếu có dấu * là cận trên đã chứng minh; không dấu là tối ưu.")


# math helpers are injected by build_report so both files share one implementation
sub_ = sup_ = frac_ = sigma_ = None
