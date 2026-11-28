"""
Módulo de Teoría de Control y Análisis Teórico (Versión Final v2).

Proporciona el cálculo analítico y la justificación teórica de todos los conceptos
académicos exigidos por el Trabajo Final Integrador:
- Estructura y tipo de lazo (cerrado, realimentación negativa, camino de retorno no unitario).
- Valores de referencia, nominales y típicos.
- Función de transferencia de lazo abierto L(s) y ganancia equivalente Kc.
- Determinación rigurosa del Tipo de Sistema (Tipo 0, sin polos en el origen).
- Constantes de error Kp, Kv, Ka y error en estado estable ess para escalón, rampa y parábola.
- Polos, raíces y estabilidad (ciclo límite entre 175 y 185 °C).
- Ciclo de trabajo teórico d y balance energético frente a las 3 perturbaciones (Sec. 3.7):
  1) Impulso alimento congelado (3678 W / 15 s -> 55.158 J para 18.1 g)
  2) Escalón corriente de aire / campana (400 W)
  3) Caída de tensión de red -10% (220 -> 198 V => P_real = 1782 W)
- Tabla de señales continuas vs discretas y distinción Error vs Perturbación vs Falla.
"""

from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, Any, List
from .params import SimulationParams


@dataclass
class TheoryCalculations:
    """Valores analíticos calculados en base a los parámetros vigentes."""
    # Ganancia equivalente del relé
    Kc: float
    # Constante de error de posición
    Kp: float
    # Error en régimen teórico para escalón
    ess_step_v: float
    ess_step_deg: float
    # Polos del sistema de lazo abierto
    pole_plant: float
    pole_sensor: float
    # Potencia requerida y ciclo de trabajo teórico nominal
    Preq_nominal_w: float
    duty_cycle_nominal: float
    P_avg_nominal_w: float
    # Perturbación 2: Escalón de aire / campana (400 W)
    Preq_air_400w: float
    duty_cycle_air_400w: float
    # Perturbación 3: Caída de tensión -10% (220 -> 198 V => 1782 W)
    P_sag_10pct_w: float
    duty_cycle_sag_10pct: float
    # Perturbación 1: Impulso alimento congelado (3678 W / 15 s)
    food_impulse_power_w: float
    food_impulse_energy_j: float
    # Margen máximo sostenible
    P_max_sustainable_dist: float


