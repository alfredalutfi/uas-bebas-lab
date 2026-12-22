# Surat Bebas Laboratorium Mahasiswa

Tugas Besar UAS Cloud Computing & Containerization, topik 1. Mahasiswa mengajukan surat bebas lab, lalu laboran menyetujui atau menolaknya. Aplikasi berjalan sebagai beberapa replika backend di belakang load balancer Nginx dan di-deploy otomatis oleh Jenkins.

## Anggota dan pembagian peran

| Nama | NIM | Peran | Berkas utama |
| --- | --- | --- | --- |
| Alfreda Luthfi Hermana | 101012300406 | Backend | `backend/` |
| Bagus Tegar Panutan | 101012330193 | Frontend | `frontend/index.html`, `style.css`, `app.js` |
| Aizza Kamelia Insani | 101012300341 | Infrastruktur: Docker, Nginx, k6, Jenkins CI/CD | `docker-compose.yml`, `Jenkinsfile`, `frontend/nginx.conf`, `frontend/Dockerfile`, `tests/`, `scripts/` |

## Arsitektur

```mermaid
flowchart TB
    user["Browser"] -->|"port host 8080"| lb
    subgraph net["Custom bridge network: app-net"]
        lb["loadbalancer (Nginx)<br/>UI statis + reverse proxy"]
        b1["backend replika 1<br/>Flask :5000"]
        b2["backend replika 2<br/>Flask :5000"]
        bn["backend replika N<br/>Flask :5000"]
        k6["k6 (hanya saat uji)"]
        lb -->|"Round Robin"| b1
        lb --> b2
        lb --> bn
        k6 -.-> lb
    end
    b1 --> vol[("Named volume<br/>lab-clearance-data<br/>SQLite")]
    b2 --> vol
    bn --> vol
```

- **Hanya Nginx yang membuka port host.** Backend memakai `expose`, sehingga bisa di-scale tanpa bentrok port.
- **Tidak ada IP yang ditulis manual.** Nginx mencari `backend` lewat Embedded DNS Docker (`127.0.0.11`). Opsi `resolve` memperbarui daftar replika saat `--scale` tanpa restart Nginx.
- **Setiap respons API membawa `X-Handled-By`** berisi ID kontainer yang melayani. ID yang sama ada di body sebagai `served_by_container_id`.
- **Jika satu replika mati,** request dialihkan ke replika lain. Request baca diulang otomatis; request tulis yang sudah terkirim tidak diulang agar data tidak ganda.
- **SQLite memakai mode WAL dan `BEGIN IMMEDIATE`,** sehingga penulisan dari beberapa replika mengantre. Semua replika harus berada di satu host yang sama.

## Data dan alur status

```mermaid
stateDiagram-v2
    [*] --> Pending: mahasiswa mengajukan
    Pending --> Disetujui: laboran menyetujui, nomor surat terbit
    Pending --> Ditolak: laboran menolak, alasan wajib
    Disetujui --> [*]
    Ditolak --> [*]
```

Dua entitas yang berelasi satu ke banyak: `applications` (pengajuan) dan `status_history` (riwayat status, petugas, catatan). Menghapus pengajuan ikut menghapus riwayatnya.

Aturan: satu NIM hanya boleh punya satu pengajuan aktif. Mahasiswa yang ditolak boleh mengajukan lagi. Data hanya bisa diubah selama masih Pending.

## Menjalankan

Kebutuhan: Docker dengan Compose v2.

```sh
docker compose up -d --build --scale backend=2 --wait
./scripts/seed.sh          # opsional: data contoh
```

Buka <http://localhost:8080>. Jika port 8080 terpakai, salin `.env.example` menjadi `.env` lalu ubah `HOST_PORT`.

```sh
docker compose up -d --scale backend=3   # ubah jumlah replika
docker compose stop                      # matikan, data tetap ada
```

Jangan memakai `docker compose down -v`: opsi `-v` menghapus volume beserta datanya.

## Endpoint API

