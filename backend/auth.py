import jwt
from jwt import PyJWTError
from passlib.context import CryptContext
from datetime import datetime, timedelta
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel, ValidationError
from typing import Optional
import psycopg2

# Імпортуємо налаштування та функції з database.py
from database import get_db_connection, get_db_cursor, DB_HOST, DB_NAME

SECRET_KEY = "your-very-secret-key-for-course-project"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")

# --- Моделі ---
class TokenData(BaseModel):
    username: Optional[str] = None
    role: Optional[str] = None
    db_password: Optional[str] = None

# --- Хешування ---
def verify_password(plain_password, hashed_password):
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password):
    return pwd_context.hash(password)

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta if expires_delta else timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

# --- Робота з БД ---

def verify_db_login(username, password):
    """Перевіряє, чи підходить пароль до користувача PostgreSQL"""
    try:
        conn = psycopg2.connect(
            host=DB_HOST,
            database=DB_NAME,
            user=username,
            password=password
        )
        conn.close()
        print(f"✅ УСПЕХ: Пользователь {username} авторизован в БД.")
        return True
    except Exception as e:
        print(f"❌ ОШИБКА АВТОРИЗАЦИИ БД для {username}: {e}")
        return False

def get_user_from_db(username: str):
    """Шукає користувача в таблицях employees або suppliers (використовуючи адмінський доступ)"""
    try:
        # Виклик без аргументів = підключення як db_admin_service
        with get_db_connection() as conn: 
            with get_db_cursor(conn) as cursor:
                # 1. Employees
                cursor.execute("SELECT employee_id as user_id, email as username, name, role, hashed_password FROM employees WHERE email = %s", (username,))
                user_data = cursor.fetchone()
                if user_data: return UserInDB(**user_data)
                
                # 2. Suppliers
                cursor.execute("SELECT supplier_id as user_id, phone as username, name, 'supplier' as role, hashed_password FROM suppliers WHERE phone = %s", (username,))
                user_data = cursor.fetchone()
                if user_data: return UserInDB(**user_data)
    except Exception as e:
        print(f"Error fetching user: {e}")
    return None

# --- Залежності (Dependencies) ---

from models import UserInDB # Переконайтесь, що цей імпорт працює (або models.py в тій же папці)

async def get_current_user(token: str = Depends(oauth2_scheme)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        role: str = payload.get("role")
        db_password: str = payload.get("db_password")
        
        if username is None or role is None:
            raise credentials_exception
        token_data = TokenData(username=username, role=role, db_password=db_password)
    except (PyJWTError, ValidationError):
        raise credentials_exception
    
    user = get_user_from_db(username)
    if user is None:
        raise credentials_exception
    
    # Прикріплюємо реальний пароль БД до об'єкта користувача
    user.db_password = token_data.db_password
    return user

# Ролі
async def get_current_manager(current_user: UserInDB = Depends(get_current_user)):
    if current_user.role != "manager":
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Manager access required")
    return current_user

async def get_current_florist(current_user: UserInDB = Depends(get_current_user)):
    if current_user.role not in ["florist", "manager"]:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Florist access required")
    return current_user

async def get_current_courier(current_user: UserInDB = Depends(get_current_user)):
    if current_user.role not in ["courier", "manager"]:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Courier access required")
    # Дозавантаження employee_id для кур'єра
    with get_db_connection() as conn: # Адмінський доступ
        with get_db_cursor(conn) as cursor:
            cursor.execute("SELECT employee_id FROM employees WHERE email = %s", (current_user.username,))
            row = cursor.fetchone()
            if row: current_user.employee_id = row["employee_id"]
    return current_user

async def get_current_manager_or_florist(current_user: UserInDB = Depends(get_current_user)):
    if current_user.role not in ["florist", "manager"]:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Florist or Manager access required")
    return current_user

async def get_current_supplier_or_manager(current_user: UserInDB = Depends(get_current_user)):
    if current_user.role not in ["supplier", "manager"]:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Supplier access required")
    return current_user