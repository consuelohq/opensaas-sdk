# OpenSaaS API Dockerfile
# Multi-stage build for optimized production image

# Build stage
FROM node:20-alpine AS builder
WORKDIR /app

COPY package*.json tsconfig*.json ./
COPY packages/api/package*.json ./packages/api/
COPY packages/coaching/package*.json ./packages/coaching/
COPY packages/contacts/package*.json ./packages/contacts/
COPY packages/dialer/package*.json ./packages/dialer/
COPY packages/logger/package*.json ./packages/logger/
RUN npm ci

COPY packages/api ./packages/api
COPY packages/coaching ./packages/coaching
COPY packages/contacts ./packages/contacts
COPY packages/dialer ./packages/dialer
COPY packages/logger ./packages/logger
RUN npm run build --workspace=packages/logger \
    --workspace=packages/dialer \
    --workspace=packages/coaching \
    --workspace=packages/contacts \
    --workspace=packages/api

# Production stage
FROM node:20-alpine AS runner
WORKDIR /app

ENV NODE_ENV=production

COPY --from=builder /app/packages/api/dist ./dist
COPY --from=builder /app/node_modules ./node_modules
COPY --from=builder /app/packages/api/package.json ./

RUN addgroup --system --gid 1001 nodejs && \
    adduser --system --uid 1001 opensaas
USER opensaas

EXPOSE 8000

CMD ["node", "dist/index.js"]
