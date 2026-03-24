#!/usr/bin/python3
"""
cinematica.py — Modelo cinemático del brazo SCARA (LEGO NXT 9797)

Convención Denavit-Hartenberg (D-H) para un SCARA didáctico de 3 GDL:
  - Articulación 1 (q1): rotación en Z (hombro, Motor A)
  - Articulación 2 (q2): rotación en Z (codo, Motor B)
  - Articulación 3 (q3): traslación en Z (eje vertical, Motor C)

Tabla D-H estándar:
  i | a(i-1) | alpha(i-1) | d(i) | theta(i)
  1 |   0    |     0      |  0   |   q1
  2 |   L1   |     0      |  0   |   q2
  3 |   L2   |     0      |  q3  |    0

IMPORTANTE: Mide tu robot real y actualiza L1, L2 y las constantes de
            conversión antes de ejecutar el sistema.
"""

import math

# =============================================================================
# CONSTANTES FÍSICAS DEL ROBOT (¡MEDIR EN EL ROBOT REAL!)
# =============================================================================

L1 = 15.0   # cm — longitud del eslabón 1 (hombro → codo)
L2 = 12.0   # cm — longitud del eslabón 2 (codo → efector)

# Altura de operación del efector (cm desde la base)
Z_TOMAR   = 3.0   # altura para tomar la pelota
Z_SOLTAR  = 3.0   # altura para soltar la pelota
Z_TRANSITO = 7.0  # altura de tránsito seguro entre puntos

# Ángulos articulares en la posición HOME (grados)
Q1_HOME = 0.0
Q2_HOME = 0.0
Q3_HOME = Z_TRANSITO   # se usa como altura, no ángulo

# Relaciones de transmisión motor→articulación (ajustar según engranajes)
# Si el motor mueve directamente la articulación, ratio = 1.0
RATIO_Q1 = 1.0
RATIO_Q2 = 1.0
# Para el eje Z: cuántos grados de motor equivalen a 1 cm de desplazamiento
GRADOS_MOTOR_POR_CM_Z = 30.0   # calibrar empíricamente

# Límites articulares (grados)
Q1_MIN, Q1_MAX = -150.0, 150.0
Q2_MIN, Q2_MAX = -150.0, 150.0
Z_MIN,  Z_MAX  =    0.0,  15.0  # cm


# =============================================================================
# TABLA D-H
# =============================================================================

def tabla_dh() -> list[dict]:
    """
    Retorna la tabla D-H del robot como lista de diccionarios.
    Cada fila: {'i': int, 'a': float, 'alpha': float, 'd': float, 'theta': str}
    Los campos 'theta' y 'd' marcados con '*' son variables articulares.
    """
    return [
        {"i": 1, "a": 0.0,  "alpha": 0.0, "d": 0.0,  "theta": "q1*"},
        {"i": 2, "a": L1,   "alpha": 0.0, "d": 0.0,  "theta": "q2*"},
        {"i": 3, "a": L2,   "alpha": 0.0, "d": "q3*", "theta": 0.0},
    ]


def imprimir_tabla_dh():
    """Imprime la tabla D-H formateada en consola."""
    print("\n=== TABLA DENAVIT-HARTENBERG ===")
    print(f"{'i':>4}  {'a(i-1)':>8}  {'α(i-1)':>8}  {'d(i)':>8}  {'θ(i)':>8}")
    print("-" * 46)
    filas = tabla_dh()
    for f in filas:
        print(f"{f['i']:>4}  {f['a']:>8}  {f['alpha']:>8}  {str(f['d']):>8}  {str(f['theta']):>8}")
    print(f"\n  L1 = {L1} cm,  L2 = {L2} cm")
    print("  * = variable articular\n")


# =============================================================================
# CINEMÁTICA DIRECTA
# =============================================================================

def cinematica_directa(q1_deg: float, q2_deg: float, q3_cm: float) -> tuple[float, float, float]:
    """
    Calcula la posición cartesiana del efector dado el estado articular.

    Args:
        q1_deg: ángulo del hombro en grados
        q2_deg: ángulo del codo en grados
        q3_cm:  altura del efector en cm

    Returns:
        (x, y, z) posición del efector en cm
    """
    q1 = math.radians(q1_deg)
    q2 = math.radians(q2_deg)

    x = L1 * math.cos(q1) + L2 * math.cos(q1 + q2)
    y = L1 * math.sin(q1) + L2 * math.sin(q1 + q2)
    z = q3_cm

    return x, y, z


