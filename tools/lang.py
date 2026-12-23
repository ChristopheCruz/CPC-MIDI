"""lang.py : MIDITEST en anglais et en espagnol.

Le source (src/*.asm) est écrit en français.  Ce script en fait une copie par
langue dans build/lang/<langue>/, où chaque texte affiché est remplacé par sa
traduction, l'assemble et fabrique la disquette :

    build/miditest-fr.dsk    français (build.sh)
    build/miditest-en.dsk    anglais
    build/miditest-es.dsk    espagnol

Règle : le code reste aux mêmes adresses dans les trois langues.  Les textes
occupent trois zones du programme (ZONES) ; à l'intérieur d'une zone ils
peuvent changer de longueur, et du vide complète la fin.  Le récepteur MIDI,
réglé à la microseconde et essayé sur le vrai CPC, est donc exactement le même
sur les trois disquettes (tools/test_lang.py le vérifie).

    python tools/lang.py --check                 vérifie les traductions
    python tools/lang.py en es --rasm rasm       fabrique les disquettes
"""
import argparse
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "src")
LANGUES = ("en", "es")

# Les zones de textes : (fichier, première étiquette, ce qui suit la zone)
ZONES = (("sons.asm", "nom1:", None),
         ("ecran.asm", "txt_entete:", "; --- un cadre"),
         ("miditest.asm", "txt_menu:", "note_names:"))

