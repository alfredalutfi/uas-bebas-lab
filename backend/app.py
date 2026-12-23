"""REST API Surat Bebas Laboratorium Mahasiswa.

Dua entitas yang berelasi:
  applications    pengajuan surat (1)
  status_history  riwayat perubahan status tiap pengajuan (N)

Alur status: Pending -> Disetujui | Ditolak (keduanya final).
"""
import os
import re
import socket
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone

from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException

CONTAINER_ID = socket.gethostname()
DB_PATH = os.getenv("DB_PATH", "lab_clearance.db")

PENDING, APPROVED, REJECTED = "Pending", "Disetujui", "Ditolak"
STATUSES = (PENDING, APPROVED, REJECTED)
ROMAN = ("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII")

SCHEMA = """
CREATE TABLE IF NOT EXISTS applications (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    nama          TEXT NOT NULL,
    nim           TEXT NOT NULL,
    judul_ta      TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'Pending'
                  CHECK (status IN ('Pending', 'Disetujui', 'Ditolak')),
    nomor_surat   TEXT UNIQUE,
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_applications_status ON applications(status);
-- Satu NIM hanya boleh punya satu pengajuan yang aktif (Pending/Disetujui).
CREATE UNIQUE INDEX IF NOT EXISTS idx_applications_active_nim
    ON applications(nim) WHERE status <> 'Ditolak';
CREATE TABLE IF NOT EXISTS status_history (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id  INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
    status_lama     TEXT,
    status_baru     TEXT NOT NULL,
    petugas         TEXT NOT NULL,
    catatan         TEXT NOT NULL DEFAULT '',
    created_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_history_application ON status_history(application_id);
"""


class ApiError(Exception):
    def __init__(self, code, message, fields=None):
        super().__init__(message)
        self.code, self.message, self.fields = code, message, fields


# ---------- database ----------

