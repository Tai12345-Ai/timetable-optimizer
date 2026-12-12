"""Local Streamlit demonstration. Start: streamlit run app.py"""
from pathlib import Path
import json

import pandas as pd
import streamlit as st

from timetable.core import (parse_instance, solution_dict, solution_text, validate_solution,
                            cardinality_upper_bound, POLICIES)
from timetable.solvers import solve

ROOT = Path(__file__).resolve().parent
st.set_page_config(page_title="Xếp thời khóa biểu", page_icon="📅", layout="wide")
st.title("Phân công giáo viên và xếp thời khóa biểu")
st.caption("Chủ đề 8 · Tối đa số lớp–môn được xếp · 5 ngày × 12 tiết · Chạy trên CPU")

LABELS = {
    "[Nhóm 1 · Exact IP] MILP (SCIP phân rã biến)": "mip",
    "[Nhóm 2 · CP & Matheuristic] CP-SAT": "cp_sat",
    "[Nhóm 2 · CP & Matheuristic] CP-LNS (Conflict-Cluster)": "lns",
    "[Nhóm 3 · Heuristic & Quỹ đạo] Greedy": "greedy",
    "[Nhóm 3 · Heuristic & Quỹ đạo] ILS (Dirty + Augment)": "ils",
    "[Nhóm 3 · Heuristic & Quỹ đạo] Simulated Annealing": "sa",
    "[Nhóm 4 · Trí nhớ & Quần thể] Tabu-GLS (Strategic Oscillation)": "tabu_gls",
    "[Nhóm 4 · Trí nhớ & Quần thể] Memetic (Crossover + Path Relinking)": "memetic",
    "[Nhóm 4 · Lai ghép] HYB v2 (Flow + Tabu-GLS + Dirty-ILS/SA)": "hybrid",
}
POLICY_LABELS = {"Trong cùng một buổi (6 tiết)": "session",
                 "Trong cùng một ngày (12 tiết)": "day", "Liên tục trên 60 tiết": "week"}
with st.sidebar:
    st.header("Dữ liệu và phương pháp")
    uploaded = st.file_uploader("Tải input theo định dạng đề", type=["txt"])
    examples = [ROOT / "data/examples/sample.txt"] + sorted(
        p for p in (ROOT / "data/legacy/set1_synthetic").glob("*.txt") if not p.name.endswith(".solution.txt"))
    selected = st.selectbox("Hoặc chọn bộ dữ liệu đi kèm", examples, format_func=lambda p: p.stem)
    method_label = st.selectbox("Thuật toán", list(LABELS), index=1)
    policy_label = st.selectbox("Quy ước giới hạn block", list(POLICY_LABELS))
    time_limit = st.slider("Ngân sách thời gian (giây)", 1, 60, 5)
    seed = st.number_input("Seed", min_value=0, max_value=2_000_000_000, value=0, step=1)
    workers = st.number_input("Luồng CP-SAT", min_value=1, max_value=8, value=1, step=1)
    run = st.button("Tạo thời khóa biểu", type="primary", width="stretch")
    st.caption("Bộ thực nghiệm dùng một luồng cho mỗi solver. Giữ cùng quy ước block khi so sánh.")

try:
    raw = uploaded.getvalue().decode("utf-8-sig") if uploaded else selected.read_text(encoding="utf-8")
    name = Path(uploaded.name).stem if uploaded else selected.stem
    if len(raw) > 2_000_000:
        raise ValueError("Input vượt giới hạn 2 MB cho demo")
    instance = parse_instance(raw, name)
except (ValueError, OSError, UnicodeDecodeError) as exc:
    st.error(f"Không đọc được dữ liệu: {exc}")
    st.stop()

policy = POLICY_LABELS[policy_label]
summary = st.columns(4)
for col, label, value in zip(summary, ["Giáo viên", "Lớp", "Môn", "Lớp–môn cần xếp"],
                             [instance.n_teachers, instance.n_classes, instance.n_subjects, instance.n_requests]):
    col.metric(label, value)
with st.expander("Xem dữ liệu đầu vào"):
    st.code(raw, language=None)

signature = (raw, policy, method_label, int(seed), int(time_limit), int(workers))
if run:
    with st.spinner("Đang tạo lịch và kiểm tra ràng buộc..."):
        try:
            solution = solve(instance, method=LABELS[method_label], time_limit=float(time_limit),
                             seed=int(seed), policy=policy, workers=int(workers))
            errors = validate_solution(instance, solution, policy)
            if errors:
                st.error("Kết quả không hợp lệ: " + "; ".join(errors[:5]))
                st.stop()
            st.session_state["last_run"] = (signature, solution)
        except Exception as exc:
            st.error(f"Không chạy được thuật toán: {type(exc).__name__}: {exc}")
            st.stop()

