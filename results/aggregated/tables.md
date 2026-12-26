# Generated tables

## normal_throughput_latency

| VUs | Cfg | RPS | RPS vs A | avg ms | p50 ms | p95 ms | p99 ms | max ms | 200/400/403/429/500 | flags |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | A | 4016.9 | +0.0% | 0.225 | 0.187 | 0.407 | 0.444 | 2.95 | 32136/0/0/0/0 | repeat_variance_high |
| 1 | B | 1774.6 | -55.8% | 0.539 | 0.503 | 0.770 | 1.050 | 1.46 | 14197/0/0/0/0 | - |
| 1 | C | 1744.1 | -56.6% | 0.549 | 0.512 | 0.781 | 1.061 | 1.50 | 13953/0/0/0/0 | - |
| 1 | D | 827.1 | -79.4% | 1.179 | 1.172 | 1.588 | 1.870 | 5.56 | 6617/0/0/0/0 | - |
| 1 | E | 5.9 | -99.9% | 169.838 | 20.087 | 781.846 | 789.081 | 790.34 | 50/0/0/0/0 | app_cpu_saturated_1core |
| 1 | F | 5.9 | -99.9% | 170.451 | 21.204 | 781.789 | 783.628 | 784.77 | 50/0/0/0/0 | app_cpu_saturated_1core |
| 1 | G | 5.9 | -99.9% | 170.100 | 21.189 | 781.680 | 790.240 | 790.78 | 50/0/0/0/0 | app_cpu_saturated_1core |
| 10 | A | 8237.6 | +0.0% | 1.187 | 0.909 | 2.532 | 2.779 | 3.33 | 65911/0/0/0/0 | app_cpu_saturated_1core |
| 10 | B | 2772.0 | -66.4% | 3.575 | 3.064 | 5.769 | 6.622 | 24.54 | 22181/0/0/0/0 | app_cpu_saturated_1core |
| 10 | C | 2706.0 | -67.2% | 3.666 | 3.207 | 5.794 | 6.512 | 24.34 | 21652/0/0/0/0 | app_cpu_saturated_1core |
| 10 | D | 1872.8 | -77.3% | 5.308 | 4.954 | 7.415 | 8.165 | 26.56 | 14991/0/0/0/0 | app_cpu_saturated_1core |
| 10 | E | 9.9 | -99.9% | 1001.536 | 92.698 | 7735.768 | 7787.975 | 7800.98 | 90/0/0/0/0 | app_cpu_saturated_1core |
| 10 | F | 9.9 | -99.9% | 999.895 | 90.882 | 7702.324 | 7736.368 | 7759.99 | 90/0/0/0/0 | app_cpu_saturated_1core |
| 10 | G | 9.9 | -99.9% | 994.305 | 91.162 | 7684.716 | 7762.817 | 7799.60 | 90/0/0/0/0 | app_cpu_saturated_1core |
| 50 | A | 8769.5 | +0.0% | 5.670 | 4.328 | 12.369 | 13.105 | 15.54 | 70193/0/0/0/0 | app_cpu_saturated_1core |
| 50 | B | 2949.1 | -66.4% | 16.902 | 14.409 | 27.725 | 47.098 | 59.27 | 23607/0/0/0/0 | app_cpu_saturated_1core |
| 50 | C | 2860.7 | -67.4% | 17.419 | 14.865 | 28.693 | 47.835 | 57.75 | 22910/0/0/0/0 | app_cpu_saturated_1core |
| 50 | D | 2049.8 | -76.6% | 24.325 | 22.653 | 34.567 | 56.578 | 65.05 | 16449/0/0/0/0 | app_cpu_saturated_1core |
| 50 | E | 10.5 | -99.9% | 801.188 | 439.616 | 1435.508 | 1465.809 | 1483.11 | 400/0/0/0/0 | app_cpu_saturated_1core,event_loop_lag_high,measured_window_extended_by_graceful_stop,workload_kinds_censored |
| 50 | F | 10.5 | -99.9% | 803.625 | 451.464 | 1428.147 | 1441.376 | 1450.63 | 400/0/0/0/0 | app_cpu_saturated_1core,event_loop_lag_high,measured_window_extended_by_graceful_stop,workload_kinds_censored |
| 50 | G | 10.5 | -99.9% | 794.902 | 443.918 | 1404.709 | 1415.126 | 1442.47 | 400/0/0/0/0 | app_cpu_saturated_1core,event_loop_lag_high,measured_window_extended_by_graceful_stop,workload_kinds_censored |
| 100 | A | 8867.9 | +0.0% | 11.237 | 8.528 | 25.026 | 27.098 | 29.65 | 71068/0/0/0/0 | app_cpu_saturated_1core,event_loop_lag_high |
| 100 | B | 2856.2 | -67.8% | 34.915 | 28.564 | 65.324 | 91.640 | 96.39 | 22907/0/0/0/0 | app_cpu_saturated_1core,event_loop_lag_high |
| 100 | C | 2794.2 | -68.5% | 35.714 | 29.276 | 65.505 | 91.788 | 97.57 | 22410/0/0/0/0 | app_cpu_saturated_1core,event_loop_lag_high |
| 100 | D | 2030.2 | -77.1% | 49.158 | 44.118 | 76.968 | 101.732 | 117.58 | 16289/0/0/0/0 | app_cpu_saturated_1core |
| 100 | E | 70.5 | -99.2% | 1417.661 | 870.266 | 2834.521 | 2892.617 | 2923.36 | 700/0/0/0/0 | app_cpu_saturated_1core,event_loop_lag_high,workload_kinds_censored |
| 100 | F | 68.8 | -99.2% | 1448.985 | 902.911 | 2887.348 | 2957.151 | 2970.95 | 700/0/0/0/0 | app_cpu_saturated_1core,event_loop_lag_high,workload_kinds_censored |
| 100 | G | 69.5 | -99.2% | 1428.386 | 895.273 | 2846.945 | 2864.977 | 2930.59 | 700/0/0/0/0 | app_cpu_saturated_1core,event_loop_lag_high,workload_kinds_censored |
| 250 | A | 8351.9 | +0.0% | 29.763 | 22.445 | 64.343 | 72.915 | 92.83 | 67238/0/0/0/0 | app_cpu_saturated_1core,event_loop_lag_high |
| 250 | B | 2467.2 | -70.5% | 101.060 | 82.707 | 188.599 | 201.419 | 211.08 | 20000/0/0/0/0 | app_cpu_saturated_1core,event_loop_lag_high,non_http_requests_observed |
| 250 | C | 2455.4 | -70.6% | 101.371 | 84.212 | 193.828 | 211.304 | 212.79 | 19778/0/0/0/0 | app_cpu_saturated_1core,event_loop_lag_high,non_http_requests_observed |
| 250 | D | 2011.3 | -75.9% | 123.590 | 132.053 | 217.056 | 241.402 | 264.00 | 11652/0/0/0/4883 | app_cpu_saturated_1core,event_loop_lag_high,server_error_responses_observed |
| 250 | E | 108.0 | -98.7% | 2294.692 | 2372.475 | 2609.977 | 2618.147 | 2823.88 | 1000/0/0/0/0 | repeat_variance_high,app_cpu_saturated_1core,event_loop_lag_high,workload_kinds_censored,non_http_requests_observed |
| 250 | F | 111.2 | -98.7% | 1956.687 | 2400.411 | 7438.447 | 7485.097 | 7999.62 | 815/0/0/0/495 | repeat_variance_high,app_cpu_saturated_1core,event_loop_lag_high,workload_kinds_censored,server_error_responses_observed,non_http_requests_observed |
| 250 | G | 79.0 | -99.1% | 1862.157 | 1819.175 | 7613.021 | 7706.452 | 17131.65 | 733/0/0/0/633 | repeat_variance_high,app_cpu_saturated_1core,event_loop_lag_high,measured_window_extended_by_graceful_stop,workload_kinds_censored,server_error_responses_observed |

