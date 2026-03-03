# Mareas Data Lab 🌊

**Pipeline ETL automatitzat per a l'anàlisi de la precarietat juvenil al Camp de Tarragona.**

> Projecte de l'**Associació Mareas** per a l'extracció, processament i visualització de dades de l'API Idescat.  
> Objectiu: generar incidència política i consultoria estratègica basada en dades.

---

## 📁 Estructura del projecte

```
mareas-data-lab/
├── data/
│   ├── raw/            # JSONs originals descarregats de l'API Idescat
│   ├── processed/      # CSV/XLSX nets i creuats (inclou el CSV mestre)
│   └── external/       # GeoJSON i diccionaris de codis INE
├── notebooks/
│   ├── 01_extraccion_salou.ipynb       # Exploració inicial de l'API
│   ├── 02_analisi_correlacions.ipynb   # Correlacions entre indicadors
│   ├── 03_visualizacion_final.ipynb    # Gràfics finals per al dossier
│   └── 04_mapa_interactiu.ipynb        # Prototip del mapa folium
├── src/
│   ├── __init__.py
│   ├── extractor.py    # Crides a l'API d'Idescat
│   ├── transformer.py  # Neteja, filtratge i merge de dades
│   ├── mapper.py       # Generació de mapes interactius (folium)
│   ├── pipeline.py     # Orquestrador del pipeline ETL complet
│   └── utils.py        # Logger, helpers de fitxers i dates
├── reports/            # Sortides generades (HTML, CSV, XLSX, PNG)
├── tests/
│   └── test_transformer.py
├── main.py             # Punt d'entrada CLI del pipeline
├── .env                # Variables d'entorn (NO versionar)
├── .gitignore
├── requirements.txt
└── README.md
```

---

## ⚙️ Instal·lació

### 1. Clonar el repositori

```bash
git clone <URL_DEL_REPO>
cd mareas-data-lab
```

### 2. Crear i activar l'entorn virtual

```bash
# Windows
python -m venv venv
venv\Scripts\activate

# macOS / Linux
python -m venv venv
source venv/bin/activate
```

### 3. Instal·lar dependències

```bash
pip install -r requirements.txt
```

> **⚠️ Nota SSL (Windows):** L'API d'Idescat utilitza un certificat signat pel Consorci AOC (Govern de Catalunya), que no és reconegut per defecte per Python. Cal instal·lar `pip-system-certs` perquè Python usi el magatzem de certificats de Windows:
>
> ```bash
> pip install pip-system-certs
> ```

### 4. Configurar variables d'entorn

Edita el fitxer `.env` amb els valors reals:

| Variable | Descripció | Valor per defecte |
|---|---|---|
| `BASE_URL_IDESCAT` | URL base de l'API | `https://api.idescat.cat` |
| `LOG_LEVEL` | Nivell de log | `INFO` |
| `OUTPUT_DIR` | Carpeta de sortida processada | `data/processed` |
| `RAW_DIR` | Carpeta de dades brutes | `data/raw` |

---

## 🚀 Ús del pipeline

### Execució completa (recomanada)

```bash
# Usa el CSV mestre existent (més ràpid):
python main.py --skip-extract

# Pipeline complet des de l'API:
python main.py

# Sense mapa ni gràfics (només exportació de dades):
python main.py --skip-extract --no-map --no-charts

# Directori de sortida personalitzat:
python main.py --skip-extract --output-dir output/

# Log detallat (DEBUG):
python main.py --skip-extract --verbose

# Llistar fitxers generats:
python main.py --list-outputs
```

### Seqüència del pipeline

```
1. EXTRACT   → Carrega el CSV mestre (o raw/*.json com a fallback)
2. TRANSFORM → Neteja, tipificació i càlcul de mètriques derivades
3. EXPORT    → CSV + XLSX a reports/ (compatibles amb Power BI)
4. MAP       → Mapa interactiu HTML (folium) — IDJ per municipi
5. CHARTS    → Gràfics PNG per al dossier polític
```

### Sortides generades a `reports/`

| Fitxer | Contingut |
|---|---|
| `mapa_idj_camp_tarragona.html` | Mapa interactiu de bombolles IDJ |
| `Mareas_PowerBI_Export.csv` | Dataset net per a Power BI |
| `Mareas_PowerBI_Export.xlsx` | Excel per a presentacions |
| `pipeline_ranking_idj.png` | Rànquing IDJ per municipi |
| `pipeline_rfdb_ist.png` | Scatter RFDB vs IST per comarca |

---

## 🔬 API d'Idescat — Ús programàtic

### Extreure un indicador

```python
from src.extractor import fetch_indicator, save_raw

data = fetch_indicator("emex/v1/emex", territorial_codes=["01", "02", "03", "04", "05"])
save_raw(data, "poblacio_2024")
```

### Transformar i filtrar

```python
from src.transformer import normalize_json_response, filter_camp_tarragona, save_processed
import json

with open("data/raw/poblacio_2024.json") as f:
    raw = json.load(f)

df = normalize_json_response(raw, "poblacio")
df = filter_camp_tarragona(df)
save_processed(df, "poblacio_camp_tarragona")
```

### Generar el mapa manualment

```python
from src.mapper import build_bubble_map, save_map_html
from src.transformer import load_master_csv

df = load_master_csv()
mapa = build_bubble_map(df)
save_map_html(mapa, "mapa_idj_camp_tarragona.html")
```

---

## 🧪 Tests

```bash
# Executar tots els tests
pytest tests/ -v

# Amb informe de cobertura
pytest tests/ -v --cov=src --cov-report=term-missing
```

---

## 📊 Fonts de dades

| Font | URL | Descripció |
|---|---|---|
| **Idescat API** | [api.idescat.cat](https://api.idescat.cat) | API pública de l'Institut d'Estadística de Catalunya |
| **INE** | [ine.es](https://www.ine.es) | Padró municipal i Cens de Població |
| **SOC** | [observatoritreball.gencat.cat](https://observatoritreball.gencat.cat) | Dades d'atur i contractació |

### Comarques del Camp de Tarragona (codis Idescat)

| Comarca | Codi |
|---|---|
| Alt Camp | 01 |
| Baix Camp | 02 |
| Conca de Barberà | 03 |
| Priorat | 04 |
| Tarragonès | 05 |

---

## 🏗️ Arquitectura del pipeline

```
API Idescat
    │
    ▼
extractor.py ──► data/raw/*.json
    │
    ▼
transformer.py
    ├── load_master_csv()
    ├── normalize_json_response()
    ├── filter_camp_tarragona()
    ├── filter_youth()
    └── save_processed()
    │
    ▼
pipeline.py (orquestrador)
    ├── _step_extract()
    ├── _step_transform()
    ├── _step_export()
    ├── _step_map()    ──► mapper.py → reports/*.html
    └── _step_charts() ──► reports/*.png
    │
    ▼
reports/ → Power BI / PDF Incidència Política
```

---

## 📄 Llicència

© 2025 Associació Mareas. Ús intern per a incidència política i recerca social.
