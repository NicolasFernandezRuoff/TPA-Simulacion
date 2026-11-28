"""
Suite de Pruebas Unitarias y de Integración (pytest) para el simulador AutoChef (v2).

Verifica:
1. Exactitud de las ecuaciones analíticas de planta (τ = 750 s, Rth = 0.235) y sensor (τs = 8 s).
2. Lógica del controlador ON/OFF con histéresis (umbrales 0.875 V y 0.925 V, todos los niveles).
3. Relación física cuadrática de potencia con la tensión P ∝ V² (incluyendo 220 → 198 V = 1782 W).
4. Nuevo criterio de arranque: 25 °C -> 175 °C en <= 300 s (~257 s) y primer corte en f = 0.925 V.
5. Régimen permanente oscilando en la banda 175–185 °C (0.875–0.925 V).
6. Perturbación 1 (Impulso alimento congelado 3678 W / 15 s): caída por debajo de 175 °C (< 170 °C),
   relé clavado en q = 1 de forma continua hasta cruzar 185 °C y reanudación del régimen.
7. Perturbación 2 (Escalón corriente de aire 400 W): enfriamiento más rápido en OFF, pendiente más
   suave en ON (1800 W netos) y mayor ciclo de trabajo d.
8. Perturbación 3 (Caída de tensión -10 %: 220 -> 198 V): P = 1782 W en ON, P = 0 W en OFF, mayor
   tiempo de recuperación.
9. Descenso de temperatura con q = 0 continuo ante cambio de nivel hacia abajo (180 -> 140 °C).
10. Enclavamientos de seguridad (sobretemperatura E-01, retiro sartén E-04, sensor roto E-02).
11. Saturación del lazo ante carga excesiva (Per = 1700 W) y dictámenes de VerificationEngine.
"""

import math
import pytest
import numpy as np
from autochef_sim.autochef.params import SimulationParams
from autochef_sim.autochef.plant import ThermalPlant
from autochef_sim.autochef.sensor import ThermocoupleSensor
from autochef_sim.autochef.controller import OnOffHysteresisController
from autochef_sim.autochef.actuator import RadiantActuator
from autochef_sim.autochef.simulator import AutoChefSimulator
from autochef_sim.autochef.metrics import CriterionStatus


def test_plant_exact_analytical_step():
    """Verifica que la integración de la planta coincida con la solución diferencial exacta."""
    params = SimulationParams(theta_a=25.0, Rth=0.235, tau=750.0)
    plant = ThermalPlant(params)
    plant.reset(25.0)

    dt = 10.0
    P = 2200.0
    Per = 0.0

    for _ in range(10):
        plant.step(dt=dt, P=P, Per=Per)

    t_total = 100.0
    theta_expected = 25.0 + 0.235 * 2200.0 * (1.0 - math.exp(-t_total / 750.0))
    assert abs(plant.temperature - theta_expected) < 1e-4


def test_sensor_exact_analytical_step():
    """Verifica que el transductor siga exactamente H(s) = 0.005 / (8s + 1)."""
    params = SimulationParams(Kh=0.005, tau_s=8.0, theta_a=25.0)
    sensor = ThermocoupleSensor(params)
    sensor.reset(25.0)

    theta_o = 180.0
    dt = 1.0
    for _ in range(8):
        sensor.step_continuous(dt=dt, theta_o=theta_o)

    f_0 = 0.005 * 25.0
    f_inf = 0.005 * 180.0
    f_expected = f_inf + (f_0 - f_inf) * math.exp(-8.0 / 8.0)
    assert abs(sensor.continuous_voltage - f_expected) < 1e-4


def test_controller_hysteresis_thresholds():
    """Verifica los umbrales de conmutación 0.875 V (ON) y 0.925 V (OFF) y la zona de memoria."""
    params = SimulationParams(Kh=0.005, hysteresis_half_width_deg=5.0)
    controller = OnOffHysteresisController(params)
    controller.reset()
    controller.set_level(5)  # Ref 180 °C -> θi = 0.900 V, e_band = 0.025 V

    assert controller.compute_control_order(f_k=0.125, current_time=0.0, real_temp=25.0) == 1
    assert controller.compute_control_order(f_k=0.850, current_time=200.0, real_temp=170.0) == 1
    assert controller.compute_control_order(f_k=0.900, current_time=260.0, real_temp=180.0) == 1
    assert controller.compute_control_order(f_k=0.925, current_time=286.0, real_temp=185.0) == 0
    assert controller.compute_control_order(f_k=0.900, current_time=310.0, real_temp=180.0) == 0
    assert controller.compute_control_order(f_k=0.875, current_time=340.0, real_temp=175.0) == 1


