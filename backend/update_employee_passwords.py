# save as update_employee_passwords.py
import psycopg2
from passlib.context import CryptContext

# --- НАЛАШТУВАННЯ ДО БД ---
DB_NAME = "flowerdb"
DB_USER = "flower_user"
DB_PASS = "flower_pass"
DB_HOST = "localhost"
DB_PORT = "5432"
# --------------------------

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

try:
    # Підключення до БД
    conn = psycopg2.connect(
        dbname=DB_NAME, user=DB_USER, password=DB_PASS,
        host=DB_HOST, port=DB_PORT
    )
    cursor = conn.cursor()

    # --- 1️⃣ Перевіряємо, чи існує поле hashed_password ---
    cursor.execute("""
        SELECT column_name 
        FROM information_schema.columns 
        WHERE table_name='employees' AND column_name='hashed_password';
    """)
    exists = cursor.fetchone()

    if not exists:
        print("Поле 'hashed_password' не знайдено. Додаємо...")
        cursor.execute("ALTER TABLE employees ADD COLUMN hashed_password TEXT;")
        conn.commit()
        print("Поле 'hashed_password' успішно додано.")
    else:
        print("Поле 'hashed_password' вже існує.")

    # --- 2️⃣ Отримуємо всіх працівників ---
    cursor.execute("SELECT employee_id FROM employees;")
    employees = cursor.fetchall()

    if not employees:
        print("⚠️ Таблиця employees порожня — нічого оновлювати.")
    else:
        print(f"Знайдено {len(employees)} записів. Оновлюємо паролі...")

        # Захешуємо спільний пароль
        hashed_password = pwd_context.hash("Qwerty123")

        # Присвоюємо його всім співробітникам
        for (emp_id,) in employees:
            cursor.execute(
                "UPDATE employees SET hashed_password = %s WHERE employee_id = %s;",
                (hashed_password, emp_id)
            )

        conn.commit()
        print("✅ Усі працівники отримали пароль 'Qwerty123' (захешовано).")

    cursor.close()
    conn.close()

except Exception as e:
    print(f"❌ Помилка: {e}")
