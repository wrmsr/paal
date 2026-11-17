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
	add	x1, x0, #8
	ldr	x0, [x1]
	add	x0, x0, #7
	str	x0, [x1]
	add	x0, x29, #16
	add	x0, x0, #16
	ldr	x1, [x0]
	add	x1, x1, #10
	str	x1, [x0]
.L1:
	ldr	x1, [x0]
	cbz	w1, .L3
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #5
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L1
.L3:
	add	x1, x1, #7
	str	x1, [x0]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #10
	str	x1, [x0]
.L4:
	ldr	x1, [x0]
	cbz	w1, .L6
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #5
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L4
.L6:
	add	x1, x1, #10
	str	x1, [x0]
	ldr	x1, [x0, #8]
	add	x1, x1, #9
	str	x1, [x0, #8]
	add	x0, x0, #24
	ldr	x1, [x0]
	add	x1, x1, #8
	str	x1, [x0]
.L7:
	ldr	x1, [x0]
	cbz	w1, .L9
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #4
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L7
.L9:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #14
	str	x1, [x0]
.L10:
	ldr	x1, [x0]
	cbz	w1, .L12
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #7
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L10
.L12:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #11
	str	x1, [x0]
.L13:
	ldr	x1, [x0]
	cbz	w1, .L15
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #10
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L13
.L15:
	add	x1, x1, #2
	str	x1, [x0]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #19
	str	x1, [x0]
.L16:
	ldr	x1, [x0]
	cbz	w1, .L18
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #6
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L16
.L18:
	add	x1, x1, #2
	str	x1, [x0]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #19
	str	x1, [x0]
.L19:
	ldr	x1, [x0]
	cbz	w1, .L21
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #6
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L19
.L21:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #12
	str	x1, [x0]
.L22:
	ldr	x1, [x0]
	cbz	w1, .L24
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #9
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L22
.L24:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #10
	str	x1, [x0]
.L25:
	ldr	x1, [x0]
	cbz	w1, .L27
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #10
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L25
.L27:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #19
	str	x1, [x0]
.L28:
	ldr	x1, [x0]
	cbz	w1, .L30
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #6
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L28
.L30:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #8
	str	x1, [x0]
.L31:
	ldr	x1, [x0]
	cbz	w1, .L33
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #4
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L31
.L33:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #11
	str	x1, [x0]
.L34:
	ldr	x1, [x0]
	cbz	w1, .L36
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #10
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L34
.L36:
	add	x1, x1, #2
	str	x1, [x0]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #10
	str	x1, [x0]
.L37:
	ldr	x1, [x0]
	cbz	w1, .L39
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #10
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L37
.L39:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #8
	str	x1, [x0]
.L40:
	ldr	x1, [x0]
	cbz	w1, .L42
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #4
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L40
.L42:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #14
	str	x1, [x0]
.L43:
	ldr	x1, [x0]
	cbz	w1, .L45
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #7
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L43
.L45:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #10
	str	x1, [x0]
.L46:
	ldr	x1, [x0]
	cbz	w1, .L48
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #10
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L46
.L48:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #10
	str	x1, [x0]
.L49:
	ldr	x1, [x0]
	cbz	w1, .L51
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #10
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L49
.L51:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #19
	str	x1, [x0]
.L52:
	ldr	x1, [x0]
	cbz	w1, .L54
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #6
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L52
.L54:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #8
	str	x1, [x0]
.L55:
	ldr	x1, [x0]
	cbz	w1, .L57
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #4
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L55
.L57:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #11
	str	x1, [x0]
.L58:
	ldr	x1, [x0]
	cbz	w1, .L60
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #10
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L58
.L60:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #11
	str	x1, [x0]
.L61:
	ldr	x1, [x0]
	cbz	w1, .L63
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #10
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L61
.L63:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #8
	str	x1, [x0]
.L64:
	ldr	x1, [x0]
	cbz	w1, .L66
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #4
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L64
.L66:
	add	x1, x1, #2
	str	x1, [x0]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #19
	str	x1, [x0]
.L67:
	ldr	x1, [x0]
	cbz	w1, .L69
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #6
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L67
.L69:
	add	x1, x1, #4
	str	x1, [x0]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #10
	str	x1, [x0]
.L70:
	ldr	x1, [x0]
	cbz	w1, .L72
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #10
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L70
.L72:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #10
	str	x1, [x0]
.L73:
	ldr	x1, [x0]
	cbz	w1, .L75
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #10
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L73
.L75:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #8
	str	x1, [x0]
.L76:
	ldr	x1, [x0]
	cbz	w1, .L78
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #4
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L76
.L78:
	add	x1, x1, #2
	str	x1, [x0]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #13
	str	x1, [x0]
.L79:
	ldr	x1, [x0]
	cbz	w1, .L81
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #9
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L79
.L81:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #12
	str	x1, [x0]
.L82:
	ldr	x1, [x0]
	cbz	w1, .L84
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #8
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L82
.L84:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #12
	str	x1, [x0]
.L85:
	ldr	x1, [x0]
	cbz	w1, .L87
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #9
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L85
.L87:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #12
	str	x1, [x0]
.L88:
	ldr	x1, [x0]
	cbz	w1, .L90
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #9
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L88
.L90:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #5
	str	x1, [x0]
.L91:
	ldr	x1, [x0]
	cbz	w1, .L93
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #2
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L91
.L93:
	add	x1, x1, #2
	str	x1, [x0]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #19
	str	x1, [x0]
.L94:
	ldr	x1, [x0]
	cbz	w1, .L96
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #6
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L94
.L96:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #12
	str	x1, [x0]
.L97:
	ldr	x1, [x0]
	cbz	w1, .L99
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #8
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L97
.L99:
	add	x1, x1, #3
	str	x1, [x0]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #13
	str	x1, [x0]
.L100:
	ldr	x1, [x0]
	cbz	w1, .L102
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #8
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L100
.L102:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #10
	str	x1, [x0]
.L103:
	ldr	x1, [x0]
	cbz	w1, .L105
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #10
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L103
.L105:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #8
	str	x1, [x0]
.L106:
	ldr	x1, [x0]
	cbz	w1, .L108
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #4
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L106
.L108:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #11
	str	x1, [x0]
.L109:
	ldr	x1, [x0]
	cbz	w1, .L111
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #10
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L109
.L111:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #11
	str	x1, [x0]
.L112:
	ldr	x1, [x0]
	cbz	w1, .L114
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #10
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L112
.L114:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #10
	str	x1, [x0]
.L115:
	ldr	x1, [x0]
	cbz	w1, .L117
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #10
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L115
.L117:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #8
	str	x1, [x0]
.L118:
	ldr	x1, [x0]
	cbz	w1, .L120
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #4
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L118
.L120:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #10
	str	x1, [x0]
.L121:
	ldr	x1, [x0]
	cbz	w1, .L123
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #10
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L121
.L123:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #11
	str	x1, [x0]
.L124:
	ldr	x1, [x0]
	cbz	w1, .L126
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #10
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L124
.L126:
	add	x1, x1, #2
	str	x1, [x0]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #13
	str	x1, [x0]
.L127:
	ldr	x1, [x0]
	cbz	w1, .L129
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #9
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L127
.L129:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #11
	str	x1, [x0]
.L130:
	ldr	x1, [x0]
	cbz	w1, .L132
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #10
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L130
.L132:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #8
	str	x1, [x0]
.L133:
	ldr	x1, [x0]
	cbz	w1, .L135
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #4
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L133
.L135:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #12
	str	x1, [x0]
.L136:
	ldr	x1, [x0]
	cbz	w1, .L138
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #8
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L136
.L138:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #11
	str	x1, [x0]
.L139:
	ldr	x1, [x0]
	cbz	w1, .L141
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #10
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L139
.L141:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #10
	str	x1, [x0]
.L142:
	ldr	x1, [x0]
	cbz	w1, .L144
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #10
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L142
.L144:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #8
	str	x1, [x0]
.L145:
	ldr	x1, [x0]
	cbz	w1, .L147
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #4
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L145
.L147:
	add	x1, x1, #2
	str	x1, [x0]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #11
	str	x1, [x0]
.L148:
	ldr	x1, [x0]
	cbz	w1, .L150
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #10
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L148
.L150:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #12
	str	x1, [x0]
.L151:
	ldr	x1, [x0]
	cbz	w1, .L153
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #8
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L151
.L153:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #19
	str	x1, [x0]
.L154:
	ldr	x1, [x0]
	cbz	w1, .L156
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #6
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L154
.L156:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #19
	str	x1, [x0]
.L157:
	ldr	x1, [x0]
	cbz	w1, .L159
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #6
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L157
.L159:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #8
	str	x1, [x0]
.L160:
	ldr	x1, [x0]
	cbz	w1, .L162
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #4
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L160
.L162:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #13
	str	x1, [x0]
.L163:
	ldr	x1, [x0]
	cbz	w1, .L165
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #8
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L163
.L165:
	add	x1, x1, #2
	str	x1, [x0]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #19
	str	x1, [x0]
.L166:
	ldr	x1, [x0]
	cbz	w1, .L168
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #6
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L166
.L168:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #8
	str	x1, [x0]
.L169:
	ldr	x1, [x0]
	cbz	w1, .L171
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #4
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L169
.L171:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #12
	str	x1, [x0]
.L172:
	ldr	x1, [x0]
	cbz	w1, .L174
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #8
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L172
.L174:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #19
	str	x1, [x0]
.L175:
	ldr	x1, [x0]
	cbz	w1, .L177
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #6
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L175
.L177:
	add	x1, x1, #1
	str	x1, [x0]
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #11
	str	x1, [x0]
.L178:
	ldr	x1, [x0]
	cbz	w1, .L180
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #10
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L178
.L180:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #13
	str	x1, [x0]
.L181:
	ldr	x1, [x0]
	cbz	w1, .L183
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #9
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L181
.L183:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #11
	str	x1, [x0]
.L184:
	ldr	x1, [x0]
	cbz	w1, .L186
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #10
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L184
.L186:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #10
	str	x1, [x0]
.L187:
	ldr	x1, [x0]
	cbz	w1, .L189
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #10
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L187
.L189:
	add	x0, x0, #8
	ldr	x1, [x0]
	add	x1, x1, #5
	str	x1, [x0]
.L190:
	ldr	x1, [x0]
	cbz	w1, .L192
	sub	x3, x0, #8
	ldr	x2, [x3]
	add	x2, x2, #2
	str	x2, [x3]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L190
.L192:
	add	x1, x1, #13
	str	x1, [x0]
.L193:
	ldr	x1, [x0]
	cbz	w1, .L195
	sub	x0, x0, #8
	b	.L193
.L195:
	add	x0, x0, #32
.L196:
	ldr	x2, [x0]
	mov	x1, x0
	sub	x0, x0, #8
	cbz	w2, .L223
.L197:
	ldr	x1, [x0]
	cbz	w1, .L213
.L198:
	ldr	x1, [x0]
	cbz	w1, .L200
	add	x0, x0, #8
	b	.L198
.L200:
	sub	x19, x0, #16
	ldr	x0, [x19]
	bl	putchar
	ldr	x0, [x19]
	bl	putchar
.L201:
	ldr	x0, [x19]
	cbz	w0, .L203
	sub	x19, x19, #8
	b	.L201
.L203:
	ldr	x0, [x19, #8]
	bl	putchar
	ldr	x0, [x19, #16]
	bl	putchar
	ldr	x0, [x19, #40]
	bl	putchar
	ldr	x0, [x19, #48]
	bl	putchar
	ldr	x0, [x19, #56]
	bl	putchar
	ldr	x0, [x19, #64]
	bl	putchar
	ldr	x0, [x19, #72]
	bl	putchar
	ldr	x0, [x19, #80]
	bl	putchar
	ldr	x0, [x19, #88]
	bl	putchar
	ldr	x0, [x19, #96]
	bl	putchar
	ldr	x0, [x19, #104]
	bl	putchar
	ldr	x0, [x19, #112]
	bl	putchar
	ldr	x0, [x19, #120]
	bl	putchar
	ldr	x0, [x19, #128]
	bl	putchar
	ldr	x0, [x19, #136]
	bl	putchar
	ldr	x0, [x19, #144]
	bl	putchar
	ldr	x0, [x19, #152]
	bl	putchar
	ldr	x0, [x19, #160]
	bl	putchar
	ldr	x0, [x19, #168]
	bl	putchar
	ldr	x0, [x19, #176]
	bl	putchar
	ldr	x0, [x19, #184]
	bl	putchar
	ldr	x0, [x19, #192]
	bl	putchar
	ldr	x0, [x19, #200]
	bl	putchar
	ldr	x0, [x19, #208]
	bl	putchar
	ldr	x0, [x19, #216]
	bl	putchar
	ldr	x0, [x19, #224]
	bl	putchar
	ldr	x0, [x19, #232]
	bl	putchar
	ldr	x0, [x19, #240]
	bl	putchar
	ldr	x0, [x19, #248]
	bl	putchar
	ldr	x0, [x19, #256]
	bl	putchar
	add	x19, x19, #264
	ldr	x0, [x19]
	bl	putchar
.L204:
	ldr	x0, [x19]
	cbz	w0, .L206
	sub	x19, x19, #8
	b	.L204
.L206:
	ldr	x0, [x19, #8]
	bl	putchar
	ldr	x0, [x19, #16]
	bl	putchar
	ldr	x0, [x19, #40]
	bl	putchar
	ldr	x0, [x19, #48]
	bl	putchar
	ldr	x0, [x19, #56]
	bl	putchar
	ldr	x0, [x19, #64]
	bl	putchar
	ldr	x0, [x19, #72]
	bl	putchar
	ldr	x0, [x19, #80]
	bl	putchar
	ldr	x0, [x19, #88]
	bl	putchar
	ldr	x0, [x19, #96]
	bl	putchar
	ldr	x0, [x19, #104]
	bl	putchar
	ldr	x0, [x19, #112]
	bl	putchar
	ldr	x0, [x19, #120]
	bl	putchar
	ldr	x0, [x19, #128]
	bl	putchar
	ldr	x0, [x19, #136]
	bl	putchar
	ldr	x0, [x19, #144]
	bl	putchar
	ldr	x0, [x19, #152]
	bl	putchar
	ldr	x0, [x19, #160]
	bl	putchar
	ldr	x0, [x19, #264]
	bl	putchar
	ldr	x0, [x19, #272]
	bl	putchar
	ldr	x0, [x19, #280]
	bl	putchar
	ldr	x0, [x19, #288]
	bl	putchar
	ldr	x0, [x19, #296]
	bl	putchar
	ldr	x0, [x19, #304]
	bl	putchar
	ldr	x0, [x19, #312]
	bl	putchar
	ldr	x0, [x19, #320]
	bl	putchar
	ldr	x0, [x19, #328]
	bl	putchar
	ldr	x0, [x19, #336]
	bl	putchar
	ldr	x0, [x19, #344]
	bl	putchar
	ldr	x0, [x19, #352]
	bl	putchar
	ldr	x0, [x19, #360]
	bl	putchar
	ldr	x0, [x19, #368]
	bl	putchar
	ldr	x0, [x19, #376]
	bl	putchar
	ldr	x0, [x19, #384]
	bl	putchar
	ldr	x0, [x19, #392]
	bl	putchar
	ldr	x0, [x19, #400]
	bl	putchar
	ldr	x0, [x19, #408]
	bl	putchar
	ldr	x0, [x19, #416]
	bl	putchar
	ldr	x0, [x19, #424]
	bl	putchar
	ldr	x0, [x19, #432]
	bl	putchar
	ldr	x0, [x19, #440]
	bl	putchar
	ldr	x0, [x19, #448]
	bl	putchar
	ldr	x0, [x19, #456]
	bl	putchar
	ldr	x0, [x19, #464]
	bl	putchar
	ldr	x0, [x19, #472]
	bl	putchar
	ldr	x0, [x19, #480]
	bl	putchar
	ldr	x0, [x19, #488]
	bl	putchar
	ldr	x0, [x19, #496]
	bl	putchar
	ldr	x0, [x19, #504]
	bl	putchar
	ldr	x0, [x19, #512]
	bl	putchar
	ldr	x0, [x19, #520]
	bl	putchar
	add	x19, x19, #528
	ldr	x0, [x19]
	bl	putchar
.L207:
	ldr	x0, [x19]
	cbz	w0, .L209
	sub	x19, x19, #8
	b	.L207
.L209:
	ldr	x0, [x19, #16]
	sub	x0, x0, #1
	str	x0, [x19, #16]
	ldr	x0, [x19, #8]
	bl	putchar
	ldr	x0, [x19, #16]
	bl	putchar
	ldr	x0, [x19, #40]
	bl	putchar
	ldr	x0, [x19, #48]
	bl	putchar
	ldr	x0, [x19, #56]
	bl	putchar
	ldr	x0, [x19, #64]
	bl	putchar
	ldr	x0, [x19, #72]
	bl	putchar
	ldr	x0, [x19, #80]
	bl	putchar
	ldr	x0, [x19, #88]
	bl	putchar
	ldr	x0, [x19, #96]
	bl	putchar
	ldr	x0, [x19, #104]
	bl	putchar
	ldr	x0, [x19, #112]
	bl	putchar
	ldr	x0, [x19, #120]
	bl	putchar
	ldr	x0, [x19, #128]
	bl	putchar
	ldr	x0, [x19, #136]
	bl	putchar
	ldr	x0, [x19, #144]
	bl	putchar
	ldr	x0, [x19, #152]
	bl	putchar
	ldr	x0, [x19, #160]
	bl	putchar
	ldr	x0, [x19, #168]
	bl	putchar
	ldr	x0, [x19, #176]
	bl	putchar
	ldr	x0, [x19, #184]
	bl	putchar
	ldr	x0, [x19, #192]
	bl	putchar
	ldr	x0, [x19, #200]
	bl	putchar
	ldr	x0, [x19, #208]
	bl	putchar
	ldr	x0, [x19, #216]
	bl	putchar
	ldr	x0, [x19, #224]
	bl	putchar
	ldr	x0, [x19, #232]
	bl	putchar
	ldr	x0, [x19, #240]
	bl	putchar
	ldr	x0, [x19, #248]
	bl	putchar
	add	x19, x19, #256
	ldr	x0, [x19]
	bl	putchar
.L210:
	ldr	x0, [x19]
	cbz	w0, .L212
	sub	x19, x19, #8
	b	.L210
.L212:
	add	x0, x19, #24
	ldr	x1, [x0]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L197
.L213:
	add	x1, x1, #10
	str	x1, [x0]
	sub	x2, x0, #8
	ldr	x1, [x2]
	add	x1, x1, #10
	str	x1, [x2]
	sub	x0, x0, #16
	ldr	x1, [x0]
	sub	x1, x1, #1
	str	x1, [x0]
.L214:
	ldr	x1, [x0]
	cbz	w1, .L216
	add	x0, x0, #8
	b	.L214
.L216:
	sub	x19, x0, #8
	ldr	x0, [x19]
	bl	putchar
.L217:
	ldr	x0, [x19]
	cbz	w0, .L219
	sub	x19, x19, #8
	b	.L217
.L219:
	ldr	x0, [x19, #8]
	bl	putchar
	ldr	x0, [x19, #16]
	bl	putchar
	ldr	x0, [x19, #40]
	bl	putchar
	ldr	x0, [x19, #48]
	bl	putchar
	ldr	x0, [x19, #56]
	bl	putchar
	ldr	x0, [x19, #64]
	bl	putchar
	ldr	x0, [x19, #72]
	bl	putchar
	ldr	x0, [x19, #80]
	bl	putchar
	ldr	x0, [x19, #88]
	bl	putchar
	ldr	x0, [x19, #96]
	bl	putchar
	ldr	x0, [x19, #104]
	bl	putchar
	ldr	x0, [x19, #112]
	bl	putchar
	ldr	x0, [x19, #120]
	bl	putchar
	ldr	x0, [x19, #128]
	bl	putchar
	ldr	x0, [x19, #136]
	bl	putchar
	ldr	x0, [x19, #144]
	bl	putchar
	ldr	x0, [x19, #152]
	bl	putchar
	ldr	x0, [x19, #160]
	bl	putchar
	ldr	x0, [x19, #168]
	bl	putchar
	ldr	x0, [x19, #176]
	bl	putchar
	ldr	x0, [x19, #184]
	bl	putchar
	ldr	x0, [x19, #192]
	bl	putchar
	ldr	x0, [x19, #200]
	bl	putchar
	ldr	x0, [x19, #208]
	bl	putchar
	ldr	x0, [x19, #216]
	bl	putchar
	ldr	x0, [x19, #224]
	bl	putchar
	ldr	x0, [x19, #232]
	bl	putchar
	ldr	x0, [x19, #240]
	bl	putchar
	ldr	x0, [x19, #248]
	bl	putchar
	add	x19, x19, #256
	ldr	x0, [x19]
	bl	putchar
.L220:
	ldr	x0, [x19]
	cbz	w0, .L222
	sub	x19, x19, #8
	b	.L220
.L222:
	add	x0, x19, #32
	ldr	x1, [x0]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L196
.L223:
	mov	x17, x1
	mov	x1, x2
	mov	x2, x17
	add	x1, x1, #1
	str	x1, [x2]
	sub	x1, x2, #8
	ldr	x1, [x1]
	sub	x1, x1, #2
	sub	x2, x2, #8
	str	x1, [x2]
.L225:
	ldr	x1, [x0]
	cbz	w1, .L241
.L226:
	ldr	x1, [x0]
	cbz	w1, .L228
	add	x0, x0, #8
	b	.L226
.L228:
	sub	x19, x0, #16
	ldr	x0, [x19]
	bl	putchar
	ldr	x0, [x19]
	bl	putchar
.L229:
	ldr	x0, [x19]
	cbz	w0, .L231
	sub	x19, x19, #8
	b	.L229
.L231:
	ldr	x0, [x19, #16]
	bl	putchar
	ldr	x0, [x19, #40]
	bl	putchar
	ldr	x0, [x19, #48]
	bl	putchar
	ldr	x0, [x19, #56]
	bl	putchar
	ldr	x0, [x19, #64]
	bl	putchar
	ldr	x0, [x19, #72]
	bl	putchar
	ldr	x0, [x19, #80]
	bl	putchar
	ldr	x0, [x19, #88]
	bl	putchar
	ldr	x0, [x19, #96]
	bl	putchar
	ldr	x0, [x19, #104]
	bl	putchar
	ldr	x0, [x19, #112]
	bl	putchar
	ldr	x0, [x19, #120]
	bl	putchar
	ldr	x0, [x19, #128]
	bl	putchar
	ldr	x0, [x19, #136]
	bl	putchar
	ldr	x0, [x19, #144]
	bl	putchar
	ldr	x0, [x19, #152]
	bl	putchar
	ldr	x0, [x19, #160]
	bl	putchar
	ldr	x0, [x19, #168]
	bl	putchar
	ldr	x0, [x19, #176]
	bl	putchar
	ldr	x0, [x19, #184]
	bl	putchar
	ldr	x0, [x19, #192]
	bl	putchar
	ldr	x0, [x19, #200]
	bl	putchar
	ldr	x0, [x19, #208]
	bl	putchar
	ldr	x0, [x19, #216]
	bl	putchar
	ldr	x0, [x19, #224]
	bl	putchar
	ldr	x0, [x19, #232]
	bl	putchar
	ldr	x0, [x19, #240]
	bl	putchar
	ldr	x0, [x19, #248]
	bl	putchar
	ldr	x0, [x19, #256]
	bl	putchar
	add	x19, x19, #264
	ldr	x0, [x19]
	bl	putchar
.L232:
	ldr	x0, [x19]
	cbz	w0, .L234
	sub	x19, x19, #8
	b	.L232
.L234:
	ldr	x0, [x19, #16]
	bl	putchar
	ldr	x0, [x19, #40]
	bl	putchar
	ldr	x0, [x19, #48]
	bl	putchar
	ldr	x0, [x19, #56]
	bl	putchar
	ldr	x0, [x19, #64]
	bl	putchar
	ldr	x0, [x19, #72]
	bl	putchar
	ldr	x0, [x19, #80]
	bl	putchar
	ldr	x0, [x19, #88]
	bl	putchar
	ldr	x0, [x19, #96]
	bl	putchar
	ldr	x0, [x19, #104]
	bl	putchar
	ldr	x0, [x19, #112]
	bl	putchar
	ldr	x0, [x19, #120]
	bl	putchar
	ldr	x0, [x19, #128]
	bl	putchar
	ldr	x0, [x19, #136]
	bl	putchar
	ldr	x0, [x19, #144]
	bl	putchar
	ldr	x0, [x19, #152]
	bl	putchar
	ldr	x0, [x19, #160]
	bl	putchar
	ldr	x0, [x19, #264]
	bl	putchar
	ldr	x0, [x19, #272]
	bl	putchar
	ldr	x0, [x19, #280]
	bl	putchar
	ldr	x0, [x19, #288]
	bl	putchar
	ldr	x0, [x19, #296]
	bl	putchar
	ldr	x0, [x19, #304]
	bl	putchar
	ldr	x0, [x19, #312]
	bl	putchar
	ldr	x0, [x19, #320]
	bl	putchar
	ldr	x0, [x19, #328]
	bl	putchar
	ldr	x0, [x19, #336]
	bl	putchar
	ldr	x0, [x19, #344]
	bl	putchar
	ldr	x0, [x19, #352]
	bl	putchar
	ldr	x0, [x19, #360]
	bl	putchar
	ldr	x0, [x19, #368]
	bl	putchar
	ldr	x0, [x19, #376]
	bl	putchar
	ldr	x0, [x19, #384]
	bl	putchar
	ldr	x0, [x19, #392]
	bl	putchar
	ldr	x0, [x19, #400]
	bl	putchar
	ldr	x0, [x19, #408]
	bl	putchar
	ldr	x0, [x19, #416]
	bl	putchar
	ldr	x0, [x19, #424]
	bl	putchar
	ldr	x0, [x19, #432]
	bl	putchar
	ldr	x0, [x19, #440]
	bl	putchar
	ldr	x0, [x19, #448]
	bl	putchar
	ldr	x0, [x19, #456]
	bl	putchar
	ldr	x0, [x19, #464]
	bl	putchar
	ldr	x0, [x19, #472]
	bl	putchar
	ldr	x0, [x19, #480]
	bl	putchar
	ldr	x0, [x19, #488]
	bl	putchar
	ldr	x0, [x19, #496]
	bl	putchar
	ldr	x0, [x19, #504]
	bl	putchar
	ldr	x0, [x19, #512]
	bl	putchar
	ldr	x0, [x19, #520]
	bl	putchar
	add	x19, x19, #528
	ldr	x0, [x19]
	bl	putchar
.L235:
	ldr	x0, [x19]
	cbz	w0, .L237
	sub	x19, x19, #8
	b	.L235
.L237:
	ldr	x0, [x19, #16]
	sub	x0, x0, #1
	str	x0, [x19, #16]
	bl	putchar
	ldr	x0, [x19, #40]
	bl	putchar
	ldr	x0, [x19, #48]
	bl	putchar
	ldr	x0, [x19, #56]
	bl	putchar
	ldr	x0, [x19, #64]
	bl	putchar
	ldr	x0, [x19, #72]
	bl	putchar
	ldr	x0, [x19, #80]
	bl	putchar
	ldr	x0, [x19, #88]
	bl	putchar
	ldr	x0, [x19, #96]
	bl	putchar
	ldr	x0, [x19, #104]
	bl	putchar
	ldr	x0, [x19, #112]
	bl	putchar
	ldr	x0, [x19, #120]
	bl	putchar
	ldr	x0, [x19, #128]
	bl	putchar
	ldr	x0, [x19, #136]
	bl	putchar
	ldr	x0, [x19, #144]
	bl	putchar
	ldr	x0, [x19, #152]
	bl	putchar
	ldr	x0, [x19, #160]
	bl	putchar
	ldr	x0, [x19, #168]
	bl	putchar
	ldr	x0, [x19, #176]
	bl	putchar
	ldr	x0, [x19, #184]
	bl	putchar
	ldr	x0, [x19, #192]
	bl	putchar
	ldr	x0, [x19, #200]
	bl	putchar
	ldr	x0, [x19, #208]
	bl	putchar
	ldr	x0, [x19, #216]
	bl	putchar
	ldr	x0, [x19, #224]
	bl	putchar
	ldr	x0, [x19, #232]
	bl	putchar
	ldr	x0, [x19, #240]
	bl	putchar
	ldr	x0, [x19, #248]
	bl	putchar
	add	x19, x19, #256
	ldr	x0, [x19]
	bl	putchar
.L238:
	ldr	x0, [x19]
	cbz	w0, .L240
	sub	x19, x19, #8
	b	.L238
.L240:
	add	x0, x19, #24
	ldr	x1, [x0]
	sub	x1, x1, #1
	str	x1, [x0]
	b	.L225
.L241:
	add	x1, x1, #1
	str	x1, [x0]
.L242:
	ldr	x1, [x0]
	cbz	w1, .L244
	add	x0, x0, #8
	b	.L242
.L244:
	sub	x19, x0, #8
	ldr	x0, [x19]
	bl	putchar
.L245:
	ldr	x0, [x19]
	cbz	w0, .L247
	sub	x19, x19, #8
	b	.L245
.L247:
	mov	x20, x19
	ldr	x0, [x20, #16]
	bl	putchar
	ldr	x0, [x20, #40]
	bl	putchar
	ldr	x0, [x20, #48]
	bl	putchar
	ldr	x0, [x20, #56]
	bl	putchar
	ldr	x0, [x20, #64]
	bl	putchar
	ldr	x0, [x20, #72]
	bl	putchar
	ldr	x0, [x20, #80]
	bl	putchar
	ldr	x0, [x20, #88]
	bl	putchar
	ldr	x0, [x20, #104]
	bl	putchar
	ldr	x0, [x20, #112]
	bl	putchar
	ldr	x0, [x20, #120]
	bl	putchar
	ldr	x0, [x20, #128]
	bl	putchar
	ldr	x0, [x20, #136]
	bl	putchar
	ldr	x0, [x20, #144]
	bl	putchar
	ldr	x0, [x20, #152]
	bl	putchar
	ldr	x0, [x20, #160]
	bl	putchar
	ldr	x0, [x20, #168]
	bl	putchar
	ldr	x0, [x20, #176]
	bl	putchar
	ldr	x0, [x20, #184]
	bl	putchar
	ldr	x0, [x20, #192]
	bl	putchar
	ldr	x0, [x20, #200]
	bl	putchar
	ldr	x0, [x20, #208]
	bl	putchar
	ldr	x0, [x20, #216]
	bl	putchar
	add	x19, x20, #224
	ldr	x0, [x19]
	bl	putchar
	ldr	x0, [x20, #232]
	bl	putchar
	ldr	x0, [x20, #240]
	bl	putchar
	ldr	x0, [x20, #248]
	bl	putchar
	ldr	x0, [x20, #256]
	bl	putchar
	ldr	x0, [x19]
	bl	putchar
.L249:
	ldr	x0, [x19]
	cbz	w0, .L251
	add	x19, x19, #8
	b	.L249
.L251:
	sub	x19, x19, #16
	ldr	x0, [x19]
	bl	putchar
	ldr	x0, [x19]
	bl	putchar
.L252:
	ldr	x0, [x19]
	cbz	w0, .L254
	sub	x19, x19, #8
	b	.L252
.L254:
	ldr	x0, [x19, #16]
	bl	putchar
	ldr	x0, [x19, #40]
	bl	putchar
	ldr	x0, [x19, #48]
	bl	putchar
	ldr	x0, [x19, #56]
	bl	putchar
	ldr	x0, [x19, #64]
	bl	putchar
	ldr	x0, [x19, #72]
	bl	putchar
	ldr	x0, [x19, #80]
	bl	putchar
	ldr	x0, [x19, #88]
	bl	putchar
	ldr	x0, [x19, #104]
	bl	putchar
	ldr	x0, [x19, #112]
	bl	putchar
	ldr	x0, [x19, #120]
	bl	putchar
	ldr	x0, [x19, #128]
	bl	putchar
	ldr	x0, [x19, #136]
	bl	putchar
	ldr	x0, [x19, #144]
	bl	putchar
	ldr	x0, [x19, #152]
	bl	putchar
	ldr	x0, [x19, #160]
	bl	putchar
	ldr	x0, [x19, #168]
	bl	putchar
	ldr	x0, [x19, #176]
	bl	putchar
	ldr	x0, [x19, #184]
	bl	putchar
	ldr	x0, [x19, #192]
	bl	putchar
	ldr	x0, [x19, #200]
	bl	putchar
	ldr	x0, [x19, #208]
	bl	putchar
	ldr	x0, [x19, #216]
	bl	putchar
	ldr	x0, [x19, #224]
	bl	putchar
	ldr	x0, [x19, #232]
	bl	putchar
	ldr	x0, [x19, #240]
	bl	putchar
	ldr	x0, [x19, #248]
	bl	putchar
	ldr	x0, [x19, #256]
	bl	putchar
	add	x19, x19, #264
	ldr	x0, [x19]
	bl	putchar
.L255:
	ldr	x0, [x19]
	cbz	w0, .L257
	sub	x19, x19, #8
	b	.L255
.L257:
	ldr	x0, [x19, #16]
	bl	putchar
	ldr	x0, [x19, #40]
	bl	putchar
	ldr	x0, [x19, #48]
	bl	putchar
	ldr	x0, [x19, #56]
	bl	putchar
	ldr	x0, [x19, #64]
	bl	putchar
	ldr	x0, [x19, #72]
	bl	putchar
	ldr	x0, [x19, #80]
	bl	putchar
	ldr	x0, [x19, #88]
	bl	putchar
	ldr	x0, [x19, #104]
	bl	putchar
	ldr	x0, [x19, #112]
	bl	putchar
	ldr	x0, [x19, #120]
	bl	putchar
	ldr	x0, [x19, #128]
	bl	putchar
	ldr	x0, [x19, #136]
	bl	putchar
	ldr	x0, [x19, #144]
	bl	putchar
	ldr	x0, [x19, #152]
	bl	putchar
	ldr	x0, [x19, #160]
	bl	putchar
	ldr	x0, [x19, #264]
	bl	putchar
	ldr	x0, [x19, #272]
	bl	putchar
	ldr	x0, [x19, #280]
	bl	putchar
	ldr	x0, [x19, #288]
	bl	putchar
	ldr	x0, [x19, #296]
	bl	putchar
	ldr	x0, [x19, #304]
	bl	putchar
	ldr	x0, [x19, #312]
	bl	putchar
	ldr	x0, [x19, #320]
	bl	putchar
	ldr	x0, [x19, #328]
	bl	putchar
	ldr	x0, [x19, #336]
	bl	putchar
	ldr	x0, [x19, #344]
	bl	putchar
	ldr	x0, [x19, #352]
	bl	putchar
	ldr	x0, [x19, #360]
	bl	putchar
	ldr	x0, [x19, #368]
	bl	putchar
	ldr	x0, [x19, #376]
	bl	putchar
	ldr	x0, [x19, #384]
	bl	putchar
	ldr	x0, [x19, #392]
	bl	putchar
	ldr	x0, [x19, #400]
	bl	putchar
	ldr	x0, [x19, #408]
	bl	putchar
	ldr	x0, [x19, #416]
	bl	putchar
	ldr	x0, [x19, #424]
	bl	putchar
	ldr	x0, [x19, #432]
	bl	putchar
	ldr	x0, [x19, #440]
	bl	putchar
	ldr	x0, [x19, #448]
	bl	putchar
	ldr	x0, [x19, #456]
	bl	putchar
	ldr	x0, [x19, #464]
	bl	putchar
	ldr	x0, [x19, #472]
	bl	putchar
	ldr	x0, [x19, #480]
	bl	putchar
	ldr	x0, [x19, #488]
	bl	putchar
	ldr	x0, [x19, #496]
	bl	putchar
	ldr	x0, [x19, #504]
	bl	putchar
	ldr	x0, [x19, #512]
	bl	putchar
	ldr	x0, [x19, #520]
	bl	putchar
	add	x19, x19, #528
	ldr	x0, [x19]
	bl	putchar
.L258:
	ldr	x0, [x19]
	cbz	w0, .L260
	add	x19, x19, #8
	b	.L258
.L260:
	sub	x0, x19, #32
	ldr	x0, [x0]
	bl	putchar
	sub	x0, x19, #48
	ldr	x0, [x0]
	bl	putchar
	sub	x19, x19, #72
	ldr	x0, [x19]
	bl	putchar
.L261:
	ldr	x0, [x19]
	cbz	w0, .L263
	sub	x19, x19, #8
	b	.L261
.L263:
	ldr	x0, [x19, #40]
	bl	putchar
	ldr	x0, [x19, #48]
	bl	putchar
	ldr	x0, [x19, #56]
	bl	putchar
	ldr	x0, [x19, #64]
	bl	putchar
	ldr	x0, [x19, #72]
	bl	putchar
	ldr	x0, [x19, #80]
	bl	putchar
	ldr	x0, [x19, #88]
	bl	putchar
	ldr	x0, [x19, #96]
	bl	putchar
	ldr	x0, [x19, #104]
	bl	putchar
	ldr	x0, [x19, #112]
	bl	putchar
	ldr	x0, [x19, #120]
	bl	putchar
	ldr	x0, [x19, #128]
	bl	putchar
	ldr	x0, [x19, #136]
	bl	putchar
	ldr	x0, [x19, #144]
	bl	putchar
	ldr	x0, [x19, #152]
	bl	putchar
	ldr	x0, [x19, #160]
	bl	putchar
	ldr	x0, [x19, #168]
	bl	putchar
	ldr	x0, [x19, #176]
	bl	putchar
	ldr	x0, [x19, #184]
	bl	putchar
	ldr	x0, [x19, #192]
	bl	putchar
	ldr	x0, [x19, #200]
	bl	putchar
	ldr	x0, [x19, #208]
	bl	putchar
	ldr	x0, [x19, #216]
	bl	putchar
	ldr	x0, [x19, #224]
	bl	putchar
	ldr	x0, [x19, #232]
	bl	putchar
	ldr	x0, [x19, #240]
	bl	putchar
	ldr	x0, [x19, #248]
	bl	putchar
	ldr	x0, [x19, #256]
	bl	putchar
	ldr	x0, [x19, #264]
	bl	putchar
	mov	w0, #0
	ldr	x19, [x29, 4120]
	ldr	x20, [x29, 4112]
	ldp	x29, x30, [sp], 16
	mov	x16, #4112
	add	sp, sp, x16
	ret
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
