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
	bnez t1, .L1907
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
	add t1, t0, 72
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, 72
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
.L34:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1905
	add t0, t0, 48
.L36:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L40
.L37:
	add t1, t0, 56
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L39
	add t1, t1, -1
	add t2, t0, 56
	sd t1, 0(t2)
	j .L37
.L39:
	add t0, t0, 72
	j .L36
.L40:
	add t0, t0, -72
.L41:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1904
.L42:
	add t1, t0, 56
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L44
	add t1, t1, -1
	add t2, t0, 56
	sd t1, 0(t2)
	j .L42
.L44:
	add t1, t1, 1
	add t2, t0, 56
	sd t1, 0(t2)
	add t0, t0, 8
	ld t1, 0(t0)
	add t1, t1, 4
	sd t1, 0(t0)
.L45:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L50
	add t1, t1, -1
	sd t1, 0(t0)
.L47:
	ld t1, 0(t0)
	add t2, t0, 72
	sext.w t3, t1
	beqz t3, .L49
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, 72
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, 72
	sd t1, 0(t2)
	j .L47
.L49:
	mv t0, t2
	j .L45
.L50:
	add t3, t0, 48
	ld t2, 0(t3)
	add t2, t2, 1
	sd t2, 0(t3)
	add t1, t1, 7
	sd t1, 0(t0)
.L51:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L56
	add t1, t1, -1
	sd t1, 0(t0)
.L53:
	ld t1, 0(t0)
	add t2, t0, 72
	sext.w t3, t1
	beqz t3, .L55
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, 72
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, 72
	sd t1, 0(t2)
	j .L53
.L55:
	mv t0, t2
	j .L51
.L56:
	add t2, t0, 48
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t0, t0, t1
.L57:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L59
	add t0, t0, -72
	j .L57
.L59:
	add t1, t0, 24
.L60:
	ld t0, 0(t1)
	add s1, t1, 48
	sext.w t2, t0
	beqz t2, .L1712
.L61:
	sext.w t2, t0
	bnez t2, .L1711
.L62:
	ld t0, 0(s1)
	sext.w t0, t0
	beqz t0, .L70
	add t0, s1, 56
.L64:
	ld t1, 0(t0)
	add t2, t0, -48
	sext.w t3, t1
	beqz t3, .L66
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -48
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -48
	sd t1, 0(t2)
	j .L64
.L66:
	mv t0, t2
.L67:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L69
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
	j .L67
.L69:
	add s1, t0, 64
	j .L62
.L70:
	add t0, s1, -72
.L71:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L73
	add t0, t0, -72
	j .L71
.L73:
	add t0, t0, 72
.L74:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L82
	add t0, t0, 64
.L76:
	ld t1, 0(t0)
	add t2, t0, -56
	sext.w t3, t1
	beqz t3, .L78
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -56
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -56
	sd t1, 0(t2)
	j .L76
.L78:
	mv t0, t2
.L79:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L81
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
	j .L79
.L81:
	add t0, t0, 64
	j .L74
.L82:
	add t0, t0, -72
.L83:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L85
	li t1, 72
	sub t0, t0, t1
	j .L83
.L85:
	add t0, t0, 56
.L86:
	ld t1, 0(t0)
	add t2, t0, -56
	sext.w t3, t1
	beqz t3, .L88
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -56
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -56
	sd t1, 0(t2)
	j .L86
.L88:
	mv t0, t2
.L89:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L91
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
	j .L89
.L91:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, 15
	sd t1, 0(t0)
.L92:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L117
.L93:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 72
	sext.w t3, t2
	bnez t3, .L93
	mv t0, t1
	add t1, t2, 1
	sd t1, 0(t0)
.L96:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L116
.L97:
	add t1, t0, 16
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L115
.L98:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L114
.L99:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L113
.L100:
	add t1, t0, 40
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L112
.L101:
	add t1, t0, 48
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L111
.L102:
	add t1, t0, 56
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L110
.L103:
	add t1, t0, 64
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L109
.L104:
	add t1, t0, 72
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L108
.L105:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L107
	add t0, t0, -72
	j .L105
.L107:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, -1
	sd t1, 0(t0)
	j .L92
.L108:
	add t1, t1, -1
	add t2, t0, 72
	sd t1, 0(t2)
	j .L104
.L109:
	add t1, t1, -1
	add t2, t0, 64
	sd t1, 0(t2)
	j .L103
.L110:
	add t1, t1, -1
	add t2, t0, 56
	sd t1, 0(t2)
	j .L102
.L111:
	add t1, t1, -1
	add t2, t0, 48
	sd t1, 0(t2)
	j .L101
.L112:
	add t1, t1, -1
	add t2, t0, 40
	sd t1, 0(t2)
	j .L100
.L113:
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L99
.L114:
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L98
.L115:
	add t1, t1, -1
	add t2, t0, 16
	sd t1, 0(t2)
	j .L97
.L116:
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L96
.L117:
	add t1, t1, 1
	sd t1, 0(t0)
.L118:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L120
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
	j .L118
.L120:
	add t0, t0, -72
.L121:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L123
	add t0, t0, -72
	j .L121
.L123:
	add t0, t0, 72
.L124:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L153
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 40
.L126:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L128
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L126
.L128:
	mv t0, t2
.L129:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L142
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L131:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L139
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 16
.L133:
	ld t1, 0(t0)
	add t2, t0, -16
	sext.w t3, t1
	beqz t3, .L135
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -16
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -16
	sd t1, 0(t2)
	j .L133
.L135:
	mv t0, t2
.L136:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L138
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
	j .L136
.L138:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 72
	j .L131
.L139:
	add t0, t0, -64
.L140:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L129
	add t0, t0, -72
	j .L140
.L142:
	add t0, t0, 72
.L143:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L145
	add t0, t0, 72
	j .L143
.L145:
	li t1, 72
	sub t0, t0, t1
.L146:
	ld t1, 0(t0)
	add t0, t0, 8
	sext.w t1, t1
	beqz t1, .L150
.L147:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L149
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L147
.L149:
	add t0, t0, -80
	j .L146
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
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 56
	j .L124
.L153:
	add t0, t0, -72
.L154:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L170
.L155:
	add t2, t0, 8
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L157
	add t2, t2, -1
	add t3, t0, 8
	sd t2, 0(t3)
	j .L155
.L157:
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 32
.L158:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L166
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 24
	sub t0, t0, t1
.L160:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L162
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
	j .L160
.L162:
	mv t0, t2
.L163:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L165
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L163
.L165:
	add t0, t0, 32
	j .L158
.L166:
	add t0, t0, -24
.L167:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L169
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L167
.L169:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t0, t0, t1
	j .L154
.L170:
	add t0, t0, 72
.L171:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L173
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
	j .L171
.L173:
	add t0, t0, -72
.L174:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L176
	add t0, t0, -72
	j .L174
.L176:
	add t0, t0, 72
.L177:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L206
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 48
.L179:
	ld t1, 0(t0)
	add t2, t0, -40
	sext.w t3, t1
	beqz t3, .L181
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -40
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -40
	sd t1, 0(t2)
	j .L179
.L181:
	mv t0, t2
.L182:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L195
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L184:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L192
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 24
.L186:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L188
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -24
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -24
	sd t1, 0(t2)
	j .L186
.L188:
	mv t0, t2
.L189:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L191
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
	j .L189
.L191:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 72
	j .L184
.L192:
	add t0, t0, -64
.L193:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L182
	add t0, t0, -72
	j .L193
.L195:
	add t0, t0, 72
.L196:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L198
	add t0, t0, 72
	j .L196
.L198:
	add t0, t0, -72
.L199:
	ld t1, 0(t0)
	add t0, t0, 16
	sext.w t1, t1
	beqz t1, .L203
.L200:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L202
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L200
.L202:
	add t0, t0, -88
	j .L199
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
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 48
	j .L177
.L206:
	add t0, t0, -72
.L207:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L223
.L208:
	add t2, t0, 8
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L210
	add t2, t2, -1
	add t3, t0, 8
	sd t2, 0(t3)
	j .L208
.L210:
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 32
.L211:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L219
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 24
	sub t0, t0, t1
.L213:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L215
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
	j .L213
.L215:
	mv t0, t2
.L216:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L218
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L216
.L218:
	add t0, t0, 32
	j .L211
.L219:
	add t0, t0, -24
.L220:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L222
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L220
.L222:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t0, t0, t1
	j .L207
.L223:
	add t0, t0, 72
.L224:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L229
	add t0, t0, 32
.L226:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L228
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -288
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L226
.L228:
	add t0, t0, 40
	j .L224
.L229:
	add t0, t0, -72
.L230:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L232
	add t0, t0, -72
	j .L230
.L232:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, 15
	sd t1, 0(t0)
.L233:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L240
.L234:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L236
	add t0, t0, 72
	j .L234
.L236:
	add t2, t0, -72
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 144
	sub t0, t0, t1
.L237:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L239
	add t0, t0, -72
	j .L237
.L239:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, -1
	sd t1, 0(t0)
	j .L233
.L240:
	add t1, t1, 1
	sd t1, 0(t0)
	add t2, t0, 168
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 144
.L241:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L243
	li t1, 72
	sub t0, t0, t1
	j .L241
.L243:
	add t0, t0, 72
.L244:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L295
	add t0, t0, 24
.L246:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L248
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -24
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -24
	sd t1, 0(t2)
	j .L246
.L248:
	mv t6, t2
	mv t2, t1
	mv t1, t6
	add t2, t2, 1
	sd t2, 0(t0)
.L250:
	ld t2, 0(t1)
	add t0, t1, 32
	sext.w t3, t2
	beqz t3, .L266
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 24
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
.L252:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L254
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L252
.L254:
	mv t0, t2
.L255:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L265
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L257:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L264
.L258:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L260
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L258
.L260:
	add t1, t1, 1
	add t2, t0, 32
	sd t1, 0(t2)
	add t0, t0, 72
.L261:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L263
	add t0, t0, 72
	j .L261
.L263:
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L255
.L264:
	li t1, 72
	sub t0, t0, t1
	j .L257
.L265:
	mv t1, t0
	j .L250
.L266:
	add t2, t2, 1
	sd t2, 0(t1)
.L267:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L269
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L267
.L269:
	mv t6, t0
	mv t0, t1
	mv t1, t6
	mv t6, t2
	mv t2, t0
	mv t0, t6
	add t2, t2, 1
	sd t2, 0(t1)
.L271:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L288
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 24
.L273:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L275
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -24
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -24
	sd t1, 0(t2)
	j .L273
.L275:
	mv t0, t2
.L276:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L271
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L278:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L287
.L279:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L281
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L279
.L281:
	add t1, t1, 1
	add t2, t0, 24
	sd t1, 0(t2)
	add t0, t0, 72
.L282:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L286
.L283:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L285
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L283
.L285:
	add t1, t1, 1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L276
