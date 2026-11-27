# Báo cáo chất lượng dữ liệu (Data Quality Report)

> File này được **sinh tự động** bởi `src/aqp/transform/qc.py`; đừng sửa tay. Chạy lại: `aqp transform build-hourly && aqp transform qc && python -m pytest`

Phạm vi: Hà Nội, 01/11/2022 → 31/10/2026 (giờ địa phương), dữ liệu OpenAQ theo giờ. Nguyên tắc: **không xóa** dữ liệu gốc; mỗi dòng có `qc_level` (ok / suspect / invalid) và `qc_reasons`. Phân tích chính dùng `qc_level != invalid`; sensitivity analysis bỏ thêm `suspect`.

## 1. Số bản ghi qua từng bước (stage 1: raw → hourly)

| step | records_before | records_after | removed | note |
|---|---|---|---|---|
| B2_hanoi | 2,187,684 | 2,079,055 | 108,629 | outside Hanoi bbox: ['7440 US Diplomatic Post: Ho Chi Minh City-7440', '3276359 One Verandah Ciel 13th floor-3246311', '6068138 Care Centre-6038073'] |
| B1_window | 2,079,055 | 2,026,054 | 53,001 | 2022-11-01 -> 2026-11-01 local, end exclusive |
| B3_duplicates | 2,026,054 | 2,026,054 | 0 | same station, sensor, parameter, timestamp |
| B4_sentinels | 2,026,054 | 2,023,922 | 2,132 | value <= -50 (-999/-9999) = no data, excluded before averaging |
| B5_hourly | 2,023,922 | 678,369 | 1,345,553 | valid records -> station x parameter x UTC hour |


## 2. Quy tắc QC

| rule | level | applies_to | logic | justification |
|---|---|---|---|---|
| Q1_negative | invalid | all | value < 0 | Nồng độ âm là vô lý về vật lý (thường là nhiễu thiết bị quanh 0) |
| Q2_range | invalid | pm25, pm10 | PM2.5 > 1000 hoặc PM10 > 2000 µg/m³ | Gấp đôi giá trị giờ lớn nhất trạm Đại sứ quán ghi được trong khung (468 µg/m³); mọi giá trị vượt đều từ trạm 2161306 |
| Q3_incomplete_hour | invalid | trạm 5 phút/lần | n_raw < 75% số bản ghi kỳ vọng trong giờ | Quy ước EPA: trung bình giờ cần ≥ 45/60 phút dữ liệu |
| Q4_stuck | invalid | pm25, pm10 | cùng một giá trị ≥ 4 giờ liên tiếp (≥ 8 giờ nếu trạm báo số nguyên) | Ở trạm báo số lẻ, chuỗi ≥ 4 giờ không xuất hiện ở trạm nào trừ 2161306; trạm Đại sứ quán báo số nguyên nên chuỗi 3–6 giờ là bình thường (dài nhất 6) |
| Q5_month_inconsistent | invalid | pm25, pm10 | tháng của trạm so với trung vị các trạm tham chiếu: r < 0.3 hoặc tỷ lệ lệch > 2.5× mức thường lệ của chính trạm | Bằng chứng mạnh của lỗi thiết bị; ngưỡng phải bắt được 2 lỗi đã biết (2161292 tháng 2–3/2024, trạm 2161306) |
| Q6_month_doubtful | suspect | pm25, pm10 | r < 0.5 hoặc tỷ lệ lệch > 1.5×; hoặc cả trạm không qua sàng lọc (r toàn kỳ < 0.5) | Bằng chứng yếu: tỷ lệ còn đổi theo mùa và theo thành phần nhóm trạm tham chiếu, nên chỉ đánh dấu, giữ trong phân tích chính |
| Q7_spike | suspect | pm25, pm10 | > 3× trung vị trượt 7 giờ và cao hơn 50 µg/m³, các trạm khác không cùng tăng | Đỉnh một trạm, một giờ thường là lỗi hoặc nguồn rất cục bộ; đỉnh toàn thành phố (ví dụ pháo hoa giao thừa) không bị gắn cờ |
| Q8_pm25_gt_pm10 | suspect | cặp pm25/pm10 | PM2.5 > 1.1 × PM10 + 5 µg/m³ | PM2.5 là một phần của PM10; chênh nhỏ coi là nhiễu đo (một nửa số ca PM2.5 > PM10 chỉ chênh ≤ 4 µg/m³). Loại khỏi phân tích bụi thô (Q5 nghiên cứu) |


## 3. Số giờ bị gắn cờ theo quy tắc và chất

