# Data card — AQ Platform, tập dữ liệu Hà Nội

> **Trạng thái:** 2026-11-26. Mọi con số trong file này lấy từ bảng đã QC (`data/processed/hourly_qc.parquet`) hoặc từ file do pipeline sinh ra (`reports/`). Không có con số nào lọc tay từ dữ liệu thô.
> Khi chạy lại pipeline thì cập nhật file này trong cùng lần thay đổi, giống `docs/ARCHITECTURE.md`.

**Mục đích:** trả lời câu hỏi "PM2.5 ở Hà Nội do đâu?" (Q1–Q7, xem `docs/problem.md`): bao nhiêu phần do thời tiết, bao nhiêu do hoạt động con người (Tết), bao nhiêu từ khói cháy xuyên biên giới.
**Không dùng để:** đánh giá tác động chính sách, hay phân tích xu hướng nhiều năm (đã loại 2026-11-26, xem mục 5.3).

---

## 1. Các bộ dữ liệu

| Vai trò | Bộ dữ liệu | Nguồn gốc → nơi lấy | Phạm vi | Kích thước | Tải ngày (UTC) | Giấy phép | Module |
|---|---|---|---|---|---|---|---|
| **Biến kết quả** | PM2.5, PM10, NO₂, CO, O₃, SO₂ theo giờ | Mạng trạm Hà Nội (Sở TN&MT) + Đại sứ quán Mỹ → **OpenAQ** (kho S3 công khai) | 38 trạm chuẩn, 11/2022–10/2026 | 14.156 file, 44 MB | 2026-11-24 → 26 | Mạng Hà Nội: **không ghi** trong metadata OpenAQ (⚠️ mục 5.13); AirNow: US Public Domain | `ingest/openaq_locations.py`, `ingest/openaq_archive.py` |
| Thời tiết | ERA5, 10 biến theo giờ | ECMWF → Open-Meteo archive API | 38 trạm → **6 ô lưới** 0,25° | 98 MB | 2026-11-24 → 25 | CC BY 4.0 | `ingest/weather.py` → `transform/weather.py` (mục 3b) |
| Thời tiết (lấp lỗ) | ERA5 `boundary_layer_height` | ECMWF → **Copernicus CDS** | 20,5–21,5°N × 105,5–106,25°E, năm 2024 | ✅ 12/12 tháng, 8.784 giờ | 2026-11-24 → 27 | CC BY 4.0 (đã chấp nhận trên CDS) | `ingest/era5_blh_cds.py` → `transform/weather.py` |
| Điểm cháy | VIIRS S-NPP (375 m) + MODIS (1 km) | NASA FIRMS → area API | Khung 100–111°E × 16–26°N, 31/10/2022–31/10/2026 | 588 file, 103 MB; 1,06 triệu + 0,27 triệu điểm | 2026-11-24 | NASA open data (yêu cầu trích dẫn) | `ingest/firms_area.py` |
| Điểm cháy (đối chiếu) | File năm theo quốc gia: VN, Lào, TQ | NASA FIRMS | 2022–2025 | 25 file, 243 MB | 2026-11-24 | như trên | `ingest/firms_country.py` |
| Đối chiếu | CAMS global: PM2.5, PM10, NO₂, CO | ECMWF → Open-Meteo Air Quality | 1 ô lưới trung tâm Hà Nội | 1,6 MB, 35.088 giờ | 2026-11-24 | CC BY 4.0 | `ingest/cams.py` |
| Sự kiện | Tết 2023–2026 | Báo chí dẫn thông báo của Bộ Nội vụ | 4 kỳ nghỉ | `data/external/events.csv` | 2026-11-24 | — | lập tay, có cột nguồn |
| Ngưỡng | WHO 2021 (PM2.5, PM10, NO₂, CO; IT-1…IT-4 + AQG) | WHO AQG 2021, Table 0.1, tr. xvii (`references/9789240034228-eng.pdf`) | 29 dòng | `data/external/thresholds.csv` | 2026-11-24 | CC BY-NC-SA 3.0 IGO | lập tay, có cột nguồn |
| Vùng trạm | Nội thành / ngoại thành cho 38 trạm | Tên, địa chỉ trạm (OpenAQ) + tọa độ → quận/huyện **trước 1/7/2025**; 12 quận = nội thành (danh sách theo hiểu biết, chưa trích văn bản gốc). Kiểm chéo: mọi trạm nội thành cách Hồ Gươm ≤ 11,9 km, mọi trạm ngoại thành ≥ 13,2 km | 25 nội thành, 13 ngoại thành; tầng core PM2.5: 3 nội thành (gồm Đại sứ quán) + 6 ngoại thành | `data/external/station_zone.csv` | 2026-11-27 | — | lập tay, có cột nguồn; `verified=name_coords` (chưa đối chiếu bản đồ ranh giới) |
| Ngưỡng | QCVN 05:2023/BTNMT, Bảng 1 (PM2.5, PM10, NO₂, CO, O₃, SO₂; không lấy TSP vì không đo) | Văn bản QCVN 05:2023/BTNMT (ban hành kèm Thông tư 01/2023/TT-BTNMT ngày 13/3/2023), Bảng 1, tr. 4–5 (`references/QCVN_05_2023_BTNMT_Quy_chuan_ky_thuat_quoc_gia_ve_chat_luong_khong_khi.pdf`). ⚠️ Bản này để trống số Thông tư ở Lời nói đầu; giá trị PM2.5 đã khớp với các bản đăng tải công khai (kiểm 2026-11-27), các chất khác chưa đối chiếu được với bản Công báo | 15 dòng; đơn vị µg/Nm³ | `data/external/thresholds.csv` (cột `valid_from`, `valid_to`) | 2026-11-27 | Văn bản pháp luật | lập tay, có cột nguồn |

