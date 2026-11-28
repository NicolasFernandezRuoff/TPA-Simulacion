"""
Módulo de Gestión de Perturbaciones y Modos de Falla (Sección 3.7 del TP).

Modela de forma independiente, parametrizable (amplitud física + duración) y aditiva
las 3 perturbaciones externas del documento final:
1. Ingreso de alimento congelado (Impulso en planta):
   Entrada física editable: masa de escarcha/hielo m [g] (defecto 18.1 g) y duración Δt [s] (defecto 15 s).
   Q = m·Cp_hielo·ΔT1 + m·Lf + m·Cp_agua·ΔT2 + m·Lv => Per_alimento = Q / Δt (nominal: 55.158 J / 15 s ≈ 3678 W).
2. Corriente de aire / campana extractora (Escalón en planta):
   Entrada física editable: coeficiente de convección h [W/(m²·°C)] (defecto 50) y duración Δt [s] (0 = continuo).
   Per_aire = h · A · (T_sup - T_aire) (nominal: 400 W).
3. Variación de tensión de red (Perturbación en el actuador):
   Entrada física editable: tensión V_real [V] (defecto 198 V = -10 %) y duración Δt [s] (0 = continuo).
   P_real = P_ON · (V_real / V_nom)² (nominal -10 %: 2200 · 0.9² = 1782 W, sin restar calor en OFF).

Además admite carga térmica manual adicional (ej. 1700 W para demostrar saturación),
variaciones de masa térmica, resistencia de contacto y fallas de seguridad.
"""

from __future__ import annotations
import math
from dataclasses import dataclass
from typing import List, Tuple, Optional
from enum import Enum
from .params import (
    SimulationParams, ICE_CP_J_KG_C, ICE_DELTA_T1_C, ICE_L_FUSION_J_KG,
    WATER_CP_J_KG_C, WATER_DELTA_T2_C, WATER_L_VAP_J_KG
)


class DisturbanceType(str, Enum):
    CONSTANT = "Escalón constante"
    TIMED_PULSE = "Impulso temporizado"
    EXP_DECAY = "Alimento frío (decaimiento)"


@dataclass
class DisturbanceInterval:
    """Intervalo de tiempo en el que una perturbación térmica de planta estuvo o está activa."""
    name: str
    t_start: float
    t_end: Optional[float] = None
    magnitude_w: float = 0.0


@dataclass
class DisturbanceProfile:
    """Configuración del perfil de perturbaciones externas en planta."""
    profile_type: DisturbanceType = DisturbanceType.TIMED_PULSE
    magnitude_w: float = 0.0          # [W] Magnitud de impulso programado o decaimiento
    pulse_start_time: float = -1.0    # [s] Inicio de impulso programado (< 0 = inactivo)
    pulse_duration: float = 15.0      # [s] Duración del impulso (15 s por defecto)
    decay_time_constant: float = 60.0 # [s] Constante opcional de decaimiento
    trigger_time: float = -1.0        # [s] Instante de disparo opcional


