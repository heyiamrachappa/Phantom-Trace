FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    OMP_NUM_THREADS=4

RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /workspace

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

COPY configs/ configs/
COPY src/ src/
COPY experiments/ experiments/
COPY scripts/ scripts/
COPY splits/ splits/
COPY results/ results/
COPY data/mapped/ data/mapped/
COPY data/synthetic/ data/synthetic/
COPY README.md CITATION.cff LICENSE .zenodo.json ./

CMD ["python", "scripts/make_tables.py"]
