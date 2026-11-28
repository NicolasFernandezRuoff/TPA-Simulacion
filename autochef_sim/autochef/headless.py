"""
Módulo de Simulación Headless (Línea de Comandos / Sin Interfaz Gráfica).

Ejecuta el escenario completo de la Sección 3.9 (Valores estables y transitorios)
del Trabajo Práctico (Versión Final v2), verifica los 6 criterios de diseño,
exporta datos CSV y genera la figura multipanel de alta resolución.
"""

from __future__ import annotations
import sys
import argparse
import numpy as np
import matplotlib.pyplot as plt
from typing import Optional
from .params import SimulationParams
from .simulator import AutoChefSimulator
from .metrics import CriterionStatus


def run_figura_4_scenario(
    total_time: float = 1800.0,
    output_png: str = "figura_4_reproducida.png",
    output_csv: Optional[str] = "simulacion_autochef.csv"
) -> AutoChefSimulator:
    """
    Reproduce las 4 etapas de la Sección 3.9 del Trabajo Práctico (v2):
    1. Etapa 1 (t = 0 a ~286 s): Arranque desde 25 °C con q = 1 continuo (2200 W),
       cruzando 175 °C en <= 300 s (~257 s) y subiendo hasta cortar por primera vez en 185 °C (0.925 V).
    2. Etapa 2 (t = ~286 a 750 s): Régimen permanente oscilando en la banda 175–185 °C (0.875–0.925 V).
    3. Etapa 3 (t = 750 a 1200 s): Perturbación por impulso de alimento congelado (Per = 3678 W, Δt = 15 s).
       La temperatura cae por debajo de 175 °C (~163 °C); el relé permanece trabado en q = 1 continuo
       (2200 W) trazando una rampa de subida ininterrumpida hasta 185 °C (t ≈ 818 s), donde recién corta
       a q = 0 y reanuda el régimen permanente.
    4. Etapa 4 (t = 1200 a 1800 s): Cambio a Nivel 3 (140 °C / 0.700 V), enfriamiento puramente natural
       con q = 0 continuo y nuevo régimen estable en 135–145 °C.
    """
    sim = AutoChefSimulator()
    sim.reset(initial_temp=25.0)
    sim.controller.set_level(5)

    t_impulse = 750.0 if total_time >= 1200.0 else max(350.0, total_time * 0.4)
    t_level_drop = 1200.0 if total_time >= 1500.0 else total_time * 0.7

    # Perturbación 1 (Sección 3.7): impulso de alimento congelado 3678 W durante 15 s
    sim.disturbances.set_timed_pulse(
        magnitude_w=sim.params.food_impulse_power_w,
        start_time=t_impulse,
        duration=sim.params.food_impulse_duration_s,
    )

    dt = sim.params.dt_sim
    n_steps = int(round(total_time / dt))

    print(f"[HEADLESS] Ejecutando simulación de {total_time:.0f} s (dt = {dt*1000:.0f} ms, {n_steps} pasos)...")

    level_dropped = False
    for _ in range(n_steps):
        if not level_dropped and sim.t_sim >= t_level_drop:
            sim.controller.set_level(3)
            level_dropped = True
        sim.step_single_substep(dt)

    print(f"[HEADLESS] Simulación finalizada exitosamente en t = {sim.t_sim:.1f} s.")

    if output_csv:
        sim.export_to_csv(output_csv)
        print(f"[HEADLESS] Datos exportados a '{output_csv}'.")

    data = sim.get_history_arrays()
    _generate_figura_4_plot(data, sim.params, output_png, t_impulse=t_impulse, t_level_drop=t_level_drop)
    print(f"[HEADLESS] Gráfico exportado a '{output_png}'.")

    _print_verification_summary(sim)
    return sim


