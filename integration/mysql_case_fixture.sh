#!/usr/bin/env bash
set -euo pipefail
container=$(docker run --rm -d -e MYSQL_ROOT_PASSWORD=synthetic-ci-bootstrap \
  -e MYSQL_DATABASE=datavion_fixture -p 127.0.0.1::3306 mysql:8.4.13 --lower-case-table-names=1)
trap 'docker stop "$container" >/dev/null' EXIT
for attempt in {1..45}; do
  if docker exec "$container" mysqladmin ping -h 127.0.0.1 --silent >/dev/null 2>&1; then
    break
  fi
  sleep 2
done
docker exec -i -e MYSQL_PWD=synthetic-ci-bootstrap "$container" mysql -u root < integration/mysql_fixture.sql
port=$(docker inspect -f '{{(index (index .NetworkSettings.Ports "3306/tcp") 0).HostPort}}' "$container")
DV_MYSQL_TEST_PORT="$port" python -m pytest -v -s integration/test_mysql_case_mode.py