Đường dẫn module tính từ `src/aqp/`.

---

## 2. Lý do chọn nguồn: vì sao là OpenAQ (đã kiểm chứng 2026-11-26)

OpenAQ là **bên tổng hợp (aggregator)**, không phải nơi đo. Vì vậy đã kiểm tra các nguồn gốc trước khi chấp nhận nó:

| Nguồn | Kiểm tra | Kết quả |
|---|---|---|
| Kho AirNow của Bộ Ngoại giao Mỹ (nguồn gốc của trạm Đại sứ quán) | Gọi file lịch sử `dosairnowdata.org/dos/historical/Hanoi/...` | Không kết nối được; chương trình đã ngừng |
| Cổng `moitruongthudo.vn` (nguồn gốc của mạng trạm Hà Nội) | `robots.txt` cho phép; đọc API của cổng (`/api/site`, `/public/dailystat/<id>`) | Chỉ còn **3 trạm**; chỉ trả **30 ngày gần nhất**, không có tham số chọn ngày → **không có lịch sử** |
| API OpenAQ so với kho S3 | Số giờ PM2.5 trạm 2161292, tháng 10/2024 | Bằng nhau (734 = 734 / 744 giờ) |

**Kết luận:** với giai đoạn 2022–2025, OpenAQ là kho máy đọc được duy nhất còn giữ dữ liệu.

**Giới hạn đã đo:** với dữ liệu gần đây, OpenAQ kém hẳn nguồn gốc.
- Trạm Lưu Quang Vũ, 30 ngày đến 25/11/2026: cổng Hà Nội có 711/718 giờ, OpenAQ chỉ 35 giờ. Ở các giờ trùng nhau, giá trị giống hệt (r = 1,0, tỷ lệ 1,0).
- Tháng 10/2026: API có 144 giờ, kho S3 chỉ 72 giờ.

Như vậy phần lớn chỗ thiếu sau giữa 2025 là do **OpenAQ lấy về thiếu**, không phải do trạm ngừng đo.

**Chưa làm:** xin dữ liệu lịch sử chính thức từ Sở TN&MT Hà Nội; lưu trữ cổng Hà Nội hằng ngày.

---

## 3. Bảng biến kết quả: `data/processed/hourly_qc.parquet`

Một dòng là một trạm × một chất × một giờ UTC. Tổng **678.369 dòng, 38 trạm** (37 trạm mạng Hà Nội, 1 trạm Đại sứ quán).

