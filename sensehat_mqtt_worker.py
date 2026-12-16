"""
Worker MQTT & Sense HAT untuk Proyek Akhir IoT & Machine Learning:
"Sistem Kendali Sense HAT Berbasis Deteksi Objek (Webcam Machine Learning), Flask, dan MQTT"

Mahasiswa : Tu Bagus Dwi Fikri
NIM       : 26561021012
Program   : Magister Terapan Teknik Komputer - Politeknik Caltex Riau
"""

import queue
import threading
import time
import uuid

import paho.mqtt.client as mqtt

# Konfigurasi MQTT (harus identik dengan app.py)
MQTT_BROKER = "test.mosquitto.org"  # ganti ke "160.187.144.142" jika tes di jaringan kampus PCR
MQTT_PORT = 1883
NAMA_PREFIX = "smart/tubagus"

# Topik balasan yang diabaikan agar tidak terjadi loop tak terbatas
TOPIK_ABAIKAN = {"suhu", "tekanan", "lembap", "gestur"}

# Preset pesan untuk topik pcr/tubagus/pilih
PRESET_TEKS = {
    "1": "Tu Bagus Dwi Fikri",
    "2": "NIM 26561021012",
    "3": "MTTK Politeknik Caltex Riau",
    "4": "Kendali Objek IoT",
    "5": "Sistem Siap Demo",
}

# Daftar warna untuk kendali piksel tunggal (pcr/tubagus/lampu/<0-63>)
WARNA_LED = {
    "merah": (255, 0, 0),
    "hijau": (0, 255, 0),
    "biru": (0, 0, 255),
    "putih": (255, 255, 255),
    "kuning": (255, 255, 0),
    "limau": (128, 255, 0),
    "oranye": (255, 140, 0),
    "ungu": (160, 32, 240),
    "mati": (0, 0, 0),
}

# Palet warna piksel 8x8
_K = [0, 0, 0]          # Kosong / mati
_Y = [255, 220, 0]      # Kuning
_B = [0, 120, 255]      # Biru
_R = [255, 30, 60]      # Merah
_G = [0, 220, 70]       # Hijau
_W = [255, 255, 255]    # Putih
_C = [0, 220, 255]      # Sian
_O = [255, 140, 0]      # Oranye


def _buat_pola(baris_list, peta_warna):
    """Mengubah 8 string baris (masing-masing 8 karakter) menjadi list 64 piksel RGB."""
    if len(baris_list) != 8 or any(len(baris) != 8 for baris in baris_list):
        raise ValueError("Pola matriks Sense HAT harus berukuran tepat 8x8.")
    return [list(peta_warna[karakter]) for baris in baris_list for karakter in baris]


_PETA_IKON = {
    ".": _K,
    "Y": _Y,
    "B": _B,
    "R": _R,
    "G": _G,
    "W": _W,
    "C": _C,
    "O": _O,
}

# Pola 8x8: Senyum
POLA_SENYUM = _buat_pola(
    [
        "..YYYY..",
        ".Y....Y.",
        "Y.Y..Y.Y",
        "Y......Y",
        "Y.Y..Y.Y",
        "Y..YY..Y",
        ".Y....Y.",
        "..YYYY..",
    ],
    _PETA_IKON,
)

# Pola 8x8: Sedih (untuk animasi senyum-sedih)
POLA_SEDIH = _buat_pola(
    [
        "..BBBB..",
        ".B....B.",
        "B.B..B.B",
        "B......B",
        "B..BB..B",
        "B.B..B.B",
        ".B....B.",
        "..BBBB..",
    ],
    _PETA_IKON,
)

# Pola 8x8: Logo Raspberry Pi
POLA_RASPI = _buat_pola(
    [
        ".GG..GG.",
        "..GGGG..",
        "..RRRR..",
        ".RRWRRR.",
        "RRWRRWRR",
        "RRRRWRRR",
        ".RRRRRR.",
        "..RRRR..",
    ],
    _PETA_IKON,
)

