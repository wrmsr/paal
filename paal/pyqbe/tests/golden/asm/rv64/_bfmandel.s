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
	add t1, t0, 40
	ld t1, 0(t1)
	add t1, t1, 2
	add t2, t0, 40
	sd t1, 0(t2)
	add t1, t0, 48
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, 48
	sd t1, 0(t2)
	j .L1
.L3:
	add t1, t0, 40
	ld t1, 0(t1)
	add t1, t1, 6
	add t2, t0, 40
	sd t1, 0(t2)
	add t1, t0, 48
	ld t1, 0(t1)
	add t1, t1, -3
	add t2, t0, 48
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
	bnez t1, .L1890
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
	add t2, t0, 8
	ld t0, 0(t2)
	add t0, t0, 5
	sd t0, 0(t2)
.L21:
	ld t0, 0(t2)
	sext.w t1, t0
	beqz t1, .L26
	add t0, t0, -1
	sd t0, 0(t2)
	mv t0, t2
.L24:
	ld t1, 0(t0)
	add t2, t0, 72
	sext.w t3, t1
	beqz t3, .L21
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, 72
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, 72
	sd t1, 0(t2)
	j .L24
.L26:
	add t1, t2, 56
	ld t0, 0(t1)
	add t0, t0, 1
	sd t0, 0(t1)
	add t1, t2, 272
	ld t0, 0(t1)
	add t0, t0, 1
	sd t0, 0(t1)
	add t2, t2, 136
	mv t1, t2
.L28:
	ld t0, 0(t1)
	sext.w t0, t0
	beqz t0, .L30
	add t1, t1, -72
	j .L28
.L30:
	mv t2, t1
	add t0, t2, 24
	mv t1, t2
.L33:
	add t2, t1, 24
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L35
	add t2, t2, -1
	add t3, t1, 24
	sd t2, 0(t3)
	j .L33
.L35:
	mv t6, t1
	mv t1, t2
	mv t2, t6
	add t1, t1, 1
	add t2, t2, 24
	sd t1, 0(t2)
.L37:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1888
	add t0, t0, 48
.L39:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L43
.L40:
	add t1, t0, 56
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L42
	add t1, t1, -1
	add t2, t0, 56
	sd t1, 0(t2)
	j .L40
.L42:
	add t0, t0, 72
	j .L39
.L43:
	add t0, t0, -72
.L44:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1887
.L45:
	add t1, t0, 56
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L47
	add t1, t1, -1
	add t2, t0, 56
	sd t1, 0(t2)
	j .L45
.L47:
	add t1, t1, 1
	add t2, t0, 56
	sd t1, 0(t2)
	add t2, t0, 8
	ld t0, 0(t2)
	add t0, t0, 4
	sd t0, 0(t2)
.L48:
	ld t0, 0(t2)
	sext.w t1, t0
	beqz t1, .L53
	add t0, t0, -1
	sd t0, 0(t2)
	mv t0, t2
.L51:
	ld t1, 0(t0)
	add t2, t0, 72
	sext.w t3, t1
	beqz t3, .L48
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, 72
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, 72
	sd t1, 0(t2)
	j .L51
.L53:
	add t3, t2, 48
	ld t1, 0(t3)
	add t1, t1, 1
	sd t1, 0(t3)
	add t0, t0, 7
	sd t0, 0(t2)
.L54:
	ld t0, 0(t2)
	sext.w t1, t0
	beqz t1, .L59
	add t0, t0, -1
	sd t0, 0(t2)
	mv t0, t2
.L57:
	ld t1, 0(t0)
	add t2, t0, 72
	sext.w t3, t1
	beqz t3, .L54
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, 72
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, 72
	sd t1, 0(t2)
	j .L57
.L59:
	add t1, t2, 48
	ld t0, 0(t1)
	add t0, t0, 1
	sd t0, 0(t1)
	li t0, 80
	sub t0, t2, t0
.L60:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L62
	add t0, t0, -72
	j .L60
.L62:
	add t1, t0, 24
.L63:
	ld t0, 0(t1)
	add s1, t1, 48
	sext.w t2, t0
	beqz t2, .L1695
.L64:
	sext.w t2, t0
	bnez t2, .L1694
.L65:
	ld t0, 0(s1)
	sext.w t0, t0
	beqz t0, .L73
	add t0, s1, 56
.L67:
	ld t1, 0(t0)
	add t2, t0, -48
	sext.w t3, t1
	beqz t3, .L69
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -48
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -48
	sd t1, 0(t2)
	j .L67
.L69:
	mv t0, t2
.L70:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L72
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
	j .L70
.L72:
	add s1, t0, 64
	j .L65
.L73:
	add t0, s1, -72
.L74:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L76
	add t0, t0, -72
	j .L74
.L76:
	add t0, t0, 72
.L77:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L85
	add t0, t0, 64
.L79:
	ld t1, 0(t0)
	add t2, t0, -56
	sext.w t3, t1
	beqz t3, .L81
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -56
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -56
	sd t1, 0(t2)
	j .L79
.L81:
	mv t0, t2
.L82:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L84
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
	j .L82
.L84:
	add t0, t0, 64
	j .L77
.L85:
	add t0, t0, -72
.L86:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L88
	li t1, 72
	sub t0, t0, t1
	j .L86
.L88:
	add t0, t0, 56
.L89:
	ld t1, 0(t0)
	add t2, t0, -56
	sext.w t3, t1
	beqz t3, .L91
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -56
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -56
	sd t1, 0(t2)
	j .L89
.L91:
	mv t0, t2
.L92:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L94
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
	j .L92
.L94:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, 15
	sd t1, 0(t0)
.L95:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L120
.L96:
	ld t2, 0(t0)
	add t1, t0, 72
	sext.w t3, t2
	beqz t3, .L98
	mv t0, t1
	j .L96
.L98:
	add t1, t2, 1
	sd t1, 0(t0)
.L99:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L119
.L100:
	add t1, t0, 16
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L118
.L101:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L117
.L102:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L116
.L103:
	add t1, t0, 40
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L115
.L104:
	add t1, t0, 48
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L114
.L105:
	add t1, t0, 56
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L113
.L106:
	add t1, t0, 64
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L112
.L107:
	add t1, t0, 72
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L111
.L108:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L110
	add t0, t0, -72
	j .L108
.L110:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, -1
	sd t1, 0(t0)
	j .L95
.L111:
	add t1, t1, -1
	add t2, t0, 72
	sd t1, 0(t2)
	j .L107
.L112:
	add t1, t1, -1
	add t2, t0, 64
	sd t1, 0(t2)
	j .L106
.L113:
	add t1, t1, -1
	add t2, t0, 56
	sd t1, 0(t2)
	j .L105
.L114:
	add t1, t1, -1
	add t2, t0, 48
	sd t1, 0(t2)
	j .L104
.L115:
	add t1, t1, -1
	add t2, t0, 40
	sd t1, 0(t2)
	j .L103
.L116:
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L102
.L117:
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L101
.L118:
	add t1, t1, -1
	add t2, t0, 16
	sd t1, 0(t2)
	j .L100
.L119:
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L99
.L120:
	add t1, t1, 1
	sd t1, 0(t0)
.L121:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L123
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
	j .L121
.L123:
	add t0, t0, -72
.L124:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L126
	add t0, t0, -72
	j .L124
.L126:
	add t0, t0, 72
.L127:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L156
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 40
.L129:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L131
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L129
.L131:
	mv t0, t2
.L132:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L145
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L134:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L142
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 16
.L136:
	ld t1, 0(t0)
	add t2, t0, -16
	sext.w t3, t1
	beqz t3, .L138
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -16
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -16
	sd t1, 0(t2)
	j .L136
.L138:
	mv t0, t2
.L139:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L141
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
	j .L139
.L141:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 72
	j .L134
.L142:
	add t0, t0, -64
.L143:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L132
	add t0, t0, -72
	j .L143
.L145:
	add t0, t0, 72
.L146:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L148
	add t0, t0, 72
	j .L146
.L148:
	li t1, 72
	sub t0, t0, t1
.L149:
	ld t1, 0(t0)
	add t0, t0, 8
	sext.w t1, t1
	beqz t1, .L153
.L150:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L152
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L150
.L152:
	add t0, t0, -80
	j .L149
.L153:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L155
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L153
.L155:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 56
	j .L127
.L156:
	add t0, t0, -72
.L157:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L173
.L158:
	add t2, t0, 8
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L160
	add t2, t2, -1
	add t3, t0, 8
	sd t2, 0(t3)
	j .L158
.L160:
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 32
.L161:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L169
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 24
	sub t0, t0, t1
.L163:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L165
	add t2, t0, -8
	ld t2, 0(t2)
	add t2, t2, -1
	add t3, t0, -8
	sd t2, 0(t3)
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -48
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L163
.L165:
	mv t0, t2
.L166:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L168
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L166
.L168:
	add t0, t0, 32
	j .L161
.L169:
	add t0, t0, -24
.L170:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L172
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L170
.L172:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t0, t0, t1
	j .L157
.L173:
	add t0, t0, 72
.L174:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L176
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
	j .L174
.L176:
	add t0, t0, -72
.L177:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L179
	add t0, t0, -72
	j .L177
.L179:
	add t0, t0, 72
.L180:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L209
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 48
.L182:
	ld t1, 0(t0)
	add t2, t0, -40
	sext.w t3, t1
	beqz t3, .L184
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -40
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -40
	sd t1, 0(t2)
	j .L182
.L184:
	mv t0, t2
.L185:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L198
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L187:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L195
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 24
.L189:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L191
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -24
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -24
	sd t1, 0(t2)
	j .L189
.L191:
	mv t0, t2
.L192:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L194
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
	j .L192
.L194:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 72
	j .L187
.L195:
	add t0, t0, -64
.L196:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L185
	add t0, t0, -72
	j .L196
.L198:
	add t0, t0, 72
.L199:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L201
	add t0, t0, 72
	j .L199
.L201:
	add t0, t0, -72
.L202:
	ld t1, 0(t0)
	add t0, t0, 16
	sext.w t1, t1
	beqz t1, .L206
.L203:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L205
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L203
.L205:
	add t0, t0, -88
	j .L202
.L206:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L208
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L206
.L208:
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 48
	j .L180
.L209:
	add t0, t0, -72
.L210:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L226
.L211:
	add t2, t0, 8
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L213
	add t2, t2, -1
	add t3, t0, 8
	sd t2, 0(t3)
	j .L211
.L213:
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 32
.L214:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L222
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 24
	sub t0, t0, t1
.L216:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L218
	add t2, t0, -8
	ld t2, 0(t2)
	add t2, t2, -1
	add t3, t0, -8
	sd t2, 0(t3)
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -48
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L216
.L218:
	mv t0, t2
.L219:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L221
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L219
.L221:
	add t0, t0, 32
	j .L214
