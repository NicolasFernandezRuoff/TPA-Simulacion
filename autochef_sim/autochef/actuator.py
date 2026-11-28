"""
Módulo del Actuador (Relé electromecánico + Elemento radiante).

Ecuación de potencia:
    P(t) = q_eff · P_ON · (V_red / V_nom)² · k_resistencia
    P_ON = 2200 W nominales (zona de 2 anillos AutoChef).

Dependencia cuadrática con la tensión: ±10% de tensión produce +21% / -19% de potencia.
Acumulación de energía consumida E = ∫ P dt en Wh y kWh.
"""

from __future__ import annotations
import math
from .params import SimulationParams


class RadiantActuator:
    """
    Simula el relé de potencia y la resistencia calefactora radiante.
    """

    def __init__(self, params: SimulationParams):
        self.params = params
        self.q_input: int = 0             # Orden lógica recibida del controlador
        self.q_effective: int = 0         # Estado físico efectivo del contacto del relé
        self.power_delivered: float = 0.0 # Potencia instantánea entregada P(t) [W]
        self.energy_joules: float = 0.0   # Energía acumulada en Joules
        self.relay_switch_count: int = 0  # Contador de maniobras mecánicas del relé

        # Fallas físicas del actuador
        self.relay_stuck_on: bool = False
        self.relay_stuck_off: bool = False
        self.power_outage: bool = False

        # Inercia visual del elemento incandescente (filtro de primer orden sobre el brillo)
        self.glow_intensity: float = 0.0  # 0.0 (apagado) a 1.0 (rojo vivo al 100%)
        self.tau_glow: float = 1.8        # [s] Constante de tiempo de incandescencia visual

    def reset(self) -> None:
        """Reinicia el actuador a condiciones iniciales."""
        self.q_input = 0
        self.q_effective = 0
        self.power_delivered = 0.0
        self.energy_joules = 0.0
        self.relay_switch_count = 0
        self.relay_stuck_on = False
        self.relay_stuck_off = False
        self.power_outage = False
        self.glow_intensity = 0.0

    def update(self, q_order: int, dt: float) -> float:
        """
        Actualiza el estado del actuador a partir de la orden de control q y el paso dt.
        Aplica fallas de relé, dependencia cuadrática con V_red y acumula energía.
        
        Retorna la potencia instantánea entregada P [W].
        """
        self.q_input = q_order

        # Determinar estado efectivo del contacto según fallas
        prev_effective = self.q_effective
        if self.relay_stuck_on:
            self.q_effective = 1
        elif self.relay_stuck_off or self.power_outage:
            self.q_effective = 0
        else:
            self.q_effective = q_order

        if self.q_effective != prev_effective:
            self.relay_switch_count += 1

        # Si hay corte de suministro eléctrico, tensión efectiva es 0
        if self.power_outage:
            v_effective = 0.0
        else:
            v_effective = self.params.V_red

        # Relación cuadrática: P = q · P_ON · (V / V_nom)² · k_salud
        voltage_factor = (v_effective / self.params.V_nom) ** 2 if self.params.V_nom > 0 else 0.0
        health_factor = max(0.5, min(1.0, self.params.resistance_health))

        self.power_delivered = self.q_effective * self.params.P_ON * voltage_factor * health_factor

        # Integración de energía consumida: E = ∫ P dt
        self.energy_joules += self.power_delivered * dt

        # Evolución visual del brillo incandescente (lag de primer orden)
        target_glow = 1.0 if (self.q_effective == 1 and self.power_delivered > 0) else 0.0
        alpha = 1.0 - math.exp(-dt / self.tau_glow) if self.tau_glow > 0 else 1.0
        self.glow_intensity += alpha * (target_glow - self.glow_intensity)

        return self.power_delivered

    @property
    def energy_wh(self) -> float:
        """Energía acumulada en Vatios-hora [Wh]."""
        return self.energy_joules / 3600.0

    @property
    def energy_kwh(self) -> float:
        """Energía acumulada en Kilovatios-hora [kWh]."""
        return self.energy_joules / 3_600_000.0

    @property
    def max_available_power(self) -> float:
        """Potencia máxima disponible en estado ON (q = 1) bajo la tensión y salud actuales [W]."""
        if self.power_outage or self.relay_stuck_off or self.params.V_nom <= 0:
            return 0.0
        voltage_factor = (self.params.V_red / self.params.V_nom) ** 2
        health_factor = max(0.5, min(1.0, self.params.resistance_health))
        return self.params.P_ON * voltage_factor * health_factor

    @property
    def power_variation_percent(self) -> float:
        """Porcentaje de desviación de potencia por fluctuación de red vs nominal."""
        if self.params.V_nom <= 0:
            return 0.0
        nominal_p = self.params.P_ON
        actual_max_p = self.params.P_ON * ((self.params.V_red / self.params.V_nom) ** 2)
        return ((actual_max_p - nominal_p) / nominal_p) * 100.0

