from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.middleware.cors import CORSMiddleware
from typing import List, Optional
import psycopg2
from psycopg2 import sql 
from datetime import date # Добавлено
import json

import auth
import models
from database import get_db_connection, get_db_cursor
import time

app = FastAPI(title="Flower Shop API")

# --- CORS (без змін) ---
origins = [
    "http://localhost", "http://localhost:8000",
    "http://127.0.0.1:8000", "http://127.0.0.1:5500", "null",
]
app.add_middleware(
    CORSMiddleware, allow_origins=origins, allow_credentials=True, 
    allow_methods=["*"], allow_headers=["*"],
)

# # === АУТЕНТИФІКАЦІЯ та ПУБЛІЧНІ (без змін) ===
# @app.post("/token", response_model=models.Token)
# async def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends()):
#     user = auth.get_user_from_db(form_data.username)
#     if not user or not auth.verify_password(form_data.password, user.hashed_password):
#         raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect username or password", {"WWW-Authenticate": "Bearer"})
#     token_data = {"sub": user.username, "role": user.role}
#     access_token = auth.create_access_token(data=token_data)
#     return {"access_token": access_token, "token_type": "bearer"}

# Функція-помічник для створення юзера в БД Postgres
def create_postgres_user(cursor, username, password, role_group, is_manager=False):
    """Створює фізичного користувача в БД Postgres."""
    
    if is_manager:
        # Если это менеджер, даем ему CREATEROLE
        # SQL: CREATE USER "..." WITH PASSWORD '...' CREATEROLE IN ROLE manager_role;
        cursor.execute(sql.SQL("CREATE USER {} WITH PASSWORD %s CREATEROLE IN ROLE {};").format(
            sql.Identifier(username),
            sql.Identifier(role_group)
        ), (password,))
        
        # Даем право управлять ролями (чтобы он мог назначать/снимать роли)
        # GRANT manager_role TO "..." WITH ADMIN OPTION;
        cursor.execute(sql.SQL("GRANT {} TO {} WITH ADMIN OPTION;").format(
            sql.Identifier(role_group),
            sql.Identifier(username)
        ))
    else:
        # Обычный пользователь
        cursor.execute(sql.SQL("CREATE USER {} WITH PASSWORD %s IN ROLE {};").format(
            sql.Identifier(username),
            sql.Identifier(role_group)
        ), (password,))

    # Всем даем право подключаться
    cursor.execute(sql.SQL("GRANT CONNECT ON DATABASE flowerdb TO {};").format(
        sql.Identifier(username)
    ))

@app.get("/users/me", response_model=models.User)
async def read_users_me(current_user: models.UserInDB = Depends(auth.get_current_user)):
    return current_user

@app.post("/token", response_model=models.Token)
async def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends()):
    # 1. Пробуємо підключитися до БД як цей юзер
    if not auth.verify_db_login(form_data.username, form_data.password):
         raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid DB credentials")

    # 2. Отримуємо роль (з таблиці, щоб знати хто це)
    # Підключаємось як адмін, щоб просто прочитати роль
    user = auth.get_user_from_db(form_data.username) 
    
    # 3. Створюємо токен, вшиваючи туди пароль
    token_data = {
        "sub": user.username, 
        "role": user.role,
        "db_password": form_data.password # УВАГА: В реальному проді це ризик, але для курсача ОК
    }
    access_token = auth.create_access_token(data=token_data)
    return {"access_token": access_token, "token_type": "bearer"}

@app.get("/flowers", response_model=List[models.Flower])
def get_all_flowers(in_stock: Optional[bool] = None):
    query = "SELECT * FROM flowers"
    if in_stock is not None:
        query += " WHERE quantity > 0" if in_stock else " WHERE quantity = 0"
    query += " ORDER BY name"
    try:
        with get_db_connection(username="guest_web_user", password="guest123") as conn:
            with get_db_cursor(conn) as cursor:
                cursor.execute(query)
                return cursor.fetchall()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database error: {e}")

@app.get("/orders/track/{order_id}", response_model=models.OrderDetails)
def track_order(order_id: int):
    """
    (Публічний) Отримує повну інформацію про замовлення.
    Оновлено для роботи з order_items.
    """
    query = """
        SELECT 
            o.order_id, o.order_date, o.status, 
            COALESCE(SUM(oi.quantity * oi.price), 0) as total_price,
            c.name as customer_name, c.phone as customer_phone, c.address as customer_address, 
            STRING_AGG(f.name || ' (x' || oi.quantity || ')', ', ') as items_summary,
            d.status as delivery_status,
            e.name as courier_name
        FROM orders o 
        JOIN customers c ON o.customer_id = c.customer_id 
        LEFT JOIN order_items oi ON o.order_id = oi.order_id
        LEFT JOIN flowers f ON oi.flower_id = f.flower_id
        LEFT JOIN delivery d ON o.order_id = d.order_id
        LEFT JOIN employees e ON d.employee_id = e.employee_id
        WHERE o.order_id = %s
        GROUP BY o.order_id, c.customer_id, d.delivery_id, e.employee_id;
    """
    try:
        with get_db_connection(username="guest_web_user", password="guest123") as conn:
            with get_db_cursor(conn) as cursor:
                cursor.execute(query, (order_id,))
                order_details = cursor.fetchone()
                if not order_details:
                    raise HTTPException(status_code=404, detail="Замовлення не знайдено")
                return order_details
    except Exception as e:
        if isinstance(e, HTTPException):
            raise e
        raise HTTPException(status_code=500, detail=f"Database error: {e}")

# === РОЛЬ: ФЛОРИСТ + МЕНЕДЖЕР ===

# Флористи бачать 'pending' замовлення
# @app.get("/orders/pending", response_model=List[models.OrderDetails])
# def get_pending_orders(current_user: models.UserInDB = Depends(auth.get_current_manager_or_florist)):
#     """Отримує замовлення, які очікують на обробку флористом (status 'pending')."""
#     query = "SELECT o.order_id, o.order_date, o.status, o.quantity, o.price, c.name as customer_name, c.phone as customer_phone, c.address as customer_address, f.name as flower_name FROM orders o JOIN customers c ON o.customer_id = c.customer_id JOIN flowers f ON o.flower_id = f.flower_id WHERE o.status = 'pending' ORDER BY o.order_date;"
#     try:
#         with get_db_connection() as conn:
#             with get_db_cursor(conn) as cursor:
#                 cursor.execute(query)
#                 return cursor.fetchall()
#     except Exception as e:
#         raise HTTPException(status_code=500, detail=f"Database error: {e}")

