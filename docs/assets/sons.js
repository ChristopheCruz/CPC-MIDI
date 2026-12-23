// Les 24 sons de la page d'accueil : on clique, MIDITEST joue, le piano montre
// les touches.  Sans JavaScript, chaque son reste un lien vers son MP3.
(function () {
  var juke = document.getElementById("juke");
  if (!juke || !window.CPC_NOTES || !window.Audio) return;
  var info = document.getElementById("juke-info");
  var accueil = info.textContent;
  var audio = new Audio();
  var actuel = -1, tout = false, image = 0;

  // le piano : cinq octaves, C2 à C7, comme sur l'écran du CPC
  var SVG = "http://www.w3.org/2000/svg", touches = {};
  var piano = document.createElementNS(SVG, "svg");
  piano.setAttribute("viewBox", "0 0 719 112");
  function touche(n, x, l, h, classe) {
    var r = document.createElementNS(SVG, "rect");
    r.setAttribute("x", x); r.setAttribute("y", 0);
    r.setAttribute("width", l); r.setAttribute("height", h);
    r.setAttribute("class", classe);
    touches[n] = r;
    return r;
  }
  var blanches = 0, noires = [];
  for (var n = 36; n <= 96; n++) {
    if ([1, 3, 6, 8, 10].indexOf(n % 12) < 0) {
      piano.appendChild(touche(n, 20 * blanches, 19, 112, "blanche"));
      blanches++;
    } else {
      noires.push(touche(n, 20 * blanches - 7, 13, 66, "noire"));
    }
  }
  noires.forEach(function (r) { piano.appendChild(r); });
  document.getElementById("juke-piano").appendChild(piano);

  // chaque lien devient un bouton
  var sons = Array.prototype.map.call(juke.querySelectorAll("a.son"), function (a, i) {
    var b = document.createElement("button");
    b.type = "button";
    b.className = "son";
    b.innerHTML = a.innerHTML;
    b.setAttribute("aria-pressed", "false");
    b.addEventListener("click", function () {
      tout = false;
      jouer(i === actuel ? -1 : i);
    });
    a.parentNode.replaceChild(b, a);
    return { bouton: b, url: a.href, nom: a.textContent, quoi: a.dataset.quoi, air: a.dataset.air };
  });
  var suite = document.createElement("button");
  suite.type = "button";
  suite.className = "btn ghost juke-tout";
  suite.addEventListener("click", function () {
    var lance = actuel < 0;
    tout = lance;
    jouer(lance ? 0 : -1);
  });
  juke.firstElementChild.appendChild(suite);

  function allumer(t) {
    var tenues = {};
    if (t >= 0) CPC_NOTES[actuel].forEach(function (x) { if (x[0] <= t && t < x[1]) tenues[x[2]] = true; });
    for (var n in touches) touches[n].classList.toggle("on", !!tenues[n]);
  }
  function suivre() {
    allumer(audio.currentTime * 1000);
    image = requestAnimationFrame(suivre);
  }
  function afficher(s) {
    info.textContent = "";
    if (!s) { info.textContent = accueil; return; }
    var a = document.createElement("strong"), b = document.createElement("span");
    a.textContent = s.nom + " : " + s.quoi;
    b.textContent = "♪ " + s.air;
    info.appendChild(a);
    info.appendChild(b);
  }
  function jouer(i) {
    cancelAnimationFrame(image);
    audio.pause();
    if (actuel >= 0) sons[actuel].bouton.setAttribute("aria-pressed", "false");
    actuel = i;
    suite.textContent = i < 0 ? juke.dataset.tout : juke.dataset.stop;
    if (i < 0) { tout = false; allumer(-1); return; }
    sons[i].bouton.setAttribute("aria-pressed", "true");
    afficher(sons[i]);
    audio.src = sons[i].url;
    var p = audio.play();
    if (p) p.catch(function () { if (actuel === i) jouer(-1); });
    suivre();
  }
  audio.addEventListener("ended", function () {
    jouer(tout && actuel + 1 < sons.length ? actuel + 1 : -1);
  });

  // les flèches passent d'un son à l'autre, comme sur le CPC
  juke.addEventListener("keydown", function (e) {
    var i = sons.findIndex(function (s) { return s.bouton === document.activeElement; });
    if (i < 0) return;
    var x0 = sons[0].bouton.offsetLeft;
    var colonne = sons.filter(function (s) { return s.bouton.offsetLeft === x0; }).length;
    var pas = { ArrowUp: -1, ArrowDown: 1, ArrowLeft: -colonne, ArrowRight: colonne }[e.key];
    if (!pas) return;
    e.preventDefault();
    if (sons[i + pas]) sons[i + pas].bouton.focus();
  });
  jouer(-1);
})();
