# MV: các biến thời tiết cùng lúc

> File **sinh tự động** bởi `src/aqp/analysis/multivariate.py`; đừng sửa tay. Cách tính chốt trong `docs/problem.md` mục 2.1 ("MV") trước khi tính. **Mô tả**, làm sau mọi kết quả; không có phán quyết, không đổi Q2, không vào `all_tests`.

Một ngày của thành phố, giai đoạn chính; thời tiết của ô ERA5 trung tâm. `y` = ln PM2.5; `ventilation` = gió × lớp biên 9–17 giờ (m²/s); `log_fires` = ln(1 + điểm cháy đầu gió). PM2.5 theo hướng gió: xem pollution rose của Q2 (`reports/q2_weather.md` mục 5).

## 1. Tương quan Spearman (mạng Hà Nội)

| pair | all | winter | spring | summer | autumn |
| --- | --- | --- | --- | --- | --- |
| blh_day ~ log_fires | 0.43 | 0.54 | 0.09 | 0.20 | 0.48 |
| blh_day ~ rain | -0.57 | -0.65 | -0.51 | -0.70 | -0.44 |
| blh_day ~ ventilation | 0.73 | 0.66 | 0.84 | 0.72 | 0.79 |
| blh_day ~ wind_steadiness | -0.06 | -0.37 | -0.00 | 0.06 | 0.08 |
| rain ~ log_fires | -0.44 | -0.58 | -0.05 | -0.17 | -0.58 |
| rain ~ wind_steadiness | 0.11 | 0.58 | 0.14 | -0.01 | 0.27 |
| ventilation ~ log_fires | 0.10 | 0.00 | -0.03 | -0.12 | 0.23 |
| ventilation ~ rain | -0.37 | -0.16 | -0.30 | -0.50 | -0.13 |
| ventilation ~ wind_steadiness | 0.48 | 0.31 | 0.35 | 0.56 | 0.49 |
| wind_speed ~ blh_day | 0.21 | -0.05 | 0.44 | 0.23 | 0.34 |
| wind_speed ~ log_fires | -0.21 | -0.45 | -0.20 | -0.37 | -0.03 |
| wind_speed ~ rain | -0.04 | 0.44 | -0.04 | -0.17 | 0.24 |
| wind_speed ~ ventilation | 0.80 | 0.67 | 0.84 | 0.82 | 0.80 |
| wind_speed ~ wind_steadiness | 0.76 | 0.79 | 0.63 | 0.77 | 0.73 |
| wind_steadiness ~ log_fires | -0.48 | -0.68 | -0.55 | -0.56 | -0.33 |
| y ~ blh_day | 0.24 | 0.39 | -0.24 | 0.19 | 0.06 |
| y ~ log_fires | 0.44 | 0.56 | -0.09 | 0.25 | 0.37 |
| y ~ rain | -0.65 | -0.53 | -0.43 | -0.17 | -0.65 |
| y ~ ventilation | 0.01 | -0.20 | -0.34 | -0.13 | -0.30 |
| y ~ wind_speed | -0.23 | -0.65 | -0.37 | -0.35 | -0.59 |
| y ~ wind_steadiness | -0.32 | -0.78 | -0.19 | -0.47 | -0.49 |

Đủ mọi cặp và Đại sứ quán: `reports/multivariate/spearman.csv`.

## 2. Phần tại chỗ theo mô hình hộp

Theo mô hình hộp C = C_nền + Q/V, −β trong ln PM2.5 = α + β·ln(thông gió) là phần do nguồn tại chỗ trong nồng độ, tại mức trung bình. So với "khoảng 1/3 là nguồn tại chỗ" (GAINS, dẫn trong báo cáo). Quy tắc đọc (sửa 2026-12-05, sửa một lỗi logic sau khi đã thấy kết quả; `docs/problem.md` "NB"): CI chứa 1/3 và không chứa 0 → "matches 1/3"; chứa cả 0 và 1/3 → "undetermined (CI holds 0 and 1/3)"; hẳn trên 1/3 → "higher than 1/3"; dưới 1/3 và trên 0 → "lower than 1/3"; dưới 1/3 và chứa 0 → "lower than 1/3, not distinguished from 0".

