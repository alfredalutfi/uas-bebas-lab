import os
import sys
import tempfile
import unittest

_tmp = tempfile.TemporaryDirectory()
os.environ["DB_PATH"] = os.path.join(_tmp.name, "test.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as backend  # noqa: E402

VALID = {"nama": "Budi Santoso", "nim": "101012300001",
         "judul_ta": "Sistem Monitoring Suhu Berbasis IoT"}


class ApiTest(unittest.TestCase):
    def setUp(self):
        with backend.database(write=True) as conn:
            conn.execute("DELETE FROM applications")
        self.client = backend.app.test_client()

    def create(self, **changes):
        response = self.client.post("/applications", json={**VALID, **changes})
        self.assertEqual(response.status_code, 201, response.get_json())
        return response.get_json()["data"]["id"]

    def verify(self, app_id, status="Disetujui", **extra):
        return self.client.put(f"/applications/{app_id}/status",
                               json={"status": status, "petugas": "Laboran A", **extra})

    def test_health_reports_container(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["served_by_container_id"], backend.CONTAINER_ID)
        self.assertEqual(response.headers["X-Container-ID"], backend.CONTAINER_ID)

    def test_create_starts_pending_with_history(self):
        data = self.client.get(f"/applications/{self.create()}").get_json()["data"]
        self.assertEqual(data["status"], "Pending")
        self.assertIsNone(data["nomor_surat"])
        self.assertEqual([h["status_baru"] for h in data["riwayat"]], ["Pending"])

    def test_create_rejects_bad_input(self):
        cases = [{"nama": ""}, {"nim": "12ab"}, {"nim": "123"}, {"judul_ta": "x"},
                 {"nama": 5}, {"nim": "١٢٣٤٥٦٧٨"}]
        for change in cases:
            with self.subTest(change):
                response = self.client.post("/applications", json={**VALID, **change})
                self.assertEqual(response.status_code, 400)
                self.assertIn(next(iter(change)), response.get_json()["fields"])
        for raw in ("bukan json", "[1]", ""):
            self.assertEqual(self.client.post("/applications", data=raw,
                             content_type="application/json").status_code, 400)

    def test_duplicate_active_nim_conflicts_until_rejected(self):
        first = self.create()
        self.assertEqual(self.client.post("/applications", json=VALID).status_code, 409)
        self.assertEqual(self.verify(first, "Ditolak", catatan="Alat belum kembali").status_code, 200)
        self.create()

    def test_approval_issues_number_and_is_final(self):
        app_id = self.create()
        response = self.verify(app_id)
        self.assertEqual(response.status_code, 200)
        data = response.get_json()["data"]
        self.assertEqual(data["status"], "Disetujui")
        self.assertTrue(data["nomor_surat"].startswith(f"{app_id:04d}/SBL/LAB/"))
        self.assertEqual(len(data["riwayat"]), 2)
        self.assertEqual(self.verify(app_id, "Ditolak", catatan="x").status_code, 409)
        self.assertEqual(self.client.put(f"/applications/{app_id}", json=VALID).status_code, 409)

    def test_status_validation(self):
        app_id = self.create()
        self.assertEqual(self.verify(app_id, "Pending").status_code, 400)
        self.assertEqual(self.verify(app_id, ["Disetujui"]).status_code, 400)
        self.assertEqual(self.verify(app_id, "Ditolak").status_code, 400)
        self.assertEqual(self.verify(app_id, petugas="").status_code, 400)

    def test_edit_pending(self):
        app_id = self.create()
        response = self.client.put(f"/applications/{app_id}", json={**VALID, "nama": "Budi S."})
        self.assertEqual(response.get_json()["data"]["nama"], "Budi S.")

    def test_filter_and_summary(self):
        self.verify(self.create())
        self.create(nama="Siti 100%", nim="101012300002")
        body = self.client.get("/applications?status=Pending").get_json()
        self.assertEqual([r["nama"] for r in body["data"]], ["Siti 100%"])
        self.assertEqual(body["ringkasan"], {"Pending": 1, "Disetujui": 1, "Ditolak": 0})
        self.assertEqual(len(self.client.get("/applications?q=%25").get_json()["data"]), 1)
        self.assertEqual(self.client.get("/applications?status=abc").status_code, 400)
        self.assertEqual(self.client.get("/applications?limit=0").status_code, 400)

    def test_delete_cascades(self):
        app_id = self.create()
        self.assertEqual(self.client.delete(f"/applications/{app_id}").status_code, 200)
        self.assertEqual(self.client.delete(f"/applications/{app_id}").status_code, 404)
        with backend.database() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM status_history").fetchone()[0], 0)

    def test_unknown_routes_are_json(self):
        self.assertEqual(self.client.get("/applications/999").status_code, 404)
        self.assertIn("error", self.client.get("/tidak-ada").get_json())
        self.assertEqual(self.client.patch("/applications").status_code, 405)


if __name__ == "__main__":
    unittest.main()
