#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT=$(cd "$(dirname "$0")" && pwd)
SYNAPSE_STARTED=false

cleanup() {
    if [[ "$SYNAPSE_STARTED" == true ]]; then
        (cd "$PROJECT_ROOT/synapse_test" && synctl stop) || true
    fi
}
trap cleanup EXIT

sudo apt install build-essential python3-dev libffi-dev \
                 sqlite3 libssl-dev libjpeg-dev libxslt1-dev \
                 python3-venv libyaml-dev -y

if [[ ! -d synapse_test/env ]]; then
	mkdir -p synapse_test
	python3 -m venv synapse_test/env
	source synapse_test/env/bin/activate
	pip install --upgrade flake8 pytest matrix-synapse .
fi
source synapse_test/env/bin/activate
cd synapse_test
python -m synapse.app.homeserver \
    --server-name localhost \
    --config-path homeserver.yaml \
    --generate-config \
    --report-stats=no


latest_yq=$(wget -qO- https://github.com/mikefarah/yq/releases/latest | grep -Eo 'v[0-9]\.[0-9]{2}\.[0-9]' | uniq)
sudo wget -qO /usr/bin/yq "https://github.com/mikefarah/yq/releases/download/$latest_yq/yq_linux_amd64" && sudo chmod +x /usr/bin/yq

# Enable server notices, account validity and room directory publication
cat << 'EOF' >> homeserver.yaml

server_notices:
  system_mxid_localpart: notices
  system_mxid_display_name: "Server Notices"
  system_mxid_avatar_url: "mxc://server.com/oumMVlgDnLYFaPVkExemNVVZ"
  room_name: "Server Notices"
rc_login:
  address:
    per_second: 0.1
    burst_count: 20
  account:
    per_second: 0.1
    burst_count: 20
  failed_attempts:
    per_second: 0.1
    burst_count: 20
account_validity:
  enabled: true
  period: 6w
  renew_at: 1w
room_list_publication_rules:
  - action: allow
EOF


synctl start
SYNAPSE_STARTED=true

# Wait for the server to start listening.
for _ in {1..60}; do
    if curl -fsS http://localhost:8008/_matrix/client/versions >/dev/null; then
        break
    fi
    sleep 1
done

# Wait for Synapse's startup background schema updates to finish before
# registering users or running tests (the profiles unique index is added by one).
pending=1
for _ in {1..180}; do
    pending=$(sqlite3 homeserver.db 'SELECT COUNT(*) FROM background_updates;')
    if [[ "$pending" -eq 0 ]]; then
        break
    fi
    sleep 1
done
if [[ "$pending" -ne 0 ]]; then
    printf 'Timed out waiting for Synapse background updates\n' >&2
    exit 1
fi

register_new_matrix_user -c homeserver.yaml -a -u admin1 -p 0123456789 http://localhost:8008
register_new_matrix_user -c homeserver.yaml --no-admin -u test1 -p 123456789 http://localhost:8008
netstat -ltp || true
wget -O - http://localhost:8008/_matrix/client/versions

login1=$(curl -s 'http://localhost:8008/_matrix/client/r0/login' --compressed \
-H 'Content-Type: application/json' --data-raw '{"type":"m.login.password",
"password":"123456789","identifier":{"type":"m.id.user","user":"test1"},
"initial_device_display_name":"Testing curl"}')
printf '%s\n' "$login1" | grep -oP '(?<="access_token":").*?(?=")' > user.token

login2=$(curl -s 'http://localhost:8008/_matrix/client/r0/login' --compressed \
-H 'Content-Type: application/json' --data-raw '{"type":"m.login.password",
"password":"0123456789","identifier":{"type":"m.id.user","user":"admin1"},
"initial_device_display_name":"Testing curl"}')
printf '%s\n' "$login2" | grep -oP '(?<="access_token":").*?(?=")' > admin.token
if [[ ! -s admin.token || ! -s user.token ]]; then
    printf 'Error in retrieving access tokens. Could there be a Synapse instance running?\n' >&2
    exit 2
fi

cd ..
pytest -v
cd synapse_test
# rm -rf synapse_test
