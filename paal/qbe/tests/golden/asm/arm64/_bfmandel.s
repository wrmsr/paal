.text
.balign 16
.globl main
main:
	hint	#34
	mov	x16, #4112
	sub	sp, sp, x16
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	str	x19, [x29, 4120]
	str	x20, [x29, 4112]
	mov	x2, #4096
	movz	x1, #0
	add	x0, x29, #16
	bl	memset
	ldr	x0, [x29, 16]
	add	x0, x0, #13
	str	x0, [x29, 16]
.L1:
	ldr	x0, [x29, 16]
	cbz	w0, .L3
	sub	x0, x0, #1
	str	x0, [x29, 16]
	ldr	x0, [x29, 24]
	add	x0, x0, #2
	str	x0, [x29, 24]
	ldr	x0, [x29, 48]
	add	x0, x0, #5
	str	x0, [x29, 48]
	ldr	x0, [x29, 56]
	add	x0, x0, #2
	str	x0, [x29, 56]
	ldr	x0, [x29, 64]
	add	x0, x0, #1
	str	x0, [x29, 64]
	b	.L1
.L3:
	ldr	x0, [x29, 56]
	add	x0, x0, #6
	str	x0, [x29, 56]
	ldr	x0, [x29, 64]
	sub	x0, x0, #3
	str	x0, [x29, 64]
	add	x0, x29, #16
	add	x0, x0, #128
	ldr	x1, [x0]
	add	x1, x1, #15
	str	x1, [x0]
.L4:
	ldr	x1, [x0]
	cbz	w1, .L11
.L5:
	ldr	x1, [x0]
	cbz	w1, .L7
	add	x0, x0, #72
	b	.L5
.L7:
	add	x1, x1, #1
	str	x1, [x0]
.L8:
	ldr	x1, [x0]
	cbz	w1, .L10
	sub	x0, x0, #72
	b	.L8
.L10:
	add	x0, x0, #72
	ldr	x1, [x0]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L4
.L11:
	add	x1, x1, #1
	str	x1, [x0]
.L12:
	ldr	x1, [x0]
	cbz	w1, .L16
