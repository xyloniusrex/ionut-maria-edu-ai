FROM python:3.11-slim

WORKDIR /app

# fish is for the in-browser debug terminal (app/routers/terminal.py): its
# autosuggestions and completions are rendered by the shell into the pty,
# so the browser gets them with no client-side line editor. bash stays as
# the fallback for an image where fish is unavailable.
RUN apt-get update && apt-get install -y --no-install-recommends bash fish curl util-linux && \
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
# The standalone checks (no test framework — see tests/timeouts.py). Also
# bind-mounted by docker-compose, so editing one takes effect without a
# rebuild, exactly like app/.
COPY tests ./tests

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
