.text
.balign 16
.globl main
main:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	li t6, 4128
	sub sp, sp, t6
	sd s1, 0(sp)
	sd s2, 8(sp)
	li a2, 4096
	li a1, 0
	li a0, -4096
	add a0, fp, a0
	call memset
	li t6, -4096
	add t6, fp, t6
	ld t0, 0(t6)
	add t0, t0, 13
	li t6, -4096
	add t6, fp, t6
	sd t0, 0(t6)
	li t0, -4096
	add t0, fp, t0
.L1:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L3
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 2
	sd t1, 0(t2)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 5
	sd t1, 0(t2)
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 2
	sd t1, 0(t2)
	add t2, t0, 48
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1
.L3:
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 6
	sd t1, 0(t2)
	add t2, t0, 48
	ld t1, 0(t2)
	add t1, t1, -3
	sd t1, 0(t2)
	add t0, t0, 128
	ld t1, 0(t0)
	add t1, t1, 15
	sd t1, 0(t0)
.L4:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L11
.L5:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L7
	add t0, t0, 72
	j .L5
.L7:
	add t1, t1, 1
	sd t1, 0(t0)
.L8:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L10
	add t0, t0, -72
	j .L8
.L10:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, -1
	sd t1, 0(t0)
	j .L4
.L11:
	add t1, t1, 1
	sd t1, 0(t0)
.L12:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L16
.L13:
	add t1, t0, 64
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L15
	add t1, t1, -1
	add t2, t0, 64
	sd t1, 0(t2)
	j .L13
.L15:
	add t0, t0, 72
	j .L12
.L16:
	add t0, t0, -72
.L17:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1866
.L18:
	add t1, t0, 64
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L20
	add t1, t1, -1
	add t2, t0, 64
	sd t1, 0(t2)
	j .L18
.L20:
	add t1, t1, 1
	add t2, t0, 64
	sd t1, 0(t2)
	add t0, t0, 8
	ld t1, 0(t0)
	add t1, t1, 5
	sd t1, 0(t0)
.L21:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L26
	add t1, t1, -1
	sd t1, 0(t0)
.L23:
	ld t1, 0(t0)
	add t2, t0, 72
	sext.w t3, t1
	beqz t3, .L25
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L23
.L25:
	mv t0, t2
	j .L21
.L26:
	add t2, t0, 56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t2, t0, 272
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t1, t0, 136
.L27:
	ld t0, 0(t1)
	sext.w t0, t0
	beqz t0, .L29
	add t1, t1, -72
	j .L27
.L29:
	add t0, t1, 24
.L30:
	add t2, t1, 24
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L32
	add t2, t2, -1
	add t3, t1, 24
	sd t2, 0(t3)
	j .L30
.L32:
	mv t6, t1
	mv t1, t2
	mv t2, t6
	add t1, t1, 1
	add t2, t2, 24
	sd t1, 0(t2)
.L33:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1865
	add t0, t0, 48
.L35:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L39
.L36:
	add t1, t0, 56
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L38
	add t1, t1, -1
	add t2, t0, 56
	sd t1, 0(t2)
	j .L36
.L38:
	add t0, t0, 72
	j .L35
.L39:
	add t0, t0, -72
.L40:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1864
.L41:
	add t1, t0, 56
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L43
	add t1, t1, -1
	add t2, t0, 56
	sd t1, 0(t2)
	j .L41
.L43:
	add t1, t1, 1
	add t2, t0, 56
	sd t1, 0(t2)
	add t0, t0, 8
	ld t1, 0(t0)
	add t1, t1, 4
	sd t1, 0(t0)
.L44:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L49
	add t1, t1, -1
	sd t1, 0(t0)
.L46:
	ld t1, 0(t0)
	add t2, t0, 72
	sext.w t3, t1
	beqz t3, .L48
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L46
.L48:
	mv t0, t2
	j .L44
.L49:
	add t3, t0, 48
	ld t2, 0(t3)
	add t2, t2, 1
	sd t2, 0(t3)
	add t1, t1, 7
	sd t1, 0(t0)
.L50:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L55
	add t1, t1, -1
	sd t1, 0(t0)
.L52:
	ld t1, 0(t0)
	add t2, t0, 72
	sext.w t3, t1
	beqz t3, .L54
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L52
.L54:
	mv t0, t2
	j .L50
.L55:
	add t2, t0, 48
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t0, t0, t1
.L56:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L58
	add t0, t0, -72
	j .L56
.L58:
	add t1, t0, 24
.L59:
	ld t0, 0(t1)
	add s1, t1, 48
	sext.w t2, t0
	beqz t2, .L1677
.L60:
	sext.w t2, t0
	bnez t2, .L1676
.L61:
	ld t0, 0(s1)
	sext.w t0, t0
	beqz t0, .L69
	add t0, s1, 56
.L63:
	ld t1, 0(t0)
	add t2, t0, -48
	sext.w t3, t1
	beqz t3, .L65
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -48
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L63
.L65:
	mv t0, t2
.L66:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L68
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 48
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L66
.L68:
	add s1, t0, 64
	j .L61
.L69:
	add t0, s1, -72
.L70:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L72
	add t0, t0, -72
	j .L70
.L72:
	add t0, t0, 72
.L73:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L81
	add t0, t0, 64
.L75:
	ld t1, 0(t0)
	add t2, t0, -56
	sext.w t3, t1
	beqz t3, .L77
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L75
.L77:
	mv t0, t2
.L78:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L80
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L78
.L80:
	add t0, t0, 64
	j .L73
.L81:
	add t0, t0, -72
.L82:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L84
	li t1, 72
	sub t0, t0, t1
	j .L82
.L84:
	add t0, t0, 56
.L85:
	ld t1, 0(t0)
	add t2, t0, -56
	sext.w t3, t1
	beqz t3, .L87
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L85
.L87:
	mv t0, t2
.L88:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L90
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L88
.L90:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, 15
	sd t1, 0(t0)
.L91:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L115
.L92:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 72
	sext.w t3, t2
	bnez t3, .L92
	mv t0, t1
	add t1, t2, 1
	sd t1, 0(t0)
.L94:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L114
.L95:
	add t1, t0, 16
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L113
.L96:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L112
.L97:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L111
.L98:
	add t1, t0, 40
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L110
.L99:
	add t1, t0, 48
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L109
.L100:
	add t1, t0, 56
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L108
.L101:
	add t1, t0, 64
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L107
.L102:
	add t1, t0, 72
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L106
.L103:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L105
	add t0, t0, -72
	j .L103
.L105:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, -1
	sd t1, 0(t0)
	j .L91
.L106:
	add t1, t1, -1
	add t2, t0, 72
	sd t1, 0(t2)
	j .L102
.L107:
	add t1, t1, -1
	add t2, t0, 64
	sd t1, 0(t2)
	j .L101
.L108:
	add t1, t1, -1
	add t2, t0, 56
	sd t1, 0(t2)
	j .L100
.L109:
	add t1, t1, -1
	add t2, t0, 48
	sd t1, 0(t2)
	j .L99
.L110:
	add t1, t1, -1
	add t2, t0, 40
	sd t1, 0(t2)
	j .L98
.L111:
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L97
.L112:
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L96
.L113:
	add t1, t1, -1
	add t2, t0, 16
	sd t1, 0(t2)
	j .L95
.L114:
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L94
.L115:
	add t1, t1, 1
	sd t1, 0(t0)
.L116:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L118
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
	j .L116
.L118:
	add t0, t0, -72
.L119:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L121
	add t0, t0, -72
	j .L119
.L121:
	add t0, t0, 72
.L122:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L151
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 40
.L124:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L126
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L124
.L126:
	mv t0, t2
.L127:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L140
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L129:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L137
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 16
.L131:
	ld t1, 0(t0)
	add t2, t0, -16
	sext.w t3, t1
	beqz t3, .L133
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L131
.L133:
	mv t0, t2
.L134:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L136
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L134
.L136:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 72
	j .L129
.L137:
	add t0, t0, -64
.L138:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L127
	add t0, t0, -72
	j .L138
.L140:
	add t0, t0, 72
.L141:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L143
	add t0, t0, 72
	j .L141
.L143:
	li t1, 72
	sub t0, t0, t1
.L144:
	ld t1, 0(t0)
	add t0, t0, 8
	sext.w t1, t1
	beqz t1, .L148
.L145:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L147
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L145
.L147:
	add t0, t0, -80
	j .L144
.L148:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L150
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L148
.L150:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 56
	j .L122
.L151:
	add t0, t0, -72
.L152:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L168
.L153:
	add t2, t0, 8
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L155
	add t2, t2, -1
	add t3, t0, 8
	sd t2, 0(t3)
	j .L153
.L155:
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 32
.L156:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L164
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 24
	sub t0, t0, t1
.L158:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L160
	add t3, t0, -8
	ld t2, 0(t3)
	add t2, t2, -1
	sd t2, 0(t3)
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -48
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L158
.L160:
	mv t0, t2
.L161:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L163
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L161
.L163:
	add t0, t0, 32
	j .L156
.L164:
	add t0, t0, -24
.L165:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L167
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L165
.L167:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t0, t0, t1
	j .L152
.L168:
	add t0, t0, 72
.L169:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L171
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
	j .L169
.L171:
	add t0, t0, -72
.L172:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L174
	add t0, t0, -72
	j .L172
.L174:
	add t0, t0, 72
.L175:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L204
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 48
.L177:
	ld t1, 0(t0)
	add t2, t0, -40
	sext.w t3, t1
	beqz t3, .L179
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L177
.L179:
	mv t0, t2
.L180:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L193
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L182:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L190
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 24
.L184:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L186
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L184
.L186:
	mv t0, t2
.L187:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L189
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L187
.L189:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 72
	j .L182
.L190:
	add t0, t0, -64
.L191:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L180
	add t0, t0, -72
	j .L191
.L193:
	add t0, t0, 72
.L194:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L196
	add t0, t0, 72
	j .L194
.L196:
	add t0, t0, -72
.L197:
	ld t1, 0(t0)
	add t0, t0, 16
	sext.w t1, t1
	beqz t1, .L201
.L198:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L200
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L198
.L200:
	add t0, t0, -88
	j .L197
.L201:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L203
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L201
.L203:
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 48
	j .L175
.L204:
	add t0, t0, -72
.L205:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L221
.L206:
	add t2, t0, 8
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L208
	add t2, t2, -1
	add t3, t0, 8
	sd t2, 0(t3)
	j .L206
.L208:
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 32
.L209:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L217
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 24
	sub t0, t0, t1
.L211:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L213
	add t3, t0, -8
	ld t2, 0(t3)
	add t2, t2, -1
	sd t2, 0(t3)
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -48
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L211
.L213:
	mv t0, t2
.L214:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L216
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L214
.L216:
	add t0, t0, 32
	j .L209
.L217:
	add t0, t0, -24
