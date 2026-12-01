const quantityTimers = new WeakMap();

async function saveCartQuantity(form, quantity) {
  const input = form.querySelector('input[name="quantity"]');
  const minimum = Number(input.min);
  const maximum = Number(input.max);
  const currentQuantity = Number(form.dataset.quantity);
  const feedback = form.querySelector("[data-quantity-feedback]");

  if (!Number.isInteger(quantity) || quantity < minimum || quantity > maximum) {
    input.value = String(currentQuantity);
    feedback.textContent = `La cantidad debe estar entre ${minimum} y ${maximum}.`;
    return;
  }
  if (quantity === currentQuantity || form.dataset.busy === "true") {
    return;
  }

  input.value = String(quantity);
  const payload = new FormData(form);
  form.dataset.busy = "true";
  form.querySelectorAll("button, input").forEach((control) => {
    control.disabled = true;
  });

  try {
    const response = await fetch(form.action, {
      method: "POST",
      headers: { Accept: "application/json" },
      body: payload,
    });
    const result = await response.json();
    if (!response.ok) {
      throw new Error(
        typeof result.detail === "string"
          ? result.detail
          : "No se pudo actualizar el carrito.",
      );
    }

    form.dataset.quantity = String(result.product_quantity);
    input.value = String(result.product_quantity);
    form.querySelector("[data-quantity-decrement]").disabled =
      result.product_quantity <= minimum;
    form.querySelector("[data-quantity-increment]").disabled =
      result.product_quantity >= maximum;

    for (const updatedLine of result.lines) {
      const line = Array.from(document.querySelectorAll("[data-cart-line]")).find(
        (candidate) =>
          candidate.dataset.slug === updatedLine.slug &&
          candidate.dataset.brandId === String(updatedLine.brand_id),
      );
      if (!line) {
        continue;
      }
      line.querySelector("[data-cart-unit-price]").textContent =
        `$${updatedLine.unit_price_usd} / Bs. ${updatedLine.unit_price_ves} por unidad`;
      line.querySelector("[data-line-total-usd]").textContent =
        `$${updatedLine.line_total_usd}`;
      line.querySelector("[data-line-total-ves]").textContent =
        `Bs. ${updatedLine.line_total_ves}`;
      line.querySelector("[data-wholesale-note]").hidden =
        !updatedLine.wholesale_applied;
    }
    document.querySelector("[data-cart-total-usd]").textContent =
      `$${result.cart_total_usd}`;
    document.querySelector("[data-cart-total-ves]").textContent =
      `Bs. ${result.cart_total_ves}`;
    const wholesaleCandidateUsd = document.querySelector(
      "[data-wholesale-candidate-usd]",
    );
    const wholesaleCandidateVes = document.querySelector(
      "[data-wholesale-candidate-ves]",
    );
    if (wholesaleCandidateUsd && wholesaleCandidateVes) {
      wholesaleCandidateUsd.textContent = result.candidate_wholesale_total_usd;
      wholesaleCandidateVes.textContent = result.candidate_wholesale_total_ves;
    }
    document.querySelector(".site-nav .cart-count").textContent =
      String(result.cart_count);
    feedback.textContent = "Cantidad actualizada.";
  } catch (error) {
    input.value = String(currentQuantity);
    feedback.textContent = error.message;
  } finally {
    delete form.dataset.busy;
    form.querySelectorAll("button, input").forEach((control) => {
      control.disabled = false;
    });
    form.querySelector("[data-quantity-decrement]").disabled =
      Number(input.value) <= minimum;
    form.querySelector("[data-quantity-increment]").disabled =
      Number(input.value) >= maximum;
  }
}

document.addEventListener("click", (event) => {
  const button = event.target instanceof Element
    ? event.target.closest("[data-quantity-decrement], [data-quantity-increment]")
    : null;
  if (!(button instanceof HTMLButtonElement)) {
    return;
  }

  const form = button.closest("[data-cart-quantity-form]");
  if (!form || form.dataset.busy === "true") {
    return;
  }

  const input = form.querySelector('input[name="quantity"]');
  const step = button.hasAttribute("data-quantity-increment") ? 1 : -1;
  saveCartQuantity(form, Number(input.value) + step);
});

document.addEventListener("input", (event) => {
  const input = event.target;
  if (!(input instanceof HTMLInputElement) || !input.matches(".cart-quantity input[name='quantity']")) {
    return;
  }
  const form = input.closest("[data-cart-quantity-form]");
  if (!form || form.dataset.busy === "true") {
    return;
  }
  clearTimeout(quantityTimers.get(form));
  if (input.value === "") {
    return;
  }
  quantityTimers.set(form, setTimeout(() => {
    saveCartQuantity(form, Number(input.value));
  }, 300));
});

document.addEventListener("change", (event) => {
  const input = event.target;
  if (!(input instanceof HTMLInputElement) || !input.matches(".cart-quantity input[name='quantity']")) {
    return;
  }
  const form = input.closest("[data-cart-quantity-form]");
  if (!form || form.dataset.busy === "true") {
    return;
  }
  clearTimeout(quantityTimers.get(form));
  if (input.value !== "") {
    saveCartQuantity(form, Number(input.value));
  }
});

document.querySelectorAll("[data-cart-quantity-form]").forEach((form) => {
  const input = form.querySelector('input[name="quantity"]');
  form.dataset.quantity = input.value;
});
