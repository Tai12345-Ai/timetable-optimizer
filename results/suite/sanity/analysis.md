# Suite analysis: group `sanity`

300 runs, 10 instances, code fc0ef71e9a21. Gap is to best_known over all groups.

## Overview (non-uniform instances)

| method | runs | invalid | mean gap % | median | worst | hit % | proven opt % | gap on known-opt | within 1 % by 1 s % | within 1 % at budget % | median s to 1 % | overrun p95 s | overrun max s | runs > 1 s over |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| greedy | 30 | 0 | 0.972 | 0.000 | 9.80 | 90.0 | 90.0 | 0.972 | 73.3 | 90.0 | 0.5 | 0.00 | 0.00 | 0 |
| cp_sat | 30 | 0 | 0.972 | 0.000 | 9.80 | 90.0 | 90.0 | 0.972 | 73.3 | 90.0 | 0.5 | 0.02 | 0.79 | 0 |
| mip | 30 | 0 | 0.972 | 0.000 | 9.80 | 90.0 | 90.0 | 0.972 | 73.3 | 90.0 | 0.5 | 0.00 | 0.01 | 0 |
| ils | 30 | 0 | 0.586 | 0.000 | 6.13 | 90.0 | 90.0 | 0.586 | 73.3 | 90.0 | 0.5 | 0.00 | 0.00 | 0 |
| sa | 30 | 0 | 0.301 | 0.000 | 4.15 | 90.0 | 90.0 | 0.301 | 73.3 | 90.0 | 0.5 | 0.00 | 0.00 | 0 |
| lns | 30 | 0 | 0.972 | 0.000 | 9.80 | 90.0 | 90.0 | 0.972 | 73.3 | 90.0 | 0.5 | 0.00 | 0.82 | 0 |
| tabu_gls | 30 | 0 | 0.923 | 0.000 | 9.30 | 90.0 | 90.0 | 0.923 | 73.3 | 90.0 | 0.5 | 0.02 | 0.02 | 0 |
| memetic | 30 | 0 | 0.762 | 0.000 | 8.95 | 90.0 | 90.0 | 0.762 | 73.3 | 90.0 | 0.5 | 0.02 | 0.07 | 0 |
| hybrid | 30 | 0 | 0.000 | 0.000 | 0.00 | 100.0 | 100.0 | 0.000 | 83.3 | 100.0 | 0.5 | 0.00 | 0.00 | 0 |
| hybrid_v2 | 30 | 0 | 0.000 | 0.000 | 0.00 | 100.0 | 100.0 | 0.000 | 83.3 | 100.0 | 0.5 | 0.00 | 0.00 | 0 |

## Policy day

### Ranking, policy day

10 instances; Friedman chi2 = 9.0, df = 9, p = 0.44

| method | avg rank | mean gap % | hybrid W/T/L | p | p Holm | r |
|---|---|---|---|---|---|---|
| hybrid | 5.10 | 0.000 | best |  |  |  |
| hybrid_v2 | 5.10 | 0.000 | 0/10/0 | 1 | 1 | 0.00 |
| sa | 5.25 | 0.278 | 1/9/0 | 0.32 | 1 | 1.00 |
| ils | 5.35 | 0.535 | 1/9/0 | 0.32 | 1 | 1.00 |
| memetic | 5.45 | 0.872 | 1/9/0 | 0.32 | 1 | 1.00 |
| tabu_gls | 5.55 | 0.908 | 1/9/0 | 0.32 | 1 | 1.00 |
| greedy | 5.80 | 0.980 | 1/9/0 | 0.32 | 1 | 1.00 |
| cp_sat | 5.80 | 0.980 | 1/9/0 | 0.32 | 1 | 1.00 |
| mip | 5.80 | 0.980 | 1/9/0 | 0.32 | 1 | 1.00 |
| lns | 5.80 | 0.980 | 1/9/0 | 0.32 | 1 | 1.00 |

### Ranking A_sanity, policy day

10 instances; Friedman chi2 = 9.0, df = 9, p = 0.44

| method | avg rank | mean gap % | hybrid W/T/L | p | p Holm | r |
|---|---|---|---|---|---|---|
| hybrid | 5.10 | 0.000 | best |  |  |  |
| hybrid_v2 | 5.10 | 0.000 | 0/10/0 | 1 | 1 | 0.00 |
| sa | 5.25 | 0.278 | 1/9/0 | 0.32 | 1 | 1.00 |
| ils | 5.35 | 0.535 | 1/9/0 | 0.32 | 1 | 1.00 |
| memetic | 5.45 | 0.872 | 1/9/0 | 0.32 | 1 | 1.00 |
| tabu_gls | 5.55 | 0.908 | 1/9/0 | 0.32 | 1 | 1.00 |
| greedy | 5.80 | 0.980 | 1/9/0 | 0.32 | 1 | 1.00 |
| cp_sat | 5.80 | 0.980 | 1/9/0 | 0.32 | 1 | 1.00 |
| mip | 5.80 | 0.980 | 1/9/0 | 0.32 | 1 | 1.00 |
| lns | 5.80 | 0.980 | 1/9/0 | 0.32 | 1 | 1.00 |

