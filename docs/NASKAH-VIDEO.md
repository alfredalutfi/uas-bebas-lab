# Naskah video demo (target 7 menit)

Persiapan sebelum merekam:

- `docker compose up -d --build --scale backend=2 --wait`, lalu `./scripts/seed.sh`
- Jenkins dan ngrok sudah aktif, webhook sudah pernah berhasil
- Siapkan satu perubahan kecil untuk bagian 5, misalnya teks subjudul di `frontend/index.html`

| Waktu | Yang ditampilkan | Yang dijelaskan |
| --- | --- | --- |
| 0:00-0:40 | Diagram di README, `docker compose ps` | Anggota dan peran. Hanya Nginx yang membuka port, backend ada dua replika |
| 0:40-2:10 | **1. CRUD dan workflow.** Kirim form kosong, buat pengajuan, ubah data, setujui satu, tolak satu, cetak surat, hapus satu | Validasi input, alur Pending ke Disetujui atau Ditolak, riwayat status sebagai entitas kedua |
| 2:10-3:00 | **2. Load balancing.** Tombol "Uji 10 request", lalu `./scripts/check_lb.sh 12` | `X-Handled-By` berganti antar-kontainer: Round Robin |
| 3:00-4:40 | **3. Stress test.** `docker compose up -d --scale backend=3 --wait`, `docker compose run --rm k6`, lalu tabel di README | Scale-out tanpa restart Nginx. Baca RPS, p(95), error rate, lalu bandingkan dengan 1 replika |
| 4:40-5:30 | **4. Data Immunity.** `./scripts/data_immunity.sh`, lalu muat ulang browser | Kontainer dihapus paksa, data tetap ada karena disimpan di named volume |
| 5:30-6:50 | **5. CI/CD.** `git commit` dan `git push`, Jenkins berjalan sendiri, empat stage hijau, muat ulang browser | "Started by GitHub push", perubahan teks sudah tayang |
| 6:50-7:10 | Halaman aplikasi | Kesimpulan |

k6 berjalan 30 detik. Pakai waktu itu untuk menjelaskan tahap ramp-up.