@app.get("/orders/florist-tasks", response_model=List[models.OrderDetails])
def get_florist_tasks(current_user: models.UserInDB = Depends(auth.get_current_manager_or_florist)):
    """Отримує замовлення, над якими флорист повинен працювати."""
    query = """
        SELECT 
            o.order_id, o.order_date, o.status, 
            COALESCE(SUM(oi.quantity * oi.price), 0) as total_price,
            c.name as customer_name, c.phone as customer_phone, c.address as customer_address, 
            STRING_AGG(f.name || ' (x' || oi.quantity || ')', ', ') as items_summary
        FROM orders o 
        JOIN customers c ON o.customer_id = c.customer_id 
        LEFT JOIN order_items oi ON o.order_id = oi.order_id
        LEFT JOIN flowers f ON oi.flower_id = f.flower_id 
        WHERE o.status IN ('pending', 'in_progress') 
        GROUP BY o.order_id, c.customer_id
        ORDER BY o.order_date;
    """
    try:
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                cursor.execute(query)
                return cursor.fetchall()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database error: {e}")

@app.get("/planting", response_model=List[models.Planting])
def get_all_planting(current_user: models.UserInDB = Depends(auth.get_current_manager_or_florist)):
    query = "SELECT p.*, f.name as flower_name FROM planting p LEFT JOIN flowers f ON p.flower_id = f.flower_id ORDER BY p.planting_date DESC;"
    try:
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                cursor.execute(query)
                return cursor.fetchall()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database error: {e}")

@app.patch("/planting/{planting_id}/status", response_model=models.Planting)
def update_planting_status(
    planting_id: int, 
    update_data: models.PlantingStatusUpdate, 
    current_user: models.UserInDB = Depends(auth.get_current_manager_or_florist)
):
    try:
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                query = "UPDATE planting SET status = %(status)s WHERE planting_id = %(planting_id)s RETURNING *;"
                params = {"status": update_data.status, "planting_id": planting_id}
                
                cursor.execute(query, params)
                updated = cursor.fetchone()
                if not updated: raise HTTPException(status_code=404, detail="Planting not found")
                conn.commit()
                
                cursor.execute("SELECT name FROM flowers WHERE flower_id = %s", (updated['flower_id'],))
                flower = cursor.fetchone()
                updated['flower_name'] = flower['name'] if flower else 'N/A'
                return updated
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=f"Database error: {e}")

# === РОЛЬ: КУР'ЄР + МЕНЕДЖЕР (без змін) ===
@app.get("/delivery/my", response_model=List[models.DeliveryTask])
def get_my_delivery_tasks(current_user: models.UserInDB = Depends(auth.get_current_courier)):
    query = """
        SELECT 
            d.delivery_id, d.order_id, d.delivery_date, d.status, 
            c.name as customer_name, c.address as customer_address, c.phone as customer_phone, 
            e.name as courier_name,
            COALESCE(SUM(oi.quantity * oi.price), 0) as total_price,
            STRING_AGG(f.name || ' (x' || oi.quantity || ')', ', ') as items_summary
        FROM delivery d 
        JOIN orders o ON d.order_id = o.order_id 
        JOIN customers c ON o.customer_id = c.customer_id 
        LEFT JOIN employees e ON d.employee_id = e.employee_id 
        LEFT JOIN order_items oi ON o.order_id = oi.order_id
        LEFT JOIN flowers f ON oi.flower_id = f.flower_id
        WHERE d.employee_id = %s AND d.status = 'in_transit' 
        GROUP BY d.delivery_id, c.customer_id, e.employee_id
        ORDER BY d.delivery_date;
    """
    try:
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                cursor.execute(query, (current_user.employee_id,))
                return cursor.fetchall()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database error: {e}")

# backend/main.py

@app.patch("/delivery/{delivery_id}/status", response_model=models.DeliveryTask)
def update_my_delivery_status(
    delivery_id: int, 
    update_data: models.DeliveryStatusUpdate, 
    current_user: models.UserInDB = Depends(auth.get_current_courier)
):
    try:
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                # 1. Пробуем обновить статус доставки
                # Если сработает триггер (букет не готов), тут вылетит ошибка
                query = """
                    UPDATE delivery 
                    SET status = %(status)s 
                    WHERE delivery_id = %(delivery_id)s AND employee_id = %(employee_id)s 
                    RETURNING *;
                """
                params = {
                    "status": update_data.status, 
                    "delivery_id": delivery_id, 
                    "employee_id": current_user.employee_id
                }
                
                cursor.execute(query, params)
                updated_delivery = cursor.fetchone()
                
                if not updated_delivery:
                    raise HTTPException(status_code=404, detail="Task not found or not assigned")
                
                # Примечание: Мы больше НЕ обновляем orders.status на 'completed',
                # так как по вашей логике это уже должен был сделать Флорист.
                # Если нужно обновлять на 'cancelled' при неудаче - можно оставить условие:
                if update_data.status == 'failed':
                     cursor.execute("UPDATE orders SET status = 'cancelled' WHERE order_id = %s", (updated_delivery['order_id'],))

                conn.commit()

                # 2. Возвращаем расширенные данные для фронтенда
                cursor.execute("""
                    SELECT c.name as customer_name, c.address as customer_address, 
                           c.phone as customer_phone, e.name as courier_name 
                    FROM orders o 
                    JOIN customers c ON o.customer_id = c.customer_id 
                    LEFT JOIN delivery d ON o.order_id = d.order_id 
                    LEFT JOIN employees e ON d.employee_id = e.employee_id 
                    WHERE o.order_id = %s
                """, (updated_delivery['order_id'],))
                
                return {**updated_delivery, **cursor.fetchone()}

    except psycopg2.Error as e:
        error_msg = str(e)
        # Ищем ключевую фразу из SQL ошибки
        if "Помилка доставки" in error_msg: 
             # Выводим пользователю понятное сообщение
            raise HTTPException(status_code=400, detail="Неможливо завершити доставку: Букет ще не зібраний або замовлення скасовано!")
        
        raise HTTPException(status_code=500, detail=f"Database error: {e}")
    
