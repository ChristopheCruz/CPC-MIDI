"""gen_site.py : le site web (docs/), en anglais, français et espagnol.

    python tools/gen_site.py            # les six pages et la page 404
    python tools/gen_site.py --images   # et les schémas en PNG, pour les README

Deux pages par langue : l'accueil et le tutoriel.  Chaque texte est écrit dans
les trois langues au même endroit, par tr(français, anglais, espagnol) : en
changer un, c'est voir les deux autres.  Les schémas sont dans tools/site/, le
programme du Pro Micro est pris dans promicro/, l'heure des notes et les sons
viennent de tools/gen_sounds.py, la vidéo de tools/make_video.py, les captures
de tools/snapshots.py.  tools/test_site.py vérifie que les pages sont à jour.
"""
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")

BASE = "https://cpc-midi.slr-ai.com/"          # l'adresse du site (et docs/CNAME)
GH = "https://github.com/ChristopheCruz/CPC-MIDI"
REL = GH + "/releases/latest"
DL = REL + "/download/"
VERSION = "v1.2"                              # MIDITEST
FIRMWARE = "promicro-v1.1"
PAGES = {   # langue : (accueil, tutoriel)
    "en": ("index.html", "tutorial.html"),
    "fr": ("fr/index.html", "fr/tutoriel.html"),
    "es": ("es/index.html", "es/tutorial.html"),
}
LOCALES = {"en": "en_US", "fr": "fr_FR", "es": "es_ES"}
NOMS = {"en": "English", "fr": "Français", "es": "Español"}
L = "fr"                                      # langue en cours


# --- les textes -------------------------------------------------------------------
def tr(fr, en, es):
    """Le texte dans la langue en cours, avec ses espaces insécables."""
    return typo({"fr": fr, "en": en, "es": es}[L])


def typo(s):
    out, code = [], 0
    for bout in re.split(r"(<[^>]+>)", s):
        if bout.startswith("<"):
            if re.match(r"<(code|pre|kbd)\b", bout):
                code += 1
            elif re.match(r"</(code|pre|kbd)>", bout):
                code -= 1
        elif not code:
            if L == "fr":
                bout = re.sub(r" ([:;?!»])", "\u00a0\\1", bout).replace("« ", "«\u00a0")
            bout = re.sub(r"(\d) (V|k?Ω|µs|ms|s|MHz|%|dB)\b", "\\1\u00a0\\2", bout)
            bout = re.sub(r"(\d) %", "\\1\u00a0%", bout)
            bout = re.sub(r"(\d) ([Nn]ov|[Dd][eé]c|dic)\b", "\\1\u00a0\\2", bout).replace("0 / 1", "0\u00a0/\u00a01")
        out.append(bout)
    return "".join(out)


def E(s):
    """Pour un attribut."""
    return html.escape(re.sub(r"<[^>]+>", "", s), quote=True)


# --- les morceaux de page -----------------------------------------------------------
def lien(url, texte):
    return '<a href="%s">%s</a>' % (url, texte)


def table(tetes, lignes, classe=""):
    th = "".join('<th scope="col">%s</th>' % t for t in tetes)
    corps = "".join("<tr>" + "".join('<td data-label="%s" class="wrapok">%s</td>' % (E(t), c)
                                     for t, c in zip(tetes, li)) + "</tr>\n" for li in lignes)
    return ('<div class="table-wrap%s"><table>\n<thead><tr>%s</tr></thead>\n<tbody>\n%s</tbody></table></div>\n'
            % (classe and " " + classe, th, corps))


def section(sid, titre, corps):
    return ('<section id="%s" aria-labelledby="%s-h">\n<div class="wrap">\n<h2 id="%s-h">%s</h2>\n%s</div>\n</section>\n\n'
            % (sid, sid, sid, titre, corps))


def etapes(*lignes):
    return '<ol class="steps">\n' + "".join("<li>%s</li>\n" % li for li in lignes) + "</ol>\n"


def liste(*lignes):
    return "<ul>\n" + "".join("<li>%s</li>\n" % li for li in lignes) + "</ul>\n"


def cartes(*lignes):
    return '<ul class="grid">\n' + "".join('<li class="card">%s</li>\n' % li for li in lignes) + "</ul>\n"


def ecran(p, nom, alt, titre="", texte="", tot=False):
    """Une capture d'écran de MIDITEST (tools/snapshots.py), dans son cadre."""
    legende = "<figcaption>%s%s</figcaption>" % (titre and "<strong>%s</strong>" % titre, texte) if titre or texte else ""
    return ('<figure class="crt-fig"><div class="crt"><img class="net" src="%sassets/img/%s.png" width="1344" height="864" '
            'alt="%s"%s decoding="async"></div>%s</figure>\n'
            % (p, nom, E(alt), "" if tot else ' loading="lazy"', legende))


# --- les schémas ----------------------------------------------------------------------
MOTS = {    # texte des schémas : (anglais, espagnol)
    "CLAVIER MIDI": ("MIDI KEYBOARD", "TECLADO MIDI"), "câble MIDI": ("MIDI cable", "cable MIDI"),
    "OUT vers IN": ("OUT to IN", "OUT a IN"), "MODULE 6N138": ("6N138 MODULE", "MÓDULO 6N138"),
    "chargeur USB": ("USB charger", "cargador USB"), "prise imprimante": ("printer port", "puerto impresora"),
    "34 contacts": ("34 contacts", "34 contactos"), "19-26 masse": ("19-26 ground", "19-26 masa"),
    "masse": ("ground", "masa"), "2 masse": ("2 ground", "2 masa"), "notes du": ("keyboard", "notas del"),
    "clavier": ("notes", "teclado"), "notes triées": ("clean notes", "notas limpias"),
    "pour plus tard": ("for later", "para más tarde"),
    "masse : une seule suffit": ("ground: any one will do", "masa: basta con una"),
    "prise TAPE": ("TAPE socket", "toma TAPE"), "(cassette)": ("(cassette)", "(casete)"),
    "4,7 kΩ": ("4.7 kΩ", "4,7 kΩ"),
    "NE MARCHE PAS": ("DOES NOT WORK", "NO FUNCIONA"), "gardé parmi les essais": ("kept among the tests", "conservado entre las pruebas"),
    "Clavier": ("Keyboard", "Teclado"), "reçu": ("received", "recibido"), "envoyé": ("sent", "enviado"),
    "millisecondes": ("milliseconds", "milisegundos"), "do + mi": ("C + E", "do + mi"), "do": ("C", "do"),
    "mi": ("E", "mi"), "do relâché": ("C released", "do soltado"), "horloge": ("clock", "reloj"),
    "réveil": ("wake-up", "aviso"), "time code": ("time code", "time code"),
}


def svg(nom, titre):
    """Un schéma de tools/site/, avec ses textes dans la langue en cours."""
    with open(os.path.join(HERE, "site", nom + ".svg"), encoding="utf-8") as fh:
        s = fh.read().strip()
    s = s.replace('id="fl"', 'id="fl-%s"' % nom).replace("url(#fl)", "url(#fl-%s)" % nom)   # deux schémas par page

    def mot(m):
        t = m[1]
        if L != "fr" and t in MOTS:
            t = MOTS[t][0 if L == "en" else 1]
        elif L != "fr" and re.search("[a-zà-ÿ]{2}", t) and t != "2 ms":
            raise SystemExit("gen_site : texte de schéma sans traduction : %r" % t)
        return ">" + typo(t) + "</text>"
    s = re.sub(r">([^<>]+)</text>", mot, s)
    return s.replace("<svg ", '<svg role="img" aria-label="%s" ' % E(titre), 1)


def schema(nom, titre, legende, defile):
    return ('<figure><div class="fig" tabindex="0" role="region" aria-label="%s">\n%s\n</div><figcaption>%s</figcaption></figure>\n'
            % (E(defile), svg(nom, titre), legende))


def schema_cablage():
    return schema(
        "cablage",
        tr("Câblage : le module MIDI reçoit son 5 V et sa masse du Pro Micro, son RX va sur RXI ; TXO du Pro Micro va par 470 ohms sur la broche 11 (BUSY) de la prise imprimante du CPC ; les masses sont communes ; STROBE, broche 1, ira plus tard sur la broche 2",
           "Wiring: the MIDI module takes 5 V and ground from the Pro Micro, its RX goes to RXI; the Pro Micro's TXO goes through 470 ohms to pin 11 (BUSY) of the CPC printer port; grounds are common; STROBE, pin 1, will later go to pin 2",
           "Cableado: el módulo MIDI recibe 5 V y masa del Pro Micro, su RX va a RXI; TXO del Pro Micro va con 470 ohmios al pin 11 (BUSY) del puerto de impresora del CPC; las masas son comunes; STROBE, pin 1, irá más tarde al pin 2"),
        tr("Cartes vues de dessus, prise USB du Pro Micro vers le bas : TXO et RAW sont les plus proches d’elle. Fie-toi aux noms imprimés, l’ordre des broches du module change d’un modèle à l’autre.",
           "Boards seen from above, the Pro Micro’s USB socket at the bottom: TXO and RAW are the closest to it. Trust the printed names, the pin order of the module changes from one model to another.",
           "Placas vistas desde arriba, con el USB del Pro Micro abajo: TXO y RAW son los más cercanos. Fíate de los nombres impresos, el orden de los pines del módulo cambia de un modelo a otro."),
        tr("Schéma de câblage, défilable", "Wiring diagram, scrollable", "Esquema de cableado, desplazable"))


def schema_cassette():
    return schema(
        "cassette",
        tr("Montage cassette, qui ne marche pas : RX du module va par 4,7 kilo-ohms sur la broche 4 (DATA IN) de la prise TAPE du CPC, la masse sur la broche 2",
           "Cassette wiring, which does not work: the module's RX goes through 4.7 kilohms to pin 4 (DATA IN) of the CPC's TAPE socket, ground to pin 2",
           "Montaje por casete, que no funciona: el RX del módulo va con 4,7 kilohmios al pin 4 (DATA IN) de la toma TAPE del CPC, la masa al pin 2"),
        tr("Le montage cassette, tel qu’il a été essayé en novembre.", "The cassette wiring, as it was tried in November.",
           "El montaje por casete, tal como se probó en noviembre."),
        tr("Schéma du montage cassette, défilable", "Cassette wiring diagram, scrollable", "Esquema del montaje por casete, desplazable"))