# Français -> (anglais, espagnol), dans l'ordre des écrans (40 colonnes)
TEXTES = {
    # --- en haut de chaque test
    "ESPACE": (" SPACE", "ESPACIO"),            # (calé à droite)
    " menu": (" menu", " menú"),
    # --- le menu
    " SONDE": (" PROBE", " SONDA"),
    "niveaux et fronts": ("levels and edges", "niveles y flancos"),
    " CAPTURE": (" CAPTURE", " CAPTURA"),
    "octets, tracé du signal": ("bytes, signal trace", "bytes, traza de la señal"),
    " RECEPTION": (" RECEIVE", " RECEPCIÓN"),
    "messages en direct": ("live messages", "mensajes en directo"),
    " JOUER": (" PLAY", " TOCAR"),
    "24 sons chiptune": ("24 chiptune sounds", "24 sonidos chiptune"),
    " ENTREE": (" INPUT", " ENTRADA"),
    # (les deux entrées s'écrivent l'une sur l'autre : même largeur)
    "CASSETTE, prise TAPE 4": ("CASSETTE, TAPE pin 4", "CASETE, TAPE pin 4    "),
    "BUSY, imprimante 11   ": ("BUSY, printer pin 11", "BUSY, impresora pin 11"),
    "CASSETTE": ("CASSETTE", "CASETE"),
    # --- 1 SONDE
    " CASSETTE ": (" CASSETTE ", " CASETE "),
    " prise TAPE, broche 4 ": (" TAPE socket, pin 4 ", " toma TAPE, pin 4 "),
    " imprimante, broche 11 ": (" printer port, pin 11 ", " impresora, pin 11 "),
    "Niveau": ("Level", "Nivel"),
    "Fronts": ("Edges", "Flancos"),
    "Au repos : niveau 1 et 0 front.": ("At rest: level 1 and 0 edges.", "En reposo: nivel 1 y 0 flancos."),
    "Quand tu joues, les fronts montent sur": ("While you play, the edges go up on the",
                                               "Al tocar, los flancos suben en la"),
    "l'entrée branchée : 10 à 20 par note.": ("connected input: 10 to 20 per note.",
                                              "entrada conectada: 10 a 20 por nota."),
    "Des fronts sans jouer : l'horloge (F8)": ("Edges without playing: the clock (F8)",
                                               "Flancos sin tocar: el reloj (F8) o el"),
    "ou la détection active (FE) du clavier,": ("or active sensing (FE) from the",
                                                "active sensing (FE) del teclado, o una"),
    "ou une entrée en l'air.": ("keyboard, or an unconnected input.", "entrada sin conectar."),
    # --- 2 CAPTURE
    "Joue une note ou un accord.": ("Play a note or a chord.", "Toca una nota o un acorde."),
    "L'enregistrement part au premier front,": ("Recording starts at the first edge",
                                                "La grabación empieza en el primer"),
    "et dure 0,2 seconde.": ("and lasts 0.2 seconds.", "flanco y dura 0,2 segundos."),
    "Entrée surveillée : ": ("Input watched: ", "Entrada vigilada: "),
    " Analyse en cours... ": (" Analysis running... ", " Analizando... "),
    "Niveau de repos": ("Idle level", "Nivel de reposo"),
    "Plus court 0 (us)": ("Shortest 0 (us)", "0 más corto (us)"),
    "Plus court 1 (us)": ("Shortest 1 (us)", "1 más corto (us)"),
    "Octets décodés": ("Bytes decoded", "Bytes decodificados"),
    "Erreurs de trame": ("Framing errors", "Errores de trama"),
    "Verdict": ("Verdict", "Veredicto"),
    "Octets de": ("Bytes via", "Bytes por"),
    " tracé": (" trace", " traza"),
    " nouvelle capture": (" new capture", " nueva captura"),
    "aucun octet décodé": ("no byte decoded", "ningún byte decodificado"),
    "   RIEN": ("NOTHING", "   NADA"),
    "  BRUIT": ("  NOISE", "  RUIDO"),
    "DEFORME": ("GARBLED", "DEFORME"),
    # --- le tracé (80 colonnes)
    "TRACE    haut : CASSETTE    bas : BUSY    un bit MIDI = 4 points (32 us)":
        ("TRACE    top: CASSETTE    bottom: BUSY    one MIDI bit = 4 dots (32 us)",
         "TRAZA    arriba: CASETE    abajo: BUSY    un bit MIDI = 4 puntos (32 us)"),
    " écran    ": (" screen    ", " pantalla    "),
    " une bande    ESPACE résultats": (" one strip    SPACE results", " una banda    ESPACIO resultados"),
    # --- 3 RECEPTION
    "Affichage : 1 s de silence, ou RETURN": ("Shown after 1 s of silence, or RETURN",
                                              "Se muestra: 1 s de silencio, o RETURN"),
    "Octets": ("Bytes", "Bytes"),
    "Erreurs": ("Errors", "Errores"),
    "Sautes": ("Skips", "Saltos"),
    "TAPE repos ": ("TAPE idle: ", "TAPE reposo "),
    "BUSY repos ": ("BUSY idle: ", "BUSY reposo "),
    "CONTROLE ": ("CONTROL  ", "CONTROL  "),
    "PROGRAMME ": ("PROGRAM ", "PROGRAMA "),
    "PRESSION ": ("PRESSURE ", "PRESIÓN "),
    "CANAL ": ("CHAN. ", "CANAL "),                # (6 lettres : colonnes 32 à 37)
    # --- 4 JOUER
    "Note": ("Note", "Nota"),
    "Molette": ("Wheel", "Rueda"),
    "changer de son": ("  change sound", "cambiar sonido"),
    # --- les 24 sons : le nom (9 lettres au plus), ce que c'est (39)
    " Carré": (" Square", " Cuadrada"),
    "Onde carrée, volume = vélocité": ("Square wave, volume = velocity", "Onda cuadrada, volumen = velocidad"),
    " Octave": (" Octave", " Octava"),
    "Deux voix à l'octave": ("Two voices, one octave apart", "Dos voces a la octava"),
    " Chorus": (" Chorus", " Chorus"),
    "Deux voix désaccordées qui battent": ("Two detuned voices that beat", "Dos voces desafinadas que baten"),
    " Buzzer": (" Buzzer", " Buzzer"),
    "Enveloppe en dents de scie, pour basses": ("Sawtooth envelope, for basses", "Envolvente en sierra, para bajos"),
    " Triangle": (" Triangle", " Triángulo"),
    "Enveloppe en triangle, basse douce": ("Triangle envelope, soft bass", "Envolvente triangular, bajo suave"),
    " Sync": (" Sync", " Sync"),
    "Carré et dents de scie ensemble": ("Square and sawtooth together", "Cuadrada y sierra a la vez"),
    " Pincé": (" Pluck", " Punteado"),
    "Carré qui s'éteint : harpe, clavecin": ("Fading square: harp, harpsichord", "Cuadrada que se apaga: arpa, clavecín"),
    " Bruit": (" Noise", " Ruido"),
    "Bruit qui s'éteint, aigu ou grave": ("Fading noise, high or low", "Ruido que se apaga, agudo o grave"),
    " Vibrato": (" Vibrato", " Vibrato"),
    "Carré qui se met à trembler": ("Square that starts to quiver", "Cuadrada que empieza a temblar"),
    " Écho": (" Echo", " Eco"),
    "Deux échos, de plus en plus doux": ("Two echoes, softer and softer", "Dos ecos, cada vez más suaves"),
    " Basse": (" Bass", " Bajo"),
    "Carré et scie une octave dessous": ("Square, and saw one octave below", "Cuadrada, y sierra una octava abajo"),
    " Orgue": (" Organ", " Órgano"),
    "Note, octave et quinte : trois tuyaux": ("Note, octave and fifth: three pipes", "Nota, octava y quinta: tres tubos"),
    " Cordes": (" Strings", " Cuerdas"),
    "Trois voix, départ et fin en douceur": ("Three voices, soft start and end", "Tres voces, inicio y final suaves"),
    " Cloche": (" Bell", " Campana"),
    "Trois partiels qui s'éteignent": ("Three fading partials", "Tres parciales que se apagan"),
    " Quinte": (" Fifth", " Quinta"),
    "Note, quinte et octave": ("Note, fifth and octave", "Nota, quinta y octava"),
    " Majeur": (" Major", " Mayor"),
    "Un accord majeur par touche": ("One major chord per key", "Un acorde mayor por tecla"),
    " Mineur": (" Minor", " Menor"),
    "Un accord mineur par touche": ("One minor chord per key", "Un acorde menor por tecla"),
    " Arpège": (" Arpeggio", " Arpegio"),
    "Accord majeur égrené très vite": ("Major chord, broken very fast", "Acorde mayor desgranado muy rápido"),
    " Arp. min.": (" Min. arp.", " Arp. men."),
    "Accord mineur égrené très vite": ("Minor chord, broken very fast", "Acorde menor desgranado muy rápido"),
    " Arp. oct.": (" Oct. arp.", " Arp. oct."),
    "Saute sans cesse d'une octave": ("Keeps jumping one octave", "Salta sin parar una octava"),
    " Laser": (" Laser", " Láser"),
    "Glisse de l'aigu au grave": ("Slides from high to low", "Se desliza del agudo al grave"),
    " Pièce": (" Coin", " Moneda"),
    "Deux notes : la pièce ramassée": ("Two notes: picking up a coin", "Dos notas: la moneda recogida"),
    " Sirène": (" Siren", " Sirena"),
    "Monte et descend sans fin": ("Goes up and down forever", "Sube y baja sin fin"),
    " Batterie": (" Drum kit", " Batería"),
    "Une percussion par touche, do à si": ("One drum per key, C to B", "Una percusión por tecla, de do a si"),
}
# Quand la même phrase ne se traduit pas pareil partout : (étiquette, français)
AILLEURS = {
    ("txt_res", "CASSETTE"): ("CASSETTE", "  CASETE"),     # calé à droite, au-dessus des nombres
}
# Pareils dans les trois langues : touches, sigles et mots du MIDI
COMMUNS = {"MIDITEST v1.2", "CPC-MIDI", " E ", " T ", " C ", " BUSY ", "BUSY", "Total", "     OK", " >64K",
           "t =", " ms", "F8", "FE", "NOTE ON  ", "NOTE OFF ", "  VEL ", "PITCH BEND ", "AFTERTOUCH "}
