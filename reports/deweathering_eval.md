# Deweathering, đánh giá bổ sung: sai số theo µg/m³, so sánh mô hình, tinh chỉnh, phân tích sai số

> File **sinh tự động** bởi `src/aqp/analysis/deweathering_eval.py` (`aqp analysis deweathering-eval`); đừng sửa tay. Cách tính chốt trong `docs/problem.md` mục 2.1 ("DW-E") **sau khi** đã thấy kết quả DW và **trước khi** tính các số dưới đây. Phán quyết D1, D2 vẫn ở `reports/deweathering.md`; ở đây không có kiểm định đã đăng ký.

Cùng ngày, biến và cách để riêng từng năm như DW (dự đoán cố định: `deweathering-m2-2026-12-02`). CI 95 %: block bootstrap 7 ngày, 2,000 lần, trên sai số đã có (không học lại).

## 1. R²_cv so với M0 (trung bình theo tháng)

| model | r2_cv | ci_low | ci_high | days |
|---|---|---|---|---|
| M1 | 0.383 | 0.323 | 0.438 | 2191 |
| M2 | 0.537 | 0.487 | 0.581 | 2191 |
| ridge | 0.490 | 0.442 | 0.535 | 2191 |
| M2_tuned | 0.536 | 0.487 | 0.579 | 2191 |
| ridge_tuned | 0.490 | 0.440 | 0.534 | 2191 |

## 2. Sai số đọc được (E1)

`rmse_ln`: trên thang ln. `mae_ug`, `median_ae_ug`: µg/m³, với dự đoán exp(ln dự đoán), gần trung vị dự đoán. `bias_ln` = trung bình (ln thực đo − ln dự đoán); dương nghĩa là dự đoán thấp.

| model | days | rmse_ln | mae_ug | mae_ci_low | mae_ci_high | median_ae_ug | bias_ln |
|---|---|---|---|---|---|---|---|
| M0 | 2191 | 0.502 | 17.175 | 15.936 | 18.428 | 11.820 | 0.000 |
| M1 | 2191 | 0.394 | 13.145 | 12.281 | 14.034 | 9.846 | 0.010 |
| M2 | 2191 | 0.341 | 11.082 | 10.399 | 11.760 | 8.315 | -0.000 |
| ridge | 2191 | 0.358 | 11.871 | 11.109 | 12.694 | 8.700 | 0.010 |
| M2_tuned | 2191 | 0.342 | 11.088 | 10.406 | 11.758 | 8.404 | -0.002 |
| ridge_tuned | 2191 | 0.358 | 11.873 | 11.101 | 12.679 | 8.694 | 0.011 |

## 3. So sánh mô hình (E2) và tinh chỉnh so với tham số cố định (E3)

`delta_r2` = R²_cv(a) − R²_cv(b); CI lấy lại cùng một bộ ngày cho cả hai mô hình. Dòng E2 đọc theo quy tắc đã ghi; dòng E3 chỉ mô tả.

| a | b | rule | delta_r2 | ci_low | ci_high | reading |
|---|---|---|---|---|---|---|
| M2 | ridge | E2 | 0.047 | 0.019 | 0.075 | boosting better |
| M2_tuned | ridge_tuned | E2 | 0.046 | 0.018 | 0.073 | boosting better |
| M2_tuned | M2 | E3 | -0.001 | -0.010 | 0.008 | descriptive |
| ridge_tuned | ridge | E3 | -0.000 | -0.003 | 0.002 | descriptive |

## 4. Tham số được chọn ở từng năm (E3)

Vòng trong chọn tổ hợp có tổng bình phương sai số nhỏ nhất trên các năm học. `inner_sse_dw_point`: cùng đại lượng với tham số của DW. `max_abs_diff_vs_dw`: năm nào chọn đúng tham số của DW thì dự đoán phải trùng DW (kiểm tra cài đặt).

