"""
Ventana Principal de la Aplicación (MainWindow).

Integra todos los módulos gráficos, menús, barras de herramientas,
temporizador de simulación en tiempo real y atajos de teclado.
"""

from __future__ import annotations
import time
import os
from typing import Optional
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
    QTabWidget, QMenuBar, QMenu, QStatusBar, QFileDialog,
    QMessageBox, QApplication, QFrame, QLabel, QPushButton
)
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence, QIcon

from ..autochef.simulator import AutoChefSimulator
from .cooktop_widget import CooktopWidget
from .plots_panel import PlotsPanel
from .controls_panel import ControlsPanel
from .verification_panel import VerificationPanel
from .theory_panel import TheoryPanel


class MainWindow(QMainWindow):
    """
    Ventana principal de escritorio PySide6 para el simulador AutoChef Bosch.
    """

    def __init__(self, simulator: Optional[AutoChefSimulator] = None):
        super().__init__()
        self.sim = simulator if simulator is not None else AutoChefSimulator()

        self.setWindowTitle("Simulador Interactivo AutoChef® - Vitrocerámica Bosch NETP669SUC | UTN FRBA (TPA K4521)")
        self.resize(1440, 920)
        self.setMinimumSize(1100, 700)

        # Variables de temporización
        self.last_wall_time = time.perf_counter()
        self.frame_count = 0
        self.fps_timer = time.perf_counter()
        self.current_fps = 0.0

        self._setup_ui()
        self._setup_menus()
        self._setup_shortcuts()
        self._setup_simulation_timer()

        # Iniciar simulación por defecto
        self.sim.is_running = True

    def _setup_ui(self) -> None:
        """Configura la estructura visual en pestañas y splitters."""
        self.setStyleSheet("QMainWindow { background-color: #111317; color: #E0E5ED; }")
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet("""
            QTabWidget::pane { border: 1px solid #2B303C; background-color: #111317; }
            QTabBar::tab { background: #1C1F26; color: #9AA5B8; padding: 8px 18px; font-weight: bold; border-top-left-radius: 4px; border-top-right-radius: 4px; }
            QTabBar::tab:selected { background: #2A303D; color: #58A6FF; border-bottom: 2px solid #58A6FF; }
            QTabBar::tab:hover { background: #242933; color: #E0E5ED; }
        """)

        # --- PESTAÑA 1: SIMULACIÓN EN VIVO Y CONTROL ---
        tab_live = QWidget()
        h_split = QSplitter(Qt.Orientation.Horizontal, tab_live)

        # Panel Izquierdo: Controles + Animación física de la vitrocerámica
        left_widget = QWidget()
        left_widget.setMinimumWidth(420)
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(4, 4, 4, 4)
        left_layout.setSpacing(6)

        left_splitter = QSplitter(Qt.Orientation.Vertical)
        self.controls_panel = ControlsPanel(self.sim)
        self.controls_panel.simulation_action_triggered.connect(self._handle_sim_action)
        self.cooktop_widget = CooktopWidget(self.sim)

        left_splitter.addWidget(self.cooktop_widget)
        left_splitter.addWidget(self.controls_panel)
        left_splitter.setStretchFactor(0, 5)
        left_splitter.setStretchFactor(1, 5)

        left_layout.addWidget(left_splitter)
        h_split.addWidget(left_widget)

        # Panel Derecho: Gráficos en tiempo real + Resumen de verificación
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(4, 4, 4, 4)
        right_layout.setSpacing(6)

        right_splitter = QSplitter(Qt.Orientation.Vertical)
        self.plots_panel = PlotsPanel(self.sim)
        self.verification_panel = VerificationPanel(self.sim)

        right_splitter.addWidget(self.plots_panel)
        right_splitter.addWidget(self.verification_panel)
        right_splitter.setStretchFactor(0, 7)
        right_splitter.setStretchFactor(1, 3)

        right_layout.addWidget(right_splitter)
        h_split.addWidget(right_widget)

        h_split.setStretchFactor(0, 3)
        h_split.setStretchFactor(1, 7)

        v_box_live = QVBoxLayout(tab_live)
        v_box_live.setContentsMargins(0, 0, 0, 0)
        v_box_live.setSpacing(4)

        # Banner de alerta de falla en vivo (visible automáticamente cuando se dispara E-00..E-06)
        self.fault_banner = QFrame()
        self.fault_banner.setObjectName("FaultBanner")
        self.fault_banner.setStyleSheet("""
            QFrame#FaultBanner {
                background-color: #7F1D1D;
                border: 2px solid #F87171;
                border-radius: 5px;
                margin: 4px 6px 0px 6px;
            }
        """)
        fb_layout = QHBoxLayout(self.fault_banner)
        fb_layout.setContentsMargins(10, 6, 10, 6)
        self.lbl_fault_banner = QLabel("")
        self.lbl_fault_banner.setStyleSheet("color: #FFFFFF; font-weight: bold; font-size: 12px;")
        self.lbl_fault_banner.setWordWrap(True)
        self.btn_banner_rearm = QPushButton("↺ Rearmar Falla")
        self.btn_banner_rearm.setStyleSheet(
            "background-color: #DC2626; color: #FFFFFF; font-weight: bold; padding: 5px 12px; "
            "border: 1px solid #FECACA; border-radius: 4px;"
        )
        self.btn_banner_rearm.clicked.connect(lambda: self._handle_sim_action("clear_fault"))
        fb_layout.addWidget(self.lbl_fault_banner, stretch=1)
        fb_layout.addWidget(self.btn_banner_rearm)
        self.fault_banner.setVisible(False)
        v_box_live.addWidget(self.fault_banner)

        v_box_live.addWidget(h_split)
        self.tabs.addTab(tab_live, "Simulación en Vivo")

        # --- PESTAÑA 2: TEORÍA DE CONTROL ---
        self.theory_panel = TheoryPanel(self.sim)
        self.tabs.addTab(self.theory_panel, "Marco Teórico de Control")

        self.setCentralWidget(self.tabs)

        # Barra de estado inferior
        self.status_bar = QStatusBar()
        self.status_bar.setStyleSheet("background-color: #16191F; color: #8C96A5; font-size: 11px;")
        self.setStatusBar(self.status_bar)
        self._update_status_bar()

    def _setup_menus(self) -> None:
        """Configura la barra de menú con escenarios y exportación."""
        menu_bar = self.menuBar()
        menu_bar.setStyleSheet("""
            QMenuBar { background-color: #181B22; color: #E0E5ED; border-bottom: 1px solid #2B303C; }
            QMenuBar::item:selected { background-color: #2D3340; }
            QMenu { background-color: #1E222B; color: #E0E5ED; border: 1px solid #303644; }
            QMenu::item:selected { background-color: #384255; }
        """)

        # Menú Archivo
        menu_file = menu_bar.addMenu("&Archivo")

        act_save_cfg = QAction("Guardar Configuración JSON...", self)
        act_save_cfg.triggered.connect(self._save_config_dialog)
        menu_file.addAction(act_save_cfg)

        act_load_cfg = QAction("Cargar Configuración JSON...", self)
        act_load_cfg.triggered.connect(self._load_config_dialog)
        menu_file.addAction(act_load_cfg)

        menu_file.addSeparator()

        act_export_csv = QAction("Exportar Historial a CSV...", self)
        act_export_csv.triggered.connect(self._export_csv_dialog)
        menu_file.addAction(act_export_csv)

        act_export_png = QAction("Exportar Gráficos a PNG...", self)
        act_export_png.triggered.connect(self._export_png_dialog)
        menu_file.addAction(act_export_png)

        menu_file.addSeparator()

        act_exit = QAction("Salir", self)
        act_exit.triggered.connect(self.close)
        menu_file.addAction(act_exit)

        # Menú Escenarios Predefinidos
        menu_scenarios = menu_bar.addMenu("&Escenarios del Trabajo")

        scenarios = [
            ("a", "Escenario (a): Arranque (≤ 300 s) y Régimen Nominal (180 °C, banda 175–185 °C)"),
            ("b", "Escenario (b): Corrida Completa Sec. 3.10 (Impulso 3678 W / 15 s + Cambio a 140 °C)"),
            ("c", "Escenario (c): Perturbación 2 — Corriente de Aire / Campana (Escalón 400 W)"),
            ("d", "Escenario (d): Perturbación 3 — Caída de Tensión -10% (220 → 198 V | P = 1782 W)"),
            ("e", "Escenario (e): Cambio de Nivel 180 → 140 °C (Enfriamiento Natural q = 0)"),
            ("f", "Escenario (f): Perturbación Excesiva que Satura el Lazo (1700 W)"),
            ("g", "Escenario (g): Aceite Agregado (Inercia Térmica τ × 2)"),
            ("h", "Escenario (h): Sensor con Ruido Gaussiano y Offset"),
            ("i", "Escenario (i): Relé Pegado en ON → Sobretemperatura 250 °C (E-01)"),
            ("j", "Escenario (j): Sensor Roto / Termopar Abierto (E-02)"),
            ("k", "Escenario (k): Falla por P1 Excesiva — 90 g Congelados → Choque Térmico (E-05)"),
            ("l", "Escenario (l): Falla por P2 Excesiva — Aire h=150 (1200 W) → Timeout Arranque (E-06)"),
            ("m", "Escenario (m): Falla por P3 Excesiva — Subtensión 150 V → Falla Eléctrica (E-03)")
        ]

        for sc_id, sc_name in scenarios:
            act_sc = QAction(sc_name, self)
            act_sc.triggered.connect(lambda checked, s=sc_id: self._load_scenario(s))
            menu_scenarios.addAction(act_sc)

        # Menú Comparación de Corridas
        menu_compare = menu_bar.addMenu("&Comparar")

        act_save_ref = QAction("Guardar corrida actual como Referencia (Traza Gris)", self)
        act_save_ref.triggered.connect(self._save_reference_run)
        menu_compare.addAction(act_save_ref)

        act_clear_ref = QAction("Limpiar traza de Referencia", self)
        act_clear_ref.triggered.connect(self._clear_reference_run)
        menu_compare.addAction(act_clear_ref)

        # Menú Ayuda
        menu_help = menu_bar.addMenu("&Ayuda")
        act_about = QAction("Acerca de este Simulador...", self)
        act_about.triggered.connect(self._show_about_dialog)
        menu_help.addAction(act_about)

    def _setup_shortcuts(self) -> None:
        """Atajos de teclado rápidos (Espacio = Pausa/Play, R = Reiniciar, 1..5 = Niveles, F/C/B = Perturbaciones)."""
        act_toggle_pause = QAction(self)
        act_toggle_pause.setShortcut(QKeySequence(Qt.Key.Key_Space))
        act_toggle_pause.triggered.connect(self._toggle_pause)
        self.addAction(act_toggle_pause)

        act_reset = QAction(self)
        act_reset.setShortcut(QKeySequence("R"))
        act_reset.triggered.connect(lambda: self._handle_sim_action("reset"))
        self.addAction(act_reset)

        for lvl in range(1, 6):
            act_lvl = QAction(self)
            act_lvl.setShortcut(QKeySequence(str(lvl)))
            act_lvl.triggered.connect(lambda checked, l=lvl: self._select_level_shortcut(l))
            self.addAction(act_lvl)

        act_food = QAction(self)
        act_food.setShortcut(QKeySequence("F"))
        act_food.triggered.connect(self.controls_panel.trigger_food_impulse)
        self.addAction(act_food)

        act_air = QAction(self)
        act_air.setShortcut(QKeySequence("C"))
        act_air.triggered.connect(self.controls_panel.btn_air_step.toggle)
        self.addAction(act_air)

        act_sag = QAction(self)
        act_sag.setShortcut(QKeySequence("B"))
        act_sag.triggered.connect(self.controls_panel.btn_voltage_sag.toggle)
        self.addAction(act_sag)

    def _select_level_shortcut(self, level: int) -> None:
        self.sim.set_frying_level(level)
        self.controls_panel.sync_from_simulator()

    def _setup_simulation_timer(self) -> None:
        """Temporizador periódico de animación a 30 ms (~33 FPS)."""
        self.sim_timer = QTimer(self)
        self.sim_timer.setInterval(30)
        self.sim_timer.timeout.connect(self._on_sim_tick)
        self.sim_timer.start()

    def _on_sim_tick(self) -> None:
        """Paso de simulación y refresco de interfaz gráfica."""
        now = time.perf_counter()
        elapsed_real = now - self.last_wall_time
        self.last_wall_time = now

        # Avanzar el simulador en bloques de tiempo
        if self.sim.is_running:
            self.sim.advance_time(elapsed_real)

        # Refrescar widgets gráficos
        self.cooktop_widget.update()
        self.plots_panel.update_plots()
        self.verification_panel.update_verification_panel()
        self.controls_panel.refresh_live_disturbance_buttons()
        self._update_fault_banner()

        # Cálculo de FPS
        self.frame_count += 1
        if now - self.fps_timer >= 1.0:
            self.current_fps = self.frame_count / (now - self.fps_timer)
            self.frame_count = 0
            self.fps_timer = now
            self._update_status_bar()

    def _update_fault_banner(self) -> None:
        """Muestra u oculta el banner superior de alerta cuando se dispara una falla."""
        st = self.sim.safety.status
        if not st.is_safe:
            self.lbl_fault_banner.setText(
                f"⚠ FALLA DETECTADA [{st.error_code}] — {st.error_message} | "
                f"Corte de protección activo (q = 0, P = 0 W). Reduzca la perturbación y rearme la protección."
            )
            if self.fault_banner.isHidden():
                self.fault_banner.setVisible(True)
        else:
            if not self.fault_banner.isHidden():
                self.fault_banner.setVisible(False)

    def _update_status_bar(self) -> None:
        """Actualiza la barra de estado inferior."""
        run_state = "EN EJECUCIÓN ▶" if self.sim.is_running else "PAUSADO ⏸"
        speed = f"{self.sim.speed_multiplier:.0f}x"
        t_sim = f"{self.sim.t_sim:.1f} s"
        q_eff = "ON" if self.sim.actuator.q_effective == 1 else "OFF"
        st = self.sim.safety.status
        fault_txt = f" | ⚠ FALLA {st.error_code}" if not st.is_safe else ""
        self.status_bar.showMessage(
            f"Estado: {run_state} | Velocidad: {speed} | Tiempo simulado: {t_sim} | "
            f"Relé: {q_eff}{fault_txt} | Refresco: {self.current_fps:.1f} FPS"
        )

    def _handle_sim_action(self, action: str) -> None:
        """Ejecuta una acción proveniente del panel de controles."""
        if action == "start":
            self.sim.is_running = True
        elif action == "pause":
            self.sim.is_running = False
        elif action == "step":
            self.sim.is_running = False
            self.sim.step_scan_step_manual()
        elif action == "reset":
            self.sim.reset(self.sim.params.theta_a)
            self.controls_panel.sync_from_simulator()
            self.theory_panel.update_content()
        elif action == "clear_fault":
            # Rearma fallas enclavadas y restablece tensión si estaba fuera de rango seguro
            v_min = self.sim.params.V_nom * self.sim.params.fault_v_min_ratio
            v_max = self.sim.params.V_nom * self.sim.params.fault_v_max_ratio
            if self.sim.params.V_red < v_min or self.sim.params.V_red > v_max:
                self.sim.disturbances.set_voltage_disturbance(False)
            self.sim.safety.clear_latched_fault()
            self.sim.safety.status.is_safe = True
            self.sim.safety.status.error_code = ""
            self.sim.safety.status.error_message = ""
            self.controls_panel.sync_from_simulator()
        elif action == "reset_disturbances":
            self.sim.disturbances.reset()
            self.sim.actuator.relay_stuck_on = False
            self.sim.actuator.relay_stuck_off = False
            self.sim.actuator.power_outage = False
            self.sim.safety.pan_present = True
            self.sim.safety.sensor_broken = False
            self.sim.safety.clear_latched_fault()
            self.sim.sensor.broken = False
            self.controls_panel.sync_from_simulator()
            self.theory_panel.update_content()

        self._update_fault_banner()
        self._update_status_bar()

    def _toggle_pause(self) -> None:
        """Alterna el estado de pausa / ejecución."""
        self.sim.is_running = not self.sim.is_running
        self._update_status_bar()

    def _load_scenario(self, scenario_id: str) -> None:
        """Carga y notifica un escenario didáctico predefinido."""
        desc = self.sim.load_preset_scenario(scenario_id)
        self.controls_panel.sync_from_simulator()
        self.theory_panel.update_content()
        QMessageBox.information(self, "Escenario Predefinido", desc)

    def _save_reference_run(self) -> None:
        """Almacena la corrida actual como traza de comparación."""
        self.sim.save_current_as_reference()
        QMessageBox.information(self, "Comparar Corridas", "Corrida actual guardada como referencia. Se visualizará como traza gris punteada en los gráficos.")

    def _clear_reference_run(self) -> None:
        """Elimina la traza de comparación."""
        self.sim.clear_reference()

    def _save_config_dialog(self) -> None:
        """Diálogo para guardar la configuración de parámetros en JSON."""
        file_path, _ = QFileDialog.getSaveFileName(self, "Guardar Parámetros", "autochef_config.json", "Archivos JSON (*.json)")
        if file_path:
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(self.sim.params.to_json())
            QMessageBox.information(self, "Configuración Guardada", f"Parámetros exportados a '{file_path}'.")

    def _load_config_dialog(self) -> None:
        """Diálogo para cargar parámetros desde JSON."""
        file_path, _ = QFileDialog.getOpenFileName(self, "Cargar Parámetros", "", "Archivos JSON (*.json)")
        if file_path and os.path.exists(file_path):
            with open(file_path, "r", encoding="utf-8") as f:
                json_data = f.read()
            self.sim.params = self.sim.params.from_json(json_data)
            self.sim.reset()
            self.controls_panel.sync_from_simulator()
            self.theory_panel.update_content()
            QMessageBox.information(self, "Configuración Cargada", f"Parámetros cargados desde '{file_path}'.")

    def _export_csv_dialog(self) -> None:
        """Diálogo para exportar el historial a CSV."""
        file_path, _ = QFileDialog.getSaveFileName(self, "Exportar Datos a CSV", "simulacion_autochef.csv", "Archivos CSV (*.csv)")
        if file_path:
            self.sim.export_to_csv(file_path)
            QMessageBox.information(self, "Exportación Exitosa", f"Historial exportado a '{file_path}'.")

    def _export_png_dialog(self) -> None:
        """Diálogo para exportar los gráficos a una imagen PNG."""
        file_path, _ = QFileDialog.getSaveFileName(self, "Exportar Gráficos", "graficos_autochef.png", "Imágenes PNG (*.png)")
        if file_path:
            # Capturar pixmap de la ventana de gráficos
            pixmap = self.plots_panel.win_temporal.grab()
            pixmap.save(file_path, "PNG")
            QMessageBox.information(self, "Exportación Exitosa", f"Gráfico exportado a '{file_path}'.")

    def _show_about_dialog(self) -> None:
        """Diálogo institucional de la materia y autoría."""
        QMessageBox.about(
            self,
            "Acerca del Simulador AutoChef",
            "<b>Simulador del Lazo de Control AutoChef® (Bosch NETP669SUC)</b><br><br>"
            "<b>Materia:</b> Tecnologías de Automatización (Teoría de Control)<br>"
            "<b>Carrera:</b> Ingeniería en Sistemas de Información<br>"
            "<b>Universidad:</b> Universidad Tecnológica Nacional - Facultad Regional Buenos Aires (UTN FRBA)<br>"
            "<b>Comisión:</b> K4521 - Turno Mañana<br>"
            "<b>Profesor:</b> Omar Civale<br><br>"
            "<b>Atajos de teclado:</b><br>"
            "• <code>Espacio</code>: Pausar / Reanudar | <code>R</code>: Reiniciar<br>"
            "• <code>1..5</code>: Niveles de fritura (Nivel 5 = 180 °C / 0,900 V)<br>"
            "• <code>F</code>: Perturbación 1 — Alimento congelado (Impulso 3678 W / 15 s)<br>"
            "• <code>C</code>: Perturbación 2 — Campana / Aire (Escalón 400 W)<br>"
            "• <code>B</code>: Perturbación 3 — Caída de tensión -10% (198 V / 1782 W)<br><br>"
            "<i>Desarrollado para verificar en tiempo real la interrelación de todas las señales del lazo "
            "(θo, f, e, q, P, Per), la compensación de perturbaciones y los criterios de diseño (v2).</i>"
        )

