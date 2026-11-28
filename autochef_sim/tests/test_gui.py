"""
Pruebas de la Interfaz Gráfica (PySide6) en modo offscreen (v2).
"""

import os
import sys
import pytest

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import QApplication
from autochef_sim.gui.main_window import MainWindow


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def test_main_window_instantiation_and_tick(qapp):
    win = MainWindow()
    assert win is not None
    for _ in range(5):
        win._on_sim_tick()
    assert win.sim.t_sim > 0.0


def test_main_window_scenarios(qapp):
    win = MainWindow()
    for sc in ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m"]:
        win.sim.load_preset_scenario(sc)
        win.controls_panel.sync_from_simulator()
        win._on_sim_tick()
    assert True


def test_main_window_actions_and_disturbances(qapp):
    win = MainWindow()
    win._handle_sim_action("pause")
    assert not win.sim.is_running
    win._handle_sim_action("start")
    assert win.sim.is_running

    # Activar las 3 perturbaciones desde ControlsPanel
    win.controls_panel.btn_food_impulse.click()
    assert win.sim.disturbances.is_impulse_active(win.sim.t_sim)

    win.controls_panel.btn_air_step.setChecked(True)
    assert win.sim.disturbances.air_step_active
    assert win.sim.disturbances.compute_current_disturbance(win.sim.t_sim) >= 400.0

    win.controls_panel.btn_voltage_sag.setChecked(True)
    assert win.sim.disturbances.voltage_sag_active
    assert abs(win.sim.params.V_red - 198.0) < 0.5
    assert abs(win.sim.actuator.max_available_power - 1782.0) < 1.0

    # Restablecer solo perturbaciones
    win._handle_sim_action("reset_disturbances")
    assert not win.sim.disturbances.air_step_active
    assert not win.sim.disturbances.voltage_sag_active
    assert abs(win.sim.params.V_red - win.sim.params.V_nom) < 0.5

    # Reiniciar
    win._handle_sim_action("reset")
    assert win.sim.t_sim == 0.0


def test_verification_panel_displays_required_variables(qapp):
    win = MainWindow()
    win._on_sim_tick()
    win.verification_panel.update_verification_panel()
    labels = [
        win.verification_panel.table_metrics.item(r, 0).text()
        for r in range(win.verification_panel.table_metrics.rowCount())
    ]
    joined = " ".join(labels)
    for token in ["θo", "f(t)", "e [V]", "q [0/1]", "P [W]", "Per [W]"]:
        assert token in joined


def test_gui_editable_disturbances_and_fault_banner(qapp):
    """Verifica edición de gramos, convección h, tensión V, duraciones y banner de falla en GUI."""
    win = MainWindow()

    # Editar P1 en gramos y duración
    win.controls_panel.spin_food_mass_g.setValue(44.0)
    win.controls_panel.spin_food_dur_s.setValue(20.0)
    win.controls_panel.btn_food_impulse.click()
    assert abs(win.sim.disturbances.food_mass_g - 44.0) < 0.1
    assert abs(win.sim.disturbances.food_duration_s - 20.0) < 0.1
    assert win.sim.disturbances.is_impulse_active(win.sim.t_sim)

    # Editar P2 en coeficiente h y duración
    win.controls_panel.spin_air_h.setValue(100.0)
    win.controls_panel.spin_air_dur_s.setValue(60)
    win.controls_panel.btn_air_step.setChecked(True)
    assert abs(win.sim.disturbances.air_step_watts - 800.0) < 1.0
    assert abs(win.sim.disturbances.air_step_duration_s - 60.0) < 0.1

    # Editar P3 a subtensión crítica (150 V) y verificar aparición del banner de falla E-03
    win.controls_panel.spin_sag_v.setValue(150)
    win.controls_panel.btn_voltage_sag.setChecked(True)
    for _ in range(40):
        win.sim.step_single_substep(win.sim.params.dt_sim)
    win._update_fault_banner()
    assert not win.sim.safety.status.is_safe
    assert win.sim.safety.status.error_code == "E-03"
    assert not win.fault_banner.isHidden()

    # Rearmar falla desde acción de interfaz
    win._handle_sim_action("clear_fault")
    assert win.sim.safety.status.is_safe
    assert win.fault_banner.isHidden()


def test_plots_panel_no_phase_plot_and_proper_y_framing(qapp):
    """Verifica que no exista el diagrama de ciclo límite y que los gráficos de tensión y error encuadren bien."""
    win = MainWindow()
    assert not hasattr(win.plots_panel, "win_phase")
    assert not hasattr(win.plots_panel, "p_hyst")

    # Simular hasta régimen permanente (t = 650 s) y actualizar gráficos
    dt = win.sim.params.dt_sim
    for _ in range(int(round(650.0 / dt))):
        win.sim.step_single_substep(dt)
    win.plots_panel.update_plots()

    # Verificar que Tensión (plot 2) contenga la banda 0.875–0.925 V y todas las lecturas de f(t)
    v_min, v_max = win.plots_panel.p_volt.viewRange()[1]
    assert v_min < 0.875 and v_max > 0.925

    # Verificar que Error (plot 3) contenga la banda ±0.025 V y no quede pegado en 800 mV
    e_min, e_max = win.plots_panel.p_error.viewRange()[1]
    assert e_min < -0.025 and e_max > 0.025
