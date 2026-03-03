#!/usr/bin/env python
"""
main.py — Mareas Data Lab
=========================
Punt d'entrada del pipeline ETL complet.

Seqüència:
  1. EXTRACT   → Carrega el dataset mestre (CSV o raw/)
  2. TRANSFORM → Neteja, tipificació i mètriques derivades
  3. EXPORT    → CSV + XLSX a reports/ (compatibles amb Power BI)
  4. MAP       → Mapa interactiu HTML (folium)
  5. CHARTS    → Gràfics PNG per al dossier polític

Ús:
  python main.py                        # Pipeline complet
  python main.py --skip-extract         # Usa el CSV existent (recomanat)
  python main.py --no-map               # Sense mapa (més ràpid)
  python main.py --no-charts            # Sense gràfics
  python main.py --output-dir output/   # Directori de sortida personalitzat
  python main.py --verbose              # Log DEBUG
  python main.py --list-outputs         # Mostra els fitxers generats a reports/
"""

import argparse
import sys
import os
from pathlib import Path

# Assegura que el directori arrel del projecte és al Python path
PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="main.py",
        description=(
            "Mareas Data Lab — Pipeline ETL de Precarietat Juvenil al Camp de Tarragona\n"
            "Associació Mareas · 2025"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
exemples:
  python main.py                          # Run complet per defecte
  python main.py --skip-extract           # Usa el CSV existent (recomanat)
  python main.py --output-dir output/     # Carpeta de sortida personalitzada
  python main.py --no-map --no-charts     # Només exportació de dades
  python main.py --verbose                # Activa log de DEBUG
  python main.py --list-outputs           # Llista fitxers generats
        """,
    )

    parser.add_argument(
        "--skip-extract",
        action="store_true",
        default=False,
        help="Salta l'extracció i carrega directament el CSV mestre existent.",
    )
    parser.add_argument(
        "--no-map",
        action="store_true",
        default=False,
        help="Salta la generació del mapa interactiu HTML.",
    )
    parser.add_argument(
        "--no-charts",
        action="store_true",
        default=False,
        help="Salta la generació de gràfics PNG.",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default="reports",
        metavar="DIR",
        help="Directori on es desen els fitxers de sortida. [default: reports]",
    )
    parser.add_argument(
        "--master-csv",
        type=str,
        default="data/processed/Mareas_Master_Juventud.csv",
        metavar="PATH",
        help="Ruta al CSV mestre. [default: data/processed/Mareas_Master_Juventud.csv]",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        default=False,
        help="Activa el nivell de log DEBUG.",
    )
    parser.add_argument(
        "--list-outputs",
        action="store_true",
        default=False,
        help="Llista tots els fitxers presents a la carpeta de sortida i surt.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version="Mareas Data Lab 0.2.0",
    )

    return parser.parse_args()


def list_outputs(output_dir: Path) -> None:
    """Mostra els fitxers presents a la carpeta de sortida."""
    if not output_dir.exists():
        print(f"La carpeta '{output_dir}' no existeix.")
        return
    files = sorted(output_dir.iterdir())
    if not files:
        print(f"La carpeta '{output_dir}' és buida.")
        return
    print(f"\n📁  {output_dir.resolve()}\n")
    total_kb = 0
    for f in files:
        if f.is_file():
            size_kb = f.stat().st_size / 1024
            total_kb += size_kb
            icon = _file_icon(f.suffix)
            print(f"  {icon}  {f.name:<45s}  {size_kb:6.1f} KB")
    print(f"\n  Total: {len([f for f in files if f.is_file()])} fitxers · {total_kb:.0f} KB\n")


def _file_icon(suffix: str) -> str:
    return {
        ".html": "🗺️ ",
        ".csv":  "📄",
        ".xlsx": "📊",
        ".png":  "🖼️ ",
        ".json": "🔵",
    }.get(suffix.lower(), "📎")


def _set_log_level(verbose: bool) -> None:
    import logging
    level = logging.DEBUG if verbose else logging.INFO
    root = logging.getLogger()
    root.setLevel(level)
    for handler in root.handlers:
        handler.setLevel(level)


def _print_banner() -> None:
    print("""
╔══════════════════════════════════════════════════════╗
║        🌊  MAREAS DATA LAB — Pipeline ETL           ║
║   Precarietat Juvenil · Camp de Tarragona · 2025    ║
╚══════════════════════════════════════════════════════╝
""")


def main() -> int:
    args = parse_args()

    _print_banner()

    # Acció especial: llistar fitxers de sortida
    if args.list_outputs:
        list_outputs(Path(args.output_dir))
        return 0

    # Configura el nivell de log
    if args.verbose:
        os.environ["LOG_LEVEL"] = "DEBUG"
    _set_log_level(args.verbose)

    # Construeix la configuració del pipeline
    from src.pipeline import Pipeline, PipelineConfig

    config = PipelineConfig(
        master_csv      = Path(args.master_csv),
        output_dir      = Path(args.output_dir),
        skip_extract    = args.skip_extract,
        generate_map    = not args.no_map,
        generate_charts = not args.no_charts,
    )

    # Mostra el resum de la configuració
    print("  Configuració:")
    print(f"    · CSV mestre    : {config.master_csv}")
    print(f"    · Output dir    : {config.output_dir}")
    print(f"    · Skip extract  : {config.skip_extract}")
    print(f"    · Genera mapa   : {config.generate_map}")
    print(f"    · Genera gràfics: {config.generate_charts}")
    print()

    # Executa el pipeline
    pipeline = Pipeline(config)
    result   = pipeline.run()

    # Codi de retorn: 0 = OK, 1 = error
    return 0 if result.success else 1


if __name__ == "__main__":
    sys.exit(main())
