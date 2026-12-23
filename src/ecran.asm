; ============================================================================
; L'écran de MIDITEST, sans le firmware
;
; Le firmware réactive les interruptions à chaque appel et met plus d'une
; demi-milliseconde par caractère : MIDITEST écrit donc lui-même dans la
; mémoire écran.  Un caractère coûte environ 0,25 ms, toujours le même temps,
; et les interruptions restent comme elles étaient.
;
;   mode 1, 40 colonnes : marine, jaune, cyan, blanc (les couleurs du site) ;
;   mode 2, 80 colonnes : la trace de CAPTURE ;
;   menu : le bandeau en mode 0 (16 couleurs), le texte en mode 1 dessous.
; ============================================================================

ECRAN   equ #C000

; codes dans les textes (prtxt)
AT      equ 1                   ; AT,colonne,ligne
JAUNE   equ 2                   ; encre sur fond marine
CYAN    equ 3
BLANC   equ 4
PAVE_J  equ 5                   ; marine sur jaune
PAVE_C  equ 6                   ; marine sur cyan
HAUT    equ 7                   ; HAUT,n : le fond des n caractères suivants
                                ;   monte d'une ligne de points

; signes graphiques de la police (src/police.asm)
C_HG    equ #90                 ; cadre
C_HD    equ #91
C_BG    equ #92
C_BD    equ #93
C_H     equ #94
C_V     equ #95
B_PLEIN equ #96                 ; barre
B_VIDE  equ #97
F_HAUT  equ #98                 ; flèches
F_BAS   equ #99
F_GAUCHE equ #9A
F_DROITE equ #9B
TIRET   equ #9C

; --- démarrage ---------------------------------------------------------------
; La police du mode 1 : pour chaque ligne de 8 points, 2 octets d'écran où les
; points sont allumés dans les deux plans (encre 3) ; car_m1 en tire toutes les
; couleurs avec un ET et un OU exclusif.
police_init:
        ld hl,police
        ld de,POLICE_X
        ld bc,160*8
pi_a:   push bc
        ld a,(hl)
        and #f0
        ld c,a
        rrca
        rrca
        rrca
        rrca
        or c
        ld (de),a               ; les 4 points de gauche
        inc de
        ld a,(hl)
        and #0f
        ld c,a
        rlca
        rlca
        rlca
        rlca
        or c
        ld (de),a               ; les 4 points de droite
        inc de
        inc hl
        pop bc
        dec bc
        ld a,b
        or c
        jr nz,pi_a
        ret

; --- un nouvel écran -----------------------------------------------------------
; A = mode (1 ou 2).  Tout passe en marine pendant le dessin, puis montre fait
; apparaître l'écran d'un coup.
ecran_neuf:
        di
        push af
        xor a
        ld (partage),a          ; (plus de bandeau en mode 0)
        ld (abort),a            ; affichage normal (un affichage interrompu
        ld (watch),a            ;   laissait abort à 1)
        call vbl
        ld hl,encres_marine
        call encres
        pop af
        ld (en_mode2),a
        ld hl,car_m1
        cp 2
        jr nz,en_1
        ld hl,car_m2
en_1:   ld (pc_dessin+1),hl     ; putc : la routine de ce mode
        or #8c                  ; les deux ROM coupées
        ld c,a
        ld b,#7f
        out (c),c
        ld hl,ECRAN             ; tout l'écran à 0
        ld de,ECRAN+1
        ld bc,#3fff
        ld (hl),0
        ldir
        ld hl,#0101
        call placer
        ld a,BLANC
        jp stylo

montre: call vbl                ; les couleurs, au retour de trame
        ld hl,encres_test
        jr encres

encres:                         ; HL = 16 couleurs (0 à 26), la bordure prend
        ld de,0                 ;   celle de l'encre 0
        ld a,(hl)
        push af
en_l:   ld a,(hl)
        inc hl
        call encre
        inc e
        ld a,e
        cp 16
        jr nz,en_l
        pop af                  ; (E = 16 : la bordure)
encre:                          ; encre E <- couleur A du firmware
        push hl
        ld hl,couleurs
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a
        ld b,#7f
        out (c),e
        ld a,(hl)
        out (c),a
        pop hl
        ret