# --- les 24 sons ------------------------------------------------------------------------
def sons():
    """[(nom, ce que fait la puce, idéal pour, l'air du site)], de 1 à 24."""

    def ici(fr, en, es):
        return tr(fr + " pour cette page", en + ", written for this page", es + " para esta página")
    return [
        (tr("Carré", "Square", "Cuadrada"),
         tr("une voie, volume selon la force de frappe", "one voice, volume follows how hard you play", "una voz, volumen según la fuerza con la que tocas"),
         tr("mélodies", "melodies", "melodías"), tr("Beethoven, Ode à la joie", "Beethoven, Ode to Joy", "Beethoven, Himno a la alegría")),
        (tr("Octave", "Octave", "Octava"),
         tr("deux voies, la deuxième une octave au-dessus", "two voices, the second one octave up", "dos voces, la segunda una octava más arriba"),
         tr("solos", "leads", "solos"), tr("Rossini, Guillaume Tell", "Rossini, William Tell", "Rossini, Guillermo Tell")),
        (tr("Chorus", "Chorus", "Chorus"),
         tr("deux voies un peu désaccordées", "two slightly detuned voices", "dos voces un poco desafinadas"),
         tr("nappes, sons larges", "pads, wide sounds", "fondos, sonidos amplios"), "Greensleeves"),
        (tr("Buzzer", "Buzzer", "Buzzer"),
         tr("enveloppe en dents de scie, à la hauteur de la note", "sawtooth envelope at the pitch of the note", "envolvente en diente de sierra, a la altura de la nota"),
         tr("basses qui grognent", "growling basses", "bajos que gruñen"),
         ici("une basse, écrite", "a bass line", "un bajo, escrito")),
        (tr("Triangle", "Triangle", "Triángulo"),
         tr("enveloppe en triangle", "triangle envelope", "envolvente triangular"),
         tr("basses douces", "soft basses", "bajos suaves"), tr("Frère Jacques", "Frère Jacques", "Frère Jacques")),
        (tr("Sync", "Sync", "Sync"),
         tr("carré et dents de scie à la même hauteur", "square and sawtooth at the same pitch", "cuadrada y diente de sierra a la misma altura"),
         tr("sons riches", "rich sounds", "sonidos ricos"),
         tr("Bach, Toccata et fugue en ré mineur", "Bach, Toccata and Fugue in D minor", "Bach, Tocata y fuga en re menor")),
        (tr("Pincé", "Pluck", "Punteado"),
         tr("carré qui s’éteint en 0,8 s", "square that fades in 0.8 s", "cuadrada que se apaga en 0,8 s"),
         tr("harpe, clavecin", "harp, harpsichord", "arpa, clavecín"),
         tr("Bach, premier prélude du Clavier bien tempéré", "Bach, first prelude of The Well-Tempered Clavier", "Bach, primer preludio de El clave bien temperado")),
        (tr("Bruit", "Noise", "Ruido"),
         tr("bruit qui s’éteint en 0,2 s", "noise that fades in 0.2 s", "ruido que se apaga en 0,2 s"),
         tr("percussions", "percussion", "percusión"), ici("un rythme, écrit", "a beat", "un ritmo, escrito")),
        (tr("Vibrato", "Vibrato", "Vibrato"),
         tr("carré qui se met à trembler après 0,2 s", "square that starts to quiver after 0.2 s", "cuadrada que empieza a temblar a los 0,2 s"),
         tr("mélodies lentes", "slow melodies", "melodías lentas"),
         tr("Tchaïkovski, Le Lac des cygnes ; la molette amène la dernière note", "Tchaikovsky, Swan Lake; the pitch wheel brings in the last note", "Chaikovski, El lago de los cisnes; la rueda trae la última nota")),
        (tr("Écho", "Echo", "Eco"),
         tr("la note, puis deux répétitions de plus en plus douces", "the note, then two softer and softer repeats", "la nota, y dos repeticiones cada vez más suaves"),
         tr("mélodies aérées", "airy melodies", "melodías espaciadas"), tr("Satie, Gymnopédie n° 1", "Satie, Gymnopédie No. 1", "Satie, Gymnopédie n.º 1")),
        (tr("Basse", "Bass", "Bajo"),
         tr("carré, et dents de scie une octave dessous", "square, with a sawtooth one octave below", "cuadrada, y diente de sierra una octava más abajo"),
         tr("lignes de basse", "bass lines", "líneas de bajo"), ici("une ligne funk, écrite", "a funk line", "una línea funk, escrita")),
        (tr("Orgue", "Organ", "Órgano"),
         tr("la note, son octave et la quinte du dessus", "the note, its octave and the fifth above", "la nota, su octava y la quinta de encima"),
         tr("accords tenus, hymnes", "held notes, hymns", "notas largas, himnos"), "Amazing Grace"),
        (tr("Cordes", "Strings", "Cuerdas"),
         tr("trois voies désaccordées, volume qui monte puis redescend en douceur", "three detuned voices, volume that rises then falls gently", "tres voces desafinadas, volumen que sube y baja con suavidad"),
         tr("nappes", "pads", "fondos"), tr("Dvořák, Symphonie du Nouveau Monde", "Dvořák, New World Symphony", "Dvořák, Sinfonía del Nuevo Mundo")),
        (tr("Cloche", "Bell", "Campana"),
         tr("trois partiels qui s’éteignent, les aigus d’abord", "three partials that fade, the high ones first", "tres parciales que se apagan, primero los agudos"),
         tr("carillons", "chimes", "carillones"), tr("le carillon de Westminster", "the Westminster chimes", "el carillón de Westminster")),
        (tr("Quinte", "Fifth", "Quinta"),
         tr("note, quinte et octave", "note, fifth and octave", "nota, quinta y octava"),
         tr("riffs puissants", "power riffs", "riffs potentes"), tr("Beethoven, Cinquième symphonie", "Beethoven, Fifth Symphony", "Beethoven, Quinta sinfonía")),
        (tr("Majeur", "Major", "Mayor"),
         tr("un accord majeur par touche", "one major chord per key", "un acorde mayor por tecla"),
         tr("accompagnements", "backing", "acompañamientos"), ici("une suite d’accords, écrite", "a chord progression", "una serie de acordes, escrita")),
        (tr("Mineur", "Minor", "Menor"),
         tr("un accord mineur par touche", "one minor chord per key", "un acorde menor por tecla"),
         tr("accompagnements", "backing", "acompañamientos"), tr("Chopin, Marche funèbre", "Chopin, Funeral March", "Chopin, Marcha fúnebre")),
        (tr("Arpège", "Arpeggio", "Arpegio"),
         tr("un accord majeur égrené, 46 notes par seconde", "a major chord broken into 46 notes per second", "un acorde mayor desgranado, 46 notas por segundo"),
         tr("le son chiptune par excellence", "the chiptune sound", "el sonido chiptune por excelencia"),
         ici("une suite d’accords, écrite", "a chord progression", "una serie de acordes, escrita")),
        (tr("Arp. min.", "Minor arp.", "Arp. menor"),
         tr("le même en mineur", "the same in minor", "el mismo en menor"),
         tr("ambiances sombres", "dark moods", "ambientes oscuros"),
         ici("une suite d’accords, écrite", "a chord progression", "una serie de acordes, escrita")),
        (tr("Arp. oct.", "Octave arp.", "Arp. octava"),
         tr("la note saute sans cesse d’une octave", "the note keeps jumping one octave", "la nota salta sin parar una octava"),
         tr("basses dansantes", "dance basses", "bajos bailables"), ici("une basse de danse, écrite", "a dance bass", "un bajo de baile, escrito")),
        (tr("Laser", "Laser", "Láser"),
         tr("part deux octaves au-dessus et glisse vers le grave", "starts two octaves up and slides down", "empieza dos octavas más arriba y baja"),
         tr("tirs", "shots", "disparos"), tr("une bataille spatiale", "a space battle", "una batalla espacial")),
        (tr("Pièce", "Coin", "Moneda"),
         tr("deux notes, la deuxième une quarte au-dessus", "two notes, the second one a fourth up", "dos notas, la segunda una cuarta más arriba"),
         tr("bonus", "bonuses", "premios"), tr("une poignée de pièces", "a handful of coins", "un puñado de monedas")),
        (tr("Sirène", "Siren", "Sirena"),
         tr("monte et descend sans fin", "goes up and down forever", "sube y baja sin fin"),
         tr("alarmes", "alarms", "alarmas"), tr("deux notes tenues", "two held notes", "dos notas mantenidas")),
        (tr("Batterie", "Drum kit", "Batería"),
         tr("une percussion par touche, la même à chaque octave", "one drum per key, the same in every octave", "una percusión por tecla, la misma en cada octava"),
         tr("rythmes", "beats", "ritmos"), ici("un rythme, écrit", "a beat", "un ritmo, escrito")),
    ]