# ===============================================
# === ЕНДПОІНТИ ТІЛЬКИ ДЛЯ МЕНЕДЖЕРА
# ===============================================

# --- CRUD: Клієнти (без змін) ---
@app.get("/customers", response_model=List[models.Customer])
def get_all_customers(current_user: models.UserInDB = Depends(auth.get_current_manager)):
    try: 
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                cursor.execute("SELECT * FROM customers ORDER BY name")
                return cursor.fetchall()
    except Exception as e: raise HTTPException(status_code=500, detail=f"Database error: {e}")

@app.post("/customers", response_model=models.Customer)
def create_customer(customer_data: models.CustomerCreate, current_user: models.UserInDB = Depends(auth.get_current_manager)):
    query = "INSERT INTO customers (name, phone, email, address) VALUES (%s, %s, %s, %s) RETURNING *;"
    try:
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                cursor.execute(query, (customer_data.name, customer_data.phone, customer_data.email, customer_data.address))
                new_customer = cursor.fetchone()
                conn.commit()
                return new_customer
    except Exception as e: raise HTTPException(status_code=500, detail=f"Database error: {e}")

@app.delete("/customers/{customer_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_customer(customer_id: int, current_user: models.UserInDB = Depends(auth.get_current_manager)):
    try:
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                cursor.execute("DELETE FROM delivery WHERE order_id IN (SELECT order_id FROM orders WHERE customer_id = %s)", (customer_id,))
                cursor.execute("DELETE FROM orders WHERE customer_id = %s", (customer_id,))
                cursor.execute("DELETE FROM customers WHERE customer_id = %s", (customer_id,))
                conn.commit()
                return
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=f"Database error: {e.pgerror}")

# --- CRUD: Замовлення (ОНОВЛЕНО) ---
@app.get("/orders", response_model=List[models.OrderDetails])
def get_all_orders(status: Optional[str] = None, current_user: models.UserInDB = Depends(auth.get_current_manager)):
    # Використовуємо STRING_AGG для об'єднання назв квітів і SUM для ціни
    query = sql.SQL("""
        SELECT 
            o.order_id, 
            o.order_date, 
            o.status, 
            COALESCE(SUM(oi.quantity * oi.price), 0) as total_price,
            c.name as customer_name, 
            c.phone as customer_phone, 
            c.address as customer_address, 
            STRING_AGG(f.name || ' (x' || oi.quantity || ')', ', ') as items_summary,
            d.status as delivery_status, 
            e_courier.name as courier_name 
        FROM orders o 
        JOIN customers c ON o.customer_id = c.customer_id 
        LEFT JOIN order_items oi ON o.order_id = oi.order_id
        LEFT JOIN flowers f ON oi.flower_id = f.flower_id 
        LEFT JOIN delivery d ON o.order_id = d.order_id 
        LEFT JOIN employees e_courier ON d.employee_id = e_courier.employee_id 
        {where_clause} 
        GROUP BY o.order_id, c.customer_id, d.delivery_id, e_courier.employee_id
        ORDER BY o.order_date DESC;
    """)
    
    valid_statuses = ['pending', 'completed', 'cancelled', 'in_progress', 'failed']
    where_clause = sql.SQL("")
    params = []
    if status and status in valid_statuses:
        where_clause = sql.SQL("WHERE o.status = %s")
        params = [status]
    
    # try:
    #     with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
    #         with get_db_cursor(conn) as cursor:
    #             cursor.execute(query.format(where_clause=where_clause), params)
    #             return cursor.fetchall()
    # except Exception as e: raise HTTPException(status_code=500, detail=f"Database error: {e}")
    try:
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            
            # === ДОДАЙТЕ ЦЮ ПАУЗУ ===
            print(f"⏳ DEMO: З'єднання тримається відкритим для {current_user.username}...")
            time.sleep(1)  # Чекаємо 10 секунд перед виконанням
            # ========================

            with get_db_cursor(conn) as cursor:
                cursor.execute(query.format(where_clause=where_clause), params)
                return cursor.fetchall()
    except Exception as e: 
        raise HTTPException(status_code=500, detail=f"Database error: {e}")

@app.post("/orders")
def create_new_order_procedure(
    order_data: models.OrderCreate,
    current_user: models.UserInDB = Depends(auth.get_current_manager)
):
    """(Менеджер) Створює нове замовлення через оновлену процедуру CreateOrder (з JSON)."""
    try:
        # Перетворюємо Pydantic моделі в список словників
        items_list = [item.dict() for item in order_data.items]
        # Серіалізуємо в JSON-рядок
        items_json = json.dumps(items_list)

        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                cursor.execute(
                    "CALL CreateOrder(%s, %s);",
                    (order_data.customer_id, items_json)
                )
                conn.commit()
                return {"message": "Order created successfully"}
    except psycopg2.Error as e:
        try: conn.rollback()
        except Exception: pass
        if "Недостатньо квітів" in str(e.pgerror) or "Квітку з ID" in str(e.pgerror):
            raise HTTPException(status_code=400, detail=f"Помилка БД: {e.pgerror}")
        raise HTTPException(status_code=500, detail=f"Database error: {e}")

