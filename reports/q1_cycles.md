# Q1: PM2.5 theo mùa, ngày trong tuần, giờ trong ngày

> File **sinh tự động** bởi `src/aqp/analysis/q1_cycles.py` (`aqp analysis q1`); đừng sửa tay. Cách tính được chốt trong `docs/problem.md` mục 2.1 trước khi chạy lần đầu.

Giai đoạn chính 01/02/2024 – 31/01/2025. Đơn vị µg/m³. CI 95 % bằng block bootstrap vòng: khối 7 ngày lịch, 2,000 lần, seed 20261127. Giờ ghi là **đầu** giờ đo.

## 1. Hai kiểm định đã đăng ký

`winter_minus_summer`: a = tháng 12/2024 và 1/2025, b = tháng 6–8/2024. `weekday_minus_weekend`: a = thứ Hai–thứ Sáu, b = thứ Bảy–Chủ nhật, bỏ kỳ nghỉ và ngày làm bù.

**Nhãn kết luận** (dùng chung cho mọi câu hỏi, `src/aqp/analysis/verdicts.py`): `supported` = cả CI và ước lượng nằm về phía giả thuyết; `not supported` = CI chứa 0 (không đủ bằng chứng, **không** có nghĩa là giả thuyết sai); `contradicted` = cả CI nằm về phía ngược lại. Tiêu chí chỉ dựa trên điểm ước lượng: `consistent` / `inconsistent`. Ngưỡng quyết định giữ nguyên như đã đăng ký; nhãn cũ "hypothesis rejected" được tách thành `not supported` và `contradicted` (2026-12-02).

| source | variant | test | a_median | b_median | difference | ci_low | ci_high | percent_of_b | a_days | b_days | verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|
| hanoi_network | main | winter_minus_summer | 57.2 | 13.0 | 44.2 | 27.1 | 62.2 | 339.3 | 60 | 77 | consistent |
| hanoi_network | main | weekday_minus_weekend | 25.8 | 29.0 | -3.2 | -7.9 | 6.4 | -11.1 | 217 | 84 | not supported |
| hanoi_network | core | winter_minus_summer | 60.3 | 13.0 | 47.3 | 30.6 | 66.3 | 363.6 | 59 | 77 | consistent |
| hanoi_network | core | weekday_minus_weekend | 27.7 | 29.8 | -2.1 | -7.1 | 6.4 | -7.1 | 216 | 84 | not supported |
| hanoi_network | qc_ok | winter_minus_summer | 55.2 | 12.1 | 43.1 | 28.6 | 60.4 | 357.7 | 59 | 77 | consistent |
| hanoi_network | qc_ok | weekday_minus_weekend | 25.7 | 28.9 | -3.2 | -7.4 | 6.4 | -11.2 | 216 | 84 | not supported |
| us_embassy | main | winter_minus_summer | 75.8 | 25.0 | 50.8 | 24.5 | 71.8 | 203.6 | 38 | 65 | consistent |
| us_embassy | main | weekday_minus_weekend | 41.0 | 38.2 | 2.8 | -6.5 | 8.7 | 7.3 | 200 | 80 | not supported |
| us_embassy | qc_ok | winter_minus_summer | 75.8 | 25.0 | 50.8 | 24.5 | 71.8 | 203.6 | 38 | 65 | consistent |
| us_embassy | qc_ok | weekday_minus_weekend | 40.8 | 38.2 | 2.6 | -6.5 | 8.4 | 6.9 | 200 | 80 | not supported |

**Tiêu chí thành công 1.6.2** (kết luận không đổi chiều khi đổi tầng trạm, mức QC, cách chia nhóm thời tiết; mọi phương án cùng dấu với phương án chính). Dấu của một ước lượng có CI chứa 0 có thể chỉ là nhiễu.

- hanoi_network · winter_minus_summer: **đạt**; 2/2 phương án cùng dấu với phương án chính, 0 phương án có CI chứa 0.
- hanoi_network · weekday_minus_weekend: **đạt**; 2/2 phương án cùng dấu với phương án chính, 2 phương án có CI chứa 0.
- us_embassy · winter_minus_summer: **đạt**; 1/1 phương án cùng dấu với phương án chính, 0 phương án có CI chứa 0.
- us_embassy · weekday_minus_weekend: **đạt**; 1/1 phương án cùng dấu với phương án chính, 1 phương án có CI chứa 0.

## 2. Trung vị ngày theo tháng (phương án chính)

| month | hanoi_network | us_embassy |
|---|---|---|
| 2024-02 | 30.0 | 38.1 |
| 2024-03 | 34.8 | 47.1 |
| 2024-04 | 30.9 | 44.7 |
| 2024-05 | 18.9 | 31.8 |
| 2024-06 | 15.7 | 28.5 |
| 2024-07 | 11.6 | 22.9 |
| 2024-08 | 15.5 | 20.8 |
| 2024-09 | 15.3 | 30.9 |
| 2024-10 | 28.7 | 54.3 |
| 2024-11 | 43.1 | 67.3 |
| 2024-12 | 45.7 | 59.6 |
| 2025-01 | 62.8 | 84.4 |

