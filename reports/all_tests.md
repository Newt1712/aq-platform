# Mọi kiểm định đã đăng ký, hiệu chỉnh kiểm định nhiều lần và tiêu chí thành công

> File **sinh tự động** bởi `src/aqp/analysis/all_tests.py` (`aqp analysis all-tests`); đừng sửa tay. Không tính ước lượng mới: chỉ đọc bảng kiểm định của từng câu hỏi.

**Nhãn kết luận** (dùng chung cho mọi câu hỏi, `src/aqp/analysis/verdicts.py`): `supported` = cả CI và ước lượng nằm về phía giả thuyết; `not supported` = CI chứa 0 (không đủ bằng chứng, **không** có nghĩa là giả thuyết sai); `contradicted` = cả CI nằm về phía ngược lại. Tiêu chí chỉ dựa trên điểm ước lượng: `consistent` / `inconsistent`. Ngưỡng quyết định giữ nguyên như đã đăng ký; nhãn cũ "hypothesis rejected" được tách thành `not supported` và `contradicted` (2026-12-02).

## 1. Mọi kiểm định (phương án chính)

42 kiểm định, 16 `supported`. `role`: **primary** = phán quyết đã đăng ký; **secondary** = kết quả phụ hoặc ca thứ hai; **replication** = lặp lại trên trạm Đại sứ quán.

`p_approx` của Q3 là p hoán vị của null xáo khối (một phía, như đăng ký); của các câu khác là **xấp xỉ**: suy từ CI 95 % như thể phân phối chuẩn, trên thang mà phân tích tính CI (log cho tỷ lệ %). CI là phân vị bootstrap hoặc placebo, có thể lệch hai phía, nên p chỉ dùng để xếp hạng và hiệu chỉnh; **phán quyết vẫn là của CI**. `q_bh_all`: Benjamini–Hochberg trên mọi dòng có p; `q_bh_primary`: chỉ trên các phán quyết chính. FDR 5%.