# Pola 8x8: Hati Besar dan Hati Kecil (untuk iloveu & detak hati)
POLA_HATI_BESAR = _buat_pola(
    [
        ".RR..RR.",
        "RRRRRRRR",
        "RRRRRRRR",
        "RRRRRRRR",
        ".RRRRRR.",
        "..RRRR..",
        "...RR...",
        "........",
    ],
    _PETA_IKON,
)

POLA_HATI_KECIL = _buat_pola(
    [
        "........",
        "..R..R..",
        ".RRRRRR.",
        ".RRRRRR.",
        "..RRRR..",
        "...RR...",
        "........",
        "........",
    ],
    _PETA_IKON,
)

# Pola 8x8: Panah Joystick (kiri, atas, kanan, bawah)
PANAH_KIRI = _buat_pola(
    [
        "...C....",
        "..CC....",
        ".CCC....",
        "CCCCCCCC",
        "CCCCCCCC",
        ".CCC....",
        "..CC....",
        "...C....",
    ],
    _PETA_IKON,
)

PANAH_KANAN = _buat_pola(
    [
        "....O...",
        "....OO..",
        "....OOO.",
        "OOOOOOOO",
        "OOOOOOOO",
        "....OOO.",
        "....OO..",
        "....O...",
    ],
    _PETA_IKON,
)

PANAH_ATAS = _buat_pola(
    [
        "...GG...",
        "..GGGG..",
        ".GGGGGG.",
        "GGGGGGGG",
        "...GG...",
        "...GG...",
        "...GG...",
        "...GG...",
    ],
    _PETA_IKON,
)

PANAH_BAWAH = _buat_pola(
    [
        "...YY...",
        "...YY...",
        "...YY...",
        "...YY...",
        "YYYYYYYY",
        ".YYYYYY.",
        "..YYYY..",
        "...YY...",
    ],
    _PETA_IKON,
)


def buat_mqtt_client(client_id_prefix="tubagus-sensehat"):
    """Membuat klien Paho-MQTT yang kompatibel untuk versi 1.x maupun 2.x."""
    client_id = f"{client_id_prefix}-{uuid.uuid4().hex[:6]}"
    if hasattr(mqtt, "CallbackAPIVersion"):
        return mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id)
    return mqtt.Client(client_id=client_id)


def inisialisasi_sensehat():
    """Memuat Sense HAT fisik dan otomatis fallback ke Sense HAT Emulator jika tidak tersedia."""
    try:
        from sense_hat import SenseHat

        sense_obj = SenseHat()
        mode_aktif = "HARDWARE (Sense HAT Fisik)"
    except Exception as err_hw:
        print(f"[INFO] Hardware Sense HAT tidak terdeteksi ({err_hw}). Beralih ke Emulator...")
        from sense_emu import SenseHat

        sense_obj = SenseHat()
        mode_aktif = "EMULATOR (Sense HAT Emulator / sense_emu)"

    print(f"[AKTIF] Mode Perangkat: {mode_aktif}")
    return sense_obj


def _warna_berdasarkan_kriteria(nilai, batas_bawah, batas_atas, warna_rendah, warna_sedang, warna_tinggi):
    """Menentukan warna LED berdasarkan rentang nilai sensor."""
    if nilai < batas_bawah:
        return warna_rendah
    if nilai <= batas_atas:
        return warna_sedang
    return warna_tinggi


