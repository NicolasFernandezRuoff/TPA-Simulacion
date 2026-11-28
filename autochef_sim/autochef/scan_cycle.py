"""
Módulo del Ciclo SCAN (Arquitectura temporal de ejecución).

El microcontrolador de la vitrocerámica ejecuta periódicamente un ciclo SCAN,
análogo a un Controlador Lógico Programable (PLC).
Consta de 6 etapas explícitas:

Etapa 1: Lectura de entradas (nivel táctil, muestreo A/D de señal de transductor f[k]).
Etapa 2: Cálculo del error de actuación (e[k] = θi - f[k] en voltios).
Etapa 3: Ley de control (ON/OFF con memoria de histéresis).
Etapa 4: Enclavamientos y seguridad (detección de sartén, sensor roto, sobretemperatura).
Etapa 5: Escritura de salidas (orden al relé de potencia, actualización de panel).
Etapa 6: Evolución física de la planta (P - Per actúa continuamente sobre vidrio y sartén).
"""

from __future__ import annotations
from dataclasses import dataclass
from typing import Callable, Optional
from .params import SimulationParams
from .plant import ThermalPlant
from .sensor import ThermocoupleSensor
from .controller import OnOffHysteresisController
from .actuator import RadiantActuator
from .safety import SafetyInterlocks, SafetyStatus


@dataclass
class ScanCycleSnapshot:
    """Fotografía instantánea de todas las señales del lazo al cierre de un ciclo SCAN."""
    t: float               # [s] Tiempo de simulación
    level: int             # [1..5] Nivel seleccionado
    theta_i: float         # [V] Referencia en voltios
    T_ref: float           # [°C] Referencia en temperatura
    theta_o: float         # [°C] Temperatura real de la sartén
    f_continuous: float    # [V] Señal analógica continua de realimentación
    f_sampled: float       # [V] Señal discreta muestreada por el conversor A/D f[k]
    T_measured: float      # [°C] Temperatura reconstruida f/Kh
    e_k: float             # [V] Error de actuación en voltios
    q_logic: int           # {0, 1} Orden generada por la ley de control
    q_safe: int            # {0, 1} Orden tras filtros de seguridad
    q_effective: int       # {0, 1} Estado físico del relé
    P_delivered: float     # [W] Potencia instantánea entregada
    Per: float             # [W] Perturbación térmica
    P_net: float           # [W] Potencia neta sobre la planta
    safety_status: SafetyStatus


class ScanCycleOrchestrator:
    """
    Orquestador que implementa y coordina las 6 etapas del ciclo SCAN.
    """

    def __init__(
        self,
        params: SimulationParams,
        plant: ThermalPlant,
        sensor: ThermocoupleSensor,
        controller: OnOffHysteresisController,
        actuator: RadiantActuator,
        safety: SafetyInterlocks
    ):
        self.params = params
        self.plant = plant
        self.sensor = sensor
        self.controller = controller
        self.actuator = actuator
        self.safety = safety

        # Variables intermedias del ciclo SCAN
        self.f_k: float = 0.0
        self.theta_i: float = 0.0
        self.e_k: float = 0.0
        self.q_logic: int = 0
        self.q_safe: int = 0
        self.safety_status = SafetyStatus()

    # --- ETAPA 1: LECTURA DE ENTRADAS ---
    def stage_1_read_inputs(self) -> float:
        """
        Lee el nivel del panel táctil y la señal analógica del transductor.
        El conversor A/D muestrea f[k] = Kh · θo(k·Ts) (con cuantificación opcional).
        """
        self.theta_i = self.controller.theta_i
        self.f_k = self.sensor.sample_ad_converter()
        return self.f_k

    # --- ETAPA 2: CÁLCULO DEL ERROR ---
    def stage_2_compute_error(self) -> float:
        """
        Amplificador de error / Punto suma:
        Calcula e[k] = θi - f[k] en voltios.
        """
        self.e_k = self.theta_i - self.f_k
        return self.e_k

    # --- ETAPA 3: LEY DE CONTROL ---
    def stage_3_control_law(self, current_time: float) -> int:
        """
        Ejecuta el algoritmo no lineal ON/OFF con histéresis.
        Evalúa el error e[k] frente a los umbrales ±e_band.
        """
        self.q_logic = self.controller.compute_control_order(
            f_k=self.f_k,
            current_time=current_time,
            real_temp=self.plant.temperature
        )
        return self.q_logic

    # --- ETAPA 4: ENCLAVAMIENTOS Y SEGURIDAD ---
    def stage_4_safety_interlocks(self, current_time: float = 0.0, dt_scan: float = 0.0) -> tuple[int, SafetyStatus]:
        """
        Revisa las protecciones de firmware antes de enviar potencia.
        Si alguna protección dispara, fuerza q = 0 inmediatamente.
        """
        self.q_safe, self.safety_status = self.safety.evaluate_safety(
            q_candidate=self.q_logic,
            real_temp=self.plant.temperature,
            feedback_v=self.f_k,
            zone_enabled=self.controller.zone_enabled,
            is_heating_order=(self.q_logic == 1),
            current_time=current_time,
            dt_scan=dt_scan,
            dtheta_dt=self.plant.dtheta_o_dt,
            target_level=self.controller.current_level,
            V_red=self.params.V_red,
        )
        return self.q_safe, self.safety_status

    # --- ETAPA 5: ESCRITURA DE SALIDAS ---
    def stage_5_write_outputs(self, dt: float) -> float:
        """
        Envía la orden q_safe al actuador (relé físico) y actualiza P.
        """
        p_delivered = self.actuator.update(self.q_safe, dt=dt)
        return p_delivered

    # --- ETAPA 6: EVOLUCIÓN FÍSICA DE LA PLANTA ---
    def stage_6_evolve_plant(self, dt: float, Per: float) -> float:
        """
        Avanza la planta continua y el sensor continuo bajo la acción
        de P_net = P - Per.
        """
        p_delivered = self.actuator.power_delivered
        theta_o = self.plant.step(dt=dt, P=p_delivered, Per=Per)
        self.sensor.step_continuous(dt=dt, theta_o=theta_o)
        return theta_o

    def execute_discrete_scan(self, current_time: float, dt_substep: float) -> ScanCycleSnapshot:
        """
        Ejecuta las etapas de control discreto (1 a 5) en un instante de muestreo SCAN.
        """
        # Etapa 1
        self.stage_1_read_inputs()
        # Etapa 2
        self.stage_2_compute_error()
        # Etapa 3
        self.stage_3_control_law(current_time)
        # Etapa 4
        dt_scan = self.params.Ts if dt_substep > 0.0 else 0.0
        self.stage_4_safety_interlocks(current_time=current_time, dt_scan=dt_scan)
        # Etapa 5
        p = self.stage_5_write_outputs(dt=dt_substep)

        level = self.controller.current_level
        t_ref = self.params.get_reference_temp(level) if self.controller.zone_enabled else 0.0

        return ScanCycleSnapshot(
            t=current_time,
            level=level,
            theta_i=self.theta_i,
            T_ref=t_ref,
            theta_o=self.plant.temperature,
            f_continuous=self.sensor.continuous_voltage,
            f_sampled=self.f_k,
            T_measured=self.sensor.measured_temperature,
            e_k=self.e_k,
            q_logic=self.q_logic,
            q_safe=self.q_safe,
            q_effective=self.actuator.q_effective,
            P_delivered=p,
            Per=0.0,
            P_net=p,
            safety_status=self.safety_status
        )