# (НОВИЙ ЕНДПОІНТ) для Запиту 1: Ручне створення замовлення
@app.post("/orders/manual", response_model=models.Order)
def create_new_order_manual(
    order_data: models.OrderManualCreate,
    current_user: models.UserInDB = Depends(auth.get_current_manager)
):
    """(Менеджер) Створює нове замовлення "звичайним способом" (пряма вставка).
    Тригери БД trg_check_flower_availability і trg_decrease_flower_quantity будуть викликані.
    """
    query = """
        INSERT INTO orders (customer_id, flower_id, quantity, price, order_date, status)
        VALUES (%(customer_id)s, %(flower_id)s, %(quantity)s, %(price)s, %(order_date)s, %(status)s)
        RETURNING *;
    """
    try:
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                cursor.execute(query, order_data.dict())
                new_order = cursor.fetchone()
                conn.commit()
                return new_order
    except psycopg2.Error as e:
        try: conn.rollback()
        except Exception: pass
        # Обробляємо помилку від тригера trg_check_flower_availability
        if "Недостатньо квітів на складі" in str(e.pgerror):
            raise HTTPException(status_code=400, detail=f"Помилка тригера: {e.pgerror}")
        raise HTTPException(status_code=500, detail=f"Database error: {e.pgerror}")


@app.patch("/orders/{order_id}/status", response_model=models.OrderDetails)
def update_order_status(
    order_id: int,
    update_data: models.OrderStatusUpdate,
    current_user: models.UserInDB = Depends(auth.get_current_manager_or_florist)
):
    """
    Оновлює статус замовлення.
    - Менеджер: може встановити будь-який статус.
    - Флорист: працює за схемою 'pending' -> 'completed' або 'cancelled'.
    """
    new_status = update_data.status
    
    try:
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                
                # Отримуємо поточний статус
                cursor.execute("SELECT status FROM orders WHERE order_id = %s", (order_id,))
                current = cursor.fetchone()
                if not current:
                    raise HTTPException(status_code=404, detail="Order not found")
                current_status = current['status']

                # ЛОГІКА ДЛЯ ФЛОРИСТА
                if current_user.role == 'florist':
                    # 1. Флорист може брати в роботу тільки нові ('pending') замовлення
                    if current_status != 'pending':
                        raise HTTPException(
                            status_code=400, 
                            detail=f"Флорист може обробляти тільки замовлення зі статусом 'pending'."
                        )
                    
                    # 2. Флорист може переводити їх тільки в 'completed' або 'cancelled'
                    if new_status not in ['completed', 'cancelled']:
                         raise HTTPException(
                            status_code=400, 
                            detail=f"Флорист може встановити тільки статус 'completed' (Виконати) або 'cancelled' (Провалити)."
                        )
                
                # Оновлюємо статус
                query = "UPDATE orders SET status = %(status)s WHERE order_id = %(order_id)s RETURNING *;"
                params = {"status": new_status, "order_id": order_id}
                
                cursor.execute(query, params)
                updated = cursor.fetchone()
                conn.commit()
                
                # Повертаємо оновлені дані для фронтенду
                # (Використовуємо запит з агрегацією, щоб повернути склад замовлення)
                cursor.execute(sql.SQL("""
                    SELECT 
                        o.order_id, o.order_date, o.status, 
                        COALESCE(SUM(oi.quantity * oi.price), 0) as total_price,
                        c.name as customer_name, c.phone as customer_phone, c.address as customer_address, 
                        STRING_AGG(f.name || ' (x' || oi.quantity || ')', ', ') as items_summary
                    FROM orders o 
                    JOIN customers c ON o.customer_id = c.customer_id 
                    LEFT JOIN order_items oi ON o.order_id = oi.order_id
                    LEFT JOIN flowers f ON oi.flower_id = f.flower_id 
                    WHERE o.order_id = %s
                    GROUP BY o.order_id, c.customer_id
                """), (order_id,))
                
                return cursor.fetchone()
                
    except psycopg2.Error as e:
        try: conn.rollback()
        except Exception: pass
        raise HTTPException(status_code=500, detail=f"Database error: {e.pgerror}")
    except Exception as e:
        if isinstance(e, HTTPException):
            raise e
        raise HTTPException(status_code=500, detail=f"An error occurred: {e}")


@app.delete("/orders/{order_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_order(order_id: int, current_user: models.UserInDB = Depends(auth.get_current_manager)):
    try:
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                cursor.execute("DELETE FROM delivery WHERE order_id = %s", (order_id,))
                cursor.execute("DELETE FROM orders WHERE order_id = %s", (order_id,))
                conn.commit()
                return
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=f"Database error: {e.pgerror}")

# --- CRUD: Поставки (без змін) ---
@app.get("/supply-orders", response_model=List[models.SupplyOrder])
def get_supply_orders(status: Optional[str] = None, current_user: models.UserInDB = Depends(auth.get_current_manager)):
    query = sql.SQL("SELECT so.*, s.name as supplier_name, f.name as flower_name FROM supply_orders so LEFT JOIN suppliers s ON so.supplier_id = s.supplier_id LEFT JOIN flowers f ON so.flower_id = f.flower_id {where_clause} ORDER BY so.order_date DESC;")
    where_clause = sql.SQL("WHERE so.delivery_date > CURRENT_DATE") if status == "pending" else (sql.SQL("WHERE so.delivery_date <= CURRENT_DATE") if status == "delivered" else sql.SQL(""))
    try:
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                cursor.execute(query.format(where_clause=where_clause))
                return cursor.fetchall()
    except Exception as e: raise HTTPException(status_code=500, detail=f"Database error: {e}")

@app.post("/supply-orders", response_model=models.SupplyOrder)
def create_supply_order(data: models.SupplyOrderCreate, current_user: models.UserInDB = Depends(auth.get_current_manager)):
    query = "INSERT INTO supply_orders (supplier_id, flower_id, quantity, price, order_date, delivery_date) VALUES (%s, %s, %s, %s, %s, %s) RETURNING *;"
    try:
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                cursor.execute(query, (data.supplier_id, data.flower_id, data.quantity, data.price, data.order_date, data.delivery_date))
                new_so = cursor.fetchone()
                conn.commit()
                return new_so
    except Exception as e: raise HTTPException(status_code=500, detail=f"Database error: {e.pgerror}")

