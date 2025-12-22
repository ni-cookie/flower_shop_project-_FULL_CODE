// === Глобальні елементи ===
const userInfoContainer = document.getElementById("user-info-container");
const tabsContainer = document.getElementById("dashboard-tabs");
const contentContainer = document.getElementById("dashboard-content");

// (ОНОВЛЕНО) Глобальний кеш та інфо про користувача
let AppCache = {
    customers: null,
    flowers: null,
    suppliers: null,
    employees: null,
    pending_orders: null
};
let AppUser = {
    role: null,
    user_id: null // Це буде employee_id або supplier_id
};
// ------------------------------------

/**
 * Ініціалізація
 */
document.addEventListener("DOMContentLoaded", () => {
    if (!getToken()) {
        alert("Пожалуйста, войдите в систему.");
        window.location.href = "login.html";
        return;
    }
    loadDashboard();
});

/**
 * Завантажує інфо про користувача та викликає рендерінг
 */
async function loadDashboard() {
    try {
        const user = await apiCall("/users/me");
        
        // (ОНОВЛЕНО) Зберігаємо інфо про користувача
        AppUser.role = user.role;
        AppUser.user_id = user.user_id; // (Використовуємо user_id з уніфікованої моделі)
        
        userInfoContainer.innerHTML = `
            <span>Вітаємо, <strong>${user.name}</strong> (Роль: ${user.role})</span>
            <button onclick="logout()" class="button-danger">Вийти</button>
        `;

        // (ОНОВЛЕНО) Додано 'supplier'
        switch (user.role) {
            case "manager":
                await preloadManagerCache(); 
                renderManagerDashboard();
                break;
            case "florist":
                renderFloristDashboard();
                break;
            case "courier":
                renderCourierDashboard();
                break;
            case "supplier": // (НОВА РОЛЬ)
                await preloadSupplierCache(); // Постачальнику потрібні квіти
                renderSupplierDashboard();
                break;
            default:
                contentContainer.innerHTML = "<p class='error'>Невідома роль.</p>";
        }
    } catch (error) {
        console.error("Помилка завантаження панелі:", error);
    }
}

/**
 * Завантажує дані, потрібні для форм менеджера
 */
async function preloadManagerCache() {
    try {
        const [customers, flowers, suppliers, employees, pending_orders] = await Promise.all([
            apiCall("/customers"),
            apiCall("/flowers"),
            apiCall("/suppliers"),
            apiCall("/employees"),
            apiCall("/orders?status=pending") 
        ]);
        AppCache.customers = customers; 
        AppCache.flowers = flowers; 
        AppCache.suppliers = suppliers; 
        AppCache.employees = employees; 
        AppCache.pending_orders = pending_orders; 
    } catch (e) {
        console.error("Failed to load app cache", e);
        alert("Не вдалося завантажити початкові дані. Деякі форми можуть не працювати.");
    }
}

/**
 * (НОВЕ) Завантажує кеш для Постачальника
 */
async function preloadSupplierCache() {
     try {
        AppCache.flowers = await apiCall("/flowers");
     } catch (e) {
        console.error("Failed to load supplier cache", e);
     }
}


/**
 * Вихід
 */
function logout() {
    localStorage.removeItem("access_token");
    window.location.href = "index.html";
}

/**
 * Ініціалізує перемикання вкладок
 */
function initTabSwitching() {
    tabsContainer.addEventListener("click", (e) => {
        if (e.target.classList.contains("tab-button")) {
            const targetId = e.target.dataset.tabTarget;
            document.querySelectorAll(".tab-content").forEach(tab => tab.classList.remove("active"));
            document.querySelectorAll(".tab-button").forEach(btn => btn.classList.remove("active"));
            document.getElementById(targetId).classList.add("active");
            e.target.classList.add("active");
        }
    });
}

// ===============================================
// === ПАНЕЛЬ МЕНЕДЖЕРА (MANAGER)
// ===============================================

function renderManagerDashboard() {
    tabsContainer.innerHTML = `
        <button class="tab-button active" data-tab-target="tab-orders">Замовлення</button>
        <button class="tab-button" data-tab-target="tab-customers">Клієнти</button>
        <button class="tab-button" data-tab-target="tab-flowers">Квіти</button>
        <button class="tab-button" data-tab-target="tab-employees">Працівники</button>
        <button class="tab-button" data-tab-target="tab-suppliers">Постачальники</button>
        <button class="tab-button" data-tab-target="tab-supplies">Поставки</button>
        <button class="tab-button" data-tab-target="tab-deliveries">Доставки</button>
        <button class="tab-button" data-tab-target="tab-planting">Посадки</button>
        <button class="tab-button" data-tab-target="tab-reports">Звіти</button>
    `;
    
    contentContainer.innerHTML = `
        <div id="tab-orders" class="tab-content active"></div>
        <div id="tab-customers" class="tab-content"></div>
        <div id="tab-flowers" class="tab-content"></div>
        <div id="tab-employees" class="tab-content"></div>
        <div id="tab-suppliers" class="tab-content"></div>
        <div id="tab-supplies" class="tab-content"></div>
        <div id="tab-deliveries" class="tab-content"></div>
        <div id="tab-planting" class="tab-content"></div>
        <div id="tab-reports" class="tab-content"></div>
    `;
    
    initTabSwitching();
    
    // Завантажуємо дані в кожну вкладку
    loadManagerAllOrders(document.getElementById("tab-orders")); 
    loadManagerCustomers(document.getElementById("tab-customers"));
    loadManagerFlowers(document.getElementById("tab-flowers")); 
    loadManagerEmployees(document.getElementById("tab-employees")); 
    loadManagerSuppliers(document.getElementById("tab-suppliers")); 
    loadManagerSupplyOrders(document.getElementById("tab-supplies"));
    loadManagerAllDeliveries(document.getElementById("tab-deliveries")); 
    loadManagerPlanting(document.getElementById("tab-planting"));
    loadManagerReports(document.getElementById("tab-reports"));
}

