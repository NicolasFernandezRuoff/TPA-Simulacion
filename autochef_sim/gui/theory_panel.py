"""
Panel de Análisis Teórico y Conceptos de Teoría de Control (TheoryPanel - v2).

Desarrolla rigurosamente todos los conceptos teóricos exigidos por la cátedra:
1. Estructura del lazo, camino de retorno no unitario H(s) = 0,005/(8s+1).
2. Explicación detallada de todas las entradas del sistema (referencia n -> θi y las 3 perturbaciones Sec. 3.7).
3. Valores: de referencia, nominales y típicos (con tabla comparativa en vivo).
4. Función de transferencia de lazo abierto L(s), Tipo 0 y ganancia equivalente Kc.
5. Error en estado estable ess, constantes Kp, Kv, Ka para escalón, rampa y parábola.
6. Polos de la planta y del sensor, estabilidad y ciclo límite (175–185 °C).
7. Balance térmico analítico frente a impulso 3678 W, escalón 400 W y caída -10% (1782 W).
8. Clasificación de señales y distinción Error vs Perturbación vs Falla.
"""

from __future__ import annotations
from typing import Optional
from PySide6.QtWidgets import QWidget, QVBoxLayout, QTextBrowser, QPushButton, QHBoxLayout
from ..autochef.simulator import AutoChefSimulator