.L218:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L220
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L218
.L220:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t0, t0, t1
	j .L205
.L221:
	add t0, t0, 72
.L222:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L227
	add t0, t0, 32
.L224:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L226
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -288
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L224
.L226:
	add t0, t0, 40
	j .L222
.L227:
	add t0, t0, -72
.L228:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L230
	add t0, t0, -72
	j .L228
.L230:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, 15
	sd t1, 0(t0)
.L231:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L238
.L232:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L234
	add t0, t0, 72
	j .L232
.L234:
	add t2, t0, -72
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 144
	sub t0, t0, t1
.L235:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L237
	add t0, t0, -72
	j .L235
.L237:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, -1
	sd t1, 0(t0)
	j .L231
.L238:
	add t1, t1, 1
	sd t1, 0(t0)
	add t2, t0, 168
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 144
.L239:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L241
	li t1, 72
	sub t0, t0, t1
	j .L239
.L241:
	add t0, t0, 72
.L242:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L291
	add t0, t0, 24
.L244:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L246
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -24
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	j .L244
.L246:
	mv t6, t2
	mv t2, t1
	mv t1, t6
	add t2, t2, 1
	sd t2, 0(t0)
.L247:
	ld t2, 0(t1)
	add t0, t1, 32
	sext.w t3, t2
	beqz t3, .L263
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 24
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
.L249:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L251
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L249
.L251:
	mv t0, t2
.L252:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L262
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L254:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L261
.L255:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L257
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L255
.L257:
	add t1, t1, 1
	add t2, t0, 32
	sd t1, 0(t2)
	add t0, t0, 72
.L258:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L260
	add t0, t0, 72
	j .L258
.L260:
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L252
.L261:
	li t1, 72
	sub t0, t0, t1
	j .L254
.L262:
	mv t1, t0
	j .L247
.L263:
	add t2, t2, 1
	sd t2, 0(t1)
.L264:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L266
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	j .L264
.L266:
	mv t4, t2
	mv t2, t1
	mv t1, t0
	mv t0, t4
	add t2, t2, 1
	sd t2, 0(t1)
.L267:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L284
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 24
.L269:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L271
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L269
.L271:
	mv t0, t2
.L272:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L267
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L274:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L283
.L275:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L277
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L275
.L277:
	add t1, t1, 1
	add t2, t0, 24
	sd t1, 0(t2)
	add t0, t0, 72
.L278:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L282
.L279:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L281
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L279
.L281:
	add t1, t1, 1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L272
.L282:
	add t0, t0, 72
	j .L278
.L283:
	add t0, t0, -72
	j .L274
.L284:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 8
.L285:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L290
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, -8
.L287:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L289
	add t0, t0, 72
	j .L287
.L289:
	li t1, 64
	sub t0, t0, t1
	j .L285
.L290:
	add t0, t0, 64
	j .L242
.L291:
	add t0, t0, -72
.L292:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L294
	add t0, t0, -72
	j .L292
.L294:
	add t0, t0, -56
.L295:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L297
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	j .L295
.L297:
	add t2, t0, 72
	ld t1, 0(t2)
	add t3, t1, 19
	sd t3, 0(t2)
	add t1, t1, 26
	sd t1, 0(t2)
	add t0, t0, 88
.L298:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L300
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L298
.L300:
	mv t0, t2
.L301:
	ld t1, 0(t0)
	add t3, t0, 16
	sext.w t2, t1
	bnez t2, .L1673
.L302:
	ld t0, 0(t3)
	sext.w t0, t0
	beqz t0, .L1447
	add t1, t3, -56
	ld t0, 0(t1)
	add t0, t0, 1
	sd t0, 0(t1)
	li t0, 64
	sub t0, t3, t0
.L304:
	ld t2, 0(t0)
	add t1, t0, 8
	sext.w t3, t2
	beqz t3, .L309
	add t2, t2, -1
	sd t2, 0(t0)
	add t3, t0, -8
	ld t2, 0(t3)
	add t2, t2, 1
	sd t2, 0(t3)
	add t3, t0, 24
	ld t2, 0(t3)
	add t2, t2, 1
	sd t2, 0(t3)
.L306:
	add t2, t0, 8
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L308
	add t2, t2, -1
	add t3, t0, 8
	sd t2, 0(t3)
	j .L306
.L308:
	mv t0, t1
	j .L304
.L309:
	mv t0, t1
.L310:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L315
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, -16
.L312:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L314
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	j .L312
.L314:
	add t0, t0, 24
	j .L310
.L315:
	add t0, t0, 104
.L316:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L324
.L317:
	add t1, t0, 16
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L323
.L318:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L322
.L319:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L321
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L319
.L321:
	add t0, t0, 72
	j .L316
.L322:
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L318
.L323:
	add t1, t1, -1
	add t2, t0, 16
	sd t1, 0(t2)
	j .L317
.L324:
	add t0, t0, -72
.L325:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1446
.L326:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L328
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L326
.L328:
	add t0, t0, 72
.L329:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L337
	add t0, t0, 40
.L331:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L333
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L331
.L333:
	mv t0, t2
.L334:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L336
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L334
.L336:
	add t0, t0, 64
	j .L329
.L337:
	add t0, t0, -72
.L338:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L340
	add t0, t0, -72
	j .L338
.L340:
	add t0, t0, 72
.L341:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L346
	add t0, t0, 16
.L343:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L345
	add t1, t1, -1
	sd t1, 0(t0)
	li t1, 72
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L343
.L345:
	add t0, t0, 56
	j .L341
.L346:
	add t0, t0, -72
.L347:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L349
	add t0, t0, -72
	j .L347
.L349:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, 15
	sd t1, 0(t0)
.L350:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L374
.L351:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 72
	sext.w t3, t2
	bnez t3, .L351
	mv t0, t1
	add t1, t2, 1
	sd t1, 0(t0)
.L353:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L373
.L354:
	add t1, t0, 16
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L372
.L355:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L371
.L356:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L370
.L357:
	add t1, t0, 40
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L369
.L358:
	add t1, t0, 48
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L368
.L359:
	add t1, t0, 56
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L367
.L360:
	add t1, t0, 64
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L366
.L361:
	add t1, t0, 72
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L365
.L362:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L364
	add t0, t0, -72
	j .L362
.L364:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, -1
	sd t1, 0(t0)
	j .L350
.L365:
	add t1, t1, -1
	add t2, t0, 72
	sd t1, 0(t2)
	j .L361
.L366:
	add t1, t1, -1
	add t2, t0, 64
	sd t1, 0(t2)
	j .L360
.L367:
	add t1, t1, -1
	add t2, t0, 56
	sd t1, 0(t2)
	j .L359
.L368:
	add t1, t1, -1
	add t2, t0, 48
	sd t1, 0(t2)
	j .L358
.L369:
	add t1, t1, -1
	add t2, t0, 40
	sd t1, 0(t2)
	j .L357
.L370:
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L356
.L371:
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L355
.L372:
	add t1, t1, -1
	add t2, t0, 16
	sd t1, 0(t2)
	j .L354
.L373:
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L353
.L374:
	add t1, t1, 1
	sd t1, 0(t0)
.L375:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L377
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
	j .L375
.L377:
	li t1, 72
	sub t0, t0, t1
.L378:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L380
	add t0, t0, -72
	j .L378
.L380:
	add t0, t0, 72
.L381:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L410
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 48
.L383:
	ld t1, 0(t0)
	add t2, t0, -40
	sext.w t3, t1
	beqz t3, .L385
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L383
.L385:
	mv t0, t2
.L386:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L399
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L388:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L396
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 16
.L390:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L392
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L390
.L392:
	li t1, 16
	sub t0, t0, t1
.L393:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L395
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L393
.L395:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 72
	j .L388
.L396:
	add t0, t0, -64
.L397:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L386
	add t0, t0, -72
	j .L397
.L399:
	add t0, t0, 72
.L400:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L402
	add t0, t0, 72
	j .L400
.L402:
	add t0, t0, -72
.L403:
	ld t1, 0(t0)
	add t0, t0, 8
	sext.w t1, t1
	beqz t1, .L407
.L404:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L406
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L404
.L406:
	add t0, t0, -80
	j .L403
.L407:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L409
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L407
.L409:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 56
	j .L381
.L410:
	add t0, t0, -72
.L411:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L427
.L412:
	add t2, t0, 8
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L414
	add t2, t2, -1
	add t3, t0, 8
	sd t2, 0(t3)
	j .L412
.L414:
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 24
.L415:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L423
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 16
	sub t0, t0, t1
.L417:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L419
	add t3, t0, -8
	ld t2, 0(t3)
	add t2, t2, -1
	sd t2, 0(t3)
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L417
.L419:
	mv t0, t2
.L420:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L422
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L420
.L422:
	add t0, t0, 24
	j .L415
.L423:
	add t0, t0, -16
.L424:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L426
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L424
.L426:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t0, t0, t1
	j .L411
.L427:
	add t0, t0, 72
.L428:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L436
	add t0, t0, 48
.L430:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L432
	add t1, t1, -1
	sd t1, 0(t0)
	li t1, 40
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L430
.L432:
	add t0, t0, -40
.L433:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L435
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L433
.L435:
	add t0, t0, 64
	j .L428
.L436:
	add t0, t0, -72
.L437:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L439
	add t0, t0, -72
	j .L437
.L439:
	add t0, t0, 72
.L440:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L442
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
	j .L440
.L442:
	add t0, t0, -72
.L443:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L445
	add t0, t0, -72
	j .L443
.L445:
	add t0, t0, 72
.L446:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L475
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 48
.L448:
	ld t1, 0(t0)
	add t2, t0, -40
	sext.w t3, t1
	beqz t3, .L450
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L448
.L450:
	mv t0, t2
.L451:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L464
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L453:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L461
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 16
.L455:
	ld t1, 0(t0)
	add t2, t0, -16
	sext.w t3, t1
	beqz t3, .L457
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L455
.L457:
	mv t0, t2
.L458:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L460
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L458
.L460:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 72
	j .L453
.L461:
	add t0, t0, -64
.L462:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L451
	add t0, t0, -72
	j .L462
.L464:
	add t0, t0, 72
.L465:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L467
	add t0, t0, 72
	j .L465
.L467:
	add t0, t0, -72
.L468:
	ld t1, 0(t0)
	add t0, t0, 8
	sext.w t1, t1
	beqz t1, .L472
.L469:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L471
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L469
.L471:
	add t0, t0, -80
	j .L468
.L472:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L474
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L472
.L474:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 56
	j .L446
.L475:
	add t0, t0, -72
.L476:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L492
.L477:
	add t2, t0, 8
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L479
	add t2, t2, -1
	add t3, t0, 8
	sd t2, 0(t3)
	j .L477
.L479:
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 32
.L480:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L488
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 24
	sub t0, t0, t1
