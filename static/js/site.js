"use strict";

const menuButton = document.querySelector("[data-menu-toggle]");
const menu = document.getElementById("public-links");

if (menuButton && menu) {
    document.documentElement.classList.add("js-menu");
    function toggleMenu(open) {
        menuButton.setAttribute("aria-expanded", String(open));
        menu.classList.toggle("is-open", open);
    }
    menuButton.addEventListener("click", () => {
        toggleMenu(menuButton.getAttribute("aria-expanded") !== "true");
    });
    document.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && menuButton.getAttribute("aria-expanded") === "true") {
            toggleMenu(false);
            menuButton.focus();
        }
    });
}

for (const button of document.querySelectorAll("[data-copy]")) {
    if (!navigator.clipboard) {
        button.hidden = true;
        continue;
    }
    button.addEventListener("click", async () => {
        const source = document.getElementById(button.dataset.copy);
        const status = button.closest("article").querySelector(".copy-status");
        try {
            await navigator.clipboard.writeText(source.textContent);
            status.textContent = "Ответ скопирован.";
        } catch {
            status.textContent = "Не удалось скопировать. Выделите текст и скопируйте его вручную.";
        }
    });
}
