"""
Panel de Controles Interactivos (ControlsPanel) - Versión Final v2.1.

Permite al usuario interactuar en tiempo real con todas las entradas del lazo:
- Entrada de referencia (Nivel táctil AutoChef 1..5 -> θi [V] y encendido/apagado Nivel 0).
- Las 3 Perturbaciones Externas de la Sección 3.7 con amplitud física y duración editables:
  1. Ingreso de alimento congelado: masa m [g] (defecto 18.1 g) y duración Δt [s] (defecto 15 s).
  2. Corriente de aire / campana: convección h [W/(m²·°C)] (defecto 50 -> 400 W) y duración Δt [s].
  3. Variación de tensión de red: tensión V_real [V] (defecto 198 V -> 1782 W) y duración Δt [s].
- Carga extra manual (ej. 1700 W para saturación), inercia térmica, fallas físicas y rearme de protecciones.
- Control de velocidad temporal (1x a 120x, paso a paso, pausa, reinicio).
"""

from __future__ import annotations
from typing import Optional
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox,
    QPushButton, QRadioButton, QButtonGroup, QSlider, QSpinBox,
    QDoubleSpinBox, QLabel, QCheckBox, QFrame, QScrollArea
)
from PySide6.QtCore import Qt, Signal
from ..autochef.simulator import AutoChefSimulator