class TheoryPanel(QWidget):
    """
    Panel interactivo con el marco teórico, explicación de entradas y cálculos de Control.
    """

    def __init__(self, simulator: AutoChefSimulator, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.sim = simulator
        self._setup_ui()

    def _setup_ui(self) -> None:
        """Construye el navegador de texto enriquecido con estilo moderno."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)

        h_bar = QHBoxLayout()
        btn_refresh = QPushButton("⟳ Actualizar Cálculos Teóricos con Parámetros Vigentes")
        btn_refresh.setStyleSheet("background-color: #254060; color: white; font-weight: bold; padding: 6px; border-radius: 4px;")
        btn_refresh.clicked.connect(self.update_content)
        h_bar.addWidget(btn_refresh)
        h_bar.addStretch()
        layout.addLayout(h_bar)

        self.browser = QTextBrowser()
        self.browser.setOpenExternalLinks(True)
        self.browser.setStyleSheet("""
            QTextBrowser {
                background-color: #14171C;
                color: #D6DCE5;
                font-family: 'Segoe UI', Arial, sans-serif;
                font-size: 13px;
                line-height: 1.5;
                padding: 12px;
            }
        """)
        layout.addWidget(self.browser)
        self.update_content()

    def update_content(self) -> None:
        """Regenera el informe HTML dinámico con los valores actuales del simulador."""
        calc = self.sim.theory.compute_all(
            level=self.sim.controller.current_level,
            Per=self.sim.disturbances.current_Per
        )
        p = self.sim.params
        level = self.sim.controller.current_level
        t_on, t_ref, t_off = p.get_switching_thresholds_temp(level)
        f_on, theta_i, f_off = p.get_switching_thresholds_v(level)

        last_idx = self.sim.buf_count - 1 if self.sim.buf_count > 0 else 0
        measured = {
            "theta_o": self.sim.buf_theta_o[last_idx],
            "f_continuous": self.sim.buf_f_cont[last_idx],
            "P_delivered": self.sim.buf_P[last_idx],
            "average_power_w": calc.duty_cycle_nominal * p.P_ON,
            "duty_cycle": calc.duty_cycle_nominal,
            "error_v": self.sim.buf_e[last_idx],
            "error_deg": (self.sim.buf_e[last_idx] / p.Kh) if p.Kh > 0 else 0.0
        }
        comp_table = self.sim.theory.get_comparison_table(measured, level=level)
        signals_table = self.sim.theory.get_signal_classification_table()

        html = f"""
        <html>
        <head>
        <style>
            h1 {{ color: #58A6FF; font-size: 18px; border-bottom: 2px solid #30363D; padding-bottom: 5px; }}
            h2 {{ color: #79C0FF; font-size: 15px; margin-top: 15px; }}
            h3 {{ color: #FFA657; font-size: 13px; }}
            p, li {{ color: #C9D1D9; font-size: 12px; }}
            table {{ width: 100%; border-collapse: collapse; margin: 10px 0; font-size: 11px; }}
            th {{ background-color: #21262D; color: #F0F6FC; padding: 6px 8px; border: 1px solid #30363D; text-align: left; }}
            td {{ padding: 5px 8px; border: 1px solid #30363D; color: #C9D1D9; }}
            tr:nth-child(even) {{ background-color: #161B22; }}
            .highlight {{ color: #7EE787; font-weight: bold; }}
            .warn {{ color: #FF7B72; font-weight: bold; }}
            .box {{ background-color: #161B22; border-left: 4px solid #58A6FF; padding: 8px 12px; margin: 10px 0; border-radius: 3px; }}
            .info-box {{ background-color: #13202E; border-left: 4px solid #38BDF8; padding: 8px 12px; margin: 10px 0; border-radius: 3px; }}
            code {{ font-family: Consolas, monospace; background-color: #21262D; padding: 2px 4px; border-radius: 3px; color: #F0883E; }}
        </style>
        </head>
        <body>

        <h1>Análisis de Teoría de Control — Vitrocerámica Bosch AutoChef® (v2)</h1>
        <p><b>Cátedra:</b> Tecnologías de Automatización (Teoría de Control) — UTN FRBA (Comisión K4521, Prof. Omar Civale).</p>

        <!-- 1. ENTRADAS Y PERTURBACIONES -->
        <h2>1. Guía de Entradas del Sistema y Perturbaciones (Sección 3.7)</h2>
        <div class="info-box">
            <b>Entrada principal (Referencia Escalón):</b> Nivel táctil discreto <code>n ∈ {{1..5}}</code> que fija la tensión de referencia
            <code>θi = Kh · T_ref</code>. Para el nivel nominal analizado (<b>Nivel 5 = 180 °C</b>), <code>θi = 0,900 V</code>
            con banda de histéresis <code>Δ = 10 °C</code> (<code>±0,025 V</code>: enciende <code>q=1</code> en <code>0,875 V / 175 °C</code>
            y apaga <code>q=0</code> en <code>0,925 V / 185 °C</code>).
        </div>
        <table>
            <tr>
                <th>Entrada / Perturbación</th>
                <th>Tipo de Señal</th>
                <th>Modelo Matemático</th>
                <th>Efecto Dinámico en la Simulación</th>
            </tr>
            <tr>
                <td><b>Nivel táctil AutoChef (n = 1..5)</b></td>
                <td>Escalón discreto</td>
                <td><code>θi = 0,005 · T_ref(n)</code> [V]</td>
                <td>Subir nivel fija <code>q=1</code> continuo hasta alcanzar banda; bajar fija <code>q=0</code> con enfriamiento pasivo natural.</td>
            </tr>
            <tr>
                <td><b>Perturbación 1: Alimento congelado</b></td>
                <td>Impulso editable (<code>m [g]</code>, <code>Δt [s]</code>)</td>
                <td><code>Q = m·Cp_hielo·ΔT1 + m·Lf + m·Cp_agua·ΔT2 + m·Lv</code> → <code>Per = Q/Δt</code> (Nominal TP: <code>18,1 g / 15 s → 55.158 J / 15 s ≈ 3678 W</code>)</td>
                <td>Perfora 175 °C y traba <code>q=1</code> hasta 185 °C. Si es extrema (<code>dθo/dt ≤ -2,5 °C/s</code> o caída <code>&gt;30 °C</code> bajo <code>T_on</code>), dispara falla <b>E-05</b>.</td>
            </tr>
            <tr>
                <td><b>Perturbación 2: Campana / Corriente aire</b></td>
                <td>Escalón editable (<code>h [W/m²°C]</code>, <code>Δt [s]</code>)</td>
                <td><code>Per_aire = h · A · (T_sup - T_aire)</code> (Nominal: <code>h = 50 → 400 W</code>)</td>
                <td>En OFF enfría más rápido; en ON eleva el ciclo <code>d</code>. Si satura el lazo e impide llegar/recuperar la banda, dispara falla <b>E-06</b>.</td>
            </tr>
            <tr>
                <td><b>Perturbación 3: Variación de tensión</b></td>
                <td>Actuador editable (<code>V_real [V]</code>, <code>Δt [s]</code>)</td>
                <td><code>P_real = P_ON · (V_real / V_nom)²</code> (Nominal: <code>198 V → 1782 W</code>)</td>
                <td>Atenúa la potencia solo en <code>q=1</code>. Si sale del rango seguro <code>[80%, 115%] V_nom</code> (<code>176–253 V</code>), dispara falla eléctrica <b>E-03</b>.</td>
            </tr>
        </table>

        <!-- 2. TIPO DE LAZO -->
        <h2>2. Estructura del Lazo y Transductor</h2>
        <div class="box">
            <b>Clasificación:</b> Lazo cerrado con realimentación negativa, camino de retorno NO unitario y controlador no lineal (ON/OFF con histéresis, ciclo SCAN <code>Ts = {p.Ts:.1f} s</code>).
        </div>
        <p><b>Transductor:</b> Termopar tipo K + acondicionador AD8495 con <code>H(s) = {p.Kh:.3f} / ({p.tau_s:.1f}s + 1)</code> [V/°C].<br>
        <b>Planta térmica:</b> Primer orden <code>G(s) = Rth / (τs + 1)</code> con <code>Rth = {p.Rth:.3f} °C/W</code> y <code>τ = {p.tau:.0f} s</code> (<code>Cth = τ/Rth ≈ {p.tau/p.Rth:.0f} J/°C</code>).<br>
        Partiendo desde <code>θa = {p.theta_a:.0f} °C</code> con <code>P = {p.P_ON:.0f} W</code>, alcanza <code>175 °C</code> en <b>≤ 300 s</b> (<code>~257 s</code> nominales) y corta por primera vez al cruzar <code>f = {f_off:.3f} V</code> (<code>{t_off:.0f} °C</code>).</p>

        <!-- 3. TABLA COMPARATIVA DE VALORES -->
        <h2>3. Comparación de Valores: Referencia vs Nominal vs Típico (Medido)</h2>
        <table>
            <tr>
                <th>Variable</th>
                <th>Valor de Referencia (Consigna)</th>
                <th>Valor Nominal (Diseño)</th>
                <th>Valor Típico / Medido (Simulación Real)</th>
            </tr>
        """

        for row in comp_table:
            html += f"""
            <tr>
                <td><b>{row['variable']}</b></td>
                <td>{row['referencia']}</td>
                <td>{row['nominal']}</td>
                <td class="highlight">{row['medido']}</td>
            </tr>
            """

        html += f"""
        </table>

        <!-- 4. LAZO ABIERTO Y TIPO 0 -->
        <h2>4. Función de Transferencia de Lazo Abierto y Sistema Tipo 0</h2>
        <p>Aproximando el relé por su ganancia equivalente <code>Kc = P_ON / (2 · e_band) = {calc.Kc:.0f} W/V</code>:</p>
        <div class="box">
            <b>Lazo Abierto:</b> <code>L(s) = Kc · [ Rth / (τ·s + 1) ] · [ Kh / (τs·s + 1) ]</code><br>
            <b>Polos:</b> <code>s1 = -1/τ = {calc.pole_plant:.5f} rad/s</code> (planta) y <code>s2 = -1/τs = {calc.pole_sensor:.3f} rad/s</code> (sensor).<br>
            No existen integradores puros (<code>1/s^N</code>) en el denominador porque la sartén disipa calor hacia el ambiente: <b>el sistema es TIPO 0</b>.
        </div>

        <!-- 5. ERROR EN ESTADO ESTABLE -->
        <h2>5. Constantes de Error y Error en Estado Estable (ess)</h2>
        <ul>
            <li><b>Constante de posición:</b> <code>Kp = lim(s→0) L(s) = Kc · Rth · Kh = {calc.Kc:.0f} · {p.Rth:.3f} · {p.Kh:.3f} ≈ {calc.Kp:.2f}</code></li>
            <li><b>Constante de velocidad:</b> <code>Kv = 0</code> | <b>Constante de aceleración:</b> <code>Ka = 0</code></li>
        </ul>
        <table>
            <tr>
                <th>Entrada de Prueba</th>
                <th>¿Aplica a AutoChef?</th>
                <th>Constante</th>
                <th>Error en Estado Estable ess</th>
                <th>Comportamiento Físico</th>
            </tr>
            <tr>
                <td><b>Escalón (nivel fijo 1..5)</b></td>
                <td><span class="highlight">SÍ</span></td>
                <td>Kp = {calc.Kp:.2f}</td>
                <td><code>ess = θi / (1 + Kp) = {calc.ess_step_v*1000:.2f} mV ({calc.ess_step_deg:.2f} °C)</code></td>
                <td>Acotado: oscilación de <code>±0,025 V</code> (<code>{t_on:.0f}–{t_off:.0f} °C</code>) en torno a <code>θi = {theta_i:.3f} V</code>.</td>
            </tr>
            <tr>
                <td><b>Rampa unitaria</b></td>
                <td>NO (caso hipotético)</td>
                <td>Kv = 0</td>
                <td><code>ess = ∞</code></td>
                <td>La temperatura quedaría cada vez más atrasada respecto de una referencia creciente.</td>
            </tr>
            <tr>
                <td><b>Parábola unitaria</b></td>
                <td>NO (caso hipotético)</td>
                <td>Ka = 0</td>
                <td><code>ess = ∞</code></td>
                <td>Error diverge al infinito.</td>
            </tr>
        </table>

        <!-- 6. BALANCE EN RÉGIMEN Y PERTURBACIONES -->
        <h2>6. Balance Térmico Analítico frente a las 3 Perturbaciones</h2>
        <p>Para Nivel {level} (<code>{t_ref:.0f} °C</code>) con ambiente <code>θa = {p.theta_a:.0f} °C</code>:</p>
        <ul>
            <li><b>Régimen nominal sin carga:</b> <code>Preq = ({t_ref:.0f} - {p.theta_a:.0f}) / {p.Rth:.3f} = {calc.Preq_nominal_w:.1f} W</code> → ciclo de trabajo <code>d = {calc.duty_cycle_nominal:.1%}</code>.</li>
            <li><b>Perturbación 1 (Alimento congelado):</b> impulso <code>Per = {calc.food_impulse_power_w:.0f} W</code> durante <code>{p.food_impulse_duration_s:.0f} s</code> (<code>{calc.food_impulse_energy_j:.0f} J</code>); supera los <code>{p.P_ON:.0f} W</code> de la placa, perfora <code>{t_on:.0f} °C</code> y traba <code>q=1</code> continuo hasta recuperar <code>{t_off:.0f} °C</code>.</li>
            <li><b>Perturbación 2 (Aire / Campana 400 W):</b> <code>Preq = {calc.Preq_air_400w:.1f} W</code> → <code>d = {calc.duty_cycle_air_400w:.1%}</code> (<code>&lt; 100% ✔ compensable</code>).</li>
            <li><b>Perturbación 3 (Caída red -10%, 198 V):</b> <code>P_max = {calc.P_sag_10pct_w:.0f} W</code> → <code>d = {calc.duty_cycle_sag_10pct:.1%}</code> (<code>&lt; 100% ✔ compensable</code>, recuperación más lenta).</li>
            <li><b>Perturbación continua máxima sostenible:</b> <code>Per_max = P_max - Preq = {calc.P_max_sustainable_dist:.1f} W</code> (por encima, ej. <code>1700 W</code>, el lazo satura en <code>q=1</code>).</li>
        </ul>

        <!-- 7. CLASIFICACIÓN DE SEÑALES -->
        <h2>7. Tabla Didáctica de Señales y Entradas del Sistema</h2>
        <table>
            <tr>
                <th>Señal</th>
                <th>Nombre</th>
                <th>Naturaleza</th>
                <th>Unidad</th>
                <th>Dominio Físico / Tecnológico</th>
            </tr>
        """

        for s in signals_table:
            html += f"""
            <tr>
                <td><code>{s['senal']}</code></td>
                <td><b>{s['nombre']}</b></td>
                <td>{s['tipo']}</td>
                <td>{s['unidad']}</td>
                <td>{s['dominio']}</td>
            </tr>
            """

        html += """
        </table>

        <!-- 8. DIFERENCIA ERROR / PERTURBACIÓN / FALLA -->
        <h2>8. Distinción Conceptual: Error vs Perturbación vs Falla</h2>
        <table>
            <tr>
                <th>Concepto</th>
                <th>Definición en Teoría de Control</th>
                <th>Manifestación en AutoChef</th>
                <th>Acción del Sistema</th>
            </tr>
            <tr>
                <td><b>Error</b> <code>e(t)</code></td>
                <td>Diferencia instantánea entre lo deseado y lo medido: <code>e = θi - f</code>.</td>
                <td>Oscilación normal de ±0,025 V (±5 °C: 175–185 °C) en régimen permanente.</td>
                <td>El lazo conmuta el relé entre ON y OFF para mantenerlo acotado.</td>
            </tr>
            <tr>
                <td><b>Perturbación</b></td>
                <td>Entrada externa no deseada que altera el balance térmico o la actuación.</td>
                <td>Alimento congelado (3678 W / 15 s), aire/campana (400 W) o caída de red -10% (198 V → 1782 W).</td>
                <td><b>Se compensa por realimentación:</b> fija q=1 continuo o eleva el ciclo de trabajo d.</td>
            </tr>
            <tr>
                <td><b>Falla</b></td>
                <td>Valores NO esperados que superan los márgenes (Tabla 3.7: ej. perturbación muy grande o rotura).</td>
                <td>Sobretemp ≥ 250 °C (<b>E-01</b>), termopar abierto (<b>E-02</b>), red crítica &lt;176 V / &gt;253 V (<b>E-03</b>), sin sartén (<b>E-04</b>), choque/desplome térmico (<b>E-05</b>), timeout arranque 300–360 s / saturación ≥120 s (<b>E-06</b>).</td>
                <td><b>NO se compensa:</b> se detecta en la Etapa 4 del ciclo SCAN, muestra código en panel y enclava <b>q = 0 (Estado Seguro)</b> hasta rearme.</td>
            </tr>
        </table>

        </body>
        </html>
        """
        self.browser.setHtml(html)
