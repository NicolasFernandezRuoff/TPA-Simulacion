"""
Módulo de Seguridad y Enclavamientos (Etapa 4 del Ciclo SCAN).

Firmware de protección:
Antes de escribir la salida al actuador físico, el microcontrolador evalúa las
condiciones de seguridad. Si se activa alguna protección, se fuerza q = 0
incondicionalmente (estado seguro) y se notifica el código de error.

Distinción clave del trabajo (Tabla 3.7 del TP):
- Error: Oscilación normal dentro de la banda de ±5 °C.
- Perturbación: Se compensa mediante el lazo cerrado mientras esté dentro de los márgenes.
- Falla: Valores NO esperados que superan los márgenes (incluyendo una perturbación muy grande).
  NO se compensa: se detecta en la Etapa 4 del ciclo SCAN, dispara código de error en panel
  y enclava apagado de protección (q = 0) hasta rearmar.

Códigos de Falla implementados:
- E-00: Parada de emergencia manual.
- E-01: Sobretemperatura (θo >= 250 °C).
- E-02: Falla de sensor (termopar abierto / fuera de rango).
- E-03: Falla eléctrica de red (subtensión < 80% o sobretensión > 115% de V_nom).
- E-04: Recipiente retirado (sin sartén sobre la zona).
- E-05: Choque o desplome térmico por perturbación excesiva (dθo/dt <= -2.5 °C/s
        o caída en régimen por debajo de T_on - 30 °C).
- E-06: Timeout de calentamiento / saturación térmica (incapaz de alcanzar T_on en arranque
        dentro del margen de 300–360 s, o saturado en q=1 bajo T_on durante >= 120 s en régimen).
"""

from __future__ import annotations
from dataclasses import dataclass
from typing import Optional
from .params import SimulationParams


@dataclass
class SafetyStatus:
    """Estado instantáneo del subsistema de seguridad."""
    is_safe: bool = True
    error_code: str = ""
    error_message: str = ""
    tripped_protection: Optional[str] = None
    display_state: str = "APAGADO"


