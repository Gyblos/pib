# The machine where bench/quality.py runs the agents: pi and pib side by side, and what the tasks need.
FROM node:24-trixie-slim
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates clang curl git libc6-dev libcurl4-openssl-dev procps python3 \
    && rm -rf /var/lib/apt/lists/*
ARG PI_VERSION=1.12.0
RUN npm install --no-audit --no-fund --ignore-scripts --prefix /opt/pi "@earendil-works/pi-coding-agent@$PI_VERSION" \
    && ln -s /opt/pi/node_modules/.bin/pi /usr/local/bin/pi
USER node
ARG BLOOD_VERSION
RUN curl -fsSL https://blood-lang.org/install.sh -o /tmp/install.sh && sh /tmp/install.sh --version "$BLOOD_VERSION" && rm /tmp/install.sh
COPY --chown=node package.blood /home/node/pib/
COPY --chown=node src /home/node/pib/src
RUN cd /home/node/pib && /home/node/.blood/bin/blood build pib.main -o bin/pib
USER root
RUN apt-get update && apt-get install -y --no-install-recommends golang-go && rm -rf /var/lib/apt/lists/*
RUN mv /home/node/pib/bin/pib /usr/local/bin/pib && rm -rf /home/node/pib && mkdir /work && chown node /work
USER node
# Compile Go's own library once, not in every run.
RUN mkdir /tmp/warm && cd /tmp/warm && go mod init warm && printf 'package warm\nimport "testing"\nfunc TestNothing(t *testing.T) {}\n' > a_test.go \
    && go build std && go test ./... && rm -rf /tmp/warm
WORKDIR /work
