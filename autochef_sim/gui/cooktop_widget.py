"""
Widget de Animación Física de la Vitrocerámica y Actuador (CooktopWidget).

Visualización gráfica interactiva:
- Vista superior de la zona de cocción vitrocerámica Bosch con 3 anillos concéntricos (6", 8" y 11").
- AutoChef activa los 2 anillos interiores (6" y 8"); el anillo exterior de 11" permanece inactivo/gris.
- Animación de incandescencia física al rojo vivo con inercia térmica de brillo (glow lag).
- Sartén sobre la zona con gradiente térmico dinámico (frío azul/gris -> caliente rojo) y lectura numérica central.
- Indicador visual del relé electromecánico (interruptor mecánico abierto/cerrado con LED verde/rojo y contador).
- Barra medidora de potencia instantánea entregada P(t) y ciclo de trabajo medio d.
- Termómetro vertical con marcas de umbral (175 °C encendido, 185 °C apagado, 180 °C consigna).
- Placas de advertencia para perturbaciones y fallas activas.
"""

from __future__ import annotations
import math
from typing import Optional
from PySide6.QtWidgets import QWidget
from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import (
    QPainter, QColor, QPen, QBrush, QFont,
    QRadialGradient, QLinearGradient
)
from ..autochef.simulator import AutoChefSimulator