.L222:
	add t0, t0, -24
.L223:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L225
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L223
.L225:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t0, t0, t1
	j .L210
.L226:
	add t0, t0, 72
.L227:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L232
	add t0, t0, 32
.L229:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L231
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -288
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L229
.L231:
	add t0, t0, 40
	j .L227
.L232:
	add t0, t0, -72
.L233:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L235
	add t0, t0, -72
	j .L233
.L235:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, 15
	sd t1, 0(t0)
.L236:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L243
.L237:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L239
	add t0, t0, 72
	j .L237
.L239:
	add t2, t0, -72
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 144
	sub t0, t0, t1
.L240:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L242
	add t0, t0, -72
	j .L240
.L242:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, -1
	sd t1, 0(t0)
	j .L236
.L243:
	add t1, t1, 1
	sd t1, 0(t0)
	add t2, t0, 168
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 144
.L244:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L246
	li t1, 72
	sub t0, t0, t1
	j .L244
.L246:
	add t0, t0, 72
.L247:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L297
	add t0, t0, 24
.L249:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L251
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -24
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -24
	sd t1, 0(t2)
	j .L249
.L251:
	add t1, t1, 1
	sd t1, 0(t0)
	mv t0, t2
.L253:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 32
	sext.w t3, t2
	beqz t3, .L268
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 24
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
.L255:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L257
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L255
.L257:
	mv t0, t2
.L258:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L253
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L260:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L267
.L261:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L263
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L261
.L263:
	add t1, t1, 1
	add t2, t0, 32
	sd t1, 0(t2)
	add t0, t0, 72
.L264:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L266
	add t0, t0, 72
	j .L264
.L266:
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L258
.L267:
	li t1, 72
	sub t0, t0, t1
	j .L260
.L268:
	add t2, t2, 1
	sd t2, 0(t1)
.L269:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L271
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L269
.L271:
	add t1, t1, 1
	sd t1, 0(t0)
	mv t0, t2
.L273:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L290
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 24
.L275:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L277
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -24
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -24
	sd t1, 0(t2)
	j .L275
.L277:
	mv t0, t2
.L278:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L273
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L280:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L289
.L281:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L283
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L281
.L283:
	add t1, t1, 1
	add t2, t0, 24
	sd t1, 0(t2)
	add t0, t0, 72
.L284:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L288
.L285:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L287
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L285
.L287:
	add t1, t1, 1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L278
.L288:
	add t0, t0, 72
	j .L284
.L289:
	add t0, t0, -72
	j .L280
.L290:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 8
.L291:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L296
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, -8
.L293:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L295
	add t0, t0, 72
	j .L293
.L295:
	li t1, 64
	sub t0, t0, t1
	j .L291
.L296:
	add t0, t0, 64
	j .L247
.L297:
	add t0, t0, -72
.L298:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L300
	add t0, t0, -72
	j .L298
.L300:
	add t0, t0, -56
.L301:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L303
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
	j .L301
.L303:
	add t2, t0, 72
	ld t1, 0(t2)
	add t3, t1, 19
	sd t3, 0(t2)
	add t1, t1, 26
	sd t1, 0(t2)
	add t0, t0, 88
.L304:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L306
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L304
.L306:
	mv t0, t2
.L307:
	ld t1, 0(t0)
	add t3, t0, 16
	sext.w t2, t1
	bnez t2, .L1691
.L308:
	ld t0, 0(t3)
	sext.w t0, t0
	beqz t0, .L1461
	add t1, t3, -56
	ld t0, 0(t1)
	add t0, t0, 1
	sd t0, 0(t1)
	li t0, 64
	sub t0, t3, t0
.L310:
	ld t2, 0(t0)
	add t1, t0, 8
	sext.w t3, t2
	beqz t3, .L315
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
.L312:
	add t2, t0, 8
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L314
	add t2, t2, -1
	add t3, t0, 8
	sd t2, 0(t3)
	j .L312
.L314:
	mv t0, t1
	j .L310
.L315:
	mv t0, t1
.L316:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L321
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, -16
.L318:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L320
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
	j .L318
.L320:
	add t0, t0, 24
	j .L316
.L321:
	add t0, t0, 104
.L322:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L330
.L323:
	add t1, t0, 16
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L329
.L324:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L328
.L325:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L327
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L325
.L327:
	add t0, t0, 72
	j .L322
.L328:
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L324
.L329:
	add t1, t1, -1
	add t2, t0, 16
	sd t1, 0(t2)
	j .L323
.L330:
	add t0, t0, -72
.L331:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1460
.L332:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L334
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L332
.L334:
	add t0, t0, 72
.L335:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L343
	add t0, t0, 40
.L337:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L339
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L337
.L339:
	mv t0, t2
.L340:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L342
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
	j .L340
.L342:
	add t0, t0, 64
	j .L335
.L343:
	add t0, t0, -72
.L344:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L346
	add t0, t0, -72
	j .L344
.L346:
	add t0, t0, 72
.L347:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L352
	add t0, t0, 16
.L349:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L351
	add t1, t1, -1
	sd t1, 0(t0)
	li t1, 72
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L349
.L351:
	add t0, t0, 56
	j .L347
.L352:
	add t0, t0, -72
.L353:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L355
	add t0, t0, -72
	j .L353
.L355:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, 15
	sd t1, 0(t0)
.L356:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L381
.L357:
	ld t2, 0(t0)
	add t1, t0, 72
	sext.w t3, t2
	beqz t3, .L359
	mv t0, t1
	j .L357
.L359:
	add t1, t2, 1
	sd t1, 0(t0)
.L360:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L380
.L361:
	add t1, t0, 16
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L379
.L362:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L378
.L363:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L377
.L364:
	add t1, t0, 40
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L376
.L365:
	add t1, t0, 48
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L375
.L366:
	add t1, t0, 56
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L374
.L367:
	add t1, t0, 64
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L373
.L368:
	add t1, t0, 72
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L372
.L369:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L371
	add t0, t0, -72
	j .L369
.L371:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, -1
	sd t1, 0(t0)
	j .L356
.L372:
	add t1, t1, -1
	add t2, t0, 72
	sd t1, 0(t2)
	j .L368
.L373:
	add t1, t1, -1
	add t2, t0, 64
	sd t1, 0(t2)
	j .L367
.L374:
	add t1, t1, -1
	add t2, t0, 56
	sd t1, 0(t2)
	j .L366
.L375:
	add t1, t1, -1
	add t2, t0, 48
	sd t1, 0(t2)
	j .L365
.L376:
	add t1, t1, -1
	add t2, t0, 40
	sd t1, 0(t2)
	j .L364
.L377:
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L363
.L378:
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L362
.L379:
	add t1, t1, -1
	add t2, t0, 16
	sd t1, 0(t2)
	j .L361
.L380:
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L360
.L381:
	add t1, t1, 1
	sd t1, 0(t0)
.L382:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L384
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
	j .L382
.L384:
	li t1, 72
	sub t0, t0, t1
.L385:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L387
	add t0, t0, -72
	j .L385
.L387:
	add t0, t0, 72
.L388:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L417
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 48
.L390:
	ld t1, 0(t0)
	add t2, t0, -40
	sext.w t3, t1
	beqz t3, .L392
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -40
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -40
	sd t1, 0(t2)
	j .L390
.L392:
	mv t0, t2
.L393:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L406
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L395:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L403
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 16
.L397:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L399
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L397
.L399:
	li t1, 16
	sub t0, t0, t1
.L400:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L402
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
	j .L400
.L402:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 72
	j .L395
.L403:
	add t0, t0, -64
.L404:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L393
	add t0, t0, -72
	j .L404
.L406:
	add t0, t0, 72
.L407:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L409
	add t0, t0, 72
	j .L407
.L409:
	add t0, t0, -72
.L410:
	ld t1, 0(t0)
	add t0, t0, 8
	sext.w t1, t1
	beqz t1, .L414
.L411:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L413
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L411
.L413:
	add t0, t0, -80
	j .L410
.L414:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L416
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L414
.L416:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 56
	j .L388
.L417:
	add t0, t0, -72
.L418:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L434
.L419:
	add t2, t0, 8
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L421
	add t2, t2, -1
	add t3, t0, 8
	sd t2, 0(t3)
	j .L419
.L421:
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 24
.L422:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L430
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 16
	sub t0, t0, t1
.L424:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L426
	add t2, t0, -8
	ld t2, 0(t2)
	add t2, t2, -1
	add t3, t0, -8
	sd t2, 0(t3)
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L424
.L426:
	mv t0, t2
.L427:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L429
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L427
.L429:
	add t0, t0, 24
	j .L422
.L430:
	add t0, t0, -16
.L431:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L433
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L431
.L433:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t0, t0, t1
	j .L418
.L434:
	add t0, t0, 72
.L435:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L443
	add t0, t0, 48
.L437:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L439
	add t1, t1, -1
	sd t1, 0(t0)
	li t1, 40
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L437
.L439:
	add t0, t0, -40
.L440:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L442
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
	j .L440
.L442:
	add t0, t0, 64
	j .L435
.L443:
	add t0, t0, -72
.L444:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L446
	add t0, t0, -72
	j .L444
.L446:
	add t0, t0, 72
.L447:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L449
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
	j .L447
.L449:
	add t0, t0, -72
.L450:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L452
	add t0, t0, -72
	j .L450
.L452:
	add t0, t0, 72
.L453:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L482
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 48
.L455:
	ld t1, 0(t0)
	add t2, t0, -40
	sext.w t3, t1
	beqz t3, .L457
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -40
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -40
	sd t1, 0(t2)
	j .L455
.L457:
	mv t0, t2
.L458:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L471
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L460:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L468
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 16
.L462:
	ld t1, 0(t0)
	add t2, t0, -16
	sext.w t3, t1
	beqz t3, .L464
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -16
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -16
	sd t1, 0(t2)
	j .L462
.L464:
	mv t0, t2
.L465:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L467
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
	j .L465
.L467:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 72
	j .L460
.L468:
	add t0, t0, -64
.L469:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L458
	add t0, t0, -72
	j .L469
.L471:
	add t0, t0, 72
.L472:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L474
	add t0, t0, 72
	j .L472
.L474:
	add t0, t0, -72
.L475:
	ld t1, 0(t0)
	add t0, t0, 8
	sext.w t1, t1
	beqz t1, .L479
.L476:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L478
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L476
.L478:
	add t0, t0, -80
	j .L475
.L479:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L481
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L479
.L481:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 56
	j .L453
.L482:
	add t0, t0, -72
.L483:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L499
.L484:
	add t2, t0, 8
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L486
	add t2, t2, -1
	add t3, t0, 8
	sd t2, 0(t3)
	j .L484
.L486:
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 32
.L487:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L495
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 24
	sub t0, t0, t1
