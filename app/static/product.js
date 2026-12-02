function initProductDetail(root) {
  const brandSelect = root.querySelector("#brand-id");
  if (!brandSelect) {
    return;
  }
  const wholesalePrice = root.querySelector("#detail-wholesale-usd");
  const wholesalePriceVes = root.querySelector("#detail-wholesale-ves");
  const retailComparison = root.querySelector("#detail-retail-comparison");
  const stockNote = root.querySelector("#detail-stock-note");
  const brandImage = root.querySelector("#product-brand-image");
  const imagePlaceholder = root.querySelector("[data-product-placeholder]");
  const generalImage = brandImage?.dataset.generalImage ?? "";
  const quantity = root.querySelector("#quantity");
  const addButton = root.querySelector("#add-to-cart-button");
  const decrementButton = root.querySelector("[data-quantity-decrement]");
  const incrementButton = root.querySelector("[data-quantity-increment]");

  function syncQuantityButtons() {
    const stockLimit = Math.min(Number(quantity.max), 99);
    const currentQuantity = Number(quantity.value);
    decrementButton.disabled = currentQuantity <= Number(quantity.min);
    incrementButton.disabled = currentQuantity >= stockLimit;
  }

  decrementButton.addEventListener("click", () => {
    quantity.stepDown();
    syncQuantityButtons();
  });
  incrementButton.addEventListener("click", () => {
    quantity.stepUp();
    syncQuantityButtons();
  });
  quantity.addEventListener("input", syncQuantityButtons);
  syncQuantityButtons();

  brandSelect.addEventListener("change", () => {
    const option = brandSelect.selectedOptions[0];
    const stock = Number(option.dataset.stock);
    wholesalePrice.textContent = `$${option.dataset.wholesale}`;
    wholesalePriceVes.textContent =
      `Bs. ${option.dataset.wholesaleVes} · Precio al mayor`;
    const difference = option.dataset.difference;
    const differenceLabel = difference.startsWith("-")
      ? `-$${difference.slice(1)}`
      : `+$${difference}`;
    const gain = option.dataset.gainPercent
      ? `${option.dataset.gainPercent}%`
      : "No calculable";
    retailComparison.textContent =
      `Al detal: $${option.dataset.retail} / Bs. ${option.dataset.retailVes} · ` +
      `Diferencia detal−mayor: ${differenceLabel} USD · ` +
      `Ganancia potencial: ${gain}`;
    if (brandImage && imagePlaceholder) {
      const selectedImage = option.dataset.image || generalImage;
      const productName =
        root.querySelector("#product-detail-title")?.textContent ?? "";
      brandImage.alt = `${productName} · ${option.dataset.brand}`;
      if (selectedImage) {
        brandImage.src = selectedImage;
        brandImage.hidden = false;
        imagePlaceholder.hidden = true;
      } else {
        brandImage.removeAttribute("src");
        brandImage.hidden = true;
        imagePlaceholder.hidden = false;
      }
    }
    stockNote.textContent = stock
      ? `${stock} unidades disponibles de ${option.dataset.brand}`
      : "Agotado por ahora";
    quantity.max = String(Math.min(stock, 99));
    quantity.value = stock ? "1" : "0";
    addButton.disabled = stock < 1;
    syncQuantityButtons();
  });
}

initProductDetail(document);

const floatingCart = document.querySelector(".floating-cart");
const floatingCartCount = floatingCart?.querySelector(".floating-cart-count");
const headerCartCount = document.querySelector(".site-nav .cart-count");

function updateCartSummary(count) {
  if (!floatingCart || !floatingCartCount || !headerCartCount) {
    return;
  }
  floatingCartCount.textContent = String(count);
  floatingCart.setAttribute("aria-label", `Ver carrito (${count})`);
  floatingCart.hidden = count === 0;
  headerCartCount.textContent = String(count);
}

