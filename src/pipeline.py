"""
pipeline.py
===========
Orquestrador del pipeline ETL de Mareas Data Lab.

Seqüència:
  1. EXTRACT   — Carrega el dataset (CSV mestre o fallback a raw/)
  2. TRANSFORM — Neteja, filtratge, càlcul de mètriques derivades
  3. EXPORT    — Desa CSV + XLSX a la carpeta de sortida
  4. MAP       — Genera el mapa interactiu HTML (folium)
  5. CHARTS    — Genera els gràfics PNG (matplotlib)

Ús des de codi:
    from src.pipeline import Pipeline, PipelineConfig
    config = PipelineConfig()
    p = Pipeline(config)
    result = p.run()
"""

from __future__ import annotations

import time
import os
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import pandas as pd

warnings.filterwarnings("ignore")

from src.utils import get_logger
from src.transformer import load_master_csv, save_processed

logger = get_logger(__name__)


# ────────────────────────────────────────────────────────────
# Configuració
# ────────────────────────────────────────────────────────────

@dataclass
class PipelineConfig:
    """Configuració centralitzada del pipeline."""

    # Fitxers i directoris
    master_csv: Path = Path("data/processed/Mareas_Master_Juventud.csv")
    raw_dir:     Path = Path("data/raw")
    output_dir:  Path = Path("reports")

    # Flags de control
    skip_extract: bool = False   # Salta l'extracció i usa el CSV existent
    generate_map:    bool = True
    generate_charts: bool = True

    # Noms de fitxers de sortida
    csv_output:   str = "Mareas_PowerBI_Export.csv"
    xlsx_output:  str = "Mareas_PowerBI_Export.xlsx"
    map_filename: str = "mapa_idj_camp_tarragona.html"

    # Metadades del run
    run_label: str = ""

    def __post_init__(self):
        self.master_csv  = Path(self.master_csv)
        self.raw_dir     = Path(self.raw_dir)
        self.output_dir  = Path(self.output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)


# ────────────────────────────────────────────────────────────
# Resultat del pipeline
# ────────────────────────────────────────────────────────────

@dataclass
class PipelineResult:
    """Recull els resultats i mètriques d'una execució del pipeline."""

    success:        bool = False
    elapsed_sec:    float = 0.0
    municipis:      int = 0
    files_generated: list[Path] = field(default_factory=list)
    steps_done:     list[str]  = field(default_factory=list)
    steps_failed:   list[str]  = field(default_factory=list)
    df:             Optional[pd.DataFrame] = None

    def __str__(self) -> str:
        status = "✅ OK" if self.success else "❌ FALLADA"
        files = "\n".join(f"   ·  {f}" for f in self.files_generated)
        return (
            f"\n{'═'*55}\n"
            f"  RESULTAT DEL PIPELINE  — {status}\n"
            f"{'═'*55}\n"
            f"  Durada:    {self.elapsed_sec:.1f} s\n"
            f"  Municipis: {self.municipis}\n"
            f"  Steps OK:  {', '.join(self.steps_done) or '—'}\n"
            f"  Steps KO:  {', '.join(self.steps_failed) or '—'}\n"
            f"  Fitxers generats ({len(self.files_generated)}):\n{files}\n"
            f"{'═'*55}\n"
        )


# ────────────────────────────────────────────────────────────
# Pipeline
# ────────────────────────────────────────────────────────────

