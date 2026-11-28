"""
Panel de Gráficos en Tiempo Real (pyqtgraph).

6 gráficos temporales sincronizados a ancho completo con eje temporal compartido [s]:
1. Temperatura [°C]: θo(t) real, T_med(t) con retardo 8 s, consigna T_ref y banda 175–185 °C.
2. Tensiones del lazo [V]: θi, f(t) continua, f[k] muestreada y banda 0.875–0.925 V.
3. Error de actuación e(t) [V]: e = θi - f y banda ±0.025 V del controlador con histéresis.
4. Orden de control q(t) {0, 1}: estado binario del relé electromecánico.
5. Potencia [W]: P_actuador(t) y P_neta = P - Per.
6. Perturbaciones Per(t) [W]: impulso de alimento, escalón de aire/campana y carga extra.
"""

from __future__ import annotations
from typing import Optional
import numpy as np
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QComboBox,
    QPushButton, QLabel
)
from PySide6.QtCore import Qt
import pyqtgraph as pg

from ..autochef.simulator import AutoChefSimulator


class PlotsPanel(QWidget):
    """
    Panel contenedor de gráficos temporales sincronizados a ancho completo.
    """

    def __init__(self, simulator: AutoChefSimulator, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.sim = simulator
        self.paused_view: bool = False
        self.window_duration: Optional[float] = 600.0  # Últimos 600 s por defecto

        # Configuración estética global de pyqtgraph
        pg.setConfigOptions(antialias=True, background="#111317", foreground="#C5CBD5")

        self._setup_ui()

    def _setup_ui(self) -> None:
        """Construye la barra de herramientas y el lienzo de gráficos temporales."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(4)

        # Barra de herramientas superior de gráficos
        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)

        lbl_win = QLabel("Ventana de tiempo:")
        lbl_win.setStyleSheet("color: #E0E5ED; font-weight: bold; font-size: 11px;")
        toolbar.addWidget(lbl_win)

        self.combo_window = QComboBox()
        self.combo_window.addItems(["Últimos 300 s", "Últimos 600 s", "Últimos 1200 s", "Toda la historia"])
        self.combo_window.setCurrentIndex(1)
        self.combo_window.currentIndexChanged.connect(self._on_window_changed)
        self.combo_window.setStyleSheet("background-color: #232730; color: #FFFFFF; padding: 3px 8px; border-radius: 4px;")
        toolbar.addWidget(self.combo_window)

        self.btn_pause_view = QPushButton("Congelar gráficos")
        self.btn_pause_view.setCheckable(True)
        self.btn_pause_view.toggled.connect(self._on_toggle_pause_view)
        self.btn_pause_view.setStyleSheet("background-color: #2D3340; color: #E0E5ED; padding: 4px 10px; border-radius: 4px; font-size: 11px;")
        toolbar.addWidget(self.btn_pause_view)

        toolbar.addStretch()

        self.lbl_cursor_info = QLabel("θo = - °C | f = - V | e = - V | q = - | P = - W | Per = - W")
        self.lbl_cursor_info.setStyleSheet("color: #B8C4D4; font-size: 11px; font-family: monospace; font-weight: bold;")
        toolbar.addWidget(self.lbl_cursor_info)

        layout.addLayout(toolbar)

        # Widget de gráficos temporales a ancho completo (sin diagrama de ciclo límite)
        self.win_temporal = pg.GraphicsLayoutWidget()
        layout.addWidget(self.win_temporal)

        # Inicializar los 6 plots temporales sincronizados
        self._init_temporal_plots()

    @staticmethod
    def _configure_axis_style(plot_item: pg.PlotItem, left_label: str, show_bottom: bool = False) -> None:
        """Aplica estilo uniforme, sin prefijos SI confusos (mV/kW/ks) y sin zoom Y accidental."""
        plot_item.showGrid(x=True, y=True, alpha=0.28)
        plot_item.setMouseEnabled(x=True, y=False)
        plot_item.hideButtons()

        left_axis = plot_item.getAxis("left")
        left_axis.enableAutoSIPrefix(False)
        left_axis.setWidth(62)
        left_axis.setStyle(tickFont=pg.QtGui.QFont("Segoe UI", 8))
        plot_item.setLabel("left", left_label, **{"color": "#C5CBD5", "font-size": "9pt"})

        bottom_axis = plot_item.getAxis("bottom")
        bottom_axis.enableAutoSIPrefix(False)
        bottom_axis.setStyle(tickFont=pg.QtGui.QFont("Segoe UI", 8))
        if show_bottom:
            plot_item.setLabel("bottom", "Tiempo simulado [s]", **{"color": "#C5CBD5", "font-size": "9pt"})
        else:
            bottom_axis.setStyle(showValues=False)
            bottom_axis.setHeight(6)

    def _init_temporal_plots(self) -> None:
        """Crea los 6 gráficos sincronizados con eje temporal común en segundos [s]."""
        ci = self.win_temporal.ci
        ci.layout.setContentsMargins(4, 2, 8, 2)
        ci.layout.setVerticalSpacing(4)

        # ---------------- PLOT 1: TEMPERATURA [°C] ----------------
        self.p_temp = self.win_temporal.addPlot(row=0, col=0)
        self._configure_axis_style(self.p_temp, "Temp. [°C]", show_bottom=False)
        self.p_temp.setTitle(
            "Temperatura θo(t) vs Sensor f/Kh [°C] — Banda de histéresis 175–185 °C",
            color="#FFFFFF", size="9.5pt"
        )
        leg_temp = self.p_temp.addLegend(offset=(8, 2), labelTextSize="8pt", colCount=4)
        leg_temp.setBrush(pg.mkBrush(17, 19, 23, 185))

        self.band_regimen = pg.LinearRegionItem(
            [175.0, 185.0], orientation=pg.LinearRegionItem.Horizontal,
            brush=pg.mkBrush(40, 160, 60, 32), movable=False
        )
        self.p_temp.addItem(self.band_regimen)

        self.line_on_temp = pg.InfiniteLine(pos=175.0, angle=0, pen=pg.mkPen("#FF9933", width=1, style=Qt.PenStyle.DashLine))
        self.line_off_temp = pg.InfiniteLine(pos=185.0, angle=0, pen=pg.mkPen("#FF5533", width=1, style=Qt.PenStyle.DashLine))
        self.p_temp.addItem(self.line_on_temp)
        self.p_temp.addItem(self.line_off_temp)

        self.curve_temp_ref_run = self.p_temp.plot(pen=pg.mkPen("#667085", width=1.2, style=Qt.PenStyle.DotLine), name="Ref. guardada")
        self.curve_t_ref = self.p_temp.plot(pen=pg.mkPen("#FFFFFF", width=1.3, style=Qt.PenStyle.DotLine), name="Consigna")
        self.curve_t_med = self.p_temp.plot(pen=pg.mkPen("#44AAFF", width=1.5, style=Qt.PenStyle.DashLine), name="Sensor (τs=8s)")
        self.curve_theta_o = self.p_temp.plot(pen=pg.mkPen("#FF3333", width=2.0), name="θo real")

        # ---------------- PLOT 2: TENSIONES DEL LAZO [V] ----------------
        self.p_volt = self.win_temporal.addPlot(row=1, col=0)
        self._configure_axis_style(self.p_volt, "Tensión [V]", show_bottom=False)
        self.p_volt.setTitle(
            "Realimentación f(t) y Referencia θi [V] — Umbrales 0.875–0.925 V",
            color="#D6DCE5", size="9pt"
        )
        self.p_volt.setXLink(self.p_temp)
        leg_volt = self.p_volt.addLegend(offset=(8, 2), labelTextSize="8pt", colCount=3)
        leg_volt.setBrush(pg.mkBrush(17, 19, 23, 185))

        self.band_volt = pg.LinearRegionItem(
            [0.875, 0.925], orientation=pg.LinearRegionItem.Horizontal,
            brush=pg.mkBrush(40, 160, 60, 26), movable=False
        )
        self.p_volt.addItem(self.band_volt)

        self.line_on_v = pg.InfiniteLine(pos=0.875, angle=0, pen=pg.mkPen("#22CC66", width=1, style=Qt.PenStyle.DashLine))
        self.line_off_v = pg.InfiniteLine(pos=0.925, angle=0, pen=pg.mkPen("#EE4444", width=1, style=Qt.PenStyle.DashLine))
        self.p_volt.addItem(self.line_on_v)
        self.p_volt.addItem(self.line_off_v)

        self.curve_theta_i = self.p_volt.plot(pen=pg.mkPen("#E0E5ED", width=1.3, style=Qt.PenStyle.DotLine), name="θi Ref [V]")
        self.curve_f_cont = self.p_volt.plot(pen=pg.mkPen("#00CCFF", width=1.8), name="f(t) cont [V]")
        self.curve_f_samp = self.p_volt.plot(pen=pg.mkPen("#FFDD44", width=1.0), stepMode="right", name="f[k] SCAN")

        # ---------------- PLOT 3: ERROR DE ACTUACIÓN [V] ----------------
        self.p_error = self.win_temporal.addPlot(row=2, col=0)
        self._configure_axis_style(self.p_error, "Error e [V]", show_bottom=False)
        self.p_error.setTitle(
            "Error de Actuación e(t) = θi − f(t) [V] — Banda ±0.025 V",
            color="#D6DCE5", size="9pt"
        )
        self.p_error.setXLink(self.p_temp)
        leg_err = self.p_error.addLegend(offset=(8, 2), labelTextSize="8pt", colCount=2)
        leg_err.setBrush(pg.mkBrush(17, 19, 23, 185))

        self.band_err = pg.LinearRegionItem(
            [-0.025, 0.025], orientation=pg.LinearRegionItem.Horizontal,
            brush=pg.mkBrush(255, 165, 0, 22), movable=False
        )
        self.p_error.addItem(self.band_err)

        self.line_err_pos = pg.InfiniteLine(pos=+0.025, angle=0, pen=pg.mkPen("#FF9900", width=1, style=Qt.PenStyle.DashLine))
        self.line_err_neg = pg.InfiniteLine(pos=-0.025, angle=0, pen=pg.mkPen("#FF9900", width=1, style=Qt.PenStyle.DashLine))
        self.line_err_zero = pg.InfiniteLine(pos=0.0, angle=0, pen=pg.mkPen("#6B7280", width=1, style=Qt.PenStyle.DotLine))
        self.p_error.addItem(self.line_err_pos)
        self.p_error.addItem(self.line_err_neg)
        self.p_error.addItem(self.line_err_zero)

        self.curve_error = self.p_error.plot(pen=pg.mkPen("#33EE77", width=1.8), name="e(t) [V]")

        # ---------------- PLOT 4: ORDEN DE CONTROL q(t) ----------------
        self.p_q = self.win_temporal.addPlot(row=3, col=0)
        self._configure_axis_style(self.p_q, "Relé q [0/1]", show_bottom=False)
        self.p_q.getAxis("left").setTicks([[(0, "0"), (1, "1")]])
        self.p_q.setYRange(-0.12, 1.22, padding=0)
        self.p_q.setXLink(self.p_temp)

        self.curve_q = self.p_q.plot(
            pen=pg.mkPen("#FFAA33", width=1.8), stepMode="right", fillLevel=0,
            brush=pg.mkBrush(255, 120, 30, 70), name="q(t) {0,1}"
        )

        # ---------------- PLOT 5: POTENCIA DEL ACTUADOR [W] ----------------
        self.p_power = self.win_temporal.addPlot(row=4, col=0)
        self._configure_axis_style(self.p_power, "Potencia [W]", show_bottom=False)
        self.p_power.setXLink(self.p_temp)
        leg_pow = self.p_power.addLegend(offset=(8, 2), labelTextSize="8pt", colCount=2)
        leg_pow.setBrush(pg.mkBrush(17, 19, 23, 185))

        self.curve_p_deliv = self.p_power.plot(
            pen=pg.mkPen("#FF4444", width=1.5), stepMode="right", fillLevel=0,
            brush=pg.mkBrush(240, 50, 40, 45), name="P_actuador [W]"
        )
        self.curve_p_net = self.p_power.plot(
            pen=pg.mkPen("#FFAA00", width=1.2, style=Qt.PenStyle.DashLine),
            stepMode="right", name="P_neta [W]"
        )

        # ---------------- PLOT 6: PERTURBACIONES Per(t) [W] (DEDICADO) ----------------
        self.p_disturb = self.win_temporal.addPlot(row=5, col=0)
        self._configure_axis_style(self.p_disturb, "Per [W]", show_bottom=True)
        self.p_disturb.setXLink(self.p_temp)
        self.p_disturb.setYRange(-150.0, 4200.0, padding=0.04)
        self.p_disturb.setTitle("Perturbaciones Térmicas Per(t) [W] — Sistema en calma (0 W)", color="#9AA5B8", size="9pt")
        leg_dist = self.p_disturb.addLegend(offset=(8, 2), labelTextSize="8pt", colCount=1)
        leg_dist.setBrush(pg.mkBrush(17, 19, 23, 185))

        self.line_p1_ref = pg.InfiniteLine(
            pos=3678.0, angle=0,
            pen=pg.mkPen("#00E5FF", width=1.0, style=Qt.PenStyle.DashLine),
            label="P1: 18,1g (3678 W)",
            labelOpts={"position": 0.90, "color": "#00E5FF", "fill": (0, 30, 45, 180)}
        )
        self.line_p2_ref = pg.InfiniteLine(
            pos=400.0, angle=0,
            pen=pg.mkPen("#FF9900", width=1.0, style=Qt.PenStyle.DashLine),
            label="P2: h=50 (400 W)",
            labelOpts={"position": 0.72, "color": "#FF9900", "fill": (45, 30, 0, 180)}
        )
        self.p_disturb.addItem(self.line_p1_ref)
        self.p_disturb.addItem(self.line_p2_ref)

        self.curve_per = self.p_disturb.plot(
            pen=pg.mkPen("#00E5FF", width=2.0), stepMode="right", fillLevel=0,
            brush=pg.mkBrush(0, 229, 255, 70), name="Per(t) [W]"
        )

        # Proporciones verticales balanceadas para dar buena lectura a los 6 gráficos
        for row_idx, stretch in enumerate([24, 18, 18, 10, 14, 16]):
            ci.layout.setRowStretchFactor(row_idx, stretch)

    def _on_window_changed(self, index: int) -> None:
        """Modifica la ventana de tiempo visualizada."""
        if index == 0:
            self.window_duration = 300.0
        elif index == 1:
            self.window_duration = 600.0
        elif index == 2:
            self.window_duration = 1200.0
        else:
            self.window_duration = None  # Toda la historia

    def _on_toggle_pause_view(self, checked: bool) -> None:
        """Congela o reanuda la actualización gráfica de los plots."""
        self.paused_view = checked
        if checked:
            self.btn_pause_view.setText("Reanudar gráficos")
            self.btn_pause_view.setStyleSheet("background-color: #B53030; color: #FFFFFF; padding: 4px 10px; border-radius: 4px; font-weight: bold;")
        else:
            self.btn_pause_view.setText("Congelar gráficos")
            self.btn_pause_view.setStyleSheet("background-color: #2D3340; color: #E0E5ED; padding: 4px 10px; border-radius: 4px;")

    def update_plots(self) -> None:
        """
        Actualiza todos los gráficos por lotes (vectorizado) a partir
        de los buffers NumPy del simulador. Llamado a >= 30 FPS.
        """
        if self.paused_view:
            return

        data = self.sim.get_history_arrays(self.window_duration)
        t = data["t"]
        n_points = len(t)
        if n_points < 2:
            return

        theta_o = data["theta_o"]
        T_med = data["T_measured"]
        T_ref = data["T_ref"]
        theta_i = data["theta_i"]
        f_cont = data["f_cont"]
        f_samp = data["f_samp"]
        e = data["e"]
        q = data["q"]
        P = data["P"]
        Per = data["Per"]
        P_net = data["P_net"]

        # Submuestreo adaptativo si hay demasiados puntos para mantener 60 FPS
        step = 1
        if n_points > 12000:
            step = 3
        elif n_points > 6000:
            step = 2

        t_sub = t[::step]
        th_sub = theta_o[::step]
        tm_sub = T_med[::step]
        tr_sub = T_ref[::step]
        ti_sub = theta_i[::step]
        fc_sub = f_cont[::step]
        fs_sub = f_samp[::step]
        e_sub = e[::step]
        q_sub = q[::step].astype(np.float64)
        p_sub = P[::step]
        pnet_sub = P_net[::step]
        per_sub = Per[::step]

        # Sincronizar ventana X en todos los gráficos (enlazados a p_temp)
        t_start = float(t_sub[0])
        t_end = float(t_sub[-1])
        if t_end > t_start:
            self.p_temp.setXRange(t_start, t_end, padding=0.01)

        # ---------------- 1. GRÁFICO DE TEMPERATURA ----------------
        self.curve_theta_o.setData(t_sub, th_sub)
        self.curve_t_med.setData(t_sub, tm_sub)
        self.curve_t_ref.setData(t_sub, tr_sub)

        level = self.sim.controller.current_level
        t_on, _, t_off = self.sim.params.get_switching_thresholds_temp(level)
        self.line_on_temp.setValue(t_on)
        self.line_off_temp.setValue(t_off)
        self.band_regimen.setRegion([t_on, t_off])

        t_ymin = min(float(np.min(th_sub)), float(np.min(tm_sub)), t_on)
        t_ymax = max(float(np.max(th_sub)), float(np.max(tm_sub)), t_off)
        t_pad = max(3.5, (t_ymax - t_ymin) * 0.16)
        self.p_temp.setYRange(t_ymin - t_pad, t_ymax + t_pad, padding=0)

        safety_st = self.sim.safety.status
        if not safety_st.is_safe:
            self.p_temp.setTitle(
                f"⚠ FALLA [{safety_st.error_code}]: {safety_st.error_message} — Apagado de protección (q = 0)",
                color="#FF5555", size="9.5pt"
            )
        else:
            self.p_temp.setTitle(
                f"Temperatura θo(t) vs Sensor f/Kh [°C] — Banda de histéresis {t_on:.0f}–{t_off:.0f} °C",
                color="#FFFFFF", size="9.5pt"
            )

        if self.sim.reference_run_data is not None:
            ref_t = self.sim.reference_run_data["t"]
            ref_theta = self.sim.reference_run_data["theta_o"]
            self.curve_temp_ref_run.setData(ref_t[::step], ref_theta[::step])
        else:
            self.curve_temp_ref_run.clear()

        # ---------------- 2. GRÁFICO DE TENSIONES [V] ----------------
        self.curve_theta_i.setData(t_sub, ti_sub)
        self.curve_f_cont.setData(t_sub, fc_sub)
        self.curve_f_samp.setData(t_sub, fs_sub)
        f_on_v, _, f_off_v = self.sim.params.get_switching_thresholds_v(level)
        self.line_on_v.setValue(f_on_v)
        self.line_off_v.setValue(f_off_v)
        self.band_volt.setRegion([f_on_v, f_off_v])
        self.p_volt.setTitle(
            f"Realimentación f(t) y Referencia θi [V] — Banda {f_on_v:.3f}–{f_off_v:.3f} V",
            color="#D6DCE5", size="9pt"
        )

        # Auto-encuadre Y para que f(t) y los umbrales nunca se salgan ni se recorten
        v_ymin = min(float(np.min(fc_sub)), float(np.min(ti_sub)), f_on_v)
        v_ymax = max(float(np.max(fc_sub)), float(np.max(ti_sub)), f_off_v)
        v_pad = max(0.018, (v_ymax - v_ymin) * 0.22)
        self.p_volt.setYRange(v_ymin - v_pad, v_ymax + v_pad, padding=0)

        # ---------------- 3. GRÁFICO DE ERROR DE ACTUACIÓN e(t) [V] ----------------
        self.curve_error.setData(t_sub, e_sub)
        e_band = self.sim.params.hysteresis_half_width_v
        self.line_err_pos.setValue(+e_band)
        self.line_err_neg.setValue(-e_band)
        self.band_err.setRegion([-e_band, +e_band])
        self.p_error.setTitle(
            f"Error de Actuación e(t) = θi − f(t) [V] — Banda ±{e_band:.3f} V",
            color="#D6DCE5", size="9pt"
        )

        # Auto-encuadre Y para que el error siempre sea visible alrededor de ±e_band
        e_ymin = min(float(np.min(e_sub)), -e_band)
        e_ymax = max(float(np.max(e_sub)), +e_band)
        e_pad = max(0.010, (e_ymax - e_ymin) * 0.22)
        self.p_error.setYRange(e_ymin - e_pad, e_ymax + e_pad, padding=0)

        # ---------------- 4. GRÁFICO DE ORDEN DE CONTROL q(t) ----------------
        self.curve_q.setData(t_sub, q_sub)
        self.p_q.setYRange(-0.12, 1.22, padding=0)

        # ---------------- 5. GRÁFICO DE POTENCIA [W] ----------------
        self.curve_p_deliv.setData(t_sub, p_sub)
        self.curve_p_net.setData(t_sub, pnet_sub)
        p_ymin = min(0.0, float(np.min(pnet_sub)))
        p_ymax = max(2400.0, float(np.max(p_sub)) * 1.10)
        p_pad = max(150.0, (p_ymax - p_ymin) * 0.08)
        self.p_power.setYRange(p_ymin - p_pad, p_ymax + p_pad, padding=0)

        # ---------------- 6. GRÁFICO DE PERTURBACIONES Per(t) [W] ----------------
        self.curve_per.setData(t_sub, per_sub)
        cfg_p1 = self.sim.disturbances.food_power_w
        cfg_p2 = self.sim.disturbances.air_step_watts
        self.line_p1_ref.setValue(cfg_p1)
        self.line_p2_ref.setValue(cfg_p2)
        if hasattr(self.line_p1_ref, "label") and self.line_p1_ref.label is not None:
            self.line_p1_ref.label.setFormat(f"P1: {self.sim.disturbances.food_mass_g:.0f}g ({cfg_p1:.0f} W)")
        if hasattr(self.line_p2_ref, "label") and self.line_p2_ref.label is not None:
            self.line_p2_ref.label.setFormat(f"P2: h={self.sim.disturbances.air_convection_h:.0f} ({cfg_p2:.0f} W)")
        max_per_vis = float(np.max(per_sub)) if len(per_sub) > 0 else 0.0
        y_top = max(4200.0, cfg_p1 * 1.15, max_per_vis * 1.15)
        self.p_disturb.setYRange(-150.0, y_top, padding=0.04)

        last_per = float(Per[-1]) if n_points > 0 else 0.0
        imp_active = self.sim.disturbances.is_impulse_active(self.sim.t_sim)
        if not safety_st.is_safe:
            self.p_disturb.setTitle(
                f"⚠ PROTECCIÓN ACTIVADA ({safety_st.error_code}): {safety_st.error_message}",
                color="#FF6B6B", size="9.5pt"
            )
        elif imp_active:
            m_g = self.sim.disturbances.food_mass_g
            dur_s = self.sim.disturbances.food_duration_s
            self.p_disturb.setTitle(
                f"⚡ ¡PERTURBACIÓN DISPARADA! P1: Alimento {m_g:.0f} g / {dur_s:.0f} s ({last_per:.0f} W)",
                color="#00FFFF", size="9.5pt"
            )
        elif self.sim.disturbances.air_step_active:
            h_v = self.sim.disturbances.air_convection_h
            self.p_disturb.setTitle(
                f"💨 ¡PERTURBACIÓN DISPARADA! P2: Aire h={h_v:.0f} W/m²°C ({last_per:.0f} W)",
                color="#FFAA00", size="9.5pt"
            )
        elif last_per > 0.0:
            self.p_disturb.setTitle(
                f"⚡ ¡PERTURBACIÓN DISPARADA! Carga térmica externa ({last_per:.0f} W)",
                color="#FF5555", size="9.5pt"
            )
        elif self.sim.disturbances.voltage_sag_active:
            self.p_disturb.setTitle(
                f"⚡ ¡PERTURBACIÓN EN ACTUADOR! P3: Red {self.sim.params.V_red:.0f} V (P_max = {self.sim.actuator.max_available_power:.0f} W)",
                color="#E57373", size="9.5pt"
            )
        else:
            self.p_disturb.setTitle(
                "Perturbaciones Térmicas Per(t) [W] — Sistema en calma (Per = 0 W)",
                color="#9AA5B8", size="9pt"
            )

        # Actualizar etiqueta en vivo con todas las variables exigidas (θo [°C], f [V], e [V], q [0/1], P [W], Per [W])
        self.lbl_cursor_info.setText(
            f"t = {t[-1]:.1f} s | θo = {theta_o[-1]:.1f} °C | f = {f_cont[-1]:.3f} V | "
            f"e = {e[-1]:+.4f} V | q = {q[-1]} | P = {P[-1]:.0f} W | Per = {Per[-1]:.0f} W"
        )