// --- (ОНОВЛЕНО) Менеджер: Вкладка "Всі Замовлення" (з попереднього кроку) ---
async function loadManagerAllOrders(container) {
    
    // Списки для випадаючих меню
    const customersOptions = AppCache.customers.map(c => `<option value="${c.customer_id}">${c.name}</option>`).join('');
    // Зберігаємо опції квітів у змінну для повторного використання у динамічних рядках
    const flowersOptions = AppCache.flowers.filter(f => f.quantity > 0).map(f => `<option value="${f.flower_id}">${f.name} (Зал: ${f.quantity}, ${f.price} грн)</option>`).join('');
    
    // HTML для форми
    container.innerHTML = `
        <div class="crud-form">
            <h3>Створення замовлення (Мульти-товарне)</h3>
            <form id="form-create-order">
                <div class="form-group">
                    <label>Клієнт</label>
                    <select id="ord-customer" required>${customersOptions}</select>
                </div>
                
                <div id="order-items-container">
                    <div class="order-item-row" style="display: flex; gap: 10px; margin-bottom: 10px; align-items: flex-end;">
                        <div style="flex: 2;">
                            <label>Квітка</label>
                            <select class="flower-select" required style="width: 100%;">${flowersOptions}</select>
                        </div>
                        <div style="flex: 1;">
                            <label>Кількість</label>
                            <input type="number" class="qty-input" required min="1" value="1" style="width: 100%;">
                        </div>
                        <button type="button" class="button-danger remove-row-btn" style="height: 38px;">X</button>
                    </div>
                </div>
                
                <button type="button" id="add-flower-btn" style="margin-bottom: 15px;">+ Додати ще квітку</button>
                <button type="submit" class="full-width">Створити замовлення</button>
            </form>
            <div id="create-order-result" class="result-message"></div>
        </div>

        <div class="filters">
            <label>Фільтр по статусу:</label>
            <select id="order-status-filter">
                <option value="">Всі</option>
                <option value="pending">Pending</option>
                <option value="completed">Completed</option>
                <option value="cancelled">Cancelled</option>
            </select>
        </div>
        <div id="all-orders-table"></div>
    `;
    
    // Логіка додавання рядків
    const itemsContainer = document.getElementById("order-items-container");
    document.getElementById("add-flower-btn").addEventListener("click", () => {
        const div = document.createElement("div");
        div.className = "order-item-row";
        div.style.cssText = "display: flex; gap: 10px; margin-bottom: 10px; align-items: flex-end;";
        div.innerHTML = `
            <div style="flex: 2;">
                <select class="flower-select" required style="width: 100%;">${flowersOptions}</select>
            </div>
            <div style="flex: 1;">
                <input type="number" class="qty-input" required min="1" value="1" style="width: 100%;">
            </div>
            <button type="button" class="button-danger remove-row-btn" style="height: 38px;">X</button>
        `;
        itemsContainer.appendChild(div);
    });

    // Логіка видалення рядків (делегування подій)
    itemsContainer.addEventListener("click", (e) => {
        if (e.target.classList.contains("remove-row-btn")) {
            if (document.querySelectorAll(".order-item-row").length > 1) {
                e.target.closest(".order-item-row").remove();
            } else {
                alert("Замовлення повинно містити хоча б одну позицію.");
            }
        }
    });

    const tableContainer = document.getElementById("all-orders-table");
    
    // Оновлена функція рендерінгу таблиці
    const fetchAndRenderOrders = async (status = "") => {
        tableContainer.innerHTML = "<p>Завантаження замовлень...</p>";
        try {
            const orders = await apiCall(`/orders?status=${status}`);
            if (orders.length === 0) { tableContainer.innerHTML = "<p>Замовлень не знайдено.</p>"; return; }
            
            let table = `<table><tr>
                <th>ID</th><th>Дата</th><th>Клієнт</th><th>Склад замовлення</th>
                <th>Сума</th><th>Статус</th><th>Доставка</th>
                <th>Кур'єр</th><th>Дії</th>
            </tr>`;
            
            orders.forEach(o => {
                const statusOptionsAll = [
                    { value: "pending", text: "Pending" },
                    { value: "completed", text: "Completed" },
                    { value: "cancelled", text: "Cancelled" }
                ];
                
                const statusOptionsHTML = statusOptionsAll
                    .map(s => `<option value="${s.value}" ${o.status === s.value ? 'selected' : ''}>${s.text}</option>`)
                    .join('');

                table += `<tr id="order-row-${o.order_id}">
                    <td>${o.order_id}</td><td>${o.order_date}</td><td>${o.customer_name}</td>
                    <td>${o.items_summary}</td>
                    <td>${o.total_price.toFixed(2)} грн</td>
                    <td><select id="status-order-${o.order_id}" onchange="updateOrderStatus(${o.order_id})">
                        ${statusOptionsHTML}
                    </select></td>
                    <td>${o.delivery_status || 'N/A'}</td><td>${o.courier_name || 'N/A'}</td>
                    <td><button class="button-danger" onclick="deleteOrder(${o.order_id})">Видалити</button></td>
                </tr>`;
            });
            tableContainer.innerHTML = table + "</table>";
        } catch (e) { tableContainer.innerHTML = `<p class="error">${e.message}</p>`; }
    };
    
    document.getElementById("order-status-filter").addEventListener("change", (e) => fetchAndRenderOrders(e.target.value));
    
    // Оновлений обробник сабміту
    document.getElementById("form-create-order").addEventListener("submit", async (e) => {
        e.preventDefault();
        const resultDiv = document.getElementById("create-order-result");
        
        // Збираємо Items
        const items = [];
        const rows = document.querySelectorAll(".order-item-row");
        rows.forEach(row => {
            const flowerId = row.querySelector(".flower-select").value;
            const qty = row.querySelector(".qty-input").value;
            items.push({
                flower_id: parseInt(flowerId),
                quantity: parseInt(qty)
            });
        });

        const data = {
            customer_id: parseInt(document.getElementById("ord-customer").value),
            items: items
        };

        try {
            await apiCall("/orders", "POST", data); 
            resultDiv.innerHTML = `<p class="success">Замовлення успішно створено!</p>`;
            AppCache.flowers = await apiCall("/flowers"); // Оновлюємо залишки
            AppCache.pending_orders = await apiCall("/orders?status=pending");
            fetchAndRenderOrders(document.getElementById("order-status-filter").value); 
            // Очищаємо форму (залишаємо 1 рядок)
            document.getElementById("form-create-order").reset();
            while (itemsContainer.children.length > 1) {
                itemsContainer.lastChild.remove();
            }
        } catch (error) { resultDiv.innerHTML = `<p class="error">Помилка: ${error.message}</p>`; }
    });

    fetchAndRenderOrders();
}
// Цю функцію ми оновлюємо, щоб вона працювала і для кнопок (Флорист), і для списків (Менеджер)
async function updateOrderStatus(id, manualStatus = null) {
    let status = manualStatus;

    // Якщо статус не передали в функцію (це значить дію робить Менеджер через випадаючий список)
    if (!status) {
        const selectElement = document.getElementById(`status-order-${id}`);
        if (selectElement) {
            status = selectElement.value;
        } else {
            console.error(`Елемент status-order-${id} не знайдено`);
            return;
        }
    }

    try { 
        await apiCall(`/orders/${id}/status`, "PATCH", { status: status }); 
        alert("Статус замовлення оновлено!");
        
        // Оновлюємо список завдань, якщо ми на вкладці флориста
        const floristTab = document.getElementById("tab-florist-orders");
        if (floristTab && floristTab.classList.contains("active")) {
            loadFloristTasks(floristTab);
        }
    } 
    catch (e) { 
        alert(`Помилка: ${e.message}`); 
        // Якщо помилка у менеджера - відкочуємо селект (перезавантажуємо)
        if (!manualStatus) {
             // Можна додати логіку перезавантаження для менеджера, якщо потрібно
        }
    }
}
async function deleteOrder(id) {
    if (!confirm(`Видалити замовлення ${id}? Це також видалить пов'язану доставку (якщо є).`)) return;
    try { 
        await apiCall(`/orders/${id}`, "DELETE"); 
        document.getElementById(`order-row-${id}`).remove(); 
    } 
    catch (e) { alert(`Помилка: ${e.message}`); }
}