## normal_cpu_memory_lag

| Cfg | VUs | app CPU % of 1 core | app CPU us/req | RSS mean MB | RSS peak MB | lag mean ms | lag p95 ms | lag max ms | k6 CPU % of 1 core | RPS spread % | p95 spread % | dropped iters |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A | 1 | 65.4 | 163.5 | 73.2 | 73.2 | 0.22 | 1.17 | 1.2 | 58.9 | 16.0 | 16.7 | 0.0 |
| A | 10 | 99.6 | 120.9 | 73.7 | 73.7 | 1.60 | 3.60 | 3.9 | 116.1 | 0.9 | 5.6 | 0.0 |
| A | 50 | 99.5 | 113.5 | 76.3 | 76.3 | 7.39 | 18.05 | 19.1 | 125.1 | 2.6 | 11.2 | 0.0 |
| A | 100 | 99.6 | 112.2 | 77.4 | 77.4 | 13.08 | 36.29 | 37.7 | 124.2 | 2.7 | 5.3 | 0.0 |
| A | 250 | 98.8 | 118.2 | 81.6 | 85.7 | 28.27 | 104.18 | 104.2 | 122.0 | 4.3 | 7.6 | 0.0 |
| B | 1 | 78.1 | 439.9 | 75.0 | 75.2 | 0.24 | 1.15 | 1.2 | 29.6 | 1.9 | 3.0 | 0.0 |
| B | 10 | 98.9 | 356.9 | 79.3 | 79.5 | 1.26 | 2.39 | 16.7 | 41.5 | 1.8 | 2.5 | 0.0 |
| B | 50 | 99.9 | 337.1 | 94.3 | 94.7 | 5.66 | 11.17 | 38.3 | 46.0 | 0.5 | 3.4 | 0.0 |
| B | 100 | 99.9 | 349.8 | 111.0 | 111.2 | 11.01 | 22.94 | 57.2 | 46.6 | 2.0 | 2.8 | 0.0 |
| B | 250 | 99.9 | 405.0 | 155.2 | 155.2 | 26.79 | 100.72 | 102.4 | 43.3 | 5.6 | 2.4 | 0.0 |
| C | 1 | 78.5 | 450.3 | 75.1 | 75.2 | 0.23 | 1.16 | 1.2 | 29.2 | 0.5 | 0.4 | 0.0 |
| C | 10 | 99.2 | 366.5 | 79.6 | 79.7 | 1.31 | 2.37 | 19.5 | 40.2 | 4.1 | 4.3 | 0.0 |
| C | 50 | 99.7 | 348.7 | 94.8 | 94.9 | 5.77 | 11.86 | 36.8 | 45.9 | 2.4 | 4.2 | 0.0 |
| C | 100 | 100.0 | 357.7 | 111.0 | 111.2 | 11.47 | 34.08 | 57.2 | 45.5 | 2.4 | 8.1 | 0.0 |
| C | 250 | 99.9 | 406.7 | 152.0 | 154.3 | 27.56 | 107.81 | 107.8 | 43.4 | 2.7 | 5.9 | 0.0 |
| D | 1 | 54.6 | 656.5 | 74.9 | 75.0 | 0.20 | 1.20 | 1.2 | 16.1 | 2.0 | 0.8 | 0.0 |
| D | 10 | 99.6 | 530.6 | 78.4 | 78.5 | 1.08 | 1.77 | 19.2 | 31.6 | 0.6 | 4.4 | 0.0 |
| D | 50 | 99.9 | 487.4 | 90.9 | 91.1 | 4.57 | 8.70 | 31.8 | 34.1 | 1.0 | 3.4 | 0.0 |
| D | 100 | 100.0 | 492.4 | 106.5 | 107.3 | 9.21 | 16.36 | 55.3 | 34.7 | 1.2 | 2.2 | 0.0 |
| D | 250 | 99.4 | 494.4 | 110.0 | 110.3 | 24.70 | 87.59 | 92.7 | 38.4 | 2.5 | 3.6 | 0.0 |
| E | 1 | 100.6 | 171002.5 | 75.3 | 75.4 | 1.29 | 2.62 | 20.5 | 0.8 | 1.2 | 2.2 | 0.0 |
| E | 10 | 103.1 | 104217.7 | 78.4 | 78.6 | 5.24 | 26.18 | 49.7 | 1.0 | 0.3 | 0.6 | 0.0 |
| E | 50 | 104.2 | 98974.6 | 88.4 | 90.8 | 26.93 | 77.80 | 80.9 | 0.7 | 0.0 | 2.0 | 0.0 |
| E | 100 | 102.8 | 14592.2 | 85.7 | 87.8 | 38.53 | 142.76 | 180.9 | 2.7 | 0.8 | 1.2 | 0.0 |
| E | 250 | 102.4 | 9480.6 | 93.4 | 94.8 | 93.77 | 323.83 | 323.8 | 4.5 | 16.8 | 11.9 | 0.0 |
| F | 1 | 100.1 | 170817.1 | 75.4 | 75.6 | 1.32 | 2.39 | 20.5 | 0.8 | 1.2 | 1.5 | 0.0 |
| F | 10 | 103.1 | 103735.6 | 78.7 | 78.8 | 5.21 | 21.68 | 52.8 | 1.0 | 1.1 | 1.1 | 0.0 |
| F | 50 | 104.3 | 99115.3 | 89.7 | 91.7 | 25.88 | 54.47 | 66.2 | 0.7 | 0.0 | 1.0 | 0.0 |
| F | 100 | 102.6 | 14920.3 | 84.4 | 85.4 | 40.40 | 135.04 | 135.0 | 2.6 | 0.5 | 1.6 | 0.0 |
| F | 250 | 102.5 | 9210.8 | 91.2 | 94.9 | 65.69 | 255.07 | 255.1 | 4.4 | 42.8 | 58.1 | 0.0 |
| G | 1 | 100.0 | 169790.9 | 74.7 | 74.9 | 1.26 | 2.43 | 18.1 | 0.8 | 1.1 | 1.2 | 0.0 |
| G | 10 | 103.1 | 103841.7 | 77.6 | 77.7 | 5.03 | 24.55 | 35.9 | 1.0 | 1.4 | 1.7 | 0.0 |
| G | 50 | 104.3 | 99094.5 | 87.9 | 90.0 | 26.39 | 55.85 | 80.0 | 0.7 | 0.0 | 1.4 | 0.0 |
| G | 100 | 102.7 | 14783.0 | 82.8 | 83.2 | 39.88 | 122.65 | 124.4 | 2.5 | 1.4 | 1.9 | 0.0 |
| G | 250 | 102.6 | 13001.3 | 89.1 | 90.8 | 20.92 | 276.46 | 276.5 | 3.1 | 70.1 | 26.9 | 0.0 |