@contextmanager
def database(write=False):
    """Satu koneksi per request. BEGIN IMMEDIATE mengantrekan penulis antar-replika."""
    conn = sqlite3.connect(DB_PATH, timeout=10, isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA synchronous = NORMAL")
        conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield conn
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()


def init_db():
    """Aman dijalankan bersamaan oleh beberapa replika yang baru menyala."""
    for attempt in range(20):
        conn = sqlite3.connect(DB_PATH, timeout=10)
        try:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.executescript(SCHEMA)
            return
        except sqlite3.OperationalError:
            if attempt == 19:
                raise
            time.sleep(0.25)
        finally:
            conn.close()


# ---------- validasi ----------

def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def json_body():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise ApiError(400, "Body harus berupa objek JSON yang valid")
    return body


def text_field(body, key, label, errors, minimum=0, maximum=200):
    value = body.get(key, "")
    if not isinstance(value, str):
        errors[key] = f"{label} harus berupa teks"
        return ""
    value = " ".join(value.split())
    if not value and minimum:
        errors[key] = f"{label} wajib diisi"
    elif not minimum <= len(value) <= maximum:
        errors[key] = f"{label} harus {minimum}-{maximum} karakter"
    return value


def validate_application(body):
    errors = {}
    nama = text_field(body, "nama", "Nama", errors, 3, 100)
    nim = text_field(body, "nim", "NIM", errors, 1, 15)
    judul = text_field(body, "judul_ta", "Judul TA", errors, 10, 250)
    if "nim" not in errors and not re.fullmatch(r"[0-9]{8,15}", nim):
        errors["nim"] = "NIM harus 8-15 digit angka"
    if errors:
        raise ApiError(400, "Data pengajuan tidak valid", errors)
    return nama, nim, judul


def find_application(conn, app_id):
    row = conn.execute("SELECT * FROM applications WHERE id = ?", (app_id,)).fetchone()
    if row is None:
        raise ApiError(404, f"Pengajuan dengan id {app_id} tidak ditemukan")
    return row


def with_history(conn, app_id):
    result = dict(find_application(conn, app_id))
    result["riwayat"] = [dict(r) for r in conn.execute(
        "SELECT id, status_lama, status_baru, petugas, catatan, created_at "
        "FROM status_history WHERE application_id = ? ORDER BY id", (app_id,))]
    return result


def add_history(conn, app_id, old, new, petugas, catatan=""):
    conn.execute(
        "INSERT INTO status_history "
        "(application_id, status_lama, status_baru, petugas, catatan, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)", (app_id, old, new, petugas, catatan, now()))


def reply(code=200, **payload):
    return jsonify(served_by_container_id=CONTAINER_ID, **payload), code


# ---------- aplikasi ----------

app = Flask(__name__)
app.json.sort_keys = False
app.json.ensure_ascii = False
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024
init_db()


@app.after_request
def identify_container(response):
    # Nginx meneruskan nilai ini ke klien sebagai X-Handled-By.
    response.headers["X-Container-ID"] = CONTAINER_ID
    return response


@app.errorhandler(ApiError)
def handle_api_error(error):
    payload = {"error": error.message}
    if error.fields:
        payload["fields"] = error.fields
    return reply(error.code, **payload)


@app.errorhandler(HTTPException)
def handle_http_error(error):
    messages = {404: "Endpoint tidak ditemukan", 405: "Metode HTTP tidak didukung"}
    response, code = reply(error.code, error=messages.get(error.code, error.description))
    for key, value in error.get_headers():
        if key.lower() == "allow":
            response.headers[key] = value
    return response, code


@app.errorhandler(Exception)
def handle_unexpected(error):
    app.logger.exception("Galat tak terduga")
    return reply(500, error="Terjadi galat pada server")


@app.get("/health")
def health():
    with database() as conn:
        conn.execute("SELECT COUNT(*) FROM applications").fetchone()
    return reply(status="healthy", database="ok", versi="1.1.0")


@app.get("/applications")
def list_applications():
    status = request.args.get("status", "")
    keyword = request.args.get("q", "").strip()
    if status and status not in STATUSES:
        raise ApiError(400, "Filter status harus salah satu dari: " + ", ".join(STATUSES))
    try:
        limit = int(request.args.get("limit", "100"))
    except ValueError:
        limit = 0
    if not 1 <= limit <= 500:
        raise ApiError(400, "limit harus bilangan 1-500")

    where, params = [], []
    if status:
        where.append("status = ?")
        params.append(status)
    if keyword:
        # instr: karakter % dan _ dari pengguna diperlakukan sebagai teks biasa.
        where.append("instr(lower(nama || ' ' || nim || ' ' || judul_ta), lower(?)) > 0")
        params.append(keyword)
    clause = " WHERE " + " AND ".join(where) if where else ""
    with database() as conn:
        rows = conn.execute(
            f"SELECT * FROM applications{clause} ORDER BY id DESC LIMIT ?",
            (*params, limit)).fetchall()
        counts = {s: 0 for s in STATUSES}
        counts.update(conn.execute(
            "SELECT status, COUNT(*) FROM applications GROUP BY status").fetchall())
    return reply(data=[dict(r) for r in rows], ringkasan=counts)


@app.post("/applications")
def create_application():
    nama, nim, judul = validate_application(json_body())
    with database(write=True) as conn:
        stamp = now()
        try:
            app_id = conn.execute(
                "INSERT INTO applications (nama, nim, judul_ta, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?)", (nama, nim, judul, stamp, stamp)).lastrowid
        except sqlite3.IntegrityError:
            raise ApiError(409, f"NIM {nim} masih memiliki pengajuan aktif")
        add_history(conn, app_id, None, PENDING, nama, "Pengajuan dibuat")
        result = with_history(conn, app_id)
    response, code = reply(201, data=result)
    response.headers["Location"] = f"/applications/{app_id}"
    return response, code


@app.get("/applications/<int:app_id>")
def get_application(app_id):
    with database() as conn:
        return reply(data=with_history(conn, app_id))


@app.put("/applications/<int:app_id>")
def update_application(app_id):
    nama, nim, judul = validate_application(json_body())
    with database(write=True) as conn:
        if find_application(conn, app_id)["status"] != PENDING:
            raise ApiError(409, "Hanya pengajuan berstatus Pending yang dapat diubah")
        try:
            conn.execute(
                "UPDATE applications SET nama = ?, nim = ?, judul_ta = ?, updated_at = ? "
                "WHERE id = ?", (nama, nim, judul, now(), app_id))
        except sqlite3.IntegrityError:
            raise ApiError(409, f"NIM {nim} masih memiliki pengajuan aktif")
        return reply(data=with_history(conn, app_id))


@app.put("/applications/<int:app_id>/status")
def update_status(app_id):
    body, errors = json_body(), {}
    status = body.get("status")
    if status not in (APPROVED, REJECTED):
        errors["status"] = f"Status harus {APPROVED} atau {REJECTED}"
    petugas = text_field(body, "petugas", "Nama laboran", errors, 3, 100)
    catatan = text_field(body, "catatan", "Catatan", errors, 0, 300)
    if status == REJECTED and not catatan and "catatan" not in errors:
        errors["catatan"] = "Alasan penolakan wajib diisi"
    if errors:
        raise ApiError(400, "Data verifikasi tidak valid", errors)

    with database(write=True) as conn:
        current = find_application(conn, app_id)
        if current["status"] != PENDING:
            raise ApiError(409, f"Pengajuan sudah {current['status']} dan bersifat final")
        nomor = None
        if status == APPROVED:
            today = datetime.now(timezone.utc)
            nomor = f"{app_id:04d}/SBL/LAB/{ROMAN[today.month - 1]}/{today.year}"
        conn.execute(
            "UPDATE applications SET status = ?, nomor_surat = ?, updated_at = ? WHERE id = ?",
            (status, nomor, now(), app_id))
        add_history(conn, app_id, PENDING, status, petugas, catatan)
        return reply(data=with_history(conn, app_id))


@app.delete("/applications/<int:app_id>")
def delete_application(app_id):
    with database(write=True) as conn:
        find_application(conn, app_id)
        conn.execute("DELETE FROM applications WHERE id = ?", (app_id,))
    return reply(message=f"Pengajuan {app_id} dihapus")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
