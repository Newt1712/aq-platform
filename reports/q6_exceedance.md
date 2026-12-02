# Q6: số ngày PM2.5 vượt ngưỡng WHO 2021 và QCVN 05:2023

> File **sinh tự động** bởi `src/aqp/analysis/q6_exceedance.py` (`aqp analysis q6`); đừng sửa tay. Cách tính được chốt trong `docs/problem.md` mục 2.1 trước khi chạy.

Giai đoạn chính 01/02/2024 – 31/01/2025, đơn vị là một ngày của thành phố. Vượt = trung bình ngày > ngưỡng. Tỷ lệ tính trên **ngày có giá trị**. CI 95 % bằng block bootstrap: khối 7 ngày lịch, 2,000 lần, seed 20261127. Đơn vị: %.

## 1. "Đa số ngày vượt AQG 15 µg/m³"

**Nhãn kết luận** (dùng chung cho mọi câu hỏi, `src/aqp/analysis/verdicts.py`): `supported` = cả CI và ước lượng nằm về phía giả thuyết; `not supported` = CI chứa 0 (không đủ bằng chứng, **không** có nghĩa là giả thuyết sai); `contradicted` = cả CI nằm về phía ngược lại. Tiêu chí chỉ dựa trên điểm ước lượng: `consistent` / `inconsistent`. Ngưỡng quyết định giữ nguyên như đã đăng ký; nhãn cũ "hypothesis rejected" được tách thành `not supported` và `contradicted` (2026-12-02).

Tiêu chí điểm: `inconsistent` nếu `share` < 50 %. Phán quyết đã đăng ký là dòng `hanoi_network` · `main`.

| source | variant | share | ci_low | ci_high | days | above | verdict |
|---|---|---|---|---|---|---|---|
| hanoi_network | main | 77.9 | 69.1 | 85.8 | 321.0 | 250.0 | consistent |
| hanoi_network | qc_ok | 75.9 | 66.3 | 84.5 | 320.0 | 243.0 | consistent |
| hanoi_network | core | 79.4 | 70.4 | 87.1 | 320.0 | 254.0 | consistent |
| us_embassy | main | 99.3 | 98.3 | 100.0 | 301.0 | 299.0 | consistent |
| us_embassy | qc_ok | 99.3 | 98.3 | 100.0 | 301.0 | 299.0 | consistent |

## 2. "Vượt nhiều nhất trong mùa đông"

`difference` = % ngày vượt của mùa đông trừ % của mùa `other`, theo điểm phần trăm. `comparison` = nhãn của riêng phép so đó; `verdict` = `supported` chỉ khi cả ba phép so `supported`. **primary** ở AQG 15; **secondary** ở 50 µg/m³ (WHO IT-2, cũng là QCVN trong giai đoạn chính). Ở AQG 15 µg/m³ tỷ lệ vượt của nhiều mùa gần 100 %, nên phép so gần chạm trần: `not supported` ở đây không có nghĩa là mùa đông sạch hơn.

