# NB: lớp biên ban đêm

> File **sinh tự động** bởi `src/aqp/analysis/night_blh.py`; đừng sửa tay. Cách tính chốt trong `docs/problem.md` mục 2.1 ("NB") trước khi tính trong pipeline. Làm **sau** mọi kết quả: không đổi phán quyết đã đăng ký của Q2, không vào `all_tests`.

`blh_night`: trung bình độ cao lớp biên 0–6 giờ; `blh_day`: 9–17 giờ (biến của Q2, MV, EX); `blh_24h`: trung bình 24 giờ. Cùng ô ERA5 trung tâm. `blhn_m2`: 1 = ≤ trung vị lớp biên đêm của mùa, 2 = trên.

Trung vị lớp biên đêm theo mùa (m): autumn 79, spring 205, summer 142, winter 118.

## 1. Spearman (mạng Hà Nội)

| pair | all | winter | spring | summer | autumn |
| --- | --- | --- | --- | --- | --- |
| blh_day ~ blh_night | -0.20 | -0.38 | 0.01 | -0.05 | -0.06 |
| y ~ blh_24h | -0.03 | -0.28 | -0.48 | -0.01 | -0.22 |
| y ~ blh_day | 0.24 | 0.39 | -0.24 | 0.19 | 0.06 |
| y ~ blh_night | -0.48 | -0.67 | -0.60 | -0.42 | -0.71 |

## 2. Hồi quy như MV

`wind_day_and_night_blh`: có cả hai lớp biên; `wind_and_night_blh`: thay lớp biên ngày bằng lớp biên đêm; `ventilation_24h`: thông gió theo lớp biên 24 giờ. `pct` = % thay đổi khi biến tăng gấp đôi, giữ các biến khác cố định (mùa, mưa, cháy, hướng gió; không in hệ số của biến giả).

| source | model | term | pct | pct_ci_low | pct_ci_high | r2 | days |
| --- | --- | --- | --- | --- | --- | --- | --- |
| hanoi_network | wind_day_and_night_blh | log_wind | -23.66 | -33.64 | -11.87 | 0.73 | 303 |
| hanoi_network | wind_day_and_night_blh | log_blh | 13.85 | -2.64 | 32.32 | 0.73 | 303 |
| hanoi_network | wind_day_and_night_blh | log_blh_night | -13.37 | -17.41 | -9.30 | 0.73 | 303 |
| hanoi_network | wind_day_and_night_blh | rain_1mm | -18.03 | -25.96 | -7.18 | 0.73 | 303 |
| hanoi_network | wind_day_and_night_blh | log_fires | 1.83 | -0.51 | 3.99 | 0.73 | 303 |
| hanoi_network | wind_and_night_blh | log_wind | -18.30 | -26.53 | -8.41 | 0.73 | 303 |
| hanoi_network | wind_and_night_blh | log_blh_night | -14.72 | -18.64 | -11.01 | 0.73 | 303 |
| hanoi_network | wind_and_night_blh | rain_1mm | -22.36 | -29.52 | -13.34 | 0.73 | 303 |
| hanoi_network | wind_and_night_blh | log_fires | 2.64 | 0.27 | 4.92 | 0.73 | 303 |
| hanoi_network | ventilation_24h | log_ventilation | -21.71 | -25.61 | -17.40 | 0.66 | 303 |
| hanoi_network | ventilation_24h | rain_1mm | -31.24 | -37.91 | -22.09 | 0.66 | 303 |
| hanoi_network | ventilation_24h | log_fires | 5.32 | 2.49 | 8.00 | 0.66 | 303 |
| us_embassy | wind_day_and_night_blh | log_wind | -20.30 | -29.31 | -10.36 | 0.69 | 279 |
| us_embassy | wind_day_and_night_blh | log_blh | 11.42 | -2.20 | 26.03 | 0.69 | 279 |
| us_embassy | wind_day_and_night_blh | log_blh_night | -13.62 | -17.05 | -10.08 | 0.69 | 279 |
| us_embassy | wind_day_and_night_blh | rain_1mm | -18.25 | -25.51 | -9.47 | 0.69 | 279 |
| us_embassy | wind_day_and_night_blh | log_fires | 2.57 | 0.10 | 4.59 | 0.69 | 279 |
| us_embassy | wind_and_night_blh | log_wind | -15.63 | -23.13 | -7.07 | 0.68 | 279 |
| us_embassy | wind_and_night_blh | log_blh_night | -14.57 | -17.87 | -11.20 | 0.68 | 279 |
| us_embassy | wind_and_night_blh | rain_1mm | -21.93 | -27.69 | -14.93 | 0.68 | 279 |
| us_embassy | wind_and_night_blh | log_fires | 3.25 | 0.74 | 5.46 | 0.68 | 279 |
| us_embassy | ventilation_24h | log_ventilation | -19.42 | -23.58 | -14.78 | 0.58 | 279 |
| us_embassy | ventilation_24h | rain_1mm | -31.32 | -37.01 | -23.81 | 0.58 | 279 |
| us_embassy | ventilation_24h | log_fires | 5.41 | 2.43 | 7.72 | 0.58 | 279 |