.L286:
	add t0, t0, 72
	j .L282
.L287:
	add t0, t0, -72
	j .L278
.L288:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 8
.L289:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L294
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, -8
.L291:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L293
	add t0, t0, 72
	j .L291
.L293:
	li t1, 64
	sub t0, t0, t1
	j .L289
.L294:
	add t0, t0, 64
	j .L244
.L295:
	add t0, t0, -72
.L296:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L298
	add t0, t0, -72
	j .L296
.L298:
	add t0, t0, -56
.L299:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L301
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
	j .L299
.L301:
	add t2, t0, 72
	ld t1, 0(t2)
	add t3, t1, 19
	sd t3, 0(t2)
	add t1, t1, 26
	sd t1, 0(t2)
	add t0, t0, 88
.L302:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L304
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L302
.L304:
	mv t0, t2
.L305:
	ld t1, 0(t0)
	add t3, t0, 16
	sext.w t2, t1
	bnez t2, .L1708
.L306:
	ld t0, 0(t3)
	sext.w t0, t0
	beqz t0, .L1477
	add t1, t3, -56
	ld t0, 0(t1)
	add t0, t0, 1
	sd t0, 0(t1)
	li t0, 64
	sub t0, t3, t0
.L308:
	ld t2, 0(t0)
	add t1, t0, 8
	sext.w t3, t2
	beqz t3, .L313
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
.L310:
	add t2, t0, 8
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L312
	add t2, t2, -1
	add t3, t0, 8
	sd t2, 0(t3)
	j .L310
.L312:
	mv t0, t1
	j .L308
.L313:
	mv t0, t1
.L314:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L319
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, -16
.L316:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L318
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
	j .L316
.L318:
	add t0, t0, 24
	j .L314
.L319:
	add t0, t0, 104
.L320:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L328
.L321:
	add t1, t0, 16
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L327
.L322:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L326
.L323:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L325
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L323
.L325:
	add t0, t0, 72
	j .L320
.L326:
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L322
.L327:
	add t1, t1, -1
	add t2, t0, 16
	sd t1, 0(t2)
	j .L321
.L328:
	add t0, t0, -72
.L329:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1476
.L330:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L332
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L330
.L332:
	add t0, t0, 72
.L333:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L341
	add t0, t0, 40
.L335:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L337
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L335
.L337:
	mv t0, t2
.L338:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L340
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
	j .L338
.L340:
	add t0, t0, 64
	j .L333
.L341:
	add t0, t0, -72
.L342:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L344
	add t0, t0, -72
	j .L342
.L344:
	add t0, t0, 72
.L345:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L350
	add t0, t0, 16
.L347:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L349
	add t1, t1, -1
	sd t1, 0(t0)
	li t1, 72
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L347
.L349:
	add t0, t0, 56
	j .L345
.L350:
	add t0, t0, -72
.L351:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L353
	add t0, t0, -72
	j .L351
.L353:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, 15
	sd t1, 0(t0)
.L354:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L379
.L355:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 72
	sext.w t3, t2
	bnez t3, .L355
	mv t0, t1
	add t1, t2, 1
	sd t1, 0(t0)
.L358:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L378
.L359:
	add t1, t0, 16
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L377
.L360:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L376
.L361:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L375
.L362:
	add t1, t0, 40
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L374
.L363:
	add t1, t0, 48
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L373
.L364:
	add t1, t0, 56
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L372
.L365:
	add t1, t0, 64
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L371
.L366:
	add t1, t0, 72
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L370
.L367:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L369
	add t0, t0, -72
	j .L367
.L369:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, -1
	sd t1, 0(t0)
	j .L354
.L370:
	add t1, t1, -1
	add t2, t0, 72
	sd t1, 0(t2)
	j .L366
.L371:
	add t1, t1, -1
	add t2, t0, 64
	sd t1, 0(t2)
	j .L365
.L372:
	add t1, t1, -1
	add t2, t0, 56
	sd t1, 0(t2)
	j .L364
.L373:
	add t1, t1, -1
	add t2, t0, 48
	sd t1, 0(t2)
	j .L363
.L374:
	add t1, t1, -1
	add t2, t0, 40
	sd t1, 0(t2)
	j .L362
.L375:
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L361
.L376:
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L360
.L377:
	add t1, t1, -1
	add t2, t0, 16
	sd t1, 0(t2)
	j .L359
.L378:
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L358
.L379:
	add t1, t1, 1
	sd t1, 0(t0)
.L380:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L382
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
	j .L380
.L382:
	li t1, 72
	sub t0, t0, t1
.L383:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L385
	add t0, t0, -72
	j .L383
.L385:
	add t0, t0, 72
.L386:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L415
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 48
.L388:
	ld t1, 0(t0)
	add t2, t0, -40
	sext.w t3, t1
	beqz t3, .L390
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -40
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -40
	sd t1, 0(t2)
	j .L388
.L390:
	mv t0, t2
.L391:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L404
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L393:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L401
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 16
.L395:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L397
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L395
.L397:
	li t1, 16
	sub t0, t0, t1
.L398:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L400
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
	j .L398
.L400:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 72
	j .L393
.L401:
	add t0, t0, -64
.L402:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L391
	add t0, t0, -72
	j .L402
.L404:
	add t0, t0, 72
.L405:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L407
	add t0, t0, 72
	j .L405
.L407:
	add t0, t0, -72
.L408:
	ld t1, 0(t0)
	add t0, t0, 8
	sext.w t1, t1
	beqz t1, .L412
.L409:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L411
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L409
.L411:
	add t0, t0, -80
	j .L408
.L412:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L414
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L412
.L414:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 56
	j .L386
.L415:
	add t0, t0, -72
.L416:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L432
.L417:
	add t2, t0, 8
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L419
	add t2, t2, -1
	add t3, t0, 8
	sd t2, 0(t3)
	j .L417
.L419:
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 24
.L420:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L428
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 16
	sub t0, t0, t1
.L422:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L424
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
	j .L422
.L424:
	mv t0, t2
.L425:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L427
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L425
.L427:
	add t0, t0, 24
	j .L420
.L428:
	add t0, t0, -16
.L429:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L431
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L429
.L431:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t0, t0, t1
	j .L416
.L432:
	add t0, t0, 72
.L433:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L441
	add t0, t0, 48
.L435:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L437
	add t1, t1, -1
	sd t1, 0(t0)
	li t1, 40
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L435
.L437:
	add t0, t0, -40
.L438:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L440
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
	j .L438
.L440:
	add t0, t0, 64
	j .L433
.L441:
	add t0, t0, -72
.L442:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L444
	add t0, t0, -72
	j .L442
.L444:
	add t0, t0, 72
.L445:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L447
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
	j .L445
.L447:
	add t0, t0, -72
.L448:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L450
	add t0, t0, -72
	j .L448
.L450:
	add t0, t0, 72
.L451:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L480
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 48
.L453:
	ld t1, 0(t0)
	add t2, t0, -40
	sext.w t3, t1
	beqz t3, .L455
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -40
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -40
	sd t1, 0(t2)
	j .L453
.L455:
	mv t0, t2
.L456:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L469
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L458:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L466
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 16
.L460:
	ld t1, 0(t0)
	add t2, t0, -16
	sext.w t3, t1
	beqz t3, .L462
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -16
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -16
	sd t1, 0(t2)
	j .L460
.L462:
	mv t0, t2
.L463:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L465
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
	j .L463
.L465:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 72
	j .L458
.L466:
	add t0, t0, -64
.L467:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L456
	add t0, t0, -72
	j .L467
.L469:
	add t0, t0, 72
.L470:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L472
	add t0, t0, 72
	j .L470
.L472:
	add t0, t0, -72
.L473:
	ld t1, 0(t0)
	add t0, t0, 8
	sext.w t1, t1
	beqz t1, .L477
.L474:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L476
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L474
.L476:
	add t0, t0, -80
	j .L473
.L477:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L479
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L477
.L479:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 56
	j .L451
.L480:
	add t0, t0, -72
.L481:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L497
.L482:
	add t2, t0, 8
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L484
	add t2, t2, -1
	add t3, t0, 8
	sd t2, 0(t3)
	j .L482
.L484:
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 32
.L485:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L493
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 24
	sub t0, t0, t1
.L487:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L489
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
	j .L487
.L489:
	mv t0, t2
.L490:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L492
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L490
.L492:
	add t0, t0, 32
	j .L485
.L493:
	add t0, t0, -24
.L494:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L496
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L494
.L496:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t0, t0, t1
	j .L481
.L497:
	add t0, t0, 72
.L498:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L503
	add t0, t0, 32
.L500:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L502
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -288
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L500
.L502:
	add t0, t0, 40
	j .L498
.L503:
	add t0, t0, -72
.L504:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L506
	add t0, t0, -72
	j .L504
.L506:
	add t0, t0, 72
.L507:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L512
	add t0, t0, 24
.L509:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L511
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -288
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L509
.L511:
	add t0, t0, 48
	j .L507
.L512:
	add t0, t0, -72
.L513:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L515
	add t0, t0, -72
	j .L513
.L515:
	add t0, t0, 72
	ld t1, 0(t0)
	add t2, t1, 8
	sd t2, 0(t0)
	add t1, t1, 15
	sd t1, 0(t0)
.L516:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L523
.L517:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L519
	add t0, t0, 72
	j .L517
.L519:
	add t2, t0, -72
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 144
	sub t0, t0, t1
.L520:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L522
	add t0, t0, -72
	j .L520
.L522:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, -1
	sd t1, 0(t0)
	j .L516
.L523:
	add t1, t1, 1
	sd t1, 0(t0)
.L524:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L532
	add t0, t0, 64
.L526:
	ld t1, 0(t0)
	add t2, t0, -56
	sext.w t3, t1
	beqz t3, .L528
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -56
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -56
	sd t1, 0(t2)
	j .L526
.L528:
	mv t0, t2
.L529:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L531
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
	j .L529
.L531:
	add t0, t0, 64
	j .L524
.L532:
	add t0, t0, -72
.L533:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L535
	add t0, t0, -72
	j .L533
.L535:
	add t0, t0, 72
.L536:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L540
.L537:
	add t1, t0, 48
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L539
	add t1, t1, -1
	add t2, t0, 48
	sd t1, 0(t2)
	j .L537
.L539:
	add t0, t0, 72
	j .L536
.L540:
	add t0, t0, -72
.L541:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L543
	add t0, t0, -72
	j .L541
.L543:
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 40
.L544:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L546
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
	j .L544
.L546:
	add t0, t0, 8
.L547:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L555
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, -48
.L549:
	ld t1, 0(t0)
	add t2, t0, 40
	sext.w t3, t1
	beqz t3, .L551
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
	j .L549
.L551:
	mv t0, t2