def test_actuator_power_voltage_squared():
    """Verifica P ∝ V², incluyendo la Perturbación 3 (220 V -> 198 V = 1782 W)."""
    # 1. Caso Perturbación 3 (220 V nominal -> -10% = 198 V)
    params_220 = SimulationParams(P_ON=2200.0, V_nom=220.0)
    act_220 = RadiantActuator(params_220)
    params_220.V_red = 220.0
    assert abs(act_220.update(q_order=1, dt=1.0) - 2200.0) < 1e-3

    params_220.V_red = 198.0
    assert abs(act_220.update(q_order=1, dt=1.0) - 1782.0) < 1e-3
    assert act_220.update(q_order=0, dt=1.0) == 0.0  # En OFF sigue 0 W

    # 2. Caso Bosch 240 V nominal (208 V y 264 V)
    params_240 = SimulationParams(P_ON=2200.0, V_nom=240.0)
    act_240 = RadiantActuator(params_240)
    params_240.V_red = 208.0
    assert abs(act_240.update(q_order=1, dt=1.0) - 2200.0 * (208.0 / 240.0) ** 2) < 1e-3
    params_240.V_red = 264.0
    assert abs(act_240.update(q_order=1, dt=1.0) - 2200.0 * (264.0 / 240.0) ** 2) < 1e-3


def test_startup_time_under_300s():
    """Verifica el nuevo criterio: 25 °C -> 175 °C en <= 300 s (ideal 240-290 s) y corte en f=0.925 V."""
    sim = AutoChefSimulator()
    sim.reset(25.0)
    sim.controller.set_level(5)

    dt = sim.params.dt_sim
    t_175 = None
    first_off_t = None
    while sim.t_sim < 350.0:
        prev_q = sim.actuator.q_effective
        sim.step_single_substep(dt)
        if t_175 is None and sim.plant.temperature >= 175.0:
            t_175 = sim.t_sim
        if prev_q == 1 and sim.actuator.q_effective == 0 and first_off_t is None:
            first_off_t = sim.t_sim
            break

    assert t_175 is not None
    assert 240.0 <= t_175 <= 290.0  # ~257.0 s
    assert t_175 <= 300.0
    assert first_off_t is not None and first_off_t <= 300.0
    assert sim.sensor.continuous_voltage >= 0.925


def test_food_impulse_3678w_recovery_behavior():
    """
    Verifica el comportamiento obligatorio ante el impulso de 3678 W / 15 s (Sec. 3.7 y 3.9):
    1. Cae abruptamente por debajo de 175 °C (al menos <= 170 °C).
    2. Fija q = 1 de forma continua durante y después del impulso.
    3. Sube de forma ininterrumpida en q = 1 hasta cruzar 185 °C (f = 0.925 V).
    4. Recién al cruzar 185 °C conmuta a q = 0 y reanuda la oscilación de régimen.
    """
    sim = AutoChefSimulator()
    sim.reset(25.0)
    sim.controller.set_level(5)
    t_imp = 750.0
    sim.disturbances.set_timed_pulse(magnitude_w=3678.0, start_time=t_imp, duration=15.0)

    dt = sim.params.dt_sim
    n_steps = int(round(1150.0 / dt))
    for _ in range(n_steps):
        sim.step_single_substep(dt)

    data = sim.get_history_arrays()
    t = data["t"]
    theta_o = data["theta_o"]
    f = data["f_cont"]
    q = data["q"]

    # Durante e inmediatamente después del impulso [750, 780 s]
    imp_window = (t >= t_imp) & (t <= t_imp + 30.0)
    min_theta_imp = float(np.min(theta_o[imp_window]))
    assert min_theta_imp <= 170.0  # Cae hasta ~163.0 °C

    # Rampa de recuperación post-impulso (desde t = 765 s hasta primer q == 0)
    post_mask = t >= (t_imp + 15.0)
    t_post = t[post_mask]
    q_post = q[post_mask]
    f_post = f[post_mask]

    off_indices = np.where(q_post == 0)[0]
    assert len(off_indices) > 0
    first_off_idx = int(off_indices[0])

    # Debe permanecer trabado en q = 1 sin interrupciones hasta llegar a f >= 0.925 V (185 °C)
    assert np.all(q_post[:first_off_idx] == 1)
    assert f_post[first_off_idx] >= 0.9245

    # Luego de la recuperación (t entre 850 y 1100 s), reanuda la oscilación normal
    steady_after = (t >= 850.0) & (t <= 1100.0)
    assert np.any(q[steady_after] == 0) and np.any(q[steady_after] == 1)
    assert 175.0 <= float(np.mean(theta_o[steady_after])) <= 185.0