last = st.session_state.get("last_run")
if last is None or last[0] != signature:
    st.info("Chọn dữ liệu và thuật toán, sau đó nhấn Tạo thời khóa biểu.")
    st.stop()
solution = last[1]
details = solution_dict(instance, solution, policy)
if solution.status == "OPTIMAL":
    st.success("Lịch hợp lệ và đã chứng minh tối ưu cho mô hình đang chọn.")
elif solution.status in {"FEASIBLE", "UNKNOWN", "BUILD_TIMEOUT", "NOT_SOLVED"}:
    st.info(f"Lịch hiện có hợp lệ. Trạng thái: {solution.status}. Chưa có chứng minh tối ưu.")
else:
    st.warning(f"Trạng thái: {solution.status}. Xem chi tiết để biết giới hạn hoặc lỗi phụ thuộc.")
stats = st.columns(4)
stats[0].metric("Đã xếp", f"{solution.objective}/{instance.n_requests}")
stats[1].metric("Thời gian thực tế", f"{solution.wall_time:.3f} s")
stats[2].metric("Cận trên", solution.bound if solution.bound is not None else "Chưa có")
stats[3].metric("Vi phạm", 0)

table_tab, unscheduled_tab, trace_tab, detail_tab = st.tabs(
    ["Thời khóa biểu", "Chưa xếp", "Tiến trình tìm kiếm", "Chi tiết kết quả"])
with table_tab:
    view = st.radio("Xem theo", ["Lớp", "Giáo viên"], horizontal=True)
    count = instance.n_classes if view == "Lớp" else instance.n_teachers
    resource = st.selectbox(view, list(range(1, count + 1)))
    cells = [["" for _ in range(5)] for _ in range(12)]
    colors = [["" for _ in range(5)] for _ in range(12)]
    palette = ["#dbeafe", "#dcfce7", "#fef3c7", "#f3e8ff", "#ffe4e6", "#cffafe", "#f1f5f9"]
    for row in details["assignments"]:
        if (row["class"] if view == "Lớp" else row["teacher"]) != resource:
            continue
        label = f"Môn {row['subject']} · " + (f"GV {row['teacher']}" if view == "Lớp" else f"Lớp {row['class']}")
        for period in range(row["start"] - 1, row["start"] - 1 + row["duration"]):
            p, d = period % 12, period // 12
            cells[p][d] = label
            colors[p][d] = f"background-color: {palette[(row['subject'] - 1) % len(palette)]}; color: #172033"
    frame = pd.DataFrame(cells, columns=["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6"],
                         index=[f"Sáng {i}" for i in range(1, 7)] + [f"Chiều {i}" for i in range(1, 7)])
    style = frame.style.apply(lambda _: pd.DataFrame(colors, index=frame.index, columns=frame.columns), axis=None)
    st.dataframe(style, width="stretch", height=500)
with unscheduled_tab:
    rows = []
    for r in details["unscheduled"]:
        reason = ("Không có giáo viên đủ chuyên môn" if not r["eligible_teachers"] else
                  "Thời lượng vượt giới hạn block đang chọn" if r["duration"] > POLICIES[policy] else
                  "Chưa được xếp trong nghiệm hiện tại")
        rows.append({"Lớp": r["class"], "Môn": r["subject"], "Số tiết": r["duration"],
                     "GV có thể dạy": ", ".join(map(str, r["eligible_teachers"])), "Ghi chú": reason})
    if rows:
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
    else:
        st.success("Đã xếp toàn bộ lớp–môn.")
with trace_tab:
    if solution.trace:
        history = pd.DataFrame(solution.trace).groupby("time")["objective"].max().sort_index()
        st.line_chart(history.rename("Lớp–môn đã xếp"), x_label="Thời gian (giây)")
    st.caption("Đường biểu diễn lưu các mốc cải thiện nghiệm tốt nhất. MILP chỉ ghi mốc cuối khi backend không cung cấp callback.")
with detail_tab:
    st.json(details)

download = st.columns(2)
download[0].download_button("Tải output theo đề (.txt)", solution_text(instance, solution),
                             file_name=f"{name}_{solution.method}.solution.txt", mime="text/plain")
download[1].download_button("Tải kết quả và tiến trình (.json)",
                            json.dumps(details, ensure_ascii=False, indent=2),
                            file_name=f"{name}_{solution.method}.json", mime="application/json")