## normal_incremental_vs_A

| VUs | Cfg | d avg ms | d p50 ms | d p95 ms | d p99 ms | d CPU us/req | d CPU pct points | d RSS MB | Redis ops/req |
|---|---|---|---|---|---|---|---|---|---|
| 1 | B | +0.314 | +0.316 | +0.363 | +0.606 | +276.453 | +12.628 | +1.879 | - |
| 1 | C | +0.324 | +0.325 | +0.374 | +0.617 | +286.838 | +13.097 | +1.929 | - |
| 1 | D | +0.954 | +0.985 | +1.181 | +1.426 | +493.065 | -10.815 | +1.786 | 2.00 |
| 1 | E | +169.613 | +19.899 | +781.439 | +788.637 | +170839.058 | +35.191 | +2.169 | - |
| 1 | F | +170.227 | +21.017 | +781.382 | +783.184 | +170653.632 | +34.694 | +2.241 | 2.00 |
| 1 | G | +169.876 | +21.002 | +781.273 | +789.796 | +169627.394 | +34.536 | +1.531 | 2.00 |
| 10 | B | +2.388 | +2.155 | +3.237 | +3.844 | +235.980 | -0.635 | +5.671 | - |
| 10 | C | +2.479 | +2.298 | +3.262 | +3.733 | +245.628 | -0.384 | +5.929 | - |
| 10 | D | +4.121 | +4.045 | +4.883 | +5.387 | +409.693 | +0.040 | +4.738 | 2.00 |
| 10 | E | +1000.349 | +91.789 | +7733.236 | +7785.197 | +104096.834 | +3.554 | +4.766 | - |
| 10 | F | +998.708 | +89.973 | +7699.792 | +7733.589 | +103614.746 | +3.560 | +4.998 | 2.00 |
| 10 | G | +993.118 | +90.253 | +7682.184 | +7760.038 | +103720.841 | +3.538 | +3.959 | 2.00 |
| 50 | B | +11.232 | +10.081 | +15.356 | +33.993 | +223.640 | +0.337 | +18.006 | - |
| 50 | C | +11.749 | +10.537 | +16.324 | +34.730 | +235.203 | +0.232 | +18.494 | - |
| 50 | D | +18.655 | +18.325 | +22.198 | +43.473 | +373.886 | +0.401 | +14.608 | 2.00 |
| 50 | E | +795.518 | +435.288 | +1423.139 | +1452.704 | +98861.137 | +4.663 | +12.051 | - |
| 50 | F | +797.955 | +447.136 | +1415.778 | +1428.271 | +99001.847 | +4.810 | +13.353 | 2.25 |
| 50 | G | +789.232 | +439.590 | +1392.340 | +1402.021 | +98981.025 | +4.789 | +11.549 | 2.25 |
| 100 | B | +23.678 | +20.036 | +40.298 | +64.541 | +237.569 | +0.307 | +33.624 | - |
| 100 | C | +24.477 | +20.748 | +40.479 | +64.690 | +245.548 | +0.365 | +33.566 | - |
| 100 | D | +37.921 | +35.590 | +51.942 | +74.634 | +380.218 | +0.369 | +29.126 | 2.00 |
| 100 | E | +1406.424 | +861.738 | +2809.495 | +2865.518 | +14479.975 | +3.156 | +8.247 | - |
| 100 | F | +1437.748 | +894.383 | +2862.322 | +2930.053 | +14808.129 | +2.984 | +6.958 | 2.00 |
| 100 | G | +1417.149 | +886.745 | +2821.919 | +2837.879 | +14670.815 | +3.116 | +5.406 | 2.00 |
| 250 | B | +71.296 | +60.262 | +124.256 | +128.504 | +286.755 | +1.148 | +73.553 | - |
| 250 | C | +71.608 | +61.767 | +129.485 | +138.389 | +288.510 | +1.102 | +70.429 | - |
| 250 | D | +93.826 | +109.608 | +152.713 | +168.488 | +376.218 | +0.682 | +28.360 | 1.41 |
| 250 | E | +2264.928 | +2350.030 | +2545.634 | +2545.233 | +9362.410 | +3.622 | +11.849 | - |
| 250 | F | +1926.924 | +2377.966 | +7374.104 | +7412.183 | +9092.574 | +3.704 | +9.649 | 1.24 |
| 250 | G | +1832.394 | +1796.730 | +7548.678 | +7633.538 | +12883.054 | +3.883 | +7.487 | 1.07 |