### hybrid vs hybrid_v2 (paired; W/T/L counts instances where hybrid is better/equal/worse)

| subset | n | hybrid gap % | hybrid_v2 gap % | W/T/L | p | r |
|---|---|---|---|---|---|---|
| all | 10 | 0.000 | 0.000 | 0/10/0 | 1 | 0.00 |
| A_sanity | 10 | 0.000 | 0.000 | 0/10/0 | 1 | 0.00 |

### By category (mean gap %)

| group | n | greedy | cp_sat | mip | ils | sa | lns | tabu_gls | memetic | hybrid | hybrid_v2 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A_sanity | 10 | 0.98 | 0.98 | 0.98 | 0.53 | 0.28 | 0.98 | 0.91 | 0.87 | 0.00 | 0.00 |

### Worst instance by category (max gap %)

| group | n | greedy | cp_sat | mip | ils | sa | lns | tabu_gls | memetic | hybrid | hybrid_v2 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A_sanity | 10 | 9.80 | 9.80 | 9.80 | 5.35 | 2.78 | 9.80 | 9.08 | 8.72 | 0.00 | 0.00 |

### By category and level (mean gap %)

| group | n | greedy | cp_sat | mip | ils | sa | lns | tabu_gls | memetic | hybrid | hybrid_v2 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A_sanity L1 | 10 | 0.98 | 0.98 | 0.98 | 0.53 | 0.28 | 0.98 | 0.91 | 0.87 | 0.00 | 0.00 |

## Policy session

### Ranking, policy session

10 instances; Friedman chi2 = 9.0, df = 9, p = 0.44

| method | avg rank | mean gap % | hybrid W/T/L | p | p Holm | r |
|---|---|---|---|---|---|---|
| hybrid | 5.10 | 0.000 | best |  |  |  |
| hybrid_v2 | 5.10 | 0.000 | 0/10/0 | 1 | 1 | 0.00 |
| sa | 5.25 | 0.210 | 1/9/0 | 0.32 | 1 | 1.00 |
| memetic | 5.35 | 0.520 | 1/9/0 | 0.32 | 1 | 1.00 |
| ils | 5.45 | 0.608 | 1/9/0 | 0.32 | 1 | 1.00 |
| tabu_gls | 5.55 | 0.930 | 1/9/0 | 0.32 | 1 | 1.00 |
| greedy | 5.80 | 0.980 | 1/9/0 | 0.32 | 1 | 1.00 |
| cp_sat | 5.80 | 0.980 | 1/9/0 | 0.32 | 1 | 1.00 |
| mip | 5.80 | 0.980 | 1/9/0 | 0.32 | 1 | 1.00 |
| lns | 5.80 | 0.980 | 1/9/0 | 0.32 | 1 | 1.00 |

### Ranking A_sanity, policy session

10 instances; Friedman chi2 = 9.0, df = 9, p = 0.44

| method | avg rank | mean gap % | hybrid W/T/L | p | p Holm | r |
|---|---|---|---|---|---|---|
| hybrid | 5.10 | 0.000 | best |  |  |  |
| hybrid_v2 | 5.10 | 0.000 | 0/10/0 | 1 | 1 | 0.00 |
| sa | 5.25 | 0.210 | 1/9/0 | 0.32 | 1 | 1.00 |
| memetic | 5.35 | 0.520 | 1/9/0 | 0.32 | 1 | 1.00 |
| ils | 5.45 | 0.608 | 1/9/0 | 0.32 | 1 | 1.00 |
| tabu_gls | 5.55 | 0.930 | 1/9/0 | 0.32 | 1 | 1.00 |
| greedy | 5.80 | 0.980 | 1/9/0 | 0.32 | 1 | 1.00 |
| cp_sat | 5.80 | 0.980 | 1/9/0 | 0.32 | 1 | 1.00 |
| mip | 5.80 | 0.980 | 1/9/0 | 0.32 | 1 | 1.00 |
| lns | 5.80 | 0.980 | 1/9/0 | 0.32 | 1 | 1.00 |

### hybrid vs hybrid_v2 (paired; W/T/L counts instances where hybrid is better/equal/worse)

| subset | n | hybrid gap % | hybrid_v2 gap % | W/T/L | p | r |
|---|---|---|---|---|---|---|
| all | 10 | 0.000 | 0.000 | 0/10/0 | 1 | 0.00 |
| A_sanity | 10 | 0.000 | 0.000 | 0/10/0 | 1 | 0.00 |

### By category (mean gap %)

| group | n | greedy | cp_sat | mip | ils | sa | lns | tabu_gls | memetic | hybrid | hybrid_v2 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A_sanity | 10 | 0.98 | 0.98 | 0.98 | 0.61 | 0.21 | 0.98 | 0.93 | 0.52 | 0.00 | 0.00 |

### Worst instance by category (max gap %)

| group | n | greedy | cp_sat | mip | ils | sa | lns | tabu_gls | memetic | hybrid | hybrid_v2 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A_sanity | 10 | 9.80 | 9.80 | 9.80 | 6.08 | 2.10 | 9.80 | 9.30 | 5.20 | 0.00 | 0.00 |