| source | variant | role | level | other | winter_share | other_share | difference | ci_low | ci_high | comparison | verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|
| hanoi_network | main | primary | 15.0 | spring | 96.6 | 100.0 | -3.4 | -8.0 | 0.0 | not supported | not supported |
| hanoi_network | main | primary | 15.0 | summer | 96.6 | 49.0 | 47.5 | 30.4 | 64.6 | supported | not supported |
| hanoi_network | main | primary | 15.0 | autumn | 96.6 | 81.4 | 15.2 | 1.8 | 30.3 | supported | not supported |
| hanoi_network | main | secondary | 50.0 | spring | 40.2 | 8.7 | 31.5 | 9.3 | 50.6 | supported | supported |
| hanoi_network | main | secondary | 50.0 | summer | 40.2 | 0.0 | 40.2 | 22.6 | 57.5 | supported | supported |
| hanoi_network | main | secondary | 50.0 | autumn | 40.2 | 12.8 | 27.4 | 7.6 | 45.5 | supported | supported |
| hanoi_network | qc_ok | primary | 15.0 | spring | 96.5 | 100.0 | -3.5 | -8.2 | 0.0 | not supported | not supported |
| hanoi_network | qc_ok | primary | 15.0 | summer | 96.5 | 44.1 | 52.4 | 35.1 | 69.1 | supported | not supported |
| hanoi_network | qc_ok | primary | 15.0 | autumn | 96.5 | 80.2 | 16.3 | 2.5 | 31.8 | supported | not supported |
| hanoi_network | qc_ok | secondary | 50.0 | spring | 40.7 | 8.7 | 32.0 | 9.7 | 50.6 | supported | supported |
| hanoi_network | qc_ok | secondary | 50.0 | summer | 40.7 | 0.0 | 40.7 | 23.0 | 57.5 | supported | supported |
| hanoi_network | qc_ok | secondary | 50.0 | autumn | 40.7 | 11.6 | 29.1 | 9.0 | 48.2 | supported | supported |
| hanoi_network | core | primary | 15.0 | spring | 96.5 | 100.0 | -3.5 | -8.3 | 0.0 | not supported | not supported |
| hanoi_network | core | primary | 15.0 | summer | 96.5 | 50.0 | 46.5 | 29.8 | 63.0 | supported | not supported |
| hanoi_network | core | primary | 15.0 | autumn | 96.5 | 86.0 | 10.5 | -2.1 | 25.0 | not supported | not supported |
| hanoi_network | core | secondary | 50.0 | spring | 43.0 | 10.9 | 32.2 | 8.8 | 51.5 | supported | supported |
| hanoi_network | core | secondary | 50.0 | summer | 43.0 | 0.0 | 43.0 | 27.0 | 58.1 | supported | supported |
| hanoi_network | core | secondary | 50.0 | autumn | 43.0 | 17.4 | 25.6 | 5.8 | 44.0 | supported | supported |
| us_embassy | main | primary | 15.0 | spring | 100.0 | 100.0 | 0.0 | 0.0 | 0.0 | not supported | not supported |
| us_embassy | main | primary | 15.0 | summer | 100.0 | 99.0 | 1.0 | 0.0 | 3.5 | not supported | not supported |
| us_embassy | main | primary | 15.0 | autumn | 100.0 | 98.7 | 1.3 | 0.0 | 4.3 | not supported | not supported |
| us_embassy | main | secondary | 50.0 | spring | 50.0 | 37.7 | 12.3 | -12.9 | 36.2 | not supported | not supported |
| us_embassy | main | secondary | 50.0 | summer | 50.0 | 3.1 | 46.9 | 31.4 | 59.0 | supported | not supported |
| us_embassy | main | secondary | 50.0 | autumn | 50.0 | 52.6 | -2.6 | -26.0 | 18.8 | not supported | not supported |
| us_embassy | qc_ok | primary | 15.0 | spring | 100.0 | 100.0 | 0.0 | 0.0 | 0.0 | not supported | not supported |
| us_embassy | qc_ok | primary | 15.0 | summer | 100.0 | 99.0 | 1.0 | 0.0 | 3.5 | not supported | not supported |
| us_embassy | qc_ok | primary | 15.0 | autumn | 100.0 | 98.7 | 1.3 | 0.0 | 4.3 | not supported | not supported |
| us_embassy | qc_ok | secondary | 50.0 | spring | 50.0 | 37.7 | 12.3 | -12.9 | 36.2 | not supported | not supported |
| us_embassy | qc_ok | secondary | 50.0 | summer | 50.0 | 3.1 | 46.9 | 31.4 | 59.0 | supported | not supported |
| us_embassy | qc_ok | secondary | 50.0 | autumn | 50.0 | 52.6 | -2.6 | -26.0 | 18.8 | not supported | not supported |

**Tiêu chí thành công 1.6.2** (kết luận không đổi chiều khi đổi tầng trạm, mức QC, cách chia nhóm thời tiết; mọi phương án cùng dấu với phương án chính). Dấu của một ước lượng có CI chứa 0 có thể chỉ là nhiễu.

- hanoi_network · majority_above_aqg 15: **đạt**; 2/2 phương án cùng dấu với phương án chính, 0 phương án có CI chứa 0.
- hanoi_network · winter_minus_season 15 spring: **đạt**; 2/2 phương án cùng dấu với phương án chính, 2 phương án có CI chứa 0.
- hanoi_network · winter_minus_season 15 summer: **đạt**; 2/2 phương án cùng dấu với phương án chính, 0 phương án có CI chứa 0.
- hanoi_network · winter_minus_season 15 autumn: **đạt**; 2/2 phương án cùng dấu với phương án chính, 1 phương án có CI chứa 0.
- hanoi_network · winter_minus_season 50 spring: **đạt**; 2/2 phương án cùng dấu với phương án chính, 0 phương án có CI chứa 0.
- hanoi_network · winter_minus_season 50 summer: **đạt**; 2/2 phương án cùng dấu với phương án chính, 0 phương án có CI chứa 0.
- hanoi_network · winter_minus_season 50 autumn: **đạt**; 2/2 phương án cùng dấu với phương án chính, 0 phương án có CI chứa 0.
- us_embassy · majority_above_aqg 15: **đạt**; 1/1 phương án cùng dấu với phương án chính, 0 phương án có CI chứa 0.
- us_embassy · winter_minus_season 15 spring: **đạt**; 1/1 phương án cùng dấu với phương án chính, 1 phương án có CI chứa 0.
- us_embassy · winter_minus_season 15 summer: **đạt**; 1/1 phương án cùng dấu với phương án chính, 1 phương án có CI chứa 0.
- us_embassy · winter_minus_season 15 autumn: **đạt**; 1/1 phương án cùng dấu với phương án chính, 1 phương án có CI chứa 0.
- us_embassy · winter_minus_season 50 spring: **đạt**; 1/1 phương án cùng dấu với phương án chính, 1 phương án có CI chứa 0.
- us_embassy · winter_minus_season 50 summer: **đạt**; 1/1 phương án cùng dấu với phương án chính, 0 phương án có CI chứa 0.
- us_embassy · winter_minus_season 50 autumn: **đạt**; 1/1 phương án cùng dấu với phương án chính, 1 phương án có CI chứa 0.