## redis_metrics_normal

| Cfg | VUs | ops/req | EVALSHA p50 us | EVALSHA p99 us | EVALSHA avg us | GET avg us | Redis CPU % of 1 core | rate key MiB | zcard after | Redis clients |
|---|---|---|---|---|---|---|---|---|---|---|
| D | 1 | 2.00 | 23.0 | 94.2 | 26.3 | 0.79 | 6.15 | 0.62 | 6617 | 2 |
| D | 10 | 2.00 | 13.1 | 90.1 | 21.3 | 0.65 | 10.49 | 1.39 | 14991 | 11 |
| D | 50 | 2.00 | 20.1 | 113.2 | 26.2 | 0.95 | 13.92 | 1.81 | 16449 | 51 |
| D | 100 | 2.00 | 22.0 | 117.2 | 28.3 | 1.20 | 15.15 | 1.59 | 16289 | 101 |
| D | 250 | 1.41 | 17.0 | 121.3 | 24.8 | 1.02 | 9.20 | 1.11 | 11652 | 101 |
| F | 1 | 2.00 | 105.5 | 215.0 | 115.0 | 3.54 | 0.87 | 0.00 | 50 | 2 |
| F | 10 | 2.00 | 92.2 | 272.4 | 112.0 | 1.67 | 0.93 | 0.00 | 90 | 11 |
| F | 50 | 2.25 | 40.2 | 303.1 | 62.3 | 1.61 | 0.82 | 0.04 | 450 | 51 |
| F | 100 | 2.00 | 25.1 | 225.3 | 44.6 | 1.37 | 1.48 | 0.07 | 700 | 101 |
| F | 250 | 1.24 | 22.0 | 199.7 | 38.8 | 1.20 | 1.26 | 0.08 | 815 | 101 |
| G | 1 | 2.00 | 97.3 | 246.8 | 116.9 | 3.78 | 0.87 | 0.00 | 50 | 2 |
| G | 10 | 2.00 | 93.2 | 259.1 | 109.1 | 1.33 | 0.94 | 0.00 | 90 | 11 |
| G | 50 | 2.25 | 42.2 | 335.9 | 63.0 | 1.40 | 0.80 | 0.05 | 450 | 51 |
| G | 100 | 2.00 | 28.0 | 260.1 | 48.1 | 1.71 | 1.54 | 0.07 | 700 | 101 |
| G | 250 | 1.07 | 23.0 | 199.7 | 37.3 | 1.12 | 0.90 | 0.08 | 733 | 101 |

## special_suites

