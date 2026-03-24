#!/usr/bin/python3
"""
robot.py — Control del brazo SCARA vía NXT-Python

Asignación de motores (ajustar según construcción real):
  Motor A (Port.A) → Articulación 1 — hombro (q1)
  Motor B (Port.B) → Articulación 2 — codo   (q2)
  Motor C (Port.C) → Eje vertical / efector   (q3 / pinza)

Sensor táctil en S1 → homing de emergencia (opcional)

Referencia NXT-Python:
  https://ni.srht.site/nxt-python/latest/handbook/tutorial.html
"""

import time
import usb.backend.libusb1
import nxt.locator
from nxt.motor import Motor, Port as MotorPort
from nxt.sensor import Port as SensorPort
from nxt.sensor.generic import Touch

from cinematica import (
    angulo_a_encoder, encoder_a_angulo,
    altura_a_encoder, encoder_a_altura,
    RATIO_Q1, RATIO_Q2,
    Q1_HOME, Q2_HOME, Q3_HOME,
)

# =============================================================================
# CONFIGURACIÓN USB
# =============================================================================

DLL_PATH = (
    r"C:\Users\andre\OneDrive - Universidad del Istmo"
    r"\Desktop\SCARA\.venv\Lib\site-packages\usb1\libusb-1.0.dll"
)

# =============================================================================
# PARÁMETROS DE MOVIMIENTO
# =============================================================================

POTENCIA_BASE    = 40   # % — potencia motores de rotación (1-100)
POTENCIA_CODO    = 40
POTENCIA_VERTICAL = 35  # motor eje Z o pinza
RETARDO_MOVIMIENTO = 0.05   # segundos entre lecturas del encoder

# Tolerancia de posición en grados de encoder
TOLERANCIA_ENCODER = 3


# =============================================================================
# CLASE PRINCIPAL
# =============================================================================

