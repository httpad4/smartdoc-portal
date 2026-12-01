/* Small form helpers shared by the portal pages. */

/** Show (or clear, when `message` is empty) the form's `.field-error` element. */
export function setFieldError(form, message = "") {
  const el = form?.querySelector(".field-error");
  if (!el) return;
  el.textContent = message;
  el.hidden = !message;
}

export const clearFieldError = (form) => setFieldError(form, "");

export const submitButton = (form) => form?.querySelector("button[type=submit]") || null;

/** Run an async action with the submit button disabled, re-enabling it on failure. */
export async function withBusy(form, action) {
  const button = submitButton(form);
  if (button) button.disabled = true;
  try {
    return await action();
  } catch (err) {
    if (button) button.disabled = false;
    throw err;
  }
}