| Cột | Ý nghĩa |
|---|---|
| `location_id`, `source` | ID trạm của OpenAQ; `hanoi_network` hoặc `us_embassy` |
| `parameter`, `unit` | `pm25`, `pm10`, `no2`, `co`, `o3`, `so2`; đơn vị µg/m³ |
| `utc`, `value` | Mốc giờ (UTC) và trung bình của các bản ghi hợp lệ trong giờ đó |
| `n_raw`, `n_expected` | Số bản ghi thực có và kỳ vọng trong giờ (quy tắc 75% của EPA, Q3) |
| `qc_level`, `qc_reasons` | `ok` / `suspect` / `invalid`; các quy tắc Q1–Q8 bị vi phạm. **Không xóa dòng nào** |

Phân tích chính dùng `qc_level != "invalid"`; sensitivity chỉ dùng `qc_level == "ok"`. Định nghĩa quy tắc và số dòng bị gắn cờ: `reports/data_quality.md`, `reports/qc/`.

| Chất | Số giờ | Dùng được | `ok` |
|---|---|---|---|
| PM2.5 | 169.385 | 92,8 % | 84,1 % |
| PM10 | 148.188 | 93,8 % | 82,3 % |
| NO₂ | 134.249 | 96,1 % | 96,1 % |
| CO | 135.475 | 97,2 % | 97,2 % |
| O₃ / SO₂ | 50.755 / 40.317 | 78,0 % / 83,3 % | 78,0 % / 83,3 % |

Số giờ PM2.5 dùng được theo nguồn và năm (UTC):

| Nguồn | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|
| `hanoi_network` | 0 | 0 | 86.679 | 34.676 | 19.235 |
| `us_embassy` | 1.447 | 5.639 | 7.218 | 2.265 | 0 |

---

## 3b. Bảng thời tiết: `data/processed/weather_hourly.parquet`

Sinh bởi `transform/weather.py` (`aqp transform weather`). Một dòng là một trạm × một giờ UTC trong khung nghiên cứu. Tổng **1.332.432 dòng** = 38 trạm × 35.064 giờ, nằm trong 6 ô ERA5. Ghép với `hourly_qc.parquet` theo khóa `location_id`, `utc`.

| Cột | Ý nghĩa |
|---|---|
| `location_id`, `utc` | Khóa, giống bảng số đo |
| `grid_lat`, `grid_lon` | Ô ERA5 0,25° của trạm |
| `temperature_2m` (°C), `relative_humidity_2m` (%), `dew_point_2m` (°C), `precipitation` (mm), `wind_speed_10m` (**m/s**), `wind_direction_10m` (°), `surface_pressure` (hPa), `boundary_layer_height` (m), `shortwave_radiation` (W/m²), `cloud_cover` (%) | Giá trị ERA5, giữ đơn vị gốc. Đơn vị được kiểm khi dựng bảng: tải lại với đơn vị khác thì dừng |
| `blh_source` | `open-meteo` (1.166.448 giờ) hoặc `cds` (165.984 giờ = 38 trạm × 4.368 giờ, tức toàn bộ 1–6/2024) |

- **Lớp biên:** Open-Meteo là nguồn chính. Chỉ những giờ Open-Meteo trống mới lấy giá trị CDS của **đúng ô ERA5 của trạm**. Không nội suy, không lấp gì khác. Bảng không còn ô trống nào.
- **Các trạm trong cùng một ô** chỉ lệch nhau do Open-Meteo hiệu chỉnh theo độ cao trạm (10–19 m): ≤ 0,1 °C, ≤ 1 % độ ẩm, ≤ 0,9 hPa. Gió, mưa, lớp biên, bức xạ, mây giống hệt nhau.
- **Gộp theo ngày** cho `docs/problem.md` 2.3 (gió trung bình ngày, mưa ≥ 1 mm, lớp biên trung bình 9–17 giờ VN) làm ở bước phân tích từ bảng này, theo ngày giờ VN như quy tắc D1 của `daily.parquet`.

---

## 4. Độ hợp lệ, độ đầy đủ và tầng trạm (`reports/data_capture.csv`)

Sinh bởi `profiling/capture.py` cho **giai đoạn chính 01/02/2024–01/02/2025** (giờ địa phương), giai đoạn có nhiều trạm nhất (14–19 trạm mỗi tháng).

| Chỉ số | Định nghĩa | PM2.5 (trung vị theo trạm, 29 trạm) |
|---|---|---|
| **Validity** | giờ dùng được / giờ có số đo | **100 %** |
| **Data capture** | giờ dùng được / mọi giờ trong giai đoạn | **36,8 %** |
| **Capture khi đang chạy** | giờ dùng được / số giờ từ lần đo đầu đến lần đo cuối của trạm | **50,2 %** |

