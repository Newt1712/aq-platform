# Q4: PM2.5 trong Tết và kỳ nghỉ, sau khi ghép theo thời tiết

> File **sinh tự động** bởi `src/aqp/analysis/q4_holidays.py` (`aqp analysis q4`); đừng sửa tay. Cách tính được chốt trong `docs/problem.md` mục 1.5 (Q4, điểm 1–8) trước khi chạy.

`effect` = PM2.5 ngày sự kiện so với ngày đối chứng cùng trạm, cùng nhóm thời tiết và mức cháy (%); âm là giảm. `raw_effect` = so với mọi ngày đối chứng của trạm, trên **cùng** các trạm-ngày. `diff` = hai cách trên thang log (dương: sau ghép giảm ít hơn so thô). CI 95 % bằng placebo theo thời gian.

## 1. Phán quyết

**Nhãn kết luận** (dùng chung cho mọi câu hỏi, `src/aqp/analysis/verdicts.py`): `supported` = cả CI và ước lượng nằm về phía giả thuyết; `not supported` = CI chứa 0 (không đủ bằng chứng, **không** có nghĩa là giả thuyết sai); `contradicted` = cả CI nằm về phía ngược lại. Tiêu chí chỉ dựa trên điểm ước lượng: `consistent` / `inconsistent`. Ngưỡng quyết định giữ nguyên như đã đăng ký; nhãn cũ "hypothesis rejected" được tách thành `not supported` và `contradicted` (2026-12-02).

| source | hypothesis | event | estimate | ci_low | ci_high | regression | verdict | drops |
|---|---|---|---|---|---|---|---|---|
| hanoi_network | a_decrease | tet_2025 | 7.0 | -26.1 | 77.4 | -26.9 | not supported | — |
| hanoi_network | b_adjusted_smaller | tet_2025 | 0.5 | 0.2 | 0.7 | — | supported | — |
| hanoi_network | a_decrease | le_30_4_2024 | 19.7 | -30.5 | 100.9 | -8.4 | not supported | — |
| hanoi_network | b_adjusted_smaller | le_30_4_2024 | -0.1 | -0.5 | 0.2 | — | not supported | — |
| hanoi_network | c_dose_order | tet > le > weekend | — | — | — | — | inconsistent | tet_2025:-7.0 le_30_4_2024:-19.7 weekend:0.6 |
| us_embassy | a_decrease | tet_2025 | 22.4 | -13.7 | 70.9 | -19.8 | not supported | — |
| us_embassy | b_adjusted_smaller | tet_2025 | 0.4 | 0.1 | 0.7 | — | supported | — |
| us_embassy | a_decrease | le_30_4_2024 | 39.6 | -7.4 | 112.5 | 5.8 | not supported | — |
| us_embassy | b_adjusted_smaller | le_30_4_2024 | -0.2 | -0.7 | 0.2 | — | not supported | — |
| us_embassy | c_dose_order | tet > le > weekend | — | — | — | — | inconsistent | tet_2025:-22.4 le_30_4_2024:-39.6 weekend:2.9 |

(c) chỉ xét thứ tự của **điểm ước lượng**; khi CI của cả ba mức đều chứa 0 thì thứ tự này gần như chỉ là nhiễu, nên `inconsistent` ở (c) không mang thông tin về quan hệ liều lượng.

**Tiêu chí thành công 1.6.2** (kết luận không đổi chiều khi đổi tầng trạm, mức QC, cách chia nhóm thời tiết; mọi phương án cùng dấu với phương án chính). Dấu của một ước lượng có CI chứa 0 có thể chỉ là nhiễu.

- tet_2025 · hanoi_network: **không đạt** (đổi dấu: scheme_sens_terciles scheme_sens_wind_dir scheme_sens_all_groups scheme_sens_no_fire); 3/7 phương án cùng dấu với phương án chính, 6 phương án có CI chứa 0.
- tet_2025 · us_embassy: **đạt**; 5/6 phương án cùng dấu với phương án chính, 5 phương án có CI chứa 0, 1 không có ước lượng.
- le_30_4_2024 · hanoi_network: **không đạt** (đổi dấu: scheme_sens_terciles scheme_sens_wind_dir scheme_sens_all_groups); 3/6 phương án cùng dấu với phương án chính, 6 phương án có CI chứa 0.
- le_30_4_2024 · us_embassy: **không đạt** (đổi dấu: scheme_sens_all_groups); 4/5 phương án cùng dấu với phương án chính, 5 phương án có CI chứa 0.