// --- Менеджер: Вкладка "Клієнти" (CRUD) ---
async function loadManagerCustomers(container) {
    container.innerHTML = "<p>Завантаження клієнтів...</p>";
    try {
        const customers = AppCache.customers || await apiCall("/customers");
        AppCache.customers = customers; 
        let html = `<div class="crud-form"><h3>Додати нового клієнта</h3><form id="form-create-customer">
                    <div class="form-group"><label>Ім'я</label><input type="text" id="cust-name" required></div>
                    <div class="form-group"><label>Телефон</label><input type="text" id="cust-phone" placeholder="+380..." required></div>
                    <div class="form-group"><label>Email</label><input type="email" id="cust-email"></div>
                    <div class="form-group"><label>Адреса</label><input type="text" id="cust-address"></div>
                    <button type="submit" class="full-width">Створити клієнта</button></form></div>
                    <h3>Існуючі клієнти</h3><table><tr><th>ID</th><th>Ім'я</th><th>Телефон</th><th>Email</th><th>Адреса</th><th>Дії</th></tr>`;
        customers.forEach(c => {
            html += `<tr id="customer-row-${c.customer_id}"><td>${c.customer_id}</td><td>${c.name}</td><td>${c.phone}</td>
                <td>${c.email || 'N/A'}</td><td>${c.address || 'N/A'}</td>
                <td><button class="button-danger" onclick="deleteCustomer(${c.customer_id})">Видалити</button></td></tr>`;
        });
        container.innerHTML = html + "</table>";
        document.getElementById("form-create-customer").addEventListener("submit", async (e) => {
            e.preventDefault();
            const data = { name: document.getElementById("cust-name").value, phone: document.getElementById("cust-phone").value, email: document.getElementById("cust-email").value || null, address: document.getElementById("cust-address").value || null };
            try {
                await apiCall("/customers", "POST", data);
                alert("Клієнта створено!");
                AppCache.customers = null; 
                loadManagerCustomers(container); 
            } catch (error) { alert(`Помилка: ${error.message}`); }
        });
    } catch (e) { container.innerHTML = `<p class="error">${e.message}</p>`; }
}
async function deleteCustomer(id) {
    if (!confirm(`ВИДАЛИТИ КЛІЄНТА ${id}? Це видалить ВСІ його замовлення та доставки!`)) return;
    try { await apiCall(`/customers/${id}`, "DELETE"); document.getElementById(`customer-row-${id}`).remove(); AppCache.customers = null; } 
    catch (e) { alert(`Помилка: ${e.message}`); }
}

// --- Менеджер: Вкладка "Квіти" (CRUD) ---
async function loadManagerFlowers(container) {
    container.innerHTML = "<p>Завантаження асортименту квітів...</p>";
    try {
        const flowers = AppCache.flowers || await apiCall("/flowers");
        AppCache.flowers = flowers;
        let html = `<div class="crud-form"><h3>Додати нову квітку</h3><form id="form-create-flower">
                    <div class="form-group"><label>Назва</label><input type="text" id="flow-name" required></div>
                    <div class="form-group"><label>Колір</label><input type="text" id="flow-color"></div>
                    <div class="form-group"><label>Ціна (грн)</label><input type="number" id="flow-price" step="0.01" required></div>
                    <div class="form-group"><label>Кількість (на складі)</label><input type="number" id="flow-qty" required></div>
                    <div class="form-group"><label><input type="checkbox" id="flow-own"> Власна теплиця?</label></div>
                    <button type="submit" class="full-width">Додати квітку</button></form></div>
                    <h3>Поточний асортимент</h3><table><tr><th>ID</th><th>Назва</th><th>Колір</th><th>Ціна</th><th>К-сть</th><th>Своя</th><th>Дії</th></tr>`;
        flowers.forEach(f => {
            html += `<tr id="flower-row-${f.flower_id}">
                    <td>${f.flower_id}</td><td>${f.name}</td><td>${f.color || 'N/A'}</td>
                    <td><input type="number" value="${f.price.toFixed(2)}" step="0.01" onchange="updateFlower(${f.flower_id}, 'price', this.value)"></td>
                    <td><input type="number" value="${f.quantity}" onchange="updateFlower(${f.flower_id}, 'quantity', this.value)"></td>
                    <td><input type="checkbox" ${f.own_greenhouse ? 'checked' : ''} onchange="updateFlower(${f.flower_id}, 'own_greenhouse', this.checked)"></td>
                    <td><button class="button-danger" onclick="deleteFlower(${f.flower_id})">Видалити</button></td></tr>`;
        });
        container.innerHTML = html + "</table><p class='note'>Оновлення ціни, кількості та статусу 'Своя' відбувається автоматично (викличе тригер).</p>";
        document.getElementById("form-create-flower").addEventListener("submit", async (e) => {
            e.preventDefault();
            const data = { name: document.getElementById("flow-name").value, color: document.getElementById("flow-color").value || null, price: parseFloat(document.getElementById("flow-price").value), quantity: parseInt(document.getElementById("flow-qty").value), own_greenhouse: document.getElementById("flow-own").checked };
            try {
                await apiCall("/flowers", "POST", data);
                alert("Квітку створено!");
                AppCache.flowers = null; 
                loadManagerFlowers(container); 
            } catch (error) { alert(`Помилка: ${error.message}`); }
        });
    } catch (e) { container.innerHTML = `<p class="error">${e.message}</p>`; }
}
async function updateFlower(id, field, value) {
    const body = {}; body[field] = value;
    try {
        await apiCall(`/flowers/${id}`, "PUT", body);
        const row = document.getElementById(`flower-row-${id}`);
        row.style.backgroundColor = "#e0f0e9";
        setTimeout(() => { row.style.backgroundColor = ""; }, 1000);
    } catch(e) {
        alert(`Помилка оновлення: ${e.message}`);
        loadManagerFlowers(document.getElementById("tab-flowers"));
    }
}
async function deleteFlower(id) {
    if (!confirm(`ВИДАЛИТИ КВІТКУ ${id}? Це видалить ВСІ пов'язані замовлення, посадки, поставки та історію цін!`)) return;
    try { await apiCall(`/flowers/${id}`, "DELETE"); document.getElementById(`flower-row-${id}`).remove(); AppCache.flowers = null; } 
    catch (e) { alert(`Помилка: ${e.message}`); }
}

