# EX: xác suất vượt ngưỡng theo kiểu thời tiết

> File **sinh tự động** bởi `src/aqp/analysis/exceedance_weather.py`; đừng sửa tay. Cách tính chốt trong `docs/problem.md` mục 2.1 ("EX") trước khi tính. **Mô tả**, làm sau mọi kết quả; không có phán quyết, không vào `all_tests`.

Ngày của thành phố, giai đoạn chính. `wind_m2`, `blh_m2`: 1 = ≤ trung vị của mùa (gió yếu, lớp biên thấp), 2 = trên trung vị (mục 2.3). `share_above_50`: % ngày > 50 µg/m³ (QCVN 05:2023 trong giai đoạn chính, WHO IT-2); CI 95 % bằng block bootstrap 7 ngày trong mùa. `ratio_50`: tỷ lệ của ô so với cả mùa. Ô dưới 10 ngày không ghi tỷ lệ.

## 1. Mạng Hà Nội

| season | wind_m2 | blh_m2 | days | share_above_50 | ci_low_50 | ci_high_50 | ratio_50 | share_above_75 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| winter | 1 | 1 | 18 | 50.0 | 26.3 | 78.6 | 1.2 | 38.9 |
| winter | 1 | 2 | 25 | 84.0 | 60.0 | 100.0 | 2.1 | 40.0 |
| winter | 2 | 1 | 25 | 4.0 | 0.0 | 13.6 | 0.1 | 4.0 |
| winter | 2 | 2 | 19 | 21.1 | 5.3 | 41.7 | 0.5 | 5.3 |
| spring | 1 | 1 | 14 | 14.3 | 0.0 | 32.0 | 1.6 | 0.0 |
| spring | 1 | 2 | 3 | — | — | — | — | — |
| spring | 2 | 1 | 10 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| spring | 2 | 2 | 19 | 10.5 | 0.0 | 28.6 | 1.2 | 0.0 |
| summer | 1 | 1 | 30 | 0.0 | 0.0 | 0.0 | — | 0.0 |
| summer | 1 | 2 | 18 | 0.0 | 0.0 | 0.0 | — | 0.0 |
| summer | 2 | 1 | 20 | 0.0 | 0.0 | 0.0 | — | 0.0 |
| summer | 2 | 2 | 34 | 0.0 | 0.0 | 0.0 | — | 0.0 |
| autumn | 1 | 1 | 24 | 25.0 | 8.1 | 47.4 | 2.0 | 0.0 |
| autumn | 1 | 2 | 16 | 25.0 | 0.0 | 52.0 | 2.0 | 0.0 |
| autumn | 2 | 1 | 17 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| autumn | 2 | 2 | 29 | 3.4 | 0.0 | 10.5 | 0.3 | 0.0 |

## 2. Đại sứ quán, giai đoạn chính

| season | wind_m2 | blh_m2 | days | share_above_50 | ci_low_50 | ci_high_50 | ratio_50 | share_above_75 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| winter | 1 | 1 | 13 | 61.5 | 33.3 | 90.0 | 1.2 | 38.5 |
| winter | 1 | 2 | 15 | 100.0 | 100.0 | 100.0 | 2.0 | 80.0 |
| winter | 2 | 1 | 20 | 20.0 | 0.0 | 36.8 | 0.4 | 0.0 |
| winter | 2 | 2 | 18 | 33.3 | 16.7 | 53.9 | 0.7 | 16.7 |
| spring | 1 | 1 | 21 | 47.6 | 18.7 | 75.0 | 1.3 | 19.0 |
| spring | 1 | 2 | 9 | — | — | — | — | — |
| spring | 2 | 1 | 10 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| spring | 2 | 2 | 21 | 33.3 | 11.8 | 71.4 | 0.9 | 4.8 |
| summer | 1 | 1 | 24 | 4.2 | 0.0 | 13.0 | 1.3 | 0.0 |
| summer | 1 | 2 | 17 | 11.8 | 0.0 | 25.0 | 3.8 | 5.9 |
| summer | 2 | 1 | 21 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| summer | 2 | 2 | 34 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| autumn | 1 | 1 | 22 | 63.6 | 36.4 | 87.5 | 1.2 | 31.8 |
| autumn | 1 | 2 | 17 | 82.4 | 57.1 | 100.0 | 1.6 | 52.9 |
| autumn | 2 | 1 | 14 | 21.4 | 0.0 | 57.1 | 0.4 | 7.1 |
| autumn | 2 | 2 | 25 | 40.0 | 16.0 | 66.7 | 0.8 | 8.0 |

## 3. Đại sứ quán, các năm khác (2016 – 1/2024, 2/2025 – 4/2025)

Ngưỡng nhóm thời tiết giữ số của giai đoạn chính.

| season | wind_m2 | blh_m2 | days | share_above_50 | share_above_75 |
| --- | --- | --- | --- | --- | --- |
| winter | 1 | 1 | 252 | 71.4 | 42.5 |
| winter | 1 | 2 | 73 | 86.3 | 57.5 |
| winter | 2 | 1 | 135 | 19.3 | 6.7 |
| winter | 2 | 2 | 105 | 38.1 | 7.6 |
| spring | 1 | 1 | 96 | 43.8 | 12.5 |
| spring | 1 | 2 | 69 | 50.7 | 17.4 |
| spring | 2 | 1 | 61 | 8.2 | 1.6 |
| spring | 2 | 2 | 73 | 13.7 | 2.7 |
| summer | 1 | 1 | 125 | 4.8 | 0.8 |
| summer | 1 | 2 | 98 | 13.3 | 3.1 |
| summer | 2 | 1 | 97 | 1.0 | 0.0 |
| summer | 2 | 2 | 269 | 3.7 | 0.0 |
| autumn | 1 | 1 | 180 | 35.0 | 13.3 |
| autumn | 1 | 2 | 67 | 67.2 | 40.3 |
| autumn | 2 | 1 | 166 | 17.5 | 5.4 |
| autumn | 2 | 2 | 155 | 37.4 | 12.3 |

Thứ tự các ô (tỷ lệ > 50) giữa giai đoạn chính và các năm khác; cách đọc (chốt trước): ρ ≥ 0.7 → "cell order holds across years"; nhỏ hơn → "not stable across years".

| source | cells | rho | mean_difference_pct_points | reading |
| --- | --- | --- | --- | --- |
| us_embassy | 15 | 0.9 | -3.9 | cell order holds across years |

## 4. Thêm mưa (bảng phụ)

`reports/exceedance_weather/cells_rain.csv`.

## 5. Giới hạn khi đọc

- Nhóm thời tiết ở đây là thời tiết **đã đo** của ngày đó. Cảnh báo trước phải dùng **dự báo** thời tiết, và sai số của dự báo không có trong bảng.
- Thời tiết lấy từ **một ô ERA5**; nhóm chỉ có 2 mức.
- Mạng Hà Nội chỉ có **một năm**; phần kiểm trên năm khác chỉ làm được ở trạm Đại sứ quán.
- Các ngày liền nhau không độc lập; CI bằng block bootstrap đã tính phần này một phần.
