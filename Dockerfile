FROM node:24-slim AS web
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY contract /app/contract
COPY frontend ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY backend/requirements.txt backend/
COPY world/requirements.txt world/
RUN pip install --no-cache-dir -r backend/requirements.txt -r world/requirements.txt
COPY contract contract
COPY backend backend
COPY world world
COPY --from=web /app/frontend/dist frontend/dist
# SQLite creates its databases in world/_data. Keep application code read-only.
RUN mkdir -p /app/world/_data && chown 10001:10001 /app/world/_data
USER 10001:10001
# Check the runtime identity and SQLite write access during the image build.
RUN python -c 'import os, sqlite3, tempfile; assert os.getuid() != 0; d = tempfile.TemporaryDirectory(dir="/app/world/_data"); db = sqlite3.connect(d.name + "/smoke.sqlite"); db.execute("CREATE TABLE smoke (id INTEGER)"); db.close(); d.cleanup()'
# One worker: runs and cases live in this process. exec lets the server hear "stop" and close cleanly.
CMD ["sh", "-c", "exec uvicorn backend.app:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