# =============================================================================
# CINEMÁTICA INVERSA
# =============================================================================

def cinematica_inversa(x: float, y: float, z: float,
                       codo_arriba: bool = True) -> tuple[float, float, float] | None:
    """
    Calcula los ángulos articulares para alcanzar la posición (x, y, z).

    Args:
        x, y: coordenadas en el plano de trabajo (cm)
        z:    altura deseada del efector (cm)
        codo_arriba: True → solución con codo hacia arriba (elbow-up)

    Returns:
        (q1_deg, q2_deg, q3_cm) o None si la posición es inalcanzable
    """
    distancia = math.hypot(x, y)

    # Verificar alcance
    if distancia > (L1 + L2) or distancia < abs(L1 - L2):
        print(f"[cinematica_inversa] Posición ({x:.2f}, {y:.2f}) fuera de alcance. "
              f"Distancia={distancia:.2f}, max={L1+L2:.2f}, min={abs(L1-L2):.2f}")
        return None

    if not (Z_MIN <= z <= Z_MAX):
        print(f"[cinematica_inversa] Altura z={z:.2f} cm fuera de límites [{Z_MIN}, {Z_MAX}].")
        return None

    # Cálculo de q2 (ángulo del codo)
    cos_q2 = (distancia**2 - L1**2 - L2**2) / (2 * L1 * L2)
    cos_q2 = max(-1.0, min(1.0, cos_q2))  # proteger contra errores numéricos

    if codo_arriba:
        q2 = math.acos(cos_q2)
    else:
        q2 = -math.acos(cos_q2)

    # Cálculo de q1 (ángulo del hombro)
    k1 = L1 + L2 * math.cos(q2)
    k2 = L2 * math.sin(q2)
    q1 = math.atan2(y, x) - math.atan2(k2, k1)

    q1_deg = math.degrees(q1)
    q2_deg = math.degrees(q2)

    # Verificar límites articulares
    if not (Q1_MIN <= q1_deg <= Q1_MAX):
        print(f"[cinematica_inversa] q1={q1_deg:.1f}° fuera de límites [{Q1_MIN}, {Q1_MAX}].")
        return None
    if not (Q2_MIN <= q2_deg <= Q2_MAX):
        print(f"[cinematica_inversa] q2={q2_deg:.1f}° fuera de límites [{Q2_MIN}, {Q2_MAX}].")
        return None

    return q1_deg, q2_deg, z


# =============================================================================
# CONVERSIONES MOTOR ↔ GRADOS
# =============================================================================

def angulo_a_encoder(q_deg: float, ratio: float) -> int:
    """Convierte un ángulo articular (grados) a cuentas del encoder del motor."""
    return round(q_deg * ratio)


def encoder_a_angulo(counts: int, ratio: float) -> float:
    """Convierte cuentas del encoder a ángulo articular (grados)."""
    return counts / ratio


def altura_a_encoder(z_cm: float) -> int:
    """Convierte altura en cm a grados de giro del motor del eje Z."""
    return round(z_cm * GRADOS_MOTOR_POR_CM_Z)


def encoder_a_altura(counts: int) -> float:
    """Convierte grados del encoder del eje Z a altura en cm."""
    return counts / GRADOS_MOTOR_POR_CM_Z


# =============================================================================
# VERIFICACIÓN RÁPIDA
# =============================================================================

if __name__ == "__main__":
    imprimir_tabla_dh()

    # Prueba de ida y vuelta (FK → IK)
    print("=== PRUEBA CINEMÁTICA ===")
    casos = [
        (30.0,  45.0, 5.0),
        (0.0,   90.0, 3.0),
        (-45.0, 30.0, 4.0),
    ]
    for q1, q2, q3 in casos:
        x, y, z = cinematica_directa(q1, q2, q3)
        resultado = cinematica_inversa(x, y, z)
        print(f"\nEntrada  : q1={q1:.1f}°, q2={q2:.1f}°, z={q3:.1f} cm")
        print(f"CD → xyz : x={x:.3f}, y={y:.3f}, z={z:.3f} cm")
        if resultado:
            q1r, q2r, zr = resultado
            print(f"CI → q   : q1={q1r:.1f}°, q2={q2r:.1f}°, z={zr:.1f} cm")
            # Error de reconstrucción
            xr, yr, _ = cinematica_directa(q1r, q2r, zr)
            print(f"Error    : dx={abs(x-xr):.4f}, dy={abs(y-yr):.4f} cm")
        else:
            print("CI       : posición inalcanzable")