.L482:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L484
	add t3, t0, -8
	ld t2, 0(t3)
	add t2, t2, -1
	sd t2, 0(t3)
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -48
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L482
.L484:
	mv t0, t2
.L485:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L487
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L485
.L487:
	add t0, t0, 32
	j .L480
.L488:
	add t0, t0, -24
.L489:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L491
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L489
.L491:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t0, t0, t1
	j .L476
.L492:
	add t0, t0, 72
.L493:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L498
	add t0, t0, 32
.L495:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L497
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -288
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L495
.L497:
	add t0, t0, 40
	j .L493
.L498:
	add t0, t0, -72
.L499:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L501
	add t0, t0, -72
	j .L499
.L501:
	add t0, t0, 72
.L502:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L507
	add t0, t0, 24
.L504:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L506
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -288
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L504
.L506:
	add t0, t0, 48
	j .L502
.L507:
	add t0, t0, -72
.L508:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L510
	add t0, t0, -72
	j .L508
.L510:
	add t0, t0, 72
	ld t1, 0(t0)
	add t2, t1, 8
	sd t2, 0(t0)
	add t1, t1, 15
	sd t1, 0(t0)
.L511:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L518
.L512:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L514
	add t0, t0, 72
	j .L512
.L514:
	add t2, t0, -72
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 144
	sub t0, t0, t1
.L515:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L517
	add t0, t0, -72
	j .L515
.L517:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, -1
	sd t1, 0(t0)
	j .L511
.L518:
	add t1, t1, 1
	sd t1, 0(t0)
.L519:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L527
	add t0, t0, 64
.L521:
	ld t1, 0(t0)
	add t2, t0, -56
	sext.w t3, t1
	beqz t3, .L523
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L521
.L523:
	mv t0, t2
.L524:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L526
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L524
.L526:
	add t0, t0, 64
	j .L519
.L527:
	add t0, t0, -72
.L528:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L530
	add t0, t0, -72
	j .L528
.L530:
	add t0, t0, 72
.L531:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L535
.L532:
	add t1, t0, 48
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L534
	add t1, t1, -1
	add t2, t0, 48
	sd t1, 0(t2)
	j .L532
.L534:
	add t0, t0, 72
	j .L531
.L535:
	add t0, t0, -72
.L536:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L538
	add t0, t0, -72
	j .L536
.L538:
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 40
.L539:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L541
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 40
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L539
.L541:
	add t0, t0, 8
.L542:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L550
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, -48
.L544:
	ld t1, 0(t0)
	add t2, t0, 40
	sext.w t3, t1
	beqz t3, .L546
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 2
	sd t1, 0(t2)
	j .L544
.L546:
	mv t0, t2
.L547:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L549
	add t1, t1, -1
	sd t1, 0(t0)
	li t1, 40
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L547
.L549:
	add t3, t0, -8
	ld t2, 0(t3)
	add t2, t2, -1
	sd t2, 0(t3)
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 8
	j .L542
.L550:
	add t0, t0, -8
.L551:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L553
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L551
.L553:
	add t0, t0, -40
.L554:
	ld t1, 0(t0)
	sext.w t2, t1
	bnez t2, .L1445
.L555:
	add t2, t0, 48
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L557
	add t2, t2, -1
	add t3, t0, 48
	sd t2, 0(t3)
	j .L555
.L557:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 32
.L558:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L560
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	j .L558
.L560:
	mv t4, t2
	mv t2, t1
	mv t1, t0
	mv t0, t4
	add t2, t2, 1
	sd t2, 0(t1)
.L561:
	ld t1, 0(t0)
	add t2, t0, 32
	sext.w t3, t1
	beqz t3, .L690
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 72
.L563:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L612
	add t0, t0, 16
.L565:
	ld t1, 0(t0)
	add t2, t0, -16
	sext.w t3, t1
	beqz t3, .L567
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	j .L565
.L567:
	mv t6, t2
	mv t2, t1
	mv t1, t6
	add t2, t2, 1
	sd t2, 0(t0)
.L568:
	ld t2, 0(t1)
	add t0, t1, 24
	sext.w t3, t2
	beqz t3, .L584
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 16
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
.L570:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L572
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L570
.L572:
	mv t0, t2
.L573:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L583
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L575:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L582
.L576:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L578
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L576
.L578:
	add t1, t1, 1
	add t2, t0, 24
	sd t1, 0(t2)
	add t0, t0, 72
.L579:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L581
	add t0, t0, 72
	j .L579
.L581:
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L573
.L582:
	add t0, t0, -72
	j .L575
.L583:
	mv t1, t0
	j .L568
.L584:
	add t2, t2, 1
	sd t2, 0(t1)
.L585:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L587
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -24
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	j .L585
.L587:
	mv t4, t2
	mv t2, t1
	mv t1, t0
	mv t0, t4
	add t2, t2, 1
	sd t2, 0(t1)
.L588:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L605
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 16
.L590:
	ld t1, 0(t0)
	add t2, t0, -16
	sext.w t3, t1
	beqz t3, .L592
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L590
.L592:
	mv t0, t2
.L593:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L588
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L595:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L604
.L596:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L598
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L596
.L598:
	add t1, t1, 1
	add t2, t0, 32
	sd t1, 0(t2)
	add t0, t0, 72
.L599:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L603
.L600:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L602
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L600
.L602:
	add t1, t1, 1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L593
.L603:
	add t0, t0, 72
	j .L599
.L604:
	li t1, 72
	sub t0, t0, t1
	j .L595
.L605:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 8
.L606:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L611
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, -8
.L608:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L610
	add t0, t0, 72
	j .L608
.L610:
	add t0, t0, -64
	j .L606
.L611:
	add t0, t0, 64
	j .L563
.L612:
	add t0, t0, -72
.L613:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L615
	add t0, t0, -72
	j .L613
.L615:
	add t0, t0, 32
.L616:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L618
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L616
.L618:
	mv t0, t2
.L619:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L652
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
.L621:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L629
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 24
.L623:
	ld t1, 0(t0)
	add t2, t0, -16
	sext.w t3, t1
	beqz t3, .L625
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	j .L623
.L625:
	mv t0, t2
.L626:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L628
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L626
.L628:
	add t0, t0, 64
	j .L621
.L629:
	li t1, 64
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L630:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L633
.L631:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L619
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L631
.L633:
	add t0, t0, 8
.L634:
	ld t2, 0(t0)
	add t1, t0, 8
	sext.w t3, t2
	bnez t3, .L643
.L635:
	ld t2, 0(t1)
	add t0, t1, 8
	sext.w t3, t2
	bnez t3, .L639
.L636:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L638
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L636
.L638:
	li t1, 96
	sub t0, t0, t1
	j .L630
.L639:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L640:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L642
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 88
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L640
.L642:
	add t0, t0, -8
	mv t1, t0
	j .L635
.L643:
	add t2, t2, -1
	sd t2, 0(t0)
	add t2, t0, 40
	ld t0, 0(t2)
	add t0, t0, 1
	sd t0, 0(t2)
.L644:
	ld t2, 0(t1)
	add t0, t1, 8
	sext.w t3, t2
	bnez t3, .L648
.L645:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L647
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 88
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L645
.L647:
	add t0, t0, -16
	j .L634
.L648:
	add t2, t2, -1
	sd t2, 0(t1)
	add t3, t1, 32
	ld t2, 0(t3)
	add t2, t2, -1
	sd t2, 0(t3)
	li t2, 80
	sub t2, t1, t2
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L649:
	ld t1, 0(t0)
	sext.w t2, t1
	bnez t2, .L651
	add t0, t0, -8
	mv t1, t0
	j .L644
.L651:
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L649
.L652:
	add t0, t0, 24
.L653:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L655
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L653
.L655:
	mv t0, t2
.L656:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L561
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
.L658:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L666
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 16
.L660:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L662
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	j .L660
.L662:
	mv t0, t2
.L663:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L665
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L663
.L665:
	add t0, t0, 64
	j .L658
.L666:
	li t1, 64
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L667:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L689
	add t1, t0, 8
.L669:
	ld t2, 0(t1)
	add t0, t1, 16
	sext.w t3, t2
	bnez t3, .L679
.L670:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L675
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L672:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L674
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 80
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L672
.L674:
	add t0, t0, 8
	j .L670
.L675:
	add t0, t0, -8
.L676:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L678
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L676
.L678:
	add t0, t0, -88
	j .L667
.L679:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L680:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L685
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 88
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L682:
	ld t1, 0(t0)
	sext.w t2, t1
	bnez t2, .L684
	add t0, t0, 8
	j .L680
.L684:
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L682
.L685:
	add t0, t0, -8
.L686:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L688
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 80
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L686
.L688:
	add t0, t0, -8
	mv t1, t0
	j .L669
.L689:
	add t2, t0, 48
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L656
.L690:
	mv t0, t2
.L691:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L693
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L691
.L693:
	mv t1, t2
.L694:
	ld t2, 0(t1)
	add t0, t1, 72
	sext.w t3, t2
	beqz t3, .L720
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L696:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L698
	add t0, t0, 72
	j .L696
.L698:
	add t0, t0, -72
.L699:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L719
	add t0, t0, 8
.L701:
	ld t2, 0(t0)
	add t1, t0, 8
	sext.w t3, t2
	bnez t3, .L710
.L702:
	ld t2, 0(t1)
	add t0, t1, 8
	sext.w t3, t2
	bnez t3, .L706
.L703:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L705
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L703
.L705:
	li t1, 96
	sub t0, t0, t1
	j .L699
.L706:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L707:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L709
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 88
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L707
.L709:
	add t0, t0, -8
	mv t1, t0
	j .L702
.L710:
	add t2, t2, -1
	sd t2, 0(t0)
	add t2, t0, 40
	ld t0, 0(t2)
	add t0, t0, 1
	sd t0, 0(t2)
.L711:
	ld t2, 0(t1)
	add t0, t1, 8
	sext.w t3, t2
	bnez t3, .L715
.L712:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L714
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 88
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L712
.L714:
	add t0, t0, -16
	j .L701
.L715:
	add t2, t2, -1
	sd t2, 0(t1)
	add t3, t1, 32
	ld t2, 0(t3)
	add t2, t2, -1
	sd t2, 0(t3)
	li t2, 80
	sub t2, t1, t2
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L716:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L718
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L716
.L718:
	add t0, t0, -8
	mv t1, t0
	j .L711
.L719:
	mv t1, t0
	j .L694
.L720:
	mv t6, t0
	mv t0, t1
	mv t1, t6
.L721:
	add t2, t0, 8
	ld t2, 0(t2)
	sext.w t3, t2
	bnez t3, .L1444
.L722:
	add t2, t0, 24
	ld t2, 0(t2)
	sext.w t3, t2
	bnez t3, .L1443
.L723:
	add t2, t0, 32
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L725
	add t2, t2, -1
	add t3, t0, 32
	sd t2, 0(t3)
	j .L723