**Số chính:** −β của hồi quy nhiều biến có thông gió (mục 3, giữ mùa, mưa, cháy và hướng gió cố định).

| source | model | local_share | ci_low | ci_high | r2 | days | reading |
| --- | --- | --- | --- | --- | --- | --- | --- |
| hanoi_network | ventilation | 0.31 | 0.21 | 0.41 | 0.62 | 303 | matches 1/3 |
| us_embassy | ventilation | 0.25 | 0.15 | 0.35 | 0.53 | 279 | matches 1/3 |

**Phụ:** độ dốc một biến trong từng mùa. Mưa đi cùng lớp biên thấp và làm sạch không khí, nên độ dốc một biến bị kéo về 0.

| season | days | stretches | local_share | ci_low | ci_high | r2 | reading | source |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| winter | 87 | 2 | 0.14 | -0.19 | 0.46 | 0.01 | undetermined (CI holds 0 and 1/3) | hanoi_network |
| spring | 46 | 1 | 0.19 | -0.03 | 0.40 | 0.09 | undetermined (CI holds 0 and 1/3) | hanoi_network |
| summer | 102 | 1 | 0.08 | -0.11 | 0.25 | 0.01 | lower than 1/3, not distinguished from 0 | hanoi_network |
| autumn | 86 | 1 | 0.35 | 0.12 | 0.54 | 0.12 | matches 1/3 | hanoi_network |
| winter | 66 | 2 | 0.08 | -0.31 | 0.37 | 0.01 | undetermined (CI holds 0 and 1/3) | us_embassy |
| spring | 61 | 1 | 0.11 | -0.06 | 0.31 | 0.03 | lower than 1/3, not distinguished from 0 | us_embassy |
| summer | 96 | 1 | 0.06 | -0.12 | 0.25 | 0.01 | lower than 1/3, not distinguished from 0 | us_embassy |
| autumn | 78 | 1 | 0.23 | -0.06 | 0.46 | 0.06 | undetermined (CI holds 0 and 1/3) | us_embassy |

**Cách đọc thận trọng:** khi thông gió kém trên cả vùng, phần lan truyền từ nơi khác và phần hạt thứ cấp cũng tăng. Vì vậy −β gộp cả những phần đó, có thể lớn hơn phần tại chỗ thật. Đây là một gần đúng thô, không phải phép phân bổ nguồn.

## 3. Hồi quy nhiều biến

`pct`: với biến log, % thay đổi của PM2.5 khi biến đó tăng gấp đôi, giữ các biến khác cố định; với biến giả, % so với nhóm gốc (mùa đông, gió hướng NE, ngày không mưa). CI 95 % bằng block bootstrap 7 ngày, khớp lại mỗi lần. Đây là quan hệ **gắn với**, không phải nhân quả.

