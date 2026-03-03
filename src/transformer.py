"""
transformer.py
==============
Lògica de neteja, filtratge (Camp de Tarragona) i merge de dades.

Funcions principals:
- load_master_csv: Carrega el CSV mestre en format europeu (sep=';', decimal=',').
- normalize_json_response: Converteix la resposta JSON d'Idescat a DataFrame.
- filter_camp_tarragona: Filtra registres per a les 5 comarques d'interès.
- filter_youth: Filtra per franja d'edat juvenil (16–35 anys).
- merge_indicators: Fes un merge entre dos DataFrames per codi territorial i any.
- save_processed: Desa el DataFrame final a data/processed/ (CSV i XLSX).
"""

import os
import pandas as pd
from pathlib import Path
from dotenv import load_dotenv
from src.utils import get_logger, ensure_dir, timestamped_filename

load_dotenv()

logger = get_logger(__name__)

OUTPUT_DIR = Path(os.getenv("OUTPUT_DIR", "data/processed"))
PROCESSED_DIR = Path(os.getenv("OUTPUT_DIR", "data/processed"))
MASTER_CSV_FILENAME = "Mareas_Master_Juventud.csv"

# Noms de columnes estàndard del CSV mestre
MAPEIG_COLUMNES = {
    "Codi_INE":                    "Codi_INE",
    "Municipi":                    "Municipi",
    "Atur registrat":              "Atur",
    "Afiliats a la Seguretat Social segons residència de l'afiliat": "Afiliats_SS",
    "RFDB per habitant":           "RFDB_hab",
    "Índex socioeconòmic territorial": "IST",
    "Codi_Comarca":                "Codi_Comarca",
    "Nom_Comarca":                 "Nom_Comarca",
    "Instalaciones_Juveniles":     "Instalaciones_Juveniles",
    "Entidades_Asociativas":       "Entidades_Asociativas",
    "Indice_Desamparo_Juvenil":    "IDJ",
}

# Codis INE de comarques del Camp de Tarragona (codi numèric de 2 dígits Idescat)
CAMP_TARRAGONA_COMARCA_CODES = {
    "01": "Alt Camp",
    "02": "Baix Camp",
    "03": "Conca de Barberà",
    "04": "Priorat",
    "05": "Tarragonès",
}

YOUTH_AGE_MIN = int(os.getenv("YOUTH_AGE_MIN", 16))
YOUTH_AGE_MAX = int(os.getenv("YOUTH_AGE_MAX", 35))


# ────────────────────────────────────────────────────────────
# Càrrega del CSV mestre
# ────────────────────────────────────────────────────────────

def load_master_csv(
    filepath: str | Path | None = None,
    rename_cols: bool = True,
) -> pd.DataFrame:
    """
    Carrega el CSV mestre de Mareas en format europeu (sep=';', decimal=',').

    El CSV utilitza punt i coma com a separador de camps i coma com a separador
    decimal, que és el format estàndard de les exportacions de dades espanyoles/catalanes.

    Parameters
    ----------
    filepath : str or Path, optional
        Ruta al fitxer CSV. Si és None, busca
        ``data/processed/Mareas_Master_Juventud.csv`` per defecte.
    rename_cols : bool
        Si True, reanomena les columnes llargues amb noms curts (veure MAPEIG_COLUMNES).

    Returns
    -------
    pd.DataFrame
        DataFrame net amb columnes numèriques correctament tipificades.

    Examples
    --------
    >>> df = load_master_csv()
    >>> 'Atur' in df.columns
    True
    """
    if filepath is None:
        filepath = PROCESSED_DIR / MASTER_CSV_FILENAME

    filepath = Path(filepath)
    if not filepath.exists():
        logger.error(f"Fitxer no trobat: {filepath}")
        return pd.DataFrame()

    df = pd.read_csv(
        filepath,
        sep=";",
        decimal=",",
        encoding="utf-8",
    )

    if rename_cols:
        df = df.rename(columns=MAPEIG_COLUMNES)

    # Conversió a numèric per a columnes esperades
    numeric_cols = ["Atur", "Afiliats_SS", "RFDB_hab", "IST",
                    "Instalaciones_Juveniles", "Entidades_Asociativas", "IDJ"]
    existing_numeric = [c for c in numeric_cols if c in df.columns]
    df[existing_numeric] = df[existing_numeric].apply(pd.to_numeric, errors="coerce")

    logger.info(
        f"CSV mestre carregat: {len(df)} municipis, {len(df.columns)} columnes "
        f"— {filepath.name}"
    )
    return df