.L489:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L491
	add t2, t0, -8
	ld t2, 0(t2)
	add t2, t2, -1
	add t3, t0, -8
	sd t2, 0(t3)
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -48
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L489
.L491:
	mv t0, t2
.L492:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L494
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L492
.L494:
	add t0, t0, 32
	j .L487
.L495:
	add t0, t0, -24
.L496:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L498
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L496
.L498:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t0, t0, t1
	j .L483
.L499:
	add t0, t0, 72
.L500:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L505
	add t0, t0, 32
.L502:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L504
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -288
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L502
.L504:
	add t0, t0, 40
	j .L500
.L505:
	add t0, t0, -72
.L506:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L508
	add t0, t0, -72
	j .L506
.L508:
	add t0, t0, 72
.L509:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L514
	add t0, t0, 24
.L511:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L513
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -288
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L511
.L513:
	add t0, t0, 48
	j .L509
.L514:
	add t0, t0, -72
.L515:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L517
	add t0, t0, -72
	j .L515
.L517:
	add t0, t0, 72
	ld t1, 0(t0)
	add t2, t1, 8
	sd t2, 0(t0)
	add t1, t1, 15
	sd t1, 0(t0)
.L518:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L525
.L519:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L521
	add t0, t0, 72
	j .L519
.L521:
	add t2, t0, -72
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 144
	sub t0, t0, t1
.L522:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L524
	add t0, t0, -72
	j .L522
.L524:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, -1
	sd t1, 0(t0)
	j .L518
.L525:
	add t1, t1, 1
	sd t1, 0(t0)
.L526:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L534
	add t0, t0, 64
.L528:
	ld t1, 0(t0)
	add t2, t0, -56
	sext.w t3, t1
	beqz t3, .L530
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -56
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -56
	sd t1, 0(t2)
	j .L528
.L530:
	mv t0, t2
.L531:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L533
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
	j .L531
.L533:
	add t0, t0, 64
	j .L526
.L534:
	add t0, t0, -72
.L535:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L537
	add t0, t0, -72
	j .L535
.L537:
	add t0, t0, 72
.L538:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L542
.L539:
	add t1, t0, 48
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L541
	add t1, t1, -1
	add t2, t0, 48
	sd t1, 0(t2)
	j .L539
.L541:
	add t0, t0, 72
	j .L538
.L542:
	add t0, t0, -72
.L543:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L545
	add t0, t0, -72
	j .L543
.L545:
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 40
.L546:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L548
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
	j .L546
.L548:
	add t0, t0, 8
.L549:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L557
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, -48
.L551:
	ld t1, 0(t0)
	add t2, t0, 40
	sext.w t3, t1
	beqz t3, .L553
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, 40
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, 40
	sd t1, 0(t2)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 2
	sd t1, 0(t2)
	j .L551
.L553:
	mv t0, t2
.L554:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L556
	add t1, t1, -1
	sd t1, 0(t0)
	li t1, 40
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L554
.L556:
	add t3, t0, -8
	ld t2, 0(t3)
	add t2, t2, -1
	sd t2, 0(t3)
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 8
	j .L549
.L557:
	add t0, t0, -8
.L558:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L560
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L558
.L560:
	add t0, t0, -40
.L561:
	ld t1, 0(t0)
	sext.w t2, t1
	bnez t2, .L1459
.L562:
	add t2, t0, 48
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L564
	add t2, t2, -1
	add t3, t0, 48
	sd t2, 0(t3)
	j .L562
.L564:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 32
.L565:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L567
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L565
.L567:
	add t1, t1, 1
	sd t1, 0(t0)
	mv t0, t2
.L569:
	ld t1, 0(t0)
	add t2, t0, 32
	sext.w t3, t1
	beqz t3, .L699
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, 32
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	add t0, t0, 72
.L571:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L621
	add t0, t0, 16
.L573:
	ld t1, 0(t0)
	add t2, t0, -16
	sext.w t3, t1
	beqz t3, .L575
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -16
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -16
	sd t1, 0(t2)
	j .L573
.L575:
	add t1, t1, 1
	sd t1, 0(t0)
	mv t0, t2
.L577:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 24
	sext.w t3, t2
	beqz t3, .L592
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 16
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
.L579:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L581
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -24
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -24
	sd t1, 0(t2)
	j .L579
.L581:
	mv t0, t2
.L582:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L577
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L584:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L591
.L585:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L587
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L585
.L587:
	add t1, t1, 1
	add t2, t0, 24
	sd t1, 0(t2)
	add t0, t0, 72
.L588:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L590
	add t0, t0, 72
	j .L588
.L590:
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L582
.L591:
	add t0, t0, -72
	j .L584
.L592:
	add t2, t2, 1
	sd t2, 0(t1)
.L593:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L595
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -24
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -24
	sd t1, 0(t2)
	j .L593
.L595:
	add t1, t1, 1
	sd t1, 0(t0)
	mv t0, t2
.L597:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L614
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 16
.L599:
	ld t1, 0(t0)
	add t2, t0, -16
	sext.w t3, t1
	beqz t3, .L601
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -16
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -16
	sd t1, 0(t2)
	j .L599
.L601:
	mv t0, t2
.L602:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L597
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L604:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L613
.L605:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L607
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L605
.L607:
	add t1, t1, 1
	add t2, t0, 32
	sd t1, 0(t2)
	add t0, t0, 72
.L608:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L612
.L609:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L611
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L609
.L611:
	add t1, t1, 1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L602
.L612:
	add t0, t0, 72
	j .L608
.L613:
	li t1, 72
	sub t0, t0, t1
	j .L604
.L614:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 8
.L615:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L620
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, -8
.L617:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L619
	add t0, t0, 72
	j .L617
.L619:
	add t0, t0, -64
	j .L615
.L620:
	add t0, t0, 64
	j .L571
.L621:
	add t0, t0, -72
.L622:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L624
	add t0, t0, -72
	j .L622
.L624:
	add t0, t0, 32
.L625:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L627
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L625
.L627:
	mv t0, t2
.L628:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L661
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
.L630:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L638
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 24
.L632:
	ld t1, 0(t0)
	add t2, t0, -16
	sext.w t3, t1
	beqz t3, .L634
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -16
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -16
	sd t1, 0(t2)
	j .L632
.L634:
	mv t0, t2
.L635:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L637
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L635
.L637:
	add t0, t0, 64
	j .L630
.L638:
	li t1, 64
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L639:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L642
.L640:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L628
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L640
.L642:
	add t0, t0, 8
.L643:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 8
	sext.w t3, t2
	bnez t3, .L652
.L644:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 8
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
	add t1, t1, 1
	sd t1, 0(t2)
	j .L645
.L647:
	li t1, 96
	sub t0, t0, t1
	j .L639
.L648:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L649:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L651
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
	j .L649
.L651:
	add t0, t0, -8
	j .L644
.L652:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L653:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 8
	sext.w t3, t2
	bnez t3, .L657
.L654:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L656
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
	j .L654
.L656:
	add t0, t0, -16
	j .L643
.L657:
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
.L658:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L660
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L658
.L660:
	add t0, t0, -8
	j .L653
.L661:
	add t0, t0, 24
.L662:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L664
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -24
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -24
	sd t1, 0(t2)
	j .L662
.L664:
	mv t0, t2
.L665:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L569
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
.L667:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L675
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 16
.L669:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L671
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -8
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -8
	sd t1, 0(t2)
	j .L669
.L671:
	mv t0, t2
.L672:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L674
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L672
.L674:
	add t0, t0, 64
	j .L667
.L675:
	li t1, 64
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L676:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L698
	add t0, t0, 8
.L678:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 16
	sext.w t3, t2
	bnez t3, .L688
.L679:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L684
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L681:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L683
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
	j .L681
.L683:
	add t0, t0, 8
	j .L679
.L684:
	add t0, t0, -8
.L685:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L687
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L685
.L687:
	add t0, t0, -88
	j .L676
.L688:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L689:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L694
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
.L691:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L693
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L691
.L693:
	add t0, t0, 8
	j .L689
.L694:
	add t0, t0, -8
.L695:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L697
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
	j .L695
.L697:
	add t0, t0, -8
	j .L678
.L698:
	add t2, t0, 48
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L665
.L699:
	mv t0, t2
.L700:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L702
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L700
.L702:
	mv t0, t2
.L703:
	ld t2, 0(t0)
	add t1, t0, 72
	sext.w t3, t2
	bnez t3, .L1434
.L704:
	add t2, t0, 8
	ld t2, 0(t2)
	sext.w t3, t2
	bnez t3, .L1433
.L705:
	add t2, t0, 24
	ld t2, 0(t2)
	sext.w t3, t2
	bnez t3, .L1432
.L706:
	add t2, t0, 32
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L708
	add t2, t2, -1
	add t3, t0, 32
	sd t2, 0(t3)
	j .L706
.L708:
	mv t0, t1
.L709:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L715
.L710:
	add t1, t0, 16
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L714
.L711:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L713
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L711
.L713:
	add t0, t0, 72
	j .L709
.L714:
	add t1, t1, -1
	add t2, t0, 16
	sd t1, 0(t2)
	j .L710
.L715:
	add t0, t0, -72
.L716:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L718
	add t0, t0, -72
	j .L716
.L718:
	add t0, t0, 72
.L719:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L727
	add t0, t0, 40
.L721:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L723
	add t1, t1, -1
	sd t1, 0(t0)
	li t1, 32
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L721
.L723:
	add t0, t0, -32
.L724:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L726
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
	j .L724
.L726:
	add t0, t0, 64
	j .L719
.L727:
	add t0, t0, -72
.L728:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L730
	add t0, t0, -72
	j .L728
.L730:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, 15
	sd t1, 0(t0)
.L731:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L756
.L732:
	ld t2, 0(t0)
	add t1, t0, 72
	sext.w t3, t2
	beqz t3, .L734
	mv t0, t1
	j .L732
.L734:
	add t1, t2, 1
	sd t1, 0(t0)
.L735:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L755
.L736:
	add t1, t0, 16
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L754
.L737:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L753
.L738:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L752
.L739:
	add t1, t0, 40
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L751
.L740:
	add t1, t0, 48
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L750
.L741:
	add t1, t0, 56
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L749
.L742:
	add t1, t0, 64
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L748
.L743:
	add t1, t0, 72
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L747
.L744:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L746
	add t0, t0, -72
	j .L744
.L746:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, -1
	sd t1, 0(t0)
	j .L731
.L747:
	add t1, t1, -1
	add t2, t0, 72
	sd t1, 0(t2)
	j .L743
.L748:
	add t1, t1, -1
	add t2, t0, 64
	sd t1, 0(t2)
	j .L742
.L749:
	add t1, t1, -1
	add t2, t0, 56
	sd t1, 0(t2)
	j .L741
.L750:
	add t1, t1, -1
	add t2, t0, 48
	sd t1, 0(t2)
	j .L740