| source | model | term | pct | pct_ci_low | pct_ci_high | pct_meaning | r2 | days |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| hanoi_network | wind_and_blh | season_spring | -9.42 | -22.68 | 5.74 | vs base | 0.70 | 303 |
| hanoi_network | wind_and_blh | season_summer | -58.69 | -65.77 | -50.88 | vs base | 0.70 | 303 |
| hanoi_network | wind_and_blh | season_autumn | -42.94 | -52.70 | -30.02 | vs base | 0.70 | 303 |
| hanoi_network | wind_and_blh | log_wind | -41.86 | -47.78 | -34.57 | per doubling | 0.70 | 303 |
| hanoi_network | wind_and_blh | log_blh | 26.31 | 7.73 | 47.43 | per doubling | 0.70 | 303 |
| hanoi_network | wind_and_blh | rain_1mm | -18.33 | -26.60 | -6.72 | vs base | 0.70 | 303 |
| hanoi_network | wind_and_blh | log_fires | 2.41 | -0.08 | 4.81 | per doubling | 0.70 | 303 |
| hanoi_network | wind_and_blh | wind_SE | 9.65 | -3.27 | 25.05 | vs base | 0.70 | 303 |
| hanoi_network | wind_and_blh | wind_SW | -7.07 | -22.48 | 13.14 | vs base | 0.70 | 303 |
| hanoi_network | wind_and_blh | wind_NW | -4.44 | -19.10 | 12.15 | vs base | 0.70 | 303 |
| hanoi_network | ventilation | season_spring | -17.79 | -31.82 | -1.52 | vs base | 0.62 | 303 |
| hanoi_network | ventilation | season_summer | -50.60 | -61.43 | -39.32 | vs base | 0.62 | 303 |
| hanoi_network | ventilation | season_autumn | -35.44 | -47.98 | -18.89 | vs base | 0.62 | 303 |
| hanoi_network | ventilation | log_ventilation | -19.20 | -24.49 | -13.30 | per doubling | 0.62 | 303 |
| hanoi_network | ventilation | rain_1mm | -34.00 | -40.86 | -24.58 | vs base | 0.62 | 303 |
| hanoi_network | ventilation | log_fires | 6.96 | 3.92 | 9.70 | per doubling | 0.62 | 303 |
| hanoi_network | ventilation | wind_SE | 13.09 | -2.95 | 30.62 | vs base | 0.62 | 303 |
| hanoi_network | ventilation | wind_SW | -3.82 | -23.46 | 22.23 | vs base | 0.62 | 303 |
| hanoi_network | ventilation | wind_NW | -2.29 | -18.00 | 15.08 | vs base | 0.62 | 303 |
| us_embassy | wind_and_blh | season_spring | -3.52 | -16.61 | 12.17 | vs base | 0.62 | 279 |
| us_embassy | wind_and_blh | season_summer | -38.04 | -48.39 | -26.60 | vs base | 0.62 | 279 |
| us_embassy | wind_and_blh | season_autumn | -19.28 | -32.67 | -2.17 | vs base | 0.62 | 279 |
| us_embassy | wind_and_blh | log_wind | -38.97 | -45.49 | -31.61 | per doubling | 0.62 | 279 |
| us_embassy | wind_and_blh | log_blh | 22.16 | 6.38 | 40.16 | per doubling | 0.62 | 279 |
| us_embassy | wind_and_blh | rain_1mm | -20.39 | -28.35 | -10.59 | vs base | 0.62 | 279 |
| us_embassy | wind_and_blh | log_fires | 3.01 | 0.20 | 5.41 | per doubling | 0.62 | 279 |
| us_embassy | wind_and_blh | wind_SE | 7.72 | -4.57 | 24.14 | vs base | 0.62 | 279 |
| us_embassy | wind_and_blh | wind_SW | -7.14 | -22.93 | 15.71 | vs base | 0.62 | 279 |
| us_embassy | wind_and_blh | wind_NW | -5.49 | -19.87 | 11.18 | vs base | 0.62 | 279 |
| us_embassy | ventilation | season_spring | -8.11 | -23.79 | 11.26 | vs base | 0.53 | 279 |
| us_embassy | ventilation | season_summer | -28.97 | -43.65 | -14.34 | vs base | 0.53 | 279 |
| us_embassy | ventilation | season_autumn | -8.50 | -25.91 | 13.99 | vs base | 0.53 | 279 |
| us_embassy | ventilation | log_ventilation | -16.05 | -21.52 | -9.68 | per doubling | 0.53 | 279 |
| us_embassy | ventilation | rain_1mm | -33.61 | -39.47 | -25.48 | vs base | 0.53 | 279 |
| us_embassy | ventilation | log_fires | 6.64 | 3.44 | 9.07 | per doubling | 0.53 | 279 |
| us_embassy | ventilation | wind_SE | 10.06 | -4.36 | 27.15 | vs base | 0.53 | 279 |
| us_embassy | ventilation | wind_SW | -9.32 | -27.20 | 18.50 | vs base | 0.53 | 279 |
| us_embassy | ventilation | wind_NW | -4.94 | -20.28 | 13.23 | vs base | 0.53 | 279 |

