# Báo cáo chất lượng dữ liệu (Data Quality Report)

> File này được **sinh tự động** bởi `src/aqp/transform/qc.py`; đừng sửa tay. Chạy lại: `aqp transform build-hourly && aqp transform qc && python -m pytest`

Phạm vi: Hà Nội, 01/11/2022 → 31/10/2026 (giờ địa phương), dữ liệu OpenAQ theo giờ. Nguyên tắc: **không xóa** dữ liệu gốc; mỗi dòng có `qc_level` (ok / suspect / invalid) và `qc_reasons`. Phân tích chính dùng `qc_level != invalid`; sensitivity analysis bỏ thêm `suspect`.

## 1. Số bản ghi qua từng bước (stage 1: raw → hourly)

| step | records_before | records_after | removed | note |
|---|---|---|---|---|
| B2_hanoi | 2,187,684 | 2,079,055 | 108,629 | outside Hanoi bbox: ['7440 US Diplomatic Post: Ho Chi Minh City-7440', '3276359 One Verandah Ciel 13th floor-3246311', '6068138 Care Centre-6038073'] |
| B3_duplicates | 2,079,055 | 2,079,055 | 0 | same station, sensor, parameter, timestamp |
| B6_same_period | 2,079,055 | 2,079,054 | 1 | one period reported twice where the time convention changes |
| B1_window | 2,079,054 | 2,026,062 | 52,992 | 2022-11-01 -> 2026-11-01 local, end exclusive |
| B4_sentinels | 2,026,062 | 2,023,930 | 2,132 | value <= -50 (-999/-9999) = no data, excluded before averaging |
| B5_hourly | 2,023,930 | 678,461 | 1,345,469 | valid records -> station x parameter x UTC hour |


## 2. Quy tắc QC

