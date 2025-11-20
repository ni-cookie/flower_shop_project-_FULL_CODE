# save as update_supplier_passwords.py
import psycopg2
from passlib.context import CryptContext
import os

# --- НАЛАШТУВАННЯ ДО БД ---
# (Використовуємо DATABASE_URL з database.py для простоти)
DATABASE_URL = "postgresql://postgres:@localhost:5432/flowerdb" 
# --------------------------

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

try:
    conn = psycopg2.connect(DATABASE_URL)
    cursor = conn.cursor()

    # --- 1. Перевіряємо, чи існує поле ---
    cursor.execute("""
        SELECT column_name 
        FROM information_schema.columns 
        WHERE table_name='suppliers' AND column_name='hashed_password';
    """)
    exists = cursor.fetchone()

    if not exists:
        print("Поле 'hashed_password' в 'suppliers' не знайдено. Будь ласка, запустіть ALTER TABLE.")
        exit()
    else:
        print("Поле 'hashed_password' в 'suppliers' існує.")

    # --- 2. Отримуємо всіх постачальників, у яких ще НЕМАЄ паролю ---
    cursor.execute("SELECT supplier_id, phone FROM suppliers WHERE hashed_password IS NULL;")
    suppliers = cursor.fetchall()

    if not suppliers:
        print("⚠️ Не знайдено постачальників без паролю — нічого оновлювати.")
    else:
        print(f"Знайдено {len(suppliers)} постачальників. Оновлюємо паролі...")

        hashed_password = pwd_context.hash("Qwerty123")

        for (sup_id, phone) in suppliers:
            cursor.execute(
                "UPDATE suppliers SET hashed_password = %s WHERE supplier_id = %s;",
                (hashed_password, sup_id)
            )
            print(f"  - Оновлено пароль для {phone} (ID: {sup_id})")

        conn.commit()
        print("✅ Усі нові постачальники отримали пароль 'Qwerty123' (захешовано).")

    cursor.close()
    conn.close()

except Exception as e:
    print(f"❌ Помилка: {e}")