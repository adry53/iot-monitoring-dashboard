import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import requests
from bs4 import BeautifulSoup


# Configuration (Task 3)
OLLAMA_URL = "http://127.0.0.1:11434"
EMBED_MODEL = "nomic-embed-text"
CODING_MODEL = "ollama_chat/qwen2.5-coder:3b"

DATABASE = Path("knowledge.json")
CONTEXT = Path("rag_context.md")

SOURCE_FILES = ["app.py", "test_app.py"]
MQTT_CONFIG = {
    "broker": "192.168.232.253",
    "port": 1883,
    "topics": [
        "arduino/thermo",
        "arduino/distance",
        "arduino/knob",
        "arduino/movement",
        "arduino/buttons",
    ],
}

CHUNK_SIZE = 1200
TOP_K = 5
MAX_ATTEMPTS = 3

# RAG Knowledge Base Sources (Task 2)
DOCUMENTATION = [
    # 1. MQTT communication using Python
    "https://pypi.org/project/paho-mqtt/",
    # 2. Flask web application development
    "https://flask.palletsprojects.com/en/stable/quickstart/",
    "https://flask.palletsprojects.com/en/stable/testing/",
    # 3. JSON data processing
    "https://docs.python.org/3/library/json.html",
    # 4. Concurrent execution and thread safety
    "https://docs.python.org/3/library/threading.html",
    # 5. Real-time web-based data visualization (Fetch API)
    "https://developer.mozilla.org/en-US/docs/Web/API/Fetch_API/Using_Fetch",
    # 6. Automated software testing & mocking
    "https://docs.pytest.org/en/stable/how-to/assert.html",
    "https://docs.python.org/3/library/unittest.mock.html",
]

os.chdir(Path(__file__).resolve().parent)
os.environ["OLLAMA_API_BASE"] = OLLAMA_URL


def embed(texts):
    response = requests.post(
        OLLAMA_URL + "/api/embed",
        json={"model": EMBED_MODEL, "input": texts},
        timeout=300,
    )
    response.raise_for_status()
    return response.json()["embeddings"]


def build_knowledge():
    records = []
    headers = {"User-Agent": "Mozilla/5.0"}

    for url in DOCUMENTATION:
        print("Downloading:", url)
        response = requests.get(url, headers=headers, timeout=60)
        response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")
        for tag in soup.select("script, style, nav, header, footer"):
            tag.decompose()

        main = soup.find("main") or soup.body
        text = main.get_text(" ", strip=True)

        chunks = [
            text[i : i + CHUNK_SIZE]
            for i in range(0, len(text), CHUNK_SIZE - 200)
        ]

        for start in range(0, len(chunks), 16):
            batch = chunks[start : start + 16]
            vectors = embed(["search_document: " + chunk for chunk in batch])
            for chunk, vector in zip(batch, vectors):
                records.append({
                    "source": url,
                    "text": chunk,
                    "embedding": vector,
                })

    DATABASE.write_text(json.dumps(records), encoding="utf-8")
    print("Indexed chunks:", len(records))


def retrieve(task):
    records = json.loads(DATABASE.read_text(encoding="utf-8"))
    query = np.array(embed(["search_query: " + task])[0])
    vectors = np.array([record["embedding"] for record in records])

    scores = (vectors @ query) / (
        np.linalg.norm(vectors, axis=1) * np.linalg.norm(query) + 1e-12
    )

    indexes = np.argsort(scores)[-TOP_K:][::-1]
    sections = ["# Retrieved Technical Documentation"]

    for index in indexes:
        record = records[index]
        print(f"Retrieved (score={scores[index]:.3f}): {record['source']}")
        sections.append(f"Source: {record['source']}\n\n{record['text']}")

    CONTEXT.write_text("\n\n---\n\n".join(sections), encoding="utf-8")


def run(command):
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        errors="replace",
    )
    output = result.stdout + result.stderr
    if output.strip():
        print(output)
    return result.returncode, output