.L552:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L554
	add t1, t1, -1
	sd t1, 0(t0)
	li t1, 40
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L552
.L554:
	add t3, t0, -8
	ld t2, 0(t3)
	add t2, t2, -1
	sd t2, 0(t3)
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 8
	j .L547
.L555:
	add t0, t0, -8
.L556:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L558
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L556
.L558:
	add t0, t0, -40
.L559:
	ld t1, 0(t0)
	sext.w t2, t1
	bnez t2, .L1475
.L560:
	add t2, t0, 48
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L562
	add t2, t2, -1
	add t3, t0, 48
	sd t2, 0(t3)
	j .L560
.L562:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 32
.L563:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L565
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L563
.L565:
	mv t6, t0
	mv t0, t1
	mv t1, t6
	mv t6, t2
	mv t2, t0
	mv t0, t6
	add t2, t2, 1
	sd t2, 0(t1)
.L567:
	ld t1, 0(t0)
	add t2, t0, 32
	sext.w t3, t1
	beqz t3, .L701
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, 32
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	add t0, t0, 72
.L569:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L620
	add t0, t0, 16
.L571:
	ld t1, 0(t0)
	add t2, t0, -16
	sext.w t3, t1
	beqz t3, .L573
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -16
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -16
	sd t1, 0(t2)
	j .L571
.L573:
	mv t6, t2
	mv t2, t1
	mv t1, t6
	add t2, t2, 1
	sd t2, 0(t0)
.L575:
	ld t2, 0(t1)
	add t0, t1, 24
	sext.w t3, t2
	beqz t3, .L591
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 16
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
.L577:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L579
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -24
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -24
	sd t1, 0(t2)
	j .L577
.L579:
	mv t0, t2
.L580:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L590
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L582:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L589
.L583:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L585
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L583
.L585:
	add t1, t1, 1
	add t2, t0, 24
	sd t1, 0(t2)
	add t0, t0, 72
.L586:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L588
	add t0, t0, 72
	j .L586
.L588:
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L580
.L589:
	add t0, t0, -72
	j .L582
.L590:
	mv t1, t0
	j .L575
.L591:
	add t2, t2, 1
	sd t2, 0(t1)
.L592:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L594
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -24
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -24
	sd t1, 0(t2)
	j .L592
.L594:
	mv t6, t0
	mv t0, t1
	mv t1, t6
	mv t6, t2
	mv t2, t0
	mv t0, t6
	add t2, t2, 1
	sd t2, 0(t1)
.L596:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L613
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 16
.L598:
	ld t1, 0(t0)
	add t2, t0, -16
	sext.w t3, t1
	beqz t3, .L600
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -16
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -16
	sd t1, 0(t2)
	j .L598
.L600:
	mv t0, t2
.L601:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L596
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L603:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L612
.L604:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L606
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L604
.L606:
	add t1, t1, 1
	add t2, t0, 32
	sd t1, 0(t2)
	add t0, t0, 72
.L607:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L611
.L608:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L610
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L608
.L610:
	add t1, t1, 1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L601
.L611:
	add t0, t0, 72
	j .L607
.L612:
	li t1, 72
	sub t0, t0, t1
	j .L603
.L613:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 8
.L614:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L619
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, -8
.L616:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L618
	add t0, t0, 72
	j .L616
.L618:
	add t0, t0, -64
	j .L614
.L619:
	add t0, t0, 64
	j .L569
.L620:
	add t0, t0, -72
.L621:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L623
	add t0, t0, -72
	j .L621
.L623:
	add t0, t0, 32
.L624:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L626
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L624
.L626:
	mv t0, t2
.L627:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L662
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
.L629:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L637
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 24
.L631:
	ld t1, 0(t0)
	add t2, t0, -16
	sext.w t3, t1
	beqz t3, .L633
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -16
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -16
	sd t1, 0(t2)
	j .L631
.L633:
	mv t0, t2
.L634:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L636
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L634
.L636:
	add t0, t0, 64
	j .L629
.L637:
	li t1, 64
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L638:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L641
.L639:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L627
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L639
.L641:
	add t0, t0, 8
.L642:
	ld t2, 0(t0)
	add t1, t0, 8
	sext.w t3, t2
	bnez t3, .L652
.L643:
	ld t2, 0(t1)
	add t0, t1, 8
	sext.w t3, t2
	bnez t3, .L647
.L644:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L646
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L644
.L646:
	li t1, 96
	sub t0, t0, t1
	j .L638
.L647:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L648:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L650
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
	j .L648
.L650:
	add t0, t0, -8
	mv t1, t0
	j .L643
.L652:
	add t2, t2, -1
	sd t2, 0(t0)
	add t2, t0, 40
	ld t0, 0(t2)
	add t0, t0, 1
	sd t0, 0(t2)
.L653:
	ld t2, 0(t1)
	add t0, t1, 8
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
	j .L642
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
	mv t1, t0
	j .L653
.L662:
	add t0, t0, 24
.L663:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L665
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -24
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -24
	sd t1, 0(t2)
	j .L663
.L665:
	mv t0, t2
.L666:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L567
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
.L668:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L676
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 16
.L670:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L672
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -8
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -8
	sd t1, 0(t2)
	j .L670
.L672:
	mv t0, t2
.L673:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L675
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L673
.L675:
	add t0, t0, 64
	j .L668
.L676:
	li t1, 64
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L677:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L700
	add t1, t0, 8
.L679:
	ld t2, 0(t1)
	add t0, t1, 16
	sext.w t3, t2
	bnez t3, .L689
.L680:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L685
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L682:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L684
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
	j .L682
.L684:
	add t0, t0, 8
	j .L680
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
	add t1, t1, 1
	sd t1, 0(t2)
	j .L686
.L688:
	add t0, t0, -88
	j .L677
.L689:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L690:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L695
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
.L692:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L694
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L692
.L694:
	add t0, t0, 8
	j .L690
.L695:
	add t0, t0, -8
.L696:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L698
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
	j .L696
.L698:
	add t0, t0, -8
	mv t1, t0
	j .L679
.L700:
	add t2, t0, 48
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L666
.L701:
	mv t0, t2
.L702:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	bnez t3, .L1474
.L703:
	ld t1, 0(t2)
	add t0, t2, 72
	sext.w t3, t1
	beqz t3, .L731
	add t1, t1, -1
	sd t1, 0(t2)
	add t1, t2, 32
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t2, 32
	sd t1, 0(t2)
.L705:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L707
	add t0, t0, 72
	j .L705
.L707:
	add t0, t0, -72
.L708:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L730
	add t0, t0, 8
.L710:
	ld t2, 0(t0)
	add t1, t0, 8
	sext.w t3, t2
	bnez t3, .L720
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
	add t1, t1, 1
	sd t1, 0(t2)
	j .L712
.L714:
	li t1, 96
	sub t0, t0, t1
	j .L708
.L715:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 32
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
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 88
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L716
.L718:
	add t0, t0, -8
	mv t1, t0
	j .L711
.L720:
	add t2, t2, -1
	sd t2, 0(t0)
	add t2, t0, 40
	ld t0, 0(t2)
	add t0, t0, 1
	sd t0, 0(t2)
.L721:
	ld t2, 0(t1)
	add t0, t1, 8
	sext.w t3, t2
	bnez t3, .L725
.L722:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L724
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
	j .L722
.L724:
	add t0, t0, -16
	j .L710
.L725:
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
.L726:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L728
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L726
.L728:
	add t0, t0, -8
	mv t1, t0
	j .L721
.L730:
	mv t2, t0
	j .L703
.L731:
	mv t1, t0
	mv t0, t2
.L732:
	add t2, t0, 8
	ld t2, 0(t2)
	sext.w t3, t2
	bnez t3, .L1473
.L733:
	add t2, t0, 24
	ld t2, 0(t2)
	sext.w t3, t2
	bnez t3, .L1472
.L734:
	add t2, t0, 32
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L736
	add t2, t2, -1
	add t3, t0, 32
	sd t2, 0(t3)
	j .L734
.L736:
	mv t0, t1
.L737:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L743
.L738:
	add t1, t0, 16
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L742
.L739:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L741
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L739
.L741:
	add t0, t0, 72
	j .L737
.L742:
	add t1, t1, -1
	add t2, t0, 16
	sd t1, 0(t2)
	j .L738
.L743:
	add t0, t0, -72
.L744:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L746
	add t0, t0, -72
	j .L744
.L746:
	add t0, t0, 72
.L747:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L755
	add t0, t0, 40
.L749:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L751
	add t1, t1, -1
	sd t1, 0(t0)
	li t1, 32
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L749
.L751:
	add t0, t0, -32
.L752:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L754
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
	j .L752
.L754:
	add t0, t0, 64
	j .L747
.L755:
	add t0, t0, -72
.L756:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L758
	add t0, t0, -72
	j .L756
.L758:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, 15
	sd t1, 0(t0)
.L759:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L784
.L760:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 72
	sext.w t3, t2
	bnez t3, .L760
	mv t0, t1
	add t1, t2, 1
	sd t1, 0(t0)
.L763:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L783
.L764:
	add t1, t0, 16
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L782
.L765:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L781
.L766:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L780
.L767:
	add t1, t0, 40
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L779
.L768:
	add t1, t0, 48
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L778
.L769:
	add t1, t0, 56
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L777
.L770:
	add t1, t0, 64
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L776
.L771:
	add t1, t0, 72
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L775
.L772:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L774
	add t0, t0, -72
	j .L772
.L774:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, -1
	sd t1, 0(t0)
	j .L759
.L775:
	add t1, t1, -1
	add t2, t0, 72
	sd t1, 0(t2)
	j .L771
.L776:
	add t1, t1, -1
	add t2, t0, 64
	sd t1, 0(t2)
	j .L770
.L777:
	add t1, t1, -1
	add t2, t0, 56
	sd t1, 0(t2)
	j .L769
.L778:
	add t1, t1, -1
	add t2, t0, 48
	sd t1, 0(t2)
	j .L768
.L779:
	add t1, t1, -1
	add t2, t0, 40
	sd t1, 0(t2)
	j .L767
.L780:
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L766
.L781:
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L765
.L782:
	add t1, t1, -1
	add t2, t0, 16
	sd t1, 0(t2)
	j .L764
.L783:
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L763
.L784:
	add t1, t1, 1
	sd t1, 0(t0)
.L785:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L787
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
	j .L785
.L787:
	add t0, t0, -72
.L788:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L790
	add t0, t0, -72
	j .L788
.L790:
	add t0, t0, 72
.L791:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L820
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 40
.L793:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L795
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L793
.L795:
	mv t0, t2
.L796:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L809
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L798:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L806
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 16
.L800:
	ld t1, 0(t0)
	add t2, t0, -16
	sext.w t3, t1
	beqz t3, .L802
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -16
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -16
	sd t1, 0(t2)
	j .L800
.L802:
	mv t0, t2
.L803:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L805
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
	j .L803
.L805:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 72
	j .L798
.L806:
	add t0, t0, -64
