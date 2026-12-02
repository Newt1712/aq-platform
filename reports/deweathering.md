# Deweathering bản gọn: thời tiết dự đoán PM2.5 ở trạm Đại sứ quán tốt đến đâu

> File **sinh tự động** bởi `src/aqp/analysis/deweathering.py` (`aqp analysis deweathering`); đừng sửa tay. Cách tính chốt trong `docs/problem.md` mục 2.1 ("DW") trước khi khớp mô hình nào.

Một trạm (Đại sứ quán), ngày hợp lệ 2016-01-01 – 2025-04-09, bỏ ngày đặc biệt. Biến cần đoán: ln PM2.5 ngày. Mỗi năm được dự đoán bởi mô hình **không học năm đó**. `r2_cv` so với mốc M0 = trung bình theo tháng trong năm. CI 95 %: block bootstrap 7 ngày, 2,000 lần, trên sai số đã có (không học lại).

## 1. Kiểm định đã đăng ký

**Nhãn kết luận** (dùng chung cho mọi câu hỏi, `src/aqp/analysis/verdicts.py`): `supported` = cả CI và ước lượng nằm về phía giả thuyết; `not supported` = CI chứa 0 (không đủ bằng chứng, **không** có nghĩa là giả thuyết sai); `contradicted` = cả CI nằm về phía ngược lại. Tiêu chí chỉ dựa trên điểm ước lượng: `consistent` / `inconsistent`. Ngưỡng quyết định giữ nguyên như đã đăng ký; nhãn cũ "hypothesis rejected" được tách thành `not supported` và `contradicted` (2026-12-02).

| test | estimate | ci_low | ci_high | verdict |
| --- | --- | --- | --- | --- |
| D1_weather_beats_month_means | 0.343 | 0.279 | 0.400 | supported |
| D2_accumulation_and_inversion_help | 0.144 | 0.112 | 0.180 | supported |

## 2. Các mô hình

M1: thời tiết cùng ngày, mùa, xu hướng năm, điểm cháy. M2: M1 + thời tiết 1–3 ngày trước, số ngày từ trận mưa gần nhất, lớp biên 0–6 giờ, biên độ nhiệt. Ridge: tuyến tính trên biến M2.

| model | r2_cv | ci_low | ci_high | days |
| --- | --- | --- | --- | --- |
| M1 | 0.343 | 0.279 | 0.400 | 2198 |
| M2 | 0.487 | 0.418 | 0.544 | 2198 |
| M2_without_accumulation | 0.427 | 0.362 | 0.482 | 2198 |
| M2_without_inversion_proxies | 0.458 | 0.389 | 0.517 | 2198 |
| ridge | 0.464 | 0.407 | 0.514 | 2198 |

## 3. Bỏ từng nhóm khỏi M2 (mô tả)

| without | r2_cv | lost |
| --- | --- | --- |
| accumulation | 0.427 | 0.060 |
| inversion_proxies | 0.458 | 0.029 |

## 4. Theo mùa (mô tả)

| season | days | r2_M1 | r2_M2 | r2_ridge |
| --- | --- | --- | --- | --- |
| winter | 506 | 0.566 | 0.704 | 0.631 |
| spring | 359 | 0.222 | 0.321 | 0.255 |
| summer | 686 | 0.087 | 0.181 | 0.207 |
| autumn | 647 | 0.367 | 0.573 | 0.582 |

## 5. Permutation importance của M2 (mô tả)

Mức tăng sai số bình phương trung bình khi xáo trộn một biến trên năm để riêng. **Không** phải nhân quả; các biến tương quan với nhau chia nhau phần quan trọng.

| feature | mse_increase |
| --- | --- |
| blh_night | 0.058 |
| doy_cos | 0.030 |
| rain_lag1 | 0.010 |
| doy_sin | 0.009 |
| temperature | 0.008 |
| wind_speed | 0.005 |
| log_fires | 0.004 |
| wind_speed_lag1 | 0.004 |
| wind_v | 0.004 |
| rain | 0.004 |
| rain_lag2 | 0.003 |
| blh_day_lag3 | 0.002 |
| humidity | 0.002 |
| pressure | 0.002 |
| rain_lag3 | 0.002 |
| days_since_rain | 0.002 |
| wind_u | 0.002 |
| blh_day_lag2 | 0.001 |
| wind_speed_lag2 | 0.001 |
| wind_speed_lag3 | 0.001 |
| blh_day_lag1 | 0.000 |
| blh_day | 0.000 |
| year_frac | 0.000 |
| temperature_range | -0.000 |

## 6. Thăm dò, làm sau Q4 và Q4M: phần dư ngày Tết (không có phán quyết)

`residual_pct` = PM2.5 thực đo so với dự đoán của M2 (%), trung bình các ngày Tết (bỏ mùng 1). `share_of_windows_lower` = tỷ lệ đợt 9 ngày thường (1/10 – 30/4 cùng mùa) có phần dư thấp hơn. Dòng `mean` so trung bình 5 năm với trung bình của một đợt thường rút ngẫu nhiên mỗi năm.

| year | tet_days | residual_pct | reference_windows | share_of_windows_lower |
| --- | --- | --- | --- | --- |
| 2017 | 8 | -27.363 | 132 | 0.045 |
| 2019 | 8 | -14.935 | 102 | 0.324 |
| 2020 | 8 | 7.165 | 68 | 0.471 |
| 2024 | 8 | 8.024 | 114 | 0.588 |
| 2025 | 8 | -19.089 | 102 | 0.167 |
| mean | 40 | -10.361 | 10000 | 0.066 |

## 7. Giới hạn khi đọc

- **Một trạm**, QC các năm cũ yếu hơn (data card 5.26).
- **Phần dư không phải "phần do con người".** Nó gồm nguồn thải, vận chuyển từ xa, biến thời tiết chưa có, sai số đo và lỗi mô hình.
- **Biến nghịch nhiệt chỉ là gần đúng** (lớp biên ban đêm, biên độ nhiệt); không có nhiệt độ theo độ cao.
- **Permutation importance** phụ thuộc mô hình và các biến tương quan; không đọc như tác động.
- **CI không gồm độ bất định của việc học mô hình.** Tham số không tinh chỉnh, nên mô hình có thể chưa tốt nhất có thể.
