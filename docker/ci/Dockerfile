FROM ubuntu:24.04@sha256:168a88cc61bdd95c8f871e3903d4e0a525e340c2b28a70dadd6d1503ecc7c391


##
# Apt

RUN \
  --mount=target=/var/lib/apt/lists,type=cache,sharing=locked \
  --mount=target=/var/cache/apt,type=cache,sharing=locked \
( \
  rm -f /etc/apt/apt.conf.d/docker-clean && \
  rm -f /etc/dpkg/dpkg.cfg.d/excludes && \
\
  export DEBIAN_FRONTEND=noninteractive && \
  apt-get update && \
  apt-get upgrade -y && \
\
  apt-get install -y \
\
  apt-utils \
  ca-certificates \
  curl \
  dumb-init \
\
  g++ \
  gdb \
  make \
\
  tmux \
  vim \
\
)


##
# Workdir

WORKDIR /paal


##
# Python

COPY .python-version /paal/

RUN ( \
  export PYTHON_VERSION="$(cat /paal/.python-version)" && \
\
  (curl -LsSf 'https://astral.sh/uv/install.sh' | sh) && \
  "$HOME/.local/bin/uv" python install "$PYTHON_VERSION" && \
\
  PYTHON="$("$HOME/.local/bin/uv" python find "$PYTHON_VERSION")" && \
  printf \
    '\nexport PATH="%s:$PATH"\nexport PYTHON="%s/python"\n' \
    "${PYTHON%/*}" "${PYTHON%/*}" \
    >> "$HOME/.local/bin/env" \
)


##
# Deps

COPY requirements-dev.txt /paal/

RUN ( \
  . "$HOME/.local/bin/env" && \
\
  "$PYTHON" -m venv /tmp/.venv-deps && \
\
  /tmp/.venv-deps/bin/python -m pip install $(grep '^uv==' requirements-dev.txt) && \
  /tmp/.venv-deps/bin/python -m uv pip install -r requirements-dev.txt && \
\
  rm -rf /tmp/.venv-deps \
)


##
# Entrypoint

COPY . /paal/

ENTRYPOINT ["dumb-init", "--"]
CMD ["sh", "-c", "echo \"Ready\" && sleep infinity"]
