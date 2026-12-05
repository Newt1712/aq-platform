# Kiến trúc hệ thống — AQ Platform

> **File sống:** cập nhật trong cùng lần thay đổi với code (thêm/xóa script, đổi input/output, thêm nguồn dữ liệu, chốt công nghệ).
> Test `tests/unit/test_architecture.py` sẽ **fail** nếu có module trong `src/aqp/`, `platform/` hoặc `tests/` mà file này không nhắc tới, hoặc nếu đường dẫn cũ (`analysis/...`) quay lại.
> Sơ đồ viết bằng Mermaid (xem trên GitHub hoặc VS Code với extension *Markdown Preview Mermaid Support*).

**Cập nhật lần cuối:** 2026-12-02 (lần 35) · Chú thích: 🟩 đã chạy được · ⬜ kế hoạch (chưa có code)

---

## 1. Toàn cảnh: nền tảng và phân tích trong một repository

`platform/` dựng nền tảng Lambda trên toàn kho OpenAQ; `src/aqp/` phân tích tập con Hà Nội.
Hiện tại phần phân tích **chưa** đọc từ nền tảng mà tự thu thập trực tiếp từ S3 (đường 🟩 bên dưới); khi lớp `curated` của nền tảng sẵn sàng thì đổi nguồn vào.

```mermaid
flowchart LR
    subgraph SRC["Nguồn bên ngoài"]
        S3[("OpenAQ S3 archive<br/>csv.gz theo trạm/ngày")]
        API["OpenAQ v3 API<br/>(metadata, live)"]
        METEO["Open-Meteo ERA5<br/>(thời tiết)"]
        CDS["Copernicus CDS<br/>(ERA5 gốc, lấp lớp biên)"]
        FIRMS["NASA FIRMS<br/>(điểm cháy)"]
        CAMS["CAMS<br/>(PM2.5 model, chỉ đối chiếu)"]
    end

    subgraph BD["platform/ — Lambda"]
        LAND[("Bronze /aq/landing<br/>csv.gz bất biến<br/>SeaweedFS (S3 API, s3a://)")]
        COMP["Spark compaction<br/>+ catalog"]
        CUR[("Silver /aq/curated<br/>Parquet, UTC, µg/m³")]
        BV["Spark batch views"]
        POLL["Live poller"] --> KAFKA[["Kafka ×3"]]
        KAFKA --> SPEED["Structured Streaming<br/>(speed layer)"]
        SPEED --> REDIS[("Redis<br/>alert, speed view")]
        LAND --> COMP --> CUR --> BV
    end

    subgraph DS["src/aqp/ — phân tích Hà Nội"]
        COLLECT["ingest/"]
        RAW[("data/raw<br/>bất biến")]
        CLEAN["transform/<br/>build_hourly → qc → daily<br/>weather (ERA5 + lớp biên CDS)"]
        QC[("data/processed/<br/>hourly_qc.parquet<br/>SOURCE OF TRUTH")]
        INTEG["integrate/features.py (DuckDB)<br/>ghép thời tiết, cháy, lịch"]
        ANA["analysis/<br/>EDA, bootstrap, deweather"]
        REPORT["docs/, reports/<br/>problem.md, báo cáo"]
        COLLECT --> RAW --> CLEAN --> QC --> INTEG --> ANA --> REPORT
    end

    INV["ingest/openaq_inventory.py<br/>kiểm kê châu Á (không tải nội dung)<br/>chuyển sang platform/ khi dựng"]
    S3 --> INV
    DASH["dashboard/<br/>Streamlit (chung)"]

    S3 --> COLLECT
    API --> COLLECT
    METEO -.-> COLLECT
    CDS -.-> COLLECT
    FIRMS -.-> COLLECT
    CAMS -.-> COLLECT
    S3 -.-> LAND
    API -.-> POLL
    CUR -. "thay nguồn khi sẵn sàng" .-> CLEAN
    CLEAN -. "quy tắc QC đưa ngược lại" .-> COMP
    QC -. "export (DuckDB)" .-> DASH
    BV -.-> DASH
    REDIS -.-> DASH

    classDef done fill:#d8f3dc,stroke:#2d6a4f,color:#1b4332
    classDef plan fill:#f1f3f5,stroke:#adb5bd,stroke-dasharray:4 3,color:#495057
    class S3,API,COLLECT,RAW,CLEAN,QC,INV,METEO,CDS,FIRMS,CAMS,INTEG done
    class LAND,COMP,CUR,BV,POLL,KAFKA,SPEED,REDIS,ANA,REPORT,DASH plan
```

---

## 2. Pipeline phân tích hiện tại (chi tiết file)

```mermaid
flowchart TD
    S3[("OpenAQ S3<br/>public, không cần key")] -->|openaq_archive.py| RAWAQ[("data/raw/openaq/<br/>locationid=*/year=*/month=*/*.csv.gz")]
    API["OpenAQ v3 API<br/>OPENAQ_API_KEY trong .env"] -->|openaq_locations.py| META[("data/raw/openaq_meta/<br/>locations_vn.json")]

    RAWAQ -->|coverage.py| COV[("data/interim/<br/>coverage_yearly.csv<br/>coverage_monthly.csv")]
    COV --> GO["Kiểm tra khả thi<br/>GO/NO-GO"]

    RAWAQ --> BH["build_hourly.py<br/>B1 khung thời gian · B2 chỉ Hà Nội<br/>B3 trùng lặp · B4 mã -999/-9999<br/>B6 utc = đầu giờ đo (theo openaq_time_convention.csv) · B5 gộp theo giờ"]
    META --> BH
    BH --> HOURLY[("data/interim/<br/>openaq_hourly.parquet<br/>stations.csv<br/>build_steps.csv")]

    HOURLY --> QCPY["qc.py<br/>Q1–Q11 → qc_level ok/suspect/invalid<br/>không xóa dòng nào"]
    QCPY --> QCT[("data/processed/<br/>hourly_qc.parquet")]
    CONV[("data/external/<br/>openaq_time_convention.csv<br/>ngoại lệ có bằng chứng")] --> BH
    API -->|openaq_periods.py| PER[("data/raw/openaq_api_periods/<br/>kỳ đo theo API")]
    PER --> TS{{"profiling/timestamps.py<br/>so từng bản ghi, 1 bản ghi trái là fail"}}
    CONV --> TS
    RAWAQ --> TS
    QCPY --> DQ["reports/data_quality.md<br/>reports/qc/*.csv<br/>(sinh tự động)"]

    QCT --> TEST{{"pytest tests/<br/>data contract"}}
    QCT --> CAP["capture.py<br/>validity, data capture, tầng trạm"] --> CAPF[("reports/<br/>data_capture.csv")]
    QCT --> DAY["daily.py<br/>D1 ngày giờ VN · D3 ≥ 18/24 giờ dùng được"] --> DAYT[("data/processed/<br/>daily.parquet")]
    ZONE[("data/external/<br/>station_zone.csv<br/>lập tay, có nguồn")]
    WRAW[("data/raw/weather/<br/>era5_*.json, manifest.csv<br/>cds/era5_blh_2024-*.nc")] --> WX["weather.py<br/>W1 khung theo UTC · W2 kiểm đơn vị<br/>W3 lấp lớp biên 1–6/2024 từ CDS<br/>W5 mưa, bức xạ về nhãn đầu giờ"]
    WX --> WXT[("data/processed/<br/>weather_hourly.parquet")]
    FRAW[("data/raw/firms_area/<br/>VIIRS + MODIS, SP/NRT")] --> FX["fires.py<br/>F3 điểm dùng được · F4 ngày S-NPP mất tín hiệu<br/>F5 khoảng cách, góc · F6 vùng"]
    FX --> FXT[("data/processed/<br/>fire_points.parquet<br/>fire_days.parquet")]
    QCT --> INT["integrate/features.py (DuckDB)<br/>I1 khung = số đo · I2 thời tiết · I3 CAMS cột riêng<br/>I4 cháy 24 giờ, phía đầu gió · I5 thiếu = NULL · I6 lịch"]
    WXT --> INT
    FXT --> INT
    ZONE --> INT
    EVT[("data/external/<br/>events.csv")] --> INT
    INT --> FEAT[("data/processed/<br/>features_hourly.parquet")]
    DAYT --> DF["integrate/features_daily.py<br/>DF1 ngày có PM2.5 · DF2 thời tiết đủ 24 giờ<br/>DF3 nhóm thời tiết · DF4 cháy theo ngày · DF5 lịch"]
    WXT --> DF
    FEAT --> DF
    FXT --> DF
    DF --> DFT[("data/processed/<br/>features_daily.parquet")]
    DF --> WG["reports/weather_groups.csv, fire_groups.csv<br/>ngưỡng nhóm thời tiết và mức cháy (sinh tự động)"]
    DFT --> MT["profiling/matchability.py<br/>Q4: đếm ngày đối chứng, không đọc giá trị PM2.5"] --> MTF[("reports/<br/>q4_matchability.csv")]
    DAYT --> XS["profiling/cross_source.py<br/>hai nguồn đo và CAMS"] --> XSF[("reports/<br/>cross_source.csv, cams_check.csv")]
    DAYT --> MS["profiling/missingness.py<br/>G1–G6: chỗ trống từng trạm có gắn với mức ô nhiễm không"] --> MSF[("reports/<br/>missingness.md, missingness/*.csv")]
    DAYT --> Q1["analysis/q1_cycles.py (Q1)<br/>Y1 trung vị thành phố · Y2 mùa · Y3 tuần · Y4 chu kỳ ngày<br/>CI: analysis/stats.py"]
    FEAT --> Q1
    Q1 --> Q1F[("reports/<br/>q1_cycles.md, q1/*.csv<br/>figures/q1_*.png")]
    DAYT --> Q2["analysis/q2_weather.py (Q2)<br/>K1–K7: nhóm thời tiết trong cùng mùa, phương sai giải thích thêm, pollution rose"]
    WXT --> Q2
    WG --> Q2
    Q2 --> Q2F[("reports/<br/>q2_weather.md, q2/*.csv<br/>figures/q2_*.png")]
    FEAT --> Q3["analysis/q3_fires.py (Q3)<br/>F1–F7: tương quan trễ 0–72 giờ với điểm cháy đầu gió, null xáo khối, negative control"]
    Q3 --> Q3F[("reports/<br/>q3_fires.md, q3/*.csv<br/>figures/q3_ccf.png")]
    DAYT --> Q6["analysis/q6_exceedance.py (Q6)<br/>V1–V6: ngày vượt ngưỡng WHO, QCVN; mùa đông"]
    Q6 --> Q6F[("reports/<br/>q6_exceedance.md, q6/*.csv<br/>figures/q6_exceedance.png")]
    DFT --> Q4["analysis/q4_holidays.py (Q4)<br/>H1–H7: ghép ngày đối chứng, CI placebo, hồi quy kiểm tra chéo"]
    Q4 --> Q4F[("reports/<br/>q4_holidays.md, q4/*.csv<br/>figures/q4_effects.png")]
    QCT --> NEXT["⬜ Phân tích Q3, Q5, Q7<br/>đọc DUY NHẤT từ data/processed"]
    DAYT --> NEXT
    FEAT --> NEXT
    DFT --> NEXT

    classDef done fill:#d8f3dc,stroke:#2d6a4f,color:#1b4332
    classDef plan fill:#f1f3f5,stroke:#adb5bd,stroke-dasharray:4 3,color:#495057
    class S3,API,RAWAQ,META,COV,GO,BH,HOURLY,QCPY,QCT,DQ,TEST,CAP,CAPF,DAY,DAYT,ZONE,WRAW,WX,WXT,FRAW,FX,FXT,INT,EVT,FEAT,DF,DFT,WG,MT,MTF,XS,XSF,Q1,Q1F,Q2,Q2F,Q4,Q4F,Q6,Q6F,CONV,PER,TS done
    class NEXT plan
```