class ControlsPanel(QWidget):
    """
    Panel lateral con todas las entradas, perturbaciones editables, fallas y parámetros del sistema.
    """

    simulation_action_triggered = Signal(str)  # "start", "pause", "reset", "reset_disturbances", "step", "clear_fault"

    def __init__(self, simulator: AutoChefSimulator, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.sim = simulator
        self._last_air_active: bool = False
        self._last_sag_active: bool = False
        self._setup_ui()
        self.sync_from_simulator()

    def _setup_ui(self) -> None:
        """Construye los bloques de control con scroll y tema oscuro de alto contraste."""
        self.setStyleSheet("""
            QWidget#ControlsContainer, QScrollArea { background-color: #14171C; color: #E6EDF3; }
            QGroupBox {
                font-weight: bold; color: #E6EDF3; border: 1px solid #2D3340;
                border-radius: 6px; margin-top: 8px; padding-top: 10px;
            }
            QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0 4px; }
            QFrame#DistCard {
                background-color: #191D25; border: 1px solid #2A3140; border-radius: 5px;
            }
            QLabel, QRadioButton, QCheckBox { color: #D6DCE5; font-size: 11px; }
            QPushButton { background-color: #252B36; color: #E6EDF3; border: 1px solid #3A4254; border-radius: 4px; padding: 5px; }
            QPushButton:hover { background-color: #303846; }
            QSpinBox, QDoubleSpinBox {
                background-color: #1E232B; color: #FFFFFF; border: 1px solid #384152;
                border-radius: 3px; padding: 2px 4px; font-size: 11px;
            }
        """)
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(4, 4, 4, 4)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        container = QWidget()
        container.setObjectName("ControlsContainer")
        layout = QVBoxLayout(container)
        layout.setSpacing(8)
        layout.setContentsMargins(6, 6, 6, 6)

        # 1. Control de Simulación (Velocidad y Play/Pausa)
        layout.addWidget(self._create_sim_speed_group())

        # 2. Entrada Principal: Panel táctil Bosch AutoChef (Referencia θi)
        layout.addWidget(self._create_autochef_levels_group())

        # 3. Las 3 Perturbaciones Externas de la Sección 3.7 (Amplitud física y duración editables)
        layout.addWidget(self._create_disturbances_group())

        # 4. Modos de Falla y Enclavamientos (Pasan a estado seguro q=0)
        layout.addWidget(self._create_faults_group())

        # 5. Parámetros Editables de Planta, Controlador y Protecciones
        layout.addWidget(self._create_parameters_group())

        layout.addStretch()
        scroll.setWidget(container)
        main_layout.addWidget(scroll)

    @staticmethod
    def _hint_label(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setWordWrap(True)
        lbl.setStyleSheet("color: #9AA5B8; font-size: 10px; font-weight: normal; margin-bottom: 2px;")
        return lbl

    def _create_sim_speed_group(self) -> QGroupBox:
        """Grupo de controles de ejecución y velocidad."""
        grp = QGroupBox("Control de Simulación")
        grp.setStyleSheet("QGroupBox { font-weight: bold; color: #E0E5ED; }")
        vbox = QVBoxLayout(grp)

        h_actions = QHBoxLayout()
        self.btn_start = QPushButton("▶ Iniciar")
        self.btn_start.setStyleSheet("background-color: #208040; color: white; font-weight: bold; padding: 6px;")
        self.btn_start.clicked.connect(lambda: self.simulation_action_triggered.emit("start"))

        self.btn_pause = QPushButton("⏸ Pausar")
        self.btn_pause.setStyleSheet("background-color: #A06010; color: white; font-weight: bold; padding: 6px;")
        self.btn_pause.clicked.connect(lambda: self.simulation_action_triggered.emit("pause"))

        self.btn_step = QPushButton("⏭ Paso (1s)")
        self.btn_step.setStyleSheet("background-color: #354560; color: white; padding: 6px;")
        self.btn_step.clicked.connect(lambda: self.simulation_action_triggered.emit("step"))

        self.btn_reset = QPushButton("↺ Reiniciar")
        self.btn_reset.setStyleSheet("background-color: #552020; color: white; padding: 6px;")
        self.btn_reset.clicked.connect(lambda: self.simulation_action_triggered.emit("reset"))

        h_actions.addWidget(self.btn_start)
        h_actions.addWidget(self.btn_pause)
        h_actions.addWidget(self.btn_step)
        h_actions.addWidget(self.btn_reset)
        vbox.addLayout(h_actions)

        vbox.addWidget(QLabel("Velocidad de simulación:"))
        grid_speeds = QGridLayout()
        grid_speeds.setSpacing(4)
        self.speed_btn_group = QButtonGroup(self)

        speeds = [("1x (Real)", 1.0), ("5x", 5.0), ("10x", 10.0), ("30x", 30.0), ("60x", 60.0), ("120x", 120.0)]
        for idx, (label, val) in enumerate(speeds):
            rb = QRadioButton(label)
            if val == 10.0:
                rb.setChecked(True)
            rb.toggled.connect(lambda checked, v=val: self._on_speed_changed(checked, v))
            self.speed_btn_group.addButton(rb)
            grid_speeds.addWidget(rb, idx // 3, idx % 3)
        vbox.addLayout(grid_speeds)

        return grp

    def _create_autochef_levels_group(self) -> QGroupBox:
        """Grupo de entrada principal: consigna de nivel de fritura AutoChef."""
        grp = QGroupBox("Entrada Principal — Panel Táctil AutoChef (Referencia θi)")
        grp.setStyleSheet("QGroupBox { font-weight: bold; color: #E0E5ED; }")
        vbox = QVBoxLayout(grp)

        vbox.addWidget(self._hint_label(
            "Entrada escalón discreta n ∈ {1..5}. El transductor AD8495 (Kh = 0,005 V/°C, τs = 8 s) "
            "convierte la referencia a voltios: Nivel 5 = 180 °C (θi = 0,900 V), banda 175–185 °C (0,875–0,925 V)."
        ))

        self.btn_zone_power = QPushButton("Zona AutoChef: ENCENDIDA")
        self.btn_zone_power.setCheckable(True)
        self.btn_zone_power.setChecked(True)
        self.btn_zone_power.setStyleSheet("background-color: #257045; color: white; font-weight: bold; padding: 6px;")
        self.btn_zone_power.toggled.connect(self._on_toggle_zone_power)
        vbox.addWidget(self.btn_zone_power)

        vbox.addWidget(QLabel("Nivel de Fritura (Teclas 1–5):"))
        h_levels = QHBoxLayout()
        self.level_btn_group = QButtonGroup(self)

        level_info = [
            (1, "Niv. 1\n100 °C\n0.500 V"),
            (2, "Niv. 2\n120 °C\n0.600 V"),
            (3, "Niv. 3\n140 °C\n0.700 V"),
            (4, "Niv. 4\n160 °C\n0.800 V"),
            (5, "Niv. 5\n180 °C\n0.900 V"),
        ]

        self.level_buttons = {}
        for lvl, lbl in level_info:
            btn = QPushButton(lbl)
            btn.setCheckable(True)
            btn.setToolTip(f"Nivel {lvl}: Referencia {self.sim.params.get_reference_temp(lvl):.0f} °C "
                           f"(θi = {self.sim.params.get_reference_voltage(lvl):.3f} V)")
            btn.clicked.connect(lambda checked, l=lvl: self._on_level_selected(l))
            self.level_btn_group.addButton(btn)
            self.level_buttons[lvl] = btn
            h_levels.addWidget(btn)

        vbox.addLayout(h_levels)
        return grp

    def _create_disturbances_group(self) -> QGroupBox:
        """Grupo con las 3 perturbaciones externas de la Sección 3.7 (editables en entrada física y duración)."""
        grp = QGroupBox("Perturbaciones Externas (Sec. 3.7 — Amplitud y Duración Editables)")
        grp.setStyleSheet("QGroupBox { font-weight: bold; color: #79C0FF; }")
        vbox = QVBoxLayout(grp)
        vbox.setSpacing(6)

        # ==============================================================
        # PERTURBACIÓN 1: Alimento congelado (gramos m + duración Δt)
        # ==============================================================
        card_p1 = QFrame()
        card_p1.setObjectName("DistCard")
        p1_lay = QVBoxLayout(card_p1)
        p1_lay.setContentsMargins(6, 6, 6, 6)
        p1_lay.setSpacing(4)

        self.btn_food_impulse = QPushButton("🥩 P1: Alimento congelado (18,1 g / 15 s → 3678 W) [F]")
        self.btn_food_impulse.setStyleSheet(
            "background-color: #165B83; color: white; font-weight: bold; padding: 6px; border-radius: 4px;"
        )
        self.btn_food_impulse.setToolTip(
            "Impulso térmico por evaporación de escarcha (-18 → 100 °C): "
            "Q = m·Cp·ΔT + m·L; Per = Q / Δt. Masas muy grandes o duraciones muy cortas disparan falla E-05."
        )
        self.btn_food_impulse.clicked.connect(self.trigger_food_impulse)
        p1_lay.addWidget(self.btn_food_impulse)

        grid_p1 = QGridLayout()
        grid_p1.setSpacing(4)
        grid_p1.addWidget(QLabel("Masa escarcha (g):"), 0, 0)
        self.spin_food_mass_g = QDoubleSpinBox()
        self.spin_food_mass_g.setRange(1.0, 500.0)
        self.spin_food_mass_g.setDecimals(1)
        self.spin_food_mass_g.setSingleStep(5.0)
        self.spin_food_mass_g.setSuffix(" g")
        self.spin_food_mass_g.setValue(self.sim.disturbances.food_mass_g)
        self.spin_food_mass_g.valueChanged.connect(self._on_food_inputs_changed)
        grid_p1.addWidget(self.spin_food_mass_g, 0, 1)

        grid_p1.addWidget(QLabel("Duración Δt:"), 0, 2)
        self.spin_food_dur_s = QDoubleSpinBox()
        self.spin_food_dur_s.setRange(1.0, 300.0)
        self.spin_food_dur_s.setDecimals(1)
        self.spin_food_dur_s.setSingleStep(1.0)
        self.spin_food_dur_s.setSuffix(" s")
        self.spin_food_dur_s.setValue(self.sim.disturbances.food_duration_s)
        self.spin_food_dur_s.valueChanged.connect(self._on_food_inputs_changed)
        grid_p1.addWidget(self.spin_food_dur_s, 0, 3)
        p1_lay.addLayout(grid_p1)

        self.lbl_food_calc = self._hint_label("")
        p1_lay.addWidget(self.lbl_food_calc)
        vbox.addWidget(card_p1)

        # ==============================================================
        # PERTURBACIÓN 2: Corriente de aire / Campana (convección h + duración)
        # ==============================================================
        card_p2 = QFrame()
        card_p2.setObjectName("DistCard")
        p2_lay = QVBoxLayout(card_p2)
        p2_lay.setContentsMargins(6, 6, 6, 6)
        p2_lay.setSpacing(4)

        self.btn_air_step = QPushButton("💨 P2: Campana / Aire (400 W): OFF [C]")
        self.btn_air_step.setCheckable(True)
        self.btn_air_step.setChecked(False)
        self.btn_air_step.setToolTip(
            "Ley del Enfriamiento de Newton: Per_aire = h · A · (T_sup - T_aire). "
            "Convección excesiva satura el actuador y dispara falla E-06."
        )
        self.btn_air_step.toggled.connect(self._on_air_step_toggled)
        p2_lay.addWidget(self.btn_air_step)

        grid_p2 = QGridLayout()
        grid_p2.setSpacing(4)
        grid_p2.addWidget(QLabel("Convección h:"), 0, 0)
        self.spin_air_h = QDoubleSpinBox()
        self.spin_air_h.setRange(5.0, 350.0)
        self.spin_air_h.setDecimals(1)
        self.spin_air_h.setSingleStep(5.0)
        self.spin_air_h.setSuffix(" W/m²°C")
        self.spin_air_h.setValue(self.sim.disturbances.air_convection_h)
        self.spin_air_h.valueChanged.connect(self._on_air_inputs_changed)
        grid_p2.addWidget(self.spin_air_h, 0, 1)

        grid_p2.addWidget(QLabel("Duración Δt:"), 0, 2)
        self.spin_air_dur_s = QSpinBox()
        self.spin_air_dur_s.setRange(0, 3600)
        self.spin_air_dur_s.setSingleStep(15)
        self.spin_air_dur_s.setSpecialValueText("Continuo")
        self.spin_air_dur_s.setSuffix(" s")
        self.spin_air_dur_s.setValue(int(round(self.sim.disturbances.air_step_duration_s)))
        self.spin_air_dur_s.valueChanged.connect(self._on_air_inputs_changed)
        grid_p2.addWidget(self.spin_air_dur_s, 0, 3)
        p2_lay.addLayout(grid_p2)

        self.lbl_air_calc = self._hint_label("")
        p2_lay.addWidget(self.lbl_air_calc)
        vbox.addWidget(card_p2)

        # ==============================================================
        # PERTURBACIÓN 3: Variación de tensión de red (V_real + duración)
        # ==============================================================
        card_p3 = QFrame()
        card_p3.setObjectName("DistCard")
        p3_lay = QVBoxLayout(card_p3)
        p3_lay.setContentsMargins(6, 6, 6, 6)
        p3_lay.setSpacing(4)

        self.btn_voltage_sag = QPushButton("⚡ P3: Variación red (198 V | 1782 W): OFF [B]")
        self.btn_voltage_sag.setCheckable(True)
        self.btn_voltage_sag.setChecked(False)
        self.btn_voltage_sag.setToolTip(
            "P_real = P_ON · (V_real / V_nom)² cuando q = 1 (en q = 0 sigue 0 W). "
            "Tensiones fuera de [80%, 115%] de V_nom disparan falla eléctrica E-03."
        )
        self.btn_voltage_sag.toggled.connect(self._on_voltage_sag_toggled)
        p3_lay.addWidget(self.btn_voltage_sag)

        grid_p3 = QGridLayout()
        grid_p3.setSpacing(4)
        grid_p3.addWidget(QLabel("Tensión V_real:"), 0, 0)
        self.spin_sag_v = QSpinBox()
        self.spin_sag_v.setRange(100, 270)
        self.spin_sag_v.setSingleStep(2)
        self.spin_sag_v.setSuffix(" V")
        self.spin_sag_v.setValue(int(round(self.sim.disturbances.voltage_target_v)))
        self.spin_sag_v.valueChanged.connect(self._on_sag_inputs_changed)
        grid_p3.addWidget(self.spin_sag_v, 0, 1)

        grid_p3.addWidget(QLabel("Duración Δt:"), 0, 2)
        self.spin_sag_dur_s = QSpinBox()
        self.spin_sag_dur_s.setRange(0, 3600)
        self.spin_sag_dur_s.setSingleStep(15)
        self.spin_sag_dur_s.setSpecialValueText("Continuo")
        self.spin_sag_dur_s.setSuffix(" s")
        self.spin_sag_dur_s.setValue(int(round(self.sim.disturbances.voltage_sag_duration_s)))
        self.spin_sag_dur_s.valueChanged.connect(self._on_sag_inputs_changed)
        grid_p3.addWidget(self.spin_sag_dur_s, 0, 3)
        p3_lay.addLayout(grid_p3)

        self.lbl_sag_calc = self._hint_label("")
        p3_lay.addWidget(self.lbl_sag_calc)
        vbox.addWidget(card_p3)

        # Separador visual para ajustes manuales complementarios
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet("color: #303644;")
        vbox.addWidget(sep)

        # Tensión de red manual V_red [V] (100 a 270 V)
        self.lbl_vred = QLabel("Tensión de red V_red: 220 V (0.0% variación potencia)")
        vbox.addWidget(self.lbl_vred)

        h_v = QHBoxLayout()
        self.slider_vred = QSlider(Qt.Orientation.Horizontal)
        self.slider_vred.setRange(100, 270)
        self.slider_vred.setValue(int(self.sim.params.V_red))
        self.slider_vred.valueChanged.connect(self._on_vred_slider_changed)

        self.spin_vred = QSpinBox()
        self.spin_vred.setRange(100, 270)
        self.spin_vred.setSuffix(" V")
        self.spin_vred.setValue(int(self.sim.params.V_red))
        self.spin_vred.valueChanged.connect(self._on_vred_spin_changed)

        h_v.addWidget(self.slider_vred)
        h_v.addWidget(self.spin_vred)
        vbox.addLayout(h_v)

        h_nom = QHBoxLayout()
        self.rb_vnom_220 = QRadioButton("Red 220 V (Sec. 3.7)")
        self.rb_vnom_220.setChecked(True)
        self.rb_vnom_220.toggled.connect(lambda c: self._on_vnom_changed(220.0) if c else None)
        self.rb_vnom_240 = QRadioButton("Red 240 V (Bosch USA)")
        self.rb_vnom_240.toggled.connect(lambda c: self._on_vnom_changed(240.0) if c else None)
        h_nom.addWidget(self.rb_vnom_220)
        h_nom.addWidget(self.rb_vnom_240)
        vbox.addLayout(h_nom)

        # Carga térmica escalón manual extra (para explorar margen / saturación 1700 W)
        lbl_per = QLabel("Carga térmica extra manual Per_extra [W] (Prueba de margen):")
        vbox.addWidget(lbl_per)

        h_per = QHBoxLayout()
        self.slider_per = QSlider(Qt.Orientation.Horizontal)
        self.slider_per.setRange(0, 2500)
        self.slider_per.setValue(0)
        self.slider_per.valueChanged.connect(self._on_per_slider_changed)

        self.spin_per = QSpinBox()
        self.spin_per.setRange(0, 2500)
        self.spin_per.setSuffix(" W")
        self.spin_per.setValue(0)
        self.spin_per.valueChanged.connect(self._on_per_spin_changed)

        h_per.addWidget(self.slider_per)
        h_per.addWidget(self.spin_per)
        vbox.addLayout(h_per)

        h_quick_per = QHBoxLayout()
        btn_per_0 = QPushButton("Extra: 0 W")
        btn_per_0.clicked.connect(lambda: self.set_per_watts(0.0))
        btn_per_sat = QPushButton("1700 W (Saturación → E-06)")
        btn_per_sat.setStyleSheet("background-color: #803020; color: white;")
        btn_per_sat.clicked.connect(lambda: self.set_per_watts(1700.0))
        h_quick_per.addWidget(btn_per_0)
        h_quick_per.addWidget(btn_per_sat)
        vbox.addLayout(h_quick_per)

        # Aceite agregado (inercia térmica)
        vbox.addWidget(QLabel("Masa adicional de aceite/alimento (Inercia τ):"))
        h_mass = QHBoxLayout()
        self.slider_mass = QSlider(Qt.Orientation.Horizontal)
        self.slider_mass.setRange(10, 30)
        self.slider_mass.setValue(10)
        self.slider_mass.valueChanged.connect(self._on_mass_changed)
        self.lbl_mass_val = QLabel("x1.0")
        h_mass.addWidget(self.slider_mass)
        h_mass.addWidget(self.lbl_mass_val)
        vbox.addLayout(h_mass)

        btn_reset_dist = QPushButton("Restablecer perturbaciones y fallas")
        btn_reset_dist.clicked.connect(lambda: self.simulation_action_triggered.emit("reset_disturbances"))
        vbox.addWidget(btn_reset_dist)

        return grp

    def _create_faults_group(self) -> QGroupBox:
        """Grupo de modos de falla y enclavamientos de seguridad."""
        grp = QGroupBox("Fallas y Enclavamientos de Seguridad (Etapa 4 SCAN → q = 0)")
        grp.setStyleSheet("QGroupBox { font-weight: bold; color: #FFA0A0; }")
        vbox = QVBoxLayout(grp)

        vbox.addWidget(self._hint_label(
            "Tabla 3.7 del TP: una perturbación moderada se compensa; una perturbación muy grande supera "
            "los márgenes y dispara falla enclavada (q = 0):\n"
            "• E-03: Red fuera de [80%, 115%] V_nom (176–253 V en 220 V)\n"
            "• E-05: Choque (dθo/dt ≤ -2,5 °C/s) o desplome (< T_on − 30 °C)\n"
            "• E-06: Timeout de arranque (300–360 s) o saturación ≥ 120 s"
        ))

        self.btn_clear_fault = QPushButton("↺ Rearmar Protecciones / Limpiar Falla Enclavada")
        self.btn_clear_fault.setStyleSheet(
            "background-color: #7A2020; color: #FFFFFF; font-weight: bold; padding: 6px; border: 1px solid #FF7070;"
        )
        self.btn_clear_fault.clicked.connect(lambda: self.simulation_action_triggered.emit("clear_fault"))
        vbox.addWidget(self.btn_clear_fault)

        self.chk_relay_stuck_on = QCheckBox("Relé pegado en ON (sobretemperatura > 250 °C → E-01)")
        self.chk_relay_stuck_on.toggled.connect(self._on_fault_relay_stuck_on)
        vbox.addWidget(self.chk_relay_stuck_on)

        self.chk_relay_stuck_off = QCheckBox("Relé abierto / pegado en OFF (sin calentamiento → E-06)")
        self.chk_relay_stuck_off.toggled.connect(self._on_fault_relay_stuck_off)
        vbox.addWidget(self.chk_relay_stuck_off)

        self.chk_sensor_broken = QCheckBox("Sensor roto / Termopar abierto (E-02)")
        self.chk_sensor_broken.toggled.connect(self._on_fault_sensor_broken)
        vbox.addWidget(self.chk_sensor_broken)

        self.chk_pan_removed = QCheckBox("Retiro de la sartén de la zona (E-04)")
        self.chk_pan_removed.toggled.connect(self._on_fault_pan_removed)
        vbox.addWidget(self.chk_pan_removed)

        self.chk_power_outage = QCheckBox("Corte de suministro eléctrico (P = 0 W)")
        self.chk_power_outage.toggled.connect(self._on_fault_power_outage)
        vbox.addWidget(self.chk_power_outage)

        return grp

    def _create_parameters_group(self) -> QGroupBox:
        """Grupo de parámetros ajustables de la planta, transductor y umbrales de falla."""
        grp = QGroupBox("Parámetros de Planta, Controlador y Protecciones")
        grp.setStyleSheet("QGroupBox { font-weight: bold; color: #E0E5ED; }")
        grid = QGridLayout(grp)

        grid.addWidget(QLabel("Histéresis (±°C):"), 0, 0)
        self.spin_hyst = QDoubleSpinBox()
        self.spin_hyst.setRange(1.0, 15.0)
        self.spin_hyst.setSingleStep(0.5)
        self.spin_hyst.setValue(self.sim.params.hysteresis_half_width_deg)
        self.spin_hyst.valueChanged.connect(self._on_hyst_changed)
        grid.addWidget(self.spin_hyst, 0, 1)

        grid.addWidget(QLabel("Ambiente θa (°C):"), 1, 0)
        self.spin_theta_a = QDoubleSpinBox()
        self.spin_theta_a.setRange(10.0, 45.0)
        self.spin_theta_a.setValue(self.sim.params.theta_a)
        self.spin_theta_a.valueChanged.connect(self._on_theta_a_changed)
        grid.addWidget(self.spin_theta_a, 1, 1)

        grid.addWidget(QLabel("Rth (°C/W):"), 2, 0)
        self.spin_rth = QDoubleSpinBox()
        self.spin_rth.setRange(0.100, 0.500)
        self.spin_rth.setDecimals(3)
        self.spin_rth.setSingleStep(0.010)
        self.spin_rth.setValue(self.sim.params.Rth)
        self.spin_rth.valueChanged.connect(lambda v: setattr(self.sim.params, "Rth", v))
        grid.addWidget(self.spin_rth, 2, 1)

        grid.addWidget(QLabel("Constante τ (s):"), 3, 0)
        self.spin_tau = QSpinBox()
        self.spin_tau.setRange(300, 2400)
        self.spin_tau.setSingleStep(25)
        self.spin_tau.setValue(int(self.sim.params.tau))
        self.spin_tau.valueChanged.connect(lambda v: setattr(self.sim.params, "tau", float(v)))
        grid.addWidget(self.spin_tau, 3, 1)

        grid.addWidget(QLabel("Ruido sensor σ (°C):"), 4, 0)
        self.spin_noise = QDoubleSpinBox()
        self.spin_noise.setRange(0.0, 5.0)
        self.spin_noise.setSingleStep(0.2)
        self.spin_noise.setValue(self.sim.params.sensor_noise_std)
        self.spin_noise.valueChanged.connect(lambda v: setattr(self.sim.params, "sensor_noise_std", v))
        grid.addWidget(self.spin_noise, 4, 1)

        grid.addWidget(QLabel("Offset sensor (°C):"), 5, 0)
        self.spin_offset = QDoubleSpinBox()
        self.spin_offset.setRange(-15.0, 15.0)
        self.spin_offset.setSingleStep(0.5)
        self.spin_offset.setValue(self.sim.params.sensor_offset)
        self.spin_offset.valueChanged.connect(lambda v: setattr(self.sim.params, "sensor_offset", v))
        grid.addWidget(self.spin_offset, 5, 1)

        grid.addWidget(QLabel("Timeout arranque E-06 (s):"), 6, 0)
        self.spin_fault_timeout = QSpinBox()
        self.spin_fault_timeout.setRange(120, 900)
        self.spin_fault_timeout.setSingleStep(30)
        self.spin_fault_timeout.setSuffix(" s")
        self.spin_fault_timeout.setValue(int(round(self.sim.params.fault_startup_timeout_s)))
        self.spin_fault_timeout.valueChanged.connect(self._on_fault_timeout_changed)
        grid.addWidget(self.spin_fault_timeout, 6, 1)

        grid.addWidget(QLabel("Desplome crítico E-05 (°C):"), 7, 0)
        self.spin_fault_drop = QDoubleSpinBox()
        self.spin_fault_drop.setRange(10.0, 80.0)
        self.spin_fault_drop.setSingleStep(5.0)
        self.spin_fault_drop.setSuffix(" °C")
        self.spin_fault_drop.setValue(self.sim.params.fault_temp_drop_deg)
        self.spin_fault_drop.valueChanged.connect(lambda v: setattr(self.sim.params, "fault_temp_drop_deg", v))
        grid.addWidget(self.spin_fault_drop, 7, 1)

        return grp

    # --- SINCRONIZACIÓN UI <-> SIMULADOR ---
    def sync_from_simulator(self) -> None:
        """Sincroniza todos los controles con el estado actual del simulador."""
        # Zona y nivel
        enabled = self.sim.controller.zone_enabled
        self.btn_zone_power.blockSignals(True)
        self.btn_zone_power.setChecked(enabled)
        self.btn_zone_power.blockSignals(False)
        self._style_zone_button(enabled)

        lvl = self.sim.controller.current_level
        for l_id, btn in self.level_buttons.items():
            btn.blockSignals(True)
            btn.setChecked(l_id == lvl)
            btn.blockSignals(False)
            if l_id == lvl:
                btn.setStyleSheet("background-color: #D34020; color: white; font-weight: bold; padding: 5px;")
            else:
                btn.setStyleSheet("background-color: #2D3340; color: #E0E5ED; padding: 5px;")

        # Perturbación 1: Alimento congelado (gramos + duración)
        self.spin_food_mass_g.blockSignals(True)
        self.spin_food_dur_s.blockSignals(True)
        self.spin_food_mass_g.setValue(self.sim.disturbances.food_mass_g)
        self.spin_food_dur_s.setValue(self.sim.disturbances.food_duration_s)
        self.spin_food_mass_g.blockSignals(False)
        self.spin_food_dur_s.blockSignals(False)
        self._update_food_preview()

        # Perturbación 2: Campana / aire (h + duración)
        self.spin_air_h.blockSignals(True)
        self.spin_air_dur_s.blockSignals(True)
        self.spin_air_h.setValue(self.sim.disturbances.air_convection_h)
        self.spin_air_dur_s.setValue(int(round(self.sim.disturbances.air_step_duration_s)))
        self.spin_air_h.blockSignals(False)
        self.spin_air_dur_s.blockSignals(False)
        air_on = self.sim.disturbances.air_step_active
        self._last_air_active = air_on
        self.btn_air_step.blockSignals(True)
        self.btn_air_step.setChecked(air_on)
        self.btn_air_step.blockSignals(False)
        self._update_air_preview()
        self._style_air_button(air_on)

        # Perturbación 3: Variación de tensión de red (V_real + duración)
        self.spin_sag_v.blockSignals(True)
        self.spin_sag_dur_s.blockSignals(True)
        self.spin_sag_v.setValue(int(round(self.sim.disturbances.voltage_target_v)))
        self.spin_sag_dur_s.setValue(int(round(self.sim.disturbances.voltage_sag_duration_s)))
        self.spin_sag_v.blockSignals(False)
        self.spin_sag_dur_s.blockSignals(False)
        sag_on = self.sim.disturbances.voltage_sag_active
        self._last_sag_active = sag_on
        self.btn_voltage_sag.blockSignals(True)
        self.btn_voltage_sag.setChecked(sag_on)
        self.btn_voltage_sag.blockSignals(False)
        self._update_sag_preview()
        self._style_sag_button(sag_on)

        # Tensión de red y nominal
        self.rb_vnom_220.blockSignals(True)
        self.rb_vnom_240.blockSignals(True)
        if abs(self.sim.params.V_nom - 240.0) < 1.0:
            self.rb_vnom_240.setChecked(True)
        else:
            self.rb_vnom_220.setChecked(True)
        self.rb_vnom_220.blockSignals(False)
        self.rb_vnom_240.blockSignals(False)

        v_red = int(round(self.sim.params.V_red))
        self.slider_vred.blockSignals(True)
        self.spin_vred.blockSignals(True)
        self.slider_vred.setValue(max(100, min(270, v_red)))
        self.spin_vred.setValue(max(100, min(270, v_red)))
        self.slider_vred.blockSignals(False)
        self.spin_vred.blockSignals(False)
        self._update_vred_label()

        # Carga extra manual y masa
        extra_w = int(round(self.sim.disturbances.custom_step_watts))
        self.slider_per.blockSignals(True)
        self.spin_per.blockSignals(True)
        self.slider_per.setValue(max(0, min(2500, extra_w)))
        self.spin_per.setValue(max(0, min(2500, extra_w)))
        self.slider_per.blockSignals(False)
        self.spin_per.blockSignals(False)

        mass_slider = int(round(self.sim.params.mass_multiplier * 10.0))
        self.slider_mass.blockSignals(True)
        self.slider_mass.setValue(mass_slider)
        self.slider_mass.blockSignals(False)
        self.lbl_mass_val.setText(f"x{self.sim.params.mass_multiplier:.1f}")

        # Fallas
        for chk, val in [
            (self.chk_relay_stuck_on, self.sim.actuator.relay_stuck_on),
            (self.chk_relay_stuck_off, self.sim.actuator.relay_stuck_off),
            (self.chk_sensor_broken, self.sim.safety.sensor_broken),
            (self.chk_pan_removed, not self.sim.safety.pan_present),
            (self.chk_power_outage, self.sim.actuator.power_outage),
        ]:
            chk.blockSignals(True)
            chk.setChecked(val)
            chk.blockSignals(False)

        # Parámetros
        self.spin_hyst.blockSignals(True)
        self.spin_hyst.setValue(self.sim.params.hysteresis_half_width_deg)
        self.spin_hyst.blockSignals(False)
        self.spin_theta_a.blockSignals(True)
        self.spin_theta_a.setValue(self.sim.params.theta_a)
        self.spin_theta_a.blockSignals(False)
        self.spin_rth.blockSignals(True)
        self.spin_rth.setValue(self.sim.params.Rth)
        self.spin_rth.blockSignals(False)
        self.spin_tau.blockSignals(True)
        self.spin_tau.setValue(int(round(self.sim.params.tau)))
        self.spin_tau.blockSignals(False)
        self.spin_noise.blockSignals(True)
        self.spin_noise.setValue(self.sim.params.sensor_noise_std)
        self.spin_noise.blockSignals(False)
        self.spin_offset.blockSignals(True)
        self.spin_offset.setValue(self.sim.params.sensor_offset)
        self.spin_offset.blockSignals(False)
        self.spin_fault_timeout.blockSignals(True)
        self.spin_fault_timeout.setValue(int(round(self.sim.params.fault_startup_timeout_s)))
        self.spin_fault_timeout.blockSignals(False)
        self.spin_fault_drop.blockSignals(True)
        self.spin_fault_drop.setValue(self.sim.params.fault_temp_drop_deg)
        self.spin_fault_drop.blockSignals(False)

    def refresh_live_disturbance_buttons(self) -> None:
        """
        Refresca el estado visual y cuentas regresivas de P1, P2 y P3 cuando
        corren con duración finita o expiran automáticamente.
        """
        t = self.sim.t_sim
        air_on = self.sim.disturbances.air_step_active
        sag_on = self.sim.disturbances.voltage_sag_active

        if air_on != self._last_air_active:
            self._last_air_active = air_on
            self.btn_air_step.blockSignals(True)
            self.btn_air_step.setChecked(air_on)
            self.btn_air_step.blockSignals(False)
            self._style_air_button(air_on)
        elif air_on and self.sim.disturbances.air_step_duration_s > 0.0:
            self._style_air_button(True)

        if sag_on != self._last_sag_active:
            self._last_sag_active = sag_on
            self.btn_voltage_sag.blockSignals(True)
            self.btn_voltage_sag.setChecked(sag_on)
            self.btn_voltage_sag.blockSignals(False)
            self._style_sag_button(sag_on)
            v_red = int(round(self.sim.params.V_red))
            self.slider_vred.blockSignals(True)
            self.spin_vred.blockSignals(True)
            self.slider_vred.setValue(max(100, min(270, v_red)))
            self.spin_vred.setValue(max(100, min(270, v_red)))
            self.slider_vred.blockSignals(False)
            self.spin_vred.blockSignals(False)
            self._update_vred_label()
        elif sag_on and self.sim.disturbances.voltage_sag_duration_s > 0.0:
            self._style_sag_button(True)

        # Actualizar estado visual de P1 si está corriendo el impulso
        rem_p1 = self.sim.disturbances.get_impulse_remaining_s(t)
        if rem_p1 > 0.0:
            m_g = self.sim.disturbances.food_mass_g
            p_w = self.sim.disturbances.current_impulse_Per
            self.btn_food_impulse.setText(f"🥩 P1 ACTIVA: {m_g:.0f} g ({p_w:.0f} W | {rem_p1:.1f} s rest.)")
        else:
            self._update_food_preview()

        # Habilitar/resaltar botón de rearme según haya falla enclavada
        has_fault = not self.sim.safety.status.is_safe
        if has_fault:
            code = self.sim.safety.status.error_code
            self.btn_clear_fault.setText(f"↺ Rearmar Protección ({code} activa)")
            self.btn_clear_fault.setStyleSheet(
                "background-color: #B91C1C; color: #FFFFFF; font-weight: bold; padding: 6px; border: 1px solid #FCA5A5;"
            )
        else:
            self.btn_clear_fault.setText("↺ Rearmar Protecciones (Sin fallas enclavadas)")
            self.btn_clear_fault.setStyleSheet(
                "background-color: #2A303D; color: #9AA5B8; font-weight: normal; padding: 5px; border: 1px solid #3A4254;"
            )

    def _update_food_preview(self) -> None:
        m_g = self.spin_food_mass_g.value()
        dur_s = self.spin_food_dur_s.value()
        energy_j, power_w = self.sim.params.compute_food_impulse(m_g, dur_s)
        self.btn_food_impulse.setText(f"🥩 P1: Alimento ({m_g:.0f} g / {dur_s:.0f} s → {power_w:.0f} W) [F]")

        # Estimación rápida de riesgo de falla E-05
        cth = self.sim.params.tau / self.sim.params.Rth if self.sim.params.Rth > 0 else 3191.5
        est_rate = (power_w + 660.0) / cth
        if est_rate >= self.sim.params.fault_cooling_rate_deg_s or m_g >= 65.0:
            self.lbl_food_calc.setStyleSheet("color: #FCA5A5; font-size: 10px; font-weight: bold;")
            self.lbl_food_calc.setText(
                f"Q = {energy_j/1000.0:.2f} kJ | Per = {power_w:.0f} W — ⚠ Perturbación extrema (riesgo E-05)"
            )
        else:
            self.lbl_food_calc.setStyleSheet("color: #9AA5B8; font-size: 10px; font-weight: normal;")
            self.lbl_food_calc.setText(
                f"Q = {energy_j/1000.0:.2f} kJ | Per = {power_w:.0f} W (Nominal TP: 18,1 g / 15 s → 3678 W)"
            )

    def _update_air_preview(self) -> None:
        h_val = self.spin_air_h.value()
        dur_s = self.spin_air_dur_s.value()
        p_w = self.sim.params.compute_air_step_power(h_val)
        dur_txt = "Continuo" if dur_s == 0 else f"{dur_s} s"
        if p_w >= 800.0:
            self.lbl_air_calc.setStyleSheet("color: #FCD34D; font-size: 10px; font-weight: bold;")
            self.lbl_air_calc.setText(
                f"Per = h·A·ΔT = {p_w:.0f} W | {dur_txt} — ⚠ Carga alta (riesgo saturación/E-06)"
            )
        else:
            self.lbl_air_calc.setStyleSheet("color: #9AA5B8; font-size: 10px; font-weight: normal;")
            self.lbl_air_calc.setText(
                f"Per = h·A·ΔT = {p_w:.0f} W | {dur_txt} (Nominal TP: h = 50 → 400 W)"
            )

    def _update_sag_preview(self) -> None:
        v_target = float(self.spin_sag_v.value())
        dur_s = self.spin_sag_dur_s.value()
        v_nom = self.sim.params.V_nom
        p_real = self.sim.params.compute_voltage_power(v_target)
        pct = ((v_target / v_nom) - 1.0) * 100.0 if v_nom > 0 else 0.0
        dur_txt = "Continuo" if dur_s == 0 else f"{dur_s} s"
        v_min = v_nom * self.sim.params.fault_v_min_ratio
        v_max = v_nom * self.sim.params.fault_v_max_ratio
        if v_target < v_min or v_target > v_max:
            self.lbl_sag_calc.setStyleSheet("color: #FCA5A5; font-size: 10px; font-weight: bold;")
            self.lbl_sag_calc.setText(
                f"ΔV = {pct:+.1f}% → P_ON = {p_real:.0f} W | {dur_txt} — ⚠ Fuera de [{v_min:.0f}–{v_max:.0f} V] (E-03)"
            )
        else:
            self.lbl_sag_calc.setStyleSheet("color: #9AA5B8; font-size: 10px; font-weight: normal;")
            self.lbl_sag_calc.setText(
                f"ΔV = {pct:+.1f}% → P_ON = {p_real:.0f} W | {dur_txt} (Nominal TP: 198 V → 1782 W)"
            )

    def _style_zone_button(self, checked: bool) -> None:
        if checked:
            self.btn_zone_power.setText("Zona AutoChef: ENCENDIDA")
            self.btn_zone_power.setStyleSheet("background-color: #257045; color: white; font-weight: bold; padding: 6px;")
        else:
            self.btn_zone_power.setText("Zona AutoChef: APAGADA (Nivel 0)")
            self.btn_zone_power.setStyleSheet("background-color: #555560; color: #DDD; font-weight: bold; padding: 6px;")

    def _style_air_button(self, active: bool) -> None:
        p_w = self.sim.disturbances.air_step_watts
        rem = self.sim.disturbances.get_air_remaining_s(self.sim.t_sim)
        dur_info = f"{rem:.0f}s rest." if rem is not None else (
            "Cont." if self.sim.disturbances.air_step_duration_s <= 0.0 else f"{self.sim.disturbances.air_step_duration_s:.0f}s"
        )
        if active:
            self.btn_air_step.setText(f"💨 P2: Aire ({p_w:.0f} W | {dur_info}): ACTIVA [C]")
            self.btn_air_step.setStyleSheet(
                "background-color: #0E7490; color: white; font-weight: bold; padding: 6px; border: 1px solid #38BDF8; border-radius: 4px;"
            )
        else:
            self.btn_air_step.setText(f"💨 P2: Aire ({p_w:.0f} W | {dur_info}): OFF [C]")
            self.btn_air_step.setStyleSheet(
                "background-color: #2D3340; color: #E0E5ED; font-weight: bold; padding: 6px; border-radius: 4px;"
            )

    def _style_sag_button(self, active: bool) -> None:
        v_target = self.sim.disturbances.voltage_target_v
        p_sag = self.sim.params.compute_voltage_power(v_target)
        rem = self.sim.disturbances.get_voltage_remaining_s(self.sim.t_sim)
        dur_info = f"{rem:.0f}s rest." if rem is not None else (
            "Cont." if self.sim.disturbances.voltage_sag_duration_s <= 0.0 else f"{self.sim.disturbances.voltage_sag_duration_s:.0f}s"
        )
        if active:
            self.btn_voltage_sag.setText(f"⚡ P3: Red ACTIVA ({v_target:.0f} V → {p_sag:.0f} W | {dur_info}) [B]")
            self.btn_voltage_sag.setStyleSheet(
                "background-color: #B45309; color: white; font-weight: bold; padding: 6px; border: 1px solid #FBBF24; border-radius: 4px;"
            )
        else:
            self.btn_voltage_sag.setText(f"⚡ P3: Red ({v_target:.0f} V → {p_sag:.0f} W | {dur_info}): OFF [B]")
            self.btn_voltage_sag.setStyleSheet(
                "background-color: #2D3340; color: #E0E5ED; font-weight: bold; padding: 6px; border-radius: 4px;"
            )

    # --- MANEJADORES DE EVENTOS ---
    def _on_speed_changed(self, checked: bool, val: float) -> None:
        if checked:
            self.sim.set_speed(val)

    def _on_toggle_zone_power(self, checked: bool) -> None:
        self.sim.toggle_zone_power(checked)
        self._style_zone_button(checked)

    def _on_level_selected(self, level: int) -> None:
        self.sim.set_frying_level(level)
        self.sync_from_simulator()

    def _on_food_inputs_changed(self) -> None:
        self.sim.disturbances.configure_food_impulse(
            mass_g=self.spin_food_mass_g.value(),
            duration_s=self.spin_food_dur_s.value()
        )
        self._update_food_preview()

    def trigger_food_impulse(self) -> None:
        """Dispara la Perturbación 1 con la masa [g] y duración [s] editadas."""
        self.sim.disturbances.trigger_frozen_food_impulse(
            current_time=self.sim.t_sim,
            mass_g=self.spin_food_mass_g.value(),
            duration_s=self.spin_food_dur_s.value()
        )

    def _on_air_inputs_changed(self) -> None:
        h_val = self.spin_air_h.value()
        dur_s = float(self.spin_air_dur_s.value())
        self.sim.disturbances.configure_air_step(h_conv=h_val, duration_s=dur_s)
        if self.sim.disturbances.air_step_active:
            self.sim.disturbances.set_air_current_step(
                True, h_conv=h_val, duration_s=dur_s, current_time=self.sim.t_sim
            )
        self._update_air_preview()
        self._style_air_button(self.sim.disturbances.air_step_active)

    def _on_air_step_toggled(self, checked: bool) -> None:
        self.sim.disturbances.set_air_current_step(
            active=checked,
            h_conv=self.spin_air_h.value(),
            duration_s=float(self.spin_air_dur_s.value()),
            current_time=self.sim.t_sim
        )
        self._last_air_active = checked
        self._style_air_button(checked)

    def _on_sag_inputs_changed(self) -> None:
        v_target = float(self.spin_sag_v.value())
        dur_s = float(self.spin_sag_dur_s.value())
        self.sim.disturbances.configure_voltage_disturbance(v_target=v_target, duration_s=dur_s)
        if self.sim.disturbances.voltage_sag_active:
            self.sim.disturbances.set_voltage_disturbance(
                True, v_target=v_target, duration_s=dur_s, current_time=self.sim.t_sim
            )
            self._sync_vred_widgets()
        self._update_sag_preview()
        self._style_sag_button(self.sim.disturbances.voltage_sag_active)

    def _on_voltage_sag_toggled(self, checked: bool) -> None:
        self.sim.disturbances.set_voltage_disturbance(
            active=checked,
            v_target=float(self.spin_sag_v.value()),
            duration_s=float(self.spin_sag_dur_s.value()),
            current_time=self.sim.t_sim
        )
        self._last_sag_active = checked
        self.sync_from_simulator()

    def _sync_vred_widgets(self) -> None:
        v_red = int(round(self.sim.params.V_red))
        self.slider_vred.blockSignals(True)
        self.spin_vred.blockSignals(True)
        self.slider_vred.setValue(max(100, min(270, v_red)))
        self.spin_vred.setValue(max(100, min(270, v_red)))
        self.slider_vred.blockSignals(False)
        self.spin_vred.blockSignals(False)
        self._update_vred_label()

    def _on_per_slider_changed(self, val: int) -> None:
        self.spin_per.blockSignals(True)
        self.spin_per.setValue(val)
        self.spin_per.blockSignals(False)
        self.sim.disturbances.set_constant_load(float(val), current_time=self.sim.t_sim)

    def _on_per_spin_changed(self, val: int) -> None:
        self.slider_per.blockSignals(True)
        self.slider_per.setValue(val)
        self.slider_per.blockSignals(False)
        self.sim.disturbances.set_constant_load(float(val), current_time=self.sim.t_sim)

    def set_per_watts(self, val: float) -> None:
        self.slider_per.setValue(int(val))

    def _on_vred_slider_changed(self, val: int) -> None:
        self.spin_vred.blockSignals(True)
        self.spin_vred.setValue(val)
        self.spin_vred.blockSignals(False)
        self._apply_vred(float(val))

    def _on_vred_spin_changed(self, val: int) -> None:
        self.slider_vred.blockSignals(True)
        self.slider_vred.setValue(val)
        self.slider_vred.blockSignals(False)
        self._apply_vred(float(val))

    def _update_vred_label(self) -> None:
        v = self.sim.params.V_red
        var_pct = self.sim.actuator.power_variation_percent
        p_max = self.sim.actuator.max_available_power
        self.lbl_vred.setText(f"Tensión de red V_red: {v:.0f} V ({var_pct:+.1f}% pot. → P_ON={p_max:.0f} W)")

    def _apply_vred(self, v: float) -> None:
        self.sim.params.V_red = v
        is_perturbed = abs(v - self.sim.params.V_nom) > 0.5
        if is_perturbed:
            self.sim.disturbances.voltage_target_v = v
            self.spin_sag_v.blockSignals(True)
            self.spin_sag_v.setValue(int(round(v)))
            self.spin_sag_v.blockSignals(False)
        self.sim.disturbances.voltage_sag_active = is_perturbed
        self._last_sag_active = is_perturbed
        self.btn_voltage_sag.blockSignals(True)
        self.btn_voltage_sag.setChecked(is_perturbed)
        self.btn_voltage_sag.blockSignals(False)
        self._update_sag_preview()
        self._style_sag_button(is_perturbed)
        self._update_vred_label()

    def _on_vnom_changed(self, v_nom: float) -> None:
        was_sag = self.sim.disturbances.voltage_sag_active
        self.sim.params.V_nom = v_nom
        default_sag = round(v_nom * self.sim.params.voltage_sag_factor, 1)
        self.sim.disturbances.voltage_target_v = default_sag
        if was_sag:
            self.sim.disturbances.set_voltage_disturbance(
                True, v_target=default_sag, current_time=self.sim.t_sim
            )
        else:
            self.sim.params.V_red = v_nom
        self.sync_from_simulator()

    def _on_mass_changed(self, val: int) -> None:
        factor = val / 10.0
        self.sim.params.mass_multiplier = factor
        self.lbl_mass_val.setText(f"x{factor:.1f}")

    def _on_hyst_changed(self, val: float) -> None:
        self.sim.params.hysteresis_half_width_deg = val

    def _on_theta_a_changed(self, val: float) -> None:
        self.sim.params.theta_a = val
        # Recalcular potencia P2 según Ley de Enfriamiento de Newton con nuevo T_aire
        self.sim.disturbances.configure_air_step(
            self.spin_air_h.value(), float(self.spin_air_dur_s.value())
        )
        self._update_air_preview()
        self._style_air_button(self.sim.disturbances.air_step_active)

    def _on_fault_timeout_changed(self, val: int) -> None:
        self.sim.params.fault_startup_timeout_s = float(val)
        self.sim.params.fault_startup_hard_timeout_s = float(max(val + 60, val))

    # Modos de falla
    def _on_fault_relay_stuck_on(self, checked: bool) -> None:
        self.sim.actuator.relay_stuck_on = checked

    def _on_fault_relay_stuck_off(self, checked: bool) -> None:
        self.sim.actuator.relay_stuck_off = checked

    def _on_fault_sensor_broken(self, checked: bool) -> None:
        self.sim.safety.sensor_broken = checked
        self.sim.sensor.broken = checked

    def _on_fault_pan_removed(self, checked: bool) -> None:
        self.sim.safety.pan_present = not checked

    def _on_fault_power_outage(self, checked: bool) -> None:
        self.sim.actuator.power_outage = checked