class CooktopWidget(QWidget):
    """
    Panel gráfico animado con representación realista de la vitrocerámica,
    la sartén, el relé y los instrumentos de estado.
    """

    def __init__(self, simulator: AutoChefSimulator, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.sim = simulator
        self.setMinimumSize(340, 480)
        # Habilitar actualización fluida
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, False)

    def paintEvent(self, event) -> None:
        """Renderizado vectorial de la vitrocerámica mediante QPainter."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        width = self.width()
        height = self.height()

        # Fondo vitrocerámico negro azabache texturado
        painter.fillRect(0, 0, width, height, QColor(22, 24, 28))

        # Marco del panel de cocción
        painter.setPen(QPen(QColor(45, 50, 58), 2))
        painter.drawRoundedRect(4, 4, width - 8, height - 8, 8, 8)

        # 1. Dibujar banner de estado superior (display táctil)
        self._draw_touch_display(painter, 10, 10, width - 20, 45)

        # 2. Dibujar zona vitrocerámica concéntrica y sartén
        cooktop_size = min(width - 30, height - 240)
        cx = width / 2.0
        cy = 65 + cooktop_size / 2.0
        self._draw_radiant_zone_and_pan(painter, cx, cy, cooktop_size / 2.0)

        # 3. Dibujar termómetro vertical en el lateral derecho
        self._draw_thermometer(painter, width - 38, 70, 24, cooktop_size)

        # 4. Dibujar estado del relé electromecánico y contador
        relay_y = cy + (cooktop_size / 2.0) + 16
        self._draw_relay_indicator(painter, 14, relay_y, width - 28, 55)

        # 5. Dibujar medidor de potencia y ciclo de trabajo
        power_y = relay_y + 60
        self._draw_power_meter(painter, 14, power_y, width - 28, 50)

        # 6. Alertas de falla o perturbación activa
        self._draw_status_badges(painter, 14, height - 34, width - 28, 26)

        painter.end()

    def _draw_touch_display(self, p: QPainter, x: float, y: float, w: float, h: float) -> None:
        """Dibuja el panel táctil simulado de la vitrocerámica Bosch."""
        # Fondo display negro brillante
        p.setBrush(QBrush(QColor(10, 12, 14)))
        p.setPen(QPen(QColor(60, 65, 75), 1.5))
        p.drawRoundedRect(x, y, w, h, 6, 6)

        # Logo Bosch / AutoChef
        p.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        p.setPen(QPen(QColor(190, 200, 215)))
        p.drawText(int(x + 10), int(y + 18), "BOSCH  Benchmark")

        p.setFont(QFont("Segoe UI", 8, QFont.Weight.Normal))
        p.setPen(QPen(QColor(235, 70, 70)))
        p.drawText(int(x + 10), int(y + 36), "AutoChef®")

        # Nivel seleccionado
        level = self.sim.controller.current_level
        enabled = self.sim.controller.zone_enabled
        status = self.sim.safety.status

        p.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        if not enabled:
            p.setPen(QPen(QColor(130, 135, 145)))
            level_str = "APAGADO (0)"
        else:
            t_ref = self.sim.params.get_reference_temp(level)
            p.setPen(QPen(QColor(70, 210, 140)))
            level_str = f"Nivel {level} ({t_ref:.0f} °C)"

        p.drawText(QRectF(x + w - 180, y + 4, 170, 20), Qt.AlignmentFlag.AlignRight, level_str)

        # Mensaje de estado del microcontrolador
        p.setFont(QFont("Segoe UI", 9, QFont.Weight.DemiBold))
        if not status.is_safe:
            p.setPen(QPen(QColor(255, 60, 60)))
            p.drawText(QRectF(x + w - 210, y + 24, 200, 18), Qt.AlignmentFlag.AlignRight, status.display_state)
        elif self.sim.actuator.q_effective == 1:
            p.setPen(QPen(QColor(255, 130, 40)))
            p.drawText(QRectF(x + w - 180, y + 24, 170, 18), Qt.AlignmentFlag.AlignRight, "● CALENTANDO")
        elif enabled:
            p.setPen(QPen(QColor(100, 180, 255)))
            p.drawText(QRectF(x + w - 180, y + 24, 170, 18), Qt.AlignmentFlag.AlignRight, "○ MANTENIENDO")
        else:
            p.setPen(QPen(QColor(120, 125, 135)))
            p.drawText(QRectF(x + w - 180, y + 24, 170, 18), Qt.AlignmentFlag.AlignRight, "ZONA INACTIVA")

    def _draw_radiant_zone_and_pan(self, p: QPainter, cx: float, cy: float, r_outer: float) -> None:
        """Dibuja los 3 anillos concéntricos y la sartén superpuesta con incandescencia física."""
        # Proporción de diámetros según documento Bosch: 6", 8" y 11"
        # Normalizados respecto a 11 pulgadas:
        r11 = r_outer
        r8 = r_outer * (8.0 / 11.0)
        r6 = r_outer * (6.0 / 11.0)

        # 1. Base vitrocerámica circular de la zona
        p.setBrush(QBrush(QColor(15, 17, 20)))
        p.setPen(QPen(QColor(50, 55, 65), 1.5, Qt.PenStyle.DashLine))
        p.drawEllipse(QPointF(cx, cy), r11, r11)

        # 2. Anillo Exterior (11 pulgadas) - INACTIVO en AutoChef (Bosch desactiva el anillo exterior)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(60, 65, 75), 1.0, Qt.PenStyle.DotLine))
        p.drawEllipse(QPointF(cx, cy), r11, r11)
        # Leyenda de anillo 11" inactivo
        p.setFont(QFont("Segoe UI", 7))
        p.setPen(QPen(QColor(100, 105, 115)))
        p.drawText(int(cx - 38), int(cy - r11 + 12), "11\" (AutoChef OFF)")

        # 3. Anillos Interiores (8" y 6") - ACTIVOS en AutoChef
        glow = self.sim.actuator.glow_intensity  # Valor 0.0 a 1.0 con lag térmico
        is_heating = glow > 0.01

        # Resplandor radiante térmico (glow effect) si está calentando
        if is_heating:
            glow_grad = QRadialGradient(cx, cy, r8 * 1.05)
            # Rojo vivo resplandeciente central que se disipa hacia afuera
            red_intensity = int(255 * glow)
            orange_intensity = int(120 * glow)
            glow_grad.setColorAt(0.0, QColor(red_intensity, orange_intensity, 15, int(180 * glow)))
            glow_grad.setColorAt(0.65, QColor(red_intensity, int(60 * glow), 10, int(130 * glow)))
            glow_grad.setColorAt(0.95, QColor(180, 20, 5, int(60 * glow)))
            glow_grad.setColorAt(1.0, QColor(0, 0, 0, 0))
            p.setBrush(QBrush(glow_grad))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QPointF(cx, cy), r8 * 1.05, r8 * 1.05)

        # Anillo de 8 pulgadas
        p.setBrush(Qt.BrushStyle.NoBrush)
        pen_8 = QPen(
            QColor(int(255 * glow + 40 * (1 - glow)), int(80 * glow + 45 * (1 - glow)), int(15 * glow + 55 * (1 - glow))),
            3.0 if is_heating else 1.5,
            Qt.PenStyle.SolidLine
        )
        p.setPen(pen_8)
        p.drawEllipse(QPointF(cx, cy), r8, r8)

        # Anillo de 6 pulgadas
        pen_6 = QPen(
            QColor(int(255 * glow + 40 * (1 - glow)), int(120 * glow + 45 * (1 - glow)), int(25 * glow + 55 * (1 - glow))),
            3.5 if is_heating else 1.5,
            Qt.PenStyle.SolidLine
        )
        p.setPen(pen_6)
        p.drawEllipse(QPointF(cx, cy), r6, r6)

        # Líneas radiantes decorativas (simula espirales de la resistencia radiante)
        num_spokes = 12
        p.setPen(QPen(QColor(int(240 * glow + 35 * (1 - glow)), int(60 * glow + 40 * (1 - glow)), int(15 * glow + 45 * (1 - glow)), 120), 1.2))
        for i in range(num_spokes):
            angle = i * (2.0 * math.pi / num_spokes)
            x1 = cx + (r6 * 0.4) * math.cos(angle)
            y1 = cy + (r6 * 0.4) * math.sin(angle)
            x2 = cx + r8 * math.cos(angle)
            y2 = cy + r8 * math.sin(angle)
            p.drawLine(QPointF(x1, y1), QPointF(x2, y2))

        # 4. Sartén física (dibujada semi-translúcida encima para ver la resistencia debajo)
        r_pan = r8 * 0.88
        theta_o = self.sim.plant.temperature

        # Gradiente térmico según temperatura de la sartén θo:
        # 25 °C: Gris-azulado frío -> 100 °C: Ámbar suave -> 180 °C: Naranja cálido -> >220 °C: Rojo caliente
        pan_grad = QRadialGradient(cx - r_pan * 0.25, cy - r_pan * 0.25, r_pan * 1.2)
        color_pan_center, color_pan_rim = self._get_pan_colors(theta_o)
        pan_grad.setColorAt(0.0, color_pan_center)
        pan_grad.setColorAt(0.85, color_pan_rim)
        pan_grad.setColorAt(1.0, QColor(40, 42, 48, 220))

        p.setBrush(QBrush(pan_grad))
        p.setPen(QPen(QColor(70, 75, 85), 2.5))
        p.drawEllipse(QPointF(cx, cy), r_pan, r_pan)

        # Mango de la sartén (simulado saliendo hacia la izquierda)
        p.setBrush(QBrush(QColor(30, 32, 38)))
        p.setPen(QPen(QColor(60, 65, 75), 1.5))
        handle_w = 12
        handle_len = r_pan * 0.55
        p.drawRoundedRect(cx - r_pan - handle_len, cy - handle_w / 2, handle_len, handle_w, 4, 4)

        # Sensor térmico central (icono de termopar en contacto con la base)
        p.setBrush(QBrush(QColor(220, 225, 235)))
        p.setPen(QPen(QColor(180, 40, 40), 1.5))
        p.drawEllipse(QPointF(cx, cy), 5, 5)

        # 5. Lectura digital de temperatura en el centro de la sartén
        p.setPen(QPen(QColor(255, 255, 255, 240)))
        p.setFont(QFont("Segoe UI", 16, QFont.Weight.Bold))
        temp_str = f"{theta_o:.1f} °C"
        p.drawText(QRectF(cx - 65, cy - 24, 130, 28), Qt.AlignmentFlag.AlignCenter, temp_str)

        # Subetiqueta T_med (sensor)
        p.setFont(QFont("Segoe UI", 8, QFont.Weight.Normal))
        p.setPen(QPen(QColor(180, 215, 255)))
        t_med = self.sim.sensor.measured_temperature
        p.drawText(QRectF(cx - 65, cy + 6, 130, 16), Qt.AlignmentFlag.AlignCenter, f"Sensor: {t_med:.1f} °C")

    def _get_pan_colors(self, t: float) -> tuple[QColor, QColor]:
        """Calcula los colores del gradiente de la sartén según la temperatura real."""
        # Escala: 25 °C (frío) -> 180 °C (consigna AutoChef) -> 250 °C (límite)
        if t <= 25.0:
            return QColor(50, 65, 80, 190), QColor(30, 40, 50, 230)
        elif t < 100.0:
            f = (t - 25.0) / 75.0
            r = int(50 + f * 90)
            g = int(65 + f * 35)
            b = int(80 - f * 40)
            return QColor(r, g, b, 200), QColor(r - 20, g - 20, b - 15, 235)
        elif t < 180.0:
            f = (t - 100.0) / 80.0
            r = int(140 + f * 90)
            g = int(100 - f * 30)
            b = int(40 - f * 25)
            return QColor(r, g, b, 210), QColor(r - 35, g - 25, 15, 240)
        else:
            f = min(1.0, (t - 180.0) / 70.0)
            r = int(230 + f * 25)
            g = int(70 - f * 40)
            b = 15
            return QColor(r, g, b, 220), QColor(r - 40, 20, 10, 245)

    def _draw_thermometer(self, p: QPainter, x: float, y: float, w: float, h: float) -> None:
        """Dibuja el termómetro vertical con marcas de umbral (175, 180, 185 °C)."""
        p.setBrush(QBrush(QColor(14, 16, 19)))
        p.setPen(QPen(QColor(55, 60, 70), 1.0))
        p.drawRoundedRect(x, y, w, h, 4, 4)

        # Rango del termómetro: 0 a 250 °C
        t_max = 250.0
        t_curr = max(0.0, min(t_max, self.sim.plant.temperature))

        # Altura de la columna de mercurio
        fill_h = (t_curr / t_max) * (h - 8)
        bar_y = y + h - 4 - fill_h

        # Gradiente columna
        grad = QLinearGradient(x, y + h, x, y)
        grad.setColorAt(0.0, QColor(60, 130, 240))
        grad.setColorAt(0.6, QColor(245, 150, 30))
        grad.setColorAt(1.0, QColor(240, 40, 40))

        p.setBrush(QBrush(grad))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(x + 3, bar_y, w - 6, fill_h, 2, 2)

        # Marcas de histéresis según nivel activo (por defecto Nivel 5: 175, 180, 185 °C)
        level = self.sim.controller.current_level
        t_on, t_ref, t_off = self.sim.params.get_switching_thresholds_temp(level)
        for t_mark, color in [
            (t_on, QColor(70, 210, 120)),
            (t_ref, QColor(255, 255, 255)),
            (t_off, QColor(255, 90, 70))
        ]:
            y_mark = y + h - 4 - (t_mark / t_max) * (h - 8)
            p.setPen(QPen(color, 1.2))
            p.drawLine(int(x - 2), int(y_mark), int(x + w + 2), int(y_mark))

    def _draw_relay_indicator(self, p: QPainter, x: float, y: float, w: float, h: float) -> None:
        """Dibuja el interruptor mecánico del relé, LED de estado y conmutaciones."""
        p.setBrush(QBrush(QColor(28, 32, 38)))
        p.setPen(QPen(QColor(55, 60, 70), 1.0))
        p.drawRoundedRect(x, y, w, h, 6, 6)

        q_eff = self.sim.actuator.q_effective
        switches = self.sim.actuator.relay_switch_count

        # LED indicador
        led_color = QColor(40, 230, 90) if q_eff == 1 else QColor(220, 45, 45)
        p.setBrush(QBrush(led_color))
        p.setPen(QPen(QColor(255, 255, 255, 180), 1.0))
        p.drawEllipse(QPointF(x + 18, y + 26), 8, 8)

        # Texto estado
        p.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        p.setPen(QPen(QColor(240, 240, 245)))
        state_str = "RELÉ: ON (CERRADO)" if q_eff == 1 else "RELÉ: OFF (ABIERTO)"
        p.drawText(int(x + 36), int(y + 24), state_str)

        # Contador de maniobras del actuador
        p.setFont(QFont("Segoe UI", 8))
        p.setPen(QPen(QColor(160, 170, 185)))
        p.drawText(int(x + 36), int(y + 42), f"Maniobras: {switches} conmutaciones")

        # Diagrama de contacto eléctrico esquemático a la derecha
        self._draw_relay_schematic(p, x + w - 75, y + 14, 60, 30, q_eff == 1)

    def _draw_relay_schematic(self, p: QPainter, x: float, y: float, w: float, h: float, closed: bool) -> None:
        """Esquema de contacto de relé (abierto o cerrado)."""
        p.setPen(QPen(QColor(190, 200, 215), 1.8))
        # Terminal izquierdo
        p.drawLine(int(x), int(y + h / 2), int(x + 15), int(y + h / 2))
        p.drawEllipse(QPointF(x + 15, y + h / 2), 2.5, 2.5)

        # Terminal derecho
        p.drawLine(int(x + w - 15), int(y + h / 2), int(x + w), int(y + h / 2))
        p.drawEllipse(QPointF(x + w - 15, y + h / 2), 2.5, 2.5)

        # Cuchilla de contacto móvil
        if closed:
            p.setPen(QPen(QColor(40, 230, 90), 2.0))
            p.drawLine(int(x + 15), int(y + h / 2), int(x + w - 15), int(y + h / 2))
        else:
            p.setPen(QPen(QColor(230, 60, 60), 2.0))
            p.drawLine(int(x + 15), int(y + h / 2), int(x + w - 18), int(y + h / 2 - 12))

    def _draw_power_meter(self, p: QPainter, x: float, y: float, w: float, h: float) -> None:
        """Barra de potencia entregada P(t) y ciclo de trabajo medio móvil."""
        p.setBrush(QBrush(QColor(28, 32, 38)))
        p.setPen(QPen(QColor(55, 60, 70), 1.0))
        p.drawRoundedRect(x, y, w, h, 6, 6)

        p_deliv = self.sim.actuator.power_delivered
        p_max_curr = self.sim.actuator.max_available_power
        p_bar_max = max(self.sim.params.P_ON, p_max_curr)
        per_curr = self.sim.disturbances.current_Per

        # Etiquetas numéricas
        p.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        p.setPen(QPen(QColor(210, 215, 225)))
        p.drawText(int(x + 8), int(y + 16), f"P: {p_deliv:.0f}/{p_max_curr:.0f} W | Per: {per_curr:.0f} W")

        # Ciclo de trabajo medio
        duty = self.sim.metrics.get_live_metrics_snapshot(
            current_time=self.sim.t_sim,
            theta_o=self.sim.plant.temperature,
            T_med=self.sim.sensor.measured_temperature,
            f_cont=self.sim.sensor.continuous_voltage,
            f_samp=self.sim.sensor.sampled_voltage,
            e=self.sim.controller.e_k,
            q=self.sim.actuator.q_effective,
            P=p_deliv,
            Per=self.sim.disturbances.current_Per,
            V_red=self.sim.params.V_red,
            energy_joules=self.sim.actuator.energy_joules,
            total_switches=self.sim.actuator.relay_switch_count,
            display_state=self.sim.safety.status.display_state,
            current_level=self.sim.controller.current_level
        ).duty_cycle

        p.setFont(QFont("Segoe UI", 8))
        p.setPen(QPen(QColor(160, 170, 185)))
        p.drawText(QRectF(x + w - 140, y + 4, 130, 16), Qt.AlignmentFlag.AlignRight, f"Ciclo d: {duty:.1%}")

        # Barra horizontal de potencia
        bar_x = x + 8
        bar_y = y + 24
        bar_w = w - 16
        bar_h = 16

        p.setBrush(QBrush(QColor(14, 16, 20)))
        p.setPen(QPen(QColor(50, 55, 65), 1.0))
        p.drawRoundedRect(bar_x, bar_y, bar_w, bar_h, 3, 3)

        frac = max(0.0, min(1.0, p_deliv / p_bar_max)) if p_bar_max > 0 else 0.0
        if frac > 0:
            p_grad = QLinearGradient(bar_x, bar_y, bar_x + bar_w, bar_y)
            p_grad.setColorAt(0.0, QColor(240, 120, 20))
            p_grad.setColorAt(1.0, QColor(255, 60, 40))
            p.setBrush(QBrush(p_grad))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(bar_x + 1, bar_y + 1, (bar_w - 2) * frac, bar_h - 2, 2, 2)

    def _draw_status_badges(self, p: QPainter, x: float, y: float, w: float, h: float) -> None:
        """Insignias visuales de las 3 perturbaciones externas y fallas activas."""
        per = self.sim.disturbances.current_Per
        imp_active = self.sim.disturbances.is_impulse_active(self.sim.t_sim)
        air_active = self.sim.disturbances.air_step_active
        v_changed = abs(self.sim.params.V_red - self.sim.params.V_nom) > 0.5
        status = self.sim.safety.status

        badge_rect = QRectF(x, y, w, h)
        p.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))

        if not status.is_safe:
            p.setBrush(QBrush(QColor(180, 25, 25, 230)))
            p.setPen(QPen(QColor(255, 90, 90), 1.5))
            p.drawRoundedRect(badge_rect, 4, 4)
            p.setPen(QPen(QColor(255, 255, 255)))
            p.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, f"⚠ SEGURIDAD DISPARADA: {status.error_message}")
            return

        active_tags = []
        if imp_active:
            m_g = self.sim.disturbances.food_mass_g
            p_imp = self.sim.disturbances.current_impulse_Per
            rem_p1 = self.sim.disturbances.get_impulse_remaining_s(self.sim.t_sim)
            active_tags.append(f"🥩 Alimento {m_g:.0f}g ({p_imp:.0f} W, {rem_p1:.0f}s)")
        if air_active:
            rem_p2 = self.sim.disturbances.get_air_remaining_s(self.sim.t_sim)
            rem_txt = f", {rem_p2:.0f}s" if rem_p2 is not None else ""
            active_tags.append(f"💨 Aire {self.sim.disturbances.air_step_watts:.0f} W{rem_txt}")
        if self.sim.disturbances.custom_step_watts > 1.0:
            active_tags.append(f"Carga {self.sim.disturbances.custom_step_watts:.0f} W")
        if v_changed:
            p_max = self.sim.actuator.max_available_power
            rem_p3 = self.sim.disturbances.get_voltage_remaining_s(self.sim.t_sim)
            rem_txt = f", {rem_p3:.0f}s" if rem_p3 is not None else ""
            active_tags.append(f"⚡ Red {self.sim.params.V_red:.0f} V ({p_max:.0f} W{rem_txt})")

        if active_tags:
            bg = QColor(20, 80, 110, 230) if per > 10.0 else QColor(110, 75, 15, 230)
            bd = QColor(40, 170, 220) if per > 10.0 else QColor(235, 185, 50)
            p.setBrush(QBrush(bg))
            p.setPen(QPen(bd, 1.5))
            p.drawRoundedRect(badge_rect, 4, 4)
            p.setPen(QPen(QColor(245, 250, 255)))
            p.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, " | ".join(active_tags) + f" (Per={per:.0f} W)")
        else:
            p.setBrush(QBrush(QColor(20, 24, 28)))
            p.setPen(QPen(QColor(45, 50, 58), 1.0))
            p.drawRoundedRect(badge_rect, 4, 4)
            p.setPen(QPen(QColor(110, 120, 135)))
            p.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, "ESTADO: Operación nominal AutoChef (Banda 175–185 °C)")

