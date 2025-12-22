from pydantic import BaseModel, Field, model_validator
from typing import Optional, List
from datetime import date

# --- Моделі для Аутентифікації (ОНОВЛЕНО) ---
class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    # 'username' - це або email (для employee) або phone (для supplier)
    username: Optional[str] = None 
    role: Optional[str] = None

class User(BaseModel):
    # 'user_id' - це або employee_id або supplier_id
    user_id: int 
    username: str
    name: str
    role: str

class UserInDB(User):
    hashed_password: str
    employee_id: Optional[int] = None
    supplier_id: Optional[int] = None
    db_password: Optional[str] = None

# --- Моделі для КВІТІВ (без змін) ---
class Flower(BaseModel):
    flower_id: int
    name: str
    color: Optional[str] = None
    price: float
    quantity: int
    own_greenhouse: bool
    class Config: from_attributes = True

class FlowerCreate(BaseModel):
    name: str
    color: Optional[str] = None
    price: float = Field(..., gt=0)
    quantity: int = Field(..., ge=0)
    own_greenhouse: bool = False

class FlowerUpdate(BaseModel):
    name: Optional[str] = None
    color: Optional[str] = None
    price: Optional[float] = Field(None, gt=0)
    quantity: Optional[int] = Field(None, ge=0)
    own_greenhouse: Optional[bool] = None

# --- Моделі для ПРАЦІВНИКІВ (без змін) ---
class Employee(BaseModel):
    employee_id: int
    name: str
    role: str
    phone: str
    email: Optional[str] = None
    class Config: from_attributes = True 

class EmployeeCreate(BaseModel):
    name: str
    role: str = Field(..., pattern=r"^(manager|courier|florist)$")
    phone: str = Field(..., pattern=r"^\+380\d{9}$")
    email: str
    password: str 

class EmployeeUpdate(BaseModel):
    name: Optional[str] = None
    role: Optional[str] = Field(None, pattern=r"^(manager|courier|florist)$")
    phone: Optional[str] = Field(None, pattern=r"^\+380\d{9}$")
    email: Optional[str] = None

# --- Моделі для ПОСТАЧАЛЬНИКІВ (ОНОВЛЕНО) ---
class Supplier(BaseModel):
    supplier_id: int
    name: str
    phone: Optional[str] = None
    address: Optional[str] = None
    class Config: from_attributes = True

class SupplierCreate(BaseModel):
    name: str
    phone: Optional[str] = Field(None, pattern=r"^\+380\d{9}$")
    address: Optional[str] = None
    password: str # (НОВЕ ПОЛЕ)

