FROM python:3.12.10-slim AS build
COPY build_runtime.py /tmp/build_runtime.py
RUN python /tmp/build_runtime.py
ENV PATH="/opt/node/bin:$PATH"
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build
FROM python:3.12.10-slim
WORKDIR /ui
COPY --from=build /app/dist ./dist
COPY server.py ./server.py
USER 1000:1000
CMD ["python","server.py"]
