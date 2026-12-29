# Trioptix frontend — SvelteKit 3 on adapter-node (Spec §15). Versions: ADR-0001.
FROM node:26-slim AS base
ENV PNPM_HOME=/pnpm PATH=/pnpm:$PATH CI=true
# Node 26 ships no corepack: pnpm is pinned to package.json's packageManager.
RUN npm install -g pnpm@12.30.1 --prefix /pnpm && ln -sf /pnpm/bin/pnpm /pnpm/pnpm
WORKDIR /app

FROM base AS build
COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY . .
RUN pnpm run i18n && pnpm run build

FROM base AS deps
COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile --prod

FROM node:26-slim
ENV NODE_ENV=production PORT=3000 HOST=0.0.0.0
# P3-1: the server needs node only; npm and corepack (and their bundled tar) stay out.
RUN rm -rf /usr/local/lib/node_modules /usr/local/bin/npm /usr/local/bin/npx /usr/local/bin/corepack
WORKDIR /app
COPY --from=deps --chown=root:root /app/node_modules ./node_modules
COPY --from=build --chown=root:root /app/build ./build
COPY --chown=root:root package.json ./
# Non-root and read-only at run time (compose sets read_only: true).
USER node
EXPOSE 3000
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
  CMD ["node", "-e", "fetch('http://127.0.0.1:3000/login').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"]
CMD ["node", "build"]
