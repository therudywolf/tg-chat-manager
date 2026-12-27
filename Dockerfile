FROM python:3.12.10-slim

WORKDIR /app

RUN apt-get update && \
    apt-get install -y --no-install-recommends gcc && \
    rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt && python -m pip check

COPY core.py script.py gui.py VERSION LICENSE NOTICE THIRD_PARTY_NOTICES.md ./
COPY ui/*.py ./ui/

RUN python -m py_compile core.py && \
    python -m py_compile script.py

ENTRYPOINT ["python", "script.py"]
CMD ["cli"]
