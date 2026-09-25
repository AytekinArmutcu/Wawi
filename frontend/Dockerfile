# Multi-stage build für das React-Frontend (Vite, seit 2026-09-25, AUDIT.md #58)
#
# **Node 22** (AUDIT.md #59): Node 20 ist seit 2026-04-30 End-of-Life und
# bekommt keine Sicherheitsupdates mehr. Es ist zwar nur die Build-Stage — das
# Laufzeit-Image ist nginx —, aber ein EOL-Node baut irgendwann etwas nicht
# mehr, und dann steht man unter Zeitdruck vor demselben Wechsel.
# Untergrenze bleibt 20: `react-router-dom` 7 verlangt engines.node >= 20.
FROM node:22-alpine as build

# Set working directory
WORKDIR /app

# Copy package files
COPY package.json yarn.lock ./

# Install dependencies
RUN yarn install --frozen-lockfile

# Copy source code
COPY . .

# Build argument für Backend URL (empty = relative URLs for same-domain deployment).
# `vite.config.mjs` setzt es beim Bauen als `process.env.REACT_APP_BACKEND_URL`
# ein - derselbe Name wie zu Zeiten von Create React App.
ARG REACT_APP_BACKEND_URL=
ENV REACT_APP_BACKEND_URL=$REACT_APP_BACKEND_URL

# **Keine Source Maps ins Image** (AUDIT.md #70). Sie legten den kompletten
# Frontend-Quelltext samt Kommentaren offen. Seit dem Wechsel auf Vite
# schaltet `build.sourcemap: false` in `vite.config.mjs` sie ab; die Variable
# `GENERATE_SOURCEMAP` von Create React App wirkt nicht mehr. Zweite Sperre in
# nginx.conf.

# Build the application
RUN yarn build

# Production stage
FROM nginx:alpine

# Copy custom nginx configuration
COPY nginx.conf /etc/nginx/conf.d/default.conf
# connect-src der Inhaltsregeln auf das Backend einstellen (AUDIT.md #108):
# im Dev-Stack http://localhost:8001, auf dem Server leer (gleicher Origin).
ARG REACT_APP_BACKEND_URL=
RUN sed -i "s#__API_ORIGIN__#${REACT_APP_BACKEND_URL}#" /etc/nginx/conf.d/default.conf

# Copy built application from build stage
COPY --from=build /app/build /usr/share/nginx/html

# Health-Check: **`127.0.0.1`, nicht `localhost`.**
#
# nginx bindet laut `nginx.conf` nur IPv4 (`listen 3000;`), `localhost` loest
# im Container aber zuerst nach `::1` auf. Der Check lief damit in
# "Connection refused" und der Container stand auf `unhealthy`, waehrend er
# von aussen tadellos antwortete. Aufgefallen beim ersten Neubau des
# Dev-Stacks am 2026-09-10 - ein `depends_on: service_healthy` haette hier
# ewig gewartet.
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD wget -q --spider http://127.0.0.1:3000/health || exit 1

# Expose port 3000 (Emergent Standard)
EXPOSE 3000

# Start nginx
CMD ["nginx", "-g", "daemon off;"]