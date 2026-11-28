"""
Módulo de la Planta Térmica (vidriocerámica + sartén + aceite).

Modelo de primer orden sin integrador (sistema tipo 0):
    τ · dθo/dt = -(θo - θa) + Rth · (P(t) - Per(t))

Discretización exacta mediante retenedor de orden cero (ZOH):
    θo[n+1] = θo,∞ + (θo[n] - θo,∞) · exp(-dt / τ_eff)
"""

from __future__ import annotations
import math
from dataclasses import dataclass
from .params import SimulationParams


class ThermalPlant:
    """
    Simula la dinámica térmica de la vitrocerámica y la sartén.
    
    Características:
    - Sistema de primer orden estable con polo en s = -1/τ.
    - No integra: disipa calor hacia el ambiente con resistencia Rth (tipo 0).
    - Solo calienta de forma activa (P >= 0); para enfriarse depende de pérdidas naturales.
    - Numéricamente exacto y estable para cualquier paso dt mediante solución analítica ZOH.
    """

    def __init__(self, params: SimulationParams):
        self.params = params
        self.theta_o: float = params.theta_a
        self.dtheta_o_dt: float = 0.0
        self.last_P_net: float = 0.0

    def reset(self, initial_temp: float | None = None) -> None:
        """Reinicia la planta a la temperatura ambiente o valor indicado."""
        if initial_temp is not None:
            self.theta_o = initial_temp
        else:
            self.theta_o = self.params.theta_a
        self.dtheta_o_dt = 0.0
        self.last_P_net = 0.0

    def step(self, dt: float, P: float, Per: float) -> float:
        """
        Avanza la simulación continua un paso dt [s] aplicando potencia eléctrica P [W]
        y perturbación térmica Per [W].
        
        Retorna la nueva temperatura real de la sartén θo [°C].
        """
        P_net = P - Per
        self.last_P_net = P_net

        # Parámetros efectivos considerando perturbaciones internas de planta:
        # 1. Pérdidas por convección forzada (aire/campana): aumentan pérdidas hacia ambiente
        k_aire = max(0.0, self.params.air_convection_k)
        
        # 2. Resistencia de contacto sartén-vidrio
        k_contacto = max(0.1, self.params.contact_resistance_k)
        Rth_eff = (self.params.Rth * k_contacto) / (1.0 + k_aire)

        # 3. Masa adicional (aceite, alimento): multiplica la inercia térmica
        k_masa = max(0.1, self.params.mass_multiplier)
        tau_eff = (self.params.tau * k_masa) / (1.0 + k_aire)

        # Temperatura asintótica de equilibrio para la potencia neta actual
        theta_inf = self.params.theta_a + Rth_eff * P_net

        # Solución analítica exacta ZOH
        decay = math.exp(-dt / tau_eff)
        theta_next = theta_inf + (self.theta_o - theta_inf) * decay

        # Estimación de la derivada instantánea dθo/dt [°C/s]
        if dt > 0:
            self.dtheta_o_dt = (theta_next - self.theta_o) / dt
        else:
            self.dtheta_o_dt = 0.0

        self.theta_o = theta_next
        return self.theta_o

    @property
    def temperature(self) -> float:
        """Temperatura actual de la sartén θo en °C."""
        return self.theta_o