# --- l'accueil -----------------------------------------------------------------------------
def accueil(p):
    """-> (titre, description, menu, contenu)."""
    tuto = p + PAGES[L][1]
    menu = [("#sounds", tr("Écouter", "Listen", "Escuchar")), ("#how", tr("Principe", "How it works", "Cómo funciona")),
            ("#wiring", tr("Câblage", "Wiring", "Cableado")), ("#screens", tr("Écrans", "Screens", "Pantallas")),
            ("#download", tr("Télécharger", "Download", "Descargar")), (tuto, tr("Tutoriel", "Tutorial", "Tutorial")),
            ("#attempts", tr("Essais", "Attempts", "Intentos")), ("#dev", tr("Développeurs", "Developers", "Desarrollo"))]
    titre = tr("CPC-MIDI · un clavier MIDI sur Amstrad CPC 6128", "CPC-MIDI · a MIDI keyboard on the Amstrad CPC 6128",
               "CPC-MIDI · un teclado MIDI en el Amstrad CPC 6128")
    desc = tr("Jouer sur un Amstrad CPC 6128 avec un clavier MIDI : un module 6N138, un Arduino Pro Micro et quelques fils sur la prise imprimante. 24 sons chiptune à écouter, schémas, tutoriel complet, disquette et firmware libres.",
              "Play an Amstrad CPC 6128 from a MIDI keyboard: a 6N138 module, an Arduino Pro Micro and a few wires on the printer port. 24 chiptune sounds to hear, diagrams, a full tutorial, free disk image and firmware.",
              "Toca un Amstrad CPC 6128 con un teclado MIDI: un módulo 6N138, un Arduino Pro Micro y unos cables en el puerto de impresora. 24 sonidos chiptune para escuchar, esquemas, tutorial completo, disco y firmware libres.")
    c = """<section class="hero" aria-labelledby="top-title">
<div class="wrap hero-grid">
<div>
<p class="tag">%s</p>
<h1 id="top-title">CPC-MIDI</h1>
<p class="lead">%s</p>
<p>%s</p>
<div class="actions">
<a class="btn" href="%s">%s<small>%s</small></a>
<a class="btn ghost" href="%smiditest.dsk">%s<small>miditest.dsk · %s</small></a>
</div>
<p class="ready" aria-label='%s'>Ready<br>RUN"MIDITEST<br><span class="cursor" aria-hidden="true"></span></p>
</div>
<figure class="crt-fig"><div class="crt"><img src="%sassets/img/cpc-midi.png" width="1280" height="800" alt="%s" fetchpriority="high" decoding="async"></div></figure>
</div>
</section>

""" % (tr("MIDI POUR AMSTRAD CPC 6128", "MIDI FOR THE AMSTRAD CPC 6128", "MIDI PARA AMSTRAD CPC 6128"),
       tr("Joue sur ton Amstrad CPC 6128 avec un clavier MIDI.", "Play your Amstrad CPC 6128 from a MIDI keyboard.",
          "Toca tu Amstrad CPC 6128 con un teclado MIDI."),
       tr("Un module MIDI, un Arduino Pro Micro et quelques fils sur la prise imprimante. Le CPC joue tes notes sur sa puce sonore, avec 24 sons chiptune et la molette de hauteur.",
          "A MIDI module, an Arduino Pro Micro and a few wires on the printer port. The CPC plays your notes on its sound chip, with 24 chiptune sounds and pitch bend.",
          "Un módulo MIDI, un Arduino Pro Micro y unos cables en el puerto de impresora. El CPC toca tus notas en su chip de sonido, con 24 sonidos chiptune y rueda de tono."),
       tuto, tr("Le construire", "Build it", "Constrúyelo"), tr("tutoriel pas à pas", "step-by-step tutorial", "tutorial paso a paso"),
       DL, tr("Télécharger", "Download", "Descargar"), VERSION,
       E(tr('Tape RUN"MIDITEST puis RETURN', 'Type RUN"MIDITEST then RETURN', 'Escribe RUN"MIDITEST y pulsa RETURN')).replace("&quot;", '"'), p,
       E(tr("L’image de lancement de CPC-MIDI : un soleil en forme de prise MIDI se lève sur un clavier de piano",
            "The CPC-MIDI launch picture: a sun shaped like a MIDI socket rises over a piano keyboard",
            "La imagen de inicio de CPC-MIDI: un sol con forma de conector MIDI sale sobre un teclado de piano")))

    # la vidéo et les sons
    c += section("video", tr("Le CPC joue Grieg", "The CPC plays Grieg", "El CPC toca a Grieg"),
        "<p>%s</p>\n" % tr("« Dans l’antre du roi de la montagne », une note à la fois et un son par phrase, avec des percussions dans les blancs.",
                           "“In the Hall of the Mountain King”, one note at a time and one sound per phrase, with drums in the gaps.",
                           "«En la gruta del rey de la montaña», una nota a la vez y un sonido por frase, con percusión en los huecos.") +
        '<figure class="crt-fig video"><div class="crt crt-video"><video controls preload="none" playsinline width="1344" height="864" '
        'poster="%sassets/img/jouer.png" aria-label="%s"><source src="%sassets/video/cpc-midi.mp4" type="video/mp4">%s</video></div>'
        "<figcaption>%s</figcaption></figure>\n" % (
            p, E(tr("Vidéo : MIDITEST joue Grieg", "Video: MIDITEST plays Grieg", "Vídeo: MIDITEST toca a Grieg")), p,
            lien(p + "assets/video/cpc-midi.mp4", tr("Télécharger la vidéo (MP4)", "Download the video (MP4)", "Descargar el vídeo (MP4)")),
            tr("Filmé dans un CPC simulé qui fait tourner le vrai programme : l’image vient de sa mémoire vidéo, le son des valeurs envoyées à la puce.",
               "Filmed in a simulated CPC running the real program: the picture comes from its video memory, the sound from the values sent to the chip.",
               "Grabado en un CPC simulado que ejecuta el programa real: la imagen viene de su memoria de vídeo, el sonido de los valores enviados al chip.")))
    joues = "".join('<li><a class="son" href="%sassets/audio/%02d.mp3" data-n="%d" data-quoi="%s" data-air="%s"><b>%d</b> %s</a></li>\n'
                    % (p, i, i, E(quoi), E(air), i, nom) for i, (nom, quoi, _, air) in enumerate(sons(), 1))
    c += section("sounds", tr("Écoute les 24 sons", "Listen to the 24 sounds", "Escucha los 24 sonidos"),
        "<p>%s</p>\n" % tr("Clique sur un son : MIDITEST joue avec, et le piano montre les touches. Sur le CPC, tu choisis les sons aux flèches ou avec les programmes 1 à 24 de ton clavier.",
                           "Click a sound: MIDITEST plays with it, and the piano shows the keys. On the CPC, you pick the sounds with the arrow keys or with programs 1 to 24 on your keyboard.",
                           "Haz clic en un sonido: MIDITEST toca con él y el piano muestra las teclas. En el CPC, los sonidos se eligen con las flechas o con los programas 1 a 24 de tu teclado.") +
        '<div class="crt juke" id="juke" data-tout="%s" data-stop="%s"><div class="juke-ecran">\n<ol class="juke-liste">\n%s</ol>\n'
        '<p class="juke-info" id="juke-info" role="status">%s</p>\n<div class="juke-piano" id="juke-piano" aria-hidden="true"></div>\n</div></div>\n'
        % (E(tr("Tout écouter", "Play them all", "Escuchar todo")), E(tr("Arrêter", "Stop", "Parar")), joues,
           tr("Choisis un son.", "Pick a sound.", "Elige un sonido.")) +
        '<p class="note">%s</p>\n' % tr("Sons calculés à partir de ce que MIDITEST envoie à la puce, dans un CPC simulé. Un vrai CPC peut sonner un peu autrement. Airs du domaine public, ou écrits pour cette page.",
                                        "Sounds computed from what MIDITEST sends to the chip, in a simulated CPC. A real CPC may sound slightly different. Tunes in the public domain, or written for this page.",
                                        "Sonidos calculados a partir de lo que MIDITEST envía al chip, en un CPC simulado. Un CPC real puede sonar algo distinto. Melodías de dominio público, o escritas para esta página."))

    # le principe
    c += section("how", tr("Le trajet d’une note", "The journey of a note", "El viaje de una nota"),
        cartes("<h3>%s</h3><p>%s</p>" % (tr("1. Le clavier", "1. The keyboard", "1. El teclado"),
                   tr("Il envoie les notes par sa sortie MIDI OUT, mêlées à son horloge : 48 tops par seconde à 120 BPM.",
                      "It sends the notes through its MIDI OUT, mixed with its clock: 48 ticks per second at 120 BPM.",
                      "Envía las notas por su salida MIDI OUT, mezcladas con su reloj: 48 pulsos por segundo a 120 BPM.")),
               "<h3>%s</h3><p>%s</p>" % (tr("2. Le module", "2. The module", "2. El módulo"),
                   tr("Son optocoupleur 6N138 isole le clavier du reste et remet le signal en 0 / 5 V.",
                      "Its 6N138 optocoupler isolates the keyboard from the rest and turns the signal back into 0 / 5 V.",
                      "Su optoacoplador 6N138 aísla el teclado del resto y devuelve la señal a 0 / 5 V.")),
               "<h3>%s</h3><p>%s</p>" % (tr("3. Le Pro Micro", "3. The Pro Micro", "3. El Pro Micro"),
                   tr("Il écoute sans jamais s’arrêter, jette l’horloge, garde les notes en mémoire et les envoie une par une.",
                      "It listens without ever stopping, drops the clock, stores the notes and sends them one at a time.",
                      "Escucha sin parar nunca, descarta el reloj, guarda las notas y las envía de una en una.")),
               "<h3>%s</h3><p>%s</p>" % (tr("4. Le CPC", "4. The CPC", "4. El CPC"),
                   tr("Le programme MIDITEST lit les notes sur la prise imprimante et les joue sur l’AY-3-8912.",
                      "The MIDITEST program reads the notes from the printer port and plays them on the AY-3-8912.",
                      "El programa MIDITEST lee las notas en el puerto de impresora y las toca en el AY-3-8912."))) +
        '<p class="vu">%s</p>\n' % tr("<strong>Essayé sur un vrai CPC 6128</strong> le 22 décembre 2026, avec MIDITEST v1.1 : 7 294 messages reçus du clavier, aucun perdu par le Pro Micro.",
                                      "<strong>Tried on a real CPC 6128</strong> on 22 December 2026, with MIDITEST v1.1: 7,294 messages received from the keyboard, none lost by the Pro Micro.",
                                      "<strong>Probado en un CPC 6128 real</strong> el 22 de diciembre de 2026, con MIDITEST v1.1: 7.294 mensajes recibidos del teclado, ninguno perdido por el Pro Micro.") +
        "<h3>%s</h3>\n<p>%s</p>\n" % (
            tr("Pourquoi un Pro Micro ?", "Why a Pro Micro?", "¿Por qué un Pro Micro?"),
            tr("Le CPC n’a pas de liaison série : MIDITEST lit le signal bit par bit, un toutes les 32 microsecondes. Pendant qu’il joue une note, il n’écoute plus, et ce qui arrive à ce moment-là est perdu. Le Pro Micro, lui, écoute toujours.",
               "The CPC has no serial port: MIDITEST reads the signal bit by bit, one every 32 microseconds. While it plays a note it stops listening, and whatever arrives then is lost. The Pro Micro always listens.",
               "El CPC no tiene puerto serie: MIDITEST lee la señal bit a bit, uno cada 32 microsegundos. Mientras toca una nota deja de escuchar, y lo que llega en ese momento se pierde. El Pro Micro escucha siempre.")) +
        cartes('<span class="chiffre">%s</span><p>%s</p>' % (
                   tr("0 sur 36\u00a0472", "0 out of 36,472", "0 de 36.472"),
                   tr("messages perdus en simulation : jeu très rapide, molette, changements de son.",
                      "messages lost in simulation: very fast playing, pitch wheel, sound changes.",
                      "mensajes perdidos en simulación: tocando muy rápido, con la rueda y cambiando de sonido.")),
               '<span class="chiffre">%s</span><p>%s</p>' % (
                   tr("5 à 17 %", "5 to 17%", "5 al 17 %"),
                   tr("perdus dans le même jeu si le module va droit au CPC, sans Pro Micro.",
                      "lost with the same playing when the module goes straight to the CPC, without the Pro Micro.",
                      "perdidos tocando lo mismo si el módulo va directo al CPC, sin Pro Micro.")),
               '<span class="chiffre">3 ms</span><p>%s</p>' % tr(
                   "de retard sur une note, 9 ms sur la première après une seconde de silence.",
                   "of delay per note, 9 ms on the first one after a second of silence.",
                   "de retraso por nota, 9 ms en la primera tras un segundo de silencio.")))

    # le câblage
    c += section("wiring", tr("Le câblage", "The wiring", "El cableado"),
        schema_cablage() +
        liste(tr("Un module MIDI <strong>6N138</strong>, un <strong>Pro Micro 5 V / 16 MHz</strong>, une résistance de 470 Ω et une fiche pour la prise imprimante du CPC.",
                 "A <strong>6N138</strong> MIDI module, a <strong>5 V / 16 MHz Pro Micro</strong>, one 470 Ω resistor and a connector for the CPC printer port.",
                 "Un módulo MIDI <strong>6N138</strong>, un <strong>Pro Micro de 5 V / 16 MHz</strong>, una resistencia de 470 Ω y un conector para el puerto de impresora del CPC."),
              tr("Le CPC n’est ni ouvert, ni modifié.", "The CPC is neither opened nor modified.", "El CPC ni se abre ni se modifica."),
              tr("Le fil STROBE est facultatif : il servira au synthé à venir.", "The STROBE wire is optional: it is meant for the synth to come.",
                 "El cable STROBE es opcional: servirá para el futuro sintetizador.")) +
        '<div class="actions"><a class="btn" href="%s">%s<small>%s</small></a></div>\n' % (
            tuto, tr("Suivre le tutoriel", "Follow the tutorial", "Seguir el tutorial"),
            tr("matériel, câblage, essais, pannes", "parts, wiring, checks, fixes", "piezas, cableado, pruebas, averías")))

    # les écrans
    c += section("screens", tr("Les écrans de MIDITEST", "MIDITEST’s screens", "Las pantallas de MIDITEST"),
        "<p>%s</p>\n" % tr("Quatre tests, du signal brut jusqu’au jeu.",
                           "Four tests, from the raw signal to playing. The program’s screens are in French.",
                           "Cuatro pruebas, de la señal en bruto hasta tocar. Las pantallas del programa están en francés.") +
        '<div class="gallery">\n' +
        ecran(p, "menu", tr("Le menu de MIDITEST v1.2 : l’image du projet, puis les quatre tests", "The MIDITEST v1.2 menu: the project’s picture, then the four tests",
                            "El menú de MIDITEST v1.2: la imagen del proyecto y las cuatro pruebas"),
              tr("Le menu", "The menu", "El menú"),
              tr("<kbd>1</kbd> à <kbd>4</kbd> lancent un test, <kbd>E</kbd> change d’entrée : BUSY ou cassette.",
                 "<kbd>1</kbd> to <kbd>4</kbd> start a test, <kbd>E</kbd> changes the input: BUSY or cassette.",
                 "<kbd>1</kbd> a <kbd>4</kbd> inician una prueba, <kbd>E</kbd> cambia la entrada: BUSY o casete.")) +
        ecran(p, "jouer", tr("Le test JOUER : la liste des 24 sons, la dernière note, la molette, un clavier de piano et ses touches tenues",
                             "The JOUER test: the list of 24 sounds, the last note, the pitch wheel, a piano keyboard and the held keys",
                             "La prueba JOUER: la lista de los 24 sonidos, la última nota, la rueda de tono, un teclado de piano y las teclas pulsadas"),
              tr("4 · JOUER", "4 · JOUER (play)", "4 · JOUER (tocar)"),
              tr("24 sons, la molette de hauteur, et les touches que tu tiens.", "24 sounds, the pitch wheel, and the keys you hold.",
                 "24 sonidos, la rueda de tono y las teclas que mantienes.")) +
        ecran(p, "sonde", tr("Le test SONDE : 84 fronts sur BUSY, aucun sur la cassette", "The SONDE test: 84 edges on BUSY, none on the cassette input",
                             "La prueba SONDE: 84 flancos en BUSY, ninguno en el casete"),
              tr("1 · SONDE", "1 · SONDE (probe)", "1 · SONDE (sonda)"),
              tr("Le signal arrive-t-il ? Les changements 0 / 1 sont comptés sur les deux entrées.",
                 "Is there a signal? The 0 / 1 changes are counted on both inputs.",
                 "¿Llega la señal? Se cuentan los cambios 0 / 1 en las dos entradas.")) +
        ecran(p, "capture", tr("Le test CAPTURE : 12 octets décodés sur BUSY, impulsions de 32 microsecondes, verdict OK",
                               "The CAPTURE test: 12 bytes decoded on BUSY, 32-microsecond pulses, verdict OK",
                               "La prueba CAPTURE: 12 bytes decodificados en BUSY, impulsos de 32 microsegundos, veredicto OK"),
              tr("2 · CAPTURE", "2 · CAPTURE", "2 · CAPTURE (captura)"),
              tr("Est-il propre ? 205 ms enregistrées, décodées, avec un verdict.", "Is it clean? 205 ms recorded, decoded, with a verdict.",
                 "¿Está limpia? 205 ms grabados, decodificados y con veredicto.")) +
        ecran(p, "trace", tr("Le tracé du signal : un accord de huit notes sur la ligne BUSY", "The signal drawn: an eight-note chord on the BUSY line",
                             "El trazado de la señal: un acorde de ocho notas en la línea BUSY"),
              tr("2 · CAPTURE, touche T", "2 · CAPTURE, T key", "2 · CAPTURE, tecla T"),
              tr("Le signal dessiné, bit par bit : ici un accord de huit notes.", "The signal, drawn bit by bit: here an eight-note chord.",
                 "La señal, dibujada bit a bit: aquí un acorde de ocho notas.")) +
        ecran(p, "reception", tr("Le test RECEPTION : notes, modulation, molette et programme affichés en clair", "The RECEPTION test: notes, modulation, pitch wheel and program in plain text",
                                 "La prueba RECEPTION: notas, modulación, rueda de tono y programa en texto claro"),
              tr("3 · RECEPTION", "3 · RECEPTION", "3 · RECEPTION (recepción)"),
              tr("Que dit le clavier ? Chaque message MIDI en clair.", "What does the keyboard say? Every MIDI message in plain text.",
                 "¿Qué dice el teclado? Cada mensaje MIDI en texto claro.")) + "</div>\n")

    # télécharger
    c += section("download", tr("Télécharger", "Download", "Descargar"),
        table((tr("Fichier", "File", "Archivo"), tr("À quoi il sert", "What it is for", "Para qué sirve")),
              [("<strong>%s</strong>" % lien(DL + "miditest.dsk", "miditest.dsk"),
                tr("La disquette du CPC : MIDITEST %s et son image de lancement. Pour un lecteur Gotek, une vraie disquette ou un émulateur." % VERSION,
                   "The CPC disk: MIDITEST %s and its launch picture. For a Gotek drive, a real disk or an emulator." % VERSION,
                   "El disco del CPC: MIDITEST %s y su imagen de inicio. Para un Gotek, un disco real o un emulador." % VERSION)),
               ("<strong>%s</strong>" % lien(DL + FIRMWARE + ".zip", FIRMWARE + ".zip"),
                tr("Le programme du Pro Micro, à ouvrir dans l’IDE Arduino.", "The Pro Micro program, to open in the Arduino IDE.",
                   "El programa del Pro Micro, para abrirlo en el IDE de Arduino.")),
               ("<strong>%s</strong>" % lien(DL + FIRMWARE + ".hex", FIRMWARE + ".hex"),
                tr("Le même, déjà compilé, pour arduino-cli.", "The same, already compiled, for arduino-cli.", "El mismo, ya compilado, para arduino-cli."))], "fichiers") +
        "<p>%s</p>\n" % tr("Les notes de version et les fichiers plus anciens sont sur la page des %s. Le firmware n’a pas changé depuis la v1.1.",
                           "Release notes and older files are on the %s page. The firmware has not changed since v1.1.",
                           "Las notas de versión y los archivos anteriores están en la página de %s. El firmware no ha cambiado desde la v1.1.")
        % lien(GH + "/releases", "releases"))

    # les essais
    verdicts = {"non": "non", "moyen": "moyen", "oui": "oui"}

    def verdict(cle, texte):
        return '<span class="verdict %s">%s</span>' % (verdicts[cle], texte)
    c += section("attempts", tr("Six essais pour y arriver", "Six attempts to get there", "Seis intentos para lograrlo"),
        table((tr("Date", "Date", "Fecha"), tr("Essai", "Attempt", "Intento"), tr("Résultat", "Result", "Resultado"),
               tr("Ce qu’on a appris", "What it taught", "Lo aprendido")), [
            ("<strong>%s</strong>" % tr("24 nov.", "24 Nov.", "24 nov."),
             tr("Le module directement sur le CPC, par la prise cassette ou BUSY ; tout est décodé par logiciel",
                "The module straight into the CPC, through the cassette socket or BUSY; everything decoded in software",
                "El módulo directamente en el CPC, por la toma de casete o BUSY; todo decodificado por software"),
             verdict("non", tr("Notes ratées", "Missed notes", "Pierde notas")),
             tr("%s ne marche pas, BUSY si. Afficher un message rend le CPC sourd 10 à 60 ms.",
                "%s does not work, BUSY does. Printing a message makes the CPC deaf for 10 to 60 ms.",
                "%s no funciona, BUSY sí. Mostrar un mensaje deja sordo al CPC de 10 a 60 ms.")
             % lien("#cassette", tr("La cassette", "The cassette input", "El casete"))),
            ("<strong>%s</strong>" % tr("25 nov.", "25 Nov.", "25 nov."),
             tr("Ne faire que décoder et jouer, afficher seulement après 1 s de silence", "Only decode and play, draw after 1 s of silence",
                "Solo decodificar y tocar, dibujar tras 1 s de silencio"),
             verdict("moyen", tr("Presque parfait", "Nearly perfect", "Casi perfecto")),
             tr("Il ne rate plus qu’en jeu très rapide.", "It only misses notes in very fast playing.", "Ya solo falla al tocar muy rápido.")),
            ("<strong>%s</strong>" % tr("25 nov.", "25 Nov.", "25 nov."),
             tr("8 sons chiptune, affichage pendant le jeu", "8 chiptune sounds, drawing while playing", "8 sonidos chiptune, dibujando mientras se toca"),
             verdict("non", tr("Erreurs", "Errors", "Errores")),
             tr("Un octet lu à moitié donne un faux statut ; et chaque affichage du firmware réactive les interruptions.",
                "A byte read halfway gives a false status; and every firmware print turns the interrupts back on.",
                "Un byte leído a medias da un estado falso; y cada texto del firmware reactiva las interrupciones.")),
            ("<strong>%s</strong>" % tr("25 nov.", "25 Nov.", "25 nov."),
             tr("Lire les octets même pendant le traitement, tout en logiciel", "Read the bytes even while processing, all in software",
                "Leer los bytes incluso durante el proceso, todo por software"),
             verdict("non", tr("Échec", "Failure", "Fallo")),
             tr("Parfait en simulation, pas sur le vrai CPC : la simulation ne suffit pas.", "Perfect in simulation, not on the real CPC: simulation is not enough.",
                "Perfecto en simulación, no en el CPC real: la simulación no basta.")),
            ("<strong>%s</strong>" % tr("25 nov.", "25 Nov.", "25 nov."),
             tr("MIDITEST v1.1 : retour au récepteur qui marchait, avec les sons", "MIDITEST v1.1: back to the receiver that worked, with the sounds",
                "MIDITEST v1.1: de vuelta al receptor que funcionaba, con los sonidos"),
             verdict("moyen", tr("Limité", "Limited", "Limitado")),
             tr("Relié directement, il perd 5 à 15 % des messages en jeu dense (simulation).", "Wired directly, it loses 5 to 15% of the messages in dense playing (simulation).",
                "Conectado directamente, pierde del 5 al 15 % de los mensajes al tocar denso (simulación).")),
            ("<strong>%s</strong>" % tr("22 déc.", "22 Dec.", "22 dic."),
             tr("Un Pro Micro entre le module et le CPC", "A Pro Micro between the module and the CPC", "Un Pro Micro entre el módulo y el CPC"),
             verdict("oui", tr("Ça marche", "It works", "Funciona")),
             tr("7 294 messages reçus du clavier, aucun perdu par le Pro Micro.", "7,294 messages received from the keyboard, none lost by the Pro Micro.",
                "7.294 mensajes recibidos del teclado, ninguno perdido por el Pro Micro."))]) +
        "<p>%s</p>\n" % tr("Le détail, avec le code et la disquette de chaque étape : %s.", "The details, with the code and the disk of each step: %s (in French).",
                           "Los detalles, con el código y el disco de cada etapa: %s (en francés).")
        % lien(GH + "/blob/main/docs/experiences.md", tr("carnet des expériences", "the experiment log", "el cuaderno de experimentos")) +
        '<h3 id="cassette">%s</h3>\n' % tr("Le montage cassette, pour mémoire", "The cassette wiring, for the record", "El montaje por casete, como recuerdo") +
        '<div class="callout non"><p>%s</p></div>\n' % tr(
            "<strong>Ce montage ne marche pas.</strong> Il est conservé parmi les essais : ne le construis pas pour jouer.",
            "<strong>This wiring does not work.</strong> It is kept among the tests: do not build it to play.",
            "<strong>Este montaje no funciona.</strong> Se conserva entre las pruebas: no lo construyas para tocar.") +
        schema_cassette() +
        "<p>%s</p>\n" % tr(
            "La prise TAPE du CPC est faite pour le son d’un magnétophone. Sur le vrai CPC, les notes y passent mal, alors que le même signal passe bien par BUSY. MIDITEST sait encore l’écouter : <kbd>E</kbd> au menu choisit cette entrée, et les tests SONDE et CAPTURE montrent toujours les deux côte à côte.",
            "The CPC’s TAPE socket was made for the sound of a tape recorder. On the real CPC the notes do not get through it properly, while the same signal gets through BUSY. MIDITEST can still listen to it: <kbd>E</kbd> in the menu selects this input, and the SONDE and CAPTURE tests always show both side by side.",
            "La toma TAPE del CPC está hecha para el sonido de un magnetófono. En el CPC real las notas no pasan bien por ella, mientras que la misma señal sí pasa por BUSY. MIDITEST todavía puede escucharla: <kbd>E</kbd> en el menú elige esta entrada, y las pruebas SONDE y CAPTURE muestran siempre las dos juntas."))

    # développeurs, suite, remerciements
    c += section("dev", tr("Pour les développeurs", "For developers", "Para desarrolladores"),
        "<p>%s</p>\n" % tr("Le programme du CPC est écrit en assembleur Z80 (%s), celui du Pro Micro pour l’IDE Arduino. Les 77 tests tournent sur PC, dans un CPC simulé relié au vrai programme du Pro Micro.",
                           "The CPC program is written in Z80 assembly (%s), the Pro Micro’s for the Arduino IDE. The 77 tests run on a PC, in a simulated CPC wired to the real Pro Micro program.",
                           "El programa del CPC está escrito en ensamblador Z80 (%s), el del Pro Micro para el IDE de Arduino. Las 77 pruebas se ejecutan en un PC, en un CPC simulado conectado al programa real del Pro Micro.")
        % lien("https://github.com/EdouardBERGE/rasm", "rasm") + commandes() +
        "<h3>%s</h3>\n<p>%s</p>\n" % (
            tr("La suite", "What’s next", "Lo que viene"),
            tr("Un <strong>synthé chiptune</strong> pour le CPC, joué depuis le clavier MIDI. Avec le fil STROBE, le CPC viendra chercher les notes quand il sera prêt, et gardera tout son temps pour le son.",
               "A <strong>chiptune synth</strong> for the CPC, played from the MIDI keyboard. With the STROBE wire, the CPC will fetch the notes when it is ready, and keep all its time for the sound.",
               "Un <strong>sintetizador chiptune</strong> para el CPC, tocado desde el teclado MIDI. Con el cable STROBE, el CPC vendrá a buscar las notas cuando esté listo y dedicará todo su tiempo al sonido.")))
    c += section("thanks", tr("Remerciements", "Acknowledgements", "Agradecimientos"),
        '<div class="thanks">\n<div><h3>%s</h3>\n%s</div>\n<div><h3>%s</h3>\n%s</div>\n</div>\n' % (
            tr("Sources", "Sources", "Fuentes"), liste(
                lien("https://learn.sparkfun.com/tutorials/pro-micro--fio-v3-hookup-guide/hardware-overview-pro-micro",
                     tr("Guide SparkFun du Pro Micro", "SparkFun’s Pro Micro guide", "Guía SparkFun del Pro Micro")),
                lien("https://www.cpcwiki.eu/index.php/Connector:Printer_port",
                     tr("CPCWiki, prise imprimante", "CPCWiki, printer port", "CPCWiki, puerto de impresora"))),
            tr("Outils", "Tools", "Herramientas"), liste(
                lien("https://github.com/EdouardBERGE/rasm", "rasm") + tr(", l’assembleur Z80", ", the Z80 assembler", ", el ensamblador Z80"),
                lien("https://github.com/ColinPitrat/caprice32", "Caprice32") + tr(", l’émulateur des essais", ", the emulator used for the tests", ", el emulador de las pruebas"),
                tr("Polices Press Start 2P et VT323, licence OFL", "Press Start 2P and VT323 fonts, OFL license", "Tipografías Press Start 2P y VT323, licencia OFL"))))
    return titre, desc, menu, c