Một giờ có thể vi phạm nhiều quy tắc, nên tổng theo quy tắc lớn hơn số giờ bị gắn cờ.


| rule | co | no2 | o3 | pm10 | pm25 | so2 | all |
|---|---|---|---|---|---|---|---|
| Q1_negative | 0 | 3 | 1,498 | 0 | 5 | 39 | 1,545 |
| Q2_range | 0 | 0 | 0 | 5 | 25 | 0 | 30 |
| Q3_incomplete_hour | 3,820 | 5,168 | 9,650 | 5,728 | 5,965 | 6,700 | 37,031 |
| Q4_stuck | 0 | 0 | 0 | 474 | 96 | 0 | 570 |
| Q5_month_inconsistent | 0 | 0 | 0 | 2,942 | 6,235 | 0 | 9,177 |
| Q6_month_doubtful | 0 | 0 | 0 | 15,965 | 13,722 | 0 | 29,687 |
| Q7_spike | 0 | 0 | 0 | 101 | 136 | 0 | 237 |
| Q8_pm25_gt_pm10 | 0 | 0 | 0 | 1,798 | 1,798 | 0 | 3,596 |


**Kết quả theo mức:**


| parameter | invalid | ok | suspect |
|---|---|---|---|
| co | 3,820 | 131,655 | 0 |
| no2 | 5,171 | 129,078 | 0 |
| o3 | 11,148 | 39,607 | 0 |
| pm10 | 9,147 | 121,925 | 17,116 |
| pm25 | 12,226 | 142,426 | 14,733 |
| so2 | 6,739 | 33,578 | 0 |


## 4. Kiểm chứng quy tắc trên các lỗi đã biết

Một bộ quy tắc QC cũng là một "mô hình phát hiện lỗi", nên phải được kiểm tra trên những ca đã biết đáp án.


| Lỗi đã biết | Mức mong đợi | Quy tắc cho ra | Bằng chứng gốc |
|---|---|---|---|
| 2161292 PM2.5, 2/2024 | invalid | invalid | đối chiếu với trạm Đại sứ quán và 6 trạm lân cận (2026-11-23): tỷ lệ 0,24 |
| 2161292 PM2.5, 3/2024 | invalid | invalid | tỷ lệ 0,43 |
| 2161306 PM2.5, mọi tháng | invalid hoặc suspect, không tháng nào ok | suspect: 20, invalid: 8 | giá trị tới 4.988 µg/m³; r với các trạm khác 0,19 trên số thô, 0,47 sau khi bỏ giá trị vượt ngưỡng và chuỗi đứng yên |


Với các tháng còn lại (PM2.5, 231 tháng-trạm kiểm được): 2 invalid, 16 suspect, 213 ok.


## 5. Tháng-trạm bị gắn cờ (so với trung vị các trạm tham chiếu)

Trạm bị loại khỏi nhóm tham chiếu ở lượt 1 (r toàn kỳ < 0.5): pm25: 2161306 Minh Khai - Bắc Từ Liêm (r = 0.46), pm10: 2161295 Đầm Trấu (r = 0.36), 2161299 Hàng Đậu (r = 0.46)


