FROM node:22-alpine AS build
WORKDIR /app
COPY services/ui/package.json services/ui/package-lock.json* ./
RUN npm ci || npm install
COPY services/ui/ .
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.27-alpine
USER 0
RUN apk upgrade --no-cache
COPY services/ui/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
COPY services/ui/docker-entrypoint.sh /docker-entrypoint.sh
RUN chown -R 101:101 /usr/share/nginx/html && sed -i 's/\r$//' /docker-entrypoint.sh
USER 101
EXPOSE 8080
ENTRYPOINT ["/bin/sh", "/docker-entrypoint.sh"]
