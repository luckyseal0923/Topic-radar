import sqlite3


def begin_review_write(connection):
    if isinstance(connection, sqlite3.Connection):
        connection.execute('BEGIN IMMEDIATE')
    else:
        # Other writers, including web reviews, must observe the same ordering.
        connection.execute('LOCK TABLE items IN SHARE ROW EXCLUSIVE MODE')
