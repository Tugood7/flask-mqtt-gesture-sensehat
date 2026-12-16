"""
Server Web Flask & Klien MQTT untuk Proyek Akhir IoT & Machine Learning:
"Sistem Kendali Sense HAT Berbasis Deteksi Objek (Webcam Machine Learning), Flask, dan MQTT"

Mahasiswa : Tu Bagus Dwi Fikri
NIM       : 26561021012
Program   : Magister Terapan Teknik Komputer - Politeknik Caltex Riau
"""

from collections import deque
from datetime import datetime
import threading
import uuid

from flask import Flask, jsonify, render_template, request
import paho.mqtt.client as mqtt

# Konfigurasi MQTT (harus identik dengan sensehat_mqtt_worker.py)
MQTT_BROKER = "test.mosquitto.org"  # ganti ke "test.mosquitto.org" jika tes di luar jaringan kampus
MQTT_PORT = 1883
NAMA_PREFIX = "smart/tubagus"

TOPIK_SUBSCRIBE = [
    f"{NAMA_PREFIX}/suhu",
    f"{NAMA_PREFIX}/tekanan",
    f"{NAMA_PREFIX}/lembap",
    f"{NAMA_PREFIX}/gestur",
]

app = Flask(__name__)
app.config["TEMPLATES_AUTO_RELOAD"] = True

# Penyimpanan status terbaru dan 15 log terakhir di memori (thread-safe)
state_lock = threading.Lock()
log_mqtt = deque(maxlen=15)
status_sistem = {
    "mqtt_connected": False,
    "suhu": "-- °C",
    "kelembapan": "-- %",
    "tekanan": "-- hPa",
    "gestur_terakhir": "Belum ada",
    "waktu_update": "-",
}


def buat_mqtt_client(client_id_prefix="tubagus-flask"):
    """Membuat klien Paho-MQTT yang kompatibel untuk versi 1.x maupun 2.x."""
    client_id = f"{client_id_prefix}-{uuid.uuid4().hex[:6]}"
    if hasattr(mqtt, "CallbackAPIVersion"):
        return mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id)
    return mqtt.Client(client_id=client_id)


def _waktu_sekarang():
    """Mengembalikan stempel waktu lokal HH:MM:SS."""
    return datetime.now().strftime("%H:%M:%S")


def _tambah_log(arah, topik, payload):
    """Menambahkan baris log terformat ke antrean 15 log terbaru (harus dipanggil dengan state_lock)."""
    entri = f"[{_waktu_sekarang()}] [{arah}] {topik} -> {payload}"
    log_mqtt.append(entri)


def _format_nilai_sensor(nilai_str, satuan):
    """Memastikan nilai sensor memiliki satuan yang rapi tanpa duplikasi."""
    teks = nilai_str.strip()
    if not teks:
        return f"-- {satuan}"
    if satuan.lower() in teks.lower():
        return teks
    return f"{teks} {satuan}"


mqtt_client = buat_mqtt_client("tubagus-flask")
_mqtt_started = False
_mqtt_start_lock = threading.Lock()


def _on_connect(client, userdata, flags, rc, *args):
    """Callback saat klien Flask terhubung ke broker MQTT."""
    if rc == 0:
        for topik in TOPIK_SUBSCRIBE:
            client.subscribe(topik)
        with state_lock:
            status_sistem["mqtt_connected"] = True
            _tambah_log("SYS", f"{NAMA_PREFIX}/#", f"Terhubung ke {MQTT_BROKER}:{MQTT_PORT}")
    else:
        with state_lock:
            status_sistem["mqtt_connected"] = False
            _tambah_log("ERR", MQTT_BROKER, f"Gagal koneksi (kode={rc})")


def _on_disconnect(client, userdata, *args):
    """Callback saat koneksi MQTT terputus."""
    with state_lock:
        status_sistem["mqtt_connected"] = False
        _tambah_log("SYS", MQTT_BROKER, "Koneksi MQTT terputus, mencoba hubung ulang...")


