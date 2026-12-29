FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 BUDGET_DATA=/data BUDGET_PORT=8099
RUN mkdir /app /data && chown 1000:1000 /data
COPY --chmod=644 server.py index.html mortgage.html lock.html /app/
COPY --chmod=755 static /app/static
USER 1000:1000
EXPOSE 8099
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD ["python", "-c", "import os, urllib.request as u; u.urlopen('http://127.0.0.1:' + os.environ['BUDGET_PORT'] + '/health', timeout=3)"]
ARG VERSION=dev
ENV APP_VERSION=$VERSION
CMD ["python", "/app/server.py"]