def commandes():
    return """<pre>git clone %s
RASM=%s ./build.sh        # %s
pip install z80
python tools/test_miditest.py       # %s
python tools/test_promicro.py       # %s
python tools/test_loader.py         # %s</pre>
""" % (GH, tr("/chemin/rasm", "/path/to/rasm", "/ruta/rasm"),
       tr("la disquette (build.bat sous Windows)", "the disk (build.bat on Windows)", "el disco (build.bat en Windows)"),
       tr("MIDITEST sur un CPC simulé", "MIDITEST on a simulated CPC", "MIDITEST en un CPC simulado"),
       tr("le firmware, puis toute la chaîne", "the firmware, then the whole chain", "el firmware y toda la cadena"),
       tr("l'écran de lancement", "the launch screen", "la pantalla de inicio"))


# --- le tutoriel ------------------------------------------------------------------------------
def tutoriel(p):
    """-> (titre, description, menu, contenu)."""
    accueil_ = p + PAGES[L][0]
    menu = [(accueil_, tr("Accueil", "Home", "Inicio")), ("#parts", tr("Matériel", "Parts", "Material")),
            ("#program", tr("Programmer", "Program", "Programar")), ("#wire", tr("Câbler", "Wire", "Cablear")),
            ("#disk", tr("Disquette", "Disk", "Disco")), ("#try", tr("Essayer", "Try", "Probar")),
            ("#play", tr("Jouer", "Play", "Tocar")), ("#fix", tr("Pannes", "Fixes", "Averías")),
            ("#how", tr("Principe", "How it works", "Cómo funciona")), ("#code", tr("Programme", "Code", "Código"))]
    titre = tr("Tutoriel CPC-MIDI · un clavier MIDI sur Amstrad CPC 6128", "CPC-MIDI tutorial · a MIDI keyboard on the Amstrad CPC 6128",
               "Tutorial de CPC-MIDI · un teclado MIDI en el Amstrad CPC 6128")
    desc = tr("Le tutoriel complet de CPC-MIDI : matériel, programme du Pro Micro, câblage du module 6N138 sur la prise imprimante, disquette MIDITEST, essais pas à pas, 24 sons et pannes courantes.",
              "The complete CPC-MIDI tutorial: parts, Pro Micro program, wiring the 6N138 module to the printer port, MIDITEST disk, step-by-step checks, 24 sounds and common problems.",
              "El tutorial completo de CPC-MIDI: material, programa del Pro Micro, cableado del módulo 6N138 al puerto de impresora, disco MIDITEST, pruebas paso a paso, 24 sonidos y averías comunes.")
    c = """<section class="hero court" aria-labelledby="top-title">
<div class="wrap">
<p class="tag">%s</p>
<h1 id="top-title">%s</h1>
<p class="lead">%s</p>
<ol class="toc">%s</ol>
</div>
</section>

""" % (tr("TUTORIEL · AMSTRAD CPC 6128", "TUTORIAL · AMSTRAD CPC 6128", "TUTORIAL · AMSTRAD CPC 6128"),
       tr("Du clavier MIDI au CPC", "From MIDI keyboard to CPC", "Del teclado MIDI al CPC"),
       tr("Cinq étapes, avec quelque chose à vérifier à chacune.", "Five steps, with something to check at each one.",
          "Cinco pasos, con algo que comprobar en cada uno."),
       "".join("<li>%s</li>" % lien(a, t) for a, t in (
           ("#program", tr("1. Programmer le Pro Micro", "1. Program the Pro Micro", "1. Programar el Pro Micro")),
           ("#wire", tr("2. Câbler", "2. Wire it", "2. Cablear")),
           ("#disk", tr("3. Préparer la disquette", "3. Prepare the disk", "3. Preparar el disco")),
           ("#try", tr("4. Écouter, sans clavier", "4. Listen, without the keyboard", "4. Escuchar, sin teclado")),
           ("#play", tr("5. Brancher le clavier et jouer", "5. Plug in the keyboard and play", "5. Conectar el teclado y tocar")))))

    # le matériel
    piece, savoir = tr("Pièce", "Part", "Pieza"), tr("Ce qu’il faut savoir", "What to know", "Lo que hay que saber")
    c += section("parts", tr("Le matériel", "The parts", "El material"), table((piece, savoir), [
        ("<strong>Amstrad CPC 6128</strong>",
         tr("Avec un lecteur Gotek, ou une vraie disquette 3 pouces.", "With a Gotek drive, or a real 3-inch disk.", "Con un Gotek, o un disco real de 3 pulgadas.")),
        ("<strong>%s</strong>" % tr("Clavier MIDI", "MIDI keyboard", "Teclado MIDI"),
         tr("Avec une sortie <strong>MIDI OUT</strong> ronde (DIN 5 broches), et son câble.", "With a round <strong>MIDI OUT</strong> socket (5-pin DIN), and its cable.",
            "Con una salida <strong>MIDI OUT</strong> redonda (DIN de 5 pines) y su cable.")),
        ("<strong>%s</strong>" % tr("Module MIDI 6N138", "6N138 MIDI module", "Módulo MIDI 6N138"),
         tr("Broches VCC, GND, RX et TX. S’il a un cavalier 3,3 V / 5 V, mets-le sur 5 V.", "Pins VCC, GND, RX and TX. If it has a 3.3 V / 5 V jumper, set it to 5 V.",
            "Pines VCC, GND, RX y TX. Si tiene un puente de 3,3 V / 5 V, ponlo en 5 V.")),
        ("<strong>Pro Micro 5\u00a0V / 16\u00a0MHz</strong>",
         tr("Puce ATmega32U4. <strong>Pas la version 3,3 V / 8 MHz</strong> : elle ne supporte pas les 5 V du CPC.",
            "ATmega32U4 chip. <strong>Not the 3.3 V / 8 MHz version</strong>: it cannot take the CPC’s 5 V.",
            "Chip ATmega32U4. <strong>No la versión de 3,3 V / 8 MHz</strong>: no soporta los 5 V del CPC.")),
        ("<strong>%s</strong>" % tr("Résistance de 470 Ω", "470 Ω resistor", "Resistencia de 470 Ω"),
         tr("Jaune, violet, marron. Une suffit ; deux si tu câbles aussi STROBE. Elle protège les entrées quand un appareil est allumé et l’autre éteint.",
            "Yellow, violet, brown. One is enough; two if you also wire STROBE. It protects the inputs when one device is on and the other off.",
            "Amarillo, violeta, marrón. Basta con una; dos si también cableas STROBE. Protege las entradas cuando un aparato está encendido y el otro apagado.")),
        ("<strong>%s</strong>" % tr("Fiche pour la prise imprimante", "Printer port connector", "Conector para el puerto de impresora"),
         tr("34 contacts, qui s’enfiche sur la carte du CPC. Les Schneider allemands ont une prise Centronics.",
            "34 contacts, pushed onto the edge of the CPC board. German Schneider machines have a Centronics socket.",
            "34 contactos, se encaja en el borde de la placa del CPC. Los Schneider alemanes tienen una toma Centronics.")),
        ("<strong>%s</strong>" % tr("Câble et chargeur USB", "USB cable and charger", "Cable y cargador USB"),
         tr("Un câble qui transmet les données, pas seulement la charge : il sert à programmer la carte, puis à l’alimenter.",
            "A cable that carries data, not just power: it programs the board, then feeds it.",
            "Un cable que transmita datos, no solo carga: sirve para programar la placa y luego para alimentarla.")),
        ("<strong>%s</strong>" % tr("Outils", "Tools", "Herramientas"),
         tr("Un fer à souder, un multimètre, et un PC pour la première étape.", "A soldering iron, a multimeter, and a PC for the first step.",
            "Un soldador, un multímetro y un PC para el primer paso.")),
    ]))

    # 1. programmer
    zip_, hex_ = lien(DL + FIRMWARE + ".zip", FIRMWARE + ".zip"), lien(DL + FIRMWARE + ".hex", FIRMWARE + ".hex")
    c += section("program", tr("Étape 1 : programmer le Pro Micro", "Step 1: program the Pro Micro", "Paso 1: programar el Pro Micro"),
        "<p>%s</p>\n<h3>%s</h3>\n" % (
            tr("Commence par la carte seule, reliée au PC : tu sauras tout de suite si elle marche.", "Start with the board alone, plugged into the PC: you will know at once whether it works.",
               "Empieza con la placa sola, conectada al PC: sabrás enseguida si funciona."),
            tr("Avec l’IDE Arduino", "With the Arduino IDE", "Con el IDE de Arduino")) +
        etapes(tr("Installe l’%s. Aucune bibliothèque à ajouter.", "Install the %s. No library to add.", "Instala el %s. No hay que añadir ninguna biblioteca.")
               % lien("https://www.arduino.cc/en/software", tr("IDE Arduino", "Arduino IDE", "IDE de Arduino")),
               tr("Décompresse %s et ouvre <code>promicro.ino</code>, ou colle %s donné en bas de page.",
                  "Unzip %s and open <code>promicro.ino</code>, or paste %s given at the bottom of this page.",
                  "Descomprime %s y abre <code>promicro.ino</code>, o pega %s que está al final de la página.")
               % (zip_, lien("#code", tr("le programme", "the program", "el programa"))),
               tr("Outils, Type de carte : <strong>Arduino Leonardo</strong>. Le Pro Micro a la même puce.",
                  "Tools, Board: <strong>Arduino Leonardo</strong>. The Pro Micro has the same chip.",
                  "Herramientas, Placa: <strong>Arduino Leonardo</strong>. El Pro Micro tiene el mismo chip."),
               tr("Outils, Port : celui qui apparaît quand tu branches la carte.", "Tools, Port: the one that appears when you plug the board in.",
                  "Herramientas, Puerto: el que aparece al conectar la placa."),
               tr("Clique sur Téléverser.", "Click Upload.", "Haz clic en Subir.")) +
        "<h3>%s</h3>\n<p>%s</p>\n" % (
            tr("Sans l’IDE", "Without the IDE", "Sin el IDE"),
            tr("Avec %s et le fichier %s (remplace <code>COM10</code> par ton port) :", "With %s and the file %s (replace <code>COM10</code> with your port):",
               "Con %s y el archivo %s (cambia <code>COM10</code> por tu puerto):") % (lien("https://arduino.github.io/arduino-cli/", "arduino-cli"), hex_)) +
        "<pre>arduino-cli core install arduino:avr\narduino-cli upload -b arduino:avr:leonardo -p COM10 -i %s.hex</pre>\n" % FIRMWARE +
        '<p class="note">%s</p>\n' % tr("Sous Linux ou macOS, le port ressemble plutôt à <code>/dev/ttyACM0</code>.", "On Linux or macOS the port looks more like <code>/dev/ttyACM0</code>.",
                                       "En Linux o macOS el puerto se parece más a <code>/dev/ttyACM0</code>.") +
        '<div class="vu"><p>%s</p>\n<p>%s</p></div>\n' % (
            tr("<strong>À vérifier :</strong> dans le moniteur série de l’IDE, tape <code>c</code>. Une ligne de compteurs s’affiche.",
               "<strong>Check:</strong> in the IDE’s serial monitor, type <code>c</code>. A line of counters appears.",
               "<strong>Comprueba:</strong> en el monitor serie del IDE, escribe <code>c</code>. Aparece una línea de contadores."),
            tr("Puis mesure entre VCC et GND : <strong>environ 5 V</strong>. Si tu lis 3,3 V, ne relie pas cette carte au CPC.",
               "Then measure between VCC and GND: <strong>about 5 V</strong>. If you read 3.3 V, do not connect this board to the CPC.",
               "Luego mide entre VCC y GND: <strong>unos 5 V</strong>. Si lees 3,3 V, no conectes esta placa al CPC.")))

    # 2. câbler
    fil, de, vers, note = tr("Fil", "Wire", "Cable"), tr("De", "From", "De"), tr("Vers", "To", "A"), tr("À savoir", "Good to know", "A saber")

    def trait(cle, nom):
        return '<i class="trait %s"></i><strong>%s</strong>' % (cle, nom)
    masse = tr("Masse", "Ground", "Masa")
    c += section("wire", tr("Étape 2 : câbler", "Step 2: wire it", "Paso 2: cablear"),
        '<div class="callout"><p>%s</p></div>\n' % tr(
            "<strong>Tout doit être éteint</strong>, le CPC aussi. Si le module MIDI était relié directement au CPC, retire d’abord ce fil : la broche 11 ne doit recevoir que le Pro Micro.",
            "<strong>Everything must be off</strong>, the CPC too. If the MIDI module was wired straight to the CPC, remove that wire first: pin 11 must be driven by the Pro Micro only.",
            "<strong>Todo debe estar apagado</strong>, también el CPC. Si el módulo MIDI estaba conectado directamente al CPC, quita antes ese cable: al pin 11 solo debe llegar la señal del Pro Micro.") +
        schema_cablage() +
        table((fil, de, vers, note), [
            (trait("v5", "5 V"), "Pro Micro <strong>VCC</strong>", tr("Module", "Module", "Módulo") + " <strong>VCC</strong>",
             tr("Le module n’a besoin d’aucune autre alimentation.", "The module needs no other supply.", "El módulo no necesita otra alimentación.")),
            (trait("gnd", masse), "Pro Micro <strong>GND</strong>", tr("Module", "Module", "Módulo") + " <strong>GND</strong>",
             tr("Les GND du Pro Micro sont reliés entre eux : prends le plus pratique.", "The Pro Micro’s GND pins are joined: take the handiest one.",
                "Los GND del Pro Micro están unidos: usa el más cómodo.")),
            (trait("rx", tr("Notes reçues", "Incoming notes", "Notas recibidas")), tr("Module", "Module", "Módulo") + " <strong>RX</strong>",
             tr("Pro Micro <strong>RXI</strong> (broche 0)", "Pro Micro <strong>RXI</strong> (pin 0)", "Pro Micro <strong>RXI</strong> (pin 0)"),
             tr("RX sur RX, sans croiser. Souvent imprimé « RX1 » sur les copies.", "RX to RX, not crossed. Often printed “RX1” on clones.",
                "RX con RX, sin cruzar. A menudo impreso «RX1» en las copias.")),
            (trait("gnd", masse), "Pro Micro <strong>GND</strong>",
             tr("CPC, une broche de <strong>19 à 26</strong>", "CPC, any pin from <strong>19 to 26</strong>", "CPC, un pin del <strong>19 al 26</strong>"),
             tr("Indispensable : sans elle, rien ne passe.", "Required: without it, nothing gets through.", "Imprescindible: sin ella no pasa nada.")),
            (trait("tx", tr("Notes triées", "Clean notes", "Notas limpias")),
             tr("Pro Micro <strong>TXO</strong> (broche 1)", "Pro Micro <strong>TXO</strong> (pin 1)", "Pro Micro <strong>TXO</strong> (pin 1)"),
             tr("CPC <strong>11</strong> (BUSY), par 470 Ω", "CPC <strong>11</strong> (BUSY), through 470 Ω", "CPC <strong>11</strong> (BUSY), con 470 Ω"),
             tr("Souvent imprimé « TX0 » sur les copies.", "Often printed “TX0” on clones.", "A menudo impreso «TX0» en las copias.")),
            (trait("st", tr("Plus tard", "Later", "Más tarde")),
             tr("CPC <strong>1</strong> (STROBE), par 470 Ω", "CPC <strong>1</strong> (STROBE), through 470 Ω", "CPC <strong>1</strong> (STROBE), con 470 Ω"),
             "Pro Micro <strong>2</strong>",
             tr("Facultatif : servira au futur synthé, quand le CPC viendra chercher les notes.", "Optional: for the synth to come, when the CPC will fetch the notes.",
                "Opcional: para el futuro sintetizador, cuando el CPC venga a buscar las notas.")),
        ]) +
        "\n<h3>%s</h3>\n" % tr("Trouver la 11 et la masse sur le CPC", "Find pin 11 and ground on the CPC", "Encontrar el 11 y la masa en el CPC") +
        schema("prise", tr("Prise imprimante, 34 contacts sur deux rangées : 1 à 17, et 19 à 35 en face ; broche 1 STROBE, broche 11 BUSY, broches 19 à 26 masse",
                           "Printer port, 34 contacts in two rows: 1 to 17, with 19 to 35 opposite; pin 1 STROBE, pin 11 BUSY, pins 19 to 26 ground",
                           "Puerto de impresora, 34 contactos en dos filas: 1 a 17, con 19 a 35 enfrente; pin 1 STROBE, pin 11 BUSY, pines 19 a 26 masa"),
               tr("Numérotation Centronics, sans 18 ni 36 : chaque broche fait face à celle qui porte son numéro plus 18. Les documents ne disent pas quelle rangée est en haut : repère la broche 1 sur la carte ou sur ta fiche avant de souder.",
                  "Centronics numbering, without 18 and 36: each pin faces the one numbered 18 higher. The documents do not say which row is on top: find pin 1 on the board or on your connector before soldering.",
                  "Numeración Centronics, sin 18 ni 36: cada pin está frente al de su número más 18. Los documentos no dicen qué fila está arriba: busca el pin 1 en la placa o en tu conector antes de soldar."),
               tr("Prise imprimante, défilable", "Printer port, scrollable", "Puerto de impresora, desplazable")) +
        '\n<div class="vu"><p><strong>%s</strong></p>\n%s</div>\n' % (
            tr("Avant d’allumer, au multimètre :", "Before switching on, with the multimeter:", "Antes de encender, con el multímetro:"),
            liste(tr("la 11 ne touche ni ses voisines, ni la masse ;", "pin 11 touches neither its neighbours nor ground;", "el 11 no toca ni a sus vecinos ni a la masa;"),
                  tr("la masse du CPC, celle du Pro Micro et celle du module se touchent ;", "the grounds of the CPC, the Pro Micro and the module are connected;",
                     "las masas del CPC, del Pro Micro y del módulo están unidas;"),
                  tr("entre TXO et la 11, tu lis environ 470 Ω.", "between TXO and pin 11 you read about 470 Ω.", "entre TXO y el 11 lees unos 470 Ω."))))

    # 3. la disquette
    c += section("disk", tr("Étape 3 : préparer la disquette", "Step 3: prepare the disk", "Paso 3: preparar el disco"),
        "<p>%s</p>\n" % tr("Télécharge %s. Elle contient MIDITEST %s et son image de lancement.", "Download %s. It holds MIDITEST %s and its launch picture.",
                          "Descarga %s. Contiene MIDITEST %s y su imagen de inicio.") % (lien(DL + "miditest.dsk", "<strong>miditest.dsk</strong>"), VERSION) +
        liste(tr("<strong>Lecteur Gotek :</strong> mets l’image sur la clé USB. %s prépare la clé pour toi, onglet Gotek USB.",
                 "<strong>Gotek drive:</strong> put the image on the USB stick. %s prepares the stick for you, in its Gotek USB tab.",
                 "<strong>Gotek:</strong> pon la imagen en la memoria USB. %s la prepara por ti, en la pestaña Gotek USB.")
              % lien("https://github.com/ChristopheCruz/CPC-DISK/releases/latest", "CPC DISK"),
              tr("<strong>Disquette 3 pouces :</strong> écris l’image avec ton outil habituel.", "<strong>3-inch disk:</strong> write the image with your usual tool.",
                 "<strong>Disco de 3 pulgadas:</strong> graba la imagen con tu herramienta habitual."),
              tr("<strong>Émulateur :</strong> pratique pour découvrir les écrans, mais il n’y a pas d’entrée MIDI.",
                 "<strong>Emulator:</strong> handy to discover the screens, but there is no MIDI input.",
                 "<strong>Emulador:</strong> práctico para descubrir las pantallas, pero no hay entrada MIDI.")))

    # 4. écouter
    c += section("try", tr("Étape 4 : écouter, sans clavier", "Step 4: listen, without the keyboard", "Paso 4: escuchar, sin teclado"),
        "<p>%s</p>\n" % tr("Tant que rien n’arrive du clavier, le Pro Micro joue <strong>do mi sol</strong> toutes les 4 secondes. Tu vérifies ainsi la moitié du montage avant de brancher l’autre.",
                          "As long as nothing comes from the keyboard, the Pro Micro plays <strong>C, E, G</strong> every 4 seconds. This lets you check half of the setup before plugging in the other half.",
                          "Mientras no llega nada del teclado, el Pro Micro toca <strong>do, mi, sol</strong> cada 4 segundos. Así compruebas la mitad del montaje antes de conectar la otra.") +
        '<div class="split wide-left">\n' +
        ecran(p, "menu", tr("Le menu de MIDITEST v1.2 : l’image du projet, puis les quatre tests", "The MIDITEST v1.2 menu: the project’s picture, then the four tests",
                            "El menú de MIDITEST v1.2: la imagen del proyecto y las cuatro pruebas"),
              tr("Le menu de MIDITEST", "The MIDITEST menu", "El menú de MIDITEST"),
              tr("L’entrée BUSY est déjà choisie.", "The BUSY input is already selected.", "La entrada BUSY ya está elegida.")) +
        "<div>\n" +
        etapes(tr("Alimente le Pro Micro avec le chargeur USB.", "Power the Pro Micro with the USB charger.", "Alimenta el Pro Micro con el cargador USB."),
               tr('Allume le CPC, mets la disquette et tape <code>RUN"MIDITEST</code>. L’image reste affichée 4 secondes ; une touche fait passer au menu.',
                  'Switch the CPC on, insert the disk and type <code>RUN"MIDITEST</code>. The picture stays for 4 seconds; any key skips to the menu.',
                  'Enciende el CPC, pon el disco y escribe <code>RUN"MIDITEST</code>. La imagen permanece 4 segundos; una tecla pasa al menú.'),
               tr("Au menu, choisis <kbd>4</kbd> JOUER.", "In the menu, choose <kbd>4</kbd> JOUER (play).", "En el menú, elige <kbd>4</kbd> JOUER (tocar).")) +
        '<p class="vu">%s</p>\n<div class="callout"><p>%s</p></div>\n</div>\n</div>\n' % (
            tr("<strong>Tu dois entendre</strong> do mi sol toutes les 4 secondes. Le voyant TX du Pro Micro clignote à chaque note.",
               "<strong>You should hear</strong> C, E, G every 4 seconds. The Pro Micro’s TX light blinks on each note.",
               "<strong>Debes oír</strong> do, mi, sol cada 4 segundos. El piloto TX del Pro Micro parpadea en cada nota."),
            tr("<strong>Toujours dans cet ordre :</strong> le Pro Micro d’abord, le test ensuite. MIDITEST mesure le niveau de repos de la ligne au lancement de chaque test.",
               "<strong>Always in this order:</strong> the Pro Micro first, then the test. MIDITEST measures the idle level of the line when each test starts.",
               "<strong>Siempre en este orden:</strong> primero el Pro Micro, luego la prueba. MIDITEST mide el nivel de reposo de la línea al iniciar cada prueba.")))

    # 5. jouer
    noms_fr = ["Carré", "Octave", "Chorus", "Buzzer", "Triangle", "Sync", "Pincé", "Bruit", "Vibrato", "Écho", "Basse", "Orgue", "Cordes", "Cloche",
               "Quinte", "Majeur", "Mineur", "Arpège", "Arp. min.", "Arp. oct.", "Laser", "Pièce", "Sirène", "Batterie"]
    lignes = []
    for i, (nom, quoi, pour, _) in enumerate(sons()):
        cote = "" if nom == noms_fr[i] else ' <span class="fr" lang="fr">%s</span>' % noms_fr[i]
        lignes.append((str(i + 1), "<strong>%s</strong>%s" % (nom, cote), quoi, pour))
    c += section("play", tr("Étape 5 : brancher le clavier et jouer", "Step 5: plug in the keyboard and play", "Paso 5: conectar el teclado y tocar"),
        '<div class="split wide-left">\n' +
        ecran(p, "jouer", tr("Le test JOUER : la liste des 24 sons, Vibrato choisi, dernière note C 5, molette poussée, touches tenues en cyan sur un clavier de piano, 0 erreur",
                             "The JOUER test: the list of 24 sounds, Vibrato selected, last note C 5, pitch wheel pushed, held keys in cyan on a piano keyboard, 0 errors",
                             "La prueba JOUER: la lista de los 24 sonidos, Vibrato elegido, última nota C 5, rueda empujada, teclas pulsadas en cian en un teclado de piano, 0 errores"),
              tr("Le test JOUER", "The JOUER test", "La prueba JOUER"),
              tr("Quatre touches tenues, la dernière sonne, avec le son Vibrato et la molette poussée. « Erreurs » doit rester à 0.",
                 "Four held keys, the last one sounds, with the Vibrato sound and the pitch wheel pushed. “Erreurs” (errors) must stay at 0.",
                 "Cuatro teclas pulsadas, suena la última, con el sonido Vibrato y la rueda empujada. «Erreurs» (errores) debe quedarse en 0.")) +
        "<div>\n" +
        etapes(tr("Relie la sortie <strong>MIDI OUT</strong> du clavier à l’entrée <strong>MIDI IN</strong> du module.", "Connect the keyboard’s <strong>MIDI OUT</strong> to the module’s <strong>MIDI IN</strong>.",
                  "Conecta la salida <strong>MIDI OUT</strong> del teclado a la entrada <strong>MIDI IN</strong> del módulo."),
               tr("Allume le clavier : do mi sol s’arrête dès qu’il parle.", "Switch the keyboard on: C, E, G stops as soon as it talks.",
                  "Enciende el teclado: do, mi, sol se para en cuanto habla."),
               tr("Joue. Le voyant RX du Pro Micro clignote à chaque note, et le CPC la joue.", "Play. The Pro Micro’s RX light blinks on each note, and the CPC plays it.",
                  "Toca. El piloto RX del Pro Micro parpadea en cada nota, y el CPC la toca.")) +
        "<p>%s</p>\n" % tr("MIDITEST joue <strong>une note à la fois</strong> : chaque note remplace la précédente. Certains sons en font un accord, un arpège ou un écho.",
                          "MIDITEST plays <strong>one note at a time</strong>: each note replaces the previous one. Some sounds turn it into a chord, an arpeggio or an echo.",
                          "MIDITEST toca <strong>una nota a la vez</strong>: cada nota sustituye a la anterior. Algunos sonidos la convierten en un acorde, un arpegio o un eco.") +
        liste(tr("<kbd>↑</kbd> <kbd>↓</kbd> <kbd>←</kbd> <kbd>→</kbd> changent de son, comme les programmes 1 à 24 du clavier MIDI.",
                 "<kbd>↑</kbd> <kbd>↓</kbd> <kbd>←</kbd> <kbd>→</kbd> change the sound, like programs 1 to 24 on the MIDI keyboard.",
                 "<kbd>↑</kbd> <kbd>↓</kbd> <kbd>←</kbd> <kbd>→</kbd> cambian de sonido, como los programas 1 a 24 del teclado MIDI."),
              tr("La <strong>molette de hauteur</strong> plie la note, jusqu’à 2 demi-tons plus haut ou plus bas. Elle n’agit pas sur Bruit, Laser et Batterie.",
                 "The <strong>pitch wheel</strong> bends the note, up to 2 semitones up or down. It has no effect on Noise, Laser and Drum kit.",
                 "La <strong>rueda de tono</strong> dobla la nota, hasta 2 semitonos hacia arriba o abajo. No actúa sobre Ruido, Láser y Batería."),
              tr("<kbd>RETURN</kbd> affiche tout de suite les compteurs. Attends d’avoir fini de jouer : une note pourrait manquer.",
                 "<kbd>RETURN</kbd> shows the counters at once. Wait until you have finished playing: a note could be missed.",
                 "<kbd>RETURN</kbd> muestra los contadores al momento. Espera a terminar de tocar: podría faltar una nota."),
              tr("<kbd>ESPACE</kbd> revient au menu.", "<kbd>SPACE</kbd> goes back to the menu.", "<kbd>ESPACIO</kbd> vuelve al menú.")) +
        "</div>\n</div>\n" +
        '<h3 id="sounds">%s</h3>\n<p>%s</p>\n' % (
            tr("Les 24 sons", "The 24 sounds", "Los 24 sonidos"),
            tr("Ils sont tous à écouter sur %s.", "You can hear them all on %s. The French name is the one shown on the CPC.", "Se pueden escuchar todos en %s. El nombre en francés es el que muestra el CPC.")
            % lien(accueil_ + "#sounds", tr("la page d’accueil", "the home page", "la página de inicio"))) +
        table((tr("N°", "No.", "N.º"), tr("Son", "Sound", "Sonido"), tr("Ce que fait la puce", "What the chip does", "Lo que hace el chip"), tr("Idéal pour", "Good for", "Ideal para")),
              lignes, "sons") +
        '<p class="note">%s</p>\n<p>%s</p>\n' % (
            tr("Vibrato, arpèges, échos et glissades viennent du CPC, qui retouche la puce toutes les 7 millisecondes. Le reste, l’AY-3-8912 le fait tout seul.",
               "Vibrato, arpeggios, echoes and slides come from the CPC, which updates the chip every 7 milliseconds. The rest, the AY-3-8912 does by itself.",
               "El vibrato, los arpegios, los ecos y los deslizamientos vienen del CPC, que retoca el chip cada 7 milisegundos. Lo demás lo hace solo el AY-3-8912."),
            tr("<strong>Les touches du son Batterie :</strong> do grosse caisse, do # baguette, ré caisse claire, ré # claquement de mains, mi caisse claire aiguë, fa tom grave, fa # charleston fermé, sol tom médium, sol # charleston au pied, la tom aigu, la # charleston ouvert, si cymbale.",
               "<strong>The keys of the Drum kit sound:</strong> C bass drum, C# stick, D snare, D# hand clap, E high snare, F low tom, F# closed hi-hat, G mid tom, G# pedal hi-hat, A high tom, A# open hi-hat, B cymbal.",
               "<strong>Las teclas del sonido Batería:</strong> do bombo, do # baqueta, re caja, re # palmada, mi caja aguda, fa tom grave, fa # charles cerrado, sol tom medio, sol # charles con pedal, la tom agudo, la # charles abierto, si platillo.")))

    # les autres tests
    c += section("tests", tr("Les autres tests, pour comprendre le signal", "The other tests, to understand the signal", "Las otras pruebas, para entender la señal"),
        '<div class="split wide-left">\n' +
        ecran(p, "sonde", tr("Le test SONDE : 84 fronts sur BUSY, aucun sur la cassette", "The SONDE test: 84 edges on BUSY, none on the cassette input",
                             "La prueba SONDE: 84 flancos en BUSY, ninguno en el casete")) +
        "<div><h3>%s</h3>\n<p>%s</p></div>\n" % (
            tr("1. SONDE : le signal arrive-t-il ?", "1. SONDE (probe): is there a signal?", "1. SONDE (sonda): ¿llega la señal?"),
            tr("MIDITEST compte les fronts, c’est-à-dire les changements 0 / 1, sur les deux entrées. Ceux de BUSY doivent augmenter quand tu joues, et rester à 0 sinon.",
               "MIDITEST counts the edges, that is, the 0 / 1 changes, on both inputs. Those of BUSY must go up when you play, and stay at 0 otherwise.",
               "MIDITEST cuenta los flancos, es decir, los cambios 0 / 1, en las dos entradas. Los de BUSY deben subir al tocar y quedarse en 0 si no.")) +
        ecran(p, "capture", tr("Le test CAPTURE : 12 octets décodés sur BUSY, impulsions de 32 microsecondes, verdict OK",
                               "The CAPTURE test: 12 bytes decoded on BUSY, 32-microsecond pulses, verdict OK",
                               "La prueba CAPTURE: 12 bytes decodificados en BUSY, impulsos de 32 microsegundos, veredicto OK")) +
        '<div><h3>%s</h3>\n<p>%s</p>\n<p class="note">%s</p></div>\n' % (
            tr("2. CAPTURE : est-il propre ?", "2. CAPTURE: is it clean?", "2. CAPTURE (captura): ¿está limpia?"),
            tr("205 ms enregistrées, puis un verdict : OK, RIEN, BRUIT ou DEFORME. Avec un bon montage, les impulsions les plus courtes font 32 µs. <kbd>T</kbd> dessine le signal.",
               "205 ms recorded, then a verdict: OK, RIEN (nothing), BRUIT (noise) or DEFORME (distorted). With a good setup the shortest pulses last 32 µs. <kbd>T</kbd> draws the signal.",
               "205 ms grabados y un veredicto: OK, RIEN (nada), BRUIT (ruido) o DEFORME (deformada). Con un buen montaje, los impulsos más cortos duran 32 µs. <kbd>T</kbd> dibuja la señal."),
            tr("Les 80 isolés sont les octets de réveil du Pro Micro. Le tout premier est parfois lu de travers (C0) : la capture démarre au milieu de son premier bit.",
               "The lone 80s are the Pro Micro’s wake-up bytes. The very first one is sometimes misread (C0): the capture starts in the middle of its first bit.",
               "Los 80 sueltos son los bytes de aviso del Pro Micro. El primero a veces se lee mal (C0): la captura empieza a mitad de su primer bit.")) +
        ecran(p, "reception", tr("Le test RECEPTION : notes, modulation, molette et programme affichés en clair", "The RECEPTION test: notes, modulation, pitch wheel and program in plain text",
                                 "La prueba RECEPTION: notas, modulación, rueda de tono y programa en texto claro")) +
        "<div><h3>%s</h3>\n<p>%s</p></div>\n</div>\n" % (
            tr("3. RECEPTION : que dit le clavier ?", "3. RECEPTION: what does the keyboard say?", "3. RECEPTION (recepción): ¿qué dice el teclado?"),
            tr("Chaque message en clair : notes, contrôleurs, molette, programmes. L’écran se met à jour après 1 s de silence, ou tout de suite avec <kbd>RETURN</kbd>.",
               "Every message in plain text: notes, controllers, pitch wheel, programs. The screen updates after 1 s of silence, or at once with <kbd>RETURN</kbd>.",
               "Cada mensaje en texto claro: notas, controladores, rueda de tono, programas. La pantalla se actualiza tras 1 s de silencio, o al momento con <kbd>RETURN</kbd>.")))

    # les pannes
    c += section("fix", tr("Si quelque chose ne va pas", "If something goes wrong", "Si algo va mal"),
        table((tr("Ce qui se passe", "What happens", "Lo que ocurre"), tr("Où regarder", "Where to look", "Dónde mirar")), [
            ("<strong>%s</strong>" % a, b) for a, b in (
                (tr("Pas de do mi sol, le voyant TX clignote", "No C, E, G, and the TX light blinks", "No suena do, mi, sol, y el piloto TX parpadea"),
                 tr("La masse ou la broche 11. Le test 1 (SONDE) doit compter des fronts sur BUSY toutes les 4 secondes.",
                    "Ground or pin 11. Test 1 (SONDE) should count edges on BUSY every 4 seconds.",
                    "La masa o el pin 11. La prueba 1 (SONDE) debe contar flancos en BUSY cada 4 segundos.")),
                (tr("Pas de do mi sol, le voyant TX reste éteint", "No C, E, G, and the TX light stays off", "No suena do, mi, sol, y el piloto TX sigue apagado"),
                 tr("Programme non téléversé, ou Pro Micro non alimenté.", "Program not uploaded, or Pro Micro not powered.", "Programa sin subir, o Pro Micro sin alimentar.")),
                (tr("Do mi sol continue quand tu joues", "C, E, G goes on while you play", "Do, mi, sol sigue sonando mientras tocas"),
                 tr("Rien n’arrive du module : RX va bien sur RXI, et pas sur TXO ? 5 V entre VCC et GND du module ? Câble MIDI sur la sortie OUT du clavier ?",
                    "Nothing comes from the module: does RX go to RXI, and not to TXO? 5 V between the module’s VCC and GND? MIDI cable in the keyboard’s OUT socket?",
                    "No llega nada del módulo: ¿RX va a RXI, y no a TXO? ¿5 V entre VCC y GND del módulo? ¿Cable MIDI en la salida OUT del teclado?")),
                (tr("Les voyants clignotent, le CPC reste muet ou joue faux", "The lights blink, the CPC stays silent or plays wrong notes", "Los pilotos parpadean, el CPC calla o desafina"),
                 tr("Le Pro Micro n’était pas alimenté au lancement du test. Reviens au menu (<kbd>ESPACE</kbd>) et relance JOUER.",
                    "The Pro Micro was not powered when the test started. Go back to the menu (<kbd>SPACE</kbd>) and start JOUER again.",
                    "El Pro Micro no estaba alimentado al iniciar la prueba. Vuelve al menú (<kbd>ESPACIO</kbd>) y reinicia JOUER.")),
                (tr("« Erreurs » monte", "“Erreurs” (errors) goes up", "«Erreurs» (errores) sube"),
                 tr("Masse absente ou mauvais contact sur la 11.", "Missing ground, or a bad contact on pin 11.", "Falta la masa o hay mal contacto en el 11.")),
                (tr("« Sautes » monte", "“Sautes” (skipped) goes up", "«Sautes» (saltados) sube"),
                 tr("Normal : ce sont les octets de réveil du Pro Micro, pas des notes.", "Normal: these are the Pro Micro’s wake-up bytes, not notes.",
                    "Normal: son los bytes de aviso del Pro Micro, no notas.")),
                (tr("Une note manque quand tu appuies sur RETURN", "A note is missing when you press RETURN", "Falta una nota al pulsar RETURN"),
                 tr("Normal : le CPC redessine ses compteurs d’un coup. Attends d’avoir fini de jouer.", "Normal: the CPC redraws its counters in one go. Wait until you have finished playing.",
                    "Normal: el CPC redibuja sus contadores de golpe. Espera a terminar de tocar.")),
                (tr("Tout sonne un peu faux", "Everything sounds slightly out of tune", "Todo suena un poco desafinado"),
                 tr("Le curseur « Molette » est-il au milieu ? Sinon, remets la molette du clavier au repos, ou relance JOUER.",
                    "Is the “Molette” (wheel) cursor in the middle? If not, let the keyboard’s wheel go back to rest, or start JOUER again.",
                    "¿El cursor «Molette» (rueda) está en el centro? Si no, suelta la rueda del teclado, o reinicia JOUER.")),
                (tr("L’IDE ne voit pas la carte", "The IDE does not see the board", "El IDE no ve la placa"),
                 tr("Câble USB prévu seulement pour la charge ? Sinon, relie RST à GND deux fois de suite : la carte attend un programme pendant 8 secondes, parfois sur un autre port.",
                    "Charge-only USB cable? If not, connect RST to GND twice in a row: the board waits for a program for 8 seconds, sometimes on another port.",
                    "¿Cable USB solo de carga? Si no, conecta RST a GND dos veces seguidas: la placa espera un programa durante 8 segundos, a veces en otro puerto.")))]) +
        "<p>%s</p>\n" % tr("Le moniteur série de l’IDE Arduino aide aussi : il affiche chaque note reçue du clavier. Tape <code>c</code> pour les compteurs, <code>t</code> pour rejouer do mi sol.",
                          "The Arduino IDE’s serial monitor helps too: it shows every note received from the keyboard. Type <code>c</code> for the counters, <code>t</code> to replay C, E, G.",
                          "El monitor serie del IDE de Arduino también ayuda: muestra cada nota recibida del teclado. Escribe <code>c</code> para los contadores, <code>t</code> para repetir do, mi, sol."))

    # le principe
    c += section("how", tr("Comment le Pro Micro parle au CPC", "How the Pro Micro talks to the CPC", "Cómo habla el Pro Micro con el CPC"),
        "<p>%s</p>\n" % tr("Le CPC n’a pas de liaison série : MIDITEST lit le signal bit par bit, un toutes les 32 microsecondes. Pendant qu’il joue une note, il n’écoute plus la ligne, et ce qui arrive à ce moment-là est perdu. Le Pro Micro, lui, écoute toujours, et parle au bon moment.",
                          "The CPC has no serial port: MIDITEST reads the signal bit by bit, one every 32 microseconds. While it plays a note it stops listening to the line, and whatever arrives then is lost. The Pro Micro always listens, and speaks at the right time.",
                          "El CPC no tiene puerto serie: MIDITEST lee la señal bit a bit, uno cada 32 microsegundos. Mientras toca una nota deja de escuchar la línea, y lo que llega en ese momento se pierde. El Pro Micro escucha siempre, y habla en el momento adecuado.") +
        schema("frise", tr("Frise de 22 millisecondes : le clavier envoie deux notes, un relâchement, l’horloge et du time code ; le Pro Micro n’envoie au CPC que les notes, séparées par 2 ms de pause",
                           "Timeline of 22 milliseconds: the keyboard sends two notes, a release, the clock and time code; the Pro Micro sends only the notes to the CPC, 2 ms apart",
                           "Cronología de 22 milisegundos: el teclado envía dos notas, una liberación, el reloj y time code; el Pro Micro solo envía al CPC las notas, separadas por 2 ms de pausa"),
               tr("22 ms de jeu, calculées avec le vrai programme. En bleu, ce que le CPC ne voit pas ou ignore.", "22 ms of playing, computed with the real program. In blue, what the CPC does not see or ignores.",
                  "22 ms tocando, calculados con el programa real. En azul, lo que el CPC no ve o ignora."),
               tr("Frise chronologique, défilable", "Timeline, scrollable", "Cronología, desplazable")) +
        table((tr("Durée", "Time", "Tiempo"), tr("Ce qui se passe", "What happens", "Lo que ocurre")), [
            ("<strong>%s</strong>" % tr("0,45 ms", "0.45 ms", "0,45 ms"),
             tr("Le CPC attend la fin du message, puis le traite en moins de 1,4 ms.", "The CPC waits for the end of the message, then handles it in under 1.4 ms.",
                "El CPC espera el final del mensaje y lo procesa en menos de 1,4 ms.")),
            ("<strong>%s</strong>" % tr("2 ms", "2 ms", "2 ms"),
             tr("La pause que le Pro Micro laisse après chaque envoi.", "The pause the Pro Micro leaves after each message.", "La pausa que deja el Pro Micro tras cada envío.")),
            ("<strong>%s</strong>" % tr("6 ms", "6 ms", "6 ms"),
             tr("Au-delà, le CPC fait peut-être autre chose pendant un instant, comme dessiner un caractère : le Pro Micro le réveille d’un octet sans effet avant la note suivante.",
                "Beyond this the CPC may be busy for an instant, drawing a character for example: the Pro Micro wakes it with a harmless byte before the next note.",
                "A partir de ahí el CPC quizá haga otra cosa por un instante, como dibujar un carácter: el Pro Micro lo avisa con un byte sin efecto antes de la nota siguiente.")),
            ("<strong>%s</strong>" % tr("0,9 s", "0.9 s", "0,9 s"),
             tr("Au-delà, le CPC dessine peut-être son écran : douze octets de réveil l’interrompent.", "Beyond this the CPC may be drawing its screen: twelve wake-up bytes interrupt it.",
                "A partir de ahí el CPC quizá esté dibujando su pantalla: doce bytes de aviso lo interrumpen."))]) +
        cartes('<span class="chiffre">%s</span><p>%s</p>' % (
                   tr("0 sur 36\u00a0472", "0 out of 36,472", "0 de 36.472"),
                   tr("messages perdus en simulation : jeu très rapide, molette, changements de son, reprise pendant l’affichage. Sans Pro Micro : 5 à 17 %.",
                      "messages lost in simulation: very fast playing, pitch wheel, sound changes, notes while the screen is drawn. Without the Pro Micro: 5 to 17%.",
                      "mensajes perdidos en simulación: tocando muy rápido, con la rueda, cambiando de sonido y mientras se dibuja la pantalla. Sin Pro Micro: del 5 al 17 %.")),
               '<span class="chiffre">3 ms</span><p>%s</p>' % tr("de retard sur une note, 9 ms sur la première après une seconde de silence.",
                                                                "of delay per note, 9 ms on the first one after a second of silence.",
                                                                "de retraso por nota, 9 ms en la primera tras un segundo de silencio."),
               '<span class="chiffre">%s</span><p>%s</p>' % (
                   tr("3 ms par note", "3 ms per note", "3 ms por nota"),
                   tr("dans un accord : dix notes plaquées ensemble partent en 30 ms.", "in a chord: ten notes struck together leave within 30 ms.",
                      "en un acorde: diez notas pulsadas a la vez salen en 30 ms."))))

    # le programme
    with open(os.path.join(ROOT, "promicro", "promicro.ino"), encoding="utf-8") as fh:
        source = fh.read()
    c += section("code", tr("Le programme du Pro Micro", "The Pro Micro program", "El programa del Pro Micro"),
        "<p>%s</p>\n" % tr("À coller tel quel dans l’IDE Arduino. Ses commentaires sont en français.", "Paste it as it is into the Arduino IDE. Its comments are in French.",
                          "Pégalo tal cual en el IDE de Arduino. Sus comentarios están en francés.") +
        '<div class="code-tete"><button class="btn" type="button" id="copier" data-fait="%s" data-choisi="%s">%s</button><span id="etat" role="status"></span></div>\n'
        '<pre class="code" id="code-source" tabindex="0" lang="fr">%s</pre>\n' % (
            E(tr("Programme copié.", "Program copied.", "Programa copiado.")),
            E(tr("Programme sélectionné : copie-le avec Ctrl+C.", "Program selected: copy it with Ctrl+C.", "Programa seleccionado: cópialo con Ctrl+C.")),
            tr("Copier", "Copy", "Copiar"), html.escape(source, quote=False)) +
        "<h3>%s</h3>\n%s" % (tr("Tout refaire soi-même", "Build everything yourself", "Compilarlo todo tú mismo"), commandes()))
    return titre, desc, menu, c


