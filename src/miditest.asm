; ============================================================================
; MIDITEST - tests de réception MIDI sur Amstrad CPC 6128
;
; Module MIDI IN à optocoupleur 6N138 (broches VCC GND RX TX) :
;   RX -> prise TAPE, broche 4 (DATA IN)      = PPI port B, bit 7
;   RX -> prise imprimante, broche 11 (BUSY)  = PPI port B, bit 6
;   VCC = +5 V (bloc USB), GND commun avec le CPC
;
; Réception à 31 250 bauds entièrement logicielle : 1 bit = 32 µs = 32 NOP.
; Pendant la réception, les interruptions sont coupées et le clavier est lu
; directement (ESPACE = retour au menu).
;
; Tests : 1 SONDE (niveaux et fronts), 2 CAPTURE (205 ms échantillonnés
; toutes les 8 µs, décodage et trace), 3 RECEPTION (octets et messages en
; direct), 4 JOUER (une voix de l'AY).
;
; Lancement sur le CPC :  RUN"MIDITEST
; ============================================================================

        org #1000
        run start

KM_WAIT_CHAR    equ #BB06
TXT_OUTPUT      equ #BB5A
TXT_GET_CURSOR  equ #BB78
TXT_SET_CURSOR  equ #BB75
TXT_CUR_OFF     equ #BB84
SCR_SET_OFFSET  equ #BC05
SCR_SET_MODE    equ #BC0E
SCR_SET_INK     equ #BC32
SCR_SET_BORDER  equ #BC38

CAPBUF  equ #4000               ; tampon de capture : 100 blocs de 256
CAPBLK  equ 100
NSAMP   equ CAPBLK*256          ; 25 600 échantillons x 8 µs = 204,8 ms
CAPEND  equ CAPBUF+NSAMP        ; #A400 (sous HIMEM = #A67B)
MASK_CAS  equ #80               ; port B bit 7 : entrée cassette
MASK_BUSY equ #40               ; port B bit 6 : BUSY de l'imprimante
AT      equ 1                   ; dans les textes : AT,colonne,ligne
PAGE    equ 2560                ; échantillons par écran de trace (4 x 640)

; CHK : regarde la ligne MIDI (9 µs, A et F modifiés, B libre).  Pendant
; qu'on reçoit, le code en place un toutes les 28 µs au plus : un bit de
; start (32 µs) ne peut pas passer inaperçu.  S'il en voit un, l'octet est
; laissé passer en entier (skip_burst) au lieu d'être décodé à moitié : un
; demi-octet donnerait un faux statut qui fausserait toutes les notes
; suivantes (statut implicite).  La condition du CALL est adaptée à
; l'entrée et au niveau de repos par rx_setup (liste chk_table).
nchk = 0
        macro CHK
chk_site{nchk}:
        ld a,#f5
        in a,(0)                ; port B du PPI (#F500)
        add a,a                 ; bit 7 -> retenue, bit 6 -> signe
        call p,skip_burst       ; (BUSY, repos à 1 : actif = bit à 0)
nchk = nchk + 1
        mend

; résultats d'analyse d'une entrée (structure alignée sur 256 octets)
ST_IDLE  equ 0                  ; niveau de repos (0 / 1)
ST_EDGES equ 1                  ; nombre de fronts (2 octets)
ST_MIN0  equ 3                  ; impulsion active la plus courte (échantillons)
ST_MIN1  equ 5                  ; impulsion de repos la plus courte
ST_NB    equ 7                  ; octets décodés
ST_FERR  equ 8                  ; erreurs de trame (2 octets)
ST_BYTES equ 16                 ; octets décodés (240 au plus)
ST_MAXB  equ 240

; ============================================================================
start:
        ld bc,#fa7e             ; moteur du lecteur de disquette arrêté
        xor a                   ; (le firmware ne le fera pas : interruptions
        out (c),a               ;  coupées pendant les tests)
        ld a,MASK_BUSY          ; BUSY : la prise cassette marche mal
        ld (inp_mask),a
        xor a
        ld bc,0
        call SCR_SET_INK        ; encre 0 : noir
        ld a,1
        ld bc,20*256+20
        call SCR_SET_INK        ; encre 1 : cyan vif
        ld bc,0
        call SCR_SET_BORDER

menu:
        call cls
        ld hl,txt_menu
        call prtxt
        call show_input
menu_key:
        call KM_WAIT_CHAR
        cp '1'
        jp z,t_sonde
        cp '2'
        jp z,t_capture
        cp '3'
        jp z,t_recv
        cp '4'
        jp z,t_play
        and #DF                 ; en majuscule
        cp 'E'
        jr nz,menu_key
        ld a,(inp_mask)
        xor MASK_CAS+MASK_BUSY
        ld (inp_mask),a
        call show_input
        jr menu_key

show_input:
        ld hl,#2511             ; colonne 37, ligne 17
        call setcur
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
        jp prtxt

cls:    ld a,2
        call SCR_SET_MODE
        ld hl,0
        call SCR_SET_OFFSET
        jp TXT_CUR_OFF

test_exit:                      ; retour au menu (ESPACE)
        ei
        call wait_release
        jp menu

; ============================================================================
; Test 1 : SONDE - les deux entrées, fronts comptés par fenêtres de 105 ms
; ============================================================================
t_sonde:
        call cls
        ld hl,txt_sonde
        call prtxt
        ld hl,0
        ld (tot7),hl
        ld (tot6),hl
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
        ei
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
        ld hl,#1307             ; cassette : ligne 7
        call setcur
        ld a,(ts_level)
        rlca
        call ts_bit
        ld hl,(ts_e7)
        ld de,(tot7)
        call ts_vals
        ld hl,#1309             ; busy : ligne 9
        call setcur
        ld a,(ts_level)
        rlca
        rlca
        call ts_bit
        ld hl,(ts_e6)
        ld de,(tot6)
ts_vals:                        ; HL = fronts, DE = total (curseur après le niveau)
        push hl
        push de
        ld b,8
        call pr_spaces
        call pr_dec5
        ld b,8
        call pr_spaces
        pop hl
        call pr_dec5
        ld b,5
        call pr_spaces
        pop hl
        jp bar

ts_bit: and 1
        add a,'0'
        jp putc

bar:                            ; HL = fronts : une barre de 28 caractères au plus
        srl h
        rr l
        srl h
        rr l
        ld a,h
        or a
        jr nz,bar_max
        ld a,l
        cp 29
        jr c,bar_ok
bar_max:
        ld a,28
bar_ok: ld c,a
        ld b,28
bar_l:  ld a,c
        or a
        ld a,'#'
        jr nz,bar_c
        ld a,' '
bar_c:  call putc
        ld a,c
        or a
        jr z,bar_n
        dec c
bar_n:  djnz bar_l
        ret

; ============================================================================
; Test 2 : CAPTURE - 205 ms échantillonnés toutes les 8 µs, puis analyse
; ============================================================================
t_capture:
        call cls
        ld hl,txt_capw
        call prtxt
        call pr_inp_short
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
        ei
        ld hl,txt_anal
        call prtxt
        call analyse_all
tc_show:
        call show_results
tc_key: call KM_WAIT_CHAR
        cp ' '
        jp z,menu
        and #DF
        cp 'T'
        jr z,tc_trace
        cp 'C'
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
        call cls
        ld hl,txt_res
        call prtxt
        ld ix,st_cas
        ld a,30
        call res_col
        ld ix,st_busy
        ld a,50
        call res_col
        ld ix,st_cas
        ld a,(inp_mask)
        cp MASK_CAS
        jr z,sr_1
        ld ix,st_busy
sr_1:   ld hl,#0D0C             ; colonne 13, ligne 12
        call setcur
        call pr_inp_short
        ld hl,#010D
        call setcur
        ld b,(ix+ST_NB)
        ld a,b
        or a
        jr z,rb_none
        push ix
        pop hl
        ld l,ST_BYTES
        ld c,0
rb_l:   ld a,(hl)
        call pr_hex
        ld a,' '
        call putc
        inc hl
        inc c
        ld a,c
        cp 24
        jr nz,rb_n
        push hl
        ld hl,#010E
        call setcur
        pop hl
        ld a,c
rb_n:   cp 48
        jr z,rb_msgs
        djnz rb_l
rb_msgs:
        call mp_reset
        ld hl,print_live
        ld (mp_handler),hl
        ld a,16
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
        ret
rb_none:
        ld hl,txt_none
        jp prtxt

res_col:                        ; A = colonne, IX = résultats
        ld (rc_col),a
        ld l,4
        call rc_at
        ld l,(ix+ST_IDLE)
        ld h,0
        call pr_dec5
        ld l,5
        call rc_at
        ld l,(ix+ST_EDGES)
        ld h,(ix+ST_EDGES+1)
        call pr_dec5
        ld l,6
        call rc_at
        ld l,(ix+ST_MIN0)
        ld h,(ix+ST_MIN0+1)
        call pr_us
        ld l,7
        call rc_at
        ld l,(ix+ST_MIN1)
        ld h,(ix+ST_MIN1+1)
        call pr_us
        ld l,8
        call rc_at
        ld l,(ix+ST_NB)
        ld h,0
        call pr_dec5
        ld l,9
        call rc_at
        ld l,(ix+ST_FERR)
        ld h,(ix+ST_FERR+1)
        call pr_dec5
        ld l,10
        call rc_at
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

; --- trace du signal : 4 bandes de 640 échantillons (5,1 ms chacune) ---------
trace:
        ld hl,0
        ld (tr_off),hl
tr_draw:
        call cls
        ld hl,txt_trace
        call prtxt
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
tr_key: call KM_WAIT_CHAR
        cp ' '
        ret z
        ld de,PAGE
        cp #F3                  ; flèche droite : écran suivant
        jr z,tr_fwd
        ld de,640
        cp #F1                  ; flèche bas : une bande plus loin
        jr z,tr_fwd
        cp #F0                  ; flèche haut : une bande avant
        jr z,tr_back
        ld de,PAGE
        cp #F2                  ; flèche gauche : écran précédent
        jr z,tr_back
        jr tr_key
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
        jp tr_draw
tr_back:
        ld hl,(tr_off)
        or a
        sbc hl,de
        jr nc,tr_set
        ld hl,0
        jr tr_set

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
        call cls
        ld hl,txt_recv
        call prtxt
        ld hl,#4601             ; colonne 70, ligne 1 : nom de l'entrée
        call setcur
        call pr_inp_short
        call rx_setup
        call mp_reset
        call q_reset
        ld hl,log_msg
        ld (mp_handler),hl
        ld hl,CAPBUF
        ld (log_w),hl
        ld (log_r),hl
        xor a
        ld (quiet),a
        ld (ri_dirty),a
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
        ld hl,recv_idle
        ld (rx_handler),hl
        call rx_run
        jp test_exit

; Pendant qu'on joue, le récepteur ne doit jamais être sourd : un appel ne
; fait que décoder les octets reçus (quelques dizaines de µs).  L'affichage
; attend 1 s sans message (horloge F8 et time code F1 ne comptent pas) ; il
; passe par une file dessinée par morceaux, entre deux octets d'horloge.
recv_idle:                      ; décoder tout de suite, afficher après 1 s
        CHK
        ld a,(rx_read)
        cp e
        jr z,ri_quiet
ri_l:   ld l,a
        ld h,RING/256
        ld c,(hl)
        CHK
        ld a,c
        push de
        call mp_byte
        pop de
        CHK
        ld hl,(rx_count)
        inc hl
        ld (rx_count),hl
        CHK
        ld a,(rx_read)
        inc a
        ld (rx_read),a
        cp e
        jr nz,ri_l
        jr ri_proc
ri_quiet:                       ; sans octet : le travail complet une fois
        ld hl,slow_div          ;   sur 4 (toutes les 29 ms), sinon retour
        dec (hl)                ;   immédiat
        jr z,ri_full
        CHK
        xor a
        ret
ri_full:
        ld (hl),4
ri_proc:
        call batch_end          ; A = appels complets sans message
        cp 35                   ; 35 x 29 ms : 1 s sans note
        jr c,ri_keys
        push de
        call ri_build            ; NZ : préparé dans cet appel (sourd 2 à 4 ms) :
        call z,flush_step       ;   on écoute d'abord, le dessin attendra
        pop de
        CHK
ri_keys:
        jp key_check

batch_end:                      ; fin d'un appel : silence, réalignement
        CHK                     ; A = appels sans message de canal (saturé)
        ld hl,mp_got
        ld a,(hl)
        ld (hl),0
        or a
        ld hl,quiet
        jr z,be_tick
        ld (hl),0               ; une note... : rien d'autre
        CHK
        xor a
        ret
be_tick:                        ; ni note ni contrôle dans cet appel (les
        ld a,(hl)               ;   messages système ne coupent jamais un
        inc a                   ;   message de canal, l'horloge ne réveille
        jr nz,be_st             ;   pas) : le prochain octet de données
        dec a                   ;   commence un message
be_st:  ld (hl),a
        dec a
        jr nz,be_r
        ld (mp_cnt),a
        ld (mp_skip),a
be_r:   CHK
        ld a,(quiet)
        ret

log_msg:                        ; un message complet : noté (4 octets)
        ld hl,(log_w)
        ld a,(mp_rs)
        ld (hl),a
        inc hl
        CHK
        ld a,(mp_d1)
        ld (hl),a
        inc hl
        ld a,(mp_d2)
        ld (hl),a
        inc hl
        CHK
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
        CHK
        ret

ri_build:                       ; un message de plus dans la file d'affichage
        CHK
        ld hl,(qw)              ; (les 16 derniers au plus), puis les compteurs
        ld de,qbuf+700
        or a
        sbc hl,de
        jr nc,ib_none           ; file bien remplie : on dessine d'abord
        ld hl,(log_w)
        ld de,(log_r)
        or a
        sbc hl,de
        jr z,ib_cnt
        ld bc,16*4
        or a
        sbc hl,bc
        jr c,ib_one
        ld hl,(log_w)
        or a
        sbc hl,bc
        ld (log_r),hl
ib_one: ld hl,(log_r)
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
        call watch_on
        call print_msg
        jr ib_done
ib_cnt: ld a,(ri_dirty)
        or a
        ret z
        xor a
        ld (ri_dirty),a
        call watch_on
        call rx_counters
ib_done:
        call watch_off
        or 1
        ret
ib_none:
        xor a
        ret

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

t_play:
        call cls
        ld hl,txt_play
        call prtxt
        ld hl,#4601             ; colonne 70, ligne 1 : nom de l'entrée
        call setcur
        call pr_inp_short
        call rx_setup
        call mp_reset
        call q_reset
        ld hl,play_msg
        ld (mp_handler),hl
        xor a
        ld (pl_show),a
        ld (quiet),a
        ld (pk_prev),a
        call rx_counters
        ld hl,play_idle
        ld (rx_handler),hl
        di
        ld a,10
        ld c,0
        call ay_write
        ld a,(inst)
        call inst_select        ; réglages fixes, repère à l'écran
        call rx_run
        di
        call ay_quiet
        jp test_exit

ay_quiet:                       ; plus aucun son
        ld a,8
        ld c,0
        call ay_write
        ld a,9
        ld c,0
        call ay_write
        ld a,7
        ld c,#3f
        jp ay_write

play_idle:                      ; jouer tout de suite, afficher après 1 s
        CHK
        ld a,(rx_read)
        cp e
        jr z,pi_quiet
pi_l:   ld l,a
        ld h,RING/256
        ld c,(hl)
        CHK
        ld a,c
        push de
        call mp_byte
        pop de
        CHK
        ld hl,(rx_count)
        inc hl
        ld (rx_count),hl
        CHK
        ld a,(rx_read)
        inc a
        ld (rx_read),a
        cp e
        jr nz,pi_l
        jr pi_proc
pi_quiet:                       ; sans octet : le travail complet une fois
        ld hl,slow_div          ;   sur 4 (toutes les 29 ms), sinon retour
        dec (hl)                ;   immédiat
        jr z,pi_full
        CHK
        xor a
        ret
pi_full:
        ld (hl),4
pi_proc:
        call batch_end          ; A = appels complets sans message
        cp 35                   ; 35 x 29 ms : 1 s sans note
        jr c,pi_keys
        push de
        call pl_build            ; NZ : préparé dans cet appel (sourd 2 à 4 ms) :
        call z,flush_step       ;   on écoute d'abord, le dessin attendra
        pop de
        CHK
pi_keys:
        jp play_keys

pl_build:                       ; dernière note et compteurs dans la file
        CHK                     ; (Z : rien à préparer)
        ld a,(pl_show)
        or a
        ret z
        xor a
        ld (pl_show),a
        call watch_on
        call pl_display
        call rx_counters
        call watch_off
        or 1
        ret

play_keys:                      ; A <> 0 : ESPACE ; flèches haut / bas :
        CHK                     ;   instrument (clavier lu 1 appel sur 8)
        ld hl,kc_div
        dec (hl)
        ld a,(hl)
        and 1
        jr z,pk_read
        xor a
        ret
pk_read:
        CHK
        call key_space
        ld a,1
        ret z
        xor a                   ; ligne 0 : bit 0 = haut, bit 2 = bas
        call key_row
        cpl
        and 5
        ld b,a
        ld hl,pk_prev
        xor (hl)
        and b                   ; touches qui viennent d'être enfoncées
        ld (hl),b
        jr z,pk_none
        ld b,a
        ld a,(inst)
        bit 0,b
        jr z,pk_dn
        dec a
pk_dn:  bit 2,b
        jr z,pk_set
        inc a
pk_set: and 7
        call inst_select
pk_none:
        CHK
        xor a
        ret

play_msg:                       ; un message complet (mp_rs, mp_d1, mp_d2)
        ld a,(mp_rs)
        and #f0
        cp #90
        jr z,pm_on
        cp #80
        jr z,pm_off
        cp #c0
        ret nz
        CHK
        ld a,(mp_d1)            ; changement de programme : instrument 1 à 8
        and 7
        jp inst_select
pm_on:  ld a,(mp_d2)
        or a
        jr z,pm_off             ; Note On vélocité 0 = Note Off
        ld (pl_vel),a
        CHK
        ld a,(mp_d1)
        call ns_remove          ; (déjà tenue : remise en haut de la pile)
        CHK
        ld a,(mp_d1)
        call ns_push
        CHK
        ld a,(pl_vel)
        ld c,a
        ld a,(mp_d1)
        jp voice_on
pm_off: CHK
        ld a,(mp_d1)
        call ns_remove
        CHK
        ld a,(mp_d1)
        ld hl,cur_note
        cp (hl)
        ret nz                  ; pas la note qui sonne
        ld a,(ns_n)
        or a
        jp z,voice_off          ; plus rien de tenu
        ld a,(inst)
        cp 6
        ret nc                  ; PINCE, BRUIT : la note s'éteint seule
        CHK
        ld a,(ns_n)             ; legato, trille : la note tenue la plus
        dec a                   ;   récente reprend
        add a,a
        ld e,a
        ld d,0
        ld hl,ns
        add hl,de
        CHK
        ld a,(hl)
        inc hl
        ld c,(hl)
        jp voice_on

; --- notes tenues : pile de 8 paires (note, vélocité) ------------------------
ns_remove:                      ; A = note : retirée de la pile
        ld e,a
        ld a,(ns_n)
        or a
        ret z
        ld b,a
        ld hl,ns
nr_l:   CHK
        ld a,(hl)
        cp e
        jr z,nr_hit
        inc hl
        inc hl
        djnz nr_l
        ret
nr_hit: ld a,(ns_n)
        dec a
        ld (ns_n),a
        dec b                   ; paires au-dessus de celle-ci
        ret z
        ld d,h
        ld e,l
        inc hl
        inc hl
        jp ns_move              ; B paires vers le bas

ns_push:                        ; A = note, (pl_vel) = vélocité
        ld e,a
        ld a,(ns_n)
        cp 8
        jr c,np_ok
        push de                 ; pleine : la plus ancienne s'en va
        ld hl,ns+2
        ld de,ns
        ld b,7
        call ns_move
        pop de
        ld a,7
np_ok:  ld l,a
        inc a
        ld (ns_n),a
        CHK
        ld h,0
        add hl,hl
        ld bc,ns
        add hl,bc
        ld (hl),e
        inc hl
        ld a,(pl_vel)
        ld (hl),a
        ret

ns_move:                        ; B paires de (HL) vers (DE), avec CHK
        CHK
        ld a,(hl)
        ld (de),a
        inc hl
        inc de
        ld a,(hl)
        ld (de),a
        inc hl
        inc de
        djnz ns_move
        ret

; --- instruments ------------------------------------------------------------
; Rien que le matériel de l'AY (générateur d'enveloppe, bruit, 2e voix) :
; aucune mise à jour périodique, donc rien qui rende le récepteur sourd.
voice_on:                       ; A = note, C = vélocité
        ld b,a
        CHK
        ld a,b
        ld (cur_note),a
        ld (pl_note),a
        ld b,a
        ld a,c
        ld (pl_vel),a
        ld a,1
        ld (pl_show),a
        CHK
        ld l,b
        ld h,0
        add hl,hl
        ld de,periods
        add hl,de
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld (v_per),hl           ; période de la note
        CHK
        ld a,(inst)
        add a,a
        ld e,a
        ld d,0
        ld hl,inst_on
        add hl,de
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        CHK
        jp (hl)

voice_off:                      ; plus de note tenue
        CHK
        ld a,#ff
        ld (cur_note),a
        ld a,(inst)
        cp 6
        ret nc                  ; PINCE, BRUIT : on laisse sonner
        ld a,8
        ld c,0
        call ay_write
        ld a,9
        ld c,0
        jp ay_write

inst_on:
        dw io_carre,io_octave,io_chorus,io_buzzer
        dw io_tri,io_sync,io_pince,io_bruit

io_carre:
        xor a
        call ay_per             ; voie A
        jp vol_a
io_octave:
        xor a
        call ay_per
        CHK
        ld hl,(v_per)
        srl h
        rr l
        ld (v_per),hl           ; voie B : une octave au-dessus
        ld a,2
        call ay_per
        call vol_a
        jp vol_b
io_chorus:
        xor a
        call ay_per
        ld hl,(v_per)
        ld d,h
        ld e,l
        ld b,6
ic_s:   CHK
        srl d
        rr e
        djnz ic_s
        ld a,d
        or e
        jr nz,ic_d
        inc e                   ; écart d'au moins 1
ic_d:   CHK
        add hl,de
        ld (v_per),hl           ; voie B : un peu plus grave (battements)
        ld a,2
        call ay_per
        call vol_a
        jp vol_b
io_buzzer:                      ; dents de scie : période d'enveloppe = P / 16
        ld b,4
        jr io_env
io_tri:                         ; triangle : cycle double, P / 32
        ld b,5
io_env: call ep_shift
        ld a,11
        call ay_per
        ld a,8
        ld c,#10                ; voie A suit l'enveloppe
        jp ay_write
io_sync:                        ; carré + enveloppe à la même hauteur
        xor a
        call ay_per
        ld b,4
        jr io_env
io_pince:                       ; carré, enveloppe qui s'éteint (relancée)
        xor a
        call ay_per
io_decay:
        ld a,13
        ld c,0                  ; forme \___
        call ay_write
        ld a,8
        ld c,#10
        jp ay_write
io_bruit:                       ; bruit : plus aigu quand la note monte
        ld a,(pl_note)
        srl a
        srl a                   ; 0 à 31
        cpl
        and 31
        jr nz,ib_np
        inc a
ib_np:  ld c,a
        ld a,6
        call ay_write
        jr io_decay

ep_shift:                       ; v_per >> B (au moins 1)
        ld hl,(v_per)
es_l:   CHK
        srl h
        rr l
        djnz es_l
        ld a,h
        or l
        jr nz,es_ok
        inc l
es_ok:  ld (v_per),hl
        ret

ay_per:                         ; registres A et A+1 <- v_per
        ld hl,(v_per)
        ld c,l
        push af
        call ay_write
        pop af
        inc a
        ld hl,(v_per)
        ld c,h
        jp ay_write

vol_a:  CHK
        call vel_vol
        ld c,a
        ld a,8
        jp ay_write
vol_b:  CHK
        call vel_vol            ; voie B : 2 crans plus doux
        cp 3
        jr c,vb_1
        sub 2
vb_1:   ld c,a
        ld a,9
        jp ay_write
vel_vol:                        ; volume = vélocité / 8 (au moins 1)
        ld a,(pl_vel)
        rrca
        rrca
        rrca
        and #0f
        ret nz
        inc a
        ret

; réglages fixes : mélangeur, forme d'enveloppe (#FF : aucune), période
inst_setup:
        db #3e,#ff : dw 0       ; 1 CARRE
        db #3c,#ff : dw 0       ; 2 OCTAVE
        db #3c,#ff : dw 0       ; 3 CHORUS
        db #3f,#08 : dw 0       ; 4 BUZZER   (tons coupés : l'enveloppe seule)
        db #3f,#0a : dw 0       ; 5 TRIANGLE
        db #3e,#0c : dw 0       ; 6 SYNC
        db #3e,#ff : dw 3000    ; 7 PINCE    (0,8 s)
        db #37,#ff : dw 700     ; 8 BRUIT    (bruit sur A, 0,2 s)

inst_select:                    ; A = instrument 0 à 7 (interruptions coupées)
        ld (inst),a
        CHK
        ld a,#ff
        ld (cur_note),a
        xor a
        ld (ns_n),a
        ld a,8
        ld c,0
        call ay_write
        ld a,9
        ld c,0
        call ay_write
        ld a,(inst)
        add a,a
        add a,a
        ld e,a
        ld d,0
        ld hl,inst_setup
        add hl,de
        CHK
        ld a,7
        ld c,(hl)
        inc hl
        push hl
        call ay_write           ; mélangeur
        pop hl
        ld e,(hl)               ; forme
        inc hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a                  ; période d'enveloppe
        push de
        CHK
        ld a,h
        or l
        jr z,is_np
        ld (v_per),hl
        ld a,11
        call ay_per
is_np:  pop de
        ld a,e
        inc a
        jr z,is_ns
        ld c,e
        ld a,13
        call ay_write           ; forme (l'enveloppe démarre)
is_ns:  call watch_on           ; repère > devant l'instrument
        ld b,8
        ld l,10
is_l:   push bc
        push hl
        ld h,3
        call setcur
        pop hl
        pop bc
        ld a,8
        sub b
        push hl
        ld hl,inst
        cp (hl)
        pop hl
        ld a,'>'
        jr z,is_m
        ld a,' '
is_m:   call putc
        inc l
        djnz is_l
        jp watch_off

pl_display:
        ld hl,#1105             ; colonne 17, ligne 5
        call setcur
        ld a,(pl_note)
        call pr_note
        ld hl,txt_vel
        call prtxt
        ld a,(pl_vel)
        jp pr_a3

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
        ei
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
        xor 8
        ld (rx_jpi),a
        ld (rx_jpw),a
        ld a,c
        ld (rx_rla),a
        ld a,d
        ld (rx_cpl),a
        ld a,(rx_jp1)           ; CHK : CALL de même condition que JP « actif »
        add a,2
        ld c,a
        ld hl,chk_table
rs_k:   ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,d
        or e
        jr z,rs_kd
        ld a,c
        ld (de),a
        jr rs_k
rs_kd:
        ld hl,0
        ld (rx_errs),hl
        ld (rx_count),hl
        ld (cnt_skip),hl
        ld hl,#1B03             ; colonne 27, ligne 3
        call setcur
        ld a,(rx_idlev)
        add a,'0'
        jp putc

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
        pop de
        ld b,#f5
        ld l,0
        or a
        jp z,rx_idle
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
        ld hl,(rx_errs)
        inc hl
        ld (rx_errs),hl
        ld l,0
rx_we:  in a,(c)                ; attendre le retour au repos
        add a,a
rx_jpw: jp c,rx_we_ok
        dec l
        jr nz,rx_we
        push de
        call rx_call
        pop de
        ld b,#f5
        ld l,0
        or a
        jr z,rx_we
        ei
        ret
rx_stop:
        ld a,h                  ; 1
rx_cpl: nop                     ; 1   (CPL si le repos est à 0)
        ld (de),a               ; 2
        inc e                   ; 1
        cp #f8                  ; 2   temps réel (horloge F8, FE...) :
        jr nc,rx_rt             ; 2   rangé, mais ne réveille personne
rx_we_ok:
        ld l,16                 ; 2   silence : 16 x 28 µs
rx_rt:  jp rx_idle              ; 3   le front suivant arrive 1 bit au
                                ;     moins après le retour au repos

key_check:                      ; A <> 0 : ESPACE enfoncée (lue 1 fois sur 8)
        CHK
        ld hl,kc_div
        dec (hl)
        ld a,(hl)
        and 1
        jr z,kc_read
        xor a
        ret
kc_read:
        CHK
        call key_space
        ld a,0
        jr nz,kc_no
        inc a
        ret
kc_no:  CHK
        xor a
        ret

rx_counters:
        ld hl,#0817
        call setcur
        ld hl,(rx_count)
        call pr_dec5
        ld hl,#1717
        call setcur
        ld hl,(rx_errs)
        call pr_dec5
        ld hl,#2117
        call setcur
        ld hl,(cnt_fe)
        call pr_dec5
        ld hl,#2B17
        call setcur
        ld hl,(cnt_f8)
        call pr_dec5
        ld hl,#3917
        call setcur
        ld hl,(cnt_skip)
        jp pr_dec5

; ============================================================================
; Messages MIDI : statut implicite, temps réel compté, SysEx ignoré
; ============================================================================
mp_reset:
        xor a
        ld (mp_rs),a
        ld (mp_cnt),a
        ld hl,0
        ld (cnt_fe),hl
        ld (cnt_f8),hl
        ret

mp_byte:                        ; A = octet reçu
        cp #f8
        jr nc,mp_rt
        cp #80
        jp c,mp_data
        cp #f0
        jr nc,mp_sys
        ld c,a                  ; statut de canal (80-EF)
        CHK
        ld a,c
        ld (mp_rs),a
        ld (mp_got),a           ; (non nul) un vrai message arrive
        xor a
        ld (mp_skip),a
        ld (mp_cnt),a
        CHK
        ld a,c
        and #f0
        cp #c0
        jr z,mp_one
        cp #d0
        jr z,mp_one
        ld a,2
        ld (mp_need),a
        ret
mp_one: ld a,1
        ld (mp_need),a
        ret
mp_sys:                         ; F0-F7 : le statut implicite est gardé (un
        ld c,a                  ;   clavier le renvoie de toute façon) et
        CHK                     ;   leurs octets de données sont sautés
        ld a,c                  ;   (time code F1 xx, SysEx F0...F7)
        sub #f0
        ld e,a
        ld d,0
        ld hl,sys_len
        add hl,de
        ld a,(hl)
        ld (mp_skip),a
        ret
sys_len:
        db #ff,1,2,1,0,0,0,0    ; F0 : jusqu'à F7 ; F1 F3 : 1 ; F2 : 2
mp_rt:  cp #f8
        jr nz,mp_rt2
        CHK
        ld hl,(cnt_f8)          ; horloge
        inc hl
        ld (cnt_f8),hl
        ret
mp_rt2: cp #fe
        ret nz
        CHK
        ld hl,(cnt_fe)          ; détection active
        inc hl
        ld (cnt_fe),hl
        ret
mp_data:
        ld c,a
        CHK
        ld a,(mp_skip)
        or a
        jr nz,md_skip
        ld a,(mp_rs)
        or a
        ret z                   ; pas de statut connu
        ld (mp_got),a
        CHK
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
md_skip:
        inc a
        ret z                   ; dans un SysEx : jusqu'à F7
        sub 2
        ld (mp_skip),a          ; octet de time code... sauté
        ret
mp_2nd: ld a,c
        ld (mp_d2),a
mp_done:
        xor a
        ld (mp_cnt),a
        CHK
        ld hl,(mp_handler)
        jp (hl)

print_msg:                      ; une ligne par message (marque < sur la dernière)
        ld a,(msg_prev)
        or a
        jr z,pg_0
        ld l,a
        ld h,62
        call setcur
        ld a,' '
        call putc
pg_0:   ld a,(msg_line)
        or a
        ret z                   ; plus de place
        ld l,a
        ld h,1
        call setcur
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
pg_1:   ld a,' '
        call putc
        call putc
pg_2:   ld b,4
        call pr_spaces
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
        ld b,9
        call pr_spaces
        jp pg_ch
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
        jp pg_ch
pg_n3:  cp #c0
        jr nz,pg_n4
        ld hl,txt_prog
        call prtxt
        ld a,(pv_d1)
        ld l,a
        ld h,0
        inc hl
        call pr_dec3
        jp pg_ch
pg_n4:  cp #e0
        jr nz,pg_n5
        ld hl,txt_bend
        call prtxt
        ld a,(pv_d2)            ; valeur = d2 x 128 + d1 (8192 = centre)
        ld h,0
        ld l,a
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,(pv_d1)
        or l
        ld l,a
        call pr_dec5
        jp pg_ch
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
        jp pg_ch
pg_n6:  ld hl,txt_pres          ; #D0
        call prtxt
        ld a,(pv_d1)
        call pr_a3
pg_ch:  ld hl,txt_canal
        call prtxt
        ld a,(pv_rs)
        and #0f
        inc a
        call pr_a3
        call get_col            ; H = colonne : compléter jusqu'à la 60
        ld a,61
        sub h
        jr c,pg_np
        jr z,pg_np
        ld b,a
        call pr_spaces
pg_np:  ld a,(msg_line)
        ld l,a
        ld h,62
        call setcur
        ld a,'<'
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
        ld (msg_line),a
        ret
pg_stop:
        xor a
        ld (msg_line),a
        ret

pr_note:                        ; A = note MIDI -> "C#4 " (60 = C 4)
        ld c,0
pn_l:   cp 12
        jr c,pn_d
        sub 12
        inc c
        jr pn_l
pn_d:   add a,a
        ld e,a
        ld d,0
        ld hl,note_names
        add hl,de
        ld a,(hl)
        call putc
        inc hl
        ld a,(hl)
        call putc
        ld a,c
        or a
        jr z,pn_m1
        dec a
        add a,'0'
        jp putc
pn_m1:  ld a,'-'                ; octave -1
        call putc
        ld a,'1'
        jp putc

; ============================================================================
; Utilitaires
; ============================================================================
; Affichage depuis le récepteur (watch <> 0) : putc et setcur ne dessinent
; pas, ils remplissent une file.  flush_step la dessine tant que la ligne
; MIDI reste au repos ; si un octet arrive, il est laissé passer en entier
; (jamais un demi-octet décodé) et la suite attend l'appel suivant.
putc:   push af
        ld a,(watch)
        or a
        jr nz,pc_q
        pop af
        jp TXT_OUTPUT
pc_q:   pop af
        push hl
        ld hl,(qw)
        push af
        ld a,h
        cp QEND/256
        jr nc,pq_drop           ; file pleine : caractère perdu
        pop af
        ld (hl),a
        inc hl
        ld (qw),hl
        ld hl,qcol
        inc (hl)
        pop hl
        ret
pq_drop:
        pop af
        pop hl
        ret

setcur: push af                 ; H = colonne, L = ligne
        ld a,(watch)
        or a
        jr nz,sc_q
        pop af
        jp TXT_SET_CURSOR
sc_q:   pop af
        push de
        ex de,hl
        ld hl,(qw)
        ld a,h
        cp QEND/256
        jr nc,sq_drop
        ld (hl),AT
        inc hl
        ld (hl),d
        inc hl
        ld (hl),e
        inc hl
        ld (qw),hl
        ld a,d
        ld (qcol),a
sq_drop:
        pop de
        ret

get_col:                        ; H = colonne du curseur (écran ou file)
        ld a,(watch)
        or a
        jp z,TXT_GET_CURSOR
        ld a,(qcol)
        ld h,a
        ret

watch_on:
        ld a,1
        ld (watch),a
        ret
watch_off:                      ; fin d'une préparation d'affichage (sourde) :
        xor a                   ;   0,4 ms de repos, donc tout octet commencé
        ld (watch),a            ;   pendant ce temps est passé en entier
        jp skip_byte

q_reset:
        ld hl,qbuf
        ld (qr),hl
        ld (qw),hl
        ret

flush_step:                     ; dessine la file tant que la ligne est au repos
        ld hl,(qr)
        ld de,(qw)
        or a
        sbc hl,de
        jp z,q_reset            ; rien à dessiner : file remise au début
        xor a
        ld (fs_out),a
        ld b,8                  ; 8 éléments au plus par appel (5 ms) : un
fs_l:   ld hl,(qr)              ;   octet arrivé pendant un caractère (0,65 ms)
                                ;   passerait sinon inaperçu
        ld de,(qw)
        or a
        sbc hl,de
        jr z,fs_end
        call line_active
        jr nz,fs_busy
        ld a,1
        ld (fs_out),a
        add hl,de
        ld a,(hl)
        inc hl
        cp AT
        jr z,fs_at
        ld (qr),hl
        call TXT_OUTPUT
        djnz fs_l
        jr skip_byte            ; la suite au prochain appel
fs_at:  ld d,(hl)
        inc hl
        ld e,(hl)
        inc hl
        ld (qr),hl
        ex de,hl
        call TXT_SET_CURSOR
        djnz fs_l
        jr skip_byte
fs_end: call q_reset
        ld a,(fs_out)
        or a
        ret z
        jr skip_byte            ; le firmware rend sourd : repartir d'un
                                ;   instant sûr (0,4 ms de repos)
skip_burst:                     ; (CHK) un octet commence : il passe en entier
        push bc
        push de
        push hl
        call fs_busy
        pop hl
        pop de
        pop bc
        ret
fs_busy:                        ; un octet arrive pendant l'affichage
        ld hl,(cnt_skip)
        inc hl
        ld (cnt_skip),hl
        ld a,(quiet)            ; on rejoue peut-être : l'affichage attend
        cp 34                   ;   60 ms (si ce sont des notes, elles
        jr c,fb_q               ;   arrivent et le repoussent d'1 s ; si
        ld a,33                 ;   c'est l'horloge, il reprend)
        ld (quiet),a
fb_q:
skip_byte:                      ; attendre 0,4 ms de repos : l'octet (ou le
        ld de,4000              ;   message) passe en entier, rien à moitié
sk_0:   ld l,12
sk_1:   call line_active
        jr nz,sk_act
        dec l
        jr nz,sk_1
        ret
sk_act: dec de
        ld a,d
        or e
        jr nz,sk_0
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

prtxt:                          ; HL = texte (0 = fin, AT,colonne,ligne)
        ld a,(hl)
        inc hl
        or a
        ret z
        cp AT
        jr z,pr_at
        call putc
        jr prtxt
pr_at:  ld d,(hl)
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
ps_l:   call putc
        djnz ps_l
        ret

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
pd_dig: ld d,-1
pd_l:   inc d
        add hl,bc
        jr c,pd_l
        sbc hl,bc               ; (retenue à 0 ici) : on rajoute le diviseur
        ld a,d
        or e
        ld a,' '
        jr z,pd_out
        ld e,1
        ld a,d
        add a,'0'
pd_out: jp putc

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
        push af
        CHK
        pop af
        ld b,#f4
        out (c),a
        ld b,#f6
        ld a,#c0
        out (c),a
        xor a
        out (c),a
        CHK
        ld b,#f4
        out (c),c
        ld b,#f6
        ld a,#80
        out (c),a
        xor a
        out (c),a
        CHK
        ret

key_space:                      ; Z = ESPACE enfoncée (ligne 5, bit 7)
        ld a,5
        call key_row
        bit 7,a
        ret

key_row:                        ; A = ligne du clavier -> A (bit à 0 = enfoncée)
        ld e,a                  ; (lecture directe, interruptions coupées)
        CHK
        ld bc,#f40e
        out (c),c
        ld bc,#f6c0
        out (c),c
        ld bc,#f600
        out (c),c
        CHK
        ld bc,#f792             ; port A en entrée
        out (c),c
        ld b,#f6
        ld a,e
        or #40                  ; ligne + lecture de l'AY
        out (c),a
        ld b,#f4
        in a,(c)
        ld e,a
        CHK
        ld bc,#f782             ; port A en sortie
        out (c),c
        ld bc,#f600
        out (c),c
        CHK
        ld a,e
        ret

wait_release:                   ; attendre qu'ESPACE soit relâchée
        di
wr_l:   call key_space
        jr z,wr_l
        ei
        ret

; ============================================================================
; Textes (mode 2 : 80 colonnes)
; ============================================================================
txt_menu:
        db AT,1,1,"MIDITEST v1 - reception MIDI sur CPC, module 6N138 (VCC GND RX TX)"
        db AT,1,3,"Branchement : RX -> CASSETTE = prise TAPE broche 4 (masse broche 2)"
        db AT,1,4,"              RX -> BUSY     = prise imprimante broche 11 (+ une masse)"
        db AT,1,5,"              VCC = +5 V (bloc USB), GND commun avec le CPC"
        db AT,3,8,"1  SONDE       niveaux et fronts des 2 entrees, en direct"
        db AT,3,10,"2  CAPTURE     enregistre 205 ms, decode les octets, trace le signal"
        db AT,3,12,"3  RECEPTION   octets et messages MIDI en direct"
        db AT,3,14,"4  JOUER       le clavier maitre joue sur l'AY (voie A)"
        db AT,3,17,"E  ENTREE      (tests 2 a 4) : "
        db AT,3,21,"Dans un test, ESPACE revient a ce menu."
        db 0
txt_cas:        db "CASSETTE (prise TAPE, broche 4)   ",0
txt_busy:       db "BUSY (prise imprimante, broche 11)",0
txt_cas_s:      db "CASSETTE",0
txt_busy_s:     db "BUSY",0

txt_sonde:
        db AT,1,1,"SONDE - niveaux et fronts en direct, fenetres de 105 ms      ESPACE = menu"
        db AT,1,4,"Entree           Niveau        Fronts         Total     Activite"
        db AT,1,7,"CASSETTE PB7"
        db AT,1,9,"BUSY     PB6"
        db AT,1,13,"Au repos : 0 front, niveau 1 sur l'entree reliee au RX du module."
        db AT,1,15,"Joue des notes : les fronts augmentent sur l'entree branchee"
        db AT,1,16,"(une note = 3 octets, environ 10 a 20 fronts)."
        db AT,1,18,"Des fronts sans jouer : bruit (entree en l'air) ou clavier qui envoie"
        db AT,1,19,"FE (detection active, toutes les 300 ms) ou F8 (horloge MIDI)."
        db 0

txt_capw:
        db AT,1,1,"CAPTURE - joue une note ou un accord : l'enregistrement part au"
        db AT,1,2,"premier front de l'entree choisie.                ESPACE = menu"
        db AT,1,4,"Entree surveillee : "
        db 0
txt_anal:
        db AT,1,6,"Analyse...",0

txt_res:
        db AT,1,1,"CAPTURE - 205 ms echantillonnes toutes les 8 us"
        db AT,30,3,"CASSETTE PB7",AT,50,3,"BUSY PB6"
        db AT,1,4,"Niveau de repos"
        db AT,1,5,"Fronts"
        db AT,1,6,"Impulsion 0 min (us)"
        db AT,1,7,"Impulsion 1 min (us)"
        db AT,1,8,"Octets decodes"
        db AT,1,9,"Erreurs de trame"
        db AT,1,10,"Verdict"
        db AT,1,12,"Octets de :"
        db AT,1,15,"Messages :"
        db AT,1,25,"T = trace du signal    C = nouvelle capture    ESPACE = menu"
        db 0
txt_none:       db "aucun octet decode",0
txt_v_rien:     db "  RIEN",0
txt_v_ok:       db "    OK",0
txt_v_bruit:    db " BRUIT",0
txt_v_def:      db "DEFORME",0
txt_dash:       db "    -",0
txt_big:        db " >64K",0

txt_trace:
        db AT,1,1,"TRACE  haut : CASSETTE PB7   bas : BUSY PB6   1 bit MIDI = 4 pixels (32 us)"
        db AT,1,24,"fleches gauche/droite : ecran   haut/bas : une bande      ESPACE : resultats"
        db 0
txt_t:          db "t =",0
txt_ms:         db " ms",0

txt_recv:
        db AT,1,1,"RECEPTION - octets MIDI en direct          ESPACE = menu    entree : "
        db AT,1,3,"Niveau de repos detecte :"
        db AT,32,3,"(affichage apres 1 s sans message)"
        db AT,1,23,"Octets",AT,15,23,"Erreurs",AT,30,23,"FE",AT,40,23,"F8",AT,50,23,"Sautes"
        db 0
txt_play:
        db AT,1,1,"JOUER - chiptune sur l'AY                  ESPACE = menu    entree : "
        db AT,1,3,"Niveau de repos detecte :"
        db AT,1,5,"Derniere note :"
        db AT,1,8,"Instrument : fleches haut / bas, ou programme 1 a 8 sur le clavier maitre"
        db AT,5,10,"1 CARRE      carre pur, volume = velocite"
        db AT,5,11,"2 OCTAVE     deux voix a l'octave"
        db AT,5,12,"3 CHORUS     deux voix desaccordees (battements)"
        db AT,5,13,"4 BUZZER     enveloppe en dents de scie (basse)"
        db AT,5,14,"5 TRIANGLE   enveloppe en triangle (basse douce)"
        db AT,5,15,"6 SYNC       carre + dents de scie"
        db AT,5,16,"7 PINCE      carre qui s'eteint (harpe, clavecin)"
        db AT,5,17,"8 BRUIT      bruit qui s'eteint (percussions)"
        db AT,1,19,"Notes tenues : en relachant, la note precedente reprend."
        db AT,1,20,"Affichage apres 1 s sans note (horloge et time code ignores)."
        db AT,1,23,"Octets",AT,15,23,"Erreurs",AT,30,23,"FE",AT,40,23,"F8",AT,50,23,"Sautes"
        db 0

txt_non:        db "NOTE ON   ",0
txt_noff:       db "NOTE OFF  ",0
txt_vel:        db "  VEL ",0
txt_cc:         db "CONTROLE ",0
txt_eq:         db " = ",0
txt_prog:       db "PROGRAMME ",0
txt_bend:       db "PITCH BEND ",0
txt_at:         db "AFTERTOUCH ",0
txt_pres:       db "PRESSION ",0
txt_canal:      db "   CANAL ",0
note_names:     db "C C#D D#E F F#G G#A A#B "

        include 'periods.asm'

chk_table:                      ; adresse du CALL de chaque CHK
        repeat nchk,idx
        dw chk_site{idx-1}+5
        rend
        dw 0

; ============================================================================
; Variables
; ============================================================================
inp_mask:       db MASK_BUSY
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
rx_count:       dw 0
rx_handler:     dw 0
kc_div:         db 0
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
slow_div:       db 4            ; appels sans octet : travail complet 1 sur 4
quiet:          db 0            ; appels du récepteur sans octet (saturé)
ri_dirty:       db 0
log_w:          dw 0            ; RECEPTION : messages notés dans CAPBUF
log_r:          dw 0
pv_rs:          db 0            ; message à afficher (print_msg)
pv_d1:          db 0
pv_d2:          db 0
pv_need:        db 0
watch:          db 0            ; putc / setcur remplissent la file
qr:             dw qbuf         ; file d'affichage : lecture ...
qw:             dw qbuf         ;   ... écriture
qcol:           db 0            ; colonne du curseur dans la file
mp_got:         db 0            ; un vrai message reçu depuis le dernier appel
mp_skip:        db 0            ; octets de données à sauter (#FF : SysEx)
fs_out:         db 0
cnt_skip:       dw 0            ; octets laissés passer pendant l'affichage
inst:           db 0            ; instrument de JOUER (0 à 7)
pk_prev:        db 0            ; flèches déjà enfoncées
v_per:          dw 0
ns_n:           db 0            ; notes tenues
ns:             ds 16           ;   (note, vélocité) x 8
la_mask:        db MASK_BUSY    ; line_active : masque (C) ...
la_pat:         db MASK_BUSY    ;   ... et niveau de repos (B)

        align 256
RING:           ds 256          ; octets reçus (tampon circulaire)
st_cas:         ds 256          ; résultats de l'analyse : cassette
st_busy:        ds 256          ;                          BUSY
qbuf:           ds 1024+4       ; file d'affichage (alignée sur 256)
QEND            equ qbuf+1024
end_of_program:

        assert end_of_program <= CAPBUF

        save 'MIDITEST.BIN',start,end_of_program-start,DSK,'build/miditest.dsk'
