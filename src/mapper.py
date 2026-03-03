"""
mapper.py
=========
Generació de mapes interactius amb Folium per als municipis del Camp de Tarragona.

Funcions principals:
- COORDS_MUNICIPIS: Diccionari {codi_INE: (lat, lon)} per als municipis del dataset.
- build_bubble_map: Mapa de bombolles colorejades per IDJ i dimensionades per Atur.
- build_choropleth_map: Mapa coroplètic si disposem de GeoJSON municipal.
- save_map_html: Desa el mapa final a reports/.
- fetch_geojson_municipis: Descarrega el GeoJSON públic de l'ICGC i el filtra.
"""

from __future__ import annotations

import os
import json
import requests
from pathlib import Path

import pandas as pd
import folium
from folium.plugins import MarkerCluster, MiniMap

from src.utils import get_logger

logger = get_logger(__name__)

# ────────────────────────────────────────────────────────────
# Coordenades geogràfiques (lat, lon) dels municipis del dataset
# Font: Institut Cartogràfic i Geològic de Catalunya
# ────────────────────────────────────────────────────────────
COORDS_MUNICIPIS: dict[int, tuple[float, float]] = {
    43905: (41.0737,  1.1341),   # Salou
    43148: (41.1194,  1.2445),   # Tarragona
    43123: (41.1523,  1.1064),   # Reus
    43038: (41.0661,  1.0614),   # Cambrils
    43173: (41.1007,  1.1471),   # Vila-seca
    43164: (41.2806,  1.2540),   # Valls
    43086: (41.3779,  1.1603),   # Montblanc
    43055: (41.1407,  0.8241),   # Falset
    43153: (41.1431,  1.3952),   # Torredembarra
    43012: (41.1323,  1.3627),   # Altafulla
    43047: (41.1594,  1.2272),   # Constantí
    43129: (41.1314,  1.0601),   # Riudoms
}

# Centre aproximat del Camp de Tarragona
CENTRE_CAMP_TARRAGONA = (41.17, 1.14)

# Paleta de colors per franges de l'IDJ (de verd a vermell)
IDJ_PALETTE = {
    "molt_baix":  ("#2ecc71", 0,    5),
    "baix":       ("#a8e063", 5,   15),
    "mig":        ("#f1c40f", 15,  40),
    "alt":        ("#e67e22", 40,  80),
    "molt_alt":   ("#e74c3c", 80,  float("inf")),
}

# URL del servei WFS de l'ICGC (límits municipals de Catalunya, GeoJSON)
GEOJSON_ICGC_URL = (
    "https://geoserveis.icgc.cat/icc_mapesmultibase/utm/wfs/service?"
    "service=WFS&version=1.0.0&request=GetFeature"
    "&typeName=betaindex:munis_5k&outputFormat=application/json"
    "&CQL_FILTER=codiprov=%2743%27"  # Província de Tarragona (codi 43)
)

# Font de fallback: GeoJSON simplificat de municipis espanyols (INE)
GEOJSON_FALLBACK_URL = (
    "https://raw.githubusercontent.com/codeforamerica/"
    "click_that_hood/master/public/data/spain.geojson"
)

EXTERNAL_DIR = Path("data/external")
REPORTS_DIR  = Path("reports")


# ────────────────────────────────────────────────────────────
# Helpers de color
# ────────────────────────────────────────────────────────────

def _idj_to_color(idj_value: float) -> str:
    """Retorna el color hexadecimal corresponent al valor d'IDJ."""
    for _, (color, low, high) in IDJ_PALETTE.items():
        if low <= idj_value < high:
            return color
    return "#95a5a6"  # gris per a NaN / fora de rang


def _idj_to_radius(idj_value: float, scale: float = 0.8) -> float:
    """Calcula el radi del cercle proporcional a l'IDJ (mínim 6, màxim 50)."""
    return max(6.0, min(float(idj_value) * scale, 50.0))


# ────────────────────────────────────────────────────────────
# Mapa de bombolles (fiable, sense GeoJSON)
# ────────────────────────────────────────────────────────────

