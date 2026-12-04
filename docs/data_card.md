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
| Sự kiện | Tết 2023–2026, lễ 27/4–1/5/2024; Giỗ Tổ 18/4/2024 và Tết dương lịch 1/1/2025 (chỉ loại trừ) | Báo chí dẫn thông báo của Bộ Nội vụ, Bộ LĐ-TB&XH | 7 kỳ nghỉ (5 phân tích, 2 loại trừ) | `data/external/events.csv` | 2026-11-24 | — | lập tay, có cột nguồn |
| Covid-19 | Hà Nội: trường đóng cửa 3/2–3/5/2020, cách ly toàn xã hội 1–22/4/2020, giãn cách 24/7–20/9/2021 | Báo chí dẫn công văn UBND Hà Nội, Chỉ thị 16/CT-TTg, Chỉ thị 17 và 22/CT-UBND | 3 đợt | `data/external/covid_periods.csv` | 2026-12-03 | — | lập tay, có cột nguồn; chỉ dùng cho kiểm tra "CV" (Q4M, deweathering) |
| CAMS EAC4 | PM2.5 bề mặt của mô hình tái phân tích, 3 giờ, điểm lưới 21,0° N 105,75° E | Copernicus ADS (`cams-global-reanalysis-eac4`) | 5 cửa sổ: 2016, 3–5/2019 và 2023 (lấy cho Q11), 6–11/2017 và 12/2018–1/2019 (lấy cho "CK") | `data/raw/cams_eac4/` (`aqp ingest cams-eac4`) | 2026-12-04 | — | chỉ để đối chiếu ngày nghi lỗi (5.29, "CK"); là mô hình, không dùng làm số liệu |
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

Một dòng là một trạm × một chất × một giờ UTC. Tổng **678.461 dòng, 38 trạm** (37 trạm mạng Hà Nội, 1 trạm Đại sứ quán).

| Cột | Ý nghĩa |
|---|---|
| `location_id`, `source` | ID trạm của OpenAQ; `hanoi_network` hoặc `us_embassy` |
| `parameter`, `unit` | `pm25`, `pm10`, `no2`, `co`, `o3`, `so2`; đơn vị µg/m³ |
| `utc`, `value` | **Đầu** giờ đo (UTC) và trung bình của các bản ghi hợp lệ trong giờ đó: `utc` 10:00 là khoảng 10:00–11:00 (quy tắc B6, mục 5.12) |
| `n_raw`, `n_expected` | Số bản ghi thực có và kỳ vọng trong giờ (quy tắc 75% của EPA, Q3) |
| `qc_level`, `qc_reasons` | `ok` / `suspect` / `invalid`; các quy tắc Q1–Q11 bị vi phạm. **Không xóa dòng nào** |

Phân tích chính dùng `qc_level != "invalid"`; sensitivity chỉ dùng `qc_level == "ok"`. Định nghĩa quy tắc và số dòng bị gắn cờ: `reports/data_quality.md`, `reports/qc/`.

| Chất | Số giờ | Dùng được | `ok` |
|---|---|---|---|
| PM2.5 | 169.401 | 93,2 % | 84,1 % |
| PM10 | 148.209 | 93,8 % | 82,7 % |
| NO₂ | 134.264 | 95,8 % | 94,2 % |
| CO | 135.484 | 93,9 % | 90,9 % |
| O₃ / SO₂ | 50.778 / 40.325 | 78,0 % / 83,3 % | 60,4 % / 68,5 % |

Số giờ PM2.5 dùng được theo nguồn và năm (UTC):

| Nguồn | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|
| `hanoi_network` | 0 | 0 | 86.693 | 35.417 | 19.213 |
| `us_embassy` | 1.447 | 5.639 | 7.217 | 2.265 | 0 |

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
- **Nhãn giờ (W5):** `utc` là đầu giờ, giống bảng số đo. Biến tức thời giữ nguyên nhãn. `precipitation` và `shortwave_radiation` trong dữ liệu gốc là của giờ **kết thúc** ở nhãn, nên giá trị tại `utc` = t lấy từ nhãn gốc t+1.
- **Các trạm trong cùng một ô** chỉ lệch nhau do Open-Meteo hiệu chỉnh theo độ cao trạm (10–19 m): ≤ 0,1 °C, ≤ 1 % độ ẩm, ≤ 0,9 hPa. Gió, mưa, lớp biên, bức xạ, mây giống hệt nhau.
- **Gộp theo ngày** cho `docs/problem.md` 2.3 (gió trung bình ngày, mưa ≥ 1 mm, lớp biên trung bình 9–17 giờ VN): xem mục 3c.

## 3c. Bảng theo ngày: `data/processed/features_daily.parquet`

Sinh bởi `integrate/features_daily.py` (`aqp integrate features-daily`). Một dòng là một trạm × một ngày giờ VN **có ít nhất 1 giờ PM2.5**, đúng bằng các dòng PM2.5 của `daily.parquet`. Tổng **8.298 dòng**, 38 trạm, trong đó **5.910 ngày hợp lệ** (≥ 18 giờ dùng được); giai đoạn chính có 3.857 ngày hợp lệ của 28 trạm. Dùng cho Q4 (matching theo trạm-ngày), Q6 (ngày vượt ngưỡng) và nhóm thời tiết của `docs/problem.md` 2.3. Ghép với `features_hourly.parquet` theo khóa `location_id`, `local_date`.