// --- Менеджер: Вкладка "Працівники" (CRUD) ---
async function loadManagerEmployees(container) {
    container.innerHTML = "<p>Завантаження працівників...</p>";
    try {
        const employees = AppCache.employees || await apiCall("/employees");
        AppCache.employees = employees;
        let html = `<div class="crud-form"><h3>Додати нового працівника</h3><form id="form-create-employee">
                    <div class="form-group"><label>Ім'я</label><input type="text" id="emp-name" required></div>
                    <div class="form-group"><label>Email (логін)</label><input type="email" id="emp-email" required></div>
                    <div class="form-group"><label>Телефон</label><input type="text" id="emp-phone" placeholder="+380..." required></div>
                    <div class="form-group"><label>Пароль</label><input type="password" id="emp-pass" required></div>
                    <div class="form-group"><label>Роль</label><select id="emp-role" required><option value="florist">Florist</option><option value="courier">Courier</option><option value="manager">Manager</option></select></div>
                    <button type="submit" class="full-width">Створити працівника</button></form></div>
                    <h3>Поточні працівники</h3><table><tr><th>ID</th><th>Ім'я</th><th>Email</th><th>Телефон</th><th>Роль</th><th>Дії</th></tr>`;
        employees.forEach(emp => {
            html += `<tr id="employee-row-${emp.employee_id}">
                    <td>${emp.employee_id}</td>
                    <td><input type="text" value="${emp.name}" onchange="updateEmployee(${emp.employee_id}, 'name', this.value)"></td>
                    <td><input type="email" value="${emp.email}" onchange="updateEmployee(${emp.employee_id}, 'email', this.value)"></td>
                    <td><input type="text" value="${emp.phone}" onchange="updateEmployee(${emp.employee_id}, 'phone', this.value)"></td>
                    <td><select onchange="updateEmployee(${emp.employee_id}, 'role', this.value)">
                        <option value="florist" ${emp.role === 'florist' ? 'selected' : ''}>Florist</option>
                        <option value="courier" ${emp.role === 'courier' ? 'selected' : ''}>Courier</option>
                        <option value="manager" ${emp.role === 'manager' ? 'selected' : ''}>Manager</option>
                    </select></td>
                    <td><button class="button-danger" onclick="deleteEmployee(${emp.employee_id})">Видалити</button></td></tr>`;
        });
        container.innerHTML = html + "</table><p class='note'>Оновлення відбувається автоматично. Пароль можна задати тільки при створенні.</p>";
        document.getElementById("form-create-employee").addEventListener("submit", async (e) => {
            e.preventDefault();
            const data = { name: document.getElementById("emp-name").value, email: document.getElementById("emp-email").value, phone: document.getElementById("emp-phone").value, password: document.getElementById("emp-pass").value, role: document.getElementById("emp-role").value };
            try {
                await apiCall("/employees", "POST", data);
                alert("Працівника створено!");
                AppCache.employees = null; 
                loadManagerEmployees(container); 
            } catch (error) { alert(`Помилка: ${error.message}`); }
        });
    } catch (e) { container.innerHTML = `<p class="error">${e.message}</p>`; }
}
async function updateEmployee(id, field, value) {
    const body = {}; body[field] = value;
    try {
        await apiCall(`/employees/${id}`, "PUT", body);
        const row = document.getElementById(`employee-row-${id}`);
        row.style.backgroundColor = "#e0f0e9";
        setTimeout(() => { row.style.backgroundColor = ""; }, 1000);
    } catch(e) {
        alert(`Помилка оновлення: ${e.message}`);
        loadManagerEmployees(document.getElementById("tab-employees"));
    }
}
async function deleteEmployee(id) {
    if (!confirm(`ВИДАЛИТИ ПРАЦІВНИКА ${id}? Всі його доставки будуть скинуті (employee_id = NULL).`)) return;
    try { await apiCall(`/employees/${id}`, "DELETE"); document.getElementById(`employee-row-${id}`).remove(); AppCache.employees = null; } 
    catch (e) { alert(`Помилка: ${e.message}`); }
}

// --- (ОНОВЛЕНО) Менеджер: Вкладка "Постачальники" (CRUD) ---
async function loadManagerSuppliers(container) {
    container.innerHTML = "<p>Завантаження постачальників...</p>";
    try {
        const suppliers = AppCache.suppliers || await apiCall("/suppliers");
        AppCache.suppliers = suppliers; 
        
        // (ОНОВЛЕНО) Додано поле 'sup-pass'
        let html = `<div class="crud-form"><h3>Додати/Оновити постачальника</h3><form id="form-create-supplier">
                    <input type="hidden" id="sup-id">
                    <div class="form-group"><label>Назва</label><input type="text" id="sup-name" required></div>
                    <div class="form-group"><label>Телефон (логін)</label><input type="text" id="sup-phone" placeholder="+380..." required></div>
                    <div class="form-group"><label>Пароль</label><input type="password" id="sup-pass"></div>
                    <div class="form-group"><label>Адреса</label><input type="text" id="sup-address"></div>
                    <p class="note">Пароль є обов'язковим при створенні. При редагуванні залиште порожнім, щоб не змінювати.</p>
                    <button type="submit" id="sup-submit-btn">Створити</button>
                    <button type="button" id="sup-cancel-btn" class="button-danger hidden" onclick="resetSupplierForm()">Скасувати</button></form></div>
                    <h3>Існуючі постачальники</h3><table><tr><th>ID</th><th>Назва</th><th>Телефон (логін)</th><th>Адреса</th><th>Дії</th></tr>`;
        
        suppliers.forEach(s => {
            html += `<tr id="supplier-row-${s.supplier_id}">
                <td>${s.supplier_id}</td><td>${s.name}</td><td>${s.phone || 'N/A'}</td><td>${s.address || 'N/A'}</td>
                <td><button onclick="editSupplier(${s.supplier_id})">Редаг.</button>
                    <button class="button-danger" onclick="deleteSupplier(${s.supplier_id})">Видал.</button></td></tr>`;
        });
        container.innerHTML = html + "</table>";
        
        // (ОНОВЛЕНО) Обробник форми
        document.getElementById("form-create-supplier").addEventListener("submit", async (e) => {
            e.preventDefault();
            const id = document.getElementById("sup-id").value;
            const password = document.getElementById("sup-pass").value;
            
            let data = { 
                name: document.getElementById("sup-name").value, 
                phone: document.getElementById("sup-phone").value || null, 
                address: document.getElementById("sup-address").value || null 
            };
            
            try {
                if (id) { 
                    // Редагування
                    await apiCall(`/suppliers/${id}`, "PUT", data); 
                    alert("Постачальника оновлено!"); 
                } 
                else { 
                    // Створення (пароль обов'язковий)
                    if (!password) {
                        alert("Пароль є обов'язковим при створенні нового постачальника.");
                        return;
                    }
                    data.password = password;
                    await apiCall("/suppliers", "POST", data); 
                    alert("Постачальника створено!"); 
                }
                AppCache.suppliers = null; 
                loadManagerSuppliers(container); 
            } catch (error) { alert(`Помилка: ${error.message}`); }
        });
    } catch (e) { container.innerHTML = `<p class="error">${e.message}</p>`; }
}
function editSupplier(id) {
    const supplier = AppCache.suppliers.find(s => s.supplier_id === id); if (!supplier) return;
    document.getElementById("sup-id").value = supplier.supplier_id;
    document.getElementById("sup-name").value = supplier.name;
    document.getElementById("sup-phone").value = supplier.phone;
    document.getElementById("sup-address").value = supplier.address;
    document.getElementById("sup-pass").value = ""; // Очищуємо поле паролю
    document.getElementById("sup-pass").required = false; // Пароль не обов'язковий при редагуванні
    document.getElementById("sup-submit-btn").textContent = "Оновити";
    document.getElementById("sup-cancel-btn").classList.remove("hidden");
    window.scrollTo(0, 0); 
}
function resetSupplierForm() {
    document.getElementById("form-create-supplier").reset();
    document.getElementById("sup-id").value = "";
    document.getElementById("sup-pass").required = true; // Пароль знову обов'язковий
    document.getElementById("sup-submit-btn").textContent = "Створити";
    document.getElementById("sup-cancel-btn").classList.add("hidden");
}
async function deleteSupplier(id) {
    if (!confirm(`ВИДАЛИТИ ПОСТАЧАЛЬНИКА ${id}? Це видалить всі його замовлення поставок!`)) return;
    try { await apiCall(`/suppliers/${id}`, "DELETE"); document.getElementById(`supplier-row-${id}`).remove(); AppCache.suppliers = null; } 
    catch (e) { alert(`Помилка: ${e.message}`); }
}