@app.delete("/supply-orders/{order_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_supply_order(order_id: int, current_user: models.UserInDB = Depends(auth.get_current_manager)):
    try:
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                cursor.execute("DELETE FROM supply_orders WHERE order_id = %s", (order_id,))
                conn.commit()
                return
    except Exception as e: raise HTTPException(status_code=500, detail=f"Database error: {e.pgerror}")

# ... (після DELETE /supply-orders/{order_id})

# (НОВИЙ ЕНДПОІНТ)
@app.post("/supply-orders-supplier", response_model=models.SupplyOrder)
def create_supply_order_by_supplier(
    data: models.SupplyOrderCreate, 
    current_user: models.UserInDB = Depends(auth.get_current_supplier_or_manager)
):
    """
    (Постачальник або Менеджер) Створює нове замовлення на поставку.
    Постачальники можуть створювати замовлення тільки для себе.
    """
    
    # (НОВА ПЕРЕВІРКА) Захист, щоб постачальник не міг створити замовлення від імені іншого
    if current_user.role == 'supplier' and data.supplier_id != current_user.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, 
            detail="You can only create supply orders for your own supplier ID."
        )

    # Та сама логіка, що й у менеджера
    query = "INSERT INTO supply_orders (supplier_id, flower_id, quantity, price, order_date, delivery_date) VALUES (%s, %s, %s, %s, %s, %s) RETURNING *;"
    try:
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                cursor.execute(query, (data.supplier_id, data.flower_id, data.quantity, data.price, data.order_date, data.delivery_date))
                new_so = cursor.fetchone()
                conn.commit()
                # Додаємо імена для коректного відображення (як у менеджерському GET)
                cursor.execute("SELECT name FROM suppliers WHERE supplier_id = %s", (new_so['supplier_id'],))
                new_so['supplier_name'] = (cursor.fetchone() or {}).get('name')
                cursor.execute("SELECT name FROM flowers WHERE flower_id = %s", (new_so['flower_id'],))
                new_so['flower_name'] = (cursor.fetchone() or {}).get('name')
                return new_so
    except Exception as e: 
        conn.rollback()
        raise HTTPException(status_code=500, detail=f"Database error: {e.pgerror}")

# --- CRUD: Доставки (без змін) ---
@app.get("/delivery/all", response_model=List[models.DeliveryTask])
def get_all_delivery_tasks(status: Optional[str] = None, current_user: models.UserInDB = Depends(auth.get_current_manager)):
    # ДОДАНО: d.employee_id (щоб знати ID кур'єра) та o.order_date (щоб знати мінімальну дату)
    query = sql.SQL("""
        SELECT 
            d.delivery_id, 
            d.order_id, 
            d.employee_id, 
            d.delivery_date, 
            d.status, 
            o.order_date, 
            c.name as customer_name, 
            c.address as customer_address, 
            c.phone as customer_phone, 
            e.name as courier_name 
        FROM delivery d 
        JOIN orders o ON d.order_id = o.order_id 
        JOIN customers c ON o.customer_id = c.customer_id 
        LEFT JOIN employees e ON d.employee_id = e.employee_id 
        {where_clause} 
        ORDER BY d.delivery_date DESC;
    """)
    
    where_clause = sql.SQL("WHERE d.status = %s") if status else sql.SQL("")
    params = [status] if status else []
    
    try:
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                cursor.execute(query.format(where_clause=where_clause), params)
                return cursor.fetchall()
    except Exception as e: 
        raise HTTPException(status_code=500, detail=f"Database error: {e}")

@app.post("/delivery", response_model=models.DeliveryTask)
def create_delivery(
    data: models.DeliveryCreate,
    current_user: models.UserInDB = Depends(auth.get_current_manager)
):
    """(Менеджер) Створює нову доставку (призначає кур'єра)."""
    try:
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                cursor.execute("SELECT role FROM employees WHERE employee_id = %s", (data.employee_id,))
                employee = cursor.fetchone()
                if not employee:
                    raise HTTPException(status_code=404, detail="Employee not found")
                if employee['role'] != 'courier':
                    raise HTTPException(status_code=400, detail="This employee is not a courier")
                
                cursor.execute("SELECT order_date FROM orders WHERE order_id = %s", (data.order_id,))
                order = cursor.fetchone()
                if not order:
                    raise HTTPException(status_code=404, detail="Order not found")
                
                # 2. ПЕРЕВІРКА: Дата доставки не може бути раніше дати замовлення
                if data.delivery_date < order['order_date']:
                    raise HTTPException(status_code=400, detail="Дата доставки не може бути раніше дати замовлення!")
                
                cursor.execute("SELECT 1 FROM delivery WHERE order_id = %s", (data.order_id,))
                if cursor.fetchone():
                    raise HTTPException(status_code=400, detail="Delivery for this order already exists. Use PUT to update.")

                query = "INSERT INTO delivery (order_id, employee_id, delivery_date, status) VALUES (%(order_id)s, %(employee_id)s, %(delivery_date)s, %(status)s) RETURNING *;"
                params = data.dict()
                
                cursor.execute(query, params)
                new_delivery = cursor.fetchone()
                conn.commit()

                cursor.execute("SELECT c.name as customer_name, c.address as customer_address, c.phone as customer_phone, e.name as courier_name FROM orders o JOIN customers c ON o.customer_id = c.customer_id LEFT JOIN delivery d ON o.order_id = d.order_id LEFT JOIN employees e ON d.employee_id = e.employee_id WHERE o.order_id = %s", (new_delivery['order_id'],))
                extra_data = cursor.fetchone()
                return {**new_delivery, **extra_data}
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=f"Database error: {e}")