| parameter | location_id | station | month | paired | k_ref | r | ratio | dev_factor | tier |
|---|---|---|---|---|---|---|---|---|---|
| pm10 | 2161292 | Chi cục Bảo vệ Môi trường | 2024-02 | 630 | 7 | 0.63 | 0.85 | 1.99 | suspect |
| pm10 | 2161292 | Chi cục Bảo vệ Môi trường | 2024-07 | 692 | 8 | 0.50 | 2.32 | 1.37 | suspect |
| pm10 | 2161292 | Chi cục Bảo vệ Môi trường | 2025-02 | 348 | 6 | 0.31 | 0.73 | 2.31 | suspect |
| pm10 | 2161292 | Chi cục Bảo vệ Môi trường | 2026-02 | 414 | 3 | 0.82 | 1.09 | 1.55 | suspect |
| pm10 | 2161292 | Chi cục Bảo vệ Môi trường | 2026-03 | 297 | 3 | 0.77 | 1.04 | 1.63 | suspect |
| pm10 | 2161292 | Chi cục Bảo vệ Môi trường | 2026-04 | 300 | 4 | 0.88 | 1.10 | 1.54 | suspect |
| pm10 | 2161292 | Chi cục Bảo vệ Môi trường | 2026-05 | 281 | 3 | 0.75 | 1.02 | 1.65 | suspect |
| pm10 | 2161294 | Cung thiếu nhi | 2024-02 | 270 | 21 | 0.80 | 2.48 | 2.75 | invalid |
| pm10 | 2161295 | Đầm Trấu | 2024-01 | 12 | 24 | 0.37 | 0.91 |  | suspect |
| pm10 | 2161299 | Hàng Đậu | 2024-01 | 19 | 22 | 0.67 | 2.65 | 1.01 | suspect |
| pm10 | 2161299 | Hàng Đậu | 2024-02 | 267 | 22 | 0.70 | 2.75 | 1.02 | suspect |
| pm10 | 2161299 | Hàng Đậu | 2024-03 | 387 | 19 | 0.71 | 2.68 | 1.00 | suspect |
| pm10 | 2161299 | Hàng Đậu | 2024-04 | 351 | 13 | 0.63 | 2.54 | 1.06 | suspect |
| pm10 | 2161299 | Hàng Đậu | 2024-05 | 441 | 13 | 0.66 | 2.85 | 1.06 | suspect |
| pm10 | 2161299 | Hàng Đậu | 2024-06 | 370 | 12 | 0.61 | 3.74 | 1.39 | suspect |
| pm10 | 2161299 | Hàng Đậu | 2024-07 | 12 | 8 | 0.53 | 5.11 | 1.90 | suspect |
| pm10 | 2161299 | Hàng Đậu | 2024-09 | 62 | 9 | 0.61 | 0.94 | 2.84 | suspect |
| pm10 | 2161299 | Hàng Đậu | 2024-10 | 731 | 15 | 0.88 | 0.98 | 2.75 | invalid |
| pm10 | 2161299 | Hàng Đậu | 2024-11 | 589 | 16 | 0.85 | 0.92 | 2.93 | invalid |
| pm10 | 2161305 | Liên Quan | 2024-08 | 480 | 8 | 0.81 | 0.51 | 1.58 | suspect |
| pm10 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-03 | 366 | 18 | 0.83 | 0.86 | 2.04 | suspect |
| pm10 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-05 | 529 | 12 | 0.32 | 2.64 | 1.50 | suspect |
| pm10 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-06 | 291 | 11 | 0.25 | 2.44 | 1.38 | invalid |
| pm10 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-07 | 426 | 8 | 0.07 | 2.82 | 1.60 | invalid |
| pm10 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-08 | 306 | 8 | 0.37 | 3.12 | 1.77 | suspect |
| pm10 | 2161306 | Minh Khai - Bắc Từ Liêm | 2025-04 | 620 | 3 | 0.68 | 2.93 | 1.66 | suspect |
| pm10 | 2161306 | Minh Khai - Bắc Từ Liêm | 2025-05 | 640 | 3 | 0.58 | 3.12 | 1.77 | suspect |
| pm10 | 2161306 | Minh Khai - Bắc Từ Liêm | 2025-06 | 221 | 3 | 0.38 | 3.68 | 2.09 | suspect |
| pm10 | 2161306 | Minh Khai - Bắc Từ Liêm | 2025-07 | 210 | 3 | 0.48 | 1.21 | 1.45 | suspect |
| pm10 | 2161306 | Minh Khai - Bắc Từ Liêm | 2026-04 | 288 | 4 | 0.77 | 1.15 | 1.53 | suspect |
| pm10 | 2161310 | Quảng Phú Cầu | 2024-07 | 688 | 8 | 0.54 | 0.49 | 1.54 | suspect |
| pm10 | 2161310 | Quảng Phú Cầu | 2024-08 | 490 | 8 | 0.69 | 0.46 | 1.64 | suspect |
| pm10 | 2161311 | Sài Sơn | 2024-06 | 673 | 10 | 0.47 | 0.89 | 1.13 | suspect |
| pm10 | 2161317 | Thanh Xuân - Sóc Sơn | 2024-04 | 494 | 12 | 0.61 | 1.38 | 2.03 | suspect |
| pm10 | 2161317 | Thanh Xuân - Sóc Sơn | 2024-05 | 603 | 12 | 0.61 | 1.29 | 2.16 | suspect |
| pm10 | 2161320 | Vân Hà | 2024-07 | 691 | 8 | 0.38 | 0.90 | 1.09 | suspect |
| pm10 | 2161323 | Xuân Mai | 2024-05 | 602 | 12 | 0.49 | 0.82 | 2.56 | invalid |
| pm10 | 2161323 | Xuân Mai | 2024-06 | 501 | 11 | 0.41 | 2.12 | 1.01 | suspect |
| pm10 | 2161323 | Xuân Mai | 2024-07 | 623 | 8 | 0.35 | 1.97 | 1.07 | suspect |
| pm10 | 2161323 | Xuân Mai | 2024-11 | 683 | 15 | 0.48 | 2.44 | 1.16 | suspect |
| pm10 | 4946811 | 556 Nguyễn Văn Cừ | 2026-05 | 281 | 3 | 0.44 | 0.92 | 1.04 | suspect |
| pm25 | 2161292 | Chi cục Bảo vệ Môi trường | 2024-02 | 638 | 6 | 0.50 | 0.29 | 3.64 | invalid |
| pm25 | 2161292 | Chi cục Bảo vệ Môi trường | 2024-03 | 571 | 16 | 0.11 | 0.55 | 1.88 | invalid |
| pm25 | 2161292 | Chi cục Bảo vệ Môi trường | 2024-06 | 677 | 11 | 0.76 | 1.67 | 1.60 | suspect |
| pm25 | 2161292 | Chi cục Bảo vệ Môi trường | 2024-07 | 690 | 7 | 0.51 | 2.11 | 2.02 | suspect |
| pm25 | 2161292 | Chi cục Bảo vệ Môi trường | 2024-08 | 443 | 7 | 0.86 | 2.03 | 1.95 | suspect |
| pm25 | 2161292 | Chi cục Bảo vệ Môi trường | 2024-09 | 578 | 6 | 0.83 | 2.01 | 1.93 | suspect |
| pm25 | 2161292 | Chi cục Bảo vệ Môi trường | 2024-10 | 731 | 16 | 0.77 | 1.89 | 1.81 | suspect |
| pm25 | 2161292 | Chi cục Bảo vệ Môi trường | 2025-06 | 226 | 3 | 0.30 | 1.43 | 1.37 | suspect |
| pm25 | 2161292 | Chi cục Bảo vệ Môi trường | 2025-09 | 322 | 3 | 0.30 | 0.86 | 1.21 | invalid |
| pm25 | 2161294 | Cung thiếu nhi | 2024-02 | 270 | 21 | 0.83 | 1.88 | 2.19 | suspect |
| pm25 | 2161299 | Hàng Đậu | 2024-10 | 731 | 16 | 0.91 | 0.92 | 2.07 | suspect |
| pm25 | 2161299 | Hàng Đậu | 2024-11 | 589 | 16 | 0.89 | 0.92 | 2.08 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-01 | 45 | 5 | 0.10 | 0.11 | 13.79 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-02 | 634 | 7 | 0.11 | 0.27 | 5.83 | invalid |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-03 | 450 | 18 | 0.02 | 0.36 | 4.40 | invalid |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-04 | 166 | 13 | 0.24 | 1.42 | 1.11 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-05 | 534 | 13 | 0.26 | 0.84 | 1.88 | invalid |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-06 | 274 | 12 | 0.10 | 0.89 | 1.78 | invalid |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-07 | 340 | 9 | -0.09 | 1.40 | 1.13 | invalid |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-08 | 306 | 8 | 0.12 | 2.04 | 1.29 | invalid |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-09 | 186 | 7 | 0.57 | 2.08 | 1.31 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-10 | 326 | 17 | 0.30 | 2.09 | 1.32 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-11 | 452 | 17 | 0.33 | 2.04 | 1.29 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2024-12 | 601 | 12 | 0.52 | 1.45 | 1.09 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2025-01 | 257 | 12 | 0.67 | 1.84 | 1.16 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2025-02 | 255 | 6 | 0.94 | 1.65 | 1.04 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2025-03 | 84 | 4 | 0.64 | 1.58 | 1.00 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2025-04 | 614 | 4 | 0.01 | 0.65 | 2.45 | invalid |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2025-05 | 426 | 4 | -0.13 | 1.21 | 1.31 | invalid |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2025-08 | 92 | 3 | -0.05 | 1.51 | 1.05 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2026-01 | 1 | 3 |  | 2.07 | 1.31 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2026-02 | 205 | 4 | 0.78 | 1.52 | 1.04 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2026-03 | 112 | 4 | -0.21 | 1.62 | 1.03 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2026-04 | 127 | 4 | 0.53 | 1.32 | 1.20 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2026-05 | 181 | 4 | 0.33 | 0.48 | 3.30 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2026-06 | 160 | 3 | 0.57 | 1.54 | 1.03 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2026-07 | 136 | 3 | 0.59 | 1.36 | 1.17 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2026-08 | 72 | 3 | 0.32 | 1.33 | 1.19 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2026-09 | 110 | 3 | 0.70 | 1.33 | 1.19 | suspect |
| pm25 | 2161306 | Minh Khai - Bắc Từ Liêm | 2026-10 | 59 | 3 | 0.66 | 1.12 | 1.41 | suspect |
| pm25 | 2161317 | Thanh Xuân - Sóc Sơn | 2024-04 | 494 | 13 | 0.72 | 1.31 | 1.51 | suspect |
| pm25 | 2161317 | Thanh Xuân - Sóc Sơn | 2024-05 | 603 | 12 | 0.74 | 1.23 | 1.61 | suspect |
| pm25 | 2161320 | Vân Hà | 2024-07 | 691 | 7 | 0.44 | 1.11 | 1.07 | suspect |
| pm25 | 2161323 | Xuân Mai | 2024-05 | 602 | 12 | 0.63 | 0.78 | 1.69 | suspect |
| pm25 | 2161323 | Xuân Mai | 2024-06 | 502 | 11 | 0.47 | 1.39 | 1.05 | suspect |
| pm25 | 2161323 | Xuân Mai | 2024-07 | 623 | 7 | 0.44 | 1.38 | 1.04 | suspect |
| pm25 | 4946811 | 556 Nguyễn Văn Cừ | 2025-07 | 266 | 3 | 0.46 | 1.45 | 1.25 | suspect |
| pm25 | 4946811 | 556 Nguyễn Văn Cừ | 2026-05 | 257 | 3 | 0.26 | 1.14 | 1.03 | invalid |


