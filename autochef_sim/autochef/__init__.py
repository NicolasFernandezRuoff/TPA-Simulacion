"""
Paquete de simulación del lazo de control AutoChef (vitrocerámica Bosch NETP669SUC).
Materia: Tecnologías de Automatización - UTN FRBA (Comisión K4521).
"""

from .params import SimulationParams, ParameterCategory, SignalMetadata
from .plant import ThermalPlant
from .sensor import ThermocoupleSensor
from .controller import OnOffHysteresisController
from .actuator import RadiantActuator
from .safety import SafetyInterlocks, SafetyStatus
from .disturbances import DisturbanceManager, DisturbanceProfile
from .scan_cycle import ScanCycleOrchestrator
from .simulator import AutoChefSimulator
from .metrics import SimulationMetrics, VerificationEngine, CriterionResult, CriterionStatus
from .theory import ControlTheoryAnalysis

__all__ = [
    "SimulationParams",
    "ParameterCategory",
    "SignalMetadata",
    "ThermalPlant",
    "ThermocoupleSensor",
    "OnOffHysteresisController",
    "RadiantActuator",
    "SafetyInterlocks",
    "SafetyStatus",
    "DisturbanceManager",
    "DisturbanceProfile",
    "ScanCycleOrchestrator",
    "AutoChefSimulator",
    "SimulationMetrics",
    "VerificationEngine",
    "CriterionResult",
    "CriterionStatus",
    "ControlTheoryAnalysis",
]

