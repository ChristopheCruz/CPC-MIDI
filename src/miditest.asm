; ============================================================================
; MIDITEST - tests de réception MIDI sur Amstrad CPC 6128
;
; Module MIDI IN à optocoupleur 6N138, directement ou derrière un Pro Micro
; (promicro/promicro.ino) :
;   prise imprimante, broche 11 (BUSY)  = PPI port B, bit 6
;   prise TAPE, broche 4 (DATA IN)      = PPI port B, bit 7
;   masse commune avec le CPC
;
; Réception à 31 250 bauds entièrement logicielle : 1 bit = 32 µs = 32 NOP.
; Pendant la réception, les interruptions sont coupées et le clavier est lu
; directement (ESPACE = retour au menu).
;
; Tests : 1 SONDE (niveaux et fronts), 2 CAPTURE (205 ms échantillonnés
; toutes les 8 µs, décodage et tracé), 3 RECEPTION (octets et messages en
; direct), 4 JOUER (l'AY au clavier maître, 24 sons chiptune).
;
; v1.2 : écran aux couleurs du site, menu avec l'image (src/ecran.asm), 24
; sons (src/sons.asm).  Après le démarrage, le firmware ne sert plus.  Le
; récepteur (rx_run) et le décodeur (mp_byte) sont ceux de la v1.1, validés
; sur le vrai CPC : inchangés.
;
; Lancement sur le CPC :  RUN"MIDITEST
; ============================================================================

; Mémoire :
;   #0100-#03FF  tampon de réception, résultats d'analyse (pages entières)
;   #0400-#3FFF  le programme
;   #4000-#A3FF  tampon de capture ; aussi : messages de RECEPTION, bandeau
;   #A400-#ADFF  la police, prête à afficher ; #AE00-#AE7F  l'écho
;   #C000-#FFFF  l'écran ; la pile descend de #C000
RING     equ #0100              ; octets reçus (tampon circulaire)
st_cas   equ #0200              ; résultats de l'analyse : cassette
st_busy  equ #0300              ;                          BUSY
POLICE_X equ #A400
ECHO_T   equ #AE00
PILE     equ #C000

        org #0400
        run start
debut:

CAPBUF  equ #4000               ; tampon de capture : 100 blocs de 256
CAPBLK  equ 100
NSAMP   equ CAPBLK*256          ; 25 600 échantillons x 8 µs = 204,8 ms
CAPEND  equ CAPBUF+NSAMP        ; #A400
MASK_CAS  equ #80               ; port B bit 7 : entrée cassette
MASK_BUSY equ #40               ; port B bit 6 : BUSY de l'imprimante
PAGE    equ 2560                ; échantillons par écran de tracé (4 x 640)

; résultats d'analyse d'une entrée (structure alignée sur 256 octets)
ST_IDLE  equ 0                  ; niveau de repos (0 / 1)
ST_EDGES equ 1                  ; nombre de fronts (2 octets)
ST_MIN0  equ 3                  ; impulsion active la plus courte (échantillons)
ST_MIN1  equ 5                  ; impulsion de repos la plus courte
ST_NB    equ 7                  ; octets décodés
ST_FERR  equ 8                  ; erreurs de trame (2 octets)
ST_BYTES equ 16                 ; octets décodés (240 au plus)
ST_MAXB  equ 240

; touches, par leur place sur le clavier (AZERTY ou QWERTY : la même)
T_HAUT   equ 0
T_DROITE equ 1
T_BAS    equ 2
T_GAUCHE equ 8
T_ESPACE equ 47
T_T      equ 51
T_E      equ 58
T_C      equ 62
T_1      equ 64
T_2      equ 65
T_3      equ 57
T_4      equ 56
T_F1     equ 13                 ; pavé numérique
T_F2     equ 14
T_F3     equ 5
T_F4     equ 20

; ============================================================================
start:
        di
        ld sp,PILE
        ld bc,#fa7e             ; moteur du lecteur de disquette arrêté
        xor a                   ; (le firmware ne le fera plus)
        out (c),a
        ld bc,#7fc0             ; mémoire normale
        out (c),c
        ld bc,#7f8d             ; ROM coupées, mode 1
        out (c),c
        ld bc,#bc0c             ; l'écran commence en #C000
        out (c),c
        ld bc,#bd30
        out (c),c
        ld bc,#bc0d
        out (c),c
        ld bc,#bd00
        out (c),c
        ld a,#c3                ; interruptions : les nôtres (src/ecran.asm)
        ld (#0038),a
        ld hl,interruption
        ld (#0039),hl
        im 1
        call police_init
        call ay_quiet

menu:   ld a,1
        call ecran_neuf
        call bandeau
        ld hl,txt_menu
        call prtxt
        call show_input
        call kb_oublie
        call vbl
        ld a,1
        ld (partage),a          ; bandeau en mode 0, texte en mode 1
        ei
        ld hl,encres_menu
        call encres
menu_key:
        call attend_touche
        ld hl,menu_touches
        ld b,9
mk_l:   cp (hl)
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        jr z,mk_ok
        djnz mk_l
        jr menu_key
mk_ok:  ex de,hl
        jp (hl)

menu_touches:
        db T_1  : dw t_sonde
        db T_2  : dw t_capture
        db T_3  : dw t_recv
        db T_4  : dw t_play
        db T_E  : dw autre_entree
        db T_F1 : dw t_sonde
        db T_F2 : dw t_capture
        db T_F3 : dw t_recv
        db T_F4 : dw t_play

autre_entree:
        ld a,(inp_mask)
        xor MASK_CAS+MASK_BUSY
        ld (inp_mask),a
        call show_input
        jr menu_key

show_input:
        ld a,BLANC
        call stylo
        ld hl,#1017             ; colonne 16, ligne 23
        call placer
        ld a,(inp_mask)
        cp MASK_CAS
        ld hl,txt_cas
        jr z,si_p
        ld hl,txt_busy
si_p:   jp prtxt

pr_inp_short:                   ; nom court de l'entrée choisie
        ld a,(inp_mask)
        cp MASK_CAS
        ld hl,txt_cas_s
        jr z,si_p
        ld hl,txt_busy_s
        jr si_p

test_exit:                      ; retour au menu (ESPACE)
        jp menu

; ============================================================================
; Test 1 : SONDE - les deux entrées, fronts comptés par fenêtres de 105 ms
; ============================================================================
t_sonde:
        ld hl,txt_t_sonde
        call entete
        ld a,CYAN
        call stylo
        ld hl,#0106             ; un cadre par entrée
        ld bc,#2602
        call cadre
        ld hl,#010b
        ld bc,#2602
        call cadre
        ld hl,txt_sonde
        call prtxt
        ld hl,0
        ld (tot7),hl
        ld (tot6),hl
        call montre
ts_loop:
        di
        ld b,#f5
        in a,(c)
        ld d,a                  ; D = échantillon précédent
        ld hl,0                 ; fronts sur le bit 7
        ld ix,0                 ; fronts sur le bit 6
        ld a,24
        ld (ts_outer),a
ts_o:   ld c,0
ts_i:   in a,(c)
        ld e,a
        xor d
        ld d,e
        rla                     ; retenue : le bit 7 a changé
        jr nc,ts_1
        inc hl
ts_1:   rla                     ; retenue : le bit 6 a changé
        jr nc,ts_2
        inc ix
ts_2:   dec c
        jr nz,ts_i
        ld a,(ts_outer)
        dec a
        ld (ts_outer),a
        jr nz,ts_o
        ld a,d
        ld (ts_level),a
        ld (ts_e7),hl
        ld (ts_e6),ix
        call key_space
        jp z,test_exit
        call ts_show
        jr ts_loop

ts_show:
        ld hl,(tot7)
        ld de,(ts_e7)
        add hl,de
        ld (tot7),hl
        ld hl,(tot6)
        ld de,(ts_e6)
        add hl,de
        ld (tot6),hl
        ld a,JAUNE
        call stylo
        ld a,7                  ; cassette : lignes 7 et 8
        ld (msg_line),a
        ld a,(ts_level)
        rlca
        ld hl,(ts_e7)
        ld de,(tot7)
        call ts_vals
        ld a,12                 ; BUSY : lignes 12 et 13
        ld (msg_line),a
        ld a,(ts_level)
        rlca
        rlca
        ld hl,(ts_e6)
        ld de,(tot6)
ts_vals:                        ; A = niveau (bit 0), HL = fronts, DE = total
        push hl
        push de
        push hl
        and 1
        add a,'0'
        ld h,10
        call ts_at
        call putc
        ld h,20
        call ts_at
        pop hl
        call pr_dec5
        ld h,34
        call ts_at
        pop hl
        call pr_dec5
        ld a,(msg_line)
        inc a
        ld l,a
        ld h,3
        call placer
        pop hl
        ; (suite)

bar:                            ; HL = fronts : une barre de 36 caractères au plus
        srl h
        rr l
        srl h
        rr l
        ld a,h
        or a
        jr nz,bar_max
        ld a,l
        cp 37
        jr c,bar_ok
bar_max:
        ld a,36
bar_ok: ld c,a
        or a
        ld b,a
        ld a,B_PLEIN
        call nz,ps_l
        ld a,36
        sub c
        ret z
        ld b,a
        ld a,B_VIDE
        jp ps_l

ts_at:  push af                 ; colonne H de la ligne msg_line
        ld a,(msg_line)
        ld l,a
        call placer
        pop af
        ret

; ============================================================================
; Test 2 : CAPTURE - 205 ms échantillonnés toutes les 8 µs, puis analyse
; ============================================================================
t_capture:
        ld hl,txt_t_capture
        call entete
        ld hl,txt_capw
        call prtxt
        call pr_inp_short
        call montre
tc_wait:
        di
        ld a,(inp_mask)
        ld l,a
        ld b,#f5
        in a,(c)
        and l
        ld d,a                  ; D = niveau de départ de l'entrée choisie
        ld e,0
tcw:    in a,(c)
        and l
        cp d
        jr nz,tc_go             ; un front : on enregistre
        dec e
        jr nz,tcw
        push hl
        push de
        call key_space
        pop de
        pop hl
        jp z,test_exit
        ld b,#f5
        jr tcw
tc_go:  ld hl,CAPBUF
        ld e,CAPBLK
        call capture
        ld hl,txt_anal
        call prtxt
        call analyse_all
tc_show:
        call show_results
tc_key: call attend_touche
        cp T_ESPACE
        jp z,menu
        cp T_T
        jr z,tc_trace
        cp T_C
        jp z,t_capture
        jr tc_key
tc_trace:
        call trace
        jr tc_show

; Enregistrement : B = #F5, HL = tampon, E = nombre de blocs de 256.
; Un échantillon toutes les 8 µs (12 µs entre deux blocs) :
; instant de l'échantillon i = 8 i + 4 (i / 256) µs.
capture:
cap_blk:
        repeat 255
        in a,(c)                ; 4
        ld (hl),a               ; 2
        inc l                   ; 1
        nop                     ; 1
        rend
        in a,(c)
        ld (hl),a
        inc hl
        dec e
        jp nz,cap_blk
        ret

analyse_all:
        ld c,MASK_CAS
        ld ix,st_cas
        call analyse
        ld c,MASK_BUSY
        ld ix,st_busy
        ; (suite)

; Analyse d'une entrée : C = masque, IX = structure des résultats
analyse:
        push ix
        pop hl
        ld b,16
        xor a
an_clr: ld (hl),a
        inc hl
        djnz an_clr
        ld hl,0
        ld (an_edges),hl
        ld (an_ferr),hl
        ld (an_nb),a
        dec hl
        ld (an_min0),hl
        ld (an_min1),hl
        ; 1. niveau de repos : celui de la majorité des échantillons
        ld hl,CAPBUF
        ld de,0
an_c1:  ld a,(hl)
        and c
        jr z,an_c2
        inc de
an_c2:  inc hl
        ld a,h
        cp CAPEND/256
        jr nz,an_c1
        ex de,hl
        ld de,NSAMP/2
        or a
        sbc hl,de
        ld b,0                  ; B : actif <=> (octet AND C) XOR B <> 0
        jr c,an_i0
        ld b,c
        ld (ix+ST_IDLE),1
an_i0:
        ; 2. fronts et impulsions les plus courtes (première et dernière
        ;    impulsions tronquées : pas comptées)
        ld hl,CAPBUF
        ld a,(hl)
        and c
        xor b
        ld (an_prev),a
        ld a,1
        ld (an_first),a
        ld de,1
        inc hl
an_e1:  ld a,(hl)
        and c
        xor b
        push hl
        ld hl,an_prev
        cp (hl)
        jr z,an_same
        ld (hl),a               ; nouvel état
        ld hl,(an_edges)
        inc hl
        ld (an_edges),hl
        ld a,(an_first)
        or a
        jr nz,an_skip
        ld a,(an_prev)
        or a
        jr z,an_end_act         ; nouvel état = repos : fin d'une impulsion active
        ld hl,(an_min1)
        or a
        sbc hl,de
        jr c,an_skip
        ld (an_min1),de
        jr an_skip
an_end_act:
        ld hl,(an_min0)
        or a
        sbc hl,de
        jr c,an_skip
        ld (an_min0),de
an_skip:
        xor a
        ld (an_first),a
        ld de,0
an_same:
        inc de
        pop hl
        inc hl
        ld a,h
        cp CAPEND/256
        jr nz,an_e1
        ; 3. décodage : bit de start, 8 bits au milieu (4 échantillons par
        ;    bit), bit de stop
        ld hl,CAPBUF
dc_find:
        ld a,h
        cp CAPEND/256
        jr nc,dc_done
        ld a,(hl)
        and c
        xor b
        jr nz,dc_start
        inc hl
        jr dc_find
dc_start:
        ld de,37
        push hl
        add hl,de
        ld a,h
        pop hl
        cp CAPEND/256
        jr nc,dc_done           ; octet coupé par la fin de la capture
        ld de,5
        add hl,de
        ld d,8
dc_bit: ld a,(hl)
        and c
        xor b
        sub 1                   ; retenue = échantillon au repos = bit à 1
        rr e
        inc hl
        inc hl
        inc hl
        inc hl
        dec d
        jr nz,dc_bit
        ld a,(hl)               ; bit de stop (début + 37)
        and c
        xor b
        jr nz,dc_ferr
        ld a,(an_nb)
        cp ST_MAXB
        jr nc,dc_find
        ld d,a
        inc a
        ld (an_nb),a
        ld a,d
        add a,ST_BYTES
        push hl
        push ix
        pop hl
        ld l,a
        ld (hl),e
        pop hl
        jr dc_find
dc_ferr:
        push hl
        ld hl,(an_ferr)
        inc hl
        ld (an_ferr),hl
        pop hl
dc_fe1: ld a,h                  ; attendre le retour au repos
        cp CAPEND/256
        jr nc,dc_done
        ld a,(hl)
        and c
        xor b
        jr z,dc_find
        inc hl
        jr dc_fe1
dc_done:
        ld hl,(an_edges)
        ld (ix+ST_EDGES),l
        ld (ix+ST_EDGES+1),h
        ld hl,(an_min0)
        ld (ix+ST_MIN0),l
        ld (ix+ST_MIN0+1),h
        ld hl,(an_min1)
        ld (ix+ST_MIN1),l
        ld (ix+ST_MIN1+1),h
        ld a,(an_nb)
        ld (ix+ST_NB),a
        ld hl,(an_ferr)
        ld (ix+ST_FERR),l
        ld (ix+ST_FERR+1),h
        ret

show_results:
        ld hl,txt_t_capture
        call entete
        ld hl,txt_res
        call prtxt
        ld a,JAUNE
        call stylo
        ld ix,st_cas
        ld a,25
        call res_col
        ld ix,st_busy
        ld a,35
        call res_col
        ld ix,st_cas
        ld a,(inp_mask)
        cp MASK_CAS
        jr z,sr_1
        ld ix,st_busy
sr_1:   ld hl,#0b0e             ; colonne 11, ligne 14
        call setcur
        call pr_inp_short
        ld a,CYAN
        call stylo
        ld a,15                 ; les octets : lignes 15 à 17, 13 par ligne
        ld (msg_line),a
        ld hl,#010f
        call setcur
        ld b,(ix+ST_NB)
        ld a,b
        or a
        jr z,rb_none
        push ix
        pop hl
        ld l,ST_BYTES
        ld c,13
rb_l:   ld a,(hl)
        call pr_hex
        ld a,' '
        call putc
        inc hl
        dec c
        jr nz,rb_n
        ld c,13
        ld a,(msg_line)
        inc a
        ld (msg_line),a
        cp 18
        jr z,rb_msgs
        push hl
        ld l,a
        ld h,1
        call setcur
        pop hl
rb_n:   djnz rb_l
rb_msgs:
        call mp_reset
        ld hl,print_live
        ld (mp_handler),hl
        ld a,18                 ; les messages : lignes 18 à 23
        ld (msg_line),a
        ld (msg_min),a
        ld a,23
        ld (msg_max),a
        xor a
        ld (msg_wrap),a
        ld (msg_prev),a
        ld b,(ix+ST_NB)
        push ix
        pop hl
        ld l,ST_BYTES
rb_m:   ld a,(hl)
        push hl
        push bc
        call mp_byte
        pop bc
        pop hl
        inc hl
        djnz rb_m
        jp montre
rb_none:
        ld hl,txt_none
        call prtxt
        jp montre

res_col:                        ; A = colonne, IX = résultats
        ld (rc_col),a
        ld l,7
        call rc_at
        ld l,(ix+ST_IDLE)
        ld h,0
        call pr_dec5
        ld l,8
        call rc_at
        ld l,(ix+ST_EDGES)
        ld h,(ix+ST_EDGES+1)
        call pr_dec5
        ld l,9
        call rc_at
        ld l,(ix+ST_MIN0)
        ld h,(ix+ST_MIN0+1)
        call pr_us
        ld l,10
        call rc_at
        ld l,(ix+ST_MIN1)
        ld h,(ix+ST_MIN1+1)
        call pr_us
        ld l,11
        call rc_at
        ld l,(ix+ST_NB)
        ld h,0
        call pr_dec5
        ld l,12
        call rc_at
        ld l,(ix+ST_FERR)
        ld h,(ix+ST_FERR+1)
        call pr_dec5
        ld a,(rc_col)           ; (7 lettres)
        sub 2
        ld h,a
        ld l,13
        call setcur
        ; verdict : RIEN (aucun front), OK (octets sans erreur),
        ;           BRUIT (des fronts, aucun octet), DEFORME (erreurs)
        ld a,(ix+ST_EDGES)
        or (ix+ST_EDGES+1)
        ld hl,txt_v_rien
        jr z,rc_v
        ld a,(ix+ST_FERR)
        or (ix+ST_FERR+1)
        ld hl,txt_v_def
        jr nz,rc_v
        ld a,(ix+ST_NB)
        or a
        ld hl,txt_v_bruit
        jr z,rc_v
        ld hl,txt_v_ok
rc_v:   jp prtxt
rc_at:  ld a,(rc_col)
        ld h,a
        jp setcur

pr_us:                          ; HL = échantillons -> µs (x 8), "-" si aucun
        ld a,h
        and l
        inc a
        jr z,pu_none
        ld a,h
        cp #20
        jr nc,pu_big
        add hl,hl
        add hl,hl
        add hl,hl
        jp pr_dec5
pu_none:
        ld hl,txt_dash
        jp prtxt
pu_big: ld hl,txt_big
        jp prtxt

; --- tracé du signal : 4 bandes de 640 échantillons (5,1 ms chacune) ---------
trace:
        ld a,2                  ; mode 2 : un point par échantillon
        call ecran_neuf
        ld hl,txt_trace
        call prtxt
        ld hl,0
        ld (tr_off),hl
        call tr_draw
        call montre
tr_key: call attend_touche
        cp T_ESPACE
        ret z
        ld de,PAGE
        cp T_DROITE             ; écran suivant
        jr z,tr_fwd
        cp T_GAUCHE             ; écran précédent
        jr z,tr_back
        ld de,640
        cp T_BAS                ; une bande plus loin
        jr z,tr_fwd
        cp T_HAUT               ; une bande avant
        jr nz,tr_key
tr_back:
        ld hl,(tr_off)
        or a
        sbc hl,de
        jr nc,tr_set
        ld hl,0
        jr tr_set
tr_fwd: ld hl,(tr_off)
        add hl,de
        push hl
        ld de,NSAMP-PAGE
        or a
        sbc hl,de
        pop hl
        jr c,tr_set
        ld hl,NSAMP-PAGE
tr_set: ld (tr_off),hl
        call tr_draw
        jr tr_key

tr_draw:
        xor a
        ld (tr_s),a
tr_sl:  ld a,(tr_s)
        ld c,a
        add a,a
        add a,a
        add a,c
        add a,2
        ld (tr_r),a             ; ligne de texte (0 = haut) : 2, 7, 12, 17
        inc a
        ld l,a
        ld h,1
        call setcur
        ld hl,(tr_off)
        ld a,(tr_s)
        or a
        jr z,tr_l2
        ld b,a
        ld de,640
tr_l1:  add hl,de
        djnz tr_l1
tr_l2:  ld (tr_idx),hl
        call pr_time
        ld a,(tr_r)
        inc a
        ld c,MASK_CAS
        call draw_trace
        ld a,(tr_r)
        add a,3
        ld c,MASK_BUSY
        call draw_trace
        ld a,(tr_s)
        inc a
        ld (tr_s),a
        cp 4
        jr nz,tr_sl
        ret

pr_time:                        ; "t =  12.3 ms" pour l'échantillon tr_idx
        ld hl,txt_t
        call prtxt
        ld hl,(tr_idx)
        add hl,hl               ; dixièmes de ms = i x 8 / 100 = 2 i / 25
        ld c,25
        call div16_8
        ld c,10
        call div16_8
        push af
        call pr_dec3
        ld a,'.'
        call putc
        pop af
        add a,'0'
        call putc
        ld hl,txt_ms
        jp prtxt

; Une trace : A = ligne de texte du niveau haut, C = masque.
; Niveau 1 sur les lignes de pixels 2-3 de cette ligne, niveau 0 sur les
; lignes 2-3 de la suivante, fronts tracés entre les deux.
draw_trace:
        ld l,a
        ld a,c
        ld (dt_mask),a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld d,h
        ld e,l
        add hl,hl
        add hl,hl
        add hl,de               ; x 80
        ld de,#C000
        add hl,de
        ld (dt_scr),hl          ; ligne de pixels 0, colonne 0
        ld hl,(tr_idx)
        ld de,CAPBUF
        add hl,de
        ld a,(hl)
        and c
        add a,#ff
        ld a,0
        rla
        ld (dt_prev),a          ; bit 0 = niveau du premier échantillon
        ld b,80
dt_col: push bc
        ld e,0
        ld b,8
dt_px:  ld a,(hl)
        and c
        add a,#ff               ; retenue = niveau 1
        rl e
        inc hl
        djnz dt_px
        ld a,(dt_prev)
        rra                     ; retenue = dernier niveau de l'octet précédent
        ld a,e
        rra
        xor e
        ld d,a                  ; D = pixels où le niveau change
        ld a,e
        ld (dt_prev),a
        push hl
        ld hl,(dt_scr)
        ld a,e
        or d
        ld b,a                  ; niveau haut + fronts
        ld a,h
        add a,#10
        ld h,a
        ld (hl),b               ; ligne 2
        ld a,h
        add a,#08
        ld h,a
        ld (hl),b               ; ligne 3
        ld c,4
dt_up:  ld a,h
        add a,#08
        ld h,a
        ld (hl),d               ; lignes 4 à 7 : fronts
        dec c
        jr nz,dt_up
        ld hl,(dt_scr)
        ld bc,80
        add hl,bc               ; ligne de texte suivante
        ld (hl),d               ; lignes 0 et 1 : fronts
        ld a,h
        add a,#08
        ld h,a
        ld (hl),d
        ld a,e
        cpl
        or d
        ld b,a                  ; niveau bas + fronts
        ld a,h
        add a,#08
        ld h,a
        ld (hl),b               ; ligne 2
        ld a,h
        add a,#08
        ld h,a
        ld (hl),b               ; ligne 3
        ld hl,(dt_scr)
        inc hl
        ld (dt_scr),hl
        pop hl
        pop bc
        ld a,(dt_mask)          ; (C a servi de compteur)
        ld c,a
        djnz dt_col
        ret

; ============================================================================
; Tests 3 et 4 : réception en direct
; ============================================================================
t_recv:
        ld hl,txt_t_recv
        call entete
        ld hl,txt_recv
        call prtxt
        ld hl,txt_compteurs
        call prtxt
        call rx_setup
        call pr_repos
        call mp_reset
        ld hl,log_msg
        ld (mp_handler),hl
        ld hl,CAPBUF
        ld (log_w),hl
        ld (log_r),hl
        xor a
        ld (quiet),a
        ld (ri_dirty),a
        ld (kp_prev),a
        ld a,6
        ld (msg_line),a
        ld (msg_min),a
        ld a,21
        ld (msg_max),a
        ld a,1
        ld (msg_wrap),a
        xor a
        ld (msg_prev),a
        call rx_counters
        call montre
        ld hl,recv_idle
        ld (rx_handler),hl
        call rx_run
        jp test_exit

pr_repos:                       ; ligne 25 : l'entrée et son niveau de repos
        ld hl,#1c19             ; colonne 28
        call placer
        ld a,CYAN
        call stylo
        ld a,(inp_mask)
        cp MASK_CAS
        ld hl,txt_rep_c
        jr z,rp_1
        ld hl,txt_rep_b
rp_1:   call prtxt
        ld a,(rx_idlev)
        add a,'0'
        jp putc

; Pendant qu'on joue, le récepteur ne doit jamais être sourd : un appel ne
; fait que décoder les octets reçus (quelques dizaines de µs).  L'affichage,
; plus long, attend un vrai silence.
recv_idle:                      ; décoder tout de suite, afficher après 1 s
        ld a,(rx_read)
        cp e
        jr z,ri_quiet
ri_l:   ld l,a
        ld h,RING/256
        ld a,(hl)
        push de
        call mp_byte
        pop de
        ld hl,(rx_count)
        inc hl
        ld (rx_count),hl
        ld a,(rx_read)
        inc a
        ld (rx_read),a
        cp e
        jr nz,ri_l
        call recu
        jp rec_keys
ri_quiet:
        call quiet_tick
        cp 140                  ; 140 x 7,2 ms : 1 s de silence
        jr nz,ri_keys
        ld a,(ri_dirty)
        or a
        jr z,ri_keys            ; rien de neuf (FE seuls)
        call vrai_silence
        jr nz,ri_keys
        push de
        call watch_on
        call show_log
        call rx_counters
        call watch_off
        pop de
        ld a,(abort)            ; interrompu : on réaffichera
        ld (ri_dirty),a
ri_keys:
        jp rec_keys

rec_keys:                       ; A <> 0 : ESPACE ; RETURN / ENTER : afficher
        ld hl,kc_div            ;   tout de suite (sinon : après 1 s de silence)
        dec (hl)                ; clavier lu 1 appel sur 16 (comme la v1 :
        ld a,(hl)               ;   ces appels sont aussi courts qu'avant)
        and 15
        jr z,rk_read
        xor a
        ret
rk_read:
        call key_scan
        or a
        ret z
        bit 7,a
        jr nz,kq_quit
        and KB_SHOW
        ret z
        call show_now           ; (sans surveiller la ligne : l'horloge
        call show_log           ;   l'interromprait sans cesse)
        call rx_counters
        xor a
        ld (ri_dirty),a
        jp after_display        ; A = 0 : on continue

kq_quit:
        ld a,1
        ret

; Le Pro Micro réveille le CPC avant de rejouer.  Si ce réveil commence pendant
; un appel, le récepteur le saute en entier (Sautes) : la ligne a l'air calme,
; mais une note arrive dans 5 ms.  Ce n'est pas le moment de dessiner.
vrai_silence:                   ; NZ : un octet a été sauté depuis le dernier
        ld a,(rx_skips)         ;   reçu ; on recompte 1 s
        ld hl,skips_vu
        cp (hl)
        ret z
        ld (hl),a
        ld hl,quiet
        ld (hl),0
        ret
recu:                           ; des octets viennent d'arriver
        xor a
        ld (quiet),a
        ld a,(rx_skips)
        ld (skips_vu),a
        ret

quiet_tick:                     ; un appel de plus sans octet : A = silence
        ld hl,quiet
        ld a,(hl)
        inc a
        jr z,qt_max             ; reste à 255
        ld (hl),a
        cp 1
        ret nz
        xor a                   ; 7 ms de silence : message suivant aligné
        ld (mp_cnt),a           ;   (un octet perdu ne décale plus rien)
        inc a
        ret
qt_max: dec a
        ret

log_msg:                        ; un message complet : noté (4 octets)
        ld hl,(log_w)
        ld a,(mp_rs)
        ld (hl),a
        inc hl
        ld a,(mp_d1)
        ld (hl),a
        inc hl
        ld a,(mp_d2)
        ld (hl),a
        inc hl
        ld a,(mp_need)
        ld (hl),a
        inc hl
        ld a,h
        cp CAPEND/256
        jr c,lm_ok
        ld hl,CAPBUF            ; plein : on repart du début
        ld (log_r),hl
lm_ok:  ld (log_w),hl
        ld a,1
        ld (ri_dirty),a
        ret

show_log:                       ; les messages notés depuis la dernière fois
        ld hl,(log_w)           ; (les 16 derniers au plus)
        ld de,(log_r)
        or a
        sbc hl,de
        ret z
        ld bc,16*4
        or a
        sbc hl,bc
        jr c,sl_l
        ld hl,(log_w)
        or a
        sbc hl,bc
        ld (log_r),hl
sl_l:   ld a,(abort)
        or a
        ret nz                  ; le clavier rejoue : la suite plus tard
        ld hl,(log_r)
        ld de,(log_w)
        or a
        sbc hl,de
        ret z
        add hl,de
        ld a,(hl)
        ld (pv_rs),a
        inc hl
        ld a,(hl)
        ld (pv_d1),a
        inc hl
        ld a,(hl)
        ld (pv_d2),a
        inc hl
        ld a,(hl)
        ld (pv_need),a
        inc hl
        ld (log_r),hl
        call print_msg
        jr sl_l

print_live:                     ; CAPTURE : affiché tout de suite
        ld a,(mp_rs)
        ld (pv_rs),a
        ld a,(mp_d1)
        ld (pv_d1),a
        ld a,(mp_d2)
        ld (pv_d2),a
        ld a,(mp_need)
        ld (pv_need),a
        jp print_msg

; ============================================================================
; Test 4 : JOUER
; ============================================================================
t_play:
        ld hl,txt_t_play
        call entete
        ld hl,txt_play
        call prtxt
        ld hl,txt_compteurs
        call prtxt
        xor a                   ; les 24 sons
tp_n:   push af
        call nom_lance
        call tx_tout
        pop af
        inc a
        cp NB_SONS
        jr nz,tp_n
        ld a,(inst)
        ld (inst_shown),a
        call descr_lance
        call tx_tout
        call piano
        call rx_setup
        call pr_repos
        call mp_reset
        ld hl,play_msg
        ld (mp_handler),hl
        ld hl,tenues            ; aucune touche enfoncée ni allumée
        ld de,tenues+1
        ld bc,31
        ld (hl),b
        ldir
        xor a
        ld (pl_show),a
        ld (pl_neuf),a
        ld (quiet),a
        ld (kp_prev),a
        ld (if_etape),a
        ld (piano_sale),a
        ld (pm_vu),a
        ld (md_ms),a
        ld (inst_dem),a
        ld a,3
        ld (kc_tour),a
        ld a,64                 ; molette au milieu (dessinée ainsi : txt_play)
        call mo_regle
        ld a,(pb_col)
        ld (pb_vue),a
        call rx_counters
        ld hl,play_debut
        ld (rx_handler),hl
        ld a,(inst)
        call inst_select        ; mélangeur, enveloppe du son
        xor a
        ld (pb_sale),a
        ld (lourd),a
        call montre
        call rx_run
        di
        call ay_quiet
        jp test_exit

play_debut:                     ; tant que rien n'est arrivé : clavier lu souvent
        ld a,(rx_read)
        cp e
        jp z,pi_quiet
        ld a,15                 ; (pi_pm le relira souvent)
        ld (kc_tour),a
        ld hl,play_idle
        ld (rx_handler),hl
play_idle:                      ; jouer les messages reçus
        ld a,(rx_read)
        cp e
        jp z,pi_quiet
pi_l:   ld l,a
        ld h,RING/256
        ld a,(hl)
        push de
        call mp_byte
        pop de
        ld hl,(rx_count)
        inc hl
        ld (rx_count),hl
        ld a,(rx_read)
        inc a
        ld (rx_read),a
        cp e
        jr nz,pi_l
        call recu
        ld l,e                  ; le Pro Micro se reconnaît à ses réveils : un
        dec l                   ;   octet 80 sans données
        ld h,RING/256
        ld a,(hl)
        cp #80
        jr z,pi_pm
pi_1:   ld a,(occupe)           ; rien d'autre à faire : au plus court
        or a
        jp z,play_keys
        ld hl,(cnt_f8)          ; horloge, détection active : le Pro Micro les
        ld a,h                  ;   jette, le module est donc en direct
        or l
        ld hl,(cnt_fe)
        or h
        or l
        jr z,pi_2
        xor a
        ld (pm_vu),a
pi_2:   ld hl,md_ms             ; un message dure 3 ms : le son avance d'un pas
        ld a,(hl)               ;   tous les deux ou trois messages
        add a,3
        cp 28
        jr nc,pi_3
        ld (hl),a
pi_3:   ld a,(lourd)            ; une note commence, un son est choisi : cet
        or a                    ;   appel est assez long
        jr nz,pi_long
        ld a,(hl)
        sub 7
        jr c,pi_4
        ld (hl),a
        call son_pas
        jr pi_5
pi_4:   ld a,(pb_sale)          ; la molette a bougé
        or a
        call nz,plie
pi_5:   ld a,(lourd)            ; (l'écho change de note : assez aussi)
        or a
        jp z,play_keys
pi_long:
        xor a
        ld (lourd),a
        ret
pi_pm:  ld a,1
        ld (pm_vu),a
        ld (occupe),a
        ld a,3
        ld (kc_tour),a
        jr pi_1

; Un silence (toutes les 7 ms).  En direct, le récepteur est sourd pendant ce
; temps : occupe vaut 0 dès que le son ne bouge pas et que l'écran est à jour,
; et l'appel dure alors 60 µs, comme en v1.1.
pi_quiet:
        ld a,(occupe)
        or a
        jr nz,pi_tout
        call quiet_tick
        cp 140                  ; 140 x 7,2 ms : 1 s de silence
        jr z,pi_sec
        jr play_keys
pi_tout:
        ld a,(inst_dem)
        or a
        jr nz,pi_son            ; un autre son a été demandé (flèches)
        call quiet_tick
        push af
        ld a,(pb_sale)
        or a
        jr nz,pi_plie           ; la molette d'abord, le pas attendra
        call son_pas            ; le son avance d'un pas
        pop af
        cp 140
        jr z,pi_sec
        ld a,(lourd)
        or a
        jr nz,pi_long
        ld a,(kc_div)           ; le clavier du CPC sera lu : assez pour cet
        dec a                   ;   appel
        ld hl,kc_tour
        and (hl)
        jr z,play_keys
        ld a,(pm_vu)            ; un bout d'affichage (la note et le piano :
        ld (tr_ok),a            ;   seulement derrière le Pro Micro)
        call tranche
        jr nz,play_keys
        ld a,(s_pas+1)          ; tout est à jour : que reste-t-il à suivre ?
        ld hl,pm_vu
        or (hl)
        ld (occupe),a
        jr play_keys
pi_plie:
        call plie
        pop af
        jr play_keys
pi_son: dec a
        call inst_select        ; (l'écran suivra, un bout à la fois)
        xor a
        ld (inst_dem),a
        ld (lourd),a
        ret
pi_sec: ld a,(pl_neuf)
        or a
        jr z,play_keys
        call vrai_silence
        jr nz,play_keys
        ld a,1                  ; tout le reste, tant que la ligne se tait
        call montre_tout
        jr nz,play_keys
        call watch_on
        call rx_counters
        call watch_off
        ld a,(abort)            ; interrompu : on réaffichera
        ld (pl_neuf),a

play_keys:                      ; A <> 0 : ESPACE ; flèches : son ; RETURN,
        ld hl,kc_div            ;   ENTER : afficher.  Clavier lu 1 appel sur 4
        dec (hl)                ;   (30 ms : les appuis brefs comptent), 1 sur
        ld a,(kc_tour)          ;   16 quand le module est en direct (v1.1)
        and (hl)
        jr z,pk_read
        xor a
        ret
pk_read:
        call key_scan
        or a
        ret z
        bit 7,a
        jp nz,kq_quit
        ld b,a
        and KB_SHOW
        jr nz,pk_show
        ld a,(inst)
        bit 0,b                 ; haut, bas : le son d'avant, d'après
        jr z,pk_1
        dec a
pk_1:   bit 2,b
        jr z,pk_2
        inc a
pk_2:   bit 4,b                 ; gauche, droite : l'autre colonne
        jr z,pk_3
        sub 8
pk_3:   bit 3,b
        jr z,pk_4
        add a,8
pk_4:   bit 7,a
        jr z,pk_5
        add a,NB_SONS
pk_5:   cp NB_SONS
        jr c,pk_6
        sub NB_SONS
pk_6:   inc a                   ; au prochain appel : celui-ci a déjà joué
        ld (inst_dem),a         ;   un pas et lu le clavier
        ld (occupe),a
        xor a
        ret
pk_show:
        xor a
        call montre_tout
        call show_now
        call rx_counters
        xor a
        ld (pl_neuf),a
        jp after_display        ; A = 0 : on continue

play_msg:                       ; un message complet (mp_rs, mp_d1, mp_d2)
        ld a,1
        ld (pl_neuf),a
        ld a,(mp_rs)
        and #f0
        cp #90
        jr z,pm_on
        cp #80
        jr z,pm_off
        cp #b0
        jr z,pm_ctl
        cp #e0
        jp z,molette
        cp #c0
        ret nz
        ld a,(mp_d1)            ; changement de programme : son 1 à 24
pm_p:   cp NB_SONS
        jp c,inst_select
        sub NB_SONS
        jr pm_p
pm_ctl: ld a,(mp_d1)            ; contrôleurs 120 à 127 : tout s'arrête
        cp 120
        ret c
        cp 121                  ; (121 : et la molette revient au milieu)
        ld a,64
        call z,mo_regle
        ld hl,tenues
        ld de,tenues+1
        ld bc,15
        ld (hl),b
        ldir
        ld a,l
        ld (piano_sale),a
        ld a,(inst)
        jp inst_select
pm_on:  ld a,(mp_d2)
        or a
        jr z,pm_off             ; Note On vélocité 0 = Note Off
        ld c,a
        ld a,(mp_d1)
        call voice_on
        ld b,1
        jr tenue
pm_off: ld a,(mp_d1)
        ld hl,cur_note
        cp (hl)
        call z,note_off         ; (sinon : pas la note qui sonne)
        ld b,0
tenue:                          ; la touche mp_d1 est enfoncée (B = 1) ou non
        ld a,(mp_d1)
        ld c,a
        and 7
        ld hl,bits
        add a,l                 ; (même page)
        ld l,a
        ld d,(hl)               ; D = son bit...
        ld a,c
        rrca
        rrca
        rrca
        and 15
        ld hl,tenues
        add a,l
        ld l,a                  ; ... dans l'octet HL
        ld (piano_sale),a       ; (jamais 0) le piano commencera par là
        ld a,d
        dec b
        jr nz,te_non
        or (hl)
        jr te_fin
te_non: cpl
        and (hl)
te_fin: ld (hl),a
        ret

note_off:                       ; la note qui sonne est relâchée
        ld (hl),#ff
        ld a,(s_off)            ; 0 : voie A, 1 : A et B, 2 : rien, 3 : les trois
        cp 2
        ret z                   ; le son s'éteint seul
        jp nc,muet
        or a
        ld a,9
        ld c,0
        call nz,ay_write
        ld a,8
        ld c,0
        jp ay_write

; --- l'écran de JOUER, un bout à la fois --------------------------------------
; Rien ne presse : à chaque appel dans un silence, deux caractères ou une
; touche du piano (0,6 ms au plus).  Le récepteur n'est presque pas sourd.
tranche:                        ; -> NZ : un bout dessiné, Z : tout est à jour
        ld a,(tx_reste)
        or a
        jr nz,tr_tx             ; un texte est commencé
        ld a,(if_etape)
        or a
        jr nz,tr_etape
        ld a,(inst)
        ld hl,inst_shown
        cp (hl)
        jr nz,tr_nom
        ld a,(tr_ok)
        or a
        ret z
        ld a,(piano_sale)
        or a
        jp nz,tr_piano
tr_note:
        ld a,(pl_show)
        or a
        jr z,tr_molette
        xor a
        ld (pl_show),a
        ld a,(pl_note)          ; la dernière note et sa vélocité
        call note_txt
        inc hl
        ld a,(pl_vel)
        call vel_txt
        ld hl,tampon
        ld de,#0610             ; colonne 6, ligne 16
        ld b,7
        ld a,JAUNE
        call tx_lance
        or 1
        ret
tr_tx:  call tx_suite
        or 1
        ret
tr_molette:
        ld a,(pb_col)
        ld hl,pb_vue
        ld b,(hl)
        cp b
        ret z                   ; tout est à jour
        bit 7,b
        jr nz,tm_neuf
        ld (hl),#ff             ; le curseur quitte son ancienne place...
        ld a,b
        ld bc,CYAN*256+C_H
        jr tm_1
tm_neuf:
        ld (hl),a               ; ... et, au prochain appel, prend la nouvelle
        ld bc,JAUNE*256+B_PLEIN
tm_1:   add a,27                ; A = place, B = encre, C = caractère
        ld h,a
        ld l,16
        call placer             ; (garde BC, comme stylo)
        ld a,b
        call stylo
        ld a,c
        call car_m1
        or 1
        ret
tr_nom: ld a,(hl)               ; le son a changé : l'ancien nom redevient
        call nom_lance          ;   blanc...
        ld a,1
        ld (if_etape),a
        or a
        ret
tr_etape:
        dec a
        jr nz,tr_descr
        ld a,(inst)             ; ... le nouveau passe sur fond jaune...
        ld (inst_shown),a
        call nom_lance
        ld a,2
        ld (if_etape),a
        or a
        ret
tr_descr:
        call descr_lance        ; ... et sa description
        xor a
        ld (if_etape),a
        inc a
        ret

tr_piano:                       ; A = octet de tenues qui a changé
        ld l,a
        ld h,tenues>>8          ; (/ 256 arrondirait)
        add a,16
        ld e,a
        ld d,h                  ; DE = le même dans dessinees
        ld a,(de)
        xor (hl)
        jr nz,tp_dif
        ld hl,tenues            ; à jour : un autre ?  (cherché maintenant,
        ld de,dessinees         ;   dessiné au prochain appel)
        ld b,16
tp_l:   ld a,(de)
        xor (hl)
        jr nz,tp_aut
        inc l
        inc e
        djnz tp_l
        ld (piano_sale),a       ; (A = 0) non : le piano est à jour
        or 1
        ret
tp_aut: ld a,l
        ld (piano_sale),a
        or a
        ret
tp_dif: ld b,a                  ; (les bits différents)
        ld a,l
        sub tenues&255          ; première note de cet octet
        add a,a
        add a,a
        add a,a
        ld c,a
        ld a,b
        ld b,c
        ld c,1
tp_b:   rrca
        jr c,tp_t
        inc b
        sla c
        jr tp_b
tp_t:   ld a,(de)               ; B = note, C = son bit
        xor c
        ld (de),a
        and c                   ; nouvel état
        ld a,b
        jr z,tp_ec
        or #80
tp_ec:  call touche
        or 1
        ret

montre_tout:                    ; tous les bouts en attente ; A = 1 : tant que
        ld (mt_vu),a            ;   la ligne se tait (NZ : interrompu)
        ld a,1
        ld (tr_ok),a
mt_l:   ld a,(mt_vu)
        or a
        call nz,line_active
        ret nz
        call tranche
        jr nz,mt_l
        ret

; --- un texte écrit deux caractères à la fois ----------------------------------
nom_adr:                        ; A = son -> HL = son nom (garde A, BC)
        push af
        add a,a
        ld hl,noms
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        pop af
        ret

nom_lance:                      ; A = son : son nom, à sa place (marine sur
        call nom_adr            ;   jaune si c'est le son choisi)
        push hl
        ld b,a
        and 7
        add a,6
        ld e,a                  ; lignes 6 à 13
        ld a,b
        rrca
        rrca
        rrca
        and 3
        ld d,a                  ; colonnes 1, 14 et 27
        add a,a
        add a,d
        add a,a
        add a,a
        add a,d
        inc a
        ld d,a
        ld a,(inst)
        cp b
        ld a,PAVE_J
        jr z,nl_1
        xor a
nl_1:   ld b,12
        pop hl
        jr tx_lance

descr_lance:                    ; la description du son affiché, ligne 15
        ld a,(inst_shown)
        call nom_adr
        xor a
dl_1:   cp (hl)                 ; (après le nom)
        inc hl
        jr nz,dl_1
        ld de,#010f
        ld b,39
        ld a,JAUNE
tx_lance:                       ; HL = texte, D = colonne, E = ligne, B = largeur,
        ld (tx_ptr),hl          ;   A = encre, 0 : celles du texte
        ld (tx_fixe),a
        or a
        jr nz,tl_1
        ld a,BLANC
tl_1:   call stylo
        ld hl,(pen)
        ld (tx_pen),hl
        ld a,b
        ld (tx_reste),a
        ex de,hl
        call placer
        ld hl,(cur_adr)
        ld (tx_adr),hl
        ret

tx_suite:                       ; deux caractères de plus (un seul si le son en
                                ;   cours a lui aussi des choses à faire)
        ld hl,(tx_adr)
        ld (cur_adr),hl
        ld hl,(tx_pen)
        ld (pen),hl
        ld hl,(s_pas)
        ld a,h
        ld b,2
        or a
        jr z,tx_0
        dec b
tx_0:   ld hl,(tx_ptr)
tx_1:   ld a,(hl)
        or a
        jr z,tx_esp             ; texte fini : des espaces jusqu'au bout
        inc hl
        cp #c3                  ; (lettre accentuée : voir prtxt)
        jr z,tx_1
        cp 32
        jr nc,tx_car
        ld c,a
        ld a,(tx_fixe)
        or a
        ld a,c
        call z,stylo
        jr tx_1
tx_esp: ld a,' '
tx_car: call car_m1
        ld a,(tx_reste)
        dec a
        ld (tx_reste),a
        jr z,tx_fin
        djnz tx_1
tx_fin: ld (tx_ptr),hl
        ld hl,(cur_adr)
        ld (tx_adr),hl
        ld hl,(pen)
        ld (tx_pen),hl
        ret

tx_tout:
        call tx_suite
        ld a,(tx_reste)
        or a
        jr nz,tx_tout
        ret

note_txt:                       ; A = note MIDI -> tampon : "C#4" (60 = C 4,
        ld c,'-'                ;   "C -" sous l'octave 0) ; HL = dernière lettre
nt_l:   cp 12
        jr c,nt_d
        sub 12
        inc c
        jr nt_l
nt_d:   add a,a
        ld hl,note_names
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a
        ld a,(hl)
        ld (tampon),a
        inc hl
        ld a,(hl)
        ld (tampon+1),a
        ld a,c                  ; '-' est 3 codes avant '0' : au-delà, + 2
        cp '-'
        jr z,nt_o
        add a,2
nt_o:   ld hl,tampon+2
        ld (hl),a
        ret

vel_txt:                        ; HL = où écrire : espace, A (0 à 127) sur 3
        ld (hl),' '             ;   caractères, 0
        inc hl
        ld (hl),' '
        ld c,' '                ; à la place des dizaines s'il n'y en a pas
        cp 100
        jr c,vt_1
        sub 100
        ld (hl),'1'
        ld c,'0'
vt_1:   inc hl
        ld b,'0'
vt_2:   cp 10
        jr c,vt_3
        sub 10
        inc b
        jr vt_2
vt_3:   ld (hl),b
        push af
        ld a,b
        cp '0'
        jr nz,vt_4
        ld (hl),c
vt_4:   pop af
        inc hl
        add a,'0'
        ld (hl),a
        inc hl
        ld (hl),0
        ret

; --- affichage demandé (RETURN) ---------------------------------------------
; Dessiné en entier, sans surveiller la ligne : l'horloge du clavier (un
; octet toutes les 21 ms) l'interromprait sans cesse.  Les octets qui
; arrivent pendant ce temps sont perdus.
show_now:
        xor a
        ld (abort),a
        ld (watch),a
        ret

after_display:                  ; un octet coupé par l'affichage passe en
                                ;   entier : 0,4 ms de repos avant de reprendre
settle:                         ; (au plus 60 ms : ligne débranchée...)
        ld de,1500
st_0:   ld b,12                 ; 12 lectures sans activité, 35 µs chacune
st_1:   call line_active
        jr nz,st_2
        djnz st_1
        xor a
        ret
st_2:   dec de
        ld a,d
        or e
        jr nz,st_0
        ret                     ; (A = 0)

; Clavier du CPC, lu 1 appel du récepteur sur 16 (ou sur 4, voir play_keys) :
; les lignes 0 (flèches, ENTER), 1 (flèche gauche), 2 (RETURN) et 5 (ESPACE) en
; une seule lecture.
KB_UP    equ #01                ; flèche haut       (ligne 0, bit 0)
KB_RET   equ #02                ; RETURN            (ligne 2, bit 2)
KB_DOWN  equ #04                ; flèche bas        (ligne 0, bit 2)
KB_RIGHT equ #08                ; flèche droite     (ligne 0, bit 1)
KB_LEFT  equ #10                ; flèche gauche     (ligne 1, bit 0)
KB_ENT   equ #40                ; ENTER du pavé     (ligne 0, bit 6)
KB_SPC   equ #80                ; ESPACE            (ligne 5, bit 7)
KB_SHOW  equ KB_RET+KB_ENT

key_scan:                       ; -> A = touches qui viennent d'être
        call key_rows           ;   enfoncées (KB_...), 0 sinon
        cpl
        and KB_SPC
        ld b,a
        bit 1,d
        jr nz,ks_1
        set 3,b
ks_1:   bit 0,h
        jr nz,ks_2
        set 4,b
ks_2:   ld a,d
        cpl
        and KB_UP+KB_DOWN+KB_ENT
        or b
        ld b,a
        ld a,e
        cpl
        and 4                   ; RETURN : bit 2 -> bit 1
        rrca
        or b
        ld b,a                  ; B = touches enfoncées
        ld hl,kp_prev
        xor (hl)
        and b                   ; celles qui ne l'étaient pas
        ld (hl),b
        ret

key_rows:                       ; D = ligne 0, H = ligne 1, E = ligne 2,
        ld bc,#f40e             ;   A = ligne 5 (bit à 0 = touche enfoncée)
        out (c),c
        ld bc,#f6c0
        out (c),c
        ld bc,#f600
        out (c),c
        ld bc,#f792             ; port A en entrée
        out (c),c
        ld bc,#f640             ; ligne 0, lecture de l'AY
        out (c),c
        ld b,#f4
        in d,(c)
        ld bc,#f641             ; ligne 1
        out (c),c
        ld b,#f4
        in h,(c)
        ld bc,#f642             ; ligne 2
        out (c),c
        ld b,#f4
        in e,(c)
        ld bc,#f645             ; ligne 5
        out (c),c
        ld b,#f4
        in a,(c)
        ld bc,#f782             ; port A en sortie
        out (c),c
        ld bc,#f600
        out (c),c
        ret

; --- préparation : niveau de repos de l'entrée, code adapté ----------------
rx_setup:
        di
        ld a,(inp_mask)
        ld e,a
        ld hl,0
        ld d,8                  ; 2048 lectures (environ 25 ms)
        ld b,#f5
rs_o:   ld c,0
rs_i:   in a,(c)
        and e
        jr z,rs_z
        inc hl
rs_z:   dec c
        jr nz,rs_i
        dec d
        jr nz,rs_o
        ld a,h                  ; repos = 1 si au moins la moitié à 1
        cp 4
        ld a,0
        jr c,rs_set
        inc a
rs_set: ld (rx_idlev),a
        ld a,(inp_mask)
        ld (la_mask),a
        ld b,a
        ld a,(rx_idlev)
        or a
        jr z,rs_lp
        ld a,b
rs_lp:  ld (la_pat),a
        ; Après IN A,(C) : ADD A,A met le bit 7 dans la retenue et le bit 6
        ; dans le signe.  Saut « actif » : cassette JP NC / JP C, BUSY JP P /
        ; JP M (repos à 1 / à 0) ; saut « repos » = l'autre (opcode XOR 8).
        ld a,(inp_mask)
        cp MASK_CAS
        ld b,#d2                ; JP NC
        ld c,0                  ; NOP : bit 7 déjà dans la retenue
        jr z,rs_c
        ld b,#f2                ; JP P
        ld c,#17                ; RLA : bit 6 dans la retenue
rs_c:   ld a,(rx_idlev)
        or a
        ld a,b
        ld d,0                  ; NOP
        jr nz,rs_p
        xor 8                   ; repos à 0 : condition inverse, CPL
        ld d,#2f
rs_p:   ld (rx_jp1),a
        ld (rx_jp2),a
        ld (rx_jp3),a
        ld (rx_jps),a
        ld (rx_jpk2),a
        xor 8
        ld (rx_jpi),a
        ld (rx_jpk),a
        ld a,c
        ld (rx_rla),a
        ld a,d
        ld (rx_cpl),a
        ld hl,0
        ld (rx_errs),hl
        ld (rx_count),hl
        ld (rx_skips),hl
        ret

; --- le récepteur -----------------------------------------------------------
; B = #F5 (C sert de compteur : l'octet bas de l'adresse est ignoré),
; D = page du tampon circulaire, E = prochaine place, H = octet en cours,
; L = compteur de silence.  Durées en NOP (1 µs) dans la marge.
rx_run:
        di
        xor a
        ld (rx_read),a
        ld e,a
        ld d,RING/256
        ld b,#f5
        ld l,a
rx_idle:                        ; lectures espacées de 8, 8 et 12 µs
        in a,(c)                ; 4
        add a,a                 ; 1
rx_jp1: jp nc,rx_got            ; 3   (selon l'entrée et le repos)
        in a,(c)
        add a,a
rx_jp2: jp nc,rx_got
        in a,(c)
        add a,a
rx_jp3: jp nc,rx_got
        dec l                   ; 1
        jp nz,rx_idle           ; 3
        push de                 ; silence : 0,45 ms après un octet,
        call rx_call            ;   puis toutes les 7 ms
        di                      ; (au cas où le firmware les aurait réactivées)
        pop de
        ld b,#f5
        ld l,0
        or a
        jr nz,rx_quit
        in a,(c)                ; ligne déjà active au retour : un octet a
        add a,a                 ;   commencé pendant le traitement, à un
rx_jps: jp nc,rx_susp           ;   instant inconnu (patché « actif »)
        jp rx_idle
rx_quit:
        ei
        ret
rx_call:
        ld hl,(rx_handler)
        jp (hl)

rx_got:                         ; T0 = lecture qui a vu le start ; ici T0+8
        ld c,8                  ; 2   T0+10
        ld a,7                  ; 2   T0+12
        jr rx_dl                ; 3   T0+15, attente 27 : lecture à T0+42
rx_bit: nop                     ; 3
        nop
        nop
        ld a,4                  ; 2
rx_dl:  dec a                   ; 15 (4 tours)
        jr nz,rx_dl
        in a,(c)                ; 4   milieu du bit en moyenne (start vu
        rla                     ; 1   0 à 12 µs après le front)
rx_rla: nop                     ; 1   (RLA pour BUSY)
        rr h                    ; 2   bit de poids faible en premier
        dec c                   ; 1
        jr nz,rx_bit            ; 3   = 32 µs par bit
        ld l,4                  ; fin du bit 7 puis bit de stop : la ligne
rx_wi:  in a,(c)                ;   doit revenir au repos (4 essais, de
        add a,a                 ;   13 à 49 µs après le bit 7)
rx_jpi: jp c,rx_stop
        dec l
        jr nz,rx_wi
rx_ferr:                        ; toujours actif : pas de bit de stop
        ld a,#fd                ; repère d'erreur dans le tampon (#FD n'est
        ld (de),a               ;   jamais envoyé) : le décodeur reprendra
        inc e                   ;   le dernier statut sûr
        ld hl,(rx_errs)
        inc hl
        ld (rx_errs),hl
        jr rx_skw               ; la suite du message passe en entier
rx_susp:                        ; un octet a commencé pendant le traitement :
        ld hl,(rx_skips)        ;   lu à partir de son milieu, il donnerait un
        inc hl                  ;   faux statut (toutes les notes suivantes
        ld (rx_skips),hl        ;   perdues) ; il passe en entier (Sautes)
rx_skw: ld l,0                  ; attendre le repos...
rx_skx: in a,(c)
        add a,a
rx_jpk: jp c,rx_sky             ; (patché « repos »)
        dec l
        jr nz,rx_skx
        push de                 ; ligne toujours active : le traitement
        call rx_call            ;   (ESPACE...) toutes les 3 ms
        di
        pop de
        ld b,#f5
        or a
        jr z,rx_skw
        ei
        ret
rx_sky: ld l,28                 ; ...puis 0,34 ms de repos de suite : la fin
rx_skz: in a,(c)                ; 4   du message (octets collés) passe aussi
        add a,a                 ; 1
rx_jpk2:jp nc,rx_skw            ; 3   (patché « actif ») : on recommence
        dec l                   ; 1
        jr nz,rx_skz            ; 3   = 12 µs
        jr rx_we_ok
rx_stop:
        ld a,h                  ; 1
rx_cpl: nop                     ; 1   (CPL si le repos est à 0)
        ld (de),a               ; 2
        inc e                   ; 1
rx_we_ok:
        ld l,16                 ; 2   silence : 16 x 28 µs
        jp rx_idle              ; 3   le front suivant arrive 1 bit au
                                ;     moins après le retour au repos

rx_counters:                    ; lignes 24 et 25
        ld a,JAUNE
        call stylo
        ld hl,#0818
        call setcur
        ld hl,(rx_count)
        call pr_dec5
        ld hl,#1618
        call setcur
        ld hl,(rx_errs)
        call pr_dec5
        ld hl,#2318
        call setcur
        ld hl,(rx_skips)
        call pr_dec5
        ld hl,#0819
        call setcur
        ld hl,(cnt_f8)
        call pr_dec5
        ld hl,#1619
        call setcur
        ld hl,(cnt_fe)
        jp pr_dec5

; ============================================================================
; Messages MIDI : statut implicite, temps réel compté, SysEx ignoré
; ============================================================================
mp_reset:
        xor a
        ld (mp_rs),a
        ld (mp_cnt),a
        ld hl,0
        ld (mp_good),hl
        ld (cnt_fe),hl
        ld (cnt_f8),hl
        ret

mp_byte:                        ; A = octet reçu
        cp #f8
        jr nc,mp_rt
        cp #80
        jr c,mp_data
        cp #f0
        jr nc,mp_sys
        ld (mp_rs),a
        and #f0
        cp #c0
        jr z,mp_one
        cp #d0
        jr z,mp_one
        ld a,2
        jr mp_set
mp_one: ld a,1
mp_set: ld (mp_need),a
        xor a
        ld (mp_cnt),a
        ret
mp_sys: sub #f0                 ; F0-F7 : le statut implicite est gardé (un
        ld e,a                  ;   faux F1-F7, octet lu à moitié, ne fait
        ld d,0                  ;   plus perdre toutes les notes ; un clavier
        ld hl,sys_skip          ;   renvoie de toute façon son statut) ;
        add hl,de               ;   leurs données sont sautées
        ld a,(hl)
        ld (mp_cnt),a
        ret
sys_skip:                       ; mp_cnt : #80 + données à sauter, #FF SysEx
        db #ff,#81,#82,#81,0,0,0,0
mp_rt:  cp #f8
        jr nz,mp_rt2
        ld hl,(cnt_f8)          ; horloge
        inc hl
        ld (cnt_f8),hl
        ret
mp_rt2: cp #fe
        jr nz,mp_rt3
        ld hl,(cnt_fe)          ; détection active
        inc hl
        ld (cnt_fe),hl
        ret
mp_rt3: cp #fd
        ret nz
        ld hl,(mp_good)         ; erreur de trame : l'octet d'avant a pu
        ld (mp_rs),hl           ;   être lu à partir de son milieu (faux
        xor a                   ;   statut, qui ferait perdre toutes les
        ld (mp_cnt),a           ;   notes suivantes) : retour au dernier
        ret                     ;   statut qui a donné un message complet
mp_data:
        ld c,a
        ld a,(mp_rs)
        or a
        ret z                   ; pas de statut connu
        ld a,(mp_cnt)
        or a
        jr nz,mp_2nd
        ld a,c
        ld (mp_d1),a
        ld a,(mp_need)
        dec a
        jr z,mp_done
        ld a,1
        ld (mp_cnt),a
        ret
mp_2nd: jp m,mp_skip            ; (bit 7 : données d'un message système)
        ld a,c
        ld (mp_d2),a
mp_done:
        xor a
        ld (mp_cnt),a
        ld hl,(mp_rs)           ; statut sûr (et nombre de données)
        ld (mp_good),hl
        ld hl,(mp_handler)
        jp (hl)
mp_skip:                        ; A = mp_cnt (#81, #82 ou #FF)
        inc a
        ret z                   ; SysEx : jusqu'au statut suivant
        sub 2
        cp #80
        jr nz,mk_set
        xor a                   ; données sautées : message de canal suivant
mk_set: ld (mp_cnt),a
        ret

print_msg:                      ; une ligne par message (flèche sur la dernière)
        ld a,(msg_prev)
        or a
        jr z,pg_0
        ld l,a
        ld h,40
        call setcur
        ld a,' '
        call putc
pg_0:   ld a,(msg_line)
        or a
        ret z                   ; plus de place
        ld l,a
        ld h,1
        call setcur
        ld a,CYAN
        call stylo
        ld a,(pv_rs)
        call pr_hex
        ld a,' '
        call putc
        ld a,(pv_d1)
        call pr_hex
        ld a,' '
        call putc
        ld a,(pv_need)
        cp 2
        jr nz,pg_1
        ld a,(pv_d2)
        call pr_hex
        jr pg_2
pg_1:   ld b,2
        call pr_spaces
pg_2:   ld a,BLANC
        call stylo
        ld a,' '
        call putc
        ld a,(pv_rs)
        and #f0
        cp #90
        jr nz,pg_n1
        ld a,(pv_d2)
        or a
        jr z,pg_off
        ld hl,txt_non
        call prtxt
        ld a,(pv_d1)
        call pr_note
        ld hl,txt_vel
        call prtxt
        ld a,(pv_d2)
        call pr_a3
        jp pg_ch
pg_n1:  cp #80
        jr nz,pg_n2
pg_off: ld hl,txt_noff
        call prtxt
        ld a,(pv_d1)
        call pr_note
        jr pg_ch
pg_n2:  cp #b0
        jr nz,pg_n3
        ld hl,txt_cc
        call prtxt
        ld a,(pv_d1)
        call pr_a3
        ld hl,txt_eq
        call prtxt
        ld a,(pv_d2)
        call pr_a3
        jr pg_ch
pg_n3:  cp #c0
        jr nz,pg_n4
        ld hl,txt_prog
        call prtxt
        ld a,(pv_d1)
        ld l,a
        ld h,0
        inc hl
        call pr_dec3
        jr pg_ch
pg_n4:  cp #e0
        jr nz,pg_n5
        ld hl,txt_bend
        call prtxt
        ld a,(pv_d1)            ; valeur = d2 x 128 + d1 (8192 = centre)
        add a,a
        ld l,a
        ld a,(pv_d2)
        ld h,a
        srl h
        rr l
        call pr_dec5
        jr pg_ch
pg_n5:  cp #a0
        jr nz,pg_n6
        ld hl,txt_at
        call prtxt
        ld a,(pv_d1)
        call pr_note
        ld a,' '
        call putc
        ld a,(pv_d2)
        call pr_a3
        jr pg_ch
pg_n6:  ld hl,txt_pres          ; #D0
        call prtxt
        ld a,(pv_d1)
        call pr_a3
pg_ch:  ld a,32                 ; le canal, colonne 32
        call complete
        ld a,CYAN
        call stylo
        ld hl,txt_canal
        call prtxt
        ld a,(pv_rs)
        and #0f
        inc a
        cp 10
        ld c,' '
        jr c,pg_c1
        sub 10
        ld c,'1'
pg_c1:  ld b,a
        ld a,c
        call putc
        ld a,b
        add a,'0'
        call putc
        ld a,JAUNE
        call stylo
        ld a,F_GAUCHE
        call putc
        ld a,(msg_line)
        ld (msg_prev),a
        ld hl,msg_max
        cp (hl)
        jr z,pg_end
        inc a
        ld (msg_line),a
        ret
pg_end: ld a,(msg_wrap)
        or a
        jr z,pg_stop
        ld a,(msg_min)
pg_stop:
        ld (msg_line),a
        ret

pr_note:                        ; A = note MIDI -> "C#4" (60 = C 4)
        call note_txt
        inc hl
        ld (hl),0
        ld hl,tampon
        jp prtxt

; ============================================================================
; Utilitaires
; ============================================================================
div16_8:                        ; HL / C -> HL, reste dans A
        xor a
        ld b,16
dv_l:   add hl,hl
        rla
        cp c
        jr c,dv_n
        sub c
        inc l
dv_n:   djnz dv_l
        ret

ay_write:                       ; registre A de l'AY <- C (interruptions coupées)
        ld b,#f4
        out (c),a
        ld b,#f6
        ld a,#c0
        out (c),a
        xor a
        out (c),a
        ld b,#f4
        out (c),c
        ld b,#f6
        ld a,#80
        out (c),a
        xor a
        out (c),a
        ret

key_space:                      ; Z = ESPACE enfoncée (ligne 5, bit 7)
        ld bc,#f40e
        out (c),c
        ld bc,#f6c0
        out (c),c
        ld bc,#f600
        out (c),c
        ld bc,#f792             ; port A en entrée
        out (c),c
        ld bc,#f645             ; ligne 5 du clavier, lecture de l'AY
        out (c),c
        ld b,#f4
        in a,(c)
        ld bc,#f782             ; port A en sortie
        out (c),c
        ld bc,#f600
        out (c),c
        bit 7,a
        ret


        include 'sons.asm'
        include 'ecran.asm'

; ============================================================================
; Textes (mode 1 : 40 colonnes ; codes de couleur : src/ecran.asm)
; ============================================================================
txt_menu:
        db AT,14,13,CYAN,"MIDITEST v1.2"
        db AT,2,15,PAVE_C,HAUT,3," 1 ",JAUNE," SONDE",AT,16,15,BLANC,"niveaux et fronts"
        db AT,2,17,PAVE_C,HAUT,3," 2 ",JAUNE," CAPTURE",AT,16,17,BLANC,"octets, tracé du signal"
        db AT,2,19,PAVE_C,HAUT,3," 3 ",JAUNE," RECEPTION",AT,16,19,BLANC,"messages en direct"
        db AT,2,21,PAVE_C,HAUT,3," 4 ",JAUNE," JOUER",AT,16,21,BLANC,"24 sons chiptune"
        db AT,2,23,PAVE_J,HAUT,3," E ",CYAN," ENTREE"
        db 0
txt_cas:        db "CASSETTE, prise TAPE 4",0
txt_busy:       db "BUSY, imprimante 11   ",0
txt_cas_s:      db "CASSETTE",0
txt_busy_s:     db "BUSY",0

txt_t_sonde:    db PAVE_J,"1",JAUNE," SONDE",0
txt_t_capture:  db PAVE_J,"2",JAUNE," CAPTURE",0
txt_t_recv:     db PAVE_J,"3",JAUNE," RECEPTION",0
txt_t_play:     db PAVE_J,"4",JAUNE," JOUER",0

txt_sonde:
        db AT,3,6,JAUNE," CASSETTE ",AT,17,6,BLANC," prise TAPE, broche 4 "
        db AT,3,11,JAUNE," BUSY ",AT,12,11,BLANC," imprimante, broche 11 "
        db AT,3,7,"Niveau",AT,13,7,"Fronts",AT,28,7,"Total"
        db AT,3,12,"Niveau",AT,13,12,"Fronts",AT,28,12,"Total"
        db AT,1,16,"Au repos : niveau 1 et 0 front."
        db AT,1,18,"Quand tu joues, les fronts montent sur"
        db AT,1,19,"l'entrée branchée : 10 à 20 par note."
        db AT,1,21,"Des fronts sans jouer : l'horloge (F8)"
        db AT,1,22,"ou la détection active (FE) du clavier,"
        db AT,1,23,"ou une entrée en l'air."
        db 0

txt_capw:
        db AT,1,7,"Joue une note ou un accord."
        db AT,1,9,"L'enregistrement part au premier front,"
        db AT,1,10,"et dure 0,2 seconde."
        db AT,1,13,CYAN,"Entrée surveillée : ",JAUNE
        db 0
txt_anal:
        db AT,1,16,PAVE_J,HAUT,21," Analyse en cours... ",0

txt_res:
        db AT,22,6,CYAN,"CASSETTE",AT,36,6,"BUSY",BLANC
        db AT,1,7,"Niveau de repos"
        db AT,1,8,"Fronts"
        db AT,1,9,"Plus court 0 (us)"
        db AT,1,10,"Plus court 1 (us)"
        db AT,1,11,"Octets décodés"
        db AT,1,12,"Erreurs de trame"
        db AT,1,13,"Verdict"
        db AT,1,14,"Octets de",JAUNE
        db AT,2,25,PAVE_C,HAUT,3," T ",BLANC," tracé",AT,14,25,PAVE_C,HAUT,3," C "
        db BLANC," nouvelle capture"
        db 0
txt_none:       db "aucun octet décodé",0
txt_v_rien:     db "   RIEN",0
txt_v_ok:       db "     OK",0
txt_v_bruit:    db "  BRUIT",0
txt_v_def:      db "DEFORME",0
txt_dash:       db "    -",0
txt_big:        db " >64K",0

txt_trace:
        db AT,1,1,"TRACE    haut : CASSETTE    bas : BUSY    un bit MIDI = 4 points (32 us)"
        db AT,1,24,F_GAUCHE," ",F_DROITE," écran    ",F_HAUT," ",F_BAS," une bande    ESPACE résultats"
        db 0
txt_t:          db "t =",0
txt_ms:         db " ms",0

txt_recv:
        db AT,1,22,CYAN,"Affichage : 1 s de silence, ou RETURN"
        db 0
txt_compteurs:
        db AT,1,24,BLANC,"Octets",AT,14,24,"Erreurs",AT,28,24,"Sautes"
        db AT,1,25,"F8",AT,14,25,"FE",0
txt_rep_c:      db "TAPE repos ",0
txt_rep_b:      db "BUSY repos ",0

txt_play:
        db AT,1,16,CYAN,"Note",AT,19,16,"Molette",AT,27,16
        defs 6,C_H
        db JAUNE,B_PLEIN,CYAN
        defs 6,C_H
        db AT,34,3,F_HAUT," ",F_BAS," ",F_GAUCHE," ",F_DROITE
        db AT,27,4,BLANC,"changer de son"
        db 0

txt_non:        db "NOTE ON  ",0
txt_noff:       db "NOTE OFF ",0
txt_vel:        db "  VEL ",0
txt_cc:         db "CONTROLE ",0
txt_eq:         db " = ",0
txt_prog:       db "PROGRAMME ",0
txt_bend:       db "PITCH BEND ",0
txt_at:         db "AFTERTOUCH ",0
txt_pres:       db "PRESSION ",0
txt_canal:      db "CANAL ",0
note_names:     db "C C#D D#E F F#G G#A A#B "

        include 'periods.asm'

; ============================================================================
; Variables
; ============================================================================
inp_mask:       db MASK_BUSY    ; (la prise cassette marche mal)
partage:        db 0            ; 1 : menu, bandeau en mode 0
in_n:           db 0            ; interruptions depuis le retour de trame
trames:         db 0
do_pas:         db 0
en_mode2:       db 0
cur_adr:        dw ECRAN        ; où écrire le prochain caractère
pen:            dw 0            ; son encre (stylos)
kb_now:         ds 10,#ff
kb_prev:        ds 10,#ff
kb_vue:         db 0
kb_tenue:       db #ff
kb_rep:         db 0
ts_outer:       db 0
ts_level:       db 0
ts_e7:          dw 0
ts_e6:          dw 0
tot7:           dw 0
tot6:           dw 0
an_edges:       dw 0
an_min0:        dw 0
an_min1:        dw 0
an_ferr:        dw 0
an_nb:          db 0
an_prev:        db 0
an_first:       db 0
rc_col:         db 0
tr_off:         dw 0
tr_idx:         dw 0
tr_s:           db 0
tr_r:           db 0
dt_scr:         dw 0
dt_prev:        db 0
dt_mask:        db 0
rx_idlev:       db 0
rx_read:        db 0
rx_errs:        dw 0
rx_skips:       dw 0            ; octets commencés pendant un traitement
rx_count:       dw 0
rx_handler:     dw 0
kc_div:         db 0
skips_vu:       db 0            ; rx_skips quand le dernier octet est arrivé
kc_tour:        db 3            ; clavier lu 1 appel sur 4 (3) ou sur 16 (15)
mp_rs:          db 0
mp_need:        db 0
mp_cnt:         db 0
mp_d1:          db 0
mp_d2:          db 0
mp_handler:     dw 0
cnt_fe:         dw 0
cnt_f8:         dw 0
msg_line:       db 0
msg_min:        db 0
msg_max:        db 0
msg_wrap:       db 0
msg_prev:       db 0
cur_note:       db #ff
pl_note:        db 0
pl_vel:         db 0
pl_show:        db 0
quiet:          db 0            ; appels du récepteur sans octet (saturé)
ri_dirty:       db 0
log_w:          dw 0            ; RECEPTION : messages notés dans CAPBUF
log_r:          dw 0
pv_rs:          db 0            ; message à afficher (print_msg)
pv_d1:          db 0
pv_d2:          db 0
pv_need:        db 0
watch:          db 0            ; affichage surveillé (putc)
abort:          db 0
kp_prev:        db 0            ; touches déjà enfoncées (key_scan)
mp_good:        dw 0            ; dernier statut sûr (et son nombre de données)
inst:           db 0            ; son de JOUER (0 à 23)
inst_shown:     db 0            ; instrument marqué à l'écran
v_per:          dw 0            ; période en cours de calcul
la_mask:        db MASK_BUSY    ; line_active : masque (C) ...
la_pat:         db MASK_BUSY    ;   ... et niveau de repos (B)
tx_ptr:         dw 0            ; JOUER : texte écrit petit à petit
tx_adr:         dw 0
tx_pen:         dw 0
tx_reste:       db 0
tx_fixe:        db 0
if_etape:       db 0            ; changement de son : étape de l'affichage
tr_ok:          db 0
mt_vu:          db 0
pm_vu:          db 0            ; 1 : derrière le Pro Micro
pl_neuf:        db 0            ; compteurs à réafficher
inst_dem:       db 0            ; son demandé par les flèches (+ 1)
piano_sale:     db 0            ; une touche a bougé
tampon:         ds 8
lourd:          db 0            ; 1 : cet appel a déjà joué une note
occupe:         db 0            ; 0 : ni son qui bouge, ni affichage en attente
pb_adr:         dw periods      ; molette : demi-tons entiers...
pb_f:           db 0            ;   ... et 32es de demi-ton
pb_sale:        db 0            ;   elle a bougé
pb_col:         db 6            ;   sa place à l'écran (0 à 12)
pb_vue:         db 6            ;   ... et celle dessinée (#FF : effacée)
md_ms:          db 0            ; sons : temps écoulé
md_t:           db 0            ;   pas depuis le début de la note
md_n:           db 0            ;   (juste après md_t)
md_p:           db 0
niv_a:          db 0            ; volumes qui s'éteignent
niv_b:          db 0
niv_c:          db 0
v_vol:          db 0
ec_i:           db 0            ; écho : place dans ECHO_T
ec_age:         db 0
ec_vol:         ds 2            ;   volume et note des voies B et C
ec_note:        ds 2
me_reg:         db 0
bt_mix:         db 0            ; batterie : la percussion en cours
bt_bruit:       db 0
bt_per:         dw 0
bt_gliss:       db 0
bt_fin:         db 0
s_mix:          db 0            ; le son choisi (table sons)
s_forme:        db 0
s_per:          dw 0
s_haut:         dw 0
s_dep:          dw 0
s_pas:          dw 0
s_off:          db 0
s_par:          dw 0

        align 64
tenues:         ds 16           ; un bit par touche : enfoncée...
dessinees:      ds 16           ; ... et allumée à l'écran
bits:           db 1,2,4,8,16,32,64,128
end_of_program:

        assert end_of_program <= CAPBUF

        save 'MIDITEST.BIN',debut,end_of_program-debut,DSK,'build/miditest-fr.dsk'