| Cột | Ý nghĩa |
|---|---|
| `location_id`, `local_date` | Khóa; ngày theo giờ VN (quy tắc D1) |
| `source`, `zone`, `dow`, `season`, `season2`, `event`, `workday` | Lấy từ `features_hourly` (quy tắc I6); không đổi trong một ngày |
| `pm25`, `pm25_ok`, `pm25_hours` | Trung bình ngày của `daily.parquet`: NaN khi dưới 18 giờ dùng được (dòng vẫn giữ để đếm độ phủ); `pm25_ok` chỉ dùng giờ `ok` (sensitivity); số giờ dùng được |
| `wind_speed` (m/s), `rain` (mm), `blh_day` (m) | Gió trung bình 24 giờ; tổng mưa 24 giờ, làm tròn 0,1 mm; lớp biên trung bình từ 9 đến 17 giờ VN (9 giá trị, gồm cả hai đầu) |
| `wind_dir` (°), `wind_steadiness` | Hướng của vector gió trung bình, có trọng số theo tốc độ (hướng gió thổi từ đó tới); độ ổn định = độ dài vector trung bình / tốc độ trung bình (1 = cả ngày một hướng, gần 0 = đổi hướng liên tục) |
| `wind_t3`, `blh_t3` (1–3); `wind_m2`, `blh_m2` (1–2) | Nhóm tercile (chính) và nhóm theo trung vị (sensitivity), ngưỡng riêng từng mùa; giá trị đúng bằng ngưỡng vào nhóm dưới |
| `rain_1mm`, `rain_01mm` | Có mưa: ≥ 1 mm (chính), ≥ 0,1 mm (sensitivity) |
| `wd_q4`, `wd_8` | 4 góc phần tư NE 0–90°, SE 90–180°, SW 180–270°, NW 270–360° (chính); 8 hướng, mỗi hướng 45° quanh N, NE, … (sensitivity) |
| `fires_<vùng>_day`, `fires_<vùng>_up_day`, `fire_missing` | Số điểm cháy VIIRS trong ngày giờ VN (00:00–23:59) theo vùng `rrd`, `north_mountains`, `r300`, và phần nằm phía đầu gió; NULL khi ngày chạm một ngày S-NPP mất tín hiệu (52 ngày trong khung = 39 ngày mất tín hiệu + 13 đợt, vì mỗi đợt chạm thêm một ngày giờ VN) |
| `fires_up_day`, `fire_m2` (1–2) | Tổng điểm cháy **phía đầu gió** trong ngày của hai vùng `rrd` và `north_mountains`; mức cháy: 1 = không quá trung vị của mùa, 2 = cao hơn. NULL khi `fire_missing` |

**Ngưỡng nhóm** (`reports/weather_groups.csv`) tính trên **mọi trạm-ngày của giai đoạn chính**: 38 trạm × 366 ngày = 13.908 trạm-ngày, kể cả trạm không đo PM2.5, nên ngưỡng chỉ phản ánh thời tiết. Tính riêng từng mùa, làm tròn 0,01 (bảng dưới làm tròn lớp biên tới mét):

| Mùa | Gió t1 / trung vị / t2 (m/s) | Lớp biên t1 / trung vị / t2 (m) |
|---|---|---|
| Đông (12–2) | 1,74 / 2,08 / 2,46 | 703 / 804 / 905 |
| Xuân (3–4) | 2,01 / 2,34 / 2,76 | 604 / 718 / 789 |
| Hè (5–8) | 1,48 / 1,66 / 2,01 | 607 / 691 / 771 |
| Thu (9–11) | 1,49 / 1,72 / 1,99 | 729 / 806 / 916 |

Trên các ngày hợp lệ của giai đoạn chính: ba nhóm gió chiếm 34,2 / 34,9 / 30,9 %, ba nhóm lớp biên 33,2 / 32,6 / 34,2 %, có mưa ≥ 1 mm 41,8 %; hướng NE 31,9 %, SE 45,0 %, SW 4,1 %, NW 19,0 %.

**Ngưỡng mức cháy** (`reports/fire_groups.csv`): trung vị của `fires_up_day` trên các **ngày lịch** của giai đoạn chính (số điểm cháy là chung cho cả thành phố), bỏ ngày vệ tinh mất tín hiệu. Đông 8 (91 ngày), xuân 2 (61), hè 0 (105), thu 15 (85). Không chia riêng từng vùng vì điểm cháy phía đầu gió ở đồng bằng bằng 0 trong 68–90 % số ngày tùy mùa.