So với chuẩn ngành (theo hiểu biết, chưa trích văn bản gốc):
- EU 2008/50/EC yêu cầu data capture ≥ 90% để báo cáo tuân thủ pháp lý: **0/29 trạm đạt**.
- EPA yêu cầu ≥ 75%: **6/29 trạm đạt**.

Data capture thấp chủ yếu vì **nhiều trạm chỉ chạy một phần năm**: 9 trạm chạy dưới 90 ngày.

**Tầng trạm**, quy định 2026-11-26, *trước khi phân tích*:

| Tầng | Tiêu chí | PM2.5 |
|---|---|---|
| **core** | chạy ≥ 300 ngày **và** data capture ≥ 70 % | **9 trạm**: 7441 (Đại sứ quán), 2161290 An Khánh, 2161292 Chi cục BVMT, 2161305 Liên Quan, 2161309 Pháp Vân, 2161311 Sài Sơn, 2161312 Sóc Sơn, 2161320 Vân Hà, 2161323 Xuân Mai |
| **extended** | mọi trạm; chỉ ngày hợp lệ (≥ 18 giờ dùng được, quy tắc 75 % EPA) vào thống kê theo ngày | 29 trạm |

PM10, NO₂, CO mỗi chất có 8 trạm core. Mọi kết quả chính phải chạy lại trên tầng core.
⚠️ Tầng core **lệch về ngoại thành**: 6/9 trạm ở ngoại thành, nên sensitivity trên tầng core đại diện cho ngoại thành nhiều hơn.

---

## 5. Giới hạn đã biết

