; ============================================================================
; Les 24 sons de JOUER, et la molette de hauteur
;
; Une note à la fois ; certains sons la jouent sur deux ou trois voix de l'AY.
; Une note commence en deux temps : sa hauteur (s_haut), puis son départ
; (s_dep : volumes, enveloppe).  Quand la molette bouge, seule la hauteur est
; refaite : la note n'est pas relancée.
;
; Certains sons bougent ensuite tout seuls (vibrato, arpège, écho...) : un
; « pas » toutes les 7 ms, quand le récepteur appelle le programme pendant un
; silence (et toutes les 7 ms aussi, à peu près, pendant une rafale).
;
; Le Pro Micro laisse 2 ms au CPC après chaque message.  Un appel fait donc au
; plus une chose longue : une note, un pas ou la molette ; aucun ne dépasse
; 1,4 ms (tools/test_promicro.py le vérifie), rien ne se perd.  En branchement
; direct, ces temps s'ajoutent à ceux où le récepteur est sourd.
; ============================================================================

NB_SONS equ 24
RIEN    equ #80                 ; accords, arpèges : voix absente, fin de liste

; Un son = 13 octets, recopiés dans s_mix... quand on le choisit :
;   mélangeur ; forme d'enveloppe (#FF : aucune) ; sa période ; routines de
;   hauteur (0 : la molette n'agit pas ; inerte : elle change v_per seulement),
;   de départ et d'un pas (0 : aucune) ; Note Off (0 : voie A muette, 1 : A
;   et B, 2 : rien, le son finit seul, 3 : les trois) ; paramètre
sons:
        db #3e,#ff : dw 0,ha_a,vo_a,0 : db 0 : dw 0                     ; 1
        db #3c,#ff : dw 0,ha_accord,vo_accord,0 : db 1 : dw ac_octave
        db #3c,#ff : dw 0,ha_chorus,vo_accord,0 : db 1 : dw ac_octave
        db #3f,#08 : dw 0,ha_buzzer,vo_env,0 : db 0 : dw 0
        db #3f,#0a : dw 0,ha_tri,vo_env,0 : db 0 : dw 0
        db #3e,#0c : dw 0,ha_sync,vo_env,0 : db 0 : dw 0
        db #3e,#ff : dw 3000,ha_a,vo_fin,0 : db 2 : dw 0
        db #37,#ff : dw 700,0,vo_bruit,0 : db 2 : dw 0
        db #3e,#ff : dw 0,inerte,vo_note,mo_vib : db 0 : dw 0             ; 9
        db #38,#ff : dw 0,ha_echo,vo_a,mo_echo : db 0 : dw 0
        db #3e,#0c : dw 0,ha_basse,vo_env,0 : db 0 : dw 0
        db #38,#ff : dw 0,ha_accord,vo_accord,0 : db 3 : dw ac_orgue
        db #38,#ff : dw 0,ha_cordes,vo_cordes,mo_cordes : db 2 : dw 0
        db #38,#ff : dw 0,ha_accord,vo_cloche,mo_cloche : db 2 : dw ac_cloche
        db #38,#ff : dw 0,ha_accord,vo_accord,0 : db 3 : dw ac_quinte
        db #38,#ff : dw 0,ha_accord,vo_accord,0 : db 3 : dw ac_majeur
        db #38,#ff : dw 0,ha_accord,vo_accord,0 : db 3 : dw ac_mineur   ; 17
        db #3e,#ff : dw 0,inerte,vo_note,mo_arp : db 0 : dw ar_majeur
        db #3e,#ff : dw 0,inerte,vo_note,mo_arp : db 0 : dw ar_mineur
        db #3e,#ff : dw 0,inerte,vo_note,mo_arp : db 0 : dw ar_octave
        db #3e,#ff : dw 0,0,vo_laser,mo_laser : db 2 : dw 0
        db #3e,#ff : dw 2200,ha_piece,vo_a,mo_piece : db 2 : dw 0
        db #3e,#ff : dw 0,inerte,vo_note,mo_sirene : db 0 : dw 0
        db #3e,#ff : dw 0,0,vo_batt,mo_batt : db 2 : dw 0