@app.put("/delivery/{delivery_id}", response_model=models.DeliveryTask)
def update_delivery(
    delivery_id: int,
    data: models.DeliveryUpdate,
    current_user: models.UserInDB = Depends(auth.get_current_manager)
):
    """(Менеджер) Оновлює будь-яку доставку."""
    try:
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                update_fields = data.dict(exclude_unset=True)
                if not update_fields:
                    raise HTTPException(status_code=400, detail="No fields to update")

                query = sql.SQL("UPDATE delivery SET {fields} WHERE delivery_id = %(delivery_id)s RETURNING *;").format(
                    fields=sql.SQL(', ').join(
                        sql.Composed([sql.Identifier(k), sql.SQL(" = "), sql.Placeholder(k)])
                        for k in update_fields.keys()
                    )
                )
                params = {**update_fields, "delivery_id": delivery_id}
                
                cursor.execute(query, params)
                updated = cursor.fetchone()
                if not updated:
                    raise HTTPException(status_code=404, detail="Delivery not found")

                if 'status' in update_fields:
                    order_status = 'completed' if update_fields['status'] == 'delivered' else 'cancelled'
                    cursor.execute("UPDATE orders SET status = %s WHERE order_id = %s", (order_status, updated['order_id']))

                conn.commit()
                
                cursor.execute("SELECT c.name as customer_name, c.address as customer_address, c.phone as customer_phone, e.name as courier_name FROM orders o JOIN customers c ON o.customer_id = c.customer_id LEFT JOIN delivery d ON o.order_id = d.order_id LEFT JOIN employees e ON d.employee_id = e.employee_id WHERE o.order_id = %s", (updated['order_id'],))
                extra_data = cursor.fetchone()
                return {**updated, **extra_data}
                
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=f"Database error: {e}")

@app.delete("/delivery/{delivery_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_delivery(
    delivery_id: int,
    current_user: models.UserInDB = Depends(auth.get_current_manager)
):
    """(Менеджер) Видаляє доставку."""
    try:
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                cursor.execute("DELETE FROM delivery WHERE delivery_id = %s", (delivery_id,))
                conn.commit()
                return
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=f"Database error: {e.pgerror}")

# --- CRUD: Посадки (без змін) ---
@app.post("/planting", response_model=models.Planting)
def create_planting(planting_data: models.PlantingCreate, current_user: models.UserInDB = Depends(auth.get_current_manager)):
    query = "INSERT INTO planting (flower_id, quantity, method, planting_date, expected_cut_date, status) VALUES (%s, %s, %s, %s, %s, %s) RETURNING *;"
    try:
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                cursor.execute(query, (planting_data.flower_id, planting_data.quantity, planting_data.method, planting_data.planting_date, planting_data.expected_cut_date, planting_data.status))
                new_planting = cursor.fetchone()
                conn.commit()
                cursor.execute("SELECT name FROM flowers WHERE flower_id = %s", (new_planting['flower_id'],))
                flower = cursor.fetchone()
                new_planting['flower_name'] = flower['name'] if flower else 'N/A'
                return new_planting
    except Exception as e: raise HTTPException(status_code=500, detail=f"Database error: {e}")

# --- Звіти (без змін) ---
@app.get("/reports/popular-flowers", response_model=List[models.PopularFlower])
def get_popular_flowers(current_user: models.UserInDB = Depends(auth.get_current_manager)):
    try: 
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                cursor.execute("SELECT * FROM PopularFlowers") #
                return cursor.fetchall()
    except Exception as e: raise HTTPException(status_code=500, detail=f"Database error: {e}")

@app.get("/reports/monthly-stats", response_model=List[models.MonthlySalesStats])
def get_monthly_stats(current_user: models.UserInDB = Depends(auth.get_current_manager)):
    try: 
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                cursor.execute("SELECT * FROM MonthlySalesStats ORDER BY month, total_sales DESC") #
                return cursor.fetchall()
    except Exception as e: raise HTTPException(status_code=500, detail=f"Database error: {e}")

@app.get("/reports/top-5-customers", response_model=List[models.TopCustomer])
def get_top_customers(current_user: models.UserInDB = Depends(auth.get_current_manager)):
    # Оновлено для використання order_items
    query = """
        SELECT sub.customer_name, sub.total_sum 
        FROM (
            SELECT c.name AS customer_name, SUM(oi.quantity * oi.price) AS total_sum 
            FROM orders o 
            JOIN customers c ON o.customer_id = c.customer_id 
            JOIN order_items oi ON o.order_id = oi.order_id
            GROUP BY c.name 
            ORDER BY total_sum DESC 
            LIMIT 5
        ) sub;
    """
    try: 
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                cursor.execute(query)
                return cursor.fetchall()
    except Exception as e: raise HTTPException(status_code=500, detail=f"Database error: {e}")
    
# --- CRUD: Постачальники (без змін) ---
@app.get("/suppliers", response_model=List[models.Supplier])
def get_suppliers(current_user: models.UserInDB = Depends(auth.get_current_manager)):
    try: 
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                cursor.execute("SELECT * FROM suppliers ORDER BY name")
                return cursor.fetchall()
    except Exception as e: raise HTTPException(status_code=500, detail=f"Database error: {e}")

# @app.post("/suppliers", response_model=models.Supplier)
# def create_supplier(supplier_data: models.SupplierCreate, current_user: models.UserInDB = Depends(auth.get_current_manager)):
    
#     # (ОНОВЛЕНО) Хешуємо пароль
#     hashed_password = auth.get_password_hash(supplier_data.password)
    
#     query = "INSERT INTO suppliers (name, phone, address, hashed_password) VALUES (%(name)s, %(phone)s, %(address)s, %(hashed_password)s) RETURNING *;"
    
#     params = supplier_data.dict()
#     params["hashed_password"] = hashed_password
#     del params["password"] # Видаляємо пароль з dict перед передачею в SQL
    
#     try:
#         with get_db_connection() as conn:
#             with get_db_cursor(conn) as cursor:
#                 cursor.execute(query, params)
#                 new_supplier = cursor.fetchone()
#                 conn.commit()
#                 return new_supplier
#     except Exception as e: 
#         conn.rollback()
#         if "suppliers_phone_key" in str(e.pgerror): # Можлива помилка, якщо телефон унікальний
#              raise HTTPException(status_code=400, detail="Постачальник з таким телефоном вже існує.")
#         raise HTTPException(status_code=500, detail=f"Database error: {e.pgerror}")

# --- ОНОВЛЕНИЙ ЕНДПОІНТ СТВОРЕННЯ ПОСТАЧАЛЬНИКА ---
@app.post("/suppliers", response_model=models.Supplier)
def create_supplier(supplier_data: models.SupplierCreate, current_user: models.UserInDB = Depends(auth.get_current_manager)):
    try:
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                # Створюємо юзера в БД. Логін = Телефон
                create_postgres_user(cursor, supplier_data.phone, supplier_data.password, "supplier_role")
                
                query = "INSERT INTO suppliers (name, phone, address, hashed_password) VALUES (%(name)s, %(phone)s, %(address)s, 'DB_MANAGED') RETURNING *;"
                params = supplier_data.dict(exclude={'password'})
                cursor.execute(query, params)
                new_supplier = cursor.fetchone()
                conn.commit()
                return new_supplier
    except Exception as e:
         raise HTTPException(status_code=500, detail=f"Error creating supplier: {e}")