| rule | level | applies_to | logic | justification |
|---|---|---|---|---|
| Q1_negative | invalid | all | value < 0 | Nồng độ âm là vô lý về vật lý (thường là nhiễu thiết bị quanh 0) |
| Q2_range | invalid | pm25, pm10, no2, co | PM2.5 > 1000, PM10 > 2000, NO₂ > 500 hoặc CO > 40000 µg/m³ | PM: gấp đôi giá trị giờ lớn nhất trạm Đại sứ quán ghi được trong khung (468 µg/m³); mọi giá trị vượt đều từ trạm 2161306. Khí: ngưỡng chọn theo phân phối đo được (NO₂ phân vị 99,9 % khoảng 214; CO trên 30.000 chỉ có ở trạm 2161306), cao hơn giới hạn 1 giờ của QCVN 05:2023 (200 và 30.000) để không cắt đợt ô nhiễm thật |
| Q3_incomplete_hour | invalid | trạm 5 phút/lần | n_raw < 75% số bản ghi kỳ vọng trong giờ | Quy ước EPA: trung bình giờ cần ≥ 45/60 phút dữ liệu |
| Q4_stuck | invalid | pm25, pm10, no2, co | cùng một giá trị ≥ 4 giờ liên tiếp (≥ 8 giờ nếu trạm báo số nguyên; CO: ≥ 8 giờ) | PM: ở trạm báo số lẻ, chuỗi ≥ 4 giờ không xuất hiện ở trạm nào trừ 2161306; trạm Đại sứ quán báo số nguyên nên chuỗi 3–6 giờ là bình thường (dài nhất 6). NO₂: ngoài chuỗi số 0 ở trạm 2161292 và 2161306, chỉ có 9 giờ nằm trong chuỗi ≥ 4 giờ. CO: trạm 2161292 và 2161306 có một phần số liệu theo bước 0,1 ppm = 116,4 µg/m³ nên lặp vài giờ là có thể; lấy ngưỡng 8 giờ |
| Q5_month_inconsistent | invalid | pm25, pm10 | tháng của trạm so với trung vị các trạm tham chiếu: r < 0.3 hoặc tỷ lệ lệch > 2.5× mức thường lệ của chính trạm | Bằng chứng mạnh của lỗi thiết bị; ngưỡng phải bắt được 2 lỗi đã biết (2161292 tháng 2–3/2024, trạm 2161306) |
| Q6_month_doubtful | suspect | pm25, pm10 | r < 0.5 hoặc tỷ lệ lệch > 1.5×; hoặc cả trạm không qua sàng lọc (r toàn kỳ < 0.5) | Bằng chứng yếu: tỷ lệ còn đổi theo mùa và theo thành phần nhóm trạm tham chiếu, nên chỉ đánh dấu, giữ trong phân tích chính |
| Q7_spike | suspect | pm25, pm10 | > 3× trung vị trượt 7 giờ và cao hơn 50 µg/m³, các trạm khác không cùng tăng | Đỉnh một trạm, một giờ thường là lỗi hoặc nguồn rất cục bộ; đỉnh toàn thành phố (ví dụ pháo hoa giao thừa) không bị gắn cờ |
| Q8_pm25_gt_pm10 | suspect | cặp pm25/pm10 | PM2.5 > 1.1 × PM10 + 5 µg/m³ | PM2.5 là một phần của PM10; chênh nhỏ coi là nhiễu đo (một nửa số ca PM2.5 > PM10 chỉ chênh ≤ 4 µg/m³). Loại khỏi phân tích bụi thô (Q5 nghiên cứu) |
| Q9_co_floor | invalid | co | CO < 50 µg/m³ | CO luôn có nồng độ nền trong không khí ngoài trời, nên 0 hoặc vài µg/m³ là mất tín hiệu hoặc sai đơn vị (trạm 2161306 báo khoảng 1,5 µg/m³ suốt 3–6/2025). Ngưỡng là phán đoán, đặt thấp hơn mức nền thường gặp; chưa trích tài liệu gốc cho mức nền |
| Q10_gas_broken_station | suspect | no2, co, o3, so2 | mọi giờ khí của trạm không qua sàng lọc PM2.5 (r toàn kỳ < 0.5) | Trạm đã hỏng ở kênh PM2.5 (2161306) cũng có CO tới 77.685 µg/m³ và 16 % giờ NO₂ bằng 0; giữ trong phân tích chính nếu qua các quy tắc khác, bỏ trong sensitivity |
| Q11_low_plateau | invalid | pm25 | ≥ 2 ngày liên tiếp có trung bình ngày ≤ 6 µg/m³ (từ 12 giờ dùng được) trong khi trung vị các ngày khác cách ±7 ngày ≥ 15 µg/m³ | Ba chuỗi ở trạm Đại sứ quán (11–13/3/2016, 4–7/4/2019, 7–9/7/2023) đo 2–5 µg/m³ giữa các ngày 12–60, có cả giờ âm; CAMS (realtime và reanalysis EAC4) cùng cho thấy không khí không sạch, tỷ lệ trạm/CAMS thấp hơn mức thường lệ 5–20 lần (data card 5.29). Chỉ xét chuỗi từ 2 ngày: ngày sạch đơn lẻ có thật (24/2/2024, 26/5/2024, 7/2/2025 được nhiều trạm cùng ghi). Ngưỡng là phán đoán, đặt theo ba ca đã biết nên phải kiểm trên trạm khác: trên mạng Hà Nội 2024–2026 quy tắc không bắt giờ nào |


## 3. Số giờ bị gắn cờ theo quy tắc và chất

Một giờ có thể vi phạm nhiều quy tắc, nên tổng theo quy tắc lớn hơn số giờ bị gắn cờ.


| rule | co | no2 | o3 | pm10 | pm25 | so2 | all |
|---|---|---|---|---|---|---|---|
| Q1_negative | 0 | 3 | 1,498 | 0 | 5 | 39 | 1,545 |
| Q2_range | 8 | 6 | 0 | 5 | 25 | 0 | 44 |
| Q3_incomplete_hour | 3,804 | 5,153 | 9,681 | 5,724 | 5,960 | 6,699 | 37,021 |
| Q4_stuck | 277 | 487 | 0 | 474 | 96 | 0 | 1,334 |
| Q5_month_inconsistent | 0 | 0 | 0 | 2,942 | 5,521 | 0 | 8,463 |
| Q6_month_doubtful | 0 | 0 | 0 | 15,275 | 14,439 | 0 | 29,714 |
| Q7_spike | 0 | 0 | 0 | 100 | 136 | 0 | 236 |
| Q8_pm25_gt_pm10 | 0 | 0 | 0 | 1,802 | 1,802 | 0 | 3,604 |
| Q9_co_floor | 4,381 | 0 | 0 | 0 | 0 | 0 | 4,381 |
| Q10_gas_broken_station | 7,698 | 2,543 | 8,944 | 0 | 0 | 5,947 | 25,132 |
| Q11_low_plateau | 0 | 0 | 0 | 0 | 70 | 0 | 70 |