couleurs:                       ; les 27 couleurs, numéros du Gate Array
        db #54,#44,#55,#5c,#58,#5d,#4c,#45,#4d
        db #56,#46,#57,#5e,#40,#5f,#4e,#47,#4f
        db #52,#42,#53,#5a,#59,#5b,#4a,#43,#4b

encres_marine:
        ds 16,1
encres_test:                    ; marine, jaune vif, cyan vif, blanc
        db 1,24,20,26
        ds 12,1

vbl:                            ; attendre le début du retour de trame
        ld b,#f5
vb_1:   in a,(c)
        rra
        jr c,vb_1
vb_2:   in a,(c)
        rra
        jr nc,vb_2
        ret

; --- les interruptions ----------------------------------------------------------
; 6 par trame, une toutes les 52 lignes ; la première tombe pendant le retour de
; trame, la quatrième à la ligne 86, juste sous le bandeau.  Hors du menu,
; partage vaut 0 : elles ne font rien (et le récepteur les coupe).
interruption:
        push af
        push bc
        ld a,(partage)
        or a
        jr z,in_fin
        ld b,#f5
        in a,(c)
        rra
        jr nc,in_ligne
        xor a                   ; retour de trame : le bandeau, en mode 0
        ld (in_n),a
        ld bc,#7f8c
        out (c),c
        ld a,(trames)
        inc a
        ld (trames),a
        jr in_fin
in_ligne:
        ld a,(in_n)
        inc a
        ld (in_n),a
        cp 3
        jr nz,in_fin
        ld bc,#7f8d             ; ligne 86 : le texte, en mode 1
        out (c),c
in_fin: pop bc
        pop af
        ei
        ret

; --- position et encre ------------------------------------------------------------
setcur:                         ; H = colonne, L = ligne (à partir de 1)
        ld a,(abort)            ; sauté après une interruption (voir putc)
        or a
        ret nz
placer:                         ; (garde BC et DE)
        push de
        ld a,l
        add a,a
        ld e,a
        ld d,0
        ld a,h
        ld hl,lignes-2
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)               ; DE = début de la ligne
        dec a
        ld l,a
        ld a,(en_mode2)
        cp 2
        jr z,pl_m2
        sla l                   ; mode 1 : 2 octets par caractère
pl_m2:  ld h,0
        add hl,de
        ld (cur_adr),hl
        pop de
        ret

lignes:
ligne = 0
        repeat 25
        dw ECRAN+ligne*80
ligne = ligne+1
        rend

stylo:                          ; A = JAUNE, CYAN... (garde BC, DE, HL)
        push hl
        add a,a
        ld hl,stylos-2*JAUNE
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a
        ld a,(hl)
        ld (pen),a
        inc hl
        ld a,(hl)
        ld (pen+1),a
        pop hl
        ret
stylos:                         ; encre OU exclusif fond, fond (4 points)
        db #f0,#00, #0f,#00, #ff,#00, #f0,#f0, #0f,#0f

; --- un caractère -----------------------------------------------------------------
; putc : quand watch <> 0 (affichage depuis le récepteur), la ligne MIDI est
; regardée avant chaque caractère : si le clavier rejoue, abort passe à 1 et la
; suite de l'affichage est sautée.  Tous les registres sont gardés.
putc:   push af
        ld a,(watch)
        or a
        jr z,pc_out
        ld a,(abort)
        or a
        jr nz,pc_skip
        call line_active
        jr z,pc_out
        ld a,1
        ld (abort),a
pc_skip:
        pop af
        ret
pc_out: pop af
pc_dessin:
        jp car_m1               ; (ou car_m2 : ecran_neuf)

car_m1:                         ; A = code (32 à 191), en cur_adr, encre pen
        push hl
        push de
        push bc
        push af
        rlca                    ; adresse = POLICE_X + (code - 32) x 16
        rlca
        rlca
        rlca
        ld e,a
        and #0f
        add a,POLICE_X/256-2
        ld d,a
        ld a,e
        and #f0
        ld e,a
        ld hl,(cur_adr)
        ld bc,(pen)             ; C = encre OU exclusif fond, B = fond
