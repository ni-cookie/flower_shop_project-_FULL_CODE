import psycopg2
import psycopg2.extras
from contextlib import contextmanager

# --- ВАШІ НАЛАШТУВАННЯ ДО БД ---
DATABASE_URL = "postgresql://postgres:@localhost:5432/flowerdb"
# Замініть 'postgres', 'your_password' і 'flowers_db' на ваші дані
# -----------------------------------

@contextmanager
def get_db_connection():
    """
    Керує підключенням до бази даних.
    Використовує RealDictCursor, щоб отримувати дані у вигляді dict (словників),
    що дуже зручно для перетворення у JSON.
    """
    conn = None
    try:
        conn = psycopg2.connect(DATABASE_URL)
        yield conn
    except Exception as e:
        print(f"Database connection error: {e}")
        raise
    finally:
        if conn:
            conn.close()

def get_db_cursor(conn):
    """Отримує курсор, який повертає dict."""
    return conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)