**Kết quả theo mức:**


| parameter | invalid | ok | suspect |
|---|---|---|---|
| co | 8,201 | 123,212 | 4,071 |
| no2 | 5,647 | 126,482 | 2,135 |
| o3 | 11,179 | 30,655 | 8,944 |
| pm10 | 9,143 | 122,622 | 16,444 |
| pm25 | 11,578 | 142,367 | 15,456 |
| so2 | 6,738 | 27,640 | 5,947 |


## 4. Kiểm chứng quy tắc trên các lỗi đã biết

Một bộ quy tắc QC cũng là một "mô hình phát hiện lỗi", nên phải được kiểm tra trên những ca đã biết đáp án.


| Lỗi đã biết | Mức mong đợi | Quy tắc cho ra | Bằng chứng gốc |
|---|---|---|---|
| 2161292 PM2.5, 2/2024 | invalid | invalid | đối chiếu với trạm Đại sứ quán và 6 trạm lân cận (2026-11-23): tỷ lệ 0,24 |
| 2161292 PM2.5, 3/2024 | invalid | invalid | tỷ lệ 0,43 |
| 2161306 PM2.5, mọi tháng | invalid hoặc suspect, không tháng nào ok | suspect: 20, invalid: 8 | giá trị tới 4.988 µg/m³; r với các trạm khác 0,19 trên số thô, 0,47 sau khi bỏ giá trị vượt ngưỡng và chuỗi đứng yên |


Với các tháng còn lại (PM2.5, 231 tháng-trạm kiểm được): 1 invalid, 17 suspect, 213 ok.


## 5. Tháng-trạm bị gắn cờ (so với trung vị các trạm tham chiếu)

Trạm bị loại khỏi nhóm tham chiếu ở lượt 1 (r toàn kỳ < 0.5): pm25: 2161306 Minh Khai - Bắc Từ Liêm (r = 0.46), pm10: 2161295 Đầm Trấu (r = 0.36), 2161299 Hàng Đậu (r = 0.46)


