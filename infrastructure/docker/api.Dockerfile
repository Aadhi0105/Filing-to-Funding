FROM python:3.11-slim-bookworm@sha256:a83ba18aef0f865b1a4a611c2cf460fe446f2795673bbb9fe43be570439e3b39

ENV FILING_RUNTIME=hosted \
    FILING_API_PUBLIC=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /opt/filing-to-funding
COPY apps/api/requirements.lock.txt /tmp/requirements.lock.txt
RUN pip install --no-cache-dir --only-binary=:all: -r /tmp/requirements.lock.txt \
    && rm /tmp/requirements.lock.txt \
    && python -c 'from zoneinfo import ZoneInfo; ZoneInfo("America/New_York")'

COPY apps/api/*.py apps/api/
COPY apps/api/data/japan/march-2025.json apps/api/data/japan/roster-preview.json apps/api/data/japan/
COPY pipelines/*.py pipelines/uk_candidate.json pipelines/uk_history_candidate.json \
    pipelines/uk_corrected_candidate.json pipelines/
COPY apps/web/app/international/japan/japan-v0001.json apps/web/app/international/japan/
COPY docs/sec_filing_inventory.csv docs/
COPY testdata/reconciled/debt_note_pilot.json testdata/reconciled/

USER 65532:65532
EXPOSE 8080
CMD ["sh", "-c", "exec uvicorn apps.api.main:app --host 0.0.0.0 --port \"${PORT:-8080}\" --workers 1 --no-access-log --no-proxy-headers"]
