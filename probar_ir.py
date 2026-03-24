#!/usr/bin/python3
import time
import usb.backend.libusb1
import nxt.locator
from nxt.sensor import Port
from nxt.sensor.generic import Light

DLL_PATH = r"C:\Users\andre\OneDrive - Universidad del Istmo\Desktop\SCARA\.venv\Lib\site-packages\usb1\libusb-1.0.dll"

backend = usb.backend.libusb1.get_backend(
    find_library=lambda x: DLL_PATH
)

with nxt.locator.find(backend=backend) as brick:
    print("Brick:", brick.get_device_info()[0])
    print("Probando Light Sensor en S4...")

    sensor = Light(brick, Port.S4)

    while True:
        try:
            # Luz ambiente
            ambient = sensor.get_sample()
            print("Luz:", ambient)
        except Exception as e:
            print("Error leyendo sensor de luz:", e)

        time.sleep(1)   