class SafetyInterlocks:
    """
    Evalúa enclavamientos y protecciones en cada ciclo SCAN, incluyendo la detección
    de fallas provocadas por perturbaciones extremas (E-03, E-05, E-06).
    """

    def __init__(self, params: SimulationParams):
        self.params = params
        self.pan_present: bool = True            # Detección de sartén colocada sobre la zona
        self.sensor_broken: bool = False         # Falla de rotura/desconexión de termopar
        self.manual_emergency_stop: bool = False # Parada de emergencia manual
        self.status = SafetyStatus()

        # Enclavamiento (latch) para fallas inducidas por perturbaciones muy grandes
        self._latched_status: Optional[SafetyStatus] = None

        # Supervisión temporal térmica para E-05 y E-06
        self._reached_band_for_level: bool = False
        self._last_level: int = 5
        self._heating_ramp_time_s: float = 0.0
        self._recovery_sat_time_s: float = 0.0

    def reset(self) -> None:
        """Restablece todos los enclavamientos, fallas enclavadas y temporizadores térmicos."""
        self.pan_present = True
        self.sensor_broken = False
        self.manual_emergency_stop = False
        self._latched_status = None
        self._reached_band_for_level = False
        self._last_level = 5
        self._heating_ramp_time_s = 0.0
        self._recovery_sat_time_s = 0.0
        self.status = SafetyStatus()

    def clear_latched_fault(self) -> None:
        """Rearma las fallas enclavadas (E-03, E-05, E-06) y reinicia los temporizadores."""
        self._latched_status = None
        self._heating_ramp_time_s = 0.0
        self._recovery_sat_time_s = 0.0
        self._reached_band_for_level = False

    @property
    def has_latched_fault(self) -> bool:
        """Indica si existe una falla enclavada esperando rearme manual."""
        return self._latched_status is not None

    def _latch_fault(
        self,
        error_code: str,
        error_message: str,
        tripped_protection: str,
        display_state: str
    ) -> SafetyStatus:
        """Registra y enclava una falla de protección forzando apagado seguro q = 0."""
        st = SafetyStatus(
            is_safe=False,
            error_code=error_code,
            error_message=error_message,
            tripped_protection=tripped_protection,
            display_state=display_state
        )
        self._latched_status = st
        self.status = st
        return st

    def evaluate_safety(
        self,
        q_candidate: int,
        real_temp: float,
        feedback_v: float,
        zone_enabled: bool,
        is_heating_order: bool,
        current_time: float = 0.0,
        dt_scan: float = 0.0,
        dtheta_dt: float = 0.0,
        target_level: int = 5,
        V_red: Optional[float] = None,
    ) -> tuple[int, SafetyStatus]:
        """
        Ejecuta la Etapa 4 del ciclo SCAN:
        Evalúa todas las protecciones. Si alguna dispara, fuerza q = 0.

        Retorna (q_seguro, status).
        """
        status = SafetyStatus()

        # 1. Enclavamiento de Presencia de Recipiente (Sartén)
        if not self.pan_present:
            status.is_safe = False
            status.error_code = "E-04"
            status.error_message = "Recipiente retirado"
            status.tripped_protection = "DETECCIÓN_SARTÉN"
            status.display_state = "SIN SARTÉN (E-04)"
            self.status = status
            return 0, status

        # 2. Falla del Sensor (Termopar abierto o fuera de rango)
        if self.sensor_broken or feedback_v < -0.1 or feedback_v > 3.25:
            status.is_safe = False
            status.error_code = "E-02"
            status.error_message = "Falla de sensor (termopar abierto)"
            status.tripped_protection = "SENSOR_ABIERTO"
            status.display_state = "ERROR E-02: SENSOR"
            self.status = status
            return 0, status

        # 3. Sobretemperatura de Seguridad (θo >= T_max)
        if real_temp >= self.params.T_max_safety:
            status.is_safe = False
            status.error_code = "E-01"
            status.error_message = f"Sobretemperatura ({real_temp:.1f} °C >= {self.params.T_max_safety} °C)"
            status.tripped_protection = "SOBRETEMPERATURA"
            status.display_state = "ERROR E-01: SOBRETEMP"
            self.status = status
            return 0, status

        # 4. Parada de emergencia manual
        if self.manual_emergency_stop:
            status.is_safe = False
            status.error_code = "E-00"
            status.error_message = "Parada de emergencia activa"
            status.tripped_protection = "EMERGENCIA_MANUAL"
            status.display_state = "PARADA DE EMERGENCIA"
            self.status = status
            return 0, status

        # 5. Si ya existe una falla enclavada por perturbación extrema, mantener corte seguro q = 0
        if self._latched_status is not None:
            self.status = self._latched_status
            return 0, self._latched_status

        # Evaluaciones de protección por perturbaciones extremas (solo con zona encendida)
        if zone_enabled:
            # 6. Falla Eléctrica de Red (E-03: Subtensión / Sobretensión crítica)
            v_curr = self.params.V_red if V_red is None else V_red
            v_min = self.params.V_nom * self.params.fault_v_min_ratio
            v_max = self.params.V_nom * self.params.fault_v_max_ratio
            if v_curr < v_min:
                st = self._latch_fault(
                    error_code="E-03",
                    error_message=f"Subtensión crítica de red ({v_curr:.0f} V < {v_min:.0f} V)",
                    tripped_protection="FALLA_RED_ELECTRICA",
                    display_state="ERROR E-03: BAJA TENSIÓN"
                )
                return 0, st
            if v_curr > v_max:
                st = self._latch_fault(
                    error_code="E-03",
                    error_message=f"Sobretensión crítica de red ({v_curr:.0f} V > {v_max:.0f} V)",
                    tripped_protection="FALLA_RED_ELECTRICA",
                    display_state="ERROR E-03: SOBRETENSIÓN"
                )
                return 0, st

            # Seguimiento de banda y cambio de nivel
            t_on, _, _ = self.params.get_switching_thresholds_temp(target_level)
            if target_level != self._last_level:
                if target_level > self._last_level and real_temp < t_on:
                    self._reached_band_for_level = False
                    self._heating_ramp_time_s = 0.0
                self._recovery_sat_time_s = 0.0
                self._last_level = target_level

            if real_temp >= t_on:
                self._reached_band_for_level = True
                self._heating_ramp_time_s = 0.0
                self._recovery_sat_time_s = 0.0

            # 7. Falla por Choque / Desplome Térmico Abrupto (E-05 — Perturbación P1 extrema)
            if dtheta_dt <= -self.params.fault_cooling_rate_deg_s:
                st = self._latch_fault(
                    error_code="E-05",
                    error_message=(
                        f"Choque térmico abrupto ({dtheta_dt:.2f} °C/s ≤ "
                        f"-{self.params.fault_cooling_rate_deg_s:.1f} °C/s)"
                    ),
                    tripped_protection="CHOQUE_TERMICO",
                    display_state="ERROR E-05: CHOQUE TÉRM."
                )
                return 0, st

            t_drop_limit = t_on - self.params.fault_temp_drop_deg
            if self._reached_band_for_level and real_temp < t_drop_limit:
                st = self._latch_fault(
                    error_code="E-05",
                    error_message=(
                        f"Desplome térmico por perturbación excesiva "
                        f"({real_temp:.1f} °C < {t_drop_limit:.0f} °C)"
                    ),
                    tripped_protection="DESPLOME_TERMICO",
                    display_state="ERROR E-05: DESPLOME TÉRM."
                )
                return 0, st

            # 8. Falla por Timeout de Calentamiento / Saturación Persistente (E-06)
            if dt_scan > 0.0:
                if not self._reached_band_for_level:
                    if q_candidate == 1:
                        self._heating_ramp_time_s += dt_scan
                    else:
                        self._heating_ramp_time_s = 0.0

                    mass_scale = max(1.0, self.params.mass_multiplier)
                    soft_lim = self.params.fault_startup_timeout_s * mass_scale
                    hard_lim = max(soft_lim, self.params.fault_startup_hard_timeout_s * mass_scale)

                    # Si a los 300 s sigue muy lejos (>25 °C bajo T_on) -> falla inmediata al vencer plazo nominal
                    if self._heating_ramp_time_s >= soft_lim and real_temp < (t_on - 25.0):
                        st = self._latch_fault(
                            error_code="E-06",
                            error_message=(
                                f"Timeout de arranque ({self._heating_ramp_time_s:.0f} s): "
                                f"θo={real_temp:.1f} °C no alcanza {t_on:.0f} °C"
                            ),
                            tripped_protection="TIMEOUT_ARRANQUE",
                            display_state="ERROR E-06: TIMEOUT ARRANQ."
                        )
                        return 0, st

                    # Límite duro (360 s) si nunca logra cruzar T_on
                    if self._heating_ramp_time_s >= hard_lim and real_temp < t_on:
                        st = self._latch_fault(
                            error_code="E-06",
                            error_message=(
                                f"Timeout de calentamiento ({self._heating_ramp_time_s:.0f} s): "
                                f"θo={real_temp:.1f} °C < {t_on:.0f} °C"
                            ),
                            tripped_protection="TIMEOUT_CALENTAMIENTO",
                            display_state="ERROR E-06: TIMEOUT CALENT."
                        )
                        return 0, st
                else:
                    # En régimen: si queda saturado en q=1 por debajo de T_on sin recuperar
                    if q_candidate == 1 and real_temp < t_on:
                        self._recovery_sat_time_s += dt_scan
                        if self._recovery_sat_time_s >= self.params.fault_recovery_timeout_s:
                            st = self._latch_fault(
                                error_code="E-06",
                                error_message=(
                                    f"Saturación térmica ({self._recovery_sat_time_s:.0f} s en q=1 "
                                    f"sin recuperar {t_on:.0f} °C; θo={real_temp:.1f} °C)"
                                ),
                                tripped_protection="SATURACION_TERMICA",
                                display_state="ERROR E-06: SATURACIÓN"
                            )
                            return 0, st
                    else:
                        self._recovery_sat_time_s = 0.0
        else:
            self._heating_ramp_time_s = 0.0
            self._recovery_sat_time_s = 0.0
            self._reached_band_for_level = False

        # Operación normal: el lazo procede con la orden del controlador
        status.is_safe = True
        status.error_code = ""
        status.error_message = ""
        status.tripped_protection = None

        if not zone_enabled:
            status.display_state = "APAGADO"
        elif q_candidate == 1:
            status.display_state = "CALENTANDO"
        else:
            status.display_state = "MANTENIENDO"

        self.status = status
        return q_candidate, status