| Metode | Path | Fungsi | Status |
| --- | --- | --- | --- |
| GET | `/health` | Cek layanan dan database | 200 |
| GET | `/applications` | Daftar; parameter `status`, `q`, `limit` | 200, 400 |
| POST | `/applications` | Buat pengajuan: `nama`, `nim`, `judul_ta` | 201, 400, 409 |
| GET | `/applications/{id}` | Detail beserta riwayat | 200, 404 |
| PUT | `/applications/{id}` | Ubah data selama Pending | 200, 400, 404, 409 |
| PUT | `/applications/{id}/status` | Verifikasi: `status`, `petugas`, `catatan` | 200, 400, 404, 409 |
| DELETE | `/applications/{id}` | Hapus pengajuan | 200, 404 |

Kode 409 berarti data valid tetapi bertentangan dengan keadaan sekarang, misalnya mengubah pengajuan yang sudah final.

```sh
curl -i -X POST localhost:8080/applications -H 'Content-Type: application/json' \
  -d '{"nama":"Budi Santoso","nim":"101012300777","judul_ta":"Sistem Monitoring Suhu Server"}'
curl -i -X PUT localhost:8080/applications/1/status -H 'Content-Type: application/json' \
  -d '{"status":"Disetujui","petugas":"Rina"}'
```

## Pengujian keandalan

| Uji | Perintah |
| --- | --- |
| Unit test | `docker build --target test --progress plain ./backend` |
| Distribusi beban | `./scripts/check_lb.sh 12` |
| Data Immunity | `./scripts/data_immunity.sh` |
| Stress test sekali | `docker compose run --rm k6` |
| Benchmark lengkap, sekitar 6 menit | `./scripts/benchmark.sh` |

`data_immunity.sh` menjalankan `docker rm -f` pada semua kontainer backend, membuatnya kembali, lalu membandingkan data sebelum dan sesudah.

## Hasil benchmark Grafana k6

Nilai adalah median dari tiga percobaan. Berkas mentah ada di `results/`.

| Replika | Percobaan | RPS | Rata-rata (ms) | Median (ms) | p(95) (ms) | Error (%) |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 3 | 452.97 | 165.87 | 187.62 | 425.16 | 0.00 |
| 2 | 3 | 1071.01 | 21.47 | 1.74 | 101.18 | 0.00 |
| 3 | 3 | 1276.61 | 4.91 | 0.94 | 15.45 | 0.00 |

Target: p(95) < 300 ms dan error < 1%. Satu replika **tidak memenuhi** target p(95); dua dan tiga replika memenuhinya.

**Kondisi uji:** Docker Desktop di MacBook (11 CPU, 8,7 GiB untuk Docker), puncak 150 Virtual Users, 30 detik per percobaan: ramp-up 10 detik, beban puncak 15 detik, ramp-down 5 detik. Sebanyak 90% iterasi membaca daftar, 10% membuat, memverifikasi, lalu menghapus data uji. Tiap replika dibatasi 0,5 CPU.

**Analisis**

- **Satu replika jenuh.** Throughput tertahan di sekitar 450 RPS dan request mengantre, sehingga p(95) naik ke 425 ms.
- **Dua replika menaikkan RPS sekitar 2,4 kali** dan menurunkan p(95) menjadi 101 ms, karena antrean terbagi ke dua kontainer.
- **Tiga replika hanya menambah RPS sekitar 19%.** Tiap Virtual User menunggu 0,1 detik antar-iterasi, sehingga jumlah request yang dikirim k6 mulai menjadi pembatas. Manfaatnya terlihat pada p(95) yang turun menjadi 15 ms.
- **Pembatasan 0,5 CPU berpengaruh pada hasil.** Batas ini membuat kapasitas tiap replika sama dan kejenuhan mudah diamati. Tanpa batas itu, satu replika akan mampu melayani lebih banyak dan selisihnya lebih kecil.

## CI/CD Jenkins

`Jenkinsfile` berisi empat stage: Checkout SCM, Syntax & Integrity Test, Build & Scale Deploy (2 replika), dan Health Check Verification. Stage terakhir juga memastikan minimal dua kontainer berbeda menjawab. Bila satu stage gagal, stage berikutnya dilewati.

Langkah pemasangan ada di [docs/PANDUAN-JENKINS.md](docs/PANDUAN-JENKINS.md).

## Batasan

- Belum ada login. Siapa pun yang membuka aplikasi bisa melakukan verifikasi, jadi aplikasi ini untuk demo lokal.
- Nginx dan volume masing-masing hanya satu, sehingga keduanya tetap menjadi titik kegagalan tunggal.
