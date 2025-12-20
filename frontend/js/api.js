// Адрес нашего API
const API_URL = "http://127.0.0.1:8000";

/**
 * Получает токен из localStorage
 */
function getToken() {
    return localStorage.getItem("access_token");
}

/**
 * Главная функция для вызова API.
 * Она автоматически добавляет токен авторизации.
 * @param {string} endpoint - Путь (напр. '/users/me')
 * @param {string} method - 'GET', 'POST', 'PATCH', 'PUT', 'DELETE'
 * @param {object} [body] - Тело запроса для POST/PATCH/PUT
 * @returns {Promise<object>} - JSON-ответ от сервера
 */
async function apiCall(endpoint, method = 'GET', body = null) {
    const token = getToken();
    
    const headers = {
        'Content-Type': 'application/json',
    };
    
    // Добавляем токен, если он есть
    if (token) {
        headers['Authorization'] = `Bearer ${token}`;
    }

    const config = {
        method: method,
        headers: headers,
    };

    if (body) {
        config.body = JSON.stringify(body);
    }

    try {
        const response = await fetch(API_URL + endpoint, config);

        // Если токен невалидный или истек, выходим из системы
        if (response.status === 401) {
            localStorage.removeItem("access_token");
            window.location.href = "login.html";
            throw new Error("Требуется авторизация");
        }

        // --- ИСПРАВЛЕНИЕ НАЧАЛО ---
        // Если статус 204 (No Content), возвращаем null и не парсим JSON
        if (response.status === 204) {
            return null;
        }
        // --- ИСПРАВЛЕНИЕ КОНЕЦ ---
        
        const data = await response.json();

        if (!response.ok) {
            // Передаем ошибку от FastAPI
            throw new Error(data.detail || 'Ошибка API');
        }

        return data; // Успешный результат

    } catch (error) {
        console.error(`API call failed: ${method} ${endpoint}`, error);
        throw error; // Передаем ошибку дальше
    }
}