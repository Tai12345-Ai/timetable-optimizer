# Suite analysis: group `long`

936 runs, 26 instances, code fc0ef71e9a21. Gap is to best_known over all groups.

## Overview (non-uniform instances)

| method | runs | invalid | mean gap % | median | worst | hit % | proven opt % | gap on known-opt | within 1 % by 1 s % | within 1 % at budget % | median s to 1 % | overrun p95 s | overrun max s | runs > 1 s over |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cp_sat | 26 | 0 | 4.239 | 3.295 | 10.70 | 0.0 | 0.0 | 3.115 | 0.0 | 3.8 | > budget | 0.09 | 0.21 | 0 |
| ils | 130 | 0 | 0.610 | 0.512 | 1.86 | 10.8 | 4.6 | 0.454 | 1.5 | 76.9 | 10 | 0.00 | 0.04 | 0 |
| sa | 130 | 0 | 0.921 | 0.715 | 3.15 | 18.5 | 9.2 | 1.143 | 5.4 | 57.7 | 30 | 0.00 | 0.01 | 0 |
| lns | 130 | 0 | 1.560 | 1.227 | 4.54 | 3.8 | 3.8 | 1.118 | 0.0 | 41.5 | > budget | 0.02 | 0.06 | 0 |
| tabu_gls | 130 | 0 | 1.908 | 1.438 | 6.15 | 4.6 | 3.8 | 0.969 | 1.5 | 42.3 | > budget | 0.06 | 0.14 | 0 |
| memetic | 130 | 0 | 0.832 | 0.790 | 4.04 | 10.0 | 6.2 | 0.726 | 0.8 | 69.2 | 30 | 0.06 | 0.10 | 0 |
| hybrid | 130 | 0 | 0.621 | 0.523 | 1.60 | 13.8 | 8.5 | 0.365 | 0.8 | 77.7 | 10 | 0.03 | 0.07 | 0 |
| hybrid_v2 | 130 | 0 | 0.644 | 0.422 | 2.37 | 13.1 | 7.7 | 0.545 | 1.5 | 76.2 | 30 | 0.04 | 0.10 | 0 |

## Policy session

### Ranking, policy session

26 instances; Friedman chi2 = 85.6, df = 7, p = 9.7e-16

| method | avg rank | mean gap % | ils W/T/L | p | p Holm | r |
|---|---|---|---|---|---|---|
| ils | 3.02 | 0.610 | best |  |  |  |
| hybrid | 3.12 | 0.621 | 14/2/10 | 0.86 | 1 | 0.04 |
| hybrid_v2 | 3.25 | 0.644 | 11/2/13 | 0.55 | 1 | -0.14 |
| sa | 3.83 | 0.921 | 13/1/12 | 0.074 | 0.22 | 0.41 |
| memetic | 4.13 | 0.832 | 18/2/6 | 0.016 | 0.066 | 0.56 |
| tabu_gls | 5.04 | 1.908 | 20/0/6 | 0.001 | 0.005 | 0.74 |
| lns | 5.73 | 1.560 | 24/0/2 | 1.3e-05 | 8e-05 | 0.98 |
| cp_sat | 7.88 | 4.239 | 26/0/0 | 8.3e-06 | 5.8e-05 | 1.00 |

### Ranking B_exact, policy session

6 instances; Friedman chi2 = 31.9, df = 7, p = 4.3e-05

| method | avg rank | mean gap % | ils W/T/L | p | p Holm | r |
|---|---|---|---|---|---|---|
| ils | 2.50 | 0.618 | best |  |  |  |
| tabu_gls | 2.50 | 0.565 | 3/0/3 | 0.75 | 1 | -0.14 |
| hybrid_v2 | 2.67 | 0.627 | 3/0/3 | 0.75 | 1 | -0.14 |
| hybrid | 3.00 | 0.569 | 4/0/2 | 0.92 | 1 | 0.05 |
| memetic | 5.00 | 1.316 | 5/0/1 | 0.046 | 0.19 | 0.90 |
| lns | 5.83 | 1.640 | 6/0/0 | 0.028 | 0.19 | 1.00 |
| sa | 6.50 | 1.843 | 6/0/0 | 0.028 | 0.19 | 1.00 |
| cp_sat | 8.00 | 3.935 | 6/0/0 | 0.028 | 0.19 | 1.00 |

### Ranking D_mixed, policy session

8 instances; Friedman chi2 = 36.4, df = 7, p = 6.2e-06

| method | avg rank | mean gap % | hybrid_v2 W/T/L | p | p Holm | r |
|---|---|---|---|---|---|---|
| hybrid_v2 | 2.81 | 0.382 | best |  |  |  |
| ils | 2.88 | 0.395 | 4/2/2 | 0.75 | 1 | 0.14 |
| sa | 3.00 | 0.526 | 3/1/4 | 1 | 1 | 0.00 |
| hybrid | 3.19 | 0.520 | 2/3/3 | 0.69 | 1 | 0.20 |
| memetic | 4.12 | 0.579 | 6/1/1 | 0.043 | 0.17 | 0.86 |
| lns | 5.62 | 1.343 | 7/0/1 | 0.017 | 0.086 | 0.94 |
| tabu_gls | 6.50 | 2.196 | 8/0/0 | 0.012 | 0.082 | 1.00 |
| cp_sat | 7.88 | 4.223 | 8/0/0 | 0.012 | 0.082 | 1.00 |

