# The FIPS image of the hub and of the HTTPS proxy in front of it (hub 1.281.0, docs/fips.md). Build it from the hub's folder:
#   docker build -f deploy/fips/Dockerfile --target hub -t ai-hub-fips .
# The OpenSSL FIPS provider is built from the validated source (NIST CMVP certificate #5586) and nothing else is: OpenSSL itself, with its security
# fixes, stays the base image's own, which OpenSSL's README-FIPS.md allows. The cryptography package is built here too, because its ready-made
# wheels bring an OpenSSL of their own that no FIPS provider reaches.
FROM rust:1-trixie AS toolchain

FROM toolchain AS module
ARG OPENSSL_FIPS_VERSION=3.5.9
ADD --checksum=sha256:603f5602e2eef00d77fbd429d34dcd5822bb301757a1bc9cdb24c670f1eb859a https://github.com/openssl/openssl/releases/download/openssl-${OPENSSL_FIPS_VERSION}/openssl-${OPENSSL_FIPS_VERSION}.tar.gz /src/openssl.tar.gz
# Exactly the documented steps, no other options: another way of building it is another module.
RUN cd /src && tar -xzf openssl.tar.gz && cd openssl-${OPENSSL_FIPS_VERSION} && ./Configure enable-fips && make -j"$(nproc)" && make install_fips DESTDIR=/out \
 && install -D -m 0644 "$(find /out -name fips.so)" /fips.so && sha256sum /fips.so

FROM python:3.12-slim-trixie AS python

FROM toolchain AS wheels
COPY --from=python /usr/local/ /usr/local/
COPY requirements.txt .
RUN ldconfig && pip wheel --no-cache-dir --no-binary cryptography --wheel-dir /wheels -r requirements.txt

FROM python AS hub
WORKDIR /app
COPY --from=wheels /wheels /tmp/wheels
RUN pip install --no-cache-dir --no-index /tmp/wheels/*.whl && rm -rf /tmp/wheels
COPY --from=module /fips.so /opt/fips/fips.so
COPY deploy/fips/openssl-fips.cnf deploy/fips/entrypoint.sh /opt/fips/
ENV OPENSSL_CONF=/opt/fips/openssl-fips.cnf OPENSSL_MODULES=/opt/fips CRYPTOGRAPHY_OPENSSL_NO_LEGACY=1 AI_HUB_FIPS=1
COPY . .
USER 1000:1000
ENTRYPOINT ["/bin/sh","/opt/fips/entrypoint.sh"]
CMD ["uvicorn","server:app","--host","0.0.0.0","--port","8790","--no-access-log"]

FROM nginx:stable-trixie AS proxy
COPY --from=module /fips.so /opt/fips/fips.so
COPY deploy/fips/openssl-fips.cnf deploy/fips/entrypoint.sh /opt/fips/
ENV OPENSSL_CONF=/opt/fips/openssl-fips.cnf OPENSSL_MODULES=/opt/fips
ENTRYPOINT ["/bin/sh","/opt/fips/entrypoint.sh","/docker-entrypoint.sh"]
CMD ["nginx","-g","daemon off;"]