// --- Менеджер: Вкладка "Поставки" (CRUD) ---
async function loadManagerSupplyOrders(container) {
    container.innerHTML = `
        <div class="crud-form"><h3>Додати замовлення поставки (від імені Менеджера)</h3><form id="form-create-supply">
            <div class="form-group"><label>Постачальник</label><select id="sup-supplier" required>${AppCache.suppliers.map(s => `<option value="${s.supplier_id}">${s.name}</option>`).join('')}</select></div>
            <div class="form-group"><label>Квітка</label><select id="sup-flower" required>${AppCache.flowers.map(f => `<option value="${f.flower_id}">${f.name} (${f.color || 'без кольору'})</option>`).join('')}</select></div>
            <div class="form-group"><label>Кількість</label><input type="number" id="sup-qty" required></div>
            <div class="form-group"><label>Ціна (загальна)</label><input type="number" id="sup-price" step="0.01" required></div>
            <div class="form-group"><label>Дата замовлення</label><input type="date" id="sup-order-date" required></div>
            <div class="form-group"><label>Дата поставки</label><input type="date" id="sup-delivery-date" required></div>
            <button type="submit" class="full-width">Створити поставку</button></form></div>
        <div class="filters"><label>Фільтр:</label><select id="supply-status-filter"><option value="">Всі</option><option value="pending">Очікуються</option><option value="delivered">Доставлені</option></select></div>
        <div id="supply-orders-table"></div>`;
    const tableContainer = document.getElementById("supply-orders-table");

    const orderDateInput = document.getElementById("sup-order-date");
    const deliveryDateInput = document.getElementById("sup-delivery-date");

    // Блокуємо вибір дати поставки, яка раніше дати замовлення
    if (orderDateInput && deliveryDateInput) {
        orderDateInput.addEventListener("change", (e) => {
            deliveryDateInput.min = e.target.value;
            
            // Якщо поточна дата поставки менша за нову дату замовлення -> скидаємо її на дату замовлення
            if (deliveryDateInput.value && deliveryDateInput.value < e.target.value) {
                deliveryDateInput.value = e.target.value;
            }
        });
    }

    const fetchAndRenderSupplies = async (status = "") => {
        tableContainer.innerHTML = "<p>Завантаження поставок...</p>";
        try {
            const supplies = await apiCall(`/supply-orders?status=${status}`);
            if (supplies.length === 0) { tableContainer.innerHTML = "<p>Поставок не знайдено.</p>"; return; }
            let table = `<table><tr><th>ID</th><th>Постачальник</th><th>Квітка</th><th>К-сть</th><th>Ціна</th><th>Дата Замовл.</th><th>Дата Поставки</th><th>Дії</th></tr>`;
            supplies.forEach(s => {
                table += `<tr id="supply-row-${s.order_id}">
                    <td>${s.order_id}</td><td>${s.supplier_name || 'N/A'}</td><td>${s.flower_name || 'N/A'}</td><td>${s.quantity}</td>
                    <td>${s.price.toFixed(2)} грн</td><td>${s.order_date}</td><td>${s.delivery_date}</td>
                    <td><button class="button-danger" onclick="deleteSupplyOrder(${s.order_id})">Видалити</button></td></tr>`;
            });
            tableContainer.innerHTML = table + "</table>";
        } catch (e) { tableContainer.innerHTML = `<p class="error">${e.message}</p>`; }
    };
    document.getElementById("supply-status-filter").addEventListener("change", (e) => fetchAndRenderSupplies(e.target.value));
    document.getElementById("form-create-supply").addEventListener("submit", async (e) => {
        e.preventDefault();
        const data = { supplier_id: parseInt(document.getElementById("sup-supplier").value), flower_id: parseInt(document.getElementById("sup-flower").value), quantity: parseInt(document.getElementById("sup-qty").value), price: parseFloat(document.getElementById("sup-price").value), order_date: document.getElementById("sup-order-date").value, delivery_date: document.getElementById("sup-delivery-date").value };
        try {
            await apiCall("/supply-orders", "POST", data);
            alert("Поставку створено!");
            fetchAndRenderSupplies(document.getElementById("supply-status-filter").value);
        } catch (error) { alert(`Помилка: ${error.message}`); }
    });
    fetchAndRenderSupplies();
}
async function deleteSupplyOrder(id) {
    if (!confirm(`Видалити замовлення поставки ${id}?`)) return;
    try { await apiCall(`/supply-orders/${id}`, "DELETE"); document.getElementById(`supply-row-${id}`).remove(); } 
    catch (e) { alert(`Помилка: ${e.message}`); }
}

