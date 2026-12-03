# Q4M: Tết nhiều năm ở trạm Đại sứ quán

> File **sinh tự động** bởi `src/aqp/analysis/q4m_tet_years.py`; đừng sửa tay. Cách tính chốt trong `docs/problem.md` mục 2.1 ("Q4M") trước khi xem PM2.5 của 2016–2022. Đây là phân tích **làm sau Q4**, không thay phán quyết của Q4.

Một trạm (Đại sứ quán), nên kết quả nói về khu vực quanh trạm, không phải cả Hà Nội. Kỳ Tết = mùng 1 ± 4 ngày, bỏ mùng 1. `effect` = PM2.5 kỳ Tết so với ngày thường cùng nhóm thời tiết và mức cháy (%), trung bình các năm, mỗi năm trọng số bằng nhau. CI 95 % bằng placebo theo thời gian, 10,000 lần rút.

## 1. Độ chính xác (bước 1, tính trước khi xem kỳ Tết)

| year | matched_tet_days | placebos | q2_5_pct | median_pct | q97_5_pct | smallest_detectable_drop_pct |
| --- | --- | --- | --- | --- | --- | --- |
| 2017 | 7 | 162 | -16.56 | 2.29 | 25.17 | 16.56 |
| 2019 | 7 | 147 | -16.56 | 2.29 | 25.17 | 16.56 |
| 2020 | 4 | 172 | -16.56 | 2.29 | 25.17 | 16.56 |
| 2024 | 7 | 120 | -16.56 | 2.29 | 25.17 | 16.56 |
| 2025 | 7 | 125 | -16.56 | 2.29 | 25.17 | 16.56 |

## 2. Kết quả

Phán quyết đã đăng ký là dòng `main`. `diff` = (sau ghép − so thô) trên thang log, như Q4(b).

**Nhãn kết luận** (dùng chung cho mọi câu hỏi, `src/aqp/analysis/verdicts.py`): `supported` = cả CI và ước lượng nằm về phía giả thuyết; `not supported` = CI chứa 0 (không đủ bằng chứng, **không** có nghĩa là giả thuyết sai); `contradicted` = cả CI nằm về phía ngược lại. Tiêu chí chỉ dựa trên điểm ước lượng: `consistent` / `inconsistent`. Ngưỡng quyết định giữ nguyên như đã đăng ký; nhãn cũ "hypothesis rejected" được tách thành `not supported` và `contradicted` (2026-12-02).

| variant | years | effect | ci_low | ci_high | raw_effect | diff | diff_ci_low | diff_ci_high | verdict | note |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| main | 2017 2019 2020 2024 2025 | 4.43 | -16.57 | 25.16 | -6.56 | 0.11 | -0.04 | 0.28 | not supported |  |
| a_unseen_years | 2017 2019 2020 | -1.71 | -26.90 | 28.67 | -1.45 | -0.00 | -0.25 | 0.25 | not supported |  |
| b_without_2020 | 2017 2019 2024 2025 | 4.48 | -18.84 | 27.44 | -3.46 | 0.08 | -0.09 | 0.28 | not supported |  |
| c_without_2025 | 2017 2019 2020 2024 | 0.37 | -22.24 | 24.18 | -3.29 | 0.04 | -0.16 | 0.23 | not supported |  |
| d_with_partial_years | 2017 2018 2019 2020 2023 2024 2025 | 3.22 | -16.80 | 20.44 | -3.43 | 0.07 | -0.08 | 0.23 | not supported |  |
| e_window_21 | 2017 2019 2020 2024 2025 | 1.98 | -19.42 | 24.49 | -10.57 | 0.13 | -0.06 | 0.35 | not supported |  |
| f_no_fire_key | 2017 2019 2020 2024 2025 | -3.45 | -23.50 | 16.80 | -7.92 | 0.05 | -0.08 | 0.19 | not supported |  |
| g_qc_ok | 2017 2019 2020 2024 2025 | 4.48 | -16.41 | 25.10 | -6.39 | 0.11 | -0.04 | 0.28 | not supported |  |
| h_steady_wind | 2017 2019 2020 2024 2025 | 6.88 | -15.07 | 30.07 | -1.73 | 0.08 | -0.06 | 0.24 | not supported |  |

**Tiêu chí thành công 1.6.2** (kết luận không đổi chiều khi đổi tầng trạm, mức QC, cách chia nhóm thời tiết; mọi phương án cùng dấu với phương án chính). Dấu của một ước lượng có CI chứa 0 có thể chỉ là nhiễu.

- effect: **không đạt** (đổi dấu: a_unseen_years f_no_fire_key); 6/8 phương án cùng dấu với phương án chính, 8 phương án có CI chứa 0.

