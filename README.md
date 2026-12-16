# Sistem Kendali Sense HAT Berbasis Deteksi Objek (Webcam Machine Learning), Flask, dan MQTT

Proyek Akhir IoT & Machine Learning untuk mengendalikan **Raspberry Pi Sense HAT** (fisik maupun emulator `sense_emu`) secara real-time melalui **deteksi objek berbasis webcam** (Google Teachable Machine / TensorFlow.js), **Flask Web Dashboard**, dan **protokol MQTT**.

**Identitas Pengembang:**
- **Nama:** Tu Bagus Dwi Fikri
- **NIM:** 26561021012
- **Program Studi:** Magister Terapan Teknik Komputer - Politeknik Caltex Riau

---

## Arsitektur Sistem

1. **Browser (Webcam + TensorFlow.js & Teachable Machine Image)** membaca frame kamera secara lokal menggunakan model di `static/my_model/`, lalu menerapkan pengaman deteksi (`confidence >= 0.85`, kelas bukan `Wajah`, cooldown `4000 ms`) sebelum mengirim perintah ke `POST /api/publish`.
2. **Server Web Flask (`app.py`)** meneruskan perintah ke broker MQTT (`smart/tubagus/<subtopik>` dan `smart/tubagus/gestur`), sekaligus menjalankan klien MQTT di background untuk menerima data sensor dan menyimpan 15 log aktivitas terakhir (`GET /api/status`).
3. **Worker Sense HAT (`sensehat_mqtt_worker.py`)** berlangganan `smart/tubagus/#`, mengeksekusi perintah pada LED matriks 8x8, membaca sensor suhu/kelembapan/tekanan, serta memantau **Joystick Sense HAT** pada thread terpisah.

---

## Struktur Direktori

```text
.
├── .gitignore
├── README.md
├── requirements.txt
├── app.py
├── sensehat_mqtt_worker.py
├── templates/
│   └── index.html
└── static/
    └── my_model/
        └── .gitkeep        # Tempatkan model.json, metadata.json, dan weights.bin di sini
```

---

## Pemetaan 3 Kelas Objek (Teachable Machine)

| Kelas Objek | Subtopik MQTT | Pesan / Payload | Aksi di Sense HAT |
| :--- | :--- | :--- | :--- |
| `HP` | `smart/tubagus/pesan` | `HP` | Menampilkan teks berjalan `"HP"` di matriks LED 8x8 |
| `Botol` | `smart/tubagus/pesan` | `Botol` | Menampilkan teks berjalan `"Botol"` di matriks LED 8x8 |
| `Wajah` | *(tidak mengirim)* | - | Diam (tidak memicu perintah MQTT) |

---

## Daftar Lengkap Topik MQTT (`smart/tubagus/#`)

| Topik | Contoh Payload | Fungsi |
| :--- | :--- | :--- |
| `smart/tubagus/pilih` | `1` .. `5` | Menampilkan teks preset 1–5 (Nama, NIM, Prodi/Kampus, Judul, Status Demo) |
| `smart/tubagus/pesan` | `Halo PCR` | Menampilkan teks bebas di matriks LED |
| `smart/tubagus/lampu` | `senyum`, `raspi`, `iloveu`, `clear` | Menampilkan pola ikon 8x8 atau membersihkan LED |
| `smart/tubagus/lampu/<0-63>` | `merah`, `hijau`, `biru`, `putih`, `kuning`, `limau`, `oranye`, `ungu`, `mati` | Menyalakan 1 titik piksel (`x = idx % 8`, `y = idx // 8`) |
| `smart/tubagus/animasi` | `1`, `2`, `3` | `1`: Senyum-Sedih, `2`: Detak Hati, `3`: Lampu bergoyang kolom 0–7 |
| `smart/tubagus/sensor` | `suhu`, `tekanan`, `lembap` | Membaca sensor Sense HAT dan mem-publish hasil ke topik balasan |
| `smart/tubagus/suhu`, `tekanan`, `lembap`, `gestur` | *(otomatis)* | Topik balasan status ke dashboard Flask |

**Kendali Joystick Sense HAT (Thread Terpisah):**
- **Kiri:** Panah kiri &rarr; baca & publish `suhu`
- **Atas:** Panah atas &rarr; baca & publish `tekanan`
- **Kanan:** Panah kanan &rarr; baca & publish `lembap`
- **Tengah:** Bersihkan LED (`clear`)

---

## Cara Instalasi & Menjalankan

### 1. Siapkan Model Teachable Machine
Ekspor model Image dari Google Teachable Machine (format **TensorFlow.js**), lalu salin berkas `model.json`, `metadata.json`, dan `weights.bin` ke folder:
```text
static/my_model/
```

### 2. Konfigurasi Broker MQTT
Saat ini `app.py` dan `sensehat_mqtt_worker.py` menggunakan broker publik `test.mosquitto.org` dengan prefix `smart/tubagus`:
```python
MQTT_BROKER = "test.mosquitto.org"  # ganti ke "160.187.144.142" jika tes di jaringan kampus PCR
NAMA_PREFIX = "smart/tubagus"
```
Jika melakukan demo atau pengujian di jaringan kampus Politeknik Caltex Riau, ubah `MQTT_BROKER` pada kedua file tersebut menjadi `"160.187.144.142"`.

### 3. Pasang Dependensi Python
**Menggunakan Fish shell (misalnya CachyOS / Arch):**
```fish
python3 -m venv venv
source venv/bin/activate.fish
pip install -r requirements.txt
```

**Menggunakan Bash / Zsh (Ubuntu / Raspberry Pi OS):**
```bash
python3 -m venv --system-site-packages venv
source venv/bin/activate
pip install -r requirements.txt
```
*(Opsi `--system-site-packages` dianjurkan pada Raspberry Pi / Linux yang sudah memiliki `sense-hat` atau `sense-emu` terpasang di sistem).*

### 4. Jalankan Aplikasi (2 Terminal)
- **Terminal 1 (Worker Sense HAT):**
  ```bash
  python3 sensehat_mqtt_worker.py
  ```
  Worker otomatis mendeteksi perangkat keras `sense_hat`, dan bila tidak tersedia akan beralih ke emulator `sense_emu`.
- **Terminal 2 (Server Web Flask):**
  ```bash
  python3 app.py
  ```
- Buka browser dan akses: **`http://localhost:5000`**

