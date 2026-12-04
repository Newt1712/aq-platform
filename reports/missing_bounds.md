# MB: tỷ lệ vượt ngưỡng của Q6 khi tính đến ngày thiếu

> File **sinh tự động** bởi `src/aqp/analysis/missing_bounds.py`; đừng sửa tay. Cách tính chốt trong `docs/problem.md` mục 2.1 ("MB") trước khi tính. Sensitivity **làm sau** mọi kết quả: không đổi phán quyết của Q6, không vào `all_tests`.

Giai đoạn chính, 366 ngày lịch. Tỷ lệ tính bằng %.
- `share_q6`: cách của Q6, tính trên ngày có giá trị.
- `calendar_weighted`: mỗi tháng trọng số bằng số ngày lịch.
- `weather_adjusted`: trong mỗi mùa, mỗi ô gió × lớp biên trọng số bằng số ngày lịch của ô; giả định ngày thiếu giống ngày có cùng mùa, cùng ô.
- `lower_bound`, `upper_bound`: mọi ngày thiếu coi là không vượt, hoặc đều vượt.

Cách đọc (chốt trước): cận dưới cả năm ở AQG ≥ 50 % → "majority above AQG does not depend on the missing days".

## 1. Ước lượng và cận

| source | level | scope | valid_days | missing_days | share_q6 | calendar_weighted | weather_adjusted | lower_bound | upper_bound | reading |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| hanoi_network | 15.0 | year | 321 | 45 | 77.9 | 77.7 | 78.2 | 68.3 | 80.6 | majority above AQG does not depend on the missing days |
| hanoi_network | 15.0 | winter | 87 | 4 | 96.6 | 96.5 | 96.6 | 92.3 | 96.7 |  |
| hanoi_network | 15.0 | spring | 46 | 15 | 100.0 | 100.0 | 100.0 | 75.4 | 100.0 |  |
| hanoi_network | 15.0 | summer | 102 | 21 | 49.0 | 50.4 | 50.7 | 40.7 | 57.7 |  |
| hanoi_network | 15.0 | autumn | 86 | 5 | 81.4 | 80.8 | 82.2 | 76.9 | 82.4 |  |
| hanoi_network | 50.0 | year | 321 | 45 | 15.6 | 14.6 | 14.6 | 13.7 | 26.0 |  |
| hanoi_network | 50.0 | winter | 87 | 4 | 40.2 | 40.0 | 39.5 | 38.5 | 42.9 |  |
| hanoi_network | 50.0 | spring | 46 | 15 | 8.7 | 8.8 | 8.5 | 6.6 | 31.1 |  |
| hanoi_network | 50.0 | summer | 102 | 21 | 0.0 | 0.0 | 0.0 | 0.0 | 17.1 |  |
| hanoi_network | 50.0 | autumn | 86 | 5 | 12.8 | 12.8 | 13.5 | 12.1 | 17.6 |  |
| us_embassy | 15.0 | year | 301 | 65 | 99.3 | 99.3 | 99.2 | 81.7 | 99.5 | majority above AQG does not depend on the missing days |
| us_embassy | 15.0 | winter | 66 | 25 | 100.0 | 100.0 | 100.0 | 72.5 | 100.0 |  |
| us_embassy | 15.0 | spring | 61 | 0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 |  |
| us_embassy | 15.0 | summer | 96 | 27 | 99.0 | 99.2 | 98.7 | 77.2 | 99.2 |  |
| us_embassy | 15.0 | autumn | 78 | 13 | 98.7 | 98.4 | 98.7 | 84.6 | 98.9 |  |
| us_embassy | 50.0 | year | 301 | 65 | 33.2 | 33.0 | 33.7 | 27.3 | 45.1 |  |
| us_embassy | 50.0 | winter | 66 | 25 | 50.0 | 55.1 | 53.7 | 36.3 | 63.7 |  |
| us_embassy | 50.0 | spring | 61 | 0 | 37.7 | 37.7 | 37.7 | 37.7 | 37.7 |  |
| us_embassy | 50.0 | summer | 96 | 27 | 3.1 | 2.5 | 3.7 | 2.4 | 24.4 |  |
| us_embassy | 50.0 | autumn | 78 | 13 | 52.6 | 49.0 | 51.7 | 45.1 | 59.3 |  |

