// Dijalankan lewat kontainer: docker compose run --rm k6
// Campuran beban: 90% baca daftar, 10% siklus tulis (buat -> verifikasi -> hapus).
// Setiap data uji dihapus kembali, jadi data asli tidak tercampur.
import http from 'k6/http';
import { check, sleep } from 'k6';
import exec from 'k6/execution';
import { Counter } from 'k6/metrics';

const BASE = __ENV.BASE_URL || 'http://loadbalancer';
const PEAK = Number(__ENV.PEAK_VUS || '150');
const perReplica = new Counter('requests_per_replica');

export const options = {
  stages: [
    { duration: '5s', target: Math.ceil(PEAK / 2) }, // ramp-up
    { duration: '5s', target: PEAK },
    { duration: '15s', target: PEAK },                // beban puncak
    { duration: '5s', target: 0 },                   // ramp-down
  ],
  thresholds: {
    http_req_duration: ['p(95)<300'],
    http_req_failed: ['rate<0.01'],
    checks: ['rate>0.99'],
  },
  summaryTrendStats: ['avg', 'min', 'med', 'p(90)', 'p(95)', 'max'],
};

const JSON_HEADERS = { headers: { 'Content-Type': 'application/json' } };

function track(response, status) {
  const replica = response.headers['X-Handled-By'];
  if (replica) perReplica.add(1, { replica });
  return check(response, {
    'status sesuai': r => r.status === status,
    'ada header X-Handled-By': () => Boolean(replica),
  });
}

export default function () {
  if (Math.random() < 0.9) {
    track(http.get(`${BASE}/applications?limit=20`), 200);
  } else {
    // NIM unik per iterasi, awalan 99 menandai data uji.
    const nim = '99' + String(exec.scenario.iterationInTest).padStart(9, '0');
    const created = http.post(`${BASE}/applications`, JSON.stringify({
      nama: 'Uji Beban k6', nim, judul_ta: 'Data sementara pengujian beban k6',
    }), JSON_HEADERS);
    if (track(created, 201)) {
      const url = `${BASE}/applications/${created.json('data.id')}`;
      const tags = { tags: { name: `${BASE}/applications/{id}` } };
      track(http.put(`${url}/status`, JSON.stringify({ status: 'Disetujui', petugas: 'Laboran k6' }),
        { ...JSON_HEADERS, ...tags }), 200);
      track(http.del(url, null, tags), 200);
    }
  }
  sleep(0.1);
}
