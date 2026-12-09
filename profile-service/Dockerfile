FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --uid 10001 --create-home agmath \
    && mkdir /data && chown agmath:agmath /data
COPY registry.py .
COPY templates templates
COPY static static
ENV AGMATH_REGISTRY_DB=/data/registry.sqlite3 PYTHONDONTWRITEBYTECODE=1
USER agmath
VOLUME ["/data"]
EXPOSE 8080
CMD ["waitress-serve", "--listen=0.0.0.0:8080", "--call", "registry:create_app"]
