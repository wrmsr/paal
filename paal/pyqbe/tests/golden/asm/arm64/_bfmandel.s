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
	mov	x1, #0
	add	x0, x29, #16
	bl	memset
	add	x0, x29, #16
	ldr	x0, [x0]
	add	x0, x0, #13
	add	x1, x29, #16
	str	x0, [x1]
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
	cbnz	w1, .L1907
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
	cbz	w1, .L1905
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
	cbnz	w1, .L1904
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
	cbz	w0, .L1712
.L60:
	cbnz	w0, .L1711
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
	sub	x1, x0, #48
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #48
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
	sub	x1, x0, #56
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #56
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
	sub	x1, x0, #56
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #56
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
	cbz	w1, .L116
.L92:
	ldr	x2, [x0]
	mov	x1, x0
	add	x0, x0, #72
	cbnz	w2, .L92
	mov	x0, x1
	add	x1, x2, #1
	str	x1, [x0]
.L95:
	ldr	x1, [x0, #8]
	cbnz	w1, .L115
.L96:
	ldr	x1, [x0, #16]
	cbnz	w1, .L114
.L97:
	ldr	x1, [x0, #24]
	cbnz	w1, .L113
.L98:
	ldr	x1, [x0, #32]
	cbnz	w1, .L112
.L99:
	ldr	x1, [x0, #40]
	cbnz	w1, .L111
.L100:
	ldr	x1, [x0, #48]
	cbnz	w1, .L110
.L101:
	ldr	x1, [x0, #56]
	cbnz	w1, .L109
.L102:
	ldr	x1, [x0, #64]
	cbnz	w1, .L108
.L103:
	ldr	x1, [x0, #72]
	cbnz	w1, .L107
.L104:
	ldr	x1, [x0]
	cbz	w1, .L106
	sub	x0, x0, #72
	b	.L104
.L106:
	add	x0, x0, #72
	ldr	x1, [x0]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L91
.L107:
	sub	x1, x1, #1
	str	x1, [x0, #72]
	b	.L103
.L108:
	sub	x1, x1, #1
	str	x1, [x0, #64]
	b	.L102
.L109:
	sub	x1, x1, #1
	str	x1, [x0, #56]
	b	.L101
.L110:
	sub	x1, x1, #1
	str	x1, [x0, #48]
	b	.L100
.L111:
	sub	x1, x1, #1
	str	x1, [x0, #40]
	b	.L99
.L112:
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L98
.L113:
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L97
.L114:
	sub	x1, x1, #1
	str	x1, [x0, #16]
	b	.L96
.L115:
	sub	x1, x1, #1
	str	x1, [x0, #8]
	b	.L95
.L116:
	add	x1, x1, #1
	str	x1, [x0]
.L117:
	ldr	x1, [x0]
	cbz	w1, .L119
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #72
	b	.L117
.L119:
	sub	x0, x0, #72
.L120:
	ldr	x1, [x0]
	cbz	w1, .L122
	sub	x0, x0, #72
	b	.L120
.L122:
	add	x0, x0, #72
.L123:
	ldr	x1, [x0]
	cbz	w1, .L152
	ldr	x1, [x0, #8]
	sub	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #40
.L125:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L127
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #32
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #32
	str	x1, [x2]
	b	.L125
.L127:
	mov	x0, x2
.L128:
	ldr	x1, [x0]
	cbz	w1, .L141
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	sub	x0, x0, #8
.L130:
	ldr	x1, [x0]
	cbz	w1, .L138
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #16
.L132:
	ldr	x1, [x0]
	sub	x2, x0, #16
	cbz	w1, .L134
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #16
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #16
	str	x1, [x2]
	b	.L132
.L134:
	mov	x0, x2
.L135:
	ldr	x1, [x0]
	cbz	w1, .L137
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	b	.L135
.L137:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #72
	b	.L130
.L138:
	sub	x0, x0, #64
.L139:
	ldr	x1, [x0]
	cbz	w1, .L128
	sub	x0, x0, #72
	b	.L139
.L141:
	add	x0, x0, #72
.L142:
	ldr	x1, [x0]
	cbz	w1, .L144
	add	x0, x0, #72
	b	.L142
.L144:
	sub	x0, x0, #72
.L145:
	ldr	x1, [x0]
	add	x0, x0, #8
	cbz	w1, .L149
.L146:
	ldr	x1, [x0]
	cbz	w1, .L148
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L146
.L148:
	sub	x0, x0, #80
	b	.L145
.L149:
	ldr	x1, [x0]
	cbz	w1, .L151
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L149
.L151:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	add	x0, x0, #56
	b	.L123
.L152:
	sub	x0, x0, #72
.L153:
	ldr	x1, [x0]
	cbz	w1, .L169
.L154:
	ldr	x2, [x0, #8]
	cbz	w2, .L156
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L154
.L156:
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #32
.L157:
	ldr	x1, [x0]
	cbz	w1, .L165
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #24
.L159:
	ldr	x1, [x0]
	sub	x2, x0, #8
	cbz	w1, .L161
	sub	x2, x0, #8
	ldr	x2, [x2]
	sub	x2, x2, #1
	sub	x3, x0, #8
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #48
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L159
.L161:
	mov	x0, x2
.L162:
	ldr	x1, [x0]
	cbz	w1, .L164
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L162
.L164:
	add	x0, x0, #32
	b	.L157
.L165:
	sub	x0, x0, #24
.L166:
	ldr	x1, [x0]
	cbz	w1, .L168
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L166
.L168:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #80
	b	.L153
.L169:
	add	x0, x0, #72
.L170:
	ldr	x1, [x0]
	cbz	w1, .L172
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #72
	b	.L170
.L172:
	sub	x0, x0, #72
.L173:
	ldr	x1, [x0]
	cbz	w1, .L175
	sub	x0, x0, #72
	b	.L173
.L175:
	add	x0, x0, #72
.L176:
	ldr	x1, [x0]
	cbz	w1, .L205
	ldr	x1, [x0, #8]
	sub	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #48
.L178:
	ldr	x1, [x0]
	sub	x2, x0, #40
	cbz	w1, .L180
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #40
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #40
	str	x1, [x2]
	b	.L178
.L180:
	mov	x0, x2
.L181:
	ldr	x1, [x0]
	cbz	w1, .L194
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	sub	x0, x0, #8
.L183:
	ldr	x1, [x0]
	cbz	w1, .L191
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #24
.L185:
	ldr	x1, [x0]
	sub	x2, x0, #24
	cbz	w1, .L187
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #24
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #24
	str	x1, [x2]
	b	.L185
.L187:
	mov	x0, x2
.L188:
	ldr	x1, [x0]
	cbz	w1, .L190
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	b	.L188
.L190:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #72
	b	.L183
.L191:
	sub	x0, x0, #64
.L192:
	ldr	x1, [x0]
	cbz	w1, .L181
	sub	x0, x0, #72
	b	.L192
.L194:
	add	x0, x0, #72
.L195:
	ldr	x1, [x0]
	cbz	w1, .L197
	add	x0, x0, #72
	b	.L195
.L197:
	sub	x0, x0, #72
.L198:
	ldr	x1, [x0]
	add	x0, x0, #16
	cbz	w1, .L202
.L199:
	ldr	x1, [x0]
	cbz	w1, .L201
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L199
.L201:
	sub	x0, x0, #88
	b	.L198
.L202:
	ldr	x1, [x0]
	cbz	w1, .L204
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L202
.L204:
	sub	x2, x0, #16
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	add	x0, x0, #48
	b	.L176
.L205:
	sub	x0, x0, #72
.L206:
	ldr	x1, [x0]
	cbz	w1, .L222
.L207:
	ldr	x2, [x0, #8]
	cbz	w2, .L209
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L207
.L209:
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #32
.L210:
	ldr	x1, [x0]
	cbz	w1, .L218
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #24
.L212:
	ldr	x1, [x0]
	sub	x2, x0, #8
	cbz	w1, .L214
	sub	x2, x0, #8
	ldr	x2, [x2]
	sub	x2, x2, #1
	sub	x3, x0, #8
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #48
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L212
.L214:
	mov	x0, x2
.L215:
	ldr	x1, [x0]
	cbz	w1, .L217
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L215
.L217:
	add	x0, x0, #32
	b	.L210
.L218:
	sub	x0, x0, #24
.L219:
	ldr	x1, [x0]
	cbz	w1, .L221
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L219
.L221:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #80
	b	.L206
.L222:
	add	x0, x0, #72
.L223:
	ldr	x1, [x0]
	cbz	w1, .L228
	add	x0, x0, #32
.L225:
	ldr	x1, [x0]
	cbz	w1, .L227
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #288
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L225
.L227:
	add	x0, x0, #40
	b	.L223
.L228:
	sub	x0, x0, #72
.L229:
	ldr	x1, [x0]
	cbz	w1, .L231
	sub	x0, x0, #72
	b	.L229
.L231:
	add	x0, x0, #72
	ldr	x1, [x0]
	add	x1, x1, #15
	str	x1, [x0]
.L232:
	ldr	x1, [x0]
	cbz	w1, .L239
.L233:
	ldr	x1, [x0]
	cbz	w1, .L235
	add	x0, x0, #72
	b	.L233
.L235:
	sub	x2, x0, #72
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #144
.L236:
	ldr	x1, [x0]
	cbz	w1, .L238
	sub	x0, x0, #72
	b	.L236
.L238:
	add	x0, x0, #72
	ldr	x1, [x0]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L232
.L239:
	add	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #168]
	add	x1, x1, #1
	str	x1, [x0, #168]
	add	x0, x0, #144
.L240:
	ldr	x1, [x0]
	cbz	w1, .L242
	sub	x0, x0, #72
	b	.L240
.L242:
	add	x0, x0, #72
.L243:
	ldr	x1, [x0]
	cbz	w1, .L294
	add	x0, x0, #24
.L245:
	ldr	x1, [x0]
	sub	x2, x0, #24
	cbz	w1, .L247
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #24
	ldr	x1, [x1]
	sub	x1, x1, #1
	sub	x2, x0, #24
	str	x1, [x2]
	b	.L245
.L247:
	mov	x17, x2
	mov	x2, x1
	mov	x1, x17
	add	x2, x2, #1
	str	x2, [x0]
.L249:
	ldr	x2, [x1]
	add	x0, x1, #32
	cbz	w2, .L265
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #24]
	sub	x2, x2, #1
	str	x2, [x1, #24]
.L251:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L253
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #32
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #32
	str	x1, [x2]
	b	.L251
.L253:
	mov	x0, x2
.L254:
	ldr	x1, [x0]
	cbz	w1, .L264
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	sub	x0, x0, #72
.L256:
	ldr	x1, [x0]
	cbnz	w1, .L263
.L257:
	ldr	x1, [x0, #32]
	cbz	w1, .L259
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L257
.L259:
	add	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #72
.L260:
	ldr	x1, [x0]
	cbz	w1, .L262
	add	x0, x0, #72
	b	.L260
.L262:
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L254
.L263:
	sub	x0, x0, #72
	b	.L256
.L264:
	mov	x1, x0
	b	.L249
.L265:
	add	x2, x2, #1
	str	x2, [x1]
.L266:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L268
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #32
	ldr	x1, [x1]
	sub	x1, x1, #1
	sub	x2, x0, #32
	str	x1, [x2]
	b	.L266
.L268:
	mov	x17, x0
	mov	x0, x1
	mov	x1, x17
	mov	x17, x2
	mov	x2, x0
	mov	x0, x17
	add	x2, x2, #1
	str	x2, [x1]
.L270:
	ldr	x1, [x0]
	cbz	w1, .L287
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	sub	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #24
.L272:
	ldr	x1, [x0]
	sub	x2, x0, #24
	cbz	w1, .L274
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #24
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #24
	str	x1, [x2]
	b	.L272
.L274:
	mov	x0, x2
.L275:
	ldr	x1, [x0]
	cbz	w1, .L270
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	sub	x0, x0, #72
.L277:
	ldr	x1, [x0]
	cbnz	w1, .L286
.L278:
	ldr	x1, [x0, #24]
	cbz	w1, .L280
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L278
.L280:
	add	x1, x1, #1
	str	x1, [x0, #24]
	add	x0, x0, #72
.L281:
	ldr	x1, [x0]
	cbnz	w1, .L285
.L282:
	ldr	x1, [x0, #8]
	cbz	w1, .L284
	sub	x1, x1, #1
	str	x1, [x0, #8]
	b	.L282
.L284:
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L275
.L285:
	add	x0, x0, #72
	b	.L281
.L286:
	sub	x0, x0, #72
	b	.L277
.L287:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
.L288:
	ldr	x1, [x0]
	cbz	w1, .L293
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x0, x0, #8
.L290:
	ldr	x1, [x0]
	cbz	w1, .L292
	add	x0, x0, #72
	b	.L290
.L292:
	sub	x0, x0, #64
	b	.L288
.L293:
	add	x0, x0, #64
	b	.L243
.L294:
	sub	x0, x0, #72
.L295:
	ldr	x1, [x0]
	cbz	w1, .L297
	sub	x0, x0, #72
	b	.L295
.L297:
	sub	x0, x0, #56
.L298:
	ldr	x1, [x0]
	cbz	w1, .L300
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	ldr	x1, [x0, #32]
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L298
.L300:
	ldr	x1, [x0, #72]
	add	x2, x1, #19
	str	x2, [x0, #72]
	add	x1, x1, #26
	str	x1, [x0, #72]
	add	x0, x0, #88
.L301:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L303
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #32
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #32
	str	x1, [x2]
	b	.L301
.L303:
	mov	x0, x2
.L304:
	ldr	x1, [x0]
	add	x2, x0, #16
	cbnz	w1, .L1708
.L305:
	ldr	x0, [x2]
	cbz	w0, .L1477
	sub	x1, x2, #56
	ldr	x0, [x1]
	add	x0, x0, #1
	str	x0, [x1]
	sub	x0, x2, #64
.L307:
	ldr	x2, [x0]
	add	x1, x0, #8
	cbz	w2, .L312
	sub	x2, x2, #1
	str	x2, [x0]
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #1
	str	x2, [x3]
	ldr	x2, [x0, #24]
	add	x2, x2, #1
	str	x2, [x0, #24]
.L309:
	ldr	x2, [x0, #8]
	cbz	w2, .L311
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L309
.L311:
	mov	x0, x1
	b	.L307
.L312:
	mov	x0, x1
.L313:
	ldr	x1, [x0]
	cbz	w1, .L318
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x0, x0, #16
.L315:
	ldr	x1, [x0]
	cbz	w1, .L317
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	ldr	x1, [x0, #32]
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L315
.L317:
	add	x0, x0, #24
	b	.L313
.L318:
	add	x0, x0, #104
.L319:
	ldr	x1, [x0]
	cbz	w1, .L327
.L320:
	ldr	x1, [x0, #16]
	cbnz	w1, .L326
.L321:
	ldr	x1, [x0, #24]
	cbnz	w1, .L325
.L322:
	ldr	x1, [x0, #32]
	cbz	w1, .L324
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L322
.L324:
	add	x0, x0, #72
	b	.L319
.L325:
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L321
.L326:
	sub	x1, x1, #1
	str	x1, [x0, #16]
	b	.L320
.L327:
	sub	x0, x0, #72
.L328:
	ldr	x1, [x0]
	cbnz	w1, .L1476
.L329:
	ldr	x1, [x0, #24]
	cbz	w1, .L331
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L329
.L331:
	add	x0, x0, #72
.L332:
	ldr	x1, [x0]
	cbz	w1, .L340
	add	x0, x0, #40
.L334:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L336
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #32
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #32
	str	x1, [x2]
	b	.L334
.L336:
	mov	x0, x2
.L337:
	ldr	x1, [x0]
	cbz	w1, .L339
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L337
.L339:
	add	x0, x0, #64
	b	.L332
.L340:
	sub	x0, x0, #72
.L341:
	ldr	x1, [x0]
	cbz	w1, .L343
	sub	x0, x0, #72
	b	.L341
.L343:
	add	x0, x0, #72
.L344:
	ldr	x1, [x0]
	cbz	w1, .L349
	add	x0, x0, #16
.L346:
	ldr	x1, [x0]
	cbz	w1, .L348
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #72
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L346
.L348:
	add	x0, x0, #56
	b	.L344
.L349:
	sub	x0, x0, #72
.L350:
	ldr	x1, [x0]
	cbz	w1, .L352
	sub	x0, x0, #72
	b	.L350
.L352:
	add	x0, x0, #72
	ldr	x1, [x0]
	add	x1, x1, #15
	str	x1, [x0]
.L353:
	ldr	x1, [x0]
	cbz	w1, .L378
.L354:
	ldr	x2, [x0]
	mov	x1, x0
	add	x0, x0, #72
	cbnz	w2, .L354
	mov	x0, x1
	add	x1, x2, #1
	str	x1, [x0]
.L357:
	ldr	x1, [x0, #8]
	cbnz	w1, .L377
.L358:
	ldr	x1, [x0, #16]
	cbnz	w1, .L376
.L359:
	ldr	x1, [x0, #24]
	cbnz	w1, .L375
.L360:
	ldr	x1, [x0, #32]
	cbnz	w1, .L374
.L361:
	ldr	x1, [x0, #40]
	cbnz	w1, .L373
.L362:
	ldr	x1, [x0, #48]
	cbnz	w1, .L372
.L363:
	ldr	x1, [x0, #56]
	cbnz	w1, .L371
.L364:
	ldr	x1, [x0, #64]
	cbnz	w1, .L370
.L365:
	ldr	x1, [x0, #72]
	cbnz	w1, .L369
.L366:
	ldr	x1, [x0]
	cbz	w1, .L368
	sub	x0, x0, #72
	b	.L366
.L368:
	add	x0, x0, #72
	ldr	x1, [x0]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L353
.L369:
	sub	x1, x1, #1
	str	x1, [x0, #72]
	b	.L365
.L370:
	sub	x1, x1, #1
	str	x1, [x0, #64]
	b	.L364
.L371:
	sub	x1, x1, #1
	str	x1, [x0, #56]
	b	.L363
.L372:
	sub	x1, x1, #1
	str	x1, [x0, #48]
	b	.L362
.L373:
	sub	x1, x1, #1
	str	x1, [x0, #40]
	b	.L361
.L374:
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L360
.L375:
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L359
.L376:
	sub	x1, x1, #1
	str	x1, [x0, #16]
	b	.L358
.L377:
	sub	x1, x1, #1
	str	x1, [x0, #8]
	b	.L357
.L378:
	add	x1, x1, #1
	str	x1, [x0]
.L379:
	ldr	x1, [x0]
	cbz	w1, .L381
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #72
	b	.L379
.L381:
	sub	x0, x0, #72
.L382:
	ldr	x1, [x0]
	cbz	w1, .L384
	sub	x0, x0, #72
	b	.L382
.L384:
	add	x0, x0, #72
.L385:
	ldr	x1, [x0]
	cbz	w1, .L414
	ldr	x1, [x0, #8]
	sub	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #48
.L387:
	ldr	x1, [x0]
	sub	x2, x0, #40
	cbz	w1, .L389
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #40
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #40
	str	x1, [x2]
	b	.L387
.L389:
	mov	x0, x2
.L390:
	ldr	x1, [x0]
	cbz	w1, .L403
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	sub	x0, x0, #8
.L392:
	ldr	x1, [x0]
	cbz	w1, .L400
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #16
.L394:
	ldr	x1, [x0]
	cbz	w1, .L396
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #16
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L394
.L396:
	sub	x0, x0, #16
.L397:
	ldr	x1, [x0]
	cbz	w1, .L399
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L397
.L399:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #72
	b	.L392
.L400:
	sub	x0, x0, #64
.L401:
	ldr	x1, [x0]
	cbz	w1, .L390
	sub	x0, x0, #72
	b	.L401
.L403:
	add	x0, x0, #72
.L404:
	ldr	x1, [x0]
	cbz	w1, .L406
	add	x0, x0, #72
	b	.L404
.L406:
	sub	x0, x0, #72
.L407:
	ldr	x1, [x0]
	add	x0, x0, #8
	cbz	w1, .L411
.L408:
	ldr	x1, [x0]
	cbz	w1, .L410
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L408
.L410:
	sub	x0, x0, #80
	b	.L407
.L411:
	ldr	x1, [x0]
	cbz	w1, .L413
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L411
.L413:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	add	x0, x0, #56
	b	.L385
.L414:
	sub	x0, x0, #72
.L415:
	ldr	x1, [x0]
	cbz	w1, .L431
.L416:
	ldr	x2, [x0, #8]
	cbz	w2, .L418
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L416
.L418:
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #24
.L419:
	ldr	x1, [x0]
	cbz	w1, .L427
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #24
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #16
.L421:
	ldr	x1, [x0]
	sub	x2, x0, #8
	cbz	w1, .L423
	sub	x2, x0, #8
	ldr	x2, [x2]
	sub	x2, x2, #1
	sub	x3, x0, #8
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #56
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L421
.L423:
	mov	x0, x2
.L424:
	ldr	x1, [x0]
	cbz	w1, .L426
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L424
.L426:
	add	x0, x0, #24
	b	.L419
.L427:
	sub	x0, x0, #16
.L428:
	ldr	x1, [x0]
	cbz	w1, .L430
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L428
.L430:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #80
	b	.L415
.L431:
	add	x0, x0, #72
.L432:
	ldr	x1, [x0]
	cbz	w1, .L440
	add	x0, x0, #48
.L434:
	ldr	x1, [x0]
	cbz	w1, .L436
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #40
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L434
.L436:
	sub	x0, x0, #40
.L437:
	ldr	x1, [x0]
	cbz	w1, .L439
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L437
.L439:
	add	x0, x0, #64
	b	.L432
.L440:
	sub	x0, x0, #72
.L441:
	ldr	x1, [x0]
	cbz	w1, .L443
	sub	x0, x0, #72
	b	.L441
.L443:
	add	x0, x0, #72
.L444:
	ldr	x1, [x0]
	cbz	w1, .L446
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #72
	b	.L444
.L446:
	sub	x0, x0, #72
.L447:
	ldr	x1, [x0]
	cbz	w1, .L449
	sub	x0, x0, #72
	b	.L447
.L449:
	add	x0, x0, #72
.L450:
	ldr	x1, [x0]
	cbz	w1, .L479
	ldr	x1, [x0, #8]
	sub	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #48
.L452:
	ldr	x1, [x0]
	sub	x2, x0, #40
	cbz	w1, .L454
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #40
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #40
	str	x1, [x2]
	b	.L452
.L454:
	mov	x0, x2
.L455:
	ldr	x1, [x0]
	cbz	w1, .L468
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	sub	x0, x0, #8
.L457:
	ldr	x1, [x0]
	cbz	w1, .L465
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #16
.L459:
	ldr	x1, [x0]
	sub	x2, x0, #16
	cbz	w1, .L461
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #16
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #16
	str	x1, [x2]
	b	.L459
.L461:
	mov	x0, x2
.L462:
	ldr	x1, [x0]
	cbz	w1, .L464
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	b	.L462
.L464:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #72
	b	.L457
.L465:
	sub	x0, x0, #64
.L466:
	ldr	x1, [x0]
	cbz	w1, .L455
	sub	x0, x0, #72
	b	.L466
.L468:
	add	x0, x0, #72
.L469:
	ldr	x1, [x0]
	cbz	w1, .L471
	add	x0, x0, #72
	b	.L469
.L471:
	sub	x0, x0, #72
.L472:
	ldr	x1, [x0]
	add	x0, x0, #8
	cbz	w1, .L476
.L473:
	ldr	x1, [x0]
	cbz	w1, .L475
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L473
.L475:
	sub	x0, x0, #80
	b	.L472
.L476:
	ldr	x1, [x0]
	cbz	w1, .L478
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L476
.L478:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	add	x0, x0, #56
	b	.L450
.L479:
	sub	x0, x0, #72
.L480:
	ldr	x1, [x0]
	cbz	w1, .L496
.L481:
	ldr	x2, [x0, #8]
	cbz	w2, .L483
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L481
.L483:
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #32
.L484:
	ldr	x1, [x0]
	cbz	w1, .L492
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #24
.L486:
	ldr	x1, [x0]
	sub	x2, x0, #8
	cbz	w1, .L488
	sub	x2, x0, #8
	ldr	x2, [x2]
	sub	x2, x2, #1
	sub	x3, x0, #8
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #48
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L486
.L488:
	mov	x0, x2
.L489:
	ldr	x1, [x0]
	cbz	w1, .L491
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L489
.L491:
	add	x0, x0, #32
	b	.L484
.L492:
	sub	x0, x0, #24
.L493:
	ldr	x1, [x0]
	cbz	w1, .L495
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L493
.L495:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #80
	b	.L480
.L496:
	add	x0, x0, #72
.L497:
	ldr	x1, [x0]
	cbz	w1, .L502
	add	x0, x0, #32
.L499:
	ldr	x1, [x0]
	cbz	w1, .L501
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #288
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L499
.L501:
	add	x0, x0, #40
	b	.L497
.L502:
	sub	x0, x0, #72
.L503:
	ldr	x1, [x0]
	cbz	w1, .L505
	sub	x0, x0, #72
	b	.L503
.L505:
	add	x0, x0, #72
.L506:
	ldr	x1, [x0]
	cbz	w1, .L511
	add	x0, x0, #24
.L508:
	ldr	x1, [x0]
	cbz	w1, .L510
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #288
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L508
.L510:
	add	x0, x0, #48
	b	.L506
.L511:
	sub	x0, x0, #72
.L512:
	ldr	x1, [x0]
	cbz	w1, .L514
	sub	x0, x0, #72
	b	.L512
.L514:
	add	x0, x0, #72
	ldr	x1, [x0]
	add	x2, x1, #8
	str	x2, [x0]
	add	x1, x1, #15
	str	x1, [x0]
.L515:
	ldr	x1, [x0]
	cbz	w1, .L522
.L516:
	ldr	x1, [x0]
	cbz	w1, .L518
	add	x0, x0, #72
	b	.L516
.L518:
	sub	x2, x0, #72
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #144
.L519:
	ldr	x1, [x0]
	cbz	w1, .L521
	sub	x0, x0, #72
	b	.L519
.L521:
	add	x0, x0, #72
	ldr	x1, [x0]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L515
.L522:
	add	x1, x1, #1
	str	x1, [x0]
.L523:
	ldr	x1, [x0]
	cbz	w1, .L531
	add	x0, x0, #64
.L525:
	ldr	x1, [x0]
	sub	x2, x0, #56
	cbz	w1, .L527
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #56
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #56
	str	x1, [x2]
	b	.L525
.L527:
	mov	x0, x2
.L528:
	ldr	x1, [x0]
	cbz	w1, .L530
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #56]
	add	x1, x1, #1
	str	x1, [x0, #56]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L528
.L530:
	add	x0, x0, #64
	b	.L523
.L531:
	sub	x0, x0, #72
.L532:
	ldr	x1, [x0]
	cbz	w1, .L534
	sub	x0, x0, #72
	b	.L532
.L534:
	add	x0, x0, #72
.L535:
	ldr	x1, [x0]
	cbz	w1, .L539
.L536:
	ldr	x1, [x0, #48]
	cbz	w1, .L538
	sub	x1, x1, #1
	str	x1, [x0, #48]
	b	.L536
.L538:
	add	x0, x0, #72
	b	.L535
.L539:
	sub	x0, x0, #72
.L540:
	ldr	x1, [x0]
	cbz	w1, .L542
	sub	x0, x0, #72
	b	.L540
.L542:
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #40
.L543:
	ldr	x1, [x0]
	cbz	w1, .L545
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
	b	.L543
.L545:
	add	x0, x0, #8
.L546:
	ldr	x1, [x0]
	cbz	w1, .L554
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x0, x0, #48
.L548:
	ldr	x1, [x0]
	add	x2, x0, #40
	cbz	w1, .L550
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	ldr	x1, [x0, #32]
	add	x1, x1, #2
	str	x1, [x0, #32]
	b	.L548
.L550:
	mov	x0, x2
.L551:
	ldr	x1, [x0]
	cbz	w1, .L553
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #40
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L551
.L553:
	sub	x3, x0, #8
	ldr	x2, [x3]
	sub	x2, x2, #1
	str	x2, [x3]
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
	b	.L546
.L554:
	sub	x0, x0, #8
.L555:
	ldr	x1, [x0]
	cbz	w1, .L557
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L555
.L557:
	sub	x0, x0, #40
.L558:
	ldr	x1, [x0]
	cbnz	w1, .L1475
.L559:
	ldr	x2, [x0, #48]
	cbz	w2, .L561
	sub	x2, x2, #1
	str	x2, [x0, #48]
	b	.L559
.L561:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #32
.L562:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L564
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #32
	ldr	x1, [x1]
	sub	x1, x1, #1
	sub	x2, x0, #32
	str	x1, [x2]
	b	.L562
.L564:
	mov	x17, x0
	mov	x0, x1
	mov	x1, x17
	mov	x17, x2
	mov	x2, x0
	mov	x0, x17
	add	x2, x2, #1
	str	x2, [x1]
.L566:
	ldr	x1, [x0]
	add	x2, x0, #32
	cbz	w1, .L700
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	sub	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #72
.L568:
	ldr	x1, [x0]
	cbz	w1, .L619
	add	x0, x0, #16
.L570:
	ldr	x1, [x0]
	sub	x2, x0, #16
	cbz	w1, .L572
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #16
	ldr	x1, [x1]
	sub	x1, x1, #1
	sub	x2, x0, #16
	str	x1, [x2]
	b	.L570
.L572:
	mov	x17, x2
	mov	x2, x1
	mov	x1, x17
	add	x2, x2, #1
	str	x2, [x0]
.L574:
	ldr	x2, [x1]
	add	x0, x1, #24
	cbz	w2, .L590
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #16]
	sub	x2, x2, #1
	str	x2, [x1, #16]
.L576:
	ldr	x1, [x0]
	sub	x2, x0, #24
	cbz	w1, .L578
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #24
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #24
	str	x1, [x2]
	b	.L576
.L578:
	mov	x0, x2
.L579:
	ldr	x1, [x0]
	cbz	w1, .L589
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	sub	x0, x0, #72
.L581:
	ldr	x1, [x0]
	cbnz	w1, .L588
.L582:
	ldr	x1, [x0, #24]
	cbz	w1, .L584
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L582
.L584:
	add	x1, x1, #1
	str	x1, [x0, #24]
	add	x0, x0, #72
.L585:
	ldr	x1, [x0]
	cbz	w1, .L587
	add	x0, x0, #72
	b	.L585
.L587:
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L579
.L588:
	sub	x0, x0, #72
	b	.L581
.L589:
	mov	x1, x0
	b	.L574
.L590:
	add	x2, x2, #1
	str	x2, [x1]
.L591:
	ldr	x1, [x0]
	sub	x2, x0, #24
	cbz	w1, .L593
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #24
	ldr	x1, [x1]
	sub	x1, x1, #1
	sub	x2, x0, #24
	str	x1, [x2]
	b	.L591
.L593:
	mov	x17, x0
	mov	x0, x1
	mov	x1, x17
	mov	x17, x2
	mov	x2, x0
	mov	x0, x17
	add	x2, x2, #1
	str	x2, [x1]
.L595:
	ldr	x1, [x0]
	cbz	w1, .L612
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	sub	x1, x1, #1
	str	x1, [x0, #24]
	add	x0, x0, #16
.L597:
	ldr	x1, [x0]
	sub	x2, x0, #16
	cbz	w1, .L599
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #16
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #16
	str	x1, [x2]
	b	.L597
.L599:
	mov	x0, x2
.L600:
	ldr	x1, [x0]
	cbz	w1, .L595
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	sub	x0, x0, #72
.L602:
	ldr	x1, [x0]
	cbnz	w1, .L611
.L603:
	ldr	x1, [x0, #32]
	cbz	w1, .L605
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L603
.L605:
	add	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #72
.L606:
	ldr	x1, [x0]
	cbnz	w1, .L610
.L607:
	ldr	x1, [x0, #8]
	cbz	w1, .L609
	sub	x1, x1, #1
	str	x1, [x0, #8]
	b	.L607
.L609:
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L600
.L610:
	add	x0, x0, #72
	b	.L606
.L611:
	sub	x0, x0, #72
	b	.L602
.L612:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
.L613:
	ldr	x1, [x0]
	cbz	w1, .L618
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x0, x0, #8
.L615:
	ldr	x1, [x0]
	cbz	w1, .L617
	add	x0, x0, #72
	b	.L615
.L617:
	sub	x0, x0, #64
	b	.L613
.L618:
	add	x0, x0, #64
	b	.L568
.L619:
	sub	x0, x0, #72
.L620:
	ldr	x1, [x0]
	cbz	w1, .L622
	sub	x0, x0, #72
	b	.L620
.L622:
	add	x0, x0, #32
.L623:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L625
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #32
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #32
	str	x1, [x2]
	b	.L623
.L625:
	mov	x0, x2
.L626:
	ldr	x1, [x0]
	cbz	w1, .L661
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #72
.L628:
	ldr	x1, [x0]
	cbz	w1, .L636
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #24
.L630:
	ldr	x1, [x0]
	sub	x2, x0, #16
	cbz	w1, .L632
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #16
	ldr	x1, [x1]
	sub	x1, x1, #1
	sub	x2, x0, #16
	str	x1, [x2]
	b	.L630
.L632:
	mov	x0, x2
.L633:
	ldr	x1, [x0]
	cbz	w1, .L635
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L633
.L635:
	add	x0, x0, #64
	b	.L628
.L636:
	sub	x2, x0, #64
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #72
.L637:
	ldr	x1, [x0]
	cbnz	w1, .L640
.L638:
	ldr	x1, [x0, #32]
	cbz	w1, .L626
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L638
.L640:
	add	x0, x0, #8
.L641:
	ldr	x2, [x0]
	add	x1, x0, #8
	cbnz	w2, .L651
.L642:
	ldr	x2, [x1]
	add	x0, x1, #8
	cbnz	w2, .L646
.L643:
	ldr	x1, [x0]
	cbz	w1, .L645
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L643
.L645:
	sub	x0, x0, #96
	b	.L637
.L646:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #32]
	add	x2, x2, #1
	str	x2, [x1, #32]
.L647:
	ldr	x1, [x0]
	cbz	w1, .L649
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	sub	x1, x1, #1
	str	x1, [x0, #24]
	sub	x2, x0, #88
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L647
.L649:
	sub	x0, x0, #8
	mov	x1, x0
	b	.L642
.L651:
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x0, #40]
	add	x2, x2, #1
	str	x2, [x0, #40]
.L652:
	ldr	x2, [x1]
	add	x0, x1, #8
	cbnz	w2, .L656
.L653:
	ldr	x1, [x0]
	cbz	w1, .L655
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	sub	x1, x1, #1
	str	x1, [x0, #24]
	sub	x2, x0, #88
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L653
.L655:
	sub	x0, x0, #16
	b	.L641
.L656:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #32]
	sub	x2, x2, #1
	str	x2, [x1, #32]
	sub	x2, x1, #80
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
.L657:
	ldr	x1, [x0]
	cbz	w1, .L659
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L657
.L659:
	sub	x0, x0, #8
	mov	x1, x0
	b	.L652
.L661:
	add	x0, x0, #24
.L662:
	ldr	x1, [x0]
	sub	x2, x0, #24
	cbz	w1, .L664
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #24
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #24
	str	x1, [x2]
	b	.L662
.L664:
	mov	x0, x2
.L665:
	ldr	x1, [x0]
	cbz	w1, .L566
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	add	x0, x0, #72
.L667:
	ldr	x1, [x0]
	cbz	w1, .L675
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #16
.L669:
	ldr	x1, [x0]
	sub	x2, x0, #8
	cbz	w1, .L671
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #8
	ldr	x1, [x1]
	sub	x1, x1, #1
	sub	x2, x0, #8
	str	x1, [x2]
	b	.L669
.L671:
	mov	x0, x2
.L672:
	ldr	x1, [x0]
	cbz	w1, .L674
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L672
.L674:
	add	x0, x0, #64
	b	.L667
.L675:
	sub	x2, x0, #64
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #72
.L676:
	ldr	x1, [x0]
	cbz	w1, .L699
	add	x1, x0, #8
.L678:
	ldr	x2, [x1]
	add	x0, x1, #16
	cbnz	w2, .L688
.L679:
	ldr	x1, [x0]
	cbz	w1, .L684
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	sub	x0, x0, #8
.L681:
	ldr	x1, [x0]
	cbz	w1, .L683
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	sub	x1, x1, #1
	str	x1, [x0, #32]
	sub	x2, x0, #80
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L681
.L683:
	add	x0, x0, #8
	b	.L679
.L684:
	sub	x0, x0, #8
.L685:
	ldr	x1, [x0]
	cbz	w1, .L687
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	b	.L685
.L687:
	sub	x0, x0, #88
	b	.L676
.L688:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #40]
	add	x2, x2, #1
	str	x2, [x1, #40]
.L689:
	ldr	x1, [x0]
	cbz	w1, .L694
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
.L691:
	ldr	x1, [x0]
	cbz	w1, .L693
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	b	.L691
.L693:
	add	x0, x0, #8
	b	.L689
.L694:
	sub	x0, x0, #8
.L695:
	ldr	x1, [x0]
	cbz	w1, .L697
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	sub	x1, x1, #1
	str	x1, [x0, #32]
	sub	x2, x0, #80
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L695
.L697:
	sub	x0, x0, #8
	mov	x1, x0
	b	.L678
.L699:
	ldr	x1, [x0, #48]
	add	x1, x1, #1
	str	x1, [x0, #48]
	b	.L665
.L700:
	mov	x0, x2
.L701:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L703
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #32
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #32
	str	x1, [x2]
	b	.L701
.L703:
	mov	x1, x2
.L704:
	ldr	x2, [x1]
	add	x0, x1, #72
	cbz	w2, .L732
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #32]
	add	x2, x2, #1
	str	x2, [x1, #32]
.L706:
	ldr	x1, [x0]
	cbz	w1, .L708
	add	x0, x0, #72
	b	.L706
.L708:
	sub	x0, x0, #72
.L709:
	ldr	x1, [x0]
	cbz	w1, .L731
	add	x0, x0, #8
.L711:
	ldr	x2, [x0]
	add	x1, x0, #8
	cbnz	w2, .L721
.L712:
	ldr	x2, [x1]
	add	x0, x1, #8
	cbnz	w2, .L716
.L713:
	ldr	x1, [x0]
	cbz	w1, .L715
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L713
.L715:
	sub	x0, x0, #96
	b	.L709
.L716:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #32]
	add	x2, x2, #1
	str	x2, [x1, #32]
.L717:
	ldr	x1, [x0]
	cbz	w1, .L719
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	sub	x1, x1, #1
	str	x1, [x0, #24]
	sub	x2, x0, #88
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L717
.L719:
	sub	x0, x0, #8
	mov	x1, x0
	b	.L712
.L721:
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x0, #40]
	add	x2, x2, #1
	str	x2, [x0, #40]
.L722:
	ldr	x2, [x1]
	add	x0, x1, #8
	cbnz	w2, .L726
.L723:
	ldr	x1, [x0]
	cbz	w1, .L725
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	sub	x1, x1, #1
	str	x1, [x0, #24]
	sub	x2, x0, #88
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L723
.L725:
	sub	x0, x0, #16
	b	.L711
.L726:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #32]
	sub	x2, x2, #1
	str	x2, [x1, #32]
	sub	x2, x1, #80
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
.L727:
	ldr	x1, [x0]
	cbz	w1, .L729
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L727
.L729:
	sub	x0, x0, #8
	mov	x1, x0
	b	.L722
.L731:
	mov	x1, x0
	b	.L704
.L732:
	mov	x17, x0
	mov	x0, x1
	mov	x1, x17
.L733:
	ldr	x2, [x0, #8]
	cbnz	w2, .L1474
.L734:
	ldr	x2, [x0, #24]
	cbnz	w2, .L1473
.L735:
	ldr	x2, [x0, #32]
	cbz	w2, .L737
	sub	x2, x2, #1
	str	x2, [x0, #32]
	b	.L735
.L737:
	mov	x0, x1
.L738:
	ldr	x1, [x0]
	cbz	w1, .L744
.L739:
	ldr	x1, [x0, #16]
	cbnz	w1, .L743
.L740:
	ldr	x1, [x0, #24]
	cbz	w1, .L742
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L740
.L742:
	add	x0, x0, #72
	b	.L738
.L743:
	sub	x1, x1, #1
	str	x1, [x0, #16]
	b	.L739
.L744:
	sub	x0, x0, #72
.L745:
	ldr	x1, [x0]
	cbz	w1, .L747
	sub	x0, x0, #72
	b	.L745
.L747:
	add	x0, x0, #72
.L748:
	ldr	x1, [x0]
	cbz	w1, .L756
	add	x0, x0, #40
.L750:
	ldr	x1, [x0]
	cbz	w1, .L752
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L750
.L752:
	sub	x0, x0, #32
.L753:
	ldr	x1, [x0]
	cbz	w1, .L755
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L753
.L755:
	add	x0, x0, #64
	b	.L748
.L756:
	sub	x0, x0, #72
.L757:
	ldr	x1, [x0]
	cbz	w1, .L759
	sub	x0, x0, #72
	b	.L757
.L759:
	add	x0, x0, #72
	ldr	x1, [x0]
	add	x1, x1, #15
	str	x1, [x0]
.L760:
	ldr	x1, [x0]
	cbz	w1, .L785
.L761:
	ldr	x2, [x0]
	mov	x1, x0
	add	x0, x0, #72
	cbnz	w2, .L761
	mov	x0, x1
	add	x1, x2, #1
	str	x1, [x0]
.L764:
	ldr	x1, [x0, #8]
	cbnz	w1, .L784
.L765:
	ldr	x1, [x0, #16]
	cbnz	w1, .L783
.L766:
	ldr	x1, [x0, #24]
	cbnz	w1, .L782
.L767:
	ldr	x1, [x0, #32]
	cbnz	w1, .L781
.L768:
	ldr	x1, [x0, #40]
	cbnz	w1, .L780
.L769:
	ldr	x1, [x0, #48]
	cbnz	w1, .L779
.L770:
	ldr	x1, [x0, #56]
	cbnz	w1, .L778
.L771:
	ldr	x1, [x0, #64]
	cbnz	w1, .L777
.L772:
	ldr	x1, [x0, #72]
	cbnz	w1, .L776
.L773:
	ldr	x1, [x0]
	cbz	w1, .L775
	sub	x0, x0, #72
	b	.L773
.L775:
	add	x0, x0, #72
	ldr	x1, [x0]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L760
.L776:
	sub	x1, x1, #1
	str	x1, [x0, #72]
	b	.L772
.L777:
	sub	x1, x1, #1
	str	x1, [x0, #64]
	b	.L771
.L778:
	sub	x1, x1, #1
	str	x1, [x0, #56]
	b	.L770
.L779:
	sub	x1, x1, #1
	str	x1, [x0, #48]
	b	.L769
.L780:
	sub	x1, x1, #1
	str	x1, [x0, #40]
	b	.L768
.L781:
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L767
.L782:
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L766
.L783:
	sub	x1, x1, #1
	str	x1, [x0, #16]
	b	.L765
.L784:
	sub	x1, x1, #1
	str	x1, [x0, #8]
	b	.L764
.L785:
	add	x1, x1, #1
	str	x1, [x0]
.L786:
	ldr	x1, [x0]
	cbz	w1, .L788
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #72
	b	.L786
.L788:
	sub	x0, x0, #72
.L789:
	ldr	x1, [x0]
	cbz	w1, .L791
	sub	x0, x0, #72
	b	.L789
.L791:
	add	x0, x0, #72
.L792:
	ldr	x1, [x0]
	cbz	w1, .L821
	ldr	x1, [x0, #8]
	sub	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #40
.L794:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L796
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #32
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #32
	str	x1, [x2]
	b	.L794
.L796:
	mov	x0, x2
.L797:
	ldr	x1, [x0]
	cbz	w1, .L810
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	sub	x0, x0, #8
.L799:
	ldr	x1, [x0]
	cbz	w1, .L807
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #16
.L801:
	ldr	x1, [x0]
	sub	x2, x0, #16
	cbz	w1, .L803
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #16
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #16
	str	x1, [x2]
	b	.L801
.L803:
	mov	x0, x2
.L804:
	ldr	x1, [x0]
	cbz	w1, .L806
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L804
.L806:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #72
	b	.L799
.L807:
	sub	x0, x0, #64
.L808:
	ldr	x1, [x0]
	cbz	w1, .L797
	sub	x0, x0, #72
	b	.L808
.L810:
	add	x0, x0, #72
.L811:
	ldr	x1, [x0]
	cbz	w1, .L813
	add	x0, x0, #72
	b	.L811
.L813:
	sub	x0, x0, #72
.L814:
	ldr	x1, [x0]
	add	x0, x0, #8
	cbz	w1, .L818
.L815:
	ldr	x1, [x0]
	cbz	w1, .L817
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L815
.L817:
	sub	x0, x0, #80
	b	.L814
.L818:
	ldr	x1, [x0]
	cbz	w1, .L820
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L818
.L820:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	add	x0, x0, #56
	b	.L792
.L821:
	sub	x0, x0, #72
.L822:
	ldr	x1, [x0]
	cbz	w1, .L838
.L823:
	ldr	x2, [x0, #8]
	cbz	w2, .L825
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L823
.L825:
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #24
.L826:
	ldr	x1, [x0]
	cbz	w1, .L834
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #24
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #16
.L828:
	ldr	x1, [x0]
	sub	x2, x0, #8
	cbz	w1, .L830
	sub	x2, x0, #8
	ldr	x2, [x2]
	sub	x2, x2, #1
	sub	x3, x0, #8
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #56
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L828
.L830:
	mov	x0, x2
.L831:
	ldr	x1, [x0]
	cbz	w1, .L833
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L831
.L833:
	add	x0, x0, #24
	b	.L826
.L834:
	sub	x0, x0, #16
.L835:
	ldr	x1, [x0]
	cbz	w1, .L837
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L835
.L837:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #80
	b	.L822
.L838:
	add	x0, x0, #72
.L839:
	ldr	x1, [x0]
	cbz	w1, .L844
	add	x0, x0, #24
.L841:
	ldr	x1, [x0]
	cbz	w1, .L843
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #288
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L841
.L843:
	add	x0, x0, #48
	b	.L839
.L844:
	sub	x0, x0, #72
.L845:
	ldr	x1, [x0]
	cbnz	w1, .L1472
.L846:
	ldr	x1, [x0, #40]
	cbz	w1, .L848
	sub	x1, x1, #1
	str	x1, [x0, #40]
	b	.L846
.L848:
	add	x0, x0, #72
	ldr	x1, [x0]
	add	x1, x1, #15
	str	x1, [x0]
.L849:
	ldr	x1, [x0]
	cbz	w1, .L856
.L850:
	ldr	x1, [x0]
	cbz	w1, .L852
	add	x0, x0, #72
	b	.L850
.L852:
	sub	x2, x0, #72
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #144
.L853:
	ldr	x1, [x0]
	cbz	w1, .L855
	sub	x0, x0, #72
	b	.L853
.L855:
	add	x0, x0, #72
	ldr	x1, [x0]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L849
.L856:
	add	x1, x1, #1
	str	x1, [x0]
.L857:
	ldr	x1, [x0]
	cbz	w1, .L908
	add	x0, x0, #24
.L859:
	ldr	x1, [x0]
	sub	x2, x0, #24
	cbz	w1, .L861
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #24
	ldr	x1, [x1]
	sub	x1, x1, #1
	sub	x2, x0, #24
	str	x1, [x2]
	b	.L859
.L861:
	mov	x17, x2
	mov	x2, x1
	mov	x1, x17
	add	x2, x2, #1
	str	x2, [x0]
.L863:
	ldr	x2, [x1]
	add	x0, x1, #32
	cbz	w2, .L879
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #24]
	sub	x2, x2, #1
	str	x2, [x1, #24]
.L865:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L867
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #32
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #32
	str	x1, [x2]
	b	.L865
.L867:
	mov	x0, x2
.L868:
	ldr	x1, [x0]
	cbz	w1, .L878
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	sub	x0, x0, #72
.L870:
	ldr	x1, [x0]
	cbnz	w1, .L877
.L871:
	ldr	x1, [x0, #32]
	cbz	w1, .L873
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L871
.L873:
	add	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #72
.L874:
	ldr	x1, [x0]
	cbz	w1, .L876
	add	x0, x0, #72
	b	.L874
.L876:
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L868
.L877:
	sub	x0, x0, #72
	b	.L870
.L878:
	mov	x1, x0
	b	.L863
.L879:
	add	x2, x2, #1
	str	x2, [x1]
.L880:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L882
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #32
	ldr	x1, [x1]
	sub	x1, x1, #1
	sub	x2, x0, #32
	str	x1, [x2]
	b	.L880
.L882:
	mov	x17, x0
	mov	x0, x1
	mov	x1, x17
	mov	x17, x2
	mov	x2, x0
	mov	x0, x17
	add	x2, x2, #1
	str	x2, [x1]
.L884:
	ldr	x1, [x0]
	cbz	w1, .L901
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	sub	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #24
.L886:
	ldr	x1, [x0]
	sub	x2, x0, #24
	cbz	w1, .L888
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #24
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #24
	str	x1, [x2]
	b	.L886
.L888:
	mov	x0, x2
.L889:
	ldr	x1, [x0]
	cbz	w1, .L884
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	sub	x0, x0, #72
.L891:
	ldr	x1, [x0]
	cbnz	w1, .L900
.L892:
	ldr	x1, [x0, #24]
	cbz	w1, .L894
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L892
.L894:
	add	x1, x1, #1
	str	x1, [x0, #24]
	add	x0, x0, #72
.L895:
	ldr	x1, [x0]
	cbnz	w1, .L899
.L896:
	ldr	x1, [x0, #8]
	cbz	w1, .L898
	sub	x1, x1, #1
	str	x1, [x0, #8]
	b	.L896
.L898:
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L889
.L899:
	add	x0, x0, #72
	b	.L895
.L900:
	sub	x0, x0, #72
	b	.L891
.L901:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
.L902:
	ldr	x1, [x0]
	cbz	w1, .L907
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x0, x0, #8
.L904:
	ldr	x1, [x0]
	cbz	w1, .L906
	add	x0, x0, #72
	b	.L904
.L906:
	sub	x0, x0, #64
	b	.L902
.L907:
	add	x0, x0, #64
	b	.L857
.L908:
	sub	x0, x0, #72
.L909:
	ldr	x1, [x0]
	cbz	w1, .L911
	sub	x0, x0, #72
	b	.L909
.L911:
	add	x0, x0, #24
.L912:
	ldr	x1, [x0]
	sub	x2, x0, #24
	cbz	w1, .L914
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #24
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #24
	str	x1, [x2]
	b	.L912
.L914:
	mov	x0, x2
.L915:
	ldr	x1, [x0]
	cbz	w1, .L948
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	add	x0, x0, #72
.L917:
	ldr	x1, [x0]
	cbz	w1, .L925
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #32
.L919:
	ldr	x1, [x0]
	sub	x2, x0, #24
	cbz	w1, .L921
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #24
	ldr	x1, [x1]
	sub	x1, x1, #1
	sub	x2, x0, #24
	str	x1, [x2]
	b	.L919
.L921:
	mov	x0, x2
.L922:
	ldr	x1, [x0]
	cbz	w1, .L924
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L922
.L924:
	add	x0, x0, #64
	b	.L917
.L925:
	sub	x2, x0, #64
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #72
.L926:
	ldr	x1, [x0]
	cbz	w1, .L915
	add	x0, x0, #8
.L928:
	ldr	x2, [x0]
	add	x1, x0, #16
	cbnz	w2, .L938
.L929:
	ldr	x2, [x1]
	add	x0, x1, #8
	cbnz	w2, .L933
.L930:
	ldr	x1, [x0]
	cbz	w1, .L932
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #16
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L930
.L932:
	sub	x0, x0, #104
	b	.L926
.L933:
	sub	x2, x2, #1
	str	x2, [x1]
	sub	x2, x1, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
.L934:
	ldr	x1, [x0]
	cbz	w1, .L936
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
	b	.L934
.L936:
	sub	x0, x0, #8
	mov	x1, x0
	b	.L929
.L938:
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x0, #8]
	add	x2, x2, #1
	str	x2, [x0, #8]
.L939:
	ldr	x2, [x1]
	add	x0, x1, #8
	cbnz	w2, .L943
.L940:
	ldr	x1, [x0]
	cbz	w1, .L942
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
	b	.L940
.L942:
	sub	x0, x0, #24
	b	.L928
.L943:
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
.L944:
	ldr	x1, [x0]
	cbz	w1, .L946
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #16
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L944
.L946:
	sub	x0, x0, #8
	mov	x1, x0
	b	.L939
.L948:
	add	x0, x0, #32
.L949:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L951
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #32
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #32
	str	x1, [x2]
	b	.L949
.L951:
	mov	x1, x2
.L952:
	ldr	x2, [x1]
	add	x0, x1, #72
	cbnz	w2, .L1437
.L953:
	ldr	x1, [x0]
	cbz	w1, .L961
.L954:
	ldr	x1, [x0, #24]
	cbnz	w1, .L960
.L955:
	ldr	x1, [x0, #32]
	cbnz	w1, .L959
.L956:
	ldr	x1, [x0, #40]
	cbz	w1, .L958
	sub	x1, x1, #1
	str	x1, [x0, #40]
	b	.L956
.L958:
	add	x0, x0, #72
	b	.L953
.L959:
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L955
.L960:
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L954
.L961:
	sub	x0, x0, #72
.L962:
	ldr	x1, [x0]
	cbnz	w1, .L1436
.L963:
	ldr	x1, [x0, #24]
	cbnz	w1, .L1435
.L964:
	ldr	x1, [x0, #32]
	cbz	w1, .L966
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L964
.L966:
	add	x0, x0, #72
.L967:
	ldr	x1, [x0]
	cbz	w1, .L975
	add	x0, x0, #56
.L969:
	ldr	x1, [x0]
	cbz	w1, .L971
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #48
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L969
.L971:
	sub	x0, x0, #48
.L972:
	ldr	x1, [x0]
	cbz	w1, .L974
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #48]
	add	x1, x1, #1
	str	x1, [x0, #48]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L972
.L974:
	add	x0, x0, #64
	b	.L967
.L975:
	sub	x0, x0, #72
.L976:
	ldr	x1, [x0]
	cbz	w1, .L978
	sub	x0, x0, #72
	b	.L976
.L978:
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #40
.L979:
	ldr	x1, [x0]
	cbz	w1, .L981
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
	b	.L979
.L981:
	add	x0, x0, #16
.L982:
	ldr	x1, [x0]
	cbz	w1, .L990
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x0, x0, #56
.L984:
	ldr	x1, [x0]
	add	x2, x0, #40
	cbz	w1, .L986
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	ldr	x1, [x0, #32]
	add	x1, x1, #2
	str	x1, [x0, #32]
	b	.L984
.L986:
	mov	x0, x2
.L987:
	ldr	x1, [x0]
	cbz	w1, .L989
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #40
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L987
.L989:
	sub	x3, x0, #8
	ldr	x2, [x3]
	sub	x2, x2, #1
	str	x2, [x3]
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #16
	b	.L982
.L990:
	sub	x0, x0, #16
.L991:
	ldr	x1, [x0]
	cbz	w1, .L993
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L991
.L993:
	sub	x0, x0, #40
.L994:
	ldr	x1, [x0]
	cbz	w1, .L996
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	b	.L994
.L996:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #32
.L997:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L999
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #32
	ldr	x1, [x1]
	sub	x1, x1, #1
	sub	x2, x0, #32
	str	x1, [x2]
	b	.L997
.L999:
	mov	x17, x0
	mov	x0, x1
	mov	x1, x17
	mov	x17, x2
	mov	x2, x0
	mov	x0, x17
	add	x2, x2, #1
	str	x2, [x1]
.L1001:
	ldr	x1, [x0]
	add	x2, x0, #32
	cbz	w1, .L1142
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	sub	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #72
.L1003:
	ldr	x1, [x0]
	cbz	w1, .L1054
	add	x0, x0, #24
.L1005:
	ldr	x1, [x0]
	sub	x2, x0, #24
	cbz	w1, .L1007
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #24
	ldr	x1, [x1]
	sub	x1, x1, #1
	sub	x2, x0, #24
	str	x1, [x2]
	b	.L1005
.L1007:
	mov	x17, x2
	mov	x2, x1
	mov	x1, x17
	add	x2, x2, #1
	str	x2, [x0]
.L1009:
	ldr	x2, [x1]
	add	x0, x1, #16
	cbz	w2, .L1025
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #24]
	sub	x2, x2, #1
	str	x2, [x1, #24]
.L1011:
	ldr	x1, [x0]
	sub	x2, x0, #16
	cbz	w1, .L1013
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #16
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #16
	str	x1, [x2]
	b	.L1011
.L1013:
	mov	x0, x2
.L1014:
	ldr	x1, [x0]
	cbz	w1, .L1024
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	sub	x0, x0, #72
.L1016:
	ldr	x1, [x0]
	cbnz	w1, .L1023
.L1017:
	ldr	x1, [x0, #32]
	cbz	w1, .L1019
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1017
.L1019:
	add	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #72
.L1020:
	ldr	x1, [x0]
	cbz	w1, .L1022
	add	x0, x0, #72
	b	.L1020
.L1022:
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1014
.L1023:
	sub	x0, x0, #72
	b	.L1016
.L1024:
	mov	x1, x0
	b	.L1009
.L1025:
	add	x2, x2, #1
	str	x2, [x1]
.L1026:
	ldr	x1, [x0]
	sub	x2, x0, #16
	cbz	w1, .L1028
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #16
	ldr	x1, [x1]
	sub	x1, x1, #1
	sub	x2, x0, #16
	str	x1, [x2]
	b	.L1026
.L1028:
	mov	x17, x0
	mov	x0, x1
	mov	x1, x17
	mov	x17, x2
	mov	x2, x0
	mov	x0, x17
	add	x2, x2, #1
	str	x2, [x1]
.L1030:
	ldr	x1, [x0]
	cbz	w1, .L1047
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	sub	x1, x1, #1
	str	x1, [x0, #16]
	add	x0, x0, #24
.L1032:
	ldr	x1, [x0]
	cbz	w1, .L1034
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #24
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1032
.L1034:
	sub	x0, x0, #24
.L1035:
	ldr	x1, [x0]
	cbz	w1, .L1030
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	sub	x0, x0, #72
.L1037:
	ldr	x1, [x0]
	cbnz	w1, .L1046
.L1038:
	ldr	x1, [x0, #24]
	cbz	w1, .L1040
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L1038
.L1040:
	add	x1, x1, #1
	str	x1, [x0, #24]
	add	x0, x0, #72
.L1041:
	ldr	x1, [x0]
	cbnz	w1, .L1045
.L1042:
	ldr	x1, [x0, #8]
	cbz	w1, .L1044
	sub	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1042
.L1044:
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1035
.L1045:
	add	x0, x0, #72
	b	.L1041
.L1046:
	sub	x0, x0, #72
	b	.L1037
.L1047:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
.L1048:
	ldr	x1, [x0]
	cbz	w1, .L1053
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x0, x0, #8
.L1050:
	ldr	x1, [x0]
	cbz	w1, .L1052
	add	x0, x0, #72
	b	.L1050
.L1052:
	sub	x0, x0, #64
	b	.L1048
.L1053:
	add	x0, x0, #64
	b	.L1003
.L1054:
	sub	x0, x0, #72
.L1055:
	ldr	x1, [x0]
	cbz	w1, .L1057
	sub	x0, x0, #72
	b	.L1055
.L1057:
	add	x0, x0, #24
.L1058:
	ldr	x1, [x0]
	sub	x2, x0, #24
	cbz	w1, .L1060
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #24
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #24
	str	x1, [x2]
	b	.L1058
.L1060:
	mov	x0, x2
.L1061:
	ldr	x1, [x0]
	cbz	w1, .L1103
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	add	x0, x0, #72
.L1063:
	ldr	x1, [x0]
	cbz	w1, .L1071
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #16
.L1065:
	ldr	x1, [x0]
	sub	x2, x0, #8
	cbz	w1, .L1067
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #8
	ldr	x1, [x1]
	sub	x1, x1, #1
	sub	x2, x0, #8
	str	x1, [x2]
	b	.L1065
.L1067:
	mov	x0, x2
.L1068:
	ldr	x1, [x0]
	cbz	w1, .L1070
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1068
.L1070:
	add	x0, x0, #64
	b	.L1063
.L1071:
	sub	x2, x0, #64
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #72
.L1072:
	ldr	x1, [x0]
	cbnz	w1, .L1081
.L1073:
	ldr	x1, [x0, #40]
	cbz	w1, .L1075
	sub	x1, x1, #1
	str	x1, [x0, #40]
	b	.L1073
.L1075:
	add	x0, x0, #56
.L1076:
	ldr	x1, [x0]
	sub	x2, x0, #56
	cbz	w1, .L1078
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #56
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #56
	str	x1, [x2]
	b	.L1076
.L1078:
	mov	x0, x2
.L1079:
	ldr	x1, [x0]
	cbz	w1, .L1061
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #56]
	add	x1, x1, #1
	str	x1, [x0, #56]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	b	.L1079
.L1081:
	add	x1, x0, #8
.L1082:
	ldr	x2, [x1]
	add	x0, x1, #16
	cbnz	w2, .L1092
.L1083:
	ldr	x1, [x0]
	cbz	w1, .L1088
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	sub	x0, x0, #8
.L1085:
	ldr	x1, [x0]
	cbz	w1, .L1087
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	sub	x1, x1, #1
	str	x1, [x0, #24]
	sub	x2, x0, #80
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1085
.L1087:
	add	x0, x0, #8
	b	.L1083
.L1088:
	sub	x0, x0, #8
.L1089:
	ldr	x1, [x0]
	cbz	w1, .L1091
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L1089
.L1091:
	sub	x0, x0, #88
	b	.L1072
.L1092:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #32]
	add	x2, x2, #1
	str	x2, [x1, #32]
.L1093:
	ldr	x1, [x0]
	cbz	w1, .L1098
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
.L1095:
	ldr	x1, [x0]
	cbz	w1, .L1097
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L1095
.L1097:
	add	x0, x0, #8
	b	.L1093
.L1098:
	sub	x0, x0, #8
.L1099:
	ldr	x1, [x0]
	cbz	w1, .L1101
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	sub	x1, x1, #1
	str	x1, [x0, #24]
	sub	x2, x0, #80
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1099
.L1101:
	sub	x0, x0, #8
	mov	x1, x0
	b	.L1082
.L1103:
	add	x0, x0, #32
.L1104:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L1106
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #32
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #32
	str	x1, [x2]
	b	.L1104
.L1106:
	mov	x0, x2
.L1107:
	ldr	x1, [x0]
	cbnz	w1, .L1110
.L1108:
	ldr	x1, [x0, #32]
	cbz	w1, .L1001
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1108
.L1110:
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #72
.L1111:
	ldr	x1, [x0]
	cbz	w1, .L1119
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #24
.L1113:
	ldr	x1, [x0]
	sub	x2, x0, #16
	cbz	w1, .L1115
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #16
	ldr	x1, [x1]
	sub	x1, x1, #1
	sub	x2, x0, #16
	str	x1, [x2]
	b	.L1113
.L1115:
	mov	x0, x2
.L1116:
	ldr	x1, [x0]
	cbz	w1, .L1118
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1116
.L1118:
	add	x0, x0, #64
	b	.L1111
.L1119:
	sub	x2, x0, #64
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #72
.L1120:
	ldr	x1, [x0]
	cbz	w1, .L1107
	add	x0, x0, #8
.L1122:
	ldr	x2, [x0]
	add	x1, x0, #8
	cbnz	w2, .L1132
.L1123:
	ldr	x2, [x1]
	add	x0, x1, #8
	cbnz	w2, .L1127
.L1124:
	ldr	x1, [x0]
	cbz	w1, .L1126
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1124
.L1126:
	sub	x0, x0, #96
	b	.L1120
.L1127:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #24]
	add	x2, x2, #1
	str	x2, [x1, #24]
.L1128:
	ldr	x1, [x0]
	cbz	w1, .L1130
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	sub	x1, x1, #1
	str	x1, [x0, #16]
	sub	x2, x0, #88
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1128
.L1130:
	sub	x0, x0, #8
	mov	x1, x0
	b	.L1123
.L1132:
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x0, #32]
	add	x2, x2, #1
	str	x2, [x0, #32]
.L1133:
	ldr	x2, [x1]
	add	x0, x1, #8
	cbnz	w2, .L1137
.L1134:
	ldr	x1, [x0]
	cbz	w1, .L1136
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	sub	x1, x1, #1
	str	x1, [x0, #16]
	sub	x2, x0, #88
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1134
.L1136:
	sub	x0, x0, #16
	b	.L1122
.L1137:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #24]
	sub	x2, x2, #1
	str	x2, [x1, #24]
	sub	x2, x1, #80
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
.L1138:
	ldr	x1, [x0]
	cbz	w1, .L1140
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1138
.L1140:
	sub	x0, x0, #8
	mov	x1, x0
	b	.L1133
.L1142:
	mov	x0, x2
.L1143:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L1145
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #32
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #32
	str	x1, [x2]
	b	.L1143
.L1145:
	mov	x0, x2
.L1146:
	ldr	x1, [x0]
	cbz	w1, .L1182
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
.L1148:
	ldr	x1, [x0, #40]
	cbz	w1, .L1150
	sub	x1, x1, #1
	str	x1, [x0, #40]
	b	.L1148
.L1150:
	add	x0, x0, #56
.L1151:
	ldr	x1, [x0]
	sub	x2, x0, #56
	cbz	w1, .L1153
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #56
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #56
	str	x1, [x2]
	b	.L1151
.L1153:
	mov	x0, x2
.L1154:
	ldr	x1, [x0]
	cbz	w1, .L1156
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #56]
	add	x1, x1, #1
	str	x1, [x0, #56]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	b	.L1154
.L1156:
	add	x0, x0, #72
.L1157:
	ldr	x1, [x0]
	cbz	w1, .L1159
	add	x0, x0, #72
	b	.L1157
.L1159:
	sub	x0, x0, #72
.L1160:
	ldr	x1, [x0]
	cbz	w1, .L1146
	add	x0, x0, #8
.L1162:
	ldr	x2, [x0]
	add	x1, x0, #8
	cbnz	w2, .L1172
.L1163:
	ldr	x2, [x1]
	add	x0, x1, #8
	cbnz	w2, .L1167
.L1164:
	ldr	x1, [x0]
	cbz	w1, .L1166
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1164
.L1166:
	sub	x0, x0, #96
	b	.L1160
.L1167:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #24]
	add	x2, x2, #1
	str	x2, [x1, #24]
.L1168:
	ldr	x1, [x0]
	cbz	w1, .L1170
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	sub	x1, x1, #1
	str	x1, [x0, #16]
	sub	x2, x0, #88
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1168
.L1170:
	sub	x0, x0, #8
	mov	x1, x0
	b	.L1163
.L1172:
	sub	x2, x2, #1
	str	x2, [x0]
	ldr	x2, [x0, #32]
	add	x2, x2, #1
	str	x2, [x0, #32]
.L1173:
	ldr	x2, [x1]
	add	x0, x1, #8
	cbnz	w2, .L1177
.L1174:
	ldr	x1, [x0]
	cbz	w1, .L1176
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	sub	x1, x1, #1
	str	x1, [x0, #16]
	sub	x2, x0, #88
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1174
.L1176:
	sub	x0, x0, #16
	b	.L1162
.L1177:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #24]
	sub	x2, x2, #1
	str	x2, [x1, #24]
	sub	x2, x1, #80
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
.L1178:
	ldr	x1, [x0]
	cbz	w1, .L1180
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1178
.L1180:
	sub	x0, x0, #8
	mov	x1, x0
	b	.L1173
.L1182:
	add	x0, x0, #72
.L1183:
	ldr	x1, [x0]
	cbz	w1, .L1189
.L1184:
	ldr	x1, [x0, #16]
	cbnz	w1, .L1188
.L1185:
	ldr	x1, [x0, #24]
	cbz	w1, .L1187
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L1185
.L1187:
	add	x0, x0, #72
	b	.L1183
.L1188:
	sub	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1184
.L1189:
	sub	x0, x0, #72
.L1190:
	ldr	x1, [x0]
	cbnz	w1, .L1434
.L1191:
	ldr	x1, [x0, #24]
	cbnz	w1, .L1433
.L1192:
	ldr	x1, [x0, #32]
	cbz	w1, .L1194
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1192
.L1194:
	add	x0, x0, #72
.L1195:
	ldr	x1, [x0]
	cbz	w1, .L1203
	add	x0, x0, #40
.L1197:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L1199
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #32
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #32
	str	x1, [x2]
	b	.L1197
.L1199:
	mov	x0, x2
.L1200:
	ldr	x1, [x0]
	cbz	w1, .L1202
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1200
.L1202:
	add	x0, x0, #64
	b	.L1195
.L1203:
	sub	x0, x0, #72
.L1204:
	ldr	x1, [x0]
	cbz	w1, .L1206
	sub	x0, x0, #72
	b	.L1204
.L1206:
	add	x0, x0, #72
.L1207:
	ldr	x1, [x0]
	cbz	w1, .L1215
	add	x0, x0, #48
.L1209:
	ldr	x1, [x0]
	sub	x2, x0, #40
	cbz	w1, .L1211
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #40
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #40
	str	x1, [x2]
	b	.L1209
.L1211:
	mov	x0, x2
.L1212:
	ldr	x1, [x0]
	cbz	w1, .L1214
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1212
.L1214:
	add	x0, x0, #64
	b	.L1207
.L1215:
	sub	x0, x0, #72
.L1216:
	ldr	x1, [x0]
	cbz	w1, .L1218
	sub	x0, x0, #72
	b	.L1216
.L1218:
	add	x0, x0, #72
	ldr	x1, [x0]
	add	x1, x1, #15
	str	x1, [x0]
.L1219:
	ldr	x1, [x0]
	cbz	w1, .L1244
.L1220:
	ldr	x2, [x0]
	mov	x1, x0
	add	x0, x0, #72
	cbnz	w2, .L1220
	mov	x0, x1
	add	x1, x2, #1
	str	x1, [x0]
.L1223:
	ldr	x1, [x0, #8]
	cbnz	w1, .L1243
.L1224:
	ldr	x1, [x0, #16]
	cbnz	w1, .L1242
.L1225:
	ldr	x1, [x0, #24]
	cbnz	w1, .L1241
.L1226:
	ldr	x1, [x0, #32]
	cbnz	w1, .L1240
.L1227:
	ldr	x1, [x0, #40]
	cbnz	w1, .L1239
.L1228:
	ldr	x1, [x0, #48]
	cbnz	w1, .L1238
.L1229:
	ldr	x1, [x0, #56]
	cbnz	w1, .L1237
.L1230:
	ldr	x1, [x0, #64]
	cbnz	w1, .L1236
.L1231:
	ldr	x1, [x0, #72]
	cbnz	w1, .L1235
.L1232:
	ldr	x1, [x0]
	cbz	w1, .L1234
	sub	x0, x0, #72
	b	.L1232
.L1234:
	add	x0, x0, #72
	ldr	x1, [x0]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L1219
.L1235:
	sub	x1, x1, #1
	str	x1, [x0, #72]
	b	.L1231
.L1236:
	sub	x1, x1, #1
	str	x1, [x0, #64]
	b	.L1230
.L1237:
	sub	x1, x1, #1
	str	x1, [x0, #56]
	b	.L1229
.L1238:
	sub	x1, x1, #1
	str	x1, [x0, #48]
	b	.L1228
.L1239:
	sub	x1, x1, #1
	str	x1, [x0, #40]
	b	.L1227
.L1240:
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1226
.L1241:
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L1225
.L1242:
	sub	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1224
.L1243:
	sub	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1223
.L1244:
	add	x1, x1, #1
	str	x1, [x0]
.L1245:
	ldr	x1, [x0]
	cbz	w1, .L1247
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #72
	b	.L1245
.L1247:
	sub	x0, x0, #72
.L1248:
	ldr	x1, [x0]
	cbz	w1, .L1250
	sub	x0, x0, #72
	b	.L1248
.L1250:
	add	x0, x0, #72
.L1251:
	ldr	x1, [x0]
	cbz	w1, .L1280
	ldr	x1, [x0, #8]
	sub	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #40
.L1253:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L1255
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #32
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #32
	str	x1, [x2]
	b	.L1253
.L1255:
	mov	x0, x2
.L1256:
	ldr	x1, [x0]
	cbz	w1, .L1269
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	sub	x0, x0, #8
.L1258:
	ldr	x1, [x0]
	cbz	w1, .L1266
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #16
.L1260:
	ldr	x1, [x0]
	sub	x2, x0, #16
	cbz	w1, .L1262
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #16
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #16
	str	x1, [x2]
	b	.L1260
.L1262:
	mov	x0, x2
.L1263:
	ldr	x1, [x0]
	cbz	w1, .L1265
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1263
.L1265:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #72
	b	.L1258
.L1266:
	sub	x0, x0, #64
.L1267:
	ldr	x1, [x0]
	cbz	w1, .L1256
	sub	x0, x0, #72
	b	.L1267
.L1269:
	add	x0, x0, #72
.L1270:
	ldr	x1, [x0]
	cbz	w1, .L1272
	add	x0, x0, #72
	b	.L1270
.L1272:
	sub	x0, x0, #72
.L1273:
	ldr	x1, [x0]
	add	x0, x0, #8
	cbz	w1, .L1277
.L1274:
	ldr	x1, [x0]
	cbz	w1, .L1276
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L1274
.L1276:
	sub	x0, x0, #80
	b	.L1273
.L1277:
	ldr	x1, [x0]
	cbz	w1, .L1279
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L1277
.L1279:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	add	x0, x0, #56
	b	.L1251
.L1280:
	sub	x0, x0, #72
.L1281:
	ldr	x1, [x0]
	cbz	w1, .L1297
.L1282:
	ldr	x2, [x0, #8]
	cbz	w2, .L1284
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L1282
.L1284:
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #32
.L1285:
	ldr	x1, [x0]
	cbz	w1, .L1293
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #24
.L1287:
	ldr	x1, [x0]
	sub	x2, x0, #8
	cbz	w1, .L1289
	sub	x2, x0, #8
	ldr	x2, [x2]
	sub	x2, x2, #1
	sub	x3, x0, #8
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #48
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
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1290
.L1292:
	add	x0, x0, #32
	b	.L1285
.L1293:
	sub	x0, x0, #24
.L1294:
	ldr	x1, [x0]
	cbz	w1, .L1296
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L1294
.L1296:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #80
	b	.L1281
.L1297:
	add	x0, x0, #72
.L1298:
	ldr	x1, [x0]
	cbz	w1, .L1300
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #72
	b	.L1298
.L1300:
	sub	x0, x0, #72
.L1301:
	ldr	x1, [x0]
	cbz	w1, .L1303
	sub	x0, x0, #72
	b	.L1301
.L1303:
	add	x0, x0, #72
.L1304:
	ldr	x1, [x0]
	cbz	w1, .L1333
	ldr	x1, [x0, #8]
	sub	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #48
.L1306:
	ldr	x1, [x0]
	sub	x2, x0, #40
	cbz	w1, .L1308
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #40
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #40
	str	x1, [x2]
	b	.L1306
.L1308:
	mov	x0, x2
.L1309:
	ldr	x1, [x0]
	cbz	w1, .L1322
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	sub	x0, x0, #8
.L1311:
	ldr	x1, [x0]
	cbz	w1, .L1319
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #24
.L1313:
	ldr	x1, [x0]
	sub	x2, x0, #24
	cbz	w1, .L1315
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #24
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #24
	str	x1, [x2]
	b	.L1313
.L1315:
	mov	x0, x2
.L1316:
	ldr	x1, [x0]
	cbz	w1, .L1318
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1316
.L1318:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #72
	b	.L1311
.L1319:
	sub	x0, x0, #64
.L1320:
	ldr	x1, [x0]
	cbz	w1, .L1309
	sub	x0, x0, #72
	b	.L1320
.L1322:
	add	x0, x0, #72
.L1323:
	ldr	x1, [x0]
	cbz	w1, .L1325
	add	x0, x0, #72
	b	.L1323
.L1325:
	sub	x0, x0, #72
.L1326:
	ldr	x1, [x0]
	add	x0, x0, #16
	cbz	w1, .L1330
.L1327:
	ldr	x1, [x0]
	cbz	w1, .L1329
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L1327
.L1329:
	sub	x0, x0, #88
	b	.L1326
.L1330:
	ldr	x1, [x0]
	cbz	w1, .L1332
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L1330
.L1332:
	sub	x2, x0, #16
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	add	x0, x0, #48
	b	.L1304
.L1333:
	sub	x0, x0, #72
.L1334:
	ldr	x1, [x0]
	cbz	w1, .L1350
.L1335:
	ldr	x2, [x0, #8]
	cbz	w2, .L1337
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L1335
.L1337:
	sub	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #32
.L1338:
	ldr	x1, [x0]
	cbz	w1, .L1346
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #32
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #24
.L1340:
	ldr	x1, [x0]
	sub	x2, x0, #8
	cbz	w1, .L1342
	sub	x2, x0, #8
	ldr	x2, [x2]
	sub	x2, x2, #1
	sub	x3, x0, #8
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #48
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1340
.L1342:
	mov	x0, x2
.L1343:
	ldr	x1, [x0]
	cbz	w1, .L1345
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1343
.L1345:
	add	x0, x0, #32
	b	.L1338
.L1346:
	sub	x0, x0, #24
.L1347:
	ldr	x1, [x0]
	cbz	w1, .L1349
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	b	.L1347
.L1349:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #80
	b	.L1334
.L1350:
	add	x0, x0, #72
.L1351:
	ldr	x1, [x0]
	cbz	w1, .L1356
	add	x0, x0, #32
.L1353:
	ldr	x1, [x0]
	cbz	w1, .L1355
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #288
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1353
.L1355:
	add	x0, x0, #40
	b	.L1351
.L1356:
	sub	x0, x0, #72
.L1357:
	ldr	x1, [x0]
	cbz	w1, .L1359
	sub	x0, x0, #72
	b	.L1357
.L1359:
	add	x0, x0, #72
	ldr	x1, [x0]
	add	x1, x1, #15
	str	x1, [x0]
.L1360:
	ldr	x1, [x0]
	cbz	w1, .L1367
.L1361:
	ldr	x1, [x0]
	cbz	w1, .L1363
	add	x0, x0, #72
	b	.L1361
.L1363:
	sub	x2, x0, #72
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #144
.L1364:
	ldr	x1, [x0]
	cbz	w1, .L1366
	sub	x0, x0, #72
	b	.L1364
.L1366:
	add	x0, x0, #72
	ldr	x1, [x0]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L1360
.L1367:
	add	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #168]
	add	x1, x1, #1
	str	x1, [x0, #168]
	add	x0, x0, #144
.L1368:
	ldr	x1, [x0]
	cbz	w1, .L1370
	sub	x0, x0, #72
	b	.L1368
.L1370:
	add	x0, x0, #72
.L1371:
	ldr	x1, [x0]
	cbz	w1, .L1422
	add	x0, x0, #24
.L1373:
	ldr	x1, [x0]
	sub	x2, x0, #24
	cbz	w1, .L1375
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #24
	ldr	x1, [x1]
	sub	x1, x1, #1
	sub	x2, x0, #24
	str	x1, [x2]
	b	.L1373
.L1375:
	mov	x17, x2
	mov	x2, x1
	mov	x1, x17
	add	x2, x2, #1
	str	x2, [x0]
.L1377:
	ldr	x2, [x1]
	add	x0, x1, #32
	cbz	w2, .L1393
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #24]
	sub	x2, x2, #1
	str	x2, [x1, #24]
.L1379:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L1381
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #32
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #32
	str	x1, [x2]
	b	.L1379
.L1381:
	mov	x0, x2
.L1382:
	ldr	x1, [x0]
	cbz	w1, .L1392
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	sub	x0, x0, #72
.L1384:
	ldr	x1, [x0]
	cbnz	w1, .L1391
.L1385:
	ldr	x1, [x0, #32]
	cbz	w1, .L1387
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1385
.L1387:
	add	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #72
.L1388:
	ldr	x1, [x0]
	cbz	w1, .L1390
	add	x0, x0, #72
	b	.L1388
.L1390:
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1382
.L1391:
	sub	x0, x0, #72
	b	.L1384
.L1392:
	mov	x1, x0
	b	.L1377
.L1393:
	add	x2, x2, #1
	str	x2, [x1]
.L1394:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L1396
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #32
	ldr	x1, [x1]
	sub	x1, x1, #1
	sub	x2, x0, #32
	str	x1, [x2]
	b	.L1394
.L1396:
	mov	x17, x0
	mov	x0, x1
	mov	x1, x17
	mov	x17, x2
	mov	x2, x0
	mov	x0, x17
	add	x2, x2, #1
	str	x2, [x1]
.L1398:
	ldr	x1, [x0]
	cbz	w1, .L1415
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	sub	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #24
.L1400:
	ldr	x1, [x0]
	sub	x2, x0, #24
	cbz	w1, .L1402
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #24
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #24
	str	x1, [x2]
	b	.L1400
.L1402:
	mov	x0, x2
.L1403:
	ldr	x1, [x0]
	cbz	w1, .L1398
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #24]
	add	x1, x1, #1
	str	x1, [x0, #24]
	sub	x0, x0, #72
.L1405:
	ldr	x1, [x0]
	cbnz	w1, .L1414
.L1406:
	ldr	x1, [x0, #24]
	cbz	w1, .L1408
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L1406
.L1408:
	add	x1, x1, #1
	str	x1, [x0, #24]
	add	x0, x0, #72
.L1409:
	ldr	x1, [x0]
	cbnz	w1, .L1413
.L1410:
	ldr	x1, [x0, #8]
	cbz	w1, .L1412
	sub	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1410
.L1412:
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1403
.L1413:
	add	x0, x0, #72
	b	.L1409
.L1414:
	sub	x0, x0, #72
	b	.L1405
.L1415:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
.L1416:
	ldr	x1, [x0]
	cbz	w1, .L1421
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x0, x0, #8
.L1418:
	ldr	x1, [x0]
	cbz	w1, .L1420
	add	x0, x0, #72
	b	.L1418
.L1420:
	sub	x0, x0, #64
	b	.L1416
.L1421:
	add	x0, x0, #64
	b	.L1371
.L1422:
	sub	x0, x0, #72
.L1423:
	ldr	x1, [x0]
	cbz	w1, .L1425
	sub	x0, x0, #72
	b	.L1423
.L1425:
	ldr	x1, [x0, #16]
	sub	x1, x1, #1
	str	x1, [x0, #16]
	add	x0, x0, #32
.L1426:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L1428
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #32
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #32
	str	x1, [x2]
	b	.L1426
.L1428:
	mov	x0, x2
.L1429:
	ldr	x1, [x0]
	add	x2, x0, #16
	cbz	w1, .L305
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
.L1431:
	ldr	x1, [x0, #16]
	cbz	w1, .L1429
	sub	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1431
.L1433:
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L1191
.L1434:
	sub	x0, x0, #72
	b	.L1190
.L1435:
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L963
.L1436:
	sub	x0, x0, #72
	b	.L962
.L1437:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #32]
	add	x2, x2, #1
	str	x2, [x1, #32]
.L1438:
	ldr	x1, [x0]
	cbz	w1, .L1446
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #24
.L1440:
	ldr	x1, [x0]
	sub	x2, x0, #16
	cbz	w1, .L1442
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #16
	ldr	x1, [x1]
	sub	x1, x1, #1
	sub	x2, x0, #16
	str	x1, [x2]
	b	.L1440
.L1442:
	mov	x0, x2
.L1443:
	ldr	x1, [x0]
	cbz	w1, .L1445
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1443
.L1445:
	add	x0, x0, #64
	b	.L1438
.L1446:
	sub	x2, x0, #64
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #72
.L1447:
	ldr	x1, [x0]
	cbz	w1, .L1470
	add	x1, x0, #8
.L1449:
	ldr	x2, [x1]
	add	x0, x1, #24
	cbnz	w2, .L1459
.L1450:
	ldr	x1, [x0]
	cbz	w1, .L1455
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #16
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #8
.L1452:
	ldr	x1, [x0]
	cbz	w1, .L1454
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
	b	.L1452
.L1454:
	add	x0, x0, #8
	b	.L1450
.L1455:
	sub	x0, x0, #8
.L1456:
	ldr	x1, [x0]
	cbz	w1, .L1458
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1456
.L1458:
	sub	x0, x0, #96
	b	.L1447
.L1459:
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #8]
	add	x2, x2, #1
	str	x2, [x1, #8]
.L1460:
	ldr	x1, [x0]
	cbz	w1, .L1465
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
.L1462:
	ldr	x1, [x0]
	cbz	w1, .L1464
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1462
.L1464:
	add	x0, x0, #8
	b	.L1460
.L1465:
	sub	x0, x0, #8
.L1466:
	ldr	x1, [x0]
	cbz	w1, .L1468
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
	b	.L1466
.L1468:
	sub	x0, x0, #16
	mov	x1, x0
	b	.L1449
.L1470:
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	mov	x1, x0
	b	.L952
.L1472:
	sub	x0, x0, #72
	b	.L845
.L1473:
	sub	x2, x2, #1
	str	x2, [x0, #24]
	b	.L734
.L1474:
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L733
.L1475:
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	b	.L558
.L1476:
	sub	x0, x0, #72
	b	.L328
.L1477:
	sub	x1, x2, #16
	ldr	x0, [x1]
	add	x0, x0, #1
	str	x0, [x1]
	add	x0, x2, #16
.L1478:
	ldr	x1, [x0]
	sub	x19, x0, #32
	cbz	w1, .L1480
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #32
	ldr	x1, [x1]
	sub	x1, x1, #1
	sub	x2, x0, #32
	str	x1, [x2]
	b	.L1478
.L1480:
	add	x1, x1, #1
	str	x1, [x0]
.L1481:
	ldr	x0, [x19]
	add	x20, x19, #32
	cbz	w0, .L1483
	sub	x0, x0, #1
	str	x0, [x19]
	ldr	x0, [x19, #32]
	sub	x0, x0, #1
	str	x0, [x19, #32]
	sub	x0, x19, #16
	ldr	x0, [x0]
	bl	putchar
	b	.L1481
.L1483:
	mov	x19, x20
.L1484:
	ldr	x0, [x19]
	cbnz	w0, .L1707
.L1485:
	sub	x1, x19, #24
	ldr	x1, [x1]
	cbnz	w1, .L1706
.L1486:
	sub	x1, x19, #16
	ldr	x1, [x1]
	cbnz	w1, .L1705
.L1487:
	sub	x1, x19, #8
	ldr	x1, [x1]
	cbnz	w1, .L1704
.L1488:
	cbnz	w0, .L1703
.L1489:
	ldr	x0, [x19, #8]
	cbnz	w0, .L1702
.L1490:
	ldr	x0, [x19, #16]
	cbz	w0, .L1492
	sub	x0, x0, #1
	str	x0, [x19, #16]
	b	.L1490
.L1492:
	add	x0, x19, #40
.L1493:
	ldr	x1, [x0]
	cbz	w1, .L1507
.L1494:
	ldr	x1, [x0, #8]
	cbnz	w1, .L1506
.L1495:
	ldr	x1, [x0, #16]
	cbnz	w1, .L1505
.L1496:
	ldr	x1, [x0, #24]
	cbnz	w1, .L1504
.L1497:
	ldr	x1, [x0, #32]
	cbnz	w1, .L1503
.L1498:
	ldr	x1, [x0, #40]
	cbnz	w1, .L1502
.L1499:
	ldr	x1, [x0, #48]
	cbz	w1, .L1501
	sub	x1, x1, #1
	str	x1, [x0, #48]
	b	.L1499
.L1501:
	add	x0, x0, #72
	b	.L1493
.L1502:
	sub	x1, x1, #1
	str	x1, [x0, #40]
	b	.L1498
.L1503:
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1497
.L1504:
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L1496
.L1505:
	sub	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1495
.L1506:
	sub	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1494
.L1507:
	sub	x0, x0, #72
.L1508:
	ldr	x1, [x0]
	cbz	w1, .L1510
	sub	x0, x0, #72
	b	.L1508
.L1510:
	add	x0, x0, #72
.L1511:
	ldr	x1, [x0]
	cbz	w1, .L1515
.L1512:
	ldr	x1, [x0, #40]
	cbz	w1, .L1514
	sub	x1, x1, #1
	str	x1, [x0, #40]
	b	.L1512
.L1514:
	add	x0, x0, #72
	b	.L1511
.L1515:
	sub	x0, x0, #72
.L1516:
	ldr	x1, [x0]
	cbz	w1, .L1518
	sub	x0, x0, #72
	b	.L1516
.L1518:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #11
	str	x1, [x0]
.L1519:
	ldr	x1, [x0]
	cbz	w1, .L1524
	sub	x1, x1, #1
	str	x1, [x0]
.L1521:
	ldr	x1, [x0]
	add	x2, x0, #72
	cbz	w1, .L1523
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L1521
.L1523:
	mov	x0, x2
	b	.L1519
.L1524:
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	ldr	x1, [x0, #104]
	add	x1, x1, #1
	str	x1, [x0, #104]
	sub	x0, x0, #8
.L1525:
	ldr	x1, [x0]
	cbz	w1, .L1527
	sub	x0, x0, #72
	b	.L1525
.L1527:
	add	x0, x0, #56
.L1528:
	ldr	x1, [x0]
	sub	x2, x0, #56
	cbz	w1, .L1530
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #56
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #56
	str	x1, [x2]
	b	.L1528
.L1530:
	mov	x0, x2
.L1531:
	ldr	x1, [x0]
	add	x2, x0, #56
	cbz	w1, .L1552
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #56]
	add	x1, x1, #1
	str	x1, [x0, #56]
.L1533:
	cbz	w1, .L1535
	sub	x1, x1, #1
	str	x1, [x0, #56]
	b	.L1533
.L1535:
	add	x0, x0, #72
.L1536:
	ldr	x1, [x0]
	cbz	w1, .L1538
	add	x0, x0, #72
	b	.L1536
.L1538:
	sub	x0, x0, #72
.L1539:
	ldr	x1, [x0]
	cbz	w1, .L1531
	add	x0, x0, #56
.L1541:
	ldr	x1, [x0]
	sub	x2, x0, #48
	cbz	w1, .L1543
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #48
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #48
	str	x1, [x2]
	b	.L1541
.L1543:
	mov	x0, x2
.L1544:
	ldr	x1, [x0]
	cbz	w1, .L1551
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #48]
	add	x1, x1, #1
	str	x1, [x0, #48]
	sub	x0, x0, #8
.L1546:
	ldr	x1, [x0]
	cbnz	w1, .L1550
.L1547:
	ldr	x1, [x0, #56]
	cbz	w1, .L1549
	sub	x1, x1, #1
	str	x1, [x0, #56]
	b	.L1547
.L1549:
	add	x1, x1, #1
	str	x1, [x0, #56]
	add	x0, x0, #80
	b	.L1544
.L1550:
	sub	x0, x0, #72
	b	.L1546
.L1551:
	sub	x0, x0, #80
	b	.L1539
.L1552:
	mov	x0, x2
.L1553:
	ldr	x1, [x0]
	sub	x2, x0, #56
	cbz	w1, .L1555
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #56
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #56
	str	x1, [x2]
	b	.L1553
.L1555:
	mov	x1, x2
.L1556:
	ldr	x0, [x1]
	add	x2, x1, #56
	cbz	w0, .L1596
	sub	x0, x0, #1
	str	x0, [x1]
	ldr	x0, [x1, #56]
	add	x0, x0, #1
	str	x0, [x1, #56]
	add	x0, x1, #72
.L1558:
	ldr	x1, [x0]
	cbz	w1, .L1566
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #40
.L1560:
	ldr	x1, [x0]
	sub	x2, x0, #32
	cbz	w1, .L1562
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #32
	ldr	x1, [x1]
	sub	x1, x1, #1
	sub	x2, x0, #32
	str	x1, [x2]
	b	.L1560
.L1562:
	mov	x0, x2
.L1563:
	ldr	x1, [x0]
	cbz	w1, .L1565
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1563
.L1565:
	add	x0, x0, #64
	b	.L1558
.L1566:
	sub	x2, x0, #16
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #72
.L1567:
	ldr	x1, [x0]
	cbz	w1, .L1572
	add	x0, x0, #40
.L1569:
	ldr	x1, [x0]
	cbz	w1, .L1571
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1569
.L1571:
	sub	x0, x0, #112
	b	.L1567
.L1572:
	add	x0, x0, #72
.L1573:
	ldr	x1, [x0]
	cbz	w1, .L1575
	add	x0, x0, #72
	b	.L1573
.L1575:
	sub	x1, x0, #72
.L1576:
	ldr	x2, [x1]
	add	x0, x1, #56
	cbz	w2, .L1592
.L1577:
	ldr	x3, [x1, #8]
	cbz	w3, .L1579
	sub	x3, x3, #1
	str	x3, [x1, #8]
	b	.L1577
.L1579:
	sub	x2, x2, #1
	str	x2, [x1]
.L1580:
	ldr	x1, [x0]
	cbz	w1, .L1588
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #56
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #48
.L1582:
	ldr	x1, [x0]
	sub	x2, x0, #8
	cbz	w1, .L1584
	sub	x2, x0, #8
	ldr	x2, [x2]
	sub	x2, x2, #1
	sub	x3, x0, #8
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #24
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1582
.L1584:
	mov	x0, x2
.L1585:
	ldr	x1, [x0]
	cbz	w1, .L1587
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1585
.L1587:
	add	x0, x0, #56
	b	.L1580
.L1588:
	sub	x0, x0, #48
.L1589:
	ldr	x1, [x0]
	cbz	w1, .L1591
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #48]
	add	x1, x1, #1
	str	x1, [x0, #48]
	b	.L1589
.L1591:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x1, x0, #80
	b	.L1576
.L1592:
	ldr	x0, [x1, #56]
	sub	x0, x0, #1
	str	x0, [x1, #56]
.L1593:
	ldr	x0, [x1, #24]
	cbz	w0, .L1595
	sub	x0, x0, #1
	str	x0, [x1, #24]
	b	.L1593
.L1595:
	add	x0, x0, #1
	str	x0, [x1, #24]
	b	.L1556
.L1596:
	mov	x17, x2
	mov	x2, x0
	mov	x0, x17
	add	x2, x2, #1
	str	x2, [x1]
.L1598:
	ldr	x1, [x0]
	sub	x2, x0, #56
	cbz	w1, .L1600
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #56
	ldr	x1, [x1]
	sub	x1, x1, #1
	sub	x2, x0, #56
	str	x1, [x2]
	b	.L1598
.L1600:
	mov	x17, x0
	mov	x0, x1
	mov	x1, x17
	mov	x17, x2
	mov	x2, x0
	mov	x0, x17
	add	x2, x2, #1
	str	x2, [x1]
.L1602:
	ldr	x1, [x0]
	cbz	w1, .L1701
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #56]
	sub	x1, x1, #1
	str	x1, [x0, #56]
	add	x0, x0, #72
.L1604:
	ldr	x1, [x0]
	cbz	w1, .L1609
	add	x0, x0, #40
.L1606:
	ldr	x1, [x0]
	cbz	w1, .L1608
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1606
.L1608:
	add	x0, x0, #32
	b	.L1604
.L1609:
	sub	x0, x0, #72
.L1610:
	ldr	x1, [x0]
	add	x2, x0, #8
	cbz	w1, .L1626
.L1611:
	ldr	x2, [x0, #8]
	cbz	w2, .L1613
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L1611
.L1613:
	sub	x1, x1, #1
	str	x1, [x0]
	add	x1, x0, #56
.L1614:
	ldr	x2, [x1]
	sub	x0, x1, #48
	cbnz	w2, .L1618
.L1615:
	ldr	x1, [x0]
	cbz	w1, .L1617
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #48]
	add	x1, x1, #1
	str	x1, [x0, #48]
	b	.L1615
.L1617:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #80
	b	.L1610
.L1618:
	sub	x2, x2, #1
	str	x2, [x1]
	sub	x2, x1, #56
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
.L1619:
	ldr	x1, [x0]
	sub	x2, x0, #8
	cbz	w1, .L1621
	sub	x2, x0, #8
	ldr	x2, [x2]
	sub	x2, x2, #1
	sub	x3, x0, #8
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #24
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1619
.L1621:
	mov	x0, x2
.L1622:
	ldr	x1, [x0]
	cbz	w1, .L1624
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1622
.L1624:
	add	x0, x0, #56
	mov	x1, x0
	b	.L1614
.L1626:
	mov	x1, x0
	mov	x0, x2
	ldr	x2, [x1, #8]
	add	x2, x2, #5
	str	x2, [x1, #8]
.L1628:
	ldr	x1, [x0]
	cbz	w1, .L1633
	sub	x1, x1, #1
	str	x1, [x0]
.L1630:
	ldr	x1, [x0]
	add	x2, x0, #72
	cbz	w1, .L1632
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L1630
.L1632:
	mov	x0, x2
	b	.L1628
.L1633:
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
	sub	x0, x0, #8
.L1634:
	ldr	x1, [x0]
	cbz	w1, .L1636
	sub	x0, x0, #72
	b	.L1634
.L1636:
	add	x0, x0, #72
.L1637:
	ldr	x1, [x0]
	cbz	w1, .L1687
	add	x0, x0, #40
.L1639:
	ldr	x1, [x0]
	sub	x2, x0, #40
	cbz	w1, .L1641
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #40
	ldr	x1, [x1]
	sub	x1, x1, #1
	sub	x2, x0, #40
	str	x1, [x2]
	b	.L1639
.L1641:
	mov	x17, x2
	mov	x2, x1
	mov	x1, x17
	add	x2, x2, #1
	str	x2, [x0]
.L1643:
	ldr	x2, [x1]
	add	x0, x1, #56
	cbz	w2, .L1659
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #40]
	sub	x2, x2, #1
	str	x2, [x1, #40]
.L1645:
	ldr	x1, [x0]
	cbz	w1, .L1647
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #56
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1645
.L1647:
	sub	x0, x0, #56
.L1648:
	ldr	x1, [x0]
	cbz	w1, .L1658
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #56]
	add	x1, x1, #1
	str	x1, [x0, #56]
	sub	x0, x0, #72
.L1650:
	ldr	x1, [x0]
	cbnz	w1, .L1657
.L1651:
	ldr	x1, [x0, #32]
	cbz	w1, .L1653
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1651
.L1653:
	add	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #72
.L1654:
	ldr	x1, [x0]
	cbz	w1, .L1656
	add	x0, x0, #72
	b	.L1654
.L1656:
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1648
.L1657:
	sub	x0, x0, #72
	b	.L1650
.L1658:
	mov	x1, x0
	b	.L1643
.L1659:
	add	x2, x2, #1
	str	x2, [x1]
.L1660:
	ldr	x1, [x0]
	cbz	w1, .L1662
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #56
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	b	.L1660
.L1662:
	add	x1, x1, #1
	str	x1, [x0]
	sub	x0, x0, #56
.L1663:
	ldr	x1, [x0]
	cbz	w1, .L1680
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #56]
	sub	x1, x1, #1
	str	x1, [x0, #56]
	add	x0, x0, #40
.L1665:
	ldr	x1, [x0]
	sub	x2, x0, #40
	cbz	w1, .L1667
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #40
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #40
	str	x1, [x2]
	b	.L1665
.L1667:
	mov	x0, x2
.L1668:
	ldr	x1, [x0]
	cbz	w1, .L1663
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	sub	x0, x0, #72
.L1670:
	ldr	x1, [x0]
	cbnz	w1, .L1679
.L1671:
	ldr	x1, [x0, #24]
	cbz	w1, .L1673
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L1671
.L1673:
	add	x1, x1, #1
	str	x1, [x0, #24]
	add	x0, x0, #72
.L1674:
	ldr	x1, [x0]
	cbnz	w1, .L1678
.L1675:
	ldr	x1, [x0, #8]
	cbz	w1, .L1677
	sub	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1675
.L1677:
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1668
.L1678:
	add	x0, x0, #72
	b	.L1674
.L1679:
	sub	x0, x0, #72
	b	.L1670
.L1680:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
.L1681:
	ldr	x1, [x0]
	cbz	w1, .L1686
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x0, x0, #8
.L1683:
	ldr	x1, [x0]
	cbz	w1, .L1685
	add	x0, x0, #72
	b	.L1683
.L1685:
	sub	x0, x0, #64
	b	.L1681
.L1686:
	add	x0, x0, #64
	b	.L1637
.L1687:
	sub	x0, x0, #72
.L1688:
	ldr	x1, [x0]
	cbnz	w1, .L1700
.L1689:
	ldr	x1, [x0, #32]
	cbz	w1, .L1691
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1689
.L1691:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #5
	str	x1, [x0]
.L1692:
	ldr	x1, [x0]
	cbz	w1, .L1697
	sub	x1, x1, #1
	str	x1, [x0]
.L1694:
	ldr	x1, [x0]
	add	x2, x0, #72
	cbz	w1, .L1696
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L1694
.L1696:
	mov	x0, x2
	b	.L1692
.L1697:
	ldr	x1, [x0, #32]
	sub	x1, x1, #1
	str	x1, [x0, #32]
	sub	x0, x0, #8
.L1698:
	ldr	x1, [x0]
	cbz	w1, .L1602
	sub	x0, x0, #72
	b	.L1698
.L1700:
	sub	x0, x0, #72
	b	.L1688
.L1701:
	add	x1, x0, #24
	b	.L59
.L1702:
	sub	x0, x0, #1
	str	x0, [x19, #8]
	b	.L1489
.L1703:
	sub	x0, x0, #1
	str	x0, [x19]
	b	.L1488
.L1704:
	sub	x1, x1, #1
	sub	x2, x19, #8
	str	x1, [x2]
	b	.L1487
.L1705:
	sub	x1, x1, #1
	sub	x2, x19, #16
	str	x1, [x2]
	b	.L1486
.L1706:
	sub	x1, x1, #1
	sub	x2, x19, #24
	str	x1, [x2]
	b	.L1485
.L1707:
	sub	x0, x0, #1
	str	x0, [x19]
	sub	x0, x19, #56
	ldr	x0, [x0]
	bl	putchar
	b	.L1484
.L1708:
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #32]
	add	x1, x1, #1
	str	x1, [x0, #32]
.L1709:
	ldr	x1, [x0, #16]
	cbz	w1, .L304
	sub	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1709
.L1711:
	sub	x0, x0, #1
	str	x0, [x1]
	b	.L60
.L1712:
	sub	x0, x1, #32
	ldr	x0, [x0]
	bl	putchar
.L1713:
	ldr	x0, [x19]
	cbz	w0, .L1717
.L1714:
	ldr	x0, [x19, #48]
	cbz	w0, .L1716
	sub	x0, x0, #1
	str	x0, [x19, #48]
	b	.L1714
.L1716:
	add	x19, x19, #72
	b	.L1713
.L1717:
	sub	x0, x19, #72
.L1718:
	ldr	x1, [x0]
	cbz	w1, .L1720
	sub	x0, x0, #72
	b	.L1718
.L1720:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #10
	str	x1, [x0]
.L1721:
	ldr	x1, [x0]
	cbz	w1, .L1726
	sub	x1, x1, #1
	str	x1, [x0]
.L1723:
	ldr	x1, [x0]
	add	x2, x0, #72
	cbz	w1, .L1725
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L1723
.L1725:
	mov	x0, x2
	b	.L1721
.L1726:
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	ldr	x1, [x0, #112]
	add	x1, x1, #1
	str	x1, [x0, #112]
	sub	x0, x0, #8
.L1727:
	ldr	x1, [x0]
	cbz	w1, .L1729
	sub	x0, x0, #72
	b	.L1727
.L1729:
	add	x0, x0, #64
.L1730:
	ldr	x1, [x0]
	cbz	w1, .L1732
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #64
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1730
.L1732:
	sub	x0, x0, #64
.L1733:
	ldr	x1, [x0]
	add	x2, x0, #64
	cbz	w1, .L1754
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #64]
	add	x1, x1, #1
	str	x1, [x0, #64]
.L1735:
	cbz	w1, .L1737
	sub	x1, x1, #1
	str	x1, [x0, #64]
	b	.L1735
.L1737:
	add	x0, x0, #72
.L1738:
	ldr	x1, [x0]
	cbz	w1, .L1740
	add	x0, x0, #72
	b	.L1738
.L1740:
	sub	x0, x0, #72
.L1741:
	ldr	x1, [x0]
	cbz	w1, .L1733
	add	x0, x0, #64
.L1743:
	ldr	x1, [x0]
	sub	x2, x0, #56
	cbz	w1, .L1745
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #56
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #56
	str	x1, [x2]
	b	.L1743
.L1745:
	mov	x0, x2
.L1746:
	ldr	x1, [x0]
	cbz	w1, .L1753
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #56]
	add	x1, x1, #1
	str	x1, [x0, #56]
	sub	x0, x0, #8
.L1748:
	ldr	x1, [x0]
	cbnz	w1, .L1752
.L1749:
	ldr	x1, [x0, #64]
	cbz	w1, .L1751
	sub	x1, x1, #1
	str	x1, [x0, #64]
	b	.L1749
.L1751:
	add	x1, x1, #1
	str	x1, [x0, #64]
	add	x0, x0, #80
	b	.L1746
.L1752:
	sub	x0, x0, #72
	b	.L1748
.L1753:
	sub	x0, x0, #80
	b	.L1741
.L1754:
	mov	x0, x2
.L1755:
	ldr	x1, [x0]
	cbz	w1, .L1757
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #64
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1755
.L1757:
	sub	x1, x0, #64
.L1758:
	ldr	x0, [x1]
	add	x2, x1, #64
	cbz	w0, .L1798
	sub	x0, x0, #1
	str	x0, [x1]
	ldr	x0, [x1, #64]
	add	x0, x0, #1
	str	x0, [x1, #64]
	add	x0, x1, #72
.L1760:
	ldr	x1, [x0]
	cbz	w1, .L1768
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	add	x0, x0, #48
.L1762:
	ldr	x1, [x0]
	sub	x2, x0, #40
	cbz	w1, .L1764
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #40
	ldr	x1, [x1]
	sub	x1, x1, #1
	sub	x2, x0, #40
	str	x1, [x2]
	b	.L1762
.L1764:
	mov	x0, x2
.L1765:
	ldr	x1, [x0]
	cbz	w1, .L1767
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	b	.L1765
.L1767:
	add	x0, x0, #64
	b	.L1760
.L1768:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #72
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
	sub	x0, x0, #120
	b	.L1769
.L1774:
	add	x0, x0, #72
.L1775:
	ldr	x1, [x0]
	cbz	w1, .L1777
	add	x0, x0, #72
	b	.L1775
.L1777:
	sub	x1, x0, #72
.L1778:
	ldr	x2, [x1]
	add	x0, x1, #64
	cbz	w2, .L1794
.L1779:
	ldr	x3, [x1, #8]
	cbz	w3, .L1781
	sub	x3, x3, #1
	str	x3, [x1, #8]
	b	.L1779
.L1781:
	sub	x2, x2, #1
	str	x2, [x1]
.L1782:
	ldr	x1, [x0]
	cbz	w1, .L1790
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #64
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #56
.L1784:
	ldr	x1, [x0]
	sub	x2, x0, #8
	cbz	w1, .L1786
	sub	x2, x0, #8
	ldr	x2, [x2]
	sub	x2, x2, #1
	sub	x3, x0, #8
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
	b	.L1782
.L1790:
	sub	x0, x0, #56
.L1791:
	ldr	x1, [x0]
	cbz	w1, .L1793
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #56]
	add	x1, x1, #1
	str	x1, [x0, #56]
	b	.L1791
.L1793:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x1, x0, #80
	b	.L1778
.L1794:
	ldr	x0, [x1, #64]
	sub	x0, x0, #1
	str	x0, [x1, #64]
.L1795:
	ldr	x0, [x1, #24]
	cbz	w0, .L1797
	sub	x0, x0, #1
	str	x0, [x1, #24]
	b	.L1795
.L1797:
	add	x0, x0, #1
	str	x0, [x1, #24]
	b	.L1758
.L1798:
	mov	x17, x2
	mov	x2, x0
	mov	x0, x17
	add	x2, x2, #1
	str	x2, [x1]
.L1800:
	ldr	x1, [x0]
	sub	x2, x0, #64
	cbz	w1, .L1802
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #64
	ldr	x1, [x1]
	sub	x1, x1, #1
	sub	x2, x0, #64
	str	x1, [x2]
	b	.L1800
.L1802:
	mov	x17, x0
	mov	x0, x1
	mov	x1, x17
	mov	x17, x2
	mov	x2, x0
	mov	x0, x17
	add	x2, x2, #1
	str	x2, [x1]
.L1804:
	ldr	x1, [x0]
	cbz	w1, .L1903
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #64]
	sub	x1, x1, #1
	str	x1, [x0, #64]
	add	x0, x0, #72
.L1806:
	ldr	x1, [x0]
	cbz	w1, .L1811
	add	x0, x0, #48
.L1808:
	ldr	x1, [x0]
	cbz	w1, .L1810
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #16]
	add	x1, x1, #1
	str	x1, [x0, #16]
	b	.L1808
.L1810:
	add	x0, x0, #24
	b	.L1806
.L1811:
	sub	x0, x0, #72
.L1812:
	ldr	x1, [x0]
	add	x2, x0, #8
	cbz	w1, .L1828
.L1813:
	ldr	x2, [x0, #8]
	cbz	w2, .L1815
	sub	x2, x2, #1
	str	x2, [x0, #8]
	b	.L1813
.L1815:
	sub	x1, x1, #1
	str	x1, [x0]
	add	x1, x0, #64
.L1816:
	ldr	x2, [x1]
	sub	x0, x1, #56
	cbnz	w2, .L1820
.L1817:
	ldr	x1, [x0]
	cbz	w1, .L1819
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #56]
	add	x1, x1, #1
	str	x1, [x0, #56]
	b	.L1817
.L1819:
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	sub	x0, x0, #80
	b	.L1812
.L1820:
	sub	x2, x2, #1
	str	x2, [x1]
	sub	x2, x1, #64
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
.L1821:
	ldr	x1, [x0]
	sub	x2, x0, #8
	cbz	w1, .L1823
	sub	x2, x0, #8
	ldr	x2, [x2]
	sub	x2, x2, #1
	sub	x3, x0, #8
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #16
	ldr	x1, [x2]
	add	x1, x1, #1
	str	x1, [x2]
	b	.L1821
.L1823:
	mov	x0, x2
.L1824:
	ldr	x1, [x0]
	cbz	w1, .L1826
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1824
.L1826:
	add	x0, x0, #64
	mov	x1, x0
	b	.L1816
.L1828:
	mov	x1, x0
	mov	x0, x2
	ldr	x2, [x1, #8]
	add	x2, x2, #5
	str	x2, [x1, #8]
.L1830:
	ldr	x1, [x0]
	cbz	w1, .L1835
	sub	x1, x1, #1
	str	x1, [x0]
.L1832:
	ldr	x1, [x0]
	add	x2, x0, #72
	cbz	w1, .L1834
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L1832
.L1834:
	mov	x0, x2
	b	.L1830
.L1835:
	ldr	x1, [x0, #40]
	add	x1, x1, #1
	str	x1, [x0, #40]
	ldr	x1, [x0, #256]
	add	x1, x1, #1
	str	x1, [x0, #256]
	add	x0, x0, #208
.L1836:
	ldr	x1, [x0]
	cbz	w1, .L1838
	sub	x0, x0, #72
	b	.L1836
.L1838:
	add	x0, x0, #72
.L1839:
	ldr	x1, [x0]
	cbz	w1, .L1889
	add	x0, x0, #48
.L1841:
	ldr	x1, [x0]
	cbz	w1, .L1843
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x2, x0, #48
	ldr	x1, [x2]
	sub	x1, x1, #1
	str	x1, [x2]
	b	.L1841
.L1843:
	add	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #48
.L1844:
	ldr	x2, [x1]
	add	x0, x1, #64
	cbz	w2, .L1860
	sub	x2, x2, #1
	str	x2, [x1]
	ldr	x2, [x1, #48]
	sub	x2, x2, #1
	str	x2, [x1, #48]
.L1846:
	ldr	x1, [x0]
	sub	x2, x0, #64
	cbz	w1, .L1848
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #64
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #64
	str	x1, [x2]
	b	.L1846
.L1848:
	mov	x0, x2
.L1849:
	ldr	x1, [x0]
	cbz	w1, .L1859
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #64]
	add	x1, x1, #1
	str	x1, [x0, #64]
	sub	x0, x0, #72
.L1851:
	ldr	x1, [x0]
	cbnz	w1, .L1858
.L1852:
	ldr	x1, [x0, #32]
	cbz	w1, .L1854
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1852
.L1854:
	add	x1, x1, #1
	str	x1, [x0, #32]
	add	x0, x0, #72
.L1855:
	ldr	x1, [x0]
	cbz	w1, .L1857
	add	x0, x0, #72
	b	.L1855
.L1857:
	ldr	x1, [x0, #8]
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1849
.L1858:
	sub	x0, x0, #72
	b	.L1851
.L1859:
	mov	x1, x0
	b	.L1844
.L1860:
	add	x2, x2, #1
	str	x2, [x1]
.L1861:
	ldr	x1, [x0]
	sub	x2, x0, #64
	cbz	w1, .L1863
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #64
	ldr	x1, [x1]
	sub	x1, x1, #1
	sub	x2, x0, #64
	str	x1, [x2]
	b	.L1861
.L1863:
	mov	x17, x0
	mov	x0, x1
	mov	x1, x17
	mov	x17, x2
	mov	x2, x0
	mov	x0, x17
	add	x2, x2, #1
	str	x2, [x1]
.L1865:
	ldr	x1, [x0]
	cbz	w1, .L1882
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #64]
	sub	x1, x1, #1
	str	x1, [x0, #64]
	add	x0, x0, #48
.L1867:
	ldr	x1, [x0]
	sub	x2, x0, #48
	cbz	w1, .L1869
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x1, x0, #48
	ldr	x1, [x1]
	add	x1, x1, #1
	sub	x2, x0, #48
	str	x1, [x2]
	b	.L1867
.L1869:
	mov	x0, x2
.L1870:
	ldr	x1, [x0]
	cbz	w1, .L1865
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #48]
	add	x1, x1, #1
	str	x1, [x0, #48]
	sub	x0, x0, #72
.L1872:
	ldr	x1, [x0]
	cbnz	w1, .L1881
.L1873:
	ldr	x1, [x0, #24]
	cbz	w1, .L1875
	sub	x1, x1, #1
	str	x1, [x0, #24]
	b	.L1873
.L1875:
	add	x1, x1, #1
	str	x1, [x0, #24]
	add	x0, x0, #72
.L1876:
	ldr	x1, [x0]
	cbnz	w1, .L1880
.L1877:
	ldr	x1, [x0, #8]
	cbz	w1, .L1879
	sub	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1877
.L1879:
	add	x1, x1, #1
	str	x1, [x0, #8]
	b	.L1870
.L1880:
	add	x0, x0, #72
	b	.L1876
.L1881:
	sub	x0, x0, #72
	b	.L1872
.L1882:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
.L1883:
	ldr	x1, [x0]
	cbz	w1, .L1888
	sub	x1, x1, #1
	str	x1, [x0]
	sub	x0, x0, #8
.L1885:
	ldr	x1, [x0]
	cbz	w1, .L1887
	add	x0, x0, #72
	b	.L1885
.L1887:
	sub	x0, x0, #64
	b	.L1883
.L1888:
	add	x0, x0, #64
	b	.L1839
.L1889:
	sub	x0, x0, #72
.L1890:
	ldr	x1, [x0]
	cbnz	w1, .L1902
.L1891:
	ldr	x1, [x0, #32]
	cbz	w1, .L1893
	sub	x1, x1, #1
	str	x1, [x0, #32]
	b	.L1891
.L1893:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x2, x1, #4
	str	x2, [x0]
	add	x1, x1, #5
	str	x1, [x0]
.L1894:
	ldr	x1, [x0]
	cbz	w1, .L1899
	sub	x1, x1, #1
	str	x1, [x0]
.L1896:
	ldr	x1, [x0]
	add	x2, x0, #72
	cbz	w1, .L1898
	sub	x1, x1, #1
	str	x1, [x0]
	ldr	x1, [x0, #72]
	add	x1, x1, #1
	str	x1, [x0, #72]
	b	.L1896
.L1898:
	mov	x0, x2
	b	.L1894
.L1899:
	ldr	x1, [x0, #40]
	sub	x1, x1, #1
	str	x1, [x0, #40]
	ldr	x1, [x0, #256]
	sub	x1, x1, #1
	str	x1, [x0, #256]
	add	x0, x0, #208
.L1900:
	ldr	x1, [x0]
	cbz	w1, .L1804
	sub	x0, x0, #72
	b	.L1900
.L1902:
	sub	x0, x0, #72
	b	.L1890
.L1903:
	add	x0, x0, #24
	b	.L33
.L1904:
	sub	x0, x0, #72
	b	.L40
.L1905:
	mov	w0, #0
	ldr	x19, [x29, 4120]
	ldr	x20, [x29, 4112]
	ldp	x29, x30, [sp], 16
	mov	x16, #4112
	add	sp, sp, x16
	ret
.L1907:
	sub	x0, x0, #72
	b	.L17
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