| parameter | location_id | station | month | paired | k_ref | r | ratio | dev_factor | tier |
|---|---|---|---|---|---|---|---|---|---|
| pm10 | 2161292 | Chi cục Bảo vệ Môi trường | 2024-02 | 630 | 7 | 0.61 | 0.85 | 1.99 | suspect |
| pm10 | 2161292 | Chi cục Bảo vệ Môi trường | 2024-07 | 692 | 8 | 0.50 | 2.32 | 1.37 | suspect |
| pm10 | 2161292 | Chi cục Bảo vệ Môi trường | 2025-02 | 347 | 6 | 0.31 | 0.73 | 2.33 | suspect |
| pm10 | 2161292 | Chi cục Bảo vệ Môi trường | 2026-02 | 412 | 3 | 0.82 | 1.09 | 1.56 | suspect |
| pm10 | 2161292 | Chi cục Bảo vệ Môi trường | 2026-03 | 301 | 3 | 0.74 | 1.02 | 1.66 | suspect |
| pm10 | 2161292 | Chi cục Bảo vệ Môi trường | 2026-04 | 301 | 4 | 0.91 | 1.10 | 1.54 | suspect |
| pm10 | 2161292 | Chi cục Bảo vệ Môi trường | 2026-05 | 283 | 3 | 0.81 | 1.04 | 1.63 | suspect |
| pm10 | 2161294 | Cung thiếu nhi | 2024-02 | 271 | 21 | 0.80 | 2.48 | 2.74 | invalid |
| pm10 | 2161295 | Đầm Trấu | 2024-01 | 12 | 24 | 0.37 | 0.91 |  | suspect |
| pm10 | 2161299 | Hàng Đậu | 2024-01 | 19 | 22 | 0.67 | 2.65 | 1.01 | suspect |
| pm10 | 2161299 | Hàng Đậu | 2024-02 | 268 | 22 | 0.70 | 2.75 | 1.02 | suspect |
| pm10 | 2161299 | Hàng Đậu | 2024-03 | 387 | 19 | 0.71 | 2.68 | 1.00 | suspect |
| pm10 | 2161299 | Hàng Đậu | 2024-04 | 351 | 13 | 0.63 | 2.54 | 1.06 | suspect |
| pm10 | 2161299 | Hàng Đậu | 2024-05 | 440 | 13 | 0.66 | 2.84 | 1.06 | suspect |
| pm10 | 2161299 | Hàng Đậu | 2024-06 | 371 | 12 | 0.61 | 3.74 | 1.39 | suspect |
| pm10 | 2161299 | Hàng Đậu | 2024-07 | 11 | 8 | 0.59 | 5.34 | 1.99 | suspect |
| pm10 | 2161299 | Hàng Đậu | 2024-09 | 63 | 9 | 0.61 | 0.95 | 2.83 | suspect |
| pm10 | 2161299 | Hàng Đậu | 2024-10 | 731 | 15 | 0.88 | 0.98 | 2.75 | invalid |
| pm10 | 2161299 | Hàng Đậu | 2024-11 | 588 | 16 | 0.85 | 0.92 | 2.92 | invalid |
| pm10 | 2161305 | Liên Quan | 2024-08 | 479 | 8 | 0.81 | 0.51 | 1.58 | suspect |
| pm10 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-03 | 365 | 18 | 0.83 | 0.87 | 1.97 | suspect |
| pm10 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-05 | 529 | 12 | 0.32 | 2.64 | 1.55 | suspect |
| pm10 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-06 | 292 | 11 | 0.25 | 2.44 | 1.43 | invalid |
| pm10 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-07 | 426 | 8 | 0.07 | 2.82 | 1.65 | invalid |
| pm10 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-08 | 305 | 8 | 0.37 | 3.11 | 1.81 | suspect |
| pm10 | 2161306 | Minh Khai - Bắc Từ Liêm | 2025-04 | 619 | 3 | 0.68 | 2.93 | 1.71 | suspect |
| pm10 | 2161306 | Minh Khai - Bắc Từ Liêm | 2025-05 | 641 | 3 | 0.58 | 3.12 | 1.83 | suspect |
| pm10 | 2161306 | Minh Khai - Bắc Từ Liêm | 2025-06 | 220 | 3 | 0.38 | 3.66 | 2.14 | suspect |
| pm10 | 2161306 | Minh Khai - Bắc Từ Liêm | 2026-04 | 289 | 4 | 0.80 | 1.14 | 1.50 | suspect |
| pm10 | 2161310 | Quảng Phú Cầu | 2024-07 | 688 | 8 | 0.54 | 0.49 | 1.54 | suspect |
| pm10 | 2161310 | Quảng Phú Cầu | 2024-08 | 489 | 8 | 0.69 | 0.46 | 1.64 | suspect |
| pm10 | 2161311 | Sài Sơn | 2024-06 | 674 | 10 | 0.47 | 0.89 | 1.13 | suspect |
| pm10 | 2161317 | Thanh Xuân - Sóc Sơn | 2024-04 | 494 | 12 | 0.62 | 1.37 | 2.03 | suspect |
| pm10 | 2161317 | Thanh Xuân - Sóc Sơn | 2024-05 | 602 | 12 | 0.61 | 1.30 | 2.16 | suspect |
| pm10 | 2161320 | Vân Hà | 2024-07 | 691 | 8 | 0.40 | 0.90 | 1.10 | suspect |
| pm10 | 2161323 | Xuân Mai | 2024-05 | 601 | 12 | 0.49 | 0.82 | 2.56 | invalid |
| pm10 | 2161323 | Xuân Mai | 2024-06 | 501 | 11 | 0.41 | 2.12 | 1.01 | suspect |
| pm10 | 2161323 | Xuân Mai | 2024-07 | 624 | 8 | 0.34 | 1.97 | 1.07 | suspect |
| pm10 | 2161323 | Xuân Mai | 2024-11 | 683 | 15 | 0.49 | 2.44 | 1.16 | suspect |
| pm10 | 4946811 | 556 Nguyễn Văn Cừ | 2026-05 | 283 | 3 | 0.44 | 0.89 | 1.08 | suspect |
| pm25 | 2161292 | Chi cục Bảo vệ Môi trường | 2024-02 | 638 | 6 | 0.45 | 0.29 | 3.80 | invalid |
| pm25 | 2161292 | Chi cục Bảo vệ Môi trường | 2024-03 | 571 | 16 | 0.11 | 0.56 | 1.96 | invalid |
| pm25 | 2161292 | Chi cục Bảo vệ Môi trường | 2024-06 | 678 | 11 | 0.76 | 1.67 | 1.54 | suspect |
| pm25 | 2161292 | Chi cục Bảo vệ Môi trường | 2024-07 | 690 | 7 | 0.51 | 2.11 | 1.94 | suspect |
| pm25 | 2161292 | Chi cục Bảo vệ Môi trường | 2024-08 | 442 | 7 | 0.86 | 2.03 | 1.87 | suspect |
| pm25 | 2161292 | Chi cục Bảo vệ Môi trường | 2024-09 | 579 | 6 | 0.83 | 2.01 | 1.85 | suspect |
| pm25 | 2161292 | Chi cục Bảo vệ Môi trường | 2024-10 | 731 | 16 | 0.77 | 1.89 | 1.74 | suspect |
| pm25 | 2161292 | Chi cục Bảo vệ Môi trường | 2025-06 | 225 | 3 | 0.30 | 1.44 | 1.32 | suspect |
| pm25 | 2161292 | Chi cục Bảo vệ Môi trường | 2025-09 | 324 | 3 | 0.30 | 0.87 | 1.24 | suspect |
| pm25 | 2161294 | Cung thiếu nhi | 2024-02 | 271 | 21 | 0.84 | 1.88 | 2.19 | suspect |
| pm25 | 2161299 | Hàng Đậu | 2024-10 | 731 | 16 | 0.91 | 0.92 | 2.07 | suspect |
| pm25 | 2161299 | Hàng Đậu | 2024-11 | 588 | 16 | 0.89 | 0.92 | 2.08 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-01 | 46 | 5 | 0.13 | 0.11 | 14.00 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-02 | 634 | 7 | 0.11 | 0.27 | 5.89 | invalid |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-03 | 449 | 18 | 0.02 | 0.36 | 4.46 | invalid |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-04 | 166 | 13 | 0.24 | 1.42 | 1.12 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-05 | 534 | 13 | 0.26 | 0.84 | 1.90 | invalid |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-06 | 274 | 12 | 0.10 | 0.89 | 1.81 | invalid |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-07 | 341 | 9 | -0.09 | 1.40 | 1.15 | invalid |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-08 | 305 | 8 | 0.12 | 2.04 | 1.27 | invalid |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-09 | 186 | 7 | 0.57 | 2.08 | 1.30 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-10 | 327 | 17 | 0.31 | 2.10 | 1.31 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-11 | 451 | 17 | 0.32 | 2.04 | 1.27 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-12 | 601 | 12 | 0.52 | 1.45 | 1.11 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2025-01 | 257 | 12 | 0.67 | 1.84 | 1.15 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2025-02 | 255 | 6 | 0.94 | 1.65 | 1.03 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2025-03 | 85 | 4 | 0.64 | 1.59 | 1.01 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2025-04 | 613 | 4 | 0.02 | 0.65 | 2.48 | invalid |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2025-05 | 426 | 4 | -0.13 | 1.21 | 1.32 | invalid |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2025-08 | 89 | 3 | -0.13 | 1.58 | 1.02 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2026-01 | 2 | 4 | -1.00 | 0.11 | 14.14 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2026-02 | 205 | 4 | 0.81 | 1.56 | 1.03 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2026-03 | 112 | 4 | -0.16 | 1.66 | 1.03 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2026-04 | 127 | 4 | 0.58 | 1.32 | 1.22 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2026-05 | 182 | 4 | 0.35 | 0.52 | 3.05 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2026-06 | 161 | 3 | 0.62 | 1.47 | 1.09 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2026-07 | 132 | 3 | 0.62 | 1.44 | 1.11 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2026-08 | 69 | 3 | 0.29 | 1.42 | 1.13 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2026-09 | 106 | 3 | 0.69 | 1.34 | 1.20 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2026-10 | 60 | 3 | 0.66 | 1.07 | 1.49 | suspect |
| pm25 | 2161317 | Thanh Xuân - Sóc Sơn | 2024-04 | 494 | 13 | 0.72 | 1.31 | 1.52 | suspect |
| pm25 | 2161317 | Thanh Xuân - Sóc Sơn | 2024-05 | 602 | 12 | 0.74 | 1.23 | 1.61 | suspect |
| pm25 | 2161320 | Vân Hà | 2024-07 | 691 | 7 | 0.46 | 1.11 | 1.07 | suspect |
| pm25 | 2161323 | Xuân Mai | 2024-05 | 601 | 12 | 0.63 | 0.78 | 1.69 | suspect |
| pm25 | 2161323 | Xuân Mai | 2024-06 | 502 | 11 | 0.47 | 1.39 | 1.05 | suspect |
| pm25 | 2161323 | Xuân Mai | 2024-07 | 624 | 7 | 0.44 | 1.38 | 1.04 | suspect |
| pm25 | 4946811 | 556 Nguyễn Văn Cừ | 2025-07 | 266 | 3 | 0.43 | 1.46 | 1.25 | suspect |
| pm25 | 4946811 | 556 Nguyễn Văn Cừ | 2026-05 | 254 | 3 | 0.27 | 1.12 | 1.04 | invalid |