function applyCatalogQuantity(cardControl, quantity) {
  const addButton = cardControl.querySelector("[data-cart-add]");
  const stepper = cardControl.querySelector("[data-cart-stepper]");
  const quantityInput = cardControl.querySelector("[data-cart-quantity]");
  const incrementButton = cardControl.querySelector("[data-cart-increment]");
  const stock = Number(cardControl.dataset.stock);
  cardControl.dataset.quantity = String(quantity);
  quantityInput.value = String(quantity);
  quantityInput.disabled = false;
  addButton.disabled = stock < 1;
  addButton.hidden = quantity > 0 || stock < 1;
  stepper.hidden = quantity === 0;
  incrementButton.disabled = quantity >= Math.min(stock, 99);
}

function syncCatalogQuantity(slug, brandId, quantity) {
  document.querySelectorAll("[data-catalog-cart]").forEach((cardControl) => {
    if (cardControl.dataset.slug === slug && cardControl.dataset.brandId === String(brandId)) {
      applyCatalogQuantity(cardControl, quantity);
    }
  });
}

if (floatingCart && floatingCartCount && headerCartCount) {
  document.addEventListener("submit", async (event) => {
    const form = event.target;
    if (!(form instanceof HTMLFormElement) || form.id !== "add-to-cart-form") {
      return;
    }

    event.preventDefault();
    const button = form.querySelector('button[type="submit"]');
    if (!button || button.disabled) {
      return;
    }
    const buttonLabel = button.querySelector("[data-add-label]") ?? button;
    const originalText = buttonLabel.textContent;
    button.disabled = true;
    buttonLabel.textContent = "Agregando…";

    try {
      const response = await fetch(form.action, {
        method: "POST",
        headers: { Accept: "application/json" },
        body: new FormData(form),
      });
      const result = await response.json();
      if (!response.ok) {
        throw new Error(result.detail ?? "No se pudo agregar el producto.");
      }
      updateCartSummary(result.cart_count);
      const formData = new FormData(form);
      const slug = new URL(form.action, location.href).pathname.split("/").at(-1);
      syncCatalogQuantity(slug, formData.get("brand_id"), result.product_quantity);
      let feedback = form.querySelector("[data-cart-feedback]");
      if (!feedback) {
        feedback = document.createElement("p");
        feedback.dataset.cartFeedback = "";
        feedback.setAttribute("role", "status");
        form.insertAdjacentElement("afterend", feedback);
      }
      feedback.className = "cart-feedback";
      feedback.textContent = "Producto agregado al carrito.";
    } catch (error) {
      let feedback = form.querySelector("[data-cart-feedback]");
      if (!feedback) {
        feedback = document.createElement("p");
        feedback.dataset.cartFeedback = "";
        feedback.setAttribute("role", "alert");
        form.insertAdjacentElement("afterend", feedback);
      }
      feedback.className = "cart-feedback is-error";
      feedback.textContent = error.message;
    } finally {
      button.disabled = false;
      buttonLabel.textContent = originalText;
    }
  });

  async function updateCardQuantity(cardControl, quantity) {
    const currentQuantity = Number(cardControl.dataset.quantity);
    const maximum = Math.min(Number(cardControl.dataset.stock), 99);
    const feedback = cardControl.querySelector("[data-cart-feedback]");
    if (!Number.isInteger(quantity) || quantity < 0 || quantity > maximum) {
      feedback.textContent = `La cantidad debe estar entre 1 y ${maximum}.`;
      cardControl.querySelector("[data-cart-quantity]").value = String(currentQuantity);
      return;
    }
    if (quantity === currentQuantity) {
      return;
    }

    const slug = cardControl.dataset.slug;
    const brandId = cardControl.dataset.brandId;
    const action = quantity === 0
      ? `/cart/items/${slug}/remove`
      : currentQuantity === 0
        ? `/cart/items/${slug}`
        : `/cart/items/${slug}/update`;
    const payload = new FormData();
    payload.set("csrf", cardControl.dataset.csrf);
    payload.set("brand_id", brandId);
    if (quantity > 0) {
      payload.set("quantity", String(quantity));
    }
    cardControl.setAttribute("aria-busy", "true");
    cardControl.querySelectorAll("button, input").forEach((control) => {
      control.disabled = true;
    });

    try {
      const response = await fetch(action, {
        method: "POST",
        headers: { Accept: "application/json" },
        body: payload,
      });
      const result = await response.json();
      if (!response.ok) {
        throw new Error(result.detail ?? "No se pudo actualizar el carrito.");
      }
      applyCatalogQuantity(cardControl, result.product_quantity);
      syncCatalogQuantity(slug, brandId, result.product_quantity);
      updateCartSummary(result.cart_count);
      feedback.textContent = result.product_quantity
        ? "Cantidad actualizada."
        : "Producto eliminado del carrito.";
    } catch (error) {
      cardControl.querySelector("[data-cart-quantity]").value = String(currentQuantity);
      feedback.textContent = error.message;
    } finally {
      cardControl.removeAttribute("aria-busy");
      applyCatalogQuantity(cardControl, Number(cardControl.dataset.quantity));
      cardControl.querySelector("[data-cart-decrement]").disabled = false;
    }
  }

  document.addEventListener("click", (event) => {
    const target = event.target instanceof Element
      ? event.target.closest("[data-cart-add], [data-cart-increment], [data-cart-decrement]")
      : null;
    if (!(target instanceof HTMLButtonElement)) {
      return;
    }
    const cardControl = target.closest("[data-catalog-cart]");
    if (!cardControl || cardControl.getAttribute("aria-busy") === "true") {
      return;
    }
    const currentQuantity = Number(cardControl.dataset.quantity);
    const nextQuantity = target.hasAttribute("data-cart-add")
      ? 1
      : currentQuantity + (target.hasAttribute("data-cart-increment") ? 1 : -1);
    updateCardQuantity(cardControl, nextQuantity);
  });

  const quantityUpdateTimers = new WeakMap();
  document.addEventListener("input", (event) => {
    const target = event.target;
    if (!(target instanceof HTMLInputElement) || !target.matches("[data-cart-quantity]")) {
      return;
    }
    const cardControl = target.closest("[data-catalog-cart]");
    if (!cardControl || cardControl.getAttribute("aria-busy") === "true") {
      return;
    }
    clearTimeout(quantityUpdateTimers.get(cardControl));
    if (target.value === "") {
      return;
    }
    quantityUpdateTimers.set(
      cardControl,
      setTimeout(() => updateCardQuantity(cardControl, Number(target.value)), 300),
    );
  });

  document.addEventListener("change", (event) => {
    const target = event.target;
    if (!(target instanceof HTMLInputElement) || !target.matches("[data-cart-quantity]")) {
      return;
    }
    const cardControl = target.closest("[data-catalog-cart]");
    if (!cardControl || cardControl.getAttribute("aria-busy") === "true") {
      return;
    }
    clearTimeout(quantityUpdateTimers.get(cardControl));
    if (target.value === "") {
      target.value = cardControl.dataset.quantity;
      return;
    }
    updateCardQuantity(cardControl, Number(target.value));
  });
}