.L807:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L796
	add t0, t0, -72
	j .L807
.L809:
	add t0, t0, 72
.L810:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L812
	add t0, t0, 72
	j .L810
.L812:
	li t1, 72
	sub t0, t0, t1
.L813:
	ld t1, 0(t0)
	add t0, t0, 8
	sext.w t1, t1
	beqz t1, .L817
.L814:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L816
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L814
.L816:
	add t0, t0, -80
	j .L813
.L817:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L819
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L817
.L819:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 56
	j .L791
.L820:
	add t0, t0, -72
.L821:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L837
.L822:
	add t2, t0, 8
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L824
	add t2, t2, -1
	add t3, t0, 8
	sd t2, 0(t3)
	j .L822
.L824:
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 24
.L825:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L833
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 16
	sub t0, t0, t1
.L827:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L829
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
	j .L827
.L829:
	mv t0, t2
.L830:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L832
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L830
.L832:
	add t0, t0, 24
	j .L825
.L833:
	add t0, t0, -16
.L834:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L836
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L834
.L836:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t0, t0, t1
	j .L821
.L837:
	add t0, t0, 72
.L838:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L843
	add t0, t0, 24
.L840:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L842
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -288
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L840
.L842:
	add t0, t0, 48
	j .L838
.L843:
	add t0, t0, -72
.L844:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1471
.L845:
	add t1, t0, 40
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L847
	add t1, t1, -1
	add t2, t0, 40
	sd t1, 0(t2)
	j .L845
.L847:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, 15
	sd t1, 0(t0)
.L848:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L855
.L849:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L851
	add t0, t0, 72
	j .L849
.L851:
	add t2, t0, -72
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 144
	sub t0, t0, t1
.L852:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L854
	add t0, t0, -72
	j .L852
.L854:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, -1
	sd t1, 0(t0)
	j .L848
.L855:
	add t1, t1, 1
	sd t1, 0(t0)
.L856:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L907
	add t0, t0, 24
.L858:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L860
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -24
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -24
	sd t1, 0(t2)
	j .L858
.L860:
	mv t6, t2
	mv t2, t1
	mv t1, t6
	add t2, t2, 1
	sd t2, 0(t0)
.L862:
	ld t2, 0(t1)
	add t0, t1, 32
	sext.w t3, t2
	beqz t3, .L878
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 24
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
.L864:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L866
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L864
.L866:
	mv t0, t2
.L867:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L877
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L869:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L876
.L870:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L872
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L870
.L872:
	add t1, t1, 1
	add t2, t0, 32
	sd t1, 0(t2)
	add t0, t0, 72
.L873:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L875
	add t0, t0, 72
	j .L873
.L875:
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L867
.L876:
	add t0, t0, -72
	j .L869
.L877:
	mv t1, t0
	j .L862
.L878:
	add t2, t2, 1
	sd t2, 0(t1)
.L879:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L881
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L879
.L881:
	mv t6, t0
	mv t0, t1
	mv t1, t6
	mv t6, t2
	mv t2, t0
	mv t0, t6
	add t2, t2, 1
	sd t2, 0(t1)
.L883:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L900
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 24
.L885:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L887
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -24
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -24
	sd t1, 0(t2)
	j .L885
.L887:
	mv t0, t2
.L888:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L883
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L890:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L899
.L891:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L893
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L891
.L893:
	add t1, t1, 1
	add t2, t0, 24
	sd t1, 0(t2)
	add t0, t0, 72
.L894:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L898
.L895:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L897
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L895
.L897:
	add t1, t1, 1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L888
.L898:
	add t0, t0, 72
	j .L894
.L899:
	add t0, t0, -72
	j .L890
.L900:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 8
.L901:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L906
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, -8
.L903:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L905
	add t0, t0, 72
	j .L903
.L905:
	add t0, t0, -64
	j .L901
.L906:
	add t0, t0, 64
	j .L856
.L907:
	add t0, t0, -72
.L908:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L910
	add t0, t0, -72
	j .L908
.L910:
	add t0, t0, 24
.L911:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L913
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -24
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -24
	sd t1, 0(t2)
	j .L911
.L913:
	mv t0, t2
.L914:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L947
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
.L916:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L924
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 32
.L918:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L920
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -24
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -24
	sd t1, 0(t2)
	j .L918
.L920:
	mv t0, t2
.L921:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L923
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L921
.L923:
	add t0, t0, 64
	j .L916
.L924:
	add t2, t0, -64
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L925:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L914
	add t0, t0, 8
.L927:
	ld t2, 0(t0)
	add t1, t0, 16
	sext.w t3, t2
	bnez t3, .L937
.L928:
	ld t2, 0(t1)
	add t0, t1, 8
	sext.w t3, t2
	bnez t3, .L932
.L929:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L931
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L929
.L931:
	add t0, t0, -104
	j .L925
.L932:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L933:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L935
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
	j .L933
.L935:
	add t0, t0, -8
	mv t1, t0
	j .L928
.L937:
	add t2, t2, -1
	sd t2, 0(t0)
	add t2, t0, 8
	ld t0, 0(t2)
	add t0, t0, 1
	sd t0, 0(t2)
.L938:
	ld t2, 0(t1)
	add t0, t1, 8
	sext.w t3, t2
	bnez t3, .L942
.L939:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L941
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
	j .L939
.L941:
	add t0, t0, -24
	j .L927
.L942:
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
.L943:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L945
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L943
.L945:
	add t0, t0, -8
	mv t1, t0
	j .L938
.L947:
	add t0, t0, 32
.L948:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L950
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L948
.L950:
	mv t1, t2
.L951:
	ld t2, 0(t1)
	add t0, t1, 72
	sext.w t3, t2
	bnez t3, .L1436
.L952:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L960
.L953:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L959
.L954:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L958
.L955:
	add t1, t0, 40
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L957
	add t1, t1, -1
	add t2, t0, 40
	sd t1, 0(t2)
	j .L955
.L957:
	add t0, t0, 72
	j .L952
.L958:
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L954
.L959:
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L953
.L960:
	add t0, t0, -72
.L961:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1435
.L962:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1434
.L963:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L965
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L963
.L965:
	add t0, t0, 72
.L966:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L974
	add t0, t0, 56
.L968:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L970
	add t1, t1, -1
	sd t1, 0(t0)
	li t1, 48
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L968
.L970:
	add t0, t0, -48
.L971:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L973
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
	j .L971
.L973:
	add t0, t0, 64
	j .L966
.L974:
	add t0, t0, -72
.L975:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L977
	add t0, t0, -72
	j .L975
.L977:
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 40
.L978:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L980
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
	j .L978
.L980:
	add t0, t0, 16
.L981:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L989
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, -56
.L983:
	ld t1, 0(t0)
	add t2, t0, 40
	sext.w t3, t1
	beqz t3, .L985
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
	j .L983
.L985:
	mv t0, t2
.L986:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L988
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L986
.L988:
	add t3, t0, -8
	ld t2, 0(t3)
	add t2, t2, -1
	sd t2, 0(t3)
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 16
	j .L981
.L989:
	add t0, t0, -16
.L990:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L992
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L990
.L992:
	add t0, t0, -40
.L993:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L995
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L993
.L995:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 32
.L996:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L998
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L996
.L998:
	mv t6, t0
	mv t0, t1
	mv t1, t6
	mv t6, t2
	mv t2, t0
	mv t0, t6
	add t2, t2, 1
	sd t2, 0(t1)
.L1000:
	ld t1, 0(t0)
	add t2, t0, 32
	sext.w t3, t1
	beqz t3, .L1141
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, 32
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	add t0, t0, 72
.L1002:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1053
	add t0, t0, 24
.L1004:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L1006
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -24
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -24
	sd t1, 0(t2)
	j .L1004
.L1006:
	mv t6, t2
	mv t2, t1
	mv t1, t6
	add t2, t2, 1
	sd t2, 0(t0)
.L1008:
	ld t2, 0(t1)
	add t0, t1, 16
	sext.w t3, t2
	beqz t3, .L1024
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 24
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
.L1010:
	ld t1, 0(t0)
	add t2, t0, -16
	sext.w t3, t1
	beqz t3, .L1012
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -16
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -16
	sd t1, 0(t2)
	j .L1010
.L1012:
	mv t0, t2
.L1013:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1023
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, -72
.L1015:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1022
.L1016:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1018
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L1016
.L1018:
	add t1, t1, 1
	add t2, t0, 32
	sd t1, 0(t2)
	add t0, t0, 72
.L1019:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1021
	add t0, t0, 72
	j .L1019
.L1021:
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1013
.L1022:
	add t0, t0, -72
	j .L1015
.L1023:
	mv t1, t0
	j .L1008
.L1024:
	add t2, t2, 1
	sd t2, 0(t1)
.L1025:
	ld t1, 0(t0)
	add t2, t0, -16
	sext.w t3, t1
	beqz t3, .L1027
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -16
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -16
	sd t1, 0(t2)
	j .L1025
.L1027:
	mv t6, t0
	mv t0, t1
	mv t1, t6
	mv t6, t2
	mv t2, t0
	mv t0, t6
	add t2, t2, 1
	sd t2, 0(t1)
.L1029:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1046
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 24
.L1031:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1033
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1031
.L1033:
	li t1, 24
	sub t0, t0, t1
.L1034:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1029
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1036:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1045
.L1037:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1039
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L1037
.L1039:
	add t1, t1, 1
	add t2, t0, 24
	sd t1, 0(t2)
	add t0, t0, 72
.L1040:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1044
.L1041:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1043
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L1041
.L1043:
	add t1, t1, 1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L1034
.L1044:
	add t0, t0, 72
	j .L1040
.L1045:
	add t0, t0, -72
	j .L1036
.L1046:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 8
.L1047:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1052
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, -8
.L1049:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1051
	add t0, t0, 72
	j .L1049
.L1051:
	li t1, 64
	sub t0, t0, t1
	j .L1047
.L1052:
	add t0, t0, 64
	j .L1002
.L1053:
	add t0, t0, -72
.L1054:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1056
	add t0, t0, -72
	j .L1054
.L1056:
	add t0, t0, 24
.L1057:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L1059
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -24
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -24
	sd t1, 0(t2)
	j .L1057
.L1059:
	mv t0, t2
.L1060:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1102
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
.L1062:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1070
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 16
.L1064:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L1066
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -8
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -8
	sd t1, 0(t2)
	j .L1064
.L1066:
	mv t0, t2
.L1067:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1069
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1067
.L1069:
	add t0, t0, 64
	j .L1062
.L1070:
	add t2, t0, -64
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1071:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1080
.L1072:
	add t1, t0, 40
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1074
	add t1, t1, -1
	add t2, t0, 40
	sd t1, 0(t2)
	j .L1072
.L1074:
	add t0, t0, 56