def test_project():
    existing = [f for f in SOURCE_FILES if Path(f).exists() and Path(f).stat().st_size > 0]
    if existing:
        code, output = run([sys.executable, "-m", "py_compile", *existing])
        if code != 0:
            return code, output

    if Path("test_app.py").exists() and Path("test_app.py").stat().st_size > 0:
        code, output = run([sys.executable, "-m", "pytest", "-q"])
        if code != 0:
            return code, output

    if Path("app.py").exists() and Path("app.py").stat().st_size > 0:
        return run([
            sys.executable,
            "-c",
            "from app import app; assert app.test_client().get('/').status_code == 200",
        ])

    return 0, ""


def generate_code(task):
    aider_bin = shutil.which("aider") or "aider"
    cmd = [
        aider_bin,
        "--model", CODING_MODEL,
        "--edit-format", "whole",
        "--map-tokens", "0",
        "--no-analytics",
        "--no-auto-commits",
        "--no-dirty-commits",
        "--yes-always", "--no-lint",
        "--read", str(CONTEXT),
        "--message", task,
        *SOURCE_FILES,
    ]
    return subprocess.run(cmd).returncode


def main():
    if "--index" in sys.argv:
        build_knowledge()
        return

    if "--query" in sys.argv:
        idx = sys.argv.index("--query")
        query_text = sys.argv[idx + 1] if idx + 1 < len(sys.argv) else ""
        if not DATABASE.exists():
            build_knowledge()
        retrieve(query_text)
        print("Saved retrieved context to:", CONTEXT)
        return

    code, status = run(["git", "status", "--porcelain"])
    if code != 0 or status.strip():
        print("Start with a clean Git working tree.")
        return

    if not DATABASE.exists():
        build_knowledge()

    print("\nChecking existing project...")
    code, output = test_project()
    if code != 0:
        print("Fix existing errors before starting.")
        return

    task = input("\nEnter development task: ")
    if not task.strip():
        return

    print("\nRetrieving documentation...")
    retrieve(task)

    system_context = (
        f"\nMQTT Broker: {MQTT_CONFIG['broker']}:{MQTT_CONFIG['port']}"
        f"\nMQTT Topics: {', '.join(MQTT_CONFIG['topics'])}"
        "\nSensor payloads: "
        "arduino/thermo -> {'temperature': float, 'humidity': float}; "
        "arduino/distance -> {'distance_mm': float}; "
        "arduino/knob -> {'value': int, 'pressed': bool}; "
        "arduino/movement -> {'roll': float, 'pitch': float, 'yaw': float}; "
        "arduino/buttons -> {'A': bool, 'B': bool, 'C': bool}."
        "\nUse threading.Lock() for shared sensor state."
        "\nUse render_template_string (no external HTML files), mqtt.CallbackAPIVersion.VERSION2, and host='0.0.0.0' port=5000.""\nIn test_app.py use app.test_client() (never requests) and never use placeholder comments like // entire file content.""\nDo NOT connect to MQTT broker during module import so pytest runs offline."
    )

    prompt = (
        task
        + system_context
        + "\nUse the retrieved documentation as reference."
    )

    for attempt in range(1, MAX_ATTEMPTS + 1):
        print(f"\nAttempt {attempt}/{MAX_ATTEMPTS}")
        code = generate_code(prompt)
        if code != 0:
            print("Aider execution failed.")
            return

        code, output = test_project()
        if code == 0:
            print("\nAll automated checks passed.")
            break

        prompt = (
            task
            + system_context
            + "\nCorrect the following errors:\n"
            + output[-4000:]
        )
    else:
        print("Maximum correction attempts reached.")
        print("Changes were not pushed to GitHub.")
        return

    run(["git", "diff", "--", *SOURCE_FILES])

    code, changes = run(["git", "status", "--porcelain"])
    if code != 0 or not changes.strip():
        print("No changes to publish.")
        return

    answer = input("\nCommit and push changes to GitHub? (y/n): ")
    if answer.lower() != "y":
        print("Changes remain local.")
        return

    commands = [
        ["git", "add", *SOURCE_FILES],
        ["git", "commit", "-m", "RAG agent: " + task[:60]],
        ["git", "push", "origin", "main"],
    ]

    for command in commands:
        code, output = run(command)
        if code != 0:
            print("Git operation failed.")
            return

    print("Code pushed successfully.")
    print("Jenkins will detect the repository update.")


if __name__ == "__main__":
    main()

