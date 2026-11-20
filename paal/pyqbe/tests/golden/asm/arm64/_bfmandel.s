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
	add	x0, x29, #16
.L1:
	ldr	x1, [x0]
	cbz	w1, .L3
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #2
	str	x1, [x0, #8]
	ldr	x1, [x0, #32]
	add	x1, x1, #5
	str	x1, [x0, #32]
	ldr	x1, [x0, #40]
	add	x1, x1, #2
	str	x1, [x0, #40]
	ldr	x1, [x0, #48]
	add	x1, x1, #1
	str	x1, [x0, #48]
	b	.L1
.L3:
	ldr	x1, [x0, #40]
	add	x1, x1, #6
	str	x1, [x0, #40]
	ldr	x1, [x0, #48]
	sub	x1, x1, #3
	str	x1, [x0, #48]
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
	cbnz	w1, .L1866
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
.L23:
	ldr	x1, [x0]
	add	x2, x0, #72
	cbz	w1, .L25
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L23
.L25:
	mov	x0, x2
	b	.L21
.L26:
	ldr	x1, [x0, #56]
	add	x1, x1, #1
	str	x1, [x0, #56]
	ldr	x1, [x0, #272]
	add	x1, x1, #1
	str	x1, [x0, #272]
	add	x1, x0, #136
.L27:
	ldr	x0, [x1]
	cbz	w0, .L29
	sub	x1, x1, #72
	b	.L27
.L29:
	add	x0, x1, #24
.L30:
	ldr	x2, [x1, #24]
	cbz	w2, .L32
	sub	x2, x2, #1
	str	x2, [x1, #24]
	b	.L30
.L32:
	add	x2, x2, #1
	str	x2, [x1, #24]
.L33:
	ldr	x1, [x0]
	cbz	w1, .L1865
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
	cbnz	w1, .L1864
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
.L46:
	ldr	x1, [x0]
	add	x2, x0, #72
	cbz	w1, .L48
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L46
.L48:
	mov	x0, x2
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
.L52:
	ldr	x1, [x0]
	add	x2, x0, #72
	cbz	w1, .L54
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L52
.L54:
	mov	x0, x2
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
	cbz	w0, .L1677
.L60:
	cbnz	w0, .L1676
.L61:
	ldr	x0, [x19]
	cbz	w0, .L69
	add	x0, x19, #56
.L63:
	ldr	x1, [x0]
	sub	x2, x0, #48
	cbz	w1, .L65
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #48
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L63
.L65:
	mov	x0, x2
.L66:
	ldr	x1, [x0]
	cbz	w1, .L68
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
	b	.L66
.L68:
	add	x19, x0, #64
	b	.L61
.L69:
	sub	x0, x19, #72
.L70:
	ldr	x1, [x0]
	cbz	w1, .L72
	sub	x0, x0, #72
	b	.L70
.L72:
	add	x0, x0, #72
.L73:
	ldr	x1, [x0]
	cbz	w1, .L81
	add	x0, x0, #64
.L75:
	ldr	x1, [x0]
	sub	x2, x0, #56
	cbz	w1, .L77
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #56
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L75
.L77:
	mov	x0, x2
.L78:
	ldr	x1, [x0]
	cbz	w1, .L80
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
	b	.L78
.L80:
	add	x0, x0, #64
	b	.L73
.L81:
	sub	x0, x0, #72
.L82:
	ldr	x1, [x0]
	cbz	w1, .L84
	sub	x0, x0, #72
	b	.L82
.L84:
	add	x0, x0, #56
.L85:
	ldr	x1, [x0]
	sub	x2, x0, #56
	cbz	w1, .L87
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #56
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L85
.L87:
	mov	x0, x2
.L88:
	ldr	x1, [x0]
	cbz	w1, .L90
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #56]
	add	x1, x1, #1
	str	x1, [x0, #56]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	b	.L88
.L90:
	add	x0, x0, #72
	ldr	x1, [x0]
	add	x1, x1, #15
	str	x1, [x0]
.L91:
	ldr	x1, [x0]
	cbz	w1, .L115
.L92:
	ldr	x2, [x0]
	mov	x1, x0
	add	x0, x0, #72
	cbnz	w2, .L92
	mov	x0, x1
	add	x1, x2, #1
	str	x1, [x0]
.L94:
	ldr	x1, [x0, #8]
	cbnz	w1, .L114
.L95:
	ldr	x1, [x0, #16]
	cbnz	w1, .L113
.L96:
	ldr	x1, [x0, #24]
	cbnz	w1, .L112
.L97:
	ldr	x1, [x0, #32]
	cbnz	w1, .L111
.L98:
	ldr	x1, [x0, #40]
	cbnz	w1, .L110
.L99:
	ldr	x1, [x0, #48]
	cbnz	w1, .L109
.L100:
	ldr	x1, [x0, #56]
	cbnz	w1, .L108
.L101:
	ldr	x1, [x0, #64]
	cbnz	w1, .L107
.L102:
	ldr	x1, [x0, #72]
	cbnz	w1, .L106
.L103:
	ldr	x1, [x0]
	cbz	w1, .L105
	sub	x0, x0, #72
	b	.L103
.L105:
	add	x0, x0, #72
	ldr	x1, [x0]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L91
.L106:
	sub	x1, x1, #1
	str	x1, [x0, #72]
	b	.L102
.L107:
	sub	x1, x1, #1
	str	x1, [x0, #64]
	b	.L101
.L108:
	sub	x1, x1, #1
	str	x1, [x0, #56]
	b	.L100
.L109:
	sub	x1, x1, #1
	str	x1, [x0, #48]
	b	.L99
.L110:
	sub	x1, x1, #1
	str	x1, [x0, #40]
	b	.L98
.L111:
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L97
.L112:
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L96
.L113:
	sub	x1, x1, #1
	str	x1, [x0, #16]
	b	.L95
.L114:
	sub	x1, x1, #1
	str	x1, [x0, #8]
	b	.L94
.L115:
	add	x1, x1, #1
	str	x1, [x0]
.L116:
	ldr	x1, [x0]
	cbz	w1, .L118
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #72
	b	.L116
.L118:
	sub	x0, x0, #72
.L119:
	ldr	x1, [x0]
	cbz	w1, .L121
	sub	x0, x0, #72
	b	.L119
.L121:
	add	x0, x0, #72
.L122:
	ldr	x1, [x0]
	cbz	w1, .L151
	ldr	x1, [x0, #8]
	sub	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #40
.L124:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L126
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L124
.L126:
	mov	x0, x2
.L127:
	ldr	x1, [x0]
	cbz	w1, .L140
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	sub	x0, x0, #8
.L129:
	ldr	x1, [x0]
	cbz	w1, .L137
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #16
.L131:
	ldr	x1, [x0]
	sub	x2, x0, #16
	cbz	w1, .L133
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #16
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L131
.L133:
	mov	x0, x2
.L134:
	ldr	x1, [x0]
	cbz	w1, .L136
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	b	.L134
.L136:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #72
	b	.L129
.L137:
	sub	x0, x0, #64
.L138:
	ldr	x1, [x0]
	cbz	w1, .L127
	sub	x0, x0, #72
	b	.L138
.L140:
	add	x0, x0, #72
.L141:
	ldr	x1, [x0]
	cbz	w1, .L143
	add	x0, x0, #72
	b	.L141
.L143:
	sub	x0, x0, #72
.L144:
	ldr	x1, [x0]
	add	x0, x0, #8
	cbz	w1, .L148
.L145:
	ldr	x1, [x0]
	cbz	w1, .L147
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L145
.L147:
	sub	x0, x0, #80
	b	.L144
.L148:
	ldr	x1, [x0]
	cbz	w1, .L150
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L148
.L150:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	add	x0, x0, #56
	b	.L122
.L151:
	sub	x0, x0, #72
.L152:
	ldr	x1, [x0]
	cbz	w1, .L168
.L153:
	ldr	x2, [x0, #8]
	cbz	w2, .L155
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L153
.L155:
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #32
.L156:
	ldr	x1, [x0]
	cbz	w1, .L164
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #24
.L158:
	ldr	x1, [x0]
	sub	x2, x0, #8
	cbz	w1, .L160
	sub	x3, x0, #8
	ldr	x2, [x3]
	sub	x2, x2, #1
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #48
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L158
.L160:
	mov	x0, x2
.L161:
	ldr	x1, [x0]
	cbz	w1, .L163
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L161
.L163:
	add	x0, x0, #32
	b	.L156
.L164:
	sub	x0, x0, #24
.L165:
	ldr	x1, [x0]
	cbz	w1, .L167
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L165
.L167:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #80
	b	.L152
.L168:
	add	x0, x0, #72
.L169:
	ldr	x1, [x0]
	cbz	w1, .L171
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #72
	b	.L169
.L171:
	sub	x0, x0, #72
.L172:
	ldr	x1, [x0]
	cbz	w1, .L174
	sub	x0, x0, #72
	b	.L172
.L174:
	add	x0, x0, #72
.L175:
	ldr	x1, [x0]
	cbz	w1, .L204
	ldr	x1, [x0, #8]
	sub	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #48
.L177:
	ldr	x1, [x0]
	sub	x2, x0, #40
	cbz	w1, .L179
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #40
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L177
.L179:
	mov	x0, x2
.L180:
	ldr	x1, [x0]
	cbz	w1, .L193
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	sub	x0, x0, #8
.L182:
	ldr	x1, [x0]
	cbz	w1, .L190
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #24
.L184:
	ldr	x1, [x0]
	sub	x2, x0, #24
	cbz	w1, .L186
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #24
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L184
.L186:
	mov	x0, x2
.L187:
	ldr	x1, [x0]
	cbz	w1, .L189
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	b	.L187
.L189:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #72
	b	.L182
.L190:
	sub	x0, x0, #64
.L191:
	ldr	x1, [x0]
	cbz	w1, .L180
	sub	x0, x0, #72
	b	.L191
.L193:
	add	x0, x0, #72
.L194:
	ldr	x1, [x0]
	cbz	w1, .L196
	add	x0, x0, #72
	b	.L194
.L196:
	sub	x0, x0, #72
.L197:
	ldr	x1, [x0]
	add	x0, x0, #16
	cbz	w1, .L201
.L198:
	ldr	x1, [x0]
	cbz	w1, .L200
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L198
.L200:
	sub	x0, x0, #88
	b	.L197
.L201:
	ldr	x1, [x0]
	cbz	w1, .L203
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L201
.L203:
	sub	x2, x0, #16
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	add	x0, x0, #48
	b	.L175
.L204:
	sub	x0, x0, #72
.L205:
	ldr	x1, [x0]
	cbz	w1, .L221
.L206:
	ldr	x2, [x0, #8]
	cbz	w2, .L208
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L206
.L208:
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #32
.L209:
	ldr	x1, [x0]
	cbz	w1, .L217
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #24
.L211:
	ldr	x1, [x0]
	sub	x2, x0, #8
	cbz	w1, .L213
	sub	x3, x0, #8
	ldr	x2, [x3]
	sub	x2, x2, #1
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #48
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L211
.L213:
	mov	x0, x2
.L214:
	ldr	x1, [x0]
	cbz	w1, .L216
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L214
.L216:
	add	x0, x0, #32
	b	.L209
.L217:
	sub	x0, x0, #24
.L218:
	ldr	x1, [x0]
	cbz	w1, .L220
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L218
.L220:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #80
	b	.L205
.L221:
	add	x0, x0, #72
.L222:
	ldr	x1, [x0]
	cbz	w1, .L227
	add	x0, x0, #32
.L224:
	ldr	x1, [x0]
	cbz	w1, .L226
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #288
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L224
.L226:
	add	x0, x0, #40
	b	.L222
.L227:
	sub	x0, x0, #72
.L228:
	ldr	x1, [x0]
	cbz	w1, .L230
	sub	x0, x0, #72
	b	.L228
.L230:
	add	x0, x0, #72
	ldr	x1, [x0]
	add	x1, x1, #15
	str	x1, [x0]
.L231:
	ldr	x1, [x0]
	cbz	w1, .L238
.L232:
	ldr	x1, [x0]
	cbz	w1, .L234
	add	x0, x0, #72
	b	.L232
.L234:
	sub	x2, x0, #72
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #144
.L235:
	ldr	x1, [x0]
	cbz	w1, .L237
	sub	x0, x0, #72
	b	.L235
.L237:
	add	x0, x0, #72
	ldr	x1, [x0]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L231
.L238:
	add	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #168]
	add	x1, x1, #1
	str	x1, [x0, #168]
	add	x0, x0, #144
.L239:
	ldr	x1, [x0]
	cbz	w1, .L241
	sub	x0, x0, #72
	b	.L239
.L241:
	add	x0, x0, #72
.L242:
	ldr	x1, [x0]
	cbz	w1, .L291
	add	x0, x0, #24
.L244:
	ldr	x1, [x0]
	sub	x2, x0, #24
	cbz	w1, .L246
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #24
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	b	.L244
.L246:
	mov	x17, x2
	mov	x2, x1
	mov	x1, x17
	add	x2, x2, #1
	str	x2, [x0]
.L247:
	ldr	x2, [x1]
	add	x0, x1, #32
	cbz	w2, .L263
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #24]
	sub	x2, x2, #1
	str	x2, [x1, #24]
.L249:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L251
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L249
.L251:
	mov	x0, x2
.L252:
	ldr	x1, [x0]
	cbz	w1, .L262
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	sub	x0, x0, #72
.L254:
	ldr	x1, [x0]
	cbnz	w1, .L261
.L255:
	ldr	x1, [x0, #32]
	cbz	w1, .L257
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L255
.L257:
	add	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #72
.L258:
	ldr	x1, [x0]
	cbz	w1, .L260
	add	x0, x0, #72
	b	.L258
.L260:
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L252
.L261:
	sub	x0, x0, #72
	b	.L254
.L262:
	mov	x1, x0
	b	.L247
.L263:
	add	x2, x2, #1
	str	x2, [x1]
.L264:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L266
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	b	.L264
.L266:
	mov	x3, x2
	mov	x2, x1
	mov	x1, x0
	mov	x0, x3
	add	x2, x2, #1
	str	x2, [x1]
.L267:
	ldr	x1, [x0]
	cbz	w1, .L284
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	sub	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #24
.L269:
	ldr	x1, [x0]
	sub	x2, x0, #24
	cbz	w1, .L271
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #24
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L269
.L271:
	mov	x0, x2
.L272:
	ldr	x1, [x0]
	cbz	w1, .L267
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	sub	x0, x0, #72
.L274:
	ldr	x1, [x0]
	cbnz	w1, .L283
.L275:
	ldr	x1, [x0, #24]
	cbz	w1, .L277
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L275
.L277:
	add	x1, x1, #1
	str	x1, [x0, #24]
	add	x0, x0, #72
.L278:
	ldr	x1, [x0]
	cbnz	w1, .L282
.L279:
	ldr	x1, [x0, #8]
	cbz	w1, .L281
	sub	x1, x1, #1
	str	x1, [x0, #8]
	b	.L279
.L281:
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L272
.L282:
	add	x0, x0, #72
	b	.L278
.L283:
	sub	x0, x0, #72
	b	.L274
.L284:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
.L285:
	ldr	x1, [x0]
	cbz	w1, .L290
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x0, x0, #8
.L287:
	ldr	x1, [x0]
	cbz	w1, .L289
	add	x0, x0, #72
	b	.L287
.L289:
	sub	x0, x0, #64
	b	.L285
.L290:
	add	x0, x0, #64
	b	.L242
.L291:
	sub	x0, x0, #72
.L292:
	ldr	x1, [x0]
	cbz	w1, .L294
	sub	x0, x0, #72
	b	.L292
.L294:
	sub	x0, x0, #56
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
	ldr	x1, [x0, #72]
	add	x2, x1, #19
	str	x2, [x0, #72]
	add	x1, x1, #26
	str	x1, [x0, #72]
	add	x0, x0, #88
.L298:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L300
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L298
.L300:
	mov	x0, x2
.L301:
	ldr	x1, [x0]
	add	x2, x0, #16
	cbnz	w1, .L1673
.L302:
	ldr	x0, [x2]
	cbz	w0, .L1447
	sub	x1, x2, #56
	ldr	x0, [x1]
	add	x0, x0, #1
	str	x0, [x1]
	sub	x0, x2, #64
.L304:
	ldr	x2, [x0]
	add	x1, x0, #8
	cbz	w2, .L309
	sub	x2, x2, #1
	str	x2, [x0]
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #1
	str	x2, [x3]
	ldr	x2, [x0, #24]
	add	x2, x2, #1
	str	x2, [x0, #24]
.L306:
	ldr	x2, [x0, #8]
	cbz	w2, .L308
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L306
.L308:
	mov	x0, x1
	b	.L304
.L309:
	mov	x0, x1
.L310:
	ldr	x1, [x0]
	cbz	w1, .L315
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x0, x0, #16
.L312:
	ldr	x1, [x0]
	cbz	w1, .L314
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	ldr	x1, [x0, #32]
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L312
.L314:
	add	x0, x0, #24
	b	.L310
.L315:
	add	x0, x0, #104
.L316:
	ldr	x1, [x0]
	cbz	w1, .L324
.L317:
	ldr	x1, [x0, #16]
	cbnz	w1, .L323
.L318:
	ldr	x1, [x0, #24]
	cbnz	w1, .L322
.L319:
	ldr	x1, [x0, #32]
	cbz	w1, .L321
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L319
.L321:
	add	x0, x0, #72
	b	.L316
.L322:
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L318
.L323:
	sub	x1, x1, #1
	str	x1, [x0, #16]
	b	.L317
.L324:
	sub	x0, x0, #72
.L325:
	ldr	x1, [x0]
	cbnz	w1, .L1446
.L326:
	ldr	x1, [x0, #24]
	cbz	w1, .L328
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L326
.L328:
	add	x0, x0, #72
.L329:
	ldr	x1, [x0]
	cbz	w1, .L337
	add	x0, x0, #40
.L331:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L333
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L331
.L333:
	mov	x0, x2
.L334:
	ldr	x1, [x0]
	cbz	w1, .L336
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L334
.L336:
	add	x0, x0, #64
	b	.L329
.L337:
	sub	x0, x0, #72
.L338:
	ldr	x1, [x0]
	cbz	w1, .L340
	sub	x0, x0, #72
	b	.L338
.L340:
	add	x0, x0, #72
.L341:
	ldr	x1, [x0]
	cbz	w1, .L346
	add	x0, x0, #16
.L343:
	ldr	x1, [x0]
	cbz	w1, .L345
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #72
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L343
.L345:
	add	x0, x0, #56
	b	.L341
.L346:
	sub	x0, x0, #72
.L347:
	ldr	x1, [x0]
	cbz	w1, .L349
	sub	x0, x0, #72
	b	.L347
.L349:
	add	x0, x0, #72
	ldr	x1, [x0]
	add	x1, x1, #15
	str	x1, [x0]
.L350:
	ldr	x1, [x0]
	cbz	w1, .L374
.L351:
	ldr	x2, [x0]
	mov	x1, x0
	add	x0, x0, #72
	cbnz	w2, .L351
	mov	x0, x1
	add	x1, x2, #1
	str	x1, [x0]
.L353:
	ldr	x1, [x0, #8]
	cbnz	w1, .L373
.L354:
	ldr	x1, [x0, #16]
	cbnz	w1, .L372
.L355:
	ldr	x1, [x0, #24]
	cbnz	w1, .L371
.L356:
	ldr	x1, [x0, #32]
	cbnz	w1, .L370
.L357:
	ldr	x1, [x0, #40]
	cbnz	w1, .L369
.L358:
	ldr	x1, [x0, #48]
	cbnz	w1, .L368
.L359:
	ldr	x1, [x0, #56]
	cbnz	w1, .L367
.L360:
	ldr	x1, [x0, #64]
	cbnz	w1, .L366
.L361:
	ldr	x1, [x0, #72]
	cbnz	w1, .L365
.L362:
	ldr	x1, [x0]
	cbz	w1, .L364
	sub	x0, x0, #72
	b	.L362
.L364:
	add	x0, x0, #72
	ldr	x1, [x0]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L350
.L365:
	sub	x1, x1, #1
	str	x1, [x0, #72]
	b	.L361
.L366:
	sub	x1, x1, #1
	str	x1, [x0, #64]
	b	.L360
.L367:
	sub	x1, x1, #1
	str	x1, [x0, #56]
	b	.L359
.L368:
	sub	x1, x1, #1
	str	x1, [x0, #48]
	b	.L358
.L369:
	sub	x1, x1, #1
	str	x1, [x0, #40]
	b	.L357
.L370:
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L356
.L371:
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L355
.L372:
	sub	x1, x1, #1
	str	x1, [x0, #16]
	b	.L354
.L373:
	sub	x1, x1, #1
	str	x1, [x0, #8]
	b	.L353
.L374:
	add	x1, x1, #1
	str	x1, [x0]
.L375:
	ldr	x1, [x0]
	cbz	w1, .L377
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #72
	b	.L375
.L377:
	sub	x0, x0, #72
.L378:
	ldr	x1, [x0]
	cbz	w1, .L380
	sub	x0, x0, #72
	b	.L378
.L380:
	add	x0, x0, #72
.L381:
	ldr	x1, [x0]
	cbz	w1, .L410
	ldr	x1, [x0, #8]
	sub	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #48
.L383:
	ldr	x1, [x0]
	sub	x2, x0, #40
	cbz	w1, .L385
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #40
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L383
.L385:
	mov	x0, x2
.L386:
	ldr	x1, [x0]
	cbz	w1, .L399
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	sub	x0, x0, #8
.L388:
	ldr	x1, [x0]
	cbz	w1, .L396
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #16
.L390:
	ldr	x1, [x0]
	cbz	w1, .L392
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #16
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L390
.L392:
	sub	x0, x0, #16
.L393:
	ldr	x1, [x0]
	cbz	w1, .L395
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L393
.L395:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #72
	b	.L388
.L396:
	sub	x0, x0, #64
.L397:
	ldr	x1, [x0]
	cbz	w1, .L386
	sub	x0, x0, #72
	b	.L397
.L399:
	add	x0, x0, #72
.L400:
	ldr	x1, [x0]
	cbz	w1, .L402
	add	x0, x0, #72
	b	.L400
.L402:
	sub	x0, x0, #72
.L403:
	ldr	x1, [x0]
	add	x0, x0, #8
	cbz	w1, .L407
.L404:
	ldr	x1, [x0]
	cbz	w1, .L406
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L404
.L406:
	sub	x0, x0, #80
	b	.L403
.L407:
	ldr	x1, [x0]
	cbz	w1, .L409
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L407
.L409:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	add	x0, x0, #56
	b	.L381
.L410:
	sub	x0, x0, #72
.L411:
	ldr	x1, [x0]
	cbz	w1, .L427
.L412:
	ldr	x2, [x0, #8]
	cbz	w2, .L414
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L412
.L414:
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #24
.L415:
	ldr	x1, [x0]
	cbz	w1, .L423
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #24
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #16
.L417:
	ldr	x1, [x0]
	sub	x2, x0, #8
	cbz	w1, .L419
	sub	x3, x0, #8
	ldr	x2, [x3]
	sub	x2, x2, #1
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #56
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L417
.L419:
	mov	x0, x2
.L420:
	ldr	x1, [x0]
	cbz	w1, .L422
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L420
.L422:
	add	x0, x0, #24
	b	.L415
.L423:
	sub	x0, x0, #16
.L424:
	ldr	x1, [x0]
	cbz	w1, .L426
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L424
.L426:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #80
	b	.L411
.L427:
	add	x0, x0, #72
.L428:
	ldr	x1, [x0]
	cbz	w1, .L436
	add	x0, x0, #48
.L430:
	ldr	x1, [x0]
	cbz	w1, .L432
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #40
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L430
.L432:
	sub	x0, x0, #40
.L433:
	ldr	x1, [x0]
	cbz	w1, .L435
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L433
.L435:
	add	x0, x0, #64
	b	.L428
.L436:
	sub	x0, x0, #72
.L437:
	ldr	x1, [x0]
	cbz	w1, .L439
	sub	x0, x0, #72
	b	.L437
.L439:
	add	x0, x0, #72
.L440:
	ldr	x1, [x0]
	cbz	w1, .L442
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #72
	b	.L440
.L442:
	sub	x0, x0, #72
.L443:
	ldr	x1, [x0]
	cbz	w1, .L445
	sub	x0, x0, #72
	b	.L443
.L445:
	add	x0, x0, #72
.L446:
	ldr	x1, [x0]
	cbz	w1, .L475
	ldr	x1, [x0, #8]
	sub	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #48
.L448:
	ldr	x1, [x0]
	sub	x2, x0, #40
	cbz	w1, .L450
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #40
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L448
.L450:
	mov	x0, x2
.L451:
	ldr	x1, [x0]
	cbz	w1, .L464
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	sub	x0, x0, #8
.L453:
	ldr	x1, [x0]
	cbz	w1, .L461
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #16
.L455:
	ldr	x1, [x0]
	sub	x2, x0, #16
	cbz	w1, .L457
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #16
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L455
.L457:
	mov	x0, x2
.L458:
	ldr	x1, [x0]
	cbz	w1, .L460
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	b	.L458
.L460:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #72
	b	.L453
.L461:
	sub	x0, x0, #64
.L462:
	ldr	x1, [x0]
	cbz	w1, .L451
	sub	x0, x0, #72
	b	.L462
.L464:
	add	x0, x0, #72
.L465:
	ldr	x1, [x0]
	cbz	w1, .L467
	add	x0, x0, #72
	b	.L465
.L467:
	sub	x0, x0, #72
.L468:
	ldr	x1, [x0]
	add	x0, x0, #8
	cbz	w1, .L472
.L469:
	ldr	x1, [x0]
	cbz	w1, .L471
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L469
.L471:
	sub	x0, x0, #80
	b	.L468
.L472:
	ldr	x1, [x0]
	cbz	w1, .L474
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L472
.L474:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	add	x0, x0, #56
	b	.L446
.L475:
	sub	x0, x0, #72
.L476:
	ldr	x1, [x0]
	cbz	w1, .L492
.L477:
	ldr	x2, [x0, #8]
	cbz	w2, .L479
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L477
.L479:
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #32
.L480:
	ldr	x1, [x0]
	cbz	w1, .L488
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #24
.L482:
	ldr	x1, [x0]
	sub	x2, x0, #8
	cbz	w1, .L484
	sub	x3, x0, #8
	ldr	x2, [x3]
	sub	x2, x2, #1
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #48
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L482
.L484:
	mov	x0, x2
.L485:
	ldr	x1, [x0]
	cbz	w1, .L487
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L485
.L487:
	add	x0, x0, #32
	b	.L480
.L488:
	sub	x0, x0, #24
.L489:
	ldr	x1, [x0]
	cbz	w1, .L491
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L489
.L491:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #80
	b	.L476
.L492:
	add	x0, x0, #72
.L493:
	ldr	x1, [x0]
	cbz	w1, .L498
	add	x0, x0, #32
.L495:
	ldr	x1, [x0]
	cbz	w1, .L497
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #288
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L495
.L497:
	add	x0, x0, #40
	b	.L493
.L498:
	sub	x0, x0, #72
.L499:
	ldr	x1, [x0]
	cbz	w1, .L501
	sub	x0, x0, #72
	b	.L499
.L501:
	add	x0, x0, #72
.L502:
	ldr	x1, [x0]
	cbz	w1, .L507
	add	x0, x0, #24
.L504:
	ldr	x1, [x0]
	cbz	w1, .L506
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #288
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L504
.L506:
	add	x0, x0, #48
	b	.L502
.L507:
	sub	x0, x0, #72
.L508:
	ldr	x1, [x0]
	cbz	w1, .L510
	sub	x0, x0, #72
	b	.L508
.L510:
	add	x0, x0, #72
	ldr	x1, [x0]
	add	x2, x1, #8
	str	x2, [x0]
	add	x1, x1, #15
	str	x1, [x0]
.L511:
	ldr	x1, [x0]
	cbz	w1, .L518
.L512:
	ldr	x1, [x0]
	cbz	w1, .L514
	add	x0, x0, #72
	b	.L512
.L514:
	sub	x2, x0, #72
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #144
.L515:
	ldr	x1, [x0]
	cbz	w1, .L517
	sub	x0, x0, #72
	b	.L515
.L517:
	add	x0, x0, #72
	ldr	x1, [x0]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L511
.L518:
	add	x1, x1, #1
	str	x1, [x0]
.L519:
	ldr	x1, [x0]
	cbz	w1, .L527
	add	x0, x0, #64
.L521:
	ldr	x1, [x0]
	sub	x2, x0, #56
	cbz	w1, .L523
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #56
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L521
.L523:
	mov	x0, x2
.L524:
	ldr	x1, [x0]
	cbz	w1, .L526
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #56]
	add	x1, x1, #1
	str	x1, [x0, #56]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L524
.L526:
	add	x0, x0, #64
	b	.L519
.L527:
	sub	x0, x0, #72
.L528:
	ldr	x1, [x0]
	cbz	w1, .L530
	sub	x0, x0, #72
	b	.L528
.L530:
	add	x0, x0, #72
.L531:
	ldr	x1, [x0]
	cbz	w1, .L535
.L532:
	ldr	x1, [x0, #48]
	cbz	w1, .L534
	sub	x1, x1, #1
	str	x1, [x0, #48]
	b	.L532
.L534:
	add	x0, x0, #72
	b	.L531
.L535:
	sub	x0, x0, #72
.L536:
	ldr	x1, [x0]
	cbz	w1, .L538
	sub	x0, x0, #72
	b	.L536
.L538:
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #40
.L539:
	ldr	x1, [x0]
	cbz	w1, .L541
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #8
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	sub	x2, x0, #40
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L539
.L541:
	add	x0, x0, #8
.L542:
	ldr	x1, [x0]
	cbz	w1, .L550
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x0, x0, #48
.L544:
	ldr	x1, [x0]
	add	x2, x0, #40
	cbz	w1, .L546
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	ldr	x1, [x0, #32]
	add	x1, x1, #2
	str	x1, [x0, #32]
	b	.L544
.L546:
	mov	x0, x2
.L547:
	ldr	x1, [x0]
	cbz	w1, .L549
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #40
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L547
.L549:
	sub	x3, x0, #8
	ldr	x2, [x3]
	sub	x2, x2, #1
	str	x2, [x3]
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
	b	.L542
.L550:
	sub	x0, x0, #8
.L551:
	ldr	x1, [x0]
	cbz	w1, .L553
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L551
.L553:
	sub	x0, x0, #40
.L554:
	ldr	x1, [x0]
	cbnz	w1, .L1445
.L555:
	ldr	x2, [x0, #48]
	cbz	w2, .L557
	sub	x2, x2, #1
	str	x2, [x0, #48]
	b	.L555
.L557:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #32
.L558:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L560
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	b	.L558
.L560:
	mov	x3, x2
	mov	x2, x1
	mov	x1, x0
	mov	x0, x3
	add	x2, x2, #1
	str	x2, [x1]
.L561:
	ldr	x1, [x0]
	add	x2, x0, #32
	cbz	w1, .L690
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	sub	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #72
.L563:
	ldr	x1, [x0]
	cbz	w1, .L612
	add	x0, x0, #16
.L565:
	ldr	x1, [x0]
	sub	x2, x0, #16
	cbz	w1, .L567
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #16
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	b	.L565
.L567:
	mov	x17, x2
	mov	x2, x1
	mov	x1, x17
	add	x2, x2, #1
	str	x2, [x0]
.L568:
	ldr	x2, [x1]
	add	x0, x1, #24
	cbz	w2, .L584
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #16]
	sub	x2, x2, #1
	str	x2, [x1, #16]
.L570:
	ldr	x1, [x0]
	sub	x2, x0, #24
	cbz	w1, .L572
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #24
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L570
.L572:
	mov	x0, x2
.L573:
	ldr	x1, [x0]
	cbz	w1, .L583
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	sub	x0, x0, #72
.L575:
	ldr	x1, [x0]
	cbnz	w1, .L582
.L576:
	ldr	x1, [x0, #24]
	cbz	w1, .L578
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L576
.L578:
	add	x1, x1, #1
	str	x1, [x0, #24]
	add	x0, x0, #72
.L579:
	ldr	x1, [x0]
	cbz	w1, .L581
	add	x0, x0, #72
	b	.L579
.L581:
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L573
.L582:
	sub	x0, x0, #72
	b	.L575
.L583:
	mov	x1, x0
	b	.L568
.L584:
	add	x2, x2, #1
	str	x2, [x1]
.L585:
	ldr	x1, [x0]
	sub	x2, x0, #24
	cbz	w1, .L587
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #24
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	b	.L585
.L587:
	mov	x3, x2
	mov	x2, x1
	mov	x1, x0
	mov	x0, x3
	add	x2, x2, #1
	str	x2, [x1]
.L588:
	ldr	x1, [x0]
	cbz	w1, .L605
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	sub	x1, x1, #1
	str	x1, [x0, #24]
	add	x0, x0, #16
.L590:
	ldr	x1, [x0]
	sub	x2, x0, #16
	cbz	w1, .L592
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #16
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L590
.L592:
	mov	x0, x2
.L593:
	ldr	x1, [x0]
	cbz	w1, .L588
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	sub	x0, x0, #72
.L595:
	ldr	x1, [x0]
	cbnz	w1, .L604
.L596:
	ldr	x1, [x0, #32]
	cbz	w1, .L598
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L596
.L598:
	add	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #72
.L599:
	ldr	x1, [x0]
	cbnz	w1, .L603
.L600:
	ldr	x1, [x0, #8]
	cbz	w1, .L602
	sub	x1, x1, #1
	str	x1, [x0, #8]
	b	.L600
.L602:
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L593
.L603:
	add	x0, x0, #72
	b	.L599
.L604:
	sub	x0, x0, #72
	b	.L595
.L605:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
.L606:
	ldr	x1, [x0]
	cbz	w1, .L611
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x0, x0, #8
.L608:
	ldr	x1, [x0]
	cbz	w1, .L610
	add	x0, x0, #72
	b	.L608
.L610:
	sub	x0, x0, #64
	b	.L606
.L611:
	add	x0, x0, #64
	b	.L563
.L612:
	sub	x0, x0, #72
.L613:
	ldr	x1, [x0]
	cbz	w1, .L615
	sub	x0, x0, #72
	b	.L613
.L615:
	add	x0, x0, #32
.L616:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L618
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L616
.L618:
	mov	x0, x2
.L619:
	ldr	x1, [x0]
	cbz	w1, .L652
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #72
.L621:
	ldr	x1, [x0]
	cbz	w1, .L629
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #24
.L623:
	ldr	x1, [x0]
	sub	x2, x0, #16
	cbz	w1, .L625
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #16
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	b	.L623
.L625:
	mov	x0, x2
.L626:
	ldr	x1, [x0]
	cbz	w1, .L628
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L626
.L628:
	add	x0, x0, #64
	b	.L621
.L629:
	sub	x2, x0, #64
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #72
.L630:
	ldr	x1, [x0]
	cbnz	w1, .L633
.L631:
	ldr	x1, [x0, #32]
	cbz	w1, .L619
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L631
.L633:
	add	x0, x0, #8
.L634:
	ldr	x2, [x0]
	add	x1, x0, #8
	cbnz	w2, .L643
.L635:
	ldr	x2, [x1]
	add	x0, x1, #8
	cbnz	w2, .L639
.L636:
	ldr	x1, [x0]
	cbz	w1, .L638
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L636
.L638:
	sub	x0, x0, #96
	b	.L630
.L639:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #32]
	add	x2, x2, #1
	str	x2, [x1, #32]
.L640:
	ldr	x1, [x0]
	cbz	w1, .L642
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	sub	x1, x1, #1
	str	x1, [x0, #24]
	sub	x2, x0, #88
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L640
.L642:
	sub	x0, x0, #8
	mov	x1, x0
	b	.L635
.L643:
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x0, #40]
	add	x2, x2, #1
	str	x2, [x0, #40]
.L644:
	ldr	x2, [x1]
	add	x0, x1, #8
	cbnz	w2, .L648
.L645:
	ldr	x1, [x0]
	cbz	w1, .L647
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	sub	x1, x1, #1
	str	x1, [x0, #24]
	sub	x2, x0, #88
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L645
.L647:
	sub	x0, x0, #16
	b	.L634
.L648:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #32]
	sub	x2, x2, #1
	str	x2, [x1, #32]
	sub	x2, x1, #80
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
.L649:
	ldr	x1, [x0]
	cbnz	w1, .L651
	sub	x0, x0, #8
	mov	x1, x0
	b	.L644
.L651:
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L649
.L652:
	add	x0, x0, #24
.L653:
	ldr	x1, [x0]
	sub	x2, x0, #24
	cbz	w1, .L655
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #24
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L653
.L655:
	mov	x0, x2
.L656:
	ldr	x1, [x0]
	cbz	w1, .L561
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	add	x0, x0, #72
.L658:
	ldr	x1, [x0]
	cbz	w1, .L666
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #16
.L660:
	ldr	x1, [x0]
	sub	x2, x0, #8
	cbz	w1, .L662
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #8
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	b	.L660
.L662:
	mov	x0, x2
.L663:
	ldr	x1, [x0]
	cbz	w1, .L665
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L663
.L665:
	add	x0, x0, #64
	b	.L658
.L666:
	sub	x2, x0, #64
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #72
.L667:
	ldr	x1, [x0]
	cbz	w1, .L689
	add	x1, x0, #8
.L669:
	ldr	x2, [x1]
	add	x0, x1, #16
	cbnz	w2, .L679
.L670:
	ldr	x1, [x0]
	cbz	w1, .L675
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	sub	x0, x0, #8
.L672:
	ldr	x1, [x0]
	cbz	w1, .L674
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	sub	x1, x1, #1
	str	x1, [x0, #32]
	sub	x2, x0, #80
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L672
.L674:
	add	x0, x0, #8
	b	.L670
.L675:
	sub	x0, x0, #8
.L676:
	ldr	x1, [x0]
	cbz	w1, .L678
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	b	.L676
.L678:
	sub	x0, x0, #88
	b	.L667
.L679:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #40]
	add	x2, x2, #1
	str	x2, [x1, #40]
.L680:
	ldr	x1, [x0]
	cbz	w1, .L685
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	sub	x1, x1, #1
	str	x1, [x0, #24]
	sub	x2, x0, #88
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #8
.L682:
	ldr	x1, [x0]
	cbnz	w1, .L684
	add	x0, x0, #8
	b	.L680
.L684:
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	b	.L682
.L685:
	sub	x0, x0, #8
.L686:
	ldr	x1, [x0]
	cbz	w1, .L688
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	sub	x1, x1, #1
	str	x1, [x0, #32]
	sub	x2, x0, #80
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L686
.L688:
	sub	x0, x0, #8
	mov	x1, x0
	b	.L669
.L689:
	ldr	x1, [x0, #48]
	add	x1, x1, #1
	str	x1, [x0, #48]
	b	.L656
.L690:
	mov	x0, x2
.L691:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L693
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L691
.L693:
	mov	x1, x2
.L694:
	ldr	x2, [x1]
	add	x0, x1, #72
	cbz	w2, .L720
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #32]
	add	x2, x2, #1
	str	x2, [x1, #32]
.L696:
	ldr	x1, [x0]
	cbz	w1, .L698
	add	x0, x0, #72
	b	.L696
.L698:
	sub	x0, x0, #72
.L699:
	ldr	x1, [x0]
	cbz	w1, .L719
	add	x0, x0, #8
.L701:
	ldr	x2, [x0]
	add	x1, x0, #8
	cbnz	w2, .L710
.L702:
	ldr	x2, [x1]
	add	x0, x1, #8
	cbnz	w2, .L706
.L703:
	ldr	x1, [x0]
	cbz	w1, .L705
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L703
.L705:
	sub	x0, x0, #96
	b	.L699
.L706:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #32]
	add	x2, x2, #1
	str	x2, [x1, #32]
.L707:
	ldr	x1, [x0]
	cbz	w1, .L709
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	sub	x1, x1, #1
	str	x1, [x0, #24]
	sub	x2, x0, #88
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L707
.L709:
	sub	x0, x0, #8
	mov	x1, x0
	b	.L702
.L710:
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x0, #40]
	add	x2, x2, #1
	str	x2, [x0, #40]
.L711:
	ldr	x2, [x1]
	add	x0, x1, #8
	cbnz	w2, .L715
.L712:
	ldr	x1, [x0]
	cbz	w1, .L714
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	sub	x1, x1, #1
	str	x1, [x0, #24]
	sub	x2, x0, #88
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L712
.L714:
	sub	x0, x0, #16
	b	.L701
.L715:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #32]
	sub	x2, x2, #1
	str	x2, [x1, #32]
	sub	x2, x1, #80
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
.L716:
	ldr	x1, [x0]
	cbz	w1, .L718
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L716
.L718:
	sub	x0, x0, #8
	mov	x1, x0
	b	.L711
.L719:
	mov	x1, x0
	b	.L694
.L720:
	mov	x17, x0
	mov	x0, x1
	mov	x1, x17
.L721:
	ldr	x2, [x0, #8]
	cbnz	w2, .L1444
.L722:
	ldr	x2, [x0, #24]
	cbnz	w2, .L1443
.L723:
	ldr	x2, [x0, #32]
	cbz	w2, .L725
	sub	x2, x2, #1
	str	x2, [x0, #32]
	b	.L723
.L725:
	mov	x0, x1
.L726:
	ldr	x1, [x0]
	cbz	w1, .L732
.L727:
	ldr	x1, [x0, #16]
	cbnz	w1, .L731
.L728:
	ldr	x1, [x0, #24]
	cbz	w1, .L730
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L728
.L730:
	add	x0, x0, #72
	b	.L726
.L731:
	sub	x1, x1, #1
	str	x1, [x0, #16]
	b	.L727
.L732:
	sub	x0, x0, #72
.L733:
	ldr	x1, [x0]
	cbz	w1, .L735
	sub	x0, x0, #72
	b	.L733
.L735:
	add	x0, x0, #72
.L736:
	ldr	x1, [x0]
	cbz	w1, .L744
	add	x0, x0, #40
.L738:
	ldr	x1, [x0]
	cbz	w1, .L740
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L738
.L740:
	sub	x0, x0, #32
.L741:
	ldr	x1, [x0]
	cbz	w1, .L743
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L741
.L743:
	add	x0, x0, #64
	b	.L736
.L744:
	sub	x0, x0, #72
.L745:
	ldr	x1, [x0]
	cbz	w1, .L747
	sub	x0, x0, #72
	b	.L745
.L747:
	add	x0, x0, #72
	ldr	x1, [x0]
	add	x1, x1, #15
	str	x1, [x0]
.L748:
	ldr	x1, [x0]
	cbz	w1, .L772
.L749:
	ldr	x2, [x0]
	mov	x1, x0
	add	x0, x0, #72
	cbnz	w2, .L749
	mov	x0, x1
	add	x1, x2, #1
	str	x1, [x0]
.L751:
	ldr	x1, [x0, #8]
	cbnz	w1, .L771
.L752:
	ldr	x1, [x0, #16]
	cbnz	w1, .L770
.L753:
	ldr	x1, [x0, #24]
	cbnz	w1, .L769
.L754:
	ldr	x1, [x0, #32]
	cbnz	w1, .L768
.L755:
	ldr	x1, [x0, #40]
	cbnz	w1, .L767
.L756:
	ldr	x1, [x0, #48]
	cbnz	w1, .L766
.L757:
	ldr	x1, [x0, #56]
	cbnz	w1, .L765
.L758:
	ldr	x1, [x0, #64]
	cbnz	w1, .L764
.L759:
	ldr	x1, [x0, #72]
	cbnz	w1, .L763
.L760:
	ldr	x1, [x0]
	cbz	w1, .L762
	sub	x0, x0, #72
	b	.L760
.L762:
	add	x0, x0, #72
	ldr	x1, [x0]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L748
.L763:
	sub	x1, x1, #1
	str	x1, [x0, #72]
	b	.L759
.L764:
	sub	x1, x1, #1
	str	x1, [x0, #64]
	b	.L758
.L765:
	sub	x1, x1, #1
	str	x1, [x0, #56]
	b	.L757
.L766:
	sub	x1, x1, #1
	str	x1, [x0, #48]
	b	.L756
.L767:
	sub	x1, x1, #1
	str	x1, [x0, #40]
	b	.L755
.L768:
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L754
.L769:
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L753
.L770:
	sub	x1, x1, #1
	str	x1, [x0, #16]
	b	.L752
.L771:
	sub	x1, x1, #1
	str	x1, [x0, #8]
	b	.L751
.L772:
	add	x1, x1, #1
	str	x1, [x0]
.L773:
	ldr	x1, [x0]
	cbz	w1, .L775
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #72
	b	.L773
.L775:
	sub	x0, x0, #72
.L776:
	ldr	x1, [x0]
	cbz	w1, .L778
	sub	x0, x0, #72
	b	.L776
.L778:
	add	x0, x0, #72
.L779:
	ldr	x1, [x0]
	cbz	w1, .L808
	ldr	x1, [x0, #8]
	sub	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #40
.L781:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L783
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L781
.L783:
	mov	x0, x2
.L784:
	ldr	x1, [x0]
	cbz	w1, .L797
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	sub	x0, x0, #8
.L786:
	ldr	x1, [x0]
	cbz	w1, .L794
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #16
.L788:
	ldr	x1, [x0]
	sub	x2, x0, #16
	cbz	w1, .L790
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #16
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L788
.L790:
	mov	x0, x2
.L791:
	ldr	x1, [x0]
	cbz	w1, .L793
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L791
.L793:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #72
	b	.L786
.L794:
	sub	x0, x0, #64
.L795:
	ldr	x1, [x0]
	cbz	w1, .L784
	sub	x0, x0, #72
	b	.L795
.L797:
	add	x0, x0, #72
.L798:
	ldr	x1, [x0]
	cbz	w1, .L800
	add	x0, x0, #72
	b	.L798
.L800:
	sub	x0, x0, #72
.L801:
	ldr	x1, [x0]
	add	x0, x0, #8
	cbz	w1, .L805
.L802:
	ldr	x1, [x0]
	cbz	w1, .L804
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L802
.L804:
	sub	x0, x0, #80
	b	.L801
.L805:
	ldr	x1, [x0]
	cbz	w1, .L807
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L805
.L807:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	add	x0, x0, #56
	b	.L779
.L808:
	sub	x0, x0, #72
.L809:
	ldr	x1, [x0]
	cbz	w1, .L825
.L810:
	ldr	x2, [x0, #8]
	cbz	w2, .L812
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L810
.L812:
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #24
.L813:
	ldr	x1, [x0]
	cbz	w1, .L821
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #24
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #16
.L815:
	ldr	x1, [x0]
	sub	x2, x0, #8
	cbz	w1, .L817
	sub	x3, x0, #8
	ldr	x2, [x3]
	sub	x2, x2, #1
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #56
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L815
.L817:
	mov	x0, x2
.L818:
	ldr	x1, [x0]
	cbz	w1, .L820
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L818
.L820:
	add	x0, x0, #24
	b	.L813
.L821:
	sub	x0, x0, #16
.L822:
	ldr	x1, [x0]
	cbz	w1, .L824
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L822
.L824:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #80
	b	.L809
.L825:
	add	x0, x0, #72
.L826:
	ldr	x1, [x0]
	cbz	w1, .L831
	add	x0, x0, #24
.L828:
	ldr	x1, [x0]
	cbz	w1, .L830
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #288
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L828
.L830:
	add	x0, x0, #48
	b	.L826
.L831:
	sub	x0, x0, #72
.L832:
	ldr	x1, [x0]
	cbnz	w1, .L1442
.L833:
	ldr	x1, [x0, #40]
	cbz	w1, .L835
	sub	x1, x1, #1
	str	x1, [x0, #40]
	b	.L833
.L835:
	add	x0, x0, #72
	ldr	x1, [x0]
	add	x1, x1, #15
	str	x1, [x0]
.L836:
	ldr	x1, [x0]
	cbz	w1, .L843
.L837:
	ldr	x1, [x0]
	cbz	w1, .L839
	add	x0, x0, #72
	b	.L837
.L839:
	sub	x2, x0, #72
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #144
.L840:
	ldr	x1, [x0]
	cbz	w1, .L842
	sub	x0, x0, #72
	b	.L840
.L842:
	add	x0, x0, #72
	ldr	x1, [x0]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L836
.L843:
	add	x1, x1, #1
	str	x1, [x0]
.L844:
	ldr	x1, [x0]
	cbz	w1, .L893
	add	x0, x0, #24
.L846:
	ldr	x1, [x0]
	sub	x2, x0, #24
	cbz	w1, .L848
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #24
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	b	.L846
.L848:
	mov	x17, x2
	mov	x2, x1
	mov	x1, x17
	add	x2, x2, #1
	str	x2, [x0]
.L849:
	ldr	x2, [x1]
	add	x0, x1, #32
	cbz	w2, .L865
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #24]
	sub	x2, x2, #1
	str	x2, [x1, #24]
.L851:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L853
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L851
.L853:
	mov	x0, x2
.L854:
	ldr	x1, [x0]
	cbz	w1, .L864
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	sub	x0, x0, #72
.L856:
	ldr	x1, [x0]
	cbnz	w1, .L863
.L857:
	ldr	x1, [x0, #32]
	cbz	w1, .L859
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L857
.L859:
	add	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #72
.L860:
	ldr	x1, [x0]
	cbz	w1, .L862
	add	x0, x0, #72
	b	.L860
.L862:
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L854
.L863:
	sub	x0, x0, #72
	b	.L856
.L864:
	mov	x1, x0
	b	.L849
.L865:
	add	x2, x2, #1
	str	x2, [x1]
.L866:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L868
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	b	.L866
.L868:
	mov	x3, x2
	mov	x2, x1
	mov	x1, x0
	mov	x0, x3
	add	x2, x2, #1
	str	x2, [x1]
.L869:
	ldr	x1, [x0]
	cbz	w1, .L886
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	sub	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #24
.L871:
	ldr	x1, [x0]
	sub	x2, x0, #24
	cbz	w1, .L873
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #24
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L871
.L873:
	mov	x0, x2
.L874:
	ldr	x1, [x0]
	cbz	w1, .L869
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	sub	x0, x0, #72
.L876:
	ldr	x1, [x0]
	cbnz	w1, .L885
.L877:
	ldr	x1, [x0, #24]
	cbz	w1, .L879
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L877
.L879:
	add	x1, x1, #1
	str	x1, [x0, #24]
	add	x0, x0, #72
.L880:
	ldr	x1, [x0]
	cbnz	w1, .L884
.L881:
	ldr	x1, [x0, #8]
	cbz	w1, .L883
	sub	x1, x1, #1
	str	x1, [x0, #8]
	b	.L881
.L883:
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L874
.L884:
	add	x0, x0, #72
	b	.L880
.L885:
	sub	x0, x0, #72
	b	.L876
.L886:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
.L887:
	ldr	x1, [x0]
	cbz	w1, .L892
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x0, x0, #8
.L889:
	ldr	x1, [x0]
	cbz	w1, .L891
	add	x0, x0, #72
	b	.L889
.L891:
	sub	x0, x0, #64
	b	.L887
.L892:
	add	x0, x0, #64
	b	.L844
.L893:
	sub	x0, x0, #72
.L894:
	ldr	x1, [x0]
	cbz	w1, .L896
	sub	x0, x0, #72
	b	.L894
.L896:
	add	x0, x0, #24
.L897:
	ldr	x1, [x0]
	sub	x2, x0, #24
	cbz	w1, .L899
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #24
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L897
.L899:
	mov	x0, x2
.L900:
	ldr	x1, [x0]
	cbz	w1, .L931
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	add	x0, x0, #72
.L902:
	ldr	x1, [x0]
	cbz	w1, .L910
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #32
.L904:
	ldr	x1, [x0]
	sub	x2, x0, #24
	cbz	w1, .L906
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #24
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	b	.L904
.L906:
	mov	x0, x2
.L907:
	ldr	x1, [x0]
	cbz	w1, .L909
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L907
.L909:
	add	x0, x0, #64
	b	.L902
.L910:
	sub	x2, x0, #64
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #72
.L911:
	ldr	x1, [x0]
	cbz	w1, .L900
	add	x0, x0, #8
.L913:
	ldr	x2, [x0]
	add	x1, x0, #16
	cbnz	w2, .L922
.L914:
	ldr	x2, [x1]
	add	x0, x1, #8
	cbnz	w2, .L918
.L915:
	ldr	x1, [x0]
	cbz	w1, .L917
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #16
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L915
.L917:
	sub	x0, x0, #104
	b	.L911
.L918:
	sub	x2, x2, #1
	str	x2, [x1]
	sub	x2, x1, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
.L919:
	ldr	x1, [x0]
	cbz	w1, .L921
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #16
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	sub	x2, x0, #96
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L919
.L921:
	sub	x0, x0, #8
	mov	x1, x0
	b	.L914
.L922:
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x0, #8]
	add	x2, x2, #1
	str	x2, [x0, #8]
.L923:
	ldr	x2, [x1]
	add	x0, x1, #8
	cbnz	w2, .L927
.L924:
	ldr	x1, [x0]
	cbz	w1, .L926
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #16
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	sub	x2, x0, #96
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L924
.L926:
	sub	x0, x0, #24
	b	.L913
.L927:
	sub	x2, x2, #1
	str	x2, [x1]
	sub	x3, x1, #8
	ldr	x2, [x3]
	sub	x2, x2, #1
	str	x2, [x3]
	sub	x2, x1, #88
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
.L928:
	ldr	x1, [x0]
	cbz	w1, .L930
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #16
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L928
.L930:
	sub	x0, x0, #8
	mov	x1, x0
	b	.L923
.L931:
	add	x0, x0, #32
.L932:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L934
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L932
.L934:
	mov	x1, x2
.L935:
	ldr	x2, [x1]
	add	x0, x1, #72
	cbnz	w2, .L1409
.L936:
	ldr	x1, [x0]
	cbz	w1, .L944
.L937:
	ldr	x1, [x0, #24]
	cbnz	w1, .L943
.L938:
	ldr	x1, [x0, #32]
	cbnz	w1, .L942
.L939:
	ldr	x1, [x0, #40]
	cbz	w1, .L941
	sub	x1, x1, #1
	str	x1, [x0, #40]
	b	.L939
.L941:
	add	x0, x0, #72
	b	.L936
.L942:
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L938
.L943:
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L937
.L944:
	sub	x0, x0, #72
.L945:
	ldr	x1, [x0]
	cbnz	w1, .L1408
.L946:
	ldr	x1, [x0, #24]
	cbnz	w1, .L1407
.L947:
	ldr	x1, [x0, #32]
	cbz	w1, .L949
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L947
.L949:
	add	x0, x0, #72
.L950:
	ldr	x1, [x0]
	cbz	w1, .L958
	add	x0, x0, #56
.L952:
	ldr	x1, [x0]
	cbz	w1, .L954
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #48
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L952
.L954:
	sub	x0, x0, #48
.L955:
	ldr	x1, [x0]
	cbz	w1, .L957
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #48]
	add	x1, x1, #1
	str	x1, [x0, #48]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L955
.L957:
	add	x0, x0, #64
	b	.L950
.L958:
	sub	x0, x0, #72
.L959:
	ldr	x1, [x0]
	cbz	w1, .L961
	sub	x0, x0, #72
	b	.L959
.L961:
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #40
.L962:
	ldr	x1, [x0]
	cbz	w1, .L964
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #8
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	sub	x2, x0, #40
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L962
.L964:
	add	x0, x0, #16
.L965:
	ldr	x1, [x0]
	cbz	w1, .L973
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x0, x0, #56
.L967:
	ldr	x1, [x0]
	add	x2, x0, #40
	cbz	w1, .L969
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	ldr	x1, [x0, #32]
	add	x1, x1, #2
	str	x1, [x0, #32]
	b	.L967
.L969:
	mov	x0, x2
.L970:
	ldr	x1, [x0]
	cbz	w1, .L972
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #40
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L970
.L972:
	sub	x3, x0, #8
	ldr	x2, [x3]
	sub	x2, x2, #1
	str	x2, [x3]
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #16
	b	.L965
.L973:
	sub	x0, x0, #16
.L974:
	ldr	x1, [x0]
	cbz	w1, .L976
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L974
.L976:
	sub	x0, x0, #40
.L977:
	ldr	x1, [x0]
	cbz	w1, .L979
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	b	.L977
.L979:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #32
.L980:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L982
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	b	.L980
.L982:
	mov	x3, x2
	mov	x2, x1
	mov	x1, x0
	mov	x0, x3
	add	x2, x2, #1
	str	x2, [x1]
.L983:
	ldr	x1, [x0]
	add	x2, x0, #32
	cbz	w1, .L1119
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	sub	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #72
.L985:
	ldr	x1, [x0]
	cbz	w1, .L1034
	add	x0, x0, #24
.L987:
	ldr	x1, [x0]
	sub	x2, x0, #24
	cbz	w1, .L989
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #24
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	b	.L987
.L989:
	mov	x17, x2
	mov	x2, x1
	mov	x1, x17
	add	x2, x2, #1
	str	x2, [x0]
.L990:
	ldr	x2, [x1]
	add	x0, x1, #16
	cbz	w2, .L1006
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #24]
	sub	x2, x2, #1
	str	x2, [x1, #24]
.L992:
	ldr	x1, [x0]
	sub	x2, x0, #16
	cbz	w1, .L994
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #16
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L992
.L994:
	mov	x0, x2
.L995:
	ldr	x1, [x0]
	cbz	w1, .L1005
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	sub	x0, x0, #72
.L997:
	ldr	x1, [x0]
	cbnz	w1, .L1004
.L998:
	ldr	x1, [x0, #32]
	cbz	w1, .L1000
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L998
.L1000:
	add	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #72
.L1001:
	ldr	x1, [x0]
	cbz	w1, .L1003
	add	x0, x0, #72
	b	.L1001
.L1003:
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L995
.L1004:
	sub	x0, x0, #72
	b	.L997
.L1005:
	mov	x1, x0
	b	.L990
.L1006:
	add	x2, x2, #1
	str	x2, [x1]
.L1007:
	ldr	x1, [x0]
	sub	x2, x0, #16
	cbz	w1, .L1009
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #16
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	b	.L1007
.L1009:
	mov	x3, x2
	mov	x2, x1
	mov	x1, x0
	mov	x0, x3
	add	x2, x2, #1
	str	x2, [x1]
.L1010:
	ldr	x1, [x0]
	cbz	w1, .L1027
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	sub	x1, x1, #1
	str	x1, [x0, #16]
	add	x0, x0, #24
.L1012:
	ldr	x1, [x0]
	cbz	w1, .L1014
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #24
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1012
.L1014:
	sub	x0, x0, #24
.L1015:
	ldr	x1, [x0]
	cbz	w1, .L1010
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	sub	x0, x0, #72
.L1017:
	ldr	x1, [x0]
	cbnz	w1, .L1026
.L1018:
	ldr	x1, [x0, #24]
	cbz	w1, .L1020
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L1018
.L1020:
	add	x1, x1, #1
	str	x1, [x0, #24]
	add	x0, x0, #72
.L1021:
	ldr	x1, [x0]
	cbnz	w1, .L1025
.L1022:
	ldr	x1, [x0, #8]
	cbz	w1, .L1024
	sub	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1022
.L1024:
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1015
.L1025:
	add	x0, x0, #72
	b	.L1021
.L1026:
	sub	x0, x0, #72
	b	.L1017
.L1027:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
.L1028:
	ldr	x1, [x0]
	cbz	w1, .L1033
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x0, x0, #8
.L1030:
	ldr	x1, [x0]
	cbz	w1, .L1032
	add	x0, x0, #72
	b	.L1030
.L1032:
	sub	x0, x0, #64
	b	.L1028
.L1033:
	add	x0, x0, #64
	b	.L985
.L1034:
	sub	x0, x0, #72
.L1035:
	ldr	x1, [x0]
	cbz	w1, .L1037
	sub	x0, x0, #72
	b	.L1035
.L1037:
	add	x0, x0, #24
.L1038:
	ldr	x1, [x0]
	sub	x2, x0, #24
	cbz	w1, .L1040
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #24
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1038
.L1040:
	mov	x0, x2
.L1041:
	ldr	x1, [x0]
	cbz	w1, .L1082
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	add	x0, x0, #72
.L1043:
	ldr	x1, [x0]
	cbz	w1, .L1051
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #16
.L1045:
	ldr	x1, [x0]
	sub	x2, x0, #8
	cbz	w1, .L1047
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #8
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	b	.L1045
.L1047:
	mov	x0, x2
.L1048:
	ldr	x1, [x0]
	cbz	w1, .L1050
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1048
.L1050:
	add	x0, x0, #64
	b	.L1043
.L1051:
	sub	x2, x0, #64
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #72
.L1052:
	ldr	x1, [x0]
	cbnz	w1, .L1061
.L1053:
	ldr	x1, [x0, #40]
	cbz	w1, .L1055
	sub	x1, x1, #1
	str	x1, [x0, #40]
	b	.L1053
.L1055:
	add	x0, x0, #56
.L1056:
	ldr	x1, [x0]
	sub	x2, x0, #56
	cbz	w1, .L1058
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #56
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1056
.L1058:
	mov	x0, x2
.L1059:
	ldr	x1, [x0]
	cbz	w1, .L1041
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #56]
	add	x1, x1, #1
	str	x1, [x0, #56]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	b	.L1059
.L1061:
	add	x1, x0, #8
.L1062:
	ldr	x2, [x1]
	add	x0, x1, #16
	cbnz	w2, .L1072
.L1063:
	ldr	x1, [x0]
	cbz	w1, .L1068
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	sub	x0, x0, #8
.L1065:
	ldr	x1, [x0]
	cbz	w1, .L1067
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	sub	x1, x1, #1
	str	x1, [x0, #24]
	sub	x2, x0, #80
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1065
.L1067:
	add	x0, x0, #8
	b	.L1063
.L1068:
	sub	x0, x0, #8
.L1069:
	ldr	x1, [x0]
	cbz	w1, .L1071
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L1069
.L1071:
	sub	x0, x0, #88
	b	.L1052
.L1072:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #32]
	add	x2, x2, #1
	str	x2, [x1, #32]
.L1073:
	ldr	x1, [x0]
	cbz	w1, .L1078
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	sub	x1, x1, #1
	str	x1, [x0, #16]
	sub	x2, x0, #88
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #8
.L1075:
	ldr	x1, [x0]
	cbnz	w1, .L1077
	add	x0, x0, #8
	b	.L1073
.L1077:
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L1075
.L1078:
	sub	x0, x0, #8
.L1079:
	ldr	x1, [x0]
	cbz	w1, .L1081
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	sub	x1, x1, #1
	str	x1, [x0, #24]
	sub	x2, x0, #80
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1079
.L1081:
	sub	x0, x0, #8
	mov	x1, x0
	b	.L1062
.L1082:
	add	x0, x0, #32
.L1083:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L1085
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1083
.L1085:
	mov	x0, x2
.L1086:
	ldr	x1, [x0]
	cbnz	w1, .L1089
.L1087:
	ldr	x1, [x0, #32]
	cbz	w1, .L983
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1087
.L1089:
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #72
.L1090:
	ldr	x1, [x0]
	cbz	w1, .L1098
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #24
.L1092:
	ldr	x1, [x0]
	sub	x2, x0, #16
	cbz	w1, .L1094
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #16
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	b	.L1092
.L1094:
	mov	x0, x2
.L1095:
	ldr	x1, [x0]
	cbz	w1, .L1097
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1095
.L1097:
	add	x0, x0, #64
	b	.L1090
.L1098:
	sub	x2, x0, #64
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #72
.L1099:
	ldr	x1, [x0]
	cbz	w1, .L1086
	add	x0, x0, #8
.L1101:
	ldr	x2, [x0]
	add	x1, x0, #8
	cbnz	w2, .L1110
.L1102:
	ldr	x2, [x1]
	add	x0, x1, #8
	cbnz	w2, .L1106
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
	sub	x0, x0, #96
	b	.L1099
.L1106:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #24]
	add	x2, x2, #1
	str	x2, [x1, #24]
.L1107:
	ldr	x1, [x0]
	cbz	w1, .L1109
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	sub	x1, x1, #1
	str	x1, [x0, #16]
	sub	x2, x0, #88
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1107
.L1109:
	sub	x0, x0, #8
	mov	x1, x0
	b	.L1102
.L1110:
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x0, #32]
	add	x2, x2, #1
	str	x2, [x0, #32]
.L1111:
	ldr	x2, [x1]
	add	x0, x1, #8
	cbnz	w2, .L1115
.L1112:
	ldr	x1, [x0]
	cbz	w1, .L1114
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	sub	x1, x1, #1
	str	x1, [x0, #16]
	sub	x2, x0, #88
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1112
.L1114:
	sub	x0, x0, #16
	b	.L1101
.L1115:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #24]
	sub	x2, x2, #1
	str	x2, [x1, #24]
	sub	x2, x1, #80
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
.L1116:
	ldr	x1, [x0]
	cbnz	w1, .L1118
	sub	x0, x0, #8
	mov	x1, x0
	b	.L1111
.L1118:
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1116
.L1119:
	mov	x0, x2
.L1120:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L1122
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1120
.L1122:
	mov	x0, x2
.L1123:
	ldr	x1, [x0]
	cbz	w1, .L1157
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
.L1125:
	ldr	x1, [x0, #40]
	cbz	w1, .L1127
	sub	x1, x1, #1
	str	x1, [x0, #40]
	b	.L1125
.L1127:
	add	x0, x0, #56
.L1128:
	ldr	x1, [x0]
	sub	x2, x0, #56
	cbz	w1, .L1130
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #56
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1128
.L1130:
	mov	x0, x2
.L1131:
	ldr	x1, [x0]
	cbz	w1, .L1133
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #56]
	add	x1, x1, #1
	str	x1, [x0, #56]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	b	.L1131
.L1133:
	add	x0, x0, #72
.L1134:
	ldr	x1, [x0]
	cbz	w1, .L1136
	add	x0, x0, #72
	b	.L1134
.L1136:
	sub	x0, x0, #72
.L1137:
	ldr	x1, [x0]
	cbz	w1, .L1123
	add	x0, x0, #8
.L1139:
	ldr	x2, [x0]
	add	x1, x0, #8
	cbnz	w2, .L1148
.L1140:
	ldr	x2, [x1]
	add	x0, x1, #8
	cbnz	w2, .L1144
.L1141:
	ldr	x1, [x0]
	cbz	w1, .L1143
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1141
.L1143:
	sub	x0, x0, #96
	b	.L1137
.L1144:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #24]
	add	x2, x2, #1
	str	x2, [x1, #24]
.L1145:
	ldr	x1, [x0]
	cbz	w1, .L1147
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	sub	x1, x1, #1
	str	x1, [x0, #16]
	sub	x2, x0, #88
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1145
.L1147:
	sub	x0, x0, #8
	mov	x1, x0
	b	.L1140
.L1148:
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x0, #32]
	add	x2, x2, #1
	str	x2, [x0, #32]
.L1149:
	ldr	x2, [x1]
	add	x0, x1, #8
	cbnz	w2, .L1153
.L1150:
	ldr	x1, [x0]
	cbz	w1, .L1152
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	sub	x1, x1, #1
	str	x1, [x0, #16]
	sub	x2, x0, #88
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1150
.L1152:
	sub	x0, x0, #16
	b	.L1139
.L1153:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #24]
	sub	x2, x2, #1
	str	x2, [x1, #24]
	sub	x2, x1, #80
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
.L1154:
	ldr	x1, [x0]
	cbz	w1, .L1156
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1154
.L1156:
	sub	x0, x0, #8
	mov	x1, x0
	b	.L1149
.L1157:
	add	x0, x0, #72
.L1158:
	ldr	x1, [x0]
	cbz	w1, .L1164
.L1159:
	ldr	x1, [x0, #16]
	cbnz	w1, .L1163
.L1160:
	ldr	x1, [x0, #24]
	cbz	w1, .L1162
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L1160
.L1162:
	add	x0, x0, #72
	b	.L1158
.L1163:
	sub	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1159
.L1164:
	sub	x0, x0, #72
.L1165:
	ldr	x1, [x0]
	cbnz	w1, .L1406
.L1166:
	ldr	x1, [x0, #24]
	cbnz	w1, .L1405
.L1167:
	ldr	x1, [x0, #32]
	cbz	w1, .L1169
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1167
.L1169:
	add	x0, x0, #72
.L1170:
	ldr	x1, [x0]
	cbz	w1, .L1178
	add	x0, x0, #40
.L1172:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L1174
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1172
.L1174:
	mov	x0, x2
.L1175:
	ldr	x1, [x0]
	cbz	w1, .L1177
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1175
.L1177:
	add	x0, x0, #64
	b	.L1170
.L1178:
	sub	x0, x0, #72
.L1179:
	ldr	x1, [x0]
	cbz	w1, .L1181
	sub	x0, x0, #72
	b	.L1179
.L1181:
	add	x0, x0, #72
.L1182:
	ldr	x1, [x0]
	cbz	w1, .L1190
	add	x0, x0, #48
.L1184:
	ldr	x1, [x0]
	sub	x2, x0, #40
	cbz	w1, .L1186
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #40
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1184
.L1186:
	mov	x0, x2
.L1187:
	ldr	x1, [x0]
	cbz	w1, .L1189
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1187
.L1189:
	add	x0, x0, #64
	b	.L1182
.L1190:
	sub	x0, x0, #72
.L1191:
	ldr	x1, [x0]
	cbz	w1, .L1193
	sub	x0, x0, #72
	b	.L1191
.L1193:
	add	x0, x0, #72
	ldr	x1, [x0]
	add	x1, x1, #15
	str	x1, [x0]
.L1194:
	ldr	x1, [x0]
	cbz	w1, .L1218
.L1195:
	ldr	x2, [x0]
	mov	x1, x0
	add	x0, x0, #72
	cbnz	w2, .L1195
	mov	x0, x1
	add	x1, x2, #1
	str	x1, [x0]
.L1197:
	ldr	x1, [x0, #8]
	cbnz	w1, .L1217
.L1198:
	ldr	x1, [x0, #16]
	cbnz	w1, .L1216
.L1199:
	ldr	x1, [x0, #24]
	cbnz	w1, .L1215
.L1200:
	ldr	x1, [x0, #32]
	cbnz	w1, .L1214
.L1201:
	ldr	x1, [x0, #40]
	cbnz	w1, .L1213
.L1202:
	ldr	x1, [x0, #48]
	cbnz	w1, .L1212
.L1203:
	ldr	x1, [x0, #56]
	cbnz	w1, .L1211
.L1204:
	ldr	x1, [x0, #64]
	cbnz	w1, .L1210
.L1205:
	ldr	x1, [x0, #72]
	cbnz	w1, .L1209
.L1206:
	ldr	x1, [x0]
	cbz	w1, .L1208
	sub	x0, x0, #72
	b	.L1206
.L1208:
	add	x0, x0, #72
	ldr	x1, [x0]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L1194
.L1209:
	sub	x1, x1, #1
	str	x1, [x0, #72]
	b	.L1205
.L1210:
	sub	x1, x1, #1
	str	x1, [x0, #64]
	b	.L1204
.L1211:
	sub	x1, x1, #1
	str	x1, [x0, #56]
	b	.L1203
.L1212:
	sub	x1, x1, #1
	str	x1, [x0, #48]
	b	.L1202
.L1213:
	sub	x1, x1, #1
	str	x1, [x0, #40]
	b	.L1201
.L1214:
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1200
.L1215:
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L1199
.L1216:
	sub	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1198
.L1217:
	sub	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1197
.L1218:
	add	x1, x1, #1
	str	x1, [x0]
.L1219:
	ldr	x1, [x0]
	cbz	w1, .L1221
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #72
	b	.L1219
.L1221:
	sub	x0, x0, #72
.L1222:
	ldr	x1, [x0]
	cbz	w1, .L1224
	sub	x0, x0, #72
	b	.L1222
.L1224:
	add	x0, x0, #72
.L1225:
	ldr	x1, [x0]
	cbz	w1, .L1254
	ldr	x1, [x0, #8]
	sub	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #40
.L1227:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L1229
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1227
.L1229:
	mov	x0, x2
.L1230:
	ldr	x1, [x0]
	cbz	w1, .L1243
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	sub	x0, x0, #8
.L1232:
	ldr	x1, [x0]
	cbz	w1, .L1240
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #16
.L1234:
	ldr	x1, [x0]
	sub	x2, x0, #16
	cbz	w1, .L1236
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #16
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1234
.L1236:
	mov	x0, x2
.L1237:
	ldr	x1, [x0]
	cbz	w1, .L1239
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1237
.L1239:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #72
	b	.L1232
.L1240:
	sub	x0, x0, #64
.L1241:
	ldr	x1, [x0]
	cbz	w1, .L1230
	sub	x0, x0, #72
	b	.L1241
.L1243:
	add	x0, x0, #72
.L1244:
	ldr	x1, [x0]
	cbz	w1, .L1246
	add	x0, x0, #72
	b	.L1244
.L1246:
	sub	x0, x0, #72
.L1247:
	ldr	x1, [x0]
	add	x0, x0, #8
	cbz	w1, .L1251
.L1248:
	ldr	x1, [x0]
	cbz	w1, .L1250
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L1248
.L1250:
	sub	x0, x0, #80
	b	.L1247
.L1251:
	ldr	x1, [x0]
	cbz	w1, .L1253
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L1251
.L1253:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	add	x0, x0, #56
	b	.L1225
.L1254:
	sub	x0, x0, #72
.L1255:
	ldr	x1, [x0]
	cbz	w1, .L1271
.L1256:
	ldr	x2, [x0, #8]
	cbz	w2, .L1258
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L1256
.L1258:
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #32
.L1259:
	ldr	x1, [x0]
	cbz	w1, .L1267
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #24
.L1261:
	ldr	x1, [x0]
	sub	x2, x0, #8
	cbz	w1, .L1263
	sub	x3, x0, #8
	ldr	x2, [x3]
	sub	x2, x2, #1
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #48
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1261
.L1263:
	mov	x0, x2
.L1264:
	ldr	x1, [x0]
	cbz	w1, .L1266
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1264
.L1266:
	add	x0, x0, #32
	b	.L1259
.L1267:
	sub	x0, x0, #24
.L1268:
	ldr	x1, [x0]
	cbz	w1, .L1270
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L1268
.L1270:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #80
	b	.L1255
.L1271:
	add	x0, x0, #72
.L1272:
	ldr	x1, [x0]
	cbz	w1, .L1274
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #72
	b	.L1272
.L1274:
	sub	x0, x0, #72
.L1275:
	ldr	x1, [x0]
	cbz	w1, .L1277
	sub	x0, x0, #72
	b	.L1275
.L1277:
	add	x0, x0, #72
.L1278:
	ldr	x1, [x0]
	cbz	w1, .L1307
	ldr	x1, [x0, #8]
	sub	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #48
.L1280:
	ldr	x1, [x0]
	sub	x2, x0, #40
	cbz	w1, .L1282
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #40
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1280
.L1282:
	mov	x0, x2
.L1283:
	ldr	x1, [x0]
	cbz	w1, .L1296
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	sub	x0, x0, #8
.L1285:
	ldr	x1, [x0]
	cbz	w1, .L1293
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #24
.L1287:
	ldr	x1, [x0]
	sub	x2, x0, #24
	cbz	w1, .L1289
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #24
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1287
.L1289:
	mov	x0, x2
.L1290:
	ldr	x1, [x0]
	cbz	w1, .L1292
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1290
.L1292:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #72
	b	.L1285
.L1293:
	sub	x0, x0, #64
.L1294:
	ldr	x1, [x0]
	cbz	w1, .L1283
	sub	x0, x0, #72
	b	.L1294
.L1296:
	add	x0, x0, #72
.L1297:
	ldr	x1, [x0]
	cbz	w1, .L1299
	add	x0, x0, #72
	b	.L1297
.L1299:
	sub	x0, x0, #72
.L1300:
	ldr	x1, [x0]
	add	x0, x0, #16
	cbz	w1, .L1304
.L1301:
	ldr	x1, [x0]
	cbz	w1, .L1303
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L1301
.L1303:
	sub	x0, x0, #88
	b	.L1300
.L1304:
	ldr	x1, [x0]
	cbz	w1, .L1306
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L1304
.L1306:
	sub	x2, x0, #16
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	add	x0, x0, #48
	b	.L1278
.L1307:
	sub	x0, x0, #72
.L1308:
	ldr	x1, [x0]
	cbz	w1, .L1324
.L1309:
	ldr	x2, [x0, #8]
	cbz	w2, .L1311
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L1309
.L1311:
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #32
.L1312:
	ldr	x1, [x0]
	cbz	w1, .L1320
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #24
.L1314:
	ldr	x1, [x0]
	sub	x2, x0, #8
	cbz	w1, .L1316
	sub	x3, x0, #8
	ldr	x2, [x3]
	sub	x2, x2, #1
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #48
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1314
.L1316:
	mov	x0, x2
.L1317:
	ldr	x1, [x0]
	cbz	w1, .L1319
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1317
.L1319:
	add	x0, x0, #32
	b	.L1312
.L1320:
	sub	x0, x0, #24
.L1321:
	ldr	x1, [x0]
	cbz	w1, .L1323
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L1321
.L1323:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #80
	b	.L1308
.L1324:
	add	x0, x0, #72
.L1325:
	ldr	x1, [x0]
	cbz	w1, .L1330
	add	x0, x0, #32
.L1327:
	ldr	x1, [x0]
	cbz	w1, .L1329
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #288
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1327
.L1329:
	add	x0, x0, #40
	b	.L1325
.L1330:
	sub	x0, x0, #72
.L1331:
	ldr	x1, [x0]
	cbz	w1, .L1333
	sub	x0, x0, #72
	b	.L1331
.L1333:
	add	x0, x0, #72
	ldr	x1, [x0]
	add	x1, x1, #15
	str	x1, [x0]
.L1334:
	ldr	x1, [x0]
	cbz	w1, .L1341
.L1335:
	ldr	x1, [x0]
	cbz	w1, .L1337
	add	x0, x0, #72
	b	.L1335
.L1337:
	sub	x2, x0, #72
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #144
.L1338:
	ldr	x1, [x0]
	cbz	w1, .L1340
	sub	x0, x0, #72
	b	.L1338
.L1340:
	add	x0, x0, #72
	ldr	x1, [x0]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L1334
.L1341:
	add	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #168]
	add	x1, x1, #1
	str	x1, [x0, #168]
	add	x0, x0, #144
.L1342:
	ldr	x1, [x0]
	cbz	w1, .L1344
	sub	x0, x0, #72
	b	.L1342
.L1344:
	add	x0, x0, #72
.L1345:
	ldr	x1, [x0]
	cbz	w1, .L1394
	add	x0, x0, #24
.L1347:
	ldr	x1, [x0]
	sub	x2, x0, #24
	cbz	w1, .L1349
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #24
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	b	.L1347
.L1349:
	mov	x17, x2
	mov	x2, x1
	mov	x1, x17
	add	x2, x2, #1
	str	x2, [x0]
.L1350:
	ldr	x2, [x1]
	add	x0, x1, #32
	cbz	w2, .L1366
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #24]
	sub	x2, x2, #1
	str	x2, [x1, #24]
.L1352:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L1354
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1352
.L1354:
	mov	x0, x2
.L1355:
	ldr	x1, [x0]
	cbz	w1, .L1365
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	sub	x0, x0, #72
.L1357:
	ldr	x1, [x0]
	cbnz	w1, .L1364
.L1358:
	ldr	x1, [x0, #32]
	cbz	w1, .L1360
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1358
.L1360:
	add	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #72
.L1361:
	ldr	x1, [x0]
	cbz	w1, .L1363
	add	x0, x0, #72
	b	.L1361
.L1363:
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1355
.L1364:
	sub	x0, x0, #72
	b	.L1357
.L1365:
	mov	x1, x0
	b	.L1350
.L1366:
	add	x2, x2, #1
	str	x2, [x1]
.L1367:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L1369
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	b	.L1367
.L1369:
	mov	x3, x2
	mov	x2, x1
	mov	x1, x0
	mov	x0, x3
	add	x2, x2, #1
	str	x2, [x1]
.L1370:
	ldr	x1, [x0]
	cbz	w1, .L1387
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	sub	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #24
.L1372:
	ldr	x1, [x0]
	sub	x2, x0, #24
	cbz	w1, .L1374
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #24
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1372
.L1374:
	mov	x0, x2
.L1375:
	ldr	x1, [x0]
	cbz	w1, .L1370
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	sub	x0, x0, #72
.L1377:
	ldr	x1, [x0]
	cbnz	w1, .L1386
.L1378:
	ldr	x1, [x0, #24]
	cbz	w1, .L1380
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L1378
.L1380:
	add	x1, x1, #1
	str	x1, [x0, #24]
	add	x0, x0, #72
.L1381:
	ldr	x1, [x0]
	cbnz	w1, .L1385
.L1382:
	ldr	x1, [x0, #8]
	cbz	w1, .L1384
	sub	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1382
.L1384:
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1375
.L1385:
	add	x0, x0, #72
	b	.L1381
.L1386:
	sub	x0, x0, #72
	b	.L1377
.L1387:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
.L1388:
	ldr	x1, [x0]
	cbz	w1, .L1393
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x0, x0, #8
.L1390:
	ldr	x1, [x0]
	cbz	w1, .L1392
	add	x0, x0, #72
	b	.L1390
.L1392:
	sub	x0, x0, #64
	b	.L1388
.L1393:
	add	x0, x0, #64
	b	.L1345
.L1394:
	sub	x0, x0, #72
.L1395:
	ldr	x1, [x0]
	cbz	w1, .L1397
	sub	x0, x0, #72
	b	.L1395
.L1397:
	ldr	x1, [x0, #16]
	sub	x1, x1, #1
	str	x1, [x0, #16]
	add	x0, x0, #32
.L1398:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L1400
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1398
.L1400:
	mov	x0, x2
.L1401:
	ldr	x1, [x0]
	add	x2, x0, #16
	cbz	w1, .L302
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
.L1403:
	ldr	x1, [x0, #16]
	cbz	w1, .L1401
	sub	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1403
.L1405:
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L1166
.L1406:
	sub	x0, x0, #72
	b	.L1165
.L1407:
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L946
.L1408:
	sub	x0, x0, #72
	b	.L945
.L1409:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #32]
	add	x2, x2, #1
	str	x2, [x1, #32]
.L1410:
	ldr	x1, [x0]
	cbz	w1, .L1418
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #24
.L1412:
	ldr	x1, [x0]
	sub	x2, x0, #16
	cbz	w1, .L1414
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #16
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	b	.L1412
.L1414:
	mov	x0, x2
.L1415:
	ldr	x1, [x0]
	cbz	w1, .L1417
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1415
.L1417:
	add	x0, x0, #64
	b	.L1410
.L1418:
	sub	x2, x0, #64
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #72
.L1419:
	ldr	x1, [x0]
	cbz	w1, .L1441
	add	x1, x0, #8
.L1421:
	ldr	x2, [x1]
	add	x0, x1, #24
	cbnz	w2, .L1431
.L1422:
	ldr	x1, [x0]
	cbz	w1, .L1427
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #16
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #8
.L1424:
	ldr	x1, [x0]
	cbz	w1, .L1426
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #8
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	sub	x2, x0, #88
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1424
.L1426:
	add	x0, x0, #8
	b	.L1422
.L1427:
	sub	x0, x0, #8
.L1428:
	ldr	x1, [x0]
	cbz	w1, .L1430
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1428
.L1430:
	sub	x0, x0, #96
	b	.L1419
.L1431:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #8]
	add	x2, x2, #1
	str	x2, [x1, #8]
.L1432:
	ldr	x1, [x0]
	cbz	w1, .L1437
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #16
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	sub	x2, x0, #96
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #8
.L1434:
	ldr	x1, [x0]
	cbz	w1, .L1436
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1434
.L1436:
	add	x0, x0, #8
	b	.L1432
.L1437:
	sub	x0, x0, #8
.L1438:
	ldr	x1, [x0]
	cbz	w1, .L1440
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #8
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	sub	x2, x0, #88
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1438
.L1440:
	sub	x0, x0, #16
	mov	x1, x0
	b	.L1421
.L1441:
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	mov	x1, x0
	b	.L935
.L1442:
	sub	x0, x0, #72
	b	.L832
.L1443:
	sub	x2, x2, #1
	str	x2, [x0, #24]
	b	.L722
.L1444:
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L721
.L1445:
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	b	.L554
.L1446:
	sub	x0, x0, #72
	b	.L325
.L1447:
	sub	x1, x2, #16
	ldr	x0, [x1]
	add	x0, x0, #1
	str	x0, [x1]
	add	x0, x2, #16
.L1448:
	ldr	x1, [x0]
	sub	x19, x0, #32
	cbz	w1, .L1450
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	b	.L1448
.L1450:
	add	x1, x1, #1
	str	x1, [x0]
.L1451:
	ldr	x0, [x19]
	add	x20, x19, #32
	cbz	w0, .L1453
	sub	x0, x0, #1
	str	x0, [x19]
	ldr	x0, [x19, #32]
	sub	x0, x0, #1
	str	x0, [x19, #32]
	sub	x0, x19, #16
	ldr	x0, [x0]
	bl	putchar
	b	.L1451
.L1453:
	mov	x19, x20
.L1454:
	ldr	x0, [x19]
	cbnz	w0, .L1672
.L1455:
	sub	x1, x19, #24
	ldr	x1, [x1]
	cbnz	w1, .L1671
.L1456:
	sub	x1, x19, #16
	ldr	x1, [x1]
	cbnz	w1, .L1670
.L1457:
	sub	x1, x19, #8
	ldr	x1, [x1]
	cbnz	w1, .L1669
.L1458:
	cbnz	w0, .L1668
.L1459:
	ldr	x0, [x19, #8]
	cbnz	w0, .L1667
.L1460:
	ldr	x0, [x19, #16]
	cbz	w0, .L1462
	sub	x0, x0, #1
	str	x0, [x19, #16]
	b	.L1460
.L1462:
	add	x0, x19, #40
.L1463:
	ldr	x1, [x0]
	cbz	w1, .L1477
.L1464:
	ldr	x1, [x0, #8]
	cbnz	w1, .L1476
.L1465:
	ldr	x1, [x0, #16]
	cbnz	w1, .L1475
.L1466:
	ldr	x1, [x0, #24]
	cbnz	w1, .L1474
.L1467:
	ldr	x1, [x0, #32]
	cbnz	w1, .L1473
.L1468:
	ldr	x1, [x0, #40]
	cbnz	w1, .L1472
.L1469:
	ldr	x1, [x0, #48]
	cbz	w1, .L1471
	sub	x1, x1, #1
	str	x1, [x0, #48]
	b	.L1469
.L1471:
	add	x0, x0, #72
	b	.L1463
.L1472:
	sub	x1, x1, #1
	str	x1, [x0, #40]
	b	.L1468
.L1473:
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1467
.L1474:
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L1466
.L1475:
	sub	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1465
.L1476:
	sub	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1464
.L1477:
	sub	x0, x0, #72
.L1478:
	ldr	x1, [x0]
	cbz	w1, .L1480
	sub	x0, x0, #72
	b	.L1478
.L1480:
	add	x0, x0, #72
.L1481:
	ldr	x1, [x0]
	cbz	w1, .L1485
.L1482:
	ldr	x1, [x0, #40]
	cbz	w1, .L1484
	sub	x1, x1, #1
	str	x1, [x0, #40]
	b	.L1482
.L1484:
	add	x0, x0, #72
	b	.L1481
.L1485:
	sub	x0, x0, #72
.L1486:
	ldr	x1, [x0]
	cbz	w1, .L1488
	sub	x0, x0, #72
	b	.L1486
.L1488:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #11
	str	x1, [x0]
.L1489:
	ldr	x1, [x0]
	cbz	w1, .L1494
	sub	x1, x1, #1
	str	x1, [x0]
.L1491:
	ldr	x1, [x0]
	add	x2, x0, #72
	cbz	w1, .L1493
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L1491
.L1493:
	mov	x0, x2
	b	.L1489
.L1494:
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	ldr	x1, [x0, #104]
	add	x1, x1, #1
	str	x1, [x0, #104]
	sub	x0, x0, #8
.L1495:
	ldr	x1, [x0]
	cbz	w1, .L1497
	sub	x0, x0, #72
	b	.L1495
.L1497:
	add	x0, x0, #56
.L1498:
	ldr	x1, [x0]
	sub	x2, x0, #56
	cbz	w1, .L1500
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #56
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1498
.L1500:
	mov	x0, x2
.L1501:
	ldr	x1, [x0]
	add	x2, x0, #56
	cbz	w1, .L1522
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #56]
	add	x1, x1, #1
	str	x1, [x0, #56]
.L1503:
	cbz	w1, .L1505
	sub	x1, x1, #1
	str	x1, [x0, #56]
	b	.L1503
.L1505:
	add	x0, x0, #72
.L1506:
	ldr	x1, [x0]
	cbz	w1, .L1508
	add	x0, x0, #72
	b	.L1506
.L1508:
	sub	x0, x0, #72
.L1509:
	ldr	x1, [x0]
	cbz	w1, .L1501
	add	x0, x0, #56
.L1511:
	ldr	x1, [x0]
	sub	x2, x0, #48
	cbz	w1, .L1513
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #48
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1511
.L1513:
	mov	x0, x2
.L1514:
	ldr	x1, [x0]
	cbz	w1, .L1521
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #48]
	add	x1, x1, #1
	str	x1, [x0, #48]
	sub	x0, x0, #8
.L1516:
	ldr	x1, [x0]
	cbnz	w1, .L1520
.L1517:
	ldr	x1, [x0, #56]
	cbz	w1, .L1519
	sub	x1, x1, #1
	str	x1, [x0, #56]
	b	.L1517
.L1519:
	add	x1, x1, #1
	str	x1, [x0, #56]
	add	x0, x0, #80
	b	.L1514
.L1520:
	sub	x0, x0, #72
	b	.L1516
.L1521:
	sub	x0, x0, #80
	b	.L1509
.L1522:
	mov	x0, x2
.L1523:
	ldr	x1, [x0]
	sub	x2, x0, #56
	cbz	w1, .L1525
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #56
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1523
.L1525:
	mov	x1, x2
.L1526:
	ldr	x0, [x1]
	add	x2, x1, #56
	cbz	w0, .L1566
	sub	x0, x0, #1
	str	x0, [x1]
	ldr	x0, [x1, #56]
	add	x0, x0, #1
	str	x0, [x1, #56]
	add	x0, x1, #72
.L1528:
	ldr	x1, [x0]
	cbz	w1, .L1536
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #40
.L1530:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L1532
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	b	.L1530
.L1532:
	mov	x0, x2
.L1533:
	ldr	x1, [x0]
	cbz	w1, .L1535
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1533
.L1535:
	add	x0, x0, #64
	b	.L1528
.L1536:
	sub	x2, x0, #16
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #72
.L1537:
	ldr	x1, [x0]
	cbz	w1, .L1542
	add	x0, x0, #40
.L1539:
	ldr	x1, [x0]
	cbz	w1, .L1541
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1539
.L1541:
	sub	x0, x0, #112
	b	.L1537
.L1542:
	add	x0, x0, #72
.L1543:
	ldr	x1, [x0]
	cbz	w1, .L1545
	add	x0, x0, #72
	b	.L1543
.L1545:
	sub	x1, x0, #72
.L1546:
	ldr	x2, [x1]
	add	x0, x1, #56
	cbz	w2, .L1562
.L1547:
	ldr	x3, [x1, #8]
	cbz	w3, .L1549
	sub	x3, x3, #1
	str	x3, [x1, #8]
	b	.L1547
.L1549:
	sub	x2, x2, #1
	str	x2, [x1]
.L1550:
	ldr	x1, [x0]
	cbz	w1, .L1558
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #56
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #48
.L1552:
	ldr	x1, [x0]
	sub	x2, x0, #8
	cbz	w1, .L1554
	sub	x3, x0, #8
	ldr	x2, [x3]
	sub	x2, x2, #1
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #24
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1552
.L1554:
	mov	x0, x2
.L1555:
	ldr	x1, [x0]
	cbz	w1, .L1557
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1555
.L1557:
	add	x0, x0, #56
	b	.L1550
.L1558:
	sub	x0, x0, #48
.L1559:
	ldr	x1, [x0]
	cbz	w1, .L1561
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #48]
	add	x1, x1, #1
	str	x1, [x0, #48]
	b	.L1559
.L1561:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x1, x0, #80
	b	.L1546
.L1562:
	ldr	x0, [x1, #56]
	sub	x0, x0, #1
	str	x0, [x1, #56]
.L1563:
	ldr	x0, [x1, #24]
	cbz	w0, .L1565
	sub	x0, x0, #1
	str	x0, [x1, #24]
	b	.L1563
.L1565:
	add	x0, x0, #1
	str	x0, [x1, #24]
	b	.L1526
.L1566:
	mov	x17, x2
	mov	x2, x0
	mov	x0, x17
	add	x2, x2, #1
	str	x2, [x1]
.L1567:
	ldr	x1, [x0]
	sub	x2, x0, #56
	cbz	w1, .L1569
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #56
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	b	.L1567
.L1569:
	mov	x3, x2
	mov	x2, x1
	mov	x1, x0
	mov	x0, x3
	add	x2, x2, #1
	str	x2, [x1]
.L1570:
	ldr	x1, [x0]
	cbz	w1, .L1666
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #56]
	sub	x1, x1, #1
	str	x1, [x0, #56]
	add	x0, x0, #72
.L1572:
	ldr	x1, [x0]
	cbz	w1, .L1577
	add	x0, x0, #40
.L1574:
	ldr	x1, [x0]
	cbz	w1, .L1576
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1574
.L1576:
	add	x0, x0, #32
	b	.L1572
.L1577:
	sub	x0, x0, #72
.L1578:
	ldr	x1, [x0]
	add	x2, x0, #8
	cbz	w1, .L1593
.L1579:
	ldr	x2, [x0, #8]
	cbz	w2, .L1581
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L1579
.L1581:
	sub	x1, x1, #1
	str	x1, [x0]
	add	x1, x0, #56
.L1582:
	ldr	x2, [x1]
	sub	x0, x1, #48
	cbnz	w2, .L1586
.L1583:
	ldr	x1, [x0]
	cbz	w1, .L1585
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #48]
	add	x1, x1, #1
	str	x1, [x0, #48]
	b	.L1583
.L1585:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #80
	b	.L1578
.L1586:
	sub	x2, x2, #1
	str	x2, [x1]
	sub	x2, x1, #56
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
.L1587:
	ldr	x1, [x0]
	sub	x2, x0, #8
	cbz	w1, .L1589
	sub	x3, x0, #8
	ldr	x2, [x3]
	sub	x2, x2, #1
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #24
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1587
.L1589:
	mov	x0, x2
.L1590:
	ldr	x1, [x0]
	cbz	w1, .L1592
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1590
.L1592:
	add	x0, x0, #56
	mov	x1, x0
	b	.L1582
.L1593:
	mov	x1, x0
	mov	x0, x2
	ldr	x2, [x1, #8]
	add	x2, x2, #5
	str	x2, [x1, #8]
.L1594:
	ldr	x1, [x0]
	cbz	w1, .L1599
	sub	x1, x1, #1
	str	x1, [x0]
.L1596:
	ldr	x1, [x0]
	add	x2, x0, #72
	cbz	w1, .L1598
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L1596
.L1598:
	mov	x0, x2
	b	.L1594
.L1599:
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	sub	x0, x0, #8
.L1600:
	ldr	x1, [x0]
	cbz	w1, .L1602
	sub	x0, x0, #72
	b	.L1600
.L1602:
	add	x0, x0, #72
.L1603:
	ldr	x1, [x0]
	cbz	w1, .L1652
	add	x0, x0, #40
.L1605:
	ldr	x1, [x0]
	sub	x2, x0, #40
	cbz	w1, .L1607
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #40
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	b	.L1605
.L1607:
	mov	x17, x2
	mov	x2, x1
	mov	x1, x17
	add	x2, x2, #1
	str	x2, [x0]
.L1608:
	ldr	x2, [x1]
	add	x0, x1, #56
	cbz	w2, .L1624
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #40]
	sub	x2, x2, #1
	str	x2, [x1, #40]
.L1610:
	ldr	x1, [x0]
	cbz	w1, .L1612
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #56
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1610
.L1612:
	sub	x0, x0, #56
.L1613:
	ldr	x1, [x0]
	cbz	w1, .L1623
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #56]
	add	x1, x1, #1
	str	x1, [x0, #56]
	sub	x0, x0, #72
.L1615:
	ldr	x1, [x0]
	cbnz	w1, .L1622
.L1616:
	ldr	x1, [x0, #32]
	cbz	w1, .L1618
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1616
.L1618:
	add	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #72
.L1619:
	ldr	x1, [x0]
	cbz	w1, .L1621
	add	x0, x0, #72
	b	.L1619
.L1621:
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1613
.L1622:
	sub	x0, x0, #72
	b	.L1615
.L1623:
	mov	x1, x0
	b	.L1608
.L1624:
	add	x2, x2, #1
	str	x2, [x1]
.L1625:
	ldr	x1, [x0]
	cbz	w1, .L1627
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #56
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	b	.L1625
.L1627:
	add	x1, x1, #1
	str	x1, [x0]
	sub	x0, x0, #56
.L1628:
	ldr	x1, [x0]
	cbz	w1, .L1645
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #56]
	sub	x1, x1, #1
	str	x1, [x0, #56]
	add	x0, x0, #40
.L1630:
	ldr	x1, [x0]
	sub	x2, x0, #40
	cbz	w1, .L1632
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #40
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1630
.L1632:
	mov	x0, x2
.L1633:
	ldr	x1, [x0]
	cbz	w1, .L1628
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	sub	x0, x0, #72
.L1635:
	ldr	x1, [x0]
	cbnz	w1, .L1644
.L1636:
	ldr	x1, [x0, #24]
	cbz	w1, .L1638
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L1636
.L1638:
	add	x1, x1, #1
	str	x1, [x0, #24]
	add	x0, x0, #72
.L1639:
	ldr	x1, [x0]
	cbnz	w1, .L1643
.L1640:
	ldr	x1, [x0, #8]
	cbz	w1, .L1642
	sub	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1640
.L1642:
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1633
.L1643:
	add	x0, x0, #72
	b	.L1639
.L1644:
	sub	x0, x0, #72
	b	.L1635
.L1645:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
.L1646:
	ldr	x1, [x0]
	cbz	w1, .L1651
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x0, x0, #8
.L1648:
	ldr	x1, [x0]
	cbz	w1, .L1650
	add	x0, x0, #72
	b	.L1648
.L1650:
	sub	x0, x0, #64
	b	.L1646
.L1651:
	add	x0, x0, #64
	b	.L1603
.L1652:
	sub	x0, x0, #72
.L1653:
	ldr	x1, [x0]
	cbnz	w1, .L1665
.L1654:
	ldr	x1, [x0, #32]
	cbz	w1, .L1656
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1654
.L1656:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #5
	str	x1, [x0]
.L1657:
	ldr	x1, [x0]
	cbz	w1, .L1662
	sub	x1, x1, #1
	str	x1, [x0]
.L1659:
	ldr	x1, [x0]
	add	x2, x0, #72
	cbz	w1, .L1661
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L1659
.L1661:
	mov	x0, x2
	b	.L1657
.L1662:
	ldr	x1, [x0, #32]
	sub	x1, x1, #1
	str	x1, [x0, #32]
	sub	x0, x0, #8
.L1663:
	ldr	x1, [x0]
	cbz	w1, .L1570
	sub	x0, x0, #72
	b	.L1663
.L1665:
	sub	x0, x0, #72
	b	.L1653
.L1666:
	add	x1, x0, #24
	b	.L59
.L1667:
	sub	x0, x0, #1
	str	x0, [x19, #8]
	b	.L1459
.L1668:
	sub	x0, x0, #1
	str	x0, [x19]
	b	.L1458
.L1669:
	sub	x1, x1, #1
	sub	x2, x19, #8
	str	x1, [x2]
	b	.L1457
.L1670:
	sub	x1, x1, #1
	sub	x2, x19, #16
	str	x1, [x2]
	b	.L1456
.L1671:
	sub	x1, x1, #1
	sub	x2, x19, #24
	str	x1, [x2]
	b	.L1455
.L1672:
	sub	x0, x0, #1
	str	x0, [x19]
	sub	x0, x19, #56
	ldr	x0, [x0]
	bl	putchar
	b	.L1454
.L1673:
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
.L1674:
	ldr	x1, [x0, #16]
	cbz	w1, .L301
	sub	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1674
.L1676:
	sub	x0, x0, #1
	str	x0, [x1]
	b	.L60
.L1677:
	sub	x0, x1, #32
	ldr	x0, [x0]
	bl	putchar
.L1678:
	ldr	x0, [x19]
	cbz	w0, .L1682
.L1679:
	ldr	x0, [x19, #48]
	cbz	w0, .L1681
	sub	x0, x0, #1
	str	x0, [x19, #48]
	b	.L1679
.L1681:
	add	x19, x19, #72
	b	.L1678
.L1682:
	sub	x0, x19, #72
.L1683:
	ldr	x1, [x0]
	cbz	w1, .L1685
	sub	x0, x0, #72
	b	.L1683
.L1685:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #10
	str	x1, [x0]
.L1686:
	ldr	x1, [x0]
	cbz	w1, .L1691
	sub	x1, x1, #1
	str	x1, [x0]
.L1688:
	ldr	x1, [x0]
	add	x2, x0, #72
	cbz	w1, .L1690
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L1688
.L1690:
	mov	x0, x2
	b	.L1686
.L1691:
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	ldr	x1, [x0, #112]
	add	x1, x1, #1
	str	x1, [x0, #112]
	sub	x0, x0, #8
.L1692:
	ldr	x1, [x0]
	cbz	w1, .L1694
	sub	x0, x0, #72
	b	.L1692
.L1694:
	add	x0, x0, #64
.L1695:
	ldr	x1, [x0]
	cbz	w1, .L1697
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #64
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1695
.L1697:
	sub	x0, x0, #64
.L1698:
	ldr	x1, [x0]
	add	x2, x0, #64
	cbz	w1, .L1719
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #64]
	add	x1, x1, #1
	str	x1, [x0, #64]
.L1700:
	cbz	w1, .L1702
	sub	x1, x1, #1
	str	x1, [x0, #64]
	b	.L1700
.L1702:
	add	x0, x0, #72
.L1703:
	ldr	x1, [x0]
	cbz	w1, .L1705
	add	x0, x0, #72
	b	.L1703
.L1705:
	sub	x0, x0, #72
.L1706:
	ldr	x1, [x0]
	cbz	w1, .L1698
	add	x0, x0, #64
.L1708:
	ldr	x1, [x0]
	sub	x2, x0, #56
	cbz	w1, .L1710
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #56
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1708
.L1710:
	mov	x0, x2
.L1711:
	ldr	x1, [x0]
	cbz	w1, .L1718
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #56]
	add	x1, x1, #1
	str	x1, [x0, #56]
	sub	x0, x0, #8
.L1713:
	ldr	x1, [x0]
	cbnz	w1, .L1717
.L1714:
	ldr	x1, [x0, #64]
	cbz	w1, .L1716
	sub	x1, x1, #1
	str	x1, [x0, #64]
	b	.L1714
.L1716:
	add	x1, x1, #1
	str	x1, [x0, #64]
	add	x0, x0, #80
	b	.L1711
.L1717:
	sub	x0, x0, #72
	b	.L1713
.L1718:
	sub	x0, x0, #80
	b	.L1706
.L1719:
	mov	x0, x2
.L1720:
	ldr	x1, [x0]
	cbz	w1, .L1722
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #64
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1720
.L1722:
	sub	x1, x0, #64
.L1723:
	ldr	x0, [x1]
	add	x2, x1, #64
	cbz	w0, .L1763
	sub	x0, x0, #1
	str	x0, [x1]
	ldr	x0, [x1, #64]
	add	x0, x0, #1
	str	x0, [x1, #64]
	add	x0, x1, #72
.L1725:
	ldr	x1, [x0]
	cbz	w1, .L1733
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #48
.L1727:
	ldr	x1, [x0]
	sub	x2, x0, #40
	cbz	w1, .L1729
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #40
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	b	.L1727
.L1729:
	mov	x0, x2
.L1730:
	ldr	x1, [x0]
	cbz	w1, .L1732
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	b	.L1730
.L1732:
	add	x0, x0, #64
	b	.L1725
.L1733:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #72
.L1734:
	ldr	x1, [x0]
	cbz	w1, .L1739
	add	x0, x0, #48
.L1736:
	ldr	x1, [x0]
	cbz	w1, .L1738
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1736
.L1738:
	sub	x0, x0, #120
	b	.L1734
.L1739:
	add	x0, x0, #72
.L1740:
	ldr	x1, [x0]
	cbz	w1, .L1742
	add	x0, x0, #72
	b	.L1740
.L1742:
	sub	x1, x0, #72
.L1743:
	ldr	x2, [x1]
	add	x0, x1, #64
	cbz	w2, .L1759
.L1744:
	ldr	x3, [x1, #8]
	cbz	w3, .L1746
	sub	x3, x3, #1
	str	x3, [x1, #8]
	b	.L1744
.L1746:
	sub	x2, x2, #1
	str	x2, [x1]
.L1747:
	ldr	x1, [x0]
	cbz	w1, .L1755
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #64
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #56
.L1749:
	ldr	x1, [x0]
	sub	x2, x0, #8
	cbz	w1, .L1751
	sub	x3, x0, #8
	ldr	x2, [x3]
	sub	x2, x2, #1
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #16
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1749
.L1751:
	mov	x0, x2
.L1752:
	ldr	x1, [x0]
	cbz	w1, .L1754
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1752
.L1754:
	add	x0, x0, #64
	b	.L1747
.L1755:
	sub	x0, x0, #56
.L1756:
	ldr	x1, [x0]
	cbz	w1, .L1758
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #56]
	add	x1, x1, #1
	str	x1, [x0, #56]
	b	.L1756
.L1758:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x1, x0, #80
	b	.L1743
.L1759:
	ldr	x0, [x1, #64]
	sub	x0, x0, #1
	str	x0, [x1, #64]
.L1760:
	ldr	x0, [x1, #24]
	cbz	w0, .L1762
	sub	x0, x0, #1
	str	x0, [x1, #24]
	b	.L1760
.L1762:
	add	x0, x0, #1
	str	x0, [x1, #24]
	b	.L1723
.L1763:
	mov	x17, x2
	mov	x2, x0
	mov	x0, x17
	add	x2, x2, #1
	str	x2, [x1]
.L1764:
	ldr	x1, [x0]
	sub	x2, x0, #64
	cbz	w1, .L1766
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #64
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	b	.L1764
.L1766:
	mov	x3, x2
	mov	x2, x1
	mov	x1, x0
	mov	x0, x3
	add	x2, x2, #1
	str	x2, [x1]
.L1767:
	ldr	x1, [x0]
	cbz	w1, .L1863
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #64]
	sub	x1, x1, #1
	str	x1, [x0, #64]
	add	x0, x0, #72
.L1769:
	ldr	x1, [x0]
	cbz	w1, .L1774
	add	x0, x0, #48
.L1771:
	ldr	x1, [x0]
	cbz	w1, .L1773
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1771
.L1773:
	add	x0, x0, #24
	b	.L1769
.L1774:
	sub	x0, x0, #72
.L1775:
	ldr	x1, [x0]
	add	x2, x0, #8
	cbz	w1, .L1790
.L1776:
	ldr	x2, [x0, #8]
	cbz	w2, .L1778
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L1776
.L1778:
	sub	x1, x1, #1
	str	x1, [x0]
	add	x1, x0, #64
.L1779:
	ldr	x2, [x1]
	sub	x0, x1, #56
	cbnz	w2, .L1783
.L1780:
	ldr	x1, [x0]
	cbz	w1, .L1782
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #56]
	add	x1, x1, #1
	str	x1, [x0, #56]
	b	.L1780
.L1782:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #80
	b	.L1775
.L1783:
	sub	x2, x2, #1
	str	x2, [x1]
	sub	x2, x1, #64
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
.L1784:
	ldr	x1, [x0]
	sub	x2, x0, #8
	cbz	w1, .L1786
	sub	x3, x0, #8
	ldr	x2, [x3]
	sub	x2, x2, #1
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #16
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1784
.L1786:
	mov	x0, x2
.L1787:
	ldr	x1, [x0]
	cbz	w1, .L1789
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1787
.L1789:
	add	x0, x0, #64
	mov	x1, x0
	b	.L1779
.L1790:
	mov	x1, x0
	mov	x0, x2
	ldr	x2, [x1, #8]
	add	x2, x2, #5
	str	x2, [x1, #8]
.L1791:
	ldr	x1, [x0]
	cbz	w1, .L1796
	sub	x1, x1, #1
	str	x1, [x0]
.L1793:
	ldr	x1, [x0]
	add	x2, x0, #72
	cbz	w1, .L1795
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L1793
.L1795:
	mov	x0, x2
	b	.L1791
.L1796:
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	ldr	x1, [x0, #256]
	add	x1, x1, #1
	str	x1, [x0, #256]
	add	x0, x0, #208
.L1797:
	ldr	x1, [x0]
	cbz	w1, .L1799
	sub	x0, x0, #72
	b	.L1797
.L1799:
	add	x0, x0, #72
.L1800:
	ldr	x1, [x0]
	cbz	w1, .L1849
	add	x0, x0, #48
.L1802:
	ldr	x1, [x0]
	cbz	w1, .L1804
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #48
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	b	.L1802
.L1804:
	add	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #48
.L1805:
	ldr	x2, [x1]
	add	x0, x1, #64
	cbz	w2, .L1821
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #48]
	sub	x2, x2, #1
	str	x2, [x1, #48]
.L1807:
	ldr	x1, [x0]
	sub	x2, x0, #64
	cbz	w1, .L1809
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #64
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1807
.L1809:
	mov	x0, x2
.L1810:
	ldr	x1, [x0]
	cbz	w1, .L1820
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #64]
	add	x1, x1, #1
	str	x1, [x0, #64]
	sub	x0, x0, #72
.L1812:
	ldr	x1, [x0]
	cbnz	w1, .L1819
.L1813:
	ldr	x1, [x0, #32]
	cbz	w1, .L1815
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1813
.L1815:
	add	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #72
.L1816:
	ldr	x1, [x0]
	cbz	w1, .L1818
	add	x0, x0, #72
	b	.L1816
.L1818:
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1810
.L1819:
	sub	x0, x0, #72
	b	.L1812
.L1820:
	mov	x1, x0
	b	.L1805
.L1821:
	add	x2, x2, #1
	str	x2, [x1]
.L1822:
	ldr	x1, [x0]
	sub	x2, x0, #64
	cbz	w1, .L1824
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #64
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	b	.L1822
.L1824:
	mov	x3, x2
	mov	x2, x1
	mov	x1, x0
	mov	x0, x3
	add	x2, x2, #1
	str	x2, [x1]
.L1825:
	ldr	x1, [x0]
	cbz	w1, .L1842
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #64]
	sub	x1, x1, #1
	str	x1, [x0, #64]
	add	x0, x0, #48
.L1827:
	ldr	x1, [x0]
	sub	x2, x0, #48
	cbz	w1, .L1829
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #48
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1827
.L1829:
	mov	x0, x2
.L1830:
	ldr	x1, [x0]
	cbz	w1, .L1825
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #48]
	add	x1, x1, #1
	str	x1, [x0, #48]
	sub	x0, x0, #72
.L1832:
	ldr	x1, [x0]
	cbnz	w1, .L1841
.L1833:
	ldr	x1, [x0, #24]
	cbz	w1, .L1835
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L1833
.L1835:
	add	x1, x1, #1
	str	x1, [x0, #24]
	add	x0, x0, #72
.L1836:
	ldr	x1, [x0]
	cbnz	w1, .L1840
.L1837:
	ldr	x1, [x0, #8]
	cbz	w1, .L1839
	sub	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1837
.L1839:
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1830
.L1840:
	add	x0, x0, #72
	b	.L1836
.L1841:
	sub	x0, x0, #72
	b	.L1832
.L1842:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
.L1843:
	ldr	x1, [x0]
	cbz	w1, .L1848
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x0, x0, #8
.L1845:
	ldr	x1, [x0]
	cbz	w1, .L1847
	add	x0, x0, #72
	b	.L1845
.L1847:
	sub	x0, x0, #64
	b	.L1843
.L1848:
	add	x0, x0, #64
	b	.L1800
.L1849:
	sub	x0, x0, #72
.L1850:
	ldr	x1, [x0]
	cbnz	w1, .L1862
.L1851:
	ldr	x1, [x0, #32]
	cbz	w1, .L1853
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1851
.L1853:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x2, x1, #4
	str	x2, [x0]
	add	x1, x1, #5
	str	x1, [x0]
.L1854:
	ldr	x1, [x0]
	cbz	w1, .L1859
	sub	x1, x1, #1
	str	x1, [x0]
.L1856:
	ldr	x1, [x0]
	add	x2, x0, #72
	cbz	w1, .L1858
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L1856
.L1858:
	mov	x0, x2
	b	.L1854
.L1859:
	ldr	x1, [x0, #40]
	sub	x1, x1, #1
	str	x1, [x0, #40]
	ldr	x1, [x0, #256]
	sub	x1, x1, #1
	str	x1, [x0, #256]
	add	x0, x0, #208
.L1860:
	ldr	x1, [x0]
	cbz	w1, .L1767
	sub	x0, x0, #72
	b	.L1860
.L1862:
	sub	x0, x0, #72
	b	.L1850
.L1863:
	add	x0, x0, #24
	b	.L33
.L1864:
	sub	x0, x0, #72
	b	.L40
.L1865:
	movz	w0, #0
	ldr	x19, [x29, 4120]
	ldr	x20, [x29, 4112]
	ldp	x29, x30, [sp], 16
	mov	x16, #4112
	add	sp, sp, x16
	ret
.L1866:
	sub	x0, x0, #72
	b	.L17
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