.L751:
	add t1, t1, -1
	add t2, t0, 40
	sd t1, 0(t2)
	j .L739
.L752:
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L738
.L753:
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L737
.L754:
	add t1, t1, -1
	add t2, t0, 16
	sd t1, 0(t2)
	j .L736
.L755:
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L735
.L756:
	add t1, t1, 1
	sd t1, 0(t0)
.L757:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L759
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
	j .L757
.L759:
	add t0, t0, -72
.L760:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L762
	add t0, t0, -72
	j .L760
.L762:
	add t0, t0, 72
.L763:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L792
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 40
.L765:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L767
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L765
.L767:
	mv t0, t2
.L768:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L781
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L770:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L778
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 16
.L772:
	ld t1, 0(t0)
	add t2, t0, -16
	sext.w t3, t1
	beqz t3, .L774
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -16
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -16
	sd t1, 0(t2)
	j .L772
.L774:
	mv t0, t2
.L775:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L777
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
	j .L775
.L777:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 72
	j .L770
.L778:
	add t0, t0, -64
.L779:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L768
	add t0, t0, -72
	j .L779
.L781:
	add t0, t0, 72
.L782:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L784
	add t0, t0, 72
	j .L782
.L784:
	li t1, 72
	sub t0, t0, t1
.L785:
	ld t1, 0(t0)
	add t0, t0, 8
	sext.w t1, t1
	beqz t1, .L789
.L786:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L788
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L786
.L788:
	add t0, t0, -80
	j .L785
.L789:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L791
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L789
.L791:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 56
	j .L763
.L792:
	add t0, t0, -72
.L793:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L809
.L794:
	add t2, t0, 8
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L796
	add t2, t2, -1
	add t3, t0, 8
	sd t2, 0(t3)
	j .L794
.L796:
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 24
.L797:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L805
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 16
	sub t0, t0, t1
.L799:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L801
	add t2, t0, -8
	ld t2, 0(t2)
	add t2, t2, -1
	add t3, t0, -8
	sd t2, 0(t3)
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L799
.L801:
	mv t0, t2
.L802:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L804
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L802
.L804:
	add t0, t0, 24
	j .L797
.L805:
	add t0, t0, -16
.L806:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L808
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L806
.L808:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t0, t0, t1
	j .L793
.L809:
	add t0, t0, 72
.L810:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L815
	add t0, t0, 24
.L812:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L814
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -288
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L812
.L814:
	add t0, t0, 48
	j .L810
.L815:
	add t0, t0, -72
.L816:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1431
.L817:
	add t1, t0, 40
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L819
	add t1, t1, -1
	add t2, t0, 40
	sd t1, 0(t2)
	j .L817
.L819:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, 15
	sd t1, 0(t0)
.L820:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L827
.L821:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L823
	add t0, t0, 72
	j .L821
.L823:
	add t2, t0, -72
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 144
	sub t0, t0, t1
.L824:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L826
	add t0, t0, -72
	j .L824
.L826:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, -1
	sd t1, 0(t0)
	j .L820
.L827:
	add t1, t1, 1
	sd t1, 0(t0)
.L828:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L878
	add t0, t0, 24
.L830:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L832
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -24
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -24
	sd t1, 0(t2)
	j .L830
.L832:
	add t1, t1, 1
	sd t1, 0(t0)
	mv t0, t2
.L834:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 32
	sext.w t3, t2
	beqz t3, .L849
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 24
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
.L836:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L838
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L836
.L838:
	mv t0, t2
.L839:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L834
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L841:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L848
.L842:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L844
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L842
.L844:
	add t1, t1, 1
	add t2, t0, 32
	sd t1, 0(t2)
	add t0, t0, 72
.L845:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L847
	add t0, t0, 72
	j .L845
.L847:
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L839
.L848:
	add t0, t0, -72
	j .L841
.L849:
	add t2, t2, 1
	sd t2, 0(t1)
.L850:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L852
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L850
.L852:
	add t1, t1, 1
	sd t1, 0(t0)
	mv t0, t2
.L854:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L871
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 24
.L856:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L858
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -24
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -24
	sd t1, 0(t2)
	j .L856
.L858:
	mv t0, t2
.L859:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L854
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L861:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L870
.L862:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L864
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L862
.L864:
	add t1, t1, 1
	add t2, t0, 24
	sd t1, 0(t2)
	add t0, t0, 72
.L865:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L869
.L866:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L868
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L866
.L868:
	add t1, t1, 1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L859
.L869:
	add t0, t0, 72
	j .L865
.L870:
	add t0, t0, -72
	j .L861
.L871:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 8
.L872:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L877
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, -8
.L874:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L876
	add t0, t0, 72
	j .L874
.L876:
	add t0, t0, -64
	j .L872
.L877:
	add t0, t0, 64
	j .L828
.L878:
	add t0, t0, -72
.L879:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L881
	add t0, t0, -72
	j .L879
.L881:
	add t0, t0, 24
.L882:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L884
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -24
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -24
	sd t1, 0(t2)
	j .L882
.L884:
	mv t0, t2
.L885:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L916
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
.L887:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L895
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 32
.L889:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L891
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -24
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -24
	sd t1, 0(t2)
	j .L889
.L891:
	mv t0, t2
.L892:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L894
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L892
.L894:
	add t0, t0, 64
	j .L887
.L895:
	add t2, t0, -64
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L896:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L885
	add t0, t0, 8
.L898:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 16
	sext.w t3, t2
	bnez t3, .L907
.L899:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 8
	sext.w t3, t2
	bnez t3, .L903
.L900:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L902
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L900
.L902:
	add t0, t0, -104
	j .L896
.L903:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L904:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L906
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
	j .L904
.L906:
	add t0, t0, -8
	j .L899
.L907:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L908:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 8
	sext.w t3, t2
	bnez t3, .L912
.L909:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L911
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
	j .L909
.L911:
	add t0, t0, -24
	j .L898
.L912:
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
.L913:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L915
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L913
.L915:
	add t0, t0, -8
	j .L908
.L916:
	add t0, t0, 32
.L917:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L919
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L917
.L919:
	mv t0, t2
.L920:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 72
	sext.w t3, t2
	bnez t3, .L1398
.L921:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L929
.L922:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L928
.L923:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L927
.L924:
	add t1, t0, 40
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L926
	add t1, t1, -1
	add t2, t0, 40
	sd t1, 0(t2)
	j .L924
.L926:
	add t0, t0, 72
	j .L921
.L927:
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L923
.L928:
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L922
.L929:
	add t0, t0, -72
.L930:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1397
.L931:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1396
.L932:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L934
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L932
.L934:
	add t0, t0, 72
.L935:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L943
	add t0, t0, 56
.L937:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L939
	add t1, t1, -1
	sd t1, 0(t0)
	li t1, 48
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L937
.L939:
	add t0, t0, -48
.L940:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L942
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
	j .L940
.L942:
	add t0, t0, 64
	j .L935
.L943:
	add t0, t0, -72
.L944:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L946
	add t0, t0, -72
	j .L944
.L946:
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 40
.L947:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L949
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
	j .L947
.L949:
	add t0, t0, 16
.L950:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L958
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, -56
.L952:
	ld t1, 0(t0)
	add t2, t0, 40
	sext.w t3, t1
	beqz t3, .L954
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, 40
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, 40
	sd t1, 0(t2)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 2
	sd t1, 0(t2)
	j .L952
.L954:
	mv t0, t2
.L955:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L957
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L955
.L957:
	add t3, t0, -8
	ld t2, 0(t3)
	add t2, t2, -1
	sd t2, 0(t3)
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 16
	j .L950
.L958:
	add t0, t0, -16
.L959:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L961
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L959
.L961:
	add t0, t0, -40
.L962:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L964
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L962
.L964:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 32
.L965:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L967
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L965
.L967:
	add t1, t1, 1
	sd t1, 0(t0)
	mv t0, t2
.L969:
	ld t1, 0(t0)
	add t2, t0, 32
	sext.w t3, t1
	beqz t3, .L1106
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, 32
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	add t0, t0, 72
.L971:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1021
	add t0, t0, 24
.L973:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L975
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -24
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -24
	sd t1, 0(t2)
	j .L973
.L975:
	add t1, t1, 1
	sd t1, 0(t0)
	mv t0, t2
.L977:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 16
	sext.w t3, t2
	beqz t3, .L992
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 24
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
.L979:
	ld t1, 0(t0)
	add t2, t0, -16
	sext.w t3, t1
	beqz t3, .L981
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -16
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -16
	sd t1, 0(t2)
	j .L979
.L981:
	mv t0, t2
.L982:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L977
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, -72
.L984:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L991
.L985:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L987
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L985
.L987:
	add t1, t1, 1
	add t2, t0, 32
	sd t1, 0(t2)
	add t0, t0, 72
.L988:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L990
	add t0, t0, 72
	j .L988
.L990:
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L982
.L991:
	add t0, t0, -72
	j .L984
.L992:
	add t2, t2, 1
	sd t2, 0(t1)
.L993:
	ld t1, 0(t0)
	add t2, t0, -16
	sext.w t3, t1
	beqz t3, .L995
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -16
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -16
	sd t1, 0(t2)
	j .L993
.L995:
	add t1, t1, 1
	sd t1, 0(t0)
	mv t0, t2
.L997:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1014
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 24
.L999:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1001
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L999
.L1001:
	li t1, 24
	sub t0, t0, t1
.L1002:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L997
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1004:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1013
.L1005:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1007
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L1005
.L1007:
	add t1, t1, 1
	add t2, t0, 24
	sd t1, 0(t2)
	add t0, t0, 72
.L1008:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1012
.L1009:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1011
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L1009
.L1011:
	add t1, t1, 1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L1002
.L1012:
	add t0, t0, 72
	j .L1008
.L1013:
	add t0, t0, -72
	j .L1004
.L1014:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 8
.L1015:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1020
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, -8
.L1017:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1019
	add t0, t0, 72
	j .L1017
.L1019:
	li t1, 64
	sub t0, t0, t1
	j .L1015
.L1020:
	add t0, t0, 64
	j .L971
.L1021:
	add t0, t0, -72
.L1022:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1024
	add t0, t0, -72
	j .L1022
.L1024:
	add t0, t0, 24
.L1025:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L1027
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -24
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -24
	sd t1, 0(t2)
	j .L1025
.L1027:
	mv t0, t2
.L1028:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1069
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
.L1030:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1038
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 16
.L1032:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L1034
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -8
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -8
	sd t1, 0(t2)
	j .L1032
.L1034:
	mv t0, t2
.L1035:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1037
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1035
.L1037:
	add t0, t0, 64
	j .L1030
.L1038:
	add t2, t0, -64
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1039:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1048
.L1040:
	add t1, t0, 40
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1042
	add t1, t1, -1
	add t2, t0, 40
	sd t1, 0(t2)
	j .L1040