| Suite | Cfg | VUs | RPS | avg ms | p95 ms | p99 ms | app CPU % | app CPU us/req | 200/400/403/429/500 | flags |
|---|---|---|---|---|---|---|---|---|---|---|
| rejected_ip | C | 1 | 3923.5 | 0.23 | 0.28 | 0.55 | 78.9 | 201 | 0/0/31389/0/0 | - |
| rejected_ip | C | 10 | 6331.1 | 1.55 | 2.05 | 2.76 | 98.5 | 156 | 0/0/50658/0/0 | app_cpu_saturated_1core |
| rejected_ip | C | 50 | 6214.3 | 8.01 | 10.65 | 23.94 | 97.8 | 158 | 0/0/49766/0/0 | app_cpu_saturated_1core |
| rejected_ip | C | 100 | 6271.2 | 15.90 | 18.61 | 41.79 | 98.9 | 157 | 0/0/50323/0/0 | app_cpu_saturated_1core,event_loop_lag_high |
| rejected_ip | C | 250 | 6075.2 | 40.97 | 76.54 | 85.92 | 99.1 | 163 | 0/0/48970/0/0 | app_cpu_saturated_1core,event_loop_lag_high,non_http_requests_observed |
| rejected_ratelimit | D | 1 | 1266.8 | 0.75 | 1.01 | 1.36 | 48.7 | 390 | 5/0/0/10130/0 | - |
| rejected_ratelimit | D | 10 | 3533.5 | 2.80 | 3.24 | 3.90 | 98.9 | 280 | 5/0/0/28270/0 | repeat_variance_high,app_cpu_saturated_1core |
| rejected_ratelimit | D | 50 | 3574.3 | 13.94 | 15.61 | 30.19 | 98.7 | 276 | 5/0/0/28629/0 | repeat_variance_high,app_cpu_saturated_1core |
| rejected_ratelimit | D | 100 | 3544.1 | 28.15 | 32.17 | 46.93 | 99.0 | 279 | 5/0/0/28388/0 | app_cpu_saturated_1core,event_loop_lag_high |
| rejected_ratelimit | D | 250 | 3597.8 | 69.25 | 131.42 | 148.49 | 99.5 | 277 | 5/0/0/9308/19645 | app_cpu_saturated_1core,event_loop_lag_high,server_error_responses_observed,non_http_requests_observed |
| rejected_malicious | E | 1 | 52.2 | 19.08 | 21.39 | 23.26 | 99.7 | 19098 | 0/418/0/0/0 | app_cpu_saturated_1core |
| rejected_malicious | F | 1 | 48.8 | 20.44 | 22.63 | 24.64 | 95.1 | 19466 | 0/391/0/0/0 | app_cpu_saturated_1core |
| rejected_malicious | G | 1 | 48.8 | 20.42 | 22.57 | 24.41 | 94.7 | 19305 | 0/391/0/0/0 | app_cpu_saturated_1core |
| rejected_malicious | A | 10 | 13641.3 | 0.71 | 0.86 | 1.00 | 99.2 | 73 | 109141/0/0/0/0 | app_cpu_saturated_1core |
| rejected_malicious | E | 10 | 52.6 | 189.30 | 199.56 | 204.93 | 103.0 | 19621 | 0/426/0/0/0 | app_cpu_saturated_1core |
| rejected_malicious | F | 10 | 51.9 | 192.23 | 202.27 | 207.09 | 103.1 | 19869 | 0/420/0/0/0 | app_cpu_saturated_1core |
| rejected_malicious | G | 10 | 51.8 | 192.58 | 201.16 | 205.24 | 103.1 | 19902 | 0/420/0/0/0 | app_cpu_saturated_1core |
| rejected_malicious | E | 50 | 52.2 | 954.51 | 982.70 | 991.35 | 102.7 | 19691 | 0/450/0/0/0 | app_cpu_saturated_1core,event_loop_lag_high |
| rejected_malicious | F | 50 | 52.2 | 950.65 | 1023.22 | 1041.48 | 102.7 | 19673 | 0/450/0/0/0 | app_cpu_saturated_1core,event_loop_lag_high |
| rejected_malicious | G | 50 | 52.2 | 951.02 | 1017.12 | 1065.70 | 102.7 | 19682 | 0/450/0/0/0 | app_cpu_saturated_1core,event_loop_lag_high |
| rejected_malicious | A | 100 | 15277.6 | 6.51 | 7.52 | 8.45 | 99.1 | 65 | 122309/0/0/0/0 | app_cpu_saturated_1core |
| rejected_malicious | E | 100 | 51.7 | 1927.07 | 1976.69 | 2002.49 | 102.7 | 19843 | 0/500/0/0/0 | app_cpu_saturated_1core,event_loop_lag_high |
| rejected_malicious | F | 100 | 51.2 | 1925.21 | 2045.55 | 2058.54 | 102.7 | 20079 | 0/499/0/0/0 | app_cpu_saturated_1core,event_loop_lag_high |
| rejected_malicious | G | 100 | 51.5 | 1927.41 | 2040.07 | 2048.04 | 102.7 | 19939 | 0/500/0/0/0 | app_cpu_saturated_1core,event_loop_lag_high |
| rejected_malicious | E | 250 | 52.3 | 4726.73 | 5491.80 | 5565.69 | 102.5 | 19603 | 0/500/0/0/0 | repeat_variance_high,app_cpu_saturated_1core,event_loop_lag_high,non_http_requests_observed |
| rejected_malicious | F | 250 | 79.4 | 3088.77 | 5416.98 | 5442.13 | 102.3 | 12877 | 0/500/0/0/354 | app_cpu_saturated_1core,event_loop_lag_high,server_error_responses_observed,non_http_requests_observed |
| rejected_malicious | G | 250 | 114.4 | 2136.52 | 5545.97 | 5651.14 | 102.4 | 8957 | 0/500/0/0/735 | repeat_variance_high,app_cpu_saturated_1core,event_loop_lag_high,server_error_responses_observed |
| legit_text | A | 10 | 13421.3 | 0.72 | 0.89 | 1.04 | 99.2 | 74 | 107380/0/0/0/0 | app_cpu_saturated_1core |
| legit_text | E | 10 | 38.8 | 256.24 | 266.37 | 269.44 | 103.1 | 26553 | 319/0/0/0/0 | app_cpu_saturated_1core |
| legit_text | F | 10 | 38.5 | 259.65 | 267.65 | 272.99 | 103.0 | 26772 | 310/0/0/0/0 | app_cpu_saturated_1core |
| legit_text | G | 10 | 39.0 | 255.79 | 264.77 | 268.29 | 103.1 | 26371 | 320/0/0/0/0 | app_cpu_saturated_1core |
| legit_text | A | 100 | 15106.0 | 6.59 | 7.32 | 7.86 | 99.2 | 66 | 120935/0/0/0/0 | app_cpu_saturated_1core |
| legit_text | E | 100 | 38.4 | 2596.51 | 2654.76 | 2693.30 | 102.7 | 26708 | 399/0/0/0/0 | app_cpu_saturated_1core,event_loop_lag_high |
| legit_text | F | 100 | 38.0 | 2525.61 | 2727.39 | 2728.40 | 102.7 | 26955 | 346/0/0/0/0 | app_cpu_saturated_1core,event_loop_lag_high |
| legit_text | G | 100 | 38.2 | 2568.51 | 2723.06 | 2728.00 | 102.7 | 26910 | 394/0/0/0/0 | app_cpu_saturated_1core,event_loop_lag_high |