| question | test | source | role | estimate | ci_low | ci_high | unit | verdict | p_approx | q_bh_all | q_bh_primary | below_fdr_all |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Q1 | winter_minus_summer | hanoi_network | primary | 44.17 | 27.12 | 62.21 | µg/m³ | consistent | 8.05e-07 | 4.6e-06 | 2.25e-06 | True |
| Q1 | weekday_minus_weekend | hanoi_network | primary | -3.21 | -7.92 | 6.43 | µg/m³ | not supported | 0.381 | 0.461 | 0.444 | False |
| Q1 | winter_minus_summer | us_embassy | replication | 50.81 | 24.50 | 71.83 | µg/m³ | consistent | 2.57e-05 | 0.000103 | — | True |
| Q1 | weekday_minus_weekend | us_embassy | replication | 2.79 | -6.50 | 8.71 | µg/m³ | not supported | 0.472 | 0.54 | — | False |
| Q2 | wind_blh_2groups | hanoi_network | primary | 39.85 | 11.34 | 63.97 | % | supported | 0.000682 | 0.0021 | 0.00136 | True |
| Q2 | rain_1mm | hanoi_network | secondary | 37.71 | 19.52 | 66.27 | % | supported | 0.000145 | 0.000528 | — | True |
| Q2 | wind_blh_2groups | us_embassy | replication | 32.13 | 6.47 | 49.23 | % | supported | 0.00122 | 0.00348 | — | True |
| Q2 | rain_1mm | us_embassy | replication | 46.33 | 23.92 | 74.86 | % | supported | 1.47e-05 | 6.52e-05 | — | True |
| Q3 | fires north_mountains | hanoi_network | primary | 0.176 | -0.0108 | 0.38 | r | not supported | 0.128 | 0.197 | 0.163 | False |
| Q3 | fires rrd | hanoi_network | primary | 0.227 | -0.00683 | 0.335 | r | not supported | 0.06 | 0.114 | 0.0933 | False |
| Q3 | fires rrd_june | hanoi_network | secondary | 0.487 | 0 | 0.72 | r | supported | 0.027 | 0.0568 | — | False |
| Q3 | fires north_mountains | us_embassy | replication | 0.289 | 0.12 | 0.458 | r | supported | 0.0035 | 0.00875 | — | True |
| Q3 | fires rrd | us_embassy | replication | 0.192 | -0.0152 | 0.334 | r | not supported | 0.102 | 0.17 | — | False |
| Q3 | fires rrd_june | us_embassy | replication | 0.43 | -0.0516 | 0.639 | r | not supported | 0.069 | 0.125 | — | False |
| Q4 | a_decrease tet_2025 | hanoi_network | primary | 7.03 | -26.09 | 77.38 | % | not supported | 0.761 | 0.801 | 0.761 | False |
| Q4 | b_adjusted_smaller tet_2025 | hanoi_network | primary | 0.469 | 0.207 | 0.701 | log | supported | 0.000196 | 0.000654 | 0.000458 | True |
| Q4 | a_decrease le_30_4_2024 | hanoi_network | secondary | 19.70 | -30.51 | 100.91 | % | not supported | 0.507 | 0.563 | — | False |
| Q4 | b_adjusted_smaller le_30_4_2024 | hanoi_network | secondary | -0.124 | -0.488 | 0.169 | log | not supported | 0.461 | 0.54 | — | False |
| Q4 | c_dose_order tet > le > weekend | hanoi_network | secondary | — | — | — |  | inconsistent | — | — | — | False |
| Q4 | a_decrease tet_2025 | us_embassy | replication | 22.39 | -13.70 | 70.89 | % | not supported | 0.246 | 0.33 | — | False |
| Q4 | b_adjusted_smaller tet_2025 | us_embassy | replication | 0.407 | 0.0778 | 0.659 | log | supported | 0.00603 | 0.0134 | — | True |
| Q4 | a_decrease le_30_4_2024 | us_embassy | replication | 39.57 | -7.44 | 112.47 | % | not supported | 0.116 | 0.185 | — | False |
| Q4 | b_adjusted_smaller le_30_4_2024 | us_embassy | replication | -0.231 | -0.654 | 0.159 | log | not supported | 0.266 | 0.343 | — | False |
| Q4 | c_dose_order tet > le > weekend | us_embassy | replication | — | — | — |  | inconsistent | — | — | — | False |
| Q4M | effect | us_embassy | primary | 4.43 | -16.57 | 25.16 | % | not supported | 0.675 | 0.73 | 0.727 | False |
| Q4M | diff (adjusted - raw) | us_embassy | secondary | 0.111 | -0.0415 | 0.285 | log | not supported | 0.182 | 0.269 | — | False |
| Q6 | majority_above_aqg 15 | hanoi_network | primary | 27.88 | 19.08 | 35.85 | điểm % | consistent | 7.08e-11 | 5.67e-10 | 3.31e-10 | True |
| Q6 | winter_minus_season 15 spring | hanoi_network | primary | -3.45 | -8.05 | 0 | điểm % | not supported | 0.093 | 0.162 | 0.13 | False |
| Q6 | winter_minus_season 15 summer | hanoi_network | primary | 47.53 | 30.40 | 64.61 | điểm % | supported | 5.13e-08 | 3.42e-07 | 1.8e-07 | True |
| Q6 | winter_minus_season 15 autumn | hanoi_network | primary | 15.16 | 1.77 | 30.33 | điểm % | supported | 0.0375 | 0.0751 | 0.0657 | False |
| Q6 | winter_minus_season 50 spring | hanoi_network | secondary | 31.53 | 9.28 | 50.56 | điểm % | supported | 0.00275 | 0.00733 | — | True |
| Q6 | winter_minus_season 50 summer | hanoi_network | secondary | 40.23 | 22.61 | 57.47 | điểm % | supported | 6.06e-06 | 3.03e-05 | — | True |
| Q6 | winter_minus_season 50 autumn | hanoi_network | secondary | 27.44 | 7.65 | 45.49 | điểm % | supported | 0.00448 | 0.0105 | — | True |
| Q6 | majority_above_aqg 15 | us_embassy | replication | 49.34 | 48.26 | 50.00 | điểm % | consistent | 0 | 0 | — | True |
| Q6 | winter_minus_season 15 spring | us_embassy | replication | 0 | 0 | 0 | điểm % | not supported | 1.00 | 1.00 | — | False |
| Q6 | winter_minus_season 15 summer | us_embassy | replication | 1.04 | 0 | 3.49 | điểm % | not supported | 0.242 | 0.33 | — | False |
| Q6 | winter_minus_season 15 autumn | us_embassy | replication | 1.28 | 0 | 4.35 | điểm % | not supported | 0.248 | 0.33 | — | False |
| Q6 | winter_minus_season 50 spring | us_embassy | replication | 12.29 | -12.93 | 36.17 | điểm % | not supported | 0.326 | 0.408 | — | False |
| Q6 | winter_minus_season 50 summer | us_embassy | replication | 46.88 | 31.41 | 59.02 | điểm % | supported | 2.82e-11 | 2.82e-10 | — | True |
| Q6 | winter_minus_season 50 autumn | us_embassy | replication | -2.56 | -25.96 | 18.78 | điểm % | not supported | 0.822 | 0.843 | — | False |
| DW | D1_weather_beats_month_means | us_embassy | primary | 0.383 | 0.323 | 0.438 | R² | supported | 6.03e-39 | 1.21e-37 | 8.45e-38 | True |
| DW | D2_accumulation_and_inversion_help | us_embassy | primary | 0.154 | 0.124 | 0.186 | R² | supported | 1.03e-22 | 1.37e-21 | 7.18e-22 | True |

## 2. Sau hiệu chỉnh

- 18/40 kiểm định có `q_bh_all` < 5%.
- Kiểm định `supported` mà **không** còn dưới FDR sau hiệu chỉnh: Q3 fires rrd_june (hanoi_network), Q6 winter_minus_season 15 autumn (hanoi_network).
- Hiệu chỉnh không đổi được kết luận của các kiểm định `not supported`: chúng đã không đủ bằng chứng trước khi hiệu chỉnh.