const searchForm = document.querySelector(".search-form");
const searchInput = document.querySelector("#catalog-search");
const catalogResults = document.querySelector("#catalog-results");
const searchStatus = document.querySelector("#catalog-search-status");

if (searchForm && searchInput && catalogResults && searchStatus) {
  let searchTimer;
  let searchController;

  async function refreshCatalog() {
    const query = searchInput.value.trim();
    const category = new URL(searchForm.action, location.href).searchParams.get("category")
      ?? new FormData(searchForm).get("category")
      ?? "";
    const params = new URLSearchParams();
    if (query.length >= 3) {
      params.set("q", query);
    }
    if (category) {
      params.set("category", String(category));
    }

    searchController?.abort();
    const controller = new AbortController();
    searchController = controller;
    catalogResults.setAttribute("aria-busy", "true");
    searchStatus.textContent = "Buscando productos…";

    try {
      const url = params.size ? `/?${params}` : "/";
      const response = await fetch(url, {
        headers: { Accept: "text/html" },
        signal: controller.signal,
      });
      if (!response.ok) {
        throw new Error(`No fue posible actualizar el catálogo (${response.status}).`);
      }
      const responseDocument = new DOMParser().parseFromString(
        await response.text(),
        "text/html",
      );
      const nextResults = responseDocument.querySelector("#catalog-results");
      if (!nextResults) {
        throw new Error("La respuesta no contiene los resultados del catálogo.");
      }

      catalogResults.innerHTML = nextResults.innerHTML;
      const resultCount = catalogResults.querySelectorAll(".product-card").length;
      searchStatus.textContent = query.length >= 3
        ? `${resultCount} productos encontrados.`
        : `${resultCount} productos en el catálogo.`;
      history.replaceState(null, "", url);
    } catch (error) {
      if (error.name === "AbortError") {
        return;
      }
      searchStatus.textContent = "No se pudo actualizar el catálogo. Intenta de nuevo.";
      console.error(error);
    } finally {
      if (searchController === controller) {
        catalogResults.setAttribute("aria-busy", "false");
      }
    }
  }

  function scheduleCatalogRefresh() {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(refreshCatalog, 250);
  }

  searchInput.addEventListener("input", scheduleCatalogRefresh);
  searchInput.addEventListener("search", scheduleCatalogRefresh);
  searchForm.addEventListener("submit", (event) => {
    event.preventDefault();
    clearTimeout(searchTimer);
    refreshCatalog();
  });
}

