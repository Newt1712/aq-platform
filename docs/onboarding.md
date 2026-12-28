# Hướng dẫn đọc hiểu repo — AQ Platform

> 👤 **Dành cho:** thành viên mới, chưa biết gì về dự án. Không cần biết trước về chất lượng không khí; cần đọc được Python.
>
> 🎯 **File này làm gì:** giải thích để bạn hiểu, và chỉ chỗ cần đọc tiếp. Nó **không** thay thế tài liệu gốc.
>
> 🕒 **Trạng thái:** viết ngày 2026-11-27, cập nhật 2026-12-04. Nếu số liệu hoặc quy tắc ở đây khác với tài liệu gốc hay code thì tin tài liệu gốc và code, rồi sửa file này.

| ❓ Bạn muốn biết | 📄 Nguồn chính thức |
|---|---|
| Dự án trả lời câu hỏi gì, bằng method nào, định nghĩa ra sao | [`problem.md`](problem.md) |
| Dữ liệu từ đâu, có những cột gì, giới hạn nào | [`data_card.md`](data_card.md) |
| File nào đọc gì, ghi gì, đã chạy được chưa | [`ARCHITECTURE.md`](ARCHITECTURE.md) |
| Lệnh cài đặt và chạy | [`README.md`](../README.md) |
| Dữ liệu bẩn tới mức nào | [`reports/data_quality.md`](../reports/data_quality.md) (sinh tự động) |
| Câu trả lời cho câu hỏi chính | [`reports/synthesis.md`](../reports/synthesis.md) (sinh tự động) |
| Một bước xử lý làm chính xác điều gì | Docstring đầu file code của bước đó |

### 🧭 Lộ trình gợi ý

| Chặng | Đọc | ✅ Xong chặng này bạn làm được |
|---|---|---|
| 1 | Mục 1–3 | Giải thích dự án cho người ngoài |
| 2 | Mục 4–6 | Hiểu một con số đi từ file thô tới bảng phân tích thế nào |
| 3 | Mục 7–8 | Chạy được test và pipeline trên máy mình |
| 4 | Mục 9–12 | Bắt đầu viết code mà không phá quy ước |

### 🔖 Ký hiệu trong file

| Ký hiệu | Nghĩa |
|---|---|
| ❓ | Câu hỏi mà mục đó trả lời |
| 📌 | Quy tắc hoặc điều phải nhớ |
| ⚠️ | Bẫy, dễ sai |
| 🚫 | Không được làm |
| 💡 | Mẹo, cách làm thay thế |
| ✅ 🚧 ⬜ | Đã chạy được · đang làm · chưa có |

---

## 1. Dự án trong 5 phút

> ❓ **Mục này trả lời:** Dự án giải quyết vấn đề gì? · Làm gì và không làm gì? · Hiện có tới đâu?

🌫️ **Vấn đề.** Nồng độ PM2.5 ở Hà Nội lên xuống rất mạnh. Một đợt ô nhiễm có thể do **thời tiết** (gió yếu, không mưa, không khí bị nén sát mặt đất) hoặc do **nguồn thải tăng** (giao thông, đốt rơm, cháy rừng). Nhìn số đo thô thì hai nhóm này lẫn vào nhau.

> 🎯 **Câu hỏi chính:** ô nhiễm PM2.5 ở Hà Nội xảy ra khi nào, và bao nhiêu phần do thời tiết, bao nhiêu phần do hoạt động con người?

**Bảy câu hỏi con** (chi tiết, giả thuyết và tiêu chí bác bỏ: `problem.md` mục 1.5):

| # | Hỏi ngắn gọn | Mức ưu tiên | Trạng thái |
|---|---|---|---|
| Q1 | PM2.5 thay đổi thế nào theo mùa, thứ trong tuần, giờ trong ngày? | 🔴 Bắt buộc | ✅ |
| Q2 | Thời tiết giải thích được bao nhiêu biến động? | 🔴 Bắt buộc | ✅ |
| Q3 | Cháy (đốt sinh khối) có gắn với các đợt ô nhiễm không? | 🟡 Nên có | ✅ bản gọn |
| Q4 | Khi người ta nghỉ (Tết, lễ), PM2.5 giảm bao nhiêu sau khi điều chỉnh thời tiết? | 🔴 Bắt buộc | ✅ (kèm Q4M: nhiều lần Tết ở Đại sứ quán) |
| Q5 | Các chất khác (NO₂, CO, PM10) cho biết gì về loại nguồn thải? | 🟡 Nên có | 🚫 không làm |
| Q6 | Bao nhiêu ngày vượt ngưỡng WHO và quy chuẩn Việt Nam? | 🔴 Bắt buộc | ✅ |
| Q7 | Nội thành khác ngoại thành thế nào khi cùng thời tiết? | 🟡 Nên có | 🚫 không làm |

🚫 **Dự án không làm:** dự báo PM2.5, đánh giá tác động chính sách, xu hướng nhiều năm, thành phố khác, kết luận nhân quả chặt, và Q5, Q7 (quyết định 2026-12-02, theo thứ tự ưu tiên; dữ liệu đủ nên lý do không phải thiếu dữ liệu). Lý do nằm ở `problem.md` mục 1.4 và 4. Dữ liệu là quan sát, nên chỉ viết "gắn với" hoặc "sau khi điều chỉnh thời tiết", không viết "gây ra".

> 💡 Phần ML (deweathering) **có** dự đoán PM2.5, nhưng là dự đoán một ngày từ thời tiết **đã đo** của ngày đó và các ngày trước, để tách phần do thời tiết. Nó không dùng PM2.5 quá khứ và không phải mô hình dự báo.

**Hai phần của repo**

| Phần | Thư mục | Việc của nó | Phạm vi dữ liệu |
|---|---|---|---|
| **Phân tích** | `src/aqp/` | Trả lời Q1–Q4, Q6 và câu hỏi chính | Hà Nội, 11/2022 → 10/2026; thêm trạm Đại sứ quán 1/2016 → 10/2022 (`data/extension/`, mục 4) |
| **Nền tảng** | `platform/`, `compose.yaml` (profile `batch`) | Lưu trữ và xử lý dữ liệu lớn theo kiến trúc Lambda | Kho OpenAQ châu Á |

Hiện hai phần **chưa nối với nhau**: phần phân tích tự tải dữ liệu Hà Nội. Khi tầng dữ liệu sạch của nền tảng sẵn sàng thì mới đổi nguồn.

**Đã có gì, chưa có gì**

