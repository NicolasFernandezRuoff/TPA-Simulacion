"""
Módulo del Transductor / Sensor de Temperatura.

Modelo de realimentación no unitaria:
    H(s) = F(s) / Θo(s) = Kh / (τs · s + 1)
    Kh = 0.005 V/°C  (5 mV/°C)
    τs = 8.0 s       (retardo térmico entre sartén y unión del termopar)

Ecuación diferencial:
    τs · df/dt = Kh · (θo + offset) - f

Discretización exacta mediante ZOH:
    f[n+1] = f[n] · exp(-dt/τs) + Kh · (θo + offset) · (1 - exp(-dt/τs))
"""

from __future__ import annotations
import math
import random
from .params import SimulationParams


class ThermocoupleSensor:
    """
    Simula el transductor de medición de temperatura:
    Termopar tipo K + acondicionador analógico AD8495 + conversor A/D.
    
    Genera dos señales complementarias:
    1. f(t): señal analógica continua en voltios (incluye retardo τs = 8 s y ruido).
    2. f[k]: señal discreta muestreada en los instantes del ciclo SCAN cada Ts.
    """

    def __init__(self, params: SimulationParams):
        self.params = params
        self.f_continuous: float = params.Kh * params.theta_a  # Señal analógica continua [V]
        self.f_sampled: float = self.f_continuous            # Señal muestreada por A/D [V]
        self.broken: bool = False                            # Falla de termopar abierto
        self.rng = random.Random(42)

    def reset(self, initial_temp: float | None = None) -> None:
        """Reinicia el sensor al valor correspondiente a la temperatura indicada."""
        temp = initial_temp if initial_temp is not None else self.params.theta_a
        self.f_continuous = self.params.Kh * temp
        self.f_sampled = self.f_continuous
        self.broken = False

    def step_continuous(self, dt: float, theta_o: float) -> float:
        """
        Avanza la señal analógica continua un subpaso dt.
        Aplica el retardo térmico τs = 8 s, deriva/offset y ruido gaussiano.
        """
        if self.broken:
            # Termopar roto (circuito abierto): tensión cae a cero o lectura espuria
            self.f_continuous = 0.0
            return self.f_continuous

        # Temperatura real más el offset/deriva de calibración del sensor
        theta_with_offset = theta_o + self.params.sensor_offset

        # Objetivo asintótico en voltios
        f_target = self.params.Kh * theta_with_offset

        # Integración analítica ZOH
        decay = math.exp(-dt / self.params.tau_s)
        f_next = self.f_continuous * decay + f_target * (1.0 - decay)

        # Ruido de lectura del sensor (gaussiano)
        if self.params.sensor_noise_std > 0.0:
            noise_v = self.rng.gauss(0.0, self.params.sensor_noise_std * self.params.Kh)
            f_next += noise_v

        # Limitar dentro del rango físico del acondicionador AD8495 (-0.2 a 3.3 V)
        self.f_continuous = max(-0.2, min(3.3, f_next))
        return self.f_continuous

    def sample_ad_converter(self) -> float:
        """
        Ejecutado por el microcontrolador en la Etapa 1 del ciclo SCAN:
        Muestrea la señal analógica continua f(t) y produce f[k].
        Si está habilitada la cuantificación, discretiza a N bits sobre Vref.
        """
        if self.broken:
            self.f_sampled = 0.0
            return self.f_sampled

        raw_v = self.f_continuous

        if self.params.enable_quantization and self.params.adc_bits > 0:
            # Cuantificación A/D
            levels = (1 << self.params.adc_bits) - 1
            lsb = self.params.adc_vref / levels
            clamped = max(0.0, min(self.params.adc_vref, raw_v))
            quantized_steps = round(clamped / lsb)
            self.f_sampled = quantized_steps * lsb
        else:
            self.f_sampled = raw_v

        return self.f_sampled

    @property
    def continuous_voltage(self) -> float:
        """Señal analógica continua f(t) en voltios."""
        return self.f_continuous

    @property
    def sampled_voltage(self) -> float:
        """Señal discreta f[k] muestreada en el último ciclo SCAN."""
        return self.f_sampled

    @property
    def measured_temperature(self) -> float:
        """
        Temperatura reconstruida por la electrónica a partir de la medición:
        T_med = f / Kh [°C].
        Muestra claramente el retardo térmico de 8 s respecto a θo(t).
        """
        if self.params.Kh > 0:
            return self.f_continuous / self.params.Kh
        return 0.0