.L725:
	mv t0, t1
.L726:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L732
.L727:
	add t1, t0, 16
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L731
.L728:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L730
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L728
.L730:
	add t0, t0, 72
	j .L726
.L731:
	add t1, t1, -1
	add t2, t0, 16
	sd t1, 0(t2)
	j .L727
.L732:
	add t0, t0, -72
.L733:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L735
	add t0, t0, -72
	j .L733
.L735:
	add t0, t0, 72
.L736:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L744
	add t0, t0, 40
.L738:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L740
	add t1, t1, -1
	sd t1, 0(t0)
	li t1, 32
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L738
.L740:
	add t0, t0, -32
.L741:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L743
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L741
.L743:
	add t0, t0, 64
	j .L736
.L744:
	add t0, t0, -72
.L745:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L747
	add t0, t0, -72
	j .L745
.L747:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, 15
	sd t1, 0(t0)
.L748:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L772
.L749:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 72
	sext.w t3, t2
	bnez t3, .L749
	mv t0, t1
	add t1, t2, 1
	sd t1, 0(t0)
.L751:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L771
.L752:
	add t1, t0, 16
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L770
.L753:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L769
.L754:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L768
.L755:
	add t1, t0, 40
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L767
.L756:
	add t1, t0, 48
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L766
.L757:
	add t1, t0, 56
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L765
.L758:
	add t1, t0, 64
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L764
.L759:
	add t1, t0, 72
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L763
.L760:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L762
	add t0, t0, -72
	j .L760
.L762:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, -1
	sd t1, 0(t0)
	j .L748
.L763:
	add t1, t1, -1
	add t2, t0, 72
	sd t1, 0(t2)
	j .L759
.L764:
	add t1, t1, -1
	add t2, t0, 64
	sd t1, 0(t2)
	j .L758
.L765:
	add t1, t1, -1
	add t2, t0, 56
	sd t1, 0(t2)
	j .L757
.L766:
	add t1, t1, -1
	add t2, t0, 48
	sd t1, 0(t2)
	j .L756
.L767:
	add t1, t1, -1
	add t2, t0, 40
	sd t1, 0(t2)
	j .L755
.L768:
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L754
.L769:
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L753
.L770:
	add t1, t1, -1
	add t2, t0, 16
	sd t1, 0(t2)
	j .L752
.L771:
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L751
.L772:
	add t1, t1, 1
	sd t1, 0(t0)
.L773:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L775
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
	j .L773
.L775:
	add t0, t0, -72
.L776:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L778
	add t0, t0, -72
	j .L776
.L778:
	add t0, t0, 72
.L779:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L808
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 40
.L781:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L783
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L781
.L783:
	mv t0, t2
.L784:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L797
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L786:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L794
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 16
.L788:
	ld t1, 0(t0)
	add t2, t0, -16
	sext.w t3, t1
	beqz t3, .L790
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L788
.L790:
	mv t0, t2
.L791:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L793
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L791
.L793:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 72
	j .L786
.L794:
	add t0, t0, -64
.L795:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L784
	add t0, t0, -72
	j .L795
.L797:
	add t0, t0, 72
.L798:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L800
	add t0, t0, 72
	j .L798
.L800:
	li t1, 72
	sub t0, t0, t1
.L801:
	ld t1, 0(t0)
	add t0, t0, 8
	sext.w t1, t1
	beqz t1, .L805
.L802:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L804
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L802
.L804:
	add t0, t0, -80
	j .L801
.L805:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L807
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L805
.L807:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 56
	j .L779
.L808:
	add t0, t0, -72
.L809:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L825
.L810:
	add t2, t0, 8
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L812
	add t2, t2, -1
	add t3, t0, 8
	sd t2, 0(t3)
	j .L810
.L812:
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 24
.L813:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L821
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 16
	sub t0, t0, t1
.L815:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L817
	add t3, t0, -8
	ld t2, 0(t3)
	add t2, t2, -1
	sd t2, 0(t3)
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L815
.L817:
	mv t0, t2
.L818:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L820
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L818
.L820:
	add t0, t0, 24
	j .L813
.L821:
	add t0, t0, -16
.L822:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L824
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L822
.L824:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t0, t0, t1
	j .L809
.L825:
	add t0, t0, 72
.L826:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L831
	add t0, t0, 24
.L828:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L830
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -288
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L828
.L830:
	add t0, t0, 48
	j .L826
.L831:
	add t0, t0, -72
.L832:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1442
.L833:
	add t1, t0, 40
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L835
	add t1, t1, -1
	add t2, t0, 40
	sd t1, 0(t2)
	j .L833
.L835:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, 15
	sd t1, 0(t0)
.L836:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L843
.L837:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L839
	add t0, t0, 72
	j .L837
.L839:
	add t2, t0, -72
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 144
	sub t0, t0, t1
.L840:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L842
	add t0, t0, -72
	j .L840
.L842:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, -1
	sd t1, 0(t0)
	j .L836
.L843:
	add t1, t1, 1
	sd t1, 0(t0)
.L844:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L893
	add t0, t0, 24
.L846:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L848
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -24
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	j .L846
.L848:
	mv t6, t2
	mv t2, t1
	mv t1, t6
	add t2, t2, 1
	sd t2, 0(t0)
.L849:
	ld t2, 0(t1)
	add t0, t1, 32
	sext.w t3, t2
	beqz t3, .L865
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 24
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
.L851:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L853
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L851
.L853:
	mv t0, t2
.L854:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L864
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L856:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L863
.L857:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L859
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L857
.L859:
	add t1, t1, 1
	add t2, t0, 32
	sd t1, 0(t2)
	add t0, t0, 72
.L860:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L862
	add t0, t0, 72
	j .L860
.L862:
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L854
.L863:
	add t0, t0, -72
	j .L856
.L864:
	mv t1, t0
	j .L849
.L865:
	add t2, t2, 1
	sd t2, 0(t1)
.L866:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L868
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	j .L866
.L868:
	mv t4, t2
	mv t2, t1
	mv t1, t0
	mv t0, t4
	add t2, t2, 1
	sd t2, 0(t1)
.L869:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L886
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 24
.L871:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L873
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L871
.L873:
	mv t0, t2
.L874:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L869
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L876:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L885
.L877:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L879
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L877
.L879:
	add t1, t1, 1
	add t2, t0, 24
	sd t1, 0(t2)
	add t0, t0, 72
.L880:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L884
.L881:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L883
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L881
.L883:
	add t1, t1, 1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L874
.L884:
	add t0, t0, 72
	j .L880
.L885:
	add t0, t0, -72
	j .L876
.L886:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 8
.L887:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L892
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, -8
.L889:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L891
	add t0, t0, 72
	j .L889
.L891:
	add t0, t0, -64
	j .L887
.L892:
	add t0, t0, 64
	j .L844
.L893:
	add t0, t0, -72
.L894:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L896
	add t0, t0, -72
	j .L894
.L896:
	add t0, t0, 24
.L897:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L899
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L897
.L899:
	mv t0, t2
.L900:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L931
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
.L902:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L910
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 32
.L904:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L906
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -24
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	j .L904
.L906:
	mv t0, t2
.L907:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L909
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L907
.L909:
	add t0, t0, 64
	j .L902
.L910:
	add t2, t0, -64
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L911:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L900
	add t0, t0, 8
.L913:
	ld t2, 0(t0)
	add t1, t0, 16
	sext.w t3, t2
	bnez t3, .L922
.L914:
	ld t2, 0(t1)
	add t0, t1, 8
	sext.w t3, t2
	bnez t3, .L918
.L915:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L917
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L915
.L917:
	add t0, t0, -104
	j .L911
.L918:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L919:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L921
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 96
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L919
.L921:
	add t0, t0, -8
	mv t1, t0
	j .L914
.L922:
	add t2, t2, -1
	sd t2, 0(t0)
	add t2, t0, 8
	ld t0, 0(t2)
	add t0, t0, 1
	sd t0, 0(t2)
.L923:
	ld t2, 0(t1)
	add t0, t1, 8
	sext.w t3, t2
	bnez t3, .L927
.L924:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L926
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 96
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L924
.L926:
	add t0, t0, -24
	j .L913
.L927:
	add t2, t2, -1
	sd t2, 0(t1)
	add t3, t1, -8
	ld t2, 0(t3)
	add t2, t2, -1
	sd t2, 0(t3)
	li t2, 88
	sub t2, t1, t2
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L928:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L930
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L928
.L930:
	add t0, t0, -8
	mv t1, t0
	j .L923
.L931:
	add t0, t0, 32
.L932:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L934
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L932
.L934:
	mv t1, t2
.L935:
	ld t2, 0(t1)
	add t0, t1, 72
	sext.w t3, t2
	bnez t3, .L1409
.L936:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L944
.L937:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L943
.L938:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L942
.L939:
	add t1, t0, 40
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L941
	add t1, t1, -1
	add t2, t0, 40
	sd t1, 0(t2)
	j .L939
.L941:
	add t0, t0, 72
	j .L936
.L942:
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L938
.L943:
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L937
.L944:
	add t0, t0, -72
.L945:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1408
.L946:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1407
.L947:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L949
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L947
.L949:
	add t0, t0, 72
.L950:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L958
	add t0, t0, 56
.L952:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L954
	add t1, t1, -1
	sd t1, 0(t0)
	li t1, 48
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L952
.L954:
	add t0, t0, -48
.L955:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L957
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 48
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L955
.L957:
	add t0, t0, 64
	j .L950
.L958:
	add t0, t0, -72
.L959:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L961
	add t0, t0, -72
	j .L959
.L961:
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 40
.L962:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L964
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 40
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L962
.L964:
	add t0, t0, 16
.L965:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L973
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, -56
.L967:
	ld t1, 0(t0)
	add t2, t0, 40
	sext.w t3, t1
	beqz t3, .L969
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 2
	sd t1, 0(t2)
	j .L967
.L969:
	mv t0, t2
.L970:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L972
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L970
.L972:
	add t3, t0, -8
	ld t2, 0(t3)
	add t2, t2, -1
	sd t2, 0(t3)
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 16
	j .L965
.L973:
	add t0, t0, -16
.L974:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L976
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L974
.L976:
	add t0, t0, -40
.L977:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L979
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L977
.L979:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 32
.L980:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L982
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	j .L980
.L982:
	mv t4, t2
	mv t2, t1
	mv t1, t0
	mv t0, t4
	add t2, t2, 1
	sd t2, 0(t1)
.L983:
	ld t1, 0(t0)
	add t2, t0, 32
	sext.w t3, t1
	beqz t3, .L1119
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 72
.L985:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1034
	add t0, t0, 24
.L987:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L989
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -24
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	j .L987
.L989:
	mv t6, t2
	mv t2, t1
	mv t1, t6
	add t2, t2, 1
	sd t2, 0(t0)
