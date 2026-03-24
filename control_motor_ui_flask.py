from flask import Flask, request, jsonify, render_template_string
import threading
import time

import usb.backend.libusb1
import nxt.locator
from nxt.motor import Motor, Port

app = Flask(__name__)

# ============================================================
# CONFIGURACION USB / NXT
# ============================================================
DLL_PATH = r"C:\Users\andre\OneDrive - Universidad del Istmo\Desktop\SCARA\.venv\Lib\site-packages\usb1\libusb-1.0.dll"

backend = usb.backend.libusb1.get_backend(
    find_library=lambda x: DLL_PATH
)

brick = None
motor = None
lock = threading.Lock()


def conectar_motor():
    global brick, motor
    with lock:
        if brick is None:
            brick = nxt.locator.find(backend=backend)
        if motor is None:
            motor = Motor(brick, Port.A)
    return brick, motor


def leer_estado_motor():
    try:
        _, m = conectar_motor()
        t = m.get_tacho()
        return {
            "ok": True,
            "rotation_count": t.rotation_count,
            "block_tacho_count": t.block_tacho_count,
            "tacho_count": t.tacho_count,
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}


HTML = """
<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Control Motor NXT</title>
  <style>
    body {
      font-family: Arial, sans-serif;
      background: #eef2f7;
      margin: 0;
      padding: 24px;
      color: #1f2937;
    }
    .wrap {
      max-width: 980px;
      margin: 0 auto;
    }
    .card {
      background: white;
      border-radius: 20px;
      box-shadow: 0 10px 30px rgba(0,0,0,0.08);
      padding: 24px;
      margin-bottom: 20px;
    }
    h1, h2 {
      margin-top: 0;
    }
    .status {
      padding: 12px 14px;
      border-radius: 12px;
      background: #eef2ff;
      margin-top: 12px;
      white-space: pre-wrap;
    }
    .layout {
      display: grid;
      grid-template-columns: 1.2fr 1fr;
      gap: 20px;
    }
    .remote {
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 16px;
      margin-top: 12px;
    }
    .remote-row {
      display: flex;
      gap: 16px;
      align-items: center;
      justify-content: center;
      width: 100%;
    }
    .remote-btn {
      width: 110px;
      height: 110px;
      border: none;
      border-radius: 24px;
      font-size: 34px;
      font-weight: 800;
      cursor: pointer;
      color: white;
      box-shadow: 0 10px 20px rgba(0,0,0,0.12);
      transition: transform 0.08s ease, opacity 0.2s ease;
      user-select: none;
      -webkit-user-select: none;
      touch-action: manipulation;
    }
    .remote-btn:active {
      transform: scale(0.97);
    }
    .up { background: #2563eb; }
    .down { background: #7c3aed; }
    .stop { background: #dc2626; }
    .soft { background: #475569; }
    .panel {
      display: grid;
      gap: 18px;
    }
    label {
      display: block;
      font-weight: 700;
      margin-bottom: 8px;
    }
    input[type="number"], input[type="range"] {
      width: 100%;
      box-sizing: border-box;
    }
    input[type="number"] {
      padding: 10px 12px;
      border: 1px solid #d1d5db;
      border-radius: 10px;
      font-size: 16px;
    }
    .button-row {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
      gap: 12px;
      margin-top: 12px;
    }
    button.action {
      border: none;
      border-radius: 12px;
      padding: 14px 16px;
      font-size: 16px;
      cursor: pointer;
      background: #059669;
      color: white;
      font-weight: 700;
    }
    button.action.secondary {
      background: #475569;
    }
    .value-box {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 12px;
      margin-top: 14px;
    }
    .value {
      background: #f8fafc;
      border: 1px solid #e5e7eb;
      border-radius: 12px;
      padding: 14px;
      text-align: center;
    }
    .big {
      font-size: 26px;
      font-weight: 800;
      margin-top: 8px;
    }
    .help {
      color: #475569;
      font-size: 14px;
      margin-top: 8px;
      line-height: 1.4;
    }
    .keys {
      margin-top: 10px;
      background: #f8fafc;
      border: 1px solid #e5e7eb;
      border-radius: 12px;
      padding: 12px;
      font-size: 14px;
    }
    @media (max-width: 860px) {
      .layout {
        grid-template-columns: 1fr;
      }
      .remote-btn {
        width: 90px;
        height: 90px;
      }
      .value-box {
        grid-template-columns: 1fr;
      }
    }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="card">
      <h1>Control tipo mando - Motor NXT Puerto A</h1>
      <p>Usa los botones grandes o el teclado para controlar el motor como si fuera un mando.</p>
      <div id="status" class="status">Cargando estado...</div>
    </div>

    <div class="layout">
      <div class="card">
        <h2>Mando principal</h2>
        <label for="power">Potencia: <span id="powerValue">50</span></label>
        <input id="power" type="range" min="1" max="100" value="50" oninput="powerValue.textContent = this.value" />

        <div class="remote">
          <div class="remote-row">
            <button class="remote-btn up" onmousedown="runMotor(1)" onmouseup="stopMotor()" onmouseleave="stopMotor()" ontouchstart="runMotor(1)" ontouchend="stopMotor()">▲</button>
          </div>
          <div class="remote-row">
            <button class="remote-btn stop" onclick="stopMotor()">■</button>
          </div>
          <div class="remote-row">
            <button class="remote-btn down" onmousedown="runMotor(-1)" onmouseup="stopMotor()" onmouseleave="stopMotor()" ontouchstart="runMotor(-1)" ontouchend="stopMotor()">▼</button>
          </div>
        </div>

        <div class="keys">
          <strong>Controles por teclado:</strong><br>
          Flecha arriba o tecla <strong>W</strong> = Adelante<br>
          Flecha abajo o tecla <strong>S</strong> = Atrás<br>
          Barra espaciadora = Detener
        </div>
      </div>

      <div class="card panel">
        <div>
          <h2>Movimiento exacto</h2>
          <label for="degrees">Grados</label>
          <input id="degrees" type="number" value="180" />
          <label for="stepPower" style="margin-top:12px;">Potencia</label>
          <input id="stepPower" type="number" value="40" min="1" max="100" />
          <div class="button-row">
            <button class="action" onclick="moveDegrees()">Mover exacto</button>
          </div>
          <div class="help">Puedes usar grados negativos para invertir el giro.</div>
        </div>

        <div>
          <h2>Encoder / Tacómetro</h2>
          <div class="button-row">
            <button class="action secondary" onclick="refreshState()">Actualizar lectura</button>
            <button class="action secondary" onclick="resetEncoder()">Reset encoder</button>
          </div>
          <div class="value-box">
            <div class="value">
              <div>Rotation Count</div>
              <div id="rotationCount" class="big">-</div>
            </div>
            <div class="value">
              <div>Block Tacho Count</div>
              <div id="blockTachoCount" class="big">-</div>
            </div>
            <div class="value">
              <div>Tacho Count</div>
              <div id="tachoCount" class="big">-</div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>

  <script>
    const statusBox = document.getElementById('status');
    let isRunning = false;
    let lastDirection = 0;

    function setStatus(msg) {
      statusBox.textContent = msg;
    }

    function updateValues(data) {
      if (data.rotation_count !== undefined) {
        document.getElementById('rotationCount').textContent = data.rotation_count;
      }
      if (data.block_tacho_count !== undefined) {
        document.getElementById('blockTachoCount').textContent = data.block_tacho_count;
      }
      if (data.tacho_count !== undefined) {
        document.getElementById('tachoCount').textContent = data.tacho_count;
      }
    }

    async function postJson(url, payload) {
      const res = await fetch(url, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(payload || {})
      });
      return await res.json();
    }

    async function runMotor(direction) {
      if (isRunning && lastDirection === direction) return;
      const power = parseInt(document.getElementById('power').value, 10);
      const data = await postJson('/api/run', { power, direction });
      if (data.ok) {
        isRunning = true;
        lastDirection = direction;
        setStatus(`Motor corriendo. Potencia: ${data.power}`);
      } else {
        setStatus(`Error: ${data.error}`);
      }
      await refreshState();
    }

    async function stopMotor() {
      if (!isRunning && lastDirection === 0) return;
      const data = await postJson('/api/stop');
      if (data.ok) {
        isRunning = false;
        lastDirection = 0;
        setStatus('Motor detenido');
      } else {
        setStatus(`Error: ${data.error}`);
      }
      await refreshState();
    }

    async function moveDegrees() {
      const degrees = parseInt(document.getElementById('degrees').value, 10);
      const power = parseInt(document.getElementById('stepPower').value, 10);
      const data = await postJson('/api/move_degrees', { degrees, power });
      if (data.ok) {
        isRunning = false;
        lastDirection = 0;
        setStatus(`Movimiento terminado. Final: ${data.final_rotation_count}°`);
        updateValues(data);
      } else {
        setStatus(`Error: ${data.error}`);
      }
    }

    async function resetEncoder() {
      const data = await postJson('/api/reset_encoder');
      if (data.ok) {
        setStatus('Encoder reseteado');
      } else {
        setStatus(`Error: ${data.error}`);
      }
      await refreshState();
    }

    async function refreshState() {
      const res = await fetch('/api/state');
      const data = await res.json();
      if (data.ok) {
        updateValues(data);
      }
    }

    document.addEventListener('keydown', async (e) => {
      if (e.repeat) return;
      if (e.key === 'ArrowUp' || e.key.toLowerCase() === 'w') {
        e.preventDefault();
        await runMotor(1);
      } else if (e.key === 'ArrowDown' || e.key.toLowerCase() === 's') {
        e.preventDefault();
        await runMotor(-1);
      } else if (e.key === ' ') {
        e.preventDefault();
        await stopMotor();
      }
    });

    document.addEventListener('keyup', async (e) => {
      if (e.key === 'ArrowUp' || e.key.toLowerCase() === 'w' || e.key === 'ArrowDown' || e.key.toLowerCase() === 's') {
        e.preventDefault();
        await stopMotor();
      }
    });

    refreshState();
    setInterval(refreshState, 1000);
  </script>
</body>
</html>
"""