.L1042:
	add t0, t0, 56
.L1043:
	ld t1, 0(t0)
	add t2, t0, -56
	sext.w t3, t1
	beqz t3, .L1045
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -56
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -56
	sd t1, 0(t2)
	j .L1043
.L1045:
	mv t0, t2
.L1046:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1028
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
	j .L1046
.L1048:
	add t0, t0, 8
.L1049:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 16
	sext.w t3, t2
	bnez t3, .L1059
.L1050:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1055
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L1052:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1054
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
	j .L1052
.L1054:
	add t0, t0, 8
	j .L1050
.L1055:
	add t0, t0, -8
.L1056:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1058
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1056
.L1058:
	add t0, t0, -88
	j .L1039
.L1059:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1060:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1065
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
.L1062:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1064
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1062
.L1064:
	add t0, t0, 8
	j .L1060
.L1065:
	add t0, t0, -8
.L1066:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1068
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
	j .L1066
.L1068:
	add t0, t0, -8
	j .L1049
.L1069:
	add t0, t0, 32
.L1070:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L1072
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L1070
.L1072:
	mv t0, t2
.L1073:
	ld t1, 0(t0)
	sext.w t2, t1
	bnez t2, .L1076
.L1074:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L969
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L1074
.L1076:
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, 32
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, 32
	sd t1, 0(t2)
	add t0, t0, 72
.L1077:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1085
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 24
.L1079:
	ld t1, 0(t0)
	add t2, t0, -16
	sext.w t3, t1
	beqz t3, .L1081
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -16
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -16
	sd t1, 0(t2)
	j .L1079
.L1081:
	mv t0, t2
.L1082:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1084
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1082
.L1084:
	add t0, t0, 64
	j .L1077
.L1085:
	add t2, t0, -64
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1086:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1073
	add t0, t0, 8
.L1088:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 8
	sext.w t3, t2
	bnez t3, .L1097
.L1089:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 8
	sext.w t3, t2
	bnez t3, .L1093
.L1090:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1092
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1090
.L1092:
	add t0, t0, -96
	j .L1086
.L1093:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1094:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1096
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
	j .L1094
.L1096:
	add t0, t0, -8
	j .L1089
.L1097:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1098:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 8
	sext.w t3, t2
	bnez t3, .L1102
.L1099:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1101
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
	j .L1099
.L1101:
	add t0, t0, -16
	j .L1088
.L1102:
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
	add t0, t0, -8
	j .L1098
.L1106:
	mv t0, t2
.L1107:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L1109
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L1107
.L1109:
	mv t0, t2
.L1110:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1144
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1112:
	add t1, t0, 40
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1114
	add t1, t1, -1
	add t2, t0, 40
	sd t1, 0(t2)
	j .L1112
.L1114:
	add t0, t0, 56
.L1115:
	ld t1, 0(t0)
	add t2, t0, -56
	sext.w t3, t1
	beqz t3, .L1117
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -56
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -56
	sd t1, 0(t2)
	j .L1115
.L1117:
	mv t0, t2
.L1118:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1120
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
	j .L1118
.L1120:
	add t0, t0, 72
.L1121:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1123
	add t0, t0, 72
	j .L1121
.L1123:
	add t0, t0, -72
.L1124:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1110
	add t0, t0, 8
.L1126:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 8
	sext.w t3, t2
	bnez t3, .L1135
.L1127:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 8
	sext.w t3, t2
	bnez t3, .L1131
.L1128:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1130
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1128
.L1130:
	li t1, 96
	sub t0, t0, t1
	j .L1124
.L1131:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1132:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1134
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
	j .L1132
.L1134:
	add t0, t0, -8
	j .L1127
.L1135:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1136:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 8
	sext.w t3, t2
	bnez t3, .L1140
.L1137:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1139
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
	j .L1137
.L1139:
	add t0, t0, -16
	j .L1126
.L1140:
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
	add t0, t0, -8
	j .L1136
.L1144:
	add t0, t0, 72
.L1145:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1151
.L1146:
	add t1, t0, 16
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1150
.L1147:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1149
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L1147
.L1149:
	add t0, t0, 72
	j .L1145
.L1150:
	add t1, t1, -1
	add t2, t0, 16
	sd t1, 0(t2)
	j .L1146
.L1151:
	add t0, t0, -72
.L1152:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1395
.L1153:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1394
.L1154:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1156
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L1154
.L1156:
	add t0, t0, 72
.L1157:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1165
	add t0, t0, 40
.L1159:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L1161
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L1159
.L1161:
	mv t0, t2
.L1162:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1164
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
	j .L1162
.L1164:
	add t0, t0, 64
	j .L1157
.L1165:
	add t0, t0, -72
.L1166:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1168
	add t0, t0, -72
	j .L1166
.L1168:
	add t0, t0, 72
.L1169:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1177
	add t0, t0, 48
.L1171:
	ld t1, 0(t0)
	add t2, t0, -40
	sext.w t3, t1
	beqz t3, .L1173
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -40
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -40
	sd t1, 0(t2)
	j .L1171
.L1173:
	mv t0, t2
.L1174:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1176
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
	j .L1174
.L1176:
	add t0, t0, 64
	j .L1169
.L1177:
	add t0, t0, -72
.L1178:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1180
	add t0, t0, -72
	j .L1178
.L1180:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, 15
	sd t1, 0(t0)
.L1181:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1206
.L1182:
	ld t2, 0(t0)
	add t1, t0, 72
	sext.w t3, t2
	beqz t3, .L1184
	mv t0, t1
	j .L1182
.L1184:
	add t1, t2, 1
	sd t1, 0(t0)
.L1185:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1205
.L1186:
	add t1, t0, 16
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1204
.L1187:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1203
.L1188:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1202
.L1189:
	add t1, t0, 40
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1201
.L1190:
	add t1, t0, 48
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1200
.L1191:
	add t1, t0, 56
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1199
.L1192:
	add t1, t0, 64
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1198
.L1193:
	add t1, t0, 72
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1197
.L1194:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1196
	add t0, t0, -72
	j .L1194
.L1196:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, -1
	sd t1, 0(t0)
	j .L1181
.L1197:
	add t1, t1, -1
	add t2, t0, 72
	sd t1, 0(t2)
	j .L1193
.L1198:
	add t1, t1, -1
	add t2, t0, 64
	sd t1, 0(t2)
	j .L1192
.L1199:
	add t1, t1, -1
	add t2, t0, 56
	sd t1, 0(t2)
	j .L1191
.L1200:
	add t1, t1, -1
	add t2, t0, 48
	sd t1, 0(t2)
	j .L1190
.L1201:
	add t1, t1, -1
	add t2, t0, 40
	sd t1, 0(t2)
	j .L1189
.L1202:
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L1188
.L1203:
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L1187
.L1204:
	add t1, t1, -1
	add t2, t0, 16
	sd t1, 0(t2)
	j .L1186
.L1205:
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L1185
.L1206:
	add t1, t1, 1
	sd t1, 0(t0)
.L1207:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1209
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
	j .L1207
.L1209:
	add t0, t0, -72
.L1210:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1212
	add t0, t0, -72
	j .L1210
.L1212:
	add t0, t0, 72
.L1213:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1242
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 40
.L1215:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L1217
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L1215
.L1217:
	mv t0, t2
.L1218:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1231
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L1220:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1228
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 16
.L1222:
	ld t1, 0(t0)
	add t2, t0, -16
	sext.w t3, t1
	beqz t3, .L1224
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -16
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -16
	sd t1, 0(t2)
	j .L1222
.L1224:
	mv t0, t2
.L1225:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1227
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
	j .L1225
.L1227:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 72
	j .L1220
.L1228:
	add t0, t0, -64
.L1229:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1218
	add t0, t0, -72
	j .L1229
.L1231:
	add t0, t0, 72
.L1232:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1234
	add t0, t0, 72
	j .L1232
.L1234:
	add t0, t0, -72
.L1235:
	ld t1, 0(t0)
	add t0, t0, 8
	sext.w t1, t1
	beqz t1, .L1239
.L1236:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1238
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1236
.L1238:
	add t0, t0, -80
	j .L1235
.L1239:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1241
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1239
.L1241:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 56
	j .L1213
.L1242:
	add t0, t0, -72
.L1243:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1259
.L1244:
	add t2, t0, 8
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L1246
	add t2, t2, -1
	add t3, t0, 8
	sd t2, 0(t3)
	j .L1244
.L1246:
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 32
.L1247:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1255
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 24
	sub t0, t0, t1
.L1249:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L1251
	add t2, t0, -8
	ld t2, 0(t2)
	add t2, t2, -1
	add t3, t0, -8
	sd t2, 0(t3)
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -48
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1249
.L1251:
	mv t0, t2
.L1252:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1254
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1252
.L1254:
	add t0, t0, 32
	j .L1247
.L1255:
	add t0, t0, -24
.L1256:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1258
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1256
.L1258:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t0, t0, t1
	j .L1243
.L1259:
	add t0, t0, 72
.L1260:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1262
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
	j .L1260
.L1262:
	add t0, t0, -72
.L1263:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1265
	add t0, t0, -72
	j .L1263
.L1265:
	add t0, t0, 72
.L1266:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1295
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 48
.L1268:
	ld t1, 0(t0)
	add t2, t0, -40
	sext.w t3, t1
	beqz t3, .L1270
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -40
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -40
	sd t1, 0(t2)
	j .L1268
.L1270:
	mv t0, t2
.L1271:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1284
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L1273:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1281
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 24
.L1275:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L1277
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -24
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -24
	sd t1, 0(t2)
	j .L1275
.L1277:
	mv t0, t2
.L1278:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1280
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
	j .L1278
.L1280:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 72
	j .L1273
.L1281:
	add t0, t0, -64
.L1282:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1271
	add t0, t0, -72
	j .L1282
.L1284:
	add t0, t0, 72
.L1285:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1287
	add t0, t0, 72
	j .L1285
.L1287:
	add t0, t0, -72
.L1288:
	ld t1, 0(t0)
	add t0, t0, 16
	sext.w t1, t1
	beqz t1, .L1292
.L1289:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1291
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1289
.L1291:
	add t0, t0, -88
	j .L1288
.L1292:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1294
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1292
.L1294:
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 48
	j .L1266
.L1295:
	add t0, t0, -72
.L1296:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1312
.L1297:
	add t2, t0, 8
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L1299
	add t2, t2, -1
	add t3, t0, 8
	sd t2, 0(t3)
	j .L1297
.L1299:
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 32
.L1300:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1308
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 24
	sub t0, t0, t1
.L1302:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L1304
	add t2, t0, -8
	ld t2, 0(t2)
	add t2, t2, -1
	add t3, t0, -8
	sd t2, 0(t3)
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -48
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1302
.L1304:
	mv t0, t2