## 2. Matching: mọi phương án

| event | source | variant | panel_stations | event_station_days | matched | matched_dates | effect | ci_low | ci_high | raw_effect | diff | diff_ci_low | diff_ci_high | placebos | placebos_same_season | ci_low_same_season | ci_high_same_season |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| tet_2025 | hanoi_network | main | 7 | 35 | 32 | 6.0 | 7.0 | -26.1 | 77.4 | -33.0 | 0.5 | 0.2 | 0.7 | 241.0 | 53.0 | -27.7 | 74.2 |
| tet_2025 | hanoi_network | scheme_sens_terciles | 7 | 35 | 19 | 6.0 | -2.9 | -30.3 | 46.0 | -33.6 | 0.4 | 0.1 | 0.7 | 213.0 | 47.0 | — | — |
| tet_2025 | hanoi_network | scheme_sens_wind_dir | 7 | 35 | 21 | 6.0 | -25.0 | -48.8 | 9.3 | -38.0 | 0.2 | 0.0 | 0.5 | 182.0 | 46.0 | — | — |
| tet_2025 | hanoi_network | scheme_sens_all_groups | 7 | 35 | 6 | 2.0 | -47.5 | -67.7 | -9.6 | -26.8 | -0.3 | -0.6 | 0.1 | 231.0 | 50.0 | -60.2 | -8.0 |
| tet_2025 | hanoi_network | scheme_sens_no_fire | 7 | 35 | 34 | 6.0 | -8.9 | -35.7 | 35.7 | -33.5 | 0.3 | 0.1 | 0.5 | 288.0 | 56.0 | -39.4 | 36.8 |
| tet_2025 | hanoi_network | qc_ok | 7 | 35 | 30 | 6.0 | 1.9 | -27.5 | 71.2 | -35.1 | 0.5 | 0.2 | 0.7 | 194.0 | 55.0 | -31.2 | 64.6 |
| tet_2025 | hanoi_network | core | 5 | 29 | 26 | 6.0 | 5.5 | -28.3 | 76.9 | -32.4 | 0.4 | 0.2 | 0.7 | 260.0 | 56.0 | -28.6 | 70.4 |
| tet_2025 | hanoi_network | keep_new_year | 7 | 41 | 38 | 7.0 | 6.8 | -26.8 | 62.5 | -27.7 | 0.4 | 0.1 | 0.6 | 231.0 | 52.0 | -28.5 | 63.0 |
| tet_2025 | us_embassy | main | 7 | 8 | 7 | 7.0 | 22.4 | -13.7 | 70.9 | -18.6 | 0.4 | 0.1 | 0.7 | 248.0 | 36.0 | — | — |
| tet_2025 | us_embassy | scheme_sens_terciles | 7 | 8 | 4 | 4.0 | 1.7 | -31.2 | 55.2 | -19.7 | 0.2 | -0.0 | 0.6 | 252.0 | 40.0 | — | — |
| tet_2025 | us_embassy | scheme_sens_wind_dir | 7 | 8 | 3 | 3.0 | 14.8 | -25.6 | 90.5 | -36.6 | 0.6 | 0.3 | 1.0 | 231.0 | 33.0 | — | — |
| tet_2025 | us_embassy | scheme_sens_all_groups | 7 | 8 | 0 | — | — | — | — | — | — | — | — | — | — | — | — |
| tet_2025 | us_embassy | scheme_sens_no_fire | 7 | 8 | 8 | 8.0 | 13.7 | -20.8 | 70.0 | -24.8 | 0.4 | 0.1 | 0.7 | 279.0 | 39.0 | — | — |
| tet_2025 | us_embassy | qc_ok | 7 | 8 | 7 | 7.0 | 22.4 | -13.7 | 70.9 | -18.6 | 0.4 | 0.1 | 0.7 | 248.0 | 36.0 | — | — |
| tet_2025 | us_embassy | keep_new_year | 7 | 9 | 8 | 8.0 | 27.8 | -11.4 | 76.1 | -9.0 | 0.3 | 0.0 | 0.6 | 258.0 | 36.0 | — | — |
| le_30_4_2024 | hanoi_network | main | 10 | 45 | 17 | 4.0 | 19.7 | -30.5 | 100.9 | 35.5 | -0.1 | -0.5 | 0.2 | 304.0 | 139.0 | -33.5 | 61.1 |
| le_30_4_2024 | hanoi_network | scheme_sens_terciles | 10 | 45 | 13 | 4.0 | -5.9 | -41.9 | 49.8 | 36.4 | -0.4 | -0.9 | -0.0 | 282.0 | 125.0 | -46.6 | 31.0 |
| le_30_4_2024 | hanoi_network | scheme_sens_wind_dir | 10 | 45 | 11 | 3.0 | -5.9 | -45.5 | 51.9 | 28.2 | -0.3 | -0.7 | 0.0 | 279.0 | 124.0 | -50.5 | 28.5 |
| le_30_4_2024 | hanoi_network | scheme_sens_all_groups | 10 | 45 | 7 | 3.0 | -27.2 | -62.7 | 20.5 | 27.9 | -0.6 | -0.9 | -0.2 | 212.0 | 88.0 | -65.2 | 6.3 |
| le_30_4_2024 | hanoi_network | scheme_sens_no_fire | 10 | 45 | 29 | 5.0 | 10.2 | -34.6 | 88.6 | 20.7 | -0.1 | -0.4 | 0.2 | 309.0 | 143.0 | -34.8 | 48.2 |
| le_30_4_2024 | hanoi_network | qc_ok | 10 | 39 | 15 | 4.0 | 10.9 | -35.2 | 91.6 | 20.4 | -0.1 | -0.5 | 0.2 | 302.0 | 135.0 | -38.5 | 46.3 |
| le_30_4_2024 | hanoi_network | core | 7 | 35 | 14 | 4.0 | 18.3 | -30.7 | 107.1 | 35.8 | -0.1 | -0.6 | 0.2 | 309.0 | 140.0 | -34.1 | 61.8 |
| le_30_4_2024 | us_embassy | main | 10 | 5 | 2 | 2.0 | 39.6 | -7.4 | 112.5 | 75.8 | -0.2 | -0.7 | 0.2 | 293.0 | 145.0 | -21.6 | 80.0 |
| le_30_4_2024 | us_embassy | scheme_sens_terciles | 10 | 5 | 4 | 4.0 | 27.0 | -19.6 | 108.6 | 57.0 | -0.2 | -0.6 | 0.2 | 223.0 | 100.0 | -20.8 | 69.9 |
| le_30_4_2024 | us_embassy | scheme_sens_wind_dir | 10 | 5 | 1 | 1.0 | 47.5 | -16.4 | 193.1 | 72.0 | -0.2 | -0.6 | 0.3 | 258.0 | 130.0 | -22.7 | 93.9 |
| le_30_4_2024 | us_embassy | scheme_sens_all_groups | 10 | 5 | 1 | 1.0 | -3.9 | -56.3 | 76.1 | 27.6 | -0.3 | -0.7 | 0.1 | 158.0 | 90.0 | -56.6 | 34.4 |
| le_30_4_2024 | us_embassy | scheme_sens_no_fire | 10 | 5 | 5 | 5.0 | 28.0 | -12.7 | 94.2 | 41.7 | -0.1 | -0.4 | 0.2 | 291.0 | 148.0 | -17.0 | 60.3 |
| le_30_4_2024 | us_embassy | qc_ok | 10 | 5 | 2 | 2.0 | 39.6 | -7.9 | 112.1 | 75.8 | -0.2 | -0.7 | 0.2 | 293.0 | 145.0 | -21.6 | 80.0 |