SON_T   equ 13

; accords : demi-tons au-dessus de la note pour B et C, puis crans de volume
; en moins pour B et C
ac_octave:      db 12,RIEN, 2,RIEN
ac_orgue:       db 12,19, 2,4
ac_cloche:      db 17,29, 2,4           ; les partiels d'une barre de métal
ac_quinte:      db 7,12, 1,2
ac_majeur:      db 4,7, 1,1
ac_mineur:      db 3,7, 1,1
; arpèges (le premier pas est la note)
ar_majeur:      db 0,4,7,12,RIEN
ar_mineur:      db 0,3,7,12,RIEN
ar_octave:      db 0,12,RIEN

; --- choisir un son ---------------------------------------------------------
inst_select:                    ; A = son 0 à 23 (interruptions coupées)
        ld (inst),a
        ld l,a
        ld h,0
        ld d,h
        ld e,l
        add hl,hl
        add hl,de               ; x 3
        add hl,hl
        add hl,hl
        add hl,de               ; x 13
        ld de,sons
        add hl,de
        ld de,s_mix
        ld bc,SON_T
        ldir
        ld hl,0
        ld (niv_a),hl           ; plus rien ne sonne ni ne s'éteint
        ld (niv_b),hl
        ld (ec_vol),hl
        dec hl
        ld (ec_note),hl         ; l'écho oublie ce qui a été joué
        xor a
        ld (ec_age),a
        dec a
        ld (cur_note),a
        ld (lourd),a            ; (assez pour cet appel)
        ld (occupe),a
        call muet
        ld a,(s_mix)
        ld c,a
        ld a,7
        call ay_write           ; mélangeur
        ld hl,(s_per)           ; période d'enveloppe fixe
        ld a,h
        or l
        ld a,11
        call nz,ay_hl
        ld a,(s_forme)
        cp #ff
        ret z                   ; pas d'enveloppe fixe
        ld c,a
        ld a,13
        jp ay_write             ; forme (l'enveloppe démarre)

muet:   ld a,8                  ; les trois volumes à 0
        ld c,0
        call ay_write
        ld a,9
        call ay_write           ; (garde C)
        ld a,10
        jp ay_write

ay_quiet:                       ; plus aucun son
        call muet
        ld a,7
        ld c,#3f
        jp ay_write

; --- une note commence --------------------------------------------------------
voice_on:                       ; A = note, C = vélocité
        ld (cur_note),a
        ld (pl_note),a
        ld b,a
        ld a,c
        ld (pl_vel),a
        rrca                    ; volume = vélocité / 8 (au moins 1)
        rrca
        rrca
        and #0f
        jr nz,vo_v
        inc a
vo_v:   ld (v_vol),a
        ld a,1
        ld (pl_show),a
        ld (lourd),a
        ld a,b
        call per_note
        ld (v_per),hl           ; période de la note
        ld hl,0
        ld (md_t),hl            ; md_t et md_n : le son repart du début
        xor a
        ld (md_p),a
        ld (pb_sale),a          ; (la molette est dans per_note)
        call hauteur
        ld hl,(s_dep)
        jp (hl)

hauteur:
        ld hl,(s_haut)
        ld a,h
        or a
        ret z
        jp (hl)

; --- la molette de hauteur ------------------------------------------------------
; +-2 demi-tons, par 32es de demi-ton : pb_adr = table des périodes décalée
; des demi-tons entiers, pb_f = reste, interpolé par per_note.
molette:                        ; message E0 : mp_d1, mp_d2
        ld a,(mp_d1)
        rlca
        rlca                    ; retenue : bit 6, pour arrondir
        ld a,(mp_d2)
        adc a,0                 ; 0 à 128, repos à 64
mo_regle:
        ld l,a                  ; repère à l'écran : 0 à 12, repos à 6
        ld h,0
        ld d,h
        ld e,a
        add hl,hl
        add hl,de
        add hl,hl
        add hl,hl               ; x 12
        ld de,64
        add hl,de
        add hl,hl
        ld c,a
        ld a,h
        ld (pb_col),a
        ld a,c
        sub 64
        ld c,a                  ; -64 à 64
        and 31
        ld (pb_f),a
        ld a,c
        and #e0                 ; demi-tons entiers x 32, signés...
        rrca
        rrca
        rrca
        rrca                    ; ... x 2 (deux octets par période), sur 4 bits
        and #0f
        bit 3,a
        jr z,mo_1
        or #f0
mo_1:   ld e,a
        rla
        sbc a,a
        ld d,a
        ld hl,periods
        add hl,de
        ld (pb_adr),hl
        ld a,1
        ld (pb_sale),a          ; le son suivra (play_idle)
        ld (occupe),a
        ret

plie:                           ; la molette a bougé : la hauteur du son en cours
        xor a
        ld (pb_sale),a
        ld hl,(s_haut)
        or h
        ret z
        push hl
        ld a,(pl_note)
        call per_note
        ld (v_per),hl
        ret                     ; (va à s_haut)

intervalle:                     ; A = demi-tons au-dessus de la note
        ld hl,pl_note
        add a,(hl)
per_note:                       ; A = note (au-delà de 127 : une octave plus
        cp 128                  ;   bas) -> HL = période, molette comprise
        jr c,pr_ok              ;   (garde BC)
        sub 12
        jr per_note
pr_ok:  ld l,a
        ld h,0
        add hl,hl
        ld de,(pb_adr)
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)               ; DE = période
        ld a,(pb_f)
        or a
        jr nz,pr_f
        ex de,hl
        ret
