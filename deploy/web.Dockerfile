FROM node:22-alpine AS build
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend ./
COPY configs/scenarios/remote-demo.json /app/configs/scenarios/remote-demo.json
RUN npm run build

FROM nginx:stable-alpine
COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/frontend/dist /usr/share/nginx/html
COPY deploy/nginx-main.conf /etc/nginx/nginx.conf
COPY deploy/nginx-api.inc deploy/nginx-console.inc /etc/nginx/
USER 101:101
ENTRYPOINT ["nginx"]
CMD ["-g", "daemon off;"]
