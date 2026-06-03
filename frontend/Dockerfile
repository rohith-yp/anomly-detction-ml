# syntax=docker/dockerfile:1.6
# ---------- builder ----------
FROM node:20-alpine AS builder

WORKDIR /app

# Pull deps first so they cache between builds.
COPY frontend/package.json frontend/package-lock.json* /app/
RUN npm ci --no-audit --no-fund

COPY frontend /app

# VITE_API_BASE_URL stays empty so the SPA hits same-origin /api/* and the
# nginx layer in front proxies to the backend service. Override at build
# time only if you serve the frontend on a different origin.
ARG VITE_API_BASE_URL=""
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}

RUN npm run build


# ---------- runtime ----------
FROM nginx:1.27-alpine AS runtime

# Default nginx config replaced; we route SPA + reverse-proxy backend.
RUN rm /etc/nginx/conf.d/default.conf

COPY frontend/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /app/dist /usr/share/nginx/html

# Allow the runtime to override where the backend lives without rebuilding.
ENV BACKEND_HOST=backend \
    BACKEND_PORT=5000

# envsubst at boot so nginx.conf can read $BACKEND_HOST / $BACKEND_PORT.
COPY frontend/docker-entrypoint.sh /docker-entrypoint.sh
RUN chmod +x /docker-entrypoint.sh

EXPOSE 80

HEALTHCHECK --interval=30s --timeout=3s --retries=3 \
  CMD wget --quiet --spider http://127.0.0.1/ || exit 1

ENTRYPOINT ["/docker-entrypoint.sh"]
CMD ["nginx", "-g", "daemon off;"]
