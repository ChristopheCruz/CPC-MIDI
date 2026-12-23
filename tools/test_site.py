"""Tests du site (docs/) et des README.

    python tools/test_site.py

Rien à installer : ni le CPC simulé, ni navigateur.  On vérifie que les pages
sont celles que fabrique tools/gen_site.py, que chaque lien, ancre, image, son
et vidéo existe, que les trois langues se répondent, et que ce que le site
affiche (programme du Pro Micro, sons, versions, nombre de tests) est bien ce
qu'il y a dans le dépôt.
"""
import html.parser
import os
import re
import struct
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")
sys.path.insert(0, HERE)
import gen_site as S  # noqa: E402
import gen_sounds  # noqa: E402
import lang as disquettes  # noqa: E402

READMES = {"en": "README.md", "fr": "README.fr.md", "es": "README.es.md"}
VIDES = {"meta", "link", "br", "img", "source", "input", "hr", "circle", "line", "path", "rect", "polygon", "use"}


def lire(*chemin):
    with open(os.path.join(ROOT, *chemin), encoding="utf-8") as fh:
        return fh.read()


def taille_png(chemin):
    with open(chemin, "rb") as fh:
        return struct.unpack(">II", fh.read(24)[16:24])


class Page(html.parser.HTMLParser):
    """Balises bien fermées, identifiants, liens, images, et texte par langue."""

    def __init__(self, texte):
        super().__init__()
        self.pile, self.ids, self.liens, self.images, self.fichiers, self.erreurs = [], [], [], [], [], []
        self.texte = []                       # (langue, texte) hors programme
        self.feed(texte)
        self.close()
        if self.pile:
            self.erreurs.append("jamais fermées : %s" % self.pile)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.append(a["id"])
        if tag == "a":
            self.liens.append(a["href"])
        if tag == "img":
            self.images.append(a)
        for cle in ("src", "poster"):
            if cle in a:
                self.fichiers.append(a[cle])
        if tag == "link" and a.get("rel") in ("icon", "apple-touch-icon", "preload", "stylesheet"):
            self.fichiers.append(a["href"])
        for cle in ("alt", "aria-label", "title", "data-label", "data-quoi", "data-air", "content"):
            if a.get(cle):
                self.texte.append((self.langue(), a[cle]))
        if tag not in VIDES:
            self.pile.append((tag, a.get("lang")))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VIDES:
            self.pile.pop()

    def handle_endtag(self, tag):
        if tag in VIDES:
            return
        if not self.pile or self.pile[-1][0] != tag:
            self.erreurs.append("</%s> ligne %d, attendu %s" % (tag, self.getpos()[0], self.pile[-1:]))
        else:
            self.pile.pop()

    def handle_data(self, data):
        if not {"script", "style", "pre", "code"} & {t for t, _ in self.pile} and data.strip():
            self.texte.append((self.langue(), data))

    def langue(self):
        return next((x for _, x in reversed(self.pile) if x), None)


