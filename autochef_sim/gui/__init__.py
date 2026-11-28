"""
Módulo de Interfaz Gráfica de Usuario (GUI) para el Simulador AutoChef.
"""

from .cooktop_widget import CooktopWidget
from .plots_panel import PlotsPanel
from .controls_panel import ControlsPanel
from .verification_panel import VerificationPanel
from .theory_panel import TheoryPanel
from .main_window import MainWindow

__all__ = [
    "CooktopWidget",
    "PlotsPanel",
    "ControlsPanel",
    "VerificationPanel",
    "TheoryPanel",
    "MainWindow",
]

