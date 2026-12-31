FROM debian:bookworm-slim
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends gcc-arm-linux-gnueabi binutils-arm-linux-gnueabi qemu-user gcc libc6-dev zlib1g-dev make python3 python3-pil cppcheck file fonts-liberation >/dev/null && rm -rf /var/lib/apt/lists/*
