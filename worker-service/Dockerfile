FROM node:22-slim

ENV NODE_ENV=production

RUN mkdir -p /data/receipts && mkdir -p /usr/src/app  && chown -R node:node /usr/src/app /data/receipts

WORKDIR /usr/src/app

COPY package*.json ./

RUN npm ci --only=production

COPY --chown=node:node . .

USER node

CMD ["node", "worker.js"]