## 4. VIF

VIF > 5 được ghi là đa cộng tuyến đáng kể.

| term | vif | model | notable | source |
| --- | --- | --- | --- | --- |
| season_spring | 1.41 | wind_and_blh | False | hanoi_network |
| season_summer | 2.36 | wind_and_blh | False | hanoi_network |
| season_autumn | 1.66 | wind_and_blh | False | hanoi_network |
| log_wind | 1.42 | wind_and_blh | False | hanoi_network |
| log_blh | 1.86 | wind_and_blh | False | hanoi_network |
| rain_1mm | 2.02 | wind_and_blh | False | hanoi_network |
| log_fires | 1.92 | wind_and_blh | False | hanoi_network |
| wind_SE | 1.63 | wind_and_blh | False | hanoi_network |
| wind_SW | 1.21 | wind_and_blh | False | hanoi_network |
| wind_NW | 1.40 | wind_and_blh | False | hanoi_network |
| season_spring | 1.38 | ventilation | False | hanoi_network |
| season_summer | 2.14 | ventilation | False | hanoi_network |
| season_autumn | 1.56 | ventilation | False | hanoi_network |
| log_ventilation | 1.15 | ventilation | False | hanoi_network |
| rain_1mm | 1.65 | ventilation | False | hanoi_network |
| log_fires | 1.57 | ventilation | False | hanoi_network |
| wind_SE | 1.62 | ventilation | False | hanoi_network |
| wind_SW | 1.21 | ventilation | False | hanoi_network |
| wind_NW | 1.39 | ventilation | False | hanoi_network |
| season_spring | 1.57 | wind_and_blh | False | us_embassy |
| season_summer | 2.27 | wind_and_blh | False | us_embassy |
| season_autumn | 1.88 | wind_and_blh | False | us_embassy |
| log_wind | 1.42 | wind_and_blh | False | us_embassy |
| log_blh | 1.85 | wind_and_blh | False | us_embassy |
| rain_1mm | 1.88 | wind_and_blh | False | us_embassy |
| log_fires | 1.83 | wind_and_blh | False | us_embassy |
| wind_SE | 1.60 | wind_and_blh | False | us_embassy |
| wind_SW | 1.21 | wind_and_blh | False | us_embassy |
| wind_NW | 1.43 | wind_and_blh | False | us_embassy |
| season_spring | 1.55 | ventilation | False | us_embassy |
| season_summer | 2.11 | ventilation | False | us_embassy |
| season_autumn | 1.75 | ventilation | False | us_embassy |
| log_ventilation | 1.16 | ventilation | False | us_embassy |
| rain_1mm | 1.53 | ventilation | False | us_embassy |
| log_fires | 1.55 | ventilation | False | us_embassy |
| wind_SE | 1.59 | ventilation | False | us_embassy |
| wind_SW | 1.21 | ventilation | False | us_embassy |
| wind_NW | 1.43 | ventilation | False | us_embassy |

## 5. Giới hạn khi đọc

- Thời tiết lấy từ **một ô ERA5** cho cả thành phố; lớp biên là số của mô hình tái phân tích.
- **Các ngày liền nhau không độc lập**; CI bằng block bootstrap đã tính phần này một phần.
- **Mô hình hộp** giả định mức nền và nguồn thải không đổi trong mùa.
- Một năm dữ liệu; hệ số theo mùa dựa trên 46–102 ngày.
