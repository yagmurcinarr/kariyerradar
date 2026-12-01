# KariyerRadar

Türkiye'deki iş ilanlarını her gün otomatik toplayan bir veri hattı ve CV'ye göre ilan önerip
eksik becerileri açıklayan yapay zekâ asistanı. Öğrenci ve yeni mezunlar için staj, yeni mezun
ve junior ilanlarına odaklanır.

[![CI](https://github.com/yagmurcinarr/kariyerradar/actions/workflows/ci.yml/badge.svg)](https://github.com/yagmurcinarr/kariyerradar/actions/workflows/ci.yml)
[![Günlük veri hattı](https://github.com/yagmurcinarr/kariyerradar/actions/workflows/daily_pipeline.yml/badge.svg)](https://github.com/yagmurcinarr/kariyerradar/actions/workflows/daily_pipeline.yml)

**🔗 Canlı demo:** https://kariyerradar-jyunakkgmtsje9pwbolycs.streamlit.app/

## Problem

Staj ve giriş seviyesi ilanlar onlarca şirketin kendi kariyer sayfasına dağılmış durumda.
Öğrenciler hangi becerilerin gerçekten istendiğini göremiyor, kendi CV'lerinin hangi ilanlara
uyduğunu ve neyin eksik olduğunu da tahmin etmek zorunda kalıyor. KariyerRadar ilanları her sabah
tek bir veritabanında topluyor, hangi becerilerin öne çıktığını gösteriyor ve yüklenen CV'yi
ilanlarla karşılaştırıp eşleşen ve eksik becerileri açıklıyor.

| CV Eşleştir |
|---|
| ![CV Eşleştir: CV'ye en uygun ilanlar, eşleşen ve eksik beceriler, yapay zekâ açıklaması](docs/images/cv_eslestir.png) |

| Trendler | İlan Arama |
|---|---|
| ![Trendler: en çok istenen beceriler](docs/images/trendler.png) | ![İlan Arama: filtreli ilan listesi](docs/images/ilan_arama.png) |

## Sayılarla

| | |
|---|---|
| Toplanan ilan | **180** (15 firma, 9 şehir; 17'si staj / yeni mezun / junior) |
| Otomasyon | Her gün 06:00'da; son 14 günlük çalıştırmanın 14'ü başarılı |
| Beceri sözlüğü | 96 beceri, eş anlamlılarıyla; ilanlarda 615 ilan–beceri eşleşmesi |
| CV eşleştirme süresi | ~0,2 sn (arama) · ~2–4 sn (yapay zekâ açıklamalarıyla birlikte) |
| Testler | 69 (pytest) + 35 dbt veri testi; her push'ta CI |

## Mimari

```mermaid
flowchart LR
    A["Şirketlerin açık ilan API'leri<br/>Lever · Greenhouse · Workable"] -->|"GitHub Actions<br/>her gün 06:00"| B["scraper/<br/>toplama + kişisel veri temizliği"]
    B --> C[("PostgreSQL + pgvector<br/>(Neon)")]
    C -->|"dbt"| D["staging → marts<br/>şehir, iş türü, beceriler"]
    D -->|"embed_jobs<br/>multilingual-e5 (ONNX)"| E["ml.job_embeddings"]
    D --> F["Streamlit dashboard<br/>Trendler · İlan Arama"]
    E --> G["matching/<br/>hibrit arama + beceri analizi"]
    G -->|"sadece beceri listesi"| H["Gemini<br/>kısa açıklama"]
    G --> I["CV Eşleştir sayfası<br/>ve FastAPI /match"]
```

| Katman | Teknoloji |
|---|---|
| Toplama | Python, httpx, BeautifulSoup |
| Veritabanı | PostgreSQL 16 + pgvector (lokal: Docker, bulut: Neon) |
| Dönüşüm | dbt (staging → marts, testler) |
| Orkestrasyon | GitHub Actions (günlük cron + CI) |
| Embedding | `intfloat/multilingual-e5-small`, ONNX Runtime ile (torch'suz) |
| Eşleştirme | pgvector cosine arama + beceri örtüşmesiyle yeniden sıralama |
| LLM | Gemini (sağlayıcıdan bağımsız arayüz; erişilemezse açıklamasız çalışır) |
| API / Arayüz | FastAPI, Streamlit, Altair |

## CV eşleştirme nasıl çalışır?

1. **CV metni** PDF'ten çıkarılır (pypdf). CV hiçbir yere kaydedilmez, sadece istek süresince
   bellekte tutulur.
2. **Beceriler** dbt'deki aynı sözlükle CV'den çıkarılır (kelime sınırlı regex, Türkçe karakter duyarsız).
3. **Hibrit arama:** CV'nin vektörüne en yakın 100 ilan pgvector ile bulunur. Ardından CV ile ilan
   becerilerinin iki yönlü örtüşmesiyle yeniden sıralanır. Sadece vektöre bakmak, CV'nin dilini ve
   genel konusunu eşleştirip ilgisiz ilanları üste taşıyordu. Beceri örtüşmesi bu sorunu düzeltti.
4. **Eşleşen ve eksik beceriler** sözlükle, deterministik olarak hesaplanır. LLM bunları değiştiremez,
   sadece 1–2 cümlelik bir açıklama yazar. Gemini'ye CV'nin kendisi değil, sadece beceri listesi
   gönderilir. Böylece ad, telefon ve adres gibi kişisel bilgiler üçüncü taraf bir servise gitmez.

Canlı demoda eşleştirme dashboard'un içinde çalışır. Aynı iş mantığı (`matching/service.py`)
FastAPI servisi olarak da sunulur ve lokalde Docker ile çalıştırılabilir.

## Hızlı başlangıç (lokal)

Gerekenler: Python 3.11+, Docker Desktop.

```bash
git clone https://github.com/yagmurcinarr/kariyerradar.git && cd kariyerradar
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-ml.txt
cp .env.example .env                 # lokal deneme için olduğu gibi kalabilir (LLM_API_KEY isteğe bağlı)
docker compose up -d                 # PostgreSQL + pgvector, host portu 5433
python -m scraper.run --source all   # ilanları topla → raw.job_postings
python -m pipeline.run_dbt build     # dbt: seed + modeller + testler → staging, marts
python -m matching.embed_jobs        # ilan vektörleri → ml.job_embeddings
streamlit run dashboard/app.py       # http://localhost:8501
```

API (isteğe bağlı):

```bash
uvicorn matching.api:app --reload    # http://127.0.0.1:8000/docs
curl -F "file=@cv.pdf" -F "top_k=5" http://127.0.0.1:8000/match
```

Hepsi Docker ile: `docker compose --profile app up -d --build` (veritabanı + API + dashboard).

Testler: `pytest` · Kod kalitesi: `ruff check . && ruff format --check .`

Gemini anahtarı olmadan da her şey çalışır, sadece açıklama alanı boş gelir. Ücretsiz anahtar:
[aistudio.google.com/apikey](https://aistudio.google.com/apikey)

## Veri modeli (dbt)

| Katman | Tablo | İçerik |
|---|---|---|
| staging | `stg_jobs` | Temizlenmiş ilanlar; şehir/ilçe ve iş türü (`staj`, `yeni_mezun`, `junior`, `diger`) |
| marts | `fct_job` | İlan olgu tablosu |
| marts | `dim_company` | Firma boyutu |
| marts | `dim_skill` | Beceri sözlüğü ([seeds/skills.csv](pipeline/seeds/skills.csv)) |
| marts | `bridge_job_skill` | İlan metninde geçen beceriler (regex, kelime sınırıyla) |
| ml | `job_embeddings` | İlan vektörleri, `vector(384)`, HNSW indeksi (cosine) |

## Veri kaynakları ve gizlilik

İlanlar, şirketlerin kullandığı ATS'lerin (Lever, Greenhouse, Workable) **herkese açık ilan
API'lerinden** toplanır. Bu API'ler ilanların dış sitelerde yayınlanması için tasarlanmıştır.
İlan sitelerinin `robots.txt` ve kullanım koşulları incelenmiş, otomatik toplamayı yasaklayan
siteler kullanılmamıştır. İlan metinlerindeki e-posta ve telefon numaraları kaydedilmeden önce
silinir. Şirket listesi: [scraper/companies.py](scraper/companies.py).

Canlı uygulama veritabanına yalnızca okuma yetkisi olan ayrı bir kullanıcıyla bağlanır.
Yüklenen CV'ler saklanmaz.

## Gelecek planı

- Daha fazla ilan kaynağı (yeni ATS'ler ve şirketler) ile Türkiye'deki staj ilanlarının kapsamını artırmak
- Beceri çıkarımını sözlük yerine bir sınıflandırma modeliyle desteklemek
- Eşleştirme kalitesini etiketli örneklerle ölçmek (ör. ilk 10'daki isabet oranı)
- İlan bildirimi: kayıtlı becerilere uyan yeni ilan gelince e-posta