- **Thời tiết ngày lấy từ `weather_hourly` đủ 24 giờ**, không lấy từ `features_hourly`: bảng đó chỉ có những giờ có số đo, nên một ngày mất các giờ đêm sẽ cho trung bình lệch về ban ngày.
- **Ranh giới góc phần tư chốt trên dữ liệu thời tiết, trước khi xem PM2.5.** Hướng gió ngày có hai đỉnh: NNE (mùa đông, mùa thu) và SE–SSE (mùa hè, 130–150°). Trong các cách xoay 4 góc phần tư (bước 5°), cách 0/90/180/270 có ít trạm-ngày nằm trong phạm vi 10° quanh ranh giới nhất: 8.815 trạm-ngày, tính trên 2022-11..2026-10. Cách chia quanh N/E/S/W cắt đôi đỉnh SE nên lên khoảng 17.000. Đổi lại, gió bắc mùa đông bị chia giữa NE và NW; `wd_8` giữ chúng chung trong N.
- **Mưa làm tròn 0,1 mm**, đúng độ phân giải của dữ liệu: chưa làm tròn thì 11 trạm-ngày cộng ra 0,9999999999999999 và rơi khỏi nhóm ≥ 1 mm (đếm trước khi sửa nhãn giờ). Nhờ quy tắc W5, tổng mưa ngày phủ đúng 00:00–24:00 giờ VN.

---

## 3d. Mốc thời gian của từng nguồn

Mọi bảng trong `data/processed/` dùng `utc` = **đầu** giờ.