# --- la page -----------------------------------------------------------------------------------
def adresse(chemin):
    return BASE + re.sub(r"index\.html$", "", chemin)


def page(lang, k):
    """La page k (0 : accueil, 1 : tutoriel) dans une langue."""
    global L
    L = lang
    p = "../" if "/" in PAGES[lang][k] else ""
    titre, desc, menu, contenu = (accueil, tutoriel)[k](p)
    alternates = "".join('<link rel="alternate" hreflang="%s" href="%s">\n' % (x, adresse(PAGES[x][k])) for x in PAGES)
    langues = "".join('<li><span aria-current="true" title="%s">%s</span></li>' % (NOMS[x], x.upper()) if x == lang else
                      '<li><a href="%s" hreflang="%s" lang="%s" title="%s" aria-label="%s">%s</a></li>'
                      % (p + PAGES[x][k], x, x, NOMS[x], NOMS[x], x.upper()) for x in PAGES)
    og = tr("L’image de CPC-MIDI : un soleil en forme de prise MIDI se lève sur un clavier de piano", "The CPC-MIDI picture: a sun shaped like a MIDI socket rises over a piano keyboard",
            "La imagen de CPC-MIDI: un sol con forma de conector MIDI sale sobre un teclado de piano")
    scripts = '<script src="%sassets/audio/notes.js" defer></script>\n<script src="%sassets/sons.js" defer></script>\n' % (p, p) if k == 0 else ""
    tete = """<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{titre}</title>
<meta name="description" content="{desc}">
<meta name="theme-color" content="#000080">
<link rel="canonical" href="{url}">
<meta property="og:type" content="website">
<meta property="og:url" content="{url}">
<meta property="og:site_name" content="CPC-MIDI">
<meta property="og:title" content="{titre}">
<meta property="og:description" content="{desc}">
<meta property="og:image" content="{base}assets/img/og-cpc-midi.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{og}">
<meta property="og:locale" content="{locale}">
<meta name="twitter:card" content="summary_large_image">
{alternates}<link rel="alternate" hreflang="x-default" href="{defaut}">
<link rel="icon" type="image/png" sizes="32x32" href="{p}assets/img/favicon.png">
<link rel="apple-touch-icon" href="{p}assets/img/apple-touch-icon.png">
<link rel="preload" href="{p}assets/fonts/PressStart2P-Regular.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="{p}assets/style.css">
<script>document.documentElement.className+=" js";</script>
<script src="{p}assets/site.js" defer></script>
{scripts}</head>
<body>
<a class="skip" href="#main">{skip}</a>
<header class="site-header">
<div class="wrap">
<a class="logo" href="{accueil}" aria-label="{logo}">CPC<span>-</span>MIDI</a>
<button class="menu-btn" type="button" aria-expanded="false" aria-controls="nav">{menu_btn}</button>
<nav aria-label="{principale}" class="nav-wrap">
<ul class="nav" id="nav">{menu}</ul>
</nav>
<ul class="langs" aria-label="{langue}">{langues}</ul>
</div>
</header>
<main id="main" tabindex="-1">

""".format(lang=lang, titre=E(titre), desc=E(desc), url=adresse(PAGES[lang][k]), base=BASE, og=E(og), locale=LOCALES[lang],
           alternates=alternates, defaut=adresse(PAGES["en"][k]), p=p, scripts=scripts, skip=tr("Aller au contenu", "Skip to content", "Ir al contenido"),
           accueil=p + PAGES[lang][0], logo=E(tr("CPC-MIDI, page d’accueil", "CPC-MIDI, home page", "CPC-MIDI, página de inicio")),
           menu_btn=tr("Menu", "Menu", "Menú"), principale=E(tr("Principale", "Main", "Principal")),
           menu="".join("<li>%s</li>" % lien(a, t) for a, t in menu), langue=E(tr("Langue", "Language", "Idioma")), langues=langues)
    pied = """</main>
<footer class="site-footer">
<div class="wrap">
<p>%s</p>
<p>%s</p>
</div>
</footer>
</body>
</html>
""" % (tr('Fait avec <span class="heart" aria-label="amour">♥</span> pour le CPC · %s · %s · voir aussi %s, le séquenceur chiptune, et %s, l’éditeur de disquettes.',
          'Made with <span class="heart" aria-label="love">♥</span> for the CPC · %s · %s · see also %s, the chiptune sequencer, and %s, the disk editor.',
          'Hecho con <span class="heart" aria-label="amor">♥</span> para el CPC · %s · %s · mira también %s, el secuenciador chiptune, y %s, el editor de discos.')
       % (lien(GH, tr("CPC-MIDI sur GitHub", "CPC-MIDI on GitHub", "CPC-MIDI en GitHub")), lien(REL, tr("Dernière release", "Latest release", "Última release")),
          lien("https://seq16.slr-ai.com/" + {"en": "", "fr": "fr/", "es": "es/"}[lang], "SEQ-16"), lien("https://github.com/ChristopheCruz/CPC-DISK", "CPC DISK")),
       tr("CPC-MIDI est publié sous %s. Amstrad, Schneider, CPC et Arduino sont des marques de leurs propriétaires respectifs. CPC-MIDI est un projet indépendant.",
          "CPC-MIDI is released under the %s. Amstrad, Schneider, CPC and Arduino are trademarks of their respective owners. CPC-MIDI is an independent project.",
          "CPC-MIDI se publica bajo %s. Amstrad, Schneider, CPC y Arduino son marcas de sus respectivos propietarios. CPC-MIDI es un proyecto independiente.")
       % lien(GH + "/blob/main/LICENSE", tr("licence MIT", "MIT license", "licencia MIT")))
    return tete + contenu + pied


