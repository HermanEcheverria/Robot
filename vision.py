#!/usr/bin/python3
"""
vision.py — Subsistema de visión artificial con YOLO

Responsabilidades:
  - Cargar el modelo YOLO entrenado.
  - Capturar fotogramas de la webcam.
  - Detectar pelotas rojas y azules.
  - Devolver clase, confianza y centroide en píxeles.

Instalación de dependencias:
    pip install ultralytics opencv-python
"""

import cv2
import threading
from ultralytics import YOLO
from pathlib import Path

# =============================================================================
# CONFIGURACIÓN
# =============================================================================

RUTA_MODELO     = "modelo/best_openvino_model"  # ruta al modelo entrenado
INDICE_CAMARA   = 0                   # 0 = primera webcam USB
CONFIANZA_MIN   = 0.50                # umbral mínimo de confianza
ANCHO_FRAME     = 640
ALTO_FRAME      = 480
IMGSZ_INFERENCIA = 320               # tamaño de imagen para YOLO (menor = más rápido)
SALTAR_FRAMES    = 2                  # correr YOLO cada N frames (1 = todos)
NUM_HILOS        = 4                  # hilos para inferencia ONNX

# Nombres de clase que debe reconocer el modelo
# Acepta tanto los nombres en español como los del dataset descargado (BlueBall/RedBall)
CLASE_AZUL = "pelota_azul"
CLASE_ROJA = "pelota_roja"

# Mapeo de nombres del dataset → nombre interno del sistema
_ALIAS_CLASES = {
    "BlueBall":    CLASE_AZUL,
    "blueball":    CLASE_AZUL,
    "blue ball":   CLASE_AZUL,
    "pelota_azul": CLASE_AZUL,
    "RedBall":     CLASE_ROJA,
    "redball":     CLASE_ROJA,
    "red ball":    CLASE_ROJA,
    "pelota_roja": CLASE_ROJA,
}


# =============================================================================
# CLASE PRINCIPAL
# =============================================================================

