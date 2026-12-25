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
        ]) {
          sh '''
            umask 077
            cat > backend/.env <<EOF
            CLOUDFLARE_API_TOKEN=${CLOUDFLARE_API_TOKEN}
            ABUSEIPDB_API_KEY=${ABUSEIPDB_API_KEY}
            USE_MOCK_DATA=false
            ENABLE_ABUSEIPDB=true
            CLOUDFLARE_TOP_WINDOW=1d
            CLOUDFLARE_TOP_LIMIT=25
            CLOUDFLARE_TOP_POLL_INTERVAL=120
            ARC_TTL_SECONDS=600
            CORS_ORIGINS=http://localhost:8080
            EOF
            docker compose up -d --remove-orphans
            curl -fsS http://127.0.0.1:8080/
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