# ────────────────────────────────────────────────────────────
# Normalització
# ────────────────────────────────────────────────────────────

def normalize_json_response(raw_data: dict, indicator_name: str = "valor") -> pd.DataFrame:
    """
    Converteix la resposta JSON d'Idescat a un DataFrame de pandas normalitzat.

    Parameters
    ----------
    raw_data : dict
        Resposta JSON directa de l'API d'Idescat.
    indicator_name : str
        Nom que s'assignarà a la columna de valor numèric.

    Returns
    -------
    pd.DataFrame
        DataFrame normalitzat amb columnes: codi, nom, any, indicator_name.

    Examples
    --------
    >>> df = normalize_json_response({"data": []}, "atur")
    >>> isinstance(df, pd.DataFrame)
    True
    """
    try:
        # L'estructura de la resposta Idescat pot variar per endpoint.
        # Aquí tractem el cas genèric amb pd.json_normalize.
        records = raw_data.get("data", raw_data)
        df = pd.json_normalize(records)
        df.columns = [c.lower().strip().replace(" ", "_") for c in df.columns]

        # Renombrem la columna de valor si s'ha detectat
        value_cols = [c for c in df.columns if "valor" in c or "value" in c]
        if value_cols:
            df = df.rename(columns={value_cols[0]: indicator_name})

        logger.info(f"Normalitzats {len(df)} registres per a l'indicador '{indicator_name}'")
        return df
    except Exception as e:
        logger.error(f"Error en normalitzar JSON: {e}")
        return pd.DataFrame()


# ────────────────────────────────────────────────────────────
# Filtres territorials i demogràfics
# ────────────────────────────────────────────────────────────

def filter_camp_tarragona(
    df: pd.DataFrame,
    comarca_col: str = "codi_comarca",
) -> pd.DataFrame:
    """
    Filtra el DataFrame per a les comarques del Camp de Tarragona.

    Parameters
    ----------
    df : pd.DataFrame
        DataFrame d'entrada.
    comarca_col : str
        Nom de la columna que conté el codi de comarca.

    Returns
    -------
    pd.DataFrame
        DataFrame filtrat amb una nova columna 'nom_comarca'.

    Examples
    --------
    >>> import pandas as pd
    >>> df = pd.DataFrame({"codi_comarca": ["01", "99"], "valor": [100, 200]})
    >>> result = filter_camp_tarragona(df)
    >>> len(result) == 1
    True
    """
    if comarca_col not in df.columns:
        logger.warning(
            f"Columna '{comarca_col}' no trobada. Columnes disponibles: {list(df.columns)}"
        )
        return df

    valid_codes = list(CAMP_TARRAGONA_COMARCA_CODES.keys())
    df_filtered = df[df[comarca_col].astype(str).isin(valid_codes)].copy()
    df_filtered["nom_comarca"] = (
        df_filtered[comarca_col].astype(str).map(CAMP_TARRAGONA_COMARCA_CODES)
    )

    logger.info(
        f"Filtre territorial: {len(df_filtered)}/{len(df)} registres "
        f"pertanyen al Camp de Tarragona"
    )
    return df_filtered


def filter_youth(
    df: pd.DataFrame,
    age_col: str = "edat",
    age_min: int = YOUTH_AGE_MIN,
    age_max: int = YOUTH_AGE_MAX,
) -> pd.DataFrame:
    """
    Filtra el DataFrame per la franja d'edat juvenil.

    Parameters
    ----------
    df : pd.DataFrame
        DataFrame d'entrada.
    age_col : str
        Nom de la columna d'edat.
    age_min : int
        Edat mínima (inclusiva). Per defecte 16.
    age_max : int
        Edat màxima (inclusiva). Per defecte 35.

    Returns
    -------
    pd.DataFrame

    Examples
    --------
    >>> import pandas as pd
    >>> df = pd.DataFrame({"edat": [15, 20, 36], "valor": [1, 2, 3]})
    >>> result = filter_youth(df)
    >>> list(result["edat"]) == [20]
    True
    """
    if age_col not in df.columns:
        logger.warning(f"Columna '{age_col}' no trobada. S'omet el filtre d'edat.")
        return df

    df[age_col] = pd.to_numeric(df[age_col], errors="coerce")
    df_youth = df[df[age_col].between(age_min, age_max)].copy()

    logger.info(
        f"Filtre juvenil ({age_min}–{age_max} anys): "
        f"{len(df_youth)}/{len(df)} registres"
    )
    return df_youth


