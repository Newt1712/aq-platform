# So hai phương pháp trên đợt không có sự kiện: ghép theo nhóm và phần dư deweathering

> File **sinh tự động** bởi `src/aqp/analysis/method_check.py` (`aqp analysis method-check`); đừng sửa tay. Cách tính chốt trong `docs/problem.md` mục 2.1 ("MC") trước khi tính. Làm **sau** Q4, Q4M và deweathering; không đổi phán quyết nào.

Trạm Đại sứ quán, 5 năm của Q4M. Mỗi đợt 9 ngày: `m` = ước lượng ghép, `w` = phần dư trung bình của deweathering trên **đúng các ngày ghép được** (thang log). Trên đợt placebo, sự thật là 0, nên mọi giá trị khác 0 là sai số.

## 1. Kết luận

- **Cấy tác động không phân biệt được hai phương pháp:** cấy -20 % vào mọi đợt thì cả hai dịch đúng ln(1 -0.20) (sai lệch lớn nhất 2.8e-16), vì cả hai không dùng PM2.5 của chính đợt làm mốc.
- **Ở thời điểm Tết, deweathering có RMSE thấp hơn** (ghép 0.225, deweathering 0.144 trên thang log). Độ lệch trung bình: ghép +0.2 %, deweathering -4.4 %. Tương quan giữa hai phương pháp: -0.06.
- **Khoảng cách ở Tết:** ghép +4.4 %, deweathering -6.3 % (trên cùng các ngày ghép được), khoảng cách +0.109 (log). Đợt thường cùng thời điểm trong năm cho khoảng cách trung vị +0.055 (95 %: -0.156 đến +0.218); 28.5 % số lần rút ≥ khoảng cách ở Tết → **khoảng cách ở Tết là mức thường gặp ở thời điểm này trong năm, không phải dấu hiệu riêng của Tết**.
- Năm nào cũng có ít nhất 5 đợt gần Tết (tâm đợt cách mùng 1 ≤ 21 ngày).
- **Phần dư deweathering có mức nền riêng từng năm:** trung bình `w` trên các đợt xa Tết từ -0.157 đến +0.176 (log) tùy năm (bảng mục 4), vì mô hình không học năm đang đoán; ghép chỉ so trong ±42 ngày nên trung bình `m` chỉ từ +0.013 đến +0.067. Vì vậy phần dư Tết của deweathering nên đọc so với các đợt cùng năm, không đọc thẳng như một mức thay đổi.
- Kiểm tra dữ liệu: ln PM2.5 của hai bảng lệch nhau tối đa 0.0e+00 trên các ngày chung.

## 2. Sai số trên đợt placebo (sự thật = 0)

| periods | method | n | mean_pct | sd_log | rmse_log | corr_m_w |
| --- | --- | --- | --- | --- | --- | --- |
| all placebo periods | matching | 729 | 2.31 | 0.256 | 0.257 | 0.368 |
| all placebo periods | deweathering | 729 | 3.25 | 0.231 | 0.233 | 0.368 |
| near Tet | matching | 90 | 0.154 | 0.226 | 0.225 | -0.0622 |
| near Tet | deweathering | 90 | -4.42 | 0.138 | 0.144 | -0.0622 |

## 3. Tết thật (cùng cách tính)

| year | matched | w_days | m | w | g | matching_pct | deweathering_pct |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2017 | 7 | 7 | -0.0598 | -0.392 | 0.332 | -5.81 | -32.4 |
| 2019 | 7 | 7 | -0.0334 | -0.122 | 0.0886 | -3.28 | -11.5 |
| 2020 | 4 | 4 | 0.0414 | 0.22 | -0.179 | 4.22 | 24.6 |
| 2024 | 7 | 7 | 0.0667 | 0.164 | -0.0971 | 6.89 | 17.8 |
| 2025 | 7 | 7 | 0.202 | -0.197 | 0.399 | 22.4 | -17.9 |

## 4. Từng năm (đợt placebo)

| year | near_tet | periods | m_mean | w_mean | g_mean |
| --- | --- | --- | --- | --- | --- |
| 2017 | False | 143 | 0.0142 | 0.0985 | -0.0843 |
| 2017 | True | 19 | 0.0499 | -0.174 | 0.224 |
| 2019 | False | 134 | 0.0133 | -0.157 | 0.17 |
| 2019 | True | 16 | 0.0615 | -0.0479 | 0.109 |
| 2020 | False | 155 | 0.0148 | 0.176 | -0.161 |
| 2020 | True | 17 | -0.0178 | -0.0124 | -0.0054 |
| 2024 | False | 101 | 0.0671 | 0.13 | -0.0625 |
| 2024 | True | 19 | -0.147 | 0.0818 | -0.229 |
| 2025 | False | 106 | 0.034 | -0.0564 | 0.0904 |
| 2025 | True | 19 | 0.0683 | -0.071 | 0.139 |

## 5. Kiểm tra cấy tác động

| method | delta_pct | periods | max_abs_error | same_matched_days |
| --- | --- | --- | --- | --- |
| matching | -20 | 734 | 2.78e-16 | True |
| deweathering | -20 | 734 | 1.67e-16 | True |

## 6. Giới hạn khi đọc

- **Các đợt chồng nhau** (bắt đầu cách nhau một ngày), nên số đợt không phải số quan sát độc lập; phần 1 là mô tả, không phải kiểm định đã hiệu chỉnh.
- **Đợt gần Tết không chứa chính kỳ Tết và 7 ngày trước đó**, nên phần lớn nằm sau Tết hoặc trước khoảng loại trừ.
- **RMSE thấp hơn trên đợt thường không chứng minh phương pháp đó đúng ở Tết:** nó chỉ nói sai số khi không có sự kiện. Một phương pháp vẫn có thể phản ứng khác với chính Tết (ví dụ ngày đối chứng của Tết bị ảnh hưởng bởi giao thông trước và sau Tết).
