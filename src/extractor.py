"""
extractor.py
============
Lògica de crides a l'API d'Idescat.

Funcions principals:
- fetch_indicator: Descarrega un indicador concret per a una llista de codis territorials.
- fetch_multiple_indicators: Descarrega múltiples indicadors en batch.
- save_raw: Desa la resposta JSON original a data/raw/.

Referència API: https://api.idescat.cat/
"""

import os
import json
import time
import requests
from pathlib import Path
from dotenv import load_dotenv
from src.utils import get_logger, handle_request_error

# Carrega variables d'entorn
load_dotenv()

logger = get_logger(__name__)

# ────────────────────────────────────────────────────────────
# Constants
# ────────────────────────────────────────────────────────────
BASE_URL = os.getenv("BASE_URL_IDESCAT", "https://api.idescat.cat")
RAW_DIR = Path(os.getenv("RAW_DIR", "data/raw"))

# Codis INE de les comarques del Camp de Tarragona
# Font: Idescat - Codi de comarca (2 dígits dins l'àmbit de Tarragona)
CAMP_TARRAGONA_COMARQUES = {
    "Alt Camp": "01",
    "Baix Camp": "02",
    "Conca de Barberà": "03",
    "Priorat": "04",
    "Tarragonès": "05",
}

# Rang d'edat juvenil (anys)
YOUTH_AGE_MIN = 16
YOUTH_AGE_MAX = 35

# Delay entre peticions per no sobrecarregar el servidor (seg)
REQUEST_DELAY = 0.5


# ────────────────────────────────────────────────────────────
# Funcions principals
# ────────────────────────────────────────────────────────────

def fetch_indicator(
    indicator_id: str,
    territorial_codes: list[str] | None = None,
    params: dict | None = None,
    output_format: str = "json",
) -> dict | None:
    """
    Descarrega un indicador de l'API Idescat.

    Parameters
    ----------
    indicator_id : str
        Identificador de l'indicador (ex: 'poblacio', 'atur').
    territorial_codes : list[str], optional
        Llista de codis territorials INE. Si és None, descarrega tots.
    params : dict, optional
        Paràmetres addicionals per a la petició GET.
    output_format : str
        Format de sortida ('json' o 'xml'). Per defecte 'json'.

    Returns
    -------
    dict or None
        Resposta JSON de l'API, o None si hi ha error.

    Examples
    --------
    >>> data = fetch_indicator("poblacio", territorial_codes=["01", "02"])
    """
    url = f"{BASE_URL}/{indicator_id}"
    request_params = {"format": output_format}

    if territorial_codes:
        # L'API Idescat accepta codis separats per comes
        request_params["codi"] = ",".join(territorial_codes)

    if params:
        request_params.update(params)

    logger.info(f"Petició a {url} | Paràmetres: {request_params}")

    try:
        response = requests.get(url, params=request_params, timeout=30)
        response.raise_for_status()
        time.sleep(REQUEST_DELAY)
        data = response.json()
        logger.info(f"Resposta correcta per a l'indicador '{indicator_id}'")
        return data
    except requests.exceptions.HTTPError as e:
        handle_request_error(e, url, request_params)
    except requests.exceptions.ConnectionError as e:
        logger.error(f"Error de connexió: {e}")
    except requests.exceptions.Timeout:
        logger.error(f"Timeout en la petició a {url}")
    except requests.exceptions.RequestException as e:
        logger.error(f"Error inesperat: {e}")

    return None


def fetch_multiple_indicators(
    indicators: list[str],
    territorial_codes: list[str] | None = None,
    params: dict | None = None,
) -> dict:
    """
    Descarrega múltiples indicadors i els retorna agrupats per clau.

    Parameters
    ----------
    indicators : list[str]
        Llista d'identificadors d'indicadors.
    territorial_codes : list[str], optional
        Llista de codis territorials INE.
    params : dict, optional
        Paràmetres addicionals comuns per a totes les peticions.

    Returns
    -------
    dict
        Diccionari {indicator_id: data} amb les respostes de l'API.

    Examples
    --------
    >>> results = fetch_multiple_indicators(["poblacio", "atur"])
    """
    results = {}
    for indicator in indicators:
        logger.info(f"Processant indicador: {indicator}")
        data = fetch_indicator(indicator, territorial_codes, params)
        if data is not None:
            results[indicator] = data
        else:
            logger.warning(f"No s'han obtingut dades per a '{indicator}'")
    return results


def save_raw(data: dict, filename: str) -> Path:
    """
    Desa la resposta JSON original a la carpeta data/raw/.

    Parameters
    ----------
    data : dict
        Dades a desar en format JSON.
    filename : str
        Nom del fitxer de sortida (sense extensió).

    Returns
    -------
    Path
        Ruta absoluta del fitxer desat.

    Examples
    --------
    >>> path = save_raw({"foo": "bar"}, "poblacio_2024")
    """
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    filepath = RAW_DIR / f"{filename}.json"

    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    logger.info(f"Dades desades a: {filepath}")
    return filepath
