# So hai phương pháp trên đợt không có sự kiện: ghép theo nhóm và phần dư deweathering

> File **sinh tự động** bởi `src/aqp/analysis/method_check.py` (`aqp analysis method-check`); đừng sửa tay. Cách tính chốt trong `docs/problem.md` mục 2.1 ("MC") trước khi tính. Làm **sau** Q4, Q4M và deweathering; không đổi phán quyết nào.

Trạm Đại sứ quán, 5 năm của Q4M. Mỗi đợt 9 ngày: `m` = ước lượng ghép, `w` = phần dư trung bình của deweathering trên **đúng các ngày ghép được** (thang log). Trên đợt placebo, sự thật là 0, nên mọi giá trị khác 0 là sai số.

## 1. Kết luận

- **Cấy tác động không phân biệt được hai phương pháp:** cấy -20 % vào mọi đợt thì cả hai dịch đúng ln(1 -0.20) (sai lệch lớn nhất 1.7e-16), vì cả hai không dùng PM2.5 của chính đợt làm mốc.
- **Ở thời điểm Tết, deweathering có RMSE thấp hơn** (ghép 0.224, deweathering 0.143 trên thang log). Độ lệch trung bình: ghép -0.9 %, deweathering -6.6 %. Tương quan giữa hai phương pháp: 0.11.
- **Khoảng cách ở Tết:** ghép +4.4 %, deweathering -9.5 % (trên cùng các ngày ghép được), khoảng cách +0.143 (log). Đợt thường cùng thời điểm trong năm cho khoảng cách trung vị +0.064 (95 %: -0.129 đến +0.225); 18.8 % số lần rút ≥ khoảng cách ở Tết → **khoảng cách ở Tết là mức thường gặp ở thời điểm này trong năm, không phải dấu hiệu riêng của Tết**.
- Năm nào cũng có ít nhất 5 đợt gần Tết (tâm đợt cách mùng 1 ≤ 21 ngày).
- **Phần dư deweathering có mức nền riêng từng năm:** trung bình `w` trên các đợt xa Tết từ -0.105 đến +0.150 (log) tùy năm (bảng mục 4), vì mô hình không học năm đang đoán; ghép chỉ so trong ±42 ngày nên trung bình `m` chỉ từ +0.014 đến +0.067. Vì vậy phần dư Tết của deweathering nên đọc so với các đợt cùng năm, không đọc thẳng như một mức thay đổi.
- Kiểm tra dữ liệu: ln PM2.5 của hai bảng lệch nhau tối đa 0.0e+00 trên các ngày chung.

## 2. Sai số trên đợt placebo (sự thật = 0)

| periods | method | n | mean_pct | sd_log | rmse_log | corr_m_w |
| --- | --- | --- | --- | --- | --- | --- |
| all placebo periods | matching | 726 | 2.28 | 0.234 | 0.235 | 0.309 |
| all placebo periods | deweathering | 726 | 2.02 | 0.209 | 0.21 | 0.309 |
| near Tet | matching | 90 | -0.904 | 0.226 | 0.224 | 0.106 |
| near Tet | deweathering | 90 | -6.61 | 0.126 | 0.143 | 0.106 |

## 3. Tết thật (cùng cách tính)

| year | matched | w_days | m | w | g | matching_pct | deweathering_pct |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2017 | 7 | 7 | -0.0598 | -0.427 | 0.367 | -5.81 | -34.7 |
| 2019 | 7 | 7 | -0.0334 | -0.202 | 0.169 | -3.28 | -18.3 |
| 2020 | 4 | 4 | 0.0414 | 0.167 | -0.126 | 4.22 | 18.2 |
| 2024 | 7 | 7 | 0.0667 | 0.16 | -0.0929 | 6.89 | 17.3 |
| 2025 | 7 | 7 | 0.202 | -0.196 | 0.398 | 22.4 | -17.8 |

## 4. Từng năm (đợt placebo)

| year | near_tet | periods | m_mean | w_mean | g_mean |
| --- | --- | --- | --- | --- | --- |
| 2017 | False | 143 | 0.0142 | 0.0657 | -0.0515 |
| 2017 | True | 19 | 0.0499 | -0.162 | 0.212 |
| 2019 | False | 131 | 0.0188 | -0.105 | 0.124 |
| 2019 | True | 16 | 0.00184 | -0.0976 | 0.0994 |
| 2020 | False | 155 | 0.0148 | 0.15 | -0.135 |
| 2020 | True | 17 | -0.0178 | -0.0105 | -0.00726 |
| 2024 | False | 101 | 0.0671 | 0.0684 | -0.00135 |
| 2024 | True | 19 | -0.147 | 0.00782 | -0.155 |
| 2025 | False | 106 | 0.034 | -0.0471 | 0.0811 |
| 2025 | True | 19 | 0.0683 | -0.0781 | 0.146 |

## 5. Kiểm tra cấy tác động

| method | delta_pct | periods | max_abs_error | same_matched_days |
| --- | --- | --- | --- | --- |
| matching | -20 | 731 | 1.67e-16 | True |
| deweathering | -20 | 731 | 1.11e-16 | True |

## 6. Giới hạn khi đọc

- **Các đợt chồng nhau** (bắt đầu cách nhau một ngày), nên số đợt không phải số quan sát độc lập; phần 1 là mô tả, không phải kiểm định đã hiệu chỉnh.
- **Đợt gần Tết không chứa chính kỳ Tết và 7 ngày trước đó**, nên phần lớn nằm sau Tết hoặc trước khoảng loại trừ.
- **RMSE thấp hơn trên đợt thường không chứng minh phương pháp đó đúng ở Tết:** nó chỉ nói sai số khi không có sự kiện. Một phương pháp vẫn có thể phản ứng khác với chính Tết (ví dụ ngày đối chứng của Tết bị ảnh hưởng bởi giao thông trước và sau Tết).