class Site(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pages = {(lang, k): lire("docs", S.PAGES[lang][k]) for lang in S.PAGES for k in (0, 1)}
        cls.lues = {cle: Page(t) for cle, t in cls.pages.items()}

    def test_a_jour(self):
        """Relancer tools/gen_site.py après avoir changé ses textes, un schéma
        ou le programme du Pro Micro."""
        for chemin, texte in S.pages().items():
            self.assertTrue(lire("docs", chemin) == texte, "docs/%s : relancer tools/gen_site.py" % chemin)

    def test_html(self):
        for cle, p in self.lues.items():
            self.assertEqual(p.erreurs, [], cle)
            self.assertEqual(len(p.ids), len(set(p.ids)), (cle, "identifiant en double"))
            for ref in re.findall(r"url\(#([\w-]+)\)", self.pages[cle]):
                self.assertIn(ref, p.ids, cle)

    def test_liens(self):
        """Chaque lien interne mène à une page et à une ancre qui existent."""
        ids = {os.path.normpath(S.PAGES[lang][k]): set(p.ids) for (lang, k), p in self.lues.items()}
        for (lang, k), p in self.lues.items():
            ici = S.PAGES[lang][k]
            for lien in p.liens:
                if re.match("https?:", lien):
                    self.assertTrue(lien.startswith("https://"), lien)
                    continue
                chemin, _, ancre = lien.partition("#")
                cible = os.path.normpath(os.path.join(os.path.dirname(ici), chemin)) if chemin else os.path.normpath(ici)
                self.assertTrue(os.path.isfile(os.path.join(DOCS, cible)), (ici, lien))
                if ancre:
                    self.assertIn(ancre, ids[cible], (ici, lien))

    def test_images_et_fichiers(self):
        for (lang, k), p in self.lues.items():
            base = os.path.join(DOCS, os.path.dirname(S.PAGES[lang][k]))
            for f in p.fichiers:
                self.assertTrue(os.path.isfile(os.path.join(base, f)), (lang, k, f))
            for img in p.images:
                self.assertTrue(img.get("alt"), img)
                self.assertEqual("%dx%d" % taille_png(os.path.join(base, img["src"])), img["width"] + "x" + img["height"], img["src"])
        self.assertEqual(taille_png(os.path.join(DOCS, "assets", "img", "og-cpc-midi.png")), (1200, 630))

    def test_trois_langues(self):
        """Mêmes sections partout, et chaque page annonce ses deux traductions."""
        for k in (0, 1):
            self.assertEqual(self.lues["fr", k].ids, self.lues["en", k].ids)
            self.assertEqual(self.lues["es", k].ids, self.lues["en", k].ids)
            for lang in S.PAGES:
                t = self.pages[lang, k]
                self.assertIn('<html lang="%s">' % lang, t)
                self.assertIn('<link rel="canonical" href="%s">' % S.adresse(S.PAGES[lang][k]), t)
                for x in S.PAGES:
                    self.assertIn('hreflang="%s" href="%s"' % (x, S.adresse(S.PAGES[x][k])), t)

    def test_rien_oublie_en_francais(self):
        """Pas de phrase française restée dans les pages anglaises et espagnoles."""
        francais = re.compile(r"\b(les|des|une|est|avec|pour|dans|sur|qui|du|et|aux|ce|pas|touche|broche)\b", re.I)
        for (lang, k), p in self.lues.items():
            if lang != "fr":
                for l, t in p.texte:
                    if l == lang:
                        self.assertIsNone(francais.search(t), (lang, k, t))

    def test_programme_affiche(self):
        """Le tutoriel montre exactement le programme du Pro Micro."""
        ino = lire("promicro", "promicro.ino")
        for lang in S.PAGES:
            pre = re.search(r'<pre class="code"[^>]*>(.*?)</pre>', self.pages[lang, 1], re.S)[1]
            self.assertEqual(html.unescape(pre), ino, lang)

    def test_sons(self):
        """24 sons à écouter, avec les noms de MIDITEST et l'heure de chaque note."""
        noms = re.findall(r'^nom\d+:\s+db CYAN,"[ \d]\d",BLANC," ([^"]+)",0', lire("src", "sons.asm"), re.M)
        self.assertEqual(len(noms), 24)
        for lang in S.PAGES:
            sons = re.findall(r'<a class="son" href="([^"]+)"[^>]*><b>(\d+)</b> ([^<]+)</a>', self.pages[lang, 0])
            self.assertEqual([int(n) for _, n, _ in sons], list(range(1, 25)))
            self.assertEqual([nom for _, _, nom in sons], [disquettes.mot(nom, lang) for nom in noms])
            for url, _, _ in sons:
                f = os.path.join(DOCS, os.path.dirname(S.PAGES[lang][0]), url)
                self.assertGreater(os.path.getsize(f), 20_000, url)
        self.assertEqual(lire("docs", "assets", "audio", "notes.js"), gen_sounds.notes_js())

    def test_mots_de_l_ecran(self):
        """Pages et README citent l'écran, la disquette et les captures de leur langue."""
        mots = ("SONDE", "CAPTURE", "RECEPTION", "JOUER", "Erreurs", "Sautes", "Molette", "RIEN", "BRUIT", "DEFORME")
        for lang in S.PAGES:
            for t in (self.pages[lang, 0], self.pages[lang, 1], lire(READMES[lang])):
                t = re.sub(r'<pre class="code".*?</pre>', "", t, flags=re.S)
                for mot in mots:
                    if disquettes.mot(mot, lang) != mot:
                        self.assertNotRegex(t, r"\b%s\b" % mot, lang)
                self.assertIn(disquettes.mot("JOUER", lang), t)
                self.assertIn(S.DL + S.disque(lang), t)
                self.assertNotIn("miditest.dsk", t)
                self.assertEqual(set(re.findall(r"assets/img/(\w\w)/", t)), {lang})
                self.assertLessEqual(set(re.findall(r"assets/video/cpc-midi-(\w\w)\.mp4", t)), {lang})
            self.assertTrue(os.path.isfile(disquettes.dsk(lang)))

    def test_versions(self):
        self.assertIn('VERSION = "MIDITEST %s"' % S.VERSION, lire("tools", "test_miditest.py"))
        for lang in S.PAGES:
            self.assertIn("release-%s-" % S.VERSION, lire(READMES[lang]))

    def test_montage_cassette(self):
        """Il ne marche pas : partout où il est montré, c'est écrit."""
        non = {"en": "does not work", "fr": "ne marche pas", "es": "no funciona"}
        for lang in S.PAGES:
            for t in (self.pages[lang, 0], lire(READMES[lang])):
                bloc = t[t.index('id="cassette"'):][:900]
                self.assertIn(non[lang], bloc.lower(), lang)
        self.assertIn(non["fr"], lire("docs", "experiences.md"))

    def test_domaine(self):
        """GitHub lit le nom de domaine dans docs/CNAME : le même que dans les pages."""
        self.assertEqual("https://%s/" % lire("docs", "CNAME").strip(), S.BASE)

    def test_404(self):
        """GitHub la sert à toutes les adresses inconnues : pas de lien relatif."""
        p = Page(lire("docs", "404.html"))
        self.assertEqual(p.erreurs, [])
        self.assertEqual(p.liens, [S.adresse(S.PAGES[x][0]) for x in ("en", "fr", "es")])

    def test_rien_de_personnel(self):
        for chemin in list(S.pages()) + ["experiences.md"]:
            t = lire("docs", chemin)
            self.assertIsNone(re.search(r"[\w.+-]+@[\w-]+\.\w+|[A-Z]:\\Users|/home/\w|/mnt/[a-z]/", t), chemin)


class Readme(unittest.TestCase):
    def test_images(self):
        """Les six captures, le câblage et le montage cassette, dans la bonne langue."""
        for lang, nom in READMES.items():
            images = re.findall(r"!\[[^\]]+\]\((docs/[^)]+)\)", lire(nom))
            for f in images:
                self.assertTrue(os.path.isfile(os.path.join(ROOT, f)), (nom, f))
            suffixe = "" if lang == "fr" else "-" + lang
            for f in ["%s/%s" % (lang, x) for x in ("menu", "jouer", "sonde", "capture", "trace", "reception")] + ["cablage" + suffixe, "cassette" + suffixe]:
                self.assertIn("docs/assets/img/%s.png" % f, images, nom)

    def test_liens(self):
        """Les liens vers le site et vers les fichiers du dépôt existent."""
        for nom in list(READMES.values()) + ["docs/experiences.md"]:
            t = lire(nom)
            for lien in re.findall(r"\]\(([^)]+)\)", t):
                if lien.startswith(S.BASE):
                    chemin, _, ancre = lien[len(S.BASE):].partition("#")
                    f = os.path.join("docs", chemin, "index.html" if chemin.endswith("/") or not chemin else "")
                    self.assertTrue(os.path.isfile(os.path.join(ROOT, f.rstrip("/"))), (nom, lien))
                    if ancre:
                        self.assertIn('id="%s"' % ancre, lire(f.rstrip("/")), (nom, lien))
                elif lien.startswith("#"):
                    self.assertIn('id="%s"' % lien[1:], t, (nom, lien))
                elif not lien.startswith("https://"):
                    self.assertTrue(os.path.exists(os.path.join(ROOT, os.path.dirname(nom), lien)), (nom, lien))

    def test_nombre_de_tests(self):
        """Les nombres annoncés sont ceux des fichiers."""
        n = {f: len(re.findall(r"^    def test_", lire("tools", f + ".py"), re.M))
             for f in ("test_miditest", "test_loader", "test_promicro", "test_lang", "test_site")}
        for nom in READMES.values():
            dits = {f: int(k) for f, k in re.findall(r"python tools/(test_\w+)\.py .*?\((\d+) ", lire(nom))}
            self.assertEqual(dits, n, nom)
        cpc = sum(n.values()) - n["test_site"]
        for lang in S.PAGES:
            self.assertRegex(lire("docs", S.PAGES[lang][0]), r"\b%d (tests|pruebas)" % cpc)


if __name__ == "__main__":
    unittest.main()
