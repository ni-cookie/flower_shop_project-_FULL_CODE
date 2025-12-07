import jwt
from jwt import PyJWTError
from passlib.context import CryptContext
from datetime import datetime, timedelta
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from pydantic import ValidationError

from typing import Optional
from datetime import timedelta, datetime

from database import get_db_connection, get_db_cursor
from models import TokenData, UserInDB

# --- Налаштування Безпеки (без змін) ---
SECRET_KEY = "your-very-secret-key-for-course-project"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 # 24 години
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")


# --- Функції Хешування (без змін) ---

def verify_password(plain_password, hashed_password):
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password):
    return pwd_context.hash(password)


# --- Функції JWT (Токени) (без змін) ---

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

# --- Залежності (Dependencies) для FastAPI (ОНОВЛЕНО) ---

def get_user_from_db(username: str):
    """
    (ОНОВЛЕНО) Дістає користувача з БД.
    Спочатку шукає в 'employees' за 'email'.
    Якщо не знайдено, шукає в 'suppliers' за 'phone'.
    Повертає уніфіковану модель UserInDB.
    """
    try:
        with get_db_connection() as conn:
            with get_db_cursor(conn) as cursor:
                
                # 1. Шукаємо в Employees
                query_emp = """
                    SELECT 
                        employee_id as user_id, 
                        email as username, 
                        name, 
                        role, 
                        hashed_password 
                    FROM employees 
                    WHERE email = %s
                """
                cursor.execute(query_emp, (username,))
                user_data = cursor.fetchone()
                
                if user_data:
                    return UserInDB(**user_data)
                
                # 2. Якщо не знайдено, шукаємо в Suppliers
                query_sup = """
                    SELECT 
                        supplier_id as user_id, 
                        phone as username, 
                        name, 
                        'supplier' as role, 
                        hashed_password 
                    FROM suppliers 
                    WHERE phone = %s
                """
                cursor.execute(query_sup, (username,))
                user_data = cursor.fetchone()
                
                if user_data:
                    return UserInDB(**user_data)
                    
    except Exception as e:
        print(f"Error fetching user: {e}")
    return None

async def get_current_user(token: str = Depends(oauth2_scheme)):
    """
    (ОНОВЛЕНО) Декодує токен і повертає дані користувача (Employee або Supplier).
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub") # 'sub' тепер містить username (email або phone)
        role: str = payload.get("role")
        if username is None or role is None:
            raise credentials_exception
        token_data = TokenData(username=username, role=role)
    except (PyJWTError, ValidationError):
        raise credentials_exception
    
    user = get_user_from_db(token_data.username) # Використовуємо оновлену функцію
    if user is None:
        raise credentials_exception
    return user

# --- Перевірки ролей (без змін) ---

async def get_current_manager(current_user: UserInDB = Depends(get_current_user)):
    if current_user.role != "manager":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, 
            detail="Operation not permitted. Manager access required."
        )
    return current_user

async def get_current_courier(current_user: UserInDB = Depends(get_current_user)):
    if current_user.role not in ["courier", "manager"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, 
            detail="Operation not permitted. Courier or Manager access required."
        )

    # === ДОБАВЛЕНО: загрузка employee_id ===
    with get_db_connection() as conn:
        with get_db_cursor(conn) as cursor:
            cursor.execute(
                "SELECT employee_id FROM employees WHERE email = %s",
                (current_user.username,)
            )
            row = cursor.fetchone()

            if not row:
                raise HTTPException(
                    status_code=404,
                    detail="Courier not found in employees table"
                )

            current_user.employee_id = row["employee_id"]

    return current_user


async def get_current_florist(current_user: UserInDB = Depends(get_current_user)):
    if current_user.role not in ["florist", "manager"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, 
            detail="Operation not permitted. Florist or Manager access required."
        )
    return current_user

async def get_current_manager_or_florist(current_user: UserInDB = Depends(get_current_user)):
    if current_user.role not in ["florist", "manager"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, 
            detail="Operation not permitted. Florist or Manager access required."
        )
    return current_user

# --- (НОВА ПЕРЕВІРКА РОЛІ) ---
async def get_current_supplier_or_manager(current_user: UserInDB = Depends(get_current_user)):
    """
    Залежність, яка перевіряє, чи є користувач 'supplier' або 'manager'.
    """
    if current_user.role not in ["supplier", "manager"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, 
            detail="Operation not permitted. Supplier or Manager access required."
        )
    return current_user