@app.put("/suppliers/{supplier_id}", response_model=models.Supplier)
def update_supplier(
    supplier_id: int,
    supplier_data: models.SupplierUpdate,
    current_user: models.UserInDB = Depends(auth.get_current_manager)
):
    try:
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                update_fields = supplier_data.dict(exclude_unset=True)
                if not update_fields:
                    cursor.execute("SELECT * FROM suppliers WHERE supplier_id = %s", (supplier_id,))
                    return cursor.fetchone()

                query = sql.SQL("UPDATE suppliers SET {fields} WHERE supplier_id = %(supplier_id)s RETURNING *;").format(
                    fields=sql.SQL(', ').join(
                        sql.Composed([sql.Identifier(k), sql.SQL(" = "), sql.Placeholder(k)])
                        for k in update_fields.keys()
                    )
                )
                params = {**update_fields, "supplier_id": supplier_id}
                cursor.execute(query, params)
                updated = cursor.fetchone()
                conn.commit()
                return updated
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=f"Database error: {e.pgerror}")

@app.delete("/suppliers/{supplier_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_supplier(supplier_id: int, current_user: models.UserInDB = Depends(auth.get_current_manager)):
    try:
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                cursor.execute("DELETE FROM supply_orders WHERE supplier_id = %s", (supplier_id,)) 
                cursor.execute("DELETE FROM suppliers WHERE supplier_id = %s", (supplier_id,)) 
                conn.commit()
                return
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=f"Database error: {e.pgerror}")

# --- CRUD: Квіти (без змін) ---
@app.post("/flowers", response_model=models.Flower)
def create_flower(flower_data: models.FlowerCreate, current_user: models.UserInDB = Depends(auth.get_current_manager)):
    query = "INSERT INTO flowers (name, color, price, quantity, own_greenhouse) VALUES (%(name)s, %(color)s, %(price)s, %(quantity)s, %(own_greenhouse)s) RETURNING *;"
    try:
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                cursor.execute(query, flower_data.dict())
                new_flower = cursor.fetchone()
                conn.commit()
                return new_flower
    except Exception as e: raise HTTPException(status_code=500, detail=f"Database error: {e.pgerror}")

@app.put("/flowers/{flower_id}", response_model=models.Flower)
def update_flower(
    flower_id: int,
    flower_data: models.FlowerUpdate,
    current_user: models.UserInDB = Depends(auth.get_current_manager)
):
    try:
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                cursor.execute("SELECT * FROM flowers WHERE flower_id = %s", (flower_id,))
                current = cursor.fetchone()
                if not current:
                    raise HTTPException(status_code=404, detail="Flower not found")

                update_fields = flower_data.dict(exclude_unset=True)
                if not update_fields:
                    return current

                query = sql.SQL("UPDATE flowers SET {fields} WHERE flower_id = %(flower_id)s RETURNING *;").format(
                    fields=sql.SQL(', ').join(
                        sql.Composed([sql.Identifier(k), sql.SQL(" = "), sql.Placeholder(k)])
                        for k in update_fields.keys()
                    )
                )
                params = {**update_fields, "flower_id": flower_id}
                cursor.execute(query, params)
                updated = cursor.fetchone()
                conn.commit()
                return updated
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=f"Database error: {e}")

@app.delete("/flowers/{flower_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_flower(flower_id: int, current_user: models.UserInDB = Depends(auth.get_current_manager)):
    try:
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                cursor.execute("DELETE FROM delivery WHERE order_id IN (SELECT order_id FROM orders WHERE flower_id = %s)", (flower_id,))
                cursor.execute("DELETE FROM orders WHERE flower_id = %s", (flower_id,))
                cursor.execute("DELETE FROM planting WHERE flower_id = %s", (flower_id,))
                cursor.execute("DELETE FROM supply_orders WHERE flower_id = %s", (flower_id,))
                cursor.execute("DELETE FROM price_history WHERE flower_id = %s", (flower_id,))
                cursor.execute("DELETE FROM flowers WHERE flower_id = %s", (flower_id,))
                conn.commit()
                return
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=f"Database error: {e.pgerror}")

# --- CRUD: Працівники (без змін) ---
@app.get("/employees", response_model=List[models.Employee])
def get_all_employees(current_user: models.UserInDB = Depends(auth.get_current_manager)):
    try:
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                cursor.execute("SELECT employee_id, name, role, phone, email FROM employees ORDER BY name")
                return cursor.fetchall()
    except Exception as e: raise HTTPException(status_code=500, detail=f"Database error: {e}")

# --- ОНОВЛЕНИЙ ЕНДПОІНТ СТВОРЕННЯ ПРАЦІВНИКА ---
# backend/main.py

@app.post("/employees", response_model=models.Employee)
def create_employee(
    employee_data: models.EmployeeCreate, 
    current_user: models.UserInDB = Depends(auth.get_current_manager)
):
    db_role = f"{employee_data.role}_role"
    
    # Проверяем, создаем ли мы менеджера
    is_new_user_manager = (employee_data.role == 'manager')

    try:
        # 1. Створення користувача в Postgres (тільки адмін може)
        # Используем соединение без параметров (db_admin_service), 
        # или текущего менеджера (если у него уже есть права)
        
        # ВАЖНО: Если текущий менеджер имеет CREATEROLE, он может это сделать.
        # Если нет - упадет ошибка. Поэтому лучше использовать сервисного админа для создания,
        # либо убедиться, что current_user имеет права. 
        # В нашей архитектуре лучше использовать сервисного админа (пустой get_db_connection), 
        # так как это гарантирует успех.
        
        with get_db_connection() as admin_conn:  
            with get_db_cursor(admin_conn) as cursor:
                create_postgres_user(
                    cursor, 
                    employee_data.email, 
                    employee_data.password, 
                    db_role,
                    is_manager=is_new_user_manager # <--- Передаем флаг
                )
                admin_conn.commit()

        # 2. Вставка в employees (від імені поточного менеджера)
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                cursor.execute(
                    "INSERT INTO employees (name, role, phone, email, hashed_password) VALUES (%(name)s, %(role)s, %(phone)s, %(email)s, 'DB_MANAGED') RETURNING employee_id, name, role, phone, email;", 
                    employee_data.dict(exclude={'password'})
                )
                new_emp = cursor.fetchone()
                conn.commit()
                return new_emp

    except Exception as e:
        if "employees_email_key" in str(e): 
            raise HTTPException(status_code=400, detail="Employee exists.")
        if "already exists" in str(e):
             raise HTTPException(status_code=400, detail="User already exists in Database.")
             
        raise HTTPException(status_code=500, detail=f"Database error: {e}")