| # | Giới hạn | Ảnh hưởng | Cách xử lý | Bằng chứng |
|---|---|---|---|---|
| 5.1 | Hai nguồn lệch có hệ thống: mạng trạm bằng 0,57–0,89 lần Đại sứ quán | Không nối thành một chuỗi | Phân tích trong từng nguồn, dùng thay đổi tương đối (%); nối chuỗi chỉ để sensitivity. ⚠️ Tỷ lệ tính **trước QC**, cần tính lại | đối chiếu cùng giờ 1/2024–3/2025 |
| 5.2 | Kho OpenAQ gần như trống năm 2022 trên toàn châu Á; Đại sứ quán 2023 chỉ có 5.639 giờ | Ít dữ liệu cho 2022–2023 | Giai đoạn chính 2/2024–1/2025 | `data/interim/s3_inventory_asia_summary.csv` |
| 5.3 | Sau giữa 2025 chỉ còn 2–4 trạm gửi dữ liệu lên OpenAQ (API ngày 26/11: 4 trạm chuẩn) | Không phân tích xu hướng, không đánh giá chính sách | Đã loại khỏi mục tiêu | mục 2 |
| 5.4 | Quanh Tết (±21 ngày, ≥ 80 % số ngày): 2023: 0 trạm, 2024: 1, 2025: 7, 2026: 2 | Q4 chỉ có 1–2 sự kiện | Đã chốt 2026-11-26: Q4 dùng Tết 2025 + nghỉ lễ 2024 + cuối tuần (`docs/problem.md` 1.5) | `daily.parquet` |
| 5.5 | ERA5: lớp biên (BLH) trống 1–6/2024 trên Open-Meteo | Q2, Q4 (Tết 2024) | ✅ **Đã giải quyết:** CDS khớp Open-Meteo trên 7–12/2024 (4.416 giờ × 6 ô): r = 0,99999, bias ≤ 0,06 m, chênh tuyệt đối trung bình 1,24 m, lớn nhất 2,5 m (Open-Meteo làm tròn 5 m); CDS lấp đúng 4.368 giờ/ô, không còn giờ nào thiếu (kiểm 2026-11-27). **Đã ghép** vào `weather_hourly.parquet` (mục 3b, cột `blh_source`) | `ingest/era5_blh_cds.py`, `transform/weather.py` |
| 5.6 | ERA5 ô 25 km: 38 trạm chỉ thuộc 6 ô, 28 trạm chung ô (21,0; 105,75). Trong cùng ô, trạm chỉ lệch do hiệu chỉnh độ cao của Open-Meteo (≤ 0,1 °C, ≤ 1 % độ ẩm, ≤ 0,9 hPa) | Không phân biệt được thời tiết giữa các trạm trong cùng ô | Coi thời tiết là chung cấp thành phố; chưa kiểm chứng bằng quan trắc mặt đất (ISD Nội Bài) | `data/raw/weather/manifest.csv`, `weather_hourly.parquet` |
| 5.7 | FIRMS: S-NPP không có điểm nào trong 3–5/11/2024, 10–12/3/2026, 28–30/4/2026 (MODIS vẫn có) | Ngày mất dữ liệu vệ tinh dễ bị đọc nhầm thành "0 đám cháy" | Quy tắc F4 trong `transform/fires.py` (2026-11-27): S-NPP = 0 và MODIS > 0 → `fire_days.snpp_missing`; số điểm cháy 24 giờ chạm ngày đó là NULL, không phải 0. Quét toàn bộ thấy **39 ngày** (kiểm tra mẫu trước đó chỉ thấy 9). Những ngày này MODIS có từ 1 đến 242 điểm, trong khi bình thường VIIRS bắt nhiều gấp 3–4 lần MODIS. Trong giai đoạn chính có 30/5–3/6, 10–15/7, 24–27/7/2024. Chưa bắt được trường hợp chỉ mất một lượt quét trong ngày | `data/processed/fire_days.parquet` |
| 5.8 | FIRMS: khung tọa độ gồm cả một phần Thái Lan và Myanmar (có chủ đích); bản SP đến 31/8/2026, NRT sau đó | Đổi cách cắt dữ liệu sẽ làm lệch số đếm | Một khung cố định cho mọi năm; cột nguồn nằm trong tên file | `ingest/firms_area.py` |
| 5.9 | CAMS là model; tương quan theo ngày với số đo r ≈ 0,65 (tính trước QC) | — | **Chỉ đối chiếu, không bao giờ dùng lấp chỗ trống** | `data/raw/cams/` |
| 5.10 | Ngày Tết lấy từ báo chí (nguồn thứ cấp) | Sai ngày nghỉ sẽ lệch Q4 | Cột `verified=secondary`; đối chiếu thông báo gốc của Bộ Nội vụ khi có | `data/external/events.csv` |
| 5.11 | Ngưỡng QCVN 05:2023 khác WHO ở ba điểm: (1) đơn vị **µg/Nm³** (25 °C, 760 mmHg, mục 1.3.10), còn OpenAQ báo µg/m³; (2) là **giới hạn tối đa**: mọi ngày vượt đều tính là vượt, không có số ngày vượt cho phép như mức 24 giờ của WHO (phân vị 99); (3) PM2.5 trung bình 24 giờ **đổi từ 50 xuống 45 µg/Nm³ từ 01/01/2026**, giữa khung nghiên cứu. QCVN **không** quy định tỷ lệ dữ liệu tối thiểu cho trung bình 24 giờ: quy tắc ≥ 18/24 giờ của dự án là quy ước EPA | Q6: đổi điều kiện nhiệt độ/áp suất chỉ lệch vài %, nên không quy đổi đơn vị; đếm ngày vượt theo ngưỡng có hiệu lực vào ngày đó; giai đoạn chính 2/2024–1/2025 dùng 50 | Đã có Bảng 1 (2026-11-27). Sensitivity: đếm lại cả khung theo 45 | mục 1, `thresholds.csv` |
| 5.12 | Mốc giờ của OpenAQ là đầu hay cuối giờ chưa kiểm; 2 trạm (2161292, 4946811) nghi lệch ±2 giờ | Chu kỳ ngày (Q1) có thể lệch 1–2 giờ | Kiểm bằng chu kỳ ngày của NO₂ ở bước EDA | chưa kiểm |
| 5.13 | Mạng trạm Hà Nội không ghi giấy phép trên OpenAQ | Rủi ro khi phân phối lại dữ liệu thô | Chỉ dùng cho nghiên cứu phi thương mại; ghi nguồn Sở TN&MT Hà Nội; không đăng lại dữ liệu thô | `locations_vn.json` |
| 5.14 | QC cho NO₂, CO, O₃, SO₂ mới có Q1, Q3 | Q5 dùng khí chưa qua QC đầy đủ | Bổ sung quy tắc cho khí trước khi phân tích Q5 | `reports/data_quality.md` |
| 5.15 | Lỗi chọn trạm đã sửa: bán kính 25 km từng bỏ sót 6 trạm chuẩn ngoại thành | Các con số tính trước 2026-11-26 dựa trên 25 trạm | Đã sửa và có test; các con số cũ phải tính lại | `tests/data/test_station_coverage.py` |

