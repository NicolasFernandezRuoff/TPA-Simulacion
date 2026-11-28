"""
Módulo de parámetros y supuestos del sistema de control AutoChef (Bosch NETP669SUC).

Diferencia explícitamente entre:
1. Datos documentados por el fabricante Bosch.
2. Supuestos ilustrativos del modelo (requeridos para la simulación de la planta térmica,
   sensor, período de muestreo y ancho de histéresis).
"""

from __future__ import annotations
from dataclasses import dataclass, field, asdict, fields
from enum import Enum
import json
from typing import Dict, Any, List, Optional

# Constantes termodinámicas documentadas en la Sección 3.7 del TP (Ingreso de alimento congelado)
ICE_CP_J_KG_C: float = 2100.0          # [J/(kg·°C)] Calor específico del hielo/escarcha
ICE_DELTA_T1_C: float = 18.0           # [°C] Salto térmico de calentamiento de hielo (-18 °C a 0 °C)
ICE_L_FUSION_J_KG: float = 334_000.0   # [J/kg] Calor latente de fusión del hielo a 0 °C
WATER_CP_J_KG_C: float = 4186.0        # [J/(kg·°C)] Calor específico del agua líquida
WATER_DELTA_T2_C: float = 100.0        # [°C] Salto térmico de agua líquida (0 °C a 100 °C)
WATER_L_VAP_J_KG: float = 2_257_000.0  # [J/kg] Calor latente de vaporización del agua a 100 °C (Sec. 3.7)


class ParameterCategory(str, Enum):
    """Categoría de procedencia del parámetro."""
    DATO_BOSCH = "Dato documentado por Bosch"
    SUPUESTO_MODELO = "Supuesto ilustrativo del modelo"


@dataclass
class SignalMetadata:
    """Metadatos de una señal o parámetro del lazo de control."""
    name: str
    symbol: str
    unit: str
    category: ParameterCategory
    default_value: Any
    description: str


