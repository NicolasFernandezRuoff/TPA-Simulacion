"""
Punto de Entrada Principal del Simulador AutoChef (Bosch NETP669SUC).

Permite ejecutar:
1. Interfaz gráfica completa de escritorio en tiempo real (por defecto):
       python main.py
2. Modo headless sin GUI para verificación instantánea y generación de informes:
       python main.py --headless --time 3000 --output-png figura_4.png
"""

import sys
import os
import argparse

# Asegurar que el directorio raíz del proyecto esté en el path de búsqueda de módulos
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PARENT_DIR = os.path.dirname(CURRENT_DIR)
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)
if PARENT_DIR not in sys.path:
    sys.path.insert(0, PARENT_DIR)


def main() -> None:
    """Función principal de arranque."""
    parser = argparse.ArgumentParser(description="Simulador del Lazo de Control AutoChef Bosch NETP669SUC")
    parser.add_argument("--headless", action="store_true", help="Ejecutar en modo sin interfaz gráfica (Headless)")
    parser.add_argument("--time", type=float, default=1800.0, help="Tiempo de simulación para modo headless [s]")
    parser.add_argument("--output-png", type=str, default="figura_4_reproducida.png", help="Ruta de gráfico PNG de salida")
    parser.add_argument("--output-csv", type=str, default="simulacion_autochef.csv", help="Ruta de archivo CSV de salida")

    # Si se pasan argumentos o si se especifica --headless
    args, unknown = parser.parse_known_args()

    if args.headless:
        from autochef_sim.autochef.headless import run_figura_4_scenario
        run_figura_4_scenario(
            total_time=args.time,
            output_png=args.output_png,
            output_csv=args.output_csv
        )
        sys.exit(0)
    else:
        # Arranque de la GUI PySide6
        from PySide6.QtWidgets import QApplication
        from PySide6.QtCore import Qt
        from autochef_sim.gui.main_window import MainWindow

        # Configuración de escalado para pantallas de alta densidad (HiDPI)
        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )

        app = QApplication(sys.argv)
        app.setStyle("Fusion")

        window = MainWindow()
        window.show()

        sys.exit(app.exec())


if __name__ == "__main__":
    main()

