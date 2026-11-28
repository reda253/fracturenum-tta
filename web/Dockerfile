# Tizi website image. Build from the repository root:
#   docker compose build web        (or: docker build -f web/Dockerfile -t tizi-web .)
#   docker compose up web           -> http://localhost:8080
#
# The data files (web/public/data) are committed, so this image needs neither
# the Python pipeline nor the raw data. Regenerate them with `make web-data`.

# 1. Notebooks -> HTML. They are committed with their outputs, so nbconvert only
#    converts them; it does not run them (no pipeline, no data needed).
FROM python:3.11-slim AS notebooks
RUN pip install --no-cache-dir nbconvert==7.17.2 mistune==3.4.0
WORKDIR /src
COPY notebooks/01_collect.ipynb notebooks/02_harmonize.ipynb notebooks/03_index.ipynb \
     notebooks/04_typology_hotspots.ipynb notebooks/05_optimize.ipynb notebooks/
RUN jupyter nbconvert --to html notebooks/*.ipynb --output-dir /out

# 2. The static site (type check + Vite build).
FROM node:22-slim AS build
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
COPY --from=notebooks /out/ public/notebooks/
RUN npm run build

# 3. Serve it.
FROM nginx:1.27-alpine
COPY web/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /web/dist /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK CMD wget -qO- http://127.0.0.1/ >/dev/null || exit 1