def _generate_figura_4_plot(
    data: dict,
    params: SimulationParams,
    filename: str,
    t_impulse: float = 750.0,
    t_level_drop: float = 1200.0
) -> None:
    """Genera el gráfico multipanel de la Sección 3.9 (Valores estables y transitorios)."""
    t = data["t"]
    theta_o = data["theta_o"]
    T_med = data["T_measured"]
    T_ref = data["T_ref"]
    f_cont = data["f_cont"]
    f_samp = data["f_samp"]
    e = data["e"]
    q = data["q"]
    P = data["P"]
    Per = data["Per"]

    # Localizar hitos reales para anotaciones exactas
    idx_175 = int(np.argmax(theta_o >= 175.0)) if np.any(theta_o >= 175.0) else 0
    t_175 = float(t[idx_175])

    imp_dur = params.food_impulse_duration_s
    imp_mask = (t >= t_impulse) & (t <= t_impulse + 100.0)
    if np.any(imp_mask):
        t_win = t[imp_mask]
        th_win = theta_o[imp_mask]
        q_win = q[imp_mask]
        min_idx = int(np.argmin(th_win))
        t_min_imp = float(t_win[min_idx])
        th_min_imp = float(th_win[min_idx])
        # Primer instante post-impulso donde q vuelve a 0 (cruce por 185 °C)
        post_imp = t_win >= (t_impulse + imp_dur)
        off_candidates = np.where(post_imp & (q_win == 0))[0]
        t_rec_off = float(t_win[off_candidates[0]]) if len(off_candidates) > 0 else t_impulse + 70.0
    else:
        t_min_imp, th_min_imp, t_rec_off = t_impulse + 15.0, 165.0, t_impulse + 70.0

    fig, axes = plt.subplots(
        5, 1, figsize=(15, 15), sharex=True,
        gridspec_kw={"height_ratios": [2.8, 1.2, 1.1, 1.2, 1.3]}
    )
    fig.suptitle(
        "Simulador AutoChef® (Bosch NETP669SUC) — Sección 3.9: Valores Estables y Transitorios",
        fontsize=14, fontweight="bold", y=0.985
    )

    # ---------------- PANEL 1: TEMPERATURA ----------------
    ax0 = axes[0]
    ax0.plot(t, theta_o, color="#D62728", linestyle="-", label="θo(t) Real sartén [°C]", linewidth=1.8, zorder=4)
    ax0.plot(t, T_med, color="#1F77B4", linestyle="--", label="T_med(t) Sensor f/Kh [°C] (τs = 8 s)", linewidth=1.3, alpha=0.9, zorder=5)
    ax0.plot(t, T_ref, color="#222222", linestyle=":", label="T_ref Consigna [°C]", linewidth=1.5, zorder=3)

    # Banda de histéresis unificada 175 a 185 °C
    ax0.axhspan(175.0, 185.0, color="#2CA02C", alpha=0.14, label="Banda de histéresis [175–185 °C]")
    ax0.axhline(175.0, color="#FF7F0E", linestyle="--", linewidth=0.9, alpha=0.8, label="Umbral ON (175 °C / 0,875 V)")
    ax0.axhline(185.0, color="#B22222", linestyle="--", linewidth=0.9, alpha=0.8, label="Umbral OFF (185 °C / 0,925 V)")

    # Sombreado de impulso (15 s) y recuperación continua q=1
    ax0.axvspan(t_impulse, t_impulse + imp_dur, color="#00B4D8", alpha=0.28, label="Impulso alimento Per = 3678 W (15 s)")
    ax0.axvspan(t_impulse + imp_dur, t_rec_off, color="#FF9F1C", alpha=0.14, label="Recuperación q = 1 continuo hasta 185 °C")
    ax0.axvline(t_level_drop, color="#8B008B", linestyle="-.", linewidth=1.3, label="Cambio de nivel (180 → 140 °C)")
    ax0.axvline(300.0, color="#555555", linestyle=":", linewidth=1.0, alpha=0.6)

    # Etiquetas limpias de las 4 etapas (ubicadas sin solaparse con curvas, leyendas ni zoom)
    ax0.annotate(
        f"1. Arranque (≤ 300 s)\nt(175 °C) = {t_175:.1f} s\nq = 1 continuo (2200 W)",
        xy=(t_175, 175.0), xytext=(220, 72),
        fontsize=9, fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#FFFDF5", edgecolor="#888888", alpha=0.95),
        arrowprops=dict(arrowstyle="->", color="#444444", lw=1.1),
        zorder=6
    )
    ax0.text(
        500, 203,
        "2. Régimen permanente\nOscilación 175–185 °C (0,875–0,925 V)",
        fontsize=9, ha="center",
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#F4FBF4", edgecolor="#2CA02C", alpha=0.95),
        zorder=6
    )
    ax0.annotate(
        f"3. Impulso 3678 W (15 s)\nθo cae a {th_min_imp:.1f} °C (<175 °C)\nq=1 trabado → sube hasta 185 °C",
        xy=(t_min_imp, th_min_imp), xytext=(835, 108),
        fontsize=9, fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#F0FAFF", edgecolor="#0096C7", alpha=0.95),
        arrowprops=dict(arrowstyle="->", color="#0077B6", lw=1.2),
        zorder=6
    )
    ax0.text(
        t_level_drop + 280, 198,
        "4. Cambio a Nivel 3 (140 °C)\nEnfriamiento natural con q = 0",
        fontsize=9, ha="center",
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#FDF5FD", edgecolor="#8B008B", alpha=0.95),
        zorder=6
    )

    # Zoom inset en zona vacía inferior derecha (t=1240..1780, T=20..120 °C)
    ax_ins = ax0.inset_axes([0.69, 0.06, 0.29, 0.44])
    z_mask = (t >= t_impulse - 25.0) & (t <= t_rec_off + 45.0)
    if np.any(z_mask):
        tz = t[z_mask]
        ax_ins.plot(tz, theta_o[z_mask], color="#D62728", linewidth=1.8)
        ax_ins.plot(tz, T_med[z_mask], color="#1F77B4", linestyle="--", linewidth=1.3)
        ax_ins.axhspan(175.0, 185.0, color="#2CA02C", alpha=0.14)
        ax_ins.axhline(175.0, color="#FF7F0E", linestyle="--", linewidth=0.8)
        ax_ins.axhline(185.0, color="#B22222", linestyle="--", linewidth=0.8)
        ax_ins.axvspan(t_impulse, t_impulse + imp_dur, color="#00B4D8", alpha=0.28)
        ax_ins.axvspan(t_impulse + imp_dur, t_rec_off, color="#FF9F1C", alpha=0.16)
        ax_ins.set_title("Zoom Etapa 3: Impulso 3678 W + q=1 continuo hasta 185 °C", fontsize=8, fontweight="bold", pad=3)
        ax_ins.set_ylim(158, 193)
        ax_ins.tick_params(labelsize=7)
        ax_ins.grid(True, linestyle=":", alpha=0.5)

    ax0.set_ylim(20, 222)
    ax0.set_ylabel("Temperatura [°C]", fontsize=11, fontweight="bold")
    ax0.grid(True, linestyle=":", alpha=0.6)
    ax0.legend(loc="lower center", bbox_to_anchor=(0.5, 1.02), fontsize=8.5, ncol=4, frameon=True)

    # ---------------- PANEL 2: TENSIONES DEL LAZO ----------------
    ax1 = axes[1]
    theta_i_v = data["theta_i"]
    ax1.plot(t, theta_i_v, color="#111111", linestyle="-", label="θi Referencia [V]", linewidth=1.5)
    ax1.plot(t, f_cont, color="#1F77B4", linestyle="-", label="f(t) Realimentación continua [V]", linewidth=1.3)
    ax1.step(t[::20], f_samp[::20], color="#9467BD", linestyle=":", where="post", label="f[k] Muestreada (Ts=1s) [V]", linewidth=1.0, alpha=0.8)
    ax1.axhline(0.875, color="#2CA02C", linestyle="--", linewidth=0.9, label="Umbral ON (0,875 V)")
    ax1.axhline(0.925, color="#D62728", linestyle="--", linewidth=0.9, label="Umbral OFF (0,925 V)")
    ax1.set_ylabel("Tensión [V]", fontsize=11, fontweight="bold")
    ax1.grid(True, linestyle=":", alpha=0.6)
    ax1.legend(loc="lower right", fontsize=8, ncol=3)

    # ---------------- PANEL 3: ERROR DE ACTUACIÓN ----------------
    ax2 = axes[2]
    ax2.plot(t, e, color="#2CA02C", linestyle="-", label="e(t) = θi - f(t) [V]", linewidth=1.3)
    ax2.axhline(+0.025, color="#FF7F0E", linestyle="--", linewidth=1.0, label="+e_band (+0,025 V / 175 °C)")
    ax2.axhline(-0.025, color="#D62728", linestyle="--", linewidth=1.0, label="-e_band (-0,025 V / 185 °C)")
    ax2.axhline(0.0, color="#666666", linestyle=":", linewidth=0.8)
    ax2.set_ylabel("Error e [V]", fontsize=11, fontweight="bold")
    ax2.grid(True, linestyle=":", alpha=0.6)
    ax2.legend(loc="upper right", fontsize=8, ncol=3)

    # ---------------- PANEL 4: POTENCIA DEL CALEFACTOR P(t) ----------------
    ax3 = axes[3]
    ax3.fill_between(t, 0, P, color="#FF7F0E", alpha=0.35, step="post", label="Potencia entregada P(t) = q·2200 W")
    ax3.plot(t, P, color="#D62728", drawstyle="steps-post", linewidth=1.2, alpha=0.9)
    ax3.set_ylabel("Potencia [W]", fontsize=11, fontweight="bold")
    ax3.set_ylim(-100, 2450)
    ax3.grid(True, linestyle=":", alpha=0.6)
    ax3.legend(loc="upper right", fontsize=8, ncol=1)

    # ---------------- PANEL 5: PERTURBACIONES Per(t) [W] (DEDICADO) ----------------
    ax4 = axes[4]
    ax4.fill_between(t, 0, Per, color="#00B4D8", alpha=0.45, step="post", label="Perturbación térmica Per(t) [W]")
    ax4.plot(t, Per, color="#0077B6", drawstyle="steps-post", linewidth=2.0)
    ax4.axhline(3678.0, color="#D62728", linestyle="--", linewidth=1.1, label="P1: Alimento congelado (3678 W / 15 s)")
    ax4.axhline(400.0, color="#FF7F0E", linestyle="--", linewidth=1.1, label="P2: Corriente de aire (400 W)")
    ax4.annotate(
        f"¡DISPARO DE PERTURBACIÓN!\nAlimento congelado: 3678 W (15 s)\nAbsorbe 55.158 J de escarcha (18,1 g)\nPerfora < 175 °C → Relé se traba en q = 1",
        xy=(t_impulse + 7.5, 3678.0), xytext=(t_impulse - 260, 2700.0),
        fontsize=8.5, fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#E0F7FA", edgecolor="#0096C7", alpha=0.95),
        arrowprops=dict(arrowstyle="->", color="#0077B6", lw=1.2),
        zorder=6
    )
    ax4.text(
        1500, 600,
        "Per = 0 W\n(Régimen no perturbado)",
        fontsize=8.5, ha="center",
        bbox=dict(boxstyle="round,pad=0.3", facecolor="#F5F5F5", edgecolor="#888888", alpha=0.9)
    )
    ax4.set_ylabel("Perturbación [W]", fontsize=11, fontweight="bold")
    ax4.set_xlabel("Tiempo simulado [s]", fontsize=11, fontweight="bold")
    ax4.set_ylim(-100, 4200)
    ax4.grid(True, linestyle=":", alpha=0.6)
    ax4.legend(loc="upper right", fontsize=8.5, ncol=3)

    plt.tight_layout(rect=[0.0, 0.0, 1.0, 0.96])
    plt.savefig(filename, dpi=180, bbox_inches="tight")
    plt.close()