| Hạng mục | Trạng thái |
|---|---|
| ✅ Thu thập, làm sạch, QC (11 quy tắc), tích hợp thành bảng cho phân tích | Chạy được |
| ✅ Dữ liệu trước giai đoạn nghiên cứu: trạm Đại sứ quán 1/2016 → 10/2022 | Chạy được; dùng cho Q4M và deweathering |
| ✅ Q1, Q2, Q3 (bản gọn), Q4, Q4M, Q6 | `reports/q1_cycles.md`, `q2_weather.md`, `q3_fires.md`, `q4_holidays.md`, `q4m_tet_years.md`, `q6_exceedance.md` |
| ✅ Deweathering (phần ML) và đánh giá bổ sung | `reports/deweathering.md`, `reports/deweathering_eval.md` |
| ✅ Gộp mọi kiểm định, hiệu chỉnh kiểm định nhiều lần, tiêu chí thành công | `reports/all_tests.md` |
| ✅ Trả lời câu hỏi chính (chỉ đọc số đã có, không ước lượng mới) | `reports/synthesis.md` |
| ✅ So hai phương pháp trên cùng các đợt không có sự kiện | `reports/method_check.md` |
| ✅ Kiểm bổ sung: NO₂/CO trong các đợt nghỉ, ngày Covid, nhóm trạm cố định, thời tiết nhiều biến, vượt ngưỡng theo thời tiết, mô tả bổ sung, ngày thiếu của Q6 | Báo cáo: `reports/activity_check.md`, `covid_check.md`, `panel_check.md`, `multivariate.md`, `exceedance_weather.md`, `descriptive.md`, `missing_bounds.md` |
| ✅ Kiểm ngày đo đáng ngờ bằng CAMS EAC4, kèm số trước/sau Q11 | `reports/clean_days_check.md` |
| ✅ Lớp biên ban đêm (NB): tách gió khỏi lớp biên, phép so trên ngày khô, ô thời tiết cho cảnh báo | `reports/night_blh.md` |
| ⬜ Dashboard | Chưa có |
| ✅ Nền tảng: lưu trữ Cloudflare R2 (S3 API), nạp hàng loạt vào landing, Spark landing → curated, đo file nhỏ trước/sau | Đã chạy cho VN, LA, KH, TH 2019–2026; xem mục 9 |
| 🚧 Nền tảng: nạp điểm cháy FIRMS vào landing | Có code và test (6/6), chưa commit; **chưa nạp được** vì tại 2026-12-05 mạng hiện tại không vào được máy chủ FIRMS; xem mục 9 |
| ⬜ Nền tảng: batch view, chạy trên kho 20 nước châu Á | Chưa có |
| ⬜ Nền tảng: luồng live (Kafka, streaming, Redis) | Chưa có |
| ⬜ CI/CD | Chưa có workflow; image Docker và test không cần dữ liệu đã sẵn (mục 7) |

---

## 2. Kiến thức miền tối thiểu

> ❓ **Mục này trả lời:** Cần biết gì về bụi mịn và thời tiết? · Các thuật ngữ phân tích nghĩa là gì?

### 2.1 Chất ô nhiễm

| Thuật ngữ | Nghĩa | Vì sao dự án cần |
|---|---|---|
| **PM2.5** | Bụi mịn có đường kính ≤ 2,5 µm, đo bằng µg/m³ | Biến kết quả chính |
| **PM10** | Bụi ≤ 10 µm, **bao gồm** cả PM2.5 | Về vật lý PM2.5 không thể lớn hơn PM10; QC dùng điều này (quy tắc Q8) |
| **Bụi thô** | PM10 − PM2.5 | Thường gắn với bụi đường và xây dựng |
| **NO₂, CO** | Khí sinh ra khi đốt nhiên liệu | Dấu hiệu giao thông hoặc đốt; dùng trong kiểm tra hoạt động (`activity_check`) |
| **Nồng độ, không phải AQI** | AQI là chỉ số quy đổi để công bố | Dự án chỉ tính trên nồng độ; không lấy trung bình AQI |

**Ngưỡng PM2.5 trung bình 24 giờ** (đầy đủ trong `data/external/thresholds.csv`): WHO 2021 khuyến nghị 15 µg/m³. QCVN 05:2023 là 50 µg/Nm³, và 45 từ 01/01/2026.

### 2.2 Thời tiết

| Thuật ngữ | Giải thích | Tác động thường được kỳ vọng |
|---|---|---|
| **Lớp biên** (boundary layer height, BLH) | Độ dày lớp không khí sát đất, nơi bụi được trộn đều | Lớp biên thấp → bụi bị nén trong thể tích nhỏ → nồng độ cao |
| **Gió** | Tốc độ ở độ cao 10 m | Gió yếu → bụi không bị thổi đi |
| **Hướng gió** | Quy ước khí tượng: hướng gió **thổi từ đó tới** (0° = gió từ phía bắc) | Quyết định khói từ vùng cháy nào tới được Hà Nội |
| **Mưa** | mm | Rửa trôi bụi |
| **ERA5** | Bộ dữ liệu thời tiết tái phân tích (model kết hợp quan trắc), lưới 0,25° (khoảng 25 km) | 38 trạm chỉ rơi vào 6 ô lưới, nên thời tiết gần như chung cho cả thành phố |

> 💡 Cột "tác động" là kiến thức nền để hiểu vì sao cần các biến này. Dự án có đúng như vậy ở Hà Nội hay không là việc phân tích phải kiểm tra.

### 2.3 Khái niệm phân tích dùng trong `problem.md`