| model | outer_year | learning_rate | max_leaf_nodes | inner_sse | inner_sse_dw_point | dw_point_chosen | alpha | max_abs_diff_vs_dw |
|---|---|---|---|---|---|---|---|---|
| M2_tuned | 2016 | 0.0250 | 31.0000 | 201.4857 | 202.2853 | no | — | — |
| M2_tuned | 2017 | 0.1000 | 7.0000 | 193.9509 | 201.0537 | no | — | — |
| M2_tuned | 2018 | 0.0500 | 15.0000 | 211.1154 | 211.1154 | yes | — | 0.0000 |
| M2_tuned | 2019 | 0.0250 | 31.0000 | 249.4757 | 260.2383 | no | — | — |
| M2_tuned | 2020 | 0.0250 | 31.0000 | 239.3180 | 246.9320 | no | — | — |
| M2_tuned | 2021 | 0.0250 | 15.0000 | 217.1700 | 220.8906 | no | — | — |
| M2_tuned | 2022 | 0.0250 | 31.0000 | 243.8582 | 247.7284 | no | — | — |
| M2_tuned | 2023 | 0.0250 | 31.0000 | 237.7151 | 239.7420 | no | — | — |
| M2_tuned | 2024 | 0.0500 | 7.0000 | 230.7172 | 236.2950 | no | — | — |
| M2_tuned | 2025 | 0.0500 | 7.0000 | 241.2232 | 252.9886 | no | — | — |
| ridge_tuned | 2016 | — | — | 231.1608 | 231.4018 | no | 10.0000 | — |
| ridge_tuned | 2017 | — | — | 230.2186 | 230.3974 | no | 10.0000 | — |
| ridge_tuned | 2018 | — | — | 246.1423 | 246.3108 | no | 10.0000 | — |
| ridge_tuned | 2019 | — | — | 256.7273 | 256.8793 | no | 10.0000 | — |
| ridge_tuned | 2020 | — | — | 259.3705 | 259.5462 | no | 10.0000 | — |
| ridge_tuned | 2021 | — | — | 248.2953 | 248.4410 | no | 10.0000 | — |
| ridge_tuned | 2022 | — | — | 271.0422 | 271.2115 | no | 10.0000 | — |
| ridge_tuned | 2023 | — | — | 272.4683 | 272.6093 | no | 10.0000 | — |
| ridge_tuned | 2024 | — | — | 257.3613 | 258.0502 | no | 100.0000 | — |
| ridge_tuned | 2025 | — | — | 272.3219 | 272.4801 | no | 10.0000 | — |

## 5. Phân tích sai số của M2 (E4, mô tả)

### 5.1 Theo mức PM2.5 thực đo (ngũ phân vị)

**Cách đọc:** bảng này chia theo giá trị **thực đo**. Với mọi mô hình có R² < 1, ngày thực đo thấp nhất gần như chắc chắn bị dự đoán cao hơn, và ngày thực đo cao nhất bị dự đoán thấp hơn (regression to the mean). Vì vậy bảng có ích cho bài toán cảnh báo (những ngày tệ nhất thường bị dự đoán thấp), nhưng **không** cho biết mô hình có co dự đoán về giữa hay không; câu hỏi đó là của mục 5.2.

| level | pm25_from | pm25_to | days | mean_residual_pct | mae_ug |
|---|---|---|---|---|---|
| 1 | 5.5 | 23.5 | 439 | -26.2 | 7.4 |
| 2 | 23.5 | 32.0 | 438 | -5.3 | 6.8 |
| 3 | 32.0 | 42.4 | 439 | 4.7 | 8.8 |
| 4 | 42.5 | 62.5 | 437 | 13.2 | 12.1 |
| 5 | 62.5 | 177.7 | 438 | 20.6 | 20.4 |

### 5.2 Calibration: theo mức dự đoán (E6, làm sau mọi kết quả trên)

Chia theo ngũ phân vị của giá trị **dự đoán**. Mô hình hiệu chuẩn tốt thì phần dư trung bình gần 0 ở mọi nhóm, và độ dốc của ln thực đo theo ln dự đoán gần 1 (dưới 1: dự đoán dàn quá rộng; trên 1: dự đoán bị co về giữa).

| model | level | predicted_from | predicted_to | days | mean_residual_pct | mae_ug |
|---|---|---|---|---|---|---|
| M2 | 1 | 10.9 | 25.2 | 439 | 8.6 | 7.1 |
| M2 | 2 | 25.2 | 31.5 | 438 | -1.1 | 8.6 |
| M2 | 3 | 31.6 | 40.2 | 438 | -3.6 | 9.0 |
| M2 | 4 | 40.2 | 58.7 | 438 | -1.2 | 12.6 |
| M2 | 5 | 58.7 | 147.9 | 438 | -2.4 | 18.0 |
| ridge | 1 | 4.3 | 26.3 | 439 | 9.1 | 6.5 |
| ridge | 2 | 26.3 | 32.3 | 438 | -3.2 | 9.1 |
| ridge | 3 | 32.3 | 40.5 | 438 | -2.0 | 10.4 |
| ridge | 4 | 40.5 | 55.9 | 438 | -1.9 | 13.3 |
| ridge | 5 | 55.9 | 147.3 | 438 | 3.6 | 20.0 |

