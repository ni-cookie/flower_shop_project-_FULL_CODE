document.addEventListener("DOMContentLoaded", () => {
    const trackForm = document.getElementById("track-form");
    const orderIdInput = document.getElementById("order-id-input");
    const detailsContainer = document.getElementById("order-details-container");
    const errorDiv = document.getElementById("track-error");

    if (trackForm) {
        trackForm.addEventListener("submit", async (e) => {
            e.preventDefault();
            const orderId = orderIdInput.value;
            
            detailsContainer.classList.add("hidden");
            errorDiv.classList.add("hidden");

            if (!orderId) {
                errorDiv.textContent = "Будь ласка, введіть ID замовлення.";
                errorDiv.classList.remove("hidden");
                return;
            }

            try {
                // Використовуємо apiCall, але він може перекинути на login.html при 401/404
                // Для публічної сторінки краще використовувати fetch напряму.
                
                const response = await fetch(`${API_URL}/orders/track/${orderId}`, {
                    method: 'GET',
                    headers: { 'Content-Type': 'application/json' }
                });

                const data = await response.json();

                if (!response.ok) {
                    throw new Error(data.detail || "Помилка отримання даних");
                }

                // Рендеримо результат
                renderOrderDetails(data);

            } catch (error) {
                errorDiv.textContent = `Помилка: ${error.message}. Перевірте ID замовлення.`;
                errorDiv.classList.remove("hidden");
            }
        });
    }
});

function renderOrderDetails(order) {
    const detailsContainer = document.getElementById("order-details-container");
    
    let deliveryInfo = "<p><strong>Статус доставки:</strong> Доставка не призначена.</p>";
    
    if (order.delivery_status) {
        deliveryInfo = `
            <p><strong>Статус доставки:</strong> ${order.delivery_status}</p>
            <p><strong>Кур'єр:</strong> ${order.courier_name || 'Не призначено'}</p>
        `;
    }

    // Оновлений HTML для відображення списку товарів та загальної суми
    detailsContainer.innerHTML = `
        <h3>Інформація про замовлення #${order.order_id}</h3>
        <p><strong>Дата:</strong> ${order.order_date}</p>
        <p><strong>Статус замовлення:</strong> ${order.status}</p>
        <hr>
        <p><strong>Клієнт:</strong> ${order.customer_name}</p>
        <p><strong>Телефон:</strong> ${order.customer_phone}</p>
        <p><strong>Адреса:</strong> ${order.customer_address || 'N/A'}</p>
        <hr>
        <h4>Склад замовлення:</h4>
        <p>${order.items_summary || 'Немає товарів'}</p>
        <p style="font-size: 1.2em; margin-top: 10px;"><strong>Всього до сплати:</strong> ${order.total_price.toFixed(2)} грн</p>
        <hr>
        ${deliveryInfo}
    `;
    detailsContainer.classList.remove("hidden");
}