#!/bin/bash
set -e
set -o pipefail

echo "Starting Ollama server..."
ollama serve &
OLLAMA_PID=$!

# Trap to handle shutdown signals
trap "echo 'Stopping...'; kill $OLLAMA_PID; pkill uvicorn; pkill streamlit; exit 0" SIGINT SIGTERM

echo "Waiting for Ollama to be ready..."
TIMEOUT=60
SECS=0
until ollama list > /dev/null 2>&1; do
  sleep 1
  SECS=$((SECS + 1))
  if [ $SECS -ge $TIMEOUT ]; then
    echo "Timeout waiting for Ollama server"
    exit 1
  fi
done

echo "Checking if AlgoMate model exists..."
if ! ollama list | grep -q AlgoMate; then
  echo "Noreon model not found. Creating model..."
  ollama create Noreon -f src/model/Modelfile
else
  echo "Noreon model already exists."
fi

echo "Starting FastAPI app..."
cd src/backend/
uvicorn app:app --host 0.0.0.0 --port 8000 &

cd ../../src/frontend/
echo "Starting Streamlit app..."
streamlit run streamlit.py --server.address 0.0.0.0 --server.port 8501 &

wait