| Khái niệm | Hiểu đơn giản |
|---|---|
| **Confounder** | Biến thứ ba làm hai thứ trông như liên quan. Ví dụ Tết vắng xe, nhưng thời tiết hôm đó cũng khác ngày thường |
| **Matching** | So mỗi ngày sự kiện với vài ngày thường **giống nó** (cùng trạm, gần thời gian, cùng nhóm thời tiết) |
| **Panel trạm cân bằng** | Trước và trong sự kiện phải so trên **cùng một nhóm trạm**. Nếu nhóm trạm đổi, trung bình có thể đổi dù không khí không đổi (liên quan Simpson's paradox) |
| **Block bootstrap** | Lấy mẫu lại theo khối nhiều ngày để tính khoảng tin cậy. Dữ liệu theo giờ tự tương quan mạnh, lấy lại từng giờ cho khoảng tin cậy hẹp giả tạo |
| **Placebo** | Chạy đúng thủ tục của sự kiện trên các đợt **không có** sự kiện; độ phân tán của kết quả placebo cho khoảng tin cậy khi sự kiện chỉ xảy ra một lần (Q4, Q4M) |
| **Deweathering** | Train model dự đoán PM2.5 từ thời tiết, mùa và điểm cháy; phần dư (thực đo trừ dự đoán) là phần thời tiết không giải thích được. Ở đây làm theo ngày tại trạm Đại sứ quán, đánh giá bằng **leave-one-year-out** (để riêng từng năm làm test) so với mốc "chỉ biết tháng" |
| **Kiểm định nhiều lần** | Làm nhiều kiểm định thì vài cái "có ý nghĩa" do may rủi. `all_tests` hiệu chỉnh bằng Benjamini–Hochberg (`q_bh`) |
| **Pre-registration** | Viết câu hỏi, giả thuyết và cách kiểm định **trước khi** xem kết quả, để không sửa câu hỏi cho khớp số liệu |

**Từ vựng phán quyết** (`analysis/verdicts.py`, dùng chung cho mọi kiểm định):

| Loại quy tắc | Phán quyết | Nghĩa |
|---|---|---|
| Theo khoảng tin cậy | `supported` | Cả CI và ước lượng nằm về phía giả thuyết |
| | `not supported` | CI chứa 0, hoặc ước lượng nằm phía bên kia, hoặc không có CI |
| | `contradicted` | Cả CI và ước lượng nằm phía bên kia |
| Theo ước lượng điểm | `consistent` / `inconsistent` | Ước lượng điểm có / không nằm về phía giả thuyết; loại này không bao giờ "supported" |

> 📌 Không dùng chữ "rejected": CI chứa 0 là **không có bằng chứng**, không phải bằng chứng ngược lại.

> 📌 Pre-registration ảnh hưởng trực tiếp tới cách làm việc của bạn: xem quy tắc ở mục 10.

---

## 3. Dữ liệu từ đâu

> ❓ **Mục này trả lời:** Số liệu lấy từ nguồn nào? · Phải cẩn thận điều gì trước khi tin nó?

| Nguồn | Là gì | Vai trò | Cần key? |
|---|---|---|---|
| **OpenAQ** (kho S3 công khai + API) | Bên **tổng hợp** số đo của nhiều mạng trạm; không phải nơi đo | PM2.5 và các chất khác, cả những năm trước giai đoạn nghiên cứu của trạm Đại sứ quán | Kho S3: không. API metadata: có |
| **Open-Meteo** (ERA5) | Thời tiết theo giờ | Biến giải thích | Không |
| **Copernicus CDS** (ERA5 gốc) | Cùng dữ liệu ERA5, lấy từ nơi phát hành | Lấp lớp biên 1–6/2024 vì Open-Meteo để trống | Có |
| **NASA FIRMS** | Điểm cháy phát hiện bằng vệ tinh (VIIRS, MODIS) | Biến đốt sinh khối | Có |
| **CAMS** (Open-Meteo) | PM2.5 do **model** tính | Chỉ để đối chiếu | Không |
| **CAMS EAC4** (Copernicus ADS) | PM2.5 tái phân tích của **model**, từ 2003 | Chỉ để kiểm những ngày đo đáng ngờ ở trạm Đại sứ quán (`data_card.md` 5.29) | Có (cùng key CDS) |
| `data/external/` | File lập tay có cột nguồn: kỳ nghỉ, ngày Covid, nội/ngoại thành, ngưỡng | Bảng tham chiếu | — (có sẵn trong git) |

> ⚠️ Ở Hà Nội có hai nguồn số đo: `hanoi_network` (37 trạm của mạng thành phố) và `us_embassy` (1 trạm Đại sứ quán Mỹ, dừng sau 9/4/2025). Hai nguồn **lệch nhau có hệ thống**, nên không nối thành một chuỗi thời gian.

**Các giới hạn bạn phải biết trước khi phân tích** (đầy đủ: `data_card.md` mục 5):

1. 🕳️ Dữ liệu thiếu nhiều. Trong giai đoạn chính, trung vị theo trạm chỉ có 36,8 % số giờ là dùng được; nhiều trạm chỉ chạy một phần năm.
2. 📉 Sau giữa 2025 chỉ còn vài trạm gửi dữ liệu lên OpenAQ.
3. 🧧 Quanh Tết, mạng Hà Nội chỉ có năm 2025 đủ nhiều trạm (7 trạm). Muốn nhiều lần Tết thì chỉ có trạm Đại sứ quán: Q4M ghép được 5 lần (2017, 2019, 2020, 2024, 2025).
4. 🛰️ Có ngày vệ tinh VIIRS mất tín hiệu. Số điểm cháy ngày đó là **không biết**, không phải 0.
5. 📟 Trạm Đại sứ quán có vài chuỗi ngày đo 2–5 µg/m³ xen giữa các ngày ô nhiễm; đối chiếu CAMS cho thấy không khí không sạch. Đó là lỗi đo, đã bị quy tắc QC Q11 loại (`data_card.md` 5.29).
6. 🔒 Mạng trạm Hà Nội không ghi giấy phép trên OpenAQ: **không đăng lại dữ liệu thô** ra ngoài nhóm.

---

## 4. Hành trình của dữ liệu

> ❓ **Mục này trả lời:** File thô thành bảng phân tích qua những bước nào? · Nên đọc bảng nào? · Dòng nào được giữ?

```
data/raw/        tải về, bất biến, không bao giờ sửa
   │  aqp transform build-hourly
data/interim/    openaq_hourly.parquet, stations.csv
   │  aqp transform qc
data/processed/  hourly_qc.parquet        ← nguồn sự thật cho số đo
   │  transform daily / weather / fires
data/processed/  daily, weather_hourly, fire_points, fire_days
   │  integrate features / features-daily
data/processed/  features_hourly, features_daily   ← phân tích đọc từ data/processed
   │  analysis deweathering
data/processed/  deweathered.parquet      (dự đoán ngoài mẫu và phần dư của deweathering)

data/extension/  trạm Đại sứ quán 1/2016 → 10/2022, cùng bố cục raw/ và processed/
   raw/          thời tiết, điểm cháy của những năm đó (aqp ingest history); PM2.5 lấy từ data/raw/openaq
   processed/    hourly_qc, daily (aqp transform history-qc), features_daily (aqp integrate history-features)
```

Sơ đồ đầy đủ nằm ở `ARCHITECTURE.md` mục 2.

> ⚠️ `data/extension/` là **gốc riêng**, không trộn vào `data/raw/`: các bước `transform weather` và `transform fires` đọc mọi file trong thư mục raw của chúng, nên file của những năm cũ sẽ lặng lẽ làm đổi bảng của các phân tích đã xong.

### 4.1 Các bảng bạn sẽ dùng

| Bảng (`data/processed/`) | Một dòng là | Dùng khi |
|---|---|---|
| `hourly_qc.parquet` | trạm × **chất** × giờ UTC (long format) | Cần số đo theo giờ kèm cờ QC |
| `daily.parquet` | trạm × chất × ngày giờ VN | Thống kê theo ngày, đếm ngày vượt ngưỡng |
| `weather_hourly.parquet` | trạm × giờ UTC, đủ mọi giờ | Thời tiết đầy đủ, kể cả giờ trạm không đo |
| `fire_points.parquet`, `fire_days.parquet` | một điểm cháy; một ngày UTC | Phân tích cháy |
| `features_hourly.parquet` | trạm × giờ **có số đo** (wide format) | Bảng ghép sẵn: chất, thời tiết, cháy, lịch. Cho Q2, Q3 |
| `features_daily.parquet` | trạm × ngày có PM2.5 | Bảng ghép sẵn theo ngày, có nhóm thời tiết. Cho Q4, Q6 |
| `deweathered.parquet` | một ngày của trạm Đại sứ quán | Dự đoán ngoài mẫu và phần dư của deweathering |

Kích thước tại 2026-12-04: `hourly_qc` 678.461 dòng và 38 trạm; `daily` 33.567; `weather_hourly` 1.332.432; `features_hourly` 174.965; `features_daily` 8.298 (5.910 ngày PM2.5 hợp lệ); `deweathered` 3.387. Phần `data/extension/processed/`: `hourly_qc` 40.842, `daily` 1.904, `features_daily` 1.903. Danh sách cột: `data_card.md` mục 3, 3b, 3c và docstring của `integrate/features.py`.

### 4.2 Theo dõi một giờ đo từ đầu đến cuối

1. OpenAQ lưu mỗi trạm mỗi ngày một file `csv.gz`. `ingest/openaq_archive.py` tải nguyên về `data/raw/openaq/`.
2. `build_hourly.py` giữ trạm nằm trong khung tọa độ Hà Nội, bỏ bản ghi trùng, coi giá trị ≤ −50 (mã kiểu −999) là không có dữ liệu, rồi lấy trung bình theo giờ UTC. Nó ghi thêm `n_raw` (số bản ghi thực có) và `n_expected`.
3. `qc.py` gắn `qc_level` và `qc_reasons`. **Không xóa dòng nào.**
4. `daily.py` đổi giờ UTC sang ngày giờ Việt Nam. Ngày có từ 18/24 giờ dùng được mới có giá trị; ít hơn thì `value` là NaN nhưng dòng vẫn còn để đếm độ phủ.
5. `integrate/features.py` ghép thời tiết đúng ô ERA5 của trạm, đếm điểm cháy 24 giờ gần nhất, thêm lịch (mùa, kỳ nghỉ, ngày làm việc, giờ cao điểm).

Những năm trước giai đoạn nghiên cứu của trạm Đại sứ quán đi theo đường riêng: `transform/history_qc.py` dùng lại các bước trên (cùng quy tắc QC áp được cho một trạm, kể cả Q11), rồi `integrate/history_features.py` ghép thời tiết và điểm cháy theo ngày.

### 4.3 QC: phần cần hiểu kỹ nhất

| Mức | Nghĩa | Phân tích chính | Sensitivity |
|---|---|---|---|
| 🟢 `ok` | Không vi phạm quy tắc nào | Giữ | Giữ |
| 🟡 `suspect` | Có dấu hiệu đáng ngờ, bằng chứng yếu | **Giữ** | Bỏ |
| 🔴 `invalid` | Bằng chứng mạnh là sai | Bỏ | Bỏ |

Do đó:

- 📊 **Phân tích chính:** `qc_level != "invalid"`
- 🔁 **Sensitivity analysis:** `qc_level == "ok"`

Với PM2.5 hiện có 84,0 % số giờ `ok`, 9,1 % `suspect` và 6,8 % `invalid`. Bảng đầy đủ của 11 quy tắc (mức, chất áp dụng, logic, lý do) nằm ở `transform/qc.py` (biến `RULES`) và `reports/data_quality.md`. Quy tắc gồm ba nhóm:

| Nhóm | Quy tắc |
|---|---|
| Xét **riêng một chuỗi** | Giá trị âm (Q1), vượt khoảng (Q2), giờ thiếu bản ghi (Q3), giá trị đứng yên nhiều giờ (Q4), CO dưới sàn (Q9) |
| **So với các trạm khác** | Tháng không đồng biến với cả mạng (Q5, Q6), đỉnh nhọn chỉ một trạm có (Q7), PM2.5 lớn hơn PM10 (Q8), khí của trạm không qua sàng lọc PM2.5 (Q10) |
| **So với các ngày xung quanh** của chính trạm | Chuỗi ≥ 2 ngày trung bình ≤ 6 µg/m³ giữa các ngày ≥ 15 µg/m³ (Q11) |

> 💡 **Ví dụ thật:** trạm 2161292 trong tháng 2–3/2024 đọc thấp bất thường so với các trạm lân cận. Từng giá trị trông hợp lý, nên quy tắc xét riêng một chuỗi không bắt được; quy tắc so theo tháng mới bắt được. QC được kiểm tra trên những lỗi đã biết như vậy (`reports/data_quality.md` mục 4).

> 💡 **Ví dụ thứ hai:** Q11 ra đời từ error analysis của deweathering. 7 trong 10 ngày model sai nhiều nhất thuộc ba chuỗi ngày đo 2–5 µg/m³ ở trạm Đại sứ quán; CAMS cho thấy những ngày đó không khí không sạch. Sau khi thêm Q11 và chạy lại, R²_cv của model từ 0,49 lên 0,54, và kết luận so sánh boosting với Ridge đổi chiều. Ngưỡng của Q11 đặt theo chính các chuỗi đã thấy, nên chưa có phép kiểm độc lập.

> ⚠️ **Lưu ý:** QC của khí yếu hơn PM: không có phép so theo tháng giữa các trạm, và mức nền của một số trạm dịch theo tháng. Khi phân tích tương quan khí, tính **trong từng trạm-tháng** (`data_card.md` 5.14).

---

## 5. Giải mã các mã quy tắc

> ❓ **Mục này trả lời:** Q5, F4, DF3… là gì và nằm ở file nào?

Code và tài liệu gọi quy tắc bằng mã; nội dung đầy đủ nằm trong docstring của file. Các phân tích làm sau có thêm **tên ngắn của cách tính** (cột thứ hai), dùng trong `problem.md` mục 2.1 và `ARCHITECTURE.md`.

| Mã | Tên ngắn · bước | File (tính từ `src/aqp/`) |
|---|---|---|
| B1–B6 | Raw → giờ | `transform/build_hourly.py` |
| **Q1–Q11** | **Quy tắc QC** | `transform/qc.py` |
| HQ1–HQ5 | Giờ, QC, ngày của trạm Đại sứ quán trước giai đoạn | `transform/history_qc.py` |
| D1–D4 | Giờ → ngày | `transform/daily.py` |
| W1–W5 | Thời tiết | `transform/weather.py` |
| F1–F6 | Điểm cháy | `transform/fires.py` |
| I1–I6 | Bảng tích hợp theo giờ | `integrate/features.py` |
| DF1–DF6 | Bảng tích hợp theo ngày | `integrate/features_daily.py` |
| HF1–HF4 | Bảng theo ngày của những năm trước | `integrate/history_features.py` |
| M1–M4 | Đếm ngày đối chứng cho Q4 | `profiling/matchability.py` |
| X1–X3 | So hai nguồn đo và CAMS | `profiling/cross_source.py` |
| G1–G6 | Kiểm chỗ trống theo từng trạm | `profiling/missingness.py` |
| T1–T3 | Kiểm tra nhãn thời gian | `profiling/timestamps.py` |
| Y1–Y5, E1–E4 | Q1 | `analysis/q1_cycles.py`, `analysis/q1_extras.py` |
| K1–K7 | Q2 | `analysis/q2_weather.py` |
| F1–F7 | Q3 | `analysis/q3_fires.py` |
| H1–H7 | Q4 | `analysis/q4_holidays.py` |
| T1–T6 | Q4M (bước 1 là `q4m_precision.py`) | `analysis/q4m_tet_years.py` |
| V1–V6 | Q6 | `analysis/q6_exceedance.py` |
| M0–M2, W1–W7, D1–D2 | DW · deweathering (M0–M2 là ba model) | `analysis/deweathering.py` |
| E1–E5 | DW-E · đánh giá bổ sung của deweathering | `analysis/deweathering_eval.py` |
| S1–S5 | Gộp mọi kiểm định | `analysis/all_tests.py` |
| V1 | Kiểm "không đổi chiều" (tiêu chí 1.6.2) | `analysis/verdicts.py` |
| M1–M5 | MC · ghép so với deweathering | `analysis/method_check.py` |
| A1–A4 | AC · NO₂, CO trong các đợt nghỉ | `analysis/activity_check.py` |
| C0–C3 | CV · ngày Covid | `analysis/covid_check.py` |
| F1–F5 | FP · Q1, Q6 với nhóm trạm cố định | `analysis/panel_check.py` |
| V0–V3 | MV · thời tiết nhiều biến | `analysis/multivariate.py` |
| X1–X3 | EX · vượt ngưỡng theo thời tiết | `analysis/exceedance_weather.py` |
| S1–S3 | DS · mô tả bổ sung | `analysis/descriptive.py` |
| B0–B3 | MB · ngày thiếu của Q6 | `analysis/missing_bounds.py` |
| K1–K4 | CK · ngày sạch đơn lẻ so với CAMS EAC4; số trước/sau Q11 | `analysis/clean_days_check.py` |
| N0–N6 | NB · lớp biên ban đêm: tương quan, hồi quy, Q2 phụ (cả trên ngày khô), ô cảnh báo | `analysis/night_blh.py` |
| N1–N5 | Chuẩn hóa ở nền tảng | `platform/spark/normalize.py` |
| I1–I4 | Nạp hàng loạt ở nền tảng | `platform/ingest/s3_bulk.py` |
| F1–F4 | Nạp FIRMS vào landing ở nền tảng | `platform/ingest/firms_landing.py` |

> ⚠️ **Mã trùng nhau.** Một mã chỉ có nghĩa **trong file của nó**: F3 có thể là quy tắc điểm cháy (`fires.py`), quy tắc của Q3 (`q3_fires.py`), của `panel_check.py` hay của `firms_landing.py`; tương tự B, D, E, I, M, S, T, V, W, X. Khi viết hay trao đổi, luôn ghi kèm file hoặc tên ngắn, ví dụ "`fires.py` F3" hay "FP F3".

> ⚠️ **Dễ nhầm nhất:** `Q1`–`Q7` còn là **câu hỏi nghiên cứu** trong `problem.md`. "Q5" trong `qc.py` là quy tắc kiểm tra theo tháng; "Q5" trong `problem.md` là câu hỏi về dấu vân tay nguồn thải. Hãy nói rõ "quy tắc QC Q5" hay "câu hỏi Q5".

---

## 6. Định nghĩa dùng chung

> ❓ **Mục này trả lời:** Làm sao để hai người tính ra cùng một con số?

📌 Mọi người phải dùng **cùng** định nghĩa; nếu không hai người sẽ ra hai con số cho cùng một câu hỏi. Bản chính thức: `problem.md` mục 2.3 và 3.2.

| Khái niệm | Định nghĩa |
|---|---|
| Giai đoạn nghiên cứu | 01/11/2022 → 31/10/2026, giờ Việt Nam (`config.STUDY_START`, `STUDY_END`; mốc cuối là exclusive) |
| **Giai đoạn chính** | 01/02/2024 → 31/01/2025 (`config.MAIN_START`, `MAIN_END`; mốc cuối là exclusive) |
| Những năm trước giai đoạn | Chỉ trạm Đại sứ quán, 1/2016 → 10/2022, trong `data/extension/`; chỉ dùng cho Q4M, deweathering và các phép kiểm dựa trên chúng |
| Giờ dùng được | `qc_level != "invalid"` |
| Ngày hợp lệ | ≥ 18/24 giờ dùng được, theo ngày giờ VN |
| Tầng **core** | Trạm chạy ≥ 300 ngày và data capture ≥ 70 % trong giai đoạn chính (PM2.5: 9 trạm) |
| Tầng **extended** | Mọi trạm, chỉ tính ngày hợp lệ. Kết quả chính chạy ở đây, rồi chạy lại trên core |
| Mùa | Đông 12–2, xuân 3–4, hè 5–8, thu 9–11 |
| Giờ cao điểm | 7–9 giờ và 17–19 giờ, ngày làm việc |
| Vùng cháy | `rrd` (đồng bằng sông Hồng), `north_mountains` (miền núi phía Bắc), `r300` (bán kính 300 km, sensitivity) |
| Phía đầu gió | Hướng từ Hà Nội tới điểm cháy lệch không quá 45° so với hướng gió thổi tới |

> 🚫 Phạm vi địa lý, khung thời gian và đường dẫn đều khai báo ở [`src/aqp/config.py`](../src/aqp/config.py). Đừng gõ lại các hằng số này ở chỗ khác.

---

## 7. Cài đặt và chạy

> ❓ **Mục này trả lời:** Chạy test và pipeline trên máy mình thế nào?

### 7.1 Chạy test trước, chưa cần dữ liệu hay key

Cần Python ≥ 3.12.

```bash
python -m pip install -r requirements-dev.txt
python -m pip install -e .
python -m pytest -q
```

> 💡 Khi chưa có `data/`, các test cần dữ liệu tự skip, và test Spark cũng skip nếu máy không có `pyspark`. Không được có test nào fail hay error.

### 7.2 Có dữ liệu bằng một trong hai cách

🅰️ **Cách A: nhận thư mục `data/` từ đồng đội** qua kênh riêng của nhóm. Chép vào gốc repo là phân tích được ngay. Nhớ lấy cả `data/extension/` (những năm trước giai đoạn, cần cho Q4M và deweathering). Để chạy lại pipeline và test cần `data/raw/openaq`, `openaq_meta`, `weather`, `firms_area`, `cams` (tổng khoảng 240 MB); các bảng `processed/` thêm khoảng 72 MB. Nhanh nhất và mọi người có **cùng số liệu**. Không đưa dữ liệu lên nơi công khai. Muốn chạy lại `transform weather` thì cần cài thêm `pip install -e ".[cds]"` để đọc file CDS.

🅱️ **Cách B: tự dựng lại từ nguồn.** Chuẩn bị key trước:

| Biến trong `.env` | Lấy ở đâu | Ghi chú |
|---|---|---|
| `OPENAQ_API_KEY` | Tài khoản OpenAQ | Cho metadata trạm |
| `FIRMS_MAP_KEY` | NASA FIRMS (map key) | Cho điểm cháy; nền tảng cũng dùng key này (mục 9). `FIRMS_API` không bắt buộc, chỉ để chọn máy chủ FIRMS dự phòng |
| `CDSAPI_URL`, `CDSAPI_KEY` | Tài khoản Copernicus CDS | Phải chấp nhận licence ERA5 trên web một lần. Cùng key dùng được cho ADS (CAMS EAC4), nhưng licence EAC4 cũng phải chấp nhận trên web ADS |
| `S3_ACCESS_KEY`, `S3_SECRET_KEY` | **Tự đặt** | Chỉ dùng cho nền tảng (mục 9) |

> 🔒 Mỗi người dùng key của mình. Không gửi `.env` cho nhau và không commit nó.

Chạy **đúng thứ tự sau** (thứ tự này theo phụ thuộc thật giữa các bước; lưu ý `weather` phải chạy sau `build-hourly`). Bản có ghi chú đầu ra của từng lệnh: `README.md`, mục "Chạy lại từ đầu".

```bash
cp .env.example .env                     # rồi điền key
python -m pip install -e ".[cds]"

# 1. Thu thập
aqp ingest openaq-locations              # metadata trạm
aqp ingest openaq-archive --hanoi        # số đo thô
aqp transform build-hourly               # tạo stations.csv, bước sau cần
aqp ingest openaq-periods                # bằng chứng nhãn thời gian (cần key, khoảng 15 phút)
aqp profile timestamps                   # phải thành công trước khi đi tiếp
aqp ingest weather
aqp ingest cams
aqp ingest firms-area
aqp ingest era5-blh                      # có thể phải chờ hàng đợi CDS nhiều giờ

# 2. Làm sạch và tích hợp
aqp transform qc
aqp transform daily
aqp transform weather
aqp transform fires
aqp profile capture
aqp integrate features
aqp integrate features-daily
aqp profile matchability                 # Q4: có đủ ngày đối chứng không
aqp profile cross-source                 # hai nguồn đo và CAMS
aqp profile missingness                  # chỗ trống từng trạm có gắn với mức ô nhiễm không

# 3. Những năm trước giai đoạn (trạm Đại sứ quán)
aqp ingest history
aqp transform history-qc
aqp integrate history-features

# 4. Phân tích
aqp analysis q1
aqp analysis q2
aqp analysis q3                          # khoảng 3 phút
aqp analysis q4                          # khoảng 10 phút
aqp analysis q4m-precision               # Q4M bước 1: chỉ đợt placebo
aqp analysis q4m                         # Q4M bước 2: các lần Tết
aqp analysis deweathering                # khoảng 2 phút
aqp analysis deweathering-eval           # khoảng 10 phút
aqp analysis all-tests                   # gộp mọi kiểm định
aqp analysis method-check
aqp analysis activity-check              # sau q4
aqp analysis covid-check                 # sau q4m và deweathering
aqp analysis panel-check
aqp analysis multivariate
aqp analysis exceedance-weather
aqp analysis descriptive
aqp analysis missing-bounds
aqp ingest cams-eac4                     # chỉ cho bước sau; cần key và licence EAC4 trên ADS
aqp analysis clean-days-check            # ngày sạch đơn lẻ so với CAMS EAC4
aqp analysis night-blh                   # lớp biên ban đêm
aqp analysis q6
aqp analysis synthesis                   # chạy sau cùng: đọc kết quả của mọi phân tích trên

python -m pytest -q
```

- 🚫 **Không bỏ bước `era5-blh`.** Thiếu nó, `transform weather` chỉ cảnh báo và để trống lớp biên 1–6/2024, nhưng `integrate features-daily` sẽ **dừng** vì thiếu giờ lớp biên.
- 🔁 **Đổi QC thì chạy lại cả chuỗi phía sau.** Ví dụ khi thêm Q11 phải chạy lại: `history-qc` → `history-features` → `qc` → `daily` → `features` → `features-daily` → `deweathering` → `deweathering-eval`, rồi các phân tích đọc chúng và `all-tests`, `synthesis`.
- 💡 `aqp ingest cams-eac4` (CAMS tái phân tích) chỉ tải các cửa sổ cố định quanh những ngày đáng ngờ; chỉ `clean-days-check` đọc nó, và kết quả của bước này không đổi quy tắc QC nào.
- ⏳ Hàng đợi CDS từng mất 5–13 giờ cho một yêu cầu (11/2026). Đừng chạy hai job tải cùng lúc; code có lock file để chặn.
- ⚠️ Tự dựng lại có thể ra số **hơi khác** tài liệu: nguồn bên ngoài có thể bổ sung hoặc xử lý lại dữ liệu sau ngày tài liệu được viết. Nếu cần khớp tuyệt đối thì dùng cách A.
- 💡 Không cài được lệnh `aqp`: dùng `PYTHONPATH=src python -m aqp <stage> <step>` (PowerShell: đặt `$env:PYTHONPATH="src"` trước).
- 📁 Muốn để dữ liệu ở chỗ khác: `--data-dir` hoặc biến `AQP_DATA_DIR`. Khi đó cần chép cả `data/external/` sang. Thư mục báo cáo: `AQP_REPORTS_DIR`.
- 🐳 Docker: xem `README.md`, mục "Chạy bằng Docker".

### 7.3 Kiểm tra mình đã sẵn sàng

Đoạn này chỉ đếm số trạm, không xem nồng độ:

```python
import pandas as pd
from aqp.config import data_dir

daily = pd.read_parquet(data_dir() / "processed" / "daily.parquet")
valid = daily[(daily.parameter == "pm25") & daily.value.notna()]
per_day = valid.groupby(["source", "date"]).location_id.nunique()
print(len(valid))                      # số trạm-ngày PM2.5 hợp lệ
print(per_day.groupby("source").describe())
```

---

## 8. Bản đồ code

> ❓ **Mục này trả lời:** File nào làm việc gì? · Nên đọc code theo thứ tự nào?

```
src/aqp/
  config.py        khung thời gian, khung Hà Nội, đường dẫn, đọc secret
  http.py          tải có retry và rate limit
  cli.py           bảng ánh xạ lệnh `aqp <stage> <step>` → module
  ingest/          nguồn ngoài → data/raw/ (history → data/extension/raw/)
  profiling/       độ phủ, data capture, tầng trạm, nhãn thời gian, chỗ trống
  transform/       làm sạch: build_hourly, qc, daily, weather, fires, history_qc
  integrate/       ghép thành bảng cho phân tích: features, features_daily, history_features
  analysis/
    stats.py, verdicts.py            dùng chung: block bootstrap; từ vựng phán quyết
    q1_cycles.py, q1_extras.py       Q1
    q2_weather.py, q3_fires.py       Q2, Q3
    q4_holidays.py                   Q4
    q4m_precision.py, q4m_tet_years.py   Q4M bước 1, bước 2
    q6_exceedance.py                 Q6
    deweathering.py, deweathering_eval.py   phần ML
    all_tests.py, synthesis.py       gộp kiểm định; trả lời câu hỏi chính
    method_check.py, activity_check.py, covid_check.py, panel_check.py,
    multivariate.py, exceedance_weather.py, descriptive.py, missing_bounds.py,
    clean_days_check.py, night_blh.py   kiểm bổ sung
platform/          nền tảng: ingest/ (nạp hàng loạt), spark/ (job batch), stream/, dashboard/, scenarios/
tests/unit/        chạy không cần dữ liệu (dữ liệu giả nhỏ)
tests/data/        kiểm tra trên dữ liệu thật hoặc file lập tay
tests/platform/    test Spark, chạy trong image Spark
data/external/     file lập tay, có trong git
reports/           đầu ra sinh tự động, có commit để review; không sửa tay
references/        PDF văn bản gốc, không commit; nguồn tải ghi trong data card
```

📖 **Cách đọc một module:** mở đầu file có docstring theo mẫu **Reads → Writes → Rules → CLI**. Đọc docstring trước, rồi hàm `run(root)` (điểm vào mà CLI gọi), rồi tới các hàm con. Test cùng tên trong `tests/unit/` cho thấy input và output mong đợi bằng ví dụ nhỏ.

🧭 **Thứ tự đọc gợi ý:** `config.py` → `cli.py` → `transform/build_hourly.py` → `transform/daily.py` (ngắn và rõ) → `transform/qc.py` → `integrate/features.py` → một phân tích ngắn (`analysis/q6_exceedance.py`) → `analysis/verdicts.py` → phần còn lại.

`ingest/openaq_inventory.py` hơi khác các module khác: nó đo quy mô kho OpenAQ châu Á (chỉ liệt kê tên và kích thước file) cho phần nền tảng, không thuộc pipeline Hà Nội. `ingest/firms_country.py` chỉ còn để đối chiếu; phân tích dùng `firms_area.py`.

---

## 9. Phần nền tảng (`platform/`)

> ❓ **Mục này trả lời:** Vì sao cần nền tảng big data? · Phần nào đã chạy được?

**Kiến trúc Lambda** gồm hai luồng: **batch layer** xử lý toàn bộ lịch sử (chính xác, chậm), và **speed layer** xử lý dữ liệu mới đến (nhanh, tạm thời). Tầng phục vụ ghép kết quả của hai luồng.

| Tầng | Ý nghĩa | Công nghệ |
|---|---|---|
| Bronze (`landing`) | File thô `csv.gz`, bất biến | Cloudflare R2 (S3 API) |
| Silver (`curated`) | Parquet đã chuẩn hóa, giờ UTC, bỏ trùng | Spark ghi |
| Batch view, speed layer | Bảng gộp; luồng live | Kế hoạch (Spark, Kafka, Redis) |

Vì sao cần Spark: kho OpenAQ của 20 nước châu Á được đo là khoảng 5,33 triệu file rất nhỏ (5,19 GB nén). Đây là bài toán **small files** điển hình. Lý do chọn Cloudflare R2 và các phương án đã loại: `ARCHITECTURE.md` mục 5.

✅ **Hiện có:**

| Thành phần | Việc |
|---|---|
| `compose.yaml` profile `batch` | Job nạp và Spark batch, đọc ghi Cloudflare R2 |
| `platform/ingest/s3_bulk.py` (service `bulk-ingest`) | Tải thẳng từ kho OpenAQ công khai vào `landing` (không qua `data/raw/`), tạo bucket nếu chưa có, chạy lại thì chỉ tải phần còn thiếu (quy tắc I1–I4) |
| `platform/spark/normalize.py` | `landing` → `curated`, quy tắc N1–N5, chạy lại cho cùng kết quả; `--verify` đọc lại và in checksum |
| `platform/spark/small_files.py` | Đo cùng một truy vấn trên `landing` và trên `curated` (kịch bản S10) |

🚧 **Đang làm:** `platform/ingest/firms_landing.py` nạp điểm cháy FIRMS (VIIRS S-NPP và MODIS, hộp 97–110 E, 5–24 N, phủ VN, LA, KH, TH, 2019-01 → 2026-10) thẳng vào `s3://landing/firms/area/<sensor>/`, không lưu bản sao trên máy. Mỗi lần gọi API lấy 5 ngày; phần đã có bản chuẩn (SP) và phần gần thời gian thực (NRT) không trộn trong một lần gọi. Quy tắc F1–F4: bucket là checkpoint (chạy lại không tải lại), chỉ ghi khi câu trả lời đúng là CSV FIRMS, dừng sau 5 lần gọi hỏng liên tiếp, và không bao giờ in URL vì URL chứa key. Dùng chung image và service `bulk-ingest`. Test chạy không cần mạng (`tests/unit/test_firms_landing.py`, 6/6). **Chưa nạp được:** ngày 2026-12-05, mạng đang dùng không vào được máy chủ FIRMS qua cổng 443 (`--dry-run` báo `URLError`); chạy từ mạng khác. Dữ liệu FIRMS đã có trong `data/raw/firms_area` của phần phân tích **không dùng thay được**: hộp của nó (100–111 E, 16–26 N) không chứa trạm nào ở KH và chỉ 82/656 trạm ở TH.

```bash
# cần Docker, và .env.r2 (S3_ENDPOINT, S3_REGION, S3_ACCESS_KEY, S3_SECRET_KEY, tên bucket)
docker compose --env-file .env.r2 --profile batch run --rm bulk-ingest --countries VN,LA,KH,TH --from 2019-01 --to 2026-10 --workers 64
docker compose --env-file .env.r2 --profile batch run --rm --entrypoint python bulk-ingest firms_landing.py --dry-run   # FIRMS; bỏ --dry-run để nạp
docker compose --env-file .env.r2 --profile batch run --rm spark normalize.py --verify
docker compose --profile batch run --rm --entrypoint python3 spark -m pytest -q tests/platform
```

`bulk-ingest` cần `data/interim/s3_inventory_asia.parquet` (danh sách file) và `data/raw/openaq_meta/locations_asia.json` (danh mục trạm). Cả hai do `aqp ingest openaq-inventory` tạo; lệnh này liệt kê toàn bộ kho châu Á nên chạy lâu hơn nhiều so với các bước Hà Nội. Nếu bạn chạy theo mục 7.2 thì chưa có hai file này. Thêm `--dry-run` để xem còn bao nhiêu file, hoặc `--limit N` để chạy thử.

💡 **Cấu hình kho:** khai báo `S3_ENDPOINT`, `S3_REGION`, `LANDING_BUCKET`, `CURATED_BUCKET` và key trong `.env.r2` (không commit; mẫu ở cuối `.env.example`), rồi chạy mọi lệnh với `--env-file .env.r2`. Riêng nạp FIRMS thêm cả `--env-file .env` để có `FIRMS_MAP_KEY`. Chi tiết: `ARCHITECTURE.md`.

📏 **Số đo đầu tiên** (VN, LA, KH, TH 2019-01 → 2026-10, trên R2; đầy đủ ở `ARCHITECTURE.md` mục 3): `landing` có 505.614 object (463 MB), liệt kê mất 363 s và truy vấn mẫu mất 2.278 s; `curated` có 304 object (193 MB), liệt kê 0,7 s và cùng truy vấn 14,3 s, cùng số dòng và cùng checksum. Đọc file nhỏ qua mạng tốn kém nên Spark chạy `local[32]` để có nhiều kết nối song song.

> ⚠️ Volume Docker nằm trên ổ hệ thống, không nằm trên ổ chứa repo. Kiểm tra chỗ trống trước khi nạp phạm vi lớn (`ARCHITECTURE.md`, nhật ký 2026-11-28).

---

## 10. Quy ước làm việc

> ❓ **Mục này trả lời:** Được và không được làm gì khi sửa code hoặc phân tích?

### 10.1 Quy tắc dữ liệu và code

1. 🚫 **Không sửa `data/raw/`.** Script tải bỏ qua file đã có. Dữ liệu của những năm trước giai đoạn vào `data/extension/raw/`, không vào `data/raw/`.
2. 📥 **Phân tích chỉ đọc từ `data/processed/`** (và `data/extension/processed/`), không đọc raw. Mỗi con số trong báo cáo phải truy được về một script; không lọc tay.
3. 🚩 **Không xóa dữ liệu, chỉ gắn cờ.**
4. 🧪 **Phát hiện lỗi dữ liệu mới** → thêm quy tắc vào `qc.py` **và** thêm test, rồi chạy lại cả chuỗi phía sau (mục 7.2).
5. 🗺️ **Thêm, xóa, đổi input/output của module** → cập nhật `ARCHITECTURE.md` trong cùng lần thay đổi. Test `test_architecture.py` bắt được module chưa được nhắc tên; nó không kiểm được mô tả input/output, phần đó bạn tự giữ đúng.
6. 🧾 **Đổi số liệu hoặc bảng** → cập nhật `data_card.md`.
7. 🤖 **Báo cáo trong `reports/`** được sinh tự động: muốn đổi thì sửa code rồi chạy lại. Kể cả câu chữ: một con số trong câu văn của báo cáo cũng phải đọc từ bảng, không gõ cứng.
8. ↩️ **Giữ file text đầu ra ở dạng LF** để Windows và container cho kết quả giống nhau (`test_portability.py` kiểm `to_csv` và `write_text`).
9. 🔒 **Secret** đọc qua `config.secret()`; không in ra, không ghi vào log hay URL được log.

### 10.2 Quy tắc phân tích

1. 📖 **Đọc `problem.md` trước khi vẽ biểu đồ đầu tiên.** Giả thuyết và cách kiểm định đã được viết trước.
2. 📝 **Muốn đổi câu hỏi, giả thuyết hay tiêu chí** → ghi vào `problem.md` mục 5, kèm lý do và cho biết lúc đổi đã xem số liệu nào.
3. 📌 **Khóa ghép của Q4 đã chốt** trước khi xem PM2.5 (`problem.md` mục 1.5, điểm 6–7). Phương án chính thô hơn cách chia ở mục 2.3; luôn báo cáo số trạm-ngày ghép được và chạy các sensitivity.
4. 🪜 **Phân tích hai bước thì làm đúng thứ tự.** Ví dụ Q4M: bước 1 (`q4m-precision`) chỉ chạy đợt placebo và ghi lại độ chính xác **trước khi** bước 2 so bất kỳ lần Tết nào.
5. 🛡️ Kết quả chính phải đứng vững khi đổi tầng trạm, đổi mức QC và đổi cách chia nhóm thời tiết.
6. 📏 Báo cáo effect size và khoảng tin cậy 95 % trước, p-value sau. Phán quyết dùng đúng từ vựng ở mục 2.3; CI chứa 0 thì đọc CI thành **cận** (mức lớn nhất còn phù hợp với dữ liệu), không viết "không có tác động".
7. 🧮 **`synthesis` không ước lượng gì mới**: nó chỉ đọc bảng của các phân tích. Muốn thêm một câu trả lời thì thêm phân tích trước.

### 10.3 Checklist trước khi gửi thay đổi

- [ ] 🧪 `python -m pytest -q` chạy xong, và bạn giải thích được mọi test fail hoặc skip
- [ ] 🧾 Đã cập nhật `ARCHITECTURE.md`, `data_card.md`, `problem.md` nếu liên quan
- [ ] 🔁 Đổi QC hoặc bảng nền thì đã chạy lại các phân tích phía sau và kiểm lại số trong tài liệu
- [ ] 🔒 Không có `.env`, `.env.<tên>`, file dữ liệu, PDF trong `references/` hay thông tin cá nhân trong danh sách file commit

---

## 11. Bẫy thường gặp

> ❓ **Mục này trả lời:** Lỗi nào dễ mắc mà không có thông báo?

| ⚠️ Bẫy | ❓ Vì sao sai | ✅ Làm đúng |
|---|---|---|
| Quên lọc `qc_level` | Bảng vẫn chứa dòng `invalid` | Lọc `!= "invalid"`. Trong `features_hourly` là cột `<chất>_qc`, ví dụ `pm25_qc`; cột `pm25` vẫn giữ giá trị invalid |
| Nhóm theo ngày bằng cột `utc` | Ngày UTC lệch 7 giờ so với ngày Việt Nam | Dùng `local_date`, hoặc đổi sang `config.TZ` |
| Ghép hai bảng theo ngày rồi ra toàn NaN hoặc 0 dòng | `daily.parquet` dùng cột `date` kiểu datetime; `features_*` dùng cột `local_date` | Đổi tên và kiểm tra kiểu trước khi merge; luôn kiểm số dòng sau merge |
| Điền 0 cho số điểm cháy bị NULL | NULL nghĩa là vệ tinh mất tín hiệu (`fire_missing`) | Giữ NULL, xử lý tường minh |
| Trung bình mọi trạm theo ngày rồi so qua thời gian | Nhóm trạm thay đổi, tạo xu hướng giả | Dùng panel cân bằng hoặc so ghép cặp; luôn ghi số trạm (xem `panel_check`) |
| Nối `us_embassy` với `hanoi_network` | Hai nguồn lệch có hệ thống | Phân tích riêng, so bằng % thay đổi |
| Trộn `data/extension/` vào `data/processed/` | Hai gốc khác giai đoạn và khác quy trình; chép file cũ vào raw làm đổi bảng đã dùng | Đọc hai gốc riêng, ghép có chủ đích như Q4M và deweathering |
| Dùng CAMS lấp chỗ thiếu | CAMS là model, không phản ánh thay đổi hoạt động thật như Tết | Chỉ dùng cột `pm25_cams` để đối chiếu; EAC4 chỉ để kiểm ngày đáng ngờ |
| Coi ngày đo rất thấp là ngày sạch | Ở trạm Đại sứ quán đã thấy chuỗi ngày 2–5 µg/m³ là lỗi đo | Dùng bảng đã QC (Q11 loại chúng); thấy ngày bất thường thì đối chiếu CAMS trước khi tin |
| Tính thời tiết ngày từ `features_hourly` | Bảng đó chỉ có giờ có số đo, trung bình bị lệch | Dùng `features_daily`, hoặc tính từ `weather_hourly` |
| Coi 38 trạm có 38 chuỗi thời tiết khác nhau | Chỉ có 6 ô ERA5 | Coi thời tiết gần như chung cấp thành phố |
| Hiểu sai nhãn giờ | Kho OpenAQ **không cùng một quy ước**: chuẩn là mốc cuối kỳ đo, nhưng trạm Đại sứ quán ghi mốc đầu tới 12/6/2024. Trong bảng đã xử lý, `utc` luôn là **đầu** giờ đo | Dùng bảng đã xử lý. Thêm trạm hoặc khoảng thời gian mới thì chạy `aqp ingest openaq-periods` rồi `aqp profile timestamps`. Phân tích theo giờ chạy thêm bản bỏ trạm 2161292 (`data_card.md` 5.19) |
| Đọc `not supported` thành "không có tác động" | CI chứa 0 chỉ là thiếu bằng chứng; CI vẫn chứa cả tác động vừa phải | Đọc CI thành cận, như `reports/synthesis.md` mục 3 |
| Tin một phép so khi ước lượng đổi dấu giữa các phương án | Tiêu chí 1.6.2 `not met`: dấu của ước lượng là dấu của nhiễu | Chỉ dùng cận xa nhất qua mọi phương án |
| So R²_cv giữa các phân tích | Khác trạm, khác giai đoạn, khác mốc so (mùa hay tháng) và khác cách chia | Chỉ so trong cùng một phân tích |
| Nhắc mã quy tắc không kèm file | Mã trùng giữa các file (mục 5) | Ghi "tên file + mã" hoặc "tên ngắn + mã" |
| Trích lại số cũ trong tài liệu | Một số con số có từ trước khi có QC, hoặc trước một lần chạy lại | Đọc ghi chú ⚠️ trong `data_card.md` mục 5 và nhật ký thay đổi trong `problem.md` mục 5; lấy số từ `reports/` mới nhất |

---

## 12. Chỗ tài liệu và code chưa khớp (tại 2026-12-05)

> ❓ **Mục này trả lời:** Chỗ nào chưa nên tin hoàn toàn?

📌 Ai sửa xong mục nào thì xóa dòng đó.

| Vấn đề | Ảnh hưởng | Hướng sửa |
|---|---|---|
| Khối "Cấu trúc" trong `README.md` chỉ liệt kê các phân tích đầu tiên (Q1, Q2, Q4, Q6) và một phần `reports/` | Người đọc README tưởng repo còn ít phân tích | Cập nhật danh sách theo mục 8 của file này, hoặc chỉ trỏ tới `ARCHITECTURE.md` |

---

## 13. Tự kiểm tra

📝 Trả lời không nhìn lại. Chưa trả lời được câu nào thì đọc lại mục trong ngoặc.

1. ❓ Vì sao không thể so thẳng PM2.5 ngày Tết với ngày thường rồi kết luận về giao thông? (2.3)
2. ❓ `suspect` khác `invalid` thế nào, và mức nào được giữ trong phân tích chính? (4.3)
3. ❓ Một trạm có 17 giờ dùng được trong một ngày: ngày đó có trong `daily.parquet` không, `value` bằng gì? (4.2)
4. ❓ "Q5" có thể chỉ hai thứ nào? Còn "F3" có thể chỉ mấy thứ? (5)
5. ❓ Số điểm cháy là NULL nghĩa là gì? (11)
6. ❓ Bạn thấy kết quả không ủng hộ giả thuyết và muốn đổi cách chia nhóm. Phải làm gì? (10.2)
7. ❓ Bạn thêm một module mới. Cần sửa thêm file nào? (10.1)
8. ❓ Một kiểm định có phán quyết `not supported`. Có được viết "không có tác động" không? Nên viết gì? (2.3, 10.2)
9. ❓ Vì sao dữ liệu 2016–2022 nằm ở `data/extension/` mà không ở `data/raw/`? (4)
10. ❓ Bạn thêm một quy tắc QC. Phải chạy lại những gì? (7.2)

> 🚀 **Việc đầu tiên nên làm:** chạy test (7.1), lấy dữ liệu (7.2), chạy đoạn code ở 7.3, đọc `reports/synthesis.md` để biết dự án đã trả lời được gì, rồi chọn một câu hỏi Q1–Q6 và đọc kỹ dòng của nó trong `problem.md` mục 1.5 và 2.1.
