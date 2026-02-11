# OpenSaaS API Dockerfile
# Multi-stage build for optimized production image

# Build stage
FROM node:20-alpine AS builder
WORKDIR /app

COPY package*.json ./
COPY packages/api/package*.json ./packages/api/
RUN npm ci --workspace=@consuelo/api

COPY packages/api ./packages/api
COPY tsconfig*.json ./
RUN npm run build --workspace=@consuelo/api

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