![PM2.5 theo tháng](figures/q1_monthly.png)

## 3. Chu kỳ ngày (mạng Hà Nội, phương án chính)

Đỉnh là giờ cao nhất trong khoảng tìm: sáng 4–11 giờ, tối 15–23 giờ. `at_edge = True` nghĩa là giá trị lớn nhất nằm ở mép khoảng, tức không phải một đỉnh riêng.

| season | day_type | peak | hour | value | lowest_of_day | highest_of_day | at_edge |
|---|---|---|---|---|---|---|---|
| autumn | weekday | morning | 6 | 29.6 | 14.6 | 35.5 | False |
| autumn | weekday | evening | 18 | 35.5 | 14.6 | 35.5 | False |
| autumn | weekend | morning | 6 | 35.0 | 16.2 | 38.9 | False |
| autumn | weekend | evening | 21 | 38.9 | 16.2 | 38.9 | False |
| spring | weekday | morning | 8 | 39.0 | 26.9 | 39.0 | False |
| spring | weekday | evening | 18 | 35.8 | 26.9 | 39.0 | False |
| spring | weekend | morning | 9 | 35.0 | 28.5 | 37.1 | False |
| spring | weekend | evening | 18 | 37.1 | 28.5 | 37.1 | False |
| summer | weekday | morning | 5 | 17.2 | 9.8 | 17.2 | False |
| summer | weekday | evening | 22 | 16.5 | 9.8 | 17.2 | False |
| summer | weekend | morning | 6 | 16.4 | 9.9 | 16.4 | False |
| summer | weekend | evening | 19 | 14.3 | 9.9 | 16.4 | False |
| winter | weekday | morning | 7 | 51.4 | 35.8 | 52.7 | False |
| winter | weekday | evening | 19 | 52.7 | 35.8 | 52.7 | False |
| winter | weekend | morning | 4 | 49.7 | 25.8 | 53.6 | True |
| winter | weekend | evening | 18 | 53.6 | 25.8 | 53.6 | False |

![Chu kỳ ngày](figures/q1_diurnal.png)

## 4. Giờ đỉnh theo từng phương án sensitivity

| season | day_type | peak | core | main | no_lag_stations | qc_ok |
|---|---|---|---|---|---|---|
| autumn | weekday | evening | 19 | 18 | 18 | 18 |
| autumn | weekday | morning | 5 | 6 | 7 | 7 |
| autumn | weekend | evening | 18 | 21 | 18 | 18 |
| autumn | weekend | morning | 6 | 6 | 6 | 6 |
| spring | weekday | evening | 18 | 18 | 20 | 18 |
| spring | weekday | morning | 7 | 8 | 8 | 8 |
| spring | weekend | evening | 18 | 18 | 18 | 18 |
| spring | weekend | morning | 7 | 9 | 9 | 9 |
| summer | weekday | evening | 19 | 22 | 19 | 19 |
| summer | weekday | morning | 6 | 5 | 5 | 6 |
| summer | weekend | evening | 19 | 19 | 19 | 16 |
| summer | weekend | morning | 6 | 6 | 7 | 6 |
| winter | weekday | evening | 18 | 19 | 19 | 18 |
| winter | weekday | morning | 6 | 7 | 5 | 5 |
| winter | weekend | evening | 18 | 18 | 18 | 22 |
| winter | weekend | morning | 4 | 4 | 4 | 4 |

## 5. Theo thứ trong tuần (chỉ mô tả)

Bỏ kỳ nghỉ và ngày làm bù. **Không kiểm định thứ nào khác thứ nào:** tìm khác biệt sau khi đã thấy số rất dễ chọn trúng dao động ngẫu nhiên. Bảng thứ × giờ và tháng × thứ × giờ nằm ở `reports/q1/` (`weekday_hour.csv`, `month_weekday_hour.csv`; mỗi ô tháng × thứ × giờ chỉ có vài ngày).

| source | weekday | median | q25 | q75 | days |
|---|---|---|---|---|---|
| hanoi_network | T2 | 24.9 | 15.1 | 43.4 | 44 |
| hanoi_network | T3 | 24.5 | 17.9 | 36.6 | 42 |
| hanoi_network | T4 | 27.3 | 16.5 | 43.3 | 42 |
| hanoi_network | T5 | 26.1 | 15.8 | 43.8 | 43 |
| hanoi_network | T6 | 27.4 | 17.6 | 41.1 | 46 |
| hanoi_network | T7 | 29.3 | 14.6 | 38.3 | 43 |
| hanoi_network | CN | 28.4 | 13.8 | 41.3 | 41 |
| us_embassy | T2 | 33.7 | 27.8 | 66.4 | 40 |
| us_embassy | T3 | 41.1 | 31.1 | 50.1 | 41 |
| us_embassy | T4 | 42.7 | 30.3 | 55.3 | 38 |
| us_embassy | T5 | 43.6 | 25.6 | 52.0 | 39 |
| us_embassy | T6 | 43.7 | 33.0 | 63.3 | 42 |
| us_embassy | T7 | 42.8 | 28.8 | 57.5 | 39 |
| us_embassy | CN | 37.0 | 28.2 | 54.8 | 41 |

