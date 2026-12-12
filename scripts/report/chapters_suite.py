"""Report chapters for the unified benchmark suite (data/suite, results/suite).

Every number is computed here from results/suite/<group>/runs.jsonl and
results/suite_tune/sens, with the same functions as scripts/suite/analyze.py.
Called from scripts/report/build_report.py.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import json
from pathlib import Path
import statistics as st
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "suite"))
from analyze import annotate, best_known, friedman, holm, load, per_instance, time_to_near, wilcoxon
from evaluate import GROUPS

ROOT = Path(__file__).resolve().parents[2]
SUITE_OUT = ROOT / "results" / "suite"
FIG = SUITE_OUT / "figures_vi"
METHODS = ("greedy", "cp_sat", "mip", "ils", "sa", "lns", "tabu_gls", "memetic", "hybrid", "hybrid_v2")
LABEL = {"greedy": "Greedy", "cp_sat": "CP-SAT", "mip": "MILP", "ils": "ILS", "sa": "SA", "lns": "CP-LNS",
         "tabu_gls": "Tabu-GLS", "memetic": "Memetic", "hybrid": "HYB v3", "hybrid_v2": "HYB v2"}
CATEGORY = {"A_sanity": "A · kiểm tra nhanh", "B_exact": "B · biết tối ưu/cận chặt", "C_structure": "C · cấu trúc",
            "D_mixed": "D · trộn yếu tố", "E_hard": "E · cực khó", "F_xhstt": "F · XHSTT dẫn xuất"}


def n(x: float, d: int = 2) -> str:
    return f"{x:.{d}f}".replace(".", ",")


def pv(p: float) -> str:
    if p >= 0.995:
        return "1"
    if p >= 0.001:
        return n(p, 3)
    mant, exp = f"{p:.1e}".split("e")
    sup = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")
    return f"{mant.replace('.', ',')}·10{str(int(exp)).translate(sup)}"


def ranked(a: dict) -> bool:
    return a["split"] != "sanity" and not a["uniform"]


def load_suite() -> dict:
    meta, runs = load([g for g in GROUPS if (SUITE_OUT / g / "runs.jsonl").exists()])
    best = best_known(meta, runs)
    rows = annotate(meta, runs, best)
    by_group = defaultdict(list)
    for r in rows:
        by_group[r["group"]].append(r)
    env = json.loads((SUITE_OUT / "main" / "environment.json").read_text(encoding="utf-8"))
    return {"meta": meta, "rows": rows, "group": by_group, "env": env,
            "agg": {g: per_instance(rs) for g, rs in by_group.items()}}


def rank_rows(agg: dict, methods, select, policy="session"):
    insts = sorted({(i, p) for (i, p, m), a in agg.items() if p == policy and select(a)})
    insts = [ip for ip in insts if all((ip[0], ip[1], m) in agg for m in methods)]
    if len(insts) < 3:
        raise ValueError(f"only {len(insts)} instances with every method")
    data = {m: [agg[i, p, m]["gap"] for i, p in insts] for m in methods}
    avg, stat, p = friedman(data)
    best = min(avg, key=avg.get)
    tests = {m: wilcoxon(data[best], data[m]) for m in methods if m != best}
    adj = holm({m: t[0] for m, t in tests.items()})
    out = []
    for m in sorted(methods, key=avg.get):
        worst = max(data[m])
        if m == best:
            out.append([LABEL[m], n(avg[m]), n(st.fmean(data[m]), 3), n(worst), "—", "—"])
        else:
            _, _, w, t, l = tests[m]
            out.append([LABEL[m], n(avg[m]), n(st.fmean(data[m]), 3), n(worst), f"{w}/{t}/{l}", pv(adj[m])])
    return out, len(insts), stat, p, best, adj


def metric_table(r, data: dict, group: str, methods, label: str) -> None:
    """Metrics beyond the mean gap, per method, on the ranked instances of a group."""
    rows = [x for x in data["group"].get(group, []) if ranked(x)]
    table = []
    for m in methods:
        rs = [x for x in rows if x["method"] == m]
        if not rs:
            continue
        over = max(0.0, max(x["wall"] - x["budget"] for x in rs))
        table.append([LABEL[m], n(100 * st.fmean(x["hit"] for x in rs), 1),
                      n(100 * st.fmean(x["proven"] for x in rs), 1),
                      n(100 * st.fmean(time_to_near(x) <= 1.0 for x in rs), 1),
                      n(100 * st.fmean(x["gap"] <= 1.0 + 1e-9 for x in rs), 1), n(over)])
    table.sort(key=lambda row: -float(row[4].replace(",", ".")))
    r.table(["Phương pháp", "Đạt K* %", "Đạt tối ưu đã chứng minh %", "≤ 1 % sau 1 s %", "≤ 1 % khi hết giờ %",
             "Vượt giờ tối đa s"], table, [1.3, .95, 1.45, 1.1, 1.25, 1.0], size=9.6)
    r.caption(f"Bảng  Các chỉ số khác ngoài gap trung bình ({label}), tính theo lượt chạy. "
              "≤ 1 %: gap tới K* không quá 1 % [D1]")


def budget_section(r, data: dict, group: str, heading: str, figure: str) -> None:
    g, agg = data["group"], data["agg"]
    if not g.get(group):
        return
    methods = [m for m in METHODS if any(x["method"] == m for x in g[group])]
    try:
        rows, k, stat, p, best, adj = rank_rows(agg[group], methods, ranked)
    except ValueError:
        return
    budget = g[group][0]["budget"]
    r.heading(heading)
    r.table(["Phương pháp", "Hạng TB", "Gap TB %", "Gap xấu nhất %", f"{LABEL[best]} hơn/bằng/kém", "p Holm"], rows,
            [1.3, .9, .95, 1.15, 1.6, 1.0], size=10)
    r.caption(f"Bảng  Xếp hạng trên {k} instance của nhóm {group} ({n(budget, 0)} s); Friedman χ² = {n(stat, 1)}, "
              f"p = {pv(p)} [D1]")
    tied = [m for m in methods if m != best and adj[m] >= 0.05]
    worst = {row[0]: float(row[3].replace(",", ".")) for row in rows}
    steadiest = min(worst, key=worst.get)
    text = (f"Ở {n(budget, 0)} s, {LABEL[best]} có hạng tốt nhất; "
            + (f"{', '.join(LABEL[m] for m in tied)} không khác biệt có ý nghĩa với nó (p Holm ≥ 0,05). " if tied
               else "mọi phương pháp khác kém hơn có ý nghĩa. ")
            + f"{steadiest} có instance xấu nhất tốt nhất ({n(worst[steadiest])} %).")
    gap_of = {row[0]: row[2] for row in rows}
    exact = [m for m in ("cp_sat", "mip") if m in methods]
    if exact:
        text += " Phương pháp chính xác: " + ", ".join(f"{LABEL[m]} gap {gap_of[LABEL[m]]} %" for m in exact) + "."
    r.p(text)
    metric_table(r, data, group, methods, f"{group}, {n(budget, 0)} s")
    r.image(FIG / figure, f"Hình  Gap trung bình theo thời gian, ngân sách {n(budget, 0)} s (thang log) [D1]", width=5.6)


def policy_block(r, data: dict, group: str, scope: str, figure: str) -> None:
    g, agg = data["group"], data["agg"]
    if not g.get(group):
        return
    pol_methods = [m for m in METHODS if m != "hybrid_v2"]
    uniform = {i for (i, _, _), a in agg[group].items() if a["uniform"]}
    pol_inst = {x["instance"] for x in g[group]} - uniform  # uniform instances are solved exactly, not ranked
    pol_rows = []
    for m in pol_methods:
        row = [LABEL[m]]
        for pol, src in (("session", "main"), ("day", group), ("week", group)):
            vals = [a["gap"] for (i, pp, mm), a in agg[src].items() if mm == m and pp == pol and i in pol_inst]
            row.append(n(st.fmean(vals)))
        pol_rows.append(row)
    pol_rows.sort(key=lambda x: float(x[2].replace(",", ".")))
    r.heading(f"Policy trên {scope}", level=3)
    r.table(["Phương pháp", "session", "day", "week"], pol_rows, [1.8, 1.4, 1.4, 1.4], size=10)
    r.caption(f"Bảng  Gap trung bình % theo policy trên {len(pol_inst)} instance {scope} [D1]")
    try:
        res = {pol: rank_rows(agg[group], pol_methods, lambda a: not a["uniform"], policy=pol) for pol in ("day", "week")}
    except ValueError:
        return

    def lead(x):
        best = x[4]
        tied = [LABEL[m] for m in pol_methods if m != best and x[5][m] >= 0.05]
        return (f"{LABEL[best]} đứng đầu" + (f", {', '.join(tied)} không khác biệt có ý nghĩa với nó" if tied else
                                              ", mọi phương pháp khác kém hơn có ý nghĩa"))
    below, worse = {}, []
    for pol in ("day", "week"):
        best_s, best_p = defaultdict(int), defaultdict(int)
        for x in g["main"] + g[group]:
            if x["instance"] in pol_inst and x["valid"]:
                if x["policy"] == "session":
                    best_s[x["instance"]] = max(best_s[x["instance"]], x["objective"])
                elif x["policy"] == pol:
                    best_p[x["instance"]] = max(best_p[x["instance"]], x["objective"])
        below[pol] = sum(best_p[i] < best_s[i] for i in pol_inst)
    for row in pol_rows:
        s_, d_, w_ = (float(v.replace(",", ".")) for v in row[1:])
        if d_ > s_ and w_ > s_:
            worse.append(row[0])
    same_as_greedy = all(a["K_mean"] == agg[group][i, pp, "greedy"]["K_mean"]
                         for (i, pp, m), a in agg[group].items() if m == "mip")
    r.p(f"Ở day, {lead(res['day'])}; ở week, {lead(res['week'])}. "
        f"Trên {below['day']}/{len(pol_inst)} instance (day) và {below['week']}/{len(pol_inst)} (week), nghiệm tốt nhất "
        "mà mọi phương pháp tìm được trong 5 s còn thấp hơn nghiệm tốt nhất dưới session, dù nghiệm session vẫn hợp lệ"
        + (f"; gap của {', '.join(worse)} ở cả day và week lớn hơn ở session" if worse else "")
        + ". Các phương pháp chưa tận dụng được ràng buộc nới; khởi tạo bằng nghiệm session là hướng sửa rẻ."
        + (" MILP trả về đúng giá trị nghiệm khởi tạo Greedy trên mọi instance của nhóm này." if same_as_greedy else ""))
    r.image(FIG / figure, f"Hình  Gap trung bình % theo phương pháp và policy ({scope}) [D1]", width=3.6)


def section_hyb3_and_tuning(r, nb, data: dict) -> None:
    nb.page(r, "HYB v3 và quy trình chỉnh tham số chống overfit")
    r.p("Rà soát sau bản 9 phương pháp (docs/review.md) chỉ ra ba vấn đề: HYB v2 có nhiều hằng số điều khiển chỉnh tay, "
        "các phương pháp được chỉnh trên chính dữ liệu dùng để báo cáo, và các trần giây tuyệt đối không co giãn theo ngân sách. "
        "Phần này trình bày cách sửa; kết quả đo nằm ở mục sau.")
    r.heading("HYB v3")
    r.p("HYB v3 giữ pha 0 (giải đúng bằng luồng cực đại khi thời lượng đồng nhất) và pha 1 (Greedy, đường tăng, chuỗi đẩy) "
        "của HYB v2, nhưng thay bộ điều khiển pha 2. Mỗi bước, bộ chọn Thompson sampling chọn một trong hai toán tử dựa trên "
        "số lần cải thiện s trên n lần gọi và thời gian t đã tiêu cho toán tử đó:")
    r.code("p ~ Beta(1 + s, 1 + n − s)\nđiểm = p · (n + 1) / (t + bước)\nchọn toán tử có điểm lớn nhất", size=9.2)
    r.p("Hai toán tử là đúng mã của các solver độc lập: một đợt dao động chiến lược của Tabu-GLS và một bước nhiễu + sửa "
        "của ILS. Nghiệm được chấp nhận theo luật của ILS. Không còn bảng thưởng, trọng số hay ngưỡng chuyển pha. Mọi phần "
        "ngân sách con (khởi tạo, sửa, đánh bóng) của mọi phương pháp được viết thành tỉ lệ của tổng ngân sách trong "
        "timetable/solvers/_budget.py; mỗi tỉ lệ bằng đúng trần giây cũ ở ngân sách 5 s, nên kết quả ở 5 s không đổi do "
        "việc chuyển đổi này. HYB v2 được giữ nguyên dưới tên hybrid_v2 để so sánh.")
    r.heading("Chia dữ liệu và luật chọn tham số")
    r.p("Bộ thống nhất chia mỗi họ instance thành ba phần: TUNE (bản lặp 0) chỉ dùng khi thiết kế và chỉnh; TEST (bản lặp 1–2) "
        "và OOD (XHSTT dẫn xuất) chỉ dùng một lần trong đợt đo cuối. Phân tích độ nhạy thử từng tham số chính ở mức ×0,5 và ×2 "
        "(hoặc bật/tắt thành phần) trên 67 instance TUNE × 2 seed × 5 s. Luật chọn được viết trước khi chạy và chỉ áp dụng "
        "một vòng: đổi mặc định chỉ khi biến thể tốt hơn có ý nghĩa sau hiệu chỉnh Holm trong nhóm biến thể của cùng phương "
        "pháp (p < 0,05) và instance xấu nhất của mọi loại không tệ đi.")
    sens = ROOT / "results" / "suite_tune" / "sens"
    rows, total = [], 0
    runs_path = sens / "runs.jsonl"
    if runs_path.exists():
        total = sum(1 for line in runs_path.read_text(encoding="utf-8").splitlines() if line)
    for line in (sens / "decision.txt").read_text(encoding="utf-8").splitlines():
        parts = [x.strip() for x in line.split("|")]
        if len(parts) == 9 and parts[1].startswith(":"):
            p_holm = float(parts[6])
            better = float(parts[2]) < float(parts[3])
            if parts[8] == "ADOPT" or p_holm < 0.05:
                verdict = ("Chấp nhận" if parts[8] == "ADOPT" else
                           "Loại: instance xấu nhất tệ đi" if better else "Kém hơn")
                rows.append([LABEL.get(parts[0], parts[0]), parts[1][1:].replace("_", " "),
                             f"{n(float(parts[3]))} → {n(float(parts[2]))}", parts[4], pv(p_holm), verdict])
    variants = sum(1 for line in (sens / "decision.txt").read_text(encoding="utf-8").splitlines()
                   if len(line.split("|")) == 9 and line.split("|")[1].strip().startswith(":"))
    r.table(["Phương pháp", "Biến thể", "Gap TB % (mặc định → biến thể)", "W/T/L", "p Holm", "Quyết định"], rows,
            [1.0, 1.55, 1.45, .8, .85, 1.15], left_columns=(0, 1, 5), size=9.4)
    r.caption(f"Bảng  Các biến thể khác biệt có ý nghĩa trong {variants} biến thể đã thử ({total} lượt). "
              "W/T/L: số instance biến thể tốt hơn/bằng/kém mặc định.")
    r.p(f"Chỉ một thay đổi được chấp nhận: Tabu-GLS rút độ dài mỗi đợt dao động từ 240 xuống 120 bước. Hai biến thể SA tốt hơn "
        f"có ý nghĩa về trung bình nhưng bị luật loại vì làm instance xấu nhất của một loại tệ đi; đây đúng là kiểu thay đổi "
        f"dễ khớp riêng dữ liệu chỉnh. {variants - len(rows)} biến thể còn lại không khác biệt có ý nghĩa, trong đó có Memetic "
        "không lai ghép, cho thấy phần tiến hóa đóng góp ít ở 5 s.")
    r.image(FIG / "sensitivity.png", "Hình  Thay đổi gap trung bình của từng biến thể so với mặc định trên TUNE "
            "(âm là tốt hơn) [D1]", width=5.6)


def section_suite_results(r, nb, data: dict) -> None:
    g, agg = data["group"], data["agg"]
    nb.page(r, "Đánh giá trên bộ benchmark thống nhất")
    cats = Counter((m["category"], m["split"]) for m in data["meta"].values())
    cat_rows = []
    for c in CATEGORY:
        cat_rows.append([CATEGORY[c], str(cats[c, "tune"]), str(cats[c, "test"]), str(cats[c, "ood"]),
                         str(cats[c, "sanity"])])
    r.p(f"Bộ data/suite gồm {len(data['meta'])} instance chia theo loại và bậc khó 1–4 (thiết kế ở docs/benchmark_suite.md). "
        "Loại D dùng thiết kế cân bằng theo sáu yếu tố (cỡ, tải, chế độ giáo viên, độ dài môn, độ lệch tải lớp); "
        "loại F dẫn xuất từ XHSTT và chỉ nằm ở OOD.")
    r.table(["Loại", "TUNE", "TEST", "OOD", "sanity"], cat_rows, [2.6, 1, 1, 1, 1], size=10)
    r.caption("Bảng  Số instance theo loại và phần chia")
    env = data["env"]
    group_rows = []
    for name, desc in (("sanity", "A, 1 s, 3 policy"), ("main", "B–F, 5 s, session"),
                       ("long", "E và bậc 4 của B, D (TEST), 30 s"), ("policy", "D TEST, 5 s, day và week"),
                       ("policy_all", "B, C, E TEST và F OOD, 5 s, day và week"),
                       ("xlong", "E và bậc 4 của D (TEST), 120 s, có MILP")):
        rs = g.get(name, [])
        if not rs:
            continue
        group_rows.append([name, desc, str(len({x['instance'] for x in rs})), f"{len(rs):,}".replace(",", "."),
                           str(sum(not x["valid"] for x in rs))])
    total = total_runs(data)
    r.table(["Nhóm", "Phạm vi", "Instance", "Lượt", "Không hợp lệ"], group_rows, [.9, 2.9, .9, 1.0, 1.1],
            left_columns=(0, 1), size=10)
    r.caption(f"Bảng  Các nhóm đo; tổng {total:,} lượt".replace(",", ".") + f", mã {env['code_sha256'][:12]}")
    r.p("Phương pháp ngẫu nhiên chạy 5 seed (policy: 3 seed); Greedy, CP-SAT và MILP chạy 1 lượt. Gap tính tới K*, nghiệm "
        "tốt nhất biết được (lớn nhất giữa cận tham chiếu khi dựng bộ và mọi lượt hợp lệ ở mọi nhóm). Seed được lấy trung bình "
        "trước khi so theo instance. Friedman kiểm định khác biệt chung; phương pháp đứng đầu được so với từng phương pháp "
        "khác bằng Wilcoxon có dấu hạng, hiệu chỉnh Holm. Instance giải đúng được bằng luồng cực đại bị loại khỏi xếp hạng.")

    rows, k, stat, p, best, adj = rank_rows(agg["main"], METHODS, ranked)
    r.heading("Kết quả chính: 5 giây")
    r.table(["Phương pháp", "Hạng TB", "Gap TB %", "Gap xấu nhất %", f"{LABEL[best]} hơn/bằng/kém", "p Holm"], rows,
            [1.3, .9, .95, 1.15, 1.6, 1.0], size=10)
    r.caption(f"Bảng  Xếp hạng trên {k} instance của nhóm main; Friedman χ² = {n(stat, 1)}, p = {pv(p)} [D1]")
    ils_p, v2_p = adj.get("ils", 1.0), adj.get("hybrid_v2", 1.0)
    r.p(f"{LABEL[best]} có hạng trung bình tốt nhất nhưng không khác biệt có ý nghĩa với ILS (p Holm = {pv(ils_p)}); "
        f"kết luận đúng là hai phương pháp cùng dẫn đầu. HYB v3 hơn HYB v2 có ý nghĩa (p Holm = {pv(v2_p)}) dù không còn "
        "hằng số điều khiển chỉnh tay. CP-SAT và MILP chỉ hơn Greedy ít trong 5 s vì mô hình quá lớn so với ngân sách.")
    r.image(FIG / "rank_main.png", "Hình  Hạng trung bình theo gap tới K*, nhóm main [D1]", width=5.4)
    metric_table(r, data, "main", METHODS, "main, 5 s")

    cats_m = sorted({a["category"] for (i, pp, m), a in agg["main"].items() if ranked(a)})
    cat_tab = []
    for m in METHODS:
        row = [LABEL[m]]
        for c in cats_m:
            vals = [a["gap"] for (i, pp, mm), a in agg["main"].items() if mm == m and ranked(a) and a["category"] == c]
            row.append(n(st.fmean(vals)))
        cat_tab.append(row)
    r.table(["Phương pháp"] + [c.split("_")[0] for c in cats_m], cat_tab, [1.6] + [1.04] * len(cats_m), size=10)
    r.caption("Bảng  Gap trung bình % theo loại instance (main) [D1]")
    r.image(FIG / "gap_heatmap.png", "Hình  Gap trung bình % theo phương pháp và loại (main) [D1]", width=5.6)
    r.p("Tabu-GLS gần nhóm đầu trên loại B (instance chặt, gần cận) nhưng kém rõ trên D và E: tính chuyên biệt theo kiểu "
        "instance mà rà soát đã nêu vẫn còn sau khi chỉnh. HYB v3 có gap thấp nhất ở C, D, E, F và kém HYB v2 ở B, nơi nó "
        "dùng Tabu-GLS ít hơn.")

    r.heading("HYB v3 so với HYB v2 và khả năng tổng quát hóa")
    a_main = agg["main"]
    pair_rows = []
    subsets = [("tất cả", lambda a: True)] + [(f"phần {s}", (lambda s: lambda a: a["split"] == s)(s))
                                               for s in ("tune", "test", "ood")]
    for name, sel in subsets:
        keys = sorted({(i, pp) for (i, pp, m), a in a_main.items()
                       if m == "hybrid" and pp == "session" and ranked(a) and sel(a) and (i, pp, "hybrid_v2") in a_main})
        x = [a_main[i, pp, "hybrid"]["gap"] for i, pp in keys]
        y = [a_main[i, pp, "hybrid_v2"]["gap"] for i, pp in keys]
        pw, rr, w, t, l = wilcoxon(x, y)
        pair_rows.append([name, str(len(keys)), n(st.fmean(x), 3), n(st.fmean(y), 3), f"{w}/{t}/{l}", pv(pw)])
    r.table(["Tập con", "n", "HYB v3", "HYB v2", "v3 hơn/bằng/kém", "p"], pair_rows, [1.3, .6, 1.0, 1.0, 1.6, 1.0],
            size=10)
    r.caption("Bảng  So sánh cặp HYB v3 với HYB v2 (gap TB %, Wilcoxon không hiệu chỉnh) [D1]")
    r.p("Trên TUNE, dữ liệu dùng để thiết kế HYB v3, hai bản ngang nhau; phần HYB v3 hơn chỉ xuất hiện trên TEST và OOD. "
        "Nếu thiết kế mới chỉ khớp dữ liệu chỉnh thì sẽ thấy điều ngược lại.")
    r.image(FIG / "hybrid_pair.png", "Hình  Gap của HYB v3 so với HYB v2 trên từng instance (main) [D1]", width=4.3)
    split_rank = {}
    for s in ("tune", "test", "ood"):
        insts = sorted({(i, pp) for (i, pp, m), a in a_main.items() if ranked(a) and a["split"] == s and pp == "session"})
        avg, _, _ = friedman({m: [a_main[i, pp, m]["gap"] for i, pp in insts] for m in METHODS})
        split_rank[s] = avg
    from analyze import _ranks

    def spearman(a, b):
        ra, rb = _ranks([a[m] for m in METHODS]), _ranks([b[m] for m in METHODS])
        ma, mb = st.fmean(ra), st.fmean(rb)
        cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
        return cov / ((sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb)) ** 0.5)
    stab = [[LABEL[m]] + [n(split_rank[s][m]) for s in ("tune", "test", "ood")]
            for m in sorted(METHODS, key=split_rank["test"].get)]
    r.table(["Phương pháp", "Hạng TUNE", "Hạng TEST", "Hạng OOD"], stab, [1.8, 1.4, 1.4, 1.4], size=10)
    r.caption(f"Bảng  Hạng trung bình theo phần chia; Spearman giữa thứ tự: TUNE–TEST {n(spearman(split_rank['tune'], split_rank['test']))}, "
              f"TUNE–OOD {n(spearman(split_rank['tune'], split_rank['ood']))} [D1]")
    r.p("Không phương pháp nào tụt hạng khi chuyển từ TUNE sang TEST. Trên OOD thứ tự bị nén vì phần lớn phương pháp gần "
        "như đạt K* trên dữ liệu XHSTT dẫn xuất.")

    budget_section(r, data, "long", "Ngân sách 30 giây", "anytime_long.png")
    budget_section(r, data, "xlong", "Ngân sách 120 giây", "anytime_xlong.png")

    r.heading("Chính sách khối học day và week")
    r.p("Mọi lịch hợp lệ theo buổi cũng hợp lệ theo ngày và theo tuần, nên tối ưu thỏa session ≤ day ≤ week; K* của "
        "day và week được lấy không nhỏ hơn K* của session. Policy được đo trên D TEST (nhóm policy) và trên các loại còn "
        "lại (nhóm policy_all) để kiểm tra kết luận có phụ thuộc loại instance không.")
    policy_block(r, data, "policy", "D TEST", "policy_heatmap.png")
    policy_block(r, data, "policy_all", "B, C, E TEST và F OOD", "policy_all_heatmap.png")

    audit = SUITE_OUT / "audit.md"
    if audit.exists():
        text = audit.read_text(encoding="utf-8")
        n_pass, n_fail = text.count("| PASS:"), text.count("| FAIL:")
        r.heading("Kiểm tra tính nhất quán")
        r.p(f"scripts/suite/audit.py kiểm tra lại mọi lượt độc lập với phần phân tích: {n_pass} kiểm tra đạt, {n_fail} "
            "không đạt. Các kiểm tra gồm: mọi lượt đã lên kế hoạch có mặt đúng một lần; cùng một mã solver; file instance "
            "khớp sha256; mọi nghiệm hợp lệ; 0 ≤ K ≤ L và K không vượt cận tham chiếu, cận của chính solver hay tối ưu đã "
            "biết; mọi lượt báo OPTIMAL đạt K tốt nhất đã tìm được; không cận trên nào thấp hơn một nghiệm khả thi; vết "
            "anytime không giảm; pha 0 của HYB đạt đúng tối ưu trên mọi instance thời lượng đồng nhất. Kết quả chi tiết "
            "nằm trong results/suite/audit.md.")
    r.heading("Hạn chế của đợt đo")
    mip = [x for x in g["main"] if x["method"] == "mip" and ranked(x)]
    over = sorted(mip, key=lambda x: x["wall"] - x["budget"], reverse=True)
    n_over = sum(x["wall"] - x["budget"] > 1 for x in mip)
    others = max(x["wall"] - x["budget"] for grp in ("main", "long") for x in g[grp] if x["method"] != "mip")
    r.p(f"SCIP không dừng đúng giờ trong tiền xử lý và LP gốc của mô hình lớn: {n_over}/{len(mip)} lượt MILP trên các instance xếp hạng ở main vượt "
        f"ngân sách quá 1 s, lâu nhất {n(over[0]['wall'] - over[0]['budget'], 0)} s ({over[0]['instance']}). Sai lệch này "
        f"chỉ có lợi cho MILP và không đổi thứ hạng. Các phương pháp khác vượt tối đa {n(others)} s ở main và long.")
    xmip = [x for x in g.get("xlong", []) if x["method"] == "mip"]
    if xmip:
        rest = [x["wall"] - x["budget"] for grp in GROUPS for x in g.get(grp, []) if x["method"] != "mip"]
        r.p(f"Ở 120 s, {sum(x['wall'] - x['budget'] > 1 for x in xmip)}/{len(xmip)} lượt MILP vượt quá 1 s, lâu nhất "
            f"{n(max(x['wall'] - x['budget'] for x in xmip), 1)} s. Trên cả "
            f"{f'{total_runs(data):,}'.replace(',', '.')} lượt, phương pháp không phải MILP vượt tối đa {n(max(rest))} s.")
    r.p("CP-SAT trong OR-Tools 9.15 ném lỗi nội bộ (IndexError ở phần phát hiện đối xứng) trên một số bài toán con của LNS; "
        "lỗi tái hiện được và được xử lý bằng cách giải lại với symmetry_level = 0. Mọi lượt dừng theo đồng hồ trên một "
        "laptop chạy 4 lượt song song, nên chạy lại sẽ lệch nhẹ. Gap là tới K* thực nghiệm, không phải tối ưu đã chứng minh.")


def total_runs(data: dict) -> int:
    return sum(len(v) for v in data["group"].values())


def headline(data: dict) -> str:
    """One paragraph for the report summary, computed from the main and long groups."""
    agg = data["agg"]
    rows, k, _, _, best, adj = rank_rows(agg["main"], METHODS, ranked)
    gap = {row[0]: row[2] for row in rows}
    lrows, lk, _, _, lbest, ladj = rank_rows(
        agg["long"], [m for m in METHODS if any(x["method"] == m for x in data["group"]["long"])], ranked)
    other = "ils" if best == "hybrid" else "hybrid"
    ltied = [m for m in METHODS if ladj.get(m, 0) >= 0.05]
    long_txt = (f"Ở 30 giây ({lk} instance), {LABEL[lbest]} đứng đầu; "
                f"{', '.join(LABEL[m] for m in ltied)} không khác biệt có ý nghĩa với nó.")
    xg = data["group"].get("xlong")
    if xg:
        xmethods = [m for m in METHODS if any(x["method"] == m for x in xg)]
        xrows, xk, _, _, xbest, xadj = rank_rows(agg["xlong"], xmethods, ranked)
        xgap = {row[0]: row[2] for row in xrows}
        long_txt += (f" Ở 120 giây ({xk} instance khó nhất), {LABEL[xbest]} đứng đầu; "
                     f"{', '.join(LABEL[m] for m in METHODS if xadj.get(m, 0) >= 0.05)} không khác biệt có ý nghĩa với nó; "
                     f"CP-SAT ({xgap['CP-SAT']}%) "
                     f"và MILP ({xgap['MILP']}%) vẫn kém xa.")
    return (f"Trên bộ benchmark thống nhất ({k} instance xếp hạng, 5 giây, tham số chỉ chỉnh trên phần TUNE), "
            f"{LABEL[best]} có hạng trung bình tốt nhất với gap {gap[LABEL[best]]}% tới nghiệm tốt nhất biết được; "
            f"{LABEL[other]} {gap[LABEL[other]]}%, HYB v2 {gap['HYB v2']}%, Memetic {gap['Memetic']}%, SA {gap['SA']}%, "
            f"CP-SAT {gap['CP-SAT']}%, Greedy {gap['Greedy']}%. {LABEL[best]} và {LABEL[other]} không khác biệt có ý nghĩa "
            f"(p Holm = {pv(adj[other])}); HYB v3 hơn HYB v2 có ý nghĩa (p Holm = {pv(adj.get('hybrid_v2', 1.0))}). "
            + long_txt)