// --- Менеджер: Вкладка "Доставки" (CRUD) ---
async function loadManagerAllDeliveries(container) {
    const pendingOrders = AppCache.pending_orders || [];
    // Фільтруємо співробітників, залишаємо тільки кур'єрів
    const couriers = AppCache.employees.filter(e => e.role === 'courier');
    
    // Мапа для швидкого пошуку дати замовлення при створенні нового
    const ordersMap = {};
    pendingOrders.forEach(o => ordersMap[o.order_id] = o.order_date);

    // Генеруємо опції для форми створення
    const orderOptions = pendingOrders
        .map(o => `<option value="${o.order_id}">ID ${o.order_id} (${o.customer_name})</option>`)
        .join('');
    
    // Генеруємо опції для вибору кур'єра (для форми створення)
    const courierOptions = couriers
        .map(c => `<option value="${c.employee_id}">${c.name}</option>`)
        .join('');

    container.innerHTML = `
        <div class="crud-form">
            <h3>Призначити доставку (Створити)</h3>
            <form id="form-create-delivery">
                <div class="form-group">
                    <label>Замовлення</label>
                    <select id="del-order" required>
                        <option value="" disabled selected>Оберіть замовлення...</option>
                        ${orderOptions}
                    </select>
                </div>
                <div class="form-group">
                    <label>Кур'єр</label>
                    <select id="del-courier" required>${courierOptions}</select>
                </div>
                <div class="form-group">
                    <label>Дата доставки</label>
                    <input type="date" id="del-date" required>
                </div>
                <button type="submit">Призначити</button>
            </form>
            <div id="create-delivery-result" class="result-message"></div>
        </div>
    
        <div class="filters">
            <label>Фільтр:</label>
            <select id="delivery-status-filter">
                <option value="">Всі</option>
                <option value="in_transit">В дорозі</option>
                <option value="delivered">Доставлено</option>
                <option value="failed">Не вдалось</option>
            </select>
        </div>
        <div id="all-deliveries-table"></div>
    `;
    
    const tableContainer = document.getElementById("all-deliveries-table");

    // --- ЛОГІКА ДЛЯ ФОРМИ СТВОРЕННЯ ---
    const orderSelect = document.getElementById("del-order");
    const dateInput = document.getElementById("del-date");

    if (orderSelect && dateInput) {
        orderSelect.addEventListener("change", (e) => {
            const date = ordersMap[e.target.value];
            if (date) {
                dateInput.min = date; // Блокуємо минуле
                if (dateInput.value && dateInput.value < date) dateInput.value = date;
            }
        });
    }

    // --- ФУНКЦІЯ РЕНДЕРИНГУ ТАБЛИЦІ ---
    const fetchAndRenderDeliveries = async (status = "") => {
        tableContainer.innerHTML = "<p>Завантаження...</p>";
        try {
            const tasks = await apiCall(`/delivery/all?status=${status}`); 
            if (tasks.length === 0) {
                tableContainer.innerHTML = "<h3>Всі доставки</h3><p>Список порожній.</p>";
                return;
            }
            
            let table = `<h3>Всі доставки</h3><table><tr>
                <th>ID</th><th>Замовл.</th><th>Дата доставки</th><th>Кур'єр</th>
                <th>Клієнт</th><th>Статус</th><th>Дії</th>
            </tr>`;
            
            tasks.forEach(task => {
                // 1. ВИПРАВЛЕННЯ КУР'ЄРА: Генеруємо список для КОЖНОГО рядка окремо
                // Використовуємо String(), щоб точно порівняти "5" і 5
                const courierSelect = couriers.map(c => {
                    const isSelected = String(c.employee_id) === String(task.employee_id);
                    return `<option value="${c.employee_id}" ${isSelected ? 'selected' : ''}>${c.name}</option>`;
                }).join('');

                // 2. СТАТУСИ
                const statusSelect = ['in_transit', 'delivered', 'failed'].map(s => 
                    `<option value="${s}" ${s === task.status ? 'selected' : ''}>${s}</option>`
                ).join('');
                
                // 3. ДАТА: Додаємо min="${task.order_date}"
                // Тепер у таблиці не можна вибрати дату раніше дати замовлення
                table += `
                    <tr id="delivery-row-${task.delivery_id}">
                        <td>${task.delivery_id}</td>
                        <td>ID ${task.order_id} <br><small>(від ${task.order_date})</small></td>
                        <td>
                            <input type="date" 
                                   value="${task.delivery_date}" 
                                   min="${task.order_date}" 
                                   onchange="updateDelivery(${task.delivery_id}, 'delivery_date', this.value)">
                        </td>
                        <td>
                            <select onchange="updateDelivery(${task.delivery_id}, 'employee_id', this.value)">
                                ${courierSelect}
                            </select>
                        </td>
                        <td>${task.customer_name}<br><small>${task.customer_address}</small></td>
                        <td>
                            <select onchange="updateDelivery(${task.delivery_id}, 'status', this.value)">
                                ${statusSelect}
                            </select>
                        </td>
                        <td><button class="button-danger" onclick="deleteDelivery(${task.delivery_id})">Видалити</button></td>
                    </tr>
                `;
            });
            tableContainer.innerHTML = table + "</table>";
        } catch (e) {
            tableContainer.innerHTML = `<p class="error">${e.message}</p>`;
        }
    };
    
    document.getElementById("delivery-status-filter").addEventListener("change", (e) => fetchAndRenderDeliveries(e.target.value));

    // Обробник форми створення (залишається тим самим, скорочено для ясності)
    document.getElementById("form-create-delivery").addEventListener("submit", async (e) => {
        e.preventDefault();
        const data = {
            order_id: parseInt(document.getElementById("del-order").value),
            employee_id: parseInt(document.getElementById("del-courier").value),
            delivery_date: document.getElementById("del-date").value,
        };
        try {
            await apiCall("/delivery", "POST", data);
            alert("Доставку призначено!");
            AppCache.pending_orders = await apiCall("/orders?status=pending"); // Оновити кеш
            loadManagerAllDeliveries(container); // Перезавантажити сторінку
        } catch (error) { alert(error.message); }
    });

    fetchAndRenderDeliveries();
}

async function updateDelivery(id, field, value) {
    const body = {};
    body[field] = value;
    if (field === 'employee_id' || field === 'order_id') {
        body[field] = parseInt(value);
    }
    
    try {
        await apiCall(`/delivery/${id}`, "PUT", body);
        const row = document.getElementById(`delivery-row-${id}`);
        row.style.backgroundColor = "#e0f0e9";
        setTimeout(() => { row.style.backgroundColor = ""; }, 1000);
        if(field === 'status') {
            // Якщо статус змінився, можливо треба оновити і вкладку замовлень, але тут просто ререндеримо поточну
             // loadManagerAllOrders(document.getElementById("tab-orders")); // Це викликало б помилку, якщо ми не на тій вкладці
        }
    } catch(e) {
        alert(`Помилка оновлення: ${e.message}`);
        // Якщо бекенд відхилив дату (бо вона в минулому), треба повернути старе значення.
        // Найпростіше — перезавантажити таблицю.
        const filterVal = document.getElementById("delivery-status-filter").value;
        // Тут ми не маємо доступу до fetchAndRenderDeliveries напряму, бо вона всередині loadManagerAllDeliveries.
        // Тому просто перезавантажуємо всю вкладку
        // loadManagerAllDeliveries(document.getElementById("tab-deliveries")); 
    }
}

async function updateDelivery(id, field, value) {
    const body = {};
    body[field] = value;
    if (field === 'employee_id' || field === 'order_id') {
        body[field] = parseInt(value);
    }
    
    try {
        await apiCall(`/delivery/${id}`, "PUT", body);
        const row = document.getElementById(`delivery-row-${id}`);
        row.style.backgroundColor = "#e0f0e9";
        setTimeout(() => { row.style.backgroundColor = ""; }, 1000);
        if(field === 'status') {
            loadManagerAllOrders(document.getElementById("tab-orders"));
        }
    } catch(e) {
        alert(`Помилка оновлення: ${e.message}`);
        loadManagerAllDeliveries(document.getElementById("tab-deliveries")); // Відкат
    }
}

async function deleteDelivery(id) {
    if (!confirm(`Видалити доставку ${id}? Замовлення повернеться в статус 'pending' (якщо не було скасовано).`)) return;
    try {
        await apiCall(`/delivery/${id}`, "DELETE");
        document.getElementById(`delivery-row-${id}`).remove();
        AppCache.pending_orders = await apiCall("/orders?status=pending");
    } catch (e) {
        alert(`Помилка: ${e.message}`);
    }
}

