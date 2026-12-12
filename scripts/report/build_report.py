#!/usr/bin/env python3
"""Build the Vietnamese DOCX report from completed, validated experiment logs.

Run with Python and python-docx (included in requirements-dev.txt).
Export the DOCX to PDF with Word or LibreOffice, then inspect every page.
No experimental values are invented or taken from the diagnostic pilot runs.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime
import hashlib
import json
from pathlib import Path
import statistics

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

import chapters_legacy
import chapters_suite

ROOT = Path(__file__).resolve().parents[2]
METHODS = ("greedy", "cp_sat", "ils", "sa", "lns", "mip")
LABEL = {"greedy": "Greedy", "cp_sat": "CP-SAT", "ils": "ILS", "sa": "SA",
         "lns": "CP-LNS", "mip": "MILP"}
FAMILIES = ("planted", "mixed", "scarce", "overload")
FAMILY_LABEL = {"planted": "Có nghiệm đầy đủ", "mixed": "Hỗn hợp",
                "scarce": "Khan hiếm giáo viên", "overload": "Quá tải"}


def number(value: float, places: int = 2) -> str:
    return f"{value:.{places}f}".replace(".", ",")


def mean(values) -> float:
    values = list(values)
    return statistics.mean(values) if values else 0.0


def text_style(value: str) -> str:
    return value.replace("\u2013", "-").replace("\u2014", "-").replace("\u2011", "-")


def load_experiment(path: Path):
    environment = json.loads((path / "environment.json").read_text(encoding="utf-8"))
    if not environment.get("finished_utc"):
        raise SystemExit("The main benchmark is still running; refusing an incomplete report")
    with (path / "benchmark.csv").open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    if len(rows) != environment["n_runs"] or environment.get("failures", 0):
        raise SystemExit("Benchmark row count or failure count is not suitable for final reporting")
    for row in rows:
        if row["valid"].lower() != "true":
            raise SystemExit("The report requires independently validated benchmark solutions")
        for field in ("objective", "L", "scheduled_pct", "measured_wall_time",
                      "wall_time", "capacity_upper_bound", "time_budget"):
            row[field] = float(row[field])
        row["capacity_gap"] = 100 * (row["capacity_upper_bound"] - row["objective"]) / max(1, row["capacity_upper_bound"])
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["instance"], row["method"]].append(row)
    averages = []
    for (instance, method), records in grouped.items():
        averages.append({"instance": instance, "method": method,
                         "family": records[0]["family"], "size": records[0]["size"],
                         "objective": mean(r["objective"] for r in records),
                         "scheduled_pct": mean(r["scheduled_pct"] for r in records),
                         "capacity_gap": mean(r["capacity_gap"] for r in records),
                         "seconds": mean(r["measured_wall_time"] for r in records),
                         "best": max(r["objective"] for r in records),
                         "worst": min(r["objective"] for r in records),
                         "stdev": statistics.pstdev(r["objective"] for r in records)})
    summary = {}
    for method in METHODS:
        selected = [r for r in averages if r["method"] == method]
        runs = [r for r in rows if r["method"] == method]
        summary[method] = {
            **{key: mean(r[key] for r in selected) for key in
               ("objective", "scheduled_pct", "capacity_gap", "seconds", "stdev")},
            "optimal": sum(r["status"] == "OPTIMAL" for r in runs),
            "runs": len(runs),
            "planted_full": sum(r["objective"] == r["L"] for r in runs if r["family"] == "planted"),
            "planted_runs": sum(r["family"] == "planted" for r in runs),
            "maximum_seconds": max((r["measured_wall_time"] for r in runs), default=0),
            "statuses": dict(Counter(r["status"] for r in runs)),
        }
    return environment, rows, averages, summary


def shade(cell, color: str) -> None:
    properties = cell._tc.get_or_add_tcPr()
    element = OxmlElement("w:shd")
    element.set(qn("w:fill"), color)
    properties.append(element)


def table_borders(table) -> None:
    props = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        element = OxmlElement("w:" + edge)
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), "5")
        element.set(qn("w:color"), "D9D9D9")
        borders.append(element)
    props.append(borders)
    margins = OxmlElement("w:tblCellMar")
    for edge, value in (("top", 80), ("bottom", 80), ("left", 100), ("right", 100)):
        element = OxmlElement("w:" + edge)
        element.set(qn("w:w"), str(value))
        element.set(qn("w:type"), "dxa")
        margins.append(element)
    props.append(margins)


def mtext(value: str):
    run = OxmlElement("m:r")
    properties = OxmlElement("m:rPr")
    style = OxmlElement("m:sty")
    style.set(qn("m:val"), "p")
    properties.append(style)
    run.append(properties)
    text = OxmlElement("m:t")
    text.set(qn("xml:space"), "preserve")
    text.text = value
    run.append(text)
    return run


def parts(parent, values) -> None:
    if isinstance(values, (str, bytes)):
        parent.append(mtext(str(values)))
    elif hasattr(values, "tag"):
        parent.append(values)
    else:
        for value in values:
            parts(parent, value)


def sub(base, index):
    element = OxmlElement("m:sSub")
    e, s = OxmlElement("m:e"), OxmlElement("m:sub")
    parts(e, base)
    parts(s, index)
    element.extend((e, s))
    return element


def sup(base, power):
    element = OxmlElement("m:sSup")
    e, s = OxmlElement("m:e"), OxmlElement("m:sup")
    parts(e, base)
    parts(s, power)
    element.extend((e, s))
    return element


def frac(top, bottom):
    element = OxmlElement("m:f")
    n, d = OxmlElement("m:num"), OxmlElement("m:den")
    parts(n, top)
    parts(d, bottom)
    element.extend((n, d))
    return element


def sigma(index, expression, upper=None):
    element = OxmlElement("m:nary")
    properties = OxmlElement("m:naryPr")
    char = OxmlElement("m:chr")
    char.set(qn("m:val"), "∑")
    limits = OxmlElement("m:limLoc")
    limits.set(qn("m:val"), "undOvr")
    hide = OxmlElement("m:supHide")
    hide.set(qn("m:val"), "1" if upper is None else "0")
    properties.extend((char, limits, hide))
    lower_node, upper_node, body = OxmlElement("m:sub"), OxmlElement("m:sup"), OxmlElement("m:e")
    parts(lower_node, index)
    if upper is not None:
        parts(upper_node, upper)
    parts(body, expression)
    element.extend((properties, lower_node, upper_node, body))
    return element


class Report:
    def __init__(self):
        self.doc = Document()
        section = self.doc.sections[0]
        section.page_width, section.page_height = Inches(8.5), Inches(11)
        section.left_margin = section.right_margin = Inches(0.8)
        section.top_margin, section.bottom_margin = Inches(0.72), Inches(0.68)
        section.header_distance, section.footer_distance = Inches(0.28), Inches(0.28)
        styles = self.doc.styles
        for name in ("Normal", "Body Text", "Title", "Subtitle", "Heading 1", "Heading 2", "Heading 3", "Caption"):
            styles[name].font.color.rgb = RGBColor(0, 0, 0)
            properties = styles[name]._element.find(qn("w:pPr"))
            if properties is not None:
                for border in list(properties.findall(qn("w:pBdr"))):
                    properties.remove(border)
        normal = styles["Normal"]
        normal.font.name, normal.font.size = "Times New Roman", Pt(11.5)
        normal.paragraph_format.line_spacing = 1.10
        normal.paragraph_format.space_after = Pt(6)
        normal.paragraph_format.widow_control = True
        for name, size in (("Heading 1", 16), ("Heading 2", 12.5), ("Heading 3", 11.5)):
            styles[name].font.name, styles[name].font.size = "Arial", Pt(size)
            styles[name].font.bold = True
            styles[name].paragraph_format.space_before = Pt(10)
            styles[name].paragraph_format.space_after = Pt(7)
            styles[name].paragraph_format.keep_with_next = True
        styles["Title"].font.name, styles["Title"].font.size = "Arial", Pt(23)
        styles["Title"].font.bold = True
        styles["Title"].paragraph_format.space_after = Pt(12)
        styles["Subtitle"].font.name, styles["Subtitle"].font.size = "Arial", Pt(12)
        styles["Subtitle"].paragraph_format.space_after = Pt(14)
        styles["Caption"].font.name, styles["Caption"].font.size = "Times New Roman", Pt(9.5)
        styles["Caption"].paragraph_format.space_after = Pt(6)
        header = section.header.paragraphs[0]
        header.text = "TỐI ƯU LẬP KẾ HOẠCH                                      CHỦ ĐỀ 8"
        header.runs[0].font.name, header.runs[0].font.size = "Arial", Pt(8)
        header.runs[0].font.color.rgb = RGBColor(0, 0, 0)
        footer = section.footer.paragraphs[0]
        footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
        footer.add_run("Trang ").font.size = Pt(9)
        field = OxmlElement("w:fldSimple")
        field.set(qn("w:instr"), "PAGE")
        footer._p.append(field)
        self.doc.core_properties.title = "Phân công giáo viên và lập thời khóa biểu"
        self.doc.core_properties.subject = "Chủ đề 8 của học phần Tối ưu lập kế hoạch"
        self.doc.core_properties.author = ""
        self.doc.core_properties.keywords = "Topic 8, timetabling, CP-SAT, MILP, greedy, ILS, SA, LNS, HYB, benchmark"

    def p(self, text: str, *, bold: bool = False, size: float | None = None):
        paragraph = self.doc.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        run = paragraph.add_run(text_style(text))
        run.bold = bold
        if size:
            run.font.size = Pt(size)
        return paragraph

    def heading(self, text: str, level: int = 2):
        return self.doc.add_heading(text_style(text), level=level)

    def page(self, text: str):
        paragraph = self.heading(text, 1)
        paragraph.paragraph_format.page_break_before = True

    def caption(self, text: str):
        paragraph = self.doc.add_paragraph(text_style(text), style="Caption")
        paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
        return paragraph

    def table(self, header, rows, widths, *, left_columns=(0,), size=10.1):
        table = self.doc.add_table(rows=1, cols=len(header))
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.autofit = False
        table_borders(table)
        for index, width in enumerate(widths):
            table.columns[index].width = Inches(width)
        for values in [header, *rows]:
            cells = table.rows[0].cells if values is header else table.add_row().cells
            row_index = len(table.rows) - 1
            for index, value in enumerate(values):
                cell = cells[index]
                cell.width = Inches(widths[index])
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                paragraph = cell.paragraphs[0]
                paragraph.paragraph_format.space_after = Pt(0)
                paragraph.paragraph_format.line_spacing = 1.04
                paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT if index in left_columns else WD_ALIGN_PARAGRAPH.CENTER
                run = paragraph.add_run(text_style(str(value)))
                run.font.name, run.font.size = "Times New Roman", Pt(size)
                if values is header:
                    shade(cell, "263E57")
                    run.font.color.rgb = RGBColor(255, 255, 255)
                    run.bold = True
                elif row_index % 2 == 0:
                    shade(cell, "F0F3F6")
            row_props = table.rows[row_index]._tr.get_or_add_trPr()
            no_split = OxmlElement("w:cantSplit")
            row_props.append(no_split)
        repeat = OxmlElement("w:tblHeader")
        table.rows[0]._tr.get_or_add_trPr().append(repeat)
        self.doc.add_paragraph().paragraph_format.space_after = Pt(1)
        return table

    def math(self, values):
        paragraph = self.doc.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.paragraph_format.space_after = Pt(7)
        paragraph.paragraph_format.space_before = Pt(2)
        math = OxmlElement("m:oMath")
        parts(math, values)
        paragraph._p.append(math)
        return paragraph

    def code(self, text: str, size: float = 9.3):
        paragraph = self.doc.add_paragraph()
        paragraph.paragraph_format.space_after = Pt(7)
        paragraph.paragraph_format.line_spacing = 1.02
        run = paragraph.add_run(text)
        run.font.name, run.font.size = "Liberation Mono", Pt(size)
        return paragraph

    def image(self, path: Path, caption: str, width=6.6):
        if not path.is_file():
            raise SystemExit(f"Missing final chart: {path}")
        paragraph = self.doc.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.paragraph_format.space_after = Pt(3)
        paragraph.paragraph_format.keep_with_next = True
        shape = paragraph.add_run().add_picture(str(path), width=Inches(width))
        shape._inline.docPr.set("descr", caption)
        self.caption(caption)

    def link(self, paragraph, label: str, url: str):
        relation = self.doc.part.relate_to(url, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink", is_external=True)
        hyperlink = OxmlElement("w:hyperlink")
        hyperlink.set(qn("r:id"), relation)
        run = OxmlElement("w:r")
        properties = OxmlElement("w:rPr")
        color = OxmlElement("w:color")
        color.set(qn("w:val"), "17365D")
        properties.append(color)
        font_size = OxmlElement("w:sz")
        font_size.set(qn("w:val"), "20")
        properties.append(font_size)
        run.append(properties)
        text = OxmlElement("w:t")
        text.text = label
        run.append(text)
        hyperlink.append(run)
        paragraph._p.append(hyperlink)


def build(args) -> Path:
    experiment = args.results.resolve()
    environment, rows, averages, summary = load_experiment(experiment)
    generated = json.loads((ROOT / "data/legacy/set1_synthetic/manifest.json").read_text(encoding="utf-8"))
    external = json.loads((ROOT / "data/external/manifest.json").read_text(encoding="utf-8"))
    external_counts = {d["dataset"]: d["observed_instance_count"] for d in external["datasets"]}
    if {k: external_counts.get(k) for k in ("XHSTT-2014A", "XHSTT-2014")} != {"XHSTT-2014A": 9, "XHSTT-2014": 25} \
            or set(external_counts) - {"XHSTT-2014A", "XHSTT-2014", "ALL_INSTANCES"}:
        raise SystemExit("External-data counts differ from the verified report scope")
    test_receipt = args.test_receipt.resolve()
    test_data = json.loads(test_receipt.read_text(encoding="utf-8"))
    passed = args.tests_count if args.tests_count is not None else int(test_data["passed"])
    if test_data.get("failed", 0):
        raise SystemExit("Final report requires the test suite to pass")
    chart_dir = args.charts.resolve()
    chart_manifest = {}
    if (chart_dir / "manifest.json").exists():
        chart_manifest = json.loads((chart_dir / "manifest.json").read_text(encoding="utf-8"))
    report = Report()
    r = report
    date = datetime.fromisoformat(environment["finished_utc"]).strftime("%d/%m/%Y")
    best_method = max(METHODS, key=lambda method: summary[method]["scheduled_pct"])
    fastest = min(METHODS, key=lambda method: summary[method]["seconds"])
    instances = {row["instance"] for row in rows}
    seeds = environment["solver_seeds"]
    budget = float(environment["time_limit"])

    # Page 1: a substantive opening, not an otherwise empty title sheet.
    data = chapters_legacy.load_everything()
    chapters_legacy.sub_, chapters_legacy.sup_, chapters_legacy.frac_, chapters_legacy.sigma_ = sub, sup, frac, sigma
    counts = chapters_legacy.total_runs(data, len(rows))
    suite = chapters_suite.load_suite()
    counts["suite"] = chapters_suite.total_runs(suite)
    counts["all"] += counts["suite"]
    v2s, reals = data["v2_summary"], data["real_summary"]
    n_v2 = len({x["instance"] for x in data["v2"]})
    n_real = len({x["instance"] for x in data["real"]})
    date = datetime.strptime(data["real_env"]["finished"][:10], "%Y-%m-%d").strftime("%d/%m/%Y")
    r.doc.add_paragraph("Phân công giáo viên\nvà lập thời khóa biểu", style="Title")
    r.doc.add_paragraph("Báo cáo bài tập lớn về Chủ đề 8\nHọc phần Tối ưu lập kế hoạch", style="Subtitle")
    r.p(f"Phiên bản có kết quả thực nghiệm ngày {date}", bold=True)
    r.p("Bài toán đồng thời chọn giáo viên và thời điểm học cho từng cặp lớp–môn trong tuần 60 tiết. Mục tiêu duy nhất là xếp được nhiều cặp lớp–môn nhất; mọi lịch trả về phải đúng năng lực giảng dạy và không chồng lấn lớp hay giáo viên. Phạm vi bám Chủ đề 8 trong tài liệu giao bài [1].")
    total_txt = f"{counts['all']:,}".replace(",", ".")
    r.p(f"Dự án hiện thực chín phương pháp và đánh giá trên bốn bộ dữ liệu: bộ 1 gồm {len(instances)} instance tổng hợp, bộ 2 (benchmark v2) gồm {len(data['v2_manifest'])} instance có cả họ biết trước tối ưu và cỡ tới 100×100×100, bộ 3 gồm {len(data['real_manifest'])} instance dẫn xuất từ năm trường học thật, và bộ thống nhất gồm {len(suite['meta'])} instance chia theo loại và theo phần TUNE/TEST/OOD. Tổng cộng {total_txt} lượt giải, mọi nghiệm được ghi điểm đều qua bộ kiểm tra độc lập.")
    r.table(["Phương pháp", "Vai trò trong bài tập lớn"], [
        ["Greedy", "Nghiệm khả thi nhanh, mốc so sánh và khởi tạo"],
        ["CP-SAT", "Mô hình interval và chứng nhận tối ưu khi khép cận"],
        ["MILP", "Mô hình nhị phân theo thời gian, đối chiếu phương pháp chính xác"],
        ["ILS", "Sửa lịch bằng chuỗi đẩy và khởi động lại tìm kiếm"],
        ["SA", "Chấp nhận có kiểm soát các bước giảm tạm thời số yêu cầu"],
        ["CP-LNS", "Chọn thích nghi nhóm cần sửa và giải lại bằng CP-SAT"],
        ["Tabu-GLS", "Ép chèn thêm một yêu cầu rồi gỡ xung đột bằng tabu và phạt kiểu GLS"],
        ["Memetic", "Quần thể nhỏ, lai ghép bảo toàn cấu trúc và path relinking"],
        ["HYB v3 (đề xuất)", "Giải đúng trường hợp đặc biệt; bộ chọn Thompson giữa toán tử Tabu-GLS và ILS"],
        ["HYB v2 (mốc)", "Bản lai trước đó, giữ nguyên để so sánh"],
    ], [1.35, 5.45], left_columns=(0, 1))
    r.heading("Kết quả chính")
    r.p(chapters_suite.headline(suite))
    best2 = v2s["friedman"]["best"]
    hyb_ils = v2s["friedman"]["wilcoxon_holm"].get("ils") if best2 == "hybrid" else None
    text = (f"Các kết quả lịch sử dưới đây đo bằng bản HYB đầu tiên. Trên bộ 2 với 5 giây, gap trung bình tới tối ưu hoặc cận trên của HYB là {number(v2s['main']['hybrid']['gap'])}%, "
            f"ILS {number(v2s['main']['ils']['gap'])}%, SA {number(v2s['main']['sa']['gap'])}%, CP-SAT {number(v2s['main']['cp_sat']['gap'])}%, Greedy {number(v2s['main']['greedy']['gap'])}%. ")
    if hyb_ils is not None:
        text += (f"HYB và ILS không khác biệt có ý nghĩa thống kê (p Holm = {chapters_legacy.pval(hyb_ils)}). " if hyb_ils >= 0.05
                 else f"HYB hơn ILS có ý nghĩa (p Holm = {chapters_legacy.pval(hyb_ils)}), chủ yếu nhờ các trường hợp giải đúng. ")
    top = min(reals["friedman"]["ranks"].values())
    winners = " và ".join(chapters_legacy.V2_LABEL[m] for m, v in reals["friedman"]["ranks"].items() if abs(v - top) < 1e-9)
    text += (f"Trên bộ 3, hạng tốt nhất thuộc về {winners}; gap trung bình của ILS, HYB và CP-SAT lần lượt là "
             f"{number(reals['main']['ils']['gap'], 3)}%, {number(reals['main']['hybrid']['gap'], 3)}% và {number(reals['main']['cp_sat']['gap'], 3)}%, cho thấy các instance từ trường thật dễ hơn bộ 2.")
    r.p(text)
    r.p("Các ý tưởng từ FET, GOAL, ALNS, OR-Tools và các định lý cổ điển được dẫn nguồn; báo cáo không tuyên bố tái tạo nguyên một solver nghiên cứu bên ngoài, và các bộ dữ liệu tự xây hoặc dẫn xuất được gọi đúng tên.", size=10.5)

    # Page 2.
    r.page("1 Bài toán và phạm vi mô hình")
    r.p("Có T giáo viên, N lớp và M môn. Mỗi lớp yêu cầu một tập môn; mỗi giáo viên có một tập môn có thể dạy. Một yêu cầu là đúng một cặp lớp–môn. Yêu cầu được chọn phải được gán một giáo viên đủ chuyên môn và một tiết bắt đầu, chiếm liên tiếp số tiết bằng thời lượng của môn đó. Hai yêu cầu cùng lớp hoặc cùng giáo viên không được giao nhau theo thời gian [1, tr. 25–27].")
    r.table(["Ký hiệu", "Ý nghĩa"], [
        ["T, N, M", "Số giáo viên, số lớp, số môn; mỗi số từ 1 đến 100"],
        ["C_c", "Danh sách các môn mà lớp c cần học"],
        ["E_m và E_r", "Giáo viên có thể dạy môn m; với yêu cầu r, E_r = E_m(r)"],
        ["R và L", "Tập yêu cầu lớp–môn và số phần tử của tập đó"],
        ["d_r = d(m)", "Thời lượng nguyên dương của yêu cầu r thuộc môn m"],
        ["K", "Số yêu cầu được xếp đủ thời lượng và có giáo viên hợp lệ"],
        ["s_r", "Tiết bắt đầu của yêu cầu r, đánh số nội bộ từ 0 đến 59"],
    ], [1.25, 5.55], left_columns=(0, 1))
    r.math(["R = {(c,m) : m ∈ ", sub("C", "c"), "},       L = |R|,       ",
            sub("E", "m"), " = {t : m ∈ ", sub("P", "t"), "}"])
    r.p("P_t ký hiệu tập môn mà giáo viên t có thể dạy. Mỗi yêu cầu có lợi ích bằng 1. Vì vậy xếp một môn 6 tiết và một môn 1 tiết đều làm K tăng đúng một đơn vị. Tối đa tổng số tiết, cân bằng tải giáo viên hoặc tối thiểu tiết trống là những mục tiêu khác. Bản cơ sở không nhập thêm các mục tiêu đó từ bài Balanced Course Assignment [6]. Quy tắc ưu tiên giáo viên hoặc đóng gói khoảng trống trong heuristic chỉ hỗ trợ tìm nghiệm cho cùng hàm mục tiêu K.")
    r.heading("Giả định thời gian được công khai")
    r.p("Đề nêu 5 ngày, 2 buổi mỗi ngày và 6 tiết mỗi buổi, nhưng không ghi rõ việc một khối có được vượt biên buổi hay ngày. Dự án diễn giải mỗi lớp–môn thành một khối liên tiếp và triển khai ba chính sách. Thí nghiệm chính dùng session; việc chọn chính sách là một phần của định nghĩa instance, phải đi kèm mọi điểm số.")
    r.table(["Chính sách", "Độ dài khối lịch", "Quy tắc"], [
        ["session", "6 tiết", "Một lớp–môn nằm trọn trong một buổi"],
        ["day", "12 tiết", "Có thể vượt buổi nhưng không vượt ngày"],
        ["week", "60 tiết", "Chỉ giới hạn bởi đầu và cuối tuần trong mô hình"],
    ], [1.0, 1.4, 4.4], left_columns=(0, 2))
    r.p("Một môn dài hơn giới hạn của chính sách sẽ không có vị trí hợp lệ và có thể bị bỏ. Đó không phải lỗi cú pháp đầu vào. Nghiệm rỗng K = 0 được chấp nhận để xử lý trường hợp không môn nào có giáo viên hoặc khoảng học hợp lệ.")

    # Page 3.
    r.page("2 Dữ liệu vào ra và tính khả thi")
    r.p("Tệp đầu vào giữ đúng thứ tự T N M của đề. Sau đó có N dòng danh sách môn của từng lớp, T dòng danh sách môn mà từng giáo viên có thể dạy; mọi danh sách kết thúc bằng 0. Dòng cuối chứa M thời lượng. Các chỉ số ngoài tệp bắt đầu từ 1; chương trình chuyển về 0 ngay khi đọc và chuyển lại khi xuất [1, tr. 26].")
    r.code("T N M\n<môn của lớp 1> 0\n...\n<môn của lớp N> 0\n<môn giáo viên 1 có thể dạy> 0\n...\n<môn giáo viên T có thể dạy> 0\nd(1) d(2) ... d(M)")
    r.p("Đầu ra bắt đầu bằng K, rồi K dòng x y u v, lần lượt là lớp, môn, tiết bắt đầu và giáo viên. Một cặp lớp–môn không xuất hiện trong đầu ra được hiểu là chưa xếp. Parser từ chối cặp lặp, môn không thuộc lớp, chỉ số vượt miền, thiếu dấu kết thúc danh sách, thiếu thời lượng hoặc dữ liệu thừa.")
    r.heading("Miền bắt đầu và các tiết bị chiếm")
    r.p("Gọi b là 6, 12 hoặc 60 tương ứng ba chính sách. Tập bắt đầu hợp lệ được tính một lần theo thời lượng và dùng chung cho tất cả solver. Khoảng chiếm tài nguyên là nửa kín, vì vậy hai khối nối đuôi nhau không xung đột.")
    r.math([sub("S", "r"), " = {s ∈ ℤ : 0 ≤ s ≤ 60 − ", sub("d", "r"),
            ", (s mod b) + ", sub("d", "r"), " ≤ b}"])
    r.math([sub("I", "r"), " = [", sub("s", "r"), ", ", sub("s", "r"), " + ", sub("d", "r"), ")"])
    r.p("Ví dụ, môn 2 tiết bắt đầu tại tiết 5 theo chỉ số trong tệp chiếm tiết 5–6 và hợp lệ với session. Bắt đầu tại tiết 6 chiếm tiết 6–7, vượt biên buổi: hợp lệ với day nhưng không hợp lệ với session. Đánh số nội bộ tương ứng là 4 và 5; bộ kiểm tra có test riêng để tránh lỗi lệch một tiết.")
    r.heading("Ví dụ chuẩn trong đề")
    r.p("Ví dụ của đề có 3 giáo viên, 5 lớp, 4 môn và 12 yêu cầu. Tệp sample.txt cùng sample.solution.txt lưu lại đúng ví dụ đã đối chiếu. Nghiệm mẫu xếp đủ 12 yêu cầu, nên K = 12 đồng thời là tối ưu: không thể chọn nhiều hơn tổng số yêu cầu. Ví dụ này kiểm tra đọc, ghi và hiểu đề; kết luận hiệu năng phải dựa trên bộ test lớn hơn.")
    r.p("Mô hình không thêm phòng học, lịch nghỉ riêng của giáo viên hay ràng buộc giữa hai lớp ngoài việc dùng chung giáo viên. Validator xét đúng những tài nguyên và miền đã có trong đặc tả. Khi mở rộng bài toán, cần thay đổi đồng thời mô hình, dữ liệu và bộ kiểm tra, không chỉ thêm một điều kiện vào giao diện.")

    # Page 4.
    r.page("3 Mô hình lập trình ràng buộc")
    r.p("Mô hình CP-SAT dùng biến hiện diện cho mỗi yêu cầu và các interval tùy chọn. Ý tưởng interval và NoOverlap dựa trên tài liệu lập lịch chính thức của OR-Tools [9, 10]; việc cho phép bỏ yêu cầu và chọn giáo viên được thiết kế cho mục tiêu của Chủ đề 8. CP-SAT là solver lai sử dụng nhiều kỹ thuật, không được mô tả như chỉ chạy quay lui hoặc chỉ một thuật toán AC3 [4].")
    r.p("Quy ước a = 0 nếu yêu cầu không có giáo viên hoặc miền bắt đầu; chỉ tạo s cho phần còn lại. Với yêu cầu r hợp lệ, biến nhị phân a biểu thị có xếp hay không, s là tiết bắt đầu. Với mỗi giáo viên t đủ chuyên môn, biến nhị phân p biểu thị chọn giáo viên đó. Interval lớp dùng biến hiện diện a; interval giáo viên dùng p, chung s và thời lượng d.")
    r.math([sub("a", "r"), " ∈ {0,1},       ", sub("p", "rt"), " ∈ {0,1},       ", sub("s", "r"), " ∈ ", sub("S", "r")])
    r.math([sigma(["t ∈ ", sub("E", "r")], sub("p", "rt")), " = ", sub("a", "r"), "       ∀r ∈ R"])
    r.math(["maximize  ", sigma("r ∈ R", sub("a", "r"))])
    r.p("Đẳng thức trên có hai tác dụng: yêu cầu vắng mặt không chọn giáo viên nào; yêu cầu hiện diện chọn đúng một giáo viên. NoOverlap được đặt trên tất cả interval lớp thuộc cùng một lớp và trên tất cả interval tùy chọn thuộc cùng một giáo viên. Interval không hiện diện không chiếm tài nguyên. Môn không có giáo viên hoặc không có miền bắt đầu được loại khỏi tập ứng viên và không làm mô hình vô nghiệm.")
    r.heading("Nghiệm gợi ý và thời gian xây dựng")
    r.p("Bản chạy chính xác mặc định dùng Greedy để tạo hint: thứ tự xây dựng đầu tiên luôn chạy trọn trong deadline tổng, các thứ tự còn lại chỉ chạy trong min(1 giây; 20% ngân sách). Hint hướng dẫn tìm kiếm, không cố định toàn bộ các quyết định. Mô hình còn có ràng buộc mục tiêu không thấp hơn incumbent khả thi đã biết và không cao hơn cận trên hợp lệ. Thời gian khởi tạo và dựng mô hình nằm trong ngân sách chung; solver chỉ nhận phần thời gian còn lại.")
    r.table(["Trạng thái", "Diễn giải được phép"], [
        ["OPTIMAL", "Có chứng minh tối ưu cho bài đầy đủ, hoặc incumbent đạt cận trên toàn cục"],
        ["FEASIBLE", "Có lịch hợp lệ; chưa có chứng minh tối ưu toàn cục"],
        ["UNKNOWN", "Solver chưa kết luận; có thể vẫn trả lại incumbent đã kiểm tra"],
        ["BUILD_TIMEOUT hoặc SKIPPED_MODEL_LIMIT", "Dựng mô hình hết giờ hoặc vượt giới hạn cài đặt; không phải vô nghiệm"],
    ], [2.2, 4.6], left_columns=(0, 1), size=9.8)
    r.p("Vì mọi yêu cầu đều tùy chọn, nghiệm rỗng luôn tồn tại ở bài gốc. Nếu solver báo vô nghiệm trong khi incumbent hợp lệ đã có, dự án xem đó là lỗi mô hình cần điều tra. Một bài sửa cục bộ của LNS có trạng thái riêng và không được gắn nhãn tối ưu toàn cục chỉ vì bài con đã giải xong.")

    # Page 5.
    r.page("4 Mô hình quy hoạch nguyên tuyến tính")
    r.p("Mô hình MILP tạo biến nhị phân cho từng phương án lớp–môn, giáo viên và tiết bắt đầu hợp lệ. Đây là mô hình theo chỉ số thời gian; toàn bộ điều kiện không chồng lấn được biểu diễn bằng các tổng tuyến tính. Nền tảng LP trong bài giảng [3] giúp xây dựng mô hình, còn điều kiện nguyên được giải bằng MPSolver với backend SCIP [11].")
    r.math([sub("x", "rts"), " ∈ {0,1},       r ∈ R, t ∈ ", sub("E", "r"), ", s ∈ ", sub("S", "r")])
    r.p("Biến bằng 1 nghĩa là chọn đúng phương án đó. Gọi A(r,h) là tập tiết bắt đầu khiến yêu cầu r chiếm tiết h. Chỉ số h chạy từ 0 đến 59. Mỗi yêu cầu có tối đa một phương án được chọn; mỗi lớp và mỗi giáo viên có tối đa một yêu cầu đang chiếm một tiết.")
    r.math([sigma(["t ∈ ", sub("E", "r")], sigma(["s ∈ ", sub("S", "r")], sub("x", "rts"))), " ≤ 1       ∀r"])
    r.math([sigma("r : c(r)=c", sigma(["t ∈ ", sub("E", "r")], sigma("s ∈ A(r,h)", sub("x", "rts")))), " ≤ 1       ∀c,h"])
    r.math([sigma(["r : t ∈ ", sub("E", "r")], sigma("s ∈ A(r,h)", sub("x", "rts"))), " ≤ 1       ∀t,h"])
    r.math(["maximize  ", sigma("r ∈ R", sigma(["t ∈ ", sub("E", "r")], sigma(["s ∈ ", sub("S", "r")], sub("x", "rts"))))])
    r.p("Các giáo viên không đủ chuyên môn và các bắt đầu vượt biên chính sách không được tạo biến. Như vậy không cần thêm biến rồi ép bằng 0. Dùng dấu bằng 1 thay cho dấu không vượt 1 ở ràng buộc đầu sẽ buộc xếp mọi yêu cầu và giải một bài toán khác.")
    r.heading("Kích thước và giới hạn triển khai")
    r.math(["V = ", sigma("r ∈ R", ["|", sub("E", "r"), "| · |", sub("S", "r"), "|"])])
    r.p("Số biến tăng theo số yêu cầu, số giáo viên thay thế và số vị trí bắt đầu. Chân trời chỉ 60 tiết giúp mô hình tương đối trực quan, nhưng trường hợp nhiều giáo viên cùng đủ chuyên môn vẫn có thể tạo rất nhiều biến. Chương trình kiểm tra giới hạn kích thước trước khi giải và trả trạng thái bỏ qua rõ ràng nếu vượt giới hạn. Không có thao tác tự cắt tập giáo viên trong mô hình chính xác để làm bài nhỏ đi.")
    r.p("Nới lỏng biến x về đoạn [0,1] có thể cung cấp một cận trên nhưng nghiệm phân số không phải thời khóa biểu. Backend LP liên tục như GLOP bị từ chối khi chạy chế độ MILP. Bản chính cũng có Greedy warm start, chi phí được tính vào cùng ngân sách; chạy cold start được dành cho phân tích loại bỏ thành phần hỗ trợ.")

    # Page 6.
    r.page("5 Cận trên và chứng nhận tối ưu")
    r.p("Một nghiệm khả thi có K yêu cầu cho cận dưới của giá trị tối ưu. Để nhận xét chất lượng mà không biết nghiệm tối ưu, dự án dùng cận trên toàn cục từ hai phép nới lỏng sức chứa. Các ý tưởng incumbent, cận và khép cận phù hợp nội dung branch and bound của học phần [7]; công thức dưới đây được xây dựng riêng cho bài này.")
    r.p("Trước hết loại khỏi R những yêu cầu không có giáo viên hoặc không có bắt đầu hợp lệ, thu được R′. Với mỗi lớp c, sắp thời lượng các yêu cầu còn lại tăng dần. Số lượng lớn nhất các thời lượng ngắn nhất có tổng không quá 60 là k_c. Bỏ qua giáo viên và sự phân mảnh theo buổi chỉ làm bài dễ hơn.")
    r.math([sub("k", "c"), " = max {k : ", sigma("i=1", sub("d", "c(i)"), "k"), " ≤ 60},       ", sub("U", "C"), " = ", sigma("c=1", sub("k", "c"), "N")])
    r.p("Tiếp theo gộp toàn bộ thời gian của T giáo viên thành một sức chứa 60T, bỏ qua năng lực giảng dạy riêng và việc mỗi giáo viên có lịch độc lập. Sắp tất cả thời lượng trong R′ tăng dần để tính số yêu cầu tối đa có thể nằm trong sức chứa gộp này.")
    r.math([sub("U", "T"), " = max {k : ", sigma("i=1", sub("d", "(i)"), "k"), " ≤ 60T}"])
    r.math(["U = min(", sub("U", "C"), ", ", sub("U", "T"), ", |R′|),       K ≤ ", sup("K", "*"), " ≤ U"])
    r.p("Tính hợp lệ xuất phát từ một điều kiện cần: nếu chọn k yêu cầu nào đó cho một lớp thì tổng k thời lượng ngắn nhất của lớp không lớn hơn tổng của tập được chọn. Điều tương tự đúng khi gộp giáo viên. Do mọi lời giải thật đều thỏa các điều kiện cần, cực đại của từng bài nới lỏng không thể thấp hơn giá trị tối ưu thật. Lấy giá trị nhỏ nhất của các cận trên vẫn hợp lệ.")
    r.heading("Cận có thể rộng nhưng không được sai")
    r.p("Xét một lớp, một giáo viên và 12 môn đều dài 4 tiết. Cận theo tổng thời gian cho phép 12 môn vì tổng là 48 tiết. Với session, mỗi buổi 6 tiết chỉ chứa một môn 4 tiết, nên chỉ xếp được 10 môn. Với week, cả 12 môn có thể xếp. Ví dụ này đồng thời minh họa độ lỏng của cận và việc thay chính sách thực sự thay đổi bài toán.")
    r.table(["Thông tin hiện có", "Kết luận đúng"], [
        ["Nghiệm khả thi K và cận U chưa bằng nhau", "Chất lượng được giới hạn, chưa chứng minh tối ưu"],
        ["K = U", "Nghiệm tối ưu, kể cả khi được tìm bằng heuristic"],
        ["Giải tối ưu một bài con có quyết định cố định", "Tối ưu trong lân cận; không tự suy ra tối ưu bài gốc"],
        ["Có lịch xếp toàn bộ L yêu cầu", "K* = L vì không thể chọn nhiều hơn L"],
    ], [3.1, 3.7], left_columns=(0, 1), size=10)

    # Page 7.
    r.page("6 Thuật toán Greedy")
    r.p("Greedy xây dựng lịch bằng những quyết định hợp lệ và không quay lui. Tài liệu heuristic của học phần giới thiệu cách chọn, kiểm tra và thử nhiều thứ tự xây dựng [8]. Ở đây một portfolio chạy các thứ tự cố định trong cùng ngân sách, giữ lịch có K lớn nhất. Quy tắc dài trước không được xem là mặc nhiên tốt vì mỗi yêu cầu chỉ có lợi ích bằng 1.")
    r.table(["Thứ tự", "Khóa ưu tiên chính", "Mục đích"], [
        ["Scarcity", "Ít giáo viên trước, sau đó thời lượng ngắn", "Bảo vệ các yêu cầu ít lựa chọn"],
        ["Shortest", "Thời lượng ngắn trước, sau đó ít giáo viên", "Tăng số yêu cầu trong thời gian hữu hạn"],
        ["Demand", "Số giáo viên chia cho số yêu cầu của môn", "Nhận diện môn có nhu cầu lớn so với nguồn dạy"],
        ["Longest", "Ít giáo viên trước, sau đó thời lượng dài", "Kiểm tra lợi ích của đóng gói khối dài sớm"],
        ["MRV", "Ít phương án khả thi trong cửa sổ 12 yêu cầu", "Cập nhật độ khó theo lịch hiện tại; chậm hơn nên chạy sau cùng"],
    ], [1.0, 2.8, 3.0], left_columns=(0, 1, 2), size=10)
    r.p("Mỗi lớp và giáo viên có một số nguyên 60 bit biểu thị tiết đã bận. Một phương án hợp lệ nếu mask của khối học không giao với hợp của hai lịch bận. Miền bắt đầu được tính bằng phép dịch và giao bit để tránh duyệt từng tiết nhiều lần.")
    r.math(["mask(s,d) = (", sup("2", "d"), " − 1) · ", sup("2", "s")])
    r.p("Sau khi kiểm tra tất cả giáo viên đủ chuyên môn có vị trí hay không, thuật toán chấm điểm tối đa 12 giáo viên ứng viên. Điểm gồm nhu cầu còn lại có trọng số theo độ khan hiếm chia cho thời gian rảnh của giáo viên, số khoảng trống bị tách và một tie-break theo thời điểm. Nhu cầu của một yêu cầu được phân cho các giáo viên với trọng số d chia cho bình phương số lựa chọn. Đây là một proxy, không phải lời giải bài gán tối ưu.")
    r.p("Phần xác định vị trí ưu tiên đầu và cuối các dải bắt đầu khả thi, đồng thời xét biên buổi hoặc ngày. Cách làm này giảm chi phí chấm mọi cặp giáo viên–thời gian khi gần 100 giáo viên cùng dạy được một môn. MRV dùng cửa sổ nhỏ thay cho chấm lại toàn bộ yêu cầu sau mỗi bước, nhằm tránh chi phí bậc hai theo số yêu cầu.")
    r.heading("Điều kiện dừng và giới hạn")
    r.p("Các thứ tự chạy đúng theo bảng. Thứ tự đầu tiên được chạy trọn trong deadline tổng để luôn có một lịch xây xong; các thứ tự sau chỉ chạy khi còn trong phần thời gian dành cho danh mục.")
    r.p("Khi hết thời gian ở giữa một lượt xây dựng, lịch bộ phận hiện có vẫn khả thi và được so với incumbent. Nếu một lượt đã đạt cận trên, các lượt tiếp theo không cần chạy. Portfolio cố định không dùng ngẫu nhiên; tham số seed được giữ để thống nhất API. Tuy vậy thời hạn theo đồng hồ có thể khiến hai lần chạy trên máy khác nhau dừng tại những bước khác nhau.")
    r.p("Greedy cung cấp nền kiểm chứng và khởi tạo cho các phương pháp khác. Nó có thể bị kẹt do phân công sai giáo viên ở bước đầu hoặc do các khoảng rảnh của lớp và giáo viên không khớp nhau. Các phương pháp tiếp theo giải quyết đúng những quyết định đã cố định này bằng phép sửa lịch.")

    # Page 8.
    r.page("7 Tìm kiếm cục bộ lặp ILS")
    r.p("Iterated Local Search khởi tạo một lịch bằng Greedy, cải thiện cục bộ rồi chủ động làm xáo trộn một phần lịch để khám phá cấu hình khác. Phép đẩy các hoạt động đang chiếm chỗ dựa trên mô tả recursive swapping của FET [12]; cách phối hợp nhiều lân cận và nhiễu có liên hệ với nghiên cứu SA–ILS/GOAL [13, 14]. Mã dự án là hiện thực mới cho yêu cầu tùy chọn và giáo viên được lựa chọn.")
    r.p("Khởi tạo thử bốn thứ tự Scarcity, Shortest, Demand và Longest trong min(1 giây; 25% ngân sách), với bảo đảm thứ tự đầu tiên chạy xong. SA dùng cùng cách khởi tạo.")
    r.heading("Chèn bằng chuỗi di chuyển có giới hạn")
    r.p("Muốn chèn một yêu cầu chưa xếp, thuật toán thử vị trí trống trực tiếp. Nếu không có, nó xét một số cặp giáo viên–bắt đầu và tìm các yêu cầu đang chặn vị trí đó. Sau khi tạm tháo blockers, yêu cầu mới được đặt vào, rồi từng blocker được chèn lại bằng một lời gọi đệ quy. Giáo viên của blocker được phép thay đổi trong tập đủ chuyên môn.")
    r.p("Bản mặc định giới hạn độ sâu 2, tối đa 2 blockers mỗi bước, 3 nhánh và 80 nút tìm kiếm cho một lần chèn. Các yêu cầu tổ tiên đang sửa được bảo vệ để tránh chu kỳ. Mọi thay đổi đều có nhật ký hoàn tác: nếu không chèn lại đủ blockers hoặc hết giờ, trạng thái được khôi phục chính xác. Một lần chèn thành công tăng K đúng 1 và giữ tất cả yêu cầu đang có.")
    r.table(["Phép perturbation", "Nhóm được tháo", "Tác dụng cần kiểm tra"], [
        ["Ngẫu nhiên", "Một nhóm yêu cầu đã xếp", "Tạo cấu hình mới ngoài vùng đang xét"],
        ["Theo lớp", "Ưu tiên yêu cầu của lớp còn môn chưa xếp", "Giải phóng lịch lớp bị nghẽn"],
        ["Theo giáo viên", "Ưu tiên giáo viên đủ chuyên môn cho môn còn thiếu", "Thay đổi việc dùng tài nguyên khan hiếm"],
        ["Môn dài", "Các yêu cầu có thời lượng dài", "Tạo khả năng thay một khối dài bằng nhiều khối ngắn"],
    ], [1.25, 2.8, 2.75], left_columns=(0, 1, 2), size=9.9)
    r.p("Lịch sau perturbation được repair bằng greedy có ngẫu nhiên trong ưu tiên và vị trí, sau đó thử ejection chain. Khi K bằng incumbent đang đi, có thể chấp nhận cấu hình mới để đi qua plateau. Sau các khoảng đình trệ, thuật toán dùng một trạng thái đã perturb làm tâm khởi động lại; incumbent tốt nhất luôn được lưu riêng. Do đó quá trình có thể đi qua nghiệm ít yêu cầu hơn mà kết quả cuối không bị giảm theo.")
    r.heading("Ý nghĩa của bộ kiểm tra rollback")
    r.p("Chỉ kiểm tra nghiệm cuối chưa đủ phát hiện lỗi mất yêu cầu trong một nhánh thất bại. Các kiểm tra transaction so sánh toàn bộ ánh xạ trước và sau: thất bại phải khôi phục đúng ánh xạ cũ; thành công phải tăng cardinality đúng một và vượt qua validator độc lập. Bộ chỉ mục chủ sở hữu từng tiết của ejection engine được tách khỏi phép kiểm tra cuối bằng mảng tiết.")
    r.p("ILS có thể cải thiện Greedy nhưng không có bảo đảm luôn tốt hơn trong mọi ngân sách hữu hạn, vì một phần thời gian dành cho khởi tạo và quản lý lân cận. Việc chọn độ sâu, kích thước perturbation và số lần khởi động lại là tham số thực nghiệm, không phải hằng số tối ưu được suy ra từ FET hay GOAL.")

    # Page 9.
    r.page("8 Mô phỏng luyện kim SA")
    r.p("Simulated Annealing sử dụng các phép sửa lịch khả thi nhưng cho phép chấp nhận một bước giảm K. Khả năng này giúp rời một lịch cực đại cục bộ để tạo khoảng trống có thể được dùng tốt hơn sau đó. Nguyên tắc Metropolis có trong tài liệu học phần [8, tr. 47]; bản triển khai dùng cardinality của đúng bài toán thay cho hàm phạt hard/soft của một benchmark khác.")
    r.math(["Δ = K′ − K,       P(accept) = 1 nếu Δ ≥ 0"])
    r.math(["P(accept) = exp(", frac("Δ", "θ"), ") nếu Δ < 0"])
    r.p("Ký hiệu θ là nhiệt độ để tránh nhầm với T là số giáo viên. Nghiệm khởi tạo được lấy từ portfolio Greedy. Mọi trạng thái trung gian của SA đều là lịch bộ phận khả thi: tháo một yêu cầu không gây xung đột, còn đặt lại chỉ thực hiện sau khi kiểm tra toàn bộ thời lượng.")
    r.table(["Nhóm đề xuất", "Tần suất lấy mẫu", "Diễn giải"], [
        ["Remove", "15%", "Bỏ một yêu cầu để có bước giảm K thực sự"],
        ["Relocate và repair", "20%", "Đổi thời gian hoặc giáo viên của một yêu cầu rồi thử chèn thêm"],
        ["Destroy và repair", "65%", "Tháo một nhóm rồi xây dựng lại bằng thứ tự có ngẫu nhiên"],
    ], [1.65, 1.25, 3.9], left_columns=(0, 2))
    r.p("Đối với nghiệm kém hơn, xác suất phụ thuộc số yêu cầu bị mất, không phụ thuộc số tiết của chúng. Đầu quá trình, nhiệt độ được đặt sao cho mất một yêu cầu có xác suất chấp nhận 0,70; cuối quá trình xác suất mục tiêu là 0,01. Các giá trị này là cấu hình mặc định của dự án, được công khai để người chạy có thể thay đổi.")
    r.math([sub("θ", "0"), " = ", frac("−1", "ln(0,70)"),
            ",       ", sub("θ", "f"), " = ", frac("−1", "ln(0,01)")])
    r.math(["θ(q) = ", sub("θ", "0"), " · ", sup(["(", frac(sub("θ", "f"), sub("θ", "0")), ")"], "q"), ",       0 ≤ q ≤ 1"])
    r.p("q là tỷ lệ thời gian tìm kiếm đã sử dụng sau giai đoạn khởi tạo. Lịch làm nguội theo đồng hồ tránh việc máy nhanh và máy chậm có số bước làm nguội khác nhau trong cùng một giới hạn giây. Ngân sách tổng vẫn bao gồm khởi tạo; đây không phải phép cộng thêm thời gian cho SA so với các phương pháp khác.")
    r.p("SA lưu riêng nghiệm tốt nhất và trạng thái đang đi. Các bước giảm điểm được chấp nhận chỉ ảnh hưởng trạng thái đang đi; đầu ra là nghiệm tốt nhất đã gặp. Log ghi số bước cải thiện, ngang bằng, giảm điểm được nhận và bị từ chối, cùng nhiệt độ và số loại đề xuất, để có thể kiểm tra thuật toán đã thực sự anneal thay vì chỉ đổi tên một hill climber.")

    # Page 10.
    r.page("9 LNS với sửa lịch bằng CP")
    r.p("Large Neighborhood Search giữ phần lớn lịch và mở lại một nhóm quyết định đủ lớn để solver CP tìm cách phối hợp tốt hơn. Ý tưởng destroy–repair và chọn toán tử thích nghi được tham khảo từ ALNS [15]; phân rã theo lớp hoặc giáo viên cũng liên quan fix-and-optimize [16]. Dự án hiện thực vòng lặp riêng, không cần cài thư viện ALNS để chạy.")
    r.table(["Toán tử", "Cách tập trung lân cận"], [
        ["Random", "Tháo một nhóm yêu cầu đã xếp và thêm các yêu cầu còn thiếu"],
        ["Class", "Ưu tiên lớp của một yêu cầu chưa xếp"],
        ["Teacher", "Ưu tiên lịch của giáo viên có thể dạy yêu cầu mục tiêu"],
        ["Conflict", "Tháo blockers của một vị trí chèn tiềm năng, rồi mở rộng nhóm"],
    ], [1.15, 5.65], left_columns=(0, 1))
    r.p("Mỗi lân cận đều chứa ít nhất một yêu cầu chưa xếp. Nếu chỉ di chuyển những yêu cầu đã có mà không cho phép đưa yêu cầu mới vào, cardinality không thể tăng. Bản mặc định cho tối đa 80 request được thay đổi trong một bài repair, phần còn lại được cố định đúng lịch hiện tại. Lịch xuất phát là một lượt Greedy trọn vẹn cùng các thứ tự khác trong max(0,03 giây; 15% ngân sách). CP-SAT giải bài sửa trong tối đa 0,5 giây, kể cả thời gian dựng mô hình; thời gian còn lại của toàn bộ LNS có thể làm giới hạn này nhỏ hơn.")
    r.p("Sau mỗi lượt, trọng số của toán tử vừa dùng được cập nhật theo phần thưởng. Cải thiện incumbent nhận 6; thay đổi cấu hình ngang điểm được chấp nhận nhận 2; các trường hợp còn lại nhận 1. Chọn toán tử theo xác suất tỷ lệ với trọng số. Vì có cơ chế cập nhật này, đây là một dạng LNS có chọn toán tử thích nghi, song không phải bản tái tạo đầy đủ phần mềm ALNS công bố.")
    r.math([sub("w", "j"), " ← 0,8", sub("w", "j"), " + 0,2ρ,       ",
            sub("P", "j"), " = ", frac(sub("w", "j"), sigma("i", sub("w", "i")))])
    r.p("Khi chưa cải thiện lâu, tỷ lệ yêu cầu bị tháo được tăng có giới hạn. Lời giải ngang điểm nhưng khác cấu hình có thể được nhận để mở đường cho lượt tiếp theo. LNS giữ incumbent tốt nhất; nếu một repair hết giờ, lịch gợi ý khả thi giúp tránh làm mất nghiệm hiện có.")
    r.heading("Phân biệt bài con và bài đầy đủ")
    r.p("CP có thể chứng minh tối ưu khi một phần lịch bị cố định, nhưng kết luận đó chỉ áp dụng trong lân cận. Cận của bài con không được đưa vào trường bound của nghiệm toàn cục. Chỉ khi repair thực sự bao phủ bài đầy đủ không có quyết định cố định, hoặc incumbent đạt cận trên toàn cục đã chứng minh, LNS mới có cơ sở cải thiện chứng nhận của bài gốc. Test riêng kiểm tra trường hợp bài con báo OPTIMAL nhưng đầu ra toàn cục vẫn FEASIBLE.")
    r.p("Giới hạn 80 request và 0,5 giây tạo nhiều lần sửa ngắn thay vì một lần sửa rất lớn. Hiệu quả của lựa chọn này phải đọc từ số lần thử và cải thiện theo từng toán tử trong log. Không mặc định phương pháp lai luôn vượt các solver độc lập, đặc biệt dưới ngân sách tổng rất ngắn.")

    nb = chapters_legacy.Numbering(10)
    chapters_legacy.section_bounds(r, nb)
    chapters_legacy.section_hybrid(r, nb)
    nb.page(r, "Kiến trúc và kiểm chứng")
    r.p("Bảy solver nhận cùng Instance, trả cùng Solution và dùng cùng quy tắc thời gian. Định dạng chung chứa ánh xạ request sang giáo viên và tiết bắt đầu, K, trạng thái, cận, seed, thời gian và trace incumbent. Việc chia sẻ đặc tả dữ liệu tránh tình trạng mỗi thuật toán giải một biến thể khác nhau.")
    r.table(["Thành phần", "Trách nhiệm"], [
        ["core.py", "Đọc và ghi tệp; đối tượng dữ liệu; miền bắt đầu; lịch bitmask; validator và cận"],
        ["solvers", "Greedy, CP-SAT, MILP, ILS, SA, CP-LNS, HYB qua cùng một API"],
        ["bounds.py", "Cận sức chứa, cận nới lỏng mẫu buổi, giải đúng bằng luồng và tô cạnh"],
        ["generator.py, generator_v2.py", "Sinh bộ 1 và bộ 2 có seed, metadata, SHA-256 và nghiệm witness khi có"],
        ["scripts/legacy/set1_benchmark.py", "Chạy tuần tự, đo thời gian, kiểm tra nghiệm và ghi CSV/JSON"],
        ["tests", "Đặc tả parser, tài nguyên, biên thời gian, oracle và chứng nhận"],
        ["results", "Log từng lần chạy, môi trường, bảng tổng hợp và biểu đồ"],
    ], [1.65, 5.15], left_columns=(0, 1))
    r.heading("Validator độc lập với cách tìm kiếm")
    r.p("Các heuristic dùng phép toán bit để tăng tốc; validator cuối dùng mảng 60 tiết riêng cho từng lớp và giáo viên. Nó kiểm tra chỉ số request, tư cách môn của lớp, năng lực giáo viên, miền thời gian, biên buổi/ngày và mọi tiết bị chiếm. Tách cách hiện thực này giảm nguy cơ một lỗi bitmask vừa sinh nghiệm sai vừa tự xác nhận nghiệm đúng.")
    r.p("Kiểm thử chủ động tạo lịch trùng lớp, trùng giáo viên, sai chuyên môn, vượt tuần và vượt biên chính sách. Kiểm thử đọc–ghi xác nhận đổi chỉ số 1-based/0-based và từ chối đầu ra lặp. Nghiệm rỗng và thời lượng không thể đặt đều có trường hợp kiểm tra riêng.")
    r.heading("Oracle vét cạn cho các instance nhỏ")
    r.p("Oracle độc lập xét một trường hợp đặc biệt: mỗi yêu cầu chiếm toàn bộ 60 tiết trong policy week. Khi đó một lớp và một giáo viên chỉ tham gia tối đa một yêu cầu. Oracle duyệt mọi quyết định bỏ/chọn giáo viên cho không quá 8 request, dùng tập giáo viên và lớp đã dùng, không gọi Schedule hay solver. Hai mô hình chính xác được so với giá trị tối ưu vét cạn ở cả warm start và cold start.")
    r.p(f"Lần kiểm tra cuối ghi nhận {passed} test được thu thập đã vượt qua, không có test thất bại theo receipt kiểm chứng [D2]. Một test có thể chứa nhiều seed và subtest; số test thu thập không được đánh đồng với số lần giải. Ngoài oracle, bộ kiểm tra còn kiểm tra repair cục bộ không nhận nhầm chứng nhận toàn cục, backend LP không giả làm MILP, model-size skip rõ ràng và LNS đưa được yêu cầu chưa xếp vào lân cận.")
    r.p("Đối chiếu oracle chỉ chứng minh sự khớp trên các trường hợp được xét. Nó bổ sung cho lập luận mô hình và validator, không phải bằng chứng thực nghiệm rằng mọi đầu vào đến 10.000 request đã được bao phủ hay mọi solver sẽ tìm được tối ưu trong giới hạn giây.")

    r.heading("Các lớp kiểm thử bổ sung").paragraph_format.page_break_before = True
    r.table(["Lớp kiểm thử", "Nội dung"], [
        ["Đối chiếu", "Cận nới lỏng và giải đúng được so với CP-SAT trên instance nhỏ"],
        ["Metamorphic [29]", "Đổi nhãn không đổi tối ưu; thêm năng lực dạy không làm giảm; kéo dài khối không làm tăng; hợp hai instance rời cộng tối ưu"],
        ["Bất biến solver", "Mọi lịch hợp lệ, trace không giảm, không phương pháp nào vượt cận"],
        ["Hồi quy", "Chặn lại các lỗi ở mục lỗi phát hiện nhờ thực nghiệm"],
        ["Bộ sinh và chuyển đổi", "Chạy lại cho cùng tệp; giới hạn 100; chuyển đổi trường thật giữ tải lớp và giáo viên"],
    ], [1.7, 5.1], left_columns=(0, 1), size=10)

    # Page 12.
    nb.page(r, "Bộ dữ liệu 1: tổng hợp theo đề")
    r.p(f"Bộ 1 có {len(generated)} instance: 4 họ dữ liệu, 3 quy mô và 5 seed sinh dữ liệu từ 0 đến 4. Mỗi tệp được sinh theo đúng định dạng Chủ đề 8 và có metadata ghi nguồn synthetic_topic8, họ, quy mô, seed, chính sách, số request và SHA-256. Đây là benchmark tổng hợp của dự án, không phải dữ liệu XHSTT hay ITC chính thức.")
    size_rows = []
    for size in ("small", "medium", "large"):
        records = [record for record in generated if record["size"] == size]
        first = records[0]
        size_rows.append([size, first["T"], first["N"], first["M"],
                          f"{min(x['L'] for x in records)}–{max(x['L'] for x in records)}", len(records)])
    r.table(["Quy mô", "T", "N", "M", "Khoảng L thực tế", "Số instance"], size_rows,
            [1.0, .55, .55, .55, 2.05, 2.1], size=10.1)
    r.table(["Họ", "Cơ chế sinh", "Mục đích"], [
        ["planted", "Sinh một lịch bộ phận rồi giữ các yêu cầu đã có vị trí", "Có witness đầy đủ và biết chính xác K* = L"],
        ["mixed", "Thời lượng và năng lực giảng dạy pha trộn", "Trường hợp nền với các nút nghẽn tự nhiên"],
        ["scarce", "Nhiều môn chỉ có một nhóm rất ít giáo viên", "Đánh giá lựa chọn giáo viên và khả năng sửa tắc nghẽn"],
        ["overload", "Tăng số môn mỗi lớp so với cấu hình nền", "Buộc thuật toán chọn tập yêu cầu tốt hơn khi không đủ sức chứa"],
    ], [1.0, 3.1, 2.7], left_columns=(0, 1, 2), size=10)
    r.p("Thời lượng được lấy trong 1–6 tiết với trọng số lần lượt 1, 2, 3, 3, 2, 1. Số giáo viên đủ chuyên môn thường nhỏ để tạo cấu trúc tài nguyên có ý nghĩa; họ scarce tập trung một phần môn vào rất ít giáo viên. Các lựa chọn sinh này được lưu trong mã generator và cần được công khai khi khái quát kết quả.")
    r.heading("Vì sao witness của planted chứng minh tối ưu")
    r.p("Generator trước tiên dựng một lịch khả thi, sau đó tạo instance mới chỉ chứa những cặp lớp–môn đã được đặt thành công. Các assignment cũ được ánh xạ lại request ID và kiểm tra bằng validator độc lập. Vì mọi yêu cầu của instance mới đều có trong witness, K = L; kết hợp cận hiển nhiên K* ≤ L suy ra K* = L. Không lấy nghiệm tốt nhất của một heuristic rồi gọi đó là tối ưu khi nó chưa xếp đủ.")
    r.p("Có 15 instance planted trong bộ 60. Witness đi kèm tệp .solution.txt để người khác xác nhận lập luận trên mà không phải tin một cột metadata. Instance có seed giống nhau được sinh lại đúng dữ liệu và witness. Các họ còn lại không được gán nghiệm tối ưu giả; điểm số của chúng được báo cùng cận hoặc trạng thái solver.")
    r.p("Thí nghiệm hiện tại dùng các tham số đã ghi rõ, chưa tiến hành một quá trình tuning rộng trên train/test riêng. Nếu tiếp tục tối ưu heuristic, nên tách seed dùng để chọn tham số khỏi seed đánh giá cuối để tránh tối ưu quá mức vào bộ test báo cáo.")

    chapters_legacy.section_v2_data(r, nb, data)
    chapters_legacy.section_real_data(r, nb, data)
    chapters_legacy.section_public(r, nb)
    chapters_legacy.section_design(r, nb, data, environment, counts)

    # Page 15.
    nb.page(r, "Kết quả bộ 1: tổng hợp")
    r.p(f"Toàn bộ {len(rows)} nghiệm của thí nghiệm chính hợp lệ theo validator. Bảng dưới được tính trực tiếp từ benchmark.csv sau khi quá trình chạy kết thúc. K̄ và tỷ lệ được tổng hợp theo hai tầng seed rồi instance; OPTIMAL đếm theo lượt. Mỗi phương pháp trong bảng chính có {len(instances)} lượt với seed solver 0; HYB không nằm trong bộ đo này vì được thêm cùng bộ 2 [D1].")
    r.table(["Phương pháp", "K̄", "Xếp được %", "Giây TB", "Gap cap %", "OPTIMAL\nlượt"], [
        [LABEL[m], number(summary[m]["objective"]), number(summary[m]["scheduled_pct"]),
         number(summary[m]["seconds"], 3), number(summary[m]["capacity_gap"]),
         f"{summary[m]['optimal']}/{summary[m]['runs']}"] for m in METHODS
    ], [1.15, .75, 1.05, 1.0, 1.0, 1.85], size=10.2)
    improvement = summary[best_method]["scheduled_pct"] - summary["greedy"]["scheduled_pct"]
    r.p(f"Theo tỷ lệ xếp được trung bình, {LABEL[best_method]} đạt {number(summary[best_method]['scheduled_pct'])}%, cao hơn Greedy {number(improvement)} điểm phần trăm. Đây là chênh lệch điểm phần trăm của tỷ lệ, không phải phần trăm tăng tương đối. {LABEL[fastest]} có thời gian trung bình {number(summary[fastest]['seconds'], 3)} giây; chất lượng và tốc độ cần được xem cùng nhau thay vì gộp thành một thứ hạng duy nhất.")
    r.heading("Các test có nghiệm tối ưu đã biết")
    r.table(["Phương pháp", "Lượt xếp đủ trên planted", "Tỷ lệ đạt witness %"], [
        [LABEL[m], f"{summary[m]['planted_full']}/{summary[m]['planted_runs']}",
         number(100 * summary[m]["planted_full"] / max(1, summary[m]["planted_runs"]))]
        for m in METHODS
    ], [1.5, 2.6, 2.7])
    r.p("Ở planted, không cần dùng heuristic khác để đo khoảng cách đến tối ưu vì witness đã chứng minh K* = L. Khi một phương pháp chưa xếp đủ, đó là thiếu hụt thực sự so với nghiệm tối ưu đã biết trong cùng policy. Với mixed, scarce và overload, nghiệm tốt nhất quan sát được chỉ là incumbent; cận hoặc chứng nhận solver mới cho phép kết luận tối ưu.")
    statuses = sorted({row["status"] for row in rows})
    r.p("Các trạng thái xuất hiện trong dữ liệu chính gồm " + ", ".join(statuses) + ". Những trạng thái chưa chứng minh tối ưu không làm một lịch hợp lệ trở thành vô dụng. Ngược lại, điểm số cao cũng không cho phép đổi FEASIBLE thành OPTIMAL nếu chưa có chứng nhận.")
    r.p("Các bảng ghi điểm và thời gian được giữ đầy đủ theo từng instance và seed trong CSV. Receipt JSON chứa assignment, trace, tham số, lỗi kiểm tra nếu có và hash của input/mã nguồn. Những tệp này cho phép kiểm tra lại một kết luận cụ thể thay vì chỉ nhìn số trung bình trong báo cáo.")

    # Page 16.
    nb.page(r, "Kết quả bộ 1: theo nhóm dữ liệu")
    r.image(chart_dir / "quality_by_family.png", "Hình  Tỷ lệ lớp–môn được xếp theo họ dữ liệu trong thí nghiệm chính [D1]", width=6.6)
    family_rows = []
    family_findings = []
    for family in FAMILIES:
        values = {m: mean(x["scheduled_pct"] for x in averages if x["family"] == family and x["method"] == m) for m in METHODS}
        family_rows.append([FAMILY_LABEL[family], *(number(values[m], 1) for m in METHODS)])
        best_value = max(values.values())
        winners = [LABEL[m] for m in METHODS if abs(values[m] - best_value) < 1e-9]
        family_findings.append(f"{family}: {', '.join(winners)} đạt {number(best_value, 1)}%")
    r.table(["Họ", *[LABEL[m] for m in METHODS]], family_rows,
            [1.55, .8, .85, .75, .75, 1.1, 1.0], size=9.6)
    r.caption("Bảng  Tỷ lệ phần trăm; trung bình seed trong instance rồi trung bình các instance cùng họ.")
    size_rows = []
    for size in ("small", "medium", "large"):
        size_rows.append([size, *(number(mean(x["scheduled_pct"] for x in averages if x["size"] == size and x["method"] == m), 1) for m in METHODS)])
    r.table(["Quy mô", *[LABEL[m] for m in METHODS]], size_rows,
            [1.55, .8, .85, .75, .75, 1.1, 1.0], size=9.6)
    r.p("Mức cao nhất quan sát ở mỗi họ là " + "; ".join(family_findings) + ". Khi nhiều phương pháp cùng điểm sau làm tròn, bảng không cho phép suy ra khác biệt có ý nghĩa thống kê. Bộ test theo họ giúp nhìn các nút nghẽn, nhưng không thay cho đánh giá trên trường học thật.", size=10.7)

    # Page 17.
    nb.page(r, "Kết quả bộ 1: thời gian và diễn biến tìm kiếm")
    r.image(chart_dir / "runtime.png", "Hình  Thời gian thực đo bên ngoài lời gọi solver trong thí nghiệm chính [D1]", width=6.45)
    anytime_description = chart_manifest.get("anytime_caption", "Ca minh họa có mức tăng K lớn nhất so với Greedy; đường là incumbent, không phải trung bình")
    r.image(chart_dir / "anytime.png", "Hình  " + anytime_description + " [D1]", width=6.45)
    worst_method = max(METHODS, key=lambda m: summary[m]["maximum_seconds"])
    r.p(f"Thời gian lớn nhất thực đo là {number(summary[worst_method]['maximum_seconds'], 3)} giây ở {LABEL[worst_method]}, vượt ngân sách {number(budget, 0)} giây. Giới hạn mềm tính cả khởi tạo và dựng mô hình nhưng không cưỡng chế dừng mọi thao tác backend tại đúng deadline. Hình anytime của bộ 1 chọn ca có cải thiện so với Greedy lớn nhất để minh họa; không đại diện cho mức tăng trung bình của bộ test.", size=10.7)
    r.p("Kết quả kết thúc sớm khi chạm cận trên khác với dừng do hết giờ. Một đường phẳng có thể do đã tối ưu, do lân cận không tạo cải thiện, hoặc do phần dựng mô hình chiếm đáng kể ngân sách; phải xem status và log để phân biệt.", size=10.7)

    chapters_legacy.section_v1_supplemental(r, nb, data)
    chapters_legacy.section_v2_results(r, nb, data)
    chapters_legacy.section_v2_statistics(r, nb, data)
    chapters_legacy.section_v2_other(r, nb, data)
    chapters_legacy.section_real_results(r, nb, data)
    chapters_legacy.section_ablation(r, nb, data)
    chapters_legacy.section_bugs(r, nb)
    chapters_suite.section_hyb3_and_tuning(r, nb, suite)
    chapters_suite.section_suite_results(r, nb, suite)

    nb.page(r, "Thảo luận, hạn chế và tái lập")
    r.heading("Nên dùng phương pháp nào")
    r.table(["Tình huống", "Lựa chọn hợp lý theo số đo"], [
        ["Cần lịch gần như tức thì", f"Greedy: gap {number(v2s['main']['greedy']['gap'])}% trên bộ 2 với khoảng {number(v2s['main']['greedy']['wall'])} giây"],
        ["Có vài giây", "HYB v3 hoặc ILS: cùng dẫn đầu trên bộ thống nhất, không khác biệt có ý nghĩa"],
        ["Thời lượng đồng nhất", "Luồng cực đại và tô cạnh (trong HYB): tối ưu có chứng minh"],
        ["Cần chứng nhận trên bài nhỏ", "CP-SAT hoặc MILP, kèm cận nới lỏng"],
        ["Ngân sách dài", "30 giây: ILS, HYB v3, HYB v2, SA, Memetic không khác biệt có ý nghĩa; 120 giây: SA, HYB v2, ILS, HYB v3, Memetic, CP-LNS cũng vậy. CP-SAT và MILP vẫn kém xa"],
        ["Cần ổn định ở mọi loại instance", "HYB v3 ở 5 giây: gap xấu nhất thấp nhất hoặc gần thấp nhất ở mọi loại; ở 120 giây Memetic có instance xấu nhất tốt nhất"],
        ["Policy day hoặc week", "ILS hoặc HYB v3 (không khác biệt có ý nghĩa trên cả D và các loại còn lại); nên khởi tạo bằng nghiệm session"],
    ], [2.2, 4.6], left_columns=(0, 1), size=10)
    r.heading("Hạn chế")
    r.p("Bộ 1 và bộ 2 do chính dự án sinh ra, nên người thiết kế phương pháp cũng là người thiết kế bài thử. Bộ 3 giữ cấu trúc lớp–giáo viên của trường thật nhưng đã bỏ ràng buộc mềm, đổi tuần học và tăng tải; nhóm giáo viên trong các biến thể pool3 là giả định. Phần lớn instance bộ 3 được các phương pháp tốt nhất giải tới cận, nên khả năng phân biệt thấp.")
    r.p("Các lượt dừng theo đồng hồ trên một laptop nên chạy lại sẽ lệch vài yêu cầu. Ở ngân sách 5 giây, instance 3.500 yêu cầu đã sát giới hạn của hiện thực Python khi chạy song song; một số ít lượt SA, ILS hoặc HYB trên các instance lớn thấp hơn Greedy vài yêu cầu, có một lượt HYB đạt 3.260 so với 3.383, vì phần thời gian khởi tạo không đủ cho thứ tự dài trước. Ngân sách là giới hạn mềm, MILP đôi khi vượt xa 5 giây khi dựng mô hình.")
    r.p("Trong bộ 2 main, 67 lượt thuộc hai đoạn liên tiếp bị khựng sau khi nối lại phiên chạy đã được đo lại bằng cùng mã; bản gốc được giữ trong results/legacy/set2/main. Ở bộ 2, nhóm policy chưa có kiểm định và kiểm định theo từng instance chưa hiệu chỉnh đa kiểm định; bộ thống nhất ở mục trước sửa cả hai điểm này và chỉnh tham số chỉ trên phần TUNE.")
    r.heading("Chạy lại")
    r.code("python -m pip install -r requirements-dev.txt\npython scripts/fetch_external_data.py\npython scripts/record_tests.py\npython scripts/legacy/set1_run_experiments.py --supplemental --output results/reproduced\npython scripts/legacy/set2_build.py --bound-time 10 --workers 8\npython scripts/legacy/set2_evaluate.py edge    # rồi main, policy, long\npython scripts/legacy/set2_analyze.py\npython benchmarks/xhstt.py\npython scripts/legacy/set2_evaluate.py main --data data/legacy/set3_xhstt --results results/legacy/set3\npython scripts/legacy/set2_analyze.py --results results/legacy/set3\npython scripts/legacy/set2_ablation.py\npython scripts/suite/evaluate.py main --jobs 4    # rồi sanity, long, policy, policy_all, xlong\npython scripts/suite/analyze.py\npython scripts/suite/audit.py\npython scripts/suite/plot.py --lang vi\npython scripts/report/build_report.py", size=8.6)
    r.p("scripts/legacy/set2_evaluate.py ghi mã băm mã nguồn vào từng lượt và từ chối trộn kết quả đo bằng hai phiên bản khác nhau; muốn đo lại cần chuyển thư mục kết quả cũ đi nơi khác.", size=10.5)

    nb.page(r, "Phạm vi tám tài liệu học phần")
    r.p("Dự án rà soát đủ tám PDF người dùng cung cấp, tổng cộng 350 trang vật lý. Số trang dưới đây là số trang của tệp PDF bắt đầu từ 1. Manifest SHA-256 nằm trong references/course_materials (tệp PDF của học phần không đưa lên kho mã công khai); phần rà soát chi tiết theo trang ở docs/source_review.md. Tài liệu không ghi rõ tác giả hoặc năm được trích bằng tên tệp, không tự gán thông tin thư mục.")
    r.table(["Nguồn", "Tài liệu và số trang", "Cách sử dụng có giới hạn"], [
        ["[1]", "Project topic\n49 trang", "Chủ đề 8 tại trang 25–27 là đặc tả quyết định mô hình"],
        ["[2]", "Week 06 Modelling\n26 trang", "CSP/COP, biến, miền, ràng buộc và nguyên tắc cập nhật/khôi phục"],
        ["[3]", "Week 04–05 Linear Programming\n74 trang", "Nền mô hình tuyến tính; dự án thêm điều kiện nguyên để tạo lịch rời rạc"],
        ["[4]", "Week 10 Constraint Programming\n104 trang", "Model/search, ràng buộc toàn cục, first-fail và CP-SAT; không nói CP-SAT chỉ là AC3"],
        ["[5]", "Bài tập thực hành số 2\n2 trang", "Nội dung SQL/T-SQL môn CSDL IT3090; đã đọc nhưng không dùng làm nguồn thuật toán xếp lịch"],
        ["[6]", "Balanced Course Assignment\n6 trang", "Miền giáo viên và rollback; không lấy mục tiêu cân bằng tải sang Chủ đề 8"],
        ["[7]", "Branch and Bound Algorithm\n37 trang", "Incumbent, cận, cắt nhánh và ý nghĩa chứng nhận tối ưu"],
        ["[8]", "Week 11–12 Heuristic Algorithms\n52 trang", "Greedy, nhiều thứ tự, local search, plateau và nguyên tắc Metropolis"],
    ], [.65, 2.2, 3.95], left_columns=(1, 2), size=10.2)
    r.heading("Đối chiếu tên tệp nguồn")
    for index, name in enumerate(("01-project-topic-1-.pdf", "02-week06-Modelling.pdf",
                                  "03-week04-05-linear-programming-1-.pdf", "04-week10-Constraint-Programming.pdf",
                                  "05-Baitapthuchanh_So2.pdf", "06-Balanced-course-assignment.pdf",
                                  "07-branch-and-bound-algorithm.pdf", "08-week11-12-heuristic.pdf"), 1):
        paragraph = r.p(f"[{index}] {name}", size=9.8)
        paragraph.paragraph_format.space_after = Pt(3)
    r.p("Không có phòng học, tải tối đa giáo viên, tiên quyết môn, yêu cầu đủ tất cả môn hay hàm mục tiêu min–max nào được nhập từ các ví dụ khác vào mô hình cơ sở. Các giả định về khối thời gian được công khai trong phần đặc tả và được thay đổi bằng policy, thay vì ngầm coi chúng là câu chữ của đề.", size=10.6)

    # Page 20: compact bibliography with live hyperlinks, no invented metadata.
    nb.page(r, "Tài liệu tham khảo và hồ sơ thực nghiệm")
    entries = [
        (9, "Google OR-Tools. CP-SAT Solver. Tài liệu chính thức về biến nguyên, solver và trạng thái kết quả.",
         "https://developers.google.com/optimization/cp/cp_solver"),
        (10, "Google OR-Tools. The Job Shop Problem và Flexible Job Shop SAT Example. Interval, NoOverlap và tài nguyên thay thế.",
         "https://github.com/google/or-tools/blob/stable/examples/python/flexible_job_shop_sat.py"),
        (11, "Google OR-Tools. Solving a MIP Problem. Ví dụ MPSolver dùng biến nguyên và backend SCIP.",
         "https://developers.google.com/optimization/mip/mip_example"),
        (12, "Lalescu, L. (2019). The Description of the FET Timetable Generation Algorithm; tài liệu chi tiết đi kèm. Recursive swapping và danh sách hoạt động xung đột.",
         "https://lalescu.ro/liviu/fet/doc/en/generation-algorithm-description.html"),
        (13, "Fonseca, G. H. G., Santos, H. G., Toffolo, T. A. M., Brito, S. S., Souza, M. J. F. (2012). A SA-ILS Approach for the High School Timetabling Problem. PATAT, tr. 493–496.",
         "https://patatconference.org/patat2012/proceedings/5_4.pdf"),
        (14, "Fonseca và cộng sự (2016). GOAL Solver: A Hybrid Local Search Based Solver for High School Timetabling. Annals of Operations Research 239, 77–97. DOI 10.1007/s10479-014-1685-4.",
         "https://doi.org/10.1007/s10479-014-1685-4"),
        (15, "Wouda, N. A., Lan, L. (2023). ALNS: A Python Implementation of the Adaptive Large Neighbourhood Search Metaheuristic. JOSS 8(81), 5028. DOI 10.21105/joss.05028.",
         "https://joss.theoj.org/papers/10.21105/joss.05028"),
        (16, "Dorneles, Á. P., de Araújo, O. C. B., Buriol, L. S. (2014). A Fix-and-Optimize Heuristic for the High School Timetabling Problem. Computers & Operations Research 52, 29–38.",
         "https://doi.org/10.1016/j.cor.2014.06.023"),
        (17, "Post, G. và cộng sự (2014). XHSTT: An XML Archive for High School Timetabling Problems in Different Countries. Annals of Operations Research 218(1), 295–301.",
         "https://doi.org/10.1007/s10479-011-1012-2"),
        (18, "High School Timetabling Project, University of Twente. XHSTT-2014A. Kho benchmark nhân tạo gốc với 9 instance.",
         "https://www.utwente.nl/en/eemcs/dmmp/hstt/archives/XHSTT-2014A/"),
        (19, "High School Timetabling Project, University of Twente. XHSTT-2014. Kho benchmark gốc với 25 instance.",
         "https://www.utwente.nl/en/eemcs/dmmp/hstt/archives/XHSTT-2014/"),
        (20, "High School Timetabling Project, University of Twente. XHSTT Tutorial. Times, resources, events và ngữ nghĩa hard/soft.",
         "https://www.utwente.nl/en/eemcs/dmmp/hstt/tutorial/"),
        (21, "Ceschia, S., Da Ros, F., Di Gaspero, L., Schaerf, A. (2026). Revisiting Local Search for Curriculum-Based Course Timetabling. Computers & Operations Research 195, 107621.",
         "https://doi.org/10.1016/j.cor.2026.107621"),
        (22, "Gilmore, P. C., Gomory, R. E. (1961). A Linear Programming Approach to the Cutting-Stock Problem. Operations Research 9(6), 849–859.",
         "https://doi.org/10.1287/opre.9.6.849"),
        (23, "König, D. (1916). Über Graphen und ihre Anwendung auf Determinantentheorie und Mengenlehre. Mathematische Annalen 77, 453–465.",
         "https://doi.org/10.1007/BF01456961"),
        (24, "Beasley, J. E. OR-Library: class/teacher/venue timetabling (hdtt4–hdtt8).",
         "https://people.brunel.ac.uk/~mastjjb/jeb/orlib/tableinfo.html"),
        (25, "Friedman, M. (1937). The Use of Ranks to Avoid the Assumption of Normality Implicit in the Analysis of Variance. Journal of the American Statistical Association 32(200), 675–701.",
         "https://doi.org/10.1080/01621459.1937.10503522"),
        (26, "Wilcoxon, F. (1945). Individual Comparisons by Ranking Methods. Biometrics Bulletin 1(6), 80–83.",
         "https://doi.org/10.2307/3001968"),
        (27, "Holm, S. (1979). A Simple Sequentially Rejective Multiple Test Procedure. Scandinavian Journal of Statistics 6(2), 65–70.",
         "https://www.jstor.org/stable/4615733"),
        (28, "Demšar, J. (2006). Statistical Comparisons of Classifiers over Multiple Data Sets. Journal of Machine Learning Research 7, 1–30.",
         "https://jmlr.org/papers/v7/demsar06a.html"),
        (29, "Chen, T. Y., Cheung, S. C., Yiu, S. M. (1998). Metamorphic Testing: A New Approach for Generating Next Test Cases. Technical Report HKUST-CS98-01.",
         "https://arxiv.org/abs/2002.12543"),
    ]
    for index, text, url in entries:
        paragraph = r.p(f"[{index}] {text} ", size=9.8)
        paragraph.paragraph_format.space_after = Pt(4)
        paragraph.paragraph_format.line_spacing = 1.02
        r.link(paragraph, "Nguồn trực tuyến", url)
    r.p("Các nguồn [9]–[21] được rà soát ngày 30/11/2026; [22]–[29] là các công trình và kho dữ liệu được trích theo thông tin thư mục. URL, DOI, phạm vi đã kiểm tra và giới hạn truy cập đầy đủ có trong references/sources.json và docs/references.bib. Nguồn [14] được dùng theo metadata/abstract đã kiểm tra; không có tuyên bố đọc toàn bộ bản thuê bao hay tái tạo số liệu của tác giả.", size=9.6)
    r.p("[D1] Hồ sơ thực nghiệm nội bộ: results/legacy/set1/main, repeats, cold_start, stress (bộ 1); results/legacy/set2 (bộ 2); results/legacy/set3 (bộ 3); results/legacy/set2_ablation; results/suite và results/suite_tune (bộ thống nhất). Dữ liệu: data/legacy/set1_synthetic, data/legacy/set2_structured, data/legacy/set3_xhstt, data/suite. [D2] Hồ sơ kiểm chứng: " + test_receipt.relative_to(ROOT).as_posix() + ". Mọi bảng số liệu trong báo cáo được sinh từ các tệp này.", size=9.6)
    chapters_legacy.appendix(r, data["v2"], "Phụ lục A Kết quả từng instance của bộ 2")
    chapters_legacy.appendix(r, data["real"], "Phụ lục B Kết quả từng instance của bộ 3")
    destination = args.output.resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    r.doc.save(destination)
    receipt = {"report": destination.relative_to(ROOT).as_posix(), "total_solver_runs": counts,
               "experiment": experiment.relative_to(ROOT).as_posix(), "n_runs": len(rows),
               "n_instances": len(instances), "test_count": passed,
               "aggregation": "mean seeds per instance/method then equal-weight mean instances",
               "csv_sha256": hashlib.sha256((experiment / "benchmark.csv").read_bytes()).hexdigest(),
               "code_sha256": environment["code_sha256"], "summary": summary,
               "build_source": "scripts/report/build_report.py",
               }
    (destination.parent / "build_receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
    return destination


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=ROOT / "results/legacy/set1/main")
    parser.add_argument("--charts", type=Path, default=ROOT / "results/legacy/set1/charts")
    parser.add_argument("--test-receipt", type=Path, default=ROOT / "results/test_receipt.json")
    parser.add_argument("--tests-count", type=int)
    parser.add_argument("--output", type=Path, default=ROOT / "report/topic8_timetabling_report.docx")
    print(build(parser.parse_args()))


if __name__ == "__main__":
    main()
