"""
Módulo del Motor de Simulación (AutoChefSimulator).

Coordina la ejecución continua y discreta del lazo de control:
- Integra la planta y sensor en subpasos dt_sim (continuos).
- Evalúa el microcontrolador y la ley de control cada Ts (discreto).
- Gestiona buffers circulares NumPy de alto rendimiento para graficación fluida a >= 30 FPS.
- Admite multiplicadores de velocidad (1x a 120x) y modo paso a paso.
- Proporciona escenarios predefinidos para reproducir las figuras del trabajo.
"""

from __future__ import annotations
import math
import csv
from typing import Dict, Any, List, Optional, Tuple
import numpy as np
from .params import SimulationParams
from .plant import ThermalPlant
from .sensor import ThermocoupleSensor
from .controller import OnOffHysteresisController
from .actuator import RadiantActuator
from .safety import SafetyInterlocks, SafetyStatus
from .disturbances import DisturbanceManager, DisturbanceType
from .scan_cycle import ScanCycleOrchestrator, ScanCycleSnapshot
from .metrics import VerificationEngine, LiveMetricsSnapshot, CriterionResult
from .theory import ControlTheoryAnalysis


class AutoChefSimulator:
    """
    Motor central de simulación del sistema AutoChef Bosch NETP669SUC.
    """

    def __init__(self, params: Optional[SimulationParams] = None, max_history_points: int = 150_000):
        self.params = params if params is not None else SimulationParams()
        self.max_history = max_history_points

        # Submódulos del sistema
        self.plant = ThermalPlant(self.params)
        self.sensor = ThermocoupleSensor(self.params)
        self.controller = OnOffHysteresisController(self.params)
        self.actuator = RadiantActuator(self.params)
        self.safety = SafetyInterlocks(self.params)
        self.disturbances = DisturbanceManager(self.params)
        self.orchestrator = ScanCycleOrchestrator(
            params=self.params,
            plant=self.plant,
            sensor=self.sensor,
            controller=self.controller,
            actuator=self.actuator,
            safety=self.safety
        )
        self.metrics = VerificationEngine(self.params)
        self.theory = ControlTheoryAnalysis(self.params)

        # Variables de tiempo y estado
        self.t_sim: float = 0.0
        self.scan_timer: float = 0.0
        self.is_running: bool = False
        self.speed_multiplier: float = 10.0
        self._scheduled_level_change: Optional[Tuple[float, int]] = None

        # Historial de corrida de referencia (para superponer comparación A/B)
        self.reference_run_data: Optional[Dict[str, np.ndarray]] = None

        # Buffers circulares de datos
        self._init_history_buffers()
        self.reset()

    def _init_history_buffers(self) -> None:
        """Inicializa los arreglos de memoria preasignada para máximo rendimiento."""
        self.buf_size = self.max_history
        self.buf_idx = 0
        self.buf_count = 0

        self.buf_t = np.zeros(self.buf_size, dtype=np.float64)
        self.buf_theta_o = np.zeros(self.buf_size, dtype=np.float64)
        self.buf_T_measured = np.zeros(self.buf_size, dtype=np.float64)
        self.buf_T_ref = np.zeros(self.buf_size, dtype=np.float64)
        self.buf_theta_i = np.zeros(self.buf_size, dtype=np.float64)
        self.buf_f_cont = np.zeros(self.buf_size, dtype=np.float64)
        self.buf_f_samp = np.zeros(self.buf_size, dtype=np.float64)
        self.buf_e = np.zeros(self.buf_size, dtype=np.float64)
        self.buf_q = np.zeros(self.buf_size, dtype=np.int8)
        self.buf_P = np.zeros(self.buf_size, dtype=np.float64)
        self.buf_Per = np.zeros(self.buf_size, dtype=np.float64)
        self.buf_P_net = np.zeros(self.buf_size, dtype=np.float64)
        self.buf_V_red = np.zeros(self.buf_size, dtype=np.float64)

    def reset(self, initial_temp: float = 25.0) -> None:
        """Reinicia la simulación completa al estado inicial."""
        self.t_sim = 0.0
        self.scan_timer = 0.0
        self.buf_idx = 0
        self.buf_count = 0
        self._scheduled_level_change = None

        self.plant.reset(initial_temp)
        self.sensor.reset(initial_temp)
        self.controller.reset()
        self.actuator.reset()
        self.safety.reset()
        self.disturbances.reset()
        self.metrics.reset()

        # Establecer referencia de nivel actual
        self.controller.set_level(self.controller.current_level)
        self.controller.set_zone_enabled(True)

        # Ejecutar primer ciclo SCAN en t = 0+
        self._step_scan_cycle(dt_substep=0.0)

    def set_speed(self, multiplier: float) -> None:
        """Modifica el factor de velocidad de simulación (ej. 1, 5, 10, 30, 60, 120)."""
        self.speed_multiplier = max(0.1, multiplier)

    def set_frying_level(self, level: int) -> None:
        """Cambia el nivel de fritura del panel táctil (1 a 5)."""
        self.controller.set_level(level)

    def toggle_zone_power(self, enabled: bool) -> None:
        """Enciende o apaga la zona AutoChef (Nivel 0: apagado)."""
        self.controller.set_zone_enabled(enabled)

    def _append_sample(
        self,
        t: float,
        theta_o: float,
        T_med: float,
        T_ref: float,
        theta_i: float,
        f_cont: float,
        f_samp: float,
        e: float,
        q: int,
        P: float,
        Per: float,
        P_net: float,
        V_red: float
    ) -> None:
        """Agrega una muestra temporal al buffer circular de forma O(1)."""
        idx = self.buf_idx
        self.buf_t[idx] = t
        self.buf_theta_o[idx] = theta_o
        self.buf_T_measured[idx] = T_med
        self.buf_T_ref[idx] = T_ref
        self.buf_theta_i[idx] = theta_i
        self.buf_f_cont[idx] = f_cont
        self.buf_f_samp[idx] = f_samp
        self.buf_e[idx] = e
        self.buf_q[idx] = q
        self.buf_P[idx] = P
        self.buf_Per[idx] = Per
        self.buf_P_net[idx] = P_net
        self.buf_V_red[idx] = V_red

        self.buf_idx = (idx + 1) % self.buf_size
        if self.buf_count < self.buf_size:
            self.buf_count += 1

    def _step_scan_cycle(self, dt_substep: float) -> ScanCycleSnapshot:
        """Ejecuta las etapas de control discreto del ciclo SCAN."""
        prev_q = self.actuator.q_effective
        snapshot = self.orchestrator.execute_discrete_scan(
            current_time=self.t_sim,
            dt_substep=dt_substep
        )
        if self.actuator.q_effective != prev_q:
            self.metrics.register_commutation(self.t_sim)
        return snapshot

    def step_single_substep(self, dt: float) -> None:
        """
        Ejecuta exactamente un paso continuo dt de integración.
        Evalúa el controlador si venció el temporizador de SCAN Ts.
        """
        # Evento programado de cambio de nivel (si aplica)
        if self._scheduled_level_change is not None:
            t_target, new_lvl = self._scheduled_level_change
            if self.t_sim >= t_target:
                self.controller.set_level(new_lvl)
                self._scheduled_level_change = None

        # Comprobar si corresponde ejecutar ciclo SCAN del microcontrolador
        if self.scan_timer <= 0.0:
            self.scan_timer += self.params.Ts
            self._step_scan_cycle(dt_substep=dt)

        # 1. Obtener perturbación instantánea
        Per = self.disturbances.compute_current_disturbance(self.t_sim)

        # 2. Etapa 6: Evolución continua de la planta y transductor
        theta_o = self.orchestrator.stage_6_evolve_plant(dt=dt, Per=Per)

        # 3. Actualizar actuador y acumular energía
        p_delivered = self.actuator.update(self.orchestrator.q_safe, dt=dt)

        # 4. Señales actuales
        f_cont = self.sensor.continuous_voltage
        f_samp = self.sensor.sampled_voltage
        T_med = self.sensor.measured_temperature
        theta_i = self.controller.theta_i
        level = self.controller.current_level
        T_ref = self.params.get_reference_temp(level) if self.controller.zone_enabled else 0.0
        e_instant = theta_i - f_cont
        q_eff = self.actuator.q_effective
        P_net = p_delivered - Per

        # 5. Registrar en métricas analíticas
        self.metrics.process_substep(
            t=self.t_sim,
            theta_o=theta_o,
            T_med=T_med,
            f=f_cont,
            e=e_instant,
            q=q_eff,
            P=p_delivered,
            Per=Per,
            zone_enabled=self.controller.zone_enabled,
            current_level=level
        )

        # 6. Almacenar en buffer
        self._append_sample(
            t=self.t_sim,
            theta_o=theta_o,
            T_med=T_med,
            T_ref=T_ref,
            theta_i=theta_i,
            f_cont=f_cont,
            f_samp=f_samp,
            e=e_instant,
            q=q_eff,
            P=p_delivered,
            Per=Per,
            P_net=P_net,
            V_red=self.params.V_red
        )

        # Avanzar relojes
        self.t_sim += dt
        self.scan_timer -= dt

    def step_scan_step_manual(self) -> None:
        """Modo paso a paso: avanza exactamente un período de scan Ts."""
        dt = self.params.dt_sim
        steps = max(1, int(round(self.params.Ts / dt)))
        for _ in range(steps):
            self.step_single_substep(dt)

    def advance_time(self, elapsed_real_seconds: float) -> None:
        """
        Avanza la simulación el bloque de tiempo correspondiente al lapso real transcurrido
        multiplicado por la velocidad elegida.
        """
        if not self.is_running:
            return

        dt = self.params.dt_sim
        sim_duration = elapsed_real_seconds * self.speed_multiplier
        num_steps = int(round(sim_duration / dt))
        # Limitar cantidad de pasos por llamada para evitar colapsar la interfaz
        max_steps_per_frame = 3000
        num_steps = min(num_steps, max_steps_per_frame)

        for _ in range(num_steps):
            self.step_single_substep(dt)

    def get_history_arrays(self, window_seconds: Optional[float] = None) -> Dict[str, np.ndarray]:
        """
        Retorna vistas NumPy contiguas ordenadas cronológicamente para graficación rápida.
        Si se especifica window_seconds, recorta a los últimos N segundos.
        """
        if self.buf_count == 0:
            empty = np.array([], dtype=np.float64)
            return {
                "t": empty, "theta_o": empty, "T_measured": empty,
                "T_ref": empty, "theta_i": empty, "f_cont": empty,
                "f_samp": empty, "e": empty, "q": np.array([], dtype=np.int8),
                "P": empty, "Per": empty, "P_net": empty, "V_red": empty
            }

        if self.buf_count < self.buf_size:
            # El buffer aún no dio la vuelta
            slice_obj = slice(0, self.buf_count)
            t = self.buf_t[slice_obj]
            theta_o = self.buf_theta_o[slice_obj]
            T_med = self.buf_T_measured[slice_obj]
            T_ref = self.buf_T_ref[slice_obj]
            theta_i = self.buf_theta_i[slice_obj]
            f_cont = self.buf_f_cont[slice_obj]
            f_samp = self.buf_f_samp[slice_obj]
            e = self.buf_e[slice_obj]
            q = self.buf_q[slice_obj]
            P = self.buf_P[slice_obj]
            Per = self.buf_Per[slice_obj]
            P_net = self.buf_P_net[slice_obj]
            V_red = self.buf_V_red[slice_obj]
        else:
            # Buffer circular completo: reordenar partes
            idx = self.buf_idx
            t = np.concatenate((self.buf_t[idx:], self.buf_t[:idx]))
            theta_o = np.concatenate((self.buf_theta_o[idx:], self.buf_theta_o[:idx]))
            T_med = np.concatenate((self.buf_T_measured[idx:], self.buf_T_measured[:idx]))
            T_ref = np.concatenate((self.buf_T_ref[idx:], self.buf_T_ref[:idx]))
            theta_i = np.concatenate((self.buf_theta_i[idx:], self.buf_theta_i[:idx]))
            f_cont = np.concatenate((self.buf_f_cont[idx:], self.buf_f_cont[:idx]))
            f_samp = np.concatenate((self.buf_f_samp[idx:], self.buf_f_samp[:idx]))
            e = np.concatenate((self.buf_e[idx:], self.buf_e[:idx]))
            q = np.concatenate((self.buf_q[idx:], self.buf_q[:idx]))
            P = np.concatenate((self.buf_P[idx:], self.buf_P[:idx]))
            Per = np.concatenate((self.buf_Per[idx:], self.buf_Per[:idx]))
            P_net = np.concatenate((self.buf_P_net[idx:], self.buf_P_net[:idx]))
            V_red = np.concatenate((self.buf_V_red[idx:], self.buf_V_red[:idx]))

        if window_seconds is not None and window_seconds > 0 and len(t) > 0:
            t_min = t[-1] - window_seconds
            mask = t >= t_min
            return {
                "t": t[mask], "theta_o": theta_o[mask], "T_measured": T_med[mask],
                "T_ref": T_ref[mask], "theta_i": theta_i[mask], "f_cont": f_cont[mask],
                "f_samp": f_samp[mask], "e": e[mask], "q": q[mask],
                "P": P[mask], "Per": Per[mask], "P_net": P_net[mask], "V_red": V_red[mask]
            }

        return {
            "t": t, "theta_o": theta_o, "T_measured": T_med,
            "T_ref": T_ref, "theta_i": theta_i, "f_cont": f_cont,
            "f_samp": f_samp, "e": e, "q": q,
            "P": P, "Per": Per, "P_net": P_net, "V_red": V_red
        }

    def save_current_as_reference(self) -> None:
        """Guarda la corrida actual como traza de referencia para comparación."""
        data = self.get_history_arrays()
        self.reference_run_data = {k: np.copy(v) for k, v in data.items()}

    def clear_reference(self) -> None:
        """Elimina la traza de referencia guardada."""
        self.reference_run_data = None

    def export_to_csv(self, file_path: str) -> None:
        """Exporta el historial completo de simulación a un archivo CSV."""
        data = self.get_history_arrays()
        n = len(data["t"])
        with open(file_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([
                "t [s]", "theta_o [°C]", "T_med [°C]", "T_ref [°C]",
                "theta_i [V]", "f_cont [V]", "f_samp [V]", "e [V]",
                "q [-]", "P [W]", "Per [W]", "P_net [W]", "V_red [V]"
            ])
            for i in range(n):
                writer.writerow([
                    f"{data['t'][i]:.2f}",
                    f"{data['theta_o'][i]:.3f}",
                    f"{data['T_measured'][i]:.3f}",
                    f"{data['T_ref'][i]:.1f}",
                    f"{data['theta_i'][i]:.4f}",
                    f"{data['f_cont'][i]:.4f}",
                    f"{data['f_samp'][i]:.4f}",
                    f"{data['e'][i]:.4f}",
                    f"{data['q'][i]}",
                    f"{data['P'][i]:.1f}",
                    f"{data['Per'][i]:.1f}",
                    f"{data['P_net'][i]:.1f}",
                    f"{data['V_red'][i]:.1f}",
                ])

    def load_preset_scenario(self, scenario_id: str) -> str:
        """
        Carga un escenario didáctico predefinido del trabajo.
        Retorna la descripción del escenario en español.
        """
        self.reset()
        desc = ""

        if scenario_id == "a":
            desc = "Escenario (a): Arranque (≤ 300 s) y régimen permanente nominal (Nivel 5: 180 °C, banda 175–185 °C)."
            self.controller.set_level(5)

        elif scenario_id == "b":
            desc = (
                "Escenario (b): Corrida completa Sec. 3.9 — Arranque ≤ 300 s, régimen 175–185 °C, "
                "impulso alimento congelado 3678 W / 15 s en t = 750 s (q=1 trabado hasta 185 °C) "
                "y cambio a Nivel 3 (140 °C) en t = 1200 s."
            )
            self.controller.set_level(5)
            self.disturbances.set_timed_pulse(
                magnitude_w=self.params.food_impulse_power_w,
                start_time=750.0,
                duration=self.params.food_impulse_duration_s,
            )
            self._scheduled_level_change = (1200.0, 3)

        elif scenario_id == "c":
            desc = (
                "Escenario (c): Perturbación 2 — Corriente de aire / campana extractora "
                "(Escalón Per = 400 W). Aumenta velocidad de enfriamiento en OFF y ciclo de trabajo en ON."
            )
            self.controller.set_level(5)
            self.disturbances.set_air_current_step(True)

        elif scenario_id == "d":
            desc = (
                "Escenario (d): Perturbación 3 — Caída de tensión de red -10% (220 V → 198 V). "
                "Potencia en ON atenuada a P_real = 1782 W (sin restar en OFF); alarga recuperación."
            )
            self.controller.set_level(5)
            self.disturbances.set_voltage_sag_10pct(True)

        elif scenario_id == "e":
            desc = (
                "Escenario (e): Cambio de nivel hacia abajo (180 °C → 140 °C automático en t = 650 s). "
                "Demuestra enfriamiento natural pasivo con q = 0."
            )
            self.controller.set_level(5)
            self._scheduled_level_change = (650.0, 3)

        elif scenario_id == "f":
            desc = "Escenario (f): Perturbación excesiva que satura el lazo (Per = 1700 W > P_sostenible ~1540 W). El actuador queda en q=1 sostenido pero no recupera la temperatura."
            self.controller.set_level(5)
            self.disturbances.set_constant_load(1700.0)

        elif scenario_id == "g":
            desc = "Escenario (g): Aceite o líquido agregado (Inercia térmica τ × 2). Mayor lentitud en calentamiento y enfriamiento."
            self.controller.set_level(5)
            self.params.mass_multiplier = 2.0

        elif scenario_id == "h":
            desc = "Escenario (h): Sensor con ruido gaussiano (σ = 1.5 °C) y offset de calibración (+3.0 °C)."
            self.controller.set_level(5)
            self.params.sensor_noise_std = 1.5
            self.params.sensor_offset = 3.0

        elif scenario_id == "i":
            desc = "Escenario (i): Relé mecánico pegado en ON. El calefactor no responde al controlador y alcanza el límite de sobretemperatura (250 °C)."
            self.controller.set_level(5)
            self.actuator.relay_stuck_on = True

        elif scenario_id == "j":
            desc = "Escenario (j): Falla de sensor (termopar abierto). Se activa la protección segura forzando q = 0 y mostrando el código E-02."
            self.controller.set_level(5)
            self.safety.sensor_broken = True
            self.sensor.broken = True

        elif scenario_id == "k":
            self.controller.set_level(5)
            _, p_food = self.disturbances.configure_food_impulse(mass_g=90.0, duration_s=15.0)
            self.disturbances.set_timed_pulse(magnitude_w=p_food, start_time=450.0, duration=15.0)
            desc = (
                f"Escenario (k): Falla por P1 excesiva — Ingreso de 90 g de alimento congelado en 15 s "
                f"({p_food:.0f} W en t = 450 s). Provoca choque/desplome térmico (E-05) y corte seguro q = 0."
            )

        elif scenario_id == "l":
            desc = (
                "Escenario (l): Falla por P2 excesiva — Corriente de aire extrema (h = 150 W/m²°C → 1200 W continuos). "
                "Impide alcanzar la banda en 300 s y dispara Timeout Térmico (E-06) con corte seguro q = 0."
            )
            self.controller.set_level(5)
            self.disturbances.set_air_current_step(True, h_conv=150.0, duration_s=0.0, current_time=0.0)

        elif scenario_id == "m":
            desc = (
                "Escenario (m): Falla por P3 excesiva — Subtensión crítica de red (150 V < 176 V, P_ON = 1023 W). "
                "Dispara protección eléctrica (E-03) forzando apagado seguro q = 0."
            )
            self.controller.set_level(5)
            self.disturbances.set_voltage_disturbance(True, v_target=150.0, duration_s=0.0, current_time=0.0)

        return desc

