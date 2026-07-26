FROM node:20-slim AS deps
WORKDIR /app
COPY package.json package-lock.json* pnpm-lock.yaml* pnpm-workspace.yaml* ./
RUN corepack enable && pnpm install --frozen-lockfile=false

FROM deps AS build
COPY tsconfig.json tsconfig.build.json eslint.config.mjs ./
COPY scripts ./scripts
COPY prisma ./prisma
COPY src ./src
RUN pnpm build

FROM node:20-slim AS runtime
WORKDIR /app
ENV NODE_ENV=production
COPY --from=deps /app/node_modules ./node_modules
COPY --from=build /app/dist ./dist
COPY --from=build /app/package.json ./package.json
COPY --from=build /app/prisma ./prisma
CMD ["node", "dist/index.js"]
