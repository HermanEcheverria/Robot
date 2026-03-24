#!/usr/bin/python3
"""
calibracion.py — Mapeo cámara → espacio de trabajo del robot

Método: homografía con 4+ puntos de correspondencia.
  1. Coloca marcadores en posiciones conocidas del área de trabajo.
  2. Ejecuta este script y haz clic en cada marcador en el orden indicado.
  3. La matriz de homografía queda guardada en calibracion.json.

Instalación:
    pip install opencv-python numpy

Uso posterior en otros módulos:
    from calibracion import pixel_a_robot
    x_cm, y_cm = pixel_a_robot(cx_px, cy_px)
"""

import json
import math
from pathlib import Path

import cv2
import numpy as np

# =============================================================================
# CONFIGURACIÓN
# =============================================================================

ARCHIVO_CALIBRACION = "calibracion.json"

# Puntos de calibración en coordenadas del ROBOT (cm).
# Coloca marcadores físicos en estas posiciones dentro del área de trabajo
# y haz clic en ellos en el MISMO ORDEN durante la calibración.
#
# Ejemplo con 4 esquinas de un rectángulo de 20×16 cm centrado en el origen:
PUNTOS_ROBOT_CM = [
    [  5.0,   5.0],   # punto 1 — esquina inferior izquierda
    [ 20.0,   5.0],   # punto 2 — esquina inferior derecha
    [ 20.0,  18.0],   # punto 3 — esquina superior derecha
    [  5.0,  18.0],   # punto 4 — esquina superior izquierda
]


# =============================================================================
# CALIBRACIÓN INTERACTIVA
# =============================================================================

class CalibradorHomografia:
    """Recolecta clics del usuario para calcular la homografía cámara→robot."""

    def __init__(self, puntos_robot: list[list[float]]):
        self._puntos_robot = np.array(puntos_robot, dtype=np.float32)
        self._puntos_pixel: list[list[int]] = []
        self._frame_actual = None

    def _callback_clic(self, event, x, y, *_):
        if event == cv2.EVENT_LBUTTONDOWN:
            n = len(self._puntos_pixel)
            if n < len(self._puntos_robot):
                self._puntos_pixel.append([x, y])
                print(f"  Punto {n+1}: píxel ({x}, {y})"
                      f" → robot ({self._puntos_robot[n][0]:.1f},"
                      f" {self._puntos_robot[n][1]:.1f}) cm")
                cv2.circle(self._frame_actual, (x, y), 6, (0, 255, 0), -1)
                cv2.putText(self._frame_actual, str(n + 1), (x + 8, y - 8),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
                cv2.imshow("Calibracion", self._frame_actual)

    def calibrar(self, camara_idx: int = 0) -> np.ndarray:
        """
        Abre la cámara y espera clics del usuario.
        Retorna la matriz de homografía (3×3).
        """
        cam = cv2.VideoCapture(camara_idx)
        if not cam.isOpened():
            raise RuntimeError(f"No se pudo abrir la cámara {camara_idx}.")

        cv2.namedWindow("Calibracion")
        cv2.setMouseCallback("Calibracion", self._callback_clic)

        n_puntos = len(self._puntos_robot)
        print(f"\n[calibracion] Haz clic en {n_puntos} puntos en este orden:")
        for i, p in enumerate(self._puntos_robot):
            print(f"  {i+1}. Robot ({p[0]:.1f}, {p[1]:.1f}) cm")
        print("  Presiona 'q' para cancelar, 'r' para reiniciar.\n")

        while True:
            ok, frame = cam.read()
            if not ok:
                break

            self._frame_actual = frame.copy()

            # Redibujar puntos ya capturados
            for idx, (px, py) in enumerate(self._puntos_pixel):
                cv2.circle(self._frame_actual, (px, py), 6, (0, 255, 0), -1)
                cv2.putText(self._frame_actual, str(idx + 1), (px + 8, py - 8),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)

            pendiente = n_puntos - len(self._puntos_pixel)
            texto = (f"Clic en punto {len(self._puntos_pixel)+1} "
                     f"({pendiente} restantes)")
            cv2.putText(self._frame_actual, texto, (10, 25),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 0), 2)
            cv2.imshow("Calibracion", self._frame_actual)

            if len(self._puntos_pixel) == n_puntos:
                print("[calibracion] Todos los puntos capturados. Calculando homografía...")
                break

            key = cv2.waitKey(30) & 0xFF
            if key == ord("q"):
                cam.release()
                cv2.destroyAllWindows()
                raise RuntimeError("Calibración cancelada por el usuario.")
            if key == ord("r"):
                self._puntos_pixel.clear()
                print("[calibracion] Puntos reiniciados.")

        cam.release()
        cv2.destroyAllWindows()

        pts_px = np.array(self._puntos_pixel, dtype=np.float32)
        H, _ = cv2.findHomography(pts_px, self._puntos_robot)
        print("[calibracion] Homografía calculada.")
        return H