class SistemaVision:
    """Encapsula la cámara y el modelo YOLO."""

    def __init__(self, ruta_modelo: str = RUTA_MODELO, indice_camara = INDICE_CAMARA):
        self._modelo = None
        self._camara = None
        self._ruta_modelo = ruta_modelo
        self._indice_camara = indice_camara
        self._frame_count = 0
        self._last_dets = []
        # Hilo de inferencia asíncrona
        self._lock = threading.Lock()
        self._inference_frame = None
        self._inference_result = []
        self._inference_thread = None
        self._running = False

    # ------------------------------------------------------------------
    # Ciclo de vida
    # ------------------------------------------------------------------

    def iniciar(self):
        """Carga el modelo y abre la cámara."""
        self._cargar_modelo()
        self._abrir_camara()
        self._running = True
        self._inference_thread = threading.Thread(target=self._bucle_inferencia, daemon=True)
        self._inference_thread.start()

    def cerrar(self):
        """Libera la cámara."""
        self._running = False
        if self._camara and self._camara.isOpened():
            self._camara.release()
        cv2.destroyAllWindows()

    def __enter__(self):
        self.iniciar()
        return self

    def __exit__(self, *_):
        self.cerrar()

    # ------------------------------------------------------------------
    # Internos
    # ------------------------------------------------------------------

    def _bucle_inferencia(self):
        """Hilo dedicado: corre YOLO en cuanto hay un frame nuevo."""
        while self._running:
            with self._lock:
                frame = self._inference_frame
                self._inference_frame = None
            if frame is None:
                continue
            resultados = self._modelo(frame, conf=CONFIANZA_MIN, verbose=False,
                                      imgsz=IMGSZ_INFERENCIA)
            detecciones = []
            for r in resultados:
                for box in r.boxes:
                    cls_id    = int(box.cls[0])
                    clase     = self._modelo.names[cls_id]
                    confianza = float(box.conf[0])
                    x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
                    cx = (x1 + x2) // 2
                    cy = (y1 + y2) // 2
                    clase_normalizada = _ALIAS_CLASES.get(clase)
                    if clase_normalizada:
                        detecciones.append({
                            "clase":     clase_normalizada,
                            "confianza": confianza,
                            "cx":        cx,
                            "cy":        cy,
                            "bbox":      (x1, y1, x2, y2),
                        })
            with self._lock:
                self._inference_result = detecciones

    def _cargar_modelo(self):
        if not Path(self._ruta_modelo).exists():
            raise FileNotFoundError(
                f"No se encontró el modelo en '{self._ruta_modelo}'.\n"
                "Entrena primero el modelo y coloca best.pt / best.onnx / best_openvino_model en modelo/."
            )
        self._modelo = YOLO(self._ruta_modelo, task="detect")
        print(f"[vision] Modelo cargado: {self._ruta_modelo}")

    def _abrir_camara(self):
        # Acepta índice entero (webcam local) o string URL (IP Webcam, DroidCam, RTSP)
        fuente = int(self._indice_camara) if str(self._indice_camara).isdigit() else self._indice_camara
        self._camara = cv2.VideoCapture(fuente)
        if not self._camara.isOpened():
            raise RuntimeError(f"No se pudo abrir la cámara: {fuente}")
        self._camara.set(cv2.CAP_PROP_FRAME_WIDTH,  ANCHO_FRAME)
        self._camara.set(cv2.CAP_PROP_FRAME_HEIGHT, ALTO_FRAME)
        print(f"[vision] Cámara abierta: {fuente} ({ANCHO_FRAME}×{ALTO_FRAME})")

    # ------------------------------------------------------------------
    # API pública
    # ------------------------------------------------------------------

    def capturar_frame(self):
        """
        Captura un fotograma de la cámara.

        Returns:
            frame (np.ndarray) o None si falla la captura
        """
        ok, frame = self._camara.read()
        return frame if ok else None

    def detectar(self, frame) -> list[dict]:
        """
        Corre inferencia YOLO sobre un fotograma.

        Args:
            frame: imagen BGR de OpenCV (np.ndarray)

        Returns:
            Lista de detecciones. Cada elemento es un dict con:
              - 'clase'     : str  ('pelota_azul' o 'pelota_roja')
              - 'confianza' : float (0-1)
              - 'cx'        : int   centroide X en píxeles
              - 'cy'        : int   centroide Y en píxeles
              - 'bbox'      : (x1, y1, x2, y2) en píxeles
        """
        # Enviar frame al hilo de inferencia (no bloquea)
        with self._lock:
            self._inference_frame = frame.copy()
            dets = list(self._inference_result)
        self._last_dets = dets
        return dets

    def detectar_mejor(self, frame) -> dict | None:
        """
        Devuelve únicamente la detección con mayor confianza, o None si no hay ninguna.
        """
        dets = self.detectar(frame)
        if not dets:
            return None
        return max(dets, key=lambda d: d["confianza"])

    def dibujar(self, frame, detecciones: list[dict]):
        """
        Dibuja los bounding boxes y etiquetas sobre el fotograma (in-place).

        Returns:
            frame anotado
        """
        colores = {
            CLASE_AZUL: (255, 100,   0),   # azul
            CLASE_ROJA: (  0,   0, 220),   # rojo
        }
        for d in detecciones:
            x1, y1, x2, y2 = d["bbox"]
            color = colores.get(d["clase"], (0, 255, 0))
            etiqueta = f"{d['clase']} {d['confianza']:.2f}"

            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
            cv2.circle(frame, (d["cx"], d["cy"]), 5, color, -1)
            cv2.putText(frame, etiqueta, (x1, y1 - 8),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)
        return frame


# =============================================================================
# DEMO EN TIEMPO REAL
# =============================================================================

if __name__ == "__main__":
    with SistemaVision() as sv:
        print("Presiona 'q' para salir, 's' para guardar captura.")
        n_captura = 0

        while True:
            frame = sv.capturar_frame()
            if frame is None:
                print("[vision] Error al capturar fotograma.")
                break

            dets = sv.detectar(frame)
            frame_anotado = sv.dibujar(frame.copy(), dets)

            if dets:
                mejor = max(dets, key=lambda d: d["confianza"])
                print(f"Detectado: {mejor['clase']}  conf={mejor['confianza']:.2f}"
                      f"  centroide=({mejor['cx']}, {mejor['cy']})")

            cv2.imshow("Vision SCARA", frame_anotado)
            tecla = cv2.waitKey(1) & 0xFF

            if tecla == ord("q"):
                break
            elif tecla == ord("s"):
                nombre = f"captura_{n_captura:04d}.jpg"
                cv2.imwrite(nombre, frame_anotado)
                print(f"Guardado: {nombre}")
                n_captura += 1