![Theo thứ](figures/q1_weekday.png)

## 6. Những ngày cả mạng mất dữ liệu có khác thường không? (kiểm MNAR)

Ngày trống = ngày của giai đoạn chính mà mạng Hà Nội không có giá trị thành phố. `median_deviation` = trung vị của (giá trị ngày trống − trung vị các ngày không trống cùng tháng). CI chứa 0 nghĩa là **không phát hiện** dấu hiệu, không phải đã chứng minh là mất ngẫu nhiên.

| series | gap_days | gap_days_with_data | median_deviation | ci_low | ci_high | usual_level | finding |
|---|---|---|---|---|---|---|---|
| PM2.5 ngày ở Đại sứ quán (µg/m³) | 45 | 29 | 4.0 | -11.1 | 10.5 | 40.6 | no sign found |
| Gió trung bình ngày (m/s) | 45 | 45 | -0.2 | -0.6 | -0.1 | 1.9 | sign of non-random loss |
| Mưa cả ngày (mm) | 45 | 45 | 0.0 | -1.3 | 1.7 | 0.7 | no sign found |
| Lớp biên 9–17 giờ (m) | 45 | 45 | -14.4 | -88.3 | 115.2 | 768.3 | no sign found |

## 7. Lịch 11/2022–10/2026 (chỉ mô tả, không kết luận xu hướng)

![Calendar heatmap](figures/q1_calendar.png)

## 8. Giới hạn khi đọc

- **Ba mốc "mùa đông" không trùng nhau.** Giả thuyết viết "11–2", tiêu chí so 12–1 với 6–8, còn định nghĩa mùa của dự án là 12–2. `consistent` chỉ nói về phép so 12–1 với 6–8; muốn biết riêng từng tháng thì đọc bảng mục 2. Không sửa tiêu chí sau khi đã thấy số.
- **Giờ cao điểm không có tiêu chí bác bỏ** từ đầu, nên phần theo giờ không kết luận giả thuyết đúng hay sai.
- **Phép so ngày thường và cuối tuần có độ phân giải thấp:** độ rộng CI ở mục 1 lớn so với chính mức PM2.5, nên một chênh lệch cỡ một vài chục phần trăm theo một trong hai chiều vẫn có thể không bị phát hiện. Nhãn `not supported` nghĩa là "không đủ bằng chứng", không phải "hai nhóm bằng nhau".
- **Dải CI theo giờ là từng điểm.** Nó không phải khoảng cho cả đường, và hai dải chồng hay tách nhau không phải một kiểm định.
- **Kiểm ngày trống (mục 6) có độ phủ giới hạn:** PM2.5 chỉ so được ở những ngày trống mà Đại sứ quán có số. Bốn chuỗi được kiểm và không hiệu chỉnh multiple comparisons, nên một dấu hiệu đơn lẻ có thể do may rủi. Dấu hiệu ở một biến thời tiết không cho biết PM2.5 ở mạng Hà Nội những ngày đó là bao nhiêu.
- **Một năm duy nhất.** Mỗi tháng chỉ xuất hiện một lần, nên đây là mô tả của giai đoạn này, không phải quy luật nhiều năm. Tháng 2 ở đây là 2/2024 (mùa đông trước), còn tháng 12 và 1 thuộc mùa đông sau.
- **Nhóm trạm thay đổi theo tháng.** Giá trị thành phố là trung vị của các trạm có số liệu hôm đó; phương án core giữ nhóm trạm ổn định hơn.
- **`not supported` không có nghĩa là hai nhóm bằng nhau.** Giả thuyết "ngày thường cao hơn cuối tuần" không được ủng hộ vì CI chứa 0. CI còn rộng và số ngày cuối tuần ít: dữ liệu vẫn phù hợp với chênh lệch khá lớn theo cả hai chiều (CI ở mục 1, chia cho `b_median`).
- **Chưa điều chỉnh thời tiết.** Chênh lệch giữa các mùa và giữa các giờ gồm cả tác động của gió, mưa, lớp biên. Đỉnh buổi tối trùng giờ cao điểm cũng là lúc lớp biên hạ thấp, nên hình dạng này **không** tách được tác động của giao thông (xem Q2, Q5).
- **Chu kỳ ngày chỉ mô tả.** Ở nhiều ô mùa × loại ngày, dải CI từng giờ (hình ở mục 3) rộng so với mức lên xuống của chính đường trung vị, và giờ đỉnh đổi giữa các phương án (mục 4). Không nên diễn giải từng đỉnh.