def test_air_current_step_400w():
    """
    Verifica Perturbación 2 (Escalón 400 W por campana / corriente de aire):
    - Per = 400 W continuo en nodo suma.
    - Aumenta el ciclo de trabajo d (de ~28% a ~48%).
    - Mantiene el régimen oscilatorio estable alrededor de 180 °C.
    """
    sim = AutoChefSimulator()
    sim.reset(25.0)
    sim.controller.set_level(5)

    dt = sim.params.dt_sim
    # Régimen nominal hasta t = 700 s
    for _ in range(int(round(700.0 / dt))):
        sim.step_single_substep(dt)

    # Activar campana 400 W hasta t = 1300 s
    sim.disturbances.set_air_current_step(True)
    for _ in range(int(round(600.0 / dt))):
        sim.step_single_substep(dt)

    data = sim.get_history_arrays()
    t = data["t"]
    q = data["q"]
    per = data["Per"]
    theta_o = data["theta_o"]

    nom_mask = (t >= 350.0) & (t <= 690.0)
    air_mask = (t >= 800.0) & (t <= 1280.0)

    duty_nom = float(np.mean(q[nom_mask]))
    duty_air = float(np.mean(q[air_mask]))

    assert np.all(per[air_mask] == 400.0)
    assert duty_air > duty_nom + 0.12  # ~28% -> ~48%
    assert 175.0 <= float(np.mean(theta_o[air_mask])) <= 185.0


def test_voltage_sag_10pct_1782w():
    """
    Verifica Perturbación 3 (Caída de red -10%: 220 -> 198 V => P = 1782 W en ON):
    - P entregada = 1782 W en q=1 y 0 W en q=0 (sin restar en OFF).
    - Mayor ciclo de trabajo d y mayor tiempo de arranque / recuperación.
    """
    sim = AutoChefSimulator()
    sim.reset(25.0)
    sim.controller.set_level(5)
    sim.disturbances.set_voltage_sag_10pct(True)

    dt = sim.params.dt_sim
    for _ in range(int(round(900.0 / dt))):
        sim.step_single_substep(dt)

    data = sim.get_history_arrays()
    p = data["P"]
    q = data["q"]
    per = data["Per"]

    assert np.all(per == 0.0)
    assert np.allclose(p[q == 1], 1782.0, atol=1e-2)
    assert np.all(p[q == 0] == 0.0)

    # En régimen con tensión reducida, el ciclo de trabajo sube (~660 / 1782 = 37%)
    mask_ss = data["t"] >= 500.0
    duty_sag = float(np.mean(q[mask_ss]))
    assert 0.32 <= duty_sag <= 0.44


def test_level_down_natural_cooling():
    """Verifica que al bajar de nivel el relé permanezca en q = 0 durante todo el descenso."""
    sim = AutoChefSimulator()
    sim.reset(25.0)
    sim.controller.set_level(5)

    dt = sim.params.dt_sim
    while sim.t_sim < 600.0:
        sim.step_single_substep(dt)

    sim.controller.set_level(3)
    target_band_max = 140.0 + sim.params.hysteresis_half_width_deg

    # Avanzar hasta 1 ciclo SCAN (<= Ts) para que el microcontrolador procese el cambio de consigna
    for _ in range(int(round(sim.params.Ts / dt))):
        sim.step_single_substep(dt)

    q_values_during_drop = []
    while sim.plant.temperature > target_band_max and sim.t_sim < 1200.0:
        sim.step_single_substep(dt)
        q_values_during_drop.append(sim.actuator.q_effective)

    assert len(q_values_during_drop) > 0
    assert all(q == 0 for q in q_values_during_drop)
    assert sim.plant.temperature <= target_band_max