def baca_dan_publish_sensor(sense_obj, mqtt_client, jenis, led_lock):
    """Membaca sensor Sense HAT, menampilkan nilai di LED matriks, dan mem-publish ke MQTT."""
    jenis_bersih = jenis.strip().lower()
    konfigurasi_sensor = {
        "suhu": {
            "baca": lambda: round(sense_obj.get_temperature(), 1),
            "batas": (20.0, 30.0),
            "warna": ([0, 120, 255], [0, 255, 0], [255, 0, 0]),
            "teks_led": lambda v: f"{v:.1f}C",
            "payload": lambda v: f"{v:.1f} °C",
            "topik": f"{NAMA_PREFIX}/suhu",
        },
        "tekanan": {
            "baca": lambda: round(sense_obj.get_pressure(), 1),
            "batas": (1000.0, 1020.0),
            "warna": ([255, 165, 0], [0, 255, 0], [255, 0, 0]),
            "teks_led": lambda v: f"{v:.1f}hPa",
            "payload": lambda v: f"{v:.1f} hPa",
            "topik": f"{NAMA_PREFIX}/tekanan",
        },
        "lembap": {
            "baca": lambda: round(sense_obj.get_humidity(), 1),
            "batas": (40.0, 70.0),
            "warna": ([255, 255, 0], [0, 255, 0], [0, 150, 255]),
            "teks_led": lambda v: f"{v:.1f}%",
            "payload": lambda v: f"{v:.1f} %",
            "topik": f"{NAMA_PREFIX}/lembap",
        },
    }

    spec = konfigurasi_sensor.get(jenis_bersih)
    if spec is None:
        print(f"[PERINGATAN] Jenis sensor tidak dikenal: '{jenis}'")
        return

    nilai = spec["baca"]()
    warna_teks = _warna_berdasarkan_kriteria(nilai, *spec["batas"], *spec["warna"])
    teks_led = spec["teks_led"](nilai)
    payload = spec["payload"](nilai)

    with led_lock:
        sense_obj.show_message(teks_led, scroll_speed=0.06, text_colour=warna_teks)

    mqtt_client.publish(spec["topik"], payload)
    print(f"[SENSOR -> MQTT] {spec['topik']} = {payload}")


def _jalankan_animasi(sense_obj, nomor, led_lock):
    """Menjalankan animasi LED matriks berdasarkan nomor 1, 2, atau 3."""
    if nomor == "1":
        # Animasi senyum-sedih
        for _ in range(3):
            with led_lock:
                sense_obj.set_pixels(POLA_SENYUM)
            time.sleep(0.45)
            with led_lock:
                sense_obj.set_pixels(POLA_SEDIH)
            time.sleep(0.45)
        with led_lock:
            sense_obj.set_pixels(POLA_SENYUM)
    elif nomor == "2":
        # Animasi detak hati
        for _ in range(4):
            with led_lock:
                sense_obj.set_pixels(POLA_HATI_KECIL)
            time.sleep(0.25)
            with led_lock:
                sense_obj.set_pixels(POLA_HATI_BESAR)
            time.sleep(0.35)
    elif nomor == "3":
        # Animasi lampu bergoyang menyapu kolom 0-7
        palet_sapu = [
            (255, 0, 80),
            (255, 120, 0),
            (255, 230, 0),
            (0, 255, 100),
            (0, 220, 255),
            (0, 100, 255),
            (150, 40, 255),
            (255, 0, 200),
        ]
        urutan_kolom = list(range(8)) + list(range(6, -1, -1))
        for _ in range(2):
            for kolom in urutan_kolom:
                r, g, b = palet_sapu[kolom]
                with led_lock:
                    sense_obj.clear()
                    for baris in range(8):
                        sense_obj.set_pixel(kolom, baris, r, g, b)
                time.sleep(0.08)
        with led_lock:
            sense_obj.clear()
    else:
        print(f"[PERINGATAN] Nomor animasi tidak dikenal: '{nomor}'")


