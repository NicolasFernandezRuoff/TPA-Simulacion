"""
Módulo del Controlador ON/OFF con Histéresis.

Ley de control no lineal con memoria (evaluada cada Ts en el ciclo SCAN):
    e[k] = θi - f[k]   [V]

    si e[k] >= +e_band  (f[k] <= f_ON,  T_med <= T_ON)  --> q = 1  (enciende)
    si e[k] <= -e_band  (f[k] >= f_OFF, T_med >= T_OFF) --> q = 0  (apaga)
    si |e[k]| < e_band                                   --> q conserva valor anterior
"""

from __future__ import annotations
from dataclasses import dataclass
from typing import List, Optional
from .params import SimulationParams


@dataclass
class CommutationEvent:
    """Registro de un evento de conmutación del controlador."""
    timestamp: float        # [s] Tiempo de la simulación
    previous_q: int         # Estado anterior (0 o 1)
    new_q: int              # Nuevo estado (0 o 1)
    error_v: float          # Error en el instante de conmutación [V]
    feedback_v: float       # Tensión de realimentación f [V]
    measured_temp: float    # Temperatura medida [°C]
    real_temp: float        # Temperatura real de la sartén [°C]


class OnOffHysteresisController:
    """
    Controlador de dos posiciones (ON/OFF) con banda de histéresis.
    Representa el algoritmo ejecutado en el microcontrolador de la vitrocerámica.
    """

    def __init__(self, params: SimulationParams):
        self.params = params
        self.q: int = 0                     # Orden de control binaria q en {0, 1}
        self.e_k: float = 0.0               # Error discreto del ciclo actual [V]
        self.theta_i: float = 0.0           # Tensión de referencia actual [V]
        self.current_level: int = 5         # Nivel seleccionado (1 a 5)
        self.zone_enabled: bool = True      # Si la zona de cocción está encendida
        self.commutations: List[CommutationEvent] = []
        self.total_switches: int = 0

    def reset(self) -> None:
        """Reinicia el estado del controlador."""
        self.q = 0
        self.e_k = 0.0
        self.commutations.clear()
        self.total_switches = 0

    def set_level(self, level: int) -> None:
        """Modifica el nivel de fritura seleccionado (1 a 5)."""
        self.current_level = max(1, min(5, level))
        if self.zone_enabled:
            self.theta_i = self.params.get_reference_voltage(self.current_level)
        else:
            self.theta_i = 0.0

    def set_zone_enabled(self, enabled: bool) -> None:
        """Enciende o apaga la zona de cocción (nivel 0: apagado, sin referencia)."""
        self.zone_enabled = enabled
        if enabled:
            self.theta_i = self.params.get_reference_voltage(self.current_level)
        else:
            self.theta_i = 0.0
            self.q = 0

    def compute_control_order(self, f_k: float, current_time: float, real_temp: float) -> int:
        """
        Ejecuta la ley de control ON/OFF con histéresis a partir de f[k].
        
        Retorna q in {0, 1}.
        """
        if not self.zone_enabled:
            self.q = 0
            self.e_k = 0.0
            return 0

        # Cálculo del error en voltios: e[k] = θi - f[k]
        self.theta_i = self.params.get_reference_voltage(self.current_level)
        self.e_k = self.theta_i - f_k

        e_band = self.params.hysteresis_half_width_v
        prev_q = self.q
        new_q = prev_q

        # Evaluación con memoria (histéresis) con tolerancia de punto flotante (1e-12 V)
        tol = 1e-12
        if self.e_k >= (e_band - tol):
            new_q = 1
        elif self.e_k <= (-e_band + tol):
            new_q = 0
        else:
            new_q = prev_q

        # Registrar conmutación si cambió de estado
        if new_q != prev_q:
            self.total_switches += 1
            t_med = (f_k / self.params.Kh) if self.params.Kh > 0 else 0.0
            event = CommutationEvent(
                timestamp=current_time,
                previous_q=prev_q,
                new_q=new_q,
                error_v=self.e_k,
                feedback_v=f_k,
                measured_temp=t_med,
                real_temp=real_temp
            )
            self.commutations.append(event)
            # Conservar historial acotado de eventos para memoria eficiente
            if len(self.commutations) > 500:
                self.commutations.pop(0)

        self.q = new_q
        return self.q

