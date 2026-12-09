pipeline {
    agent any
    stages {
        stage('Checkout') {
            steps {
                git branch: 'main', url: 'https://github.com/adry53/iot-monitoring-dashboard.git'
            }
        }
        stage('Install Dependencies') {
            steps {
                sh 'pip install --break-system-packages -r requirements.txt pytest'
            }
        }
        stage('Validate Python Syntax') {
            steps {
                sh 'python3 -m py_compile app.py test_app.py'
            }
        }
        stage('Run Unit Tests') {
            steps {
                sh 'pytest -v'
            }
        }
        stage('Build Docker Image') {
            steps {
                sh 'docker build -t iot-dashboard:latest .'
            }
        }
        stage('Deploy Container') {
            steps {
                sh '''
                docker rm -f iot-dashboard || true
                docker run -d --name iot-dashboard --restart unless-stopped -p 5000:5000 iot-dashboard:latest
                '''
            }
        }
        stage('Verify Availability') {
            steps {
                sh '''
                sleep 3
                python3 -c "import urllib.request; r = urllib.request.urlopen('http://host.docker.internal:5000', timeout=5); assert r.status == 200; print('Dashboard HTTP Status:', r.status)"
                '''
            }
        }
    }
}