c1_l:   ld a,(de)
        inc e
        and c
        xor b
        ld (hl),a
        inc l
        ld a,(de)
        inc e
        and c
        xor b
        ld (hl),a
        dec l
        ld a,h                  ; ligne suivante ; après la 8e, retenue
        add a,8
        ld h,a
        jp nc,c1_l
        ld hl,(cur_adr)
        inc hl
        inc hl
        ld (cur_adr),hl
        pop af
        pop bc
        pop de
        pop hl
        ret

car_m2:                         ; mode 2 : un octet par ligne
        push hl
        push de
        push bc
        push af
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,police-32*8
        add hl,de
        ex de,hl
        ld hl,(cur_adr)
c2_l:   ld a,(de)
        inc de
        ld (hl),a
        ld a,h
        add a,8
        ld h,a
        jp nc,c2_l
        ld hl,(cur_adr)
        inc hl
        ld (cur_adr),hl
        pop af
        pop bc
        pop de
        pop hl
        ret

line_active:                    ; NZ : la ligne MIDI n'est pas au repos
        push bc
        ld b,#f5
        in a,(c)
        ld bc,(la_mask)         ; C = masque, B = niveau de repos
        and c
        xor b
        pop bc
        ret

watch_on:
        xor a
        ld (abort),a
        inc a
        ld (watch),a
        ret
watch_off:
        xor a
        ld (watch),a
        ret

; --- textes -------------------------------------------------------------------------
prtxt:                          ; HL = texte (0 = fin ; codes ci-dessus)
        ld a,(hl)
        inc hl
        or a
        ret z
        cp 32
        jr c,pt_code
        cp #c3                  ; UTF-8 : le second octet d'une lettre
        jr nz,pt_car            ;   accentuée est son code dans la police
        ld a,(hl)
        inc hl
pt_car: call putc
        jr prtxt
pt_code:
        cp AT
        jr z,pt_at
        cp HAUT
        jr z,pt_haut
        call stylo
        jr prtxt
pt_haut:
        ld b,(hl)
        inc hl
        push hl
        ld hl,(cur_adr)
        ld de,#3800-80          ; dernière ligne de points de la rangée du
        add hl,de               ;   dessus
        ld a,(pen+1)
        sla b
ph_1:   ld (hl),a
        inc hl
        djnz ph_1
        pop hl
        jr prtxt
pt_at:  ld d,(hl)
        inc hl
        ld e,(hl)
        inc hl
        push hl
        ex de,hl
        call setcur
        pop hl
        jr prtxt

pr_spaces:                      ; B espaces
        ld a,' '
ps_l:   call putc               ; (B fois le caractère A)
        djnz ps_l
        ret