pr_f:   inc hl
        push bc
        ld c,a
        ld a,e
        sub (hl)                ; écart avec le demi-ton au-dessus (moins de 256)
        ld b,a
        xor a
        repeat 5                ; x reste / 32
        srl c
        jr nc,$+3
        add a,b
        rra
        rend
        pop bc
        ld l,a
        ld h,0
        ex de,hl
        or a
        sbc hl,de
        ret

ay_borne:                       ; période de la voie A <- HL, 4095 au plus
        ld a,h
        cp #10
        jr c,ab_1
        ld hl,#0fff
ab_1:   xor a
        jr ay_hl
ha_a:   ld hl,(v_per)           ; voie A : la note
        xor a
ay_hl:                          ; registres A et A+1 <- HL (garde HL)
        ld c,0                  ; les mêmes écritures qu'ay_write, enchaînées
        ld de,#c080
        ld b,#f4
        out (c),a
        ld b,#f6
        out (c),d
        out (c),c
        ld b,#f4
        out (c),l
        ld b,#f6
        out (c),e
        out (c),c
        inc a
        ld b,#f4
        out (c),a
        ld b,#f6
        out (c),d
        out (c),c
        ld b,#f4
        out (c),h
        ld b,#f6
        out (c),e
        out (c),c
inerte: ret

; --- les hauteurs ----------------------------------------------------------------
ha_accord:                      ; B et C à un intervalle fixe (table s_par)
        call ha_a
        ld hl,(s_par)
        ld a,(hl)
        inc hl
        push hl
        call intervalle
        ld a,2
        call ay_hl
        pop hl
        ld a,(hl)
        cp RIEN
        ret z
        call intervalle
        ld a,4
        jr ay_hl

ha_chorus:                      ; B un peu plus grave : les deux battent
        call ha_a
        ld b,6
        call ecart
        add hl,de
        ld a,2
        jr ay_hl

ha_cordes:                      ; B un peu plus grave, C un peu plus aiguë
        call ha_a
        ld b,7
        call ecart
        push hl
        push de
        add hl,de
        ld a,2
        call ay_hl
        pop de
        pop hl
        or a
        sbc hl,de
        ld a,4
        jr ay_hl

ecart:                          ; HL = v_per, DE = v_per >> B (au moins 1)
        ld hl,(v_per)
        ld d,h
        ld e,l
