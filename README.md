# Simulador del Sistema de Control AutoChef® (Bosch NETP669SUC)

- **Materia:** Tecnologías de Automatización (Teoría de Control)
- **Universidad:** Universidad Tecnológica Nacional – Facultad Regional Buenos Aires (UTN FRBA)
- **Comisión:** K4521 – Turno Mañana
- **Profesor:** Ing. Omar Civale
- **Documento de referencia:** `K4521 - Fernandez, Cahue, - TFI 2026 - II.pdf`

---

## 1. Cómo iniciarlo en cualquier computadora (Guía Rápida)

El simulador funciona en **Windows**, **Linux** y **macOS**. Solo necesitás tener instalado **Python 3.9 o superior** (recomendado Python 3.11) con `pip`.

### Paso 1 — Instalar las dependencias (una sola vez)
Abrí una terminal en la carpeta del proyecto (`Simulacion`) y ejecutá:

```bash
pip install -r requirements.txt
```

Esto instala las librerías necesarias: `PySide6` (interfaz gráfica), `pyqtgraph` (gráficos en tiempo real), `numpy` (cálculo numérico), `matplotlib` (exportación de gráficos), `scipy` y `pytest` (pruebas automáticas).

### Paso 2 — Ejecutar el simulador

| Modo | Comando | Qué hace |
| :--- | :--- | :--- |
| **Interfaz Gráfica (Recomendado)** | `python main.py` | Abre la simulación interactiva en tiempo real con panel de vitrocerámica, controles, gráficos sincronizados y verificación en vivo. |
| **Modo Headless (Informe)** | `python main.py --headless` | Ejecuta automáticamente los 1800 s de la Sección 3.9, verifica los 6 criterios (`PASS/FAIL`) y exporta `figura_4_reproducida.png` y `simulacion_autochef.csv`. |
| **Pruebas Automáticas** | `python -m pytest autochef_sim/tests -v` | Corre los 24 tests que validan ecuaciones físicas, perturbaciones, fallas y GUI. |

> **Nota para Linux sin entorno gráfico (servidores / SSH):**  
> Ejecutá `export QT_QPA_PLATFORM=offscreen && python main.py --headless`.

---

## 2. Ecuaciones Físicas y Modelado del Sistema

El simulador implementa el lazo cerrado con realimentación negativa de la **Sección 3.1** del trabajo práctico:

```text
               θi [V]          e [V]           q ∈ {0, 1}        P [W]
 Nivel (1..5) ──▶(+)────────▶ [ Controlador ] ──────────▶ [ Actuador ] ──▶(+)──▶ P_neta [W]
                  ▲ −          ON/OFF ±5 °C               Relé 2200 W      ▲ −
                  │            (Ciclo SCAN)                                │ Per [W]
                  │                                                        │
                  │            f(t) [V]                    θo(t) [°C]      │
                  └─────────── [ Transductor H(s) ] ◀──── [ Planta Térmica G(s) ]
                               Termopar K + AD8495         Vidrio + Sartén + Aceite
```

### 2.1. Planta Térmica de Primer Orden (Sección 3.1)

La sartén con aceite sobre la placa vitrocerámica se modela como un sistema térmico de primer orden con disipación natural hacia el ambiente (`θa = 25 °C`):

```text
Función de transferencia:
    G(s) = Θo(s) / P_neta(s) = Rth / (τ·s + 1)

Ecuación diferencial:
    τ · (dθo / dt) + (θo − θa) = Rth · P_neta(t)
    P_neta(t) = P(t) − Per(t)

Solución analítica exacta por retenedor de orden cero (ZOH, paso dt = 0,05 s):
    θ_∞       = θa + Rth_eff · P_neta
    θo[n + 1] = θ_∞ + (θo[n] − θ_∞) · exp(−dt / τ_eff)
```

**Parámetros calibrados del modelo:**
- Temperatura ambiente: `θa = 25 °C`
- Resistencia térmica hacia el ambiente: `Rth = 0,235 °C/W`
- Constante de tiempo térmica: `τ = 750 s` (`12,5 min`) → Capacidad calorífica equivalente `Cth = τ / Rth ≈ 3191,5 J/°C`
- Tiempo de arranque (`25 °C → 175 °C` con `q = 1`, `2200 W`): **`257,0 s ≤ 300 s`** (cumple el criterio de ≤ 5 min; primer corte al cruzar `185 °C` en `286,0 s`).

---

### 2.2. Transductor de Medición — Termopar Tipo K + AD8495 (Sección 3.5)