.L1305:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1307
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1305
.L1307:
	add t0, t0, 32
	j .L1300
.L1308:
	add t0, t0, -24
.L1309:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1311
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1309
.L1311:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t0, t0, t1
	j .L1296
.L1312:
	add t0, t0, 72
.L1313:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1318
	add t0, t0, 32
.L1315:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1317
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -288
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1315
.L1317:
	add t0, t0, 40
	j .L1313
.L1318:
	add t0, t0, -72
.L1319:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1321
	add t0, t0, -72
	j .L1319
.L1321:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, 15
	sd t1, 0(t0)
.L1322:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1329
.L1323:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1325
	add t0, t0, 72
	j .L1323
.L1325:
	add t2, t0, -72
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 144
	sub t0, t0, t1
.L1326:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1328
	add t0, t0, -72
	j .L1326
.L1328:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, -1
	sd t1, 0(t0)
	j .L1322
.L1329:
	add t1, t1, 1
	sd t1, 0(t0)
	add t2, t0, 168
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 144
.L1330:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1332
	add t0, t0, -72
	j .L1330
.L1332:
	add t0, t0, 72
.L1333:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1383
	add t0, t0, 24
.L1335:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L1337
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -24
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -24
	sd t1, 0(t2)
	j .L1335
.L1337:
	add t1, t1, 1
	sd t1, 0(t0)
	mv t0, t2
.L1339:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 32
	sext.w t3, t2
	beqz t3, .L1354
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 24
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
.L1341:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L1343
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L1341
.L1343:
	mv t0, t2
.L1344:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1339
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1346:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1353
.L1347:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1349
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L1347
.L1349:
	add t1, t1, 1
	add t2, t0, 32
	sd t1, 0(t2)
	add t0, t0, 72
.L1350:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1352
	add t0, t0, 72
	j .L1350
.L1352:
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1344
.L1353:
	add t0, t0, -72
	j .L1346
.L1354:
	add t2, t2, 1
	sd t2, 0(t1)
.L1355:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L1357
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L1355
.L1357:
	add t1, t1, 1
	sd t1, 0(t0)
	mv t0, t2
.L1359:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1376
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 24
.L1361:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L1363
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -24
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -24
	sd t1, 0(t2)
	j .L1361
.L1363:
	mv t0, t2
.L1364:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1359
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1366:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1375
.L1367:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1369
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L1367
.L1369:
	add t1, t1, 1
	add t2, t0, 24
	sd t1, 0(t2)
	add t0, t0, 72
.L1370:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1374
.L1371:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1373
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L1371
.L1373:
	add t1, t1, 1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L1364
.L1374:
	add t0, t0, 72
	j .L1370
.L1375:
	add t0, t0, -72
	j .L1366
.L1376:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 8
.L1377:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1382
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, -8
.L1379:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1381
	add t0, t0, 72
	j .L1379
.L1381:
	add t0, t0, -64
	j .L1377
.L1382:
	add t0, t0, 64
	j .L1333
.L1383:
	add t0, t0, -72
.L1384:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1386
	add t0, t0, -72
	j .L1384
.L1386:
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 32
.L1387:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L1389
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L1387
.L1389:
	mv t0, t2
.L1390:
	ld t1, 0(t0)
	add t3, t0, 16
	sext.w t2, t1
	beqz t2, .L308
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1392:
	add t1, t0, 16
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1390
	add t1, t1, -1
	add t2, t0, 16
	sd t1, 0(t2)
	j .L1392
.L1394:
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L1153
.L1395:
	add t0, t0, -72
	j .L1152
.L1396:
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L931
.L1397:
	add t0, t0, -72
	j .L930
.L1398:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1399:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1407
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 24
.L1401:
	ld t1, 0(t0)
	add t2, t0, -16
	sext.w t3, t1
	beqz t3, .L1403
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -16
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -16
	sd t1, 0(t2)
	j .L1401
.L1403:
	mv t0, t2
.L1404:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1406
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1404
.L1406:
	add t0, t0, 64
	j .L1399
.L1407:
	add t2, t0, -64
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1408:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1430
	add t0, t0, 8
.L1410:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 24
	sext.w t3, t2
	bnez t3, .L1420
.L1411:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1416
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L1413:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1415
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
	j .L1413
.L1415:
	add t0, t0, 8
	j .L1411
.L1416:
	add t0, t0, -8
.L1417:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1419
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1417
.L1419:
	add t0, t0, -96
	j .L1408
.L1420:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1421:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1426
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
.L1423:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1425
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1423
.L1425:
	add t0, t0, 8
	j .L1421
.L1426:
	add t0, t0, -8
.L1427:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1429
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
	j .L1427
.L1429:
	add t0, t0, -16
	j .L1410
.L1430:
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L920
.L1431:
	add t0, t0, -72
	j .L816
.L1432:
	add t2, t2, -1
	add t3, t0, 24
	sd t2, 0(t3)
	j .L705
.L1433:
	add t2, t2, -1
	add t3, t0, 8
	sd t2, 0(t3)
	j .L704
.L1434:
	add t2, t2, -1
	sd t2, 0(t0)
	mv t2, t0
	add t0, t0, 32
	ld t0, 0(t0)
	add t0, t0, 1
	add t2, t2, 32
	sd t0, 0(t2)
	mv t0, t1
.L1436:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1438
	add t0, t0, 72
	j .L1436
.L1438:
	add t0, t0, -72
.L1439:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L703
	add t0, t0, 8
.L1441:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 8
	sext.w t3, t2
	bnez t3, .L1450
.L1442:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 8
	sext.w t3, t2
	bnez t3, .L1446
.L1443:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1445
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1443
.L1445:
	li t1, 96
	sub t0, t0, t1
	j .L1439
.L1446:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1447:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1449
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
	j .L1447
.L1449:
	add t0, t0, -8
	j .L1442
.L1450:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1451:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 8
	sext.w t3, t2
	bnez t3, .L1455
.L1452:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1454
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
	j .L1452
.L1454:
	add t0, t0, -16
	j .L1441
.L1455:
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
.L1456:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1458
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1456
.L1458:
	add t0, t0, -8
	j .L1451
.L1459:
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L561
.L1460:
	add t0, t0, -72
	j .L331
.L1461:
	add t1, t3, -16
	ld t0, 0(t1)
	add t0, t0, 1
	sd t0, 0(t1)
	add t0, t3, 16
.L1462:
	ld t1, 0(t0)
	add s1, t0, -32
	sext.w t2, t1
	beqz t2, .L1464
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L1462
.L1464:
	add t1, t1, 1
	sd t1, 0(t0)
.L1465:
	ld t0, 0(s1)
	add s2, s1, 32
	sext.w t1, t0
	beqz t1, .L1467
	add t0, t0, -1
	sd t0, 0(s1)
	add t0, s1, 32
	ld t0, 0(t0)
	add t0, t0, -1
	add t1, s1, 32
	sd t0, 0(t1)
	li t0, 16
	sub t0, s1, t0
	ld a0, 0(t0)
	call putchar
	j .L1465
.L1467:
	mv s1, s2
.L1468:
	ld t0, 0(s1)
	sext.w t1, t0
	bnez t1, .L1690
.L1469:
	add t1, s1, -24
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1689
.L1470:
	li t1, 16
	sub t1, s1, t1
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1688
.L1471:
	li t1, 8
	sub t1, s1, t1
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1687
.L1472:
	sext.w t1, t0
	bnez t1, .L1686
.L1473:
	add t0, s1, 8
	ld t0, 0(t0)
	sext.w t1, t0
	bnez t1, .L1685
.L1474:
	add t0, s1, 16
	ld t0, 0(t0)
	sext.w t1, t0
	beqz t1, .L1476
	add t0, t0, -1
	add t1, s1, 16
	sd t0, 0(t1)
	j .L1474
.L1476:
	add t0, s1, 40
.L1477:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1491
.L1478:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1490
.L1479:
	add t1, t0, 16
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1489
.L1480:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1488
.L1481:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1487
.L1482:
	add t1, t0, 40
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1486
.L1483:
	add t1, t0, 48
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1485
	add t1, t1, -1
	add t2, t0, 48
	sd t1, 0(t2)
	j .L1483
.L1485:
	add t0, t0, 72
	j .L1477
.L1486:
	add t1, t1, -1
	add t2, t0, 40
	sd t1, 0(t2)
	j .L1482
.L1487:
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L1481
.L1488:
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L1480
.L1489:
	add t1, t1, -1
	add t2, t0, 16
	sd t1, 0(t2)
	j .L1479
.L1490:
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L1478
.L1491:
	add t0, t0, -72
.L1492:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1494
	add t0, t0, -72
	j .L1492
.L1494:
	add t0, t0, 72
.L1495:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1499
.L1496:
	add t1, t0, 40
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1498
	add t1, t1, -1
	add t2, t0, 40
	sd t1, 0(t2)
	j .L1496
.L1498:
	add t0, t0, 72
	j .L1495
.L1499:
	add t0, t0, -72
.L1500:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1502
	add t0, t0, -72
	j .L1500
.L1502:
	add t2, t0, 8
	ld t0, 0(t2)
	add t0, t0, 11
	sd t0, 0(t2)
.L1503:
	ld t0, 0(t2)
	sext.w t1, t0
	beqz t1, .L1508
	add t0, t0, -1
	sd t0, 0(t2)
	mv t0, t2
.L1506:
	ld t1, 0(t0)
	add t2, t0, 72
	sext.w t3, t1
	beqz t3, .L1503
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, 72
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, 72
	sd t1, 0(t2)
	j .L1506
.L1508:
	add t1, t2, 32
	ld t0, 0(t1)
	add t0, t0, 1
	sd t0, 0(t1)
	add t1, t2, 104
	ld t0, 0(t1)
	add t0, t0, 1
	sd t0, 0(t1)
	li t0, 8
	sub t0, t2, t0
.L1509:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1511
	add t0, t0, -72
	j .L1509
.L1511:
	add t0, t0, 56
.L1512:
	ld t1, 0(t0)
	add t2, t0, -56
	sext.w t3, t1
	beqz t3, .L1514
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -56
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -56
	sd t1, 0(t2)
	j .L1512
.L1514:
	mv t0, t2
.L1515:
	ld t1, 0(t0)
	add t2, t0, 56
	sext.w t3, t1
	beqz t3, .L1536
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, 56
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, 56
	sd t1, 0(t2)
.L1517:
	sext.w t2, t1
	beqz t2, .L1519
	add t1, t1, -1
	add t2, t0, 56
	sd t1, 0(t2)
	j .L1517
.L1519:
	add t0, t0, 72
.L1520:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1522
	add t0, t0, 72
	j .L1520
.L1522:
	li t1, 72
	sub t0, t0, t1
.L1523:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1515
	add t0, t0, 56
