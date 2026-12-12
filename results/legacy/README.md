# Kết quả các bộ benchmark trước

Các thư mục ở đây là kết quả của ba bộ benchmark đo bằng bản 7 phương pháp (commit `16c2b53`), trước khi có bộ thống nhất `data/suite`. Nội dung tệp được giữ nguyên như lúc đo, nên đường dẫn ghi bên trong tệp là tên cũ.

| Thư mục hiện tại | Tên cũ (ghi trong tệp) | Dữ liệu | Công cụ |
|---|---|---|---|
| `set1/main`, `repeats`, `cold_start`, `stress`, `charts` | `results/main`, ... | `data/legacy/set1_synthetic`, `data/legacy/set1_stress` (cũ: `data/generated`, `data/stress`) | `scripts/legacy/set1_*.py` |
| `set2/` | `results/v2` | `data/legacy/set2_structured` (cũ: `data/benchmark_v2`) | `scripts/legacy/set2_*.py` |
| `set3/` | `results/real` | `data/legacy/set3_xhstt` (cũ: `data/benchmark_real`) | `benchmarks/xhstt.py`, `scripts/legacy/set2_evaluate.py` |
| `set2_ablation/` | `results/ablation` | `data/legacy/set2_structured` | `scripts/legacy/set2_ablation.py` |

`set1/test_verification.json` và `set1/artifact_verification.json` là hồ sơ kiểm tra của bản 7 phương pháp. Biên nhận test của mã hiện tại nằm ở `results/test_receipt.json`.
