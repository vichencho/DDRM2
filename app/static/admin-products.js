for (const picker of document.querySelectorAll("[data-brand-picker]")) {
  const form = picker.closest("form");
  const list = form?.querySelector("[data-brand-list]");
  const search = picker.querySelector("[data-brand-search]");
  const addButton = picker.querySelector("[data-brand-add]");
  const status = picker.querySelector("[data-brand-status]");

  if (!form || !list || !search || !addButton || !status) {
    continue;
  }

  const cards = [...list.querySelectorAll("[data-brand-card]")];

  function updateCard(card) {
    const checkbox = card.querySelector("[data-brand-toggle]");
    const selected = checkbox.checked;

    card.hidden = !selected;
    card.classList.toggle("is-selected", selected);
    for (const field of card.querySelectorAll(
      "input:not([data-brand-toggle]), select, textarea",
    )) {
      field.disabled = !selected;
    }
  }

  function addSelectedBrand() {
    const name = search.value.trim();
    const card = cards.find(
      (item) => item.dataset.brandName.toLocaleLowerCase() === name.toLocaleLowerCase(),
    );

    if (!card) {
      status.textContent = "Selecciona una marca existente de la lista.";
      return;
    }

    const checkbox = card.querySelector("[data-brand-toggle]");
    if (checkbox.checked) {
      status.textContent = `${name} ya está agregada al producto.`;
      return;
    }

    checkbox.checked = true;
    updateCard(card);
    card.querySelector("details").open = true;
    card.querySelector("input:not([data-brand-toggle])")?.focus();
    search.value = "";
    status.textContent = `${name} agregada. Configura sus precios e inventario.`;
  }

  for (const card of cards) {
    const checkbox = card.querySelector("[data-brand-toggle]");
    checkbox.addEventListener("change", () => {
      updateCard(card);
      if (!checkbox.checked) {
        status.textContent = `${card.dataset.brandName} retirada del producto.`;
      }
    });
    updateCard(card);
  }

  addButton.addEventListener("click", addSelectedBrand);
  search.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      addSelectedBrand();
    }
  });
}