ec_s:   srl d
        rr e
        djnz ec_s
        ld a,d
        or e
        ret nz
        inc e
        ret

ha_echo:
        ld hl,#ffff             ; les échos suivent la molette au prochain pas
        ld (ec_note),hl
        jp ha_a

ha_piece:                       ; la note, puis une quarte au-dessus
        ld a,(md_t)
        cp 10
        jp c,ha_a
        ld a,5
        call intervalle
        xor a
        jp ay_hl

ha_sync:                        ; carré + enveloppe à la même hauteur
        call ha_a
ha_buzzer:                      ; dents de scie : période d'enveloppe = P / 16
        ld b,4
        jr ha_env
ha_basse:                       ; carré + enveloppe une octave plus bas
        call ha_a
        ld b,3
        jr ha_env
ha_tri:                         ; triangle : cycle double, P / 32
        ld b,5
ha_env: ld hl,(v_per)
es_l:   srl h
        rr l
        djnz es_l
        jr nc,es_a              ; au plus proche : la v1.1 tronquait, ces
        inc hl                  ;   sons étaient un peu trop aigus
es_a:   ld a,h
        or l
        jr nz,es_ok
        inc l
es_ok:  ld a,11
        jp ay_hl

; --- les départs -------------------------------------------------------------------
vo_note:                        ; la hauteur aussi : ces sons la refont à chaque
        call ha_a               ;   pas, la molette n'a pas à le faire
vo_a:   ld a,(v_vol)
        ld c,a
        ld a,8
        jp ay_write

vo_accord:                      ; B et C plus doux (table s_par)
        call vo_a
        ld hl,(s_par)
        inc hl
        inc hl
        ld c,(hl)
        inc hl
        call vol_moins
        ld c,a
        ld a,9
        call ay_write           ; (garde HL)
        ld a,(hl)
        cp RIEN
        ret z
        ld c,a
        call vol_moins
        ld c,a
        ld a,10
        jp ay_write

vol_moins:                      ; A = v_vol - C, au moins 1
        ld a,(v_vol)
        sub c
        jr z,vm_1
        ret nc
vm_1:   ld a,1
        ret

vo_bruit:                       ; bruit : plus aigu quand la note monte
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
vo_fin: ld a,13                 ; l'enveloppe s'éteint (relancée) : \___
        ld c,0
        call ay_write
vo_env: ld a,8
        ld c,#10                ; la voie A suit l'enveloppe
        jp ay_write

vo_cordes:                      ; une note de plus repart du volume atteint
        ld a,(niv_a)
        cp 3
        jp nc,co_vol
        ld a,3
        ld (niv_a),a
        jp co_vol

vo_cloche:
        call niv_plein          ; volumes x 16 : mo_cloche les fera baisser
        sub 2*16
        call vc_1
        ld (niv_b),a
        sub 2*16
        call vc_1
        ld (niv_c),a
        jr vo_accord
vc_1:   jr z,vc_2               ; (au moins un cran)
        ret nc
vc_2:   ld a,16
        ret

niv_plein:                      ; A = niv_a = volume de la note x 16
        ld a,(v_vol)
        rlca
        rlca
        rlca
        rlca
        ld (niv_a),a
        ret

; --- le temps ------------------------------------------------------------------------
son_pas:                        ; un pas du son en cours
        ld a,(md_t)             ; md_t : pas depuis le début de la note
        inc a
        jr z,sp_1               ;   (255 au plus)
        ld (md_t),a
sp_1:   ld hl,(s_pas)
        ld a,h
        or a
        ret z
        jp (hl)

md_tous:                        ; Z tous les C pas (compteur md_n)
        ld hl,md_n
        inc (hl)
        ld a,(hl)
        cp c
        ret nz
        ld (hl),0
        ret