### Ranking E_hard, policy session

12 instances; Friedman chi2 = 39.5, df = 7, p = 1.6e-06

| method | avg rank | mean gap % | sa W/T/L | p | p Holm | r |
|---|---|---|---|---|---|---|
| sa | 3.04 | 0.723 | best |  |  |  |
| hybrid | 3.12 | 0.715 | 7/1/4 | 0.86 | 1 | -0.06 |
| ils | 3.38 | 0.749 | 8/0/4 | 1 | 1 | 0.00 |
| memetic | 3.71 | 0.759 | 8/0/4 | 1 | 1 | 0.00 |
| hybrid_v2 | 3.83 | 0.826 | 9/0/3 | 0.53 | 1 | 0.21 |
| tabu_gls | 5.33 | 2.386 | 8/0/4 | 0.034 | 0.21 | 0.69 |
| lns | 5.75 | 1.664 | 8/0/4 | 0.05 | 0.25 | 0.64 |
| cp_sat | 7.83 | 4.401 | 11/0/1 | 0.0029 | 0.02 | 0.97 |

### hybrid vs hybrid_v2 (paired; W/T/L counts instances where hybrid is better/equal/worse)

| subset | n | hybrid gap % | hybrid_v2 gap % | W/T/L | p | r |
|---|---|---|---|---|---|---|
| all | 26 | 0.621 | 0.644 | 11/3/12 | 0.855 | 0.04 |
| split test | 26 | 0.621 | 0.644 | 11/3/12 | 0.855 | 0.04 |
| B_exact | 6 | 0.569 | 0.627 | 1/0/5 | 0.345 | -0.43 |
| D_mixed | 8 | 0.520 | 0.382 | 3/3/2 | 0.686 | -0.20 |
| E_hard | 12 | 0.715 | 0.826 | 7/0/5 | 0.388 | 0.28 |

### By category (mean gap %)

| group | n | cp_sat | ils | sa | lns | tabu_gls | memetic | hybrid | hybrid_v2 |
|---|---|---|---|---|---|---|---|---|---|
| B_exact | 6 | 3.93 | 0.62 | 1.84 | 1.64 | 0.56 | 1.32 | 0.57 | 0.63 |
| D_mixed | 8 | 4.22 | 0.39 | 0.53 | 1.34 | 2.20 | 0.58 | 0.52 | 0.38 |
| E_hard | 12 | 4.40 | 0.75 | 0.72 | 1.66 | 2.39 | 0.76 | 0.71 | 0.83 |

### Worst instance by category (max gap %)

| group | n | cp_sat | ils | sa | lns | tabu_gls | memetic | hybrid | hybrid_v2 |
|---|---|---|---|---|---|---|---|---|---|
| B_exact | 6 | 6.11 | 1.86 | 3.15 | 4.54 | 1.33 | 4.04 | 1.29 | 1.44 |
| D_mixed | 8 | 9.68 | 0.76 | 2.21 | 2.84 | 4.38 | 1.18 | 1.60 | 0.95 |
| E_hard | 12 | 10.70 | 1.50 | 1.61 | 3.71 | 6.15 | 1.68 | 1.57 | 2.37 |

### By category and level (mean gap %)

| group | n | cp_sat | ils | sa | lns | tabu_gls | memetic | hybrid | hybrid_v2 |
|---|---|---|---|---|---|---|---|---|---|
| B_exact L4 | 6 | 3.93 | 0.62 | 1.84 | 1.64 | 0.56 | 1.32 | 0.57 | 0.63 |
| D_mixed L4 | 8 | 4.22 | 0.39 | 0.53 | 1.34 | 2.20 | 0.58 | 0.52 | 0.38 |
| E_hard L4 | 12 | 4.40 | 0.75 | 0.72 | 1.66 | 2.39 | 0.76 | 0.71 | 0.83 |

### D_mixed main effects (mean gap % per factor level)


### factor size (mean gap %)

| group | n | cp_sat | ils | sa | lns | tabu_gls | memetic | hybrid | hybrid_v2 |
|---|---|---|---|---|---|---|---|---|---|
| size=XL | 8 | 4.22 | 0.39 | 0.53 | 1.34 | 2.20 | 0.58 | 0.52 | 0.38 |

### factor rho (mean gap %)

