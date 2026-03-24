from roboflow import Roboflow

rf = Roboflow(api_key="KvdXRf4HmDAE1kWQGSLI")
project = rf.workspace("yolov8-inuiq").project("yolov8-od-bsshk")
version = project.version(6)
dataset = version.download("yolov8")
print("Dataset descargado en:", dataset.location)