El sensor convierte la temperatura real `θo(t)` en la tensión de realimentación `f(t)` con sensibilidad `Kh = 0,005 V/°C` (`5 mV/°C`) y retardo térmico `τs = 8 s`:

```text
Función de transferencia:
    H(s) = F(s) / Θo(s) = Kh / (τs·s + 1) = 0,005 / (8·s + 1)

Ecuación diferencial:
    8 · (df / dt) + f(t) = 0,005 · θo(t)

Discretización exacta ZOH:
    f[n + 1] = f[n] · exp(−dt / τs) + Kh · (θo + offset) · (1 − exp(−dt / τs))
```

- En `t = 0` (`θo = 25 °C`): `f(0) = 0,005 · 25 = 0,125 V`, por lo que `e(0+) = 0,900 − 0,125 = 0,775 V > +0,025 V` y el relé enciende inmediatamente.

---

### 2.3. Controlador ON/OFF con Histéresis y Ciclo SCAN (Secciones 3.6 y 3.8)

El microcontrolador muestrea `f(t)` cada **`Ts = 1 s`** generando la señal discreta `f[k]`, calcula el error `e[k] = θi − f[k]` y evalúa la ley de control con banda de histéresis **`Δ = 10 °C` (`±5 °C` ≡ `±0,025 V`)**:

```text
Para el Nivel 5 analizado (180 °C ──▶ θi = 0,900 V):

  • Si f[k] ≤ 0,875 V   (≤ 175 °C,  e[k] ≥ +0,025 V)   ──▶  q = 1  (Enciende: 2200 W)
  • Si f[k] ≥ 0,925 V   (≥ 185 °C,  e[k] ≤ −0,025 V)   ──▶  q = 0  (Apaga:       0 W)
  • Si 0,875 < f[k] < 0,925 V      (|e[k]| < 0,025 V)  ──▶  q conserva su estado anterior (memoria)
```

---

### 2.4. Ecuaciones de las 3 Perturbaciones Externas (Sección 3.7)

#### 1) Ingreso de alimento congelado — Perturbación tipo impulso en planta (`Per_alimento`)
Al sumergir alimento congelado en aceite a `180 °C`, se absorbe calor en **4 etapas termodinámicas** para calentar, fundir y evaporar `m = 18,1 g` (`0,0181 kg`) de escarcha/hielo desde `−18 °C` hasta vapor a `100 °C`:

```text
Q = m·Cp_hielo·ΔT1 + m·Lf + m·Cp_agua·ΔT2 + m·Lv

  1. Calentamiento del hielo (−18 → 0 °C):   Q1 = 0,0181 · 2100 · 18      =    684 J
  2. Fusión del hielo a 0 °C:                Q2 = 0,0181 · 334.000        =  6.045 J
  3. Calentamiento del agua (0 → 100 °C):    Q3 = 0,0181 · 4186 · 100     =  7.577 J
  4. Evaporación del agua a 100 °C:          Q4 = 0,0181 · 2.257.000      = 40.852 J
  ──────────────────────────────────────────────────────────────────────────────────
  Energía térmica total absorbida:           Q  = 684 + 6.045 + 7.577 + 40.852 = 55.158 J

Potencia de descarga durante Δt = 15 s:
  Per_alimento = Q / Δt = 55.158 J / 15 s ≈ 3678 W
```

- **Efecto en el lazo:** Como `3678 W` supera los `2200 W` del calefactor (`P_neta = 2200 − 3678 = −1478 W` aun en ON), `θo` perfora el umbral inferior (`175 °C`, cayendo hasta `~163 °C`). El controlador traba el relé en `q = 1` continuo (sin cortar) trazando una rampa de subida ininterrumpida hasta cruzar `185 °C` (`0,925 V`), donde recién apaga y retoma la oscilación normal.

#### 2) Corriente de aire / campana extractora — Perturbación tipo escalón en planta (`Per_aire`)
El enfriamiento por convección forzada sigue la **Ley del Enfriamiento de Newton**:

```text
Per_aire = h · A · (T_superficie − T_aire)

Valores nominales del simulador:
  h = 50 W/(m²·°C),   A ≈ 0,0516 m²,   T_superficie = 180 °C,   T_aire = 25 °C
  Per_aire = 50 · 0,0516 · (180 − 25) = 400 W
```

- **Efecto en el lazo:** Resta `400 W` en el nodo suma (`P_neta = P − Per`). En OFF (`q = 0`) acelera el enfriamiento (`−400 W`); en ON (`q = 1`) reduce la potencia neta a `1800 W` (`2200 − 400 W`), suavizando la pendiente de subida y elevando el ciclo de trabajo `d` de `~30%` a `~48%`.