| model | days | slope | ci_low | ci_high | reading |
|---|---|---|---|---|---|
| M2 | 2191 | 0.935 | 0.891 | 0.977 | spread too far |
| ridge | 2191 | 0.954 | 0.910 | 1.002 | calibrated |

### 5.3 Theo mùa

| season | days | r2_M2 | mean_residual_pct | mae_ug |
|---|---|---|---|---|
| winter | 506 | 0.706 | 0.079 | 14.918 |
| spring | 355 | 0.452 | 2.523 | 10.568 |
| summer | 683 | 0.250 | -0.091 | 7.767 |
| autumn | 647 | 0.585 | -1.482 | 11.864 |

### 5.4 Theo năm

| year | days | r2_M2 | mean_residual_pct | mae_ug |
|---|---|---|---|---|
| 2016 | 293 | 0.305 | 24.860 | 14.533 |
| 2017 | 269 | 0.465 | -16.908 | 11.764 |
| 2018 | 228 | 0.612 | -10.099 | 11.418 |
| 2019 | 191 | 0.587 | 12.402 | 13.611 |
| 2020 | 316 | 0.637 | 5.643 | 8.695 |
| 2021 | 202 | 0.565 | -17.118 | 12.128 |
| 2022 | 115 | 0.642 | 2.724 | 10.994 |
| 2023 | 219 | 0.524 | -1.274 | 8.723 |
| 2024 | 280 | 0.588 | 5.888 | 8.686 |
| 2025 | 78 | 0.650 | -12.090 | 10.915 |

### 5.5 10 ngày sai nhiều nhất

| date | observed_ug | predicted_ug | residual_pct | season | rain_mm | wind_speed | blh_night | fires_upwind |
|---|---|---|---|---|---|---|---|---|
| 2016-06-19 | 68.1 | 17.1 | 299.2 | summer | 0.1 | 3.2 | 270.7 | 0.0 |
| 2017-07-06 | 8.5 | 28.2 | -69.8 | summer | 8.1 | 1.3 | 72.9 | 1.0 |
| 2019-01-09 | 5.9 | 19.5 | -69.7 | winter | 7.3 | 2.1 | 322.9 | 0.0 |
| 2017-08-24 | 7.2 | 23.5 | -69.6 | summer | 31.8 | 2.5 | 272.1 | 0.0 |
| 2017-10-18 | 10.4 | 33.9 | -69.4 | autumn | 3.9 | 2.6 | 599.3 | 0.0 |
| 2016-08-30 | 76.8 | 24.7 | 211.0 | summer | 1.2 | 1.5 | 65.7 | 0.0 |
| 2017-10-17 | 8.3 | 25.0 | -66.9 | autumn | 0.3 | 2.8 | 667.1 | 0.0 |
| 2019-12-20 | 71.5 | 24.8 | 188.5 | winter | 1.4 | 2.0 | 277.9 | 3.0 |
| 2017-07-14 | 8.7 | 24.7 | -64.8 | summer | 5.1 | 1.4 | 185.7 | 2.0 |
| 2016-03-29 | 118.2 | 41.8 | 182.5 | spring | 0.1 | 2.4 | 295.0 | 0.0 |

Tự tương quan bậc 1 của phần dư: **0.53** trên 2,008 cặp ngày liền nhau được chấm.

![Đánh giá bổ sung](figures/deweathering_eval.png)

Hình, bên phải: mùa đông 2016–17 (01/12/2016 – 28/02/2017), mùa đông có nhiều ngày được chấm nhất (71 ngày), chọn chỉ theo số ngày.

## 6. Giới hạn khi đọc

- **Làm sau khi đã thấy kết quả DW.** Lưới tham số nhỏ, chọn sau khi biết điểm của mô hình cố định; chỉ thử một vùng hẹp quanh cấu hình của DW.
- **Nested CV đo cả quy trình "tinh chỉnh rồi học"**, không đo một bộ tham số; tham số được chọn có thể khác giữa các năm.
- **MAE theo µg/m³** dùng exp(ln dự đoán), tức gần trung vị dự đoán; so với giá trị trung bình thì dự đoán này thiên thấp.
- **CI không gồm độ bất định của việc học mô hình** (như DW). Một trạm; QC các năm cũ yếu hơn (data card 5.26).