def page404():
    """GitHub la sert pour toute adresse inconnue : liens absolus."""
    lignes = "".join('<p lang="%s">%s <a href="%s" hreflang="%s">%s</a>.</p>\n' % (x, a, adresse(PAGES[x][0]), x, b) for x, a, b in (
        ("en", "This page doesn’t exist.", "Back to the home page"), ("fr", "Cette page n’existe pas.", "Retour à l’accueil"),
        ("es", "Esta página no existe.", "Volver a la página de inicio")))
    return """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>CPC-MIDI · page not found</title>
<meta name="robots" content="noindex">
<style>
body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#000080;color:#ececff;font:1.1rem/1.6 system-ui,-apple-system,"Segoe UI",Roboto,Arial,sans-serif;padding:16px;box-sizing:border-box}
main{max-width:34rem}
h1{font:700 2rem/1.2 ui-monospace,Consolas,monospace;color:#ffff00;margin:0 0 1rem}
p{margin:.4rem 0}
code{color:#ffff00;font-family:ui-monospace,Consolas,monospace}
a{color:#00ffff}
a:focus-visible{outline:3px solid #ffff00;outline-offset:3px}
</style>
</head>
<body>
<main>
<h1>CPC-MIDI · 404</h1>
<p><code>MIDITEST.BIN not found</code></p>
""" + lignes + "</main>\n</body>\n</html>\n"