def test_safety_relay_stuck_on_overtemperature():
    """Verifica que si el relé queda pegado en ON, el lazo alcanza el límite de seguridad (250 °C)."""
    sim = AutoChefSimulator()
    sim.reset(25.0)
    sim.controller.set_level(5)
    sim.actuator.relay_stuck_on = True

    dt = sim.params.dt_sim
    while sim.plant.temperature < 250.0 and sim.t_sim < 1500.0:
        sim.step_single_substep(dt)

    assert sim.plant.temperature >= 250.0
    _, status = sim.safety.evaluate_safety(
        q_candidate=1,
        real_temp=sim.plant.temperature,
        feedback_v=sim.sensor.continuous_voltage,
        zone_enabled=True,
        is_heating_order=True
    )
    assert not status.is_safe
    assert status.error_code == "E-01"


def test_safety_pan_removed():
    """Verifica que al retirar la sartén el sistema corte la potencia y muestre el enclavamiento."""
    sim = AutoChefSimulator()
    sim.reset(25.0)
    sim.safety.pan_present = False

    q_safe, status = sim.safety.evaluate_safety(
        q_candidate=1,
        real_temp=180.0,
        feedback_v=0.800,
        zone_enabled=True,
        is_heating_order=True
    )
    assert q_safe == 0
    assert not status.is_safe
    assert status.error_code == "E-04"


def test_safety_sensor_broken():
    """Verifica que si el termopar se rompe (circuito abierto), se fuerce q = 0 y error E-02."""
    sim = AutoChefSimulator()
    sim.reset(25.0)
    sim.safety.sensor_broken = True

    q_safe, status = sim.safety.evaluate_safety(
        q_candidate=1,
        real_temp=180.0,
        feedback_v=0.0,
        zone_enabled=True,
        is_heating_order=True
    )
    assert q_safe == 0
    assert not status.is_safe
    assert status.error_code == "E-02"


def test_loop_saturation_with_excessive_load():
    """Verifica que una perturbación de 1700 W (> 1540 W sostenibles) sature el lazo."""
    sim = AutoChefSimulator()
    sim.reset(25.0)
    sim.controller.set_level(5)

    dt = sim.params.dt_sim
    while sim.t_sim < 550.0:
        sim.step_single_substep(dt)

    sim.disturbances.set_constant_load(1700.0)
    while sim.t_sim < 1150.0:
        sim.step_single_substep(dt)

    assert sim.plant.temperature < 170.0
    assert sim.orchestrator.q_logic == 1


def test_verification_engine_full_scenario_pass():
    """Verifica que la corrida completa de la Sec. 3.9 apruebe (PASS) los 6 criterios."""
    sim = AutoChefSimulator()
    sim.load_preset_scenario("b")

    dt = sim.params.dt_sim
    for _ in range(int(round(1800.0 / dt))):
        sim.step_single_substep(dt)

    last_idx = sim.buf_count - 1
    results = sim.metrics.evaluate_all_criteria(
        current_time=sim.t_sim,
        theta_o=sim.buf_theta_o[last_idx],
        T_med=sim.buf_T_measured[last_idx],
        f=sim.buf_f_cont[last_idx],
        e=sim.buf_e[last_idx],
        q=int(sim.buf_q[last_idx]),
        P=sim.buf_P[last_idx],
        Per=sim.buf_Per[last_idx],
        V_red=sim.params.V_red,
        current_level=sim.controller.current_level,
    )
    assert len(results) == 6
    assert all(r.status == CriterionStatus.PASS for r in results)
    assert "300" in results[0].target_str
    assert "175" in results[2].details and "185" in results[2].details