.L13:
	ldr	x1, [x0, #64]
	cbz	w1, .L15
	sub	x1, x1, #1
	str	x1, [x0, #64]
	b	.L13
.L15:
	add	x0, x0, #72
	b	.L12
.L16:
	sub	x0, x0, #72
.L17:
	ldr	x1, [x0]
	cbnz	w1, .L1796
.L18:
	ldr	x1, [x0, #64]
	cbz	w1, .L20
	sub	x1, x1, #1
	str	x1, [x0, #64]
	b	.L18
.L20:
	add	x1, x1, #1
	str	x1, [x0, #64]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #5
	str	x1, [x0]
.L21:
	ldr	x1, [x0]
	cbz	w1, .L26
	sub	x1, x1, #1
	str	x1, [x0]
	add	x1, x0, #72
.L23:
	ldr	x2, [x0]
	cbz	w2, .L25
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x1]
	add	x2, x2, #1
	str	x2, [x1]
	b	.L23
.L25:
	mov	x0, x1
	b	.L21
.L26:
	ldr	x1, [x0, #56]
	add	x1, x1, #1
	str	x1, [x0, #56]
	ldr	x1, [x0, #272]
	add	x1, x1, #1
	str	x1, [x0, #272]
	add	x0, x0, #136
.L27:
	ldr	x1, [x0]
	cbz	w1, .L29
	sub	x0, x0, #72
	b	.L27
.L29:
	add	x0, x0, #24
.L30:
	ldr	x1, [x0]
	cbz	w1, .L32
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L30
.L32:
	add	x1, x1, #1
	str	x1, [x0]
.L33:
	ldr	x1, [x0]
	cbz	w1, .L1795
	add	x0, x0, #48
.L35:
	ldr	x1, [x0]
	cbz	w1, .L39
.L36:
	ldr	x1, [x0, #56]
	cbz	w1, .L38
	sub	x1, x1, #1
	str	x1, [x0, #56]
	b	.L36
.L38:
	add	x0, x0, #72
	b	.L35
.L39:
	sub	x0, x0, #72
.L40:
	ldr	x1, [x0]
	cbnz	w1, .L1794
.L41:
	ldr	x1, [x0, #56]
	cbz	w1, .L43
	sub	x1, x1, #1
	str	x1, [x0, #56]
	b	.L41
.L43:
	add	x1, x1, #1
	str	x1, [x0, #56]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #4
	str	x1, [x0]
.L44:
	ldr	x1, [x0]
	cbz	w1, .L49
	sub	x1, x1, #1
	str	x1, [x0]
	add	x1, x0, #72
.L46:
	ldr	x2, [x0]
	cbz	w2, .L48
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x1]
	add	x2, x2, #1
	str	x2, [x1]
	b	.L46
.L48:
	mov	x0, x1
	b	.L44
.L49:
	ldr	x2, [x0, #48]
	add	x2, x2, #1
	str	x2, [x0, #48]
	add	x1, x1, #7
	str	x1, [x0]
.L50:
	ldr	x1, [x0]
	cbz	w1, .L55
	sub	x1, x1, #1
	str	x1, [x0]
	add	x1, x0, #72
.L52:
	ldr	x2, [x0]
	cbz	w2, .L54
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x1]
	add	x2, x2, #1
	str	x2, [x1]
	b	.L52
.L54:
	mov	x0, x1
	b	.L50
.L55:
	ldr	x1, [x0, #48]
	add	x1, x1, #1
	str	x1, [x0, #48]
	sub	x0, x0, #80
.L56:
	ldr	x1, [x0]
	cbz	w1, .L58
	sub	x0, x0, #72
	b	.L56
.L58:
	add	x1, x0, #24
.L59:
	ldr	x0, [x1]
	add	x19, x1, #48
	cbz	w0, .L1615
.L60:
	cbnz	w0, .L1614
.L61:
	ldr	x0, [x19]
	cbz	w0, .L68
	add	x1, x19, #56
	sub	x0, x1, #48
.L63:
	ldr	x2, [x1]
	cbnz	w2, .L67
.L64:
	ldr	x1, [x0]
	cbz	w1, .L66
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #48]
	add	x1, x1, #1
	str	x1, [x0, #48]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L64
.L66:
	add	x19, x0, #64
	b	.L61
.L67:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L63
.L68:
	sub	x0, x19, #72
.L69:
	ldr	x1, [x0]
	cbz	w1, .L71
	sub	x0, x0, #72
	b	.L69
.L71:
	add	x0, x0, #72
.L72:
	ldr	x1, [x0]
	cbz	w1, .L79
	add	x1, x0, #64
	sub	x0, x1, #56
.L74:
	ldr	x2, [x1]
	cbnz	w2, .L78
.L75:
	ldr	x1, [x0]
	cbz	w1, .L77
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #56]
	add	x1, x1, #1
	str	x1, [x0, #56]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L75
.L77:
	add	x0, x0, #64
	b	.L72
.L78:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L74
.L79:
	sub	x0, x0, #72
.L80:
	ldr	x1, [x0]
	cbz	w1, .L82
	sub	x0, x0, #72
	b	.L80
.L82:
	add	x1, x0, #56
	sub	x0, x1, #56
.L83:
	ldr	x2, [x1]
	cbnz	w2, .L1613
.L84:
	ldr	x1, [x0]
	cbz	w1, .L86
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #56]
	add	x1, x1, #1
	str	x1, [x0, #56]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	b	.L84
.L86:
	add	x0, x0, #72
	ldr	x1, [x0]
	add	x1, x1, #15
	str	x1, [x0]
.L87:
	ldr	x1, [x0]
	cbz	w1, .L112
.L88:
	ldr	x2, [x0]
	add	x1, x0, #72
	cbz	w2, .L90
	mov	x0, x1
	b	.L88
.L90:
	add	x2, x2, #1
	str	x2, [x0]
.L91:
	ldr	x2, [x0, #8]
	cbnz	w2, .L111
.L92:
	ldr	x2, [x0, #16]
	cbnz	w2, .L110
.L93:
	ldr	x2, [x0, #24]
	cbnz	w2, .L109
.L94:
	ldr	x2, [x0, #32]
	cbnz	w2, .L108
.L95:
	ldr	x2, [x0, #40]
	cbnz	w2, .L107
.L96:
	ldr	x2, [x0, #48]
	cbnz	w2, .L106
.L97:
	ldr	x2, [x0, #56]
	cbnz	w2, .L105
.L98:
	ldr	x2, [x0, #64]
	cbnz	w2, .L104
.L99:
	ldr	x2, [x1]
	cbnz	w2, .L103
.L100:
	ldr	x1, [x0]
	cbz	w1, .L102
	sub	x0, x0, #72
	b	.L100
.L102:
	add	x0, x0, #72
	ldr	x1, [x0]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L87
.L103:
	sub	x2, x2, #1
	str	x2, [x1]
	b	.L99
.L104:
	sub	x2, x2, #1
	str	x2, [x0, #64]
	b	.L98
.L105:
	sub	x2, x2, #1
	str	x2, [x0, #56]
	b	.L97
.L106:
	sub	x2, x2, #1
	str	x2, [x0, #48]
	b	.L96
.L107:
	sub	x2, x2, #1
	str	x2, [x0, #40]
	b	.L95
.L108:
	sub	x2, x2, #1
	str	x2, [x0, #32]
	b	.L94
.L109:
	sub	x2, x2, #1
	str	x2, [x0, #24]
	b	.L93
.L110:
	sub	x2, x2, #1
	str	x2, [x0, #16]
	b	.L92
.L111:
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L91
.L112:
	add	x1, x1, #1
	str	x1, [x0]
.L113:
	ldr	x1, [x0]
	cbz	w1, .L115
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #72
	b	.L113
.L115:
	sub	x0, x0, #72
.L116:
	ldr	x1, [x0]
	cbz	w1, .L118
	sub	x0, x0, #72
	b	.L116
.L118:
	add	x0, x0, #72
.L119:
	ldr	x1, [x0]
	cbz	w1, .L146
	ldr	x1, [x0, #8]
	sub	x1, x1, #1
	str	x1, [x0, #8]
	add	x1, x0, #40
	sub	x0, x1, #32
.L121:
	ldr	x2, [x1]
	cbnz	w2, .L145
.L122:
	ldr	x1, [x0]
	cbz	w1, .L134
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	sub	x0, x0, #8
.L124:
	ldr	x1, [x0]
	cbz	w1, .L131
	sub	x1, x1, #1
	str	x1, [x0]
	add	x1, x0, #16
	sub	x0, x1, #16
.L126:
	ldr	x2, [x1]
	cbnz	w2, .L130
.L127:
	ldr	x1, [x0]
	cbz	w1, .L129
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	b	.L127
.L129:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #72
	b	.L124
.L130:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L126
.L131:
	sub	x0, x0, #64
.L132:
	ldr	x1, [x0]
	cbz	w1, .L122
	sub	x0, x0, #72
	b	.L132
.L134:
	add	x0, x0, #72
.L135:
	ldr	x1, [x0]
	cbz	w1, .L137
	add	x0, x0, #72
	b	.L135
.L137:
	sub	x0, x0, #72
.L138:
	ldr	x1, [x0]
	add	x0, x0, #8
	cbz	w1, .L142
.L139:
	ldr	x1, [x0]
	cbz	w1, .L141
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L139
.L141:
	sub	x0, x0, #80
	b	.L138
.L142:
	ldr	x1, [x0]
	cbz	w1, .L144
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L142
.L144:
	ldur	x1, [x0, #-8]
	add	x1, x1, #1
	stur	x1, [x0, #-8]
	add	x0, x0, #56
	b	.L119
.L145:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L121
.L146:
	sub	x0, x0, #72
.L147:
	ldr	x1, [x0]
	cbz	w1, .L162
.L148:
	ldr	x2, [x0, #8]
	cbz	w2, .L150
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L148
.L150:
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #32
.L151:
	ldr	x1, [x0]
	cbz	w1, .L158
	sub	x1, x1, #1
	str	x1, [x0]
	ldur	x1, [x0, #-32]
	add	x1, x1, #1
	stur	x1, [x0, #-32]
	sub	x1, x0, #24
	sub	x0, x1, #8
.L153:
	ldr	x2, [x1]
	cbnz	w2, .L157
.L154:
	ldr	x1, [x0]
	cbz	w1, .L156
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L154
.L156:
	add	x0, x0, #32
	b	.L151
.L157:
	ldr	x3, [x0]
	sub	x3, x3, #1
	str	x3, [x0]
	sub	x2, x2, #1
	str	x2, [x1]
	ldur	x2, [x1, #-48]
	add	x2, x2, #1
	stur	x2, [x1, #-48]
	b	.L153
.L158:
	sub	x0, x0, #24
.L159:
	ldr	x1, [x0]
	cbz	w1, .L161
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L159
.L161:
	ldur	x1, [x0, #-8]
	add	x1, x1, #1
	stur	x1, [x0, #-8]
	sub	x0, x0, #80
	b	.L147
.L162:
	add	x0, x0, #72
.L163:
	ldr	x1, [x0]
	cbz	w1, .L165
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #72
	b	.L163
.L165:
	sub	x0, x0, #72
.L166:
	ldr	x1, [x0]
	cbz	w1, .L168
	sub	x0, x0, #72
	b	.L166
.L168:
	add	x0, x0, #72
.L169:
	ldr	x1, [x0]
	cbz	w1, .L196
	ldr	x1, [x0, #8]
	sub	x1, x1, #1
	str	x1, [x0, #8]
	add	x1, x0, #48
	sub	x0, x1, #40
.L171:
	ldr	x2, [x1]
	cbnz	w2, .L195
.L172:
	ldr	x1, [x0]
	cbz	w1, .L184
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	sub	x0, x0, #8
.L174:
	ldr	x1, [x0]
	cbz	w1, .L181
	sub	x1, x1, #1
	str	x1, [x0]
	add	x1, x0, #24
	sub	x0, x1, #24
.L176:
	ldr	x2, [x1]
	cbnz	w2, .L180
.L177:
	ldr	x1, [x0]
	cbz	w1, .L179
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	b	.L177
.L179:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #72
	b	.L174
.L180:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L176
.L181:
	sub	x0, x0, #64
.L182:
	ldr	x1, [x0]
	cbz	w1, .L172
	sub	x0, x0, #72
	b	.L182
.L184:
	add	x0, x0, #72
.L185:
	ldr	x1, [x0]
	cbz	w1, .L187
	add	x0, x0, #72
	b	.L185
.L187:
	sub	x0, x0, #72
.L188:
	ldr	x1, [x0]
	add	x0, x0, #16
	cbz	w1, .L192
.L189:
	ldr	x1, [x0]
	cbz	w1, .L191
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L189
.L191:
	sub	x0, x0, #88
	b	.L188
.L192:
	ldr	x1, [x0]
	cbz	w1, .L194
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L192
.L194:
	ldur	x1, [x0, #-16]
	add	x1, x1, #1
	stur	x1, [x0, #-16]
	add	x0, x0, #48
	b	.L169
.L195:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L171
.L196:
	sub	x0, x0, #72
.L197:
	ldr	x1, [x0]
	cbz	w1, .L212
.L198:
	ldr	x2, [x0, #8]
	cbz	w2, .L200
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L198
.L200:
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #32
.L201:
	ldr	x1, [x0]
	cbz	w1, .L208
	sub	x1, x1, #1
	str	x1, [x0]
	ldur	x1, [x0, #-32]
	add	x1, x1, #1
	stur	x1, [x0, #-32]
	sub	x1, x0, #24
	sub	x0, x1, #8
.L203:
	ldr	x2, [x1]
	cbnz	w2, .L207
.L204:
	ldr	x1, [x0]
	cbz	w1, .L206
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L204
.L206:
	add	x0, x0, #32
	b	.L201
.L207:
	ldr	x3, [x0]
	sub	x3, x3, #1
	str	x3, [x0]
	sub	x2, x2, #1
	str	x2, [x1]
	ldur	x2, [x1, #-48]
	add	x2, x2, #1
	stur	x2, [x1, #-48]
	b	.L203
.L208:
	sub	x0, x0, #24
.L209:
	ldr	x1, [x0]
	cbz	w1, .L211
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L209
.L211:
	ldur	x1, [x0, #-8]
	add	x1, x1, #1
	stur	x1, [x0, #-8]
	sub	x0, x0, #80
	b	.L197
.L212:
	add	x0, x0, #72
.L213:
	ldr	x1, [x0]
	cbz	w1, .L218
	add	x0, x0, #32
.L215:
	ldr	x1, [x0]
	cbz	w1, .L217
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #288
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L215
.L217:
	add	x0, x0, #40
	b	.L213
.L218:
	sub	x0, x0, #72
.L219:
	ldr	x1, [x0]
	cbz	w1, .L221
	sub	x0, x0, #72
	b	.L219
.L221:
	add	x0, x0, #72
	ldr	x1, [x0]
	add	x1, x1, #15
	str	x1, [x0]
.L222:
	ldr	x1, [x0]
	cbz	w1, .L229
.L223:
	ldr	x1, [x0]
	cbz	w1, .L225
	add	x0, x0, #72
	b	.L223
.L225:
	ldur	x1, [x0, #-72]
	sub	x1, x1, #1
	stur	x1, [x0, #-72]
	sub	x0, x0, #144
.L226:
	ldr	x1, [x0]
	cbz	w1, .L228
	sub	x0, x0, #72
	b	.L226
.L228:
	add	x0, x0, #72
	ldr	x1, [x0]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L222
.L229:
	add	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #168]
	add	x1, x1, #1
	str	x1, [x0, #168]
	add	x0, x0, #144
.L230:
	ldr	x1, [x0]
	cbz	w1, .L232
	sub	x0, x0, #72
	b	.L230
.L232:
	add	x0, x0, #72
.L233:
	ldr	x1, [x0]
	cbz	w1, .L279
	add	x1, x0, #24
	sub	x0, x1, #24
.L235:
	ldr	x2, [x1]
	cbz	w2, .L237
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	sub	x2, x2, #1
	str	x2, [x0]
	b	.L235
.L237:
	add	x2, x2, #1
	str	x2, [x1]
.L238:
	ldr	x2, [x0]
	add	x1, x0, #32
	cbz	w2, .L252
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x0, #24]
	sub	x2, x2, #1
	str	x2, [x0, #24]
	sub	x0, x1, #32
.L240:
	ldr	x2, [x1]
	cbnz	w2, .L251
.L241:
	ldr	x1, [x0]
	cbz	w1, .L238
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	sub	x0, x0, #72
.L243:
	ldr	x1, [x0]
	cbnz	w1, .L250
.L244:
	ldr	x1, [x0, #32]
	cbz	w1, .L246
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L244
.L246:
	add	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #72
.L247:
	ldr	x1, [x0]
	cbz	w1, .L249
	add	x0, x0, #72
	b	.L247
.L249:
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L241
.L250:
	sub	x0, x0, #72
	b	.L243
.L251:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L240
.L252:
	add	x2, x2, #1
	str	x2, [x0]
	sub	x0, x1, #32
.L253:
	ldr	x2, [x1]
	cbz	w2, .L255
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	sub	x2, x2, #1
	str	x2, [x0]
	b	.L253
.L255:
	add	x2, x2, #1
	str	x2, [x1]
.L256:
	ldr	x1, [x0]
	cbz	w1, .L272
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	sub	x1, x1, #1
	str	x1, [x0, #32]
	add	x1, x0, #24
	sub	x0, x1, #24
.L258:
	ldr	x2, [x1]
	cbnz	w2, .L271
.L259:
	ldr	x1, [x0]
	cbz	w1, .L256
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	sub	x0, x0, #72
.L261:
	ldr	x1, [x0]
	cbnz	w1, .L270
.L262:
	ldr	x1, [x0, #24]
	cbz	w1, .L264
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L262
.L264:
	add	x1, x1, #1
	str	x1, [x0, #24]
	add	x0, x0, #72
.L265:
	ldr	x1, [x0]
	cbnz	w1, .L269
.L266:
	ldr	x1, [x0, #8]
	cbz	w1, .L268
	sub	x1, x1, #1
	str	x1, [x0, #8]
	b	.L266
.L268:
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L259
.L269:
	add	x0, x0, #72
	b	.L265
.L270:
	sub	x0, x0, #72
	b	.L261
.L271:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L258
.L272:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
.L273:
	ldr	x1, [x0]
	cbz	w1, .L278
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x0, x0, #8
.L275:
	ldr	x1, [x0]
	cbz	w1, .L277
	add	x0, x0, #72
	b	.L275
.L277:
	sub	x0, x0, #64
	b	.L273
.L278:
	add	x0, x0, #64
	b	.L233
.L279:
	sub	x0, x0, #72
.L280:
	ldr	x1, [x0]
	cbz	w1, .L282
	sub	x0, x0, #72
	b	.L280
.L282:
	sub	x0, x0, #56
.L283:
	ldr	x1, [x0]
	cbz	w1, .L285
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	ldr	x1, [x0, #32]
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L283
.L285:
	ldr	x1, [x0, #72]
	add	x2, x1, #19
	str	x2, [x0, #72]
	add	x1, x1, #26
	str	x1, [x0, #72]
	add	x0, x0, #88
	sub	x1, x0, #32
.L286:
	ldr	x2, [x0]
	cbz	w2, .L288
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x1]
	add	x2, x2, #1
	str	x2, [x1]
	b	.L286
.L288:
	add	x0, x1, #16
.L289:
	ldr	x2, [x1]
	cbnz	w2, .L1610
.L290:
	ldr	x1, [x0]
	cbz	w1, .L1392
	ldur	x1, [x0, #-56]
	add	x1, x1, #1
	stur	x1, [x0, #-56]
	sub	x1, x0, #64
.L292:
	ldr	x2, [x1]
	add	x0, x1, #8
	cbnz	w2, .L1388
.L293:
	ldr	x1, [x0]
	cbz	w1, .L298
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x0, x0, #16
.L295:
	ldr	x1, [x0]
	cbz	w1, .L297
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	ldr	x1, [x0, #32]
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L295
.L297:
	add	x0, x0, #24
	b	.L293
.L298:
	add	x0, x0, #104
.L299:
	ldr	x1, [x0]
	cbz	w1, .L307
.L300:
	ldr	x1, [x0, #16]
	cbnz	w1, .L306
.L301:
	ldr	x1, [x0, #24]
	cbnz	w1, .L305
.L302:
	ldr	x1, [x0, #32]
	cbz	w1, .L304
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L302
.L304:
	add	x0, x0, #72
	b	.L299
.L305:
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L301
.L306:
	sub	x1, x1, #1
	str	x1, [x0, #16]
	b	.L300
.L307:
	sub	x0, x0, #72
.L308:
	ldr	x1, [x0]
	cbnz	w1, .L1387
.L309:
	ldr	x1, [x0, #24]
	cbz	w1, .L311
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L309
.L311:
	add	x0, x0, #72
.L312:
	ldr	x1, [x0]
	cbz	w1, .L319
	add	x1, x0, #40
	sub	x0, x1, #32
.L314:
	ldr	x2, [x1]
	cbnz	w2, .L318
.L315:
	ldr	x1, [x0]
	cbz	w1, .L317
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L315
.L317:
	add	x0, x0, #64
	b	.L312
.L318:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L314
.L319:
	sub	x0, x0, #72
.L320:
	ldr	x1, [x0]
	cbz	w1, .L322
	sub	x0, x0, #72
	b	.L320
.L322:
	add	x0, x0, #72
.L323:
	ldr	x1, [x0]
	cbz	w1, .L328
	add	x0, x0, #16
.L325:
	ldr	x1, [x0]
	cbz	w1, .L327
	sub	x1, x1, #1
	str	x1, [x0]
	ldur	x1, [x0, #-72]
	add	x1, x1, #1
	stur	x1, [x0, #-72]
	b	.L325
.L327:
	add	x0, x0, #56
	b	.L323
.L328:
	sub	x0, x0, #72
.L329:
	ldr	x1, [x0]
	cbz	w1, .L331
	sub	x0, x0, #72
	b	.L329
.L331:
	add	x0, x0, #72
	ldr	x1, [x0]
	add	x1, x1, #15
	str	x1, [x0]
.L332:
	ldr	x1, [x0]
	cbz	w1, .L357
.L333:
	ldr	x2, [x0]
	add	x1, x0, #72
	cbz	w2, .L335
	mov	x0, x1
	b	.L333
.L335:
	add	x2, x2, #1
	str	x2, [x0]
.L336:
	ldr	x2, [x0, #8]
	cbnz	w2, .L356
.L337:
	ldr	x2, [x0, #16]
	cbnz	w2, .L355
.L338:
	ldr	x2, [x0, #24]
	cbnz	w2, .L354
.L339:
	ldr	x2, [x0, #32]
	cbnz	w2, .L353
.L340:
	ldr	x2, [x0, #40]
	cbnz	w2, .L352
.L341:
	ldr	x2, [x0, #48]
	cbnz	w2, .L351
.L342:
	ldr	x2, [x0, #56]
	cbnz	w2, .L350
.L343:
	ldr	x2, [x0, #64]
	cbnz	w2, .L349
.L344:
	ldr	x2, [x1]
	cbnz	w2, .L348
.L345:
	ldr	x1, [x0]
	cbz	w1, .L347
	sub	x0, x0, #72
	b	.L345
.L347:
	add	x0, x0, #72
	ldr	x1, [x0]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L332
.L348:
	sub	x2, x2, #1
	str	x2, [x1]
	b	.L344
.L349:
	sub	x2, x2, #1
	str	x2, [x0, #64]
	b	.L343
.L350:
	sub	x2, x2, #1
	str	x2, [x0, #56]
	b	.L342
.L351:
	sub	x2, x2, #1
	str	x2, [x0, #48]
	b	.L341
.L352:
	sub	x2, x2, #1
	str	x2, [x0, #40]
	b	.L340
.L353:
	sub	x2, x2, #1
	str	x2, [x0, #32]
	b	.L339
.L354:
	sub	x2, x2, #1
	str	x2, [x0, #24]
	b	.L338
.L355:
	sub	x2, x2, #1
	str	x2, [x0, #16]
	b	.L337
.L356:
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L336
.L357:
	add	x1, x1, #1
	str	x1, [x0]
.L358:
	ldr	x1, [x0]
	cbz	w1, .L360
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #72
	b	.L358
.L360:
	sub	x0, x0, #72
.L361:
	ldr	x1, [x0]
	cbz	w1, .L363
	sub	x0, x0, #72
	b	.L361
.L363:
	add	x0, x0, #72
.L364:
	ldr	x1, [x0]
	cbz	w1, .L392
	ldr	x1, [x0, #8]
	sub	x1, x1, #1
	str	x1, [x0, #8]
	add	x1, x0, #48
	sub	x0, x1, #40
.L366:
	ldr	x2, [x1]
	cbnz	w2, .L391
.L367:
	ldr	x1, [x0]
	cbz	w1, .L380
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	sub	x0, x0, #8
.L369:
	ldr	x1, [x0]
	cbz	w1, .L377
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #16
.L371:
	ldr	x1, [x0]
	cbz	w1, .L373
	sub	x1, x1, #1
	str	x1, [x0]
	ldur	x1, [x0, #-16]
	add	x1, x1, #1
	stur	x1, [x0, #-16]
	b	.L371
.L373:
	sub	x0, x0, #16
.L374:
	ldr	x1, [x0]
	cbz	w1, .L376
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L374
.L376:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #72
	b	.L369
.L377:
	sub	x0, x0, #64
.L378:
	ldr	x1, [x0]
	cbz	w1, .L367
	sub	x0, x0, #72
	b	.L378
.L380:
	add	x0, x0, #72
.L381:
	ldr	x1, [x0]
	cbz	w1, .L383
	add	x0, x0, #72
	b	.L381
.L383:
	sub	x0, x0, #72
.L384:
	ldr	x1, [x0]
	add	x0, x0, #8
	cbz	w1, .L388
.L385:
	ldr	x1, [x0]
	cbz	w1, .L387
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L385
.L387:
	sub	x0, x0, #80
	b	.L384
.L388:
	ldr	x1, [x0]
	cbz	w1, .L390
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L388
.L390:
	ldur	x1, [x0, #-8]
	add	x1, x1, #1
	stur	x1, [x0, #-8]
	add	x0, x0, #56
	b	.L364
.L391:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L366
.L392:
	sub	x0, x0, #72
.L393:
	ldr	x1, [x0]
	cbz	w1, .L408
.L394:
	ldr	x2, [x0, #8]
	cbz	w2, .L396
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L394
.L396:
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #24
.L397:
	ldr	x1, [x0]
	cbz	w1, .L404
	sub	x1, x1, #1
	str	x1, [x0]
	ldur	x1, [x0, #-24]
	add	x1, x1, #1
	stur	x1, [x0, #-24]
	sub	x1, x0, #16
	sub	x0, x1, #8
.L399:
	ldr	x2, [x1]
	cbnz	w2, .L403
.L400:
	ldr	x1, [x0]
	cbz	w1, .L402
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L400
.L402:
	add	x0, x0, #24
	b	.L397
.L403:
	ldr	x3, [x0]
	sub	x3, x3, #1
	str	x3, [x0]
	sub	x2, x2, #1
	str	x2, [x1]
	ldur	x2, [x1, #-56]
	add	x2, x2, #1
	stur	x2, [x1, #-56]
	b	.L399
.L404:
	sub	x0, x0, #16
.L405:
	ldr	x1, [x0]
	cbz	w1, .L407
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L405
.L407:
	ldur	x1, [x0, #-8]
	add	x1, x1, #1
	stur	x1, [x0, #-8]
	sub	x0, x0, #80
	b	.L393
.L408:
	add	x0, x0, #72
.L409:
	ldr	x1, [x0]
	cbz	w1, .L417
	add	x0, x0, #48
.L411:
	ldr	x1, [x0]
	cbz	w1, .L413
	sub	x1, x1, #1
	str	x1, [x0]
	ldur	x1, [x0, #-40]
	add	x1, x1, #1
	stur	x1, [x0, #-40]
	b	.L411
.L413:
	sub	x0, x0, #40
.L414:
	ldr	x1, [x0]
	cbz	w1, .L416
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L414
.L416:
	add	x0, x0, #64
	b	.L409
.L417:
	sub	x0, x0, #72
.L418:
	ldr	x1, [x0]
	cbz	w1, .L420
	sub	x0, x0, #72
	b	.L418
.L420:
	add	x0, x0, #72
.L421:
	ldr	x1, [x0]
	cbz	w1, .L423
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #72
	b	.L421
.L423:
	sub	x0, x0, #72
.L424:
	ldr	x1, [x0]
	cbz	w1, .L426
	sub	x0, x0, #72
	b	.L424
.L426:
	add	x0, x0, #72
.L427:
	ldr	x1, [x0]
	cbz	w1, .L454
	ldr	x1, [x0, #8]
	sub	x1, x1, #1
	str	x1, [x0, #8]
	add	x1, x0, #48
	sub	x0, x1, #40
.L429:
	ldr	x2, [x1]
	cbnz	w2, .L453
.L430:
	ldr	x1, [x0]
	cbz	w1, .L442
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	sub	x0, x0, #8
.L432:
	ldr	x1, [x0]
	cbz	w1, .L439
	sub	x1, x1, #1
	str	x1, [x0]
	add	x1, x0, #16
	sub	x0, x1, #16
.L434:
	ldr	x2, [x1]
	cbnz	w2, .L438
.L435:
	ldr	x1, [x0]
	cbz	w1, .L437
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	b	.L435
.L437:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #72
	b	.L432
.L438:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L434
.L439:
	sub	x0, x0, #64
.L440:
	ldr	x1, [x0]
	cbz	w1, .L430
	sub	x0, x0, #72
	b	.L440
.L442:
	add	x0, x0, #72
.L443:
	ldr	x1, [x0]
	cbz	w1, .L445
	add	x0, x0, #72
	b	.L443
.L445:
	sub	x0, x0, #72
.L446:
	ldr	x1, [x0]
	add	x0, x0, #8
	cbz	w1, .L450
.L447:
	ldr	x1, [x0]
	cbz	w1, .L449
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L447
.L449:
	sub	x0, x0, #80
	b	.L446
.L450:
	ldr	x1, [x0]
	cbz	w1, .L452
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L450
.L452:
	ldur	x1, [x0, #-8]
	add	x1, x1, #1
	stur	x1, [x0, #-8]
	add	x0, x0, #56
	b	.L427
.L453:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L429
.L454:
	sub	x0, x0, #72
.L455:
	ldr	x1, [x0]
	cbz	w1, .L470
.L456:
	ldr	x2, [x0, #8]
	cbz	w2, .L458
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L456
.L458:
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #32
.L459:
	ldr	x1, [x0]
	cbz	w1, .L466
	sub	x1, x1, #1
	str	x1, [x0]
	ldur	x1, [x0, #-32]
	add	x1, x1, #1
	stur	x1, [x0, #-32]
	sub	x1, x0, #24
	sub	x0, x1, #8
.L461:
	ldr	x2, [x1]
	cbnz	w2, .L465
.L462:
	ldr	x1, [x0]
	cbz	w1, .L464
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L462
.L464:
	add	x0, x0, #32
	b	.L459
.L465:
	ldr	x3, [x0]
	sub	x3, x3, #1
	str	x3, [x0]
	sub	x2, x2, #1
	str	x2, [x1]
	ldur	x2, [x1, #-48]
	add	x2, x2, #1
	stur	x2, [x1, #-48]
	b	.L461
.L466:
	sub	x0, x0, #24
.L467:
	ldr	x1, [x0]
	cbz	w1, .L469
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L467
.L469:
	ldur	x1, [x0, #-8]
	add	x1, x1, #1
	stur	x1, [x0, #-8]
	sub	x0, x0, #80
	b	.L455
.L470:
	add	x0, x0, #72
.L471:
	ldr	x1, [x0]
	cbz	w1, .L476
	add	x0, x0, #32
.L473:
	ldr	x1, [x0]
	cbz	w1, .L475
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #288
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L473
.L475:
	add	x0, x0, #40
	b	.L471
.L476:
	sub	x0, x0, #72
.L477:
	ldr	x1, [x0]
	cbz	w1, .L479
	sub	x0, x0, #72
	b	.L477
.L479:
	add	x0, x0, #72
.L480:
	ldr	x1, [x0]
	cbz	w1, .L485
	add	x0, x0, #24
.L482:
	ldr	x1, [x0]
	cbz	w1, .L484
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #288
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L482
.L484:
	add	x0, x0, #48
	b	.L480
.L485:
	sub	x0, x0, #72
.L486:
	ldr	x1, [x0]
	cbz	w1, .L488
	sub	x0, x0, #72
	b	.L486
.L488:
	add	x0, x0, #72
	ldr	x1, [x0]
	add	x2, x1, #8
	str	x2, [x0]
	add	x1, x1, #15
	str	x1, [x0]
.L489:
	ldr	x1, [x0]
	cbz	w1, .L496
.L490:
	ldr	x1, [x0]
	cbz	w1, .L492
	add	x0, x0, #72
	b	.L490
.L492:
	ldur	x1, [x0, #-72]
	sub	x1, x1, #1
	stur	x1, [x0, #-72]
	sub	x0, x0, #144
.L493:
	ldr	x1, [x0]
	cbz	w1, .L495
	sub	x0, x0, #72
	b	.L493
.L495:
	add	x0, x0, #72
	ldr	x1, [x0]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L489
.L496:
	add	x1, x1, #1
	str	x1, [x0]
.L497:
	ldr	x1, [x0]
	cbz	w1, .L504
	add	x1, x0, #64
	sub	x0, x1, #56
.L499:
	ldr	x2, [x1]
	cbnz	w2, .L503
.L500:
	ldr	x1, [x0]
	cbz	w1, .L502
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #56]
	add	x1, x1, #1
	str	x1, [x0, #56]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L500
.L502:
	add	x0, x0, #64
	b	.L497
.L503:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L499
.L504:
	sub	x0, x0, #72
.L505:
	ldr	x1, [x0]
	cbz	w1, .L507
	sub	x0, x0, #72
	b	.L505
.L507:
	add	x0, x0, #72
.L508:
	ldr	x1, [x0]
	cbz	w1, .L512
.L509:
	ldr	x1, [x0, #48]
	cbz	w1, .L511
	sub	x1, x1, #1
	str	x1, [x0, #48]
	b	.L509
.L511:
	add	x0, x0, #72
	b	.L508
.L512:
	sub	x0, x0, #72
.L513:
	ldr	x1, [x0]
	cbz	w1, .L515
	sub	x0, x0, #72
	b	.L513
.L515:
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #40
.L516:
	ldr	x1, [x0]
	cbz	w1, .L518
	sub	x1, x1, #1
	str	x1, [x0]
	ldur	x1, [x0, #-8]
	sub	x1, x1, #1
	stur	x1, [x0, #-8]
	ldur	x1, [x0, #-40]
	add	x1, x1, #1
	stur	x1, [x0, #-40]
	b	.L516
.L518:
	add	x0, x0, #8
.L519:
	ldr	x1, [x0]
	cbz	w1, .L526
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #48
	add	x0, x1, #40
.L521:
	ldr	x2, [x1]
	cbnz	w2, .L525
.L522:
	ldr	x1, [x0]
	cbz	w1, .L524
	sub	x1, x1, #1
	str	x1, [x0]
	ldur	x1, [x0, #-40]
	add	x1, x1, #1
	stur	x1, [x0, #-40]
	b	.L522
.L524:
	ldur	x2, [x0, #-8]
	sub	x2, x2, #1
	add	x1, x1, #1
	stp	x2, x1, [x0, #-8]
	add	x0, x0, #8
	b	.L519
.L525:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x1, #32]
	add	x2, x2, #2
	str	x2, [x1, #32]
	b	.L521
.L526:
	sub	x0, x0, #8
.L527:
	ldr	x1, [x0]
	cbz	w1, .L529
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L527
.L529:
	sub	x0, x0, #40
.L530:
	ldr	x1, [x0]
	cbnz	w1, .L1386
.L531:
	ldr	x2, [x0, #48]
	cbz	w2, .L533
	sub	x2, x2, #1
	str	x2, [x0, #48]
	b	.L531
.L533:
	add	x1, x1, #1
	str	x1, [x0]
	add	x1, x0, #32
	sub	x0, x1, #32
.L534:
	ldr	x2, [x1]
	cbz	w2, .L536
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	sub	x2, x2, #1
	str	x2, [x0]
	b	.L534
.L536:
	add	x2, x2, #1
	str	x2, [x1]
.L537:
	ldr	x2, [x0]
	add	x1, x0, #32
	cbz	w2, .L659
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x1]
	sub	x2, x2, #1
	str	x2, [x1]
	add	x0, x0, #72
.L539:
	ldr	x1, [x0]
	cbz	w1, .L585
	add	x1, x0, #16
	sub	x0, x1, #16
.L541:
	ldr	x2, [x1]
	cbz	w2, .L543
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	sub	x2, x2, #1
	str	x2, [x0]
	b	.L541
.L543:
	add	x2, x2, #1
	str	x2, [x1]
.L544:
	ldr	x2, [x0]
	add	x1, x0, #24
	cbz	w2, .L558
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x0, #16]
	sub	x2, x2, #1
	str	x2, [x0, #16]
	sub	x0, x1, #24
.L546:
	ldr	x2, [x1]
	cbnz	w2, .L557
.L547:
	ldr	x1, [x0]
	cbz	w1, .L544
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	sub	x0, x0, #72
.L549:
	ldr	x1, [x0]
	cbnz	w1, .L556
.L550:
	ldr	x1, [x0, #24]
	cbz	w1, .L552
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L550
.L552:
	add	x1, x1, #1
	str	x1, [x0, #24]
	add	x0, x0, #72
.L553:
	ldr	x1, [x0]
	cbz	w1, .L555
	add	x0, x0, #72
	b	.L553
.L555:
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L547
.L556:
	sub	x0, x0, #72
	b	.L549
.L557:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L546
.L558:
	add	x2, x2, #1
	str	x2, [x0]
	sub	x0, x1, #24
.L559:
	ldr	x2, [x1]
	cbz	w2, .L561
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	sub	x2, x2, #1
	str	x2, [x0]
	b	.L559
.L561:
	add	x2, x2, #1
	str	x2, [x1]
.L562:
	ldr	x1, [x0]
	cbz	w1, .L578
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	sub	x1, x1, #1
	str	x1, [x0, #24]
	add	x1, x0, #16
	sub	x0, x1, #16
.L564:
	ldr	x2, [x1]
	cbnz	w2, .L577
.L565:
	ldr	x1, [x0]
	cbz	w1, .L562
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	sub	x0, x0, #72
.L567:
	ldr	x1, [x0]
	cbnz	w1, .L576
.L568:
	ldr	x1, [x0, #32]
	cbz	w1, .L570
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L568
.L570:
	add	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #72
.L571:
	ldr	x1, [x0]
	cbnz	w1, .L575
.L572:
	ldr	x1, [x0, #8]
	cbz	w1, .L574
	sub	x1, x1, #1
	str	x1, [x0, #8]
	b	.L572
.L574:
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L565
.L575:
	add	x0, x0, #72
	b	.L571
.L576:
	sub	x0, x0, #72
	b	.L567
.L577:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L564
.L578:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
.L579:
	ldr	x1, [x0]
	cbz	w1, .L584
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x0, x0, #8
.L581:
	ldr	x1, [x0]
	cbz	w1, .L583
	add	x0, x0, #72
	b	.L581
.L583:
	sub	x0, x0, #64
	b	.L579
.L584:
	add	x0, x0, #64
	b	.L539
.L585:
	sub	x0, x0, #72
.L586:
	ldr	x1, [x0]
	cbz	w1, .L588
	sub	x0, x0, #72
	b	.L586
.L588:
	add	x1, x0, #32
	sub	x0, x1, #32
.L589:
	ldr	x2, [x1]
	cbnz	w2, .L658
.L590:
	ldr	x1, [x0]
	cbz	w1, .L622
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #72
.L592:
	ldr	x1, [x0]
	cbz	w1, .L599
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x1, x0, #24
	sub	x0, x1, #16
.L594:
	ldr	x2, [x1]
	cbnz	w2, .L598
.L595:
	ldr	x1, [x0]
	cbz	w1, .L597
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L595
.L597:
	add	x0, x0, #64
	b	.L592
.L598:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	sub	x2, x2, #1
	str	x2, [x0]
	b	.L594
.L599:
	ldur	x1, [x0, #-64]
	add	x1, x1, #1
	stur	x1, [x0, #-64]
	sub	x0, x0, #72
.L600:
	ldr	x1, [x0]
	cbnz	w1, .L603
.L601:
	ldr	x1, [x0, #32]
	cbz	w1, .L590
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L601
.L603:
	add	x0, x0, #8
.L604:
	ldr	x2, [x0]
	add	x1, x0, #8
	cbnz	w2, .L613
.L605:
	ldr	x2, [x1]
	add	x0, x1, #8
	cbnz	w2, .L609
.L606:
	ldr	x1, [x0]
	cbz	w1, .L608
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L606
.L608:
	sub	x0, x0, #96
	b	.L600
.L609:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #32]
	add	x2, x2, #1
	str	x2, [x1, #32]
.L610:
	ldr	x1, [x0]
	cbz	w1, .L612
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	sub	x1, x1, #1
	str	x1, [x0, #24]
	ldur	x1, [x0, #-88]
	add	x1, x1, #1
	stur	x1, [x0, #-88]
	b	.L610
.L612:
	sub	x0, x0, #8
	mov	x1, x0
	b	.L605
.L613:
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x0, #40]
	add	x2, x2, #1
	str	x2, [x0, #40]
.L614:
	ldr	x2, [x1]
	add	x0, x1, #8
	cbnz	w2, .L618
.L615:
	ldr	x1, [x0]
	cbz	w1, .L617
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	sub	x1, x1, #1
	str	x1, [x0, #24]
	ldur	x1, [x0, #-88]
	add	x1, x1, #1
	stur	x1, [x0, #-88]
	b	.L615
.L617:
	sub	x0, x0, #16
	b	.L604
.L618:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #32]
	sub	x2, x2, #1
	str	x2, [x1, #32]
	ldur	x2, [x1, #-80]
	add	x2, x2, #1
	stur	x2, [x1, #-80]
.L619:
	ldr	x1, [x0]
	cbnz	w1, .L621
	sub	x0, x0, #8
	mov	x1, x0
	b	.L614
.L621:
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L619
.L622:
	add	x1, x0, #24
	sub	x0, x1, #24
.L623:
	ldr	x2, [x1]
	cbnz	w2, .L657
.L624:
	ldr	x1, [x0]
	cbz	w1, .L537
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	add	x0, x0, #72
.L626:
	ldr	x1, [x0]
	cbz	w1, .L633
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x1, x0, #16
	sub	x0, x1, #8
.L628:
	ldr	x2, [x1]
	cbnz	w2, .L632
.L629:
	ldr	x1, [x0]
	cbz	w1, .L631
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L629
.L631:
	add	x0, x0, #64
	b	.L626
.L632:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	sub	x2, x2, #1
	str	x2, [x0]
	b	.L628
.L633:
	ldur	x1, [x0, #-64]
	add	x1, x1, #1
	stur	x1, [x0, #-64]
	sub	x0, x0, #72
.L634:
	ldr	x1, [x0]
	cbz	w1, .L656
	add	x1, x0, #8
.L636:
	ldr	x2, [x1]
	add	x0, x1, #16
	cbnz	w2, .L646
.L637:
	ldr	x1, [x0]
	cbz	w1, .L642
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	sub	x0, x0, #8
.L639:
	ldr	x1, [x0]
	cbz	w1, .L641
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	sub	x1, x1, #1
	str	x1, [x0, #32]
	ldur	x1, [x0, #-80]
	add	x1, x1, #1
	stur	x1, [x0, #-80]
	b	.L639
.L641:
	add	x0, x0, #8
	b	.L637
.L642:
	sub	x0, x0, #8
.L643:
	ldr	x1, [x0]
	cbz	w1, .L645
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	b	.L643
.L645:
	sub	x0, x0, #88
	b	.L634
.L646:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #40]
	add	x2, x2, #1
	str	x2, [x1, #40]
.L647:
	ldr	x1, [x0]
	cbz	w1, .L652
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	sub	x1, x1, #1
	str	x1, [x0, #24]
	ldur	x1, [x0, #-88]
	add	x1, x1, #1
	stur	x1, [x0, #-88]
.L649:
	sub	x2, x0, #8
	ldr	x1, [x2]
	cbnz	w1, .L651
	add	x0, x2, #8
	b	.L647
.L651:
	sub	x1, x1, #1
	str	x1, [x2]
	ldr	x1, [x2, #32]
	add	x1, x1, #1
	str	x1, [x2, #32]
	b	.L649
.L652:
	sub	x0, x0, #8
.L653:
	ldr	x1, [x0]
	cbz	w1, .L655
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	sub	x1, x1, #1
	str	x1, [x0, #32]
	ldur	x1, [x0, #-80]
	add	x1, x1, #1
	stur	x1, [x0, #-80]
	b	.L653
.L655:
	sub	x0, x0, #8
	mov	x1, x0
	b	.L636
.L656:
	ldr	x1, [x0, #48]
	add	x1, x1, #1
	str	x1, [x0, #48]
	b	.L624
.L657:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L623
.L658:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L589
.L659:
	sub	x0, x1, #32
.L660:
	ldr	x2, [x1]
	cbz	w2, .L662
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L660
.L662:
	mov	x1, x0
.L663:
	ldr	x2, [x1]
	add	x0, x1, #72
	cbz	w2, .L689
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #32]
	add	x2, x2, #1
	str	x2, [x1, #32]
.L665:
	ldr	x1, [x0]
	cbz	w1, .L667
	add	x0, x0, #72
	b	.L665
.L667:
	sub	x0, x0, #72
.L668:
	ldr	x1, [x0]
	cbz	w1, .L688
	add	x0, x0, #8
.L670:
	ldr	x2, [x0]
	add	x1, x0, #8
	cbnz	w2, .L679
.L671:
	ldr	x2, [x1]
	add	x0, x1, #8
	cbnz	w2, .L675
.L672:
	ldr	x1, [x0]
	cbz	w1, .L674
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L672
.L674:
	sub	x0, x0, #96
	b	.L668
.L675:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #32]
	add	x2, x2, #1
	str	x2, [x1, #32]
.L676:
	ldr	x1, [x0]
	cbz	w1, .L678
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	sub	x1, x1, #1
	str	x1, [x0, #24]
	ldur	x1, [x0, #-88]
	add	x1, x1, #1
	stur	x1, [x0, #-88]
	b	.L676
.L678:
	sub	x0, x0, #8
	mov	x1, x0
	b	.L671
.L679:
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x0, #40]
	add	x2, x2, #1
	str	x2, [x0, #40]
.L680:
	ldr	x2, [x1]
	add	x0, x1, #8
	cbnz	w2, .L684
.L681:
	ldr	x1, [x0]
	cbz	w1, .L683
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	sub	x1, x1, #1
	str	x1, [x0, #24]
	ldur	x1, [x0, #-88]
	add	x1, x1, #1
	stur	x1, [x0, #-88]
	b	.L681
.L683:
	sub	x0, x0, #16
	b	.L670
.L684:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #32]
	sub	x2, x2, #1
	str	x2, [x1, #32]
	ldur	x2, [x1, #-80]
	add	x2, x2, #1
	stur	x2, [x1, #-80]
.L685:
	ldr	x1, [x0]
	cbz	w1, .L687
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L685
.L687:
	sub	x0, x0, #8
	mov	x1, x0
	b	.L680
.L688:
	mov	x1, x0
	b	.L663
.L689:
	mov	x17, x0
	mov	x0, x1
	mov	x1, x17
.L690:
	ldr	x2, [x0, #8]
	cbnz	w2, .L1385
.L691:
	ldr	x2, [x0, #24]
	cbnz	w2, .L1384
.L692:
	ldr	x2, [x0, #32]
	cbz	w2, .L694
	sub	x2, x2, #1
	str	x2, [x0, #32]
	b	.L692
.L694:
	mov	x0, x1
.L695:
	ldr	x1, [x0]
	cbz	w1, .L701
.L696:
	ldr	x1, [x0, #16]
	cbnz	w1, .L700
.L697:
	ldr	x1, [x0, #24]
	cbz	w1, .L699
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L697
.L699:
	add	x0, x0, #72
	b	.L695
.L700:
	sub	x1, x1, #1
	str	x1, [x0, #16]
	b	.L696
.L701:
	sub	x0, x0, #72
.L702:
	ldr	x1, [x0]
	cbz	w1, .L704
	sub	x0, x0, #72
	b	.L702
.L704:
	add	x0, x0, #72
.L705:
	ldr	x1, [x0]
	cbz	w1, .L713
	add	x0, x0, #40
.L707:
	ldr	x1, [x0]
	cbz	w1, .L709
	sub	x1, x1, #1
	str	x1, [x0]
	ldur	x1, [x0, #-32]
	add	x1, x1, #1
	stur	x1, [x0, #-32]
	b	.L707
.L709:
	sub	x0, x0, #32
.L710:
	ldr	x1, [x0]
	cbz	w1, .L712
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L710
.L712:
	add	x0, x0, #64
	b	.L705
.L713:
	sub	x0, x0, #72
.L714:
	ldr	x1, [x0]
	cbz	w1, .L716
	sub	x0, x0, #72
	b	.L714
.L716:
	add	x0, x0, #72
	ldr	x1, [x0]
	add	x1, x1, #15
	str	x1, [x0]
.L717:
	ldr	x1, [x0]
	cbz	w1, .L742
.L718:
	ldr	x2, [x0]
	add	x1, x0, #72
	cbz	w2, .L720
	mov	x0, x1
	b	.L718
.L720:
	add	x2, x2, #1
	str	x2, [x0]
.L721:
	ldr	x2, [x0, #8]
	cbnz	w2, .L741
.L722:
	ldr	x2, [x0, #16]
	cbnz	w2, .L740
.L723:
	ldr	x2, [x0, #24]
	cbnz	w2, .L739
.L724:
	ldr	x2, [x0, #32]
	cbnz	w2, .L738
.L725:
	ldr	x2, [x0, #40]
	cbnz	w2, .L737
.L726:
	ldr	x2, [x0, #48]
	cbnz	w2, .L736
.L727:
	ldr	x2, [x0, #56]
	cbnz	w2, .L735
.L728:
	ldr	x2, [x0, #64]
	cbnz	w2, .L734
.L729:
	ldr	x2, [x1]
	cbnz	w2, .L733
.L730:
	ldr	x1, [x0]
	cbz	w1, .L732
	sub	x0, x0, #72
	b	.L730
.L732:
	add	x0, x0, #72
	ldr	x1, [x0]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L717
.L733:
	sub	x2, x2, #1
	str	x2, [x1]
	b	.L729
.L734:
	sub	x2, x2, #1
	str	x2, [x0, #64]
	b	.L728
.L735:
	sub	x2, x2, #1
	str	x2, [x0, #56]
	b	.L727
.L736:
	sub	x2, x2, #1
	str	x2, [x0, #48]
	b	.L726
.L737:
	sub	x2, x2, #1
	str	x2, [x0, #40]
	b	.L725
.L738:
	sub	x2, x2, #1
	str	x2, [x0, #32]
	b	.L724
.L739:
	sub	x2, x2, #1
	str	x2, [x0, #24]
	b	.L723
.L740:
	sub	x2, x2, #1
	str	x2, [x0, #16]
	b	.L722
.L741:
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L721
.L742:
	add	x1, x1, #1
	str	x1, [x0]
.L743:
	ldr	x1, [x0]
	cbz	w1, .L745
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #72
	b	.L743
.L745:
	sub	x0, x0, #72
.L746:
	ldr	x1, [x0]
	cbz	w1, .L748
	sub	x0, x0, #72
	b	.L746
.L748:
	add	x0, x0, #72
.L749:
	ldr	x1, [x0]
	cbz	w1, .L776
	ldr	x1, [x0, #8]
	sub	x1, x1, #1
	str	x1, [x0, #8]
	add	x1, x0, #40
	sub	x0, x1, #32
.L751:
	ldr	x2, [x1]
	cbnz	w2, .L775
.L752:
	ldr	x1, [x0]
	cbz	w1, .L764
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	sub	x0, x0, #8
.L754:
	ldr	x1, [x0]
	cbz	w1, .L761
	sub	x1, x1, #1
	str	x1, [x0]
	add	x1, x0, #16
	sub	x0, x1, #16
.L756:
	ldr	x2, [x1]
	cbnz	w2, .L760
.L757:
	ldr	x1, [x0]
	cbz	w1, .L759
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L757
.L759:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #72
	b	.L754
.L760:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L756
.L761:
	sub	x0, x0, #64
.L762:
	ldr	x1, [x0]
	cbz	w1, .L752
	sub	x0, x0, #72
	b	.L762
.L764:
	add	x0, x0, #72
.L765:
	ldr	x1, [x0]
	cbz	w1, .L767
	add	x0, x0, #72
	b	.L765
.L767:
	sub	x0, x0, #72
.L768:
	ldr	x1, [x0]
	add	x0, x0, #8
	cbz	w1, .L772
.L769:
	ldr	x1, [x0]
	cbz	w1, .L771
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L769
.L771:
	sub	x0, x0, #80
	b	.L768
.L772:
	ldr	x1, [x0]
	cbz	w1, .L774
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L772
.L774:
	ldur	x1, [x0, #-8]
	add	x1, x1, #1
	stur	x1, [x0, #-8]
	add	x0, x0, #56
	b	.L749
.L775:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L751
.L776:
	sub	x0, x0, #72
.L777:
	ldr	x1, [x0]
	cbz	w1, .L792
.L778:
	ldr	x2, [x0, #8]
	cbz	w2, .L780
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L778
.L780:
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #24
.L781:
	ldr	x1, [x0]
	cbz	w1, .L788
	sub	x1, x1, #1
	str	x1, [x0]
	ldur	x1, [x0, #-24]
	add	x1, x1, #1
	stur	x1, [x0, #-24]
	sub	x1, x0, #16
	sub	x0, x1, #8
.L783:
	ldr	x2, [x1]
	cbnz	w2, .L787
.L784:
	ldr	x1, [x0]
	cbz	w1, .L786
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L784
.L786:
	add	x0, x0, #24
	b	.L781
.L787:
	ldr	x3, [x0]
	sub	x3, x3, #1
	str	x3, [x0]
	sub	x2, x2, #1
	str	x2, [x1]
	ldur	x2, [x1, #-56]
	add	x2, x2, #1
	stur	x2, [x1, #-56]
	b	.L783
.L788:
	sub	x0, x0, #16
.L789:
	ldr	x1, [x0]
	cbz	w1, .L791
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L789
.L791:
	ldur	x1, [x0, #-8]
	add	x1, x1, #1
	stur	x1, [x0, #-8]
	sub	x0, x0, #80
	b	.L777
.L792:
	add	x0, x0, #72
.L793:
	ldr	x1, [x0]
	cbz	w1, .L798
	add	x0, x0, #24
.L795:
	ldr	x1, [x0]
	cbz	w1, .L797
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #288
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L795
.L797:
	add	x0, x0, #48
	b	.L793
.L798:
	sub	x0, x0, #72
.L799:
	ldr	x1, [x0]
	cbnz	w1, .L1383
.L800:
	ldr	x1, [x0, #40]
	cbz	w1, .L802
	sub	x1, x1, #1
	str	x1, [x0, #40]
	b	.L800
.L802:
	add	x0, x0, #72
	ldr	x1, [x0]
	add	x1, x1, #15
	str	x1, [x0]
.L803:
	ldr	x1, [x0]
	cbz	w1, .L810
.L804:
	ldr	x1, [x0]
	cbz	w1, .L806
	add	x0, x0, #72
	b	.L804
.L806:
	ldur	x1, [x0, #-72]
	sub	x1, x1, #1
	stur	x1, [x0, #-72]
	sub	x0, x0, #144
.L807:
	ldr	x1, [x0]
	cbz	w1, .L809
	sub	x0, x0, #72
	b	.L807
.L809:
	add	x0, x0, #72
	ldr	x1, [x0]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L803
.L810:
	add	x1, x1, #1
	str	x1, [x0]
.L811:
	ldr	x1, [x0]
	cbz	w1, .L857
	add	x1, x0, #24
	sub	x0, x1, #24
.L813:
	ldr	x2, [x1]
	cbz	w2, .L815
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	sub	x2, x2, #1
	str	x2, [x0]
	b	.L813
.L815:
	add	x2, x2, #1
	str	x2, [x1]
.L816:
	ldr	x2, [x0]
	add	x1, x0, #32
	cbz	w2, .L830
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x0, #24]
	sub	x2, x2, #1
	str	x2, [x0, #24]
	sub	x0, x1, #32
.L818:
	ldr	x2, [x1]
	cbnz	w2, .L829
.L819:
	ldr	x1, [x0]
	cbz	w1, .L816
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	sub	x0, x0, #72
.L821:
	ldr	x1, [x0]
	cbnz	w1, .L828
.L822:
	ldr	x1, [x0, #32]
	cbz	w1, .L824
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L822
.L824:
	add	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #72
.L825:
	ldr	x1, [x0]
	cbz	w1, .L827
	add	x0, x0, #72
	b	.L825
.L827:
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L819
.L828:
	sub	x0, x0, #72
	b	.L821
.L829:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L818
.L830:
	add	x2, x2, #1
	str	x2, [x0]
	sub	x0, x1, #32
.L831:
	ldr	x2, [x1]
	cbz	w2, .L833
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	sub	x2, x2, #1
	str	x2, [x0]
	b	.L831
.L833:
	add	x2, x2, #1
	str	x2, [x1]
.L834:
	ldr	x1, [x0]
	cbz	w1, .L850
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	sub	x1, x1, #1
	str	x1, [x0, #32]
	add	x1, x0, #24
	sub	x0, x1, #24
.L836:
	ldr	x2, [x1]
	cbnz	w2, .L849
.L837:
	ldr	x1, [x0]
	cbz	w1, .L834
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	sub	x0, x0, #72
.L839:
	ldr	x1, [x0]
	cbnz	w1, .L848
.L840:
	ldr	x1, [x0, #24]
	cbz	w1, .L842
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L840
.L842:
	add	x1, x1, #1
	str	x1, [x0, #24]
	add	x0, x0, #72
.L843:
	ldr	x1, [x0]
	cbnz	w1, .L847
.L844:
	ldr	x1, [x0, #8]
	cbz	w1, .L846
	sub	x1, x1, #1
	str	x1, [x0, #8]
	b	.L844
.L846:
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L837
.L847:
	add	x0, x0, #72
	b	.L843
.L848:
	sub	x0, x0, #72
	b	.L839
.L849:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L836
.L850:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
.L851:
	ldr	x1, [x0]
	cbz	w1, .L856
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x0, x0, #8
.L853:
	ldr	x1, [x0]
	cbz	w1, .L855
	add	x0, x0, #72
	b	.L853
.L855:
	sub	x0, x0, #64
	b	.L851
.L856:
	add	x0, x0, #64
	b	.L811
.L857:
	sub	x0, x0, #72
.L858:
	ldr	x1, [x0]
	cbz	w1, .L860
	sub	x0, x0, #72
	b	.L858
.L860:
	add	x1, x0, #24
	sub	x0, x1, #24
.L861:
	ldr	x2, [x1]
	cbnz	w2, .L1382
.L862:
	ldr	x1, [x0]
	cbz	w1, .L892
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	add	x0, x0, #72
.L864:
	ldr	x1, [x0]
	cbz	w1, .L871
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x1, x0, #32
	sub	x0, x1, #24
.L866:
	ldr	x2, [x1]
	cbnz	w2, .L870
.L867:
	ldr	x1, [x0]
	cbz	w1, .L869
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L867
.L869:
	add	x0, x0, #64
	b	.L864
.L870:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	sub	x2, x2, #1
	str	x2, [x0]
	b	.L866
.L871:
	ldur	x1, [x0, #-64]
	add	x1, x1, #1
	stur	x1, [x0, #-64]
	sub	x0, x0, #72
.L872:
	ldr	x1, [x0]
	cbz	w1, .L862
	add	x0, x0, #8
.L874:
	ldr	x2, [x0]
	add	x1, x0, #16
	cbnz	w2, .L883
.L875:
	ldr	x2, [x1]
	add	x0, x1, #8
	cbnz	w2, .L879
.L876:
	ldr	x1, [x0]
	cbz	w1, .L878
	sub	x1, x1, #1
	str	x1, [x0]
	ldur	x1, [x0, #-16]
	add	x1, x1, #1
	stur	x1, [x0, #-16]
	b	.L876
.L878:
	sub	x0, x0, #104
	b	.L872
.L879:
	sub	x2, x2, #1
	str	x2, [x1]
	ldur	x2, [x1, #-8]
	add	x2, x2, #1
	stur	x2, [x1, #-8]
.L880:
	ldr	x1, [x0]
	cbz	w1, .L882
	sub	x1, x1, #1
	str	x1, [x0]
	ldur	x1, [x0, #-16]
	sub	x1, x1, #1
	stur	x1, [x0, #-16]
	ldur	x1, [x0, #-96]
	add	x1, x1, #1
	stur	x1, [x0, #-96]
	b	.L880
.L882:
	sub	x0, x0, #8
	mov	x1, x0
	b	.L875
.L883:
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x0, #8]
	add	x2, x2, #1
	str	x2, [x0, #8]
.L884:
	ldr	x2, [x1]
	add	x0, x1, #8
	cbnz	w2, .L888
.L885:
	ldr	x1, [x0]
	cbz	w1, .L887
	sub	x1, x1, #1
	str	x1, [x0]
	ldur	x1, [x0, #-16]
	sub	x1, x1, #1
	stur	x1, [x0, #-16]
	ldur	x1, [x0, #-96]
	add	x1, x1, #1
	stur	x1, [x0, #-96]
	b	.L885
.L887:
	sub	x0, x0, #24
	b	.L874
.L888:
	sub	x2, x2, #1
	str	x2, [x1]
	ldur	x2, [x1, #-8]
	sub	x2, x2, #1
	stur	x2, [x1, #-8]
	ldur	x2, [x1, #-88]
	add	x2, x2, #1
	stur	x2, [x1, #-88]
.L889:
	ldr	x1, [x0]
	cbz	w1, .L891
	sub	x1, x1, #1
	str	x1, [x0]
	ldur	x1, [x0, #-16]
	add	x1, x1, #1
	stur	x1, [x0, #-16]
	b	.L889
.L891:
	sub	x0, x0, #8
	mov	x1, x0
	b	.L884
.L892:
	add	x1, x0, #32
	sub	x0, x1, #32
.L893:
	ldr	x2, [x1]
	cbz	w2, .L895
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L893
.L895:
	mov	x1, x0
.L896:
	ldr	x2, [x1]
	add	x0, x1, #72
	cbnz	w2, .L1350
.L897:
	ldr	x1, [x0]
	cbz	w1, .L905
.L898:
	ldr	x1, [x0, #24]
	cbnz	w1, .L904
.L899:
	ldr	x1, [x0, #32]
	cbnz	w1, .L903
.L900:
	ldr	x1, [x0, #40]
	cbz	w1, .L902
	sub	x1, x1, #1
	str	x1, [x0, #40]
	b	.L900
.L902:
	add	x0, x0, #72
	b	.L897
.L903:
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L899
.L904:
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L898
.L905:
	sub	x0, x0, #72
.L906:
	ldr	x1, [x0]
	cbnz	w1, .L1349
.L907:
	ldr	x1, [x0, #24]
	cbnz	w1, .L1348
.L908:
	ldr	x1, [x0, #32]
	cbz	w1, .L910
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L908
.L910:
	add	x0, x0, #72
.L911:
	ldr	x1, [x0]
	cbz	w1, .L919
	add	x0, x0, #56
.L913:
	ldr	x1, [x0]
	cbz	w1, .L915
	sub	x1, x1, #1
	str	x1, [x0]
	ldur	x1, [x0, #-48]
	add	x1, x1, #1
	stur	x1, [x0, #-48]
	b	.L913
.L915:
	sub	x0, x0, #48
.L916:
	ldr	x1, [x0]
	cbz	w1, .L918
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #48]
	add	x1, x1, #1
	str	x1, [x0, #48]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L916
.L918:
	add	x0, x0, #64
	b	.L911
.L919:
	sub	x0, x0, #72
.L920:
	ldr	x1, [x0]
	cbz	w1, .L922
	sub	x0, x0, #72
	b	.L920
.L922:
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #40
.L923:
	ldr	x1, [x0]
	cbz	w1, .L925
	sub	x1, x1, #1
	str	x1, [x0]
	ldur	x1, [x0, #-8]
	sub	x1, x1, #1
	stur	x1, [x0, #-8]
	ldur	x1, [x0, #-40]
	add	x1, x1, #1
	stur	x1, [x0, #-40]
	b	.L923
.L925:
	add	x0, x0, #16
.L926:
	ldr	x1, [x0]
	cbz	w1, .L933
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #56
	add	x0, x1, #40
.L928:
	ldr	x2, [x1]
	cbnz	w2, .L932
.L929:
	ldr	x1, [x0]
	cbz	w1, .L931
	sub	x1, x1, #1
	str	x1, [x0]
	ldur	x1, [x0, #-40]
	add	x1, x1, #1
	stur	x1, [x0, #-40]
	b	.L929
.L931:
	ldur	x2, [x0, #-8]
	sub	x2, x2, #1
	add	x1, x1, #1
	stp	x2, x1, [x0, #-8]
	add	x0, x0, #16
	b	.L926
.L932:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x1, #32]
	add	x2, x2, #2
	str	x2, [x1, #32]
	b	.L928
.L933:
	sub	x0, x0, #16
.L934:
	ldr	x1, [x0]
	cbz	w1, .L936
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L934
.L936:
	sub	x0, x0, #40
.L937:
	ldr	x1, [x0]
	cbz	w1, .L939
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	b	.L937
.L939:
	add	x1, x1, #1
	str	x1, [x0]
	add	x1, x0, #32
	sub	x0, x1, #32
.L940:
	ldr	x2, [x1]
	cbz	w2, .L942
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	sub	x2, x2, #1
	str	x2, [x0]
	b	.L940
.L942:
	add	x2, x2, #1
	str	x2, [x1]
.L943:
	ldr	x2, [x0]
	add	x1, x0, #32
	cbz	w2, .L1072
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x1]
	sub	x2, x2, #1
	str	x2, [x1]
	add	x0, x0, #72
.L945:
	ldr	x1, [x0]
	cbz	w1, .L992
	add	x1, x0, #24
	sub	x0, x1, #24
.L947:
	ldr	x2, [x1]
	cbz	w2, .L949
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	sub	x2, x2, #1
	str	x2, [x0]
	b	.L947
.L949:
	add	x2, x2, #1
	str	x2, [x1]
.L950:
	ldr	x2, [x0]
	add	x1, x0, #16
	cbz	w2, .L964
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x0, #24]
	sub	x2, x2, #1
	str	x2, [x0, #24]
	sub	x0, x1, #16
.L952:
	ldr	x2, [x1]
	cbnz	w2, .L963
.L953:
	ldr	x1, [x0]
	cbz	w1, .L950
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	sub	x0, x0, #72
.L955:
	ldr	x1, [x0]
	cbnz	w1, .L962
.L956:
	ldr	x1, [x0, #32]
	cbz	w1, .L958
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L956
.L958:
	add	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #72
.L959:
	ldr	x1, [x0]
	cbz	w1, .L961
	add	x0, x0, #72
	b	.L959
.L961:
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L953
.L962:
	sub	x0, x0, #72
	b	.L955
.L963:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L952
.L964:
	add	x2, x2, #1
	str	x2, [x0]
	sub	x0, x1, #16
.L965:
	ldr	x2, [x1]
	cbz	w2, .L967
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	sub	x2, x2, #1
	str	x2, [x0]
	b	.L965
.L967:
	add	x2, x2, #1
	str	x2, [x1]
.L968:
	ldr	x1, [x0]
	cbz	w1, .L985
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	sub	x1, x1, #1
	str	x1, [x0, #16]
	add	x0, x0, #24
.L970:
	ldr	x1, [x0]
	cbz	w1, .L972
	sub	x1, x1, #1
	str	x1, [x0]
	ldur	x1, [x0, #-24]
	add	x1, x1, #1
	stur	x1, [x0, #-24]
	b	.L970
.L972:
	sub	x0, x0, #24
.L973:
	ldr	x1, [x0]
	cbz	w1, .L968
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	sub	x0, x0, #72
.L975:
	ldr	x1, [x0]
	cbnz	w1, .L984
.L976:
	ldr	x1, [x0, #24]
	cbz	w1, .L978
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L976
.L978:
	add	x1, x1, #1
	str	x1, [x0, #24]
	add	x0, x0, #72
.L979:
	ldr	x1, [x0]
	cbnz	w1, .L983
.L980:
	ldr	x1, [x0, #8]
	cbz	w1, .L982
	sub	x1, x1, #1
	str	x1, [x0, #8]
	b	.L980
.L982:
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L973
.L983:
	add	x0, x0, #72
	b	.L979
.L984:
	sub	x0, x0, #72
	b	.L975
.L985:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
.L986:
	ldr	x1, [x0]
	cbz	w1, .L991
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x0, x0, #8
.L988:
	ldr	x1, [x0]
	cbz	w1, .L990
	add	x0, x0, #72
	b	.L988
.L990:
	sub	x0, x0, #64
	b	.L986
.L991:
	add	x0, x0, #64
	b	.L945
.L992:
	sub	x0, x0, #72
.L993:
	ldr	x1, [x0]
	cbz	w1, .L995
	sub	x0, x0, #72
	b	.L993
.L995:
	add	x1, x0, #24
	sub	x0, x1, #24
.L996:
	ldr	x2, [x1]
	cbnz	w2, .L1071
.L997:
	ldr	x1, [x0]
	cbz	w1, .L1036
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	add	x0, x0, #72
.L999:
	ldr	x1, [x0]
	cbz	w1, .L1006
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x1, x0, #16
	sub	x0, x1, #8
.L1001:
	ldr	x2, [x1]
	cbnz	w2, .L1005
.L1002:
	ldr	x1, [x0]
	cbz	w1, .L1004
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1002
.L1004:
	add	x0, x0, #64
	b	.L999
.L1005:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	sub	x2, x2, #1
	str	x2, [x0]
	b	.L1001
.L1006:
	ldur	x1, [x0, #-64]
	add	x1, x1, #1
	stur	x1, [x0, #-64]
	sub	x0, x0, #72
.L1007:
	ldr	x1, [x0]
	cbnz	w1, .L1015
.L1008:
	ldr	x1, [x0, #40]
	cbz	w1, .L1010
	sub	x1, x1, #1
	str	x1, [x0, #40]
	b	.L1008
.L1010:
	add	x1, x0, #56
	sub	x0, x1, #56
.L1011:
	ldr	x2, [x1]
	cbnz	w2, .L1014
.L1012:
	ldr	x1, [x0]
	cbz	w1, .L997
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #56]
	add	x1, x1, #1
	str	x1, [x0, #56]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	b	.L1012
.L1014:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L1011
.L1015:
	add	x1, x0, #8
.L1016:
	ldr	x2, [x1]
	add	x0, x1, #16
	cbnz	w2, .L1026
.L1017:
	ldr	x1, [x0]
	cbz	w1, .L1022
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	sub	x0, x0, #8
.L1019:
	ldr	x1, [x0]
	cbz	w1, .L1021
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	sub	x1, x1, #1
	str	x1, [x0, #24]
	ldur	x1, [x0, #-80]
	add	x1, x1, #1
	stur	x1, [x0, #-80]
	b	.L1019
.L1021:
	add	x0, x0, #8
	b	.L1017
.L1022:
	sub	x0, x0, #8
.L1023:
	ldr	x1, [x0]
	cbz	w1, .L1025
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L1023
.L1025:
	sub	x0, x0, #88
	b	.L1007
.L1026:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #32]
	add	x2, x2, #1
	str	x2, [x1, #32]
.L1027:
	ldr	x1, [x0]
	cbz	w1, .L1032
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	sub	x1, x1, #1
	str	x1, [x0, #16]
	ldur	x1, [x0, #-88]
	add	x1, x1, #1
	stur	x1, [x0, #-88]
.L1029:
	sub	x2, x0, #8
	ldr	x1, [x2]
	cbnz	w1, .L1031
	add	x0, x2, #8
	b	.L1027
.L1031:
	sub	x1, x1, #1
	str	x1, [x2]
	ldr	x1, [x2, #24]
	add	x1, x1, #1
	str	x1, [x2, #24]
	b	.L1029
.L1032:
	sub	x0, x0, #8
.L1033:
	ldr	x1, [x0]
	cbz	w1, .L1035
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	sub	x1, x1, #1
	str	x1, [x0, #24]
	ldur	x1, [x0, #-80]
	add	x1, x1, #1
	stur	x1, [x0, #-80]
	b	.L1033
.L1035:
	sub	x0, x0, #8
	mov	x1, x0
	b	.L1016
.L1036:
	add	x1, x0, #32
	sub	x0, x1, #32
.L1037:
	ldr	x2, [x1]
	cbnz	w2, .L1070
.L1038:
	ldr	x1, [x0]
	cbnz	w1, .L1041
.L1039:
	ldr	x1, [x0, #32]
	cbz	w1, .L943
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1039
.L1041:
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #72
.L1042:
	ldr	x1, [x0]
	cbz	w1, .L1049
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x1, x0, #24
	sub	x0, x1, #16
.L1044:
	ldr	x2, [x1]
	cbnz	w2, .L1048
.L1045:
	ldr	x1, [x0]
	cbz	w1, .L1047
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1045
.L1047:
	add	x0, x0, #64
	b	.L1042
.L1048:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	sub	x2, x2, #1
	str	x2, [x0]
	b	.L1044
.L1049:
	ldur	x1, [x0, #-64]
	add	x1, x1, #1
	stur	x1, [x0, #-64]
	sub	x0, x0, #72
.L1050:
	ldr	x1, [x0]
	cbz	w1, .L1038
	add	x0, x0, #8
.L1052:
	ldr	x2, [x0]
	add	x1, x0, #8
	cbnz	w2, .L1061
.L1053:
	ldr	x2, [x1]
	add	x0, x1, #8
	cbnz	w2, .L1057
.L1054:
	ldr	x1, [x0]
	cbz	w1, .L1056
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1054
.L1056:
	sub	x0, x0, #96
	b	.L1050
.L1057:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #24]
	add	x2, x2, #1
	str	x2, [x1, #24]
.L1058:
	ldr	x1, [x0]
	cbz	w1, .L1060
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	sub	x1, x1, #1
	str	x1, [x0, #16]
	ldur	x1, [x0, #-88]
	add	x1, x1, #1
	stur	x1, [x0, #-88]
	b	.L1058
.L1060:
	sub	x0, x0, #8
	mov	x1, x0
	b	.L1053
.L1061:
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x0, #32]
	add	x2, x2, #1
	str	x2, [x0, #32]
.L1062:
	ldr	x2, [x1]
	add	x0, x1, #8
	cbnz	w2, .L1066
.L1063:
	ldr	x1, [x0]
	cbz	w1, .L1065
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	sub	x1, x1, #1
	str	x1, [x0, #16]
	ldur	x1, [x0, #-88]
	add	x1, x1, #1
	stur	x1, [x0, #-88]
	b	.L1063
.L1065:
	sub	x0, x0, #16
	b	.L1052
.L1066:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #24]
	sub	x2, x2, #1
	str	x2, [x1, #24]
	ldur	x2, [x1, #-80]
	add	x2, x2, #1
	stur	x2, [x1, #-80]
.L1067:
	ldr	x1, [x0]
	cbnz	w1, .L1069
	sub	x0, x0, #8
	mov	x1, x0
	b	.L1062
.L1069:
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1067
.L1070:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L1037
.L1071:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L996
.L1072:
	sub	x0, x1, #32
.L1073:
	ldr	x2, [x1]
	cbnz	w2, .L1347
.L1074:
	ldr	x1, [x0]
	cbz	w1, .L1107
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
.L1076:
	ldr	x1, [x0, #40]
	cbz	w1, .L1078
	sub	x1, x1, #1
	str	x1, [x0, #40]
	b	.L1076
.L1078:
	add	x1, x0, #56
	sub	x0, x1, #56
.L1079:
	ldr	x2, [x1]
	cbnz	w2, .L1106
.L1080:
	ldr	x1, [x0]
	cbz	w1, .L1082
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #56]
	add	x1, x1, #1
	str	x1, [x0, #56]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	b	.L1080
.L1082:
	add	x0, x0, #72
.L1083:
	ldr	x1, [x0]
	cbz	w1, .L1085
	add	x0, x0, #72
	b	.L1083
.L1085:
	sub	x0, x0, #72
.L1086:
	ldr	x1, [x0]
	cbz	w1, .L1074
	add	x0, x0, #8
.L1088:
	ldr	x2, [x0]
	add	x1, x0, #8
	cbnz	w2, .L1097
.L1089:
	ldr	x2, [x1]
	add	x0, x1, #8
	cbnz	w2, .L1093
.L1090:
	ldr	x1, [x0]
	cbz	w1, .L1092
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1090
.L1092:
	sub	x0, x0, #96
	b	.L1086
.L1093:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #24]
	add	x2, x2, #1
	str	x2, [x1, #24]
.L1094:
	ldr	x1, [x0]
	cbz	w1, .L1096
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	sub	x1, x1, #1
	str	x1, [x0, #16]
	ldur	x1, [x0, #-88]
	add	x1, x1, #1
	stur	x1, [x0, #-88]
	b	.L1094
.L1096:
	sub	x0, x0, #8
	mov	x1, x0
	b	.L1089
.L1097:
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x0, #32]
	add	x2, x2, #1
	str	x2, [x0, #32]
.L1098:
	ldr	x2, [x1]
	add	x0, x1, #8
	cbnz	w2, .L1102
.L1099:
	ldr	x1, [x0]
	cbz	w1, .L1101
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	sub	x1, x1, #1
	str	x1, [x0, #16]
	ldur	x1, [x0, #-88]
	add	x1, x1, #1
	stur	x1, [x0, #-88]
	b	.L1099
.L1101:
	sub	x0, x0, #16
	b	.L1088
.L1102:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #24]
	sub	x2, x2, #1
	str	x2, [x1, #24]
	ldur	x2, [x1, #-80]
	add	x2, x2, #1
	stur	x2, [x1, #-80]
.L1103:
	ldr	x1, [x0]
	cbz	w1, .L1105
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1103
.L1105:
	sub	x0, x0, #8
	mov	x1, x0
	b	.L1098
.L1106:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L1079
.L1107:
	add	x0, x0, #72
.L1108:
	ldr	x1, [x0]
	cbz	w1, .L1114
.L1109:
	ldr	x1, [x0, #16]
	cbnz	w1, .L1113
.L1110:
	ldr	x1, [x0, #24]
	cbz	w1, .L1112
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L1110
.L1112:
	add	x0, x0, #72
	b	.L1108
.L1113:
	sub	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1109
.L1114:
	sub	x0, x0, #72
.L1115:
	ldr	x1, [x0]
	cbnz	w1, .L1346
.L1116:
	ldr	x1, [x0, #24]
	cbnz	w1, .L1345
.L1117:
	ldr	x1, [x0, #32]
	cbz	w1, .L1119
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1117
.L1119:
	add	x0, x0, #72
.L1120:
	ldr	x1, [x0]
	cbz	w1, .L1127
	add	x1, x0, #40
	sub	x0, x1, #32
.L1122:
	ldr	x2, [x1]
	cbnz	w2, .L1126
.L1123:
	ldr	x1, [x0]
	cbz	w1, .L1125
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1123
.L1125:
	add	x0, x0, #64
	b	.L1120
.L1126:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L1122
.L1127:
	sub	x0, x0, #72
.L1128:
	ldr	x1, [x0]
	cbz	w1, .L1130
	sub	x0, x0, #72
	b	.L1128
.L1130:
	add	x0, x0, #72
.L1131:
	ldr	x1, [x0]
	cbz	w1, .L1138
	add	x1, x0, #48
	sub	x0, x1, #40
.L1133:
	ldr	x2, [x1]
	cbnz	w2, .L1137
.L1134:
	ldr	x1, [x0]
	cbz	w1, .L1136
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1134
.L1136:
	add	x0, x0, #64
	b	.L1131
.L1137:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L1133
.L1138:
	sub	x0, x0, #72
.L1139:
	ldr	x1, [x0]
	cbz	w1, .L1141
	sub	x0, x0, #72
	b	.L1139
.L1141:
	add	x0, x0, #72
	ldr	x1, [x0]
	add	x1, x1, #15
	str	x1, [x0]
.L1142:
	ldr	x1, [x0]
	cbz	w1, .L1167
.L1143:
	ldr	x2, [x0]
	add	x1, x0, #72
	cbz	w2, .L1145
	mov	x0, x1
	b	.L1143
.L1145:
	add	x2, x2, #1
	str	x2, [x0]
.L1146:
	ldr	x2, [x0, #8]
	cbnz	w2, .L1166
.L1147:
	ldr	x2, [x0, #16]
	cbnz	w2, .L1165
.L1148:
	ldr	x2, [x0, #24]
	cbnz	w2, .L1164
.L1149:
	ldr	x2, [x0, #32]
	cbnz	w2, .L1163
.L1150:
	ldr	x2, [x0, #40]
	cbnz	w2, .L1162
.L1151:
	ldr	x2, [x0, #48]
	cbnz	w2, .L1161
.L1152:
	ldr	x2, [x0, #56]
	cbnz	w2, .L1160
.L1153:
	ldr	x2, [x0, #64]
	cbnz	w2, .L1159
.L1154:
	ldr	x2, [x1]
	cbnz	w2, .L1158
.L1155:
	ldr	x1, [x0]
	cbz	w1, .L1157
	sub	x0, x0, #72
	b	.L1155
.L1157:
	add	x0, x0, #72
	ldr	x1, [x0]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L1142
.L1158:
	sub	x2, x2, #1
	str	x2, [x1]
	b	.L1154
.L1159:
	sub	x2, x2, #1
	str	x2, [x0, #64]
	b	.L1153
.L1160:
	sub	x2, x2, #1
	str	x2, [x0, #56]
	b	.L1152
.L1161:
	sub	x2, x2, #1
	str	x2, [x0, #48]
	b	.L1151
.L1162:
	sub	x2, x2, #1
	str	x2, [x0, #40]
	b	.L1150
.L1163:
	sub	x2, x2, #1
	str	x2, [x0, #32]
	b	.L1149
.L1164:
	sub	x2, x2, #1
	str	x2, [x0, #24]
	b	.L1148
.L1165:
	sub	x2, x2, #1
	str	x2, [x0, #16]
	b	.L1147
.L1166:
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L1146
.L1167:
	add	x1, x1, #1
	str	x1, [x0]
.L1168:
	ldr	x1, [x0]
	cbz	w1, .L1170
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #72
	b	.L1168
.L1170:
	sub	x0, x0, #72
.L1171:
	ldr	x1, [x0]
	cbz	w1, .L1173
	sub	x0, x0, #72
	b	.L1171
.L1173:
	add	x0, x0, #72
.L1174:
	ldr	x1, [x0]
	cbz	w1, .L1201
	ldr	x1, [x0, #8]
	sub	x1, x1, #1
	str	x1, [x0, #8]
	add	x1, x0, #40
	sub	x0, x1, #32
.L1176:
	ldr	x2, [x1]
	cbnz	w2, .L1200
.L1177:
	ldr	x1, [x0]
	cbz	w1, .L1189
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	sub	x0, x0, #8
.L1179:
	ldr	x1, [x0]
	cbz	w1, .L1186
	sub	x1, x1, #1
	str	x1, [x0]
	add	x1, x0, #16
	sub	x0, x1, #16
.L1181:
	ldr	x2, [x1]
	cbnz	w2, .L1185
.L1182:
	ldr	x1, [x0]
	cbz	w1, .L1184
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1182
.L1184:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #72
	b	.L1179
.L1185:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L1181
.L1186:
	sub	x0, x0, #64
.L1187:
	ldr	x1, [x0]
	cbz	w1, .L1177
	sub	x0, x0, #72
	b	.L1187
.L1189:
	add	x0, x0, #72
.L1190:
	ldr	x1, [x0]
	cbz	w1, .L1192
	add	x0, x0, #72
	b	.L1190
.L1192:
	sub	x0, x0, #72
.L1193:
	ldr	x1, [x0]
	add	x0, x0, #8
	cbz	w1, .L1197
.L1194:
	ldr	x1, [x0]
	cbz	w1, .L1196
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L1194
.L1196:
	sub	x0, x0, #80
	b	.L1193
.L1197:
	ldr	x1, [x0]
	cbz	w1, .L1199
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L1197
.L1199:
	ldur	x1, [x0, #-8]
	add	x1, x1, #1
	stur	x1, [x0, #-8]
	add	x0, x0, #56
	b	.L1174
.L1200:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L1176
.L1201:
	sub	x0, x0, #72
.L1202:
	ldr	x1, [x0]
	cbz	w1, .L1217
.L1203:
	ldr	x2, [x0, #8]
	cbz	w2, .L1205
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L1203
.L1205:
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #32
.L1206:
	ldr	x1, [x0]
	cbz	w1, .L1213
	sub	x1, x1, #1
	str	x1, [x0]
	ldur	x1, [x0, #-32]
	add	x1, x1, #1
	stur	x1, [x0, #-32]
	sub	x1, x0, #24
	sub	x0, x1, #8
.L1208:
	ldr	x2, [x1]
	cbnz	w2, .L1212
.L1209:
	ldr	x1, [x0]
	cbz	w1, .L1211
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1209
.L1211:
	add	x0, x0, #32
	b	.L1206
.L1212:
	ldr	x3, [x0]
	sub	x3, x3, #1
	str	x3, [x0]
	sub	x2, x2, #1
	str	x2, [x1]
	ldur	x2, [x1, #-48]
	add	x2, x2, #1
	stur	x2, [x1, #-48]
	b	.L1208
.L1213:
	sub	x0, x0, #24
.L1214:
	ldr	x1, [x0]
	cbz	w1, .L1216
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L1214
.L1216:
	ldur	x1, [x0, #-8]
	add	x1, x1, #1
	stur	x1, [x0, #-8]
	sub	x0, x0, #80
	b	.L1202
.L1217:
	add	x0, x0, #72
.L1218:
	ldr	x1, [x0]
	cbz	w1, .L1220
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #72
	b	.L1218
.L1220:
	sub	x0, x0, #72
.L1221:
	ldr	x1, [x0]
	cbz	w1, .L1223
	sub	x0, x0, #72
	b	.L1221
.L1223:
	add	x0, x0, #72
.L1224:
	ldr	x1, [x0]
	cbz	w1, .L1251
	ldr	x1, [x0, #8]
	sub	x1, x1, #1
	str	x1, [x0, #8]
	add	x1, x0, #48
	sub	x0, x1, #40
.L1226:
	ldr	x2, [x1]
	cbnz	w2, .L1250
.L1227:
	ldr	x1, [x0]
	cbz	w1, .L1239
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	sub	x0, x0, #8
.L1229:
	ldr	x1, [x0]
	cbz	w1, .L1236
	sub	x1, x1, #1
	str	x1, [x0]
	add	x1, x0, #24
	sub	x0, x1, #24
.L1231:
	ldr	x2, [x1]
	cbnz	w2, .L1235
.L1232:
	ldr	x1, [x0]
	cbz	w1, .L1234
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1232
.L1234:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #72
	b	.L1229
.L1235:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L1231
.L1236:
	sub	x0, x0, #64
.L1237:
	ldr	x1, [x0]
	cbz	w1, .L1227
	sub	x0, x0, #72
	b	.L1237
.L1239:
	add	x0, x0, #72
.L1240:
	ldr	x1, [x0]
	cbz	w1, .L1242
	add	x0, x0, #72
	b	.L1240
.L1242:
	sub	x0, x0, #72
.L1243:
	ldr	x1, [x0]
	add	x0, x0, #16
	cbz	w1, .L1247
.L1244:
	ldr	x1, [x0]
	cbz	w1, .L1246
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L1244
.L1246:
	sub	x0, x0, #88
	b	.L1243
.L1247:
	ldr	x1, [x0]
	cbz	w1, .L1249
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L1247
.L1249:
	ldur	x1, [x0, #-16]
	add	x1, x1, #1
	stur	x1, [x0, #-16]
	add	x0, x0, #48
	b	.L1224
.L1250:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L1226
.L1251:
	sub	x0, x0, #72
.L1252:
	ldr	x1, [x0]
	cbz	w1, .L1267
.L1253:
	ldr	x2, [x0, #8]
	cbz	w2, .L1255
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L1253
.L1255:
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #32
.L1256:
	ldr	x1, [x0]
	cbz	w1, .L1263
	sub	x1, x1, #1
	str	x1, [x0]
	ldur	x1, [x0, #-32]
	add	x1, x1, #1
	stur	x1, [x0, #-32]
	sub	x1, x0, #24
	sub	x0, x1, #8
.L1258:
	ldr	x2, [x1]
	cbnz	w2, .L1262
.L1259:
	ldr	x1, [x0]
	cbz	w1, .L1261
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1259
.L1261:
	add	x0, x0, #32
	b	.L1256
.L1262:
	ldr	x3, [x0]
	sub	x3, x3, #1
	str	x3, [x0]
	sub	x2, x2, #1
	str	x2, [x1]
	ldur	x2, [x1, #-48]
	add	x2, x2, #1
	stur	x2, [x1, #-48]
	b	.L1258
.L1263:
	sub	x0, x0, #24
.L1264:
	ldr	x1, [x0]
	cbz	w1, .L1266
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L1264
.L1266:
	ldur	x1, [x0, #-8]
	add	x1, x1, #1
	stur	x1, [x0, #-8]
	sub	x0, x0, #80
	b	.L1252
.L1267:
	add	x0, x0, #72
.L1268:
	ldr	x1, [x0]
	cbz	w1, .L1273
	add	x0, x0, #32
.L1270:
	ldr	x1, [x0]
	cbz	w1, .L1272
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #288
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1270
.L1272:
	add	x0, x0, #40
	b	.L1268
.L1273:
	sub	x0, x0, #72
.L1274:
	ldr	x1, [x0]
	cbz	w1, .L1276
	sub	x0, x0, #72
	b	.L1274
.L1276:
	add	x0, x0, #72
	ldr	x1, [x0]
	add	x1, x1, #15
	str	x1, [x0]
.L1277:
	ldr	x1, [x0]
	cbz	w1, .L1284
.L1278:
	ldr	x1, [x0]
	cbz	w1, .L1280
	add	x0, x0, #72
	b	.L1278
.L1280:
	ldur	x1, [x0, #-72]
	sub	x1, x1, #1
	stur	x1, [x0, #-72]
	sub	x0, x0, #144
.L1281:
	ldr	x1, [x0]
	cbz	w1, .L1283
	sub	x0, x0, #72
	b	.L1281
.L1283:
	add	x0, x0, #72
	ldr	x1, [x0]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L1277
.L1284:
	add	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #168]
	add	x1, x1, #1
	str	x1, [x0, #168]
	add	x0, x0, #144
.L1285:
	ldr	x1, [x0]
	cbz	w1, .L1287
	sub	x0, x0, #72
	b	.L1285
.L1287:
	add	x0, x0, #72
.L1288:
	ldr	x1, [x0]
	cbz	w1, .L1334
	add	x1, x0, #24
	sub	x0, x1, #24
.L1290:
	ldr	x2, [x1]
	cbz	w2, .L1292
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	sub	x2, x2, #1
	str	x2, [x0]
	b	.L1290
.L1292:
	add	x2, x2, #1
	str	x2, [x1]
.L1293:
	ldr	x2, [x0]
	add	x1, x0, #32
	cbz	w2, .L1307
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x0, #24]
	sub	x2, x2, #1
	str	x2, [x0, #24]
	sub	x0, x1, #32
.L1295:
	ldr	x2, [x1]
	cbnz	w2, .L1306
.L1296:
	ldr	x1, [x0]
	cbz	w1, .L1293
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	sub	x0, x0, #72
.L1298:
	ldr	x1, [x0]
	cbnz	w1, .L1305
.L1299:
	ldr	x1, [x0, #32]
	cbz	w1, .L1301
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1299
.L1301:
	add	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #72
.L1302:
	ldr	x1, [x0]
	cbz	w1, .L1304
	add	x0, x0, #72
	b	.L1302
.L1304:
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1296
.L1305:
	sub	x0, x0, #72
	b	.L1298
.L1306:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L1295
.L1307:
	add	x2, x2, #1
	str	x2, [x0]
	sub	x0, x1, #32
.L1308:
	ldr	x2, [x1]
	cbz	w2, .L1310
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	sub	x2, x2, #1
	str	x2, [x0]
	b	.L1308
.L1310:
	add	x2, x2, #1
	str	x2, [x1]
.L1311:
	ldr	x1, [x0]
	cbz	w1, .L1327
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	sub	x1, x1, #1
	str	x1, [x0, #32]
	add	x1, x0, #24
	sub	x0, x1, #24
.L1313:
	ldr	x2, [x1]
	cbnz	w2, .L1326
.L1314:
	ldr	x1, [x0]
	cbz	w1, .L1311
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	sub	x0, x0, #72
.L1316:
	ldr	x1, [x0]
	cbnz	w1, .L1325
.L1317:
	ldr	x1, [x0, #24]
	cbz	w1, .L1319
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L1317
.L1319:
	add	x1, x1, #1
	str	x1, [x0, #24]
	add	x0, x0, #72
.L1320:
	ldr	x1, [x0]
	cbnz	w1, .L1324
.L1321:
	ldr	x1, [x0, #8]
	cbz	w1, .L1323
	sub	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1321
.L1323:
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1314
.L1324:
	add	x0, x0, #72
	b	.L1320
.L1325:
	sub	x0, x0, #72
	b	.L1316
.L1326:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L1313
.L1327:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
.L1328:
	ldr	x1, [x0]
	cbz	w1, .L1333
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x0, x0, #8
.L1330:
	ldr	x1, [x0]
	cbz	w1, .L1332
	add	x0, x0, #72
	b	.L1330
.L1332:
	sub	x0, x0, #64
	b	.L1328
.L1333:
	add	x0, x0, #64
	b	.L1288
.L1334:
	sub	x0, x0, #72
.L1335:
	ldr	x1, [x0]
	cbz	w1, .L1337
	sub	x0, x0, #72
	b	.L1335
.L1337:
	ldr	x1, [x0, #16]
	sub	x1, x1, #1
	str	x1, [x0, #16]
	add	x0, x0, #32
	sub	x1, x0, #32
.L1338:
	ldr	x2, [x0]
	cbz	w2, .L1340
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x1]
	add	x2, x2, #1
	str	x2, [x1]
	b	.L1338
.L1340:
	add	x0, x1, #16
.L1341:
	ldr	x2, [x1]
	cbz	w2, .L290
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #32]
	add	x2, x2, #1
	str	x2, [x1, #32]
.L1343:
	ldr	x2, [x0]
	cbz	w2, .L1341
	sub	x2, x2, #1
	str	x2, [x0]
	b	.L1343
.L1345:
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L1116
.L1346:
	sub	x0, x0, #72
	b	.L1115
.L1347:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L1073
.L1348:
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L907
.L1349:
	sub	x0, x0, #72
	b	.L906
.L1350:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #32]
	add	x2, x2, #1
	str	x2, [x1, #32]
.L1351:
	ldr	x1, [x0]
	cbz	w1, .L1358
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x1, x0, #24
	sub	x0, x1, #16
.L1353:
	ldr	x2, [x1]
	cbnz	w2, .L1357
.L1354:
	ldr	x1, [x0]
	cbz	w1, .L1356
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1354
.L1356:
	add	x0, x0, #64
	b	.L1351
.L1357:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	sub	x2, x2, #1
	str	x2, [x0]
	b	.L1353
.L1358:
	ldur	x1, [x0, #-64]
	add	x1, x1, #1
	stur	x1, [x0, #-64]
	sub	x0, x0, #72
.L1359:
	ldr	x1, [x0]
	cbz	w1, .L1381
	add	x1, x0, #8
.L1361:
	ldr	x2, [x1]
	add	x0, x1, #24
	cbnz	w2, .L1371
.L1362:
	ldr	x1, [x0]
	cbz	w1, .L1367
	sub	x1, x1, #1
	str	x1, [x0]
	ldur	x1, [x0, #-16]
	add	x1, x1, #1
	stur	x1, [x0, #-16]
	sub	x0, x0, #8
.L1364:
	ldr	x1, [x0]
	cbz	w1, .L1366
	sub	x1, x1, #1
	str	x1, [x0]
	ldur	x1, [x0, #-8]
	sub	x1, x1, #1
	stur	x1, [x0, #-8]
	ldur	x1, [x0, #-88]
	add	x1, x1, #1
	stur	x1, [x0, #-88]
	b	.L1364
.L1366:
	add	x0, x0, #8
	b	.L1362
.L1367:
	sub	x0, x0, #8
.L1368:
	ldr	x1, [x0]
	cbz	w1, .L1370
	sub	x1, x1, #1
	str	x1, [x0]
	ldur	x1, [x0, #-8]
	add	x1, x1, #1
	stur	x1, [x0, #-8]
	b	.L1368
.L1370:
	sub	x0, x0, #96
	b	.L1359
.L1371:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #8]
	add	x2, x2, #1
	str	x2, [x1, #8]
.L1372:
	ldr	x1, [x0]
	cbz	w1, .L1377
	sub	x1, x1, #1
	str	x1, [x0]
	ldur	x1, [x0, #-16]
	sub	x1, x1, #1
	stur	x1, [x0, #-16]
	ldur	x1, [x0, #-96]
	add	x1, x1, #1
	stur	x1, [x0, #-96]
	sub	x0, x0, #8
.L1374:
	ldr	x1, [x0]
	cbz	w1, .L1376
	sub	x1, x1, #1
	str	x1, [x0]
	ldur	x1, [x0, #-8]
	add	x1, x1, #1
	stur	x1, [x0, #-8]
	b	.L1374
.L1376:
	add	x0, x0, #8
	b	.L1372
.L1377:
	sub	x0, x0, #8
.L1378:
	ldr	x1, [x0]
	cbz	w1, .L1380
	sub	x1, x1, #1
	str	x1, [x0]
	ldur	x1, [x0, #-8]
	sub	x1, x1, #1
	stur	x1, [x0, #-8]
	ldur	x1, [x0, #-88]
	add	x1, x1, #1
	stur	x1, [x0, #-88]
	b	.L1378
.L1380:
	sub	x0, x0, #16
	mov	x1, x0
	b	.L1361
.L1381:
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	mov	x1, x0
	b	.L896
.L1382:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L861
.L1383:
	sub	x0, x0, #72
	b	.L799
.L1384:
	sub	x2, x2, #1
	str	x2, [x0, #24]
	b	.L691
.L1385:
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L690
.L1386:
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	b	.L530
.L1387:
	sub	x0, x0, #72
	b	.L308
.L1388:
	sub	x2, x2, #1
	str	x2, [x1]
	ldur	x2, [x1, #-8]
	add	x2, x2, #1
	stur	x2, [x1, #-8]
	ldr	x2, [x1, #24]
	add	x2, x2, #1
	str	x2, [x1, #24]
.L1389:
	ldr	x1, [x0]
	cbz	w1, .L1391
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L1389
.L1391:
	mov	x1, x0
	b	.L292
.L1392:
	ldur	x1, [x0, #-16]
	add	x1, x1, #1
	stur	x1, [x0, #-16]
	add	x0, x0, #16
	sub	x20, x0, #32
.L1393:
	ldr	x1, [x0]
	cbz	w1, .L1395
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x20]
	sub	x1, x1, #1
	str	x1, [x20]
	b	.L1393
.L1395:
	add	x1, x1, #1
	str	x1, [x0]
	add	x19, x20, #32
.L1396:
	ldr	x0, [x20]
	cbnz	w0, .L1609
.L1397:
	ldr	x0, [x19]
	cbnz	w0, .L1608
.L1398:
	ldur	x1, [x19, #-24]
	cbnz	w1, .L1607
.L1399:
	ldur	x1, [x19, #-16]
	cbnz	w1, .L1606
.L1400:
	ldur	x1, [x19, #-8]
	cbnz	w1, .L1605
.L1401:
	cbnz	w0, .L1604
.L1402:
	ldr	x0, [x19, #8]
	cbnz	w0, .L1603
.L1403:
	ldr	x0, [x19, #16]
	cbz	w0, .L1405
	sub	x0, x0, #1
	str	x0, [x19, #16]
	b	.L1403
.L1405:
	add	x0, x19, #40
.L1406:
	ldr	x1, [x0]
	cbz	w1, .L1420
.L1407:
	ldr	x1, [x0, #8]
	cbnz	w1, .L1419
.L1408:
	ldr	x1, [x0, #16]
	cbnz	w1, .L1418
.L1409:
	ldr	x1, [x0, #24]
	cbnz	w1, .L1417
.L1410:
	ldr	x1, [x0, #32]
	cbnz	w1, .L1416
.L1411:
	ldr	x1, [x0, #40]
	cbnz	w1, .L1415
.L1412:
	ldr	x1, [x0, #48]
	cbz	w1, .L1414
	sub	x1, x1, #1
	str	x1, [x0, #48]
	b	.L1412
.L1414:
	add	x0, x0, #72
	b	.L1406
.L1415:
	sub	x1, x1, #1
	str	x1, [x0, #40]
	b	.L1411
.L1416:
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1410
.L1417:
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L1409
.L1418:
	sub	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1408
.L1419:
	sub	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1407
.L1420:
	sub	x0, x0, #72
.L1421:
	ldr	x1, [x0]
	cbz	w1, .L1423
	sub	x0, x0, #72
	b	.L1421
.L1423:
	add	x0, x0, #72
.L1424:
	ldr	x1, [x0]
	cbz	w1, .L1428
.L1425:
	ldr	x1, [x0, #40]
	cbz	w1, .L1427
	sub	x1, x1, #1
	str	x1, [x0, #40]
	b	.L1425
.L1427:
	add	x0, x0, #72
	b	.L1424
.L1428:
	sub	x0, x0, #72
.L1429:
	ldr	x1, [x0]
	cbz	w1, .L1431
	sub	x0, x0, #72
	b	.L1429
.L1431:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #11
	str	x1, [x0]
.L1432:
	ldr	x1, [x0]
	cbz	w1, .L1437
	sub	x1, x1, #1
	str	x1, [x0]
	add	x1, x0, #72
.L1434:
	ldr	x2, [x0]
	cbz	w2, .L1436
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x1]
	add	x2, x2, #1
	str	x2, [x1]
	b	.L1434
.L1436:
	mov	x0, x1
	b	.L1432
.L1437:
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	ldr	x1, [x0, #104]
	add	x1, x1, #1
	str	x1, [x0, #104]
	sub	x0, x0, #8
.L1438:
	ldr	x1, [x0]
	cbz	w1, .L1440
	sub	x0, x0, #72
	b	.L1438
.L1440:
	add	x1, x0, #56
	sub	x0, x1, #56
.L1441:
	ldr	x2, [x1]
	cbnz	w2, .L1602
.L1442:
	ldr	x1, [x0]
	add	x2, x0, #56
	cbz	w1, .L1462
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
.L1444:
	cbz	w1, .L1446
	sub	x1, x1, #1
	str	x1, [x2]
	b	.L1444
.L1446:
	add	x0, x0, #72
.L1447:
	ldr	x1, [x0]
	cbz	w1, .L1449
	add	x0, x0, #72
	b	.L1447
.L1449:
	sub	x0, x0, #72
.L1450:
	ldr	x1, [x0]
	cbz	w1, .L1442
	add	x1, x0, #56
	sub	x0, x1, #48
.L1452:
	ldr	x2, [x1]
	cbnz	w2, .L1461
.L1453:
	ldr	x1, [x0]
	cbz	w1, .L1460
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #48]
	add	x1, x1, #1
	str	x1, [x0, #48]
	sub	x0, x0, #8
.L1455:
	ldr	x1, [x0]
	cbnz	w1, .L1459
.L1456:
	ldr	x1, [x0, #56]
	cbz	w1, .L1458
	sub	x1, x1, #1
	str	x1, [x0, #56]
	b	.L1456
.L1458:
	add	x1, x1, #1
	str	x1, [x0, #56]
	add	x0, x0, #80
	b	.L1453
.L1459:
	sub	x0, x0, #72
	b	.L1455
.L1460:
	sub	x0, x0, #80
	b	.L1450
.L1461:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L1452
.L1462:
	sub	x1, x2, #56
.L1463:
	ldr	x0, [x2]
	cbnz	w0, .L1601
.L1464:
	ldr	x2, [x1]
	add	x0, x1, #56
	cbz	w2, .L1502
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	add	x0, x1, #72
.L1466:
	ldr	x1, [x0]
	cbz	w1, .L1473
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x1, x0, #40
	sub	x0, x1, #32
.L1468:
	ldr	x2, [x1]
	cbnz	w2, .L1472
.L1469:
	ldr	x1, [x0]
	cbz	w1, .L1471
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1469
.L1471:
	add	x0, x0, #64
	b	.L1466
.L1472:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	sub	x2, x2, #1
	str	x2, [x0]
	b	.L1468
.L1473:
	ldur	x1, [x0, #-16]
	add	x1, x1, #1
	stur	x1, [x0, #-16]
	sub	x0, x0, #72
.L1474:
	ldr	x1, [x0]
	cbz	w1, .L1479
	add	x0, x0, #40
.L1476:
	ldr	x1, [x0]
	cbz	w1, .L1478
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1476
.L1478:
	sub	x0, x0, #112
	b	.L1474
.L1479:
	add	x0, x0, #72
.L1480:
	ldr	x1, [x0]
	cbz	w1, .L1482
	add	x0, x0, #72
	b	.L1480
.L1482:
	sub	x1, x0, #72
.L1483:
	ldr	x2, [x1]
	add	x0, x1, #56
	cbz	w2, .L1498
.L1484:
	ldr	x3, [x1, #8]
	cbz	w3, .L1486
	sub	x3, x3, #1
	str	x3, [x1, #8]
	b	.L1484
.L1486:
	sub	x2, x2, #1
	str	x2, [x1]
.L1487:
	ldr	x1, [x0]
	cbz	w1, .L1494
	sub	x1, x1, #1
	str	x1, [x0]
	ldur	x1, [x0, #-56]
	add	x1, x1, #1
	stur	x1, [x0, #-56]
	sub	x1, x0, #48
	sub	x0, x1, #8
.L1489:
	ldr	x2, [x1]
	cbnz	w2, .L1493
.L1490:
	ldr	x1, [x0]
	cbz	w1, .L1492
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1490
.L1492:
	add	x0, x0, #56
	b	.L1487
.L1493:
	ldr	x3, [x0]
	sub	x3, x3, #1
	str	x3, [x0]
	sub	x2, x2, #1
	str	x2, [x1]
	ldur	x2, [x1, #-24]
	add	x2, x2, #1
	stur	x2, [x1, #-24]
	b	.L1489
.L1494:
	sub	x0, x0, #48
.L1495:
	ldr	x1, [x0]
	cbz	w1, .L1497
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #48]
	add	x1, x1, #1
	str	x1, [x0, #48]
	b	.L1495
.L1497:
	ldur	x1, [x0, #-8]
	add	x1, x1, #1
	stur	x1, [x0, #-8]
	sub	x1, x0, #80
	b	.L1483
.L1498:
	ldr	x2, [x0]
	sub	x2, x2, #1
	str	x2, [x0]
.L1499:
	ldr	x0, [x1, #24]
	cbz	w0, .L1501
	sub	x0, x0, #1
	str	x0, [x1, #24]
	b	.L1499
.L1501:
	add	x0, x0, #1
	str	x0, [x1, #24]
	b	.L1464
.L1502:
	mov	x17, x0
	mov	x0, x1
	mov	x1, x17
	add	x2, x2, #1
	str	x2, [x0]
	sub	x0, x1, #56
.L1503:
	ldr	x2, [x1]
	cbz	w2, .L1505
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	sub	x2, x2, #1
	str	x2, [x0]
	b	.L1503
.L1505:
	add	x2, x2, #1
	str	x2, [x1]
.L1506:
	ldr	x1, [x0]
	cbz	w1, .L1600
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #56]
	sub	x1, x1, #1
	str	x1, [x0, #56]
	add	x0, x0, #72
.L1508:
	ldr	x1, [x0]
	cbz	w1, .L1513
	add	x0, x0, #40
.L1510:
	ldr	x1, [x0]
	cbz	w1, .L1512
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1510
.L1512:
	add	x0, x0, #32
	b	.L1508
.L1513:
	sub	x1, x0, #72
.L1514:
	ldr	x2, [x1]
	add	x0, x1, #8
	cbz	w2, .L1528
.L1515:
	ldr	x3, [x0]
	cbz	w3, .L1517
	sub	x3, x3, #1
	str	x3, [x0]
	b	.L1515
.L1517:
	sub	x0, x2, #1
	str	x0, [x1]
	add	x0, x1, #56
.L1518:
	ldr	x2, [x0]
	sub	x1, x0, #48
	cbnz	w2, .L1522
.L1519:
	ldr	x0, [x1]
	cbz	w0, .L1521
	sub	x0, x0, #1
	str	x0, [x1]
	ldr	x0, [x1, #48]
	add	x0, x0, #1
	str	x0, [x1, #48]
	b	.L1519
.L1521:
	ldur	x0, [x1, #-8]
	add	x0, x0, #1
	stur	x0, [x1, #-8]
	sub	x1, x1, #80
	b	.L1514
.L1522:
	sub	x2, x2, #1
	str	x2, [x0]
	ldur	x2, [x0, #-56]
	add	x2, x2, #1
	stur	x2, [x0, #-56]
	sub	x0, x1, #8
.L1523:
	ldr	x2, [x1]
	cbnz	w2, .L1527
.L1524:
	ldr	x1, [x0]
	cbz	w1, .L1526
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1524
.L1526:
	add	x0, x0, #56
	b	.L1518
.L1527:
	ldr	x3, [x0]
	sub	x3, x3, #1
	str	x3, [x0]
	sub	x2, x2, #1
	str	x2, [x1]
	ldur	x2, [x1, #-24]
	add	x2, x2, #1
	stur	x2, [x1, #-24]
	b	.L1523
.L1528:
	ldr	x1, [x0]
	add	x1, x1, #5
	str	x1, [x0]
.L1529:
	ldr	x1, [x0]
	cbz	w1, .L1534
	sub	x1, x1, #1
	str	x1, [x0]
	add	x1, x0, #72
.L1531:
	ldr	x2, [x0]
	cbz	w2, .L1533
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x1]
	add	x2, x2, #1
	str	x2, [x1]
	b	.L1531
.L1533:
	mov	x0, x1
	b	.L1529
.L1534:
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	sub	x0, x0, #8
.L1535:
	ldr	x1, [x0]
	cbz	w1, .L1537
	sub	x0, x0, #72
	b	.L1535
.L1537:
	add	x0, x0, #72
.L1538:
	ldr	x1, [x0]
	cbz	w1, .L1586
	add	x1, x0, #40
	sub	x0, x1, #40
.L1540:
	ldr	x2, [x1]
	cbz	w2, .L1542
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	sub	x2, x2, #1
	str	x2, [x0]
	b	.L1540
.L1542:
	mov	x17, x0
	mov	x0, x1
	mov	x1, x17
	add	x2, x2, #1
	str	x2, [x0]
.L1543:
	ldr	x2, [x1]
	add	x0, x1, #56
	cbz	w2, .L1559
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #40]
	sub	x2, x2, #1
	str	x2, [x1, #40]
.L1545:
	ldr	x1, [x0]
	cbz	w1, .L1547
	sub	x1, x1, #1
	str	x1, [x0]
	ldur	x1, [x0, #-56]
	add	x1, x1, #1
	stur	x1, [x0, #-56]
	b	.L1545
.L1547:
	sub	x0, x0, #56
.L1548:
	ldr	x1, [x0]
	cbz	w1, .L1558
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #56]
	add	x1, x1, #1
	str	x1, [x0, #56]
	sub	x0, x0, #72
.L1550:
	ldr	x1, [x0]
	cbnz	w1, .L1557
.L1551:
	ldr	x1, [x0, #32]
	cbz	w1, .L1553
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1551
.L1553:
	add	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #72
.L1554:
	ldr	x1, [x0]
	cbz	w1, .L1556
	add	x0, x0, #72
	b	.L1554
.L1556:
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1548
.L1557:
	sub	x0, x0, #72
	b	.L1550
.L1558:
	mov	x1, x0
	b	.L1543
.L1559:
	add	x2, x2, #1
	str	x2, [x1]
.L1560:
	ldr	x1, [x0]
	cbz	w1, .L1562
	sub	x1, x1, #1
	str	x1, [x0]
	ldur	x1, [x0, #-56]
	sub	x1, x1, #1
	stur	x1, [x0, #-56]
	b	.L1560
.L1562:
	add	x1, x1, #1
	str	x1, [x0]
	sub	x0, x0, #56
.L1563:
	ldr	x1, [x0]
	cbz	w1, .L1579
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #56]
	sub	x1, x1, #1
	str	x1, [x0, #56]
	add	x1, x0, #40
	sub	x0, x1, #40
.L1565:
	ldr	x2, [x1]
	cbnz	w2, .L1578
.L1566:
	ldr	x1, [x0]
	cbz	w1, .L1563
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	sub	x0, x0, #72
.L1568:
	ldr	x1, [x0]
	cbnz	w1, .L1577
.L1569:
	ldr	x1, [x0, #24]
	cbz	w1, .L1571
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L1569
.L1571:
	add	x1, x1, #1
	str	x1, [x0, #24]
	add	x0, x0, #72
.L1572:
	ldr	x1, [x0]
	cbnz	w1, .L1576
.L1573:
	ldr	x1, [x0, #8]
	cbz	w1, .L1575
	sub	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1573
.L1575:
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1566
.L1576:
	add	x0, x0, #72
	b	.L1572
.L1577:
	sub	x0, x0, #72
	b	.L1568
.L1578:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L1565
.L1579:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
.L1580:
	ldr	x1, [x0]
	cbz	w1, .L1585
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x0, x0, #8
.L1582:
	ldr	x1, [x0]
	cbz	w1, .L1584
	add	x0, x0, #72
	b	.L1582
.L1584:
	sub	x0, x0, #64
	b	.L1580
.L1585:
	add	x0, x0, #64
	b	.L1538
.L1586:
	sub	x0, x0, #72
.L1587:
	ldr	x1, [x0]
	cbnz	w1, .L1599
.L1588:
	ldr	x1, [x0, #32]
	cbz	w1, .L1590
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1588
.L1590:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #5
	str	x1, [x0]
.L1591:
	ldr	x1, [x0]
	cbz	w1, .L1596
	sub	x1, x1, #1
	str	x1, [x0]
	add	x1, x0, #72
.L1593:
	ldr	x2, [x0]
	cbz	w2, .L1595
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x1]
	add	x2, x2, #1
	str	x2, [x1]
	b	.L1593
.L1595:
	mov	x0, x1
	b	.L1591
.L1596:
	ldr	x1, [x0, #32]
	sub	x1, x1, #1
	str	x1, [x0, #32]
	sub	x0, x0, #8
.L1597:
	ldr	x1, [x0]
	cbz	w1, .L1506
	sub	x0, x0, #72
	b	.L1597
.L1599:
	sub	x0, x0, #72
	b	.L1587
.L1600:
	add	x1, x0, #24
	b	.L59
.L1601:
	sub	x0, x0, #1
	str	x0, [x2]
	ldr	x0, [x1]
	add	x0, x0, #1
	str	x0, [x1]
	b	.L1463
.L1602:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L1441
.L1603:
	sub	x0, x0, #1
	str	x0, [x19, #8]
	b	.L1402
.L1604:
	sub	x0, x0, #1
	str	x0, [x19]
	b	.L1401
.L1605:
	sub	x1, x1, #1
	stur	x1, [x19, #-8]
	b	.L1400
.L1606:
	sub	x1, x1, #1
	stur	x1, [x19, #-16]
	b	.L1399
.L1607:
	sub	x1, x1, #1
	stur	x1, [x19, #-24]
	b	.L1398
.L1608:
	sub	x0, x0, #1
	str	x0, [x19]
	ldur	x0, [x19, #-56]
	bl	putchar
	b	.L1397
.L1609:
	sub	x0, x0, #1
	str	x0, [x20]
	ldr	x0, [x19]
	sub	x0, x0, #1
	str	x0, [x19]
	ldur	x0, [x20, #-16]
	bl	putchar
	b	.L1396
.L1610:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #32]
	add	x2, x2, #1
	str	x2, [x1, #32]
.L1611:
	ldr	x2, [x0]
	cbz	w2, .L289
	sub	x2, x2, #1
	str	x2, [x0]
	b	.L1611
.L1613:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L83
.L1614:
	sub	x0, x0, #1
	str	x0, [x1]
	b	.L60
.L1615:
	ldur	x0, [x1, #-32]
	bl	putchar
.L1616:
	ldr	x0, [x19]
	cbz	w0, .L1620
.L1617:
	ldr	x0, [x19, #48]
	cbz	w0, .L1619
	sub	x0, x0, #1
	str	x0, [x19, #48]
	b	.L1617
.L1619:
	add	x19, x19, #72
	b	.L1616
.L1620:
	sub	x0, x19, #72
.L1621:
	ldr	x1, [x0]
	cbz	w1, .L1623
	sub	x0, x0, #72
	b	.L1621
.L1623:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #10
	str	x1, [x0]
.L1624:
	ldr	x1, [x0]
	cbz	w1, .L1629
	sub	x1, x1, #1
	str	x1, [x0]
	add	x1, x0, #72
.L1626:
	ldr	x2, [x0]
	cbz	w2, .L1628
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x1]
	add	x2, x2, #1
	str	x2, [x1]
	b	.L1626
.L1628:
	mov	x0, x1
	b	.L1624
.L1629:
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	ldr	x1, [x0, #112]
	add	x1, x1, #1
	str	x1, [x0, #112]
	sub	x0, x0, #8
.L1630:
	ldr	x1, [x0]
	cbz	w1, .L1632
	sub	x0, x0, #72
	b	.L1630
.L1632:
	add	x0, x0, #64
.L1633:
	ldr	x1, [x0]
	cbz	w1, .L1635
	sub	x1, x1, #1
	str	x1, [x0]
	ldur	x1, [x0, #-64]
	add	x1, x1, #1
	stur	x1, [x0, #-64]
	b	.L1633
.L1635:
	sub	x0, x0, #64
.L1636:
	ldr	x1, [x0]
	add	x2, x0, #64
	cbnz	w1, .L1775
.L1637:
	ldr	x0, [x2]
	cbz	w0, .L1639
	sub	x0, x0, #1
	str	x0, [x2]
	ldur	x0, [x2, #-64]
	add	x0, x0, #1
	stur	x0, [x2, #-64]
	b	.L1637
.L1639:
	sub	x1, x2, #64
.L1640:
	ldr	x2, [x1]
	add	x0, x1, #64
	cbz	w2, .L1678
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	add	x0, x1, #72
.L1642:
	ldr	x1, [x0]
	cbz	w1, .L1649
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x1, x0, #48
	sub	x0, x1, #40
.L1644:
	ldr	x2, [x1]
	cbnz	w2, .L1648
.L1645:
	ldr	x1, [x0]
	cbz	w1, .L1647
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	b	.L1645
.L1647:
	add	x0, x0, #64
	b	.L1642
.L1648:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	sub	x2, x2, #1
	str	x2, [x0]
	b	.L1644
.L1649:
	ldur	x1, [x0, #-8]
	add	x1, x1, #1
	stur	x1, [x0, #-8]
	sub	x0, x0, #72
.L1650:
	ldr	x1, [x0]
	cbz	w1, .L1655
	add	x0, x0, #48
.L1652:
	ldr	x1, [x0]
	cbz	w1, .L1654
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1652
.L1654:
	sub	x0, x0, #120
	b	.L1650
.L1655:
	add	x0, x0, #72
.L1656:
	ldr	x1, [x0]
	cbz	w1, .L1658
	add	x0, x0, #72
	b	.L1656
.L1658:
	sub	x1, x0, #72
.L1659:
	ldr	x2, [x1]
	add	x0, x1, #64
	cbz	w2, .L1674
.L1660:
	ldr	x3, [x1, #8]
	cbz	w3, .L1662
	sub	x3, x3, #1
	str	x3, [x1, #8]
	b	.L1660
.L1662:
	sub	x2, x2, #1
	str	x2, [x1]
.L1663:
	ldr	x1, [x0]
	cbz	w1, .L1670
	sub	x1, x1, #1
	str	x1, [x0]
	ldur	x1, [x0, #-64]
	add	x1, x1, #1
	stur	x1, [x0, #-64]
	sub	x1, x0, #56
	sub	x0, x1, #8
.L1665:
	ldr	x2, [x1]
	cbnz	w2, .L1669
.L1666:
	ldr	x1, [x0]
	cbz	w1, .L1668
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1666
.L1668:
	add	x0, x0, #64
	b	.L1663
.L1669:
	ldr	x3, [x0]
	sub	x3, x3, #1
	str	x3, [x0]
	sub	x2, x2, #1
	str	x2, [x1]
	ldur	x2, [x1, #-16]
	add	x2, x2, #1
	stur	x2, [x1, #-16]
	b	.L1665
.L1670:
	sub	x0, x0, #56
.L1671:
	ldr	x1, [x0]
	cbz	w1, .L1673
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #56]
	add	x1, x1, #1
	str	x1, [x0, #56]
	b	.L1671
.L1673:
	ldur	x1, [x0, #-8]
	add	x1, x1, #1
	stur	x1, [x0, #-8]
	sub	x1, x0, #80
	b	.L1659
.L1674:
	ldr	x2, [x0]
	sub	x2, x2, #1
	str	x2, [x0]
.L1675:
	ldr	x0, [x1, #24]
	cbz	w0, .L1677
	sub	x0, x0, #1
	str	x0, [x1, #24]
	b	.L1675
.L1677:
	add	x0, x0, #1
	str	x0, [x1, #24]
	b	.L1640
.L1678:
	mov	x17, x0
	mov	x0, x1
	mov	x1, x17
	add	x2, x2, #1
	str	x2, [x0]
	sub	x0, x1, #64
.L1679:
	ldr	x2, [x1]
	cbz	w2, .L1681
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	sub	x2, x2, #1
	str	x2, [x0]
	b	.L1679
.L1681:
	add	x2, x2, #1
	str	x2, [x1]
.L1682:
	ldr	x1, [x0]
	cbz	w1, .L1774
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #64]
	sub	x1, x1, #1
	str	x1, [x0, #64]
	add	x0, x0, #72
.L1684:
	ldr	x1, [x0]
	cbz	w1, .L1689
	add	x0, x0, #48
.L1686:
	ldr	x1, [x0]
	cbz	w1, .L1688
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1686
.L1688:
	add	x0, x0, #24
	b	.L1684
.L1689:
	sub	x1, x0, #72
.L1690:
	ldr	x2, [x1]
	add	x0, x1, #8
	cbz	w2, .L1704
.L1691:
	ldr	x3, [x0]
	cbz	w3, .L1693
	sub	x3, x3, #1
	str	x3, [x0]
	b	.L1691
.L1693:
	sub	x0, x2, #1
	str	x0, [x1]
	add	x0, x1, #64
.L1694:
	ldr	x2, [x0]
	sub	x1, x0, #56
	cbnz	w2, .L1698
.L1695:
	ldr	x0, [x1]
	cbz	w0, .L1697
	sub	x0, x0, #1
	str	x0, [x1]
	ldr	x0, [x1, #56]
	add	x0, x0, #1
	str	x0, [x1, #56]
	b	.L1695
.L1697:
	ldur	x0, [x1, #-8]
	add	x0, x0, #1
	stur	x0, [x1, #-8]
	sub	x1, x1, #80
	b	.L1690
.L1698:
	sub	x2, x2, #1
	str	x2, [x0]
	ldur	x2, [x0, #-64]
	add	x2, x2, #1
	stur	x2, [x0, #-64]
	sub	x0, x1, #8
.L1699:
	ldr	x2, [x1]
	cbnz	w2, .L1703
.L1700:
	ldr	x1, [x0]
	cbz	w1, .L1702
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1700
.L1702:
	add	x0, x0, #64
	b	.L1694
.L1703:
	ldr	x3, [x0]
	sub	x3, x3, #1
	str	x3, [x0]
	sub	x2, x2, #1
	str	x2, [x1]
	ldur	x2, [x1, #-16]
	add	x2, x2, #1
	stur	x2, [x1, #-16]
	b	.L1699
.L1704:
	ldr	x1, [x0]
	add	x1, x1, #5
	str	x1, [x0]
.L1705:
	ldr	x1, [x0]
	cbz	w1, .L1710
	sub	x1, x1, #1
	str	x1, [x0]
	add	x1, x0, #72
.L1707:
	ldr	x2, [x0]
	cbz	w2, .L1709
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x1]
	add	x2, x2, #1
	str	x2, [x1]
	b	.L1707
.L1709:
	mov	x0, x1
	b	.L1705
.L1710:
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	ldr	x1, [x0, #256]
	add	x1, x1, #1
	str	x1, [x0, #256]
	add	x0, x0, #208
.L1711:
	ldr	x1, [x0]
	cbz	w1, .L1713
	sub	x0, x0, #72
	b	.L1711
.L1713:
	add	x0, x0, #72
.L1714:
	ldr	x1, [x0]
	cbz	w1, .L1760
	add	x0, x0, #48
.L1716:
	ldr	x1, [x0]
	cbz	w1, .L1718
	sub	x1, x1, #1
	str	x1, [x0]
	ldur	x1, [x0, #-48]
	sub	x1, x1, #1
	stur	x1, [x0, #-48]
	b	.L1716
.L1718:
	add	x1, x1, #1
	str	x1, [x0]
	sub	x0, x0, #48
.L1719:
	ldr	x2, [x0]
	add	x1, x0, #64
	cbz	w2, .L1733
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x0, #48]
	sub	x2, x2, #1
	str	x2, [x0, #48]
	sub	x0, x1, #64
.L1721:
	ldr	x2, [x1]
	cbnz	w2, .L1732
.L1722:
	ldr	x1, [x0]
	cbz	w1, .L1719
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #64]
	add	x1, x1, #1
	str	x1, [x0, #64]
	sub	x0, x0, #72
.L1724:
	ldr	x1, [x0]
	cbnz	w1, .L1731
.L1725:
	ldr	x1, [x0, #32]
	cbz	w1, .L1727
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1725
.L1727:
	add	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #72
.L1728:
	ldr	x1, [x0]
	cbz	w1, .L1730
	add	x0, x0, #72
	b	.L1728
.L1730:
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1722
.L1731:
	sub	x0, x0, #72
	b	.L1724
.L1732:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L1721
.L1733:
	add	x2, x2, #1
	str	x2, [x0]
	sub	x0, x1, #64
.L1734:
	ldr	x2, [x1]
	cbz	w2, .L1736
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	sub	x2, x2, #1
	str	x2, [x0]
	b	.L1734
.L1736:
	add	x2, x2, #1
	str	x2, [x1]
.L1737:
	ldr	x1, [x0]
	cbz	w1, .L1753
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #64]
	sub	x1, x1, #1
	str	x1, [x0, #64]
	add	x1, x0, #48
	sub	x0, x1, #48
.L1739:
	ldr	x2, [x1]
	cbnz	w2, .L1752
.L1740:
	ldr	x1, [x0]
	cbz	w1, .L1737
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #48]
	add	x1, x1, #1
	str	x1, [x0, #48]
	sub	x0, x0, #72
.L1742:
	ldr	x1, [x0]
	cbnz	w1, .L1751
.L1743:
	ldr	x1, [x0, #24]
	cbz	w1, .L1745
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L1743
.L1745:
	add	x1, x1, #1
	str	x1, [x0, #24]
	add	x0, x0, #72
.L1746:
	ldr	x1, [x0]
	cbnz	w1, .L1750
.L1747:
	ldr	x1, [x0, #8]
	cbz	w1, .L1749
	sub	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1747
.L1749:
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1740
.L1750:
	add	x0, x0, #72
	b	.L1746
.L1751:
	sub	x0, x0, #72
	b	.L1742
.L1752:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L1739
.L1753:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
.L1754:
	ldr	x1, [x0]
	cbz	w1, .L1759
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x0, x0, #8
.L1756:
	ldr	x1, [x0]
	cbz	w1, .L1758
	add	x0, x0, #72
	b	.L1756
.L1758:
	sub	x0, x0, #64
	b	.L1754
.L1759:
	add	x0, x0, #64
	b	.L1714
.L1760:
	sub	x0, x0, #72
.L1761:
	ldr	x1, [x0]
	cbnz	w1, .L1773
.L1762:
	ldr	x1, [x0, #32]
	cbz	w1, .L1764
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1762
.L1764:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x2, x1, #4
	str	x2, [x0]
	add	x1, x1, #5
	str	x1, [x0]
.L1765:
	ldr	x1, [x0]
	cbz	w1, .L1770
	sub	x1, x1, #1
	str	x1, [x0]
	add	x1, x0, #72
.L1767:
	ldr	x2, [x0]
	cbz	w2, .L1769
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x1]
	add	x2, x2, #1
	str	x2, [x1]
	b	.L1767
.L1769:
	mov	x0, x1
	b	.L1765
.L1770:
	ldr	x1, [x0, #40]
	sub	x1, x1, #1
	str	x1, [x0, #40]
	ldr	x1, [x0, #256]
	sub	x1, x1, #1
	str	x1, [x0, #256]
	add	x0, x0, #208
.L1771:
	ldr	x1, [x0]
	cbz	w1, .L1682
	sub	x0, x0, #72
	b	.L1771
.L1773:
	sub	x0, x0, #72
	b	.L1761
.L1774:
	add	x0, x0, #24
	b	.L33
.L1775:
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
.L1776:
	cbz	w1, .L1778
	sub	x1, x1, #1
	str	x1, [x2]
	b	.L1776
.L1778:
	add	x0, x0, #72
.L1779:
	ldr	x1, [x0]
	cbz	w1, .L1781
	add	x0, x0, #72
	b	.L1779
.L1781:
	sub	x0, x0, #72
.L1782:
	ldr	x1, [x0]
	cbz	w1, .L1636
	add	x1, x0, #64
	sub	x0, x1, #56
.L1784:
	ldr	x2, [x1]
	cbnz	w2, .L1793
.L1785:
	ldr	x1, [x0]
	cbz	w1, .L1792
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #56]
	add	x1, x1, #1
	str	x1, [x0, #56]
	sub	x0, x0, #8
.L1787:
	ldr	x1, [x0]
	cbnz	w1, .L1791
.L1788:
	ldr	x1, [x0, #64]
	cbz	w1, .L1790
	sub	x1, x1, #1
	str	x1, [x0, #64]
	b	.L1788
.L1790:
	add	x1, x1, #1
	str	x1, [x0, #64]
	add	x0, x0, #80
	b	.L1785
.L1791:
	sub	x0, x0, #72
	b	.L1787
.L1792:
	sub	x0, x0, #80
	b	.L1782
.L1793:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x0]
	add	x2, x2, #1
	str	x2, [x0]
	b	.L1784
.L1794:
	sub	x0, x0, #72
	b	.L40
.L1795:
	movz	w0, #0
	ldr	x19, [x29, 4120]
	ldr	x20, [x29, 4112]
	ldp	x29, x30, [sp], 16
	mov	x16, #4112
	add	sp, sp, x16
	ret
.L1796:
	sub	x0, x0, #72
	b	.L17
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