; VIBRATO : 0,2 s après le début, un quart de demi-ton de part et d'autre
mo_vib: ld a,(cur_note)
        inc a
        ret z
        ld c,3
        call md_tous
        ret nz
        ld b,6
        call ecart              ; HL = période, DE = profondeur
        ld a,(md_t)
        cp 24
        jp c,ay_borne           ; pas encore : la note, molette comprise
        ld a,(md_p)
        inc a
        and 7
        ld (md_p),a
        cp 4                    ; 0 à 3 : plus grave ; 4 à 7 : plus aigu
        jr nc,mv_haut
        cp 2
        call nz,moitie          ; 1/2, 1/2, la pointe, 1/2
        add hl,de
        jp ay_borne
mv_haut:
        cp 6
        call nz,moitie
        or a
        sbc hl,de
        jp ay_borne
moitie: srl d
        rr e
        ret

; ARPEGE : une note de la liste tous les 3 pas (45 par seconde)
mo_arp: ld a,(cur_note)
        inc a
        ret z
        ld c,3
        call md_tous
        ret nz
        ld a,(md_p)
        inc a
ma_1:   ld (md_p),a
        ld hl,(s_par)
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a
        ld a,(hl)
        cp RIEN
        jr nz,ma_2
        xor a
        jr ma_1
ma_2:   call intervalle
        xor a
        jp ay_hl

; ECHO : l'état de la voie A est noté à chaque pas ; B et C le rejouent 17 et
; 34 pas plus tard (0,13 et 0,25 s), de plus en plus doucement
mo_echo:
        ld a,(ec_i)
        inc a
        and 63
        ld (ec_i),a
        ld l,a
        ld h,ECHO_T/256
        ld a,(pl_note)
        ld (hl),a               ; la note...
        set 6,l
        ld a,(cur_note)
        inc a
        jr z,me_v               ; (relâchée : volume 0)
        ld a,(v_vol)
me_v:   ld (hl),a               ; ... et son volume
        ld a,(ec_age)
        cp 35
        jr nc,me_b
        inc a
        ld (ec_age),a
me_b:   cp 18
        ret c
        ld de,ec_vol
        ld bc,#1103             ; B = 17 pas, C = 3 crans
        ld a,2                  ; voie B
        call me_voie
        ld a,(ec_age)
        cp 35
        ret c
        ld de,ec_vol+1
        ld bc,#2206             ; 34 pas, 6 crans
        ld a,4                  ; voie C
me_voie:                        ; A = registre de période ; DE = volume actuel,
        ld (me_reg),a           ;   note actuelle 2 octets plus loin
        ld a,(ec_i)
        sub b
        and 63
        ld l,a
        ld h,ECHO_T/256
        ld b,(hl)               ; B = note d'alors
        set 6,l
        ld a,(hl)
        sub c
        jr nc,me_1
        xor a
me_1:   ld c,a                  ; C = volume pour cette voie
        ld h,d
        ld l,e
        inc hl
        inc hl
        ld a,b
        cp (hl)
        jr z,me_2
        ld (hl),b               ; la note (A) a changé : sa hauteur
        push bc
        push de
        call per_note
        ld a,(me_reg)
        call ay_hl
        pop de
        pop bc
        ld a,1
        ld (lourd),a            ; (assez pour cet appel)
me_2:   ld a,(de)
        cp c
        ret z
        ld a,c                  ; le volume a changé
        ld (de),a
        ld a,(me_reg)
        rrca
        add a,8
        jp ay_write