## 2. CI 95 % và chênh lệch so với Q6 (điểm %)

| source | level | scope | calendar_weighted_ci_low | calendar_weighted_ci_high | weather_adjusted_ci_low | weather_adjusted_ci_high | calendar_weighted_minus_q6 | weather_adjusted_minus_q6 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| hanoi_network | 15.0 | year | 72.6 | 82.0 | 72.4 | 84.1 | -0.2 | 0.3 |
| hanoi_network | 15.0 | winter | 91.9 | 100.0 | 92.8 | 100.0 | -0.0 | 0.0 |
| hanoi_network | 15.0 | spring | 100.0 | 100.0 | 100.0 | 100.0 | 0.0 | 0.0 |
| hanoi_network | 15.0 | summer | 36.5 | 61.0 | 35.4 | 66.5 | 1.4 | 1.7 |
| hanoi_network | 15.0 | autumn | 71.7 | 90.3 | 72.1 | 93.4 | -0.6 | 0.8 |
| hanoi_network | 50.0 | year | 9.4 | 19.6 | 10.4 | 19.0 | -1.0 | -1.0 |
| hanoi_network | 50.0 | winter | 21.1 | 56.3 | 26.9 | 51.2 | -0.3 | -0.7 |
| hanoi_network | 50.0 | spring | 0.0 | 19.8 | 0.0 | 22.3 | 0.1 | -0.2 |
| hanoi_network | 50.0 | summer | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| hanoi_network | 50.0 | autumn | 5.2 | 23.3 | 5.0 | 24.0 | -0.0 | 0.7 |
| us_embassy | 15.0 | year | 98.0 | 100.0 | 98.0 | 100.0 | -0.0 | -0.1 |
| us_embassy | 15.0 | winter | 100.0 | 100.0 | 100.0 | 100.0 | 0.0 | 0.0 |
| us_embassy | 15.0 | spring | 100.0 | 100.0 | 100.0 | 100.0 | 0.0 | 0.0 |
| us_embassy | 15.0 | summer | 96.8 | 100.0 | 95.5 | 100.0 | 0.2 | -0.3 |
| us_embassy | 15.0 | autumn | 93.4 | 100.0 | 95.8 | 100.0 | -0.4 | -0.1 |
| us_embassy | 50.0 | year | 26.8 | 39.3 | 28.1 | 39.4 | -0.2 | 0.5 |
| us_embassy | 50.0 | winter | 39.9 | 64.6 | 44.4 | 61.5 | 5.1 | 3.7 |
| us_embassy | 50.0 | spring | 18.3 | 60.9 | 21.3 | 57.5 | 0.0 | 0.0 |
| us_embassy | 50.0 | summer | 0.0 | 6.4 | 0.0 | 7.7 | -0.6 | 0.6 |
| us_embassy | 50.0 | autumn | 34.0 | 65.3 | 35.5 | 69.1 | -3.5 | -0.8 |

## 3. Tháng có dưới 5 ngày có giá trị (lấy tỷ lệ của mùa)

Không có.

## 4. Giới hạn khi đọc

- `weather_adjusted` giả định dữ liệu khuyết là **ngẫu nhiên khi đã biết mùa và ô thời tiết** (MAR). Nếu ngày thiếu bẩn hơn ngày có trong cùng ô thời tiết (MNAR), số này vẫn thấp hơn thực tế; chỉ cận ở mục 1 không cần giả định.
- Ô thời tiết chỉ có 2 mức gió × 2 mức lớp biên.