def build_bubble_map(df: pd.DataFrame) -> folium.Map:
    """
    Crea un mapa interactiu de bombolles on:
    - Color    → franja de l'IDJ (verd=baixa precarietat → vermell=alta)
    - Radi     → proporcional a l'IDJ
    - Tooltip  → informació completa del municipi en passar el ratolí
    - Popup    → fitxa detallada en fer clic

    Parameters
    ----------
    df : pd.DataFrame
        Ha de contenir: Codi_INE, Municipi, Nom_Comarca, Atur,
        RFDB_hab, IST, IDJ.

    Returns
    -------
    folium.Map
    """
    m = folium.Map(
        location=CENTRE_CAMP_TARRAGONA,
        zoom_start=10,
        tiles=None,
        prefer_canvas=True,
    )

    # Capa base CartoDB Dark (d'acord amb l'estètica del projecte)
    folium.TileLayer(
        tiles="https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png",
        attr='&copy; <a href="https://carto.com/">CARTO</a>',
        name="CartoDB Dark",
        max_zoom=19,
    ).add_to(m)

    # Capa alternativa (clara) per a exportació a PDF
    folium.TileLayer(
        tiles="OpenStreetMap",
        name="OpenStreetMap",
    ).add_to(m)

    # Llegenda dinàmica
    _add_legend(m)

    # Minimap
    MiniMap(toggle_display=True, tile_layer="CartoDB positron").add_to(m)

    # Bombolles
    fg = folium.FeatureGroup(name="Municipis — IDJ", show=True)

    for _, row in df.iterrows():
        codi = int(row.get("Codi_INE", 0))
        if codi not in COORDS_MUNICIPIS:
            logger.warning(f"Coordenades no trobades per a Codi_INE={codi} ({row.get('Municipi','')})")
            continue

        lat, lon  = COORDS_MUNICIPIS[codi]
        idj       = row.get("IDJ",      float("nan"))
        atur      = row.get("Atur",     "N/D")
        rfdb      = row.get("RFDB_hab", "N/D")
        ist       = row.get("IST",      "N/D")
        comarca   = row.get("Nom_Comarca", "")
        municipi  = row.get("Municipi",   "")

        if pd.isna(idj):
            color  = "#95a5a6"
            radius = 8.0
        else:
            color  = _idj_to_color(idj)
            radius = _idj_to_radius(idj)

        # Tooltip (hover)
        tooltip_html = (
            f"<b style='font-size:13px'>{municipi}</b><br>"
            f"<i>{comarca}</i><br>"
            f"<hr style='margin:4px 0'>"
            f"🔴 IDJ: <b>{idj:.2f}</b><br>"
            f"📉 Atur: <b>{atur:,.0f}</b> persones<br>"
            f"💶 RFDB/hab: {f'{rfdb:,.0f}€' if isinstance(rfdb, float) else rfdb}<br>"
            f"📊 IST: {ist}"
        )

        # Popup (clic)
        popup_html = f"""
        <div style="font-family:sans-serif;width:220px">
          <h4 style="margin:0;color:#333">{municipi}</h4>
          <p style="margin:2px 0;color:#777;font-size:12px">{comarca}</p>
          <hr/>
          <table style="width:100%;font-size:13px">
            <tr><td>🔴 <b>IDJ</b></td><td><b style="color:{color}">{idj:.2f}</b></td></tr>
            <tr><td>📉 Atur registrat</td><td>{f'{atur:,.0f}' if isinstance(atur, float) else atur}</td></tr>
            <tr><td>💶 RFDB / hab.</td><td>{f'{rfdb:,.0f}€' if isinstance(rfdb, float) else rfdb}</td></tr>
            <tr><td>📊 IST</td><td>{ist}</td></tr>
            <tr><td>🏢 Codi INE</td><td>{codi}</td></tr>
          </table>
        </div>
        """

        folium.CircleMarker(
            location=[lat, lon],
            radius=radius,
            color="white",
            weight=1.0,
            fill=True,
            fill_color=color,
            fill_opacity=0.85,
            tooltip=folium.Tooltip(tooltip_html, sticky=True),
            popup=folium.Popup(popup_html, max_width=250),
        ).add_to(fg)

    fg.add_to(m)
    folium.LayerControl(collapsed=False).add_to(m)

    logger.info(f"Mapa de bombolles creat amb {len(df)} municipis")
    return m


# ────────────────────────────────────────────────────────────
# GeoJSON — descàrrega i filtratge
# ────────────────────────────────────────────────────────────

def fetch_geojson_municipis(
    force_download: bool = False,
    cache_path: Path | None = None,
) -> dict | None:
    """
    Descarrega el GeoJSON de límits municipals de la província de Tarragona
    des del WFS de l'ICGC. Aplica caché local.

    Parameters
    ----------
    force_download : bool
        Si True, ignorar el caché i descarregar sempre.
    cache_path : Path, optional
        Ruta on desar el GeoJSON. Per defecte data/external/municipis_tarragona.geojson.

    Returns
    -------
    dict or None
        GeoJSON parsejat, o None si la descàrrega falla.
    """
    if cache_path is None:
        cache_path = EXTERNAL_DIR / "municipis_tarragona.geojson"

    EXTERNAL_DIR.mkdir(parents=True, exist_ok=True)

    if cache_path.exists() and not force_download:
        logger.info(f"GeoJSON carregat des del caché: {cache_path}")
        with open(cache_path, encoding="utf-8") as f:
            return json.load(f)

    logger.info("Descarregant GeoJSON de l'ICGC…")
    try:
        resp = requests.get(GEOJSON_ICGC_URL, timeout=30)
        resp.raise_for_status()
        geojson = resp.json()
        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump(geojson, f, ensure_ascii=False)
        logger.info(f"GeoJSON desat a {cache_path}")
        return geojson
    except Exception as e:
        logger.warning(f"ICGC WFS no accessible: {e}. Es farà servir el mapa de bombolles.")
        return None


