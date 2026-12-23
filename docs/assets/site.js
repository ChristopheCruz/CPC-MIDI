// Mobile menu: the nav is always visible without JavaScript.
(function () {
  var btn = document.querySelector(".menu-btn");
  var nav = document.getElementById("nav");
  if (!btn || !nav) return;
  function set(open) {
    nav.classList.toggle("open", open);
    btn.setAttribute("aria-expanded", open ? "true" : "false");
  }
  btn.addEventListener("click", function () { set(!nav.classList.contains("open")); });
  nav.addEventListener("click", function (e) { if (e.target.closest("a")) set(false); });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && nav.classList.contains("open")) { set(false); btn.focus(); }
  });
})();

// Tutorial: copy the Pro Micro program.
(function () {
  var b = document.getElementById("copier");
  var code = document.getElementById("code-source");
  var etat = document.getElementById("etat");
  if (!b || !code) return;
  function choisir() {
    getSelection().selectAllChildren(code);
    etat.textContent = b.dataset.choisi;
  }
  b.addEventListener("click", function () {
    if (!navigator.clipboard) { choisir(); return; }
    navigator.clipboard.writeText(code.textContent).then(function () { etat.textContent = b.dataset.fait; }, choisir);
  });
})();
