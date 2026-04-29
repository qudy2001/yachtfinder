FROM node:20-bookworm-slim AS build

WORKDIR /app/ui

COPY ui/package*.json ./
RUN npm ci

COPY ui ./
RUN npm run build

FROM nginx:1.27-alpine

COPY docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/ui/dist /usr/share/nginx/html

EXPOSE 80