def test_editable_disturbance_physical_inputs_and_durations():
    """Verifica el cálculo físico desde entradas editables (g, h, V) y la expiración por duración."""
    sim = AutoChefSimulator()
    sim.reset(25.0)
    dt = sim.params.dt_sim

    # P1: 18.1 g en 15 s => ~3678 W; 36.2 g en 15 s => ~7356 W; 18.1 g en 30 s => ~1839 W
    q_nom, p_nom = sim.params.compute_food_impulse(18.1, 15.0)
    assert abs(q_nom - 55157.94) < 5.0
    assert abs(p_nom - 3677.2) < 2.0
    _, p_double_mass = sim.params.compute_food_impulse(36.2, 15.0)
    assert abs(p_double_mass - 2.0 * p_nom) < 1.0
    _, p_double_dur = sim.params.compute_food_impulse(18.1, 30.0)
    assert abs(p_double_dur - 0.5 * p_nom) < 1.0

    # P2: convección h = 50 -> 400 W; h = 100 -> 800 W; duración finita de 20 s
    assert abs(sim.params.compute_air_step_power(50.0) - 400.0) < 0.5
    assert abs(sim.params.compute_air_step_power(100.0) - 800.0) < 0.5
    sim.disturbances.set_air_current_step(True, h_conv=75.0, duration_s=20.0, current_time=sim.t_sim)
    assert sim.disturbances.air_step_active
    assert abs(sim.disturbances.compute_current_disturbance(sim.t_sim) - 600.0) < 0.5
    for _ in range(int(round(22.0 / dt))):
        sim.step_single_substep(dt)
    assert not sim.disturbances.air_step_active
    assert sim.disturbances.current_air_Per == 0.0

    # P3: tensión V_real = 198 V con duración finita de 15 s -> restaura V_nom automáticamente
    sim.disturbances.set_voltage_disturbance(True, v_target=198.0, duration_s=15.0, current_time=sim.t_sim)
    assert sim.disturbances.voltage_sag_active
    assert abs(sim.params.V_red - 198.0) < 0.1
    for _ in range(int(round(17.0 / dt))):
        sim.step_single_substep(dt)
    assert not sim.disturbances.voltage_sag_active
    assert abs(sim.params.V_red - sim.params.V_nom) < 0.1


def test_fault_e05_excessive_food_thermal_shock():
    """Verifica que una perturbación P1 extrema (90 g en 15 s) dispare falla enclavada E-05 (q=0)."""
    sim = AutoChefSimulator()
    sim.reset(25.0)
    sim.controller.set_level(5)
    dt = sim.params.dt_sim

    # Alcanzar régimen permanente primero
    for _ in range(int(round(450.0 / dt))):
        sim.step_single_substep(dt)
    assert sim.safety.status.is_safe

    # Disparar 90 g en 15 s (~18284 W) -> choque/desplome térmico E-05
    sim.disturbances.trigger_frozen_food_impulse(current_time=sim.t_sim, mass_g=90.0, duration_s=15.0)
    for _ in range(int(round(25.0 / dt))):
        sim.step_single_substep(dt)

    assert not sim.safety.status.is_safe
    assert sim.safety.status.error_code == "E-05"
    assert sim.actuator.q_effective == 0
    assert sim.safety.has_latched_fault

    # Rearme manual limpia la falla
    sim.safety.clear_latched_fault()
    assert not sim.safety.has_latched_fault


def test_fault_e06_startup_timeout_excessive_air():
    """Verifica que una P2 extrema en arranque (h=150 -> 1200 W) dispare E-06 a los 300 s."""
    sim = AutoChefSimulator()
    sim.reset(25.0)
    sim.controller.set_level(5)
    sim.disturbances.set_air_current_step(True, h_conv=150.0, duration_s=0.0, current_time=0.0)

    dt = sim.params.dt_sim
    for _ in range(int(round(310.0 / dt))):
        sim.step_single_substep(dt)

    assert not sim.safety.status.is_safe
    assert sim.safety.status.error_code == "E-06"
    assert sim.actuator.q_effective == 0


def test_fault_e03_critical_line_voltage():
    """Verifica que una variación crítica de tensión (150 V o 260 V) dispare falla eléctrica E-03."""
    sim = AutoChefSimulator()
    sim.reset(25.0)
    sim.controller.set_level(5)
    sim.disturbances.set_voltage_disturbance(True, v_target=150.0, duration_s=0.0, current_time=0.0)

    dt = sim.params.dt_sim
    for _ in range(int(round(2.0 / dt))):
        sim.step_single_substep(dt)

    assert not sim.safety.status.is_safe
    assert sim.safety.status.error_code == "E-03"
    assert sim.actuator.q_effective == 0

    # Probar también sobretensión crítica (260 V > 253 V)
    sim.reset(25.0)
    sim.disturbances.set_voltage_disturbance(True, v_target=260.0, duration_s=0.0, current_time=0.0)
    for _ in range(int(round(2.0 / dt))):
        sim.step_single_substep(dt)
    assert not sim.safety.status.is_safe
    assert sim.safety.status.error_code == "E-03"
    assert sim.actuator.q_effective == 0