#### 3) Variación de la tensión de red — Perturbación en el actuador (`P_real`)
La potencia entregada por una resistencia óhmica varía con el cuadrado de la tensión:

```text
P_real = P_nominal · (V_real / V_nominal)²

Con V_nominal = 220 V y una caída del 10 % (V_real = 198 V):
  P_real = 2200 W · (198 / 220)² = 2200 · (0,9)² = 2200 · 0,81 = 1782 W
```

- **Efecto en el lazo:** No resta calor en la planta cuando `q = 0` (sigue siendo `0 W`). Solo atenúa la inyección máxima en `q = 1` a `1782 W`, alargando los tiempos de recuperación y elevando el ciclo de trabajo `d` a `~37%`.

---

### 2.5. Tipo de Sistema y Error en Estado Estable (Sección 3.10)

Linealizando el controlador como una ganancia equivalente `Kc = P_ON / (2·e_band) = 2200 / 0,05 = 44.000 W/V`, la transferencia adimensional de lazo abierto es:

```text
G0(s) = Gt(s) · H(s) = [ Kc · Rth / (τ·s + 1) ] · [ 0,005 / (8·s + 1) ]
      = (Kc · Rth · 0,005) / [ s⁰ · (τ·s + 1) · (8·s + 1) ]
```

- **Tipo 0:** No posee ningún polo en el origen (`N = 0`). Físicamente, la planta no integra porque disipa calor continuamente al ambiente a través de `Rth`.
- **Entrada escalón (`Θi(s) = θi / s`):**
  ```text
  Kp   = lim(s→0) G0(s) = Kc · Rth · Kh ≈ 51,7
  e_ss = lim(s→0) [ s · E(s) ] = lim(s→0) [ s · (1 / (1 + G0(s))) · (θi / s) ] = θi / (1 + Kp)  ≠ 0
  ```
- En la práctica, el lazo ON/OFF con histéresis mantiene el error acotado en un ciclo límite de **`±0,025 V` (`±5 °C`)** alrededor de `0,900 V` (`180 °C`). Para entradas rampa o parábola, `Kv = 0` y `Ka = 0`, dando `e_ss = ∞`.

---

## 3. Cuándo Entra en Falla la Simulación (Seguridad y Enclavamientos)

Siguiendo la tabla de la **Sección 3.7** del documento, el simulador distingue con precisión tres conceptos:

1. **Error:** Oscilación normal acotada dentro de la banda de histéresis (`±5 °C` / `±0,025 V`). El usuario no percibe anomalías.
2. **Perturbación:** Desviación externa dentro de los márgenes operativos (`18,1 g / 3678 W`, aire `400 W`, red `198 V`). El lazo cerrado la compensa automáticamente.
3. **Falla:** Desperfecto de un componente **o una perturbación tan grande/sostenida que supera la capacidad de recuperación del sistema**. Una falla **no se compensa**: el firmware la detecta en la **Etapa 4 del ciclo SCAN** (`autochef_sim/autochef/safety.py`), muestra el **código de error** en el panel y **fuerza inmediatamente `q = 0` (apagado de protección)**.

### Tabla completa de fallas implementadas

| Código | Falla | Condición exacta que la dispara | Comportamiento y cómo se recupera |
| :---: | :--- | :--- | :--- |
| **E-00** | **Parada de emergencia** | Activación manual de la parada de emergencia en el panel. | Fuerza `q = 0` inmediato mientras esté activa. |
| **E-01** | **Sobretemperatura** | Temperatura real de la sartén `θo ≥ 250 °C` (por ejemplo, si el relé queda mecánicamente pegado en ON). | Fuerza `q = 0` en firmware (corte térmico de seguridad). |
| **E-02** | **Falla de transductor** | Termopar abierto/desconectado (`sensor_broken = True`) o tensión `f` fuera del rango válido (`f < −0,1 V` o `f > 3,25 V`). | Fuerza `q = 0` inmediato: sin lectura confiable no se permite calentar. |
| **E-03** | **Falla eléctrica de red** | Con la zona encendida: **subtensión crítica** `V_red < 80 % · V_nom` (`< 176 V` en red de `220 V`, ej. `150 V`) o **sobretensión crítica** `V_red > 115 % · V_nom` (`> 253 V`). | **Falla enclavada (latch):** corta a `q = 0` hasta normalizar la tensión y presionar **Rearmar**. |
| **E-04** | **Recipiente retirado** | Ausencia de sartén sobre la zona (`pan_present = False`). | Fuerza `q = 0` inmediato hasta volver a apoyar el recipiente. |
| **E-05** | **Choque o desplome térmico (P1 extrema)** | Tasa de enfriamiento abrupto `dθo/dt ≤ −2,5 °C/s`, **o** caída en régimen permanente por debajo de `T_on − 30 °C` (`< 145 °C` en Nivel 5). Ejemplo: ingresar `90 g` de hielo en `15 s` (`~18.284 W`, Escenario `k`). | **Falla enclavada (latch):** corta a `q = 0` y requiere **Rearmar** manualmente. |
| **E-06** | **Timeout / Saturación térmica (P2 o P3 extrema)** | **En arranque:** pasados `300 s` con `q = 1` sigue a más de `25 °C` por debajo de `T_on` (`< 150 °C`), o pasados `360 s` no logra cruzar `T_on`. **En régimen:** permanece saturado en `q = 1` bajo `T_on` durante `≥ 120 s` sin poder recuperar (ej.: campana extrema `h = 150 → 1200 W`, Escenario `l`). | **Falla enclavada (latch):** corta a `q = 0` hasta reducir la carga y **Rearmar**. |