.L1525:
	ld t1, 0(t0)
	add t2, t0, -48
	sext.w t3, t1
	beqz t3, .L1527
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -48
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -48
	sd t1, 0(t2)
	j .L1525
.L1527:
	mv t0, t2
.L1528:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1535
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 48
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L1530:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1534
.L1531:
	add t1, t0, 56
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1533
	add t1, t1, -1
	add t2, t0, 56
	sd t1, 0(t2)
	j .L1531
.L1533:
	add t1, t1, 1
	add t2, t0, 56
	sd t1, 0(t2)
	add t0, t0, 80
	j .L1528
.L1534:
	add t0, t0, -72
	j .L1530
.L1535:
	li t1, 80
	sub t0, t0, t1
	j .L1523
.L1536:
	mv t0, t2
.L1537:
	ld t1, 0(t0)
	add t2, t0, -56
	sext.w t3, t1
	beqz t3, .L1539
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -56
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -56
	sd t1, 0(t2)
	j .L1537
.L1539:
	mv t1, t2
.L1540:
	ld t0, 0(t1)
	add t2, t1, 56
	sext.w t3, t0
	beqz t3, .L1580
	add t0, t0, -1
	sd t0, 0(t1)
	add t0, t1, 56
	ld t0, 0(t0)
	add t0, t0, 1
	add t2, t1, 56
	sd t0, 0(t2)
	add t0, t1, 72
.L1542:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1550
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 40
.L1544:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L1546
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L1544
.L1546:
	mv t0, t2
.L1547:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1549
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1547
.L1549:
	add t0, t0, 64
	j .L1542
.L1550:
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1551:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1556
	add t0, t0, 40
.L1553:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1555
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1553
.L1555:
	add t0, t0, -112
	j .L1551
.L1556:
	add t0, t0, 72
.L1557:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1559
	add t0, t0, 72
	j .L1557
.L1559:
	li t1, 72
	sub t1, t0, t1
.L1560:
	ld t2, 0(t1)
	add t0, t1, 56
	sext.w t3, t2
	beqz t3, .L1576
.L1561:
	add t3, t1, 8
	ld t3, 0(t3)
	sext.w t4, t3
	beqz t4, .L1563
	add t3, t3, -1
	add t4, t1, 8
	sd t3, 0(t4)
	j .L1561
.L1563:
	add t2, t2, -1
	sd t2, 0(t1)
.L1564:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1572
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 48
	sub t0, t0, t1
.L1566:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L1568
	add t2, t0, -8
	ld t2, 0(t2)
	add t2, t2, -1
	add t3, t0, -8
	sd t2, 0(t3)
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1566
.L1568:
	mv t0, t2
.L1569:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1571
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1569
.L1571:
	add t0, t0, 56
	j .L1564
.L1572:
	add t0, t0, -48
.L1573:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1575
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 48
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1573
.L1575:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t1, t0, t1
	j .L1560
.L1576:
	add t0, t1, 56
	ld t0, 0(t0)
	add t0, t0, -1
	add t2, t1, 56
	sd t0, 0(t2)
.L1577:
	add t0, t1, 24
	ld t0, 0(t0)
	sext.w t2, t0
	beqz t2, .L1579
	add t0, t0, -1
	add t2, t1, 24
	sd t0, 0(t2)
	j .L1577
.L1579:
	add t0, t0, 1
	add t2, t1, 24
	sd t0, 0(t2)
	j .L1540
.L1580:
	add t0, t0, 1
	sd t0, 0(t1)
	mv t0, t2
.L1582:
	ld t1, 0(t0)
	add t2, t0, -56
	sext.w t3, t1
	beqz t3, .L1584
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -56
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -56
	sd t1, 0(t2)
	j .L1582
.L1584:
	add t1, t1, 1
	sd t1, 0(t0)
	mv t0, t2
.L1586:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1684
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 56
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 72
.L1588:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1593
	add t0, t0, 40
.L1590:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1592
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1590
.L1592:
	add t0, t0, 32
	j .L1588
.L1593:
	add t1, t0, -72
	mv t0, t1
.L1595:
	ld t1, 0(t0)
	add t2, t0, 8
	sext.w t3, t1
	beqz t3, .L1610
.L1596:
	add t2, t0, 8
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L1598
	add t2, t2, -1
	add t3, t0, 8
	sd t2, 0(t3)
	j .L1596
.L1598:
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 56
.L1599:
	ld t2, 0(t0)
	mv t1, t0
	li t0, 48
	sub t0, t1, t0
	sext.w t3, t2
	bnez t3, .L1603
.L1600:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1602
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 48
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1600
.L1602:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t0, t0, t1
	j .L1595
.L1603:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, -56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1604:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L1606
	add t2, t0, -8
	ld t2, 0(t2)
	add t2, t2, -1
	add t3, t0, -8
	sd t2, 0(t3)
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1604
.L1606:
	mv t0, t2
.L1607:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1609
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1607
.L1609:
	add t0, t0, 56
	j .L1599
.L1610:
	mv t1, t0
	add t0, t1, 8
	ld t0, 0(t0)
	add t0, t0, 5
	add t1, t1, 8
	sd t0, 0(t1)
.L1612:
	ld t0, 0(t2)
	sext.w t1, t0
	beqz t1, .L1617
	add t0, t0, -1
	sd t0, 0(t2)
	mv t0, t2
.L1615:
	ld t1, 0(t0)
	add t2, t0, 72
	sext.w t3, t1
	beqz t3, .L1612
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, 72
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, 72
	sd t1, 0(t2)
	j .L1615
.L1617:
	add t1, t2, 32
	ld t0, 0(t1)
	add t0, t0, 1
	sd t0, 0(t1)
	li t0, 8
	sub t0, t2, t0
.L1618:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1620
	add t0, t0, -72
	j .L1618
.L1620:
	add t0, t0, 72
.L1621:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1670
	add t0, t0, 40
.L1623:
	ld t1, 0(t0)
	add t2, t0, -40
	sext.w t3, t1
	beqz t3, .L1625
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -40
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -40
	sd t1, 0(t2)
	j .L1623
.L1625:
	add t1, t1, 1
	sd t1, 0(t0)
	mv t0, t2
.L1627:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 56
	sext.w t3, t2
	beqz t3, .L1642
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 40
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
.L1629:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1631
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1629
.L1631:
	li t1, 56
	sub t0, t0, t1
.L1632:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1627
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1634:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1641
.L1635:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1637
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L1635
.L1637:
	add t1, t1, 1
	add t2, t0, 32
	sd t1, 0(t2)
	add t0, t0, 72
.L1638:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1640
	add t0, t0, 72
	j .L1638
.L1640:
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1632
.L1641:
	add t0, t0, -72
	j .L1634
.L1642:
	add t2, t2, 1
	sd t2, 0(t1)
.L1643:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1645
	add t1, t1, -1
	sd t1, 0(t0)
	li t1, 56
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	j .L1643
.L1645:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, -56
.L1646:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1663
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 56
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 40
.L1648:
	ld t1, 0(t0)
	add t2, t0, -40
	sext.w t3, t1
	beqz t3, .L1650
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -40
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -40
	sd t1, 0(t2)
	j .L1648
.L1650:
	mv t0, t2
.L1651:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1646
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1653:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1662
.L1654:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1656
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L1654
.L1656:
	add t1, t1, 1
	add t2, t0, 24
	sd t1, 0(t2)
	add t0, t0, 72
.L1657:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1661
.L1658:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1660
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L1658
.L1660:
	add t1, t1, 1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L1651
.L1661:
	add t0, t0, 72
	j .L1657
.L1662:
	li t1, 72
	sub t0, t0, t1
	j .L1653
.L1663:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 8
.L1664:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1669
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, -8
.L1666:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1668
	add t0, t0, 72
	j .L1666
.L1668:
	add t0, t0, -64
	j .L1664
.L1669:
	add t0, t0, 64
	j .L1621
.L1670:
	li t1, 72
	sub t0, t0, t1
.L1671:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1683
.L1672:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1674
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L1672
.L1674:
	add t2, t0, 8
	ld t0, 0(t2)
	add t0, t0, 5
	sd t0, 0(t2)
.L1675:
	ld t0, 0(t2)
	sext.w t1, t0
	beqz t1, .L1680
	add t0, t0, -1
	sd t0, 0(t2)
	mv t0, t2
.L1678:
	ld t1, 0(t0)
	add t2, t0, 72
	sext.w t3, t1
	beqz t3, .L1675
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, 72
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, 72
	sd t1, 0(t2)
	j .L1678
.L1680:
	add t1, t2, 32
	ld t0, 0(t1)
	add t0, t0, -1
	sd t0, 0(t1)
	li t0, 8
	sub t0, t2, t0
.L1681:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1586
	li t1, 72
	sub t0, t0, t1
	j .L1681
.L1683:
	add t0, t0, -72
	j .L1671
.L1684:
	add t1, t0, 24
	j .L63
.L1685:
	add t0, t0, -1
	add t1, s1, 8
	sd t0, 0(t1)
	j .L1473
.L1686:
	add t0, t0, -1
	sd t0, 0(s1)
	j .L1472
.L1687:
	add t1, t1, -1
	li t2, 8
	sub t2, s1, t2
	sd t1, 0(t2)
	j .L1471
.L1688:
	add t1, t1, -1
	li t2, 16
	sub t2, s1, t2
	sd t1, 0(t2)
	j .L1470
.L1689:
	add t1, t1, -1
	add t2, s1, -24
	sd t1, 0(t2)
	j .L1469
.L1690:
	add t0, t0, -1
	sd t0, 0(s1)
	add t0, s1, -56
	ld a0, 0(t0)
	call putchar
	j .L1468
.L1691:
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1692:
	add t1, t0, 16
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L307
	add t1, t1, -1
	add t2, t0, 16
	sd t1, 0(t2)
	j .L1692
.L1694:
	add t0, t0, -1
	sd t0, 0(t1)
	j .L64
.L1695:
	add t0, t1, -32
	ld a0, 0(t0)
	call putchar
.L1696:
	ld t0, 0(s1)
	sext.w t0, t0
	beqz t0, .L1700
.L1697:
	add t0, s1, 48
	ld t0, 0(t0)
	sext.w t1, t0
	beqz t1, .L1699
	add t0, t0, -1
	add t1, s1, 48
	sd t0, 0(t1)
	j .L1697
.L1699:
	add s1, s1, 72
	j .L1696
.L1700:
	add t0, s1, -72
.L1701:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1703
	add t0, t0, -72
	j .L1701
.L1703:
	add t2, t0, 8
	ld t0, 0(t2)
	add t0, t0, 10
	sd t0, 0(t2)
.L1704:
	ld t0, 0(t2)
	sext.w t1, t0
	beqz t1, .L1709
	add t0, t0, -1
	sd t0, 0(t2)
	mv t0, t2