## per_endpoint

| Suite | Cfg | VUs | Kind | count | avg ms | p95 ms | p99 ms |
|---|---|---|---|---|---|---|---|
| legit_text | A | 10 | legit | 107380 | 0.72 | 0.89 | 1.04 |
| legit_text | A | 100 | legit | 120935 | 6.59 | 7.32 | 7.86 |
| legit_text | E | 10 | legit | 319 | 256.24 | 266.37 | 269.44 |
| legit_text | E | 100 | legit | 399 | 2596.51 | 2654.76 | 2693.30 |
| legit_text | F | 10 | legit | 310 | 259.65 | 267.65 | 272.99 |
| legit_text | F | 100 | legit | 346 | 2525.61 | 2727.39 | 2728.40 |
| legit_text | G | 10 | legit | 320 | 255.79 | 264.77 | 268.29 |
| legit_text | G | 100 | legit | 394 | 2568.51 | 2723.06 | 2728.00 |
| normal | A | 1 | get_data | 9642 | 0.20 | 0.23 | 0.26 |
| normal | A | 1 | health | 6428 | 0.17 | 0.20 | 0.23 |
| normal | A | 1 | post_data | 9640 | 0.18 | 0.21 | 0.24 |
| normal | A | 1 | post_large | 6426 | 0.40 | 0.44 | 0.61 |
| normal | A | 10 | get_data | 19770 | 0.89 | 1.08 | 1.20 |
| normal | A | 10 | health | 13191 | 1.26 | 2.42 | 2.65 |
| normal | A | 10 | post_data | 19770 | 0.89 | 1.45 | 1.87 |
| normal | A | 10 | post_large | 13180 | 2.03 | 2.77 | 2.94 |
| normal | A | 100 | get_data | 21300 | 8.07 | 9.25 | 9.98 |
| normal | A | 100 | health | 14268 | 12.20 | 25.16 | 27.00 |
| normal | A | 100 | post_data | 21300 | 7.89 | 12.29 | 12.90 |
| normal | A | 100 | post_large | 14200 | 19.96 | 26.94 | 28.03 |
| normal | E | 1 | get_data | 15 | 8.99 | 9.51 | 9.70 |
| normal | E | 1 | health | 10 | 9.54 | 11.68 | 12.46 |
| normal | E | 1 | post_data | 15 | 29.30 | 32.48 | 32.70 |
| normal | E | 1 | post_large | 10 | 781.02 | 789.18 | 790.11 |
| normal | E | 10 | get_data | 30 | 86.98 | 93.61 | 99.24 |
| normal | E | 10 | health | 20 | 85.29 | 93.37 | 94.11 |
| normal | E | 10 | post_data | 30 | 285.20 | 297.04 | 297.69 |
| normal | E | 10 | post_large | 10 | 7723.97 | 7794.40 | 7799.66 |
| normal | E | 100 | get_data | 300 | 871.94 | 912.42 | 915.69 |
| normal | E | 100 | health | 200 | 858.65 | 893.41 | 894.15 |
| normal | E | 100 | post_data | 200 | 2788.57 | 2860.26 | 2923.09 |
| normal | F | 1 | get_data | 15 | 10.01 | 10.85 | 10.93 |
| normal | F | 1 | health | 10 | 10.99 | 13.19 | 14.23 |
| normal | F | 1 | post_data | 15 | 30.52 | 33.00 | 34.03 |
| normal | F | 1 | post_large | 10 | 779.27 | 783.72 | 784.56 |
| normal | F | 10 | get_data | 30 | 88.51 | 92.04 | 92.54 |
| normal | F | 10 | health | 20 | 83.60 | 87.87 | 102.95 |
| normal | F | 10 | post_data | 30 | 285.94 | 292.41 | 295.20 |
| normal | F | 10 | post_large | 10 | 7703.86 | 7748.46 | 7758.36 |
| normal | F | 100 | get_data | 300 | 888.77 | 912.94 | 934.02 |
| normal | F | 100 | health | 200 | 904.77 | 988.62 | 995.56 |
| normal | F | 100 | post_data | 200 | 2845.12 | 2949.45 | 2967.77 |
| normal | G | 1 | get_data | 15 | 9.92 | 11.18 | 11.51 |
| normal | G | 1 | health | 10 | 11.02 | 14.47 | 15.11 |
| normal | G | 1 | post_data | 15 | 29.90 | 32.36 | 33.18 |
| normal | G | 1 | post_large | 10 | 779.46 | 790.28 | 790.68 |
| normal | G | 10 | get_data | 30 | 87.58 | 91.95 | 93.32 |
| normal | G | 10 | health | 20 | 82.96 | 86.95 | 90.65 |
| normal | G | 10 | post_data | 30 | 281.71 | 290.00 | 292.25 |
| normal | G | 10 | post_large | 10 | 7685.27 | 7781.00 | 7795.88 |
| normal | G | 100 | get_data | 300 | 880.05 | 912.99 | 928.18 |
| normal | G | 100 | health | 200 | 874.83 | 970.01 | 985.06 |
| normal | G | 100 | post_data | 200 | 2804.45 | 2861.26 | 2884.77 |
| rejected_malicious | A | 10 | malicious | 109141 | 0.71 | 0.86 | 1.00 |
| rejected_malicious | A | 100 | malicious | 122309 | 6.51 | 7.52 | 8.45 |
| rejected_malicious | E | 1 | malicious | 418 | 19.08 | 21.39 | 23.26 |
| rejected_malicious | E | 10 | malicious | 426 | 189.30 | 199.56 | 204.93 |
| rejected_malicious | E | 100 | malicious | 500 | 1927.07 | 1976.69 | 2002.49 |
| rejected_malicious | F | 1 | malicious | 391 | 20.44 | 22.63 | 24.64 |
| rejected_malicious | F | 10 | malicious | 420 | 192.23 | 202.27 | 207.09 |
| rejected_malicious | F | 100 | malicious | 499 | 1925.21 | 2045.55 | 2058.54 |
| rejected_malicious | G | 1 | malicious | 391 | 20.42 | 22.57 | 24.41 |
| rejected_malicious | G | 10 | malicious | 420 | 192.58 | 201.16 | 205.24 |
| rejected_malicious | G | 100 | malicious | 500 | 1927.41 | 2040.07 | 2048.04 |