# Un texte trop long pour sa petite zone : l'en-tête espagnol.  Il est rangé après
# les noms des sons (la première zone), et du vide garde sa place.
DEPLACES = {
    "es": {"txt_entete:": '        db AT,1,1,JAUNE,"CPC-MIDI",AT,29,1,CYAN,"ESPACIO",BLANC," menú",0\n'},
}
# Les lettres qui manquent à la police (src/police.asm, cases vides en français),
# relevées dans la même police par tools/gen_font.py ; Ó y a le dessin de ó.
LETTRES = {
    "es": {"á": "08107c067ec67e00", "í": "0810003818187e00", "ó": "08107cc6c6c67c00",
           "ú": "0810c6c6c6c67e00", "ñ": "3458fcc6c6c6c600"},
}


def dsk(langue):
    return os.path.join(ROOT, "build", "miditest-%s.dsk" % langue)


def symboles(langue):
    """Les adresses du programme de cette langue."""
    return os.path.join(ROOT, "build", "miditest.sym") if langue == "fr" else os.path.join(dossier(langue), "miditest.sym")


def dossier(langue):
    return os.path.join(ROOT, "build", "lang", langue)


def texte(francais, langue, etiquette=""):
    """Un texte de l'écran, dans une autre langue."""
    if langue == "fr" or francais in COMMUNS or not re.search("[^\\W\\d_]", francais):
        return francais
    return (AILLEURS.get((etiquette, francais)) or TEXTES[francais])[LANGUES.index(langue)]