class ControlTheoryAnalysis:
    """
    Motor de análisis de Teoría de Control para el sistema AutoChef.
    """

    def __init__(self, params: SimulationParams):
        self.params = params

    def compute_all(self, level: int = 5, Per: float = 0.0) -> TheoryCalculations:
        """Calcula todos los indicadores analíticos con los parámetros vigentes."""
        t_ref = self.params.get_reference_temp(level)
        theta_i = self.params.get_reference_voltage(level)

        # Ganancia equivalente Kc = P_ON / (2 * e_band)
        e_band = self.params.hysteresis_half_width_v
        Kc = self.params.P_ON / (2.0 * e_band) if e_band > 0 else 44000.0

        # Kp = lim(s->0) L(s) = Kc * Rth * Kh
        Kp = Kc * self.params.Rth * self.params.Kh

        # Error en estado estable teórico linealizado para entrada escalón: ess = θi / (1 + Kp)
        ess_step_v = theta_i / (1.0 + Kp) if (1.0 + Kp) > 0 else 0.0
        ess_step_deg = ess_step_v / self.params.Kh if self.params.Kh > 0 else 0.0

        # Polos: s_planta = -1/τ, s_sensor = -1/τs
        pole_plant = -1.0 / self.params.tau if self.params.tau > 0 else 0.0
        pole_sensor = -1.0 / self.params.tau_s if self.params.tau_s > 0 else 0.0

        # Potencia requerida nominal (Per = 0)
        Preq_nominal = (t_ref - self.params.theta_a) / self.params.Rth
        p_max_eff = self.params.P_ON * ((self.params.V_red / self.params.V_nom) ** 2)
        d_nominal = Preq_nominal / p_max_eff if p_max_eff > 0 else 0.0
        p_avg_nominal = d_nominal * p_max_eff

        # Perturbación 2: Escalón de aire / campana (400 W)
        air_w = self.params.air_step_power_w
        Preq_air = Preq_nominal + air_w
        d_air = Preq_air / p_max_eff if p_max_eff > 0 else 0.0

        # Perturbación 3: Caída de tensión -10 % -> P_real = P_ON * (0.9)^2 = 1782 W
        p_sag = self.params.P_ON * (self.params.voltage_sag_factor ** 2)
        d_sag = Preq_nominal / p_sag if p_sag > 0 else 0.0

        # Perturbación 1: Impulso alimento congelado (18.1 g en 15 s = 55.158 J ≈ 3678 W)
        food_j, food_w = self.params.compute_food_impulse(
            self.params.food_mass_g,
            self.params.food_impulse_duration_s
        )

        # Máxima perturbación continua sostenible a t_ref
        Per_max = p_max_eff - Preq_nominal

        return TheoryCalculations(
            Kc=Kc,
            Kp=Kp,
            ess_step_v=ess_step_v,
            ess_step_deg=ess_step_deg,
            pole_plant=pole_plant,
            pole_sensor=pole_sensor,
            Preq_nominal_w=Preq_nominal,
            duty_cycle_nominal=d_nominal,
            P_avg_nominal_w=p_avg_nominal,
            Preq_air_400w=Preq_air,
            duty_cycle_air_400w=d_air,
            P_sag_10pct_w=p_sag,
            duty_cycle_sag_10pct=d_sag,
            food_impulse_power_w=food_w,
            food_impulse_energy_j=food_j,
            P_max_sustainable_dist=Per_max
        )

    def get_comparison_table(self, measured_dict: Dict[str, Any], level: int = 5) -> List[Dict[str, str]]:
        """
        Genera la tabla comparativa entre:
        1. Valor de Referencia (consigna).
        2. Valor Nominal (diseño).
        3. Valor Típico / Medido (simulación real).
        """
        t_on, t_ref, t_off = self.params.get_switching_thresholds_temp(level)
        theta_i = self.params.get_reference_voltage(level)
        calc = self.compute_all(level=level)

        return [
            {
                "variable": "Temperatura sartén θo",
                "referencia": f"θi = {theta_i:.3f} V ({t_ref:.0f} °C)",
                "nominal": f"{t_ref:.0f} °C (sin oscilación)",
                "medido": f"{measured_dict.get('theta_o', 0.0):.1f} °C (oscila en banda {t_on:.0f}–{t_off:.0f} °C)"
            },
            {
                "variable": "Tensión de lazo (f vs θi)",
                "referencia": f"θi = {theta_i:.3f} V",
                "nominal": f"f = {theta_i:.3f} V (e = 0 V)",
                "medido": f"f = {measured_dict.get('f_continuous', 0.0):.3f} V (banda ±25 mV)"
            },
            {
                "variable": "Potencia actuador P",
                "referencia": "-",
                "nominal": f"{self.params.P_ON:.0f} W (ON) / 0 W (OFF)",
                "medido": f"{measured_dict.get('P_delivered', 0.0):.0f} W (P_media = {measured_dict.get('average_power_w', 0.0):.0f} W)"
            },
            {
                "variable": "Ciclo de trabajo d",
                "referencia": "-",
                "nominal": f"d = {calc.duty_cycle_nominal:.1%} ({calc.Preq_nominal_w:.0f} W)",
                "medido": f"d_medido = {measured_dict.get('duty_cycle', 0.0):.1%}"
            },
            {
                "variable": "Error de actuación e",
                "referencia": "0.000 V (0.0 °C)",
                "nominal": "0.000 V (centro de banda)",
                "medido": f"e = {measured_dict.get('error_v', 0.0):+.4f} V ({measured_dict.get('error_deg', 0.0):+.2f} °C)"
            },
            {
                "variable": "Tensión de red V_red",
                "referencia": f"{self.params.V_nom:.0f} V CA",
                "nominal": "208–240 V CA, 60 Hz",
                "medido": f"{self.params.V_red:.0f} V CA ({((self.params.V_red/self.params.V_nom)**2 - 1)*100:+.1f}% pot.)"
            }
        ]

    def get_signal_classification_table(self) -> List[Dict[str, str]]:
        """Retorna la tabla didáctica de clasificación de señales y entradas del sistema."""
        return [
            {"senal": "n", "nombre": "Nivel de fritura (Entrada usuario)", "tipo": "Discreta (1 a 5)", "unidad": "-", "dominio": "Panel táctil usuario"},
            {"senal": "θi", "nombre": "Referencia de tensión", "tipo": "Discreta / Escalón", "unidad": "V", "dominio": "Firmware (0,900 V = 180 °C)"},
            {"senal": "θo(t)", "nombre": "Temperatura sartén (Salida)", "tipo": "Analógica continua", "unidad": "°C", "dominio": "Planta térmica G(s)"},
            {"senal": "f(t)", "nombre": "Realimentación sensor", "tipo": "Analógica continua", "unidad": "V", "dominio": "Termopar K + AD8495 H(s)"},
            {"senal": "f[k]", "nombre": "Lectura muestreada", "tipo": "Discreta en tiempo", "unidad": "V", "dominio": "Conversor A/D (Ts = 1 s)"},
            {"senal": "e[k]", "nombre": "Error de actuación (θi - f)", "tipo": "Discreta en tiempo", "unidad": "V", "dominio": "Comparador (±0,025 V)"},
            {"senal": "q[k]", "nombre": "Orden de control", "tipo": "Binaria {0, 1}", "unidad": "-", "dominio": "Relé electromecánico"},
            {"senal": "P(t)", "nombre": "Potencia entregada", "tipo": "Conmutada (0 o 2200 W)", "unidad": "W", "dominio": "Resistencia radiante (1782 W si -10% V)"},
            {"senal": "Per(t)", "nombre": "Perturbación térmica externa", "tipo": "Impulso / Escalón", "unidad": "W", "dominio": "Alimento 3678 W (15s) / Aire 400 W"},
            {"senal": "P_net(t)", "nombre": "Potencia neta en planta", "tipo": "Conmutada continua", "unidad": "W", "dominio": "Nodo suma (P - Per)"},
        ]