.L990:
	ld t2, 0(t1)
	add t0, t1, 16
	sext.w t3, t2
	beqz t3, .L1006
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 24
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
.L992:
	ld t1, 0(t0)
	add t2, t0, -16
	sext.w t3, t1
	beqz t3, .L994
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L992
.L994:
	mv t0, t2
.L995:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1005
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, -72
.L997:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1004
.L998:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1000
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L998
.L1000:
	add t1, t1, 1
	add t2, t0, 32
	sd t1, 0(t2)
	add t0, t0, 72
.L1001:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1003
	add t0, t0, 72
	j .L1001
.L1003:
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L995
.L1004:
	add t0, t0, -72
	j .L997
.L1005:
	mv t1, t0
	j .L990
.L1006:
	add t2, t2, 1
	sd t2, 0(t1)
.L1007:
	ld t1, 0(t0)
	add t2, t0, -16
	sext.w t3, t1
	beqz t3, .L1009
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	j .L1007
.L1009:
	mv t4, t2
	mv t2, t1
	mv t1, t0
	mv t0, t4
	add t2, t2, 1
	sd t2, 0(t1)
.L1010:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1027
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 24
.L1012:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1014
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1012
.L1014:
	li t1, 24
	sub t0, t0, t1
.L1015:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1010
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1017:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1026
.L1018:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1020
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L1018
.L1020:
	add t1, t1, 1
	add t2, t0, 24
	sd t1, 0(t2)
	add t0, t0, 72
.L1021:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1025
.L1022:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1024
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L1022
.L1024:
	add t1, t1, 1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L1015
.L1025:
	add t0, t0, 72
	j .L1021
.L1026:
	add t0, t0, -72
	j .L1017
.L1027:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 8
.L1028:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1033
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, -8
.L1030:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1032
	add t0, t0, 72
	j .L1030
.L1032:
	li t1, 64
	sub t0, t0, t1
	j .L1028
.L1033:
	add t0, t0, 64
	j .L985
.L1034:
	add t0, t0, -72
.L1035:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1037
	add t0, t0, -72
	j .L1035
.L1037:
	add t0, t0, 24
.L1038:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L1040
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1038
.L1040:
	mv t0, t2
.L1041:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1082
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
.L1043:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1051
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 16
.L1045:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L1047
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	j .L1045
.L1047:
	mv t0, t2
.L1048:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1050
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1048
.L1050:
	add t0, t0, 64
	j .L1043
.L1051:
	add t2, t0, -64
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1052:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1061
.L1053:
	add t1, t0, 40
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1055
	add t1, t1, -1
	add t2, t0, 40
	sd t1, 0(t2)
	j .L1053
.L1055:
	add t0, t0, 56
.L1056:
	ld t1, 0(t0)
	add t2, t0, -56
	sext.w t3, t1
	beqz t3, .L1058
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1056
.L1058:
	mv t0, t2
.L1059:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1041
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1059
.L1061:
	add t1, t0, 8
.L1062:
	ld t2, 0(t1)
	add t0, t1, 16
	sext.w t3, t2
	bnez t3, .L1072
.L1063:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1068
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L1065:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1067
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 80
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1065
.L1067:
	add t0, t0, 8
	j .L1063
.L1068:
	add t0, t0, -8
.L1069:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1071
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1069
.L1071:
	add t0, t0, -88
	j .L1052
.L1072:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1073:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1078
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 88
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L1075:
	ld t1, 0(t0)
	sext.w t2, t1
	bnez t2, .L1077
	add t0, t0, 8
	j .L1073
.L1077:
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1075
.L1078:
	add t0, t0, -8
.L1079:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1081
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 80
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1079
.L1081:
	add t0, t0, -8
	mv t1, t0
	j .L1062
.L1082:
	add t0, t0, 32
.L1083:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L1085
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1083
.L1085:
	mv t0, t2
.L1086:
	ld t1, 0(t0)
	sext.w t2, t1
	bnez t2, .L1089
.L1087:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L983
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L1087
.L1089:
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
.L1090:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1098
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 24
.L1092:
	ld t1, 0(t0)
	add t2, t0, -16
	sext.w t3, t1
	beqz t3, .L1094
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	j .L1092
.L1094:
	mv t0, t2
.L1095:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1097
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1095
.L1097:
	add t0, t0, 64
	j .L1090
.L1098:
	add t2, t0, -64
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1099:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1086
	add t0, t0, 8
.L1101:
	ld t2, 0(t0)
	add t1, t0, 8
	sext.w t3, t2
	bnez t3, .L1110
.L1102:
	ld t2, 0(t1)
	add t0, t1, 8
	sext.w t3, t2
	bnez t3, .L1106
.L1103:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1105
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1103
.L1105:
	add t0, t0, -96
	j .L1099
.L1106:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1107:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1109
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 88
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1107
.L1109:
	add t0, t0, -8
	mv t1, t0
	j .L1102
.L1110:
	add t2, t2, -1
	sd t2, 0(t0)
	add t2, t0, 32
	ld t0, 0(t2)
	add t0, t0, 1
	sd t0, 0(t2)
.L1111:
	ld t2, 0(t1)
	add t0, t1, 8
	sext.w t3, t2
	bnez t3, .L1115
.L1112:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1114
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 88
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1112
.L1114:
	add t0, t0, -16
	j .L1101
.L1115:
	add t2, t2, -1
	sd t2, 0(t1)
	add t3, t1, 24
	ld t2, 0(t3)
	add t2, t2, -1
	sd t2, 0(t3)
	li t2, 80
	sub t2, t1, t2
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1116:
	ld t1, 0(t0)
	sext.w t2, t1
	bnez t2, .L1118
	add t0, t0, -8
	mv t1, t0
	j .L1111
.L1118:
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1116
.L1119:
	mv t0, t2
.L1120:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L1122
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1120
.L1122:
	mv t0, t2
.L1123:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1157
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1125:
	add t1, t0, 40
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1127
	add t1, t1, -1
	add t2, t0, 40
	sd t1, 0(t2)
	j .L1125
.L1127:
	add t0, t0, 56
.L1128:
	ld t1, 0(t0)
	add t2, t0, -56
	sext.w t3, t1
	beqz t3, .L1130
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1128
.L1130:
	mv t0, t2
.L1131:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1133
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1131
.L1133:
	add t0, t0, 72
.L1134:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1136
	add t0, t0, 72
	j .L1134
.L1136:
	add t0, t0, -72
.L1137:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1123
	add t0, t0, 8
.L1139:
	ld t2, 0(t0)
	add t1, t0, 8
	sext.w t3, t2
	bnez t3, .L1148
.L1140:
	ld t2, 0(t1)
	add t0, t1, 8
	sext.w t3, t2
	bnez t3, .L1144
.L1141:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1143
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1141
.L1143:
	li t1, 96
	sub t0, t0, t1
	j .L1137
.L1144:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1145:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1147
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 88
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1145
.L1147:
	add t0, t0, -8
	mv t1, t0
	j .L1140
.L1148:
	add t2, t2, -1
	sd t2, 0(t0)
	add t2, t0, 32
	ld t0, 0(t2)
	add t0, t0, 1
	sd t0, 0(t2)
.L1149:
	ld t2, 0(t1)
	add t0, t1, 8
	sext.w t3, t2
	bnez t3, .L1153
.L1150:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1152
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 88
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1150
.L1152:
	add t0, t0, -16
	j .L1139
.L1153:
	add t2, t2, -1
	sd t2, 0(t1)
	add t3, t1, 24
	ld t2, 0(t3)
	add t2, t2, -1
	sd t2, 0(t3)
	li t2, 80
	sub t2, t1, t2
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1154:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1156
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1154
.L1156:
	add t0, t0, -8
	mv t1, t0
	j .L1149
.L1157:
	add t0, t0, 72
.L1158:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1164
.L1159:
	add t1, t0, 16
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1163
.L1160:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1162
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L1160
.L1162:
	add t0, t0, 72
	j .L1158
.L1163:
	add t1, t1, -1
	add t2, t0, 16
	sd t1, 0(t2)
	j .L1159
.L1164:
	add t0, t0, -72
.L1165:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1406
.L1166:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1405
.L1167:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1169
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L1167
.L1169:
	add t0, t0, 72
.L1170:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1178
	add t0, t0, 40
.L1172:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L1174
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1172
.L1174:
	mv t0, t2
.L1175:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1177
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1175
.L1177:
	add t0, t0, 64
	j .L1170
.L1178:
	add t0, t0, -72
.L1179:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1181
	add t0, t0, -72
	j .L1179
.L1181:
	add t0, t0, 72
.L1182:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1190
	add t0, t0, 48
.L1184:
	ld t1, 0(t0)
	add t2, t0, -40
	sext.w t3, t1
	beqz t3, .L1186
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1184
.L1186:
	mv t0, t2
.L1187:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1189
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1187
.L1189:
	add t0, t0, 64
	j .L1182
.L1190:
	add t0, t0, -72
.L1191:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1193
	add t0, t0, -72
	j .L1191
.L1193:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, 15
	sd t1, 0(t0)
.L1194:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1218
.L1195:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 72
	sext.w t3, t2
	bnez t3, .L1195
	mv t0, t1
	add t1, t2, 1
	sd t1, 0(t0)
.L1197:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1217
.L1198:
	add t1, t0, 16
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1216
.L1199:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1215
.L1200:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1214
.L1201:
	add t1, t0, 40
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1213
.L1202:
	add t1, t0, 48
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1212
.L1203:
	add t1, t0, 56
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1211
.L1204:
	add t1, t0, 64
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1210
.L1205:
	add t1, t0, 72
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1209
.L1206:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1208
	add t0, t0, -72
	j .L1206
.L1208:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, -1
	sd t1, 0(t0)
	j .L1194
.L1209:
	add t1, t1, -1
	add t2, t0, 72
	sd t1, 0(t2)
	j .L1205
.L1210:
	add t1, t1, -1
	add t2, t0, 64
	sd t1, 0(t2)
	j .L1204
.L1211:
	add t1, t1, -1
	add t2, t0, 56
	sd t1, 0(t2)
	j .L1203
.L1212:
	add t1, t1, -1
	add t2, t0, 48
	sd t1, 0(t2)
	j .L1202
.L1213:
	add t1, t1, -1
	add t2, t0, 40
	sd t1, 0(t2)
	j .L1201
.L1214:
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L1200
.L1215:
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L1199
.L1216:
	add t1, t1, -1
	add t2, t0, 16
	sd t1, 0(t2)
	j .L1198
.L1217:
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L1197
.L1218:
	add t1, t1, 1
	sd t1, 0(t0)
.L1219:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1221
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
	j .L1219
.L1221:
	add t0, t0, -72
.L1222:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1224
	add t0, t0, -72
	j .L1222
.L1224:
	add t0, t0, 72