; CORDES : trois voix un peu désaccordées ; le volume monte en 0,2 s et
; redescend en 0,4 s après le relâchement
mo_cordes:
        ld a,(cur_note)
        inc a
        jr z,co_fin
        ld c,2
        call md_tous
        ret nz
        ld a,(v_vol)
        ld hl,niv_a
        cp (hl)
        ret z
        jr c,co_moins           ; (la note d'avant était plus forte)
        inc (hl)
        jr co_vol
co_fin: ld a,(niv_a)
        or a
        ret z
        ld c,4
        call md_tous
        ret nz
co_moins:
        ld hl,niv_a
        dec (hl)
co_vol: ld a,(niv_a)
        ld c,a
        ld a,8
        call ay_write
        ld a,c
        or a
        jr z,co_1
        dec c                   ; B et C un cran plus doux
co_1:   ld a,9
        call ay_write
        ld a,10
        jp ay_write

; CLOCHE : chaque partiel s'éteint à sa vitesse, les aigus d'abord
mo_cloche:
        ld hl,niv_a
        ld de,#0801             ; D = registre de volume, E = seizièmes par pas
        call baisse
        ld hl,niv_b
        ld de,#0902
        call baisse
        ld hl,niv_c
        ld de,#0a03
baisse:                         ; HL = volume x 16 : moins E ; registre D si le
        ld a,(hl)               ;   volume a changé
        or a
        ret z
        ld c,a
        sub e
        jr nc,ba_1
        xor a
ba_1:   ld (hl),a
        xor c
        and #f0
        ret z
        ld a,(hl)
        rrca
        rrca
        rrca
        rrca
        and #0f
        ld c,a
        ld a,d
        jp ay_write

; LASER : part deux octaves au-dessus de la note et glisse vers le grave
vo_laser:
        ld hl,(v_per)
        srl h
        rr l
        srl h
        rr l
        ld a,h
        or l
        jr nz,il_1
        inc l
il_1:   ld (v_per),hl
        call niv_plein
        jp vo_note
mo_laser:
        ld a,(niv_a)
        or a
        ret z                   ; éteint
        ld b,3
        call ecart
        add hl,de               ; période x 1,125
        ld (v_per),hl
        call ay_borne
        ld a,(md_t)
        cp 10
        ret c
        ld hl,niv_a
        ld de,#0810             ; un cran par pas
        jr baisse

; PIECE : la note, puis une quarte au-dessus qui s'éteint
mo_piece:
        ld a,(md_t)
        cp 10
        ret nz
        call ha_piece
        jp vo_fin

; SIRENE : monte et descend de trois demi-tons
mo_sirene:
        ld a,(cur_note)
        inc a
        ret z
        ld b,6
        call ecart              ; HL = période, DE = un cran
        ld a,(md_p)
        inc a
        cp 48
        jr c,ms_1
        xor a
ms_1:   ld (md_p),a
        cp 12                   ; 0 à 11 : monte...
        jr c,ms_2
        sub 24                  ; 12 à 35 : descend de 12 crans au-dessus à
        neg                     ;   11 au-dessous...
        cp 12+1
        jr c,ms_2
        cp #100-12
        jr nc,ms_2
        neg                     ; 36 à 47 : remonte jusqu'à la note
        sub 24
ms_2:   bit 7,a                 ; A = crans au-dessus de la note (signé)
        jr nz,ms_bas
        or a
        jr z,ms_fin
        ld b,a
ms_a:   or a
        sbc hl,de
        djnz ms_a
        jr ms_fin
ms_bas: neg
        ld b,a
ms_b:   add hl,de
        djnz ms_b
ms_fin: jp ay_borne

; BATTERIE : une percussion par touche, la même à toutes les octaves
vo_batt:
        ld a,(pl_note)
bt_m:   sub 12
        jr nc,bt_m
        add a,12
        ld e,a                  ; x 6
        add a,a
        add a,e
        add a,a
        ld e,a
        ld d,0
        ld hl,batterie
        add hl,de
        ld de,bt_mix
        ld bc,6
        ldir
        ld a,(bt_mix)
        ld c,a
        ld a,7
        call ay_write
        ld a,(bt_bruit)
        ld c,a
        ld a,6
        call ay_write
        ld hl,(bt_per)
        ld (v_per),hl
        call niv_plein
        jp vo_note
mo_batt:
        ld a,(niv_a)
        or a
        ret z
        ld a,(bt_gliss)
        or a
        jr z,mb_1
        ld hl,(v_per)           ; le son descend
        ld e,a
        ld d,0
        add hl,de
        ld (v_per),hl
        call ay_borne
mb_1:   ld hl,niv_a
        ld a,(bt_fin)
        ld e,a
        ld d,8
        jp baisse

;  mélangeur, bruit, période du son, glissement par pas, extinction par pas
batterie:                       ;   (en seizièmes de cran de volume)
        db #3e,1 : dw 380 : db 55,13            ; do    grosse caisse
        db #36,4 : dw 150 : db 0,60             ; do #  baguette
        db #36,9 : dw 320 : db 8,11             ; ré    caisse claire
        db #37,14 : dw 1 : db 0,14              ; ré #  claquement de mains
        db #36,5 : dw 260 : db 6,14             ; mi    caisse claire aiguë
        db #3e,1 : dw 600 : db 20,10            ; fa    tom grave
        db #37,1 : dw 1 : db 0,50               ; fa #  charleston fermé
        db #3e,1 : dw 450 : db 15,10            ; sol   tom médium
        db #37,2 : dw 1 : db 0,34               ; sol # charleston au pied
        db #3e,1 : dw 330 : db 11,10            ; la    tom aigu
        db #37,1 : dw 1 : db 0,8                ; la #  charleston ouvert
        db #37,3 : dw 1 : db 0,4                ; si    cymbale

; --- noms (12 colonnes) et descriptions (39 colonnes au plus) ------------------
noms:   dw nom1,nom2,nom3,nom4,nom5,nom6,nom7,nom8
        dw nom9,nom10,nom11,nom12,nom13,nom14,nom15,nom16
        dw nom17,nom18,nom19,nom20,nom21,nom22,nom23,nom24
nom1:   db CYAN," 1",BLANC," Carré",0,"Onde carrée, volume = vélocité",0
nom2:   db CYAN," 2",BLANC," Octave",0,"Deux voix à l'octave",0
nom3:   db CYAN," 3",BLANC," Chorus",0,"Deux voix désaccordées qui battent",0
nom4:   db CYAN," 4",BLANC," Buzzer",0,"Enveloppe en dents de scie, pour basses",0
nom5:   db CYAN," 5",BLANC," Triangle",0,"Enveloppe en triangle, basse douce",0
nom6:   db CYAN," 6",BLANC," Sync",0,"Carré et dents de scie ensemble",0
nom7:   db CYAN," 7",BLANC," Pincé",0,"Carré qui s'éteint : harpe, clavecin",0
nom8:   db CYAN," 8",BLANC," Bruit",0,"Bruit qui s'éteint, aigu ou grave",0
nom9:   db CYAN," 9",BLANC," Vibrato",0,"Carré qui se met à trembler",0
nom10:  db CYAN,"10",BLANC," Écho",0,"Deux échos, de plus en plus doux",0
nom11:  db CYAN,"11",BLANC," Basse",0,"Carré et scie une octave dessous",0
nom12:  db CYAN,"12",BLANC," Orgue",0,"Note, octave et quinte : trois tuyaux",0
nom13:  db CYAN,"13",BLANC," Cordes",0,"Trois voix, départ et fin en douceur",0
nom14:  db CYAN,"14",BLANC," Cloche",0,"Trois partiels qui s'éteignent",0
nom15:  db CYAN,"15",BLANC," Quinte",0,"Note, quinte et octave",0
nom16:  db CYAN,"16",BLANC," Majeur",0,"Un accord majeur par touche",0
nom17:  db CYAN,"17",BLANC," Mineur",0,"Un accord mineur par touche",0
nom18:  db CYAN,"18",BLANC," Arpège",0,"Accord majeur égrené très vite",0
nom19:  db CYAN,"19",BLANC," Arp. min.",0,"Accord mineur égrené très vite",0
nom20:  db CYAN,"20",BLANC," Arp. oct.",0,"Saute sans cesse d'une octave",0
nom21:  db CYAN,"21",BLANC," Laser",0,"Glisse de l'aigu au grave",0
nom22:  db CYAN,"22",BLANC," Pièce",0,"Deux notes : la pièce ramassée",0
nom23:  db CYAN,"23",BLANC," Sirène",0,"Monte et descend sans fin",0
nom24:  db CYAN,"24",BLANC," Batterie",0,"Une percussion par touche, do à si",0
