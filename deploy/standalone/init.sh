#!/bin/sh
# One-shot setup for compose.standalone.yaml; runs as root in the Caddy image before the hub and the gateway start, on every "up".
#   (no argument)  create the web token and the first-run setup code if missing, own the data folder
#   show           print where to create your sign-in and the setup code (docker compose -f compose.standalone.yaml run --rm init show)
#   new-code       replace the setup code (it only works until your sign-in exists)
# There is no Basic login: the hub's own first-run setup, then its passkey / password + authenticator sign-in, protect the portal.
# Secrets live only in the "secrets" volume, never in the project folder.
set -eu
umask 077
S=/secrets
rand() { head -c "$1" /dev/urandom | base64 | tr -d '=+/\n'; }
new_code() {   # 20 characters from 31 easy-to-read ones (about 99 bits), shown in groups of five
	tr -dc 'ABCDEFGHJKMNPQRSTUVWXYZ23456789' </dev/urandom | head -c 20 | sed 's/.\{5\}/&-/g; s/-$//' > "$S/setup-code.new"
	echo >> "$S/setup-code.new"
	chown 1000:1000 "$S/setup-code.new"; chmod 0400 "$S/setup-code.new"   # the hub (uid 1000) reads it
	mv -f "$S/setup-code.new" "$S/setup-code"
}

P="${AI_HUB_PATH:-/ai}"
case "$P" in
	/*) ;;
	*) echo "AI_HUB_PATH must start with / (such as /ai or /tools/hub)"; exit 1 ;;
esac
if printf '%s' "$P" | grep -q '[^A-Za-z0-9/_-]' || printf '%s' "$P" | grep -q '//' || [ "${P%/}" != "$P" ]; then
	echo "AI_HUB_PATH must look like /ai or /tools/hub (letters, digits, - and _)"; exit 1
fi
case "${1:-}" in
	show)
		[ -s "$S/setup-code" ] || { echo "No setup code yet: start the stack first"; exit 1; }
		echo "Create your sign-in at ${AI_HUB_ORIGIN:-https://YOUR-DOMAIN}$P/ with this setup code:"
		echo "  $(cat "$S/setup-code")"
		echo "The code only works until your sign-in exists. After that, just sign in."
		exit 0
		;;
	new-code)
		new_code; echo "New setup code: $(cat "$S/setup-code")"; exit 0
		;;
esac

[ -s "$S/web-token" ] || rand 48 > "$S/web-token"
chown 1000:1000 "$S/web-token"; chmod 0400 "$S/web-token"
[ -s "$S/setup-code" ] || new_code
chown 1000:1000 /data
echo "init: secrets ready. Show the setup code with: docker compose -f compose.standalone.yaml run --rm init show"
