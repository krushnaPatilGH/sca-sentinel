FROM node:24-alpine

WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY app ./app
COPY next.config.mjs ./
ENV SENTINEL_API_URL=http://api:8000
ENV NEXT_TELEMETRY_DISABLED=1
RUN npm run build

USER node
EXPOSE 3000
CMD ["npm", "start"]