def _print_verification_summary(sim: AutoChefSimulator) -> None:
    """Imprime por consola la tabla de criterios PASS / FAIL."""
    last_idx = sim.buf_count - 1 if sim.buf_count > 0 else 0
    theta_o = sim.buf_theta_o[last_idx]
    T_med = sim.buf_T_measured[last_idx]
    f = sim.buf_f_cont[last_idx]
    e = sim.buf_e[last_idx]
    q = int(sim.buf_q[last_idx])
    P = sim.buf_P[last_idx]
    Per = sim.buf_Per[last_idx]

    results = sim.metrics.evaluate_all_criteria(
        current_time=sim.t_sim,
        theta_o=theta_o,
        T_med=T_med,
        f=f,
        e=e,
        q=q,
        P=P,
        Per=Per,
        V_red=sim.params.V_red,
        current_level=sim.controller.current_level
    )

    print("\n" + "=" * 84)
    print(" VERIFICACIÓN AUTOMÁTICA DE CRITERIOS DE DISEÑO (TPA - UTN FRBA - v2)")
    print("=" * 84)
    for r in results:
        status_tag = f"[{r.status.value}]"
        if r.status == CriterionStatus.PASS:
            status_str = f"\033[92m{status_tag:12}\033[0m" if sys.stdout.isatty() else f"{status_tag:12}"
        elif r.is_marginal or r.status == CriterionStatus.FAIL:
            status_str = f"\033[91m{status_tag:12}\033[0m" if sys.stdout.isatty() else f"{status_tag:12}"
        else:
            status_str = f"{status_tag:12}"

        print(f" * {r.name:25} {status_str} | Objetivo: {r.target_str:28} | Medido: {r.value_str}")
        print(f"   Detalles: {r.details}")
    print("=" * 84 + "\n")


def main_headless() -> None:
    """Punto de entrada de línea de comandos para modo headless."""
    parser = argparse.ArgumentParser(description="Simulador AutoChef Bosch NETP669SUC (Modo Headless)")
    parser.add_argument("--time", type=float, default=1800.0, help="Tiempo de simulación en segundos [s]")
    parser.add_argument("--output-png", type=str, default="figura_4_reproducida.png", help="Ruta de imagen PNG a exportar")
    parser.add_argument("--output-csv", type=str, default="simulacion_autochef.csv", help="Ruta de archivo CSV a exportar")
    args = parser.parse_args()

    run_figura_4_scenario(
        total_time=args.time,
        output_png=args.output_png,
        output_csv=args.output_csv
    )


if __name__ == "__main__":
    main_headless()
