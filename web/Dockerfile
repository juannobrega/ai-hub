# ─── Base ────────────────────────────────────────────────────────────────────
FROM node:22-alpine AS base
WORKDIR /app
ENV CI=1

# ─── Dependências: camada invalidada só por package.json ─────────────────────
FROM base AS deps
COPY package.json ./
RUN npm install --no-audit --no-fund

# ─── Dev: Vite com hot reload; o código vem por volume ───────────────────────
FROM deps AS dev
COPY . .
EXPOSE 3000
CMD ["npm", "run", "dev"]

# ─── Build ───────────────────────────────────────────────────────────────────
FROM deps AS builder
COPY . .
RUN npm run build

# ─── Prod: estáticos no nginx, com /api encaminhado para a API ───────────────
# O frontend sempre chama caminho relativo; quem resolve o destino é o proxy.
FROM nginx:1.27-alpine AS prod
COPY --from=builder /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
