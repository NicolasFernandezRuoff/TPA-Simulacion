"""
Lanzador raíz para el Simulador AutoChef.
Permite ejecutar el programa cómodamente directamente con:
    python main.py
o en modo headless con:
    python main.py --headless
"""

import sys
import os

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from autochef_sim.main import main

if __name__ == "__main__":
    main()

