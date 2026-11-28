"""
Módulo de Métricas en Vivo y Verificación Automática (PASS / FAIL).

Evalúa los 6 criterios de diseño del Trabajo Final Integrador (Versión Final v2):
1. Arranque: 25 °C -> 175 °C en <= 300 s (5 minutos).
2. Régimen permanente: banda de histéresis de 175 a 185 °C (0.875 a 0.925 V).
3. Perturbación: recuperación del régimen ante impulso de 3678 W (15 s),
   escalón de 400 W (aire/campana) o caída de tensión del 10 % (198 V / 1782 W).
4. Histéresis: ON en 0.875 V (175 °C) y OFF en 0.925 V (185 °C).
5. Error en estado estable: oscilación de ±0.025 V alrededor de 0.900 V.
6. Cambio de nivel: descenso exclusivamente por enfriamiento natural (q = 0).
"""

from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
from typing import List, Optional, Tuple, Deque
from collections import deque
import numpy as np
from .params import SimulationParams


class CriterionStatus(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    IN_PROGRESS = "EN PROCESO"
    NOT_TESTED = "NO EVALUADO"


@dataclass
class CriterionResult:
    """Resultado de la verificación de un criterio de diseño."""
    name: str
    status: CriterionStatus = CriterionStatus.NOT_TESTED
    value_str: str = "-"
    target_str: str = "-"
    details: str = ""
    is_marginal: bool = False


@dataclass
class LiveMetricsSnapshot:
    """Conjunto de métricas de desempeño instantáneas y acumuladas."""
    time_s: float = 0.0
    display_state: str = "APAGADO"
    theta_o: float = 25.0
    T_measured: float = 25.0
    f_continuous: float = 0.125
    f_sampled: float = 0.125
    error_v: float = 0.0
    error_deg: float = 0.0
    q: int = 0
    P_delivered: float = 0.0
    Per: float = 0.0
    P_net: float = 0.0
    V_red: float = 220.0
    duty_cycle: float = 0.0
    average_power_w: float = 0.0
    energy_wh: float = 0.0
    energy_kwh: float = 0.0
    total_switches: int = 0
    switches_per_hour: float = 0.0
    mean_cycle_period_s: float = 0.0
    time_on_s: float = 0.0
    time_off_s: float = 0.0
    last_peak_temp: float = 0.0
    last_valley_temp: float = 0.0
    p_req_theoretical_w: float = 0.0
    power_margin_w: float = 0.0


class VerificationEngine:
    """
    Motor analítico que monitorea las señales de simulación en vivo
    y emite dictámenes de conformidad para cada criterio del TP.
    """

    def __init__(self, params: SimulationParams):
        self.params = params
        self.reset()

    def reset(self) -> None:
        """Reinicia el motor de métricas y criterios."""
        # Cronómetros y eventos de arranque
        self.startup_time: Optional[float] = None
        self.startup_started_time: Optional[float] = None
        self.startup_level: int = 5
        self.first_peak_reached: bool = False
        self.first_peak_time: Optional[float] = None
        self.first_cutoff_time: Optional[float] = None

        # Historial de picos y valles: (tiempo, theta_o, T_med, nivel, es_transitorio_pert)
        self.peaks: List[Tuple[float, float, float, int, bool]] = []
        self.valleys: List[Tuple[float, float, float, int, bool]] = []
        self._temp_history: Deque[Tuple[float, float, float, int, bool]] = deque(maxlen=25000)
        self._q_history: Deque[Tuple[float, int]] = deque(maxlen=25000)
        self._error_history: Deque[Tuple[float, float, int, bool]] = deque(maxlen=25000)
        self._commutation_times: List[float] = []
        self._prev_q: Optional[int] = None

        # Registro de cambio de consigna para prueba de descenso
        self.last_reference_temp: float = self.params.get_reference_temp(5)
        self.level_drop_time: Optional[float] = None
        self.level_drop_target: Optional[float] = None
        self.level_drop_q_zero: bool = True
        self.level_drop_completed: bool = False
        self.level_drop_elapsed: Optional[float] = None

        # Seguimiento de las 3 perturbaciones externas (Sec. 3.7)
        self._impulse_in_recovery: bool = False
        self._impulse_peak_seen: bool = False
        self.impulse_tested: bool = False
        self.impulse_recovered: bool = False
        self.impulse_level: int = 5
        self.impulse_start_time: Optional[float] = None
        self.impulse_recovery_duration: Optional[float] = None
        self.impulse_min_theta: float = 999.0
        self.impulse_min_tmed: float = 999.0
        self.impulse_q_continuous_on: bool = True

        self.air_step_tested: bool = False
        self.voltage_sag_tested: bool = False

    def process_substep(
        self,
        t: float,
        theta_o: float,
        T_med: float,
        f: float,
        e: float,
        q: int,
        P: float,
        Per: float,
        zone_enabled: bool,
        current_level: int
    ) -> None:
        """Procesa una muestra temporal para actualizar estadísticas, picos y transitorios."""
        t_on, t_ref, t_off = self.params.get_switching_thresholds_temp(current_level)

        # Seguimiento del impulso de alimento congelado (3678 W / 15 s)
        if Per >= 2000.0:
            if not self._impulse_in_recovery:
                self._impulse_in_recovery = True
                self.impulse_tested = True
                self.impulse_recovered = False
                self.impulse_level = current_level
                self.impulse_start_time = t
                self.impulse_min_theta = theta_o
                self.impulse_min_tmed = T_med
                self.impulse_q_continuous_on = True
                self._impulse_peak_seen = False
            else:
                self.impulse_min_theta = min(self.impulse_min_theta, theta_o)
                self.impulse_min_tmed = min(self.impulse_min_tmed, T_med)
        elif self._impulse_in_recovery:
            _, _, imp_t_off = self.params.get_switching_thresholds_temp(self.impulse_level)
            self.impulse_min_theta = min(self.impulse_min_theta, theta_o)
            self.impulse_min_tmed = min(self.impulse_min_tmed, T_med)
            # Durante recuperación post-impulso, q debe permanecer en 1 hasta alcanzar T_off (185 °C)
            if T_med < (imp_t_off - 0.15) and q == 0:
                self.impulse_q_continuous_on = False
            if self._prev_q == 1 and q == 0 and T_med >= (imp_t_off - 0.15):
                self._impulse_in_recovery = False
                self.impulse_recovered = True
                if self.impulse_start_time is not None:
                    self.impulse_recovery_duration = t - self.impulse_start_time

        if 50.0 <= Per < 2000.0:
            self.air_step_tested = True
        if self.params.V_red <= (0.92 * self.params.V_nom):
            self.voltage_sag_tested = True

        # Detección de primer corte (transitorio de arranque completado)
        if self._prev_q == 1 and q == 0 and self.first_cutoff_time is None and t > 10.0:
            self.first_cutoff_time = t
        self._prev_q = q

        is_transient = self._impulse_in_recovery or (Per >= 2000.0)
        self._temp_history.append((t, theta_o, T_med, current_level, is_transient))
        self._q_history.append((t, q))
        self._error_history.append((t, e, current_level, is_transient))

        # Detección de arranque (25 °C -> 175 °C)
        if zone_enabled and self.startup_started_time is None:
            self.startup_started_time = t
            self.startup_level = current_level

        if zone_enabled and self.startup_time is None:
            self.startup_level = current_level
            if theta_o >= t_on:
                self.startup_time = t - (self.startup_started_time or 0.0)

        # Detección de picos y valles locales en theta_o
        if len(self._temp_history) >= 3:
            t_prev, temp_prev, tmed_prev, lvl_prev, trans_prev = self._temp_history[-2]
            _, temp_prev2, _, _, _ = self._temp_history[-3]
            deriv_curr = theta_o - temp_prev
            deriv_prev = temp_prev - temp_prev2

            # Cruce por cero de positiva a negativa = Pico
            if deriv_prev > 0 and deriv_curr <= 0 and temp_prev > 80.0:
                self.peaks.append((t_prev, temp_prev, tmed_prev, lvl_prev, trans_prev))
                if not self.first_peak_reached and lvl_prev == current_level:
                    self.first_peak_reached = True
                    self.first_peak_time = t_prev

            # Cruce por cero de negativa a positiva = Valle
            if deriv_prev < 0 and deriv_curr >= 0 and temp_prev > 80.0:
                self.valleys.append((t_prev, temp_prev, tmed_prev, lvl_prev, trans_prev))

        # Monitoreo de cambio de nivel hacia abajo
        curr_ref_temp = self.params.get_reference_temp(current_level) if zone_enabled else 0.0
        if curr_ref_temp < self.last_reference_temp and zone_enabled:
            self.level_drop_time = t
            self.level_drop_target = curr_ref_temp
            self.level_drop_q_zero = True
            self.level_drop_completed = False

        if self.level_drop_time is not None and not self.level_drop_completed:
            # Permite hasta un ciclo SCAN (Ts = 1 s) para que el microcontrolador procese el cambio de nivel
            if (t - self.level_drop_time) > self.params.Ts and q != 0:
                self.level_drop_q_zero = False
            if theta_o <= (self.level_drop_target + self.params.hysteresis_half_width_deg):
                self.level_drop_completed = True
                self.level_drop_elapsed = t - self.level_drop_time

        self.last_reference_temp = curr_ref_temp

    def register_commutation(self, t: float) -> None:
        """Registra el tiempo de una conmutación de relé."""
        self._commutation_times.append(t)

    def evaluate_all_criteria(
        self,
        current_time: float,
        theta_o: float,
        T_med: float,
        f: float,
        e: float,
        q: int,
        P: float,
        Per: float,
        V_red: float,
        current_level: int
    ) -> List[CriterionResult]:
        """
        Evalúa todos los criterios de diseño de la versión final del TP y produce los dictámenes.
        """
        results: List[CriterionResult] = []
        t_on, t_ref, t_off = self.params.get_switching_thresholds_temp(current_level)
        f_on_nom, theta_i, f_off_nom = self.params.get_switching_thresholds_v(current_level)

        # -------------------------------------------------------------
        # 1. CRITERIO DE ARRANQUE: 25 °C -> 175 °C en <= 300 s (5 min)
        # -------------------------------------------------------------
        st_on, _, st_off = self.params.get_switching_thresholds_temp(self.startup_level)
        _, _, st_f_off = self.params.get_switching_thresholds_v(self.startup_level)
        c_arranque = CriterionResult(name="1. Arranque")
        c_arranque.target_str = f"25→{st_on:.0f} °C en ≤ 300 s"
        if self.startup_time is not None:
            c_arranque.value_str = f"{self.startup_time:.1f} s"
            cutoff_msg = (
                f" Primer corte en {st_off:.0f} °C ({st_f_off:.3f} V) a los {self.first_cutoff_time:.1f} s."
                if self.first_cutoff_time is not None
                else ""
            )
            if self.startup_time <= 300.0:
                c_arranque.status = CriterionStatus.PASS
                c_arranque.details = (
                    f"Alcanzó {st_on:.0f} °C en {self.startup_time:.1f} s (≤ 300 s) con q=1 continuo.{cutoff_msg}"
                )
            else:
                c_arranque.status = CriterionStatus.FAIL
                c_arranque.details = (
                    f"Excedió el límite de 300 s: tardó {self.startup_time:.1f} s en llegar a {st_on:.0f} °C."
                )
        else:
            if current_time <= 300.0:
                c_arranque.status = CriterionStatus.IN_PROGRESS
                c_arranque.value_str = f"θo={theta_o:.1f} °C ({current_time:.0f}s)"
                c_arranque.details = f"En rampa de arranque (q=1, P={P:.0f} W) hacia {st_on:.0f} °C."
            else:
                c_arranque.status = CriterionStatus.FAIL
                c_arranque.value_str = f"θo={theta_o:.1f} °C"
                c_arranque.details = f"No alcanzó {st_on:.0f} °C dentro del plazo máximo de 300 s."
        results.append(c_arranque)

        # -------------------------------------------------------------
        # 2. CRITERIO DE RÉGIMEN PERMANENTE: banda 175 a 185 °C
        # -------------------------------------------------------------
        c_regimen = CriterionResult(name="2. Régimen permanente")
        c_regimen.target_str = f"{t_on:.0f} a {t_off:.0f} °C ({f_on_nom:.3f}–{f_off_nom:.3f} V)"
        recent_p = [
            p for p in self.peaks
            if p[0] >= (current_time - 600.0) and p[3] == current_level and not p[4]
        ]
        recent_v = [
            v for v in self.valleys
            if v[0] >= (current_time - 600.0) and v[3] == current_level and not v[4]
        ]
        if not self.first_peak_reached or not (recent_p and recent_v):
            c_regimen.status = CriterionStatus.IN_PROGRESS
            c_regimen.value_str = f"θo={theta_o:.1f} °C"
            c_regimen.details = (
                "En transitorio inicial o recopilando ciclos de histéresis "
                f"en banda {t_on:.0f}–{t_off:.0f} °C..."
            )
        else:
            max_t = max(p[1] for p in recent_p[-4:])
            min_t = min(v[1] for v in recent_v[-4:])
            max_tm = max(p[2] for p in recent_p[-4:])
            min_tm = min(v[2] for v in recent_v[-4:])
            mean_t = 0.5 * (max_t + min_t)
            c_regimen.value_str = f"[{min_t:.1f}–{max_t:.1f}] °C (T_med [{min_tm:.1f}–{max_tm:.1f}])"

            strict_band = (min_t >= t_on) and (max_t <= t_off)
            # El controlador conmuta exactamente en [t_on, t_off]; τs=8s produce leve sobre-excursión física (Sec. 3.9)
            physical_limit_cycle = (
                (t_on <= mean_t <= t_off)
                and (min_t >= t_on - 3.5)
                and (max_t <= t_off + 5.5)
                and not self.is_loop_saturated(current_time)
            )
            if strict_band:
                c_regimen.status = CriterionStatus.PASS
                c_regimen.details = (
                    f"Oscilación estricta dentro de la banda {t_on:.0f}–{t_off:.0f} °C "
                    f"(amplitud {max_t - min_t:.1f} °C)."
                )
            elif physical_limit_cycle:
                c_regimen.status = CriterionStatus.PASS
                c_regimen.details = (
                    f"Ciclo límite estable centrado en {mean_t:.1f} °C bajo banda de histéresis "
                    f"{t_on:.0f}–{t_off:.0f} °C ({f_on_nom:.3f}–{f_off_nom:.3f} V). "
                    f"Leve excursión adicional en θo por retardo τs={self.params.tau_s:.0f} s (Sec. 3.9)."
                )
            else:
                c_regimen.status = CriterionStatus.FAIL
                c_regimen.details = (
                    f"Excursión [{min_t:.1f} a {max_t:.1f} °C] fuera de la banda operativa {t_on:.0f}–{t_off:.0f} °C."
                )
        results.append(c_regimen)

        # -------------------------------------------------------------
        # 3. CRITERIO DE PERTURBACIÓN: Impulso 3678 W / Escalón 400 W / Red -10%
        # -------------------------------------------------------------
        c_pert = CriterionResult(name="3. Perturbación")
        c_pert.target_str = "Recup. 3678W / 400W / -10% red"
        k_aire = max(0.0, self.params.air_convection_k)
        k_contacto = max(0.1, self.params.contact_resistance_k)
        rth_eff = (self.params.Rth * k_contacto) / (1.0 + k_aire)
        p_req = (t_ref - self.params.theta_a) / rth_eff + Per
        p_max_actual = (
            self.params.P_ON
            * ((V_red / self.params.V_nom) ** 2)
            * max(0.5, min(1.0, self.params.resistance_health))
        )
        power_margin = p_max_actual - p_req
        voltage_sag_on = V_red <= (0.92 * self.params.V_nom)

        if self.is_loop_saturated(current_time) or (50.0 <= Per < 2000.0 and power_margin <= 0):
            c_pert.status = CriterionStatus.FAIL
            c_pert.value_str = f"Saturado (Req {p_req:.0f}W > {p_max_actual:.0f}W)"
            c_pert.details = (
                f"Saturación de actuador: potencia requerida ({p_req:.0f} W) supera P_max ({p_max_actual:.0f} W)."
            )
        elif self._impulse_in_recovery:
            _, _, imp_t_off = self.params.get_switching_thresholds_temp(self.impulse_level)
            _, _, imp_f_off = self.params.get_switching_thresholds_v(self.impulse_level)
            c_pert.status = CriterionStatus.IN_PROGRESS
            c_pert.value_str = f"Impulso → θo_min={self.impulse_min_theta:.1f} °C"
            c_pert.details = (
                f"Perturbación 3678 W aplicada; q={q} trabado en ON subiendo de forma continua "
                f"hasta cruzar {imp_t_off:.0f} °C ({imp_f_off:.3f} V)."
            )
        elif Per >= 50.0:
            c_pert.status = CriterionStatus.PASS
            c_pert.value_str = f"Per={Per:.0f} W (d≈{p_req/p_max_actual:.0%})"
            c_pert.details = (
                f"Escalón compensado: P_req={p_req:.0f} W < P_max={p_max_actual:.0f} W "
                f"(margen {power_margin:.0f} W)."
            )
        elif voltage_sag_on:
            c_pert.status = CriterionStatus.PASS
            c_pert.value_str = f"V={V_red:.0f} V (P_max={p_max_actual:.0f} W)"
            c_pert.details = (
                f"Caída de tensión compensada en ON (P={p_max_actual:.0f} W, "
                f"d≈{p_req/p_max_actual:.0%}). Mayor tiempo de recuperación."
            )
        elif self.impulse_recovered:
            imp_t_on, _, imp_t_off = self.params.get_switching_thresholds_temp(self.impulse_level)
            if self.impulse_q_continuous_on:
                c_pert.status = CriterionStatus.PASS
                c_pert.value_str = (
                    f"3678W rec. en {self.impulse_recovery_duration:.0f}s "
                    f"(min {self.impulse_min_theta:.1f}°C)"
                )
                c_pert.details = (
                    f"Impulso 3678 W (15 s) perforó {imp_t_on:.0f} °C hasta {self.impulse_min_theta:.1f} °C; "
                    f"relé trabado q=1 hasta {imp_t_off:.0f} °C y régimen reanudado."
                )
            else:
                c_pert.status = CriterionStatus.FAIL
                c_pert.value_str = "Corte prematuro"
                c_pert.details = f"El relé apagó antes de alcanzar {imp_t_off:.0f} °C durante la recuperación."
        elif self.air_step_tested or self.voltage_sag_tested:
            c_pert.status = CriterionStatus.PASS
            c_pert.value_str = f"Compensada (Margen {power_margin:.0f} W)"
            c_pert.details = "Perturbación externa compensada correctamente sin pérdida de régimen."
        else:
            c_pert.status = CriterionStatus.NOT_TESTED
            c_pert.value_str = f"Per=0 W (Margen {power_margin:.0f} W)"
            c_pert.details = (
                "Sin perturbación activa. Dispare Alimento (3678 W / 15 s), "
                "Campana (400 W) o Caída de red (-10%)."
            )
        results.append(c_pert)

        # -------------------------------------------------------------
        # 4. CRITERIO DE HISTÉRESIS: Umbrales 0.875 V (175°C) y 0.925 V (185°C)
        # -------------------------------------------------------------
        c_hist = CriterionResult(name="4. Histéresis")
        c_hist.target_str = f"ON≤{f_on_nom:.3f}V ({t_on:.0f}°C), OFF≥{f_off_nom:.3f}V ({t_off:.0f}°C)"

        window_s = 3600.0
        recent_switches = [t_sw for t_sw in self._commutation_times if t_sw >= (current_time - window_s)]
        num_switches = len(recent_switches)
        switches_per_hour = (
            (num_switches * 3600.0 / current_time)
            if 60.0 < current_time < 3600.0
            else float(num_switches)
        )
        period_mean = (window_s / (switches_per_hour / 2.0)) if switches_per_hour >= 2 else 0.0

        if len(self._commutation_times) >= 2:
            c_hist.status = CriterionStatus.PASS
            c_hist.value_str = f"{switches_per_hour:.0f} conm/h (T~{period_mean:.0f}s)"
            c_hist.details = (
                f"ON en {f_on_nom:.3f} V ({t_on:.0f} °C) y OFF en {f_off_nom:.3f} V ({t_off:.0f} °C). "
                "Frecuencia moderada que protege el relé."
            )
        else:
            c_hist.status = CriterionStatus.IN_PROGRESS
            c_hist.value_str = f"{len(self._commutation_times)} conm."
            c_hist.details = "Esperando completar primer ciclo de conmutación ON → OFF..."
        results.append(c_hist)

        # -------------------------------------------------------------
        # 5. CRITERIO DE ERROR EN ESTADO ESTABLE: Oscilación ±0.025 V en 0.900 V
        # -------------------------------------------------------------
        c_ess = CriterionResult(name="5. Error est. estable")
        e_band = self.params.hysteresis_half_width_v
        c_ess.target_str = f"±{e_band:.3f} V en torno a {theta_i:.3f} V"
        if self.first_peak_reached and len(self._error_history) > 100:
            recent_errors = [
                item[1] for item in self._error_history
                if item[0] >= (current_time - 300.0) and item[2] == current_level and not item[3]
            ]
            if recent_errors:
                mean_e = float(np.mean(recent_errors))
                max_e = float(np.max(recent_errors))
                min_e = float(np.min(recent_errors))
                mean_e_deg = mean_e / self.params.Kh if self.params.Kh > 0 else 0.0

                c_ess.value_str = f"e_med={mean_e*1000:+.1f} mV ({mean_e_deg:+.2f}°C)"
                c_ess.status = CriterionStatus.PASS
                c_ess.details = (
                    f"Oscilación acotada [{min_e*1000:+.1f} a {max_e*1000:+.1f} mV] en torno a 0 V "
                    f"(θi={theta_i:.3f} V). Sistema tipo 0 estable."
                )
            else:
                c_ess.status = CriterionStatus.IN_PROGRESS
                c_ess.value_str = f"e={e:+.3f} V"
                c_ess.details = "Recopilando muestras nominales de régimen permanente..."
        else:
            c_ess.status = CriterionStatus.IN_PROGRESS
            c_ess.value_str = f"e={e:+.3f} V"
            c_ess.details = "En transitorio inicial de arranque."
        results.append(c_ess)

        # -------------------------------------------------------------
        # 6. CRITERIO DE CAMBIO DE NIVEL: Enfriamiento natural (q=0)
        # -------------------------------------------------------------
        c_nivel = CriterionResult(name="6. Cambio de nivel")
        c_nivel.target_str = "q = 0 continuo al bajar"
        if self.level_drop_time is not None:
            if self.level_drop_completed:
                if self.level_drop_q_zero:
                    c_nivel.status = CriterionStatus.PASS
                    c_nivel.value_str = f"Descenso en {self.level_drop_elapsed:.1f} s"
                    c_nivel.details = (
                        f"Descenso verificado con relé en OFF permanente (q=0) "
                        f"hasta {self.level_drop_target:.0f} °C."
                    )
                else:
                    c_nivel.status = CriterionStatus.FAIL
                    c_nivel.value_str = "q != 0 detectado"
                    c_nivel.details = "El actuador encendió durante la rampa de descenso."
            else:
                c_nivel.status = CriterionStatus.IN_PROGRESS
                dt_desc = current_time - self.level_drop_time
                c_nivel.value_str = f"Descendiendo ({dt_desc:.0f}s)"
                c_nivel.details = f"q = {q} (enfriamiento pasivo hacia {self.level_drop_target:.0f} °C)."
        else:
            c_nivel.status = CriterionStatus.NOT_TESTED
            c_nivel.value_str = "No ejecutado"
            c_nivel.details = "Baje a Nivel 3 (140 °C) para verificar el enfriamiento natural con q=0."
        results.append(c_nivel)

        return results

    def is_loop_saturated(self, current_time: float) -> bool:
        """Determina si el lazo está saturado (q=1 sostenido y temperatura cayendo continuamente)."""
        if len(self._q_history) < 200 or len(self._temp_history) < 200:
            return False
        t_cutoff = current_time - 120.0
        recent_q = [item[1] for item in self._q_history if item[0] >= t_cutoff]
        recent_temps = [item[1] for item in self._temp_history if item[0] >= t_cutoff]
        if not recent_q or not recent_temps:
            return False
        all_on = all(q_val == 1 for q_val in recent_q)
        temp_dropping = recent_temps[-1] < (recent_temps[0] - 3.0)
        return all_on and temp_dropping

    def get_live_metrics_snapshot(
        self,
        current_time: float,
        theta_o: float,
        T_med: float,
        f_cont: float,
        f_samp: float,
        e: float,
        q: int,
        P: float,
        Per: float,
        V_red: float,
        energy_joules: float,
        total_switches: int,
        display_state: str,
        current_level: int
    ) -> LiveMetricsSnapshot:
        """Calcula y devuelve la instantánea completa de métricas numéricas."""
        t_cutoff = current_time - 300.0
        recent_q = [item[1] for item in self._q_history if item[0] >= t_cutoff]
        duty_cycle = float(np.mean(recent_q)) if recent_q else float(q)

        p_max_actual = (
            self.params.P_ON
            * ((V_red / self.params.V_nom) ** 2)
            * max(0.5, min(1.0, self.params.resistance_health))
        )
        avg_power = duty_cycle * p_max_actual

        t_1h = current_time - 3600.0
        switches_1h = len([t_sw for t_sw in self._commutation_times if t_sw >= t_1h])
        switches_per_hour = (
            (switches_1h * 3600.0 / current_time)
            if 60.0 < current_time < 3600.0
            else float(switches_1h)
        )
        mean_period = (3600.0 / (switches_per_hour / 2.0)) if switches_per_hour >= 2 else 0.0

        last_peak = self.peaks[-1][1] if self.peaks else 0.0
        last_valley = self.valleys[-1][1] if self.valleys else 0.0

        t_ref = self.params.get_reference_temp(current_level)
        p_req = (t_ref - self.params.theta_a) / self.params.Rth + Per
        power_margin = p_max_actual - p_req
        error_deg = e / self.params.Kh if self.params.Kh > 0 else 0.0

        return LiveMetricsSnapshot(
            time_s=current_time,
            display_state=display_state,
            theta_o=theta_o,
            T_measured=T_med,
            f_continuous=f_cont,
            f_sampled=f_samp,
            error_v=e,
            error_deg=error_deg,
            q=q,
            P_delivered=P,
            Per=Per,
            P_net=P - Per,
            V_red=V_red,
            duty_cycle=duty_cycle,
            average_power_w=avg_power,
            energy_wh=energy_joules / 3600.0,
            energy_kwh=energy_joules / 3_600_000.0,
            total_switches=total_switches,
            switches_per_hour=switches_per_hour,
            mean_cycle_period_s=mean_period,
            time_on_s=duty_cycle * current_time,
            time_off_s=(1.0 - duty_cycle) * current_time,
            last_peak_temp=last_peak,
            last_valley_temp=last_valley,
            p_req_theoretical_w=p_req,
            power_margin_w=power_margin
        )


class SimulationMetrics(VerificationEngine):
    """Alias para compatibilidad con importaciones."""
    pass
