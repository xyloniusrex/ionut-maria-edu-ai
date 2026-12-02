FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends bash curl util-linux && \
    rm -rf /var/lib/apt/lists/*

# Dedicated unprivileged user for running model-generated Python (animations)
# in a throwaway sandbox — see app/services/python_sandbox.py.
RUN useradd --create-home --shell /usr/sbin/nologin sandbox

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Pre-builds matplotlib's font cache as the sandbox user, at image-build
# time (full resources, no rlimits yet). Without this, that one-time cache
# build happens instead on the sandbox's first-ever animation request —
# right under python_sandbox.py's tight --nproc/--as limits, where it
# reliably fails with "can't start new thread" (verified: building it
# needs far more process/thread headroom than running an animation ever
# does). Baking it in means every container, even a freshly recreated one,
# starts with a warm cache.
RUN su -s /bin/sh sandbox -c "MPLBACKEND=Agg python3 -c 'import matplotlib.pyplot'"

COPY app ./app

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