---

## 3. Danh mục thành phần

| Thành phần | Script / vị trí | Đọc | Ghi | Trạng thái |
|---|---|---|---|---|
| Tải kho OpenAQ | `src/aqp/ingest/openaq_archive.py` (`aqp ingest openaq-archive --hanoi`: mọi trạm chuẩn trong khung Hà Nội, lấy từ metadata) | S3 `openaq-data-archive`, `locations_vn.json` | `data/raw/openaq/` | 🟩 (38 trạm từ 2026-11-26) |
| Metadata trạm | `src/aqp/ingest/openaq_locations.py` | OpenAQ v3 API, `iso=VN` (không dùng bán kính) | `data/raw/openaq_meta/locations_vn.json` (`locations_hanoi.json` cũ giữ lại, không dùng) | 🟩 |
| Độ phủ (kiểm tra khả thi) | `src/aqp/profiling/coverage.py` | `data/raw/openaq/` | `data/interim/coverage_*.csv` | 🟩 |
| Stage 1: raw → giờ | `src/aqp/transform/build_hourly.py` | raw + metadata | `data/interim/openaq_hourly.parquet`, `stations.csv`, `build_steps.csv` | 🟩 |
| Stage 2: QC | `src/aqp/transform/qc.py` | `data/interim/*` | `data/processed/hourly_qc.parquet`, `reports/data_quality.md`, `reports/qc/*.csv` | 🟩 |
| Stage 3: giờ → ngày | `src/aqp/transform/daily.py` (`aqp transform daily`) | `hourly_qc.parquet` | `data/processed/daily.parquet` (trạm × chất × ngày giờ VN; `value` chỉ có khi ≥ 18/24 giờ `!= invalid`, `value_ok` cho sensitivity) | 🟩 (33.567 trạm-ngày; PM2.5 5.910 ngày hợp lệ) |
| Kiểm tra bảng ngày | `tests/data/test_daily.py` | `daily.parquet`, `hourly_qc.parquet` | — (quy tắc 18 giờ, ngày theo giờ VN, giờ invalid không vào trung bình, khớp tổng với bảng giờ) | 🟩 |
| Stage 3b: bảng thời tiết | `src/aqp/transform/weather.py` (`aqp transform weather`) | `data/raw/weather/era5_<id>.json`, `manifest.csv`, `data/raw/weather/cds/*.nc` | `data/processed/weather_hourly.parquet` (trạm × giờ UTC trong khung nghiên cứu; 10 biến ERA5 giữ đơn vị gốc, gió là m/s; `blh_source` = `open-meteo` / `cds`) | 🟩 (1.332.432 dòng = 38 trạm × 35.064 giờ; 165.984 giờ lớp biên lấy từ CDS = toàn bộ 1–6/2024; không còn ô trống) |
| Quy tắc bảng thời tiết | `tests/unit/test_weather.py` | — (không cần dữ liệu) | — (kiểm đơn vị, giờ UTC, khung giờ, lấp đúng ô ERA5 của trạm, không sửa input) | 🟩 |
| Quy tắc nhãn giờ | `tests/unit/test_hour_labels.py` | — (dữ liệu tự tạo) | — (mốc `datetime` của kho lưu trữ là cuối kỳ đo → `utc` là đầu giờ; mưa và bức xạ ERA5 chuyển về nhãn đầu giờ) | 🟩 |
| Quy ước nhãn thời gian | `data/external/openaq_time_convention.csv` (lập tay, có bằng chứng và nguồn) | — | — | 🟩 (một ngoại lệ: trạm Đại sứ quán tới 12/6/2024) |
| Tải bằng chứng kỳ đo | `src/aqp/ingest/openaq_periods.py` (`aqp ingest openaq-periods`, cần key) | `data/raw/openaq/`, OpenAQ v3 `/sensors/{id}/measurements` | `data/raw/openaq_api_periods/` (mỗi trạm mỗi tháng một ngày; Đại sứ quán toàn bộ lịch sử), bất biến | 🟩 |
| Kiểm tra nhãn thời gian | `src/aqp/profiling/timestamps.py` (`aqp profile timestamps`; quy tắc T1–T3; không cần mạng; thoát mã 1 nếu có bản ghi trái khai báo hoặc trạm chưa có bằng chứng) | archive, bằng chứng API, bảng quy ước, `stations.csv` | `reports/timestamp_check.csv`, `reports/figures/timestamp_convention.png` | 🟩 (37.341 bản ghi, 38 trạm, 0 bản ghi trái khai báo) |
| Quy tắc kiểm tra nhãn | `tests/unit/test_timestamps.py` | — (dữ liệu tự tạo) | — (ngoại lệ giữ nguyên mốc, giờ lặp ở điểm chuyển chỉ tính một lần, phân loại bản ghi, một bản ghi trái là fail) | 🟩 |
| Chặn trên dữ liệu thật | `tests/data/test_time_convention.py` (skip khi không có bằng chứng) | bằng chứng API, bảng quy ước, `openaq_hourly.parquet` | — | 🟩 |
| Kiểm tra bảng thời tiết | `tests/data/test_weather_hourly.py` | `weather_hourly.parquet`, `hourly_qc.parquet`, file CDS gốc | — (mỗi trạm đủ 35.064 giờ, CDS lấp đúng 1–6/2024 và đúng giá trị gốc, khoảng vật lý, gió là m/s, 6 ô lưới) | 🟩 |
| Vùng trạm | `data/external/station_zone.csv` (lập tay, có cột nguồn) | tên/địa chỉ trạm + tọa độ; 12 quận trước 1/7/2025 | — (Q5, Q7) | 🟩 38 trạm: 25 nội thành, 13 ngoại thành |
| Kiểm tra lịch sự kiện | `tests/data/test_events.py` | `events.csv` (trong git, chạy cả khi không có data) | — (cột, vai trò, khoảng ngày không chồng nhau, mùng 1 nằm trong Tết, ngày làm bù là cuối tuần ngoài kỳ nghỉ) | 🟩 |
| Kiểm tra vùng trạm | `tests/data/test_station_zone.py` | `station_zone.csv`, `stations.csv` | — (đủ trạm, vùng khớp quận, khớp kiểm chéo theo khoảng cách) | 🟩 |
| Data capture, tầng trạm | `src/aqp/profiling/capture.py` | `hourly_qc.parquet`, giai đoạn chính 2/2024–1/2025 | `reports/data_capture.csv` | 🟩 |
| Data contract | `tests/data/test_data_contract.py` (skip khi không có `data/`) | `hourly_qc.parquet`, `stations.csv`, `reports/qc/qc_rules.csv` | — | 🟩 |
| Kiểm tra đủ trạm | `tests/data/test_station_coverage.py` | `locations_vn.json`, `data/raw/openaq/`, `config.HANOI_BBOX` | — | 🟩 |
| Kiểm tra file này | `tests/unit/test_architecture.py` | `docs/ARCHITECTURE.md`, `README.md`, `src/aqp/`, `platform/`, `tests/` | — | 🟩 |
| Cấu hình chung | `src/aqp/config.py` | biến môi trường (`AQP_DATA_DIR`, `AQP_REPORTS_DIR`, key), `.env` khi chạy local | — (khung thời gian, giai đoạn chính `MAIN_START`/`MAIN_END`, `HANOI_BBOX`, đường dẫn, secret) | 🟩 |
| HTTP có retry + rate limit | `src/aqp/http.py`: chỉ retry 408/425/429/5xx/lỗi mạng; chờ theo `Retry-After` / `X-Ratelimit-Reset`, nếu không có thì backoff + jitter (tối đa 300 s); log mọi 429 (không lộ URL chứa key); `RateLimiter` (token bucket dùng chung, dừng khi `X-Ratelimit-Remaining: 0`) | — | — | 🟩 |
| Kiểm tra chính sách HTTP | `tests/unit/test_http.py` | — (không cần mạng) | — | 🟩 |
| CLI | `src/aqp/cli.py` (`aqp <stage> <step>`, cài bằng `pip install -e .`) | `--data-dir` / `AQP_DATA_DIR` | — | 🟩 |
| Kiểm tra tính di động | `tests/unit/test_portability.py` | mọi `to_csv` / `write_text` trong `src/` | — (bắt buộc ghi LF để Windows và container cho ra file giống hệt từng byte) | 🟩 |
| Container | `Dockerfile` (target `runtime`: entrypoint `aqp`, user không phải root; target `test`: pytest), `compose.yaml` (service `pipeline`, `test`), `.dockerignore` | volume `./data` → `/data`; `./reports` → `/app/reports`; key truyền lúc chạy qua `${...}` | image `aqp:latest` (442 MB), `aqp:test` (694 MB) | 🟩 (2026-11-26: báo cáo QC giống hệt từng byte giữa Windows và container; bảng QC 678.369 dòng giống hệt) |
| Thời tiết | `src/aqp/ingest/weather.py` | Open-Meteo ERA5 (38 trạm → 6 ô lưới, theo giờ) | `data/raw/weather/era5_<id>.json`, `manifest.csv` | 🟩 (lớp biên 1–6/2024 trống trên Open-Meteo; lấp ở `transform/weather.py`) |
| Lớp biên từ CDS | `src/aqp/ingest/era5_blh_cds.py` (cần `pip install -e ".[cds]"`) | Copernicus CDS `reanalysis-era5-single-levels`, `boundary_layer_height`, cả năm 2024, vùng 20,5–21,5°N × 105,5–106,25°E (key trong `.env`) | `data/raw/weather/cds/era5_blh_2024-<MM>[-<MM>...].nc` (tên file liệt kê các tháng bên trong); `--check` so với Open-Meteo trên 7–12/2024 | 🟩 12/12 tháng; CDS khớp Open-Meteo trên 7–12/2024 (4.416 giờ × 6 ô): r = 0,99999, bias ≤ 0,06 m, chênh tuyệt đối trung bình 1,24 m, lớn nhất 2,5 m (Open-Meteo làm tròn 5 m); CDS lấp đúng 4.368 giờ/ô, không còn giờ nào thiếu (kiểm 2026-11-27). `--check` đọc bằng `open_cds()` (`xr.concat`, không cần `dask`; sửa 2026-11-27) |
| Kiểm tra key của kho S3 | `tests/unit/test_openaq_archive.py` | — (không cần mạng) | — (key lấy từ danh sách S3 là dữ liệu không tin cậy: key lạ, `../`, đường dẫn tuyệt đối bị từ chối, không thành file ngoài `data/`) | 🟩 |
| Kiểm tra job tải ERA5 | `tests/unit/test_era5_blh.py` | — (không cần mạng) | — (gộp tháng thiếu, lock, đọc tháng từ tên file; đọc chung file tháng + file gộp mà không cần `dask`; từ chối file trùng giờ) | 🟩 |
| Điểm cháy (chính) | `src/aqp/ingest/firms_area.py` | NASA FIRMS area API, khung 100–111°E × 16–26°N, VIIRS-SNPP + MODIS, SP rồi NRT sau ngày SP kết thúc (key trong `.env`) | `data/raw/firms_area/<sensor>/<SOURCE>_<ngày>.csv` (mỗi file 5 ngày) | 🟩 (294 + 294 file, 103 MB; VIIRS 1,06 triệu điểm, MODIS 0,27 triệu; S-NPP mất tín hiệu: kiểm tra mẫu 2026-11-24 thấy 3 đợt; quét toàn bộ trong `transform/fires.py` thấy 39 ngày) |
| Điểm cháy (đối chiếu) | `src/aqp/ingest/firms_country.py` | NASA FIRMS, CSV năm: VN, Lào, Trung Quốc | `data/raw/firms/<sensor>/<year>/`, `manifest.csv` | 🟩 chỉ dùng kiểm chứng; không ghép với khung (cắt quốc gia ≠ cắt khung, lệch 23 %) |
| CAMS (đối chiếu) | `src/aqp/ingest/cams.py` | Open-Meteo Air Quality, `cams_global` | `data/raw/cams/cams_hanoi.json` | 🟩 |
| Lịch sự kiện | `data/external/events.csv` (lập tay, có nguồn; cột `role` analysis/exclude, `makeup_workdays`) | báo chí trích thông báo của cơ quan nhà nước | — | 🟩 (Tết 2023–2026, 27/4–1/5/2024; 18/4/2024 và 1/1/2025 chỉ để loại trừ) |
| Ngưỡng chất lượng không khí | `data/external/thresholds.csv` (lập tay từ văn bản gốc trong `references/`) | WHO 2021 Table 0.1; QCVN 05:2023/BTNMT | — (Q6) | 🟩 WHO (29 dòng, có số trang) · 🟩 QCVN 05:2023 Bảng 1 (15 dòng, có `valid_from`/`valid_to`: PM2.5 24 giờ 50 → 45 µg/Nm³ từ 01/01/2026) |
| Stage 3c: làm sạch điểm cháy | `src/aqp/transform/fires.py` (`aqp transform fires`; đọc CSV bằng DuckDB) | `data/raw/firms_area/<sensor>/*.csv` | `data/processed/fire_points.parquet` (mỗi điểm: cảm biến, SP/NRT, `utc`, độ tin cậy l/n/h, `usable`, `dist_km`, `bearing_deg` từ `HANOI_CENTER`, `within_300km`, `region` = `rrd` / `north_mountains` / `other`), `fire_days.parquet` (mỗi ngày UTC: số điểm từng cảm biến, `snpp_missing`) | 🟩 (1.329.852 điểm, 0 trùng; VIIRS dùng được 943.259; **39 ngày S-NPP mất tín hiệu**, gồm 3 đợt trong giai đoạn chính: 30/5–3/6, 10–15/7, 24–27/7/2024) |
| Quy tắc làm sạch điểm cháy | `tests/unit/test_fires.py` | — (không cần dữ liệu) | — (vùng của các địa danh đã biết, góc và khoảng cách, luật F4) | 🟩 |
| Stage 4: bảng tích hợp | `src/aqp/integrate/features.py` (`aqp integrate features`; SQL trên DuckDB) | `hourly_qc.parquet`, `weather_hourly.parquet`, `fire_points.parquet`, `fire_days.parquet`, `data/raw/cams/cams_hanoi.json`, `station_zone.csv`, `events.csv` | `data/processed/features_hourly.parquet` (trạm × giờ UTC có số đo; 6 chất dạng cột + `<chất>_qc`; 11 cột thời tiết; `pm25_cams`; `fires_<vùng>[_up]_24h` cho `rrd`, `north_mountains`, `r300`; `fire_missing`; `local_time`, `local_date`, `local_hour`, `dow`, `season`, `season2`, `event`, `workday`, `rush_hour`) | 🟩 (174.965 dòng = đúng số trạm-giờ của bảng QC, 44 cột; 0 dòng thiếu thời tiết, vùng hay CAMS; kiểm chéo độc lập bằng pandas: 36/36 khớp) |
| Quy tắc bảng tích hợp | `tests/unit/test_features.py` | — (dữ liệu tự tạo 3 ngày) | — (khung = số đo, CAMS không ghi đè, cửa sổ 24 giờ, phía đầu gió, ngày mất tín hiệu là NULL chứ không phải 0, lịch, `utc` giữ múi giờ) | 🟩 |
| Kiểm tra bảng tích hợp | `tests/data/test_features_hourly.py` | `features_hourly.parquet`, `hourly_qc.parquet`, `fire_*.parquet` | — (đủ trạm-giờ, giá trị và cờ QC không đổi, đủ thời tiết, NULL đúng khi thiếu, các ngày mất tín hiệu đã biết, Tết 2025) | 🟩 |
| Stage 4b: bảng theo ngày | `src/aqp/integrate/features_daily.py` (`aqp integrate features-daily`) | `daily.parquet` (PM2.5), `weather_hourly.parquet` (đủ 24 giờ), `features_hourly.parquet` (lịch, vùng), dữ liệu cháy qua các hàm của `integrate/features.py` | `data/processed/features_daily.parquet` (trạm × ngày giờ VN có PM2.5: PM2.5 ngày; tổng điểm cháy phía đầu gió của hai vùng và mức cháy `fire_m2`; gió, hướng gió vector, độ ổn định hướng, mưa, lớp biên 9–17 giờ; nhóm thời tiết mục 2.3 của `docs/problem.md` và các nhóm sensitivity; số điểm cháy theo ngày, NULL khi `fire_missing`; lịch), `reports/weather_groups.csv` (ngưỡng tercile và trung vị theo mùa), `reports/fire_groups.csv` (trung vị mức cháy theo mùa) | 🟩 (8.298 trạm-ngày, 5.910 ngày hợp lệ, 38 trạm, 34 cột; ngưỡng tính trên 13.908 trạm-ngày của giai đoạn chính; 52 ngày `fire_missing` = 39 ngày mất tín hiệu + 13 đợt, vì mỗi đợt chạm thêm một ngày giờ VN) |
| Quy tắc bảng theo ngày | `tests/unit/test_features_daily.py` | — (dữ liệu tự tạo 2 ngày) | — (ngày giờ VN đủ 24 giờ, hướng gió trung bình vector, làm tròn mưa, lớp biên 9–17 giờ, ngưỡng chỉ lấy từ giai đoạn chính, giá trị đúng bằng ngưỡng vào nhóm dưới, góc phần tư, cháy theo ngày giờ VN, ngày mất tín hiệu là NULL, mọi phép ghép phải tìm thấy dòng) | 🟩 |
| Kiểm tra bảng theo ngày | `tests/data/test_features_daily_table.py` | `features_daily.parquet`, `daily.parquet`, `weather_hourly.parquet`, `features_hourly.parquet`, `fire_days.parquet`, `reports/weather_groups.csv` | — (đúng các trạm-ngày PM2.5; thời tiết và ngưỡng tính lại bằng cách thứ hai; nhóm khớp ngưỡng; cháy bằng cửa sổ 24 giờ lúc 23 giờ; lịch khớp bảng giờ) | 🟩 |
| Khả năng ghép đối chứng Q4 | `src/aqp/profiling/matchability.py` (`aqp profile matchability`; quy tắc M1–M4) | `features_daily.parquet` (**không** nạp cột giá trị PM2.5, chỉ `pm25_hours`), `events.csv` | `reports/q4_matchability.csv` | 🟩 (phương án chính, mạng Hà Nội: Tết 2025 ghép được 38/41 trạm-ngày, lễ 30/4/2024 17/45) |
| Quy tắc ghép đối chứng | `tests/unit/test_matchability.py` | — (dữ liệu tự tạo) | — (cửa sổ, panel, ngày đối chứng, cần ≥ 3 đối chứng cùng trạm, khóa NULL không ghép, không đọc giá trị PM2.5) | 🟩 |
| So sánh nguồn đo và CAMS | `src/aqp/profiling/cross_source.py` (`aqp profile cross-source`; quy tắc X1–X3) | `hourly_qc.parquet`, `daily.parquet`, `cams_hanoi.json`, `stations.csv` | `reports/cross_source.csv`, `reports/cams_check.csv` | 🟩 |
| Quy tắc so sánh nguồn | `tests/unit/test_cross_source.py` | — (dữ liệu tự tạo) | — (ghép cùng giờ, lọc theo QC, CAMS chỉ dùng ngày đủ 24 giờ, số mẫu tối thiểu) | 🟩 |
| Kiểm chỗ trống theo trạm | `src/aqp/profiling/missingness.py` (`aqp profile missingness`; quy tắc G1–G6; chạy hơn 5 phút vì bootstrap) | `daily.parquet`, `hourly_qc.parquet` (tầng core) | `reports/missingness.md`, `reports/missingness/*.csv` | 🟩 (ước lượng chính tính lại bằng đoạn code riêng, khớp) |
| Quy tắc kiểm chỗ trống | `tests/unit/test_missingness.py` | — (dữ liệu tự tạo có đáp án) | — (hiệu ứng ngày không đổi khi nhóm trạm đổi, khoảng hoạt động, thống kê tìm đúng chênh lệch đã cài, ba cách đọc, độ dài chỗ trống) | 🟩 |
| Tải dữ liệu các năm trước khung nghiên cứu | `src/aqp/ingest/history.py` (`aqp ingest history`; thời tiết ERA5 và điểm cháy 31/12/2015 – 30/10/2022 cho trạm Đại sứ quán). Ghi vào **thư mục gốc riêng** `data/extension/raw/` vì `transform/fires.py` và `transform/weather.py` đọc mọi file trong thư mục raw | `stations.csv`, API Open-Meteo, API FIRMS (cần `FIRMS_MAP_KEY`) | `data/extension/raw/{weather, firms_area}` | 🟩 (chỉ tải; chưa có bước transform) |
| Quy tắc tải dữ liệu cũ | `tests/unit/test_history.py` | — (không gọi mạng) | — (không ghi vào thư mục raw của khung nghiên cứu, nối liền ngày đầu khung, phủ mỗi ngày đúng một lần) | 🟩 |
| QC dữ liệu cũ của Đại sứ quán | `src/aqp/transform/history_qc.py` (`aqp transform history-qc`; quy tắc HQ1–HQ5; dùng lại hàm của `build_hourly.py`, `qc.py`, `daily.py`) | `data/raw/openaq/locationid={7441,2539}` (trước 11/2022), `openaq_time_convention.csv` | `data/extension/processed/{hourly_qc, daily}.parquet`, `reports/history/*.csv` | 🟩 (bảng giờ và ngày; chưa có thời tiết, điểm cháy ghép) |
| Quy tắc QC dữ liệu cũ | `tests/unit/test_history_qc.py` | — (dữ liệu tự tạo có đáp án) | — (hai ID thành một trạm, bỏ mã mất tín hiệu, không lấy giờ của khung nghiên cứu, cờ vượt khoảng, đứng yên, đỉnh nhọn không có trạm xác nhận) | 🟩 |
| Quy tắc Q11 (chuỗi ngày gần 0) | `tests/unit/test_qc_low_plateau.py` | — (chuỗi tự tạo có đáp án) | — (chuỗi từ 2 ngày bị gắn cờ cả ngày; ngày sạch đơn lẻ, ngày thiếu giờ, giai đoạn sạch không có ngữ cảnh bẩn, dao động thường không bị gắn) | 🟩 |
| Ghép thời tiết và điểm cháy cho ngày cũ | `src/aqp/integrate/history_features.py` (`aqp integrate history-features`; quy tắc HF1–HF4; dùng lại hàm của `transform/weather.py`, `features_daily.py`, `matchability.py`; ngưỡng nhóm lấy từ giai đoạn chính) | `data/extension/raw/weather`, `data/extension/processed/daily.parquet`, `weather_groups.csv`, `features_daily.parquet` (ngày Đại sứ quán 2024–2025) | `data/extension/processed/{weather_hourly, fire_points, fire_days, features_daily}.parquet`, `reports/history/{weather_by_year, fires_by_year, tet_weather_matches}.csv` | 🟩 |
| Quy tắc ghép ngày cũ | `tests/unit/test_history_features.py` | — (dữ liệu tự tạo có đáp án) | — (ngưỡng không tính lại, ngày PM2.5 ngoài khoảng thời tiết bị bỏ và đếm, bỏ mùng 1, cần ≥ 3 đối chứng, ngày không hợp lệ) | 🟩 |
| Chọn máy chủ FIRMS | `src/aqp/ingest/firms_area.py` (biến môi trường `AQP_FIRMS_API`, chỉ nhận hai địa chỉ của NASA vì URL chứa key; mặc định `firms`) · test `tests/unit/test_firms_api.py` | — (test không gọi mạng) | — (địa chỉ khác bị từ chối) | 🟩 (4 lượt gọi 5 ngày từ `firms2` giống hệt file đã có) |
| Tết nhiều năm (Q4M) | `src/aqp/analysis/q4m_tet_years.py` (`aqp analysis q4m`; quy tắc T1–T6; dùng lại H2, H4 của `q4_holidays.py`) và `src/aqp/analysis/q4m_precision.py` (`aqp analysis q4m-precision`, bước 1: chỉ đợt placebo). Bước 2 từ chối chạy nếu chưa có `precision.csv` hoặc phân bố placebo đã khác | `data/extension/processed/features_daily.parquet` (cần cột cháy), `features_daily.parquet` (ngày Đại sứ quán của khung nghiên cứu) | `reports/q4m/*.csv`, `reports/q4m_tet_years.md` | 🟩 (đã chạy 2026-12-01; Tết 2025 ở Đại sứ quán ra +22,4 %, khớp Q4) |
| Quy tắc Q4M | `tests/unit/test_q4m_tet_years.py` (khoảng 1 phút) | — (dữ liệu tự tạo có đáp án) | — (ngày đặc biệt, đếm ghép khớp phép ghép, khoảng gộp, mức giảm nhỏ nhất phát hiện được, thiếu khóa cháy thì dừng, năm phải đúng bản đăng ký, tìm lại hiệu ứng đã cài và độ lệch của so thô, từ chối file độ chính xác cũ) | 🟩 |
| Deweathering bản gọn (phần ML) | `src/aqp/analysis/deweathering.py` (`aqp analysis deweathering`; quy tắc W1–W7; gradient boosting và Ridge, để riêng từng năm; khoảng 2 phút) | bảng thời tiết, ngày và `features_daily` của `data/extension/` và của khung nghiên cứu (trạm Đại sứ quán), `events.csv` | `reports/deweathering.md`, `reports/deweathering/*.csv`, `data/processed/deweathered.parquet`, `models/deweathering/<ngày>/` (file `.joblib` không vào git) | 🟩 |
| Quy tắc deweathering | `tests/unit/test_deweathering.py` (khoảng 1 phút) | — (dữ liệu tự tạo có đáp án) | — (ngày giờ VN, lớp biên ban đêm, biên độ nhiệt, ngày thiếu giờ, độ trễ theo lịch, số ngày khô, không học năm đang đoán, ngày đặc biệt không chấm, tìm thấy tác động của gió hôm qua) | 🟩 |
| Deweathering, đánh giá bổ sung | `src/aqp/analysis/deweathering_eval.py` (`aqp analysis deweathering-eval`; quy tắc E1–E6; chạy sau `deweathering`; boosting chạy 6 tiến trình, mỗi tiến trình một luồng; khoảng 10 phút) | như `deweathering`, và dự đoán ngoài mẫu `data/processed/deweathered.parquet` (dừng nếu không khớp dữ liệu hiện tại) | `reports/deweathering_eval.md`, `reports/deweathering_eval/*.csv` (sai số theo µg/m³, so sánh M2 với Ridge có CI theo cặp, nested CV, phân tích sai số, calibration theo mức dự đoán), `reports/figures/deweathering_eval.png` | 🟩 |
| Quy tắc đánh giá bổ sung | `tests/unit/test_deweathering_eval.py` | — (dữ liệu tự tạo có đáp án) | — (nested CV không học và không chọn tham số bằng năm đang đoán, vòng trong chọn đúng tổ hợp, lưới có cấu hình của DW, so sánh theo cặp, MAE theo µg/m³, bảng sai số, chọn mùa đông theo số ngày, độ dốc calibration đọc đúng ba trường hợp, chia theo dự đoán chứ không theo thực đo, bỏ ngày đặc biệt) | 🟩 |
| Nhãn kết luận dùng chung | `src/aqp/analysis/verdicts.py` (gọi từ Q1, Q2, Q4, Q4M, Q6, deweathering) | ước lượng và CI 95 % | `supported` / `not supported` / `contradicted`, `consistent` / `inconsistent`; kiểm tra tiêu chí 1.6.2 (không đổi chiều qua các phương án) trong từng báo cáo | 🟩 |
| Tổng hợp mọi kiểm định | `src/aqp/analysis/all_tests.py` (`aqp analysis all-tests`; chạy sau Q1, Q2, Q4, Q4M, Q6, deweathering; vài giây) | `reports/{q1,q2,q4,q4m,q6,deweathering}/*tests*.csv`, `reports/q2/contrasts.csv`, `reports/q4/matching.csv` | `reports/all_tests.md`, `reports/all_tests.csv` (p xấp xỉ, Benjamini–Hochberg), `reports/success_criteria.csv` | 🟩 |
| Quy tắc nhãn và tổng hợp | `tests/unit/test_verdicts.py` (vài giây) | — (số tự tạo) | — (ba nhãn theo CI, nhãn theo điểm, "supported" đúng bằng "not rejected" cũ, phép so phải cùng đạt, đổi dấu giữa phương án, p từ CI, Benjamini–Hochberg) | 🟩 |
| Trả lời câu hỏi chính | `src/aqp/analysis/synthesis.py` (`aqp analysis synthesis`; chạy sau `all-tests`; vài giây; không ước lượng mới) | `reports/{q1,q2,q3,q4,q4m,deweathering}/*.csv`, `reports/activity_check/matching.csv`, `reports/covid_check/periods.csv`, `reports/night_blh/{q2_contrast,q2_by_season,regression,recommend}.csv`, `reports/descriptive/scale_factor.csv`, `reports/all_tests.csv` | `reports/synthesis.md`, `reports/synthesis.csv` (phía thời tiết; cận của tác động kỳ nghỉ và mức phát hiện được từ placebo; so thô và sau ghép; bằng chứng bổ sung AC, CV, Q3; tách gió khỏi lớp biên ngày và đêm; khuyến nghị) | 🟩 |
| Quy tắc trả lời câu hỏi chính | `tests/unit/test_synthesis.py` (vài giây) | — (bảng tự tạo) | — (cận từ CI, cận xa nhất qua phương án, mức phát hiện được từ placebo, đổi dấu của `diff`, chép bằng chứng bổ sung, câu về hoạt động và về cháy theo đúng cách đọc của bảng, câu lớp biên đọc theo CI, khuyến nghị có số và giới hạn, câu lớp biên đêm lấy phép so trên ngày khô làm số chính, cận Tết chỉ so với thời tiết của cùng trạm và đọc cùng thang giảm) | 🟩 |
| So hai phương pháp trên đợt không có sự kiện | `src/aqp/analysis/method_check.py` (`aqp analysis method-check`; quy tắc M1–M5; sau `q4m` và `deweathering`; vài phút) | bảng ngày Đại sứ quán của Q4M, `data/processed/deweathered.parquet` | `reports/method_check.md`, `reports/method_check/{windows,summary,injection}.csv` | 🟩 |
| Quy tắc so hai phương pháp | `tests/unit/test_method_check.py` (vài giây) | — (ngày tự tạo) | — (cấy tác động dịch đúng ln(1 + δ), năm ít đợt gần Tết dùng mọi đợt, cách đọc khoảng cách) | 🟩 |
| Kiểm hoạt động bằng NO₂, CO | `src/aqp/analysis/activity_check.py` (`aqp analysis activity-check`; quy tắc A1–A4; sau `q4`; thủ tục ghép của Q4, chỉ thay chất) | `features_daily.parquet`, `daily.parquet` (NO₂, CO), `events.csv`, `reports/q4/{matching,weekend}.csv` | `reports/activity_check.md`, `reports/activity_check/{matching,weekend}.csv` | 🟩 |
| Quy tắc kiểm hoạt động | `tests/unit/test_activity_check.py` (khoảng 1 phút) | — (trạm-ngày tự tạo) | — (cách đọc theo CI, bỏ giá trị ≤ 0, tìm lại đúng mức giảm đã cấy) | 🟩 |
| Ngày Covid ở Đại sứ quán | `src/aqp/analysis/covid_check.py` (`aqp analysis covid-check`; quy tắc C0–C3; sau `q4m` và `deweathering`; vài phút) | `data/external/covid_periods.csv`, đầu vào của Q4M và deweathering, `reports/q4m/tests.csv`, `reports/deweathering/scores.csv` | `reports/covid_check.md`, `reports/covid_check/*.csv` (Q4M và DW khi ngày Covid là ngày đặc biệt; giãn cách làm đối chứng dương) | 🟩 |
| Quy tắc ngày Covid | `tests/unit/test_covid_check.py` (vài giây) | — (ngày tự tạo) | — (lịch và độ dài đợt, giữ ngày đặc biệt cũ, thấy mức giảm cỡ giãn cách, không có giảm thì không phân biệt được) | 🟩 |
| Q1, Q6 khi nhóm trạm cố định | `src/aqp/analysis/panel_check.py` (`aqp analysis panel-check`; quy tắc F1–F5; vài giây) | `daily.parquet`, `hourly_qc.parquet` (tầng core), `events.csv`, `thresholds.csv` | `reports/panel_check.md`, `reports/panel_check/{tests,station_effects,days}.csv` (panel core, khử hiệu ứng trạm bằng mô hình trạm + ngày) | 🟩 (dòng `main` khớp từng số với `reports/q1/tests.csv`, `reports/q6/tests.csv`) |
| Quy tắc nhóm trạm cố định | `tests/unit/test_panel_check.py` (vài giây) | — (trạm-ngày tự tạo) | — (tìm lại đúng hệ số trạm, khử được chênh lệch mùa do đổi trạm, panel cần đủ trạm, cách đọc) | 🟩 |
| Thời tiết nhiều biến cùng lúc | `src/aqp/analysis/multivariate.py` (`aqp analysis multivariate`; quy tắc V0–V3; vài phút) | `daily.parquet`, `weather_hourly.parquet`, `features_daily.parquet` (điểm cháy), `reports/weather_groups.csv` | `reports/multivariate.md`, `reports/multivariate/{spearman,ventilation,regression,vif}.csv` (Spearman, độ dốc theo thông gió, hồi quy kèm VIF) | 🟩 |
| Quy tắc thời tiết nhiều biến | `tests/unit/test_multivariate.py` (vài giây) | — (ngày tự tạo theo mô hình hộp) | — (độ dốc tìm lại đúng phần tại chỗ, hệ số gió −1 khi mọi phần là tại chỗ, VIF bắt cột trùng, Spearman) | 🟩 |
| Xác suất vượt ngưỡng theo thời tiết | `src/aqp/analysis/exceedance_weather.py` (`aqp analysis exceedance-weather`; quy tắc X1–X3; vài phút) | `daily.parquet`, `weather_hourly.parquet`, `reports/weather_groups.csv`; ngày Đại sứ quán của Q4M cho các năm khác | `reports/exceedance_weather.md`, `reports/exceedance_weather/{cells,cells_rain,other_years,stability}.csv` | 🟩 |
| Quy tắc xác suất vượt ngưỡng | `tests/unit/test_exceedance_weather.py` (vài giây) | — (ngày tự tạo) | — (tỷ lệ và tỷ số theo ô, ô nhỏ không ghi tỷ lệ, nhãn nhóm khớp giữa bảng int và float) | 🟩 |
| Mô tả bổ sung | `src/aqp/analysis/descriptive.py` (`aqp analysis descriptive`; quy tắc S1–S3; vài giây; hình cần extra `analysis`) | `daily.parquet`; ngày Đại sứ quán của Q4M (2016 – 4/2025) | `reports/descriptive.md`, `reports/descriptive/*.csv` (phân bố, Bland–Altman giữa hai nguồn, xu hướng đã khử mùa ở Đại sứ quán), `reports/figures/descriptive_{histogram,bland_altman,trend}.png` | 🟩 |
| Quy tắc mô tả bổ sung | `tests/unit/test_descriptive.py` (vài giây) | — (ngày tự tạo) | — (tỷ số cố định không có độ lệch theo mức, Theil–Sen bỏ qua điểm lạ, tìm lại xu hướng đã cấy, bỏ tháng ít ngày, bậc WHO cộng đủ) | 🟩 |
| Ngày thiếu và tỷ lệ của Q6 | `src/aqp/analysis/missing_bounds.py` (`aqp analysis missing-bounds`; quy tắc B0–B3; vài phút) | `daily.parquet`, `weather_hourly.parquet`, `reports/weather_groups.csv`, `thresholds.csv` | `reports/missing_bounds.md`, `reports/missing_bounds/{shares,months}.csv` (trọng số lịch, hiệu chỉnh theo thời tiết, cận không cần giả định) | 🟩 |
| Quy tắc ngày thiếu | `tests/unit/test_missing_bounds.py` (vài giây) | — (ngày tự tạo) | — (hiệu chỉnh theo thời tiết gỡ được thiếu phụ thuộc thời tiết, không thiếu thì mọi cách bằng nhau, trọng số lịch, nhóm mỏng lấy tỷ lệ mùa) | 🟩 |
| Tải CAMS EAC4 cho các cửa sổ kiểm | `src/aqp/ingest/cams_eac4.py` (`aqp ingest cams-eac4`; ADS, khóa `CDSAPI_KEY`, không in ra; chỉ để đối chiếu, không làm số liệu) | ADS `cams-global-reanalysis-eac4`, điểm lưới 21,0° N 105,75° E | `data/raw/cams_eac4/eac4_pm25_<ngày đầu>_<ngày cuối>.nc` (không ghi đè) | 🟩 |
| Sáu ngày sạch đơn lẻ, số trước/sau Q11 | `src/aqp/analysis/clean_days_check.py` (`aqp analysis clean-days-check`; quy tắc K1–K4; sau `cams-eac4`; vài giây) | `data/raw/cams_eac4/*.nc`, ngày Đại sứ quán của Q4M, `reports/clean_days_check/q11_before/` (bản sao bảng của commit 7c511a8), `reports/{all_tests.csv,deweathering/scores.csv,q4m/tests.csv}` | `reports/clean_days_check.md`, `reports/clean_days_check/{days,before_after_q11}.csv` | 🟩 |
| Quy tắc sáu ngày sạch | `tests/unit/test_clean_days_check.py` (vài giây) | — (ngày tự tạo) | — (trạm thấp mà CAMS không thấp giống ca Q11, cả hai thấp là ngày sạch thật, ngưỡng đọc, sáu ngày không làm mốc của nhau, đếm dòng đổi trước/sau) | 🟩 |
| Lớp biên ban đêm | `src/aqp/analysis/night_blh.py` (`aqp analysis night-blh`; quy tắc N0–N6; dùng lại hàm của MV, Q2, EX; vài phút) | `daily.parquet`, `weather_hourly.parquet`, `features_daily.parquet`, `reports/weather_groups.csv`; ngày Đại sứ quán của Q4M và deweathering cho các năm khác | `reports/night_blh.md`, `reports/night_blh/*.csv` (Spearman, hồi quy có lớp biên đêm, Q2 phụ cả trên mọi ngày và chỉ trên ngày khô, tỷ lệ ngày mưa của các nhóm, tỷ lệ vượt 50 theo gió × lớp biên đêm, bảng cho khuyến nghị); đọc thêm `reports/q2/by_season.csv` cho tỷ lệ ngày mưa của phép so chính Q2 | 🟩 |
| Quy tắc lớp biên ban đêm | `tests/unit/test_night_blh.py` (vài giây) | — (dữ liệu tự tạo) | — (lớp biên 0–6 giờ và 24 giờ của ô trung tâm cần đủ giờ, nhóm theo trung vị mùa, chọn ô cao nhất và thấp nhất, mọi ô bằng nhau, phép so trên ngày khô bỏ được chênh lệch chỉ do mưa, không đủ ngày khô thì ra dòng rỗng, bảng tỷ lệ ngày mưa) | 🟩 |
| Block bootstrap dùng chung | `src/aqp/analysis/stats.py` (khối 7 ngày lịch, vòng, 2.000 lần, seed cố định; phân tầng theo đoạn) | — | — | 🟩 |
| Kiểm tra bootstrap | `tests/unit/test_stats.py` | — | — (khối là các ngày liền nhau, các mảng đi cùng nhau, tái lập, CI rộng hơn trên chuỗi tự tương quan) | 🟩 |
| Phân tích Q1 | `src/aqp/analysis/q1_cycles.py` (`aqp analysis q1`; quy tắc Y1–Y5; biểu đồ cần extra `analysis`) | `daily.parquet`, `features_hourly.parquet`, `hourly_qc.parquet`, `events.csv` | `reports/q1_cycles.md`, `reports/q1/*.csv`, `reports/figures/q1_*.png` | 🟩 (chạy hai lần cho CSV và báo cáo giống hệt) |
| Quy tắc Q1 | `tests/unit/test_q1_cycles.py` | — (dữ liệu tự tạo có đáp án) | — (cần ≥ 3 trạm, bỏ kỳ nghỉ và ngày làm bù, kiểm định tìm đúng chênh lệch có và không có, giờ đỉnh) | 🟩 |
| Phân tích Q1, phần hai | `src/aqp/analysis/q1_extras.py` (chạy cùng `aqp analysis q1`; quy tắc E1–E4: theo thứ, CI từng giờ, kiểm ngày cả mạng mất dữ liệu, calendar) | bảng của Q1, `weather_hourly.parquet` | `reports/q1/{by_weekday, weekday_hour, month_weekday_hour, diurnal_ci, gap_check, calendar, station_counts}.csv`, `reports/figures/q1_weekday.png`, `q1_calendar.png` | 🟩 (hai kiểm định và 4 file Q1 cũ giống hệt từng byte) |
| Quy tắc Q1, phần hai | `tests/unit/test_q1_extras.py` | — (dữ liệu tự tạo có đáp án) | — (bỏ kỳ nghỉ, đoạn mùa liền nhau, CI cần ≥ 10 ngày, ngày trống so trong cùng tháng, calendar đủ mọi ngày) | 🟩 |
| Phân tích Q2 | `src/aqp/analysis/q2_weather.py` (`aqp analysis q2`; quy tắc K1–K7; biểu đồ cần extra `analysis`) | `daily.parquet`, `weather_hourly.parquet`, `hourly_qc.parquet`, `reports/weather_groups.csv` | `reports/q2_weather.md`, `reports/q2/*.csv`, `reports/figures/q2_contrast.png`, `q2_rose.png` | 🟩 (chạy hai lần cho `contrasts.csv` giống hệt; hai tỷ số chính và R² đã tính lại bằng đoạn code riêng, khớp) |
| Quy tắc Q2 | `tests/unit/test_q2_weather.py` | — (dữ liệu tự tạo có đáp án) | — (phép đếm chỉ nhận cờ có giá trị, tỷ số và trọng số mùa, mức tối thiểu, tuần bị giấu không được dùng để học, nhiễu thuần không được cho R² dương đáng kể) | 🟩 |
| Phân tích Q3 (bản gọn) | `src/aqp/analysis/q3_fires.py` (`aqp analysis q3`; quy tắc F1–F7; khoảng 3 phút; biểu đồ cần extra `analysis`) | `features_hourly.parquet`, `hourly_qc.parquet` (tầng core) | `reports/q3_fires.md`, `reports/q3/{tests,ccf}.csv`, `reports/figures/q3_ccf.png` | 🟩 (chạy hai lần cho `tests.csv`, `ccf.csv` giống hệt) |
| Quy tắc Q3 | `tests/unit/test_q3_fires.py` (vài giây) | — (chuỗi giờ tự tạo có đáp án) | — (tín hiệu trễ được tìm đúng độ trễ, chuỗi độc lập không vượt ngưỡng, khử tháng × giờ, xáo nguyên khối, gộp mùa-năm không ghép cặp qua chỗ nối) | 🟩 |
| Phân tích Q6 | `src/aqp/analysis/q6_exceedance.py` (`aqp analysis q6`; quy tắc V1–V6; biểu đồ cần extra `analysis`) | `daily.parquet`, `hourly_qc.parquet`, `external/thresholds.csv` | `reports/q6_exceedance.md`, `reports/q6/*.csv`, `reports/figures/q6_exceedance.png` | 🟩 (tỷ lệ theo mùa tính lại bằng DuckDB, khớp) |
| Quy tắc Q6 | `tests/unit/test_q6_exceedance.py` | — (dữ liệu tự tạo có đáp án) | — (bằng ngưỡng không tính là vượt, ngày đổi ngưỡng QCVN, mẫu số là ngày có giá trị, phép so mùa đông, chỉ đếm mùa đông đủ ngày) | 🟩 |
| Phân tích Q4 | `src/aqp/analysis/q4_holidays.py` (`aqp analysis q4`; quy tắc H1–H7; dùng lại M1–M4 của `profiling/matchability.py`; biểu đồ cần extra `analysis`; chạy khoảng 10 phút vì vòng placebo) | `features_daily.parquet`, `features_hourly.parquet`, `hourly_qc.parquet`, `events.csv` | `reports/q4_holidays.md`, `reports/q4/*.csv`, `reports/figures/q4_effects.png` | 🟩 (số trạm-ngày ghép được khớp `q4_matchability.csv`; hiệu ứng chính của Tết tính lại bằng đoạn code riêng, khớp) |
| Quy tắc Q4 | `tests/unit/test_q4_holidays.py` | — (dữ liệu tự tạo có đáp án) | — (ngày đặc biệt, Tết dương lịch không phải Tết, ghép loại được confounder thời tiết mà so thô giữ lại, thiếu đối chứng thì không ghép, đợt placebo tránh ngày đặc biệt, khoảng placebo) | 🟩 |
| Phân tích Q2–Q7 | `src/aqp/analysis/` | `data/processed/` | `reports/` | ⬜ |
| Export cho dashboard | `export_serving.py` (vị trí chưa chốt) | `hourly_qc.parquet` | file DuckDB, các bảng gộp ngày/tháng | ⬜ |
| Dashboard | `dashboard/` | DuckDB (phân tích); batch view + Redis (nền tảng) | — | ⬜ |
| Kiểm kê kho S3 châu Á | `src/aqp/ingest/openaq_inventory.py` (phục vụ nền tảng; chuyển sang `platform/` khi dựng) | OpenAQ v3 API (20 nước), S3 LIST (chỉ key + kích thước) | `data/raw/openaq_meta/locations_asia.json`, `data/interim/s3_inventory_asia.parquet`, `s3_inventory_asia_summary.csv` | 🟩 |
| Nền tảng Lambda | `platform/` | S3, API live | SeaweedFS (S3 API), Kafka, Redis | ⬜ |

