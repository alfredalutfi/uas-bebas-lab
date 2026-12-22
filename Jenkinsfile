pipeline {
    agent any

    // Aktif setelah GitHub Webhook mengirim event push ke <jenkins>/github-webhook/
    triggers { githubPush() }

    options {
        disableConcurrentBuilds()
        timeout(time: 15, unit: 'MINUTES')
        // Checkout ditulis eksplisit sebagai Stage 1.
        skipDefaultCheckout()
    }

    environment {
        REPLICAS = '2'
        // curl dijalankan di dalam kontainer Nginx: tidak bergantung pada port host
        // maupun host.docker.internal, dan tetap melewati load balancer.
        CURL = 'docker compose exec -T loadbalancer curl -f -sS'
        HEALTH_URL = 'http://127.0.0.1/health'
    }

    stages {
        stage('Checkout SCM') {
            steps {
                checkout scm
                sh 'git log -1 --oneline'
            }
        }

        stage('Syntax & Integrity Test') {
            steps {
                sh 'python3 -m py_compile backend/app.py backend/tests/test_app.py'
                sh 'docker compose config --quiet'
                // Unit test berjalan saat build target "test"; gagal = pipeline berhenti.
                sh 'docker build --target test --progress plain ./backend'
            }
        }

        stage('Build & Scale Deploy') {
            steps {
                sh 'docker compose up -d --build --scale backend=$REPLICAS --wait --wait-timeout 90'
                sh 'docker compose ps'
            }
        }

        stage('Health Check Verification') {
            steps {
                sh '$CURL --retry 10 --retry-delay 2 --retry-all-errors $HEALTH_URL'
                sh '''
                    set -e
                    for i in $(seq 1 10); do
                        $CURL -o /dev/null -D - $HEALTH_URL | tr -d '\\r' | awk 'tolower($1)=="x-handled-by:"{print $2}'
                    done | sort | uniq -c | tee replicas.txt
                    test "$(wc -l < replicas.txt)" -ge "$REPLICAS"
                '''
            }
        }
    }

    post {
        success { echo 'Deploy berhasil: aplikasi aktif.' }
        failure {
            echo 'Pipeline gagal. Log layanan terakhir:'
            sh 'docker compose logs --tail=20 || true'
        }
    }
}