.L1225:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1254
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 40
.L1227:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L1229
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1227
.L1229:
	mv t0, t2
.L1230:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1243
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L1232:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1240
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 16
.L1234:
	ld t1, 0(t0)
	add t2, t0, -16
	sext.w t3, t1
	beqz t3, .L1236
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1234
.L1236:
	mv t0, t2
.L1237:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1239
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1237
.L1239:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 72
	j .L1232
.L1240:
	add t0, t0, -64
.L1241:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1230
	add t0, t0, -72
	j .L1241
.L1243:
	add t0, t0, 72
.L1244:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1246
	add t0, t0, 72
	j .L1244
.L1246:
	add t0, t0, -72
.L1247:
	ld t1, 0(t0)
	add t0, t0, 8
	sext.w t1, t1
	beqz t1, .L1251
.L1248:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1250
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1248
.L1250:
	add t0, t0, -80
	j .L1247
.L1251:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1253
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1251
.L1253:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 56
	j .L1225
.L1254:
	add t0, t0, -72
.L1255:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1271
.L1256:
	add t2, t0, 8
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L1258
	add t2, t2, -1
	add t3, t0, 8
	sd t2, 0(t3)
	j .L1256
.L1258:
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 32
.L1259:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1267
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 24
	sub t0, t0, t1
.L1261:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L1263
	add t3, t0, -8
	ld t2, 0(t3)
	add t2, t2, -1
	sd t2, 0(t3)
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -48
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1261
.L1263:
	mv t0, t2
.L1264:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1266
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1264
.L1266:
	add t0, t0, 32
	j .L1259
.L1267:
	add t0, t0, -24
.L1268:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1270
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1268
.L1270:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t0, t0, t1
	j .L1255
.L1271:
	add t0, t0, 72
.L1272:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1274
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
	j .L1272
.L1274:
	add t0, t0, -72
.L1275:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1277
	add t0, t0, -72
	j .L1275
.L1277:
	add t0, t0, 72
.L1278:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1307
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 48
.L1280:
	ld t1, 0(t0)
	add t2, t0, -40
	sext.w t3, t1
	beqz t3, .L1282
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1280
.L1282:
	mv t0, t2
.L1283:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1296
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L1285:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1293
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 24
.L1287:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L1289
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1287
.L1289:
	mv t0, t2
.L1290:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1292
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1290
.L1292:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 72
	j .L1285
.L1293:
	add t0, t0, -64
.L1294:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1283
	add t0, t0, -72
	j .L1294
.L1296:
	add t0, t0, 72
.L1297:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1299
	add t0, t0, 72
	j .L1297
.L1299:
	add t0, t0, -72
.L1300:
	ld t1, 0(t0)
	add t0, t0, 16
	sext.w t1, t1
	beqz t1, .L1304
.L1301:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1303
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1301
.L1303:
	add t0, t0, -88
	j .L1300
.L1304:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1306
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1304
.L1306:
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 48
	j .L1278
.L1307:
	add t0, t0, -72
.L1308:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1324
.L1309:
	add t2, t0, 8
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L1311
	add t2, t2, -1
	add t3, t0, 8
	sd t2, 0(t3)
	j .L1309
.L1311:
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 32
.L1312:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1320
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 24
	sub t0, t0, t1
.L1314:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L1316
	add t3, t0, -8
	ld t2, 0(t3)
	add t2, t2, -1
	sd t2, 0(t3)
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -48
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1314
.L1316:
	mv t0, t2
.L1317:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1319
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1317
.L1319:
	add t0, t0, 32
	j .L1312
.L1320:
	add t0, t0, -24
.L1321:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1323
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1321
.L1323:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t0, t0, t1
	j .L1308
.L1324:
	add t0, t0, 72
.L1325:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1330
	add t0, t0, 32
.L1327:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1329
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -288
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1327
.L1329:
	add t0, t0, 40
	j .L1325
.L1330:
	add t0, t0, -72
.L1331:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1333
	add t0, t0, -72
	j .L1331
.L1333:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, 15
	sd t1, 0(t0)
.L1334:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1341
.L1335:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1337
	add t0, t0, 72
	j .L1335
.L1337:
	add t2, t0, -72
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 144
	sub t0, t0, t1
.L1338:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1340
	add t0, t0, -72
	j .L1338
.L1340:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, -1
	sd t1, 0(t0)
	j .L1334
.L1341:
	add t1, t1, 1
	sd t1, 0(t0)
	add t2, t0, 168
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 144
.L1342:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1344
	add t0, t0, -72
	j .L1342
.L1344:
	add t0, t0, 72
.L1345:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1394
	add t0, t0, 24
.L1347:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L1349
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -24
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	j .L1347
.L1349:
	mv t6, t2
	mv t2, t1
	mv t1, t6
	add t2, t2, 1
	sd t2, 0(t0)
.L1350:
	ld t2, 0(t1)
	add t0, t1, 32
	sext.w t3, t2
	beqz t3, .L1366
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 24
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
.L1352:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L1354
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1352
.L1354:
	mv t0, t2
.L1355:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1365
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1357:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1364
.L1358:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1360
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L1358
.L1360:
	add t1, t1, 1
	add t2, t0, 32
	sd t1, 0(t2)
	add t0, t0, 72
.L1361:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1363
	add t0, t0, 72
	j .L1361
.L1363:
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1355
.L1364:
	add t0, t0, -72
	j .L1357
.L1365:
	mv t1, t0
	j .L1350
.L1366:
	add t2, t2, 1
	sd t2, 0(t1)
.L1367:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L1369
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	j .L1367
.L1369:
	mv t4, t2
	mv t2, t1
	mv t1, t0
	mv t0, t4
	add t2, t2, 1
	sd t2, 0(t1)
.L1370:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1387
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 24
.L1372:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L1374
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1372
.L1374:
	mv t0, t2
.L1375:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1370
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1377:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1386
.L1378:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1380
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L1378
.L1380:
	add t1, t1, 1
	add t2, t0, 24
	sd t1, 0(t2)
	add t0, t0, 72
.L1381:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1385
.L1382:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1384
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L1382
.L1384:
	add t1, t1, 1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L1375
.L1385:
	add t0, t0, 72
	j .L1381
.L1386:
	add t0, t0, -72
	j .L1377
.L1387:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 8
.L1388:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1393
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, -8
.L1390:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1392
	add t0, t0, 72
	j .L1390
.L1392:
	add t0, t0, -64
	j .L1388
.L1393:
	add t0, t0, 64
	j .L1345
.L1394:
	add t0, t0, -72
.L1395:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1397
	add t0, t0, -72
	j .L1395
.L1397:
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 32
.L1398:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L1400
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1398
.L1400:
	mv t0, t2
.L1401:
	ld t1, 0(t0)
	add t3, t0, 16
	sext.w t2, t1
	beqz t2, .L302
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1403:
	add t1, t0, 16
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1401
	add t1, t1, -1
	add t2, t0, 16
	sd t1, 0(t2)
	j .L1403
.L1405:
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L1166
.L1406:
	add t0, t0, -72
	j .L1165
.L1407:
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L946
.L1408:
	add t0, t0, -72
	j .L945
.L1409:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1410:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1418
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 24
.L1412:
	ld t1, 0(t0)
	add t2, t0, -16
	sext.w t3, t1
	beqz t3, .L1414
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	j .L1412
.L1414:
	mv t0, t2
.L1415:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1417
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1415
.L1417:
	add t0, t0, 64
	j .L1410
.L1418:
	add t2, t0, -64
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1419:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1441
	add t1, t0, 8
.L1421:
	ld t2, 0(t1)
	add t0, t1, 24
	sext.w t3, t2
	bnez t3, .L1431
.L1422:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1427
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L1424:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1426
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 88
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1424
.L1426:
	add t0, t0, 8
	j .L1422
.L1427:
	add t0, t0, -8
.L1428:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1430
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1428
.L1430:
	add t0, t0, -96
	j .L1419
.L1431:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1432:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1437
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 96
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L1434:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1436
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1434
.L1436:
	add t0, t0, 8
	j .L1432
.L1437:
	add t0, t0, -8
.L1438:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1440
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 88
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1438
.L1440:
	add t0, t0, -16
	mv t1, t0
	j .L1421
.L1441:
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	mv t1, t0
	j .L935
.L1442:
	add t0, t0, -72
	j .L832
.L1443:
	add t2, t2, -1
	add t3, t0, 24
	sd t2, 0(t3)
	j .L722
.L1444:
	add t2, t2, -1
	add t3, t0, 8
	sd t2, 0(t3)
	j .L721
.L1445:
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L554
.L1446:
	add t0, t0, -72
	j .L325
.L1447:
	add t1, t3, -16
	ld t0, 0(t1)
	add t0, t0, 1
	sd t0, 0(t1)
	add t0, t3, 16
.L1448:
	ld t1, 0(t0)
	add s1, t0, -32
	sext.w t2, t1
	beqz t2, .L1450
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	j .L1448
.L1450:
	add t1, t1, 1
	sd t1, 0(t0)
.L1451:
	ld t0, 0(s1)
	add s2, s1, 32
	sext.w t1, t0
	beqz t1, .L1453
	add t0, t0, -1
	sd t0, 0(s1)
	add t1, s1, 32
	ld t0, 0(t1)
	add t0, t0, -1
	sd t0, 0(t1)
	li t0, 16
	sub t0, s1, t0
	ld a0, 0(t0)
	call putchar
	j .L1451
.L1453:
	mv s1, s2
.L1454:
	ld t0, 0(s1)
	sext.w t1, t0
	bnez t1, .L1672
.L1455:
	add t1, s1, -24
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1671
.L1456:
	li t1, 16
	sub t1, s1, t1
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1670
.L1457:
	li t1, 8
	sub t1, s1, t1
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1669
.L1458:
	sext.w t1, t0
	bnez t1, .L1668
.L1459:
	add t0, s1, 8
	ld t0, 0(t0)
	sext.w t1, t0
	bnez t1, .L1667
.L1460:
	add t0, s1, 16
	ld t0, 0(t0)
	sext.w t1, t0
	beqz t1, .L1462
	add t0, t0, -1
	add t1, s1, 16
	sd t0, 0(t1)
	j .L1460
.L1462:
	add t0, s1, 40
.L1463:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1477
.L1464:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1476
.L1465:
	add t1, t0, 16
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1475
.L1466:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1474
.L1467:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1473
.L1468:
	add t1, t0, 40
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1472
.L1469:
	add t1, t0, 48
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1471
	add t1, t1, -1
	add t2, t0, 48
	sd t1, 0(t2)
	j .L1469
.L1471:
	add t0, t0, 72
	j .L1463
.L1472:
	add t1, t1, -1
	add t2, t0, 40
	sd t1, 0(t2)
	j .L1468
