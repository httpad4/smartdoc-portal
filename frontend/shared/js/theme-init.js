/* Runs before the page paints so there is no light/dark flash. Classic script on purpose. */
(function () {
  var t = "light";
  try { t = localStorage.getItem("sd-theme") || "light"; } catch (e) {}
  document.documentElement.dataset.theme = t === "dark" ? "dark" : "light";
})();