// --- Менеджер: Посадки, Звіти ---
async function loadManagerPlanting(container) {
    container.innerHTML = "<p>Завантаження даних про посадки...</p>";
    try {
        const [plantings, flowers] = await Promise.all([apiCall("/planting"), apiCall("/flowers")]);
        let flowersOptions = flowers.map(f => `<option value="${f.flower_id}">${f.name} (${f.color || 'без кольору'})</option>`).join('');
        let html = `<div class="crud-form"><h3>Додати нову посадку</h3><form id="form-create-planting">
                    <div class="form-group"><label>Квітка</label><select id="plant-flower" required>${flowersOptions}</select></div>
                    <div class="form-group"><label>Кількість</label><input type="number" id="plant-qty" required></div>
                    <div class="form-group"><label>Метод</label><select id="plant-method" required><option value="seed">Seed</option><option value="cutting">Cutting</option><option value="bulb">Bulb</option></select></div>
                    <div class="form-group"><label>Статус</label><select id="plant-status" required><option value="planted">Planted</option><option value="sprouts">Sprouts</option><option value="growing">Growing</option><option value="ready_to_cut">Ready</option><option value="cut">Cut</option></select></div>
                    <div class="form-group"><label>Дата посадки</label><input type="date" id="plant-date" required></div>
                    <div class="form-group"><label>Очікувана дата зрізу</label><input type="date" id="plant-cut-date" required></div>
                    <button type="submit" class="full-width">Створити посадку</button></form></div>
                    <h3>Поточні посадки</h3><div id="planting-table-container"></div>`;
        container.innerHTML = html;
        renderPlantingTable(document.getElementById("planting-table-container"), plantings, 'manager');

        const plantDateInput = document.getElementById("plant-date");
        const cutDateInput = document.getElementById("plant-cut-date");

        // 1. При зміні дати посадки -> блокуємо минулі дати для зрізу
        plantDateInput.addEventListener("change", (e) => {
            cutDateInput.min = e.target.value;
            
            // Якщо вибрана дата зрізу стала меншою за нову дату посадки - виправляємо
            if (cutDateInput.value && cutDateInput.value < e.target.value) {
                cutDateInput.value = e.target.value;
            }
        });

        document.getElementById("form-create-planting").addEventListener("submit", async (e) => {
            e.preventDefault();
            const data = { flower_id: parseInt(document.getElementById("plant-flower").value), quantity: parseInt(document.getElementById("plant-qty").value), method: document.getElementById("plant-method").value, status: document.getElementById("plant-status").value, planting_date: document.getElementById("plant-date").value, expected_cut_date: document.getElementById("plant-cut-date").value };
            try {
                await apiCall("/planting", "POST", data); alert("Посадку створено!");
                const newPlantings = await apiCall("/planting");
                renderPlantingTable(document.getElementById("planting-table-container"), newPlantings, 'manager');
            } catch (error) { alert(`Помилка: ${error.message}`); }
        });
    } catch (error) { container.innerHTML = `<p class="error">${error.message}</p>`; }
}
async function loadManagerReports(container) {
    container.innerHTML = "<p>Завантаження звітів...</p>";
    try {
        const [popular, stats, top5] = await Promise.all([
            apiCall("/reports/popular-flowers"), 
            apiCall("/reports/monthly-stats"),   
            apiCall("/reports/top-5-customers")  
        ]);
        let html = "<h3>Топ-5 Клієнтів (Лаб. 4)</h3><table><tr><th>Ім'я</th><th>Загальна сума</th></tr>";
        top5.forEach(c => { html += `<tr><td>${c.customer_name}</td><td>${c.total_sum.toFixed(2)} грн</td></tr>`; });
        html += "</table>";
        html += "<h3 class='mt-20'>Популярні Квіти (View 'PopularFlowers')</h3><table><tr><th>Квітка</th><th>К-сть замовлень</th><th>Сер. ціна</th></tr>";
        popular.forEach(f => { html += `<tr><td>${f.flower_name}</td><td>${f.order_count}</td><td>${f.avg_price.toFixed(2)} грн</td></tr>`; });
        html += "</table>";
        html += "<h3 class='mt-20'>Статистика по місяцях (View 'MonthlySalesStats')</h3><table><tr><th>Місяць</th><th>Квітка</th><th>Продажі</th><th>% місяця</th></tr>";
        stats.forEach(s => {
            html += `<tr><td>${new Date(s.month).toLocaleDateString('uk-UA', {year: 'numeric', month: 'long'})}</td><td>${s.flower_name}</td><td>${s.total_sales.toFixed(2)} грн</td><td>${s.percent_of_month} %</td></tr>`;
        });
        container.innerHTML = html + "</table>";
    } catch (error) { container.innerHTML = `<p class="error">${error.message}</p>`; }
}


// ===============================================
// === ПАНЕЛІ ФЛОРИСТА, КУР'ЄРА, ПОСТАЧАЛЬНИКА
// ===============================================

function renderFloristDashboard() {
    tabsContainer.innerHTML = `<button class="tab-button active" data-tab-target="tab-florist-orders">Завдання</dutton><button class="tab-button" data-tab-target="tab-florist-planting">Посадки</button>`;
    contentContainer.innerHTML = `<div id="tab-florist-orders" class="tab-content active"></div><div id="tab-florist-planting" class="tab-content"></div>`;
    initTabSwitching();
    loadFloristTasks(document.getElementById("tab-florist-orders"));
    loadFloristPlanting(document.getElementById("tab-florist-planting"));
}
function renderCourierDashboard() {
    tabsContainer.innerHTML = ""; 
    contentContainer.innerHTML = `<div id="courier-tasks" class="tab-content active"></div>`;
    loadCourierTasks(document.getElementById("courier-tasks"));
}
// (НОВА ПАНЕЛЬ)
function renderSupplierDashboard() {
    tabsContainer.innerHTML = `<button class="tab-button active" data-tab-target="tab-supplier-supply">Створити Поставку</dutton>`;
    contentContainer.innerHTML = `<div id="tab-supplier-supply" class="tab-content active"></div>`;
    initTabSwitching();
    loadSupplierSupplyOrders(document.getElementById("tab-supplier-supply"));
}


// --- (ОНОВЛЕНО) Завантаження панелі Флориста ---
async function loadFloristPlanting(container) {
    container.innerHTML = "<p>Завантаження даних про посадки...</p>";
    try {
        const plantings = await apiCall("/planting");
        renderPlantingTable(container, plantings, 'florist');
    } catch (error) { container.innerHTML = `<p class="error">${error.message}</p>`; }
}
async function loadFloristTasks(container) {
    container.innerHTML = "<p>Завантаження завдань...</p>";
    try {
        // ВИПРАВЛЕНО: URL змінено з /orders/pending на /orders/florist-tasks
        const orders = await apiCall("/orders/florist-tasks");
        
        if (orders.length === 0) { 
            container.innerHTML = "<h3>Нові замовлення</h3><p>Немає замовлень для збірки.</p>"; 
            return; 
        }
        
        let table = "<h3>Нові замовлення:</h3><table><tr><th>ID</th><th>Дата</th><th>Клієнт</th><th>Склад замовлення</th><th>Статус</th><th>Дії</th></tr>";
        
        orders.forEach(order => {
            let actions = '';
            // Використовуємо правильні статуси
            if (order.status === 'pending') {
                actions = `
                    <div style="display: flex; gap: 5px;">
                        <button onclick="updateOrderStatus(${order.order_id}, 'completed')" style="background-color: #088178;">Виконати</button>
                        <button class="button-danger" onclick="updateOrderStatus(${order.order_id}, 'cancelled')">Провалити</button>
                    </div>
                `;
            } else {
                // Якщо статус вже не pending (наприклад, хтось інший змінив), показуємо текст
                actions = `<span>${order.status}</span>`;
            }

            table += `<tr>
                <td>${order.order_id}</td>
                <td>${order.order_date}</td>
                <td>${order.customer_name}</td>
                <td>${order.items_summary || 'Пусто'}</td>
                <td>${order.status}</td>
                <td>${actions}</td>
            </tr>`;
        });
        container.innerHTML = table + "</table>";
    } catch (error) { container.innerHTML = `<p class="error">${error.message}</p>`; }
}