.L1473:
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L1467
.L1474:
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L1466
.L1475:
	add t1, t1, -1
	add t2, t0, 16
	sd t1, 0(t2)
	j .L1465
.L1476:
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L1464
.L1477:
	add t0, t0, -72
.L1478:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1480
	add t0, t0, -72
	j .L1478
.L1480:
	add t0, t0, 72
.L1481:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1485
.L1482:
	add t1, t0, 40
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1484
	add t1, t1, -1
	add t2, t0, 40
	sd t1, 0(t2)
	j .L1482
.L1484:
	add t0, t0, 72
	j .L1481
.L1485:
	add t0, t0, -72
.L1486:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1488
	add t0, t0, -72
	j .L1486
.L1488:
	add t0, t0, 8
	ld t1, 0(t0)
	add t1, t1, 11
	sd t1, 0(t0)
.L1489:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1494
	add t1, t1, -1
	sd t1, 0(t0)
.L1491:
	ld t1, 0(t0)
	add t2, t0, 72
	sext.w t3, t1
	beqz t3, .L1493
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1491
.L1493:
	mv t0, t2
	j .L1489
.L1494:
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t2, t0, 104
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L1495:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1497
	add t0, t0, -72
	j .L1495
.L1497:
	add t0, t0, 56
.L1498:
	ld t1, 0(t0)
	add t2, t0, -56
	sext.w t3, t1
	beqz t3, .L1500
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1498
.L1500:
	mv t0, t2
.L1501:
	ld t1, 0(t0)
	add t2, t0, 56
	sext.w t3, t1
	beqz t3, .L1522
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1503:
	sext.w t2, t1
	beqz t2, .L1505
	add t1, t1, -1
	add t2, t0, 56
	sd t1, 0(t2)
	j .L1503
.L1505:
	add t0, t0, 72
.L1506:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1508
	add t0, t0, 72
	j .L1506
.L1508:
	li t1, 72
	sub t0, t0, t1
.L1509:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1501
	add t0, t0, 56
.L1511:
	ld t1, 0(t0)
	add t2, t0, -48
	sext.w t3, t1
	beqz t3, .L1513
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -48
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1511
.L1513:
	mv t0, t2
.L1514:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1521
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 48
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L1516:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1520
.L1517:
	add t1, t0, 56
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1519
	add t1, t1, -1
	add t2, t0, 56
	sd t1, 0(t2)
	j .L1517
.L1519:
	add t1, t1, 1
	add t2, t0, 56
	sd t1, 0(t2)
	add t0, t0, 80
	j .L1514
.L1520:
	add t0, t0, -72
	j .L1516
.L1521:
	li t1, 80
	sub t0, t0, t1
	j .L1509
.L1522:
	mv t0, t2
.L1523:
	ld t1, 0(t0)
	add t2, t0, -56
	sext.w t3, t1
	beqz t3, .L1525
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1523
.L1525:
	mv t1, t2
.L1526:
	ld t0, 0(t1)
	add t2, t1, 56
	sext.w t3, t0
	beqz t3, .L1566
	add t0, t0, -1
	sd t0, 0(t1)
	add t2, t1, 56
	ld t0, 0(t2)
	add t0, t0, 1
	sd t0, 0(t2)
	add t0, t1, 72
.L1528:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1536
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 40
.L1530:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L1532
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	j .L1530
.L1532:
	mv t0, t2
.L1533:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1535
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1533
.L1535:
	add t0, t0, 64
	j .L1528
.L1536:
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1537:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1542
	add t0, t0, 40
.L1539:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1541
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1539
.L1541:
	add t0, t0, -112
	j .L1537
.L1542:
	add t0, t0, 72
.L1543:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1545
	add t0, t0, 72
	j .L1543
.L1545:
	li t1, 72
	sub t1, t0, t1
.L1546:
	ld t2, 0(t1)
	add t0, t1, 56
	sext.w t3, t2
	beqz t3, .L1562
.L1547:
	add t3, t1, 8
	ld t3, 0(t3)
	sext.w t4, t3
	beqz t4, .L1549
	add t3, t3, -1
	add t4, t1, 8
	sd t3, 0(t4)
	j .L1547
.L1549:
	add t2, t2, -1
	sd t2, 0(t1)
.L1550:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1558
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 48
	sub t0, t0, t1
.L1552:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L1554
	add t3, t0, -8
	ld t2, 0(t3)
	add t2, t2, -1
	sd t2, 0(t3)
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1552
.L1554:
	mv t0, t2
.L1555:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1557
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1555
.L1557:
	add t0, t0, 56
	j .L1550
.L1558:
	add t0, t0, -48
.L1559:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1561
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 48
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1559
.L1561:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t1, t0, t1
	j .L1546
.L1562:
	add t2, t1, 56
	ld t0, 0(t2)
	add t0, t0, -1
	sd t0, 0(t2)
.L1563:
	add t0, t1, 24
	ld t0, 0(t0)
	sext.w t2, t0
	beqz t2, .L1565
	add t0, t0, -1
	add t2, t1, 24
	sd t0, 0(t2)
	j .L1563
.L1565:
	add t0, t0, 1
	add t2, t1, 24
	sd t0, 0(t2)
	j .L1526
.L1566:
	mv t6, t2
	mv t2, t0
	mv t0, t6
	add t2, t2, 1
	sd t2, 0(t1)
.L1567:
	ld t1, 0(t0)
	add t2, t0, -56
	sext.w t3, t1
	beqz t3, .L1569
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -56
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	j .L1567
.L1569:
	mv t4, t2
	mv t2, t1
	mv t1, t0
	mv t0, t4
	add t2, t2, 1
	sd t2, 0(t1)
.L1570:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1666
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 56
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 72
.L1572:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1577
	add t0, t0, 40
.L1574:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1576
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1574
.L1576:
	add t0, t0, 32
	j .L1572
.L1577:
	add t0, t0, -72
.L1578:
	ld t1, 0(t0)
	add t2, t0, 8
	sext.w t3, t1
	beqz t3, .L1593
.L1579:
	add t2, t0, 8
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L1581
	add t2, t2, -1
	add t3, t0, 8
	sd t2, 0(t3)
	j .L1579
.L1581:
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, 56
.L1582:
	ld t2, 0(t1)
	li t0, 48
	sub t0, t1, t0
	sext.w t3, t2
	bnez t3, .L1586
.L1583:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1585
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 48
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1583
.L1585:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t0, t0, t1
	j .L1578
.L1586:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, -56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1587:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L1589
	add t3, t0, -8
	ld t2, 0(t3)
	add t2, t2, -1
	sd t2, 0(t3)
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1587
.L1589:
	mv t0, t2
.L1590:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1592
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1590
.L1592:
	add t0, t0, 56
	mv t1, t0
	j .L1582
.L1593:
	mv t1, t0
	mv t0, t2
	add t2, t1, 8
	ld t1, 0(t2)
	add t1, t1, 5
	sd t1, 0(t2)
.L1594:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1599
	add t1, t1, -1
	sd t1, 0(t0)
.L1596:
	ld t1, 0(t0)
	add t2, t0, 72
	sext.w t3, t1
	beqz t3, .L1598
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1596
.L1598:
	mv t0, t2
	j .L1594
.L1599:
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L1600:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1602
	add t0, t0, -72
	j .L1600
.L1602:
	add t0, t0, 72
.L1603:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1652
	add t0, t0, 40
.L1605:
	ld t1, 0(t0)
	add t2, t0, -40
	sext.w t3, t1
	beqz t3, .L1607
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -40
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	j .L1605
.L1607:
	mv t6, t2
	mv t2, t1
	mv t1, t6
	add t2, t2, 1
	sd t2, 0(t0)
.L1608:
	ld t2, 0(t1)
	add t0, t1, 56
	sext.w t3, t2
	beqz t3, .L1624
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 40
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
.L1610:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1612
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1610
.L1612:
	li t1, 56
	sub t0, t0, t1
.L1613:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1623
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1615:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1622
.L1616:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1618
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L1616
.L1618:
	add t1, t1, 1
	add t2, t0, 32
	sd t1, 0(t2)
	add t0, t0, 72
.L1619:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1621
	add t0, t0, 72
	j .L1619
.L1621:
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1613
.L1622:
	add t0, t0, -72
	j .L1615
.L1623:
	mv t1, t0
	j .L1608
.L1624:
	add t2, t2, 1
	sd t2, 0(t1)
.L1625:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1627
	add t1, t1, -1
	sd t1, 0(t0)
	li t1, 56
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	j .L1625
.L1627:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, -56
.L1628:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1645
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 56
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 40
.L1630:
	ld t1, 0(t0)
	add t2, t0, -40
	sext.w t3, t1
	beqz t3, .L1632
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1630
.L1632:
	mv t0, t2
.L1633:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1628
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1635:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1644
.L1636:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1638
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L1636
.L1638:
	add t1, t1, 1
	add t2, t0, 24
	sd t1, 0(t2)
	add t0, t0, 72
.L1639:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1643
.L1640:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1642
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L1640
.L1642:
	add t1, t1, 1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L1633
.L1643:
	add t0, t0, 72
	j .L1639
.L1644:
	li t1, 72
	sub t0, t0, t1
	j .L1635
.L1645:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 8
.L1646:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1651
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, -8
.L1648:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1650
	add t0, t0, 72
	j .L1648
.L1650:
	add t0, t0, -64
	j .L1646
.L1651:
	add t0, t0, 64
	j .L1603
.L1652:
	li t1, 72
	sub t0, t0, t1
.L1653:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1665
.L1654:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1656
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L1654
.L1656:
	add t0, t0, 8
	ld t1, 0(t0)
	add t1, t1, 5
	sd t1, 0(t0)
.L1657:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1662
	add t1, t1, -1
	sd t1, 0(t0)
.L1659:
	ld t1, 0(t0)
	add t2, t0, 72
	sext.w t3, t1
	beqz t3, .L1661
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1659
.L1661:
	mv t0, t2
	j .L1657
.L1662:
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L1663:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1570
	li t1, 72
	sub t0, t0, t1
	j .L1663
.L1665:
	add t0, t0, -72
	j .L1653
.L1666:
	add t1, t0, 24
	j .L59
.L1667:
	add t0, t0, -1
	add t1, s1, 8
	sd t0, 0(t1)
	j .L1459
.L1668:
	add t0, t0, -1
	sd t0, 0(s1)
	j .L1458
.L1669:
	add t1, t1, -1
	li t2, 8
	sub t2, s1, t2
	sd t1, 0(t2)
	j .L1457
.L1670:
	add t1, t1, -1
	li t2, 16
	sub t2, s1, t2
	sd t1, 0(t2)
	j .L1456
.L1671:
	add t1, t1, -1
	add t2, s1, -24
	sd t1, 0(t2)
	j .L1455
.L1672:
	add t0, t0, -1
	sd t0, 0(s1)
	add t0, s1, -56
	ld a0, 0(t0)
	call putchar
	j .L1454
