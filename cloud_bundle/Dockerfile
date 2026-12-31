FROM node:22.14.0-bookworm-slim AS node

FROM python:3.11.9-slim-bookworm

ARG MONGODB_TOOLS_VERSION=100.14.0
ARG MONGODB_TOOLS_SHA256=4104998bda784a0cb16fc2e06d9c21645516d72c4fb481c9b103f1e0a8458fc0

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       ca-certificates \
       curl \
       libstdc++6 \
       xz-utils \
    && rm -rf /var/lib/apt/lists/*

COPY --from=node /usr/local/bin/node /usr/local/bin/node

RUN curl -fsSL "https://fastdl.mongodb.org/tools/db/mongodb-database-tools-ubuntu2204-x86_64-${MONGODB_TOOLS_VERSION}.tgz" -o /tmp/tools.tgz \
    && echo "${MONGODB_TOOLS_SHA256}  /tmp/tools.tgz" | sha256sum -c - \
    && tar -xzf /tmp/tools.tgz -C /tmp \
    && cp /tmp/mongodb-database-tools-ubuntu2204-x86_64-${MONGODB_TOOLS_VERSION}/bin/mongorestore /usr/local/bin/mongorestore \
    && rm -rf /tmp/tools.tgz /tmp/mongodb-database-tools-ubuntu2204-x86_64-${MONGODB_TOOLS_VERSION} \
    && chmod +x /usr/local/bin/mongorestore

WORKDIR /bundle

COPY requirements.txt /bundle/requirements.txt
RUN pip install --no-cache-dir -r /bundle/requirements.txt

COPY . /bundle

RUN node --version \
    && python --version \
    && mongorestore --version

CMD ["sleep", "infinity"]
