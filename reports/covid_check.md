# CV: ngày Covid-19 ở trạm Đại sứ quán (Q4M, deweathering)

> File **sinh tự động** bởi `src/aqp/analysis/covid_check.py`; đừng sửa tay. Cách tính chốt trong `docs/problem.md` mục 2.1 ("CV") trước khi tính. Kiểm tra **làm sau** mọi kết quả: không đổi phán quyết nào của Q4M hay DW, không vào `all_tests`. Giai đoạn chính (2/2024 – 1/2025) không có ngày Covid, nên Q1–Q6 không bị ảnh hưởng.

## 1. Lịch (`data/external/covid_periods.csv`, nguồn ở file)

| period | kind | date_start | date_end | verified |
| --- | --- | --- | --- | --- |
| school_closure_2020 | school_closure | 2020-02-03 | 2020-05-03 | secondary |
| lockdown_2020 | lockdown | 2020-04-01 | 2020-04-22 | secondary |
| lockdown_2021 | lockdown | 2021-07-24 | 2021-09-20 | secondary |

## 2. CV1: Q4M khi ngày Covid là ngày đặc biệt

Chọn lại năm theo quy tắc T3. `chosen` = năm đạt (≥ 6/8 ngày Tết hợp lệ, ≥ 14 ngày đối chứng mỗi phía).

| year | tet_days | before | after | chosen |
| --- | --- | --- | --- | --- |
| 2016 | 5 | 0 | 28 | False |
| 2017 | 8 | 32 | 41 | True |
| 2018 | 6 | 19 | 11 | False |
| 2019 | 8 | 33 | 41 | True |
| 2020 | 8 | 33 | 4 | False |
| 2021 | 0 | 20 | 0 | False |
| 2022 | 4 | 31 | 9 | False |
| 2023 | 7 | 34 | 7 | False |
| 2024 | 8 | 28 | 42 | True |
| 2025 | 8 | 14 | 42 | True |

| variant | years | effect | ci_low | ci_high | raw_effect | verdict_rule | note |
| --- | --- | --- | --- | --- | --- | --- | --- |
| covid_days_special | 2017 2019 2024 2025 | 4.485 | -18.836 | 27.438 | -3.459 | not supported |  |

Đối chiếu (đã đăng ký, `reports/q4m/tests.csv`):

| variant | years | effect | ci_low | ci_high | raw_effect | verdict |
| --- | --- | --- | --- | --- | --- | --- |
| main | 2017 2019 2020 2024 2025 | 4.432 | -16.566 | 25.164 | -6.561 | not supported |
| b_without_2020 | 2017 2019 2024 2025 | 4.485 | -18.836 | 27.438 | -3.459 | not supported |

Từng năm:

| year | matched | placebos | effect | raw_effect |
| --- | --- | --- | --- | --- |
| 2017 | 7 | 162 | -5.808 | 22.106 |
| 2019 | 7 | 147 | -3.281 | -4.413 |
| 2024 | 7 | 120 | 6.894 | -8.607 |
| 2025 | 7 | 125 | 22.385 | -18.567 |

## 3. CV2: deweathering khi ngày Covid không được học và không được chấm

| model | r2_cv | ci_low | ci_high | days |
| --- | --- | --- | --- | --- |
| M1 | 0.395 | 0.334 | 0.446 | 2059 |
| M2 | 0.542 | 0.491 | 0.586 | 2059 |
| ridge | 0.496 | 0.443 | 0.541 | 2059 |

| test | estimate | ci_low | ci_high | verdict |
| --- | --- | --- | --- | --- |
| D1_weather_beats_month_means | 0.395 | 0.334 | 0.446 | supported |
| D2_accumulation_and_inversion_help | 0.147 | 0.117 | 0.180 | supported |

Đối chiếu (đã đăng ký, `reports/deweathering/scores.csv`):

| model | r2_cv | ci_low | ci_high | days |
| --- | --- | --- | --- | --- |
| M1 | 0.383 | 0.323 | 0.438 | 2191 |
| M2 | 0.537 | 0.487 | 0.581 | 2191 |
| M2_without_accumulation | 0.461 | 0.403 | 0.509 | 2191 |
| M2_without_inversion_proxies | 0.514 | 0.461 | 0.561 | 2191 |
| ridge | 0.490 | 0.442 | 0.535 | 2191 |

Phần dư Tết (thăm dò, W7), mô hình mới:

| year | tet_days | residual_pct | reference_windows | share_of_windows_lower |
| --- | --- | --- | --- | --- |
| 2017 | 8 | -27.325 | 132 | 0.106 |
| 2019 | 8 | -14.456 | 100 | 0.280 |
| 2020 | 8 | -6.599 | 19 | 0.000 |
| 2024 | 8 | 6.608 | 114 | 0.588 |
| 2025 | 8 | -21.686 | 102 | 0.127 |
| mean | 40 | -13.481 | 10000 | 0.013 |

## 4. CV3: giãn cách làm đối chứng dương

`residual_pct` = PM2.5 thực đo so với dự đoán của M2 theo thời tiết (mô hình không học năm đó), trung bình các ngày hợp lệ của đợt. `share_of_runs_lower` = tỷ lệ đoạn ngày thường cùng độ dài, cùng năm, có phần dư thấp hơn. Cách đọc (chốt trước): < 2,5 % "drop of lockdown size seen"; 2,5–97,5 % "not distinguishable from normal runs"; > 97,5 % "unusually high".

| period | calendar_days | valid_days | residual_pct | reference_runs | share_of_runs_lower | reading |
| --- | --- | --- | --- | --- | --- | --- |
| lockdown_2020 | 22 | 21 | -4.272 | 86 | 0.314 | not distinguishable from normal runs |
| lockdown_2021 | 59 | 47 | -25.684 | 44 | 0.000 | drop of lockdown size seen |
| school_closure_2020_rest | 69 | 64 | 2.887 | 49 | 0.857 | not distinguishable from normal runs |

## 5. Giới hạn khi đọc

- **Một trạm**; Đại sứ quán không đo NO₂, nên không đo được hoạt động giảm bao nhiêu trong từng đợt.
- **Các đoạn so sánh chồng lên nhau** và phần dư tự tương quan, nên tỷ lệ ở mục 4 là mô tả, không phải p-value.
- **Đoạn so sánh nằm ở mùa khác** với đợt (ví dụ đợt 4/2020 so với các đoạn 5–12/2020); mô hình đã khử mùa và thời tiết, nhưng mức nền của phần dư có thể khác giữa các mùa.
- **Ngày tháng** lấy từ báo chí dẫn văn bản, chưa đối chiếu văn bản gốc; các đợt nghỉ học khác năm 2021 không đưa vào.
- Kỳ Tết 2020 (21–29/1) rơi đúng lúc ca nhiễm đầu tiên ở Việt Nam (23/1).
