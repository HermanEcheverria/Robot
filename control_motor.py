#!/usr/bin/python3
import time
import usb.backend.libusb1
import nxt.locator
from nxt.motor import Motor, Port

DLL_PATH = r"C:\Users\andre\OneDrive - Universidad del Istmo\Desktop\SCARA\.venv\Lib\site-packages\usb1\libusb-1.0.dll"

backend = usb.backend.libusb1.get_backend(
    find_library=lambda x: DLL_PATH
)

with nxt.locator.find(backend=backend) as brick:
    print("Brick:", brick.get_device_info()[0])
    print("Motor en puerto A")

    motor = Motor(brick, Port.A)

    while True:
        print("\n=== CONTROL MOTOR ===")
        print("1. Adelante")
        print("2. Atrás")
        print("3. Detener")
        print("4. Girar grados")
        print("5. Leer encoder")
        print("6. Reset encoder")
        print("7. Salir")

        op = input("Opción: ").strip()

        if op == "1":
            power = int(input("Potencia (1-100): "))
            motor.run(abs(power))
            print("Motor girando hacia adelante")

        elif op == "2":
            power = int(input("Potencia (1-100): "))
            motor.run(-abs(power))
            print("Motor girando hacia atrás")

        elif op == "3":
            motor.brake()
            print("Motor detenido")

        elif op == "4":
            grados = int(input("Grados a girar (negativo = reversa): "))
            power = int(input("Potencia (1-100): "))

            inicio = motor.get_tacho().rotation_count
            objetivo = inicio + grados
            sentido = 1 if grados >= 0 else -1

            motor.run(abs(power) * sentido)

            while True:
                actual = motor.get_tacho().rotation_count
                print(f"Actual: {actual}°", end="\r")

                if (sentido > 0 and actual >= objetivo) or (sentido < 0 and actual <= objetivo):
                    break

                time.sleep(0.02)

            motor.brake()
            final = motor.get_tacho().rotation_count
            print(f"\nMovimiento terminado. Final: {final}°")

        elif op == "5":
            t = motor.get_tacho()
            print(f"Tacho count      : {t.tacho_count}")
            print(f"Block tacho count: {t.block_tacho_count}")
            print(f"Rotation count   : {t.rotation_count}")

        elif op == "6":
            motor.reset_position(False)
            print("Encoder reseteado")

        elif op == "7":
            motor.brake()
            print("Saliendo...")
            break

        else:
            print("Opción inválida")