VIF lớn nhất: 2.85 (đủ ở `reports/night_blh/vif.csv`).

Phần tại chỗ theo mô hình hộp với lớp biên 24 giờ (quy tắc đọc đã sửa của MV):

| source | model | local_share | ci_low | ci_high | r2 | days | reading |
| --- | --- | --- | --- | --- | --- | --- | --- |
| hanoi_network | ventilation_24h | 0.35 | 0.28 | 0.43 | 0.66 | 303 | matches 1/3 |
| us_embassy | ventilation_24h | 0.31 | 0.23 | 0.39 | 0.58 | 279 | matches 1/3 |

## 3. Q2 phụ: gió × lớp biên ban đêm

Cùng thủ tục với phép so chính của Q2 (K3): xấu = gió và lớp biên đêm cùng ≤ trung vị mùa; tốt = cả hai trên. Phán quyết chính của Q2 giữ nguyên. Dòng `wind_blhnight_2groups_dry` (N6, thêm sau N3): cùng phép so, chỉ trên ngày mưa < 1 mm; mùa không đủ ngày thì không vào phép gộp (cột `seasons`).

| source | contrast | percent | ci_low | ci_high | seasons | bad_days | good_days | verdict |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| hanoi_network | wind_blhnight_2groups | 95.82 | 62.27 | 113.49 | winter spring summer autumn | 112 | 131 | supported |
| hanoi_network | wind_blhnight_2groups_dry | 87.80 | 53.49 | 115.64 | winter spring autumn | 68 | 52 | supported |
| us_embassy | wind_blhnight_2groups | 93.52 | 63.14 | 108.78 | winter spring summer autumn | 100 | 123 | supported |
| us_embassy | wind_blhnight_2groups_dry | 86.43 | 57.61 | 107.68 | winter spring autumn | 59 | 47 | supported |

**Tỷ lệ ngày mưa ≥ 1 mm trong hai nhóm (N6).** Nhóm xấu và nhóm tốt của phép so tính cả ngày mưa có tỷ lệ ngày mưa khác nhau, nên một phần chênh lệch của chúng là do mưa; phép so trên ngày khô bỏ phần đó. Dòng `wind_blh_2groups` là phép so chính đã đăng ký của Q2 (lớp biên ban ngày), lấy từ `reports/q2/by_season.csv`.