![Theo bậc WHO](figures/q6_exceedance.png)

## 3. Theo mùa (chỉ mô tả)

| season | days | missing_days | median | pct_above_AQG | pct_above_IT4 | pct_above_IT3 | pct_above_IT2 | pct_above_IT1 | pct_above_QCVN | source |
|---|---|---|---|---|---|---|---|---|---|---|
| winter | 87 | 4 | 41.3 | 96.6 | 89.7 | 59.8 | 40.2 | 21.8 | 40.2 | hanoi_network |
| spring | 46 | 15 | 32.2 | 100.0 | 87.0 | 39.1 | 8.7 | 0.0 | 8.7 | hanoi_network |
| summer | 102 | 21 | 14.5 | 49.0 | 9.8 | 1.0 | 0.0 | 0.0 | 0.0 | hanoi_network |
| autumn | 86 | 5 | 28.2 | 81.4 | 57.0 | 31.4 | 12.8 | 0.0 | 12.8 | hanoi_network |
| winter | 66 | 25 | 49.0 | 100.0 | 92.4 | 75.8 | 50.0 | 30.3 | 50.0 | us_embassy |
| spring | 61 | 0 | 44.9 | 100.0 | 96.7 | 77.0 | 37.7 | 9.8 | 37.7 | us_embassy |
| summer | 96 | 27 | 28.2 | 99.0 | 59.4 | 19.8 | 3.1 | 1.0 | 3.1 | us_embassy |
| autumn | 78 | 13 | 52.2 | 98.7 | 89.7 | 74.4 | 52.6 | 24.4 | 52.6 | us_embassy |

Theo tháng: `reports/q6/by_month.csv`.

## 4. Theo trạm (chỉ mô tả; trạm có ≥ 60 ngày hợp lệ trong giai đoạn chính)

| source | location_id | valid_days | median | pct_above_AQG | pct_above_IT4 | pct_above_IT3 | pct_above_IT2 | pct_above_IT1 | pct_above_QCVN |
|---|---|---|---|---|---|---|---|---|---|
| hanoi_network | 2161310 | 211 | 15.7 | 51.7 | 28.4 | 10.4 | 1.4 | 0.0 | 1.4 |
| hanoi_network | 2161305 | 276 | 19.4 | 60.5 | 39.9 | 17.0 | 10.1 | 2.9 | 10.1 |
| hanoi_network | 2161311 | 295 | 25.7 | 71.9 | 51.2 | 31.2 | 16.6 | 8.5 | 16.6 |
| hanoi_network | 2161309 | 265 | 29.1 | 79.2 | 56.6 | 35.5 | 20.4 | 7.9 | 20.4 |
| hanoi_network | 2161312 | 254 | 24.7 | 81.5 | 48.0 | 22.4 | 13.0 | 3.5 | 13.0 |
| hanoi_network | 2161323 | 262 | 30.4 | 84.4 | 60.3 | 42.7 | 27.9 | 11.5 | 27.9 |
| hanoi_network | 2161320 | 304 | 36.2 | 85.2 | 67.8 | 48.0 | 31.2 | 13.8 | 31.2 |
| hanoi_network | 2161319 | 154 | 25.7 | 87.7 | 53.2 | 24.7 | 9.1 | 1.3 | 9.1 |
| hanoi_network | 2161290 | 256 | 35.0 | 90.6 | 71.5 | 46.1 | 27.7 | 10.9 | 27.7 |
| hanoi_network | 2161301 | 88 | 31.4 | 90.9 | 68.2 | 36.4 | 14.8 | 1.1 | 14.8 |
| hanoi_network | 2161302 | 121 | 29.6 | 90.9 | 66.9 | 30.6 | 17.4 | 1.7 | 17.4 |
| hanoi_network | 2161296 | 125 | 35.3 | 91.2 | 72.0 | 44.0 | 23.2 | 4.0 | 23.2 |
| hanoi_network | 2161294 | 125 | 37.0 | 92.0 | 74.4 | 48.8 | 29.6 | 10.4 | 29.6 |
| hanoi_network | 2161317 | 124 | 30.3 | 92.7 | 63.7 | 34.7 | 21.0 | 7.3 | 21.0 |
| hanoi_network | 2161299 | 109 | 39.4 | 94.5 | 82.6 | 52.3 | 22.9 | 6.4 | 22.9 |
| hanoi_network | 2161292 | 262 | 34.1 | 98.1 | 79.0 | 44.7 | 29.0 | 8.4 | 29.0 |
| hanoi_network | 2161293 | 114 | 46.5 | 98.2 | 88.6 | 66.7 | 43.9 | 21.9 | 43.9 |
| hanoi_network | 2161291 | 60 | 39.9 | 100.0 | 80.0 | 55.0 | 26.7 | 3.3 | 26.7 |
| us_embassy | 7441 | 301 | 40.9 | 99.3 | 82.1 | 57.8 | 33.2 | 15.3 | 33.2 |

