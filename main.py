#!/usr/bin/python3
"""
main.py — Integración completa del sistema SCARA clasificador

Flujo de ejecución:
  1. Capturar fotograma de webcam
  2. Detectar pelota con YOLO (clase + centroide en píxeles)
  3. Convertir centroide a coordenadas del robot (cm) mediante homografía
  4. Resolver cinemática inversa para obtener ángulos articulares
  5. Mover brazo NXT: ir → tomar → ir a zona destino → soltar → home

Ejecutar:
    py main.py

Argumentos opcionales (flags):
    --sin-robot     Simula el robot sin conectar el NXT (útil para probar visión)
    --sin-camara    Usa una imagen estática en lugar de la webcam
"""

import argparse
import sys
import time
import threading

import cv2

from vision      import SistemaVision, CLASE_AZUL, CLASE_ROJA
from calibracion import pixel_a_robot
from cinematica  import cinematica_inversa, Z_TOMAR, Z_SOLTAR, Z_TRANSITO

# =============================================================================
# ZONAS DE DEPÓSITO (coordenadas en el sistema de referencia del robot, cm)
# IMPORTANTE: medir estas posiciones con el robot real
# =============================================================================

ZONA_AZUL = (18.0, 10.0)   # (x, y) en cm
ZONA_ROJA = ( 5.0, 10.0)   # (x, y) en cm

# Punto de recogida: donde el robot toma la pelota del área de detección
# Se calcula dinámicamente a partir de la detección, pero este valor es
# el fallback si la conversión falla.
PUNTO_TOMA_DEFAULT = (12.0, 8.0)   # (x, y) en cm


# =============================================================================
# LÓGICA DE CLASIFICACIÓN
# =============================================================================

def zona_para_clase(clase: str) -> tuple[float, float]:
    """Retorna la coordenada (x, y) de la zona de destino según la clase."""
    if clase == CLASE_AZUL:
        return ZONA_AZUL
    if clase == CLASE_ROJA:
        return ZONA_ROJA
    raise ValueError(f"Clase desconocida: '{clase}'")


def clasificar_pelota(brazo, clase: str, x_toma: float, y_toma: float):
    """
    Secuencia completa de clasificación de una pelota:
      1. Ir sobre el punto de toma
      2. Bajar y tomar
      3. Subir
      4. Ir sobre la zona destino
      5. Bajar y soltar
      6. Volver a HOME
    """
    print(f"\n[main] === CLASIFICANDO {clase.upper()} ===")
    print(f"[main] Punto de toma : ({x_toma:.2f}, {y_toma:.2f}) cm")

    # --- Resolver IK para el punto de toma ---
    ik_toma = cinematica_inversa(x_toma, y_toma, Z_TOMAR)
    if ik_toma is None:
        print("[main] ADVERTENCIA: punto de toma fuera de alcance. Usando HOME.")
        brazo.ir_home()
        return

    # --- Resolver IK para la zona destino ---
    x_dest, y_dest = zona_para_clase(clase)
    ik_dest = cinematica_inversa(x_dest, y_dest, Z_SOLTAR)
    if ik_dest is None:
        print(f"[main] ADVERTENCIA: zona {clase} fuera de alcance. Cancelando.")
        return

    q1_toma, q2_toma, _ = ik_toma
    q1_dest, q2_dest, _ = ik_dest

    print(f"[main] IK toma  : q1={q1_toma:.1f}°, q2={q2_toma:.1f}°")
    print(f"[main] IK destino: q1={q1_dest:.1f}°, q2={q2_dest:.1f}°")

    # --- Secuencia de movimiento ---
    # 1. Ir sobre punto de toma a altura de tránsito
    brazo.mover_a(q1_toma, q2_toma, Z_TRANSITO)

    # 2. Bajar y cerrar pinza (tomar)
    brazo.mover_q3(Z_TOMAR)
    brazo.cerrar_pinza()
    time.sleep(0.3)

    # 3. Subir con la pelota
    brazo.mover_q3(Z_TRANSITO)

    # 4. Ir sobre zona destino
    brazo.mover_q1(q1_dest)
    brazo.mover_q2(q2_dest)

    # 5. Bajar y soltar
    brazo.mover_q3(Z_SOLTAR)
    brazo.abrir_pinza()
    time.sleep(0.3)

    # 6. Subir y volver a HOME
    brazo.mover_q3(Z_TRANSITO)
    brazo.ir_home()
    print(f"[main] Pelota {clase} depositada en zona correspondiente.")


# =============================================================================
# MODO SIMULACIÓN (sin NXT conectado)
# =============================================================================

class BrazoSimulado:
    """Reemplaza BrazoSCARA cuando se ejecuta con --sin-robot."""

    def conectar(self): print("[sim] Robot simulado conectado.")
    def desconectar(self): print("[sim] Robot simulado desconectado.")
    def ir_home(self): print("[sim] HOME")
    def mover_a(self, q1, q2, z): print(f"[sim] mover_a q1={q1:.1f}° q2={q2:.1f}° z={z:.1f}cm")
    def mover_q1(self, q): print(f"[sim] mover_q1 {q:.1f}°")
    def mover_q2(self, q): print(f"[sim] mover_q2 {q:.1f}°")
    def mover_q3(self, z): print(f"[sim] mover_q3 {z:.1f}cm")
    def cerrar_pinza(self): print("[sim] pinza CERRADA")
    def abrir_pinza(self):  print("[sim] pinza ABIERTA")
    def resetear_encoders(self): print("[sim] encoders reseteados")
    def __enter__(self): self.conectar(); return self
    def __exit__(self, *_): self.desconectar()


