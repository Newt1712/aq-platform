# FP: Q1, Q6 khi nhóm trạm không đổi theo ngày

> File **sinh tự động** bởi `src/aqp/analysis/panel_check.py`; đừng sửa tay. Cách tính chốt trong `docs/problem.md` mục 2.1 ("FP") trước khi tính. Sensitivity **làm sau** mọi kết quả: không đổi phán quyết đã đăng ký, không vào `all_tests`. Chỉ mạng Hà Nội.

**Core** = trạm hoạt động ≥ 300 ngày trong giai đoạn chính và có ≥ 70 % số giờ của cả giai đoạn dùng được (8 trạm: 2161290, 2161292, 2161305, 2161309, 2161311, 2161312, 2161320, 2161323).

- `main`: phương án đã đăng ký (trung vị các trạm có số liệu hôm đó, ≥ 3 trạm).
- `P1_core_panel`: chỉ trạm core, chỉ ngày có ≥ 6 trạm core.
- `P2_station_adjusted`: mọi trạm, sau khi khử hiệu ứng trạm bằng mô hình ln PM2.5 = trạm + ngày.
- `P3_panel_adjusted`: P2 trên các ngày của P1.

## 1. Ước lượng theo phương án

Q1: chênh lệch trung vị, µg/m³. Q6 `majority_above_aqg`: tỷ lệ ngày vượt AQG trừ 50 (điểm %); `winter_minus_*`: chênh lệch tỷ lệ vượt ngưỡng (điểm %).

| question | test | P1_core_panel | P2_station_adjusted | P3_panel_adjusted | main |
| --- | --- | --- | --- | --- | --- |
| Q1 | weekday_minus_weekend | -0.26 | -2.55 | -1.10 | -3.21 |
| Q1 | winter_minus_summer | 46.92 | 45.54 | 47.70 | 44.17 |
| Q6 | majority_above_aqg | 29.55 | 27.26 | 26.58 | 27.88 |
| Q6 | winter_minus_autumn_50 | 40.09 | 25.10 | 39.50 | 27.44 |
| Q6 | winter_minus_autumn_aqg | 10.13 | 16.31 | 13.92 | 15.16 |
| Q6 | winter_minus_spring_50 | 47.47 | 26.16 | 40.89 | 31.53 |
| Q6 | winter_minus_spring_aqg | 0.00 | -2.30 | 3.45 | -3.45 |
| Q6 | winter_minus_summer_50 | 57.81 | 40.40 | 54.69 | 40.23 |
| Q6 | winter_minus_summer_aqg | 48.45 | 51.62 | 52.58 | 47.53 |

## 2. Chi tiết và cách đọc

Cách đọc (chốt trước), so với `main`: cùng dấu và cùng nhãn → "does not depend on the stations"; cùng dấu, khác nhãn → "direction holds, certainty changes"; khác dấu → "depends on the stations".

| variant | question | test | estimate | ci_low | ci_high | verdict | reading |
| --- | --- | --- | --- | --- | --- | --- | --- |
| main | Q1 | winter_minus_summer | 44.17 | 27.12 | 62.21 | consistent |  |
| main | Q1 | weekday_minus_weekend | -3.21 | -7.92 | 6.43 | not supported |  |
| main | Q6 | majority_above_aqg | 27.88 | 19.08 | 35.85 | consistent |  |
| main | Q6 | winter_minus_spring_aqg | -3.45 | -8.05 | 0.00 | not supported |  |
| main | Q6 | winter_minus_summer_aqg | 47.53 | 30.40 | 64.61 | supported |  |
| main | Q6 | winter_minus_autumn_aqg | 15.16 | 1.77 | 30.33 | supported |  |
| main | Q6 | winter_minus_spring_50 | 31.53 | 9.28 | 50.56 | supported |  |
| main | Q6 | winter_minus_summer_50 | 40.23 | 22.62 | 57.47 | supported |  |
| main | Q6 | winter_minus_autumn_50 | 27.44 | 7.65 | 45.49 | supported |  |
| P1_core_panel | Q1 | winter_minus_summer | 46.92 | 30.52 | 65.91 | consistent | does not depend on the stations |
| P1_core_panel | Q1 | weekday_minus_weekend | -0.26 | -7.83 | 8.49 | not supported | does not depend on the stations |
| P1_core_panel | Q6 | majority_above_aqg | 29.55 | 20.20 | 37.91 | consistent | does not depend on the stations |
| P1_core_panel | Q6 | winter_minus_spring_aqg | 0.00 | 0.00 | 0.00 | not supported | depends on the stations |
| P1_core_panel | Q6 | winter_minus_summer_aqg | 48.45 | 31.91 | 65.22 | supported | does not depend on the stations |
| P1_core_panel | Q6 | winter_minus_autumn_aqg | 10.13 | 1.47 | 20.59 | supported | does not depend on the stations |
| P1_core_panel | Q6 | winter_minus_spring_50 | 47.47 | 17.60 | 73.02 | supported | does not depend on the stations |
| P1_core_panel | Q6 | winter_minus_summer_50 | 57.81 | 36.51 | 78.12 | supported | does not depend on the stations |
| P1_core_panel | Q6 | winter_minus_autumn_50 | 40.09 | 15.89 | 63.21 | supported | does not depend on the stations |
| P2_station_adjusted | Q1 | winter_minus_summer | 45.54 | 28.59 | 63.10 | consistent | does not depend on the stations |
| P2_station_adjusted | Q1 | weekday_minus_weekend | -2.55 | -7.62 | 6.43 | not supported | does not depend on the stations |
| P2_station_adjusted | Q6 | majority_above_aqg | 27.26 | 17.79 | 35.93 | consistent | does not depend on the stations |
| P2_station_adjusted | Q6 | winter_minus_spring_aqg | -2.30 | -6.74 | 0.00 | not supported | does not depend on the stations |
| P2_station_adjusted | Q6 | winter_minus_summer_aqg | 51.62 | 33.54 | 68.27 | supported | does not depend on the stations |
| P2_station_adjusted | Q6 | winter_minus_autumn_aqg | 16.31 | 2.90 | 31.83 | supported | does not depend on the stations |
| P2_station_adjusted | Q6 | winter_minus_spring_50 | 26.16 | -2.77 | 49.31 | not supported | direction holds, certainty changes |
| P2_station_adjusted | Q6 | winter_minus_summer_50 | 40.40 | 23.85 | 56.63 | supported | does not depend on the stations |
| P2_station_adjusted | Q6 | winter_minus_autumn_50 | 25.10 | 4.04 | 44.45 | supported | does not depend on the stations |
| P3_panel_adjusted | Q1 | winter_minus_summer | 47.70 | 29.56 | 67.25 | consistent | does not depend on the stations |
| P3_panel_adjusted | Q1 | weekday_minus_weekend | -1.10 | -7.72 | 7.28 | not supported | does not depend on the stations |
| P3_panel_adjusted | Q6 | majority_above_aqg | 26.58 | 16.78 | 35.77 | consistent | does not depend on the stations |
| P3_panel_adjusted | Q6 | winter_minus_spring_aqg | 3.45 | 0.00 | 10.34 | not supported | depends on the stations |
| P3_panel_adjusted | Q6 | winter_minus_summer_aqg | 52.58 | 35.42 | 69.81 | supported | does not depend on the stations |
| P3_panel_adjusted | Q6 | winter_minus_autumn_aqg | 13.92 | 3.30 | 26.99 | supported | does not depend on the stations |
| P3_panel_adjusted | Q6 | winter_minus_spring_50 | 40.89 | 5.42 | 70.32 | supported | does not depend on the stations |
| P3_panel_adjusted | Q6 | winter_minus_summer_50 | 54.69 | 31.75 | 76.57 | supported | does not depend on the stations |
| P3_panel_adjusted | Q6 | winter_minus_autumn_50 | 39.50 | 13.55 | 64.52 | supported | does not depend on the stations |