.L1075:
	ld t1, 0(t0)
	add t2, t0, -56
	sext.w t3, t1
	beqz t3, .L1077
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -56
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -56
	sd t1, 0(t2)
	j .L1075
.L1077:
	mv t0, t2
.L1078:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1060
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
	j .L1078
.L1080:
	add t1, t0, 8
.L1081:
	ld t2, 0(t1)
	add t0, t1, 16
	sext.w t3, t2
	bnez t3, .L1091
.L1082:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1087
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L1084:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1086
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
	j .L1084
.L1086:
	add t0, t0, 8
	j .L1082
.L1087:
	add t0, t0, -8
.L1088:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1090
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1088
.L1090:
	add t0, t0, -88
	j .L1071
.L1091:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1092:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1097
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
.L1094:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1096
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1094
.L1096:
	add t0, t0, 8
	j .L1092
.L1097:
	add t0, t0, -8
.L1098:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1100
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
	j .L1098
.L1100:
	add t0, t0, -8
	mv t1, t0
	j .L1081
.L1102:
	add t0, t0, 32
.L1103:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L1105
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L1103
.L1105:
	mv t0, t2
.L1106:
	ld t1, 0(t0)
	sext.w t2, t1
	bnez t2, .L1109
.L1107:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1000
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L1107
.L1109:
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, 32
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, 32
	sd t1, 0(t2)
	add t0, t0, 72
.L1110:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1118
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 24
.L1112:
	ld t1, 0(t0)
	add t2, t0, -16
	sext.w t3, t1
	beqz t3, .L1114
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -16
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -16
	sd t1, 0(t2)
	j .L1112
.L1114:
	mv t0, t2
.L1115:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1117
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1115
.L1117:
	add t0, t0, 64
	j .L1110
.L1118:
	add t2, t0, -64
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1119:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1106
	add t0, t0, 8
.L1121:
	ld t2, 0(t0)
	add t1, t0, 8
	sext.w t3, t2
	bnez t3, .L1131
.L1122:
	ld t2, 0(t1)
	add t0, t1, 8
	sext.w t3, t2
	bnez t3, .L1126
.L1123:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1125
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1123
.L1125:
	add t0, t0, -96
	j .L1119
.L1126:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1127:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1129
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
	j .L1127
.L1129:
	add t0, t0, -8
	mv t1, t0
	j .L1122
.L1131:
	add t2, t2, -1
	sd t2, 0(t0)
	add t2, t0, 32
	ld t0, 0(t2)
	add t0, t0, 1
	sd t0, 0(t2)
.L1132:
	ld t2, 0(t1)
	add t0, t1, 8
	sext.w t3, t2
	bnez t3, .L1136
.L1133:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1135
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
	j .L1133
.L1135:
	add t0, t0, -16
	j .L1121
.L1136:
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
.L1137:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1139
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1137
.L1139:
	add t0, t0, -8
	mv t1, t0
	j .L1132
.L1141:
	mv t0, t2
.L1142:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L1144
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L1142
.L1144:
	mv t0, t2
.L1145:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1181
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1147:
	add t1, t0, 40
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1149
	add t1, t1, -1
	add t2, t0, 40
	sd t1, 0(t2)
	j .L1147
.L1149:
	add t0, t0, 56
.L1150:
	ld t1, 0(t0)
	add t2, t0, -56
	sext.w t3, t1
	beqz t3, .L1152
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -56
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -56
	sd t1, 0(t2)
	j .L1150
.L1152:
	mv t0, t2
.L1153:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1155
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
	j .L1153
.L1155:
	add t0, t0, 72
.L1156:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1158
	add t0, t0, 72
	j .L1156
.L1158:
	add t0, t0, -72
.L1159:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1145
	add t0, t0, 8
.L1161:
	ld t2, 0(t0)
	add t1, t0, 8
	sext.w t3, t2
	bnez t3, .L1171
.L1162:
	ld t2, 0(t1)
	add t0, t1, 8
	sext.w t3, t2
	bnez t3, .L1166
.L1163:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1165
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1163
.L1165:
	li t1, 96
	sub t0, t0, t1
	j .L1159
.L1166:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1167:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1169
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
	j .L1167
.L1169:
	add t0, t0, -8
	mv t1, t0
	j .L1162
.L1171:
	add t2, t2, -1
	sd t2, 0(t0)
	add t2, t0, 32
	ld t0, 0(t2)
	add t0, t0, 1
	sd t0, 0(t2)
.L1172:
	ld t2, 0(t1)
	add t0, t1, 8
	sext.w t3, t2
	bnez t3, .L1176
.L1173:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1175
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
	j .L1173
.L1175:
	add t0, t0, -16
	j .L1161
.L1176:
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
.L1177:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1179
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1177
.L1179:
	add t0, t0, -8
	mv t1, t0
	j .L1172
.L1181:
	add t0, t0, 72
.L1182:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1188
.L1183:
	add t1, t0, 16
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1187
.L1184:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1186
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L1184
.L1186:
	add t0, t0, 72
	j .L1182
.L1187:
	add t1, t1, -1
	add t2, t0, 16
	sd t1, 0(t2)
	j .L1183
.L1188:
	add t0, t0, -72
.L1189:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1433
.L1190:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1432
.L1191:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1193
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L1191
.L1193:
	add t0, t0, 72
.L1194:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1202
	add t0, t0, 40
.L1196:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L1198
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L1196
.L1198:
	mv t0, t2
.L1199:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1201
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
	j .L1199
.L1201:
	add t0, t0, 64
	j .L1194
.L1202:
	add t0, t0, -72
.L1203:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1205
	add t0, t0, -72
	j .L1203
.L1205:
	add t0, t0, 72
.L1206:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1214
	add t0, t0, 48
.L1208:
	ld t1, 0(t0)
	add t2, t0, -40
	sext.w t3, t1
	beqz t3, .L1210
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -40
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -40
	sd t1, 0(t2)
	j .L1208
.L1210:
	mv t0, t2
.L1211:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1213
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
	j .L1211
.L1213:
	add t0, t0, 64
	j .L1206
.L1214:
	add t0, t0, -72
.L1215:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1217
	add t0, t0, -72
	j .L1215
.L1217:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, 15
	sd t1, 0(t0)
.L1218:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1243
.L1219:
	ld t2, 0(t0)
	mv t1, t0
	add t0, t0, 72
	sext.w t3, t2
	bnez t3, .L1219
	mv t0, t1
	add t1, t2, 1
	sd t1, 0(t0)
.L1222:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1242
.L1223:
	add t1, t0, 16
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1241
.L1224:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1240
.L1225:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1239
.L1226:
	add t1, t0, 40
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1238
.L1227:
	add t1, t0, 48
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1237
.L1228:
	add t1, t0, 56
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1236
.L1229:
	add t1, t0, 64
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1235
.L1230:
	add t1, t0, 72
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1234
.L1231:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1233
	add t0, t0, -72
	j .L1231
.L1233:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, -1
	sd t1, 0(t0)
	j .L1218
.L1234:
	add t1, t1, -1
	add t2, t0, 72
	sd t1, 0(t2)
	j .L1230
.L1235:
	add t1, t1, -1
	add t2, t0, 64
	sd t1, 0(t2)
	j .L1229
.L1236:
	add t1, t1, -1
	add t2, t0, 56
	sd t1, 0(t2)
	j .L1228
.L1237:
	add t1, t1, -1
	add t2, t0, 48
	sd t1, 0(t2)
	j .L1227
.L1238:
	add t1, t1, -1
	add t2, t0, 40
	sd t1, 0(t2)
	j .L1226
.L1239:
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L1225
.L1240:
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L1224
.L1241:
	add t1, t1, -1
	add t2, t0, 16
	sd t1, 0(t2)
	j .L1223
.L1242:
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L1222
.L1243:
	add t1, t1, 1
	sd t1, 0(t0)
.L1244:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1246
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
	j .L1244
.L1246:
	add t0, t0, -72
.L1247:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1249
	add t0, t0, -72
	j .L1247
.L1249:
	add t0, t0, 72
.L1250:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1279
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 40
.L1252:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L1254
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L1252
.L1254:
	mv t0, t2
.L1255:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1268
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L1257:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1265
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 16
.L1259:
	ld t1, 0(t0)
	add t2, t0, -16
	sext.w t3, t1
	beqz t3, .L1261
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -16
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -16
	sd t1, 0(t2)
	j .L1259
.L1261:
	mv t0, t2
.L1262:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1264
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
	j .L1262
.L1264:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 72
	j .L1257
.L1265:
	add t0, t0, -64
.L1266:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1255
	add t0, t0, -72
	j .L1266
.L1268:
	add t0, t0, 72
.L1269:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1271
	add t0, t0, 72
	j .L1269
.L1271:
	add t0, t0, -72
.L1272:
	ld t1, 0(t0)
	add t0, t0, 8
	sext.w t1, t1
	beqz t1, .L1276
.L1273:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1275
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1273
.L1275:
	add t0, t0, -80
	j .L1272
.L1276:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1278
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1276
.L1278:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 56
	j .L1250
.L1279:
	add t0, t0, -72
.L1280:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1296
.L1281:
	add t2, t0, 8
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L1283
	add t2, t2, -1
	add t3, t0, 8
	sd t2, 0(t3)
	j .L1281
.L1283:
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 32
.L1284:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1292
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 24
	sub t0, t0, t1
.L1286:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L1288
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
	j .L1286
.L1288:
	mv t0, t2
.L1289:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1291
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1289
.L1291:
	add t0, t0, 32
	j .L1284
.L1292:
	add t0, t0, -24
.L1293:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1295
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1293
.L1295:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t0, t0, t1
	j .L1280
.L1296:
	add t0, t0, 72
.L1297:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1299
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 72
	j .L1297
.L1299:
	add t0, t0, -72
.L1300:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1302
	add t0, t0, -72
	j .L1300
.L1302:
	add t0, t0, 72
.L1303:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1332
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 48
.L1305:
	ld t1, 0(t0)
	add t2, t0, -40
	sext.w t3, t1
	beqz t3, .L1307
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -40
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -40
	sd t1, 0(t2)
	j .L1305
.L1307:
	mv t0, t2
.L1308:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1321
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L1310:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1318
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 24
.L1312:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L1314
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -24
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -24
	sd t1, 0(t2)
	j .L1312
.L1314:
	mv t0, t2
.L1315:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1317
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
	j .L1315
.L1317:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 72
	j .L1310
.L1318:
	add t0, t0, -64
.L1319:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1308
	add t0, t0, -72
	j .L1319
.L1321:
	add t0, t0, 72
.L1322:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1324
	add t0, t0, 72
	j .L1322
.L1324:
	add t0, t0, -72
.L1325:
	ld t1, 0(t0)
	add t0, t0, 16
	sext.w t1, t1
	beqz t1, .L1329
.L1326:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1328
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1326
.L1328:
	add t0, t0, -88
	j .L1325