.L1673:
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1674:
	add t1, t0, 16
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L301
	add t1, t1, -1
	add t2, t0, 16
	sd t1, 0(t2)
	j .L1674
.L1676:
	add t0, t0, -1
	sd t0, 0(t1)
	j .L60
.L1677:
	add t0, t1, -32
	ld a0, 0(t0)
	call putchar
.L1678:
	ld t0, 0(s1)
	sext.w t0, t0
	beqz t0, .L1682
.L1679:
	add t0, s1, 48
	ld t0, 0(t0)
	sext.w t1, t0
	beqz t1, .L1681
	add t0, t0, -1
	add t1, s1, 48
	sd t0, 0(t1)
	j .L1679
.L1681:
	add s1, s1, 72
	j .L1678
.L1682:
	add t0, s1, -72
.L1683:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1685
	add t0, t0, -72
	j .L1683
.L1685:
	add t0, t0, 8
	ld t1, 0(t0)
	add t1, t1, 10
	sd t1, 0(t0)
.L1686:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1691
	add t1, t1, -1
	sd t1, 0(t0)
.L1688:
	ld t1, 0(t0)
	add t2, t0, 72
	sext.w t3, t1
	beqz t3, .L1690
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1688
.L1690:
	mv t0, t2
	j .L1686
.L1691:
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t2, t0, 112
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L1692:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1694
	add t0, t0, -72
	j .L1692
.L1694:
	add t0, t0, 64
.L1695:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1697
	add t1, t1, -1
	sd t1, 0(t0)
	li t1, 64
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1695
.L1697:
	add t0, t0, -64
.L1698:
	ld t1, 0(t0)
	add t2, t0, 64
	sext.w t3, t1
	beqz t3, .L1719
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 64
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1700:
	sext.w t2, t1
	beqz t2, .L1702
	add t1, t1, -1
	add t2, t0, 64
	sd t1, 0(t2)
	j .L1700
.L1702:
	add t0, t0, 72
.L1703:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1705
	add t0, t0, 72
	j .L1703
.L1705:
	add t0, t0, -72
.L1706:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1698
	add t0, t0, 64
.L1708:
	ld t1, 0(t0)
	add t2, t0, -56
	sext.w t3, t1
	beqz t3, .L1710
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1708
.L1710:
	mv t0, t2
.L1711:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1718
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L1713:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1717
.L1714:
	add t1, t0, 64
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1716
	add t1, t1, -1
	add t2, t0, 64
	sd t1, 0(t2)
	j .L1714
.L1716:
	add t1, t1, 1
	add t2, t0, 64
	sd t1, 0(t2)
	add t0, t0, 80
	j .L1711
.L1717:
	add t0, t0, -72
	j .L1713
.L1718:
	add t0, t0, -80
	j .L1706
.L1719:
	mv t0, t2
.L1720:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1722
	add t1, t1, -1
	sd t1, 0(t0)
	li t1, 64
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1720
.L1722:
	add t1, t0, -64
.L1723:
	ld t0, 0(t1)
	add t2, t1, 64
	sext.w t3, t0
	beqz t3, .L1763
	add t0, t0, -1
	sd t0, 0(t1)
	add t2, t1, 64
	ld t0, 0(t2)
	add t0, t0, 1
	sd t0, 0(t2)
	add t0, t1, 72
.L1725:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1733
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 48
.L1727:
	ld t1, 0(t0)
	add t2, t0, -40
	sext.w t3, t1
	beqz t3, .L1729
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -40
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	j .L1727
.L1729:
	mv t0, t2
.L1730:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1732
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1730
.L1732:
	add t0, t0, 64
	j .L1725
.L1733:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1734:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1739
	add t0, t0, 48
.L1736:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1738
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1736
.L1738:
	add t0, t0, -120
	j .L1734
.L1739:
	add t0, t0, 72
.L1740:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1742
	add t0, t0, 72
	j .L1740
.L1742:
	add t1, t0, -72
.L1743:
	ld t2, 0(t1)
	add t0, t1, 64
	sext.w t3, t2
	beqz t3, .L1759
.L1744:
	add t3, t1, 8
	ld t3, 0(t3)
	sext.w t4, t3
	beqz t4, .L1746
	add t3, t3, -1
	add t4, t1, 8
	sd t3, 0(t4)
	j .L1744
.L1746:
	add t2, t2, -1
	sd t2, 0(t1)
.L1747:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1755
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -64
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 56
	sub t0, t0, t1
.L1749:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L1751
	add t3, t0, -8
	ld t2, 0(t3)
	add t2, t2, -1
	sd t2, 0(t3)
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1749
.L1751:
	mv t0, t2
.L1752:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1754
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1752
.L1754:
	add t0, t0, 64
	j .L1747
.L1755:
	add t0, t0, -56
.L1756:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1758
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1756
.L1758:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t1, t0, t1
	j .L1743
.L1759:
	add t2, t1, 64
	ld t0, 0(t2)
	add t0, t0, -1
	sd t0, 0(t2)
.L1760:
	add t0, t1, 24
	ld t0, 0(t0)
	sext.w t2, t0
	beqz t2, .L1762
	add t0, t0, -1
	add t2, t1, 24
	sd t0, 0(t2)
	j .L1760
.L1762:
	add t0, t0, 1
	add t2, t1, 24
	sd t0, 0(t2)
	j .L1723
.L1763:
	mv t6, t2
	mv t2, t0
	mv t0, t6
	add t2, t2, 1
	sd t2, 0(t1)
.L1764:
	ld t1, 0(t0)
	add t2, t0, -64
	sext.w t3, t1
	beqz t3, .L1766
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -64
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	j .L1764
.L1766:
	mv t4, t2
	mv t2, t1
	mv t1, t0
	mv t0, t4
	add t2, t2, 1
	sd t2, 0(t1)
.L1767:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1863
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 64
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 72
.L1769:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1774
	add t0, t0, 48
.L1771:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1773
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1771
.L1773:
	add t0, t0, 24
	j .L1769
.L1774:
	add t0, t0, -72
.L1775:
	ld t1, 0(t0)
	add t2, t0, 8
	sext.w t3, t1
	beqz t3, .L1790
.L1776:
	add t2, t0, 8
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L1778
	add t2, t2, -1
	add t3, t0, 8
	sd t2, 0(t3)
	j .L1776
.L1778:
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, 64
.L1779:
	ld t2, 0(t1)
	li t0, 56
	sub t0, t1, t0
	sext.w t3, t2
	bnez t3, .L1783
.L1780:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1782
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1780
.L1782:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t0, t0, t1
	j .L1775
.L1783:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, -64
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1784:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L1786
	add t3, t0, -8
	ld t2, 0(t3)
	add t2, t2, -1
	sd t2, 0(t3)
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1784
.L1786:
	mv t0, t2
.L1787:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1789
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1787
.L1789:
	add t0, t0, 64
	mv t1, t0
	j .L1779
.L1790:
	mv t1, t0
	mv t0, t2
	add t2, t1, 8
	ld t1, 0(t2)
	add t1, t1, 5
	sd t1, 0(t2)
.L1791:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1796
	add t1, t1, -1
	sd t1, 0(t0)
.L1793:
	ld t1, 0(t0)
	add t2, t0, 72
	sext.w t3, t1
	beqz t3, .L1795
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1793
.L1795:
	mv t0, t2
	j .L1791
.L1796:
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t2, t0, 256
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 208
.L1797:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1799
	add t0, t0, -72
	j .L1797
.L1799:
	add t0, t0, 72
.L1800:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1849
	add t0, t0, 48
.L1802:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1804
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -48
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	j .L1802
.L1804:
	add t1, t1, 1
	sd t1, 0(t0)
	li t1, 48
	sub t1, t0, t1
.L1805:
	ld t2, 0(t1)
	add t0, t1, 64
	sext.w t3, t2
	beqz t3, .L1821
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 48
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
.L1807:
	ld t1, 0(t0)
	add t2, t0, -64
	sext.w t3, t1
	beqz t3, .L1809
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -64
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1807
.L1809:
	mv t0, t2
.L1810:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1820
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 64
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1812:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1819
.L1813:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1815
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L1813
.L1815:
	add t1, t1, 1
	add t2, t0, 32
	sd t1, 0(t2)
	add t0, t0, 72
.L1816:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1818
	add t0, t0, 72
	j .L1816
.L1818:
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1810
.L1819:
	li t1, 72
	sub t0, t0, t1
	j .L1812
.L1820:
	mv t1, t0
	j .L1805
.L1821:
	add t2, t2, 1
	sd t2, 0(t1)
.L1822:
	ld t1, 0(t0)
	add t2, t0, -64
	sext.w t3, t1
	beqz t3, .L1824
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -64
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	j .L1822
.L1824:
	mv t4, t2
	mv t2, t1
	mv t1, t0
	mv t0, t4
	add t2, t2, 1
	sd t2, 0(t1)
.L1825:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1842
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 64
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 48
.L1827:
	ld t1, 0(t0)
	add t2, t0, -48
	sext.w t3, t1
	beqz t3, .L1829
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -48
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1827
.L1829:
	mv t0, t2
.L1830:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1825
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 48
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1832:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1841
.L1833:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1835
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L1833
.L1835:
	add t1, t1, 1
	add t2, t0, 24
	sd t1, 0(t2)
	add t0, t0, 72
.L1836:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1840
.L1837:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1839
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L1837
.L1839:
	add t1, t1, 1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L1830
.L1840:
	add t0, t0, 72
	j .L1836
.L1841:
	add t0, t0, -72
	j .L1832
.L1842:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 8
.L1843:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1848
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, -8
.L1845:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1847
	add t0, t0, 72
	j .L1845
.L1847:
	add t0, t0, -64
	j .L1843
.L1848:
	add t0, t0, 64
	j .L1800
.L1849:
	add t0, t0, -72
.L1850:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1862
.L1851:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1853
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L1851
.L1853:
	add t0, t0, 8
	ld t1, 0(t0)
	add t2, t1, 4
	sd t2, 0(t0)
	add t1, t1, 5
	sd t1, 0(t0)
.L1854:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1859
	add t1, t1, -1
	sd t1, 0(t0)
.L1856:
	ld t1, 0(t0)
	add t2, t0, 72
	sext.w t3, t1
	beqz t3, .L1858
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1856
.L1858:
	mv t0, t2
	j .L1854
.L1859:
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t2, t0, 256
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 208
.L1860:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1767
	li t1, 72
	sub t0, t0, t1
	j .L1860
.L1862:
	add t0, t0, -72
	j .L1850
.L1863:
	add t0, t0, 24
	j .L33
.L1864:
	add t0, t0, -72
	j .L40
.L1865:
	li a0, 0
	ld s1, 0(sp)
	ld s2, 8(sp)
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.L1866:
	add t0, t0, -72
	j .L17
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
