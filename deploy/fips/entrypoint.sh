#!/bin/sh
# The FIPS module's own tests and its settings file must be made on the computer it runs on, so this does it each time a container starts
# (docs/fips.md). When they fail nothing is started. The two switches are settings the module's security policy asks for; the other two it
# asks for (security checks, conditional errors) are on by default.
set -eu
dir=/tmp/aihub-fips
mkdir -p "$dir"
env -u OPENSSL_CONF openssl fipsinstall -quiet -module "$OPENSSL_MODULES/fips.so" -out "$dir/fipsmodule.cnf.new" -ems_check -no_drbg_truncated_digests
mv "$dir/fipsmodule.cnf.new" "$dir/fipsmodule.cnf"
exec "$@"
