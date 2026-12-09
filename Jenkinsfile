pipeline {
    agent any

    stages {
        stage('Checkout') {
            steps {
                checkout scm
            }
        }

        stage('Install Dependencies') {
            steps {
                sh 'python3 -m pip install --break-system-packages -r requirements.txt'
            }
        }

        stage('Run Unit Tests') {
            steps {
                sh 'python3 -m pytest -v'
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
                    docker run -d --name iot-dashboard -p 5000:5000 --restart unless-stopped iot-dashboard:latest
                '''
            }
        }
    }
}