# =============================================================================
# BUCLE PRINCIPAL
# =============================================================================

def bucle_principal(brazo, vision: SistemaVision, imagen_estatica=None):
    """
    Bucle de detección y clasificación continua.
    Presiona 'q' para salir, 'p' para pausar/reanudar.
    """
    pausa = False
    robot_ocupado = False   # True mientras el robot ejecuta una clasificación
    print("\n[main] Sistema activo. Presiona 'q' para salir, 'p' para pausar.\n")

    def _clasificar_en_hilo(clase, x_robot, y_robot):
        nonlocal robot_ocupado
        clasificar_pelota(brazo, clase, x_robot, y_robot)
        time.sleep(3.0)   # espera a que la pelota sea retirada
        robot_ocupado = False

    while True:
        # Capturar fotograma
        if imagen_estatica is not None:
            frame = imagen_estatica.copy()
        else:
            frame = vision.capturar_frame()
            if frame is None:
                print("[main] Error de cámara.")
                break

        # Detectar
        dets = vision.detectar(frame)
        frame_anotado = vision.dibujar(frame.copy(), dets)

        if not pausa and not robot_ocupado and dets:
            mejor = max(dets, key=lambda d: d["confianza"])
            clase      = mejor["clase"]
            confianza  = mejor["confianza"]
            cx_px      = mejor["cx"]
            cy_px      = mejor["cy"]

            print(f"[main] Detectado: {clase}  conf={confianza:.2f}"
                  f"  píxel=({cx_px}, {cy_px})")

            try:
                x_robot, y_robot = pixel_a_robot(cx_px, cy_px)
                print(f"[main] Robot coords: ({x_robot:.2f}, {y_robot:.2f}) cm")
            except FileNotFoundError:
                print("[main] ADVERTENCIA: calibracion.json no encontrado. "
                      "Usando posición por defecto.")
                x_robot, y_robot = PUNTO_TOMA_DEFAULT

            # Lanzar clasificación en hilo separado para no bloquear el video
            robot_ocupado = True
            threading.Thread(target=_clasificar_en_hilo,
                             args=(clase, x_robot, y_robot),
                             daemon=True).start()

        # Mostrar video
        estado_texto = "ROBOT" if robot_ocupado else ("PAUSA" if pausa else "ACTIVO")
        cv2.putText(frame_anotado, f"Estado: {estado_texto}", (10, 25),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 255), 2)
        cv2.imshow("SCARA Vision", frame_anotado)

        tecla = cv2.waitKey(30) & 0xFF
        if tecla == ord("q"):
            print("[main] Saliendo...")
            break
        elif tecla == ord("p"):
            pausa = not pausa
            print(f"[main] {'PAUSADO' if pausa else 'REANUDADO'}")

    cv2.destroyAllWindows()


# =============================================================================
# PUNTO DE ENTRADA
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description="Sistema SCARA clasificador de pelotas")
    parser.add_argument("--sin-robot",   action="store_true",
                        help="Simular robot sin conectar NXT")
    parser.add_argument("--sin-modelo",  action="store_true",
                        help="Usar YOLOv8n genérico en lugar del modelo entrenado (para pruebas)")
    parser.add_argument("--camara",      metavar="FUENTE",
                        help="Índice (0,1,2) o URL IP Webcam (http://192.168.x.x:8080/video)")
    parser.add_argument("--sin-camara",  metavar="IMAGEN",
                        help="Usar imagen estática en lugar de webcam")
    args = parser.parse_args()

    # --- Seleccionar robot real o simulado ---
    if args.sin_robot:
        brazo_cls = BrazoSimulado
    else:
        from robot import BrazoSCARA
        brazo_cls = BrazoSCARA

    # --- Fuente de cámara ---
    fuente_camara = args.camara if args.camara else 0

    # --- Imagen estática o webcam ---
    imagen_estatica = None
    if args.sin_camara:
        imagen_estatica = cv2.imread(args.sin_camara)
        if imagen_estatica is None:
            print(f"[main] No se pudo cargar la imagen '{args.sin_camara}'.")
            sys.exit(1)

    # --- Modelo YOLO ---
    if args.sin_modelo:
        modelo = "yolov8n.pt"
        print(f"[main] Modo --sin-modelo: usando '{modelo}' (detección genérica, no distingue colores)")
    else:
        modelo = "modelo/best_openvino_model"

    # --- Iniciar sistema ---
    with brazo_cls() as brazo:
        brazo.resetear_encoders()
        brazo.ir_home()

        with SistemaVision(ruta_modelo=modelo, indice_camara=fuente_camara) as vision:
            bucle_principal(brazo, vision, imagen_estatica)

        brazo.ir_home()

    print("[main] Sistema apagado correctamente.")


if __name__ == "__main__":
    main()
