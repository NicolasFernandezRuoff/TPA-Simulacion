"""
Panel de Verificación Automática en Vivo (PASS / FAIL) y Métricas Numéricas (v2).

Evalúa y visualiza con semáforos de colores los 6 criterios de diseño del Trabajo Práctico:
1. Arranque (25 °C -> 175 °C en t <= 300 s / 5 min)
2. Régimen permanente (banda unificada 175–185 °C / 0.875–0.925 V)
3. Perturbación (impulso 3678 W / escalón 400 W / caída tensión -10% a 1782 W)
4. Histéresis (umbrales 0.875 V y 0.925 V, maniobras y período)
5. Error en estado estable (oscilación ±0.025 V alrededor de 0.900 V)
6. Cambio de nivel (enfriamiento pasivo q = 0)

Tabla completa de métricas en tiempo real: θo [°C], f [V], e [V], q [0/1], P [W] y Per [W].
"""

from __future__ import annotations
from typing import Optional, List
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox,
    QLabel, QTableWidget, QTableWidgetItem, QHeaderView, QFrame,
    QScrollArea
)
from PySide6.QtCore import Qt
from ..autochef.simulator import AutoChefSimulator
from ..autochef.metrics import CriterionStatus, CriterionResult


class VerificationPanel(QWidget):
    """
    Panel de evaluación y visualización de criterios didácticos y métricas de desempeño.
    """

    def __init__(self, simulator: AutoChefSimulator, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.sim = simulator
        self._setup_ui()

    def _setup_ui(self) -> None:
        """Construye las tarjetas de semáforos y la tabla de métricas en vivo."""
        self.setStyleSheet("""
            QWidget#VerificationContainer, QScrollArea { background-color: #111317; color: #E0E5ED; }
            QGroupBox {
                font-weight: bold; color: #E0E5ED; font-size: 11px;
                border: 1px solid #2B303C; border-radius: 6px; margin-top: 8px; padding-top: 10px;
            }
            QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0 4px; }
        """)
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(6, 6, 6, 6)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        container = QWidget()
        container.setObjectName("VerificationContainer")
        vbox = QVBoxLayout(container)
        vbox.setSpacing(10)
        vbox.setContentsMargins(4, 4, 4, 4)

        # 1. Grupo de Semáforos de Criterios PASS / FAIL
        vbox.addWidget(self._create_criteria_cards_group())

        # 2. Grupo de Métricas de Ingeniería en Tiempo Real
        vbox.addWidget(self._create_metrics_table_group())

        vbox.addStretch()
        scroll.setWidget(container)
        main_layout.addWidget(scroll)

    def _create_criteria_cards_group(self) -> QGroupBox:
        """Tarjetas visuales con semáforos de los 6 criterios."""
        grp = QGroupBox("Verificación Automática de Criterios de Diseño (TPA - UTN FRBA)")
        grp.setStyleSheet("QGroupBox { font-weight: bold; color: #E0E5ED; font-size: 11px; }")
        grid = QGridLayout(grp)
        grid.setSpacing(8)

        self.criteria_widgets = {}
        criteria_names = [
            "1. Arranque",
            "2. Régimen permanente",
            "3. Perturbación",
            "4. Histéresis",
            "5. Error est. estable",
            "6. Cambio de nivel"
        ]

        for i, name in enumerate(criteria_names):
            card = QFrame()
            card.setObjectName("CritCard")
            card.setFrameShape(QFrame.Shape.StyledPanel)
            card.setStyleSheet("QFrame#CritCard { background-color: #1A1D24; border: 1px solid #303540; border-radius: 6px; }")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(8, 6, 8, 6)
            card_layout.setSpacing(3)

            # Fila de Título y Badge
            h_top = QHBoxLayout()
            lbl_name = QLabel(name)
            lbl_name.setStyleSheet("font-weight: bold; color: #FFFFFF; font-size: 11px;")
            h_top.addWidget(lbl_name)

            badge = QLabel("NO EVALUADO")
            badge.setStyleSheet("background-color: #353B48; color: #B0B5C0; padding: 2px 8px; border-radius: 4px; font-weight: bold; font-size: 10px;")
            h_top.addWidget(badge, alignment=Qt.AlignmentFlag.AlignRight)
            card_layout.addLayout(h_top)

            # Objetivo vs Medido
            lbl_target = QLabel("Objetivo: -")
            lbl_target.setStyleSheet("color: #90A0B5; font-size: 10px;")
            card_layout.addWidget(lbl_target)

            lbl_val = QLabel("Medido: -")
            lbl_val.setStyleSheet("color: #E0E5ED; font-weight: bold; font-size: 10px;")
            card_layout.addWidget(lbl_val)

            # Detalle explicativo
            lbl_det = QLabel("")
            lbl_det.setWordWrap(True)
            lbl_det.setStyleSheet("color: #8090A5; font-size: 9px;")
            card_layout.addWidget(lbl_det)

            row = i // 2
            col = i % 2
            grid.addWidget(card, row, col)

            self.criteria_widgets[name] = {
                "card": card,
                "badge": badge,
                "target": lbl_target,
                "value": lbl_val,
                "details": lbl_det
            }

        return grp

    def _create_metrics_table_group(self) -> QGroupBox:
        """Tabla de datos técnicos instantáneos y acumulados."""
        grp = QGroupBox("Métricas de Lazo en Tiempo Real")
        grp.setStyleSheet("QGroupBox { font-weight: bold; color: #E0E5ED; font-size: 11px; }")
        vbox = QVBoxLayout(grp)

        self.table_metrics = QTableWidget()
        self.table_metrics.setColumnCount(4)
        self.table_metrics.setHorizontalHeaderLabels(["Variable del Lazo", "Valor Instantáneo", "Variable de Rendimiento", "Valor / Estadística"])
        self.table_metrics.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table_metrics.setRowCount(10)
        self.table_metrics.verticalHeader().setVisible(False)
        self.table_metrics.setStyleSheet(
            "QTableWidget { background-color: #14171C; color: #E0E5ED; gridline-color: #262B35; font-size: 10px; }"
            "QHeaderView::section { background-color: #20242D; color: #B0B8C5; font-weight: bold; padding: 4px; }"
        )
        self.table_metrics.setMaximumHeight(260)
        vbox.addWidget(self.table_metrics)
        return grp

    def update_verification_panel(self) -> None:
        """Actualiza semáforos y tabla de métricas en vivo. Llamado periódicamente."""
        last_idx = self.sim.buf_count - 1 if self.sim.buf_count > 0 else 0
        theta_o = self.sim.buf_theta_o[last_idx]
        T_med = self.sim.buf_T_measured[last_idx]
        f_cont = self.sim.buf_f_cont[last_idx]
        f_samp = self.sim.buf_f_samp[last_idx]
        e = self.sim.buf_e[last_idx]
        q = int(self.sim.buf_q[last_idx])
        P = self.sim.buf_P[last_idx]
        Per = self.sim.buf_Per[last_idx]
        V_red = self.sim.buf_V_red[last_idx]
        level = self.sim.controller.current_level

        # 1. Evaluar criterios didácticos
        results = self.sim.metrics.evaluate_all_criteria(
            current_time=self.sim.t_sim,
            theta_o=theta_o,
            T_med=T_med,
            f=f_cont,
            e=e,
            q=q,
            P=P,
            Per=Per,
            V_red=V_red,
            current_level=level
        )

        for r in results:
            w = self.criteria_widgets.get(r.name)
            if not w:
                continue

            w["target"].setText(f"Objetivo: {r.target_str}")
            w["value"].setText(f"Medido: {r.value_str}")
            w["details"].setText(r.details)

            badge = w["badge"]
            card = w["card"]
            if r.status == CriterionStatus.PASS:
                badge.setText("PASS ✔")
                badge.setStyleSheet("background-color: #156525; color: #80FF90; padding: 2px 8px; border-radius: 4px; font-weight: bold;")
                card.setStyleSheet("QFrame#CritCard { background-color: #121A15; border: 1px solid #1E5025; border-radius: 6px; }")
            elif r.is_marginal or r.status == CriterionStatus.FAIL:
                tag = "MARGINAL" if r.is_marginal else "FAIL ✘"
                badge.setText(tag)
                badge.setStyleSheet("background-color: #7A2020; color: #FFA0A0; padding: 2px 8px; border-radius: 4px; font-weight: bold;")
                card.setStyleSheet("QFrame#CritCard { background-color: #1E1414; border: 1px solid #502020; border-radius: 6px; }")
            elif r.status == CriterionStatus.IN_PROGRESS:
                badge.setText("EN PROCESO ⏳")
                badge.setStyleSheet("background-color: #705510; color: #FFDF70; padding: 2px 8px; border-radius: 4px; font-weight: bold;")
                card.setStyleSheet("QFrame#CritCard { background-color: #1A1812; border: 1px solid #504015; border-radius: 6px; }")
            else:
                badge.setText("NO EVALUADO")
                badge.setStyleSheet("background-color: #353B48; color: #B0B5C0; padding: 2px 8px; border-radius: 4px; font-weight: bold;")
                card.setStyleSheet("QFrame#CritCard { background-color: #1A1D24; border: 1px solid #303540; border-radius: 6px; }")

        # 2. Actualizar tabla de métricas en vivo
        m = self.sim.metrics.get_live_metrics_snapshot(
            current_time=self.sim.t_sim,
            theta_o=theta_o,
            T_med=T_med,
            f_cont=f_cont,
            f_samp=f_samp,
            e=e,
            q=q,
            P=P,
            Per=Per,
            V_red=V_red,
            energy_joules=self.sim.actuator.energy_joules,
            total_switches=self.sim.actuator.relay_switch_count,
            display_state=self.sim.safety.status.display_state,
            current_level=level
        )

        rows = [
            ("Tiempo simulado [s]", f"{m.time_s:.1f} s", "Ciclo de trabajo d", f"{m.duty_cycle:.1%}"),
            ("Temperatura sartén θo [°C]", f"{m.theta_o:.2f} °C", "Potencia media móvil", f"{m.average_power_w:.0f} W"),
            ("Temp. medida sensor [°C]", f"{m.T_measured:.2f} °C", "Energía acumulada", f"{m.energy_wh:.1f} Wh ({m.energy_kwh:.3f} kWh)"),
            ("Tensión de referencia θi [V]", f"{self.sim.controller.theta_i:.3f} V", "Conmutaciones totales", f"{m.total_switches}"),
            ("Realimentación f(t) [V]", f"{m.f_continuous:.4f} V", "Frecuencia conmutación", f"{m.switches_per_hour:.1f} conm/hora"),
            ("Señal A/D f[k] [V]", f"{m.f_sampled:.4f} V", "Período medio de ciclo", f"{m.mean_cycle_period_s:.1f} s"),
            ("Error de actuación e [V]", f"{m.error_v:+.4f} V ({m.error_deg:+.2f} °C)", "Tiempo en ON / OFF", f"{m.time_on_s:.0f}s / {m.time_off_s:.0f}s"),
            ("Orden binaria q [0/1]", f"{m.q} (Relé físico: {self.sim.actuator.q_effective})", "Último pico θo", f"{m.last_peak_temp:.2f} °C"),
            ("Potencia entregada P [W]", f"{m.P_delivered:.0f} W (V_red={m.V_red:.0f} V)", "Último valle θo", f"{m.last_valley_temp:.2f} °C"),
            ("Perturbación de carga Per [W]", f"{m.Per:.0f} W (P_net={m.P_net:.0f} W)", "Margen disponible", f"{m.power_margin_w:.0f} W"),
        ]

        for r_idx, (col0, col1, col2, col3) in enumerate(rows):
            self.table_metrics.setItem(r_idx, 0, QTableWidgetItem(col0))
            self.table_metrics.setItem(r_idx, 1, QTableWidgetItem(col1))
            self.table_metrics.setItem(r_idx, 2, QTableWidgetItem(col2))
            self.table_metrics.setItem(r_idx, 3, QTableWidgetItem(col3))