![Hiệu ứng](figures/q4_effects.png)

## 3. Cuối tuần (mức thấp nhất của quan hệ liều lượng)

| source | event_station_days | matched | matched_dates | matched_stations | effect | ci_low | ci_high |
|---|---|---|---|---|---|---|---|
| hanoi_network | 810 | 537 | 71 | 19 | -0.6 | -9.9 | 10.9 |
| us_embassy | 76 | 52 | 52 | 1 | -2.9 | -9.9 | 4.2 |

## 4. Hồi quy kiểm tra chéo

| source | model | term | station_days | effect | ci_low | ci_high | placebos | interval | rows | tet_rows_by_year |
|---|---|---|---|---|---|---|---|---|---|---|
| hanoi_network | with_fire | tet_2025 | 92 | -26.9 | -52.1 | 2.0 | 295.0 | placebo | 3626 | 2024:28 2025:64 |
| hanoi_network | with_fire | le_30_4_2024 | 70 | -8.4 | -43.6 | 34.0 | 230.0 | placebo | 3626 | 2024:28 2025:64 |
| hanoi_network | with_fire | weekend | 844 | -4.0 | -11.2 | 4.4 | — | block bootstrap | 3626 | 2024:28 2025:64 |
| hanoi_network | no_fire | tet_2025 | 92 | -28.7 | -52.6 | 2.8 | 306.0 | placebo | 3821 | 2024:28 2025:64 |
| hanoi_network | no_fire | le_30_4_2024 | 70 | 1.9 | -41.0 | 54.0 | 254.0 | placebo | 3821 | 2024:28 2025:64 |
| hanoi_network | no_fire | weekend | 879 | -4.4 | -11.6 | 3.2 | — | block bootstrap | 3821 | 2024:28 2025:64 |
| us_embassy | with_fire | tet_2025 | 14 | -19.8 | -45.3 | 12.1 | 271.0 | placebo | 320 | 2024:6 2025:8 |
| us_embassy | with_fire | le_30_4_2024 | 5 | 5.8 | -34.5 | 60.3 | 273.0 | placebo | 320 | 2024:6 2025:8 |
| us_embassy | with_fire | weekend | 81 | -1.2 | -9.0 | 7.1 | — | block bootstrap | 320 | 2024:6 2025:8 |
| us_embassy | no_fire | tet_2025 | 14 | -21.4 | -44.9 | 12.2 | 280.0 | placebo | 342 | 2024:6 2025:8 |
| us_embassy | no_fire | le_30_4_2024 | 5 | 18.3 | -26.1 | 82.2 | 295.0 | placebo | 342 | 2024:6 2025:8 |
| us_embassy | no_fire | weekend | 87 | -1.1 | -9.0 | 6.9 | — | block bootstrap | 342 | 2024:6 2025:8 |