def mot(francais, langue):
    """Comme texte(), pour citer l'écran sans les espaces qui calent les textes
    (« JOUER » pour « _JOUER », « RIEN » pour « ___RIEN »)."""
    source = next((t for t in list(TEXTES) + sorted(COMMUNS) if t.strip() == francais), None)
    if source is None:
        raise KeyError(francais)
    return texte(source, langue).strip()


# --- le source ----------------------------------------------------------------------
def lire(fichier):
    with open(os.path.join(SRC, fichier), encoding="utf-8") as fh:
        return fh.readlines()


def bornes(lignes, debut, suite):
    a = next(i for i, li in enumerate(lignes) if li.startswith(debut))
    b = next((i for i, li in enumerate(lignes) if suite and i > a and li.startswith(suite)), len(lignes))
    return a, b


def couper(ligne):
    """-> le code, le commentaire (un ; entre guillemets fait partie du code)."""
    m = re.match(r'(?:[^";]|"[^"]*")*', ligne.rstrip("\n"))
    return m.group(0), ligne.rstrip("\n")[m.end():]


def textes_du_source():
    """[(fichier, étiquette, texte français)], dans l'ordre."""
    out = []
    for fichier, debut, suite in ZONES:
        lignes = lire(fichier)
        a, b = bornes(lignes, debut, suite)
        etiquette = ""
        for li in lignes[a:b]:
            code, _ = couper(li)
            m = re.match(r"(\w+):", code)
            etiquette = m.group(1) if m else etiquette
            out += [(fichier, etiquette, t) for t in re.findall(r'"([^"]*)"', code)]
    return out


def octets(code):
    """La taille des données d'une ligne db, en octets."""
    m = re.search(r"\bdb\s+(.*)", code)
    if not m:
        return 0
    return sum(len(t.encode("utf-8")) if t else 1
               for t in (s.strip()[1:-1] if s.strip().startswith('"') else "" for s in
                         re.findall(r'(?:"[^"]*"|[^",])+', m.group(1))))


def traduire(ligne, etiquette, langue):
    """Une ligne du source dans cette langue."""
    code, commentaire = couper(ligne)
    code = re.sub(r'"([^"]*)"', lambda m: '"%s"' % texte(m.group(1), langue, etiquette), code)
    # HAUT,n : le fond monte d'une ligne sur les n caractères du texte qui suit
    code = re.sub(r'HAUT,\d+,"([^"]*)"', lambda m: 'HAUT,%d,"%s"' % (len(m.group(1)), m.group(1)), code)
    return code.replace("Ó", "ó") + commentaire + "\n"


def problemes():
    """Les traductions qui manquent, qui ne servent plus ou qui dépassent."""
    out, vus = [], set()
    source = textes_du_source()
    for fichier, etiquette, t in source:
        vus.add(t)
        if re.search("[^\\W\\d_]", t) and t not in TEXTES and t not in COMMUNS:
            out.append("%s, %s : « %s » n'est pas traduit" % (fichier, etiquette, t))
    out += ["« %s » n'est plus dans le source" % t for t in list(TEXTES) + sorted(COMMUNS) if t not in vus]
    out += ["%s : « %s » n'est plus dans le source" % c for c in AILLEURS if c not in {(e, t) for _, e, t in source}]
    for langue in LANGUES:
        permis = set(" !\"#%&'()*+,-./0123456789:;<=>?ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz")
        permis |= set(LETTRES.get(langue, {})) | set("Óé")
        for t, trad in TEXTES.items():
            trop = set(trad[LANGUES.index(langue)]) - permis
            if trop:
                out.append("%s : « %s » : lettre absente de la police : %s" % (langue, trad[LANGUES.index(langue)], " ".join(trop)))
    return out