class Pipeline:
    """
    Orquestrador principal del pipeline ETL de Mareas Data Lab.

    Parameters
    ----------
    config : PipelineConfig
        Configuració del run.

    Examples
    --------
    >>> from src.pipeline import Pipeline, PipelineConfig
    >>> result = Pipeline(PipelineConfig()).run()
    >>> print(result)
    """

    def __init__(self, config: PipelineConfig | None = None):
        self.config = config or PipelineConfig()
        self.result = PipelineResult()
        self._df: pd.DataFrame | None = None

    # ── Punt d'entrada ────────────────────────────────────────

    def run(self) -> PipelineResult:
        """Executa el pipeline complet i retorna el resultat."""
        t0 = time.time()
        logger.info("=" * 55)
        logger.info("  MAREAS DATA LAB — Pipeline ETL")
        logger.info("=" * 55)

        steps = [
            ("EXTRACT",  self._step_extract),
            ("TRANSFORM", self._step_transform),
            ("EXPORT",   self._step_export),
        ]
        if self.config.generate_map:
            steps.append(("MAP", self._step_map))
        if self.config.generate_charts:
            steps.append(("CHARTS", self._step_charts))

        for name, fn in steps:
            logger.info(f"▶  {name}...")
            try:
                fn()
                self.result.steps_done.append(name)
                logger.info(f"✔  {name} completat")
            except Exception as exc:  # noqa: BLE001
                logger.error(f"✘  {name} ha fallat: {exc}")
                self.result.steps_failed.append(name)
                # Els steps d'export, map i charts no bloquegen el pipeline
                if name in ("EXTRACT", "TRANSFORM"):
                    break

        self.result.elapsed_sec = round(time.time() - t0, 1)
        self.result.success = len(self.result.steps_failed) == 0
        self.result.df = self._df
        logger.info(str(self.result))
        return self.result

    # ── Step 1: EXTRACT ───────────────────────────────────────

    def _step_extract(self) -> None:
        """
        Carrega el dataset mestre.

        Prioritat:
        1. Si ``skip_extract=True`` o el CSV existeix → càrrega directa.
        2. Futur: reconstrucció des de raw/ via extractor.py.
        """
        csv_path = self.config.master_csv

        if self.config.skip_extract or csv_path.exists():
            logger.info(f"   Carregant CSV existent: {csv_path}")
            self._df = load_master_csv(csv_path)
            logger.info(f"   {len(self._df)} municipis carregats "
                        f"({len(self._df.columns)} columnes)")
        else:
            # Fallback: intenta reconstruir des de data/raw/
            raw_files = list(self.config.raw_dir.glob("*.json"))
            if not raw_files:
                raise FileNotFoundError(
                    f"No s'ha trobat el CSV mestre ({csv_path}) "
                    f"ni cap fitxer JSON a {self.config.raw_dir}."
                )
            logger.warning(
                f"   CSV mestre no trobat. Reconstruint des de {len(raw_files)} "
                f"fitxers JSON a {self.config.raw_dir}/"
            )
            self._df = self._rebuild_from_raw(raw_files)

        self.result.municipis = len(self._df)

    def _rebuild_from_raw(self, raw_files: list[Path]) -> pd.DataFrame:
        """Reconstrueix un DataFrame des dels JSONs bruts de l'API Idescat."""
        import json
        from src.extractor import buscar_indicadors

        records = []
        indicadors = ["f242", "f377", "f7", "f385"]

        for filepath in raw_files:
            with open(filepath, encoding="utf-8") as f:
                data = json.load(f)
            codi = filepath.stem.replace("perfil_completo_", "")
            row = {"Codi_INE": codi}
            found = buscar_indicadors(data, indicadors)
            for item in found:
                nom = item.get("c", item.get("id", ""))
                val = str(item.get("v", "")).split(",")[0].replace(".", "").replace(",", ".")
                row[nom] = val
            records.append(row)

        df = pd.DataFrame(records)
        logger.info(f"   {len(df)} registres reconstruïts des de raw/")
        return df

    # ── Step 2: TRANSFORM ─────────────────────────────────────

    def _step_transform(self) -> None:
        """
        Aplica transformacions al dataset:
        - Garanteix que les columnes numèriques estan ben tipificades.
        - Calcula la Taxa d'Atur proxy (Atur / Afiliats_SS × 100).
        - Detecta i reporta NaN per comarca.
        """
        df = self._df.copy()

        # Columnes numèriques esperades
        numeric_cols = ["Atur", "Afiliats_SS", "RFDB_hab", "IST",
                        "Instalaciones_Juveniles", "Entidades_Asociativas", "IDJ"]
        existing = [c for c in numeric_cols if c in df.columns]
        df[existing] = df[existing].apply(pd.to_numeric, errors="coerce")

        # Mètrica derivada: Taxa d'Atur proxy
        if {"Atur", "Afiliats_SS"}.issubset(df.columns):
            df["Taxa_Atur_Proxy"] = (df["Atur"] / df["Afiliats_SS"] * 100).round(2)
            logger.info("   Taxa_Atur_Proxy calculada")

        # Informe de qualitat de dades
        nan_report = df[existing].isna().sum()
        cols_amb_nan = nan_report[nan_report > 0]
        if not cols_amb_nan.empty:
            for col, n in cols_amb_nan.items():
                municipis_nan = df.loc[df[col].isna(), "Municipi"].tolist()
                logger.warning(
                    f"   NaN detectat — {col}: {n} municipis ({', '.join(municipis_nan)})"
                )
        else:
            logger.info("   Qualitat de dades: cap NaN detectat")

        self._df = df
        logger.info(f"   Dataset transformat: {df.shape[0]} files × {df.shape[1]} columnes")

    # ── Step 3: EXPORT ────────────────────────────────────────

    def _step_export(self) -> None:
        """Exporta el dataset final a CSV (Power BI) i XLSX."""
        out = self.config.output_dir

        # CSV sense índex, decimal punt (estàndard Power BI)
        csv_path = out / self.config.csv_output
        self._df.to_csv(csv_path, index=False, encoding="utf-8-sig")
        self.result.files_generated.append(csv_path)
        logger.info(f"   CSV  → {csv_path}")

        # XLSX
        xlsx_path = out / self.config.xlsx_output
        self._df.to_excel(xlsx_path, index=False, engine="openpyxl")
        self.result.files_generated.append(xlsx_path)
        logger.info(f"   XLSX → {xlsx_path}")

    # ── Step 4: MAP ───────────────────────────────────────────

    def _step_map(self) -> None:
        """Genera el mapa interactiu HTML amb folium."""
        from src.mapper import build_bubble_map, save_map_html

        mapa = build_bubble_map(self._df)
        path = save_map_html(mapa, self.config.map_filename)
        self.result.files_generated.append(path)
        size_kb = os.path.getsize(path) / 1024
        logger.info(f"   MAP  → {path} ({size_kb:.0f} KB)")

    # ── Step 5: CHARTS ────────────────────────────────────────

    def _step_charts(self) -> None:
        """Genera els gràfics PNG de resum per al dossier polític."""
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import matplotlib.patches as mpatches

        out = self.config.output_dir

        dark_bg   = "#0f1117"
        panel_bg  = "#1a1d27"
        alert_red = "#ef5350"
        muted     = "#78909c"

        colors_comarca = {
            "Tarragonès": "#4fc3f7", "Baix Camp": "#81c784",
            "Alt Camp": "#ffb74d",   "Conca de Barberà": "#f48fb1",
            "Priorat": "#ce93d8",
        }

        plt.rcParams.update({
            "figure.facecolor": dark_bg, "axes.facecolor": panel_bg,
            "axes.edgecolor": "#444",    "axes.labelcolor": "#e0e0e0",
            "text.color": "#e0e0e0",     "xtick.color": "#aaa",
            "ytick.color": "#aaa",       "grid.color": "#333",
            "font.family": "DejaVu Sans","font.size": 10,
        })

        def _color_idj(v):
            if pd.isna(v): return muted
            if v < 5:  return "#2ecc71"
            if v < 15: return "#a8e063"
            if v < 40: return "#f1c40f"
            if v < 80: return "#e67e22"
            return "#e74c3c"

        charts_saved = []

        # ── Gràfic A: Rànquing IDJ ──────────────────────────
        df_s = self._df.sort_values("IDJ", ascending=True).dropna(subset=["IDJ"])
        if not df_s.empty:
            fig, ax = plt.subplots(figsize=(10, 6))
            clrs = [_color_idj(v) for v in df_s["IDJ"]]
            bars = ax.barh(df_s["Municipi"], df_s["IDJ"], color=clrs,
                           height=0.65, edgecolor="none")
            for bar, val in zip(bars, df_s["IDJ"]):
                ax.text(bar.get_width() + 0.3,
                        bar.get_y() + bar.get_height() / 2,
                        f"{val:.1f}", va="center", ha="left", fontsize=8.5, color="#ccc")
            legend_items = [
                ("#2ecc71", "0–5 Baix"), ("#a8e063", "5–15 Moderat"),
                ("#f1c40f", "15–40 Mig"), ("#e67e22", "40–80 Alt"), ("#e74c3c", "80+ Crític"),
            ]
            ax.legend(
                handles=[mpatches.Patch(color=c, label=l) for c, l in legend_items],
                loc="lower right", framealpha=0.12, fontsize=8,
            )
            ax.set_xlabel("Índex de Desemparament Juvenil (IDJ)")
            ax.set_title("Rànquing IDJ — Camp de Tarragona · Mareas 2025",
                         fontsize=13, fontweight="bold", pad=12)
            ax.grid(axis="x", alpha=0.25)
            ax.set_xlim(0, df_s["IDJ"].max() * 1.12)
            plt.tight_layout()
            p = out / "pipeline_ranking_idj.png"
            plt.savefig(p, dpi=150, bbox_inches="tight", facecolor=dark_bg)
            plt.close()
            charts_saved.append(p)

        # ── Gràfic B: Scatter RFDB vs IST ──────────────────
        df_c = self._df.dropna(subset=["RFDB_hab", "IST"])
        if not df_c.empty:
            fig, ax = plt.subplots(figsize=(10, 6))
            for comarca, grp in df_c.groupby("Nom_Comarca"):
                color = colors_comarca.get(comarca, muted)
                ax.scatter(grp["RFDB_hab"], grp["IST"], color=color,
                           s=120, edgecolors="white", lw=0.4, zorder=3,
                           alpha=0.9, label=comarca)
                for _, row in grp.iterrows():
                    ax.annotate(row["Municipi"], (row["RFDB_hab"], row["IST"]),
                                xytext=(6, 3), textcoords="offset points",
                                fontsize=8, color="#ccc")
            ax.axhline(100, color=alert_red, ls="--", lw=1.2, alpha=0.7,
                       label="IST = 100 (Catalunya)")
            ax.set_xlabel("RFDB per habitant (€)")
            ax.set_ylabel("Índex Socioeconòmic Territorial (IST)")
            ax.set_title("Capacitat econòmica vs. posició territorial",
                         fontsize=12, fontweight="bold", pad=12)
            ax.legend(framealpha=0.12, fontsize=8)
            ax.grid(alpha=0.25)
            plt.tight_layout()
            p = out / "pipeline_rfdb_ist.png"
            plt.savefig(p, dpi=150, bbox_inches="tight", facecolor=dark_bg)
            plt.close()
            charts_saved.append(p)

        for p in charts_saved:
            self.result.files_generated.append(p)
            logger.info(f"   PNG  → {p}")

        logger.info(f"   {len(charts_saved)} gràfics generats")
