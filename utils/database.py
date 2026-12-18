import mysql.connector
from mysql.connector import Error as MySQLError

import config
from utils.exceptions import DatabaseError


def get_connection():
    """Open a new connection to MySQL. The settings come from .env (see config.py)."""
    try:
        connection = mysql.connector.connect(**config.DB)
        cursor = connection.cursor()
        cursor.execute("SET time_zone = %s", (config.utc_offset(),))   # NOW() = cafe time
        cursor.close()
        return connection
    except MySQLError as error:
        raise DatabaseError(f"Cannot connect to MySQL: {error}") from error


def fetch_all(sql, params=()):
    """Run a SELECT and return every row as a dictionary."""
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(sql, params)
        return cursor.fetchall()
    except MySQLError as error:
        raise DatabaseError(f"Query failed: {error}") from error
    finally:
        connection.close()


def execute(sql, params=()):
    """Run an INSERT, UPDATE or DELETE. Returns the new row's id."""
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(sql, params)
        connection.commit()
        return cursor.lastrowid
    except MySQLError as error:
        connection.rollback()
        raise DatabaseError(f"Query failed: {error}") from error
    finally:
        connection.close()