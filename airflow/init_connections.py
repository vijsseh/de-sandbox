"""Create the lab S3 connection without overwriting existing UI settings."""
import json
import os


def required(env, name):
    value = env.get(name, '')
    if not value:
        raise ValueError(f'{name} is required to create the Airflow connection')
    return value


def ensure_connections(session, connection_cls, env):
    conn_id = 'selectel_s3'
    if session.query(connection_cls).filter_by(conn_id=conn_id).first() is not None:
        print(f'Connection {conn_id} already exists; unchanged')
        return
    connection = connection_cls(
        conn_id=conn_id,
        conn_type='aws',
        login=required(env, 'S3_ACCESS_KEY'),
        password=required(env, 'S3_SECRET_KEY'),
        extra=json.dumps({
            'endpoint_url': required(env, 'S3_ENDPOINT'),
            'region_name': env.get('S3_REGION') or 'ru-1',
            'config_kwargs': {'s3': {'addressing_style':
                'path' if env.get('S3_PATH_STYLE', 'false').lower() == 'true' else 'virtual'}},
        }),
    )
    session.add(connection)
    print(f'Creating connection {conn_id}')


def ensure_clickhouse_connection(session, connection_cls, env):
    conn_id = 'clickhouse_default'
    if session.query(connection_cls).filter_by(conn_id=conn_id).first() is not None:
        print(f'Connection {conn_id} already exists; unchanged')
        return
    session.add(connection_cls(
        conn_id=conn_id, conn_type='http',
        host='http://' + env.get('CLICKHOUSE_HOST', 'clickhouse'),
        port=int(env.get('CLICKHOUSE_PORT', '8123')),
        login=env.get('CLICKHOUSE_USER', 'lab'),
        password=required(env, 'CLICKHOUSE_PASSWORD'),
    ))
    print(f'Creating connection {conn_id}')


def main():
    from airflow.models.connection import Connection
    from airflow.utils.session import create_session

    with create_session() as session:
        ensure_connections(session, Connection, os.environ)
        ensure_clickhouse_connection(session, Connection, os.environ)


if __name__ == '__main__':
    main()