.L1329:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1331
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 72
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1329
.L1331:
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 48
	j .L1303
.L1332:
	add t0, t0, -72
.L1333:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1349
.L1334:
	add t2, t0, 8
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L1336
	add t2, t2, -1
	add t3, t0, 8
	sd t2, 0(t3)
	j .L1334
.L1336:
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, 32
.L1337:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1345
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 24
	sub t0, t0, t1
.L1339:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L1341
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
	j .L1339
.L1341:
	mv t0, t2
.L1342:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1344
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1342
.L1344:
	add t0, t0, 32
	j .L1337
.L1345:
	add t0, t0, -24
.L1346:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1348
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1346
.L1348:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t0, t0, t1
	j .L1333
.L1349:
	add t0, t0, 72
.L1350:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1355
	add t0, t0, 32
.L1352:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1354
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -288
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1352
.L1354:
	add t0, t0, 40
	j .L1350
.L1355:
	add t0, t0, -72
.L1356:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1358
	add t0, t0, -72
	j .L1356
.L1358:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, 15
	sd t1, 0(t0)
.L1359:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1366
.L1360:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1362
	add t0, t0, 72
	j .L1360
.L1362:
	add t2, t0, -72
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 144
	sub t0, t0, t1
.L1363:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1365
	add t0, t0, -72
	j .L1363
.L1365:
	add t0, t0, 72
	ld t1, 0(t0)
	add t1, t1, -1
	sd t1, 0(t0)
	j .L1359
.L1366:
	add t1, t1, 1
	sd t1, 0(t0)
	add t2, t0, 168
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 144
.L1367:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1369
	add t0, t0, -72
	j .L1367
.L1369:
	add t0, t0, 72
.L1370:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1421
	add t0, t0, 24
.L1372:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L1374
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -24
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -24
	sd t1, 0(t2)
	j .L1372
.L1374:
	mv t6, t2
	mv t2, t1
	mv t1, t6
	add t2, t2, 1
	sd t2, 0(t0)
.L1376:
	ld t2, 0(t1)
	add t0, t1, 32
	sext.w t3, t2
	beqz t3, .L1392
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 24
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
.L1378:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L1380
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L1378
.L1380:
	mv t0, t2
.L1381:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1391
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1383:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1390
.L1384:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1386
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L1384
.L1386:
	add t1, t1, 1
	add t2, t0, 32
	sd t1, 0(t2)
	add t0, t0, 72
.L1387:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1389
	add t0, t0, 72
	j .L1387
.L1389:
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1381
.L1390:
	add t0, t0, -72
	j .L1383
.L1391:
	mv t1, t0
	j .L1376
.L1392:
	add t2, t2, 1
	sd t2, 0(t1)
.L1393:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L1395
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L1393
.L1395:
	mv t6, t0
	mv t0, t1
	mv t1, t6
	mv t6, t2
	mv t2, t0
	mv t0, t6
	add t2, t2, 1
	sd t2, 0(t1)
.L1397:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1414
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 24
.L1399:
	ld t1, 0(t0)
	add t2, t0, -24
	sext.w t3, t1
	beqz t3, .L1401
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -24
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -24
	sd t1, 0(t2)
	j .L1399
.L1401:
	mv t0, t2
.L1402:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1397
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 24
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1404:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1413
.L1405:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1407
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L1405
.L1407:
	add t1, t1, 1
	add t2, t0, 24
	sd t1, 0(t2)
	add t0, t0, 72
.L1408:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1412
.L1409:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1411
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L1409
.L1411:
	add t1, t1, 1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L1402
.L1412:
	add t0, t0, 72
	j .L1408
.L1413:
	add t0, t0, -72
	j .L1404
.L1414:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 8
.L1415:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1420
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, -8
.L1417:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1419
	add t0, t0, 72
	j .L1417
.L1419:
	add t0, t0, -64
	j .L1415
.L1420:
	add t0, t0, 64
	j .L1370
.L1421:
	add t0, t0, -72
.L1422:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1424
	add t0, t0, -72
	j .L1422
.L1424:
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 32
.L1425:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L1427
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L1425
.L1427:
	mv t0, t2
.L1428:
	ld t1, 0(t0)
	add t3, t0, 16
	sext.w t2, t1
	beqz t2, .L306
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1430:
	add t1, t0, 16
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1428
	add t1, t1, -1
	add t2, t0, 16
	sd t1, 0(t2)
	j .L1430
.L1432:
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L1190
.L1433:
	add t0, t0, -72
	j .L1189
.L1434:
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L962
.L1435:
	add t0, t0, -72
	j .L961
.L1436:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1437:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1445
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 24
.L1439:
	ld t1, 0(t0)
	add t2, t0, -16
	sext.w t3, t1
	beqz t3, .L1441
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -16
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -16
	sd t1, 0(t2)
	j .L1439
.L1441:
	mv t0, t2
.L1442:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1444
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1442
.L1444:
	add t0, t0, 64
	j .L1437
.L1445:
	add t2, t0, -64
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1446:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1469
	add t1, t0, 8
.L1448:
	ld t2, 0(t1)
	add t0, t1, 24
	sext.w t3, t2
	bnez t3, .L1458
.L1449:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1454
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L1451:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1453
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
	j .L1451
.L1453:
	add t0, t0, 8
	j .L1449
.L1454:
	add t0, t0, -8
.L1455:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1457
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1455
.L1457:
	add t0, t0, -96
	j .L1446
.L1458:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1459:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1464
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
.L1461:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1463
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1461
.L1463:
	add t0, t0, 8
	j .L1459
.L1464:
	add t0, t0, -8
.L1465:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1467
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
	j .L1465
.L1467:
	add t0, t0, -16
	mv t1, t0
	j .L1448
.L1469:
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	mv t1, t0
	j .L951
.L1471:
	add t0, t0, -72
	j .L844
.L1472:
	add t2, t2, -1
	add t3, t0, 24
	sd t2, 0(t3)
	j .L733
.L1473:
	add t2, t2, -1
	add t3, t0, 8
	sd t2, 0(t3)
	j .L732
.L1474:
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L702
.L1475:
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L559
.L1476:
	add t0, t0, -72
	j .L329
.L1477:
	add t1, t3, -16
	ld t0, 0(t1)
	add t0, t0, 1
	sd t0, 0(t1)
	add t0, t3, 16
.L1478:
	ld t1, 0(t0)
	add s1, t0, -32
	sext.w t2, t1
	beqz t2, .L1480
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L1478
.L1480:
	add t1, t1, 1
	sd t1, 0(t0)
.L1481:
	ld t0, 0(s1)
	add s2, s1, 32
	sext.w t1, t0
	beqz t1, .L1483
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
	j .L1481
.L1483:
	mv s1, s2
.L1484:
	ld t0, 0(s1)
	sext.w t1, t0
	bnez t1, .L1707
.L1485:
	add t1, s1, -24
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1706
.L1486:
	li t1, 16
	sub t1, s1, t1
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1705
.L1487:
	li t1, 8
	sub t1, s1, t1
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1704
.L1488:
	sext.w t1, t0
	bnez t1, .L1703
.L1489:
	add t0, s1, 8
	ld t0, 0(t0)
	sext.w t1, t0
	bnez t1, .L1702
.L1490:
	add t0, s1, 16
	ld t0, 0(t0)
	sext.w t1, t0
	beqz t1, .L1492
	add t0, t0, -1
	add t1, s1, 16
	sd t0, 0(t1)
	j .L1490
.L1492:
	add t0, s1, 40
.L1493:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1507
.L1494:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1506
.L1495:
	add t1, t0, 16
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1505
.L1496:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1504
.L1497:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1503
.L1498:
	add t1, t0, 40
	ld t1, 0(t1)
	sext.w t2, t1
	bnez t2, .L1502
.L1499:
	add t1, t0, 48
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1501
	add t1, t1, -1
	add t2, t0, 48
	sd t1, 0(t2)
	j .L1499
.L1501:
	add t0, t0, 72
	j .L1493
.L1502:
	add t1, t1, -1
	add t2, t0, 40
	sd t1, 0(t2)
	j .L1498
.L1503:
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L1497
.L1504:
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L1496
.L1505:
	add t1, t1, -1
	add t2, t0, 16
	sd t1, 0(t2)
	j .L1495
.L1506:
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L1494
.L1507:
	add t0, t0, -72
.L1508:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1510
	add t0, t0, -72
	j .L1508
.L1510:
	add t0, t0, 72
.L1511:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1515
.L1512:
	add t1, t0, 40
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1514
	add t1, t1, -1
	add t2, t0, 40
	sd t1, 0(t2)
	j .L1512
.L1514:
	add t0, t0, 72
	j .L1511
.L1515:
	add t0, t0, -72
.L1516:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1518
	add t0, t0, -72
	j .L1516
.L1518:
	add t0, t0, 8
	ld t1, 0(t0)
	add t1, t1, 11
	sd t1, 0(t0)
.L1519:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1524
	add t1, t1, -1
	sd t1, 0(t0)
.L1521:
	ld t1, 0(t0)
	add t2, t0, 72
	sext.w t3, t1
	beqz t3, .L1523
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, 72
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, 72
	sd t1, 0(t2)
	j .L1521
.L1523:
	mv t0, t2
	j .L1519
.L1524:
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
.L1525:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1527
	add t0, t0, -72
	j .L1525
.L1527:
	add t0, t0, 56
.L1528:
	ld t1, 0(t0)
	add t2, t0, -56
	sext.w t3, t1
	beqz t3, .L1530
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -56
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -56
	sd t1, 0(t2)
	j .L1528
.L1530:
	mv t0, t2
.L1531:
	ld t1, 0(t0)
	add t2, t0, 56
	sext.w t3, t1
	beqz t3, .L1552
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, 56
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, 56
	sd t1, 0(t2)
.L1533:
	sext.w t2, t1
	beqz t2, .L1535
	add t1, t1, -1
	add t2, t0, 56
	sd t1, 0(t2)
	j .L1533
.L1535:
	add t0, t0, 72
.L1536:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1538
	add t0, t0, 72
	j .L1536
.L1538:
	li t1, 72
	sub t0, t0, t1
.L1539:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1531
	add t0, t0, 56
.L1541:
	ld t1, 0(t0)
	add t2, t0, -48
	sext.w t3, t1
	beqz t3, .L1543
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -48
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -48
	sd t1, 0(t2)
	j .L1541
.L1543:
	mv t0, t2
.L1544:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1551
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 48
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L1546:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1550
.L1547:
	add t1, t0, 56
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1549
	add t1, t1, -1
	add t2, t0, 56
	sd t1, 0(t2)
	j .L1547
.L1549:
	add t1, t1, 1
	add t2, t0, 56
	sd t1, 0(t2)
	add t0, t0, 80
	j .L1544
.L1550:
	add t0, t0, -72
	j .L1546
.L1551:
	li t1, 80
	sub t0, t0, t1
	j .L1539