## 3. Tiêu chí thành công 1.6.1: có con số và CI 95 %

| question | primary_tests | with_ci |
| --- | --- | --- |
| Q1 | 2 | 2 |
| Q2 | 1 | 1 |
| Q4 | 2 | 2 |
| Q6 | 4 | 4 |

## 4. Tiêu chí thành công 1.6.2: kết luận không đổi chiều

Đạt khi mọi phương án (tầng core, `qc == ok`, cách chia nhóm thời tiết, các khóa ghép khác…) cho ước lượng cùng dấu với phương án chính. Dấu của một ước lượng có CI chứa 0 có thể chỉ là nhiễu, nên cột `ci_contains_0` đi kèm. Q4M không thuộc tiêu chí 1.6 (làm sau), ghi để tham khảo.

27/31 dòng đạt.

| question | test | source | main_estimate | variants | same_sign | without_estimate | flipped | ci_contains_0 | criterion_1_6_2 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Q1 | winter_minus_summer | hanoi_network | 44.17 | 2 | 2 | 0 |  | 0 | met |
| Q1 | weekday_minus_weekend | hanoi_network | -3.21 | 2 | 2 | 0 |  | 2 | met |
| Q1 | winter_minus_summer | us_embassy | 50.81 | 1 | 1 | 0 |  | 0 | met |
| Q1 | weekday_minus_weekend | us_embassy | 2.79 | 1 | 1 | 0 |  | 1 | met |
| Q2 | primary | hanoi_network | 39.85 | 4 | 4 | 0 |  | 1 | met |
| Q2 | secondary | hanoi_network | 37.71 | 4 | 4 | 0 |  | 0 | met |
| Q2 | primary | us_embassy | 32.13 | 3 | 3 | 0 |  | 1 | met |
| Q2 | secondary | us_embassy | 46.33 | 3 | 3 | 0 |  | 0 | met |
| Q3 | north_mountains | hanoi_network | 0.176 | 4 | 4 | 0 |  | 2 | met |
| Q3 | rrd | hanoi_network | 0.227 | 4 | 4 | 0 |  | 2 | met |
| Q3 | north_mountains | us_embassy | 0.289 | 3 | 3 | 0 |  | 0 | met |
| Q3 | rrd | us_embassy | 0.192 | 3 | 3 | 0 |  | 1 | met |
| Q4 | tet_2025 | hanoi_network | 7.03 | 7 | 3 | 0 | scheme_sens_terciles scheme_sens_wind_dir scheme_sens_all_groups scheme_sens_no_fire | 6 | not met |
| Q4 | tet_2025 | us_embassy | 22.39 | 6 | 5 | 1 |  | 5 | met |
| Q4 | le_30_4_2024 | hanoi_network | 19.70 | 6 | 3 | 0 | scheme_sens_terciles scheme_sens_wind_dir scheme_sens_all_groups | 6 | not met |
| Q4 | le_30_4_2024 | us_embassy | 39.57 | 5 | 4 | 0 | scheme_sens_all_groups | 5 | not met |
| Q4M | effect | us_embassy | 4.43 | 8 | 6 | 0 | a_unseen_years f_no_fire_key | 8 | not met |
| Q6 | majority_above_aqg 15 | hanoi_network | 27.88 | 2 | 2 | 0 |  | 0 | met |
| Q6 | winter_minus_season 15 spring | hanoi_network | -3.45 | 2 | 2 | 0 |  | 2 | met |
| Q6 | winter_minus_season 15 summer | hanoi_network | 47.53 | 2 | 2 | 0 |  | 0 | met |
| Q6 | winter_minus_season 15 autumn | hanoi_network | 15.16 | 2 | 2 | 0 |  | 1 | met |
| Q6 | winter_minus_season 50 spring | hanoi_network | 31.53 | 2 | 2 | 0 |  | 0 | met |
| Q6 | winter_minus_season 50 summer | hanoi_network | 40.23 | 2 | 2 | 0 |  | 0 | met |
| Q6 | winter_minus_season 50 autumn | hanoi_network | 27.44 | 2 | 2 | 0 |  | 0 | met |
| Q6 | majority_above_aqg 15 | us_embassy | 49.34 | 1 | 1 | 0 |  | 0 | met |
| Q6 | winter_minus_season 15 spring | us_embassy | 0 | 1 | 1 | 0 |  | 1 | met |
| Q6 | winter_minus_season 15 summer | us_embassy | 1.04 | 1 | 1 | 0 |  | 1 | met |
| Q6 | winter_minus_season 15 autumn | us_embassy | 1.28 | 1 | 1 | 0 |  | 1 | met |
| Q6 | winter_minus_season 50 spring | us_embassy | 12.29 | 1 | 1 | 0 |  | 1 | met |
| Q6 | winter_minus_season 50 summer | us_embassy | 46.88 | 1 | 1 | 0 |  | 0 | met |
| Q6 | winter_minus_season 50 autumn | us_embassy | -2.56 | 1 | 1 | 0 |  | 1 | met |
