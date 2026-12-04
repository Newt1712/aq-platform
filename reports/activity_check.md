# AC: hoạt động có giảm thật không (NO₂, CO trong các đợt của Q4)

> File **sinh tự động** bởi `src/aqp/analysis/activity_check.py`; đừng sửa tay. Cách tính chốt trong `docs/problem.md` mục 2.1 ("AC") trước khi tổng hợp bất kỳ giá trị NO₂, CO nào theo ngày. Kiểm tra **làm sau** mọi kết quả; không đổi phán quyết nào của Q4, không vào `all_tests`.

Mạng Hà Nội (Đại sứ quán không đo khí). Thủ tục đúng như phương án chính của Q4: cùng panel trạm, cùng khóa ghép, ±6 tuần, ≥ 3 ngày đối chứng, bỏ Giao thừa; CI 95 % bằng placebo (Tết, lễ) hoặc block bootstrap tuần (cuối tuần). Chỉ thay ln PM2.5 bằng ln NO₂ hoặc ln CO. `effect` = % thay đổi so với ngày đối chứng cùng nhóm thời tiết và mức cháy. NO₂ là chất chính (giao thông), CO là chất phụ (cũng từ đốt sinh khối).

## 1. Chất chỉ thị cạnh PM2.5 (phương án chính)

`pm25_effect`, `pm25_ci`: kết quả Q4 của mạng Hà Nội (`reports/q4/`), cùng panel, cùng thủ tục.

| period | tracer | matched | tracer_effect | ci_low | ci_high | reading | pm25_effect | pm25_ci |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Tết 2025 | NO2 | 32 | -11.4 | -31.2 | 40.2 | no tracer drop seen | 7.0 | -26.1 … 77.4 |
| Lễ 30/4/2024 | NO2 | 16 | -10.3 | -31.8 | 23.8 | no tracer drop seen | 19.7 | -30.5 … 100.9 |
| Tết 2025 | CO | 26 | -35.2 | -51.3 | -16.2 | tracer drop measured | 7.0 | -26.1 … 77.4 |
| Lễ 30/4/2024 | CO | 17 | 47.7 | 5.5 | 106.6 | tracer rise | 19.7 | -30.5 … 100.9 |
| Cuối tuần | NO2 | 541 | -2.4 | -7.1 | 4.1 | no tracer drop seen | -0.6 | -9.9 … 10.9 |
| Cuối tuần | CO | 543 | -9.0 | -15.5 | -1.5 | tracer drop measured | -0.6 | -9.9 … 10.9 |

Cách đọc (chốt trước): CI dưới 0 → "tracer drop measured"; chứa 0 → "no tracer drop seen"; trên 0 → "tracer rise". NO₂ giảm đo được mà PM2.5 không giảm → hoạt động có giảm nhưng PM2.5 không giảm theo tới mức phát hiện được. NO₂ không giảm → ở đợt đó Q4 không kiểm được giả thuyết về giảm hoạt động.

## 2. Tết và lễ, mọi phương án

| tracer | variant | event | panel_stations | matched | effect | ci_low | ci_high | raw_effect | placebos | reading |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| no2 | main | tet_2025 | 6 | 32 | -11.4 | -31.2 | 40.2 | -21.7 | 244 | no tracer drop seen |
| no2 | main | le_30_4_2024 | 9 | 16 | -10.3 | -31.8 | 23.8 | -9.3 | 308 | no tracer drop seen |
| no2 | qc_ok | tet_2025 | 6 | 32 | -11.4 | -31.2 | 40.2 | -21.7 | 244 | no tracer drop seen |
| no2 | qc_ok | le_30_4_2024 | 9 | 16 | -10.3 | -31.8 | 23.8 | -9.3 | 308 | no tracer drop seen |
| co | main | tet_2025 | 6 | 26 | -35.2 | -51.3 | -16.2 | -48.0 | 268 | tracer drop measured |
| co | main | le_30_4_2024 | 9 | 17 | 47.7 | 5.5 | 106.6 | 57.9 | 304 | tracer rise |
| co | qc_ok | tet_2025 | 6 | 26 | -35.2 | -51.3 | -16.2 | -48.0 | 268 | tracer drop measured |
| co | qc_ok | le_30_4_2024 | 9 | 17 | 47.7 | 5.5 | 106.6 | 57.9 | 304 | tracer rise |

## 3. Cuối tuần, mọi phương án

| tracer | variant | matched | matched_stations | effect | ci_low | ci_high | reading |
| --- | --- | --- | --- | --- | --- | --- | --- |
| no2 | main | 541 | 19 | -2.4 | -7.1 | 4.1 | no tracer drop seen |
| no2 | qc_ok | 532 | 18 | -2.5 | -7.1 | 4.0 | no tracer drop seen |
| co | main | 543 | 19 | -9.0 | -15.5 | -1.5 | tracer drop measured |
| co | qc_ok | 538 | 18 | -8.9 | -15.5 | -1.4 | tracer drop measured |

Ngày hợp lệ bị bỏ vì giá trị ≤ 0 (ln không xác định):

| tracer | variant | dropped_nonpositive |
| --- | --- | --- |
| no2 | main | 0 |
| no2 | qc_ok | 0 |
| co | main | 0 |
| co | qc_ok | 0 |

## 4. Giới hạn khi đọc

- **QC khí yếu hơn QC PM** (data card 5.14).
- **NO₂ cũng phụ thuộc thời tiết và quang hóa**; khóa ghép chỉ có 2 mức gió, 2 mức lớp biên, mưa và mức cháy.
- **Trạm gần đường** thì NO₂ chủ yếu phản ánh giao thông tại chỗ, không phải cả thành phố.
- Đây là kiểm tra điều kiện của thiết kế Q4, không phải kiểm định giả thuyết mới.
