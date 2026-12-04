# CK: sáu ngày sạch đơn lẻ ở Đại sứ quán so với CAMS EAC4; số trước và sau Q11

> File **sinh tự động** bởi `src/aqp/analysis/clean_days_check.py`; đừng sửa tay. Cách tính chốt trong `docs/problem.md` mục 2.1 ("CK") trước khi tải CAMS của các cửa sổ này. Kiểm tra dữ liệu làm sau mọi kết quả; **không đổi quy tắc QC nào**.

## 1. Sáu ngày sạch đơn lẻ

Mỗi ngày ± 21 ngày. `ratio` = trạm / EAC4 trong ngày; `R` = ratio / trung vị ratio của các ngày khác trong cửa sổ; `E` = EAC4 của ngày / trung vị EAC4 các ngày đó (E nhỏ nghĩa là chính CAMS cũng thấy ngày sạch). Cách đọc (chốt trước): R ≤ 0,2 và thấp nhất cửa sổ → "like the Q11 errors"; 0,2 < R ≤ 0,5 → "unusually low, unclear"; R > 0,5 → "agrees with CAMS, most likely real". Ba chuỗi Q11 có R khoảng 0,05–0,2 (data card 5.29).

| date | station_ug | eac4_ug | rain_mm | ratio | reference_days | reference_ratio_median | R | share_of_window_lower | lowest_in_window | E | reading |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2017-07-06 | 8.50 | 62.20 | 8.10 | 0.14 | 32 | 0.33 | 0.41 | 0.00 | True | 1.30 | unusually low, unclear |
| 2017-07-14 | 8.69 | 51.67 | 5.10 | 0.17 | 25 | 0.33 | 0.51 | 0.00 | True | 1.17 | agrees with CAMS, most likely real |
| 2017-08-24 | 7.15 | 60.83 | 31.80 | 0.12 | 31 | 0.31 | 0.37 | 0.00 | True | 0.84 | unusually low, unclear |
| 2017-10-17 | 8.28 | 57.00 | 0.30 | 0.15 | 37 | 0.33 | 0.44 | 0.05 | False | 0.43 | unusually low, unclear |
| 2017-10-18 | 10.40 | 68.38 | 3.90 | 0.15 | 36 | 0.34 | 0.45 | 0.03 | False | 0.50 | unusually low, unclear |
| 2019-01-09 | 5.91 | 100.01 | 7.30 | 0.06 | 39 | 0.31 | 0.19 | 0.00 | True | 0.65 | like the Q11 errors |

## 2. Số trước và sau Q11

Trước = commit `7c511a8` (bản sao ở `reports/clean_days_check/q11_before/`); sau = bảng hiện tại. 56 dòng so sánh, 18 dòng đổi số, 0 dòng đổi phán quyết, 0 dòng đổi trạng thái FDR. Chỉ in các dòng đổi số; đủ ở `reports/clean_days_check/before_after_q11.csv`.

| table | item | estimate_before | estimate_after | ci_before | ci_after | verdict_before | verdict_after |
| --- | --- | --- | --- | --- | --- | --- | --- |
| all_tests | DW D1_weather_beats_month_means us_embassy primary | 0.34 | 0.38 | 0.279 … 0.4 | 0.323 … 0.438 | supported | supported |
| all_tests | DW D2_accumulation_and_inversion_help us_embassy primary | 0.14 | 0.15 | 0.112 … 0.18 | 0.124 … 0.186 | supported | supported |
| all_tests | Q4M diff (adjusted - raw) us_embassy secondary | 0.11 | 0.11 | -0.0432 … 0.284 | -0.0415 … 0.285 | not supported | not supported |
| all_tests | Q4M effect us_embassy primary | 4.43 | 4.43 | -17.8 … 28.9 | -16.6 … 25.2 | not supported | not supported |
| deweathering | R2_cv M1 (2198 -> 2191 days) | 0.34 | 0.38 | 0.279 … 0.4 | 0.323 … 0.438 | — | — |
| deweathering | R2_cv M2 (2198 -> 2191 days) | 0.49 | 0.54 | 0.418 … 0.544 | 0.487 … 0.581 | — | — |
| deweathering | R2_cv M2_without_accumulation (2198 -> 2191 days) | 0.43 | 0.46 | 0.362 … 0.482 | 0.403 … 0.509 | — | — |
| deweathering | R2_cv M2_without_inversion_proxies (2198 -> 2191 days) | 0.46 | 0.51 | 0.389 … 0.517 | 0.461 … 0.561 | — | — |
| deweathering | R2_cv ridge (2198 -> 2191 days) | 0.46 | 0.49 | 0.407 … 0.514 | 0.442 … 0.535 | — | — |
| q4m | Tết main | 4.43 | 4.43 | -17.8 … 28.9 | -16.6 … 25.2 | not supported | not supported |
| q4m | Tết a_unseen_years | -1.71 | -1.71 | -28.4 … 37.1 | -26.9 … 28.7 | not supported | not supported |
| q4m | Tết b_without_2020 | 4.48 | 4.48 | -20.4 … 33.1 | -18.8 … 27.4 | not supported | not supported |
| q4m | Tết c_without_2025 | 0.37 | 0.37 | -23.5 … 30.1 | -22.2 … 24.2 | not supported | not supported |
| q4m | Tết d_with_partial_years | 3.22 | 3.22 | -17.3 … 21.8 | -16.8 … 20.4 | not supported | not supported |
| q4m | Tết e_window_21 | 1.98 | 1.98 | -21.9 … 30.9 | -19.4 … 24.5 | not supported | not supported |
| q4m | Tết f_no_fire_key | -3.45 | -3.45 | -24 … 18.7 | -23.5 … 16.8 | not supported | not supported |
| q4m | Tết g_qc_ok | 4.48 | 4.48 | -17.7 … 29.4 | -16.4 … 25.1 | not supported | not supported |
| q4m | Tết h_steady_wind | 6.88 | 6.88 | -16.3 … 33.4 | -15.1 … 30.1 | not supported | not supported |

## 3. Giới hạn khi đọc

- **CAMS EAC4 là mô hình**, không phải số đo; ở các cửa sổ đã kiểm, EAC4 thường cao hơn trạm (tỷ số trung vị khoảng 0,3–0,5), nên chỉ so với mức thường lệ của cùng cửa sổ.
- **Ô lưới khoảng 80 km**, không bắt được mưa rào cục bộ làm sạch không khí trong vài giờ ở trạm.