## 5. Balance sau ghép (chỉ mô tả)

Trung bình giá trị liên tục của trạm-ngày sự kiện ghép được, so với trung bình các ngày đối chứng của chúng.

| variable | event_mean | control_mean | event | source |
|---|---|---|---|---|
| wind_speed | 2.46 | 2.64 | tet_2025 | hanoi_network |
| rain | 1.14 | 1.48 | tet_2025 | hanoi_network |
| blh_day | 821.61 | 722.38 | tet_2025 | hanoi_network |
| fires_up_day | 9.00 | 14.71 | tet_2025 | hanoi_network |
| wind_speed | 2.49 | 2.82 | tet_2025 | us_embassy |
| rain | 0.97 | 1.44 | tet_2025 | us_embassy |
| blh_day | 876.98 | 772.62 | tet_2025 | us_embassy |
| fires_up_day | 11.71 | 21.70 | tet_2025 | us_embassy |
| wind_speed | 2.32 | 2.17 | le_30_4_2024 | hanoi_network |
| rain | 0.85 | 4.46 | le_30_4_2024 | hanoi_network |
| blh_day | 859.84 | 723.39 | le_30_4_2024 | hanoi_network |
| fires_up_day | 324.06 | 13.57 | le_30_4_2024 | hanoi_network |
| wind_speed | 2.31 | 2.26 | le_30_4_2024 | us_embassy |
| rain | 0.45 | 0.14 | le_30_4_2024 | us_embassy |
| blh_day | 1072.69 | 875.98 | le_30_4_2024 | us_embassy |
| fires_up_day | 886.50 | 5.29 | le_30_4_2024 | us_embassy |