const productModal = document.querySelector("#product-modal");
if (productModal) {
  const modalContent = productModal.querySelector("[data-modal-content]");
  const closeButton = productModal.querySelector("[data-modal-close]");
  let requestController;

  document.addEventListener("click", async (event) => {
    const target = event.target instanceof Element ? event.target : null;
    if (target?.closest("button, input, select, textarea, form")) {
      return;
    }
    const card = target?.closest("[data-product-card]");
    const link =
      target?.closest("a[data-product-modal]") ??
      card?.querySelector("a[data-product-modal]");
    if (
      !link ||
      event.defaultPrevented ||
      event.button !== 0 ||
      event.metaKey ||
      event.ctrlKey ||
      event.shiftKey ||
      event.altKey ||
      link.target === "_blank"
    ) {
      return;
    }

    event.preventDefault();
    requestController?.abort();
    requestController = new AbortController();
    modalContent.textContent = "Cargando detalle del producto…";
    if (!productModal.open) {
      productModal.showModal();
    }

    try {
      const response = await fetch(`${link.pathname}/modal`, {
        headers: { Accept: "text/html" },
        signal: requestController.signal,
      });
      if (!response.ok) {
        throw new Error(`No fue posible cargar el producto (${response.status}).`);
      }
      modalContent.innerHTML = await response.text();
      initProductDetail(modalContent);
    } catch (error) {
      if (error.name === "AbortError") {
        return;
      }
      modalContent.replaceChildren();
      const message = document.createElement("p");
      message.className = "form-error";
      message.setAttribute("role", "alert");
      message.textContent = "No se pudo cargar el detalle del producto.";
      const fallback = document.createElement("a");
      fallback.className = "button button-outline";
      fallback.href = link.href;
      fallback.textContent = "Abrir página del producto";
      modalContent.append(message, fallback);
      console.error(error);
    }
  });

  closeButton.addEventListener("click", () => productModal.close());
  productModal.addEventListener("click", (event) => {
    if (event.target === productModal) {
      productModal.close();
    }
  });
  productModal.addEventListener("close", () => {
    requestController?.abort();
    requestController = undefined;
  });
}