| group | n | cp_sat | ils | sa | lns | tabu_gls | memetic | hybrid | hybrid_v2 |
|---|---|---|---|---|---|---|---|---|---|
| rho=0.8 | 2 | 2.46 | 0.22 | 0.17 | 0.49 | 2.90 | 0.21 | 0.16 | 0.16 |
| rho=1.0 | 2 | 3.13 | 0.66 | 0.20 | 2.81 | 2.39 | 1.01 | 0.68 | 0.60 |
| rho=1.3 | 2 | 9.53 | 0.67 | 1.70 | 1.30 | 3.14 | 0.99 | 1.17 | 0.68 |
| rho=1.6 | 2 | 1.77 | 0.04 | 0.03 | 0.77 | 0.36 | 0.10 | 0.08 | 0.09 |

### factor tau (mean gap %)

| group | n | cp_sat | ils | sa | lns | tabu_gls | memetic | hybrid | hybrid_v2 |
|---|---|---|---|---|---|---|---|---|---|
| tau=0.9 | 2 | 9.53 | 0.67 | 1.70 | 1.30 | 3.14 | 0.99 | 1.17 | 0.68 |
| tau=1.0 | 2 | 1.77 | 0.04 | 0.03 | 0.77 | 0.36 | 0.10 | 0.08 | 0.09 |
| tau=1.5 | 2 | 2.46 | 0.22 | 0.17 | 0.49 | 2.90 | 0.21 | 0.16 | 0.16 |
| tau=2.5 | 2 | 3.13 | 0.66 | 0.20 | 2.81 | 2.39 | 1.01 | 0.68 | 0.60 |

### factor eligibility (mean gap %)

| group | n | cp_sat | ils | sa | lns | tabu_gls | memetic | hybrid | hybrid_v2 |
|---|---|---|---|---|---|---|---|---|---|
| eligibility=flex | 2 | 1.77 | 0.04 | 0.03 | 0.77 | 0.36 | 0.10 | 0.08 | 0.09 |
| eligibility=normal | 2 | 9.53 | 0.67 | 1.70 | 1.30 | 3.14 | 0.99 | 1.17 | 0.68 |
| eligibility=scarce | 2 | 3.13 | 0.66 | 0.20 | 2.81 | 2.39 | 1.01 | 0.68 | 0.60 |
| eligibility=single | 2 | 2.46 | 0.22 | 0.17 | 0.49 | 2.90 | 0.21 | 0.16 | 0.16 |

### factor durations (mean gap %)

| group | n | cp_sat | ils | sa | lns | tabu_gls | memetic | hybrid | hybrid_v2 |
|---|---|---|---|---|---|---|---|---|---|
| durations=bimodal | 2 | 9.53 | 0.67 | 1.70 | 1.30 | 3.14 | 0.99 | 1.17 | 0.68 |
| durations=long | 2 | 1.77 | 0.04 | 0.03 | 0.77 | 0.36 | 0.10 | 0.08 | 0.09 |
| durations=mixed | 2 | 2.46 | 0.22 | 0.17 | 0.49 | 2.90 | 0.21 | 0.16 | 0.16 |
| durations=short | 2 | 3.13 | 0.66 | 0.20 | 2.81 | 2.39 | 1.01 | 0.68 | 0.60 |

### factor spread (mean gap %)

| group | n | cp_sat | ils | sa | lns | tabu_gls | memetic | hybrid | hybrid_v2 |
|---|---|---|---|---|---|---|---|---|---|
| spread=hetero | 4 | 3.74 | 0.36 | 0.37 | 1.24 | 2.38 | 0.65 | 0.45 | 0.44 |
| spread=uniform | 4 | 4.70 | 0.43 | 0.68 | 1.44 | 2.02 | 0.51 | 0.59 | 0.32 |

## Anytime (mean gap % to best_known at each checkpoint)

| method | 0.5 s | 1 s | 2 s | 5 s | 10 s | 30 s |
|---|---|---|---|---|---|---|
| cp_sat | 26.23 | 13.04 | 7.81 | 4.90 | 4.54 | 4.24 |
| ils | 27.81 | 16.15 | 8.52 | 1.80 | 1.08 | 0.61 |
| sa | 27.77 | 15.11 | 6.28 | 2.34 | 1.96 | 0.92 |
| lns | 28.06 | 16.68 | 8.50 | 4.20 | 2.78 | 1.56 |
| tabu_gls | 28.64 | 17.27 | 7.45 | 3.31 | 2.47 | 1.91 |
| memetic | 28.43 | 16.23 | 6.42 | 2.52 | 1.52 | 0.83 |
| hybrid | 26.36 | 14.85 | 5.90 | 1.95 | 1.04 | 0.62 |
| hybrid_v2 | 28.78 | 16.42 | 6.31 | 2.35 | 1.52 | 0.65 |

## Seed variability

| method | mean seed sd of gap | max |
|---|---|---|
| ils | 0.179 | 0.47 |
| sa | 0.191 | 0.76 |
| lns | 0.290 | 0.67 |
| tabu_gls | 0.243 | 1.10 |
| memetic | 0.161 | 0.57 |
| hybrid | 0.206 | 0.86 |
| hybrid_v2 | 0.208 | 0.70 |

## Invalid runs

none