## 6. Đêm Giao thừa 2025 theo giờ (chỉ mô tả)

Trung vị thành phố (mạng Hà Nội cần ≥ 3 trạm). Ngày mùng 1 bị bỏ khỏi ngày sự kiện ở phương án chính.

| source | local_time | median | stations |
|---|---|---|---|
| hanoi_network | 28/01 18:00 | 36.7 | 11 |
| hanoi_network | 28/01 19:00 | 39.2 | 11 |
| hanoi_network | 28/01 20:00 | 38.9 | 11 |
| hanoi_network | 28/01 21:00 | 57.6 | 11 |
| hanoi_network | 28/01 22:00 | 73.3 | 11 |
| hanoi_network | 28/01 23:00 | 65.4 | 11 |
| hanoi_network | 29/01 00:00 | 77.2 | 11 |
| hanoi_network | 29/01 01:00 | 87.4 | 11 |
| hanoi_network | 29/01 02:00 | 83.8 | 11 |
| hanoi_network | 29/01 03:00 | 78.8 | 11 |
| hanoi_network | 29/01 04:00 | 65.6 | 11 |
| hanoi_network | 29/01 05:00 | 62.3 | 11 |
| hanoi_network | 29/01 06:00 | 57.9 | 11 |
| us_embassy | 28/01 18:00 | 63.0 | 1 |
| us_embassy | 28/01 19:00 | 75.0 | 1 |
| us_embassy | 28/01 20:00 | 68.0 | 1 |
| us_embassy | 28/01 21:00 | 83.0 | 1 |
| us_embassy | 28/01 22:00 | 113.0 | 1 |
| us_embassy | 28/01 23:00 | 101.0 | 1 |
| us_embassy | 29/01 00:00 | 101.0 | 1 |
| us_embassy | 29/01 02:00 | 168.0 | 1 |
| us_embassy | 29/01 03:00 | 150.0 | 1 |
| us_embassy | 29/01 04:00 | 138.0 | 1 |
| us_embassy | 29/01 05:00 | 130.0 | 1 |
| us_embassy | 29/01 06:00 | 121.0 | 1 |

## 7. Giới hạn khi đọc

- **Tết 2025 nằm đúng điểm chuyển mùa.** Trong cửa sổ đối chứng, 12/2024–1/2025 bẩn hơn hẳn 2–3/2025. Ghép theo nhóm thời tiết chọn phần lớn ngày đối chứng ở 2–3/2025, còn hồi quy so trong cùng tháng; vì vậy hai cách cho kết quả khác chiều. Với một lần Tết, dữ liệu **không tách được** tác động của kỳ nghỉ khỏi sự chuyển mùa.
- **Một lần Tết, một kỳ lễ.** Mỗi sự kiện chỉ xảy ra một lần; kết quả là của **lần đó** (case study), không phải quy luật.
- **CI placebo giả định** sai số trong kỳ nghỉ giống sai số trên các đợt ngày thường. Kỳ nghỉ không rơi ngẫu nhiên vào lịch (Tết luôn ở cuối mùa đông), nên giả định này không kiểm được trọn; phương án chỉ dùng placebo cùng mùa là một phần kiểm tra.
- **Q4 đo tổng thay đổi gắn với kỳ nghỉ:** giao thông, sản xuất, người rời thành phố, đốt vàng mã, pháo. Không tách được từng nguồn, và không phải "phần do con người" của cả năm.
- **Ghép thô:** gió và lớp biên 2 mức, mưa, mức cháy; không ghép hướng gió ở phương án chính. Ngưỡng nhóm tính theo mùa, nên cửa sổ đối chứng của Tết (12–3) trộn ngưỡng mùa đông và mùa xuân. Xem bảng balance.
- **Ghép chỉ trên phần ghép được.** Lễ 30/4/2024 chỉ ghép được một phần nhỏ trạm-ngày; ước lượng đại diện cho phần đó.
- **Thứ tự liều lượng (c)** chỉ so điểm ước lượng; các CI có thể chồng nhau.
- **Hồi quy** giả định quan hệ cộng tính trên thang log; biến Tết gồm cả các ngày Tết 2024 có trong mẫu.
