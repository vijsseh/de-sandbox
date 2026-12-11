"""Provision personal databases using the shared lab ClickHouse account."""
import os
import re

import requests


def database_name(username):
    if not re.fullmatch(r'[a-z][a-z0-9]{0,31}', username):
        raise ValueError('Invalid ClickHouse student username')
    return 'student_' + username


def ensure_database(username, env=None):
    env = os.environ if env is None else env
    database = database_name(username)
    password = env.get('CLICKHOUSE_PASSWORD', '')
    if not password:
        raise ValueError('CLICKHOUSE_PASSWORD is required')
    host = env.get('CLICKHOUSE_HOST', 'clickhouse')
    port = int(env.get('CLICKHOUSE_PORT', '8123'))
    response = requests.post(
        f'http://{host}:{port}/',
        auth=(env.get('CLICKHOUSE_USER', 'lab'), password),
        data=f'CREATE DATABASE IF NOT EXISTS `{database}`',
        timeout=10,
    )
    response.raise_for_status()


def main():
    from sqlalchemy import select
    from .db import Student, build_database

    session_factory = build_database(os.environ['DATABASE_URL'])
    with session_factory() as session:
        usernames = session.scalars(select(Student.username)).all()
    for username in usernames:
        ensure_database(username)
    print(f'ClickHouse databases ready for {len(usernames)} existing students')


if __name__ == '__main__':
    main()