### By category and level (mean gap %)

| group | n | greedy | cp_sat | mip | ils | sa | lns | tabu_gls | memetic | hybrid | hybrid_v2 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A_sanity L1 | 10 | 0.98 | 0.98 | 0.98 | 0.61 | 0.21 | 0.98 | 0.93 | 0.52 | 0.00 | 0.00 |

## Policy week

### Ranking, policy week

10 instances; Friedman chi2 = 9.0, df = 9, p = 0.44

| method | avg rank | mean gap % | hybrid W/T/L | p | p Holm | r |
|---|---|---|---|---|---|---|
| hybrid | 5.10 | 0.000 | best |  |  |  |
| hybrid_v2 | 5.10 | 0.000 | 0/10/0 | 1 | 1 | 0.00 |
| sa | 5.25 | 0.415 | 1/9/0 | 0.32 | 1 | 1.00 |
| ils | 5.35 | 0.613 | 1/9/0 | 0.32 | 1 | 1.00 |
| memetic | 5.45 | 0.895 | 1/9/0 | 0.32 | 1 | 1.00 |
| tabu_gls | 5.55 | 0.930 | 1/9/0 | 0.32 | 1 | 1.00 |
| greedy | 5.80 | 0.957 | 1/9/0 | 0.32 | 1 | 1.00 |
| cp_sat | 5.80 | 0.957 | 1/9/0 | 0.32 | 1 | 1.00 |
| mip | 5.80 | 0.957 | 1/9/0 | 0.32 | 1 | 1.00 |
| lns | 5.80 | 0.957 | 1/9/0 | 0.32 | 1 | 1.00 |

### Ranking A_sanity, policy week

10 instances; Friedman chi2 = 9.0, df = 9, p = 0.44

| method | avg rank | mean gap % | hybrid W/T/L | p | p Holm | r |
|---|---|---|---|---|---|---|
| hybrid | 5.10 | 0.000 | best |  |  |  |
| hybrid_v2 | 5.10 | 0.000 | 0/10/0 | 1 | 1 | 0.00 |
| sa | 5.25 | 0.415 | 1/9/0 | 0.32 | 1 | 1.00 |
| ils | 5.35 | 0.613 | 1/9/0 | 0.32 | 1 | 1.00 |
| memetic | 5.45 | 0.895 | 1/9/0 | 0.32 | 1 | 1.00 |
| tabu_gls | 5.55 | 0.930 | 1/9/0 | 0.32 | 1 | 1.00 |
| greedy | 5.80 | 0.957 | 1/9/0 | 0.32 | 1 | 1.00 |
| cp_sat | 5.80 | 0.957 | 1/9/0 | 0.32 | 1 | 1.00 |
| mip | 5.80 | 0.957 | 1/9/0 | 0.32 | 1 | 1.00 |
| lns | 5.80 | 0.957 | 1/9/0 | 0.32 | 1 | 1.00 |

### hybrid vs hybrid_v2 (paired; W/T/L counts instances where hybrid is better/equal/worse)

| subset | n | hybrid gap % | hybrid_v2 gap % | W/T/L | p | r |
|---|---|---|---|---|---|---|
| all | 10 | 0.000 | 0.000 | 0/10/0 | 1 | 0.00 |
| A_sanity | 10 | 0.000 | 0.000 | 0/10/0 | 1 | 0.00 |

### By category (mean gap %)

| group | n | greedy | cp_sat | mip | ils | sa | lns | tabu_gls | memetic | hybrid | hybrid_v2 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A_sanity | 10 | 0.96 | 0.96 | 0.96 | 0.61 | 0.42 | 0.96 | 0.93 | 0.89 | 0.00 | 0.00 |

### Worst instance by category (max gap %)

| group | n | greedy | cp_sat | mip | ils | sa | lns | tabu_gls | memetic | hybrid | hybrid_v2 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A_sanity | 10 | 9.57 | 9.57 | 9.57 | 6.13 | 4.15 | 9.57 | 9.30 | 8.95 | 0.00 | 0.00 |

### By category and level (mean gap %)

| group | n | greedy | cp_sat | mip | ils | sa | lns | tabu_gls | memetic | hybrid | hybrid_v2 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A_sanity L1 | 10 | 0.96 | 0.96 | 0.96 | 0.61 | 0.42 | 0.96 | 0.93 | 0.89 | 0.00 | 0.00 |

## Anytime (mean gap % to best_known at each checkpoint)

| method | 0.5 s | 1 s |
|---|---|---|
| greedy | 0.97 | 0.97 |
| cp_sat | 0.97 | 0.97 |
| mip | 0.97 | 0.97 |
| ils | 0.81 | 0.59 |
| sa | 0.67 | 0.30 |
| lns | 0.97 | 0.97 |
| tabu_gls | 0.97 | 0.92 |
| memetic | 0.96 | 0.76 |
| hybrid | 0.00 | 0.00 |
| hybrid_v2 | 0.00 | 0.00 |

## Seed variability

| method | mean seed sd of gap | max |
|---|---|---|

## Invalid runs

none