class DisturbanceManager:
    """
    Administra la inyección independiente, configurable en amplitud física y duración,
    y combinable de las perturbaciones externas y parámetros internos del lazo de control.
    """

    def __init__(self, params: SimulationParams):
        self.params = params
        self.profile = DisturbanceProfile()

        # Perturbación 1: Alimento congelado (masa en gramos + duración en segundos)
        self.food_mass_g: float = params.food_mass_g
        self.food_duration_s: float = params.food_impulse_duration_s
        self.food_energy_j, self.food_power_w = params.compute_food_impulse(
            self.food_mass_g, self.food_duration_s
        )

        # Perturbación 2: Escalón por corriente de aire / campana extractora (h + duración)
        self.air_step_active: bool = False
        self.air_convection_h: float = params.air_convection_h
        self.air_step_watts: float = params.compute_air_step_power(self.air_convection_h)
        self.air_step_start_time: float = -1.0
        self.air_step_duration_s: float = params.air_step_duration_s  # 0.0 = continuo

        # Perturbación 3: Variación de tensión de red (V_real + duración)
        self.voltage_sag_active: bool = False
        self.voltage_target_v: float = round(params.V_nom * params.voltage_sag_factor, 1)
        self.voltage_sag_start_time: float = -1.0
        self.voltage_sag_duration_s: float = params.voltage_sag_duration_s  # 0.0 = continuo

        # Carga térmica adicional manual (ej. slider manual o prueba de saturación 1700 W)
        self.custom_step_watts: float = 0.0

        # Estado instantáneo e historial para gráficos
        self.current_Per: float = 0.0
        self.current_impulse_Per: float = 0.0
        self.current_air_Per: float = 0.0
        self.history_intervals: List[DisturbanceInterval] = []
        self._current_interval: Optional[DisturbanceInterval] = None

    def reset(self) -> None:
        """Restablece todas las perturbaciones a cero y los parámetros a valores nominales."""
        self.food_mass_g = self.params.food_mass_g
        self.food_duration_s = self.params.food_impulse_duration_s
        self.food_energy_j, self.food_power_w = self.params.compute_food_impulse(
            self.food_mass_g, self.food_duration_s
        )
        self.profile = DisturbanceProfile(pulse_duration=self.food_duration_s)

        self.air_step_active = False
        self.air_convection_h = self.params.air_convection_h
        self.air_step_watts = self.params.compute_air_step_power(self.air_convection_h)
        self.air_step_start_time = -1.0
        self.air_step_duration_s = self.params.air_step_duration_s

        self.voltage_sag_active = False
        self.voltage_target_v = round(self.params.V_nom * self.params.voltage_sag_factor, 1)
        self.voltage_sag_start_time = -1.0
        self.voltage_sag_duration_s = self.params.voltage_sag_duration_s

        self.custom_step_watts = 0.0

        self.current_Per = 0.0
        self.current_impulse_Per = 0.0
        self.current_air_Per = 0.0
        self.history_intervals.clear()
        self._current_interval = None

        # Restaurar parámetros nominales de planta, sensor y red
        self.params.air_convection_k = 0.0
        self.params.mass_multiplier = 1.0
        self.params.contact_resistance_k = 1.0
        self.params.sensor_offset = 0.0
        self.params.sensor_noise_std = 0.0
        self.params.resistance_health = 1.0
        self.params.V_red = self.params.V_nom
        self.params.theta_a = 25.0

    # ------------------------------------------------------------------
    # PERTURBACIÓN 1: Alimento congelado (masa en g + duración en s)
    # ------------------------------------------------------------------
    def configure_food_impulse(self, mass_g: float, duration_s: float) -> Tuple[float, float]:
        """Actualiza la configuración de P1 (gramos y duración) sin dispararla aún."""
        self.food_mass_g = max(0.0, mass_g)
        self.food_duration_s = max(0.5, duration_s)
        self.food_energy_j, self.food_power_w = self.params.compute_food_impulse(
            self.food_mass_g, self.food_duration_s
        )
        return self.food_energy_j, self.food_power_w

    def trigger_frozen_food_impulse(
        self,
        current_time: float,
        mass_g: Optional[float] = None,
        magnitude_w: Optional[float] = None,
        duration_s: Optional[float] = None
    ) -> None:
        """
        Dispara la Perturbación 1 (Sección 3.7): ingreso de alimento congelado.
        Acepta masa en gramos (m [g]) y duración (Δt [s]), o una potencia directa magnitude_w [W].
        Por defecto: 18.1 g en 15 s => 55.158 J / 15 s ≈ 3678 W.
        """
        dur = self.food_duration_s if duration_s is None else max(0.5, duration_s)
        if magnitude_w is not None:
            mag = max(0.0, magnitude_w)
            energy_j = mag * dur
            if mass_g is not None:
                m_g = max(0.0, mass_g)
            else:
                j_per_kg = (
                    ICE_CP_J_KG_C * ICE_DELTA_T1_C +
                    ICE_L_FUSION_J_KG +
                    WATER_CP_J_KG_C * WATER_DELTA_T2_C +
                    WATER_L_VAP_J_KG
                )
                m_g = (energy_j / j_per_kg) * 1000.0 if j_per_kg > 0 else 0.0
            self.food_mass_g = m_g
            self.food_duration_s = dur
            self.food_energy_j = energy_j
            self.food_power_w = mag
        else:
            m_g = self.food_mass_g if mass_g is None else max(0.0, mass_g)
            energy_j, mag = self.configure_food_impulse(m_g, dur)

        self.set_timed_pulse(magnitude_w=mag, start_time=current_time, duration=dur)

    def set_timed_pulse(self, magnitude_w: float, start_time: float, duration: float) -> None:
        """Programa un impulso cuadrado de carga térmica en la planta."""
        self.profile.profile_type = DisturbanceType.TIMED_PULSE
        self.profile.magnitude_w = max(0.0, magnitude_w)
        self.profile.pulse_start_time = start_time
        self.profile.pulse_duration = max(0.0, duration)

    def get_impulse_remaining_s(self, current_time: float) -> float:
        """Retorna el tiempo restante [s] del impulso de alimento activo (0 si inactivo)."""
        if not self.is_impulse_active(current_time):
            return 0.0
        return max(0.0, (self.profile.pulse_start_time + self.profile.pulse_duration) - current_time)

    # ------------------------------------------------------------------
    # PERTURBACIÓN 2: Corriente de aire / Campana (convección h + duración)
    # ------------------------------------------------------------------
    def configure_air_step(self, h_conv: float, duration_s: float) -> float:
        """Configura coeficiente de convección h [W/(m²·°C)] y duración [s] (0 = continuo)."""
        self.air_convection_h = max(0.0, h_conv)
        self.air_step_watts = self.params.compute_air_step_power(self.air_convection_h)
        self.air_step_duration_s = max(0.0, duration_s)
        return self.air_step_watts

    def set_air_current_step(
        self,
        active: bool,
        magnitude_w: Optional[float] = None,
        h_conv: Optional[float] = None,
        duration_s: Optional[float] = None,
        current_time: float = 0.0
    ) -> None:
        """
        Activa o desactiva la Perturbación 2 (Sección 3.7): escalón por convección forzada
        (corriente de aire / campana) con coeficiente h editable y duración opcional.
        Si duration_s == 0 (por defecto), se comporta como escalón continuo.
        """
        if h_conv is not None:
            self.air_convection_h = max(0.0, h_conv)
            self.air_step_watts = self.params.compute_air_step_power(self.air_convection_h)
        elif magnitude_w is not None:
            self.air_step_watts = max(0.0, magnitude_w)
            denom = self.params.pan_convection_area_m2 * max(1.0, 180.0 - self.params.theta_a)
            self.air_convection_h = self.air_step_watts / denom if denom > 0 else 0.0
        else:
            self.air_step_watts = self.params.compute_air_step_power(self.air_convection_h)

        if duration_s is not None:
            self.air_step_duration_s = max(0.0, duration_s)

        self.air_step_active = bool(active)
        self.air_step_start_time = current_time if self.air_step_active else -1.0

    def get_air_remaining_s(self, current_time: float) -> Optional[float]:
        """Retorna el tiempo restante [s] si P2 está activa con duración finita, o None si es continua/inactiva."""
        if not self.air_step_active or self.air_step_duration_s <= 0.0 or self.air_step_start_time < 0.0:
            return None
        return max(0.0, (self.air_step_start_time + self.air_step_duration_s) - current_time)

    # ------------------------------------------------------------------
    # PERTURBACIÓN 3: Variación de tensión de red (V_real + duración)
    # ------------------------------------------------------------------
    def configure_voltage_disturbance(self, v_target: float, duration_s: float) -> float:
        """Configura tensión objetivo V_real [V] y duración [s] (0 = continuo). Retorna P_real [W]."""
        self.voltage_target_v = max(0.0, v_target)
        self.voltage_sag_duration_s = max(0.0, duration_s)
        if self.voltage_sag_active:
            self.params.V_red = self.voltage_target_v
        return self.params.compute_voltage_power(self.voltage_target_v)

    def set_voltage_disturbance(
        self,
        active: bool,
        v_target: Optional[float] = None,
        duration_s: Optional[float] = None,
        current_time: float = 0.0
    ) -> None:
        """
        Activa o desactiva la Perturbación 3 (Sección 3.7): variación de tensión de red
        con amplitud V_real [V] y duración [s] editables (0 = continua).
        """
        if v_target is not None:
            self.voltage_target_v = max(0.0, v_target)
        if duration_s is not None:
            self.voltage_sag_duration_s = max(0.0, duration_s)

        self.voltage_sag_active = bool(active)
        if self.voltage_sag_active:
            self.voltage_sag_start_time = current_time
            self.params.V_red = self.voltage_target_v
        else:
            self.voltage_sag_start_time = -1.0
            self.params.V_red = self.params.V_nom

    def set_voltage_sag_10pct(
        self,
        active: bool,
        current_time: float = 0.0,
        duration_s: Optional[float] = None
    ) -> None:
        """
        Alias compatible con la Perturbación 3 nominal (-10 % en la red):
        220 V -> 198 V => P_real = 2200 · (0.9)² = 1782 W en ON (sin restar en OFF).
        """
        v_sag = round(self.params.V_nom * self.params.voltage_sag_factor, 1)
        self.set_voltage_disturbance(
            active=active,
            v_target=v_sag,
            duration_s=duration_s,
            current_time=current_time
        )

    def get_voltage_remaining_s(self, current_time: float) -> Optional[float]:
        """Retorna el tiempo restante [s] si P3 está activa con duración finita, o None si es continua/inactiva."""
        if not self.voltage_sag_active or self.voltage_sag_duration_s <= 0.0 or self.voltage_sag_start_time < 0.0:
            return None
        return max(0.0, (self.voltage_sag_start_time + self.voltage_sag_duration_s) - current_time)

    # ------------------------------------------------------------------
    # Carga térmica manual adicional (para ensayos de saturación u otros)
    # ------------------------------------------------------------------
    def set_constant_load(self, per_watts: float, current_time: float = 0.0) -> None:
        """Aplica una carga térmica escalón manual adicional Per [W]."""
        self.custom_step_watts = max(0.0, per_watts)

    def trigger_cold_food_event(self, magnitude_w: float, current_time: float, tau_decay: float = 15.0) -> None:
        """Alias compatible: dispara el impulso de alimento congelado."""
        self.trigger_frozen_food_impulse(
            current_time=current_time,
            magnitude_w=magnitude_w if magnitude_w > 0 else self.params.food_impulse_power_w,
            duration_s=self.params.food_impulse_duration_s
        )

    def is_impulse_active(self, current_time: float) -> bool:
        """Indica si el impulso de alimento congelado está activo en current_time."""
        if self.profile.profile_type != DisturbanceType.TIMED_PULSE:
            return False
        if self.profile.pulse_start_time < 0.0 or self.profile.magnitude_w <= 0.0:
            return False
        t0 = self.profile.pulse_start_time
        t1 = t0 + self.profile.pulse_duration
        return t0 <= current_time < t1

    def compute_current_disturbance(self, current_time: float) -> float:
        """
        Calcula la perturbación térmica total instantánea Per(t) [W] aplicada en el nodo
        suma de la planta: P_neta = P - Per.
        También controla la expiración automática de P2 y P3 cuando tienen duración finita.
        """
        # Expiración automática de P2 (aire) si tiene duración finita
        if (
            self.air_step_active
            and self.air_step_duration_s > 0.0
            and self.air_step_start_time >= 0.0
            and current_time >= (self.air_step_start_time + self.air_step_duration_s)
        ):
            self.air_step_active = False
            self.air_step_start_time = -1.0

        # Expiración automática de P3 (tensión de red) si tiene duración finita
        if (
            self.voltage_sag_active
            and self.voltage_sag_duration_s > 0.0
            and self.voltage_sag_start_time >= 0.0
            and current_time >= (self.voltage_sag_start_time + self.voltage_sag_duration_s)
        ):
            self.voltage_sag_active = False
            self.voltage_sag_start_time = -1.0
            self.params.V_red = self.params.V_nom

        per_impulse = 0.0
        labels: List[str] = []

        if self.profile.profile_type == DisturbanceType.TIMED_PULSE:
            if self.is_impulse_active(current_time):
                per_impulse = self.profile.magnitude_w
                t0 = self.profile.pulse_start_time
                t1 = t0 + self.profile.pulse_duration
                labels.append(
                    f"Alimento {self.food_mass_g:.1f} g ({per_impulse:.0f} W, {t0:.0f}-{t1:.0f} s)"
                )
        elif self.profile.profile_type == DisturbanceType.EXP_DECAY and self.profile.trigger_time >= 0.0:
            dt = current_time - self.profile.trigger_time
            if dt >= 0.0:
                decay = math.exp(-dt / max(1.0, self.profile.decay_time_constant))
                val = self.profile.magnitude_w * decay
                if val >= 5.0:
                    per_impulse = val
                    labels.append(f"Alimento ({val:.0f} W)")

        per_air = self.air_step_watts if self.air_step_active else 0.0
        if per_air > 0.0:
            labels.append(f"Aire h={self.air_convection_h:.0f} ({per_air:.0f} W)")

        per_custom = self.custom_step_watts
        if per_custom > 0.0:
            labels.append(f"Carga extra {per_custom:.0f} W")

        self.current_impulse_Per = per_impulse
        self.current_air_Per = per_air
        self.current_Per = per_impulse + per_air + per_custom

        # Registro de intervalos activos para sombreado visual en gráficos
        is_active = self.current_Per > 1.0
        if is_active:
            active_name = " + ".join(labels)
            if self._current_interval is None:
                self._current_interval = DisturbanceInterval(
                    name=active_name,
                    t_start=current_time,
                    magnitude_w=self.current_Per
                )
                self.history_intervals.append(self._current_interval)
            else:
                self._current_interval.magnitude_w = max(self._current_interval.magnitude_w, self.current_Per)
                self._current_interval.name = active_name
        else:
            if self._current_interval is not None:
                self._current_interval.t_end = current_time
                self._current_interval = None

        return self.current_Per

    def get_all_intervals(self, current_time: float) -> List[Tuple[float, float, str]]:
        """
        Retorna la lista de intervalos [(t_inicio, t_fin, nombre)] para graficar
        las franjas sombreadas de perturbación.
        """
        result = []
        for interval in self.history_intervals:
            t_fin = interval.t_end if interval.t_end is not None else current_time
            if t_fin > interval.t_start:
                result.append((interval.t_start, t_fin, interval.name))
        return result