def pages():
    """{chemin dans docs/ : contenu}."""
    out = {PAGES[lang][k]: page(lang, k) for lang in PAGES for k in (0, 1)}
    out["404.html"] = page404()
    return out


# --- les schémas en PNG, pour les README -----------------------------------------------------------
def images():
    """Photographie les schémas avec Chrome (variable CHROME, ou celui du système)."""
    global L
    chrome = os.environ.get("CHROME") or next(filter(None, map(shutil.which, (
        "google-chrome", "chromium", "chromium-browser", "chrome", "msedge"))), None)
    if not chrome:
        raise SystemExit("gen_site : Chrome introuvable (variable CHROME)")
    for L in PAGES:
        for nom, titre, hauteur in (("cablage", "", 790), ("cassette", "", 756)):
            sortie = os.path.join(DOCS, "assets", "img", nom + ("" if L == "fr" else "-" + L) + ".png")
            with tempfile.TemporaryDirectory() as d:
                shutil.copytree(os.path.join(DOCS, "assets", "fonts"), os.path.join(d, "fonts"))
                shutil.copy(os.path.join(DOCS, "assets", "style.css"), d)
                with open(os.path.join(d, "schema.html"), "w", encoding="utf-8") as fh:
                    fh.write('<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="style.css"><body style="margin:0;'
                             'background:#00004e"><div class="fig" style="border:0;padding:20px 24px">%s</div>' % svg(nom, titre))
                subprocess.run([chrome, "--headless", "--no-sandbox", "--disable-gpu", "--hide-scrollbars", "--allow-file-access-from-files",
                                "--virtual-time-budget=6000", "--window-size=1200,%d" % hauteur, "--screenshot=" + sortie,
                                "file://" + os.path.join(d, "schema.html")], check=True, capture_output=True)
            try:
                from PIL import Image
                Image.open(sortie).convert("RGB").quantize(64, dither=Image.Dither.NONE).save(sortie, optimize=True)
            except ImportError:
                pass
            print("OK :", os.path.relpath(sortie, ROOT))


if __name__ == "__main__":
    for chemin, texte in pages().items():
        os.makedirs(os.path.dirname(os.path.join(DOCS, chemin)), exist_ok=True)
        with open(os.path.join(DOCS, chemin), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(texte)
        print("OK : docs/" + chemin)
    if "--images" in sys.argv:
        images()