## 6. Ảnh hưởng của QC lên PM2.5

Ngày hợp lệ = ngày có ≥ 18/24 giờ. TB = trung bình mọi giờ, µg/m³.


| source | giờ | invalid | suspect | ngày-trạm hợp lệ (trước QC) | (phân tích chính) | (sensitivity) | TB trước QC | TB phân tích chính |
|---|---|---|---|---|---|---|---|---|
| hanoi_network | 152,828 | 11,505 | 15,442 | 5,812 | 5,221 | 4,689 | 36.30 | 36.24 |
| us_embassy | 16,573 | 73 | 14 | 689 | 686 | 686 | 46.07 | 46.26 |


## 7. Vấn đề còn mở

- **Lệch giờ giữa các trạm:** các trạm dưới đây tương quan với nhóm tham chiếu cao hơn khi dịch thời gian. Bảng dưới chỉ là **cờ**, không phải bằng chứng trạm sai giờ: phép đo phụ thuộc nhóm tham chiếu (ít trạm thì một trạm lệch làm trạm khác trông như lệch ngược). Kết luận cho từng trạm: data card 5.19, 5.20. Không dịch dữ liệu; phân tích theo giờ trong ngày chạy thêm sensitivity bỏ các trạm lệch trong thời gian dài.

| location_id | station | best_lag_h | r_lag0 | r_best |
|---|---|---|---|---|
| 2161292 | Chi cục Bảo vệ Môi trường | 2 | 0.67 | 0.71 |
| 2161307 | Mỹ Đình | -1 | 0.84 | 0.86 |
| 4946811 | 556 Nguyễn Văn Cừ | -2 | 0.65 | 0.68 |