def _filter_geojson_to_comarques(
    geojson: dict,
    codi_ine_set: set[str | int],
    codi_field: str = "codimuni",
) -> dict:
    """Filtra un GeoJSON per mantenir només els municipis del dataset."""
    codi_ine_str = {str(c) for c in codi_ine_set}
    features = [
        f for f in geojson.get("features", [])
        if str(f.get("properties", {}).get(codi_field, "")) in codi_ine_str
    ]
    logger.info(f"GeoJSON filtrat: {len(features)} municipis coincidents")
    return {**geojson, "features": features}


# ────────────────────────────────────────────────────────────
# Mapa coroplètic (si GeoJSON disponible)
# ────────────────────────────────────────────────────────────

def build_choropleth_map(df: pd.DataFrame, geojson: dict, indicador: str = "IDJ") -> folium.Map:
    """
    Crea un mapa coroplètic usant límits municipals GeoJSON.

    Parameters
    ----------
    df : pd.DataFrame
        Dataset amb Codi_INE i l'indicador escollit.
    geojson : dict
        GeoJSON amb les geometries municipals.
    indicador : str
        Columna numèrica del df a representar. Per defecte 'IDJ'.

    Returns
    -------
    folium.Map
    """
    m = folium.Map(
        location=CENTRE_CAMP_TARRAGONA,
        zoom_start=10,
        tiles=None,
    )
    folium.TileLayer(
        "https://{s}.basemaps.cartocdn.com/dark_nolabels/{z}/{x}/{y}{r}.png",
        attr='&copy; CARTO',
        name="CartoDB Dark (no labels)",
    ).add_to(m)
    folium.TileLayer("CartoDB positron", name="CartoDB Positron").add_to(m)

    MiniMap(toggle_display=True).add_to(m)

    # Prepara el df amb clau com a string
    df_map = df[["Codi_INE", "Municipi", indicador]].copy()
    df_map["Codi_INE_str"] = df_map["Codi_INE"].astype(str)

    folium.Choropleth(
        geo_data=geojson,
        data=df_map,
        columns=["Codi_INE_str", indicador],
        key_on="feature.properties.codimuni",
        fill_color="YlOrRd",
        fill_opacity=0.8,
        line_opacity=0.5,
        line_color="white",
        nan_fill_color="#444",
        legend_name=f"{indicador} — Camp de Tarragona",
        name=f"Coroplètic {indicador}",
        highlight=True,
    ).add_to(m)

    # Afegir tooltips sobre els polígons
    folium.GeoJson(
        geojson,
        name="Etiquetes municipis",
        style_function=lambda x: {"fillOpacity": 0, "weight": 0},
        tooltip=folium.GeoJsonTooltip(
            fields=["codimuni", "nommuni"],
            aliases=["Codi INE", "Municipi"],
            localize=True,
        ),
    ).add_to(m)

    folium.LayerControl(collapsed=False).add_to(m)
    _add_legend(m, title=indicador)

    logger.info(f"Mapa coroplètic creat per a l'indicador '{indicador}'")
    return m


# ────────────────────────────────────────────────────────────
# Llegenda HTML
# ────────────────────────────────────────────────────────────

def _add_legend(m: folium.Map, title: str = "IDJ") -> None:
    """Afegeix una llegenda de colors al mapa."""
    labels = [
        ("#2ecc71", "Baix (0–5)"),
        ("#a8e063", "Moderat (5–15)"),
        ("#f1c40f", "Mig (15–40)"),
        ("#e67e22", "Alt (40–80)"),
        ("#e74c3c", "Molt alt (80+)"),
        ("#95a5a6", "Sense dades"),
    ]
    items = "".join(
        f'<li><span style="background:{c};width:14px;height:14px;'
        f'display:inline-block;border-radius:50%;margin-right:6px"></span>{label}</li>'
        for c, label in labels
    )
    legend_html = f"""
    <div style="
        position:fixed;bottom:30px;left:30px;z-index:1000;
        background:rgba(20,20,30,0.92);color:#e0e0e0;
        border:1px solid #555;border-radius:8px;padding:12px 16px;
        font-family:sans-serif;font-size:12px;min-width:180px;
        box-shadow:0 2px 8px rgba(0,0,0,0.5)">
      <b style="font-size:13px">Índex de Desemparament<br>Juvenil ({title})</b>
      <ul style="list-style:none;padding:0;margin:8px 0 0 0">{items}</ul>
      <p style="margin:8px 0 0;font-size:10px;color:#888">
        Font: Idescat · Associació Mareas 2025
      </p>
    </div>
    """
    m.get_root().html.add_child(folium.Element(legend_html))


# ────────────────────────────────────────────────────────────
# Exportació HTML
# ────────────────────────────────────────────────────────────

def save_map_html(m: folium.Map, filename: str = "mapa_idj_camp_tarragona.html") -> Path:
    """
    Desa el mapa interactiu com a fitxer HTML autocontingut a reports/.

    Parameters
    ----------
    m : folium.Map
        Objecte mapa a exportar.
    filename : str
        Nom del fitxer de sortida.

    Returns
    -------
    Path
        Ruta absoluta del fitxer HTML generat.
    """
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    filepath = REPORTS_DIR / filename
    m.save(str(filepath))
    logger.info(f"Mapa desat a: {filepath}")
    return filepath
