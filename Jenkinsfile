pipeline {
  agent any

  options {
    timestamps()
    disableConcurrentBuilds()
    buildDiscarder(logRotator(numToKeepStr: '10'))
  }

  triggers {
    githubPush()
  }

  stages {
    stage('Checkout') {
      steps {
        checkout scm
      }
    }

    stage('Backend tests') {
      steps {
        dir('backend') {
          sh 'uv sync --frozen && uv run --no-sync python -m unittest discover -s tests -v'
        }
      }
    }

    stage('Frontend quality + build') {
      steps {
        dir('frontend') {
          sh 'npm ci && npm run lint && npm run build'
        }
      }
    }

    stage('Build images') {
      steps {
        sh 'docker compose build'
      }
    }

    stage('Deploy') {
      steps {
        withCredentials([
          string(credentialsId: 'cloudflare-radar-token', variable: 'CLOUDFLARE_API_TOKEN'),
          string(credentialsId: 'abuseipdb-api-key', variable: 'ABUSEIPDB_API_KEY'),
          string(credentialsId: 'nvidia-api-key', variable: 'NVIDIA_API_KEY'),
        ]) {
          sh '''
            umask 077
            cat > backend/.env <<EOF
            CLOUDFLARE_API_TOKEN=${CLOUDFLARE_API_TOKEN}
            ABUSEIPDB_API_KEY=${ABUSEIPDB_API_KEY}
            NVIDIA_API_KEY=${NVIDIA_API_KEY}
            NVIDIA_MODEL=nvidia/nemotron-3.5-lightning-30b-a3b
            USE_MOCK_DATA=false
            ENABLE_ABUSEIPDB=true
            CLOUDFLARE_TOP_WINDOW=1d
            CLOUDFLARE_TOP_LIMIT=25
            CLOUDFLARE_TOP_POLL_INTERVAL=120
            ARC_TTL_SECONDS=600
            CORS_ORIGINS=${CORS_ORIGINS:-http://localhost:8081}
            EOF
            docker compose up -d --remove-orphans
            curl -fsS http://127.0.0.1:${FRONTEND_PORT:-8081}/health
          '''
        }
      }
    }
  }

  post {
    always {
      sh 'docker image prune -f || true'
    }
  }
}