Dữ liệu raw khác đang có nhưng **chưa** đi vào pipeline: `data/raw/odmekong/historical_air_quality_2021_en.csv`; `data/raw/embassy_wayback/` (rỗng).

---

## 4. Nguyên tắc kiến trúc

1. **`data/raw/` bất biến.** Script thu thập bỏ qua file đã có; không script nào ghi đè raw.
2. **Một nguồn sự thật cho phân tích:** `data/processed/hourly_qc.parquet` cho số đo, và các bảng dẫn xuất cùng thư mục (`daily.parquet`, `weather_hourly.parquet` cho thời tiết). Không đọc raw trong phân tích.
3. **Không xóa, chỉ gắn cờ:** QC thêm `qc_level` + `qc_reasons`; phân tích chính dùng `!= invalid`, sensitivity dùng `== ok`.
4. **Mọi thứ sinh lại được:** báo cáo QC và (sau này) DB dashboard đều là *đầu ra* của pipeline, sửa bằng cách chạy lại, không sửa tay.
5. **Database là serving layer, không phải nguồn gốc** (quyết định 2026-11-24): khi dựng dashboard thì export từ Parquet sang DuckDB, kèm test đối chiếu số dòng và trung bình tháng. Phía nền tảng, serving đã chốt là Redis (speed view) + DuckDB đọc Parquet (batch view); PostgreSQL/TimescaleDB đã cân nhắc và loại (2026-11-24: dữ liệu batch view nhỏ, chỉ đọc, RAM máy đã chật). Lưu trữ đã chốt SeaweedFS (2026-11-27) nên DuckDB đọc batch view thẳng qua `httpfs` (`URL_STYLE 'path'`, đã chạy trong spike). Nếu sau này quay về HDFS: DuckDB có community extension `hdfs` (chưa thử).
6. **Mỗi lỗi dữ liệu → một quy tắc trong `qc.py` + một test.**
7. **Chạy được trong container** (mục tiêu 2026-11-26): đường dẫn I/O lấy từ biến môi trường, không suy ra từ vị trí file nguồn; image không chứa dữ liệu lẫn `.env`; dependency runtime pin trong `requirements.txt` (dev/phân tích trong `requirements-dev.txt`).