def proses_perintah(sense_obj, mqtt_client, subtopik, pesan, led_lock):
    """Memproses satu perintah MQTT pada subtopik Sense HAT."""
    pesan_bersih = pesan.strip()
    pesan_kecil = pesan_bersih.lower()

    # (a) pcr/tubagus/pilih -> teks preset nomor 1-5
    if subtopik == "pilih":
        teks = PRESET_TEKS.get(pesan_bersih)
        if teks:
            print(f"[PILIH] Menampilkan preset #{pesan_bersih}: {teks}")
            with led_lock:
                sense_obj.show_message(teks, scroll_speed=0.06, text_colour=[0, 255, 255])
        else:
            print(f"[PERINGATAN] Preset tidak valid: '{pesan_bersih}' (gunakan 1-5)")
        return

    # (b) pcr/tubagus/pesan -> teks bebas
    if subtopik == "pesan":
        if pesan_bersih:
            print(f"[PESAN] Menampilkan teks: {pesan_bersih}")
            with led_lock:
                sense_obj.show_message(pesan_bersih, scroll_speed=0.06, text_colour=[255, 255, 255])
        return

    # (c) pcr/tubagus/lampu -> pola piksel 8x8 atau clear
    if subtopik == "lampu":
        if pesan_kecil == "senyum":
            with led_lock:
                sense_obj.set_pixels(POLA_SENYUM)
        elif pesan_kecil == "raspi":
            with led_lock:
                sense_obj.set_pixels(POLA_RASPI)
        elif pesan_kecil == "iloveu":
            with led_lock:
                sense_obj.set_pixels(POLA_HATI_BESAR)
            time.sleep(1.0)
            with led_lock:
                sense_obj.show_message("I Love U", scroll_speed=0.06, text_colour=[255, 80, 120])
            with led_lock:
                sense_obj.set_pixels(POLA_HATI_BESAR)
        elif pesan_kecil == "clear":
            with led_lock:
                sense_obj.clear()
        else:
            print(f"[PERINGATAN] Pola lampu tidak dikenal: '{pesan_bersih}'")
        return

    # (d) pcr/tubagus/lampu/<0-63> -> nyalakan 1 titik LED
    if subtopik.startswith("lampu/"):
        bagian_indeks = subtopik.split("/", 1)[1]
        try:
            idx = int(bagian_indeks)
        except ValueError:
            print(f"[PERINGATAN] Indeks piksel bukan angka: '{bagian_indeks}'")
            return

        if not (0 <= idx <= 63):
            print(f"[PERINGATAN] Indeks piksel di luar rentang 0-63: {idx}")
            return

        rgb = WARNA_LED.get(pesan_kecil)
        if rgb is None:
            print(f"[PERINGATAN] Warna LED tidak dikenal: '{pesan_bersih}'")
            return

        x = idx % 8
        y = idx // 8
        with led_lock:
            sense_obj.set_pixel(x, y, rgb[0], rgb[1], rgb[2])
        print(f"[PIKSEL] idx={idx} (x={x}, y={y}) -> {pesan_kecil} {rgb}")
        return

    # (e) pcr/tubagus/animasi -> 1, 2, atau 3
    if subtopik == "animasi":
        print(f"[ANIMASI] Menjalankan animasi #{pesan_bersih}")
        _jalankan_animasi(sense_obj, pesan_bersih, led_lock)
        return

    # (f) pcr/tubagus/sensor -> suhu, tekanan, atau lembap
    if subtopik == "sensor":
        baca_dan_publish_sensor(sense_obj, mqtt_client, pesan_kecil, led_lock)
        return

    print(f"[INFO] Subtopik tidak ditangani: '{subtopik}'")


def pekerja_perintah_mqtt(antrean, sense_obj, mqtt_client, led_lock, stop_event):
    """Thread pekerja untuk memproses perintah MQTT secara berurutan tanpa memblokir loop jaringan."""
    while not stop_event.is_set():
        try:
            subtopik, pesan = antrean.get(timeout=0.2)
        except queue.Empty:
            continue

        try:
            proses_perintah(sense_obj, mqtt_client, subtopik, pesan, led_lock)
        except Exception as err:
            print(f"[ERROR] Gagal memproses '{subtopik}': {err}")
        finally:
            antrean.task_done()