| source | contrast | season | bad_days | good_days | rain_share_bad | rain_share_good | enough | percent |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| hanoi_network | wind_blh_2groups | winter | 18 | 19 | 0.17 | 0.00 | True | 56.48 |
| hanoi_network | wind_blh_2groups | spring | 14 | 19 | 0.36 | 0.05 | True | 38.37 |
| hanoi_network | wind_blh_2groups | summer | 30 | 34 | 0.97 | 0.56 | True | 9.10 |
| hanoi_network | wind_blh_2groups | autumn | 24 | 29 | 0.50 | 0.34 | True | 61.94 |
| us_embassy | wind_blh_2groups | winter | 13 | 18 | 0.23 | 0.06 | True | 52.47 |
| us_embassy | wind_blh_2groups | spring | 21 | 21 | 0.48 | 0.05 | True | 15.51 |
| us_embassy | wind_blh_2groups | summer | 24 | 34 | 0.96 | 0.56 | True | 12.78 |
| us_embassy | wind_blh_2groups | autumn | 22 | 25 | 0.46 | 0.28 | True | 53.45 |
| hanoi_network | wind_blhnight_2groups | winter | 36 | 35 | 0.00 | 0.34 | True | 142.37 |
| hanoi_network | wind_blhnight_2groups | spring | 13 | 20 | 0.23 | 0.30 | True | 49.80 |
| hanoi_network | wind_blhnight_2groups | summer | 33 | 41 | 0.88 | 0.73 | True | 48.43 |
| hanoi_network | wind_blhnight_2groups | autumn | 30 | 35 | 0.27 | 0.57 | True | 172.82 |
| hanoi_network | wind_blhnight_2groups_dry | winter | 36 | 23 | 0.00 | 0.00 | True | 130.09 |
| hanoi_network | wind_blhnight_2groups_dry | spring | 10 | 14 | 0.00 | 0.00 | True | 53.25 |
| hanoi_network | wind_blhnight_2groups_dry | summer | 4 | 11 | 0.00 | 0.00 | False | — |
| hanoi_network | wind_blhnight_2groups_dry | autumn | 22 | 15 | 0.00 | 0.00 | True | 87.85 |
| us_embassy | wind_blhnight_2groups | winter | 22 | 31 | 0.00 | 0.42 | True | 141.61 |
| us_embassy | wind_blhnight_2groups | spring | 21 | 21 | 0.33 | 0.29 | True | 52.23 |
| us_embassy | wind_blhnight_2groups | summer | 27 | 42 | 0.74 | 0.76 | True | 59.86 |
| us_embassy | wind_blhnight_2groups | autumn | 30 | 29 | 0.23 | 0.52 | True | 138.53 |
| us_embassy | wind_blhnight_2groups_dry | winter | 22 | 18 | 0.00 | 0.00 | True | 122.89 |
| us_embassy | wind_blhnight_2groups_dry | spring | 14 | 15 | 0.00 | 0.00 | True | 58.32 |
| us_embassy | wind_blhnight_2groups_dry | summer | 7 | 10 | 0.00 | 0.00 | False | — |
| us_embassy | wind_blhnight_2groups_dry | autumn | 23 | 14 | 0.00 | 0.00 | True | 83.61 |

## 4. Tỷ lệ ngày vượt 50 µg/m³ theo gió × lớp biên ban đêm

| source | season | wind_m2 | blhn_m2 | days | share_above_50 | ci_low_50 | ci_high_50 | ratio_50 | share_above_75 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| hanoi_network | winter | 1 | 1 | 36 | 80.56 | 54.84 | 100.00 | 2.00 | 47.22 |
| hanoi_network | winter | 1 | 2 | 7 | — | — | — | — | — |
| hanoi_network | winter | 2 | 1 | 9 | — | — | — | — | — |
| hanoi_network | winter | 2 | 2 | 35 | 5.71 | 0.00 | 14.29 | 0.14 | 2.86 |
| hanoi_network | spring | 1 | 1 | 13 | 15.38 | 0.00 | 33.33 | 1.77 | 0.00 |
| hanoi_network | spring | 1 | 2 | 4 | — | — | — | — | — |
| hanoi_network | spring | 2 | 1 | 9 | — | — | — | — | — |
| hanoi_network | spring | 2 | 2 | 20 | 5.00 | 0.00 | 14.29 | 0.58 | 0.00 |
| hanoi_network | summer | 1 | 1 | 33 | 0.00 | 0.00 | 0.00 | — | 0.00 |
| hanoi_network | summer | 1 | 2 | 15 | 0.00 | 0.00 | 0.00 | — | 0.00 |
| hanoi_network | summer | 2 | 1 | 13 | 0.00 | 0.00 | 0.00 | — | 0.00 |
| hanoi_network | summer | 2 | 2 | 41 | 0.00 | 0.00 | 0.00 | — | 0.00 |
| hanoi_network | autumn | 1 | 1 | 30 | 30.00 | 11.11 | 52.18 | 2.35 | 0.00 |
| hanoi_network | autumn | 1 | 2 | 10 | 10.00 | 0.00 | 27.27 | 0.78 | 0.00 |
| hanoi_network | autumn | 2 | 1 | 11 | 9.09 | 0.00 | 25.00 | 0.71 | 0.00 |
| hanoi_network | autumn | 2 | 2 | 35 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| us_embassy | winter | 1 | 1 | 22 | 95.45 | 84.00 | 100.00 | 1.91 | 77.27 |
| us_embassy | winter | 1 | 2 | 6 | — | — | — | — | — |
| us_embassy | winter | 2 | 1 | 7 | — | — | — | — | — |
| us_embassy | winter | 2 | 2 | 31 | 22.58 | 7.14 | 36.84 | 0.45 | 3.23 |
| us_embassy | spring | 1 | 1 | 21 | 71.43 | 36.83 | 96.00 | 1.89 | 23.81 |
| us_embassy | spring | 1 | 2 | 9 | — | — | — | — | — |
| us_embassy | spring | 2 | 1 | 10 | 40.00 | 0.00 | 70.00 | 1.06 | 10.00 |
| us_embassy | spring | 2 | 2 | 21 | 14.29 | 0.00 | 33.37 | 0.38 | 0.00 |
| us_embassy | summer | 1 | 1 | 27 | 11.11 | 0.00 | 25.00 | 3.56 | 3.70 |
| us_embassy | summer | 1 | 2 | 14 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| us_embassy | summer | 2 | 1 | 13 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| us_embassy | summer | 2 | 2 | 42 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| us_embassy | autumn | 1 | 1 | 30 | 80.00 | 59.38 | 96.00 | 1.52 | 50.00 |
| us_embassy | autumn | 1 | 2 | 9 | — | — | — | — | — |
| us_embassy | autumn | 2 | 1 | 10 | 90.00 | 66.67 | 100.00 | 1.71 | 20.00 |
| us_embassy | autumn | 2 | 2 | 29 | 13.79 | 0.00 | 38.47 | 0.26 | 3.45 |