## 6. Ảnh hưởng của QC lên PM2.5

Ngày hợp lệ = ngày có ≥ 18/24 giờ. TB = trung bình mọi giờ, µg/m³.


| source | giờ | invalid | suspect | ngày-trạm hợp lệ (trước QC) | (phân tích chính) | (sensitivity) | TB trước QC | TB phân tích chính |
|---|---|---|---|---|---|---|---|---|
| hanoi_network | 152,811 | 12,221 | 14,719 | 5,825 | 5,207 | 4,707 | 36.30 | 36.31 |
| us_embassy | 16,574 | 5 | 14 | 689 | 689 | 689 | 46.07 | 46.09 |


## 7. Vấn đề còn mở

- **Lệch giờ giữa các trạm:** các trạm dưới đây tương quan với nhóm tham chiếu cao hơn khi dịch thời gian. Chưa sửa tự động; kiểm tra bằng chu kỳ ngày của NO₂ (đỉnh phải rơi vào giờ cao điểm địa phương).

| location_id | station | best_lag_h | r_lag0 | r_best |
|---|---|---|---|---|
| 2161292 | Chi cục Bảo vệ Môi trường | 2 | 0.67 | 0.71 |
| 2161307 | Mỹ Đình | -1 | 0.84 | 0.86 |
| 4946811 | 556 Nguyễn Văn Cừ | -2 | 0.64 | 0.67 |


