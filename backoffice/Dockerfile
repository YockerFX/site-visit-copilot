# Backoffice: static Vite build served by nginx on Cloud Run. No secrets in the bundle:
# VITE_API_URL is the public backend URL; the API token is entered at runtime by the planner.
FROM node:22-alpine AS build
WORKDIR /src
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
ARG VITE_API_URL
ENV VITE_API_URL=${VITE_API_URL}
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /src/dist /usr/share/nginx/html
EXPOSE 8080
# nginx-unprivileged already drops root; stated explicitly for scanners.
USER 101
