#!/usr/bin/env bash
set -euo pipefail
umask 077

fixture=$(mktemp -d "$RUNNER_TEMP/datavion-pg-tls.XXXXXX")
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=DatavionFixtureCA \
  -keyout "$fixture/ca.key" -out "$fixture/ca.crt"
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=UntrustedFixtureCA \
  -keyout "$fixture/untrusted.key" -out "$fixture/untrusted.crt"
openssl req -new -newkey rsa:2048 -nodes -subj /CN=catalog.fixture.invalid \
  -keyout "$fixture/server.key" -out "$fixture/server.csr"
printf '%s\n' 'subjectAltName=DNS:catalog.fixture.invalid' > "$fixture/server.ext"
openssl x509 -req -days 1 -in "$fixture/server.csr" -CA "$fixture/ca.crt" \
  -CAkey "$fixture/ca.key" -CAcreateserial -extfile "$fixture/server.ext" -out "$fixture/server.crt"

docker cp "$fixture/server.key" "$FIXTURE_CONTAINER:/var/lib/postgresql/data/server.key"
docker cp "$fixture/server.crt" "$FIXTURE_CONTAINER:/var/lib/postgresql/data/server.crt"
docker exec "$FIXTURE_CONTAINER" chown postgres:postgres /var/lib/postgresql/data/server.key /var/lib/postgresql/data/server.crt
docker exec "$FIXTURE_CONTAINER" chmod 600 /var/lib/postgresql/data/server.key
docker exec -u postgres "$FIXTURE_CONTAINER" psql -v ON_ERROR_STOP=1 -U postgres -d datavion_fixture -c "ALTER SYSTEM SET ssl = on"
docker exec -u postgres "$FIXTURE_CONTAINER" psql -v ON_ERROR_STOP=1 -U postgres -d datavion_fixture -c "SELECT pg_reload_conf()"
address=$(docker inspect --format '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$FIXTURE_CONTAINER")
test -n "$address"
{
  printf 'DV_PG_TLS_ADDRESS=%s\n' "$address"
  printf 'DV_PG_TLS_CERT=%s\n' "$fixture/ca.crt"
  printf 'DV_PG_TLS_UNTRUSTED=%s\n' "$fixture/untrusted.crt"
} >> "$GITHUB_ENV"
rm -f "$fixture/ca.key" "$fixture/untrusted.key" "$fixture/server.key"
