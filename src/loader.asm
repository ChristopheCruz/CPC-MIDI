; ============================================================================
; CPC-MIDI - Le chargeur : l'écran de chargement, puis MIDITEST
; (repris de SEQ-16, src/loader.asm)
;
; Sur la disquette, sous le nom MIDITEST (sans extension) : RUN"MIDITEST
; cherche d'abord le nom sans extension, puis .BAS, puis .BIN ; c'est donc ce
; chargeur qui part.  (RUN"MIDITEST.BIN lance toujours le programme seul.)
;
;   1. relance AMSDOS (RUN" d'un binaire a tout réinitialisé) ;
;   2. toutes les encres en noir, mode 0, MIDITEST.SCR lu en #4000 puis
;      décompressé dans la mémoire écran (#C000, ld_unlz) : l'image apparaît
;      d'un coup avec sa palette ;
;   3. charge MIDITEST.BIN en #0400 pendant qu'on regarde l'image ;
;   4. la laisse encore un moment (une touche : tout de suite) ;
;   5. lance le programme par MC_START_PROGRAM, exactement comme RUN".
; Pas d'écran (fichier absent) : on charge le programme quand même.
;
; Assemblé à part (build/loader.bin), en #A400 : sous la zone réservée par
; AMSDOS (#A67C), au-dessus de MIDITEST.BIN (#0400-#3FFF) et loin de l'écran.
; Tampon d'AMSDOS en #8000 (libre ici : MIDITEST n'y écrit qu'une fois lancé).
; tools/gen_screen.py --disk le met sur la disquette avec l'écran.
; ============================================================================

KM_READ_CHAR     equ #BB09
KL_INIT_BACK     equ #BCCE
KL_TIME_PLEASE   equ #BD0D
CAS_IN_OPEN      equ #BC77
CAS_IN_CLOSE     equ #BC7A
CAS_IN_DIRECT    equ #BC83
SCR_SET_MODE     equ #BC0E
SCR_SET_INK      equ #BC32
SCR_SET_BORDER   equ #BC38
MC_START_PROGRAM equ #BD16

PROG_ADDR equ #0400             ; MIDITEST.BIN : chargé et lancé ici
IMAGE_T   equ 4*300             ; l'image reste au moins 4 s, en 1/300 s : le
                                ;   temps de lire le disque ne compte presque
                                ;   pas (interruptions coupées)
PACK_ADDR equ #4000             ; l'écran compressé
BUF_ADDR  equ #8000             ; 2 Ko de travail pour AMSDOS

        org #A400
loader:
        ld c,7                  ; AMSDOS (ROM 7), comme le programme
        ld de,#0040
        ld hl,#ABFF
        call KL_INIT_BACK
        ld a,#FF                ; pas de message d'erreur disque à l'écran
        ld (#BE78),a
        xor a                   ; toutes les encres en noir
ld_black:
        push af
        ld bc,0
        call SCR_SET_INK
        pop af
        inc a
        cp 16
        jr nz,ld_black
        ld bc,0
        call SCR_SET_BORDER
        xor a
        call SCR_SET_MODE       ; mode 0 (l'écran est effacé)
        ld hl,name_scr          ; l'écran de chargement
        ld b,12
        ld de,BUF_ADDR
        call CAS_IN_OPEN
        jr nc,ld_prog           ; pas d'écran : le programme quand même
        ld hl,PACK_ADDR
        call CAS_IN_DIRECT
        call CAS_IN_CLOSE
        ld hl,PACK_ADDR
        ld de,#C000
        call ld_unlz            ; décompressé dans la mémoire écran
        ld hl,loader_inks       ; sa palette : l'image apparaît
        xor a
ld_ink:
        push af
        push hl
        ld b,(hl)
        ld c,b
        call SCR_SET_INK
        pop hl
        pop af
        inc hl
        inc a
        cp 16
        jr nz,ld_ink
        ld b,(hl)               ; la bordure
        ld c,b
        call SCR_SET_BORDER
        call KL_TIME_PLEASE     ; l'image est là : à quelle heure ?
        ld (ld_heure),hl
        ld hl,ld_image
        inc (hl)
ld_vide:
        call KM_READ_CHAR       ; les touches déjà frappées ne comptent pas
        jr c,ld_vide
ld_prog:
        ld hl,name_bin          ; le programme
        ld b,12
        ld de,BUF_ADDR
        call CAS_IN_OPEN
        jr nc,ld_fail
        ld hl,PROG_ADDR
        call CAS_IN_DIRECT
        call CAS_IN_CLOSE
        ld a,(ld_image)
        or a
        jr z,ld_go
ld_wait:
        call KM_READ_CHAR       ; une touche : on n'attend pas
        jr c,ld_go
        call KL_TIME_PLEASE
        ld de,(ld_heure)
        or a
        sbc hl,de
        ld de,IMAGE_T
        or a
        sbc hl,de
        jr c,ld_wait
ld_go:
        ld hl,PROG_ADDR         ; lancé comme par RUN" : tout est remis à
        ld c,#FF                ; zéro (C = #FF : pas de ROM)
        jp MC_START_PROGRAM
ld_fail:
        rst 0                   ; pas de programme : retour au BASIC

; Décompresse HL vers DE (#C000) jusqu'au bout de la mémoire (DE revient à
; 0).  Jetons (voir tools/gen_screen.py, lz_pack) :
;   c < 128   : c + 1 octets bruts
;   c >= 128  : c - 125 octets copiés depuis DE - d (d : 2 octets qui suivent)
ld_unlz:
        ld a,(hl)
        inc hl
        bit 7,a
        jr nz,lzu_copy
        inc a                   ; octets bruts
        ld c,a
        ld b,0
        ldir
        jr lzu_next
lzu_copy:
        sub 125                 ; A = longueur (3 à 130)
        ld c,a
        ld b,0
        ld a,(hl)               ; d
        inc hl
        push hl                 ; (la suite des jetons)
        ld h,(hl)
        ld l,a
        ld a,e                  ; HL = DE - d : ce qui est déjà écrit
        sub l
        ld l,a
        ld a,d
        sbc a,h
        ld h,a
        ldir
        pop hl
        inc hl
lzu_next:
        ld a,d
        or e
        jr nz,ld_unlz
        ret

ld_image: db 0                  ; 1 : l'image est affichée...
ld_heure: dw 0                  ; ... depuis cette heure
name_scr: db "MIDITEST.SCR"
name_bin: db "MIDITEST.BIN"
        include 'loader_inks.asm'
loader_end:
        assert loader_end <= #A67C

        save 'build/loader.bin',loader,loader_end-loader