## 3. Số ngày có giá trị theo mùa

| season | main | P1_core_panel | P2_station_adjusted | P3_panel_adjusted |
| --- | --- | --- | --- | --- |
| autumn | 86 | 79 | 86 | 79 |
| spring | 46 | 29 | 46 | 29 |
| summer | 102 | 97 | 102 | 97 |
| winter | 87 | 64 | 87 | 64 |

## 4. Hiệu ứng trạm (P2)

`factor` = exp(hiệu ứng): trạm cao hơn trạm "trung bình" bao nhiêu lần, sau khi đã tính đến ngày đo.

| location_id | effect | core | factor |
| --- | --- | --- | --- |
| 2161297 | -0.62 | False | 0.54 |
| 2161310 | -0.38 | False | 0.68 |
| 2161305 | -0.31 | True | 0.73 |
| 2161319 | -0.31 | False | 0.73 |
| 2161312 | -0.24 | True | 0.79 |
| 2161314 | -0.23 | False | 0.80 |
| 2161296 | -0.21 | False | 0.81 |
| 2161318 | -0.16 | False | 0.86 |
| 2161294 | -0.15 | False | 0.86 |
| 2161301 | -0.12 | False | 0.89 |
| 2161321 | -0.09 | False | 0.91 |
| 2161313 | -0.09 | False | 0.91 |
| 2161311 | -0.07 | True | 0.93 |
| 2161303 | -0.06 | False | 0.94 |
| 2161302 | -0.02 | False | 0.98 |
| 2161309 | -0.01 | True | 0.99 |
| 2161291 | 0.07 | False | 1.07 |
| 2161293 | 0.07 | False | 1.07 |
| 2161290 | 0.10 | True | 1.11 |
| 2161323 | 0.15 | True | 1.16 |
| 2161299 | 0.21 | False | 1.23 |
| 2161320 | 0.22 | True | 1.24 |
| 2161292 | 0.31 | True | 1.37 |
| 2161306 | 0.45 | False | 1.56 |
| 2161316 | 0.48 | False | 1.61 |
| 2161298 | 0.51 | False | 1.66 |
| 2161317 | 0.52 | False | 1.68 |

## 5. Giới hạn khi đọc

- **CI không gồm độ bất định của hiệu ứng trạm** (không khớp lại trong mỗi lần lặp bootstrap).
- **Mô hình hai chiều giả định hiệu ứng trạm không đổi theo mùa** (trên thang log). Trạm có chênh lệch với các trạm khác lớn hơn vào mùa đông thì vẫn còn một phần ảnh hưởng.
- **Ngưỡng của Q6 so trên giá trị đã khử** ở P2, P3, tức mức của một trạm "trung bình" về vị trí, không phải trung vị của các trạm đo hôm đó.
- **P1 có rất ít ngày vào tháng 2–3/2024** (xem mục 3), nên mùa đông và mùa xuân của P1 chủ yếu là 12/2024–1/2025 và 4–5/2024.