## 5. Các mùa đông 2022–23 đến 2025–26 (chỉ mô tả, không kết luận xu hướng)

`pct_above_QCVN`: ngưỡng đang hiệu lực (50 đến hết 2025, 45 từ 2026); `pct_above_QCVN45`: đếm cả khung theo 45. `network_stations_median`: số trạm mạng có ngày hợp lệ, trung vị theo ngày.

| winter | source | calendar_days | days | network_stations_median | median | pct_above_AQG | pct_above_50 | pct_above_QCVN | pct_above_QCVN45 |
|---|---|---|---|---|---|---|---|---|---|
| 2022-23 | hanoi_network | 90 | 0 | 0.0 | — | — | — | — | — |
| 2022-23 | us_embassy | 90 | 57 | 0.0 | 70.4 | 100.0 | 78.9 | 78.9 | 86.0 |
| 2023-24 | hanoi_network | 91 | 29 | 0.0 | 30.2 | 93.1 | 6.9 | 6.9 | 10.3 |
| 2023-24 | us_embassy | 91 | 76 | 0.0 | 40.6 | 100.0 | 27.6 | 27.6 | 36.8 |
| 2024-25 | hanoi_network | 90 | 88 | 11.0 | 45.4 | 94.3 | 46.6 | 46.6 | 51.1 |
| 2024-25 | us_embassy | 90 | 66 | 11.0 | 52.6 | 98.5 | 59.1 | 59.1 | 65.2 |
| 2025-26 | hanoi_network | 90 | 46 | 3.0 | 53.9 | 100.0 | 52.2 | 54.3 | 54.3 |
| 2025-26 | us_embassy | 90 | 0 | 3.0 | — | — | — | — | — |

## 6. Giới hạn khi đọc

- **Ngày của thành phố vượt ngưỡng** nghĩa là trung vị các trạm vượt. Một trạm riêng lẻ có thể vượt nhiều hoặc ít ngày hơn (mục 4).
- **Mẫu số là ngày có giá trị.** Ngày cả mạng mất dữ liệu (45 ngày ở giai đoạn chính) không được tính; những ngày đó có gió yếu hơn (Q1), nên tỷ lệ có thể bị lệch xuống.
- **WHO 24 giờ là khuyến nghị sức khỏe** gắn với phân vị 99 (khoảng 3–4 ngày vượt mỗi năm), không phải giới hạn pháp lý. QCVN 05:2023 mới là giới hạn tối đa.
- **Đơn vị:** QCVN dùng µg/Nm³ (25 °C, 760 mmHg); số ở đây là µg/m³ của OpenAQ, không quy đổi.
- **Hai nguồn lệch nhau** (Đại sứ quán cao hơn phần lớn trạm mạng), nên tỷ lệ vượt khác nhau giữa hai nguồn; không cộng hay so mức tuyệt đối.
- **Giá trị sát ngưỡng** nhạy với sai số đo; ngưỡng thấp như 15 µg/m³ dễ bão hòa ở mùa ô nhiễm (gần như mọi ngày đều vượt), làm phép so giữa các mùa ở ngưỡng này kém phân biệt.
- **Các mùa đông của khung mở rộng** có số trạm và độ phủ rất khác nhau; chỉ mô tả, không kết luận xu hướng.
- **Ba chênh lệch theo mùa** không hiệu chỉnh multiple comparisons.
- **Mùa đông của giai đoạn chính gồm 2/2024, 12/2024 và 1/2025.** Tháng 2/2024 sạch hơn hẳn hai tháng kia (hình), nên "mùa đông" ở đây thấp hơn mùa đông 12/2024–2/2025 ở mục 5. Khác với mốc 12–1 của Q1.
