#!/usr/bin/env bash
set -euo pipefail
[[ "$DV_MYSQL_TEST_PORT" =~ ^[0-9]{1,5}$ ]]
rule=(-o lo -p tcp -d 127.0.0.1 --dport "$DV_MYSQL_TEST_PORT" --syn -j DROP)
sudo iptables -I OUTPUT "${rule[@]}"
trap 'sudo iptables -D OUTPUT "${rule[@]}"' EXIT
python -m pytest -v -s integration/test_mysql_connect_timeout.py