# ────────────────────────────────────────────────────────────
# Merge d'indicadors
# ────────────────────────────────────────────────────────────

def merge_indicators(
    df_left: pd.DataFrame,
    df_right: pd.DataFrame,
    on: list[str] | None = None,
    how: str = "inner",
) -> pd.DataFrame:
    """
    Fa un merge entre dos DataFrames per codi territorial i any.

    Parameters
    ----------
    df_left : pd.DataFrame
        DataFrame principal (base).
    df_right : pd.DataFrame
        DataFrame a fusionar.
    on : list[str], optional
        Columnes de merge. Per defecte ['codi_comarca', 'any'].
    how : str
        Tipus de join: 'inner', 'left', 'right', 'outer'. Per defecte 'inner'.

    Returns
    -------
    pd.DataFrame
        DataFrame resultant del merge.

    Examples
    --------
    >>> import pandas as pd
    >>> left = pd.DataFrame({"codi_comarca": ["01"], "any": [2023], "atur": [10.5]})
    >>> right = pd.DataFrame({"codi_comarca": ["01"], "any": [2023], "salari": [1200]})
    >>> result = merge_indicators(left, right)
    >>> "atur" in result.columns and "salari" in result.columns
    True
    """
    if on is None:
        on = ["codi_comarca", "any"]

    # Validem que les columnes de merge existeixin en ambdós DataFrames
    missing_left = [c for c in on if c not in df_left.columns]
    missing_right = [c for c in on if c not in df_right.columns]
    if missing_left:
        logger.error(f"Columnes de merge absents a df_left: {missing_left}")
        return df_left
    if missing_right:
        logger.error(f"Columnes de merge absents a df_right: {missing_right}")
        return df_left

    df_merged = pd.merge(df_left, df_right, on=on, how=how, suffixes=("_x", "_y"))
    logger.info(
        f"Merge completat ({how}): {len(df_merged)} registres resultants"
    )
    return df_merged


# ────────────────────────────────────────────────────────────
# Exportació
# ────────────────────────────────────────────────────────────

def save_processed(
    df: pd.DataFrame,
    base_name: str,
    formats: list[str] | None = None,
    timestamped: bool = False,
) -> dict[str, Path]:
    """
    Desa el DataFrame final processat a data/processed/ en CSV i/o XLSX.

    Parameters
    ----------
    df : pd.DataFrame
        DataFrame a exportar.
    base_name : str
        Nom base del fitxer (ex: 'atur_juvenil_camp_tarragona').
    formats : list[str], optional
        Llista de formats: ['csv', 'xlsx']. Per defecte ambdós.
    timestamped : bool
        Si True, afegeix marca de temps al nom del fitxer.

    Returns
    -------
    dict[str, Path]
        Diccionari {format: ruta_fitxer}.

    Examples
    --------
    >>> import pandas as pd
    >>> df = pd.DataFrame({"a": [1, 2]})
    >>> paths = save_processed(df, "test_export", formats=["csv"])
    >>> "csv" in paths
    True
    """
    if formats is None:
        formats = ["csv", "xlsx"]

    ensure_dir(OUTPUT_DIR)
    saved_paths = {}

    for fmt in formats:
        filename = (
            timestamped_filename(base_name, fmt)
            if timestamped
            else f"{base_name}.{fmt}"
        )
        filepath = OUTPUT_DIR / filename

        if fmt == "csv":
            df.to_csv(filepath, index=False, encoding="utf-8-sig")
        elif fmt == "xlsx":
            df.to_excel(filepath, index=False, engine="openpyxl")
        else:
            logger.warning(f"Format '{fmt}' no suportat. S'omet.")
            continue

        logger.info(f"Fitxer desat: {filepath}")
        saved_paths[fmt] = filepath

    return saved_paths
