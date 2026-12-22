# Panduan Jenkins, PAT, dan Webhook

## 1. Jalankan Jenkins

Jenkins butuh Docker CLI, Compose, Python 3, dan akses ke Docker socket. Image `jenkins-lab:lts` dari praktikum sebelumnya sudah memenuhi syarat ini. Kontainer `jenkins` memakai port 9090:

```sh
docker start jenkins      # http://localhost:9090
```

Jangan nyalakan `jenkins-server`: kontainer itu memakai port 8080, sama dengan aplikasi ini.

## 2. Buat Personal Access Token

1. GitHub > Settings > Developer settings > Personal access tokens > Fine-grained tokens.
2. Pilih hanya repositori kelompok, dengan izin **Contents: Read-only**.
3. Di Jenkins: Manage Jenkins > Credentials > Add Credentials, jenis **Username with password**. Username adalah akun GitHub, password adalah PAT, ID `github-pat`.

Jangan menulis token di kode, README, atau memperlihatkannya di video.

## 3. Buat job

1. New Item > `bebas-lab` > Pipeline.
2. Centang **GitHub hook trigger for GITScm polling**.
3. Definition: **Pipeline script from SCM**, SCM **Git**, isi URL repositori, pilih kredensial `github-pat`.
4. Branch `*/main`, Script Path `Jenkinsfile`.
5. Klik **Build Now** satu kali. Webhook baru dikenali setelah build pertama.

## 4. Pasang webhook

GitHub tidak bisa menjangkau `localhost`, jadi buka terowongan:

```sh
ngrok http 9090
```

Terowongan ini membuat halaman login Jenkins bisa dibuka dari internet. Pakai kata sandi yang kuat dan matikan ngrok setelah demo.

Di repositori GitHub: Settings > Webhooks > Add webhook.

- Payload URL: `https://<alamat-ngrok>/github-webhook/` (garis miring di akhir wajib ada)
- Content type: `application/json`
- Event: **Just the push event**

Tab Recent Deliveries harus menunjukkan respons 200. Kalau alamat ngrok berubah, perbarui Payload URL.

## 5. Uji

```sh
git commit --allow-empty -m "test: pemicu webhook"
git push origin main
```

Build baru muncul tanpa menekan Build Now, dengan keterangan "Started by GitHub push".

## Jika bermasalah

| Gejala | Penyebab umum |
| --- | --- |
| `permission denied ... docker.sock` | Kontainer Jenkins tidak berjalan sebagai root atau socket belum di-mount |
| `port is already allocated` | Port 8080 dipakai kontainer lain, periksa dengan `docker ps` |
| Webhook 200 tetapi tidak ada build | Build pertama belum dijalankan, atau URL repositori di job berbeda |
| `docker pull` diam tanpa output | Image belum ada di lokal dan credential helper Docker Desktop macet. Mulai ulang Docker Desktop |