## flagged_runs

| Suite | Cfg | VUs | RPS | p95 ms | flags |
|---|---|---|---|---|---|
| legit_text | A | 10 | 13421.3 | 0.89 | app_cpu_saturated_1core |
| legit_text | A | 100 | 15106.0 | 7.32 | app_cpu_saturated_1core |
| legit_text | E | 10 | 38.8 | 266.37 | app_cpu_saturated_1core |
| legit_text | E | 100 | 38.4 | 2654.76 | app_cpu_saturated_1core,event_loop_lag_high |
| legit_text | F | 10 | 38.5 | 267.65 | app_cpu_saturated_1core |
| legit_text | F | 100 | 38.0 | 2727.39 | app_cpu_saturated_1core,event_loop_lag_high |
| legit_text | G | 10 | 39.0 | 264.77 | app_cpu_saturated_1core |
| legit_text | G | 100 | 38.2 | 2723.06 | app_cpu_saturated_1core,event_loop_lag_high |
| normal | A | 1 | 4016.9 | 0.41 | repeat_variance_high |
| normal | A | 10 | 8237.6 | 2.53 | app_cpu_saturated_1core |
| normal | A | 50 | 8769.5 | 12.37 | app_cpu_saturated_1core |
| normal | A | 100 | 8867.9 | 25.03 | app_cpu_saturated_1core,event_loop_lag_high |
| normal | A | 250 | 8351.9 | 64.34 | app_cpu_saturated_1core,event_loop_lag_high |
| normal | B | 10 | 2772.0 | 5.77 | app_cpu_saturated_1core |
| normal | B | 50 | 2949.1 | 27.72 | app_cpu_saturated_1core |
| normal | B | 100 | 2856.2 | 65.32 | app_cpu_saturated_1core,event_loop_lag_high |
| normal | B | 250 | 2467.2 | 188.60 | app_cpu_saturated_1core,event_loop_lag_high,non_http_requests_observed |
| normal | C | 10 | 2706.0 | 5.79 | app_cpu_saturated_1core |
| normal | C | 50 | 2860.7 | 28.69 | app_cpu_saturated_1core |
| normal | C | 100 | 2794.2 | 65.51 | app_cpu_saturated_1core,event_loop_lag_high |
| normal | C | 250 | 2455.4 | 193.83 | app_cpu_saturated_1core,event_loop_lag_high,non_http_requests_observed |
| normal | D | 10 | 1872.8 | 7.42 | app_cpu_saturated_1core |
| normal | D | 50 | 2049.8 | 34.57 | app_cpu_saturated_1core |
| normal | D | 100 | 2030.2 | 76.97 | app_cpu_saturated_1core |
| normal | D | 250 | 2011.3 | 217.06 | app_cpu_saturated_1core,event_loop_lag_high,server_error_responses_observed |
| normal | E | 1 | 5.9 | 781.85 | app_cpu_saturated_1core |
| normal | E | 10 | 9.9 | 7735.77 | app_cpu_saturated_1core |
| normal | E | 50 | 10.5 | 1435.51 | app_cpu_saturated_1core,event_loop_lag_high,measured_window_extended_by_graceful_stop,workload_kinds_censored |
| normal | E | 100 | 70.5 | 2834.52 | app_cpu_saturated_1core,event_loop_lag_high,workload_kinds_censored |
| normal | E | 250 | 108.0 | 2609.98 | repeat_variance_high,app_cpu_saturated_1core,event_loop_lag_high,workload_kinds_censored,non_http_requests_observed |
| normal | F | 1 | 5.9 | 781.79 | app_cpu_saturated_1core |
| normal | F | 10 | 9.9 | 7702.32 | app_cpu_saturated_1core |
| normal | F | 50 | 10.5 | 1428.15 | app_cpu_saturated_1core,event_loop_lag_high,measured_window_extended_by_graceful_stop,workload_kinds_censored |
| normal | F | 100 | 68.8 | 2887.35 | app_cpu_saturated_1core,event_loop_lag_high,workload_kinds_censored |
| normal | F | 250 | 111.2 | 7438.45 | repeat_variance_high,app_cpu_saturated_1core,event_loop_lag_high,workload_kinds_censored,server_error_responses_observed,non_http_requests_observed |
| normal | G | 1 | 5.9 | 781.68 | app_cpu_saturated_1core |
| normal | G | 10 | 9.9 | 7684.72 | app_cpu_saturated_1core |
| normal | G | 50 | 10.5 | 1404.71 | app_cpu_saturated_1core,event_loop_lag_high,measured_window_extended_by_graceful_stop,workload_kinds_censored |
| normal | G | 100 | 69.5 | 2846.95 | app_cpu_saturated_1core,event_loop_lag_high,workload_kinds_censored |
| normal | G | 250 | 79.0 | 7613.02 | repeat_variance_high,app_cpu_saturated_1core,event_loop_lag_high,measured_window_extended_by_graceful_stop,workload_kinds_censored,server_error_responses_observed |
| rejected_ip | C | 10 | 6331.1 | 2.05 | app_cpu_saturated_1core |
| rejected_ip | C | 50 | 6214.3 | 10.65 | app_cpu_saturated_1core |
| rejected_ip | C | 100 | 6271.2 | 18.61 | app_cpu_saturated_1core,event_loop_lag_high |
| rejected_ip | C | 250 | 6075.2 | 76.54 | app_cpu_saturated_1core,event_loop_lag_high,non_http_requests_observed |
| rejected_malicious | A | 10 | 13641.3 | 0.86 | app_cpu_saturated_1core |
| rejected_malicious | A | 100 | 15277.6 | 7.52 | app_cpu_saturated_1core |
| rejected_malicious | E | 1 | 52.2 | 21.39 | app_cpu_saturated_1core |
| rejected_malicious | E | 10 | 52.6 | 199.56 | app_cpu_saturated_1core |
| rejected_malicious | E | 50 | 52.2 | 982.70 | app_cpu_saturated_1core,event_loop_lag_high |
| rejected_malicious | E | 100 | 51.7 | 1976.69 | app_cpu_saturated_1core,event_loop_lag_high |
| rejected_malicious | E | 250 | 52.3 | 5491.80 | repeat_variance_high,app_cpu_saturated_1core,event_loop_lag_high,non_http_requests_observed |
| rejected_malicious | F | 1 | 48.8 | 22.63 | app_cpu_saturated_1core |
| rejected_malicious | F | 10 | 51.9 | 202.27 | app_cpu_saturated_1core |
| rejected_malicious | F | 50 | 52.2 | 1023.22 | app_cpu_saturated_1core,event_loop_lag_high |
| rejected_malicious | F | 100 | 51.2 | 2045.55 | app_cpu_saturated_1core,event_loop_lag_high |
| rejected_malicious | F | 250 | 79.4 | 5416.98 | app_cpu_saturated_1core,event_loop_lag_high,server_error_responses_observed,non_http_requests_observed |
| rejected_malicious | G | 1 | 48.8 | 22.57 | app_cpu_saturated_1core |
| rejected_malicious | G | 10 | 51.8 | 201.16 | app_cpu_saturated_1core |
| rejected_malicious | G | 50 | 52.2 | 1017.12 | app_cpu_saturated_1core,event_loop_lag_high |
| rejected_malicious | G | 100 | 51.5 | 2040.07 | app_cpu_saturated_1core,event_loop_lag_high |
| rejected_malicious | G | 250 | 114.4 | 5545.97 | repeat_variance_high,app_cpu_saturated_1core,event_loop_lag_high,server_error_responses_observed |
| rejected_ratelimit | D | 10 | 3533.5 | 3.24 | repeat_variance_high,app_cpu_saturated_1core |
| rejected_ratelimit | D | 50 | 3574.3 | 15.61 | repeat_variance_high,app_cpu_saturated_1core |
| rejected_ratelimit | D | 100 | 3544.1 | 32.17 | app_cpu_saturated_1core,event_loop_lag_high |
| rejected_ratelimit | D | 250 | 3597.8 | 131.42 | app_cpu_saturated_1core,event_loop_lag_high,server_error_responses_observed,non_http_requests_observed |