class BrazoSCARA:
    """Interfaz de alto nivel para el brazo SCARA sobre NXT."""

    def __init__(self):
        self._brick  = None
        self._motor_q1 = None   # hombro
        self._motor_q2 = None   # codo
        self._motor_q3 = None   # eje Z / pinza
        self._touch    = None   # sensor táctil para homing

        # Estado articular actual (grados / cm)
        self.q1_actual = Q1_HOME
        self.q2_actual = Q2_HOME
        self.q3_actual = Q3_HOME

    # ------------------------------------------------------------------
    # Conexión / desconexión
    # ------------------------------------------------------------------

    def conectar(self):
        """Conecta con el brick NXT por USB."""
        backend = usb.backend.libusb1.get_backend(
            find_library=lambda x: DLL_PATH
        )
        print("[robot] Buscando brick NXT por USB...")
        self._brick = nxt.locator.find(backend=backend)
        nombre = self._brick.get_device_info()[0]
        print(f"[robot] Brick encontrado: {nombre}")

        self._motor_q1 = Motor(self._brick, MotorPort.A)
        self._motor_q2 = Motor(self._brick, MotorPort.B)
        self._motor_q3 = Motor(self._brick, MotorPort.C)

        try:
            self._touch = Touch(self._brick, SensorPort.S1)
            print("[robot] Sensor táctil listo en S1")
        except Exception:
            print("[robot] Sensor táctil no disponible — homing manual activo")

        return self

    def desconectar(self):
        """Frena todos los motores y libera la conexión."""
        self._frenar_todos()
        print("[robot] Motores frenados. Conexión cerrada.")

    def __enter__(self):
        self.conectar()
        return self

    def __exit__(self, *_):
        self.desconectar()

    # ------------------------------------------------------------------
    # Movimiento individual de motores
    # ------------------------------------------------------------------

    def _mover_motor(self, motor: Motor, grados_objetivo: int, potencia: int):
        """
        Mueve un motor a una posición absoluta del encoder (en grados).
        Usa control de bucle cerrado con el tacho integrado.
        """
        actual = motor.get_tacho().rotation_count
        delta  = grados_objetivo - actual

        if abs(delta) < TOLERANCIA_ENCODER:
            return  # ya está en posición

        sentido = 1 if delta > 0 else -1
        motor.run(abs(potencia) * sentido)

        while True:
            pos = motor.get_tacho().rotation_count
            restante = grados_objetivo - pos
            if sentido > 0 and pos >= grados_objetivo - TOLERANCIA_ENCODER:
                break
            if sentido < 0 and pos <= grados_objetivo + TOLERANCIA_ENCODER:
                break
            time.sleep(RETARDO_MOVIMIENTO)

        motor.brake()

    def _frenar_todos(self):
        for m in (self._motor_q1, self._motor_q2, self._motor_q3):
            if m:
                try:
                    m.brake()
                except Exception:
                    pass

    # ------------------------------------------------------------------
    # Movimiento articular de alto nivel
    # ------------------------------------------------------------------

    def mover_q1(self, angulo_deg: float):
        """Mueve la articulación 1 (hombro) al ángulo indicado (grados)."""
        enc = angulo_a_encoder(angulo_deg, RATIO_Q1)
        print(f"[robot] q1 → {angulo_deg:.1f}°  (encoder {enc})")
        self._mover_motor(self._motor_q1, enc, POTENCIA_BASE)
        self.q1_actual = angulo_deg

    def mover_q2(self, angulo_deg: float):
        """Mueve la articulación 2 (codo) al ángulo indicado (grados)."""
        enc = angulo_a_encoder(angulo_deg, RATIO_Q2)
        print(f"[robot] q2 → {angulo_deg:.1f}°  (encoder {enc})")
        self._mover_motor(self._motor_q2, enc, POTENCIA_CODO)
        self.q2_actual = angulo_deg

    def mover_q3(self, altura_cm: float):
        """Mueve el eje vertical al valor indicado (cm)."""
        enc = altura_a_encoder(altura_cm)
        print(f"[robot] q3 → {altura_cm:.1f} cm  (encoder {enc})")
        self._mover_motor(self._motor_q3, enc, POTENCIA_VERTICAL)
        self.q3_actual = altura_cm

    def mover_a(self, q1_deg: float, q2_deg: float, q3_cm: float):
        """
        Mueve el robot a una configuración articular completa.
        Secuencia segura: sube eje Z → mueve en plano → baja eje Z.
        """
        # 1. Subir a altura de tránsito antes de moverse en el plano
        from cinematica import Z_TRANSITO
        if self.q3_actual < Z_TRANSITO:
            self.mover_q3(Z_TRANSITO)

        # 2. Mover articulaciones en el plano (hombro y codo)
        self.mover_q1(q1_deg)
        self.mover_q2(q2_deg)

        # 3. Bajar a la altura objetivo
        self.mover_q3(q3_cm)

    # ------------------------------------------------------------------
    # Posiciones especiales
    # ------------------------------------------------------------------

    def ir_home(self):
        """Lleva el robot a la posición HOME."""
        print("[robot] Yendo a HOME...")
        self.mover_a(Q1_HOME, Q2_HOME, Q3_HOME)
        print("[robot] HOME alcanzado.")

    def resetear_encoders(self):
        """Resetea los contadores de todos los motores a cero."""
        for m in (self._motor_q1, self._motor_q2, self._motor_q3):
            m.reset_position(False)
        self.q1_actual = 0.0
        self.q2_actual = 0.0
        self.q3_actual = 0.0
        print("[robot] Encoders reseteados.")

    # ------------------------------------------------------------------
    # Efector final (pinza / copa)
    # ------------------------------------------------------------------

    def abrir_pinza(self):
        """Abre la pinza (o acciona el efector para soltar)."""
        print("[robot] Pinza: ABRIENDO")
        self._motor_q3.run(POTENCIA_VERTICAL)
        time.sleep(0.4)
        self._motor_q3.brake()

    def cerrar_pinza(self):
        """Cierra la pinza (o acciona el efector para tomar)."""
        print("[robot] Pinza: CERRANDO")
        self._motor_q3.run(-POTENCIA_VERTICAL)
        time.sleep(0.4)
        self._motor_q3.brake()

    # ------------------------------------------------------------------
    # Información
    # ------------------------------------------------------------------

    def leer_encoders(self) -> dict:
        """Devuelve las cuentas actuales de los tres encoders."""
        return {
            "q1_enc": self._motor_q1.get_tacho().rotation_count,
            "q2_enc": self._motor_q2.get_tacho().rotation_count,
            "q3_enc": self._motor_q3.get_tacho().rotation_count,
        }

    def estado(self) -> dict:
        """Devuelve el estado articular estimado."""
        enc = self.leer_encoders()
        return {
            "q1_deg": encoder_a_angulo(enc["q1_enc"], RATIO_Q1),
            "q2_deg": encoder_a_angulo(enc["q2_enc"], RATIO_Q2),
            "q3_cm":  encoder_a_altura(enc["q3_enc"]),
        }

    def tacto_presionado(self) -> bool:
        """Retorna True si el sensor táctil está presionado."""
        if self._touch is None:
            return False
        try:
            return self._touch.is_pressed()
        except Exception:
            return False


# =============================================================================
# PRUEBA RÁPIDA DE MOTORES
# =============================================================================

if __name__ == "__main__":
    with BrazoSCARA() as brazo:
        print("\n=== PRUEBA DE MOTORES ===")
        print("Reseteando encoders...")
        brazo.resetear_encoders()

        print("\nPrueba q1 (hombro): 45°")
        brazo.mover_q1(45)
        time.sleep(0.5)
        print(f"Estado: {brazo.estado()}")

        print("\nPrueba q2 (codo): 30°")
        brazo.mover_q2(30)
        time.sleep(0.5)
        print(f"Estado: {brazo.estado()}")

        print("\nVolviendo a HOME...")
        brazo.ir_home()
        print(f"Estado final: {brazo.estado()}")