.L1552:
	mv t0, t2
.L1553:
	ld t1, 0(t0)
	add t2, t0, -56
	sext.w t3, t1
	beqz t3, .L1555
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -56
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -56
	sd t1, 0(t2)
	j .L1553
.L1555:
	mv t1, t2
.L1556:
	ld t0, 0(t1)
	add t2, t1, 56
	sext.w t3, t0
	beqz t3, .L1596
	add t0, t0, -1
	sd t0, 0(t1)
	add t0, t1, 56
	ld t0, 0(t0)
	add t0, t0, 1
	add t2, t1, 56
	sd t0, 0(t2)
	add t0, t1, 72
.L1558:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1566
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 40
.L1560:
	ld t1, 0(t0)
	add t2, t0, -32
	sext.w t3, t1
	beqz t3, .L1562
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -32
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -32
	sd t1, 0(t2)
	j .L1560
.L1562:
	mv t0, t2
.L1563:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1565
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1563
.L1565:
	add t0, t0, 64
	j .L1558
.L1566:
	add t2, t0, -16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1567:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1572
	add t0, t0, 40
.L1569:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1571
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1569
.L1571:
	add t0, t0, -112
	j .L1567
.L1572:
	add t0, t0, 72
.L1573:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1575
	add t0, t0, 72
	j .L1573
.L1575:
	li t1, 72
	sub t1, t0, t1
.L1576:
	ld t2, 0(t1)
	add t0, t1, 56
	sext.w t3, t2
	beqz t3, .L1592
.L1577:
	add t3, t1, 8
	ld t3, 0(t3)
	sext.w t4, t3
	beqz t4, .L1579
	add t3, t3, -1
	add t4, t1, 8
	sd t3, 0(t4)
	j .L1577
.L1579:
	add t2, t2, -1
	sd t2, 0(t1)
.L1580:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1588
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 48
	sub t0, t0, t1
.L1582:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L1584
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
	j .L1582
.L1584:
	mv t0, t2
.L1585:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1587
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1585
.L1587:
	add t0, t0, 56
	j .L1580
.L1588:
	add t0, t0, -48
.L1589:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1591
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 48
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1589
.L1591:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t1, t0, t1
	j .L1576
.L1592:
	add t0, t1, 56
	ld t0, 0(t0)
	add t0, t0, -1
	add t2, t1, 56
	sd t0, 0(t2)
.L1593:
	add t0, t1, 24
	ld t0, 0(t0)
	sext.w t2, t0
	beqz t2, .L1595
	add t0, t0, -1
	add t2, t1, 24
	sd t0, 0(t2)
	j .L1593
.L1595:
	add t0, t0, 1
	add t2, t1, 24
	sd t0, 0(t2)
	j .L1556
.L1596:
	mv t6, t2
	mv t2, t0
	mv t0, t6
	add t2, t2, 1
	sd t2, 0(t1)
.L1598:
	ld t1, 0(t0)
	add t2, t0, -56
	sext.w t3, t1
	beqz t3, .L1600
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -56
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -56
	sd t1, 0(t2)
	j .L1598
.L1600:
	mv t6, t0
	mv t0, t1
	mv t1, t6
	mv t6, t2
	mv t2, t0
	mv t0, t6
	add t2, t2, 1
	sd t2, 0(t1)
.L1602:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1701
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 56
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 72
.L1604:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1609
	add t0, t0, 40
.L1606:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1608
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1606
.L1608:
	add t0, t0, 32
	j .L1604
.L1609:
	add t0, t0, -72
.L1610:
	ld t1, 0(t0)
	add t2, t0, 8
	sext.w t3, t1
	beqz t3, .L1626
.L1611:
	add t2, t0, 8
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L1613
	add t2, t2, -1
	add t3, t0, 8
	sd t2, 0(t3)
	j .L1611
.L1613:
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, 56
.L1614:
	ld t2, 0(t1)
	li t0, 48
	sub t0, t1, t0
	sext.w t3, t2
	bnez t3, .L1618
.L1615:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1617
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 48
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1615
.L1617:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t0, t0, t1
	j .L1610
.L1618:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, -56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1619:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L1621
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
	j .L1619
.L1621:
	mv t0, t2
.L1622:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1624
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1622
.L1624:
	add t0, t0, 56
	mv t1, t0
	j .L1614
.L1626:
	mv t6, t2
	mv t2, t0
	mv t0, t6
	add t1, t2, 8
	ld t1, 0(t1)
	add t1, t1, 5
	add t2, t2, 8
	sd t1, 0(t2)
.L1628:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1633
	add t1, t1, -1
	sd t1, 0(t0)
.L1630:
	ld t1, 0(t0)
	add t2, t0, 72
	sext.w t3, t1
	beqz t3, .L1632
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, 72
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, 72
	sd t1, 0(t2)
	j .L1630
.L1632:
	mv t0, t2
	j .L1628
.L1633:
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L1634:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1636
	add t0, t0, -72
	j .L1634
.L1636:
	add t0, t0, 72
.L1637:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1687
	add t0, t0, 40
.L1639:
	ld t1, 0(t0)
	add t2, t0, -40
	sext.w t3, t1
	beqz t3, .L1641
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -40
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -40
	sd t1, 0(t2)
	j .L1639
.L1641:
	mv t6, t2
	mv t2, t1
	mv t1, t6
	add t2, t2, 1
	sd t2, 0(t0)
.L1643:
	ld t2, 0(t1)
	add t0, t1, 56
	sext.w t3, t2
	beqz t3, .L1659
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 40
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
.L1645:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1647
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1645
.L1647:
	li t1, 56
	sub t0, t0, t1
.L1648:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1658
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1650:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1657
.L1651:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1653
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L1651
.L1653:
	add t1, t1, 1
	add t2, t0, 32
	sd t1, 0(t2)
	add t0, t0, 72
.L1654:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1656
	add t0, t0, 72
	j .L1654
.L1656:
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1648
.L1657:
	add t0, t0, -72
	j .L1650
.L1658:
	mv t1, t0
	j .L1643
.L1659:
	add t2, t2, 1
	sd t2, 0(t1)
.L1660:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1662
	add t1, t1, -1
	sd t1, 0(t0)
	li t1, 56
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	j .L1660
.L1662:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, -56
.L1663:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1680
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 56
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 40
.L1665:
	ld t1, 0(t0)
	add t2, t0, -40
	sext.w t3, t1
	beqz t3, .L1667
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -40
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -40
	sd t1, 0(t2)
	j .L1665
.L1667:
	mv t0, t2
.L1668:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1663
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1670:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1679
.L1671:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1673
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L1671
.L1673:
	add t1, t1, 1
	add t2, t0, 24
	sd t1, 0(t2)
	add t0, t0, 72
.L1674:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1678
.L1675:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1677
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L1675
.L1677:
	add t1, t1, 1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L1668
.L1678:
	add t0, t0, 72
	j .L1674
.L1679:
	li t1, 72
	sub t0, t0, t1
	j .L1670
.L1680:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 8
.L1681:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1686
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, -8
.L1683:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1685
	add t0, t0, 72
	j .L1683
.L1685:
	add t0, t0, -64
	j .L1681
.L1686:
	add t0, t0, 64
	j .L1637
.L1687:
	li t1, 72
	sub t0, t0, t1
.L1688:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1700
.L1689:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1691
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L1689
.L1691:
	add t0, t0, 8
	ld t1, 0(t0)
	add t1, t1, 5
	sd t1, 0(t0)
.L1692:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1697
	add t1, t1, -1
	sd t1, 0(t0)
.L1694:
	ld t1, 0(t0)
	add t2, t0, 72
	sext.w t3, t1
	beqz t3, .L1696
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, 72
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, 72
	sd t1, 0(t2)
	j .L1694
.L1696:
	mv t0, t2
	j .L1692
.L1697:
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L1698:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1602
	li t1, 72
	sub t0, t0, t1
	j .L1698
.L1700:
	add t0, t0, -72
	j .L1688
.L1701:
	add t1, t0, 24
	j .L60
.L1702:
	add t0, t0, -1
	add t1, s1, 8
	sd t0, 0(t1)
	j .L1489
.L1703:
	add t0, t0, -1
	sd t0, 0(s1)
	j .L1488
.L1704:
	add t1, t1, -1
	li t2, 8
	sub t2, s1, t2
	sd t1, 0(t2)
	j .L1487
.L1705:
	add t1, t1, -1
	li t2, 16
	sub t2, s1, t2
	sd t1, 0(t2)
	j .L1486
.L1706:
	add t1, t1, -1
	add t2, s1, -24
	sd t1, 0(t2)
	j .L1485
.L1707:
	add t0, t0, -1
	sd t0, 0(s1)
	add t0, s1, -56
	ld a0, 0(t0)
	call putchar
	j .L1484
.L1708:
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 32
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1709:
	add t1, t0, 16
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L305
	add t1, t1, -1
	add t2, t0, 16
	sd t1, 0(t2)
	j .L1709
.L1711:
	add t0, t0, -1
	sd t0, 0(t1)
	j .L61
.L1712:
	add t0, t1, -32
	ld a0, 0(t0)
	call putchar
.L1713:
	ld t0, 0(s1)
	sext.w t0, t0
	beqz t0, .L1717
.L1714:
	add t0, s1, 48
	ld t0, 0(t0)
	sext.w t1, t0
	beqz t1, .L1716
	add t0, t0, -1
	add t1, s1, 48
	sd t0, 0(t1)
	j .L1714
.L1716:
	add s1, s1, 72
	j .L1713
.L1717:
	add t0, s1, -72
.L1718:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1720
	add t0, t0, -72
	j .L1718
.L1720:
	add t0, t0, 8
	ld t1, 0(t0)
	add t1, t1, 10
	sd t1, 0(t0)
.L1721:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1726
	add t1, t1, -1
	sd t1, 0(t0)
.L1723:
	ld t1, 0(t0)
	add t2, t0, 72
	sext.w t3, t1
	beqz t3, .L1725
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, 72
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, 72
	sd t1, 0(t2)
	j .L1723
.L1725:
	mv t0, t2
	j .L1721
.L1726:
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
.L1727:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1729
	add t0, t0, -72
	j .L1727
.L1729:
	add t0, t0, 64
.L1730:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1732
	add t1, t1, -1
	sd t1, 0(t0)
	li t1, 64
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1730
.L1732:
	add t0, t0, -64
.L1733:
	ld t1, 0(t0)
	add t2, t0, 64
	sext.w t3, t1
	beqz t3, .L1754
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, 64
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, 64
	sd t1, 0(t2)
.L1735:
	sext.w t2, t1
	beqz t2, .L1737
	add t1, t1, -1
	add t2, t0, 64
	sd t1, 0(t2)
	j .L1735
.L1737:
	add t0, t0, 72
.L1738:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1740
	add t0, t0, 72
	j .L1738