# --- une langue ----------------------------------------------------------------------
def ecrire_source(langue):
    """src/*.asm -> build/lang/<langue>/ : le chemin de miditest.asm."""
    sortie = dossier(langue)
    os.makedirs(sortie, exist_ok=True)
    fichiers = {f: lire(f) for f in sorted(os.listdir(SRC)) if f.endswith(".asm")}
    deplaces = DEPLACES.get(langue, {})
    for fichier, debut, suite in ZONES:
        lignes = fichiers[fichier]
        a, b = bornes(lignes, debut, suite)
        place = sum(octets(couper(li)[0]) for li in lignes[a:b])
        if debut in deplaces:
            lignes[a:b] = ["        ds %d                   ; (%s : à la fin de sons.asm)\n" % (place, debut[:-1])]
            continue
        etiquette, zone = "", []
        for li in lignes[a:b]:
            m = re.match(r"(\w+):", li)
            etiquette = m.group(1) if m else etiquette
            zone.append(traduire(li, etiquette, langue))
        if (fichier, debut, suite) == ZONES[0]:
            zone += [x for etiq, ligne in deplaces.items() for x in (etiq + "\n", ligne)]
        reste = place - sum(octets(couper(li)[0]) for li in zone)
        if reste < 0:
            raise SystemExit("*** %s, zone %s : %d octets de trop en « %s » ***" % (fichier, debut, -reste, langue))
        lignes[a:b] = zone + ["        ds %d                  ; du vide : la suite garde ses adresses\n" % reste]
    if langue in LETTRES:                      # des lettres de plus dans la police
        rang = [i for i, li in enumerate(fichiers["police.asm"]) if li.strip().startswith("db ")]
        for lettre, dessin in LETTRES[langue].items():
            code = lettre.encode("utf-8")[1]
            i = rang[code - 32]
            if fichiers["police.asm"][i].count("#00") != 8:
                raise SystemExit("*** la case #%02X de la police n'est pas vide ***" % code)
            fichiers["police.asm"][i] = "        db %s     ; #%02x %s\n" % (
                ",".join("#" + dessin[n:n + 2] for n in range(0, 16, 2)), code, lettre)
    for nom, lignes in fichiers.items():
        s = "".join(lignes).replace("'../build/", "'../../").replace("build/miditest-fr.dsk", "build/miditest-%s.dsk" % langue)
        with open(os.path.join(sortie, nom), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(s)
    return os.path.join(sortie, "miditest.asm")


def fabriquer(langue, rasm):
    """Assemble la langue ; build/miditest-<langue>.dsk, avec l'écran de chargement."""
    import gen_screen
    source = os.path.relpath(ecrire_source(langue), ROOT)
    if os.path.exists(dsk(langue)):
        os.remove(dsk(langue))
    r = subprocess.run([rasm, source, "-fq", "-o", os.path.join("build", "lang", langue, "miditest"), "-s", "-sq"],
                       cwd=ROOT, capture_output=True, text=True, errors="replace")
    if r.returncode or not os.path.exists(dsk(langue)):
        raise SystemExit(r.stdout + r.stderr + "\n*** erreur d'assemblage (%s) ***" % langue)
    with open(os.path.join(ROOT, "build", "MIDITEST.SCR"), "rb") as fh:
        gen_screen.add_to_disk(fh.read(), dsk(langue))


def main():
    p = argparse.ArgumentParser(description="MIDITEST en anglais et en espagnol")
    p.add_argument("langues", nargs="*", help="en, es (par défaut : les deux)")
    p.add_argument("--rasm", default=os.environ.get("RASM", "rasm"))
    p.add_argument("--check", action="store_true", help="vérifie seulement les traductions")
    a = p.parse_args()
    for langue in a.langues:
        if langue not in LANGUES:
            p.error("langue inconnue : %s (choix : %s)" % (langue, ", ".join(LANGUES)))
    erreurs = problemes()
    for e in erreurs:
        print("  " + e)
    if erreurs:
        raise SystemExit("*** %d problème(s) de traduction ***" % len(erreurs))
    if a.check:
        print("Traductions : OK, %d textes en %s" % (len(TEXTES), " et ".join(LANGUES)))
        return
    for langue in a.langues or LANGUES:
        fabriquer(langue, a.rasm)


if __name__ == "__main__":
    sys.path.insert(0, HERE)
    main()