@app.put("/employees/{employee_id}", response_model=models.Employee)
def update_employee(
    employee_id: int, 
    employee_data: models.EmployeeUpdate, 
    current_user: models.UserInDB = Depends(auth.get_current_manager)
):
    try:
        # Підключаємось від імені поточного менеджера (у нього тепер є права CREATEROLE)
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                # 1. Отримуємо старі дані співробітника (щоб знати його email і стару роль)
                cursor.execute("SELECT * FROM employees WHERE employee_id = %s", (employee_id,))
                current_employee = cursor.fetchone()
                
                if not current_employee:
                    raise HTTPException(status_code=404, detail="Employee not found")

                # 2. Якщо змінюється роль, міняємо права в Postgres
                if employee_data.role is not None and employee_data.role != current_employee['role']:
                    old_db_role = f"{current_employee['role']}_role" # напр. florist_role
                    new_db_role = f"{employee_data.role}_role"       # напр. courier_role
                    user_email = current_employee['email']            # Це логін юзера в БД

                    # SQL: REVOKE old_role FROM "user@email";
                    cursor.execute(
                        sql.SQL("REVOKE {} FROM {}").format(
                            sql.Identifier(old_db_role),
                            sql.Identifier(user_email)
                        )
                    )
                    
                    # SQL: GRANT new_role TO "user@email";
                    cursor.execute(
                        sql.SQL("GRANT {} TO {}").format(
                            sql.Identifier(new_db_role),
                            sql.Identifier(user_email)
                        )
                    )

                # 3. Оновлюємо дані в таблиці employees (стандартна логіка)
                update_fields = employee_data.dict(exclude_unset=True)
                
                # Формуємо динамічний запит UPDATE
                query = sql.SQL("UPDATE employees SET {fields} WHERE employee_id = %(employee_id)s RETURNING employee_id, name, role, phone, email;").format(
                    fields=sql.SQL(', ').join(
                        sql.Composed([sql.Identifier(k), sql.SQL(" = "), sql.Placeholder(k)]) 
                        for k in update_fields.keys()
                    )
                )
                
                cursor.execute(query, {**update_fields, "employee_id": employee_id})
                updated_emp = cursor.fetchone()
                
                conn.commit()
                return updated_emp

    except Exception as e:
        # Ловимо помилки (наприклад, якщо менеджер намагається дати неіснуючу роль)
        raise HTTPException(status_code=500, detail=f"Database error: {e}")
    
@app.delete("/employees/{employee_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_employee(
    employee_id: int, 
    current_user: models.UserInDB = Depends(auth.get_current_manager)
):
    if employee_id == current_user.user_id: 
        raise HTTPException(status_code=400, detail="Cannot delete self.")
        
    try:
        with get_db_connection(username=current_user.username, password=current_user.db_password) as conn:
            with get_db_cursor(conn) as cursor:
                # 1. Знаходимо email (це логін в БД)
                cursor.execute("SELECT email FROM employees WHERE employee_id = %s", (employee_id,))
                emp = cursor.fetchone()
                
                if not emp:
                    raise HTTPException(status_code=404, detail="Employee not found")
                
                user_db_login = emp['email']

                # 2. Очищаємо бізнес-дані (прибираємо посилання в таблицях)
                cursor.execute("UPDATE delivery SET employee_id = NULL WHERE employee_id = %s", (employee_id,)) 
                cursor.execute("DELETE FROM employees WHERE employee_id = %s", (employee_id,))
                
                # --- НОВЕ: 3. Відбираємо права в Postgres (Вирішення помилки) ---
                
                # Забираємо право підключатися до бази (саме це викликало вашу помилку)
                cursor.execute(
                    sql.SQL("REVOKE ALL PRIVILEGES ON DATABASE flowerdb FROM {}").format(
                        sql.Identifier(user_db_login)
                    )
                )
                
                # Забираємо права на схему public (на всяк випадок)
                cursor.execute(
                    sql.SQL("REVOKE ALL PRIVILEGES ON SCHEMA public FROM {}").format(
                        sql.Identifier(user_db_login)
                    )
                )
                
                # Відбираємо членство в ролях (менеджер, флорист і т.д.), хоча DROP USER зазвичай це робить сам,
                # але явний REVOKE надійніший перед DROP.
                # (Тут ми не знаємо точно, яка роль, тому покладаємось на DROP USER, який видалить членство в групах)

                # 4. Тепер сміливо видаляємо користувача
                cursor.execute(
                    sql.SQL("DROP USER IF EXISTS {}").format(
                        sql.Identifier(user_db_login)
                    )
                )

                conn.commit()
                return

    except Exception as e:
        # Обробка ситуації, коли користувач прямо зараз сидить на сайті
        if "current session" in str(e):
             raise HTTPException(status_code=400, detail="Неможливо видалити користувача: він зараз онлайн (має активну сесію).")
        
        # Якщо все одно є залежності (рідкісний випадок, якщо юзер створив свої таблиці)
        if "depend on it" in str(e):
             raise HTTPException(status_code=400, detail=f"Помилка залежностей Postgres. Користувач володіє об'єктами, які треба передати іншому власнику.")

        raise HTTPException(status_code=500, detail=f"Database error: {e}")
    