> **Fallas físicas del actuador:** Además de las protecciones de firmware, el simulador permite inyectar **Relé pegado en ON** (el contacto físico ignora `q = 0` y hace subir la temperatura hasta disparar `E-01` a `250 °C`), **Relé pegado en OFF** (`q_effective = 0` permanente) y **Corte de suministro eléctrico** (`V_red = 0 V`, `P = 0 W`).

---

## 4. Fragmentos de Código Fuente donde se Implementa Cada Ecuación

### 4.1. Planta Térmica (`autochef_sim/autochef/plant.py` → `ThermalPlant.step`)
```python
P_net = P - Per
self.last_P_net = P_net

k_aire = max(0.0, self.params.air_convection_k)
k_contacto = max(0.1, self.params.contact_resistance_k)
Rth_eff = (self.params.Rth * k_contacto) / (1.0 + k_aire)

k_masa = max(0.1, self.params.mass_multiplier)
tau_eff = (self.params.tau * k_masa) / (1.0 + k_aire)

theta_inf = self.params.theta_a + Rth_eff * P_net
decay = math.exp(-dt / tau_eff)
theta_next = theta_inf + (self.theta_o - theta_inf) * decay
```

### 4.2. Transductor Termopar K + AD8495 (`autochef_sim/autochef/sensor.py` → `ThermocoupleSensor.step_continuous`)
```python
theta_with_offset = theta_o + self.params.sensor_offset
f_target = self.params.Kh * theta_with_offset  # Kh = 0.005 V/°C

decay = math.exp(-dt / self.params.tau_s)      # tau_s = 8.0 s
f_next = self.f_continuous * decay + f_target * (1.0 - decay)
self.f_continuous = max(-0.2, min(3.3, f_next))
```

### 4.3. Controlador ON/OFF con Histéresis (`autochef_sim/autochef/controller.py` → `OnOffHysteresisController.compute_control_order`)
```python
self.theta_i = self.params.get_reference_voltage(self.current_level)
self.e_k = self.theta_i - f_k                  # e[k] = θi - f[k]
e_band = self.params.hysteresis_half_width_v   # 0.025 V (±5 °C)

tol = 1e-12
if self.e_k >= (e_band - tol):
    new_q = 1          # f <= 0.875 V (<= 175 °C) -> ON
elif self.e_k <= (-e_band + tol):
    new_q = 0          # f >= 0.925 V (>= 185 °C) -> OFF
else:
    new_q = prev_q     # Banda de histéresis -> mantiene memoria
```

### 4.4. Perturbación 1 — Termodinámica de 4 Etapas (`autochef_sim/autochef/params.py` → `SimulationParams.compute_food_impulse`)
```python
m_kg = max(0.0, mass_g) / 1000.0
q_hielo = m_kg * ICE_CP_J_KG_C * ICE_DELTA_T1_C       # 0.0181 * 2100 * 18   =   684 J
q_fusion = m_kg * ICE_L_FUSION_J_KG                   # 0.0181 * 334000      =  6045 J
q_agua = m_kg * WATER_CP_J_KG_C * WATER_DELTA_T2_C    # 0.0181 * 4186 * 100  =  7577 J
q_vap = m_kg * WATER_L_VAP_J_KG                       # 0.0181 * 2257000     = 40852 J
energy_j = q_hielo + q_fusion + q_agua + q_vap        # Total: 55.158 J
dur = max(0.1, duration_s)
power_w = energy_j / dur                              # 55.158 J / 15 s ≈ 3678 W
return energy_j, power_w
```