- **Mốc thời gian đầu hay cuối giờ:** OpenAQ không ghi rõ trong file lưu trữ; kiểm tra cùng lúc với mục trên.

- **Trạm Đại sứ quán 11/2022–12/2023 không kiểm chéo được:** chưa có mạng trạm Hà Nội, nên chỉ áp dụng được Q1–Q4 và Q7 (đỉnh nhọn không xác nhận được nên chỉ ở mức suspect).

- **Nhóm tham chiếu thay đổi theo thời gian:** từ giữa 2025 chỉ còn 3–4 trạm; tỷ lệ so với trung vị tham chiếu vì vậy không hoàn toàn so được giữa các giai đoạn. Đây là lý do Q6 chỉ ở mức suspect.

- **Khí (NO₂, CO, O₃, SO₂):** mới áp dụng Q1 và Q3. Q4 không áp cho khí vì số liệu bị lượng tử hóa: CO báo theo bước 0,1 ppm = 116,4 µg/m³ (các giá trị lặp 349,2 và 698,4 là 0,3 và 0,6 ppm), nên chuỗi giá trị giống nhau là bình thường. Riêng chuỗi số 0 kéo dài (CO = 0 ở trạm 2161292 và 2161306) cần xem xét ở v2. O₃ có 1.498 giờ âm nhẹ (nhiễu quanh 0 về đêm); O₃ không dùng trong các câu hỏi chính. Khí cũng cục bộ hơn bụi nên quy tắc so với trạm lân cận cần thiết kế riêng.

- **Q3 loại khoảng 20% số giờ của 3 trạm 5 phút/lần** (chỉ 13.314/29.759 giờ PM2.5 đủ 12 bản ghi). Theo đúng quy ước EPA; nếu cần thêm dữ liệu giai đoạn 2025–2026 thì chạy sensitivity với ngưỡng 50%.