@dataclass
class SimulationParams:
    """
    Conjunto completo de parámetros del lazo de control AutoChef.
    Todos los supuestos del modelo están claramente rotulados.
    """

    # --- DATOS DOCUMENTADOS POR BOSCH ---
    # Tensión nominal de red analizada (220 V en Sec. 3.7; ficha Bosch 208–240 V CA, 60 Hz)
    V_nom: float = 220.0  # [V] - DATO_BOSCH
    # Potencia nominal de la zona AutoChef (anillos de 6" y 8" encendidos; anillo exterior de 11" apagado)
    P_ON: float = 2200.0  # [W] - DATO_BOSCH
    # Diámetros de los 3 anillos concéntricos de la zona central
    ring_diameters_inches: tuple = (6.0, 8.0, 11.0)  # [pulgadas] - DATO_BOSCH
    # Potencias nominales acumuladas de los 3 anillos
    ring_powers_w: tuple = (1050.0, 2200.0, 3080.0)  # [W] - DATO_BOSCH
    # Anillos activos en modo AutoChef (anillos 1 y 2 activos = 2200 W, anillo 3 inactivo)
    autochef_active_rings: tuple = (True, True, False)  # DATO_BOSCH

    # --- SUPUESTOS DEL MODELO ---
    # Planta térmica de primer orden: vidriocerámica + sartén + aceite
    # Calibrada para cumplir arranque 25 °C -> 175 °C en <= 300 s (~257 s nominal)
    theta_a: float = 25.0       # [°C] Temperatura ambiente - SUPUESTO_MODELO
    Rth: float = 0.235          # [°C/W] Resistencia térmica hacia el ambiente - SUPUESTO_MODELO
    tau: float = 750.0          # [s] Constante de tiempo térmica (12.5 min; Cth ≈ 3191 J/°C) - SUPUESTO_MODELO
    air_convection_k: float = 0.0 # Factor adicional de convección forzada (opcional) - SUPUESTO_MODELO
    mass_multiplier: float = 1.0  # Multiplicador de inercia térmica por masa adicional (aceite/alimento) - SUPUESTO_MODELO
    contact_resistance_k: float = 1.0 # Multiplicador de resistencia de contacto vidrio-sartén - SUPUESTO_MODELO

    # Transductor / Sensor (Termopar K + circuito acondicionador AD8495)
    Kh: float = 0.005           # [V/°C] Ganancia del transductor (5 mV/°C) - SUPUESTO_MODELO
    tau_s: float = 8.0          # [s] Constante de tiempo del retardo térmico del sensor - SUPUESTO_MODELO
    sensor_offset: float = 0.0  # [°C] Error sistemático/deriva del sensor - SUPUESTO_MODELO
    sensor_noise_std: float = 0.0 # [°C] Desvío estándar de ruido gaussiano en la lectura - SUPUESTO_MODELO
    adc_bits: int = 12          # Resolución del conversor A/D - SUPUESTO_MODELO
    adc_vref: float = 3.3       # [V] Tensión de referencia del A/D - SUPUESTO_MODELO
    enable_quantization: bool = False # Si se aplica cuantificación discreta del conversor A/D - SUPUESTO_MODELO

    # Controlador ON/OFF con histéresis
    # Banda de histéresis por defecto: Delta = 10 °C (+-5 °C alrededor de la consigna: 175 a 185 °C)
    hysteresis_half_width_deg: float = 5.0  # [°C] Semiancho de la banda de histéresis - SUPUESTO_MODELO
    Ts: float = 1.0             # [s] Período de muestreo del ciclo SCAN del microcontrolador - SUPUESTO_MODELO
    dt_sim: float = 0.05        # [s] Paso de integración continua de la planta - SUPUESTO_MODELO

    # Actuador eléctrico y red
    V_red: float = 220.0        # [V] Tensión efectiva de red actual - SUPUESTO_MODELO (nominal 220 V)
    resistance_health: float = 1.0 # Factor de envejecimiento de la resistencia calefactora (0.8 a 1.0) - SUPUESTO_MODELO

    # Parámetros nominales de las 3 perturbaciones externas (Sección 3.7 del TP)
    # P1: Alimento congelado (Q = m·Cp_hielo·ΔT1 + m·Lf + m·Cp_agua·ΔT2 + m·Lv; m = 18.1 g => Q = 55.158 J)
    food_mass_g: float = 18.1              # [g] Masa de escarcha/humedad congelada a -18 °C (Sec. 3.7 del TP)
    food_impulse_power_w: float = 3678.0   # [W] Potencia equivalente nominal (55.158 J en 15 s ≈ 3678 W)
    food_impulse_duration_s: float = 15.0  # [s] Duración del impulso térmico de alimento congelado
    # P2: Corriente de aire / campana (Ley de Enfriamiento de Newton: Per_aire = h · A · (T_sup - T_aire))
    air_convection_h: float = 50.0         # [W/(m²·°C)] Coeficiente de convección forzada nominal
    pan_convection_area_m2: float = 400.0 / (50.0 * 155.0)  # [m²] Área expuesta sartén 8" + borde (~0.0516 m²)
    air_step_power_w: float = 400.0        # [W] Pérdida térmica nominal por corriente de aire / campana
    air_step_duration_s: float = 0.0       # [s] Duración del escalón de aire (0 = continuo)
    # P3: Variación de tensión de red (P_real = P_ON · (V_real / V_nom)²)
    voltage_sag_factor: float = 0.90       # [-] Caída de tensión nominal del 10% (220 -> 198 V => P = 1782 W)
    voltage_sag_target_v: float = 198.0    # [V] Tensión objetivo configurable para P3
    voltage_sag_duration_s: float = 0.0    # [s] Duración de la variación de tensión (0 = continua)

    # Seguridad y enclavamientos (Etapa 4 del Ciclo SCAN — Tabla 3.7 del TP)
    T_max_safety: float = 250.0             # [°C] Umbral de sobretemperatura para corte de seguridad (E-01)
    fault_startup_timeout_s: float = 300.0  # [s] Plazo de arranque nominal (E-06 si a los 300 s sigue muy lejos)
    fault_startup_hard_timeout_s: float = 360.0  # [s] Límite máximo de arranque con margen para P2/P3 nominales
    fault_recovery_timeout_s: float = 120.0 # [s] Tiempo máximo saturado en q=1 bajo T_on en régimen (E-06)
    fault_temp_drop_deg: float = 30.0       # [°C] Caída máxima admisible por debajo de T_on en régimen (E-05)
    fault_cooling_rate_deg_s: float = 2.5   # [°C/s] Velocidad de enfriamiento abrupto que dispara choque térmico (E-05)
    fault_v_min_ratio: float = 0.80         # [-] Subtensión crítica (< 80% de V_nom => < 176 V en red 220 V) (E-03)
    fault_v_max_ratio: float = 1.15         # [-] Sobretensión crítica (> 115% de V_nom => > 253 V en red 220 V) (E-03)

    # Mapeo de niveles de fritura (1 a 5) a temperatura de referencia en °C
    # Nivel 5 (180 °C) es el nivel de referencia estudiado en el trabajo
    level_temperatures: Dict[int, float] = field(default_factory=lambda: {
        1: 100.0,  # Muy bajo
        2: 120.0,  # Bajo
        3: 140.0,  # Medio-bajo (usado en cambio de nivel en Sec. 3.9)
        4: 160.0,  # Medio-alto
        5: 180.0,  # Alto (nivel nominal de análisis)
    })

    @property
    def hysteresis_half_width_v(self) -> float:
        """Semiancho de la banda de histéresis en voltios: e_band = Kh * Delta_T / 2."""
        return self.Kh * self.hysteresis_half_width_deg

    @property
    def Kc_equivalent(self) -> float:
        """
        Ganancia equivalente del controlador ON/OFF para análisis linealizado:
        Kc = P_ON / (2 * e_band) = 2200 W / 0.05 V = 44000 W/V.
        """
        band_v = 2.0 * self.hysteresis_half_width_v
        if band_v <= 0:
            return 44000.0
        return self.P_ON / band_v

    def get_reference_voltage(self, level: int) -> float:
        """Retorna la tensión de referencia theta_i [V] para el nivel elegido (1..5)."""
        temp = self.level_temperatures.get(level, 0.0)
        return self.Kh * temp

    def get_reference_temp(self, level: int) -> float:
        """Retorna la temperatura de consigna en °C para el nivel elegido."""
        return self.level_temperatures.get(level, 0.0)

    def get_switching_thresholds_temp(self, level: int) -> tuple[float, float, float]:
        """
        Retorna (T_encendido, T_consigna, T_apagado) en °C para el nivel indicado.
        Por defecto para nivel 5: (175 °C, 180 °C, 185 °C).
        """
        t_ref = self.get_reference_temp(level)
        t_on = t_ref - self.hysteresis_half_width_deg
        t_off = t_ref + self.hysteresis_half_width_deg
        return t_on, t_ref, t_off

    def get_switching_thresholds_v(self, level: int) -> tuple[float, float, float]:
        """
        Retorna (f_encendido, theta_i, f_apagado) en voltios para el nivel indicado.
        Por defecto para nivel 5: (0.875 V, 0.900 V, 0.925 V).
        """
        t_on, t_ref, t_off = self.get_switching_thresholds_temp(level)
        return self.Kh * t_on, self.Kh * t_ref, self.Kh * t_off

    # --- CÁLCULOS FÍSICOS DE PERTURBACIONES (SECCIÓN 3.7 DEL TP) ---
    def compute_food_impulse(self, mass_g: float, duration_s: float) -> tuple[float, float]:
        """
        Calcula la energía térmica Q [J] y la potencia de impulso Per_alimento [W]
        según el balance termodinámico de 4 etapas de la Sección 3.7 del TP:
            Q = m · Cp_hielo · ΔT1 + m · Lf + m · Cp_agua · ΔT2 + m · Lv
            Per_alimento = Q / Δt
        Para m = 18.1 g (0.0181 kg) en Δt = 15 s:
            Q1 = 0.0181 · 2100 · 18 = 684 J
            Q2 = 0.0181 · 334.000 = 6.045 J
            Q3 = 0.0181 · 4186 · 100 = 7.577 J
            Q4 = 0.0181 · 2.257.000 = 40.852 J
            Q = 684 + 6045 + 7577 + 40852 = 55.158 J
            Per_alimento = 55.158 J / 15 s ≈ 3678 W
        """
        m_kg = max(0.0, mass_g) / 1000.0
        q_hielo = m_kg * ICE_CP_J_KG_C * ICE_DELTA_T1_C       # [J] 684 J
        q_fusion = m_kg * ICE_L_FUSION_J_KG                   # [J] 6045 J
        q_agua = m_kg * WATER_CP_J_KG_C * WATER_DELTA_T2_C    # [J] 7577 J
        q_vap = m_kg * WATER_L_VAP_J_KG                       # [J] 40852 J
        energy_j = q_hielo + q_fusion + q_agua + q_vap        # [J] 55158 J
        dur = max(0.1, duration_s)
        power_w = energy_j / dur
        return energy_j, power_w

    def compute_air_step_power(
        self,
        h_conv: float,
        t_surface: float = 180.0,
        t_air: Optional[float] = None
    ) -> float:
        """
        Ley del Enfriamiento de Newton (Sec. 3.7):
            Per_aire = h · A · (T_superficie - T_aire)
        Con h = 50 W/(m²·°C), A ≈ 0.0516 m², T_sup = 180 °C y T_aire = 25 °C => 400 W.
        """
        ta = self.theta_a if t_air is None else t_air
        delta_t = max(0.0, t_surface - ta)
        return max(0.0, h_conv) * self.pan_convection_area_m2 * delta_t

    def compute_voltage_power(self, v_real: float) -> float:
        """
        Potencia real entregada por la resistencia óhmica ante variación de tensión (Sec. 3.7):
            P_real = P_ON · (V_real / V_nom)²
        Para 198 V sobre 220 V nominales => 2200 · (0.9)² = 1782 W.
        """
        if self.V_nom <= 0:
            return 0.0
        return self.P_ON * ((max(0.0, v_real) / self.V_nom) ** 2)

    @classmethod
    def get_metadata_list(cls) -> List[SignalMetadata]:
        """Retorna el inventario completo de parámetros con su origen (Bosch vs Supuesto)."""
        return [
            SignalMetadata("Tensión nominal de red", "V_nom", "V", ParameterCategory.DATO_BOSCH, 220.0,
                           "Tensión nominal analizada en Sec. 3.7 (rango Bosch especificado: 208–240 V CA)."),
            SignalMetadata("Potencia nominal AutoChef", "P_ON", "W", ParameterCategory.DATO_BOSCH, 2200.0,
                           "Potencia radiante de los dos anillos interiores activados por AutoChef."),
            SignalMetadata("Anillos de cocción", "Diámetros", "pulgadas", ParameterCategory.DATO_BOSCH, "6, 8, 11",
                           "Zona de 3 anillos. AutoChef utiliza solo 6 y 8 pulgadas (2200 W)."),
            SignalMetadata("Niveles de fritura", "n", "-", ParameterCategory.DATO_BOSCH, "1 a 5",
                           "5 niveles prefijados de fritura según documentación de Bosch."),
            SignalMetadata("Temperatura ambiente", "θa", "°C", ParameterCategory.SUPUESTO_MODELO, 25.0,
                           "Condición ambiental de referencia en cocina."),
            SignalMetadata("Resistencia térmica planta", "Rth", "°C/W", ParameterCategory.SUPUESTO_MODELO, 0.235,
                           "Resistencia térmica efectiva de la vitrocerámica + sartén hacia el ambiente."),
            SignalMetadata("Constante de tiempo planta", "τ", "s", ParameterCategory.SUPUESTO_MODELO, 750.0,
                           "Inercia térmica del conjunto vidrio + sartén + aceite (12.5 min; arranque ≤ 300 s)."),
            SignalMetadata("Sensibilidad transductor", "Kh", "V/°C", ParameterCategory.SUPUESTO_MODELO, 0.005,
                           "Ganancia del termopar K + integrado acondicionador AD8495 (5 mV/°C)."),
            SignalMetadata("Constante de tiempo sensor", "τs", "s", ParameterCategory.SUPUESTO_MODELO, 8.0,
                           "Retardo térmico entre la base de la sartén y la unión del termopar."),
            SignalMetadata("Banda de histéresis", "Δ", "°C", ParameterCategory.SUPUESTO_MODELO, 10.0,
                           "Ancho total de conmutación (±5 °C: 175–185 °C, equivalente a ±0.025 V)."),
            SignalMetadata("Período ciclo SCAN", "Ts", "s", ParameterCategory.SUPUESTO_MODELO, 1.0,
                           "Tiempo de ciclo del microcontrolador que evalúa el lazo."),
            SignalMetadata("Subpaso de integración", "dt_sim", "s", ParameterCategory.SUPUESTO_MODELO, 0.05,
                           "Paso temporal para simular la evolución analógica continua de la planta."),
            SignalMetadata("Límite sobretemperatura", "T_max", "°C", ParameterCategory.SUPUESTO_MODELO, 250.0,
                           "Enclavamiento de seguridad térmica del sistema."),
        ]

    def to_json(self) -> str:
        """Serializa los parámetros a JSON."""
        d = asdict(self)
        d["ring_diameters_inches"] = list(self.ring_diameters_inches)
        d["ring_powers_w"] = list(self.ring_powers_w)
        d["autochef_active_rings"] = list(self.autochef_active_rings)
        # Claves de nivel a string para JSON
        d["level_temperatures"] = {str(k): v for k, v in self.level_temperatures.items()}
        return json.dumps(d, indent=2)

    @classmethod
    def from_json(cls, json_str: str) -> SimulationParams:
        """Carga parámetros desde JSON."""
        d = json.loads(json_str)
        d["ring_diameters_inches"] = tuple(d.get("ring_diameters_inches", (6.0, 8.0, 11.0)))
        d["ring_powers_w"] = tuple(d.get("ring_powers_w", (1050.0, 2200.0, 3080.0)))
        d["autochef_active_rings"] = tuple(d.get("autochef_active_rings", (True, True, False)))
        if "level_temperatures" in d:
            d["level_temperatures"] = {int(k): float(v) for k, v in d["level_temperatures"].items()}
        valid_fields = {f.name for f in fields(cls)}
        filtered = {k: v for k, v in d.items() if k in valid_fields}
        return cls(**filtered)