---

## 5. Vấn đề còn mở

| Vấn đề | Phương án | Cách quyết |
|---|---|---|
| Phạm vi dữ liệu của nền tảng | **OpenAQ châu Á, 20 nước**: đã đo 5,33 triệu file, 5,19 GB gz (khoảng 100 GB giải nén), file trung vị 720 B; khung 11/2022–10/2026: 3,41 triệu file, 3,69 GB. Phần phân tích giữ Hà Nội | Số đo đủ biện minh Spark và bài toán small files. Còn chọn: toàn kho hay chỉ khung 11/2022–10/2026. Lưu lượng live thấp (vài bản ghi/giây). **Loại Sensor.Community** (đo 2026-11-25: 9.646 bản ghi bụi/5 phút, chỉ 52 cảm biến ở 20 nước châu Á = 0,5 %, VN = 2) → Kafka chỉ nhận OpenAQ live; chứng minh tải bằng benchmark phát lại dữ liệu lịch sử (ghi rõ là benchmark) |
| Lưu trữ master dataset của nền tảng | ✅ **Đã chốt 2026-11-27: SeaweedFS** (S3 API, 4 volume server, replication `002`, bật `[master.maintenance]` để tự chạy `volume.fix.replication`). Đã loại: HDFS (NameNode nặng với small files, lệch hướng Lakehouse; vẫn so sánh trên giấy trong báo cáo), MinIO (archived, image bị gỡ khỏi Docker Hub), Garage (S3 API không đầy đủ), Ozone (nặng) | Spike SeaweedFS + Spark qua 4/4 tiêu chí (nhật ký 2026-11-27). Đường dẫn lưu trữ là tham số cấu hình để quay về HDFS được |
| Đặt tên tầng dữ liệu | Bronze/Silver/Gold ↔ `data/raw` / `data/interim` / `data/processed` | Áp dụng khi dựng `platform/` |
| Bật/tắt dịch vụ | Docker Compose profiles `batch` / `stream` / `dashboard`, thêm vào `compose.yaml` hiện có (service `pipeline` là job chạy một lần, không có profile) | Áp dụng khi dựng `platform/` |
| CI/CD (dời lại 2026-11-27) | CI chỉ chạy được test đơn vị và việc build image, vì test dữ liệu cần `data/` nên bị skip; lợi ích nhỏ khi một người phát triển và luôn chạy `pytest` trên máy. Khi lên GitHub: một workflow build target `test` của `Dockerfile`. CD: chưa có gì để deploy | Thêm CI khi có remote; nếu muốn CI kiểm được dữ liệu thì cần bộ dữ liệu mẫu nhỏ trong `tests/fixtures/`. Chốt CD khi dựng dashboard |
| Thư viện `[cds]` trong container | Đã pin (`cdsapi` 0.7.7, `xarray` 2026.9.0, `netCDF4` 1.7.5.1.post1) nhưng chưa có trong image runtime: bước CDS chạy trên máy | Thêm build arg hoặc target `cds` nếu cần chạy bước này trong container |

