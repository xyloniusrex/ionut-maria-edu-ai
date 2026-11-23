FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends bash curl util-linux && \
    rm -rf /var/lib/apt/lists/*

# Dedicated unprivileged user for running model-generated Python (animations)
# in a throwaway sandbox — see app/services/python_sandbox.py.
RUN useradd --create-home --shell /usr/sbin/nologin sandbox

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