| Nguồn | Mốc trong dữ liệu gốc | Xử lý | Cách đã kiểm (2026-11-28) |
|---|---|---|---|
| OpenAQ, mạng Hà Nội | Cuối kỳ đo | Trừ độ dài kỳ đo (B6) | Tài liệu OpenAQ ("exclusive time-ending standard", docs.openaq.org/using-the-api/dates-datetimes) và so từng bản ghi với API |
| OpenAQ, Đại sứ quán | Đầu kỳ đo tới 12/6/2024, sau đó là cuối | Theo `openaq_time_convention.csv` | So toàn bộ bản ghi với API; tài liệu AirNow Hourly Data File (docs.airnowapi.org, bản 8/2025): mốc là đầu kỳ đo. Phần "đúng chuẩn" sau 13/6/2024 khớp vật lý với mạng Hà Nội |
| Open-Meteo ERA5: nhiệt độ, ẩm, điểm sương, áp suất, gió, mây | Tức thời tại mốc | Giữ nguyên | Tài liệu Open-Meteo Historical Weather API (cột "Valid time": Instant) |
| Open-Meteo ERA5: mưa, bức xạ sóng ngắn | Tổng / trung bình của giờ **trước** mốc | Lấy mốc t+1 (W5) | Tài liệu Open-Meteo ("Preceding hour sum" / "mean") |
| Lớp biên (CDS và Open-Meteo) | Tức thời | Giữ nguyên | Metadata file CDS `GRIB_stepType=instant`; hai nguồn trùng nhau cùng mốc (mục 5.5). Trang tài liệu Open-Meteo không nêu |
| CAMS PM2.5 (Open-Meteo) | Tức thời tại mốc | Giữ nguyên, chỉ đối chiếu | Tài liệu Open-Meteo Air Quality API |
| NASA FIRMS `acq_date`, `acq_time` | Thời điểm vệ tinh bay qua, đọc là UTC | Giữ nguyên | ⚠️ Chưa trích được tài liệu (trang từ chối truy cập tự động). Kiểm bằng dữ liệu: 99,9 % điểm VIIRS rơi vào 12–15 giờ và 00–03 giờ Việt Nam, khớp giờ bay qua của vệ tinh |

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
| 5.1 | Hai nguồn lệch có hệ thống. Trên bảng đã QC (cùng giờ, `qc != invalid`, 27 trạm mạng Hà Nội có ≥ 200 giờ chung, 1/2024–4/2025): tỷ lệ trạm / Đại sứ quán (trung vị tỷ số theo giờ) **0,41–1,41, trung vị 0,69**; 23/27 trạm đo thấp hơn. 9 trạm tầng core (8 trạm so được): 0,47–0,86, trung vị 0,70. r theo giờ 0,45–0,89. Bốn trạm cao hơn 1: 2161298, 2161316 (chỉ vài tháng đầu 2024), 2161317 (1,06), 2161306 (trạm hỏng) | Không nối thành một chuỗi; một hệ số hiệu chỉnh chung cũng không đúng vì tỷ lệ khác nhau nhiều giữa các trạm | Phân tích trong từng nguồn, dùng thay đổi tương đối (%); nối chuỗi chỉ để sensitivity. Chưa tách được do khoảng cách, thời điểm hay phương pháp đo | `reports/cross_source.csv` |
| 5.2 | Kho OpenAQ gần như trống năm 2022 trên toàn châu Á; Đại sứ quán 2023 chỉ có 5.639 giờ | Ít dữ liệu cho 2022–2023 | Giai đoạn chính 2/2024–1/2025 | `data/interim/s3_inventory_asia_summary.csv` |
| 5.3 | Sau giữa 2025 chỉ còn 2–4 trạm gửi dữ liệu lên OpenAQ (API ngày 26/11: 4 trạm chuẩn) | Không phân tích xu hướng, không đánh giá chính sách | Đã loại khỏi mục tiêu | mục 2 |
| 5.4 | Quanh Tết (±21 ngày, ≥ 80 % số ngày): 2023: 0 trạm, 2024: 1, 2025: 7, 2026: 2 | Q4 chỉ có 1–2 sự kiện | Đã chốt 2026-11-26: Q4 dùng Tết 2025 + nghỉ lễ 2024 + cuối tuần (`docs/problem.md` 1.5) | `daily.parquet` |
| 5.5 | ERA5: lớp biên (BLH) trống 1–6/2024 trên Open-Meteo | Q2, Q4 (Tết 2024) | ✅ **Đã giải quyết:** CDS khớp Open-Meteo trên 7–12/2024 (4.416 giờ × 6 ô): r = 0,99999, bias ≤ 0,06 m, chênh tuyệt đối trung bình 1,24 m, lớn nhất 2,5 m (Open-Meteo làm tròn 5 m); CDS lấp đúng 4.368 giờ/ô, không còn giờ nào thiếu (kiểm 2026-11-27). **Đã ghép** vào `weather_hourly.parquet` (mục 3b, cột `blh_source`) | `ingest/era5_blh_cds.py`, `transform/weather.py` |
| 5.6 | ERA5 ô 25 km: 38 trạm chỉ thuộc 6 ô, 28 trạm chung ô (21,0; 105,75). Trong cùng ô, trạm chỉ lệch do hiệu chỉnh độ cao của Open-Meteo (≤ 0,1 °C, ≤ 1 % độ ẩm, ≤ 0,9 hPa) | Không phân biệt được thời tiết giữa các trạm trong cùng ô | Coi thời tiết là chung cấp thành phố; chưa kiểm chứng bằng quan trắc mặt đất (ISD Nội Bài) | `data/raw/weather/manifest.csv`, `weather_hourly.parquet` |
| 5.7 | FIRMS: S-NPP không có điểm nào trong 3–5/11/2024, 10–12/3/2026, 28–30/4/2026 (MODIS vẫn có) | Ngày mất dữ liệu vệ tinh dễ bị đọc nhầm thành "0 đám cháy" | Quy tắc F4 trong `transform/fires.py` (2026-11-27): S-NPP = 0 và MODIS > 0 → `fire_days.snpp_missing`; số điểm cháy 24 giờ chạm ngày đó là NULL, không phải 0. Quét toàn bộ thấy **39 ngày** (kiểm tra mẫu trước đó chỉ thấy 9). Những ngày này MODIS có từ 1 đến 242 điểm, trong khi bình thường VIIRS bắt nhiều gấp 3–4 lần MODIS. Trong giai đoạn chính có 30/5–3/6, 10–15/7, 24–27/7/2024. Chưa bắt được trường hợp chỉ mất một lượt quét trong ngày | `data/processed/fire_days.parquet` |
| 5.8 | FIRMS: khung tọa độ gồm cả một phần Thái Lan và Myanmar (có chủ đích); bản SP đến 31/8/2026, NRT sau đó | Đổi cách cắt dữ liệu sẽ làm lệch số đếm | Một khung cố định cho mọi năm; cột nguồn nằm trong tên file | `ingest/firms_area.py` |
| 5.9 | CAMS là model. Tương quan trung bình ngày với số đo (tính trên bảng đã QC): mạng Hà Nội, 23 trạm, r trung vị **0,68** (0,42–0,83), CAMS cao hơn trạm (tỷ lệ trung vị 1,31); Đại sứ quán r **0,64**, tỷ lệ 0,91 | Mức lệch đổi theo nguồn nên không dùng CAMS thay số đo | **Chỉ đối chiếu, không bao giờ dùng lấp chỗ trống** | `reports/cams_check.csv` |
| 5.10 | Ngày nghỉ lấy từ báo chí (nguồn thứ cấp) | Sai ngày nghỉ sẽ lệch Q4 | Cột `verified=secondary`; đối chiếu thông báo gốc khi có. Lịch hoán đổi 30/4/2024 bắt buộc với khu vực công, doanh nghiệp chỉ được khuyến khích, nên 29/4 và 4/5 có thể lẫn hai kiểu đi làm | `data/external/events.csv` |
| 5.11 | Ngưỡng QCVN 05:2023 khác WHO ở ba điểm: (1) đơn vị **µg/Nm³** (25 °C, 760 mmHg, mục 1.3.10), còn OpenAQ báo µg/m³; (2) là **giới hạn tối đa**: mọi ngày vượt đều tính là vượt, không có số ngày vượt cho phép như mức 24 giờ của WHO (phân vị 99); (3) PM2.5 trung bình 24 giờ **đổi từ 50 xuống 45 µg/Nm³ từ 01/01/2026**, giữa khung nghiên cứu. QCVN **không** quy định tỷ lệ dữ liệu tối thiểu cho trung bình 24 giờ: quy tắc ≥ 18/24 giờ của dự án là quy ước EPA | Q6: đổi điều kiện nhiệt độ/áp suất chỉ lệch vài %, nên không quy đổi đơn vị; đếm ngày vượt theo ngưỡng có hiệu lực vào ngày đó; giai đoạn chính 2/2024–1/2025 dùng 50 | Đã có Bảng 1 (2026-11-27). Sensitivity: đếm lại cả khung theo 45 | mục 1, `thresholds.csv` |
| 5.12 | **Mốc `datetime` của kho OpenAQ không cùng một quy ước.** Chuẩn công bố của OpenAQ là mốc **cuối** kỳ đo. Kiểm từng bản ghi với API (37.341 bản ghi PM2.5, mỗi trạm mỗi tháng một ngày, riêng Đại sứ quán toàn bộ): 37 trạm mạng Hà Nội đúng chuẩn; trạm Đại sứ quán ghi mốc **đầu** kỳ đo tới hết `2024-06-12T17:00Z` (13/6/2024 00:00 giờ VN), từ giờ sau đó mới theo chuẩn. Ở điểm chuyển, một giờ được ghi hai lần (cùng giá trị 99,0). Tài liệu AirNow (nguồn gốc của trạm này) ghi mốc của họ là đầu kỳ đo | ✅ Đã xử lý (B6 + `openaq_time_convention.csv`); mọi bảng dùng `utc` = đầu giờ. **Giới hạn:** kiểm chéo vật lý với mạng Hà Nội xác nhận chắc chắn nhãn sau điểm chuyển (độ lệch 0 thắng 100 % lần bootstrap) nhưng **không phân định được** giai đoạn trước (tương quan yếu); giai đoạn đó dựa trên API và tài liệu AirNow. Mạng Hà Nội chỉ được đối chiếu với API của OpenAQ, không có nguồn đo gốc độc lập | `reports/timestamp_check.csv`, `reports/figures/timestamp_convention.png` |
| 5.13 | Mạng trạm Hà Nội không ghi giấy phép trên OpenAQ | Rủi ro khi phân phối lại dữ liệu thô | Chỉ dùng cho nghiên cứu phi thương mại; ghi nguồn Sở TN&MT Hà Nội; không đăng lại dữ liệu thô | `locations_vn.json` |
| 5.14 | QC khí yếu hơn PM: NO₂ và CO có Q1–Q4, Q9 (CO), Q10, nhưng **không** có phép so theo tháng với trạm khác. Còn các đợt dịch mức nền theo tháng (ví dụ CO trạm 2161305 tháng 2–4/2024). Ngưỡng sàn CO 50 µg/m³ và trần NO₂ 500, CO 40.000 là phán đoán dựa trên phân phối đo được, chưa trích tài liệu gốc. O₃, SO₂ chỉ có Q1, Q3, Q10 | So sánh mức NO₂, CO giữa các trạm hoặc qua các tháng dễ sai | Q5 tính tương quan **trong từng trạm-tháng**; chạy lại với `qc == ok` | `reports/data_quality.md` |
| 5.15 | Lỗi chọn trạm đã sửa: bán kính 25 km từng bỏ sót 6 trạm chuẩn ngoại thành | Các con số tính trước 2026-11-26 dựa trên 25 trạm | Đã sửa và có test; các con số cũ phải tính lại | `tests/data/test_station_coverage.py` |
| 5.16 | Hướng gió ngày: 15,8 % ngày hợp lệ của giai đoạn chính có `wind_steadiness` < 0,5 (gió đổi hướng nhiều trong ngày); góc SW chỉ có 4,1 % số ngày | Với những ngày này, nhóm hướng gió ít ý nghĩa; matching theo góc SW sẽ thiếu ngày đối chứng | Sensitivity `wd_8`. Thêm sensitivity bỏ các ngày `wind_steadiness` < 0,5 cho Q2 và Q4 (`docs/problem.md` 2.3) | `features_daily.parquet` (mục 3c) |
| 5.17 | Q4: ghép đối chứng theo đủ 4 biến thời tiết và mức cháy gần như không tìm được ngày (Tết 2025: 6/41 trạm-ngày, 2/7 ngày). Phương án chính hiện tại ghép theo gió 2 nhóm, mưa, lớp biên 2 nhóm và mức cháy: Tết 38/41 (7/7 ngày), lễ 30/4/2024 17/45 (4/5 ngày) | Điều chỉnh thời tiết khi matching thô hơn; hướng gió không được ghép; gần hai phần ba số trạm-ngày của lễ 30/4 không có đối chứng, nên ước lượng matching của sự kiện này chỉ đại diện cho phần ghép được | Luôn báo cáo số ghép được; sensitivity theo các cách ghép chặt hơn; hướng gió nằm trong hồi quy kiểm tra chéo | `reports/q4_matchability.csv` |
| 5.18 | Quy tắc QC theo tháng (Q5, Q6) nhạy ở sát ngưỡng: khi dịch nhãn đi 1 giờ, trạm 2161292 tháng 9/2025 có r đổi 0,298 → 0,305 và cả tháng PM2.5 chuyển từ `invalid` sang `suspect` (khoảng 700 giờ); thêm một tháng PM10 của trạm 2161306 chuyển `suspect` → `ok` | Một số giờ nằm giữa hai mức tùy chi tiết nhỏ. Tháng bị ảnh hưởng ngoài giai đoạn chính | Giữ nguyên ngưỡng (không chỉnh cho khớp); sensitivity `qc == ok` | `reports/qc/station_months.csv` |
| 5.19 | Trạm 2161292: PM2.5 và PM10 khớp nhau nhưng cùng **trễ 2–3 giờ** so với 6 trạm độc lập (gồm Đại sứ quán), đều qua các tháng 4/2024–6/2025; CO của chính trạm chỉ lệch 0–1 giờ so với mạng. File lưu trữ khớp API nên lỗi **không** do bước đổi nhãn của dự án. Nguyên nhân **chưa xác định** (thiết bị hoặc cách xử lý số liệu bụi ở trạm, hoặc nguồn tại chỗ); đồng hồ chung của trạm sai ít khả năng vì các kênh không lệch như nhau | Chu kỳ ngày của trạm này không dùng để kết luận; trung bình ngày ít bị ảnh hưởng (chưa đo) | **Không dịch dữ liệu** khi chưa biết nguyên nhân; phân tích theo giờ chạy thêm sensitivity bỏ trạm này | `reports/data_quality.md` mục 7 |
| 5.20 | Cờ lệch giờ của trạm 4946811 trong báo cáo QC (sớm 2 giờ) là **sản phẩm của phép đo**: từ giữa 2025 nhóm tham chiếu chỉ gồm trạm 2161292 (đang trễ, mục 5.19) và hai trạm 5 phút. So từng cặp với hai trạm này chỉ lệch 1 giờ, r gần như không tăng (0,01–0,02) | Không có bằng chứng trạm này lệch giờ | Không xử lý | mục 5.19 |
| 5.21 | 3 trạm 4946811–13 báo 5 phút/lần, API ghi mỗi bản ghi có "kỳ 1 giờ". Kiểm: sai phân bậc một **không** có tương quan âm ở độ trễ 60 phút (dấu hiệu bắt buộc của trung bình trượt 1 giờ trên chuỗi có nhiễu); CO, NO₂ hành xử như các mẫu 5 phút độc lập → coi là bản ghi 5 phút là hợp lý. PM mượt hơn khí (có thể do thiết bị làm trơn trong thời gian ngắn) | Ngoài giai đoạn chính (từ 7/2025) | Giữ cách gộp hiện tại | `build_hourly.py` B5 |
| 5.22 | Giai đoạn chính có **45 ngày** mạng Hà Nội không có giá trị thành phố (< 3 trạm hợp lệ). So với các ngày không trống cùng tháng: PM2.5 ở Đại sứ quán **không phát hiện khác biệt** (+4,0 µg/m³, CI −11,1 đến 10,5; chỉ 29/45 ngày kiểm được); mưa và lớp biên không phát hiện khác biệt; **gió yếu hơn** (−0,23 m/s, CI −0,62 đến −0,07; mức thường 1,92). Bốn chuỗi được kiểm, không hiệu chỉnh multiple comparisons | Không loại trừ được MNAR: ngày mất dữ liệu có dấu hiệu lặng gió hơn, nếu gió yếu đi kèm PM2.5 cao (chưa kiểm, thuộc Q2) thì trung vị của mạng có thể thấp hơn thực tế | Ghi kèm khi báo mức PM2.5; xem lại sau Q2 | `reports/q1/gap_check.csv` |
| 5.23 | Nhóm thời tiết theo ngày (một ô ERA5; gió 2 mức, mưa, lớp biên 2 mức): (a) các biến đi cùng nhau: mùa đông không có ngày nào gió mạnh, có mưa và lớp biên cao; nhóm "gió yếu và lớp biên thấp" có tỷ lệ ngày mưa cao hơn nhóm ngược lại ở cả bốn mùa; (b) ở mùa xuân và mùa hè, biết nhóm thời tiết không làm giảm sai số so với chỉ biết trung bình mùa (R² đo trên tuần bị giấu: −0,14 và −0,02); (c) chia 3 mức chỉ gộp được 2 mùa (mạng Hà Nội: hè, thu) | Không tách được tác động của từng biến; con số phương sai giải thích được chỉ đúng cho cách chia này và gần như đến từ mùa thu và mùa đông | Báo kèm số ngày, tỷ lệ ngày mưa, số từng mùa và sensitivity; không suy phần còn lại là do con người | `reports/q2_weather.md` |
| 5.24 | Tết 2025 nằm ở điểm chuyển mùa: trong cửa sổ ±6 tuần, PM2.5 của 12/2024–1/2025 cao gần gấp đôi 2–3/2025 (trung vị trạm-ngày của 6 trạm panel: 69 và 66 so với 35 và 31 µg/m³). Lễ 30/4/2024 trùng đợt cháy lớn: số điểm cháy đầu gió trung bình 324 so với 14 ở ngày đối chứng, trong khi mức cháy chỉ có 2 bậc | Ước lượng của Q4 phụ thuộc cách chọn ngày so sánh; ghép theo nhóm thời tiết và hồi quy theo tháng cho kết quả khác chiều | Báo cả hai, cùng balance và sensitivity; không kết luận về tác động của kỳ nghỉ | `reports/q4_holidays.md` |
| 5.25 | Chỗ trống của từng trạm (giai đoạn chính, mạng Hà Nội): vào những ngày một trạm thiếu, mức chung của các trạm khác **−3,2 %** (CI 95 % −11,2 đến +8,8) so với ngày trạm đó có số, trong cùng tháng. Theo cách đọc đã chốt (biên ±10 %): **không kết luận được**; cả 4 sensitivity cũng vậy. Phép kiểm chỉ phủ **625/2.105** trạm-ngày thiếu: 707 thuộc ngày mạng có dưới 3 trạm khác (xem 5.22), 773 thuộc trạm-tháng không đủ 3 ngày mỗi loại | Không thấy dấu hiệu chỗ trống gắn với ngày bẩn hay sạch, nhưng không loại được lệch cỡ trên 10 %. Không nói được về ô nhiễm riêng tại trạm bị thiếu | Giữ cách xử lý hiện tại (không nội suy); ghi giới hạn | `reports/missingness.md` |
| 5.26 | Trạm Đại sứ quán 2016 – 10/2022 (`data/extension/`): chỉ **một trạm**, nên không áp được QC so với trạm khác (Q5, Q6), PM2.5 so PM10 (Q8) và Q10; đỉnh nhọn không có trạm nào xác nhận nên luôn là `suspect`. Trên 47.835 bản ghi trong khung: 6.993 là mã mất tín hiệu (≤ −50), 176 giờ âm nhẹ, 10 giờ đứng yên, 38 giờ đỉnh nhọn. Ngày hợp lệ theo năm: 2016: 303, 2017: 286, 2018: 240, 2019: 209, 2020: 333, 2021: 203, 2022 (đến 10): 67. Ngoại lệ nhãn giờ của cảm biến 21632 được áp cho mọi bản ghi cũ; ID 2539 thì không, nên hai đoạn có thể lệch nhau 1 giờ (chưa kiểm cho các năm này) | Độ tin cậy QC thấp hơn khung nghiên cứu; phân tích theo ngày gần như không bị ảnh hưởng bởi lệch 1 giờ | Ghi rõ khi dùng; có sensitivity `qc == ok`; không dùng dữ liệu cũ cho phân tích theo giờ khi chưa kiểm nhãn giờ | `reports/history/` |
| 5.27 | Thời tiết ngày cũ (2016-01-01 – 2022-10-30) chia nhóm bằng ngưỡng của giai đoạn chính. Tỷ lệ ngày gió thấp theo năm 36–51 %, lớp biên thấp 47–61 % (2020 ít ngày gió thấp nhất: 36 %). Ngày PM2.5 31/10/2022 bị bỏ vì thời tiết tải về chưa đủ 24 giờ | Nhóm thời tiết của các năm cũ không chia đôi đều như giai đoạn chính | Giữ ngưỡng đã đăng ký; ghép trong cùng cửa sổ của từng năm nên phép so vẫn cùng một ngưỡng | `reports/history/weather_by_year.csv` |
| 5.28 | Điểm cháy ngày cũ (`data/extension/`, tải từ máy chủ `firms2`, 31/12/2015 – 30/10/2022): 1.946.129 điểm, 1.364.086 điểm VIIRS S-NPP dùng được; 16 ngày vệ tinh mất tín hiệu (15/10/2021, 27/7 – 10/8/2022), không ngày nào trong cửa sổ Tết. Mức cháy theo trung vị mùa của giai đoạn chính: tỷ lệ ngày cháy cao theo năm 39–48 % | Ngưỡng không chia đôi đều các năm cũ | Giữ ngưỡng đã đăng ký | `reports/history/fires_by_year.csv` |
| 5.29 | Trạm Đại sứ quán có ba chuỗi ngày gần 0, xen giữa các ngày cao hơn nhiều (12–60 µg/m³): 11–13/3/2016 (trung bình ngày 4–5 µg/m³), 4–7/4/2019 (2–3), 7–9/7/2023 (2–3). Giá trị giờ 0–8 µg/m³, có giờ âm (đã `invalid` theo Q1), các giờ còn lại ở mức `ok`; các ngày này không mưa hoặc mưa nhỏ (≤ 3,3 mm). Phát hiện qua phân tích sai số của deweathering (DW-E, E4): 7/10 ngày sai nhiều nhất | Nghi là lỗi đo mà QC chưa bắt: những năm này không có trạm khác để so (mạng Hà Nội có từ 2/2024). Các ngày này nằm trong tập học và chấm của DW, DW-E, và có thể nằm trong đợt placebo của Q4M năm 2019 (1/10/2018 – 30/4/2019) | **Đã xử lý bằng Q11 (2026-12-02).** Đối chiếu: CAMS realtime (Open-Meteo) chỉ có từ 31/10/2022 nên chỉ kiểm được chuỗi 7–9/7/2023: CAMS 24–31 µg/m³, trạm đo 2 (tỷ lệ 0,08–0,10), và chỉ ba ngày này có tỷ lệ dưới 0,2 trong 689 ngày chung. Hai chuỗi còn lại kiểm bằng CAMS reanalysis EAC4 (ADS, 3 giờ, ô lưới gần trạm nhất, lấy về `data/raw/cams_eac4/`, không dùng làm số liệu). EAC4 cao hơn trạm đo nói chung (tỷ lệ trung vị trạm/EAC4 0,33–0,47 trong các cửa sổ kiểm), nên so với mức thường lệ của từng cửa sổ: 11–13/3/2016 tỷ lệ 0,05 (EAC4 72–88 µg/m³; ngày khác trong cửa sổ ≥ 0,19), 6–7/4/2019 tỷ lệ 0,02 (EAC4 118–158; ngày khác ≥ 0,21), 7–9/7/2023 tỷ lệ 0,06–0,09 (EAC4 27–37; ngày khác ≥ 0,25). Ở cả ba chuỗi, ngày gần 0 là các ngày có tỷ lệ thấp nhất cửa sổ, thấp hơn mức thường lệ 5–20 lần, trong khi nguồn độc lập cho thấy không khí không sạch. Kết luận: **rất có thể là lỗi đo**; CAMS là model nên không phải bằng chứng tuyệt đối. Các ngày 10–11/3/2016 và 4–5/4/2019 không nằm trong tập chấm nên không so được. Xử lý: quy tắc Q11 (`transform/qc.py`, mức `invalid`) gắn cờ chuỗi từ 2 ngày liên tiếp có trung bình ngày ≤ 6 µg/m³ giữa các ngày ≥ 15; bắt đúng 5 ngày chấm được (12–13/3/2016, 6–7/4/2019, 7–9/7/2023), không bắt giờ nào ở 23 trạm mạng Hà Nội. Ngưỡng đặt theo chính ba ca này nên chưa có tập kiểm độc lập; ngày 11/3/2016 và 4–5/4/2019 không bị bắt (thiếu giờ). Ngày sạch đơn lẻ giữ nguyên (có thật ở nhiều trạm). Chạy lại DW, DW-E (R²_cv M2 0,487 → 0,537) và các bảng downstream; Q1–Q6, Q4M, all-tests, synthesis, method-check cũng được chạy lại: không phán quyết nào đổi, CI của Q4M đổi (problem.md, nhật ký 2026-12-02) | `reports/deweathering_eval/largest_errors.csv` |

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
aqp integrate features-daily                        # -> features_daily.parquet (mục 3c), reports/weather_groups.csv, fire_groups.csv
aqp profile matchability                            # -> reports/q4_matchability.csv (mục 5.17)
aqp profile cross-source                            # -> reports/cross_source.csv, cams_check.csv (mục 5.1, 5.9)
aqp profile missingness                             # -> reports/missingness.md (mục 5.25)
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
| 2026-11-27 | `events.csv`: thêm cột `role`, `makeup_workdays`; thêm 27/4–1/5/2024 (analysis, làm bù 4/5), 18/4/2024 và 1/1/2025 (exclude) |
| 2026-11-27 | Thêm mục 3c: bảng theo ngày `features_daily.parquet` (8.341 trạm-ngày có PM2.5; thời tiết ngày, nhóm thời tiết mục 2.3 với ngưỡng trong `reports/weather_groups.csv`, số điểm cháy theo ngày, lịch). Thêm giới hạn 5.16 (hướng gió ngày kém ổn định, góc SW ít ngày). Mục 3b: bỏ ghi chú "gộp theo ngày làm ở bước phân tích" |
| 2026-11-27 | QC khí (Q9, Q10; Q2 và Q4 áp thêm cho NO₂, CO): cập nhật bảng mục 3 và giới hạn 5.14. Tính lại trên bảng đã QC: tỷ lệ hai nguồn (5.1, thay cho 0,57–0,89; **không còn đúng là mọi trạm đều thấp hơn**) và tương quan với CAMS (5.9, thay cho r ≈ 0,65). Thêm mức cháy (mục 3c) và giới hạn 5.17 |
| 2026-11-27 | Sửa nhãn giờ (mục 5.12, quy tắc B6, W5) và build lại: bảng QC 678.461 dòng; ngày PM2.5 hợp lệ 5.911 (trước 5.896); số ngày có ≥ 1 trạm PM2.5 hợp lệ **1.257/1.461** (Đại sứ quán 690, mạng Hà Nội 910); giai đoạn chính 351/366 ngày, trung vị 11 trạm/ngày. Tầng trạm và data capture (mục 4) không đổi |
| 2026-11-28 | Chốt nhãn thời gian (mục 3d, 5.12): trạm Đại sứ quán dùng mốc đầu tới 12/6/2024, khác lần sửa 2026-11-27 (khi đó áp mốc cuối cho mọi bản ghi, kết luận từ quá ít mẫu). Build lại: ngày PM2.5 hợp lệ 5.910; trạm-ngày 8.298; số ngày có ≥ 1 trạm PM2.5 hợp lệ 1.256/1.461 (Đại sứ quán 689, mạng Hà Nội 910); tỷ lệ hai nguồn 0,41–1,41. Thêm giới hạn 5.19–5.21, **đính chính** mục 5.12 cũ: chưa có cơ sở để gọi độ lệch ở 2161292 là "lỗi riêng của trạm" theo nghĩa lỗi đồng hồ, và cờ của 4946811 không phải lỗi của trạm đó |
| 2026-11-28 | Thêm giới hạn 5.22 (ngày cả mạng mất dữ liệu) |
| 2026-11-29 | Thêm giới hạn 5.23 (nhóm thời tiết của Q2) |
| 2026-11-29 | Thêm giới hạn 5.24 (Tết ở điểm chuyển mùa, lễ 30/4 trùng đợt cháy) |
| 2026-11-30 | Thêm giới hạn 5.25 (chỗ trống theo từng trạm) |
| 2026-12-01 | Thêm giới hạn 5.26 (dữ liệu cũ của trạm Đại sứ quán) |
