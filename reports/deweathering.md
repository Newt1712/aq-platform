# Deweathering bản gọn: thời tiết dự đoán PM2.5 ở trạm Đại sứ quán tốt đến đâu

> File **sinh tự động** bởi `src/aqp/analysis/deweathering.py` (`aqp analysis deweathering`); đừng sửa tay. Cách tính chốt trong `docs/problem.md` mục 2.1 ("DW") trước khi khớp mô hình nào.

Một trạm (Đại sứ quán), ngày hợp lệ 2016-01-01 – 2025-04-09, bỏ ngày đặc biệt. Biến cần đoán: ln PM2.5 ngày. Mỗi năm được dự đoán bởi mô hình **không học năm đó**. `r2_cv` so với mốc M0 = trung bình theo tháng trong năm. CI 95 %: block bootstrap 7 ngày, 2,000 lần, trên sai số đã có (không học lại).

## 1. Kiểm định đã đăng ký

**Nhãn kết luận** (dùng chung cho mọi câu hỏi, `src/aqp/analysis/verdicts.py`): `supported` = cả CI và ước lượng nằm về phía giả thuyết; `not supported` = CI chứa 0 (không đủ bằng chứng, **không** có nghĩa là giả thuyết sai); `contradicted` = cả CI nằm về phía ngược lại. Tiêu chí chỉ dựa trên điểm ước lượng: `consistent` / `inconsistent`. Ngưỡng quyết định giữ nguyên như đã đăng ký; nhãn cũ "hypothesis rejected" được tách thành `not supported` và `contradicted` (2026-12-02).

| test | estimate | ci_low | ci_high | verdict |
| --- | --- | --- | --- | --- |
| D1_weather_beats_month_means | 0.383 | 0.323 | 0.438 | supported |
| D2_accumulation_and_inversion_help | 0.154 | 0.125 | 0.186 | supported |

## 2. Các mô hình

M1: thời tiết cùng ngày, mùa, xu hướng năm, điểm cháy. M2: M1 + thời tiết 1–3 ngày trước, số ngày từ trận mưa gần nhất, lớp biên 0–6 giờ, biên độ nhiệt. Ridge: tuyến tính trên biến M2.

| model | r2_cv | ci_low | ci_high | days |
| --- | --- | --- | --- | --- |
| M1 | 0.383 | 0.323 | 0.438 | 2191 |
| M2 | 0.537 | 0.487 | 0.581 | 2191 |
| M2_without_accumulation | 0.461 | 0.403 | 0.510 | 2191 |
| M2_without_inversion_proxies | 0.514 | 0.461 | 0.561 | 2191 |
| ridge | 0.490 | 0.442 | 0.535 | 2191 |

## 3. Bỏ từng nhóm khỏi M2 (mô tả)

| without | r2_cv | lost |
| --- | --- | --- |
| accumulation | 0.461 | 0.076 |
| inversion_proxies | 0.514 | 0.023 |

## 4. Theo mùa (mô tả)

| season | days | r2_M1 | r2_M2 | r2_ridge |
| --- | --- | --- | --- | --- |
| winter | 506 | 0.561 | 0.706 | 0.626 |
| spring | 355 | 0.289 | 0.452 | 0.335 |
| summer | 683 | 0.181 | 0.250 | 0.222 |
| autumn | 647 | 0.372 | 0.585 | 0.580 |

## 5. Permutation importance của M2 (mô tả)

Mức tăng sai số bình phương trung bình khi xáo trộn một biến trên năm để riêng. **Không** phải nhân quả; các biến tương quan với nhau chia nhau phần quan trọng.

| feature | mse_increase |
| --- | --- |
| blh_night | 0.056 |
| doy_cos | 0.028 |
| rain_lag1 | 0.014 |
| doy_sin | 0.010 |
| temperature | 0.008 |
| wind_speed_lag1 | 0.007 |
| wind_speed | 0.006 |
| wind_v | 0.005 |
| log_fires | 0.005 |
| rain | 0.004 |
| blh_day_lag3 | 0.003 |
| rain_lag2 | 0.003 |
| days_since_rain | 0.002 |
| rain_lag3 | 0.002 |
| blh_day_lag2 | 0.002 |
| pressure | 0.002 |
| wind_u | 0.002 |
| humidity | 0.001 |
| wind_speed_lag2 | 0.001 |
| blh_day | 0.001 |
| blh_day_lag1 | 0.001 |
| wind_speed_lag3 | 0.000 |
| temperature_range | 0.000 |
| year_frac | 0.000 |

## 6. Thăm dò, làm sau Q4 và Q4M: phần dư ngày Tết (không có phán quyết)

`residual_pct` = PM2.5 thực đo so với dự đoán của M2 (%), trung bình các ngày Tết (bỏ mùng 1). `share_of_windows_lower` = tỷ lệ đợt 9 ngày thường (1/10 – 30/4 cùng mùa) có phần dư thấp hơn. Dòng `mean` so trung bình 5 năm với trung bình của một đợt thường rút ngẫu nhiên mỗi năm.

| year | tet_days | residual_pct | reference_windows | share_of_windows_lower |
| --- | --- | --- | --- | --- |
| 2017 | 8 | -29.303 | 132 | 0.068 |
| 2019 | 8 | -21.140 | 100 | 0.200 |
| 2020 | 8 | -3.414 | 68 | 0.147 |
| 2024 | 8 | 8.265 | 114 | 0.667 |
| 2025 | 8 | -18.256 | 102 | 0.196 |
| mean | 40 | -13.777 | 10000 | 0.034 |

## 7. Giới hạn khi đọc

- **Một trạm**, QC các năm cũ yếu hơn (data card 5.26).
- **Phần dư không phải "phần do con người".** Nó gồm nguồn thải, vận chuyển từ xa, biến thời tiết chưa có, sai số đo và lỗi mô hình.
- **Biến nghịch nhiệt chỉ là gần đúng** (lớp biên ban đêm, biên độ nhiệt); không có nhiệt độ theo độ cao.
- **Permutation importance** phụ thuộc mô hình và các biến tương quan; không đọc như tác động.
- **CI không gồm độ bất định của việc học mô hình.** Tham số không tinh chỉnh, nên mô hình có thể chưa tốt nhất có thể.