# =============================================================================
# GUARDAR / CARGAR
# =============================================================================

def guardar_calibracion(H: np.ndarray, ruta: str = ARCHIVO_CALIBRACION):
    """Guarda la matriz de homografía en un archivo JSON."""
    datos = {"H": H.tolist()}
    with open(ruta, "w") as f:
        json.dump(datos, f, indent=2)
    print(f"[calibracion] Guardado en '{ruta}'.")


def cargar_calibracion(ruta: str = ARCHIVO_CALIBRACION) -> np.ndarray:
    """Carga la matriz de homografía desde un archivo JSON."""
    if not Path(ruta).exists():
        raise FileNotFoundError(
            f"No se encontró '{ruta}'. Ejecuta calibracion.py primero."
        )
    with open(ruta) as f:
        datos = json.load(f)
    H = np.array(datos["H"], dtype=np.float64)
    print(f"[calibracion] Homografía cargada desde '{ruta}'.")
    return H


# =============================================================================
# CONVERSIÓN PÍXEL → ROBOT
# =============================================================================

_H_cache: np.ndarray | None = None


def pixel_a_robot(cx_px: int, cy_px: int,
                  ruta: str = ARCHIVO_CALIBRACION) -> tuple[float, float]:
    """
    Convierte un centroide en píxeles a coordenadas del robot (cm).

    Args:
        cx_px, cy_px: centroide en píxeles
        ruta: archivo de calibración

    Returns:
        (x_cm, y_cm) en el sistema de referencia del robot
    """
    global _H_cache
    if _H_cache is None:
        _H_cache = cargar_calibracion(ruta)

    punto = np.array([[[float(cx_px), float(cy_px)]]], dtype=np.float32)
    resultado = cv2.perspectiveTransform(punto, _H_cache)
    x_cm = float(resultado[0][0][0])
    y_cm = float(resultado[0][0][1])
    return x_cm, y_cm


def distancia_px_a_cm(dist_px: float, ruta: str = ARCHIVO_CALIBRACION) -> float:
    """
    Estima cuántos cm equivalen a `dist_px` píxeles en el eje X
    (útil para validaciones rápidas).
    Usa la primera columna de la homografía como escala aproximada.
    """
    global _H_cache
    if _H_cache is None:
        _H_cache = cargar_calibracion(ruta)
    # escala ≈ norma de la primera columna de H
    escala = math.sqrt(_H_cache[0, 0]**2 + _H_cache[1, 0]**2)
    return dist_px * escala


# =============================================================================
# MAIN: ejecutar calibración interactiva
# =============================================================================

if __name__ == "__main__":
    print("=== CALIBRACIÓN CÁMARA → ROBOT ===")
    print(f"Se necesitan {len(PUNTOS_ROBOT_CM)} puntos de referencia.")

    cal = CalibradorHomografia(PUNTOS_ROBOT_CM)
    H = cal.calibrar(camara_idx=0)
    guardar_calibracion(H)

    # Verificación: convertir los mismos píxeles capturados
    print("\n=== VERIFICACIÓN ===")
    for i, (px, py) in enumerate(cal._puntos_pixel):
        xr, yr = pixel_a_robot(px, py)
        xr_esp, yr_esp = PUNTOS_ROBOT_CM[i]
        error = math.sqrt((xr - xr_esp)**2 + (yr - yr_esp)**2)
        print(f"  Punto {i+1}: obtenido ({xr:.2f}, {yr:.2f}) cm  "
              f"esperado ({xr_esp:.2f}, {yr_esp:.2f}) cm  "
              f"error={error:.3f} cm")
