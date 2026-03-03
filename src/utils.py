"""
utils.py
========
Funcions auxiliars reutilitzables:
- Configuració de logs estructurats amb colorlog.
- Manejo d'errors de peticions HTTP.
- Helpers de dates i de rutes de fitxers.
"""

import os
import sys
import logging
from pathlib import Path
from datetime import datetime

# Intentem colorlog per a una millor experiència de dev; fallback a logging estàndard
try:
    import colorlog

    _USE_COLORLOG = True
except ImportError:
    _USE_COLORLOG = False

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()


# ────────────────────────────────────────────────────────────
# Logger
# ────────────────────────────────────────────────────────────

def get_logger(name: str) -> logging.Logger:
    """
    Retorna un logger configurat amb colors (si colorlog està disponible)
    o amb format estàndard.

    Parameters
    ----------
    name : str
        Normalment __name__ del mòdul que el crida.

    Returns
    -------
    logging.Logger

    Examples
    --------
    >>> logger = get_logger(__name__)
    >>> logger.info("Missatge informatiu")
    """
    logger = logging.getLogger(name)

    if logger.handlers:
        # Evitem duplicar handlers si el logger ja s'ha configurat
        return logger

    logger.setLevel(getattr(logging, LOG_LEVEL, logging.INFO))

    if _USE_COLORLOG:
        handler = colorlog.StreamHandler(sys.stdout)
        handler.setFormatter(
            colorlog.ColoredFormatter(
                "%(log_color)s%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
                log_colors={
                    "DEBUG": "cyan",
                    "INFO": "green",
                    "WARNING": "yellow",
                    "ERROR": "red",
                    "CRITICAL": "bold_red",
                },
            )
        )
    else:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(
            logging.Formatter(
                "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
        )

    logger.addHandler(handler)
    return logger


# ────────────────────────────────────────────────────────────
# Error handling
# ────────────────────────────────────────────────────────────

def handle_request_error(error: Exception, url: str, params: dict) -> None:
    """
    Registra un error HTTP de forma estructurada.

    Parameters
    ----------
    error : Exception
        L'excepció capturada.
    url : str
        URL de la petició fallida.
    params : dict
        Paràmetres de la petició.
    """
    logger = get_logger(__name__)
    logger.error(
        f"Error HTTP | URL: {url} | Params: {params} | Error: {error}"
    )


# ────────────────────────────────────────────────────────────
# Helpers de fitxers i dates
# ────────────────────────────────────────────────────────────

def ensure_dir(path: str | Path) -> Path:
    """
    Crea el directori si no existeix i el retorna com a Path.

    Parameters
    ----------
    path : str or Path

    Returns
    -------
    Path
    """
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


def timestamped_filename(base_name: str, extension: str = "csv") -> str:
    """
    Genera un nom de fitxer amb marca de temps.

    Parameters
    ----------
    base_name : str
        Nom base del fitxer (ex: 'atur_juvenil').
    extension : str
        Extensió del fitxer. Per defecte 'csv'.

    Returns
    -------
    str
        Ex: 'atur_juvenil_20240315_143022.csv'

    Examples
    --------
    >>> name = timestamped_filename("atur_juvenil")
    >>> name.startswith("atur_juvenil_")
    True
    """
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"{base_name}_{ts}.{extension}"


def list_raw_files(extension: str = "json") -> list[Path]:
    """
    Llista tots els fitxers bruts d'un tipus donat a data/raw/.

    Parameters
    ----------
    extension : str
        Extensió dels fitxers a llistar. Per defecte 'json'.

    Returns
    -------
    list[Path]
    """
    raw_dir = Path(os.getenv("RAW_DIR", "data/raw"))
    if not raw_dir.exists():
        return []
    return sorted(raw_dir.glob(f"*.{extension}"))
