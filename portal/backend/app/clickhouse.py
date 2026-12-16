"""Provision personal databases using the shared lab ClickHouse account."""
import os
import re
import json

import requests


def database_name(username):
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9._]{2,31}', username):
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


def execute_query(username, sql, env=None):
    env = os.environ if env is None else env
    database = database_name(username)
    if not sql.strip() or len(sql) > 32768:
        raise ValueError('SQL must contain between 1 and 32768 characters')
    password = env.get('CLICKHOUSE_PASSWORD', '')
    if not password:
        raise RuntimeError('ClickHouse is not configured')
    response = requests.post(
        f"http://{env.get('CLICKHOUSE_HOST', 'clickhouse')}:{int(env.get('CLICKHOUSE_PORT', '8123'))}/",
        auth=(env.get('CLICKHOUSE_USER', 'lab'), password),
        params={
            'database': database, 'default_format': 'JSON',
            'max_execution_time': 10, 'max_result_rows': 1000,
            'max_block_size': 1000, 'max_threads': 2,
            'max_result_bytes': 1048576, 'result_overflow_mode': 'break',
            'max_memory_usage': 268435456, 'wait_end_of_query': 1,
        },
        data=sql.encode('utf-8'), timeout=(5, 15), stream=True,
    )
    try:
        body = bytearray()
        for chunk in response.iter_content(chunk_size=65536):
            body.extend(chunk)
            if len(body) > 1048576:
                raise ValueError('Result too large; use LIMIT or select fewer columns')
        text = body.decode('utf-8', errors='replace')
        if response.status_code != 200:
            if response.status_code in (401, 403):
                raise RuntimeError('ClickHouse authentication failed')
            raise ValueError(text[:2000] or 'ClickHouse query failed')
        try:
            result = json.loads(text)
        except ValueError:
            result = {'text': text}
        if not (isinstance(result, dict) and isinstance(result.get('meta'), list)
                and isinstance(result.get('data'), list)
                and all(isinstance(column, dict) and isinstance(column.get('name'), str) for column in result['meta'])
                and all(isinstance(row, dict) for row in result['data'])):
            result = {'text': text}
        elif len(result['data']) > 1000:
            result['data'] = result['data'][:1000]
            result['rows'] = 1000
            result['truncated'] = True
        return {'database': database, 'result': result}
    finally:
        response.close()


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