@app.route("/")
def index():
    return render_template_string(HTML)


@app.route("/api/state")
def api_state():
    return jsonify(leer_estado_motor())


@app.route("/api/run", methods=["POST"])
def api_run():
    try:
        payload = request.get_json(force=True)
        power = int(payload.get("power", 50))
        direction = int(payload.get("direction", 1))
        _, m = conectar_motor()
        real_power = abs(power) * (1 if direction >= 0 else -1)
        m.run(real_power)
        return jsonify({"ok": True, "power": real_power})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)})


@app.route("/api/stop", methods=["POST"])
def api_stop():
    try:
        _, m = conectar_motor()
        try:
            m.brake()
        except Exception:
            m.idle()
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)})


@app.route("/api/reset_encoder", methods=["POST"])
def api_reset_encoder():
    try:
        _, m = conectar_motor()
        m.reset_position(False)
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)})


@app.route("/api/move_degrees", methods=["POST"])
def api_move_degrees():
    try:
        payload = request.get_json(force=True)
        degrees = int(payload.get("degrees", 180))
        power = int(payload.get("power", 40))

        _, m = conectar_motor()

        start = m.get_tacho().rotation_count
        target = start + degrees
        direction = 1 if degrees >= 0 else -1
        real_power = abs(power) * direction

        m.run(real_power)

        while True:
            current = m.get_tacho().rotation_count
            if (direction > 0 and current >= target) or (direction < 0 and current <= target):
                break
            time.sleep(0.02)

        try:
            m.brake()
        except Exception:
            m.idle()

        t = m.get_tacho()
        return jsonify({
            "ok": True,
            "rotation_count": t.rotation_count,
            "block_tacho_count": t.block_tacho_count,
            "tacho_count": t.tacho_count,
            "final_rotation_count": t.rotation_count,
        })
    except Exception as e:
        try:
            _, m = conectar_motor()
            try:
                m.brake()
            except Exception:
                m.idle()
        except Exception:
            pass
        return jsonify({"ok": False, "error": str(e)})


if __name__ == "__main__":
    print("Abre en tu navegador: http://127.0.0.1:5000")
    app.run(host="127.0.0.1", port=5000, debug=False)