def _on_message(client, userdata, msg):
    """Callback saat menerima pesan balasan sensor atau gestur dari MQTT."""
    topik = msg.topic
    payload = msg.payload.decode("utf-8", errors="replace").strip()

    with state_lock:
        if topik == f"{NAMA_PREFIX}/suhu":
            status_sistem["suhu"] = _format_nilai_sensor(payload, "°C")
        elif topik == f"{NAMA_PREFIX}/lembap":
            status_sistem["kelembapan"] = _format_nilai_sensor(payload, "%")
        elif topik == f"{NAMA_PREFIX}/tekanan":
            status_sistem["tekanan"] = _format_nilai_sensor(payload, "hPa")
        elif topik == f"{NAMA_PREFIX}/gestur":
            status_sistem["gestur_terakhir"] = payload or "Belum ada"

        status_sistem["waktu_update"] = _waktu_sekarang()
        _tambah_log("RX", topik, payload)


mqtt_client.on_connect = _on_connect
mqtt_client.on_disconnect = _on_disconnect
mqtt_client.on_message = _on_message


def mulai_mqtt_background():
    """Menjalankan klien Paho-MQTT di background thread secara aman (idempoten)."""
    global _mqtt_started
    with _mqtt_start_lock:
        if _mqtt_started:
            return
        _mqtt_started = True

    mqtt_client.reconnect_delay_set(min_delay=1, max_delay=10)
    try:
        mqtt_client.connect_async(MQTT_BROKER, MQTT_PORT, 60)
    except Exception as err:
        with state_lock:
            _tambah_log("ERR", MQTT_BROKER, f"Gagal memulai koneksi async: {err}")
    mqtt_client.loop_start()


@app.before_request
def _pastikan_mqtt_berjalan():
    """Memastikan loop MQTT background aktif saat aplikasi dijalankan lewat WSGI atau Flask CLI."""
    if not _mqtt_started:
        mulai_mqtt_background()


@app.route("/", methods=["GET"])
def index():
    """Merender halaman dashboard utama."""
    return render_template(
        "index.html",
        broker=MQTT_BROKER,
        port=MQTT_PORT,
        prefix=NAMA_PREFIX,
    )


@app.route("/api/publish", methods=["POST"])
def api_publish():
    """Menerima perintah dari frontend (gestur/manual) dan mem-publish ke broker MQTT."""
    data = request.get_json(silent=True) or {}
    subtopik = str(data.get("subtopik", "")).strip().strip("/")
    pesan_raw = data.get("pesan", "")
    pesan = "" if pesan_raw is None else str(pesan_raw)
    gestur_raw = data.get("gestur_info", "")
    gestur_info = "" if gestur_raw is None else str(gestur_raw).strip()

    if not subtopik:
        return jsonify({"ok": False, "error": "Subtopik MQTT tidak boleh kosong."}), 400

    topik_tujuan = f"{NAMA_PREFIX}/{subtopik}"
    mqtt_client.publish(topik_tujuan, pesan)

    with state_lock:
        _tambah_log("TX", topik_tujuan, pesan)
        if gestur_info:
            status_sistem["gestur_terakhir"] = gestur_info
            status_sistem["waktu_update"] = _waktu_sekarang()
        terhubung = status_sistem["mqtt_connected"]

    if gestur_info:
        topik_gestur = f"{NAMA_PREFIX}/gestur"
        mqtt_client.publish(topik_gestur, gestur_info)
        with state_lock:
            _tambah_log("TX", topik_gestur, gestur_info)

    return jsonify(
        {
            "ok": True,
            "topik": topik_tujuan,
            "pesan": pesan,
            "gestur_info": gestur_info,
            "mqtt_connected": terhubung,
        }
    )


@app.route("/api/status", methods=["GET"])
def api_status():
    """Mengembalikan data sensor terbaru, gestur terakhir, dan daftar log MQTT."""
    with state_lock:
        respons = {
            "suhu": status_sistem["suhu"],
            "kelembapan": status_sistem["kelembapan"],
            "tekanan": status_sistem["tekanan"],
            "gestur_terakhir": status_sistem["gestur_terakhir"],
            "waktu_update": status_sistem["waktu_update"],
            "mqtt_connected": status_sistem["mqtt_connected"],
            "broker": MQTT_BROKER,
            "port": MQTT_PORT,
            "prefix": NAMA_PREFIX,
            "logs": list(log_mqtt),
        }
    return jsonify(respons)


if __name__ == "__main__":
    mulai_mqtt_background()
    app.run(host="0.0.0.0", port=5000, debug=False)

