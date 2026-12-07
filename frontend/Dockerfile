FROM node:20-alpine

WORKDIR /app

# The lockfile is copied too, so the container installs the exact
# versions the repo pins instead of re-resolving every build.
COPY package.json package-lock.json ./
RUN npm ci

COPY . .

EXPOSE 5173

CMD ["npm", "run", "dev"]