### 4.5. Perturbación 2 — Ley de Enfriamiento de Newton (`autochef_sim/autochef/params.py` → `SimulationParams.compute_air_step_power`)
```python
ta = self.theta_a if t_air is None else t_air
delta_t = max(0.0, t_surface - ta)
return max(0.0, h_conv) * self.pan_convection_area_m2 * delta_t  # h=50 -> 400 W
```

### 4.6. Perturbación 3 — Actuador y Dependencia Cuadrática con la Tensión (`autochef_sim/autochef/actuator.py` → `RadiantActuator.update`)
```python
voltage_factor = (v_effective / self.params.V_nom) ** 2 if self.params.V_nom > 0 else 0.0
health_factor = max(0.5, min(1.0, self.params.resistance_health))

# Caída -10% (198 V sobre 220 V): 2200 * (0.9)^2 = 1782 W en ON; 0 W en OFF
self.power_delivered = self.q_effective * self.params.P_ON * voltage_factor * health_factor
```

### 4.7. Detección de Fallas y Corte Seguro (`autochef_sim/autochef/safety.py` → `SafetyInterlocks.evaluate_safety`)
```python
# E-04: Sin sartén | E-02: Sensor abierto | E-01: Sobretemperatura (>= 250 °C)
if not self.pan_present:
    return 0, status  # E-04
if self.sensor_broken or feedback_v < -0.1 or feedback_v > 3.25:
    return 0, status  # E-02
if real_temp >= self.params.T_max_safety:
    return 0, status  # E-01

# E-03: Subtensión (< 80% V_nom) o sobretensión (> 115% V_nom) crítica
if v_curr < (self.params.V_nom * self.params.fault_v_min_ratio):
    return 0, self._latch_fault("E-03", ...)
if v_curr > (self.params.V_nom * self.params.fault_v_max_ratio):
    return 0, self._latch_fault("E-03", ...)

# E-05: Choque térmico abrupto (<= -2.5 °C/s) o desplome bajo (T_on - 30 °C)
if dtheta_dt <= -self.params.fault_cooling_rate_deg_s:
    return 0, self._latch_fault("E-05", ...)
if self._reached_band_for_level and real_temp < (t_on - self.params.fault_temp_drop_deg):
    return 0, self._latch_fault("E-05", ...)

# E-06: Timeout de arranque (300/360 s) o saturación sostenida en q=1 (>= 120 s)
if self._recovery_sat_time_s >= self.params.fault_recovery_timeout_s:
    return 0, self._latch_fault("E-06", ...)
```

---

## 5. Criterios de Verificación (Sección 4) y Atajos de Teclado

| Criterio | Objetivo del TP | Resultado Verificado | Estado |
| :--- | :--- | :--- | :---: |
| **1. Arranque** | `25 °C → 175 °C` en `≤ 300 s` (`5 min`) | `257,0 s` con `q = 1` continuo (1.º corte en `185 °C` a los `286 s`) | **PASS** |
| **2. Régimen** | Banda de histéresis `175 a 185 °C` | Ciclo límite estable centrado en `180 °C` (`0,875–0,925 V`) | **PASS** |
| **3. Perturbación** | Recuperación ante `3678 W` (15 s) o `400 W` | Cae a `~163 °C`, traba `q = 1` hasta `185 °C` y recupera en `68 s` | **PASS** |
| **4. Histéresis** | ON en `0,875 V` (`175 °C`), OFF en `0,925 V` (`185 °C`) | Conmutación exacta en ciclo SCAN (`Ts = 1 s`) | **PASS** |
| **5. Error estable** | Oscilación de `±0,025 V` en torno a `0,900 V` | Sistema Tipo 0 estable con error acotado en banda | **PASS** |
| **6. Cambio de nivel** | Descenso solo por enfriamiento natural | Al bajar a Nivel 3 (`140 °C`), `q = 0` continuo durante toda la caída | **PASS** |

### Atajos de teclado en la interfaz
- **`F`**: Disparar Perturbación 1 — Alimento congelado (`18,1 g / 15 s → 3678 W`)
- **`C`**: Activar/desactivar Perturbación 2 — Campana / Corriente de aire (`400 W`)
- **`B`**: Activar/desactivar Perturbación 3 — Caída de red `-10%` (`198 V → 1782 W`)
- **`1` a `5`**: Cambiar nivel AutoChef (`100` a `180 °C`) | **`0`**: Apagar zona
- **`Espacio`**: Pausar / Reanudar | **`R`**: Reiniciar simulación