.L1707:
	ld t1, 0(t0)
	add t2, t0, 72
	sext.w t3, t1
	beqz t3, .L1704
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, 72
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, 72
	sd t1, 0(t2)
	j .L1707
.L1709:
	add t1, t2, 40
	ld t0, 0(t1)
	add t0, t0, 1
	sd t0, 0(t1)
	add t1, t2, 112
	ld t0, 0(t1)
	add t0, t0, 1
	sd t0, 0(t1)
	li t0, 8
	sub t0, t2, t0
.L1710:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1712
	add t0, t0, -72
	j .L1710
.L1712:
	add t0, t0, 64
.L1713:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1715
	add t1, t1, -1
	sd t1, 0(t0)
	li t1, 64
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1713
.L1715:
	add t0, t0, -64
.L1716:
	ld t1, 0(t0)
	add t2, t0, 64
	sext.w t3, t1
	beqz t3, .L1737
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, 64
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, 64
	sd t1, 0(t2)
.L1718:
	sext.w t2, t1
	beqz t2, .L1720
	add t1, t1, -1
	add t2, t0, 64
	sd t1, 0(t2)
	j .L1718
.L1720:
	add t0, t0, 72
.L1721:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1723
	add t0, t0, 72
	j .L1721
.L1723:
	add t0, t0, -72
.L1724:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1716
	add t0, t0, 64
.L1726:
	ld t1, 0(t0)
	add t2, t0, -56
	sext.w t3, t1
	beqz t3, .L1728
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -56
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -56
	sd t1, 0(t2)
	j .L1726
.L1728:
	mv t0, t2
.L1729:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1736
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L1731:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1735
.L1732:
	add t1, t0, 64
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1734
	add t1, t1, -1
	add t2, t0, 64
	sd t1, 0(t2)
	j .L1732
.L1734:
	add t1, t1, 1
	add t2, t0, 64
	sd t1, 0(t2)
	add t0, t0, 80
	j .L1729
.L1735:
	add t0, t0, -72
	j .L1731
.L1736:
	add t0, t0, -80
	j .L1724
.L1737:
	mv t0, t2
.L1738:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1740
	add t1, t1, -1
	sd t1, 0(t0)
	li t1, 64
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1738
.L1740:
	add t1, t0, -64
.L1741:
	ld t0, 0(t1)
	add t2, t1, 64
	sext.w t3, t0
	beqz t3, .L1781
	add t0, t0, -1
	sd t0, 0(t1)
	add t0, t1, 64
	ld t0, 0(t0)
	add t0, t0, 1
	add t2, t1, 64
	sd t0, 0(t2)
	add t0, t1, 72
.L1743:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1751
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 48
.L1745:
	ld t1, 0(t0)
	add t2, t0, -40
	sext.w t3, t1
	beqz t3, .L1747
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -40
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -40
	sd t1, 0(t2)
	j .L1745
.L1747:
	mv t0, t2
.L1748:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1750
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1748
.L1750:
	add t0, t0, 64
	j .L1743
.L1751:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1752:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1757
	add t0, t0, 48
.L1754:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1756
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1754
.L1756:
	add t0, t0, -120
	j .L1752
.L1757:
	add t0, t0, 72
.L1758:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1760
	add t0, t0, 72
	j .L1758
.L1760:
	add t1, t0, -72
.L1761:
	ld t2, 0(t1)
	add t0, t1, 64
	sext.w t3, t2
	beqz t3, .L1777
.L1762:
	add t3, t1, 8
	ld t3, 0(t3)
	sext.w t4, t3
	beqz t4, .L1764
	add t3, t3, -1
	add t4, t1, 8
	sd t3, 0(t4)
	j .L1762
.L1764:
	add t2, t2, -1
	sd t2, 0(t1)
.L1765:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1773
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -64
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 56
	sub t0, t0, t1
.L1767:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L1769
	add t2, t0, -8
	ld t2, 0(t2)
	add t2, t2, -1
	add t3, t0, -8
	sd t2, 0(t3)
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1767
.L1769:
	mv t0, t2
.L1770:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1772
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1770
.L1772:
	add t0, t0, 64
	j .L1765
.L1773:
	add t0, t0, -56
.L1774:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1776
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1774
.L1776:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t1, t0, t1
	j .L1761
.L1777:
	add t0, t1, 64
	ld t0, 0(t0)
	add t0, t0, -1
	add t2, t1, 64
	sd t0, 0(t2)
.L1778:
	add t0, t1, 24
	ld t0, 0(t0)
	sext.w t2, t0
	beqz t2, .L1780
	add t0, t0, -1
	add t2, t1, 24
	sd t0, 0(t2)
	j .L1778
.L1780:
	add t0, t0, 1
	add t2, t1, 24
	sd t0, 0(t2)
	j .L1741
.L1781:
	add t0, t0, 1
	sd t0, 0(t1)
	mv t0, t2
.L1783:
	ld t1, 0(t0)
	add t2, t0, -64
	sext.w t3, t1
	beqz t3, .L1785
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -64
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -64
	sd t1, 0(t2)
	j .L1783
.L1785:
	add t1, t1, 1
	sd t1, 0(t0)
	mv t0, t2
.L1787:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1886
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 64
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 72
.L1789:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1794
	add t0, t0, 48
.L1791:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1793
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1791
.L1793:
	add t0, t0, 24
	j .L1789
.L1794:
	add t1, t0, -72
	mv t0, t1
.L1796:
	ld t1, 0(t0)
	add t2, t0, 8
	sext.w t3, t1
	beqz t3, .L1811
.L1797:
	add t2, t0, 8
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L1799
	add t2, t2, -1
	add t3, t0, 8
	sd t2, 0(t3)
	j .L1797
.L1799:
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 64
.L1800:
	ld t2, 0(t0)
	mv t1, t0
	li t0, 56
	sub t0, t1, t0
	sext.w t3, t2
	bnez t3, .L1804
.L1801:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1803
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1801
.L1803:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t0, t0, t1
	j .L1796
.L1804:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, -64
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1805:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L1807
	add t2, t0, -8
	ld t2, 0(t2)
	add t2, t2, -1
	add t3, t0, -8
	sd t2, 0(t3)
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1805
.L1807:
	mv t0, t2
.L1808:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1810
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1808
.L1810:
	add t0, t0, 64
	j .L1800
.L1811:
	mv t1, t0
	add t0, t1, 8
	ld t0, 0(t0)
	add t0, t0, 5
	add t1, t1, 8
	sd t0, 0(t1)
.L1813:
	ld t0, 0(t2)
	sext.w t1, t0
	beqz t1, .L1818
	add t0, t0, -1
	sd t0, 0(t2)
	mv t0, t2
.L1816:
	ld t1, 0(t0)
	add t2, t0, 72
	sext.w t3, t1
	beqz t3, .L1813
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, 72
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, 72
	sd t1, 0(t2)
	j .L1816
.L1818:
	add t1, t2, 40
	ld t0, 0(t1)
	add t0, t0, 1
	sd t0, 0(t1)
	add t1, t2, 256
	ld t0, 0(t1)
	add t0, t0, 1
	sd t0, 0(t1)
	add t0, t2, 208
.L1819:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1821
	add t0, t0, -72
	j .L1819
.L1821:
	add t0, t0, 72
.L1822:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1872
	add t0, t0, 48
.L1824:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1826
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -48
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	j .L1824
.L1826:
	add t1, t1, 1
	sd t1, 0(t0)
	li t1, 48
	sub t1, t0, t1
	mv t0, t1
.L1828:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 64
	sext.w t3, t2
	beqz t3, .L1843
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 48
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
.L1830:
	ld t1, 0(t0)
	add t2, t0, -64
	sext.w t3, t1
	beqz t3, .L1832
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -64
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -64
	sd t1, 0(t2)
	j .L1830
.L1832:
	mv t0, t2
.L1833:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1828
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 64
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1835:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1842
.L1836:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1838
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L1836
.L1838:
	add t1, t1, 1
	add t2, t0, 32
	sd t1, 0(t2)
	add t0, t0, 72
.L1839:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1841
	add t0, t0, 72
	j .L1839
.L1841:
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1833
.L1842:
	li t1, 72
	sub t0, t0, t1
	j .L1835
.L1843:
	add t2, t2, 1
	sd t2, 0(t1)
.L1844:
	ld t1, 0(t0)
	add t2, t0, -64
	sext.w t3, t1
	beqz t3, .L1846
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -64
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -64
	sd t1, 0(t2)
	j .L1844
.L1846:
	add t1, t1, 1
	sd t1, 0(t0)
	mv t0, t2
.L1848:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1865
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 64
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 48
.L1850:
	ld t1, 0(t0)
	add t2, t0, -48
	sext.w t3, t1
	beqz t3, .L1852
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -48
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -48
	sd t1, 0(t2)
	j .L1850
.L1852:
	mv t0, t2
.L1853:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1848
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 48
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1855:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1864
.L1856:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1858
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L1856
.L1858:
	add t1, t1, 1
	add t2, t0, 24
	sd t1, 0(t2)
	add t0, t0, 72
.L1859:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1863
.L1860:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1862
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L1860
.L1862:
	add t1, t1, 1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L1853
.L1863:
	add t0, t0, 72
	j .L1859
.L1864:
	add t0, t0, -72
	j .L1855
.L1865:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 8
.L1866:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1871
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, -8
.L1868:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1870
	add t0, t0, 72
	j .L1868
.L1870:
	add t0, t0, -64
	j .L1866
.L1871:
	add t0, t0, 64
	j .L1822
.L1872:
	add t0, t0, -72
.L1873:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1885
.L1874:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1876
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L1874
.L1876:
	add t2, t0, 8
	ld t0, 0(t2)
	add t1, t0, 4
	sd t1, 0(t2)
	add t0, t0, 5
	sd t0, 0(t2)
.L1877:
	ld t0, 0(t2)
	sext.w t1, t0
	beqz t1, .L1882
	add t0, t0, -1
	sd t0, 0(t2)
	mv t0, t2
.L1880:
	ld t1, 0(t0)
	add t2, t0, 72
	sext.w t3, t1
	beqz t3, .L1877
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, 72
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, 72
	sd t1, 0(t2)
	j .L1880
.L1882:
	add t1, t2, 40
	ld t0, 0(t1)
	add t0, t0, -1
	sd t0, 0(t1)
	add t1, t2, 256
	ld t0, 0(t1)
	add t0, t0, -1
	sd t0, 0(t1)
	add t0, t2, 208
.L1883:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1787
	li t1, 72
	sub t0, t0, t1
	j .L1883
.L1885:
	add t0, t0, -72
	j .L1873
.L1886:
	add t0, t0, 24
	j .L37
.L1887:
	add t0, t0, -72
	j .L44
.L1888:
	li a0, 0
	ld s1, 0(sp)
	ld s2, 8(sp)
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.L1890:
	add t0, t0, -72
	j .L17
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