## 6. Nhật ký thay đổi kiến trúc

| Ngày | Thay đổi |
|---|---|
| 2026-11-24 | Tạo file. Đã có: collect (S3, API metadata), coverage, build_hourly, qc (Q1–Q8), data contract test. Chốt: Parquet là source of truth, DB chỉ là serving layer khi có dashboard. |
| 2026-11-24 | Serving của nền tảng: giữ Redis + DuckDB, loại PostgreSQL/TimescaleDB. Ghi chú: batch view phải xuất ra volume local vì DuckDB không đọc HDFS. |
| 2026-11-24 | Thu thập: thêm `weather.py`, `firms.py`, `cams.py`, `data/external/events.csv`. Vấn đề: lớp biên ERA5 trống 1–6/2024 trên Open-Meteo; FIRMS chưa có file năm 2026. |
| 2026-11-24 | Đo xong kho S3 châu Á: 5,33 triệu file, 5,19 GB gz; 2022 gần như trống; Trung Quốc dừng từ 2022. |
| 2026-11-24 | Nâng quy mô: nền tảng nhắm OpenAQ châu Á (20 nước). Thêm `platform/ingest/openaq_inventory.py` để đo kho S3. Không mở rộng sang thành phố VN khác (OpenAQ VN chỉ có Hà Nội và TP.HCM, TP.HCM thiếu trạm chuẩn). |
| 2026-11-24 | Lưu trữ của nền tảng chuyển sang **chưa chốt** (HDFS hoặc MinIO): HDFS không phải yêu cầu bắt buộc, cần so sánh trước khi chọn. Đã cân nhắc và loại: ClickHouse, sensor simulator, đưa dữ liệu lịch sử qua Kafka. |
| 2026-11-24 | Thêm nguồn Copernicus CDS và `era5_blh_cds.py` để lấp lớp biên 1–6/2024. Tải cả năm 2024: nửa cuối trùng Open-Meteo, dùng để kiểm chứng hai bản ERA5 khớp nhau trước khi ghép. |
| 2026-11-24 | FIRMS chuyển sang area API với một khung cố định cho **mọi năm** (`firms_area.py`). Kiểm chứng ngày 01–05/03/2025: 8.191/8.191 điểm từ file quốc gia có trong API; API thêm 23 % điểm Thái Lan/Myanmar, nên không trộn hai cách cắt. `firms.py` giữ làm đối chiếu. |
| 2026-11-24 | Thêm `data/external/thresholds.csv`: ngưỡng WHO 2021 (PM2.5, PM10, NO₂, CO; IT1–IT4 + AQG) trích từ Table 0.1. QCVN 05:2023 chờ văn bản có phụ lục. |
| 2026-11-25 | Loại Sensor.Community khỏi kế hoạch: 99,5 % cảm biến ngoài châu Á, không phục vụ câu hỏi nào. Kafka = OpenAQ live; kiểm tra tải bằng phát lại có ghi nhãn benchmark. |
| 2026-11-26 | Sửa lỗi chọn trạm: bán kính 25 km của API đã bỏ sót 6 trạm chuẩn ngoại thành (Sóc Sơn, Xuân Mai, Liên Quan, Quảng Phú Cầu, Vân Đình, Đội Bình). Metadata chuyển sang `iso=VN` + khung Hà Nội; `openaq_subset.py --hanoi` thay danh sách gõ tay; thêm `test_station_coverage.py`. Kết quả: 25 → 38 trạm, 543 nghìn → 678 nghìn dòng theo giờ. `qc.py` sửa trường hợp trạm không có giờ đối chiếu. |
| 2026-11-26 | Chốt dự án có CI/CD. Thêm vào Vấn đề còn mở: test phải chạy được trên CI khi không có dữ liệu local; đích CD chưa chốt. |
| 2026-11-26 | Tái cấu trúc thành package `src/aqp/` (`ingest/`, `profiling/`, `transform/`, `config.py`, `http.py`) + CLI `aqp` (`cli.py`, `pyproject.toml`). Đổi tên: `openaq_subset.py` → `ingest/openaq_archive.py`, `firms.py` → `ingest/firms_country.py`, `feasibility/coverage.py` → `profiling/coverage.py`; `openaq_inventory.py` tạm nằm trong `ingest/`. File này chuyển vào `docs/`; báo cáo sinh tự động chuyển sang `reports/`; test sang `tests/data/`, `tests/unit/`. Thêm `profiling/capture.py`. Test cần dữ liệu tự skip khi không có `data/` (chuẩn bị CI); thêm test chặn đường dẫn cũ. |
| 2026-11-26 | **Containerize:** thêm `Dockerfile` (target `runtime` + `test`, user không phải root), `compose.yaml`, `.dockerignore` (loại `.env`, `data/`). `config.REPORTS_DIR` đọc được từ `AQP_REPORTS_DIR`, vì vị trí cài package không còn là repo. Tách `requirements.txt` (runtime, thêm `tzdata`) và `requirements-dev.txt`; `scipy`, `matplotlib` chuyển sang nhóm phân tích. Lỗi tìm được khi so kết quả: Windows ghi CRLF, container ghi LF → mọi `to_csv`/`write_text` ép LF, thêm `.gitattributes` và `tests/unit/test_portability.py`. |
| 2026-11-26 | **Đổi tên dự án** `hanoi-air-quality` → `aq-platform` (package `aqp`, lệnh `aqp`, biến `AQP_DATA_DIR`/`AQP_REPORTS_DIR`, image `aqp:latest`/`aqp:test`): nền tảng dùng chung cho nhiều phân tích, phạm vi vượt ra ngoài Hà Nội. Giữ `HANOI_BBOX`, `HANOI_CENTER` vì đúng là Hà Nội. Test chặn tên cũ quay lại. |
| 2026-11-26 | `era5_blh_cds.py`: gộp mọi tháng còn thiếu vào một yêu cầu CDS (trước: 12 yêu cầu, mỗi cái chờ 5–13 giờ), thêm file lock và cấm ghi đè sau khi hai job chạy trùng ghi đè tháng 4. Pin `[cds]`. Thêm `tests/unit/test_era5_blh.py`. |
| 2026-11-27 | Kiểm chứng lại bằng nguồn ngoài: (1) sửa "DuckDB không đọc HDFS" → có community extension `hdfs`; (2) MinIO đã archived và mất image trên Docker Hub → loại hẳn. Số đo kho S3 châu Á tính lại từ `s3_inventory_asia.parquet`: khớp. |
| 2026-11-27 | Spike SeaweedFS 4.55 + Spark 4.3 (S3A, magic committer) trên 14.156 file thật: **GO** (đọc/ghi/overwrite, DuckDB đọc được, RAM idle ~340 MB so với HDFS ~840 MB). Điều kiện: số volume server > số bản sao (mất 1/3 server với 002 thì ghi bị chặn); bật `master.maintenance` để tự sửa bản sao. Lưu trữ vẫn **chưa chốt**. |
| 2026-11-27 | Thêm stage 3 `transform/daily.py` → `daily.parquet` (quy tắc ngày hợp lệ ≥ 18/24 giờ, ngày theo giờ VN; gộp cấp thành phố để cho phần phân tích) và `data/external/station_zone.csv` (nội/ngoại thành theo 12 quận cũ, kiểm chéo bằng khoảng cách tới Hồ Gươm). Hai test mới. |
| 2026-11-27 | Thêm stage 3b `transform/weather.py` → `weather_hourly.parquet`: W1 khung nghiên cứu theo UTC, W2 kiểm đơn vị (gió **đã là m/s**, không đổi từ km/h), W3 lấp lớp biên 1–6/2024 từ CDS theo đúng ô ERA5 của trạm và ghi `blh_source`, W4 không nội suy gì khác. Trong cùng một ô, các trạm chỉ lệch do Open-Meteo hiệu chỉnh độ cao (≤ 0,1 °C, ≤ 1 % độ ẩm, ≤ 0,9 hPa). Sửa `aqp ingest era5-blh --check`: `xr.open_mfdataset` cần `dask` (chưa cài) → `open_cds()` dùng `xr.concat`, từ chối file trùng giờ. Bốn test mới (`tests/unit/test_weather.py`, `tests/data/test_weather_hourly.py`, 2 test trong `test_era5_blh.py`). Thư mục repo đổi tên thành `aq-platform/`: lần đầu bị chặn vì Docker Desktop lấy thư mục làm working directory. |
| 2026-11-27 | **Chốt lưu trữ nền tảng: SeaweedFS** thay HDFS/MinIO. Sơ đồ và bảng thành phần cập nhật; DuckDB đọc batch view qua `httpfs`. Lý do và điều kiện (4 volume server, tự sửa bản sao) ở mục Vấn đề còn mở |
| 2026-11-27 | Bảo mật: (1) `openaq_archive.py` kiểm key S3 bằng mẫu cố định và từ chối key thoát khỏi `data/raw/openaq/` (path traversal; 14.156 file hiện có đều khớp mẫu), giải mã thực thể XML trong key; thêm `tests/unit/test_openaq_archive.py`. (2) `Dockerfile`: base cố định `python:3.12-slim-trixie`, `apt-get upgrade` lấy bản vá bảo mật của Debian (libzstd DSA-6657-1, shadow DSA-6661-1), pip 25.0.1 (12 advisory) → 26.3. Dependency Python đã pin và gián tiếp: không có CVE (OSV, 2026-11-27). CI/CD dời lại. |
| 2026-11-27 | Thêm stage 3c `transform/fires.py` → `fire_points.parquet`, `fire_days.parquet` và stage 4 `integrate/features.py` → `features_hourly.parquet` (bảng chung cho Q2–Q5 và deweathering, `docs/problem.md` 2.4). **Thêm DuckDB 2.0.1 vào runtime**: bước tích hợp viết bằng SQL (join, pivot, cửa sổ 24 giờ); DuckDB là thư viện nên không thêm service. Chốt ranh giới vùng cháy (F6): đa giác vẽ tay cho đồng bằng sông Hồng, phần còn lại từ 20°N trở lên là miền núi phía Bắc; sensitivity bằng bán kính 300 km. Luật F4 quét toàn bộ: 39 ngày S-NPP mất tín hiệu (trước đó chỉ biết 9). Lỗi tìm thấy khi kiểm chéo: DuckDB 2.0 trả `TIMESTAMPTZ` về pandas dạng không múi giờ → chuẩn hóa `utc` về UTC có múi giờ, có test giữ lại. Thêm 3 file test. |
| 2026-11-27 | Thêm ngưỡng QCVN 05:2023 Bảng 1 vào `data/external/thresholds.csv` (15 dòng; thêm cột `valid_from`/`valid_to`). QCVN là giới hạn tối đa, đơn vị µg/Nm³ (25 °C, 760 mmHg), không quy định tỷ lệ dữ liệu tối thiểu. |
| 2026-11-27 | `http.py`: không retry 4xx vô ích (401/404...), tôn trọng header rate limit của server, jitter, giới hạn thời gian chờ, log 429; thêm `RateLimiter`. Giữ nguyên signature cũ nên các module ingest không phải sửa. Thêm `tests/unit/test_http.py` |
| 2026-11-27 | `events.csv`: thêm cột `role` (analysis = kỳ nghỉ Q4 ước lượng; exclude = chỉ để không làm ngày đối chứng) và `makeup_workdays`; thêm lễ 27/4–1/5/2024 (làm bù thứ Bảy 4/5), Giỗ Tổ 18/4/2024 và Tết dương lịch 1/1/2025 (exclude). Thêm `tests/data/test_events.py`; chạy lại `aqp integrate features` |
| 2026-11-27 | Thêm stage 4b `integrate/features_daily.py` → `features_daily.parquet` (trạm × ngày giờ VN có PM2.5, dùng cho Q4 matching, Q6 và nhóm thời tiết mục 2.3 của `docs/problem.md`) và `reports/weather_groups.csv`. Thời tiết ngày lấy từ `weather_hourly` đủ 24 giờ, không lấy từ `features_hourly`, vì bảng đó chỉ có giờ có số đo. Hướng gió ngày là vector trung bình; 4 góc phần tư 0/90/180/270° chọn trên dữ liệu thời tiết, trước khi xem PM2.5. Mưa làm tròn 0,1 mm (chưa làm tròn thì 11 trạm-ngày cộng ra 0,9999999999999999 và rơi khỏi nhóm ≥ 1 mm). `MAIN_START`/`MAIN_END` chuyển từ `profiling/capture.py` về `config.py`. Thêm 2 file test. |
| 2026-11-27 | QC khí (Q2, Q4 mở rộng sang NO₂ và CO; Q9 sàn CO 50 µg/m³; Q10 khí của trạm hỏng): phát hiện trạm 2161306 báo CO khoảng 1,5 µg/m³ suốt 3–6/2025 mà QC cũ coi là `ok`. Cờ của PM2.5 và PM10 không đổi dòng nào (đối chiếu 678.369 dòng trước và sau) |
| 2026-11-27 | `features_daily`: thêm `fires_up_day`, `fire_m2` (DF6) và `reports/fire_groups.csv`. Thêm `profiling/matchability.py` và `profiling/cross_source.py` (hai lệnh `aqp profile`) cùng test |
| 2026-11-27 | **Sửa nhãn giờ:** mốc `datetime` của OpenAQ là **cuối** kỳ đo (đối chiếu API trên 3 trạm), trước đó bị hiểu là đầu giờ. `build_hourly.py` B6 đổi `utc` thành đầu giờ; `weather.py` W5 chuyển mưa, bức xạ về cùng nhãn. Nhờ đó giờ trong ngày, giờ cao điểm, ngày giờ VN và cửa sổ cháy đúng mà không phải sửa các bước sau. Kiểm chứng: 527.402/527.402 giá trị trạm theo giờ khớp "mới(t) = cũ(t+1)". Build lại toàn bộ |
| 2026-11-27 | Bắt đầu tầng phân tích: `analysis/stats.py` (block bootstrap) và `analysis/q1_cycles.py` (Q1), lệnh `aqp analysis q1`. Biểu đồ dùng matplotlib (nhóm `analysis`, không có trong image runtime) |
| 2026-11-28 | **Chốt nhãn thời gian.** Kiểm mỗi trạm mỗi tháng thay cho vài ngày: 37 trạm mạng Hà Nội luôn là mốc cuối; trạm Đại sứ quán là **mốc đầu** tới hết 12/6/2024 (mốc `2024-06-12T17:00Z`), sau đó là mốc cuối. Thêm bảng ngoại lệ `openaq_time_convention.csv`, B6 đọc bảng này và bỏ giờ lặp ở điểm chuyển; thêm `ingest/openaq_periods.py`, `profiling/timestamps.py` làm cửa chặn ở mức từng bản ghi. Số mạng Hà Nội không đổi |
| 2026-11-28 | Hoàn tất Q1: thêm `analysis/q1_extras.py` (theo thứ, CI từng giờ, kiểm MNAR theo ngày trống, calendar heatmap) và test; cách tính ghi trong `docs/problem.md` 2.1 trước khi chạy |
| 2026-11-29 | Thêm `analysis/q2_weather.py` (Q2), lệnh `aqp analysis q2` và test. `bootstrap_ci` có thêm `max_empty` (mặc định 0, Q1 không đổi): bỏ và đếm lần lặp thiếu hẳn một nhóm |
| 2026-11-29 | Thêm `analysis/q6_exceedance.py` (Q6), lệnh `aqp analysis q6` và test |
| 2026-11-29 | Thêm `analysis/q4_holidays.py` (Q4), lệnh `aqp analysis q4` và test. Sửa lỗi trước khi chốt: `tet_duong_lich_2025` từng bị coi là Tết âm lịch |
| 2026-11-30 | Thêm `profiling/missingness.py` (kiểm chỗ trống theo từng trạm), lệnh `aqp profile missingness` và test |
| 2026-12-01 | Thêm `ingest/history.py`, lệnh `aqp ingest history` và test; dữ liệu cũ nằm ở `data/extension/` |
| 2026-12-01 | Thêm `transform/history_qc.py`; `qc.py` tách `single_series_flags` và `spike_hours` để dùng chung (chạy lại QC chính: bảng giờ và 4 file báo cáo giống hệt) |
| 2026-12-01 | Thêm `integrate/history_features.py` (thời tiết cho ngày Đại sứ quán 2016 – 10/2022) và test |
| 2026-12-01 | Máy chủ `firms` không kết nối được; cho phép chọn `firms2` qua `AQP_FIRMS_API` |
| 2026-12-01 | Thêm `analysis/q4m_tet_years.py`, `analysis/q4m_precision.py` và test; `q4_holidays.effects` có thêm tham số cửa sổ (mặc định không đổi) |
| 2026-12-01 | `history_features.py` thêm điểm cháy (dùng lại `transform/fires.py`, `features_daily.daily_fires`, `fire_level`; mức cháy theo ngưỡng giai đoạn chính) |
| 2026-12-01 | Thêm `analysis/deweathering.py` (phần ML), lệnh `aqp analysis deweathering` và test; `.gitignore` bỏ qua `models/**/*.joblib` |
| 2026-12-02 | Thêm `analysis/verdicts.py` (nhãn kết luận dùng chung, tiêu chí 1.6.2) và `analysis/all_tests.py` (lệnh `aqp analysis all-tests`: mọi kiểm định, Benjamini–Hochberg, tiêu chí 1.6); Q1, Q2, Q4, Q4M, Q6, deweathering dùng nhãn mới |
| 2026-12-02 | Thêm `analysis/synthesis.py` (lệnh `aqp analysis synthesis`): trả lời câu hỏi chính từ các bảng đã có, đọc CI của tác động kỳ nghỉ thành cận |
| 2026-12-02 | Thêm `analysis/deweathering_eval.py` (lệnh `aqp analysis deweathering-eval`, cách tính "DW-E" ở `docs/problem.md` 2.1) và test: sai số theo µg/m³, so sánh M2 với Ridge có CI theo cặp, tinh chỉnh bằng nested CV, phân tích sai số. Boosting chạy nhiều tiến trình một luồng: trên máy này một lần học mất khoảng 15 s với 16 luồng, 2,6 s với một luồng |
| 2026-12-02 | Thêm `analysis/method_check.py` (lệnh `aqp analysis method-check`): sai số của ghép và deweathering trên cùng các đợt placebo |
| 2026-12-02 | Thêm `analysis/q3_fires.py` (lệnh `aqp analysis q3`): Q3 bản gọn; `all_tests.py` nhận Q3 với p hoán vị (40 kiểm định có p) và tiêu chí 1.6.2 của Q3 |
| 2026-12-02 | Thêm quy tắc QC Q11 (`transform/qc.py: low_plateau_hours`, dùng cả trong `history_qc.py`): chuỗi ≥ 2 ngày liên tiếp có trung bình ngày ≤ 6 µg/m³ giữa các ngày ≥ 15 là `invalid`; bằng chứng ở data card 5.29 |
| 2026-12-03 | Thêm `analysis/activity_check.py` (lệnh `aqp analysis activity-check`, cách tính "AC"): NO₂, CO trong các đợt của Q4 bằng đúng thủ tục ghép của Q4; `analysis/covid_check.py` (lệnh `aqp analysis covid-check`, cách tính "CV") với lịch `data/external/covid_periods.csv`: ngày giãn cách và trường đóng cửa là ngày đặc biệt cho Q4M và deweathering, giãn cách làm đối chứng dương; kèm test |
| 2026-12-03 | Thêm `analysis/panel_check.py` (lệnh `aqp analysis panel-check`, cách tính "FP"): Q1, Q6 trên panel 8 trạm core và trên giá trị đã khử hiệu ứng trạm; kèm test |
| 2026-12-03 | Thêm `analysis/multivariate.py` (lệnh `aqp analysis multivariate`, cách tính "MV"): Spearman giữa các biến thời tiết, độ dốc theo thông gió (mô hình hộp), hồi quy nhiều biến kèm VIF; kèm test |
| 2026-12-03 | Thêm `analysis/exceedance_weather.py` (lệnh `aqp analysis exceedance-weather`, cách tính "EX"): tỷ lệ ngày > 50 và > 75 µg/m³ theo mùa × gió × lớp biên, kiểm trên các năm khác của Đại sứ quán; kèm test |
| 2026-12-04 | Thêm `analysis/descriptive.py` (lệnh `aqp analysis descriptive`, cách tính "DS"): phân bố giá trị ngày, Bland–Altman giữa hai nguồn, xu hướng đã khử mùa ở Đại sứ quán; kèm test |
| 2026-12-04 | Thêm `analysis/missing_bounds.py` (lệnh `aqp analysis missing-bounds`, cách tính "MB"): tỷ lệ của Q6 với trọng số lịch, hiệu chỉnh theo thời tiết và cận; kèm test |
| 2026-12-04 | Thêm `ingest/cams_eac4.py` (lệnh `aqp ingest cams-eac4`) và `analysis/clean_days_check.py` (lệnh `aqp analysis clean-days-check`, cách tính "CK"): sáu ngày sạch đơn lẻ ở Đại sứ quán so với CAMS EAC4, bảng số trước và sau Q11; kèm test |
| 2026-12-05 | `analysis/deweathering_eval.py`: thêm quy tắc E6 (calibration của M2 và Ridge theo ngũ phân vị giá trị dự đoán, độ dốc có CI), ghi thêm `calibration_by_prediction.csv`, `calibration_slope.csv`. `analysis/synthesis.py`: thêm quy tắc Y6, đọc thêm `reports/q3/tests.csv`, `reports/activity_check/matching.csv`, `reports/covid_check/periods.csv`; `synthesis.csv` có thêm các dòng `table = evidence`. Kèm test |
| 2026-12-05 | `analysis/synthesis.py`: thêm quy tắc Y7 (tách gió khỏi lớp biên ngày và đêm) và Y8 (mục Khuyến nghị; hệ số giữa hai nguồn trong mục giới hạn); đọc thêm `reports/night_blh/{q2_contrast,regression,recommend}.csv` và `reports/descriptive/scale_factor.csv`, nên chạy sau `night-blh` và `descriptive`. Kèm test |
| 2026-12-05 | Thêm `analysis/night_blh.py` (lệnh `aqp analysis night-blh`, cách tính "NB"): lớp biên ban đêm cho Spearman, hồi quy, Q2 phụ, EX và bảng khuyến nghị; `multivariate.py`: sửa quy tắc đọc "khớp 1/3" (thêm "không phân định"), bảng `local_share` là số chính, `design`/`regression` nhận cột lớp biên và thông gió; `descriptive.py`: hệ số độ lớn giữa hai nguồn (DS2); kèm test |
| 2026-12-05 | `analysis/night_blh.py`: quy tắc N6 (Q2 phụ chỉ trên ngày khô; bảng tỷ lệ ngày mưa của các nhóm, gồm phép so chính của Q2 đọc từ `reports/q2/by_season.csv`). `analysis/synthesis.py`: quy tắc Y9 (chỉ so độ lớn trong cùng một nguồn; số chính của NB là phép so trên ngày khô), đọc thêm `reports/night_blh/q2_by_season.csv`. Kèm test |