- **Nhãn giờ:** `utc` là đầu giờ đo. Quy ước mốc trong kho OpenAQ được đổi ở bước 1 (quy tắc B6, bảng ngoại lệ `openaq_time_convention.csv`) và được kiểm từng bản ghi bằng `aqp profile timestamps` (`reports/timestamp_check.csv`).

- **Trạm Đại sứ quán 11/2022–12/2023 không kiểm chéo được:** chưa có mạng trạm Hà Nội, nên chỉ áp dụng được Q1–Q4 và Q7 (đỉnh nhọn không xác nhận được nên chỉ ở mức suspect).

- **Nhóm tham chiếu thay đổi theo thời gian:** từ giữa 2025 chỉ còn 3–4 trạm; tỷ lệ so với trung vị tham chiếu vì vậy không hoàn toàn so được giữa các giai đoạn. Đây là lý do Q6 chỉ ở mức suspect.

- **NO₂ và CO:** áp Q1–Q4, Q9 (CO) và Q10. **Không** áp phép so theo tháng với trạm khác (Q5, Q6): khí cục bộ hơn bụi, mức nền mỗi trạm khác nhau, và khi thử với CO phép so không xác định được tháng nào sai (trạm 2161310: tỷ lệ so với mạng thường là khoảng 7 lần, nên các tháng khớp mạng lại bị coi là lệch). Vẫn còn các đợt dịch mức nền theo tháng (ví dụ CO trạm 2161305 tháng 2–4/2024 cao gấp 2,7–5 lần mức thường của trạm so với mạng), nên phân tích tương quan phải tính **trong từng trạm-tháng**.

- **O₃, SO₂:** mới có Q1, Q3, Q10; không dùng trong các câu hỏi chính. O₃ có nhiều giờ âm nhẹ (nhiễu quanh 0 về đêm).

- **Q3 loại khoảng 20% số giờ của 3 trạm 5 phút/lần** (chỉ 13.314/29.759 giờ PM2.5 đủ 12 bản ghi). Theo đúng quy ước EPA; nếu cần thêm dữ liệu giai đoạn 2025–2026 thì chạy sensitivity với ngưỡng 50%.