Kiểm trên các năm khác của Đại sứ quán (thứ tự các ô, ρ ≥ 0,7 là ổn định):

| source | cells | rho | mean_difference_pct_points | reading |
| --- | --- | --- | --- | --- |
| us_embassy | 12 | 0.94 | -5.24 | cell order holds across years |

## 5. Bảng cho khuyến nghị (mạng Hà Nội)

Mỗi mùa: ô có tỷ lệ ngày vượt 50 µg/m³ cao nhất và thấp nhất; kèm tỷ lệ của cùng ô ở các năm khác của Đại sứ quán.

| season | cell | wind | night_blh | days | share_above_50 | ci_low_50 | ci_high_50 | other_years_days | other_years_share_above_50 | limit |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| winter | highest | yếu | thấp | 36 | 80.56 | 54.84 | 100.00 | 214 | 88.32 | thời tiết đã đo của chính ngày đó, không phải dự báo |
| winter | lowest | mạnh | cao | 35 | 5.71 | 0.00 | 14.29 | 206 | 20.87 | thời tiết đã đo của chính ngày đó, không phải dự báo |
| spring | highest | yếu | thấp | 13 | 15.38 | 0.00 | 33.33 | 112 | 60.71 | thời tiết đã đo của chính ngày đó, không phải dự báo |
| spring | lowest | mạnh | cao | 20 | 5.00 | 0.00 | 14.29 | 108 | 5.56 | thời tiết đã đo của chính ngày đó, không phải dự báo |
| summer | all cells equal | yếu | thấp | 33 | 0.00 | 0.00 | 0.00 | 176 | 9.66 | thời tiết đã đo của chính ngày đó, không phải dự báo |
| autumn | highest | yếu | thấp | 30 | 30.00 | 11.11 | 52.18 | 153 | 61.44 | thời tiết đã đo của chính ngày đó, không phải dự báo |
| autumn | lowest | mạnh | cao | 35 | 0.00 | 0.00 | 0.00 | 257 | 17.90 | thời tiết đã đo của chính ngày đó, không phải dự báo |

## 6. Giới hạn khi đọc

- Mọi nhóm dùng **thời tiết đã đo** của chính ngày đó. Cảnh báo trước phải dùng dự báo thời tiết.
- Lớp biên là số của **mô hình tái phân tích ERA5** ở một ô, không phải đo bằng thiết bị.
- Hệ số là quan hệ **gắn với**, không phải nhân quả. Cơ chế phù hợp với kết quả: đêm quang mây, lặng gió thì nghịch nhiệt bức xạ giữ bụi sát mặt đất; ngày nắng thì lớp biên buổi trưa cao, nên lớp biên ban ngày không đại diện cho sự tích tụ ban đêm.
