import psycopg2
import psycopg2.extras
from contextlib import contextmanager

# Базові налаштування (хост, база, ім'я додатку)
DB_HOST = "localhost"
DB_NAME = "flowerdb"
APP_NAME = "Flower Shop API"

# Сервісний адмін (для реєстрації нових юзерів)
ADMIN_USER = "db_admin_service"
ADMIN_PASS = "admin_secret_pass"

@contextmanager
def get_db_connection(username=None, password=None):
    """
    Створює підключення до БД.
    Якщо передано username/password — підключається як цей юзер.
    Якщо ні — підключається як сервісний адмін (db_admin_service).
    """
    conn = None
    try:
        if username and password:
            # Підключення від імені конкретного користувача
            conn = psycopg2.connect(
                host=DB_HOST,
                database=DB_NAME,
                user=username,
                password=password,
                application_name=f"{APP_NAME} (User: {username})"
            )
        else:
            # Підключення від імені адміна (для загальних запитів)
            conn = psycopg2.connect(
                host=DB_HOST,
                database=DB_NAME,
                user=ADMIN_USER,
                password=ADMIN_PASS,
                application_name=f"{APP_NAME} (User: {username})"
            )
        yield conn
    except Exception as e:
        print(f"❌ Database connection error (User: {username}): {e}")
        # Ми не робимо raise тут, щоб контекстний менеджер коректно завершився, 
        # але функція, що викликає, отримає помилку при спробі використати conn.
        # Краще "прокинути" помилку далі, щоб логіка зупинилась.
        raise e 
    finally:
        if conn:
            conn.close()

def get_db_cursor(conn):
    return conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)