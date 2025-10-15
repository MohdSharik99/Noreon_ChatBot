# === Base image ===
FROM ollama/ollama:latest

# === NVIDIA GPU Support ===
ENV NVIDIA_VISIBLE_DEVICES=all
ENV NVIDIA_DRIVER_CAPABILITIES=compute,utility

# === Install Python and system dependencies ===
RUN apt-get update && \
    apt-get install -y python3 python3-pip python3-venv ca-certificates && \
    rm -rf /var/lib/apt/lists/*



# === Set working directory ===
WORKDIR /app

# === Copy project files ===
COPY ./src ./src
COPY requirements.txt .
COPY setup.py .

# === Create and activate virtual environment ===
RUN python3 -m venv /app/venv && \
    /app/venv/bin/pip install --upgrade pip setuptools wheel && \
    /app/venv/bin/pip install -r requirements.txt

ENV PATH="/app/venv/bin:$PATH"

# === Expose ports for Ollama, FastAPI, and Streamlit ===
EXPOSE 11434 8000 8501

# === Copy and make startup script executable ===
COPY start.sh /app/start.sh
RUN chmod +x /app/start.sh

# === Start all services ===
ENTRYPOINT ["/app/start.sh"]