complete:                       ; espaces jusqu'à la colonne A de la ligne
        ld h,a                  ;   msg_line (sans l'atteindre)
        ld a,(msg_line)
        ld l,a
        ld de,(cur_adr)
        push de
        call placer
        ld hl,(cur_adr)
        pop de
        ld (cur_adr),de
        or a
        sbc hl,de
        ret z
        ret c
        srl l                   ; 2 octets par caractère
        ld b,l
        jr pr_spaces

pr_hex: push af
        rrca
        rrca
        rrca
        rrca
        call pr_nib
        pop af
pr_nib: and #0f
        add a,'0'
        cp '9'+1
        jr c,pn_out
        add a,7
pn_out: jp putc

pr_a3:  ld l,a                  ; A sur 3 caractères
        ld h,0
pr_dec3:                        ; HL < 1000 sur 3 caractères
        ld e,0
        jr pd_3
pr_dec5:                        ; HL sur 5 caractères (espaces devant)
        ld e,0
        ld bc,-10000
        call pd_dig
        ld bc,-1000
        call pd_dig
pd_3:   ld bc,-100
        call pd_dig
        ld bc,-10
        call pd_dig
        ld a,l
        add a,'0'
        jp putc
pd_dig: ld a,-1
pd_l:   inc a
        add hl,bc
        jr c,pd_l
        sbc hl,bc               ; (retenue à 0 ici) : on rajoute le diviseur
        ld d,a
        or e
        ld a,' '
        jr z,pd_out
        ld e,1
        ld a,d
        add a,'0'
pd_out: jp putc

; --- gros titres : caractères de 16 x 16 points ----------------------------------------
gros:                           ; HL = texte (codes de couleur compris), en cur_adr
        ld a,(hl)
        inc hl
        or a
        ret z
        cp #c3                  ; (lettre accentuée : voir prtxt)
        jr z,gros
        cp 32
        jr nc,gr_1
        call stylo
        jr gros
gr_1:   push hl
        call car_gros
        pop hl
        jr gros

car_gros:
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,police-32*8
        add hl,de
        ex de,hl                ; DE = les 8 lignes du caractère
        ld a,(pen+1)
        or a
        jr z,cg_0
        ld hl,(cur_adr)         ; sur un fond : deux lignes de plus au-dessus
        ld bc,#3000-80
        add hl,bc
        ld c,2
cg_h:   push hl
        ld b,4
cg_h1:  ld (hl),a
        inc hl
        djnz cg_h1
        pop hl
        set 3,h
        dec c
        jr nz,cg_h
cg_0:   ld hl,(cur_adr)
        ld b,8
cg_l:   push bc
        ld a,(de)
        inc de
        ld c,a
        call cg_ligne           ; chaque ligne deux fois
        call cg_ligne
        pop bc
        djnz cg_l
        ld hl,(cur_adr)
        ld bc,4
        add hl,bc
        ld (cur_adr),hl
        ret
cg_ligne:                       ; C = 8 points -> 16 points en HL
        push hl
        ld b,4
        ld a,c
cg_p:   rlca                    ; 2 points -> 4 points
        rlca
        push af
        push hl
        and 3
        ld hl,cg_deux
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a
        ld a,(hl)
        ld hl,(pen)
        and l
        xor h
        pop hl
        ld (hl),a
        inc hl
        pop af
        djnz cg_p
        pop hl
ligne_suiv:                     ; HL -> ligne de points suivante
        ld a,h
        add a,8
        ld h,a
        ret nc
        push bc
        ld bc,#c050
        add hl,bc
        pop bc
        ret
cg_deux:
        db #00,#33,#cc,#ff

; --- l'en-tête des tests --------------------------------------------------------------
; HL = titre.  Comme le haut du site : CPC-MIDI, un filet jaune ; dessous, le
; titre en gros et un filet en tirets.
entete: push hl
        ld a,1
        call ecran_neuf
        ld hl,txt_entete
        call prtxt
        ld hl,ECRAN+80+#1000    ; lignes 10 et 11 : le filet jaune
        call filet
        ld hl,ECRAN+80+#1800
        call filet
        ld hl,#0103
        call placer
        pop hl
        call gros
        ld a,CYAN
        call stylo
        ld hl,#0105             ; 40 tirets
        call placer
        ld b,40
        ld a,TIRET
        call ps_l
        ld a,BLANC
        jp stylo

filet:  ld d,h
        ld e,l
        inc de
        ld (hl),#f0
        ld bc,79
        ldir
        ret

txt_entete:
        db AT,1,1,JAUNE,"CPC-MIDI",AT,30,1,CYAN,"ESPACE",BLANC," menu",0

; --- un cadre ---------------------------------------------------------------------------
cadre:                          ; H = colonne, L = ligne du haut, B = largeur
        push hl                 ;   intérieure, C = hauteur intérieure
        push bc
        call placer
        ld a,C_HG
        call putc
        push bc
        ld a,C_H
        call ps_l
        pop bc
        ld a,C_HD
        call putc
        pop bc
        pop hl
cd_l:   inc l
        push hl
        call placer
        ld a,C_V
        call putc
        pop hl
        push hl
        ld a,h
        add a,b
        inc a
        ld h,a
        call placer
        ld a,C_V
        call putc
        pop hl
        dec c
        jr nz,cd_l
        inc l
        call placer
        ld a,C_BG
        call putc
        ld a,C_H
        call ps_l
        ld a,C_BD
        jp putc

; --- le bandeau du menu --------------------------------------------------------------------
; Décompressé dans le tampon de capture, puis copié ligne par ligne.
bandeau:
        ld hl,bandeau_lz
        ld de,CAPBUF
bd_jeton:                       ; (jetons : voir tools/gen_screen.py, lz_pack)
        ld a,(hl)
        inc hl
        bit 7,a
        jr nz,bd_copie
        inc a                   ; octets bruts
        ld c,a
        ld b,0
        ldir
        jr bd_suite
bd_copie:
        sub 125                 ; A = longueur, puis la distance
        ld c,a
        ld b,0
        ld a,(hl)
        inc hl
        push hl
        ld h,(hl)
        ld l,a
        ld a,e
        sub l
        ld l,a
        ld a,d
        sbc a,h
        ld h,a
        ldir
        pop hl
        inc hl
bd_suite:
        push hl
        ld hl,CAPBUF+BANDEAU_H*80
        or a
        sbc hl,de
        pop hl
        jr nz,bd_jeton
        ld hl,CAPBUF            ; les lignes, à leur place dans l'écran
        ld de,ECRAN
        ld a,BANDEAU_H
bd_l:   push af
        push de
        ld bc,80
        ldir
        pop de
        ex de,hl
        call ligne_suiv
        ex de,hl
        pop af
        dec a
        jr nz,bd_l
        ret

; --- le clavier, en entier ------------------------------------------------------------------
; Même lecture directe que key_rows (validée sur le vrai CPC), pour les 10
; lignes.  Les touches sont repérées par leur place : 0 à 79, quel que soit le
; clavier (AZERTY, QWERTY).
kb_lire:
        ld bc,#f40e
        out (c),c
        ld bc,#f6c0
        out (c),c
        ld bc,#f600
        out (c),c
        ld bc,#f792             ; port A en entrée
        out (c),c
        ld hl,kb_now
        ld e,#40                ; ligne 0, lecture de l'AY
kl_l:   ld b,#f6
        out (c),e
        ld b,#f4
        in a,(c)
        ld (hl),a
        inc hl
        inc e
        ld a,e
        cp #4a
        jr nz,kl_l
        ld bc,#f782             ; port A en sortie
        out (c),c
        ld bc,#f600
        out (c),c
        ret

kb_neuve:                       ; -> A = touche qui vient d'être enfoncée,
        ld hl,kb_now            ;   #FF si aucune
        ld de,kb_prev
        ld bc,#0a00             ; B = lignes, C = touche
        ld a,#ff
        ld (kb_vue),a
kn_l:   ld a,(hl)
        push af
        cpl                     ; enfoncées maintenant...
        ex de,hl
        and (hl)                ; ... et pas avant
        ex de,hl
        jr z,kn_n
        push bc
kn_b:   rrca
        jr c,kn_t
        inc c
        jr kn_b
kn_t:   ld a,c
        ld (kb_vue),a
        pop bc
kn_n:   pop af
        ld (de),a
        inc hl
        inc de
        ld a,c
        add a,8
        ld c,a
        djnz kn_l
        ld a,(kb_vue)
        ret

kb_oublie:                      ; les touches déjà enfoncées ne comptent pas
        ld a,#ff
        ld (kb_tenue),a
        call kb_lire
        jr kb_neuve

; Attendre une touche (interruptions coupées ou non) -> A.  Une touche gardée
; enfoncée se répète après une demi-seconde.
attend_touche:
        call vbl
        ld a,(partage)
        or a
        call nz,anime
        call kb_lire
        call kb_neuve
        cp #ff
        jr z,at_rep
        ld (kb_tenue),a
        ld a,25
        ld (kb_rep),a
        ld a,(kb_tenue)
        ret
at_rep: ld a,(kb_tenue)
        cp #ff
        jr z,attend_touche
        ld e,a                  ; toujours enfoncée ?
        and 7
        ld b,a
        inc b
        ld a,e
        rrca
        rrca
        rrca
        and 15
        ld hl,kb_now
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a
        ld a,(hl)
at_b:   rrca
        djnz at_b
        jr c,at_lache
        ld hl,kb_rep
        dec (hl)
        jr nz,attend_touche
        ld (hl),5
        ld a,e
        ret
at_lache:
        ld a,#ff
        ld (kb_tenue),a
        jr attend_touche

; --- le menu s'anime ------------------------------------------------------------------------
; Do, mi, sol (encres 13 à 15 du bandeau) s'allument à leur tour, puis ensemble.
anime:  ld a,(trames)
        cp 24
        ret c
        xor a
        ld (trames),a
        ld a,(do_pas)
        inc a
        cp 6
        jr c,do_1
        xor a
do_1:   ld (do_pas),a
        ld e,a                  ; x 3
        add a,a
        add a,e
        ld hl,do_encres
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a
        ld e,13
do_2:   ld a,(hl)
        inc hl
        call encre
        inc e
        ld a,e
        cp 16
        jr nz,do_2
        ret
do_encres:
        db 20,26,26, 26,24,26, 26,26,16, 20,24,16, 20,24,16, 26,26,26

; --- le piano de JOUER ---------------------------------------------------------------------
; Cinq octaves, de do 2 (note 36) à do 7 (96) : 36 touches blanches d'un
; caractère de large.  Lignes de texte PIANO_L à PIANO_L + 2 : touches noires ;
; les deux suivantes : le bas des touches blanches.
PIANO_C equ 3                   ; colonne de la première touche
PIANO_L equ 18
PIANO_H equ ECRAN+(PIANO_L-1)*80+(PIANO_C-1)*2       ; en haut à gauche

piano:  ld hl,PIANO_H
        ld b,24                 ; 24 lignes avec les touches noires
pn_h:   push bc
        push hl
        ex de,hl
        ld a,5
pn_o:   ld hl,piano_octave
        ld bc,14
        ldir
        dec a
        jr nz,pn_o
        ex de,hl
        ld (hl),#ff             ; le dernier do
        inc hl
        ld (hl),#ee
        pop hl
        call ligne_suiv
        pop bc
        djnz pn_h
        ld b,16                 ; 16 lignes de touches blanches
pn_b:   push bc
        push hl
        ld b,36
pn_t:   ld (hl),#ff
        inc hl
        ld (hl),#ee
        inc hl
        djnz pn_t
        pop hl
        call ligne_suiv
        pop bc
        djnz pn_b
        ld b,72                 ; un filet cyan sous le clavier
pn_f:   ld (hl),#0f
        inc hl
        djnz pn_f
        ret

piano_octave:                   ; do  do# ré  ré# mi | fa ... si (4 points par
        db #ff,#88,#11,#88,#11,#ee      ; octet : 1 = blanc, 0 = noir)
        db #ff,#88,#11,#88,#11,#88,#11,#ee

; Une touche, allumée ou non : A = note, + #80 pour l'allumer.
touche: ld c,a
        and #7f
tq_bas: cp 36                   ; hors du dessin : ramenée d'octave en octave
        jr nc,tq_haut
        add a,12
        jr tq_bas
tq_haut:
        cp 97
        jr c,tq_ok
        sub 12
        jr tq_haut
tq_ok:  sub 36
        ld b,-7                 ; B = touches blanches des octaves d'avant
tq_oct: ld e,a
        ld a,b
        add a,7
        ld b,a
        ld a,e
        sub 12
        jr nc,tq_oct
        ld d,0                  ; E = demi-ton dans l'octave
        ld hl,touches
        add hl,de
        ld a,(hl)
        ld e,a
        and 7
        add a,b
        add a,a                 ; 2 octets par touche blanche
        bit 7,e
        jr nz,tq_noire
        ld e,a
        ld hl,PIANO_H+3*80      ; blanche : les 16 lignes du bas
        add hl,de
        ld de,#0f0e             ; allumée : cyan
        bit 7,c
        jr nz,tq_2
        ld de,#ffee
tq_2:   call tq_8
        ld bc,80
        add hl,bc
tq_8:   push hl                 ; 8 lignes de 2 octets
t8_l:   ld (hl),d
        inc hl
        ld (hl),e
        dec hl
        ld a,h
        add a,8
        ld h,a
        jp nc,t8_l
        pop hl
        ret
tq_noire:
        ld e,a
        ld hl,PIANO_H+80+1      ; noire : 16 lignes sur 24, à cheval sur les
        add hl,de               ;   deux touches blanches voisines
        ld de,#f8f1             ; allumée : jaune
        bit 7,c
        jr nz,tq_2
        ld de,#8811
        jr tq_2

touches:                        ; touche blanche de chaque demi-ton ; + #80 :
        db 0,#80,1,#81,2,3,#83,4,#84,5,#85,6    ; la noire à sa droite

        include 'police.asm'
        include 'bandeau.asm'
bandeau_lz:
        incbin '../build/BANDEAU.LZ'
