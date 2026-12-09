import json
import threading
import time
from flask import Flask, jsonify, render_template_string
import paho.mqtt.client as mqtt

app = Flask(__name__)
lock = threading.Lock()
state = {
    'connected': False,
    'broker': '192.168.232.253:1883',
    'sensors': {
        'thermo': {'data': {}, 'updated': None},
        'distance': {'data': {}, 'updated': None},
        'knob': {'data': {}, 'updated': None},
        'movement': {'data': {}, 'updated': None},
        'buttons': {'data': {}, 'updated': None}
    }
}

def process_message(topic, payload_bytes):
    sensor_name = topic.rsplit('/', 1)[-1]
    if not topic.startswith('arduino/') or sensor_name not in state['sensors']:
        return
    try:
        payload = json.loads(payload_bytes.decode('utf-8'))
        if not isinstance(payload, dict):
            return
        with lock:
            state['sensors'][sensor_name]['data'] = payload
            state['sensors'][sensor_name]['updated'] = time.time()
    except (json.JSONDecodeError, UnicodeDecodeError):
        pass

def on_connect(client, userdata, flags, reason_code, properties):
    with lock:
        state['connected'] = (reason_code == 0)
    client.subscribe('arduino/thermo')
    client.subscribe('arduino/distance')
    client.subscribe('arduino/knob')
    client.subscribe('arduino/movement')
    client.subscribe('arduino/buttons')

def on_disconnect(client, userdata, disconnect_flags, reason_code, properties):
    with lock:
        state['connected'] = False

def on_message(client, userdata, msg):
    process_message(msg.topic, msg.payload)

def start_mqtt():
    mqttc = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    mqttc.on_connect = on_connect
    mqttc.on_disconnect = on_disconnect
    mqttc.on_message = on_message
    mqttc.reconnect_delay_set(1, 30)
    mqttc.connect_async('192.168.232.253', 1883, 60)
    mqttc.loop_start()

@app.route('/')
def index():
    return render_template_string('''
        <!DOCTYPE html>
        <html>
        <head>
            <title>Home</title>
            <script>
                setInterval(function() {
                    fetch('/api/sensors')
                        .then(response => response.json())
                        .then(data => {
                            document.getElementById('thermo').innerHTML = JSON.stringify(data.sensors.thermo.data, null, 2);
                            document.getElementById('distance').innerHTML = JSON.stringify(data.sensors.distance.data, null, 2);
                            document.getElementById('knob').innerHTML = JSON.stringify(data.sensors.knob.data, null, 2);
                            document.getElementById('movement').innerHTML = JSON.stringify(data.sensors.movement.data, null, 2);
                            document.getElementById('buttons').innerHTML = JSON.stringify(data.sensors.buttons.data, null, 2);
                        });
                }, 1000);
            </script>
        </head>
        <body>
            <h1>Home</h1>
            <h2>MQTT Status</h2>
            <p>Connected: {{ state.connected }}</p>
            <h2>Thermo</h2>
            <pre id="thermo"></pre>
            <h2>Distance</h2>
            <pre id="distance"></pre>
            <h2>Knob</h2>
            <pre id="knob"></pre>
            <h2>Movement</h2>
            <pre id="movement"></pre>
            <h2>Buttons</h2>
            <pre id="buttons"></pre>
        </body>
        </html>
    ''', state=state)

@app.route('/api/sensors')
def api_sensors():
    with lock:
        return jsonify(state)

if __name__ == '__main__':
    start_mqtt()
    app.run(host='0.0.0.0', port=5000)