def loop_joystick(sense_obj, mqtt_client, led_lock, stop_event):
    """(g) Thread terpisah untuk membaca Joystick Sense HAT dan memicu pembacaan sensor."""
    peta_joystick = {
        "left": (PANAH_KIRI, "suhu"),
        "up": (PANAH_ATAS, "tekanan"),
        "right": (PANAH_KANAN, "lembap"),
    }

    while not stop_event.is_set():
        try:
            events = sense_obj.stick.get_events()
        except Exception as err:
            print(f"[ERROR] Pembacaan joystick bermasalah: {err}")
            time.sleep(0.5)
            continue

        for event in events:
            if event.action != "pressed":
                continue

            arah = event.direction
            if arah in peta_joystick:
                pola_panah, jenis_sensor = peta_joystick[arah]
                print(f"[JOYSTICK] Arah '{arah}' ditekan -> baca & publish '{jenis_sensor}'")
                with led_lock:
                    sense_obj.set_pixels(pola_panah)
                time.sleep(0.6)
                baca_dan_publish_sensor(sense_obj, mqtt_client, jenis_sensor, led_lock)
            elif arah == "middle":
                print("[JOYSTICK] Tombol 'middle' ditekan -> bersihkan LED")
                with led_lock:
                    sense_obj.clear()
            elif arah == "down":
                print("[JOYSTICK] Arah 'down' ditekan -> tampilkan panah bawah & bersihkan LED")
                with led_lock:
                    sense_obj.set_pixels(PANAH_BAWAH)
                time.sleep(0.6)
                with led_lock:
                    sense_obj.clear()

        time.sleep(0.1)


def main():
    """Menjalankan worker Sense HAT MQTT dan thread joystick."""
    print("=== Worker Sense HAT MQTT - Tu Bagus Dwi Fikri (26561021012) ===")
    sense_obj = inisialisasi_sensehat()
    led_lock = threading.Lock()
    antrean_perintah = queue.Queue()
    stop_event = threading.Event()

    mqtt_client = buat_mqtt_client("tubagus-sensehat")
    prefix_slash = f"{NAMA_PREFIX}/"

    def on_connect(client, userdata, flags, rc, *args):
        if rc == 0:
            topik_wildcard = f"{NAMA_PREFIX}/#"
            client.subscribe(topik_wildcard)
            print(f"[MQTT] Terhubung ke {MQTT_BROKER}:{MQTT_PORT}, subscribe ke '{topik_wildcard}'")
        else:
            print(f"[MQTT] Gagal terhubung (kode={rc})")

    def on_disconnect(client, userdata, *args):
        print("[MQTT] Koneksi terputus, mencoba menghubungkan ulang...")

    def on_message(client, userdata, msg):
        topik = msg.topic
        if not topik.startswith(prefix_slash):
            return

        subtopik = topik[len(prefix_slash):]
        # Abaikan topik balasan agar tidak terjadi loop
        if subtopik in TOPIK_ABAIKAN:
            return

        pesan = msg.payload.decode("utf-8", errors="replace")
        print(f"[MQTT RX] {topik} -> {pesan}")
        antrean_perintah.put((subtopik, pesan))

    mqtt_client.on_connect = on_connect
    mqtt_client.on_disconnect = on_disconnect
    mqtt_client.on_message = on_message

    thread_pekerja = threading.Thread(
        target=pekerja_perintah_mqtt,
        args=(antrean_perintah, sense_obj, mqtt_client, led_lock, stop_event),
        daemon=True,
    )
    thread_joystick = threading.Thread(
        target=loop_joystick,
        args=(sense_obj, mqtt_client, led_lock, stop_event),
        daemon=True,
    )
    thread_pekerja.start()
    thread_joystick.start()

    while not stop_event.is_set():
        try:
            print(f"[MQTT] Menghubungkan ke broker {MQTT_BROKER}:{MQTT_PORT}...")
            mqtt_client.connect(MQTT_BROKER, MQTT_PORT, 60)
            mqtt_client.loop_forever()
        except KeyboardInterrupt:
            print("\n[INFO] Menghentikan worker Sense HAT...")
            break
        except Exception as err:
            print(f"[PERINGATAN] Gagal koneksi ke {MQTT_BROKER}:{MQTT_PORT} ({err}). Coba lagi dalam 5 detik...")
            time.sleep(5)

    stop_event.set()
    try:
        mqtt_client.disconnect()
    except Exception:
        pass
    with led_lock:
        sense_obj.clear()


if __name__ == "__main__":
    main()