class SupplierUpdate(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = Field(None, pattern=r"^\+380\d{9}$")
    address: Optional[str] = None

# --- Моделі для ПОСАДОК (без змін) ---
class Planting(BaseModel):
    planting_id: int
    flower_id: Optional[int] = None
    quantity: int
    method: str
    planting_date: date
    expected_cut_date: date
    status: str
    flower_name: Optional[str] = None

class PlantingCreate(BaseModel):
    flower_id: int
    quantity: int
    method: str = Field(..., pattern=r"^(seed|cutting|bulb)$")
    planting_date: date
    expected_cut_date: date
    status: str = Field(..., pattern=r"^(planted|sprouts|growing|ready_to_cut|cut)$")

    @model_validator(mode='after')
    def check_dates(self):
        if self.expected_cut_date < self.planting_date:
            raise ValueError('Дата зрізу не може бути раніше дати посадки!')
        return self
    
class PlantingStatusUpdate(BaseModel):
    status: str = Field(..., pattern=r"^(planted|sprouts|growing|ready_to_cut|cut)$")

# --- Моделі для ЗАМОВЛЕНЬ (ОНОВЛЕНО) ---
# (Додано 'Order' для ендпоінта ручного створення)
class Order(BaseModel):
    order_id: int
    customer_id: Optional[int]
    flower_id: Optional[int]
    quantity: int
    price: float
    order_date: date
    status: str
    class Config: from_attributes = True

# --- Моделі для ЗАМОВЛЕНЬ (ОНОВЛЕНО) ---

# Дополнительная модель для одной позиции
class OrderItem(BaseModel):
    flower_id: int
    quantity: int = Field(..., gt=0)

class OrderDetails(BaseModel):
    order_id: int
    order_date: date
    status: str
    # Замість quantity, price, flower_name тепер загальна сума і опис
    total_price: float 
    items_summary: str 
    customer_name: str
    customer_phone: str
    customer_address: Optional[str] = None
    delivery_status: Optional[str] = None 
    courier_name: Optional[str] = None 

class OrderCreate(BaseModel): # Використовується процедурою CreateOrder
    customer_id: int
    items: List[OrderItem] # Список замість одного flower_id та quantity

class OrderManualCreate(BaseModel):
    customer_id: int
    flower_id: int
    quantity: int = Field(..., gt=0)
    price: float = Field(..., gt=0)
    order_date: date
    status: str = Field(..., pattern=r"^(pending|in_progress|completed|failed|cancelled)$")

class OrderStatusUpdate(BaseModel):
    status: str = Field(..., pattern=r"^(pending|in_progress|completed|failed|cancelled)$")


# --- Моделі для КЛІЄНТІВ (без змін) ---
class Customer(BaseModel):
    customer_id: int
    name: str
    phone: str
    email: Optional[str] = None
    address: Optional[str] = None
    class Config: from_attributes = True

class CustomerCreate(BaseModel):
    name: str
    phone: str = Field(..., pattern=r"^\+380\d{9}$")
    email: Optional[str] = None
    address: Optional[str] = None

# --- Моделі для ДОСТАВОК (без змін) ---
class DeliveryTask(BaseModel):
    delivery_id: int
    order_id: int
    delivery_date: date
    status: str
    customer_name: str
    customer_address: str
    customer_phone: str
    courier_name: Optional[str] = None 
    # Нові поля для відображення деталей
    items_summary: Optional[str] = None
    total_price: Optional[float] = 0.0

    order_date: date               # Потрібно для обмеження календаря (min="...")
    employee_id: Optional[int] = None # Потрібно для вибору кур'єра в <select>

class DeliveryCreate(BaseModel):
    order_id: int
    employee_id: int # ID кур'єра
    delivery_date: date
    status: str = Field("in_transit", pattern=r"^(in_transit|delivered|failed)$")

class DeliveryStatusUpdate(BaseModel): # Використовується кур'єром
    status: str = Field(..., pattern=r"^(in_transit|delivered|failed)$")

class DeliveryUpdate(BaseModel): # Використовується менеджером
    order_id: Optional[int] = None
    employee_id: Optional[int] = None
    delivery_date: Optional[date] = None
    status: Optional[str] = Field(None, pattern=r"^(in_transit|delivered|failed)$")

# --- Моделі для ПОСТАВОК (без змін) ---
class SupplyOrder(BaseModel):
    order_id: int
    supplier_id: Optional[int] = None
    flower_id: Optional[int] = None
    quantity: int
    price: float
    order_date: date
    delivery_date: date
    supplier_name: Optional[str] = None
    flower_name: Optional[str] = None
    
class SupplyOrderCreate(BaseModel):
    supplier_id: int
    flower_id: int
    quantity: int = Field(..., gt=0)
    price: float = Field(..., gt=0)
    order_date: date
    delivery_date: date

    @model_validator(mode='after')
    def check_dates(self):
        if self.delivery_date < self.order_date:
            raise ValueError('Дата поставки не може бути раніше дати замовлення!')
        return self
    
# --- Моделі для VIEW (з Лабораторної 4) (без змін) ---
class PopularFlower(BaseModel):
    flower_name: str
    order_count: int
    avg_price: float

class MonthlySalesStats(BaseModel):
    month: date
    flower_name: str
    total_sales: float
    percent_of_month: float

class TopCustomer(BaseModel):
    customer_name: str
    total_sum: float