Cận dưới của CI phương án chính cho biết mức **giảm lớn nhất** còn phù hợp với dữ liệu.

## 3. Từng năm (chỉ mô tả)

| variant | year | matched | placebos | effect | raw_effect |
| --- | --- | --- | --- | --- | --- |
| main | 2017 | 7 | 162 | -5.81 | 22.11 |
| main | 2019 | 7 | 147 | -3.28 | -4.41 |
| main | 2020 | 4 | 172 | 4.22 | -18.00 |
| main | 2024 | 7 | 120 | 6.89 | -8.61 |
| main | 2025 | 7 | 125 | 22.39 | -18.57 |
| a_unseen_years | 2017 | 7 | 162 | -5.81 | 22.11 |
| a_unseen_years | 2019 | 7 | 147 | -3.28 | -4.41 |
| a_unseen_years | 2020 | 4 | 172 | 4.22 | -18.00 |
| b_without_2020 | 2017 | 7 | 162 | -5.81 | 22.11 |
| b_without_2020 | 2019 | 7 | 147 | -3.28 | -4.41 |
| b_without_2020 | 2024 | 7 | 120 | 6.89 | -8.61 |
| b_without_2020 | 2025 | 7 | 125 | 22.39 | -18.57 |
| c_without_2025 | 2017 | 7 | 162 | -5.81 | 22.11 |
| c_without_2025 | 2019 | 7 | 147 | -3.28 | -4.41 |
| c_without_2025 | 2020 | 4 | 172 | 4.22 | -18.00 |
| c_without_2025 | 2024 | 7 | 120 | 6.89 | -8.61 |
| d_with_partial_years | 2017 | 7 | 162 | -5.81 | 22.11 |
| d_with_partial_years | 2018 | 6 | 100 | -7.37 | -1.97 |
| d_with_partial_years | 2019 | 7 | 147 | -3.28 | -4.41 |
| d_with_partial_years | 2020 | 4 | 172 | 4.22 | -18.00 |
| d_with_partial_years | 2023 | 3 | 75 | 8.53 | 12.20 |
| d_with_partial_years | 2024 | 7 | 120 | 6.89 | -8.61 |
| d_with_partial_years | 2025 | 7 | 125 | 22.39 | -18.57 |
| e_window_21 | 2017 | 5 | 147 | -16.51 | 10.00 |
| e_window_21 | 2019 | 7 | 100 | -9.01 | -6.42 |
| e_window_21 | 2020 | 4 | 154 | 2.91 | -4.37 |
| e_window_21 | 2024 | 3 | 120 | 24.87 | -7.34 |
| e_window_21 | 2025 | 5 | 110 | 13.02 | -37.30 |
| f_no_fire_key | 2017 | 8 | 171 | 6.34 | 33.36 |
| f_no_fire_key | 2019 | 8 | 158 | -10.36 | -4.80 |
| f_no_fire_key | 2020 | 7 | 165 | -21.60 | -26.81 |
| f_no_fire_key | 2024 | 8 | 139 | -1.28 | -5.36 |
| f_no_fire_key | 2025 | 8 | 136 | 13.74 | -24.75 |
| g_qc_ok | 2017 | 7 | 162 | -5.81 | 22.11 |
| g_qc_ok | 2019 | 7 | 147 | -3.08 | -3.65 |
| g_qc_ok | 2020 | 4 | 172 | 4.22 | -17.89 |
| g_qc_ok | 2024 | 7 | 120 | 6.89 | -8.61 |
| g_qc_ok | 2025 | 7 | 125 | 22.39 | -18.57 |
| h_steady_wind | 2017 | 7 | 144 | 3.04 | 33.14 |
| h_steady_wind | 2019 | 7 | 133 | -2.22 | -2.67 |
| h_steady_wind | 2020 | 4 | 172 | 5.80 | -13.12 |
| h_steady_wind | 2024 | 7 | 118 | 6.89 | -5.63 |
| h_steady_wind | 2025 | 7 | 94 | 22.39 | -13.76 |

## 4. Giới hạn khi đọc

- **Một trạm.** QC dữ liệu cũ yếu hơn khung nghiên cứu (data card 5.26).
- **Năm 2024, 2025 đã từng được xem** (Q1 calendar, Q4); sensitivity (a) chỉ dùng các năm chưa xem.
- **Kỳ Tết cố định ± 4 ngày**, không theo lịch nghỉ chính thức từng năm; ngày nghỉ chính thức ngoài khoảng này có thể lọt vào ngày đối chứng.
- **CI giả định sai số giữa các năm độc lập.**
- **Ghép theo nhóm thô** (2 mức): các năm có thể vẫn lệch trong cùng nhóm, như Q4 đã thấy.
