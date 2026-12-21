# Discord Bot

Bot Discord berbasis `discord.py` dengan slash command untuk memeriksa status
bot dan memilih anggota secara acak. Proyek ini menggunakan struktur modular
berbasis cog agar fitur baru dapat ditambahkan secara terpisah.

## Fitur

- `/ping` untuk memeriksa latency bot.
- `/ferra` untuk bertanya kepada asisten AI.
- `!ferra` untuk bertanya melalui prefix command di server atau DM.
- Semua slash command dapat digunakan di server, DM, group DM, dan server
  melalui instalasi pengguna, termasuk saat bot tidak dipasang ke server.
- `/ferra`, `!ferra`, mention, dan reply dapat menerima attachment untuk dianalisis.
- `/choose-random-person` dengan wizard interaktif.
- `/pat` untuk mengirim GIF pat-pat dengan avatar pengguna yang dipilih.
- `/boop` untuk mengirim GIF boop dengan avatar pengguna yang dipilih.
- `/glanze` untuk menambahkan sepasang mata animasi ke avatar pengguna.
- Pemilihan satu atau beberapa anggota secara acak.
- Mode kandidat yang mendukung instalasi aplikasi untuk pengguna.
- Hasil privat dengan tombol untuk mengundi ulang atau mengakhiri sesi.

## Persiapan