---

## 6. Dữ liệu × câu hỏi

● = cần cho câu trả lời chính · ○ = hỗ trợ, kiểm soát hoặc sensitivity

| Dữ liệu | Q1 Chu kỳ | Q2 Thời tiết | Q3 Cháy | Q4 Tết | Q5 Dấu vân tay | Q6 Vượt ngưỡng | Q7 Nội/ngoại thành |
|---|---|---|---|---|---|---|---|
| PM2.5 OpenAQ | ● | ● | ● | ● | ● | ● | ● |
| PM10 | | | ○ | | ● | ○ | ○ |
| NO₂, CO | ○ | | ○ | ○ | ● | | ○ |
| Metadata trạm, tầng trạm | ○ | | | ○ | ○ | ● (tầng core) | ● |
| ERA5 (không gồm BLH) | ○ | ● | ● (hướng gió) | ● | ○ | ○ | ○ |
| ERA5 BLH (Open-Meteo + CDS) | | ● | | ● | | | |
| FIRMS | | ○ | ● | ○ | ○ | | |
| `events.csv` | ○ | | | ● | | | |
| `thresholds.csv` | | | | | | ● | |
| CAMS | | ○ | | ○ | | | |

---

## 7. Chạy lại

Toàn bộ các bước: xem `README.md` (chạy trên máy hoặc bằng Docker).

```bash
aqp profile capture                                 # -> reports/data_capture.csv (mục 4)
aqp transform daily                                 # -> data/processed/daily.parquet (ngày hợp lệ ≥ 18/24 giờ)
docker compose run --rm pipeline profile capture         # cùng kết quả, trong container
```

## 8. Nhật ký

| Ngày | Thay đổi |
|---|---|
| 2026-11-26 | Tạo file. Thêm `profiling/capture.py` (validity, data capture, tầng trạm). Ghi bằng chứng chọn nguồn (mục 2) và 15 giới hạn đã biết |
| 2026-11-26 | CDS: hai job tải chạy trùng (bản cũ và bản sau tái cấu trúc) đã ghi đè `era5_blh_2024-04.nc` một lần. Nội dung không đổi (744/696/744/720/744 giờ cho tháng 1–5 đã kiểm), nhưng vi phạm nguyên tắc raw bất biến → thêm file lock, cấm ghi đè, gộp tháng 6–12 vào một yêu cầu. Thời điểm tải trong bảng nguồn tính theo mtime của file. |
| 2026-11-27 | Thêm `daily.parquet` (`transform/daily.py`) và `station_zone.csv`. Tính lại từ bảng đã QC: số ngày có ≥ 1 trạm PM2.5 hợp lệ là **1.248/1.461** (Đại sứ quán 689, mạng Hà Nội 903), thay cho 1.293 tính trên dữ liệu thô trước QC (kiểm tra khả thi); giai đoạn chính 351/366 ngày, trung vị 11 trạm/ngày. ⚠️ Tầng core chỉ có 2 trạm nội thành thuộc mạng Hà Nội (2161292, 2161309) → Q7 trên tầng core rất mỏng |
| 2026-11-27 | Thêm mục 3b: `weather_hourly.parquet` (`transform/weather.py`). Lớp biên 1–6/2024 lấy từ CDS theo đúng ô của trạm, ghi cột `blh_source`; bảng không còn ô trống. Đính chính: gió trong dữ liệu thô **đã là m/s** (`hourly_units`), không cần đổi từ km/h. `aqp ingest era5-blh --check` chạy lại được (trước cần `dask`) |
| 2026-11-27 | Có văn bản QCVN 05:2023 (Bảng 1): thêm 15 ngưỡng vào `thresholds.csv` và hai cột `valid_from`, `valid_to` (PM2.5 24 giờ: 50 đến 31/12/2025, 45 từ 01/01/2026). Sửa đường dẫn nguồn WHO thành `references/`. Mục 5.11 chuyển từ "thiếu ngưỡng" sang các điểm khác biệt khi đếm ngày vượt |
