#!/usr/bin/python3
import time
import usb.backend.libusb1
import nxt.locator

from nxt.sensor import Port
from nxt.sensor.generic import Touch, Sound, Ultrasonic

# Para infrarrojo HiTechnic
try:
    from nxt.sensor.hitechnic import IRSeekerv2
except Exception:
    IRSeekerv2 = None

DLL_PATH = r"C:\Users\andre\OneDrive - Universidad del Istmo\Desktop\SCARA\.venv\Lib\site-packages\usb1\libusb-1.0.dll"

backend = usb.backend.libusb1.get_backend(
    find_library=lambda x: DLL_PATH
)

def main():
    print("Buscando brick...")

    with nxt.locator.find(backend=backend) as brick:
        nombre = brick.get_device_info()[0]
        print(f"Brick encontrado: {nombre}")
        print("-" * 60)

        # Cambia estos puertos si tus sensores están en otra entrada
        PUERTO_TOUCH = Port.S1
        PUERTO_SOUND = Port.S2
        PUERTO_ULTRA = Port.S3
        PUERTO_IR    = Port.S4

        touch = None
        sound = None
        ultra = None
        ir = None

        try:
            touch = Touch(brick, PUERTO_TOUCH)
            print("Touch listo en S1")
        except Exception as e:
            print(f"No se pudo iniciar Touch: {e}")

        try:
            sound = Sound(brick, PUERTO_SOUND)
            print("Sound listo en S2")
        except Exception as e:
            print(f"No se pudo iniciar Sound: {e}")

        try:
            ultra = Ultrasonic(brick, PUERTO_ULTRA)
            print("Ultrasonic listo en S3")
        except Exception as e:
            print(f"No se pudo iniciar Ultrasonic: {e}")

        if IRSeekerv2 is not None:
            try:
                ir = IRSeekerv2(brick, PUERTO_IR)
                print("IR HiTechnic listo en S4")
            except Exception as e:
                print(f"No se pudo iniciar IR: {e}")
        else:
            print("Clase IRSeekerv2 no disponible en esta instalación.")

        print("-" * 60)
        print("Leyendo sensores... Ctrl + C para salir.")
        print("-" * 60)

        while True:
            if touch is not None:
                try:
                    estado = "PRESIONADO" if touch.is_pressed() else "LIBRE"
                    print(f"Touch       : {estado}")
                except Exception as e:
                    print(f"Touch       : Error -> {e}")

            if sound is not None:
                try:
                    print(f"Sonido      : {sound.get_loudness()}")
                except Exception as e:
                    print(f"Sonido      : Error -> {e}")

            if ultra is not None:
                try:
                    print(f"Ultrasonico : {ultra.get_distance()} cm")
                except Exception as e:
                    print(f"Ultrasonico : Error -> {e}")

            if ir is not None:
                try:
                    data = {
                        "direccion": ir.get_dir() if hasattr(ir, "get_dir") else "N/D",
                        "dc": ir.get_dc_values() if hasattr(ir, "get_dc_values") else "N/D",
                        "ac": ir.get_ac_values() if hasattr(ir, "get_ac_values") else "N/D",
                    }
                    print(f"Infrarrojo  : {data}")
                except Exception as e:
                    print(f"Infrarrojo  : Error -> {e}")

            print("-" * 60)
            time.sleep(1)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nPrueba terminada por el usuario.")