.L1740:
	add t0, t0, -72
.L1741:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1733
	add t0, t0, 64
.L1743:
	ld t1, 0(t0)
	add t2, t0, -56
	sext.w t3, t1
	beqz t3, .L1745
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -56
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -56
	sd t1, 0(t2)
	j .L1743
.L1745:
	mv t0, t2
.L1746:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1753
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 8
	sub t0, t0, t1
.L1748:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1752
.L1749:
	add t1, t0, 64
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1751
	add t1, t1, -1
	add t2, t0, 64
	sd t1, 0(t2)
	j .L1749
.L1751:
	add t1, t1, 1
	add t2, t0, 64
	sd t1, 0(t2)
	add t0, t0, 80
	j .L1746
.L1752:
	add t0, t0, -72
	j .L1748
.L1753:
	add t0, t0, -80
	j .L1741
.L1754:
	mv t0, t2
.L1755:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1757
	add t1, t1, -1
	sd t1, 0(t0)
	li t1, 64
	sub t2, t0, t1
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1755
.L1757:
	add t1, t0, -64
.L1758:
	ld t0, 0(t1)
	add t2, t1, 64
	sext.w t3, t0
	beqz t3, .L1798
	add t0, t0, -1
	sd t0, 0(t1)
	add t0, t1, 64
	ld t0, 0(t0)
	add t0, t0, 1
	add t2, t1, 64
	sd t0, 0(t2)
	add t0, t1, 72
.L1760:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1768
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 48
.L1762:
	ld t1, 0(t0)
	add t2, t0, -40
	sext.w t3, t1
	beqz t3, .L1764
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -40
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -40
	sd t1, 0(t2)
	j .L1762
.L1764:
	mv t0, t2
.L1765:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1767
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1765
.L1767:
	add t0, t0, 64
	j .L1760
.L1768:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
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
	add t0, t0, -120
	j .L1769
.L1774:
	add t0, t0, 72
.L1775:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1777
	add t0, t0, 72
	j .L1775
.L1777:
	add t1, t0, -72
.L1778:
	ld t2, 0(t1)
	add t0, t1, 64
	sext.w t3, t2
	beqz t3, .L1794
.L1779:
	add t3, t1, 8
	ld t3, 0(t3)
	sext.w t4, t3
	beqz t4, .L1781
	add t3, t3, -1
	add t4, t1, 8
	sd t3, 0(t4)
	j .L1779
.L1781:
	add t2, t2, -1
	sd t2, 0(t1)
.L1782:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1790
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -64
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 56
	sub t0, t0, t1
.L1784:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L1786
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
	j .L1782
.L1790:
	add t0, t0, -56
.L1791:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1793
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1791
.L1793:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t1, t0, t1
	j .L1778
.L1794:
	add t0, t1, 64
	ld t0, 0(t0)
	add t0, t0, -1
	add t2, t1, 64
	sd t0, 0(t2)
.L1795:
	add t0, t1, 24
	ld t0, 0(t0)
	sext.w t2, t0
	beqz t2, .L1797
	add t0, t0, -1
	add t2, t1, 24
	sd t0, 0(t2)
	j .L1795
.L1797:
	add t0, t0, 1
	add t2, t1, 24
	sd t0, 0(t2)
	j .L1758
.L1798:
	mv t6, t2
	mv t2, t0
	mv t0, t6
	add t2, t2, 1
	sd t2, 0(t1)
.L1800:
	ld t1, 0(t0)
	add t2, t0, -64
	sext.w t3, t1
	beqz t3, .L1802
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -64
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -64
	sd t1, 0(t2)
	j .L1800
.L1802:
	mv t6, t0
	mv t0, t1
	mv t1, t6
	mv t6, t2
	mv t2, t0
	mv t0, t6
	add t2, t2, 1
	sd t2, 0(t1)
.L1804:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1903
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 64
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 72
.L1806:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1811
	add t0, t0, 48
.L1808:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1810
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 16
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1808
.L1810:
	add t0, t0, 24
	j .L1806
.L1811:
	add t0, t0, -72
.L1812:
	ld t1, 0(t0)
	add t2, t0, 8
	sext.w t3, t1
	beqz t3, .L1828
.L1813:
	add t2, t0, 8
	ld t2, 0(t2)
	sext.w t3, t2
	beqz t3, .L1815
	add t2, t2, -1
	add t3, t0, 8
	sd t2, 0(t3)
	j .L1813
.L1815:
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, 64
.L1816:
	ld t2, 0(t1)
	li t0, 56
	sub t0, t1, t0
	sext.w t3, t2
	bnez t3, .L1820
.L1817:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1819
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 56
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1817
.L1819:
	add t2, t0, -8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 80
	sub t0, t0, t1
	j .L1812
.L1820:
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, -64
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
.L1821:
	ld t1, 0(t0)
	add t2, t0, -8
	sext.w t3, t1
	beqz t3, .L1823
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
	j .L1821
.L1823:
	mv t0, t2
.L1824:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1826
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1824
.L1826:
	add t0, t0, 64
	mv t1, t0
	j .L1816
.L1828:
	mv t6, t2
	mv t2, t0
	mv t0, t6
	add t1, t2, 8
	ld t1, 0(t1)
	add t1, t1, 5
	add t2, t2, 8
	sd t1, 0(t2)
.L1830:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1835
	add t1, t1, -1
	sd t1, 0(t0)
.L1832:
	ld t1, 0(t0)
	add t2, t0, 72
	sext.w t3, t1
	beqz t3, .L1834
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, 72
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, 72
	sd t1, 0(t2)
	j .L1832
.L1834:
	mv t0, t2
	j .L1830
.L1835:
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t2, t0, 256
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	add t0, t0, 208
.L1836:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1838
	add t0, t0, -72
	j .L1836
.L1838:
	add t0, t0, 72
.L1839:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1889
	add t0, t0, 48
.L1841:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1843
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, -48
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	j .L1841
.L1843:
	add t1, t1, 1
	sd t1, 0(t0)
	li t1, 48
	sub t1, t0, t1
.L1844:
	ld t2, 0(t1)
	add t0, t1, 64
	sext.w t3, t2
	beqz t3, .L1860
	add t2, t2, -1
	sd t2, 0(t1)
	add t2, t1, 48
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
.L1846:
	ld t1, 0(t0)
	add t2, t0, -64
	sext.w t3, t1
	beqz t3, .L1848
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -64
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -64
	sd t1, 0(t2)
	j .L1846
.L1848:
	mv t0, t2
.L1849:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1859
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 64
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1851:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1858
.L1852:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1854
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L1852
.L1854:
	add t1, t1, 1
	add t2, t0, 32
	sd t1, 0(t2)
	add t0, t0, 72
.L1855:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1857
	add t0, t0, 72
	j .L1855
.L1857:
	add t2, t0, 8
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	j .L1849
.L1858:
	li t1, 72
	sub t0, t0, t1
	j .L1851
.L1859:
	mv t1, t0
	j .L1844
.L1860:
	add t2, t2, 1
	sd t2, 0(t1)
.L1861:
	ld t1, 0(t0)
	add t2, t0, -64
	sext.w t3, t1
	beqz t3, .L1863
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -64
	ld t1, 0(t1)
	add t1, t1, -1
	add t2, t0, -64
	sd t1, 0(t2)
	j .L1861
.L1863:
	mv t6, t0
	mv t0, t1
	mv t1, t6
	mv t6, t2
	mv t2, t0
	mv t0, t6
	add t2, t2, 1
	sd t2, 0(t1)
.L1865:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1882
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 64
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 48
.L1867:
	ld t1, 0(t0)
	add t2, t0, -48
	sext.w t3, t1
	beqz t3, .L1869
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, -48
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, -48
	sd t1, 0(t2)
	j .L1867
.L1869:
	mv t0, t2
.L1870:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1865
	add t1, t1, -1
	sd t1, 0(t0)
	add t2, t0, 48
	ld t1, 0(t2)
	add t1, t1, 1
	sd t1, 0(t2)
	li t1, 72
	sub t0, t0, t1
.L1872:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1881
.L1873:
	add t1, t0, 24
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1875
	add t1, t1, -1
	add t2, t0, 24
	sd t1, 0(t2)
	j .L1873
.L1875:
	add t1, t1, 1
	add t2, t0, 24
	sd t1, 0(t2)
	add t0, t0, 72
.L1876:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1880
.L1877:
	add t1, t0, 8
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1879
	add t1, t1, -1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L1877
.L1879:
	add t1, t1, 1
	add t2, t0, 8
	sd t1, 0(t2)
	j .L1870
.L1880:
	add t0, t0, 72
	j .L1876
.L1881:
	add t0, t0, -72
	j .L1872
.L1882:
	add t1, t1, 1
	sd t1, 0(t0)
	add t0, t0, 8
.L1883:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1888
	add t1, t1, -1
	sd t1, 0(t0)
	add t0, t0, -8
.L1885:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1887
	add t0, t0, 72
	j .L1885
.L1887:
	add t0, t0, -64
	j .L1883
.L1888:
	add t0, t0, 64
	j .L1839
.L1889:
	add t0, t0, -72
.L1890:
	ld t1, 0(t0)
	sext.w t1, t1
	bnez t1, .L1902
.L1891:
	add t1, t0, 32
	ld t1, 0(t1)
	sext.w t2, t1
	beqz t2, .L1893
	add t1, t1, -1
	add t2, t0, 32
	sd t1, 0(t2)
	j .L1891
.L1893:
	add t0, t0, 8
	ld t1, 0(t0)
	add t2, t1, 4
	sd t2, 0(t0)
	add t1, t1, 5
	sd t1, 0(t0)
.L1894:
	ld t1, 0(t0)
	sext.w t2, t1
	beqz t2, .L1899
	add t1, t1, -1
	sd t1, 0(t0)
.L1896:
	ld t1, 0(t0)
	add t2, t0, 72
	sext.w t3, t1
	beqz t3, .L1898
	add t1, t1, -1
	sd t1, 0(t0)
	add t1, t0, 72
	ld t1, 0(t1)
	add t1, t1, 1
	add t2, t0, 72
	sd t1, 0(t2)
	j .L1896
.L1898:
	mv t0, t2
	j .L1894
.L1899:
	add t2, t0, 40
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t2, t0, 256
	ld t1, 0(t2)
	add t1, t1, -1
	sd t1, 0(t2)
	add t0, t0, 208
.L1900:
	ld t1, 0(t0)
	sext.w t1, t1
	beqz t1, .L1804
	li t1, 72
	sub t0, t0, t1
	j .L1900
.L1902:
	add t0, t0, -72
	j .L1890
.L1903:
	add t0, t0, 24
	j .L34
.L1904:
	add t0, t0, -72
	j .L41
.L1905:
	li a0, 0
	ld s1, 0(sp)
	ld s2, 8(sp)
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.L1907:
	add t0, t0, -72
	j .L17
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