// --- Завантаження панелі Кур'єра (без змін) ---
async function loadCourierTasks(container) {
    container.innerHTML = "<p>Завантаження призначених доставок...</p>";
    try {
        const tasks = await apiCall("/delivery/my"); 
        if (tasks.length === 0) { container.innerHTML = "<h3>Мої доставки (status: in_transit)</h3><p>Немає активних доставок.</p>"; return; }
        
        let table = "<h3>Мої доставки (status: in_transit):</h3><table><tr><th>ID</th><th>Дата</th><th>Клієнт</th><th>Адреса</th><th>Замовлення</th><th>Сума</th><th>Дії</th></tr>";
        
        tasks.forEach(task => {
            // Використовуємо container.id (рядок), щоб уникнути помилок в onclick
            const containerId = container.id; 
            
            table += `<tr>
                <td>${task.delivery_id}</td>
                <td>${task.delivery_date}</td>
                <td>${task.customer_name}<br><small>${task.customer_phone}</small></td>
                <td>${task.customer_address}</td>
                <td>${task.items_summary || '-'}</td>
                <td>${task.total_price ? task.total_price.toFixed(2) : '0.00'} грн</td>
                <td>
                    <button onclick="updateMyDeliveryStatus(${task.delivery_id}, 'delivered', '${containerId}')">Доставлено</button>
                    <button onclick="updateMyDeliveryStatus(${task.delivery_id}, 'failed', '${containerId}')" class="button-danger">Не вдалося</button>
                </td>
            </tr>`;
        });
        container.innerHTML = table + "</table>";
    } catch (error) { container.innerHTML = `<p class="error">${error.message}</p>`; }
}

// --- (НОВА ФУНКЦІЯ) Завантаження панелі Постачальника ---
async function loadSupplierSupplyOrders(container) {
    
    // Потрібен список квітів з кешу
    const flowersOptions = AppCache.flowers
        .map(f => `<option value="${f.flower_id}">${f.name} (${f.color || 'без кольору'})</option>`)
        .join('');

    container.innerHTML = `
        <div class="crud-form">
            <h3>Створити нову поставку (від свого імені)</h3>
            <form id="form-create-supply-supplier">
                <div class="form-group"><label>Квітка</label><select id="sup-flower" required>${flowersOptions}</select></div>
                <div class="form-group"><label>Кількість</label><input type="number" id="sup-qty" required min="1"></div>
                <div class="form-group"><label>Ціна (загальна)</label><input type="number" id="sup-price" step="0.01" required min="0.01"></div>
                <div class="form-group"><label>Дата замовлення</label><input type="date" id="sup-order-date" required></div>
                <div class="form-group"><label>Дата поставки</label><input type="date" id="sup-delivery-date" required></div>
                <button type="submit" class="full-width">Створити запит на поставку</button>
            </form>
             <div id="create-supply-result" class="result-message"></div>
        </div>
        <p class="note">Менеджер перегляне цей запит на вкладці "Поставки".</p>
    `;

    const orderDateInput = document.getElementById("sup-order-date");
    const deliveryDateInput = document.getElementById("sup-delivery-date");

    // 1. При зміні дати замовлення -> оновлюємо мінімум для доставки
    orderDateInput.addEventListener("change", (e) => {
        deliveryDateInput.min = e.target.value;
        
        // Якщо поточна вибрана дата доставки менша за нову дату замовлення - скидаємо її
        if (deliveryDateInput.value && deliveryDateInput.value < e.target.value) {
            deliveryDateInput.value = e.target.value;
        }
    });

    // 2. (Опціонально) Встановлюємо сьогоднішню дату як мінімум для замовлення
    const today = new Date().toISOString().split('T')[0];
    orderDateInput.min = today;

    document.getElementById("form-create-supply-supplier").addEventListener("submit", async (e) => {
        e.preventDefault();
        const resultDiv = document.getElementById("create-supply-result");
        
        const data = { 
            supplier_id: AppUser.user_id, // (ВАЖЛИВО) Беремо ID з поточного користувача
            flower_id: parseInt(document.getElementById("sup-flower").value), 
            quantity: parseInt(document.getElementById("sup-qty").value), 
            price: parseFloat(document.getElementById("sup-price").value), 
            order_date: document.getElementById("sup-order-date").value, 
            delivery_date: document.getElementById("sup-delivery-date").value 
        };
        
        try {
            await apiCall("/supply-orders-supplier", "POST", data);
            resultDiv.innerHTML = `<p class="success">Поставку успішно створено! Менеджер її побачить.</p>`;
            e.target.reset(); // Очищуємо форму
        } catch (error) { 
            resultDiv.innerHTML = `<p class="error">Помилка: ${error.message}</p>`;
        }
    });
}


// ===============================================
// === ЗАГАЛЬНІ ФУНКЦІЇ-ОБРОБНИКИ (без змін)
// ===============================================

async function updateMyDeliveryStatus(deliveryId, newStatus, containerId) {
    if (!confirm(`Змінити статус доставки ${deliveryId} на '${newStatus}'?`)) return;
    try {
        await apiCall(`/delivery/${deliveryId}/status`, 'PATCH', { status: newStatus });
        alert("Статус оновлено!");
        loadCourierTasks(document.getElementById(containerId)); 
    } catch (error) {
        alert(`Помилка: ${error.message}`);
    }
}

async function updatePlantingStatus(id) {
    const newStatus = document.getElementById(`status-plant-${id}`).value;
    try {
        await apiCall(`/planting/${id}/status`, 'PATCH', { status: newStatus });
        const row = document.getElementById(`plant-row-${id}`);
        row.style.backgroundColor = "#e0f0e9"; 
        setTimeout(() => { row.style.backgroundColor = ""; }, 1000);
    } catch (error) { alert(`Помилка: ${error.message}`); }
}

function renderPlantingTable(container, plantings, role) {
    const statuses = ['planted', 'sprouts', 'growing', 'ready_to_cut', 'cut'];
    let table = `<table><tr><th>ID</th><th>Квітка</th><th>К-сть</th><th>Метод</th><th>Дата посадки</th><th>Дата зрізу</th><th>Статус</th></tr>`;
    plantings.forEach(p => {
        let statusControl = p.status;
        if (role === 'florist' || role === 'manager') {
            const options = statuses.map(s => `<option value="${s}" ${p.status === s ? 'selected' : ''}>${s}</option>`).join('');
            statusControl = `<select id="status-plant-${p.planting_id}" onchange="updatePlantingStatus(${p.planting_id})">${options}</select>`;
        }
        table += `<tr id="plant-row-${p.planting_id}">
            <td>${p.planting_id}</td><td>${p.flower_name || 'N/A'}</td><td>${p.quantity}</td>
            <td>${p.method}</td><td>${p.planting_date}</td><td>${p.expected_cut_date}</td>
            <td>${statusControl}</td>
        </tr>`;
    });
    container.innerHTML = table + "</table>";
}