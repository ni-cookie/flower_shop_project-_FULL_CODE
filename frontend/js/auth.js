// Этот скрипт используется на index.html и login.html

// --- Элементы со страницы login.html ---
const loginForm = document.getElementById("login-form");
const loginErrorDiv = document.getElementById("login-error");

// --- Элементы со страницы index.html ---
const flowersContainer = document.getElementById("flowers-container");

/**
 * Логика для страницы Входа (login.html)
 */
if (loginForm) {
    loginForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        loginErrorDiv.classList.add("hidden");

        // (ОНОВЛЕНО)
        const username = document.getElementById("login-username").value;
        const password = document.getElementById("login-password").value;

        // FastAPI ожидает Form Data для /token
        const formData = new URLSearchParams();
        // (ОНОВЛЕНО)
        formData.append("username", username);
        formData.append("password", password);

        try {
            // Используем fetch напрямую, т.к. api.js ожидает JSON
            const response = await fetch(API_URL + "/token", {
                method: "POST",
                headers: {
                    "Content-Type": "application/x-www-form-urlencoded",
                },
                body: formData,
            });

            const data = await response.json();

            if (!response.ok) {
                throw new Error(data.detail || "Неверный логин или пароль");
            }

            // Сохраняем токен
            localStorage.setItem("access_token", data.access_token);
            
            // Перенаправляем в приборную панель
            window.location.href = "dashboard.html";

        } catch (error) {
            loginErrorDiv.textContent = `Ошибка: ${error.message}`;
            loginErrorDiv.classList.remove("hidden");
        }
    });
}

/**
 * Логика для Главной страницы (index.html)
 * (apiCall импортирован из api.js)
 */
async function loadPublicFlowers() {
    if (!flowersContainer) return;

    try {
        const flowers = await apiCall("/flowers?in_stock=true"); // [cite: 1384]

        flowersContainer.innerHTML = ""; // Очищаем 'Загрузка...'
        
        if (flowers.length === 0) {
            flowersContainer.innerHTML = "<p>На жаль, квітів немає в наявності.</p>";
            return;
        }

        flowers.forEach(flower => {
            const card = document.createElement("div");
            card.className = "flower-card";
            card.innerHTML = `
                <h3>${flower.name} (${flower.color || 'N/A'})</h3>
                <p><strong>Ціна:</strong> ${flower.price.toFixed(2)} грн</p>
                <p><strong>В наявності:</strong> ${flower.quantity} шт.</p>
                <p><i>${flower.own_greenhouse ? 'Власна теплиця' : ''}</i></p>
            `;
            flowersContainer.appendChild(card);
        });

    } catch (error) {
        flowersContainer.innerHTML = `<p class="error">Не вдалося завантажити квіти: ${error.message}</p>`;
    }
}