1. Buat aplikasi dan bot melalui [Discord Developer Portal](https://discord.com/developers/applications).
2. Salin `.env.example` menjadi `.env`.
3. Isi `DISCORD_TOKEN` dengan token bot. Jangan membagikan token atau menyimpannya di repository.
4. Undang bot menggunakan scope `bot` dan `applications.commands`.
5. Untuk pemilihan otomatis, aktifkan **Server Members Intent** pada halaman
   Bot di Discord Developer Portal.

## Menjalankan

Di PowerShell:

```powershell
python -m venv .venv
\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python main.py
```

Setelah bot online, gunakan `/ping` pada server tempat bot telah diundang.
Untuk mengirim GIF pat-pat, gunakan `/pat` lalu pilih pengguna lain. File sumber
`pat.gif` harus tersedia di folder `media`.
Untuk mengirim GIF boop, gunakan `/boop` lalu pilih pengguna lain. GIF hasilnya
dibuat dari avatar target dan `media/boop_finger.gif`.
Untuk mengirim GIF glanze, gunakan `/glanze` lalu pilih pengguna lain. GIF hasilnya
dibuat dari avatar target yang dipotong bulat dan dua salinan animasi
`media/glance.gif`. Posisi dan ukuran mata dideteksi secara lokal dengan OpenCV
bila memungkinkan; avatar yang tidak terdeteksi memakai posisi default.
Command ini mendukung DM, group DM, dan server melalui instalasi pengguna.
Aktifkan **User Install** dengan scope `applications.commands` di Discord
Developer Portal agar dapat dipakai tanpa memasang bot ke server.
Mode `Dari kandidat` pada `/choose-random-person` dapat digunakan tanpa bot
terpasang; mode otomatis tetap membutuhkan bot terpasang dan akses member server.
Command prefix seperti `!ferra` dan `!convert` tetap memerlukan bot terpasang.

Untuk memakai Ferra melalui DM, gunakan `/ferra` atau buka DM dengan bot untuk
memakai `!ferra` dan mention. Bot harus sudah dapat menerima pesan langsung
dari akunmu, dan **Message Content Intent** perlu aktif untuk format prefix
atau mention.

## Attachment

Ferra menerima satu attachment pada `/ferra`, serta attachment pada pesan
`!ferra`, mention, atau pesan yang direply. Batas setiap file adalah 10 MB.

Format yang dibaca langsung:

- TXT, Markdown, JSON, CSV, dan log.
- PDF, DOCX, XLSX/XLSM.
- Gambar untuk metadata format dan resolusi.
- Video/audio untuk metadata dasar; transkripsi dan pemahaman visual penuh
   belum dijalankan oleh model teks utama.

File rusak, terlalu besar, atau format yang belum didukung akan menghasilkan
peringatan di konteks AI, bukan membuat bot berhenti.

## Role tool

AI memiliki tool terbatas untuk membaca role dan menambah atau menghapus satu
role dari satu member. Tool ini hanya berjalan di guild, memerlukan permission
`Manage Roles`, dan tetap tunduk pada hierarchy role Discord. Role `@everyone`,
managed role, role di atas atau setara dengan role bot, dan target sensitif
ditolak otomatis. Isi `BOT_OWNER_IDS` dengan Discord user ID owner bot jika
owner perlu melewati pemeriksaan hierarchy pemanggil; permission dan hierarchy
bot tetap wajib.

Tool `list_members` dan `find_member` dapat mencari member berdasarkan username,
display name, mention, atau ID. Hasilnya berisi ID dan format mention Discord
sehingga Ferra dapat menyebut member atau meneruskan target ke role tool.
Hasil daftar dibatasi agar tidak membocorkan seluruh data server ke prompt.

## Memilih orang secara acak

Jalankan `/choose-random-person`, tentukan jumlah orang, lalu ikuti wizard
interaktif berikut:

1. Tentukan jumlah orang yang ingin dipilih.
2. Pilih **Dari kandidat** untuk memilih hingga 10 orang melalui User Select.
3. Tekan **Konfirmasi** untuk menampilkan hasil.
4. Gunakan **Pilih lagi** untuk mengundi ulang pool yang sama, atau pilih **Selesai**.

Mode **Dari kandidat** dapat digunakan ketika aplikasi di-install untuk pengguna
dan hasilnya hanya terlihat oleh pemanggil command.

Mode **Otomatis** membutuhkan bot yang terpasang di server dan Server Members
Intent. Untuk voice channel, bot memilih anggota yang sedang berada di channel.
Untuk text channel, bot memilih anggota server yang memiliki izin melihat
channel tersebut. Instalasi aplikasi untuk pengguna tidak dapat mengambil daftar
anggota server secara otomatis; gunakan mode kandidat dalam kondisi tersebut.

Slash command global dapat memerlukan waktu beberapa menit untuk muncul setelah
sinkronisasi pertama.

## Konversi tautan

Gunakan `!convert <link>` atau `/convert <link>` untuk mengambil video publik
dari situs yang didukung yt-dlp. Post Instagram (`/p/`), termasuk carousel,
serta Reel (`/reel/`) dapat dikirim sebagai lampiran gambar/video; gallery-dl
menjadi fallback bila ekstraksi video gagal. TikTok sering mengubah cara videonya
disajikan; jika ekstraksi gagal, perbarui dependensi dan restart bot:

```powershell
python -m pip install -r requirements.txt
```

Instagram dapat meminta login atau membatasi permintaan. Untuk konten yang akun
bot berhak akses, ekspor cookies akun tersebut ke format Netscape. Secara lokal,
`FERRA_YTDLP_COOKIES` bisa menunjuk ke path `cookies.txt`; di Railway, tempel
seluruh isi file itu sebagai nilai variable `FERRA_YTDLP_COOKIES`. Bot akan
menulisnya ke file sementara saat memproses link dan menghapusnya bersama file
media. File cookies bersifat rahasia seperti kata sandi; jangan kirim ke Discord
atau commit ke repository. Konten privat tetap tidak dapat diambil jika akun
cookies tidak memiliki akses. Batas ukuran media default adalah 9 MiB per file
dan dapat diubah lewat `FERRA_CONVERT_MAX_UPLOAD_MB`, sesuai batas upload Discord
pada server tempat bot berjalan.

## Pesan proactive saat server sepi

Ferra memeriksa channel text yang dapat dibaca setiap jam. Jika tidak ada aktivitas manusia selama 4 jam, Ferra memilih satu channel secara acak dan mengirim maksimal satu pesan pada transisi idle tersebut. Pesan bot sendiri tidak dihitung sebagai aktivitas manusia.

Pemilihan channel mengikuti nama dan topic channel:

- Channel umum mendapat komentar singkat yang dibuat generatif dan tidak selalu sama.
- Channel media dapat mendapat komentar yang relevan dengan konten atau meme.
- Channel yang namanya/topic-nya mengandung sinyal art atau gambar mendapat embed gambar dari generator image.
- Channel rules, mod-log, audit-log, staff, admin, private, announcement, read-only, atau yang menyebut bot dilarang dilewati.

Bot harus memiliki **View Channel**, **Read Message History**, dan **Send Messages**. Jika history tidak dapat dibaca, channel tidak dipakai untuk pengiriman proactive. Fitur ini tidak menyimpan isi chat secara permanen; history Discord hanya dibaca saat pemeriksaan scheduler.
